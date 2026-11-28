# KI-Modelle für den Prüfagenten – Vergleich für die erste Baseline (Fall 08)

Stand: 24.11.2026 (alle Abrufdaten, wenn nicht anders angegeben: 17.11.2026; DeepSeek und Abschnitt 5a: 24.11.2026) · Fassung 2 (Ergänzung 24.11.: DeepSeek aktualisiert, Hinweise Niklas Hall zum Testen, Abschnitt 5a) · Entwurf: Betül Alkan · Aufgabe 17.11.-A-57 (V1, 01.12.2026) · Anbindung der Modelle: Emin · Status: Entwurf zur Abstimmung im Team

**KI-Kennzeichnung:** Recherche, Tabellen und Empfehlung mit Claude Code (Anthropic) erstellt (Websuche und Abruf der Herstellerseiten). Von Betül zu prüfen. **Hinweis zur Befangenheit:** Claude ist selbst ein Kandidat dieses Vergleichs. Die Anthropic-Angaben stammen aus der Anthropic-Dokumentation (Herstellerangabe), die Entscheidung für oder gegen Claude sollte das Team anhand der Evaluation treffen, nicht anhand dieser Empfehlung allein.

**Methode:** Es gingen nur allgemeine Suchbegriffe (Modellnamen, Preise, Datenschutz) an Suchmaschine und Herstellerseiten, keine Projekt- oder Personendaten. Bevorzugt sind Herstellerseiten (primär). Aggregatoren (OpenRouter, Preisportale, Blogs) sind nur als Hinweis genutzt und im Text als „sekundär“ markiert; Zahlen aus ihnen stehen **nicht** in der Tabelle. Alle Preise in US-Dollar je 1 Mio. Token (MTok), Standardtarif, Kontext kurz, ohne Batch- oder Cache-Rabatt. Die Herstellerseiten tragen meist kein Veröffentlichungsdatum; deshalb gilt der Abrufstand 17.11.2026. Preise ändern sich (siehe Gemini, Abschnitt 3).

## 1. Kurzfazit

1. **Empfehlung: 4 Modelle in der ersten Baseline**, je eines pro Anbieter, jeweils die Mittelklasse („Arbeitspferd“), nicht das teuerste Modell:
   - OpenAI **`gpt-6.1-terra`** (der Vorschlag von Emin, siehe Punkt 2)
   - Anthropic **`claude-sonnet-5-5`**
   - Google **`gemini-4-hydrogen`**
   - Mistral **`mistral-large-4`** (europäischer Anbieter, EU-Hosting laut Hilfeseite Standard)
2. **„Terra“ gibt es tatsächlich**, es ist aber kein einzelnes Modell, sondern eine Preis- und Leistungsstufe in der OpenAI-Modellfamilie (Astra, Sol, Terra, Luna). Aktuell ist `gpt-6.1-terra` (1 $ / 5 $ je MTok). Älter und noch gelistet ist `gpt-5.6-terra` (2 $ / 12 $). Belege in Abschnitt 2.
3. **DeepSeek nicht in die Kern-Baseline, aber als optionales fünftes Modell prüfenswert** (Stand 24.11., Abschnitt 5a): Laut Datenschutzerklärung von DeepSeek werden Daten in der Volksrepublik China verarbeitet und gespeichert, deshalb nicht für echte Rechnungsdaten. Die Herstellerseite war am 24.11. abrufbar: `deepseek-flash` (aktuell V4.1-Flash-1017) kostet 0,30 / 1,20 $ je MTok zu Spitzenzeiten und halb so viel außerhalb. Niklas Hall nannte am 24.11. das neue DeepSeek-Modell ausdrücklich als Testkandidat auf der Plattform. Mit fiktiven Testdaten (E-02) wäre ein Test möglich; die Frage an die Betreuer zu Falldaten in externen KI-Diensten (03.11.) bleibt offen.
4. **Kosten sind kein Hindernis**: Bei den Annahmen aus Abschnitt 5 kostet ein Evaluationsdurchlauf je Modell wenige bis rund 20 US-Dollar (Rechnung dort, Annahmen von uns, nicht gemessen). Die 4 Modelle sind eher durch die Laufzeit der Testläufe begrenzt als durch die Preise.
5. **Nicht belegbar** (offen, Abschnitt 6): Latenz in Sekunden (keine belastbare Herstellerangabe), Qualität bei unserer Aufgabe (nur durch unsere Evaluation), Anthropic-Standardaufbewahrung und EU-Inferenz, Mistral-Large-4-Kontextlänge und Funktionsaufrufe.

