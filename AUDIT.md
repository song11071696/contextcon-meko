# Self-audit against the judging criteria

| Criterion (weight) | What we show | Evidence | Weak spots |
|---|---|---|---|
| Use of Meko (30%) | Datapack, KB (presigned upload, status, hybrid search + rerank), context_search, memory add/update/get_all/search/delete, **memory_promote** (private → shared), conversations with reasoning + plan (decision traces), conversation_get hand-off, track_token_usage, artifacts put/get, selflearning status/query_log/verify | `evidence/METRICS.md` (291 calls by tool), `evidence/JUDGE_TRACE.md`, integration log | No direct Postgres/YSQL use (not exposed on Free/MCP); projects and datapack_share not used (sharing would send a real invite e-mail) |
| Impact & usefulness (25%) | Repeat tickets: −67% time, −56% steps, Tier-2 13/13 → 2/19; 9 fewer human hand-offs than stateless RAG | run JSON, replay UI | Synthetic data only; human engineer simulated; no real helpdesk integration yet |
| Technical execution (20%) | Working pipeline against real Meko, resumable runner with lock, scrubbed logging, preview server, static replay, 15 unit + 13 integration checks | `evidence/unit-tests-output.txt`, `evidence/integration-test-output.txt` | Extractive mode in the recorded run (no LLM called); thresholds tuned on dev runs of the same tickets; integration test needed a retry because conversation reasoning is written asynchronously (attempt 1 log kept) |
| Innovation (15%) | Curator agent that promotes only human-verified or already-reused learnings; correction of wrong learnings in place; self-learning replay as proof; artifacts as the hand-off unit; engineering agent reading support learnings | trace + curation views | Pattern is close to Meko's own "collective learning" example; novelty is in the governance loop and measurements |
| Presentation (10%) | Static replay with click-through trace, 10-slide PDF, 2:40 caption-only video, README/CLEAN_START | `docs/`, `media/` | Video is screenshots + captions (no screen recording of live typing, no voice) |

Honesty notes
- Prompt-token numbers are tokenizer counts of the context each approach would send, not provider-billed tokens.
- Naive baseline's human count assumes a model that reads 4K-token prompts perfectly; stateless RAG uses the same KB gate as NeverTwice.
- Meko's own `token_savings` field (flat per-search estimate) is reported but not used for claims.
- Development runs (threshold tuning, a guess-fix bug, an aborted concurrent run) were discarded; only the final run is published. They consumed one-time Free quota and datapack slots.
