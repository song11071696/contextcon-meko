"""Unit tests: Meko is mocked, no network. Run: python -m unittest discover -s tests -v"""
import json, os, re, sys, unittest
from unittest import mock
os.environ.setdefault("NEVERTWICE_TOKENIZER", "approx")   # no tiktoken download: unit tests need no network
os.environ.setdefault("HANDOFF_SLEEPS", "0.01,0.01,0.01,0.01")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "app")); sys.path.insert(0, os.path.join(ROOT, "eval"))
import nevertwice as nt
from nevertwice import Desk, scrub, extractive_answer
from metrics import first_vs_repeat, relabel, provenance
from grader import grade, grade_keyword_only, ORACLE


class FakeMeko:
    """Scripted stand-in for the Meko MCP client. Records calls; answers by tool name."""
    def __init__(self, log, memory_hits=None, kb_hits=None, shared_hits=None, handoff_after=1):
        self.log, self.calls = log, []
        self.memory_hits, self.kb_hits, self.shared_hits = memory_hits or [], kb_hits or [], shared_hits or []
        self.n = 0
        self.handoff_after, self.gets = handoff_after, 0   # conversation_get returns the hand-off from this poll on

    def _get(self):
        self.gets += 1
        return {"messages": [{"output": "Escalated", "reasoning": "nothing reusable"}]} if self.gets >= self.handoff_after else {"messages": []}

    def call(self, tool, **args):
        self.n += 1
        self.calls.append((tool, args))
        r = {"conversation_create": lambda: {"id": f"conv{self.n:04d}", "user_id": "11111111-2222-3333-4444-555555555555"},
             "context_search": lambda: {"results": {"memory": self.memory_hits, "knowledge_base": self.kb_hits, "conversation": {"hits": []}},
                                        "match_quality": "mid", "token_savings": {"tokens_saved": 100}},
             "knowledgebase_search": lambda: {"results": self.shared_hits},
             "conversation_add_message": lambda: {"id": f"msg{self.n}"},
             "conversation_get": self._get,
             "artifact_put": lambda: {"content_hash": "a" * 64},
             "artifact_get": lambda: {"content_base64": "aGVsbG8="},
             "memory_add": lambda: {"results": [{"id": f"mem{self.n}", "event": "ADD"}]},
             "memory_update": lambda: {"ok": True},
             "track_token_usage": lambda: {"ok": True},
             "memory_get_all": lambda: {"memories": [], "authors": [{"user_email": "someone@example.com"}]},
             "selflearning_status": lambda: {"quality": {"pct": 10}, "open_fixes": ["add_context"]},
             "memory_promote": lambda: {"inserted_ids": args.get("memory_ids", []), "updated_ids": []},
             "selflearning_query_log": lambda: {"rows": [{"log_id": "L1", "query": "q"}]},
             "selflearning_verify": lambda: {"before": {"band": "low"}, "after": {"band": "high"}, "outcome": "improved"},
             }[tool]()
        self.log(tool, args, r, 1)
        return r


def eng_for(issue):
    """Simulated engineer for unit tests (an oracle that knows the given issue)."""
    return lambda tid, text=None: {"note": ORACLE[issue]["engineer_note"], "fix_id": issue, "title": ORACLE[issue]["title"]}


def make_desk(ns=None, engineer=None, customer=None, **hits):
    d = Desk.__new__(Desk)
    d.rec = nt.Recorder(); d.dp = "dp-test"
    d.m = FakeMeko(d.rec, **hits)
    d.ns, d.engineer, d.customer = ns, engineer, customer
    d.reuse_counts, d.memories, d._llm = {}, {}, {"calls": 0, "usage": []}
    return d


FAKE_TOKEN = "mko_" + "tkn_" + "UNITTEST0000"  # built at runtime so no token-shaped literal is in the repo

WEBHOOK_CHUNK = ("Section: Parcelly API - Webhooks > Verifying signatures\n\nThe most common reason verification fails: the framework parses the JSON "
                 "body before the signature is computed. Fix: compute the HMAC over the raw request bytes. In Express use express.raw.")


