from __future__ import annotations

import ctypes
import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from powersim.schema.models import ProjectBundle


class OcpConfigStruct(ctypes.Structure):
    _fields_ = [
        ("trip_current_a", ctypes.c_double),
        ("release_current_a", ctypes.c_double),
        ("detection_window_s", ctypes.c_double),
        ("classification_class_one_current_a", ctypes.c_double),
        ("classification_class_two_current_a", ctypes.c_double),
        ("classification_voltage_floor_v", ctypes.c_double),
        ("phase_one_current_a", ctypes.c_double),
        ("phase_one_duration_s", ctypes.c_double),
        ("phase_two_current_a", ctypes.c_double),
        ("phase_two_duration_s", ctypes.c_double),
        ("phase_three_current_a", ctypes.c_double),
        ("phase_three_duration_s", ctypes.c_double),
        ("recovery_release_time_s", ctypes.c_double),
        ("recovery_off_duration_s", ctypes.c_double),
        ("soft_start_duration_s", ctypes.c_double),
        ("maximum_duty", ctypes.c_double),
        ("sample_period_s", ctypes.c_double),
        ("output_capacitance_f", ctypes.c_double),
        ("proportional_gain", ctypes.c_double),
        ("integral_gain", ctypes.c_double),
        ("nominal_input_voltage_v", ctypes.c_double),
        ("minimum_input_voltage_v", ctypes.c_double),
        ("duty_saturation_tolerance", ctypes.c_double),
        ("mcu_quantize_enabled", ctypes.c_int),
        ("adc_bits", ctypes.c_int),
        ("adc_current_full_scale_a", ctypes.c_double),
        ("adc_voltage_full_scale_v", ctypes.c_double),
        ("pwm_bits", ctypes.c_int),
    ]


class OcpRegistersStruct(ctypes.Structure):
    _fields_ = [
        ("primed", ctypes.c_int),
        ("state", ctypes.c_int),
        ("phase", ctypes.c_int),
        ("fault_class", ctypes.c_int),
        ("trip_timer_s", ctypes.c_double),
        ("state_timer_s", ctypes.c_double),
        ("recovery_timer_s", ctypes.c_double),
        ("integrator", ctypes.c_double),
        ("duty", ctypes.c_double),
        ("prev_i_a", ctypes.c_double),
        ("prev_vin_v", ctypes.c_double),
        ("prev_vout_v", ctypes.c_double),
    ]


class OcpInputsStruct(ctypes.Structure):
    _fields_ = [
        ("i_meas_a", ctypes.c_double),
        ("vin_meas_v", ctypes.c_double),
        ("vout_meas_v", ctypes.c_double),
    ]


class OcpOutputsStruct(ctypes.Structure):
    _fields_ = [
        ("duty", ctypes.c_double),
        ("enable", ctypes.c_double),
        ("state", ctypes.c_double),
        ("phase", ctypes.c_double),
        ("iref_a", ctypes.c_double),
        ("i_att_a", ctypes.c_double),
    ]


_SHIM_SOURCE = """#include "ocp_control.h"

__declspec(dllexport) void ocp_c_init(OcpRegisters* regs) {
    ocp_init(regs);
}

__declspec(dllexport) void ocp_c_step(const OcpConfig* cfg, OcpRegisters* regs, const OcpInputs* in, OcpOutputs* out) {
    *out = ocp_step(cfg, regs, *in);
}

__declspec(dllexport) void ocp_c_run_steps(const OcpConfig* cfg, OcpRegisters* regs, const OcpInputs* in, OcpOutputs* out, int steps) {
    int i;
    for (i = 0; i < steps; ++i) {
        *out = ocp_step(cfg, regs, *in);
    }
}
"""


def _locate_compiler() -> Path | None:
    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidates.append(
            Path(local_app_data) / "AESIM_SIMBA" / "GCC_64_Compiler" / "GCC-64" / "bin" / "x86_64-w64-mingw32-gcc.exe"
        )
    candidates.append(
        Path.home() / "AppData" / "Local" / "AESIM_SIMBA" / "GCC_64_Compiler" / "GCC-64" / "bin" / "x86_64-w64-mingw32-gcc.exe"
    )
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    for tool in ("x86_64-w64-mingw32-gcc", "gcc", "clang"):
        resolved = shutil.which(tool)
        if resolved:
            return Path(resolved)
    return None


