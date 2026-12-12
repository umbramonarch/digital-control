export async function mount(ctx) {
  let state = {
    vin_v: 24,
    load_mode: "variable",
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
  let lastData = null;
  let showingRecoveryWin = false;
  let syncingPlots = false;

  ctx.slots.controls.innerHTML = `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>V_in</span><strong id="mp-vin-val">24 V</strong></label>
      <input id="mp-vin" type="range" min="18" max="30" step="1" value="24" />
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Output Load Mode</span></label>
      <div class="seg-group" id="mp-mode">
        <button type="button" class="seg-btn" data-val="constant">Constant Load</button>
        <button type="button" class="seg-btn active" data-val="variable">Variable Load</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Simulation Scope</span></label>
      <span class="tag">Non-Ideal Selected + 100 kHz C99 | 25 &deg;C &amp; 70 &deg;C</span>
    </div>
    <div class="ctrl-group">
      <button type="button" id="mp-run" class="mp-run-btn">Run Live SIMBA (25 &deg;C &amp; 70 &deg;C)</button>
    </div>
  `;

  ctx.slots.primary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>Output Load Profile Designer</h3><span class="tag" id="mp-dur-tag">65.0 ms</span></div>
      <div id="mp-designer"></div>
    </div>
    <div class="panel">
      <div class="panel-head"><h3>Inductor Current &amp; Voltage Response</h3><span class="tag" id="mp-solver-tag">Live SIMBA</span></div>
      <div class="mp-time-bar">
        <div class="mp-time-inputs">
          <span class="muted">X-Axis (<span id="mp-xunit">ms</span>):</span>
          <input id="mp-tmin" type="number" step="any" placeholder="min" />
          <span class="muted">to</span>
          <input id="mp-tmax" type="number" step="any" placeholder="max" />
          <button type="button" id="mp-apply-x" class="mp-sm-btn">Apply</button>
          <button type="button" id="mp-full-x" class="mp-sm-btn">Full</button>
        </div>
        <div class="mp-zoom-presets">
          <button type="button" id="mp-z-first" class="mp-sm-btn">First Step</button>
          <button type="button" id="mp-z-latch" class="mp-sm-btn">60 s Latch</button>
          <button type="button" id="mp-z-rec" class="mp-sm-btn">Recovery Zoom</button>
        </div>
      </div>
      <div class="plot-card">
        <div class="plot-subhead">Inductor Current i_L &mdash; 25 &deg;C vs 70 &deg;C (+ I_ref)</div>
        <div id="mp-overview-plot" class="plot-box"></div>
      </div>
      <div class="plot-card">
        <div class="plot-subhead">Output Voltage V_out (25 &deg;C vs 70 &deg;C) &amp; FSM State</div>
        <div id="mp-vout-plot" class="plot-box"></div>
      </div>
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
        <div class="panel-head"><h3>Step Verification &amp; OCP Telemetry</h3><span class="tag" id="mp-assert-tag">--</span></div>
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
          <button type="button" class="mp-sm-btn" id="mp-tpl-light">Light 10 A + 85 A + Nom (80 ms)</button>
          <button type="button" class="mp-sm-btn" id="mp-tpl-tier">45 A + 85 A + Short (95 ms)</button>
          <button type="button" class="mp-sm-btn" id="mp-tpl-latch">60 s Latch &amp; Recovery (61.2 s)</button>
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
    box.querySelector("#mp-tpl-tier").addEventListener("click", () => {
      state.custom_steps = [
        { label: "nominal_20a", load_ohm: 1.18, dur_val: 15, dur_unit: "ms" },
        { label: "overload_45a", load_ohm: 0.533333, dur_val: 25, dur_unit: "ms" },
        { label: "overload_85a", load_ohm: 0.282353, dur_val: 35, dur_unit: "ms" },
        { label: "short_005", load_ohm: 0.05, dur_val: 20, dur_unit: "ms" },
      ];
      renderDesigner();
    });
    box.querySelector("#mp-tpl-latch").addEventListener("click", () => {
      state.custom_steps = [
        { label: "nominal_20a", load_ohm: 1.18, dur_val: 15, dur_unit: "ms" },
        { label: "short_005", load_ohm: 0.05, dur_val: 560, dur_unit: "ms" },
        { label: "nominal_recover", load_ohm: 1.18, dur_val: 60.6, dur_unit: "s" },
      ];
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
      parts: "selected",
      quantize: true,
      load_mode: state.load_mode,
      _client_key: ctx.slide.id,
    };
    if (state.load_mode === "constant") {
      base.constant_load_ohm = Number(state.constant_load_ohm);
      base.constant_duration_s = toSec(state.constant_dur_val, state.constant_dur_unit);
      base.constant_delay_s = Math.max(0, Number(state.constant_delay_ms) || 0) / 1000.0;
    } else {
      base.custom_steps = state.custom_steps.map((s) => ({
        label: s.label,
        load_ohm: Number(s.load_ohm),
        duration_s: toSec(s.dur_val, s.dur_unit),
      }));
    }
    return base;
  }

  function formatNum(v) {
    return Number(v).toPrecision(5).replace(/\.?0+$/, "") || "0";
  }

  function updateTimeInputs(x0, x1) {
    const inMin = ctx.slots.primary.querySelector("#mp-tmin");
    const inMax = ctx.slots.primary.querySelector("#mp-tmax");
    if (inMin) inMin.value = formatNum(x0);
    if (inMax) inMax.value = formatNum(x1);
  }

  function bindPlotSync() {
    const elIl = ctx.slots.primary.querySelector("#mp-overview-plot");
    const elV = ctx.slots.primary.querySelector("#mp-vout-plot");
    if (!elIl || !elV || !window.Plotly) return;
    const pairs = [
      [elIl, elV],
      [elV, elIl],
    ];
    for (const [src, dst] of pairs) {
      if (src.dataset.mpSynced) continue;
      src.dataset.mpSynced = "1";
      src.on("plotly_relayout", (ev) => {
        if (syncingPlots || !ev || !lastData) return;
        const useMs = lastData.end_time_s <= 2.0 && !showingRecoveryWin;
        const fullMax = showingRecoveryWin ? (lastData._recEnd || lastData.end_time_s) : (useMs ? lastData.end_time_s * 1000.0 : lastData.end_time_s);
        const fullMin = showingRecoveryWin ? (lastData._recStart || 0.0) : 0.0;
        if (ev["xaxis.autorange"]) {
          syncingPlots = true;
          Promise.resolve(window.Plotly.relayout(dst, { "xaxis.autorange": true })).finally(() => {
            syncingPlots = false;
          });
          updateTimeInputs(fullMin, fullMax);
        } else if (ev["xaxis.range[0]"] !== undefined && ev["xaxis.range[1]"] !== undefined) {
          const x0 = Number(ev["xaxis.range[0]"]);
          const x1 = Number(ev["xaxis.range[1]"]);
          const curR = dst.layout && dst.layout.xaxis && dst.layout.xaxis.range;
          if (curR && Math.abs(curR[0] - x0) < 1e-9 && Math.abs(curR[1] - x1) < 1e-9) {
            updateTimeInputs(x0, x1);
            return;
          }
          syncingPlots = true;
          Promise.resolve(window.Plotly.relayout(dst, { "xaxis.range": [x0, x1] })).finally(() => {
            syncingPlots = false;
          });
          updateTimeInputs(x0, x1);
        }
      });
    }
  }

  function plotTraceBundle(t25Map, t70Map, baseMap, useMs, minX, maxX) {
    const scaleX = (arr) => (useMs ? arr.map((t) => t * 1000.0) : arr);
    const xTitle = useMs ? "Time (ms)" : "Simulation Time (s)";
    const xUnitEl = ctx.slots.primary.querySelector("#mp-xunit");
    if (xUnitEl) xUnitEl.textContent = useMs ? "ms" : "s";

    const ilTraces = [];
    if (t25Map && t25Map.i_l) {
      ilTraces.push({ x: scaleX(t25Map.i_l.time_s), y: t25Map.i_l.values, name: "i_L 25 C (A)", type: "scatter", mode: "lines", line: { width: 1.8 } });
    }
    if (t70Map && t70Map.i_l) {
      ilTraces.push({ x: scaleX(t70Map.i_l.time_s), y: t70Map.i_l.values, name: "i_L 70 C (A)", type: "scatter", mode: "lines", line: { width: 1.4 } });
    }
    if (baseMap && baseMap.iref) {
      ilTraces.push({ x: scaleX(baseMap.iref.time_s), y: baseMap.iref.values, name: "I_ref (A)", type: "scatter", mode: "lines", line: { width: 1.5, dash: "dash" } });
    }
    ctx.api.renderPlot(ctx.slots.primary.querySelector("#mp-overview-plot"), ilTraces, {
      xaxis: { title: xTitle, rangeslider: { visible: true } },
      yaxis: { title: "Inductor Current (A)" },
      height: 330,
    });

    const voTraces = [];
    if (t25Map && t25Map.v_out) {
      voTraces.push({ x: scaleX(t25Map.v_out.time_s), y: t25Map.v_out.values, name: "V_out 25 C (V)", type: "scatter", mode: "lines", line: { width: 1.8 } });
    }
    if (t70Map && t70Map.v_out) {
      voTraces.push({ x: scaleX(t70Map.v_out.time_s), y: t70Map.v_out.values, name: "V_out 70 C (V)", type: "scatter", mode: "lines", line: { width: 1.4 } });
    }
    if (baseMap && baseMap.state) {
      voTraces.push({ x: scaleX(baseMap.state.time_s), y: baseMap.state.values, name: "FSM State (0..7)", yaxis: "y2", type: "scatter", mode: "lines", line: { width: 1.4, dash: "dot" } });
    }
    ctx.api.renderPlot(ctx.slots.primary.querySelector("#mp-vout-plot"), voTraces, {
      xaxis: { title: xTitle },
      yaxis: { title: "Output Voltage (V)" },
      yaxis2: { title: "FSM State", overlaying: "y", side: "right", range: [-0.5, 7.5], tickvals: [0, 1, 2, 3, 4, 5, 6, 7] },
      height: 310,
    });
    bindPlotSync();
    updateTimeInputs(minX, maxX);
  }

  function renderOverviewPlots(data) {
    showingRecoveryWin = false;
    const t25 = data.temperatures.find((t) => Math.round(t.temp_c) === 25);
    const t70 = data.temperatures.find((t) => Math.round(t.temp_c) === 70);
    const baseT = t25 || t70 || data.temperatures[0];
    const useMs = data.end_time_s <= 2.0;
    plotTraceBundle(
      t25 ? t25.overview : null,
      t70 ? t70.overview : null,
      baseT ? baseT.overview : null,
      useMs,
      0.0,
      useMs ? data.end_time_s * 1000.0 : data.end_time_s,
    );
  }

  function applyXRange(x0, x1) {
    if (!lastData || !window.Plotly) return;
    if (showingRecoveryWin) {
      renderOverviewPlots(lastData);
    }
    const elIl = ctx.slots.primary.querySelector("#mp-overview-plot");
    const elV = ctx.slots.primary.querySelector("#mp-vout-plot");
    if (!elIl || !elV) return;
    const useMs = lastData.end_time_s <= 2.0;
    const fullMax = useMs ? lastData.end_time_s * 1000.0 : lastData.end_time_s;
    syncingPlots = true;
    if (x0 === null || x1 === null) {
      Promise.all([
        window.Plotly.relayout(elIl, { "xaxis.autorange": true }),
        window.Plotly.relayout(elV, { "xaxis.autorange": true }),
      ]).finally(() => {
        syncingPlots = false;
      });
      updateTimeInputs(0.0, fullMax);
    } else {
      Promise.all([
        window.Plotly.relayout(elIl, { "xaxis.range": [x0, x1] }),
        window.Plotly.relayout(elV, { "xaxis.range": [x0, x1] }),
      ]).finally(() => {
        syncingPlots = false;
      });
      updateTimeInputs(x0, x1);
    }
  }

  function renderResults(data) {
    lastData = data;
    const t25 = data.temperatures.find((t) => Math.round(t.temp_c) === 25);
    const t70 = data.temperatures.find((t) => Math.round(t.temp_c) === 70);
    const passCnt = data.assertions.filter((a) => a.passed).length;
    const hasLatch = (t25 && t25.latches_verified > 0) || (t70 && t70.latches_verified > 0);
    const recWin = (data.windows || []).find((w) => String(w.id).startsWith("recovery_"));

    const zLatch = ctx.slots.primary.querySelector("#mp-z-latch");
    const zRec = ctx.slots.primary.querySelector("#mp-z-rec");
    if (zLatch) zLatch.disabled = !(data.end_time_s > 2.0);
    if (zRec) zRec.disabled = !(recWin || hasLatch);

    const solverTag = ctx.slots.primary.querySelector("#mp-solver-tag");
    if (solverTag) solverTag.textContent = `SIMBA ${data.end_time_s.toFixed(3)} s (${data.cached ? "Cache" : "Live"})`;

    ctx.slots.kpis.innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Dual-Temp Verdict</div><div class="kpi-val">${data.ok ? "PASS" : "FAIL"} (${passCnt}/${data.assertions.length})</div><div class="kpi-sub">${escapeHtml(data.load_mode)} | ${data.end_time_s.toFixed(3)} s</div></div>
      <div class="kpi-card"><div class="kpi-label">Worst Reaction (25 / 70 C)</div><div class="kpi-val">${t25 && t25.worst_reaction_ms > 0 ? t25.worst_reaction_ms.toFixed(3) : "--"} / ${t70 && t70.worst_reaction_ms > 0 ? t70.worst_reaction_ms.toFixed(3) : "--"} ms</div><div class="kpi-sub">Limit &le; 1.000 ms</div></div>
      <div class="kpi-card"><div class="kpi-label">60 s Latches (25 / 70 C)</div><div class="kpi-val">${t25 ? t25.latches_verified : 0} / ${t70 ? t70.latches_verified : 0}</div><div class="kpi-sub">${t25 ? t25.recoveries_verified : 0} / ${t70 ? t70.recoveries_verified : 0} recoveries</div></div>
      <div class="kpi-card"><div class="kpi-label">SIMBA Solver Time</div><div class="kpi-val">${data.wall_time_s.toFixed(1)} s</div><div class="kpi-sub">${data.cached ? "Cache hit" : "Live 25 & 70 C"}</div></div>
    `;

    renderOverviewPlots(data);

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
        if (ev.message && ctx.isActive()) ctx.setStatus(ev.message, "busy");
      });
      if (!ctx.isActive() || !data) return;
      renderResults(data);
      ctx.setStatus(
        `${data.load_mode} ${data.ok ? "PASS" : "FAIL"} (${data.wall_time_s.toFixed(1)} s)`,
        data.ok ? "ok" : "error",
      );
    } catch (err) {
      if (ctx.isActive()) ctx.setStatus(String(err), "error");
    } finally {
      if (ctx.isActive() && runBtn) runBtn.disabled = false;
    }
  }

  const vinInput = ctx.slots.controls.querySelector("#mp-vin");
  const vinLbl = ctx.slots.controls.querySelector("#mp-vin-val");
  vinInput.addEventListener("input", () => {
    state.vin_v = Number(vinInput.value);
    vinLbl.textContent = `${state.vin_v} V`;
    renderDesigner();
  });

  ctx.slots.controls.querySelectorAll("#mp-mode .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => setLoadMode(btn.dataset.val));
  });

  ctx.slots.controls.querySelector("#mp-run").addEventListener("click", () => refresh());

  ctx.slots.primary.querySelector("#mp-apply-x").addEventListener("click", () => {
    const x0 = Number(ctx.slots.primary.querySelector("#mp-tmin").value);
    const x1 = Number(ctx.slots.primary.querySelector("#mp-tmax").value);
    if (Number.isFinite(x0) && Number.isFinite(x1) && x1 > x0) {
      applyXRange(x0, x1);
    }
  });
  ctx.slots.primary.querySelector("#mp-full-x").addEventListener("click", () => applyXRange(null, null));
  ctx.slots.primary.querySelector("#mp-z-first").addEventListener("click", () => {
    if (!lastData) return;
    const useMs = lastData.end_time_s <= 2.0;
    const tEnd = (lastData.load_schedule && lastData.load_schedule.length > 0) ? lastData.load_schedule[0].t_end_s : 0.025;
    applyXRange(0.0, (useMs ? tEnd * 1000.0 : tEnd) * 1.1);
  });
  ctx.slots.primary.querySelector("#mp-z-latch").addEventListener("click", () => {
    if (!lastData || lastData.end_time_s <= 2.0) return;
    applyXRange(0.0, lastData.end_time_s);
  });
  ctx.slots.primary.querySelector("#mp-z-rec").addEventListener("click", () => {
    if (!lastData) return;
    const recWin = (lastData.windows || []).find((w) => String(w.id).startsWith("recovery_"));
    if (recWin && recWin.traces_by_temp) {
      showingRecoveryWin = true;
      lastData._recStart = recWin.t_start_s;
      lastData._recEnd = recWin.t_end_s;
      const t25w = recWin.traces_by_temp["25C"] || null;
      const t70w = recWin.traces_by_temp["70C"] || null;
      const basew = t25w || t70w;
      plotTraceBundle(t25w, t70w, basew, false, recWin.t_start_s, recWin.t_end_s);
      return;
    }
    applyXRange(Math.max(0.0, lastData.end_time_s - 0.8), lastData.end_time_s);
  });

  renderDesigner();
  await refresh();
}

function escapeHtml(txt) {
  return String(txt || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
