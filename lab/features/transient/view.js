export async function mount(ctx) {
  const cfg = ctx.slide.config || {};
  const control = cfg.control || "open_loop";
  const parts = cfg.parts || "ideal";
  const isClosed = control === "firmware";
  let state = {
    control,
    parts,
    vin_v: 24,
    iout_a: isClosed ? 20.0 : 10.2,
    duty: control === "open_loop" ? 0.5 : 0.98,
    temp_c: parts === "selected" ? 70 : 25,
    fault_type: isClosed ? "short" : "none",
    end_time_s: isClosed ? 0.06 : 0.005,
  };
  let lastEndS = state.end_time_s;
  let syncingPlots = false;

  ctx.slots.controls.innerHTML = `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>V_in</span><strong id="tr-vin-val">24 V</strong></label>
      <input id="tr-vin" type="range" min="18" max="30" step="1" value="${state.vin_v}" />
    </div>
    ${isClosed ? `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Fault Scenario</span></label>
      <div class="seg-group" id="tr-fault">
        <button type="button" class="seg-btn active" data-val="short">Short</button>
        <button type="button" class="seg-btn" data-val="85a">85 A</button>
        <button type="button" class="seg-btn" data-val="45a">45 A</button>
        <button type="button" class="seg-btn" data-val="none">Nominal</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Simulation Duration</span><strong id="tr-dur-lbl">60 ms</strong></label>
      <div class="seg-group" id="tr-dur-seg">
        <button type="button" class="seg-btn active" data-val="0.06">60 ms</button>
        <button type="button" class="seg-btn" data-val="0.6">600 ms</button>
        <button type="button" class="seg-btn" data-val="62">62 s</button>
      </div>
      <div class="tr-dur-custom">
        <input id="tr-dur-val" type="number" step="any" min="1" max="65000" value="60" />
        <select id="tr-dur-unit">
          <option value="ms" selected>ms</option>
          <option value="s">s</option>
        </select>
        <button type="button" id="tr-dur-apply" class="tr-sm-btn">Run</button>
      </div>
    </div>
    ` : `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>I_load</span><strong id="tr-iout-val">${state.iout_a.toFixed(1)} A</strong></label>
      <input id="tr-iout" type="range" min="5" max="120" step="1" value="${state.iout_a}" />
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Duty</span><strong id="tr-duty-val">${state.duty.toFixed(2)}</strong></label>
      <input id="tr-duty" type="range" min="0.1" max="0.98" step="0.02" value="${state.duty}" />
    </div>
    `}
    <div class="ctrl-group">
      <label class="ctrl-label"><span>T_amb</span></label>
      <div class="seg-group" id="tr-temp">
        <button type="button" class="seg-btn ${state.temp_c === 25 ? "active" : ""}" data-val="25">25 &deg;C</button>
        <button type="button" class="seg-btn ${state.temp_c === 70 ? "active" : ""}" data-val="70">70 &deg;C</button>
      </div>
    </div>
  `;

  ctx.slots.primary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>SIMBA Switching Waveforms</h3><span class="tag" id="tr-sim-tag">SIMBA</span></div>
      <div class="tr-time-bar">
        <div class="tr-time-inputs">
          <span class="muted">X-Axis (<span id="tr-xunit">ms</span>):</span>
          <input id="tr-tmin" type="number" step="any" placeholder="min" />
          <span class="muted">to</span>
          <input id="tr-tmax" type="number" step="any" placeholder="max" />
          <button type="button" id="tr-apply-x" class="tr-sm-btn">Apply</button>
          <button type="button" id="tr-full-x" class="tr-sm-btn">Full</button>
        </div>
        ${isClosed ? `
        <div class="tr-zoom-presets">
          <button type="button" id="tr-z-entry" class="tr-sm-btn">Fault Entry</button>
          <button type="button" id="tr-z-latch" class="tr-sm-btn">60 s Latch</button>
          <button type="button" id="tr-z-rec" class="tr-sm-btn">Recovery</button>
        </div>
        ` : ""}
      </div>
      <div class="plot-card">
        <div class="plot-subhead">${isClosed ? "Closed-Loop Current Limiting &amp; Switch / Diode Currents" : "Inductor, Switch &amp; Diode Currents"}</div>
        <div id="tr-plot-il" class="plot-box"></div>
      </div>
      <div class="plot-card">
        <div class="plot-subhead">${isClosed ? "Output / Switch Voltages &amp; Duty Cycle" : "Output &amp; Switch-Node Voltages"}</div>
        <div id="tr-plot-v" class="plot-box"></div>
      </div>
    </div>
  `;
  ctx.slots.secondary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>DC-DC Buck Power Stage</h3><span class="tag">${escapeHtml(control)} / ${escapeHtml(parts)}</span></div>
      <div id="tr-schematic" class="schem-box"></div>
    </div>
  `;

  const stateNames = ["SoftStart", "Normal", "Detect", "Classify", "Phase1", "Phase2", "Phase3", "Latched"];

  function formatNum(v) {
    return Number(v).toPrecision(5).replace(/\.?0+$/, "") || "0";
  }

  function updateTimeInputs(x0, x1) {
    const inMin = ctx.slots.primary.querySelector("#tr-tmin");
    const inMax = ctx.slots.primary.querySelector("#tr-tmax");
    if (inMin) inMin.value = formatNum(x0);
    if (inMax) inMax.value = formatNum(x1);
  }

  function applyXRange(x0, x1) {
    const elIl = ctx.slots.primary.querySelector("#tr-plot-il");
    const elV = ctx.slots.primary.querySelector("#tr-plot-v");
    if (!elIl || !elV || !window.Plotly) return;
    const useMs = lastEndS <= 2.0;
    const fullMax = useMs ? lastEndS * 1000.0 : lastEndS;
    syncingPlots = true;
    if (x0 === null || x1 === null) {
      Promise.all([
        window.Plotly.relayout(elIl, { "xaxis.autorange": true }),
        window.Plotly.relayout(elV, { "xaxis.autorange": true }),
      ]).finally(() => {
        syncingPlots = false;
      });
      updateTimeInputs(0, fullMax);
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

  function bindPlotSync() {
    const elIl = ctx.slots.primary.querySelector("#tr-plot-il");
    const elV = ctx.slots.primary.querySelector("#tr-plot-v");
    if (!elIl || !elV || !window.Plotly) return;
    const pairs = [
      [elIl, elV],
      [elV, elIl],
    ];
    for (const [src, dst] of pairs) {
      if (src.dataset.trSynced) continue;
      src.dataset.trSynced = "1";
      src.on("plotly_relayout", (ev) => {
        if (syncingPlots || !ev) return;
        const useMs = lastEndS <= 2.0;
        const fullMax = useMs ? lastEndS * 1000.0 : lastEndS;
        if (ev["xaxis.autorange"]) {
          syncingPlots = true;
          Promise.resolve(window.Plotly.relayout(dst, { "xaxis.autorange": true })).finally(() => {
            syncingPlots = false;
          });
          updateTimeInputs(0, fullMax);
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

  function updateDurControls() {
    const lbl = ctx.slots.controls.querySelector("#tr-dur-lbl");
    if (lbl) {
      lbl.textContent = state.end_time_s >= 1.0 ? `${state.end_time_s.toFixed(1)} s` : `${(state.end_time_s * 1000.0).toFixed(0)} ms`;
    }
    for (const b of ctx.slots.controls.querySelectorAll("#tr-dur-seg .seg-btn")) {
      b.classList.toggle("active", Math.abs(Number(b.dataset.val) - state.end_time_s) < 1e-4);
    }
    const zLatch = ctx.slots.primary.querySelector("#tr-z-latch");
    const zRec = ctx.slots.primary.querySelector("#tr-z-rec");
    if (zLatch) zLatch.disabled = lastEndS <= 2.0;
    if (zRec) zRec.disabled = lastEndS <= 60.5;
  }

  async function refresh() {
    ctx.setStatus("Submitting live SIMBA simulation job...", "busy");
    try {
      const payload = {
        ...state,
        max_points: state.end_time_s > 2.0 ? 4800 : 1200,
        _client_key: ctx.slide.id,
      };
      const data = await ctx.api.runJob("/api/transient", payload, (ev) => {
        if (ev.message && ctx.isActive()) ctx.setStatus(ev.message, "busy");
      });
      if (!ctx.isActive() || !data) return;
      if (!data.ok) {
        ctx.setStatus("SIMBA job failed: " + (data.error || "unknown error"), "error");
        return;
      }
      const m = data.metrics || {};
      if (isClosed) {
        const rxStr = m.reaction_ms !== undefined && m.reaction_ms >= 0 ? `${m.reaction_ms.toFixed(3)} ms` : "--";
        const stIdx = Math.round(m.final_state || 0);
        const stName = stateNames[stIdx] || String(stIdx);
        const settledStr = m.settled_i_a !== undefined ? `${m.settled_i_a.toFixed(2)} A` : `${(m.il_mean_a || 0).toFixed(2)} A`;
        ctx.slots.kpis.innerHTML = `
          <div class="kpi-card"><div class="kpi-label">Reaction Time</div><div class="kpi-val">${rxStr}</div><div class="kpi-sub">Target &le; 1.000 ms</div></div>
          <div class="kpi-card"><div class="kpi-label">Peak / Settled i_L</div><div class="kpi-val">${(m.peak_i_a || 0).toFixed(1)} A</div><div class="kpi-sub">Settled ${settledStr}</div></div>
          <div class="kpi-card"><div class="kpi-label">FSM State &amp; V_out</div><div class="kpi-val">${escapeHtml(stName)}</div><div class="kpi-sub">V_out ${(m.vout_mean_v || 0).toFixed(2)} V</div></div>
          <div class="kpi-card"><div class="kpi-label">SIMBA Solver</div><div class="kpi-val">${data.wall_time_s.toFixed(3)} s</div><div class="kpi-sub">${data.cached ? "Cache hit" : "Live run"}</div></div>
        `;
      } else {
        ctx.slots.kpis.innerHTML = `
          <div class="kpi-card"><div class="kpi-label">V_out Mean</div><div class="kpi-val">${(m.vout_mean_v || 0).toFixed(3)} V</div><div class="kpi-sub">Ripple ${((m.vout_ripple_v || 0) * 1000).toFixed(1)} mV</div></div>
          <div class="kpi-card"><div class="kpi-label">I_L Mean</div><div class="kpi-val">${(m.il_mean_a || 0).toFixed(2)} A</div><div class="kpi-sub">Peak ${(m.il_peak_a || 0).toFixed(2)} A</div></div>
          <div class="kpi-card"><div class="kpi-label">Delta i_L</div><div class="kpi-val">${(m.delta_il_a || 0).toFixed(2)} A</div><div class="kpi-sub">Switch peak ${(m.vsw_peak_v || 0).toFixed(1)} V</div></div>
          <div class="kpi-card"><div class="kpi-label">SIMBA Solver</div><div class="kpi-val">${data.wall_time_s.toFixed(3)} s</div><div class="kpi-sub">${data.cached ? "Cache hit" : "Live run"}</div></div>
        `;
      }

      const schem = ctx.slots.secondary.querySelector("#tr-schematic");
      if (schem) schem.innerHTML = data.schematic_svg;

      const il = data.traces.i_l;
      const iq = data.traces.i_q;
      const id = data.traces.i_d;
      const vo = data.traces.v_out;
      const vsw = data.traces.v_sw;

      lastEndS = state.end_time_s;
      const useMs = lastEndS <= 2.0;
      const xMult = useMs ? 1000.0 : 1.0;
      const xTitle = useMs ? "Time (ms)" : "Simulation Time (s)";
      const xUnitEl = ctx.slots.primary.querySelector("#tr-xunit");
      if (xUnitEl) xUnitEl.textContent = useMs ? "ms" : "s";
      const simTag = ctx.slots.primary.querySelector("#tr-sim-tag");
      if (simTag) simTag.textContent = `SIMBA ${useMs ? `${(lastEndS * 1000).toFixed(0)} ms` : `${lastEndS.toFixed(1)} s`}`;
      updateTimeInputs(0, lastEndS * xMult);
      updateDurControls();

      const currentTraces = [
        { x: il.time_s.map((t) => t * xMult), y: il.values, name: "i_L (A)", type: "scatter", mode: "lines", line: { width: 1.8 } },
        { x: iq.time_s.map((t) => t * xMult), y: iq.values, name: "i_Q (A)", type: "scatter", mode: "lines", line: { width: 1.1 } },
        { x: id.time_s.map((t) => t * xMult), y: id.values, name: "i_D (A)", type: "scatter", mode: "lines", line: { width: 1.1 } },
      ];
      if (data.traces.iref) {
        const ir = data.traces.iref;
        currentTraces.push({
          x: ir.time_s.map((t) => t * xMult),
          y: ir.values,
          name: "I_ref (A)",
          type: "scatter",
          mode: "lines",
          line: { width: 1.8, dash: "dash" },
        });
      }

      ctx.api.renderPlot(ctx.slots.primary.querySelector("#tr-plot-il"), currentTraces, {
        xaxis: { title: xTitle },
        yaxis: { title: "Current (A)" },
        height: 310,
      });

      const voltTraces = [
        { x: vo.time_s.map((t) => t * xMult), y: vo.values, name: "V_out (V)", type: "scatter", mode: "lines", line: { width: 2.0 } },
        { x: vsw.time_s.map((t) => t * xMult), y: vsw.values, name: "V_sw (V)", type: "scatter", mode: "lines", line: { width: 1.0 } },
      ];
      if (data.traces.duty) {
        const dt = data.traces.duty;
        voltTraces.push({
          x: dt.time_s.map((t) => t * xMult),
          y: dt.values.map((d) => d * 100),
          name: "Duty (%)",
          type: "scatter",
          mode: "lines",
          yaxis: "y2",
          line: { width: 1.3, dash: "dot" },
        });
      }

      ctx.api.renderPlot(ctx.slots.primary.querySelector("#tr-plot-v"), voltTraces, {
        xaxis: { title: xTitle },
        yaxis: { title: "Voltage (V)" },
        yaxis2: { title: "Duty (%)", overlaying: "y", side: "right", range: [0, 105] },
        height: 290,
      });
      bindPlotSync();

      ctx.setStatus(`SIMBA completed in ${data.wall_time_s.toFixed(3)} s`, "ok");
    } catch (err) {
      ctx.setStatus(`SIMBA error: ${err.message}`, "error");
    }
  }

  const trigger = ctx.debounce(refresh, 250);
  const vinEl = ctx.slots.controls.querySelector("#tr-vin");
  vinEl.addEventListener("input", () => {
    state.vin_v = Number(vinEl.value);
    ctx.slots.controls.querySelector("#tr-vin-val").textContent = `${state.vin_v} V`;
    trigger();
  });

  if (isClosed) {
    for (const btn of ctx.slots.controls.querySelectorAll("#tr-fault .seg-btn")) {
      btn.addEventListener("click", () => {
        for (const b of ctx.slots.controls.querySelectorAll("#tr-fault .seg-btn")) b.classList.remove("active");
        btn.classList.add("active");
        state.fault_type = btn.dataset.val;
        refresh();
      });
    }
    const durValEl = ctx.slots.controls.querySelector("#tr-dur-val");
    const durUnitEl = ctx.slots.controls.querySelector("#tr-dur-unit");
    for (const btn of ctx.slots.controls.querySelectorAll("#tr-dur-seg .seg-btn")) {
      btn.addEventListener("click", () => {
        state.end_time_s = Number(btn.dataset.val);
        if (state.end_time_s >= 1.0) {
          durValEl.value = String(state.end_time_s);
          durUnitEl.value = "s";
        } else {
          durValEl.value = String(Math.round(state.end_time_s * 1000.0));
          durUnitEl.value = "ms";
        }
        updateDurControls();
        refresh();
      });
    }
    ctx.slots.controls.querySelector("#tr-dur-apply").addEventListener("click", () => {
      const raw = Math.max(0.1, Number(durValEl.value) || 60);
      const sec = durUnitEl.value === "s" ? raw : raw / 1000.0;
      state.end_time_s = Math.min(65.0, Math.max(0.001, sec));
      updateDurControls();
      refresh();
    });
    ctx.slots.primary.querySelector("#tr-z-entry").addEventListener("click", () => {
      if (lastEndS > 2.0) {
        applyXRange(0.0045, 0.0085);
      } else {
        applyXRange(4.5, 8.5);
      }
    });
    ctx.slots.primary.querySelector("#tr-z-latch").addEventListener("click", () => {
      if (lastEndS > 2.0) {
        applyXRange(0.0, lastEndS);
      }
    });
    ctx.slots.primary.querySelector("#tr-z-rec").addEventListener("click", () => {
      if (lastEndS <= 60.5) return;
      const tRec = state.fault_type === "short" ? 60.555 : (state.fault_type === "85a" ? 60.530 : 60.500);
      applyXRange(tRec - 0.1, Math.min(lastEndS, tRec + 0.3));
    });
  } else {
    const ioutEl = ctx.slots.controls.querySelector("#tr-iout");
    const dutyEl = ctx.slots.controls.querySelector("#tr-duty");
    ioutEl.addEventListener("input", () => {
      state.iout_a = Number(ioutEl.value);
      ctx.slots.controls.querySelector("#tr-iout-val").textContent = `${state.iout_a.toFixed(1)} A`;
      trigger();
    });
    dutyEl.addEventListener("input", () => {
      state.duty = Number(dutyEl.value);
      ctx.slots.controls.querySelector("#tr-duty-val").textContent = state.duty.toFixed(2);
      trigger();
    });
  }

  for (const btn of ctx.slots.controls.querySelectorAll("#tr-temp .seg-btn")) {
    btn.addEventListener("click", () => {
      for (const b of ctx.slots.controls.querySelectorAll("#tr-temp .seg-btn")) b.classList.remove("active");
      btn.classList.add("active");
      state.temp_c = Number(btn.dataset.val);
      refresh();
    });
  }

  ctx.slots.primary.querySelector("#tr-apply-x").addEventListener("click", () => {
    const x0 = Number(ctx.slots.primary.querySelector("#tr-tmin").value);
    const x1 = Number(ctx.slots.primary.querySelector("#tr-tmax").value);
    if (Number.isFinite(x0) && Number.isFinite(x1) && x1 > x0) {
      applyXRange(x0, x1);
    }
  });
  ctx.slots.primary.querySelector("#tr-full-x").addEventListener("click", () => applyXRange(null, null));

  updateDurControls();
  await refresh();
}

function escapeHtml(txt) {
  return String(txt).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}
