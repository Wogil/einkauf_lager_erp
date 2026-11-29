"""Unterlagen zu einem Vorschlag: Rechnung (Original), Bestellung (Auszug aus WAVE) und Preisvereinbarung (PDF aus dem Share).

Sie werden in der Ergebnis-Mail verlinkt (signierte Links, wie „Rechnung ansehen“) und als Anhang mitgeschickt,
damit die zuständige Person Rechnung, Bestellung und Vereinbarung nebeneinander sieht, ohne WAVE zu öffnen.

Bestellungen und Wareneingänge gibt es nur als WAVE-Daten. Der Bestellauszug wird deshalb als PDF erzeugt und ist
als Auszug gekennzeichnet (kein Originalbeleg). Er zeigt den Stand am Eingangstag der Rechnung, wie die Regelprüfung.
"""

from __future__ import annotations

import io
from datetime import date, datetime
from pathlib import Path

from . import config, db
from . import stammdaten as sd

PREIS_CODES = {"PREIS_ABWEICHUNG", "PREISVEREINBARUNG_ANGEWENDET", "PREIS_UNTER_REFERENZ", "ZUSCHLAG_NICHT_VEREINBART"}
SCHRIFT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
SCHRIFT_FETT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def _rechnung(rechnung_id: str) -> tuple[dict, dict]:
    r = db.eins("SELECT r.dokument_ids, r.extrakt, r.pruefung, v.eingang FROM app.rechnung r "
                "JOIN app.vorgang v ON v.id = r.vorgang_id WHERE r.id=%s", (rechnung_id,))
    if not r:
        raise KeyError("Rechnung unbekannt")
    return r, (r["pruefung"] or {})


def _stichtag(r: dict) -> date:
    e = r["eingang"]
    return e.date() if isinstance(e, datetime) else e


def _preisvereinbarung_datei(lieferant: str | None, jahr: int) -> Path | None:
    ordner = config.PREISVEREINBARUNG_DIR / str(jahr)
    if not lieferant or not ordner.is_dir():
        return None
    besten = None
    for f in ordner.glob("*.pdf"):
        name = f.stem.replace(f"Preisvereinbarung {jahr}", "").strip()
        q = sd.aehnlich(name, lieferant)
        if q >= 0.9 and (besten is None or q > besten[0]):
            besten = (q, f)
    return besten[1] if besten else None


def liste(rechnung_id: str) -> list[dict]:
    """Welche Unterlagen gibt es zu dieser Rechnung? [{art, titel, dateiname, mime}]"""
    r, p = _rechnung(rechnung_id)
    z = p.get("zuordnung") or {}
    x = r["extrakt"] or {}
    out = []
    d = db.eins("SELECT dateiname, typ FROM app.dokument WHERE id = ANY(%s) ORDER BY (typ='pdf') DESC LIMIT 1", (r["dokument_ids"],))
    if d:
        out.append({"art": "rechnung", "titel": f"Rechnung {x.get('rechnungsnr') or ''}".strip(), "dateiname": d["dateiname"],
                    "mime": "application/pdf" if d["typ"] == "pdf" else "application/xml",
                    "hinweis": "Original" if d["typ"] == "pdf" else "Original (XRechnung, XML)"})
    if z.get("bestell_nr") and sd.bestellung(z["bestell_nr"]):
        out.append({"art": "bestellung", "titel": f"Bestellung {z['bestell_nr']}", "dateiname": f"Bestellung_{z['bestell_nr']}.pdf",
                    "mime": "application/pdf", "hinweis": f"Auszug aus WAVE, Stand {_stichtag(r):%d.%m.%Y}"})
    codes = {b["code"] for b in p.get("befunde") or []}
    if codes & PREIS_CODES:
        f = _preisvereinbarung_datei(z.get("lieferant"), _stichtag(r).year)
        if f:
            out.append({"art": "preisvereinbarung", "titel": f"Preisvereinbarung {_stichtag(r).year}", "dateiname": f.name,
                        "mime": "application/pdf", "hinweis": "Einkauf"})
    return out


def inhalt(rechnung_id: str, art: str) -> tuple[bytes, str, str]:
    """(Inhalt, Dateiname, MIME-Typ) einer Unterlage."""
    eintrag = next((u for u in liste(rechnung_id) if u["art"] == art), None)
    if not eintrag:
        raise KeyError(f"Keine Unterlage {art}")
    r, p = _rechnung(rechnung_id)
    if art == "rechnung":
        d = db.eins("SELECT pfad FROM app.dokument WHERE id = ANY(%s) ORDER BY (typ='pdf') DESC LIMIT 1", (r["dokument_ids"],))
        return Path(d["pfad"]).read_bytes(), eintrag["dateiname"], eintrag["mime"]
    if art == "bestellung":
        return bestellauszug_pdf((p.get("zuordnung") or {})["bestell_nr"], _stichtag(r)), eintrag["dateiname"], eintrag["mime"]
    f = _preisvereinbarung_datei((p.get("zuordnung") or {}).get("lieferant"), _stichtag(r).year)
    return f.read_bytes(), eintrag["dateiname"], eintrag["mime"]


# --------------------------------------------------------------------------- Bestellauszug (PDF)

def _zahl(x, stellen: int = 2) -> str:
    if x is None:
        return "–"
    s = f"{float(x):,.{stellen}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s.rstrip("0").rstrip(",") if stellen == 3 else s


