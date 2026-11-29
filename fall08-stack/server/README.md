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
| https://`<DOMAIN>` | **Leitstand**: Durchlauf starten, Ergebnisse, KI-Anfragen |
| https://n8n.`<DOMAIN>` | n8n (beim ersten Aufruf Owner-Konto anlegen) |
| https://mail.`<DOMAIN>` | Mailpit, Postfach der Mitarbeitenden |
| https://pruef.`<DOMAIN>` | Prüfdienst (`/docs`, Belege). Nur `/mcp` ist ohne Anmeldung erreichbar, geschützt durch `PRUEFDIENST_TOKEN` |

`DOMAIN` steht in der `.env` auf dem Server, z. B. `203-0-113-10.sslip.io`: `sslip.io` löst den Namen auf die IP auf. Caddy holt dafür automatisch Zertifikate von Let's Encrypt.
Mit eigener Domain: `DOMAIN` und `COOKIE_DOMAIN` in der `.env` ändern, DNS (`DOMAIN` und `*.DOMAIN`) auf die IP zeigen lassen,
`N8N_PUBLIC_URL`, `MAILPIT_PUBLIC_URL`, `PRUEFDIENST_PUBLIC_URL` anpassen, neu starten.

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

## KI-Anfragen

Jeder Aufruf des Sprachmodells (Weg B) steht vollständig in `app.ki_aufruf`: Request-Body (Systemprompt, Nachrichten,
Werkzeuge, Parameter; Bilder als Platzhalter), Response-Body, Tokens, Dauer. Der Leitstand zeigt das je Agent-Lauf an.
Das Protokoll bleibt beim Zurücksetzen erhalten.
