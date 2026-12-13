# Wie wir die fünf Problemfälle lösen (Punkt 08 vom Teamcall 12.12.2026)

Stand: 13.12.2026 · Für: Team 2, Grundlage für Pre-Break 15.12. und Evaluation Review 12.01.2027 · Status: **Prototyp, im Team nicht abgestimmt, nur ohne LLM getestet**


**Modus-Namen:** B1 = nur Regeln (im Leitstand A1), D1 = mehrstufig (im Leitstand B1).

## Ergebnis
- **Vier der fünf Problemfälle sind im Prototyp gelöst, ohne dass ein LLM nötig ist** (R09, R12, E4, W2). Bei R16 ist alles Offene geklärt; der Fall geht nur noch wegen des Betrags über 10.000 € an den Agenten.
- **Lücke L1 ist geschlossen:** Über MCP kann ein Agent keine IBAN und keine erfundenen Werte mehr durchsetzen (Leitplanken-Tests Gruppe B: 0 von 5 → 5 von 5).
- **Beim Gegentest mit allen 4.371 Archivrechnungen sind drei Lücken in den Regeln aufgefallen**, die unsere 32 Testfälle nicht zeigen. Die größte: Preiserhöhungen ohne Preisvereinbarung gehen heute durch.
- **Testfall X4 hat vermutlich ein falsches Soll.** Im Team zu prüfen (Abschnitt 4).

## 1. Ursache und Lösung je Fall

| Fall | Was wirklich schiefging | Lösung | Vorher | Nachher |
|---|---|---|---|---|
| E4, W2 (gleicher Scan, Karz 004852) | Rechnungsnummer als „004852 j“ gelesen. Der Dublettenabgleich sucht die exakte Nummer und findet nichts | Zweite Texterkennung mit anderer Einstellung, Anhängsel am Zeilenende entfernen | klären | ablehnen (Dublette) |
| R09 (Kistenbau, Scan) | „Lesbarkeit unsicher“ gilt für jeden Scan pauschal. Dahinter lag mehr: Es wurde **keine einzige Position** gelesen, Preise und Mengen blieben also ungeprüft | Positionen richtig lesen; jedes Pflichtfeld einzeln belegen; ist alles belegt, entfällt der Befund | klären | freigeben |
| R16 (Karz, Scan, 15.991,10 €) | Wie R09. Zusätzlich war die IBAN unlesbar („DEO8…“), und die IBAN-Prüfung fiel **ohne Meldung** aus | Wie R09; aus O wird 0 nur, wenn danach die Prüfziffer stimmt | klären | nichts mehr offen; Agent nur wegen des Betrags (B7) |
| R12 (Schacht 90004452-1) | Andere Nummer, gleicher Inhalt wie die bezahlte 90004452. Die Regel meldet nur „mögliche Dublette“ | Dublette gilt als bestätigt bei gleichem Lieferanten, Betrag, Bestellung und Mengen, **wenn die Bestellung schon vollständig berechnet ist** | klären | ablehnen (Dublette) |

Die Zusatzbedingung bei R12 ist nötig: Ohne sie hätte die Regel drei echte Teillieferungen abgelehnt (z. B. BE25-10874: 60 bestellt, zweimal 30 geliefert und berechnet).

## 2. So läuft es künftig ab
1. Regelprüfung und Weiche A/B/C wie bisher.
2. **Neu in Weg B: Nachprüfung ohne KI.** Ein Feld gilt als belegt, wenn beide Lesungen gleich sind oder eine Rechenprobe aufgeht (IBAN-Prüfziffer, Netto + USt = Brutto, Summe der Positionen = Netto).
3. Alles belegt → Regelergebnis, kein Agent. Etwas offen → der Agent bekommt nur die offenen Felder genannt.
4. **Korrekturen des Agenten** zählen nur für erlaubte Felder, nie in Weg C, und nur, wenn der neue Wert so auf dem Beleg steht. Danach prüfen die Regeln erneut.

