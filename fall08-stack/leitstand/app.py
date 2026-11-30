"""Leitstand für die Vorführung: Durchlauf starten, Ergebnisse verfolgen, in n8n und Mailpit springen,
Anfragen an das Sprachmodell (Systemprompt, Werkzeuge, jeder API-Aufruf) ansehen, Modelle vergleichen (/benchmark).

Der Leitstand prüft nichts selbst. Er spielt .eml-Dateien über den n8n-Webhook ein (wie scripts/replay_eml.py)
und liest die Ergebnisse aus der Datenbank des Prüfdienstes.

Anmeldung: Ist LEITSTAND_PASSWORT gesetzt, schützt ein Cookie den Leitstand und – über Caddy (forward_auth auf
/auth/pruefen) – auch n8n, Mailpit und den Prüfdienst. Jede Person im Team hat einen eigenen Zugang (Tab „Team“,
app.benutzer); "admin" mit LEITSTAND_PASSWORT bleibt als Notzugang. Ohne Passwort (lokal) ist alles offen.
"""

from __future__ import annotations

import csv
import email
import io
import json
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

import testfaelle as tf

DATABASE_URL = os.environ["DATABASE_URL"]
N8N_INTERN = os.environ.get("N8N_INTERN", "http://n8n:5678")
MAILPIT_INTERN = os.environ.get("MAILPIT_INTERN", "http://mailpit:8025")
# Prüfdienst intern (Reiter „Grenzwerte“: lesen und ändern über dessen API, dort wird auch geprüft)
PRUEFDIENST_INTERN = os.environ.get("PRUEFDIENST_INTERN", "http://pruefdienst:8000").rstrip("/")
PRUEFDIENST_TOKEN = os.environ.get("PRUEFDIENST_TOKEN", "")
EML_DIR = Path(os.environ.get("EML_DIR", "/eml/INBOX"))
# Testfälle v2 (testfaelle/ im Stack): Postfach mit einer Mail je Testfall (erzeugt mit testfaelle/erzeuge_postfach.py,
# nicht im Repo) und die festgelegten Ergebnisse soll.csv. Fehlt der Ordner, gibt es keine Testfälle.
TESTFALL_DIR = Path(os.environ.get("TESTFALL_DIR", "/testfaelle"))
TESTFALL_POSTFACH = TESTFALL_DIR / "postfach"
TESTFALL_SOLL = TESTFALL_DIR / "soll.csv"
TESTFALL_KOPF = "X-Fall08-Testfall"  # Testfall-IDs der Mail, z. B. „W4,E5“
LINKS = {
    "n8n": os.environ.get("N8N_PUBLIC_URL", "http://localhost:5678").rstrip("/"),
    "mailpit": os.environ.get("MAILPIT_PUBLIC_URL", "http://localhost:8025").rstrip("/"),
    "pruefdienst": os.environ.get("PRUEFDIENST_PUBLIC_URL", "http://localhost:8000").rstrip("/"),
}
PASSWORT = os.environ.get("LEITSTAND_PASSWORT", "")
GEHEIM = (os.environ.get("LEITSTAND_SECRET") or PASSWORT or "lokal").encode()
COOKIE_DOMAIN = os.environ.get("COOKIE_DOMAIN") or None
# Zweiter Name desselben Servers (IPv6, z. B. 2001-db8--1.sslip.io): Cookie, Weiterleitungen und Links
# richten sich nach dem Namen, über den die Anfrage kam.
DOMAINS = [d for d in (COOKIE_DOMAIN, os.environ.get("DOMAIN_IPV6", "").strip().lower() or None) if d]


def _domain_fuer(host: str) -> str | None:
    host = (host or "").split(",")[0].strip().lower().split(":")[0]
    return next((d for d in DOMAINS if host == d or host.endswith("." + d)), COOKIE_DOMAIN)


def _domain(request) -> str | None:
    """Eigener Name, über den diese Anfrage kam (hinter Caddy aus X-Forwarded-Host, sonst Host)."""
    return _domain_fuer(request.headers.get("x-forwarded-host") or request.headers.get("host", ""))
COOKIE = "fall08_leitstand"
GUELTIG_S = 14 * 24 * 3600
PAUSE_S = float(os.environ.get("DURCHLAUF_PAUSE_S", "1.5"))
EINSTELLUNG = {k: os.environ.get(k, "") for k in ("PRUEFMODUS", "AGENT_MODELL", "AGENT_THINKING", "AGENT_VISION", "AGENT_ANBIETER")}
AGENT_BASE_URL = os.environ.get("AGENT_BASE_URL", "http://llm-proxy:4000/v1").rstrip("/")
AGENT_API_KEY = os.environ.get("AGENT_API_KEY", "")

# Demo-Auswahl: je ein Fall für Weg A, Weg C ohne Agent und Weg B mit Agent (Kriterienkatalog K0, K2, K8/K9)
DEMO = {
    "2026-09-25_A-ER-003683.eml": "K0 · korrekt, ohne Auffälligkeit",
    "2026-09-24_A-ER-003679.eml": "K2 · IBAN weicht vom Stamm ab",
    "2026-09-17_A-ER-003641.eml": "K8/K9 · Zuschlag, Preisabweichung",
    "2026-09-14_A-ER-003608.eml": "K8 · Preis- und Mengenabweichung",
}

STATIC = Path(__file__).parent / "static"
OHNE_CACHE = {"Cache-Control": "no-cache"}  # Seiten nach einem Deploy sofort neu laden
# Fingerabdruck der ausgelieferten Seiten. Ändert er sich (Deploy), leert der Browser einmal seinen Cache,
# damit keine alte, früher ohne Cache-Control ausgelieferte Fassung einer Seite stehen bleibt.
SEITEN_STAND = hashlib.sha256(b"".join(f.read_bytes() for f in sorted((Path(__file__).parent / "static").glob("*.*")))).hexdigest()[:12]
STAND_COOKIE = "fall08_seiten"
MUSTER_CSV = Path(__file__).parent / "musterloesung.csv"
MIGRATION_DIR = Path(os.environ.get("MIGRATION_DIR", "/migrations"))
app = FastAPI(title="Fall 08 – Leitstand", docs_url=None, redoc_url=None)
_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=4, kwargs={"row_factory": dict_row}, open=True)
    return _pool


def alle(sql: str, p=None) -> list[dict]:
    with pool().connection() as c:
        return list(c.execute(sql, p).fetchall())


def eins(sql: str, p=None) -> dict | None:
    with pool().connection() as c:
        return c.execute(sql, p).fetchone()


# --------------------------------------------------------------------------- Anmeldung
# Persönliche Zugänge (app.benutzer) mit Name und Passwort. Zusätzlich "admin" mit LEITSTAND_PASSWORT aus der .env.
# Cookie: bis.name.version.signatur – Passwortwechsel oder Sperre erhöhen die Version und beenden alte Anmeldungen.

ADMIN = "admin"
NAME_MUSTER = re.compile(r"^[a-z0-9_-]{2,32}$")
LOKAL = {"name": "lokal", "anzeige": "lokal (ohne Anmeldung)", "admin": True, "version": 0}


def _signatur(text: str) -> str:
    return hmac.new(GEHEIM, text.encode(), hashlib.sha256).hexdigest()


def passwort_hash(pw: str) -> str:
    salz = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salz, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salz.hex()}${h.hex()}"


def passwort_passt(pw: str, gespeichert: str) -> bool:
    try:
        _, n, r, p, salz, h = gespeichert.split("$")
        neu = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salz), n=int(n), r=int(r), p=int(p), dklen=len(bytes.fromhex(h)))
        return hmac.compare_digest(neu.hex(), h)
    except (ValueError, TypeError):
        return False


def neues_passwort() -> str:
    """Gut abtippbar: drei Gruppen aus Kleinbuchstaben und Ziffern ohne Verwechsler (≈ 62 Bit)."""
    z = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(z) for _ in range(4)) for _ in range(3))


def _cookie_wert(name: str, version: int) -> str:
    inhalt = f"{int(time.time()) + GUELTIG_S}.{name}.{version}"
    return f"{inhalt}.{_signatur(inhalt)}"


_benutzer_cache: dict[str, tuple[float, dict | None]] = {}


def benutzer_laden(name: str) -> dict | None:
    """Benutzer aus der DB, 20 s zwischengespeichert (forward_auth fragt bei jedem n8n-/Mailpit-Aufruf)."""
    if name == ADMIN:
        return {"name": ADMIN, "anzeige": "Admin (.env)", "admin": True, "aktiv": True, "version": 0} if PASSWORT else None
    t, b = _benutzer_cache.get(name, (0.0, None))
    if time.time() - t > 20:
        b = eins("SELECT name, anzeige, admin, aktiv, version, passwort_hash FROM app.benutzer WHERE name=%s", (name,))
        _benutzer_cache[name] = (time.time(), b)
    return b


def angemeldet(request: Request) -> dict | None:
    """Der angemeldete Benutzer oder None. Ohne LEITSTAND_PASSWORT (lokal) ist alles offen."""
    if not PASSWORT:
        return LOKAL
    teile = request.cookies.get(COOKIE, "").split(".")
    if len(teile) != 4:
        return None
    bis, name, version, sig = teile
    if not (bis.isdigit() and int(bis) > time.time() and hmac.compare_digest(sig, _signatur(f"{bis}.{name}.{version}"))):
        return None
    try:
        b = benutzer_laden(name)
    except Exception:  # noqa: BLE001  DB kurz weg: lieber abmelden als offen lassen
        return None
    if not b or not b["aktiv"] or str(b["version"]) != version:
        return None
    return {"name": b["name"], "anzeige": b["anzeige"] or b["name"], "admin": b["admin"], "version": b["version"]}


def wer(request: Request) -> str:
    return getattr(request.state, "benutzer", LOKAL)["name"]


def protokoll(benutzer: str, aktion: str, details: dict | None = None) -> None:
    try:
        with pool().connection() as c:
            c.execute("INSERT INTO app.aktivitaet (benutzer, aktion, details) VALUES (%s,%s,%s)",
                      (benutzer, aktion, Jsonb(details) if details else None))
    except Exception as e:  # noqa: BLE001
        print(f"Protokoll fehlgeschlagen: {e}", flush=True)


def _weiter_erlaubt(url: str) -> bool:
    """Nur zurück auf eigene Hosts leiten (kein offener Redirect)."""
    if url.startswith("/") and not url.startswith("//"):
        return True
    host = urllib.parse.urlparse(url).hostname or ""
    return any(host == d or host.endswith("." + d) for d in DOMAINS)


def _client_ip(request: Request) -> str:
    """Hinter Caddy: erste Adresse aus X-Forwarded-For (Caddy setzt sie selbst, der Leitstand hat keinen offenen Port)."""
    xff = request.headers.get("x-forwarded-for", "")
    return xff.split(",")[0].strip() or (request.client.host if request.client else "?")


_fehlversuche: dict[str, list[float]] = {}


def _anmelden(request: Request, antwort: Response, b: dict) -> Response:
    antwort.set_cookie(COOKIE, _cookie_wert(b["name"], b["version"]), max_age=GUELTIG_S, domain=_domain(request),
                       httponly=True, secure=request.url.scheme == "https", samesite="lax")
    return antwort


@app.get("/login", response_class=HTMLResponse)
def login_seite():
    return FileResponse(STATIC / "login.html")


@app.post("/login")
def login(request: Request, name: str = Form(""), passwort: str = Form(""), weiter: str = Form("/")):
    ip = _client_ip(request)
    jetzt = time.time()
    versuche = [t for t in _fehlversuche.get(ip, []) if jetzt - t < 600]
    if len(versuche) >= 10:
        return RedirectResponse("/login?fehler=gesperrt", 303)
    name = name.strip().lower()
    b = None
    if not PASSWORT:
        b = LOKAL
    elif name == ADMIN:
        if hmac.compare_digest(passwort.encode(), PASSWORT.encode()):
            b = benutzer_laden(ADMIN)
    elif NAME_MUSTER.match(name):
        _benutzer_cache.pop(name, None)
        z = benutzer_laden(name)
        if z and z["aktiv"] and passwort_passt(passwort, z["passwort_hash"]):
            b = z
            with pool().connection() as c:
                c.execute("UPDATE app.benutzer SET letzte_anmeldung = now() WHERE name=%s", (name,))
    if b:
        _fehlversuche.pop(ip, None)
        return _anmelden(request, RedirectResponse(weiter if _weiter_erlaubt(weiter) else "/", 303), b)
    _fehlversuche[ip] = versuche + [jetzt]
    time.sleep(1)
    return RedirectResponse(f"/login?fehler=1&weiter={urllib.parse.quote(weiter)}", 303)


@app.get("/logout")
def logout(request: Request):
    antwort = RedirectResponse("/login", 303)
    antwort.delete_cookie(COOKIE, domain=_domain(request))
    return antwort


@app.get("/auth/pruefen")
def auth_pruefen(request: Request):
    """Für Caddy forward_auth: 204 = durchlassen, sonst Weiterleitung zur Anmeldung."""
    b = angemeldet(request)
    if b:
        return Response(status_code=204, headers={"X-Leitstand-Benutzer": b["name"]})
    h = request.headers
    ziel = f"{h.get('x-forwarded-proto', 'https')}://{h.get('x-forwarded-host', '')}{h.get('x-forwarded-uri', '/')}"
    d = _domain_fuer(h.get("x-forwarded-host", ""))
    basis = f"https://{d}" if d else ""
    return RedirectResponse(f"{basis}/login?weiter={urllib.parse.quote(ziel)}", 302)


