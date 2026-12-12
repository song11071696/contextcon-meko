# HackerEarth submission text (prepared, NOT submitted)

**Project title:** NeverTwice — support agents that never solve the same problem twice

**Theme:** 2. Never Solve It Twice (agentic support). Also eligible: Best use of shared memory.

**Short description (1-2 lines):**
A multi-agent support desk on one Meko datapack: the first time an issue appears it is investigated once (docs or a human engineer), saved as memory + artifact, promoted to shared team knowledge by a curator agent, and every later agent answers repeats in seconds.

**Description:**
Support teams re-solve the same tickets every day because each bot, channel and engineer keeps its own partial context. NeverTwice puts an email triage bot, a live-chat triage bot, a Tier-2 solver and a curator on one Meko datapack. Triage calls context_search across memory, knowledge and past conversations; if a verified learning matches it reuses it (and fetches the full write-up as an artifact). Otherwise it hands off with its reasoning; the solver answers from the knowledge base or brings in a human engineer once, then stores the fix with memory_add, artifact_put and a decision trace. The curator promotes verified learnings from agent memory to shared knowledge (memory_promote) and runs Meko's self-learning loop (status → query log → verify) to prove weak searches now succeed. When an answer is wrong and the customer re-opens, the learning is corrected in place with memory_update.

On 32 synthetic tickets (13 first occurrences, 19 repeats, recorded with 291 real Meko calls): repeats resolved in 4.2 s vs 12.7 s (−67%), 6.3 vs 14.2 steps (−56%), 2/19 Tier-2 escalations vs 13/13; 96% fewer prompt tokens than a naive full-context agent and 9 fewer human hand-offs than stateless RAG. A second agent (chat bot) reused a fix the solver learned from an email ticket; an engineering coding agent read the same shared learnings.

**How Meko is used:** datapack; knowledge base (presigned upload, status, hybrid search with rerank); context_search; memory_add / memory_update / memory_get_all / memory_search; memory_promote (private → shared); conversations with reasoning + plan as decision traces and conversation_get hand-off; track_token_usage; artifact_put / artifact_get; selflearning_status / query_log / verify.

**Metrics:** evidence/METRICS.md in the repo (first vs repeat time, steps, tokens; baselines; self-learning before/after). Method and caveats in README (synthetic data; extractive mode, no LLM called in the recorded run; human time excluded and counted separately).

**Links (placeholders):**
- Video (≤5 min, captions only): <YOUTUBE_URL>
- Presentation: upload `docs/NeverTwice-slides.pdf`
- Demo link: <STATIC_REPLAY_URL> (static `web/` folder) — live ask requires running `app/server.py` with a server-side key
- Repository: https://github.com/song11071696/contextcon-meko
- Documentation: README.md, CLEAN_START.md, evidence/METRICS.md, evidence/JUDGE_TRACE.md
