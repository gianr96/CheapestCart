"""
cookie_harvester.py — Session Manager per Conad Spesa Online.

Script standalone basato su Playwright (sync API) che:
1. Apre Chromium e naviga su https://spesaonline.conad.it
2. Accetta eventuali banner dei cookie
3. Seleziona il punto vendita per il CAP 73037 (Poggiardo)
4. Estrae i cookie di sessione (ecAccess JWT, ecServerUUID, ecc.)
5. Salva tutto in conad_config.json

Uso:
    python scripts/cookie_harvester.py              # Modalità headless (produzione)
    python scripts/cookie_harvester.py --visible    # Modalità non-headless (debug)
"""

import argparse
import json
import sys
if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import (
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

# ──────────────────────────────────────────────────────────────
# Costanti di configurazione
# ──────────────────────────────────────────────────────────────
CONAD_URL = "https://spesaonline.conad.it"
TARGET_CAP = "73037"
TARGET_CITY = "Poggiardo"
# Il file di configurazione viene salvato nella root del progetto (una directory sopra scripts/)
CONFIG_FILE = Path(__file__).resolve().parent.parent / "conad_config.json"

# Cookie rilevanti da estrarre
RELEVANT_COOKIES = {"ecAccess", "ecServerUUID", "ecSess", "ecRoute", "ecCooperative"}

# Timeout globali (ms)
NAVIGATION_TIMEOUT = 30_000
ACTION_TIMEOUT = 15_000
STORE_SETTLE_TIMEOUT = 20_000


def _log(msg: str) -> None:
    """Logging con timestamp."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"  [{timestamp}] {msg}")


def _accept_cookie_banner(page: Page) -> None:
    """Accetta il banner dei cookie se presente.

    Prova diversi selettori generici usati comunemente dai CMP
    (Consent Management Platforms) italiani.
    """
    _log("🍪 Cerco banner dei cookie...")

    # Lista di selettori generici per bottoni "Accetta" nei CMP
    accept_selectors = [
        # OneTrust (usato da Conad)
        "button#onetrust-accept-btn-handler",
        # Selettori generici per CMP italiani
        "button:has-text('Accetta tutti')",
        "button:has-text('Accetta tutto')",
        "button:has-text('Accetta')",
        "button:has-text('Accept All')",
        "button:has-text('Accept')",
        # Selettori per ID/classe comuni
        "[id*='accept']",
        "[class*='accept-all']",
    ]

    for selector in accept_selectors:
        try:
            btn = page.locator(selector).first
            if btn.is_visible(timeout=2_000):
                btn.click(timeout=ACTION_TIMEOUT)
                _log(f"   ✅ Banner accettato con selettore: {selector}")
                page.wait_for_timeout(1_000)
                return
        except (PlaywrightTimeoutError, Exception):
            continue

    _log("   ℹ️  Nessun banner cookie trovato (o già accettato)")


def _select_store(page: Page) -> None:
    """Seleziona il punto vendita per il CAP target.

    Interagisce con la UI di selezione località di Conad:
    1. Clicca sul selettore della località / bottone di cambio negozio
    2. Inserisce il CAP nel campo di ricerca
    3. Seleziona il punto vendita dalla lista risultati
    """
    _log(f"📍 Selezione punto vendita per CAP {TARGET_CAP} ({TARGET_CITY})...")

    # ── Step 1: Apri il modale di selezione negozio ──
    # Conad mostra un modale iniziale o un bottone per cambiare negozio
    store_trigger_selectors = [
        # Bottone/link nella hero o nel modale iniziale
        "button:has-text('Inizia la spesa')",
        "button:has-text('Scegli il negozio')",
        "button:has-text('Cambia negozio')",
        "a:has-text('Inizia la spesa')",
        "a:has-text('Scegli il negozio')",
        # Selettori per la barra di località
        "[data-testid='store-selector']",
        "[class*='store-selector']",
        "[class*='location']",
        # Generico: cerca il primo elemento cliccabile correlato
        ".delivery-type-selector button",
        "[class*='delivery'] button",
    ]

    trigger_clicked = False
    for selector in store_trigger_selectors:
        try:
            el = page.locator(selector).first
            if el.is_visible(timeout=3_000):
                el.click(timeout=ACTION_TIMEOUT)
                _log(f"   ✅ Trigger negozio cliccato: {selector}")
                page.wait_for_timeout(2_000)
                trigger_clicked = True
                break
        except (PlaywrightTimeoutError, Exception):
            continue

    if not trigger_clicked:
        _log("   ⚠️  Nessun trigger trovato, provo a cercare direttamente il campo CAP...")

    # ── Step 2: Trova e compila il campo di ricerca CAP/indirizzo ──
    cap_input_selectors = [
        "input[placeholder*='CAP']",
        "input[placeholder*='cap']",
        "input[placeholder*='indirizzo']",
        "input[placeholder*='Indirizzo']",
        "input[placeholder*='città']",
        "input[placeholder*='Cerca']",
        "input[placeholder*='cerca']",
        "input[type='text'][class*='search']",
        "input[type='text'][class*='address']",
        "input[type='search']",
        # Generico: qualsiasi input text visibile nel modale
        "[class*='modal'] input[type='text']",
        "[class*='dialog'] input[type='text']",
        "[role='dialog'] input[type='text']",
    ]

    cap_filled = False
    for selector in cap_input_selectors:
        try:
            inp = page.locator(selector).first
            if inp.is_visible(timeout=3_000):
                inp.click(timeout=ACTION_TIMEOUT)
                inp.fill(TARGET_CAP)
                _log(f"   ✅ CAP '{TARGET_CAP}' inserito in: {selector}")
                page.wait_for_timeout(2_000)
                cap_filled = True
                break
        except (PlaywrightTimeoutError, Exception):
            continue

    if not cap_filled:
        _log("   ❌ Impossibile trovare il campo di input per il CAP")
        raise RuntimeError(
            f"Campo di input CAP non trovato. "
            f"Rilanciare con --visible per debug."
        )

    # ── Step 3: Seleziona il risultato dalla lista ──
    # Dopo aver inserito il CAP, Conad mostra una lista di negozi
    _log(f"   🔎 Cerco il punto vendita nell'area di {TARGET_CITY}...")

    # Aspetta che i risultati appaiano
    page.wait_for_timeout(2_000)

    # Prova a cliccare su un risultato che contiene il nome della città o il CAP
    result_selectors = [
        f"text={TARGET_CITY}",
        f"text={TARGET_CAP}",
        "[class*='store-result'] >> nth=0",
        "[class*='store-item'] >> nth=0",
        "[class*='suggestion'] >> nth=0",
        "[class*='result'] li >> nth=0",
        "ul[class*='list'] li >> nth=0",
    ]

    result_clicked = False
    for selector in result_selectors:
        try:
            el = page.locator(selector).first
            if el.is_visible(timeout=3_000):
                el.click(timeout=ACTION_TIMEOUT)
                _log(f"   ✅ Risultato selezionato: {selector}")
                page.wait_for_timeout(2_000)
                result_clicked = True
                break
        except (PlaywrightTimeoutError, Exception):
            continue

    if not result_clicked:
        _log("   ⚠️  Nessun risultato cliccabile trovato, provo con il primo elemento disponibile...")
        try:
            # Fallback: cerca qualsiasi elemento che sembra un risultato
            page.locator("[role='option']").first.click(timeout=ACTION_TIMEOUT)
            _log("   ✅ Risultato selezionato con fallback [role='option']")
            page.wait_for_timeout(2_000)
        except (PlaywrightTimeoutError, Exception):
            _log("   ⚠️  Nessun risultato selezionabile, proseguo comunque...")

    # ── Step 4: Conferma la selezione se necessario ──
    confirm_selectors = [
        "button:has-text('Conferma')",
        "button:has-text('Seleziona')",
        "button:has-text('Vai')",
        "button:has-text('Prosegui')",
        "button:has-text('Continua')",
        "button[type='submit']",
    ]

    for selector in confirm_selectors:
        try:
            btn = page.locator(selector).first
            if btn.is_visible(timeout=2_000):
                btn.click(timeout=ACTION_TIMEOUT)
                _log(f"   ✅ Conferma cliccata: {selector}")
                page.wait_for_timeout(2_000)
                break
        except (PlaywrightTimeoutError, Exception):
            continue


def _wait_for_session_cookies(page: Page) -> dict:
    """Attende che i cookie di sessione (in particolare ecAccess) siano disponibili.

    Returns:
        Dizionario con i cookie estratti.

    Raises:
        RuntimeError: Se ecAccess non viene trovato entro il timeout.
    """
    _log("⏳ Attendo cookie di sessione (ecAccess)...")

    max_attempts = 10
    wait_interval = 2_000  # ms

    for attempt in range(1, max_attempts + 1):
        cookies = page.context.cookies()
        cookie_dict = {c["name"]: c["value"] for c in cookies if c["name"] in RELEVANT_COOKIES}

        if "ecAccess" in cookie_dict:
            _log(f"   ✅ ecAccess trovato al tentativo {attempt}/{max_attempts}")
            _log(f"   📦 Cookie estratti: {', '.join(cookie_dict.keys())}")
            return cookie_dict

        _log(f"   ⏳ Tentativo {attempt}/{max_attempts} — ecAccess non ancora presente...")
        page.wait_for_timeout(wait_interval)

    # Se arriviamo qui, ecAccess non è stato trovato
    all_cookies = page.context.cookies()
    all_names = [c["name"] for c in all_cookies]
    raise RuntimeError(
        f"Cookie ecAccess non trovato dopo {max_attempts} tentativi. "
        f"Cookie presenti: {all_names}. "
        f"Rilanciare con --visible per debug."
    )


def _save_config(cookies: dict) -> None:
    """Salva i cookie e metadati nel file di configurazione JSON.

    Il file conad_config.json avrà la struttura:
    {
        "cookies": { "ecAccess": "...", "ecServerUUID": "...", ... },
        "harvested_at": "2026-06-19T12:30:00+00:00",
        "cap": "73037",
        "city": "Poggiardo"
    }
    """
    config = {
        "cookies": cookies,
        "harvested_at": datetime.now(timezone.utc).isoformat(),
        "cap": TARGET_CAP,
        "city": TARGET_CITY,
    }

    CONFIG_FILE.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    _log(f"💾 Configurazione salvata in: {CONFIG_FILE}")
    _log(f"   📋 Cookie salvati: {list(cookies.keys())}")

    # Mostra un'anteprima troncata di ecAccess
    ec_access = cookies.get("ecAccess", "")
    if ec_access:
        _log(f"   🔑 ecAccess (troncato): {ec_access[:60]}...")


def harvest(*, headless: bool = True) -> dict:
    """Esegue il flusso completo di harvesting dei cookie.

    Args:
        headless: Se True, il browser viene avviato in modalità headless.
                  Passare False per il debug visivo.

    Returns:
        Dizionario con i cookie estratti.

    Raises:
        RuntimeError: Se il processo di harvesting fallisce.
    """
    _log(f"🚀 Avvio Cookie Harvester (headless={headless})")
    _log(f"   🎯 Target: {CONAD_URL}")
    _log(f"   📍 CAP: {TARGET_CAP} ({TARGET_CITY})")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )

        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            locale="it-IT",
            timezone_id="Europe/Rome",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/148.0.0.0 Safari/537.36"
            ),
        )

        page = context.new_page()
        page.set_default_timeout(NAVIGATION_TIMEOUT)

        try:
            # 1. Navigazione iniziale
            _log("🌐 Navigazione verso Conad Spesa Online...")
            page.goto(CONAD_URL, wait_until="domcontentloaded")
            page.wait_for_timeout(3_000)  # Attesa stabilizzazione pagina
            _log("   ✅ Pagina caricata")

            # 2. Gestione banner cookie
            _accept_cookie_banner(page)

            # 3. Selezione punto vendita (SEMI-AUTOMATICA)
            # _select_store(page)
            print(f"\n🛑 INTERVENTO MANUALE RICHIESTO:")
            print(f"   Seleziona manualmente il punto vendita per {TARGET_CAP} ({TARGET_CITY}) nel browser.")
            print(f"   Hai 150 secondi di tempo (2 minuti e mezzo)...\n")
            page.wait_for_timeout(150000)

            # 4. Attesa e raccolta cookie di sessione
            page.wait_for_timeout(3_000)  # Attesa stabilizzazione dopo selezione
            cookies = _wait_for_session_cookies(page)

            # 5. Salvataggio configurazione
            _save_config(cookies)

            _log("🎉 Harvesting completato con successo!")
            return cookies

        except Exception as e:
            _log(f"❌ Errore durante l'harvesting: {e}")
            raise

        finally:
            browser.close()
            _log("🔒 Browser chiuso")


def main() -> None:
    """Entry point dello script con parsing degli argomenti."""
    parser = argparse.ArgumentParser(
        description="Cookie Harvester per Conad Spesa Online",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Esempi:\n"
            "  python scripts/cookie_harvester.py              # Headless (produzione)\n"
            "  python scripts/cookie_harvester.py --visible    # Visibile (debug)\n"
        ),
    )
    parser.add_argument(
        "--visible",
        action="store_true",
        help="Avvia il browser in modalità visibile per il debug",
    )

    args = parser.parse_args()

    try:
        harvest(headless=not args.visible)
    except RuntimeError as e:
        print(f"\n❌ ERRORE FATALE: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n⚠️  Interrotto dall'utente")
        sys.exit(130)


if __name__ == "__main__":
    main()
