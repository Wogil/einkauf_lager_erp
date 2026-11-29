-- Leitstand: persönliche Zugänge für das Team und ein Protokoll, wer was gestartet oder geändert hat. Idempotent.
-- Der Zugang "admin" mit LEITSTAND_PASSWORT (.env) bleibt zusätzlich bestehen und steht nicht in dieser Tabelle.

CREATE TABLE IF NOT EXISTS app.benutzer (
    name             text PRIMARY KEY CHECK (name ~ '^[a-z0-9_-]{2,32}$'),
    anzeige          text,                       -- Klarname, z. B. "Anna Schmidt"
    passwort_hash    text NOT NULL,              -- scrypt$n$r$p$salt$hash
    admin            boolean NOT NULL DEFAULT false,
    aktiv            boolean NOT NULL DEFAULT true,
    version          int NOT NULL DEFAULT 1,     -- steigt bei Passwortwechsel/Sperre → alte Anmeldungen ungültig
    angelegt_am      timestamptz NOT NULL DEFAULT now(),
    angelegt_von     text,
    letzte_anmeldung timestamptz
);

CREATE TABLE IF NOT EXISTS app.aktivitaet (
    id       bigserial PRIMARY KEY,
    zeit     timestamptz NOT NULL DEFAULT now(),
    benutzer text,
    aktion   text NOT NULL,
    details  jsonb
);
CREATE INDEX IF NOT EXISTS aktivitaet_zeit_idx ON app.aktivitaet (zeit DESC);

ALTER TABLE app.durchlauf ADD COLUMN IF NOT EXISTS gestartet_von text;
