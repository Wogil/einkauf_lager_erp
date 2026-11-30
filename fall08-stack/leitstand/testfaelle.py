"""Testfälle v2: festgelegte Ergebnisse (testfaelle/soll.csv) gegen die Ergebnisse eines Durchlaufs abgleichen.

Je Testfall werden bis zu fünf Punkte geprüft, jeder nur, wenn Soll und Ist vorliegen:
  entscheidung  Vorschlag = ergebnis_soll (oder ergebnis_auch)
  weiche        Weg der Regelprüfung vor dem Agenten = weiche_soll
  befunde       alle Codes aus befunde_soll gemeldet („mindestens enthalten“, Gegenprüfung 29.11.). Weitere Warnungen und kritische
                Befunde werden als „zusätzlich“ angezeigt, zählen aber nicht als Fehler – ob zu viel angehalten wird, zeigen Weiche
                und Entscheidung.
  freigabe      Freigabestufe beginnt mit freigabe_soll
  betrag        betrag_soll steht als Betrag in einem Befund oder in einem Einwand des Agenten (± 0,01 €)
Ein Testfall ist bestanden, wenn alle prüfbaren Punkte stimmen. Zeilen mit `bedingung` gelten nur, wenn der Durchlauf mit genau
diesen Grenzwerten lief (Konfigurationstests K1, K2); Standardzeilen nur ohne abweichende Grenzwerte.
Reine Funktionen ohne Datenbank: testbar ohne Stack (tests/test_testfaelle.py).
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

PRUEFPUNKTE = ("entscheidung", "weiche", "befunde", "freigabe", "betrag")
FREIGABE = {"sachbearbeitung": "Sachbearbeitung", "abteilungsleitung": "Abteilungsleitung", "geschäftsführung": "Kaufmännische Geschäftsführung",
            "geschaeftsfuehrung": "Kaufmännische Geschäftsführung"}
ENTSCHEIDUNGEN = ("freigeben", "klaeren", "ablehnen")
# .env-Varianten des Prüfdienstes → Schlüssel der Konfiguration (wie ENV_VARIANTEN in pruefdienst/app/config.py)
ENV_PFADE = {"GRENZE_SACHBEARBEITUNG": "freigabe.grenze_sachbearbeitung", "AGENT_PRUEFUNG_AB_BRUTTO": "wege.agent_pruefung_ab_brutto"}

_cache: dict = {"merkmal": None, "zeilen": []}


def norm_rnr(rnr) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(rnr or "").upper())


def _liste(s: str) -> list[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def _zahl(s):
    if s is None or str(s).strip() == "":
        return None
    try:
        return float(str(s).strip().replace(",", "."))
    except ValueError:
        return str(s).strip().lower()


def bedingung_lesen(s: str) -> dict:
    out = {}
    for teil in _liste(s):
        if "=" not in teil:
            raise ValueError(f"Bedingung ohne „=“: {teil}")
        k, v = teil.split("=", 1)
        out[k.strip()] = _zahl(v)
    return out


def lesen(pfad: Path) -> list[dict]:
    """soll.csv lesen und prüfen. Zeilen mit # am Anfang sind Kommentare."""
    with open(pfad, encoding="utf-8") as f:
        roh = list(csv.DictReader((z for z in f if not z.startswith("#") and z.strip()), delimiter=";"))
    zeilen, fehler = [], []
    for i, z in enumerate(roh, 1):
        z = {k: (v or "").strip() for k, v in z.items() if k}
        soll = z.get("ergebnis_soll")
        if soll not in ENTSCHEIDUNGEN + ("keine_rechnung",):
            fehler.append(f"Zeile {i} ({z.get('testfall')}): ergebnis_soll „{soll}“")
        if z.get("ergebnis_auch") and z["ergebnis_auch"] not in ENTSCHEIDUNGEN:
            fehler.append(f"Zeile {i} ({z.get('testfall')}): ergebnis_auch „{z['ergebnis_auch']}“")
        if z.get("weiche_soll") and z["weiche_soll"] not in ("A", "B", "C"):
            fehler.append(f"Zeile {i} ({z.get('testfall')}): weiche_soll „{z['weiche_soll']}“")
        if z.get("freigabe_soll") and z["freigabe_soll"].lower() not in FREIGABE:
            fehler.append(f"Zeile {i} ({z.get('testfall')}): freigabe_soll „{z['freigabe_soll']}“")
        try:
            bedingung = bedingung_lesen(z.get("bedingung", ""))
        except ValueError as e:
            fehler.append(f"Zeile {i} ({z.get('testfall')}): {e}")
            bedingung = {}
        zeilen.append({
            "testfall": z.get("testfall"), "mail_datei": z.get("mail_datei"), "rechnungsnr": z.get("rechnungsnr") or None,
            "lieferant": z.get("lieferant") or None, "kategorie": z.get("kategorie") or None, "ergebnis_soll": soll,
            "ergebnis_auch": z.get("ergebnis_auch") or None, "weiche_soll": z.get("weiche_soll") or None,
            "befunde_soll": _liste(z.get("befunde_soll", "")), "freigabe_soll": z.get("freigabe_soll") or None,
            "betrag_soll": _zahl(z.get("betrag_soll")), "bedingung": bedingung, "pruefziel": z.get("pruefziel") or None,
            "bemerkung": z.get("bemerkung") or None,
        })
    if fehler:
        raise ValueError("testfaelle/soll.csv: " + "; ".join(fehler))
    return zeilen