## 2. Gibt es „Terra“ wirklich? (Prüfung der Aussage von Emin)

| Frage | Befund | Quelle (primär) |
|---|---|---|
| Existiert ein OpenAI-Modell „Terra“? | **Ja.** In der OpenAI-Preisliste stehen `gpt-6.1-terra` (1,00 $ Eingabe, 0,05 $ gecachte Eingabe, 5,00 $ Ausgabe je MTok) und `gpt-5.6-terra` (2,00 $ / 0,20 $ / 12,00 $) | OpenAI, API-Preise, https://developers.openai.com/api/docs/pricing.md (abgerufen 17.11.2026) |
| Wie beschreibt OpenAI es? | „Fast, efficient model for visual reasoning, precise computer use, and clear writing“; Kontext 1,05 Mio. Token, max. Ausgabe 128 K, Funktionsaufrufe (Functions) unterstützt, Wissensstand 01.06.2026 | OpenAI, Modellübersicht, https://developers.openai.com/api/docs/models (17.11.2026) |
| Ist es für „agentische Aufgaben“ gedacht, wie Emin sagte? | **Teilweise bestätigt.** OpenAI nennt „precise computer use“ und Funktionsaufrufe. Das Wort „agentisch“ steht in der OpenAI-Beschreibung von Terra nicht; für das Sol-Modell steht dort „coding, and agents at scale“. Die Einordnung „Terra für Agenten“ stammt aus Drittseiten (Aggregatoren, sekundär) | Modellübersicht (s. o.); Drittseiten z. B. https://openrouter.ai/openai/gpt-6.1-terra (sekundär, nicht für Zahlen verwendet) |
| Bedeutung der Namen (Astra, Sol, Terra, Luna)? | Die OpenAI-Seite **definiert die Namen nicht**. Nach den Preisen ist Astra am teuersten, Luna am billigsten, Sol und Terra liegen dazwischen (Schlussfolgerung aus den Preisen, nicht von OpenAI erklärt) | OpenAI, API-Preise (s. o.) |
| Ist Terra per API verfügbar? | Ja, in der Preisliste als API-Modell gelistet; auch im EU-Datenresidenz-Programm (Standard, Flex, Batch) | OpenAI, Data residency, https://developers.openai.com/api/docs/guides/data-residency (17.11.2026) |
| Unterstützt Terra strukturierte Ausgabe (JSON-Schema)? | **Offen.** Die Seite zu Structured Outputs nennt „latest models“ und führt Terra nicht auf; sie bestätigt nicht ausdrücklich, dass jedes gpt-6.x-Modell `json_schema` kann. Bei der EU-Seite steht „Structured Outputs (excluding schema)“ als unterstütztes Merkmal | https://developers.openai.com/api/docs/guides/structured-outputs (17.11.2026); Data residency (s. o.) |

**Schlussfolgerung:** Emins Aussage stimmt in der Sache (es gibt Terra und es ist per API nutzbar), aber mit zwei Einschränkungen: (a) „Terra“ ist eine Stufe, die Modell-ID mit Versionsnummer muss festgelegt werden (`gpt-6.1-terra` als aktuelle Version, laut Preisliste); (b) die Eignung für agentische Aufgaben stützt sich bei OpenAI selbst nur auf „computer use“ und Funktionsaufrufe, den Rest müssen wir in der Evaluation zeigen. Bei der Anbindung (Emin) vorher prüfen, ob Terra in unserer Anbindung (SRW) und mit dem Tool-Aufruf des Prüfdienstes funktioniert (offen).

## 3. Vergleichstabelle

