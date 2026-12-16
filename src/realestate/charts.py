"""Plotly-Diagramme. Farben aus einer validierten Referenzpalette (feste Reihenfolge,
Status-Farben reserviert). Eine Achse je Diagramm, Hover-Tooltips standardmäßig."""

from __future__ import annotations

import math

import plotly.graph_objects as go

SERIES = ["#2563A6", "#64748B", "#183B65", "#B77932", "#8298B2", "#46566C", "#7667A8", "#B94C52"]
STATUS = {"gut": "#0aac23", "warnung": "#fbb315", "ernst": "#f18a59", "kritisch": "#dc3c3d"}
NEUTRAL = "#9c9c9c"
# Tabellen: bester Wert je Zeile (halbtransparent, passt hell und dunkel)
BESTWERT_STIL = "background-color: rgba(37,99,235,.14); font-weight: 600"
SEQ_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
DIVERGING = [[0.0, "#dc3c3d"], [0.5, "#efefef"], [1.0, "#257de0"]]

SEP = dict(separators=",.")  # deutsche Zahlendarstellung in Plotly


def _layout(fig: go.Figure, title: str, y_title: str = "", height: int = 380, **kw) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, x=0, font=dict(size=15)),
        height=height,
        margin=dict(l=10, r=10, t=50, b=10),
        hovermode=kw.pop("hovermode", "x unified"),
        legend=dict(orientation="h", y=-0.15),
        **SEP,
        **kw,
    )
    fig.update_yaxes(
        title=y_title, gridcolor="rgba(150,150,150,0.2)", zeroline=True, zerolinecolor="rgba(150,150,150,0.6)"
    )
    fig.update_xaxes(showgrid=False)
    return fig


def cashflow_waterfall(
    R: float | None, ausfall: float, hw: float, w: float, m: float, u: float, s: float, f: float, a: float
) -> go.Figure:
    labels = [
        "IST-Kaltmiete",
        "Mietausfall",
        "Hausgeld n.u.",
        "WEG-Rücklage",
        "Verwaltung",
        "Leerstand",
        "Sonstiges",
        "Private Rücklage",
        "Rate (Zins+Tilgung)",
        "CF vor Steuern",
    ]
    vals = [R or 0, -ausfall, -hw, -w, -m, -u, -s, -f, -a, 0]
    measures = ["absolute"] + ["relative"] * 8 + ["total"]
    total = sum(vals)
    text = [f"{v:,.0f}".replace(",", ".") for v in vals[:-1]] + [f"{total:,.0f}".replace(",", ".")]
    fig = go.Figure(
        go.Waterfall(
            x=labels,
            y=vals,
            measure=measures,
            connector=dict(line=dict(width=1, color=NEUTRAL)),
            increasing=dict(marker=dict(color=SERIES[0])),
            decreasing=dict(marker=dict(color=SERIES[1])),
            totals=dict(marker=dict(color=SERIES[2])),
            text=text,
            textposition="outside",
            hovertemplate="%{x}: %{text} €<extra></extra>",
        )
    )
    return _layout(fig, "Monatlicher Cashflow vor Steuern", "€ / Monat", hovermode="closest")


def projection_wealth(rows: list[dict]) -> go.Figure:
    x = [r["kalenderjahr"] for r in rows]
    fig = go.Figure()
    for i, (key, name) in enumerate(
        [("wert", "Immobilienwert"), ("restschuld", "Restschuld"), ("nettovermoegen", "Nettovermögen")]
    ):
        fig.add_trace(
            go.Scatter(
                x=x,
                y=[r[key] for r in rows],
                name=name,
                mode="lines",
                line=dict(width=2, color=SERIES[i]),
                hovertemplate=f"{name}: %{{y:,.0f}} €<extra></extra>",
            )
        )
    return _layout(fig, "Wert, Restschuld und Nettovermögen", "€")


def projection_cashflow(rows: list[dict]) -> go.Figure:
    x = [r["kalenderjahr"] for r in rows]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=x,
            y=[r["cf_vor_monat"] for r in rows],
            name="CF vor Steuern",
            marker_color=SERIES[0],
            hovertemplate="CF vor Steuern: %{y:,.2f} €/Monat<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            x=x,
            y=[r["cf_nach_monat"] for r in rows],
            name="CF nach Steuern",
            marker_color=SERIES[1],
            hovertemplate="CF nach Steuern: %{y:,.2f} €/Monat<extra></extra>",
        )
    )
    fig.update_layout(barmode="group", bargap=0.25, bargroupgap=0.08)
    return _layout(fig, "Cashflow je Monat im Jahresverlauf", "€ / Monat")


def projection_cumulative(rows: list[dict]) -> go.Figure:
    x = [r["kalenderjahr"] for r in rows]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x, y=[r["kum_cf_vor"] for r in rows], name="kumuliert vor Steuern", line=dict(width=2, color=SERIES[0])
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x, y=[r["kum_cf_nach"] for r in rows], name="kumuliert nach Steuern", line=dict(width=2, color=SERIES[1])
        )
    )
    fig.update_traces(hovertemplate="%{y:,.0f} €")
    return _layout(fig, "Kumulierter Cashflow", "€")