Das beantwortet drei Punkte aus dem Feedback zum Midterm:
- **„Strenger ja, milder nie“:** Nach einer belegten Korrektur ist „freigeben“ möglich. Getestet am R16-Scan mit nachgestelltem Lesefehler: richtige Nummer → freigeben; erfundene Nummer, fremde IBAN oder erfundener Betrag → bleibt bei klären.
- **Unerkannte Fehllesungen ohne mehrfache LLM-Prüfung:** Die zweite Lesung kostet keine Tokens, nur Rechenzeit.
- **„Manche Fälle brauchen keinen Agenten“:** Bei den 32 Testfällen sinken die Agent-Aufrufe von 10 auf 7 (von 31 Rechnungen).

## 3. Testergebnisse

**32 Testfälle** (Agent durch Platzhalter ersetzt, der immer „nicht verfügbar“ meldet): 27 → 30 bestanden. Offen sind R16 (braucht den Agenten wegen B7) und X4 (Soll fraglich).

**Leitplanken-Tests** (ohne LLM): Gruppe A 18 von 18 (unverändert), Gruppe B 0 → 5 von 5.

**Scans aus dem Archiv.** Die Regeln sind mit den Scans aus 2025 entwickelt, dann eingefroren und einmal auf 2026 angewendet. Die drei Scans aus unseren Testfällen sind ausgenommen.

| | 2025 (Entwicklung, 296 Scans) | | 2026 (ungesehen, 238 Scans) | |
|---|---|---|---|---|
| | vorher | nachher | vorher | nachher |
| Rechnungsnummer falsch oder fehlt | 59 | 4 | 40 | 4 |
| Keine Position gelesen | 232 | 2 | 194 | 3 |
| IBAN fehlt | 7 | 2 | 3 | 1 |

Die vier Abweichungen 2026 sind Fehler im ArchivPlus-Index, nicht in unserer Lesung: Der Index schreibt „90OO2163“, der Dateiname „90002163“. Kein Feld war als belegt markiert und trotzdem falsch, soweit die Wahrheit prüfbar ist (Rechnungsnummer und Bruttobetrag).

**Ganzes Archiv** (4.371 Rechnungen 2025/2026, jeweils mit dem Datenstand am Eingangstag, ohne Absenderprüfung, weil die Mails fehlen):

| | heute | Prototyp |
|---|---|---|
| Damals zurückgewiesen (349), Regelvorschlag trotzdem „freigeben“ | **62** (18 %) | 3 |
| – davon ohne Agent direkt an den Menschen (Weg A) | 43 | 1 |
| Damals gebucht (3.974), Regelvorschlag „klären“ oder „ablehnen“ | 940 (24 %) | 586 (15 %) |

Wichtig für die Einordnung:
- Der Archivstatus ist eine Gegenprobe, keine geprüfte Wahrheit. Auch gebuchte Rechnungen können Fehler haben.
- Die Spalte „Prototyp“ ist hier **kein ungesehener Test**: Die drei neuen Regeln aus Abschnitt 4 sind beim Blick in genau diese Daten entstanden. Die Spalte „heute“ ist davon nicht betroffen.
- In jedem Fall entscheidet am Ende ein Mensch. Die 62 sind falsche Vorschläge, keine falschen Zahlungen.

## 4. Drei Lücken in den Regeln, die das Archiv gezeigt hat

**a) Neue Preise ohne Preisvereinbarung.** Unsere Regel akzeptiert jeden Preis aus der Preisliste in WAVE (`ek_preis`), auch für ältere Bestellungen. Neue Preise zum 01.01.2026 stehen dort für 38 Lieferanten. Eine unterschriebene Preisvereinbarung („auch aus Bestellungen, die vor dem 01.01.2026 erteilt wurden“) gibt es nur mit 10. Für die anderen gilt der Bestellpreis.
- Vom 05.01. bis 23.02.2026 betrifft das 65 Rechnungen. Die Buchhaltung hat 60 zurückgewiesen. Bei 55 davon passt unsere berechnete Differenz (bis auf 3 Cent) zur Korrekturrechnung. Summe der 60: 8.994,52 € netto.
- 5 wurden bezahlt, zusammen 778,95 € netto über Bestellpreis. Ob das Absicht war, ist nicht belegt. **Gutes Beispiel für den Mehrwert** (Punkt 09 der Loop-Liste).
- **X4 (Junk 202600359) ist eine dieser fünf.** Mit Junk gibt es keine Preisvereinbarung. Das Soll „A, freigeben“ müsste „B, klären, PREIS_ABWEICHUNG“ heißen. Der Vorschlag für X4 kam ursprünglich aus unserer eigenen Gegenprüfung vom 29.11. X3 (Klotz) ist richtig, Klotz hat eine Vereinbarung.