Legende: **✓** = in der angegebenen Quelle belegt · **offen** = nicht belegt oder nicht abrufbar · Preise in US-Dollar je 1 Mio. Token (Eingabe / Ausgabe), Standardtarif, kurzer Kontext.

| Kriterium | OpenAI `gpt-6.1-terra` | Anthropic `claude-sonnet-5-5` | Google `gemini-4-hydrogen` | Mistral `mistral-large-4` |
|---|---|---|---|---|
| **Preis je MTok (Eingabe / Ausgabe)** | 1,00 / 5,00 ✓ (gecachte Eingabe 0,05) [1] | 2,00 / 10,00 ✓ (Cache-Lesen 5 % des Eingabepreises) [3] | 1,50 / 7,50 ✓ [5] | 0,70 / 2,10 ✓ (zweiter Eingabepreis 0,07, vermutlich gecacht: Seite erklärt es nicht) [7] |
| **Kontextlänge** | 1,05 Mio. Token, max. Ausgabe 128 K ✓ [2] | 1 Mio. Token, max. Ausgabe 128 K ✓ [3] | 1 Mio. Token ✓ [5] | **offen** (Seite nennt keinen Wert) [7] |
| **Tool-Aufruf (Function Calling)** | ✓ „Functions“ [2] | ✓ „All current models support … tool use“ [3] | ✓ Funktionsaufrufe kombinierbar mit strukturierter Ausgabe, Status „Preview“ [6] | **offen** für Large 4 (Seite listet die Funktion, nicht je Modell erkennbar); für Mistral Medium 3.5 ✓ [8] |
| **Strukturierte Ausgabe (JSON-Schema)** | **offen** für Terra (Seite bestätigt nicht jedes gpt-6.x-Modell) [4] | ✓ für `claude-sonnet-5-5` (Modellliste der Seite), mit Einschränkungen bei Schemas (keine rekursiven Schemas, keine Zahlen- und Längenbeschränkungen) [9] | ✓ nur Gemini 4 und 3, „such as“-Liste inkl. `gemini-4-hydrogen` [6] | **offen** für Large 4; Medium 3.5: Structured Outputs ✓ [8] |
| **Latenz** | **offen** (keine Herstellerzahl). Beschreibung „fast, efficient“ [2] | Herstellervergleich: „Fast“ (Sonnet 5.5); Haiku 5.5 „Fastest“, Opus 5.5 „Moderate“; keine Sekundenwerte [3] | **offen** | **offen** |
| **Datenschutz (Training, Aufbewahrung)** | ✓ API-Daten werden seit 01.03.2023 nicht zum Training genutzt (außer Opt-in); Missbrauchs-Logs bis zu 30 Tage; Zero Data Retention nur nach Freigabe [10] | Teils ✓: Aufbewahrung von Inhalten ist laut Doku „standardmäßig nicht“ vorgesehen im Rahmen der dort beschriebenen Vereinbarungen (Zero Data Retention); Standardbedingungen der kommerziellen API **nicht abschließend geprüft** (siehe offene Punkte) [11] | ✓ Bezahlstufe: „Not used to improve products“ (kostenlose Stufe: Daten werden zur Produktverbesserung genutzt) [5] | **offen** zu Training und Aufbewahrung (Hilfeseite nennt beides nicht) [12] |
| **EU-Hosting / Datenresidenz** | ✓ Region Europa (EWR + Schweiz) über `eu.api.openai.com`, Speicherung **und** Verarbeitung in der Region; Terra gelistet; Aufpreis 10 %; Einschränkung: Projektregion nicht änderbar, Chat Completions ohne `store=true` [13] | ✗ auf der Anthropic-eigenen API nur `us` und `global` wählbar, **keine EU-Option**; bei Amazon Bedrock und Google-verwaltet bestimmt die Endpunkt-Region den Ort (EU-Verfügbarkeit nicht geprüft) [14] | Nur über Vertex AI: laut Google Verarbeitung in der gewählten Region/Multi-Region (EU-Regionen z. B. Belgien, Niederlande, Frankfurt). Globale Endpunkte ohne Garantie. Welche Gemini-4-Modelle in welcher EU-Region laufen: **offen** [15] | ✓ „By default, your data is hosted in the European Union“; US-Endpunkt nur wenn ausdrücklich gewählt; einzelne Funktionen können Daten vorübergehend außerhalb der EU übertragen (Unterauftragnehmer im Trust Center) [12] |
| **Verfügbarkeit per API** | ✓ [1][2] | ✓ Claude API, Amazon Bedrock, Google Cloud, Microsoft Foundry [3] | ✓ Gemini API und Vertex AI [5][15] | ✓ `mistral-large-4` in der Modellliste mit API-ID; Lizenz: Open-Weight (Mistral Ecosystem Open Weight License) [7] |
| **Stolperstein** | Ältere Terra-Version `gpt-5.6-terra` 2 / 12 $ bleibt gelistet, ID genau festlegen [1] | Auf der Anthropic-API keine EU-Verarbeitung; Alternative über Cloud-Anbieter prüfen | **Preisänderung:** `gemini-4-carbon` und `-argon` verdoppeln den Preis am 01.12.2026; Flash-Modelle am 01.01.2027. Hydrogen nennt keine Änderung auf der Seite [5] | Der Vorgänger Medium 3.5 ist laut Modellkarte seit 31.10.2026 „deprecated“, Ersatz: Large 4 [8] |

