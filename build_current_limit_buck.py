#!/usr/bin/env python3
"""Build the current-limiting synchronous buck (Phoenix QUINT4-UPS OCP study)
in SIMBA and save it to current_limit_buck.jsimba.

Run from WSL:  ~/venvs/simba/bin/python build_current_limit_buck.py [--check] [--svg]

Without a license the script still builds every scenario design in memory
(deterministic path: Device.CreateDeviceFromName + circuit.Devices.Add) and
verifies structure (no device is None, every AddConnection returned a
Connector). With a license it additionally writes current_limit_buck.jsimba.
"""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.simba_env import load_simba_env

SIMBA_KEY_PRESENT = load_simba_env()  # must run BEFORE importing aesim.simba

import aesim.simba as simba

PROJECT_DIR = Path(__file__).resolve().parent
JSIMBA_PATH = PROJECT_DIR / "current_limit_buck.jsimba"
SVG_DIR = PROJECT_DIR / "docs"

# ----------------------------------------------------------------------------
# Parameters
# ----------------------------------------------------------------------------
PARAMS = dict(
    # source + input cable
    VIN=24.0, R_CABLE=5e-3, L_CABLE=100e-9,
    # input cap (ESR/ESL as explicit series devices)
    C_IN=940e-6, C_IN_ESR=5e-3, C_IN_ESL=3e-9,
    # local half-bridge decoupling: low-ESL film/ceramic equivalent directly
    # across the bridge input (series R/ESL/C branch, parallel to bulk Cin)
    C_DEC=10e-6, C_DEC_ESR=2e-3, C_DEC_ESL=0.1e-9,
    # local series-RC snubber across each half-bridge MOSFET.  These are
    # intentional layout-level damping components (not parasitics).  No
    # additional series inductor is instantiated: the ideal-switch model
    # otherwise sees a sub-ns/100-MHz snubber-loop resonance and the predictive
    # solver collapses to its minimum step for the whole run.  SN_ESL is kept
    # as documentation/what-if parameter; zero means the branch is ideal RC.
    SN_R=0.25, SN_C=4.7e-9, SN_ESL=0.0,
    # MOSFETs: 2x IPT007N06N-class in parallel -> single equivalent
    F_RON=0.5e-3, F_RDON=2e-3, F_VDF=0.8,
    FSW=100e3, TS=10e-6, N_AVG=10, DEADTIME=100e-9,

    # --- thermal model (ESTIMATES for 2x parallel 60 V 0.75 mOhm-class FETs,
    #     Infineon IPT007N06N class; no datasheet fitting) ---
    THERMAL=True,                # attach loss/thermal model to Q1/Q2
    T_AMB=60.0,                  # ambient [degC]
    R_JC=0.2, C_JC=0.025,        # junction->case [K/W],[J/K] (tau 5 ms)
    R_CH=0.3,                    # case->heatsink per device [K/W]
    R_HA=1.5, C_HS=50.0,         # shared heatsink->ambient [K/W],[J/K]
    T_INIT=60.0,                 # initial junction temp = ambient
    F_LOSS=10e3,                 # loss-averaging freq for thermal scopes
    E_ON=1.5e-8, E_OFF=1.0e-8,   # switching energies [J/V/A]
    E_RR=3.75e-8,                # body-diode rev. recovery [J/V] (charged to Eon)
    R_DS25=0.375e-3,             # channel R of the parallel pair @25C [ohm]
    R_DS_TC=0.006,               # R temp coefficient [1/K]
    # output filter
    L_OUT=4.7e-6, L_DCR=0.8e-3, R_SHUNT=0.25e-3,
    I_L_INIT=None,               # iL at t=0: None -> VIN/R_BASE (steady state)
    C_OUT=440e-6, C_OUT_ESR=2.5e-3,
    # load
    R_BASE=1.18, T_OVERLOAD=5e-3,
    # protection profile
    I_TRIP=30.0, I_REC=27.0, I_PEAK=145.0, D_MAX=0.98, DIAG_OUT=0,
    # classify on the measured period-averaged attainable current [A]
    I_CLS120=115.0, I_CLS60=55.0,
    T_DETECT=100e-6, T_CLS_SPAN=40e-6,
    T_PH120=15e-3, T_PH60=30e-3, T_PH30=500e-3, T_REC=1e-3,
    T_RECOVERY=60.0,               # OFF dwell after phase 3 expires [s]
    T_SS=3e-3,                     # post-recovery open-loop soft-start ramp [s]
    # digital PI (current-limit loop): d = Vout/Vin + PI(iref - iL)
    KP=0.006,                    # duty / A  (final: tied with opt within noise,
    KI=0.006 * 2 * math.pi * 1000,  # PI zero at 1 kHz -> ~37.7 duty/(A*s)
    VIN_NORM=1,                  # 1: scale PI gains by 24/vin (const. crossover)
    VIN_NOM=24.0,                # normalization reference voltage
    # simulation
    # 5 ns is the production numerical floor for the instantaneous-switch
    # model.  It is still 20x below the 100 ns dead time and 2000x below the
    # switching period, but avoids the non-converged 1-2 ns solver artifacts
    # seen at ideal switching discontinuities; 5 ns and 10 ns sweeps gave
    # consistent input-bus waveforms, unlike 1/2 ns.
    T_END=560e-3, MIN_STEP=5e-9,
)

# ideal-model overlay: strip all parasitics (probe kept, dead time = 0).
# epsilons (not literal 0): keeps every branch connected AND avoids a stiff
# model -- 1e-9 ohm/1e-12 H epsilons gave ~1 ns time constants and the
# predictive solver took ~30 s per 8 ms window (>1 h per scenario). The values
# below are <0.01% of the 1.18 ohm load and give identical results to
# 4 decimals at ~20x speed (verified on A_40A 8 ms: 31.8 s -> 1.5 s).
IDEAL_OVERLAY = dict(
    R_CABLE=1e-4, L_CABLE=1e-9,
    C_IN_ESR=1e-4, C_IN_ESL=1e-9,
    C_DEC_ESR=1e-4, C_DEC_ESL=1e-9,
    SN_C=0.0,                        # ideal comparison: no lossy snubber branch
    L_DCR=1e-4, R_SHUNT=1e-5, C_OUT_ESR=1e-4,
    F_RON=1e-4, F_RDON=1e-4, F_VDF=0,
    DEADTIME=0,
    THERMAL=False,               # ideal model: no loss/thermal devices
)


