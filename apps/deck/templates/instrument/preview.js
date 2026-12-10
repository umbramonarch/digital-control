(function () {
  const STATE = {
    vin: 24.0,
    iload: 20,
    tamb: 25,
    running: true,
    channels: [true, true, true, true],
    mathExpanded: true
  };

  const PLANT = {
    voutNom: 12.0,
    L: 22e-6,
    C: 470e-6,
    rEsr: 0.012,
    fs: 20000,
    kp: 0.0068,
    ki: 60.0,
    delayCycles: 0.5
  };

  const els = {
    vinSlider: document.getElementById("vin-slider"),
    iloadSlider: document.getElementById("iload-slider"),
    vinReadout: document.getElementById("vin-readout"),
    iloadReadout: document.getElementById("iload-readout"),
    tambReadout: document.getElementById("tamb-readout"),
    cornerBadge: document.getElementById("corner-badge"),
    acqToggle: document.getElementById("acq-toggle"),
    acqLabel: document.getElementById("acq-label"),
    mathBar: document.getElementById("math-bar"),
    mathToggle: document.getElementById("math-toggle"),
    mathCornerSummary: document.getElementById("math-corner-summary"),
    katexReq: document.getElementById("katex-req"),
    katexGid: document.getElementById("katex-gid"),
    katexCz: document.getElementById("katex-cz"),
    transientMeta: document.getElementById("transient-meta"),
    bodeMeta: document.getElementById("bode-meta"),
    scopeTransient: document.getElementById("scope-transient"),
    scopeBode: document.getElementById("scope-bode"),
    valIlpk: document.getElementById("val-ilpk"),
    valVout: document.getElementById("val-vout"),
    valTreact: document.getElementById("val-treact"),
    valPm: document.getElementById("val-pm"),
    valGm: document.getElementById("val-gm"),
    ledIlpk: document.getElementById("led-ilpk"),
    ledVout: document.getElementById("led-vout"),
    ledTreact: document.getElementById("led-treact"),
    ledPm: document.getElementById("led-pm"),
    ledGm: document.getElementById("led-gm")
  };

  function computeReq(tamb) {
    return 0.018 * (1 + 0.0038 * (tamb - 25));
  }

  function complexMul(ar, ai, br, bi) {
    return [ar * br - ai * bi, ar * bi + ai * br];
  }

  function complexDiv(ar, ai, br, bi) {
    const den = br * br + bi * bi;
    return [(ar * br + ai * bi) / den, (ai * br - ar * bi) / den];
  }

  function evalOpenLoop(freqHz, vin, iload, req) {
    const w = 2 * Math.PI * freqHz;
    const rLoad = PLANT.voutNom / Math.max(iload, 5);
    const nr = vin / rLoad;
    const ni = vin * w * PLANT.C;
    const dr = 1 + req / rLoad - w * w * PLANT.L * PLANT.C;
    const di = w * (PLANT.L / rLoad + PLANT.C * (req + PLANT.rEsr));
    const gid = complexDiv(nr, ni, dr, di);

    const ts = 1 / PLANT.fs;
    const th = w * ts;
    const zmr = 1 - Math.cos(th);
    const zmi = Math.sin(th);
    const integ = complexDiv(PLANT.ki * ts, 0, zmr, zmi);
    const cz = [PLANT.kp + integ[0], integ[1]];

    const loopNoDel = complexMul(gid[0], gid[1], cz[0], cz[1]);
    const phiDel = -w * PLANT.delayCycles * ts;
    const del = [Math.cos(phiDel), Math.sin(phiDel)];
    return complexMul(loopNoDel[0], loopNoDel[1], del[0], del[1]);
  }

  function computeBode(vin, iload, tamb) {
    const req = computeReq(tamb);
    const nPts = 180;
    const fMin = 100;
    const fMax = 50000;
    const freqs = [];
    const magDb = [];
    const phaseDeg = [];

    let prevWrapped = null;
    let accumOffset = 0;

    for (let i = 0; i < nPts; i += 1) {
      const f = fMin * Math.pow(fMax / fMin, i / (nPts - 1));
      const lVal = evalOpenLoop(f, vin, iload, req);
      const mag = Math.hypot(lVal[0], lVal[1]);
      const db = 20 * Math.log10(Math.max(mag, 1e-9));
      let ang = (Math.atan2(lVal[1], lVal[0]) * 180) / Math.PI;

      if (prevWrapped === null) {
        if (ang > 0) {
          ang -= 360;
        }
      } else {
        const diff = ang - prevWrapped;
        if (diff > 180) {
          accumOffset -= 360;
        } else if (diff < -180) {
          accumOffset += 360;
        }
      }
      prevWrapped = ang;
      freqs.push(f);
      magDb.push(db);
      phaseDeg.push(ang + accumOffset);
    }

    let fc = freqs[0];
    let pm = 60.0;
    for (let i = 1; i < nPts; i += 1) {
      if (magDb[i - 1] >= 0 && magDb[i] < 0) {
        const frac = (0 - magDb[i - 1]) / (magDb[i] - magDb[i - 1]);
        fc = freqs[i - 1] + frac * (freqs[i] - freqs[i - 1]);
        const phAtFc = phaseDeg[i - 1] + frac * (phaseDeg[i] - phaseDeg[i - 1]);
        pm = 180 + phAtFc;
      }
    }

    let f180 = freqs[nPts - 1];
    let gm = 18.0;
    for (let i = 1; i < nPts; i += 1) {
      if (phaseDeg[i - 1] >= -180 && phaseDeg[i] < -180) {
        const frac = (-180 - phaseDeg[i - 1]) / (phaseDeg[i] - phaseDeg[i - 1]);
        f180 = freqs[i - 1] + frac * (freqs[i] - freqs[i - 1]);
        const dbAt180 = magDb[i - 1] + frac * (magDb[i] - magDb[i - 1]);
        gm = -dbAt180;
        break;
      }
    }

    return { freqs, magDb, phaseDeg, fc, pm, f180, gm, req };
  }

  function computeTransient(vin, iload, tamb, pm, req) {
    const dtMs = 0.1;
    const totalMs = 45.0;
    const nPts = Math.round(totalMs / dtMs) + 1;
    const tMs = [];
    const iL = [];
    const vOut = [];
    const iRef = [];
    const duty = [];

    const preCurrent = Math.min(iload, 120);
    const thermalDrop = (tamb - 25) * 0.0018;
    const vPre = iload <= 20
      ? PLANT.voutNom - thermalDrop * 2.5 - (req - 0.018) * iload
      : Math.max(9.8, PLANT.voutNom - 0.024 * (iload - 20) - thermalDrop * 3);

    const damping = Math.max(0.28, Math.min(0.85, pm / 88));
    const wn = 2 * Math.PI * 1.65;
    const wd = wn * Math.sqrt(Math.max(0.05, 1 - damping * damping));
    const vinScale = vin / 24.0;

    let ilPk = 0;

    for (let i = 0; i < nPts; i += 1) {
      const t = i * dtMs;
      tMs.push(t);

      let ref = preCurrent;
      let vTarget = vPre;

      if (t >= 5.0 && t < 20.0) {
        ref = 120;
        vTarget = 10.25 + (vin - 24) * 0.04 - (req - 0.018) * 28;
      } else if (t >= 20.0 && t < 32.0) {
        ref = 60;
        vTarget = 11.15 + (vin - 24) * 0.025 - (req - 0.018) * 14;
      } else if (t >= 32.0) {
        ref = 30;
        vTarget = 11.68 + (vin - 24) * 0.015 - (req - 0.018) * 7;
      }

      let iVal = preCurrent;
      let vVal = vPre;

      if (t >= 5.0 && t < 20.0) {
        const dt = t - 5.0;
        const step = 120 - preCurrent;
        const env = Math.exp(-damping * wn * dt * (0.9 + 0.25 * vinScale));
        const ring = Math.cos(wd * dt) + (damping / Math.sqrt(1 - damping * damping)) * Math.sin(wd * dt);
        iVal = 120 - step * env * ring + (vin - 24) * 0.35 * Math.sin(wd * dt) * env;
        vVal = vTarget + (vPre - vTarget) * Math.exp(-dt / 1.4) - 0.55 * Math.exp(-dt / 0.8) * Math.sin(2.4 * dt);
      } else if (t >= 20.0 && t < 32.0) {
        const dt = t - 20.0;
        const env = Math.exp(-damping * wn * dt * 1.15);
        iVal = 60 + 60 * env * (Math.cos(wd * dt) + 0.35 * Math.sin(wd * dt));
        vVal = vTarget + (10.25 - vTarget) * Math.exp(-dt / 1.6);
      } else if (t >= 32.0) {
        const dt = t - 32.0;
        const env = Math.exp(-damping * wn * dt * 1.15);
        iVal = 30 + 30 * env * (Math.cos(wd * dt) + 0.3 * Math.sin(wd * dt));
        vVal = vTarget + (11.15 - vTarget) * Math.exp(-dt / 1.6);
      }

      const ripple = 1.15 * Math.sin(t * 21.7) * (iVal / 120);
      const iSample = Math.max(0, iVal + ripple);
      if (iSample > ilPk) {
        ilPk = iSample;
      }

      const dPct = Math.min(96.0, Math.max(12.0, ((vVal + iSample * req) / vin) * 100));

      iL.push(iSample);
      vOut.push(vVal);
      iRef.push(ref);
      duty.push(dPct);
    }

    const tReactUs = 19.5 + (30 - vin) * 0.85 + (tamb - 25) * 0.14 + (iload > 90 ? 5.5 : 0);

    return { tMs, iL, vOut, iRef, duty, ilPk, vSteady: vPre, tReactUs };
  }

  function setLedState(el, pass) {
    el.classList.toggle("is-pass", pass);
    el.classList.toggle("is-fail", !pass);
    const txt = el.querySelector(".led-text");
    if (txt) {
      txt.textContent = pass ? "PASS" : "FAIL";
    }
  }

  function renderMath(req, vin, iload, tamb) {
    const reqMOhm = (req * 1000).toFixed(1);
    const rLoad = (PLANT.voutNom / Math.max(iload, 5)).toFixed(2);
    const texReq = `r_{\\mathrm{eq}}(${tamb}^{\\circ}\\mathrm{C}) = ${reqMOhm}\\,\\mathrm{m}\\Omega`;
    const texGid = `G_{id}(s) = \\frac{${vin.toFixed(1)}\\,(s C + ${rLoad}^{-1})}{L C s^2 + (L/${rLoad} + C r_{\\mathrm{eq}})s + 1}`;
    const texCz = `C(z) = ${PLANT.kp.toFixed(4)} + \\frac{${(PLANT.ki / PLANT.fs).toFixed(5)}}{1 - z^{-1}}`;

    if (window.katex) {
      window.katex.render(texReq, els.katexReq, { throwOnError: false });
      window.katex.render(texGid, els.katexGid, { throwOnError: false });
      window.katex.render(texCz, els.katexCz, { throwOnError: false });
    }

    els.mathCornerSummary.textContent =
      `T_amb = ${tamb} °C | r_eq = ${reqMOhm} mOhm | R_load = ${rLoad} Ohm | f_s = 20 kHz`;
  }

  function renderTransientScope(tr) {
    const traces = [
      {
        x: tr.tMs,
        y: tr.iL,
        name: "CH1 i_L (A)",
        type: "scatter",
        mode: "lines",
        line: { color: "#facc15", width: 2.1 },
        visible: STATE.channels[0] ? true : "legendonly"
      },
      {
        x: tr.tMs,
        y: tr.vOut,
        name: "CH2 V_out (V)",
        type: "scatter",
        mode: "lines",
        yaxis: "y2",
        line: { color: "#38bdf8", width: 1.9 },
        visible: STATE.channels[1] ? true : "legendonly"
      },
      {
        x: tr.tMs,
        y: tr.iRef,
        name: "CH3 I_ref (A)",
        type: "scatter",
        mode: "lines",
        line: { color: "#f472b6", width: 1.5, dash: "dot", shape: "hv" },
        visible: STATE.channels[2] ? true : "legendonly"
      },
      {
        x: tr.tMs,
        y: tr.duty,
        name: "CH4 Duty (%)",
        type: "scatter",
        mode: "lines",
        yaxis: "y3",
        line: { color: "#4ade80", width: 1.4, dash: "dash" },
        visible: STATE.channels[3] ? true : "legendonly"
      }
    ];

    const layout = {
      paper_bgcolor: "#11161d",
      plot_bgcolor: "#0b0f14",
      margin: { l: 50, r: 50, t: 16, b: 32 },
      showlegend: false,
      hovermode: "x unified",
      font: { family: "IBM Plex Mono, monospace", size: 10.5, color: "#8b949e" },
      xaxis: {
        title: { text: "Time (ms)", font: { size: 10, color: "#8b949e" }, standoff: 4 },
        range: [0, 45],
        dtick: 5,
        gridcolor: "#1e2733",
        zerolinecolor: "#26303d",
        linecolor: "#26303d",
        tickfont: { size: 10 }
      },
      yaxis: {
        title: { text: "Current (A)", font: { size: 10, color: "#facc15" }, standoff: 4 },
        range: [0, 150],
        dtick: 25,
        gridcolor: "#1e2733",
        zerolinecolor: "#26303d",
        linecolor: "#26303d",
        tickfont: { size: 10, color: "#facc15" }
      },
      yaxis2: {
        title: { text: "V_out (V)", font: { size: 10, color: "#38bdf8" }, standoff: 4 },
        overlaying: "y",
        side: "right",
        range: [0, 16],
        dtick: 4,
        showgrid: false,
        linecolor: "#26303d",
        tickfont: { size: 10, color: "#38bdf8" }
      },
      yaxis3: {
        overlaying: "y",
        range: [0, 120],
        visible: false
      },
      shapes: [
        { type: "line", x0: 5, x1: 5, y0: 0, y1: 150, line: { color: "#364457", width: 1, dash: "dash" } },
        { type: "line", x0: 20, x1: 20, y0: 0, y1: 150, line: { color: "#364457", width: 1, dash: "dash" } },
        { type: "line", x0: 32, x1: 32, y0: 0, y1: 150, line: { color: "#364457", width: 1, dash: "dash" } }
      ],
      annotations: [
        { x: 12.5, y: 142, text: "SFB 120 A (15 ms)", showarrow: false, font: { size: 10, color: "#f472b6" } },
        { x: 26.0, y: 142, text: "BOOST 60 A", showarrow: false, font: { size: 10, color: "#f472b6" } },
        { x: 38.5, y: 142, text: "FOLD 30 A", showarrow: false, font: { size: 10, color: "#f472b6" } }
      ]
    };

    const config = {
      responsive: true,
      displayModeBar: false
    };

    Plotly.react(els.scopeTransient, traces, layout, config);
  }

  function renderBodeScope(bode) {
    const fLimits = [100, 50000];
    const traces = [
      {
        x: bode.freqs,
        y: bode.magDb,
        name: "Mag |L(jf)| (dB)",
        type: "scatter",
        mode: "lines",
        line: { color: "#38bdf8", width: 2.1 }
      },
      {
        x: bode.freqs,
        y: bode.phaseDeg,
        name: "Phase (deg)",
        type: "scatter",
        mode: "lines",
        yaxis: "y2",
        line: { color: "#f472b6", width: 1.9 }
      },
      {
        x: fLimits,
        y: [-12, -12],
        name: "GM Limit (-12 dB)",
        type: "scatter",
        mode: "lines",
        line: { color: "#4ade80", width: 1.2, dash: "dash" }
      },
      {
        x: fLimits,
        y: [-135, -135],
        name: "PM Limit (-135 deg)",
        type: "scatter",
        mode: "lines",
        yaxis: "y2",
        line: { color: "#4ade80", width: 1.2, dash: "dot" }
      },
      {
        x: [bode.fc, bode.f180],
        y: [0, -bode.gm],
        name: "Margins",
        type: "scatter",
        mode: "markers",
        marker: { color: ["#facc15", "#4ade80"], size: 7, symbol: "diamond" }
      }
    ];

    const layout = {
      paper_bgcolor: "#11161d",
      plot_bgcolor: "#0b0f14",
      margin: { l: 50, r: 50, t: 14, b: 32 },
      showlegend: false,
      hovermode: "x unified",
      font: { family: "IBM Plex Mono, monospace", size: 10.5, color: "#8b949e" },
      xaxis: {
        title: { text: "Frequency (Hz)", font: { size: 10, color: "#8b949e" }, standoff: 4 },
        type: "log",
        range: [Math.log10(100), Math.log10(50000)],
        gridcolor: "#1e2733",
        linecolor: "#26303d",
        tickfont: { size: 10 }
      },
      yaxis: {
        title: { text: "Mag (dB)", font: { size: 10, color: "#38bdf8" }, standoff: 4 },
        range: [-35, 30],
        dtick: 10,
        gridcolor: "#1e2733",
        zerolinecolor: "#364457",
        linecolor: "#26303d",
        tickfont: { size: 10, color: "#38bdf8" }
      },
      yaxis2: {
        title: { text: "Phase (deg)", font: { size: 10, color: "#f472b6" }, standoff: 4 },
        overlaying: "y",
        side: "right",
        range: [-225, 0],
        dtick: 45,
        showgrid: false,
        linecolor: "#26303d",
        tickfont: { size: 10, color: "#f472b6" }
      },
      shapes: [
        { type: "line", x0: bode.fc, x1: bode.fc, y0: -35, y1: 30, line: { color: "#facc15", width: 1, dash: "dot" } },
        { type: "line", x0: 100, x1: 50000, y0: 0, y1: 0, line: { color: "#364457", width: 1 } }
      ],
      annotations: [
        {
          x: Math.log10(bode.fc),
          y: 23,
          text: `fc ${(bode.fc / 1000).toFixed(2)} kHz`,
          showarrow: false,
          font: { size: 10, color: "#facc15" }
        },
        {
          x: Math.log10(14000),
          y: -9.5,
          text: "-12 dB GM LIMIT",
          showarrow: false,
          font: { size: 9.5, color: "#4ade80" }
        }
      ]
    };

    const config = {
      responsive: true,
      displayModeBar: false
    };

    Plotly.react(els.scopeBode, traces, layout, config);
  }

  function updateInstrument() {
    if (!STATE.running) {
      return;
    }

    const { vin, iload, tamb } = STATE;
    els.vinReadout.textContent = `${vin.toFixed(1)} V`;
    els.iloadReadout.textContent = `${iload} A`;
    els.tambReadout.textContent = `${tamb} °C`;

    const isNominal = vin === 24 && iload === 20 && tamb === 25;
    els.cornerBadge.textContent = isNominal ? "NOMINAL" : `${vin.toFixed(0)}V / ${iload}A / ${tamb}°C`;
    els.cornerBadge.classList.toggle("is-warn", !isNominal);

    const bode = computeBode(vin, iload, tamb);
    const tr = computeTransient(vin, iload, tamb, bode.pm, bode.req);

    els.valIlpk.textContent = `${tr.ilPk.toFixed(1)} A`;
    els.valVout.textContent = `${tr.vSteady.toFixed(2)} V`;
    els.valTreact.textContent = `${tr.tReactUs.toFixed(1)} us`;
    els.valPm.textContent = `${bode.pm.toFixed(1)} deg`;
    els.valGm.textContent = `${bode.gm.toFixed(1)} dB`;

    setLedState(els.ledIlpk, tr.ilPk < 140.0);
    setLedState(els.ledVout, tr.vSteady >= 11.76 && tr.vSteady <= 12.24);
    setLedState(els.ledTreact, tr.tReactUs <= 50.0);
    setLedState(els.ledPm, bode.pm >= 45.0);
    setLedState(els.ledGm, bode.gm >= 12.0);

    els.transientMeta.textContent = `5.0 ms/div | TRIG: EDGE OCP (${iload} A -> 120 A)`;
    els.bodeMeta.textContent = `fc: ${(bode.fc / 1000).toFixed(2)} kHz | PM: ${bode.pm.toFixed(1)}° | GM: ${bode.gm.toFixed(1)} dB`;

    renderTransientScope(tr);
    renderBodeScope(bode);
    renderMath(bode.req, vin, iload, tamb);
  }

  function bindEvents() {
    els.vinSlider.addEventListener("input", (e) => {
      STATE.vin = parseFloat(e.target.value);
      updateInstrument();
    });

    els.iloadSlider.addEventListener("input", (e) => {
      STATE.iload = parseInt(e.target.value, 10);
      updateInstrument();
    });

    document.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.tamb = parseInt(btn.dataset.tamb, 10);
        document.querySelectorAll(".seg-btn").forEach((b) => {
          b.classList.toggle("is-active", b === btn);
        });
        updateInstrument();
      });
    });

    document.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        STATE.vin = parseFloat(btn.dataset.vin);
        STATE.iload = parseInt(btn.dataset.iload, 10);
        STATE.tamb = parseInt(btn.dataset.tamb, 10);

        els.vinSlider.value = String(STATE.vin);
        els.iloadSlider.value = String(STATE.iload);
        document.querySelectorAll(".seg-btn").forEach((b) => {
          b.classList.toggle("is-active", parseInt(b.dataset.tamb, 10) === STATE.tamb);
        });
        updateInstrument();
      });
    });

    document.querySelectorAll(".ch-toggle").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = parseInt(btn.dataset.ch, 10);
        STATE.channels[idx] = !STATE.channels[idx];
        btn.classList.toggle("is-on", STATE.channels[idx]);
        btn.setAttribute("aria-pressed", String(STATE.channels[idx]));
        if (window.Plotly) {
          Plotly.restyle(els.scopeTransient, { visible: STATE.channels[idx] ? true : "legendonly" }, [idx]);
        }
      });
    });

    els.acqToggle.addEventListener("click", () => {
      STATE.running = !STATE.running;
      els.acqToggle.classList.toggle("is-running", STATE.running);
      els.acqToggle.classList.toggle("is-hold", !STATE.running);
      els.acqToggle.setAttribute("aria-pressed", String(STATE.running));
      els.acqLabel.textContent = STATE.running
        ? "RUN / 100 kHz FSW / 20 kHz ISR"
        : "HOLD / SNAPSHOT FROZEN";
      if (STATE.running) {
        updateInstrument();
      }
    });

    els.mathToggle.addEventListener("click", () => {
      STATE.mathExpanded = !STATE.mathExpanded;
      els.mathBar.classList.toggle("is-collapsed", !STATE.mathExpanded);
      els.mathToggle.setAttribute("aria-expanded", String(STATE.mathExpanded));
      els.mathToggle.textContent = STATE.mathExpanded ? "COLLAPSE MATH" : "EXPAND MATH";
      requestAnimationFrame(() => {
        if (window.Plotly) {
          Plotly.Plots.resize(els.scopeTransient);
          Plotly.Plots.resize(els.scopeBode);
        }
      });
    });

    document.querySelectorAll(".slide-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".slide-tab").forEach((t) => t.classList.remove("is-active"));
        tab.classList.add("is-active");
      });
    });

    window.addEventListener("resize", () => {
      if (window.Plotly) {
        Plotly.Plots.resize(els.scopeTransient);
        Plotly.Plots.resize(els.scopeBode);
      }
    });
  }

  bindEvents();
  updateInstrument();
})();
