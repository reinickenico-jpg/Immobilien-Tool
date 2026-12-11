"""Seite „Objekt erfassen“: Link & Dateien, Text, KI über claude.ai, Laden & Neu.

Aus app.py ausgelagert; Logik und Rechnungen liegen in src/realestate (ohne Streamlit)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from realestate import (
    archiv,
    betrieb,
    cockpit,
    design,
    dokumente,
    eingabe,
    extract,
    importabgleich,
    ki,
    marktdaten,
    mietvertrag,
    unterlagenpaket,
    wegunterlagen,
)
from realestate.config import (
    BUNDESLAENDER,
)
from realestate.extract import extract_from_text, links_aus_text, listing_id_from_url
from realestate.formatting import eur
from realestate.models import (
    LeaseType,
    Property,
    RentType,
    SourceEvidence,
    Status,
    Unit,
    UnitType,
)
from realestate.pipeline import run
from seiten.basis import (
    JA_NEIN_REV,
    SEITEN_OBJ,
    autosave,
    db,
    dokument_ablegen,
    knopf,
    load_examples,
    loeschen_ui,
    none_if_nan,
    save_current,
    set_current,
    ss,
)

UNIT_COLS = [
    "bezeichnung",
    "typ",
    "wohnflaeche",
    "nutzflaeche",
    "zimmer",
    "vermietet",
    "ist_miete",
    "mietart",
    "nebenkosten_vorauszahlung",
    "soll_miete",
    "mietbeginn",
    "letzte_erhoehung",
    "vertragsart",
    "hausgeld_gesamt",
    "hausgeld_nicht_umlagefaehig",
    "weg_zufuehrung",
    "leerstand_zusatzkosten",
    "mea",
    "etage",
    "aussenflaeche",
    "notiz",
]

# Standardansicht der Einheitentabelle: die Spalten, die für die Rechnung zählen. Weitere über den Schalter.
UNIT_COLS_KOMPAKT = [
    "bezeichnung",
    "typ",
    "wohnflaeche",
    "zimmer",
    "vermietet",
    "ist_miete",
    "mietart",
    "nebenkosten_vorauszahlung",
    "soll_miete",
    "hausgeld_gesamt",
    "hausgeld_nicht_umlagefaehig",
    "notiz",
]


JA_NEIN = {"ja": True, "nein": False, "unbekannt": None}
AUSSENFLAECHEN = ("Balkon", "Terrasse", "Garten", "keine")
ETAGE_MIN, GESCHOSSE_MAX = -2, 60  # Souterrain bis Hochhaus; außerhalb = unbekannt statt Absturz


def units_to_df(units: list[Unit]) -> pd.DataFrame:
    rows = []
    for u in units:
        d = u.model_dump()
        d["typ"] = u.typ.value
        d["mietart"] = u.mietart.value
        d["vertragsart"] = u.vertragsart.value
        d["vermietet"] = JA_NEIN_REV[u.vermietet]
        rows.append({c: d.get(c) for c in UNIT_COLS})
    df = pd.DataFrame(rows, columns=UNIT_COLS)
    for c in ("mietbeginn", "letzte_erhoehung"):
        df[c] = pd.to_datetime(df[c], errors="coerce").dt.date
    return df


def df_to_units(df: pd.DataFrame) -> list[Unit]:
    units = []
    for i, row in df.iterrows():
        d = {c: none_if_nan(row.get(c)) for c in UNIT_COLS}
        if not d.get("bezeichnung"):
            d["bezeichnung"] = f"Einheit {i + 1}"
        d["typ"] = UnitType(d["typ"]) if d.get("typ") else UnitType.WOHNUNG
        d["mietart"] = RentType(d["mietart"]) if d.get("mietart") else RentType.UNKLAR
        d["vertragsart"] = LeaseType(d["vertragsart"]) if d.get("vertragsart") else LeaseType.UNBEKANNT
        d["vermietet"] = JA_NEIN.get(d.get("vermietet") or "unbekannt")
        for c in ("mietbeginn", "letzte_erhoehung"):
            v = d.get(c)
            if isinstance(v, pd.Timestamp):
                d[c] = v.date()
        if d.get("etage") is not None:
            d["etage"] = int(d["etage"])
        units.append(Unit(**d))
    return units


UNIT_COLUMN_CONFIG = {
    "bezeichnung": st.column_config.TextColumn("Einheit", required=True),
    "typ": st.column_config.SelectboxColumn("Typ", options=[t.value for t in UnitType], required=True),
    "wohnflaeche": st.column_config.NumberColumn("Wohnfl. m²", format="%.2f", min_value=0),
    "nutzflaeche": st.column_config.NumberColumn("Nutzfl. m²", format="%.2f", min_value=0),
    "zimmer": st.column_config.NumberColumn("Zi.", format="%.1f", min_value=0),
    "vermietet": st.column_config.SelectboxColumn("vermietet", options=list(JA_NEIN)),
    "ist_miete": st.column_config.NumberColumn("IST-Miete €/M", format="%.2f", min_value=0),
    "mietart": st.column_config.SelectboxColumn("Mietart", options=[r.value for r in RentType]),
    "nebenkosten_vorauszahlung": st.column_config.NumberColumn("NK-Vorausz. €", format="%.2f", min_value=0),
    "soll_miete": st.column_config.NumberColumn("SOLL-Miete €", format="%.2f", min_value=0),
    "mietbeginn": st.column_config.DateColumn("Mietbeginn", format="DD.MM.YYYY"),
    "letzte_erhoehung": st.column_config.DateColumn("Letzte Erhöhung", format="DD.MM.YYYY"),
    "vertragsart": st.column_config.SelectboxColumn("Vertrag", options=[v.value for v in LeaseType]),
    "hausgeld_gesamt": st.column_config.NumberColumn("Hausgeld ges. €", format="%.2f", min_value=0),
    "hausgeld_nicht_umlagefaehig": st.column_config.NumberColumn(
        "HG nicht umlagef. inkl. Rückl. €", format="%.2f", min_value=0
    ),
    "weg_zufuehrung": st.column_config.NumberColumn("WEG-Zuführung €", format="%.2f", min_value=0),
    "leerstand_zusatzkosten": st.column_config.NumberColumn("Leerstandskosten €", format="%.2f", min_value=0),
    "mea": st.column_config.NumberColumn("MEA", format="%.2f", min_value=0),
    "etage": st.column_config.NumberColumn(
        "Etage (0 = EG)", format="%d", min_value=ETAGE_MIN, max_value=GESCHOSSE_MAX, step=1
    ),
    "aussenflaeche": st.column_config.SelectboxColumn("Außenfläche", options=list(AUSSENFLAECHEN)),
    "notiz": st.column_config.TextColumn("Notiz"),
}


def lokalisieren(p: Property, anzeigen: bool = False) -> None:
    """Adresse über OpenStreetMap auflösen; ergänzt nur leere Felder (Bundesland, PLZ, Koordinaten)."""
    try:
        g = marktdaten.adresse_aufloesen(p.adresse, p.plz, p.ort)
    except Exception as exc:  # noqa: BLE001 – Netzfehler nur melden
        st.warning(f"Adresse nicht auflösbar: {exc}")
        return
    if not g:
        if anzeigen:
            st.warning("Adresse nicht gefunden – Koordinaten ggf. manuell eintragen.")
        return
    if p.plz and g.plz and g.plz != p.plz:  # falscher Treffer (z. B. Geschäft gleichen Namens): nicht still übernehmen
        st.warning(
            f"Adresssuche unsicher: gefunden wurde „{g.anzeige}“ mit PLZ {g.plz} statt {p.plz}. Koordinaten wurden "
            "nicht übernommen – bitte unter *Koordinaten* von Hand eintragen (z. B. aus einer Karte)."
        )
        return
    p.lat, p.lon = g.lat, g.lon
    if not p.bundesland and g.bundesland:
        p.bundesland = g.bundesland
        p.evidence["bundesland"] = SourceEvidence(
            feld="bundesland",
            wert=g.bundesland,
            status=Status.RECHERCHIERT,
            quelle="OpenStreetMap Nominatim",
            abrufdatum=date.today(),
        )
    if not p.plz and g.plz:
        p.plz = g.plz
    if anzeigen:
        st.success(f"Gefunden: {g.anzeige or g.name}")


DATEITYPEN = [*dokumente.DATEI_ENDUNGEN, *archiv.ARCHIV_ENDUNGEN]


def link_und_dateien_tab() -> None:
    """Ein Weg für Links und Dateien (Roadmap #23): einzeln oder gemischt, Unterlagen landen beim Objekt des Links."""
    st.caption(
        "Link(s) und/oder Dateien einfügen, dann **Einlesen** – auch beides zusammen. Unterlagen landen beim "
        "Objekt aus dem Link und werden auf Risiken geprüft. Lokal und kostenlos."
    )
    links_text = st.text_area(
        "Inserats-Links (einer pro Zeile)",
        height=90,
        placeholder="https://www.immobilienscout24.de/expose/…\nhttps://www.kleinanzeigen.de/s-anzeige/…",
    )
    files = st.file_uploader(
        "Dateien oder ganzer Objektordner als ZIP/RAR (PDF, Word, Excel, Bilder, E-Mail) – mehrere auf einmal",
        type=DATEITYPEN,
        accept_multiple_files=True,
        key="bulk_files",
    )
    if ss.prop:
        st.caption(f"Unterlagen ohne Link werden dem aktuellen Objekt zugeordnet: **{ss.prop.name}**")
    if st.button("Einlesen", type="primary"):
        links = links_aus_text(links_text)
        if not links and not files:
            st.info("Bitte einen Link einfügen oder Dateien auswählen.")
        elif len(links) == 1 and not files:
            url_import(links[0])
        else:
            ergebnis: list[dict] = []
            if len(links) == 1:
                ergebnis.append({"Quelle": links[0], "Typ": "Link", "Ergebnis": url_import(links[0], neu_laden=False)})
                dup = db.find_duplicate(listing_id_from_url(links[0]))
                if dup and ss.pid != dup:  # Inserat schon gespeichert: Unterlagen gehören zu diesem Objekt
                    set_current(db.load_property(dup), dup)
            elif links:
                ergebnis += links_einlesen(links)
            neue_links = dateien_einlesen(files, ergebnis) if files else []
            ss["_einlese_ergebnis"] = {"zeilen": ergebnis, "links": neue_links}
            nach_import(ss.pop("_import_meldungen_vorgemerkt", []))
    erg = ss.pop("_einlese_ergebnis", None)
    if erg:
        if erg["zeilen"]:
            st.dataframe(pd.DataFrame(erg["zeilen"]), hide_index=True, width="stretch")
        if erg["links"]:
            st.info(
                "In den Dokumenten gefundene Angebots-Links (oben einfügen zum Abrufen):\n" + "\n".join(erg["links"])
            )
        naechste_schritte(erg["zeilen"])
    import_abgleich_ui("url")
    belege_anzeigen()


def gleichnamig(name: str) -> int | None:
    """ID eines gespeicherten Objekts mit genau diesem Namen (z. B. derselbe Objektordner erneut eingelesen)."""
    return next((r["id"] for r in db.list_properties() if r["name"] == name), None)


def naechste_schritte(zeilen: list[dict]) -> None:
    """Nach dem Einlesen klar sagen, was noch zu tun ist (gescannte PDFs, Formular, Analyse)."""
    gescannt = [z["Quelle"].lstrip("↳ ") for z in zeilen if "gescanntes PDF" in str(z.get("Ergebnis", ""))]
    unterlagen = [z for z in zeilen if z.get("Typ") not in ("Link", "Archiv", "–", "Exposé")]
    schritte = []
    if not ss.prop:
        return
    schritte.append(
        f"Objekt **{ss.prop.name}** ist gespeichert (ID {ss.pid}) – unten unter *Noch offen* die Lücken füllen."
    )
    if gescannt:
        schritte.append(
            f"{len(gescannt)} gescannte PDF(s) ohne Text ({', '.join(gescannt)[:160]}): im Reiter **KI über claude.ai** "
            "→ *Unterlagen → Stärken & Risiken* das Unterlagen-Paket auswerten lassen (kostenlos)."
        )
    if unterlagen:
        schritte.append("Funde aus den Unterlagen: *Analyse → Risiken → Stärken & Risiken*.")
    schritte.append("Nicht interessant? Unter *Laden & Neu* oder im Dashboard löschen.")
    st.success("**Nächste Schritte**\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(schritte, 1)))
    st.page_link(SEITEN_OBJ["Analyse"], label="Zur Analyse", icon=":material/calculate:")


def links_einlesen(links: list[str]) -> list[dict]:
    """Mehrere Inserate nacheinander abrufen und speichern (ohne Abgleich je Feld: Lücken bleiben Lücken)."""
    zeilen = []
    for url in links:
        grund = betrieb.url_pruefen(url)
        if grund:
            zeilen.append({"Quelle": url, "Typ": "Link", "Ergebnis": f"nicht erlaubt – {grund}"})
            continue
        with st.spinner(f"Rufe {url[:60]} …"):
            ex = extract.fetch_url(url)
        dup = db.find_duplicate(ex.property.listing_id)
        if ex.erfolgreich:
            pid = db.save_property(ex.property, dup)
            a = run(ex.property, ss.ass, mit_prognose=False)
            db.save_analysis(pid, ex.property, ss.ass, a.to_dict(), "Import Link")
            status = ("aktualisiert" if dup else "neu angelegt") + f", Kaufpreis {eur(ex.property.kaufpreis, 0)}"
        else:
            status = "nicht lesbar – " + (ex.hinweise[0] if ex.hinweise else "Exposé als Datei oder Text einfügen")
        zeilen.append({"Quelle": url, "Typ": "Link", "Ergebnis": status})
    return zeilen


def dateien_einlesen(files: list, zeilen: list[dict]) -> list[str]:  # noqa: ANN001
    """Dateien auswerten: Archive entpacken, Exposés zuerst (sie bestimmen das Objekt), dann die Unterlagen zuordnen.

    Ein Archiv (z. B. Objektordner als ZIP/RAR) mit Exposé wird ein Objekt, benannt nach dem Archiv."""
    eintraege: list[tuple[str, bytes, str]] = []  # (Dateiname, Inhalt, Herkunft/Archivname)
    for f in files:
        if archiv.ist_archiv(f.name):
            try:
                inhalt = archiv.entpacken(f.name, f.getvalue())
            except archiv.ArchivFehler as exc:
                zeilen.append({"Quelle": f.name, "Typ": "Archiv", "Ergebnis": str(exc)})
                continue
            zeilen.append({"Quelle": f.name, "Typ": "Archiv", "Ergebnis": f"{len(inhalt)} Datei(en) entpackt"})
            eintraege += [(n, d, f.name) for n, d in inhalt if not archiv.ist_archiv(n)]
        else:
            eintraege.append((f.name, f.getvalue(), ""))
    gelesen = []
    for name, daten, herkunft in eintraege:
        try:
            text = dokumente.text_aus_datei(name, daten)
        except dokumente.DokumentFehler as exc:
            zeilen.append({"Quelle": name, "Typ": "–", "Ergebnis": str(exc)})
            continue
        gelesen.append((name, daten, herkunft, text, dokumente.dokumenttyp(text, name)))
    # je Archiv (bzw. lose Dateien) eine Gruppe; darin Exposés zuerst, sonst landen Unterlagen beim alten Objekt
    gruppen = list(dict.fromkeys(g[2] for g in gelesen))
    gelesen.sort(key=lambda g: (gruppen.index(g[2]), g[4] != "Exposé"))
    start = (ss.prop, ss.pid)  # Objekt vor dem Einlesen: Ziel für Unterlagen ohne eigenes Exposé
    mit_expose = {g[2] for g in gelesen if g[4] == "Exposé"}
    neue_links: list[str] = []
    aktuelle_gruppe = None
    for name, daten, herkunft, text, typ in gelesen:
        quelle_text = f"↳ {name}" if herkunft else name
        if herkunft != aktuelle_gruppe:
            aktuelle_gruppe = herkunft
            if herkunft and herkunft not in mit_expose:
                # Archiv ohne Exposé: zum Objekt von vorher, sonst neues Objekt mit dem Archivnamen
                if start[0] is not None:
                    set_current(*start)
                else:
                    set_current(Property(name=Path(herkunft).stem[:80], abrufdatum=date.today()), None)
        if typ == "Exposé":
            ex = extract_from_text(text, quelle=f"{herkunft} / {name}" if herkunft else name)
            vorher = ss.prop
            if vorher and vorher.url and not ex.property.url:
                # Link + Exposé-Datei zum selben Inserat: Lücken aus der Datei ergänzen, nichts überschreiben
                neu = importabgleich.zusammenfuehren(vorher, ex.property)
                if neu.name == Property.model_fields["name"].default:  # Platzhalter des gesperrten Links ersetzen
                    neu.name = Path(herkunft).stem[:80] if herkunft else importabgleich.objektname(neu, name)
                set_current(neu, ss.pid)
            else:
                # Archiv: dessen Name; lose Dateien: Ort/Straße statt „Datenblatt …“ als Objektname
                ex.property.name = (
                    Path(herkunft).stem[:80] if herkunft else importabgleich.objektname(ex.property, name)
                )
                dup = db.find_duplicate(ex.property.listing_id) or gleichnamig(ex.property.name)
                if dup:
                    # derselbe Ordner noch einmal: nur Lücken ergänzen, eigene Korrekturen bleiben
                    set_current(importabgleich.zusammenfuehren(db.load_property(dup), ex.property), dup)
                    zeilen.append(
                        {"Quelle": name, "Typ": typ, "Ergebnis": f"schon gespeichert (ID {dup}) – nur Lücken ergänzt"}
                    )
                else:
                    set_current(ex.property, None)
            pid = autosave("Import Datei") or save_current()  # auch ohne Kaufpreis speichern: Unterlagen hängen dran
            if not ex.erfolgreich:
                zeilen.append(
                    {"Quelle": name, "Typ": typ, "Ergebnis": "Kaufpreis nicht gefunden – im Formular ergänzen"}
                )
        if not ss.prop:
            set_current(Property(name=Path(herkunft or name).stem[:80], abrufdatum=date.today()), None)
        pid = ss.pid or save_current()
        aw = dokument_ablegen(pid, name, daten, typ)
        if typ == "Mietvertrag" and len(text.strip()) >= dokumente.MIN_TEXT:
            # Ist-Miete belegen: nur Lücken füllen, Abweichungen melden (nie überschreiben)
            angepasst, mv_meldungen = mietvertrag.anwenden(ss.prop, mietvertrag.auslesen(text, name), name)
            if angepasst is not ss.prop:
                set_current(angepasst, pid)
                save_current()
            aw.hinweise = mv_meldungen + aw.hinweise
        elif typ == "Energieausweis":
            angepasst, ea_meldungen = importabgleich.energiekennwert_anwenden(ss.prop, dokumente.energiekennwert(text))
            angepasst, kl_meldungen = importabgleich.energieklasse_anwenden(angepasst, dokumente.energieklasse(text))
            ea_meldungen += kl_meldungen
            if angepasst is not ss.prop:
                set_current(angepasst, pid)
                save_current()
            aw.hinweise = ea_meldungen + aw.hinweise
        elif typ == "Grundbuchauszug":
            angepasst, gb_meldungen = importabgleich.erbbaurecht_anwenden(ss.prop, aw.kennzahlen)
            if angepasst is not ss.prop:
                set_current(angepasst, pid)
                save_current()
            aw.hinweise = gb_meldungen + aw.hinweise
        neue_links += [u for u in aw.links if u not in neue_links]
        krit = sum(1 for x in aw.funde if x.schwere >= 3)
        if typ in (dokumente.BILD, "Kalkulation"):
            ergebnis = "abgelegt"
        elif len(text.strip()) < dokumente.MIN_TEXT:
            ergebnis = "abgelegt, nicht ausgewertet (kein Text)"  # „0 Funde“ wäre bei Scans irreführend
        else:
            ergebnis = f"{len(aw.funde)} Funde, davon {krit} kritisch" if aw.funde else "keine Risiko-Stichworte"
        zeilen.append(
            {
                "Quelle": quelle_text,
                "Typ": typ,
                "Ergebnis": ergebnis + ("; " + "; ".join(aw.hinweise) if aw.hinweise else ""),
            }
        )
    return neue_links


def unterlagen_paket_bereich() -> None:
    """Alle abgelegten PDFs des Objekts als eine (oder wenige) PDF für claude.ai – nichts wird hochgeladen."""
    docs = db.documents(ss.pid) if ss.pid else []
    if not docs:
        st.info(
            "Noch keine Unterlagen an diesem Objekt. Lade sie zuerst unter **Link & Dateien** hoch – dann erstellt das "
            "Tool hier ein Paket zum Hochladen. Oder hänge die Dateien auf claude.ai direkt an.",
            icon=":material/info:",
        )
        return
    st.caption(f"{len(docs)} Unterlage(n) am Objekt „{ss.prop.name}“ abgelegt.")
    if st.button("Unterlagen-Paket erstellen", icon=":material/picture_as_pdf:"):
        dateien = []
        for d in sorted(docs, key=lambda d: d["dateiname"]):
            pfad = Path(d["pfad"])
            if pfad.is_file():
                dateien.append((d["dateiname"], pfad.read_bytes()))
        name = betrieb.sicherer_dateiname(f"Unterlagen {ss.prop.name}", "Unterlagen")
        ss.ki_paket = (ss.pid, unterlagenpaket.erstellen(dateien, name))
    paket_pid, paket = ss.get("ki_paket") or (None, None)
    if paket is None or paket_pid != ss.pid:
        return
    if paket.teile:
        st.success(
            f"{len(paket.enthalten)} PDF(s) mit {paket.seiten} Seiten in {len(paket.teile)} Datei(en) "
            "zusammengefasst – auf claude.ai alle anhängen."
        )
        for dateiname, daten in paket.teile:
            st.download_button(
                f"{dateiname} herunterladen",
                daten,
                file_name=dateiname,
                mime="application/pdf",
                icon=":material/download:",
                key=f"ki_paket_{dateiname}",
            )
    if paket.zusaetzlich:
        st.info(
            "Zusätzlich selbst anhängen (keine PDFs): " + ", ".join(paket.zusaetzlich), icon=":material/attach_file:"
        )
    for f in paket.fehler:
        st.warning(f, icon=":material/warning:")


def ki_dokumente_uebernehmen(antwort: str) -> None:
    """claude.ai-Antwort zu Unterlagen: Funde und Kennzahlen an das Objekt hängen (fließen in Stärken & Risiken)."""
    d = ki.antwort_einlesen(antwort, ki.KiDokumente)
    pid = ss.pid or save_current()
    alle = [f for f in (db.kv_get(f"dokfunde:{pid}", []) or []) if f.get("datei") != "claude.ai"]
    alle += [
        {
            "kategorie": f.kategorie,
            "schwere": f.schwere,
            "erklaerung": f.beschreibung,
            "auszug": f.zitat or "",
            "betrag": f.betrag_eur,
            "datei": "claude.ai",
            "typ": "KI",
        }
        for f in d.funde
    ]
    db.kv_set(f"dokfunde:{pid}", alle)
    kz_neu = ki.dokumente_kennzahlen(d)
    if kz_neu:
        kz = wegunterlagen.zusammenfuehren(db.kv_get(f"dokkennzahlen:{pid}", {}) or {}, kz_neu)
        db.kv_set(f"dokkennzahlen:{pid}", kz)
    # Objektdaten nur ergänzen, nie überschreiben – Abweichungen melden
    angepasst, meldungen = importabgleich.erbbaurecht_anwenden(ss.prop, kz_neu)
    if d.endenergie_kwh_m2a:
        angepasst, m = importabgleich.energiekennwert_anwenden(angepasst, (d.endenergie_kwh_m2a, "claude.ai"))
        meldungen += m
    klasse = (d.energieeffizienzklasse or "").strip().upper()
    if klasse in ("A+", "A", "B", "C", "D", "E", "F", "G", "H"):
        angepasst, m = importabgleich.energieklasse_anwenden(angepasst, (klasse, "claude.ai"))
        meldungen += m
    if angepasst is not ss.prop:
        set_current(angepasst, pid)
        save_current()
    for m in meldungen:
        st.info(m, icon=":material/info:")
    positiv = sum(1 for f in d.funde if f.schwere == 0)
    kritisch = sum(1 for f in d.funde if f.schwere >= 2)
    st.success(
        f"{len(d.funde)} Funde übernommen ({positiv} positiv, {kritisch} zu prüfen oder kritisch). "
        "Alles steht jetzt unter **Analyse → Risiken → Stärken & Risiken**."
    )
    if d.fazit:
        st.markdown(f"**Fazit von Claude:** {d.fazit}")
    if not kz_neu:
        st.info("Keine Rücklagen- oder Maßnahmenzahlen in der Antwort – die Rücklage bleibt „unbekannt“.")


def ki_kostenlos_tab() -> None:
    art = st.radio(
        "Was soll ausgelesen werden?",
        ["Unterlagen → Stärken & Risiken (WEG, Wirtschaftsplan …)", "Exposé → Objektdaten"],
        horizontal=True,
    )
    unterlagen = art.startswith("Unterlagen")
    st.markdown(
        "**Kostenlos über dein Claude-Abo – ohne API-Kosten.** Das Tool schickt selbst nichts an eine KI. So geht’s:\n"
        + (
            "1. **Unterlagen-Paket erstellen** und herunterladen – alle PDFs des Objekts (auch eingescannte) in einer "
            "Datei.\n"
            if unterlagen
            else ""
        )
        + f"{2 if unterlagen else 1}. Den Auftragstext kopieren (Symbol oben rechts im Kasten).\n"
        f"{3 if unterlagen else 2}. Auf **claude.ai** einen neuen Chat öffnen, den Text einfügen und "
        + ("das Paket anhängen." if unterlagen else "Exposé (PDF, Fotos, Screenshots) anhängen.")
        + f"\n{4 if unterlagen else 3}. Claudes Antwort komplett kopieren und unten einfügen → **Übernehmen**."
    )
    if unterlagen:
        if not ss.prop:
            st.info("Bitte zuerst ein Objekt laden oder anlegen.", icon=":material/info:")
            return
        unterlagen_paket_bereich()
        st.code(ki.prompt_dokumente(), language=None)
    else:
        st.code(ki.prompt_expose(), language=None)
    antwort = st.text_area("Antwort von claude.ai hier einfügen", height=200, key="ki_antwort")
    if knopf("Übernehmen", antwort, "Bitte zuerst die Antwort von claude.ai einfügen.", type="primary"):
        try:
            if unterlagen:
                ki_dokumente_uebernehmen(antwort)
            else:
                data = ki.antwort_einlesen(antwort, ki.KiExpose)
                prop, hinweise = ki.ki_zu_property(data, "claude.ai (Abo)")
                for h in hinweise:
                    st.warning(h)
                set_current(prop, None)
                autosave("Import claude.ai")
                st.success(f"{len(prop.units)} Einheit(en) übernommen – bitte unten prüfen.")
        except ki.KiFehler as exc:
            st.error(str(exc))
    with st.expander("Optional: automatisch mit eigenem API-Schlüssel (kostenpflichtig)"):
        st.caption("Nur falls du doch einen Anthropic-API-Zugang nutzen willst (Einstellungen → KI).")
        dateien = st.file_uploader(
            "PDF oder Bilder", type=["pdf", "png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key="ki_files"
        )
        if st.button("Mit API auslesen", disabled=not dateien or not ki.verfuegbar(ss.get("api_key"))):
            try:
                with st.spinner("Claude liest das Exposé …"):
                    prop, hinweise = ki.extract_expose(
                        dateien=[(f.name, f.getvalue()) for f in dateien], api_key=ss.get("api_key")
                    )
                for h in hinweise:
                    st.warning(h)
                set_current(prop, None)
                autosave("Import KI-API")
            except ki.KiFehler as exc:
                st.error(str(exc))


def opt_bool_select(label: str, value, key: str):
    return JA_NEIN[st.selectbox(label, list(JA_NEIN), index=list(JA_NEIN).index(JA_NEIN_REV[value]), key=key)]


def nach_import(meldungen: list[tuple[str, str]]) -> None:
    """Neu laden, damit Seitenleiste und Maske das importierte Objekt zeigen; Meldungen bleiben erhalten."""
    ss["_import_meldungen"] = meldungen
    st.rerun()


# Beleg-Schlüssel aus extract.FIELD_PATTERNS → Anzeige; fehlt einer, wird er als unbekannt gemeldet
KERNFELDER = [
    ("kaufpreis", "Kaufpreis"),
    ("plz_ort", "PLZ/Ort"),
    ("baujahr", "Baujahr"),
    ("wohnflaeche", "Wohnfläche"),
    ("mieteinnahmen", "Mieteinnahmen"),
]


def url_import(url: str, neu_laden: bool = True) -> str:
    """Abruf mit sichtbarem Fortschritt (Roadmap #23); bei bekanntem Inserat Abgleich statt Überschreiben.

    ``neu_laden=False``: nicht sofort neu laden, weil danach noch Dateien zum selben Objekt eingelesen werden.
    Rückgabe: Ergebnis in einem Satz (für die Ergebnistabelle bei Link plus Dateien)."""
    dup = db.find_duplicate(listing_id_from_url(url))
    with st.status("Inserat wird abgerufen …", expanded=True) as status:
        st.write("1/3 · Adresse prüfen")
        grund = betrieb.url_pruefen(url)
        if grund:
            status.update(label=f"Abruf nicht erlaubt: {grund}", state="error")
            return f"nicht erlaubt – {grund}"
        st.write("2/3 · Seite abrufen und Felder mit Beleg auslesen")
        ex = extract.fetch_url(url)
        for h in ex.hinweise:
            st.markdown(design.marke(design.WARNUNG, h))
        ss["_import_belege"] = [e.model_dump(mode="json") for e in ex.evidence]
        if not ex.erfolgreich:
            status.update(
                label="Keine verwertbaren Daten – Exposé als Datei hochladen, Text einfügen oder KI über claude.ai nutzen",
                state="error",
            )
            if not dup:
                set_current(ex.property, None)  # URL bleibt erhalten, nichts erfunden
            return "Seite nicht lesbar (oft gesperrt) – Werte aus den Dateien übernommen, falls vorhanden"
        st.write(f"{len(ex.evidence)} Felder mit Beleg gefunden")
        st.write("3/3 · Abgleich mit gespeicherten Objekten")
        if dup:
            status.update(label=f"Inserat ist schon gespeichert (ID {dup}) – bitte Abgleich prüfen", state="complete")
            abgleich_vormerken(ex.property, dup, "url")
            return f"schon gespeichert (ID {dup}) – Abgleich unten prüfen"
        status.update(label=f"Fertig – {len(ex.evidence)} Felder übernommen", state="complete")
    set_current(ex.property, None)
    autosave("Import URL")
    meldungen = [("success", f"{len(ex.evidence)} Felder mit Beleg übernommen – bitte unten prüfen.")]
    if not neu_laden:
        ss["_import_meldungen_vorgemerkt"] = meldungen
        return f"{len(ex.evidence)} Felder mit Beleg übernommen"
    nach_import(meldungen)
    return ""


def abgleich_vormerken(neu: Property, pid: int, quelle: str) -> None:
    ss["_import_abgleich"] = {"pid": pid, "neu": neu.model_dump_json(), "quelle": quelle}


def import_abgleich_ui(quelle: str) -> None:
    """Erneuter Import eines gespeicherten Inserats: Ergänzungen zeigen, Widersprüche je Feld entscheiden."""
    offen = ss.get("_import_abgleich")
    if not offen or offen["quelle"] != quelle:
        return
    alt = db.load_property(offen["pid"])
    neu = Property.model_validate_json(offen["neu"])
    ab = importabgleich.vergleichen(alt, neu)
    with st.container(border=True):
        st.markdown(f"**Abgleich mit gespeichertem Objekt „{alt.name}“ (ID {offen['pid']})**")
        st.caption(
            "Eigene Korrekturen werden nicht still überschrieben. Neue Werte füllen nur Lücken; bei Widersprüchen "
            "entscheidest du je Feld (Standard: gespeicherter Wert)."
        )
        if ab.ergaenzt:
            st.markdown("Wird ergänzt (bisher unbekannt):")
            for u in ab.ergaenzt:
                st.markdown(f"- {u.bezeichnung}: **{u.neu}**")
        if ab.nur_gespeichert:
            st.caption("Im Import nicht gefunden, gespeicherter Wert bleibt: " + ", ".join(ab.nur_gespeichert))
        wahl: dict[str, str] = {}
        if ab.widersprueche:
            df = pd.DataFrame(
                [
                    {
                        "Feld": u.bezeichnung,
                        "gespeichert": u.alt,
                        "Import": u.neu,
                        "Beleg": u.beleg,
                        "Übernehmen": importabgleich.ALT,
                    }
                    for u in ab.widersprueche
                ]
            )
            bearbeitet = st.data_editor(
                df,
                hide_index=True,
                width="stretch",
                disabled=["Feld", "gespeichert", "Import", "Beleg"],
                column_config={
                    "Übernehmen": st.column_config.SelectboxColumn(
                        options=[importabgleich.ALT, importabgleich.NEU], required=True
                    )
                },
                key=f"abgleich_{quelle}_{offen['pid']}",
            )
            wahl = {u.feld: w for u, w in zip(ab.widersprueche, bearbeitet["Übernehmen"], strict=True)}
        else:
            st.success("Keine Widersprüche zum gespeicherten Objekt.")
        c1, c2 = st.columns(2)
        if c1.button("Abgleich übernehmen", type="primary", key=f"abgleich_ok_{quelle}"):
            set_current(importabgleich.zusammenfuehren(alt, neu, wahl), offen["pid"])
            autosave(f"Import {quelle.upper() if quelle == 'url' else 'Text'} (Abgleich)")
            ss.pop("_import_abgleich", None)
            n_neu = sum(1 for w in wahl.values() if w == importabgleich.NEU)
            nach_import(
                [
                    (
                        "success",
                        f"Abgleich übernommen: {len(ab.ergaenzt)} ergänzt, {n_neu} Widerspruch/Widersprüche mit Importwert.",
                    )
                ]
            )
        if c2.button("Verwerfen", key=f"abgleich_weg_{quelle}"):
            ss.pop("_import_abgleich", None)
            nach_import([("info", "Import verworfen – das gespeicherte Objekt ist unverändert.")])


def belege_anzeigen() -> None:
    """Quellenbelege des letzten Imports und welche Kernwerte unbekannt geblieben sind."""
    belege = ss.get("_import_belege")
    if belege is None:
        return
    with st.expander(f"Quellenbelege des letzten Imports ({len(belege)})", expanded=False):
        if belege:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Feld": b["feld"],
                            "Wert": b.get("wert") or "",
                            "Beleg": (b.get("auszug") or "")[:200],
                            "Quelle": b.get("quelle") or "",
                            "Abruf": b.get("abrufdatum") or "",
                        }
                        for b in belege
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
        gefunden = {b["feld"] for b in belege}
        fehlt = [name for feld, name in KERNFELDER if feld not in gefunden]
        if fehlt:
            st.warning("Unbekannt geblieben (bitte unten ergänzen, nie als 0 gerechnet): " + ", ".join(fehlt))


def page_capture() -> None:
    st.title("Objekt erfassen")
    for art, text in ss.pop("_import_meldungen", []):
        getattr(st, art)(text)
    # oben reserviert, gefüllt am Ende: so erscheint der Knopf auch direkt nach einem Import in diesem Lauf
    kopf = st.container()
    st.caption(
        "Ein Link oder ein Exposé genügt als Start. Ist die Seite gesperrt, das Exposé als Datei dazulegen oder den "
        "Text einfügen – es werden keine Zugangssperren umgangen und keine Daten erfunden. Alle Werte bleiben editierbar."
    )
    t_link, t_text, t_ki, t_mehr = st.tabs(
        [
            ":material/link: Link & Dateien",
            ":material/content_paste: Text einfügen",
            ":material/smart_toy: KI über claude.ai (kostenlos)",
            ":material/folder_open: Laden & Neu",
        ]
    )
    with t_link:
        link_und_dateien_tab()
    with t_text:
        st.caption(
            "Für gesperrte Seiten: Inserats- oder Exposé-Text markieren, kopieren und hier einfügen. "
            "PDF-Dateien lieber unter „Link & Dateien“ hochladen."
        )
        txt = st.text_area(
            "Exposé-/Inseratstext",
            height=220,
            help="Text aus Inserat oder PDF kopieren. Wird nur lokal ausgewertet.",
        )
        quelle = st.text_input("Quelle (URL oder Bezeichnung)", value="Exposé (Text eingefügt)")
        if knopf("Text auswerten", txt, "Bitte zuerst den Exposé-Text einfügen.", type="primary"):
            ex = extract_from_text(txt, quelle=quelle)
            if quelle.startswith("http"):
                ex.property.url = quelle
                ex.property.listing_id = listing_id_from_url(quelle)
            meldungen = [("warning", h) for h in ex.hinweise]
            ss["_import_belege"] = [e.model_dump(mode="json") for e in ex.evidence]
            dup = db.find_duplicate(ex.property.listing_id)
            if dup and ex.erfolgreich:
                abgleich_vormerken(ex.property, dup, "text")
            else:
                meldungen.append(("success", f"{len(ex.evidence)} Felder erkannt – bitte unten prüfen und ergänzen."))
                set_current(ex.property, dup)
                if ex.erfolgreich:
                    autosave("Import Text")
                nach_import(meldungen)
        import_abgleich_ui("text")
    with t_ki:
        ki_kostenlos_tab()
    with t_mehr:
        laden_und_neu()

    if ss.prop:
        st.divider()
        property_form()
    if ss.prop:
        with kopf:  # nach einem Import direkt weiter – nicht erst bis zu „Nächste Schritte“ scrollen
            links, rechts = st.columns([4, 1], vertical_alignment="center")
            links.caption(f"Aktuelles Objekt: **{ss.prop.name}**" + (f" (gespeichert, ID {ss.pid})" if ss.pid else ""))
            if rechts.button("Analyse öffnen", type="primary", icon=":material/calculate:", key="oben_analyse"):
                st.switch_page(SEITEN_OBJ["Analyse"])
            duplikat_hinweis()
            if ss.pid:
                akte = cockpit.akte_laden(db, ss.pid)
                fav = st.toggle("Als Favorit merken", value=akte.favorit, key=f"erf_fav_{ss.pid}")
                if fav != akte.favorit:
                    akte.favorit = fav
                    cockpit.akte_speichern(db, ss.pid, akte)


def duplikat_hinweis() -> None:
    """Warnt, wenn das Objekt einem gespeicherten ähnelt (Inserats-ID, Link, Adresse oder Ort+Fläche+Preis)."""
    vorhandene = []
    for r in db.list_properties():
        if r["id"] == ss.pid:
            continue
        try:
            vorhandene.append((r["id"], Property.model_validate_json(r["property_json"])))
        except ValueError:
            continue
    treffer = cockpit.moegliche_duplikate(ss.prop, vorhandene, ss.pid)
    for pid, name, grund in treffer:
        st.warning(
            f"Mögliches Duplikat: **{name}** (ID {pid}) – {grund}. Bitte prüfen, bevor du weiterarbeitest; "
            "bei Bedarf das doppelte Objekt unter „Weitere Wege“ löschen.",
            icon=":material/content_copy:",
        )


def laden_und_neu() -> None:
    """Seltener gebrauchte Wege: gespeichertes Objekt laden, leer anlegen, historische Beispiele."""
    st.markdown("**Gespeichertes Objekt laden**")
    rows = db.list_properties()
    if not rows:
        st.info("Noch keine Objekte gespeichert.")
    else:
        opts = {f"{r['name']} (ID {r['id']}, {r['status']})": r["id"] for r in rows}
        pick = st.selectbox("Objekt", list(opts))
        if st.button("Laden"):
            set_current(db.load_property(opts[pick]), opts[pick])
        with st.expander("Objekte löschen (nicht interessant)"):
            loeschen_ui(opts, "erfassen_loeschen")
    st.markdown("**Leeres Objekt anlegen** (alles von Hand eintragen)")
    n = st.number_input("Anzahl Wohnungen", 1, 50, 2)
    if st.button("Leeres Objekt anlegen"):
        set_current(
            Property(
                name="Neues Objekt",
                abrufdatum=date.today(),
                units=[Unit(bezeichnung=f"WE {i + 1}") for i in range(int(n))],
            ),
            None,
        )
    st.markdown("**Historische Beispiele**")
    exs = load_examples()
    st.caption(
        "Historische Vergleichsdaten – NICHT erneut verifiziert, nur als Startdaten. Gesamtmieten sind "
        "gleichmäßig auf Einheiten verteilt (Platzhalter)."
    )
    sel = st.selectbox("Beispiel", [e.name for e in exs])
    c1, c2 = st.columns(2)
    if c1.button("Beispiel laden"):
        set_current(next(e for e in exs if e.name == sel).model_copy(deep=True), None)
    if c2.button("Alle Beispiele in Datenbank übernehmen"):
        ass = ss.ass
        for e in exs:
            e.listing_id = f"beispiel:{e.name}"
            pid = db.save_property(e)
            a = run(e, ass, mit_prognose=False)
            db.save_analysis(pid, e, ass, a.to_dict(), label="Import historisch")
        st.success(f"{len(exs)} Beispiele gespeichert und analysiert.")


def property_form() -> None:
    p: Property = ss.prop
    st.subheader(f"Objektdaten: {p.name}")
    if p.evidence:
        with st.expander(f"Quellen & Belege ({len(p.evidence)} Felder)", icon=":material/fact_check:"):
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Feld": e.feld,
                            "Wert": e.wert,
                            "Status": e.status.value,
                            "Quelle": e.quelle,
                            "Abruf": e.abrufdatum,
                            "Auszug": e.auszug,
                        }
                        for e in p.evidence.values()
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
    fehlend = eingabe.fehlende_angaben(p)
    plausi = eingabe.plausibilitaet(p)
    if fehlend or plausi:
        krit = [f for f in fehlend if f.kritisch]
        with st.container(border=True):
            st.markdown(
                f"**:material/checklist: Noch offen:** {len(krit)} wichtige, {len(fehlend) - len(krit)} weitere Angaben"
                + (f" · {len(plausi)} auffällige Werte" if plausi else "")
            )
            for f in fehlend:
                st.markdown(f"- {'**' + f.feld + '**' if f.kritisch else f.feld} – {f.warum}")
            for t in plausi:
                st.markdown(f"- :material/warning: {t}")
    else:
        st.success("Alle wichtigen Angaben sind erfasst.", icon=":material/check_circle:")

    # Wertebereiche der Eingabefelder: Ausreißer (z. B. aus Importen) würden die Maske sonst abstürzen lassen
    bj_wert, bj_hinweis = eingabe.im_bereich(p.baujahr, eingabe.BAUJAHR_MIN, eingabe.BAUJAHR_MAX, "Baujahr")
    prov_wert, prov_hinweis = eingabe.im_bereich(
        p.provision_quote * 100 if p.provision_quote is not None else None,
        0.0,
        eingabe.PROVISION_MAX_PROZENT,
        "Provision %",
    )
    for h in (bj_hinweis, prov_hinweis):
        if h:
            st.warning(h)
    alle_spalten = st.toggle(
        "Alle Spalten der Einheitentabelle zeigen (Verträge, WEG-Zuführung, MEA …)",
        value=False,
        key="unit_alle_spalten",
    )

    with st.form("objekt"):
        st.markdown("##### 1 · Grunddaten")
        c1, c2, c3, c4 = st.columns([2, 2, 1, 2])
        name = c1.text_input("Bezeichnung", p.name)
        adresse = c2.text_input("Adresse (Straße Nr.)", p.adresse or "")
        plz = c3.text_input("PLZ", p.plz or "")
        ort = c4.text_input("Ort / Stadtteil", p.ort or "")
        c1, c2, c3, c4 = st.columns(4)
        bl_opts = ["unbekannt"] + BUNDESLAENDER
        bl = c1.selectbox("Bundesland", bl_opts, index=bl_opts.index(p.bundesland) if p.bundesland in bl_opts else 0)
        kaufpreis = c2.number_input("Kaufpreis €", min_value=0.0, value=p.kaufpreis, step=1000.0, format="%.2f")
        baujahr = c3.number_input(
            "Baujahr", min_value=eingabe.BAUJAHR_MIN, max_value=eingabe.BAUJAHR_MAX, value=bj_wert, step=1
        )
        frei = c4.checkbox("provisionsfrei", p.provisionsfrei)
        prov = c4.number_input(
            "Provision % inkl. USt",
            min_value=0.0,
            max_value=eingabe.PROVISION_MAX_PROZENT,
            value=prov_wert,
            step=0.01,
            format="%.2f",
        )

        st.markdown(
            "##### 2 · Einheiten\n"
            "IST-Miete nur laut Vertrag; SOLL-Miete ist nie gesicherter Ertrag. Nicht umlagefähiges Hausgeld *inkl.* "
            "WEG-Zuführung eintragen. Zeilen über das ＋ unter der Tabelle hinzufügen."
        )
        df = st.data_editor(
            units_to_df(p.units),
            column_config=UNIT_COLUMN_CONFIG,
            column_order=None if alle_spalten else UNIT_COLS_KOMPAKT,
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            key=f"units_{id(p)}",
        )

        st.markdown("##### 3 · Weitere Angaben (aufklappen)")
        with st.expander("Erwerb: Provision-Details, Inventar, Renovierung"):
            c1, c2, c3 = st.columns(3)
            prov_min = c1.number_input(
                "Mindestprovision €", min_value=0.0, value=p.provision_mindestbetrag, format="%.2f"
            )
            prov_fix = c2.number_input("Provision fest €", min_value=0.0, value=p.provision_fest, format="%.2f")
            weitere = c3.number_input(
                "Weitere Erwerbskosten €", min_value=0.0, value=float(p.weitere_erwerbskosten), format="%.2f"
            )
            c1, c2, c3 = st.columns(3)
            inventar = c1.number_input(
                "davon Inventar € (ohne GrESt)", min_value=0.0, value=p.inventar_kaufpreis, format="%.2f"
            )
            reno = c2.number_input(
                "Renovierung sofort € (gesondert)", min_value=0.0, value=float(p.renovierung_sofort), format="%.2f"
            )
            reno_fin = c3.checkbox("Renovierung mitfinanzieren", p.renovierung_finanziert)
        with st.expander("Gebäude, Energie und WEG"):
            c1, c2, c3 = st.columns(3)
            heizung = c1.text_input("Heizung", p.heizung or "")
            ek_opts = ["unbekannt", "A+", "A", "B", "C", "D", "E", "F", "G", "H"]
            ek = c2.selectbox(
                "Energieklasse", ek_opts, index=ek_opts.index(p.energieklasse) if p.energieklasse in ek_opts else 0
            )
            kennwert = c3.number_input("Kennwert kWh/(m²a)", min_value=0.0, value=p.energiekennwert, format="%.1f")
            c1, c2, c3 = st.columns(3)
            stellpl = c1.number_input("Stellplätze", min_value=0, value=p.stellplaetze, step=1)
            einheiten = c2.number_input("Rechtliche Einheiten", min_value=0, value=p.rechtliche_einheiten, step=1)
            ruecklage = c3.number_input(
                "WEG-Rücklage Bestand (anteilig) €", min_value=0.0, value=p.weg_ruecklage_bestand, format="%.2f"
            )
            c1, c2, c3 = st.columns(3)
            with c1:
                erbbau = opt_bool_select("Erbbaurecht", p.erbbaurecht, "erbbau")
            with c2:
                denkmal = opt_bool_select("Denkmal", p.denkmal, "denkmal")
            sanierung = c3.text_input("Sanierungen", p.sanierung or "")
            c1, c2, c3 = st.columns(3)
            with c1:
                erhaltung = opt_bool_select("Erhaltungs-/Milieuschutzsatzung", p.erhaltungssatzung, "erhaltung")
            with c2:
                sangebiet = opt_bool_select("Sanierungsgebiet", p.sanierungsgebiet, "sanierungsgebiet")
            letzte_mod = c3.number_input(
                "Letzte Modernisierung (Jahr)",
                min_value=eingabe.BAUJAHR_MIN,
                max_value=eingabe.BAUJAHR_MAX,
                value=eingabe.im_bereich(
                    p.letzte_modernisierung, eingabe.BAUJAHR_MIN, eingabe.BAUJAHR_MAX, "Modernisierung"
                )[0],
                step=1,
            )
            c1, c2, c3 = st.columns(3)
            geschosse = c1.number_input(
                "Geschosse im Haus",
                min_value=1,
                max_value=GESCHOSSE_MAX,
                value=eingabe.im_bereich(p.gesamtetagen, 1, GESCHOSSE_MAX, "Geschosse")[0],
                step=1,
            )
            with c2:
                aufzug = opt_bool_select("Aufzug", p.aufzug, "aufzug")
            grundstueck = c3.number_input(
                "Grundstücksfläche gesamt m²", min_value=0.0, value=p.grundstueck_qm, format="%.0f"
            )
            st.caption(
                "Etage und Balkon/Terrasse/Garten je Wohnung: in der Einheitentabelle unter „Alle Spalten … zeigen“."
            )
        with st.expander("Angaben laut Inserat (zum Abgleich), Link, Mängel und Notizen"):
            c1, c2, c3 = st.columns(3)
            url = c1.text_input("Inserats-URL", p.url or "")
            wfl_ang = c2.number_input(
                "Wohnfläche lt. Inserat m²", min_value=0.0, value=p.angegebene_wohnflaeche_gesamt, format="%.2f"
            )
            miete_ang = c3.number_input(
                "Miete lt. Inserat €/Monat", min_value=0.0, value=p.angegebene_miete_gesamt, format="%.2f"
            )
            c1, c2 = st.columns(2)
            maengel = c1.text_area("Bekannte Mängel (eine Zeile je Mangel)", "\n".join(p.maengel), height=90)
            beschr = c2.text_area("Notizen / Beschreibung", p.beschreibung or "", height=90)
        with st.expander("Koordinaten (werden sonst aus der Adresse ermittelt)"):
            c1, c2 = st.columns(2)
            lat = c1.number_input("Breitengrad (lat)", min_value=-90.0, max_value=90.0, value=p.lat, format="%.6f")
            lon = c2.number_input("Längengrad (lon)", min_value=-180.0, max_value=180.0, value=p.lon, format="%.6f")
        submitted = st.form_submit_button("Übernehmen", type="primary", icon=":material/check:")
    if submitted:
        try:
            new = p.model_copy(deep=True)
            new.name, new.url, new.adresse, new.plz, new.ort = (
                name,
                url or None,
                adresse or None,
                plz or None,
                ort or None,
            )
            new.listing_id = new.listing_id or (listing_id_from_url(url) if url else None)
            new.bundesland = None if bl == "unbekannt" else bl
            new.kaufpreis, new.baujahr = kaufpreis, int(baujahr) if baujahr else None
            new.provisionsfrei = frei
            new.provision_quote = prov / 100 if prov is not None else None
            new.provision_mindestbetrag, new.provision_fest = prov_min or None, prov_fix
            new.weitere_erwerbskosten, new.inventar_kaufpreis = weitere, inventar or None
            new.renovierung_sofort, new.renovierung_finanziert = reno, reno_fin
            new.rechtliche_einheiten = int(einheiten) if einheiten is not None else None
            new.heizung, new.energieklasse, new.energiekennwert = (
                heizung or None,
                None if ek == "unbekannt" else ek,
                kennwert,
            )
            new.stellplaetze, new.sanierung = stellpl, sanierung or None
            new.erbbaurecht, new.denkmal, new.weg_ruecklage_bestand = erbbau, denkmal, ruecklage
            new.erhaltungssatzung, new.sanierungsgebiet = erhaltung, sangebiet
            new.letzte_modernisierung = int(letzte_mod) if letzte_mod else None
            new.gesamtetagen = int(geschosse) if geschosse else None
            new.aufzug, new.grundstueck_qm = aufzug, grundstueck or None
            new.angegebene_wohnflaeche_gesamt, new.angegebene_miete_gesamt = wfl_ang, miete_ang
            new.maengel = [m.strip() for m in maengel.splitlines() if m.strip()]
            new.beschreibung = beschr or None
            new.lat, new.lon = lat, lon
            new.units = df_to_units(df)
            ss.prop = Property.model_validate(new.model_dump())
            if (ss.prop.adresse or ss.prop.ort) and ss.prop.lat is None:
                lokalisieren(ss.prop)
            pid = autosave("Erfassung")
            st.success("Übernommen" + (f" und gespeichert (ID {pid})" if pid else "") + ". Weiter unter „Analyse“.")
        except Exception as exc:  # noqa: BLE001 – Eingabefehler verständlich melden, nicht abbrechen
            st.warning(eingabe.fehlertext(exc), icon=":material/edit_note:")
    c1, c2 = st.columns([1, 3])
    if c1.button("Adresse auflösen (Koordinaten, Bundesland, PLZ)", icon=":material/location_on:"):
        lokalisieren(p, anzeigen=True)
    c2.caption("Es wird nur die Objektadresse an OpenStreetMap Nominatim übertragen; Ergebnisse werden lokal gecacht.")
