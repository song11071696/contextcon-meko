# Clean start

Three ways to try NeverTwice, from zero.

## A. Replay only (no account, no key, ~1 minute)

```bash
git clone https://github.com/song11071696/contextcon-meko && cd contextcon-meko
# open the static replay straight from disk
xdg-open web/index.html   # macOS: open web/index.html ; Windows: start web\index.html
# or serve it
python3 -m http.server -d web 8000   # http://localhost:8000
```
Or open it hosted, no clone, pinned to a commit (read-only, Live ask off): `https://rawcdn.githack.com/song11071696/contextcon-meko/<full commit SHA>/web/index.html`. For this version: https://rawcdn.githack.com/song11071696/contextcon-meko/65f686bebd0349184496a436ffe039e7a715e638/web/index.html (commit `65f686b`; a file cannot contain its own commit's SHA, see `evidence/EVIDENCE_MAP.md`). On a first visit rawcdn.githack shows a CDN **"External Content Notice"**; click through once and the replay loads. `web/` uses only relative paths and loads its data from `data/run.js` + `data/trace.js`, so no `fetch` and no server are needed.

Read **Overview → Judge trace → Tickets → Curation**. The recorded run made **0 real LLM calls (extraction mode)**; the Overview marks every number as measured, graded or modelled. Click any ticket (or `#tickets/T-106`) to see every Meko call it made and which rubric facts its reply contains.

## B. Full pipeline on your own Meko datapack (~6 minutes)

Needs Python 3.10+ and a free Meko Cloud account (cloud.mekodata.ai → Settings → API Keys).

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # put MEKO_API_KEY there; never commit it
set -a; . ./.env; set +a
python app/nevertwice.py setup nevertwice-$(date +%s)   # creates a datapack, uploads 6 synthetic docs, waits for indexing
python eval/harness.py run --fresh --until-done          # one go (~5 min). Without --until-done it stops every 95 s
                                                         # (--budget N) and you re-run `python eval/harness.py run` to resume
python app/export_web.py                                 # puts the new run into web/data
python scripts/write_evidence.py                         # evidence/METRICS.md + evidence/JUDGE_TRACE.md
python3 -m http.server -d web 8000
```
- **Order matters for the Meko tests:** `tests/integration_meko.py` and `tests/heldout_probe.py` expect a datapack that a harness run has filled (they read `datapack_id` + `namespace` from `app/state.json`) and exit with a message otherwise.
- **Tokenizer:** prompt-size estimates use tiktoken `cl100k_base`, which downloads ~1.7 MB on first use (cache dir `TIKTOKEN_CACHE_DIR`). Offline, or with `NEVERTWICE_TOKENIZER=approx`, a regex approximation is used and the run records `tokenizer: approx`. Unit tests set `approx`, so they need no network.
- **Windows:** the run lock uses `fcntl` on Linux/macOS and `msvcrt` on Windows. Paths are OS-independent; use `set`/`$env:` instead of `export`.
- **Keys:** the Meko key is read only from `MEKO_API_KEY` (missing key: clear error; missing `app/state.json`: a message naming the command that creates it). `ALLOW_KEYLESS=1` is an explicit opt-in for setups where an outbound gateway injects the `Authorization` header (how this repo's own evidence was recorded); it is never the default.
- **Ground truth** lives only in `eval/` (labels, rubric, oracle notes). The pipeline (`app/nevertwice.py`) never reads it; the harness plugs in two simulated oracles (engineer, re-opening customer).

Quota used by one full run on Meko Free (one-time allowances): about 57 searches (32 context_search + ~25 knowledgebase_search), ~55 conversation turns (+~50 conversation creates), ~17 memory adds, 1 datapack. Running two `run` processes at once is blocked by a lock file (it would double-write the datapack).

## C. Live ask (server-side key)

```bash
set -a; . ./.env; set +a        # MEKO_API_KEY (+ MEKO_DATAPACK_ID, or app/state.json from step B)
python app/server.py --port 8080
# open http://localhost:8080 → "Live ask" appears (only on localhost/127.0.0.1 or with ?live=1); try:
#   "our new 300 dpi Zebra prints blank ZPL labels"
```
The browser only talks to `/api/ask`; the key never leaves the server. `/api/ask` is rate-limited (6/min globally by default, `ASK_PER_MINUTE`). Live mode needs this local server (or `python app/nevertwice.py ask "..."`) and a Meko key; without `MEKO_API_KEY` the client stops with a clear error.

What live mode writes (it has no simulated engineer and no re-opening customer):
- a matching learning is reused (a reused unverified learning is flagged `reused_unverified`, described as an "unverified docs-sourced resolution" in the prompt, trace plan and message metadata, and badged "unverified" in the Live ask panel; untagged learnings from non-`T-` tickets count as unverified);
- otherwise, if a doc passage reranks ≥ 0.50, the **doc-extracted answer is sent and saved as a learning**, tagged `[unverified]` (text) and `verified=false` (metadata). Confirmation of live doc-sourced learnings is not implemented; they stay unverified and are never promoted by the curator. A later live ask in the same namespace can still reuse it from memory;
- only when there is **no trustworthy doc passage** is the ticket queued for a person, and then **nothing is written** to memory.

## Tests

```bash
python -m unittest discover -s tests -v      # 56 unit tests, Meko and LLM provider mocked, no network (runs tests/live_badge_test.js too when node is installed)
python tests/integration_meko.py             # 13 real-Meko checks incl. a live ask through the server; writes evidence/integration-*.jsonl
python tests/heldout_probe.py                # 6 held-out paraphrases from fresh conversations; writes evidence/heldout-probe-*.json
```

## Notes
- Re-running against the same datapack keeps what it already learned (that is the point). For a clean comparison use a new datapack; if you cannot (Meko Free allows 10 datapacks in total, and deleted ones appeared to still count on our account), `--fresh` starts a new learnings namespace and only same-namespace learnings are reused, but older learnings still take search-result slots.
- Optional LLM: set `LLM_API_KEY` (+ `LLM_BASE_URL`, `LLM_MODEL`) to send the same prompts to an OpenAI-compatible model instead of extractive answers; provider-reported token usage is then logged with `track_token_usage`.