def projection_rent(rows: list[dict]) -> go.Figure:
    x = [r["kalenderjahr"] for r in rows]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x,
            y=[r["miete_monat"] for r in rows],
            name="Kaltmiete / Monat",
            line=dict(width=2, color=SERIES[0]),
            hovertemplate="Kaltmiete: %{y:,.2f} €<extra></extra>",
        )
    )
    return _layout(fig, "Mietentwicklung (Annahme)", "€ / Monat")


def amortization_chart(rows: list[dict]) -> go.Figure:
    x = [r["kalenderjahr"] for r in rows]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=x, y=[r["zinsen"] for r in rows], name="Zinsen", marker_color=SERIES[1]))
    fig.add_trace(go.Bar(x=x, y=[r["tilgung"] for r in rows], name="Tilgung", marker_color=SERIES[0]))
    fig.update_traces(hovertemplate="%{y:,.0f} €")
    fig.update_layout(barmode="stack", bargap=0.2)
    return _layout(fig, "Kapitaldienst: Zins- und Tilgungsanteil pro Jahr", "€ / Jahr")


def line_xy(x: list, ys: dict[str, list], title: str, x_title: str, y_title: str, x_pct: bool = False) -> go.Figure:
    fig = go.Figure()
    for i, (name, y) in enumerate(ys.items()):
        fig.add_trace(
            go.Scatter(
                x=x,
                y=y,
                name=name,
                mode="lines+markers",
                line=dict(width=2, color=SERIES[i % 8]),
                marker=dict(size=8),
                hovertemplate=f"{name}: %{{y:,.2f}}<extra></extra>",
            )
        )
    fig.add_hline(y=0, line=dict(color=NEUTRAL, width=1, dash="dot"))
    fig = _layout(fig, title, y_title)
    fig.update_xaxes(title=x_title, tickformat=".1%" if x_pct else None)
    fig.update_layout(legend=dict(y=-0.3))
    return fig


def balken(namen: list[str], werte: list[float], title: str, x_title: str) -> go.Figure:
    """Waagerechte Balken je Objekt (lange Namen bleiben lesbar). Ersetzt ``st.bar_chart``, das Altair braucht –
    Altair ist im Windows-Paket bewusst nicht enthalten (packaging/immobilien_tool.spec)."""
    fig = go.Figure(
        go.Bar(
            x=werte,
            y=namen,
            orientation="h",
            marker_color=SERIES[0],
            hovertemplate="%{y}: %{x:,.2f}<extra></extra>",
        )
    )
    fig = _layout(fig, title, height=max(220, 60 + 36 * len(namen)), hovermode="closest")
    fig.update_xaxes(title=x_title, showgrid=True, gridcolor="rgba(150,150,150,0.2)")
    fig.update_yaxes(autorange="reversed", automargin=True)
    return fig


def tornado(namen: list[str], unguenstig: list[float], guenstig: list[float], basis: float, kennzahl: str) -> go.Figure:
    """Sensitivität als Tornado: je Annahme die Abweichung vom Ausgangs-Cashflow, wenn sie ungünstig bzw. günstig
    ausfällt. Größter Hebel oben. Serienfarben statt Statusfarben – die Balken zeigen Richtungen, keine Zustände."""
    fig = go.Figure()
    for name, werte, farbe in (("ungünstig", unguenstig, SERIES[3]), ("günstig", guenstig, SERIES[0])):
        fig.add_trace(
            go.Bar(
                x=[w - basis for w in werte],
                y=namen,
                orientation="h",
                name=name,
                marker_color=farbe,
                customdata=werte,
                hovertemplate="%{y} " + name + ": %{x:+,.2f} € → %{customdata:,.2f} €/Monat<extra></extra>",
            )
        )
    fig = _layout(
        fig,
        f"{kennzahl}: Wirkung je Annahme",
        height=max(240, 80 + 40 * len(namen)),
        hovermode="closest",
        barmode="overlay",
    )
    fig.update_xaxes(
        title=f"Abweichung vom Ausgangswert {basis:,.0f} €/Monat".replace(",", "."),
        showgrid=True,
        gridcolor="rgba(150,150,150,0.2)",
        zeroline=True,
        zerolinecolor="rgba(150,150,150,0.6)",
    )
    fig.update_yaxes(autorange="reversed", automargin=True)
    return fig


def heatmap_grid(prices: list[float], rates: list[float], cf: list[list[float | None]]) -> go.Figure:
    z = [[v if v is not None else float("nan") for v in row] for row in cf]
    absmax = max((abs(v) for row in cf for v in row if v is not None), default=1) or 1
    fig = go.Figure(
        go.Heatmap(
            x=[f"{p:,.0f} €".replace(",", ".") for p in prices],
            y=[f"{r * 100:.2f} %".replace(".", ",") for r in rates],
            z=z,
            colorscale=DIVERGING,
            zmin=-absmax,
            zmax=absmax,
            xgap=2,
            ygap=2,
            text=[[f"{v:,.0f}".replace(",", ".") if v == v else "–" for v in row] for row in z],
            texttemplate="%{text}",
            hovertemplate="Kaufpreis %{x}<br>Zins %{y}<br>CF vor Steuern %{z:,.2f} €/Monat<extra></extra>",
            colorbar=dict(title="€/Monat"),
        )
    )
    fig = _layout(fig, "CF vor Steuern: Kaufpreis × Sollzins", "Sollzins", hovermode="closest")
    fig.update_xaxes(type="category", title="Kaufpreis")
    fig.update_yaxes(type="category")
    return fig