class TestHelpers(unittest.TestCase):
    def test_scrub_removes_ids_emails_tokens(self):
        o = {"user_id": "abc", "x": "mail me at a.b@example.com", "t": "Bearer " + FAKE_TOKEN, "nested": [{"promoted_by_email": "z@z.io"}]}
        s = json.dumps(scrub(o, {"99999999-8888-7777-6666-555555555555"}))
        for bad in ("abc", "a.b@example.com", FAKE_TOKEN, "z@z.io"):
            self.assertNotIn(bad, s)

    def test_scrub_replaces_known_account_uuid_with_or_without_dashes(self):
        u = "11111111-2222-3333-4444-555555555555"
        s = scrub(f"path/{u}/x and {u.replace('-', '')}", {u})
        self.assertNotIn(u, s); self.assertNotIn(u.replace("-", ""), s)

    def test_extractive_answer_picks_fix_sentence(self):
        ans, section = extractive_answer("express webhook signature mismatch", WEBHOOK_CHUNK)
        self.assertIn("raw request bytes", ans)
        self.assertIn("Webhooks", section)

    def test_kb_learning_label_comes_from_doc_section_not_ground_truth(self):
        d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        out = d.handle({"id": "T-1", "channel": "email", "customer": "A", "text": "Express webhook signature mismatch"}, "nevertwice:triage-email")
        self.assertEqual(out["fix_used"], "kb:parcelly-api-webhooks-verifying-signatures")

    def test_first_vs_repeat_splits_wall_meko_sleep_and_polls(self):
        rs = [{"truth": "a", "wall_ms": 10000, "meko_ms": 5000, "handoff_sleep_ms": 4500, "handoff_polls": 4, "extra_polls": 3, "prompt_tokens": 100,
               "steps": 10, "human": True, "route": "escalate", "llm_calls": 0, "correct": True, "first_contact_correct": True},
              {"truth": "a", "wall_ms": 2000, "meko_ms": 1900, "prompt_tokens": 50, "steps": 4, "human": False, "route": "reuse", "llm_calls": 1,
               "correct": True, "first_contact_correct": True, "reuse_issue_match": True}]
        t = first_vs_repeat(rs)
        self.assertEqual(t["first"]["tickets"], 1); self.assertEqual(t["repeat"]["reused"], 1); self.assertEqual(t["repeat"]["avg_steps"], 4)
        self.assertEqual(t["first"]["avg_wall_excl_sleep_ms"], 5500); self.assertEqual(t["first"]["avg_other_ms"], 500)
        self.assertEqual(t["first"]["avg_steps_excl_extra_polls"], 7); self.assertEqual(t["repeat"]["reuse_issue_match"], 1)

    def test_relabel_old_run_reconstructs_polling_and_regrades_with_rubric(self):
        note = ORACLE["zebra-dpi"]["engineer_note"]
        base = {"wall_ms": 12000, "meko_ms": 7500, "prompt_tokens": 10, "kb_chunks": [{"rerank": 0.3, "source": "document"}],
                "naive_tokens": 100, "rag_tokens": 10, "rag_human": False, "undocumented": True, "truth": "zebra-dpi"}
        run = {"llm_mode": False, "events": [{"seq": i, "tool": "conversation_get"} for i in range(1, 5)], "results": [
            dict(base, id="A", route="escalate", via="human", human=True, meko_calls=13, llm_calls=0, steps=14, event_seq=[1, 13], answer="Hi, " + note, correct=True, fix_used="zebra-dpi"),
            dict(base, id="B", route="escalate", via="human", human=True, meko_calls=13, llm_calls=0, steps=14, event_seq=[20, 32], answer="Hi, " + note, correct=True, fix_used="zebra-dpi"),
            dict(base, id="C", route="reuse", via="memory", human=False, meko_calls=4, llm_calls=1, steps=5, event_seq=[40, 43], wall_ms=4000, meko_ms=3990,
                 answer="Hi, we've seen this. Reboot it.", correct=True, fix_used="zebra-dpi")]}
        r = relabel(run)
        self.assertEqual([x["steps"] for x in r["results"]], [14, 14, 4])        # LLM call no longer counted as a step
        self.assertEqual(r["results"][0]["handoff_sleep_ms"], 4500); self.assertEqual(r["results"][0]["extra_polls"], 3)
        self.assertEqual(r["results"][0]["other_ms"], 0)
        self.assertTrue(r["results"][2]["label_match_correct"]); self.assertFalse(r["results"][2]["correct"])   # label ok, body wrong
        self.assertEqual(r["summary"]["real_llm_calls"], 0)
        self.assertEqual([x["id"] for x in r["summary"]["repeat_escalations"]], ["B"])
        self.assertEqual(relabel(r)["results"][2]["steps"], 4)                    # idempotent


class TestGrader(unittest.TestCase):
    def test_every_oracle_note_passes_its_own_rubric(self):
        for iss, o in ORACLE.items():
            self.assertTrue(grade(iss, o["engineer_note"]), iss)

    def test_matching_fix_label_but_wrong_reply_body_fails(self):
        # regression for audit H3: the old grader returned fix_used == truth, so this reply counted as correct
        out = {"route": "reuse", "fix_used": "zebra-dpi", "truth": "zebra-dpi", "answer": "Hi, we've seen this before. Please reinstall the printer driver."}
        self.assertEqual(out["fix_used"], out["truth"])
        self.assertFalse(grade(out["truth"], out["answer"]))

    def test_partial_answer_missing_root_cause_fails(self):
        self.assertFalse(grade("webhook-raw-body", "In Express use express.raw({type: 'application/json'}) on the webhook route."))
        self.assertTrue(grade("webhook-raw-body", "Your framework parses the JSON first; compute the HMAC over the raw request bytes."))

    def test_eu_webhook_answer_from_us_docs_fails(self):
        self.assertFalse(grade("eu-webhook-ips", "Webhooks are sent from the IP ranges listed at /ips (US region). Allowlist them."))

    # fix round 3 (audit MEDIUM-2): the keyword rubric must not count negated keywords
    def test_negated_zebra_reply_fails(self):
        r = "This is not a 203 dpi problem and label_dpi has no effect."
        self.assertTrue(grade_keyword_only("zebra-dpi", r))   # the fix-round-2 grader passed it
        self.assertFalse(grade("zebra-dpi", r))

    def test_negated_ioss_reply_fails(self):
        r = "IOSS is irrelevant for these parcels, and VAT is not the cause."
        self.assertTrue(grade_keyword_only("eu-ioss", r))
        self.assertFalse(grade("eu-ioss", r))

    def test_self_contradicting_reply_fails(self):
        ok = "Our labels are rendered at 203 dpi; pass label_dpi=300 with the request."
        self.assertTrue(grade("zebra-dpi", ok))
        self.assertFalse(grade("zebra-dpi", ok + " Note that label_dpi has no effect on this."))
        self.assertFalse(grade("eu-ioss", "Pass your IOSS number so buyers are not asked for VAT at the door. IOSS has nothing to do with it."))

    def test_causal_negation_in_a_correct_reply_still_passes(self):
        self.assertTrue(grade("rates-dim-weight", "The carrier billed dimensional weight because no dimensions were sent. Send length, width and height."))
        self.assertTrue(grade("po-box", "UPS and FedEx do not deliver to P.O. boxes; ship with USPS or use a street address."))


