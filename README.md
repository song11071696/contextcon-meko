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

The first time an issue arrives it costs a full investigation. Every repeat, from any agent or channel, is answered from shared memory in a few seconds, with no Tier-2 escalation and no human.

> **All data is synthetic.** "Parcelly" (a shipping-label API), its docs, customers and the 32 tickets in `app/data/` were written for this demo. Ground truth labels are used only to grade answers and to simulate a customer re-opening a wrong answer.

## Results (real recorded run, 32 synthetic tickets, 291 real Meko calls)

Recorded run `20261212-075246` (`app/runs/run-20261212-075246.json`, replay in `web/`):

| | First occurrence (13) | Repeat (19) |
|---|---|---|
| Avg time to resolve (wall, excl. human time) | 12.7 s | **4.2 s (−67%)** |
| Avg steps (Meko calls + LLM calls + human hand-offs) | 14.2 | **6.3 (−56%)** |
| Avg prompt tokens | 182 | 133 (−27%) |
| Tier-2 escalations | 13/13 | **2/19** |
| Human hand-offs | 5 | 2 |
| Answered by reusing a learning | 0 | 17 |

Against two baselines on the same 32 tickets:

| | **NeverTwice** | Stateless RAG (no memory) | Naive (all docs + all history in every prompt) |
|---|---|---|---|
| Prompt tokens | **4,899** | 3,805 | 130,172 |
| LLM calls | 26 | 16 | 32 |
| Human hand-offs | **7** | 16 | 4* |

- **96% fewer prompt tokens** than the naive full-context agent; **9 fewer human hand-offs** than stateless RAG (which spends fewer tokens only because 16 of its tickets go to a person).
- 31/32 correct at first contact; the one wrong answer (docs only listed US webhook IPs) was re-opened, fixed by a human, and the wrong learning was **corrected in place with `memory_update`**; every later EU-webhook ticket was right.
- Self-learning: `selflearning_verify` replayed weak searches after the fixes were learned: the tracking-CSV search went **low (0.33) → high (0.87)** and the IOSS search **low (0.31) → high (0.81)**.
- *Naive's human count assumes a model that never misreads 4K-token prompts.

Full tables: `evidence/METRICS.md`. Method: prompt tokens are counted with tiktoken `cl100k_base` on the exact context each approach would send. **The recorded run used extractive mode (no LLM was called)**; set `LLM_API_KEY` to send the same prompts to any OpenAI-compatible model. Human time is not inside wall time; human hand-offs are counted separately. Meko's own `token_savings` estimate (861,000) is a flat per-search figure, reported but not used in our claims.

## Judge trace (click-through)

`web/` → **Judge trace** (also `evidence/JUDGE_TRACE.md`): the undocumented "blank labels on 300 dpi Zebra printers" issue.

1. `T-102` email → `triage-email`: `context_search` + `knowledgebase_search` find nothing reusable → hand-off written with `conversation_add_message` (reasoning + plan).
2. `solver`: `conversation_get` reads Tier-1's reasoning, KB is too weak → human engineer once → `artifact_put` write-up, `memory_add` learning (with artifact hash), decision trace + `track_token_usage`.
3. `curator` (end of day 1): `memory_get_all`, `selflearning_status`, **`memory_promote`** (private → shared), `selflearning_query_log`, `selflearning_verify` (low → high).
4. `T-201` chat → **`triage-chat`** (another agent): `knowledgebase_search` returns the promoted learning (rerank 0.997, written by `nevertwice:solver`), `artifact_get` fetches the full write-up, reply in 3.8 s / 6 steps (vs 12.0 s / 14 steps the first time) — no Tier-2, no human.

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

- **Replay UI**: any static host (the `web/` folder; works from `file://` too).
- **Live ask**: needs a small always-on Python process with an environment secret (e.g. a free-tier container/PaaS such as Render, Fly.io, Railway, Hugging Face Spaces, or a VM). Not deployed: each needs an account.

## Limitations (honest)

- Synthetic data, 32 tickets, one recorded run; no LLM was called in the recorded run (extractive answers). Live-LLM mode is implemented but not exercised here.
- The "human engineer" is simulated from fixture notes (`app/data/fixes.json`); its time is not in the wall-time numbers.
- Promoted learnings are found by `knowledgebase_search` keyword+rerank, not by `context_search`'s KB bucket (its distance floor drops them), so triage does a second search when memory misses.
- Two documented issues (IOSS, dimensional weight) still went to a human once because KB retrieval scored them weakly; thresholds (`REUSE_MEMORY_MIN=0.60`, `REUSE_SHARED_MIN=0.80`, `KB_ANSWER_MIN=0.50`) were tuned on development runs of the same tickets.
- Claude Code / Cursor connection for the engineering agent is shown as a scripted MCP call under a coding-agent namespace, not a live IDE session.

License: MIT.
