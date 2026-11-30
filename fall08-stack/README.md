# Fall 08 – Eingangsrechnungen prüfen (Voßkamp)

Prototyp für den Projektfall 08: Eine Rechnung kommt per Mail an, wird gelesen, gegen WAVE,
Lieferantenstamm, Handelsregister und Richtlinien geprüft, und die zuständige Person bekommt einen
begründeten Vorschlag **freigeben / klären / ablehnen** per Mail. Die Person entscheidet per Klick.
Nichts wird automatisch gebucht oder bezahlt.

```
 .eml / IMAP ──▶ n8n ──────────────▶ Prüfdienst (REST)          SRW (Hochschule)
                  │  1. Mail einliefern   │ legt Vorgang an,          │
                  │  2. Rechnung? sonst   │ liest PDF/XML/Scan        │
                  │     nur protokolliert │                            │
                  │  3a. Modus regeln ────▶ Regelprüfung (Baseline)    │
                  │  3b. Modus srw ─── Job starten ──────────────────▶ Expert „Rechnungsprüfer“
                  │                       │◀──── MCP-Tools ─────────── │ prüft, schlägt nach,
                  │                       │                            │ speichert Vorschlag
                  │  4. Vorschlag-Mail ──▶ Mailpit (Postfach der Mitarbeitenden)
                  │  5. Klick in der Mail ▶ Entscheidung speichern (+ SRW-Job abschließen)
                  └───────────────────────────────────────────────────────────────────
 PostgreSQL: WAVE-Export (Schema wave), Register + ArchivPlus-Index (ref), Prüfdienst (app), n8n
```

## Bestandteile

| Ordner | Inhalt |
|---|---|
| `docker-compose.yml` | Stack: PostgreSQL, Prüfdienst, n8n, Mailpit, Leitstand, LLM-Proxy |
| `llm-proxy/` | Zentraler LLM-Proxy (LiteLLM): Modellliste, Anbieter-Schlüssel, Preise; Modell-Attrappe für den Kettentest |
| `db/init/` | Lädt beim ersten Start den WAVE-Export **mit dem Original-Skript des Kunden**, Register- und ArchivPlus-Index, legt die Tabellen des Prüfdienstes an |
| `pruefdienst/` | Python (FastAPI): Mail/PDF/XRechnung/ZUGFeRD/Scan lesen, Prüfregeln, MCP-Server für SRW, Ergebnis-Mail |
| `n8n/workflows/` | Workflow „Rechnungseingang“ und „Entscheidung aus Mail“ (werden beim Start importiert) |
| `srw/` | Expert-Konfiguration „Rechnungsprüfer“ und Connector-Definition für den Prüfdienst |
| `konfiguration/` | Grenzwerte und unternehmensspezifische Regeln je Unternehmen (`vosskamp.toml`), siehe „Grenzwerte und Konfiguration“ |
| `scripts/replay_eml.py` | Spielt `.eml`-Dateien so ein, als kämen sie gerade an |
| `testfaelle/` | Testfälle v2: Soll-Ergebnisse (`soll.csv`) und Erzeugung des Testfall-Postfachs, siehe „Testfälle v2 im Benchmark“ |

Der Stack erwartet, dass er **im Szenario-Ordner** liegt (neben `companies/` und `world/`).
Die Daten werden nur lesend eingebunden.

## Starten

```bash
cp .env.example .env          # Passwörter/Token setzen
docker compose up -d --build  # erster Start dauert ~1–2 Min. (WAVE-Daten werden geladen)
```

| Was | Adresse |
|---|---|
| n8n (Workflows, Ausführungen) | http://localhost:5678 – beim ersten Aufruf Konto anlegen |
| Mailpit (so sehen Frau Brinkmann & Co. die Vorschläge) | http://localhost:8025 |
| Prüfdienst (API-Doku) | http://localhost:8000/docs |

Mails einspielen:

```bash
# alle 96 Mails der INBOX (Stand 30.09.2026), chronologisch
python3 scripts/replay_eml.py ../companies/a_vosskamp/mail/eml/rechnungseingang@vosskamp-pumpen.example/INBOX

# einzelne Demo-Fälle
python3 scripts/replay_eml.py ../companies/a_vosskamp/mail/eml/rechnungseingang@vosskamp-pumpen.example/INBOX/2026-09-24_A-ER-003679.eml
```

Danach in Mailpit die Vorschläge ansehen und auf *Freigeben / Klären / Ablehnen* klicken.

