# NeverTwice — support agents that never solve the same problem twice

**ContextCon: Remember Everything (Meko by YugabyteDB) · Theme 2 "Never Solve It Twice" · also targets "Best use of shared memory"**

A support desk is three agents and a curator on **one Meko datapack**:

| Agent (Meko `agent_id`) | Job |
|---|---|
| `nevertwice:triage-email` | Tier-1 bot for the email queue (day 1) |
| `nevertwice:triage-chat` | Tier-1 bot for live chat (day 2). A *different* agent with no local state; it only knows what the datapack knows |
| `nevertwice:solver` | Tier-2: answers from the knowledge base or brings in a human engineer **once**, and reads Tier-1's hand-off (in extraction mode only into its reasoning trace). Saves every resolution as memory + a full write-up as an artifact |
| `nevertwice:curator` | Reviews learnings, promotes verified ones to **shared team knowledge**, and runs Meko's self-learning loop (status → query log → verify) |
| `claude_code:parcelly-api` | An engineer's coding agent that reads what support learned (cross-team shared memory) |

The first time an issue arrives it costs a full investigation. Repeats, from any agent or channel, are answered from what the datapack learned: in the recorded run **15 of 19 repeats were answered by reusing a learning, 4 still went to Tier-2** (reasons below).

> **All data is synthetic.** "Parcelly" (a shipping-label API), its docs, customers and the 32 tickets in `app/data/` were written for this demo. **Ground truth is isolated in `eval/`** and never reaches the pipeline (tickets carry no labels; `Desk.handle` whitelists `id/day/channel/customer/text`). Two **simulated humans** are plugged in by the evaluation harness and are **oracles** that know the synthetic truth: the human engineer (`eval/oracle_engineer.json`) and the customer who re-opens a reply that fails the grading rubric. Replies are graded on their **content** against a **keyword rubric** (`eval/rubric.json`, required key facts per issue, with a negation guard), never on the fix label. It is not a semantic grader: it suits extraction mode, where reply text is copied verbatim.

## Results (real recorded run, 32 synthetic tickets, 309 real Meko calls)

Run `20261212-133235` (`app/runs/run-20261212-133235.json`, replay in `web/`), recorded by `eval/harness.py` on code commit `acdbbd4744712c9fbf754e69b378ab24d592f549`. Learnings namespace `run-20261212-133235` (see *Shared datapack* below). Fix round 3 made **no new run**: every number below is recomputed or relabelled from this frozen run (replies re-graded with the updated keyword rubric: no grade changed).

> **Real LLM calls in this run: 0 (extraction mode).** Answers were extracted from Meko search results; no model was called. Every number is **MEASURED** (observed), **GRADED** (reply body vs rubric) or **MODELLED** (computed, not executed).

| MEASURED | First occurrence (13) | Repeat (19) | Change |
|---|---|---|---|
| **Wall time minus hand-off polling sleeps** per ticket (primary latency metric; excl. human time; no LLM latency) | 9.28 s | **4.48 s** | **−52%** |
| End-to-end wall time incl. hand-off polling sleeps | 12.17 s | 5.11 s | −58% |
| &nbsp;&nbsp;time inside Meko API calls | 9.26 s | 4.46 s | −52% |
| &nbsp;&nbsp;hand-off polling sleeps (separable wait; see below) | 2.88 s | 0.63 s | |
| Avg Meko calls per ticket (incl. polls; extra polls 2.9 / 0.6) | 13.2 | 6.1 | −54% |
| **Avg steps** (= Meko calls + human hand-offs) | 13.7 | **6.3** | −54% |
| &nbsp;&nbsp;counting the hand-off poll as one step | 10.8 | 5.6 | −48% |
| Tier-2 escalations | 13/13 | **4/19** | |
| Human hand-offs (simulated oracle engineer; incl. 2 re-opens) | 6 | 3 | |
| **Reuse hits** (answered from a learning) | 0 | **15/19** | |
| &nbsp;&nbsp;reused learning came from a ticket with the same true issue | – | 15/15 | |
| Real LLM calls | 0 | 0 | |

