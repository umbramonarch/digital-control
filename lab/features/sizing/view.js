export async function mount(ctx) {
  let state = { vin_v: 24, iout_a: 20, temp_c: 25, profile: "reference_real" };

  ctx.slots.controls.innerHTML = `
    <div class="ctrl-group">
      <label class="ctrl-label"><span>V_in</span><strong id="sz-vin-val">24 V</strong></label>
      <input id="sz-vin" type="range" min="18" max="30" step="1" value="24" />
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>I_out</span><strong id="sz-iout-val">20 A</strong></label>
      <input id="sz-iout" type="range" min="5" max="120" step="5" value="20" />
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>T_amb</span></label>
      <div class="seg-group" id="sz-temp">
        <button type="button" class="seg-btn active" data-val="25">25 &deg;C</button>
        <button type="button" class="seg-btn" data-val="70">70 &deg;C</button>
      </div>
    </div>
    <div class="ctrl-group">
      <label class="ctrl-label"><span>Parts</span></label>
      <div class="seg-group" id="sz-prof">
        <button type="button" class="seg-btn active" data-val="reference_real">Real Loss</button>
        <button type="button" class="seg-btn" data-val="ideal">Ideal</button>
      </div>
    </div>
  `;

  const vinEl = ctx.slots.controls.querySelector("#sz-vin");
  const ioutEl = ctx.slots.controls.querySelector("#sz-iout");
  const vinVal = ctx.slots.controls.querySelector("#sz-vin-val");
  const ioutVal = ctx.slots.controls.querySelector("#sz-iout-val");

  async function refresh() {
    ctx.setStatus("Computing power-stage sizing and losses...", "busy");
    const data = await ctx.api.fetchJson("/api/sizing", { method: "POST", body: state });
    if (!ctx.isActive()) return;
    if (!data || !data.ok) {
      ctx.setStatus("Sizing request failed", "error");
      return;
    }
    const eqMap = Object.fromEntries(data.equations.map((e) => [e.symbol, e]));
    ctx.slots.kpis.innerHTML = `
      <div class="kpi-card"><div class="kpi-label">Duty Ratio</div><div class="kpi-val">${eqMap.D.value.toFixed(3)}</div><div class="kpi-sub">Vout ${eqMap.V_out.value.toFixed(2)} V</div></div>
      <div class="kpi-card"><div class="kpi-label">Inductor Ripple</div><div class="kpi-val">${eqMap.Delta_iL.value.toFixed(2)} A</div><div class="kpi-sub">Peak ${eqMap.I_L_pk.value.toFixed(2)} A</div></div>
      <div class="kpi-card"><div class="kpi-label">Efficiency</div><div class="kpi-val">${eqMap.eta.value.toFixed(2)} %</div><div class="kpi-sub">Loss ${eqMap.P_loss.value.toFixed(2)} W</div></div>
      <div class="kpi-card"><div class="kpi-label">Uncontrolled Short</div><div class="kpi-val">${data.uncontrolled_short_peak_a.toFixed(0)} A</div><div class="kpi-sub">100 us window @ 30 V</div></div>
    `;

    const eqCards = data.equations.map((eq, idx) => `
      <div class="eq-row">
        <div class="eq-meta">
          <div class="eq-name">${escapeHtml(eq.label)}</div>
          <div class="eq-val mono">${formatNum(eq.value)} ${escapeHtml(eq.unit)}</div>
        </div>
        <div class="eq-math" id="sz-eq-${idx}"></div>
      </div>
    `).join("");

    const cornerRows = data.corners.map((c) => `
      <tr>
        <td>${escapeHtml(c.label)}</td>
        <td class="mono">${c.vin_v.toFixed(0)} V</td>
        <td class="mono">${c.iout_a.toFixed(0)} A</td>
        <td class="mono">${c.temp_c.toFixed(0)} C</td>
        <td class="mono">${c.duty.toFixed(3)}</td>
        <td class="mono">${c.delta_il_a.toFixed(2)} A</td>
        <td class="mono">${c.total_loss_w.toFixed(2)} W</td>
        <td class="mono">${c.efficiency_pct.toFixed(2)} %</td>
      </tr>
    `).join("");

    ctx.slots.primary.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Sizing &amp; Loss Equations</h3><span class="tag">${escapeHtml(data.profile)}</span></div>
        <div class="eq-list">${eqCards}</div>
      </div>
    `;
    ctx.slots.secondary.innerHTML = `
      <div class="panel">
        <div class="panel-head"><h3>Operating Corner Stress Matrix</h3><span class="tag">24 corners</span></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Mode</th><th>Vin</th><th>Iout</th><th>T</th><th>D</th><th>dIL</th><th>Ploss</th><th>Eff</th></tr></thead>
            <tbody>${cornerRows}</tbody>
          </table>
        </div>
      </div>
    `;

    data.equations.forEach((eq, idx) => {
      const el = ctx.slots.primary.querySelector(`#sz-eq-${idx}`);
      if (el) ctx.api.renderMath(el, eq.latex);
    });
    ctx.setStatus("Sizing updated", "ok");
  }

  const trigger = ctx.debounce(refresh, 120);
  vinEl.addEventListener("input", () => {
    state.vin_v = Number(vinEl.value);
    vinVal.textContent = `${state.vin_v} V`;
    trigger();
  });
  ioutEl.addEventListener("input", () => {
    state.iout_a = Number(ioutEl.value);
    ioutVal.textContent = `${state.iout_a} A`;
    trigger();
  });
  bindSegmented(ctx.slots.controls.querySelector("#sz-temp"), (v) => {
    state.temp_c = Number(v);
    refresh();
  });
  bindSegmented(ctx.slots.controls.querySelector("#sz-prof"), (v) => {
    state.profile = v;
    refresh();
  });

  await refresh();
}

function bindSegmented(root, onChange) {
  const btns = Array.from(root.querySelectorAll(".seg-btn"));
  for (const btn of btns) {
    btn.addEventListener("click", () => {
      for (const b of btns) b.classList.remove("active");
      btn.classList.add("active");
      onChange(btn.dataset.val);
    });
  }
}

function formatNum(v) {
  if (Math.abs(v) > 0 && Math.abs(v) < 0.01) return v.toExponential(3);
  return v.toFixed(3);
}

function escapeHtml(txt) {
  return String(txt).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}