def _compile_sil_dll(
    firmware_dir: Path,
    cache_dir: Path,
    compiler: Path,
) -> tuple[Path | None, str]:
    header_path = firmware_dir / "ocp_control.h"
    source_path = firmware_dir / "ocp_control.c"
    if not header_path.is_file() or not source_path.is_file():
        return None, "missing firmware files in " + str(firmware_dir)

    digest_input = (
        header_path.read_bytes()
        + source_path.read_bytes()
        + _SHIM_SOURCE.encode("utf-8")
        + str(compiler).encode("utf-8")
    )
    digest = hashlib.sha256(digest_input).hexdigest()[:16]
    cache_dir.mkdir(parents=True, exist_ok=True)
    dll_path = cache_dir / f"ocp_sil_{digest}.dll"
    if dll_path.is_file():
        return dll_path, ""

    shim_path = cache_dir / f"ocp_shim_{digest}.c"
    shim_path.write_text(_SHIM_SOURCE, encoding="utf-8")
    tmp_dll = cache_dir / f".ocp_sil_{digest}.{os.getpid()}.tmp.dll"
    cmd = [
        str(compiler),
        "-shared",
        "-O2",
        "-std=c99",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-I",
        str(firmware_dir),
        str(source_path),
        str(shim_path),
        "-o",
        str(tmp_dll),
        "-lm",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    stderr_text = (proc.stderr or "").strip()
    if proc.returncode != 0 or stderr_text:
        if tmp_dll.exists():
            tmp_dll.unlink()
        return None, stderr_text or (proc.stdout or "").strip() or "compiler failed"
    os.replace(tmp_dll, dll_path)
    return dll_path, ""


def _build_config(bundle: ProjectBundle, quantize: bool) -> OcpConfigStruct:
    spec = bundle.spec
    elec = spec.electrical
    prot = spec.protection
    ctrl = spec.control
    ts = 1.0 / float(elec.control_update_frequency_hz)
    mcu = ctrl.mcu_quantization
    if mcu is not None:
        adc_bits = int(mcu.adc_bits)
        adc_i_fs = float(mcu.adc_current_full_scale_a)
        adc_v_fs = float(mcu.adc_voltage_full_scale_v)
        pwm_bits = int(mcu.pwm_bits)
    else:
        adc_bits = 12
        adc_i_fs = max(float(prot.classification_class_one_current_a), float(prot.phase_one_current_a)) * 2.0
        adc_v_fs = float(elec.maximum_input_voltage_v) * 2.0
        pwm_bits = 11
    return OcpConfigStruct(
        trip_current_a=float(prot.trip_current_a),
        release_current_a=float(prot.release_current_a),
        detection_window_s=float(prot.detection_window_s),
        classification_class_one_current_a=float(prot.classification_class_one_current_a),
        classification_class_two_current_a=float(prot.classification_class_two_current_a),
        classification_voltage_floor_v=float(prot.classification_voltage_floor_v),
        phase_one_current_a=float(prot.phase_one_current_a),
        phase_one_duration_s=float(prot.phase_one_duration_s),
        phase_two_current_a=float(prot.phase_two_current_a),
        phase_two_duration_s=float(prot.phase_two_duration_s),
        phase_three_current_a=float(prot.phase_three_current_a),
        phase_three_duration_s=float(prot.phase_three_duration_s),
        recovery_release_time_s=float(prot.recovery_release_time_s),
        recovery_off_duration_s=float(prot.recovery_off_duration_s),
        soft_start_duration_s=float(prot.soft_start_duration_s),
        maximum_duty=float(prot.maximum_duty),
        sample_period_s=ts,
        output_capacitance_f=float(spec.plant.output_capacitance_f),
        proportional_gain=float(ctrl.tuning.proportional_gain),
        integral_gain=float(ctrl.tuning.integral_gain),
        nominal_input_voltage_v=float(elec.nominal_input_voltage_v),
        minimum_input_voltage_v=float(elec.minimum_input_voltage_v),
        duty_saturation_tolerance=float(ctrl.duty_saturation_tolerance),
        mcu_quantize_enabled=1 if quantize else 0,
        adc_bits=adc_bits,
        adc_current_full_scale_a=adc_i_fs,
        adc_voltage_full_scale_v=adc_v_fs,
        pwm_bits=pwm_bits,
    )


class _SilSession:
    def __init__(self, lib: ctypes.CDLL, cfg: OcpConfigStruct) -> None:
        self.lib = lib
        self.cfg = cfg
        self.regs = OcpRegistersStruct()
        self.inp = OcpInputsStruct()
        self.out = OcpOutputsStruct()
        self.lib.ocp_c_init(ctypes.byref(self.regs))

    def step(self, i_a: float, vin_v: float, vout_v: float) -> tuple[int, int, float, float, float, float]:
        self.inp.i_meas_a = i_a
        self.inp.vin_meas_v = vin_v
        self.inp.vout_meas_v = vout_v
        self.lib.ocp_c_step(
            ctypes.byref(self.cfg),
            ctypes.byref(self.regs),
            ctypes.byref(self.inp),
            ctypes.byref(self.out),
        )
        return (
            int(round(self.out.state)),
            int(round(self.out.phase)),
            float(self.out.duty),
            float(self.out.enable),
            float(self.out.iref_a),
            float(self.out.i_att_a),
        )

    def run_steps(self, i_a: float, vin_v: float, vout_v: float, steps: int) -> tuple[int, int, float, float, float, float]:
        self.inp.i_meas_a = i_a
        self.inp.vin_meas_v = vin_v
        self.inp.vout_meas_v = vout_v
        self.lib.ocp_c_run_steps(
            ctypes.byref(self.cfg),
            ctypes.byref(self.regs),
            ctypes.byref(self.inp),
            ctypes.byref(self.out),
            int(steps),
        )
        return (
            int(round(self.out.state)),
            int(round(self.out.phase)),
            float(self.out.duty),
            float(self.out.enable),
            float(self.out.iref_a),
            float(self.out.i_att_a),
        )


def _load_library(dll_path: Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(dll_path))
    lib.ocp_c_init.argtypes = [ctypes.POINTER(OcpRegistersStruct)]
    lib.ocp_c_init.restype = None
    lib.ocp_c_step.argtypes = [
        ctypes.POINTER(OcpConfigStruct),
        ctypes.POINTER(OcpRegistersStruct),
        ctypes.POINTER(OcpInputsStruct),
        ctypes.POINTER(OcpOutputsStruct),
    ]
    lib.ocp_c_step.restype = None
    lib.ocp_c_run_steps.argtypes = [
        ctypes.POINTER(OcpConfigStruct),
        ctypes.POINTER(OcpRegistersStruct),
        ctypes.POINTER(OcpInputsStruct),
        ctypes.POINTER(OcpOutputsStruct),
        ctypes.c_int,
    ]
    lib.ocp_c_run_steps.restype = None
    return lib


def _prime(session: _SilSession, nom_i: float, nom_vin: float, ticks: int = 5) -> None:
    for _ in range(ticks):
        session.step(nom_i, nom_vin, nom_vin)


def _check_result(check_id: str, ok: bool, detail: str = "", **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": check_id,
        "name": check_id,
        "ok": ok,
        "detail": detail,
    }
    payload.update(extra)
    return payload


def _check_normal_passthrough(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    session = _SilSession(lib, cfg)
    nom_i = float(bundle.spec.electrical.nominal_output_current_a)
    nom_vin = float(bundle.spec.electrical.nominal_input_voltage_v)
    ok = True
    for _ in range(200):
        state, phase, duty, enable, _, _ = session.step(nom_i, nom_vin, nom_vin)
        if state != 0 or phase != 0 or duty != 1.0 or enable != 1.0:
            ok = False
            break
    return _check_result("normal_passthrough", ok, "steady nominal pass-through")


def _check_class_1(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    session = _SilSession(lib, cfg)
    elec = bundle.spec.electrical
    prot = bundle.spec.protection
    nom_i = float(elec.nominal_output_current_a)
    nom_vin = float(elec.nominal_input_voltage_v)
    ts = 1.0 / float(elec.control_update_frequency_hz)
    i_c1 = max(float(prot.classification_class_one_current_a), float(prot.phase_one_current_a)) + float(prot.trip_current_a)
    _prime(session, nom_i, nom_vin)
    total_ticks = int(round((float(prot.phase_one_duration_s) + float(prot.phase_two_duration_s) + float(prot.phase_three_duration_s)) / ts)) + 20
    seen_states: list[int] = []
    phase_iref: dict[int, set[float]] = {}
    last = (0, 0, 1.0, 1.0, 0.0, 0.0)
    for _ in range(total_ticks):
        last = session.step(i_c1, nom_vin, nom_vin)
        state, phase, _, _, iref, _ = last
        if not seen_states or seen_states[-1] != state:
            seen_states.append(state)
        phase_iref.setdefault(phase, set()).add(iref)
    ok = (
        1 in seen_states
        and 2 in seen_states
        and 3 in seen_states
        and 4 in seen_states
        and float(prot.phase_one_current_a) in phase_iref.get(1, set())
        and float(prot.phase_two_current_a) in phase_iref.get(2, set())
        and float(prot.phase_three_current_a) in phase_iref.get(3, set())
        and last[0] == 4
        and last[2] == 0.0
        and last[3] == 0.0
    )
    return _check_result("class_1_hard_short_sequence", ok, "states=" + str(seen_states), seen_states=seen_states)


def _check_class_2(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    session = _SilSession(lib, cfg)
    elec = bundle.spec.electrical
    prot = bundle.spec.protection
    nom_i = float(elec.nominal_output_current_a)
    nom_vin = float(elec.nominal_input_voltage_v)
    ts = 1.0 / float(elec.control_update_frequency_hz)
    i_c2 = 0.5 * (float(prot.classification_class_one_current_a) + float(prot.classification_class_two_current_a))
    _prime(session, nom_i, nom_vin)
    total_ticks = int(round((float(prot.detection_window_s) + float(prot.phase_two_duration_s) + float(prot.phase_three_duration_s)) / ts)) + 20
    seen_states: list[int] = []
    seen_phases: list[int] = []
    last = (0, 0, 1.0, 1.0, 0.0, 0.0)
    for _ in range(total_ticks):
        last = session.step(i_c2, nom_vin, nom_vin)
        state, phase = last[0], last[1]
        if not seen_states or seen_states[-1] != state:
            seen_states.append(state)
        if not seen_phases or seen_phases[-1] != phase:
            seen_phases.append(phase)
    ok = (
        1 in seen_states
        and 2 in seen_states
        and 3 in seen_states
        and 4 in seen_states
        and 2 in seen_phases
        and 3 in seen_phases
        and last[0] == 4
        and last[2] == 0.0
        and last[3] == 0.0
    )
    return _check_result("class_2_severe_overload_sequence", ok, "states=" + str(seen_states), seen_states=seen_states)


def _check_class_3(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    session = _SilSession(lib, cfg)
    elec = bundle.spec.electrical
    prot = bundle.spec.protection
    nom_i = float(elec.nominal_output_current_a)
    nom_vin = float(elec.nominal_input_voltage_v)
    ts = 1.0 / float(elec.control_update_frequency_hz)
    i_c3 = 0.5 * (float(prot.trip_current_a) + float(prot.classification_class_two_current_a))
    _prime(session, nom_i, nom_vin)
    total_ticks = int(round((float(prot.detection_window_s) + float(prot.phase_three_duration_s)) / ts)) + 20
    seen_states: list[int] = []
    seen_phases: set[int] = set()
    last = (0, 0, 1.0, 1.0, 0.0, 0.0)
    for _ in range(total_ticks):
        last = session.step(i_c3, nom_vin, nom_vin)
        state, phase = last[0], last[1]
        if not seen_states or seen_states[-1] != state:
            seen_states.append(state)
        seen_phases.add(phase)
    ok = (
        1 in seen_states
        and 2 not in seen_states
        and 3 in seen_states
        and 4 in seen_states
        and 2 not in seen_phases
        and 3 in seen_phases
        and last[0] == 4
        and last[2] == 0.0
        and last[3] == 0.0
    )
    return _check_result("class_3_moderate_overload_sequence", ok, "states=" + str(seen_states), seen_states=seen_states)


def _check_recovery_pending(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    session = _SilSession(lib, cfg)
    elec = bundle.spec.electrical
    prot = bundle.spec.protection
    nom_i = float(elec.nominal_output_current_a)
    nom_vin = float(elec.nominal_input_voltage_v)
    ts = 1.0 / float(elec.control_update_frequency_hz)
    i_c3 = 0.5 * (float(prot.trip_current_a) + float(prot.classification_class_two_current_a))
    i_clear = 0.5 * float(prot.release_current_a)
    _prime(session, nom_i, nom_vin)
    det_ticks = int(round(float(prot.detection_window_s) / ts)) + 4
    for _ in range(det_ticks):
        session.step(i_c3, nom_vin, nom_vin)
    entered_pending = False
    reached_latchoff = False
    total_ticks = int(round((float(prot.phase_three_duration_s) + float(prot.recovery_release_time_s)) / ts)) + 20
    for _ in range(total_ticks):
        state, _, _, _, _, _ = session.step(i_clear, nom_vin, nom_vin)
        if state == 5:
            entered_pending = True
        if state == 4:
            reached_latchoff = True
            break
    ok = entered_pending and reached_latchoff
    return _check_result(
        "recovery_pending_qualification",
        ok,
        f"pending={entered_pending} latchoff={reached_latchoff}",
        entered_pending=entered_pending,
        reached_latchoff=reached_latchoff,
    )


def _drive_to_latchoff(session: _SilSession, bundle: ProjectBundle) -> bool:
    elec = bundle.spec.electrical
    prot = bundle.spec.protection
    nom_i = float(elec.nominal_output_current_a)
    nom_vin = float(elec.nominal_input_voltage_v)
    ts = 1.0 / float(elec.control_update_frequency_hz)
    i_c3 = 0.5 * (float(prot.trip_current_a) + float(prot.classification_class_two_current_a))
    _prime(session, nom_i, nom_vin)
    total_ticks = int(round((float(prot.detection_window_s) + float(prot.phase_three_duration_s)) / ts)) + 20
    for _ in range(total_ticks):
        state, _, _, _, _, _ = session.step(i_c3, nom_vin, nom_vin)
        if state == 4:
            return True
    return False


def _check_latchoff_and_softstart(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    elec = bundle.spec.electrical
    prot = bundle.spec.protection
    nom_i = float(elec.nominal_output_current_a)
    nom_vin = float(elec.nominal_input_voltage_v)
    ts = 1.0 / float(elec.control_update_frequency_hz)
    dwell_ticks = int(round(float(prot.recovery_off_duration_s) / ts))
    ss_ticks = int(round(float(prot.soft_start_duration_s) / ts))
    dmax = float(prot.maximum_duty)

    session_a = _SilSession(lib, cfg)
    if not _drive_to_latchoff(session_a, bundle):
        return _check_result("latchoff_dwell_and_softstart", False, "failed_to_latchoff")

    pre_dwell = session_a.run_steps(nom_i, nom_vin, nom_vin, max(1, dwell_ticks - 2))
    stayed_latchoff = pre_dwell[0] == 4 and pre_dwell[2] == 0.0 and pre_dwell[3] == 0.0

    entered_softstart = False
    for _ in range(6):
        state, _, _, _, _, _ = session_a.step(nom_i, nom_vin, nom_vin)
        if state == 6:
            entered_softstart = True
            break

    soft_duties: list[float] = []
    returned_normal = False
    normal_duty = 0.0
    for _ in range(ss_ticks + 10):
        state, _, duty, enable, _, _ = session_a.step(nom_i, nom_vin, nom_vin)
        if state == 6:
            soft_duties.append(duty)
        elif state == 0 and enable == 1.0:
            returned_normal = True
            _, _, normal_duty, _, _, _ = session_a.step(nom_i, nom_vin, nom_vin)
            break

    monotonic_ramp = len(soft_duties) >= 2 and all(
        soft_duties[idx] <= soft_duties[idx + 1] and 0.0 <= soft_duties[idx] <= dmax
        for idx in range(len(soft_duties) - 1)
    )

    session_b = _SilSession(lib, cfg)
    retrip_ok = False
    if _drive_to_latchoff(session_b, bundle):
        session_b.run_steps(nom_i, nom_vin, nom_vin, max(1, dwell_ticks - 2))
        in_ss = False
        for _ in range(6):
            state, _, _, _, _, _ = session_b.step(nom_i, nom_vin, nom_vin)
            if state == 6:
                in_ss = True
                break
        if in_ss:
            session_b.step(nom_i, nom_vin, nom_vin)
            i_fault = 0.5 * (float(prot.trip_current_a) + float(prot.classification_class_two_current_a))
            session_b.step(i_fault, nom_vin, nom_vin)
            re_state, _, _, _, _, _ = session_b.step(i_fault, nom_vin, nom_vin)
            retrip_ok = re_state == 1

    ok = stayed_latchoff and entered_softstart and monotonic_ramp and returned_normal and normal_duty == 1.0 and retrip_ok
    return _check_result(
        "latchoff_dwell_and_softstart",
        ok,
        f"dwell_ticks={dwell_ticks} softstart={entered_softstart} ramp={monotonic_ramp} normal={returned_normal} retrip={retrip_ok}",
        dwell_ticks=dwell_ticks,
        stayed_latchoff=stayed_latchoff,
        entered_softstart=entered_softstart,
        monotonic_ramp=monotonic_ramp,
        returned_normal=returned_normal,
        retrip_ok=retrip_ok,
    )


def _check_mcu_quantized_tier(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=True)
    session = _SilSession(lib, cfg)
    elec = bundle.spec.electrical
    prot = bundle.spec.protection
    nom_i = float(elec.nominal_output_current_a)
    nom_vin = float(elec.nominal_input_voltage_v)
    ts = 1.0 / float(elec.control_update_frequency_hz)
    dmax = float(prot.maximum_duty)
    pwm_step = 1.0 / float((1 << int(cfg.pwm_bits)) - 1)
    i_c3 = 0.5 * (float(prot.trip_current_a) + float(prot.classification_class_two_current_a))

    duties_normal: list[float] = []
    duties_limiting: list[float] = []
    for _ in range(20):
        _, _, duty, _, _, _ = session.step(nom_i, nom_vin, nom_vin)
        duties_normal.append(duty)

    seen_states: set[int] = set()
    entered_limiting = False
    total_ticks = int(round((float(prot.detection_window_s) + float(prot.phase_three_duration_s)) / ts)) + 20
    for _ in range(total_ticks):
        state, _, duty, _, _, _ = session.step(i_c3, nom_vin, nom_vin)
        seen_states.add(state)
        if state in {1, 2, 3}:
            if entered_limiting:
                duties_limiting.append(duty)
            entered_limiting = True

    steps = float((1 << int(cfg.pwm_bits)) - 1)
    tol = float(bundle.spec.control.duty_saturation_tolerance)
    normal_ok = all(0.0 <= d <= 1.0 for d in duties_normal)
    limiting_ok = bool(duties_limiting) and all(0.0 <= d <= dmax + pwm_step for d in duties_limiting)
    quantized_ok = all(abs(d * steps - round(d * steps)) <= tol for d in duties_normal + duties_limiting)
    ok = normal_ok and limiting_ok and quantized_ok and 1 in seen_states and 3 in seen_states and 4 in seen_states
    return _check_result("mcu_quantized_tier", ok, f"states={sorted(seen_states)} samples={len(duties_limiting)}")


def verify_sil_firmware(bundle: ProjectBundle, scratch_dir: Path) -> dict[str, Any]:
    compiler = _locate_compiler()
    if compiler is None:
        return {
            "ok": False,
            "stage": "locate_compiler",
            "stderr": "MinGW GCC / C compiler not found",
            "checks": [],
        }

    firmware_dir = bundle.root / "firmware"
    cache_dir = Path(scratch_dir) / "sil_cache"
    dll_path, stderr_text = _compile_sil_dll(firmware_dir, cache_dir, compiler)
    if dll_path is None:
        return {
            "ok": False,
            "stage": "compile",
            "compiler": str(compiler),
            "stderr": stderr_text,
            "checks": [],
        }

    lib = _load_library(dll_path)
    checks = [
        _check_normal_passthrough(lib, bundle),
        _check_class_1(lib, bundle),
        _check_class_2(lib, bundle),
        _check_class_3(lib, bundle),
        _check_recovery_pending(lib, bundle),
        _check_latchoff_and_softstart(lib, bundle),
        _check_mcu_quantized_tier(lib, bundle),
    ]
    all_passed = all(bool(item["ok"]) for item in checks)
    return {
        "ok": all_passed,
        "compiler": str(compiler),
        "dll": str(dll_path),
        "checks": checks,
    }