def radar_location(labels: list[str], anteile: list[float | None]) -> go.Figure:
    r = [(a or 0) * 100 for a in anteile]
    fig = go.Figure(
        go.Scatterpolar(
            r=r + r[:1],
            theta=labels + labels[:1],
            fill="toself",
            line=dict(color=SERIES[0], width=2),
            hovertemplate="%{theta}: %{r:.0f} %<extra></extra>",
        )
    )
    fig.update_layout(polar=dict(radialaxis=dict(range=[0, 100], ticksuffix=" %")), showlegend=False)
    return _layout(fig, "Lage-Score: Erfüllungsgrad je Kriterium", hovermode="closest")


def portfolio_scatter(items: list[dict]) -> go.Figure:
    fig = go.Figure()
    xs = [i["bruttorendite"] for i in items if i.get("bruttorendite") is not None and i.get("cf_vor_monat") is not None]
    ys = [i["cf_vor_monat"] for i in items if i.get("bruttorendite") is not None and i.get("cf_vor_monat") is not None]
    names = [i["name"] for i in items if i.get("bruttorendite") is not None and i.get("cf_vor_monat") is not None]
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers+text" if len(xs) <= 6 else "markers",
            text=names,
            textposition="top center",
            marker=dict(size=12, color=SERIES[0], line=dict(color="white", width=2)),
            hovertemplate="%{text}<br>Bruttorendite %{x:.2%}<br>CF vor Steuern %{y:,.0f} €/Monat<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_vline(x=0.09, line=dict(color=NEUTRAL, dash="dot"), annotation_text="Ziel 9 %")
    fig.add_hline(y=0, line=dict(color=NEUTRAL, dash="dot"))
    fig = _layout(
        fig,
        "Objektvergleich: Rendite vs. Cashflow (IST-Mieten)",
        "CF vor Steuern € / Monat",
        height=440,
        hovermode="closest",
    )
    fig.update_xaxes(title="IST-Bruttorendite", tickformat=".0%")
    return fig


# Kennzahlen, nach denen die Karte färben kann: Schlüssel → (Anzeige, Hover-/Legendenformat)
KARTEN_KENNZAHLEN: dict[str, tuple[str, str]] = {
    "bruttorendite": ("Bruttorendite", "pct"),
    "kaufpreis_qm": ("Kaufpreis €/m²", "eur0"),
    "miete_qm": ("Miete €/m²", "eur2"),
}
# Ampelstufe (scoring.ampel) → Statusfarbe und Text; Farbe nie ohne Text (Legende und Hover)
AMPEL_KARTE: list[tuple[str, str, str]] = [
    ("gruen", STATUS["gut"], "gut"),
    ("gelb", STATUS["warnung"], "knapp"),
    ("orange", STATUS["ernst"], "schwach"),
    ("rot", STATUS["kritisch"], "kritisch"),
    ("grau", NEUTRAL, "unbekannt"),
]
KARTE_PUNKT = 15  # Markergröße in px


def _karten_wert(v: float, art: str) -> str:
    if art == "pct":
        return f"{v * 100:.2f} %".replace(".", ",")
    if art == "eur0":
        return f"{v:,.0f} €".replace(",", ".")
    return f"{v:.2f} €".replace(".", ",")


def _schwellen_text(key: str, stufe: str) -> str:
    """Legendentext aus den Ampel-Grenzen in config/defaults.json, z. B. „ab 10,0 %“."""
    from .config import ampel_thresholds

    t = ampel_thresholds().get(key) or {}
    f = lambda x: f"{x * 100:.1f} %".replace(".", ",")  # noqa: E731
    if stufe == "gruen" and "gruen" in t:
        return f"ab {f(t['gruen'])}"
    if stufe == "gelb" and {"gelb", "gruen"} <= t.keys():
        return f"{f(t['gelb'])} bis unter {f(t['gruen'])}"
    if stufe == "orange" and {"rot", "gelb"} <= t.keys():
        return f"{f(t['rot'])} bis unter {f(t['gelb'])}"
    if stufe == "rot" and "rot" in t:
        return f"unter {f(t['rot'])}"
    return "kein Wert"


