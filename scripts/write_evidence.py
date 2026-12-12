"""Write evidence/METRICS.md and evidence/JUDGE_TRACE.md from recorded runs (no Meko or LLM calls).

    python scripts/write_evidence.py [NEW_RUN_JSON] [OLD_RUN_JSON] [PROBE_JSON]
"""
import glob, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app")); sys.path.insert(0, os.path.join(ROOT, "eval"))
from metrics import relabel
from judge_trace import build
from grader import ORACLE, grade, grade_keyword_only, issue_of

runs = sorted(glob.glob(os.path.join(ROOT, "app", "runs", "run-*.json")))
NEW = sys.argv[1] if len(sys.argv) > 1 else runs[-1]
OLD = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "app", "runs", "run-20261212-075246.json")
PROBE = sys.argv[3] if len(sys.argv) > 3 else (sorted(glob.glob(os.path.join(ROOT, "evidence", "heldout-probe-*.json"))) or [None])[-1]
rd = lambda p: json.load(open(p, encoding="utf-8"))
new = relabel(rd(NEW))
old = relabel(rd(OLD), "recomputed from run 20261212-075246 at 90c9c2f")
probe = rd(PROBE) if PROBE else None
pct = lambda a, b: f"{round((1 - a / b) * 100)}%" if b else "-"
s = lambda ms: f"{ms / 1000:.2f} s"


def fvr_table(run, title, this_run=True):
    F, R = run["summary"]["first_vs_repeat"]["first"], run["summary"]["first_vs_repeat"]["repeat"]
    rows = [
        ("Tickets", F["tickets"], R["tickets"], ""),
        ("**Wall time minus hand-off polling sleeps** per ticket (primary latency metric: end-to-end wall time minus the separable `time.sleep` while polling for Tier-1's hand-off; still includes the poll calls themselves)", s(F["avg_wall_excl_sleep_ms"]), s(R["avg_wall_excl_sleep_ms"]), "−" + pct(R["avg_wall_excl_sleep_ms"], F["avg_wall_excl_sleep_ms"])),
        ("End-to-end wall time per ticket, incl. hand-off polling sleeps (excl. human time; no LLM latency)", s(F["avg_wall_ms"]), s(R["avg_wall_ms"]), "−" + pct(R["avg_wall_ms"], F["avg_wall_ms"])),
        ("  of which inside Meko API calls", s(F["avg_meko_ms"]), s(R["avg_meko_ms"]), "−" + pct(R["avg_meko_ms"], F["avg_meko_ms"])),
        ("  of which hand-off polling sleeps", s(F["avg_handoff_sleep_ms"]), s(R["avg_handoff_sleep_ms"]), ""),
        ("  of which other (local work, gaps)", s(F["avg_other_ms"]), s(R["avg_other_ms"]), ""),
        ("Avg Meko calls per ticket (incl. polls)", F["avg_meko_calls"], R["avg_meko_calls"], "−" + pct(R["avg_meko_calls"], F["avg_meko_calls"])),
        ("  of which hand-off polls (conversation_get) / extra polls beyond one read", f"{F['avg_handoff_polls']} / {F['avg_extra_polls']}", f"{R['avg_handoff_polls']} / {R['avg_extra_polls']}", ""),
        ("**Avg steps** (= Meko calls + human hand-offs)", F["avg_steps"], R["avg_steps"], "−" + pct(R["avg_steps"], F["avg_steps"])),
        ("Avg steps counting the hand-off poll as one step", F["avg_steps_excl_extra_polls"], R["avg_steps_excl_extra_polls"], "−" + pct(R["avg_steps_excl_extra_polls"], F["avg_steps_excl_extra_polls"])),
        ("Tier-2 escalations", f"{F['tier2_escalations']}/{F['tickets']}", f"{R['tier2_escalations']}/{R['tickets']}", ""),
        ("Human hand-offs (engineer = simulated oracle; incl. re-opens)", F["human_escalations"], R["human_escalations"], ""),
        ("**Reuse hits** (answered from a learning)", F["reused"], f"{R['reused']}/{R['tickets']}", ""),
        ("  reused learning came from a ticket with the same true issue", F["reuse_issue_match"], f"{R['reuse_issue_match']}/{R['reused']}", ""),
        ("Correct at first contact (reply body vs keyword rubric" + ("; see provenance below)" if this_run else ")"), f"{F['first_contact_correct']}/{F['tickets']}", f"{R['first_contact_correct']}/{R['tickets']}", ""),
        ("Correct after a simulated re-open" + (" (by construction, see below)" if this_run else ""), f"{F['correct']}/{F['tickets']}", f"{R['correct']}/{R['tickets']}", ""),
        ("Re-opened by the simulated customer", F["reopened"], R["reopened"], ""),
        ("Real LLM calls", F["real_llm_calls"], R["real_llm_calls"], ""),
        ("MODELLED: LLM calls in LLM mode", F["llm_calls"], R["llm_calls"], ""),
        ("MODELLED: est. prompt tokens per ticket", F["avg_prompt_tokens"], R["avg_prompt_tokens"], "−" + pct(R["avg_prompt_tokens"], F["avg_prompt_tokens"])),
    ]
    out = [f"| {title} | First occurrence | Repeat | Change |", "|---|---|---|---|"]
    out += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows]
    return "\n".join(out)


