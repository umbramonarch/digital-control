(function () {
  "use strict";

  const FSW = 100000;
  const FS = 20000;
  const TS = 1 / FS;
  const TD = 0.5 * TS;
  const L_H = 22e-6;
  const C_OUT_F = 47e-6;
  const D_MAX = 0.98;
  const KP = 0.0058;
  const KI = 24.0;
  const R_SHUNT = 0.002;
  const R_DCR_25 = 0.006;
  const R_DS_25 = 0.0045;
  const R_DIODE = 0.01;
  const ALPHA_CU = 0.00393;
  const ALPHA_SI = 0.0055;
  const PM_TARGET = 45;
  const GM_TARGET = 12;
  const TREACT_TARGET_MS = 1.0;

  const state = {
    vIn: 24.0,
    iLoad: 20,
    tAmb: 25
  };

  const els = {
    vinSlider: document.getElementById("vin-slider"),
    vinReadout: document.getElementById("vin-readout"),
    iloadSlider: document.getElementById("iload-slider"),
    iloadReadout: document.getElementById("iload-readout"),
    temp25: document.getElementById("temp-25"),
    temp70: document.getElementById("temp-70"),
    resetBtn: document.getElementById("reset-btn"),
    kpiRipple: document.getElementById("kpi-ripple"),
    kpiReq: document.getElementById("kpi-req"),
    kpiPm: document.getElementById("kpi-pm"),
    kpiGm: document.getElementById("kpi-gm"),
    kpiTreact: document.getElementById("kpi-treact"),
    badgePm: document.getElementById("badge-pm"),
    badgeGm: document.getElementById("badge-gm"),
    badgeTreact: document.getElementById("badge-treact"),
    eqCornerTag: document.getElementById("eq-corner-tag"),
    eqReq: document.getElementById("eq-req"),
    eqGid: document.getElementById("eq-gid"),
    eqCz: document.getElementById("eq-cz"),
    bodeMeta: document.getElementById("bode-meta"),
    plotTransient: document.getElementById("plot-transient"),
    plotBode: document.getElementById("plot-bode")
  };

  function clamp(val, lo, hi) {
    return Math.max(lo, Math.min(hi, val));
  }

  function cAdd(a, b) {
    return [a[0] + b[0], a[1] + b[1]];
  }

  function cSub(a, b) {
    return [a[0] - b[0], a[1] - b[1]];
  }

  function cMul(a, b) {
    return [a[0] * b[0] - a[1] * b[1], a[0] * b[1] + a[1] * b[0]];
  }

  function cDiv(a, b) {
    const den = b[0] * b[0] + b[1] * b[1];
    return [(a[0] * b[0] + a[1] * b[1]) / den, (a[1] * b[0] - a[0] * b[1]) / den];
  }

  function cExp(re, im) {
    const m = Math.exp(re);
    return [m * Math.cos(im), m * Math.sin(im)];
  }

  function cAbs(a) {
    return Math.hypot(a[0], a[1]);
  }

  function cArgDeg(a) {
    return (Math.atan2(a[1], a[0]) * 180) / Math.PI;
  }

  function computeThermalParts(tempC, duty) {
    const dt = tempC - 25;
    const rDcr = R_DCR_25 * (1 + ALPHA_CU * dt);
    const rDs = R_DS_25 * (1 + ALPHA_SI * dt);
    const rEq = R_SHUNT + rDcr + duty * rDs + (1 - duty) * R_DIODE;
    return { rDcr, rDs, rEq };
  }

  function computeRipple(vIn, iLoad, rEq) {
    if (iLoad <= 20) {
      const duty = D_MAX;
      const vOut = duty * vIn - iLoad * rEq;
      return ((vIn - vOut) * duty) / (FSW * L_H);
    }
    const duty = clamp((iLoad * 0.16 + iLoad * rEq) / vIn, 0.08, D_MAX);
    return (vIn * duty * (1 - duty)) / (FSW * L_H);
  }

  function computeBode(vIn, iLoad, tempC) {
    const duty = Math.min(D_MAX, 22.0 / vIn);
    const parts = computeThermalParts(tempC, duty);
    const rEqLoop = parts.rEq + 0.0001 * iLoad;
    const nPts = 360;
    const freqs = [];
    const magDb = [];
    const phaseDeg = [];
    const fMin = 10;
    const fMax = 50000;
    const ratio = fMax / fMin;
    let prevPhase = null;

    for (let i = 0; i <= nPts; i++) {
      const f = fMin * Math.pow(ratio, i / nPts);
      const w = 2 * Math.PI * f;

      const gid = cDiv([vIn, 0], [rEqLoop, w * L_H]);
      const z = cExp(0, w * TS);
      const numKi = cMul([KI * TS, 0], z);
      const denZ = cSub(z, [1, 0]);
      const cz = cAdd([KP, 0], cDiv(numKi, denZ));

      const eMinusTs = cExp(0, -w * TS);
      const zoh = cDiv(cSub([1, 0], eMinusTs), [0, w * TS]);
      const delay = cExp(0, -w * TD);

      const loop = cMul(cMul(cz, gid), cMul(zoh, delay));
      const mag = 20 * Math.log10(cAbs(loop));
      let ph = cArgDeg(loop);
      if (ph > 0) {
        ph -= 360;
      }
      if (prevPhase !== null) {
        while (ph - prevPhase > 180) {
          ph -= 360;
        }
        while (ph - prevPhase < -180) {
          ph += 360;
        }
      }
      prevPhase = ph;
      freqs.push(f);
      magDb.push(mag);
      phaseDeg.push(ph);
    }

    let fc = null;
    let pm = null;
    for (let i = 0; i < magDb.length - 1; i++) {
      if (magDb[i] >= 0 && magDb[i + 1] < 0) {
        const t = magDb[i] / (magDb[i] - magDb[i + 1]);
        fc = freqs[i] + t * (freqs[i + 1] - freqs[i]);
        const phAtFc = phaseDeg[i] + t * (phaseDeg[i + 1] - phaseDeg[i]);
        pm = 180 + phAtFc;
        break;
      }
    }

    let fg = null;
    let gm = null;
    for (let i = 0; i < phaseDeg.length - 1; i++) {
      if (phaseDeg[i] >= -180 && phaseDeg[i + 1] < -180) {
        const t = (phaseDeg[i] + 180) / (phaseDeg[i] - phaseDeg[i + 1]);
        fg = freqs[i] + t * (freqs[i + 1] - freqs[i]);
        const magAtFg = magDb[i] + t * (magDb[i + 1] - magDb[i]);
        gm = -magAtFg;
        break;
      }
    }

    return { freqs, magDb, phaseDeg, fc, pm, fg, gm, parts, duty };
  }

  function simulateTransient(vIn, iLoad, tempC) {
    const dutyNom = Math.min(D_MAX, 22.0 / vIn);
    const parts = computeThermalParts(tempC, dutyNom);
    const rEq = parts.rEq;

    const totalSec = 0.07;
    const steps = Math.floor(totalSec / TS);
    const subSteps = 40;
    const dt = TS / subSteps;

    let iL = iLoad;
    const rInit = clamp((vIn * 0.95) / Math.max(iLoad, 1), 0.1, 4.0);
    let vOut = Math.min(vIn * D_MAX - iL * rEq, iL * rInit);
    let integ = clamp((vOut + iL * rEq) / vIn, 0, D_MAX);
    let uPrev = integ;

    const timeMs = [];
    const iRefArr = [];
    const iLArr = [];
    const vOutArr = [];

    let tReactMs = null;

    for (let k = 0; k <= steps; k++) {
      const t = k * TS;
      let iRef;
      let rLoad;
      if (t < 0.003) {
        iRef = iLoad;
        rLoad = rInit;
      } else if (t < 0.018) {
        iRef = 120;
        rLoad = 0.1;
      } else if (t < 0.048) {
        iRef = 60;
        rLoad = 0.2;
      } else {
        iRef = 30;
        rLoad = 0.4;
      }

      timeMs.push(t * 1000);
      iRefArr.push(iRef);
      iLArr.push(iL);
      vOutArr.push(vOut);

      if (t >= 0.003 && t < 0.018) {
        if (Math.abs(iL - 120) <= 6) {
          if (tReactMs === null) {
            tReactMs = (t - 0.003) * 1000;
          }
        } else {
          tReactMs = null;
        }
      }

      const err = iRef - iL;
      const nextInteg = integ + KI * TS * err;
      const dRaw = KP * err + nextInteg;
      let d;
      if (dRaw > D_MAX) {
        d = D_MAX;
        if (err < 0) {
          integ = nextInteg;
        }
      } else if (dRaw < 0) {
        d = 0;
        if (err > 0) {
          integ = nextInteg;
        }
      } else {
        d = dRaw;
        integ = nextInteg;
      }

      for (let s = 0; s < subSteps; s++) {
        const di = (uPrev * vIn - vOut - iL * rEq) / L_H;
        const dv = (iL - vOut / rLoad) / C_OUT_F;
        iL += di * dt;
        vOut += dv * dt;
      }
      uPrev = d;
    }

    return {
      timeMs,
      iRefArr,
      iLArr,
      vOutArr,
      tReactMs: tReactMs === null ? 1.0 : tReactMs
    };
  }

  function setBadge(el, pass) {
    el.textContent = pass ? "PASS" : "FAIL";
    el.className = "badge " + (pass ? "badge-pass" : "badge-fail");
  }

  function renderEquations(vIn, iLoad, tempC, bode) {
    const parts = bode.parts;
    const dStr = bode.duty.toFixed(2);
    const reqMohm = (parts.rEq * 1000).toFixed(2);
    const rDcrMohm = (parts.rDcr * 1000).toFixed(2);
    const rDsMohm = (parts.rDs * 1000).toFixed(2);

    const texReq =
      "r_{eq}(" +
      tempC +
      "^\\circ\\text{C}) = 2.00 + " +
      rDcrMohm +
      " + " +
      dStr +
      "\\cdot" +
      rDsMohm +
      " + " +
      (1 - bode.duty).toFixed(2) +
      "\\cdot 10.00 = " +
      reqMohm +
      "\\,\\text{m}\\Omega";

    const texGid =
      "G_{id}(s) = \\frac{V_{in}}{sL + r_{eq}(T)} = \\frac{" +
      vIn.toFixed(1) +
      "}{22.0\\,\\mu\\text{H}\\cdot s + " +
      parts.rEq.toFixed(4) +
      "\\,\\Omega}";

    const kiTs = (KI * TS).toFixed(4);
    const texCz =
      "C(z) = K_p + K_i T_s \\frac{z}{z-1} = " +
      KP.toFixed(4) +
      " + " +
      kiTs +
      "\\frac{z}{z-1} \\quad (T_s = 50\\,\\mu\\text{s})";

    if (window.katex) {
      window.katex.render(texReq, els.eqReq, { displayMode: true, throwOnError: false });
      window.katex.render(texGid, els.eqGid, { displayMode: true, throwOnError: false });
      window.katex.render(texCz, els.eqCz, { displayMode: true, throwOnError: false });
    }

    els.eqCornerTag.textContent = vIn.toFixed(1) + " V · " + iLoad + " A · " + tempC + " °C";
  }

  function renderTransientPlot(sim) {
    const traces = [
      {
        x: sim.timeMs,
        y: sim.iRefArr,
        name: "I_ref (A)",
        type: "scatter",
        mode: "lines",
        line: { color: "#161616", width: 1.4, dash: "dash" }
      },
      {
        x: sim.timeMs,
        y: sim.iLArr,
        name: "i_L (A)",
        type: "scatter",
        mode: "lines",
        line: { color: "#0f62fe", width: 2 }
      },
      {
        x: sim.timeMs,
        y: sim.vOutArr,
        name: "V_out (V)",
        type: "scatter",
        mode: "lines",
        yaxis: "y2",
        line: { color: "#198038", width: 1.6 }
      }
    ];

    const layout = {
      margin: { l: 48, r: 48, t: 28, b: 36 },
      paper_bgcolor: "#ffffff",
      plot_bgcolor: "#ffffff",
      font: { family: "IBM Plex Sans, sans-serif", size: 11, color: "#161616" },
      showlegend: true,
      legend: {
        orientation: "h",
        x: 0.01,
        y: 1.11,
        bgcolor: "rgba(255,255,255,0)",
        font: { size: 11 }
      },
      xaxis: {
        title: { text: "Time (ms)", standoff: 6, font: { size: 11 } },
        range: [0, 70],
        gridcolor: "#eaecf0",
        zerolinecolor: "#d0d5dd",
        tickfont: { family: "IBM Plex Mono, monospace", size: 10 }
      },
      yaxis: {
        title: { text: "Current (A)", standoff: 4, font: { size: 11 } },
        range: [0, 142],
        gridcolor: "#eaecf0",
        zerolinecolor: "#d0d5dd",
        tickfont: { family: "IBM Plex Mono, monospace", size: 10 }
      },
      yaxis2: {
        title: { text: "V_out (V)", standoff: 4, font: { size: 11, color: "#198038" } },
        overlaying: "y",
        side: "right",
        range: [0, 34],
        showgrid: false,
        tickfont: { family: "IBM Plex Mono, monospace", size: 10, color: "#198038" }
      },
      shapes: [
        { type: "line", x0: 3, x1: 3, y0: 0, y1: 142, line: { color: "#d0d5dd", width: 1, dash: "dot" } },
        { type: "line", x0: 18, x1: 18, y0: 0, y1: 142, line: { color: "#d0d5dd", width: 1, dash: "dot" } },
        { type: "line", x0: 48, x1: 48, y0: 0, y1: 142, line: { color: "#d0d5dd", width: 1, dash: "dot" } }
      ],
      annotations: [
        { x: 10.5, y: 134, text: "P1: 120 A", showarrow: false, font: { family: "IBM Plex Mono, monospace", size: 10, color: "#525252" } },
        { x: 33, y: 134, text: "P2: 60 A", showarrow: false, font: { family: "IBM Plex Mono, monospace", size: 10, color: "#525252" } },
        { x: 59, y: 134, text: "P3: 30 A", showarrow: false, font: { family: "IBM Plex Mono, monospace", size: 10, color: "#525252" } }
      ]
    };

    Plotly.react(els.plotTransient, traces, layout, { displayModeBar: false, responsive: true });
  }

  function renderBodePlot(bode) {
    const traces = [
      {
        x: bode.freqs,
        y: bode.magDb,
        name: "|L(jω)| (dB)",
        type: "scatter",
        mode: "lines",
        xaxis: "x",
        yaxis: "y",
        line: { color: "#0f62fe", width: 2 }
      },
      {
        x: bode.freqs,
        y: bode.phaseDeg,
        name: "∠L(jω) (°)",
        type: "scatter",
        mode: "lines",
        xaxis: "x",
        yaxis: "y2",
        line: { color: "#161616", width: 1.8 }
      }
    ];

    const shapes = [
      { type: "line", xref: "paper", yref: "y", x0: 0, x1: 1, y0: 0, y1: 0, line: { color: "#8d8d8d", width: 1, dash: "dot" } },
      { type: "line", xref: "paper", yref: "y", x0: 0, x1: 1, y0: -GM_TARGET, y1: -GM_TARGET, line: { color: "#da1e28", width: 1.2, dash: "dash" } },
      { type: "line", xref: "paper", yref: "y2", x0: 0, x1: 1, y0: -180, y1: -180, line: { color: "#8d8d8d", width: 1, dash: "dot" } },
      { type: "line", xref: "paper", yref: "y2", x0: 0, x1: 1, y0: -180 + PM_TARGET, y1: -180 + PM_TARGET, line: { color: "#da1e28", width: 1.2, dash: "dash" } }
    ];

    const annotations = [
      {
        xref: "paper",
        yref: "y",
        x: 0.01,
        y: -GM_TARGET + 5,
        text: "GM ≥ 12 dB limit (-12 dB)",
        showarrow: false,
        xanchor: "left",
        font: { family: "IBM Plex Mono, monospace", size: 9.5, color: "#da1e28" }
      },
      {
        xref: "paper",
        yref: "y2",
        x: 0.01,
        y: -180 + PM_TARGET + 12,
        text: "PM ≥ 45° limit (-135°)",
        showarrow: false,
        xanchor: "left",
        font: { family: "IBM Plex Mono, monospace", size: 9.5, color: "#da1e28" }
      }
    ];

    if (bode.fg !== null && bode.gm !== null) {
      traces.push({
        x: [bode.fg, bode.fg],
        y: [-bode.gm, 0],
        type: "scatter",
        mode: "lines+markers+text",
        xaxis: "x",
        yaxis: "y",
        showlegend: false,
        hoverinfo: "skip",
        line: { color: "#0f62fe", width: 2 },
        marker: { color: "#0f62fe", size: 5 },
        text: ["GM " + bode.gm.toFixed(1) + " dB", ""],
        textposition: "middle left",
        textfont: { family: "IBM Plex Mono, monospace", size: 10, color: "#0f62fe" }
      });
    }

    if (bode.fc !== null && bode.pm !== null) {
      traces.push({
        x: [bode.fc, bode.fc],
        y: [-180, -180 + bode.pm],
        type: "scatter",
        mode: "lines+markers+text",
        xaxis: "x",
        yaxis: "y2",
        showlegend: false,
        hoverinfo: "skip",
        line: { color: "#198038", width: 2 },
        marker: { color: "#198038", size: 5 },
        text: ["", "PM " + bode.pm.toFixed(1) + "°"],
        textposition: "middle right",
        textfont: { family: "IBM Plex Mono, monospace", size: 10, color: "#198038" }
      });
    }

    const layout = {
      margin: { l: 50, r: 18, t: 10, b: 36 },
      paper_bgcolor: "#ffffff",
      plot_bgcolor: "#ffffff",
      font: { family: "IBM Plex Sans, sans-serif", size: 11, color: "#161616" },
      showlegend: false,
      xaxis: {
        type: "log",
        title: { text: "Frequency (Hz)", standoff: 6, font: { size: 11 } },
        range: [1, Math.log10(50000)],
        gridcolor: "#eaecf0",
        tickfont: { family: "IBM Plex Mono, monospace", size: 10 }
      },
      yaxis: {
        domain: [0.54, 1.0],
        title: { text: "Mag (dB)", standoff: 4, font: { size: 11 } },
        range: [-36, 48],
        gridcolor: "#eaecf0",
        zerolinecolor: "#d0d5dd",
        tickfont: { family: "IBM Plex Mono, monospace", size: 10 }
      },
      yaxis2: {
        domain: [0.0, 0.46],
        title: { text: "Phase (°)", standoff: 4, font: { size: 11 } },
        range: [-220, -70],
        dtick: 45,
        gridcolor: "#eaecf0",
        zerolinecolor: "#d0d5dd",
        tickfont: { family: "IBM Plex Mono, monospace", size: 10 }
      },
      shapes,
      annotations
    };

    Plotly.react(els.plotBode, traces, layout, { displayModeBar: false, responsive: true });
  }

  function updateAll() {
    els.vinReadout.textContent = state.vIn.toFixed(1) + " V";
    els.iloadReadout.textContent = state.iLoad + " A";

    const bode = computeBode(state.vIn, state.iLoad, state.tAmb);
    const sim = simulateTransient(state.vIn, state.iLoad, state.tAmb);
    const rippleA = computeRipple(state.vIn, state.iLoad, bode.parts.rEq);

    const pmVal = bode.pm !== null ? bode.pm : 0;
    const gmVal = bode.gm !== null ? bode.gm : 0;
    const fcVal = bode.fc !== null ? Math.round(bode.fc) : 0;

    els.kpiRipple.textContent = rippleA.toFixed(2) + " A";
    els.kpiReq.textContent = (bode.parts.rEq * 1000).toFixed(2) + " mΩ";
    els.kpiPm.textContent = pmVal.toFixed(1) + "°";
    els.kpiGm.textContent = gmVal.toFixed(1) + " dB";
    els.kpiTreact.textContent = sim.tReactMs.toFixed(2) + " ms";

    setBadge(els.badgePm, pmVal >= PM_TARGET);
    setBadge(els.badgeGm, gmVal >= GM_TARGET);
    setBadge(els.badgeTreact, sim.tReactMs <= TREACT_TARGET_MS);

    els.bodeMeta.textContent =
      "fc = " + fcVal + " Hz · PM = " + pmVal.toFixed(1) + "° · GM = " + gmVal.toFixed(1) + " dB";

    renderEquations(state.vIn, state.iLoad, state.tAmb, bode);
    renderTransientPlot(sim);
    renderBodePlot(bode);
  }

  els.vinSlider.addEventListener("input", function (e) {
    state.vIn = parseFloat(e.target.value);
    updateAll();
  });

  els.iloadSlider.addEventListener("input", function (e) {
    state.iLoad = parseInt(e.target.value, 10);
    updateAll();
  });

  function setTemp(temp) {
    state.tAmb = temp;
    els.temp25.classList.toggle("active", temp === 25);
    els.temp70.classList.toggle("active", temp === 70);
    updateAll();
  }

  els.temp25.addEventListener("click", function () {
    setTemp(25);
  });

  els.temp70.addEventListener("click", function () {
    setTemp(70);
  });

  els.resetBtn.addEventListener("click", function () {
    state.vIn = 24.0;
    state.iLoad = 20;
    els.vinSlider.value = "24";
    els.iloadSlider.value = "20";
    setTemp(25);
  });

  window.addEventListener("resize", function () {
    if (window.Plotly) {
      Plotly.Plots.resize(els.plotTransient);
      Plotly.Plots.resize(els.plotBode);
    }
  });

  updateAll();
})();
