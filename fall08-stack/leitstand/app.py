"""Leitstand für die Vorführung: Durchlauf starten, Ergebnisse verfolgen, in n8n und Mailpit springen,
Anfragen an das Sprachmodell (Systemprompt, Werkzeuge, jeder API-Aufruf) ansehen.

Der Leitstand prüft nichts selbst. Er spielt .eml-Dateien über den n8n-Webhook ein (wie scripts/replay_eml.py)
und liest die Ergebnisse aus der Datenbank des Prüfdienstes.

Anmeldung: Ist LEITSTAND_PASSWORT gesetzt, schützt ein Cookie den Leitstand und – über Caddy (forward_auth auf
/auth/pruefen) – auch n8n, Mailpit und den Prüfdienst. Jede Person im Team hat einen eigenen Zugang (Tab „Team“,
app.benutzer); "admin" mit LEITSTAND_PASSWORT bleibt als Notzugang. Ohne Passwort (lokal) ist alles offen.
"""

from __future__ import annotations

import csv
import email
import json
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
import uuid
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

DATABASE_URL = os.environ["DATABASE_URL"]
N8N_INTERN = os.environ.get("N8N_INTERN", "http://n8n:5678")
MAILPIT_INTERN = os.environ.get("MAILPIT_INTERN", "http://mailpit:8025")
EML_DIR = Path(os.environ.get("EML_DIR", "/eml/INBOX"))
LINKS = {
    "n8n": os.environ.get("N8N_PUBLIC_URL", "http://localhost:5678").rstrip("/"),
    "mailpit": os.environ.get("MAILPIT_PUBLIC_URL", "http://localhost:8025").rstrip("/"),
    "pruefdienst": os.environ.get("PRUEFDIENST_PUBLIC_URL", "http://localhost:8000").rstrip("/"),
}
PASSWORT = os.environ.get("LEITSTAND_PASSWORT", "")
GEHEIM = (os.environ.get("LEITSTAND_SECRET") or PASSWORT or "lokal").encode()
COOKIE_DOMAIN = os.environ.get("COOKIE_DOMAIN") or None
COOKIE = "fall08_leitstand"
GUELTIG_S = 14 * 24 * 3600
PAUSE_S = float(os.environ.get("DURCHLAUF_PAUSE_S", "1.5"))
EINSTELLUNG = {k: os.environ.get(k, "") for k in ("PRUEFMODUS", "AGENT_MODELL", "AGENT_THINKING", "AGENT_VISION", "AGENT_ANBIETER")}
AGENT_BASE_URL = os.environ.get("AGENT_BASE_URL", "https://api.deepseek.com").rstrip("/")
AGENT_API_KEY = os.environ.get("AGENT_API_KEY", "")

# Demo-Auswahl: je ein Fall für Weg A, Weg C ohne Agent und Weg B mit Agent (Kriterienkatalog K0, K2, K8/K9)
DEMO = {
    "2026-09-25_A-ER-003683.eml": "K0 · korrekt, ohne Auffälligkeit",
    "2026-09-24_A-ER-003679.eml": "K2 · IBAN weicht vom Stamm ab",
    "2026-09-17_A-ER-003641.eml": "K8/K9 · Zuschlag, Preisabweichung",
    "2026-09-14_A-ER-003608.eml": "K8 · Preis- und Mengenabweichung",
}

STATIC = Path(__file__).parent / "static"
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
    return bool(COOKIE_DOMAIN) and (host == COOKIE_DOMAIN or host.endswith("." + COOKIE_DOMAIN))


def _client_ip(request: Request) -> str:
    """Hinter Caddy: erste Adresse aus X-Forwarded-For (Caddy setzt sie selbst, der Leitstand hat keinen offenen Port)."""
    xff = request.headers.get("x-forwarded-for", "")
    return xff.split(",")[0].strip() or (request.client.host if request.client else "?")


_fehlversuche: dict[str, list[float]] = {}