| GRADED at first contact (reply body vs keyword rubric `eval/rubric.json`) | Replies | Correct |
|---|---|---|
| **Replies the simulated engineer (oracle) did not write** (automated doc extraction 8/10 + reuse of doc-sourced learnings 5/5) | 15 | **13/15** |
| Replies that are the oracle's note verbatim (7 sent to the engineer + 10 reuses of oracle-written or oracle-corrected learnings) | 17 | 17/17, *by construction* |
| All first replies (first occurrence 11/13, repeat 19/19) | 32 | 30/32 |

Every oracle note passes its own rubric, so replies that are oracle text are correct **by construction**; only the 15 automated replies test the pipeline. The "after a simulated re-open" figures (13/13, 19/19) are also by construction: the re-opening customer is the rubric itself and the fix it triggers is the oracle's note. They are reported in `evidence/METRICS.md` (with the per-ticket provenance) and are not used as a result.

| MODELLED (not executed) | First occurrence | Repeat |
|---|---|---|
| LLM calls the pipeline would make in LLM mode | 9 | 16 |
| Est. prompt tokens per ticket (cl100k count of the prompt it would send) | 156.5 | 127.6 (−18%) |

**Latency, honestly.** The primary comparison is **wall time minus the hand-off polling sleeps: 9.28 s → 4.48 s (−52%)**. That is end-to-end wall time minus the separable `time.sleep` the solver spends polling `conversation_get` for Tier-1's hand-off turn (an asynchronous Meko write, readable ~3-5 s after it is sent; the poll calls themselves stay in). We lead with it because in extraction mode that wait buys nothing: the solver extracts its reply first and only then reads the hand-off, which is **appended to its reasoning trace only and does not affect extraction-mode replies**. Total end-to-end wall clock (12.17 s → 5.11 s, −58%) and time inside Meko API calls (9.26 s → 4.46 s, −52%) are shown next to it. The original code polled up to 4 times with fixed 1.5 s sleeps; this code uses a 0.5/1/1.5/2 s back-off.

**The 4 repeats that went to Tier-2:** T-110 (webhook signature, first seen T-101) was answered from the docs (rerank 0.997), no human; T-113 (429 rate limit, first T-107), T-205 (dimensional weight, first T-103) and T-215 (IOSS, first T-203) went to the simulated engineer: this run's earlier learning was not yet promoted and not returned above the 0.60 memory threshold, and no document passage reached the 0.50 docs gate (T-205: 0.40; T-113, T-215: none returned).

**The original run, recomputed (not re-run).** Run `20261212-075246` (code `90c9c2f`) is kept and **recomputed from run 20261212-075246 at 90c9c2f** with this commit's metrics: end-to-end 12.7 s → 4.2 s (−67%) but Meko time 8.19 s → 3.75 s (−54%) — the difference was 4.5 s of fixed polling sleeps on every escalation — and steps −52% when the poll counts once (−60% as originally counted). Its "31/32 first contact / 32/32 correct" was a **fix-label match**; on reply content it is **28/32 first contact, 29/32 after re-open** (the webhook-signature reply omitted the root cause and was reused twice). That number is withdrawn from the headline copy. Full tables: `evidence/METRICS.md`.

Modelled comparison with two baselines on the same 32 tickets. **The baselines were not executed**; their numbers are derived by rule:

| | **NeverTwice** | Stateless RAG (no memory) — modelled | Naive (all docs + all history in every prompt) — modelled |
|---|---|---|---|
| Est. prompt tokens (MODELLED) | **4,458** | 3,805 | 128,111 |
| LLM calls (MODELLED; real in this run: 0) | 25 | 16 | 32 |
| Human hand-offs (NeverTwice MEASURED incl. 2 re-opens; baselines by rule) | **9** | 16 | 4* |

