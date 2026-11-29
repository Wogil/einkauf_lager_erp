-- Leitstand: jede Anfrage an das Sprachmodell (vollständig, wie gesendet) und die Durchläufe aus dem Leitstand.
-- Idempotent. Keine Fremdschlüssel: das Protokoll bleibt erhalten, wenn scripts/reset_testdaten.sh die Vorgänge löscht.

CREATE TABLE IF NOT EXISTS app.ki_aufruf (
    id          bigserial PRIMARY KEY,
    lauf_id     uuid NOT NULL,              -- ein Agent-Lauf = eine Rechnung in Weg B
    rechnung_id uuid,
    rechnung    jsonb,                      -- Rechnungsnr., Lieferant, Betrag (Stand beim Aufruf)
    runde       int NOT NULL,
    zeit        timestamptz NOT NULL DEFAULT now(),
    dauer_ms    int,
    anbieter    text,
    modell      text,
    url         text,                       -- Endpunkt, z. B. https://api.deepseek.com/chat/completions
    anfrage     jsonb,                      -- Request-Body (Bilder durch Platzhalter ersetzt)
    antwort     jsonb,                      -- Response-Body
    tokens_ein  int,
    tokens_aus  int,
    fehler      text
);
CREATE INDEX IF NOT EXISTS ki_aufruf_lauf_idx ON app.ki_aufruf (lauf_id, runde);
CREATE INDEX IF NOT EXISTS ki_aufruf_zeit_idx ON app.ki_aufruf (zeit DESC);

CREATE TABLE IF NOT EXISTS app.durchlauf (
    id          bigserial PRIMARY KEY,
    start       timestamptz NOT NULL DEFAULT now(),
    ende        timestamptz,
    titel       text,
    dateien     jsonb NOT NULL,
    eingespielt int NOT NULL DEFAULT 0,
    fehler      jsonb NOT NULL DEFAULT '[]',
    zurueckgesetzt boolean NOT NULL DEFAULT false,
    status      text NOT NULL DEFAULT 'laeuft'   -- laeuft | eingespielt | abgebrochen
);
