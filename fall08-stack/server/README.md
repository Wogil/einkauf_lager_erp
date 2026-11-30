# Fall 08 auf dem Server

Der Stack läuft auf einem eigenen Server (`<SERVER_IP>`, Ubuntu, Docker) unter `/opt/fall08`. IP und Adressen stehen bewusst
nicht im öffentlichen Repo; das Team bekommt sie direkt.

| Ordner | Inhalt |
|---|---|
| `/opt/fall08/stack` | dieser Stack-Ordner, `.env` mit den Server-Zugangsdaten |
| `/opt/fall08/daten` | Ausschnitt der Szenario-Daten (`FALL08_DATEN`): WAVE-Export, ArchivPlus, Preisvereinbarungen, Postfach rechnungseingang@, Register, Banken |

## Adressen

Alle hinter einer Anmeldung mit Name und Passwort. Das Cookie gilt für alle vier Adressen.

## Zugänge fürs Team

- Jede Person hat einen eigenen Zugang. Admins legen ihn im Leitstand im Tab **Team** an. Das Passwort wird dabei einmal angezeigt;
  „Zugangsdaten kopieren“ legt Adresse, Name und Passwort in die Zwischenablage. Die Person ändert es danach selbst im Tab Team.
- `admin` mit `LEITSTAND_PASSWORT` aus der `.env` ist der Notzugang (Name `admin`). Er steht nicht in der Datenbank.
- Admins können Passwörter neu vergeben, Zugänge sperren, zum Admin machen oder löschen. Sperren und Passwortwechsel beenden
  bestehende Anmeldungen sofort.
- Alle dürfen Durchläufe starten, Prüfmodus und Modell umstellen, zurücksetzen und die Musterlösung bearbeiten. Modus und Modell
  gelten für alle; das **Protokoll** im Tab Team zeigt, wer was wann getan hat. Es läuft immer nur ein Durchlauf zur Zeit.
- n8n hat zusätzlich ein eigenes Login (Owner-Konto). In der Community-Edition sehen weitere n8n-Mitglieder die Workflows des
  Owners nicht, deshalb teilt sich das Team das Owner-Konto oder schaut nur in den Leitstand.
- Tabellen: `app.benutzer` (Passwörter als scrypt-Hash), `app.aktivitaet`, `app.durchlauf.gestartet_von`.

| Adresse | Dienst |
|---|---|
| https://`<DOMAIN>` | **Leitstand**: Durchlauf starten, Ergebnisse, KI-Anfragen, Modellvergleich, KI-Modelle |
| https://n8n.`<DOMAIN>` | n8n (beim ersten Aufruf Owner-Konto anlegen) |
| https://mail.`<DOMAIN>` | Mailpit, Postfach der Mitarbeitenden |
| https://pruef.`<DOMAIN>` | Prüfdienst (`/docs`, Belege). Nur `/mcp` ist ohne Anmeldung erreichbar, geschützt durch `PRUEFDIENST_TOKEN` |

`DOMAIN` steht in der `.env` auf dem Server, z. B. `203-0-113-10.sslip.io`: `sslip.io` löst den Namen auf die IP auf. Caddy holt dafür automatisch Zertifikate von Let's Encrypt.
Mit eigener Domain: `DOMAIN` und `COOKIE_DOMAIN` in der `.env` ändern, DNS (`DOMAIN` und `*.DOMAIN`) auf die IP zeigen lassen,
`N8N_PUBLIC_URL`, `MAILPIT_PUBLIC_URL`, `PRUEFDIENST_PUBLIC_URL` anpassen, neu starten.

**Über IPv6:** Dieselben Seiten gibt es unter `<DOMAIN_IPV6>` (also https://`<DOMAIN_IPV6>`,
`n8n.…`, `mail.…`, `pruef.…`). Das hilft in Netzen nur mit IPv6, etwa im Mobilfunk, wenn die IPv4-Übersetzung hakt.
Eingestellt über `DOMAIN_IPV6` in der `.env`; Anmeldung, Weiterleitungen und Links richten sich nach dem Namen, über den man
kommt (pro Name einmal anmelden). Deployen über IPv6:
`SERVER=root@<DOMAIN_IPV6> SSH_OPTS='-o HostKeyAlias=<SERVER_IP>' server/deploy.sh`

Nach außen offen sind nur die Ports 22 (SSH), 80 und 443 (Caddy). Postgres, n8n, Mailpit und Prüfdienst haben keine Host-Ports.

## Bedienen

