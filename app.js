(async function () {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  // data comes from data/run.js + data/trace.js (plain <script> tags, relative paths): no fetch, works from file:// and any static/CDN host
  const RUN = window.RUN, TRACE = window.TRACE;
  if (!RUN || !TRACE) { document.querySelector("main").insertAdjacentHTML("afterbegin", "<p class='bad'>data/run.js or data/trace.js did not load.</p>"); return; }
  const S = RUN.summary, fvr = S.first_vs_repeat;
  const title = (f) => (RUN.fixes_title || {})[f] || f || "-";
  const pill = (r) => r.route === "reuse" ? `<span class="pill reuse">reuse &middot; ${r.via}</span>` :
    r.via === "human" ? `<span class="pill human">human (once)</span>` : `<span class="pill kb">docs (${r.via})</span>`;

  $("#runmeta").innerHTML = `Recorded run <b>${esc(RUN.run_id)}</b> on datapack <code>${esc(RUN.datapack_name)}</code> &middot; ${S.tickets} synthetic tickets &middot; ${RUN.events.length} real Meko tool calls &middot; <b>Real LLM calls in this run: ${S.real_llm_calls ?? 0}${RUN.llm_mode ? "" : " (extraction mode)"}</b>`;

  const pct = (a, b) => b ? Math.round((1 - a / b) * 100) + "%" : "-";
  const F = fvr.first, R = fvr.repeat;
  const RE = S.repeat_escalations || [];
  $("#fvr").innerHTML = `<tr><th></th><th>First occurrence</th><th>Repeat</th><th>Change</th></tr>
   <tr><td colspan="4" class="sect">MEASURED in this run</td></tr>
   <tr><td>Tickets</td><td>${F.tickets}</td><td>${R.tickets}</td><td></td></tr>
   <tr><td>Avg time to resolve (wall, excl. human time; no LLM latency, extraction mode)</td><td>${(F.avg_wall_ms/1000).toFixed(1)} s</td><td>${(R.avg_wall_ms/1000).toFixed(1)} s</td><td class="good">-${pct(R.avg_wall_ms, F.avg_wall_ms)}</td></tr>
   <tr><td>Avg Meko calls per ticket</td><td>${F.avg_meko_calls}</td><td>${R.avg_meko_calls}</td><td class="good">-${pct(R.avg_meko_calls, F.avg_meko_calls)}</td></tr>
   <tr><td>Avg steps (Meko calls + human hand-offs)</td><td>${F.avg_steps}</td><td>${R.avg_steps}</td><td class="good">-${pct(R.avg_steps, F.avg_steps)}</td></tr>
   <tr><td>Tier-2 escalations</td><td>${F.tier2_escalations} / ${F.tickets}</td><td>${R.tier2_escalations} / ${R.tickets}</td><td></td></tr>
   <tr><td>Human engineer hand-offs (engineer simulated)</td><td>${F.human_escalations}</td><td>${R.human_escalations}</td><td></td></tr>
   <tr><td>Answered by reusing a learning</td><td>${F.reused}</td><td>${R.reused}</td><td></td></tr>
   <tr><td>Correct (vs synthetic ground truth)</td><td>${F.correct} / ${F.tickets}</td><td>${R.correct} / ${R.tickets}</td><td></td></tr>
   <tr><td>Real LLM calls</td><td>${F.real_llm_calls ?? 0}</td><td>${R.real_llm_calls ?? 0}</td><td></td></tr>
   <tr><td colspan="4" class="sect">MODELLED / ESTIMATED (not executed: no model was called)</td></tr>
   <tr><td>LLM calls the pipeline would make in LLM mode</td><td>${F.llm_calls}</td><td>${R.llm_calls}</td><td></td></tr>
   <tr><td>Est. prompt tokens per ticket (cl100k count of the prompt it would send)</td><td>${F.avg_prompt_tokens}</td><td>${R.avg_prompt_tokens}</td><td>-${pct(R.avg_prompt_tokens, F.avg_prompt_tokens)}</td></tr>
   <tr><td colspan="4" class="note">${R.tickets - R.tier2_escalations} of ${R.tickets} repeats were resolved without Tier-2; ${R.tier2_escalations} escalated${RE.length ? ": " + RE.map((x) => `${x.id} (${esc(title(x.fix))}, first seen ${x.first_seen})`).join(", ") + ". In both, the earlier learning was not yet promoted to shared knowledge and its memory scored below the 0.60 reuse threshold, and the best doc passage reranked " + RE.map((x) => x.best_doc_rerank.toFixed(2)).join(" / ") + " (< 0.50 docs gate), so the solver handed them to the (simulated) human engineer" : ""}.</td></tr>`;
  const N = S.nevertwice, G = S.stateless_rag, V = S.naive_full_context;
  $("#base").innerHTML = `<tr><th></th><th>NeverTwice (Meko)</th><th>Stateless RAG (no memory) &mdash; modelled</th><th>Naive: all docs + all history in prompt &mdash; modelled</th></tr>
   <tr><td>Est. prompt tokens, 32 tickets (MODELLED: size of the prompts each approach would send)</td><td class="good">${N.prompt_tokens.toLocaleString()}</td><td>${G.prompt_tokens.toLocaleString()}</td><td>${V.prompt_tokens.toLocaleString()}</td></tr>
   <tr><td>LLM calls (MODELLED; real LLM calls in this run: ${N.real_llm_calls ?? 0})</td><td>${N.llm_calls}</td><td>${G.llm_calls}</td><td>${V.llm_calls}</td></tr>
   <tr><td>Human engineer hand-offs (NeverTwice: MEASURED routing; baselines: MODELLED by rule)</td><td class="good">${N.human_escalations}</td><td class="bad">${G.human_escalations}</td><td>${V.human_escalations}*</td></tr>
   <tr><td colspan="4" class="note">The two baselines were not executed; their numbers are derived from the same 32 tickets by rule. NeverTwice's estimated prompts are ${pct(N.prompt_tokens, V.prompt_tokens)} smaller than the modelled naive full-context agent's, and it made ${G.human_escalations - N.human_escalations} fewer human hand-offs than modelled stateless RAG (rule: hand off when the issue is undocumented or the best doc passage reranks below 0.50). Stateless RAG's estimate is smaller only because ${G.human_escalations} of its tickets go to a human instead. *The naive count assumes a model that never misreads ${(V.prompt_tokens/S.tickets/1000).toFixed(1)}K-token prompts.</td></tr>`;
  $("#calls").innerHTML = Object.entries(RUN.meko_calls).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<span>${esc(k)} &times; ${v}</span>`).join("");

  const evHtml = (e) => `<details class="ev"><summary><span>#${e.seq}</span> ${esc(e.ts)} &middot; <span class="tool">${esc(e.tool)}</span> &middot; ${esc(e.actor || e.agent || "")} &middot; ${e.ms} ms
    ${Object.keys(e.ids || {}).length ? `<div class="ids">${Object.entries(e.ids).map(([k, v]) => `${esc(k)}=${esc([].concat(v).join(", "))}`).join(" &middot; ")}</div>` : ""}</summary>
    <div class="note">args</div><pre>${esc(JSON.stringify(e.args, null, 1))}</pre><div class="note">result (scrubbed, truncated)</div><pre>${esc(e.result)}</pre></details>`;

  $("#trace-lead").innerHTML = `Issue <b>${esc(title(TRACE.fix))}</b> (not in the docs). Ticket <a href="#tickets/${TRACE.first.id}">${TRACE.first.id}</a> by <code>${TRACE.first.agent}</code> needed investigation
     (${(TRACE.first.wall_ms/1000).toFixed(1)} s, ${TRACE.first.steps} steps = Meko calls + human hand-off). After the curator promoted the fix, ticket <a href="#tickets/${TRACE.reuse.id}">${TRACE.reuse.id}</a>
     from a <i>different</i> agent, <code>${TRACE.reuse.agent}</code>, was answered from shared knowledge in ${(TRACE.reuse.wall_ms/1000).toFixed(1)} s and ${TRACE.reuse.steps} steps (all Meko calls; rerank ${TRACE.reuse.reuse_score}, learned by <code>${esc(TRACE.reuse.reused_from)}</code>, full write-up fetched as a ${TRACE.reuse.artifact_bytes}-byte artifact). Memory id: <code>${esc(TRACE.memory_ids.join(", "))}</code>. Expand any call for its ids and timestamps.`;
  $("#stages").innerHTML = TRACE.stages.map((s) => `<div class="stage"><h3>${esc(s.stage)}</h3><div class="who">${esc(s.agent)} &middot; ${esc(s.ticket)} &middot; ${s.events.length} Meko calls</div>${s.events.map(evHtml).join("")}</div>`).join("") +
    `<div class="stage"><h3>Replies</h3><div class="note">${TRACE.first.id} (first time)</div><div class="answer">${esc(TRACE.first.answer)}</div><div class="note">${TRACE.reuse.id} (reused by another agent)</div><div class="answer">${esc(TRACE.reuse.answer)}</div></div>`;

  $("#tix").innerHTML = `<tr><th>Ticket</th><th>Day/agent</th><th>Issue (ground truth)</th><th>Route</th><th>Time</th><th>Steps (Meko + human)</th><th>Est. prompt tokens</th><th>OK</th></tr>` +
    RUN.results.map((r) => `<tr data-id="${r.id}"><td>${r.id}</td><td>${r.day} &middot; ${esc(r.agent.replace("nevertwice:", ""))}</td><td>${esc(title(r.truth))}</td><td>${pill(r)}${r.reopened ? ' <span class="pill human">re-opened</span>' : ""}</td><td>${(r.wall_ms/1000).toFixed(1)}s</td><td>${r.steps}</td><td>${r.prompt_tokens}</td><td>${r.correct ? '<span class="good">&#10003;</span>' : '<span class="bad">&#10007;</span>'}</td></tr>`).join("");
  const showTicket = (id) => {
    const r = RUN.results.find((x) => x.id === id); if (!r) return;
    const evs = RUN.events.filter((e) => r.event_seq && e.seq >= r.event_seq[0] && e.seq <= r.event_seq[1]);
    $("#ticket-detail").innerHTML = `<div class="stage"><h3>${r.id} &middot; ${esc(r.customer)} &middot; ${pill(r)}</h3><div class="note">Ticket</div><div>${esc(r.text)}</div>
      <div class="note">Reply</div><div class="answer">${esc(r.answer)}</div>${r.first_answer ? `<div class="note">First reply (customer re-opened it, fix corrected with memory_update / memory_add)</div><div class="answer">${esc(r.first_answer)}</div>` : ""}
      <div class="note">Meko match quality: ${esc(r.meko_match_quality)} &middot; wall ${r.wall_ms} ms (Meko ${r.meko_ms} ms) &middot; ${r.steps} steps (${r.meko_calls} Meko calls${r.human ? " + 1 human hand-off" : ""}) &middot; real LLM calls ${r.real_llm_calls ?? 0} &middot; est. prompt tokens ${r.prompt_tokens} (modelled: naive ${r.naive_tokens}, stateless RAG ${r.rag_tokens})</div>
      ${evs.map(evHtml).join("")}</div>`;
    $("#ticket-detail").scrollIntoView({ behavior: "smooth" });
  };
  $("#tix").addEventListener("click", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) location.hash = "tickets/" + tr.dataset.id; });

  $("#cur").innerHTML = RUN.curation.map((c) => `<div class="stage"><h3>${esc(c.label)}</h3>
    <div>Self-learning quality (share of recent searches with a strong match): <b>${c.quality_before?.pct}%</b> of ${c.quality_before?.searches} searches &middot; open fixes: ${esc((c.open_fixes || []).join(", "))}</div>
    <div>Learnings seen: ${c.memories_seen} (${esc(JSON.stringify(c.memories_by_agent))}) &middot; promoted to shared knowledge: <b>${(c.promoted_detail || []).length}</b></div>
    <table class="grid" style="margin:8px 0"><tr><th>memory id</th><th>fix</th><th>source</th><th>from ticket</th></tr>${(c.promoted_detail || []).map((p) => `<tr><td><code>${esc(p.memory_id)}</code></td><td>${esc(title(p.fix))}</td><td>${esc(p.source)}</td><td>${esc(p.ticket)}</td></tr>`).join("")}</table>
    <div class="note">Weak searches replayed with selflearning_verify:</div>
    ${(c.verified || []).map((v) => `<div>&bull; "${esc((v.query || "").slice(0, 90))}" &rarr; ${esc(v.result?.before?.band)} (${v.result?.before?.best_score}) &rarr; <b>${esc(v.result?.after?.band)}</b> (${v.result?.after?.best_score}) &middot; ${esc(v.result?.outcome)}</div>`).join("") || "<div>none</div>"}</div>`).join("") +
    (RUN.engineering ? `<div class="stage"><h3>Cross-team: an engineering coding agent reads what support learned</h3><div><code>${esc(RUN.engineering.agent)}</code> asked: "${esc(RUN.engineering.query)}"</div><div>Found ${RUN.engineering.hits} human-verified fixes in shared knowledge: <b>${esc(RUN.engineering.fixes_found.map(title).join("; "))}</b></div></div>` : "");

  const route = () => { const h = location.hash.slice(1); if (h.startsWith("tickets/")) showTicket(h.split("/")[1]); };
  window.addEventListener("hashchange", route); route();

  // Live ask is OFF in the public replay. It is only probed on a local preview server (python app/server.py) or with ?live=1.
  const liveAllowed = ["localhost", "127.0.0.1"].includes(location.hostname) || new URLSearchParams(location.search).get("live") === "1";
  if (liveAllowed && location.protocol.startsWith("http")) try {
    const h = await (await fetch("api/health")).json();
    if (h.live) {
      $("#ask").hidden = false; $("#nav-ask").hidden = false;
      $("#ask-btn").onclick = async () => {
        $("#ask-out").innerHTML = "<p class='note'>Working... (real Meko calls)</p>";
        const r = await fetch("api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: $("#ask-text").value, channel: "chat" }) });
        const j = await r.json();
        if (!r.ok) { $("#ask-out").innerHTML = `<p class="bad">${esc(j.error)}</p>`; return; }
        $("#ask-out").innerHTML = `<div class="stage"><h3>${pill(j)} &middot; ${(j.wall_ms/1000).toFixed(1)} s &middot; ${j.steps} steps</h3><div class="answer">${esc(j.answer)}</div>${j.events.map(evHtml).join("")}</div>`;
      };
    }
  } catch (e) { /* static hosting: no live mode */ }
})();
