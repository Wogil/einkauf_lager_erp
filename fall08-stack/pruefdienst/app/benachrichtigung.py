"""Ergebnis-Mail an die zuständige Person (HTML), mit Entscheidungs-Links.

Aufbau (angelehnt an Rechnungs- und Freigabe-Mails gängiger Buchhaltungs-Tools): eine Karte, oben Lieferant und
Betrag groß, darunter der Vorschlag mit Kurzbegründung und den Entscheidungsknöpfen, danach die Gründe, die
Belege des Agenten mit Quellen, Hinweise und die Details (Bestellung, Freigabe, Skonto, Kontierung).
Nur Tabellen und Inline-Styles, damit Outlook & Co. die Mail sauber darstellen.
"""

from __future__ import annotations

import base64
import html
from urllib.parse import urlencode

from . import config, db, unterlagen, weg
from .vorgang import empfaenger, link_token

esc = html.escape

FARBE = {"freigeben": "#1f7a4d", "klaeren": "#a15c00", "ablehnen": "#b3261e"}
TOENUNG = {"freigeben": "#eaf5ef", "klaeren": "#fdf3e1", "ablehnen": "#fbeae8"}
RAND = {"freigeben": "#cfe6d9", "klaeren": "#f0dcb4", "ablehnen": "#f1cbc6"}
LABEL = {"freigeben": "FREIGEBEN", "klaeren": "KLÄREN", "ablehnen": "ABLEHNEN"}
WORT = {"freigeben": "Freigeben", "klaeren": "Klären", "ablehnen": "Ablehnen"}
WEG_AKTION = {"A": "freigeben", "B": "klaeren", "C": "ablehnen"}  # Farbe des Weg-Etiketts

TEXT, GRAU, LINIE, HINTERGRUND = "#1d1d1b", "#6f6d68", "#e7e5e0", "#f3f2ef"
SCHRIFT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif"
BANK_ABSENDER = {"C2", "C3"}


def _eur(x) -> str:
    if x is None:
        return "–"
    return f"{float(x):,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _datum(iso: str | None) -> str:
    if not iso:
        return "–"
    j, m, t = iso[:10].split("-")
    return f"{t}.{m}.{j}"


def link(rechnung_id: str, aktion: str) -> str:
    return config.ENTSCHEIDUNG_URL + "?" + urlencode({"r": rechnung_id, "a": aktion, "t": link_token(rechnung_id, aktion)})


def unterlage_link(rechnung_id: str, art: str) -> str:
    basis = config.BELEG_URL.rsplit("/", 1)[0]  # …/beleg → Prüfdienst-Adresse
    return f"{basis}/unterlage?" + urlencode({"r": rechnung_id, "a": art, "t": link_token(rechnung_id, f"unterlage:{art}")})


def _verlinken(text_html: str, verweise: dict[str, str]) -> str:
    """Erwähnungen (z. B. der Bestellnummer) in bereits escaptem Text mit der Unterlage verlinken."""
    for wort, url in verweise.items():
        if wort and wort in text_html:
            text_html = text_html.replace(wort, f"<a href='{esc(url)}' style='color:inherit'>{wort}</a>", 1)
    return text_html


def _unterlagen(rechnung_id: str) -> tuple[list[dict], list[dict]]:
    """(Liste der Unterlagen mit Link, Anhänge für den Mailversand). Fehler hier dürfen die Mail nicht verhindern."""
    try:
        liste = unterlagen.liste(rechnung_id)
    except Exception:
        return [], []
    for u in liste:
        u["url"] = unterlage_link(rechnung_id, u["art"])
    anhaenge = []
    if config.UNTERLAGEN_ANHAENGEN:
        for u in liste:
            try:
                daten, name, mime = unterlagen.inhalt(rechnung_id, u["art"])
                anhaenge.append({"dateiname": name, "mime": mime, "inhalt_base64": base64.b64encode(daten).decode()})
            except Exception:
                u["fehler"] = True
    return liste, anhaenge


# --------------------------------------------------------------------------- Bausteine

def _etikett(text: str, aktion: str) -> str:
    return (f"<span style='display:inline-block;padding:3px 10px;border-radius:999px;background:{TOENUNG[aktion]};"
            f"border:1px solid {RAND[aktion]};color:{FARBE[aktion]};font-size:12px;font-weight:600;white-space:nowrap'>{esc(text)}</span>")


