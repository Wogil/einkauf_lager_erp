"""Attrappe eines Sprachmodells (OpenAI-kompatibel) für den Kettentest – kein LLM, keine Kosten.

Folgt fest dem Ablauf des Agenten (pruefdienst/app/agent.py): erst ein Werkzeug (lese_rechnung), dann `abschliessen`.
  - Zweitprüfung (B1 hybrid, Werkzeug `abschliessen` mit Feld `ergebnis`): bestätigt die Regelprüfung.
  - Allein (C1, Werkzeug `abschliessen` mit Feld `entscheidung`): schlägt immer „klären“ vor.
Damit lässt sich die Kette Leitstand → n8n → Prüfdienst → Agent → LLM-Proxy → Modell → Benchmark-Auswertung prüfen.
Erwartung im Benchmark: B1 mit Attrappe = A1 (Regelprüfung), C1 mit Attrappe = alles „klären“.

Start: python attrappe.py  (Port 9000) – im Stack als Dienst „modell-attrappe“ (docker compose --profile test).
"""

import json
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _aufruf(name: str, args: dict) -> dict:
    return {"id": f"call_{uuid.uuid4().hex[:12]}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}


def naechster_schritt(anfrage: dict) -> list[dict]:
    tools = {t["function"]["name"]: t["function"] for t in anfrage.get("tools") or []}
    schon = any(m.get("role") == "tool" for m in anfrage.get("messages") or [])
    if not schon and "lese_rechnung" in tools:
        return [_aufruf("lese_rechnung", {})]
    felder = ((tools.get("abschliessen") or {}).get("parameters") or {}).get("properties") or {}
    if "entscheidung" in felder:  # C1 – nur der Agent
        return [_aufruf("abschliessen", {
            "entscheidung": "klaeren",
            "begruendungen": [{"text": "Attrappe ohne Sprachmodell – bitte manuell prüfen.", "quelle": "Attrappe"}],
            "zusammenfassung": "Attrappe: keine inhaltliche Prüfung."})]
    return [_aufruf("abschliessen", {  # B1 – Zweitprüfung bestätigt die Regelprüfung
        "ergebnis": "nicht_aufgeloest", "korrekturen": {}, "abweichungen": [],
        "vorschlag_bewertung": {"urteil": "zutreffend"},
        "zusammenfassung": "Befunde und Vorschlag der Regelprüfung bestätigt."})]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, status: int, daten: dict):
        body = json.dumps(daten, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self._json(200, {"object": "list", "data": [{"id": "attrappe", "object": "model", "owned_by": "fall08"}]})
        self._json(404, {"error": "unbekannt"})

    def do_POST(self):
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self._json(404, {"error": "unbekannt"})
        anfrage = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        aufrufe = naechster_schritt(anfrage)
        ein = len(json.dumps(anfrage.get("messages") or [], ensure_ascii=False)) // 4
        aus = len(json.dumps(aufrufe, ensure_ascii=False)) // 4
        self._json(200, {
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}", "object": "chat.completion", "created": int(time.time()),
            "model": anfrage.get("model", "attrappe"),
            "choices": [{"index": 0, "finish_reason": "tool_calls",
                         "message": {"role": "assistant", "content": None, "tool_calls": aufrufe}}],
            "usage": {"prompt_tokens": ein, "completion_tokens": aus, "total_tokens": ein + aus}})


if __name__ == "__main__":
    print("Modell-Attrappe auf Port 9000", flush=True)
    ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
