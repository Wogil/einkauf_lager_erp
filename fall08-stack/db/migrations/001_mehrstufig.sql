-- Mehrstufiger Ansatz (Kriterienkatalog, Stand 13.11.2026): Weg, Kriterium, Agent-Ergebnis und Kosten je Vorschlag.
-- Idempotent. Der Prüfdienst führt alle Dateien in db/migrations beim Start aus (MIGRATION_DIR).
-- Von Hand:  docker compose exec -T db psql -U postgres -d vosskamp < db/migrations/001_mehrstufig.sql

ALTER TABLE app.vorschlag ADD COLUMN IF NOT EXISTS modus text;
ALTER TABLE app.vorschlag ADD COLUMN IF NOT EXISTS weg text;
ALTER TABLE app.vorschlag ADD COLUMN IF NOT EXISTS kriterium text;
ALTER TABLE app.vorschlag ADD COLUMN IF NOT EXISTS agent_ergebnis text;
ALTER TABLE app.vorschlag ADD COLUMN IF NOT EXISTS tokens_ein int;
ALTER TABLE app.vorschlag ADD COLUMN IF NOT EXISTS tokens_aus int;
ALTER TABLE app.vorschlag ADD COLUMN IF NOT EXISTS kosten_eur numeric(10,5);
ALTER TABLE app.vorschlag ADD COLUMN IF NOT EXISTS agent_einstellung jsonb;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'vorschlag_modus_check') THEN
        ALTER TABLE app.vorschlag ADD CONSTRAINT vorschlag_modus_check CHECK (modus IN ('regeln','mehrstufig','agent'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'vorschlag_weg_check') THEN
        ALTER TABLE app.vorschlag ADD CONSTRAINT vorschlag_weg_check CHECK (weg IN ('A','B','C'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'vorschlag_agent_ergebnis_check') THEN
        ALTER TABLE app.vorschlag ADD CONSTRAINT vorschlag_agent_ergebnis_check CHECK (agent_ergebnis IN ('aufgeloest','nicht_aufgeloest'));
    END IF;
END $$;