```bash
# Änderungen aus diesem Ordner hochladen und neu starten
SERVER=root@<SERVER_IP> server/deploy.sh

# auf dem Server
ssh root@<SERVER_IP>
cd /opt/fall08/stack
alias dc='docker compose -f docker-compose.yml -f server/docker-compose.server.yml'
dc ps
dc logs -f pruefdienst
dc exec db psql -U postgres -d vosskamp
```

Prüfmodus, Modell oder Denkmodus ändern: Werte in `/opt/fall08/stack/.env` anpassen, dann `dc up -d`.

Grenzwerte ändern: im Leitstand, Reiter „Grenzwerte“ (nur Admins, gilt sofort). Dauerhaft für alle Umgebungen:
`konfiguration/vosskamp.toml` im Repo anpassen und mit `deploy.sh` ausrollen (der Prüfdienst liest die Datei beim Start). Die `.env` auf dem Server darf `GRENZE_SACHBEARBEITUNG` und `AGENT_PRUEFUNG_AB_BRUTTO` nur für
Evaluationsläufe setzen; leer heißt jetzt „Wert aus der Datei“, B7 abschalten mit `AGENT_PRUEFUNG_AB_BRUTTO=aus`.
Wirksame Werte: `dc exec pruefdienst python -c "from app import config; print(config.KONFIGURATION)"`.

## Testfälle

Das Testfall-Postfach (`testfaelle/postfach/`, Testfälle v2) ist nicht im Git. Vor dem Deploy lokal erzeugen, `deploy.sh`
bringt es mit: `FALL08_DATEN=.. python3 testfaelle/erzeuge_postfach.py`. Der Leitstand meldet beim Start
„Testfälle: 35 Soll-Zeilen, 34 Testmails“ (`dc logs leitstand`).

## KI-Modelle (LLM-Proxy)

Alle Sprachmodelle laufen über den Dienst `llm-proxy` (LiteLLM). Er hat keinen Port nach außen; verwaltet wird er im
Leitstand, Tab **KI-Modelle** (nur Admins):

1. **API-Schlüssel anlegen**: Anbieter (DeepSeek, Anthropic, OpenAI, Google, Mistral, Ollama, eigener Endpunkt), Name, Schlüssel.
   Der Proxy speichert ihn verschlüsselt in der Datenbank `litellm`; der Leitstand zeigt nur `sk****34`.
2. **Modelle freischalten**: je Schlüssel aus dem Katalog des Anbieters (nur Modelle mit Werkzeugaufrufen) – „Testen“ prüft
   Schlüssel und Modell mit einem kurzen Aufruf.
3. Freigeschaltete Modelle stehen sofort in der Modellauswahl und im **Modellvergleich**.

`.env` auf dem Server: `LITELLM_MASTER_KEY` und `LITELLM_SALT_KEY` (beim ersten Deploy erzeugt). Den Salt-Key **nie ändern**,
sonst lassen sich die gespeicherten Schlüssel nicht mehr entschlüsseln. Der Agent läuft über den Proxy: In der `.env`
stehen dafür keine Zeilen `AGENT_ANBIETER`, `AGENT_BASE_URL`, `AGENT_API_KEY` (dann gelten die Vorgaben aus
`docker-compose.yml`), und `AGENT_MODELL` nennt ein freigeschaltetes Modell mit Präfix, z. B. `deepseek/deepseek-flash`.
Bekannte Anbieter brauchen keine Adresse; eine Adresse wie `…/v1/models` schickt jede Anfrage ins Leere.

## Modellvergleich: Lauf-Log

Jeder Durchlauf landet als Zeile in `/opt/fall08/stack/benchmark-laeufe/laeufe.jsonl`, daneben `laeufe.xlsx`
(nach jedem Lauf neu geschrieben). `deploy.sh` lässt den Ordner aus, er bleibt bei jedem Deploy erhalten. In der `.env`
steht `LAUF_QUELLE=server`, damit importierte lokale Läufe unterscheidbar bleiben. Herunterladen und Hochladen geht im
Leitstand unter Modellvergleich → „Exportieren“ / „Importieren“; direkt vom Server:
`scp root@<SERVER_IP>:/opt/fall08/stack/benchmark-laeufe/laeufe.xlsx .`

## KI-Anfragen

Jeder Aufruf des Sprachmodells (Weg B) steht vollständig in `app.ki_aufruf`: Request-Body (Systemprompt, Nachrichten,
Werkzeuge, Parameter; Bilder als Platzhalter), Response-Body, Tokens, Dauer. Der Leitstand zeigt das je Agent-Lauf an.
Das Protokoll bleibt beim Zurücksetzen erhalten.
