# NeverTwice — support agents that never solve the same problem twice

**ContextCon: Remember Everything (Meko by YugabyteDB) · Theme 2 "Never Solve It Twice" · also targets "Best use of shared memory"**

A support desk is three agents and a curator on **one Meko datapack**:

| Agent (Meko `agent_id`) | Job |
|---|---|
| `nevertwice:triage-email` | Tier-1 bot for the email queue (day 1) |
| `nevertwice:triage-chat` | Tier-1 bot for live chat (day 2). A *different* agent with no local state; it only knows what the datapack knows |
| `nevertwice:solver` | Tier-2: reads Tier-1's hand-off, answers from the knowledge base, or brings in a human engineer **once**. Saves every resolution as memory + a full write-up as an artifact |
| `nevertwice:curator` | Reviews learnings, promotes verified ones to **shared team knowledge**, and runs Meko's self-learning loop (status → query log → verify) |
| `claude_code:parcelly-api` | An engineer's coding agent that reads what support learned (cross-team shared memory) |

The first time an issue arrives it costs a full investigation. Repeats, from any agent or channel, are answered from memory or shared knowledge in a few seconds: in the recorded run **17 of 19 repeats were resolved without Tier-2; 2 still escalated** (T-205, T-215; reason below).

> **All data is synthetic.** "Parcelly" (a shipping-label API), its docs, customers and the 32 tickets in `app/data/` were written for this demo. Ground truth labels are used only to grade answers and to simulate a customer re-opening a wrong answer.

## Results (real recorded run, 32 synthetic tickets, 291 real Meko calls)

Recorded run `20261212-075246` (`app/runs/run-20261212-075246.json`, replay in `web/`).

> **Real LLM calls in this run: 0 (extraction mode).** Answers were extracted from Meko search results; no model was called. Every number below is marked **MEASURED** (observed in the run) or **MODELLED** (computed from the run, not executed).

| MEASURED | First occurrence (13) | Repeat (19) |
|---|---|---|
| Avg time to resolve (wall, excl. human time; contains no LLM latency) | 12.7 s | **4.2 s (−67%)** |
| Avg Meko calls per ticket | 13.15 | 5.26 (−60%) |
| Avg steps (= Meko calls + human hand-offs) | 13.54 | **5.37 (−60%)** |
| Tier-2 escalations | 13/13 | **2/19** |
| Human hand-offs (engineer simulated) | 5 | 2 |
| Answered by reusing a learning | 0 | 17 |
| Correct vs synthetic ground truth | 13/13 | 19/19 |
| Real LLM calls | 0 | 0 |

| MODELLED (not executed) | First occurrence (13) | Repeat (19) |
|---|---|---|
| LLM calls the pipeline would make in LLM mode | 9 | 17 |
| Est. prompt tokens per ticket (cl100k count of the prompt it would send) | 182.1 | 133.3 (−27%) |

**The 2 repeats that escalated** (T-205 dimensional weight, first seen T-103; T-215 IOSS, first seen T-203): in both, the earlier learning had not yet been promoted to shared knowledge (T-103's docs-sourced learning had not been reused by the end-of-day-1 curation; T-203's was written on day 2, before the next curation), `context_search` returned that learning but below the 0.60 memory-reuse threshold, and the best doc passage reranked 0.40 / 0.20, under the 0.50 docs gate, so the solver handed them to the (simulated) human engineer. Both were promoted at the end of day 2.

Modelled comparison with two baselines on the same 32 tickets. **The baselines were not executed**; their numbers are derived by rule from the same tickets:

| | **NeverTwice** | Stateless RAG (no memory) — modelled | Naive (all docs + all history in every prompt) — modelled |
|---|---|---|---|
| Est. prompt tokens (MODELLED) | **4,899** | 3,805 | 130,172 |
| LLM calls (MODELLED; real in this run: 0) | 26 | 16 | 32 |
| Human hand-offs (NeverTwice MEASURED; baselines MODELLED by rule) | **7** | 16 | 4* |

