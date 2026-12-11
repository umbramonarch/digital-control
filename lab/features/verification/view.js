export async function mount(ctx) {
  let state = {
    parts: "selected",
    include_mission: true,
    force: false,
  };

  ctx.slots.controls.innerHTML = `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Parts Profile</span></label>
      <div class="seg-group" id="vf-parts">
        <button type="button" class="seg-btn active" data-val="selected">Selected</button>
        <button type="button" class="seg-btn" data-val="reference_real">Ref Real</button>
        <button type="button" class="seg-btn" data-val="ideal">Ideal</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Mission Gate</span></label>
      <div class="seg-group" id="vf-mission">
        <button type="button" class="seg-btn active" data-val="1">Full 7 Gates</button>
        <button type="button" class="seg-btn" data-val="0">Gates 1-6</button>
      </div>
    </div>
    <div class="ctrl-group">
      <button type="button" id="vf-rerun" class="vf-btn">Re-run Verification Live</button>
    </div>
  `;

  ctx.slots.primary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>End-to-End Verification Matrix</h3><span class="tag" id="vf-summary-tag">--</span></div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Gate</th><th>Layer</th><th>Measured</th><th>Target</th><th>Status</th><th>Evidence</th></tr></thead>
          <tbody id="vf-gates-body"></tbody>
        </table>
      </div>
    </div>
  `;

  ctx.slots.secondary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>Excluded Saturated Bode Corners</h3><span class="tag" id="vf-excl-tag">--</span></div>
      <div class="table-wrap vf-scroll">
        <table class="data-table">
          <thead><tr><th>Load</th><th>Setpoint</th><th>Exclusion Reason</th></tr></thead>
          <tbody id="vf-excl-body"></tbody>
        </table>
      </div>
    </div>
  `;

  async function refresh(forceLive) {
    ctx.setStatus(forceLive ? "Running live 7-gate verification suite..." : "Loading verification matrix...", "busy");
    try {
      const payload = {
        parts: state.parts,
        include_mission: state.include_mission,
        force: Boolean(forceLive),
        _client_key: ctx.slide.id,
      };
      const data = await ctx.api.runJob("/api/verification", payload, (ev) => {
        if (ev.message) ctx.setStatus(ev.message, "busy");
      });
      if (!data) return;

      const missionStr = data.mission_worst_rx_ms !== null && data.mission_worst_rx_ms !== undefined
        ? `${data.mission_worst_rx_ms.toFixed(3)} ms`
        : "skipped";

      ctx.slots.kpis.innerHTML = `
        <div class="kpi-card"><div class="kpi-label">Verification Verdict</div><div class="kpi-val">${data.ok ? "ALL PASS" : "FAIL"} (${data.assertions_passed}/${data.assertions_total})</div><div class="kpi-sub">Profile: ${escapeHtml(data.parts)}</div></div>
        <div class="kpi-card"><div class="kpi-label">Worst Bode Margins</div><div class="kpi-val">${data.min_pm_deg.toFixed(1)}&deg; / ${data.min_gm_db.toFixed(1)} dB</div><div class="kpi-sub">Req &ge; 45&deg; PM, &ge; 12 dB GM</div></div>
        <div class="kpi-card"><div class="kpi-label">SIMBA Matrix / SS Short</div><div class="kpi-val">${data.simba_matrix_worst_rx_ms.toFixed(3)} / ${data.soft_start_short_rx_ms.toFixed(3)} ms</div><div class="kpi-sub">Mission worst ${missionStr}</div></div>
        <div class="kpi-card"><div class="kpi-label">Suite Runtime</div><div class="kpi-val">${data.wall_time_s.toFixed(1)} s</div><div class="kpi-sub">${data.cached ? "Verified cache" : "Live verification"}</div></div>
      `;

      const tag = ctx.slots.primary.querySelector("#vf-summary-tag");
      if (tag) tag.textContent = `${data.assertions_passed} / ${data.assertions_total} PASS`;

      const body = ctx.slots.primary.querySelector("#vf-gates-body");
      body.innerHTML = (data.gates || []).map((g) => `
        <tr>
          <td><strong>${escapeHtml(g.name)}</strong></td>
          <td class="mono">${escapeHtml(g.category)}</td>
          <td class="mono">${escapeHtml(g.metric)}</td>
          <td class="mono">${escapeHtml(g.target)}</td>
          <td><span class="badge ${g.passed ? "badge-pass" : "badge-fail"}">${g.passed ? "PASS" : "FAIL"}</span></td>
          <td>${escapeHtml(g.detail)}</td>
        </tr>
      `).join("");

      const excl = data.excluded_corners || [];
      const exclTag = ctx.slots.secondary.querySelector("#vf-excl-tag");
      if (exclTag) exclTag.textContent = `${excl.length} corners`;
      const exclBody = ctx.slots.secondary.querySelector("#vf-excl-body");
      exclBody.innerHTML = excl.map((e) => `
        <tr>
          <td>${escapeHtml(e.load)}</td>
          <td class="mono">${escapeHtml(e.setpoint)}</td>
          <td>${escapeHtml(e.reason)}</td>
        </tr>
      `).join("");

      ctx.setStatus(`Verification ${data.ok ? "ALL PASS" : "FAIL"} (${data.assertions_passed}/${data.assertions_total})`, data.ok ? "ok" : "error");
    } catch (err) {
      ctx.setStatus(String(err), "error");
    }
  }

  ctx.slots.controls.querySelectorAll("#vf-parts .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      ctx.slots.controls.querySelectorAll("#vf-parts .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.parts = btn.dataset.val;
      refresh(false);
    });
  });

  ctx.slots.controls.querySelectorAll("#vf-mission .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      ctx.slots.controls.querySelectorAll("#vf-mission .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.include_mission = btn.dataset.val === "1";
      refresh(false);
    });
  });

  ctx.slots.controls.querySelector("#vf-rerun").addEventListener("click", () => {
    refresh(true);
  });

  await refresh(false);
}

function escapeHtml(txt) {
  return String(txt || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
