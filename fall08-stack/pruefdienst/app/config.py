"""Konfiguration des Prüfdienstes.

Betrieb (Pfade, Token, URLs, Agent) über Umgebungsvariablen. Grenzwerte und andere unternehmensspezifische Werte
über die Konfigurationsdatei konfiguration/<mandant>.toml (Laden und Prüfen: app/konfiguration.py).
"""

import os
from pathlib import Path

from . import konfiguration


def _env(name: str, default: str | None = None) -> str:
    wert = os.environ.get(name, default)
    if wert is None:
        raise RuntimeError(f"Umgebungsvariable {name} fehlt")
    return wert


# Datenbank mit Schema wave (WAVE-Export), ref (Register, ArchivPlus-Index) und app (Prüfdienst)
DATABASE_URL = _env("DATABASE_URL", "postgresql://postgres@localhost/vosskamp")

# Token, mit dem n8n und der SRW-Agent (MCP) sich anmelden
API_TOKEN = _env("PRUEFDIENST_TOKEN", "dev-token")

# Geheimnis für die signierten Entscheidungs-Links in den Mails
LINK_SECRET = _env("LINK_SECRET", "dev-link-secret")

# Öffentliche Basis-URL des n8n-Webhooks für Entscheidungen (Links in der Mail)
ENTSCHEIDUNG_URL = _env("ENTSCHEIDUNG_URL", "http://localhost:5678/webhook/entscheidung")

# Öffentliche Adresse des Prüfdienstes (Link „Rechnung ansehen“ in der Mail)
BELEG_URL = _env("BELEG_URL", "http://localhost:8000/beleg")

# Ablage für eingegangene Dokumente (unverändert, GoBD)
DOKUMENT_DIR = Path(_env("DOKUMENT_DIR", "/data/dokumente"))

# Registerauszüge (world/register) und Bankenliste (world/banks)
REGISTER_DIR = Path(_env("REGISTER_DIR", "/seed/register"))
BANKS_DIR = Path(_env("BANKS_DIR", "/seed/banks"))

# ---------------------------------------------------------------- Unternehmensspezifische Konfiguration
# Grenzwerte, Zuständige und Muster stehen in konfiguration/<mandant>.toml (Herkunft G…/S…/W… in
# docs/evaluation/grenzwerte_fall08.md), nicht im Code. Die Datei wird beim Start gelesen und geprüft.
KONFIGURATION_DATEI = Path(os.environ.get("KONFIGURATION_DATEI", "").strip() or konfiguration.STANDARD_DATEI)
DATEI = konfiguration.laden(KONFIGURATION_DATEI)   # Werte, Stand, Kommentare je Schlüssel

# Varianten aus der .env für einen Evaluationslauf (leer oder nicht gesetzt = Wert aus der Datei):
#   GRENZE_SACHBEARBEITUNG=5000 · AGENT_PRUEFUNG_AB_BRUTTO=<Betrag> oder =aus
ENV_VARIANTEN = {"GRENZE_SACHBEARBEITUNG": "freigabe.grenze_sachbearbeitung",
                 "AGENT_PRUEFUNG_AB_BRUTTO": "wege.agent_pruefung_ab_brutto"}
ENV_ABWEICHUNGEN: dict[str, str] = {n: os.environ[n].strip() for n in ENV_VARIANTEN if os.environ.get(n, "").strip()}


def _env_wert(name: str, wert: str):
    if name == "AGENT_PRUEFUNG_AB_BRUTTO" and wert.lower() in ("aus", "false", "none"):
        return False
    return float(wert)


# Grundlage ohne Leitstand: Datei + .env-Varianten. Der Leitstand speichert nur Abweichungen davon (app/grenzwerte.py).
BASIS = konfiguration.zusammenfuehren(DATEI.werte, {ENV_VARIANTEN[n]: _env_wert(n, w) for n, w in ENV_ABWEICHUNGEN.items()})


