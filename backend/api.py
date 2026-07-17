"""
api.py — API FastAPI unificata per CheapestCart.

Espone il motore di confronto carrelli reale (con scraper veri) e
tutte le feature B2B (affiliate tracking, webhook HMAC, partner
management) come API RESTful pronta per il frontend React Native.

Rotte principali:
    POST /api/compare               → Confronto prezzi (scraper reali)
    GET  /api/history               → Storico ricerche
    DELETE /api/history/{item_id}   → Cancella singolo record
    DELETE /api/history             → Svuota storico
    POST /api/affiliate/click       → Tracking click affiliato
    POST /api/affiliate/conversion  → Webhook conversione (HMAC-signed)
    GET  /api/affiliate/stats       → Statistiche affiliate
    GET  /api/affiliate/export      → Export CSV eventi affiliate
    GET  /api/partners              → Lista partner
    GET  /api/partners/docs         → Documentazione webhook HTML
    GET  /api/partners/{store_id}   → Dettaglio partner
    POST /api/partners/{store_id}/rotate → Rotazione secret partner
    GET  /api/webhook/failures      → Log fallimenti 401
    DELETE /api/webhook/failures    → Svuota log fallimenti

Avvio:
    uvicorn api:app --host 0.0.0.0 --port 8000 --reload
"""

import sys

# ── Fix encoding per Windows (console cp1252) ──
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

import asyncio
import csv
import io
import logging
import re
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from typing import Any, Optional
from urllib.parse import urlencode

from dotenv import load_dotenv
from fastapi import FastAPI, APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse, HTMLResponse
from starlette.middleware.cors import CORSMiddleware

# ── Carica variabili d'ambiente ──
from pathlib import Path
load_dotenv(Path(__file__).parent / ".env")

# ── Attiva l'auto-registrazione degli scraper ──
import scrapers  # noqa: F401

from core.comparison_engine import ComparisonEngine
from core.database import (
    cleanup_expired_records,
    clear_history,
    clear_webhook_failures,
    delete_history_item,
    find_conversion_by_idempotency,
    find_conversion_by_order_id,
    get_affiliate_clicks,
    get_affiliate_conversions,
    get_affiliate_stats,
    get_all_partners,
    get_history,
    get_partner,
    get_webhook_failures,
    init_db,
    save_affiliate_click,
    save_affiliate_conversion,
    save_history,
    upsert_partner,
)
from core.b2b_models import (
    AffiliateClickRequest,
    AffiliateStat,
    CompareRequest,
    CompareResponse,
    ConversionRequest,
    HistoryItem,
    ItemBreakdown,
    PartnerInfo,
    PartnerRotateResponse,
    StoreCart,
    WebhookFailure,
)
from core.stores import (
    AFFILIATE_REF,
    COMMISSION_RATES,
    STORES,
    extract_chain_name,
    scraper_name_to_store_id,
)
from core.webhook_security import verify_hmac, _preview

# ──────────────────────────────────────────────────────────────
# Logging
# ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# TTL Cleanup Background Task
# ──────────────────────────────────────────────────────────────
async def _ttl_cleanup_loop() -> None:
    """Background task che esegue il cleanup dei record scaduti ogni ora.

    Implementa la logica TTL che in MongoDB è nativa tramite indice TTL.
    Cancella i webhook_failures più vecchi di 30 giorni.
    """
    while True:
        try:
            deleted = cleanup_expired_records()
            if deleted > 0:
                logger.info(f"TTL cleanup: {deleted} webhook failures scaduti cancellati")
        except Exception as exc:
            logger.warning(f"Errore durante il TTL cleanup: {exc}")
        # Attende 1 ora prima del prossimo ciclo
        await asyncio.sleep(3600)


# ──────────────────────────────────────────────────────────────
# Lifespan: inizializza il DB e avvia il TTL cleanup
# ──────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Evento di avvio: inizializza il database SQLite e avvia il TTL cleanup."""
    init_db()
    logger.info("✅ Database SQLite inizializzato (tutte le tabelle)")

    # Avvia il background task per il TTL cleanup
    cleanup_task = asyncio.create_task(_ttl_cleanup_loop())
    logger.info("✅ TTL cleanup background task avviato (ogni ora)")

    yield

    # Shutdown: cancella il background task
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass
    logger.info("🔒 TTL cleanup background task terminato")


