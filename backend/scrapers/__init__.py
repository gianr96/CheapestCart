"""
scrapers/__init__.py — Package init per gli scraper.

Importa automaticamente tutti i moduli scraper presenti nella cartella
in modo che i decoratori @ScraperRegistry.register vengano eseguiti
al momento dell'import del package.
"""

# L'import esplicito dei moduli scraper è necessario affinché
# il decoratore @ScraperRegistry.register venga eseguito e le
# classi vengano registrate nel registry.
from scrapers import conad  # noqa: F401
from scrapers import esselunga  # noqa: F401
from scrapers import eurospin  # noqa: F401