- Estimated prompts **97% smaller** than the modelled naive full-context agent; **7 fewer human hand-offs** than modelled stateless RAG (rule: hand off when the issue is undocumented or the best doc passage reranks below 0.50; its token estimate is smaller only because 16 of its tickets go to a person). *Naive's human count assumes a model that never misreads ~4K-token prompts.
- 13 of the 15 replies the oracle did not write were correct at first contact (keyword rubric). The two wrong ones were answered from the docs (T-101 gave the fix without the root cause; T-106 got the US-only webhook IP list). The simulated customer re-opened both, the simulated engineer resolved them once, and the learnings were **corrected in place with `memory_update`**; every later ticket on those issues was right.
- **Self-learning, honestly.** `selflearning_verify` is a *single-retrieval replay* of one logged query. In the original run the "low 0.33 → high 0.87" (tracking CSV) and "0.31 → 0.81" (IOSS) replays were topped by the ticket's **own stored conversation**, not by the promoted learning, and Meko's overall quality score did not change within a curation pass (25%→25%, 39%→39%). It is not used as proof of learning.
- **Held-out reuse check (limited):** `tests/heldout_probe.py` sent 6 new paraphrases (wording not in the 32 tickets, but **of issues the run had already learned**) from **fresh conversations** through the live pipeline: **3/6 reused** this run's promoted shared learnings (from T-114, T-102, T-105; rerank 0.81-0.96), **4/6 reply bodies pass the rubric** (the 3 reuses, whose learnings are oracle-written so the text is the oracle note, plus 1 docs answer), and **2/6** (IOSS, EU webhook IPs) were **queued for a human**. It says nothing about unseen issues. See `evidence/METRICS.md`.
- **Tokens:** no model was called, so there are no billed tokens. Prompt tokens are estimates (tiktoken `cl100k_base` count of the exact context each approach would send), logged to Meko's `track_token_usage` as `ESTIMATE` once per Tier-2 escalation (reuse replies log nothing in extraction mode, and the human-routed escalations log 0 because no prompt would be sent). In LLM mode (`LLM_API_KEY`), every `llm()` caller keeps the provider's `usage` and passes the real prompt/completion/total tokens to `track_token_usage`; this is covered by unit tests with a **mock provider only** — no real LLM run was made.

**Shared datapack, namespace and contamination.** Meko Free allows 10 datapacks and all 10 are used, so this run shares datapack `nevertwice-parcelly-final` with the original run (same ticket texts, its memories and promoted learnings). A clean first-time run on an empty datapack was **not possible**. Every learning of this run is tagged `[ns:run-20261212-133235]` (text + metadata) and only same-namespace learnings are reused; 19 of 32 tickets got at least one older-run learning above a reuse threshold that the filter refused (22 in total). Older learnings still take search-result slots and the datapack-wide self-learning log, so ranks and quality scores are not those of an empty datapack. The curator's replay step also picked up two log rows from the original run because its date filter did not parse Meko's ISO timestamps at `acdbbd4` (fixed in the next commit; it only affects which rows are replayed).

Method details: `evidence/METRICS.md`. Human time is not inside wall time; human hand-offs are counted separately. Meko's own `token_savings` field is a flat per-search estimate, reported but not used in our claims.

## Judge trace (click-through)

`web/` → **Judge trace** (also `evidence/JUDGE_TRACE.md`): the undocumented "blank labels on 300 dpi Zebra printers" issue.

1. `T-102` email → `triage-email`: `context_search` + `knowledgebase_search` find nothing reusable in this run's namespace → hand-off written with `conversation_add_message` (reasoning + plan).
2. `solver`: KB too weak → simulated engineer (oracle) once → `artifact_put` write-up, `memory_add` learning (with artifact hash + namespace), then `conversation_get` reads Tier-1's hand-off (4 polls, 3.0 s of sleeps; appended to the reasoning trace only, the reply was already written), decision trace + `track_token_usage` (estimate).
3. `curator` (end of day 1): `memory_get_all`, `selflearning_status`, **`memory_promote`** (private → shared), `selflearning_query_log`, `selflearning_verify`.
4. `T-201` chat → **`triage-chat`** (another agent): `knowledgebase_search` returns the promoted learning (rerank 0.997, written by `nevertwice:solver` from T-102), `artifact_get` fetches the write-up, reply in 3.7 s end-to-end / 5 steps (5 Meko calls) vs 11.1 s / 14 steps (13 Meko calls incl. 3 extra polls + 1 human hand-off) the first time — no Tier-2, no human. The reply passes the rubric.

Every call shows its sequence number, UTC timestamp, agent, latency and Meko ids.

## How Meko is used