app = FastAPI(
    title="CheapestCart API",
    description=(
        "Microservizio di confronto prezzi GDO con motore di scraping reale. "
        "Interroga più supermercati e trova il carrello più economico. "
        "Include tracking affiliati, webhook HMAC e gestione partner B2B."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

# ── CORS per React Native ──
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Router con prefisso /api ──
api_router = APIRouter(prefix="/api")


# ──────────────────────────────────────────────────────────────
# Endpoint: Root
# ──────────────────────────────────────────────────────────────
@api_router.get("/")
async def root():
    """Health check e informazioni di base sul servizio."""
    return {"message": "CheapestCart API"}


# ──────────────────────────────────────────────────────────────
# Endpoint: Compare (POST — con scraper reali)
# ──────────────────────────────────────────────────────────────
@api_router.post("/compare", response_model=CompareResponse)
async def compare_cart(payload: CompareRequest):
    """Confronta i prezzi della lista della spesa su tutti i supermercati.

    Utilizza il motore di confronto reale di CheapestCart con gli scraper
    registrati (Conad, Esselunga, Eurospin). Mappa i risultati nel formato
    JSON atteso dal frontend React Native.

    Body JSON:
        { "items": ["Ammorbidente", "Dentifricio", "Pasta di semola"] }
    """
    items = [i for i in (payload.items or []) if i and i.strip()]
    if not items:
        raise HTTPException(status_code=400, detail="Please provide at least one item")

    # 1. Esegui il confronto con il motore reale
    engine = ComparisonEngine(threshold=65)
    risultati = engine.compare(items)

    if not risultati:
        raise HTTPException(status_code=404, detail="Nessun risultato dai supermercati")

    # 2. Mappa i CartResult nel formato frontend (StoreCart[])
    store_carts: list[StoreCart] = []
    for cart in risultati:
        store_id = scraper_name_to_store_id(cart.nome_supermercato)
        if not store_id:
            # Fallback: usa il nome normalizzato come store_id
            store_id = cart.nome_supermercato.lower().replace(" ", "_")

        meta = STORES.get(store_id, {})

        # ── LOG DIAGNOSTICO: dettaglio prodotti trovati per ogni store ──
        logger.info(f"[COMPARE] Store: {cart.nome_supermercato} (store_id={store_id})")
        logger.info(f"  Prodotti trovati: {len(cart.prodotti_trovati)}")
        for p in cart.prodotti_trovati:
            logger.info(f"    • {p.nome_originale} → €{p.prezzo:.2f} (fuzzy: {p.fuzzy_score}%)")
        logger.info(f"  Prodotti mancanti: {cart.prodotti_mancanti}")
        logger.info(f"  Totale carrello (da engine): €{cart.totale_carrello:.2f}")

        # Mappa i prodotti trovati + mancanti in ItemBreakdown[]
        item_breakdowns: list[ItemBreakdown] = []
        for p in cart.prodotti_trovati:
            item_breakdowns.append(ItemBreakdown(
                query=p.nome,
                normalized=p.nome_originale,
                price=round(p.prezzo, 2),
                matched=True,
            ))
        for mancante in cart.prodotti_mancanti:
            item_breakdowns.append(ItemBreakdown(
                query=mancante,
                normalized=f"{mancante.title()} (not found)",
                price=0.0,
                matched=False,
            ))

        # Costruisci l'affiliate URL
        affiliate_base = meta.get("affiliate_base", "")
        affiliate_url = ""
        if affiliate_base:
            affiliate_url = (
                f"{affiliate_base}?"
                + urlencode({
                    "ref": AFFILIATE_REF,
                    "items": ",".join(items),
                    "total": f"{round(cart.totale_carrello, 2):.2f}",
                })
            )

        full_name = meta.get("name", cart.nome_supermercato)
        store_carts.append(StoreCart(
            store_id=store_id,
            store_name=full_name,
            chain=extract_chain_name(full_name),
            tagline=meta.get("tagline", ""),
            total_price=round(cart.totale_carrello, 2),
            items=item_breakdowns,
            affiliate_url=affiliate_url,
        ))

    # 3. Ordina primariamente per numero di prodotti trovati (decrescente)
    #    e secondariamente per prezzo totale (crescente).
    store_carts.sort(key=lambda s: (
        -sum(1 for item in s.items if item.matched),
        s.total_price,
    ))

    winner = store_carts[0]
    winner_matches = sum(1 for item in winner.items if item.matched)
    
    # Calcolo risparmio: considera solo gli store che hanno trovato lo stesso numero di prodotti
    comparable_stores = [s for s in store_carts if sum(1 for item in s.items if item.matched) == winner_matches]
    worst_total = max(s.total_price for s in comparable_stores) if comparable_stores else winner.total_price
    savings = round(worst_total - winner.total_price, 2) if len(comparable_stores) > 1 else 0.0

    # ── LOG DIAGNOSTICO: risultato finale ──
    logger.info(f"[COMPARE] === RISULTATO FINALE ===")
    logger.info(f"  Vincitore: {winner.store_name} (€{winner.total_price:.2f}, match: {winner_matches})")
    logger.info(f"  Peggiore comparabile: €{worst_total:.2f}")
    logger.info(f"  Risparmio: €{savings:.2f}")

    # 4. Costruisci la risposta
    comparison_id = str(uuid.uuid4())
    now_iso = datetime.now(timezone.utc).isoformat()

    resp = CompareResponse(
        id=comparison_id,
        status="complete",
        items_requested=items,
        winner_store=winner.store_name,
        winner_store_id=winner.store_id,
        total_price=winner.total_price,
        is_complete=all(item.matched for item in winner.items),
        stores=store_carts,
        savings_vs_worst=savings,
        created_at=now_iso,
    )

    # 5. Persisti nello storico
    save_history(
        history_id=comparison_id,
        items_requested=items,
        winner_store=winner.store_name,
        winner_store_id=winner.store_id,
        total_price=winner.total_price,
        is_complete=resp.is_complete,
        stores=[sc.model_dump() for sc in store_carts],
        savings_vs_worst=savings,
        created_at=now_iso,
    )

    return resp


# ──────────────────────────────────────────────────────────────
# Endpoint: History
# ──────────────────────────────────────────────────────────────
@api_router.get("/history", response_model=list[HistoryItem])
async def list_history():
    """Restituisce lo storico delle ricerche salvate."""
    docs = get_history(limit=200)

    # Backfill affiliate_url su record vecchi per retrocompatibilità
    for d in docs:
        for s in d.get("stores", []):
            if not s.get("affiliate_url"):
                meta = STORES.get(s.get("store_id", ""))
                if meta:
                    s["affiliate_url"] = (
                        f"{meta['affiliate_base']}?"
                        + urlencode({
                            "ref": AFFILIATE_REF,
                            "items": ",".join(d.get("items_requested", [])),
                            "total": f"{s.get('total_price', 0):.2f}",
                        })
                    )
                else:
                    s["affiliate_url"] = ""

    return [HistoryItem(**d) for d in docs]


@api_router.delete("/history/{item_id}")
async def delete_history_endpoint(item_id: str):
    """Cancella un singolo record dallo storico."""
    if not delete_history_item(item_id):
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}


@api_router.delete("/history")
async def clear_history_endpoint():
    """Svuota completamente lo storico."""
    clear_history()
    return {"ok": True}


# ──────────────────────────────────────────────────────────────
# Endpoint: Affiliate Click
# ──────────────────────────────────────────────────────────────
@api_router.post("/affiliate/click")
async def track_affiliate_click(payload: AffiliateClickRequest):
    """Registra un click su un link affiliato."""
    if payload.store_id not in STORES:
        raise HTTPException(status_code=400, detail="Unknown store_id")

    click_id = str(uuid.uuid4())
    save_affiliate_click(
        click_id=click_id,
        cart_id=payload.cart_id,
        store_id=payload.store_id,
        store_name=STORES[payload.store_id]["name"],
    )
    return {"ok": True, "id": click_id}


# ──────────────────────────────────────────────────────────────
# Endpoint: Affiliate Conversion (Webhook HMAC-signed)
# ──────────────────────────────────────────────────────────────
@api_router.post("/affiliate/conversion")
async def affiliate_conversion(request: Request):
    """Riceve e verifica un webhook di conversione dai partner.

    Verifica la firma HMAC-SHA256 (Stripe-style), controlla idempotency
    e registra la conversione nel database.
    """
    raw = await request.body()
    store_id_hint = request.headers.get("x-store-id") or request.headers.get("X-Store-Id")
    idempotency_key = (
        request.headers.get("idempotency-key")
        or request.headers.get("Idempotency-Key")
    )

    # Verifica HMAC
    await verify_hmac(
        request,
        raw,
        request.headers.get("x-signature") or request.headers.get("X-Signature"),
        request.headers.get("x-timestamp") or request.headers.get("X-Timestamp"),
        store_id_hint,
    )

    # Parse del payload
    try:
        parsed = ConversionRequest.model_validate_json(raw)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid payload: {exc}")

    if parsed.store_id not in STORES:
        raise HTTPException(status_code=400, detail="Unknown store_id")
    if parsed.order_value < 0:
        raise HTTPException(status_code=400, detail="order_value must be >= 0")

    # Idempotency: controlla per idempotency_key
    if idempotency_key:
        existing = find_conversion_by_idempotency(parsed.store_id, idempotency_key)
        if existing:
            return {
                "ok": True,
                "id": existing["id"],
                "commission": existing.get("commission", 0.0),
                "deduplicated": True,
                "dedup_by": "idempotency_key",
            }

    # Idempotency: controlla per order_id
    if parsed.order_id:
        existing = find_conversion_by_order_id(parsed.store_id, parsed.order_id)
        if existing:
            return {
                "ok": True,
                "id": existing["id"],
                "commission": existing.get("commission", 0.0),
                "deduplicated": True,
                "dedup_by": "order_id",
            }

    # Calcola commissione e salva
    rate = COMMISSION_RATES.get(parsed.store_id, 0.0)
    commission = round(parsed.order_value * rate, 2)
    conversion_id = str(uuid.uuid4())

    save_affiliate_conversion(
        conversion_id=conversion_id,
        cart_id=parsed.cart_id,
        store_id=parsed.store_id,
        store_name=STORES[parsed.store_id]["name"],
        order_id=parsed.order_id,
        click_id=parsed.click_id,
        idempotency_key=idempotency_key,
        order_value=round(parsed.order_value, 2),
        commission=commission,
        commission_rate=rate,
    )

    return {"ok": True, "id": conversion_id, "commission": commission, "deduplicated": False}


# ──────────────────────────────────────────────────────────────
# Endpoint: Affiliate Stats
# ──────────────────────────────────────────────────────────────
@api_router.get("/affiliate/stats", response_model=list[AffiliateStat])
async def affiliate_stats():
    """Restituisce le statistiche aggregate per ogni store."""
    raw_stats = get_affiliate_stats()

    out: list[AffiliateStat] = []
    for sid, meta in STORES.items():
        st = raw_stats.get(sid, {})
        clicks = st.get("clicks", 0)
        conversions = st.get("conversions", 0)
        revenue = round(st.get("revenue", 0.0), 2)
        commission = round(st.get("commission", 0.0), 2)
        rate = COMMISSION_RATES.get(sid, 0.0)
        conv_rate = round((conversions / clicks) * 100, 2) if clicks > 0 else 0.0

        out.append(AffiliateStat(
            store_id=sid,
            store_name=meta["name"],
            clicks=clicks,
            conversions=conversions,
            conversion_rate=conv_rate,
            revenue=revenue,
            commission=commission,
            commission_rate=round(rate * 100, 2),
        ))

    out.sort(key=lambda s: s.clicks, reverse=True)
    return out


# ──────────────────────────────────────────────────────────────
# Endpoint: Affiliate Export (CSV)
# ──────────────────────────────────────────────────────────────
def _range_to_cutoff(range_str: str) -> Optional[datetime]:
    """Converte una stringa range (es. '30d') in un datetime di cutoff."""
    range_str = (range_str or "30d").lower().strip()
    if range_str == "all":
        return None
    m = re.match(r"^(\d+)d$", range_str)
    if not m:
        raise HTTPException(
            status_code=400,
            detail="range must be like '7d', '30d', '90d' or 'all'",
        )
    days = int(m.group(1))
    if days <= 0 or days > 3650:
        raise HTTPException(status_code=400, detail="range days out of bounds")
    return datetime.now(timezone.utc) - timedelta(days=days)


@api_router.get("/affiliate/export")
async def affiliate_export(range: str = Query("30d", description="7d, 30d, 90d or all")):
    """Esporta gli eventi affiliate (click + conversioni) come CSV."""
    cutoff = _range_to_cutoff(range)
    cutoff_iso = cutoff.isoformat() if cutoff else None

    clicks = get_affiliate_clicks(cutoff_iso)
    convs = get_affiliate_conversions(cutoff_iso)

    # Unisci in righe ordinate per timestamp DESC
    rows: list[dict[str, Any]] = []
    for c in clicks:
        rows.append({
            "timestamp": c.get("clicked_at", ""),
            "event_type": "click",
            "store_id": c.get("store_id", ""),
            "store_name": c.get("store_name", ""),
            "cart_id": c.get("cart_id", ""),
            "order_id": "",
            "order_value": "",
            "commission": "",
            "commission_rate": "",
        })
    for cv in convs:
        rows.append({
            "timestamp": cv.get("converted_at", ""),
            "event_type": "conversion",
            "store_id": cv.get("store_id", ""),
            "store_name": cv.get("store_name", ""),
            "cart_id": cv.get("cart_id", ""),
            "order_id": cv.get("order_id") or "",
            "order_value": f"{cv.get('order_value', 0):.2f}",
            "commission": f"{cv.get('commission', 0):.2f}",
            "commission_rate": f"{cv.get('commission_rate', 0):.4f}",
        })
    rows.sort(key=lambda r: r["timestamp"], reverse=True)

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=[
        "timestamp", "event_type", "store_id", "store_name",
        "cart_id", "order_id", "order_value", "commission", "commission_rate",
    ])
    writer.writeheader()
    writer.writerows(rows)

    filename = f"cheapestcart-affiliate-{range}-{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ──────────────────────────────────────────────────────────────
