"""Konfiguration des Prüfdienstes (alles über Umgebungsvariablen)."""

import os
from pathlib import Path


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

# Eigene Gesellschaft (richtiger Rechnungsempfänger)
EIGENE_FIRMA = "Voßkamp Pumpenwerk GmbH & Co. KG"
EIGENE_DOMAIN = "vosskamp-pumpen.example"
FALSCHE_EMPFAENGER = ["Verwaltungs-GmbH", "Hellweg Dosiertechnik"]

# Freigabegrenzen brutto (Freigaberichtlinie 2024)
# Variante für die Evaluation (Kriterienkatalog, Abschnitt 6): GRENZE_SACHBEARBEITUNG=5000 in der .env
GRENZE_SACHBEARBEITUNG = float(_env("GRENZE_SACHBEARBEITUNG", "1000.00"))
GRENZE_ABTEILUNGSLEITUNG = 10000.00

# Toleranz Preisabweichung je Rechnung (Freigaberichtlinie: ±1 €)
PREIS_TOLERANZ_RECHNUNG = 1.00

# Zahlungsläufe (Wochentage: 0 = Montag)
ZAHLUNGSLAUF_TAGE = (1, 4)  # Dienstag, Freitag

# Fristen und Sammelfreigabe (Kriterienkatalog, Abschnitte 6 und 10)
SAMMELFREIGABE_BIS_BRUTTO = 1000.00          # Standardfälle bis zu diesem Betrag als Sammelfreigabe (noch ohne UI)
FRIST_FREIGABE_ARBEITSTAGE = 3                # Freigaberichtlinie 2024, Abschnitt 4
FRIST_GESCHAEFTSFUEHRUNG_WERKTAGE = 2         # Interview Dr. Schürmann (Freigaben über 10.000 €)
FRIST_BANKAENDERUNG_MAIL_TAGE = 90            # Rückblick auf Bankänderungs-Mails (BANKAENDERUNG_MAIL_VORHER)

# ---------------------------------------------------------------- Mehrstufiger Ansatz (Kriterienkatalog, Stand 13.11.)
# Warnungen, die trotz Schwere „warnung“ direkt zur Eskalation (Weg C, ohne Agent) führen (Abschnitt 3, ⚑)
VERSCHAERFTE_WARNUNGEN = {"BANK_BLZ_WIDERSPRUCH", "ABSENDER_DOMAIN_FREMD",
                          "REPLY_TO_ABWEICHEND", "BANKAENDERUNG_MAIL_VORHER", "ANWEISUNG_IM_BELEG"}
# Hinweise (Schwere „info“), die trotzdem zum Prüffall (Weg B) führen.
# Kandidat: WIEDERKEHRENDE_LEISTUNG (Kriterienkatalog, offene Frage 5) – bis zur Klärung leer.
VERSCHAERFTE_HINWEISE: set[str] = set()
# Kriterium B7 (Teamcall 15.11., Katalog Abschnitt 4): Rechnungen ÜBER diesem Bruttobetrag prüft zusätzlich der Agent,
# auch ohne Warnung. Vergleich „>“ – genau 10.000,00 € bleibt Weg A (Grenzwerte W8). Leer in der .env = B7 aus.
# Bewusst getrennt von GRENZE_ABTEILUNGSLEITUNG, auch wenn beide heute 10.000 € sind (Grenzwerte G3).
_b7 = _env("AGENT_PRUEFUNG_AB_BRUTTO", "10000.00").strip()
AGENT_PRUEFUNG_AB_BRUTTO: float | None = float(_b7) if _b7 else None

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

REGELVERSION = "2026-11-15.1"