def make_thermal_data(p):
    """ESTIMATE loss model for a 2x-parallel 60 V 0.75 mOhm FET pair.
    Conduction drop V(i,T)=i*R_DS25*(1+TC*(T-25)); switching energies
    Eon(V,I)=E_ON*v*i + E_RR*v (recovery charged to the turning-on switch),
    Eoff(V,I)=E_OFF*v*i.  SIMBA formula vars: conduction V=(i,T),
    switching E=(v,i,T) - all lowercase."""
    from System import Double, Array as SArray
    td = simba.ThermalData()
    td.Name = "EST_2xIPT007N06N"
    td.Manufacturer = "estimate"
    td.PartNumber = "2xIPT007N06N-class"
    td.Comment = ("ESTIMATE: 2x 60V 0.75mOhm FETs; R=0.375mOhm*(1+0.006/K), "
                  "Eon=1.5e-8*V*I+3.75e-8*V, Eoff=1.0e-8*V*I (J)")
    td.SemiconductorType = simba.ThermalDataSemiconductorType.MOSFETwithDiodeThermalDataSemiconductorType
    fm = simba.ThermalComputationMethodType.FormulaComputationMethodType
    td.ConductionLossComputationMethod = fm
    td.ConductionLossComputationFormula = "i*%g*(1+%g*(T-25))" % (p["R_DS25"], p["R_DS_TC"])
    td.TurnOnLossComputationMethod = fm
    td.TurnOnLossComputationFormula = "%g*v*i + %g*v" % (p["E_ON"], p["E_RR"])
    td.TurnOffLossComputationMethod = fm
    td.TurnOffLossComputationFormula = "%g*v*i" % p["E_OFF"]
    td.SetThermalImpedanceType("Cauer")          # junction->case: [R K/W, C J/K]
    m = SArray.CreateInstance(Double, 1, 2)
    m[0, 0] = p["R_JC"]; m[0, 1] = p["C_JC"]
    td.ThermalImpedanceData = m
    return td


def attach_thermal(c, mk, pin, wire, dev, td, p, x, y, labx, laby):
    """Attach loss model to a MOSFET: ThermalData + case->heatsink R (R_CH).
    The case net is joined by two same-named Thermal Connector Labels with
    only short straight hops - NOT by a wire: SIMBA's auto-router ran the
    case wire straight down the tsp column and merged BOTH devices' case
    nets (R_CHs ended up in parallel, flow split 50/50).
    Returns the case-node pin (heatsink side of R_CH)."""
    dev.ThermalData = td
    dev.InitialTemperature = p["T_INIT"]
    dev.LossCalculationFrequency = p["F_LOSS"]
    tsp = pin(dev, "semiconductor_losses_source")
    trc = mk(c, "Thermal Resistor", dev.GetName() + "_Rch", x, y)
    trc.Value = p["R_CH"]
    net = "TH_CASE_" + dev.GetName()
    la = mk(c, "Thermal Connector Label", net, labx, laby)   # next to tsp
    lb = mk(c, "Thermal Connector Label", net, x, y + 6)     # below trc.P
    wire(c, tsp, pin(la, "P"))
    wire(c, pin(lb, "P"), trc.P)
    return trc.N


def model_params(model):
    p = dict(PARAMS)
    if model == "ideal":
        p.update(IDEAL_OVERLAY)
    return p


def control_dt(p):
    """C-block acquisition period [s] (control update period is p['TS'])."""
    return p["TS"] / p.get("N_AVG", 1)


def jsimba_for(model):
    name = "current_limit_buck_ideal.jsimba" if model == "ideal" else "current_limit_buck.jsimba"
    return PROJECT_DIR / name


# overload branch per scenario: parallel R closed per FAULT; C adds 1 uH.
# FAULT = [(t_on, t_off), ...] overload on/off intervals (t_off=None: stays on);
# default (key absent, branch present) = [(T_OVERLOAD, None)] - the old single
# Step edge.  N_20A gets an empty list: the switch drive stays 0.
SCENARIOS = {
    "N_20A":   dict(R_OV=None,    L_OV=None, FAULT=[]),
    "A_40A":   dict(R_OV=1.18,    L_OV=None),   # 1.18||1.18  = 0.59 Ohm
    "B_80A":   dict(R_OV=0.3933,  L_OV=None),   # 1.18||0.3933= 0.295 Ohm
    "C_short": dict(R_OV=10e-3,   L_OV=1e-6),   # hard short
}

FAULT_EDGE = 1e-9   # near-vertical edges on the overload switch drive [s]


def fault_matrix(scen, p):
    """Piecewise-linear (time, value) table driving SW_ov from scen["FAULT"]
    on/off intervals; absent key + real branch -> single step at T_OVERLOAD."""
    fault = scen.get("FAULT")
    if fault is None:
        fault = [(p["T_OVERLOAD"], None)] if scen.get("R_OV") is not None else []
    seg = [[0.0, 0.0]]
    for on, off in fault:
        seg += [[on, 0.0], [on + FAULT_EDGE, 1.0]]
        if off is not None:
            seg += [[off, 1.0], [off + FAULT_EDGE, 0.0]]
    if len(seg) == 1:
        seg.append([1.0, 0.0])       # constant 0 (N_20A: never closes)
    seg.append([1e9, seg[-1][1]])    # hold the last level explicitly
    return seg

