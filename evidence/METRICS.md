# Metrics — run 20261212-133235 (namespace `run-20261212-133235`, datapack `nevertwice-parcelly-final`)

Recorded by `eval/harness.py` on code commit `acdbbd4744712c9fbf754e69b378ab24d592f549`. All tickets, customers and the Parcelly product are synthetic. **Real LLM calls: 0 (extraction mode).** 309 real Meko calls.

Labels: **MEASURED** = observed in the run. **GRADED** = reply body judged by `eval/grader.py` against `eval/rubric.json` (required key facts per issue; fix labels are never consulted). **MODELLED** = computed from the run, not executed. **ORACLE** = a simulated human that knows the synthetic ground truth: the human engineer (`eval/oracle_engineer.json`) and the customer who re-opens a reply that fails the rubric.

## First occurrence vs repeat (this run)

| MEASURED / GRADED (MODELLED rows marked) | First occurrence | Repeat | Change |
|---|---|---|---|
| Tickets | 13 | 19 |  |
| **End-to-end wall time** per ticket, incl. hand-off polling (excl. human time; no LLM latency) | 12.17 s | 5.11 s | −58% |
|   of which inside Meko API calls | 9.26 s | 4.46 s | −52% |
|   of which hand-off polling sleeps | 2.88 s | 0.63 s |  |
|   of which other (local work, gaps) | 0.02 s | 0.02 s |  |
| Wall time excl. polling sleeps | 9.28 s | 4.48 s | −52% |
| Avg Meko calls per ticket (incl. polls) | 13.23 | 6.11 | −54% |
|   of which hand-off polls (conversation_get) / extra polls beyond one read | 3.92 / 2.92 | 0.84 / 0.63 |  |
| **Avg steps** (= Meko calls + human hand-offs) | 13.69 | 6.26 | −54% |
| Avg steps counting the hand-off poll as one step | 10.77 | 5.63 | −48% |
| Tier-2 escalations | 13/13 | 4/19 |  |
| Human hand-offs (engineer = simulated oracle; incl. re-opens) | 6 | 3 |  |
| **Reuse hits** (answered from a learning) | 0 | 15/19 |  |
|   reused learning came from a ticket with the same true issue | 0 | 15/15 |  |
| **Correct at first contact** (reply body vs rubric) | 11/13 | 19/19 |  |
| Correct after a simulated re-open | 13/13 | 19/19 |  |
| Re-opened by the simulated customer | 2 | 0 |  |
| Real LLM calls | 0 | 0 |  |
| MODELLED: LLM calls in LLM mode | 9 | 16 |  |
| MODELLED: est. prompt tokens per ticket | 156.5 | 127.6 | −18% |

How to read the time rows: the end-to-end wall time is what a merchant would wait (minus human time). Part of it is the solver polling `conversation_get` until Meko has written Tier-1's hand-off turn (an asynchronous write that became readable ~3-5 s after it was sent). In this run the solver reads the hand-off after its own work and polls with a 0.5/1.0/1.5/2.0 s back-off; the sleep and the extra polls are shown separately so the Meko-only change is not mistaken for an end-to-end change.

4 of 19 repeats still went to Tier-2: T-110 (webhook-raw-body, first seen T-101): answered from docs (best passage rerank 0.997), no human; 1 older-run learning(s) above threshold refused by the namespace filter; T-113 (ratelimit-429, first seen T-107): simulated engineer; best document passage returned 0 (no document passage among the returned results); T-205 (rates-dim-weight, first seen T-103): simulated engineer; best document passage returned 0.398; 1 older-run learning(s) above threshold refused by the namespace filter; T-215 (eu-ioss, first seen T-203): simulated engineer; best document passage returned 0 (no document passage among the returned results); 2 older-run learning(s) above threshold refused by the namespace filter. In each case this run's own learning for that issue was not yet promoted to shared knowledge and was not returned above the 0.60 memory threshold.

## Modelled comparison with baselines (same 32 tickets, not executed)

| | NeverTwice | Stateless RAG (modelled) | Naive full context (modelled) |
|---|---|---|---|
| Est. prompt tokens (MODELLED) | 4,458 | 3,805 | 128,111 |
| LLM calls (MODELLED; real: 0) | 25 | 16 | 32 |
| Human hand-offs (NeverTwice MEASURED incl. 2 re-opens; baselines by rule) | 9 | 16 | 4 |

Baseline rules: stateless RAG hands off when the issue is undocumented (ground-truth flag) or the best doc passage reranks below 0.50, otherwise one call with the top-3 doc chunks; naive sends all docs + all previous tickets every time, human only on the first occurrence of an undocumented issue (assumes a model that never misreads the long prompt).

Totals: reuse hits 15/32 (all repeats: 15/19), first-contact correct 30/32, correct after re-open 32/32, re-opened 2. Meko calls by tool: {"conversation_create": 52, "context_search": 32, "knowledgebase_search": 25, "conversation_add_message": 54, "artifact_put": 17, "memory_add": 17, "conversation_get": 67, "track_token_usage": 17, "memory_update": 2, "artifact_get": 12, "memory_get_all": 2, "selflearning_status": 4, "memory_promote": 2, "selflearning_query_log": 2, "selflearning_verify": 4}.

## Shared datapack, namespace and contamination

Meko Free allows 10 datapacks and all 10 are used, so this run shares datapack `nevertwice-parcelly-final` with the original run 20261212-075246 (same 32 ticket texts, its 16 memories and 14 promoted learnings). A clean first-time run on an empty datapack was not possible. Instead every learning of this run is tagged `[ns:run-20261212-133235]` and only same-namespace learnings are reused. Measured contamination: 19 of 32 tickets got at least one older-run learning above a reuse threshold (22 refused in total). Older learnings still occupy search result slots and the datapack-wide self-learning log, so retrieval ranks and quality scores are not those of an empty datapack.

