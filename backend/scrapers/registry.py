"""
scrapers/registry.py — Registry centralizzato per gli scraper.

Implementa il pattern Registry con un decoratore @register che permette
l'auto-registrazione delle classi scraper. Per aggiungere un nuovo
supermercato al sistema, basta:

1. Creare un nuovo file in scrapers/
2. Definire una classe che eredita da BaseScraper
3. Decorarla con @ScraperRegistry.register

Il motore di confronto recupera tutti gli scraper registrati tramite
ScraperRegistry.get_all_scrapers().
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scrapers.base_scraper import BaseScraper


class ScraperRegistry:
    """Registry centralizzato per la gestione degli scraper.

    Mantiene un dizionario interno di tutte le classi scraper registrate.
    Ogni classe viene istanziata on-demand quando richiesta dal motore
    di confronto.
    """

    # Dizionario interno: nome_scraper -> classe_scraper
    _registry: dict[str, type["BaseScraper"]] = {}

    @classmethod
    def register(cls, scraper_class: type["BaseScraper"]) -> type["BaseScraper"]:
        """Decoratore per registrare automaticamente una classe scraper.

        Usa il nome della classe come chiave nel registry. Se uno scraper
        con lo stesso nome è già registrato, viene sovrascritto con un
        avviso a console.

        Args:
            scraper_class: La classe scraper da registrare (deve ereditare
                          da BaseScraper).

        Returns:
            La classe scraper originale, inalterata (permette il chaining
            dei decoratori).

        Example:
            @ScraperRegistry.register
            class ConadScraper(BaseScraper):
                ...
        """
        nome = scraper_class.__name__
        if nome in cls._registry:
            print(f"⚠️  Scraper '{nome}' già registrato — verrà sovrascritto.")
        cls._registry[nome] = scraper_class
        return scraper_class

    @classmethod
    def get_all_scrapers(cls) -> list["BaseScraper"]:
        """Istanzia e restituisce tutti gli scraper registrati.

        Ogni classe viene istanziata senza argomenti (la configurazione
        di default è definita all'interno di ogni scraper).

        Returns:
            Lista di istanze di tutti gli scraper registrati.
        """
        return [scraper_class() for scraper_class in cls._registry.values()]

    @classmethod
    def get_scraper(cls, nome: str) -> "BaseScraper | None":
        """Recupera e istanzia uno scraper specifico per nome.

        Args:
            nome: Nome della classe scraper da recuperare.

        Returns:
            Istanza dello scraper richiesto, oppure None se non trovato.
        """
        scraper_class = cls._registry.get(nome)
        if scraper_class is None:
            print(f"❌ Scraper '{nome}' non trovato nel registry.")
            return None
        return scraper_class()

    @classmethod
    def list_registered(cls) -> list[str]:
        """Restituisce i nomi di tutti gli scraper registrati.

        Returns:
            Lista di stringhe con i nomi delle classi registrate.
        """
        return list(cls._registry.keys())

    @classmethod
    def clear(cls) -> None:
        """Svuota il registry. Utile per i test."""
        cls._registry.clear()