# Endpoint: Partners
# ──────────────────────────────────────────────────────────────
@api_router.get("/partners", response_model=list[PartnerInfo])
async def list_partners():
    """Restituisce la lista di tutti i partner con lo stato del secret."""
    all_partners = get_all_partners()
    out: list[PartnerInfo] = []
    for sid, meta in STORES.items():
        d = all_partners.get(sid)
        out.append(PartnerInfo(
            store_id=sid,
            store_name=meta["name"],
            has_secret=bool(d and d.get("secret")),
            secret_preview=(d.get("secret_preview") if d else None),
            rotated_at=(d.get("rotated_at") if d else None),
            created_at=(d.get("created_at") if d else None),
        ))
    return out


@api_router.get("/partners/docs", response_class=HTMLResponse)
async def partner_docs(request: Request):
    """Restituisce la documentazione HTML per i partner webhook."""
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = (
        request.headers.get("x-forwarded-host")
        or request.headers.get("host")
        or request.url.netloc
    )
    base = f"{proto}://{host}"
    webhook_url = f"{base}/api/affiliate/conversion"
    return HTMLResponse(PARTNER_DOCS_HTML.replace("__WEBHOOK_URL__", webhook_url))


@api_router.get("/partners/{store_id}", response_model=PartnerInfo)
async def get_partner_endpoint(store_id: str):
    """Restituisce i dettagli di un singolo partner."""
    if store_id not in STORES:
        raise HTTPException(status_code=404, detail="Unknown store_id")
    d = get_partner(store_id) or {}
    return PartnerInfo(
        store_id=store_id,
        store_name=STORES[store_id]["name"],
        has_secret=bool(d.get("secret")),
        secret_preview=d.get("secret_preview"),
        rotated_at=d.get("rotated_at"),
        created_at=d.get("created_at"),
    )


