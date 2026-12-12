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
Or open it hosted, no clone, pinned to a commit (read-only, Live ask off):
`https://rawcdn.githack.com/song11071696/contextcon-meko/<SHA>/web/index.html` (replace `<SHA>` with a full commit SHA from `git log`). `web/` uses only relative paths and loads its data from `data/run.js` + `data/trace.js`, so no `fetch` and no server are needed.

Read **Overview → Judge trace → Tickets → Curation**. The recorded run made **0 real LLM calls (extraction mode)**; the Overview marks every number as measured or modelled. Click any ticket (or `#tickets/T-106`) to see every Meko call it made.

## B. Full pipeline on your own Meko datapack (~6 minutes)

Needs Python 3.10+ and a free Meko Cloud account (cloud.mekodata.ai → Settings → API Keys).

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # put MEKO_API_KEY there; never commit it
set -a; . ./.env; set +a
python app/nevertwice.py setup nevertwice-$(date +%s)   # creates a datapack, uploads 6 synthetic docs, waits for indexing
python app/nevertwice.py run --fresh                     # resumable: repeat `python app/nevertwice.py run` until the summary prints
python app/export_web.py                                 # puts the new run into web/data
python3 -m http.server -d web 8000
```
Quota used by one full run on Meko Free (one-time allowances): about 56 KB searches (32 context_search + 24 knowledgebase_search), 50-100 conversation turns, ~16 memory adds, 1 datapack. Running two `run` processes at once is blocked by a lock file (it would double-write the datapack).

## C. Live ask (server-side key)

```bash
set -a; . ./.env; set +a        # MEKO_API_KEY (+ MEKO_DATAPACK_ID, or app/state.json from step B)
python app/server.py --port 8080
# open http://localhost:8080 → "Live ask" appears (only on localhost/127.0.0.1 or with ?live=1); try:
#   "our new 300 dpi Zebra prints blank ZPL labels"
```
The browser only talks to `/api/ask`; the key never leaves the server. `/api/ask` is rate-limited (6/min by default, `ASK_PER_MINUTE`).

## Tests

```bash
python -m unittest discover -s tests -v      # 16 unit tests, Meko mocked, no network
python tests/integration_meko.py             # 13 real-Meko checks incl. a live ask through the server; writes evidence/integration-*.jsonl
```

## Notes
- Re-running against the same datapack keeps what it already learned (that is the point); for a clean comparison use a new datapack. Meko Free allows 10 datapacks in total, and deleted datapacks appeared to still count on our account.
- Optional LLM: set `LLM_API_KEY` (+ `LLM_BASE_URL`, `LLM_MODEL`) to send the same prompts to an OpenAI-compatible model instead of extractive answers.
