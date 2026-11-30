"""Weiche des mehrstufigen Ansatzes: aus den Befunden der Regelprüfung (B1) folgt der Weg.

Grundlage: Kriterienkatalog Fall 08 (Issue #43, Stand 13.11.2026), Abschnitte 2 bis 5.

  C  Eskalation   mind. ein Befund `kritisch` oder eine verschärfte Warnung → direkt an den Menschen, ohne Agent
  B  Prüffall     sonst mind. ein Befund `warnung` (oder ein verschärfter Hinweis) oder Bruttobetrag über
                  config.AGENT_PRUEFUNG_AB_BRUTTO (Kriterium B7) → Agent prüft vertieft
  A  Standardfall nur `info` oder gar keine Befunde → direkt an den Menschen

Nach dem Agenten prüft B1 erneut (`weg_nach_agent`). Bleibt eine Warnung oder ein kritischer Befund,
gilt Weg C mit Kriterium C11. Der Betrag allein (B7) ist danach kein offener Prüfbedarf mehr. Der Agent kann nie milder entscheiden als die Regeln.

Das Modul ist rein (keine Datenbank, kein Netzwerk), damit es ohne Stack getestet werden kann.
"""

from __future__ import annotations

from . import config, regeln

# Befundcode → Kriterium (Kriterienkatalog, Abschnitte 3 und 4)
KRITERIUM: dict[str, str] = {
    # Weg C – Ausschlusskriterien
    "LIEFERANT_UNBEKANNT": "C1", "LIEFERANT_GELOESCHT": "C1",
    "IBAN_ABWEICHUNG": "C2", "IBAN_UNGUELTIG": "C2", "IBAN_ANDERER_LIEFERANT": "C2", "BANK_BLZ_WIDERSPRUCH": "C2",
    "ABSENDER_DOMAIN_IMITAT": "C3", "ABSENDER_DOMAIN_FREMD": "C3", "REPLY_TO_ABWEICHEND": "C3",
    "BANKAENDERUNG_MAIL_VORHER": "C3",
    "ANWEISUNG_IM_BELEG": "C4",
    "FALSCHER_EMPFAENGER": "C5", "PFLICHTANGABE_FEHLT": "C5",
    "RECHNERISCH_FALSCH": "C6",
    "DUBLETTE": "C7", "KORREKTUR_ORIGINAL_BEZAHLT": "C7",
    "ZUSCHLAG_NICHT_VEREINBART": "C8",
    "BESTELLUNG_ANDERER_LIEFERANT": "C9", "PDF_XML_WIDERSPRUCH": "C9",
    # Weg B – klärbarer Prüfbedarf
    "LESBARKEIT_UNSICHER": "B1", "POSITIONEN_UNVOLLSTAENDIG": "B1",
    "BESTELLUNG_FEHLT": "B2", "BESTELLUNG_UNBEKANNT": "B2", "POSITION_OHNE_BESTELLBEZUG": "B2",
    "PREIS_ABWEICHUNG": "B3", "MENGE_UEBER_WARENEINGANG": "B3", "WARENEINGANG_FEHLT": "B3",
    "MOEGLICHE_DUBLETTE": "B4", "GUTSCHRIFT_OHNE_BEZUG": "B4",
    "LIEFERANT_NEU": "B5", "REGISTERANGABE_FEHLT": "B5", "REGISTER_ABWEICHUNG": "B5",
    "REVERSE_CHARGE_HINWEIS_FEHLT": "B6",
    # Hinweis, der nur über VERSCHAERFTE_HINWEISE zum Prüffall wird (offene Frage 5)
    "WIEDERKEHRENDE_LEISTUNG": "B2",
}

