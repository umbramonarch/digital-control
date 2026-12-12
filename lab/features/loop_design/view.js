export async function mount(ctx) {
  let state = {
    vin_v: 24,
    temp_c: 25,
    profile: "reference_real",
    load_label: "short",
    iref_a: 120,
  };
  let lastData = null;
  let lastAc = null;
  let acReqSeq = 0;

  ctx.slots.controls.innerHTML = `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>V_in</span></label>
      <div class="seg-group" id="ld-vin">
        <button type="button" class="seg-btn" data-val="18">18 V</button>
        <button type="button" class="seg-btn active" data-val="24">24 V</button>
        <button type="button" class="seg-btn" data-val="30">30 V</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>T_amb</span></label>
      <div class="seg-group" id="ld-temp">
        <button type="button" class="seg-btn active" data-val="25">25 &deg;C</button>
        <button type="button" class="seg-btn" data-val="70">70 &deg;C</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Parts</span></label>
      <div class="seg-group" id="ld-prof">
        <button type="button" class="seg-btn active" data-val="reference_real">Real Loss</button>
        <button type="button" class="seg-btn" data-val="selected">Selected BOM</button>
        <button type="button" class="seg-btn" data-val="ideal">Ideal</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Fault Load</span></label>
      <div class="seg-group" id="ld-load">
        <button type="button" class="seg-btn active" data-val="short">Short 0.05 &Omega;</button>
        <button type="button" class="seg-btn" data-val="85a">85 A</button>
        <button type="button" class="seg-btn" data-val="45a">45 A</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>I_ref Phase</span></label>
      <div class="seg-group" id="ld-iref">
        <button type="button" class="seg-btn active" data-val="120">120 A</button>
        <button type="button" class="seg-btn" data-val="60">60 A</button>
        <button type="button" class="seg-btn" data-val="30">30 A</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Plant Verification</span></label>
      <button type="button" class="ld-btn" id="ld-ac-btn">Run SIMBA AC Sweep</button>
    </div>
  `;

  function validIrefsFor(loadLabel) {
    if (loadLabel === "short") return [120, 60, 30];
    if (loadLabel === "85a") return [60, 30];
    return [30];
  }

  function syncIrefButtons() {
    const allowed = validIrefsFor(state.load_label);
    if (!allowed.includes(state.iref_a)) {
      state.iref_a = allowed[0];
    }
    const btns = ctx.slots.controls.querySelectorAll("#ld-iref .seg-btn");
    for (const btn of btns) {
      const val = Number(btn.dataset.val);
      btn.disabled = !allowed.includes(val);
      btn.classList.toggle("active", val === state.iref_a);
    }
  }

  function renderBodePlots() {
    if (!lastData) return;
    const f = lastData.frequencies_hz;
    const magTraces = [
      {
        x: f,
        y: lastData.loop_mag_db,
        name: "Loop |L(z)| (dB)",
        type: "scatter",
        mode: "lines",
        line: { width: 2.2 },
      },
      {
        x: f,
        y: lastData.plant_mag_db,
        name: "Plant |G_id(s)| (dB)",
        type: "scatter",
        mode: "lines",
        line: { width: 1.5, dash: "dot" },
      },
    ];
    const phTraces = [
      {
        x: f,
        y: lastData.loop_phase_deg,
        name: "Loop Phase (deg)",
        type: "scatter",
        mode: "lines",
        line: { width: 2.2 },
      },
      {
        x: f,
        y: lastData.plant_phase_deg,
        name: "Plant Phase (deg)",
        type: "scatter",
        mode: "lines",
        line: { width: 1.5, dash: "dot" },
      },
    ];

    if (lastAc && lastAc.ok && lastAc.corner_id === lastData.corner_id) {
      magTraces.push({
        x: lastAc.frequencies_hz,
        y: lastAc.simba_mag_db,
        name: "SIMBA Switched |G_id| (dB)",
        type: "scatter",
        mode: "markers",
        marker: { size: 7, symbol: "diamond" },
      });
      phTraces.push({
        x: lastAc.frequencies_hz,
        y: lastAc.simba_phase_deg,
        name: "SIMBA Switched Phase (deg)",
        type: "scatter",
        mode: "markers",
        marker: { size: 7, symbol: "diamond" },
      });
    }

    const magHead = ctx.slots.primary.querySelector("#ld-mag-head");
    if (magHead) magHead.textContent = `Magnitude Bode — ${lastData.corner_id}`;
    const fMin = f[0];
    const fMax = f[f.length - 1];
    ctx.api.renderPlot(ctx.slots.primary.querySelector("#ld-plot-mag"), magTraces, {
      xaxis: { title: "Frequency (Hz)", type: "log" },
      yaxis: { title: "Magnitude (dB)" },
      shapes: [
        { type: "line", x0: fMin, x1: fMax, y0: 0, y1: 0, line: { width: 1, dash: "dash", color: "#64748b" } },
        { type: "line", x0: fMin, x1: fMax, y0: -12, y1: -12, line: { width: 1, dash: "dot", color: "#e05d53" } },
      ],
      height: 310,
    });

    ctx.api.renderPlot(ctx.slots.primary.querySelector("#ld-plot-ph"), phTraces, {
      xaxis: { title: "Frequency (Hz)", type: "log" },
      yaxis: { title: "Phase (deg)" },
      shapes: [
        { type: "line", x0: fMin, x1: fMax, y0: -180, y1: -180, line: { width: 1, dash: "dash", color: "#e05d53" } },
        { type: "line", x0: fMin, x1: fMax, y0: -135, y1: -135, line: { width: 1, dash: "dot", color: "#3fb96c" } },
      ],
      height: 295,
    });

    const acTag = ctx.slots.primary.querySelector("#ld-ac-tag");
    if (acTag) {
      if (lastAc && lastAc.ok && lastAc.corner_id === lastData.corner_id) {
        acTag.textContent = `SIMBA AC ${lastAc.wall_time_s.toFixed(2)} s | err <= ${lastAc.max_mag_err_db.toFixed(2)} dB / ${lastAc.max_ph_err_deg.toFixed(1)} deg`;
      } else {
        acTag.textContent = "Analytical + SIMBA ready";
      }
    }
  }

  async function refresh() {
    syncIrefButtons();
    ctx.setStatus("Computing digital loop Bode and 36-corner stability...", "busy");
    const data = await ctx.api.fetchJson("/api/loop_design", { method: "POST", body: state });
    if (!ctx.isActive()) return;
    if (!data || !data.ok) {
      ctx.setStatus("Loop design request failed", "error");
      return;
    }
    lastData = data;

    const pmBadge = data.all_margins_ok ? "PASS" : "FAIL";
    ctx.slots.kpis.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Tuned Digital PI</div>
        <div class="kpi-val">${data.kp.toFixed(6)}</div>
        <div class="kpi-sub">Ki ${data.ki.toFixed(4)} | k_dv ${data.vout_ff_lead.toFixed(2)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">All-Corner Worst Margins</div>
        <div class="kpi-val">${(data.all_min_pm_deg || 0).toFixed(1)}&deg; / ${(data.all_min_gm_db || 0).toFixed(2)} dB</div>
        <div class="kpi-sub">${pmBadge} (target &ge;45&deg; / &ge;12 dB)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Active Corner</div>
        <div class="kpi-val">${data.active_fc_hz ? data.active_fc_hz.toFixed(0) : "--"} Hz</div>
        <div class="kpi-sub">PM ${(data.active_pm_deg || 0).toFixed(1)}&deg; | GM ${(data.active_gm_db || 0).toFixed(2)} dB</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Reaction &amp; Quantisation</div>
        <div class="kpi-val">${data.worst_reaction_ms.toFixed(3)} ms</div>
        <div class="kpi-sub">DPWM ${data.quant_worst_pct.toFixed(3)}% | ADC desat ${data.adc_desat_current_a.toFixed(0)} A</div>
      </div>
    `;

    const stepsHtml = data.workflow_steps.map((st) => `
      <div class="ld-step">
        <div class="ld-step-head">
          <span class="ld-step-idx">STEP ${st.index}</span>
          <span class="ld-step-val">${escapeHtml(st.value)}</span>
        </div>
        <div class="ld-step-title">${escapeHtml(st.title)}</div>
        <div class="ld-step-detail">${escapeHtml(st.detail)}</div>
      </div>
    `).join("");

    const eqRows = data.equations.map((eq, idx) => `
      <div class="ld-eq-row">
        <div class="ld-eq-meta">
          <div class="ld-eq-name">${escapeHtml(eq.label)}</div>
          <div class="ld-eq-val mono">${Number(eq.value).toPrecision(4)} ${escapeHtml(eq.unit)}</div>
        </div>
        <div class="ld-eq-math" id="ld-eq-${idx}"></div>
      </div>
    `).join("");

    ctx.slots.primary.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Digital Current-Loop Design Workflow</h3><span class="tag">${escapeHtml(data.profile)}</span></div>
        <div class="ld-steps">${stepsHtml}</div>
      </div>
      <div class="panel">
        <div class="panel-head"><h3>Bode Plots &amp; SIMBA Plant AC Validation</h3><span class="tag" id="ld-ac-tag">Analytical + SIMBA ready</span></div>
        <div class="plot-card">
          <div class="plot-subhead" id="ld-mag-head">Magnitude Bode</div>
          <div id="ld-plot-mag" class="ld-plot"></div>
        </div>
        <div class="plot-card">
          <div class="plot-subhead">Phase Bode (Target PM &ge; 45&deg; at 0 dB, GM &ge; 12 dB at &minus;180&deg;)</div>
          <div id="ld-plot-ph" class="ld-plot"></div>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><h3>Controller &amp; Plant Transfer Equations</h3><span class="tag">100 kHz / 1.5*Ts</span></div>
        <div class="ld-eq-list">${eqRows}</div>
        <div class="ld-quant-bar">
          <span>ADC LSB: <strong class="mono">${(data.adc_lsb_a * 1000).toFixed(1)} mA</strong></span>
          <span>DPWM LSB: <strong class="mono">${(data.dpwm_lsb * 1e4).toFixed(3)}e-4</strong></span>
          <span>Worst quantization step: <strong class="mono">${data.quant_worst_pct.toFixed(3)} %</strong></span>
          <span class="badge ${data.quant_passed ? "badge-pass" : "badge-fail"}">${data.quant_passed ? "PASS <= 1%" : "FAIL"}</span>
        </div>
      </div>
    `;

    const exclHtml = data.excluded_corners.map((ex) => `
      <div class="ld-excl-item">
        <strong>${escapeHtml(ex.load)}</strong> (${escapeHtml(ex.setpoint)}): ${escapeHtml(ex.reason)}
      </div>
    `).join("");

    const marginRows = data.margins_table.map((row) => `
      <tr>
        <td class="mono">${row.vin_v.toFixed(0)} V</td>
        <td>${escapeHtml(row.load_label)}</td>
        <td class="mono">${row.iref_a.toFixed(0)} A</td>
        <td class="mono">${row.temp_c.toFixed(0)} C</td>
        <td class="mono">${row.fc_hz ? row.fc_hz.toFixed(0) : "--"} Hz</td>
        <td class="mono">${row.pm_deg ? row.pm_deg.toFixed(1) : "--"}&deg;</td>
        <td class="mono">${row.gm_db ? row.gm_db.toFixed(2) : "--"} dB</td>
        <td><span class="badge ${row.passed ? "badge-pass" : "badge-fail"}">${row.passed ? "PASS" : "FAIL"}</span></td>
      </tr>
    `).join("");

    const rxRows = data.reaction_cases.filter((c) => c.profile === data.profile).map((c) => `
      <tr>
        <td>${escapeHtml(c.fault)} (${escapeHtml(c.transition)})</td>
        <td class="mono">${c.vin_v.toFixed(0)} V</td>
        <td class="mono">${c.temp_c.toFixed(0)} C</td>
        <td class="mono">${c.reaction_ms !== null ? c.reaction_ms.toFixed(3) + " ms" : "--"}</td>
        <td class="mono">${c.peak_i_a.toFixed(1)} A</td>
        <td><span class="badge ${c.passed ? "badge-pass" : "badge-fail"}">${c.passed ? "PASS" : "FAIL"}</span></td>
      </tr>
    `).join("");

    ctx.slots.secondary.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Regulating Corner Margins</h3><span class="tag">36 corners (${escapeHtml(data.profile)})</span></div>
        <div class="ld-excl">${exclHtml}</div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Vin</th><th>Load</th><th>Iref</th><th>T</th><th>fc</th><th>PM</th><th>GM</th><th>Status</th></tr></thead>
            <tbody>${marginRows}</tbody>
          </table>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><h3>Firmware-in-Loop Reaction Times</h3><span class="tag">${escapeHtml(data.reaction_binding_case)}</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Fault / Step</th><th>Vin</th><th>T</th><th>Reaction</th><th>Peak i_L</th><th>Status</th></tr></thead>
            <tbody>${rxRows}</tbody>
          </table>
        </div>
      </div>
    `;

    data.equations.forEach((eq, idx) => {
      const el = ctx.slots.primary.querySelector(`#ld-eq-${idx}`);
      if (el) ctx.api.renderMath(el, eq.latex);
    });
    renderBodePlots();
    ctx.setStatus(`Loop design loaded (${data.corner_id})`, "ok");
  }

  async function runAcSweep() {
    const seq = ++acReqSeq;
    const btn = ctx.slots.controls.querySelector("#ld-ac-btn");
    if (btn) btn.disabled = true;
    ctx.setStatus("Running live SIMBA AC sweep on switched plant...", "busy");
    try {
      const payload = { ...state, _client_key: ctx.slide.id };
      const res = await ctx.api.runJob("/api/loop_design/ac_sweep", payload, (ev) => {
        if (ev.message && seq === acReqSeq && ctx.isActive()) ctx.setStatus(ev.message, "busy");
      });
      if (!ctx.isActive() || seq !== acReqSeq || !res) return;
      if (!res.ok) {
        ctx.setStatus("SIMBA AC sweep failed", "error");
        return;
      }
      lastAc = res;
      renderBodePlots();
      ctx.setStatus(
        `SIMBA AC sweep ${res.wall_time_s.toFixed(2)} s: max err ${res.max_mag_err_db.toFixed(2)} dB / ${res.max_ph_err_deg.toFixed(1)} deg`,
        "ok",
      );
    } catch (err) {
      if (ctx.isActive() && seq === acReqSeq) ctx.setStatus("SIMBA AC sweep error: " + String(err), "error");
    } finally {
      if (ctx.isActive() && btn) btn.disabled = false;
    }
  }

  const trigger = ctx.debounce(refresh, 90);
  function bindSeg(id, key, numeric = false) {
    const wrap = ctx.slots.controls.querySelector(id);
    if (!wrap) return;
    wrap.addEventListener("click", (ev) => {
      const btn = ev.target.closest(".seg-btn");
      if (!btn || btn.disabled) return;
      for (const b of wrap.querySelectorAll(".seg-btn")) b.classList.remove("active");
      btn.classList.add("active");
      state[key] = numeric ? Number(btn.dataset.val) : btn.dataset.val;
      trigger();
    });
  }
  bindSeg("#ld-vin", "vin_v", true);
  bindSeg("#ld-temp", "temp_c", true);
  bindSeg("#ld-prof", "profile", false);
  bindSeg("#ld-load", "load_label", false);
  bindSeg("#ld-iref", "iref_a", true);

  const acBtn = ctx.slots.controls.querySelector("#ld-ac-btn");
  if (acBtn) acBtn.addEventListener("click", runAcSweep);

  await refresh();
  await runAcSweep();
}

function escapeHtml(txt) {
  return String(txt)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}
