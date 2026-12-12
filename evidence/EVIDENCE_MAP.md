# Evidence map (fix round 4)

A file cannot contain the SHA of the commit it is in, so evidence is produced on one commit and committed in the next. Fix rounds 3 and 4 made **no new Meko run** and **no LLM call** (Meko calls: 0 in each); every number is recomputed or relabelled from the frozen run 20261212-133235.

| Commit | What it is |
|---|---|
| `acdbbd4744712c9fbf754e69b378ab24d592f549` | Fix-round-2 code; the frozen run 20261212-133235 was recorded on it. |
| `fabef5cfb00818c113e7388344e7325d21e067a3` | Fix-round-2 run + docs; curator `since` fix; integration test + held-out probe evidence were produced on it. |
| `9d21f2f91ac9426d95910e91cdfb29e02b841d33` | Fix-round-2 evidence (re-audited by AWS Quick: PASS WITH FIXES). |
| `65f686bebd0349184496a436ffe039e7a715e638` | Fix-round-3 code + docs: provenance, keyword rubric with negation guard, primary latency metric, live unverified learnings, LOWs; regenerated `web/` (replay), slides PDF, video script. **Pinned replay** and pinned slides point here. |
| `5e12a2b28223310470153dcdcdc3355e16eecedb` | Owner-review fix: `Desk.confirm_learning` removed (in-process only); fresh-Desk regression test; docs. `web/` and `docs/NeverTwice-slides.pdf` byte-identical to `65f686b`. |
| `712b48bebd6201d4a26262f6ace53155b229f1f1` | Fix-round-3 evidence (re-audited by AWS Quick: PASS WITH FIXES, M1/M2 + LOWs). |
| `6156d879c4c9a7d6b9843f33b693a052a29dc382` | Fix-round-4 code + docs: unverified-reuse wording/metadata, L1 read-side rule, Live ask badge, write_evidence f-string, compat tests, wording, utf-8, video SHA scope. `web/data/*`, `app/runs/*`, slides PDF byte-identical to `712b48b`. |
| next commit (this file) | Evidence produced on `6156d87`; this map; AUDIT changelog. No code change. |

| Evidence file | Produced on | Notes |
|---|---|---|
| `app/runs/run-20261212-133235.json` | `acdbbd4` (run JSON `code_commit`, then taken from an env variable) | Frozen; not modified. 309 Meko calls, 0 LLM calls. |
| `web/data/*`, `evidence/judge_trace.json` | `65f686b` (`app/export_web.py`, no Meko calls) | Re-derived from the frozen run; adds `summary.provenance` and fact `status` fields; all measured values and grades unchanged. |
| `evidence/METRICS.md`, `evidence/JUDGE_TRACE.md` | `65f686b` (`scripts/write_evidence.py`, no Meko calls) | Provenance table, rubric re-grade (frozen replies, not a new run: 30/32→30/32, 32/32→32/32; original run 28→28, 29→29; probe 4/6→4/6), primary latency 9.28→4.48 s. |
| `evidence/unit-tests-output.txt` | `6156d87` | Raw `python -m unittest discover -s tests -v 2>&1`: 56 tests OK (Python 3.12), every test name listed; plus `node tests/live_badge_test.js` (6 checks). |
| `evidence/write-evidence-run.txt` | `6156d87` | `scripts/write_evidence.py` under CPython 3.10.22, 3.11.18, 3.12.16: METRICS.md and JUDGE_TRACE.md byte-identical to the committed files; 56 unit tests also pass on 3.10 and 3.11. |
| `evidence/secret-scan.txt` | `6156d87` | Clean (81 files). |
| `evidence/rawcdn-check-65f686b.txt` | `65f686b` | curl of the pinned rawcdn URL: index.html, app.js, style.css, data/run.js, data/trace.js all HTTP 200 and SHA-256 equal to the repo files. Not rendered in a browser (the sandbox browser could not reach the CDN). |
| `evidence/integration-20261212T134702Z.jsonl`, `evidence/integration-test-output.txt` | `fabef5c` | Real-Meko checks, not re-run this round (0 Meko calls). |
| `evidence/heldout-probe-20261212T134739Z.json`, `evidence/heldout-probe-output.txt` | `fabef5c` | Not re-run. Re-read: 3/6 reused (learnings from T-114, T-102, T-105, all oracle-written), 4/6 reply bodies pass, 2/6 queued for a human, 1/6 docs. Its `reused_from_this_namespace` field predates the round-3 namespace check. |
| `evidence/integration-20261212T133736Z.jsonl`, `evidence/heldout-probe-20261212T133835Z.json` | `acdbbd4` | Kept for comparison. |
| `app/runs/run-20261212-075246.json` | original run | Only recomputed ("recomputed from run 20261212-075246 at 90c9c2f"). |
| `docs/VIDEO_RELEASE.md` | video rendered at `65f686b` | SHA-256 `2e6201ff…afe4` of the local master file (identifies the uploaded source file only; YouTube re-encodes), 173.0 s. Not uploaded. |
| `evidence/archive-90c9c2f/*` | `d70e6e6`/`90c9c2f` | Superseded. |