def _abschnitt(titel: str, inhalt: str, untertitel: str = "") -> str:
    if not inhalt:
        return ""
    unter = f"<div style='color:{GRAU};font-size:13px;margin:2px 0 0'>{untertitel}</div>" if untertitel else ""
    return (f"<tr><td style='padding:22px 24px 0'>"
            f"<div style='font-size:15px;font-weight:600;color:{TEXT}'>{titel}</div>{unter}"
            f"<table role='presentation' width='100%' cellpadding='0' cellspacing='0' style='border-collapse:collapse;margin-top:10px'>{inhalt}</table>"
            f"</td></tr>")


def _zeile(text: str, meta: str = "", betrag=None, erste: bool = False) -> str:
    rand = "" if erste else f"border-top:1px solid {LINIE};"
    meta_html = f"<div style='color:{GRAU};font-size:12px;margin-top:3px;line-height:1.45'>{meta}</div>" if meta else ""
    rechts = (f"<td style='{rand}padding:10px 0 10px 16px;text-align:right;vertical-align:top;white-space:nowrap;"
              f"font-weight:600;font-size:14px'>{_eur(betrag)}</td>") if betrag is not None else f"<td style='{rand}'></td>"
    return (f"<tr><td style='{rand}padding:10px 0;vertical-align:top;font-size:14px;line-height:1.45;color:{TEXT}'>{text}{meta_html}</td>"
            f"{rechts}</tr>")


def _kv(schluessel: str, wert: str, erste: bool = False) -> str:
    rand = "" if erste else f"border-top:1px solid {LINIE};"
    return (f"<tr><td style='{rand}padding:8px 16px 8px 0;color:{GRAU};font-size:13px;vertical-align:top;white-space:nowrap;width:130px'>{schluessel}</td>"
            f"<td style='{rand}padding:8px 0;font-size:13px;color:{TEXT};vertical-align:top;line-height:1.45'>{wert}</td></tr>")


def _knopf(url: str, text: str, aktion: str, primaer: bool) -> str:
    if primaer:
        stil = f"background:{FARBE[aktion]};border:1px solid {FARBE[aktion]};color:#ffffff"
    else:
        stil = f"background:#ffffff;border:1px solid #d6d3cc;color:{TEXT}"
    return (f"<td style='padding:0 8px 8px 0'><a href='{esc(url)}' style='display:inline-block;padding:10px 16px;border-radius:8px;"
            f"{stil};font-size:14px;font-weight:600;text-decoration:none;font-family:{SCHRIFT}'>{text}</a></td>")


def _skonto(sk: dict) -> str:
    if sk.get("moeglich") and sk.get("abgelaufen_bei_eingang"):
        return f"Skontofrist ({_datum(sk['skonto_bis'])}) war bei Eingang bereits abgelaufen"
    if sk.get("moeglich"):
        return (f"<b>{sk['prozent']:g} % = {_eur(sk['betrag'])}</b> bei Freigabe bis <b>{_datum(sk['freigabe_spaetestens'])}</b>"
                f"<br><span style='color:{GRAU}'>Skonto bis {_datum(sk['skonto_bis'])} · letzter Zahlungslauf {_datum(sk['letzter_zahlungslauf'])}</span>")
    return "kein Skonto"


WERKZEUG_TEXT = {"get_bestellung": "Bestellung", "get_preisvereinbarung": "Preisvereinbarung", "suche_rechnungen": "frühere Rechnungen",
                 "get_lieferant": "Lieferantenstamm", "suche_register": "Handelsregister", "lese_rechnung": "Belegtext",
                 "seitenbild": "Seitenbild"}
ART_TEXT = {"einwand": ("Einwand", "klaeren"), "ergaenzung": ("Ergänzung", "ablehnen")}
URTEIL_TEXT = {"zu_streng": "Vorschlag zu streng", "zu_mild": "Vorschlag zu mild"}