# ----------------------------------------------------------------------------
# Digital controller — SIMBA "C Code" block.  The block is clocked at TS/N_AVG
# for acquisition/protection; the PI control update remains once per TS with a
# one-control-period computational delay.  iL feedback is the causal moving
# average of the last N_AVG fast samples (exactly one switching period).
# inputs[0]=iL, inputs[1]=Vin, inputs[2]=Vout
# outputs[0]=duty, outputs[1]=state, outputs[2]=iref,
# outputs[3]=enable(0->both FETs off), outputs[4]=phase (0 none,1-3,4 recovery)
# ----------------------------------------------------------------------------
C_HEADER = """
#define TS       {TS}
#define N_AVG    {N_AVG}
#define TCS      (TS / N_AVG)
#define I_TRIP   {I_TRIP}
#define I_REC    {I_REC}
#define I_PEAK   {I_PEAK}
#define I_CLS120 {I_CLS120}
#define I_CLS60  {I_CLS60}
#define D_MAX    {D_MAX}
#define KP       {KP}
#define KI       {KI}
#define VIN_NORM {VIN_NORM}
#define VIN_NOM  {VIN_NOM}
#define T_DET    {T_DETECT}
#define T_CLS_SPAN {T_CLS_SPAN}
#define C_OUT_EST {C_OUT}
#define T_PH120  {T_PH120}
#define T_PH60   {T_PH60}
#define T_PH30   {T_PH30}
#define T_REC    {T_REC}
#define T_RECOVERY {T_RECOVERY}
#define T_SS     {T_SS}
#define DIAG_OUT {DIAG_OUT}

/* states */
#define ST_NORMAL 0
#define ST_LIM120 1
#define ST_LIM60  2
#define ST_LIM30  3
#define ST_OFF    4
#define ST_PASS   5
#define ST_SS     6
"""

