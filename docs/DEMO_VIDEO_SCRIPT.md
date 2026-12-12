# Demo video script (captions only, no voice, no music) - 151 s

Rendered by `scripts/render_video.py` from real screenshots of `web/` and the slides.

| # | Visual | Caption | Seconds |
|---|---|---|---|
| 1 | slide-01.png | NeverTwice: support agents that never solve the same problem twice. Built on one Meko datapack. All data is synthetic. | 7 |
| 2 | slide-02.png | Support queues are mostly repeats, yet every bot, channel and engineer re-investigates them from scratch. | 7 |
| 3 | slide-03.png | Two triage bots, a Tier-2 solver and a curator share ONE Meko datapack: memory, knowledge, conversations, artifacts. | 9 |
| 4 | slide-04.png | Each Meko surface has a job: context_search, knowledge base, memory, memory_promote, traces, artifacts, self-learning. | 9 |
| 5 | 01-overview.png | Static replay of a REAL recorded run: 32 synthetic tickets, 291 real Meko tool calls, 0 real LLM calls (extraction mode). | 7 |
| 6 | 02-first-vs-repeat.png | Measured, first vs repeat: 12.7 s -> 4.2 s, 13.5 -> 5.4 steps (Meko calls + human hand-offs), Tier-2 13/13 -> 2/19 (17 of 19 repeats without Tier-2). | 10 |
| 7 | 03-baselines.png | Modelled, not executed: estimated prompts 96% smaller than a naive all-docs agent; 9 fewer human hand-offs than modelled stateless RAG. | 9 |
| 8 | 04-trace-top.png | Judge trace: 'blank labels on 300 dpi Zebra printers' is NOT in the docs. Ticket T-102 arrives by email. | 9 |
| 9 | 05-trace-solver.png | The solver reads Tier-1's hand-off, the KB is too weak, a human engineer solves it ONCE. Saved: memory + artifact + decision trace. | 10 |
| 10 | 06-trace-curator.png | End of day 1: the curator promotes verified learnings from agent memory to shared team knowledge (memory_promote). | 10 |
| 11 | 07-trace-reuse.png | Day 2, a DIFFERENT agent (live chat bot) gets T-201. knowledgebase_search returns the promoted fix (rerank 0.997). | 10 |
| 12 | 08-replies.png | It fetches the full write-up as an artifact and replies in 3.8 s and 5 steps (all Meko calls). No Tier-2, no human. | 8 |
| 13 | 09-tickets.png | Every ticket, its route and its cost. Green = reused a learning. Click any ticket to see each Meko call with ids and timestamps. | 9 |
| 14 | 10-reopened.png | One answer from the docs was wrong (EU webhook IPs). The customer re-opened; the learning was corrected in place with memory_update. | 10 |
| 15 | 11-curation.png | Self-learning: selflearning_verify replays weak searches after learning. Tracking-CSV: low 0.33 -> high 0.87. | 9 |
| 16 | 12-curation-2.png | Cross-team: an engineering coding agent reads the 4 human-verified fixes support learned, from the same datapack. | 9 |
| 17 | slide-10.png | 16 unit tests (Meko mocked) + 13 live Meko checks. Key stays server-side; logs are scrubbed. Code: github.com/song11071696/contextcon-meko | 9 |
