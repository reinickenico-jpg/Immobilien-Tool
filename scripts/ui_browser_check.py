"""Browser-Smoke-Test; Screenshots dienen der visuellen Review, nicht als Pixelbaseline.

Phase 1: leeres Dashboard. Phase 2: Beispielobjekte gespeichert – keine Kennzahl und kein Knopf darf abgeschnitten
sein (Roadmap #23: Werte mit „…“ am Kartenrand). Phase 3: jede Seite der gruppierten Navigation per Klick öffnen.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8501"
ROOT = Path(__file__).resolve().parents[1]

# Prüft Kennzahlkarten und Knöpfe auf abgeschnittenen Inhalt
ABGESCHNITTEN_JS = """() => [...document.querySelectorAll(
        '[data-testid="stMain"] [data-testid="stMetric"], [data-testid="stMain"] [data-testid="stButton"] button')]
    .filter(m => [...m.querySelectorAll('*')].some(e => e.scrollWidth > e.clientWidth + 1))
    .map(m => m.innerText.replace(/\\n+/g, ' | '))"""


def beispiele_speichern() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    from realestate.config import default_assumptions
    from realestate.models import Property
    from realestate.pfade import daten_ordner
    from realestate.pipeline import run
    from realestate.storage import Storage

    db = Storage(daten_ordner() / "immo.sqlite")
    ass = default_assumptions()
    beispiele = json.loads((ROOT / "data" / "examples.json").read_text(encoding="utf-8"))
    for roh in beispiele:
        prop = Property.model_validate(roh)
        pid = db.save_property(prop)
        db.save_analysis(pid, prop, ass, run(prop, ass, mit_prognose=False).to_dict(), "UI-Test")
    return len(beispiele)


def seiten_rundgang(browser, out: Path) -> list[str]:  # noqa: ANN001
    """Alle Bereiche per Klick in der Navigation, ihre Seiten über den Umschalter (Session-State bleibt erhalten)."""
    sys.path.insert(0, str(ROOT / "src"))
    from realestate import design

    fehler = []
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(URL)
    nav = page.locator('[data-testid="stSidebarNav"]')
    nav.wait_for(timeout=60000)
    links = nav.locator("a")
    if links.count() != len(design.BEREICHE):
        fehler.append(f"Navigation zeigt {links.count()} statt {len(design.BEREICHE)} Bereiche")
    for bereich, liste in design.NAVIGATION.items():
        nav.get_by_role("link", name=bereich, exact=True).click()
        page.wait_for_timeout(2500)
        for s in liste:
            if design.mehrseitig(bereich):  # Seite im Umschalter oben wählen
                page.locator('[data-testid="stButtonGroup"] button').filter(has_text=s.titel).first.click()
                page.wait_for_timeout(2500)
            if page.locator('[data-testid="stException"]').count():
                fehler.append(f"Seite {s.titel}: Exception")
            page.screenshot(path=str(out / f"seite-{s.pfad}.png"))
    page.close()
    return fehler


def main():
    if not os.environ.get("IMMO_DATEN"):
        raise RuntimeError("IMMO_DATEN muss auf einen isolierten Testordner zeigen.")
    out = Path("ui-screenshots")
    out.mkdir(exist_ok=True)
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.headless=true",
            "--server.address=127.0.0.1",
            "--server.port=8501",
        ]
    )
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(URL + "/_stcore/health", timeout=2) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("Streamlit nicht erreichbar")
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width in (1440, 1024, 390):
                for theme in ("light", "dark"):
                    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)
                    page.goto(URL)
                    page.get_by_role("heading", name="Übersicht").wait_for(timeout=60000)
                    page.get_by_text("Noch keine Objekte gespeichert", exact=False).wait_for()
                    page.screenshot(path=str(out / f"dashboard-leer-{width}-{theme}.png"), full_page=True)
                    assert page.locator('[data-testid="stException"]').count() == 0
                    page.close()
            print(f"{beispiele_speichern()} Beispielobjekte gespeichert")
            fehler = []
            for width in (1440, 1024, 390):
                for theme in ("light", "dark"):
                    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=theme)
                    page.goto(URL)
                    page.locator('[data-testid="stMetric"]').first.wait_for(timeout=60000)
                    page.wait_for_timeout(1500)
                    page.screenshot(path=str(out / f"dashboard-{width}-{theme}.png"), full_page=True)
                    assert page.locator('[data-testid="stException"]').count() == 0
                    fehler += [f"{width}px/{theme}: {t}" for t in page.evaluate(ABGESCHNITTEN_JS)]
                    page.close()
            fehler += seiten_rundgang(browser, out)
            browser.close()
            assert not fehler, "Fehler:\n" + "\n".join(fehler)
    finally:
        proc.terminate()
        proc.wait(timeout=15)


if __name__ == "__main__":
    main()