**Quellen** (alle abgerufen am 17.11.2026; „Hersteller“ = Seite des Anbieters selbst):
1. OpenAI, API-Preise (Hersteller): https://developers.openai.com/api/docs/pricing.md
2. OpenAI, Modellübersicht (Hersteller): https://developers.openai.com/api/docs/models
3. Anthropic, Models overview (Hersteller): https://platform.claude.com/docs/en/about-claude/models/overview (Weiterleitung auf `/docs/en/models/overview`)
4. OpenAI, Structured Outputs (Hersteller): https://developers.openai.com/api/docs/guides/structured-outputs
5. Google, Gemini API Preise (Hersteller), Weiterleitung von https://ai.google.dev/gemini-api/docs/pricing nach https://aistudio.google.com/docs/pricing
6. Google, Structured Output (Hersteller), https://aistudio.google.com/docs/structured-output
7. Mistral, Modellvergleich (Hersteller): https://docs.mistral.ai/getting-started/models/compare; Mistral, Preise (Hersteller): https://mistral.ai/pricing (nennt nur „Mistral Large“ mit 0,5 / 1,5 $, ohne Versionsangabe; ich verwende den Wert der Modellvergleichsseite für `mistral-large-4`: **die beiden Seiten widersprechen sich**, offen, welcher Wert gilt)
8. Mistral, Modellkarte Medium 3.5 (Hersteller): https://docs.mistral.ai/models/model-cards/mistral-medium-3-5-26-04
9. Anthropic, Structured outputs (Hersteller): https://platform.claude.com/docs/en/build-with-claude/structured-outputs
10. OpenAI, Your data (Hersteller): https://developers.openai.com/api/docs/guides/your-data
11. Anthropic, API and data retention (Hersteller): https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
12. Mistral, Hilfecenter „Where do you store my data…“, Stand der Seite 12.08.2026 (Hersteller): https://help.mistral.ai/en/articles/347629-where-do-you-store-my-data-and-are-you-compliant-with-gdpr
13. OpenAI, Data residency (Hersteller): https://developers.openai.com/api/docs/guides/data-residency
14. Anthropic, Data residency (Hersteller): https://platform.claude.com/docs/en/manage-claude/data-residency
15. Google Cloud, Vertex AI Data residency (Hersteller; über Suchtreffer, Seite selbst nicht direkt abgerufen): https://cloud.google.com/vertex-ai/generative-ai/docs/learn/data-residency

## 4. Weitere Modelle, die ich geprüft und nicht in die Baseline aufgenommen habe