N, G, V = new["summary"]["nevertwice"], new["summary"]["stateless_rag"], new["summary"]["naive_full_context"]
RE = new["summary"]["repeat_escalations"]
res = {r["id"]: r for r in new["results"]}
calls = new["meko_calls"]
lines = [f"# Metrics — run {new['run_id']} (namespace `{new['namespace']}`, datapack `{new['datapack_name']}`)", "",
         f"Recorded by `eval/harness.py` on code commit `{new.get('code_commit')}`. All tickets, customers and the Parcelly product are synthetic. "
         f"**Real LLM calls: {N['real_llm_calls']} (extraction mode).** {sum(calls.values())} real Meko calls.", "",
         "Labels: **MEASURED** = observed in the run. **GRADED** = reply body judged by `eval/grader.py` against `eval/rubric.json` (required key facts per issue; fix labels are never consulted). "
         "**MODELLED** = computed from the run, not executed. **ORACLE** = a simulated human that knows the synthetic ground truth: the human engineer (`eval/oracle_engineer.json`) and the customer who re-opens a reply that fails the rubric.", "",
         "## First occurrence vs repeat (this run)", "", fvr_table(new, "MEASURED / GRADED (MODELLED rows marked)"), "",
         "How to read the time rows: the **primary** comparison is wall time minus the hand-off polling sleeps "
         f"({s(new['summary']['first_vs_repeat']['first']['avg_wall_excl_sleep_ms'])} → {s(new['summary']['first_vs_repeat']['repeat']['avg_wall_excl_sleep_ms'])}, "
         f"−{pct(new['summary']['first_vs_repeat']['repeat']['avg_wall_excl_sleep_ms'], new['summary']['first_vs_repeat']['first']['avg_wall_excl_sleep_ms'])}), "
         "because in extraction mode the solver waits for a hand-off it does not use: it extracts its reply first, then polls `conversation_get` until Meko has written Tier-1's hand-off turn "
         "(an asynchronous write that became readable ~3-5 s after it was sent) and only appends that text to its reasoning trace. **The hand-off read does not affect extraction-mode replies.** "
         "End-to-end wall time (incl. that sleep) and time inside Meko API calls are shown next to it; the separable sleep and the extra polls are listed apart.", "",
         f"{RE and len(RE)} of 19 repeats still went to Tier-2: " + "; ".join(
             f"{x['id']} ({x['fix']}, first seen {x['first_seen']}): " + (
                 f"answered from docs (best passage rerank {x['best_doc_rerank']}), no human" if x["via"] == "kb" else
                 f"simulated engineer; best document passage returned {x['best_doc_rerank']}" + (" (no document passage among the returned results)" if not x["best_doc_rerank"] else ""))
             + (f"; {len(res[x['id']]['foreign_ns_candidates'])} older-run learning(s) above threshold refused by the namespace filter" if res[x["id"]].get("foreign_ns_candidates") else "")
             for x in RE) + ". In each case this run's own learning for that issue was not yet promoted to shared knowledge and was not returned above the 0.60 memory threshold.", "",
         "## Where the correct replies come from (provenance, MEASURED from the run record)", "",
         "The simulated engineer is an **oracle**: its note is written from the synthetic ground truth, and every oracle note passes its own rubric (unit test `test_every_oracle_note_passes_its_own_rubric`). "
         "So a reply whose text is the oracle note is correct **by construction**, and only replies the oracle did not write test the pipeline.", "",
         "| First reply comes from | Tickets (first / repeat) | Correct by rubric |", "|---|---|---|"]
PV = new["summary"]["provenance"]; FR = PV["first_reply"]
_lab = {"oracle_note": "Simulated engineer (oracle) note, verbatim", "reuse_oracle_learning": "Reuse of an oracle-written learning",
        "docs_extraction": "Automated doc extraction (knowledge base)", "reuse_docs_learning": "Reuse of a doc-sourced learning"}
