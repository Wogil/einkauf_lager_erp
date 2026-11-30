# BPMN Fall 08

| Datei | Inhalt |
|---|---|
| `Fall08_Rechnungspruefung.bpmn` / `.png` | **v2, mehrstufig (Stand 16.11.2026):** Regelprüfung B1 für jede Rechnung, dann Weg A/B/C; nur Weg B geht an den Agenten, danach prüft B1 erneut |
| `Fall08_Rechnungspruefung_v1.bpmn` / `.png` | **v1 (Stand vor dem 15.11.2026):** Regelvorschlag, optional SRW-Agent für jede Rechnung („Agent aktiv?“) |
| `Team2_Uebersicht_Architektur.bpmn` / `.png` | Architekturübersicht |

Öffnen und bearbeiten: https://demo.bpmn.io (Datei hineinziehen) oder Camunda Modeler.

## Was sich von v1 zu v2 geändert hat

| Thema | v1 | v2 |
|---|---|---|
| Wann prüft der Agent? | jede Rechnung, wenn der Agent aktiv ist (Gateway „Agent aktiv?“) | nur Weg B (Warnung, Kriterien B1–B6); Weg A und C ohne Agent |
| Weiche | – | Gateway „Weg bestimmen“ nach der Regelprüfung: A (nur Hinweise), B (Warnung), C (kritisch oder verschärfte Warnung, C1–C9) |
| Aufgabe des Agenten | Befunde abwägen und begründen | nur Abweichungen vom Regelvorschlag melden (Einwand mit Betrag, Ergänzung mit Wirkung) und ihn bewerten (zutreffend, zu streng, zu mild) |
| Nach dem Agenten | Vorschlag validieren | zulässige Korrekturen übernehmen, Regelprüfung B1 erneut; Weg B bleibt nur, wenn aufgelöst, sonst Weg C (C11) |
| Zeitlimit / Fehler | Rückfall auf den Regelvorschlag | Weg C (C11), nie milder als vorher |
| Daten des Agenten | lesende Werkzeuge | lesende Werkzeuge, Stand Eingangstag der Rechnung (keine späteren Rechnungen) |
| Sprachmodell | SRW | eigener Pool „Sprachmodell-API“ mit Anfrage/Antwort; jeder Aufruf im KI-Protokoll; Modell im Leitstand wählbar |
| Mail | Vorschlag mit Begründung | zusätzlich Weg, Kriterium und Unterlagen im Anhang (Rechnung, Bestellauszug, Preisvereinbarung) |
| Empfänger | Sachbearbeitung | Weg C → Kreditorenbuchhaltung (Klärung, bei Bankdaten Rückruf), Weg A/B → Freigabestufe nach Betrag |

Offen (im Diagramm vermerkt): Nach der Klärung in Weg C gibt es noch keinen automatischen zweiten Schritt zur Freigabestufe.
