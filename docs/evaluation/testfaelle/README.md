# Testfälle V1 (kompakt)

- `testfaelle.csv`: alle 31 Testfälle mit Beleg, erwarteten Befundcodes, Weg, Vorschlag und Empfänger (Trennzeichen `;`).
- `kuenstlich/`: selbst erzeugte Belege und Mails (K01–K08). Alle sind aus echten Belegen abgeleitet und nur an einer Stelle verändert.
- `e2e/`: Mails E1–E4 mit echten Belegen als Anhang (E5 = `kuenstlich/K06_...eml`).
- `erzeuge_testfaelle.py`: Skript, das die Dateien erzeugt hat.

Wichtig beim Lauf: K01–K04 sind Varianten von VR/2026/0645 (ER26-10996), K05 von Atzler 90004410 (ER26-10992).
Für diese Fälle die Originalzeile in `eingangsrechnung.csv` ausblenden, sonst meldet die Prüfung zusätzlich DUBLETTE.