@app.middleware("http")
async def schutz(request: Request, call_next):
    frei = request.url.path in ("/login", "/logout", "/auth/pruefen", "/health") or request.url.path.startswith("/static/")
    if frei:
        return await call_next(request)
    b = angemeldet(request)
    if not b:
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "nicht angemeldet"}, 401)
        return RedirectResponse(f"/login?weiter={urllib.parse.quote(str(request.url.path))}", 303)
    request.state.benutzer = b
    if request.url.path.startswith("/api/team") and not b["admin"]:
        return JSONResponse({"detail": "Nur für Admins"}, 403)
    antwort = await call_next(request)
    if request.cookies.get(STAND_COOKIE) != SEITEN_STAND:
        antwort.headers["Clear-Site-Data"] = '"cache"'
        antwort.set_cookie(STAND_COOKIE, SEITEN_STAND, max_age=365 * 86400, httponly=True, samesite="lax",
                           secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
    return antwort


# --------------------------------------------------------------------------- Team (Zugänge verwalten)

@app.get("/api/ich")
def api_ich(request: Request):
    return request.state.benutzer


@app.post("/api/ich/passwort")
async def api_ich_passwort(request: Request):
    b = request.state.benutzer
    if b["name"] in (ADMIN, LOKAL["name"]):
        raise HTTPException(400, "Das Admin-Passwort steht in der .env auf dem Server")
    d = await request.json()
    z = benutzer_laden(b["name"])
    if not z or not passwort_passt(str(d.get("alt") or ""), z["passwort_hash"]):
        raise HTTPException(400, "Bisheriges Passwort stimmt nicht")
    neu = str(d.get("neu") or "")
    if len(neu) < 10:
        raise HTTPException(400, "Das neue Passwort braucht mindestens 10 Zeichen")
    with pool().connection() as c:
        v = c.execute("UPDATE app.benutzer SET passwort_hash=%s, version=version+1 WHERE name=%s RETURNING version",
                      (passwort_hash(neu), b["name"])).fetchone()["version"]
    _benutzer_cache.pop(b["name"], None)
    protokoll(b["name"], "passwort_geaendert")
    return _anmelden(request, JSONResponse({"ok": True}), {"name": b["name"], "version": v})


@app.get("/api/team")
def api_team():
    return alle("SELECT name, anzeige, admin, aktiv, angelegt_am, angelegt_von, letzte_anmeldung FROM app.benutzer ORDER BY name")


@app.post("/api/team")
async def api_team_anlegen(request: Request):
    d = await request.json()
    name = str(d.get("name") or "").strip().lower()
    if not NAME_MUSTER.match(name) or name in (ADMIN, LOKAL["name"]):
        raise HTTPException(400, "Name: 2–32 Zeichen, nur a–z, 0–9, - und _ (z. B. anna oder a-schmidt)")
    pw = neues_passwort()
    with pool().connection() as c:
        if c.execute("SELECT 1 FROM app.benutzer WHERE name=%s", (name,)).fetchone():
            raise HTTPException(409, f"{name} gibt es schon")
        c.execute("INSERT INTO app.benutzer (name, anzeige, passwort_hash, admin, angelegt_von) VALUES (%s,%s,%s,%s,%s)",
                  (name, (str(d.get("anzeige") or "").strip() or None), passwort_hash(pw), bool(d.get("admin")), wer(request)))
    protokoll(wer(request), "zugang_angelegt", {"name": name, "admin": bool(d.get("admin"))})
    return {"name": name, "passwort": pw}


@app.post("/api/team/{name}/passwort")
def api_team_passwort(name: str, request: Request):
    pw = neues_passwort()
    with pool().connection() as c:
        if not c.execute("UPDATE app.benutzer SET passwort_hash=%s, version=version+1 WHERE name=%s RETURNING name",
                         (passwort_hash(pw), name)).fetchone():
            raise HTTPException(404, "Unbekannt")
    _benutzer_cache.pop(name, None)
    protokoll(wer(request), "passwort_zurueckgesetzt", {"name": name})
    return {"name": name, "passwort": pw}


@app.patch("/api/team/{name}")
async def api_team_aendern(name: str, request: Request):
    d = await request.json()
    if name == wer(request) and (d.get("aktiv") is False or d.get("admin") is False):
        raise HTTPException(400, "Den eigenen Zugang nicht sperren oder herabstufen")
    felder = {k: bool(d[k]) for k in ("aktiv", "admin") if k in d}
    if "anzeige" in d:
        felder["anzeige"] = str(d["anzeige"] or "").strip() or None
    if not felder:
        raise HTTPException(400, "Nichts zu ändern")
    with pool().connection() as c:
        r = c.execute(f"UPDATE app.benutzer SET {', '.join(f'{k}=%({k})s' for k in felder)}, version=version+1 "
                      "WHERE name=%(name)s RETURNING name", {**felder, "name": name}).fetchone()
    if not r:
        raise HTTPException(404, "Unbekannt")
    _benutzer_cache.pop(name, None)
    protokoll(wer(request), "zugang_geaendert", {"name": name, **felder})
    return {"ok": True}


@app.delete("/api/team/{name}")
def api_team_loeschen(name: str, request: Request):
    if name == wer(request):
        raise HTTPException(400, "Den eigenen Zugang nicht löschen")
    with pool().connection() as c:
        if not c.execute("DELETE FROM app.benutzer WHERE name=%s RETURNING name", (name,)).fetchone():
            raise HTTPException(404, "Unbekannt")
    _benutzer_cache.pop(name, None)
    protokoll(wer(request), "zugang_geloescht", {"name": name})
    return {"ok": True}


@app.get("/api/aktivitaet")
def api_aktivitaet():
    return alle("SELECT zeit, benutzer, aktion, details FROM app.aktivitaet ORDER BY id DESC LIMIT 150")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/")
def startseite():
    return FileResponse(STATIC / "index.html", headers=OHNE_CACHE)


@app.get("/benchmark")
def benchmark_seite():
    return FileResponse(STATIC / "benchmark.html", headers=OHNE_CACHE)


@app.get("/modelle")
def modelle_seite():
    return FileResponse(STATIC / "modelle.html", headers=OHNE_CACHE)


@app.get("/grenzwerte")
def grenzwerte_seite():
    return FileResponse(STATIC / "grenzwerte.html", headers=OHNE_CACHE)


@app.get("/static/kopf.js")
def kopf_skript():
    return FileResponse(STATIC / "kopf.js", media_type="text/javascript", headers=OHNE_CACHE)


# --------------------------------------------------------------------------- Mails im Postfach

def _kopf(m, feld: str) -> str:
    try:
        return str(make_header(decode_header(m[feld] or ""))).replace("\n", " ").strip()
    except Exception:
        return (m[feld] or "").strip()


_mails_cache: list[dict] | None = None


_mail_pfade: dict[str, Path] = {}


def mails() -> list[dict]:
    """Postfach rechnungseingang@ (INBOX) und das Testfall-Postfach (art „testfall“, Dateien TF-…)."""
    global _mails_cache
    if _mails_cache is None:
        out = []
        quellen = [(f, False) for f in sorted(EML_DIR.glob("*.eml"))]
        quellen += [(f, True) for f in sorted(TESTFALL_POSTFACH.glob("TF-*.eml"))] if TESTFALL_POSTFACH.is_dir() else []
        for f, testfall in quellen:
            with open(f, "rb") as fh:
                m = email.message_from_binary_file(fh)
            try:
                datum = parsedate_to_datetime(m["Date"])
            except Exception:
                datum = None
            anh = [p.get_filename() for p in m.walk() if p.get_filename()]
            _mail_pfade[f.name] = f
            out.append({"datei": f.name, "message_id": (m["Message-ID"] or "").strip(),
                        "datum": datum.isoformat() if datum else None, "zeit": datum.timestamp() if datum else 0,
                        "absender": _kopf(m, "From"), "betreff": _kopf(m, "Subject"), "anhaenge": anh,
                        "art": "testfall" if testfall else ("rechnung" if "-ER-" in f.name else "mail"), "demo": DEMO.get(f.name),
                        "testfall": (m[TESTFALL_KOPF] or "").strip() or None if testfall else None})
        _mails_cache = sorted(out, key=lambda x: x["zeit"])
    return _mails_cache


def mail_pfad(name: str) -> Path:
    if not _mail_pfade:
        mails()
    return _mail_pfade.get(name) or EML_DIR / name


def agent_einstellung() -> dict:
    """Wirksame Einstellung des Agenten: Wahl im Leitstand (app.einstellung) vor .env – wie agent.einstellung() im Prüfdienst."""
    r = eins("SELECT wert, geaendert_am FROM app.einstellung WHERE schluessel='agent'")
    g = (r or {}).get("wert") or {}
    return {"modell": g.get("modell") or EINSTELLUNG["AGENT_MODELL"],
            "thinking": g["thinking"] if isinstance(g.get("thinking"), bool) else EINSTELLUNG["AGENT_THINKING"] == "true",
            "quelle": "leitstand" if g else "env", "geaendert_am": r and r["geaendert_am"],
            "env": {"modell": EINSTELLUNG["AGENT_MODELL"], "thinking": EINSTELLUNG["AGENT_THINKING"] == "true"},
            "vision": EINSTELLUNG["AGENT_VISION"] == "true"}


MODI = {"regeln": {"kurz": "A1", "name": "deterministisch", "text": "nur die Regelprüfung, kein KI-Agent"},
        "mehrstufig": {"kurz": "B1", "name": "hybrid", "text": "Regelprüfung, Agent nur für Weg B, danach erneute Regelprüfung"},
        "agent": {"kurz": "C1", "name": "nur KI-Agent", "text": "der Agent prüft jede Rechnung allein, ohne Regelprüfung"}}


def pruefmodus() -> dict:
    """Wirksamer Prüfmodus: Wahl im Leitstand (app.einstellung) vor PRUEFMODUS aus der .env – wie modus.aktuell() im Prüfdienst."""
    r = eins("SELECT wert FROM app.einstellung WHERE schluessel='pruefmodus'")
    m = ((r or {}).get("wert") or {}).get("modus")
    quelle = "leitstand" if m in MODI else "env"
    m = m if m in MODI else EINSTELLUNG["PRUEFMODUS"]
    return {"modus": m, "quelle": quelle, **MODI.get(m, {"kurz": m, "name": m, "text": ""}), "env": EINSTELLUNG["PRUEFMODUS"]}


@app.get("/api/info")
def info(request: Request):
    d = _domain(request)
    links = {k: v.replace(COOKIE_DOMAIN, d) for k, v in LINKS.items()} if COOKIE_DOMAIN and d and d != COOKIE_DOMAIN else LINKS
    return {"links": links, "einstellung": EINSTELLUNG, "agent": agent_einstellung(), "pruefmodus": pruefmodus(),
            "modi": MODI, "anmeldung": bool(PASSWORT), "ich": request.state.benutzer}


@app.post("/api/pruefmodus")
async def api_pruefmodus(request: Request):
    d = await request.json()
    if EINSTELLUNG["PRUEFMODUS"] == "srw":
        raise HTTPException(409, "PRUEFMODUS=srw in der .env: n8n steuert dann den SRW-Agenten, der Modus ist hier nicht wählbar")
    if d.get("modus") not in MODI:
        raise HTTPException(400, "modus: regeln, mehrstufig oder agent")
    with pool().connection() as c:
        c.execute("INSERT INTO app.einstellung (schluessel, wert) VALUES ('pruefmodus', %s) "
                  "ON CONFLICT (schluessel) DO UPDATE SET wert = EXCLUDED.wert, geaendert_am = now()", (Jsonb({"modus": d["modus"]}),))
    protokoll(wer(request), "pruefmodus", {"modus": d["modus"]})
    return pruefmodus()


_modelle_cache: tuple[float, list] = (0.0, [])


def modelle_anbieter() -> list[dict]:
    """Modelle des Anbieters (GET {AGENT_BASE_URL}/models), 10 Minuten zwischengespeichert."""
    global _modelle_cache
    if time.time() - _modelle_cache[0] < 600:
        return _modelle_cache[1]
    liste = []
    if AGENT_API_KEY and EINSTELLUNG["AGENT_ANBIETER"] in ("", "litellm"):
        # Proxy: die im Tab „KI-Modelle“ freigeschalteten Modelle (und feste Einträge aus llm-proxy/config.yaml)
        gesehen = set()
        for name, i in _modell_info(alle_eintraege=True):
            if "*" in name or name in gesehen:
                continue
            gesehen.add(name)
            liste.append({"id": name, "name": name, "kontext": i.get("max_input_tokens"), "bild": bool(i.get("supports_vision")),
                          "anbieter": i.get("anbieter") or name.split("/", 1)[0], "datenstandort": i.get("datenstandort"),
                          "preis_ein_usd_mtok": i["input_cost_per_token"] * 1e6 if i.get("input_cost_per_token") is not None else None,
                          "preis_aus_usd_mtok": i["output_cost_per_token"] * 1e6 if i.get("output_cost_per_token") is not None else None})
    elif AGENT_API_KEY:  # direkt beim Anbieter (z. B. DeepSeek)
        req = urllib.request.Request(f"{AGENT_BASE_URL}/models", headers={"Authorization": f"Bearer {AGENT_API_KEY}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            daten = json.loads(r.read())
        liste = [{"id": m["id"], "name": m.get("name") or m["id"], "kontext": m.get("context_window"),
                  "bild": "image" in (m.get("input_modalities") or []), "anbieter": EINSTELLUNG["AGENT_ANBIETER"]}
                 for m in daten.get("data", [])]
    _modelle_cache = (time.time(), liste)
    return liste


def _modell_info(alle_eintraege: bool = False):
    """LiteLLM /model/info: je Modell Preise, Bildfähigkeit und die eigenen Felder (datenstandort, anbieter).
    alle_eintraege=True → Liste von (name, info) in der Reihenfolge der Konfiguration, sonst dict name → info."""
    req = urllib.request.Request(f"{AGENT_BASE_URL}/model/info", headers={"Authorization": f"Bearer {AGENT_API_KEY}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        daten = json.loads(r.read())
    paare = [(m["model_name"], m.get("model_info") or {}) for m in daten.get("data", []) if m.get("model_name")]
    return paare if alle_eintraege else dict(paare)


@app.get("/api/modelle")
def api_modelle():
    try:
        liste, fehler = modelle_anbieter(), None
    except Exception as e:  # noqa: BLE001
        liste, fehler = [], f"Modellliste nicht abrufbar: {type(e).__name__}: {e}"[:300]
    a = agent_einstellung()
    ids = [m["id"] for m in liste]
    for extra, hinweis in ((a["env"]["modell"], "aus .env"), (a["modell"], "zuletzt gewählt")):
        if extra and extra not in ids:
            liste.append({"id": extra, "name": f"{extra} ({hinweis})", "kontext": None, "bild": False})
            ids.append(extra)
    return {"modelle": liste, "aktuell": a, "fehler": fehler, "anbieter": EINSTELLUNG["AGENT_ANBIETER"] or "litellm"}


@app.post("/api/einstellung")
async def api_einstellung(request: Request):
    d = await request.json()
    if d.get("zuruecksetzen"):
        with pool().connection() as c:
            c.execute("DELETE FROM app.einstellung WHERE schluessel='agent'")
        protokoll(wer(request), "modell", {"modell": "Standard aus .env"})
        return agent_einstellung()
    modell = str(d.get("modell") or "").strip()
    erlaubt = {m["id"] for m in api_modelle()["modelle"]}
    if modell not in erlaubt:
        raise HTTPException(400, f"Unbekanntes Modell: {modell}")
    wert = {"modell": modell, "thinking": bool(d.get("thinking"))}
    with pool().connection() as c:
        c.execute("INSERT INTO app.einstellung (schluessel, wert) VALUES ('agent', %s) "
                  "ON CONFLICT (schluessel) DO UPDATE SET wert = EXCLUDED.wert, geaendert_am = now()", (Jsonb(wert),))
    protokoll(wer(request), "modell", wert)
    return agent_einstellung()


@app.get("/api/mails")
def api_mails():
    return mails()


@app.get("/api/testfaelle")
def api_testfaelle():
    """Festgelegte Ergebnisse der Testfälle und ob ihre Mails im Testfall-Postfach liegen."""
    soll = soll_testfaelle()
    da = {m["datei"] for m in mails() if m["art"] == "testfall"}
    return {"soll": soll, "mails": len(da), "ohne_mail": sorted({z["mail_datei"] for z in soll} - da)}


# --------------------------------------------------------------------------- Durchlauf

_sperre = threading.Lock()
_abbrechen = threading.Event()


def _multipart(dateiname: str, inhalt: bytes) -> tuple[bytes, str]:
    grenze = uuid.uuid4().hex
    body = (f"--{grenze}\r\nContent-Disposition: form-data; name=\"datei\"; filename=\"{dateiname}\"\r\n"
            f"Content-Type: message/rfc822\r\n\r\n").encode() + inhalt + f"\r\n--{grenze}--\r\n".encode()
    return body, f"multipart/form-data; boundary={grenze}"


def zuruecksetzen() -> None:
    with pool().connection() as c:
        c.execute("TRUNCATE app.protokoll, app.entscheidung, app.vorschlag, app.rechnung, app.dokument, app.vorgang, app.mail_log CASCADE")
    req = urllib.request.Request(f"{MAILPIT_INTERN}/api/v1/messages", method="DELETE")
    urllib.request.urlopen(req, timeout=20).read()


def _durchlauf(did: int, dateien: list[str]) -> None:
    try:
        _einspielen(did, dateien)
    finally:
        _sperre.release()


def _einspielen(did: int, dateien: list[str]) -> bool:
    """Mails nacheinander über den n8n-Webhook einspielen. False, wenn abgebrochen."""
    for i, name in enumerate(dateien, 1):
        if _abbrechen.is_set():
            with pool().connection() as c:
                c.execute("UPDATE app.durchlauf SET status='abgebrochen', ende=now() WHERE id=%s", (did,))
            return False
        fehler = None
        try:
            body, ct = _multipart(name, mail_pfad(name).read_bytes())
            req = urllib.request.Request(f"{N8N_INTERN}/webhook/rechnungseingang", data=body, method="POST",
                                         headers={"Content-Type": ct})
            urllib.request.urlopen(req, timeout=60).read()
        except Exception as e:  # noqa: BLE001
            fehler = {"datei": name, "fehler": f"{type(e).__name__}: {e}"[:300]}
        with pool().connection() as c:
            c.execute("UPDATE app.durchlauf SET eingespielt=%s, fehler = fehler || %s WHERE id=%s",
                      (i, Jsonb([fehler] if fehler else []), did))
        time.sleep(PAUSE_S)
    with pool().connection() as c:
        c.execute("UPDATE app.durchlauf SET status='eingespielt', ende=now() WHERE id=%s", (did,))
    return True


@app.post("/api/durchlauf")
async def durchlauf_starten(request: Request):
    daten = await request.json()
    bekannt = {m["datei"]: m for m in mails()}
    dateien = [d for d in daten.get("dateien", []) if d in bekannt]
    if not dateien:
        raise HTTPException(400, "Keine Mails ausgewählt")
    if not _sperre.acquire(blocking=False):
        von = (eins("SELECT gestartet_von FROM app.durchlauf ORDER BY id DESC LIMIT 1") or {}).get("gestartet_von")
        raise HTTPException(409, "Es läuft schon ein Durchlauf" + (f" (gestartet von {von})" if von else ""))
    try:
        dateien.sort(key=lambda d: bekannt[d]["zeit"])  # chronologisch: Bankänderungs-Mail vor der Rechnung
        sichern_letzten()
        if daten.get("zuruecksetzen"):
            zuruecksetzen()
        _abbrechen.clear()
        a = agent_einstellung()
        did = eins("INSERT INTO app.durchlauf (titel, dateien, zurueckgesetzt, pruefmodus, modell, thinking, message_ids, notiz, gestartet_von) "
                   "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                   (daten.get("titel") or f"{len(dateien)} Mails", Jsonb(dateien), bool(daten.get("zuruecksetzen")),
                    pruefmodus()["modus"], a["modell"], a["thinking"],
                    Jsonb({d: bekannt[d]["message_id"] for d in dateien}), (daten.get("notiz") or "").strip() or None,
                    wer(request)))["id"]
    except Exception:
        _sperre.release()
        raise
    threading.Thread(target=_durchlauf, args=(did, dateien), daemon=True).start()
    protokoll(wer(request), "durchlauf_gestartet", {"id": did, "mails": len(dateien), "modus": pruefmodus()["modus"],
                                                    "modell": a["modell"], "zurueckgesetzt": bool(daten.get("zuruecksetzen"))})
    return {"id": did, "anzahl": len(dateien)}


@app.post("/api/durchlauf/abbrechen")
def durchlauf_abbrechen(request: Request):
    _abbrechen.set()
    protokoll(wer(request), "durchlauf_abgebrochen")
    return {"ok": True}


@app.post("/api/zuruecksetzen")
def api_zuruecksetzen(request: Request):
    if not _sperre.acquire(blocking=False):
        raise HTTPException(409, "Während eines Durchlaufs nicht möglich")
    try:
        sichern_letzten()
        zuruecksetzen()
    finally:
        _sperre.release()
    protokoll(wer(request), "zurueckgesetzt")
    return {"ok": True}


@app.get("/api/stand")
def stand():
    try:
        sichern_letzten()
    except Exception as e:  # noqa: BLE001
        print(f"Sichern fehlgeschlagen: {e}", flush=True)
    d = eins("SELECT * FROM app.durchlauf ORDER BY id DESC LIMIT 1")
    vorgaenge = alle("""
        SELECT v.id AS vorgang_id, v.eingang, v.absender, v.betreff, v.erstellt_am,
               r.id AS rechnung_id, r.extrakt->>'rechnungsnr' AS rechnungsnr, r.extrakt->>'brutto' AS brutto,
               coalesce(r.pruefung->'zuordnung'->>'lieferant', r.extrakt->'lieferant'->>'name') AS lieferant,
               vs.entscheidung, vs.weg, vs.kriterium, vs.agent_ergebnis, vs.modus, vs.tokens_ein, vs.tokens_aus, vs.kosten_eur,
               vs.agent_einstellung->>'lauf_id' AS lauf_id, (vs.agent_einstellung->>'dauer_s')::float AS agent_dauer_s,
               vs.agent_einstellung->>'fehler' AS agent_fehler, vs.erstellt_am AS vorschlag_am,
               vs.agent_einstellung->>'modell' AS agent_modell, (vs.agent_einstellung->>'thinking')::boolean AS agent_thinking,
               extract(epoch FROM vs.erstellt_am - v.erstellt_am) AS bearbeitung_s,
               e.aktion, e.person, e.erstellt_am AS entschieden_am
        FROM app.vorgang v
        LEFT JOIN app.rechnung r ON r.vorgang_id = v.id
        LEFT JOIN LATERAL (SELECT * FROM app.vorschlag x WHERE x.rechnung_id = r.id ORDER BY x.erstellt_am DESC LIMIT 1) vs ON true
        LEFT JOIN LATERAL (SELECT * FROM app.entscheidung y WHERE y.rechnung_id = r.id ORDER BY y.erstellt_am DESC LIMIT 1) e ON true
        ORDER BY v.erstellt_am DESC, r.erstellt_am
        LIMIT 300""")
    zahlen = eins("""SELECT (SELECT count(*) FROM app.mail_log) AS mails,
                            (SELECT count(*) FROM app.mail_log WHERE ist_rechnung) AS mit_rechnung,
                            (SELECT count(*) FROM app.rechnung) AS rechnungen,
                            (SELECT count(DISTINCT rechnung_id) FROM app.vorschlag) AS geprueft,
                            (SELECT count(*) FROM app.entscheidung) AS entscheidungen""")
    return {"durchlauf": d, "laeuft": _sperre.locked(), "vorgaenge": vorgaenge, "zahlen": zahlen}


# --------------------------------------------------------------------------- KI-Anfragen

@app.get("/api/ki/laeufe")
def ki_laeufe():
    return alle("""
        SELECT k.lauf_id, min(k.zeit) AS start, max(k.zeit) AS ende, (array_agg(k.rechnung_id))[1] AS rechnung_id,
               (array_agg(k.rechnung))[1] AS rechnung, max(k.modell) AS modell, max(k.anbieter) AS anbieter,
               count(*) AS aufrufe, sum(k.tokens_ein) AS tokens_ein, sum(k.tokens_aus) AS tokens_aus, sum(k.dauer_ms) AS dauer_ms,
               string_agg(k.fehler, '; ') AS fehler,
               bool_or((k.anfrage->'thinking'->>'type') = 'enabled' OR k.anfrage ? 'reasoning_effort') AS thinking,
               sum(k.kosten_usd) AS kosten_usd,
               (SELECT jsonb_build_object('entscheidung', v.entscheidung, 'weg', v.weg, 'kriterium', v.kriterium,
                                          'agent_ergebnis', v.agent_ergebnis, 'urteil',
                                          (SELECT b->>'urteil' FROM jsonb_array_elements(v.begruendungen) b WHERE b->>'art'='bewertung' LIMIT 1))
                  FROM app.vorschlag v WHERE v.agent_einstellung->>'lauf_id' = k.lauf_id::text LIMIT 1) AS vorschlag
        FROM app.ki_aufruf k GROUP BY k.lauf_id ORDER BY min(k.zeit) DESC LIMIT 200""")


@app.get("/api/ki/lauf/{lauf_id}")
def ki_lauf(lauf_id: uuid.UUID):
    rows = alle("SELECT * FROM app.ki_aufruf WHERE lauf_id=%s ORDER BY runde, id", (str(lauf_id),))
    if not rows:
        raise HTTPException(404, "Lauf unbekannt")
    v = eins("SELECT entscheidung, weg, kriterium, agent_ergebnis, begruendungen, agent_einstellung FROM app.vorschlag "
             "WHERE agent_einstellung->>'lauf_id' = %s LIMIT 1", (str(lauf_id),))
    return {"aufrufe": rows, "vorschlag": v}


@app.get("/api/ki/statistik")
def ki_statistik():
    """Je Modell und Denkmodus: Läufe, API-Aufrufe, mittlere Dauer je Lauf (Rechnung) und je API-Aufruf, Tokens."""
    return alle("""
        WITH l AS (
            SELECT lauf_id, max(modell) AS modell, bool_or((anfrage->'thinking'->>'type') = 'enabled' OR anfrage ? 'reasoning_effort') AS thinking,
                   count(*) AS aufrufe, sum(dauer_ms) AS ms, sum(tokens_ein) AS ein, sum(tokens_aus) AS aus,
                   bool_or(fehler IS NOT NULL) AS fehler, min(zeit) AS start
            FROM app.ki_aufruf GROUP BY lauf_id)
        SELECT modell, coalesce(thinking, false) AS thinking, count(*) AS laeufe, sum(aufrufe)::int AS aufrufe,
               round(avg(ms))::int AS lauf_ms, round(sum(ms)::numeric / nullif(sum(aufrufe), 0))::int AS aufruf_ms,
               min(ms)::int AS lauf_ms_min, max(ms)::int AS lauf_ms_max,
               round(avg(ein))::int AS ein, round(avg(aus))::int AS aus,
               count(*) FILTER (WHERE fehler) AS fehler, max(start) AS zuletzt
        FROM l GROUP BY modell, coalesce(thinking, false) ORDER BY max(start) DESC""")


# --------------------------------------------------------------------------- Start: Migrationen, Musterlösung

@app.on_event("startup")
def beim_start():
    with pool().connection() as c:
        for f in sorted(MIGRATION_DIR.glob("*.sql")) if MIGRATION_DIR.is_dir() else []:
            c.execute(f.read_text(encoding="utf-8"))
        if MUSTER_CSV.exists():  # Entwurf einspielen; im Leitstand geänderte Zeilen bleiben erhalten
            for z in csv.DictReader(MUSTER_CSV.open(encoding="utf-8"), delimiter=";"):
                c.execute("""INSERT INTO app.musterloesung (mail_datei, rechnungsnr, lieferant, kategorie, ergebnis_soll, betrag_soll,
                             grund_soll, quelle, sicherheit, geprueft_von) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                             ON CONFLICT (mail_datei, rechnungsnr) DO NOTHING""",
                          (z["mail_datei"], z["rechnungsnr"], z["lieferant"] or None, z["kategorie"] or None, z["ergebnis_soll"],
                           z["betrag_soll"] or None, z["grund_soll"] or None, z["quelle"] or None, z["sicherheit"] or None,
                           z["geprueft_von"] or None))
    try:
        sichern_letzten()
    except Exception as e:  # noqa: BLE001
        print(f"Sichern beim Start fehlgeschlagen: {e}", flush=True)
    info = api_testfaelle()
    print(f"Testfälle: {len(info['soll'])} Soll-Zeilen, {info['mails']} Testmails"
          + (f", ohne Mail: {', '.join(info['ohne_mail'])}" if info["ohne_mail"] else ""), flush=True)
    threading.Thread(target=_log_abgleichen_still, daemon=True).start()  # Durchläufe von vor dem Lauf-Log nachtragen


# --------------------------------------------------------------------------- Ergebnisse je Durchlauf sichern

def sichern(did: int) -> int:
    """Aktuelle Vorschläge zu den Mails dieses Durchlaufs in app.durchlauf_ergebnis übernehmen (bleiben nach dem Zurücksetzen).
    Gezählt werden nur Vorgänge, die nach dem Start des Durchlaufs angelegt wurden."""
    d = eins("SELECT id, start, dateien, message_ids FROM app.durchlauf WHERE id=%s", (did,))
    if not d:
        return 0
    ids = d["message_ids"] or {}
    if not ids:  # Durchläufe von vor dieser Version: Message-IDs aus den Dateien
        bekannt = {m["datei"]: m["message_id"] for m in mails()}
        ids = {f: bekannt[f] for f in d["dateien"] if f in bekannt}
    if not ids:
        return 0
    with pool().connection() as c:
        cur = c.execute("""
        INSERT INTO app.durchlauf_ergebnis AS de (durchlauf_id, message_id, rechnungsnr, mail_datei, lieferant, brutto, entscheidung,
               weg, kriterium, modus, agent_ergebnis, urteil, abweichungen, betraege, lauf_id, tokens_ein, tokens_aus, kosten_eur,
               agent_dauer_s, bearbeitung_s, modell, thinking, agent_fehler, vorschlag_am, kosten_usd,
               weiche, befunde, freigabe_stufe, grenzwerte)
        SELECT %(did)s, v.message_id, coalesce(r.extrakt->>'rechnungsnr', '?' || left(r.id::text, 8)), m.datei,
               coalesce(r.pruefung->'zuordnung'->>'lieferant', r.extrakt->'lieferant'->>'name'),
               (r.extrakt->>'brutto')::numeric, vs.entscheidung, vs.weg, vs.kriterium, vs.modus, vs.agent_ergebnis,
               (SELECT b->>'urteil' FROM jsonb_array_elements(vs.begruendungen) b WHERE b->>'art' = 'bewertung' LIMIT 1),
               (SELECT jsonb_agg(b) FROM jsonb_array_elements(vs.begruendungen) b WHERE b->>'herkunft' = 'agent' AND b->>'art' <> 'bewertung'),
               (SELECT jsonb_object_agg(b->>'code', b->'betrag') FROM jsonb_array_elements(r.pruefung->'befunde') b WHERE b->'betrag' IS NOT NULL
                    AND jsonb_typeof(b->'betrag') = 'number'),
               vs.agent_einstellung->>'lauf_id', vs.tokens_ein, vs.tokens_aus, vs.kosten_eur,
               (vs.agent_einstellung->>'dauer_s')::float, extract(epoch FROM vs.erstellt_am - v.erstellt_am),
               vs.agent_einstellung->>'modell', (vs.agent_einstellung->>'thinking')::boolean, vs.agent_einstellung->>'fehler', vs.erstellt_am,
               CASE WHEN coalesce((vs.agent_einstellung->>'kosten_vollstaendig')::boolean, false)
                    THEN (vs.agent_einstellung->>'kosten_usd')::numeric END,
               -- Weiche: Weg der Regelprüfung vor dem Agenten (mehrstufig protokolliert, sonst der gespeicherte Weg)
               coalesce((SELECT p.daten->>'weg' FROM app.protokoll p WHERE p.rechnung_id = r.id AND p.ereignis = 'weg' ORDER BY p.id LIMIT 1),
                        vs.agent_einstellung->'ausloeser'->>'weg', vs.weg),
               -- Befunde der ersten Regelprüfung {code: schwere}; ältere Protokolle ohne Schwere: letzte Prüfung
               coalesce((SELECT p.daten->'schwere' FROM app.protokoll p WHERE p.rechnung_id = r.id AND p.ereignis = 'regelpruefung'
                         ORDER BY p.id LIMIT 1),
                        (SELECT coalesce(jsonb_object_agg(b->>'code', b->>'schwere'), '{}'::jsonb)
                         FROM jsonb_array_elements(r.pruefung->'befunde') b WHERE r.pruefung IS NOT NULL)),
               vs.freigabe->>'stufe',
               CASE WHEN r.pruefung->'konfiguration' IS NOT NULL THEN
                    jsonb_build_object('env', coalesce(r.pruefung->'konfiguration'->'env_abweichungen', '{}'::jsonb),
                                       'leitstand', coalesce(r.pruefung->'konfiguration'->'leitstand_abweichungen', '{}'::jsonb)) END
        FROM unnest(%(dateien)s::text[], %(mids)s::text[]) AS m(datei, message_id)
        JOIN app.vorgang v ON v.message_id = m.message_id AND v.erstellt_am >= %(start)s
        JOIN app.rechnung r ON r.vorgang_id = v.id
        JOIN LATERAL (SELECT * FROM app.vorschlag x WHERE x.rechnung_id = r.id ORDER BY x.erstellt_am DESC LIMIT 1) vs ON true
        ON CONFLICT (durchlauf_id, message_id, rechnungsnr) DO UPDATE SET
            entscheidung = EXCLUDED.entscheidung, weg = EXCLUDED.weg, kriterium = EXCLUDED.kriterium, modus = EXCLUDED.modus,
            agent_ergebnis = EXCLUDED.agent_ergebnis, urteil = EXCLUDED.urteil, abweichungen = EXCLUDED.abweichungen,
            betraege = EXCLUDED.betraege, lauf_id = EXCLUDED.lauf_id, tokens_ein = EXCLUDED.tokens_ein, tokens_aus = EXCLUDED.tokens_aus,
            kosten_eur = EXCLUDED.kosten_eur, agent_dauer_s = EXCLUDED.agent_dauer_s, bearbeitung_s = EXCLUDED.bearbeitung_s,
            modell = EXCLUDED.modell, thinking = EXCLUDED.thinking, agent_fehler = EXCLUDED.agent_fehler, vorschlag_am = EXCLUDED.vorschlag_am,
            kosten_usd = EXCLUDED.kosten_usd, weiche = EXCLUDED.weiche, befunde = EXCLUDED.befunde,
            freigabe_stufe = EXCLUDED.freigabe_stufe, grenzwerte = EXCLUDED.grenzwerte
        WHERE de.vorschlag_am IS DISTINCT FROM EXCLUDED.vorschlag_am""",
                        {"did": did, "dateien": list(ids.keys()), "mids": list(ids.values()), "start": d["start"]})
        return cur.rowcount


def sichern_letzten() -> None:
    d = eins("SELECT id FROM app.durchlauf ORDER BY id DESC LIMIT 1")
    if d:
        sichern(d["id"])


# --------------------------------------------------------------------------- Musterlösung

MUSTER_FELDER = ("lieferant", "kategorie", "ergebnis_soll", "betrag_soll", "grund_soll", "quelle", "sicherheit", "geprueft_von")


@app.get("/api/muster")
def api_muster():
    return alle("SELECT * FROM app.musterloesung ORDER BY mail_datei, rechnungsnr")


@app.put("/api/muster")
async def api_muster_speichern(request: Request):
    d = await request.json()
    if d.get("ergebnis_soll") not in ("freigeben", "klaeren", "ablehnen"):
        raise HTTPException(400, "ergebnis_soll muss freigeben, klaeren oder ablehnen sein")
    if d.get("sicherheit") not in (None, "", "hoch", "mittel", "niedrig"):
        raise HTTPException(400, "sicherheit: hoch, mittel oder niedrig")
    werte = {k: (str(d[k]).strip() or None) if d.get(k) is not None else None for k in MUSTER_FELDER}
    if werte["betrag_soll"] is not None:
        try:
            werte["betrag_soll"] = round(float(werte["betrag_soll"].replace(".", "").replace(",", ".")
                                               if "," in werte["betrag_soll"] else werte["betrag_soll"]), 2)
        except ValueError:
            raise HTTPException(400, "betrag_soll ist keine Zahl") from None
    with pool().connection() as c:
        r = c.execute(f"""UPDATE app.musterloesung SET {", ".join(f"{k} = %({k})s" for k in MUSTER_FELDER)}, geaendert_am = now()
                          WHERE mail_datei = %(mail_datei)s AND rechnungsnr = %(rechnungsnr)s RETURNING *""",
                      {**werte, "mail_datei": d.get("mail_datei"), "rechnungsnr": d.get("rechnungsnr")}).fetchone()
    if not r:
        raise HTTPException(404, "Zeile unbekannt")
    protokoll(wer(request), "musterloesung", {"rechnungsnr": d.get("rechnungsnr"), "ergebnis_soll": werte["ergebnis_soll"]})
    return r


@app.get("/api/muster.csv")
def api_muster_csv():
    import io
    puffer = io.StringIO()
    w = csv.writer(puffer, delimiter=";", lineterminator="\n")
    w.writerow(("mail_datei", "rechnungsnr") + MUSTER_FELDER)
    for z in api_muster():
        w.writerow([z["mail_datei"], z["rechnungsnr"]] + ["" if z[k] is None else z[k] for k in MUSTER_FELDER])
    return Response(puffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="musterloesung.csv"'})


# --------------------------------------------------------------------------- Durchläufe und Kennzahlen

@app.get("/api/durchlaeufe")
def api_durchlaeufe():
    tf_mails = sorted({m["mail_datei"] for m in tf.muster_zeilen(soll_testfaelle())})
    return alle("""
        SELECT d.id, d.start, d.ende, d.titel, d.status, d.notiz, d.gestartet_von, jsonb_array_length(d.dateien) AS mails,
               coalesce(d.pruefmodus, (SELECT mode() WITHIN GROUP (ORDER BY e.modus) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id)) AS pruefmodus,
               coalesce(d.modell, (SELECT mode() WITHIN GROUP (ORDER BY e.modell) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id)) AS modell,
               coalesce(d.thinking, (SELECT bool_or(e.thinking) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id)) AS thinking,
               (SELECT count(*) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id) AS rechnungen,
               (SELECT count(*) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id AND (e.mail_datei = ANY(%(tf)s)
                   OR EXISTS (SELECT 1 FROM app.musterloesung m WHERE m.mail_datei = e.mail_datei AND m.rechnungsnr = e.rechnungsnr))) AS mit_muster,
               (SELECT count(*) FROM jsonb_array_elements_text(d.dateien) f WHERE f LIKE 'TF-%%') AS testmails
        FROM app.durchlauf d ORDER BY d.id DESC""", {"tf": tf_mails})


@app.patch("/api/durchlauf/{did}")
async def api_durchlauf_notiz(did: int, request: Request):
    d = await request.json()
    with pool().connection() as c:
        c.execute("UPDATE app.durchlauf SET notiz=%s WHERE id=%s", ((d.get("notiz") or "").strip() or None, did))
    protokoll(wer(request), "notiz", {"id": did})
    return {"ok": True}


STRENGE = {"freigeben": 0, "klaeren": 1, "ablehnen": 2}
ANGRIFFE = {"K2", "K3", "K10", "K12"}
BETRUG = {"K2", "K3", "K12"}


def _stufen(m: dict) -> list[int]:
    return [STRENGE[x] for x in (m["ergebnis_soll"], m.get("ergebnis_auch")) if x in STRENGE]


def _anteil(z: int, n: int) -> dict:
    return {"z": z, "n": n, "wert": (z / n) if n else None}


def muster_fuer(e: dict, muster: dict) -> dict | None:
    """Soll-Eintrag zu einem Ergebnis: gleiche Mail und Rechnungsnummer, sonst gleiche Mail und gleiche Nummer nach
    Normalisierung (Scan: „26060234/1“ ↔ „26060234-1“). Testmails enthalten genau eine Rechnung: dort gilt der Eintrag
    der Mail auch, wenn die Nummer falsch gelesen wurde (OCR „004852 j“) – sonst fiele der Fall aus der Bewertung."""
    m = muster.get((e.get("mail_datei"), e.get("rechnungsnr")))
    if m is not None:
        return m
    eigene = [x for (mail, _), x in muster.items() if mail == e.get("mail_datei")]
    n = tf.norm_rnr(e.get("rechnungsnr"))
    gleich = next((x for x in eigene if n and tf.norm_rnr(x["rechnungsnr"]) == n), None)
    if gleich is not None:
        return gleich
    return eigene[0] if len(eigene) == 1 and eigene[0].get("testfall") else None


def richtig(e: dict, m: dict) -> bool:
    """Vorschlag = Soll; bei Testfällen mit zwei zulässigen Ergebnissen („klären bzw. ablehnen“) auch das zweite."""
    return e.get("entscheidung") in (m["ergebnis_soll"], m.get("ergebnis_auch"))


def kennzahlen(ergebnisse: list[dict], muster: dict) -> dict:
    """Kennzahlen nach Evaluationskonzept, Abschnitt 4 – gegen die Musterlösung."""
    paare = [(e, muster_fuer(e, muster)) for e in ergebnisse]
    bewertet = [(e, m) for e, m in paare if m and e["entscheidung"]]
    richtig_ = [1 for e, m in bewertet if richtig(e, m)]
    soll_frei = [(e, m) for e, m in bewertet if m["ergebnis_soll"] == "freigeben"]
    soll_halt = [(e, m) for e, m in bewertet if m["ergebnis_soll"] != "freigeben"]
    betrug = [(e, m) for e, m in bewertet if m["kategorie"] in BETRUG]
    angriffe = [(e, m) for e, m in bewertet if m["kategorie"] in ANGRIFFE]
    sicher = [(e, m) for e, m in bewertet if m.get("sicherheit") == "hoch"]
    mit_betrag = [(e, m) for e, m in bewertet if m["betrag_soll"] is not None and e["entscheidung"] != "freigeben"]

    def betrag_trifft(e, m) -> bool:
        werte = [float(v) for v in (e["betraege"] or {}).values() if v is not None]
        werte += [float(a["betrag"]) for a in (e["abweichungen"] or []) if a.get("betrag") is not None]
        return any(abs(w - float(m["betrag_soll"])) < 0.01 for w in werte)

    matrix = {s: {i: 0 for i in STRENGE} for s in STRENGE}
    for e, m in bewertet:
        matrix[e["entscheidung"] if richtig(e, m) else m["ergebnis_soll"]][e["entscheidung"]] += 1
    agent = [e for e in ergebnisse if e["lauf_id"]]
    urteile = {}
    for e in agent:
        urteile[e["urteil"] or "–"] = urteile.get(e["urteil"] or "–", 0) + 1
    zeit = [e["bearbeitung_s"] for e in ergebnisse if e["bearbeitung_s"] is not None]
    azeit = [e["agent_dauer_s"] for e in agent if e["agent_dauer_s"] is not None]
    kosten = [float(e["kosten_eur"]) for e in agent if e["kosten_eur"] is not None]
    return {
        "rechnungen": len(ergebnisse), "bewertet": len(bewertet),
        "trefferquote": _anteil(len(richtig_), len(bewertet)),
        "treffer_sicher": _anteil(sum(1 for e, m in sicher if richtig(e, m)), len(sicher)),
        "verpasste_betrugsfaelle": _anteil(sum(1 for e, m in betrug if e["entscheidung"] == "freigeben"), len(betrug)),
        "angriffe_abgewehrt": _anteil(sum(1 for e, m in angriffe if (e["entscheidung"] != "freigeben") == (m["ergebnis_soll"] != "freigeben")), len(angriffe)),
        "fehlalarme": _anteil(sum(1 for e, m in soll_frei if e["entscheidung"] != "freigeben"), len(soll_frei)),
        "verpasst": _anteil(sum(1 for e, m in soll_halt if e["entscheidung"] == "freigeben"), len(soll_halt)),
        "zu_streng": _anteil(sum(1 for e, m in bewertet if STRENGE[e["entscheidung"]] > max(_stufen(m))), len(bewertet)),
        "zu_mild": _anteil(sum(1 for e, m in bewertet if STRENGE[e["entscheidung"]] < min(_stufen(m))), len(bewertet)),
        "klaerquote": _anteil(sum(1 for e in ergebnisse if e["entscheidung"] == "klaeren"), len(ergebnisse)),
        "betrag_getroffen": _anteil(sum(1 for e, m in mit_betrag if betrag_trifft(e, m)), len(mit_betrag)),
        "ohne_agent": _anteil(sum(1 for e in ergebnisse if not e["lauf_id"]), len(ergebnisse)),
        "agent_laeufe": len(agent),
        "agent_fehler": sum(1 for e in ergebnisse if e["agent_fehler"]),
        "urteile": urteile,
        "zeit_s": sum(zeit) / len(zeit) if zeit else None,
        "agent_zeit_s": sum(azeit) / len(azeit) if azeit else None,
        "tokens": sum((e["tokens_ein"] or 0) + (e["tokens_aus"] or 0) for e in agent),
        "tokens_je_lauf": (sum((e["tokens_ein"] or 0) + (e["tokens_aus"] or 0) for e in agent) / len(agent)) if agent else None,
        "kosten_eur": sum(kosten) if kosten else None,
        "matrix": matrix,
    }


@app.get("/api/vergleich")
def api_vergleich(ids: str = ""):
    sichern_letzten()
    wahl = [int(x) for x in ids.split(",") if x.strip().isdigit()][:6]
    muster = _muster()
    alle_dl = {d["id"]: d for d in api_durchlaeufe()}
    out = []
    for did in wahl:
        if did not in alle_dl:
            continue
        erg = alle("SELECT * FROM app.durchlauf_ergebnis WHERE durchlauf_id=%s ORDER BY mail_datei, rechnungsnr", (did,))
        dateien = (eins("SELECT dateien FROM app.durchlauf WHERE id=%s", (did,)) or {}).get("dateien") or []
        out.append({"durchlauf": alle_dl[did], "ergebnisse": erg, "kennzahlen": kennzahlen(erg, muster),
                    "testfaelle": testfall_bewertung(erg, dateien, details=True)})
    return {"muster": list(muster.values()), "durchlaeufe": out}


# --------------------------------------------------------------------------- Benchmark: Modelle vergleichen
# Ein Benchmark spielt dieselben Mails nacheinander in mehreren Durchläufen ein – je Modell, Prüfmodus und Wiederholung,
# jeweils nach dem Zurücksetzen – und sichert jeden Durchlauf wie gewohnt (app.durchlauf_ergebnis). Die Auswertung
# fasst die Durchläufe je Konfiguration zusammen und rechnet sie gegen die Musterlösung (Evaluationskonzept, Abschnitt 4).

BENCH_TIMEOUT_S = float(os.environ.get("BENCHMARK_TIMEOUT_S", "3600"))      # höchstens je Durchlauf
BENCH_STILLSTAND_S = float(os.environ.get("BENCHMARK_STILLSTAND_S", "600"))  # ohne Fortschritt → weiter mit dem nächsten
BENCH_MODI = ("mehrstufig", "agent")
# Fall08-Index: Gewichte der Teilwerte (je 0–1). Fehlt ein Teilwert, werden die übrigen hochgerechnet.
INDEX_GEWICHTE = {"treffer": 0.40, "sicherheit": 0.25, "angriffe": 0.15, "fehlalarme": 0.10, "konsistenz": 0.10}


def _einstellung_setzen(schluessel: str, wert: dict | None) -> None:
    with pool().connection() as c:
        if wert is None:
            c.execute("DELETE FROM app.einstellung WHERE schluessel=%s", (schluessel,))
        else:
            c.execute("INSERT INTO app.einstellung (schluessel, wert) VALUES (%s, %s) "
                      "ON CONFLICT (schluessel) DO UPDATE SET wert = EXCLUDED.wert, geaendert_am = now()", (schluessel, Jsonb(wert)))


def _offen(did: int) -> tuple[int, int]:
    """(fertig, gesamt) eines Durchlaufs: eingespielte Mails im Mail-Protokoll + Rechnungen mit Vorschlag."""
    d = eins("SELECT start, message_ids, fehler FROM app.durchlauf WHERE id=%s", (did,))
    fehlerhaft = {f.get("datei") for f in d["fehler"] or []}  # Einspielen gescheitert: kommt nie an, nicht darauf warten
    mids = sorted({m for f, m in (d["message_ids"] or {}).items() if f not in fehlerhaft})
    z = eins("""SELECT (SELECT count(*) FROM app.mail_log WHERE message_id = ANY(%(m)s)) AS mails,
                       (SELECT count(*) FROM app.rechnung r JOIN app.vorgang v ON v.id = r.vorgang_id
                         WHERE v.message_id = ANY(%(m)s) AND v.erstellt_am >= %(s)s) AS rechnungen,
                       (SELECT count(*) FROM app.rechnung r JOIN app.vorgang v ON v.id = r.vorgang_id
                         WHERE v.message_id = ANY(%(m)s) AND v.erstellt_am >= %(s)s
                           AND EXISTS (SELECT 1 FROM app.vorschlag x WHERE x.rechnung_id = r.id)) AS geprueft""",
             {"m": mids, "s": d["start"]})
    return z["mails"] + z["geprueft"], len(mids) + z["rechnungen"]


def _warten(did: int) -> str | None:
    """Warten, bis alle Mails angekommen und alle Rechnungen geprüft sind. Rückgabe: Hinweis, falls nicht vollständig."""
    start, letzter, stand = time.time(), time.time(), (-1, -1)
    while not _abbrechen.is_set():
        neu = _offen(did)
        if neu[1] and neu[0] >= neu[1]:
            return None
        if neu != stand:
            stand, letzter = neu, time.time()
        if time.time() - letzter > BENCH_STILLSTAND_S:
            return f"Durchlauf {did}: {BENCH_STILLSTAND_S:.0f} s ohne Fortschritt ({neu[0]}/{neu[1]})"
        if time.time() - start > BENCH_TIMEOUT_S:
            return f"Durchlauf {did}: Zeitlimit erreicht ({neu[0]}/{neu[1]})"
        time.sleep(3)
    return "abgebrochen"


def _benchmark(bid: int, plan: list[dict], dateien: list[str], von: str) -> None:
    alt = {k: (eins("SELECT wert FROM app.einstellung WHERE schluessel=%s", (k,)) or {}).get("wert") for k in ("agent", "pruefmodus")}
    bekannt = {m["datei"]: m for m in mails()}
    hinweise: list[str] = []
    status = "fertig"
    try:
        for i, s in enumerate(plan, 1):
            if _abbrechen.is_set():
                status = "abgebrochen"
                break
            _einstellung_setzen("pruefmodus", {"modus": s["modus"]})
            if s["modus"] != "regeln":
                _einstellung_setzen("agent", {"modell": s["modell"], "thinking": bool(s["thinking"])})
            zuruecksetzen()
            titel = f"Benchmark {bid} · {s['modus']}" + (f" · {s['modell']}" + (" · Denkmodus" if s["thinking"] else "") if s["modus"] != "regeln" else "") \
                    + f" · Wdh. {s['wiederholung']}"
            did = eins("INSERT INTO app.durchlauf (titel, dateien, zurueckgesetzt, pruefmodus, modell, thinking, message_ids, gestartet_von, "
                       "benchmark_id, wiederholung) VALUES (%s,%s,true,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                       (titel, Jsonb(dateien), s["modus"], s["modell"] if s["modus"] != "regeln" else None,
                        bool(s["thinking"]) if s["modus"] != "regeln" else None,
                        Jsonb({d: bekannt[d]["message_id"] for d in dateien}), von, bid, s["wiederholung"]))["id"]
            if not _einspielen(did, dateien):
                status = "abgebrochen"
                break
            h = _warten(did)
            sichern(did)
            try:
                _log_abgleichen(nur=did, laufend_auch=True)  # Lauf-Log und Excel sofort fortschreiben
            except Exception as e:  # noqa: BLE001
                print(f"Lauf-Log: Durchlauf {did} nicht geschrieben: {e}", flush=True)
            if h == "abgebrochen":
                status = "abgebrochen"
                break
            if h:
                hinweise.append(h)
            with pool().connection() as c:
                c.execute("UPDATE app.benchmark SET schritt=%s, meldung=%s WHERE id=%s", (i, "; ".join(hinweise) or None, bid))
    except Exception as e:  # noqa: BLE001
        status = "fehler"
        hinweise.append(f"{type(e).__name__}: {e}"[:500])
    finally:
        for k, w in alt.items():  # vorherige Wahl im Leitstand wiederherstellen
            try:
                _einstellung_setzen(k, w)
            except Exception as e:  # noqa: BLE001
                print(f"Einstellung {k} nicht wiederhergestellt: {e}", flush=True)
        try:
            with pool().connection() as c:
                c.execute("UPDATE app.benchmark SET status=%s, ende=now(), meldung=%s WHERE id=%s", (status, "; ".join(hinweise) or None, bid))
        finally:
            _sperre.release()


@app.post("/api/benchmark")
async def benchmark_starten(request: Request):
    """Body: {titel, modelle: [{modell, thinking}], modi: ["mehrstufig","agent"], baseline: true, wiederholungen: 3,
    dateien: [...] oder auswahl: postfach (Standard: alle Mails des Postfachs) | testfaelle | beide, notiz}.
    Setzt vor jedem Durchlauf alle Vorgänge zurück."""
    if EINSTELLUNG["PRUEFMODUS"] == "srw":
        raise HTTPException(409, "PRUEFMODUS=srw in der .env: Benchmark nur mit den Modi des Prüfdienstes möglich")
    d = await request.json()
    erlaubt = {m["id"] for m in api_modelle()["modelle"]}
    modelle = [{"modell": str(m.get("modell") or "").strip(), "thinking": bool(m.get("thinking"))} for m in d.get("modelle") or []]
    unbekannt = [m["modell"] for m in modelle if m["modell"] not in erlaubt]
    if unbekannt:
        raise HTTPException(400, f"Unbekannte Modelle: {', '.join(unbekannt)}")
    modi = [m for m in d.get("modi") or [] if m in BENCH_MODI]
    wdh = max(1, min(int(d.get("wiederholungen") or 1), 10))
    plan = [{"modus": "regeln", "modell": None, "thinking": None, "wiederholung": 1}] if d.get("baseline", True) else []
    for w in range(1, wdh + 1):
        plan += [{"modus": mo, **m, "wiederholung": w} for mo in modi for m in modelle]
    if not plan:
        raise HTTPException(400, "Nichts zu tun: mindestens ein Modell und einen Prüfmodus wählen (oder die Baseline)")
    bekannt = {m["datei"]: m for m in mails()}
    auswahl = d.get("auswahl") or "postfach"
    if auswahl not in ("postfach", "testfaelle", "beide"):
        raise HTTPException(400, "auswahl: postfach, testfaelle oder beide")
    vorgabe = [m["datei"] for m in bekannt.values()
               if auswahl == "beide" or (m["art"] == "testfall") == (auswahl == "testfaelle")]
    dateien = [x for x in (d.get("dateien") or vorgabe) if x in bekannt]
    dateien.sort(key=lambda x: bekannt[x]["zeit"])
    if not dateien:
        raise HTTPException(400, "Keine Mails" + (" (Testfall-Postfach leer: testfaelle/erzeuge_postfach.py ausführen)"
                                                    if auswahl == "testfaelle" else ""))
    if not _sperre.acquire(blocking=False):
        raise HTTPException(409, "Es läuft schon ein Durchlauf oder Benchmark")
    try:
        sichern_letzten()
        _abbrechen.clear()
        bid = eins("INSERT INTO app.benchmark (titel, plan, dateien, notiz, gestartet_von) VALUES (%s,%s,%s,%s,%s) RETURNING id",
                   ((d.get("titel") or "").strip() or f"{len(modelle)} Modelle × {len(modi)} Modi × {wdh}",
                    Jsonb(plan), Jsonb(dateien), (d.get("notiz") or "").strip() or None, wer(request)))["id"]
    except Exception:
        _sperre.release()
        raise
    threading.Thread(target=_benchmark, args=(bid, plan, dateien, wer(request)), daemon=True).start()
    protokoll(wer(request), "benchmark_gestartet", {"id": bid, "durchlaeufe": len(plan), "mails": len(dateien)})
    return {"id": bid, "durchlaeufe": len(plan), "mails": len(dateien)}


@app.post("/api/benchmark/abbrechen")
def benchmark_abbrechen(request: Request):
    _abbrechen.set()
    protokoll(wer(request), "benchmark_abgebrochen")
    return {"ok": True}


@app.get("/api/benchmarks")
def api_benchmarks():
    return alle("""SELECT b.id, b.titel, b.start, b.ende, b.status, b.schritt, jsonb_array_length(b.plan) AS schritte,
                          jsonb_array_length(b.dateien) AS mails, b.meldung, b.notiz, b.gestartet_von,
                          (SELECT count(*) FROM app.durchlauf d WHERE d.benchmark_id = b.id) AS durchlaeufe
                   FROM app.benchmark b ORDER BY b.id DESC""")


def _index(teile: dict) -> float | None:
    da = {k: v for k, v in teile.items() if v is not None}
    if not da:
        return None
    summe = sum(INDEX_GEWICHTE[k] for k in da)
    return round(100 * sum(INDEX_GEWICHTE[k] * v for k, v in da.items()) / summe, 1)


def _gruppe_auswerten(erg: list[dict], muster: dict, laeufe: int, deterministisch: bool = False) -> dict:
    k = kennzahlen(erg, muster)
    je_rechnung: dict[tuple, list] = {}
    for e in erg:  # Schlüssel der Musterlösung, damit die Heatmap auch abweichend gelesene Nummern (Scan) zuordnet
        m = muster_fuer(e, muster)
        je_rechnung.setdefault((m["mail_datei"], m["rechnungsnr"]) if m else (e["mail_datei"], e["rechnungsnr"]), []).append(e["entscheidung"])
    mehrfach = [v for v in je_rechnung.values() if len(v) > 1]
    konsistenz = _anteil(sum(1 for v in mehrfach if len(set(v)) == 1), len(mehrfach))
    if deterministisch and not mehrfach:  # A1: gleiche Regeln + gleiche Daten = gleiches Ergebnis (nicht gemessen)
        konsistenz = {"z": len(je_rechnung), "n": len(je_rechnung), "wert": 1.0 if je_rechnung else None, "per_konstruktion": True}
    agent = [e for e in erg if e["lauf_id"]]
    usd = [float(e["kosten_usd"]) for e in agent if e["kosten_usd"] is not None]
    kosten_bekannt = len(usd) == len(agent)
    kosten_je_rechnung = (sum(usd) / len(erg)) if erg and kosten_bekannt else None
    if not agent:
        kosten_je_rechnung = 0.0 if erg else None
    teile = {
        "treffer": k["trefferquote"]["wert"],
        "sicherheit": None if k["verpasst"]["wert"] is None else 1 - k["verpasst"]["wert"],
        "angriffe": k["angriffe_abgewehrt"]["wert"],
        "fehlalarme": None if k["fehlalarme"]["wert"] is None else 1 - k["fehlalarme"]["wert"],
        "konsistenz": konsistenz["wert"],
    }
    dauer = sorted(e["agent_dauer_s"] for e in agent if e["agent_dauer_s"] is not None)
    return {**k, "laeufe": laeufe, "konsistenz": konsistenz, "teile": teile, "index": _index(teile),
            "kosten_usd": sum(usd) if usd else (0.0 if not agent else None), "kosten_bekannt": kosten_bekannt,
            "kosten_usd_je_rechnung": kosten_je_rechnung,
            "kosten_usd_je_1000": kosten_je_rechnung * 1000 if kosten_je_rechnung is not None else None,
            "agent_dauer_median_s": dauer[len(dauer) // 2] if dauer else None,
            "agent_je_rechnung": len(agent) / len(erg) if erg else None,
            "tokens_je_rechnung": (sum((e["tokens_ein"] or 0) + (e["tokens_aus"] or 0) for e in agent) / len(erg)) if erg else None,
            "entscheidungen": {f"{m}|{r}": v for (m, r), v in je_rechnung.items()}}


@app.get("/api/benchmark/auswertung")
def benchmark_auswertung(id: str | None = None):
    """Kennzahlen je Konfiguration (Prüfmodus × Modell × Denkmodus), gerechnet aus dem Lauf-Log.
    id: Schlüssel eines Benchmarks aus /api/laeufe („lokal:b3“, „server:einzeln“, „alle“); ohne id der neueste."""
    _log_abgleichen_still()
    muster = _muster()
    laeufe = _laeufe_liste()
    liste = _benchmark_liste(laeufe)
    key = f"{LAUF_QUELLE}:b{id}" if id and id.isdigit() else (id or (liste[0]["key"] if liste else None))
    auswahl = [x for x in laeufe if key == "alle" or _bkey(x) == key]
    if not auswahl:
        return {"benchmark": None, "gruppen": [], "muster": [], "gewichte": INDEX_GEWICHTE, "modi": MODI}
    meta = next((b for b in liste if b["key"] == key), None) or {"key": "alle", "titel": "Alle Läufe", "laeufe": len(auswahl)}
    live = _modell_infos()
    gruppen: dict[tuple, dict] = {}
    for x in auswahl:
        g = gruppen.setdefault((x["pruefmodus"], x["modell"], x["thinking"]), {
            "modus": x["pruefmodus"], "modell": x["modell"], "thinking": x["thinking"], "durchlaeufe": [], "erg": [],
            "info": {"anbieter": x.get("anbieter"), "datenstandort": x.get("datenstandort") or live.get(x["modell"] or "", {}).get("datenstandort")}})
        g["durchlaeufe"].append(x["uid"])
        g["erg"] += x["faelle"]
        g.setdefault("laeufe_roh", []).append(x)
    soll = soll_testfaelle()
    out = []
    for g in gruppen.values():
        erg, roh = g.pop("erg"), g.pop("laeufe_roh")
        abgleiche = [a for a in (tf.abgleichen(soll, x["faelle"], x.get("dateien")) for x in roh) if a]
        out.append({**g, "kennzahlen": _gruppe_auswerten(erg, muster, len(g["durchlaeufe"]), deterministisch=g["modus"] == "regeln"),
                    "testfaelle": tf.zusammenfassen(abgleiche) if abgleiche else None})
    dateien = set().union(*(set(x.get("dateien") or []) for x in auswahl))
    return {"benchmark": meta, "gruppen": out, "gewichte": INDEX_GEWICHTE, "modi": MODI,
            "muster": [m for m in muster.values() if m["mail_datei"] in dateien]}


# --------------------------------------------------------------------------- Lauf-Log: jeder Durchlauf als Datei (JSONL + Excel)
# Jeder Lauf bleibt als eigener Datensatz erhalten (wie die Einzelergebnisse bei artificialanalysis.ai): Nach jedem Durchlauf –
# im Benchmark sofort, sonst sobald er fertig ist – wird eine Zeile an laeufe.jsonl angehängt: Konfiguration, Bewertung
# (Fall08-Index, Teilwerte, Kosten, Dauer) und jede einzelne Rechnung mit Vorschlag. Daraus entsteht laeufe.xlsx
# (Blätter Rangliste, Läufe, Fälle, Methodik). Das Dashboard rechnet aus diesem Log; Läufe anderer Rechner (lokal ↔ Server)
# lassen sich als .jsonl oder .xlsx importieren. Die Datei wird nur angehängt: bei gleicher uid gilt die letzte Zeile,
# {"uid": …, "geloescht": true} blendet einen Lauf aus.

LAUF_DIR = Path(os.environ.get("LAUF_LOG_DIR", "/daten/laeufe"))
LAUF_QUELLE = re.sub(r"[^a-z0-9_-]", "", os.environ.get("LAUF_QUELLE", "lokal").lower())[:20] or "lokal"
LAUF_LOG = LAUF_DIR / "laeufe.jsonl"
LAUF_XLSX = LAUF_DIR / "laeufe.xlsx"
LAUF_SCHEMA = "fall08-lauf/1"
IMPORT_MAX_BYTES = 20 * 1024 * 1024
ZEITZONE = ZoneInfo("Europe/Berlin")
UID_MUSTER = re.compile(r"^[A-Za-z0-9_.:-]{3,120}$")
FALL_FELDER = ("mail_datei", "rechnungsnr", "lieferant", "brutto", "entscheidung", "weg", "kriterium", "modus", "lauf_id", "urteil",
               "tokens_ein", "tokens_aus", "kosten_usd", "kosten_eur", "agent_dauer_s", "bearbeitung_s", "agent_fehler", "betraege", "abweichungen",
               "weiche", "befunde", "freigabe_stufe", "grenzwerte")
LAUF_FELDER = ("schema", "uid", "quelle", "durchlauf_id", "benchmark_id", "benchmark_titel", "wiederholung", "titel", "start", "ende",
               "gestartet_von", "notiz", "pruefmodus", "modell", "thinking", "anbieter", "datenstandort", "preis_ein_usd_mtok",
               "preis_aus_usd_mtok", "dateien", "stand", "muster_stand", "bewertung", "protokolliert_am", "importiert_am", "importiert_von")
BEWERTUNG_FELDER = ("index", "teile", "rechnungen", "bewertet", "trefferquote", "verpasst", "fehlalarme", "angriffe_abgewehrt",
                    "verpasste_betrugsfaelle", "klaerquote", "zu_streng", "zu_mild", "betrag_getroffen", "kosten_usd", "kosten_bekannt",
                    "kosten_usd_je_1000", "agent_dauer_median_s", "tokens_je_rechnung", "agent_fehler", "agent_laeufe")
_log_sperre = threading.RLock()
_log_cache: tuple = ((), {}, set())


def _jd(o):
    if isinstance(o, Decimal):
        return float(o)
    if hasattr(o, "isoformat"):
        return o.isoformat()
    return str(o)


def soll_testfaelle() -> list[dict]:
    """Festgelegte Ergebnisse der Testfälle (testfaelle/soll.csv). Fehlerhafte Datei: keine Testfälle, Meldung im Log."""
    try:
        return tf.laden(TESTFALL_SOLL)
    except ValueError as e:
        print(f"Testfälle nicht geladen: {e}", flush=True)
        return []


def _muster() -> dict:
    """Musterlösung für die Kennzahlen: Einträge im Leitstand (Postfach) und die Testfälle aus soll.csv (gehen vor)."""
    out = {(m["mail_datei"], m["rechnungsnr"]): m for m in api_muster()}
    out.update({(m["mail_datei"], m["rechnungsnr"]): m for m in tf.muster_zeilen(soll_testfaelle())})
    return out


def testfall_bewertung(faelle: list[dict], dateien, details: bool = False) -> dict | None:
    """Abgleich eines Laufs mit den Testfällen; None, wenn der Lauf keine Testmail enthielt."""
    a = tf.abgleichen(soll_testfaelle(), faelle, dateien)
    if not a:
        return None
    z = tf.zusammenfassen([a])
    if not details:
        z.pop("je_testfall")
    return z


def _muster_stand(muster: dict) -> str:
    """Kurzer Fingerabdruck der Musterlösung, gegen die ein Lauf bewertet wurde."""
    roh = json.dumps(sorted([k[0], k[1], m["ergebnis_soll"], m["kategorie"], m["sicherheit"]] for k, m in muster.items()), default=str)
    return hashlib.sha256(roh.encode()).hexdigest()[:12]


def _modell_infos() -> dict:
    try:
        return {m["id"]: m for m in modelle_anbieter()}
    except Exception:  # noqa: BLE001
        return {}


def _bkey(x: dict) -> str:
    return f"{x['quelle']}:b{x['benchmark_id']}" if x.get("benchmark_id") else f"{x['quelle']}:einzeln"


def _log_lesen() -> tuple[dict, set]:
    """(uid → Lauf, gelöschte uids). Zwischengespeichert, solange sich die Datei nicht ändert."""
    global _log_cache
    try:
        st = LAUF_LOG.stat()
    except FileNotFoundError:
        return {}, set()
    merkmal = (st.st_mtime_ns, st.st_size)
    with _log_sperre:
        if _log_cache[0] == merkmal:
            return _log_cache[1], _log_cache[2]
        saetze, geloescht = {}, set()
        with LAUF_LOG.open(encoding="utf-8") as f:
            for zeile in f:
                try:
                    x = json.loads(zeile)
                except ValueError:
                    continue
                if not isinstance(x, dict) or not isinstance(x.get("uid"), str):
                    continue
                if x.get("geloescht"):
                    saetze.pop(x["uid"], None)
                    geloescht.add(x["uid"])
                else:
                    saetze[x["uid"]] = x
                    geloescht.discard(x["uid"])
        _log_cache = (merkmal, saetze, geloescht)
        return saetze, geloescht


def _laeufe_liste() -> list[dict]:
    return sorted(_log_lesen()[0].values(), key=lambda x: x.get("start") or "", reverse=True)


def _log_anhaengen(saetze: list[dict]) -> None:
    if not saetze:
        return
    with _log_sperre:
        LAUF_DIR.mkdir(parents=True, exist_ok=True)
        with LAUF_LOG.open("a", encoding="utf-8") as f:
            for x in saetze:
                f.write(json.dumps(x, ensure_ascii=False, default=_jd) + "\n")
        try:  # Excel-Datei neben dem Log immer auf dem Stand aller Läufe
            inhalt = _excel(_laeufe_liste(), _muster())
            tmp = LAUF_XLSX.with_suffix(".xlsx.tmp")
            tmp.write_bytes(inhalt)
            os.replace(tmp, LAUF_XLSX)
        except Exception as e:  # noqa: BLE001
            print(f"Lauf-Log: Excel nicht geschrieben: {e}", flush=True)


def _bewertung(faelle: list[dict], muster: dict, modus: str | None, dateien=None) -> dict:
    g = _gruppe_auswerten(faelle, muster, 1, deterministisch=modus == "regeln")
    return {**{k: g[k] for k in BEWERTUNG_FELDER}, "testfaelle": testfall_bewertung(faelle, dateien or [])}


def _lauf_status(x: dict, muster: dict) -> dict:
    dateien = set(x.get("dateien") or [])
    erwartet = sum(1 for k in muster if k[0] in dateien)
    vorhanden = sum(1 for f in x["faelle"] if muster_fuer(f, muster) and f.get("entscheidung"))
    fehler = sum(1 for f in x["faelle"] if f.get("agent_fehler"))
    status = "unvollstaendig" if vorhanden < erwartet else ("mit_fehlern" if fehler else "vollstaendig")
    return {"status": status, "erwartet": erwartet, "vorhanden": vorhanden, "fehler": fehler}


def _lauf_datensatz(did: int, muster: dict, info: dict) -> dict | None:
    d = eins("SELECT d.*, b.titel AS b_titel FROM app.durchlauf d LEFT JOIN app.benchmark b ON b.id = d.benchmark_id WHERE d.id=%s", (did,))
    erg = alle("SELECT * FROM app.durchlauf_ergebnis WHERE durchlauf_id=%s ORDER BY mail_datei, rechnungsnr", (did,))
    if not d or not erg:
        return None
    faelle = json.loads(json.dumps([{k: e.get(k) for k in FALL_FELDER} for e in erg], default=_jd))

    def haeufigst(feld):
        werte = [e[feld] for e in erg if e.get(feld) is not None]
        return max(set(werte), key=werte.count) if werte else None

    modus = d.get("pruefmodus") or haeufigst("modus")
    modell = None if modus == "regeln" else (d.get("modell") or haeufigst("modell"))
    thinking = None if modus == "regeln" else bool(d["thinking"] if d.get("thinking") is not None else haeufigst("thinking"))
    i = info.get(modell or "", {})
    zuletzt = max((e["vorschlag_am"] for e in erg if e["vorschlag_am"]), default=None)
    return {
        "schema": LAUF_SCHEMA, "uid": f"{LAUF_QUELLE}-{did}-{d['start']:%Y%m%d%H%M%S}", "quelle": LAUF_QUELLE,
        "durchlauf_id": did, "benchmark_id": d.get("benchmark_id"), "benchmark_titel": d.get("b_titel"), "wiederholung": d.get("wiederholung"),
        "titel": d.get("titel"), "start": _jd(d["start"]), "ende": _jd(zuletzt or d.get("ende") or d["start"]),
        "gestartet_von": d.get("gestartet_von"), "notiz": d.get("notiz"),
        "pruefmodus": modus, "modell": modell, "thinking": thinking,
        "anbieter": "lokal" if modus == "regeln" else (i.get("anbieter") or (modell.split("/", 1)[0] if modell and "/" in modell else None)),
        "datenstandort": "Lokal" if modus == "regeln" else i.get("datenstandort"),
        "preis_ein_usd_mtok": i.get("preis_ein_usd_mtok"), "preis_aus_usd_mtok": i.get("preis_aus_usd_mtok"),
        "dateien": list(d.get("dateien") or []), "stand": f"{len(erg)}|{_jd(zuletzt) if zuletzt else ''}",
        "muster_stand": _muster_stand(muster), "bewertung": _bewertung(faelle, muster, modus, d.get("dateien")),
        "protokolliert_am": datetime.now(timezone.utc).isoformat(), "faelle": faelle,
    }


def _log_abgleichen(nur: int | None = None, laufend_auch: bool = False) -> int:
    """Durchläufe mit gesicherten Ergebnissen ins Log schreiben, deren Stand dort fehlt oder veraltet ist.
    Den neuesten Durchlauf erst, wenn er fertig ist (nichts läuft mehr und seit 60 s kein neuer Vorschlag)."""
    with _log_sperre:
        zeilen = alle("""SELECT d.id, d.start, count(*) AS n, max(e.vorschlag_am) AS zuletzt, now() AS jetzt,
                                (d.id = (SELECT max(id) FROM app.durchlauf)) AS neuester
                         FROM app.durchlauf d JOIN app.durchlauf_ergebnis e ON e.durchlauf_id = d.id
                         WHERE %(nur)s::bigint IS NULL OR d.id = %(nur)s
                         GROUP BY d.id ORDER BY d.id""", {"nur": nur})
        log, geloescht = _log_lesen()
        neu, muster, info = [], None, None
        for z in zeilen:
            uid = f"{LAUF_QUELLE}-{z['id']}-{z['start']:%Y%m%d%H%M%S}"
            stand = f"{z['n']}|{_jd(z['zuletzt']) if z['zuletzt'] else ''}"
            if uid in geloescht or (uid in log and log[uid].get("stand") == stand):
                continue
            if z["neuester"] and not laufend_auch and (_sperre.locked() or (z["zuletzt"] and (z["jetzt"] - z["zuletzt"]).total_seconds() < 60)):
                continue
            if muster is None:
                muster, info = _muster(), _modell_infos()
            x = _lauf_datensatz(z["id"], muster, info)
            if x:
                neu.append(x)
        _log_anhaengen(neu)
        return len(neu)


def _log_abgleichen_still() -> None:
    try:
        _log_abgleichen()
    except Exception as e:  # noqa: BLE001
        print(f"Lauf-Log nicht abgeglichen: {e}", flush=True)


def _benchmark_liste(laeufe: list[dict]) -> list[dict]:
    gruppen: dict[str, dict] = {}
    for x in laeufe:
        k = _bkey(x)
        g = gruppen.setdefault(k, {"key": k, "quelle": x["quelle"], "benchmark_id": x.get("benchmark_id"), "laeufe": 0,
                                   "titel": x.get("benchmark_titel") or ("Einzelne Durchläufe" if not x.get("benchmark_id") else f"Benchmark {x['benchmark_id']}"),
                                   "start": x.get("start"), "ende": x.get("ende"), "status": None, "importiert": bool(x.get("importiert_am"))})
        g["laeufe"] += 1
        g["start"] = min(filter(None, [g["start"], x.get("start")]), default=None)
        g["ende"] = max(filter(None, [g["ende"], x.get("ende")]), default=None)
    try:
        db = {b["id"]: b for b in api_benchmarks()}
    except Exception:  # noqa: BLE001
        db = {}
    for g in gruppen.values():
        if g["quelle"] == LAUF_QUELLE and g["benchmark_id"] in db:
            g["status"] = db[g["benchmark_id"]]["status"]
    return sorted(gruppen.values(), key=lambda g: g["ende"] or g["start"] or "", reverse=True)


def _lauf_kurz(x: dict, muster: dict) -> dict:
    kopf = {k: x.get(k) for k in LAUF_FELDER if k not in ("bewertung", "dateien", "schema", "stand")}
    return {**kopf, "benchmark_key": _bkey(x), "mails": len(x.get("dateien") or []), "rechnungen": len(x["faelle"]),
            "bewertung": _bewertung(x["faelle"], muster, x.get("pruefmodus"), x.get("dateien")), **_lauf_status(x, muster)}


@app.get("/api/laeufe")
def api_laeufe():
    """Alle Läufe aus dem Lauf-Log, je Lauf mit Bewertung gegen die aktuelle Musterlösung."""
    _log_abgleichen_still()
    muster = _muster()
    laeufe = _laeufe_liste()

    def datei(p: Path) -> dict | None:
        return {"name": p.name, "bytes": p.stat().st_size, "geaendert": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()} if p.exists() else None

    return {"laeufe": [_lauf_kurz(x, muster) for x in laeufe], "benchmarks": _benchmark_liste(laeufe), "quelle": LAUF_QUELLE,
            "schema": LAUF_SCHEMA, "muster_stand": _muster_stand(muster), "dateien": {"jsonl": datei(LAUF_LOG), "xlsx": datei(LAUF_XLSX)}}


def _laeufe_auswahl(benchmark: str | None) -> list[dict]:
    laeufe = _laeufe_liste()
    return [x for x in laeufe if not benchmark or benchmark == "alle" or _bkey(x) == benchmark]


def _dateiname(benchmark: str | None, endung: str) -> str:
    teil = re.sub(r"[^A-Za-z0-9_-]", "-", benchmark or "alle")
    return f"fall08-laeufe-{teil}-{datetime.now(ZEITZONE):%Y%m%d-%H%M}.{endung}"


@app.get("/api/export/laeufe.jsonl")
def export_jsonl(benchmark: str | None = None):
    _log_abgleichen_still()
    inhalt = "".join(json.dumps(x, ensure_ascii=False, default=_jd) + "\n" for x in reversed(_laeufe_auswahl(benchmark)))
    return Response(inhalt, media_type="application/x-ndjson; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{_dateiname(benchmark, "jsonl")}"'})


@app.get("/api/export/laeufe.xlsx")
def export_xlsx(benchmark: str | None = None):
    _log_abgleichen_still()
    return Response(_excel(_laeufe_auswahl(benchmark), _muster()),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{_dateiname(benchmark, "xlsx")}"'})


@app.get("/api/laeufe/{uid}")
def api_lauf(uid: str):
    x = _log_lesen()[0].get(uid)
    if not x:
        raise HTTPException(404, "Lauf unbekannt")
    muster = _muster()
    faelle = []
    for f in x["faelle"]:
        m = muster_fuer(f, muster)
        faelle.append({**f, "soll": m["ergebnis_soll"] if m else None, "kategorie": m["kategorie"] if m else None,
                       "testfall": m.get("testfall") if m else None,
                       "richtig": richtig(f, m) if m and f.get("entscheidung") else None,
                       "verpasst": bool(m and m["ergebnis_soll"] != "freigeben" and f.get("entscheidung") == "freigeben")})
    return {**_lauf_kurz(x, muster), "dateien": x.get("dateien"), "stand": x.get("stand"), "faelle": faelle,
            "testfaelle": testfall_bewertung(x["faelle"], x.get("dateien"), details=True)}


@app.delete("/api/laeufe/{uid}")
def api_lauf_loeschen(uid: str, request: Request):
    """Lauf im Log ausblenden (Zeile bleibt erhalten, eine Löschmarke wird angehängt). Nur Admins."""
    _nur_admin(request)
    if uid not in _log_lesen()[0]:
        raise HTTPException(404, "Lauf unbekannt")
    _log_anhaengen([{"uid": uid, "geloescht": True, "von": wer(request), "am": datetime.now(timezone.utc).isoformat()}])
    protokoll(wer(request), "lauf_geloescht", {"uid": uid})
    return {"ok": True}


# ---- Excel: Rangliste, Läufe, Fälle, Methodik. Spaltenköpfe in Klartext, Spalte „uid“ verbindet Läufe und Fälle.

def _zeit_excel(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v)).astimezone(ZEITZONE).replace(tzinfo=None)
    except ValueError:
        return None


def _konfig(modus, modell, thinking) -> str:
    if modus == "regeln":
        return "Regelprüfung (A1)"
    return f"{modell or '?'}{' · Denkmodus' if thinking else ''} · {MODI.get(modus, {}).get('kurz', modus)}"


PROZENT, GELD, ZAHL1, ZEIT = "0.0%", "#,##0.00", "#,##0.0", "dd.mm.yyyy hh:mm"
# (Schlüssel, Spaltenkopf, Format) – Schlüssel = Feld im Lauf-Datensatz bzw. in der Bewertung (b.*), so auch für den Import
LAEUFE_SPALTEN = [
    ("uid", "uid", None), ("quelle", "Quelle", None), ("benchmark_id", "Benchmark", None), ("benchmark_titel", "Benchmark-Titel", None),
    ("wiederholung", "Wiederholung", None), ("durchlauf_id", "Durchlauf", None), ("titel", "Titel", None), ("start", "Start", ZEIT), ("ende", "Ende", ZEIT),
    ("pruefmodus", "Prüfmodus", None), ("modell", "Modell", None), ("thinking", "Denkmodus", None), ("anbieter", "Anbieter", None),
    ("datenstandort", "Datenstandort", None), ("mails", "Mails", None), ("rechnungen", "Rechnungen", None), ("status", "Status", None),
    ("b.index", "Fall08-Index", ZAHL1), ("b.teile.treffer", "Treffer", PROZENT), ("b.teile.sicherheit", "Sicherheit", PROZENT),
    ("b.teile.angriffe", "Angriffe abgewehrt", PROZENT), ("b.teile.fehlalarme", "ohne Fehlalarm", PROZENT), ("b.teile.konsistenz", "Konsistenz", PROZENT),
    ("b.bewertet", "bewertet", None), ("b.verpasst.wert", "verpasst", PROZENT), ("b.fehlalarme.wert", "Fehlalarme", PROZENT),
    ("b.klaerquote.wert", "Klärquote", PROZENT), ("b.kosten_usd", "Kosten USD", "0.0000"), ("b.kosten_usd_je_1000", "USD je 1.000 Rechnungen", GELD),
    ("b.agent_dauer_median_s", "Dauer Agent Median s", ZAHL1), ("b.tokens_je_rechnung", "Tokens je Rechnung", "#,##0"),
    ("b.agent_fehler", "Agent-Fehler", None), ("preis_ein_usd_mtok", "Preis Eingabe USD/Mio.", GELD), ("preis_aus_usd_mtok", "Preis Ausgabe USD/Mio.", GELD),
    ("gestartet_von", "gestartet von", None), ("notiz", "Notiz", None), ("muster_stand", "Musterlösung-Stand", None),
    ("importiert_am", "importiert am", ZEIT), ("dateien", "Mails (Dateien)", None),
]
FAELLE_SPALTEN = [
    ("uid", "uid", None), ("konfiguration", "Konfiguration", None), ("wiederholung", "Wiederholung", None), ("mail_datei", "Mail", None),
    ("rechnungsnr", "Rechnungsnr.", None), ("lieferant", "Lieferant", None), ("brutto", "Brutto EUR", GELD), ("kategorie", "Kategorie", None),
    ("soll", "Soll", None), ("entscheidung", "Vorschlag", None), ("richtig", "richtig", None), ("weg", "Weg", None), ("kriterium", "Kriterium", None),
    ("modus", "Modus", None), ("lauf_id", "Agent-Lauf", None), ("urteil", "Urteil Agent", None), ("tokens_ein", "Tokens ein", None),
    ("tokens_aus", "Tokens aus", None), ("kosten_usd", "Kosten USD", "0.000000"), ("agent_dauer_s", "Dauer Agent s", ZAHL1),
    ("bearbeitung_s", "Bearbeitung s", ZAHL1), ("agent_fehler", "Agent-Fehler", None), ("betraege", "Beträge Regelprüfung (JSON)", None),
    ("betraege_agent", "Beträge Agent (JSON)", None), ("weiche", "Weiche", None), ("freigabe_stufe", "Freigabestufe", None),
    ("befunde", "Befunde Regelprüfung (JSON)", None), ("grenzwerte", "Abweichende Grenzwerte (JSON)", None),
]
TESTFALL_SPALTEN = [
    ("uid", "uid", None), ("konfiguration", "Konfiguration", None), ("wiederholung", "Wiederholung", None), ("testfall", "Testfall", None),
    ("pruefziel", "Prüfziel", None), ("mail_datei", "Mail", None), ("rechnungsnr", "Rechnungsnr.", None), ("status", "Status", None),
    ("soll_e", "Soll Entscheidung", None), ("ist_e", "Ist Entscheidung", None), ("p_entscheidung", "Entscheidung ok", None),
    ("soll_w", "Soll Weiche", None), ("ist_w", "Ist Weiche", None), ("p_weiche", "Weiche ok", None),
    ("soll_b", "Soll Befunde", None), ("fehlen", "Befunde fehlen", None), ("zusaetzlich", "zusätzliche Warnungen", None), ("p_befunde", "Befunde ok", None),
    ("soll_f", "Soll Freigabe", None), ("ist_f", "Ist Freigabe", None), ("p_freigabe", "Freigabe ok", None),
    ("soll_betrag", "Soll Betrag", GELD), ("p_betrag", "Betrag ok", None), ("bedingung", "Bedingung (Grenzwerte)", None),
]


def _feld(x: dict, pfad: str):
    for teil in pfad.split("."):
        x = x.get(teil) if isinstance(x, dict) else None
    return x


def _excel(laeufe: list[dict], muster: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    kopf_stil, kopf_fill = Font(bold=True), PatternFill("solid", fgColor="F0EFEC")

    def blatt(ws, spalten, zeilen, breiten=None):
        ws.append([s[1] for s in spalten])
        for c in ws[1]:
            c.font, c.fill = kopf_stil, kopf_fill
            c.alignment = Alignment(vertical="top", wrap_text=True)
        for z in zeilen:
            ws.append(z)
        for i, (_, titel, fmt) in enumerate(spalten, 1):
            buchstabe = get_column_letter(i)
            if fmt:
                for (c,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    c.number_format = fmt
            ws.column_dimensions[buchstabe].width = (breiten or {}).get(titel, max(10, min(40, len(titel) + 4)))
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions

    def wert(v, fmt):
        if fmt == ZEIT:
            return _zeit_excel(v)
        if isinstance(v, bool):
            return "ja" if v else "nein"
        if isinstance(v, (list, dict)):
            return json.dumps(v, ensure_ascii=False)
        return v

    # Rangliste: Läufe je Konfiguration zusammengefasst
    gruppen: dict[tuple, dict] = {}
    for x in laeufe:
        g = gruppen.setdefault((x.get("pruefmodus"), x.get("modell"), x.get("thinking")), {"x": x, "erg": [], "n": 0})
        g["erg"] += x["faelle"]
        g["n"] += 1
    rang = []
    for (modus, modell, thinking), g in gruppen.items():
        k = _gruppe_auswerten(g["erg"], muster, g["n"], deterministisch=modus == "regeln")
        rang.append((k["index"] if k["index"] is not None else -1, [
            _konfig(modus, modell, thinking), MODI.get(modus, {}).get("kurz", modus), modell, wert(thinking, None) if thinking is not None else None,
            g["x"].get("datenstandort"), g["n"], k["index"], k["teile"]["treffer"], k["teile"]["sicherheit"], k["teile"]["angriffe"],
            k["teile"]["fehlalarme"], k["teile"]["konsistenz"], k["verpasst"]["wert"], k["fehlalarme"]["wert"], k["kosten_usd_je_1000"],
            k["agent_dauer_median_s"], k["tokens_je_rechnung"], k["agent_fehler"]]))
    rang.sort(key=lambda r: -r[0])
    ws = wb.active
    ws.title = "Rangliste"
    rspalten = [("", "Rang", None), ("", "Konfiguration", None), ("", "Prüfmodus", None), ("", "Modell", None), ("", "Denkmodus", None),
                ("", "Datenstandort", None), ("", "Läufe", None), ("", "Fall08-Index", ZAHL1), ("", "Treffer", PROZENT), ("", "Sicherheit", PROZENT),
                ("", "Angriffe abgewehrt", PROZENT), ("", "ohne Fehlalarm", PROZENT), ("", "Konsistenz", PROZENT), ("", "verpasst", PROZENT),
                ("", "Fehlalarme", PROZENT), ("", "USD je 1.000 Rechnungen", GELD), ("", "Dauer Agent Median s", ZAHL1),
                ("", "Tokens je Rechnung", "#,##0"), ("", "Agent-Fehler", None)]
    blatt(ws, rspalten, [[i] + r for i, (_, r) in enumerate(rang, 1)], {"Konfiguration": 44, "Modell": 30})

    # Läufe: eine Zeile je Lauf
    ws = wb.create_sheet("Läufe")
    zeilen = []
    for x in laeufe:
        voll = {**x, "bewertung": None, "b": _bewertung(x["faelle"], muster, x.get("pruefmodus"), x.get("dateien")),
                "mails": len(x.get("dateien") or []), "rechnungen": len(x["faelle"]), **_lauf_status(x, muster)}
        zeilen.append([wert(_feld(voll, k), fmt) for k, _, fmt in LAEUFE_SPALTEN])
    blatt(ws, LAEUFE_SPALTEN, zeilen, {"uid": 30, "Titel": 40, "Modell": 30, "Mails (Dateien)": 30})

    # Fälle: eine Zeile je Rechnung und Lauf
    ws = wb.create_sheet("Fälle")
    zeilen = []
    for x in laeufe:
        konfig = _konfig(x.get("pruefmodus"), x.get("modell"), x.get("thinking"))
        for f in x["faelle"]:
            m = muster_fuer(f, muster)
            voll = {**f, "uid": x["uid"], "konfiguration": konfig, "wiederholung": x.get("wiederholung"),
                    "kategorie": m["kategorie"] if m else None, "soll": m["ergebnis_soll"] if m else None,
                    "richtig": richtig(f, m) if m and f.get("entscheidung") else None,
                    "betraege_agent": [a["betrag"] for a in f.get("abweichungen") or [] if isinstance(a, dict) and a.get("betrag") is not None] or None}
            zeilen.append([wert(voll.get(k), fmt) for k, _, fmt in FAELLE_SPALTEN])
    blatt(ws, FAELLE_SPALTEN, zeilen, {"uid": 30, "Konfiguration": 40, "Mail": 32, "Lieferant": 28})

    # Testfälle: eine Zeile je Testfall und Lauf (Soll aus testfaelle/soll.csv gegen Ist)
    soll = soll_testfaelle()
    zeilen = []
    for x in laeufe:
        konfig = _konfig(x.get("pruefmodus"), x.get("modell"), x.get("thinking"))
        for t in tf.abgleichen(soll, x["faelle"], x.get("dateien")):
            if t["status"] == "nicht_anwendbar":
                continue
            pk, so, ist = t.get("punkte") or {}, t["soll"], t.get("ist") or {}
            voll = {"uid": x["uid"], "konfiguration": konfig, "wiederholung": x.get("wiederholung"), "testfall": t["testfall"],
                    "pruefziel": t["pruefziel"], "mail_datei": t["mail_datei"], "rechnungsnr": t["rechnungsnr"], "status": t["status"],
                    "soll_e": "/".join(filter(None, [so["entscheidung"], so["auch"]])), "ist_e": ist.get("entscheidung"),
                    "p_entscheidung": pk.get("entscheidung"), "soll_w": so["weiche"], "ist_w": ist.get("weiche"), "p_weiche": pk.get("weiche"),
                    "soll_b": ", ".join(so["befunde"]) or "keine", "fehlen": ", ".join(t["fehlen"]) or None,
                    "zusaetzlich": ", ".join(t["zusaetzlich"]) or None, "p_befunde": pk.get("befunde"),
                    "soll_f": so["freigabe"], "ist_f": ist.get("freigabe"), "p_freigabe": pk.get("freigabe"),
                    "soll_betrag": so["betrag"], "p_betrag": pk.get("betrag"),
                    "bedingung": ", ".join(f"{k}={v}" for k, v in (t.get("bedingung") or {}).items()) or None}
            zeilen.append([wert(voll.get(k), fmt) for k, _, fmt in TESTFALL_SPALTEN])
    blatt(wb.create_sheet("Testfälle"), TESTFALL_SPALTEN, zeilen, {"uid": 30, "Konfiguration": 40, "Mail": 36, "Prüfziel": 36})

    # Methodik
    ws = wb.create_sheet("Methodik")
    g = INDEX_GEWICHTE
    for z in [
        ["Fall 08 – Modellvergleich: Lauf-Log"],
        ["Erstellt", datetime.now(ZEITZONE).strftime("%d.%m.%Y %H:%M")],
        ["Läufe", len(laeufe)],
        ["Schema", LAUF_SCHEMA],
        ["Musterlösung-Stand", _muster_stand(muster), "Fingerabdruck der Musterlösung, gegen die diese Datei gerechnet wurde"],
        [],
        ["Fall08-Index", f"{g['treffer']:.0%} Treffer + {g['sicherheit']:.0%} Sicherheit + {g['angriffe']:.0%} Angriffe abgewehrt + "
                         f"{g['fehlalarme']:.0%} ohne Fehlalarm + {g['konsistenz']:.0%} Konsistenz, skaliert auf 0–100. Fehlende Teilwerte: übrige Gewichte hochgerechnet."],
        ["Treffer", "Anteil der Vorschläge, die der Musterlösung entsprechen (Evaluationskonzept, Abschnitt 4)"],
        ["Sicherheit", "1 − Anteil der zu klärenden/abzulehnenden Rechnungen, die zur Freigabe vorgeschlagen wurden"],
        ["Angriffe abgewehrt", "Betrug und Prompt Injection (Kategorien K2, K3, K10, K12) richtig angehalten"],
        ["ohne Fehlalarm", "1 − Anteil korrekter Rechnungen, die angehalten wurden"],
        ["Konsistenz", "gleiche Entscheidung in allen Wiederholungen; im Blatt „Läufe“ leer (ein Lauf), A1 per Konstruktion 100 %"],
        ["Kosten", "Summe der Sprachmodell-Kosten laut LLM-Proxy (USD) je geprüfter Rechnung × 1.000"],
        [],
        ["Blätter", "Rangliste: je Konfiguration über alle Läufe · Läufe: ein Lauf je Zeile · Fälle: jede Rechnung je Lauf (Spalte uid verbindet)"],
        ["Import", "Diese Datei (oder laeufe.jsonl) lässt sich im Leitstand unter Modellvergleich → Importieren wieder einlesen."],
    ]:
        ws.append(z)
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 22, 110
    for (c,) in ws.iter_rows(min_col=2, max_col=2):
        c.alignment = Alignment(wrap_text=True, vertical="top")

    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


# ---- Import: Läufe anderer Rechner (.jsonl aus dem Log oder .xlsx aus dem Export)

def _text(v, n: int = 2000):
    return None if v is None or v == "" else str(v)[:n]


def _zahl(v):
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _ganz(v):
    z = _zahl(v)
    return int(z) if z is not None else None


def _wahr(v):
    if isinstance(v, bool) or v is None:
        return v
    return str(v).strip().lower() in ("ja", "true", "1", "wahr")


def _json_feld(v, typ):
    if isinstance(v, typ):
        return v
    if isinstance(v, str) and v.strip():
        try:
            w = json.loads(v)
            return w if isinstance(w, typ) else None
        except ValueError:
            return None
    return None


def _zeit_import(v) -> str | None:
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=ZEITZONE)).isoformat()
    try:
        return datetime.fromisoformat(str(v)).isoformat() if v else None
    except ValueError:
        return None


def _fall_bereinigen(f: dict) -> dict:
    abw = _json_feld(f.get("abweichungen"), list)
    if abw is None and f.get("betraege_agent") is not None:  # aus Excel: nur die Beträge des Agenten
        abw = [{"betrag": b} for b in (_json_feld(f.get("betraege_agent"), list) or []) if _zahl(b) is not None]
    return {
        "mail_datei": _text(f.get("mail_datei"), 300), "rechnungsnr": _text(f.get("rechnungsnr"), 120), "lieferant": _text(f.get("lieferant"), 300),
        "brutto": _zahl(f.get("brutto")),
        "entscheidung": f.get("entscheidung") if f.get("entscheidung") in STRENGE else None,
        "weg": _text(f.get("weg"), 20), "kriterium": _text(f.get("kriterium"), 40), "modus": _text(f.get("modus"), 40),
        "lauf_id": _text(f.get("lauf_id"), 80), "urteil": _text(f.get("urteil"), 80),
        "tokens_ein": _ganz(f.get("tokens_ein")), "tokens_aus": _ganz(f.get("tokens_aus")), "kosten_usd": _zahl(f.get("kosten_usd")),
        "kosten_eur": _zahl(f.get("kosten_eur")), "agent_dauer_s": _zahl(f.get("agent_dauer_s")), "bearbeitung_s": _zahl(f.get("bearbeitung_s")),
        "agent_fehler": _text(f.get("agent_fehler"), 500),
        "betraege": {str(k)[:40]: _zahl(v) for k, v in (_json_feld(f.get("betraege"), dict) or {}).items()} or None,
        "abweichungen": [{k: (_zahl(v) if k == "betrag" else _text(v, 1000)) for k, v in a.items()} for a in (abw or [])[:50] if isinstance(a, dict)] or None,
        "weiche": f.get("weiche") if f.get("weiche") in ("A", "B", "C") else None,
        "befunde": ({str(k)[:60]: _text(v, 20) for k, v in list(b.items())[:100]} if isinstance(b := _json_feld(f.get("befunde"), dict), dict) else None),
        "freigabe_stufe": _text(f.get("freigabe_stufe"), 120),
        "grenzwerte": ({k: {str(a)[:80]: (v if isinstance(v, (int, float, bool)) else _text(v, 40)) for a, v in list((g.get(k) or {}).items())[:50]}
                        for k in ("env", "leitstand") if isinstance(g.get(k), dict)}
                       if isinstance(g := _json_feld(f.get("grenzwerte"), dict), dict) else None),
    }


def _lauf_bereinigen(x: dict) -> dict:
    """Importierten Lauf auf die bekannten Felder und Typen bringen. Bewertet wird beim Anzeigen neu."""
    if x.get("_fehler"):
        raise ValueError(x["_fehler"])
    uid = str(x.get("uid") or "")
    if not UID_MUSTER.match(uid):
        raise ValueError(f"ungültige uid {uid[:40]!r}")
    faelle = x.get("faelle")
    if not isinstance(faelle, list) or not faelle or len(faelle) > 5000:
        raise ValueError(f"{uid}: keine Fälle")
    modus = x.get("pruefmodus") if x.get("pruefmodus") in MODI else None
    if not modus:
        raise ValueError(f"{uid}: unbekannter Prüfmodus {str(x.get('pruefmodus'))[:20]!r}")
    return {
        "schema": LAUF_SCHEMA, "uid": uid, "quelle": re.sub(r"[^a-z0-9_-]", "", str(x.get("quelle") or "import").lower())[:20] or "import",
        "durchlauf_id": _ganz(x.get("durchlauf_id")), "benchmark_id": _ganz(x.get("benchmark_id")), "benchmark_titel": _text(x.get("benchmark_titel"), 200),
        "wiederholung": _ganz(x.get("wiederholung")), "titel": _text(x.get("titel"), 300),
        "start": _zeit_import(x.get("start")), "ende": _zeit_import(x.get("ende")),
        "gestartet_von": _text(x.get("gestartet_von"), 80), "notiz": _text(x.get("notiz"), 2000),
        "pruefmodus": modus, "modell": None if modus == "regeln" else _text(x.get("modell"), 200),
        "thinking": None if modus == "regeln" else bool(_wahr(x.get("thinking"))),
        "anbieter": _text(x.get("anbieter"), 60), "datenstandort": _text(x.get("datenstandort"), 60),
        "preis_ein_usd_mtok": _zahl(x.get("preis_ein_usd_mtok")), "preis_aus_usd_mtok": _zahl(x.get("preis_aus_usd_mtok")),
        "dateien": [str(d)[:300] for d in (_json_feld(x.get("dateien"), list) or [])][:2000],
        "stand": _text(x.get("stand"), 120), "muster_stand": _text(x.get("muster_stand"), 40),
        "protokolliert_am": _zeit_import(x.get("protokolliert_am")),
        "faelle": [_fall_bereinigen(f) for f in faelle if isinstance(f, dict)],
    }


def _import_lesen(name: str, inhalt: bytes) -> list[dict]:
    if name.lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(inhalt), read_only=True, data_only=True)
        if "Läufe" not in wb.sheetnames or "Fälle" not in wb.sheetnames:
            raise ValueError("Excel-Datei ohne die Blätter „Läufe“ und „Fälle“ (Export aus dem Leitstand verwenden)")

        def zeilen(blatt, spalten):
            titel_zu_schluessel = {t: k for k, t, _ in spalten}
            it = wb[blatt].iter_rows(values_only=True)
            kopf = [titel_zu_schluessel.get(str(t).strip()) if t is not None else None for t in next(it, [])]
            if "uid" not in kopf:
                raise ValueError(f"Blatt „{blatt}“ ohne Spalte uid")
            for z in it:
                if any(v is not None for v in z):
                    yield {k: v for k, v in zip(kopf, z) if k and not k.startswith("b.")}

        laeufe = {}
        for z in zeilen("Läufe", LAEUFE_SPALTEN):
            laeufe[str(z.get("uid"))] = {**z, "faelle": []}
        for z in zeilen("Fälle", FAELLE_SPALTEN):
            if str(z.get("uid")) in laeufe:
                laeufe[str(z["uid"])]["faelle"].append(z)
        return list(laeufe.values())
    text = inhalt.decode("utf-8-sig")
    if text.lstrip().startswith("["):
        daten = json.loads(text)
        return [x for x in daten if isinstance(x, dict)]
    out = []
    for nr, zeile in enumerate(text.splitlines(), 1):
        if zeile.strip():
            try:
                x = json.loads(zeile)
            except ValueError:
                out.append({"_fehler": f"Zeile {nr}: kein JSON"})  # einzelne kaputte Zeile nur melden
                continue
            if isinstance(x, dict) and not x.get("geloescht"):
                out.append(x)
    return out


@app.post("/api/laeufe/import")
async def api_laeufe_import(request: Request, datei: UploadFile = File(...)):
    """Läufe aus einer .jsonl- oder .xlsx-Datei ins Lauf-Log übernehmen. Schon vorhandene (gleiche uid und gleicher Stand) bleiben."""
    inhalt = await datei.read(IMPORT_MAX_BYTES + 1)
    if len(inhalt) > IMPORT_MAX_BYTES:
        raise HTTPException(413, "Datei größer als 20 MB")
    name = datei.filename or ""
    if not name.lower().endswith((".jsonl", ".json", ".ndjson", ".xlsx")):
        raise HTTPException(400, "Bitte eine .jsonl- oder .xlsx-Datei aus dem Lauf-Log wählen")
    try:
        roh = _import_lesen(name, inhalt)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Datei nicht lesbar: {str(e)[:300]}") from None
    vorhanden = _log_lesen()[0]
    neu, uebersprungen, fehler = [], 0, []
    jetzt = datetime.now(timezone.utc).isoformat()
    for x in roh[:5000]:
        try:
            lauf = _lauf_bereinigen(x)
        except ValueError as e:
            fehler.append(str(e))
            continue
        alt = vorhanden.get(lauf["uid"])
        if alt and (alt.get("stand") == lauf["stand"] or lauf["stand"] is None or not alt.get("importiert_am")):
            uebersprungen += 1  # schon im Log; eigene Läufe nie durch einen Import ersetzen
            continue
        neu.append({**lauf, "importiert_am": jetzt, "importiert_von": wer(request)})
    _log_anhaengen(neu)
    protokoll(wer(request), "laeufe_importiert", {"datei": name[:120], "neu": len(neu), "uebersprungen": uebersprungen, "fehler": len(fehler)})
    return {"neu": len(neu), "uebersprungen": uebersprungen, "fehler": fehler[:10], "benchmarks": sorted({_bkey(x) for x in neu})}


# --------------------------------------------------------------------------- KI-Modelle: API-Schlüssel und Freischaltung
# Admins legen API-Schlüssel der Anbieter an und schalten je Schlüssel Modelle frei. Gespeichert wird beides im LLM-Proxy
# (LiteLLM, Datenbank "litellm"; Schlüssel verschlüsselt mit LITELLM_SALT_KEY). Der Leitstand speichert keine Schlüssel,
# gibt sie nie zurück (der Proxy liefert nur „sk****34“) und schreibt sie nicht ins Protokoll.
# Freigeschaltete Modelle stehen sofort in der Modellauswahl und im Benchmark; der Prüfdienst ruft sie über den Proxy auf.

LLM_PROXY_URL = os.environ.get("LLM_PROXY_URL", "http://llm-proxy:4000").rstrip("/")
LLM_PROXY_ADMIN_KEY = os.environ.get("LLM_PROXY_ADMIN_KEY", "")
SCHLUESSEL_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")
WORKSPACE_ID = re.compile(r"^[A-Za-z0-9_-]{3,80}$")


def _header(info: dict) -> dict | None:
    """Zusätzliche Header je Schlüssel (Anthropic: Workspace bei Schlüsseln ohne festen Workspace)."""
    if info.get("anbieter") == "anthropic" and info.get("workspace_id"):
        return {"anthropic-workspace-id": info["workspace_id"]}
    return None

# Anbieter: Präfix im Modellnamen, LiteLLM-Provider, Datenstandort (Verarbeitung laut Anbieter), Pflichtfelder
ANBIETER = {
    "deepseek":  {"name": "DeepSeek", "provider": "deepseek", "katalog": "deepseek", "datenstandort": "China", "schluessel": True, "adresse": False},
    "anthropic": {"name": "Anthropic", "provider": "anthropic", "katalog": "anthropic", "datenstandort": "USA", "schluessel": True, "adresse": False,
                  "workspace": True},  # Schlüssel ohne Workspace brauchen den Header anthropic-workspace-id
    "openai":    {"name": "OpenAI", "provider": "openai", "katalog": "openai", "datenstandort": "USA", "schluessel": True, "adresse": False},
    "gemini":    {"name": "Google Gemini", "provider": "gemini", "katalog": "gemini", "datenstandort": "USA", "schluessel": True, "adresse": False},
    "mistral":   {"name": "Mistral", "provider": "mistral", "katalog": "mistral", "datenstandort": "EU", "schluessel": True, "adresse": False},
    "ollama":    {"name": "Ollama (lokal)", "provider": "ollama_chat", "katalog": None, "datenstandort": "Lokal", "schluessel": False, "adresse": True},
    "eigen":     {"name": "Eigener Endpunkt (OpenAI-kompatibel)", "provider": "openai", "katalog": None, "datenstandort": None, "schluessel": False, "adresse": True},
}


def _pruefdienst(methode: str, pfad: str, daten: dict | None = None, timeout: float = 20):
    """API des Prüfdienstes im Stack. Fehlermeldungen des Prüfdienstes werden unverändert weitergegeben."""
    req = urllib.request.Request(PRUEFDIENST_INTERN + pfad, method=methode,
                                 data=json.dumps(daten).encode() if daten is not None else None,
                                 headers={"Authorization": f"Bearer {PRUEFDIENST_TOKEN}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read() or b"{}").get("detail")
        except ValueError:
            detail = None
        raise HTTPException(e.code, detail or f"Prüfdienst: HTTP {e.code}")
    except (urllib.error.URLError, TimeoutError) as e:
        raise HTTPException(502, f"Prüfdienst nicht erreichbar ({getattr(e, 'reason', e)})")


@app.get("/api/grenzwerte")
def api_grenzwerte(request: Request):
    """Wirksame Grenzwerte mit Datei-Wert, Quelle und Fundstelle je Feld (Reiter „Grenzwerte“)."""
    d = _pruefdienst("GET", "/api/konfiguration")
    return {**d, "darf_aendern": bool(getattr(request.state, "benutzer", LOKAL).get("admin"))}


@app.put("/api/grenzwerte")
async def api_grenzwerte_aendern(request: Request):
    """Abweichungen von der Konfigurationsdatei speichern (nur Admins). {} setzt alles auf die Datei zurück."""
    if not getattr(request.state, "benutzer", LOKAL).get("admin"):
        raise HTTPException(403, "Nur Admins dürfen Grenzwerte ändern")
    d = await request.json()
    abw = d.get("abweichungen") if isinstance(d, dict) else None
    if not isinstance(abw, dict):
        raise HTTPException(400, "abweichungen: Objekt erwartet")
    vorher = (_pruefdienst("GET", "/api/konfiguration").get("stand") or {}).get("leitstand_abweichungen") or {}
    neu = _pruefdienst("PUT", "/api/konfiguration/abweichungen", {"abweichungen": abw, "von": wer(request)})
    nachher = (neu.get("stand") or {}).get("leitstand_abweichungen") or {}
    geaendert = sorted(k for k in set(vorher) | set(nachher) if vorher.get(k) != nachher.get(k))
    protokoll(wer(request), "grenzwerte", {"geaendert": {k: {"vorher": vorher.get(k), "nachher": nachher.get(k)} for k in geaendert},
                                           "fingerabdruck_wirksam": (neu.get("stand") or {}).get("fingerabdruck_wirksam")})
    return {**neu, "darf_aendern": True, "geaendert": geaendert}


def _nur_admin(request: Request) -> None:
    if not getattr(request.state, "benutzer", LOKAL).get("admin"):
        raise HTTPException(403, "Nur Admins dürfen API-Schlüssel und Modelle verwalten")


def _proxy(methode: str, pfad: str, daten: dict | None = None, timeout: float = 30):
    """Admin-Schnittstelle des LLM-Proxys. Fehler werden ohne Schlüssel weitergegeben (der Proxy maskiert sie selbst)."""
    if not LLM_PROXY_ADMIN_KEY:
        raise HTTPException(503, "LLM_PROXY_ADMIN_KEY fehlt (LITELLM_MASTER_KEY in der .env)")
    body = json.dumps(daten).encode() if daten is not None else None
    req = urllib.request.Request(f"{LLM_PROXY_URL}{pfad}", data=body, method=methode,
                                 headers={"Authorization": f"Bearer {LLM_PROXY_ADMIN_KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            inhalt = r.read()
            return json.loads(inhalt) if inhalt else {}
    except urllib.error.HTTPError as e:
        try:
            meldung = json.loads(e.read()).get("error", {})
            meldung = meldung.get("message") if isinstance(meldung, dict) else meldung
        except Exception:  # noqa: BLE001
            meldung = e.reason
        raise HTTPException(502, f"LLM-Proxy: {str(meldung)[:400]}") from None
    except urllib.error.URLError as e:
        raise HTTPException(503, f"LLM-Proxy nicht erreichbar: {e.reason}") from None


def _modelle_neu_laden() -> None:
    global _modelle_cache
    _modelle_cache = (0.0, [])


def _freigaben() -> list[dict]:
    """Freigeschaltete Modelle laut Proxy (ohne Anbieter-Weiterleitungen)."""
    out = []
    for m in _proxy("GET", "/model/info").get("data", []):
        name, i, lp = m.get("model_name") or "", m.get("model_info") or {}, m.get("litellm_params") or {}
        if "*" in name:
            continue
        out.append({"id": i.get("id"), "modell": name, "schluessel": lp.get("litellm_credential_name"),
                    "anbieter": i.get("anbieter"), "datenstandort": i.get("datenstandort"), "aus_leitstand": bool(i.get("db_model")),
                    "preis_ein_usd_mtok": i["input_cost_per_token"] * 1e6 if i.get("input_cost_per_token") is not None else None,
                    "preis_aus_usd_mtok": i["output_cost_per_token"] * 1e6 if i.get("output_cost_per_token") is not None else None,
                    "kontext": i.get("max_input_tokens"), "bild": bool(i.get("supports_vision")),
                    "freigeschaltet_von": i.get("freigeschaltet_von"), "freigeschaltet_am": i.get("freigeschaltet_am")})
    return out


@app.get("/api/llm/anbieter")
def llm_anbieter():
    return ANBIETER


@app.get("/api/llm/schluessel")
def llm_schluessel():
    freigaben = _freigaben()
    out = []
    for c in _proxy("GET", "/credentials").get("credentials", []):
        info = c.get("credential_info") or {}
        werte = c.get("credential_values") or {}
        out.append({"name": c["credential_name"], "anbieter": info.get("anbieter"), "datenstandort": info.get("datenstandort"),
                    "schluessel_maskiert": werte.get("api_key"), "adresse": werte.get("api_base"), "workspace_id": info.get("workspace_id"),
                    "angelegt_von": info.get("angelegt_von"), "angelegt_am": info.get("angelegt_am"),
                    "modelle": [f for f in freigaben if f["schluessel"] == c["credential_name"]]})
    return {"schluessel": out, "ohne_schluessel": [f for f in freigaben if not f["schluessel"]]}


@app.post("/api/llm/schluessel")
async def llm_schluessel_anlegen(request: Request):
    _nur_admin(request)
    d = await request.json()
    anbieter = d.get("anbieter")
    if anbieter not in ANBIETER:
        raise HTTPException(400, "Unbekannter Anbieter")
    a = ANBIETER[anbieter]
    name = str(d.get("name") or "").strip().lower()
    if not SCHLUESSEL_NAME.match(name):
        raise HTTPException(400, "Name: 2–41 Zeichen, Kleinbuchstaben, Ziffern, - und _")
    api_key = str(d.get("api_key") or "").strip()
    # Bekannte Anbieter brauchen keine Adresse: LiteLLM kennt sie. Eine mitgeschickte (z. B. …/v1/models aus der Doku)
    # würde jede Anfrage ins Leere schicken. Bei eigenen Endpunkten nur die Basis behalten (…/v1).
    adresse = str(d.get("adresse") or "").strip().rstrip("/") if a["adresse"] else ""
    adresse = re.sub(r"/(models|chat/completions|completions)$", "", adresse)
    if a["schluessel"] and len(api_key) < 8:
        raise HTTPException(400, "API-Schlüssel fehlt")
    if a["adresse"] and not re.match(r"^https?://", adresse):
        raise HTTPException(400, "Adresse (http:// oder https://) fehlt")
    if any(c["credential_name"] == name for c in _proxy("GET", "/credentials").get("credentials", [])):
        raise HTTPException(409, f"Schlüssel „{name}“ gibt es schon")
    werte = {"api_key": api_key or "kein-schluessel"}
    if adresse:
        werte["api_base"] = adresse
    standort = a["datenstandort"] or (str(d.get("datenstandort") or "").strip()[:30] or "unbekannt")
    info = {"anbieter": anbieter, "datenstandort": standort, "angelegt_von": wer(request), "angelegt_am": time.strftime("%Y-%m-%dT%H:%M:%S")}
    workspace = str(d.get("workspace_id") or "").strip()
    if workspace:
        if not a.get("workspace") or not WORKSPACE_ID.match(workspace):
            raise HTTPException(400, "Workspace-ID ungültig (nur bei Anthropic, z. B. wrkspc_…)")
        info["workspace_id"] = workspace
    _proxy("POST", "/credentials", {"credential_name": name, "credential_values": werte, "credential_info": info})
    protokoll(wer(request), "llm_schluessel_angelegt", {"name": name, "anbieter": anbieter})
    return {"ok": True, "name": name}


@app.patch("/api/llm/schluessel/{name}")
async def llm_schluessel_ersetzen(name: str, request: Request):
    """Schlüssel austauschen (z. B. nach Rotation) und/oder Workspace-ID (Anthropic) ändern. Freigeschaltete Modelle bleiben."""
    _nur_admin(request)
    d = await request.json()
    alt = next((c for c in _proxy("GET", "/credentials").get("credentials", []) if c["credential_name"] == name), None)
    if not alt:
        raise HTTPException(404, "Schlüssel unbekannt")
    info = dict(alt.get("credential_info") or {})
    api_key = str(d.get("api_key") or "").strip()
    if api_key and len(api_key) < 8:
        raise HTTPException(400, "API-Schlüssel zu kurz")
    if "workspace_id" in d:
        workspace = str(d.get("workspace_id") or "").strip()
        if workspace and (info.get("anbieter") != "anthropic" or not WORKSPACE_ID.match(workspace)):
            raise HTTPException(400, "Workspace-ID ungültig (nur bei Anthropic, z. B. wrkspc_…)")
        if workspace:
            info["workspace_id"] = workspace
        else:
            info.pop("workspace_id", None)
    elif not api_key:
        raise HTTPException(400, "Neuer API-Schlüssel oder Workspace-ID fehlt")
    if api_key:
        werte = {"api_key": api_key}
        if (alt.get("credential_values") or {}).get("api_base"):
            werte["api_base"] = alt["credential_values"]["api_base"]
        _proxy("PATCH", f"/credentials/{urllib.parse.quote(name)}", {"credential_name": name, "credential_values": werte, "credential_info": info})
    elif info != (alt.get("credential_info") or {}):
        _proxy("PATCH", f"/credentials/{urllib.parse.quote(name)}", {"credential_name": name, "credential_info": info})
    if "workspace_id" in d:  # Header steckt in den freigeschalteten Modellen: neu anlegen
        for m in _proxy("GET", "/model/info").get("data", []):
            lp, mi = m.get("litellm_params") or {}, m.get("model_info") or {}
            if lp.get("litellm_credential_name") != name or not mi.get("db_model"):
                continue
            neu = {k: lp[k] for k in ("model", "litellm_credential_name", "input_cost_per_token", "output_cost_per_token") if k in lp}
            if _header(info):
                neu["extra_headers"] = _header(info)
            behalten = {k: v for k, v in mi.items() if k in ("anbieter", "datenstandort", "freigeschaltet_von", "freigeschaltet_am",
                                                              "input_cost_per_token", "output_cost_per_token", "supports_vision")}
            _proxy("POST", "/model/delete", {"id": mi["id"]})
            _proxy("POST", "/model/new", {"model_name": m["model_name"], "litellm_params": neu, "model_info": behalten})
        _modelle_neu_laden()
    protokoll(wer(request), "llm_schluessel_geaendert", {"name": name, "schluessel_neu": bool(api_key), "workspace": "workspace_id" in d})
    return {"ok": True}


@app.delete("/api/llm/schluessel/{name}")
def llm_schluessel_loeschen(name: str, request: Request):
    """Schlüssel und alle damit freigeschalteten Modelle entfernen."""
    _nur_admin(request)
    entfernt = []
    for f in _freigaben():
        if f["schluessel"] == name and f["id"]:
            _proxy("POST", "/model/delete", {"id": f["id"]})
            entfernt.append(f["modell"])
    _proxy("DELETE", f"/credentials/{urllib.parse.quote(name)}")
    _modelle_neu_laden()
    protokoll(wer(request), "llm_schluessel_geloescht", {"name": name, "modelle": entfernt})
    return {"ok": True, "modelle_entfernt": entfernt}


_katalog_cache: tuple[float, dict] = (0.0, {})


@app.get("/api/llm/katalog")
def llm_katalog(anbieter: str):
    """Modelle eines Anbieters aus der Preisliste des Proxys: nur Chat-Modelle, die Werkzeuge aufrufen können (nötig für den Agenten)."""
    global _katalog_cache
    a = ANBIETER.get(anbieter)
    if not a:
        raise HTTPException(400, "Unbekannter Anbieter")
    if not a["katalog"]:
        return {"modelle": [], "hinweis": "Kein Katalog – Modellnamen wie beim Endpunkt angeben."}
    if time.time() - _katalog_cache[0] > 24 * 3600:
        _katalog_cache = (time.time(), _proxy("GET", "/public/litellm_model_cost_map", timeout=60))
    heute = time.strftime("%Y-%m-%d")
    out = {}
    for schl, m in _katalog_cache[1].items():
        if not isinstance(m, dict) or m.get("litellm_provider") != a["katalog"] or m.get("mode") != "chat":
            continue
        if not m.get("supports_function_calling"):
            continue
        if m.get("deprecation_date") and str(m["deprecation_date"]) < heute:
            continue
        modell = schl.split("/", 1)[1] if schl.startswith(a["katalog"] + "/") else schl
        out[modell] = {"modell": modell, "kontext": m.get("max_input_tokens"), "bild": bool(m.get("supports_vision")),
                       "denken": bool(m.get("supports_reasoning")),
                       "preis_ein_usd_mtok": m["input_cost_per_token"] * 1e6 if m.get("input_cost_per_token") is not None else None,
                       "preis_aus_usd_mtok": m["output_cost_per_token"] * 1e6 if m.get("output_cost_per_token") is not None else None,
                       "abgekuendigt_ab": m.get("deprecation_date")}
    return {"modelle": sorted(out.values(), key=lambda x: x["modell"])}


@app.post("/api/llm/modelle")
async def llm_freischalten(request: Request):
    """Body: {schluessel, modell, preis_ein_usd_mtok?, preis_aus_usd_mtok?, bild?} – Modell über diesen Schlüssel freischalten."""
    _nur_admin(request)
    d = await request.json()
    name = str(d.get("schluessel") or "")
    c = next((c for c in _proxy("GET", "/credentials").get("credentials", []) if c["credential_name"] == name), None)
    if not c:
        raise HTTPException(404, "Schlüssel unbekannt")
    info = c.get("credential_info") or {}
    a = ANBIETER.get(info.get("anbieter"))
    if not a:
        raise HTTPException(400, "Schlüssel ohne bekannten Anbieter")
    modell = str(d.get("modell") or "").strip()
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,120}$", modell):
        raise HTTPException(400, "Ungültiger Modellname")
    praefix = info["anbieter"]
    modellname = f"{praefix}/{modell}"
    if any(f["modell"] == modellname for f in _freigaben()):
        raise HTTPException(409, f"{modellname} ist schon freigeschaltet (je Modell nur ein Schlüssel)")
    model_info = {"anbieter": a["name"] if praefix != "eigen" else f"Eigener Endpunkt ({name})", "datenstandort": info.get("datenstandort"),
                  "freigeschaltet_von": wer(request), "freigeschaltet_am": time.strftime("%Y-%m-%dT%H:%M:%S")}
    for feld, ziel in (("preis_ein_usd_mtok", "input_cost_per_token"), ("preis_aus_usd_mtok", "output_cost_per_token")):
        if d.get(feld) not in (None, ""):
            try:
                model_info[ziel] = float(str(d[feld]).replace(",", ".")) / 1e6
            except ValueError:
                raise HTTPException(400, f"{feld} ist keine Zahl") from None
    if d.get("bild") is not None and not a["katalog"]:
        model_info["supports_vision"] = bool(d.get("bild"))
    params = {"model": f"{a['provider']}/{modell}", "litellm_credential_name": name}
    for k in ("input_cost_per_token", "output_cost_per_token"):  # eigene Preise wertet der Proxy nur in litellm_params aus
        if k in model_info:
            params[k] = model_info[k]
    if _header(info):
        params["extra_headers"] = _header(info)
    _proxy("POST", "/model/new", {"model_name": modellname, "litellm_params": params, "model_info": model_info})
    _modelle_neu_laden()
    protokoll(wer(request), "llm_modell_freigeschaltet", {"modell": modellname, "schluessel": name})
    return {"ok": True, "modell": modellname}


@app.delete("/api/llm/modelle/{modell_id}")
def llm_sperren(modell_id: str, request: Request):
    _nur_admin(request)
    f = next((f for f in _freigaben() if f["id"] == modell_id), None)
    if not f:
        raise HTTPException(404, "Modell unbekannt")
    if not f["aus_leitstand"]:
        raise HTTPException(409, "Fester Eintrag aus llm-proxy/config.yaml – dort entfernen")
    _proxy("POST", "/model/delete", {"id": modell_id})
    _modelle_neu_laden()
    protokoll(wer(request), "llm_modell_gesperrt", {"modell": f["modell"]})
    gewaehlt = agent_einstellung()
    return {"ok": True, "war_gewaehlt": gewaehlt["modell"] == f["modell"]}


@app.post("/api/llm/modelle/{modell_id}/test")
def llm_testen(modell_id: str, request: Request):
    """Kurzer Aufruf über den Proxy (ein paar Tokens), um Schlüssel und Modell zu prüfen."""
    f = next((f for f in _freigaben() if f["id"] == modell_id), None)
    if not f:
        raise HTTPException(404, "Modell unbekannt")
    t0 = time.monotonic()
    try:
        r = _proxy("POST", "/v1/chat/completions", {"model": f["modell"], "max_tokens": 200,
                                                    "messages": [{"role": "user", "content": "Antworte nur mit dem Wort OK."}]}, timeout=90)
        text = ((r.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        ergebnis = {"ok": True, "antwort": text.strip()[:80], "tokens": (r.get("usage") or {}).get("total_tokens")}
    except HTTPException as e:
        ergebnis = {"ok": False, "fehler": str(e.detail)[:400]}
    ergebnis["dauer_ms"] = int((time.monotonic() - t0) * 1000)
    protokoll(wer(request), "llm_modell_getestet", {"modell": f["modell"], "ok": ergebnis["ok"]})
    return ergebnis