def location_map(points: list[dict], color_key: str = "bruttorendite", title: str = "Karte") -> go.Figure:
    """Punkte auf OpenStreetMap, gefärbt nach ``color_key``.

    Bruttorendite: Ampelstufen aus config/defaults.json (Farbe + Text in der Legende). Beträge je m²: blaue
    Skala. Fehlende Werte sind grau und heißen „unbekannt“ – sie werden nie als 0 eingefärbt."""
    from .config import ampel_thresholds
    from .scoring import ampel

    pts = [p for p in points if p.get("lat") is not None and p.get("lon") is not None]
    if not pts:
        return _layout(go.Figure(), title + " – keine Koordinaten vorhanden")
    anzeige_key, art_key = KARTEN_KENNZAHLEN.get(color_key, (color_key, "eur2"))

    def hover(p: dict) -> str:
        parts = [f"<b>{p.get('objekt') or p.get('ort')}</b>"]
        for k, (a, art) in KARTEN_KENNZAHLEN.items():
            v = p.get(k)
            if v is not None and (k == "bruttorendite" or v):
                stufe = f" ({dict((s, t) for s, _f, t in AMPEL_KARTE)[ampel(v, k)]})" if k in ampel_thresholds() else ""
                parts.append(f"{a}: {_karten_wert(v, art)}{stufe}")
            elif k == color_key:
                parts.append(f"{a}: unbekannt")
        if p.get("koordinaten_hinweis"):
            parts.append(f"Lage: {p['koordinaten_hinweis']}")
        if p.get("typ"):
            parts.append(f"Quelle: {p['typ']}" + (f", Stand {p['stand']}" if p.get("stand") else ""))
        return "<br>".join(parts)

    def spur(auswahl: list[dict], name: str, **marker) -> go.Scattermap:
        return go.Scattermap(
            lat=[p["lat"] for p in auswahl],
            lon=[p["lon"] for p in auswahl],
            mode="markers",
            name=name,
            marker=dict(size=KARTE_PUNKT, **marker),
            text=[hover(p) for p in auswahl],
            hovertemplate="%{text}<extra></extra>",
        )

    fig = go.Figure()
    werte = [p.get(color_key) for p in pts]
    if all(v is None for v in werte) and len(pts) == 1:
        fig.add_trace(spur(pts, pts[0].get("objekt") or "Objekt", color=SERIES[0]))  # reine Lagekarte
    elif color_key in ampel_thresholds():
        for stufe, farbe, text in AMPEL_KARTE:
            auswahl = [p for p in pts if ampel(p.get(color_key), color_key) == stufe]
            if auswahl:
                name = f"{text}: {_schwellen_text(color_key, stufe)} ({len(auswahl)})"
                fig.add_trace(spur(auswahl, name, color=farbe))
    else:
        bekannt = [p for p in pts if p.get(color_key) is not None]
        if bekannt:
            vals = [p[color_key] for p in bekannt]
            fig.add_trace(
                spur(
                    bekannt,
                    f"{anzeige_key} ({len(bekannt)})",
                    color=vals,
                    colorscale=SEQ_BLUE[1:],  # hellster Ton ist auf der Karte kaum sichtbar
                    cmin=min(vals),
                    cmax=max(vals),
                    showscale=True,
                    colorbar=dict(title=anzeige_key, tickformat=",.0f" if art_key == "eur0" else ",.2f"),
                )
            )
        unbekannt = [p for p in pts if p.get(color_key) is None]
        if unbekannt:
            fig.add_trace(spur(unbekannt, f"unbekannt: kein Wert ({len(unbekannt)})", color=NEUTRAL))
    clat = sum(p["lat"] for p in pts) / len(pts)
    clon = sum(p["lon"] for p in pts) / len(pts)
    zoom = 12 if len(pts) == 1 else 5
    fig.update_layout(
        map=dict(style="open-street-map", center=dict(lat=clat, lon=clon), zoom=zoom),
        showlegend=len(fig.data) > 1 or color_key in ampel_thresholds(),
    )
    return _layout(fig, title, height=560, hovermode="closest")


def sanierung_chart(jahre: list) -> go.Figure:
    """Sanierungskosten je Jahr nach Finanzierungsquelle (gestapelt) – Roadmap #10."""
    x = [j.jahr for j in jahre]
    fig = go.Figure()
    for name, werte, farbe in (
        ("aus WEG-Rücklage", [j.aus_weg_ruecklage for j in jahre], SERIES[0]),
        ("aus privater Rücklage", [j.aus_privater_ruecklage for j in jahre], SERIES[4]),
        ("Sonderumlage", [j.sonderumlage for j in jahre], SERIES[3]),
        ("Eigenmittel", [j.eigenmittel for j in jahre], SERIES[7]),
    ):
        fig.add_bar(x=x, y=werte, name=name, marker_color=farbe, hovertemplate="%{y:,.0f} €")
    fig.update_layout(barmode="stack")
    return _layout(fig, "Sanierungskosten je Jahr und wer sie zahlt", "€ (inkl. Kostensteigerung)")


def montecarlo_faecher(faecher: list[dict]) -> go.Figure:
    """Fächer des kumulierten Cashflows vor Steuern (5 %/50 %/95 %-Quantil) – Roadmap #14."""
    x = [r["jahr"] for r in faecher]
    fig = go.Figure()
    fig.add_scatter(x=x, y=[r[0.95] for r in faecher], name="günstig (95 %)", line=dict(color=SERIES[4], width=1))
    fig.add_scatter(
        x=x,
        y=[r[0.05] for r in faecher],
        name="ungünstig (5 %)",
        line=dict(color=SERIES[4], width=1),
        fill="tonexty",
        fillcolor="rgba(130, 152, 178, 0.25)",
    )
    fig.add_scatter(x=x, y=[r[0.5] for r in faecher], name="Median", line=dict(color=SERIES[0], width=3))
    fig.add_hline(y=0, line_color=SERIES[1], line_dash="dot")
    _layout(fig, "Kumulierter Cashflow vor Steuern – Spannweite der Pfade", "€ kumuliert")
    fig.update_xaxes(title="Jahr")
    return fig


