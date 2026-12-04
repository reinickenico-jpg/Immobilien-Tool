"""Keine HTML-Interpolation von Inserats- oder Dokumentdaten (Roadmap #23, CLAUDE.md: untrusted data)."""

import re
from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")


def test_html_nur_fuer_statisches_css():
    # Regression: Risikotexte aus Dokumenten wurden mit unsafe_allow_html ausgegeben.
    treffer = [m.start() for m in re.finditer(r"unsafe_allow_html\s*=\s*True", APP)]
    assert len(treffer) == 1, f"{len(treffer)} Stellen mit unsafe_allow_html"
    aufruf = APP[APP.rfind("st.markdown(", 0, treffer[0]) : treffer[0]]
    assert "f\"" not in aufruf and ("<style>" in aufruf or "design.CSS" in aufruf), aufruf[:200]
