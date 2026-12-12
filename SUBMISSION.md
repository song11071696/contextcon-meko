# HackerEarth submission text (prepared, NOT submitted)

**Project title:** NeverTwice — support agents that never solve the same problem twice

**Theme:** 2. Never Solve It Twice (agentic support). Also eligible: Best use of shared memory.

**Short description (1-2 lines):**
A multi-agent support desk on one Meko datapack: the first time an issue appears it is investigated once (docs or a human engineer), saved as memory + artifact, promoted to shared team knowledge by a curator agent, and later agents answer repeats from that shared memory (15 of 19 repeats reused a learning in the recorded run; 4 still went to Tier-2).

**Description:**
Support teams re-solve the same tickets every day because each bot, channel and engineer keeps its own partial context. NeverTwice puts an email triage bot, a live-chat triage bot, a Tier-2 solver and a curator on one Meko datapack. Triage calls context_search across memory, knowledge and past conversations; if a verified learning matches it reuses it (and fetches the full write-up as an artifact). Otherwise it hands off with its reasoning; the solver answers from the knowledge base or brings in a human engineer once, then stores the fix with memory_add, artifact_put and a decision trace. The curator promotes verified learnings from agent memory to shared knowledge (memory_promote) and runs Meko's self-learning loop (status → query log → verify) to prove weak searches now succeed. When an answer is wrong and the customer re-opens, the learning is corrected in place with memory_update.

On 32 synthetic tickets (13 first occurrences, 19 repeats), recorded with 309 real Meko calls and **0 real LLM calls (extraction mode)**. Ground truth is isolated in `eval/`; the human engineer and the re-opening customer are **simulated oracles**; replies are graded on content against an independent rubric. MEASURED, first vs repeat: end-to-end wall time incl. hand-off polling 12.2 s → 5.1 s (−58%), of which time inside Meko calls 9.3 s → 4.5 s (−52%); steps (Meko calls + human hand-offs) 13.7 → 6.3 (−54%; −48% counting the hand-off poll once); Tier-2 13/13 → 4/19; reuse hits 15/19 repeats, each from a learning of the same true issue. GRADED: 30/32 correct at first contact, 32/32 after a simulated re-open (the 2 misses were corrected in place with memory_update). MODELLED, not executed: estimated prompts 97% smaller than a naive full-context agent; 7 fewer human hand-offs than a stateless-RAG baseline. Held-out check: 3 of 6 new paraphrases sent from fresh conversations were answered from the promoted shared learnings. A second agent (chat bot) reused a fix the solver learned from an email ticket; an engineering coding agent read the same shared learnings.

**How Meko is used:** datapack; knowledge base (presigned upload, status, hybrid search with rerank); context_search; memory_add / memory_update / memory_get_all / memory_search; memory_promote (private → shared); conversations with reasoning + plan as decision traces and conversation_get hand-off; track_token_usage; artifact_put / artifact_get; selflearning_status / query_log / verify.

**Metrics:** evidence/METRICS.md in the repo (measured: end-to-end wall time and time inside Meko calls, polling sleeps, Meko calls, steps, escalations, reuse hits; graded: first-contact and after-re-open correctness by rubric; modelled: LLM calls, estimated prompt tokens, baselines; held-out paraphrase probe; the original run recomputed). Method and caveats in README (synthetic data; extraction mode, 0 real LLM calls; baselines not executed; human time excluded; shared datapack with a namespace filter). Self-learning verify is shown as a single-retrieval replay only, not as proof of learning.

**Links:**
- Video (≤5 min, captions only, no voice): not uploaded yet — local file `dist/NeverTwice-demo.mp4` (hash in `dist/SHA256SUMS.txt`); uploading needs the owner's OK.
- Presentation: `docs/NeverTwice-slides.pdf` (in the repo)
- Demo link (read-only static replay pinned to commit fabef5c; the first visit shows a one-click CDN "External Content Notice"): https://rawcdn.githack.com/song11071696/contextcon-meko/fabef5cfb00818c113e7388344e7325d21e067a3/web/index.html — Live ask requires running `app/server.py` with a server-side key.
- Repository: https://github.com/song11071696/contextcon-meko
- Documentation: README.md, CLEAN_START.md, evidence/METRICS.md, evidence/JUDGE_TRACE.md
