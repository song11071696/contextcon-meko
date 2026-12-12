# Metrics - recorded run 20261212-075246 (datapack `nevertwice-parcelly-final`)

All tickets, customers and the Parcelly product are synthetic. Ground truth is used only for grading and to simulate a customer re-opening a wrong answer.

## First occurrence vs repeat

| | First | Repeat |
|---|---|---|
| Tickets | 13 | 19 |
| Avg wall time to resolve (ms, excl. human time) | 12699 | 4234 |
| Avg time inside Meko calls (ms) | 8187 | 3754 |
| Avg steps (Meko + LLM calls + human hand-offs) | 14.23 | 6.26 |
| Avg prompt tokens | 182.1 | 133.3 |
| Tier-2 escalations | 13 | 2 |
| Human hand-offs | 5 | 2 |
| Answered by reuse | 0 | 17 |
| LLM calls | 9 | 17 |
| Correct | 13 | 19 |

## Against baselines (same 32 tickets)

| | NeverTwice | Stateless RAG | Naive full context |
|---|---|---|---|
| Prompt tokens | 4899 | 3805 | 130172 |
| LLM calls | 26 | 16 | 32 |
| Human hand-offs | 7 | 16 | 4 |

NeverTwice: 32/32 correct after re-opens, 31/32 first-contact correct, 1 re-opened. Meko calls: 291 ({"conversation_create": 50, "context_search": 32, "knowledgebase_search": 24, "conversation_add_message": 51, "conversation_get": 60, "artifact_put": 15, "memory_add": 15, "track_token_usage": 15, "memory_update": 1, "artifact_get": 15, "memory_get_all": 2, "selflearning_status": 4, "memory_promote": 2, "selflearning_query_log": 2, "selflearning_verify": 3}).

Meko's own context_search `token_savings` estimate summed to 861,000; it is a flat per-search estimate, so it is reported but not used in our claims.

## Self-learning (Meko selflearning_*)

- end of day 1: quality 25% of 16 searches; promoted 7; verify: low->high (improved)
- end of day 2: quality 39% of 31 searches; promoted 7; verify: low->high (improved); high->high (no_change)

Engineering agent `claude_code:parcelly-api` found 4 human-verified fixes in shared knowledge: eu-webhook-ips, shopify-dup-labels, tracking-csv-utc, zebra-dpi.
