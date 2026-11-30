-- Testfälle v2 (testfaelle/soll.csv): je Rechnung und Durchlauf zusätzlich, was der Abgleich mit den festgelegten Ergebnissen braucht.
-- Idempotent. Läuft beim Start von Prüfdienst und Leitstand (MIGRATION_DIR).

ALTER TABLE app.durchlauf_ergebnis ADD COLUMN IF NOT EXISTS weiche text;          -- Weg der Regelprüfung vor dem Agenten (A/B/C)
ALTER TABLE app.durchlauf_ergebnis ADD COLUMN IF NOT EXISTS befunde jsonb;        -- {code: schwere} der ersten Regelprüfung
ALTER TABLE app.durchlauf_ergebnis ADD COLUMN IF NOT EXISTS freigabe_stufe text;  -- z. B. „Abteilungsleitung (EK)“
ALTER TABLE app.durchlauf_ergebnis ADD COLUMN IF NOT EXISTS grenzwerte jsonb;     -- {env: {...}, leitstand: {...}} abweichende Grenzwerte
