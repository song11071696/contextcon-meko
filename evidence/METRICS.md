# Metrics - recorded run 20261212-075246 (datapack `nevertwice-parcelly-final`)

All tickets, customers and the Parcelly product are synthetic. Ground truth is used only for grading and to simulate a customer re-opening a wrong answer.

**Real LLM calls in this run: 0 (extraction mode).** Answers were extracted from Meko search results; no model was called. MEASURED = observed in the recorded run. MODELLED = computed from the run's own data, not executed.

## First occurrence vs repeat

| MEASURED | First | Repeat |
|---|---|---|
| Tickets | 13 | 19 |
| Avg wall time to resolve (ms, excl. human time; contains no LLM latency) | 12699 | 4234 |
| Avg time inside Meko calls (ms) | 8187 | 3754 |
| Avg Meko calls per ticket | 13.15 | 5.26 |
| Avg steps (= Meko calls + human hand-offs) | 13.54 | 5.37 |
| Tier-2 escalations | 13 | 2 |
| Human hand-offs (engineer simulated from fixture notes) | 5 | 2 |
| Answered by reuse | 0 | 17 |
| Correct (vs synthetic ground truth) | 13 | 19 |
| Real LLM calls | 0 | 0 |

| MODELLED (not executed) | First | Repeat |
|---|---|---|
| LLM calls the pipeline would make in LLM mode | 9 | 17 |
| Est. prompt tokens per ticket (cl100k count of the prompt it would send) | 182.1 | 133.3 |
| Avg steps incl. modelled LLM calls (old `steps` field in the run JSON) | 14.23 | 6.26 |

17 of 19 repeats were resolved without Tier-2; 2 escalated:
- T-205 (rates-dim-weight, first seen T-103, answered from docs) and T-215 (eu-ioss, first seen T-203, human).
- In both, the earlier learning was not yet promoted to shared knowledge (promoted only at the end-of-day-2 curation), `context_search` returned it but below the 0.60 memory-reuse threshold, and the best doc passage reranked 0.398 / 0.205, under the 0.50 docs gate, so the solver routed them to the simulated human engineer.

Derivation: `app/export_web.py` calls `relabel()` in `app/nevertwice.py` on `app/runs/run-20261212-075246.json` (unchanged). Per ticket: `steps = meko_calls + (1 if human)`; `modelled_llm_calls = llm_calls`; `real_llm_calls = 0` because `llm_mode` is false. No Meko or LLM call was made to produce these numbers.

## Modelled comparison with baselines (same 32 tickets)

The two baselines were **not executed**. Their prompt tokens, LLM calls and human hand-offs are derived by rule from the same 32 tickets (stateless RAG: hand off when the issue is undocumented or the best doc passage reranks below 0.50, otherwise one call with the top-3 doc chunks; naive: one call per ticket with all docs + all previous tickets, human only on the first occurrence of an undocumented issue).

| | NeverTwice | Stateless RAG (modelled) | Naive full context (modelled) |
|---|---|---|---|
| Est. prompt tokens (MODELLED) | 4899 | 3805 | 130172 |
| LLM calls (MODELLED; real: 0) | 26 | 16 | 32 |
| Human hand-offs (NeverTwice MEASURED; baselines MODELLED) | 7 | 16 | 4 |

NeverTwice (measured): 32/32 correct after re-opens, 31/32 first-contact correct, 1 re-opened. Real Meko calls: 291 ({"conversation_create": 50, "context_search": 32, "knowledgebase_search": 24, "conversation_add_message": 51, "conversation_get": 60, "artifact_put": 15, "memory_add": 15, "track_token_usage": 15, "memory_update": 1, "artifact_get": 15, "memory_get_all": 2, "selflearning_status": 4, "memory_promote": 2, "selflearning_query_log": 2, "selflearning_verify": 3}).

Meko's own context_search `token_savings` estimate summed to 861,000; it is a flat per-search estimate, so it is reported but not used in our claims.

## Self-learning (Meko selflearning_*)

- end of day 1: quality 25% of 16 searches; promoted 7; verify: low->high (improved)
- end of day 2: quality 39% of 31 searches; promoted 7; verify: low->high (improved); high->high (no_change)

Engineering agent `claude_code:parcelly-api` found 4 human-verified fixes in shared knowledge: eu-webhook-ips, shopify-dup-labels, tracking-csv-utc, zebra-dpi.
