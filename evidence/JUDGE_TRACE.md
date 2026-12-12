# Judge trace: zebra-dpi (run 20261212-133235, memory 82a1d2fa-01e4-43ec-8d96-2f8de83080f0)

First: T-102 by `nevertwice:triage-email` — 11096 ms end-to-end (8085 ms in Meko calls, 3000 ms hand-off polling sleep), 14 steps (13 Meko calls incl. 3 extra polls + 1 human hand-off), engineer = simulated oracle.
Reuse: T-201 by `nevertwice:triage-chat` (learned by `nevertwice:solver` from T-102) — 3655 ms end-to-end (3649 ms in Meko calls), 5 steps (5 Meko calls), via shared (rerank 0.997). Reply graded correct by the rubric: True.

Steps = Meko calls + human hand-offs (measured). Real LLM calls: 0 (extraction mode). Times are in UTC.

## 1. Tier-1 triage (email bot) finds nothing reusable and hands off

| # | UTC timestamp | agent | Meko tool | ms | ids |
|---|---|---|---|---|---|
| 15 | 2026-12-12T13:32:53.982+00:00 | nevertwice:triage-email | conversation_create | 372 | id=8759d1b312584f8a828c990411b495d7 |
| 16 | 2026-12-12T13:32:55.628+00:00 | nevertwice:triage-email | context_search | 1645 | id=17c3da93-94a3-4408-a6f3-d5dd44c04ebf,55ed046a-27ec-45f7-bb3e-7e1f22fa9fd3 |
| 17 | 2026-12-12T13:32:56.604+00:00 | nevertwice:triage-email | knowledgebase_search | 975 | id=4f84fed5-743e-49d9-a8ed-14f2a8b5bb53; document_id=c19c511b-3f46-4136-ba2c-8b9e82d5c15c |
| 18 | 2026-12-12T13:32:57.458+00:00 | nevertwice:triage-email | conversation_add_message | 853 | message_id=df72c7325f0bd1ad9a652ab4c6fc37e9; conversation_id=8759d1b312584f8a828c990411b495d7 |

## 2. Tier-2 solver investigates (human) and saves the learning + artifact

| # | UTC timestamp | agent | Meko tool | ms | ids |
|---|---|---|---|---|---|
| 19 | 2026-12-12T13:32:57.815+00:00 | nevertwice:solver | conversation_create | 355 | id=ad6aa9402f2c40649099cc2a0a23d242 |
| 20 | 2026-12-12T13:32:58.226+00:00 | nevertwice:solver | artifact_put | 410 | content_hash=64742157ee8bfe666b2e38a1321d69487e16d8dfe2d31b518e2db4fc739dc143 |
| 21 | 2026-12-12T13:32:58.910+00:00 | nevertwice:solver | memory_add | 684 | id=82a1d2fa-01e4-43ec-8d96-2f8de83080f0 |
| 22 | 2026-12-12T13:32:59.492+00:00 | nevertwice:solver | conversation_get | 581 | id=8759d1b312584f8a828c990411b495d7 |
| 23 | 2026-12-12T13:33:00.461+00:00 | nevertwice:solver | conversation_get | 469 | id=8759d1b312584f8a828c990411b495d7 |
| 24 | 2026-12-12T13:33:01.896+00:00 | nevertwice:solver | conversation_get | 434 | id=8759d1b312584f8a828c990411b495d7 |
| 25 | 2026-12-12T13:33:03.852+00:00 | nevertwice:solver | conversation_get | 456 | id=8759d1b312584f8a828c990411b495d7; message_id=df72c7325f0bd1ad9a652ab4c6fc37e9; conversation_id=8759d1b312584f8a828c990411b495d7 |
| 26 | 2026-12-12T13:33:04.297+00:00 | nevertwice:solver | conversation_add_message | 444 | message_id=3de04318385ea4aa97a3f287d8e8e6c0; conversation_id=ad6aa9402f2c40649099cc2a0a23d242 |
| 27 | 2026-12-12T13:33:04.705+00:00 | nevertwice:solver | track_token_usage | 407 |  |

## 3. Curator reviews learnings, promotes verified ones to shared team knowledge, replays weak searches

