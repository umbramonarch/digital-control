export async function mount(ctx) {
  let state = { vin_v: 24, iout_a: 20, temp_c: 25 };

  ctx.slots.controls.innerHTML = `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>V_in</span><strong id="cs-vin-val">24 V</strong></label>
      <input id="cs-vin" type="range" min="18" max="30" step="1" value="24" />
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>I_out</span><strong id="cs-iout-val">20 A</strong></label>
      <input id="cs-iout" type="range" min="5" max="120" step="5" value="20" />
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>T_amb</span></label>
      <div class="seg-group" id="cs-temp">
        <button type="button" class="seg-btn active" data-val="25">25 &deg;C</button>
        <button type="button" class="seg-btn" data-val="70">70 &deg;C</button>
      </div>
    </div>
  `;

  async function refresh() {
    ctx.setStatus("Evaluating verified power-stage BOM and losses...", "busy");
    const data = await ctx.api.fetchJson("/api/component_selection", { method: "POST", body: state });
    if (!ctx.isActive()) return;
    if (!data || !data.ok) {
      ctx.setStatus("Component selection request failed", "error");
      return;
    }

    const sel25 = data.loss_comparison.find((r) => r.profile === "selected" && r.temp_c === 25);
    const sel70 = data.loss_comparison.find((r) => r.profile === "selected" && r.temp_c === 70);
    const activeRow = data.loss_comparison.find((r) => r.profile === "selected" && r.temp_c === state.temp_c) || sel25;
    const passCount = data.checks.filter((c) => c.passed).length;

    ctx.slots.kpis.innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Selected Eff (25 C / 70 C)</div>
        <div class="kpi-val">${sel25.efficiency_pct.toFixed(2)}% / ${sel70.efficiency_pct.toFixed(2)}%</div>
        <div class="kpi-sub">Loss ${activeRow.total_loss_w.toFixed(2)} W @ ${state.temp_c} C</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Min Voltage Margin</div>
        <div class="kpi-val">${data.min_voltage_margin.toFixed(2)}x</div>
        <div class="kpi-sub">50 V / 100 V vs 30 V max</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Stress &amp; Pulse Checks</div>
        <div class="kpi-val">${passCount} / ${data.checks.length}</div>
        <div class="kpi-sub">${data.all_checks_passed ? "All PASS" : "Check Failed"}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">MOSFET + Diode Loss</div>
        <div class="kpi-val">${(activeRow.mosfet_cond_w + activeRow.mosfet_sw_w + activeRow.diode_cond_w).toFixed(2)} W</div>
        <div class="kpi-sub">Inductor + Shunt ${(activeRow.inductor_dcr_w + activeRow.shunt_w).toFixed(2)} W</div>
      </div>
    `;

    const bomCards = data.bom.map((p) => `
      <div class="cs-card">
        <div class="cs-card-head">
          <span class="cs-role">${escapeHtml(p.role)}</span>
          <span class="badge badge-pass">${p.v_rated_v.toFixed(0)} V | ${p.i_pulse_a.toFixed(0)} A pk</span>
        </div>
        <div class="cs-part">${escapeHtml(p.manufacturer)} ${escapeHtml(p.part_number)}</div>
        <div class="cs-meta">${escapeHtml(p.package)} | I_cont ${p.i_cont_a.toFixed(1)} A</div>
        <div class="cs-kv mono">
          <div><strong>25 C:</strong> ${formatParams(p.key_params_25c)}</div>
          <div><strong>70 C:</strong> ${formatParams(p.key_params_70c)}</div>
        </div>
        <div class="cs-notes">${escapeHtml(p.notes)}</div>
        <a class="cs-link" href="${escapeHtml(p.datasheet_url)}" target="_blank" rel="noopener">Datasheet Reference</a>
      </div>
    `).join("");

    ctx.slots.primary.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Verified Power Stage BOM</h3><span class="tag">${data.bom.length} roles</span></div>
        <div class="cs-bom-grid">${bomCards}</div>
      </div>
      <div class="panel">
        <div class="panel-head"><h3>Loss Breakdown (25 &deg;C vs 70 &deg;C)</h3><span class="tag">${state.vin_v} V / ${state.iout_a} A</span></div>
        <div class="plot-card">
          <div class="plot-subhead">Power Loss Breakdown at ${state.vin_v} V, ${state.iout_a} A</div>
          <div id="cs-loss-plot" class="cs-plot"></div>
        </div>
      </div>
    `;

    const checkRows = data.checks.map((c) => `
      <tr>
        <td>${escapeHtml(c.role)}</td>
        <td>${escapeHtml(c.check_name)}</td>
        <td class="mono">${escapeHtml(c.requirement)}</td>
        <td class="mono">${escapeHtml(c.capability)}</td>
        <td class="mono">${c.margin_ratio.toFixed(2)}x</td>
        <td><span class="badge ${c.passed ? "badge-pass" : "badge-fail"}">${c.passed ? "PASS" : "FAIL"}</span></td>
      </tr>
    `).join("");

    ctx.slots.secondary.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Derating &amp; Pulse Survival Matrix</h3><span class="tag">560 A short + 100 kHz RMS</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Role</th><th>Check</th><th>Stress</th><th>Rated</th><th>Margin</th><th>Status</th></tr></thead>
            <tbody>${checkRows}</tbody>
          </table>
        </div>
      </div>
    `;

    const categories = ["MOSFET Cond", "MOSFET Sw", "Diode", "Inductor DCR", "Shunt", "Caps ESR"];
    const toVec = (row) => [
      row.mosfet_cond_w,
      row.mosfet_sw_w,
      row.diode_cond_w,
      row.inductor_dcr_w,
      row.shunt_w,
      row.cap_esr_w,
    ];
    const ref70 = data.loss_comparison.find((r) => r.profile === "reference_real" && r.temp_c === 70);
    const traces = [
      { x: categories, y: toVec(sel25), name: `Selected 25 C (${sel25.total_loss_w.toFixed(2)} W)`, type: "bar" },
      { x: categories, y: toVec(sel70), name: `Selected 70 C (${sel70.total_loss_w.toFixed(2)} W)`, type: "bar" },
    ];
    if (ref70) {
      traces.push({ x: categories, y: toVec(ref70), name: `Reference 70 C (${ref70.total_loss_w.toFixed(2)} W)`, type: "bar" });
    }
    ctx.api.renderPlot(ctx.slots.primary.querySelector("#cs-loss-plot"), traces, {
      barmode: "group",
      yaxis: { title: "Loss (W)" },
      height: 310,
    });

    ctx.setStatus("Component BOM & loss breakdown updated", "ok");
  }

  const trigger = ctx.debounce(refresh, 120);
  const vinEl = ctx.slots.controls.querySelector("#cs-vin");
  const ioutEl = ctx.slots.controls.querySelector("#cs-iout");
  vinEl.addEventListener("input", () => {
    state.vin_v = Number(vinEl.value);
    ctx.slots.controls.querySelector("#cs-vin-val").textContent = `${state.vin_v} V`;
    trigger();
  });
  ioutEl.addEventListener("input", () => {
    state.iout_a = Number(ioutEl.value);
    ctx.slots.controls.querySelector("#cs-iout-val").textContent = `${state.iout_a} A`;
    trigger();
  });
  for (const btn of ctx.slots.controls.querySelectorAll("#cs-temp .seg-btn")) {
    btn.addEventListener("click", () => {
      for (const b of ctx.slots.controls.querySelectorAll("#cs-temp .seg-btn")) b.classList.remove("active");
      btn.classList.add("active");
      state.temp_c = Number(btn.dataset.val);
      refresh();
    });
  }

  await refresh();
}

function formatParams(obj) {
  return Object.entries(obj).map(([k, v]) => `${k}: ${v}`).join(", ");
}

function escapeHtml(txt) {
  return String(txt)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}
