"""
scrapers/base_scraper.py — Classe astratta base per tutti gli scraper.

Definisce l'interfaccia comune che ogni modulo scraper deve implementare.
Ogni supermercato ha il proprio scraper che eredita da BaseScraper e
implementa il metodo search_product().

L'uso delle f-string per la costruzione degli URL è obbligatorio e
viene dimostrato nel metodo helper build_search_url().
"""

from abc import ABC, abstractmethod

from core.models import Product, ScraperConfig


class BaseScraper(ABC):
    """Classe astratta base per tutti gli scraper di supermercati.

    Ogni scraper concreto deve:
    1. Definire una config di default nel proprio __init__
    2. Implementare search_product() per interrogare il backend
    3. Usare f-string per la costruzione dinamica degli URL

    Attributes:
        config: Configurazione del punto vendita (nome, CAP, store_id, headers).
        base_url: URL base dell'API del supermercato.
    """

    def __init__(self, config: ScraperConfig, base_url: str = "") -> None:
        """Inizializza lo scraper con la configurazione del punto vendita.

        Args:
            config: Istanza di ScraperConfig con i parametri del punto vendita.
            base_url: URL base dell'API del supermercato.
        """
        self.config = config
        self.base_url = base_url

    @abstractmethod
    def search_product(self, query: str) -> list[Product]:
        """Cerca un prodotto nel catalogo del supermercato.

        Ogni scraper concreto implementa questa logica in base al
        backend specifico del supermercato (API JSON, scraping HTML, ecc.).

        Args:
            query: Nome del prodotto da cercare (es. "Dentifricio").

        Returns:
            Lista di Product trovati che corrispondono alla query.
            Lista vuota se nessun prodotto è stato trovato.
        """
        ...

    def get_name(self) -> str:
        """Restituisce il nome identificativo del supermercato.

        Returns:
            Il nome del supermercato dalla configurazione.
        """
        return self.config.nome

    def build_search_url(self, query: str) -> str:
        """Costruisce l'URL di ricerca con f-string per l'iniezione dinamica.

        Utilizza rigorosamente le f-string per iniettare le variabili
        dinamiche (store_id, cap, query) nell'URL dell'endpoint.

        Args:
            query: Il termine di ricerca da iniettare nell'URL.

        Returns:
            URL completo con tutti i parametri dinamici iniettati.
        """
        store_id = self.config.store_id
        cap = self.config.cap
        # F-string per l'iniezione dinamica di tutte le variabili
        url = f"{self.base_url}/stores/{store_id}/products?q={query}&cap={cap}"
        return url

    def get_headers(self) -> dict:
        """Restituisce gli header HTTP configurati per le richieste.

        Gli header includono User-Agent e altri campi necessari per
        eludere blocchi basilari anti-bot.

        Returns:
            Dizionario degli header HTTP.
        """
        return self.config.headers

    def __repr__(self) -> str:
        return (
            f"<{self.__class__.__name__} "
            f"store='{self.config.nome}' "
            f"cap={self.config.cap}>"
        )
