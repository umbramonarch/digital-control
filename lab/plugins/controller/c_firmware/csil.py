import ctypes
import random
from dataclasses import dataclass
from pathlib import Path
from lab.core.csil import compile_dll, locate_compiler
from lab.core.schema import ProjectBundle, load_project
from lab.core.statechart import classify_band, initial_snapshot, load_statechart, step_snapshot

_SHIM_SOURCE = """
#include "app/ocp_app.h"
#include <stdlib.h>

typedef struct {
    OcpConfig cfg;
    OcpRegisters regs;
} OcpHandle;

__declspec(dllexport) void* ocp_handle_create(
    double trip_a,
    double release_a,
    double class1_a,
    double class2_a,
    double v_floor_v,
    double soft_start_s,
    double max_duty,
    double sample_period_s,
    double l_out_h,
    double c_out_f,
    double kp,
    double ki,
    double vout_ff_lead,
    double vout_ff_dv_clamp_v,
    double adc_desat_current_a,
    double integ_duty_min,
    double integ_duty_max,
    double ff_diode_vf_v,
    double ff_r_eq_ohm,
    double ff_r_cable_ohm,
    double nom_vin_v,
    double min_vin_v,
    int quantize_enabled,
    int adc_bits,
    double adc_i_fs_a,
    double adc_v_fs_v,
    int pwm_bits
) {
    OcpHandle* h = (OcpHandle*)calloc(1, sizeof(OcpHandle));
    if (!h) {
        return NULL;
    }
    h->cfg.trip_current_a = trip_a;
    h->cfg.release_current_a = release_a;
    h->cfg.class_one_current_a = class1_a;
    h->cfg.class_two_current_a = class2_a;
    h->cfg.class_voltage_floor_v = v_floor_v;
    h->cfg.soft_start_duration_s = soft_start_s;
    h->cfg.maximum_duty = max_duty;
    h->cfg.sample_period_s = sample_period_s;
    h->cfg.output_inductance_h = l_out_h;
    h->cfg.output_capacitance_f = c_out_f;
    h->cfg.proportional_gain = kp;
    h->cfg.integral_gain = ki;
    h->cfg.vout_ff_lead = vout_ff_lead;
    h->cfg.vout_ff_dv_clamp_v = vout_ff_dv_clamp_v;
    h->cfg.adc_desat_current_a = adc_desat_current_a;
    h->cfg.integ_duty_min = integ_duty_min;
    h->cfg.integ_duty_max = integ_duty_max;
    h->cfg.ff_diode_vf_v = ff_diode_vf_v;
    h->cfg.ff_r_eq_ohm = ff_r_eq_ohm;
    h->cfg.ff_r_cable_ohm = ff_r_cable_ohm;
    h->cfg.nominal_input_voltage_v = nom_vin_v;
    h->cfg.minimum_input_voltage_v = min_vin_v;
    h->cfg.mcu_quantize_enabled = quantize_enabled;
    h->cfg.adc_bits = adc_bits;
    h->cfg.adc_current_full_scale_a = adc_i_fs_a;
    h->cfg.adc_voltage_full_scale_v = adc_v_fs_v;
    h->cfg.pwm_bits = pwm_bits;
    ocp_init(&h->regs);
    return (void*)h;
}

__declspec(dllexport) void ocp_handle_destroy(void* ptr) {
    free(ptr);
}

__declspec(dllexport) void ocp_handle_step(
    void* ptr,
    double i_meas_a,
    double vin_meas_v,
    double vout_meas_v,
    double* out_duty,
    double* out_enable,
    int* out_state,
    int* out_class,
    double* out_iref
) {
    OcpHandle* h = (OcpHandle*)ptr;
    OcpInputs in;
    OcpOutputs out;
    in.i_meas_a = i_meas_a;
    in.vin_meas_v = vin_meas_v;
    in.vout_meas_v = vout_meas_v;
    out = ocp_step(&h->cfg, &h->regs, in);
    *out_duty = out.duty;
    *out_enable = out.enable;
    *out_state = out.state;
    *out_class = out.fault_class;
    *out_iref = out.iref_a;
}
"""


@dataclass(frozen=True)
class ConformanceResult:
    ok: bool
    ticks_checked: int
    scenarios_checked: int
    dll_path: str
    detail: str


