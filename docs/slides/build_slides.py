"""Render docs/NeverTwice-slides.pdf from HTML (needs playwright + chromium)."""
import asyncio, json, os, base64
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
run = json.load(open(os.path.join(ROOT, "web", "data", "run.json"), encoding="utf-8"))
S = run["summary"]; F, R = S["first_vs_repeat"]["first"], S["first_vs_repeat"]["repeat"]; N, G, V = S["nevertwice"], S["stateless_rag"], S["naive_full_context"]
PV = S["provenance"]; NO = PV["first_contact"]["not_oracle_text"]; OT = PV["first_contact"]["oracle_text"]
pct = lambda a, b: round((1 - a / b) * 100)
img = lambda n: "data:image/png;base64," + base64.b64encode(open(os.path.join(ROOT, "media", "shots", n), "rb").read()).decode()
slides = [
 f"""<h1>Never<span>Twice</span></h1><h2>Support agents that never solve the same problem twice</h2>
 <p>ContextCon: Remember Everything · Meko by YugabyteDB · Theme 2 "Never Solve It Twice" + shared memory</p>
 <p class=small>All product, customer and ticket data is synthetic.</p>""",
 """<h3>The problem</h3><ul><li>Most of a support queue is repeats, but every bot, channel and engineer keeps its own partial context.</li>
 <li>The same root cause gets investigated again and again: Tier-2 time, engineer time, tokens.</li>
 <li>Stuffing all docs and history into every prompt does not scale; stateless RAG forgets what humans already solved.</li></ul>""",
 """<h3>The idea: one datapack, learn once, reuse everywhere</h3><table><tr><th>Agent</th><th>Job</th></tr>
 <tr><td>triage-email / triage-chat</td><td>Tier-1 bots on two channels. Reuse verified learnings or hand off with reasoning</td></tr>
 <tr><td>solver</td><td>Reads the hand-off, answers from docs or brings in a human once; saves memory + artifact + decision trace</td></tr>
 <tr><td>curator</td><td>Promotes verified learnings to shared knowledge; runs Meko self-learning (status → log → verify)</td></tr>
 <tr><td>claude_code:parcelly-api</td><td>Engineering coding agent reads what support learned</td></tr></table>""",
 """<h3>Meko at the core</h3><table><tr><th>Surface</th><th>Use</th></tr>
 <tr><td>context_search</td><td>every ticket: memory + KB + past conversations in one call</td></tr>
 <tr><td>Knowledge base</td><td>presigned upload, hybrid search, rerank gates "answer from docs"</td></tr>
 <tr><td>memory_add / update / get_all</td><td>resolutions with fix id + artifact hash; wrong learnings corrected in place</td></tr>
 <tr><td><b>memory_promote</b></td><td>private agent memory → shared team knowledge</td></tr>
 <tr><td>Conversations + reasoning/plan</td><td>hand-off and decision traces; track_token_usage</td></tr>
 <tr><td>artifact_put / get</td><td>full write-ups handed between agents whole</td></tr>
 <tr><td>selflearning_status / query_log / verify</td><td>find weak searches and replay them (a single-retrieval check, not proof of learning)</td></tr></table>""",
 f"""<h3>Results: first occurrence vs repeat</h3><p class=small>Run {run['run_id']}, 32 synthetic tickets, {len(run['events'])} real Meko calls · <b>Real LLM calls: {S.get('real_llm_calls', 0)} (extraction mode)</b> · engineer/customer = simulated oracles</p>
 <table><tr><th>MEASURED</th><th>First ({F['tickets']})</th><th>Repeat ({R['tickets']})</th></tr>
 <tr><td><b>Wall time minus hand-off polling sleeps</b> (primary)</td><td>{F['avg_wall_excl_sleep_ms']/1000:.2f} s</td><td class=g>{R['avg_wall_excl_sleep_ms']/1000:.2f} s (−{pct(R['avg_wall_excl_sleep_ms'], F['avg_wall_excl_sleep_ms'])}%)</td></tr>
 <tr><td>&nbsp;&nbsp;end-to-end incl. sleeps / inside Meko calls</td><td>{F['avg_wall_ms']/1000:.2f} / {F['avg_meko_ms']/1000:.2f} s</td><td>{R['avg_wall_ms']/1000:.2f} / {R['avg_meko_ms']/1000:.2f} s</td></tr>
 <tr><td>Avg steps (Meko calls + human hand-offs)</td><td>{F['avg_steps']}</td><td class=g>{R['avg_steps']}</td></tr>
 <tr><td>Tier-2 escalations</td><td>{F['tier2_escalations']}/{F['tickets']}</td><td class=g>{R['tier2_escalations']}/{R['tickets']}</td></tr>
 <tr><td>Reuse hits (answered from a learning)</td><td>0</td><td class=g>{R['reused']}/{R['tickets']}</td></tr>
 <tr><th>GRADED at first contact (keyword rubric)</th><th colspan=2></th></tr>
 <tr><td>Replies the oracle engineer did not write</td><td colspan=2 class=g>{NO['correct']}/{NO['n']} correct</td></tr>
 <tr><td>Replies that are the oracle's note (by construction)</td><td colspan=2>{OT['correct']}/{OT['n']}</td></tr>
 <tr><th>MODELLED (not executed)</th><th></th><th></th></tr>
 <tr><td>Est. prompt tokens per ticket</td><td>{F['avg_prompt_tokens']}</td><td>{R['avg_prompt_tokens']}</td></tr></table>
 <p class=small>{R['tickets'] - R['tier2_escalations']} of {R['tickets']} repeats without Tier-2; {R['tier2_escalations']} escalated ({", ".join(x['id'] for x in S.get('repeat_escalations', []))}). Hand-off read only feeds the reasoning trace (extraction mode).</p>""",
 f"""<h3>Modelled comparison with baselines (same 32 tickets)</h3><table><tr><th></th><th>NeverTwice</th><th>Stateless RAG (modelled)</th><th>Naive full context (modelled)</th></tr>
 <tr><td>Est. prompt tokens (modelled)</td><td class=g>{N['prompt_tokens']:,}</td><td>{G['prompt_tokens']:,}</td><td>{V['prompt_tokens']:,}</td></tr>
 <tr><td>LLM calls (modelled; real: {N.get('real_llm_calls', 0)})</td><td>{N['llm_calls']}</td><td>{G['llm_calls']}</td><td>{V['llm_calls']}</td></tr>
 <tr><td>Human hand-offs (NeverTwice measured; baselines by rule)</td><td class=g>{N['human_escalations']}</td><td>{G['human_escalations']}</td><td>{V['human_escalations']}</td></tr></table>
 <ul><li>Estimated prompts {round((1 - N['prompt_tokens'] / V['prompt_tokens']) * 100)}% smaller than the modelled naive agent; {G['human_escalations'] - N['human_escalations']} fewer human hand-offs than modelled stateless RAG</li><li>{NO['correct']}/{NO['n']} replies not written by the oracle correct at first contact (keyword rubric); the {NO['n'] - NO['correct']} misses were re-opened and corrected with memory_update</li></ul>
 <p class=small>Baselines were not executed. Prompt tokens = tokenizer count of the prompt each approach would send; nothing was sent to a model.</p>""",
 f"""<h3>Judge trace: learn once, reuse by another agent</h3><img src="{img('04-trace-top.png')}">""",
 f"""<h3>Promote to shared, then cross-agent reuse</h3><div class=two><img src="{img('06-trace-curator.png')}"><img src="{img('07-trace-reuse.png')}"></div>""",
 f"""<h3>Correction in place, and honest self-learning</h3><div class=two><img src="{img('10-reopened.png')}"><img src="{img('11-curation.png')}"></div>
 <p class=small>selflearning_verify is a single-retrieval replay: its top hit was the ticket's own stored conversation and the quality score did not move. Held-out paraphrases of known issues (fresh conversations): 3/6 reused shared learnings, 4/6 replies pass the rubric, 2/6 queued for a human.</p>""",
 """<h3>Built to be checked</h3><ul><li>Static replay of the real run: every Meko call with timestamp, agent and ids</li>
 <li>Ground truth isolated in eval/: rubric grader, labelled oracles; the pipeline never sees labels</li>
 <li>43 unit tests (Meko + LLM provider mocked) + 13-check live integration test + 6 held-out probes, scrubbed evidence logs</li>
 <li>Key stays server-side; responses scrubbed of account ids; secret scan before commit</li>
 <li>Limits: synthetic data, simulated oracle engineer/customer (17/32 replies are oracle text), keyword rubric (not semantic), shared datapack, thresholds tuned on dev runs, 0 real LLM calls</li></ul>
 <h3>Next</h3><ul><li>Plug in Zendesk/Intercom webhooks; LLM mode on by default</li><li>Datapack sharing per team; Claude Code / Cursor engineers on the same datapack</li></ul>
 <p class=small>github.com/song11071696/contextcon-meko · MIT</p>""",
]
css = """@page{size:1280px 720px;margin:0}body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}
.s{width:1280px;height:720px;box-sizing:border-box;padding:56px 72px;background:#0e1116;color:#e6edf3;page-break-after:always;overflow:hidden;position:relative}
h1{font-size:88px;margin:140px 0 10px}h1 span,.g{color:#3fb950}h2{font-size:34px;font-weight:500;color:#c9d1d9}h3{font-size:36px;margin:0 0 22px;color:#58a6ff}
p,li{font-size:24px;line-height:1.45}.small{font-size:17px;color:#8b949e}table{border-collapse:collapse;width:100%;font-size:21px}td,th{color:#e6edf3;border-bottom:1px solid #30363d;padding:9px 12px;text-align:left}th{color:#8b949e !important}
img{max-width:100%;max-height:560px;border:1px solid #30363d;border-radius:8px}.two{display:flex;gap:16px}.two img{width:50%}
.n{position:absolute;bottom:20px;right:36px;color:#8b949e;font-size:15px}"""
html = f"<!doctype html><html><head><meta charset=utf-8><style>{css}</style></head><body>" + "".join(f"<div class=s>{s}<div class=n>{i+1}/{len(slides)}</div></div>" for i, s in enumerate(slides)) + "</body></html>"
open(os.path.join(ROOT, "docs", "slides", "slides.html"), "w", encoding="utf-8").write(html)
async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        await pg.set_content(html); await pg.wait_for_timeout(500)
        await pg.pdf(path=os.path.join(ROOT, "docs", "NeverTwice-slides.pdf"), width="1280px", height="720px", print_background=True)
        await pg.set_viewport_size({"width": 1280, "height": 720})
        frames = os.path.join(ROOT, "media", "video", "frames"); os.makedirs(frames, exist_ok=True)
        els = await pg.query_selector_all("div.s")
        for i, el in enumerate(els):   # PNG per slide for the caption video
            await el.screenshot(path=os.path.join(frames, f"slide-{i+1:02d}.png"))
        await b.close()
asyncio.run(main())
print("ok", len(slides), "slides")