def raster_karte(
    flaechen: list[dict],
    punkte: list[dict],
    titel: str = "Zensus 2022: Nettokaltmiete je m²",
    einheit: str = "€/m²",
) -> go.Figure:
    """Rasterzellen als Flächen (blaue Skala, hell = niedrig), darüber die Objekte als Punkte.

    ``flaechen``: {id, wert, anzahl, ring[[lon, lat], …]} aus ``zensus.flaechen``. Zellen ohne Wert gibt es hier
    nicht (sie fehlen in den Rohdaten) – leere Stellen auf der Karte heißen „kein Wert/geheim“."""
    fig = go.Figure()
    if flaechen:
        werte = [f["wert"] for f in flaechen]
        fig.add_trace(
            go.Choroplethmap(
                geojson={
                    "type": "FeatureCollection",
                    "features": [
                        {"type": "Feature", "id": f["id"], "geometry": {"type": "Polygon", "coordinates": [f["ring"]]}}
                        for f in flaechen
                    ],
                },
                locations=[f["id"] for f in flaechen],
                z=werte,
                zmin=min(werte),
                zmax=max(werte),
                colorscale=SEQ_BLUE,
                marker=dict(opacity=0.55, line=dict(width=0)),
                colorbar=dict(title=einheit, tickformat=",.2f"),
                name=titel,
                text=[
                    f"{_karten_wert(f['wert'], 'eur2')}"
                    + (f" · {f['anzahl']:,.0f} Mietwohnungen" if f.get("anzahl") else "")
                    for f in flaechen
                ],
                hovertemplate="%{text}<extra></extra>",
            )
        )
    pts = [p for p in punkte if p.get("lat") is not None and p.get("lon") is not None]
    if pts:
        fig.add_trace(
            go.Scattermap(
                lat=[p["lat"] for p in pts],
                lon=[p["lon"] for p in pts],
                mode="markers",
                name="Objekte",
                marker=dict(size=KARTE_PUNKT, color=SERIES[3]),
                text=[str(p.get("objekt") or p.get("ort") or "Objekt") for p in pts],
                hovertemplate="%{text}<extra></extra>",
            )
        )
    alle = [pt for f in flaechen for pt in f["ring"]] or [[p["lon"], p["lat"]] for p in pts]
    if alle:
        clon = (min(x for x, _ in alle) + max(x for x, _ in alle)) / 2
        clat = (min(y for _, y in alle) + max(y for _, y in alle)) / 2
        breite = max(max(x for x, _ in alle) - min(x for x, _ in alle), 0.01)
        zoom = max(5, min(14, 9.5 - math.log2(breite / 0.3)))
        fig.update_layout(map=dict(style="open-street-map", center=dict(lat=clat, lon=clon), zoom=zoom))
    else:
        titel += " – keine Daten"
    fig.update_layout(showlegend=False)
    return _layout(fig, titel, height=560, hovermode="closest")


def kaufnebenkosten(teile: list[tuple[str, float]]) -> go.Figure:
    """Zusammensetzung der Kaufnebenkosten (Ring). Nur bekannte Teile; fehlende nennt die Oberfläche darunter."""
    return _ring(teile, "Zusammensetzung der Kaufnebenkosten")


def gesamtinvestition(teile: list[tuple[str, float]]) -> go.Figure:
    """Kaufpreis, Kaufnebenkosten, Renovierung und einmalige Finanzierungskosten (Ring, Summe in der Mitte)."""
    return _ring(teile, "Gesamtinvestitionskosten")


def finanzierungsstruktur(teile: list[tuple[str, float]]) -> go.Figure:
    """Hauptdarlehen, weiteres Darlehen und Eigenkapital (Ring, Summe = Gesamtinvestition)."""
    return _ring(teile, "Finanzierungsstruktur")


def _ring(teile: list[tuple[str, float]], titel: str) -> go.Figure:
    fig = go.Figure(
        go.Pie(
            labels=[n for n, _ in teile],
            values=[w for _, w in teile],
            hole=0.55,
            sort=False,
            marker=dict(colors=SERIES[: len(teile)]),
            texttemplate="%{label}<br>%{percent}",
            hovertemplate="%{label}: %{value:,.0f} € (%{percent})<extra></extra>",
        )
    )
    summe = sum(w for _, w in teile)
    fig.add_annotation(text=f"{summe:,.0f} €".replace(",", "."), showarrow=False, font=dict(size=16))
    return _layout(fig, titel, hovermode="closest", showlegend=False)


def einnahmen_ausgaben(
    einnahmen: list[tuple[str, float]],
    ausgaben: list[tuple[str, float]],
    ergebnis: float | None = None,
    titel: str = "Einnahmen und Ausgaben je Monat (Jahr 1)",
) -> go.Figure:
    """Monatliche Einnahmen gegen Ausgaben als zwei gestapelte Balken (Ausgaben nach Art aufgeteilt).

    ``ergebnis``: Cashflow (Einnahmen − Ausgaben), steht mit Vorzeichen über den Balken (Farbe nie allein)."""
    fig = go.Figure()
    for i, (name, wert) in enumerate(einnahmen):
        fig.add_trace(
            go.Bar(
                x=["Einnahmen"],
                y=[wert],
                name=name,
                marker_color=SERIES[i],
                hovertemplate=f"{name}: %{{y:,.0f}} €/Monat<extra></extra>",
            )
        )
    for i, (name, wert) in enumerate(ausgaben):
        fig.add_trace(
            go.Bar(
                x=["Ausgaben"],
                y=[wert],
                name=name,
                marker_color=SERIES[(i + 1) % len(SERIES)],
                hovertemplate=f"{name}: %{{y:,.0f}} €/Monat<extra></extra>",
            )
        )
    fig.update_layout(barmode="stack", bargap=0.35)
    if ergebnis is not None:
        text = f"Cashflow {ergebnis:+,.0f} € / Monat".replace(",", ".").replace("-", "−")
        fig.add_annotation(
            text=f"<b>{text}</b>",
            x=0.5,
            xref="paper",
            y=1.0,
            yref="paper",
            yanchor="bottom",
            showarrow=False,
            font=dict(color=POSITIV if ergebnis >= 0 else NEGATIV),
        )
    return _layout(fig, titel, "€ / Monat", hovermode="closest")