class TestIsolation(unittest.TestCase):
    def test_pipeline_source_never_reads_ground_truth(self):
        with open(os.path.join(ROOT, "app", "nevertwice.py"), encoding="utf-8") as f:
            src = f.read()
        for bad in (r"ground_truth", r"rubric\.json", r"oracle_engineer", r"import grader", r"from grader", r"fixes\.json",
                    r"\[\"truth\"\]", r"get\(\"truth\"\)", r"\bt\[\"fix\"\]", r"\bt\.get\(\"fix\"\)"):
            self.assertIsNone(re.search(bad, src), bad)
        with open(os.path.join(ROOT, "app", "data", "tickets.json"), encoding="utf-8") as f:
            tickets = json.load(f)
        self.assertTrue(all(set(t) <= {"id", "day", "channel", "customer", "text", "synthetic"} for t in tickets))

    def test_label_on_ticket_cannot_change_the_pipeline(self):
        kb = [{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}]
        t = {"id": "T-1", "channel": "email", "customer": "A", "text": "Express webhook signature mismatch"}
        a = make_desk(kb_hits=kb).handle(dict(t), "nevertwice:triage-email")
        b = make_desk(kb_hits=kb).handle(dict(t, fix="zebra-dpi", truth="zebra-dpi"), "nevertwice:triage-email")
        for k in ("route", "via", "answer", "fix_used", "steps"):
            self.assertEqual(a[k], b[k], k)
        self.assertNotIn("truth", b)


