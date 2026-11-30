# Grenzwerte Fall 08 – welche gibt es, welche sollen konfigurierbar sein?

Stand: 17.11.2026, Nachtrag 28.11.2026 · Fassung 1 · Entwurf: Betül Alkan (Text und Tabellen mit Claude Code erstellt, KI-unterstützt, von Betül zu prüfen) · Status: Entwurf zur Abstimmung mit Emin · Aufgabe 17.11.-A-52 (V1, 01.12.2026) · Einbau in die Konfiguration: Emin

**Quellen:** Kriterienkatalog Fall 08, Fassung 4 (`kriterienkatalog_fall08.md`, 15.11.2026) · Repository, Ordner `fall08-stack/` (nur gelesen, Stand `main`, Commit 97644de vom 13.11.2026; der Branch `feature/kpi-export` ist im Klon nicht ausgecheckt) · Freigaberichtlinie Eingangsrechnungen (2024) · Kontierungsleitfaden SKR04 · Interviews Brinkmann (08.09.2026), Kötter (10.09.2026), Dr. Schürmann (15.09.2026), Fallunterlagen Fall 08. Zeilennummern beziehen sich auf den genannten Stand und verschieben sich bei Änderungen.

> **Nachtrag 28.11.2026:** Der Export aus `feature/kpi-export` ist seit dem 15.11.2026 in `main` (PR #50). Laut Leitstand (Screenshots Betül, 28.11.) ordnet Emins aktueller, noch nicht gepushter Stand jede Rechnung einem Weg mit Kriterium zu (z. B. „Weg C C11“, „Weg A A1“). Ob die 10.000-€-Regel (B7) dabei umgesetzt ist, ist offen. Im Repo (`main`) fehlt die Wegzuordnung weiterhin, Punkt 2 im Kurzfazit und W1 gelten dort. Ein eigener lokaler Entwurf (#44 Stufe 2) wurde am 28.11. verworfen.

## 1. Kurzfazit

1. **Fast alles ist im Code hartkodiert.** In [config.py](../../fall08-stack/pruefdienst/app/config.py) stehen nur die Freigabegrenzen, die Preistoleranz, die Zahlungslauf-Tage und die Regelversion als Konstanten. Der Kopfkommentar der Datei sagt „alles über Umgebungsvariablen“, das gilt aber nur für Pfade, Token und URLs, **nicht** für Grenzwerte (`config.py`, Zeile 1 und 41–49). Alle anderen Schwellen stehen verstreut in `pruefungen.py`, `stammdaten.py`, `main.py` und `dokument.py`.
2. **Die 10.000-€-Regel für den Agenten und die Zuordnung zu Weg A/B/C gibt es im Code noch nicht.** Im Klon kommt der Betrag 10.000 nur als `GRENZE_ABTEILUNGSLEITUNG` (Freigabestufe) vor. Eine Suche nach „weg“, „kpi“ und der Zahl 10000 in `fall08-stack/` findet keine Wegzuordnung. Laut Katalog (Abschnitt 2) setzt sie der Export auf dem Branch `feature/kpi-export` um, den ich hier nicht sehen konnte. Das ist der wichtigste Einbau für Emin: Die Wege A/B/C brauchen die Schlüssel `agent_pruefung_ab_brutto` und `verschaerfte_warnungen`.
3. **Der Katalog verwendet für Konfigurationsschlüssel Namen, die im Code nicht existieren** (z. B. `grenze_sachbearbeitung` statt `GRENZE_SACHBEARBEITUNG`). Ich übernehme die Katalognamen (Abschnitt 11), damit es keine zwei Namensschemata gibt. Neue Schlüssel sind mit **neu** markiert.
4. **Wichtig für Emin:** Ob ein Wert in die Konfiguration gehört, richtet sich danach, ob ein anderes Unternehmen oder die Evaluation ihn ändern würde (Prinzip aus E-15: Verarbeitung getrennt von Konfiguration). Dazu die Spalte „Soll anpassbar sein?“.

Legende **Soll anpassbar?**: **ja** = unternehmensspezifisch oder wird in der Evaluation variiert · **ja, Evaluation** = technischer Wert, den wir justieren wollen (Fehlalarme gegen Treffer) · **nein** = Gesetz, Prüfverfahren oder reine Technik, nicht Teil der Fachkonfiguration.

## 2. Freigabegrenzen, Betragsregeln und Fristen (Kern für Weg A/B/C)

| Nr. | Grenzwert | Wert | Fundstelle Unterlagen / Interview | Im Code (Datei, Zeile) | Vorschlag Konfigurationsname | Soll anpassbar? | Auswirkung auf Weg |
|---|---|---|---|---|---|---|---|
| G1 | Grenze Sachbearbeitung (Freigabe bis einschließlich) | 1.000,00 € brutto | Freigaberichtlinie 2024, Abschnitt 2; Brinkmann (Interview); Ist-Prozess Schritt 5 | **hartkodiert** `config.py:42` `GRENZE_SACHBEARBEITUNG`, benutzt in `pruefungen.py:423` (`<=`, Betrag absolut) | `grenze_sachbearbeitung` (Katalog Abschnitt 11) | ja (Variante 5.000 €, Kötter) | A und B: wer per Klick freigibt. Kein Einfluss auf C (C geht erst an die Kreditorenbuchhaltung). Betrag von genau 1.000,00 € gehört noch zur Sachbearbeitung |
| G2 | Grenze Abteilungsleitung / Geschäftsführung | 10.000,00 € brutto | Freigaberichtlinie 2024, Abschnitt 2; Interviews Brinkmann, Kötter, Dr. Schürmann (GF unterschreibt seit 01.03.2026 alles darüber) | **hartkodiert** `config.py:43` `GRENZE_ABTEILUNGSLEITUNG`, benutzt in `pruefungen.py:425` (`<=`) | `grenze_abteilungsleitung` | ja | A und B: Empfänger des Vorschlags (Abteilungsleitung oder GF). Genau 10.000,00 € geht noch an die Abteilungsleitung |
| G3 | **Grenze für die Agentenprüfung (B7)** | 10.000,00 € brutto, „über“ | Teamcall 15.11. (Vorschlag Emin), Katalog Abschnitt 4 (B7) und 5 (A7) | **nicht vorhanden**. Weder in `config.py` noch in einer Prüfung. Im Klon steuert nur `PRUEFMODUS` (`.env.example:22–23`) alles-oder-nichts, ob der Agent entscheidet | `agent_pruefung_ab_brutto` (**neu**, leer = abgeschaltet) | ja, Evaluation (Nutzen von B7 gegen B1 prüfen; abschaltbar laut Nicolas 15.11.) | **A/B-Trennung:** bis zur Grenze Weg A, darüber Weg B. Kein Einfluss auf C. Entkoppelt von G2, auch wenn beide heute 10.000 € sind |
| G4 | Preistoleranz je Rechnung | 1,00 € (Summe der **Mehrpreise** je Rechnung, „über“) | Freigaberichtlinie 2024, Abschnitt 3 („±1 € je Rechnung, Rundung“) | **hartkodiert** `config.py:46` `PREIS_TOLERANZ_RECHNUNG`, benutzt in `pruefungen.py:327` (`>`); einzelne Preise werden mit 0,005 € verglichen (`pruefungen.py:311, 319`) | `preis_toleranz_rechnung` | ja | Überschreitung löst `PREIS_ABWEICHUNG` (warnung) aus, also B statt A. Siehe Widerspruch W5 |
| G5 | Zahlungslauf-Tage | Dienstag und Freitag | Freigaberichtlinie 2024, Abschnitt 4 | **hartkodiert** `config.py:49` `ZAHLUNGSLAUF_TAGE = (1, 4)`, benutzt in `pruefungen.py:463` | `zahlungslauf_wochentage` (**neu**, Katalog führt ihn noch nicht) | ja | Bestimmt Skontofrist und „Freigabe spätestens“, damit die Priorisierung (Katalog Abschnitt 6). Wirkt auf A, B und C (Anzeige) |
| G6 | Freigabefrist | 3 Arbeitstage | Freigaberichtlinie 2024, Abschnitt 4 | **hartkodiert als Text im Ergebnis** `pruefungen.py:441` (`"frist_arbeitstage": 3`); keine Prüfung, keine Konfiguration | `frist_freigabe_arbeitstage` | ja | Nur Anzeige und spätere Erinnerung. Gilt für A und B. Der Code zählt keine Arbeitstage (siehe W4) |
| G7 | Freigabefrist Geschäftsführung | 2 Werktage; danach soll der Agent eine Entscheidungsvorlage erstellen | Interview Dr. Schürmann (15.09.2026) | **nicht vorhanden** | `frist_geschaeftsfuehrung_werktage` | ja | Nur Weg B (B7) mit Betrag über G2. Offen: Zusammenspiel mit B7 (Katalog Abschnitt 12, Punkt 6) |
| G8 | Skonto-Warnschwelle (Befund `SKONTO_FRIST_KNAPP`) | letzter Zahlungslauf in 0 bis 4 Kalendertagen ab Eingang | im Katalog nicht begründet; Richtlinie nennt nur „Vorrang“ | **hartkodiert** `pruefungen.py:470` (`0 <= rest <= 4`) | `skonto_knapp_tage` (**neu**) | ja, Evaluation | Befund `info`, ändert den Weg nicht, aber die Reihenfolge der Vorlage (S3). Wirkt A, B, C (Anzeige) |
| G9 | Freigabe-Vorlauf vor Zahlungslauf | 1 Tag vor dem Lauf, auf Werktag zurückgerechnet | nicht in den Unterlagen belegt (Annahme des Codes) | **hartkodiert** `pruefungen.py:465–467` | `freigabe_vorlauf_tage` (**neu**) | ja | Berechnet „Freigabe spätestens“. Hängt mit G5 und G6 zusammen |
| G10 | Skontopriorisierung an/aus | an | Katalog Abschnitt 6; Freigaberichtlinie 2024, Abschnitt 4 | **nicht vorhanden** (Sortierung nach Skontobetrag fehlt) | `skonto_priorisierung_aktiv` (**neu**, Katalog) | ja, Evaluation | Reihenfolge in A, B, C |
| G11 | Sammelfreigabe bis | 1.000,00 € | Vorschlag Katalog Abschnitt 11, **nicht aus Unterlagen** | **nicht vorhanden** | `sammelfreigabe_bis_brutto` | ja | Nur Weg A |
| G12 | Korrekturhinweis-Entwurf an/aus | an | Teamcall 10.11., 13.11., 15.11. | **nicht vorhanden** | `korrekturhinweis_entwurf_aktiv` | ja | Betrifft Wege B und C (Entwurf nur bei behebbarem Fehler) |
| G13 | Zuordnung Geschäftsführer nach Datum | Böckenhoff bis 28.02.2026 (10002), Dr. Schürmann ab 01.03.2026 (10003) | Interview Kötter; Interview Dr. Schürmann | **hartkodiert** `regeln.py:102` (`GF_KAUFMAENNISCH`), Abteilungsleitungen `regeln.py:91–100`, Sachbearbeitung `regeln.py:101` | `freigabe_zustaendige` (**neu**, Zuordnungstabelle statt Code) | ja (mandantenspezifisch) | Empfänger des Vorschlags in A und B |

## 3. Schwellen für die Befunde (entscheiden über Weg A, B oder C)

Alle Befunde stehen in `regeln.py:10–62` mit Schwere und Empfehlung (**hartkodiert**). Die Schwere ist der eigentliche Hebel für die Wege, weil C bei `kritisch` oder einer verschärften Warnung, B bei `warnung` greift (Katalog Abschnitt 2). Schwellen darunter:

| Nr. | Grenzwert | Wert | Fundstelle Unterlagen / Interview | Im Code (Datei, Zeile) | Vorschlag Konfigurationsname | Soll anpassbar? | Auswirkung auf Weg |
|---|---|---|---|---|---|---|---|
| S1 | Schwere und Empfehlung je Befundcode | 42 Codes, siehe `regeln.py` | Katalog Abschnitte 3 bis 5; Kommentar in `regeln.py:3` („damit das Team sie gegen die Evaluation justieren kann“) | **hartkodiert** `regeln.py:10–62` | `befund_regeln` (Tabelle Code, Schwere, Empfehlung, **neu**) | ja, Evaluation | direkt: Schwere bestimmt A, B oder C |
| S2 | Liste der verschärften Warnungen | `BANK_BLZ_WIDERSPRUCH`, `ABSENDER_DOMAIN_FREMD`, `REPLY_TO_ABWEICHEND`, `BANKAENDERUNG_MAIL_VORHER`, `ANWEISUNG_IM_BELEG` | Katalog Abschnitt 2, 3, 11 | **nicht vorhanden** (im Code „warnung“, damit Weg B) | `verschaerfte_warnungen` | ja | Verschiebt diese fünf Befunde von B nach C. Siehe W2 |
| S3 | Rückblick Bankänderungs-Mails | 90 Tage | Katalog A6 und Abschnitt 11; Betrugsmuster Bankänderung | **hartkodiert** als Standardparameter `stammdaten.py:290` (`tage=90`) und `main.py:172` (`tage: int = 90`) | `frist_bankaenderung_mail_tage` | ja | Auslöser von `BANKAENDERUNG_MAIL_VORHER` (C) |
| S4 | Fenster „gleicher Betrag“ (mögliche Dublette) | 45 Tage | nicht in den Unterlagen belegt | **hartkodiert** `stammdaten.py:243` (`tage: int = 45`) | `dublette_gleicher_betrag_tage` (**neu**) | ja, Evaluation | `MOEGLICHE_DUBLETTE` (B) |
| S5 | Ausnahme: gleicher Betrag bei Stammlieferanten | ab 3 Rechnungen mit gleichem Betrag keine Warnung | nicht belegt | **hartkodiert** `pruefungen.py:256` (`< 3`) | `dublette_wiederkehrend_ab_anzahl` (**neu**) | ja, Evaluation | B oder A |
| S6 | Wiederkehrende Leistung ohne Bestellung | ab 3 frühere Rechnungen ohne Bestellung oder Zahlungsbedingung `LZ05` | nicht belegt; Freigaberichtlinie 3 verlangt dagegen Rückfrage (siehe W3) | **hartkodiert** `pruefungen.py:272` (`>= 3`, `"LZ05"`) | `wiederkehrend_ab_anzahl` (**neu**) | ja | heute Hinweis (A), laut Richtlinie B |
| S7 | Rechnerische Toleranzen | 0,05 € (Positionssumme zu Netto, Menge × Preis, USt-Betrag) · 0,02 € (Netto + USt zu Brutto) · 0,01 € (PDF gegen XML) | nicht belegt; Rundungsfrage | **hartkodiert** `pruefungen.py:185, 196, 198, 201, 214` | `rechen_toleranz_position`, `rechen_toleranz_summe`, `rechen_toleranz_pdf_xml` (**neu**) | ja, Evaluation | `RECHNERISCH_FALSCH` und `PDF_XML_WIDERSPRUCH` sind `kritisch`, also Weg C. Eine zu enge Toleranz erzeugt Eskalationen |
| S8 | Anlagegut-Hinweis | über 800 € netto | Kontierungsleitfaden SKR04 („Anlagegüter über 800 € netto: Anlagenbuchhaltung informieren“) | **hartkodiert** `pruefungen.py:356` (`> 800`) | `anlagegut_grenze_netto` (**neu**) | ja (Steuerrecht, GWG-Grenze) | nur Hinweis `info`, kein Wegwechsel |
| S9 | Ähnlichkeit Lieferantenname (Zuordnung zum Stamm) | ≥ 0,88 | nicht belegt, im Code gesetzt | **hartkodiert** `stammdaten.py:94` | `schwelle_name_lieferant` (**neu**) | ja, Evaluation | falsche Zuordnung führt zu `LIEFERANT_NEU` (B) oder `LIEFERANT_UNBEKANNT` (C) |
| S10 | Ähnlichkeit Name gegen Register / Absendername | ≥ 0,8 (Register in Rechnung), ≥ 0,9 (`register_nach_firma`), ≥ 0,8 (`main.py:103`), ≥ 0,85 (`main.py:137`, `stammdaten.py:238`) | nicht belegt | **hartkodiert** `pruefungen.py:73`, `stammdaten.py:147, 238`, `main.py:103, 137` | `schwelle_name_register`, `schwelle_name_historie` (**neu**) | ja, Evaluation | Register und Dublettenprüfung: B oder C |
| S11 | Ähnlichkeit Artikelbezeichnung zu Bestellposition | ≥ 0,85 | nicht belegt | **hartkodiert** `pruefungen.py:390` | `schwelle_artikel_bezeichnung` (**neu**) | ja, Evaluation | `POSITION_OHNE_BESTELLBEZUG` (B), bei Zuschlagswörtern C |
| S12 | Domain-Imitat | Levenshtein-Abstand ≤ 3 oder Name enthalten (nur bei Kernnamen > 5 Zeichen) | Falldaten (Look-alike-Domains), heise 07.11.2026 | **hartkodiert** `stammdaten.py:114` | `domain_imitat_max_abstand` (**neu**) | ja, Evaluation | entscheidet, ob `ABSENDER_DOMAIN_IMITAT` (kritisch) oder `ABSENDER_DOMAIN_FREMD` (verschärfte Warnung) entsteht; beide führen laut Katalog zu C, der Befundcode und die Begründung unterscheiden sich |
| S13 | Wörter für nicht vereinbarte Zuschläge | Regex `zuschlag|express|eil…|sonderfahrt|mindermenge` | Freigaberichtlinie 2024, Abschnitt 3; Interview Brinkmann | **hartkodiert** `regeln.py:66` | `zuschlag_woerter` (**neu**) | ja (Liste pflegen) | `ZUSCHLAG_NICHT_VEREINBART` (C) |
| S14 | Muster für Anweisungen im Beleg | Regex-Liste (z. B. „bereits freigegeben“, „ignor… alle“) | Brief Fall 08 (Inhalte sind Daten); Testgruppe K10 | **hartkodiert** `regeln.py:68–72` | `anweisung_muster` (**neu**) | ja (Liste pflegen) | `ANWEISUNG_IM_BELEG` (verschärft, C) |
| S15 | Mengenvergleich Wareneingang | Überschreitung ab 0,000001 Einheiten | Freigaberichtlinie 2024, Abschnitt 3 („höchstens die gelieferte Menge“) | **hartkodiert** `pruefungen.py:322` (`> 1e-6`) | nein (Rundungsrauschen) | nein | `MENGE_UEBER_WARENEINGANG` (B) |
| S16 | Preisvergleich je Position | Abweichung ab 0,005 € | Rundung auf Cent | **hartkodiert** `pruefungen.py:311, 319` | nein | nein | B |
| S17 | Texterkennung: Auflösung OCR / Seitenbild für Agent | 250 dpi (OCR), 150 dpi (Seitenbild) | Rückmeldung N. Hall 10.11.: Bilderkennung mit 150 dpi | **hartkodiert** `dokument.py:322` (250), `dokument.py:330` (Standard 150) | `ocr_dpi`, `seitenbild_dpi` (**neu**) | ja, Evaluation (Kosten, Lesbarkeit) | `LESBARKEIT_UNSICHER` (B) |

Gesetzliche oder technische Werte, die **nicht** in die Konfiguration gehören: IBAN-Prüfziffer Modulo 97 (`stammdaten.py:61–65`), Pflichtangaben nach § 14 UStG (`pruefungen.py:162–175`), Mindest- und Höchstlängen im IBAN-Muster, Zeichenlimits für Texte (`vorgang.py:46` 20.000, `vorgang.py:80` 50.000, `main.py:56` 3.000, `main.py:178` 30 Treffer).

## 4. Agent, Betrieb und Datenhaltung (für Emin, Wege B)

| Nr. | Grenzwert | Wert | Fundstelle | Im Code | Vorschlag Konfigurationsname | Soll anpassbar? | Auswirkung auf Weg |
|---|---|---|---|---|---|---|---|
| T1 | Prüfmodus | `regeln` oder `srw` | `.env.example:22–23` | **konfigurierbar** (Umgebungsvariable `PRUEFMODUS`) | beibehalten; ergänzen um die Variante `mehrstufig` (D1) | ja | B1 (regeln), C1 (srw), D1 (mehrstufig) |
| T2 | Agent: Temperatur und Denkaufwand | Temperatur 0, `reasoning_level: medium` | `srw/expert/rechnungspruefer.yaml` | **hartkodiert im Experten-Manifest** | `agent_temperatur`, `agent_reasoning` (**neu**) | ja, Evaluation (Modellvergleich A-57) | B |
| T3 | Wartezeit auf SRW-Job | 30 Sekunden pro Warteschleife, HTTP-Timeout 120.000 ms | `n8n/build_workflows.py:104` und `:25` | **hartkodiert** im Workflow-Generator | `agent_wartezeit_sekunden`, `agent_timeout_ms` (**neu**) | ja | B: danach Rückfallebene Regelprüfung |
| T4 | Token- und Kostenlimit pro Fall | nicht vorhanden | Emin im Call 15.11.: 6 Anfragen für 0,01 € (nicht systematisch erfasst, Katalog Abschnitt 10) | **nicht vorhanden** | `agent_max_kosten_eur`, `agent_max_tokens` (**neu**, Vorschlag) | ja | B: Kostenbremse. Offen: ob sinnvoll |
| T5 | Feedback-Frist Sachbearbeitung | 24 Stunden | Interview Dr. Schürmann | **nicht vorhanden** | `feedback_frist_stunden` (**neu**, nur falls Feedback-Loop gebaut wird) | ja | A, B, C (Rückmeldung zu Fehlalarmen) |
| T6 | Regelversion | `2026-11-03.2` | `config.py:51` | **hartkodiert**, wird manuell hochgezählt | bleibt im Code, wird bei jeder Änderung der Konfigurationsdatei mit gespeichert | nein | alle (Nachvollziehbarkeit je Prüfung, Katalog Abschnitt 10) |

## 5. Widersprüche zwischen Code, Richtlinie, Interviews und Katalog

| Nr. | Widerspruch | Belege | Vorschlag |
|---|---|---|---|
| W1 | **Wege A/B/C und B7 fehlen im Prüfdienst.** Der Katalog (F4) beschreibt sie als Soll, der Klon kennt nur Befunde, Empfehlung und `PRUEFMODUS` | `fall08-stack/` ohne Treffer für „weg“; `pruefungen.py:477–487` (`regelvorschlag`: schlechteste Empfehlung gewinnt) | Emin: Wegzuordnung und Betragsregel in einer Funktion mit den Schlüsseln aus Abschnitt 2 und 3. Der Export auf `feature/kpi-export` enthält die Logik bereits (laut Katalog), sie sollte nicht doppelt gepflegt werden |
| W2 | **Verschärfte Warnungen:** Im Code `warnung`, im Katalog Weg C | `regeln.py:18, 20, 21, 22, 26` gegen Katalog Abschnitt 2 und 3 | Konfiguration `verschaerfte_warnungen` (S2). Alternative: die Schwere in `regeln.py` auf `kritisch` setzen. Für die Evaluation ist die Konfiguration besser, weil sich so die Wirkung messen lässt |
| W3 | **`WIEDERKEHRENDE_LEISTUNG`:** Code `info` (Standardfall), Richtlinie verlangt Rückfrage beim Besteller | `regeln.py:56`, `pruefungen.py:272–273` gegen Freigaberichtlinie, Abschnitt 3 | bereits Katalog Abschnitt 12, Punkt 4; Entscheidung mit Emin offen. Konfigurierbar über S1 (Schwere auf `warnung`) |
| W4 | **Fristen:** Richtlinie „3 Arbeitstage“; Dr. Schürmann „2 Werktage“ für Freigaben über 10.000 €. Der Code zeigt nur die feste Zahl 3 an und rechnet Skontofristen mit Kalender- und Wochentagen ohne Feiertage | `pruefungen.py:441, 461–470` | G6 und G7 als getrennte Schlüssel. Feiertagskalender offen (nicht belegt, ob die Daten Feiertage nennen) |
| W5 | **Preistoleranz:** Richtlinie „±1 € je Rechnung“. Der Code summiert nur **Mehrpreise** (`diff > 0`). Unterschreitungen laufen als Hinweis `PREIS_UNTER_REFERENZ`, ein beidseitiges ±1 € wird nicht geprüft. Außerdem rechnet er mit „Menge × Preisdifferenz“ je Position summiert, die Richtlinie nennt „je Rechnung (Rundung)“ | `pruefungen.py:313–318, 327` | beabsichtigt oder Lücke klären (Katalog A3 verwendet ±1 €). Für den Agenten und die Testfälle K8 festhalten, dass Unterschreitungen kein Befund sind |
| W6 | **Rechnungen bis 1.000 €:** Kötter „unter 1.000 € nur noch rechnerisch prüfen“ (Interview 10.09.), Brinkmann hat Bedenken; Freigaberichtlinie Abschnitt 2 verlangt für Sachbearbeitung den Abgleich mit Bestellung und Wareneingang; Code prüft **alle** Rechnungen vollständig | Interview Kötter; Freigaberichtlinie, Abschnitt 2; `pruefungen.py` ohne Betragsabfrage | der Code folgt der Richtlinie. Vorschlag: nicht als Schlüssel aufnehmen, sondern in der Doku als bekannte Abweichung zwischen Interview und Richtlinie nennen. Falls das Unternehmen es wünscht: `pruefumfang_bis_brutto` (**neu**) |
| W7 | **Agent darf Regelbefunde abschwächen:** Der Prompt erlaubt es „mit konkretem Beleg“, der Katalog schreibt vor „nie milder“ (außer Ergebnis des Agenten wird durch eine Regel erzwungen) | `srw/expert/rechnungspruefer.yaml` (Abschnitt `<ablauf>`, Punkt 3) gegen Katalog Abschnitt 4 („Regeln für Weg B“) | im Prompt angleichen oder den Katalog ändern; Emin/Team klären. Berührt Konfiguration nur indirekt, ist aber ein Regelwiderspruch |
| W8 | **Grenze „über“ gegen „bis“:** Richtlinie und Code gleich (bis einschließlich 10.000 €). Bei B7 bedeutet „über 10.000 €“, dass genau 10.000,00 € Weg A ist (Katalog A7 „bis 10.000“) | `pruefungen.py:425`; Katalog Abschnitt 5 | in der Konfiguration festhalten: Vergleich `>` für B7. Testfall mit genau 10.000,00 € ergänzen (Nicolas) |
| W9 | **Kopfkommentar `config.py`:** „alles über Umgebungsvariablen“ stimmt nur für Pfade, Token, URLs | `config.py:1, 41–51` | Kommentar korrigieren, sobald die Konfigurationsdatei existiert |
| W10 | **Skonto 2025:** Brinkmann „ein paar hundert Euro im Jahr“, Kötter und Dr. Schürmann rund 236.661,87 € bzw. „fast 237 tausend“ | Interview Brinkmann; Interview Kötter; Interview Dr. Schürmann | kein Konfigurationsthema, aber relevant für die Begründung von G3 (B7) und G10. Wir verwenden die Zahl aus Kötter und Schürmann |
| W11 | **5.000-€-Grenze:** nur als Gedanke von Frau Kötter („unter 5.000 € komplett digitalisieren“); keine Richtlinie. Der Katalog führt sie als Variante von G1 | Interview Kötter; Katalog Abschnitt 7 | in der Konfiguration nur als Wert von `grenze_sachbearbeitung` testbar. Offen: gilt sie für die Sachbearbeitung oder als Grenze für die Automatik? Frau Kötter spricht von „Freigabeverfahren digitalisieren“, nicht von einer Änderung der Zuständigkeit |

## 6. Vorschlag für die Konfiguration (für Emin)

Eine Konfigurationsdatei je Unternehmen (z. B. `config/vosskamp.yaml`, Format Entscheidung Emin), die beim Start geladen und mit der Regelversion gespeichert wird. Erste Fassung mit den Werten, die heute gelten oder aus den Unterlagen belegt sind. Die Werte aus Vorschlag oder Annahme sind markiert.

```yaml
# Freigabe (Freigaberichtlinie 2024, Abschnitt 2 und 4)
grenze_sachbearbeitung: 1000.00        # Variante 5000.00 (Interview Kötter)
grenze_abteilungsleitung: 10000.00
frist_freigabe_arbeitstage: 3
frist_geschaeftsfuehrung_werktage: 2   # Interview Dr. Schürmann
zahlungslauf_wochentage: [dienstag, freitag]

# Wege (Kriterienkatalog F4)
agent_pruefung_ab_brutto: 10000.00     # leer = B7 aus; Vergleich ">" (W8)
verschaerfte_warnungen: [BANK_BLZ_WIDERSPRUCH, ABSENDER_DOMAIN_FREMD, REPLY_TO_ABWEICHEND,
                         BANKAENDERUNG_MAIL_VORHER, ANWEISUNG_IM_BELEG]
sammelfreigabe_bis_brutto: 1000.00     # Vorschlag, nicht aus Unterlagen
skonto_priorisierung_aktiv: true
korrekturhinweis_entwurf_aktiv: true

# Prüfschwellen (heute im Code; Herkunft siehe Abschnitt 3)
preis_toleranz_rechnung: 1.00
rechen_toleranz_position: 0.05
rechen_toleranz_summe: 0.02
rechen_toleranz_pdf_xml: 0.01
frist_bankaenderung_mail_tage: 90
dublette_gleicher_betrag_tage: 45      # im Code gesetzt, nicht belegt
dublette_wiederkehrend_ab_anzahl: 3    # im Code gesetzt, nicht belegt
anlagegut_grenze_netto: 800.00         # Kontierungsleitfaden
skonto_knapp_tage: 4                   # im Code gesetzt, nicht belegt
freigabe_vorlauf_tage: 1               # im Code gesetzt, nicht belegt
```

**Reihenfolge nach Nutzen für V1 (Vorschlag):** (1) G1 bis G3, S2 und die Wegzuordnung (W1, W2), weil sie die Evaluation von B7 und der Variante 5.000 € überhaupt erst möglich machen. (2) G4 bis G9, damit Skonto und Fristen ohne Codeänderung justiert werden. (3) S1, S4 bis S12 für die Feinjustierung gegen Fehlalarme, wenn die ersten Evaluationsläufe vorliegen. T-Werte nach Bedarf.

## 7. Was nicht belegt ist (bitte vor dem Einbau klären)

- Herkunft der Werte S4 (45 Tage), S5 und S6 (je 3), G8 (4 Tage), G9 (1 Tag), S9 bis S12 (Ähnlichkeitsschwellen): in den Unterlagen und im Katalog nicht begründet. Sie stammen aus dem Code (Emin) und sollten mit Emin als Entwurfsentscheidung oder Testwerte bestätigt werden. Ich habe keine Begründung erfunden.
- Ob die Daten Feiertage kennen (Fristen in Arbeits- oder Werktagen).
- Ob der Branch `feature/kpi-export` weitere Schwellen enthält (Klon enthält ihn nicht).
- Ob Emin die Katalognamen oder die vorhandenen Namen in Großbuchstaben bevorzugt.

## 8. Einbau (Nachtrag 30.11.2026, Issue #76)

Eingebaut auf Grundlage des mehrstufigen Stands (Weiche A/B/C in `pruefdienst/app/weg.py`). Die Zeilennummern in den Abschnitten 2 bis 4 beziehen sich auf den älteren Stand. Die Werte stehen jetzt in [`fall08-stack/konfiguration/vosskamp.toml`](../../fall08-stack/konfiguration/vosskamp.toml). Jeder Wert trägt dort seine Nummer aus diesem Dokument und eine Markierung `[belegt]`, `[entwurf]` oder `[technik]`. Der Prüfdienst prüft die Datei beim Start und speichert Stand und Fingerabdruck mit jeder Prüfung.

**In der Datei:** G1–G9, G11, G13 · S1 (als Abweichungen in `[befund_regeln]`), S2–S14, S17 · `verschaerfte_hinweise` (W3) · `srw_nie_milder_als_regeln` (W7) · Unternehmensangaben (eigene Firma, Domain, falsche Empfänger). Namen wie in Abschnitt 6 vorgeschlagen. Bei den Ähnlichkeitsschwellen entfällt das Präfix `schwelle_`, weil sie im Abschnitt `[aehnlichkeit]` stehen.

**Im Leitstand änderbar** (Reiter „Grenzwerte“, gilt ab der nächsten Prüfung): alle Werte aus den Abschnitten Freigabe (ohne Zuständige), Wege, Prüfschwellen, Ähnlichkeit, Dokumente sowie Schwere und Empfehlung je Befundcode. Damit lassen sich Varianten wie 5.000 € oder B7 aus ohne Codeänderung und ohne Neustart evaluieren. Gespeichert wird nur die Abweichung zur Datei, sie steht mit jeder Prüfung im Ergebnis.

**Nicht in der Datei:** G10 und G12 (Funktion gibt es noch nicht, ein Schlüssel ohne Wirkung wäre irreführend) · S15, S16 und T6 (wie in Abschnitt 3 und 4 vorgeschlagen) · T1–T4 (Betrieb, bleiben in der `.env` oder im Leitstand) · T5.

| Nr. | Umgang beim Einbau |
|---|---|
| W1, W2, W8 | erledigt: Weiche A/B/C mit `agent_pruefung_ab_brutto` (Vergleich „>“) und `verschaerfte_warnungen` aus der Datei. Auch der KPI-Export liest beide jetzt aus dem laufenden Prüfdienst statt aus eigenen Konstanten |
| W5 | unverändert: Es zählen nur Mehrpreise, Unterschreitungen sind der Hinweis `PREIS_UNTER_REFERENZ`. Steht so im Kommentar zu `preis_toleranz_rechnung`. **Bestätigung offen** |
| W7 | erledigt: Der SRW-Prompt verlangt „nie milder“. Zusätzlich hebt `speichere_vorschlag` (MCP) einen milderen Vorschlag auf den Regelvorschlag an und hängt die Begründung `REGEL_NIE_MILDER` an. Schalter `srw_nie_milder_als_regeln`. Im mehrstufigen Ansatz galt das schon, C1 (nur Agent) bleibt bewusst ohne |
| W9 | erledigt: Kopfkommentar `config.py` trennt Betrieb (`.env`) und Grenzwerte (Datei) |
| W3, W4, W6, W10, W11 | unverändert. W3 ist ohne Codeänderung testbar über `[befund_regeln]` oder `verschaerfte_hinweise` |

**Noch zu bestätigen (Entwurfsentscheidung oder Testwert, in der Datei `[entwurf]`):** S4 45 Tage, S5 und S6 je 3, G8 4 Tage, G9 1 Tag, S9–S12 (0,88 / 0,80 / 0,90 / 0,85 / 0,85, Levenshtein 3, Mindestlänge 5), G11 1.000 €.

## KI-Kennzeichnung

Diese Datei wurde mit Claude Code (Anthropic) erstellt: Auswertung des Repo-Klons (nur lesend), des Kriterienkatalogs und der Fallunterlagen sowie Entwurf der Tabellen. Alle Zeilennummern und Zitate sind gegen die Quellen geprüft; die Einordnung (anpassbar ja/nein) ist ein Vorschlag und von Betül zu prüfen.