| Modell | Preis (Quelle) | Warum nicht in der Baseline |
|---|---|---|
| OpenAI `gpt-6.2-sol` | 2 / 10 $ [1] | Gleiche Anbieter-Linie wie Terra; als zweites OpenAI-Modell nur sinnvoll, wenn Terra nicht reicht („Obergrenze“) |
| Anthropic `claude-haiku-5-5` | „From 0,10 / 0,50 $“ (Seite erklärt „From“ nicht) [3] | Schnell und billig, aber der Preis ist unklar und es ist ein Kleinmodell; als Billig-Referenz denkbar. Offen: was „From“ bedeutet |
| Anthropic `claude-opus-5-5` | 4 / 20 $ [3] | Teurer und langsamer („Moderate“); nur als Obergrenze |
| Google `gemini-3.8-flash` | 0,75 / 3,75 $ bis 31.12.2026, danach 1,50 / 7,50 $ [5] | Preis ändert sich; Hydrogen kostet heute schon so viel |
| DeepSeek `deepseek-flash` / `deepseek-v4-pro` | **Stand 24.11.:** `deepseek-flash` 0,30 / 1,20 $ je MTok (Spitzenzeit), 0,15 / 0,60 $ außerhalb; `deepseek-v4-pro` 1,32 / 3,96 $ bzw. 0,66 / 1,98 $; Details und Quellen in Abschnitt 5a [16]. (Am 17.11. waren keine Preise abrufbar, die Aggregatoren-Zahlen sind weiterhin nicht übernommen.) | Datenschutz: „we directly collect, process and store your Personal Data in People's Republic of China“ (Datenschutzerklärung, Stand 10.02.2026, https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html). Für Rechnungen mit Bankdaten und Lieferantendaten ungeeignet. Für Fall 08 sind es fiktive Testdaten (Voßkamp), trotzdem passt es nicht zum Ziel „Datenschutz und EU-Hosting“ |
| Mistral `mistral-medium-3-5` | Preis nicht auf der Modellkarte [8] | Laut Modellkarte seit 31.10.2026 „deprecated“, Ersatz Large 4 |
| Open-Weight-Modelle (z. B. GLM 5.3, Ministral) | GLM 5.3: 1,4 / 4,4 $ laut Mistral-Seite [7] | Eigenes Hosting wäre ein eigenes Projekt; als Ausblick (Datenschutz durch Selbsthosting) nennen |

## 5. Empfehlung für die erste Baseline

**Anzahl: 4 Modelle** (Terra, Sonnet 5.5, Gemini 4 Hydrogen, Mistral Large 4).

**Begründung**
- *Vier Anbieter statt zwei bis drei* entsprechen Emins Vorschlag und zeigen, ob die Wahl des Anbieters überhaupt eine Rolle spielt (Evaluationsfrage „wann hilft die KI, wann nicht“, Feedback Trost 17.11.).
- *Mittelklasse je Anbieter*: Die Aufgabe ist eng (Befunde des Prüfdienstes verstehen, nachschlagen, begründen), die Werte kommen aus den Regeln (E-14). Ein Spitzenmodell würde Kosten verursachen, ohne dass sich ein Nutzen nachweisen lässt. Das gilt nur als Hypothese; die Evaluation soll es zeigen.
- *Datenschutz*: Zwei Anbieter lassen sich laut Herstellerseiten auf EU-Verarbeitung festlegen (OpenAI mit EU-Region, Mistral Standard), Google über Vertex AI. Anthropic bietet auf der eigenen API nur `us` und `global`. Für die Baseline mit fiktiven Testdaten ist das kein Ausschluss, für einen Echtbetrieb beim Kunden wäre es relevant.
- *Mistral als europäisches Modell*: erfüllt die von Emin vorgeschlagene EU-Variante. Offen bleiben Kontext und Tool-Aufruf von Large 4 (Abschnitt 6).

**Kostenabschätzung (Rechenweg, Annahmen von uns, nicht gemessen)**

Kosten je Prüfung = (Eingabe-Token × Eingabepreis + Ausgabe-Token × Ausgabepreis) / 1.000.000.
Annahme je Rechnung: 20.000 Eingabe-Token (Prompt, Befunde, nachgeschlagene Daten) und 2.000 Ausgabe-Token. Emin nannte am 15.11. „6 Anfragen für 0,01 €“ je Lauf (Katalog Abschnitt 10, nicht systematisch erfasst): Die Annahme ist also vermutlich zu hoch. Testumfang: 100 Testfälle × 3 Wiederholungen = 300 Läufe je Modell (Annahme; Nicolas legt die Testfälle fest).

