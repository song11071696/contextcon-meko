# Judge trace: zebra-dpi (memory 255e1c4c-2643-49fc-a672-99078da9818a)

First: T-102 by `nevertwice:triage-email` - 12000 ms, 14 steps (13 Meko calls + 1 human hand-off), human=True.
Reuse: T-201 by `nevertwice:triage-chat` (learned by `nevertwice:solver`) - 3815 ms, 5 steps (5 Meko calls), via shared (rerank 0.997).

Steps = Meko calls + human hand-offs (measured). Real LLM calls in this run: 0 (extraction mode).

## 1. Tier-1 triage (email bot) finds nothing reusable and hands off

| # | UTC timestamp | agent | Meko tool | ms | ids |
|---|---|---|---|---|---|
| 14 | 2026-12-12T07:52:58.694+00:00 | nevertwice:triage-email | conversation_create | 360 | id=a050075cc69e407c846adce4ce1b6647 |
| 15 | 2026-12-12T07:52:59.962+00:00 | nevertwice:triage-email | context_search | 1267 | id=e23fd09d-4e81-5634-8631-5b0d9ef5c51b,acba2aab-203d-4e52-8ef6-29da293cf8d0; document_id=3680bab9-9e19-489a-a778-e882fe18bb69 |
| 16 | 2026-12-12T07:53:00.762+00:00 | nevertwice:triage-email | knowledgebase_search | 800 | id=e23fd09d-4e81-5634-8631-5b0d9ef5c51b; document_id=3680bab9-9e19-489a-a778-e882fe18bb69 |
| 17 | 2026-12-12T07:53:01.584+00:00 | nevertwice:triage-email | conversation_add_message | 821 | message_id=af60e1f77b6d6f38c73d2a61e186028c; conversation_id=a050075cc69e407c846adce4ce1b6647 |

## 2. Tier-2 solver investigates (human) and saves the learning + artifact

| # | UTC timestamp | agent | Meko tool | ms | ids |
|---|---|---|---|---|---|
| 18 | 2026-12-12T07:53:02.145+00:00 | nevertwice:solver | conversation_get | 560 | id=a050075cc69e407c846adce4ce1b6647 |
| 19 | 2026-12-12T07:53:04.061+00:00 | nevertwice:solver | conversation_get | 415 | id=a050075cc69e407c846adce4ce1b6647 |
| 20 | 2026-12-12T07:53:06.013+00:00 | nevertwice:solver | conversation_get | 452 | id=a050075cc69e407c846adce4ce1b6647 |
| 21 | 2026-12-12T07:53:07.955+00:00 | nevertwice:solver | conversation_get | 441 | id=a050075cc69e407c846adce4ce1b6647; message_id=af60e1f77b6d6f38c73d2a61e186028c; conversation_id=a050075cc69e407c846adce4ce1b6647 |
| 22 | 2026-12-12T07:53:08.316+00:00 | nevertwice:solver | conversation_create | 360 | id=c19c511b3f464136ba2c8b9e82d5c15c |
| 23 | 2026-12-12T07:53:08.627+00:00 | nevertwice:solver | artifact_put | 310 | content_hash=6e421a608cfe0a7ade9458f118d305d5dc290c1938fe4b5403b6024147a669d3 |
| 24 | 2026-12-12T07:53:09.181+00:00 | nevertwice:solver | memory_add | 554 | id=255e1c4c-2643-49fc-a672-99078da9818a |
| 25 | 2026-12-12T07:53:09.943+00:00 | nevertwice:solver | conversation_add_message | 761 | message_id=d214ed8c6e6e8667763378ccb7b0a525; conversation_id=c19c511b3f464136ba2c8b9e82d5c15c |
| 26 | 2026-12-12T07:53:10.334+00:00 | nevertwice:solver | track_token_usage | 389 |  |

## 3. Curator reviews learnings, promotes verified ones to shared team knowledge, replays weak searches

