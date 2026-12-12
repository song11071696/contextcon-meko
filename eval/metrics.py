"""Metrics for a recorded run. Evaluation side only (uses ground truth + the independent rubric).

MEASURED  = observed in the run (wall time, Meko time, hand-off sleeps, Meko calls, polls, steps, routes, reuse hits).
GRADED    = reply body judged against eval/rubric.json (first contact and after a simulated re-open).
MODELLED  = computed from the run, not executed (LLM calls in LLM mode, prompt-size estimates, both baselines).
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from grader import grade, issue_of, facts_found, ORACLE

OLD_FIXED_SLEEP_MS = 1500   # app/nevertwice.py at 90c9c2f: conversation_get up to 4x with time.sleep(1.5) between tries

METRIC_LABELS = {
    "measured": ["wall_ms: end-to-end wall time per ticket incl. hand-off polling sleeps (excl. human time; no LLM latency in extraction mode)",
                 "meko_ms: time spent inside Meko API calls", "handoff_sleep_ms: time slept while polling for Tier-1's hand-off turn",
                 "other_ms = wall - meko - sleep (local work, gaps)", "meko_calls (incl. hand-off polls); extra_polls = polls beyond one read",
                 "steps = Meko calls + human hand-offs", "Tier-2 escalations", "human hand-offs (engineer = simulated ORACLE)",
                 "reuse hits (answered from a learning)", "reuse issue match: the reused learning came from a ticket with the same true issue"],
    "graded": ["first_contact_correct: first reply body passes the independent rubric (eval/rubric.json)",
               "correct_after_reopen: final reply body passes the rubric (a failed first reply is re-opened by a simulated ORACLE customer)"],
    "modelled": ["llm_calls = LLM calls the pipeline would make in LLM mode (real calls are real_llm_calls)",
                 "prompt_tokens = tokenizer count of the prompt each approach would send (estimate, nothing was sent)",
                 "stateless RAG and naive baselines: not executed; tokens, calls and hand-offs derived by rule from the same tickets"],
}


def grade_record(r):
    """Add ground-truth issue + rubric grades to one ticket record (in place)."""
    iss = r.get("truth") or issue_of(r["id"])
    r["truth"] = iss
    first = r.get("first_answer") or r["answer"]
    r["first_contact_correct"] = grade(iss, first)
    r["correct"] = grade(iss, r["answer"])
    r["facts_first"] = facts_found(iss, first)
    r["facts_final"] = facts_found(iss, r["answer"])
    src = r.get("reused_learning_ticket")
    if r["route"] == "reuse" and src:
        r["reuse_issue_match"], r["reuse_issue_match_basis"] = issue_of(src) == iss, "source ticket of the reused learning"
    elif r["route"] == "reuse" and r.get("fix_used") in ORACLE:   # runs before fix round 2 did not record the source ticket
        r["reuse_issue_match"], r["reuse_issue_match_basis"] = r["fix_used"] == iss, "fix label (pre-fix-2 run)"
    else:
        r["reuse_issue_match"] = None
    r["undocumented"] = not ORACLE[iss]["documented"]
    return r


def first_vs_repeat(results):
    seen, groups = set(), {"first": [], "repeat": []}
    for r in results:
        groups["repeat" if r["truth"] in seen else "first"].append(r); seen.add(r["truth"])
    table = {}
    for k, rs in groups.items():
        n = len(rs) or 1
        avg = lambda f: round(sum(f(r) for r in rs) / n, 2)
        table[k] = {"tickets": len(rs),
                    "avg_wall_ms": round(avg(lambda r: r["wall_ms"])), "avg_meko_ms": round(avg(lambda r: r["meko_ms"])),
                    "avg_handoff_sleep_ms": round(avg(lambda r: r.get("handoff_sleep_ms", 0))),
                    "avg_other_ms": round(avg(lambda r: r.get("other_ms", r["wall_ms"] - r["meko_ms"] - r.get("handoff_sleep_ms", 0)))),
                    "avg_wall_excl_sleep_ms": round(avg(lambda r: r["wall_ms"] - r.get("handoff_sleep_ms", 0))),
                    "avg_meko_calls": avg(lambda r: r.get("meko_calls", 0)),
                    "avg_handoff_polls": avg(lambda r: r.get("handoff_polls", 0)), "avg_extra_polls": avg(lambda r: r.get("extra_polls", 0)),
                    "avg_steps": avg(lambda r: r["steps"]),
                    "avg_steps_excl_extra_polls": avg(lambda r: r["steps"] - r.get("extra_polls", 0)),
                    "avg_prompt_tokens": round(sum(r["prompt_tokens"] for r in rs) / n, 1),
                    "real_llm_calls": sum(r.get("real_llm_calls", 0) for r in rs),
                    "human_escalations": sum(1 for r in rs if r["human"]), "tier2_escalations": sum(1 for r in rs if r["route"] == "escalate"),
                    "reused": sum(1 for r in rs if r["route"] == "reuse"),
                    "reuse_issue_match": sum(1 for r in rs if r.get("reuse_issue_match")),
                    "llm_calls": sum(r["llm_calls"] for r in rs),
                    "first_contact_correct": sum(1 for r in rs if r.get("first_contact_correct")),
                    "correct": sum(1 for r in rs if r.get("correct")),
                    "reopened": sum(1 for r in rs if r.get("reopened"))}
    return table


def repeat_escalations(results):
    """Repeats (issue already seen earlier in the run) that still went to Tier-2, with the scores the run recorded."""
    seen, out = {}, []
    for r in results:
        if r["truth"] in seen and r["route"] == "escalate":
            docs = [k.get("rerank") or 0 for k in r.get("kb_chunks", []) if k.get("source", "document") == "document"]
            out.append({"id": r["id"], "fix": r["truth"], "first_seen": seen[r["truth"]], "via": r.get("via"),
                        "best_doc_rerank": round(max(docs, default=0), 3)})
        seen.setdefault(r["truth"], r["id"])
    return out


def summarize(results):
    S = lambda k: sum(r[k] for r in results)
    first_seen, naive_h = set(), 0
    for r in results:
        if r["truth"] not in first_seen and r["undocumented"]:
            naive_h += 1
        first_seen.add(r["truth"])
    return {
        "tickets": len(results),
        "nevertwice": {"prompt_tokens": S("prompt_tokens"), "llm_calls": S("llm_calls"),
                       "real_llm_calls": sum(r.get("real_llm_calls", 0) for r in results), "human_escalations": sum(r["human"] for r in results),
                       "tier2_escalations": sum(r["route"] == "escalate" for r in results),
                       "reopened": sum(1 for r in results if r.get("reopened")),
                       "first_contact_correct": sum(1 for r in results if r.get("first_contact_correct")),
                       "reused": sum(r["route"] == "reuse" for r in results),
                       "reuse_issue_match": sum(1 for r in results if r.get("reuse_issue_match")),
                       "correct": sum(1 for r in results if r.get("correct")), "graded": sum(1 for r in results if r.get("correct") is not None),
                       "foreign_ns_candidates_refused": sum(len(r.get("foreign_ns_candidates") or []) for r in results),
                       "tickets_with_foreign_ns_candidates": sum(1 for r in results if r.get("foreign_ns_candidates"))},
        "stateless_rag": {"prompt_tokens": sum(0 if r["rag_human"] else r["rag_tokens"] for r in results), "llm_calls": sum(0 if r["rag_human"] else 1 for r in results),
                          "human_escalations": sum(r["rag_human"] for r in results)},
        "naive_full_context": {"prompt_tokens": S("naive_tokens"), "llm_calls": len(results), "human_escalations": naive_h},
        "first_vs_repeat": first_vs_repeat(results),
        "repeat_escalations": repeat_escalations(results),
        "meko_reported_tokens_saved": sum(((r.get("meko_token_savings") or {}).get("tokens_saved") or 0) for r in results),
    }


def relabel(run, recompute_note=None):
    """Re-derive metrics from a recorded run's own fields (no new Meko or LLM calls).
    For runs recorded before fix round 2 (no hand-off fields), polling is reconstructed from the logged
    conversation_get events and the fixed 1.5 s sleeps of that code; grades are recomputed with the rubric."""
    llm_mode = bool(run.get("llm_mode"))
    ev = run.get("events") or []
    for r in run["results"]:
        if "measured_steps" not in r:          # recorded before fix round 1
            r["steps_incl_modelled_llm"] = r["steps"]
            r["steps"] = r["measured_steps"] = r["meko_calls"] + (1 if r.get("human") else 0)
            r["modelled_llm_calls"] = r.get("llm_calls", 0)
            r["real_llm_calls"] = r.get("llm_calls", 0) if llm_mode else 0
        if "handoff_polls" not in r:           # recorded before fix round 2
            seg = [e for e in ev if r.get("event_seq") and r["event_seq"][0] <= e["seq"] <= r["event_seq"][1]]
            polls = sum(1 for e in seg if e["tool"] == "conversation_get")
            r["handoff_polls"] = polls
            r["extra_polls"] = max(0, polls - 1)
            r["handoff_sleep_ms"] = OLD_FIXED_SLEEP_MS * max(0, polls - 1)
            r["other_ms"] = r["wall_ms"] - r["meko_ms"] - r["handoff_sleep_ms"]
            r["handoff_reconstructed"] = True
        if "facts_final" not in r and "correct" in r and "label_match_correct" not in r:
            r["label_match_correct"] = r["correct"]           # the old label-read-back grade, kept for comparison only
        grade_record(r)
    run["summary"] = summarize(run["results"])
    run["summary"]["real_llm_calls"] = run["summary"]["nevertwice"]["real_llm_calls"]
    run["metric_labels"] = METRIC_LABELS
    if recompute_note:
        run["recomputed"] = recompute_note
    return run