## Self-learning (what it does and does not show)

- end of day 1: Meko quality 62% of 53 searches before → 62% of 53 after the pass (datapack-wide, includes the earlier run's searches); promoted 7.
  - `selflearning_verify` replay of "Lots of our parcels to France and Italy are refused by customers who w…": high 0.8129 → high 0.8129 (no_change); top hits: conversation 0.81, conversation 0.69
  - `selflearning_verify` replay of "The tracking CSV export shows every scan time shifted by one hour comp…": high 0.8705 → high 0.9385 (improved); top hits: conversation 0.94, conversation 0.87
- end of day 2: Meko quality 71% of 68 searches before → 71% of 69 after the pass (datapack-wide, includes the earlier run's searches); promoted 7.
  - `selflearning_verify` replay of "Lots of our parcels to France and Italy are refused by customers who w…": high 0.8129 → high 0.8654 (improved); top hits: conversation 0.87, conversation 0.81
  - `selflearning_verify` replay of "The tracking CSV export shows every scan time shifted by one hour comp…": high 0.9385 → high 0.9385 (no_change); top hits: conversation 0.94, conversation 0.87

`selflearning_verify` is a **single-retrieval replay** of one logged query. In both runs the top hit after the replay was a stored **conversation** turn whose text is the ticket itself, not the promoted learning, and the overall quality score did not move within a curation pass (original run: 25%→25% and 39%→39%; this run: see above). So it is not evidence that the system learned; the independent check is the held-out probe below.

## Held-out paraphrase probe (fresh conversations, wording not in the 32 tickets)

`tests/heldout_probe.py` on commit `fabef5cfb00818c113e7388344e7325d21e067a3`, namespace `run-20261212-133235`, live pipeline (no oracle: an issue the KB cannot answer is queued for a person and nothing unverified is saved; a docs answer is saved as a docs-sourced learning, as in live use). 40 Meko calls.

| Probe | True issue | Route | Reused learning from | Score | Reply correct (rubric) |
|---|---|---|---|---|---|
| PROBE-1 | tracking-csv-utc | reuse / shared | T-114 | 0.813 | True |
| PROBE-2 | eu-ioss | escalate / human-pending | - | - | False |
| PROBE-3 | zebra-dpi | reuse / shared | T-102 | 0.808 | True |
| PROBE-4 | shopify-dup-labels | reuse / shared | T-105 | 0.96 | True |
| PROBE-5 | eu-webhook-ips | escalate / human-pending | - | - | False |
| PROBE-6 | auth-clock-skew | escalate / kb | - | - | True |

Result: 3/6 paraphrases were answered by reusing a shared learning of this run (from a new conversation, not the original ticket's), 4/6 replies pass the rubric. The 3 others were not reused (queued for a person, or answered from docs).

## Original run 20261212-075246 — recomputed from run 20261212-075246 at 90c9c2f (not re-run)

Same recorded JSON, re-derived with the code of this commit. Polling is reconstructed from the logged `conversation_get` events and that code's fixed 1.5 s sleeps (4 polls, 3 sleeps per escalation). Grades are recomputed with the rubric on the stored reply text.

| RECOMPUTED (original run) | First occurrence | Repeat | Change |
|---|---|---|---|
| Tickets | 13 | 19 |  |
| **End-to-end wall time** per ticket, incl. hand-off polling (excl. human time; no LLM latency) | 12.70 s | 4.23 s | −67% |
|   of which inside Meko API calls | 8.19 s | 3.75 s | −54% |
|   of which hand-off polling sleeps | 4.50 s | 0.47 s |  |
|   of which other (local work, gaps) | 0.01 s | 0.01 s |  |
| Wall time excl. polling sleeps | 8.20 s | 3.76 s | −54% |
| Avg Meko calls per ticket (incl. polls) | 13.15 | 5.26 | −60% |
|   of which hand-off polls (conversation_get) / extra polls beyond one read | 4.0 / 3.0 | 0.42 / 0.32 |  |
| **Avg steps** (= Meko calls + human hand-offs) | 13.54 | 5.37 | −60% |
| Avg steps counting the hand-off poll as one step | 10.54 | 5.05 | −52% |
| Tier-2 escalations | 13/13 | 2/19 |  |
| Human hand-offs (engineer = simulated oracle; incl. re-opens) | 5 | 2 |  |
| **Reuse hits** (answered from a learning) | 0 | 17/19 |  |
|   reused learning came from a ticket with the same true issue | 0 | 17/17 |  |
| **Correct at first contact** (reply body vs rubric) | 11/13 | 17/19 |  |
| Correct after a simulated re-open | 12/13 | 17/19 |  |
| Re-opened by the simulated customer | 1 | 0 |  |
| Real LLM calls | 0 | 0 |  |
| MODELLED: LLM calls in LLM mode | 9 | 17 |  |
| MODELLED: est. prompt tokens per ticket | 182.1 | 133.3 | −27% |

With the sleeps and extra polls removed the original first→repeat drop is −54% Meko time (8.19 s → 3.75 s) and −52% steps, not the −67% / −60% previously headlined. The original "31/32 first contact, 32/32 after re-open" was a **fix-label match** (the grader compared the label read back from memory with the ground truth); on reply content it is 28/32 at first contact and 29/32 after re-open (the webhook-signature reply omitted the root cause and was reused twice). That label-match number is withdrawn from the headline copy.

