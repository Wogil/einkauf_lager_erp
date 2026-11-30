-- Einstellungen, die der Leitstand zur Laufzeit ändert (z. B. Modell und Denkmodus des Agenten).
-- Ohne Eintrag gelten die Werte aus der .env. Idempotent.
CREATE TABLE IF NOT EXISTS app.einstellung (
    schluessel   text PRIMARY KEY,
    wert         jsonb NOT NULL,
    geaendert_am timestamptz NOT NULL DEFAULT now()
);