for c in ("oracle_note", "reuse_oracle_learning", "docs_extraction", "reuse_docs_learning"):
    x = FR.get(c) or {"n": 0, "correct": 0, "first": {"n": 0}, "repeat": {"n": 0}}
    extra = f" ({x['oracle_written']} written by the engineer, {x['oracle_corrected']} docs learnings the engineer corrected after a re-open)" if c == "reuse_oracle_learning" else ""
    lines.append(f"| {_lab[c]}{extra} | {x['n']} ({x['first']['n']} / {x['repeat']['n']}) | {x['correct']}/{x['n']}" + (" (by construction)" if c in ("oracle_note", "reuse_oracle_learning") else "") + " |")
FC, AR = PV["first_contact"], PV["after_reopen"]
lines += ["",
          f"- **Replies the oracle did not write: {FC['not_oracle_text']['correct']}/{FC['not_oracle_text']['n']} correct at first contact** "
          f"(doc extraction {FR['docs_extraction']['correct']}/{FR['docs_extraction']['n']}, reuse of doc-sourced learnings {FR['reuse_docs_learning']['correct']}/{FR['reuse_docs_learning']['n']}). "
          f"Replies whose text is the oracle note: {FC['oracle_text']['correct']}/{FC['oracle_text']['n']} (all {FC['oracle_text_verbatim']} contain the note verbatim).",
          f"- **After a simulated re-open: {N['correct']}/32, by construction.** The re-opening customer is the rubric itself, and each failing reply ({AR['reopened']}) was replaced by the oracle note "
          f"({AR['reopen_replies_are_oracle_note']}/{AR['reopened']} verbatim). Of the 32 final replies, {AR['oracle_text']['n']} are oracle text and {AR['not_oracle_text']['n']} are automated replies that already passed at first contact. "
          "Both after-re-open figures (first occurrence and repeat) are therefore driven by simulated input (oracle + rubric), not by the pipeline.",
          "- The 32/32 figure is not used as a headline anywhere.", "",
          "## Rubric: what it is and what it is not", "",
          "`eval/rubric.json` + `eval/grader.py` is a **keyword rubric**: each required fact is a set of alternative regexes, and a reply passes when every fact is present. "
          "It suits extraction mode, where reply text is copied verbatim from a document or an engineer note; it is **not a semantic grader** and says nothing about model-written replies. "
          "Fix round 3 added a fail-closed negation guard (a negated keyword such as \"not a 203 dpi problem\", \"label_dpi has no effect\", \"IOSS is irrelevant\", \"VAT is not the cause\" does not count, "
          "and a reply that asserts a fact and its negation fails); unit tests cover these counterexamples and check that causal negations in correct replies (\"no dimensions were sent\") still pass.", ""]
_rg = []
for name, run in (("run 20261212-133235", new), ("original run 20261212-075246", old)):
    b1 = sum(1 for r in run["results"] if grade_keyword_only(r["truth"], r.get("first_answer") or r["answer"]))
    b2 = sum(1 for r in run["results"] if grade_keyword_only(r["truth"], r["answer"]))
    a1 = sum(1 for r in run["results"] if grade(r["truth"], r.get("first_answer") or r["answer"]))
    a2 = sum(1 for r in run["results"] if grade(r["truth"], r["answer"]))
    _rg.append(f"| {name} | {b1}/32 → {a1}/32 | {b2}/32 → {a2}/32 |")
if probe:
    pb = sum(1 for r in probe["rows"] if grade_keyword_only(r["issue"], r["answer"])); pa = sum(1 for r in probe["rows"] if grade(r["issue"], r["answer"]))
    _rg.append(f"| held-out probe {os.path.basename(PROBE)} | {pb}/6 → {pa}/6 | – |")
