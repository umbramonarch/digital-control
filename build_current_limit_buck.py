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
    # MOSFETs: 2x IPT007N06N-class in parallel -> single equivalent
    F_RON=0.5e-3, F_RDON=2e-3, F_VDF=0.8,
    FSW=100e3, TS=10e-6, DEADTIME=100e-9,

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
    I_TRIP=30.0, I_REC=27.0, I_PEAK=145.0, D_MAX=0.98,
    T_DETECT=100e-6, T_PH120=15e-3, T_PH60=30e-3, T_PH30=500e-3, T_REC=1e-3,
    # digital PI (current-limit loop): d = Vout/Vin + PI(iref - iL)
    KP=0.006,                    # duty / A  (final: tied with opt within noise,
    KI=0.006 * 2 * math.pi * 1000,  # PI zero at 1 kHz -> ~37.7 duty/(A*s)
    VIN_NORM=1,                  # 1: scale PI gains by 24/vin (const. crossover)
    VIN_NOM=24.0,                # normalization reference voltage
    # simulation
    T_END=560e-3, MIN_STEP=1e-9,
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


def jsimba_for(model):
    name = "current_limit_buck_ideal.jsimba" if model == "ideal" else "current_limit_buck.jsimba"
    return PROJECT_DIR / name


# overload branch per scenario: parallel R closed at T_OVERLOAD; C adds 1 uH.
SCENARIOS = {
    "N_20A":   dict(R_OV=None,    L_OV=None),   # no fault (baseline 20 A)
    "A_40A":   dict(R_OV=1.18,    L_OV=None),   # 1.18||1.18  = 0.59 Ohm
    "B_80A":   dict(R_OV=0.3933,  L_OV=None),   # 1.18||0.3933= 0.295 Ohm
    "C_short": dict(R_OV=10e-3,   L_OV=1e-6),   # hard short
}

# ----------------------------------------------------------------------------
# Digital controller — SIMBA "C Code" block (sampled at TS, 1-sample delay).
# inputs[0]=iL, inputs[1]=Vin, inputs[2]=Vout
# outputs[0]=duty, outputs[1]=state, outputs[2]=iref, outputs[3]=enable(0->both FETs off)
# ----------------------------------------------------------------------------
C_HEADER = """
#define TS       {TS}
#define I_TRIP   {I_TRIP}
#define I_REC    {I_REC}
#define I_PEAK   {I_PEAK}
#define D_MAX    {D_MAX}
#define KP       {KP}
#define KI       {KI}
#define VIN_NORM {VIN_NORM}
#define VIN_NOM  {VIN_NOM}
#define T_DET    {T_DETECT}
#define T_PH120  {T_PH120}
#define T_PH60   {T_PH60}
#define T_PH30   {T_PH30}
#define T_REC    {T_REC}

/* states */
#define ST_NORMAL 0
#define ST_LIM120 1
#define ST_LIM60  2
#define ST_LIM30  3
#define ST_OFF    4
"""