class OcpSilDriver:
    def __init__(
        self,
        dll_path: Path,
        bundle: ProjectBundle,
        quantize: bool = False,
        kp: float | None = None,
        ki: float | None = None,
        vf_ff: float = 0.0,
        req_ff: float = 0.0,
        rcable_ff: float = 0.0,
    ) -> None:
        self.lib = ctypes.CDLL(str(dll_path))
        self.lib.ocp_handle_create.argtypes = [
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_int,
        ]
        self.lib.ocp_handle_create.restype = ctypes.c_void_p
        self.lib.ocp_handle_destroy.argtypes = [ctypes.c_void_p]
        self.lib.ocp_handle_destroy.restype = None
        self.lib.ocp_handle_step.argtypes = [
            ctypes.c_void_p,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.c_double,
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_double),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_double),
        ]
        self.lib.ocp_handle_step.restype = None

        s = bundle.spec
        ts = 1.0 / s.control.control_hz
        self.handle = self.lib.ocp_handle_create(
            s.protection.trip_current_a,
            s.protection.release_current_a,
            s.protection.class_one_current_a,
            s.protection.class_two_current_a,
            s.protection.class_voltage_floor_v,
            s.output.soft_start_s,
            s.output.max_duty,
            ts,
            s.power_stage.l_out_h,
            s.power_stage.c_out_f,
            kp if kp is not None else s.control.tuning.kp,
            ki if ki is not None else s.control.tuning.ki,
            s.control.tuning.vout_ff_lead,
            s.control.tuning.vout_ff_dv_clamp_v,
            s.control.tuning.adc_desat_current_a,
            s.control.tuning.integ_duty_min,
            s.control.tuning.integ_duty_max,
            vf_ff,
            req_ff,
            rcable_ff,
            s.input.nom_v,
            s.input.min_v,
            1 if quantize else 0,
            s.control.adc_bits,
            s.control.adc_current_fs_a,
            s.control.adc_voltage_fs_v,
            s.control.dpwm_bits,
        )
        if not self.handle:
            raise RuntimeError("failed to allocate OcpHandle")

    def step(self, i_meas_a: float, vin_v: float, vout_v: float) -> tuple[float, float, int, int, float]:
        duty = ctypes.c_double()
        enable = ctypes.c_double()
        state = ctypes.c_int()
        fclass = ctypes.c_int()
        iref = ctypes.c_double()
        self.lib.ocp_handle_step(
            self.handle,
            i_meas_a,
            vin_v,
            vout_v,
            ctypes.byref(duty),
            ctypes.byref(enable),
            ctypes.byref(state),
            ctypes.byref(fclass),
            ctypes.byref(iref),
        )
        return duty.value, enable.value, state.value, fclass.value, iref.value

    def close(self) -> None:
        if getattr(self, "handle", None):
            self.lib.ocp_handle_destroy(self.handle)
            self.handle = None


def compile_firmware_dll(project_dir: Path, build_dir: Path) -> tuple[Path | None, str]:
    compiler = locate_compiler()
    if compiler is None:
        return None, "C99 compiler not found"
    fw = project_dir / "firmware"
    sources = [
        fw / "app" / "ocp_app.c",
        fw / "fault_fsm" / "fault_fsm.c",
        fw / "classifier" / "classifier.c",
        fw / "current_loop" / "current_loop.c",
        fw / "soft_start" / "soft_start.c",
        fw / "io" / "adc.c",
        fw / "io" / "pwm.c",
    ]
    return compile_dll(sources, [fw], _SHIM_SOURCE, "buck_ocp_sil", build_dir, compiler)


def run_conformance(project_dir: Path, build_dir: Path, seed: int = 42, n_random: int = 500) -> ConformanceResult:
    dll_path, err = compile_firmware_dll(project_dir, build_dir)
    if dll_path is None:
        return ConformanceResult(ok=False, ticks_checked=0, scenarios_checked=0, dll_path="", detail=err)

    bundle = load_project(project_dir)
    sc = load_statechart(project_dir)
    state_by_id = {st.id: st for st in sc.states}
    duration_ticks = {st.name: int(round(st.duration_s / sc.sample_period_s)) for st in sc.states}

    scenarios = _build_traces(bundle, sc.sample_period_s, seed, n_random)
    total_ticks = 0
    for name, trace in scenarios:
        ok, ticks, detail = _verify_trace(dll_path, bundle, sc, state_by_id, duration_ticks, name, trace)
        total_ticks += ticks
        if not ok:
            return ConformanceResult(
                ok=False,
                ticks_checked=total_ticks,
                scenarios_checked=len(scenarios),
                dll_path=str(dll_path),
                detail=detail,
            )

    return ConformanceResult(
        ok=True,
        ticks_checked=total_ticks,
        scenarios_checked=len(scenarios),
        dll_path=str(dll_path),
        detail=f"matched {total_ticks} ticks across {len(scenarios)} traces with -Wall -Wextra -Werror",
    )