def laden(pfad: Path) -> list[dict]:
    """soll.csv, zwischengespeichert bis zur nächsten Änderung der Datei. Fehlt sie: keine Testfälle."""
    try:
        st = pfad.stat()
    except FileNotFoundError:
        return []
    merkmal = (st.st_mtime_ns, st.st_size)
    if _cache["merkmal"] != merkmal:
        _cache["zeilen"], _cache["merkmal"] = lesen(pfad), merkmal
    return _cache["zeilen"]


def muster_zeilen(soll: list[dict]) -> list[dict]:
    """Standardzeilen als Einträge der Musterlösung (Entscheidung je Rechnung) – für Trefferquote, Fall08-Index usw.
    Gepflegt in testfaelle/soll.csv, im Leitstand nicht bearbeitbar."""
    out = {}
    for z in soll:
        if z["bedingung"] or z["ergebnis_soll"] == "keine_rechnung":
            continue
        k = (z["mail_datei"], z["rechnungsnr"])
        if k in out:  # dieselbe Mail für zwei Testfälle (W4/E5): einmal zählen
            out[k]["testfall"] += "," + z["testfall"]
            continue
        out[k] = {"mail_datei": z["mail_datei"], "rechnungsnr": z["rechnungsnr"], "lieferant": z["lieferant"], "kategorie": z["kategorie"],
                  "ergebnis_soll": z["ergebnis_soll"], "ergebnis_auch": z["ergebnis_auch"], "betrag_soll": z["betrag_soll"],
                  "grund_soll": " · ".join(filter(None, [z["pruefziel"], z["bemerkung"]])), "quelle": f"Testfall {z['testfall']} (testfaelle/soll.csv)",
                  "sicherheit": "hoch", "geprueft_von": "Testpaket v2", "testfall": z["testfall"], "geaendert_am": None}
    return list(out.values())


