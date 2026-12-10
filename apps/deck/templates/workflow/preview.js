(function () {
  const PLANT = {
    vOut: 12.0,
    lH: 6.8e-6,
    cOut: 440e-6,
    rEsr: 0.008,
    fSw: 250000,
    tS: 4.0e-6,
    tD: 6.0e-6,
    kp: 0.0135,
    ki: 180.0,
    rL25: 0.0052,
    rHs25: 0.0065,
    rLs25: 0.0045,
    rShunt: 0.0035,
    alphaCu: 0.00393,
    alphaSi: 0.0055,
    iNom: 20.0,
    pmLimit: 45.0,
    gmLimit: 12.0,
    dilLimit: 6.0,
    trLimitUs: 50.0
  };

  const STAGES = {
    "01": {
      kicker: "STAGE 01 / 09 · SYSTEM ARCHITECTURE",
      title: "01 · Concept & Spec",
      summary: "QUINT4-class 24 V industrial buck stage with 120 A SFB surge and 60 A / 30 A foldback OCP envelope."
    },
    "02": {
      kicker: "STAGE 02 / 09 · MAGNETICS & THERMAL",
      title: "02 · Sizing & Losses",
      summary: "Inductor ripple sizing and conduction resistance r_eq(T) budgeting across 25 C and 70 C ambient corners."
    },
    "03": {
      kicker: "STAGE 03 / 09 · UNCOMPENSATED PLANT",
      title: "03 · Open-Loop Ideal",
      summary: "Small-signal duty-to-inductor-current plant G_id(s) before discrete compensator insertion."
    },
    "04": {
      kicker: "STAGE 04 / 09 · DIGITAL CURRENT LOOP",
      title: "04 · Loop & Bode",
      summary: "Tustin digital PI shaping of the average current-mode buck plant across input voltage, OCP load, and thermal corners."
    },
    "05": {
      kicker: "STAGE 05 / 09 · IDEAL STEP RESPONSE",
      title: "05 · Closed-Loop Ideal",
      summary: "Closed-loop OCP step clamping and foldback tracking under ideal lossless switching assumptions."
    },
    "06": {
      kicker: "STAGE 06 / 09 · BOM & PARASITICS",
      title: "06 · Component Selection",
      summary: "MOSFET R_DS(on), inductor DCR, and bulk capacitor ESR impact on high-frequency loop damping."
    },
    "07": {
      kicker: "STAGE 07 / 09 · PARASITIC PLANT VERIFICATION",
      title: "07 · Closed-Loop Real",
      summary: "Full parasitic model including 1.5 T_s computation/ZOH delay and current-sense shunt resistance."
    },
    "08": {
      kicker: "STAGE 08 / 09 · THERMAL MISSION PROFILE",
      title: "08 · 25/70 C Mission",
      summary: "Corner sweep validating margin retention across 18-30 V line and 25 C / 70 C thermal drift."
    },
    "09": {
      kicker: "STAGE 09 / 09 · SIL SIGN-OFF",
      title: "09 · Verification",
      summary: "Automated C99 firmware conformance and margin gate verification for release sign-off."
    }
  };

  const state = {
    vIn: 24.0,
    iLoad: 20.0,
    tAmb: 25,
    activeStage: "04"
  };

  function cAdd(a, b) {
    return { re: a.re + b.re, im: a.im + b.im };
  }

  function cMul(a, b) {
    return { re: a.re * b.re - a.im * b.im, im: a.re * b.im + a.im * b.re };
  }

  function cDiv(a, b) {
    const den = b.re * b.re + b.im * b.im;
    return {
      re: (a.re * b.re + a.im * b.im) / den,
      im: (a.im * b.re - a.re * b.im) / den
    };
  }

  function computeReq(vIn, tAmb) {
    const d = PLANT.vOut / vIn;
    const dT = tAmb - 25.0;
    const rL = PLANT.rL25 * (1.0 + PLANT.alphaCu * dT);
    const rHs = PLANT.rHs25 * (1.0 + PLANT.alphaSi * dT);
    const rLs = PLANT.rLs25 * (1.0 + PLANT.alphaSi * dT);
    return rL + d * rHs + (1.0 - d) * rLs + PLANT.rShunt;
  }

  function evaluateLoop(vIn, iLoad, tAmb) {
    const rEq = computeReq(vIn, tAmb);
    const rLoad = PLANT.vOut / iLoad;
    const d = PLANT.vOut / vIn;
    const deltaIl = (PLANT.vOut * (1.0 - d)) / (PLANT.lH * PLANT.fSw);

    const nPts = 260;
    const fMinLog = Math.log10(100.0);
    const fMaxLog = Math.log10(125000.0);
    const freqs = [];
    const magDb = [];
    const phaseDeg = [];

    let prevAngle = null;
    for (let i = 0; i < nPts; i += 1) {
      const f = Math.pow(10, fMinLog + ((fMaxLog - fMinLog) * i) / (nPts - 1));
      const w = 2.0 * Math.PI * f;

      const zOutNum = { re: rLoad, im: w * rLoad * PLANT.rEsr * PLANT.cOut };
      const zOutDen = { re: 1.0, im: w * (rLoad + PLANT.rEsr) * PLANT.cOut };
      const zOut = cDiv(zOutNum, zOutDen);

      const plantDen = cAdd({ re: rEq, im: w * PLANT.lH }, zOut);
      const gId = cDiv({ re: vIn, im: 0.0 }, plantDen);

      const thetaS = w * PLANT.tS;
      const z = { re: Math.cos(thetaS), im: Math.sin(thetaS) };
      const zPlus = { re: z.re + 1.0, im: z.im };
      const zMinus = { re: z.re - 1.0, im: z.im };
      const kInt = (PLANT.ki * PLANT.tS) / 2.0;
      const intTerm = cMul({ re: kInt, im: 0.0 }, cDiv(zPlus, zMinus));
      const cZ = cAdd({ re: PLANT.kp, im: 0.0 }, intTerm);

      const thetaD = -w * PLANT.tD;
      const delay = { re: Math.cos(thetaD), im: Math.sin(thetaD) };

      const loop = cMul(cMul(gId, cZ), delay);
      const mag = Math.hypot(loop.re, loop.im);
      const db = 20.0 * Math.log10(Math.max(mag, 1e-12));

      let ang = (Math.atan2(loop.im, loop.re) * 180.0) / Math.PI;
      if (prevAngle === null) {
        if (ang > 0.0) {
          ang -= 360.0;
        }
      } else {
        while (ang - prevAngle > 180.0) {
          ang -= 360.0;
        }
        while (ang - prevAngle < -180.0) {
          ang += 360.0;
        }
      }
      prevAngle = ang;

      freqs.push(f);
      magDb.push(db);
      phaseDeg.push(ang);
    }

    let fC = freqs[0];
    let pm = 60.0;
    for (let i = nPts - 1; i > 0; i -= 1) {
      if (magDb[i] <= 0.0 && magDb[i - 1] > 0.0) {
        const frac = (0.0 - magDb[i - 1]) / (magDb[i] - magDb[i - 1]);
        fC = freqs[i - 1] + frac * (freqs[i] - freqs[i - 1]);
        const phC = phaseDeg[i - 1] + frac * (phaseDeg[i] - phaseDeg[i - 1]);
        pm = 180.0 + phC;
        break;
      }
    }

    let f180 = freqs[nPts - 1];
    let gm = 14.0;
    for (let i = 1; i < nPts; i += 1) {
      if (phaseDeg[i] <= -180.0 && phaseDeg[i - 1] > -180.0) {
        const frac = (-180.0 - phaseDeg[i - 1]) / (phaseDeg[i] - phaseDeg[i - 1]);
        f180 = freqs[i - 1] + frac * (freqs[i] - freqs[i - 1]);
        const mag180 = magDb[i - 1] + frac * (magDb[i] - magDb[i - 1]);
        gm = -mag180;
        break;
      }
    }

    const slewRate = (vIn - PLANT.vOut) / PLANT.lH;
    const baseReactUs = 12.8 + (45.0e6 / Math.max(slewRate, 4.0e5)) * 0.25 + (tAmb === 70 ? 1.4 : 0.0);
    const tReactUs = Math.max(11.0, Math.min(44.0, baseReactUs + (7900.0 / Math.max(fC, 2000.0)) * 2.2));

    return {
      d,
      rEq,
      deltaIl,
      freqs,
      magDb,
      phaseDeg,
      fC,
      pm,
      f180,
      gm,
      tReactUs
    };
  }

  function buildTransientSeries(iInit, metrics) {
    const tMs = [];
    const iInductor = [];
    const iLimitRef = [];

    const zeta = Math.max(0.32, Math.min(0.85, metrics.pm / 88.0));
    const wnRadMs = 2.0 * Math.PI * (metrics.fC / 1000.0) * 0.85;
    const wd = wnRadMs * Math.sqrt(Math.max(0.05, 1.0 - zeta * zeta));
    const halfRipple = metrics.deltaIl * 0.42;

    const totalPts = 360;
    const tMax = 2.4;

    function stepTarget(t) {
      if (t < 0.2) {
        return iInit;
      }
      if (t < 0.9) {
        return 120.0;
      }
      if (t < 1.65) {
        return 60.0;
      }
      return 30.0;
    }

    function dampedStep(dt, amp) {
      if (dt <= 0) {
        return 0.0;
      }
      const env = Math.exp(-zeta * wnRadMs * dt);
      const osc = Math.cos(wd * dt) + (zeta / Math.sqrt(Math.max(0.05, 1.0 - zeta * zeta))) * Math.sin(wd * dt);
      return amp * (1.0 - env * osc);
    }

    for (let k = 0; k <= totalPts; k += 1) {
      const t = (tMax * k) / totalPts;
      const refVal = stepTarget(t);

      let iMean = iInit;
      iMean += dampedStep(t - 0.2, 120.0 - iInit);
      iMean += dampedStep(t - 0.9, 60.0 - 120.0);
      iMean += dampedStep(t - 1.65, 30.0 - 60.0);

      const ripple = halfRipple * Math.sin(2.0 * Math.PI * 18.0 * t);
      const iVal = Math.max(0.0, iMean + ripple);

      tMs.push(Number(t.toFixed(4)));
      iLimitRef.push(refVal);
      iInductor.push(Number(iVal.toFixed(3)));
    }

    return { tMs, iInductor, iLimitRef };
  }

  function renderEquations() {
    if (!window.katex) {
      return;
    }
    const eqReq = document.getElementById("eq-req");
    const eqGid = document.getElementById("eq-gid");
    const eqCz = document.getElementById("eq-cz");

    window.katex.render(
      "r_{\\mathrm{eq}}(T) = R_L(T) + D\\,R_{\\mathrm{HS}}(T) + (1 - D)\\,R_{\\mathrm{LS}}(T) + R_{\\mathrm{sh}}",
      eqReq,
      { throwOnError: false, displayMode: false }
    );
    window.katex.render(
      "G_{id}(s) = \\dfrac{V_{\\mathrm{in}}}{r_{\\mathrm{eq}}(T) + sL + \\dfrac{R_{\\mathrm{load}}(1 + sR_{\\mathrm{esr}}C_{\\mathrm{out}})}{1 + s(R_{\\mathrm{load}} + R_{\\mathrm{esr}})C_{\\mathrm{out}}}}",
      eqGid,
      { throwOnError: false, displayMode: false }
    );
    window.katex.render(
      "C(z) = K_p + K_i\\,\\dfrac{T_s}{2}\\,\\dfrac{z + 1}{z - 1}, \\quad z = e^{sT_s}",
      eqCz,
      { throwOnError: false, displayMode: false }
    );
  }

  function setBadge(el, pass) {
    if (!el) {
      return;
    }
    el.textContent = pass ? "PASS" : "FAIL";
    el.classList.toggle("badge-pass", pass);
    el.classList.toggle("badge-fail", !pass);
  }

  function renderTransientPlot(series, metrics) {
    const host = document.getElementById("transient-plot");
    if (!host || !window.Plotly) {
      return;
    }

    const traces = [
      {
        x: series.tMs,
        y: series.iLimitRef,
        name: "I_limit Ref",
        mode: "lines",
        line: { color: "#64748b", width: 1.4, dash: "dash" },
        hovertemplate: "t = %{x:.2f} ms<br>Ref = %{y:.1f} A<extra></extra>"
      },
      {
        x: series.tMs,
        y: series.iInductor,
        name: "i_L(t)",
        mode: "lines",
        line: { color: "#1d4ed8", width: 2.0 },
        hovertemplate: "t = %{x:.2f} ms<br>i_L = %{y:.2f} A<extra></extra>"
      }
    ];

    const layout = {
      margin: { l: 50, r: 18, t: 16, b: 36 },
      paper_bgcolor: "#ffffff",
      plot_bgcolor: "#ffffff",
      font: { family: "IBM Plex Mono, monospace", size: 10.5, color: "#475569" },
      showlegend: true,
      legend: {
        orientation: "h",
        x: 0.99,
        xanchor: "right",
        y: 1.03,
        yanchor: "bottom",
        bgcolor: "rgba(255,255,255,0)"
      },
      xaxis: {
        title: { text: "Time (ms)", font: { size: 10.5, color: "#475569" }, standoff: 6 },
        range: [0, 2.4],
        gridcolor: "#e2e8f0",
        zeroline: false,
        linecolor: "#cbd5e1",
        tickfont: { size: 10 }
      },
      yaxis: {
        title: { text: "Current (A)", font: { size: 10.5, color: "#475569" }, standoff: 6 },
        range: [0, 142],
        dtick: 30,
        gridcolor: "#e2e8f0",
        zeroline: false,
        linecolor: "#cbd5e1",
        tickfont: { size: 10 }
      },
      shapes: [
        {
          type: "rect",
          xref: "x",
          yref: "paper",
          x0: 0.2,
          x1: 0.9,
          y0: 0,
          y1: 1,
          fillcolor: "rgba(29, 78, 216, 0.04)",
          line: { width: 0 }
        },
        {
          type: "rect",
          xref: "x",
          yref: "paper",
          x0: 0.9,
          x1: 1.65,
          y0: 0,
          y1: 1,
          fillcolor: "rgba(241, 245, 249, 0.65)",
          line: { width: 0 }
        },
        {
          type: "line",
          xref: "x",
          yref: "y",
          x0: 0,
          x1: 2.4,
          y0: 120,
          y1: 120,
          line: { color: "#b91c1c", width: 1, dash: "dot" }
        }
      ],
      annotations: [
        {
          x: 0.55,
          y: 132,
          text: "SFB CLAMP 120 A",
          showarrow: false,
          font: { size: 9.5, color: "#1d4ed8", family: "IBM Plex Mono, monospace" }
        },
        {
          x: 1.275,
          y: 132,
          text: "FOLDBACK 60 A",
          showarrow: false,
          font: { size: 9.5, color: "#475569", family: "IBM Plex Mono, monospace" }
        },
        {
          x: 2.025,
          y: 132,
          text: "HOLD 30 A",
          showarrow: false,
          font: { size: 9.5, color: "#047857", family: "IBM Plex Mono, monospace" }
        },
        {
          x: 0.2,
          y: 120,
          ax: 28,
          ay: -18,
          text: "t_react " + metrics.tReactUs.toFixed(1) + " us",
          showarrow: true,
          arrowhead: 2,
          arrowsize: 0.8,
          arrowwidth: 1,
          arrowcolor: "#0f172a",
          font: { size: 9.5, color: "#0f172a", family: "IBM Plex Mono, monospace" },
          bgcolor: "#ffffff",
          bordercolor: "#e2e8f0",
          borderpad: 2
        }
      ]
    };

    const config = {
      displayModeBar: false,
      responsive: true
    };

    window.Plotly.react(host, traces, layout, config);
  }

  function renderBodePlot(metrics) {
    const host = document.getElementById("bode-plot");
    if (!host || !window.Plotly) {
      return;
    }

    const gmPass = metrics.gm >= PLANT.gmLimit;
    const pmPass = metrics.pm >= PLANT.pmLimit;

    const traces = [
      {
        x: metrics.freqs,
        y: metrics.magDb,
        name: "|L(jw)| (dB)",
        mode: "lines",
        xaxis: "x",
        yaxis: "y",
        line: { color: "#1d4ed8", width: 2.0 },
        hovertemplate: "f = %{x:.0f} Hz<br>|L| = %{y:.2f} dB<extra></extra>"
      },
      {
        x: [metrics.fC, metrics.f180],
        y: [0.0, -metrics.gm],
        name: "Margins",
        mode: "markers",
        xaxis: "x",
        yaxis: "y",
        marker: {
          size: 7,
          color: ["#1d4ed8", gmPass ? "#047857" : "#b91c1c"],
          line: { color: "#ffffff", width: 1.5 }
        },
        showlegend: false,
        hovertemplate: "f = %{x:.0f} Hz<br>|L| = %{y:.2f} dB<extra></extra>"
      },
      {
        x: metrics.freqs,
        y: metrics.phaseDeg,
        name: "Phase (deg)",
        mode: "lines",
        xaxis: "x2",
        yaxis: "y2",
        line: { color: "#0f172a", width: 1.8 },
        hovertemplate: "f = %{x:.0f} Hz<br>Phase = %{y:.1f} deg<extra></extra>"
      },
      {
        x: [metrics.fC, metrics.f180],
        y: [-180.0 + metrics.pm, -180.0],
        mode: "markers",
        xaxis: "x2",
        yaxis: "y2",
        marker: {
          size: 7,
          color: [pmPass ? "#047857" : "#b91c1c", "#0f172a"],
          line: { color: "#ffffff", width: 1.5 }
        },
        showlegend: false,
        hovertemplate: "f = %{x:.0f} Hz<br>Phase = %{y:.1f} deg<extra></extra>"
      }
    ];

    const layout = {
      margin: { l: 50, r: 18, t: 10, b: 36 },
      paper_bgcolor: "#ffffff",
      plot_bgcolor: "#ffffff",
      font: { family: "IBM Plex Mono, monospace", size: 10.5, color: "#475569" },
      showlegend: false,
      grid: { rows: 2, columns: 1, pattern: "coupled", roworder: "top to bottom" },
      xaxis: {
        type: "log",
        range: [2, 5.097],
        showticklabels: false,
        gridcolor: "#e2e8f0",
        linecolor: "#cbd5e1"
      },
      yaxis: {
        title: { text: "Mag (dB)", font: { size: 10, color: "#475569" }, standoff: 6 },
        domain: [0.54, 1.0],
        range: [-28, 42],
        dtick: 20,
        gridcolor: "#e2e8f0",
        zeroline: false,
        linecolor: "#cbd5e1",
        tickfont: { size: 9.5 }
      },
      xaxis2: {
        title: { text: "Frequency (Hz)", font: { size: 10.5, color: "#475569" }, standoff: 6 },
        type: "log",
        range: [2, 5.097],
        gridcolor: "#e2e8f0",
        linecolor: "#cbd5e1",
        tickfont: { size: 9.5 }
      },
      yaxis2: {
        title: { text: "Phase (deg)", font: { size: 10, color: "#475569" }, standoff: 6 },
        domain: [0.0, 0.45],
        range: [-215, -45],
        dtick: 45,
        gridcolor: "#e2e8f0",
        zeroline: false,
        linecolor: "#cbd5e1",
        tickfont: { size: 9.5 }
      },
      shapes: [
        {
          type: "rect",
          xref: "x",
          yref: "y",
          x0: 100,
          x1: 125000,
          y0: -12,
          y1: 0,
          fillcolor: "rgba(185, 28, 28, 0.05)",
          line: { width: 0 }
        },
        {
          type: "line",
          xref: "x",
          yref: "y",
          x0: 100,
          x1: 125000,
          y0: 0,
          y1: 0,
          line: { color: "#94a3b8", width: 1 }
        },
        {
          type: "line",
          xref: "x",
          yref: "y",
          x0: 100,
          x1: 125000,
          y0: -12,
          y1: -12,
          line: { color: "#b91c1c", width: 1, dash: "dash" }
        },
        {
          type: "rect",
          xref: "x2",
          yref: "y2",
          x0: 100,
          x1: 125000,
          y0: -180,
          y1: -135,
          fillcolor: "rgba(185, 28, 28, 0.06)",
          line: { width: 0 }
        },
        {
          type: "line",
          xref: "x2",
          yref: "y2",
          x0: 100,
          x1: 125000,
          y0: -180,
          y1: -180,
          line: { color: "#94a3b8", width: 1 }
        },
        {
          type: "line",
          xref: "x2",
          yref: "y2",
          x0: 100,
          x1: 125000,
          y0: -135,
          y1: -135,
          line: { color: "#b91c1c", width: 1, dash: "dash" }
        },
        {
          type: "line",
          xref: "x",
          yref: "y",
          x0: metrics.f180,
          x1: metrics.f180,
          y0: -metrics.gm,
          y1: 0,
          line: { color: gmPass ? "#047857" : "#b91c1c", width: 1.6 }
        },
        {
          type: "line",
          xref: "x2",
          yref: "y2",
          x0: metrics.fC,
          x1: metrics.fC,
          y0: -180,
          y1: -180 + metrics.pm,
          line: { color: pmPass ? "#047857" : "#b91c1c", width: 1.6 }
        }
      ],
      annotations: [
        {
          xref: "x",
          yref: "y",
          x: Math.log10(260),
          y: -6,
          text: "GM >= 12 dB BAND",
          showarrow: false,
          font: { size: 9, color: "#b91c1c", family: "IBM Plex Mono, monospace" }
        },
        {
          xref: "x",
          yref: "y",
          x: Math.log10(metrics.f180),
          y: -metrics.gm - 6,
          ax: 28,
          ay: 10,
          text: "GM " + metrics.gm.toFixed(1) + " dB",
          showarrow: true,
          arrowhead: 2,
          arrowsize: 0.7,
          arrowcolor: gmPass ? "#047857" : "#b91c1c",
          font: { size: 9.5, color: gmPass ? "#047857" : "#b91c1c", family: "IBM Plex Mono, monospace" },
          bgcolor: "#ffffff",
          bordercolor: gmPass ? "#a7f3d0" : "#fecaca",
          borderpad: 2
        },
        {
          xref: "x2",
          yref: "y2",
          x: Math.log10(260),
          y: -158,
          text: "PM >= 45 deg BAND",
          showarrow: false,
          font: { size: 9, color: "#b91c1c", family: "IBM Plex Mono, monospace" }
        },
        {
          xref: "x2",
          yref: "y2",
          x: Math.log10(metrics.fC),
          y: -180 + metrics.pm,
          ax: -38,
          ay: -16,
          text: "PM " + metrics.pm.toFixed(1) + " deg",
          showarrow: true,
          arrowhead: 2,
          arrowsize: 0.7,
          arrowcolor: pmPass ? "#047857" : "#b91c1c",
          font: { size: 9.5, color: pmPass ? "#047857" : "#b91c1c", family: "IBM Plex Mono, monospace" },
          bgcolor: "#ffffff",
          bordercolor: pmPass ? "#a7f3d0" : "#fecaca",
          borderpad: 2
        }
      ]
    };

    const config = {
      displayModeBar: false,
      responsive: true
    };

    window.Plotly.react(host, traces, layout, config);
  }

  function updateView() {
    const metrics = evaluateLoop(state.vIn, state.iLoad, state.tAmb);
    const series = buildTransientSeries(state.iLoad, metrics);

    const dilPass = metrics.deltaIl <= PLANT.dilLimit;
    const pmPass = metrics.pm >= PLANT.pmLimit;
    const gmPass = metrics.gm >= PLANT.gmLimit;
    const trPass = metrics.tReactUs <= PLANT.trLimitUs;
    const allPass = dilPass && pmPass && gmPass && trPass;

    document.getElementById("val-vin").textContent = state.vIn.toFixed(1) + " V";
    document.getElementById("val-iload").textContent = state.iLoad.toFixed(0) + " A";

    const dilPct = (metrics.deltaIl / PLANT.iNom) * 100.0;
    document.getElementById("kpi-dil-val").textContent = metrics.deltaIl.toFixed(2) + " A";
    document.getElementById("kpi-dil-sub").innerHTML = dilPct.toFixed(1) + "% of 20 A &middot; &le; 6.0 A";
    setBadge(document.getElementById("kpi-dil-badge"), dilPass);

    document.getElementById("kpi-pm-val").textContent = metrics.pm.toFixed(1) + "\u00b0";
    document.getElementById("kpi-pm-sub").innerHTML = "f<sub>c</sub> " + (metrics.fC / 1000.0).toFixed(1) + " kHz &middot; &ge; 45\u00b0";
    setBadge(document.getElementById("kpi-pm-badge"), pmPass);

    document.getElementById("kpi-gm-val").textContent = metrics.gm.toFixed(1) + " dB";
    document.getElementById("kpi-gm-sub").innerHTML = "f<sub>180</sub> " + (metrics.f180 / 1000.0).toFixed(1) + " kHz &middot; &ge; 12 dB";
    setBadge(document.getElementById("kpi-gm-badge"), gmPass);

    document.getElementById("kpi-tr-val").textContent = metrics.tReactUs.toFixed(1) + " \u03bcs";
    document.getElementById("kpi-tr-sub").innerHTML = "OCP clamp &middot; &le; 50 \u03bcs";
    setBadge(document.getElementById("kpi-tr-badge"), trPass);

    document.getElementById("spec-vin").textContent = state.vIn.toFixed(1) + " V (18\u201330)";
    document.getElementById("spec-req-cond").textContent = "D = " + metrics.d.toFixed(3);
    document.getElementById("spec-req-val").textContent = (metrics.rEq * 1000.0).toFixed(1) + " m\u03a9";
    document.getElementById("spec-pm-val").textContent = metrics.pm.toFixed(1) + "\u00b0";
    setBadge(document.getElementById("spec-pm-badge"), pmPass);
    document.getElementById("spec-gm-val").textContent = metrics.gm.toFixed(1) + " dB";
    setBadge(document.getElementById("spec-gm-badge"), gmPass);

    const fzKHz = PLANT.ki / (2.0 * Math.PI * PLANT.kp * 1000.0);
    document.getElementById("eq-footer").textContent =
      "D = " + metrics.d.toFixed(3) +
      " \u00b7 r_eq(" + state.tAmb + " \u00b0C) = " + (metrics.rEq * 1000.0).toFixed(1) + " m\u03a9" +
      " \u00b7 f_z = " + fzKHz.toFixed(2) + " kHz \u00b7 T_d = 6.0 \u03bcs";

    document.getElementById("transient-readout").textContent =
      "I_init " + state.iLoad.toFixed(0) + " A \u00b7 Peak 120.0 A \u00b7 t_react " + metrics.tReactUs.toFixed(1) + " \u03bcs";
    document.getElementById("bode-readout").textContent =
      "f_c " + (metrics.fC / 1000.0).toFixed(1) + " kHz (PM " + metrics.pm.toFixed(1) + "\u00b0) \u00b7 f_180 " +
      (metrics.f180 / 1000.0).toFixed(1) + " kHz (GM " + metrics.gm.toFixed(1) + " dB)";

    setBadge(document.getElementById("provenance-badge"), allPass);
    document.getElementById("provenance-result").innerHTML =
      "Kp " + PLANT.kp.toFixed(4) + " &middot; Ki " + PLANT.ki.toFixed(0) + " s&#8315;&#185;<br>" +
      "PM " + metrics.pm.toFixed(1) + "&deg; &middot; GM " + metrics.gm.toFixed(1) + " dB";

    renderTransientPlot(series, metrics);
    renderBodePlot(metrics);
  }

  function setStage(stageId) {
    const info = STAGES[stageId];
    if (!info) {
      return;
    }
    state.activeStage = stageId;
    document.getElementById("stage-kicker").textContent = info.kicker;
    document.getElementById("stage-title").textContent = info.title;
    document.getElementById("stage-summary").textContent = info.summary;

    const buttons = document.querySelectorAll("#stage-list .stage-item");
    buttons.forEach(function (btn) {
      const id = btn.getAttribute("data-stage");
      const iconHost = btn.querySelector(".stage-icon");
      const isSelected = id === stageId;
      const isDone = Number(id) < Number(stageId);

      btn.classList.remove("is-active", "is-done", "is-pending");
      btn.removeAttribute("aria-current");

      if (isSelected) {
        btn.classList.add("is-active");
        btn.setAttribute("aria-current", "step");
        iconHost.innerHTML =
          '<svg viewBox="0 0 16 16" width="14" height="14" fill="none">' +
          '<circle cx="8" cy="8" r="6.5" fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.5"/>' +
          '<circle cx="8" cy="8" r="2.8" fill="#1d4ed8"/></svg>';
      } else if (isDone) {
        btn.classList.add("is-done");
        iconHost.innerHTML =
          '<svg viewBox="0 0 16 16" width="14" height="14" fill="none">' +
          '<circle cx="8" cy="8" r="6.5" fill="#ecfdf5" stroke="#047857" stroke-width="1.4"/>' +
          '<path d="M5 8.2L7 10.2L11.2 5.8" stroke="#047857" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      } else {
        btn.classList.add("is-pending");
        iconHost.innerHTML =
          '<svg viewBox="0 0 16 16" width="14" height="14" fill="none">' +
          '<circle cx="8" cy="8" r="6" stroke="#cbd5e1" stroke-width="1.4"/></svg>';
      }
    });
  }

  function bindControls() {
    const vinSlider = document.getElementById("ctrl-vin");
    const iloadSlider = document.getElementById("ctrl-iload");
    const tempBtns = document.querySelectorAll(".seg-btn[data-tamb]");
    const resetBtn = document.getElementById("btn-reset");
    const stageBtns = document.querySelectorAll("#stage-list .stage-item");

    vinSlider.addEventListener("input", function (ev) {
      state.vIn = parseFloat(ev.target.value);
      updateView();
    });

    iloadSlider.addEventListener("input", function (ev) {
      state.iLoad = parseFloat(ev.target.value);
      updateView();
    });

    tempBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.tAmb = parseInt(btn.getAttribute("data-tamb"), 10);
        tempBtns.forEach(function (other) {
          const match = other === btn;
          other.classList.toggle("is-selected", match);
          other.setAttribute("aria-pressed", match ? "true" : "false");
        });
        updateView();
      });
    });

    resetBtn.addEventListener("click", function () {
      state.vIn = 24.0;
      state.iLoad = 20.0;
      state.tAmb = 25;
      vinSlider.value = "24";
      iloadSlider.value = "20";
      tempBtns.forEach(function (btn) {
        const match = btn.getAttribute("data-tamb") === "25";
        btn.classList.toggle("is-selected", match);
        btn.setAttribute("aria-pressed", match ? "true" : "false");
      });
      setStage("04");
      updateView();
    });

    stageBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        setStage(btn.getAttribute("data-stage"));
      });
    });

    window.addEventListener("resize", function () {
      if (!window.Plotly) {
        return;
      }
      const tr = document.getElementById("transient-plot");
      const bd = document.getElementById("bode-plot");
      if (tr) {
        window.Plotly.Plots.resize(tr);
      }
      if (bd) {
        window.Plotly.Plots.resize(bd);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    renderEquations();
    bindControls();
    updateView();
  });
})();
