from __future__ import annotations

import ctypes
from pathlib import Path
from typing import Any

from powersim.datasheets.loader import load_datasheet
from powersim.datasheets.query import find_specs
from powersim.schema.models import ProjectBundle
from powersim.sil.compiler import check_result, compile_sil_dll


class UpsOcpConfigStruct(ctypes.Structure):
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
        ("battery_foldback_enabled", ctypes.c_int),
        ("sbb_inductor_ocp_wca_a", ctypes.c_double),
        ("sbb_foldback_efficiency", ctypes.c_double),
        ("sbb_foldback_margin_factor", ctypes.c_double),
        ("aux_power_reserve_w", ctypes.c_double),
        ("vbus_droop_start_v", ctypes.c_double),
        ("vbus_droop_floor_v", ctypes.c_double),
        ("vbus_droop_min_scale", ctypes.c_double),
        ("buck_sync_loss_v", ctypes.c_double),
        ("vout_filter_alpha", ctypes.c_double),
        ("mains_present_threshold_v", ctypes.c_double),
        ("mcu_quantize_enabled", ctypes.c_int),
        ("adc_bits", ctypes.c_int),
        ("adc_current_full_scale_a", ctypes.c_double),
        ("adc_voltage_full_scale_v", ctypes.c_double),
        ("pwm_bits", ctypes.c_int),
        ("mains_present_hysteresis_v", ctypes.c_double),
        ("recovery_pending_clear_time_s", ctypes.c_double),
    ]


class UpsOcpRegistersStruct(ctypes.Structure):
    _fields_ = [
        ("primed", ctypes.c_int),
        ("mains_present", ctypes.c_int),
        ("state", ctypes.c_int),
        ("phase", ctypes.c_int),
        ("fault_class", ctypes.c_int),
        ("trip_timer_s", ctypes.c_double),
        ("state_timer_s", ctypes.c_double),
        ("recovery_timer_s", ctypes.c_double),
        ("integrator", ctypes.c_double),
        ("duty", ctypes.c_double),
        ("prev_i_a", ctypes.c_double),
        ("prev_vbus_v", ctypes.c_double),
        ("prev_vout_v", ctypes.c_double),
        ("vout_filt_v", ctypes.c_double),
    ]


class UpsOcpInputsStruct(ctypes.Structure):
    _fields_ = [
        ("i_meas_a", ctypes.c_double),
        ("vbus_meas_v", ctypes.c_double),
        ("vout_meas_v", ctypes.c_double),
        ("vbat_meas_v", ctypes.c_double),
        ("v_mains_sense_v", ctypes.c_double),
        ("v_imon_v", ctypes.c_double),
        ("v_nflt_v", ctypes.c_double),
    ]


class UpsOcpOutputsStruct(ctypes.Structure):
    _fields_ = [
        ("duty", ctypes.c_double),
        ("enable", ctypes.c_double),
        ("state", ctypes.c_double),
        ("phase", ctypes.c_double),
        ("iref_a", ctypes.c_double),
        ("i_att_a", ctypes.c_double),
        ("dtrk_sel", ctypes.c_double),
        ("sync_active", ctypes.c_double),
    ]


_UPS_SHIM_SOURCE = """#include "dc_ups_sscb_control.h"

__declspec(dllexport) void ups_ocp_c_init(UpsOcpRegisters* regs) {
    ups_ocp_init(regs);
}

__declspec(dllexport) void ups_ocp_c_step(const UpsOcpConfig* cfg, UpsOcpRegisters* regs, const UpsOcpInputs* in, UpsOcpOutputs* out) {
    *out = ups_ocp_step(cfg, regs, *in);
}

__declspec(dllexport) void ups_ocp_c_run_steps(const UpsOcpConfig* cfg, UpsOcpRegisters* regs, const UpsOcpInputs* in, UpsOcpOutputs* out, int steps) {
    int i;
    for (i = 0; i < steps; ++i) {
        *out = ups_ocp_step(cfg, regs, *in);
    }
}
"""

_LM_R2D_SHIM_SOURCE = """#include "lm51770_core.h"

__declspec(dllexport) int lm51770_c_decode_cfg_r2d(double r_cfg_ohm) {
    return lm51770_decode_cfg_r2d(r_cfg_ohm);
}
"""


