"""NeverTwice - a multi-agent support desk on one Meko datapack.

Agents (each a distinct Meko agent_id, all on ONE datapack):
  nevertwice:triage-email  Tier-1 bot for the email queue (day 1)
  nevertwice:triage-chat   Tier-1 bot for live chat (day 2) - a different agent that
                           starts with zero local state and relies on shared memory
  nevertwice:solver        Tier-2 agent: investigates escalations, writes learnings
  nevertwice:curator       Librarian: promotes verified learnings to shared knowledge,
                           runs Meko's self-learning loop (status -> verify)

This module is the PIPELINE only. It never reads ground truth: tickets reach it as
{id, day, channel, customer, text}; the human engineer and the re-opening customer are callbacks
supplied by whoever runs it (the evaluation harness in eval/harness.py plugs in a labelled ORACLE).

Usage:
  python app/nevertwice.py setup NAME     # create datapack + upload knowledge base
  python eval/harness.py run --fresh --until-done   # replay the 32 synthetic tickets (harness), write app/runs/<id>.json
  python app/nevertwice.py ask "question" # one live ticket through the same pipeline (no oracle; needs MEKO_API_KEY)
"""
import base64, datetime, hashlib, json, os, re, sys, time, glob
from meko import Meko, MekoError, upload_kb_file

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
STATE_FILE = os.path.join(HERE, "state.json")
RUNS = os.path.join(HERE, "runs")
# Prompt-size ESTIMATES use tiktoken cl100k_base. tiktoken downloads that encoding (~1.7 MB) on first use and caches it
# (TIKTOKEN_CACHE_DIR). Offline, or with NEVERTWICE_TOKENIZER=approx (unit tests), a regex approximation is used instead.
_ENC = None
TOKENIZER = "cl100k_base"

REUSE_MEMORY_MIN = float(os.environ.get("REUSE_MEMORY_MIN", "0.60"))   # mem0 raw cosine
REUSE_SHARED_MIN = float(os.environ.get("REUSE_SHARED_MIN", "0.80"))   # KB rerank score
KB_ANSWER_MIN = float(os.environ.get("KB_ANSWER_MIN", "0.50"))         # KB rerank score

SYSTEM = ("You are a Tier-2 support engineer for Parcelly, a shipping-label API. Answer the merchant's "
          "ticket using ONLY the context provided. Give the root cause and the exact fix in 2-4 sentences. "
          "If the context does not contain the answer, say so and escalate.")
SYSTEM_REUSE = ("You are a Parcelly support agent. A verified resolution for this issue is given. Adapt it into a "
                "short reply to the merchant's ticket (2-3 sentences). Do not add facts.")
# reuse of a live doc-sourced learning that nobody confirmed: never described to the model (or in the trace) as verified
SYSTEM_REUSE_UNVERIFIED = ("You are a Parcelly support agent. An unverified docs-sourced resolution for this issue is given "
                           "(extracted from the documentation by an earlier automated reply; no engineer has confirmed it). "
                           "Adapt it into a short reply to the merchant's ticket (2-3 sentences). Do not add facts.")


def learning_is_unverified(metadata=None, text=""):
    """A learning is unverified when it says so ([unverified] tag / verified=false), or when it has no verified key and
    does not come from a harness ticket (T-...), e.g. a live or probe learning saved before tagging existed (audit L1).
    Read-side only: nothing is written back to Meko."""
    md, text = metadata or {}, text or ""
    if md.get("verified") is False or "[unverified]" in text:
        return True
    if md.get("verified") is True:
        return False
    tag = re.search(r"\[ticket:([^\]]+)\]", text)
    ticket = md.get("ticket") or (tag.group(1) if tag else None)
    if ticket is None and not md:      # promoted (shared) chunk without a ticket tag: promotion never takes unverified learnings
        return False
    return not str(ticket or "").startswith("T-")


def ntok(s):
    global _ENC, TOKENIZER
    if _ENC is None and os.environ.get("NEVERTWICE_TOKENIZER") != "approx" and TOKENIZER == "cl100k_base":
        try:
            import tiktoken
            _ENC = tiktoken.get_encoding("cl100k_base")
        except Exception:
            TOKENIZER = "approx"
    if _ENC is None:
        TOKENIZER = "approx"
        return len(re.findall(r"\w+|[^\w\s]", s or ""))
    return len(_ENC.encode(s or ""))


def load_state():
    return json.load(open(STATE_FILE, encoding="utf-8")) if os.path.exists(STATE_FILE) else {}


