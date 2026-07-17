"""
models.py — Modelli dati standardizzati per CheapestCart.

Definisce le strutture dati condivise tra tutti i componenti del sistema:
scraper, motore di confronto e output finale.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Product:
    """Rappresenta un singolo prodotto trovato da uno scraper.

    Attributes:
        nome: Nome del prodotto normalizzato o come cercato dall'utente.
        prezzo: Prezzo in euro del prodotto.
        ean: Codice EAN/barcode del prodotto (opzionale, non tutti i backend lo forniscono).
        nome_originale: Nome esatto restituito dal backend del supermercato,
                        prima di qualsiasi normalizzazione.
        fuzzy_score: Punteggio di matching (0-100) tra la query dell'utente
                     e il nome_originale. Calcolato dal TextNormalizer.
    """
    nome: str
    prezzo: float
    ean: Optional[str] = None
    nome_originale: str = ""
    fuzzy_score: int = 0

    def __repr__(self) -> str:
        ean_str = f" [EAN: {self.ean}]" if self.ean else ""
        return f"{self.nome_originale} — €{self.prezzo:.2f}{ean_str} (match: {self.fuzzy_score}%)"


@dataclass
class CartResult:
    """Risultato del carrello per un singolo supermercato.

    Attributes:
        nome_supermercato: Nome identificativo del supermercato.
        prodotti_trovati: Lista dei prodotti trovati con successo.
        prodotti_mancanti: Lista dei nomi dei prodotti non trovati nel catalogo.
        totale_carrello: Somma dei prezzi di tutti i prodotti trovati.
        is_completo: True se tutti i prodotti della lista sono stati trovati.
    """
    nome_supermercato: str
    prodotti_trovati: list[Product] = field(default_factory=list)
    prodotti_mancanti: list[str] = field(default_factory=list)
    totale_carrello: float = 0.0
    is_completo: bool = True

    def calcola_totale(self) -> None:
        """Ricalcola il totale del carrello e il flag di completezza."""
        self.totale_carrello = sum(p.prezzo for p in self.prodotti_trovati)
        self.is_completo = len(self.prodotti_mancanti) == 0


@dataclass
class ScraperConfig:
    """Configurazione per un modulo scraper.

    Contiene tutti i parametri necessari per identificare un punto vendita
    e costruire le richieste HTTP verso il suo backend.

    Attributes:
        nome: Nome identificativo del supermercato/punto vendita.
        cap: Codice di Avviamento Postale dell'area di ricerca.
        store_id: ID univoco del punto vendita nel sistema del supermercato.
        headers: Dizionario di header HTTP per le richieste
                 (User-Agent, Accept, ecc. per eludere blocchi basilari).
    """
    nome: str
    cap: str = ""
    store_id: str = ""
    headers: dict = field(default_factory=lambda: {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://www.example.com/",
    })
