"""
core/stores.py — Registry centralizzato dei supermercati.

Mappa i nomi degli scraper CheapestCart ai store_id fissi che il
frontend React Native si aspetta. Contiene anche i metadati per
affiliate URL e commissioni.
"""

# ──────────────────────────────────────────────────────────────
# Mapping store_id → metadati supermercato
# ──────────────────────────────────────────────────────────────
STORES: dict[str, dict[str, str]] = {
    "eurospin": {
        "name": "Eurospin Poggiardo",
        "tagline": "Discount champion",
        "affiliate_base": "https://www.eurospin.it/cart",
    },
    "conad": {
        "name": "Conad Poggiardo",
        "tagline": "Value & selection",
        "affiliate_base": "https://spesaonline.conad.it/cart",
    },
    "esselunga": {
        "name": "Esselunga Lecce",
        "tagline": "Premium quality",
        "affiliate_base": "https://www.esselungaacasa.it/cart",
    },
}

AFFILIATE_REF = "cheapestcart"

# Tasso di commissione per store sulle conversioni confermate.
# Da calibrare per contratto reale con i partner.
COMMISSION_RATES: dict[str, float] = {
    "eurospin": 0.04,
    "conad": 0.05,
    "esselunga": 0.06,
}


def scraper_name_to_store_id(scraper_name: str) -> str | None:
    """Mappa il nome dello scraper (es. 'Eurospin Poggiardo') allo store_id ('eurospin').

    La logica è semplice: prende la prima parola del nome dello scraper
    e la confronta (lowercase) con le chiavi di STORES.

    Args:
        scraper_name: Nome del supermercato restituito da scraper.get_name().

    Returns:
        Lo store_id corrispondente, oppure None se non trovato.
    """
    first_word = scraper_name.strip().split()[0].lower() if scraper_name else ""
    if first_word in STORES:
        return first_word
    # Fallback: cerca una corrispondenza parziale
    for store_id in STORES:
        if store_id in scraper_name.lower():
            return store_id
    return None


# ──────────────────────────────────────────────────────────────
# Catene GDO note — per normalizzazione nome → catena madre
# ──────────────────────────────────────────────────────────────
KNOWN_CHAINS: list[str] = [
    "Conad",
    "Esselunga",
    "Eurospin",
    "Lidl",
    "Coop",
    "Carrefour",
    "Pam",
    "Despar",
    "MD",
    "Penny",
    "Aldi",
    "Tigre",
    "Famila",
    "Iper",
    "Bennet",
    "Sigma",
    "Todis",
]


def extract_chain_name(store_name: str) -> str:
    """Estrae il nome della catena madre da un nome completo di punto vendita.

    Cerca se una delle catene GDO note è contenuta nel nome del
    supermercato (case-insensitive). Restituisce il nome canonico
    della catena (con la capitalizzazione corretta dalla lista).

    Utile per raggruppare i punti vendita per catena in vista
    della futura geolocalizzazione.

    Args:
        store_name: Nome completo del punto vendita
                    (es. "Eurospin Poggiardo", "Conad City Lecce").

    Returns:
        Nome della catena madre (es. "Eurospin", "Conad"),
        oppure store_name invariato se nessuna catena è riconosciuta.

    Examples:
        >>> extract_chain_name("Eurospin Poggiardo")
        'Eurospin'
        >>> extract_chain_name("Conad City Lecce")
        'Conad'
        >>> extract_chain_name("Negozio Generico")
        'Negozio Generico'
    """
    name_lower = store_name.lower().strip()
    for chain in KNOWN_CHAINS:
        if chain.lower() in name_lower:
            return chain
    return store_name