def anwenden(werte: dict, leitstand: dict | None = None) -> None:
    """Setzt die Modulwerte aus einer geprüften Konfiguration (Datei + .env + Leitstand-Abweichungen).
    Aufrufer: beim Import hier unten, zur Laufzeit grenzwerte.aktualisieren() (danach regeln.anwenden())."""
    g = globals()
    f, z, p, a, w = werte["freigabe"], werte["freigabe"]["zustaendige"], werte["pruefung"], werte["aehnlichkeit"], werte["wege"]
    g.update(
        K=werte,
        # Eigene Gesellschaft (richtiger Rechnungsempfänger)
        EIGENE_FIRMA=werte["unternehmen"]["eigene_firma"], EIGENE_DOMAIN=werte["unternehmen"]["eigene_domain"],
        FALSCHE_EMPFAENGER=list(werte["unternehmen"]["falsche_empfaenger"]),
        # Freigabegrenzen brutto (G1, G2), Zahlungsläufe (G5, 0 = Montag), Fristen (G6–G9), Sammelfreigabe (G11, ohne UI)
        GRENZE_SACHBEARBEITUNG=float(f["grenze_sachbearbeitung"]), GRENZE_ABTEILUNGSLEITUNG=float(f["grenze_abteilungsleitung"]),
        ZAHLUNGSLAUF_TAGE=konfiguration.wochentag_nummern(f["zahlungslauf_wochentage"]),
        FREIGABE_VORLAUF_TAGE=f["freigabe_vorlauf_tage"], SKONTO_KNAPP_TAGE=f["skonto_knapp_tage"],
        SAMMELFREIGABE_BIS_BRUTTO=float(f["sammelfreigabe_bis_brutto"]),
        FRIST_FREIGABE_ARBEITSTAGE=f["frist_freigabe_arbeitstage"], FRIST_GESCHAEFTSFUEHRUNG_WERKTAGE=f["frist_geschaeftsfuehrung_werktage"],
        # Zuständige (G13): Personalnummern aus WAVE
        SACHBEARBEITUNG=z["sachbearbeitung"], ABTEILUNGSLEITUNG=dict(z["abteilungsleitung"]),
        ABTEILUNGSLEITUNG_ERSATZ=z["abteilungsleitung_ersatz"],
        GF_KAUFMAENNISCH=[(x["personal_nr"], x["von"] or None, x["bis"] or None) for x in z["geschaeftsfuehrung"]],
        # Prüfschwellen (G4 – nur Mehrpreise, W5 –, S3–S8)
        PREIS_TOLERANZ_RECHNUNG=float(p["preis_toleranz_rechnung"]),
        RECHEN_TOLERANZ_POSITION=float(p["rechen_toleranz_position"]), RECHEN_TOLERANZ_SUMME=float(p["rechen_toleranz_summe"]),
        RECHEN_TOLERANZ_PDF_XML=float(p["rechen_toleranz_pdf_xml"]), ANLAGEGUT_GRENZE_NETTO=float(p["anlagegut_grenze_netto"]),
        FRIST_BANKAENDERUNG_MAIL_TAGE=p["frist_bankaenderung_mail_tage"],
        DUBLETTE_GLEICHER_BETRAG_TAGE=p["dublette_gleicher_betrag_tage"],
        DUBLETTE_WIEDERKEHREND_AB_ANZAHL=p["dublette_wiederkehrend_ab_anzahl"],
        WIEDERKEHREND_AB_ANZAHL=p["wiederkehrend_ab_anzahl"],
        WIEDERKEHREND_ZAHLUNGSBEDINGUNGEN=set(p["wiederkehrend_zahlungsbedingungen"]),
        # Ähnlichkeitsschwellen (S9–S12)
        SCHWELLE_NAME_LIEFERANT=float(a["name_lieferant"]), SCHWELLE_NAME_REGISTER=float(a["name_register"]),
        SCHWELLE_REGISTER_NACH_FIRMA=float(a["register_nach_firma"]), SCHWELLE_NAME_HISTORIE=float(a["name_historie"]),
        SCHWELLE_ARTIKEL_BEZEICHNUNG=float(a["artikel_bezeichnung"]),
        DOMAIN_IMITAT_MAX_ABSTAND=a["domain_imitat_max_abstand"], DOMAIN_IMITAT_MIN_LAENGE=a["domain_imitat_min_laenge"],
        # Muster (S13, S14) und Texterkennung (S17)
        ZUSCHLAG_WOERTER=werte["muster"]["zuschlag_woerter"], ANWEISUNG_MUSTER=werte["muster"]["anweisung_muster"],
        OCR_DPI=werte["dokument"]["ocr_dpi"], SEITENBILD_DPI=werte["dokument"]["seitenbild_dpi"],
        # Abweichende Schwere/Empfehlung je Befundcode (S1) – wendet regeln.anwenden() an
        BEFUND_REGELN={c: (r["schwere"], r["empfehlung"]) for c, r in werte["befund_regeln"].items()},
        # Weiche A/B/C (Kriterienkatalog): verschärfte Warnungen → Weg C ohne Agent (S2); verschärfte Hinweise → Weg B (W3)
        VERSCHAERFTE_WARNUNGEN=set(w["verschaerfte_warnungen"]), VERSCHAERFTE_HINWEISE=set(w["verschaerfte_hinweise"]),
        # Kriterium B7 (G3): Brutto ÜBER diesem Betrag prüft zusätzlich der Agent; „>“, genau 10.000,00 € bleibt Weg A (W8).
        # Bewusst getrennt von GRENZE_ABTEILUNGSLEITUNG. None = B7 aus.
        AGENT_PRUEFUNG_AB_BRUTTO=None if w["agent_pruefung_ab_brutto"] is False else float(w["agent_pruefung_ab_brutto"]),
        # W7: Vorschlag des SRW-Agenten (MCP speichere_vorschlag) nie milder als der Regelvorschlag
        SRW_NIE_MILDER_ALS_REGELN=w["srw_nie_milder_als_regeln"],
        # Stand der Konfiguration, wird mit jeder Prüfung gespeichert (Nachvollziehbarkeit, Katalog Abschnitt 10)
        KONFIGURATION={**DATEI.info, "env_abweichungen": dict(ENV_ABWEICHUNGEN),
                       "leitstand_abweichungen": (leitstand or {}).get("abweichungen") or {},
                       "leitstand_von": (leitstand or {}).get("von"), "leitstand_geaendert_am": (leitstand or {}).get("geaendert_am"),
                       "fingerabdruck_wirksam": konfiguration.fingerabdruck(werte)},
    )