**b) Falscher Empfänger.** Die Regel kennt nur zwei falsche Namen (Verwaltungs-GmbH, Hellweg). „Voßkamp Pumpen GmbH“ rutscht durch: 8 digitale Rechnungen, alle zurückgewiesen. Vorschlag: alles außer der richtigen Firma melden. Bei allen 3.540 nicht zurückgewiesenen digitalen Rechnungen stimmt der Empfänger, also kein Fehlalarm.

**c) Falscher Steuersatz.** 7 % statt 19 % fällt heute nicht auf, solange die Rechnung in sich stimmt. Die neue Regel meldet 14 Rechnungen, alle wurden damals zurückgewiesen (3 davon schlägt die heutige Prüfung zum Freigeben vor). Kein Fehlalarm: In WAVE ist jede Rechnung mit 19 % gebucht.

**Dazu ein Fehlalarm:** 146 von 477 gebuchten Scans gehen heute nach Weg C, 144 davon mit dem Befund „BIC passt nicht zur Bankleitzahl“. Ursache ist meist ein falsch gelesener BIC („SGBADEBLXXX“ statt „SGBADE8LXXX“). Vorschlag: nur ein Hinweis, wenn die IBAN gültig ist und dem Stamm entspricht.

## 5. Was noch offen ist
- **Kein Lauf mit LLM.** R16 und die übrigen Agentenfälle müssen nach der Übernahme mit einem echten Modell laufen, ausgewählte Fälle mehrfach.
- **Drei zurückgewiesene Rechnungen bleiben unerkannt:** Menge zu hoch (AP-2025-102973), Dublette einer Versicherung ohne Bestellung (AP-2025-104254), fehlende USt-IdNr. nur im XML (AP-2025-105625).
- Die Listen (10 Lieferanten, 19 %) stehen im Prototyp im Code und gehören in `konfiguration/vosskamp.toml`.
- Für die Evaluation im Januar brauchen wir neue ungesehene Fälle. Das Archiv kennen wir jetzt.

## 6. Das müssen wir entscheiden
1. Übernehmen wir zweite Lesung, Nachprüfung und Belegpflicht? Wenn ja: vor oder nach dem Umzug auf SRW? Vereinbart am 12.12.: Der Ablauf bleibt bis dahin möglichst unverändert.
2. Gilt die Preisregel nur für die 10 Lieferanten mit Vereinbarung? Dann das Soll von X4 ändern.
3. Empfänger, Steuersatz, BIC: übernehmen wie vorgeschlagen?
4. Bleibt B7 (Agent prüft alles über 10.000 €)? R16 hängt nur noch daran.

## Dateien
- `pruefdienst_vorschlag.patch`: Änderungen am Prüfdienst (9 Dateien, rund 300 neue Zeilen), passt auf den Branch `cloud/testfaelle-benchmark` (Commit 1849553). Prüfen mit `git apply --check --ignore-whitespace`.
- `ergebnisse/`: Ausgaben der Testläufe.
- Nicht im Repo: Testskripte (lokale Pfade) und der Abgleich je Archivrechnung.

## Quellen
Falldaten Voßkamp (ArchivPlus-Index und Belege, WAVE, `share/S/Einkauf/Preisvereinbarungen/2026/`, Prüfliste MB Punkte 1, 2 und 5); Testfälle v2 (`soll.csv`); Benchmark 3 (01.12.2026); Leitplanken-Tests (06.12. und Lauf 12.12.2026).
