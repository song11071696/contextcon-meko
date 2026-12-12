"""Copy a recorded run + judge trace into ../web/data so the static UI can load them (no server needed).

    python app/export_web.py [app/runs/run-<id>.json]
Metrics are (re)derived by eval/metrics.py: rubric grades, hand-off polling split, measured vs modelled labels.
"""
import json, os, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "eval"))
from judge_trace import build
from nevertwice import scrub
from metrics import relabel
from grader import ORACLE

src = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob(os.path.join(HERE, "runs", "run-*.json")))[-1]
run = relabel(json.load(open(src, encoding="utf-8")))
run["fixes_title"] = {k: v["title"] for k, v in ORACLE.items()}
run["fixes_documented"] = {k: v["documented"] for k, v in ORACLE.items()}
run["synthetic_data"] = True
run = scrub(run)
out = os.path.join(ROOT, "web", "data")
os.makedirs(out, exist_ok=True)
trace = build(run)
json.dump(run, open(os.path.join(out, "run.json"), "w", encoding="utf-8"), ensure_ascii=False)
json.dump(trace, open(os.path.join(out, "trace.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
# also as JS so index.html works straight from file:// (browsers block fetch() of local files)
open(os.path.join(out, "run.js"), "w", encoding="utf-8").write("window.RUN=" + json.dumps(run, ensure_ascii=False) + ";")
open(os.path.join(out, "trace.js"), "w", encoding="utf-8").write("window.TRACE=" + json.dumps(trace, ensure_ascii=False) + ";")
json.dump(trace, open(os.path.join(ROOT, "evidence", "judge_trace.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote", out, os.path.getsize(os.path.join(out, "run.json")), "bytes from", os.path.relpath(src, ROOT))