def grenzwerte(e: dict) -> dict:
    """Abweichende Grenzwerte, mit denen eine Rechnung geprüft wurde: {schluessel: wert} (.env-Variante und Leitstand)."""
    g = e.get("grenzwerte") or {}
    out = {ENV_PFADE.get(k, k): _zahl(v) for k, v in (g.get("env") or {}).items()}
    for k, v in (g.get("leitstand") or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = float(v)
        elif isinstance(v, bool):
            out[k] = "aus" if v is False else v
        else:
            out[k] = v
    return out


def _gleich(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) < 1e-6
    if a in (False, "aus", "false") and b in (False, "aus", "false"):
        return True
    return a == b


def gilt(zeile: dict, gw: dict) -> bool:
    """Gilt diese Soll-Zeile für eine Rechnung, die mit den Grenzwerten `gw` geprüft wurde?"""
    if zeile["bedingung"]:
        return all(k in gw and _gleich(gw[k], v) for k, v in zeile["bedingung"].items()) and set(gw) <= set(zeile["bedingung"])
    return not gw


def _passend(zeile: dict, faelle: list[dict]) -> dict | None:
    """Ergebnis zur Soll-Zeile: gleiche Mail, Rechnungsnummer gleich (auch normalisiert, z. B. 26060234/1 ↔ 26060234-1),
    sonst die einzige Rechnung der Mail."""
    eigene = [f for f in faelle if f.get("mail_datei") == zeile["mail_datei"]]
    for f in eigene:
        if f.get("rechnungsnr") == zeile["rechnungsnr"]:
            return f
    n = norm_rnr(zeile["rechnungsnr"])
    for f in eigene:
        if n and norm_rnr(f.get("rechnungsnr")) == n:
            return f
    return eigene[0] if len(eigene) == 1 else None


def _betraege(f: dict) -> list[float]:
    werte = [float(v) for v in (f.get("betraege") or {}).values() if isinstance(v, (int, float))]
    werte += [float(a["betrag"]) for a in (f.get("abweichungen") or []) if isinstance(a, dict) and isinstance(a.get("betrag"), (int, float))]
    return werte


def pruefen(zeile: dict, f: dict) -> dict:
    """Soll gegen Ist für eine Rechnung. Rückgabe: {punkt: True/False/None, ...} + Ist-Werte für die Anzeige."""
    p: dict = {}
    ist_e = f.get("entscheidung")
    p["entscheidung"] = None if not ist_e else ist_e in (zeile["ergebnis_soll"], zeile["ergebnis_auch"])
    weiche = f.get("weiche")
    p["weiche"] = None if not zeile["weiche_soll"] or not weiche else weiche == zeile["weiche_soll"]
    befunde = f.get("befunde")
    fehlen, zusaetzlich = [], []
    if befunde is None:
        p["befunde"] = None
    else:
        fehlen = [c for c in zeile["befunde_soll"] if c not in befunde]
        zusaetzlich = sorted(c for c, s in befunde.items() if s in ("warnung", "kritisch") and c not in zeile["befunde_soll"])
        p["befunde"] = not fehlen
    stufe = f.get("freigabe_stufe")
    p["freigabe"] = None if not zeile["freigabe_soll"] or not stufe else stufe.startswith(FREIGABE[zeile["freigabe_soll"].lower()])
    if zeile["betrag_soll"] is None or not isinstance(zeile["betrag_soll"], float):
        p["betrag"] = None
    else:
        p["betrag"] = any(abs(w - zeile["betrag_soll"]) < 0.01 for w in _betraege(f))
    return {"punkte": p, "fehlen": fehlen, "zusaetzlich": zusaetzlich,
            "ist": {"entscheidung": ist_e, "weiche": weiche, "weg": f.get("weg"), "freigabe": stufe,
                    "befunde": sorted(befunde) if befunde is not None else None}}


def abgleichen(soll: list[dict], faelle: list[dict], dateien) -> list[dict]:
    """Alle Testfälle, deren Mail in diesem Durchlauf eingespielt wurde, gegen dessen Ergebnisse prüfen.

    status: bestanden | nicht_bestanden | fehlt (kein Ergebnis zur Rechnung) | nicht_anwendbar (Bedingung passt nicht zu den
    Grenzwerten des Laufs; zählt nicht mit)."""
    dateien = set(dateien or [])
    out = []
    for z in soll:
        if z["mail_datei"] not in dateien:
            continue
        basis = {"testfall": z["testfall"], "mail_datei": z["mail_datei"], "rechnungsnr": z["rechnungsnr"], "pruefziel": z["pruefziel"],
                 "soll": {"entscheidung": z["ergebnis_soll"], "auch": z["ergebnis_auch"], "weiche": z["weiche_soll"],
                          "befunde": z["befunde_soll"], "freigabe": z["freigabe_soll"], "betrag": z["betrag_soll"]},
                 "bedingung": z["bedingung"] or None}
        eigene = [f for f in faelle if f.get("mail_datei") == z["mail_datei"]]
        if z["ergebnis_soll"] == "keine_rechnung":
            ok = not eigene
            out.append({**basis, "status": "bestanden" if ok else "nicht_bestanden",
                        "punkte": {"entscheidung": ok}, "fehlen": [], "zusaetzlich": [],
                        "ist": {"entscheidung": eigene[0].get("entscheidung") if eigene else "keine Rechnung"}})
            continue
        f = _passend(z, faelle)
        if f is None or not f.get("entscheidung"):
            if z["bedingung"]:  # Konfigurationstest ohne passenden Lauf: nicht werten
                out.append({**basis, "status": "nicht_anwendbar", "punkte": {}, "fehlen": [], "zusaetzlich": [], "ist": {}})
            else:
                out.append({**basis, "status": "fehlt", "punkte": {}, "fehlen": [], "zusaetzlich": [], "ist": {}})
            continue
        gw = grenzwerte(f)
        if not gilt(z, gw):
            out.append({**basis, "status": "nicht_anwendbar", "punkte": {}, "fehlen": [], "zusaetzlich": [], "ist": {},
                        "grenzwerte": gw or None})
            continue
        r = pruefen(z, f)
        ok = all(v is not False for v in r["punkte"].values())
        out.append({**basis, **r, "status": "bestanden" if ok else "nicht_bestanden", "grenzwerte": gw or None})
    return out


def zusammenfassen(abgleiche: list[list[dict]]) -> dict:
    """Mehrere Läufe (z. B. Wiederholungen einer Konfiguration) zusammenfassen.

    Rückgabe: {gewertet, bestanden, quote, fehlt, punkte: {punkt: {z, n}}, je_testfall: {id|mail: {bestanden, gewertet, ...}}}"""
    punkte = {k: {"z": 0, "n": 0} for k in PRUEFPUNKTE}
    je: dict[str, dict] = {}
    gewertet = bestanden = fehlt = 0
    for liste in abgleiche:
        for t in liste:
            if t["status"] == "nicht_anwendbar":
                continue
            key = f"{t['testfall']}|{t['mail_datei']}"
            j = je.setdefault(key, {"testfall": t["testfall"], "mail_datei": t["mail_datei"], "rechnungsnr": t["rechnungsnr"],
                                    "pruefziel": t["pruefziel"], "soll": t["soll"], "bedingung": t.get("bedingung"),
                                    "gewertet": 0, "bestanden": 0, "fehlt": 0, "laeufe": []})
            j["gewertet"] += 1
            gewertet += 1
            if t["status"] == "fehlt":
                j["fehlt"] += 1
                fehlt += 1
            if t["status"] == "bestanden":
                j["bestanden"] += 1
                bestanden += 1
            j["laeufe"].append({k: t.get(k) for k in ("status", "punkte", "fehlen", "zusaetzlich", "ist")})
            for k, v in (t.get("punkte") or {}).items():
                if v is not None:
                    punkte[k]["n"] += 1
                    punkte[k]["z"] += int(bool(v))
    return {"gewertet": gewertet, "bestanden": bestanden, "fehlt": fehlt,
            "quote": (bestanden / gewertet) if gewertet else None, "punkte": punkte,
            "je_testfall": dict(sorted(je.items(), key=lambda kv: _sortier(kv[1]["testfall"])))}


def _sortier(tid: str):
    m = re.match(r"([A-Z]+)(\d+)", tid or "")
    reihe = "RWEXK"
    return (reihe.index(m.group(1)[0]) if m and m.group(1)[0] in reihe else 9, int(m.group(2)) if m else 0, tid or "")
