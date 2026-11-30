"""Grenzwerte zur Laufzeit ändern (Leitstand, Reiter „Grenzwerte“).

Grundlage bleibt die Datei konfiguration/<mandant>.toml (+ Varianten aus der .env, config.BASIS). Der Leitstand speichert
nur Abweichungen davon in app.einstellung (Schlüssel 'grenzwerte'), wie beim Prüfmodus. Vor jeder Anfrage an den
Prüfdienst übernimmt `aktualisieren()` den aktuellen Stand, wenn er sich geändert hat. Jede Prüfung speichert die
Abweichungen und den Fingerabdruck der wirksamen Werte mit (config.KONFIGURATION).

Reihenfolge: Datei < .env-Variante < Leitstand.
"""

from __future__ import annotations

import json
import threading

from . import config, db, konfiguration, regeln, weg

SCHLUESSEL = "grenzwerte"
_lock = threading.Lock()
_zuletzt: str | None = json.dumps(None)   # Stand, der gerade angewendet ist (JSON des DB-Werts)
_fehler_zuletzt: list[str] = []


def _vergleichbar(wert):
    """Listen ohne Reihenfolge vergleichen (Wochentage, Codes), Zahlen 1000 == 1000.0."""
    return sorted(wert) if isinstance(wert, list) else wert


def basis_wert(pfad: str):
    if pfad.startswith("befund_regeln."):
        code = pfad.split(".", 1)[1]
        r = config.BASIS["befund_regeln"].get(code)
        if r:
            return dict(r)
        s, e, _ = regeln.REGELN_STANDARD[code]
        return {"schwere": s, "empfehlung": e}
    return konfiguration.lesen(config.BASIS, pfad)


def bereinigen(abweichungen: dict) -> dict:
    """Nur echte Abweichungen von der Grundlage behalten, Listen sortiert."""
    out = {}
    for pfad, wert in (abweichungen or {}).items():
        if pfad.startswith("befund_regeln.") and pfad.split(".", 1)[1] not in regeln.REGELN_STANDARD:
            out[pfad] = wert  # unbekannter Code – meldet pruefen()
            continue
        try:
            basis = basis_wert(pfad)
        except (KeyError, ValueError):
            out[pfad] = wert  # unbekannter Pfad – meldet pruefen()
            continue
        if _vergleichbar(wert) != _vergleichbar(basis):
            out[pfad] = sorted(wert) if isinstance(wert, list) else wert
    return out


def pruefen(abweichungen: dict) -> tuple[dict | None, list[str]]:
    """Wirksame Werte mit diesen Abweichungen und die Fehlerliste (leer = in Ordnung)."""
    if not isinstance(abweichungen, dict):
        return None, ["abweichungen: Objekt {\"abschnitt.schluessel\": wert} erwartet"]
    try:
        werte = konfiguration.zusammenfuehren(config.BASIS, abweichungen)
    except konfiguration.KonfigurationsFehler as ex:
        return None, [str(ex)]
    except (KeyError, ValueError) as ex:
        return None, [f"Ungültiger Pfad: {ex}"]
    fehler = konfiguration.pruefen(werte)
    if fehler:
        return None, fehler
    try:
        tab = regeln.mit_abweichungen({c: (r["schwere"], r["empfehlung"]) for c, r in werte["befund_regeln"].items()})
    except ValueError as ex:
        return None, [str(ex)]
    fehler = weg.konfiguration_pruefen(tab, set(werte["wege"]["verschaerfte_warnungen"]), set(werte["wege"]["verschaerfte_hinweise"]))
    return (None, fehler) if fehler else (werte, [])


def _anwenden(werte: dict, leitstand: dict | None) -> None:
    config.anwenden(werte, leitstand)
    regeln.anwenden()


def _db_stand() -> dict | None:
    r = db.eins("SELECT wert, geaendert_am FROM app.einstellung WHERE schluessel=%s", (SCHLUESSEL,))
    if not r:
        return None
    return {**(r["wert"] or {}), "geaendert_am": r["geaendert_am"].isoformat() if r["geaendert_am"] else None}


