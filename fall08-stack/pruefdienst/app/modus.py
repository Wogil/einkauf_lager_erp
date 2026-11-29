"""Prüfmodus: im Leitstand wählbar (app.einstellung, Schlüssel 'pruefmodus'), sonst PRUEFMODUS aus der .env.

  regeln     A1 · deterministisch – nur die Regelprüfung, kein KI-Agent
  mehrstufig B1 · hybrid         – Regelprüfung, Weiche A/B/C, Agent nur für Weg B, erneute Regelprüfung
  agent      C1 · nur KI-Agent   – der Agent prüft jede Rechnung allein
  srw        (nur über .env)     – externer SRW-Agent, gesteuert von n8n
"""

from __future__ import annotations

from . import config, db

MODI = {"regeln": "A1 · deterministisch", "mehrstufig": "B1 · hybrid", "agent": "C1 · nur KI-Agent"}


def aktuell() -> dict:
    try:
        r = db.eins("SELECT wert FROM app.einstellung WHERE schluessel='pruefmodus'")
    except Exception:
        r = None
    gewaehlt = ((r or {}).get("wert") or {}).get("modus")
    if gewaehlt in MODI:
        return {"modus": gewaehlt, "quelle": "leitstand", "text": MODI[gewaehlt]}
    m = config.PRUEFMODUS
    return {"modus": m, "quelle": "env", "text": MODI.get(m, m)}
