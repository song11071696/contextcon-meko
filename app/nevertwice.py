"""NeverTwice - a multi-agent support desk on one Meko datapack.

Agents (each a distinct Meko agent_id, all on ONE datapack):
  nevertwice:triage-email  Tier-1 bot for the email queue (day 1)
  nevertwice:triage-chat   Tier-1 bot for live chat (day 2) - a different agent that
                           starts with zero local state and relies on shared memory
  nevertwice:solver        Tier-2 agent: investigates escalations, writes learnings
  nevertwice:curator       Librarian: promotes verified learnings to shared knowledge,
                           runs Meko's self-learning loop (status -> verify)

Usage:
  python nevertwice.py setup            # create datapack + upload knowledge base
  python nevertwice.py run              # replay the ticket stream, write runs/<id>.json
  python nevertwice.py ask "question"   # one live ticket through the same pipeline
"""
import base64, datetime, hashlib, json, os, re, sys, time, glob
import tiktoken
from meko import Meko, MekoError, upload_kb_file

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
STATE_FILE = os.path.join(HERE, "state.json")
RUNS = os.path.join(HERE, "runs")
ENC = tiktoken.get_encoding("cl100k_base")

REUSE_MEMORY_MIN = float(os.environ.get("REUSE_MEMORY_MIN", "0.60"))   # mem0 raw cosine
REUSE_SHARED_MIN = float(os.environ.get("REUSE_SHARED_MIN", "0.80"))   # KB rerank score
KB_ANSWER_MIN = float(os.environ.get("KB_ANSWER_MIN", "0.50"))         # KB rerank score

SYSTEM = ("You are a Tier-2 support engineer for Parcelly, a shipping-label API. Answer the merchant's "
          "ticket using ONLY the context provided. Give the root cause and the exact fix in 2-4 sentences. "
          "If the context does not contain the answer, say so and escalate.")
SYSTEM_REUSE = ("You are a Parcelly support agent. A verified resolution for this issue is given. Adapt it into a "
                "short reply to the merchant's ticket (2-3 sentences). Do not add facts.")


def ntok(s):
    return len(ENC.encode(s or ""))


def load_state():
    return json.load(open(STATE_FILE)) if os.path.exists(STATE_FILE) else {}


def save_state(s):
    json.dump(s, open(STATE_FILE, "w"), indent=2)


SENSITIVE_KEYS = {"user_id", "user_email", "user_name", "datapack_owner_email_id", "datapack_owner_name", "promoted_by_email",
                  "promoted_by_name", "actor_id", "authors", "datapack_ysql_connection_string", "datapack_ysql_username", "source_uri"}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
TOKEN_RE = re.compile(r"(mko_tkn_[A-Za-z0-9_\-]+|Bearer\s+[A-Za-z0-9._\-]+)")


def scrub(obj, secrets=()):
    """Remove account identifiers, e-mails and anything token-like from a Meko response before it is logged."""
    if isinstance(obj, dict):
        return {k: ("<redacted>" if k in SENSITIVE_KEYS else scrub(v, secrets)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v, secrets) for v in obj]
    if isinstance(obj, str):
        s = TOKEN_RE.sub("<redacted-token>", EMAIL_RE.sub("<redacted-email>", obj))
        for sec in secrets:
            if sec:
                s = s.replace(sec, "<account>").replace(sec.replace("-", ""), "<account>")
        return s
    return obj


ID_KEYS = ("id", "conversation_id", "message_id", "content_hash", "test_prompt_id", "log_id", "document_id", "inserted_ids")


def collect_ids(obj, out, depth=0):
    if depth > 3:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ID_KEYS and isinstance(v, (str, list)) and v:
                out.setdefault(k, [])
                for x in (v if isinstance(v, list) else [v]):
                    if isinstance(x, str) and x not in out[k] and len(out[k]) < 5:
                        out[k].append(x)
            elif isinstance(v, (dict, list)):
                collect_ids(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:5]:
            collect_ids(v, out, depth + 1)


