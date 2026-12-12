"""Unit tests: Meko is mocked, no network. Run: python -m unittest discover -s tests -v"""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import nevertwice as nt
from nevertwice import Desk, scrub, extractive_answer, first_vs_repeat


class FakeMeko:
    """Scripted stand-in for the Meko MCP client. Records calls; answers by tool name."""
    def __init__(self, log, memory_hits=None, kb_hits=None, shared_hits=None):
        self.log, self.calls = log, []
        self.memory_hits, self.kb_hits, self.shared_hits = memory_hits or [], kb_hits or [], shared_hits or []
        self.n = 0

    def call(self, tool, **args):
        self.n += 1
        self.calls.append((tool, args))
        r = {"conversation_create": lambda: {"id": f"conv{self.n:04d}", "user_id": "11111111-2222-3333-4444-555555555555"},
             "context_search": lambda: {"results": {"memory": self.memory_hits, "knowledge_base": self.kb_hits, "conversation": {"hits": []}},
                                        "match_quality": "mid", "token_savings": {"tokens_saved": 100}},
             "knowledgebase_search": lambda: {"results": self.shared_hits},
             "conversation_add_message": lambda: {"id": f"msg{self.n}"},
             "conversation_get": lambda: {"messages": [{"output": "Escalated", "reasoning": "nothing reusable"}]},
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


def make_desk(**hits):
    d = Desk.__new__(Desk)
    d.rec = nt.Recorder(); d.dp = "dp-test"
    d.m = FakeMeko(d.rec, **hits)
    d.fixes = json.load(open(os.path.join(nt.DATA, "fixes.json")))
    d.history, d.kb_full, d.reuse_counts, d.memories = [], "docs", {}, {}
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

    def test_guess_fix_prefers_most_specific(self):
        d = make_desk()
        self.assertEqual(d.guess_fix("Live: 20 requests per second. Sandbox: 5 requests. Honour Retry-After or use /v2/batches."), "ratelimit-429")
        self.assertIsNone(d.guess_fix("nothing relevant here"))

    def test_first_vs_repeat(self):
        rs = [{"truth": "a", "wall_ms": 10, "meko_ms": 5, "prompt_tokens": 100, "steps": 10, "human": True, "route": "escalate", "llm_calls": 0, "correct": True},
              {"truth": "a", "wall_ms": 2, "meko_ms": 1, "prompt_tokens": 50, "steps": 4, "human": False, "route": "reuse", "llm_calls": 1, "correct": True}]
        t = first_vs_repeat(rs)
        self.assertEqual(t["first"]["tickets"], 1); self.assertEqual(t["repeat"]["reused"], 1); self.assertEqual(t["repeat"]["avg_steps"], 4)

    def test_relabel_splits_measured_and_modelled(self):
        base = {"wall_ms": 1, "meko_ms": 1, "prompt_tokens": 10, "correct": True, "kb_chunks": [{"rerank": 0.3, "source": "document"}],
                "naive_tokens": 100, "rag_tokens": 10, "rag_human": False, "undocumented": False}
        run = {"llm_mode": False, "results": [
            dict(base, id="A", truth="f", route="escalate", via="human", human=True, meko_calls=13, llm_calls=0, steps=14),
            dict(base, id="B", truth="f", route="escalate", via="human", human=True, meko_calls=13, llm_calls=0, steps=14),
            dict(base, id="C", truth="f", route="reuse", via="memory", human=False, meko_calls=4, llm_calls=1, steps=5)]}
        r = nt.relabel(run)
        self.assertEqual([x["steps"] for x in r["results"]], [14, 14, 4])        # LLM call no longer counted as a step
        self.assertEqual(r["results"][2]["steps_incl_modelled_llm"], 5)
        self.assertEqual(r["summary"]["real_llm_calls"], 0); self.assertEqual(r["summary"]["nevertwice"]["llm_calls"], 1)
        self.assertEqual([x["id"] for x in r["summary"]["repeat_escalations"]], ["B"])
        self.assertEqual(r["summary"]["repeat_escalations"][0]["first_seen"], "A")
        self.assertEqual(nt.relabel(r)["results"][2]["steps"], 4)                 # idempotent


class TestRouting(unittest.TestCase):
    T = {"id": "T-1", "channel": "email", "customer": "Acme", "fix": "webhook-raw-body", "text": "Express webhook signature mismatch"}

    def test_documented_issue_is_answered_from_kb_and_saved(self):
        d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        out = d.handle(dict(self.T), "nevertwice:triage-email")
        self.assertEqual((out["route"], out["via"]), ("escalate", "kb"))
        self.assertTrue(out["correct"]); self.assertGreater(out["prompt_tokens"], 0)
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
        self.assertEqual(out["route"], "reuse"); self.assertTrue(out["correct"])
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
        t = {"id": "T-2", "channel": "chat", "customer": "B", "fix": "zebra-dpi", "text": "zebra 300 dpi blank labels"}
        out = d.handle(t, "nevertwice:triage-chat")
        self.assertEqual((out["route"], out["via"], out["fix_used"]), ("reuse", "shared", "zebra-dpi"))

    def test_undocumented_issue_goes_to_human_once_and_is_saved(self):
        d = make_desk(kb_hits=[{"chunk_text": "Section: x\n\nunrelated", "rerank_score": 0.1}])
        t = {"id": "T-3", "channel": "email", "customer": "C", "fix": "zebra-dpi", "text": "blank labels"}
        out = d.handle(t, "nevertwice:triage-email")
        self.assertTrue(out["human"]); self.assertEqual(out["via"], "human"); self.assertEqual(len(out["memory_ids"]), 1)

    def test_live_unknown_issue_saves_nothing_unverified(self):
        d = make_desk(kb_hits=[{"chunk_text": "Section: x\n\nunrelated", "rerank_score": 0.1}])
        out = d.handle({"id": "LIVE-1", "channel": "chat", "customer": "there", "text": "my cat ate the printer"}, "nevertwice:triage-chat")
        self.assertEqual(out["via"], "human-pending")
        self.assertNotIn("memory_add", [c[0] for c in d.m.calls])

    def test_wrong_answer_is_reopened_and_corrected(self):
        d = make_desk(kb_hits=[{"chunk_text": "Section: Webhooks > Source IPs\n\nWebhooks are sent from the IP ranges listed at /ips (US region).", "rerank_score": 0.9}])
        t = {"id": "T-4", "channel": "email", "customer": "D", "fix": "eu-webhook-ips", "text": "EU region webhooks blocked by firewall"}
        out = d.handle(t, "nevertwice:triage-email")
        self.assertTrue(out.get("reopened")); self.assertTrue(out["correct"]); self.assertFalse(out["first_contact_correct"])
        self.assertIn("memory_update", [c[0] for c in d.m.calls])

    def test_recorded_events_are_scrubbed(self):
        d = make_desk(kb_hits=[{"chunk_text": WEBHOOK_CHUNK, "rerank_score": 0.97}])
        d.handle(dict(self.T), "nevertwice:triage-email")
        blob = json.dumps(d.rec.events)
        self.assertNotIn("11111111-2222-3333-4444-555555555555", blob)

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
