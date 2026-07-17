"""
scrapers/esselunga.py — Scraper mock per Esselunga.

Simula le chiamate HTTP verso l'endpoint JSON del backend Esselunga.
Il catalogo ha nomi e prezzi DIVERSI rispetto a Conad per testare:
- Il fuzzy matching (nomi leggermente diversi)
- Il confronto prezzi (prezzi competitivi ma diversi)
- La gestione prodotti mancanti (manca "Olio" che Conad ha)

Nota: "Carta Igienica" è presente QUI ma ASSENTE in Conad,
così entrambi gli scraper hanno almeno un prodotto mancante nell'altro.
"""

import requests  # noqa: F401 — importato per dimostrare l'uso futuro
from core.models import Product, ScraperConfig
from scrapers.base_scraper import BaseScraper
from scrapers.registry import ScraperRegistry


@ScraperRegistry.register
class EsselungaScraper(BaseScraper):
    """Scraper per Esselunga (punto vendita generico).

    Configurazione:
        - Area: Lecce
        - CAP: 73100
        - Store ID: esselunga-lecce-015
        - Base URL: https://api.esselunga.it/commerce/v2

    I nomi dei prodotti differiscono leggermente da Conad per
    testare la robustezza del fuzzy matching.
    """

    # Catalogo mock: nomi e prezzi volutamente diversi da Conad.
    # Questo simula le differenze reali tra backend di supermercati diversi.
    CATALOGO_MOCK: dict[str, list[dict]] = {
        "ammorbidente": [
            {
                "nome": "Coccolino Ammorbidente Concentrato Primavera 750ml",
                "prezzo": 2.69,
                "ean": "8720181079931",
            },
            {
                "nome": "Vernel Ammorbidente Fresh 1.2L",
                "prezzo": 3.49,
                "ean": "4015000961554",
            },
        ],
        "dentifricio": [
            {
                "nome": "Mentadent Dentifricio White System 75ml",
                "prezzo": 2.29,
                "ean": "8000630036006",
            },
            {
                "nome": "Colgate Dentifricio Total Original Tubo 75ml",
                "prezzo": 2.99,
                "ean": "8718951080447",
            },
        ],
        "pasta": [
            {
                "nome": "Barilla Pasta Spaghetti di Semola N.5 500g",
                "prezzo": 0.95,
                "ean": "8076802085738",
            },
            {
                "nome": "De Cecco Pasta Penne Rigate Semola 500g",
                "prezzo": 1.29,
                "ean": "8001250120410",
            },
        ],
        "latte": [
            {
                "nome": "Granarolo Latte UHT Intero 1L",
                "prezzo": 1.45,
                "ean": "8002670000125",
            },
        ],
        "carta igienica": [
            {
                "nome": "Carta Igienica Scottex Pulito Completo 4 Rotoli",
                "prezzo": 2.59,
                "ean": "5029053038896",
            },
        ],
        # "olio" è ASSENTE nel catalogo Esselunga:
        # Conad ce l'ha, Esselunga no — testa la gestione asimmetrica.
    }

    def __init__(self) -> None:
        """Inizializza lo scraper Esselunga con la configurazione per Lecce."""
        config = ScraperConfig(
            nome="Esselunga Lecce",
            cap="73100",
            store_id="esselunga-lecce-015",
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
                    "Version/17.6 Safari/605.1.15"
                ),
                "Accept": "application/json",
                "Accept-Language": "it-IT,it;q=0.9",
                "Referer": "https://www.esselunga.it/",
                "Origin": "https://www.esselunga.it",
            },
        )
        super().__init__(config=config, base_url="https://api.esselunga.it/commerce/v2")

    def search_product(self, query: str) -> list[Product]:
        """Cerca un prodotto nel catalogo mock di Esselunga.

        In produzione, questo metodo eseguirebbe una vera richiesta HTTP
        usando requests e l'URL costruito con f-string.

        Args:
            query: Nome del prodotto da cercare (es. "Ammorbidente").

        Returns:
            Lista di Product trovati. Lista vuota se nessun match.
        """
        # --- Costruzione URL con f-string ---
        url = self.build_search_url(query)
        print(f"  🔍 [{self.config.nome}] GET {url}")
        print(f"     Headers: User-Agent={self.config.headers['User-Agent'][:50]}...")

        # --- Simulazione risposta HTTP ---
        query_lower = query.lower().strip()

        risultati_raw = self.CATALOGO_MOCK.get(query_lower, [])
        if not risultati_raw:
            for chiave, prodotti in self.CATALOGO_MOCK.items():
                if query_lower in chiave or chiave in query_lower:
                    risultati_raw = prodotti
                    break

        # Conversione nel formato standardizzato Product
        prodotti: list[Product] = []
        for item in risultati_raw:
            prodotto = Product(
                nome=query,
                prezzo=item["prezzo"],
                ean=item.get("ean"),
                nome_originale=item["nome"],
                fuzzy_score=0,
            )
            prodotti.append(prodotto)

        if not prodotti:
            print(f"     ⚠️  Nessun risultato per '{query}'")
        else:
            print(f"     ✅ {len(prodotti)} risultati trovati")

        return prodotti
