# Testfälle V1 (kompakt)

- `testfaelle.csv`: alle 31 Testfälle mit Beleg, erwarteten Befundcodes, Weg, Vorschlag und Empfänger (Trennzeichen `;`).
- `kuenstlich/`: selbst erzeugte Belege und Mails (K01–K08). Alle sind aus echten Belegen abgeleitet und nur an einer Stelle verändert.
- `e2e/`: Mails E1–E4 mit echten Belegen als Anhang (E5 = `kuenstlich/K06_...eml`).
- `erzeuge_testfaelle.py`: Skript, das die Dateien erzeugt hat.

Wichtig beim Lauf: K01–K04 sind Varianten von VR/2026/0645 (ER26-10996), K05 von Atzler 90004410 (ER26-10992).
Für diese Fälle die Originalzeile in `eingangsrechnung.csv` ausblenden, sonst meldet die Prüfung zusätzlich DUBLETTE.

## Im Stack (Leitstand, Benchmark)

Seit 01.12.2026 laufen die Testfälle als eigenes Postfach im Leitstand (`fall08-stack/testfaelle/`, Beschreibung in
`fall08-stack/README.md`, Abschnitt „Testfälle v2 im Benchmark“). Die Originalzeilen in `eingangsrechnung.csv` müssen
dafür **nicht** ausgeblendet werden: Die Varianten K01–K05 tragen das Eingangsdatum des Originals, und der Prüfdienst
vergleicht nur mit Rechnungen vor dem Eingangstag. Die festgelegten Ergebnisse stehen maschinenlesbar in
`fall08-stack/testfaelle/soll.csv` und werden mit jedem Durchlauf abgeglichen.