def bestellauszug_pdf(bestell_nr: str, stichtag: date) -> bytes:
    from fpdf import FPDF
    from fpdf.fonts import FontFace

    b = sd.bestellung(bestell_nr)
    if not b:
        raise KeyError("Bestellung unbekannt")
    lief = sd.lieferant(b["lieferanten_nr"]) or {}
    einkaeufer = sd.mitarbeiter(b["einkaeufer_pnr"]) if b.get("einkaeufer_pnr") else None
    we = sd.wareneingaenge(b["bestell_nr"], stichtag)
    berechnet = sd.bereits_berechnet(b["bestell_nr"], stichtag, "")

    pdf = FPDF(format="A4")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, 16)
    pdf.add_font("dv", "", str(SCHRIFT))
    pdf.add_font("dv", "B", str(SCHRIFT_FETT))
    pdf.set_title(f"Bestellung {b['bestell_nr']}")
    pdf.add_page()

    pdf.set_font("dv", "", 8)
    pdf.set_text_color(110, 108, 104)
    pdf.cell(0, 5, f"Auszug aus WAVE · Stand {stichtag:%d.%m.%Y} (Eingangstag der Rechnung) · erstellt vom Prüfdienst, kein Originalbeleg",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(29, 29, 27)
    pdf.set_font("dv", "B", 18)
    pdf.cell(0, 11, f"Bestellung {b['bestell_nr']}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    kopf = [("Lieferant", f"{lief.get('name') or '?'} (Nr. {b['lieferanten_nr']})"),
            ("Bestelldatum", f"{b['bestelldatum']:%d.%m.%Y}" if b.get("bestelldatum") else "–"),
            ("Bestellart", b.get("bestellart") or "–"),
            ("Kostenstelle", b.get("kostenstelle") or "–"),
            ("Einkauf", (einkaeufer or {}).get("name") or b.get("einkaeufer_pnr") or "–"),
            ("Bestellwert netto", f"{_zahl(b.get('netto_summe'))} €")]
    if b.get("alt_bestell_nr"):
        kopf.insert(1, ("Alte Bestellnummer", b["alt_bestell_nr"]))
    for k, v in kopf:
        pdf.set_font("dv", "", 9)
        pdf.set_text_color(110, 108, 104)
        pdf.cell(42, 6, k)
        pdf.set_text_color(29, 29, 27)
        pdf.cell(0, 6, str(v), new_x="LMARGIN", new_y="NEXT")

    kopfzeile = FontFace(emphasis="BOLD", fill_color=(243, 242, 239))

    def abschnitt(titel: str):
        pdf.ln(5)
        pdf.set_font("dv", "B", 11)
        pdf.cell(0, 7, titel, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("dv", "", 8.5)

    abschnitt("Positionen")
    with pdf.table(col_widths=(9, 20, 62, 15, 12, 20, 22), text_align=("RIGHT", "LEFT", "LEFT", "RIGHT", "LEFT", "RIGHT", "RIGHT"),
                   headings_style=kopfzeile, line_height=5.5, borders_layout="HORIZONTAL_LINES") as t:
        t.row(["Pos", "Artikel", "Bezeichnung", "Menge", "Einh.", "Preis €", "Wert €"])
        for p in b["positionen"]:
            t.row([str(p["pos"]), p.get("artikel_nr") or "", p.get("bezeichnung") or "", _zahl(p.get("menge"), 3),
                   p.get("einheit") or "", _zahl(p.get("preis")), _zahl(p.get("positionswert"))])

    abschnitt(f"Wareneingänge bis {stichtag:%d.%m.%Y}")
    if we:
        with pdf.table(col_widths=(26, 22, 34, 12, 20, 18), text_align=("LEFT", "LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT"),
                       headings_style=kopfzeile, line_height=5.5, borders_layout="HORIZONTAL_LINES") as t:
            t.row(["Wareneingang", "Datum", "Lieferschein", "Pos", "Menge", "gesperrt"])
            for w in we:
                t.row([w["we_nr"], f"{w['eingangsdatum']:%d.%m.%Y}", w.get("lieferschein_lieferant") or "–", str(w.get("bestell_pos") or ""),
                       _zahl(w.get("menge"), 3), _zahl(w.get("gesperrt_menge"), 3) if w.get("gesperrt_menge") else "–"])
    else:
        pdf.cell(0, 6, "Noch kein Wareneingang gebucht.", new_x="LMARGIN", new_y="NEXT")

    abschnitt(f"Bereits berechnet (Rechnungen vor dem {stichtag:%d.%m.%Y})")
    if berechnet:
        with pdf.table(col_widths=(20, 30), text_align=("RIGHT", "RIGHT"), width=60, align="LEFT",
                       headings_style=kopfzeile, line_height=5.5, borders_layout="HORIZONTAL_LINES") as t:
            t.row(["Pos", "Menge"])
            for pos, menge in sorted(berechnet.items(), key=lambda kv: int(kv[0])):
                t.row([pos, _zahl(menge, 3)])
    else:
        pdf.cell(0, 6, "Zu dieser Bestellung wurde vorher noch nichts berechnet.", new_x="LMARGIN", new_y="NEXT")

    puffer = io.BytesIO()
    pdf.output(puffer)
    return puffer.getvalue()
