"""Unternehmensspezifische Konfiguration (Grenzwerte, Zuständige, Muster) aus einer TOML-Datei.

Die Werte stehen nur in der Datei (konfiguration/<mandant>.toml), hier steht nur, welche Schlüssel es gibt und welchen
Typ sie haben. Fehlende, unbekannte oder falsch typisierte Schlüssel sind ein Startfehler, damit ein Tippfehler nicht
still einen Standardwert ergibt. Rein (keine Datenbank, kein Netzwerk), damit es ohne Stack getestet werden kann.

    laden(pfad) -> Konfiguration(werte, info)
      werte  verschachteltes dict wie in der Datei
      info   {"mandant", "stand", "datei", "fingerabdruck"}  – wird mit jeder Prüfung gespeichert
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

# Standard: <Stack>/konfiguration/vosskamp.toml – lokal (…/fall08-stack/pruefdienst/app → …/fall08-stack)
# und im Container (/srv/app → /, Datei per Volume unter /konfiguration) derselbe relative Weg.
STANDARD_DATEI = Path(__file__).resolve().parents[2] / "konfiguration" / "vosskamp.toml"

WOCHENTAGE = ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag")
SCHWEREN = ("info", "warnung", "kritisch")
EMPFEHLUNGEN = ("freigeben", "klaeren", "ablehnen")

# Typen: float (auch ganze Zahl erlaubt), int, str, bool, "liste_str", "anteil" (0..1), "regex",
# "betrag_oder_aus" (Zahl oder false), "wochentage", "personal_nr", "zuordnung" (str → personal_nr), "zeitraeume"
SCHEMA: dict[str, dict[str, object]] = {
    "meta": {"mandant": str, "stand": str},
    "unternehmen": {"eigene_firma": str, "eigene_domain": str, "falsche_empfaenger": "liste_str"},
    "freigabe": {
        "grenze_sachbearbeitung": float, "grenze_abteilungsleitung": float,
        "frist_freigabe_arbeitstage": int, "frist_geschaeftsfuehrung_werktage": int,
        "sammelfreigabe_bis_brutto": float, "zahlungslauf_wochentage": "wochentage",
        "freigabe_vorlauf_tage": int, "skonto_knapp_tage": int,
        "zustaendige": {"sachbearbeitung": "personal_nr", "abteilungsleitung_ersatz": "personal_nr",
                        "abteilungsleitung": "zuordnung", "geschaeftsfuehrung": "zeitraeume"},
    },
    "wege": {"agent_pruefung_ab_brutto": "betrag_oder_aus", "verschaerfte_warnungen": "liste_str",
             "verschaerfte_hinweise": "liste_str", "srw_nie_milder_als_regeln": bool},
    "pruefung": {
        "preis_toleranz_rechnung": float, "rechen_toleranz_position": float, "rechen_toleranz_summe": float,
        "rechen_toleranz_pdf_xml": float, "anlagegut_grenze_netto": float, "frist_bankaenderung_mail_tage": int,
        "dublette_gleicher_betrag_tage": int, "dublette_wiederkehrend_ab_anzahl": int,
        "wiederkehrend_ab_anzahl": int, "wiederkehrend_zahlungsbedingungen": "liste_str",
    },
    "aehnlichkeit": {"name_lieferant": "anteil", "name_register": "anteil", "register_nach_firma": "anteil",
                     "name_historie": "anteil", "artikel_bezeichnung": "anteil",
                     "domain_imitat_max_abstand": int, "domain_imitat_min_laenge": int},
    "muster": {"zuschlag_woerter": "regex", "anweisung_muster": "regex"},
    "dokument": {"ocr_dpi": int, "seitenbild_dpi": int},
    "befund_regeln": "befund_regeln",  # Tabelle Code → {schwere, empfehlung}; Codes prüft regeln.py
}


class KonfigurationsFehler(ValueError):
    pass


@dataclass(frozen=True)
class Konfiguration:
    werte: dict
    info: dict
    beschreibungen: dict


def _ist_zahl(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _personal_nr(v) -> bool:
    return isinstance(v, str) and re.fullmatch(r"\d{5}", v) is not None


def _datum_oder_leer(v) -> bool:
    if v == "":
        return True
    try:
        date.fromisoformat(v)
        return True
    except (TypeError, ValueError):
        return False


def _pruefe_wert(pfad: str, typ, v) -> list[str]:
    def f(text: str) -> list[str]:
        return [f"{pfad}: {text} (gefunden: {v!r})"]

    if typ is str:
        return [] if isinstance(v, str) and v.strip() else f("Text erwartet")
    if typ is bool:
        return [] if isinstance(v, bool) else f("true oder false erwartet")
    if typ is int:
        return [] if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else f("ganze Zahl ≥ 0 erwartet")
    if typ is float:
        return [] if _ist_zahl(v) and v >= 0 else f("Zahl ≥ 0 erwartet")
    if typ == "anteil":
        return [] if _ist_zahl(v) and 0 <= v <= 1 else f("Zahl zwischen 0 und 1 erwartet")
    if typ == "betrag_oder_aus":
        return [] if v is False or (_ist_zahl(v) and v >= 0) else f("Betrag ≥ 0 oder false (aus) erwartet")
    if typ == "liste_str":
        return [] if isinstance(v, list) and all(isinstance(x, str) and x for x in v) else f("Liste von Texten erwartet")
    if typ == "wochentage":
        ok = isinstance(v, list) and v and all(x in WOCHENTAGE for x in v)
        return [] if ok else f(f"nicht leere Liste aus {', '.join(WOCHENTAGE)} erwartet")
    if typ == "regex":
        if not isinstance(v, str) or not v:
            return f("regulärer Ausdruck erwartet")
        try:
            re.compile(v)
        except re.error as ex:
            return f(f"ungültiger regulärer Ausdruck: {ex}")
        return []
    if typ == "personal_nr":
        return [] if _personal_nr(v) else f("Personalnummer (5 Ziffern, als Text) erwartet")
    if typ == "zuordnung":
        ok = isinstance(v, dict) and v and all(isinstance(k, str) and _personal_nr(x) for k, x in v.items())
        return [] if ok else f("Tabelle Abteilung = \"Personalnummer\" erwartet")
    if typ == "zeitraeume":
        if not isinstance(v, list) or not v:
            return f("nicht leere Liste von {personal_nr, von, bis} erwartet")
        fehler = []
        for i, z in enumerate(v):
            if not (isinstance(z, dict) and set(z) == {"personal_nr", "von", "bis"} and _personal_nr(z["personal_nr"])
                    and _datum_oder_leer(z["von"]) and _datum_oder_leer(z["bis"])):
                fehler += [f"{pfad}[{i}]: {{personal_nr = \"10003\", von = \"JJJJ-MM-TT\" oder \"\", bis = …}} erwartet (gefunden: {z!r})"]
        return fehler
    if typ == "befund_regeln":
        if not isinstance(v, dict):
            return f("Tabelle erwartet")
        fehler = []
        for code, r in v.items():
            if not (isinstance(r, dict) and set(r) == {"schwere", "empfehlung"}
                    and r["schwere"] in SCHWEREN and r["empfehlung"] in EMPFEHLUNGEN):
                fehler.append(f"{pfad}.{code}: {{schwere = {'|'.join(SCHWEREN)}, empfehlung = {'|'.join(EMPFEHLUNGEN)}}} erwartet (gefunden: {r!r})")
        return fehler
    raise AssertionError(f"unbekannter Schema-Typ {typ!r}")


def pruefen(werte: dict, schema: dict = SCHEMA, pfad: str = "") -> list[str]:
    """Alle Abweichungen vom Schema (fehlend, unbekannt, falscher Typ) als lesbare Liste."""
    fehler = []
    for k in werte:
        if k not in schema:
            fehler.append(f"{pfad}{k}: unbekannter Schlüssel")
    for k, typ in schema.items():
        p = f"{pfad}{k}"
        if k not in werte:
            fehler.append(f"{p}: fehlt")
        elif isinstance(typ, dict):
            fehler += pruefen(werte[k], typ, p + ".") if isinstance(werte[k], dict) else [f"{p}: Abschnitt [{p}] erwartet"]
        else:
            fehler += _pruefe_wert(p, typ, werte[k])
    return fehler


def laden(pfad: Path | str = STANDARD_DATEI) -> Konfiguration:
    pfad = Path(pfad)
    try:
        roh = pfad.read_bytes()
    except OSError as ex:
        raise KonfigurationsFehler(f"Konfigurationsdatei {pfad} nicht lesbar: {ex}") from ex
    try:
        werte = tomllib.loads(roh.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as ex:
        raise KonfigurationsFehler(f"Konfigurationsdatei {pfad}: {ex}") from ex
    fehler = pruefen(werte)
    if fehler:
        raise KonfigurationsFehler(f"Konfigurationsdatei {pfad}:\n  " + "\n  ".join(fehler))
    info = {"mandant": werte["meta"]["mandant"], "stand": werte["meta"]["stand"], "datei": pfad.name,
            "fingerabdruck": hashlib.sha256(roh).hexdigest()[:12]}
    return Konfiguration(werte, info, beschreibungen(roh.decode("utf-8")))


# --------------------------------------------------------------------------- Änderungen zur Laufzeit (Leitstand)
# Der Leitstand speichert nur Abweichungen von der Datei, flach als {"abschnitt.schluessel": wert} bzw.
# {"befund_regeln.CODE": {"schwere", "empfehlung"}}. Unternehmensangaben, Zuständige und Muster bleiben in der Datei.
EDITIERBAR_ABSCHNITTE = ("freigabe", "wege", "pruefung", "aehnlichkeit", "dokument")
ABSCHNITT_TITEL = {"freigabe": "Freigabe und Fristen", "wege": "Wege A/B/C", "pruefung": "Prüfschwellen",
                   "aehnlichkeit": "Ähnlichkeit", "dokument": "Dokumente"}
NICHT_EDITIERBAR = {"freigabe.zustaendige"}


def editierbare_pfade(schema: dict = SCHEMA) -> list[str]:
    return [f"{a}.{k}" for a in EDITIERBAR_ABSCHNITTE for k in schema[a]
            if f"{a}.{k}" not in NICHT_EDITIERBAR and not isinstance(schema[a][k], dict)]


def typ_von(pfad: str):
    if pfad.startswith("befund_regeln."):
        return "befund_regel"
    a, k = pfad.split(".", 1)
    return SCHEMA[a][k]


def lesen(werte: dict, pfad: str):
    a, k = pfad.split(".", 1)
    return werte[a].get(k)


def zusammenfuehren(werte: dict, abweichungen: dict) -> dict:
    """Kopie von `werte` mit den Abweichungen. Wirft KonfigurationsFehler bei nicht änderbaren Pfaden."""
    erlaubt = set(editierbare_pfade())
    neu = copy.deepcopy(werte)
    falsch = [p for p in abweichungen if p not in erlaubt and not p.startswith("befund_regeln.")]
    if falsch:
        raise KonfigurationsFehler("Im Leitstand nicht änderbar: " + ", ".join(sorted(falsch)))
    for pfad, wert in abweichungen.items():
        a, k = pfad.split(".", 1)
        neu[a][k] = copy.deepcopy(wert)
    return neu


def beschreibungen(text: str) -> dict[str, str]:
    """Kommentare direkt über einem Schlüssel in der TOML-Datei → {"abschnitt.schluessel": "Kommentar"}.
    So steht die Fundstelle (G1, Freigaberichtlinie …) nur an einer Stelle, in der Datei."""
    out, abschnitt, kommentar = {}, "", []
    for zeile in text.splitlines():
        z = zeile.strip()
        if z.startswith("#"):
            kommentar.append(z.lstrip("#").strip())
        elif m := re.match(r"^\[([\w.]+)\]$", z):
            abschnitt, kommentar = m.group(1), []
        elif m := re.match(r"^(\w+)\s*=", z):
            if abschnitt and kommentar:
                out[f"{abschnitt}.{m.group(1)}"] = " ".join(kommentar)
            kommentar = []
        else:
            kommentar = []
    return out


def fingerabdruck(daten) -> str:
    return hashlib.sha256(json.dumps(daten, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]


def wochentag_nummern(namen: list[str]) -> tuple[int, ...]:
    """["dienstag", "freitag"] → (1, 4)  (0 = Montag wie date.weekday())"""
    return tuple(sorted({WOCHENTAGE.index(n) for n in namen}))
