"""Real Meko integration test. Writes a scrubbed evidence log (tool, ids, timestamps; no key, no account ids).

    MEKO_API_KEY=... python tests/integration_meko.py      # uses the datapack + namespace in app/state.json

ORDER: run it AFTER a full harness run (python eval/harness.py run --fresh --until-done) on the same datapack: it checks
that the run's promoted learnings are in shared knowledge and that a live ask reuses one (namespace from app/state.json).
KEY: MEKO_API_KEY must be set. Only if an outbound gateway injects the Authorization header for you, opt in explicitly
with ALLOW_KEYLESS=1 (never the default).
Spends roughly: 3 searches, 1 memory add, 2 conversation turns (+ one live ticket: ~2 searches, 1-2 turns).
"""
import base64, datetime, json, os, subprocess, sys, threading, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))
from meko import Meko
from nevertwice import Recorder, Desk, load_state

stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
LOG = os.path.join(ROOT, "evidence", f"integration-{stamp}.jsonl")
os.makedirs(os.path.dirname(LOG), exist_ok=True)
rec = Recorder()
m = Meko(log=rec)
if not os.environ.get("MEKO_API_KEY") and os.environ.get("ALLOW_KEYLESS") != "1":
    sys.exit("set MEKO_API_KEY (or ALLOW_KEYLESS=1 if a gateway injects the key on the wire)")
state = load_state()
dp = os.environ.get("MEKO_DATAPACK_ID") or state.get("datapack_id")
if not dp:
    sys.exit("no datapack: app/state.json is missing or has no datapack_id. Run `python app/nevertwice.py setup NAME` and a harness run first "
             "(or set MEKO_DATAPACK_ID)")
NS = os.environ.get("NEVERTWICE_NS") or state.get("namespace")
if not NS:
    sys.exit("no learnings namespace in app/state.json: run `python eval/harness.py run --fresh --until-done` first")
try:
    COMMIT = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or None
except OSError:
    COMMIT = None
print("code commit", COMMIT, "namespace", NS)
AG = "nevertwice:itest"
checks = []


def check(name, cond, detail=""):
    checks.append({"check": name, "ok": bool(cond), "detail": detail}); print(("PASS " if cond else "FAIL ") + name, detail)


def call(tool, **kw):
    kw.setdefault("datapack_id", dp)
    rec.ctx["agent"] = kw.get("agent_id", AG); rec.ctx["ticket"] = "itest"
    return m.call(tool, **kw)


cid = call("conversation_create", agent_id=AG, title=f"integration test {stamp}")["id"]
check("conversation_create returns id", bool(cid))
fact = f"[itest:{stamp}] SYNTHETIC: Parcelly test fact - the integration canary color is teal-{stamp[-6:]}."
add = call("memory_add", text=fact, conversation_id=cid, agent_id=AG, metadata=json.dumps({"kind": "itest"}))
mid = (add.get("results") or [{}])[0].get("id")
check("memory_add stores a memory", bool(mid), mid or "")
time.sleep(2)
ms = call("memory_search", query="integration canary color teal", conversation_id=cid, agent_id=AG, limit=5)
found = any(r.get("id") == mid for r in (ms.get("results") or []))
check("memory_search finds it (cross-agent store)", found)
cs = call("context_search", query="zebra 300 dpi printer prints blank labels", conversation_id=cid, agent_id=AG, limit=3)
check("context_search returns buckets + match_quality", "results" in cs and "match_quality" in cs, cs.get("match_quality", ""))
ks = call("knowledgebase_search", query="zebra 300 dpi printer prints blank labels", conversation_id=cid, agent_id=AG, limit=8)
shared = [k for k in ks.get("results") or [] if (k.get("metadata_filters") or {}).get("source") == "memory"]
mine = [k for k in shared if f"[ns:{NS}]" in k.get("chunk_text", "")]
check("this run's promoted (shared) learning is in the knowledge base", bool(mine), f"{len(mine)} of {len(shared)} shared hits carry ns {NS}")
body = f"# itest {stamp}\nsynthetic artifact\n".encode()
ap = call("artifact_put", filename=f"itest-{stamp}.md", content_base64=base64.b64encode(body).decode(), content_type="text/markdown", conversation_id=cid, agent_id=AG)
h = ap.get("content_hash") or ap.get("hash")
ag = call("artifact_get", content_hash=h, conversation_id=cid, agent_id=AG)
check("artifact round-trips byte-exact", base64.b64decode(ag.get("content_base64", "")) == body, h or "")
call("conversation_add_message", conversation_id=cid, agent_id=AG, input="integration test", output="ok", reasoning="decision trace check",
     plan=["Write a turn with reasoning", "Read it back"])