| Modell | Eingabe 20.000 × Preis | Ausgabe 2.000 × Preis | je Prüfung | 300 Läufe |
|---|---|---|---|---|
| gpt-6.1-terra | 0,02 $ | 0,010 $ | 0,030 $ | 9,00 $ |
| claude-sonnet-5-5 | 0,04 $ | 0,020 $ | 0,060 $ | 18,00 $ |
| gemini-4-hydrogen | 0,03 $ | 0,015 $ | 0,045 $ | 13,50 $ |
| mistral-large-4 | 0,014 $ | 0,0042 $ | 0,0182 $ | 5,46 $ |
| **Summe 4 Modelle** | | | | **45,96 $** (rund 46 $) |

Ein fünftes Referenzmodell (z. B. claude-opus-5-5, 0,12 $ je Prüfung, 36 $) würde die Summe fast verdoppeln. Nicht berücksichtigt: Bilder (Seitenbilder bei Scans), Denkaufwand („reasoning“) der Modelle, der als Ausgabe-Token zählt, Batch-Rabatt (laut Anbietern 50 %), Cache-Rabatt, 10 % Aufpreis bei OpenAI-EU-Region, Wechselkurs. Die Kosten je Fall sollen laut Katalog Abschnitt 10 im Programm erfasst werden; mit den echten Werten wird diese Tabelle ersetzt.

**Vorgehen (Vorschlag):** (1) Alle vier Modelle auf denselben Testfällen mit gleichem Prompt und Temperatur 0 laufen lassen (Agent-Konfiguration heute `temperature: 0`, `rechnungspruefer.yaml`). (2) Qualität (Treffer, Fehlalarme), Kosten je Fall und Zeit je Fall erfassen (Nicolas’ Kennzahlen). (3) Nach V1 auf 1 bis 2 Modelle reduzieren, ein Modell als Standard für die Doku nennen.

## 5a. Ergänzung 24.11.2026: DeepSeek und Hinweise von Niklas Hall (Projekttag)

**Anlass:** Am Projekttag 24.11. sagte Niklas Hall (laut Transkriptauszug, Protokoll `docs/protokolle/2026-11-24_projekttag_teamcall.docx`): Das neue DeepSeek-Modell könne man auf der Plattform testen; die Modelle machten weniger Unterschied als viel Testen und A/B-Tests; in der Praxis werde so lange getestet, bis es mit einem günstigen Modell funktioniert. Mit „Gema“ und „Muse“ sind sehr wahrscheinlich die auf der Plattform laufenden Modelle gemeint: Im SRW-Cockpit (Screenshot Betül, 24.11.) stehen im Lauf vom 17.11. `RedHatAI/gemma-4-26B-A4B-it-FP8-Dynamic` und `RedHatAI/Muse-Glimmer-30B-FP8-block` (offene Modelle, Zuordnung zu Halls Aussage nicht bestätigt). Meine frühere Vermutung (Gemini und Mistral) war damit falsch.

**DeepSeek, Herstellerseiten (abgerufen 24.11.2026):**

| Modell-ID (Modellstand) | Eingabe, Cache-Treffer | Eingabe, Cache-Fehlgriff | Ausgabe | Kontext / max. Ausgabe | Funktionen |
|---|---|---|---|---|---|
| `deepseek-flash` (DeepSeek-V4.1-Flash-1017) | 0,006 $ Spitze / 0,003 $ außerhalb | 0,30 $ Spitze / 0,15 $ außerhalb | 1,20 $ Spitze / 0,60 $ außerhalb | 1 Mio. / 384 K | Tool-Aufrufe ✓, JSON-Ausgabe ✓, Bilder ✓ |
| `deepseek-v4-pro` (DeepSeek-V4-Pro-0813) | 0,044 $ / 0,022 $ | 1,32 $ / 0,66 $ | 3,96 $ / 1,98 $ | 1 Mio. / 384 K | Tool-Aufrufe ✓, JSON-Ausgabe ✓, Bilder nicht unterstützt |