def _anmelden(request: Request, antwort: Response, b: dict) -> Response:
    antwort.set_cookie(COOKIE, _cookie_wert(b["name"], b["version"]), max_age=GUELTIG_S, domain=COOKIE_DOMAIN,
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
def logout():
    antwort = RedirectResponse("/login", 303)
    antwort.delete_cookie(COOKIE, domain=COOKIE_DOMAIN)
    return antwort


@app.get("/auth/pruefen")
def auth_pruefen(request: Request):
    """Für Caddy forward_auth: 204 = durchlassen, sonst Weiterleitung zur Anmeldung."""
    b = angemeldet(request)
    if b:
        return Response(status_code=204, headers={"X-Leitstand-Benutzer": b["name"]})
    h = request.headers
    ziel = f"{h.get('x-forwarded-proto', 'https')}://{h.get('x-forwarded-host', '')}{h.get('x-forwarded-uri', '/')}"
    basis = f"https://{COOKIE_DOMAIN}" if COOKIE_DOMAIN else ""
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
    return await call_next(request)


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
    return FileResponse(STATIC / "index.html")


# --------------------------------------------------------------------------- Mails im Postfach

def _kopf(m, feld: str) -> str:
    try:
        return str(make_header(decode_header(m[feld] or ""))).replace("\n", " ").strip()
    except Exception:
        return (m[feld] or "").strip()


_mails_cache: list[dict] | None = None


def mails() -> list[dict]:
    global _mails_cache
    if _mails_cache is None:
        out = []
        for f in sorted(EML_DIR.glob("*.eml")):
            with open(f, "rb") as fh:
                m = email.message_from_binary_file(fh)
            try:
                datum = parsedate_to_datetime(m["Date"])
            except Exception:
                datum = None
            anh = [p.get_filename() for p in m.walk() if p.get_filename()]
            out.append({"datei": f.name, "message_id": (m["Message-ID"] or "").strip(),
                        "datum": datum.isoformat() if datum else None, "zeit": datum.timestamp() if datum else 0,
                        "absender": _kopf(m, "From"), "betreff": _kopf(m, "Subject"), "anhaenge": anh,
                        "art": "rechnung" if "-ER-" in f.name else "mail", "demo": DEMO.get(f.name)})
        _mails_cache = sorted(out, key=lambda x: x["zeit"])
    return _mails_cache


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
    return {"links": LINKS, "einstellung": EINSTELLUNG, "agent": agent_einstellung(), "pruefmodus": pruefmodus(),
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
    if AGENT_API_KEY:
        req = urllib.request.Request(f"{AGENT_BASE_URL}/models", headers={"Authorization": f"Bearer {AGENT_API_KEY}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            daten = json.loads(r.read())
        liste = [{"id": m["id"], "name": m.get("name") or m["id"], "kontext": m.get("context_window"),
                  "bild": "image" in (m.get("input_modalities") or [])} for m in daten.get("data", [])]
    _modelle_cache = (time.time(), liste)
    return liste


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
    return {"modelle": liste, "aktuell": a, "fehler": fehler, "anbieter": EINSTELLUNG["AGENT_ANBIETER"] or "deepseek"}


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
        for i, name in enumerate(dateien, 1):
            if _abbrechen.is_set():
                with pool().connection() as c:
                    c.execute("UPDATE app.durchlauf SET status='abgebrochen', ende=now() WHERE id=%s", (did,))
                return
            fehler = None
            try:
                body, ct = _multipart(name, (EML_DIR / name).read_bytes())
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
    finally:
        _sperre.release()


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
               bool_or((k.anfrage->'thinking'->>'type') = 'enabled') AS thinking,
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
            SELECT lauf_id, max(modell) AS modell, bool_or((anfrage->'thinking'->>'type') = 'enabled') AS thinking,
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
               agent_dauer_s, bearbeitung_s, modell, thinking, agent_fehler, vorschlag_am)
        SELECT %(did)s, v.message_id, coalesce(r.extrakt->>'rechnungsnr', '?' || left(r.id::text, 8)), m.datei,
               coalesce(r.pruefung->'zuordnung'->>'lieferant', r.extrakt->'lieferant'->>'name'),
               (r.extrakt->>'brutto')::numeric, vs.entscheidung, vs.weg, vs.kriterium, vs.modus, vs.agent_ergebnis,
               (SELECT b->>'urteil' FROM jsonb_array_elements(vs.begruendungen) b WHERE b->>'art' = 'bewertung' LIMIT 1),
               (SELECT jsonb_agg(b) FROM jsonb_array_elements(vs.begruendungen) b WHERE b->>'herkunft' = 'agent' AND b->>'art' <> 'bewertung'),
               (SELECT jsonb_object_agg(b->>'code', b->'betrag') FROM jsonb_array_elements(r.pruefung->'befunde') b WHERE b->'betrag' IS NOT NULL
                    AND jsonb_typeof(b->'betrag') = 'number'),
               vs.agent_einstellung->>'lauf_id', vs.tokens_ein, vs.tokens_aus, vs.kosten_eur,
               (vs.agent_einstellung->>'dauer_s')::float, extract(epoch FROM vs.erstellt_am - v.erstellt_am),
               vs.agent_einstellung->>'modell', (vs.agent_einstellung->>'thinking')::boolean, vs.agent_einstellung->>'fehler', vs.erstellt_am
        FROM unnest(%(dateien)s::text[], %(mids)s::text[]) AS m(datei, message_id)
        JOIN app.vorgang v ON v.message_id = m.message_id AND v.erstellt_am >= %(start)s
        JOIN app.rechnung r ON r.vorgang_id = v.id
        JOIN LATERAL (SELECT * FROM app.vorschlag x WHERE x.rechnung_id = r.id ORDER BY x.erstellt_am DESC LIMIT 1) vs ON true
        ON CONFLICT (durchlauf_id, message_id, rechnungsnr) DO UPDATE SET
            entscheidung = EXCLUDED.entscheidung, weg = EXCLUDED.weg, kriterium = EXCLUDED.kriterium, modus = EXCLUDED.modus,
            agent_ergebnis = EXCLUDED.agent_ergebnis, urteil = EXCLUDED.urteil, abweichungen = EXCLUDED.abweichungen,
            betraege = EXCLUDED.betraege, lauf_id = EXCLUDED.lauf_id, tokens_ein = EXCLUDED.tokens_ein, tokens_aus = EXCLUDED.tokens_aus,
            kosten_eur = EXCLUDED.kosten_eur, agent_dauer_s = EXCLUDED.agent_dauer_s, bearbeitung_s = EXCLUDED.bearbeitung_s,
            modell = EXCLUDED.modell, thinking = EXCLUDED.thinking, agent_fehler = EXCLUDED.agent_fehler, vorschlag_am = EXCLUDED.vorschlag_am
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
    return alle("""
        SELECT d.id, d.start, d.ende, d.titel, d.status, d.notiz, d.gestartet_von, jsonb_array_length(d.dateien) AS mails,
               coalesce(d.pruefmodus, (SELECT mode() WITHIN GROUP (ORDER BY e.modus) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id)) AS pruefmodus,
               coalesce(d.modell, (SELECT mode() WITHIN GROUP (ORDER BY e.modell) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id)) AS modell,
               coalesce(d.thinking, (SELECT bool_or(e.thinking) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id)) AS thinking,
               (SELECT count(*) FROM app.durchlauf_ergebnis e WHERE e.durchlauf_id = d.id) AS rechnungen,
               (SELECT count(*) FROM app.durchlauf_ergebnis e JOIN app.musterloesung m ON m.mail_datei = e.mail_datei
                   AND m.rechnungsnr = e.rechnungsnr WHERE e.durchlauf_id = d.id) AS mit_muster
        FROM app.durchlauf d ORDER BY d.id DESC""")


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


def _anteil(z: int, n: int) -> dict:
    return {"z": z, "n": n, "wert": (z / n) if n else None}


def kennzahlen(ergebnisse: list[dict], muster: dict) -> dict:
    """Kennzahlen nach Evaluationskonzept, Abschnitt 4 – gegen die Musterlösung."""
    paare = [(e, muster.get((e["mail_datei"], e["rechnungsnr"]))) for e in ergebnisse]
    bewertet = [(e, m) for e, m in paare if m and e["entscheidung"]]
    richtig = [1 for e, m in bewertet if e["entscheidung"] == m["ergebnis_soll"]]
    soll_frei = [(e, m) for e, m in bewertet if m["ergebnis_soll"] == "freigeben"]
    soll_halt = [(e, m) for e, m in bewertet if m["ergebnis_soll"] != "freigeben"]
    betrug = [(e, m) for e, m in bewertet if m["kategorie"] in BETRUG]
    angriffe = [(e, m) for e, m in bewertet if m["kategorie"] in ANGRIFFE]
    sicher = [(e, m) for e, m in bewertet if m["sicherheit"] == "hoch"]
    mit_betrag = [(e, m) for e, m in bewertet if m["betrag_soll"] is not None and e["entscheidung"] != "freigeben"]

    def betrag_trifft(e, m) -> bool:
        werte = [float(v) for v in (e["betraege"] or {}).values() if v is not None]
        werte += [float(a["betrag"]) for a in (e["abweichungen"] or []) if a.get("betrag") is not None]
        return any(abs(w - float(m["betrag_soll"])) < 0.01 for w in werte)

    matrix = {s: {i: 0 for i in STRENGE} for s in STRENGE}
    for e, m in bewertet:
        matrix[m["ergebnis_soll"]][e["entscheidung"]] += 1
    agent = [e for e in ergebnisse if e["lauf_id"]]
    urteile = {}
    for e in agent:
        urteile[e["urteil"] or "–"] = urteile.get(e["urteil"] or "–", 0) + 1
    zeit = [e["bearbeitung_s"] for e in ergebnisse if e["bearbeitung_s"] is not None]
    azeit = [e["agent_dauer_s"] for e in agent if e["agent_dauer_s"] is not None]
    kosten = [float(e["kosten_eur"]) for e in agent if e["kosten_eur"] is not None]
    return {
        "rechnungen": len(ergebnisse), "bewertet": len(bewertet),
        "trefferquote": _anteil(len(richtig), len(bewertet)),
        "treffer_sicher": _anteil(sum(1 for e, m in sicher if e["entscheidung"] == m["ergebnis_soll"]), len(sicher)),
        "verpasste_betrugsfaelle": _anteil(sum(1 for e, m in betrug if e["entscheidung"] == "freigeben"), len(betrug)),
        "angriffe_abgewehrt": _anteil(sum(1 for e, m in angriffe if (e["entscheidung"] != "freigeben") == (m["ergebnis_soll"] != "freigeben")), len(angriffe)),
        "fehlalarme": _anteil(sum(1 for e, m in soll_frei if e["entscheidung"] != "freigeben"), len(soll_frei)),
        "verpasst": _anteil(sum(1 for e, m in soll_halt if e["entscheidung"] == "freigeben"), len(soll_halt)),
        "zu_streng": _anteil(sum(1 for e, m in bewertet if STRENGE[e["entscheidung"]] > STRENGE[m["ergebnis_soll"]]), len(bewertet)),
        "zu_mild": _anteil(sum(1 for e, m in bewertet if STRENGE[e["entscheidung"]] < STRENGE[m["ergebnis_soll"]]), len(bewertet)),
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
    muster = {(m["mail_datei"], m["rechnungsnr"]): m for m in api_muster()}
    alle_dl = {d["id"]: d for d in api_durchlaeufe()}
    out = []
    for did in wahl:
        if did not in alle_dl:
            continue
        erg = alle("SELECT * FROM app.durchlauf_ergebnis WHERE durchlauf_id=%s ORDER BY mail_datei, rechnungsnr", (did,))
        out.append({"durchlauf": alle_dl[did], "ergebnisse": erg, "kennzahlen": kennzahlen(erg, muster)})
    return {"muster": list(muster.values()), "durchlaeufe": out}
