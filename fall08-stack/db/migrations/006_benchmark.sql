-- Modellvergleich (Benchmark): Kosten je Aufruf laut LLM-Proxy und Serien von Durchläufen über mehrere Modelle.
-- Idempotent. Läuft beim Start von Prüfdienst und Leitstand (MIGRATION_DIR).

-- Kosten je API-Aufruf in USD (Preisliste des Proxys); leer bei direktem Anbieter-Aufruf ohne Proxy
ALTER TABLE app.ki_aufruf ADD COLUMN IF NOT EXISTS kosten_usd numeric(12,6);
ALTER TABLE app.durchlauf_ergebnis ADD COLUMN IF NOT EXISTS kosten_usd numeric(12,6);

-- Ein Benchmark = mehrere Durchläufe (Modell × Prüfmodus × Wiederholung) über dieselben Mails
CREATE TABLE IF NOT EXISTS app.benchmark (
    id            bigserial PRIMARY KEY,
    titel         text NOT NULL,
    start         timestamptz NOT NULL DEFAULT now(),
    ende          timestamptz,
    status        text NOT NULL DEFAULT 'laeuft',   -- laeuft | fertig | abgebrochen | fehler
    plan          jsonb NOT NULL,                    -- [{modus, modell, thinking, wiederholung}]
    dateien       jsonb NOT NULL,
    schritt       int NOT NULL DEFAULT 0,             -- erledigte Durchläufe
    meldung       text,
    notiz         text,
    gestartet_von text
);

ALTER TABLE app.durchlauf ADD COLUMN IF NOT EXISTS benchmark_id bigint REFERENCES app.benchmark(id) ON DELETE SET NULL;
ALTER TABLE app.durchlauf ADD COLUMN IF NOT EXISTS wiederholung int;
CREATE INDEX IF NOT EXISTS durchlauf_benchmark_idx ON app.durchlauf (benchmark_id);
