"""NeverTwice preview server (stdlib only).

- Serves the static replay UI from ../web
- POST /api/ask {"text": "..."} runs one live ticket through the real pipeline on Meko.

The Meko key is read ONLY from the server environment (MEKO_API_KEY) and is never sent to the browser.
The datapack comes from MEKO_DATAPACK_ID or app/state.json (written by `python nevertwice.py setup`).

    MEKO_API_KEY=... python app/server.py --port 8080
"""
import argparse, json, os, sys, threading, time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")
sys.path.insert(0, HERE)

MAX_TEXT = 600
RATE = {"window": 60, "max": int(os.environ.get("ASK_PER_MINUTE", "6"))}
_hits, _lock = [], threading.Lock()


def datapack_id():
    if os.environ.get("MEKO_DATAPACK_ID"):
        return os.environ["MEKO_DATAPACK_ID"]
    p = os.path.join(HERE, "state.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f).get("datapack_id")


def namespace():
    """Learnings namespace to reuse (the latest harness run, from app/state.json), or None = any."""
    if os.environ.get("NEVERTWICE_NS"):
        return os.environ["NEVERTWICE_NS"]
    p = os.path.join(HERE, "state.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f).get("namespace")


def live_enabled():
    # The key normally comes from MEKO_API_KEY. ALLOW_KEYLESS=1 is an explicit opt-in for setups where an outbound
    # gateway injects the Authorization header on the wire (never the default).
    return bool(datapack_id()) and (bool(os.environ.get("MEKO_API_KEY")) or os.environ.get("ALLOW_KEYLESS") == "1")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    def log_message(self, fmt, *args):  # never log headers or bodies
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/api/health"):
            return self._json(200, {"live": live_enabled()})
        return super().do_GET()

    def do_POST(self):
        if not self.path.startswith("/api/ask"):
            return self._json(404, {"error": "not found"})
        if not live_enabled():
            return self._json(503, {"error": "live mode disabled: set MEKO_API_KEY and run setup"})
        with _lock:
            now = time.time()
            _hits[:] = [h for h in _hits if now - h < RATE["window"]]
            if len(_hits) >= RATE["max"]:
                return self._json(429, {"error": "rate limited, try again in a minute"})
            _hits.append(now)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(min(n, 4096)) or b"{}")
            text = str(body.get("text", "")).strip()[:MAX_TEXT]
            channel = body.get("channel") if body.get("channel") in ("chat", "email") else "chat"
            if len(text) < 10:
                return self._json(400, {"error": "describe the issue in at least 10 characters"})
            from nevertwice import Desk
            import datetime
            desk = Desk(datapack_id(), ns=namespace())   # no oracle: unknown issues are queued for a person
            t = {"id": "LIVE-" + datetime.datetime.now().strftime("%H%M%S"), "channel": channel, "customer": "there", "text": text}
            out = desk.handle(t, "nevertwice:triage-" + channel)
            keep = ("id", "route", "via", "answer", "fix_used", "reuse_score", "reused_from", "reused_learning_ticket", "wall_ms", "meko_ms", "steps", "prompt_tokens",
                    "human", "meko_match_quality", "kb_chunks", "learning_unverified", "reused_unverified")
            return self._json(200, {**{k: out.get(k) for k in keep}, "events": desk.rec.events})
        except Exception as e:  # do not leak internals
            return self._json(500, {"error": type(e).__name__})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")))
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    a = ap.parse_args()
    print(f"NeverTwice preview on http://{a.host}:{a.port}  live={live_enabled()}")
    ThreadingHTTPServer((a.host, a.port), Handler).serve_forever()