class Recorder:
    """Collects every Meko call as an event for the replay UI and metrics (scrubbed: no account ids, e-mails or tokens)."""
    def __init__(self):
        self.events = []
        self.ctx = {}
        self.secrets = set()

    def __call__(self, tool, args, result, ms):
        def learn(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k == "user_id" and isinstance(v, str) and len(v) >= 32:
                        self.secrets.add(v)
                    else:
                        learn(v)
            elif isinstance(o, list):
                for v in o:
                    learn(v)
        learn(result)
        clean = scrub(result, self.secrets)
        def short(v, n=400):
            s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
            return s if len(s) <= n else s[:n] + "..."
        a = {k: (short(scrub(v, self.secrets), 200) if k != "content_base64" else f"<{len(v)} b64 chars>") for k, v in args.items()}
        ids = {}
        collect_ids(clean, ids)
        now = time.time()
        self.events.append({"seq": len(self.events) + 1, "t": round(now, 3),
                            "ts": datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat(timespec="milliseconds"),
                            "tool": tool, "ms": ms, "agent": args.get("agent_id") or self.ctx.get("agent"),
                            "actor": self.ctx.get("agent"), "ticket": self.ctx.get("ticket"), "args": a, "ids": ids,
                            "result": short(clean, 1500)})


# ---------------------------------------------------------------- optional LLM
def llm(system, user):
    """OpenAI-compatible chat call if LLM_API_KEY is set; otherwise None (extractive mode)."""
    key = os.environ.get("LLM_API_KEY")
    if not key:
        return None
    import requests
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    r = requests.post(f"{base}/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=60,
                      json={"model": os.environ.get("LLM_MODEL", "gpt-4o-mini"), "temperature": 0,
                            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    r.raise_for_status()
    j = r.json()
    return j["choices"][0]["message"]["content"], j.get("usage", {})


STOP = set("the a an and or to of in on for is are was were be we our you your it this that with at by from as not no do does did can how what why when any have has had get got all".split())


def words(s):
    return {w for w in re.findall(r"[a-z0-9_.]+", s.lower()) if w not in STOP and len(w) > 2}


def extractive_answer(ticket, chunk):
    """No-LLM fallback: pick the sentences of the best chunk that best explain cause + fix."""
    body = chunk.split("\n", 2)[-1] if chunk.startswith("Section:") else chunk
    section = chunk.split("\n", 1)[0].replace("Section: ", "") if chunk.startswith("Section:") else "shared resolution"
    sents = re.split(r"(?<=[.!?])\s+", body.replace("\n", " "))
    tw = words(ticket)
    cues = ("fix", "cause", "use ", "must", "only", "allowlist", "upgrade", "send", "pass ", "set ", "within", "expire")
    scored = []
    for i, s in enumerate(sents):
        sc = len(words(s) & tw) + 2 * sum(c in s.lower() for c in cues)
        scored.append((sc, i, s.strip()))
    best = sorted(sorted(scored, reverse=True)[:3], key=lambda x: x[1])
    return " ".join(s for _, _, s in best if s), section


class Desk:
    def __init__(self, datapack_id, rec=None):
        self.rec = rec or Recorder()
        self.m = Meko(log=self.rec)
        self.dp = datapack_id
        self.fixes = json.load(open(os.path.join(DATA, "fixes.json")))
        self.history = []        # for the naive baseline: everything seen so far
        self.kb_full = "\n\n".join(open(p).read() for p in sorted(glob.glob(os.path.join(DATA, "kb", "*.md"))))
        self.reuse_counts = {}   # memory_id -> times reused
        self.memories = {}       # memory_id -> {fix, source, ticket, artifact}

    def call(self, agent, tool, **kw):
        self.rec.ctx["agent"] = agent
        kw.setdefault("datapack_id", self.dp)
        return self.m.call(tool, **kw)

    # ------------------------------------------------------------ triage
    def handle(self, t, triage_agent):
        t0 = time.time(); ev0 = len(self.rec.events)
        out = self._handle(t, triage_agent)
        out["wall_ms"] = int((time.time() - t0) * 1000)
        evs = self.rec.events[ev0:]
        out["meko_calls"] = len(evs)
        out["meko_ms"] = sum(e["ms"] for e in evs)
        out["event_seq"] = [evs[0]["seq"], evs[-1]["seq"]] if evs else None
        # MEASURED steps = Meko tool calls + human hand-offs (a human step is real work the timer does not capture).
        # LLM calls are kept apart: in extraction mode (no LLM_API_KEY) no model is called, so `llm_calls` is the
        # MODELLED number of calls the same pipeline would make in LLM mode, and `real_llm_calls` is 0.
        out["steps"] = out["measured_steps"] = len(evs) + (1 if out.get("human") else 0)
        out["modelled_llm_calls"] = out.get("llm_calls", 0)
        out["real_llm_calls"] = out.get("llm_calls", 0) if os.environ.get("LLM_API_KEY") else 0
        return out

    def _handle(self, t, triage_agent):
        self.rec.ctx["ticket"] = t["id"]
        out = {"id": t["id"], "day": t.get("day"), "channel": t.get("channel"), "customer": t.get("customer"),
               "text": t["text"], "truth": t.get("fix"), "agent": triage_agent}
        conv = self.call(triage_agent, "conversation_create", agent_id=triage_agent,
                         title=f"{t['id']} {t.get('customer','')}", metadata=json.dumps({"ticket": t["id"], "channel": t.get("channel")}))
        cid = conv["id"]
        out["conversation_id"] = cid
        cs = self.call(triage_agent, "context_search", query=t["text"], conversation_id=cid, agent_id=triage_agent, limit=3,
                       prompt=t["text"])
        res = cs.get("results", {}) or {}
        mem = [x for x in (res.get("memory") or []) if (x.get("metadata") or {}).get("kind") == "resolution"]
        kb = res.get("knowledge_base") or []
        out["meko_match_quality"] = cs.get("match_quality")
        out["meko_token_savings"] = cs.get("token_savings")
        out["kb_chunks"] = [{"text": k["chunk_text"], "rerank": k.get("rerank_score"), "source": (k.get("metadata_filters") or {}).get("source", "document")} for k in kb]
        best_mem = max(mem, key=lambda x: x.get("raw_similarity_score") or x.get("score") or 0, default=None)
        hit = None
        if best_mem and (best_mem.get("raw_similarity_score") or best_mem.get("score") or 0) >= REUSE_MEMORY_MIN:
            md = best_mem.get("metadata") or {}
            hit = {"via": "memory", "memory_id": best_mem["id"], "text": best_mem["memory"], "fix": md.get("fix_id"),
                   "score": round(best_mem.get("raw_similarity_score") or best_mem.get("score"), 3),
                   "artifact": md.get("artifact_hash"), "author": best_mem.get("agent_id")}
        if not hit:
            # promoted (team-shared) learnings live in the knowledge base with source=memory
            sk = self.call(triage_agent, "knowledgebase_search", query=t["text"], conversation_id=cid, agent_id=triage_agent, limit=3)
            for k in (sk.get("results") or []):
                mf = k.get("metadata_filters") or {}
                if mf.get("source") == "memory" and (k.get("rerank_score") or 0) >= REUSE_SHARED_MIN:
                    m = re.search(r"\[fix:([a-z0-9-]+)\]", k["chunk_text"])
                    a = re.search(r"\[artifact:([0-9a-f]{64})\]", k["chunk_text"])
                    hit = {"via": "shared", "memory_id": mf.get("memory_id"), "text": k["chunk_text"], "fix": m.group(1) if m else None,
                           "score": round(k.get("rerank_score"), 3), "artifact": a.group(1) if a else None, "author": mf.get("agent_id")}
                    break
            if not out["kb_chunks"]:
                out["kb_chunks"] = [{"text": k["chunk_text"], "rerank": k.get("rerank_score"), "source": (k.get("metadata_filters") or {}).get("source", "document")}
                                    for k in (sk.get("results") or []) if (k.get("metadata_filters") or {}).get("source") != "memory"]
        if hit:
            out.update(self.reuse(t, triage_agent, cid, hit))
        else:
            out.update(self.escalate(t, triage_agent, cid, out["kb_chunks"]))
        out["correct"] = self.check(out)
        out["first_contact_correct"] = out["correct"]
        if out["correct"] is False:
            out.update(self.reopen(t, triage_agent, cid, out))
            out["correct"] = self.check(out)
        self.history.append(f"Ticket {t['id']}: {t['text']}\nResolution: {out['answer']}")
        return out

    def check(self, out):
        if not out.get("truth"):
            return None
        if out.get("fix_used"):
            return out["fix_used"] == out["truth"]
        checks = self.fixes[out["truth"]]["check"]
        return any(c.lower() in out["answer"].lower() for c in checks)

    def reuse(self, t, agent, cid, hit):
        extra = {}
        if hit.get("artifact"):
            try:
                art = self.call(agent, "artifact_get", content_hash=hit["artifact"], conversation_id=cid, agent_id=agent)
                if art.get("content_base64"):
                    extra["artifact_bytes"] = len(base64.b64decode(art["content_base64"]))
            except MekoError as e:
                extra["artifact_error"] = str(e)[:200]
        resolution = re.sub(r"\[(fix|artifact|source|ticket):[^\]]*\]\s*", "", hit["text"]).strip()
        # never echo another customer's ticket text: keep only the resolution part of the learning
        if "Resolution:" in resolution:
            resolution = resolution.split("Resolution:", 1)[1].strip()
        prompt = f"{SYSTEM_REUSE}\n\nVerified resolution:\n{resolution}\n\nTicket:\n{t['text']}"
        gen = llm(SYSTEM_REUSE, prompt.split("\n\n", 1)[1])
        answer = gen[0] if gen else f"Hi {t.get('customer','there')}, we've seen this before. {resolution}"
        plan = ["Search shared context for this symptom", f"Reuse verified resolution {hit['fix']} ({hit['via']}, score {hit['score']})",
                "Reply without escalating to Tier-2"]
        msg = self.call(agent, "conversation_add_message", conversation_id=cid, agent_id=agent, input=t["text"], output=answer,
                        reasoning=f"A {hit['via']} learning written by {hit.get('author')} matches this symptom (score {hit['score']}); "
                                  f"reusing it avoids a second investigation.", plan=plan,
                        metadata=json.dumps({"route": "reuse", "fix_id": hit["fix"], "via": hit["via"]}))
        if hit["via"] == "memory" and hit.get("memory_id"):
            self.reuse_counts[hit["memory_id"]] = self.reuse_counts.get(hit["memory_id"], 0) + 1
        return {"route": "reuse", "via": hit["via"], "fix_used": hit["fix"], "reuse_score": hit["score"], "answer": answer,
                "prompt_tokens": ntok(prompt), "llm_calls": 1, "human": False, "reused_from": hit.get("author"),
                "message_id": (msg or {}).get("id") if isinstance(msg, dict) else None, **extra}

    def escalate(self, t, triage_agent, cid, kb_chunks):
        # triage leaves its reasoning on the conversation so the solver gets it (handoff with context)
        self.call(triage_agent, "conversation_add_message", conversation_id=cid, agent_id=triage_agent, input=t["text"],
                  output="Escalated to Tier-2 (nevertwice:solver).",
                  reasoning="No verified learning in memory or shared knowledge matches this symptom; needs investigation.",
                  plan=["Search memory, knowledge and past conversations", "Find no reusable resolution", "Hand off to Tier-2 with search results"],
                  metadata=json.dumps({"route": "escalate"}))
        solver = "nevertwice:solver"
        handoff, n_handoff = {}, 0
        for attempt in range(4):  # conversation turns are written in the background; wait briefly for the hand-off
            handoff = self.call(solver, "conversation_get", conversation_id=cid, agent_id=triage_agent, include_messages=True)
            n_handoff = len((handoff or {}).get("messages") or []) if isinstance(handoff, dict) else 0
            if n_handoff:
                break
            time.sleep(1.5)
        handoff_note = " ".join(f"Tier-1 said: {x.get('output')} Why: {x.get('reasoning')}" for x in (handoff or {}).get("messages") or [])
        docs = [k for k in kb_chunks if k["source"] == "document"]
        best = max(docs, key=lambda k: k.get("rerank") or 0, default=None)
        scid = self.call(solver, "conversation_create", agent_id=solver, title=f"Investigate {t['id']}",
                         metadata=json.dumps({"ticket": t["id"], "handoff_from": cid}))["id"]
        if best and (best.get("rerank") or 0) >= KB_ANSWER_MIN:
            ctx = "\n---\n".join(k["text"] for k in docs[:3])
            prompt = f"{SYSTEM}\n\nHand-off from Tier-1:\n{handoff_note}\n\nContext:\n{ctx}\n\nTicket:\n{t['text']}"
            gen = llm(SYSTEM, prompt.split("\n\n", 1)[1])
            if gen:
                body, section = gen[0], "LLM over KB"
            else:
                body, section = extractive_answer(t["text"], best["text"])
            answer = f"Hi {t.get('customer','there')}, {body} (Source: {section})"
            source, human, tokens, calls = "kb", False, ntok(prompt), 1
            reasoning = f"Knowledge-base passage '{section}' matches the symptom (rerank {best['rerank']:.2f}); answered from it."
        else:
            note = self.fixes.get(t.get("fix"), {}).get("engineer_note")
            if not note:
                # live ticket with no verified fix: hand to a human and save nothing unverified
                self.call(solver, "conversation_add_message", conversation_id=scid, agent_id=solver, input=t["text"],
                          output="Queued for a human engineer; no verified fix yet.",
                          reasoning=f"Best KB passage too weak ({(best or {}).get('rerank') or 0:.2f}); nothing unverified is saved to memory.",
                          plan=["Read hand-off", "Check knowledge base", "Queue for human engineer"], metadata=json.dumps({"route": "human-pending"}))
                return {"route": "escalate", "via": "human-pending", "fix_used": None,
                        "answer": "Thanks - this one needs a human engineer. We have queued it and will reply with a verified fix.",
                        "prompt_tokens": 0, "llm_calls": 0, "human": True, "memory_ids": [], "handoff_turns": n_handoff,
                        "solver_conversation": scid}
            answer = f"Hi {t.get('customer','there')}, {note}"
            source, human, tokens, calls, section = "human", True, 0, 0, "L3 engineer"
            reasoning = ("Best KB passage was too weak "
                         f"({(best or {}).get('rerank') or 0:.2f} < {KB_ANSWER_MIN}); the KB does not cover this. Escalated to a human "
                         "engineer once, and the verified fix is saved so no one has to solve it again.")
        fix = t.get("fix") if source == "human" else self.guess_fix(answer)
        report = (f"# Resolution report {t['id']}\n\nCustomer: {t.get('customer')}\nTicket: {t['text']}\n\n"
                  f"Source: {source}\nFix id: {fix}\n\n## Resolution\n{answer}\n\n## Reasoning\n{reasoning}\n").encode()
        art = self.call(solver, "artifact_put", filename=f"resolution-{t['id']}.md", content_base64=base64.b64encode(report).decode(),
                        content_type="text/markdown", conversation_id=scid, agent_id=solver)
        ahash = art.get("content_hash") or art.get("hash") or hashlib.sha256(report).hexdigest()
        clean = re.sub(r"^Hi [^,]+, ", "", answer)
        mtext = (f"[fix:{fix}] [source:{source}] [ticket:{t['id']}] [artifact:{ahash}] RESOLVED - "
                 f"{self.fixes.get(fix, {}).get('title', 'support issue')}. Symptom: {t['text']} Resolution: {clean}")
        madd = self.call(solver, "memory_add", text=mtext, conversation_id=scid, agent_id=solver,
                         metadata=json.dumps({"kind": "resolution", "fix_id": fix, "source": source, "ticket": t["id"], "artifact_hash": ahash}))
        mids = [r["id"] for r in (madd.get("results") or []) if r.get("id")]
        for mid in mids:
            self.memories[mid] = {"fix": fix, "source": source, "ticket": t["id"], "artifact": ahash}
        plan = ["Read triage hand-off conversation", "Pick best knowledge passage or escalate to human",
                "Save resolution as memory + artifact", "Reply to merchant"]
        msg = self.call(solver, "conversation_add_message", conversation_id=scid, agent_id=solver, input=t["text"], output=answer,
                        reasoning=reasoning, plan=plan, metadata=json.dumps({"route": source, "fix_id": fix, "handoff_turns": n_handoff}))
        self.call(solver, "track_token_usage", conversation_id=scid, name="Context assembled (prompt tokens, counted with cl100k)",
                  input_tokens=tokens, output_tokens=0, model=os.environ.get("LLM_MODEL") if os.environ.get("LLM_API_KEY") else "extractive-no-llm",
                  message_id=(msg or {}).get("id") if isinstance(msg, dict) else None)
        return {"route": "escalate", "via": source, "fix_used": fix if source == "human" else None, "answer": answer,
                "prompt_tokens": tokens, "llm_calls": calls, "human": human, "memory_ids": mids, "artifact": ahash,
                "handoff_turns": n_handoff, "solver_conversation": scid}

    def reopen(self, t, triage_agent, cid, out):
        """Customer says the answer did not work (simulated from ground truth). A human engineer resolves it once;
        a wrong KB-derived learning is corrected in place with memory_update, a false memory match gets a new memory."""
        solver = "nevertwice:solver"
        note = self.fixes[t["fix"]]["engineer_note"]
        answer = f"Hi {t.get('customer','there')}, sorry about that. {note}"
        self.call(triage_agent, "conversation_add_message", conversation_id=cid, agent_id=triage_agent,
                  input="Customer: that did not fix it.", output="Re-opened and escalated to a human engineer.",
                  reasoning=f"First answer (route {out['route']}/{out['via']}) did not resolve the ticket; a learning may be wrong or mismatched.",
                  plan=["Re-open the ticket", "Escalate to a human engineer", "Correct or add the learning"], metadata=json.dumps({"route": "reopen"}))
        mtext = (f"[fix:{t['fix']}] [source:human] [ticket:{t['id']}] RESOLVED - {self.fixes[t['fix']]['title']}. "
                 f"Symptom: {t['text']} Resolution: {note}")
        corrected, added = [], []
        if out["via"] == "kb" and out.get("memory_ids"):
            for mid in out["memory_ids"]:
                self.call(solver, "memory_update", memory_id=mid, text=mtext, conversation_id=out["solver_conversation"], agent_id=solver)
                self.memories[mid].update({"fix": t["fix"], "source": "human"}); corrected.append(mid)
        else:
            scid = out.get("solver_conversation") or self.call(solver, "conversation_create", agent_id=solver, title=f"Re-open {t['id']}")["id"]
            madd = self.call(solver, "memory_add", text=mtext, conversation_id=scid, agent_id=solver,
                             metadata=json.dumps({"kind": "resolution", "fix_id": t["fix"], "source": "human", "ticket": t["id"]}))
            for r in (madd.get("results") or []):
                if r.get("id"):
                    self.memories[r["id"]] = {"fix": t["fix"], "source": "human", "ticket": t["id"]}; added.append(r["id"])
        return {"reopened": True, "answer": answer, "fix_used": t["fix"], "human": True, "corrected_memories": corrected,
                "added_memories": added, "first_answer": out["answer"]}

    def engineering_digest(self):
        """A different agent namespace (an engineer's coding agent) reads what support learned - shared memory across teams."""
        agent = "claude_code:parcelly-api"
        self.rec.ctx["ticket"] = "engineering"
        cid = self.call(agent, "conversation_create", agent_id=agent, title="What did support learn about product bugs?")["id"]
        q = "Which product bugs or undocumented issues did support resolve with a human engineer, and what was the fix?"
        # promoted learnings are team knowledge: read them from the shared knowledge base
        cs = self.call(agent, "knowledgebase_search", query="source:human RESOLVED undocumented issue root cause fix", conversation_id=cid, agent_id=agent, limit=10)
        hits = [k["chunk_text"] for k in (cs.get("results") or []) if (k.get("metadata_filters") or {}).get("source") == "memory"
                and "[source:human]" in k["chunk_text"]]
        fixes = sorted({m.group(1) for h in hits for m in [re.search(r"\[fix:([a-z0-9-]+)\]", h)] if m})
        self.call(agent, "conversation_add_message", conversation_id=cid, agent_id=agent, input=q,
                  output="Support-verified issues: " + ", ".join(fixes), reasoning="Read promoted support learnings from the shared datapack.",
                  plan=["Search shared context", "List human-verified fixes", "File doc/bug follow-ups"])
        return {"agent": agent, "query": q, "conversation_id": cid, "fixes_found": fixes, "hits": len(hits)}

    def guess_fix(self, answer):
        a = answer.lower()
        scores = {fid: sum(c.lower() in a for c in f["check"]) for fid, f in self.fixes.items() if f["documented"]}
        best = max(scores, key=scores.get, default=None)
        return best if best and scores[best] > 0 else None

    # ------------------------------------------------------------ curator
    def curate(self, label):
        agent = "nevertwice:curator"
        self.rec.ctx["ticket"] = f"curator:{label}"
        cid = self.call(agent, "conversation_create", agent_id=agent, title=f"Curation {label}")["id"]
        report = {"label": label}
        allm = self.call(agent, "memory_get_all", conversation_id=cid, agent_id=agent)
        rows = allm.get("memories") or allm.get("results") or []
        report["memories_seen"] = len(rows)
        report["author_count"] = len(allm.get("authors") or [])
        report["memories_by_agent"] = {}
        for r in rows:
            a = r.get("agent_id") or "?"
            report["memories_by_agent"][a] = report["memories_by_agent"].get(a, 0) + 1
        status = self.call(agent, "selflearning_status", conversation_id=cid, last="7d")
        report["quality_before"] = status.get("quality")
        report["open_fixes"] = status.get("open_fixes")
        # promote: human-verified fixes, or any learning reused at least once
        promote = [mid for mid, info in self.memories.items()
                   if not info.get("promoted") and (info["source"] == "human" or self.reuse_counts.get(mid, 0) >= 1)]
        if promote:
            pr = self.call(agent, "memory_promote", conversation_id=cid, memory_ids=promote, agent_id="nevertwice:solver")
            for mid in pr.get("inserted_ids", []) + pr.get("updated_ids", []):
                self.memories[mid]["promoted"] = True
            report["promoted"] = pr
        # self-learning: replay weak searches that the new learnings should now answer
        log = self.call(agent, "selflearning_query_log", conversation_id=cid, band="low", last="7d")
        rows = log.get("rows") or log.get("results") or log.get("searches") or []
        report["low_searches"] = len(rows)
        verified = []
        for r in rows[:3]:
            lid = r.get("log_id") or r.get("id")
            if not lid:
                continue
            try:
                v = self.call(agent, "selflearning_verify", conversation_id=cid, log_id=lid)
                verified.append({"query": r.get("query") or r.get("label"), "result": v})
            except MekoError as e:
                verified.append({"query": r.get("query"), "error": str(e)[:200]})
        report["verified"] = verified
        self.call(agent, "conversation_add_message", conversation_id=cid, agent_id=agent,
                  input=f"Curation pass {label}", output=f"Promoted {len(promote)} learnings to shared knowledge; replayed {len(verified)} weak searches.",
                  reasoning="Human-verified or already-reused resolutions are safe to share with every agent and teammate on the datapack.",
                  plan=["List learnings with authors", "Read self-learning quality", "Promote verified learnings", "Replay weak searches"])
        status2 = self.call(agent, "selflearning_status", conversation_id=cid, last="7d")
        report["quality_after"] = status2.get("quality")
        report["promoted_detail"] = [{"memory_id": mid, **{k: v for k, v in self.memories[mid].items() if k != "artifact"}} for mid in promote]
        return scrub(report, self.rec.secrets)


# ---------------------------------------------------------------- baselines + metrics
def baselines(desk, t, out, history_before):
    naive_prompt = f"{SYSTEM}\n\nAll documentation:\n{desk.kb_full}\n\nAll previous tickets:\n" + "\n\n".join(history_before) + f"\n\nTicket:\n{t['text']}"
    docs = [k["text"] for k in out.get("kb_chunks", []) if k["source"] == "document"][:3]
    rag_prompt = f"{SYSTEM}\n\nContext:\n" + "\n---\n".join(docs) + f"\n\nTicket:\n{t['text']}"
    best = max([k.get("rerank") or 0 for k in out.get("kb_chunks", []) if k["source"] == "document"], default=0)
    undocumented = not desk.fixes[t["fix"]]["documented"]
    # stateless RAG has no memory: every ticket the docs cannot answer goes to a human, every time
    return {"naive_tokens": ntok(naive_prompt), "rag_tokens": ntok(rag_prompt), "rag_human": undocumented or best < KB_ANSWER_MIN}


def first_vs_repeat(results):
    seen, groups = set(), {"first": [], "repeat": []}
    for r in results:
        groups["repeat" if r["truth"] in seen else "first"].append(r); seen.add(r["truth"])
    table = {}
    for k, rs in groups.items():
        n = len(rs) or 1
        table[k] = {"tickets": len(rs),
                    "avg_wall_ms": round(sum(r["wall_ms"] for r in rs) / n), "avg_meko_ms": round(sum(r["meko_ms"] for r in rs) / n),
                    "avg_prompt_tokens": round(sum(r["prompt_tokens"] for r in rs) / n, 1),
                    "avg_steps": round(sum(r["steps"] for r in rs) / n, 2),
                    "avg_meko_calls": round(sum(r.get("meko_calls", 0) for r in rs) / n, 2),
                    "real_llm_calls": sum(r.get("real_llm_calls", 0) for r in rs),
                    "human_escalations": sum(1 for r in rs if r["human"]), "tier2_escalations": sum(1 for r in rs if r["route"] == "escalate"),
                    "reused": sum(1 for r in rs if r["route"] == "reuse"), "llm_calls": sum(r["llm_calls"] for r in rs),
                    "correct": sum(1 for r in rs if r["correct"])}
    return table


def repeat_escalations(results):
    """Repeats (fix already seen earlier in the run) that still went to Tier-2, with the scores the run recorded."""
    seen, out = {}, []
    for r in results:
        if r["truth"] in seen and r["route"] == "escalate":
            docs = [k.get("rerank") or 0 for k in r.get("kb_chunks", []) if k.get("source", "document") == "document"]
            out.append({"id": r["id"], "fix": r["truth"], "first_seen": seen[r["truth"]], "via": r.get("via"),
                        "best_doc_rerank": round(max(docs, default=0), 3)})
        seen.setdefault(r["truth"], r["id"])
    return out


# What each number is. MEASURED = observed in the recorded run; MODELLED = computed from the run, not executed.
METRIC_LABELS = {
    "measured": ["wall time (excl. human time)", "Meko calls", "steps = Meko calls + human hand-offs",
                 "Tier-2 escalations", "human hand-offs (routing decisions; the engineer is simulated)", "reuse count",
                 "accuracy vs synthetic ground truth"],
    "modelled": ["llm_calls = LLM calls the pipeline would make in LLM mode (real calls are real_llm_calls)",
                 "prompt_tokens = cl100k count of the prompt each approach would send (estimate, nothing was sent)",
                 "stateless RAG and naive baselines: not executed; tokens, calls and hand-offs derived by rule from the same tickets"],
}


def relabel(run):
    """Re-derive measured vs modelled metrics from a recorded run's own fields (no new Meko or LLM calls).
    Runs recorded before this split stored steps = Meko calls + modelled LLM calls + human hand-offs;
    that value is kept as steps_incl_modelled_llm and `steps` becomes the measured value."""
    llm_mode = bool(run.get("llm_mode"))
    for r in run["results"]:
        if "measured_steps" not in r:
            r["steps_incl_modelled_llm"] = r["steps"]
            r["steps"] = r["measured_steps"] = r["meko_calls"] + (1 if r.get("human") else 0)
            r["modelled_llm_calls"] = r.get("llm_calls", 0)
            r["real_llm_calls"] = r.get("llm_calls", 0) if llm_mode else 0
    run["summary"] = summarize(run["results"])
    run["summary"]["real_llm_calls"] = run["summary"]["nevertwice"]["real_llm_calls"]
    run["metric_labels"] = METRIC_LABELS
    return run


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
                        "correct": sum(1 for r in results if r["correct"]), "graded": sum(1 for r in results if r["correct"] is not None)},
        "stateless_rag": {"prompt_tokens": sum(0 if r["rag_human"] else r["rag_tokens"] for r in results), "llm_calls": sum(0 if r["rag_human"] else 1 for r in results),
                           "human_escalations": sum(r["rag_human"] for r in results)},
        "naive_full_context": {"prompt_tokens": S("naive_tokens"), "llm_calls": len(results), "human_escalations": naive_h},
        "first_vs_repeat": first_vs_repeat(results),
        "repeat_escalations": repeat_escalations(results),
        "meko_reported_tokens_saved": sum(((r.get("meko_token_savings") or {}).get("tokens_saved") or 0) for r in results),
    }


def cmd_setup(name):
    rec = Recorder(); m = Meko(log=rec)
    boot = m.call("conversation_create", title="nevertwice setup", agent_id="nevertwice:curator")
    dp = m.call("datapack_create", name=name, conversation_id=boot["id"])["datapack_id"]
    cid = m.call("conversation_create", title="nevertwice setup", agent_id="nevertwice:curator", datapack_id=dp)["id"]
    keys = []
    for p in sorted(glob.glob(os.path.join(DATA, "kb", "*.md"))):
        r = upload_kb_file(m, p, cid, dp, "nevertwice:curator"); keys.append(r.get("key"))
    for _ in range(30):
        st = [m.call("knowledgebase_document_status", document_key=k, conversation_id=cid, datapack_id=dp).get("document_status") for k in keys if k]
        if all(s == "COMPLETED" for s in st):
            break
        time.sleep(10)
    m.call("datapack_update", datapack_id=dp, conversation_id=cid,
           description="NeverTwice demo: Parcelly support desk. Triage, solver and curator agents share memory; verified fixes are promoted to team knowledge.")
    s = load_state(); s.update({"datapack_id": dp, "datapack_name": name, "kb_status": st}); save_state(s)
    print(json.dumps(s, indent=1))


def cmd_run(budget_s=95, fresh=False):
    """Resumable: processes tickets until the time budget is spent, checkpointing after each one."""
    import fcntl
    lock = open(os.path.join(HERE, ".run.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # never let two runs touch the same datapack at once
    except BlockingIOError:
        sys.exit("another run is in progress")
    s = load_state(); dp = s["datapack_id"]
    ck_path = os.path.join(HERE, "checkpoint.json")
    desk = Desk(dp)
    tickets = json.load(open(os.path.join(DATA, "tickets.json")))
    if os.path.exists(ck_path) and not fresh:
        ck = json.load(open(ck_path))
    else:
        ck = {"run_id": datetime.datetime.now().strftime("%Y%m%d-%H%M%S"), "results": [], "curation": [], "events": [],
              "memories": {}, "reuse_counts": {}, "history": [], "curated_days": []}
    desk.memories, desk.reuse_counts, desk.history = ck["memories"], ck["reuse_counts"], ck["history"]
    desk.rec.events = ck["events"]
    t0 = time.time()
    done = {r["id"] for r in ck["results"]}
    def save():
        ck["memories"], ck["reuse_counts"], ck["history"], ck["events"] = desk.memories, desk.reuse_counts, desk.history, desk.rec.events
        json.dump(ck, open(ck_path, "w"), ensure_ascii=False)
    for t in tickets:
        if t["id"] in done:
            continue
        if time.time() - t0 > budget_s:
            save(); print("budget spent; run again to continue", flush=True); return
        prev_days = {r["day"] for r in ck["results"]}
        for d in sorted(prev_days):
            if d < t["day"] and d not in ck["curated_days"]:
                ck["curation"].append(desk.curate(f"end of day {d}")); ck["curated_days"].append(d); save()
        agent = "nevertwice:triage-email" if t["channel"] == "email" else "nevertwice:triage-chat"
        hist = list(desk.history)
        out = desk.handle(t, agent)
        out.update(baselines(desk, t, out, hist))
        out["undocumented"] = not desk.fixes[t["fix"]]["documented"]
        ck["results"].append(out); save()
        print(f"{t['id']} {out['route']:<8} via={out['via']:<7} fix={out.get('fix_used') or '-':<18} correct={out['correct']} "
              f"tok={out['prompt_tokens']} naive={out['naive_tokens']} rag={out['rag_tokens']}", flush=True)
    last_day = max(r["day"] for r in ck["results"])
    if last_day not in ck["curated_days"]:
        if time.time() - t0 > budget_s:
            save(); print("budget spent before final curation; run again", flush=True); return
        ck["curation"].append(desk.curate(f"end of day {last_day}")); ck["curated_days"].append(last_day); save()
    if "engineering" not in ck:
        ck["engineering"] = desk.engineering_digest(); save()
    results = ck["results"]
    summary = summarize(results)
    summary["real_llm_calls"] = summary["nevertwice"]["real_llm_calls"]
    calls = {}
    for e in desk.rec.events:
        calls[e["tool"]] = calls.get(e["tool"], 0) + 1
    run = {"run_id": ck["run_id"], "datapack_id": dp, "datapack_name": s.get("datapack_name"), "thresholds":
           {"REUSE_MEMORY_MIN": REUSE_MEMORY_MIN, "REUSE_SHARED_MIN": REUSE_SHARED_MIN, "KB_ANSWER_MIN": KB_ANSWER_MIN},
           "llm_mode": bool(os.environ.get("LLM_API_KEY")), "summary": summary, "meko_calls": calls, "results": results,
           "curation": ck["curation"], "engineering": ck.get("engineering"), "events": desk.rec.events, "metric_labels": METRIC_LABELS}
    os.makedirs(RUNS, exist_ok=True)
    path = os.path.join(RUNS, f"run-{ck['run_id']}.json")
    json.dump(run, open(path, "w"), indent=1, ensure_ascii=False)
    json.dump(run, open(os.path.join(RUNS, "latest.json"), "w"), indent=1, ensure_ascii=False)
    os.rename(ck_path, ck_path + ".done")
    print(json.dumps(summary, indent=1)); print("meko calls", calls); print("wrote", path)


def cmd_ask(text, channel="chat"):
    s = load_state(); desk = Desk(s["datapack_id"])
    t = {"id": "LIVE-" + datetime.datetime.now().strftime("%H%M%S"), "channel": channel, "customer": "there", "text": text}
    agent = "nevertwice:triage-" + channel
    out = desk.handle(t, agent)
    out["events"] = desk.rec.events
    print(json.dumps(out, indent=1, ensure_ascii=False)[:4000])
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "setup":
        cmd_setup(sys.argv[2] if len(sys.argv) > 2 else f"nevertwice-{datetime.datetime.now():%Y%m%d%H%M}")
    elif cmd == "run":
        cmd_run(fresh="--fresh" in sys.argv)
    elif cmd == "ask":
        cmd_ask(" ".join(sys.argv[2:]))
