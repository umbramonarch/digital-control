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
  };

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

  async function refresh() {
    ctx.setStatus("Submitting live SIMBA simulation job...", "busy");
    try {
      const payload = { ...state, _client_key: ctx.slide.id };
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

      const currentTraces = [
        { x: il.time_s.map((t) => t * 1000), y: il.values, name: "i_L (A)", type: "scatter", mode: "lines", line: { width: 1.8 } },
        { x: iq.time_s.map((t) => t * 1000), y: iq.values, name: "i_Q (A)", type: "scatter", mode: "lines", line: { width: 1.1 } },
        { x: id.time_s.map((t) => t * 1000), y: id.values, name: "i_D (A)", type: "scatter", mode: "lines", line: { width: 1.1 } },
      ];
      if (data.traces.iref) {
        const ir = data.traces.iref;
        currentTraces.push({
          x: ir.time_s.map((t) => t * 1000),
          y: ir.values,
          name: "I_ref (A)",
          type: "scatter",
          mode: "lines",
          line: { width: 1.8, dash: "dash" },
        });
      }

      ctx.api.renderPlot(ctx.slots.primary.querySelector("#tr-plot-il"), currentTraces, {
        xaxis: { title: "Time (ms)" },
        yaxis: { title: "Current (A)" },
        height: 310,
      });

      const voltTraces = [
        { x: vo.time_s.map((t) => t * 1000), y: vo.values, name: "V_out (V)", type: "scatter", mode: "lines", line: { width: 2.0 } },
        { x: vsw.time_s.map((t) => t * 1000), y: vsw.values, name: "V_sw (V)", type: "scatter", mode: "lines", line: { width: 1.0 } },
      ];
      if (data.traces.duty) {
        const dt = data.traces.duty;
        voltTraces.push({
          x: dt.time_s.map((t) => t * 1000),
          y: dt.values.map((d) => d * 100),
          name: "Duty (%)",
          type: "scatter",
          mode: "lines",
          yaxis: "y2",
          line: { width: 1.3, dash: "dot" },
        });
      }

      ctx.api.renderPlot(ctx.slots.primary.querySelector("#tr-plot-v"), voltTraces, {
        xaxis: { title: "Time (ms)" },
        yaxis: { title: "Voltage (V)" },
        yaxis2: { title: "Duty (%)", overlaying: "y", side: "right", range: [0, 105] },
        height: 290,
      });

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

  await refresh();
}

function escapeHtml(txt) {
  return String(txt).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}