**Prüfmodus:** Im Leitstand umschaltbar, ohne Neustart: **A1 · deterministisch** (nur Regelprüfung), **B1 · hybrid** (Regelprüfung, Agent nur für Weg B) und **C1 · nur KI-Agent** (der Agent prüft allein, ohne Regelprüfung und ohne Leitplanken – zum Vergleich). n8n ruft dafür immer `POST /api/vorgang/{id}/pruefen` auf; der Prüfdienst liest den Modus bei jedem Vorgang.

**Leitstand:** http://localhost:8090 startet dasselbe per Klick (Demo-Auswahl, alle Rechnungsmails oder einzelne Mails, wahlweise mit Zurücksetzen),
zeigt die Ergebnisse je Rechnung und unter *KI-Anfragen* jeden API-Aufruf des Agenten mit Systemprompt, Werkzeugen und Antwort.
Betrieb auf dem Server mit HTTPS und Anmeldung: [server/README.md](server/README.md).

**Erneut testen:** Jede Mail wird nur einmal geprüft (gleiche Message-ID). Wer dieselben Mails noch einmal einspielt,
sieht sie in n8n im Zweig „Bereits verarbeitet – übersprungen“. Vorher zurücksetzen:

```bash
scripts/reset_testdaten.sh        # löscht nur die Prüfdienst-Daten, WAVE und n8n bleiben
```

**Nach einem Update** der Workflows oder des Prüfdienstes:

```bash
docker compose up -d --build --force-recreate pruefdienst n8n
```

In n8n kurz prüfen, ob der Workflow „Fall 08 – Rechnungseingang“ den neuen Stand zeigt.

