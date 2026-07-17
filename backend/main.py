"""
main.py — Entry point per CheapestCart.

Esegue una simulazione del "Carrello Intelligente" con una lista
della spesa di esempio. Importa i moduli scraper per attivare
l'auto-registrazione nel Registry, poi lancia il motore di confronto.

Uso:
    python main.py
"""

import sys
if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

# ──────────────────────────────────────────────────────────────
# IMPORT CRITICI: l'import del package 'scrapers' attiva i
# decoratori @ScraperRegistry.register in conad.py e esselunga.py
# ──────────────────────────────────────────────────────────────
import scrapers  # noqa: F401 — attiva la registrazione automatica

from core.comparison_engine import ComparisonEngine
from scrapers.registry import ScraperRegistry


def main() -> None:
    """Esegue la simulazione del Carrello Intelligente.

    1. Mostra gli scraper registrati
    2. Definisce una lista della spesa di esempio (4 prodotti)
    3. Lancia il motore di confronto
    4. Stampa i risultati formattati con il vincitore
    """
    # ── Header ──
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║          🛒  CheapestCart — Carrello Intelligente          ║")
    print("║          Motore di Confronto Prezzi GDO                    ║")
    print("╚══════════════════════════════════════════════════════════════╝")

    # ── Verifica scraper registrati ──
    scraper_registrati = ScraperRegistry.list_registered()
    print(f"\n📦 Scraper registrati: {len(scraper_registrati)}")
    for nome in scraper_registrati:
        print(f"   • {nome}")

    # ── Lista della spesa di esempio ──
    lista_spesa: list[str] = [
        "Ammorbidente",
        "Dentifricio",
        "Pasta di semola",
        "Carta igienica",  # Presente solo in Esselunga → testa prodotto mancante
    ]

    print(f"\n🛒 Lista della spesa ({len(lista_spesa)} prodotti):")
    for i, prodotto in enumerate(lista_spesa, 1):
        print(f"   {i}. {prodotto}")

    # ── Avvia il motore di confronto ──
    engine = ComparisonEngine(threshold=80)
    risultati = engine.compare(lista_spesa)

    # ── Stampa i risultati formattati ──
    output = ComparisonEngine.format_results(risultati)
    print(output)


if __name__ == "__main__":
    main()