- Spitzenzeit laut Hersteller: 01:00–04:00 und 06:00–10:00 UTC, Montag bis Freitag (ohne chinesische Feiertage), sonst Außerspitze mit halbem Preis [16].
- Preise können laut Hersteller jederzeit angepasst werden; Preise änderten sich laut Änderungsprotokoll am 16.08. und 10.09.2026 [17]. Zahlen aus Nachrichtenseiten und Blogs weichen voneinander ab und sind nicht übernommen.
- **Datenverarbeitung:** Die abgerufenen Seiten (Preise, Änderungsprotokoll) nennen keinen Verarbeitungsort. Maßgeblich bleibt die Datenschutzerklärung (Stand 10.02.2026, siehe Abschnitt 4: Verarbeitung in der Volksrepublik China). Die Änderung vom 13.11.2026 erwähnt eine Sicherheitsprüfung von Ein- und Ausgaben (Ort nicht genannt) [17].
- Die Modell-IDs ändern sich laufend (Änderungsprotokoll 10.09., 17.10.2026); für die Doku den genauen Modellstand und das Abrufdatum festhalten.

**Kosten mit denselben Annahmen wie Abschnitt 5** (20.000 Eingabe-Token, 2.000 Ausgabe-Token je Prüfung, 300 Läufe; Eingabe vollständig als Cache-Fehlgriff gerechnet, Annahmen von uns, nicht gemessen):

| Modell | Eingabe 20.000 × Preis | Ausgabe 2.000 × Preis | je Prüfung | 300 Läufe |
|---|---|---|---|---|
| deepseek-flash, Spitzenzeit | 0,0060 $ | 0,0024 $ | 0,0084 $ | 2,52 $ |
| deepseek-flash, außerhalb | 0,0030 $ | 0,0012 $ | 0,0042 $ | 1,26 $ |
| deepseek-v4-pro, Spitzenzeit | 0,0264 $ | 0,00792 $ | 0,03432 $ | 10,30 $ (10,296) |
| deepseek-v4-pro, außerhalb | 0,0132 $ | 0,00396 $ | 0,01716 $ | 5,15 $ (5,148) |

Rechenweg: Eingabe = 20.000 × Preis / 1.000.000; Ausgabe = 2.000 × Preis / 1.000.000. Beispiel flash/Spitze: 20.000 × 0,30 / 1.000.000 = 0,006 $; 2.000 × 1,20 / 1.000.000 = 0,0024 $; Summe 0,0084 $; × 300 = 2,52 $.

**Einordnung (Vorschlag, im Team zu entscheiden):**
1. Die vier Modelle aus Abschnitt 1 bleiben die Kern-Baseline.
2. `deepseek-flash` als **optionales fünftes Modell** nur mit den fiktiven Testdaten und als „günstiges Modell“-Referenz, weil Hall genau diese Fragestellung (Mehrwert des teuren Modells gegenüber einem günstigen) nannte und es Trosts Frage nach dem Mehrwert der KI stützt. Vorher klären: Dürfen auch fiktive Falldaten an diesen Dienst (Frage an die Betreuer, offen seit 03.11.), und welche Rolle die Plattform bei der Anbindung spielt (Hall: DeepSeek läuft dort).
3. **Testmatrix nach Hall** (Vorschlag): Achse 1 Jobgröße (noch zu definieren, z. B. Rechnungen je Vorgang), Achse 2 Modell; je Zelle 20 bis 30 Läufe. Bei 5 Modellen und beispielsweise 3 Jobgrößen wären das 5 × 3 × 20 = 300 bis 5 × 3 × 30 = 450 Läufe insgesamt, also 60 bis 90 Läufe je Modell. Abschnitt 5 rechnet mit 300 Läufen je Modell; mit denselben Annahmen wären die Kosten je Modell bei 90 Läufen höchstens 30 % (90 / 300) der dortigen Werte, die Summe der vier Kern-Modelle also höchstens 0,3 × 45,96 $ = 13,79 $ (zuzüglich DeepSeek). Die Jobgröße, die Zahl der Läufe und die Zuständigkeit (Evaluation: Nicolas) müssen im Team festgelegt werden; im Termin wurde das nicht besprochen.