def szenarien_cashflow(namen: list[str], cf_vor: list[float | None], cf_nach: list[float | None]) -> go.Figure:
    """Cashflow je Szenario vor und nach Steuern."""
    fig = go.Figure()
    for i, (name, werte) in enumerate([("vor Steuern", cf_vor), ("nach Steuern", cf_nach)]):
        fig.add_trace(
            go.Bar(
                x=namen,
                y=werte,
                name=f"CF {name}",
                marker_color=SERIES[i],
                hovertemplate=f"%{{x}} – CF {name}: %{{y:,.0f}} €/Monat<extra></extra>",
            )
        )
    fig.update_layout(barmode="group")
    return _layout(fig, "Cashflow je Szenario", "€ / Monat", hovermode="closest")


# --- Entwicklung über die Jahre (Szenarien) ----------------------------------------------------------------------
# Feste Farbe und Linienart je Szenario (Linienart zusätzlich zur Farbe: unterscheidbar auch ohne Farbsehen)
SZENARIO_STIL = {
    "Konservativ": (SERIES[3], "dot"),
    "Realistisch": (SERIES[0], "solid"),
    "Optimistisch": (SERIES[2], "dash"),
}
VERLAUF_HOEHE = 320
POSITIV, NEGATIV = STATUS["gut"], STATUS["kritisch"]


def _stil(name: str, i: int) -> tuple[str, str]:
    return SZENARIO_STIL.get(name, (SERIES[(i + 4) % len(SERIES)], "solid"))


def _prognose_markieren(fig: go.Figure, n: int) -> go.Figure:
    """Jahr 1 = heutige IST-Werte, danach Prognose: dezent hinterlegt und beschriftet."""
    if n > 1:
        fig.add_vrect(
            x0=1.5,
            x1=n + 0.5,
            fillcolor="rgba(128,128,128,0.07)",
            line_width=0,
            layer="below",
            annotation_text="Prognose (Annahmen)",
            annotation_position="top left",
            annotation_font_size=11,
            # über der Zeichenfläche, damit die Beschriftung keine Balken verdeckt
            annotation_yanchor="bottom",
        )
    fig.update_xaxes(title="Jahr", dtick=5 if n > 12 else 1, range=[0.5, n + 0.5])
    return fig


def _jahre(werte: list) -> list[int]:
    return [w.jahr for w in werte]


def _kalender(werte: list) -> list[int]:
    return [w.kalenderjahr for w in werte]


def _linie(fig: go.Figure, werte: list, y: list[float], name: str, farbe: str, art: str = "solid", **kw) -> None:
    fig.add_trace(
        go.Scatter(
            x=_jahre(werte),
            y=y,
            customdata=_kalender(werte),
            name=name,
            mode="lines",
            line=dict(width=2.5, color=farbe, dash=art),
            hovertemplate=f"{name}: %{{y:,.0f}} €<extra></extra>",
            **kw,
        )
    )


def _verlauf_layout(fig: go.Figure, titel: str, y_title: str, n: int) -> go.Figure:
    _layout(fig, titel, y_title, height=VERLAUF_HOEHE)
    # Legende unter der Achsenbeschriftung „Jahr“, volle Namen im Tooltip
    fig.update_layout(legend=dict(orientation="h", y=-0.25), hoverlabel=dict(namelength=-1))
    return _prognose_markieren(fig, n)


def verlauf_vergleich(reihen: dict[str, list], feld: str, titel: str, y_title: str, faktor: float = 1.0) -> go.Figure:
    """Eine Kennzahl, eine Linie je Szenario (Konservativ, Realistisch, Optimistisch)."""
    fig = go.Figure()
    for i, (name, werte) in enumerate(reihen.items()):
        farbe, art = _stil(name, i)
        _linie(fig, werte, [getattr(w, feld) * faktor for w in werte], name, farbe, art)
    n = max((len(w) for w in reihen.values()), default=1)
    return _verlauf_layout(fig, titel, y_title, n)


def verlauf_einnahmen_kosten(werte: list) -> go.Figure:
    """Mieteinnahmen (mit Mieterhöhungen), laufende Kosten (mit Kostensteigerung) und Kreditrate je Jahr."""
    fig = go.Figure()
    _linie(fig, werte, [w.miete for w in werte], "Mieteinnahmen", SERIES[0])
    _linie(fig, werte, [w.laufende_kosten for w in werte], "Laufende Kosten", SERIES[3], "dot")
    _linie(fig, werte, [w.kreditrate for w in werte], "Kreditrate (Zins + Tilgung)", SERIES[1], "dash")
    return _verlauf_layout(fig, "Mieteinnahmen, laufende Kosten und Kreditrate", "€ / Jahr", len(werte))