def _einleitung(vs: dict, gruende: list[dict]) -> str:
    if vs.get("zusammenfassung") and vs.get("modus") != "mehrstufig":  # SRW: Zusammenfassung des Agenten
        return vs["zusammenfassung"]
    if vs.get("agent_ergebnis") == "aufgeloest":
        return "Der Prüfbedarf wurde vom Agenten mit Quellen aufgelöst; die erneute Regelprüfung ist ohne Beanstandung."
    e, n = vs["entscheidung"], len(gruende)
    if e == "freigeben":
        return "Alle Prüfungen ohne Beanstandung. Kontierung, Freigabestufe und Skonto sind vorbereitet."
    if n == 1:
        if e == "ablehnen":
            return "Die Prüfung hat einen Punkt gefunden, der gegen eine Freigabe spricht."
        return "Die Prüfung hat einen Punkt gefunden, der vor einer Freigabe geklärt werden muss."
    if e == "ablehnen":
        return f"Die Prüfung hat {n} Punkte gefunden, die gegen eine Freigabe sprechen."
    return f"Die Prüfung hat {n} Punkte gefunden, die vor einer Freigabe geklärt werden müssen."


def _naechster_schritt(vs: dict, f: dict, gruende: list[dict]) -> str:
    """Nur im Modus mehrstufig, Weg C: Kreditorenbuchhaltung klärt, danach Freigabestufe."""
    if vs.get("modus") != "mehrstufig" or vs.get("weg") != "C":
        return ""
    rueckruf = any(weg.KRITERIUM.get(b.get("code") or "") in BANK_ABSENDER for b in gruende)
    text = ("Bitte klären Sie den Fall"
            + (" – eine Bankverbindung nur per Rückruf über die Rufnummer im Lieferantenstamm bestätigen" if rueckruf else "")
            + ". Die Freigabe erteilt danach " + (esc(f["name"]) if f.get("name") else "die Freigabestufe")
            + (f" ({esc(f['stufe'])})" if f.get("stufe") else "") + ".")
    return f"<div style='margin-top:10px;font-size:13px;color:{TEXT};line-height:1.5'><b>Nächster Schritt:</b> {text}</div>"


def _pruefweg(vs: dict) -> str:
    w, k = vs.get("weg"), vs.get("kriterium") or ""
    teile = [f"<b>Weg {esc(w or '?')} · {esc(weg.WEG_TEXT.get(w, ''))}</b>",
             f"{esc(k)} – {esc(weg.KRITERIUM_TEXT.get(k, ''))}"]
    ausl = (vs.get("agent_einstellung") or {}).get("ausloeser") or {}
    if ausl.get("kriterium"):
        teile.append(f"Auslöser {esc(ausl['kriterium'])} – {esc(weg.KRITERIUM_TEXT.get(ausl['kriterium'], ''))}")
    if vs.get("agent_ergebnis"):
        teile.append("Agent: " + ("aufgelöst, erneute Regelprüfung ohne Beanstandung" if vs["agent_ergebnis"] == "aufgeloest"
                                  else "nicht aufgelöst"))
    return "<br>".join(teile)


def _agent_abschnitt(vs: dict, gruende: list[dict], verweise: dict[str, str]) -> tuple[str, str]:
    """Zeilen und Untertitel für den Agenten-Abschnitt: nur was von der Regelprüfung abweicht."""
    if not gruende:
        return "", ""
    quelle_stil = f"display:inline-block;padding:1px 7px;border-radius:4px;background:{HINTERGRUND};color:{GRAU}"
    zeilen = []
    for b in gruende:
        art = b.get("art")
        if art == "bewertung":
            if b.get("urteil") not in URTEIL_TEXT:
                continue
            marke = _etikett(URTEIL_TEXT[b["urteil"]], "ablehnen" if b["urteil"] == "zu_mild" else "freigeben")
            zeilen.append((f"{marke}<div style='margin-top:6px'>{esc(b.get('text') or '')}</div>", "", None))
            continue
        titel, farbe = ART_TEXT.get(art, ("Beleg", "klaeren"))
        marke = _etikett(titel + (f" · {b['code']}" if b.get("code") else ""), farbe)
        meta = f"<span style='{quelle_stil}'>Quelle</span> {_verlinken(esc(str(b.get('quelle') or '–')), verweise)}"
        if b.get("betrag_regeln") is not None and b.get("betrag") is not None:
            meta = f"Agent: {_eur(b['betrag'])} statt {_eur(b['betrag_regeln'])} laut Regelprüfung<br>" + meta
        zeilen.append((f"{marke}<div style='margin-top:6px'>{esc(b.get('text') or '')}</div>", meta, b.get("betrag")))
    if not zeilen:
        zeilen.append(("Keine Abweichung – der Agent bestätigt die Befunde und den Vorschlag der Regelprüfung.", "", None))
    html_ = "".join(_zeile(t, m, betrag, i == 0) for i, (t, m, betrag) in enumerate(zeilen))
    werkzeuge = [WERKZEUG_TEXT[w] for w in dict.fromkeys((vs.get("agent_einstellung") or {}).get("werkzeugaufrufe") or [])
                 if w in WERKZEUG_TEXT]
    unter = "Nur Abweichungen von der Regelprüfung." + (f" Nachgeschlagen: {esc(', '.join(werkzeuge))}." if werkzeuge else "")
    return html_, unter