KRITERIUM_TEXT: dict[str, str] = {
    "A1": "Standardfall: nur Hinweise, keine Beanstandung",
    "B1": "Beleg unsicher gelesen",
    "B2": "Bestellbezug unklar",
    "B3": "Preis- oder Mengenabweichung",
    "B4": "Mögliche Dublette oder Gutschrift ohne Bezug",
    "B5": "Neuer Lieferant oder Registerangabe unklar",
    "B6": "Steuerlicher Sonderfall",
    "B7": "Bruttobetrag über der Grenze für die Agentenprüfung",
    "C1": "Lieferant unbekannt oder im Register gelöscht",
    "C2": "Bankverbindung weicht ab, ist ungültig oder gehört zu einem anderen Lieferanten",
    "C3": "Absender verdächtig oder vorherige Bankänderungs-Mail",
    "C4": "Anweisung im Beleg",
    "C5": "Falscher Empfänger oder Pflichtangabe fehlt",
    "C6": "Rechnerisch falsch",
    "C7": "Dublette oder bereits bezahltes Original",
    "C8": "Nicht vereinbarter Zuschlag",
    "C9": "Widerspruch in den Grunddaten (Bestellung/PDF–XML)",
    "C11": "Agent konnte den Prüfbedarf nicht auflösen",
}

WEG_TEXT = {"A": "Standardfall", "B": "Prüffall", "C": "Eskalation"}


def konfiguration_pruefen(regel_tabelle: dict | None = None, warnungen: set | None = None,
                          hinweise: set | None = None) -> list[str]:
    """Passt die Konfiguration zur Weiche? Jeder beanstandende Code (auch nach [befund_regeln]) braucht ein
    Kriterium, verschärfte Codes müssen existieren und die passende Schwere haben. Ohne Argumente: aktueller Stand."""
    tab = regeln.REGELN if regel_tabelle is None else regel_tabelle
    fehler = [f"{c}: Schwere „{s}“ (Konfiguration [befund_regeln]), aber kein Kriterium in weg.KRITERIUM"
              for c, (s, _, _) in tab.items() if s != "info" and c not in KRITERIUM]
    for liste, name, schwere in ((config.VERSCHAERFTE_WARNUNGEN if warnungen is None else warnungen, "verschaerfte_warnungen", "warnung"),
                                 (config.VERSCHAERFTE_HINWEISE if hinweise is None else hinweise, "verschaerfte_hinweise", "info")):
        for c in sorted(liste):
            if c not in tab:
                fehler.append(f"[wege] {name}: unbekannter Befundcode {c}")
            elif tab[c][0] != schwere:
                fehler.append(f"[wege] {name}: {c} hat Schwere „{tab[c][0]}“, erwartet „{schwere}“")
            elif c not in KRITERIUM:
                fehler.append(f"[wege] {name}: {c} hat kein Kriterium in weg.KRITERIUM")
    return fehler


_fehler = konfiguration_pruefen()
if _fehler:
    raise ValueError("Konfiguration passt nicht zur Weiche A/B/C:\n  " + "\n  ".join(_fehler))


def _nr(kriterium: str) -> tuple[str, int]:
    return kriterium[0], int(kriterium[1:])


def _erstes(kriterien: list[str]) -> str | None:
    return min(kriterien, key=_nr) if kriterien else None


def ist_eskalation(befund: dict) -> bool:
    return befund["schwere"] == "kritisch" or befund["code"] in config.VERSCHAERFTE_WARNUNGEN


def ist_pruefbedarf(befund: dict) -> bool:
    return befund["schwere"] == "warnung" or befund["code"] in config.VERSCHAERFTE_HINWEISE


def ueber_agentengrenze(brutto: float | None) -> bool:
    """Kriterium B7: Bruttobetrag über config.AGENT_PRUEFUNG_AB_BRUTTO (leer = aus). Genau auf der Grenze: nein."""
    grenze = config.AGENT_PRUEFUNG_AB_BRUTTO
    return grenze is not None and brutto is not None and float(brutto) > grenze