@api_router.post("/partners/{store_id}/rotate", response_model=PartnerRotateResponse)
async def rotate_partner_secret(store_id: str):
    """Genera e salva un nuovo secret HMAC per il partner."""
    if store_id not in STORES:
        raise HTTPException(status_code=404, detail="Unknown store_id")

    new_secret = secrets.token_hex(32)  # 64-char hex
    now = datetime.now(timezone.utc).isoformat()
    preview = _preview(new_secret)

    # Preserva il created_at originale se il partner esiste già
    existing = get_partner(store_id)
    created_at = existing.get("created_at") if existing else now

    upsert_partner(
        store_id=store_id,
        secret=new_secret,
        secret_preview=preview,
        rotated_at=now,
        created_at=created_at,
    )

    return PartnerRotateResponse(
        store_id=store_id,
        store_name=STORES[store_id]["name"],
        secret=new_secret,
        secret_preview=preview,
        rotated_at=now,
    )


# ──────────────────────────────────────────────────────────────
# Endpoint: Webhook Failures
# ──────────────────────────────────────────────────────────────
@api_router.get("/webhook/failures", response_model=list[WebhookFailure])
async def list_webhook_failures(limit: int = Query(50, ge=1, le=500)):
    """Restituisce gli ultimi N fallimenti di autenticazione webhook."""
    docs = get_webhook_failures(limit=limit)
    return [WebhookFailure(**d) for d in docs]


