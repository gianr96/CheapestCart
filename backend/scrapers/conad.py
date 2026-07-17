"""
scrapers/conad.py — Scraper reale per Conad Spesa Online.

Effettua chiamate HTTP reali verso l'endpoint di autocompletamento
del backend Conad Spesa Online, ottenuto tramite reverse engineering:

    GET https://spesaonline.conad.it/api/ecommerce/it-it.suggestions.json?query={query}

L'endpoint restituisce suggerimenti prodotto in formato JSON con
titolo, codice, prezzo e brand. I cookie (in particolare ecAccess,
che contiene il pointOfServiceId del negozio) sono necessari per
contestualizzare la ricerca al punto vendita corretto.

I cookie vengono letti dal file conad_config.json, generato dal
cookie_harvester.py (Session Manager basato su Playwright).
"""

import json
from pathlib import Path
from urllib.parse import quote

import requests

from core.models import Product, ScraperConfig
from scrapers.base_scraper import BaseScraper
from scrapers.registry import ScraperRegistry


# ──────────────────────────────────────────────────────────────
# Percorso del file di configurazione generato dal Cookie Harvester
# ──────────────────────────────────────────────────────────────
CONFIG_FILE = Path(__file__).resolve().parent.parent / "conad_config.json"


@ScraperRegistry.register
class ConadScraper(BaseScraper):
    """Scraper reale per Conad Spesa Online.

    Interroga l'endpoint di autocompletamento del backend Conad per
    ottenere i suggerimenti prodotto. L'endpoint è stato individuato
    tramite reverse engineering delle richieste del sito spesaonline.conad.it.

    I cookie di sessione vengono letti dinamicamente dal file
    conad_config.json, generato dal cookie_harvester.py.

    Configurazione:
        - Area: Poggiardo (LE)
        - CAP: 73037
        - Point of Service ID: contenuto nel JWT ecAccess
        - Endpoint: /api/ecommerce/it-it.suggestions.json

    Formato risposta API:
        {
            "data": {
                "suggestedProducts": [
                    {
                        "code": "262867",
                        "title": "Latte UHT Parzialmente Scremato ...",
                        "brand": "CONAD",
                        "price": "0,89 €",
                        "quantity": "1 L"
                    },
                    ...
                ]
            }
        }
    """

    # Timeout per le richieste HTTP (in secondi)
    REQUEST_TIMEOUT = 10

    def __init__(self) -> None:
        """Inizializza lo scraper Conad leggendo i cookie da conad_config.json.

        Raises:
            FileNotFoundError: Se il file conad_config.json non esiste.
            ValueError: Se il cookie 'ecAccess' non è presente nel JSON.
        """
        config = ScraperConfig(
            nome="Conad Poggiardo",
            cap="73037",
            store_id="",  # Determinato dinamicamente dal JWT ecAccess
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/148.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "it-IT,it;q=0.9",
            },
        )
        super().__init__(
            config=config,
            base_url="https://spesaonline.conad.it/api/ecommerce",
        )

        # ── Caricamento cookie dal file generato dal Cookie Harvester ──
        config_path = str(CONFIG_FILE)

        if not CONFIG_FILE.exists():
            raise FileNotFoundError(
                f"Cookie mancanti: il file '{config_path}' non esiste. "
                f"Avviare prima il harvester: python cookie_harvester.py"
            )

        with open(CONFIG_FILE, encoding="utf-8") as f:
            conad_config = json.load(f)

        cookies = conad_config.get("cookies", {})

        if "ecAccess" not in cookies:
            raise ValueError(
                f"Il file '{config_path}' non contiene il cookie 'ecAccess'. "
                f"Rieseguire: python cookie_harvester.py"
            )

        self.cookies = cookies


    def build_search_url(self, query: str) -> str:
        """Costruisce l'URL di ricerca con f-string e URL encoding.

        Sovrascrive il metodo della classe base per adattarsi alla
        struttura specifica dell'endpoint Conad.

        Args:
            query: Termine di ricerca (es. "Dentifricio").

        Returns:
            URL completo con la query codificata per l'URL.
        """
        # URL-encode della query per gestire spazi e caratteri speciali
        # (es. "pasta di semola" -> "pasta%20di%20semola")
        encoded_query = quote(query, safe="")
        url = f"{self.base_url}/it-it.suggestions.json?query={encoded_query}"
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
        return f"https://spesaonline.conad.it/search?query={encoded_query}"

    @staticmethod
    def _parse_price(price_str: str) -> float:
        """Converte la stringa prezzo dal formato Conad a float.

        Il backend Conad restituisce il prezzo nel formato italiano:
        "0,89 €" → 0.89

        Args:
            price_str: Stringa prezzo grezza (es. "2,49 €", "12,99€").

        Returns:
            Prezzo come float.

        Raises:
            ValueError: Se la stringa non è convertibile.
        """
        # Rimuove il simbolo €, spazi e caratteri non numerici residui
        cleaned = price_str.replace("€", "").replace("\xa0", "").strip()
        # Sostituisce la virgola decimale italiana con il punto
        cleaned = cleaned.replace(",", ".")
        return float(cleaned)

    def search_product(self, query: str) -> list[Product]:
        """Cerca un prodotto sul backend reale di Conad Spesa Online.

        Effettua una GET all'endpoint di autocompletamento con la query
        URL-encoded, inviando gli header anti-bot e i cookie di sessione.

        Args:
            query: Nome del prodotto da cercare (es. "Dentifricio").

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
            suggested_products = data.get("data", {}).get("suggestedProducts", [])

            if not suggested_products:
                print(f"     ⚠️  Nessun risultato per '{query}'")
                return []

            # 5. Conversione nel formato standardizzato Product
            prodotti: list[Product] = []
            for item in suggested_products:
                try:
                    prezzo = self._parse_price(item.get("price", "0"))
                except ValueError:
                    # Se il prezzo non è parsabile, skippa il prodotto
                    print(f"     ⚠️  Prezzo non valido per '{item.get('title', '?')}', ignorato")
                    continue

                prodotto = Product(
                    nome=query,
                    prezzo=prezzo,
                    ean=item.get("code"),  # code è l'ID/EAN del prodotto
                    nome_originale=item.get("title", ""),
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

        except (KeyError, ValueError) as e:
            print(f"     ❌ Errore nel parsing della risposta per '{query}': {e}")
            return []

        except requests.exceptions.RequestException as e:
            print(f"     ❌ Errore di rete generico per '{query}': {e}")
            return []