def aktualisieren(erzwingen: bool = False) -> None:
    """Übernimmt die Abweichungen aus der Datenbank, falls sie sich geändert haben. Fehler beim Lesen: alter Stand bleibt.
    Ungültige Abweichungen (z. B. nach Änderung der Datei): Rückfall auf Datei + .env, Fehler in fehler_zuletzt()."""
    global _zuletzt, _fehler_zuletzt
    try:
        stand = _db_stand()
    except Exception as ex:  # Tabelle fehlt (alte DB) oder DB kurz weg – nicht die Anfrage scheitern lassen
        print(f"grenzwerte: Leitstand-Abweichungen nicht lesbar ({type(ex).__name__}: {ex})", flush=True)
        return
    schluessel = json.dumps(stand, sort_keys=True, default=str)
    if schluessel == _zuletzt and not erzwingen:
        return
    with _lock:
        if schluessel == _zuletzt and not erzwingen:
            return
        abw = (stand or {}).get("abweichungen") or {}
        werte, fehler = pruefen(abw)
        if fehler:
            print("grenzwerte: Leitstand-Abweichungen ungültig, es gilt die Datei:\n  " + "\n  ".join(fehler), flush=True)
            _anwenden(config.BASIS, None)
        else:
            _anwenden(werte, stand if abw else None)
        _zuletzt, _fehler_zuletzt = schluessel, fehler


def fehler_zuletzt() -> list[str]:
    return list(_fehler_zuletzt)


def speichern(abweichungen: dict, von: str | None) -> list[str]:
    """Abweichungen prüfen und speichern (ersetzt den bisherigen Stand). Rückgabe: Fehlerliste, leer = gespeichert."""
    abw = bereinigen(abweichungen)
    _, fehler = pruefen(abw)
    if fehler:
        return fehler
    if abw:
        db.ausfuehren("INSERT INTO app.einstellung (schluessel, wert) VALUES (%s, %s) ON CONFLICT (schluessel) "
                      "DO UPDATE SET wert = EXCLUDED.wert, geaendert_am = now()",
                      (SCHLUESSEL, db.json({"abweichungen": abw, "von": von, "stand_datei": config.DATEI.info["stand"]})))
    else:
        db.ausfuehren("DELETE FROM app.einstellung WHERE schluessel=%s", (SCHLUESSEL,))
    aktualisieren(erzwingen=True)
    return []


def _typname(typ) -> str:
    return {float: "zahl", int: "ganzzahl", bool: "schalter", str: "text"}.get(typ, typ if isinstance(typ, str) else "text")


def uebersicht() -> dict:
    """Alles für das Fenster im Leitstand: je Feld Datei-, Grundlage- und wirksamer Wert, Quelle und Kommentar."""
    abw = config.KONFIGURATION.get("leitstand_abweichungen") or {}
    env_pfade = {pfad: name for name, pfad in config.ENV_VARIANTEN.items() if name in config.ENV_ABWEICHUNGEN}
    felder = []
    for pfad in konfiguration.editierbare_pfade():
        abschnitt, schluessel = pfad.split(".", 1)
        felder.append({
            "pfad": pfad, "abschnitt": abschnitt, "schluessel": schluessel, "typ": _typname(konfiguration.typ_von(pfad)),
            "datei": konfiguration.lesen(config.DATEI.werte, pfad), "basis": konfiguration.lesen(config.BASIS, pfad),
            "wirksam": konfiguration.lesen(config.K, pfad),
            "quelle": "leitstand" if pfad in abw else ("env" if pfad in env_pfade else "datei"),
            "env": env_pfade.get(pfad), "beschreibung": config.DATEI.beschreibungen.get(pfad, ""),
        })
    befunde = []
    for code, (s, e, titel) in regeln.REGELN_STANDARD.items():
        pfad = f"befund_regeln.{code}"
        wirksam = regeln.REGELN[code]
        befunde.append({"code": code, "titel": titel, "kriterium": weg.KRITERIUM.get(code),
                        "standard": {"schwere": s, "empfehlung": e}, "basis": basis_wert(pfad),
                        "wirksam": {"schwere": wirksam[0], "empfehlung": wirksam[1]},
                        "quelle": "leitstand" if pfad in abw else ("datei" if code in config.BASIS["befund_regeln"] else "standard")})
    return {"stand": config.KONFIGURATION, "regelversion": config.REGELVERSION, "felder": felder, "befunde": befunde,
            "abschnitte": {a: konfiguration.ABSCHNITT_TITEL[a] for a in konfiguration.EDITIERBAR_ABSCHNITTE},
            "fehler_leitstand": fehler_zuletzt(),
            "nur_datei": ["meta", "unternehmen", "freigabe.zustaendige", "muster"]}