def require_state(*keys):
    """app/state.json with the given keys, or exit with a message saying which command creates it."""
    s = load_state()
    missing = [k for k in keys if not s.get(k)]
    if missing:
        sys.exit(f"app/state.json is missing {', '.join(missing)}: run `python app/nevertwice.py setup NAME` "
                 f"(datapack_id) and then `python eval/harness.py run --fresh --until-done` (namespace) first")
    return s


def save_state(s):
    json.dump(s, open(STATE_FILE, "w", encoding="utf-8"), indent=2)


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
    """OpenAI-compatible chat call if LLM_API_KEY is set; otherwise None (extractive mode).
    Returns (content, usage): usage is the provider's own token report (prompt/completion/total) and callers keep it."""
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


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:48] or "unknown"


def usage_tokens(u):
    """Provider usage dict -> (input, output, total); None if the provider reported nothing."""
    if not u:
        return None
    i = u.get("prompt_tokens", u.get("input_tokens"))
    o = u.get("completion_tokens", u.get("output_tokens"))
    t = u.get("total_tokens", (i or 0) + (o or 0) if i is not None or o is not None else None)
    return (i, o, t) if (i is not None or o is not None) else None


# Hand-off read: Tier-1's turn is written by Meko in the background (it became readable ~4.5-5.4 s after
# conversation_add_message in run 20261212-075246). Fix round 2: in extraction mode the solver does its own work
# first and reads the hand-off afterwards; it then polls with a short back-off instead of fixed 1.5 s sleeps.
# In extraction mode the hand-off text is only appended to the solver's reasoning trace: it does NOT affect the reply
# (the reply is extracted before the hand-off is read). In LLM mode the hand-off goes into the prompt, so it is read first.
HANDOFF_SLEEPS = tuple(float(x) for x in os.environ.get("HANDOFF_SLEEPS", "0.5,1.0,1.5,2.0").split(","))


