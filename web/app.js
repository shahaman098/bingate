/* BinGate local UI. No external requests, no analytics, no accounts. */
(function () {
  "use strict";

  const controls = {
    pack: null,
    budget: 0.25,
    minSample: 15,
    gateOn: true,
  };
  let config = null;
  let state = null;
  let selectedId = null;
  let answers = {};
  let budgetTimer = null;

  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value == null ? "" : value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  const fmt = (n, d = 3) => (typeof n === "number" && isFinite(n) ? n.toFixed(d) : "n/a");
  const pct = (n) => (typeof n === "number" && isFinite(n) ? (n * 100).toFixed(0) + "%" : "n/a");

  function fillPackSelect(select, packs, current) {
    const list = packs.slice();
    if (current && !list.some((p) => p.file === current)) {
      list.push({ file: current, label: current + " (not found or unreadable)" });
    }
    select.innerHTML = list.map((p) =>
      `<option value="${esc(p.file)}">${esc(p.label)} - ${esc(p.file)}</option>`
    ).join("");
    if (current && list.some((p) => p.file === current)) select.value = current;
  }

  async function boot() {
    try {
      const res = await fetch("/api/config", { cache: "no-store" });
      config = await res.json();
    } catch (err) {
      showError("Could not reach the local BinGate server: " + err.message);
      return;
    }
    const urlPack = new URLSearchParams(window.location.search).get("pack");
    controls.pack = urlPack || config.default_pack;
    fillPackSelect($("pack-select"), config.rule_packs || [], controls.pack);
    fillPackSelect($("error-pack-select"), config.rule_packs || [], controls.pack);
    bindControls();
    bindTry();
    await loadState();
  }

  function bindControls() {
    $("pack-select").addEventListener("change", (e) => {
      controls.pack = e.target.value;
      loadState();
    });
    $("error-pack-select").addEventListener("change", (e) => { controls.pack = e.target.value; });
    $("error-retry").addEventListener("click", () => {
      controls.pack = $("error-pack-select").value;
      loadState();
    });
    const range = $("budget-range");
    const num = $("budget-input");
    range.addEventListener("input", () => {
      controls.budget = parseFloat(range.value);
      num.value = controls.budget.toFixed(2);
      $("budget-value").textContent = controls.budget.toFixed(2);
      scheduleBudgetReload();
    });
    num.addEventListener("change", () => {
      let v = parseFloat(num.value);
      if (!isFinite(v)) v = 0.25;
      v = Math.max(0.01, Math.min(1.0, v));
      controls.budget = Math.round(v * 100) / 100;
      num.value = controls.budget.toFixed(2);
      range.value = Math.max(0.10, Math.min(0.60, controls.budget));
      $("budget-value").textContent = controls.budget.toFixed(2);
      loadState();
    });
    $("min-sample-input").addEventListener("change", (e) => {
      let v = parseInt(e.target.value, 10);
      if (!isFinite(v) || v < 1) v = 1;
      controls.minSample = Math.min(200, v);
      e.target.value = controls.minSample;
      loadState();
    });
    $("gate-toggle").addEventListener("change", (e) => {
      controls.gateOn = e.target.checked;
      loadState();
    });
    $("sort-btn").addEventListener("click", async () => {
      await loadState();
      document.querySelector(".basket-section").scrollIntoView({ behavior: "smooth", block: "start" });
    });
    $("reset-btn").addEventListener("click", () => {
      controls.pack = (config && config.default_pack) || "demo_municipality.json";
      controls.budget = 0.25;
      controls.minSample = 15;
      controls.gateOn = true;
      answers = {};
      selectedId = null;
      syncControlInputs();
      loadState();
    });
    $("auto-answer-btn").addEventListener("click", () => {
      if (!state || !state.resolving_answers) return;
      const abstainIds = new Set(state.heldout.filter((c) => c.gate.decision === "ABSTAIN").map((c) => c.id));
      for (const [id, opt] of Object.entries(state.resolving_answers)) {
        if (abstainIds.has(id)) answers[id] = opt;
      }
      loadState();
    });
    $("detail-close").addEventListener("click", () => {
      selectedId = null;
      renderDetail();
    });
    $("detail-body").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-option]");
      if (!btn || !selectedId) return;
      answers[selectedId] = btn.getAttribute("data-option");
      loadState();
    });
  }

  let tryText = "";
  let tryAnswer = null;
  async function runTry(text, answer) {
    tryText = text;
    tryAnswer = answer || null;
    const out = $("try-result");
    out.classList.remove("hidden");
    out.innerHTML = `<p class="hint">Scoring...</p>`;
    try {
      const res = await fetch("/api/try", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ text, answer: answer || null, pack: controls.pack, budget: controls.budget, min_sample: controls.minSample }),
      });
      let data = null;
      try { data = await res.json(); } catch (_) { data = null; }
      if (!res.ok || !data || !data.ok) {
        out.innerHTML = `<p class="try-error" role="alert">${esc((data && data.error) || ("Server returned HTTP " + res.status))}. No bin advice is shown.</p>`;
        return;
      }
      out.innerHTML = tryCardHtml(data) + (controls.gateOn ? "" :
        `<p class="hint">The basket gate is OFF for the comparison above; typed items always go through the gate.</p>`);
    } catch (err) {
      out.innerHTML = `<p class="try-error" role="alert">Local request failed: ${esc(err.message)}. No bin advice is shown.</p>`;
    }
  }

  function cueList(cues) {
    const parts = Object.entries(cues || {}).map(([p, hits]) => `${esc(p)}: ${hits.map(esc).join(", ")}`);
    return parts.length ? parts.join(" &middot; ") : "none";
  }

  function tryCardHtml(r) {
    const thr = r.threshold == null ? "none" : fmt(r.threshold, 3);
    const answered = r.answer ? `<div class="card-note">Answered: ${esc(r.answer.option_label)}</div>` : "";
    const hasCues = Object.keys(r.matched_cues || {}).length > 0;
    const rawLine = hasCues
      ? `raw ${esc(r.raw_top_path)} ${fmt(r.raw_top_conf, 3)}, next ${esc(r.second_path)} ${fmt(r.second_conf, 3)}`
      : "raw scores flat (no cues), so no candidate bin";
    const meta = `<div class="card-meta">calibrated ${fmt(r.calibrated, 3)} vs threshold ${thr} &middot; ${rawLine}</div>
      <div class="card-meta">words the model used: ${cueList(r.matched_cues)}</div>
      ${(r.read_as && r.read_as.materials.length) ? `<div class="card-meta">read "${r.read_as.from_words.map(esc).join('", "')}" as material: ${r.read_as.materials.map(esc).join("; ")} (typed-item lexicon)</div>` : ""}`;
    if (r.decision === "ACCEPT") {
      return `<div class="try-card accepted">
        <div class="card-line"><span class="status-pill status-accept">ACCEPT</span><span class="card-bin">${esc(r.bin)}</span></div>
        <div class="card-name">${esc(r.text)}</div>${answered}${meta}
        ${r.rule_text ? `<div class="try-rule"><strong>Rule:</strong> ${esc(r.rule_text)}</div>` : ""}
        <div class="card-note">${esc(r.citation)}</div>
        <div class="card-note"><span class="impact-tag">Illustrative, not LCA</span>${esc(r.impact_note)}</div>
        <p class="hint">${esc(r.note)}</p></div>`;
    }
    const opts = (r.question_options || []).map((o) =>
      `<button type="button" class="btn btn-small" data-try-option="${esc(o.id)}">${esc(o.label)}</button>`).join("");
    const q = r.question && opts ? `<div class="try-question"><strong>${esc(r.question)}</strong><div class="question-options">${opts}</div></div>` : "";
    let conf = "";
    if (r.abstain_reason === "hazard") {
      conf = `<div class="card-note">Hazard words override the classifier: no cart is offered, whatever the score.</div>`;
    } else if (r.abstain_reason === "contaminated") {
      conf = `<div class="card-note">The gate alone would accept ${esc(r.top_confusable_bin)}; the contamination check stops it until you answer.</div>`;
    } else if (r.top_confusable_bin) {
      conf = r.confidence_gap >= 0.5
        ? `<div class="card-note">Leans ${esc(r.top_confusable_bin)}, but not by enough for the gate to trust it</div>`
        : `<div class="card-note">Torn between ${esc(r.top_confusable_bin)} and ${esc(r.next_bin)} (gap ${fmt(r.confidence_gap, 3)})</div>`;
    }
    return `<div class="try-card abstained">
      <div class="card-line"><span class="status-pill status-abstain">ABSTAIN</span><span class="card-bin">no bin given</span></div>
      <div class="card-name">${esc(r.text)}</div>${answered}
      <div class="card-note">${esc(r.reason_text)}</div>${conf}${meta}
      <div class="card-note safe-fallback"><strong>Safe fallback:</strong> ${esc(r.safe_fallback)}</div>
      ${q}<p class="hint">${esc(r.note)}</p></div>`;
  }

  function bindTry() {
    $("try-form").addEventListener("submit", (e) => {
      e.preventDefault();
      runTry($("try-input").value, null);
    });
    $("try-examples").addEventListener("click", (e) => {
      const b = e.target.closest("[data-example]");
      if (!b) return;
      $("try-input").value = b.getAttribute("data-example");
      runTry($("try-input").value, null);
    });
    $("try-result").addEventListener("click", (e) => {
      const b = e.target.closest("[data-try-option]");
      if (!b) return;
      runTry(tryText, b.getAttribute("data-try-option"));
    });
  }

  function scheduleBudgetReload() {
    if (budgetTimer) clearTimeout(budgetTimer);
    budgetTimer = setTimeout(() => { loadState(); }, 140);
  }

  function syncControlInputs() {
    $("pack-select").value = controls.pack;
    $("budget-range").value = Math.max(0.10, Math.min(0.60, controls.budget));
    $("budget-input").value = controls.budget.toFixed(2);
    $("budget-value").textContent = controls.budget.toFixed(2);
    $("min-sample-input").value = controls.minSample;
    $("gate-toggle").checked = controls.gateOn;
    $("gate-toggle-label").textContent = controls.gateOn ? "Gate ON" : "Gate OFF";
  }

  async function loadState() {
    syncControlInputs();
    try {
      const res = await fetch("/api/state", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          pack: controls.pack,
          budget: controls.budget,
          min_sample: controls.minSample,
          gate_on: controls.gateOn,
          answers: answers,
        }),
      });
      let data = null;
      try { data = await res.json(); } catch (_) { data = null; }
      if (!res.ok || !data || !data.ok) {
        showError((data && data.error) ? data.error : ("Server returned HTTP " + res.status));
        return;
      }
      state = data;
      if (state.rule_pack && state.rule_pack.file) controls.pack = state.rule_pack.file;
      if (config && state.rule_packs) fillPackSelect($("pack-select"), state.rule_packs, controls.pack);
      $("pack-select").value = controls.pack;
      showApp();
      render();
      if (tryText) runTry(tryText, tryAnswer);
    } catch (err) {
      showError("Local request failed: " + err.message);
    }
  }

  function showError(message) {
    state = null;
    $("app").classList.add("hidden");
    $("error-screen").classList.remove("hidden");
    $("error-message").textContent = message;
    if (config && config.rule_packs) fillPackSelect($("error-pack-select"), config.rule_packs, controls.pack);
  }

  function showApp() {
    $("error-screen").classList.add("hidden");
    $("app").classList.remove("hidden");
  }

  function render() {
    if (!state) return;
    const rp = state.rule_pack;
    $("pack-banner").innerHTML =
      `<span><strong>Active rule pack:</strong> ${esc(rp.municipality)} [${esc(rp.version)}] (${esc(rp.file)})</span>` +
      `<span>${esc(rp.disclaimer)}</span>`;

    const gate = state.gate;
    const fb = $("fallback-banner");
    if (gate.fallback_active) {
      fb.textContent = gate.fallback_message;
      fb.classList.remove("hidden");
    } else {
      fb.classList.add("hidden");
    }
    $("gate-toggle-label").textContent = state.gate_on ? "Gate ON" : "Gate OFF";

    renderCounters();
    renderCharts();
    renderBasket();
    renderDetail();
  }

  function renderCounters() {
    const c = state.counters;
    const g = state.gate;
    $("c-always-wrong").textContent = `${c.always_wrong}/${c.total}`;
    $("c-always-wrong-sub").textContent = `wrong-bin cards (error rate ${pct(c.always_wrong / c.total)})`;
    $("c-accepted").textContent = `${c.accepted}/${c.total}`;
    $("c-coverage").textContent = `coverage ${pct(c.coverage)} (denominator ${c.total} held-out)`;
    $("c-missorts").textContent = `${c.mis_sorts}/${c.accepted}`;
    $("c-missorts-sub").textContent = `accepted mis-sorts (denominator ${c.accepted} accepted)`;
    $("c-abstentions").textContent = `${c.abstentions}/${c.total}`;
    $("c-abstentions-sub").textContent = `abstention rate ${pct(c.abstention_rate)} (denominator ${c.total})`;
    $("c-threshold").textContent = g.selected_threshold == null ? "none" : fmt(g.selected_threshold, 3);
    $("c-threshold-sub").textContent = g.fallback_active
      ? `fixed conservative fallback (min sample ${g.min_sample})`
      : (g.selected_threshold == null ? `no threshold meets budget ${fmt(g.budget, 2)}` : `calibrated score (budget ${fmt(g.budget, 2)})`);
    if (!state.gate_on) {
      $("c-evidence").textContent = `gate off: no error bound applies`;
      $("c-evidence-sub").textContent = `every item is routed by the raw always-guess classifier; ${c.mis_sorts}/${c.accepted} land in the wrong bin`;
    } else if (g.accepted > 0) {
      if (g.fallback_active) {
        const withinBudget = g.error_upper_bound <= g.budget + 1e-12;
        $("c-evidence").textContent = `upper error ${fmt(g.error_upper_bound, 3)} ${withinBudget ? "<=" : ">"} budget ${fmt(g.budget, 2)}`;
        $("c-evidence-sub").textContent = `lower accuracy bound ${fmt(g.accuracy_lower_bound, 3)} (95% Wilson); fixed conservative fallback threshold ${fmt(g.selected_threshold, 2)}, not calibrated selection`;
      } else {
        $("c-evidence").textContent = `upper error ${fmt(g.error_upper_bound, 3)} <= budget ${fmt(g.budget, 2)}`;
        $("c-evidence-sub").textContent = `lower accuracy bound ${fmt(g.accuracy_lower_bound, 3)} (95% Wilson); accepted ${g.accepted}/${g.accepted_denominator}, mis-sorts ${g.mis_sorts}/${g.mis_sorts_denominator}`;
      }
    } else {
      $("c-evidence").textContent = `no accepted set clears budget ${fmt(g.budget, 2)}`;
      $("c-evidence-sub").textContent = "gate accepts none and abstains on all 20 held-out items";
    }
    $("c-resolved").textContent = `${c.question_resolved}/${c.question_abstain_denominator}`;
    $("c-resolved-sub").textContent = "abstentions resolved by one question";
  }

  function chartAxes(W, H, padL, padR, padT, padB, xLabel, yLabel) {
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const y = (v) => padT + plotH * (1 - v);
    let out = "";
    for (let i = 0; i <= 4; i++) {
      const v = i / 4;
      const yy = y(v);
      out += `<line x1="${padL}" y1="${yy}" x2="${padL + plotW}" y2="${yy}" stroke="#ded8ca" stroke-width="1"/>`;
      out += `<text x="${padL - 6}" y="${yy + 4}" text-anchor="end" font-size="10" fill="#5a655e">${v.toFixed(2)}</text>`;
    }
    out += `<line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + plotH}" stroke="#8d968f" stroke-width="1"/>`;
    out += `<line x1="${padL}" y1="${padT + plotH}" x2="${padL + plotW}" y2="${padT + plotH}" stroke="#8d968f" stroke-width="1"/>`;
    if (xLabel) out += `<text x="${padL + plotW / 2}" y="${H - 6}" text-anchor="middle" font-size="11" fill="#5a655e">${esc(xLabel)}</text>`;
    if (yLabel) out += `<text x="12" y="${padT + plotH / 2}" text-anchor="middle" font-size="11" fill="#5a655e" transform="rotate(-90 12 ${padT + plotH / 2})">${esc(yLabel)}</text>`;
    return { out, plotW, plotH, y, padL, padT };
  }

  function renderReliability() {
    const W = 560, H = 236, padL = 46, padR = 14, padT = 18, padB = 54;
    const a = chartAxes(W, H, padL, padR, padT, padB, "Stored calibration bin (raw confidence range)", "Accuracy / calibrated");
    let svg = a.out;
    const bins = state.reliability || [];
    const gw = a.plotW / bins.length;
    const barW = gw * 0.38;
    bins.forEach((b, i) => {
      const cx = a.padL + gw * (i + 0.5);
      const x0 = cx - barW / 2;
      const has = b.heldout_count > 0;
      const obs = has && b.observed_accuracy != null ? b.observed_accuracy : 0;
      const top = a.y(obs);
      const h = a.y(0) - top;
      if (has) {
        svg += `<rect x="${x0.toFixed(1)}" y="${top.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(0, h).toFixed(1)}" rx="2" fill="#2a7d58"><title>Bin ${b.bin}: observed accuracy ${fmt(obs, 3)} on n=${b.heldout_count}</title></rect>`;
        svg += `<text x="${cx}" y="${(top - 4).toFixed(1)}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#1c2420">${fmt(obs, 2)}</text>`;
      }
      if (has && b.mean_calibrated != null) {
        const yc = a.y(b.mean_calibrated);
        svg += `<line x1="${(x0 - 5).toFixed(1)}" y1="${yc.toFixed(1)}" x2="${(x0 + barW + 5).toFixed(1)}" y2="${yc.toFixed(1)}" stroke="#1c2420" stroke-width="2"/>`;
        svg += `<circle cx="${cx}" cy="${yc.toFixed(1)}" r="4" fill="#f3f0e8" stroke="#1c2420" stroke-width="2"><title>Mean calibrated score ${fmt(b.mean_calibrated, 3)}</title></circle>`;
        svg += `<text x="${(x0 + barW + 8).toFixed(1)}" y="${(yc - 5).toFixed(1)}" font-size="9.5" fill="#1c2420">cal ${fmt(b.mean_calibrated, 2)}</text>`;
      } else {
        svg += `<text x="${cx}" y="${a.y(0.5)}" text-anchor="middle" font-size="10" fill="#8d968f">n=0</text>`;
      }
      svg += `<text x="${cx}" y="${a.padT + a.plotH + 15}" text-anchor="middle" font-size="10" fill="#1c2420">[${fmt(b.lower, 2)}, ${fmt(Math.min(b.upper, 1), 2)}${b.upper > 1 ? ")" : ")"}</text>`;
      svg += `<text x="${cx}" y="${a.padT + a.plotH + 28}" text-anchor="middle" font-size="10" fill="#5a655e">n=${b.heldout_count} held-out</text>`;
    });
    $("reliability-chart").innerHTML =
      `<div class="chart-legend"><span><span class="legend-swatch" style="background:#2a7d58"></span>observed accuracy (held-out)</span><span><span class="legend-line"></span>mean calibrated score</span></div>` +
      `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Held-out reliability diagram">${svg}</svg>`;
  }

  function renderRisk() {
    const W = 560, H = 236, padL = 46, padR = 20, padT = 18, padB = 46;
    const a = chartAxes(W, H, padL, padR, padT, padB, "Coverage (accepted / 20 held-out items)", "Accepted error / upper bound");
    let svg = a.out;
    const g = state.gate;
    const rows = (state.sweep || []).slice().sort((r1, r2) => r1.coverage - r2.coverage);
    const x = (cov) => a.padL + a.plotW * cov;

    // Budget line
    if (g.budget <= 1) {
      const yb = a.y(g.budget);
      svg += `<line x1="${a.padL}" y1="${yb.toFixed(1)}" x2="${a.padL + a.plotW}" y2="${yb.toFixed(1)}" stroke="#a72920" stroke-width="1.6" stroke-dasharray="6 4"/>`;
      svg += `<text x="${a.padL + a.plotW - 4}" y="${(yb - 5).toFixed(1)}" text-anchor="end" font-size="10" font-weight="700" fill="#a72920">budget ${fmt(g.budget, 2)}</text>`;
    }
    // Observed error line (dotted ink)
    if (rows.length) {
      const ptsObs = rows.map((r) => `${x(r.coverage).toFixed(1)},${a.y(r.observed_error_rate).toFixed(1)}`).join(" ");
      svg += `<polyline points="${ptsObs}" fill="none" stroke="#5a655e" stroke-width="1.4" stroke-dasharray="2 4"/>`;
      const ptsUp = rows.map((r) => `${x(r.coverage).toFixed(1)},${a.y(r.error_upper_bound).toFixed(1)}`).join(" ");
      svg += `<polyline points="${ptsUp}" fill="none" stroke="#2a5d8f" stroke-width="2.4"/>`;
    }
    rows.forEach((r) => {
      const px = x(r.coverage), py = a.y(r.error_upper_bound), pyo = a.y(r.observed_error_rate);
      const isSel = !g.fallback_active && g.selected_threshold != null && Math.abs(r.threshold - g.selected_threshold) < 1e-9;
      svg += `<circle cx="${px.toFixed(1)}" cy="${pyo.toFixed(1)}" r="3.5" fill="#5a655e"><title>threshold ${fmt(r.threshold, 3)}: observed error ${fmt(r.observed_error_rate, 3)}, accepted ${r.accepted}/20</title></circle>`;
      svg += `<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="${isSel ? 6.5 : 4.5}" fill="${isSel ? "#a72920" : "#2a5d8f"}" stroke="${isSel ? "#1c2420" : "#fffdf8"}" stroke-width="${isSel ? 2 : 1.5}"><title>threshold ${fmt(r.threshold, 3)}: upper bound ${fmt(r.error_upper_bound, 3)}, accepted ${r.accepted}/20, mis-sorts ${r.mis_sorts}/${r.accepted}</title></circle>`;
      const lx = Math.min(px + 8, a.padL + a.plotW - 90);
      const ly = py - 10;
      svg += `<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" font-size="10" font-weight="${isSel ? 750 : 500}" fill="${isSel ? "#a72920" : "#1c2420"}">t=${fmt(r.threshold, 3)} (${r.accepted}/20, ${r.mis_sorts} miss)</text>`;
    });
    // x-axis ticks
    for (let i = 0; i <= 4; i++) {
      const v = i / 4;
      const xx = x(v);
      svg += `<text x="${xx}" y="${a.padT + a.plotH + 15}" text-anchor="middle" font-size="10" fill="#5a655e">${v.toFixed(2)}</text>`;
    }
    let caption = "";
    if (g.fallback_active) {
      caption = `Fallback active: no threshold selected from the sweep. Fixed conservative threshold ${fmt(g.fallback_threshold, 2)} gives accepted ${g.accepted}/${g.total}, mis-sorts ${g.mis_sorts}/${g.accepted}.`;
    } else if (g.selected_threshold == null) {
      caption = `No threshold meets budget ${fmt(g.budget, 2)} on the held-out sweep; the gate accepts none and abstains on all ${g.total}.`;
    } else {
      caption = `Selected threshold ${fmt(g.selected_threshold, 3)}: accepted ${g.accepted}/${g.total}, mis-sorts ${g.mis_sorts}/${g.accepted}, coverage ${fmt(g.coverage, 2)}, upper error bound ${fmt(g.error_upper_bound, 3)} <= budget ${fmt(g.budget, 2)}.`;
    }
    $("risk-chart").innerHTML =
      `<div class="chart-legend"><span><span class="legend-line" style="border-color:#2a5d8f"></span>95% upper bound on accepted error</span><span><span class="legend-line" style="border-top-style:dotted;border-color:#5a655e"></span>observed accepted error</span><span><span class="legend-dash"></span>target budget</span><span><span class="legend-swatch" style="background:#a72920;border-radius:50%"></span>selected threshold</span></div>` +
      `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Held-out risk-coverage curve">${svg}</svg>` +
      `<div class="chart-sub"><strong>${esc(caption)}</strong></div>`;
  }

  function renderCharts() {
    renderReliability();
    renderRisk();
  }

  function renderBasket() {
    const c = state.counters;
    const g = state.gate;
    $("basket-sub").textContent =
      `Exactly ${c.total} held-out items (split=heldout). Fit split (${state.catalog.fit} items) is used only to fit the calibration remap; held-out items are never used for calibration.`;
    $("always-summary").textContent = `${c.always_wrong}/${c.total} wrong-bin`;
    if (state.gate_on) {
      $("gate-col-title").textContent = g.fallback_active
        ? `Selective gate (fallback threshold ${fmt(g.selected_threshold, 2)})`
        : (g.selected_threshold == null ? "Selective gate (no threshold meets budget)" : `Selective gate (calibrated threshold ${fmt(g.selected_threshold, 3)})`);
      $("gate-summary").textContent = `${c.accepted} ACCEPT / ${c.abstentions} ABSTAIN`;
    } else {
      $("gate-col-title").textContent = "Gate OFF (raw always-guess routes)";
      $("gate-summary").textContent = `${c.always_wrong}/${c.total} wrong-bin`;
    }
    $("gate-col-title").style.color = state.gate_on ? "" : "var(--red)";

    $("always-list").innerHTML = state.heldout.map((card) => alwaysCardHtml(card)).join("");
    $("gate-list").innerHTML = state.heldout.map((card) => gateCardHtml(card)).join("");
    document.querySelectorAll(".sort-card").forEach((el) => {
      el.addEventListener("click", () => {
        selectedId = el.getAttribute("data-id");
        renderBasket();
        renderDetail();
        $("detail-panel").scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
    });
  }

  function alwaysCardHtml(card) {
    const ag = card.always_guess;
    const cls = ag.correct ? "" : "wrong";
    const sel = selectedId === card.id ? " selected" : "";
    const top = card.raw;
    return `<button type="button" class="sort-card ${cls}${sel}" data-id="${esc(card.id)}">
      <div class="card-top"><span class="card-name">${esc(card.name)}</span><span class="card-id">${esc(card.id)}</span></div>
      <div class="card-line">
        <span class="status-pill ${ag.correct ? "status-neutral" : "status-wrong"}">${ag.correct ? "correct" : "WRONG BIN"}</span>
        <span class="card-bin">${esc(ag.bin)}</span>
      </div>
      <div class="card-meta">raw confidence ${fmt(top.top_conf, 3)} (${esc(top.top_path)})${ag.correct ? "" : ` - fixture truth: ${esc(card.truth_bin)}`}</div>
    </button>`;
  }

  function gateCardHtml(card) {
    const gt = card.gate;
    const sel = selectedId === card.id ? " selected" : "";
    if (gt.decision === "ACCEPT") {
      if (!gt.correct) {
        return `<button type="button" class="sort-card wrong${sel}" data-id="${esc(card.id)}">
          <div class="card-top"><span class="card-name">${esc(card.name)}</span><span class="card-id">${esc(card.id)}</span></div>
          <div class="card-line"><span class="status-pill status-wrong">ACCEPT (WRONG BIN)</span><span class="card-bin">${esc(gt.bin)}</span></div>
          <div class="card-meta">calibrated ${fmt(gt.calibrated, 3)} vs threshold ${gt.threshold == null ? "none" : fmt(gt.threshold, 3)} - fixture truth: ${esc(card.truth_bin)}</div>
          <div class="card-note">${esc(gt.citation)}</div>
          <div class="card-note"><span class="impact-tag">Illustrative, not LCA</span>${esc(gt.impact_note)}</div>
        </button>`;
      }
      return `<button type="button" class="sort-card accepted${sel}" data-id="${esc(card.id)}">
        <div class="card-top"><span class="card-name">${esc(card.name)}</span><span class="card-id">${esc(card.id)}</span></div>
        <div class="card-line"><span class="status-pill status-accept">ACCEPT</span><span class="card-bin">${esc(gt.bin)}</span></div>
        <div class="card-note">${esc(gt.citation)}</div>
        <div class="card-note"><span class="impact-tag">Illustrative, not LCA</span>${esc(gt.impact_note)}</div>
        <div class="card-meta">calibrated ${fmt(gt.calibrated, 3)} vs threshold ${gt.threshold == null ? "none" : fmt(gt.threshold, 3)}${gt.gate_bypassed ? " - gate bypassed" : ""}${gt.answer && gt.answer.promoted ? " - promoted by answer" : ""}</div>
      </button>`;
    }
    const ab = gt.abstain;
    const answered = gt.answer ? ` - answered: ${esc(gt.answer.option_label)} (still ABSTAIN)` : "";
    return `<button type="button" class="sort-card abstained${sel}" data-id="${esc(card.id)}">
      <div class="card-top"><span class="card-name">${esc(card.name)}</span><span class="card-id">${esc(card.id)}</span></div>
      <div class="card-line"><span class="status-pill status-abstain">ABSTAIN</span><span class="card-meta">no bin assigned</span></div>
      <div class="card-line"><span class="card-bin">Top confusable: ${esc(ab.top_confusable_bin)}</span><span class="card-meta">conf ${fmt(ab.top_confusable_conf, 3)} - gap ${fmt(ab.confidence_gap, 3)}</span></div>
      <div class="card-note">${esc(ab.question)}</div>
      <div class="card-meta">calibrated ${fmt(gt.calibrated, 3)} vs threshold ${gt.threshold == null ? "none" : fmt(gt.threshold, 3)}${answered} - click to answer</div>
    </button>`;
  }

  function renderDetail() {
    const panel = $("detail-panel");
    if (!selectedId || !state) {
      panel.classList.add("hidden");
      return;
    }
    const card = state.heldout.find((c) => c.id === selectedId);
    if (!card) {
      panel.classList.add("hidden");
      return;
    }
    panel.classList.remove("hidden");
    $("detail-title").textContent = `${card.name} (${card.id})`;
    const raw = card.raw;
    const gt = card.gate;
    const ag = card.always_guess;

    const confList = Object.keys(raw.confidences).map((p) =>
      `${p} ${fmt(raw.confidences[p], 3)}`
    ).join(" | ");

    const left = `
      <div class="detail-meta">
        <strong>Descriptors:</strong> ${esc(card.descriptors)}<br>
        <strong>Material:</strong> ${esc(card.material)} &nbsp; <strong>Label:</strong> ${esc(card.label)} &nbsp; <strong>Condition:</strong> ${esc(card.condition)}<br>
        <strong>Fixture ground truth for this rule pack:</strong> ${esc(card.truth_path)} (${esc(card.truth_bin)})
      </div>
      <div class="result-card ${ag.correct ? "" : "wrong"}">
        <h3>Always-guess (no gate): ${ag.correct ? "correct route" : "WRONG BIN"}</h3>
        <div class="bin">${esc(ag.bin)}</div>
        <div class="rule-text">Raw classifier top path ${esc(raw.top_path)} at confidence ${fmt(raw.top_conf, 3)}; runner-up ${esc(raw.second_path || "n/a")} at ${fmt(raw.second_conf, 3)} (gap ${fmt(raw.gap, 3)}).</div>
        <div class="score-line">raw confidences: ${esc(confList)}</div>
      </div>`;

    let right = "";
    if (gt.decision === "ACCEPT") {
      const cls = gt.correct ? "accept" : "wrong";
      const pill = gt.gate_bypassed
        ? (gt.correct ? `<span class="status-pill status-neutral">GATE OFF - raw route</span>` : `<span class="status-pill status-wrong">GATE OFF - WRONG BIN</span>`)
        : (gt.correct ? `<span class="status-pill status-accept">ACCEPT</span>` : `<span class="status-pill status-wrong">ACCEPT (WRONG BIN)</span>`);
      let answerBlock = "";
      if (gt.answer) {
        const ans = gt.answer;
        answerBlock = `<div class="answer-note"><strong>Answer recorded:</strong> ${esc(ans.option_label)}. Recomputed raw top ${esc(ans.recomputed_raw.top_path)} at ${fmt(ans.recomputed_raw.top_conf, 3)}, calibrated ${fmt(ans.recomputed_calibrated, 3)} vs threshold ${fmt(gt.threshold == null ? 0 : gt.threshold, 3)}. ${ans.promoted ? "Cleared the threshold and promoted to ACCEPT." : "Did not clear the threshold."}</div>`;
      }
      right = `
        <div class="result-card ${cls}">
          <div style="margin-bottom:5px">${pill}</div>
          <h3>${esc(gt.bin)}</h3>
          <div class="citation">${esc(gt.citation)}</div>
          <div class="rule-text">${esc(gt.rule_text || "")}</div>
          <div class="impact-box"><span class="impact-tag">Illustrative - not an LCA</span>${esc(gt.impact_note)}<br><span class="card-meta">${esc(gt.impact_disclaimer)}</span></div>
          ${gt.note ? `<div class="answer-note"><strong>${esc(gt.note)}</strong></div>` : ""}
          ${answerBlock}
          <div class="score-line">calibrated score ${fmt(gt.calibrated, 3)} ${gt.threshold == null ? "(no threshold: gate off or budget not met)" : `vs selected threshold ${fmt(gt.threshold, 3)}`}</div>
        </div>`;
    } else {
      const ab = gt.abstain;
      const ans = gt.answer;
      const opts = (ab.question_options || []).map((o) => {
        const sel = answers[card.id] === o.id ? " selected" : "";
        return `<button type="button" class="option-btn${sel}" data-option="${esc(o.id)}">${esc(o.id)}. ${esc(o.label)}</button>`;
      }).join("");
      let answerBlock = "";
      if (ans) {
        answerBlock = `<div class="answer-note"><strong>Answer recorded:</strong> ${esc(ans.option_label)}. Recomputed raw top ${esc(ans.recomputed_raw.top_path)} at ${fmt(ans.recomputed_raw.top_conf, 3)}, calibrated ${fmt(ans.recomputed_calibrated, 3)} vs threshold ${gt.threshold == null ? "none" : fmt(gt.threshold, 3)}. ${ans.promoted ? "Promoted to ACCEPT." : "Still below the selected threshold, so the card remains ABSTAIN with the safe fallback."}</div>`;
      } else {
        answerBlock = `<div class="answer-note">Answering asks exactly one question. The card is recomputed and promotes only if the calibrated score clears the selected threshold${gt.threshold == null ? " (no threshold is selected under this budget)" : " (" + fmt(gt.threshold, 3) + ")"}.</div>`;
      }
      right = `
        <div class="result-card abstain">
          <div style="margin-bottom:5px"><span class="status-pill status-abstain">ABSTAIN</span></div>
          <h3>No bin assigned: ABSTAIN with one question</h3>
          <dl class="abstain-facts">
            <dt>Top confusable path</dt><dd>${esc(ab.top_confusable_path)} - ${esc(ab.top_confusable_bin)}</dd>
            <dt>Confidence (raw / calibrated)</dt><dd>${fmt(ab.top_confusable_conf, 3)} raw / ${fmt(ab.top_confusable_calibrated, 3)} calibrated</dd>
            <dt>Confidence gap to next path</dt><dd>${fmt(ab.confidence_gap, 3)} (next: ${esc(ab.next_path || "n/a")} - ${esc(ab.next_bin || "n/a")} at ${fmt(ab.next_conf, 3)})</dd>
            <dt>Selected threshold</dt><dd>${gt.threshold == null ? "none (no threshold meets budget)" : fmt(gt.threshold, 3)}</dd>
          </dl>
          <div class="safe-fallback"><strong>Safe fallback instead of a bin:</strong> ${esc(ab.safe_fallback)}</div>
          ${answerBlock}
        </div>
        <div class="question-box">
          <h3>One clarifying question</h3>
          <p class="question-text">${esc(ab.question)}</p>
          <div class="question-options">${opts}</div>
        </div>`;
    }
    $("detail-body").innerHTML = `<div class="detail-grid"><div>${left}</div><div>${right}</div></div>`;
  }

  window.addEventListener("DOMContentLoaded", boot);
})();