| Meko surface | Where | Why |
|---|---|---|
| Datapack | one datapack for all agents | the shared context layer; created + described via MCP |
| Knowledge base (`knowledgebase_upload_document` via presigned S3, `knowledgebase_document_status`, `knowledgebase_search`) | setup, triage, solver | product docs, hybrid search + rerank scores gate "answer from docs" |
| `context_search` | every ticket | one call across conversations, memory and KB; `match_quality` + prompt logged to the self-learning log |
| Memory (`memory_add`, `memory_update`, `memory_get_all`, `memory_search`, `memory_delete_by_id`) | solver, curator, tests | resolutions with metadata (`fix_id`, source, artifact hash); wrong learnings corrected in place |
| **Shared memory: `memory_promote`** | curator | oracle-verified (simulated engineer) or already-reused learnings (never unverified live docs answers) move from agent memory into team knowledge every member and client can read |
| Conversations (`conversation_create/add_message/get`) | all agents | per-ticket threads; **hand-off**: Tier-1 writes its reasoning, the solver reads it with `conversation_get` (LLM mode: into the prompt; extraction mode: appended to the solver's reasoning trace only, no effect on the reply) |
| Decision traces (`reasoning`, `plan`, `metadata`, `track_token_usage`) | every turn | why each route was taken and what it cost |
| Artifacts (`artifact_put/get`) | solver → any triage agent | full resolution write-up handed over whole instead of pasted into prompts |
| Self-learning (`selflearning_status/query_log/verify`) | curator | find weak searches, add context, replay to prove the fix |

## Run it

See **CLEAN_START.md**. Short version:

```bash
pip install -r requirements.txt
# 1) static replay of the recorded run - no key, no server
open web/index.html                 # or: python -m http.server -d web 8000
# hosted, pinned to a commit (read-only, live ask off; first visit: one-click CDN notice):
#   https://rawcdn.githack.com/song11071696/contextcon-meko/65f686bebd0349184496a436ffe039e7a715e638/web/index.html
# 2) real pipeline (server side only)
export MEKO_API_KEY=...             # Meko Cloud > Settings > API Keys
python app/nevertwice.py setup my-nevertwice-datapack
python eval/harness.py run --fresh --until-done   # or default --budget 95 and re-run until the summary prints
python app/export_web.py            # refresh web/data from the newest run
python scripts/write_evidence.py    # evidence/METRICS.md + JUDGE_TRACE.md
# 3) live ask: static UI + POST /api/ask, key stays on the server
python app/server.py --port 8080
# tests
python -m unittest discover -s tests -v       # 56 unit tests; Meko mocked, no network; includes the node badge check if node is installed (tokenizer falls back offline)
python tests/integration_meko.py              # real Meko; run AFTER a harness run on the same datapack
python tests/heldout_probe.py                 # real Meko; held-out paraphrases from fresh conversations
```

## Architecture

```
 email/chat ticket
       │
 triage-{email|chat} ──context_search──►┐
       │   (memory hit ≥0.60 or shared   │      ONE MEKO DATAPACK
       │    KB hit rerank ≥0.80 → reuse) │  ┌──────────────────────────────┐
       │                                 ├─►│ conversations (+reasoning)   │
       ├─ reuse ── artifact_get ─────────┤  │ memory (per agent, private)  │
       │                                 │  │ knowledge base (docs + shared│
       └─ escalate (hand-off turn) ──────┤  │   promoted learnings)        │
             solver: conversation_get,   │  │ artifacts (write-ups)        │
             KB answer or human once,    │  │ decision traces / token use  │
             artifact_put, memory_add ───┤  │ self-learning search log     │
 curator: memory_get_all, memory_promote,│  └──────────────────────────────┘
          selflearning_status/verify ────┘
 engineering coding agent: reads promoted learnings
```

Code: `app/meko.py` (MCP JSON-RPC client), `app/nevertwice.py` (the pipeline: agents only, no ground truth), `app/server.py` (stdlib preview server), `app/judge_trace.py`, `app/export_web.py`, `eval/` (harness, grader, rubric, oracles, metrics — evaluation side only), `web/` (static replay UI), `tests/`, `scripts/`.

## Security

- The Meko key is read only from the server environment (`MEKO_API_KEY`). The static UI never sees it; the live path goes through `app/server.py`. Without a key (and without the explicit `ALLOW_KEYLESS=1` opt-in) the Meko client stops with a clear error instead of an HTTP 401.
- Every recorded Meko response is scrubbed before it is logged: account/user ids, e-mails, owner names, connection strings and anything token-like are removed (`scrub()` + unit tests). The repo is grep-scanned before each commit (`scripts/secret_scan.sh`).
- The server caps input size, rate-limits `/api/ask` (global, not per client), never logs request bodies, and never echoes another customer's ticket text in a reused answer. `ALLOW_KEYLESS=1` (gateway injects the key) is an explicit opt-in, never a default.

## Hosting

- **Replay UI**: any static host (the `web/` folder; works from `file://` too). Only relative paths; data loads from `data/run.js` + `data/trace.js` script tags (no `fetch`). Hosted from the repo via a commit-pinned CDN: `https://rawcdn.githack.com/song11071696/contextcon-meko/<full commit SHA>/web/index.html`. Pinned link for this version: **https://rawcdn.githack.com/song11071696/contextcon-meko/65f686bebd0349184496a436ffe039e7a715e638/web/index.html** — commit `65f686b` holds the replay data; this README is in the following commit, whose `web/` is byte-identical (a file cannot contain its own commit's SHA; see `evidence/EVIDENCE_MAP.md`). On a first visit rawcdn.githack shows a CDN "External Content Notice" page that needs one click before the replay loads. The public replay is read-only: Live ask is only probed on `localhost`/`127.0.0.1` or with `?live=1`.
- **Live ask**: needs a small always-on Python process with an environment secret (e.g. a free-tier container/PaaS or a VM). Not deployed: each needs an account.

## Limitations (honest)

- Synthetic data, 32 tickets, one recorded run per code version (no variance estimate); 0 real LLM calls (extraction mode). LLM-call counts and prompt tokens are modelled; the baselines were not executed. LLM mode is implemented and unit-tested with a mock provider only.
- The human engineer and the re-opening customer are **simulated oracles** that know the synthetic ground truth; human time is not in the wall-time numbers.
- The grading rubric is a **keyword rubric** (regex alternatives per required fact, plus a negation guard for simple forms such as "not a 203 dpi problem" or "label_dpi has no effect"). It is a fair check in extraction mode, where text is copied verbatim; it is not a semantic grader and is not a measure of model-written replies. It was written by the same author after the original run (from the product facts, before this run); it is independent of the pipeline code, not of the author.
- 17 of 32 first replies are the simulated engineer's note (directly or via a reused learning) and pass by construction; the pipeline-only figure is 13/15.
- **Live mode** (`app/server.py`, `nevertwice.py ask`; needs the local server and a Meko key) has no engineer and no re-opening customer. It **saves doc-extracted answers as learnings**, tagged `[unverified]` / `verified=false`; confirmation of live doc-sourced learnings is not implemented; they stay unverified and are never promoted by the curator; a later live ask in the same namespace can still reuse one from memory (the reply is flagged `reused_unverified`; the reuse prompt, the decision-trace plan step and the message metadata call it an unverified docs-sourced resolution, never a verified one). A learning without a `verified` key that did not come from a harness ticket (`T-…`), e.g. an older probe learning saved before tagging existed, is treated as unverified on read (nothing is written back). The Live ask panel shows an "unverified" badge both when a docs answer is saved (`learning_unverified`) and when one is reused (`reused_unverified`). Only when no trustworthy doc passage exists (best rerank < 0.50) is the ticket queued for a person, and then nothing is written. The recorded harness run is unaffected (it always had a simulated engineer).
- Shared datapack: this run sits next to the original run's learnings (namespace-filtered, see above); a fresh datapack was not available on the free tier.
- Thresholds (`REUSE_MEMORY_MIN=0.60`, `REUSE_SHARED_MIN=0.80`, `KB_ANSWER_MIN=0.50`) were tuned on development runs of the same tickets; no held-out ticket set beyond the 6 probes.
- Promoted learnings are found by `knowledgebase_search` keyword+rerank, not by `context_search`'s KB bucket, so triage does a second search when memory misses.
- The engineering agent `claude_code:parcelly-api` is a scripted MCP call under a coding-agent namespace, not a live IDE session. No direct Postgres/YSQL use.

License: MIT.