def _build_ups_config(bundle: ProjectBundle, quantize: bool) -> UpsOcpConfigStruct:
    spec = bundle.spec
    elec = spec.electrical
    prot = spec.protection
    ctrl = spec.control
    ts = 1.0 / float(elec.control_update_frequency_hz)
    mq = ctrl.mcu_quantization
    adc_bits = int(mq.adc_bits) if mq is not None else 12
    adc_i_fs = float(mq.adc_current_full_scale_a) if mq is not None else float(elec.buck_nominal_output_current_a)
    adc_v_fs = float(mq.adc_voltage_full_scale_v) if mq is not None else float(elec.dc_bus.max_voltage_v)
    pwm_bits = int(mq.pwm_bits) if mq is not None else 11
    return UpsOcpConfigStruct(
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
        output_capacitance_f=float(spec.plant.buck_output_capacitance_f),
        proportional_gain=float(ctrl.tuning.proportional_gain),
        integral_gain=float(ctrl.tuning.integral_gain),
        nominal_input_voltage_v=float(elec.dc_bus.nominal_voltage_v),
        minimum_input_voltage_v=float(elec.dc_bus.min_voltage_v),
        duty_saturation_tolerance=float(ctrl.duty_saturation_tolerance),
        battery_foldback_enabled=1 if prot.battery_foldback_enabled else 0,
        sbb_inductor_ocp_wca_a=float(prot.sbb_inductor_ocp_wca_a),
        sbb_foldback_efficiency=float(prot.sbb_foldback_efficiency),
        sbb_foldback_margin_factor=float(prot.sbb_foldback_margin_factor),
        aux_power_reserve_w=float(prot.aux_power_reserve_w),
        vbus_droop_start_v=float(prot.vbus_droop_start_v),
        vbus_droop_floor_v=float(prot.vbus_droop_floor_v),
        vbus_droop_min_scale=float(prot.vbus_droop_min_scale),
        buck_sync_loss_v=float(prot.buck_sync_loss_v),
        vout_filter_alpha=float(prot.vout_filter_alpha),
        mains_present_threshold_v=float(prot.mains_present_threshold_v),
        mcu_quantize_enabled=1 if quantize else 0,
        adc_bits=adc_bits,
        adc_current_full_scale_a=adc_i_fs,
        adc_voltage_full_scale_v=adc_v_fs,
        pwm_bits=pwm_bits,
        mains_present_hysteresis_v=float(prot.mains_present_hysteresis_v),
        recovery_pending_clear_time_s=float(prot.recovery_pending_clear_time_s),
    )


class _UpsSilSession:
    def __init__(self, lib: ctypes.CDLL, cfg: UpsOcpConfigStruct) -> None:
        self.lib = lib
        self.cfg = cfg
        self.regs = UpsOcpRegistersStruct()
        self.inp = UpsOcpInputsStruct()
        self.out = UpsOcpOutputsStruct()
        self.lib.ups_ocp_c_init(ctypes.byref(self.regs))

    def step(
        self,
        i_a: float,
        vbus_v: float,
        vout_v: float,
        vbat_v: float,
        v_mains_v: float,
        v_imon_v: float = 0.0,
        v_nflt_v: float = 1.0,
    ) -> tuple[int, int, float, float, float, float, int, int]:
        self.inp.i_meas_a = i_a
        self.inp.vbus_meas_v = vbus_v
        self.inp.vout_meas_v = vout_v
        self.inp.vbat_meas_v = vbat_v
        self.inp.v_mains_sense_v = v_mains_v
        self.inp.v_imon_v = v_imon_v
        self.inp.v_nflt_v = v_nflt_v
        self.lib.ups_ocp_c_step(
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
            int(round(self.out.dtrk_sel)),
            int(round(self.out.sync_active)),
        )

    def run_steps(
        self,
        i_a: float,
        vbus_v: float,
        vout_v: float,
        vbat_v: float,
        v_mains_v: float,
        steps: int,
    ) -> tuple[int, int, float, float, float, float, int, int]:
        self.inp.i_meas_a = i_a
        self.inp.vbus_meas_v = vbus_v
        self.inp.vout_meas_v = vout_v
        self.inp.vbat_meas_v = vbat_v
        self.inp.v_mains_sense_v = v_mains_v
        self.inp.v_imon_v = 0.0
        self.inp.v_nflt_v = 1.0
        self.lib.ups_ocp_c_run_steps(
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
            int(round(self.out.dtrk_sel)),
            int(round(self.out.sync_active)),
        )