def _verify_trace(
    dll_path: Path,
    bundle: ProjectBundle,
    sc: object,
    state_by_id: dict[int, object],
    duration_ticks: dict[str, int],
    name: str,
    trace: list[tuple[float, float, float]],
) -> tuple[bool, int, str]:
    drv = OcpSilDriver(dll_path, bundle, quantize=False)
    try:
        snap = initial_snapshot(sc)
        ticks_in_state = 0
        s = bundle.spec
        prev_i = trace[0][0]
        prev_vin = trace[0][1]
        prev_vout = trace[0][2]
        ts = sc.sample_period_s
        for idx, (i_meas, vin, vout) in enumerate(trace):
            i_avg = 0.5 * (i_meas + prev_i)
            vin_avg = 0.5 * (vin + prev_vin)
            vout_avg = max(0.5 * (vout + prev_vout), s.protection.class_voltage_floor_v)
            icap = (s.power_stage.c_out_f / ts) * (vout - prev_vout)
            i_att = vin_avg * max(i_avg - icap, 0.0) / vout_avg
            band = classify_band(
                i_meas,
                i_att,
                vout,
                s.protection.trip_current_a,
                s.protection.release_current_a,
                s.protection.class_one_current_a,
                s.protection.class_two_current_a,
                s.protection.class_voltage_floor_v,
            )
            t_target = duration_ticks[snap.state]
            timer_exp = t_target > 0 and (ticks_in_state + 1 >= t_target)
            next_snap = step_snapshot(sc, snap, band, timer_expired=timer_exp)
            if next_snap.state != snap.state:
                ticks_in_state = 0
            else:
                ticks_in_state += 1
            snap = next_snap

            duty, enable, c_state_id, c_class, c_iref = drv.step(i_meas, vin, vout)
            c_state = state_by_id[c_state_id].name
            expected_en = 1.0 if snap.pwm_enabled else 0.0
            if c_state != snap.state or c_class != snap.fault_class or enable != expected_en or c_iref != snap.iref_a:
                return (
                    False,
                    idx + 1,
                    f"trace {name} tick {idx}: C=({c_state},c={c_class},en={enable},iref={c_iref}) != py=({snap.state},c={snap.fault_class},en={expected_en},iref={snap.iref_a})",
                )
            if c_state == "Latched" and (duty != 0.0 or enable != 0.0):
                return False, idx + 1, f"trace {name} tick {idx}: PWM non-zero inside Latched"
            prev_i = i_meas
            prev_vin = vin
            prev_vout = vout
        return True, len(trace), ""
    finally:
        drv.close()


def _build_traces(
    bundle: ProjectBundle,
    ts: float,
    seed: int,
    n_random: int,
) -> list[tuple[str, list[tuple[float, float, float]]]]:
    s = bundle.spec
    vin = s.input.nom_v
    i_nom = s.output.nom_current_a
    i_short = s.protection.phase_one.current_a + s.protection.trip_current_a
    i_c2 = s.protection.class_two_current_a + s.output.nom_current_a
    i_c3 = s.protection.trip_current_a + s.output.nom_current_a
    v_short = 0.0

    ss_ticks = int(round(s.output.soft_start_s / ts))
    p1_ticks = int(round(s.protection.phase_one.duration_s / ts))
    p2_ticks = int(round(s.protection.phase_two.duration_s / ts))
    p3_ticks = int(round(s.protection.phase_three.duration_s / ts))
    latch_ticks = int(round(s.protection.latch_off_s / ts))
    det_ticks = int(round(s.protection.detection_window_s / ts))

    class1_full: list[tuple[float, float, float]] = []
    class1_full.extend([(i_nom, vin, vin)] * (ss_ticks + det_ticks + det_ticks))
    class1_full.extend([(i_short, vin, v_short)] * (det_ticks + 1))
    class1_full.extend([(s.protection.phase_one.current_a, vin, vin)] * p1_ticks)
    class1_full.extend([(s.protection.phase_two.current_a, vin, vin)] * p2_ticks)
    class1_full.extend([(s.protection.phase_three.current_a, vin, vin)] * p3_ticks)
    class1_full.extend([(0.0, vin, 0.0)] * (latch_ticks + ss_ticks + det_ticks))

    class2_trace = [(i_nom, vin, vin)] * (ss_ticks + det_ticks)
    class2_trace.extend([(i_c2, vin, vin)] * (det_ticks + 1))
    class2_trace.extend([(s.protection.phase_two.current_a, vin, vin)] * (p2_ticks + p3_ticks + det_ticks))

    class3_trace = [(i_nom, vin, vin)] * (ss_ticks + det_ticks)
    class3_trace.extend([(i_c3, vin, vin)] * (det_ticks + 1))
    class3_trace.extend([(s.protection.phase_three.current_a, vin, vin)] * (p3_ticks + det_ticks))

    glitch_trace = [(i_nom, vin, vin)] * (ss_ticks + det_ticks)
    glitch_trace.append((i_c3, vin, vin))
    glitch_trace.extend([(i_nom, vin, vin)] * (det_ticks + det_ticks))

    ss_short_trace = [(i_nom, vin, vin)] * det_ticks
    ss_short_trace.extend([(i_short, vin, v_short)] * (det_ticks + p1_ticks + p2_ticks))

    rng = random.Random(seed)
    levels = [0.0, i_nom, s.protection.release_current_a, i_c3, i_c2, i_short]
    rand_trace: list[tuple[float, float, float]] = []
    for _ in range(n_random):
        cur = rng.choice(levels)
        vo = v_short if cur >= i_short else vin
        rand_trace.append((cur, vin, vo))

    return [
        ("class1_full_60s_latch", class1_full),
        ("class2_85a", class2_trace),
        ("class3_45a", class3_trace),
        ("glitch_release", glitch_trace),
        ("soft_start_short", ss_short_trace),
        ("random_fuzz", rand_trace),
    ]
