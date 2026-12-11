const _ACTIVE_PLOTS = new Set();

export function renderPlot(el, traces, layout = {}) {
  if (!el || !window.Plotly) return;
  _ACTIVE_PLOTS.add(el);
  const styled = _applyThemeLayout(layout);
  const colored = _applyThemeTraces(traces);
  window.Plotly.react(el, colored, styled, { responsive: true, displayModeBar: false });
}

export function restyleAllPlots() {
  if (!window.Plotly) return;
  for (const el of _ACTIVE_PLOTS) {
    if (!document.body.contains(el)) {
      _ACTIVE_PLOTS.delete(el);
      continue;
    }
    const cs = getComputedStyle(document.documentElement);
    window.Plotly.relayout(el, {
      paper_bgcolor: cs.getPropertyValue("--plot-bg").trim(),
      plot_bgcolor: cs.getPropertyValue("--plot-bg").trim(),
      "font.color": cs.getPropertyValue("--ink").trim(),
      "xaxis.gridcolor": cs.getPropertyValue("--plot-grid").trim(),
      "yaxis.gridcolor": cs.getPropertyValue("--plot-grid").trim(),
    });
    window.Plotly.Plots.resize(el);
  }
}

function _applyThemeLayout(layout) {
  const cs = getComputedStyle(document.documentElement);
  const bg = cs.getPropertyValue("--plot-bg").trim() || "#ffffff";
  const grid = cs.getPropertyValue("--plot-grid").trim() || "#e2e8f0";
  const ink = cs.getPropertyValue("--ink").trim() || "#161616";
  const font = cs.getPropertyValue("--font-mono").trim() || "monospace";
  return {
    margin: { l: 52, r: 22, t: 36, b: 42 },
    paper_bgcolor: bg,
    plot_bgcolor: bg,
    font: { family: font, size: 11, color: ink },
    legend: { orientation: "h", y: 1.12, x: 0 },
    ...layout,
    xaxis: { gridcolor: grid, zerolinecolor: grid, ...(layout.xaxis || {}) },
    yaxis: { gridcolor: grid, zerolinecolor: grid, ...(layout.yaxis || {}) },
  };
}

function _applyThemeTraces(traces) {
  const isDark = document.documentElement.dataset.theme === "instrument";
  const palette = isDark
    ? ["#facc15", "#38bdf8", "#f472b6", "#4ade80"]
    : ["#0f62fe", "#198038", "#da1e28", "#8a3ffc"];
  return traces.map((t, i) => ({
    ...t,
    line: { color: palette[i % palette.length], ...(t.line || {}) },
  }));
}
