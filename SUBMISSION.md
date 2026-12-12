# HackerEarth submission text (prepared, NOT submitted)

**Project title:** NeverTwice — support agents that never solve the same problem twice

**Theme:** 2. Never Solve It Twice (agentic support). Also eligible: Best use of shared memory.

**Short description (1-2 lines):**
A multi-agent support desk on one Meko datapack: the first time an issue appears it is investigated once (docs or a human engineer), saved as memory + artifact, promoted to shared team knowledge by a curator agent, and later agents answer repeats in seconds (17 of 19 repeats in the recorded run; 2 escalated).

**Description:**
Support teams re-solve the same tickets every day because each bot, channel and engineer keeps its own partial context. NeverTwice puts an email triage bot, a live-chat triage bot, a Tier-2 solver and a curator on one Meko datapack. Triage calls context_search across memory, knowledge and past conversations; if a verified learning matches it reuses it (and fetches the full write-up as an artifact). Otherwise it hands off with its reasoning; the solver answers from the knowledge base or brings in a human engineer once, then stores the fix with memory_add, artifact_put and a decision trace. The curator promotes verified learnings from agent memory to shared knowledge (memory_promote) and runs Meko's self-learning loop (status → query log → verify) to prove weak searches now succeed. When an answer is wrong and the customer re-opens, the learning is corrected in place with memory_update.

On 32 synthetic tickets (13 first occurrences, 19 repeats, recorded with 291 real Meko calls and 0 real LLM calls, extraction mode). Measured: repeats resolved in 4.2 s vs 12.7 s (−67%), 5.4 vs 13.5 steps (Meko calls + human hand-offs, −60%), 2/19 Tier-2 escalations vs 13/13 (17 of 19 repeats resolved without Tier-2; the 2 escalated because their learnings were not yet promoted and docs retrieval scored 0.40 / 0.20 under the 0.50 gate). Modelled, not executed: estimated prompts 96% smaller than a naive full-context agent, and 9 fewer human hand-offs than a modelled stateless-RAG baseline. A second agent (chat bot) reused a fix the solver learned from an email ticket; an engineering coding agent read the same shared learnings.

**How Meko is used:** datapack; knowledge base (presigned upload, status, hybrid search with rerank); context_search; memory_add / memory_update / memory_get_all / memory_search; memory_promote (private → shared); conversations with reasoning + plan as decision traces and conversation_get hand-off; track_token_usage; artifact_put / artifact_get; selflearning_status / query_log / verify.

**Metrics:** evidence/METRICS.md in the repo (measured: first vs repeat time, Meko calls, steps, escalations, accuracy; modelled: LLM calls, estimated prompt tokens, baselines; self-learning before/after). Method and caveats in README (synthetic data; extraction mode, 0 real LLM calls in the recorded run; baselines not executed; human time excluded and counted separately).

**Links (placeholders):**
- Video (≤5 min, captions only): <YOUTUBE_URL>
- Presentation: upload `docs/NeverTwice-slides.pdf`
- Demo link: https://rawcdn.githack.com/song11071696/contextcon-meko/<SHA>/web/index.html (read-only static replay pinned to a commit) — live ask requires running `app/server.py` with a server-side key
- Repository: https://github.com/song11071696/contextcon-meko
- Documentation: README.md, CLEAN_START.md, evidence/METRICS.md, evidence/JUDGE_TRACE.md
