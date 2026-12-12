// --- live-badges: DOM-free, used only by the Live ask panel (never by the replay); tested by tests/live_badge_test.js ---
function liveBadges(j) {
  const b = [];
  if (j && j.learning_unverified) b.push('<span class="pill human unverified" title="Answered from the docs by the pipeline and saved as a learning tagged [unverified] / verified=false; no engineer confirmed it and the curator never promotes it">unverified &middot; docs answer saved as unverified learning</span>');
  if (j && j.reused_unverified) b.push('<span class="pill human unverified" title="The reused learning is an unverified docs-sourced answer; no engineer confirmed it">unverified &middot; reused docs-sourced learning</span>');
  return b.join(" ");
}
// --- end live-badges ---
(async function () {
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  // data comes from data/run.js + data/trace.js (plain <script> tags, relative paths): no fetch, works from file:// and any static/CDN host
  const RUN = window.RUN, TRACE = window.TRACE;
  if (!RUN || !TRACE) { document.querySelector("main").insertAdjacentHTML("afterbegin", "<p class='bad'>data/run.js or data/trace.js did not load.</p>"); return; }
  const S = RUN.summary, fvr = S.first_vs_repeat;
  const title = (f) => (RUN.fixes_title || {})[f] || f || "-";
  const pill = (r) => r.route === "reuse" ? `<span class="pill reuse">reuse &middot; ${esc(r.via)}</span>` :
    r.via === "human" ? `<span class="pill human">simulated engineer</span>` : `<span class="pill kb">docs (${esc(r.via)})</span>`;

  $("#runmeta").innerHTML = `Recorded run <b>${esc(RUN.run_id)}</b> on datapack <code>${esc(RUN.datapack_name)}</code>${RUN.code_commit ? ` &middot; code commit <code>${esc(RUN.code_commit.slice(0, 12))}</code>` : ""} &middot; ${S.tickets} synthetic tickets &middot; ${RUN.events.length} real Meko tool calls &middot; <b>Real LLM calls in this run: ${S.real_llm_calls ?? 0}${RUN.llm_mode ? "" : " (extraction mode)"}</b>`;

  const pct = (a, b) => b ? Math.round((1 - a / b) * 100) + "%" : "-";
  const sec = (ms) => (ms / 1000).toFixed(1) + " s";
  const F = fvr.first, R = fvr.repeat;
  const RE = S.repeat_escalations || [];
  const byId = Object.fromEntries(RUN.results.map((r) => [r.id, r]));
  $("#lead-reuse").textContent = `${R.reused} of ${R.tickets} repeats reused a learning in the recorded run; ${R.tier2_escalations} still went to Tier-2`;
  const row = (label, f, r, ch = "") => `<tr><td>${label}</td><td>${f}</td><td>${r}</td><td class="good">${ch}</td></tr>`;
  // provenance of first replies (MEASURED from the run record): oracle text passes by construction; only automated replies test the pipeline
  const PV = S.provenance || null;
  const pc = (c, k) => { const x = ((PV || {}).first_reply || {})[c]; const g = x ? x[k] : null; return g && g.n ? `${g.correct} / ${g.n}` : "&ndash;"; };
  const provRows = PV ? [
    row("&nbsp;&nbsp;reply is the simulated engineer's (oracle) note, verbatim &mdash; <i>by construction</i>", pc("oracle_note", "first"), pc("oracle_note", "repeat")),
    row("&nbsp;&nbsp;reuse of an oracle-written or oracle-corrected learning &mdash; <i>by construction</i>", pc("reuse_oracle_learning", "first"), pc("reuse_oracle_learning", "repeat")),
    row("&nbsp;&nbsp;automated doc extraction", pc("docs_extraction", "first"), pc("docs_extraction", "repeat")),
    row("&nbsp;&nbsp;reuse of a doc-sourced learning", pc("reuse_docs_learning", "first"), pc("reuse_docs_learning", "repeat")),
    `<tr><td colspan="4" class="note"><b>Replies the oracle did not write: ${PV.first_contact.not_oracle_text.correct} / ${PV.first_contact.not_oracle_text.n} correct at first contact</b>; replies that are oracle text: ${PV.first_contact.oracle_text.correct} / ${PV.first_contact.oracle_text.n} (by construction).</td></tr>`].join("") : "";
  const reNote = RE.map((x) => { const r = byId[x.id] || {}; const fo = (r.foreign_ns_candidates || []).length;
    return `${esc(x.id)} (${esc(title(x.fix))}, first seen ${esc(x.first_seen)}): ` + (x.via === "kb" ? `answered from docs (rerank ${x.best_doc_rerank}), no human` :
      `simulated engineer; best document passage ${x.best_doc_rerank ? x.best_doc_rerank.toFixed(2) + " (< 0.50 gate)" : "none returned"}`) + (fo ? `; ${fo} older-run learning(s) refused by the namespace filter` : ""); }).join("; ");
  $("#fvr").innerHTML = `<tr><th></th><th>First occurrence</th><th>Repeat</th><th>Change</th></tr>
   <tr><td colspan="4" class="sect">MEASURED in this run</td></tr>
   ${row("Tickets", F.tickets, R.tickets)}
   ${row("<b>Wall time minus hand-off polling sleeps</b> per ticket (primary latency metric; still includes the poll calls; excl. human time; no LLM latency)", sec(F.avg_wall_excl_sleep_ms), sec(R.avg_wall_excl_sleep_ms), "-" + pct(R.avg_wall_excl_sleep_ms, F.avg_wall_excl_sleep_ms))}
   ${row("End-to-end wall time per ticket, incl. hand-off polling sleeps", sec(F.avg_wall_ms), sec(R.avg_wall_ms), "-" + pct(R.avg_wall_ms, F.avg_wall_ms))}
   ${row("&nbsp;&nbsp;time inside Meko API calls", sec(F.avg_meko_ms), sec(R.avg_meko_ms), "-" + pct(R.avg_meko_ms, F.avg_meko_ms))}
   ${row("&nbsp;&nbsp;hand-off polling sleeps (solver waits for Tier-1's turn to be written; in extraction mode that text only goes into the reasoning trace and does not affect the reply)", sec(F.avg_handoff_sleep_ms), sec(R.avg_handoff_sleep_ms))}
   ${row("Avg Meko calls per ticket (incl. hand-off polls)", F.avg_meko_calls, R.avg_meko_calls, "-" + pct(R.avg_meko_calls, F.avg_meko_calls))}
   ${row("&nbsp;&nbsp;extra hand-off polls beyond one read", F.avg_extra_polls, R.avg_extra_polls)}
   ${row("<b>Avg steps</b> (Meko calls + human hand-offs)", F.avg_steps, R.avg_steps, "-" + pct(R.avg_steps, F.avg_steps))}
   ${row("&nbsp;&nbsp;counting the hand-off poll as one step", F.avg_steps_excl_extra_polls, R.avg_steps_excl_extra_polls, "-" + pct(R.avg_steps_excl_extra_polls, F.avg_steps_excl_extra_polls))}
   ${row("Tier-2 escalations", `${F.tier2_escalations} / ${F.tickets}`, `${R.tier2_escalations} / ${R.tickets}`)}
   ${row("Human hand-offs (engineer = simulated oracle; incl. re-opens)", F.human_escalations, R.human_escalations)}
   ${row("<b>Reuse hits</b> (answered from a learning)", F.reused, `${R.reused} / ${R.tickets}`)}
   ${row("&nbsp;&nbsp;reused learning came from a ticket with the same true issue", F.reuse_issue_match, `${R.reuse_issue_match} / ${R.reused}`)}
   ${row("Real LLM calls", F.real_llm_calls ?? 0, R.real_llm_calls ?? 0)}
   <tr><td colspan="4" class="sect">GRADED: reply body vs a keyword rubric (not a semantic grader; simulated customer re-opens a failing reply)</td></tr>
   ${row("Correct at first contact (all replies)", `${F.first_contact_correct} / ${F.tickets}`, `${R.first_contact_correct} / ${R.tickets}`)}
   ${provRows}
   ${row("Correct after a simulated re-open: <i>by construction</i> (the re-opening customer is the rubric and the fix is the oracle's note)", `${F.correct} / ${F.tickets}`, `${R.correct} / ${R.tickets}`)}
   <tr><td colspan="4" class="sect">MODELLED / ESTIMATED (not executed: no model was called)</td></tr>
   ${row("LLM calls the pipeline would make in LLM mode", F.llm_calls, R.llm_calls)}
   ${row("Est. prompt tokens per ticket (tokenizer count of the prompt it would send)", F.avg_prompt_tokens, R.avg_prompt_tokens, "-" + pct(R.avg_prompt_tokens, F.avg_prompt_tokens))}
   <tr><td colspan="4" class="note">${R.tickets - R.tier2_escalations} of ${R.tickets} repeats were resolved without Tier-2; ${R.tier2_escalations} escalated${RE.length ? ": " + reNote : ""}.</td></tr>`;
  const N = S.nevertwice, G = S.stateless_rag, V = S.naive_full_context;
  $("#base").innerHTML = `<tr><th></th><th>NeverTwice (Meko)</th><th>Stateless RAG (no memory) &mdash; modelled</th><th>Naive: all docs + all history in prompt &mdash; modelled</th></tr>
   <tr><td>Est. prompt tokens, 32 tickets (MODELLED: size of the prompts each approach would send)</td><td class="good">${N.prompt_tokens.toLocaleString()}</td><td>${G.prompt_tokens.toLocaleString()}</td><td>${V.prompt_tokens.toLocaleString()}</td></tr>
   <tr><td>LLM calls (MODELLED; real LLM calls in this run: ${N.real_llm_calls ?? 0})</td><td>${N.llm_calls}</td><td>${G.llm_calls}</td><td>${V.llm_calls}</td></tr>
   <tr><td>Human engineer hand-offs (NeverTwice: MEASURED routing; baselines: MODELLED by rule)</td><td class="good">${N.human_escalations}</td><td class="bad">${G.human_escalations}</td><td>${V.human_escalations}*</td></tr>
   <tr><td colspan="4" class="note">The two baselines were not executed; their numbers are derived from the same 32 tickets by rule. NeverTwice's estimated prompts are ${pct(N.prompt_tokens, V.prompt_tokens)} smaller than the modelled naive full-context agent's, and it made ${G.human_escalations - N.human_escalations} fewer human hand-offs (measured, incl. ${N.reopened} re-opens) than modelled stateless RAG (rule: hand off when the issue is undocumented or the best doc passage reranks below 0.50). Stateless RAG's estimate is smaller only because ${G.human_escalations} of its tickets go to a human instead. *The naive count assumes a model that never misreads ${(V.prompt_tokens/S.tickets/1000).toFixed(1)}K-token prompts.</td></tr>`;
  $("#calls").innerHTML = Object.entries(RUN.meko_calls).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<span>${esc(k)} &times; ${v}</span>`).join("");

  const evHtml = (e) => `<details class="ev"><summary><span>#${esc(e.seq)}</span> ${esc(e.ts)} &middot; <span class="tool">${esc(e.tool)}</span> &middot; ${esc(e.actor || e.agent || "")} &middot; ${esc(e.ms)} ms
    ${Object.keys(e.ids || {}).length ? `<div class="ids">${Object.entries(e.ids).map(([k, v]) => `${esc(k)}=${esc([].concat(v).join(", "))}`).join(" &middot; ")}</div>` : ""}</summary>
    <div class="note">args</div><pre>${esc(JSON.stringify(e.args, null, 1))}</pre><div class="note">result (scrubbed, truncated)</div><pre>${esc(e.result)}</pre></details>`;

  const T1 = TRACE.first, T2 = TRACE.reuse;
  $("#trace-lead").innerHTML = `Issue <b>${esc(title(TRACE.fix))}</b> (not in the docs). Ticket <a href="#tickets/${esc(T1.id)}">${esc(T1.id)}</a> by <code>${esc(T1.agent)}</code> needed investigation
     (${sec(T1.wall_ms)} end-to-end, of which ${sec(T1.meko_ms ?? 0)} in Meko calls and ${sec(T1.handoff_sleep_ms ?? 0)} hand-off polling; ${esc(T1.steps)} steps = Meko calls + one hand-off to the simulated engineer). After the curator promoted the fix, ticket <a href="#tickets/${esc(T2.id)}">${esc(T2.id)}</a>
     from a <i>different</i> agent, <code>${esc(T2.agent)}</code>, was answered from shared knowledge in ${sec(T2.wall_ms)} and ${esc(T2.steps)} steps (all Meko calls; rerank ${esc(T2.reuse_score)}, learned by <code>${esc(T2.reused_from)}</code> from ${esc(T2.reused_learning_ticket)}, full write-up fetched as a ${esc(T2.artifact_bytes)}-byte artifact; reply passes the rubric: ${esc(T2.correct)}). Memory id: <code>${esc(TRACE.memory_ids.join(", "))}</code>. Expand any call for its ids and timestamps.`;
  $("#stages").innerHTML = TRACE.stages.map((s) => `<div class="stage"><h3>${esc(s.stage)}</h3><div class="who">${esc(s.agent)} &middot; ${esc(s.ticket)} &middot; ${s.events.length} Meko calls</div>${s.events.map(evHtml).join("")}</div>`).join("") +
    `<div class="stage"><h3>Replies</h3><div class="note">${TRACE.first.id} (first time)</div><div class="answer">${esc(TRACE.first.answer)}</div><div class="note">${TRACE.reuse.id} (reused by another agent)</div><div class="answer">${esc(TRACE.reuse.answer)}</div></div>`;

  const ok = (v) => v ? '<span class="good">&#10003;</span>' : '<span class="bad">&#10007;</span>';
  $("#tix").innerHTML = `<tr><th>Ticket</th><th>Day/agent</th><th>Issue (ground truth, reader only)</th><th>Route</th><th>Wall (Meko)</th><th>Steps (Meko + human)</th><th>Est. prompt tokens</th><th>First reply OK</th><th>Final OK</th></tr>` +
    RUN.results.map((r) => `<tr data-id="${esc(r.id)}"><td>${esc(r.id)}</td><td>${esc(r.day)} &middot; ${esc(r.agent.replace("nevertwice:", ""))}</td><td>${esc(title(r.truth))}</td><td>${pill(r)}${r.reopened ? ' <span class="pill human">re-opened</span>' : ""}</td><td>${(r.wall_ms/1000).toFixed(1)}s (${(r.meko_ms/1000).toFixed(1)}s)</td><td>${esc(r.steps)}</td><td>${esc(r.prompt_tokens)}</td><td>${ok(r.first_contact_correct)}</td><td>${ok(r.correct)}</td></tr>`).join("");
  const showTicket = (id) => {
    const r = RUN.results.find((x) => x.id === id); if (!r) return;
    const evs = RUN.events.filter((e) => r.event_seq && e.seq >= r.event_seq[0] && e.seq <= r.event_seq[1]);
    $("#ticket-detail").innerHTML = `<div class="stage"><h3>${esc(r.id)} &middot; ${esc(r.customer)} &middot; ${pill(r)}</h3><div class="note">Ticket</div><div>${esc(r.text)}</div>
      <div class="note">Reply</div><div class="answer">${esc(r.answer)}</div>${r.reopened && r.first_answer ? `<div class="note">First reply (failed the rubric; the simulated customer re-opened it and the learning was corrected with memory_update / memory_add)</div><div class="answer">${esc(r.first_answer)}</div>` : ""}
      <div class="note">Meko match quality: ${esc(r.meko_match_quality)} &middot; wall ${esc(r.wall_ms)} ms (Meko ${esc(r.meko_ms)} ms, hand-off polling sleep ${esc(r.handoff_sleep_ms ?? 0)} ms, ${esc(r.handoff_polls ?? 0)} polls) &middot; ${esc(r.steps)} steps (${esc(r.meko_calls)} Meko calls${r.human ? " + 1 human hand-off" : ""}) &middot; real LLM calls ${esc(r.real_llm_calls ?? 0)} &middot; est. prompt tokens ${esc(r.prompt_tokens)} (modelled: naive ${esc(r.naive_tokens)}, stateless RAG ${esc(r.rag_tokens)})${r.route === "reuse" ? ` &middot; reused learning from ${esc(r.reused_learning_ticket || "?")}` : ""} &middot; rubric facts: ${(r.facts_final || []).map((f) => (f.ok ? "&#10003; " : "&#10007; ") + esc(f.fact)).join("; ")}</div>
      ${evs.map(evHtml).join("")}</div>`;
    $("#ticket-detail").scrollIntoView({ behavior: "smooth" });
  };
  $("#tix").addEventListener("click", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) location.hash = "tickets/" + tr.dataset.id; });

  $("#cur").innerHTML = RUN.curation.map((c) => `<div class="stage"><h3>${esc(c.label)}</h3>
    <div>Meko self-learning quality (datapack-wide share of recent searches with a strong match): ${esc(c.quality_before?.pct)}% of ${esc(c.quality_before?.searches)} searches before the pass &rarr; ${esc(c.quality_after?.pct)}% of ${esc(c.quality_after?.searches)} after &middot; open fixes: ${esc((c.open_fixes || []).map((x) => x.id || x).join(", "))}</div>
    <div>Learnings seen: ${esc(c.memories_seen)} (${esc(JSON.stringify(c.memories_by_agent))}) &middot; promoted to shared knowledge: <b>${(c.promoted_detail || []).length}</b></div>
    <table class="grid" style="margin:8px 0"><tr><th>memory id</th><th>fix</th><th>source</th><th>from ticket</th></tr>${(c.promoted_detail || []).map((p) => `<tr><td><code>${esc(p.memory_id)}</code></td><td>${esc(title(p.fix))}</td><td>${esc(p.source)}</td><td>${esc(p.ticket)}</td></tr>`).join("")}</table>
    <div class="note">Logged searches replayed with selflearning_verify (a single-retrieval replay; the top hit is shown, and it is usually the ticket's own stored conversation, so this is not proof of learning; see the held-out probe in evidence/METRICS.md):</div>
    ${(c.verified || []).map((v) => `<div>&bull; "${esc((v.query || "").slice(0, 90))}" &rarr; ${esc(v.result?.before?.band)} (${esc(v.result?.before?.best_score)}) &rarr; <b>${esc(v.result?.after?.band)}</b> (${esc(v.result?.after?.best_score)}) &middot; ${esc(v.result?.outcome)} &middot; top hit: ${esc(((v.result?.top_results || [])[0] || {}).s || "-")}</div>`).join("") || "<div>none</div>"}</div>`).join("") +
    (RUN.engineering ? `<div class="stage"><h3>Cross-team: an engineering coding agent reads what support learned</h3><div><code>${esc(RUN.engineering.agent)}</code> asked: "${esc(RUN.engineering.query)}"</div><div>Found ${esc(RUN.engineering.hits)} human-verified fixes in shared knowledge: <b>${esc(RUN.engineering.fixes_found.map(title).join("; "))}</b></div></div>` : "");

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
        $("#ask-out").innerHTML = `<div class="stage"><h3>${pill(j)}${liveBadges(j) ? " " + liveBadges(j) : ""} &middot; ${(j.wall_ms/1000).toFixed(1)} s &middot; ${esc(j.steps)} steps</h3><div class="answer">${esc(j.answer)}</div>${j.events.map(evHtml).join("")}</div>`;
      };
    }
  } catch (e) { /* static hosting: no live mode */ }
})();