@api_router.delete("/webhook/failures")
async def clear_webhook_failures_endpoint():
    """Svuota il log dei fallimenti webhook."""
    clear_webhook_failures()
    return {"ok": True}


# ──────────────────────────────────────────────────────────────
# Partner Webhook Documentation (HTML)
# ──────────────────────────────────────────────────────────────
PARTNER_DOCS_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>CheapestCart · Partner Webhook Docs</title>
<style>
  :root {
    --bg: #0B0F19; --surface: #151B2B; --surface2: #1F2937;
    --text: #F9FAFB; --muted: #9CA3AF; --border: #1F2937;
    --brand: #00E676; --brand-on: #052E16; --warn: #F59E0B;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, sans-serif; line-height: 1.55; }
  .wrap { max-width: 780px; margin: 0 auto; padding: 48px 24px 96px; }
  header { display: flex; align-items: center; gap: 10px; margin-bottom: 8px; }
  .logo { width: 32px; height: 32px; border-radius: 8px; background: rgba(0,230,118,0.12);
    border: 1px solid rgba(0,230,118,0.35); color: var(--brand);
    display: flex; align-items: center; justify-content: center; font-weight: 800; }
  h1 { font-size: 34px; letter-spacing: -0.8px; margin: 8px 0 6px; }
  .sub { color: var(--muted); font-size: 14px; margin-bottom: 40px; }
  .pill { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px;
    border-radius: 999px; font-size: 11px; font-weight: 700; letter-spacing: 1px;
    background: rgba(0,230,118,0.08); color: var(--brand);
    border: 1px solid rgba(0,230,118,0.25); }
  h2 { font-size: 18px; margin: 40px 0 12px; }
  p, li { color: var(--muted); font-size: 14px; }
  code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  code.inline { background: var(--surface); padding: 2px 6px; border-radius: 4px;
    color: var(--text); font-size: 12.5px; border: 1px solid var(--border); }
  pre { background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 16px 18px; overflow-x: auto; font-size: 12.5px; color: var(--text); }
  table { width: 100%; border-collapse: collapse; margin: 8px 0 24px; }
  th, td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border);
    font-size: 13px; }
  th { color: var(--muted); font-weight: 700; font-size: 11px; letter-spacing: 1px; }
  td code { background: var(--surface2); padding: 2px 6px; border-radius: 4px; font-size: 12px; }
  .note { background: rgba(245,158,11,0.08); border: 1px solid rgba(245,158,11,0.3);
    padding: 12px 14px; border-radius: 12px; color: #FCD34D; font-size: 13px; margin: 12px 0; }
  .ok { background: rgba(0,230,118,0.06); border: 1px solid rgba(0,230,118,0.28);
    padding: 12px 14px; border-radius: 12px; color: #6EE7B7; font-size: 13px; margin: 12px 0; }
  hr { border: none; border-top: 1px solid var(--border); margin: 32px 0; }
  a { color: var(--brand); text-decoration: none; }
  .kicker { color: var(--brand); font-weight: 800; letter-spacing: 1.5px;
    font-size: 11px; text-transform: uppercase; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="logo">C</div>
    <span class="pill"><span style="width:6px;height:6px;border-radius:50%;background:var(--brand)"></span>LIVE</span>
  </header>
  <div class="kicker">Partner Integration</div>
  <h1>CheapestCart Webhook Docs</h1>
  <p class="sub">
    Send us a webhook when a checkout initiated from a CheapestCart affiliate link converts.
    We use it to attribute revenue and reconcile commissions at month-end.
  </p>

  <h2>Endpoint</h2>
  <pre>POST __WEBHOOK_URL__</pre>

  <h2>Headers</h2>
  <table>
    <thead><tr><th>Header</th><th>Value</th></tr></thead>
    <tbody>
      <tr><td><code>Content-Type</code></td><td><code>application/json</code></td></tr>
      <tr><td><code>X-Store-Id</code></td><td>Your store identifier (e.g. <code>eurospin</code>, <code>conad</code>, <code>esselunga</code>)</td></tr>
      <tr><td><code>X-Timestamp</code></td><td>Current unix seconds (integer)</td></tr>
      <tr><td><code>X-Signature</code></td><td><code>sha256=&lt;hex&gt;</code> — see signing below</td></tr>
      <tr><td><code>Idempotency-Key</code></td><td>Optional — any opaque string. Retries with the same key return the original response (<code>deduplicated:true</code>). Preferred over <code>order_id</code> when you don't want to expose order refs.</td></tr>
    </tbody>
  </table>

  <h2>Body (JSON)</h2>
  <table>
    <thead><tr><th>Field</th><th>Type</th><th>Notes</th></tr></thead>
    <tbody>
      <tr><td><code>cart_id</code></td><td>string</td><td>CheapestCart comparison id (from the affiliate link's <code>?ref</code> flow)</td></tr>
      <tr><td><code>store_id</code></td><td>string</td><td>Must match <code>X-Store-Id</code></td></tr>
      <tr><td><code>order_value</code></td><td>number</td><td>Gross order value in EUR (≥ 0)</td></tr>
      <tr><td><code>order_id</code></td><td>string (opt.)</td><td>Your order reference — required for idempotent retries</td></tr>
      <tr><td><code>click_id</code></td><td>string (opt.)</td><td>The click event you attributed the conversion to</td></tr>
    </tbody>
  </table>

  <h2>Signing</h2>
  <p>Compute HMAC-SHA256 over <code class="inline">{timestamp}.{raw_body}</code> using the secret we shared during onboarding:</p>
  <pre>signed_payload = f"{X-Timestamp}." + raw_body
signature     = hmac_sha256(secret, signed_payload).hexdigest()
X-Signature   = "sha256=" + signature</pre>
  <div class="note">
    ⚠ Requests older than <b>5 minutes</b> (skew tolerance) are rejected with <code style="color:inherit">401</code>.
    Always send a fresh <code style="color:inherit">X-Timestamp</code>.
  </div>

  <h2>Example — curl</h2>
  <pre>TS=$(date +%s)
BODY='{"cart_id":"abc123","store_id":"eurospin","order_value":42.30,"order_id":"ord-101"}'
SIG=$(printf "%s.%s" "$TS" "$BODY" | \\
      openssl dgst -sha256 -hmac "$SECRET" -hex | awk '{print $2}')

curl -X POST __WEBHOOK_URL__ \\
  -H "Content-Type: application/json" \\
  -H "X-Store-Id: eurospin" \\
  -H "X-Timestamp: $TS" \\
  -H "X-Signature: sha256=$SIG" \\
  -d "$BODY"</pre>

  <h2>Example — Python</h2>
  <pre>import time, json, hmac, hashlib, requests

body = json.dumps({
    "cart_id": "abc123",
    "store_id": "eurospin",
    "order_value": 42.30,
    "order_id": "ord-101",
})
ts   = str(int(time.time()))
sig  = hmac.new(SECRET.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()

r = requests.post(
    "__WEBHOOK_URL__",
    headers={
        "Content-Type": "application/json",
        "X-Store-Id":   "eurospin",
        "X-Timestamp":  ts,
        "X-Signature":  f"sha256={sig}",
    },
    data=body,
)
print(r.status_code, r.json())</pre>

  <h2>Responses</h2>
  <table>
    <thead><tr><th>Code</th><th>Meaning</th></tr></thead>
    <tbody>
      <tr><td><code>200</code></td><td>Accepted — returns <code>{ok:true, id, commission, deduplicated}</code></td></tr>
      <tr><td><code>200</code> + <code>deduplicated:true</code></td><td>We've already recorded this <code>order_id</code></td></tr>
      <tr><td><code>400</code></td><td>Unknown store or negative <code>order_value</code></td></tr>
      <tr><td><code>401</code></td><td>Missing / invalid signature or timestamp outside window</td></tr>
      <tr><td><code>422</code></td><td>Malformed JSON payload</td></tr>
    </tbody>
  </table>

  <div class="ok">
    Rotate your webhook secret anytime from the CheapestCart Partner Stats screen.
    Old signatures continue to work only until you retrieve the new key.
  </div>

  <hr />
  <p style="font-size:12px;color:var(--muted)">
    Questions? <a href="mailto:partners@cheapestcart.example">partners@cheapestcart.example</a>
  </p>
</div>
</body>
</html>"""


# ──────────────────────────────────────────────────────────────
# Include il router nell'app
# ──────────────────────────────────────────────────────────────
app.include_router(api_router)