class TestRouting(unittest.TestCase):
    T = {"id": "T-1", "channel": "email", "customer": "Acme", "text": "Express webhook signature mismatch"}

    def test_documented_issue_is_answered_from_kb_and_saved(self):
        d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        out = d.handle(dict(self.T), "nevertwice:triage-email")
        self.assertEqual((out["route"], out["via"]), ("escalate", "kb"))
        self.assertNotIn("correct", out); self.assertGreater(out["prompt_tokens"], 0)   # the pipeline does not grade itself
        tools = [c[0] for c in d.m.calls]
        for needed in ("context_search", "conversation_get", "artifact_put", "memory_add", "track_token_usage"):
            self.assertIn(needed, tools)
        meta = json.loads([a for t, a in d.m.calls if t == "memory_add"][0]["metadata"])
        self.assertEqual(meta["kind"], "resolution")

    def test_memory_hit_is_reused_without_tier2(self):
        mem = [{"id": "m1", "memory": "[fix:webhook-raw-body] RESOLVED - x. Symptom: SECRET OTHER CUSTOMER TEXT Resolution: use raw bytes",
                "raw_similarity_score": 0.8, "metadata": {"kind": "resolution", "fix_id": "webhook-raw-body", "artifact_hash": "b" * 64}, "agent_id": "nevertwice:solver"}]
        d = make_desk(memory_hits=mem)
        out = d.handle(dict(self.T), "nevertwice:triage-chat")
        self.assertEqual(out["route"], "reuse"); self.assertEqual(out["reused_memory_id"], "m1")
        self.assertNotIn("SECRET OTHER CUSTOMER TEXT", out["answer"])  # never echo another customer's ticket
        self.assertNotIn("memory_add", [c[0] for c in d.m.calls])
        self.assertIn("artifact_get", [c[0] for c in d.m.calls])
        # measured steps = Meko calls + human hand-offs; modelled LLM calls are kept apart and no real LLM call is made
        self.assertEqual(out["steps"], out["meko_calls"]); self.assertEqual(out["modelled_llm_calls"], 1)
        if not os.environ.get("LLM_API_KEY"):
            self.assertEqual(out["real_llm_calls"], 0)

    def test_weak_memory_is_not_reused(self):
        mem = [{"id": "m1", "memory": "[fix:po-box] x", "raw_similarity_score": 0.4, "metadata": {"kind": "resolution", "fix_id": "po-box"}}]
        d = make_desk(memory_hits=mem, kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        self.assertEqual(d.handle(dict(self.T), "nevertwice:triage-email")["route"], "escalate")

    def test_shared_knowledge_hit_is_reused(self):
        shared = [{"chunk_text": "[fix:zebra-dpi] [artifact:" + "c" * 64 + "] RESOLVED. Resolution: pass label_dpi=300", "rerank_score": 0.99,
                   "metadata_filters": {"source": "memory", "memory_id": "m9", "agent_id": "nevertwice:solver"}}]
        d = make_desk(shared_hits=shared)
        t = {"id": "T-2", "channel": "chat", "customer": "B", "text": "zebra 300 dpi blank labels"}
        out = d.handle(t, "nevertwice:triage-chat")
        self.assertEqual((out["route"], out["via"], out["fix_used"]), ("reuse", "shared", "zebra-dpi"))

    def test_undocumented_issue_goes_to_human_once_and_is_saved(self):
        d = make_desk(engineer=eng_for("zebra-dpi"), kb_hits=[{"chunk_text": "Section: x\n\nunrelated", "rerank_score": 0.1}])
        t = {"id": "T-3", "channel": "email", "customer": "C", "text": "blank labels"}
        out = d.handle(t, "nevertwice:triage-email")
        self.assertTrue(out["human"]); self.assertEqual(out["via"], "human"); self.assertEqual(len(out["memory_ids"]), 1)
        self.assertEqual(out["fix_used"], "zebra-dpi")   # the (simulated) engineer labels the fix

    def test_live_no_trustworthy_doc_passage_writes_nothing(self):
        d = make_desk(kb_hits=[{"chunk_text": "Section: x\n\nunrelated", "rerank_score": 0.1}])
        out = d.handle({"id": "LIVE-1", "channel": "chat", "customer": "there", "text": "my cat ate the printer"}, "nevertwice:triage-chat")
        self.assertEqual(out["via"], "human-pending")
        self.assertNotIn("memory_add", [c[0] for c in d.m.calls])

    def test_live_docs_answer_is_saved_unverified_and_not_promoted(self):
        # audit MEDIUM-4: live mode (no engineer, no customer) saves docs answers; they must be tagged and kept out of promotion
        d = make_desk(ns="run-x", kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        out = d.handle(dict(self.T, id="LIVE-2"), "nevertwice:triage-chat")
        self.assertEqual(out["via"], "kb"); self.assertTrue(out["learning_unverified"])
        madd = [a for t, a in d.m.calls if t == "memory_add"][0]
        self.assertIn("[unverified]", madd["text"]); self.assertIs(json.loads(madd["metadata"])["verified"], False)
        mid = out["memory_ids"][0]
        d.reuse_counts[mid] = 3                        # even a reused unverified learning is not promoted
        rep = d.curate("live")
        self.assertEqual(rep["promoted_detail"], []); self.assertEqual(rep["skipped_unverified"], 1)
        self.assertNotIn("memory_promote", [c[0] for c in d.m.calls])
        self.assertFalse(hasattr(d, "confirm_learning"))   # confirmation is not implemented (no confirm path)

    def test_fresh_desk_still_treats_live_doc_learning_as_unverified_and_unpromotable(self):
        # live HTTP creates a new Desk per request: a fresh instance must not lose the unverified status
        a = make_desk(ns="run-x", kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        a.handle(dict(self.T, id="LIVE-3"), "nevertwice:triage-chat")
        madd = [x for tool, x in a.m.calls if tool == "memory_add"][0]
        mid = "mem-live"                                    # the id the server would return for that learning
        mem = [{"id": mid, "memory": madd["text"], "raw_similarity_score": 0.9, "metadata": json.loads(madd["metadata"]), "agent_id": "nevertwice:solver"}]
        b = make_desk(ns="run-x", memory_hits=mem)          # new instance, empty local state, same server-side learning
        out = b.handle(dict(self.T, id="LIVE-4"), "nevertwice:triage-chat")
        self.assertEqual(out["route"], "reuse"); self.assertTrue(out["reused_unverified"])
        self.assertEqual(b.memories, {})
        rep = b.curate("live, fresh desk")
        self.assertEqual(rep["promoted_detail"], [])
        self.assertNotIn("memory_promote", [c[0] for c in b.m.calls])
        self.assertNotIn("memory_update", [c[0] for c in b.m.calls])

    def test_harness_docs_answer_is_not_tagged_unverified(self):
        d = make_desk(engineer=eng_for("webhook-raw-body"), kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        out = d.handle(dict(self.T), "nevertwice:triage-email")
        madd = [a for t, a in d.m.calls if t == "memory_add"][0]
        self.assertNotIn("[unverified]", madd["text"]); self.assertNotIn("verified", json.loads(madd["metadata"]))
        self.assertNotIn("learning_unverified", out)

    def test_reuse_of_unverified_learning_is_flagged_and_reports_its_namespace(self):
        mem = [{"id": "m1", "memory": "[ns:run-x] [unverified] [fix:kb:x] RESOLVED - x. Symptom: s Resolution: use raw bytes",
                "raw_similarity_score": 0.9, "metadata": {"kind": "resolution", "fix_id": "kb:x", "ns": "run-x", "verified": False}}]
        out = make_desk(ns="run-x", memory_hits=mem).handle(dict(self.T), "nevertwice:triage-chat")
        self.assertEqual(out["route"], "reuse"); self.assertTrue(out["reused_unverified"]); self.assertEqual(out["reused_ns"], "run-x")
        self.assertNotIn("[unverified]", out["answer"])

    def test_wrong_answer_is_reopened_and_corrected(self):
        customer = lambda tid, answer: grade("eu-webhook-ips", answer)   # simulated customer (oracle)
        d = make_desk(engineer=eng_for("eu-webhook-ips"), customer=customer,
                      kb_hits=[{"chunk_text": "Section: Webhooks > Source IPs\n\nWebhooks are sent from the IP ranges listed at /ips (US region).", "rerank_score": 0.9}])
        t = {"id": "T-4", "channel": "email", "customer": "D", "text": "EU region webhooks blocked by firewall"}
        out = d.handle(t, "nevertwice:triage-email")
        self.assertTrue(out.get("reopened")); self.assertIs(out["customer_accepted_first"], False)
        self.assertFalse(grade("eu-webhook-ips", out["first_answer"])); self.assertTrue(grade("eu-webhook-ips", out["answer"]))
        self.assertIn("memory_update", [c[0] for c in d.m.calls])

    def test_foreign_namespace_learning_is_not_reused(self):
        mem = [{"id": "old", "memory": "[fix:zebra-dpi] RESOLVED Resolution: pass label_dpi=300", "raw_similarity_score": 0.95,
                "metadata": {"kind": "resolution", "fix_id": "zebra-dpi"}}]
        shared = [{"chunk_text": "[fix:zebra-dpi] RESOLVED. Resolution: pass label_dpi=300", "rerank_score": 0.99,
                   "metadata_filters": {"source": "memory", "memory_id": "old2"}}]
        d = make_desk(ns="run-new", engineer=eng_for("zebra-dpi"), memory_hits=mem, shared_hits=shared,
                      kb_hits=[{"chunk_text": "Section: x\n\nunrelated", "rerank_score": 0.1}])
        out = d.handle({"id": "T-5", "channel": "chat", "customer": "E", "text": "zebra 300 dpi blank labels"}, "nevertwice:triage-chat")
        self.assertEqual(out["route"], "escalate"); self.assertEqual(len(out["foreign_ns_candidates"]), 2)
        mt = [a for t, a in d.m.calls if t == "memory_add"][0]
        self.assertIn("[ns:run-new]", mt["text"]); self.assertEqual(json.loads(mt["metadata"])["ns"], "run-new")
        mem2 = [{"id": "new", "memory": mt["text"], "raw_similarity_score": 0.9, "metadata": json.loads(mt["metadata"])}]
        out2 = make_desk(ns="run-new", memory_hits=mem2).handle({"id": "T-6", "channel": "chat", "customer": "F", "text": "zebra blank"}, "nevertwice:triage-chat")
        self.assertEqual((out2["route"], out2["reused_learning_ticket"]), ("reuse", "T-5"))

    def test_handoff_polling_is_counted_and_attributed(self):
        d = make_desk(engineer=eng_for("zebra-dpi"), kb_hits=[{"chunk_text": "Section: x\n\nunrelated", "rerank_score": 0.1}])
        d.m.handoff_after = 3   # Meko makes the hand-off turn readable on the 3rd conversation_get
        out = d.handle({"id": "T-7", "channel": "email", "customer": "G", "text": "blank labels"}, "nevertwice:triage-email")
        self.assertEqual(out["handoff_polls"], 3); self.assertEqual(out["extra_polls"], 2); self.assertEqual(out["handoff_turns"], 1)
        self.assertEqual(out["handoff_sleep_ms"], 20); self.assertEqual(out["handoff_read"], "deferred")
        self.assertEqual(out["steps_excl_extra_polls"], out["steps"] - 2)
        self.assertEqual(out["wall_ms"], out["meko_ms"] + out["handoff_sleep_ms"] + out["other_ms"])

    def test_recorded_events_are_scrubbed(self):
        d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        d.handle(dict(self.T), "nevertwice:triage-email")
        blob = json.dumps(d.rec.events)
        self.assertNotIn("11111111-2222-3333-4444-555555555555", blob)

    def test_curator_skips_log_rows_from_before_this_run(self):
        import datetime
        d = make_desk()
        rows = [{"log_id": "OLD", "query": "q-old", "searched_at": "2026-12-12T07:55:37.508581+00:00"},
                {"log_id": "NEW", "query": "q-new", "searched_at": "2026-12-12T13:40:00+00:00"}]
        d.m.call = (lambda orig: (lambda tool, **a: {"rows": rows} if tool == "selflearning_query_log" else orig(tool, **a)))(d.m.call)
        rep = d.curate("day 1", since=datetime.datetime(2026, 12, 12, 13, 32))
        self.assertEqual(rep["low_searches_this_run"], 1); self.assertEqual([v["query"] for v in rep["verified"]], ["q-new"])

    def test_curator_date_filter_is_fail_closed(self):
        import datetime
        d = make_desk()
        rows = [{"log_id": "BAD", "query": "q-unparseable", "searched_at": "yesterday-ish"},
                {"log_id": "NEW", "query": "q-new", "searched_at": "2026-12-12T13:40:00Z"}]
        d.m.call = (lambda orig: (lambda tool, **a: {"rows": rows} if tool == "selflearning_query_log" else orig(tool, **a)))(d.m.call)
        rep = d.curate("day 1", since=datetime.datetime(2026, 12, 12, 13, 32))
        self.assertEqual([v["query"] for v in rep["verified"]], ["q-new"])   # unparseable timestamp is skipped, not replayed

    def test_curator_promotes_verified_and_replays(self):
        d = make_desk()
        d.memories = {"m1": {"fix": "zebra-dpi", "source": "human", "ticket": "T-1"}, "m2": {"fix": "po-box", "source": "kb", "ticket": "T-2"}}
        rep = d.curate("day 1")
        self.assertEqual([p["memory_id"] for p in rep["promoted_detail"]], ["m1"])  # kb learning not yet reused -> not promoted
        self.assertEqual(rep["verified"][0]["result"]["outcome"], "improved")
        self.assertNotIn("someone@example.com", json.dumps(rep))


class TestServer(unittest.TestCase):
    def test_health_never_exposes_key(self):
        import importlib, io
        os.environ["MEKO_API_KEY"] = FAKE_TOKEN
        server = importlib.import_module("server")
        self.assertNotIn(FAKE_TOKEN, json.dumps({"live": server.live_enabled()}))
        with open(os.path.join(os.path.dirname(__file__), "..", "web", "app.js"), encoding="utf-8") as f:
            web = f.read()
        self.assertNotIn("MEKO_API_KEY", web); self.assertNotIn("Authorization", web)
        del os.environ["MEKO_API_KEY"]


class FakeResp:
    def __init__(self, j): self._j = j
    def raise_for_status(self): pass
    def json(self): return self._j


class TestLLMUsage(unittest.TestCase):
    """H2: real provider usage (gen[1]) reaches track_token_usage. Mock provider only, no network, no paid call."""
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"LLM_API_KEY": "unit-test-fake-provider", "LLM_BASE_URL": "http://mock.invalid/v1"})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def fake_post(self, url, **kw):
        self.assertTrue(url.startswith("http://mock.invalid/v1/"))
        return FakeResp({"choices": [{"message": {"content": "Compute the HMAC over the raw request bytes; your framework parses the body first."}}],
                         "usage": {"prompt_tokens": 321, "completion_tokens": 45, "total_tokens": 366}})

    def test_kb_answer_passes_provider_usage_to_track_token_usage(self):
        d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        with mock.patch("requests.post", side_effect=self.fake_post):
            out = d.handle({"id": "T-1", "channel": "email", "customer": "A", "text": "Express webhook signature mismatch"}, "nevertwice:triage-email")
        tt = [a for t, a in d.m.calls if t == "track_token_usage"]
        self.assertEqual(len(tt), 1)
        self.assertEqual((tt[0]["input_tokens"], tt[0]["output_tokens"], tt[0]["total_tokens"]), (321, 45, 366))
        self.assertIn("provider-reported", tt[0]["name"])
        self.assertEqual(out["real_llm_calls"], 1); self.assertEqual(out["real_llm_usage"][0]["total_tokens"], 366)
        self.assertEqual(out["handoff_read"], "blocking")   # LLM mode reads the hand-off before the prompt

    def test_reuse_reply_logs_provider_usage(self):
        mem = [{"id": "m1", "memory": "[fix:x] RESOLVED Resolution: use raw bytes", "raw_similarity_score": 0.9,
                "metadata": {"kind": "resolution", "fix_id": "x"}}]
        d = make_desk(memory_hits=mem)
        with mock.patch("requests.post", side_effect=self.fake_post):
            out = d.handle({"id": "T-2", "channel": "chat", "customer": "B", "text": "webhook signature fails"}, "nevertwice:triage-chat")
        tt = [a for t, a in d.m.calls if t == "track_token_usage"]
        self.assertEqual(out["route"], "reuse"); self.assertEqual(out["real_llm_calls"], 1)
        self.assertEqual(tt[0]["output_tokens"], 45)

    def test_llm_call_without_provider_usage_is_not_labelled_no_model_called(self):
        no_usage = lambda url, **kw: FakeResp({"choices": [{"message": {"content": "Compute the HMAC over the raw request bytes; the body is parsed first."}}]})
        d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        with mock.patch("requests.post", side_effect=no_usage):
            out = d.handle({"id": "T-1", "channel": "email", "customer": "A", "text": "Express webhook signature mismatch"}, "nevertwice:triage-email")
        tt = [a for t, a in d.m.calls if t == "track_token_usage"][0]
        self.assertEqual(out["real_llm_calls"], 1)
        self.assertIn("LLM call made", tt["name"]); self.assertNotIn("no model called", tt["name"])

    def test_extraction_mode_logs_an_estimate_and_zero_real_calls(self):
        with mock.patch.dict(os.environ, {"LLM_API_KEY": ""}):
            d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
            out = d.handle({"id": "T-1", "channel": "email", "customer": "A", "text": "Express webhook signature mismatch"}, "nevertwice:triage-email")
        tt = [a for t, a in d.m.calls if t == "track_token_usage"][0]
        self.assertEqual(out["real_llm_calls"], 0); self.assertEqual(tt["output_tokens"], 0); self.assertTrue(tt["name"].startswith("ESTIMATE"))


class TestProvenance(unittest.TestCase):
    def test_provenance_splits_oracle_text_from_automated_replies(self):
        note = ORACLE["zebra-dpi"]["engineer_note"]
        rs = [{"id": "A", "truth": "zebra-dpi", "route": "escalate", "via": "human", "answer": "Hi, " + note, "first_contact_correct": True, "correct": True},
              {"id": "B", "truth": "webhook-raw-body", "route": "escalate", "via": "kb", "answer": "x", "first_answer": "x", "reopened": True,
               "corrected_memories": ["mB"], "first_contact_correct": False, "correct": True},
              {"id": "C", "truth": "zebra-dpi", "route": "reuse", "via": "shared", "reused_learning_ticket": "A", "reused_memory_id": "mA",
               "answer": "Hi, we've seen this before. " + note, "first_contact_correct": True, "correct": True},
              {"id": "D", "truth": "webhook-raw-body", "route": "reuse", "via": "memory", "reused_learning_ticket": "B", "reused_memory_id": "mB",
               "answer": "y", "first_contact_correct": True, "correct": True},
              {"id": "E", "truth": "po-box", "route": "escalate", "via": "kb", "answer": "z", "first_contact_correct": True, "correct": True},
              {"id": "F", "truth": "po-box", "route": "reuse", "via": "memory", "reused_learning_ticket": "E", "reused_memory_id": "mE",
               "answer": "z", "first_contact_correct": True, "correct": True}]
        p = provenance(rs)
        self.assertEqual(p["first_reply"]["oracle_note"]["n"], 1)
        self.assertEqual((p["first_reply"]["reuse_oracle_learning"]["oracle_written"], p["first_reply"]["reuse_oracle_learning"]["oracle_corrected"]), (1, 1))
        self.assertEqual(p["first_reply"]["reuse_docs_learning"]["n"], 1); self.assertEqual(p["first_reply"]["docs_extraction"]["n"], 2)
        self.assertEqual(p["first_contact"]["not_oracle_text"], {"n": 3, "correct": 2})
        self.assertEqual(p["after_reopen"]["oracle_text"]["n"], 4)   # A, C, D (corrected learning) + B re-opened
        self.assertTrue(p["reliable"])


class TestCleanStart(unittest.TestCase):
    def test_tokenizer_works_offline(self):
        self.assertGreater(nt.ntok("hello world, labels print blank"), 3)

    def test_harness_has_until_done_and_portable_lock(self):
        with open(os.path.join(ROOT, "eval", "harness.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("--until-done", src); self.assertIn("msvcrt", src)

    def test_meko_client_fails_clearly_without_a_key(self):
        from meko import Meko, MekoError
        with mock.patch.dict(os.environ, {"MEKO_API_KEY": "", "ALLOW_KEYLESS": ""}):
            with self.assertRaises(MekoError) as cm:
                Meko(api_key="").call("conversation_create", title="x")
        self.assertIn("MEKO_API_KEY is not set", str(cm.exception))

    def test_heldout_probe_namespace_count_checks_the_namespace(self):
        with open(os.path.join(ROOT, "tests", "heldout_probe.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn('r.get("reused_ns") == ns', src)

    def test_integration_test_does_not_default_to_keyless(self):
        with open(os.path.join(ROOT, "tests", "integration_meko.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn('setdefault("ALLOW_KEYLESS"', src)


class TestUnverifiedReuse(unittest.TestCase):
    """Fix round 4, audit M1/L1/L2: reuse of an unverified (live doc-sourced) learning is never called verified."""
    T = {"id": "LIVE-9", "channel": "chat", "customer": "there", "text": "Express webhook signature mismatch"}
    VERIFIED_WORD = re.compile(r"\bverified\b", re.I)   # matches "verified" / "Verified", not "unverified"

    def _reuse(self, mem_text, md):
        mem = [{"id": "m1", "memory": mem_text, "raw_similarity_score": 0.9, "metadata": dict({"kind": "resolution", "fix_id": "kb:x"}, **md),
                "agent_id": "nevertwice:solver"}]
        d = make_desk(memory_hits=mem)
        seen = []
        d.gen = lambda system, user: seen.append((system, user)) or None   # capture the prompt; extraction mode (no model)
        out = d.handle(dict(self.T), "nevertwice:triage-chat")
        add = [a for t, a in d.m.calls if t == "conversation_add_message"][0]
        return out, seen[0], add

    def test_unverified_reuse_prompt_plan_trace_and_metadata_say_unverified(self):
        out, (system, user), add = self._reuse("[unverified] [fix:kb:x] [ticket:LIVE-2] RESOLVED - x. Symptom: s Resolution: use raw bytes",
                                               {"verified": False, "ticket": "LIVE-2"})
        self.assertEqual(out["route"], "reuse"); self.assertTrue(out["reused_unverified"])
        trace = json.dumps(add["plan"]) + " " + add["reasoning"]
        for text in (system, user, trace):
            self.assertIsNone(self.VERIFIED_WORD.search(text), text)          # no "verified resolution" phrasing anywhere
            self.assertIn("unverified", text.lower())
        self.assertIn("Unverified docs-sourced resolution:", user)
        self.assertIn("unverified docs-sourced resolution", add["plan"][1])
        self.assertIs(json.loads(add["metadata"])["unverified"], True)
        self.assertEqual(system, nt.SYSTEM_REUSE_UNVERIFIED)

    def test_verified_reuse_keeps_verified_wording(self):
        out, (system, user), add = self._reuse("[fix:kb:x] [ticket:T-101] RESOLVED - x. Symptom: s Resolution: use raw bytes", {"ticket": "T-101"})
        self.assertFalse(out["reused_unverified"])
        self.assertEqual(system, nt.SYSTEM_REUSE); self.assertIn("Verified resolution:", user)
        self.assertTrue(add["plan"][1].startswith("Reuse verified resolution kb:x"))
        self.assertNotIn("unverified", json.loads(add["metadata"]))

    def test_untagged_learning_from_a_non_harness_ticket_is_treated_as_unverified(self):
        # L1: e.g. the PROBE-6 docs learning saved at fabef5c before tagging existed (read-side only, no Meko writes)
        out, (system, _), add = self._reuse("[ns:run-x] [fix:kb:x] [ticket:PROBE-6] RESOLVED - x. Symptom: s Resolution: use raw bytes",
                                            {"ticket": "PROBE-6", "ns": "run-x"})
        self.assertTrue(out["reused_unverified"]); self.assertEqual(system, nt.SYSTEM_REUSE_UNVERIFIED)
        self.assertTrue(nt.learning_is_unverified({"kind": "resolution"}, "[fix:x] RESOLVED"))          # no ticket at all
        self.assertFalse(nt.learning_is_unverified({"kind": "resolution", "ticket": "T-7"}, ""))       # harness ticket
        self.assertFalse(nt.learning_is_unverified({"ticket": "LIVE-1", "verified": True}, ""))        # explicit verified key wins
        self.assertTrue(nt.learning_is_unverified(None, "[fix:x] [ticket:LIVE-1] RESOLVED"))           # shared chunk from a live ticket
        self.assertFalse(nt.learning_is_unverified(None, "[fix:x] [ticket:T-1] RESOLVED"))             # shared chunk from the harness

    def test_unverified_shared_chunk_reuse_is_flagged(self):
        shared = [{"chunk_text": "[fix:kb:x] [ticket:LIVE-1] RESOLVED. Resolution: use raw bytes", "rerank_score": 0.99,
                   "metadata_filters": {"source": "memory", "memory_id": "m9", "agent_id": "nevertwice:solver"}}]
        d = make_desk(shared_hits=shared)
        out = d.handle(dict(self.T), "nevertwice:triage-chat")
        add = [a for t, a in d.m.calls if t == "conversation_add_message"][0]
        self.assertTrue(out["reused_unverified"]); self.assertIs(json.loads(add["metadata"])["unverified"], True)

    def test_handoff_plan_step_is_labelled_deferred_in_extraction_mode(self):
        d = make_desk(engineer=eng_for("zebra-dpi"), kb_hits=[{"chunk_text": "Section: x\n\nunrelated", "rerank_score": 0.1}])
        d.handle({"id": "T-8", "channel": "email", "customer": "H", "text": "blank labels"}, "nevertwice:triage-email")
        plans = [a["plan"] for t, a in d.m.calls if t == "conversation_add_message" and "Read triage hand-off" in json.dumps(a.get("plan"))]
        self.assertEqual(plans[0][0], "Read triage hand-off conversation (deferred, trace only)")


class TestServerUnverifiedFlags(unittest.TestCase):
    """L2: /api/ask returns learning_unverified / reused_unverified (fake Desk, local socket only, no Meko)."""
    def _ask(self, out):
        import importlib, threading, urllib.request
        server = importlib.import_module("server")
        class FakeDesk:
            def __init__(self, dp, ns=None): self.rec = nt.Recorder()
            def handle(self, t, agent): return dict(out, id=t["id"])
        env = {"MEKO_API_KEY": FAKE_TOKEN, "MEKO_DATAPACK_ID": "dp-test", "NEVERTWICE_NS": "run-x"}
        with mock.patch.dict(os.environ, env), mock.patch.object(nt, "Desk", FakeDesk):
            httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
            th = threading.Thread(target=httpd.serve_forever, daemon=True); th.start()
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}/api/ask", data=json.dumps({"text": "webhook signature fails on express"}).encode(),
                                             headers={"Content-Type": "application/json"}, method="POST")
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                body = opener.open(req, timeout=10).read().decode()
            finally:
                httpd.shutdown(); httpd.server_close()
        self.assertNotIn(FAKE_TOKEN, body)
        return json.loads(body)

    def test_ask_response_carries_extraction_flag(self):
        j = self._ask({"route": "escalate", "via": "kb", "answer": "a", "learning_unverified": True})
        self.assertIs(j["learning_unverified"], True); self.assertIsNone(j["reused_unverified"])

    def test_ask_response_carries_reuse_flag(self):
        j = self._ask({"route": "reuse", "via": "memory", "answer": "a", "reused_unverified": True})
        self.assertIs(j["reused_unverified"], True); self.assertIsNone(j["learning_unverified"])


class TestLiveBadgeJS(unittest.TestCase):
    """L2: the Live ask panel shows an 'unverified' badge for both flags. Runs tests/live_badge_test.js under node when node is installed."""
    def test_node_live_badge_function(self):
        import shutil, subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed; the static checks in test_app_js_wires_badge_into_live_panel_only still run")
        r = subprocess.run([node, os.path.join(ROOT, "tests", "live_badge_test.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn("6 checks ok", r.stdout)

    def test_app_js_wires_badge_into_live_panel_only(self):
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("j.learning_unverified", src); self.assertIn("j.reused_unverified", src)
        calls = [m.start() for m in re.finditer(r"(?<!function )liveBadges\(j\)", src)]
        self.assertEqual(len(calls), 2)                                   # both in the one Live ask render line
        live = src.index('$("#ask-out").innerHTML = `<div class="stage">')
        self.assertTrue(all(live < c < src.index("\n", live) for c in calls))


class TestPythonCompat(unittest.TestCase):
    """M2: every tracked .py compiles; no nested same-quote f-strings (Python 3.12-only syntax; CLEAN_START says 3.10+)."""
    def _py_files(self):
        out = []
        for d in ("app", "eval", "scripts", "tests"):
            for fn in sorted(os.listdir(os.path.join(ROOT, d))):
                if fn.endswith(".py"):
                    out.append(os.path.join(ROOT, d, fn))
        return out

    def test_all_py_files_py_compile(self):
        import py_compile, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            for i, p in enumerate(self._py_files()):
                py_compile.compile(p, cfile=os.path.join(tmp, f"{i}.pyc"), doraise=True)

    def test_no_nested_same_quote_fstrings(self):
        pat = re.compile(r"""\bf"[^"\n]*\{[^}"\n]*\["|\bf'[^'\n]*\{[^}'\n]*\['""")
        bad = []
        for p in self._py_files():
            with open(p, encoding="utf-8") as f:
                for n, line in enumerate(f, 1):
                    if pat.search(line):
                        bad.append(f"{os.path.relpath(p, ROOT)}:{n}")
        self.assertEqual(bad, [])

    def test_compiles_under_python_3_10_and_3_11_when_installed(self):
        import shutil, subprocess
        found = 0
        for v in ("3.10", "3.11"):
            exe = shutil.which("python" + v)
            if not exe and shutil.which("uv"):
                r = subprocess.run(["uv", "python", "find", "--no-python-downloads", v], capture_output=True, text=True)
                exe = r.stdout.strip() if r.returncode == 0 and v in r.stdout else None
            if not exe:
                continue
            found += 1
            code = "import ast,sys\nfor p in sys.argv[1:]: ast.parse(open(p,encoding='utf-8').read(), p)"
            r = subprocess.run([exe, "-c", code, *self._py_files()], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, f"python{v}: {r.stderr}")
        if not found:
            self.skipTest("no python3.10/3.11 interpreter installed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
