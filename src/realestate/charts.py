"""Plotly-Diagramme. Farben aus einer validierten Referenzpalette (feste Reihenfolge,
Status-Farben reserviert). Eine Achse je Diagramm, Hover-Tooltips standardmäßig."""

from __future__ import annotations

import plotly.graph_objects as go

SERIES = ["#2563A6", "#64748B", "#183B65", "#B77932", "#8298B2", "#46566C", "#7667A8", "#B94C52"]
STATUS = {"gut": "#0aac23", "warnung": "#fbb315", "ernst": "#f18a59", "kritisch": "#dc3c3d"}
NEUTRAL = "#9c9c9c"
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


def location_map(points: list[dict], color_key: str = "bruttorendite", title: str = "Karte") -> go.Figure:
    pts = [p for p in points if p.get("lat") is not None and p.get("lon") is not None]
    if not pts:
        return _layout(go.Figure(), title + " – keine Koordinaten vorhanden")
    vals = [p.get(color_key) for p in pts]
    known = [v for v in vals if v is not None]
    hover = []
    for p in pts:
        parts = [f"<b>{p.get('objekt') or p.get('ort')}</b>"]
        if p.get("bruttorendite") is not None:
            parts.append(f"Bruttorendite: {p['bruttorendite'] * 100:.2f} %".replace(".", ","))
        if p.get("kaufpreis_qm"):
            parts.append(f"Kaufpreis: {p['kaufpreis_qm']:,.0f} €/m²".replace(",", "."))
        if p.get("miete_qm"):
            parts.append(f"Miete: {p['miete_qm']:.2f} €/m²".replace(".", ","))
        if p.get("typ"):
            parts.append(f"Quelle: {p['typ']}")
        hover.append("<br>".join(parts))
    fig = go.Figure(
        go.Scattermap(
            lat=[p["lat"] for p in pts],
            lon=[p["lon"] for p in pts],
            mode="markers",
            marker=dict(
                size=14,
                color=[v if v is not None else 0 for v in vals],
                colorscale=SEQ_BLUE,
                cmin=min(known) if known else 0,
                cmax=max(known) if known else 1,
                showscale=bool(known),
                colorbar=dict(title="Rendite", tickformat=".0%"),
            ),
            text=hover,
            hovertemplate="%{text}<extra></extra>",
        )
    )
    clat = sum(p["lat"] for p in pts) / len(pts)
    clon = sum(p["lon"] for p in pts) / len(pts)
    zoom = 12 if len(pts) == 1 else 5
    fig.update_layout(map=dict(style="open-street-map", center=dict(lat=clat, lon=clon), zoom=zoom))
    return _layout(fig, title, height=520, hovermode="closest")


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
