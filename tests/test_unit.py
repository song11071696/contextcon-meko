"""Unit tests: Meko is mocked, no network. Run: python -m unittest discover -s tests -v"""
import json, os, re, sys, unittest
from unittest import mock
os.environ.setdefault("NEVERTWICE_TOKENIZER", "approx")   # no tiktoken download: unit tests need no network
os.environ.setdefault("HANDOFF_SLEEPS", "0.01,0.01,0.01,0.01")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "app")); sys.path.insert(0, os.path.join(ROOT, "eval"))
import nevertwice as nt
from nevertwice import Desk, scrub, extractive_answer
from metrics import first_vs_repeat, relabel
from grader import grade, ORACLE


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


class TestIsolation(unittest.TestCase):
    def test_pipeline_source_never_reads_ground_truth(self):
        with open(os.path.join(ROOT, "app", "nevertwice.py")) as f:
            src = f.read()
        for bad in (r"ground_truth", r"rubric\.json", r"oracle_engineer", r"import grader", r"from grader", r"fixes\.json",
                    r"\[\"truth\"\]", r"get\(\"truth\"\)", r"\bt\[\"fix\"\]", r"\bt\.get\(\"fix\"\)"):
            self.assertIsNone(re.search(bad, src), bad)
        tickets = json.load(open(os.path.join(ROOT, "app", "data", "tickets.json")))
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

    def test_live_unknown_issue_saves_nothing_unverified(self):
        d = make_desk(kb_hits=[{"chunk_text": "Section: x\n\nunrelated", "rerank_score": 0.1}])
        out = d.handle({"id": "LIVE-1", "channel": "chat", "customer": "there", "text": "my cat ate the printer"}, "nevertwice:triage-chat")
        self.assertEqual(out["via"], "human-pending")
        self.assertNotIn("memory_add", [c[0] for c in d.m.calls])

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
        web = open(os.path.join(os.path.dirname(__file__), "..", "web", "app.js")).read()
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

    def test_extraction_mode_logs_an_estimate_and_zero_real_calls(self):
        with mock.patch.dict(os.environ, {"LLM_API_KEY": ""}):
            d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
            out = d.handle({"id": "T-1", "channel": "email", "customer": "A", "text": "Express webhook signature mismatch"}, "nevertwice:triage-email")
        tt = [a for t, a in d.m.calls if t == "track_token_usage"][0]
        self.assertEqual(out["real_llm_calls"], 0); self.assertEqual(tt["output_tokens"], 0); self.assertTrue(tt["name"].startswith("ESTIMATE"))


class TestCleanStart(unittest.TestCase):
    def test_tokenizer_works_offline(self):
        self.assertGreater(nt.ntok("hello world, labels print blank"), 3)

    def test_harness_has_until_done_and_portable_lock(self):
        with open(os.path.join(ROOT, "eval", "harness.py")) as f:
            src = f.read()
        self.assertIn("--until-done", src); self.assertIn("msvcrt", src)

    def test_integration_test_does_not_default_to_keyless(self):
        with open(os.path.join(ROOT, "tests", "integration_meko.py")) as f:
            src = f.read()
        self.assertNotIn('setdefault("ALLOW_KEYLESS"', src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
