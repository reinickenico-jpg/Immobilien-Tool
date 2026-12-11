"""Keine HTML-Interpolation von Inserats- oder Dokumentdaten (Roadmap #23, CLAUDE.md: untrusted data)."""

import re

from ui_quellen import ui_quelltext

APP = ui_quelltext()  # app.py und seiten/*.py


def test_html_nur_fuer_statisches_css():
    # Regression: Risikotexte aus Dokumenten wurden mit unsafe_allow_html ausgegeben.
    treffer = [m.start() for m in re.finditer(r"unsafe_allow_html\s*=\s*True", APP)]
    assert len(treffer) == 1, f"{len(treffer)} Stellen mit unsafe_allow_html"
    aufruf = APP[APP.rfind("st.markdown(", 0, treffer[0]) : treffer[0]]
    assert 'f"' not in aufruf and ("<style>" in aufruf or "design.css(" in aufruf), aufruf[:200]


def test_css_enthaelt_nur_feste_farben():
    """design.css setzt nur Werte aus design.py ein – egal, was als Modus ankommt (fremder Wert = hell)."""
    from realestate import design

    assert design.css("<script>") == design.css("light")
    assert "<script" not in design.css("dark").replace("<style>", "")