- Estimated prompts **96% smaller** than the modelled naive full-context agent; **9 fewer human hand-offs** than modelled stateless RAG (rule: hand off when the issue is undocumented or the best doc passage reranks below 0.50; its token estimate is smaller only because 16 of its tickets go to a person).
- 31/32 correct at first contact; the one wrong answer (docs only listed US webhook IPs) was re-opened, fixed by a human, and the wrong learning was **corrected in place with `memory_update`**; every later EU-webhook ticket was right.
- Self-learning: `selflearning_verify` replayed weak searches after the fixes were learned: the tracking-CSV search went **low (0.33) → high (0.87)** and the IOSS search **low (0.31) → high (0.81)**.
- *Naive's human count assumes a model that never misreads 4K-token prompts.

Full tables: `evidence/METRICS.md`. Method: prompt tokens are an estimate, counted with tiktoken `cl100k_base` on the exact context each approach would send. **The recorded run used extraction mode: 0 real LLM calls**; set `LLM_API_KEY` to send the same prompts to any OpenAI-compatible model (wall times would then include model latency). The recorded run JSON's per-ticket `steps` field was written as Meko calls + modelled LLM calls + human hand-offs; `app/export_web.py` re-derives `steps` = Meko calls + human hand-offs from the same JSON and keeps the old value as `steps_incl_modelled_llm`. Human time is not inside wall time; human hand-offs are counted separately. Meko's own `token_savings` estimate (861,000) is a flat per-search figure, reported but not used in our claims.

## Judge trace (click-through)

`web/` → **Judge trace** (also `evidence/JUDGE_TRACE.md`): the undocumented "blank labels on 300 dpi Zebra printers" issue.

1. `T-102` email → `triage-email`: `context_search` + `knowledgebase_search` find nothing reusable → hand-off written with `conversation_add_message` (reasoning + plan).
2. `solver`: `conversation_get` reads Tier-1's reasoning, KB is too weak → human engineer once → `artifact_put` write-up, `memory_add` learning (with artifact hash), decision trace + `track_token_usage`.
3. `curator` (end of day 1): `memory_get_all`, `selflearning_status`, **`memory_promote`** (private → shared), `selflearning_query_log`, `selflearning_verify` (low → high).
4. `T-201` chat → **`triage-chat`** (another agent): `knowledgebase_search` returns the promoted learning (rerank 0.997, written by `nevertwice:solver`), `artifact_get` fetches the full write-up, reply in 3.8 s / 5 steps (5 Meko calls) vs 12.0 s / 14 steps (13 Meko calls + 1 human hand-off) the first time — no Tier-2, no human.

Every call shows its sequence number, UTC timestamp, agent, latency and Meko ids (conversation, message, memory, artifact hash, search log ids).

## How Meko is used

| Meko surface | Where | Why |
|---|---|---|
| Datapack | one datapack for all agents | the shared context layer; created + described via MCP |
| Knowledge base (`knowledgebase_upload_document` via presigned S3, `knowledgebase_document_status`, `knowledgebase_search`) | setup, triage, solver | product docs, hybrid search + rerank scores gate "answer from docs" |
| `context_search` | every ticket | one call across conversations, memory and KB; `match_quality` + prompt logged to the self-learning log |
| Memory (`memory_add`, `memory_update`, `memory_get_all`, `memory_search`, `memory_delete_by_id`) | solver, curator, tests | resolutions with metadata (`fix_id`, source, artifact hash); wrong learnings corrected in place |
| **Shared memory: `memory_promote`** | curator | human-verified or already-reused learnings move from agent memory into team knowledge every member and client can read |
| Conversations (`conversation_create/add_message/get`) | all agents | per-ticket threads; **hand-off**: the solver reads Tier-1's reasoning |
| Decision traces (`reasoning`, `plan`, `metadata`, `track_token_usage`) | every turn | why each route was taken and what it cost |
| Artifacts (`artifact_put/get`) | solver → any triage agent | full resolution write-up handed over whole instead of pasted into prompts |
| Self-learning (`selflearning_status/query_log/verify`) | curator | find weak searches, add context, replay to prove the fix |