| # | UTC timestamp | agent | Meko tool | ms | ids |
|---|---|---|---|---|---|
| 185 | 2026-12-12T13:35:29.047+00:00 | nevertwice:curator | conversation_create | 372 | id=bc66343e70a94b1282e606f2474f828c |
| 186 | 2026-12-12T13:35:29.527+00:00 | nevertwice:curator | memory_get_all | 478 | id=1f41ae23-9530-4b10-8b13-ac2d08fdebd6,7d3796b5-b582-4e8a-9354-49ade99d23e2,764b418a-77be-4ee5-b864-76c9703d444b,730d6e28-ed3e-4a98-8663-551b3baf8bd0,fd98503f-3f2; conversation_id=fe031fae-5e82-4e32-8bc7-462023e69135,b380b14b-7208-4321-92af-2a38ffc3cd97,29bb2c05-24b2-40a3-8a42-248cd7f2bc95,d95de209-13bc-4900-9ebd-2cc15005c882,8181f8ac-4a3 |
| 187 | 2026-12-12T13:35:31.818+00:00 | nevertwice:curator | selflearning_status | 2290 | id=add_content,first_searches,add_context,rerun_test_prompts |
| 188 | 2026-12-12T13:35:32.309+00:00 | nevertwice:curator | memory_promote | 490 | inserted_ids=7d3796b5-b582-4e8a-9354-49ade99d23e2,764b418a-77be-4ee5-b864-76c9703d444b,82b51b26-938a-4543-81dd-f2e0fbe9c0ad,3ae2efa4-ebad-4203-9e24-ea03a5cd57f0,d2c88be1-f2a |
| 189 | 2026-12-12T13:35:32.898+00:00 | nevertwice:curator | selflearning_query_log | 588 | id=51852ccf-b683-44be-9395-694333ca92cf,d5802a27-32cd-4dfb-af8e-47619e151799 |
| 190 | 2026-12-12T13:35:35.758+00:00 | nevertwice:curator | selflearning_verify | 2859 | test_prompt_id=ab6ef820-9e10-45bd-82da-fa364131362d; id=8a156944-2573-6429-d90b-21a6eaf8ee8f,326c20e8-4378-f630-902f-edcb549e9f90,655f0bca-0825-a229-f66f-5ef3d964cfa1,b4f99548-c6a2-402d-aa4f-82d7592e7c6e,56068747-d10 |
| 191 | 2026-12-12T13:35:37.613+00:00 | nevertwice:curator | selflearning_verify | 1854 | test_prompt_id=283a5bbd-00d5-4bab-83d0-40a630c54e5a; id=b9827a47-5154-8566-843e-93e87c938fd8,a5139f52-7500-026c-93c2-d041d9944bcb,38a1294b-a148-293e-d780-d47ebf1be359,b6ea08bb-02e1-b2b0-2da1-07130331ce03,a4926b6d-73a |
| 192 | 2026-12-12T13:35:38.466+00:00 | nevertwice:curator | conversation_add_message | 852 | message_id=5462ac6c92ee0b65a8585c4d51409c01; conversation_id=bc66343e70a94b1282e606f2474f828c |
| 193 | 2026-12-12T13:35:39.135+00:00 | nevertwice:curator | selflearning_status | 668 | id=add_content,first_searches,add_context |

## 4. A different agent (chat bot) reuses the shared solution - no Tier-2, no human

| # | UTC timestamp | agent | Meko tool | ms | ids |
|---|---|---|---|---|---|
| 194 | 2026-12-12T13:35:39.568+00:00 | nevertwice:triage-chat | conversation_create | 424 | id=4bf6bf3dcd7041cdbdc57d4e4f7378d4 |
| 195 | 2026-12-12T13:35:40.992+00:00 | nevertwice:triage-chat | context_search | 1423 | id=e23fd09d-4e81-5634-8631-5b0d9ef5c51b,1f41ae23-9530-4b10-8b13-ac2d08fdebd6,a4926b6d-73af-4ed1-a247-d2a8dfe7909e,b4f99548-c6a2-402d-aa4f-82d7592e7c6e; document_id=3680bab9-9e19-489a-a778-e882fe18bb69 |
| 196 | 2026-12-12T13:35:41.930+00:00 | nevertwice:triage-chat | knowledgebase_search | 937 | id=4f84fed5-743e-49d9-a8ed-14f2a8b5bb53,06322470-f46e-437c-b70c-b5955b86cdb4,e23fd09d-4e81-5634-8631-5b0d9ef5c51b; document_id=c19c511b-3f46-4136-ba2c-8b9e82d5c15c,ad6aa940-2f2c-4064-9099-cc2a0a23d242,3680bab9-9e19-489a-a778-e882fe18bb69 |
| 197 | 2026-12-12T13:35:42.290+00:00 | nevertwice:triage-chat | artifact_get | 358 | content_hash=64742157ee8bfe666b2e38a1321d69487e16d8dfe2d31b518e2db4fc739dc143 |
| 198 | 2026-12-12T13:35:42.798+00:00 | nevertwice:triage-chat | conversation_add_message | 507 | message_id=9a2381345761afca3c14013afa4de223; conversation_id=4bf6bf3dcd7041cdbdc57d4e4f7378d4 |

## Replies

**T-102** (first time): Hi Bluebird Books, Root cause: our ZPL labels are rendered at 203 dpi. Zebra GK420d/ZD420/ZD620 units set to 300 dpi print a blank or tiny label. Fix: pass label_dpi=300 when creating ZPL labels (supported since API 2026-09), or switch the printer back to 203 dpi in the driver. PDF labels are not affected.

**T-201** (reused by another agent): Hi Quill Paper, we've seen this before. Root cause: our ZPL labels are rendered at 203 dpi. Zebra GK420d/ZD420/ZD620 units set to 300 dpi print a blank or tiny label. Fix: pass label_dpi=300 when creating ZPL labels (supported since API 2026-09), or switch the printer back to 203 dpi in the driver. PDF labels are not affected.
