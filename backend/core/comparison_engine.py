"""
comparison_engine.py — Motore di confronto centrale.

Orchestratore principale del sistema CheapestCart.
Recupera tutti gli scraper dal Registry, interroga ciascuno per ogni
prodotto della lista della spesa, applica il fuzzy matching e calcola
il carrello totale più economico.

Flusso:
1. Recupera tutti gli scraper registrati dal ScraperRegistry
2. Per ogni supermercato, per ogni prodotto della lista:
   a. Chiama scraper.search_product(query)
   b. Usa TextNormalizer.find_best_match() per selezionare il miglior candidato
   c. Se trovato → aggiunge ai prodotti_trovati
   d. Se non trovato → aggiunge ai prodotti_mancanti
3. Calcola il totale per ogni supermercato
4. Ordina i risultati per prezzo crescente
5. Il primo della lista è il vincitore
"""

from core.models import CartResult
from scrapers.registry import ScraperRegistry
from utils.text_normalizer import TextNormalizer


class ComparisonEngine:
    """Motore di confronto centrale per i carrelli della spesa.

    Coordina gli scraper, il fuzzy matching e il calcolo dei totali
    per determinare il supermercato più economico.

    Attributes:
        scrapers: Lista degli scraper istanziati dal Registry.
        threshold: Soglia minima per il fuzzy matching (0-100).
    """

    def __init__(self, threshold: int = 80) -> None:
        """Inizializza il motore con tutti gli scraper registrati.

        Args:
            threshold: Soglia minima per il fuzzy matching.
                      Prodotti sotto questa soglia vengono scartati.
        """
        self.scrapers = ScraperRegistry.get_all_scrapers()
        self.threshold = threshold

        if not self.scrapers:
            print("⚠️  Nessuno scraper registrato! Verifica gli import.")

    def compare(self, shopping_list: list[str]) -> list[CartResult]:
        """Confronta i prezzi della lista della spesa su tutti i supermercati.

        Per ogni supermercato registrato:
        1. Interroga il catalogo per ogni prodotto
        2. Applica il fuzzy matching per trovare il miglior candidato
        3. Gestisce i prodotti mancanti
        4. Calcola il totale del carrello

        Args:
            shopping_list: Lista di nomi di prodotti da cercare
                          (es. ["Ammorbidente", "Dentifricio", "Pasta"]).

        Returns:
            Lista di CartResult ordinata per totale_carrello crescente.
            Il primo elemento è il supermercato più economico.
        """
        risultati: list[CartResult] = []

        for scraper in self.scrapers:
            print(f"\n{'='*60}")
            print(f"📍 Ricerca su: {scraper.get_name()}")
            print(f"{'='*60}")

            cart = CartResult(nome_supermercato=scraper.get_name())

            for prodotto_query in shopping_list:
                print(f"\n  🛒 Cercando: '{prodotto_query}'...")

                # 1. Interroga lo scraper per ottenere i candidati
                candidati = scraper.search_product(prodotto_query)

                # 2. Applica il fuzzy matching per trovare il miglior match
                best_match = TextNormalizer.find_best_match(
                    query=prodotto_query,
                    candidates=candidati,
                    threshold=self.threshold,
                )

                if best_match is not None:
                    # Prodotto trovato con match sufficiente
                    cart.prodotti_trovati.append(best_match)
                    print(
                        f"     ✅ Match: {best_match.nome_originale} "
                        f"— €{best_match.prezzo:.2f} "
                        f"(fuzzy: {best_match.fuzzy_score}%)"
                    )
                else:
                    # Prodotto non trovato o match troppo basso
                    cart.prodotti_mancanti.append(prodotto_query)
                    print(f"     ❌ Nessun match valido per '{prodotto_query}'")

            # 3. Calcola il totale e il flag di completezza
            cart.calcola_totale()
            risultati.append(cart)

        # 4. Ordina per totale crescente (il più economico prima)
        risultati.sort(key=lambda c: c.totale_carrello)

        return risultati

    def get_cheapest(self, shopping_list: list[str]) -> CartResult:
        """Restituisce direttamente il carrello più economico.

        Shortcut per compare()[0].

        Args:
            shopping_list: Lista di nomi di prodotti da cercare.

        Returns:
            Il CartResult con il totale più basso.

        Raises:
            ValueError: Se non ci sono scraper registrati.
        """
        risultati = self.compare(shopping_list)
        if not risultati:
            raise ValueError("Nessun risultato: verifica che gli scraper siano registrati.")
        return risultati[0]

    @staticmethod
    def format_results(risultati: list[CartResult]) -> str:
        """Formatta i risultati del confronto in una stringa leggibile.

        Produce un output strutturato per la console con:
        - Sezione per ogni supermercato
        - Tabella prodotti trovati (nome, prezzo, EAN, fuzzy score)
        - Lista prodotti mancanti
        - Totale carrello
        - Dichiarazione del vincitore

        Args:
            risultati: Lista di CartResult (già ordinata per prezzo).

        Returns:
            Stringa formattata pronta per la stampa a console.
        """
        if not risultati:
            return "❌ Nessun risultato disponibile."

        lines: list[str] = []
        separator = "═" * 62

        lines.append(f"\n{separator}")
        lines.append("  📊  RISULTATI CONFRONTO CARRELLI")
        lines.append(separator)

        for i, cart in enumerate(risultati):
            # Medaglia per il vincitore
            posizione = "🥇" if i == 0 else "🥈" if i == 1 else "🥉" if i == 2 else f"#{i+1}"
            stato = "✅ COMPLETO" if cart.is_completo else "⚠️  INCOMPLETO"

            lines.append(f"\n  {posizione} {cart.nome_supermercato} — {stato}")
            lines.append(f"  {'─'*56}")

            # Tabella prodotti trovati
            if cart.prodotti_trovati:
                lines.append(f"  {'Prodotto':<40} {'Prezzo':>8} {'Match':>6}")
                lines.append(f"  {'─'*40} {'─'*8} {'─'*6}")
                for p in cart.prodotti_trovati:
                    nome_troncato = p.nome_originale[:38] + ".." if len(p.nome_originale) > 40 else p.nome_originale
                    lines.append(
                        f"  {nome_troncato:<40} €{p.prezzo:>6.2f} {p.fuzzy_score:>4}%"
                    )

            # Prodotti mancanti
            if cart.prodotti_mancanti:
                lines.append(f"\n  ⚠️  Prodotti mancanti:")
                for mancante in cart.prodotti_mancanti:
                    lines.append(f"     • {mancante}")

            # Totale
            lines.append(f"\n  💰 TOTALE: €{cart.totale_carrello:.2f}")

        # Vincitore
        vincitore = risultati[0]
        lines.append(f"\n{separator}")
        lines.append(
            f"  🏆 VINCITORE: {vincitore.nome_supermercato} "
            f"con €{vincitore.totale_carrello:.2f}"
        )
        if not vincitore.is_completo:
            lines.append(
                f"     ⚠️  Attenzione: il carrello vincitore è incompleto "
                f"({len(vincitore.prodotti_mancanti)} prodotti mancanti)"
            )

        # Risparmio rispetto al secondo classificato (se esiste)
        if len(risultati) > 1:
            secondo = risultati[1]
            risparmio = secondo.totale_carrello - vincitore.totale_carrello
            if risparmio > 0:
                lines.append(
                    f"     💸 Risparmio rispetto a {secondo.nome_supermercato}: "
                    f"€{risparmio:.2f}"
                )

        lines.append(separator)

        return "\n".join(lines)