C_BODY = """
typedef struct{
    double d_app;    /* duty currently applied to the PWM */
    double d_pipe;   /* duty computed one control period ago, applied next tick */
    double ui;       /* PI integrator state */
    double e_last;   /* last PI error (diagnostic) */
    double iref;     /* active current reference [A] */
    int    state;    /* 0 normal, 1/2/3 limit 120/60/30 A, 4 off, 5 pass, 6 ss */
    int    phase;    /* active protection phase: 0 none, 1 120A, 2 60A, 3 30A */
    int    det_done; /* demand classification completed */
    double t_trip;   /* time of the trip event */
    double t_phase;  /* start time of the current phase */
    double t_off;    /* start of the T_RECOVERY off window */
    double t_ss;     /* soft-start entry time */
    double det_end;  /* end of the 100 us demand-classification window */
    double peak;     /* peak averaged iL inside the detection window (diagnostic) */
    double vout_cls; /* vout at the start of the classification slope span */
    double vin_sum;  /* vin accumulator over the detection window */
    int    vin_n;    /* number of vin samples in vin_sum */
    int    cls_ref;  /* vout_cls captured */
    double t_rec;    /* fault-clear timer (duty saturated + iL < I_REC) */
    /* acquisition at TS/N_AVG: causal one-switching-period moving average */
    double ma_buf[N_AVG];
    double ma_sum;
    double il_avg;
    double vin_buf[N_AVG], vout_buf[N_AVG];
    double vin_fsum, vout_fsum, vin_avg, vout_avg;
    int    fv_i, fv_n;
    int    ma_i;
    int    ma_n;
    int    ctrl_div; /* 0 at a control tick, then 1..N_AVG-1 on fast ticks */
} model_data;

model_data data;

/* limit current of an active phase */
#define PH_IREF(ph) ((ph) == 1 ? 120.0 : ((ph) == 2 ? 60.0 : 30.0))

/* trip entry (NORMAL and SOFT-START): full 120 A phase + detection window */
#define TRIP_ENTER() do {                                            \\
    data.state = ST_LIM120; data.phase = 1; data.iref = 120.0;       \\
    data.t_trip = time; data.t_phase = time;                         \\
    data.det_end = time + T_DET; data.det_done = 0; data.peak = data.il_avg; \\
    data.vout_cls = vout; data.cls_ref = 0;                          \\
    data.vin_sum = vin; data.vin_n = 1;                              \\
    data.ui = 0.0; data.t_rec = 0.0;                                 \\
} while (0)

/* phase-3 window end -> OFF for T_RECOVERY (fault present or not) */
#define ENTER_OFF() do {                                             \\
    data.state = ST_OFF; data.iref = 0.0; data.t_off = time;         \\
} while (0)

void initialize() {
    int i;
    data.d_app = 1.0;   /* start in pass-through */
    data.d_pipe = 1.0;
    data.ui = 0.0; data.iref = 0.0; data.state = ST_NORMAL;
    data.e_last = 0.0;
    data.phase = 0; data.det_done = 0;
    data.t_trip = 0.0; data.t_phase = 0.0; data.t_off = 0.0;
    data.t_ss = 0.0; data.det_end = 0.0; data.peak = 0.0;
    data.vout_cls = 0.0; data.vin_sum = 0.0; data.vin_n = 0; data.cls_ref = 0;
    data.t_rec = 0.0;
    for (i = 0; i < N_AVG; i++) data.ma_buf[i] = 0.0;
    data.ma_sum = 0.0; data.il_avg = 0.0;
    data.ma_i = 0; data.ma_n = 0; data.ctrl_div = 0;
    for (i = 0; i < N_AVG; i++) { data.vin_buf[i] = 0.0; data.vout_buf[i] = 0.0; }
    data.vin_fsum = 0.0; data.vout_fsum = 0.0; data.vin_avg = 0.0; data.vout_avg = 0.0;
    data.fv_i = 0; data.fv_n = 0;
}

void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {
    double iL   = inputs[0];
    double vin  = inputs[1];
    double vout = inputs[2];
    double e = 0.0, u_cand = 0.0, d_pre = 0.0, d, en;
    int    ph3_expired;
    int    ctrl_tick;

    /* ----- acquisition tick (TS/N_AVG): update the causal moving average
       over exactly one switching period.  Until the first N_AVG samples are
       available it is a partial-period average, which keeps fault detection
       fast while making the steady measurement phase-immune. ----- */
    if (data.ma_n < N_AVG) {
        data.ma_n++;
    } else {
        data.ma_sum -= data.ma_buf[data.ma_i];
    }
    data.ma_buf[data.ma_i] = iL;
    data.ma_sum += iL;
    data.ma_i++;
    if (data.ma_i >= N_AVG) data.ma_i = 0;
    data.il_avg = data.ma_sum / data.ma_n;

    if (data.fv_n < N_AVG) {
        data.fv_n++;
    } else {
        data.vin_fsum -= data.vin_buf[data.fv_i];
        data.vout_fsum -= data.vout_buf[data.fv_i];
    }
    data.vin_buf[data.fv_i] = vin;
    data.vout_buf[data.fv_i] = vout;
    data.vin_fsum += vin;
    data.vout_fsum += vout;
    data.fv_i++;
    if (data.fv_i >= N_AVG) data.fv_i = 0;
    data.vin_avg = data.vin_fsum / data.fv_n;
    data.vout_avg = data.vout_fsum / data.fv_n;

    /* Control computations remain once per switching period.  ctrl_div is 0
       at t = k*TS; the other nine calls are acquisition/protection ticks. */
    ctrl_tick = (data.ctrl_div == 0);
    data.ctrl_div++;
    if (data.ctrl_div >= N_AVG) data.ctrl_div = 0;

    /* At a control tick, apply the duty computed during the previous control
       period.  d_pipe is not committed on the fast acquisition ticks, so the
       PI retains the intended one-period computational delay. */
    if (ctrl_tick) data.d_app = data.d_pipe;
    outputs[0] = data.d_app;

    /* ----- wall-clock phase scheduler: the active phase advances on its
       own deadlines whether or not the fault is still present ----- */
    if (data.phase == 1 && time - data.t_trip >= T_PH120) {
        data.phase = 2; data.t_phase = time;
    }
    if (data.phase == 2 && time - data.t_phase >= T_PH60) {
        data.phase = 3; data.t_phase = time;
    }
    ph3_expired = (data.phase == 3 && time - data.t_phase >= T_PH30);
    if (ph3_expired && data.state != ST_OFF &&
        data.state != ST_NORMAL && data.state != ST_SS) {
        ENTER_OFF();
    }

    d = data.d_pipe;
    switch (data.state) {
    case ST_NORMAL:
        if (ctrl_tick) d = 1.0;          /* pass-through: Q1 100% on */
        if (data.il_avg >= I_TRIP) {     /* trip: enter 120 A phase + detect window */
            TRIP_ENTER();
            d = (vin > 1e-6 ? vout / vin : 0.0);  /* feed-forward, not 100% */
            data.d_pipe = d;             /* protection command: use next control tick */
        }
        break;

    case ST_OFF:
        if (ctrl_tick) d = 0.0;          /* both FETs off for T_RECOVERY */
        if (time - data.t_off >= T_RECOVERY) {
            data.state = ST_SS;
            data.phase = 0;
            data.t_ss  = time;
        }
        break;

    case ST_PASS:
        if (ctrl_tick) d = 1.0;          /* pass-through; phase timer keeps running */
        if (data.il_avg >= I_TRIP) {     /* straight back into the active phase:
                                            no detect window / re-classification */
            data.state = data.phase;
            data.iref  = PH_IREF(data.phase);
            data.ui    = 0.0;
            data.t_rec = 0.0;
            d = (vin > 1e-6 ? vout / vin : 0.0);
            data.d_pipe = d;
        }
        break;

    case ST_SS:
        if (data.il_avg >= I_TRIP) {     /* restart into a persisting fault:
                                            full trip + classification again */
            TRIP_ENTER();
            d = (vin > 1e-6 ? vout / vin : 0.0);
            data.d_pipe = d;
        } else if (ctrl_tick) {
            d = D_MAX * (time - data.t_ss) / T_SS;   /* open-loop duty ramp */
            if (d >= D_MAX) {
                d = 1.0;
                data.state = ST_NORMAL;
                data.phase = 0;
            }
        }
        break;

    default: {                         /* ST_LIM120 / ST_LIM60 / ST_LIM30 */
        /* ----- measured-attainable-current classification, once at the
           detect-window end.  During a restart much of the measured inductor
           current is transient output-capacitor charging current rather than
           fault/load current.  Estimate the resistive branch current as
             i_load ~= iL_avg - C_OUT * dvout/dt
           over the last T_CLS_SPAN of the window, infer Rload ~= vout/i_load,
           and scale that measured resistance to the attainable full-input
           current vin/Rload.  Thus the class is based on measured attainable
           current, not on the narrow/soft-start inrush peak.  Bands:
           >=115 severe, 55..115 -> 60 A, below -> 30 A. ----- */
        if (data.state == ST_LIM120 && !data.det_done) {
            double vin_avg, i_cap, i_load, r_est, i_attain;
            if (data.il_avg > data.peak) data.peak = data.il_avg;
            data.vin_sum += vin;
            data.vin_n++;
            if (!data.cls_ref && time >= data.det_end - T_CLS_SPAN) {
                data.vout_cls = vout;
                data.cls_ref = 1;
            }
            if (time >= data.det_end) {
                data.det_done = 1;
                vin_avg = data.vin_sum / (data.vin_n > 0 ? data.vin_n : 1);
                i_cap = C_OUT_EST * (vout - data.vout_cls) / T_CLS_SPAN;
                i_load = data.il_avg - i_cap;
                if (vout < 0.5) {
                    i_attain = 999.0;      /* collapsed output: severe short */
                } else {
                    if (i_load < 1.0) i_load = 1.0;
                    r_est = vout / i_load;
                    if (r_est < 1e-3) r_est = 1e-3;
                    i_attain = vin_avg / r_est;
                }
                /* A very low output voltage while the measured peak is in
                   the severe band is unambiguous evidence of a hard short,
                   even when output-capacitor ring-back makes the slope
                   correction conservative.  Do not use peak alone: the 80 A
                   restart transient can peak above 115 A while vout is high. */
                if (i_attain >= I_CLS120 ||
                    (data.peak >= I_CLS120 && vout < 0.45 * vin_avg)) {
                    /* stay in class 1 */
                } else if (i_attain >= I_CLS60) {
                    data.phase = 2; data.t_phase = time;
                } else {
                    data.phase = 3; data.t_phase = time;
                }
            }
        }
        /* the limit state follows the wall-clock scheduler */
        data.state = data.phase;
        data.iref  = PH_IREF(data.phase);

        if (ctrl_tick) {
            /* ----- PI + Vout/Vin feed-forward, conditional anti-windup -----
               The feedback is the true one-period average computed above. */
#if VIN_NORM
            {   /* plant gain ~ Vin -> normalize loop gain to VIN_NOM */
                double vnc = data.vin_avg;
                if (vnc < 15.0) vnc = 15.0; else if (vnc > 35.0) vnc = 35.0;
                e      = data.iref - data.il_avg;
                u_cand = data.ui + (KI * VIN_NOM / vnc) * TS * e;
                d_pre  = (data.vin_avg > 1e-6 ? data.vout_avg / data.vin_avg : 0.0)
                         + (KP * VIN_NOM / vnc) * e + u_cand;
            }
#else
            e      = data.iref - data.il_avg;
            u_cand = data.ui + KI * TS * e;
            d_pre  = (vin > 1e-6 ? vout / vin : 0.0) + KP * e + u_cand;
#endif
            data.e_last  = e;
            if (d_pre > D_MAX)     d = D_MAX;
            else if (d_pre < 0.0)  d = 0.0;
            else                   { d = d_pre; data.ui = u_cand; }  /* freeze if clamped */

            /* cycle-by-cycle peak limit: kill the next pulse if raw iL >= I_PEAK */
            if (iL >= I_PEAK) d = 0.0;
        }

        /* ----- fault cleared -> PASS-IN-WINDOW: duty saturated AND averaged
           iL < I_REC for T_REC; the phase scheduler keeps running.  This runs
           on fast acquisition ticks so detection latency stays low. ----- */
        if (data.d_app >= D_MAX - 1e-9 && data.il_avg < I_REC) {
            data.t_rec += TCS;
            if (data.t_rec >= T_REC) {
                data.state = ST_PASS;
                data.det_done = 1;   /* no re-classification after a
                                        PASS<->limit round trip */
                data.iref  = 0.0;
                data.ui    = 0.0;
                data.t_rec = 0.0;
                d = 1.0;
                data.d_pipe = 1.0;
            }
        } else {
            data.t_rec = 0.0;
        }
        break;
    }
    }

    if (ctrl_tick) data.d_pipe = d;    /* applies one control period later */

    en = (data.state == ST_OFF) ? 0.0 : 1.0;
    outputs[1] = (double)data.state;
    outputs[2] = data.iref;
    outputs[3] = en;                   /* 1 = gates active, 0 = both off */
#if DIAG_OUT
    outputs[2] = data.ui;
    outputs[4] = data.e_last;
#else
    outputs[4] = (data.state == ST_OFF) ? 4.0 : (double)data.phase;
#endif
}

void terminate() {
}

double next_discontinuity_event(double time, double time_step)
{
    return SIMBA_EVENT_TIME_UNDEFINED;
}

void* snapshot(snapshot_mode mode, void* snapshot_ptr) {
	model_data* model_data_ptr;
	switch (mode) {
		case SNAPSHOT_CREATE:
			model_data_ptr = (model_data*)malloc(sizeof(model_data));
			if (model_data_ptr == 0) return 0;
			*model_data_ptr = data;
			return (void*)model_data_ptr;
		case SNAPSHOT_UPDATE:
			model_data_ptr = (model_data*)snapshot_ptr;
			*model_data_ptr = data;
			return snapshot_ptr;
		case SNAPSHOT_LOAD:
			model_data_ptr = (model_data*)snapshot_ptr;
			data = *model_data_ptr;
			return snapshot_ptr;
		case SNAPSHOT_DELETE:
			free(snapshot_ptr);
			return 0;
	}
}

"""