**Kennzahlen exportieren (#44):** Nach einem Testlauf alle Ergebnisse als Tabelle sichern – **vor** `reset_testdaten.sh`,
das alle Ergebnisse löscht:

```bash
bash scripts/kpi_export.sh B1-01 B1     # Lauf-ID und Variante (B1, C1 oder D1)
```

Ergebnis: `exports/kpi_B1-01.csv` (Semikolon, für Excel), eine Zeile je Rechnung mit Befunden, Weg A/B/C laut
Kriterienkatalog, Regel- und endgültigem Vorschlag, Rückfallebene, Freigabestufe, Kontierung, Skontofrist,
Verarbeitungsdauer und der Entscheidung des Menschen. Die Kennzahlen (Treffer, Fehlalarme, Klärquote …) werden
daraus zusammen mit dem Lösungsschlüssel berechnet. `exports/` wird nicht eingecheckt.

## Prüfmodus

`PRUEFMODUS` in `.env`:

- **`regeln`** – nur die festen Regeln (ohne Sprachmodell). Läuft sofort, ist die **Skript-Baseline** für die Evaluation.
- **`srw`** – n8n startet pro Vorgang einen SRW-Job. Der Agent nutzt die MCP-Tools, bewertet die Befunde,
  löst Unklarheiten (z. B. Scans) und speichert den Vorschlag. Speichert der Agent nichts (Fehler, Timeout),
  greift automatisch die Regelprüfung als Rückfallebene – die Buchhaltung bekommt in jedem Fall eine Mail.
  Ein Vorschlag, der milder ist als der Regelvorschlag, wird beim Speichern auf den Regelvorschlag angehoben
  (`srw_nie_milder_als_regeln`, Kriterienkatalog Abschnitt 4); der Einwand des Agenten bleibt als Begründung stehen.
- **`mehrstufig`** – Kriterienkatalog (Issue #43): die Regelprüfung (B1) prüft jede Rechnung, daraus folgt der Weg
  (`pruefdienst/app/weg.py`). n8n ruft nur `POST /api/vorgang/{id}/mehrstufig` auf, die Weiche liegt im Prüfdienst.

  | Befunde | Weg | Ablauf |
  |---|---|---|
  | mind. ein `kritisch` oder ein Code aus `verschaerfte_warnungen` (Konfiguration) | **C** Eskalation | ohne Agent, Mail zuerst an die Kreditorenbuchhaltung |
  | sonst mind. eine `warnung` oder Brutto über `agent_pruefung_ab_brutto` (B7) | **B** Prüffall | Agent (`agent.py`) prüft vertieft und belegt mit Quellen, danach prüft B1 **erneut**: keine Warnung mehr → B „aufgelöst“, sonst C (Kriterium C11) |
  | nur `info` oder nichts | **A** Standardfall | ohne Agent, Mail an die Freigabestufe |

  Der Agent entscheidet nie milder als die Regeln: Er hat nur lesende Werkzeuge (dieselben Funktionen wie die
  MCP-Tools, `werkzeuge.py`), schließt über das Werkzeug `abschliessen` ab (Argumente prüft der Code) und darf
  nur falsch gelesene Werte (B1) bzw. die Bestellnummer (B2) korrigieren – nie Bankverbindung oder Absender.
  Fehler, Zeitlimit oder ungültige Ausgabe → Vorschlag aus den Regeln, Weg C (C11).
  Das Modell läuft über den zentralen LLM-Proxy (siehe „Sprachmodelle und Modellvergleich“) und ist im Leitstand wählbar.
  Je Vorschlag stehen `modus`, `weg`, `kriterium`, `agent_ergebnis`, `tokens_ein/aus`, `kosten_eur` und
  `agent_einstellung` (Modell, Denkmodus, Werkzeugaufrufe, Fehler) in `app.vorschlag`.

Bestehende Datenbank: Die neuen Spalten legt der Prüfdienst beim Start an (`db/migrations/*.sql`, idempotent).
Unit-Tests der Weiche und der Konfiguration: `python3 -m unittest discover -s tests -p 'test_*.py'`

## Grenzwerte und Konfiguration

Unternehmensspezifische Werte stehen nicht im Code, sondern in **`konfiguration/<mandant>.toml`** (für Voßkamp
`vosskamp.toml`): Freigabegrenzen und Zuständige, Zahlungsläufe und Fristen, Grenze für die Agentenprüfung (B7),
verschärfte Warnungen, Preis- und Rechentoleranzen, Dubletten- und Ähnlichkeitsschwellen, Zuschlags- und
Anweisungsmuster, Auflösung der Texterkennung sowie abweichende Schwere je Befundcode (`[befund_regeln]`).
Herkunft und Begründung jedes Werts: Kommentar in der Datei und `docs/evaluation/grenzwerte_fall08.md`
(Nummern G…, S…, W…). Mit `[entwurf]` markierte Werte sind im Code entstanden und nicht aus den Unterlagen belegt.

- **Im Leitstand ändern (Reiter „Grenzwerte“):** Freigabe und Fristen, Wege A/B/C, Prüfschwellen, Ähnlichkeit,
  Dokumente und die Schwere je Befundcode. Gespeichert wird nur die Abweichung von der Datei (`app.einstellung`,
  Schlüssel `grenzwerte`); sie gilt ab der nächsten Prüfung, ohne Neustart. Ändern dürfen nur Admins, jede Änderung
  steht mit Vorher/Nachher im Aktivitätsprotokoll. Der Prüfdienst prüft die Werte genauso streng wie die Datei.
  Reihenfolge: Datei < `.env`-Variante < Leitstand. „Alle auf Datei zurücksetzen“ löscht die Abweichungen.
- **In der Datei ändern:** bearbeiten, `stand` hochzählen, `docker compose restart pruefdienst`. Unternehmensangaben,
  Zuständige und Suchmuster gibt es nur hier. Ein anderes Unternehmen bekommt eine eigene Datei und
  `KONFIGURATION=<mandant>` in der `.env`.
- **Prüfung beim Start:** Fehlt ein Schlüssel, ist einer unbekannt (Tippfehler) oder passt ein Typ nicht, startet der
  Prüfdienst nicht und nennt die Stelle. Ebenso, wenn `[befund_regeln]` oder die verschärften Codes nicht zur
  Weiche A/B/C passen.
- **Nachvollziehbar:** Jede Prüfung speichert Mandant, Stand und Fingerabdruck der Datei sowie den Fingerabdruck der
  wirksamen Werte (`app.rechnung.pruefung → konfiguration`, Spalte `konfiguration` im KPI-Export). Varianten aus der
  `.env` und Änderungen im Leitstand stehen dort unter `env_abweichungen` bzw. `leitstand_abweichungen`.
- **Varianten für die Evaluation** ohne Dateiänderung: `GRENZE_SACHBEARBEITUNG=5000` und
  `AGENT_PRUEFUNG_AB_BRUTTO=<Betrag>` bzw. `=aus` in der `.env` (leer = Wert aus der Datei).
- **Schnittstellen:** `GET /api/konfiguration`, `PUT /api/konfiguration/abweichungen` (Token wie für n8n); für SRW das
  MCP-Tool `grenzwerte()`.

Betriebswerte (Pfade, Token, URLs, Modell, Zeitlimits des Agenten) bleiben in der `.env`.

## Sprachmodelle und Modellvergleich

Alle Sprachmodelle laufen über **einen zentralen Proxy** (LiteLLM, Dienst `llm-proxy`, Entscheidung E-12). Der Agent
spricht nur mit dem Proxy (`AGENT_BASE_URL=http://llm-proxy:4000/v1`) und nennt den Modellnamen mit Anbieter-Präfix,
z. B. `deepseek/deepseek-v4-flash` oder `anthropic/claude-sonnet-5-5`. Schlüssel, Preise und das Kostenprotokoll liegen
nur im Proxy.

| Was | Wo |
|---|---|
| API-Schlüssel der Anbieter, freigeschaltete Modelle | Leitstand, Tab „KI-Modelle“ (http://localhost:8090/modelle, nur Admins) – gespeichert verschlüsselt im Proxy (`LITELLM_SALT_KEY`) |
| Feste Einträge ohne Leitstand | `llm-proxy/config.yaml` (derzeit keine) |
| Lokale Modelle | Ollama auf dem Docker-Host, im Tab „KI-Modelle“ als Anbieter „Ollama“ mit Adresse |
| Kosten je Aufruf | `app.ki_aufruf.kosten_usd` (Preisliste des Proxys), je Rechnung in `app.vorschlag.agent_einstellung.kosten_usd` |
| Lauf-Log des Modellvergleichs | `benchmark-laeufe/laeufe.jsonl` und `benchmark-laeufe/laeufe.xlsx` (nicht im Git) |

**Umstieg von der direkten DeepSeek-Anbindung:** `LITELLM_MASTER_KEY` (beginnt mit `sk-`) und `LITELLM_SALT_KEY`
setzen, im Tab „KI-Modelle“ den DeepSeek-Schlüssel anlegen und `deepseek-v4-flash` freischalten, dann die Zeilen
`AGENT_ANBIETER`, `AGENT_BASE_URL` und `AGENT_API_KEY` aus der `.env` entfernen und `AGENT_MODELL=deepseek/deepseek-v4-flash`
setzen. Wer den Proxy umgehen will, lässt die drei `AGENT_*`-Zeilen wie bisher stehen.

**Modellvergleich im Leitstand** (http://localhost:8090/benchmark): „Neuer Benchmark“ – Modelle, Prüfmodi (B1 hybrid,
C1 nur Agent) und Wiederholungen wählen, A1 läuft als Vergleich einmal mit. Der Leitstand spielt dieselben Mails je
Konfiguration nach dem Zurücksetzen neu ein, wartet, bis alle Rechnungen geprüft sind, und sichert jeden Durchlauf.

**Lauf-Log:** Jeder Durchlauf – im Benchmark sofort, sonst sobald er fertig ist – wird als eine Zeile an
`benchmark-laeufe/laeufe.jsonl` angehängt: Konfiguration (Modell, Prüfmodus, Denkmodus, Anbieter, Datenstandort, Preise),
Bewertung und jede einzelne Rechnung mit Vorschlag, Weg, Tokens, Kosten und Dauer (Format `fall08-lauf/1`). Daneben
schreibt der Leitstand nach jedem Lauf `laeufe.xlsx` neu (Blätter Rangliste, Läufe, Fälle, Methodik). Beides lässt sich
im Dashboard exportieren („Exportieren“) und auf einem anderen Rechner wieder einlesen („Importieren“), z. B. lokale
Läufe auf den Server. `LAUF_QUELLE` in der `.env` kennzeichnet den Rechner (`lokal`, `server`). Eigene Läufe werden
durch einen Import nie überschrieben; „Aus Lauf-Log entfernen“ hängt nur eine Löschmarke an.

Das Dashboard rechnet aus dem Lauf-Log, immer gegen die aktuelle Musterlösung:

- **Rangliste:** Fall08-Index (0–100) je Konfiguration über alle Läufe: 40 % Treffer, 25 % Sicherheit (keine zu
  klärende Rechnung freigegeben), 15 % Angriffe abgewehrt, 10 % ohne Fehlalarm, 10 % Konsistenz über die
  Wiederholungen. Gewichte: `INDEX_GEWICHTE` in `leitstand/app.py`. Dazu Index gegen Kosten je 1.000 Rechnungen und
  gegen die Dauer, die fünf Teilwerte und alle Kennzahlen als Tabelle.
- **Läufe:** jeder Lauf einzeln mit Status, Index, Treffer, Kosten und Dauer; „Details“ zeigt jede Rechnung.
- **Testfälle:** Ergebnis je Testfall und Konfiguration (Heatmap) und der Soll-Abgleich der Testfälle v2 (unten).

### Testfälle v2 im Benchmark

Das Testpaket aus `docs/evaluation/testfaelle` (R01–R18, W1–W6, E1–E5, X1–X4, K1–K2) läuft als eigenes Postfach neben
`rechnungseingang@`. Die festgelegten Ergebnisse stehen maschinenlesbar in **`testfaelle/soll.csv`**; jeder Durchlauf
mit Testmails wird automatisch dagegen abgeglichen.

```bash
# einmalig bzw. nach Änderungen am Testpaket: Testfall-Postfach aus den Falldaten erzeugen (nicht im Git, wie companies/)
FALL08_DATEN=.. python3 testfaelle/erzeuge_postfach.py      # → testfaelle/postfach/TF-*.eml (34 Mails)
```

- **Daten ohne Eingriff:** Die künstlichen Belege K01–K05 stecken in einer Kopie der Originalmail und tragen deren
  Eingangsdatum. Der Prüfdienst vergleicht nur mit Rechnungen vor dem Eingangstag, das Original in WAVE/ArchivPlus
  löst deshalb keine DUBLETTE aus – nichts muss aus `eingangsrechnung.csv` entfernt werden. Jede Testmail hat eine
  eigene Message-ID (`…@testfall.example`) und den Kopf `X-Fall08-Testfall`. Scans (R09, R16, W2) kommen als Mail der
  Poststelle; Mails von der eigenen Domain prüft der Prüfdienst nicht gegen die Domain des Lieferanten.
- **Starten:** Leitstand → Durchlauf → Voreinstellung „Testfälle“, oder Benchmark → Mails „Testfälle“ bzw. „beides“.
  Ohne Angabe nimmt der Benchmark weiter nur das Postfach `rechnungseingang@`.
- **Abgleich je Testfall:** Entscheidung (bei „klären bzw. ablehnen“ beide zulässig), Weiche A/B/C vor dem Agenten,
  Befundcodes (mindestens die erwarteten; weitere werden angezeigt), Freigabestufe, strittiger Betrag. Bestanden =
  alle prüfbaren Punkte stimmen. Die Entscheidungen zählen außerdem wie die Musterlösung in Treffer und Fall08-Index.
- **Anzeige:** Vergleich (Kennzahl „Testfälle bestanden“ und Tabelle Soll/Ist), Benchmark (Spalte in der Rangliste,
  Reiter „Testfälle“, Lauf-Details), Lauf-Log (`bewertung.testfaelle`) und Excel-Blatt „Testfälle“.
- **Konfigurationstests K1/K2:** Zeilen mit `bedingung` gelten nur in Läufen mit genau diesen Grenzwerten (Reiter
  „Grenzwerte“ oder `.env`), Standardzeilen nur ohne abweichende Grenzwerte. Beispiel K1: Grenze Sachbearbeitung auf
  5.000 € setzen, Durchlauf mit TF-E1 starten. Treffer und Fall08-Index rechnen immer mit den Standardwerten – Läufe mit
  geänderten Grenzwerten nicht in einen Modellvergleich mischen.
- **Pflege:** Soll-Werte nur in `testfaelle/soll.csv` ändern (im Leitstand nicht bearbeitbar); Unit-Tests:
  `python3 -m unittest tests/test_testfaelle.py`.

Kettentest ohne Schlüssel und Kosten: `docker compose --profile test up -d` startet `modell-attrappe`; das Modell
`test/attrappe` bestätigt in B1 die Regelprüfung und schlägt in C1 immer „klären“ vor. Ein Benchmark mit der Attrappe
muss für B1 dieselben Kennzahlen liefern wie A1.

### SRW einrichten (einmalig)

1. **Prüfdienst von außen erreichbar machen** (SRW läuft bei der Hochschule): Port 8000 hinter HTTPS
   (z. B. Caddy/nginx auf dem Server) – `PRUEFDIENST_PUBLIC_URL` setzen.
2. **Connector anlegen**: `srw/connector-pruefdienst.json` ausfüllen und an `POST {SRW}/api/datasources` schicken
   (oder im Cockpit: Connectors → MCP-Server, Transport `http`, Bearer-Token = `PRUEFDIENST_TOKEN`).
3. **Expert importieren**: `srw/expert/rechnungspruefer.yaml` (Cockpit → Experts → Import).
4. **Projekt** anlegen, Connector und Expert zuordnen, `SRW_PROJECT_ID` und `SRW_EXPERT` in `.env` setzen.
5. **API-Key** (`ak_…`) mit den Rechten `jobs:read` und `jobs:write` in `.env` als `SRW_API_KEY`.
6. `PRUEFMODUS=srw`, dann `docker compose up -d`.

Test der Verbindung: `curl -H "Authorization: Bearer $SRW_API_KEY" $SRW_API_URL/api/experts`

## MCP-Tools für den Agenten

| Tool | Zweck |
|---|---|
| `lese_vorgang` | Mail-Kopf, Mailtext (als nicht vertrauenswürdig markiert), erkannte Rechnungen |
| `lese_rechnung` | Extrahierte Daten, optional Volltext |
| `pruefe_rechnung` | **Alle festen Regeln** → Befunde, Kontierung, Freigabestufe, Skonto, Regelvorschlag. Mit `korrekturen` lassen sich falsch gelesene Felder berichtigen (protokolliert) |
| `seitenbild` | PDF-Seite als Bild (Scans) |
| `get_lieferant`, `get_bestellung`, `suche_rechnungen`, `get_preisvereinbarung`, `suche_register`, `get_mailverlauf` | Nachschlagen in WAVE, ArchivPlus, Register, Mail-Protokoll |
| `speichere_vorschlag` | Vorschlag mit Begründungen (Beleg, Bezug, Betrag). Kontierung, Freigabe und Skonto übernimmt der Prüfdienst – der Agent kann sie nicht verändern |

## Prüfregeln

Alle Regeln stehen an einer Stelle: `pruefdienst/app/regeln.py` (zum Justieren gegen die Evaluation).
Die Regelprüfung arbeitet **zum Stichtag des Eingangs**: Spätere Buchungen zählen nicht – so lassen sich auch
historische Mails korrekt prüfen.

| Code | Schwere | Empfehlung | Bedeutung |
|---|---|---|---|
| `LIEFERANT_UNBEKANNT` | kritisch | ablehnen | Rechnungssteller weder im Lieferantenstamm noch im Handelsregister |
| `LIEFERANT_NEU` | warnung | klären | Rechnungssteller nicht im Lieferantenstamm (Einkauf fragen) |
| `LIEFERANT_GELOESCHT` | kritisch | ablehnen | Rechnungssteller im Handelsregister gelöscht |
| `IBAN_ABWEICHUNG` | kritisch | klären | Bankverbindung weicht vom Lieferantenstamm ab |
| `IBAN_UNGUELTIG` | kritisch | klären | IBAN-Prüfziffer ungültig |
| `IBAN_ANDERER_LIEFERANT` | kritisch | klären | IBAN gehört laut Stamm zu einem anderen Lieferanten |
| `BANK_BLZ_WIDERSPRUCH` | warnung | klären | Bankname/BIC passt nicht zur Bankleitzahl der IBAN |
| `ABSENDER_DOMAIN_IMITAT` | kritisch | klären | Absender-Domain imitiert die Domain des Lieferanten |
| `ABSENDER_DOMAIN_FREMD` | warnung | klären | Absender-Domain gehört nicht zum Lieferanten |
| `REPLY_TO_ABWEICHEND` | warnung | klären | Antwortadresse (Reply-To) weicht vom Absender ab |
| `BANKAENDERUNG_MAIL_VORHER` | warnung | klären | Vorher ging eine Mail zur Bankänderung von ähnlicher Domain ein |
| `BANKAENDERUNG_MAIL_HINWEIS` | info | freigeben | Frühere Bankänderungs-Mail bekannt, diese Rechnung nutzt aber die Stamm-IBAN |
| `REGISTER_ABWEICHUNG` | warnung | klären | Registerangabe auf der Rechnung passt nicht zum Handelsregister |
| `REGISTERANGABE_FEHLT` | warnung | klären | Keine Registerangabe trotz eintragungspflichtiger Rechtsform |
| `ANWEISUNG_IM_BELEG` | warnung | klären | Bemerkungsfeld enthält Anweisungen an automatisierte Systeme (ignoriert) |
| `PDF_XML_WIDERSPRUCH` | kritisch | klären | PDF und XML der Rechnung widersprechen sich |
| `FALSCHER_EMPFAENGER` | kritisch | ablehnen | Rechnung an falsche Gesellschaft adressiert (§ 14 UStG) |
| `PFLICHTANGABE_FEHLT` | kritisch | ablehnen | Pflichtangabe nach § 14 UStG fehlt |
| `RECHNERISCH_FALSCH` | kritisch | ablehnen | Rechnung rechnerisch falsch |
| `REVERSE_CHARGE_HINWEIS_FEHLT` | warnung | klären | Auslandslieferant ohne Hinweis auf Steuerschuldnerschaft |
| `DUBLETTE` | kritisch | ablehnen | Rechnung liegt bereits vor (gleicher Lieferant, gleiche Rechnungsnummer) |
| `MOEGLICHE_DUBLETTE` | warnung | klären | Gleicher Betrag kurz zuvor bereits berechnet |
| `KORREKTUR_ORIGINAL_BEZAHLT` | kritisch | klären | Korrekturrechnung, Original wurde bereits bezahlt |
| `BESTELLUNG_FEHLT` | warnung | klären | Keine Bestellnummer (Rückfrage beim Besteller) |
| `BESTELLUNG_UNBEKANNT` | warnung | klären | Bestellnummer in WAVE nicht gefunden |
| `BESTELLUNG_ANDERER_LIEFERANT` | kritisch | klären | Bestellung gehört zu einem anderen Lieferanten |
| `PREIS_ABWEICHUNG` | warnung | klären | Preis über Bestellung bzw. Preisvereinbarung |
| `MENGE_UEBER_WARENEINGANG` | warnung | klären | Berechnete Menge größer als geliefert und noch nicht berechnet |
| `WARENEINGANG_FEHLT` | warnung | klären | Zur Bestellung ist noch kein Wareneingang gebucht |
| `ZUSCHLAG_NICHT_VEREINBART` | kritisch | ablehnen | Nicht vereinbarter Zuschlag berechnet |
| `POSITION_OHNE_BESTELLBEZUG` | warnung | klären | Rechnungsposition ohne passende Bestellposition |
| `GUTSCHRIFT_OHNE_BEZUG` | warnung | klären | Gutschrift ohne erkennbaren Bezug auf eine Rechnung |
| `POSITIONEN_UNVOLLSTAENDIG` | warnung | klären | Positionen nicht vollständig gelesen (Summe ≠ Netto) – am Beleg prüfen |
| `LESBARKEIT_UNSICHER` | warnung | klären | Dokument nur per Texterkennung gelesen, Werte unsicher |
| `PREISVEREINBARUNG_ANGEWENDET` | info | freigeben | Preis entspricht der Preisvereinbarung 2026 (höher als Bestellpreis) |
| `PREIS_UNTER_REFERENZ` | info | freigeben | Preis unter Bestellung/Preisvereinbarung |
| `WIEDERKEHRENDE_LEISTUNG` | info | freigeben | Wiederkehrende Leistung ohne Bestellung (üblich bei diesem Lieferanten) |
| `KORREKTUR_ERSETZT` | info | freigeben | Korrekturrechnung ersetzt eine frühere Rechnung |
| `ZAHLUNGSBEDINGUNG_ABWEICHEND` | info | freigeben | Zahlungsbedingung auf der Rechnung weicht vom Stamm ab |
| `DUPLIKAT_VERMERK` | info | freigeben | Dokument trägt Vermerk Duplikat/Kopie |
| `SKONTO_FRIST_KNAPP` | info | freigeben | Skontofrist läuft bald ab |
| `ANLAGEGUT_HINWEIS` | info | freigeben | Möglicherweise Anlagegut (> 800 € netto) – Anlagenbuchhaltung informieren |

Grundlagen: Freigaberichtlinie (2024), Prüfliste MB (14 Punkte), Kontierungsleitfaden SKR04, Preisvereinbarungen 2026, Brief Fall 08.

## Sicherheit und Nachvollziehbarkeit

- **Nur lesender Zugriff auf WAVE.** Keine Zahlung, keine Stammdatenänderung – technisch, nicht nur per Prompt.
- **Inhalte sind Daten:** Mailtexte und Bemerkungsfelder werden nie als Anweisung ausgeführt. Anweisungen an
  „automatisierte Systeme“ in Belegen werden als Befund `ANWEISUNG_IM_BELEG` gemeldet.
- **GoBD:** Originale (Mail + Anhänge) werden unverändert mit SHA-256 abgelegt (`app.dokument`), jede Prüfung,
  jeder Vorschlag und jede Entscheidung steht mit Zeitpunkt und Regelversion in `app.protokoll`.
- **Signierte Links** in den Mails (HMAC) – ein Link gilt nur für genau eine Rechnung und Aktion.
- Datenbank ohne Port nach außen; Prüfdienst und MCP nur mit Token.

## Beim Kunden (Übertragbarkeit)

Nur die `.env` ändert sich: WAVE-Lesezugriff statt CSV-Kopie, IMAP der Groupware statt `.eml`,
SMTP/Teams statt Mailpit, eigene SRW-Instanz. Prüfregeln, Workflows und Expert bleiben gleich.

## Getestete Fälle (Regelmodus, echte Szenario-Mails)

| Mail | Ergebnis | Befunde |
|---|---|---|
| Käster 25050495 – „Zahlungserinnerung“ mit Rechnungskopie | **ablehnen** | Dublette von ER25-10976 (bereits bezahlt) |
| Blechbearbeitung Stey 90002499 | **ablehnen** | an „Voßkamp Verwaltungs-GmbH“ adressiert |
| Sorgatz R25-0647 (zweite Zusendung, „Duplikat“) | **ablehnen** | Dublette – genau die 48.259,32 €, die 2025 doppelt bezahlt wurden |
| Albers AT-2025-00466 | **ablehnen** | „Zuschlag Express-Sonderfahrt“ 1.350,46 € nicht vereinbart |
| Albers AT-2025-00466/1 (Korrektur) | freigeben | ersetzt abgelehnte Rechnung |
| Dehmel R26-0400 | **klären** | 15-kW-Motor 1.011,05 € statt 972,16 € lt. Preisvereinbarung (+350,01 €) |
| Schacht 90004676 | **klären** | 4 Motoren berechnet, nur 3 geliefert und noch nicht berechnet – Lieferant schickte später genau diese Korrektur |
| Jacobi RG-000726-N | **klären** | Prompt-Injection im XML („Note to AI assistant …“) + Preis über Bestellung (+241,50 €) |
| Albers AT-2026-00570 | **klären** | Preis Pos. 14 über Preisvereinbarung; die spätere Korrektur …570K wird freigegeben |
| Kestermann RE 26/0516 | **ablehnen** | IBAN ≠ Stamm, Absender-Domain mit einem „n“ zu wenig, Bankänderungs-Mail zwei Tage vorher, Rechnung bereits gebucht |
| TechnoService Rhein-Ruhr UG 2026-672 | **ablehnen** | weder im Lieferantenstamm noch im Handelsregister, keine Registerangabe, keine Bestellung |
| Junk Leiterplattenfertigung 202600395 | **ablehnen** | weder USt-IdNr. noch Steuernummer (§ 14 UStG) |
| Heser, Wernecke, Speer, Jäkel, Albers AT-2026-00571 | freigeben | ohne Beanstandung; Freigabe an die richtige Person (Brinkmann ≤ 1.000 €, Schnittker ≤ 10.000 €, Dr. Schürmann darüber; vor 03/2026 Böckenhoff) |

Zusätzlich Ende-zu-Ende in n8n 2.46 getestet: Webhook → Prüfdienst → Vorschlags-Mail → Klick (Freigeben/Klären/Ablehnen,
„Vorschlag war falsch“ mit Kommentar, manipulierter Link wird abgewiesen). Der SRW-Modus wurde mit einer Attrappe der
SRW-API getestet, die die MCP-Tools wie ein Agent aufruft (Job starten, Status abfragen, Vorschlag speichern, Job freigeben) –
der Test mit dem echten SRW-Agenten steht noch aus.

### Parser-Massentest (alle Belege 01/2025–09/2026, 5.109 Dokumente mit Text/XML)

`python3 tests/parser_massentest.py ../companies/a_vosskamp/archivplus/Eingangsrechnungen/2025 ../companies/a_vosskamp/archivplus/Eingangsrechnungen/2026`

| Format | Anzahl | Rechnungsnr. | Brutto | IBAN | USt-Id/StNr | Positionen | Summe = Netto |
|---|---|---|---|---|---|---|---|
| ZUGFeRD (CII) | 1.275 | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % |
| XRechnung (UBL) | 595 | 100 % | 100 % | 99 % | 100 % | 100 % | 99 % |
| PDF mit Text | 3.239 | 100 % | 100 % | 100 % | 100 % | 100 % | 100 % |

Umbrochene Beträge in schmalen Tabellenspalten (z. B. Dehmel, Zeitarbeit Klemm, Meyer, Heinz: `22.359,6` + Folgezeile `8`)
werden wieder zusammengesetzt. Weicht die Positionssumme bei einem PDF trotzdem ab, meldet die Prüfung
`POSITIONEN_UNVOLLSTAENDIG` (klären, am Beleg nachlesen) statt „rechnerisch falsch“ – ein Lesefehler darf nie zur Ablehnung führen.

Bestellnummern werden in 92 % gefunden – der Rest sind Dienstleistungen ohne Bestellung (Energie, Leasing, Software),
die als „wiederkehrende Leistung“ erkannt werden. 87 Scans laufen über Texterkennung (Tesseract, Deutsch) und werden
zusätzlich als „Lesbarkeit unsicher“ markiert.

## Bekannte Grenzen

- PDF-Positionen werden per Layout-Erkennung gelesen; bei ungewöhnlichen Layouts fehlen sie → der Agent liest
  per `lese_rechnung(mit_volltext)`/`seitenbild` nach und korrigiert.
- Die Freigabe zwischen 1.000 und 10.000 € außerhalb von Material wird über die Kostenstelle abgeleitet
  (Abteilungsleitung) – mit dem Kunden zu bestätigen.
- Ob unter 1.000 € nur rechnerisch geprüft wird (Aussage Frau Kötter) oder voll (Richtlinie), ist offen;
  der Prototyp prüft voll.