C_BODY = """
typedef struct{
    double d_app;    /* duty applied at the current sample (computed 1 Ts ago) */
    double ui;       /* PI integrator state */
    double iref;     /* active current reference [A] */
    int    state;    /* 0 normal, 1 120A, 2 60A, 3 30A, 4 latched off */
    double t_trip;   /* time of the trip event */
    double t_phase;  /* start time of the current phase */
    double det_end;  /* end of the 100 us demand-classification window */
    double peak;     /* peak sampled iL inside the detection window */
    double t_rec;    /* recovery timer (duty saturated + iL < I_REC) */
} model_data;

model_data data;

void initialize() {
    data.d_app = 1.0;   /* start in pass-through */
    data.ui = 0.0; data.iref = 0.0; data.state = ST_NORMAL;
    data.t_trip = 0.0; data.t_phase = 0.0; data.det_end = 0.0;
    data.peak = 0.0; data.t_rec = 0.0;
}

void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {
    double iL   = inputs[0];
    double vin  = inputs[1];
    double vout = inputs[2];
    double e, u_cand, d_pre, d, en;

    /* apply the duty computed one sample ago (1-period computation delay) */
    outputs[0] = data.d_app;

    switch (data.state) {
    case ST_NORMAL:
        d = 1.0;                       /* pass-through: Q1 100% on */
        if (iL >= I_TRIP) {            /* trip: enter 120 A phase + detect window */
            data.state   = ST_LIM120;
            data.iref    = 120.0;
            data.t_trip  = time;
            data.t_phase = time;
            data.det_end = time + T_DET;
            data.peak    = iL;
            data.ui      = 0.0;
            data.t_rec   = 0.0;
            d = (vin > 1e-6 ? vout / vin : 0.0);  /* start from feed-forward, not 100% */
        }
        break;

    case ST_OFF:
        d = 0.0;                       /* latched off: both FETs off */
        break;

    default: {                         /* ST_LIM120 / ST_LIM60 / ST_LIM30 */
        /* ----- sequential profile ----- */
        if (data.state == ST_LIM120) {
            if (iL > data.peak) data.peak = iL;
            if (time >= data.det_end) {   /* classify on window peak */
                if (data.peak < 60.0) {
                    data.state = ST_LIM30; data.iref = 30.0; data.t_phase = time;
                } else if (data.peak < 120.0) {
                    data.state = ST_LIM60; data.iref = 60.0; data.t_phase = time;
                }
            }
            if (data.state == ST_LIM120 && time - data.t_trip >= T_PH120) {
                data.state = ST_LIM60; data.iref = 60.0; data.t_phase = time;
            }
        }
        else if (data.state == ST_LIM60 && time - data.t_phase >= T_PH60) {
            data.state = ST_LIM30; data.iref = 30.0; data.t_phase = time;
        }
        else if (data.state == ST_LIM30 && time - data.t_phase >= T_PH30) {
            data.state = ST_OFF; data.iref = 0.0;
            data.d_app = 0.0;
            outputs[1] = (double)data.state;
            outputs[2] = data.iref;
            outputs[3] = 0.0;             /* enable=0: both FETs off */
            return;
        }

        /* ----- PI + Vout/Vin feed-forward, conditional anti-windup ----- */
#if VIN_NORM
        {   /* plant gain ~ Vin -> normalize loop gain to VIN_NOM */
            double vnc = vin;
            if (vnc < 15.0) vnc = 15.0; else if (vnc > 35.0) vnc = 35.0;
            e      = data.iref - iL;
            u_cand = data.ui + (KI * VIN_NOM / vnc) * TS * e;
            d_pre  = (vin > 1e-6 ? vout / vin : 0.0)
                     + (KP * VIN_NOM / vnc) * e + u_cand;
        }
#else
        e      = data.iref - iL;
        u_cand = data.ui + KI * TS * e;
        d_pre  = (vin > 1e-6 ? vout / vin : 0.0) + KP * e + u_cand;
#endif
        if (d_pre > D_MAX)     d = D_MAX;
        else if (d_pre < 0.0)  d = 0.0;
        else                 { d = d_pre; data.ui = u_cand; }  /* freeze if clamped */

        /* cycle-by-cycle peak limit: kill the next pulse if iL >= I_PEAK */
        if (iL >= I_PEAK) d = 0.0;

        /* ----- recovery: duty saturated high AND iL < I_REC for T_REC ----- */
        if (data.d_app >= D_MAX - 1e-9 && iL < I_REC) {
            data.t_rec += TS;
            if (data.t_rec >= T_REC) {
                data.state = ST_NORMAL;
                data.iref  = 0.0;
                data.ui    = 0.0;
                data.t_rec = 0.0;
                d = 1.0;
            }
        } else {
            data.t_rec = 0.0;
        }
        break;
    }
    }

    data.d_app = d;                    /* applied at the next sample */
    en = (data.state == ST_OFF) ? 0.0 : 1.0;
    outputs[1] = (double)data.state;
    outputs[2] = data.iref;
    outputs[3] = en;                   /* 1 = gates active, 0 = both off */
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
def build_design(p, scen_name, scen, td=None):
    """td: optional shared ThermalData; one object must be shared by all
    designs so repo.AddThermalData persists it for every design."""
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

    # synchronous half-bridge (vertical at x~48-50)
    q1 = mk(c, "Ideal MOSFET with Diode", "Q1", 48, 4)
    q2 = mk(c, "Ideal MOSFET with Diode", "Q2", 48, 12)
    for q in (q1, q2):
        q.Ron = p["F_RON"]; q.Rdon = p["F_RDON"]; q.Vdf = p["F_VDF"]
    g_q2 = mk(c, "Ground", "GND_q2", 46, 22)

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
    # VBUS: L_cab.N + Cin top + Q1.Drain + VP_vin
    vpv = mk(c, "Voltage Probe", "VP_vin", 30, 16)
    wire(c, lcab.N, rce.P, q1.Drain, vpv.P)
    wire(c, rce.N, lce.P); wire(c, lce.N, cin.P); wire(c, cin.N, g_ci.Pins[0])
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
    cc.NumberOfInputs = "3"; cc.NumberOfOutputs = "4"
    cc.SamplingTime = p["TS"]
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
    stp  = mk(c, "Step", "STP_ov", 108, 56)
    stp.InitialValue = "0"; stp.StepTime = p["T_OVERLOAD"]
    stp.FinalValue = "0" if scen["R_OV"] is None else "1"

    cs_duty  = mk(c, "Control Scope", "duty", 60, 42)
    cs_state = mk(c, "Control Scope", "state", 60, 46)
    cs_iref  = mk(c, "Control Scope", "iref", 60, 50)
    cs_il    = mk(c, "Control Scope", "iL", 66, 34)
    cs_vout  = mk(c, "Control Scope", "Vout", 70, 38)
    cs_vin   = mk(c, "Control Scope", "Vin", 56, 34)
    cs_gate  = mk(c, "Control Scope", "gate_Q1", 88, 48)
    cs_en    = mk(c, "Control Scope", "enable", 50, 38)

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
    wire(c, stp.Out, swov.In)

    # ---- scopes on power devices (iL, iload, vout, Q currents) ----
    def enable_scopes(dev, names=None):
        for s in dev.Scopes:
            if names is None or s.Name in names:
                s.Enabled = True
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
    enable_scopes(q1)
    enable_scopes(q2)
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
