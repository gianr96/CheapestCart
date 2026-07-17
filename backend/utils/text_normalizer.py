"""
text_normalizer.py — Normalizzazione testuale e fuzzy matching.

Utilizza la libreria 'thefuzz' (successore di FuzzyWuzzy) per la
ricerca approssimata dei prodotti. Risolve il problema fondamentale:
l'utente cerca "Dentifricio" ma il backend restituisce
"Mentadent Dentifricio White System 75ml".

Il flusso è:
1. Normalizzare la stringa (lowercase, no accenti, no punteggiatura)
2. Confrontare con token_sort_ratio (insensibile all'ordine delle parole)
3. Restituire il match migliore solo se supera la soglia minima (65%)
"""

import re
import unicodedata
from typing import Optional

from thefuzz import fuzz

from core.models import Product


class TextNormalizer:
    """Normalizzatore testuale con fuzzy matching per il mapping dei prodotti.

    Metodi statici per la pulizia e il confronto delle stringhe.
    Threshold di default: 65% — bilancia tra precisione e recall.
    """

    @staticmethod
    def normalize(text: str) -> str:
        """Normalizza una stringa per il confronto fuzzy.

        Operazioni applicate in ordine:
        1. Conversione a lowercase
        2. Rimozione degli accenti (NFD decomposition + strip combining chars)
        3. Rimozione della punteggiatura
        4. Collasso degli spazi multipli
        5. Strip degli spazi iniziali/finali

        Args:
            text: Stringa grezza da normalizzare.

        Returns:
            Stringa normalizzata pronta per il confronto.

        Example:
            >>> TextNormalizer.normalize("Dentifricio Mentadent® 75ml!")
            'dentifricio mentadent 75ml'
        """
        # 1. Lowercase
        text = text.lower()

        # 2. Rimozione accenti: decompone i caratteri unicode (es. è -> e + `)
        #    e rimuove i combining marks (categoria 'Mn')
        text = unicodedata.normalize("NFD", text)
        text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")

        # 3. Rimozione punteggiatura: mantiene solo alfanumerici e spazi
        text = re.sub(r"[^\w\s]", " ", text)

        # 4. Collasso spazi multipli
        text = re.sub(r"\s+", " ", text)

        # 5. Strip
        return text.strip()

    @staticmethod
    def find_best_match(
        query: str,
        candidates: list[Product],
        threshold: int = 65,
    ) -> Optional[Product]:
        """Trova il miglior match fuzzy tra la query e una lista di prodotti.

        Usa token_sort_ratio di thefuzz che è insensibile all'ordine
        delle parole: "Dentifricio Mentadent" ≈ "Mentadent Dentifricio".

        Args:
            query: Termine di ricerca dell'utente (es. "Dentifricio").
            candidates: Lista di Product restituiti dallo scraper.
            threshold: Punteggio minimo (0-100) per accettare un match.
                      Default: 65. Sotto questa soglia il prodotto
                      viene considerato non trovato.

        Returns:
            Il Product con il punteggio più alto se supera la soglia,
            oppure None se nessun candidato è sufficientemente simile.
        """
        if not candidates:
            return None

        query_normalized = TextNormalizer.normalize(query)

        best_match: Optional[Product] = None
        best_score: int = 0

        for prodotto in candidates:
            # Confronta la query normalizzata con il nome originale normalizzato
            nome_normalized = TextNormalizer.normalize(prodotto.nome_originale)

            # Strategia di scoring combinata:
            # 1. token_set_ratio (primario): verifica se i token della query
            #    sono un sottoinsieme dei token del candidato.
            #    Gestisce il caso comune: "Ammorbidente" ⊂ "Ammorbidente Concentrato Coccolino..."
            # 2. token_sort_ratio (tiebreaker): ordina i token e confronta.
            #    Più selettivo, rompe i pareggi a favore del nome più simile.
            score_set = fuzz.token_set_ratio(query_normalized, nome_normalized)
            score_sort = fuzz.token_sort_ratio(query_normalized, nome_normalized)

            # Score finale: media pesata (70% set + 30% sort)
            # Il set_ratio domina per catturare le corrispondenze parziali,
            # il sort_ratio discrimina tra candidati con lo stesso set_ratio.
            score = int(score_set * 0.7 + score_sort * 0.3)

            if score > best_score:
                best_score = score
                best_match = prodotto

        # Accetta il match solo se supera la soglia minima
        if best_match is not None and best_score >= threshold:
            # Aggiorna il fuzzy_score nel prodotto selezionato
            best_match.fuzzy_score = best_score
            return best_match

        return None
