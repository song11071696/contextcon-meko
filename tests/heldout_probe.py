"""Held-out paraphrase probe (audit H4): does shared memory get reused from a FRESH conversation for wording that is
not in the 32 tickets? Runs each probe through the live pipeline (no oracle: an unknown issue is queued, nothing saved),
records which item Meko ranked on top, and grades the reply body with the independent rubric (eval side).

    MEKO_API_KEY=... python tests/heldout_probe.py      # after a harness run; namespace from app/state.json
Spends roughly 5-6 Meko calls per probe (6 probes).
"""
import datetime, json, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app")); sys.path.insert(0, os.path.join(ROOT, "eval"))
from nevertwice import Desk, load_state
from grader import grade, facts_found

# Written for this probe; none of these sentences appear in app/data/tickets.json (checked below).
PROBES = [
    ("tracking-csv-utc", "Our carrier-scan export file has all the event times one hour behind what the web app shows. Is the download using a different time zone?"),
    ("eu-ioss", "Buyers in Portugal keep rejecting deliveries because the courier wants them to pay import tax at the door, all orders are around 40 EUR."),
    ("zebra-dpi", "We switched the label printer resolution to 300 and now the thermal labels feed out with nothing printed on them."),
    ("shopify-dup-labels", "Whenever someone on our team changes an order in the Shopify admin, a second postage label gets purchased automatically."),
    ("eu-webhook-ips", "Our Amsterdam account stopped receiving any event callbacks after we locked down the firewall to your published address list."),
    ("auth-clock-skew", "Some of our app servers get signature_expired on signed calls while others with identical code are fine."),
]


def top(events, tool):
    """Top-3 items Meko returned for the probe's search, with their source kind and score."""
    for e in events:
        if e["tool"] != tool:
            continue
        try:
            r = json.loads(e["result"]) if not e["result"].endswith("...") else None
        except ValueError:
            r = None
        txt = e["result"]
        if tool == "knowledgebase_search":
            src = re.findall(r'"source": "(memory|document)"', txt)[:3]
            sc = re.findall(r'"rerank_score": ([0-9.]+)', txt)[:3]
            ns = re.findall(r"\[ns:([^\]]+)\]", txt)[:3]
            return {"sources": src, "rerank": sc, "ns_tags_seen": ns}
        return {"match_quality": (r or {}).get("match_quality") if r else re.findall(r'"match_quality": "(\w+)"', txt)[:1]}
    return None


def main():
    s = load_state(); ns = os.environ.get("NEVERTWICE_NS") or s.get("namespace")
    if not ns:
        sys.exit("run eval/harness.py first (no namespace in app/state.json)")
    tickets = " ".join(t["text"] for t in json.load(open(os.path.join(ROOT, "app", "data", "tickets.json"))))
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    rows = []
    for i, (issue, text) in enumerate(PROBES):
        assert text not in tickets
        desk = Desk(s["datapack_id"], ns=ns)            # no engineer, no customer: live behaviour
        out = desk.handle({"id": f"PROBE-{i+1}", "channel": "chat", "customer": "there", "text": text}, "nevertwice:triage-chat")
        evs = desk.rec.events
        row = {"probe": f"PROBE-{i+1}", "issue": issue, "text": text, "route": out["route"], "via": out["via"],
               "reuse_score": out.get("reuse_score"), "reused_learning_ticket": out.get("reused_learning_ticket"),
               "reused_memory_id": out.get("reused_memory_id"), "foreign_ns_candidates": out.get("foreign_ns_candidates"),
               "reply_correct_by_rubric": grade(issue, out["answer"]), "facts": facts_found(issue, out["answer"]),
               "wall_ms": out["wall_ms"], "meko_ms": out["meko_ms"], "meko_calls": out["meko_calls"],
               "context_search": top(evs, "context_search"), "knowledgebase_search": top(evs, "knowledgebase_search"),
               "conversation_id": out["conversation_id"], "answer": out["answer"]}
        rows.append(row)
        print(row["probe"], issue, row["route"], row["via"], row["reuse_score"], row["reused_learning_ticket"], "rubric", row["reply_correct_by_rubric"], flush=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = os.path.join(ROOT, "evidence", f"heldout-probe-{stamp}.json")
    summary = {"probes": len(rows), "reused": sum(r["route"] == "reuse" for r in rows),
               "reused_from_this_namespace": sum(1 for r in rows if r["route"] == "reuse"),
               "reply_correct_by_rubric": sum(1 for r in rows if r["reply_correct_by_rubric"]),
               "meko_calls": sum(r["meko_calls"] for r in rows), "namespace": ns, "code_commit": commit}
    json.dump({"summary": summary, "rows": rows}, open(path, "w"), indent=1, ensure_ascii=False)
    print(json.dumps(summary)); print("wrote", os.path.relpath(path, ROOT))


if __name__ == "__main__":
    main()