lines += ["**Re-graded frozen replies, not a new run.** The stored reply texts were graded again with the new grader (no Meko or LLM calls); before (fix-round-2 grader) → after (with negation guard):", "",
          "| Frozen replies | First contact | After re-open |", "|---|---|---|"] + _rg + ["",
          "No stored reply changed grade. The simulated customer's re-open decisions recorded in the run were made by the fix-round-2 grader; since no grade changed, they are unaffected.", "",
         "## Modelled comparison with baselines (same 32 tickets, not executed)", "",
         "| | NeverTwice | Stateless RAG (modelled) | Naive full context (modelled) |", "|---|---|---|---|",
         f"| Est. prompt tokens (MODELLED) | {N['prompt_tokens']:,} | {G['prompt_tokens']:,} | {V['prompt_tokens']:,} |",
         f"| LLM calls (MODELLED; real: {N['real_llm_calls']}) | {N['llm_calls']} | {G['llm_calls']} | {V['llm_calls']} |",
         f"| Human hand-offs (NeverTwice MEASURED incl. {N['reopened']} re-opens; baselines by rule) | {N['human_escalations']} | {G['human_escalations']} | {V['human_escalations']} |", "",
         "Baseline rules: stateless RAG hands off when the issue is undocumented (ground-truth flag) or the best doc passage reranks below 0.50, otherwise one call with the top-3 doc chunks; naive sends all docs + all previous tickets every time, human only on the first occurrence of an undocumented issue (assumes a model that never misreads the long prompt).", "",
         f"Totals: reuse hits {N['reused']}/32 (all repeats: {new['summary']['first_vs_repeat']['repeat']['reused']}/19), first-contact correct {N['first_contact_correct']}/32, correct after re-open {N["correct"]}/32 (by construction), re-opened {N['reopened']}. "
         f"Meko calls by tool: {json.dumps(calls)}.", "",
         "## Shared datapack, namespace and contamination", "",
         "Meko Free allows 10 datapacks and all 10 are used, so this run shares datapack `nevertwice-parcelly-final` with the original run 20261212-075246 (same 32 ticket texts, its 16 memories and 14 promoted learnings). "
         f"A clean first-time run on an empty datapack was not possible. Instead every learning of this run is tagged `[ns:{new['namespace']}]` and only same-namespace learnings are reused. "
         f"Measured contamination: {N['tickets_with_foreign_ns_candidates']} of 32 tickets got at least one older-run learning above a reuse threshold ({N['foreign_ns_candidates_refused']} refused in total). "
         "Older learnings still occupy search result slots and the datapack-wide self-learning log, so retrieval ranks and quality scores are not those of an empty datapack.", "",
         "## Self-learning (what it does and does not show)", ""]
for c in new["curation"]:
    q0, q1 = c.get("quality_before") or {}, c.get("quality_after") or {}
    lines.append(f"- {c['label']}: Meko quality {q0.get('pct')}% of {q0.get('searches')} searches before → {q1.get('pct')}% of {q1.get('searches')} after the pass (datapack-wide, includes the earlier run's searches); promoted {len(c.get('promoted_detail') or [])}.")
    for v in c.get("verified") or []:
        r = v.get("result") or {}
        tops = ", ".join(f"{t['s']} {t['score']:.2f}" for t in (r.get("top_results") or [])[:2])
        lines.append(f"  - `selflearning_verify` replay of \"{(v.get('query') or '')[:70]}…\": {r.get('before', {}).get('band')} {r.get('before', {}).get('best_score')} → {r.get('after', {}).get('band')} {r.get('after', {}).get('best_score')} ({r.get('outcome')}); top hits: {tops}")
lines += ["",
          "`selflearning_verify` is a **single-retrieval replay** of one logged query. In both runs the top hit after the replay was a stored **conversation** turn whose text is the ticket itself, not the promoted learning, "
          "and the overall quality score did not move within a curation pass (original run: 25%→25% and 39%→39%; this run: see above). So it is not evidence that the system learned; the independent check is the held-out probe below.", ""]
if probe:
    P = probe["summary"]
    lines += ["## Held-out paraphrase probe (fresh conversations, wording not in the 32 tickets)", "",
              f"`tests/heldout_probe.py` on commit `{P['code_commit']}`, namespace `{P['namespace']}`, live pipeline at that commit (no oracle: a docs answer was sent and saved as a docs-sourced learning; only an issue with no trustworthy doc passage was queued for a person, with nothing written to memory). "
              f"The probes are **paraphrases of issues the run had already learned**, so this checks reuse across wording and conversations, not unseen issues. {P['meko_calls']} Meko calls.", "",
              "| Probe | True issue | Route | Reused learning from | Score | Reply correct (rubric) |", "|---|---|---|---|---|---|"]
    for r in probe["rows"]:
        lines.append(f"| {r['probe']} | {r['issue']} | {r['route']} / {r['via']} | {r.get('reused_learning_ticket') or '-'} | {r.get('reuse_score') or '-'} | {r['reply_correct_by_rubric']} |")
    _q = sum(1 for r in probe["rows"] if r["via"] == "human-pending"); _k = sum(1 for r in probe["rows"] if r["via"] == "kb")
    _src = sorted({r["reused_learning_ticket"] for r in probe["rows"] if r["route"] == "reuse"})
    _orc = [t for t in _src if (res.get(t) or {}).get("via") == "human"]
    lines += ["", f"Result (verified from the evidence file): {P['reused']}/{P['probes']} paraphrases were answered by reusing a shared learning of this run (from a new conversation, not the original ticket's); "
              f"{P['reply_correct_by_rubric']}/{P['probes']} reply bodies pass the rubric; {_q}/{P['probes']} were queued for a human; {_k}/{P['probes']} answered from the docs. "
              f"The reused learnings ({', '.join(_src)}) are {'all ' if len(_orc) == len(_src) else ''}{len(_orc)} oracle-written (engineer notes), so those {len(_orc)} passing replies are oracle text; the one non-oracle passing reply is the docs answer. "
              "(Its field `reused_from_this_namespace` was computed like `reused` at that commit; fix round 3 makes the probe check the reused learning's namespace tag. The 3 reused memory ids belong to this run's T-114, T-102, T-105 learnings.)", ""]
