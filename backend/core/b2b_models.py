"""
core/b2b_models.py — Modelli Pydantic per le API B2B.

Definisce tutti i modelli di request/response usati dal frontend
React Native e dalle rotte B2B (affiliate, partners, webhook).
Trasferiti dal progetto Emergent e adattati al backend reale.
"""

from pydantic import BaseModel, Field
from typing import Optional


# ──────────────────────────────────────────────────────────────
# Compare
# ──────────────────────────────────────────────────────────────
class CompareRequest(BaseModel):
    """Payload della richiesta POST /api/compare."""
    items: list[str]


class ItemBreakdown(BaseModel):
    """Dettaglio di un singolo prodotto nel carrello di un supermercato."""
    query: str
    normalized: str
    price: float
    matched: bool


class StoreCart(BaseModel):
    """Carrello completo per un singolo supermercato."""
    store_id: str
    store_name: str
    chain: str = ""
    tagline: str
    total_price: float
    items: list[ItemBreakdown]
    affiliate_url: str = ""


class CompareResponse(BaseModel):
    """Risposta completa del confronto carrelli."""
    id: str
    status: str
    items_requested: list[str]
    winner_store: str
    winner_store_id: str
    total_price: float
    is_complete: bool
    stores: list[StoreCart]
    savings_vs_worst: float
    created_at: str


# ──────────────────────────────────────────────────────────────
# History
# ──────────────────────────────────────────────────────────────
class HistoryItem(BaseModel):
    """Singolo elemento dello storico ricerche."""
    id: str
    items_requested: list[str]
    winner_store: str
    winner_store_id: str
    total_price: float
    savings_vs_worst: float
    stores: list[StoreCart]
    created_at: str


# ──────────────────────────────────────────────────────────────
# Affiliate
# ──────────────────────────────────────────────────────────────
class AffiliateClickRequest(BaseModel):
    """Payload per il tracking click affiliato."""
    cart_id: str
    store_id: str


class AffiliateStat(BaseModel):
    """Statistiche affiliate per un singolo store."""
    store_id: str
    store_name: str
    clicks: int
    conversions: int
    conversion_rate: float  # percentuale 0-100 (arrotondata a 2 dp)
    revenue: float          # valore lordo ordini convertiti (EUR)
    commission: float       # la nostra commissione (EUR)
    commission_rate: float  # percentuale 0-100


class ConversionRequest(BaseModel):
    """Payload della conversione affiliato (webhook dai partner)."""
    cart_id: str
    store_id: str
    order_value: float
    order_id: Optional[str] = None
    click_id: Optional[str] = None


# ──────────────────────────────────────────────────────────────
# Partners
# ──────────────────────────────────────────────────────────────
class PartnerInfo(BaseModel):
    """Informazioni su un partner (store) e il suo secret HMAC."""
    store_id: str
    store_name: str
    has_secret: bool
    secret_preview: Optional[str] = None
    rotated_at: Optional[str] = None
    created_at: Optional[str] = None


class PartnerRotateResponse(BaseModel):
    """Risposta alla rotazione del secret di un partner."""
    store_id: str
    store_name: str
    secret: str
    secret_preview: str
    rotated_at: str


# ──────────────────────────────────────────────────────────────
# Webhook Failures
# ──────────────────────────────────────────────────────────────
class WebhookFailure(BaseModel):
    """Record di un fallimento di autenticazione webhook."""
    id: str
    reason: str
    store_id_hint: Optional[str] = None
    source_ip: Optional[str] = None
    user_agent: Optional[str] = None
    path: Optional[str] = None
    timestamp: str