def controller_code(p):
    """C source for the sampled PI state machine (parameters baked in)."""
    hdr = C_HEADER.format(**{k: repr(v) for k, v in p.items()})
    return '#include "simba_library.h"\n#include <stdlib.h>\n' + hdr + C_BODY


# ----------------------------------------------------------------------------
# Construction helpers (license-free deterministic path)
# ----------------------------------------------------------------------------
def mk(circuit, lib_name, dev_name, x, y, rot=None):
    dev = simba.Device.CreateDeviceFromName(lib_name)
    assert dev is not None, f"CreateDeviceFromName({lib_name!r}) returned None"
    circuit.Devices.Add(dev)
    dev.Circuit = circuit            # Devices.Add does not set the back-ref;
                                     # without it the solver sees floating pins

    dev.UnrotatedLeft = x
    dev.UnrotatedTop = y
    if rot is not None:
        dev.RotationAngle = rot
    dev.SetName(dev_name)
    return dev


def _same_pos(a, b):
    pa, pb = getattr(a, "Position", None), getattr(b, "Position", None)
    return pa is not None and str(pa) == str(pb)


def wire(circuit, *pins):
    """Chain pin-to-pin connections into one net; assert each succeeded.
    AddConnection returns None for coincident pins (zero-length wire) --
    those already share a net, so that case is accepted."""
    for a, b in zip(pins, pins[1:]):
        conn = circuit.AddConnection(a, b)
        assert conn is not None or _same_pos(a, b),             f"AddConnection failed: {a.Name} -> {b.Name}"
    return True


def pin(dev, name):
    for p in dev.Pins:
        if p.Name == name:
            return p
    raise KeyError(f"{dev.GetName()} has no pin {name!r}")