| # | UTC timestamp | agent | Meko tool | ms | ids |
|---|---|---|---|---|---|
| 166 | 2026-12-12T07:55:23.069+00:00 | nevertwice:curator | conversation_create | 391 | id=1b3a16e385ee4df8bd4323384ed4fe95 |
| 167 | 2026-12-12T07:55:23.608+00:00 | nevertwice:curator | memory_get_all | 538 | id=59a9e594-623c-48a0-9381-f735c1c0b107,48002d3a-29bf-4bad-9492-c51187bc54dd,95473c58-b566-4451-ac05-fe37391cce24,8648e5cc-b74b-4cd1-9ea8-726dec8463ae,b732c80f- |
| 168 | 2026-12-12T07:55:24.133+00:00 | nevertwice:curator | selflearning_status | 524 | id=add_content,first_searches,add_context,save_test_prompts |
| 169 | 2026-12-12T07:55:24.546+00:00 | nevertwice:curator | memory_promote | 412 | inserted_ids=48002d3a-29bf-4bad-9492-c51187bc54dd,b732c80f-da66-4d5a-bac1-d709ad1f7ff5,44ea93b7-b8de-433f-94b8-52f50695d30e,4c74710d-bdb9-4832-b730-98c1a831b7d2 |
| 170 | 2026-12-12T07:55:24.934+00:00 | nevertwice:curator | selflearning_query_log | 387 | id=d5802a27-32cd-4dfb-af8e-47619e151799 |
| 171 | 2026-12-12T07:55:26.475+00:00 | nevertwice:curator | selflearning_verify | 1540 | test_prompt_id=283a5bbd-00d5-4bab-83d0-40a630c54e5a; id=a5139f52-7500-026c-93c2-d041d9944bcb,95473c58-b566-4451-ac05-fe37391cce24,16299144-d6dc-4aa6-a9d0-2c495a |
| 172 | 2026-12-12T07:55:27.820+00:00 | nevertwice:curator | conversation_add_message | 1343 | message_id=68fe7ed736f943d353f1829ded31a212; conversation_id=1b3a16e385ee4df8bd4323384ed4fe95 |
| 173 | 2026-12-12T07:55:28.356+00:00 | nevertwice:curator | selflearning_status | 536 | id=add_content,first_searches,add_context |

## 4. A different agent (chat bot) reuses the shared solution - no Tier-2, no human

| # | UTC timestamp | agent | Meko tool | ms | ids |
|---|---|---|---|---|---|
| 174 | 2026-12-12T07:55:28.742+00:00 | nevertwice:triage-chat | conversation_create | 377 | id=351e39947aa647ec8c3e4ec14f2ff2c6 |
| 175 | 2026-12-12T07:55:30.121+00:00 | nevertwice:triage-chat | context_search | 1378 | id=e23fd09d-4e81-5634-8631-5b0d9ef5c51b,59a9e594-623c-48a0-9381-f735c1c0b107,16299144-d6dc-4aa6-a9d0-2c495a9d91bf,8648e5cc-b74b-4cd1-9ea8-726dec8463ae; document |
| 176 | 2026-12-12T07:55:30.992+00:00 | nevertwice:triage-chat | knowledgebase_search | 870 | id=4f84fed5-743e-49d9-a8ed-14f2a8b5bb53,e23fd09d-4e81-5634-8631-5b0d9ef5c51b; document_id=c19c511b-3f46-4136-ba2c-8b9e82d5c15c,3680bab9-9e19-489a-a778-e882fe18b |
| 177 | 2026-12-12T07:55:31.353+00:00 | nevertwice:triage-chat | artifact_get | 359 | content_hash=6e421a608cfe0a7ade9458f118d305d5dc290c1938fe4b5403b6024147a669d3 |
| 178 | 2026-12-12T07:55:32.179+00:00 | nevertwice:triage-chat | conversation_add_message | 825 | message_id=ec35f399dcc8f5fd4d5600bccbc3f5a0; conversation_id=351e39947aa647ec8c3e4ec14f2ff2c6 |

## Replies

**T-102**: Hi Bluebird Books, Root cause: our ZPL labels are rendered at 203 dpi. Zebra GK420d/ZD420/ZD620 units set to 300 dpi print a blank or tiny label. Fix: pass label_dpi=300 when creating ZPL labels (supported since API 2026-09), or switch the printer back to 203 dpi in the driver. PDF labels are not affected.

**T-201**: Hi Quill Paper, we've seen this before. Root cause: our ZPL labels are rendered at 203 dpi. Zebra GK420d/ZD420/ZD620 units set to 300 dpi print a blank or tiny label. Fix: pass label_dpi=300 when creating ZPL labels (supported since API 2026-09), or switch the printer back to 203 dpi in the driver. PDF labels are not affected.
