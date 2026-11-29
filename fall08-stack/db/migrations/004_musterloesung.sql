-- Musterlösung und Ergebnisse je Durchlauf (Leitstand, Vergleich von Modellen). Idempotent.
-- Die Ergebnisse werden je Durchlauf gesichert und bleiben beim Zurücksetzen erhalten.

ALTER TABLE app.durchlauf ADD COLUMN IF NOT EXISTS pruefmodus text;
ALTER TABLE app.durchlauf ADD COLUMN IF NOT EXISTS modell text;
ALTER TABLE app.durchlauf ADD COLUMN IF NOT EXISTS thinking boolean;
ALTER TABLE app.durchlauf ADD COLUMN IF NOT EXISTS message_ids jsonb;   -- {mail_datei: message_id}
ALTER TABLE app.durchlauf ADD COLUMN IF NOT EXISTS notiz text;

CREATE TABLE IF NOT EXISTS app.musterloesung (
    mail_datei     text NOT NULL,
    rechnungsnr    text NOT NULL,
    lieferant      text,
    kategorie      text,                    -- K0 … K13 (Evaluationskonzept, Abschnitt 2.4)
    ergebnis_soll  text NOT NULL CHECK (ergebnis_soll IN ('freigeben','klaeren','ablehnen')),
    betrag_soll    numeric(14,2),           -- strittiger Betrag (K8/K9), wenn nachgerechnet
    grund_soll     text,
    quelle         text,
    sicherheit     text CHECK (sicherheit IN ('hoch','mittel','niedrig')),
    geprueft_von   text,                    -- leer = Entwurf, noch nicht bestätigt
    geaendert_am   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (mail_datei, rechnungsnr)
);

CREATE TABLE IF NOT EXISTS app.durchlauf_ergebnis (
    durchlauf_id   bigint NOT NULL REFERENCES app.durchlauf(id) ON DELETE CASCADE,
    message_id     text NOT NULL,
    rechnungsnr    text NOT NULL,
    mail_datei     text,
    lieferant      text,
    brutto         numeric(14,2),
    entscheidung   text,
    weg            text,
    kriterium      text,
    modus          text,
    agent_ergebnis text,
    urteil         text,                    -- Bewertung des Regelvorschlags durch den Agenten
    abweichungen   jsonb,                   -- Einwände/Ergänzungen des Agenten
    betraege       jsonb,                   -- Beträge der Befunde der Regelprüfung {code: betrag}
    lauf_id        text,
    tokens_ein     int,
    tokens_aus     int,
    kosten_eur     numeric(10,5),
    agent_dauer_s  double precision,
    bearbeitung_s  double precision,
    modell         text,
    thinking       boolean,
    agent_fehler   text,
    vorschlag_am   timestamptz,
    PRIMARY KEY (durchlauf_id, message_id, rechnungsnr)
);