# ----------------------------------------------------------------------------
# Design builder
# ----------------------------------------------------------------------------
def build_design(p, scen_name, scen, td=None, long_run=False):
    """td: optional shared ThermalData; one object must be shared by all
    designs so repo.AddThermalData persists it for every design.
    long_run: enable only the light scopes needed by the protection
    analysis (L1/R_base/R_ov currents, Vout, Tj, control scopes) - for the
    60 s recovery runs where the per-event device scopes would store
    millions of points.  Circuit and controller are unchanged."""
    d = simba.Design()
    d.SetName(scen_name)
    c = d.Circuit

    # ---- power stage (top row, main rail near y=10) ----
    v1   = mk(c, "DC Voltage Source", "V1", 0, 10);          v1.Voltage = p["VIN"]
    g_v1 = mk(c, "Ground", "GND_v1", 0, 24)
    rcab = mk(c, "Resistor", "R_cab", 12, 9);                rcab.Value = p["R_CABLE"]
    lcab = mk(c, "Inductor", "L_cab", 22, 9);                lcab.Value = p["L_CABLE"]

    # Cin branch (vertical, x~36): R_esr + L_esl + C in series to ground
    rce  = mk(c, "Resistor", "R_cinE", 33, 14, rot=90);      rce.Value = p["C_IN_ESR"]
    lce  = mk(c, "Inductor", "L_cinE", 33, 21, rot=90);      lce.Value = p["C_IN_ESL"]
    cin  = mk(c, "Capacitor", "C_in", 33, 28, rot=90);       cin.Value = p["C_IN"]; cin.Vinit = p["VIN"]
    g_ci = mk(c, "Ground", "GND_cin", 34, 36)

    # Local bridge decoupling branch (vertical, x~42).  This is the small,
    # low-ESL capacitor that physically sits at the half-bridge input pins and
    # supplies the fast commutation current; the bulk electrolytic cannot do
    # that through the cable/inductance.  The series R/ESL are explicit.
    rcd = lcd = cdec = g_cd = None
    if p.get("C_DEC"):
        rcd  = mk(c, "Resistor", "R_cdec", 42, 4, rot=90);   rcd.Value = p["C_DEC_ESR"]
        lcd  = mk(c, "Inductor", "L_cdec", 42, 11, rot=90);  lcd.Value = p["C_DEC_ESL"]
        cdec = mk(c, "Capacitor", "C_dec", 42, 18, rot=90);  cdec.Value = p["C_DEC"]
        cdec.Vinit = p["VIN"]
        g_cd = mk(c, "Ground", "GND_cdec", 43, 27)

    # synchronous half-bridge (vertical at x~48-50)
    q1 = mk(c, "Ideal MOSFET with Diode", "Q1", 48, 4)
    q2 = mk(c, "Ideal MOSFET with Diode", "Q2", 48, 12)
    for q in (q1, q2):
        q.Ron = p["F_RON"]; q.Rdon = p["F_RDON"]; q.Vdf = p["F_VDF"]
    g_q2 = mk(c, "Ground", "GND_q2", 46, 22)

    # Series-RC snubbers across Q1/Q2.  Connector labels are used for the
    # three power-net taps deliberately: SIMBA's schematic auto-router merged
    # long snubber wires into the wrong vertical power rail when these branches
    # were wired conventionally (the "both snubbers" experiment shorted the
    # input bus).  The label pins are coincident with the device pins, so the
    # electrical connection is exact while all drawn wires remain local.
    if p.get("SN_C"):
        def tap_label(pin_obj, net, pin_y):
            la = mk(c, "Electrical Connector Label", net + "_tap", 50, pin_y - 1)
            la.SetName(net)      # connector labels join by identical label name
            wire(c, pin_obj, pin(la, "P"))

        def snubber_branch(net_top, net_bot, qn, x):
            # rot90 positions: R P/N=(x+3,y-2)/(x+3,y+4), L=(y+5,y+11),
            # C=(y+12,y+18).  This branch sits in empty schematic space.
            y = 40
            rs = mk(c, "Resistor", "R_sn_" + qn, x, y, rot=90)
            rs.Value = p["SN_R"]
            ls = None
            if p.get("SN_ESL"):
                ls = mk(c, "Inductor", "L_sn_" + qn, x, y + 7, rot=90)
                ls.Value = p["SN_ESL"]
            cs = mk(c, "Capacitor", "C_sn_" + qn, x, y + 14, rot=90)
            cs.Value = p["SN_C"]
            xp = x + 3
            lat = mk(c, "Electrical Connector Label", net_top, xp, y - 3)
            lab = mk(c, "Electrical Connector Label", net_bot, xp, y + 17)
            wire(c, pin(lat, "P"), rs.P)
            if ls is None:
                wire(c, rs.N, cs.P)
            else:
                wire(c, rs.N, ls.P)
                wire(c, ls.N, cs.P)
            wire(c, cs.N, pin(lab, "P"))

        tap_label(q1.Drain,  "SN_BUS", 4)
        tap_label(q1.Source, "SN_SW", 10)
        tap_label(q2.Source, "SN_GND", 17)
        snubber_branch("SN_BUS", "SN_SW", "Q1", 140)
        snubber_branch("SN_SW", "SN_GND", "Q2", 150)

    # output filter chain (switch node -> Vout)
    l1   = mk(c, "Inductor", "L1", 56, 9);                   l1.Value = p["L_OUT"]
    l1.Iinit = p.get("I_L_INIT") or p["VIN"] / p["R_BASE"]  # steady-state start;
                                      # Iinit=0 would inrush-trip the OCP
    rdcr = mk(c, "Resistor", "R_dcr", 66, 9);                rdcr.Value = p["L_DCR"]
    rsh  = mk(c, "Resistor", "R_sh", 76, 9);                 rsh.Value = p["R_SHUNT"]
    am1  = mk(c, "Current Probe", "AM1", 86, 9);             am1.Gain = "1"

    # Cout branch (x~98)
    rcoe = mk(c, "Resistor", "R_coE", 95, 14, rot=90);       rcoe.Value = p["C_OUT_ESR"]
    co   = mk(c, "Capacitor", "C_out", 95, 21, rot=90);      co.Value = p["C_OUT"]; co.Vinit = p["VIN"]
    g_co = mk(c, "Ground", "GND_co", 96, 30)

    # load: base resistor + switched overload branch
    rbase = mk(c, "Resistor", "R_base", 105, 14, rot=90);    rbase.Value = p["R_BASE"]
    g_rb  = mk(c, "Ground", "GND_rb", 106, 24)
    swov  = mk(c, "Controlled Switch", "SW_ov", 115, 14, rot=90)
    rov   = mk(c, "Resistor", "R_ov", 115, 22, rot=90)
    g_ov  = mk(c, "Ground", "GND_ov", 116, 34)
    lov = None
    if scen["R_OV"] is not None:
        rov.Value = scen["R_OV"]
    else:
        rov.Value = "1e9"      # placeholder R; switch never closes anyway
    if scen["L_OV"] is not None:
        lov = mk(c, "Inductor", "L_ov", 115, 29, rot=90)
        lov.Value = scen["L_OV"]

    # ---- electrical wiring ----
    wire(c, v1.P, rcab.P)
    wire(c, rcab.N, lcab.P)
    # VBUS: L_cab.N + Cin top + local-decap top + Q1.Drain + VP_vin
    vpv = mk(c, "Voltage Probe", "VP_vin", 30, 16)
    vbus_pins = [lcab.N, rce.P]
    if rcd is not None:
        vbus_pins.append(rcd.P)
    vbus_pins += [q1.Drain, vpv.P]
    wire(c, *vbus_pins)
    wire(c, rce.N, lce.P); wire(c, lce.N, cin.P); wire(c, cin.N, g_ci.Pins[0])
    if rcd is not None:
        wire(c, rcd.N, lcd.P); wire(c, lcd.N, cdec.P)
        wire(c, cdec.N, g_cd.Pins[0])
    # switch node: Q1.S + Q2.D + L1.P
    wire(c, q1.Source, q2.Drain, l1.P)
    wire(c, q2.Source, g_q2.Pins[0])
    wire(c, v1.N, g_v1.Pins[0])
    # filter chain
    wire(c, l1.N, rdcr.P); wire(c, rdcr.N, rsh.P); wire(c, rsh.N, am1.P)
    # VOUT: AM1.N + Cout top + load tops + VP_vout
    vpo = mk(c, "Voltage Probe", "VP_vout", 94, 16)
    wire(c, am1.N, rcoe.P, rbase.P, swov.P, vpo.P)
    wire(c, rcoe.N, co.P); wire(c, co.N, g_co.Pins[0])
    wire(c, rbase.N, g_rb.Pins[0])
    # overload branch down to ground
    if lov is not None:
        wire(c, swov.N, rov.P); wire(c, rov.N, lov.P); wire(c, lov.N, g_ov.Pins[0])
    else:
        wire(c, swov.N, rov.P); wire(c, rov.N, g_ov.Pins[0])

    # ---- controller / modulation (bottom area) ----
    cc = mk(c, "C Code", "CC1", 40, 40)
    cc.NumberOfInputs = "3"; cc.NumberOfOutputs = "5"
    cc.SamplingTime = p["TS"] / p["N_AVG"]   # acquisition tick; control is decimated inside
    cc.Code.UserValue = controller_code(p)   # UserValue: raw store, no expr-escaping

    # Center-aligned PWM: symmetric triangle carrier 0->1->0, valley at
    # t = k*Ts -> on-pulse centered at the sample instant -> the C code
    # samples iL at mid-on-time = exact period average (was: sawtooth,
    # sampled at the ripple valley -> ~ripple/2 low).
    tri  = mk(c, "Triangular Wave", "TRI1", 56, 52)
    tri.Amplitude = "1"; tri.Offset = "0"; tri.Frequency = p["FSW"]
    tri.DutyCycle = "0.5"; tri.SamplingTime = "0"; tri.PhaseShift = "0"
    pwm  = mk(c, "Comparator", "PWM1", 62, 50);              pwm.SamplingTime = "0"
    kfull = mk(c, "Constant", "K_full", 56, 58);             kfull.Value = "0.999"
    cdf  = mk(c, "Comparator", "FULL1", 62, 56);             cdf.SamplingTime = "0"
    or1  = mk(c, "OR", "OR1", 66, 50);                       or1.SamplingTime = "0"
    dt1  = mk(c, "Dead time", "DT1", 76, 52)
    dt2  = mk(c, "Dead time", "DT2", 92, 60)
    for dt in (dt1, dt2):
        dt.RisingEdgeDelay = p["DEADTIME"]   # 100 ns dead time on each gate's
        dt.FallingEdgeDelay = "0"            # turn-on edge -> complementary

    nt   = mk(c, "Not", "NOT1", 76, 60)
    # hardware overcurrent comparator (continuous): ON at iL > 145 A,
    # release at iL < 135 A  (In2=140, hysteresis band +-5 = Hysteresis 10)
    koc  = mk(c, "Constant", "K_OC", 66, 46);                koc.Value = "140"
    oc   = mk(c, "Comparator (Hysteresis)", "OC1", 74, 42)
    oc.Hysteresis = "10"; oc.SamplingTime = "0"
    noc  = mk(c, "Not", "NOT_OC", 82, 44);                   noc.SamplingTime = "0"
    and1 = mk(c, "AND", "AND1", 70, 54);                     and1.SamplingTime = "0"
    and2 = mk(c, "AND", "AND2", 84, 52);                     and2.SamplingTime = "0"
    and3 = mk(c, "AND", "AND3", 98, 62);                     and3.SamplingTime = "0"
    pwl  = mk(c, "Piecewise Linear", "PWL_ov", 108, 56)
    pwl.SamplingTime = "0"
    pwl.TimeValueMatrix = fault_matrix(scen, p)

    cs_duty  = mk(c, "Control Scope", "duty", 60, 42)
    cs_state = mk(c, "Control Scope", "state", 60, 46)
    cs_iref  = mk(c, "Control Scope", "iref", 60, 50)
    cs_il    = mk(c, "Control Scope", "iL", 66, 34)
    cs_vout  = mk(c, "Control Scope", "Vout", 70, 38)
    cs_vin   = mk(c, "Control Scope", "Vin", 56, 34)
    cs_gate  = mk(c, "Control Scope", "gate_Q1", 88, 48)
    cs_en    = mk(c, "Control Scope", "enable", 50, 38)
    cs_phase = mk(c, "Control Scope", "phase", 60, 54)

    # control wiring
    wire(c, am1.Out, pin(cc, "inputs[0]"), cs_il.In)     # iL -> ctrl + scope
    wire(c, vpv.Out, pin(cc, "inputs[1]"), cs_vin.In)    # Vin bus
    wire(c, vpo.Out, pin(cc, "inputs[2]"), cs_vout.In)   # Vout
    wire(c, pin(cc, "outputs[0]"), pwm.In1, cdf.In1, cs_duty.In)
    wire(c, pin(cc, "outputs[1]"), cs_state.In)
    wire(c, pin(cc, "outputs[2]"), cs_iref.In)
    wire(c, tri.Out, pwm.In2)
    wire(c, kfull.Out, cdf.In2)
    wire(c, pwm.Out, or1.In1)
    wire(c, cdf.Out, or1.In2)
    # enable (outputs[3]) ANDs into both gates; HW OC blanks Q1 only
    wire(c, pin(cc, "outputs[3]"), and1.In2, and3.In2, cs_en.In)
    wire(c, am1.Out, oc.In1)                       # raw iL -> continuous OC cmp
    wire(c, koc.Out, oc.In2)
    wire(c, oc.Out, noc.In)
    wire(c, or1.Out, and1.In1, nt.In)        # pwm OR(duty~1 -> cont. ON)
    wire(c, and1.Out, and2.In1)
    wire(c, noc.Out, and2.In2)
    wire(c, and2.Out, dt1.In, cs_gate.In)          # Q1 = pwm AND en AND ~OC
    wire(c, dt1.Out, q1.Gate)
    wire(c, nt.Out, and3.In1)
    wire(c, and3.Out, dt2.In)                      # Q2 = ~pwm AND en
    wire(c, dt2.Out, q2.Gate)
    wire(c, pwl.Out, swov.In)
    wire(c, pin(cc, "outputs[4]"), cs_phase.In)

    # ---- scopes on power devices (iL, iload, vout, Q currents) ----
    def enable_scopes(dev, names=None):
        for s in dev.Scopes:
            if names is None or s.Name in names:
                s.Enabled = True
    if long_run:
        enable_scopes(l1, ["Current"])
        enable_scopes(rbase, ["Current"])
        enable_scopes(co, ["Voltage"])
        enable_scopes(rov, ["Current"])
    else:
        enable_scopes(l1)        # iL (device current)
        enable_scopes(rbase)     # load current
        enable_scopes(co, ["Voltage"])   # vout
        enable_scopes(v1)        # source current
        enable_scopes(swov)
        enable_scopes(rov)

    # ---- thermal model: ESTIMATE loss data on Q1/Q2 + shared heatsink ----
    # junction->case inside ThermalData (Cauer [R_JC, C_JC]); then per-device
    # case->heatsink R_CH into one heatsink node: R_HA to ambient 60 C with
    # C_HS to thermal ground. Both devices share the heatsink.
    if p.get("THERMAL"):
        if td is None:
            td = make_thermal_data(p)
        # tsp pins sit at (52,9)/(52,17): labels to the right keep the case
        # hops horizontal so they cannot cross the other device's tsp pin.
        hs_q1 = attach_thermal(c, mk, pin, wire, q1, td, p, 38, 118, 56, 8)
        hs_q2 = attach_thermal(c, mk, pin, wire, q2, td, p, 48, 118, 56, 16)
        rhs  = mk(c, "Thermal Resistor", "R_heatsink", 60, 118); rhs.Value = p["R_HA"]
        chs  = mk(c, "Thermal Capacitor", "C_heatsink", 70, 118); chs.Value = p["C_HS"]
        chs.Vinit = p["T_AMB"]    # thermal caps start at 0 K(deg) otherwise ->
                                # the 60 C junction discharges into a cold sink
        tamb = mk(c, "Constant Temperature", "T_amb", 80, 118)
        tamb.Temperature = p["T_AMB"]
        tg   = mk(c, "Ground (Thermal)", "GND_th", 80, 128)
        wire(c, hs_q1, hs_q2, rhs.P, chs.P)          # shared heatsink node
        wire(c, rhs.N, tamb.P)
        wire(c, tamb.N, chs.N, tg.Pins[0])

    # Q1/Q2 scopes AFTER thermal attach: the thermal scope entries only
    # exist once dev.ThermalData is set.
    for q in (q1, q2):
        for s_ in q.Scopes:
            s_.Enabled = ("Junction" in s_.Name) if long_run else True
    if p.get("THERMAL"):
        enable_scopes(chs, ["Temperature"])   # heatsink node temperature

    # ---- transient settings: predictive step, min step MIN_STEP ----
    ta = d.TransientAnalysis
    ta.FixedTimeStep = False          # predictive (variable) time step
    ta.TimeStep = p["MIN_STEP"]       # min step for predictive solver
    ta.EndTime = p["T_END"]
    if td is not None:
        DESIGN_TD[d.GetName()] = td   # registry so save_project can persist it
    return d


