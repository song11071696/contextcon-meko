"""Copy the recorded run + judge trace into ../web/data so the static UI can load them (no server needed)."""
import json, os, sys
from judge_trace import build
from nevertwice import scrub, SENSITIVE_KEYS, relabel
HERE = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1] if len(sys.argv) > 1 else sorted(__import__("glob").glob(os.path.join(HERE, "runs", "run-*.json")))[-1]
run = relabel(json.load(open(src)))  # measured vs modelled metrics, derived from the run itself
fixes = json.load(open(os.path.join(HERE, "data", "fixes.json")))
run["fixes_title"] = {k: v["title"] for k, v in fixes.items()}
run["fixes_documented"] = {k: v["documented"] for k, v in fixes.items()}
run["synthetic_data"] = True
run = scrub(run)
out = os.path.join(os.path.dirname(HERE), "web", "data")
os.makedirs(out, exist_ok=True)
json.dump(run, open(os.path.join(out, "run.json"), "w"), ensure_ascii=False)
json.dump(build(run), open(os.path.join(out, "trace.json"), "w"), ensure_ascii=False, indent=1)
# also as JS so index.html works straight from file:// (browsers block fetch() of local files)
open(os.path.join(out, "run.js"), "w").write("window.RUN=" + json.dumps(run, ensure_ascii=False) + ";")
json.dump(build(run), open(os.path.join(os.path.dirname(HERE), "evidence", "judge_trace.json"), "w"), ensure_ascii=False, indent=1)
open(os.path.join(out, "trace.js"), "w").write("window.TRACE=" + json.dumps(build(run), ensure_ascii=False) + ";")
print("wrote", out, os.path.getsize(os.path.join(out, "run.json")), "bytes")