O = old["summary"]["first_vs_repeat"]; OF, OR = O["first"], O["repeat"]; ON = old["summary"]["nevertwice"]
lines += ["## Original run 20261212-075246 — recomputed from run 20261212-075246 at 90c9c2f (not re-run)", "",
          "Same recorded JSON, re-derived with the code of this commit. Polling is reconstructed from the logged `conversation_get` events and that code's fixed 1.5 s sleeps (4 polls, 3 sleeps per escalation). "
          "Grades are recomputed with the rubric on the stored reply text.", "",
          fvr_table(old, "RECOMPUTED (original run)", this_run=False), "",
          f"With the sleeps and extra polls removed the original first→repeat drop is −{pct(OR['avg_meko_ms'], OF['avg_meko_ms'])} Meko time ({s(OF['avg_meko_ms'])} → {s(OR['avg_meko_ms'])}) and −{pct(OR['avg_steps_excl_extra_polls'], OF['avg_steps_excl_extra_polls'])} steps, not the −{pct(OR['avg_wall_ms'], OF['avg_wall_ms'])} / −{pct(OR['avg_steps'], OF['avg_steps'])} previously headlined. "
          f"The original \"31/32 first contact, 32/32 after re-open\" was a **fix-label match** (the grader compared the label read back from memory with the ground truth); "
          f"on reply content it is {ON['first_contact_correct']}/32 at first contact and {ON['correct']}/32 after re-open (the webhook-signature reply omitted the root cause and was reused twice). "
          "That label-match number is withdrawn from the headline copy.", ""]
open(os.path.join(ROOT, "evidence", "METRICS.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

t = build(new)
f, u = t["first"], t["reuse"]
J = [f"# Judge trace: {t['fix']} (run {new['run_id']}, memory {', '.join(t['memory_ids'])})", "",
     f"First: {f['id']} by `{f['agent']}` — {f['wall_ms']} ms end-to-end ({f['meko_ms']} ms in Meko calls, {f['handoff_sleep_ms']} ms hand-off polling sleep), "
     f"{f['steps']} steps ({f['meko_calls']} Meko calls incl. {f['extra_polls']} extra polls + 1 human hand-off), engineer = simulated oracle.",
     f"Reuse: {u['id']} by `{u['agent']}` (learned by `{u['reused_from']}` from {u['reused_learning_ticket']}) — {u['wall_ms']} ms end-to-end ({u['meko_ms']} ms in Meko calls), {u['steps']} steps ({u['meko_calls']} Meko calls), via {u['via']} (rerank {u['reuse_score']}). Reply graded correct by the rubric: {u['correct']}.", "",
     "Steps = Meko calls + human hand-offs (measured). Real LLM calls: 0 (extraction mode). Times are in UTC.", ""]
for st in t["stages"]:
    J += [f"## {st['stage']}", "", "| # | UTC timestamp | agent | Meko tool | ms | ids |", "|---|---|---|---|---|---|"]
    for e in st["events"]:
        ids = "; ".join(f"{k}={','.join(v if isinstance(v, list) else [v])[:160]}" for k, v in (e.get("ids") or {}).items())
        J.append(f"| {e['seq']} | {e['ts']} | {e.get('actor') or e.get('agent')} | {e['tool']} | {e['ms']} | {ids} |")
    J.append("")
J += ["## Replies", "", f"**{f['id']}** (first time): {f['answer']}", "", f"**{u['id']}** (reused by another agent): {u['answer']}", ""]
open(os.path.join(ROOT, "evidence", "JUDGE_TRACE.md"), "w", encoding="utf-8").write("\n".join(J))
print("wrote evidence/METRICS.md, evidence/JUDGE_TRACE.md from", os.path.relpath(NEW, ROOT), os.path.relpath(OLD, ROOT), PROBE and os.path.relpath(PROBE, ROOT))
