"""Single Source of Truth: Standardannahmen stehen in config/defaults.json. Die Modell-Defaults (pydantic) dürfen nur
dort abweichen, wo es fachlich begründet und hier ausdrücklich aufgeführt ist."""

from __future__ import annotations

from realestate.config import default_assumptions
from realestate.models import Assumptions

# Feld → Begründung. Jede Abweichung braucht einen Grund, sonst laufen Standardwerte auseinander.
BEGRUENDETE_ABWEICHUNGEN = {
    (
        "financing",
        "finanzierungsmodus",
    ): "gespeicherte Analysen vor Modell 1.20.0 ohne das Feld behalten ihr Eigenkapital",
}


def test_modell_defaults_entsprechen_der_konfiguration():
    konfig, modell = default_assumptions(), Assumptions()
    abweichend = set()
    for teil in ("financing", "operating", "tax", "projection"):
        a, b = getattr(konfig, teil).model_dump(), getattr(modell, teil).model_dump()
        abweichend |= {(teil, k) for k in a if a[k] != b[k]}
    assert abweichend == set(BEGRUENDETE_ABWEICHUNGEN)


def test_keine_zweite_kopie_der_finanzierungs_defaults():
    """default_assumptions liest Pflichtwerte ohne Ersatzzahl – fehlt ein Schlüssel, fällt das sofort auf."""
    from pathlib import Path

    quelle = (Path(__file__).parents[1] / "src" / "realestate" / "config.py").read_text(encoding="utf-8")
    rumpf = quelle.split("def default_assumptions", 1)[1].split("\ndef ", 1)[0]
    assert ".get(" not in rumpf


# Ersatzwerte, die bewusst neutral sind (je Eintrag optional, z. B. Szenario ohne Mietfaktor = unverändert)
NEUTRALE_ERSATZWERTE = {"miete_faktor", "ruecklage_faktor", "sd", "wahrscheinlichkeit_pa", "qm_von", "qm_bis"}


def test_ersatzwerte_im_code_widersprechen_der_konfiguration_nicht():
    """Ein ``.get("schluessel", zahl)`` im Rechenkern darf keinen anderen Wert annehmen als defaults.json – sonst gibt
    es zwei Wahrheiten, und welche gilt, hängt davon ab, ob der Schlüssel zufällig fehlt."""
    import json
    import re
    from pathlib import Path

    root = Path(__file__).parents[1]
    werte: dict[str, set[float]] = {}

    def sammeln(o: object) -> None:
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    werte.setdefault(k, set()).add(float(v))
                sammeln(v)
        elif isinstance(o, list):
            for x in o:
                sammeln(x)

    sammeln(json.loads((root / "config" / "defaults.json").read_text(encoding="utf-8")))
    muster = re.compile(r'\.get\("([a-z_0-9]+)", (-?[0-9.]+)\)')
    widersprueche = []
    for datei in sorted((root / "src" / "realestate").glob("*.py")):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            for schluessel, zahl in muster.findall(zeile):
                if (
                    schluessel in werte
                    and schluessel not in NEUTRALE_ERSATZWERTE
                    and float(zahl) not in werte[schluessel]
                ):
                    widersprueche.append(
                        f"{datei.name}:{nr} {schluessel}={zahl}, Konfiguration {sorted(werte[schluessel])}"
                    )
    assert not widersprueche, "\n".join(widersprueche)
