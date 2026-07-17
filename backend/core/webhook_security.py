"""
core/webhook_security.py — Sicurezza HMAC per i webhook affiliate.

Implementa la verifica della firma HMAC-SHA256 Stripe-style per i
webhook di conversione inviati dai partner. Include:
- Verifica firma: HMAC-SHA256 di "{timestamp}.{body}"
- Protezione replay: rifiuta timestamp più vecchi di 5 minuti
- Logging fallimenti 401 su SQLite per il dashboard replay-log

Trasferito dal progetto Emergent e adattato per SQLite.
"""

import hmac
import hashlib
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, Request

from core.database import get_partner_secret, save_webhook_failure

logger = logging.getLogger(__name__)

# Tolleranza temporale (secondi) per la protezione anti-replay.
WEBHOOK_TIMESTAMP_TOLERANCE = 300  # 5 minuti

# Secret HMAC globale (fallback se non c'è un secret per-partner nel DB).
# Impostare prima di onboardare partner reali.
AFFILIATE_WEBHOOK_SECRET = os.environ.get("AFFILIATE_WEBHOOK_SECRET", "").strip()


def _preview(secret: str) -> str:
    """Genera un'anteprima troncata del secret per il dashboard.

    Args:
        secret: Il secret completo.

    Returns:
        Stringa troncata (es. "a1b2c3d4…wxyz").
    """
    if not secret:
        return ""
    if len(secret) > 12:
        return f"{secret[:8]}…{secret[-4:]}"
    return f"{secret[:4]}…"


def resolve_secret(store_id: Optional[str]) -> Optional[str]:
    """Risolve il secret HMAC: preferisce il per-partner dal DB, fallback al globale.

    Args:
        store_id: Identificativo del partner (es. "eurospin").

    Returns:
        Il secret da usare per la verifica, oppure None se non configurato.
    """
    if store_id:
        db_secret = get_partner_secret(store_id)
        if db_secret:
            return db_secret
    return AFFILIATE_WEBHOOK_SECRET or None


async def record_failure(
    request: Request,
    reason: str,
    store_id_hint: Optional[str],
) -> None:
    """Persiste un fallimento di autenticazione webhook nel DB.

    Args:
        request: La richiesta FastAPI originale.
        reason: Motivo del fallimento (es. "missing_signature", "invalid_signature").
        store_id_hint: Store ID estratto dall'header, se disponibile.
    """
    try:
        save_webhook_failure(
            failure_id=str(uuid.uuid4()),
            reason=reason,
            store_id_hint=store_id_hint,
            source_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            path=str(request.url.path),
        )
    except Exception as exc:
        logger.warning(f"Impossibile salvare il fallimento webhook: {exc}")


async def verify_hmac(
    request: Request,
    raw_body: bytes,
    signature_header: Optional[str],
    timestamp_header: Optional[str],
    store_id_header: Optional[str],
) -> None:
    """Verifica la firma HMAC-SHA256 del webhook partner (Stripe-style).

    La firma viene calcolata su "{timestamp}.{body}" usando il secret
    condiviso durante l'onboarding. I timestamp più vecchi di
    WEBHOOK_TIMESTAMP_TOLERANCE secondi vengono rifiutati (anti-replay).

    Tutti i fallimenti 401 vengono loggati nella tabella webhook_failures
    per il dashboard replay-log.

    Se nessun secret è configurato (dev mode), la verifica viene saltata.

    Args:
        request: La richiesta FastAPI originale.
        raw_body: Il body grezzo della richiesta (bytes).
        signature_header: Valore dell'header X-Signature.
        timestamp_header: Valore dell'header X-Timestamp.
        store_id_header: Valore dell'header X-Store-Id.

    Raises:
        HTTPException: 401 se la firma è mancante, non valida o il
                       timestamp è fuori dalla finestra di tolleranza.
    """
    secret = resolve_secret(store_id_header)
    if not secret:
        logger.warning("Nessun secret HMAC configurato — accetto webhook non firmato (dev mode).")
        return

    if not signature_header:
        await record_failure(request, "missing_signature", store_id_header)
        raise HTTPException(status_code=401, detail="Missing X-Signature header")

    if not timestamp_header:
        await record_failure(request, "missing_timestamp", store_id_header)
        raise HTTPException(status_code=401, detail="Missing X-Timestamp header")

    # Controllo freschezza timestamp
    try:
        ts = int(timestamp_header.strip())
    except ValueError:
        await record_failure(request, "bad_timestamp", store_id_header)
        raise HTTPException(status_code=401, detail="X-Timestamp must be unix seconds")

    now = int(datetime.now(timezone.utc).timestamp())
    if abs(now - ts) > WEBHOOK_TIMESTAMP_TOLERANCE:
        await record_failure(request, "stale_timestamp", store_id_header)
        raise HTTPException(status_code=401, detail="Timestamp outside tolerance window")

    # Verifica firma
    provided = signature_header.strip()
    if provided.startswith("sha256="):
        provided = provided[len("sha256="):]

    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(
        secret.encode("utf-8"), signed_payload, hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(provided.lower(), expected.lower()):
        await record_failure(request, "invalid_signature", store_id_header)
        raise HTTPException(status_code=401, detail="Invalid signature")
