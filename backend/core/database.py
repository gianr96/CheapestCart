"""
core/database.py — Persistenza SQLite per CheapestCart (unificato).

Gestisce il database locale cheapestcart.db con le tabelle:
    - history:                Storico confronti carrello
    - affiliate_clicks:       Tracking click affiliati
    - affiliate_conversions:  Tracking conversioni (con idempotency)
    - partners:               Secret HMAC per partner
    - webhook_failures:       Log fallimenti autenticazione webhook (con TTL)

La logica TTL (auto-cancellazione record vecchi) è implementata con
un cleanup periodico: i record di webhook_failures più vecchi di 30
giorni vengono cancellati automaticamente ogni ora.
"""

import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Optional

# ──────────────────────────────────────────────────────────────
# Il database risiede nella root del progetto
# ──────────────────────────────────────────────────────────────
DB_PATH = Path(__file__).resolve().parent.parent / "cheapestcart.db"

# Retention period per i webhook failures (giorni)
WEBHOOK_FAILURES_TTL_DAYS = 30


def _connect() -> sqlite3.Connection:
    """Crea una connessione al database SQLite con row_factory configurata.

    Returns:
        Connessione SQLite pronta all'uso.
    """
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


# ──────────────────────────────────────────────────────────────
# Inizializzazione DB
# ──────────────────────────────────────────────────────────────
def init_db() -> None:
    """Inizializza il database SQLite creando tutte le tabelle se non esistono.

    Viene chiamata all'avvio dell'applicazione FastAPI (evento lifespan).
    L'operazione è idempotente grazie a IF NOT EXISTS.
    """
    conn = _connect()
    try:
        # ── Tabella history (riscritta per il formato frontend) ──
        conn.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id               TEXT    PRIMARY KEY,
                items_requested  TEXT    NOT NULL,
                winner_store     TEXT    NOT NULL,
                winner_store_id  TEXT    NOT NULL,
                total_price      REAL    NOT NULL,
                is_complete      INTEGER NOT NULL DEFAULT 1,
                stores           TEXT    NOT NULL,
                savings_vs_worst REAL    NOT NULL DEFAULT 0.0,
                created_at       TEXT    NOT NULL
            )
        """)

        # ── Tabella affiliate_clicks ──
        conn.execute("""
            CREATE TABLE IF NOT EXISTS affiliate_clicks (
                id         TEXT PRIMARY KEY,
                cart_id    TEXT NOT NULL,
                store_id   TEXT NOT NULL,
                store_name TEXT NOT NULL,
                clicked_at TEXT NOT NULL
            )
        """)

        # ── Tabella affiliate_conversions ──
        conn.execute("""
            CREATE TABLE IF NOT EXISTS affiliate_conversions (
                id               TEXT PRIMARY KEY,
                cart_id          TEXT NOT NULL,
                store_id         TEXT NOT NULL,
                store_name       TEXT NOT NULL,
                order_id         TEXT,
                click_id         TEXT,
                idempotency_key  TEXT,
                order_value      REAL NOT NULL,
                commission       REAL NOT NULL,
                commission_rate  REAL NOT NULL,
                converted_at     TEXT NOT NULL
            )
        """)

        # ── Tabella partners ──
        conn.execute("""
            CREATE TABLE IF NOT EXISTS partners (
                store_id       TEXT PRIMARY KEY,
                secret         TEXT NOT NULL,
                secret_preview TEXT NOT NULL,
                rotated_at     TEXT NOT NULL,
                created_at     TEXT NOT NULL
            )
        """)

        # ── Tabella webhook_failures (con TTL) ──
        conn.execute("""
            CREATE TABLE IF NOT EXISTS webhook_failures (
                id             TEXT PRIMARY KEY,
                reason         TEXT NOT NULL,
                store_id_hint  TEXT,
                source_ip      TEXT,
                user_agent     TEXT,
                path           TEXT,
                timestamp      TEXT NOT NULL
            )
        """)

        # ── Indici per le query frequenti ──
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_history_created_at
            ON history(created_at)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_clicks_store_id
            ON affiliate_clicks(store_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversions_store_id
            ON affiliate_conversions(store_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversions_idempotency
            ON affiliate_conversions(store_id, idempotency_key)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversions_order_id
            ON affiliate_conversions(store_id, order_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_failures_timestamp
            ON webhook_failures(timestamp)
        """)

        conn.commit()
    finally:
        conn.close()


