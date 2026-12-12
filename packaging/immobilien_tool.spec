# PyInstaller-Bauplan für Immobilien-Tool.exe  –  bauen mit:  pyinstaller --noconfirm packaging/immobilien_tool.spec
# Ergebnis: dist/Immobilien-Tool/Immobilien-Tool.exe (Ordner-Variante: startet schneller, seltener Virenscanner-Alarm)
# Übernommen aus QT-Tool/packaging/qt_tool.spec.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

wurzel = Path(SPECPATH).parent
sys.path.insert(0, str(wurzel / "src"))  # damit collect_submodules das Paket der App findet
sys.path.insert(0, str(wurzel))  # Seiten der Oberfläche (seiten/*.py)
daten, binaries, hidden = [], [], []
for paket in ("streamlit", "plotly"):  # Oberfläche + Diagramme/Karten mit ihren statischen Dateien
    d, b, h = collect_all(paket)
    daten += d
    binaries += b
    hidden += h
hidden += ["jinja2", "bs4", "pypdf", "pydantic", "requests", "fpdf", "openpyxl"]
daten += collect_data_files("fpdf")  # Schriftmetriken der PDF-Standardschriften
# Vorlagen der formatierten Tabellen (pandas Styler), werden erst beim Anzeigen geladen
daten += collect_data_files("pandas.io.formats", includes=["templates/*"])
# Alle Module der App automatisch einpacken – app.py wird von Streamlit als Datei ausgeführt und deshalb von
# PyInstaller nicht analysiert.
hidden += collect_submodules("realestate")
hidden += collect_submodules("seiten")  # von app.py importiert, ebenfalls nicht analysiert
hidden += collect_submodules("anthropic")  # optionale API-Variante
daten += copy_metadata("streamlit")
daten += [
    (str(wurzel / "app.py"), "."),
    (str(wurzel / "VERSION"), "."),
    (str(wurzel / "HILFE.md"), "."),
    (str(wurzel / "config" / "defaults.json"), "config"),
    (str(wurzel / "data" / "examples.json"), "data"),
    (str(wurzel / "data" / "mietenstufen_wogv.json"), "data"),
    (str(wurzel / "data" / "preisindex_wohnimmobilien.json"), "data"),
    (str(wurzel / ".streamlit" / "config.toml"), ".streamlit"),
    (str(wurzel / "assets" / "logo.svg"), "assets"),
    (str(wurzel / "assets" / "logo_hell.svg"), "assets"),
    (str(wurzel / "assets" / "logo_icon.svg"), "assets"),
]

a = Analysis(
    [str(wurzel / "packaging" / "start_exe.py")],
    pathex=[str(wurzel), str(wurzel / "src")],
    binaries=binaries,
    datas=daten,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "pytest", "IPython", "altair", "vega_datasets", "jupyter", "notebook"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Immobilien-Tool", console=True)
coll = COLLECT(exe, a.binaries, a.datas, name="Immobilien-Tool")
