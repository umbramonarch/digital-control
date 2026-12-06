from __future__ import annotations

import ctypes
from pathlib import Path
from typing import Any

from powersim.schema.models import ProjectBundle
from powersim.sil.compiler import check_result, compile_sil_dll


class SbbConfigStruct(ctypes.Structure):
    _fields_ = [
        ("switching_frequency_hz", ctypes.c_double),
        ("sample_period_s", ctypes.c_double),
        ("bus_nominal_voltage_v", ctypes.c_double),
        ("bus_min_voltage_v", ctypes.c_double),
        ("bus_max_voltage_v", ctypes.c_double),
        ("battery_nominal_voltage_v", ctypes.c_double),
        ("battery_min_voltage_v", ctypes.c_double),
        ("battery_max_voltage_v", ctypes.c_double),
        ("charge_voltage_target_v", ctypes.c_double),
        ("charge_current_limit_a", ctypes.c_double),
        ("discharge_voltage_target_v", ctypes.c_double),
        ("discharge_current_limit_a", ctypes.c_double),
        ("minimum_duty", ctypes.c_double),
        ("maximum_duty", ctypes.c_double),
        ("buck_boost_transition_margin", ctypes.c_double),
        ("voltage_kp", ctypes.c_double),
        ("voltage_ki", ctypes.c_double),
        ("current_kp", ctypes.c_double),
        ("current_ki", ctypes.c_double),
        ("duty_saturation_tolerance", ctypes.c_double),
        ("mcu_quantize_enabled", ctypes.c_int),
        ("adc_bits", ctypes.c_int),
        ("adc_current_full_scale_a", ctypes.c_double),
        ("adc_voltage_full_scale_v", ctypes.c_double),
        ("pwm_bits", ctypes.c_int),
    ]


class SbbRegistersStruct(ctypes.Structure):
    _fields_ = [
        ("initialized", ctypes.c_int),
        ("mode", ctypes.c_int),
        ("region", ctypes.c_int),
        ("v_integrator", ctypes.c_double),
        ("i_integrator", ctypes.c_double),
        ("duty_buck", ctypes.c_double),
        ("duty_boost", ctypes.c_double),
        ("prev_vbus_v", ctypes.c_double),
        ("prev_vbat_v", ctypes.c_double),
        ("prev_il_a", ctypes.c_double),
    ]


class SbbInputsStruct(ctypes.Structure):
    _fields_ = [
        ("vbus_v", ctypes.c_double),
        ("vbat_v", ctypes.c_double),
        ("il_a", ctypes.c_double),
        ("ibus_a", ctypes.c_double),
        ("ibat_a", ctypes.c_double),
        ("mode_cmd", ctypes.c_double),
        ("enable_cmd", ctypes.c_double),
    ]


class SbbOutputsStruct(ctypes.Structure):
    _fields_ = [
        ("duty_buck", ctypes.c_double),
        ("duty_boost", ctypes.c_double),
        ("enable", ctypes.c_double),
        ("mode", ctypes.c_double),
        ("region", ctypes.c_double),
        ("iref_a", ctypes.c_double),
    ]


_SHIM_SOURCE = """#include "sbb_control.h"

__declspec(dllexport) void sbb_c_init(SbbRegisters* regs) {
    sbb_init(regs);
}

__declspec(dllexport) void sbb_c_step(const SbbConfig* cfg, SbbRegisters* regs, const SbbInputs* in, SbbOutputs* out) {
    *out = sbb_step(cfg, regs, *in);
}

__declspec(dllexport) void sbb_c_run_steps(const SbbConfig* cfg, SbbRegisters* regs, const SbbInputs* in, SbbOutputs* out, int steps) {
    int i;
    for (i = 0; i < steps; ++i) {
        *out = sbb_step(cfg, regs, *in);
    }
}
"""