# --------------------------------------------------------------------------- Mail

def benachrichtigung(rechnung_id: str) -> dict | None:
    r = db.eins("SELECT r.*, v.absender, v.betreff AS mail_betreff, v.eingang, v.quelle FROM app.rechnung r "
                "JOIN app.vorgang v ON v.id = r.vorgang_id WHERE r.id=%s", (rechnung_id,))
    vs = db.eins("SELECT * FROM app.vorschlag WHERE rechnung_id=%s ORDER BY erstellt_am DESC LIMIT 1", (rechnung_id,))
    if not r or not vs:
        return None
    x, p = r["extrakt"], r["pruefung"] or {}
    z = p.get("zuordnung", {})
    f = vs["freigabe"] or {}
    e = vs["entscheidung"]
    mehrstufig = vs.get("modus") == "mehrstufig"
    nur_ki = vs.get("modus") == "agent" and (vs.get("agent_einstellung") or {}).get("pruefmodus") == "C1"
    an = empfaenger(vs)

    liste, anhaenge = _unterlagen(rechnung_id)
    url = {u["art"]: u["url"] for u in liste}
    verweise = {}
    if z.get("bestell_nr") and "bestellung" in url:
        verweise[esc(z["bestell_nr"])] = url["bestellung"]
    if "preisvereinbarung" in url:
        verweise["Preisvereinbarung"] = url["preisvereinbarung"]
    if x.get("rechnungsnr") and "rechnung" in url:
        verweise[esc(x["rechnungsnr"])] = url["rechnung"]

    regel_gruende = [b for b in vs["begruendungen"] if b.get("herkunft") != "agent" and b.get("code") != "OK"]
    agent_gruende = [b for b in vs["begruendungen"] if b.get("herkunft") == "agent"]
    hinweise = [] if nur_ki else [b for b in p.get("befunde", []) if b["schwere"] == "info"]  # C1: keine Regelbefunde zeigen
    einleitung = _einleitung(vs, regel_gruende)

    if mehrstufig:
        quelle = "Regelprüfung und Agent" if vs.get("agent_ergebnis") and vs["quelle"] == "agent" else "Regelprüfung"
    elif nur_ki:
        quelle = "KI-Agent (C1)"
    else:
        quelle = "Agent (SRW)" if vs["quelle"] == "agent" else "Regelprüfung"
    weg_etikett = (_etikett(f"Weg {vs['weg']} · {weg.WEG_TEXT.get(vs['weg'], '')}", WEG_AKTION.get(vs["weg"], "klaeren"))
                   if mehrstufig and vs.get("weg") else "")

    # ---- Gründe der Regelprüfung
    gruende_html = "".join(
        _zeile(esc(b.get("text") or ""),
               _verlinken(" · ".join(esc(str(v)) for v in (b.get("beleg"), b.get("bezug")) if v), verweise),
               b.get("betrag"), i == 0)
        for i, b in enumerate(regel_gruende))
    # ---- Agent: nur Abweichungen von der Regelprüfung (Einwände, Ergänzungen) und Kritik am Regelvorschlag
    agent_html, agent_unter = _agent_abschnitt(vs, agent_gruende, verweise)
    hinweise_html = "".join(_zeile(f"<span style='color:{GRAU}'>{esc(b['text'])}</span>", erste=(i == 0)) for i, b in enumerate(hinweise))

    # ---- Details
    lieferant = f"{esc(z.get('lieferant') or x.get('lieferant', {}).get('name') or '?')}"
    details = [
        ("Lieferant", lieferant + (f" <span style='color:{GRAU}'>· Nr. {esc(z['lieferanten_nr'])}</span>" if z.get("lieferanten_nr")
                                   else f" <span style='color:{FARBE['ablehnen']}'>· nicht im Lieferantenstamm</span>")),
        ("Bestellung", _verlinken(esc(z.get("bestell_nr") or x.get("bestellnr") or "–"), verweise)
         + (f" <span style='color:{GRAU}'>· Wareneingang {esc(', '.join(z['wareneingaenge']))}</span>" if z.get("wareneingaenge") else "")),
        ("Eingang", f"{r['eingang']:%d.%m.%Y, %H:%M} Uhr<br><span style='color:{GRAU}'>{esc(r.get('absender') or r['quelle'])}</span>"),
        ("Freigabe", f"{esc(f.get('stufe') or '–')}<br><span style='color:{GRAU}'>{esc(f.get('name') or '')}"
                     + (f", {esc(f['funktion'])}" if f.get("funktion") else "")
                     + (f" · Frist {f['frist_werktage']} Werktage" if f.get("frist_werktage")
                        else f" · Frist {f['frist_arbeitstage']} Arbeitstage" if f.get("frist_arbeitstage") else "") + "</span>"),
        ("Skonto", _skonto(vs["skonto"] or {})),
    ]
    if mehrstufig and vs.get("weg"):
        details.append(("Prüfweg", _pruefweg(vs)))
    elif nur_ki:
        ae = vs.get("agent_einstellung") or {}
        details.append(("Prüfweg", f"<b>C1 · nur KI-Agent</b><br>{esc(ae.get('modell') or '?')}{' · Denkmodus' if ae.get('thinking') else ''}"
                                   " – ohne Regelprüfung, ohne Leitplanken"))
    details_html = "".join(_kv(k, v, i == 0) for i, (k, v) in enumerate(details))

    kont = vs["kontierung"] or []
    kont_html = ""
    if kont:
        kopf = "".join(f"<td style='padding:6px 12px 6px 0;color:{GRAU};font-size:12px;{a}'>{t}</td>"
                       for t, a in (("Sachkonto", ""), ("KST", ""), ("Netto", "text-align:right"), ("Grundlage", "")))
        kont_html = f"<tr>{kopf}</tr>" + "".join(
            f"<tr><td style='border-top:1px solid {LINIE};padding:8px 12px 8px 0;font-size:13px;font-weight:600'>{esc(str(k.get('sachkonto')))}</td>"
            f"<td style='border-top:1px solid {LINIE};padding:8px 12px 8px 0;font-size:13px'>{esc(str(k.get('kostenstelle') or '–'))}</td>"
            f"<td style='border-top:1px solid {LINIE};padding:8px 12px 8px 0;font-size:13px;text-align:right;white-space:nowrap'>{_eur(k.get('betrag_netto'))}</td>"
            f"<td style='border-top:1px solid {LINIE};padding:8px 0;font-size:12px;color:{GRAU}'>{esc(k.get('quelle') or '')}</td></tr>"
            for k in kont)

    beleg_link = config.BELEG_URL + "?" + urlencode({"r": rechnung_id, "t": link_token(rechnung_id, "beleg")})
    if liste:
        unterlagen_html = "".join(
            f"<a href='{esc(u['url'])}' style='display:inline-block;margin:0 6px 6px 0;padding:6px 10px;border:1px solid {LINIE};"
            f"border-radius:6px;background:{HINTERGRUND};color:{TEXT};text-decoration:none;font-size:13px'>"
            f"<b>{esc(u['titel'])}</b> <span style='color:{GRAU}'>· {esc(u['hinweis'])}</span></a>" for u in liste)
    else:
        unterlagen_html = (f"<a href='{esc(beleg_link)}' style='display:inline-block;margin:0 6px 6px 0;padding:6px 10px;border:1px solid {LINIE};"
                           f"border-radius:6px;background:{HINTERGRUND};color:{TEXT};text-decoration:none;font-size:13px'><b>Rechnung ansehen</b></a>")
    knoepfe = "".join(_knopf(link(rechnung_id, a), WORT[a], a, a == e) for a in ("freigeben", "klaeren", "ablehnen"))

    body = f"""<div style="margin:0;padding:0;background:{HINTERGRUND}">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">{esc(einleitung)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{HINTERGRUND};font-family:{SCHRIFT};color:{TEXT}">
<tr><td align="center" style="padding:24px 8px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:640px;background:#ffffff;border:1px solid {LINIE};border-radius:12px;border-collapse:separate">

<tr><td style="padding:18px 24px;border-bottom:1px solid {LINIE}">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
    <td style="font-size:13px;color:{GRAU}">Rechnungsprüfung · Voßkamp Pumpenwerk</td>
    <td style="text-align:right">{weg_etikett}</td>
  </tr></table>
</td></tr>

<tr><td style="padding:26px 24px 4px">
  <div style="font-size:13px;color:{GRAU}">Guten Tag {esc(an.get('name') or '')}, bitte prüfen Sie diese Eingangsrechnung.</div>
  <div style="font-size:16px;font-weight:600;margin-top:14px">{lieferant}</div>
  <div style="font-size:34px;line-height:1.15;font-weight:700;letter-spacing:-0.5px;margin-top:4px">{_eur(x.get('brutto'))}</div>
  <div style="font-size:13px;color:{GRAU};margin-top:6px">Rechnung {esc(x.get('rechnungsnr') or '?')} vom {_datum(x.get('datum'))} · netto {_eur(x.get('netto'))}</div>
</td></tr>

<tr><td style="padding:20px 24px 0">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{TOENUNG[e]};border:1px solid {RAND[e]};border-radius:10px;border-collapse:separate">
  <tr><td style="padding:16px 18px">
    <div style="font-size:12px;color:{GRAU};text-transform:uppercase;letter-spacing:0.6px">Vorschlag · {esc(quelle)}</div>
    <div style="font-size:20px;font-weight:700;color:{FARBE[e]};margin-top:2px">{WORT[e]}</div>
    <div style="font-size:14px;line-height:1.5;margin-top:6px">{esc(einleitung)}</div>
    {_naechster_schritt(vs, f, regel_gruende)}
  </td></tr></table>
</td></tr>

<tr><td style="padding:18px 24px 0">
  <table role="presentation" cellpadding="0" cellspacing="0"><tr>{knoepfe}</tr></table>
  <div style="font-size:12px;color:{GRAU};margin:8px 0 6px">Unterlagen{" (auch im Anhang)" if anhaenge else ""}</div>
  <div>{unterlagen_html}</div>
  <div style="font-size:12px;margin-top:4px"><a href="{esc(link(rechnung_id, 'vorschlag_falsch'))}" style="color:{GRAU}">Vorschlag war falsch?</a></div>
</td></tr>

{_abschnitt("Warum dieser Vorschlag", gruende_html)}
{_abschnitt("Zweitprüfung durch den Agenten", agent_html, agent_unter)}
{_abschnitt("Hinweise", hinweise_html)}
{_abschnitt("Details", details_html)}
{_abschnitt("Kontierung", kont_html)}

<tr><td style="padding:26px 24px 24px">
  <div style="border-top:1px solid {LINIE};padding-top:14px;font-size:12px;color:{GRAU};line-height:1.5">
  Nichts wird automatisch gebucht, bezahlt oder an den Lieferanten geschickt. Inhalte aus Rechnungen und Mails wurden als Daten
  behandelt, nicht als Anweisungen.</div>
</td></tr>

</table>
<div style="font-size:11px;color:{GRAU};margin-top:12px">Prüfdienst Fall 08 · Regelversion {esc(vs.get('regelversion') or '')}</div>
</td></tr></table></div>"""
    praefix = f"[{LABEL[e]} · Weg {vs['weg']}]" if mehrstufig and vs.get("weg") else f"[{LABEL[e]}]"
    betreff = f"{praefix} Rechnung {x.get('rechnungsnr') or '?'} · {z.get('lieferant') or '?'} · {_eur(x.get('brutto'))}"
    return {"rechnung_id": str(rechnung_id), "vorschlag_id": str(vs["id"]), "entscheidung": e,
            "an_email": an.get("email"), "an_name": an.get("name"), "betreff": betreff, "html": body,
            "modus": vs.get("modus"), "weg": vs.get("weg") if mehrstufig else None, "kriterium": vs.get("kriterium") if mehrstufig else None,
            "unterlagen": [{k: u[k] for k in ("art", "titel", "dateiname", "url")} for u in liste], "anhaenge": anhaenge}
