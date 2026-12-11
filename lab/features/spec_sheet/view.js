export async function mount(ctx) {
  ctx.setStatus("Loading specification and statechart...", "busy");
  const data = await ctx.api.fetchJson("/api/spec_sheet", { method: "POST", body: {} });
  if (!ctx.isActive()) return;
  if (!data || !data.ok) {
    ctx.setStatus("Failed to load spec_sheet data", "error");
    return;
  }

  ctx.slots.controls.innerHTML = `
    <div class="ctrl-note">
      <span class="badge badge-pass">SPEC LOCKED</span>
      <span>Starlark truth: <code>projects/buck_ocp/spec.star</code> &amp; <code>statechart.star</code></span>
    </div>
  `;

  ctx.slots.kpis.innerHTML = `
    <div class="kpi-card"><div class="kpi-label">Input Range</div><div class="kpi-val">18 – 30 V</div><div class="kpi-sub">24 V nominal</div></div>
    <div class="kpi-card"><div class="kpi-label">Nominal Load</div><div class="kpi-val">20 A</div><div class="kpi-sub">Dmax 0.98 pass-through</div></div>
    <div class="kpi-card"><div class="kpi-label">OCP Ladder</div><div class="kpi-val">120 / 60 / 30 A</div><div class="kpi-sub">15 ms / 30 ms / 500 ms</div></div>
    <div class="kpi-card"><div class="kpi-label">Reaction &amp; Margins</div><div class="kpi-val">&le; 1.0 ms</div><div class="kpi-sub">PM &ge; 45&deg;, GM &ge; 12 dB</div></div>
  `;

  const groups = [];
  const byGroup = new Map();
  for (const row of data.spec_rows) {
    if (!byGroup.has(row.group)) {
      byGroup.set(row.group, []);
      groups.push(row.group);
    }
    byGroup.get(row.group).push(row);
  }

  const tableHtml = groups.map((g) => {
    const trs = byGroup.get(g).map((r) => `
      <tr>
        <td>${escapeHtml(r.parameter)}</td>
        <td class="mono">${escapeHtml(r.value)}</td>
        <td class="muted">${escapeHtml(r.notes)}</td>
      </tr>
    `).join("");
    return `<tr class="group-row"><td colspan="3">${escapeHtml(g)}</td></tr>${trs}`;
  }).join("");

  const conceptHtml = data.concept_summary.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  const promptHtml = data.prompt_to_result.map((p) => `
    <div class="prompt-item">
      <div class="prompt-stage">${escapeHtml(p.stage)}</div>
      <div class="prompt-text">${escapeHtml(p.prompt)}</div>
      <div class="prompt-res">${escapeHtml(p.result)}</div>
    </div>
  `).join("");

  ctx.slots.primary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>QUINT4-Aligned Buck OCP Specification</h3><span class="tag">spec.star</span></div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Parameter</th><th>Value</th><th>Notes</th></tr></thead>
          <tbody>${tableHtml}</tbody>
        </table>
      </div>
    </div>
  `;

  ctx.slots.secondary.innerHTML = `
    <div class="panel">
      <div class="panel-head"><h3>Operating Concept &amp; AI Workflow</h3><span class="tag">01</span></div>
      <ul class="concept-list">${conceptHtml}</ul>
      <div class="prompt-grid">${promptHtml}</div>
    </div>
    <div class="panel">
      <div class="panel-head"><h3>Verified Protection Statechart</h3><span class="tag">statechart.star</span></div>
      <div class="state-diagram">${renderStateSvg(data.states, data.edges)}</div>
    </div>
  `;

  ctx.setStatus("Specification and statechart invariants verified", "ok");
}

function renderStateSvg(states, edges) {
  const pos = {
    SoftStart: [85, 72],
    Normal: [275, 72],
    Detect: [465, 72],
    Classify: [465, 182],
    Phase1: [115, 292],
    Phase2: [290, 292],
    Phase3: [465, 292],
    Latched: [290, 402],
  };
  const boxes = states.map((s) => {
    const [cx, cy] = pos[s.name] || [100, 100];
    const w = 136;
    const h = 48;
    const x = cx - w / 2;
    const y = cy - h / 2;
    const sub = s.iref_a > 0 ? `${s.iref_a} A / ${formatDur(s.duration_s)}` : (s.pwm_enabled ? s.control_mode : "PWM OFF / 60s");
    const cls = s.name === "Latched" ? "sc-node sc-off" : (s.group === "Limiting" ? "sc-node sc-limit" : "sc-node");
    return `
      <g class="${cls}">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="6"></rect>
        <text x="${cx}" y="${cy - 4}" class="sc-title">${escapeHtml(s.name)}</text>
        <text x="${cx}" y="${cy + 14}" class="sc-sub">${escapeHtml(sub)}</text>
      </g>
    `;
  }).join("");

  const lines = edges.map((e) => {
    const a = pos[e.from_state];
    const b = pos[e.to_state];
    if (!a || !b) return "";
    if (e.from_state === "SoftStart" && e.to_state === "Detect") {
      return `<path d="M ${a[0]} ${a[1] - 24} Q 275 8 ${b[0]} ${b[1] - 26}" fill="none" class="sc-edge" marker-end="url(#sc-arrow)"></path>`;
    }
    if (e.from_state === "Detect" && e.to_state === "Normal") {
      return `<path d="M ${a[0] - 68} ${a[1] + 10} Q 370 108 ${b[0] + 70} ${b[1] + 10}" fill="none" class="sc-edge" marker-end="url(#sc-arrow)"></path>`;
    }
    if (e.from_state === "Normal" && e.to_state === "Detect") {
      return `<line x1="${a[0] + 68}" y1="${a[1] - 6}" x2="${b[0] - 70}" y2="${b[1] - 6}" class="sc-edge" marker-end="url(#sc-arrow)"></line>`;
    }
    const dx = b[0] - a[0];
    const dy = b[1] - a[1];
    const len = Math.hypot(dx, dy) || 1;
    const ux = dx / len;
    const uy = dy / len;
    const x1 = a[0] + ux * 42;
    const y1 = a[1] + uy * 24;
    const x2 = b[0] - ux * 44;
    const y2 = b[1] - uy * 26;
    return `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" class="sc-edge" marker-end="url(#sc-arrow)"></line>`;
  }).join("");

  return `
    <svg viewBox="0 0 560 448" class="sc-svg" role="img" aria-label="Buck OCP Statechart">
      <defs>
        <marker id="sc-arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
          <polygon points="0 0, 8 3, 0 6" class="sc-arrow-head"></polygon>
        </marker>
      </defs>
      ${lines}
      ${boxes}
    </svg>
  `;
}

function formatDur(s) {
  if (s >= 1) return `${s.toFixed(0)} s`;
  if (s >= 0.001) return `${(s * 1000).toFixed(0)} ms`;
  return `${(s * 1e6).toFixed(0)} us`;
}

function escapeHtml(txt) {
  return String(txt)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}
