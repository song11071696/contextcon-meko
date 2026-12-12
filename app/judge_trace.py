"""Build a judge-clickable end-to-end trace from a recorded run:
first occurrence (triage -> solver/human) -> curator promotes to shared -> other triage agent reuses it."""
import json, sys, os

def build(run, fix="zebra-dpi"):
    res = [r for r in run["results"] if r["truth"] == fix]
    first = res[0]
    reuse_other = next((r for r in res[1:] if r["route"] == "reuse" and r["agent"] != first["agent"]),
                       next((r for r in res[1:] if r["route"] == "reuse"), res[-1]))
    ev = run["events"]
    seg = lambda r: [e for e in ev if r["event_seq"][0] <= e["seq"] <= r["event_seq"][1]]
    mids = first.get("memory_ids") or []
    promote = [e for e in ev if e["tool"] == "memory_promote" and any(m in json.dumps(e) for m in mids)]
    cur_label = promote[0]["ticket"] if promote else None
    cur_events = [e for e in ev if e["ticket"] == cur_label] if cur_label else []
    stages = [
        {"stage": "1. Tier-1 triage (email bot) finds nothing reusable and hands off", "ticket": first["id"], "agent": first["agent"],
         "events": [e for e in seg(first) if e["actor"] == first["agent"]]},
        {"stage": f"2. Tier-2 solver investigates ({first['via']}) and saves the learning + artifact", "ticket": first["id"], "agent": "nevertwice:solver",
         "events": [e for e in seg(first) if e["actor"] == "nevertwice:solver"]},
        {"stage": "3. Curator reviews learnings, promotes verified ones to shared team knowledge, replays weak searches", "ticket": cur_label,
         "agent": "nevertwice:curator", "events": cur_events},
        {"stage": "4. A different agent (chat bot) reuses the shared solution - no Tier-2, no human", "ticket": reuse_other["id"],
         "agent": reuse_other["agent"], "events": seg(reuse_other)},
    ]
    return {"fix": fix, "title": run.get("fixes_title", {}).get(fix) if run.get("fixes_title") else fix,
            "memory_ids": mids, "first": {k: first[k] for k in ("id", "agent", "text", "answer", "route", "via", "wall_ms", "meko_ms", "handoff_sleep_ms", "meko_calls", "extra_polls", "steps", "prompt_tokens", "human", "first_contact_correct", "correct")},
            "reuse": {k: reuse_other.get(k) for k in ("id", "agent", "text", "answer", "route", "via", "reuse_score", "reused_from", "reused_learning_ticket", "reuse_issue_match", "wall_ms", "meko_ms", "handoff_sleep_ms", "meko_calls", "steps", "prompt_tokens", "human", "artifact_bytes", "first_contact_correct", "correct")},
            "stages": stages}

if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else sorted(__import__("glob").glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "runs", "run-*.json")))[-1]
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eval"))
    from metrics import relabel
    run = relabel(json.load(open(src, encoding="utf-8")))
    t = build(run, sys.argv[2] if len(sys.argv) > 2 else "zebra-dpi")
    print(json.dumps(t, indent=1, ensure_ascii=False))
