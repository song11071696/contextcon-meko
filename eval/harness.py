"""Evaluation harness: replays the 32 synthetic tickets through the pipeline (app/nevertwice.py) on real Meko.

Separation (fix round 2):
- The pipeline gets tickets as {id, day, channel, customer, text} only (app/data/tickets.json has no labels).
- Ground truth (eval/ground_truth.json), the rubric (eval/rubric.json) and the oracle notes (eval/oracle_engineer.json)
  are read only here and in eval/grader.py / eval/metrics.py.
- Two SIMULATED HUMANS are plugged into the pipeline and are ORACLES by construction:
    engineer(ticket_id) -> the true issue's engineer note + fix label   (plays the human engineer)
    customer(ticket_id, answer) -> rubric verdict on the reply body      (plays the merchant who re-opens a wrong answer)
- Grading is on the reply body against the rubric, never on the fix label.

    python eval/harness.py run --fresh --until-done      # or --budget 95 (default) and re-run until the summary prints
"""
import argparse, datetime, glob, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "app")); sys.path.insert(0, HERE)
import nevertwice as nt
from nevertwice import Desk, load_state, require_state, save_state, ntok, SYSTEM, KB_ANSWER_MIN
from grader import grade, issue_of, ORACLE
from metrics import grade_record, summarize, METRIC_LABELS

RUNS = os.path.join(ROOT, "app", "runs")
CK = os.path.join(ROOT, "app", "checkpoint.json")
KB_FULL = "\n\n".join(open(p, encoding="utf-8").read() for p in sorted(glob.glob(os.path.join(ROOT, "app", "data", "kb", "*.md"))))


def oracle_engineer(ticket_id, text=None):
    """SIMULATED HUMAN ENGINEER (ORACLE): knows the synthetic ticket's true issue."""
    iss = issue_of(ticket_id)
    if not iss:
        return None
    o = ORACLE[iss]
    return {"note": o["engineer_note"], "fix_id": iss, "title": o["title"], "oracle": True}


def oracle_customer(ticket_id, answer):
    """SIMULATED CUSTOMER (ORACLE): accepts the reply iff its body passes the grading rubric."""
    iss = issue_of(ticket_id)
    return grade(iss, answer) if iss else None


def baselines(t, out, history_before):
    """MODELLED baselines (not executed). Uses ground truth's `documented` flag by rule."""
    naive_prompt = f"{SYSTEM}\n\nAll documentation:\n{KB_FULL}\n\nAll previous tickets:\n" + "\n\n".join(history_before) + f"\n\nTicket:\n{t['text']}"
    docs = [k["text"] for k in out.get("kb_chunks", []) if k["source"] == "document"][:3]
    rag_prompt = f"{SYSTEM}\n\nContext:\n" + "\n---\n".join(docs) + f"\n\nTicket:\n{t['text']}"
    best = max([k.get("rerank") or 0 for k in out.get("kb_chunks", []) if k["source"] == "document"], default=0)
    undocumented = not ORACLE[issue_of(t["id"])]["documented"]
    return {"naive_tokens": ntok(naive_prompt), "rag_tokens": ntok(rag_prompt), "rag_human": undocumented or best < KB_ANSWER_MIN}


def code_commit():
    """Commit the run was produced on, read from git (plus a dirty-tree flag); NEVERTWICE_COMMIT only as a fallback
    (e.g. a source zip without .git). Fix round 3: run 20261212-133235 predates this and recorded the env variable."""
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    except OSError:
        sha, dirty = "", None
    if sha:
        return {"code_commit": sha, "code_commit_source": "git", "git_dirty": dirty}
    return {"code_commit": os.environ.get("NEVERTWICE_COMMIT"), "code_commit_source": "env NEVERTWICE_COMMIT", "git_dirty": None}


class RunLock:
    """One run per datapack at a time. fcntl on Linux/macOS, msvcrt on Windows."""
    def __init__(self, path):
        self.f = open(path, "a+")
        try:
            import fcntl
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            import msvcrt
            try:
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                sys.exit("another run is in progress")
        except BlockingIOError:
            sys.exit("another run is in progress")