def verlauf_cashflow(werte: list) -> go.Figure:
    """Jährlicher Cashflow vor Steuern als Balken (positiv/negativ farbig und benannt), nach Steuern als Linie."""
    fig = go.Figure()
    vor = [w.cf_vor_steuern for w in werte]
    for name, farbe, pruefe in (("positiv", POSITIV, lambda v: v >= 0), ("negativ", NEGATIV, lambda v: v < 0)):
        fig.add_trace(
            go.Bar(
                x=_jahre(werte),
                y=[v if pruefe(v) else None for v in vor],
                name=f"Cashflow vor Steuern – {name}",
                marker_color=farbe,
                hovertemplate=f"vor Steuern ({name}): %{{y:,.0f}} €<extra></extra>",
            )
        )
    _linie(fig, werte, [w.cf_nach_steuern for w in werte], "Cashflow nach Steuern", SERIES[2], "dash")
    fig.add_hline(y=0, line_width=2, line_color=SERIES[5])
    fig.update_layout(barmode="overlay", bargap=0.3)
    return _verlauf_layout(fig, "Jährlicher Cashflow (laufend)", "€ / Jahr", len(werte))


# --- Entwicklung im Objekt-Dashboard: Ausgangsannahme gegen geänderte Annahme, in € pro Monat ---------------------
BASIS_NAME, NEU_NAME = "Ausgangsannahme", "Deine Annahme"


def _monat(werte: list, feld: str) -> list[float]:
    return [getattr(w, feld) / 12 for w in werte]


def _jahr_markieren(fig: go.Figure, jahr: int | None) -> None:
    if jahr is not None:
        fig.add_vline(x=jahr, line_width=1, line_dash="dot", line_color=NEUTRAL)


def cashflow_entwicklung(
    neu: list, basis: list | None = None, jahr: int | None = None, erstes_positiv: int | None = None
) -> go.Figure:
    """Monatlicher Cashflow vor Steuern je Jahr: Balken (Überschuss grün, Zuschuss rot – Legende mit Text),
    kräftige Nulllinie, Markierung des ersten positiven Jahres, Ausgangsannahme als gepunktete Linie.

    Beide Annahmen liegen in einem Diagramm und damit auf derselben Skala."""
    fig = go.Figure()
    cf = _monat(neu, "cf_vor_steuern")
    for name, farbe, pruefe in (
        ("Überschuss (+)", POSITIV, lambda v: v >= 0),
        ("Zuschussbedarf (−)", NEGATIV, lambda v: v < 0),
    ):
        fig.add_trace(
            go.Bar(
                x=_jahre(neu),
                y=[v if pruefe(v) else None for v in cf],
                name=name,
                marker_color=farbe,
                customdata=_kalender(neu),
                hovertemplate=f"Jahr %{{x}} (%{{customdata}}) · {name}: %{{y:+,.0f}} €/Monat<extra></extra>",
            )
        )
    if basis:
        fig.add_trace(
            go.Scatter(
                x=_jahre(basis),
                y=_monat(basis, "cf_vor_steuern"),
                name=BASIS_NAME,
                mode="lines+markers",
                marker=dict(size=4),
                line=dict(width=2, color=SERIES[1], dash="dot"),
                hovertemplate=f"Jahr %{{x}} · {BASIS_NAME}: %{{y:+,.0f}} €/Monat<extra></extra>",
            )
        )
    fig.add_hline(y=0, line_width=2, line_color=SERIES[5])  # Nulllinie: darüber Überschuss, darunter Zuschuss
    if erstes_positiv is not None and erstes_positiv > 1:
        fig.add_vline(
            x=erstes_positiv - 0.5,
            line_width=1.5,
            line_dash="dash",
            line_color=POSITIV,
            annotation_text=f"ab Jahr {erstes_positiv} positiv",
            annotation_position="top right",
            annotation_font_size=12,
        )
    _jahr_markieren(fig, jahr)
    fig.update_layout(barmode="overlay", bargap=0.25, clickmode="event+select", dragmode=False)
    return _verlauf_layout(fig, "Monatlicher Cashflow vor Steuern je Jahr", "€ / Monat", len(neu))


def miete_entwicklung(neu: list, basis: list | None = None, jahr: int | None = None) -> go.Figure:
    """Mieteinnahmen, laufende Kosten und Kreditrate je Monat über die Jahre (Ausgangsannahme gepunktet)."""
    fig = go.Figure()
    for name, feld, farbe in (
        ("Mieteinnahmen", "miete", SERIES[0]),
        ("Laufende Kosten", "laufende_kosten", SERIES[3]),
        ("Kreditrate", "kreditrate", SERIES[1]),
    ):
        _linie(fig, neu, _monat(neu, feld), name, farbe)
        fig.data[-1].hovertemplate = f"Jahr %{{x}} · {name}: %{{y:,.0f}} €/Monat<extra></extra>"
        if basis and feld != "kreditrate":
            _linie(fig, basis, _monat(basis, feld), f"{name} ({BASIS_NAME})", farbe, "dot")
            fig.data[-1].hovertemplate = f"Jahr %{{x}} · {name} ({BASIS_NAME}): %{{y:,.0f}} €/Monat<extra></extra>"
            fig.data[-1].line.width = 1.5
    _jahr_markieren(fig, jahr)
    fig.update_layout(clickmode="event+select")
    return _verlauf_layout(fig, "Mieteinnahmen, Kosten und Kreditrate je Monat", "€ / Monat", len(neu))