anwenden(BASIS)

# Prüfmodus (gleicher Wert wie für n8n): regeln | srw | mehrstufig
PRUEFMODUS = _env("PRUEFMODUS", "regeln")


def _bool(name: str, default: str = "false") -> bool:
    return _env(name, default).strip().lower() in ("1", "true", "ja", "yes", "on")


def _float_oder_none(name: str) -> float | None:
    wert = os.environ.get(name, "").strip()
    return float(wert) if wert else None


# Agent (B1 hybrid, C1): OpenAI-kompatible Schnittstelle, standardmäßig der zentrale LLM-Proxy (LiteLLM).
# AGENT_ANBIETER=litellm → Modellnamen mit Anbieter-Präfix ("deepseek/deepseek-v4-flash"); =deepseek → direkt bei DeepSeek.
AGENT_ANBIETER = _env("AGENT_ANBIETER", "litellm")
AGENT_BASE_URL = _env("AGENT_BASE_URL", "http://llm-proxy:4000/v1")
AGENT_API_KEY = _env("AGENT_API_KEY", "")
AGENT_MODELL = _env("AGENT_MODELL", "deepseek/deepseek-v4-flash")
AGENT_THINKING = _bool("AGENT_THINKING", "false")
# Seitenbilder nur mit Bild-Modell (max. ca. 384 Tokens je Bild → Ausschnitte statt ganzer Seite)
AGENT_VISION = _bool("AGENT_VISION", "false")
AGENT_VISION_MODELL = _env("AGENT_VISION_MODELL", "deepseek/deepseek-v4-flash-vision-exp")
AGENT_TIMEOUT_S = float(_env("AGENT_TIMEOUT_S", "180"))
AGENT_MAX_RUNDEN = int(_env("AGENT_MAX_RUNDEN", "12"))
# Preise in Euro je 1 Mio. Tokens (aus der Preisliste des Anbieters eintragen); leer → kosten_eur bleibt leer
AGENT_PREIS_EIN_EUR_MTOK = _float_oder_none("AGENT_PREIS_EIN_EUR_MTOK")
AGENT_PREIS_AUS_EUR_MTOK = _float_oder_none("AGENT_PREIS_AUS_EUR_MTOK")

# Unterlagen in der Ergebnis-Mail: Preisvereinbarungen (PDF, Share Einkauf) und ob Unterlagen angehängt werden
PREISVEREINBARUNG_DIR = Path(_env("PREISVEREINBARUNG_DIR", "/seed/preisvereinbarungen"))
UNTERLAGEN_ANHAENGEN = _bool("UNTERLAGEN_ANHAENGEN", "true")

# Migrationen für eine bestehende Datenbank (werden beim Start idempotent ausgeführt)
MIGRATION_DIR = Path(_env("MIGRATION_DIR", "/migrations"))

REGELVERSION = "2026-11-30.1"
