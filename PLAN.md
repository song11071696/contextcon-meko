# Plan and theme choice

**Theme 2 — Never Solve It Twice (agentic support), with shared memory as the core.**

Why this theme:
- It is the clearest real problem judges can measure: repeat tickets are most of a support queue, and every one re-solved costs an engineer.
- It lets us use almost every Meko surface for a real reason (KB, context_search, memory, promote, conversations, hand-off, decision traces, artifacts, self-learning), which is 30% of the score.
- "Shared memory across agents" is the mechanism, not a bolt-on: a second triage agent and an engineering coding agent reuse what the solver learned (extra $1,000 prize).
- It needs no paid LLM or new accounts: an extractive mode keeps the demo honest and free, with an optional OpenAI-compatible LLM switch.

Rejected: Theme 1 needs two real coding agents (Claude Code / Cursor / Codex) attached to one datapack, which we cannot run in this environment; Theme 8 alone is weaker on impact. Token metrics from Theme 8 are included as measurements.

Official Theme 2 brief requirements and where they are met:
- ≥30 synthetic tickets including repeats: `app/data/tickets.json` (32; 13 first occurrences, 19 repeats/paraphrases across email and chat).
- Time-to-resolve, tokens and steps for first vs repeat: `summary.first_vs_repeat` in the run JSON, `evidence/METRICS.md`, replay UI.
- One agent reusing a solution another learned: judge trace T-102 (`solver`, via `triage-email`) → curator promote → T-201 (`triage-chat`).