## Run it

See **CLEAN_START.md**. Short version:

```bash
pip install -r requirements.txt
# 1) static replay of the recorded run - no key, no server
open web/index.html                 # or: python -m http.server -d web 8000
# hosted, pinned to a commit (read-only, live ask off):
#   https://rawcdn.githack.com/song11071696/contextcon-meko/<SHA>/web/index.html
# 2) real pipeline (server side only)
export MEKO_API_KEY=...             # Meko Cloud > Settings > API Keys
python app/nevertwice.py setup my-nevertwice-datapack
python app/nevertwice.py run --fresh   # resumable; re-run "run" until it prints the summary
python app/export_web.py            # refresh web/data from the newest run
# 3) live ask: static UI + POST /api/ask, key stays on the server
python app/server.py --port 8080
# tests
python -m unittest discover -s tests -v       # Meko mocked
python tests/integration_meko.py              # real Meko, writes evidence/integration-*.jsonl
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

Code: `app/meko.py` (40-line MCP JSON-RPC client), `app/nevertwice.py` (agents, baselines, metrics, resumable runner), `app/server.py` (stdlib preview server), `app/judge_trace.py`, `app/export_web.py`, `web/` (static replay UI), `tests/`.

## Security

- The Meko key is read only from the server environment (`MEKO_API_KEY`). The static UI never sees it; the live path goes through `app/server.py`.
- Every recorded Meko response is scrubbed before it is logged: account/user ids, e-mails, owner names, connection strings and anything token-like are removed (`scrub()` + unit tests). The repo is grep-scanned before each commit (`scripts/secret_scan.sh`).
- The server caps input size, rate-limits `/api/ask`, never logs request bodies, and never echoes another customer's ticket text in a reused answer.

## Hosting

- **Replay UI**: any static host (the `web/` folder; works from `file://` too). Only relative paths; data loads from `data/run.js` + `data/trace.js` script tags (no `fetch`). Hosted straight from the repo via a SHA-pinned CDN: `https://rawcdn.githack.com/song11071696/contextcon-meko/<SHA>/web/index.html` (replace `<SHA>` with a full commit SHA). The public replay is read-only: Live ask is only probed on `localhost`/`127.0.0.1` or with `?live=1`.
- **Live ask**: needs a small always-on Python process with an environment secret (e.g. a free-tier container/PaaS such as Render, Fly.io, Railway, Hugging Face Spaces, or a VM). Not deployed: each needs an account.

## Limitations (honest)

- Synthetic data, 32 tickets, one recorded run; 0 real LLM calls in the recorded run (extraction mode). LLM-call counts and prompt tokens are modelled; the baselines were not executed. Live-LLM mode is implemented but not exercised here.
- The "human engineer" is simulated from fixture notes (`app/data/fixes.json`); its time is not in the wall-time numbers.
- Promoted learnings are found by `knowledgebase_search` keyword+rerank, not by `context_search`'s KB bucket (its distance floor drops them), so triage does a second search when memory misses.
- 2 of 19 repeats (T-205, T-215) still escalated, and the same two documented issues (IOSS, dimensional weight) went to a human because KB retrieval scored them weakly (0.40 / 0.20 < 0.50) and their learnings were not yet promoted; thresholds (`REUSE_MEMORY_MIN=0.60`, `REUSE_SHARED_MIN=0.80`, `KB_ANSWER_MIN=0.50`) were tuned on development runs of the same tickets.
- Claude Code / Cursor connection for the engineering agent is shown as a scripted MCP call under a coding-agent namespace, not a live IDE session.

License: MIT.