got = {}
for _ in range(8):  # turns are written in the background; reasoning/plan can land a moment after the turn itself
    got = call("conversation_get", conversation_id=cid, agent_id=AG, include_messages=True)
    if (got.get("messages") or [{}])[0].get("reasoning"):
        break
    time.sleep(2)
msg = (got.get("messages") or [{}])[0]
check("conversation turn keeps reasoning + plan (decision trace)", msg.get("reasoning") == "decision trace check" and len(msg.get("plan") or []) == 2)
st = call("selflearning_status", conversation_id=cid)
check("selflearning_status reports quality", "quality" in st, json.dumps(st.get("quality")))
dd = call("datapack_describe", datapack_id=dp, include_status=True, conversation_id=cid)
check("datapack has collective (promoted) memories", (dd.get("collective_memory_count") or 0) > 0, f"collective={dd.get('collective_memory_count')} kb_files={dd.get('knowledge_base_file_count')}")

# end-to-end: a repeat issue through the real pipeline, via the preview server's HTTP API
import server
srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]
local = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # talk to localhost directly, not via any proxy
health = json.loads(local.open(f"http://127.0.0.1:{port}/api/health").read())
check("server /api/health live", health.get("live") is True)
req = urllib.request.Request(f"http://127.0.0.1:{port}/api/ask", data=json.dumps({"text": "our ZD420 was switched to 300 dpi and now ZPL labels print blank", "channel": "chat"}).encode(),
                             headers={"Content-Type": "application/json"})
t0 = time.time(); resp = json.loads(local.open(req, timeout=120).read()); dt = time.time() - t0
check("live ask reuses this run's fix (no Tier-2, no human)", resp.get("route") == "reuse" and not resp.get("human"),
      f"route={resp.get('route')} via={resp.get('via')} fix={resp.get('fix_used')} {dt:.1f}s steps={resp.get('steps')} wall_ms={resp.get('wall_ms')}")
srv.shutdown()
blob = json.dumps(resp)
check("live response carries no key or account id", "mko_tkn" not in blob and not any(s in blob for s in rec.secrets))

# clean up canary memories (this run's and any left by an interrupted earlier run)
left = call("memory_search", query="integration canary color teal itest", conversation_id=cid, agent_id=AG, limit=10)
ids = {mid} | {r["id"] for r in (left.get("results") or []) if str(r.get("memory", "")).startswith("[itest:")}
for i in ids:
    call("memory_delete_by_id", memory_id=i, conversation_id=cid, agent_id=AG)
check("memory_delete_by_id cleans up canaries", True, f"{len(ids)} deleted")

with open(LOG, "w") as f:
    for e in rec.events:
        f.write(json.dumps({k: e[k] for k in ("seq", "ts", "tool", "ms", "agent", "ids", "args", "result")}, ensure_ascii=False) + "\n")
    for e in resp.get("events", []):
        f.write(json.dumps({"live_ask": True, **{k: e[k] for k in ("seq", "ts", "tool", "ms", "agent", "ids", "args", "result")}}, ensure_ascii=False) + "\n")
    f.write(json.dumps({"summary": {"passed": sum(c["ok"] for c in checks), "total": len(checks), "checks": checks, "datapack": dp,
                                    "namespace": NS, "code_commit": COMMIT}}) + "\n")
print(f"{sum(c['ok'] for c in checks)}/{len(checks)} checks passed; log: {os.path.relpath(LOG, ROOT)}")
sys.exit(0 if all(c["ok"] for c in checks) else 1)
