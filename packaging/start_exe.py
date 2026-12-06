"""Startpunkt der Windows-Version (Immobilien-Tool.exe).

Startet die Streamlit-App ohne installiertes Python. Die Daten (Datenbank, Dokumente) liegen NICHT im
Programmordner, sondern unter <Benutzerordner>/Immobilien-Tool/daten – so bleiben sie bei einem Update erhalten.
Übernommen aus QT-Tool (packaging/start_exe.py) und angepasst.
"""

from __future__ import annotations

import ast
import importlib
import os
import sys
from pathlib import Path

from streamlit.web import cli as streamlit_cli


def programmordner() -> Path:
    """Ordner mit app.py – im gepackten Programm der Entpack-Ordner von PyInstaller."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def keine_email_abfrage() -> None:
    """Streamlit fragt beim allerersten Start nach einer E-Mail und blockiert dabei. Leere Angabe hinterlegen."""
    datei = Path.home() / ".streamlit" / "credentials.toml"
    if not datei.exists():
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_text('[general]\nemail = ""\n', encoding="utf-8")


def fehlende_module(app: Path) -> list[str]:
    """Prüft, ob sich alle Module importieren lassen, die app.py benötigt (fängt Baufehler vor dem Start ab)."""
    baum = ast.parse(app.read_text(encoding="utf-8"))
    namen = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.ImportFrom) and knoten.module and knoten.level == 0:
            namen.add(knoten.module)
        elif isinstance(knoten, ast.Import):
            namen.update(a.name for a in knoten.names)
    fehlend = []
    for name in sorted(namen):
        try:
            importlib.import_module(name)
        except Exception as e:  # noqa: BLE001 – jeder Fehler beim Import ist ein Baufehler
            fehlend.append(f"{name} ({type(e).__name__}: {e})")
    return fehlend


def funktionstest() -> list[str]:
    """Führt Funktionen aus, die Module erst bei Bedarf nachladen – ein unvollständiger Bau fällt so im
    Selbsttest auf und nicht erst beim Nutzer."""
    fehler = []
    try:
        import pandas as pd

        pd.DataFrame({"x": [1.5]}).style.format("{:.2f}").to_html()
    except Exception as e:  # noqa: BLE001
        fehler.append(f"Tabellen-Darstellung ({type(e).__name__}: {e})")
    try:
        import plotly.graph_objects as go

        go.Figure(go.Scattermap(lat=[50.0], lon=[10.0])).to_json()
    except Exception as e:  # noqa: BLE001
        fehler.append(f"Diagramme/Karte ({type(e).__name__}: {e})")
    try:
        from realestate.config import default_assumptions
        from realestate.models import Property, RentType, Unit
        from realestate.pipeline import run

        p = Property(
            kaufpreis=79000,
            bundesland="Sachsen",
            provision_quote=0.0357,
            units=[Unit(vermietet=True, ist_miete=510, mietart=RentType.KALT)],
        )
        if run(p, default_assumptions()).fin.darlehen is None:
            fehler.append("Rechenkern liefert kein Ergebnis")
    except Exception as e:  # noqa: BLE001
        fehler.append(f"Rechenkern/Konfiguration ({type(e).__name__}: {e})")
    try:
        import io

        from pypdf import PdfWriter

        w = PdfWriter()
        w.add_blank_page(100, 100)
        buf = io.BytesIO()
        w.write(buf)
        from realestate.extract import pdf_text

        pdf_text(buf.getvalue())
    except Exception as e:  # noqa: BLE001
        fehler.append(f"PDF lesen ({type(e).__name__}: {e})")
    try:
        import pypdfium2 as pdfium  # Seiten als Bild für die Texterkennung gescannter PDFs

        pdfium.PdfDocument(buf.getvalue())[0].render(scale=0.5).to_pil()
    except Exception as e:  # noqa: BLE001
        fehler.append(f"PDF-Seiten für Texterkennung ({type(e).__name__}: {e})")
    try:
        from realestate.extract import html_to_text

        html_to_text("<html><body><p>Kaufpreis 1 €</p></body></html>")
    except Exception as e:  # noqa: BLE001
        fehler.append(f"HTML lesen ({type(e).__name__}: {e})")
    return fehler


def main() -> int:
    app = programmordner() / "app.py"
    sys.path.insert(0, str(programmordner()))
    fehlend = fehlende_module(app)
    if "--selbsttest" in sys.argv:  # für den automatischen Test nach dem Bau
        fehlend += funktionstest()
        print("Selbsttest:", "OK" if not fehlend else "FEHLER – " + ", ".join(fehlend))
        return 1 if fehlend else 0
    if fehlend:
        print("Das Programm ist unvollständig gebaut. Fehlende Module:", ", ".join(fehlend))
        print("Bitte die Version melden – bis dahin eine ältere Version verwenden.")
        input("Enter zum Beenden …")
        return 1
    keine_email_abfrage()
    from realestate.pfade import daten_ordner

    daten = daten_ordner()  # legt <Benutzerordner>/Immobilien-Tool/daten an
    sys.argv = [
        "streamlit",
        "run",
        str(app),
        "--global.developmentMode=false",
        "--server.address=localhost",  # nur auf diesem Rechner erreichbar
        "--server.headless=false",  # Browser automatisch öffnen
        "--server.fileWatcherType=none",
        "--server.maxUploadSize=200",
        "--client.toolbarMode=viewer",
        "--browser.gatherUsageStats=false",
        "--logger.hideWelcomeMessage=true",
    ]
    os.chdir(programmordner())  # dort liegt .streamlit/config.toml (Farben)
    print("Immobilien-Tool startet … der Browser öffnet sich gleich.")
    print(f"Deine Daten liegen in: {daten}")
    print("Dieses Fenster offen lassen, solange das Tool benutzt wird. Zum Beenden schließen.")
    return streamlit_cli.main()


if __name__ == "__main__":
    sys.exit(main())
