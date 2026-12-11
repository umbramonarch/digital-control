export async function mount(ctx) {
  let state = {
    vin_v: 24,
    parts: "selected",
    quantize: true,
    load_mode: "quint4_mission",
    constant_load_ohm: 0.282353,
    constant_dur_val: 30,
    constant_dur_unit: "ms",
    constant_delay_ms: 5,
    custom_steps: [
      { label: "nominal_20a", load_ohm: 1.18, dur_val: 15, dur_unit: "ms" },
      { label: "overload_45a", load_ohm: 0.533333, dur_val: 25, dur_unit: "ms" },
      { label: "short_005", load_ohm: 0.05, dur_val: 25, dur_unit: "ms" },
    ],
  };

  const QUINT4_STEPS = [
    { label: "nominal_start", load_ohm: 1.18, dur_val: 200, dur_unit: "ms" },
    { label: "short_1", load_ohm: 0.05, dur_val: 555.1, dur_unit: "ms" },
    { label: "latch_recover_1", load_ohm: 1.18, dur_val: 60.193, dur_unit: "s" },
    { label: "overload_45a", load_ohm: 0.533333, dur_val: 510.1, dur_unit: "ms" },
    { label: "latch_recover_2", load_ohm: 1.18, dur_val: 59.993, dur_unit: "s" },
    { label: "overload_85a", load_ohm: 0.282353, dur_val: 540.1, dur_unit: "ms" },
    { label: "latch_recover_3", load_ohm: 1.18, dur_val: 60.193, dur_unit: "s" },
    { label: "short_2", load_ohm: 0.05, dur_val: 595.1, dur_unit: "ms" },
  ];

  ctx.slots.controls.innerHTML = `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>V_in</span><strong id="mp-vin-val">24 V</strong></label>
      <input id="mp-vin" type="range" min="18" max="30" step="1" value="24" />
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Parts Profile</span></label>
      <div class="seg-group" id="mp-parts">
        <button type="button" class="seg-btn active" data-val="selected">Selected</button>
        <button type="button" class="seg-btn" data-val="reference_real">Ref Real</button>
        <button type="button" class="seg-btn" data-val="ideal">Ideal</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>MCU Quantization</span></label>
      <div class="seg-group" id="mp-quant">
        <button type="button" class="seg-btn active" data-val="1">12b / 11b</button>
        <button type="button" class="seg-btn" data-val="0">Float</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Output Load Mode</span></label>
      <div class="seg-group" id="mp-mode">
        <button type="button" class="seg-btn active" data-val="quint4_mission">QUINT4 Mission</button>
        <button type="button" class="seg-btn" data-val="constant">Constant Load</button>
        <button type="button" class="seg-btn" data-val="variable">Variable Load</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Thermal Corners</span></label>
      <span class="tag">Dual-Temp: 25 &deg;C &amp; 70 &deg;C</span>
    </div>
    <div class="ctrl-group">
      <button type="button" id="mp-run" class="mp-run-btn">Run Live SIMBA (25 &deg;C &amp; 70 &deg;C)</button>
    </div>
  `;

  ctx.slots.primary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>Output Load Profile Designer</h3><span class="tag" id="mp-dur-tag">182.78 s</span></div>
      <div id="mp-designer"></div>
    </div>
    <div class="panel">
      <div class="panel-head"><h3>Inductor Current i_L &mdash; 25 &deg;C vs 70 &deg;C</h3><span class="tag" id="mp-solver-tag">Live SIMBA Continuous</span></div>
      <div id="mp-overview-plot" class="plot-box"></div>
    </div>
    <div class="panel">
      <div class="panel-head"><h3>Output Voltage V_out (25 &deg;C vs 70 &deg;C) &amp; FSM State</h3><span class="tag">Continuous Trace</span></div>
      <div id="mp-vout-plot" class="plot-box"></div>
    </div>
  `;

  ctx.slots.secondary.innerHTML = `
    <div class="mp-tables">
      <div class="panel">
        <div class="panel-head"><h3>25 &deg;C vs 70 &deg;C Thermal Delta</h3><span class="tag">SIMBA Dual-Temp</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Metric</th><th>25 &deg;C</th><th>70 &deg;C</th><th>Delta</th><th>Unit</th><th>Note</th></tr></thead>
            <tbody id="mp-delta-body"></tbody>
          </table>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><h3>Simulation Verification &amp; Step Metrics</h3><span class="tag" id="mp-assert-tag">--</span></div>
        <div class="table-wrap mp-scroll">
          <table class="data-table">
            <thead><tr><th>Temp</th><th>Step / Phase</th><th>Check</th><th>Measured</th><th>Target</th><th>Status</th></tr></thead>
            <tbody id="mp-assert-body"></tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  function toSec(val, unit) {
    const n = Math.max(0.0001, Number(val) || 1);
    return unit === "s" ? n : n / 1000.0;
  }

  function totalDurationStr() {
    if (state.load_mode === "quint4_mission") return "182.78 s";
    if (state.load_mode === "constant") {
      const s = (Math.max(0, Number(state.constant_delay_ms) || 0) / 1000.0) + toSec(state.constant_dur_val, state.constant_dur_unit);
      return s >= 1.0 ? `${s.toFixed(2)} s` : `${(s * 1000.0).toFixed(1)} ms`;
    }
    const s = state.custom_steps.reduce((acc, st) => acc + toSec(st.dur_val, st.dur_unit), 0.0);
    return s >= 1.0 ? `${s.toFixed(2)} s` : `${(s * 1000.0).toFixed(1)} ms`;
  }

  function updateDurTag() {
    const tag = ctx.slots.primary.querySelector("#mp-dur-tag");
    if (tag) tag.textContent = `Duration: ${totalDurationStr()} @ 25 & 70 C`;
  }

  function renderDesigner() {
    const box = ctx.slots.primary.querySelector("#mp-designer");
    updateDurTag();
    if (state.load_mode === "quint4_mission") {
      box.innerHTML = `
        <div class="mp-des-bar">
          <span class="muted">Full QUINT4 timeline: 200 ms nominal &rarr; Short 1 (120/60/30 A) &rarr; 60 s latch &rarr; 45 A (P3) &rarr; 60 s latch &rarr; 85 A (P2/P3) &rarr; 60 s latch &rarr; Short 2. Both 25 &deg;C and 70 &deg;C simulated in parallel.</span>
          <button type="button" id="mp-clone-var" class="mp-sm-btn">Customize in Variable Mode</button>
        </div>
      `;
      box.querySelector("#mp-clone-var").addEventListener("click", () => {
        state.custom_steps = QUINT4_STEPS.map((s) => ({ ...s }));
        setLoadMode("variable");
      });
      return;
    }

    if (state.load_mode === "constant") {
      const estI = state.vin_v / Math.max(state.constant_load_ohm, 0.005);
      box.innerHTML = `
        <div class="mp-const-grid">
          <div class="mp-presets">
            <span class="muted">Presets:</span>
            <button type="button" class="mp-sm-btn" data-ohm="2.4">10 A Light</button>
            <button type="button" class="mp-sm-btn" data-ohm="1.18">20 A Nom</button>
            <button type="button" class="mp-sm-btn" data-ohm="0.533333">45 A Overload</button>
            <button type="button" class="mp-sm-btn" data-ohm="0.282353">85 A Overload</button>
            <button type="button" class="mp-sm-btn" data-ohm="0.05">Short (0.05 &Omega;)</button>
          </div>
          <div class="mp-const-fields">
            <label><span>Est. Load Current (A)</span><input id="mp-c-amps" type="number" step="1" min="1" max="500" value="${estI.toFixed(1)}" /></label>
            <label><span>R_load (&Omega;)</span><input id="mp-c-ohm" type="number" step="0.01" min="0.02" max="50" value="${state.constant_load_ohm}" /></label>
            <label><span>Load On-Time</span><div class="mp-dur-pair"><input id="mp-c-dur" type="number" step="1" min="1" max="200000" value="${state.constant_dur_val}" /><select id="mp-c-unit"><option value="ms" ${state.constant_dur_unit === "ms" ? "selected" : ""}>ms</option><option value="s" ${state.constant_dur_unit === "s" ? "selected" : ""}>s</option></select></div></label>
            <label><span>Pre-Load Delay (ms)</span><input id="mp-c-delay" type="number" step="1" min="0" max="5000" value="${state.constant_delay_ms}" /></label>
          </div>
        </div>
      `;
      const ampsIn = box.querySelector("#mp-c-amps");
      const ohmIn = box.querySelector("#mp-c-ohm");
      box.querySelectorAll(".mp-presets .mp-sm-btn").forEach((b) => {
        b.addEventListener("click", () => {
          state.constant_load_ohm = Number(b.dataset.ohm);
          ohmIn.value = String(state.constant_load_ohm);
          ampsIn.value = (state.vin_v / state.constant_load_ohm).toFixed(1);
          updateDurTag();
        });
      });
      ampsIn.addEventListener("input", () => {
        const a = Math.max(0.5, Number(ampsIn.value) || 20);
        state.constant_load_ohm = Number((state.vin_v / a).toFixed(4));
        ohmIn.value = String(state.constant_load_ohm);
      });
      ohmIn.addEventListener("input", () => {
        const r = Math.max(0.02, Number(ohmIn.value) || 1.18);
        state.constant_load_ohm = r;
        ampsIn.value = (state.vin_v / r).toFixed(1);
      });
      box.querySelector("#mp-c-dur").addEventListener("input", (e) => {
        state.constant_dur_val = Math.max(0.1, Number(e.target.value) || 1);
        updateDurTag();
      });
      box.querySelector("#mp-c-unit").addEventListener("change", (e) => {
        state.constant_dur_unit = e.target.value;
        updateDurTag();
      });
      box.querySelector("#mp-c-delay").addEventListener("input", (e) => {
        state.constant_delay_ms = Math.max(0, Number(e.target.value) || 0);
        updateDurTag();
      });
      return;
    }

    const rowsHtml = state.custom_steps.map((st, idx) => `
      <tr data-idx="${idx}">
        <td class="mono">${idx + 1}</td>
        <td><input class="mp-in mp-in-lbl" type="text" value="${escapeHtml(st.label)}" /></td>
        <td>
          <select class="mp-in mp-in-preset">
            <option value="">Custom</option>
            <option value="2.4">10 A (2.4 &Omega;)</option>
            <option value="1.18">20 A (1.18 &Omega;)</option>
            <option value="0.533333">45 A (0.533 &Omega;)</option>
            <option value="0.282353">85 A (0.282 &Omega;)</option>
            <option value="0.05">Short (0.05 &Omega;)</option>
          </select>
        </td>
        <td><input class="mp-in mp-in-ohm mono" type="number" step="0.01" min="0.02" max="50" value="${st.load_ohm}" /></td>
        <td class="mono mp-est-i">${(state.vin_v / Math.max(st.load_ohm, 0.005)).toFixed(1)} A</td>
        <td>
          <div class="mp-dur-pair">
            <input class="mp-in mp-in-dur mono" type="number" step="1" min="1" max="200000" value="${st.dur_val}" />
            <select class="mp-in mp-in-unit">
              <option value="ms" ${st.dur_unit === "ms" ? "selected" : ""}>ms</option>
              <option value="s" ${st.dur_unit === "s" ? "selected" : ""}>s</option>
            </select>
          </div>
        </td>
        <td><button type="button" class="mp-del-btn" data-idx="${idx}">&times;</button></td>
      </tr>
    `).join("");

    box.innerHTML = `
      <div class="mp-var-bar">
        <div class="mp-presets">
          <span class="muted">Templates:</span>
          <button type="button" class="mp-sm-btn" id="mp-tpl-fast">Fast 3-Fault (65 ms)</button>
          <button type="button" class="mp-sm-btn" id="mp-tpl-light">Light + 85 A + Nom (80 ms)</button>
          <button type="button" class="mp-sm-btn" id="mp-tpl-q4">Full QUINT4 (182.78 s)</button>
        </div>
        <button type="button" class="mp-sm-btn" id="mp-add-step">+ Add Step</button>
      </div>
      <div class="table-wrap mp-step-wrap">
        <table class="data-table">
          <thead><tr><th>#</th><th>Label</th><th>Preset</th><th>R_load (&Omega;)</th><th>Est I</th><th>On-Time</th><th></th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    `;

    box.querySelector("#mp-tpl-fast").addEventListener("click", () => {
      state.custom_steps = [
        { label: "nominal_20a", load_ohm: 1.18, dur_val: 15, dur_unit: "ms" },
        { label: "overload_45a", load_ohm: 0.533333, dur_val: 25, dur_unit: "ms" },
        { label: "short_005", load_ohm: 0.05, dur_val: 25, dur_unit: "ms" },
      ];
      renderDesigner();
    });
    box.querySelector("#mp-tpl-light").addEventListener("click", () => {
      state.custom_steps = [
        { label: "light_10a", load_ohm: 2.4, dur_val: 15, dur_unit: "ms" },
        { label: "overload_85a", load_ohm: 0.282353, dur_val: 40, dur_unit: "ms" },
        { label: "nominal_20a", load_ohm: 1.18, dur_val: 25, dur_unit: "ms" },
      ];
      renderDesigner();
    });
    box.querySelector("#mp-tpl-q4").addEventListener("click", () => {
      state.custom_steps = QUINT4_STEPS.map((s) => ({ ...s }));
      renderDesigner();
    });
    box.querySelector("#mp-add-step").addEventListener("click", () => {
      state.custom_steps.push({ label: `step_${state.custom_steps.length + 1}`, load_ohm: 1.18, dur_val: 20, dur_unit: "ms" });
      renderDesigner();
    });

    box.querySelectorAll("tbody tr").forEach((tr) => {
      const idx = Number(tr.dataset.idx);
      tr.querySelector(".mp-in-lbl").addEventListener("input", (e) => {
        state.custom_steps[idx].label = e.target.value || `step_${idx + 1}`;
      });
      const ohmIn = tr.querySelector(".mp-in-ohm");
      const estCell = tr.querySelector(".mp-est-i");
      tr.querySelector(".mp-in-preset").addEventListener("change", (e) => {
        if (!e.target.value) return;
        const r = Number(e.target.value);
        state.custom_steps[idx].load_ohm = r;
        ohmIn.value = String(r);
        estCell.textContent = `${(state.vin_v / r).toFixed(1)} A`;
      });
      ohmIn.addEventListener("input", (e) => {
        const r = Math.max(0.02, Number(e.target.value) || 1.18);
        state.custom_steps[idx].load_ohm = r;
        estCell.textContent = `${(state.vin_v / r).toFixed(1)} A`;
      });
      tr.querySelector(".mp-in-dur").addEventListener("input", (e) => {
        state.custom_steps[idx].dur_val = Math.max(0.1, Number(e.target.value) || 1);
        updateDurTag();
      });
      tr.querySelector(".mp-in-unit").addEventListener("change", (e) => {
        state.custom_steps[idx].dur_unit = e.target.value;
        updateDurTag();
      });
      tr.querySelector(".mp-del-btn").addEventListener("click", () => {
        if (state.custom_steps.length <= 1) return;
        state.custom_steps.splice(idx, 1);
        renderDesigner();
      });
    });
  }

  function setLoadMode(mode) {
    state.load_mode = mode;
    ctx.slots.controls.querySelectorAll("#mp-mode .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.val === mode);
    });
    renderDesigner();
  }

  function buildRequestPayload() {
    const base = {
      vin_v: state.vin_v,
      parts: state.parts,
      quantize: state.quantize,
      load_mode: state.load_mode,
      _client_key: ctx.slide.id,
    };
    if (state.load_mode === "constant") {
      base.constant_load_ohm = Number(state.constant_load_ohm);
      base.constant_duration_s = toSec(state.constant_dur_val, state.constant_dur_unit);
      base.constant_delay_s = Math.max(0, Number(state.constant_delay_ms) || 0) / 1000.0;
    } else if (state.load_mode === "variable") {
      base.custom_steps = state.custom_steps.map((s) => ({
        label: s.label,
        load_ohm: Number(s.load_ohm),
        duration_s: toSec(s.dur_val, s.dur_unit),
      }));
    }
    return base;
  }

  function renderResults(data) {
    const t25 = data.temperatures.find((t) => Math.round(t.temp_c) === 25);
    const t70 = data.temperatures.find((t) => Math.round(t.temp_c) === 70);
    const baseT = t25 || t70 || data.temperatures[0];
    const passCnt = data.assertions.filter((a) => a.passed).length;

    const solverTag = ctx.slots.primary.querySelector("#mp-solver-tag");
    if (solverTag) solverTag.textContent = `SIMBA ${data.end_time_s.toFixed(3)} s (${data.cached ? "Cache" : "Live"})`;

    ctx.slots.kpis.innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Dual-Temp Verdict</div><div class="kpi-val">${data.ok ? "PASS" : "FAIL"} (${passCnt}/${data.assertions.length})</div><div class="kpi-sub">${escapeHtml(data.load_mode)} | ${data.end_time_s.toFixed(3)} s</div></div>
      <div class="kpi-card"><div class="kpi-label">Worst Reaction (25 / 70 C)</div><div class="kpi-val">${t25 && t25.worst_reaction_ms > 0 ? t25.worst_reaction_ms.toFixed(3) : "--"} / ${t70 && t70.worst_reaction_ms > 0 ? t70.worst_reaction_ms.toFixed(3) : "--"} ms</div><div class="kpi-sub">Limit &le; 1.000 ms</div></div>
      <div class="kpi-card"><div class="kpi-label">60 s Latches (25 / 70 C)</div><div class="kpi-val">${t25 ? t25.latches_verified : 0} / ${t70 ? t70.latches_verified : 0}</div><div class="kpi-sub">${t25 ? t25.recoveries_verified : 0} / ${t70 ? t70.recoveries_verified : 0} recoveries</div></div>
      <div class="kpi-card"><div class="kpi-label">SIMBA Solver Time</div><div class="kpi-val">${data.wall_time_s.toFixed(1)} s</div><div class="kpi-sub">${data.cached ? "Cache hit" : "Live 25 & 70 C"}</div></div>
    `;

    const useMs = data.end_time_s <= 2.0;
    const scaleX = (arr) => (useMs ? arr.map((t) => t * 1000.0) : arr);
    const xTitle = useMs ? "Time (ms)" : "Simulation Time (s)";

    const ilTraces = [];
    if (t25 && t25.overview.i_l) {
      ilTraces.push({ x: scaleX(t25.overview.i_l.time_s), y: t25.overview.i_l.values, name: "i_L 25 C (A)", type: "scatter", mode: "lines", line: { width: 1.6 } });
    }
    if (t70 && t70.overview.i_l) {
      ilTraces.push({ x: scaleX(t70.overview.i_l.time_s), y: t70.overview.i_l.values, name: "i_L 70 C (A)", type: "scatter", mode: "lines", line: { width: 1.3 } });
    }
    if (baseT && baseT.overview.iref) {
      ilTraces.push({ x: scaleX(baseT.overview.iref.time_s), y: baseT.overview.iref.values, name: "I_ref (A)", type: "scatter", mode: "lines", line: { width: 1.4, dash: "dash" } });
    }
    ctx.api.renderPlot(ctx.slots.primary.querySelector("#mp-overview-plot"), ilTraces, {
      xaxis: { title: xTitle, rangeslider: { visible: true } },
      yaxis: { title: "Inductor Current (A)" },
      margin: { t: 22, r: 20, b: 40, l: 58 },
    });

    const voTraces = [];
    if (t25 && t25.overview.v_out) {
      voTraces.push({ x: scaleX(t25.overview.v_out.time_s), y: t25.overview.v_out.values, name: "V_out 25 C (V)", type: "scatter", mode: "lines", line: { width: 1.6 } });
    }
    if (t70 && t70.overview.v_out) {
      voTraces.push({ x: scaleX(t70.overview.v_out.time_s), y: t70.overview.v_out.values, name: "V_out 70 C (V)", type: "scatter", mode: "lines", line: { width: 1.3 } });
    }
    if (baseT && baseT.overview.state) {
      voTraces.push({ x: scaleX(baseT.overview.state.time_s), y: baseT.overview.state.values, name: "FSM State (0..7)", yaxis: "y2", type: "scatter", mode: "lines", line: { width: 1.3, dash: "dot" } });
    }
    ctx.api.renderPlot(ctx.slots.primary.querySelector("#mp-vout-plot"), voTraces, {
      xaxis: { title: xTitle },
      yaxis: { title: "Output Voltage (V)" },
      yaxis2: { title: "FSM State", overlaying: "y", side: "right", range: [-0.5, 7.5], tickvals: [0, 1, 2, 3, 4, 5, 6, 7] },
      margin: { t: 22, r: 52, b: 42, l: 58 },
    });

    const deltaBody = ctx.slots.secondary.querySelector("#mp-delta-body");
    deltaBody.innerHTML = (data.thermal_delta || []).map((row) => `
      <tr>
        <td>${escapeHtml(row.metric)}</td>
        <td class="mono">${escapeHtml(row.val_25c)}</td>
        <td class="mono">${escapeHtml(row.val_70c)}</td>
        <td class="mono">${escapeHtml(row.delta)}</td>
        <td>${escapeHtml(row.unit)}</td>
        <td>${escapeHtml(row.note)}</td>
      </tr>
    `).join("");

    const tag = ctx.slots.secondary.querySelector("#mp-assert-tag");
    if (tag) tag.textContent = `${passCnt} / ${data.assertions.length} PASS`;
    const assertBody = ctx.slots.secondary.querySelector("#mp-assert-body");
    assertBody.innerHTML = data.assertions.map((a) => `
      <tr>
        <td class="mono">${a.temp_c.toFixed(0)} C</td>
        <td class="mono">${escapeHtml(a.episode)}</td>
        <td>${escapeHtml(a.description)}</td>
        <td class="mono">${escapeHtml(a.measured)}</td>
        <td class="mono">${escapeHtml(a.target)}</td>
        <td><span class="badge ${a.passed ? "badge-pass" : "badge-fail"}">${a.passed ? "PASS" : "FAIL"}</span></td>
      </tr>
    `).join("");
  }

  async function refresh() {
    const runBtn = ctx.slots.controls.querySelector("#mp-run");
    if (runBtn) runBtn.disabled = true;
    ctx.setStatus(`Running live 25 C & 70 C SIMBA (${state.load_mode})...`, "busy");
    try {
      const payload = buildRequestPayload();
      const data = await ctx.api.runJob("/api/mission_profile", payload, (ev) => {
        if (ev.message) ctx.setStatus(ev.message, "busy");
      });
      if (!data) return;
      renderResults(data);
      ctx.setStatus(
        `${data.load_mode} ${data.ok ? "PASS" : "FAIL"} (${data.wall_time_s.toFixed(1)} s)`,
        data.ok ? "ok" : "error",
      );
    } catch (err) {
      ctx.setStatus(String(err), "error");
    } finally {
      if (runBtn) runBtn.disabled = false;
    }
  }

  const vinInput = ctx.slots.controls.querySelector("#mp-vin");
  const vinLbl = ctx.slots.controls.querySelector("#mp-vin-val");
  vinInput.addEventListener("input", () => {
    state.vin_v = Number(vinInput.value);
    vinLbl.textContent = `${state.vin_v} V`;
    renderDesigner();
  });

  ctx.slots.controls.querySelectorAll("#mp-parts .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      ctx.slots.controls.querySelectorAll("#mp-parts .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.parts = btn.dataset.val;
    });
  });

  ctx.slots.controls.querySelectorAll("#mp-quant .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      ctx.slots.controls.querySelectorAll("#mp-quant .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.quantize = btn.dataset.val === "1";
    });
  });

  ctx.slots.controls.querySelectorAll("#mp-mode .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => setLoadMode(btn.dataset.val));
  });

  ctx.slots.controls.querySelector("#mp-run").addEventListener("click", () => refresh());

  renderDesigner();
  await refresh();
}

function escapeHtml(txt) {
  return String(txt || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