def _build_config(bundle: ProjectBundle, quantize: bool) -> SbbConfigStruct:
    spec = bundle.spec
    elec = spec.electrical
    bus = elec.dc_bus
    bat = elec.battery
    ctrl = spec.control
    ts = 1.0 / float(elec.control_update_frequency_hz)
    charge_v = float(bat.float_voltage_v if bat.float_voltage_v is not None else bat.nominal_voltage_v)
    charge_i = float(bat.max_charge_current_a if bat.max_charge_current_a is not None else (bat.nominal_current_a or 1.0))
    discharge_v = float(bus.nominal_voltage_v)
    discharge_i = float(bus.max_discharge_current_a if bus.max_discharge_current_a is not None else (bus.nominal_current_a or 1.0))
    mcu = ctrl.mcu_quantization
    if mcu is not None:
        adc_bits = int(mcu.adc_bits)
        adc_i_fs = float(mcu.adc_current_full_scale_a)
        adc_v_fs = float(mcu.adc_voltage_full_scale_v)
        pwm_bits = int(mcu.pwm_bits)
    else:
        adc_bits = 12
        adc_i_fs = max(charge_i, discharge_i) * 2.0
        adc_v_fs = max(float(bus.max_voltage_v), float(bat.max_voltage_v)) * 2.0
        pwm_bits = 11
    return SbbConfigStruct(
        switching_frequency_hz=float(elec.switching_frequency_hz),
        sample_period_s=ts,
        bus_nominal_voltage_v=float(bus.nominal_voltage_v),
        bus_min_voltage_v=float(bus.min_voltage_v),
        bus_max_voltage_v=float(bus.max_voltage_v),
        battery_nominal_voltage_v=float(bat.nominal_voltage_v),
        battery_min_voltage_v=float(bat.min_voltage_v),
        battery_max_voltage_v=float(bat.max_voltage_v),
        charge_voltage_target_v=charge_v,
        charge_current_limit_a=charge_i,
        discharge_voltage_target_v=discharge_v,
        discharge_current_limit_a=discharge_i,
        minimum_duty=float(ctrl.minimum_duty),
        maximum_duty=float(ctrl.maximum_duty),
        buck_boost_transition_margin=float(ctrl.buck_boost_transition_margin),
        voltage_kp=float(ctrl.tuning.voltage_kp),
        voltage_ki=float(ctrl.tuning.voltage_ki),
        current_kp=float(ctrl.tuning.current_kp),
        current_ki=float(ctrl.tuning.current_ki),
        duty_saturation_tolerance=float(ctrl.duty_saturation_tolerance),
        mcu_quantize_enabled=1 if quantize else 0,
        adc_bits=adc_bits,
        adc_current_full_scale_a=adc_i_fs,
        adc_voltage_full_scale_v=adc_v_fs,
        pwm_bits=pwm_bits,
    )


class _SilSession:
    def __init__(self, lib: ctypes.CDLL, cfg: SbbConfigStruct) -> None:
        self.lib = lib
        self.cfg = cfg
        self.regs = SbbRegistersStruct()
        self.inp = SbbInputsStruct()
        self.out = SbbOutputsStruct()
        self.lib.sbb_c_init(ctypes.byref(self.regs))

    def step(
        self,
        vbus_v: float,
        vbat_v: float,
        il_a: float,
        ibus_a: float,
        ibat_a: float,
        mode_cmd: float,
        enable_cmd: float,
    ) -> tuple[float, float, float, int, int, float]:
        self.inp.vbus_v = vbus_v
        self.inp.vbat_v = vbat_v
        self.inp.il_a = il_a
        self.inp.ibus_a = ibus_a
        self.inp.ibat_a = ibat_a
        self.inp.mode_cmd = mode_cmd
        self.inp.enable_cmd = enable_cmd
        self.lib.sbb_c_step(
            ctypes.byref(self.cfg),
            ctypes.byref(self.regs),
            ctypes.byref(self.inp),
            ctypes.byref(self.out),
        )
        return (
            float(self.out.duty_buck),
            float(self.out.duty_boost),
            float(self.out.enable),
            int(round(self.out.mode)),
            int(round(self.out.region)),
            float(self.out.iref_a),
        )


def _load_library(dll_path: Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(dll_path))
    lib.sbb_c_init.argtypes = [ctypes.POINTER(SbbRegistersStruct)]
    lib.sbb_c_init.restype = None
    lib.sbb_c_step.argtypes = [
        ctypes.POINTER(SbbConfigStruct),
        ctypes.POINTER(SbbRegistersStruct),
        ctypes.POINTER(SbbInputsStruct),
        ctypes.POINTER(SbbOutputsStruct),
    ]
    lib.sbb_c_step.restype = None
    lib.sbb_c_run_steps.argtypes = [
        ctypes.POINTER(SbbConfigStruct),
        ctypes.POINTER(SbbRegistersStruct),
        ctypes.POINTER(SbbInputsStruct),
        ctypes.POINTER(SbbOutputsStruct),
        ctypes.c_int,
    ]
    lib.sbb_c_run_steps.restype = None
    return lib