class Desk:
    """The support pipeline. Ground truth never enters it.

    ns        learnings namespace: every learning this desk writes is tagged [ns:<ns>] (text + metadata) and, when ns is
              set, only learnings with the same tag are reused. Lets a fresh run share a datapack with an older run's
              learnings without reusing them.
    engineer  callable(ticket_id, text) -> {"note", "fix_id", "title"} or None. The human engineer. In the harness this is
              a SIMULATED ORACLE that knows the synthetic ticket's true issue; live, None (ticket is queued for a person).
    customer  callable(ticket_id, answer) -> True/False/None. Whether the merchant accepts the reply. In the harness a
              SIMULATED ORACLE backed by the grading rubric; live, None (no re-open simulation).

    Live mode (engineer=None): a docs-extracted answer IS saved as a learning, tagged [unverified] (text) and
    verified=false (metadata) and the curator never promotes it (confirmation of live doc-sourced learnings is not implemented; they stay unverified and are never promoted). Only when no trustworthy
    doc passage exists (best rerank < KB_ANSWER_MIN) is the ticket queued for a person with nothing written to memory.
    """
    TICKET_FIELDS = ("id", "day", "channel", "customer", "text")

    def __init__(self, datapack_id, rec=None, ns=None, engineer=None, customer=None):
        self.rec = rec or Recorder()
        self.m = Meko(log=self.rec)
        self.dp = datapack_id
        self.ns, self.engineer, self.customer = ns, engineer, customer
        self.reuse_counts = {}   # memory_id -> times reused
        self.memories = {}       # memory_id -> {fix, source, ticket, artifact}
        self._llm = {"calls": 0, "usage": []}

    def call(self, agent, tool, **kw):
        self.rec.ctx["agent"] = agent
        kw.setdefault("datapack_id", self.dp)
        return self.m.call(tool, **kw)

    def gen(self, system, user):
        """Real LLM call (LLM mode only). Keeps the provider's usage (gen[1]) for track_token_usage."""
        g = llm(system, user)
        if g:
            self._llm["calls"] += 1
            self._llm["usage"].append(g[1] or {})
        return g

    def ns_ok(self, md=None, text=""):
        if not self.ns:
            return True
        return (md or {}).get("ns") == self.ns or f"[ns:{self.ns}]" in (text or "")

    # ------------------------------------------------------------ triage
    def handle(self, t, triage_agent):
        t = {k: t[k] for k in self.TICKET_FIELDS if k in t}  # whitelist: no label can reach the pipeline
        t0 = time.time(); ev0 = len(self.rec.events); self._llm = {"calls": 0, "usage": []}
        out = self._handle(t, triage_agent)
        out["wall_ms"] = int((time.time() - t0) * 1000)
        evs = self.rec.events[ev0:]
        out["meko_calls"] = len(evs)
        out["meko_ms"] = sum(e["ms"] for e in evs)
        out["event_seq"] = [evs[0]["seq"], evs[-1]["seq"]] if evs else None
        out["handoff_sleep_ms"] = out.get("handoff_sleep_ms", 0)
        out["other_ms"] = out["wall_ms"] - out["meko_ms"] - out["handoff_sleep_ms"]   # local work + network gaps
        out["handoff_polls"] = out.get("handoff_polls", 0)
        out["extra_polls"] = max(0, out["handoff_polls"] - 1)                           # conversation_get calls beyond one read
        # MEASURED steps = Meko tool calls + human hand-offs. LLM calls are kept apart: `llm_calls` is the MODELLED number
        # the pipeline would make in LLM mode, `real_llm_calls` the calls actually sent (0 in extraction mode).
        out["steps"] = out["measured_steps"] = len(evs) + (1 if out.get("human") else 0)
        out["steps_excl_extra_polls"] = out["steps"] - out["extra_polls"]
        out["modelled_llm_calls"] = out.get("llm_calls", 0)
        out["real_llm_calls"] = self._llm["calls"]
        out["real_llm_usage"] = self._llm["usage"]
        out["tokenizer"] = TOKENIZER
        return out

    def _handle(self, t, triage_agent):
        self.rec.ctx["ticket"] = t["id"]
        out = {"id": t["id"], "day": t.get("day"), "channel": t.get("channel"), "customer": t.get("customer"),
               "text": t["text"], "agent": triage_agent, "ns": self.ns}
        conv = self.call(triage_agent, "conversation_create", agent_id=triage_agent,
                         title=f"{t['id']} {t.get('customer','')}", metadata=json.dumps({"ticket": t["id"], "channel": t.get("channel"), "ns": self.ns}))
        cid = conv["id"]
        out["conversation_id"] = cid
        cs = self.call(triage_agent, "context_search", query=t["text"], conversation_id=cid, agent_id=triage_agent, limit=3,
                       prompt=t["text"])
        res = cs.get("results", {}) or {}
        mem_all = [x for x in (res.get("memory") or []) if (x.get("metadata") or {}).get("kind") == "resolution"]
        mem = [x for x in mem_all if self.ns_ok(x.get("metadata"), x.get("memory"))]
        sc = lambda x: x.get("raw_similarity_score") or x.get("score") or 0
        foreign = [{"via": "memory", "id": x.get("id"), "score": round(sc(x), 3)} for x in mem_all if x not in mem and sc(x) >= REUSE_MEMORY_MIN]
        kb = res.get("knowledge_base") or []
        out["meko_match_quality"] = cs.get("match_quality")
        out["meko_token_savings"] = cs.get("token_savings")
        out["kb_chunks"] = [{"text": k["chunk_text"], "rerank": k.get("rerank_score"), "source": (k.get("metadata_filters") or {}).get("source", "document")} for k in kb]
        best_mem = max(mem, key=sc, default=None)
        hit = None
        if best_mem and sc(best_mem) >= REUSE_MEMORY_MIN:
            md = best_mem.get("metadata") or {}
            hit = {"via": "memory", "memory_id": best_mem["id"], "text": best_mem["memory"], "fix": md.get("fix_id"),
                   "score": round(sc(best_mem), 3), "artifact": md.get("artifact_hash"), "author": best_mem.get("agent_id"),
                   "ns": md.get("ns"), "unverified": learning_is_unverified(md, best_mem.get("memory"))}
        if not hit:
            # promoted (team-shared) learnings live in the knowledge base with source=memory. With a namespace, older runs'
            # identical learnings compete for the same slots, so the shared search looks a little deeper (limit 8 vs 3).
            sk = self.call(triage_agent, "knowledgebase_search", query=t["text"], conversation_id=cid, agent_id=triage_agent,
                           limit=8 if self.ns else 3)
            for k in (sk.get("results") or []):
                mf = k.get("metadata_filters") or {}
                if mf.get("source") == "memory" and (k.get("rerank_score") or 0) >= REUSE_SHARED_MIN:
                    if not self.ns_ok(None, k["chunk_text"]):
                        foreign.append({"via": "shared", "id": mf.get("memory_id"), "score": round(k.get("rerank_score"), 3)})
                        continue
                    m = re.search(r"\[fix:([a-z0-9:-]+)\]", k["chunk_text"])
                    a = re.search(r"\[artifact:([0-9a-f]{64})\]", k["chunk_text"])
                    hit = {"via": "shared", "memory_id": mf.get("memory_id"), "text": k["chunk_text"], "fix": m.group(1) if m else None,
                           "score": round(k.get("rerank_score"), 3), "artifact": a.group(1) if a else None, "author": mf.get("agent_id"),
                           "unverified": learning_is_unverified(None, k["chunk_text"])}
                    break
            if not out["kb_chunks"]:
                out["kb_chunks"] = [{"text": k["chunk_text"], "rerank": k.get("rerank_score"), "source": (k.get("metadata_filters") or {}).get("source", "document")}
                                    for k in (sk.get("results") or []) if (k.get("metadata_filters") or {}).get("source") != "memory"][:3]
        out["foreign_ns_candidates"] = foreign   # older-run learnings that scored above a reuse threshold but were refused
        if hit:
            out.update(self.reuse(t, triage_agent, cid, hit))
        else:
            out.update(self.escalate(t, triage_agent, cid, out["kb_chunks"]))
        out["first_answer"] = out["answer"]
        accepted = self.customer(t["id"], out["answer"]) if self.customer else None
        out["customer_accepted_first"] = accepted
        if accepted is False:
            out.update(self.reopen(t, triage_agent, cid, out))
        return out

    def reuse(self, t, agent, cid, hit):
        extra = {}
        if hit.get("artifact"):
            try:
                art = self.call(agent, "artifact_get", content_hash=hit["artifact"], conversation_id=cid, agent_id=agent)
                if art.get("content_base64"):
                    extra["artifact_bytes"] = len(base64.b64decode(art["content_base64"]))
            except MekoError as e:
                extra["artifact_error"] = str(e)[:200]
        src_ticket = re.search(r"\[ticket:([^\]]+)\]", hit["text"])
        resolution = re.sub(r"\[(fix|artifact|source|ticket|ns):[^\]]*\]\s*|\[unverified\]\s*", "", hit["text"]).strip()
        # never echo another customer's ticket text: keep only the resolution part of the learning
        if "Resolution:" in resolution:
            resolution = resolution.split("Resolution:", 1)[1].strip()
        unverified = bool(hit.get("unverified") or "[unverified]" in hit["text"])
        system, label = (SYSTEM_REUSE_UNVERIFIED, "Unverified docs-sourced resolution") if unverified else (SYSTEM_REUSE, "Verified resolution")
        prompt = f"{system}\n\n{label}:\n{resolution}\n\nTicket:\n{t['text']}"
        g = self.gen(system, prompt.split("\n\n", 1)[1])
        answer = g[0] if g else f"Hi {t.get('customer','there')}, we've seen this before. {resolution}"
        step = (f"Reuse unverified docs-sourced resolution {hit['fix']} ({hit['via']}, score {hit['score']}; not confirmed by an engineer)"
                if unverified else f"Reuse verified resolution {hit['fix']} ({hit['via']}, score {hit['score']})")
        plan = ["Search shared context for this symptom", step, "Reply without escalating to Tier-2"]
        msg = self.call(agent, "conversation_add_message", conversation_id=cid, agent_id=agent, input=t["text"], output=answer,
                        reasoning=f"A {hit['via']} learning written by {hit.get('author')} matches this symptom (score {hit['score']}); "
                                  + ("it is an unverified docs-sourced learning (no engineer confirmed it); " if unverified else "")
                                  + "reusing it avoids a second investigation.", plan=plan,
                        metadata=json.dumps({"route": "reuse", "fix_id": hit["fix"], "via": hit["via"], **({"unverified": True} if unverified else {})}))
        ut = usage_tokens(g[1]) if g else None
        if ut:  # LLM mode only: log the provider-reported usage of the reply call (no extra call in extraction mode)
            self.call(agent, "track_token_usage", conversation_id=cid, name="Reuse reply (provider-reported usage)",
                      input_tokens=ut[0], output_tokens=ut[1], total_tokens=ut[2], model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
                      message_id=(msg or {}).get("id") if isinstance(msg, dict) else None)
        if hit["via"] == "memory" and hit.get("memory_id"):
            self.reuse_counts[hit["memory_id"]] = self.reuse_counts.get(hit["memory_id"], 0) + 1
        ns_tag = re.search(r"\[ns:([^\]]+)\]", hit["text"])
        extra["reused_ns"] = hit.get("ns") or (ns_tag.group(1) if ns_tag else None)
        extra["reused_unverified"] = unverified
        return {"route": "reuse", "via": hit["via"], "fix_used": hit["fix"], "reuse_score": hit["score"], "answer": answer,
                "reused_learning_ticket": src_ticket.group(1) if src_ticket else None, "reused_memory_id": hit.get("memory_id"),
                "prompt_tokens": ntok(prompt), "llm_calls": 1, "human": False, "reused_from": hit.get("author"),
                "message_id": (msg or {}).get("id") if isinstance(msg, dict) else None, **extra}

    def read_handoff(self, cid, triage_agent):
        """Read Tier-1's hand-off turn, polling with a short back-off while Meko writes it. Returns note + polling cost."""
        solver = "nevertwice:solver"
        handoff, n, polls, slept = {}, 0, 0, 0.0
        for i in range(len(HANDOFF_SLEEPS) + 1):
            handoff = self.call(solver, "conversation_get", conversation_id=cid, agent_id=triage_agent, include_messages=True)
            polls += 1
            n = len((handoff or {}).get("messages") or []) if isinstance(handoff, dict) else 0
            if n or i == len(HANDOFF_SLEEPS):
                break
            time.sleep(HANDOFF_SLEEPS[i]); slept += HANDOFF_SLEEPS[i]
        note = " ".join(f"Tier-1 said: {x.get('output')} Why: {x.get('reasoning')}" for x in (handoff or {}).get("messages") or [])
        return {"note": note, "handoff_turns": n, "handoff_polls": polls, "handoff_sleep_ms": int(slept * 1000)}

    def escalate(self, t, triage_agent, cid, kb_chunks):
        # triage leaves its reasoning on the conversation so the solver gets it (handoff with context)
        self.call(triage_agent, "conversation_add_message", conversation_id=cid, agent_id=triage_agent, input=t["text"],
                  output="Escalated to Tier-2 (nevertwice:solver).",
                  reasoning="No verified learning in memory or shared knowledge matches this symptom; needs investigation.",
                  plan=["Search memory, knowledge and past conversations", "Find no reusable resolution", "Hand off to Tier-2 with search results"],
                  metadata=json.dumps({"route": "escalate"}))
        solver = "nevertwice:solver"
        scid = self.call(solver, "conversation_create", agent_id=solver, title=f"Investigate {t['id']}",
                         metadata=json.dumps({"ticket": t["id"], "handoff_from": cid, "ns": self.ns}))["id"]
        llm_mode = bool(os.environ.get("LLM_API_KEY"))
        ho = self.read_handoff(cid, triage_agent) if llm_mode else None   # LLM mode: the hand-off goes into the prompt
        docs = [k for k in kb_chunks if k["source"] == "document"]
        best = max(docs, key=lambda k: k.get("rerank") or 0, default=None)
        usage, llm_called = None, False
        if best and (best.get("rerank") or 0) >= KB_ANSWER_MIN:
            ctx = "\n---\n".join(k["text"] for k in docs[:3])
            prompt = f"{SYSTEM}\n\nHand-off from Tier-1:\n{(ho or {}).get('note', '')}\n\nContext:\n{ctx}\n\nTicket:\n{t['text']}"
            g = self.gen(SYSTEM, prompt.split("\n\n", 1)[1])
            llm_called = bool(g)
            _, section = extractive_answer(t["text"], best["text"])
            if g:
                body, usage = g[0], g[1]
            else:
                body, _ = extractive_answer(t["text"], best["text"])
            answer = f"Hi {t.get('customer','there')}, {body} (Source: {section})"
            source, human, tokens, calls = "kb", False, ntok(prompt), 1
            fix, title = "kb:" + slug(section), section   # label = the doc section it came from (no ground truth involved)
            reasoning = f"Knowledge-base passage '{section}' matches the symptom (rerank {best['rerank']:.2f}); answered from it."
        else:
            eng = self.engineer(t["id"], t["text"]) if self.engineer else None
            if not eng:
                # live ticket, no trustworthy doc passage and no engineer: queue for a human, write nothing to memory
                self.call(solver, "conversation_add_message", conversation_id=scid, agent_id=solver, input=t["text"],
                          output="Queued for a human engineer; no verified fix yet.",
                          reasoning=f"Best KB passage too weak ({(best or {}).get('rerank') or 0:.2f}); no trustworthy doc passage, so nothing is written to memory.",
                          plan=["Read hand-off", "Check knowledge base", "Queue for human engineer"], metadata=json.dumps({"route": "human-pending"}))
                return {"route": "escalate", "via": "human-pending", "fix_used": None,
                        "answer": "Thanks - this one needs a human engineer. We have queued it and will reply with a verified fix.",
                        "prompt_tokens": 0, "llm_calls": 0, "human": True, "memory_ids": [], "solver_conversation": scid, **(ho or {})}
            answer = f"Hi {t.get('customer','there')}, {eng['note']}"
            source, human, tokens, calls = "human", True, 0, 0
            fix, title = eng.get("fix_id") or "human:" + t["id"], eng.get("title") or "support issue"   # the engineer labels the fix
            reasoning = ("Best KB passage was too weak "
                         f"({(best or {}).get('rerank') or 0:.2f} < {KB_ANSWER_MIN}); the KB does not cover this. Escalated to a human "
                         "engineer once, and the verified fix is saved so no one has to solve it again.")
        ns_tag = f"[ns:{self.ns}] " if self.ns else ""
        # live mode (no engineer, no customer to re-open): a docs answer is saved but marked unverified and kept out of promotion
        unverified = source == "kb" and self.engineer is None
        uv_tag = "[unverified] " if unverified else ""
        report = (f"# Resolution report {t['id']}\n\nTicket: {t['text']}\n\n"
                  f"Source: {source}\nFix id: {fix}\n\n## Resolution\n{answer}\n\n## Reasoning\n{reasoning}\n").encode()
        art = self.call(solver, "artifact_put", filename=f"resolution-{t['id']}.md", content_base64=base64.b64encode(report).decode(),
                        content_type="text/markdown", conversation_id=scid, agent_id=solver)
        ahash = art.get("content_hash") or art.get("hash") or hashlib.sha256(report).hexdigest()
        clean = re.sub(r"^Hi [^,]+, ", "", answer)
        mtext = (f"{ns_tag}{uv_tag}[fix:{fix}] [source:{source}] [ticket:{t['id']}] [artifact:{ahash}] RESOLVED - "
                 f"{title}. Symptom: {t['text']} Resolution: {clean}")
        madd = self.call(solver, "memory_add", text=mtext, conversation_id=scid, agent_id=solver,
                         metadata=json.dumps({"kind": "resolution", "fix_id": fix, "source": source, "ticket": t["id"], "artifact_hash": ahash, "ns": self.ns,
                                              **({"verified": False} if unverified else {})}))
        mids = [r["id"] for r in (madd.get("results") or []) if r.get("id")]
        for mid in mids:
            self.memories[mid] = {"fix": fix, "source": source, "ticket": t["id"], "artifact": ahash, **({"unverified": True} if unverified else {})}
        if ho is None:   # extraction mode: hand-off read after the solver's own work, so the write-back wait overlaps it
            ho = self.read_handoff(cid, triage_agent)
            ho["handoff_read"] = "deferred"
        else:
            ho["handoff_read"] = "blocking"
        reasoning += f" Hand-off read ({ho['handoff_turns']} Tier-1 turn(s)): {ho['note'][:240]}"
        plan = ["Read triage hand-off conversation" + (" (deferred, trace only)" if ho["handoff_read"] == "deferred" else ""), "Pick best knowledge passage or escalate to human",
                "Save resolution as memory + artifact", "Reply to merchant"]
        msg = self.call(solver, "conversation_add_message", conversation_id=scid, agent_id=solver, input=t["text"], output=answer,
                        reasoning=reasoning, plan=plan, metadata=json.dumps({"route": source, "fix_id": fix, "handoff_turns": ho["handoff_turns"]}))
        ut = usage_tokens(usage)
        if ut:   # LLM mode: provider-reported usage
            self.call(solver, "track_token_usage", conversation_id=scid, name="Solver answer (provider-reported usage)",
                      input_tokens=ut[0], output_tokens=ut[1], total_tokens=ut[2], model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
                      message_id=(msg or {}).get("id") if isinstance(msg, dict) else None)
        else:    # no provider usage: log the ESTIMATED size of the context (extraction mode: no model was called)
            name = (f"ESTIMATE: context assembled ({TOKENIZER} count); 1 LLM call made but the provider reported no usage" if llm_called
                    else f"ESTIMATE: context assembled ({TOKENIZER} count), no model called")
            self.call(solver, "track_token_usage", conversation_id=scid, name=name,
                      input_tokens=tokens, output_tokens=0, model="extractive-no-llm",
                      message_id=(msg or {}).get("id") if isinstance(msg, dict) else None)
        return {"route": "escalate", "via": source, "fix_used": fix, "answer": answer,
                "prompt_tokens": tokens, "llm_calls": calls, "human": human, "memory_ids": mids, "artifact": ahash,
                "solver_conversation": scid, **({"learning_unverified": True} if unverified else {}), **ho}

    def reopen(self, t, triage_agent, cid, out):
        """The customer says the answer did not work (simulated customer). The human engineer resolves it once;
        a wrong KB-derived learning is corrected in place with memory_update, a false memory match gets a new memory."""
        solver = "nevertwice:solver"
        eng = self.engineer(t["id"], t["text"]) if self.engineer else None
        self.call(triage_agent, "conversation_add_message", conversation_id=cid, agent_id=triage_agent,
                  input="Customer: that did not fix it.", output="Re-opened and escalated to a human engineer.",
                  reasoning=f"First answer (route {out['route']}/{out['via']}) did not resolve the ticket; a learning may be wrong or mismatched.",
                  plan=["Re-open the ticket", "Escalate to a human engineer", "Correct or add the learning"], metadata=json.dumps({"route": "reopen"}))
        if not eng:
            return {"reopened": True, "human": True, "answer": "Sorry about that - a human engineer will follow up.", "corrected_memories": [], "added_memories": []}
        answer = f"Hi {t.get('customer','there')}, sorry about that. {eng['note']}"
        ns_tag = f"[ns:{self.ns}] " if self.ns else ""
        mtext = (f"{ns_tag}[fix:{eng['fix_id']}] [source:human] [ticket:{t['id']}] RESOLVED - {eng.get('title', 'support issue')}. "
                 f"Symptom: {t['text']} Resolution: {eng['note']}")
        corrected, added = [], []
        if out["via"] == "kb" and out.get("memory_ids"):
            for mid in out["memory_ids"]:
                self.call(solver, "memory_update", memory_id=mid, text=mtext, conversation_id=out["solver_conversation"], agent_id=solver)
                self.memories[mid].update({"fix": eng["fix_id"], "source": "human"}); corrected.append(mid)
        else:
            scid = out.get("solver_conversation") or self.call(solver, "conversation_create", agent_id=solver, title=f"Re-open {t['id']}")["id"]
            madd = self.call(solver, "memory_add", text=mtext, conversation_id=scid, agent_id=solver,
                             metadata=json.dumps({"kind": "resolution", "fix_id": eng["fix_id"], "source": "human", "ticket": t["id"], "ns": self.ns}))
            for r in (madd.get("results") or []):
                if r.get("id"):
                    self.memories[r["id"]] = {"fix": eng["fix_id"], "source": "human", "ticket": t["id"]}; added.append(r["id"])
        return {"reopened": True, "answer": answer, "fix_used": eng["fix_id"], "human": True, "corrected_memories": corrected,
                "added_memories": added}

    def engineering_digest(self):
        """A different agent namespace (an engineer's coding agent) reads what support learned - shared memory across teams."""
        agent = "claude_code:parcelly-api"
        self.rec.ctx["ticket"] = "engineering"
        cid = self.call(agent, "conversation_create", agent_id=agent, title="What did support learn about product bugs?")["id"]
        q = "Which product bugs or undocumented issues did support resolve with a human engineer, and what was the fix?"
        cs = self.call(agent, "knowledgebase_search", query="source:human RESOLVED undocumented issue root cause fix", conversation_id=cid, agent_id=agent, limit=10)
        hits = [k["chunk_text"] for k in (cs.get("results") or []) if (k.get("metadata_filters") or {}).get("source") == "memory"
                and "[source:human]" in k["chunk_text"] and self.ns_ok(None, k["chunk_text"])]
        fixes = sorted({m.group(1) for h in hits for m in [re.search(r"\[fix:([a-z0-9:-]+)\]", h)] if m})
        self.call(agent, "conversation_add_message", conversation_id=cid, agent_id=agent, input=q,
                  output="Support-verified issues: " + ", ".join(fixes), reasoning="Read promoted support learnings from the shared datapack.",
                  plan=["Search shared context", "List oracle-verified (simulated engineer) fixes", "File doc/bug follow-ups"])
        return {"agent": agent, "query": q, "conversation_id": cid, "fixes_found": fixes, "hits": len(hits)}

    # ------------------------------------------------------------ curator
    def curate(self, label, since=None):
        agent = "nevertwice:curator"
        self.rec.ctx["ticket"] = f"curator:{label}"
        cid = self.call(agent, "conversation_create", agent_id=agent, title=f"Curation {label}")["id"]
        report = {"label": label}
        allm = self.call(agent, "memory_get_all", conversation_id=cid, agent_id=agent)
        rows = allm.get("memories") or allm.get("results") or []
        report["memories_seen"] = len(rows)
        report["memories_seen_this_ns"] = sum(1 for r in rows if self.ns_ok(r.get("metadata") if isinstance(r.get("metadata"), dict) else None, r.get("memory")))
        report["author_count"] = len(allm.get("authors") or [])
        report["memories_by_agent"] = {}
        for r in rows:
            a = r.get("agent_id") or "?"
            report["memories_by_agent"][a] = report["memories_by_agent"].get(a, 0) + 1
        status = self.call(agent, "selflearning_status", conversation_id=cid, last="7d")
        report["quality_before"] = status.get("quality")
        report["open_fixes"] = status.get("open_fixes")
        # promote: oracle-verified (simulated engineer) fixes, or any learning reused at least once; never an unverified live docs answer
        promote = [mid for mid, info in self.memories.items()
                   if not info.get("promoted") and not info.get("unverified")
                   and (info["source"] == "human" or self.reuse_counts.get(mid, 0) >= 1)]
        report["skipped_unverified"] = sum(1 for info in self.memories.values() if info.get("unverified"))
        if promote:
            pr = self.call(agent, "memory_promote", conversation_id=cid, memory_ids=promote, agent_id="nevertwice:solver")
            for mid in pr.get("inserted_ids", []) + pr.get("updated_ids", []):
                if mid in self.memories:
                    self.memories[mid]["promoted"] = True
            report["promoted"] = pr
        # self-learning: replay weak searches. NOTE: this is a single-retrieval replay of a logged query; the log is
        # datapack-wide, so rows from earlier runs on the same datapack can appear (rows older than `since` are skipped;
        # fix round 3: fail-closed, a row whose timestamp cannot be parsed is skipped too).
        log = self.call(agent, "selflearning_query_log", conversation_id=cid, band="low", last="7d")
        rows = log.get("rows") or log.get("results") or log.get("searches") or []
        report["low_searches"] = len(rows)
        if since:
            def when(r):   # Meko returns ISO 8601 (e.g. 2026-12-12T07:55:37.508+00:00) -> naive UTC; None if unparseable
                txt = str(r.get("searched_at", "")).strip().replace("Z", "+00:00")
                try:
                    d = datetime.datetime.fromisoformat(txt)
                except ValueError:
                    return None
                return d.astimezone(datetime.timezone.utc).replace(tzinfo=None) if d.tzinfo else d
            fresh = [r for r in rows if when(r) is not None and when(r) >= since]
            report["low_searches_this_run"] = len(fresh)
            rows = fresh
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
                  reasoning="Oracle-verified (simulated engineer) or already-reused resolutions (never unverified live docs answers) are safe to share with every agent and teammate on the datapack.",
                  plan=["List learnings with authors", "Read self-learning quality", "Promote verified learnings", "Replay weak searches"])
        status2 = self.call(agent, "selflearning_status", conversation_id=cid, last="7d")
        report["quality_after"] = status2.get("quality")
        report["promoted_detail"] = [{"memory_id": mid, **{k: v for k, v in self.memories[mid].items() if k != "artifact"}} for mid in promote]
        return scrub(report, self.rec.secrets)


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