def gleiche_skala(figuren: list[go.Figure]) -> None:
    """Mehrere Diagramme auf dieselbe y-Skala bringen (Vergleich zweier Szenarien nebeneinander oder in Reitern)."""
    werte = [
        float(y)
        for fig in figuren
        for tr in fig.data
        if getattr(tr, "y", None) is not None
        for y in tr.y
        if y is not None
    ]
    if not werte:
        return
    lo, hi = min(0.0, min(werte)), max(0.0, max(werte))
    rand = (hi - lo) * 0.06 or 1.0
    for fig in figuren:
        fig.update_yaxes(range=[lo - rand, hi + rand])


def verlauf_kumuliert(werte: list) -> go.Figure:
    fig = go.Figure()
    _linie(fig, werte, [w.kum_cf_vor_steuern for w in werte], "kumuliert vor Steuern", SERIES[0])
    _linie(fig, werte, [w.kum_cf_nach_steuern for w in werte], "kumuliert nach Steuern", SERIES[2], "dash")
    return _verlauf_layout(fig, "Kumulierter Cashflow", "€", len(werte))


def verlauf_finanzierung(werte: list) -> go.Figure:
    """Restschuld zum Jahresende und bisher getilgter Betrag (beides in €, eine Achse)."""
    fig = go.Figure()
    _linie(fig, werte, [w.restschuld for w in werte], "Restschuld", SERIES[1])
    _linie(fig, werte, [w.kum_tilgung for w in werte], "bisher getilgt", SERIES[0], "dash")
    return _verlauf_layout(fig, "Restschuld und Tilgungsverlauf", "€", len(werte))


def verlauf_restschuld_darlehen(werte: list) -> go.Figure:
    """Restschuld zum Jahresende je Darlehen, gestapelt (Hauptdarlehen und weiteres Darlehen)."""
    fig = go.Figure()
    reihen = [("Hauptdarlehen", "restschuld_d1", SERIES[1]), ("Weiteres Darlehen", "restschuld_d2", SERIES[4])]
    for name, feld, farbe in reihen:
        y = [getattr(w, feld) for w in werte]
        if feld == "restschuld_d2" and not any(y):
            continue  # ohne zweites Darlehen keine leere Reihe in der Legende
        fig.add_trace(
            go.Bar(
                x=_jahre(werte),
                y=y,
                name=name,
                marker_color=farbe,
                hovertemplate=f"{name}: %{{y:,.0f}} €<extra></extra>",
            )
        )
    fig.update_layout(barmode="stack", bargap=0.3)
    return _verlauf_layout(fig, "Restschuld je Darlehen (Jahresende)", "€", len(werte))


def verlauf_zinsaufwand(werte: list) -> go.Figure:
    """Bisher gezahlte Zinsen (Summe seit Jahr 1) – was der Kredit insgesamt kostet."""
    fig = go.Figure(
        go.Bar(
            x=_jahre(werte),
            y=[w.kum_zinsen for w in werte],
            name="Zinsen kumuliert",
            marker_color=SERIES[1],
            hovertemplate="Zinsen bis Jahr %{x}: %{y:,.0f} €<extra></extra>",
        )
    )
    fig.update_layout(bargap=0.3)
    return _verlauf_layout(fig, "Kumulierter Zinsaufwand", "€", len(werte))


def verlauf_zins_tilgung(werte: list) -> go.Figure:
    fig = go.Figure()
    for name, feld, farbe in (("Zinsen", "zinsen", SERIES[1]), ("Tilgung", "tilgung", SERIES[0])):
        fig.add_trace(
            go.Bar(
                x=_jahre(werte),
                y=[getattr(w, feld) for w in werte],
                name=name,
                marker_color=farbe,
                hovertemplate=f"{name}: %{{y:,.0f}} €<extra></extra>",
            )
        )
    fig.update_layout(barmode="stack", bargap=0.3)
    return _verlauf_layout(fig, "Kreditrate je Jahr: Zins- und Tilgungsanteil", "€ / Jahr", len(werte))


def verlauf_vermoegen(werte: list) -> go.Figure:
    """Immobilienwert (Annahme), Restschuld und aufgebautes Eigenkapital (Wert − Restschuld)."""
    fig = go.Figure()
    _linie(fig, werte, [w.wert for w in werte], "Immobilienwert (Annahme)", SERIES[2])
    _linie(fig, werte, [w.restschuld for w in werte], "Restschuld", SERIES[1], "dot")
    _linie(
        fig,
        werte,
        [w.eigenkapital_aufgebaut for w in werte],
        "Aufgebautes Eigenkapital",
        SERIES[0],
        fill="tozeroy",
        fillcolor="rgba(37,99,166,0.10)",
    )
    return _verlauf_layout(fig, "Vermögensaufbau: Wert, Restschuld, Eigenkapital", "€", len(werte))