def _check_disabled_safe_state(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    session = _SilSession(lib, cfg)
    vbus = float(bundle.spec.electrical.dc_bus.nominal_voltage_v)
    vbat = float(bundle.spec.electrical.battery.nominal_voltage_v)
    ok = True
    for _ in range(20):
        d_buck, d_boost, en, mode, region, _ = session.step(vbus, vbat, 0.0, 0.0, 0.0, 1.0, 0.0)
        if d_buck != 0.0 or d_boost != 0.0 or en != 0.0 or mode != 0 or region != 0:
            ok = False
            break
    return check_result("disabled_safe_state", ok, "enable_cmd=0 forces zero duties and idle mode")


def _check_charge_regions(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    bus = bundle.spec.electrical.dc_bus
    bat = bundle.spec.electrical.battery
    dmax = float(bundle.spec.control.maximum_duty)
    ichg = float(cfg.charge_current_limit_a) * 0.5
    vbat_hi = float(bat.max_charge_voltage_v if bat.max_charge_voltage_v is not None else bat.max_voltage_v)

    cases = (
        ("buck", float(bus.max_voltage_v), float(bat.min_voltage_v), 1),
        ("buck_boost", float(bus.nominal_voltage_v), float(bat.nominal_voltage_v), 2),
        ("boost", float(bus.min_voltage_v), vbat_hi, 3),
    )
    details: list[str] = []
    ok = True
    for label, vbus_v, vbat_v, expected_region in cases:
        session = _SilSession(lib, cfg)
        last = (0.0, 0.0, 0.0, 0, 0, 0.0)
        for _ in range(50):
            last = session.step(vbus_v, vbat_v, ichg, ichg, ichg, 1.0, 1.0)
        d_buck, d_boost, en, mode, region, _ = last
        case_ok = (
            en == 1.0
            and mode == 1
            and region == expected_region
            and 0.0 <= d_buck <= dmax
            and 0.0 <= d_boost <= dmax
            and (d_boost == 0.0 if expected_region == 1 else True)
            and (d_boost > 0.0 if expected_region == 3 else True)
        )
        ok = ok and case_ok
        details.append(f"{label}:reg={region},db={d_buck:.3f},dbo={d_boost:.3f}")
    return check_result("charge_operating_regions", ok, "; ".join(details))


def _check_discharge_regions(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=False)
    bus = bundle.spec.electrical.dc_bus
    bat = bundle.spec.electrical.battery
    dmax = float(bundle.spec.control.maximum_duty)
    idis = float(cfg.discharge_current_limit_a) * 0.5

    cases = (
        ("buck", float(bus.min_voltage_v), float(bat.max_voltage_v), 1),
        ("buck_boost", float(bus.nominal_voltage_v), float(bat.nominal_voltage_v), 2),
        ("boost", float(bus.max_voltage_v), float(bat.min_voltage_v), 3),
    )
    details: list[str] = []
    ok = True
    for label, vbus_v, vbat_v, expected_region in cases:
        session = _SilSession(lib, cfg)
        last = (0.0, 0.0, 0.0, 0, 0, 0.0)
        for _ in range(50):
            last = session.step(vbus_v, vbat_v, -idis, -idis, -idis, 2.0, 1.0)
        d_buck, d_boost, en, mode, region, _ = last
        case_ok = (
            en == 1.0
            and mode == 2
            and region == expected_region
            and 0.0 <= d_buck <= dmax
            and 0.0 <= d_boost <= dmax
            and (d_boost == 0.0 if expected_region == 1 else True)
            and (d_boost > 0.0 if expected_region == 3 else True)
        )
        ok = ok and case_ok
        details.append(f"{label}:reg={region},db={d_buck:.3f},dbo={d_boost:.3f}")
    return check_result("discharge_operating_regions", ok, "; ".join(details))


def _check_mcu_quantized_tier(lib: ctypes.CDLL, bundle: ProjectBundle) -> dict[str, Any]:
    cfg = _build_config(bundle, quantize=True)
    session = _SilSession(lib, cfg)
    bus = bundle.spec.electrical.dc_bus
    bat = bundle.spec.electrical.battery
    dmax = float(bundle.spec.control.maximum_duty)
    tol = float(bundle.spec.control.duty_saturation_tolerance)
    steps = float((1 << int(cfg.pwm_bits)) - 1)
    pwm_step = 1.0 / steps
    samples: list[float] = []
    for _ in range(40):
        d_buck, d_boost, _, _, _, _ = session.step(
            float(bus.nominal_voltage_v),
            float(bat.nominal_voltage_v),
            float(cfg.charge_current_limit_a) * 0.5,
            float(cfg.charge_current_limit_a) * 0.5,
            float(cfg.charge_current_limit_a) * 0.5,
            1.0,
            1.0,
        )
        samples.append(d_buck)
        samples.append(d_boost)
    bounded = all(0.0 <= d <= dmax + pwm_step for d in samples)
    quantized = all(abs(d * steps - round(d * steps)) <= tol for d in samples)
    ok = bounded and quantized
    return check_result("mcu_quantized_tier", ok, f"samples={len(samples)} pwm_bits={cfg.pwm_bits}")


def verify_sbb_control_sil(
    bundle: ProjectBundle,
    scratch_dir: Path,
    compiler: Path,
) -> dict[str, Any]:
    firmware_dir = bundle.root / "firmware"
    cache_dir = Path(scratch_dir) / "sil_cache"
    dll_path, stderr_text = compile_sil_dll(
        firmware_dir,
        "sbb_control.h",
        "sbb_control.c",
        _SHIM_SOURCE,
        "sbb_sil",
        cache_dir,
        compiler,
    )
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
        _check_disabled_safe_state(lib, bundle),
        _check_charge_regions(lib, bundle),
        _check_discharge_regions(lib, bundle),
        _check_mcu_quantized_tier(lib, bundle),
    ]
    all_passed = all(bool(item["ok"]) for item in checks)
    return {
        "ok": all_passed,
        "target": "sbb_control",
        "compiler": str(compiler),
        "dll": str(dll_path),
        "checks": checks,
    }
