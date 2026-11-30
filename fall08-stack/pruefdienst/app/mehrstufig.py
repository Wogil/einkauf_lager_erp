"""Mehrstufiger Ansatz (PRUEFMODUS=mehrstufig): B1 → Weiche → nur Weg B an den Agenten → erneute B1-Prüfung → Vorschlag.

Die Weiche liegt komplett im Prüfdienst (ein Endpoint), n8n ruft nur POST /api/vorgang/{id}/mehrstufig auf.
Nichts wird gebucht, bezahlt oder an Lieferanten geschickt – es entsteht nur ein Vorschlag für den Menschen.
"""

from __future__ import annotations

from . import agent, config, weg
from . import vorgang as vg


def _regel_begruendungen(regelvorschlag: dict) -> list[dict]:
    return [{**b, "herkunft": "regeln"} for b in regelvorschlag["begruendungen"]]


def _brutto(rechnung_id: str) -> float | None:
    r, _ = vg.lade_rechnung(rechnung_id)
    return (r.get("extrakt") or {}).get("brutto")


def pruefe_rechnung(rechnung_id: str) -> dict:
    e = vg.pruefe_rechnung(rechnung_id)
    rv = e["regelvorschlag"]
    w = weg.weg_bestimmen(e["befunde"], _brutto(rechnung_id))
    vg.protokoll(rechnung_id, "weg", "pruefdienst", w)

    if w["weg"] != "B":  # A Standardfall / C Eskalation: direkt an den Menschen, ohne Agent
        return vg.speichere_vorschlag(rechnung_id, rv["entscheidung"], _regel_begruendungen(rv), None, "regeln",
                                      modus="mehrstufig", weg_info=w)

    # ---------------------------------------------------------------- Weg B: Agent prüft vertieft
    try:
        a = agent.pruefe_vertieft(rechnung_id, e["befunde"], nur_betrag=w["kriterien"] == ["B7"])
        lauf, fehler = a["lauf"], None
    except agent.AgentFehler as ex:
        a, lauf, fehler = None, ex.lauf, str(ex)
    vg.protokoll(rechnung_id, "agent", "agent", {"ergebnis": a and a["ergebnis"], "fehler": fehler,
                                                 "abweichungen": a and a["abweichungen"], "vorschlag_bewertung": a and a["vorschlag_bewertung"],
                                                 "korrekturen": a and a["korrekturen"], "angepasst": a and a["angepasst"],
                                                 "korrekturen_verworfen": a and a["korrekturen_verworfen"], "lauf": lauf})

    # B1 prüft erneut (mit den zulässigen Korrekturen des Agenten). Bei Agent-Fehler bleibt es beim ersten Ergebnis.
    e2 = vg.pruefe_rechnung(rechnung_id, a["korrekturen"] or None, akteur="agent") if a else e
    w2 = weg.weg_nach_agent(w, e2["befunde"], a["ergebnis"] if a else None)
    entscheidung = weg.entscheidung_nach_agent(rv["entscheidung"], e2["regelvorschlag"]["entscheidung"], w2)

    begruendungen = [b for b in _regel_begruendungen(e2["regelvorschlag"]) if not (a and b.get("code") == "OK")]
    if a:  # nur Abweichungen von der Regelprüfung (Einwände, Ergänzungen) und die Bewertung des Regelvorschlags
        begruendungen += [{**x, "herkunft": "agent", "beleg": None, "bezug": x["code"]} for x in a["abweichungen"]]
        bew = a["vorschlag_bewertung"]
        begruendungen.append({"herkunft": "agent", "art": "bewertung", "urteil": bew["urteil"],
                              "text": bew["text"] or "Vorschlag der Regelprüfung zutreffend."})
    else:
        begruendungen.append({"code": "AGENT_NICHT_VERFUEGBAR", "herkunft": "pruefdienst", "beleg": None, "bezug": None, "betrag": None,
                              "text": f"Vertiefte Prüfung durch den Agenten nicht möglich ({fehler}). Vorschlag aus der Regelprüfung."})
    einstellung = {**lauf, "ausloeser": {"weg": w["weg"], "kriterium": w["kriterium"], "kriterien": w["kriterien"], "codes": w["codes"]},
                   "agent_meldet": a and a["ergebnis"], "korrekturen_verworfen": a and a["korrekturen_verworfen"],
                   "angepasst": a and a["angepasst"]}
    return vg.speichere_vorschlag(
        rechnung_id, entscheidung, begruendungen, a["zusammenfassung"] if a else None, "agent" if a else "regeln",
        modus="mehrstufig", weg_info=w2, agent_ergebnis=w2["agent_ergebnis"],
        tokens_ein=lauf.get("tokens_ein"), tokens_aus=lauf.get("tokens_aus"),
        kosten_eur=agent.kosten_eur(lauf.get("tokens_ein") or 0, lauf.get("tokens_aus") or 0,
                                    config.AGENT_PREIS_EIN_EUR_MTOK, config.AGENT_PREIS_AUS_EUR_MTOK),
        agent_einstellung=einstellung)


def pruefe_vorgang(vorgang_id: str) -> list[dict]:
    out = []
    for rid in vg._rechnung_ids(vorgang_id):
        try:
            out.append({"rechnung_id": rid, **pruefe_rechnung(rid)})
        except Exception as ex:  # eine Rechnung darf den Vorgang nicht blockieren: Rückfall auf die reine Regelprüfung
            vg.protokoll(rid, "mehrstufig_fehler", "pruefdienst", {"fehler": f"{type(ex).__name__}: {ex}"[:500]})
            e = vg.pruefe_rechnung(rid)
            rv = e["regelvorschlag"]
            w = weg.weg_bestimmen(e["befunde"], _brutto(rid))
            entscheidung, agent_ergebnis = rv["entscheidung"], None
            if w["weg"] == "B":  # Agent-Weg gescheitert → Eskalation, nie milder als „klären“
                w = {**w, "weg": "C", "kriterium": "C11", "kriterien": ["C11"] + w["kriterien"]}
                entscheidung, agent_ergebnis = weg.strengste(rv["entscheidung"], "klaeren"), "nicht_aufgeloest"
            out.append({"rechnung_id": rid, **vg.speichere_vorschlag(rid, entscheidung, _regel_begruendungen(rv), None, "regeln",
                                                                     modus="mehrstufig", weg_info=w, agent_ergebnis=agent_ergebnis)})
    return out