def cmd_run(budget_s=95.0, fresh=False, ns=None):
    """Resumable: processes tickets until the time budget is spent, checkpointing after each one."""
    lock = RunLock(os.path.join(ROOT, "app", ".run.lock"))
    s = require_state("datapack_id"); dp = s["datapack_id"]
    tickets = json.load(open(os.path.join(ROOT, "app", "data", "tickets.json"), encoding="utf-8"))
    if os.path.exists(CK) and not fresh:
        ck = json.load(open(CK, encoding="utf-8"))
    else:
        rid = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        ck = {"run_id": rid, "ns": ns or f"run-{rid}", "started_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M"),
              "results": [], "curation": [], "events": [], "memories": {}, "reuse_counts": {}, "history": [], "curated_days": []}
    desk = Desk(dp, ns=ck["ns"], engineer=oracle_engineer, customer=oracle_customer)
    desk.memories, desk.reuse_counts = ck["memories"], ck["reuse_counts"]
    desk.rec.events = ck["events"]
    since = datetime.datetime.strptime(ck["started_utc"], "%Y-%m-%d %H:%M")   # naive UTC
    t0 = time.time()
    done = {r["id"] for r in ck["results"]}

    def save():
        ck["memories"], ck["reuse_counts"], ck["events"] = desk.memories, desk.reuse_counts, desk.rec.events
        json.dump(ck, open(CK, "w", encoding="utf-8"), ensure_ascii=False)
    for t in tickets:
        if t["id"] in done:
            continue
        if time.time() - t0 > budget_s:
            save(); print("budget spent; run again to continue (or use --until-done)", flush=True); return
        prev_days = {r["day"] for r in ck["results"]}
        for d in sorted(prev_days):
            if d < t["day"] and d not in ck["curated_days"]:
                ck["curation"].append(desk.curate(f"end of day {d}", since=since)); ck["curated_days"].append(d); save()
        agent = "nevertwice:triage-email" if t["channel"] == "email" else "nevertwice:triage-chat"
        hist = list(ck["history"])
        out = desk.handle(t, agent)              # the pipeline sees t without labels (Desk.handle whitelists fields)
        out.update(baselines(t, out, hist))
        grade_record(out)
        ck["history"].append(f"Ticket {t['id']}: {t['text']}\nResolution: {out['answer']}")
        ck["results"].append(out); save()
        print(f"{t['id']} {out['route']:<8} via={out['via']:<7} label={out.get('fix_used') or '-':<22} first_ok={out['first_contact_correct']} "
              f"final_ok={out['correct']} wall={out['wall_ms']} meko={out['meko_ms']} sleep={out['handoff_sleep_ms']} polls={out['handoff_polls']} "
              f"foreign={len(out['foreign_ns_candidates'])}", flush=True)
    last_day = max(r["day"] for r in ck["results"])
    if last_day not in ck["curated_days"]:
        if time.time() - t0 > budget_s:
            save(); print("budget spent before final curation; run again", flush=True); return
        ck["curation"].append(desk.curate(f"end of day {last_day}", since=since)); ck["curated_days"].append(last_day); save()
    if "engineering" not in ck:
        ck["engineering"] = desk.engineering_digest(); save()
    results = ck["results"]
    summary = summarize(results)
    summary["real_llm_calls"] = summary["nevertwice"]["real_llm_calls"]
    calls = {}
    for e in desk.rec.events:
        calls[e["tool"]] = calls.get(e["tool"], 0) + 1
    run = {"run_id": ck["run_id"], "namespace": ck["ns"], "datapack_id": dp, "datapack_name": s.get("datapack_name"),
           "thresholds": {"REUSE_MEMORY_MIN": nt.REUSE_MEMORY_MIN, "REUSE_SHARED_MIN": nt.REUSE_SHARED_MIN, "KB_ANSWER_MIN": nt.KB_ANSWER_MIN},
           "handoff_sleeps": list(nt.HANDOFF_SLEEPS), "tokenizer": nt.TOKENIZER,
           "llm_mode": bool(os.environ.get("LLM_API_KEY")), **code_commit(),
           "summary": summary, "meko_calls": calls, "results": results,
           "curation": ck["curation"], "engineering": ck.get("engineering"), "events": desk.rec.events, "metric_labels": METRIC_LABELS,
           "simulated_humans": {"engineer": "ORACLE: eval/oracle_engineer.json note for the ticket's true issue",
                                "customer": "ORACLE: re-opens when the reply body fails eval/rubric.json"}}
    os.makedirs(RUNS, exist_ok=True)
    path = os.path.join(RUNS, f"run-{ck['run_id']}.json")
    json.dump(run, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump(run, open(os.path.join(RUNS, "latest.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    s["namespace"] = ck["ns"]; s["latest_run"] = ck["run_id"]; save_state(s)   # live ask reuses this run's learnings
    os.replace(CK, CK + ".done")   # os.replace: also works when a previous .done file exists (Windows)
    print(json.dumps(summary["first_vs_repeat"], indent=1)); print("meko calls", sum(calls.values()), calls); print("wrote", path)
    return run


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--fresh", action="store_true", help="start a new run (new namespace) instead of resuming the checkpoint")
    ap.add_argument("--until-done", action="store_true", help="no time budget: run all tickets in one go")
    ap.add_argument("--budget", type=float, default=95.0, help="seconds per invocation before checkpointing (default 95)")
    ap.add_argument("--ns", default=None, help="learnings namespace (default run-<run id>)")
    a = ap.parse_args()
    cmd_run(budget_s=float("inf") if a.until_done else a.budget, fresh=a.fresh, ns=a.ns)