def cmd_ask(text, channel="chat"):
    """One live ticket (needs MEKO_API_KEY and a datapack from setup). No oracle and no re-opening customer:
    - a learning that matches is reused;
    - otherwise, if a doc passage reranks >= KB_ANSWER_MIN, the docs-extracted answer is sent AND saved as a learning
      tagged [unverified] / verified=false (confirmation of live doc-sourced learnings is not implemented; they stay unverified and are never promoted);
    - only when no trustworthy doc passage exists is the ticket queued for a person, and then nothing is written to memory.
    Reuses learnings of the namespace in app/state.json (the latest harness run), or any namespace if none is set."""
    s = require_state("datapack_id"); desk = Desk(s["datapack_id"], ns=os.environ.get("NEVERTWICE_NS", s.get("namespace")))
    t = {"id": "LIVE-" + datetime.datetime.now().strftime("%H%M%S"), "channel": channel, "customer": "there", "text": text}
    agent = "nevertwice:triage-" + channel
    out = desk.handle(t, agent)
    out["events"] = desk.rec.events
    print(json.dumps(out, indent=1, ensure_ascii=False)[:4000])
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "setup":
        cmd_setup(sys.argv[2] if len(sys.argv) > 2 else f"nevertwice-{datetime.datetime.now():%Y%m%d%H%M}")
    elif cmd == "ask":
        cmd_ask(" ".join(sys.argv[2:]))
    else:
        sys.exit("usage: python app/nevertwice.py setup NAME | ask TEXT   (the ticket replay lives in eval/harness.py: "
                 "python eval/harness.py run --fresh --until-done)")
