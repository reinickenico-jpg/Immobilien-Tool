"""Erzeugt data/preisindex_wohnimmobilien.json aus zwei heruntergeladenen Excel-Dateien.

1. Statistisches Bundesamt: „Statistischer Bericht – Preisindizes für Wohnimmobilien: Vierteljahresergebnisse nach
   Kreistypen und Revisionsdifferenzen“ (destatis.de → Bau- und Immobilienpreisindex → Publikationen).
2. BBSR: „Raumgliederungen Referenz <Jahr>“ (bbsr.bund.de → Raumbeobachtung → Raumabgrenzungen → Downloads).

Aufruf: python scripts/build_preisindex.py <destatis.xlsx> <bbsr.xlsx>
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "src"))

from realestate.preisindex import DATEINAME, tabelle_aus_berichten  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    destatis, bbsr = (Path(a).read_bytes() for a in argv)
    t = tabelle_aus_berichten(destatis, bbsr, date.today().isoformat())
    ziel = WURZEL / "data" / DATEINAME
    ziel.write_text(json.dumps(t, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{ziel.name}: Stand {t['stand']}, {len(t['kreise'])} Kreise")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
