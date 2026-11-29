"""Prüfmodus C1 – nur der KI-Agent: Der Agent prüft jede Rechnung allein und schlägt freigeben/klären/ablehnen vor.

Die Regelprüfung läuft nur noch für die Weiterleitung (Freigabestufe, Kontierung, Skonto – wie in allen Modi);
ihre Befunde und ihr Vorschlag gehen NICHT an den Agenten und NICHT in die Entscheidung. Der Regelvorschlag wird
nur zum späteren Vergleich in agent_einstellung festgehalten. Keine Leitplanke „nie milder als die Regeln“ –
das ist der Unterschied, den der Vergleich der Modi messen soll.
"""

from __future__ import annotations

from . import agent, config
from . import vorgang as vg

KEIN_WEG = {"weg": None, "kriterium": None}


def pruefe_rechnung(rechnung_id: str) -> dict:
    e = vg.pruefe_rechnung(rechnung_id)  # nur für Freigabestufe, Kontierung, Skonto
    regel = e["regelvorschlag"]["entscheidung"]
    try:
        a = agent.pruefe_allein(rechnung_id)
        lauf, fehler = a["lauf"], None
    except agent.AgentFehler as ex:
        a, lauf, fehler = None, ex.lauf, str(ex)
    vg.protokoll(rechnung_id, "agent_allein", "agent", {"entscheidung": a and a["entscheidung"], "fehler": fehler, "lauf": lauf})
    einstellung = {**lauf, "pruefmodus": "C1", "regelvorschlag_zum_vergleich": regel}
    if a:
        gruende = [{"code": "KI", "text": g["text"], "beleg": g["quelle"], "bezug": None, "betrag": g["betrag"], "herkunft": "ki_allein"}
                   for g in a["begruendungen"]]
        entscheidung, zusammenfassung, quelle = a["entscheidung"], a["zusammenfassung"], "agent"
    else:  # ohne Agent gibt es in C1 keinen Vorschlag – der Mensch prüft selbst
        gruende = [{"code": "AGENT_NICHT_VERFUEGBAR", "text": f"KI-Agent nicht verfügbar ({fehler}). Bitte vollständig manuell prüfen.",
                    "beleg": None, "bezug": None, "betrag": None, "herkunft": "pruefdienst"}]
        entscheidung, zusammenfassung, quelle = "klaeren", None, "regeln"
    return vg.speichere_vorschlag(
        rechnung_id, entscheidung, gruende, zusammenfassung, quelle, modus="agent", weg_info=KEIN_WEG,
        tokens_ein=lauf.get("tokens_ein"), tokens_aus=lauf.get("tokens_aus"),
        kosten_eur=agent.kosten_eur(lauf.get("tokens_ein") or 0, lauf.get("tokens_aus") or 0,
                                    config.AGENT_PREIS_EIN_EUR_MTOK, config.AGENT_PREIS_AUS_EUR_MTOK),
        agent_einstellung=einstellung)


def pruefe_vorgang(vorgang_id: str) -> list[dict]:
    out = []
    for rid in vg._rechnung_ids(vorgang_id):
        try:
            out.append({"rechnung_id": rid, **pruefe_rechnung(rid)})
        except Exception as ex:  # eine Rechnung darf den Vorgang nicht blockieren
            vg.protokoll(rid, "agent_allein_fehler", "pruefdienst", {"fehler": f"{type(ex).__name__}: {ex}"[:500]})
            vg.pruefe_rechnung(rid)
            out.append({"rechnung_id": rid, **vg.speichere_vorschlag(
                rid, "klaeren", [{"code": "AGENT_NICHT_VERFUEGBAR", "text": f"Prüfung fehlgeschlagen ({type(ex).__name__}). Bitte manuell prüfen.",
                                  "beleg": None, "bezug": None, "betrag": None, "herkunft": "pruefdienst"}],
                None, "regeln", modus="agent", weg_info=KEIN_WEG)})
    return out
