export async function mount(ctx) {
  let state = {
    vin_v: 24,
    parts: "selected",
    quantize: true,
    window_id: "short_2",
    temps: { "25": true, "70": true },
  };
  let lastData = null;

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
      <label class="ctrl-label"><span>Temperatures</span></label>
      <div class="seg-group" id="mp-temps">
        <button type="button" class="seg-btn active" data-val="25">25 &deg;C</button>
        <button type="button" class="seg-btn active" data-val="70">70 &deg;C</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Zoom Episode</span></label>
      <select id="mp-window" class="mp-select">
        <option value="short_1">Ep 1: Short (P1->P2->P3)</option>
        <option value="overload_45a">Ep 2: 45 A (P3 only)</option>
        <option value="overload_85a">Ep 3: 85 A Post-Recovery</option>
        <option value="short_2" selected>Ep 4: Short (25 vs 70 C)</option>
      </select>
    </div>
  `;

  ctx.slots.primary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>Full 182.78 s Mission Profile (25 &deg;C vs 70 &deg;C)</h3><span class="tag">Live SIMBA Continuous (182.78 s)</span></div>
      <div id="mp-overview-plot" class="plot-box"></div>
    </div>
    <div class="panel">
      <div class="panel-head"><h3 id="mp-zoom-title">Zoom Episode Overlay</h3><span class="tag" id="mp-zoom-tag">ms from fault</span></div>
      <div id="mp-zoom-plot" class="plot-box"></div>
    </div>
  `;

  ctx.slots.secondary.innerHTML = `
    <div class="mp-tables">
      <div class="panel">
        <div class="panel-head"><h3>25 &deg;C vs 70 &deg;C Thermal Delta</h3><span class="tag">SIMBA</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Metric</th><th>25 &deg;C</th><th>70 &deg;C</th><th>Delta</th><th>Unit</th><th>Note</th></tr></thead>
            <tbody id="mp-delta-body"></tbody>
          </table>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><h3>Mission Assertions (Sequences, Latches, Soft-Starts, Reactions)</h3><span class="tag" id="mp-assert-tag">--</span></div>
        <div class="table-wrap mp-scroll">
          <table class="data-table">
            <thead><tr><th>Temp</th><th>Episode</th><th>Check</th><th>Measured</th><th>Target</th><th>Status</th></tr></thead>
            <tbody id="mp-assert-body"></tbody>
          </table>
        </div>
      </div>
    </div>
  `;

  function selectedTemps() {
    const out = [];
    if (state.temps["25"]) out.push(25);
    if (state.temps["70"]) out.push(70);
    if (!out.length) return [25, 70];
    return out;
  }

  function renderPlotsAndTables(data) {
    const t25 = data.temperatures.find((t) => Math.round(t.temp_c) === 25);
    const t70 = data.temperatures.find((t) => Math.round(t.temp_c) === 70);
    const baseT = t25 || t70 || data.temperatures[0];
    const passCnt = data.assertions.filter((a) => a.passed).length;

    ctx.slots.kpis.innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Mission Verdict</div><div class="kpi-val">${data.ok ? "PASS" : "FAIL"} (${passCnt}/${data.assertions.length})</div><div class="kpi-sub">182.78 s continuous FSM</div></div>
      <div class="kpi-card"><div class="kpi-label">Worst Reaction (25 / 70 C)</div><div class="kpi-val">${t25 ? t25.worst_reaction_ms.toFixed(3) : "--"} / ${t70 ? t70.worst_reaction_ms.toFixed(3) : "--"} ms</div><div class="kpi-sub">Limit &le; 1.000 ms</div></div>
      <div class="kpi-card"><div class="kpi-label">60 s Latches (PWM OFF)</div><div class="kpi-val">${t25 ? t25.latches_verified : 0} / ${t70 ? t70.latches_verified : 0}</div><div class="kpi-sub">3 latches + 3 soft-starts</div></div>
      <div class="kpi-card"><div class="kpi-label">SIMBA Mission Time</div><div class="kpi-val">${data.wall_time_s.toFixed(1)} s</div><div class="kpi-sub">${data.cached ? "Cache hit" : "Live continuous run"}</div></div>
    `;

    const ovTraces = [];
    if (t25 && t25.overview.i_l) {
      ovTraces.push({ x: t25.overview.i_l.time_s, y: t25.overview.i_l.values, name: "i_L 25 C (A)", type: "scatter", mode: "lines", line: { width: 1.5 } });
    }
    if (t70 && t70.overview.i_l) {
      ovTraces.push({ x: t70.overview.i_l.time_s, y: t70.overview.i_l.values, name: "i_L 70 C (A)", type: "scatter", mode: "lines", line: { width: 1.2 } });
    }
    if (baseT && baseT.overview.iref) {
      ovTraces.push({ x: baseT.overview.iref.time_s, y: baseT.overview.iref.values, name: "I_ref (A)", type: "scatter", mode: "lines", line: { width: 1.4, dash: "dash" } });
    }
    ctx.api.renderPlot(ctx.slots.primary.querySelector("#mp-overview-plot"), ovTraces, {
      xaxis: { title: "Mission Time (s)" },
      yaxis: { title: "Inductor Current (A)" },
      margin: { t: 18, r: 20, b: 44, l: 58 },
    });

    renderZoom(data);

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

  function renderZoom(data) {
    const win = data.windows.find((w) => w.id === state.window_id) || data.windows[0];
    if (!win) return;
    const zTitle = ctx.slots.primary.querySelector("#mp-zoom-title");
    if (zTitle) zTitle.textContent = win.label;
    const zTraces = [];
    Object.entries(win.traces_by_temp || {}).forEach(([tKey, trMap]) => {
      const t0 = win.fault_time_s;
      if (trMap.i_l) {
        zTraces.push({
          x: trMap.i_l.time_s.map((t) => (t - t0) * 1000),
          y: trMap.i_l.values,
          name: `i_L ${tKey} (A)`,
          type: "scatter",
          mode: "lines",
          line: { width: 1.8 },
        });
      }
      if (trMap.v_out) {
        zTraces.push({
          x: trMap.v_out.time_s.map((t) => (t - t0) * 1000),
          y: trMap.v_out.values,
          name: `V_out ${tKey} (V)`,
          type: "scatter",
          mode: "lines",
          line: { width: 1.2, dash: "dot" },
        });
      }
    });
    const firstKey = Object.keys(win.traces_by_temp || {})[0];
    if (firstKey && win.traces_by_temp[firstKey].iref) {
      const ir = win.traces_by_temp[firstKey].iref;
      zTraces.push({
        x: ir.time_s.map((t) => (t - win.fault_time_s) * 1000),
        y: ir.values,
        name: "I_ref (A)",
        type: "scatter",
        mode: "lines",
        line: { width: 1.5, dash: "dash" },
      });
    }
    ctx.api.renderPlot(ctx.slots.primary.querySelector("#mp-zoom-plot"), zTraces, {
      xaxis: { title: "Time Relative to Fault Onset (ms)" },
      yaxis: { title: "Current (A) / Voltage (V)" },
      margin: { t: 18, r: 20, b: 44, l: 58 },
    });
  }

  async function refresh() {
    ctx.setStatus("Running 182.78 s live SIMBA mission profile...", "busy");
    try {
      const payload = {
        vin_v: state.vin_v,
        parts: state.parts,
        quantize: state.quantize,
        temperatures_c: selectedTemps(),
        _client_key: ctx.slide.id,
      };
      const data = await ctx.api.runJob("/api/mission_profile", payload, (ev) => {
        if (ev.message) ctx.setStatus(ev.message, "busy");
      });
      if (!data || !data.ok) {
        ctx.setStatus("Mission profile verification reported failures", "error");
        if (!data) return;
      }
      lastData = data;
      renderPlotsAndTables(data);
      ctx.setStatus(`Mission ${data.ok ? "PASS" : "FAIL"} (${data.wall_time_s.toFixed(1)} s)`, data.ok ? "ok" : "error");
    } catch (err) {
      ctx.setStatus(String(err), "error");
    }
  }

  const vinInput = ctx.slots.controls.querySelector("#mp-vin");
  const vinLbl = ctx.slots.controls.querySelector("#mp-vin-val");
  vinInput.addEventListener("change", () => {
    state.vin_v = Number(vinInput.value);
    vinLbl.textContent = `${state.vin_v} V`;
    refresh();
  });
  vinInput.addEventListener("input", () => {
    vinLbl.textContent = `${vinInput.value} V`;
  });

  ctx.slots.controls.querySelectorAll("#mp-parts .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      ctx.slots.controls.querySelectorAll("#mp-parts .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.parts = btn.dataset.val;
      refresh();
    });
  });

  ctx.slots.controls.querySelectorAll("#mp-temps .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.classList.toggle("active");
      state.temps[btn.dataset.val] = btn.classList.contains("active");
      if (!state.temps["25"] && !state.temps["70"]) {
        btn.classList.add("active");
        state.temps[btn.dataset.val] = true;
      }
      refresh();
    });
  });

  ctx.slots.controls.querySelector("#mp-window").addEventListener("change", (ev) => {
    state.window_id = ev.target.value;
    if (lastData) renderZoom(lastData);
  });

  await refresh();
}

function escapeHtml(txt) {
  return String(txt || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
