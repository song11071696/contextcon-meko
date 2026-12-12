# Demo video script (captions only, no voice, no music) - 164 s of segments, rendered file 173 s (last frame held)

Rendered by `scripts/render_video.py` from real screenshots of `web/` and the slides.

| # | Visual | Caption | Seconds |
|---|---|---|---|
| 1 | slide-01.png | NeverTwice: support agents that never solve the same problem twice. Built on one Meko datapack. All data is synthetic. | 7 |
| 2 | slide-02.png | Support queues are mostly repeats, yet every bot, channel and engineer re-investigates them from scratch. | 7 |
| 3 | slide-03.png | Two triage bots, a Tier-2 solver and a curator share ONE Meko datapack: memory, knowledge, conversations, artifacts. | 9 |
| 4 | slide-04.png | Each Meko surface has a job: context_search, knowledge base, memory, memory_promote, traces, artifacts, self-learning. | 9 |
| 5 | 01-overview.png | Static replay of a REAL recorded run: 32 synthetic tickets, 309 real Meko calls, 0 real LLM calls (extraction mode). Engineer and customer are simulated oracles. | 9 |
| 6 | 02-first-vs-repeat.png | Measured, first vs repeat: wall time minus hand-off polling sleeps 9.28 s -> 4.48 s (-52%). End-to-end 12.2 s -> 5.1 s, inside Meko calls 9.3 s -> 4.5 s. Reuse hits 15 of 19 repeats. | 12 |
| 7 | 02b-graded-modelled.png | Keyword rubric at first contact: 13 of 15 replies NOT written by the simulated engineer were right. The other 17 are the engineer oracle's own note and pass by construction. | 11 |
| 8 | 03-baselines.png | Modelled, not executed: estimated prompts 97% smaller than a naive all-docs agent; 7 fewer human hand-offs than modelled stateless RAG. | 9 |
| 9 | 04-trace-top.png | Judge trace: 'blank labels on 300 dpi Zebra printers' is NOT in the docs. Ticket T-102 arrives by email. | 8 |
| 10 | 05-trace-solver.png | The KB is too weak, so the (simulated) engineer solves it ONCE. Saved: memory + artifact + decision trace. Tier-1's hand-off is read last, into the reasoning trace only. | 10 |
| 11 | 06-trace-curator.png | End of day 1: the curator promotes verified learnings from agent memory to shared team knowledge (memory_promote). | 9 |
| 12 | 07-trace-reuse.png | Day 2, a DIFFERENT agent (live chat bot) gets T-201. knowledgebase_search returns the promoted fix (rerank 0.997). | 9 |
| 13 | 08-replies.png | It fetches the full write-up as an artifact and replies in 3.7 s and 5 steps (all Meko calls). No Tier-2, no human. The reply passes the rubric. | 9 |
| 14 | 09-tickets.png | Every ticket, its route, wall and Meko time, and whether the first and final reply pass the rubric. Click any ticket for each Meko call. | 9 |
| 15 | 10-reopened.png | A docs answer was wrong (EU webhook IPs). The simulated customer re-opened it; the learning was corrected in place with memory_update. | 10 |
| 16 | 11-curation.png | selflearning_verify is only a single-retrieval replay: its top hit was the ticket's own conversation. Not used as proof of learning. | 9 |
| 17 | 12-curation-2.png | Held-out paraphrases of known issues, fresh conversations: 3 of 6 reused shared learnings, 4 of 6 replies pass, 2 of 6 queued for a human. | 9 |
| 18 | slide-10.png | 43 unit tests + 13 live Meko checks + held-out probe. Ground truth isolated; key stays server-side. github.com/song11071696/contextcon-meko | 9 |
