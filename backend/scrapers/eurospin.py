"""
scrapers/eurospin.py — Scraper reale per Eurospin Spesa Online.

Effettua chiamate HTTP reali verso l'endpoint di ricerca del backend
Eurospin, ottenuto tramite reverse engineering:

    GET https://www.eurospin.it/api/search?q={query}

L'endpoint restituisce prodotti in formato JSON con la struttura:
    {
        "data": {
            "products": [
                {
                    "name": "Latte fresco parzialmente scremato",
                    "barcode": "8017596065230",
                    "priceDisplay": 1.19
                },
                ...
            ]
        }
    }
"""

from urllib.parse import quote

import requests

from core.models import Product, ScraperConfig
from scrapers.base_scraper import BaseScraper
from scrapers.registry import ScraperRegistry


@ScraperRegistry.register
class EurospinScraper(BaseScraper):
    """Scraper reale per Eurospin Spesa Online.

    Interroga l'endpoint di ricerca del backend Eurospin per
    ottenere i prodotti corrispondenti alla query. L'endpoint è
    stato individuato tramite reverse engineering delle richieste
    del sito eurospin.it.

    Configurazione:
        - Area: Poggiardo (LE)
        - CAP: 73037
        - Endpoint: https://online.eurospin.com/ebsn/api/products

    Formato risposta API:
        {
            "data": {
                "products": [
                    {
                        "name": "...",
                        "barcode": "...",
                        "priceDisplay": 1.19
                    }
                ]
            }
        }
    """

    # Timeout per le richieste HTTP (in secondi)
    REQUEST_TIMEOUT = 10

    def __init__(self) -> None:
        """Inizializza lo scraper Eurospin con la configurazione per Poggiardo."""
        config = ScraperConfig(
            nome="Eurospin Poggiardo",
            cap="73037",
            store_id="",
            headers={
                "accept": "application/json",
                "x-ebsn-api-version": "2.1.0",
                "x-ebsn-client": "site",
                "x-ebsn-uuid": "e9843ca9-777b-4d46-ab80-8817ec101010",
                "x-ebsn-version": "1.4.0",
                "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
            },
        )
        super().__init__(
            config=config,
            base_url="https://online.eurospin.com/ebsn/api",
        )
        self.cookies = {"JSESSIONID": "710991B8446A785D362DCBCD47A123ED"}

    def build_search_url(self, query: str) -> str:
        """Costruisce l'URL di ricerca con f-string e URL encoding.

        Sovrascrive il metodo della classe base per adattarsi alla
        struttura specifica dell'endpoint Eurospin.

        Args:
            query: Termine di ricerca (es. "Latte").

        Returns:
            URL completo con la query codificata per l'URL.
        """
        encoded_query = quote(query, safe="")
        url = f"{self.base_url}/products?promo=false&new_product=false&page=1&page_size=24&q={encoded_query}&force=false"
        return url

    def _build_referer(self, query: str) -> str:
        """Costruisce l'header Referer dinamico con f-string.

        Il Referer deve corrispondere alla pagina di ricerca del sito
        per non essere bloccati dal WAF.

        Args:
            query: Termine di ricerca originale.

        Returns:
            URL del Referer simulato.
        """
        encoded_query = quote(query, safe="")
        return f"https://www.eurospin.it/ricerca/?q={encoded_query}"

    def search_product(self, query: str) -> list[Product]:
        """Cerca un prodotto sul backend reale di Eurospin.

        Effettua una GET all'endpoint di ricerca con la query
        URL-encoded, inviando gli header anti-bot.

        Args:
            query: Nome del prodotto da cercare (es. "Latte").

        Returns:
            Lista di Product trovati. Lista vuota se nessun risultato
            o in caso di errore di rete.
        """
        # 1. Costruzione URL con f-string + URL encoding
        url = self.build_search_url(query)
        print(f"  🔍 [{self.config.nome}] GET {url}")

        # 2. Preparazione header con Referer dinamico
        headers = self.get_headers()
        headers["Referer"] = self._build_referer(query)

        try:
            # 3. Richiesta HTTP reale con requests
            response = requests.get(
                url,
                headers=headers,
                cookies=self.cookies,
                timeout=self.REQUEST_TIMEOUT,
            )
            response.raise_for_status()

            # 4. Parsing della risposta JSON
            data = response.json()
            products_list = data["data"]["products"]

            if not products_list:
                print(f"     ⚠️  Nessun risultato per '{query}'")
                return []

            # 5. Conversione nel formato standardizzato Product
            prodotti: list[Product] = []
            for item in products_list:
                prodotto = Product(
                    nome=query,
                    prezzo=float(item["priceDisplay"]),
                    ean=item.get("barcode"),
                    nome_originale=item.get("name", ""),
                    fuzzy_score=0,  # Verrà calcolato dal TextNormalizer
                )
                prodotti.append(prodotto)

            print(f"     ✅ {len(prodotti)} risultati trovati")
            return prodotti

        except requests.exceptions.Timeout:
            print(f"     ❌ Timeout dopo {self.REQUEST_TIMEOUT}s per '{query}'")
            return []

        except requests.exceptions.ConnectionError:
            print(f"     ❌ Errore di connessione per '{query}' — verifica la rete")
            return []

        except requests.exceptions.HTTPError as e:
            print(f"     ❌ Errore HTTP {e.response.status_code} per '{query}': {e}")
            return []

        except (KeyError, ValueError, TypeError) as e:
            print(f"     ❌ Errore nel parsing della risposta per '{query}': {e}")
            return []

        except requests.exceptions.RequestException as e:
            print(f"     ❌ Errore di rete generico per '{query}': {e}")
            return []