DESIGN_TD = {}    # design name -> ThermalData created in build_design


def save_project(designs, path):
    # JsonProjectRepository appends to an existing file (design history),
    # so delete first: the saved project must contain only this generation.
    Path(path).unlink(missing_ok=True)
    repo = simba.JsonProjectRepository(path)
    seen = set()
    for d in designs:
        repo.AddDesign(d)
        td = DESIGN_TD.get(d.GetName())
        if td is not None and td.Name not in seen:
            repo.AddThermalData(td)   # persist loss model with the project
            seen.add(td.Name)
    repo.Save()
    return repo.FilePath()


def licensed():
    try:
        return bool(simba.License.IsLicenseValid(False))
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="build + verify structure only (no license needed)")
    ap.add_argument("--svg", action="store_true",
                    help="also write docs/<scenario>.svg schematic renders")
    ap.add_argument("--scenarios", nargs="*", default=None,
                    help="subset of scenarios to build")
    ap.add_argument("--model", choices=["nonideal", "ideal"], default="nonideal",
                    help="ideal strips all parasitics (see IDEAL_OVERLAY)")
    args = ap.parse_args()

    p = model_params(args.model)
    names = args.scenarios or list(SCENARIOS)
    # one shared ThermalData object across designs: AddThermalData dedups by
    # name, so per-design copies were all dropped except the first (the
    # jsimba then loses ThermalData on Q1/Q2 of every design but N_20A).
    shared_td = make_thermal_data(p) if p.get("THERMAL") else None
    designs = []
    for name in names:
        scen = SCENARIOS[name]
        d = build_design(p, name, scen, shared_td)
        ndev = len(list(d.Circuit.Devices))
        nconn = len(list(d.Circuit.Connectors))
        noname = [dv for dv in d.Circuit.Devices if not dv.GetName()]
        print(f"[{name}] devices={ndev} connectors={nconn} unnamed={len(noname)}")
        assert ndev > 30 and not noname
        if args.svg:
            SVG_DIR.mkdir(parents=True, exist_ok=True)
            svg = SVG_DIR / f"{name}.svg"
            print(f"  svg -> {svg}: {d.Circuit.SaveAsSvg(str(svg))}")
        designs.append(d)

    if args.check:
        print("check-only mode: structure OK, nothing saved.")
        return 0

    if not licensed():
        print("license missing - built OK, skipping save/run "
              "(activate with activate_license.py, then re-run).")
        return 0

    path = save_project(designs, str(jsimba_for(args.model)))
    print(f"saved {len(designs)} designs -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