def _load_ups_library(dll_path: Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(dll_path))
    lib.ups_ocp_c_init.argtypes = [ctypes.POINTER(UpsOcpRegistersStruct)]
    lib.ups_ocp_c_init.restype = None
    lib.ups_ocp_c_step.argtypes = [
        ctypes.POINTER(UpsOcpConfigStruct),
        ctypes.POINTER(UpsOcpRegistersStruct),
        ctypes.POINTER(UpsOcpInputsStruct),
        ctypes.POINTER(UpsOcpOutputsStruct),
    ]
    lib.ups_ocp_c_step.restype = None
    lib.ups_ocp_c_run_steps.argtypes = [
        ctypes.POINTER(UpsOcpConfigStruct),
        ctypes.POINTER(UpsOcpRegistersStruct),
        ctypes.POINTER(UpsOcpInputsStruct),
        ctypes.POINTER(UpsOcpOutputsStruct),
        ctypes.c_int,
    ]
    lib.ups_ocp_c_run_steps.restype = None
    return lib


def verify_ups_sscb_sil(
    bundle: ProjectBundle,
    scratch_dir: Path,
    compiler: Path,
) -> dict[str, Any]:
    firmware_dir = bundle.root / "firmware"
    cache_dir = Path(scratch_dir) / "sil_cache"
    dll_path, stderr_text = compile_sil_dll(
        firmware_dir,
        "dc_ups_sscb_control.h",
        "dc_ups_sscb_control.c",
        _UPS_SHIM_SOURCE,
        "ups_ocp_sil",
        cache_dir,
        compiler,
    )
    if dll_path is None:
        return {
            "ok": False,
            "stage": "compile_ups_ocp",
            "compiler": str(compiler),
            "stderr": stderr_text,
            "checks": [],
        }

    lm_dll_path, lm_stderr = compile_sil_dll(
        firmware_dir,
        "lm51770_core.h",
        "lm51770_core.c",
        _LM_R2D_SHIM_SOURCE,
        "lm51770_r2d_sil",
        cache_dir,
        compiler,
    )
    if lm_dll_path is None:
        return {
            "ok": False,
            "stage": "compile_lm51770",
            "compiler": str(compiler),
            "stderr": lm_stderr,
            "checks": [],
        }

    lib = _load_ups_library(dll_path)
    lm_lib = ctypes.CDLL(str(lm_dll_path))
    lm_lib.lm51770_c_decode_cfg_r2d.argtypes = [ctypes.c_double]
    lm_lib.lm51770_c_decode_cfg_r2d.restype = ctypes.c_int

    spec = bundle.spec
    elec = spec.electrical
    prot = spec.protection
    nom_i = float(elec.buck_nominal_output_current_a)
    vbus_nom = float(elec.dc_bus.nominal_voltage_v)
    vbat_nom = float(elec.battery.nominal_voltage_v)
    vbat_min = float(elec.battery.min_voltage_v)
    vcc_hi = float(spec.control.extra["ic_vcc_supply_v"])
    ts = 1.0 / float(elec.control_update_frequency_hz)
    cfg = _build_ups_config(bundle, quantize=False)

    s1 = _UpsSilSession(lib, cfg)
    pass_ok = True
    for _ in range(100):
        st, ph, d, en, _, _, dtrk, sync_act = s1.step(nom_i, vbus_nom, vbus_nom, vbat_nom, vbus_nom, 0.0, vcc_hi)
        if st != 0 or ph != 0 or d != 1.0 or en != 1.0 or dtrk != 1 or sync_act != 0:
            pass_ok = False
            break
    checks = [check_result("normal_passthrough_drss_charge", pass_ok, "static D=1.0, DTRK=charge, SYNC=DRSS")]

    s2 = _UpsSilSession(lib, cfg)
    for _ in range(5):
        s2.step(nom_i, vbus_nom, vbus_nom, vbat_nom, vbus_nom, 0.0, vcc_hi)
    i_c1 = float(prot.phase_one_current_a) + float(prot.trip_current_a)
    total_c1 = int(round((float(prot.phase_one_duration_s) + float(prot.phase_two_duration_s) + float(prot.phase_three_duration_s)) / ts)) + 20
    seen_st: list[int] = []
    seen_sync_on = False
    last_c1 = (0, 0, 1.0, 1.0, 0.0, 0.0, 1, 0)
    for _ in range(total_c1):
        last_c1 = s2.step(i_c1, vbus_nom, float(prot.classification_voltage_floor_v), vbat_nom, vbus_nom, 0.0, vcc_hi)
        if not seen_st or seen_st[-1] != last_c1[0]:
            seen_st.append(last_c1[0])
        if last_c1[0] in (1, 2, 3) and last_c1[7] == 1:
            seen_sync_on = True
    c1_ok = 1 in seen_st and 2 in seen_st and 3 in seen_st and 4 in seen_st and seen_sync_on and last_c1[2] == 0.0
    checks.append(check_result("mains_class1_sync_latch", c1_ok, "states=" + str(seen_st)))

    s3 = _UpsSilSession(lib, cfg)
    for _ in range(5):
        s3.step(nom_i, vbus_nom, vbus_nom, vbat_min, 0.0, 0.0, vcc_hi)
    v_short = float(prot.classification_voltage_floor_v)
    for _ in range(15):
        out_short = s3.step(float(prot.phase_one_current_a), vbus_nom, v_short, vbat_min, 0.0, 0.0, vcc_hi)
    bolted_ok = out_short[4] >= float(prot.phase_one_current_a) - 1.0 and out_short[6] == 2 and out_short[7] == 1
    checks.append(check_result("battery_18v_bolted_short_full_120a", bolted_ok, f"iref={out_short[4]:.2f}A,dtrk={out_short[6]}"))

    s4 = _UpsSilSession(lib, cfg)
    for _ in range(5):
        s4.step(nom_i, vbus_nom, vbus_nom, vbat_min, 0.0, 0.0, vcc_hi)
    v_mid = vbus_nom * float(1) / float(4)
    for _ in range(40):
        out_mid = s4.step(float(prot.phase_one_current_a), vbus_nom, v_mid, vbat_min, 0.0, 0.0, vcc_hi)
    foldback_ok = 0.0 < out_mid[4] < float(prot.phase_one_current_a)
    for _ in range(5):
        out_droop = s4.step(float(prot.phase_one_current_a), float(prot.vbus_droop_floor_v), v_mid, vbat_min, 0.0, 0.0, vcc_hi)
    droop_ok = out_droop[4] <= out_mid[4] * float(prot.vbus_droop_min_scale) + 1.0
    checks.append(check_result("battery_18v_foldback_and_vbus_droop_guard", foldback_ok and droop_ok, f"iref_mid={out_mid[4]:.2f}A,iref_droop={out_droop[4]:.2f}A"))

    s5 = _UpsSilSession(lib, cfg)
    for _ in range(5):
        s5.step(nom_i, vbus_nom, vbus_nom, vbat_nom, vbus_nom, 0.0, vcc_hi)
    i_c3 = 0.5 * (float(prot.trip_current_a) + float(prot.classification_class_two_current_a))
    for _ in range(int(round((float(prot.detection_window_s) + float(prot.phase_three_duration_s)) / ts)) + 20):
        st_l = s5.step(i_c3, vbus_nom, vbus_nom, vbat_nom, vbus_nom, 0.0, vcc_hi)
        if st_l[0] == 4:
            break
    dwell_ticks = int(round(float(prot.recovery_off_duration_s) / ts))
    pre_dw = s5.run_steps(nom_i, vbus_nom, vbus_nom, vbat_nom, vbus_nom, max(1, dwell_ticks - 2))
    ss_ticks = int(round(float(prot.soft_start_duration_s) / ts))
    ss_duties: list[float] = []
    ret_norm = False
    for _ in range(ss_ticks + 10):
        cur = s5.step(nom_i, vbus_nom, vbus_nom, vbat_nom, vbus_nom, 0.0, vcc_hi)
        if cur[0] == 6:
            ss_duties.append(cur[2])
        elif cur[0] == 0 and cur[3] == 1.0:
            ret_norm = True
            break
    mono_ok = len(ss_duties) >= 2 and all(ss_duties[k] <= ss_duties[k + 1] for k in range(len(ss_duties) - 1))
    checks.append(check_result("latchoff_dwell_and_softstart", pre_dw[0] == 4 and mono_ok and ret_norm, f"ss_steps={len(ss_duties)}"))

    cfg_q = _build_ups_config(bundle, quantize=True)
    s64 = _UpsSilSession(lib, cfg_q)
    s32 = _UpsSilSession(lib, cfg_q)
    n_seq = int(round((float(prot.detection_window_s) + float(prot.phase_one_duration_s)) / ts)) + 20
    seq = [(nom_i, vbus_nom, vbus_nom, vbat_min, vbus_nom)] * 10 + [(i_c1, vbus_nom, v_short, vbat_min, 0.0)] * n_seq
    max_delta = 0.0
    st64: list[int] = []
    st32: list[int] = []
    for i_v, vb_v, vo_v, vbt_v, vm_v in seq:
        r64 = s64.step(i_v, vb_v, vo_v, vbt_v, vm_v, 0.0, vcc_hi)
        r32 = s32.step(
            float(ctypes.c_float(i_v).value),
            float(ctypes.c_float(vb_v).value),
            float(ctypes.c_float(vo_v).value),
            float(ctypes.c_float(vbt_v).value),
            float(ctypes.c_float(vm_v).value),
            0.0,
            float(ctypes.c_float(vcc_hi).value),
        )
        st64.append(r64[0])
        st32.append(r32[0])
        max_delta = max(max_delta, abs(r64[2] - r32[2]))
    tol_f32 = 1.0 / float(1000)
    checks.append(check_result("float32_vs_float64_parity", st64 == st32 and max_delta <= tol_f32, f"max_duty_delta={max_delta:.6f}"))

    r_cfg_ohm = float(spec.control.extra["r_cfg_ohm"])
    decoded_r2d = int(lm_lib.lm51770_c_decode_cfg_r2d(ctypes.c_double(r_cfg_ohm)))
    ds = load_datasheet(spec.datasheet_id or "lm51770", repo_root=bundle.root.parent.parent)
    expected_idx = -1
    for row in find_specs(ds, category="electrical_characteristics", symbol="RCFG"):
        param = str(row.get("parameter") or "")
        if "#1)" in param:
            expected_idx = 1
            break
    checks.append(check_result("lm51770_r_cfg_511_r2d_1", decoded_r2d == expected_idx, f"decoded=#{decoded_r2d}"))

    s_hyst = _UpsSilSession(lib, cfg)
    for _ in range(5):
        r_nom = s_hyst.step(nom_i, vbus_nom, vbus_nom, vbat_min, vbus_nom, 0.0, vcc_hi)
    v_thr = float(prot.mains_present_threshold_v)
    v_hyst = float(prot.mains_present_hysteresis_v)
    v_sag_lo = v_thr - 2.0
    v_mid_band = v_thr + 0.5 * v_hyst
    v_rec_hi = v_thr + v_hyst + 1.0
    r_sag = s_hyst.step(nom_i, vbus_nom, vbus_nom, vbat_min, v_sag_lo, 0.0, vcc_hi)
    r_hold = s_hyst.step(nom_i, vbus_nom, vbus_nom, vbat_min, v_mid_band, 0.0, vcc_hi)
    r_rec = s_hyst.step(nom_i, vbus_nom, vbus_nom, vbat_min, v_rec_hi, 0.0, vcc_hi)
    hyst_ok = r_nom[6] == 1 and r_sag[6] == 2 and (r_hold[6] == 2 if v_hyst > 0.0 else True) and r_rec[6] == 1
    checks.append(
        check_result(
            "mains_brownout_hysteresis",
            hyst_ok,
            f"dtrk={r_nom[6]}->{r_sag[6]}->{r_hold[6]}->{r_rec[6]}",
        )
    )

    s_rec = _UpsSilSession(lib, cfg)
    for _ in range(5):
        s_rec.step(nom_i, vbus_nom, vbus_nom, vbat_nom, vbus_nom, 0.0, vcc_hi)
    for _ in range(25):
        s_rec.step(i_c3, vbus_nom, vbus_nom, vbat_nom, vbus_nom, 0.0, vcc_hi)
    rel_ticks = int(round(float(prot.recovery_release_time_s) / ts)) + 25
    entered_st5 = False
    for _ in range(rel_ticks):
        r_rel = s_rec.step(nom_i, vbus_nom, vbus_nom, vbat_nom, vbus_nom, 0.0, vcc_hi)
        if r_rel[0] == 5:
            entered_st5 = True
            break
    clr_t = float(prot.recovery_pending_clear_time_s)
    if clr_t > 0.0:
        clr_ticks = int(round(clr_t / ts)) + 10
        r_clr = s_rec.run_steps(nom_i, vbus_nom, vbus_nom, vbat_nom, vbus_nom, clr_ticks)
        for _ in range(10):
            r_fresh_c1 = s_rec.step(i_c1, vbus_nom, v_short, vbat_nom, vbus_nom, 0.0, vcc_hi)
        rec_clr_ok = entered_st5 and r_clr[0] == 0 and r_fresh_c1[0] == 1 and r_fresh_c1[4] >= float(prot.phase_one_current_a) - 1.0
    else:
        rec_clr_ok = entered_st5
    checks.append(check_result("recovery_pending_clean_reset", rec_clr_ok, f"entered_st5={entered_st5},clr_t={clr_t}"))

    return {
        "ok": all(bool(item["ok"]) for item in checks),
        "target": "dc_ups_sscb_control",
        "compiler": str(compiler),
        "dll": str(dll_path),
        "checks": checks,
    }