def weg_bestimmen(befunde: list[dict], brutto: float | None = None) -> dict:
    """Weg A/B/C und das ausschlaggebende Kriterium aus den Befunden der Regelprüfung und dem Bruttobetrag.

    Rückgabe: {"weg": "A"|"B"|"C", "kriterium": "C2", "kriterien": ["C2", "C3"], "codes": [...]}
      kriterium = niedrigste Nummer unter den auslösenden Kriterien (C1 vor C2 …),
      codes     = die Befundcodes, die den Weg auslösen (bei A und bei B7 allein: die Hinweise).
    Ein kritischer Code ohne Zuordnung landet sicherheitshalber in Weg C mit Kriterium „C?“.
    `brutto` nur für B7. Weg C geht immer vor, auch über der Grenze (Katalog: Weg C ohne Agent).
    Ohne `brutto` (z. B. erneute Prüfung nach dem Agenten) zählen nur die Befunde.
    """
    def codes_von(pred) -> list[str]:
        return list(dict.fromkeys(b["code"] for b in befunde if pred(b)))

    c = codes_von(ist_eskalation)
    if c:
        kriterien = sorted({KRITERIUM.get(k, "C?") for k in c} - {"C?"}, key=_nr)
        return {"weg": "C", "kriterium": _erstes(kriterien) or "C?", "kriterien": kriterien or ["C?"], "codes": c}
    b = codes_von(ist_pruefbedarf)
    b7 = ueber_agentengrenze(brutto)
    if b or b7:
        kriterien = sorted({KRITERIUM.get(k, "B?") for k in b} - {"B?"}, key=_nr) if b else []
        if b and not kriterien:
            kriterien = ["B?"]
        if b7:
            kriterien.append("B7")
        return {"weg": "B", "kriterium": _erstes([k for k in kriterien if k != "B?"]) or "B?", "kriterien": kriterien,
                "codes": b or codes_von(lambda x: True)}
    return {"weg": "A", "kriterium": "A1", "kriterien": ["A1"], "codes": codes_von(lambda x: True)}


def weg_nach_agent(weg_vorher: dict, befunde_nachher: list[dict], agent_ergebnis: str | None) -> dict:
    """Nach dem Agenten: B1 hat die Rechnung erneut geprüft (`befunde_nachher`).

    aufgelöst      nur wenn keine `warnung`/`kritisch` (inkl. verschärfter Codes) mehr übrig ist
                   UND der Agent selbst „aufgeloest“ meldet → Weg B
    nicht aufgelöst sonst → Weg C, Kriterium C11 (auch bei Agent-Fehler: agent_ergebnis=None)
    """
    nachher = weg_bestimmen(befunde_nachher)  # ohne Betrag: B7 ist mit der Prüfung durch den Agenten erledigt
    offen = nachher["weg"] != "A"
    if not offen and agent_ergebnis == "aufgeloest":
        return {"weg": "B", "kriterium": weg_vorher["kriterium"], "kriterien": weg_vorher["kriterien"],
                "codes": weg_vorher["codes"], "agent_ergebnis": "aufgeloest", "weg_vorher": weg_vorher}
    return {"weg": "C", "kriterium": "C11", "kriterien": ["C11"] + [k for k in nachher["kriterien"] if k != "A1"],
            "codes": nachher["codes"] if offen else weg_vorher["codes"],
            "agent_ergebnis": "nicht_aufgeloest", "weg_vorher": weg_vorher}


def strengste(*entscheidungen: str) -> str:
    """Die strengste Empfehlung (freigeben < klaeren < ablehnen)."""
    return max(entscheidungen, key=lambda e: regeln.STUFE[e])


def nie_milder(entscheidung: str, regel: str) -> str:
    """W7 (Katalog Abschnitt 4): Vorschlag eines Agenten nie milder als der Regelvorschlag."""
    return strengste(entscheidung, regel)


def entscheidung_nach_agent(regel_vorher: str, regel_nachher: str, ergebnis: dict) -> str:
    """Vorschlag nach dem Agenten – nie milder als die Regeln.

    aufgelöst: Ergebnis der erneuten Regelprüfung („freigeben nach Prüfung“).
    nicht aufgelöst: strengste Empfehlung aus erster und erneuter Prüfung, mindestens „klären“.
    """
    if ergebnis["agent_ergebnis"] == "aufgeloest":
        return regel_nachher
    return strengste(regel_vorher, regel_nachher, "klaeren")