# ──────────────────────────────────────────────────────────────
# History
# ──────────────────────────────────────────────────────────────
def save_history(
    history_id: str,
    items_requested: list[str],
    winner_store: str,
    winner_store_id: str,
    total_price: float,
    is_complete: bool,
    stores: list[dict[str, Any]],
    savings_vs_worst: float,
    created_at: str,
) -> None:
    """Inserisce un risultato di confronto nella tabella history.

    Args:
        history_id: UUID univoco del confronto.
        items_requested: Lista dei prodotti cercati.
        winner_store: Nome del supermercato vincitore.
        winner_store_id: Store ID del vincitore.
        total_price: Totale del carrello vincitore.
        is_complete: True se tutti i prodotti sono stati trovati.
        stores: Lista di dizionari con i dettagli di tutti i carrelli.
        savings_vs_worst: Risparmio rispetto al carrello più caro.
        created_at: Timestamp ISO 8601 UTC.
    """
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO history
                (id, items_requested, winner_store, winner_store_id,
                 total_price, is_complete, stores, savings_vs_worst, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                history_id,
                json.dumps(items_requested, ensure_ascii=False),
                winner_store,
                winner_store_id,
                total_price,
                1 if is_complete else 0,
                json.dumps(stores, ensure_ascii=False),
                savings_vs_worst,
                created_at,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_history(limit: int = 200) -> list[dict[str, Any]]:
    """Recupera le ultime N ricerche salvate nel database.

    Args:
        limit: Numero massimo di record da restituire.

    Returns:
        Lista di dizionari con tutti i campi dello storico,
        ordinati dal più recente al più vecchio.
    """
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM history ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()

        results = []
        for row in rows:
            record = dict(row)
            record["items_requested"] = json.loads(record["items_requested"])
            record["stores"] = json.loads(record["stores"])
            record["is_complete"] = bool(record["is_complete"])
            results.append(record)
        return results
    finally:
        conn.close()


def delete_history_item(item_id: str) -> bool:
    """Cancella un singolo record dallo storico.

    Args:
        item_id: UUID del record da cancellare.

    Returns:
        True se il record è stato cancellato, False se non trovato.
    """
    conn = _connect()
    try:
        cursor = conn.execute("DELETE FROM history WHERE id = ?", (item_id,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def clear_history() -> None:
    """Cancella tutto lo storico."""
    conn = _connect()
    try:
        conn.execute("DELETE FROM history")
        conn.commit()
    finally:
        conn.close()


# ──────────────────────────────────────────────────────────────
# Affiliate Clicks
# ──────────────────────────────────────────────────────────────
def save_affiliate_click(
    click_id: str,
    cart_id: str,
    store_id: str,
    store_name: str,
) -> None:
    """Registra un click su un link affiliato.

    Args:
        click_id: UUID univoco del click.
        cart_id: UUID del confronto carrello.
        store_id: Identificativo del supermercato.
        store_name: Nome del supermercato.
    """
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO affiliate_clicks (id, cart_id, store_id, store_name, clicked_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                click_id,
                cart_id,
                store_id,
                store_name,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


# ──────────────────────────────────────────────────────────────
# Affiliate Conversions
# ──────────────────────────────────────────────────────────────
def find_conversion_by_idempotency(
    store_id: str,
    idempotency_key: str,
) -> Optional[dict[str, Any]]:
    """Cerca una conversione esistente per idempotency key.

    Args:
        store_id: Identificativo del supermercato.
        idempotency_key: Chiave di idempotenza dal header.

    Returns:
        Dizionario con id e commission se trovata, None altrimenti.
    """
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, commission FROM affiliate_conversions WHERE store_id = ? AND idempotency_key = ?",
            (store_id, idempotency_key),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def find_conversion_by_order_id(
    store_id: str,
    order_id: str,
) -> Optional[dict[str, Any]]:
    """Cerca una conversione esistente per order_id.

    Args:
        store_id: Identificativo del supermercato.
        order_id: Riferimento ordine del partner.

    Returns:
        Dizionario con id e commission se trovata, None altrimenti.
    """
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT id, commission FROM affiliate_conversions WHERE store_id = ? AND order_id = ?",
            (store_id, order_id),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def save_affiliate_conversion(
    conversion_id: str,
    cart_id: str,
    store_id: str,
    store_name: str,
    order_id: Optional[str],
    click_id: Optional[str],
    idempotency_key: Optional[str],
    order_value: float,
    commission: float,
    commission_rate: float,
) -> None:
    """Registra una conversione affiliata.

    Args:
        conversion_id: UUID univoco della conversione.
        cart_id: UUID del confronto carrello.
        store_id: Identificativo del supermercato.
        store_name: Nome del supermercato.
        order_id: Riferimento ordine del partner (opzionale).
        click_id: ID del click che ha generato la conversione (opzionale).
        idempotency_key: Chiave di idempotenza (opzionale).
        order_value: Valore lordo dell'ordine in EUR.
        commission: Commissione calcolata in EUR.
        commission_rate: Tasso di commissione applicato (0.0-1.0).
    """
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO affiliate_conversions
                (id, cart_id, store_id, store_name, order_id, click_id,
                 idempotency_key, order_value, commission, commission_rate, converted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                conversion_id,
                cart_id,
                store_id,
                store_name,
                order_id,
                click_id,
                idempotency_key,
                order_value,
                commission,
                commission_rate,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_affiliate_stats() -> dict[str, dict[str, Any]]:
    """Calcola le statistiche aggregate per store (click, conversioni, revenue, commissioni).

    Returns:
        Dizionario store_id → { clicks, conversions, revenue, commission }.
    """
    conn = _connect()
    try:
        # Click per store
        click_rows = conn.execute(
            "SELECT store_id, COUNT(*) as clicks FROM affiliate_clicks GROUP BY store_id"
        ).fetchall()
        clicks_by = {row["store_id"]: row["clicks"] for row in click_rows}

        # Conversioni per store
        conv_rows = conn.execute(
            """
            SELECT store_id,
                   COUNT(*) as conversions,
                   COALESCE(SUM(order_value), 0) as revenue,
                   COALESCE(SUM(commission), 0) as commission
            FROM affiliate_conversions
            GROUP BY store_id
            """
        ).fetchall()
        convs_by = {
            row["store_id"]: {
                "conversions": row["conversions"],
                "revenue": row["revenue"],
                "commission": row["commission"],
            }
            for row in conv_rows
        }

        # Merge
        all_stores = set(clicks_by.keys()) | set(convs_by.keys())
        stats = {}
        for sid in all_stores:
            stats[sid] = {
                "clicks": clicks_by.get(sid, 0),
                "conversions": convs_by.get(sid, {}).get("conversions", 0),
                "revenue": convs_by.get(sid, {}).get("revenue", 0.0),
                "commission": convs_by.get(sid, {}).get("commission", 0.0),
            }
        return stats
    finally:
        conn.close()


def get_affiliate_clicks(cutoff_iso: Optional[str] = None) -> list[dict[str, Any]]:
    """Recupera i click affiliati, opzionalmente filtrati per data.

    Args:
        cutoff_iso: Timestamp ISO 8601 minimo (incluso). None per tutti.

    Returns:
        Lista di dizionari con i dati dei click.
    """
    conn = _connect()
    try:
        if cutoff_iso:
            rows = conn.execute(
                "SELECT * FROM affiliate_clicks WHERE clicked_at >= ? ORDER BY clicked_at DESC",
                (cutoff_iso,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM affiliate_clicks ORDER BY clicked_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_affiliate_conversions(cutoff_iso: Optional[str] = None) -> list[dict[str, Any]]:
    """Recupera le conversioni affiliate, opzionalmente filtrate per data.

    Args:
        cutoff_iso: Timestamp ISO 8601 minimo (incluso). None per tutte.

    Returns:
        Lista di dizionari con i dati delle conversioni.
    """
    conn = _connect()
    try:
        if cutoff_iso:
            rows = conn.execute(
                "SELECT * FROM affiliate_conversions WHERE converted_at >= ? ORDER BY converted_at DESC",
                (cutoff_iso,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM affiliate_conversions ORDER BY converted_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


# ──────────────────────────────────────────────────────────────
# Partners
# ──────────────────────────────────────────────────────────────
def get_partner_secret(store_id: str) -> Optional[str]:
    """Recupera il secret HMAC di un partner dal DB.

    Args:
        store_id: Identificativo del supermercato.

    Returns:
        Il secret se presente, None altrimenti.
    """
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT secret FROM partners WHERE store_id = ?",
            (store_id,),
        ).fetchone()
        return row["secret"] if row else None
    finally:
        conn.close()


def get_all_partners() -> dict[str, dict[str, Any]]:
    """Recupera tutti i partner con i loro metadati.

    Returns:
        Dizionario store_id → { secret_preview, rotated_at, created_at }.
    """
    conn = _connect()
    try:
        rows = conn.execute("SELECT * FROM partners").fetchall()
        return {
            row["store_id"]: {
                "secret": row["secret"],
                "secret_preview": row["secret_preview"],
                "rotated_at": row["rotated_at"],
                "created_at": row["created_at"],
            }
            for row in rows
        }
    finally:
        conn.close()


def get_partner(store_id: str) -> Optional[dict[str, Any]]:
    """Recupera i dati di un singolo partner.

    Args:
        store_id: Identificativo del supermercato.

    Returns:
        Dizionario con i dati del partner, None se non trovato.
    """
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM partners WHERE store_id = ?",
            (store_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def upsert_partner(
    store_id: str,
    secret: str,
    secret_preview: str,
    rotated_at: str,
    created_at: str,
) -> None:
    """Inserisce o aggiorna un partner nel DB.

    Args:
        store_id: Identificativo del supermercato.
        secret: Nuovo secret HMAC.
        secret_preview: Anteprima troncata del secret.
        rotated_at: Timestamp dell'ultima rotazione.
        created_at: Timestamp di creazione originale.
    """
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO partners (store_id, secret, secret_preview, rotated_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(store_id) DO UPDATE SET
                secret = excluded.secret,
                secret_preview = excluded.secret_preview,
                rotated_at = excluded.rotated_at
            """,
            (store_id, secret, secret_preview, rotated_at, created_at),
        )
        conn.commit()
    finally:
        conn.close()


# ──────────────────────────────────────────────────────────────
# Webhook Failures
# ──────────────────────────────────────────────────────────────
def save_webhook_failure(
    failure_id: str,
    reason: str,
    store_id_hint: Optional[str],
    source_ip: Optional[str],
    user_agent: Optional[str],
    path: Optional[str],
) -> None:
    """Salva un fallimento di autenticazione webhook.

    Args:
        failure_id: UUID univoco del fallimento.
        reason: Motivo del fallimento.
        store_id_hint: Store ID dall'header, se disponibile.
        source_ip: IP sorgente della richiesta.
        user_agent: User-Agent della richiesta.
        path: Path della richiesta.
    """
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO webhook_failures
                (id, reason, store_id_hint, source_ip, user_agent, path, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                failure_id,
                reason,
                store_id_hint,
                source_ip,
                user_agent,
                path,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_webhook_failures(limit: int = 50) -> list[dict[str, Any]]:
    """Recupera gli ultimi N fallimenti webhook.

    Args:
        limit: Numero massimo di record da restituire.

    Returns:
        Lista di dizionari ordinati dal più recente.
    """
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM webhook_failures ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def clear_webhook_failures() -> None:
    """Cancella tutti i fallimenti webhook."""
    conn = _connect()
    try:
        conn.execute("DELETE FROM webhook_failures")
        conn.commit()
    finally:
        conn.close()


# ──────────────────────────────────────────────────────────────
# TTL Cleanup (sostituto dell'indice TTL di MongoDB)
# ──────────────────────────────────────────────────────────────
def cleanup_expired_records() -> int:
    """Cancella i record di webhook_failures più vecchi di WEBHOOK_FAILURES_TTL_DAYS.

    Questa funzione implementa la logica TTL che in MongoDB è nativa.
    Viene chiamata periodicamente da un background task all'avvio del server.

    Returns:
        Numero di record cancellati.
    """
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=WEBHOOK_FAILURES_TTL_DAYS)
    ).isoformat()

    conn = _connect()
    try:
        cursor = conn.execute(
            "DELETE FROM webhook_failures WHERE timestamp < ?",
            (cutoff,),
        )
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()