## 6. Offene Punkte (nicht belegbar oder zu klären)

| Nr. | Offen | Wie klären |
|---|---|---|
| 1 | **Latenz** in Sekunden je Modell: keine Herstellerangabe. Sekundäre Benchmarks nennen die neuen Modelle nicht (Suche 17.11.2026; Artificial Analysis liefert nur die Methodik) | selbst messen (Zeit je Fall im Export) |
| 2 | **Qualität bei Fall 08** | nur durch unsere Evaluation (Nicolas) |
| 3 | Terra: strukturierte Ausgabe (`json_schema`) | Test beim Anbinden (Emin) oder OpenAI-Modellseite zu `gpt-6.1-terra` |
| 4 | Mistral Large 4: Kontextlänge, Funktionsaufrufe, strukturierte Ausgabe | Modellseite im Mistral-Studio prüfen; Medium 3.5 ist belegt, aber veraltet |
| 5 | **Widerspruch Mistral-Preis:** `mistral.ai/pricing` nennt „Mistral Large“ mit 0,5 / 1,5 $, die Modellvergleichsseite `mistral-large-4` mit 0,7 / 2,1 $ | Preis im Mistral-Konto prüfen; in der Tabelle steht der Wert der Modellvergleichsseite |
| 6 | Anthropic: Standard-Aufbewahrung der API-Inhalte und EU-Region über Amazon Bedrock oder Google Cloud | Anthropic-Richtlinie „commercial data retention“ (https://privacy.claude.com/en/articles/7996866) und Bedrock-Dokumentation lesen |
| 7 | Google: Datenresidenz je Gemini-4-Modell und EU-Region (Vertex AI), Preisänderung Hydrogen | Vertex-AI-Modelltabelle prüfen |
| 8 | Mistral: Aufbewahrung und Training bei API-Daten | Mistral Trust Center und DPA lesen |
| 9 | DeepSeek: Preise jetzt belegt (Abschnitt 5a); offen: Verarbeitungsort laut aktueller Herstellerangabe (nur Datenschutzerklärung 10.02.2026 belegt China), Zulässigkeit für fiktive Falldaten | Betreuer fragen (03.11.-Frage); Datenschutzerklärung erneut lesen, falls aufgenommen |
| 13 | Sind die Plattform-Modelle gemma-4-26B-A4B-it und Muse-Glimmer-30B (Cockpit 24.11.) die von Hall genannten? Welche Preise oder Kosten gelten dafür (das Cockpit zeigt „Kosten unbekannt“, keine Preisliste)? Eignung für unsere Aufgabe (Tool-Aufrufe, Qualität) | bei Niklas Hall nachfragen; Modelle in die Testmatrix aufnehmen, wenn das Team zustimmt |
| 10 | OpenAI: Zero Data Retention und EU-Region benötigen eine Freigabe bzw. ein eigenes Projekt (Region nicht änderbar) | nur für Echtbetrieb relevant |
| 11 | Ob die Anbindung über SRW alle vier Anbieter unterstützt | Emin |
| 12 | „Haiku 5.5: From 0,10 $“: Bedeutung | Anthropic-Preisseite (https://platform.claude.com/docs/en/about-claude/pricing) |

**Quellen Ergänzung 24.11.2026** (Hersteller, abgerufen 24.11.2026):
16. DeepSeek, Models & Pricing: https://api-docs.deepseek.com/quick_start/pricing.md
17. DeepSeek, Change Log: https://api-docs.deepseek.com/updates/ (Einträge 13.08., 10.09., 17.10., 13.11.2026)

## 7. Hinweis zur Aktualität

Die Modellwelt ändert sich im Wochenrhythmus (Beispiele in den Quellen: OpenAI listet GPT-6, 6.1 und 6.2 nebeneinander, Mistral Medium 3.5 ist seit 31.10.2026 veraltet, Google verdoppelt Preise am 01.12.2026). Vor dem Lauf der Evaluation Modell-IDs und Preise noch einmal prüfen und in der Doku die verwendete **exakte Modell-ID und das Abrufdatum** festhalten.
