const _ACTIVE_PLOTS = new Set();

export function renderPlot(el, traces, layout = {}) {
  if (!el || !window.Plotly) return;
  _ACTIVE_PLOTS.add(el);
  const styled = _applyThemeLayout(layout);
  const colored = _applyThemeTraces(traces);
  window.Plotly.react(el, colored, styled, {
    responsive: true,
    displayModeBar: "hover",
    displaylogo: false,
    modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d"],
  });
}

export function restyleAllPlots() {
  if (!window.Plotly) return;
  const cs = getComputedStyle(document.documentElement);
  const bg = cs.getPropertyValue("--plot-bg").trim();
  const grid = cs.getPropertyValue("--plot-grid").trim();
  const ink = cs.getPropertyValue("--ink").trim();
  const border = cs.getPropertyValue("--border-strong").trim();
  const palette = _currentPalette();

  for (const el of _ACTIVE_PLOTS) {
    if (!document.body.contains(el)) {
      _ACTIVE_PLOTS.delete(el);
      continue;
    }
    const nTraces = Array.isArray(el.data) ? el.data.length : 0;
    for (let i = 0; i < nTraces; i += 1) {
      const color = palette[i % palette.length];
      const trace = el.data[i];
      if (trace && trace.type === "bar") {
        window.Plotly.restyle(el, { "marker.color": color }, [i]);
      } else {
        window.Plotly.restyle(el, { "line.color": color, "marker.color": color }, [i]);
      }
    }
    window.Plotly.relayout(el, {
      paper_bgcolor: bg,
      plot_bgcolor: bg,
      "font.color": ink,
      "hoverlabel.bgcolor": cs.getPropertyValue("--surface-alt").trim(),
      "hoverlabel.bordercolor": border,
      "hoverlabel.font.color": ink,
      "xaxis.gridcolor": grid,
      "xaxis.zerolinecolor": grid,
      "xaxis.linecolor": border,
      "xaxis.tickcolor": border,
      "yaxis.gridcolor": grid,
      "yaxis.zerolinecolor": grid,
      "yaxis.linecolor": border,
      "yaxis.tickcolor": border,
    });
    window.Plotly.Plots.resize(el);
  }
}

function _currentPalette() {
  const isDark = document.documentElement.dataset.theme === "instrument";
  return isDark
    ? ["#e5a93c", "#5b9cf6", "#57b887", "#e06c65", "#a799d8"]
    : ["#1d4ed8", "#c2410c", "#15803d", "#6d28d9", "#475569"];
}

function _applyThemeLayout(layout) {
  const cs = getComputedStyle(document.documentElement);
  const bg = cs.getPropertyValue("--plot-bg").trim() || "#ffffff";
  const grid = cs.getPropertyValue("--plot-grid").trim() || "#e2e8f0";
  const border = cs.getPropertyValue("--border-strong").trim() || "#94a3b8";
  const surfAlt = cs.getPropertyValue("--surface-alt").trim() || "#f8fafc";
  const ink = cs.getPropertyValue("--ink").trim() || "#161616";
  const font = cs.getPropertyValue("--font-mono").trim() || "monospace";
  const hasY2 = Boolean(layout.yaxis2);
  const baseMargin = { l: 60, r: hasY2 ? 60 : 24, t: 38, b: 46 };
  const mergedMargin = layout.margin ? { ...baseMargin, ...layout.margin } : baseMargin;
  const res = {
    paper_bgcolor: bg,
    plot_bgcolor: bg,
    font: { family: font, size: 11, color: ink },
    hovermode: "x unified",
    hoverlabel: { bgcolor: surfAlt, bordercolor: border, font: { family: font, size: 11, color: ink } },
    legend: {
      orientation: "h",
      x: 0,
      y: 1.04,
      xanchor: "left",
      yanchor: "bottom",
      bgcolor: "rgba(0,0,0,0)",
      font: { size: 11 },
    },
    ...layout,
    margin: mergedMargin,
    xaxis: {
      gridcolor: grid,
      griddash: "dot",
      zerolinecolor: grid,
      showline: true,
      linecolor: border,
      ticks: "outside",
      tickcolor: border,
      automargin: true,
      ...(layout.xaxis || {}),
    },
    yaxis: {
      gridcolor: grid,
      griddash: "dot",
      zerolinecolor: grid,
      showline: true,
      linecolor: border,
      ticks: "outside",
      tickcolor: border,
      automargin: true,
      ...(layout.yaxis || {}),
    },
  };
  if (layout.yaxis2) {
    res.yaxis2 = {
      gridcolor: "rgba(0,0,0,0)",
      zeroline: false,
      showline: true,
      linecolor: border,
      ticks: "outside",
      tickcolor: border,
      automargin: true,
      ...layout.yaxis2,
    };
  }
  return res;
}

function _applyThemeTraces(traces) {
  const palette = _currentPalette();
  return traces.map((t, i) => {
    const color = palette[i % palette.length];
    if (t.type === "bar") {
      return { ...t, marker: { color, ...(t.marker || {}) } };
    }
    return {
      ...t,
      line: { color, ...(t.line || {}) },
      marker: { color, ...(t.marker || {}) },
    };
  });
}
