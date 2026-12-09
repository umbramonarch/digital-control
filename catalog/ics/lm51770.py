from __future__ import annotations

import ast
import functools
from pathlib import Path
from typing import Any

from catalog.common import ORIENT_HORIZ, fmt_c_double, strip_c_includes
from powersim.datasheets import DatasheetPackage, find_specs, get_equation, load_datasheet
from powersim.ir import CircuitBuilder, DeviceSpec, NetSpec, ScopeSpec, SenseBus, SubsystemPinSpec, SubsystemSpec
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec

LIBRARY_NAME = "PowerICs_4SBB"
SUBCIRCUIT_NAME = "LM51770"
DEFAULT_INSTANCE_KEY = "U_LM51770"
DEFAULT_BOARD_POSITION: tuple[int, int] = (74, 54)
SYMBOL_SIZE: tuple[int, int] = (28, 46)

PIN_LAYOUT: tuple[tuple[str, str, int, int], ...] = (
    ("VIN", "top", 6, 0),
    ("VCC", "top", 12, 0),
    ("BIAS", "top", 18, 0),
    ("VOUT", "top", 23, 0),
    ("EN_UVLO", "left", 0, 6),
    ("SS_ATRK", "left", 0, 9),
    ("DTRK", "left", 0, 12),
    ("FB", "left", 0, 15),
    ("COMP", "left", 0, 18),
    ("IMONOUT", "left", 0, 21),
    ("RT", "left", 0, 24),
    ("SLOPE", "left", 0, 27),
    ("CFG", "left", 0, 30),
    ("MODE", "left", 0, 33),
    ("SYNC", "left", 0, 36),
    ("nFLT", "left", 0, 39),
    ("CSA", "right", 28, 4),
    ("CSB", "right", 28, 7),
    ("HB1", "right", 28, 10),
    ("HO1", "right", 28, 13),
    ("SW1", "right", 28, 16),
    ("LO1", "right", 28, 19),
    ("HB2", "right", 28, 22),
    ("HO2", "right", 28, 25),
    ("SW2", "right", 28, 28),
    ("LO2", "right", 28, 31),
    ("ISNSP", "right", 28, 34),
    ("ISNSN", "right", 28, 37),
    ("HO1_LL", "right", 28, 40),
    ("HO2_LL", "right", 28, 43),
    ("AGND", "bottom", 10, 46),
    ("PGND", "bottom", 18, 46),
)

OPTIONAL_PINS: frozenset[str] = frozenset({"HO1_LL", "HO2_LL"})
GROUND_PINS: frozenset[str] = frozenset({"AGND", "PGND"})

CORE_INPUTS: tuple[str, ...] = (
    "v_vin",
    "v_bias",
    "v_vout",
    "v_vcc",
    "v_en_uvlo",
    "v_fb",
    "v_comp",
    "v_ss_atrk",
    "v_dtrk",
    "v_mode",
    "v_sync",
    "v_cs_diff",
    "v_isns_diff",
    "v_imon",
    "i_rt",
    "i_slope",
    "i_cfg",
)

CORE_OUTPUTS: tuple[str, ...] = (
    "v_ho1",
    "v_lo1",
    "v_lo2",
    "v_ho2",
    "v_ho1_ll",
    "v_ho2_ll",
    "i_comp",
    "i_imon",
    "i_ss",
    "i_uvlo_hyst",
    "v_vcc_cmd",
    "nflt_pull_low",
    "regime_id",
    "state_id",
    "f_sw_hz",
    "fault_mask",
    "v_ref_eff",
    "v_comp_eff",
    "v_ipeak_clamp_lo",
    "ss_discharge",
)

VOLTAGE_PROBES: tuple[tuple[str, str, str, str], ...] = (
    ("VP_VIN", "VIN", "AGND", "v_vin"),
    ("VP_BIAS", "BIAS", "AGND", "v_bias"),
    ("VP_VOUT", "VOUT", "AGND", "v_vout"),
    ("VP_VCC", "VCC", "AGND", "v_vcc"),
    ("VP_EN_UVLO", "EN_UVLO", "AGND", "v_en_uvlo"),
    ("VP_FB", "FB", "AGND", "v_fb"),
    ("VP_COMP", "COMP", "AGND", "v_comp"),
    ("VP_SS_ATRK", "SS_ATRK", "AGND", "v_ss_atrk"),
    ("VP_DTRK", "DTRK", "AGND", "v_dtrk"),
    ("VP_MODE", "MODE", "AGND", "v_mode"),
    ("VP_SYNC", "SYNC", "AGND", "v_sync"),
    ("VP_CS", "CSA", "CSB", "v_cs_diff"),
    ("VP_ISNS", "ISNSP", "ISNSN", "v_isns_diff"),
    ("VP_IMON", "IMONOUT", "AGND", "v_imon"),
)

GATE_DRIVERS: tuple[tuple[str, str, str, str], ...] = (
    ("HO1", "SW1", "v_ho1", "drv_ho1"),
    ("LO1", "PGND", "v_lo1", "drv_lo1"),
    ("HO2", "SW2", "v_ho2", "drv_ho2"),
    ("LO2", "PGND", "v_lo2", "drv_lo2"),
    ("HO1_LL", "AGND", "v_ho1_ll", "drv_ho1_ll"),
    ("HO2_LL", "AGND", "v_ho2_ll", "drv_ho2_ll"),
)

TELEMETRY_SCOPES: tuple[tuple[str, str, str, str], ...] = (
    ("SC_REGIME", "regime_id", "ic_regime", "1"),
    ("SC_STATE", "state_id", "ic_state", "1"),
    ("SC_FSW", "f_sw_hz", "ic_fsw_hz", "Hz"),
    ("SC_FAULT", "fault_mask", "ic_fault_mask", "1"),
    ("SC_VREF", "v_ref_eff", "ic_vref_eff", "V"),
    ("SC_VCOMP_EFF", "v_comp_eff", "ic_vcomp_eff", "V"),
)

_UNIT_SCALE: dict[str, tuple[int, int]] = {
    "V": (1, 1),
    "mV": (1, 1000),
    "A": (1, 1),
    "mA": (1, 1000),
    "µA": (1, 1000000),
    "uA": (1, 1000000),
    "S": (1, 1),
    "mS": (1, 1000),
    "µS": (1, 1000000),
    "uS": (1, 1000000),
    "s": (1, 1),
    "ms": (1, 1000),
    "µs": (1, 1000000),
    "us": (1, 1000000),
    "ns": (1, 1000000000),
    "Hz": (1, 1),
    "kHz": (1000, 1),
    "MHz": (1000000, 1),
    "Ω": (1, 1),
    "kΩ": (1000, 1),
    "MΩ": (1000000, 1),
    "%": (1, 100),
    "cycles": (1, 1),
}


def _scale(value: float, unit: str | None) -> float:
    if not unit:
        return float(value)
    pair = _UNIT_SCALE.get(unit.strip())
    if pair is None:
        raise KeyError("unsupported datasheet unit: " + str(unit))
    return float(value) * float(pair[0]) / float(pair[1])


def _ec(
    ds: DatasheetPackage,
    field: str,
    symbol: str | None = None,
    param: str | None = None,
    cond: str | None = None,
    category: str = "electrical_characteristics",
) -> float:
    for row in find_specs(ds, category=category, symbol=symbol):
        if param and param.lower() not in str(row.get("parameter") or "").lower():
            continue
        if cond and cond.lower() not in str(row.get("test_conditions") or "").lower():
            continue
        raw = row.get(field)
        if isinstance(raw, (int, float)):
            return _scale(float(raw), row.get("unit"))
    raise KeyError(
        "lm51770 datasheet spec not found: symbol=" + str(symbol) + " param=" + str(param) + " cond=" + str(cond)
    )


def _eval_node(node: ast.AST, env: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in env:
        return float(env[node.id])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval_node(node.operand, env)
    if isinstance(node, ast.BinOp):
        left = _eval_node(node.left, env)
        right = _eval_node(node.right, env)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
    raise ValueError("unsupported datasheet equation node: " + type(node).__name__)


def _eq(ds: DatasheetPackage, eq_id: str, env: dict[str, float]) -> float:
    entry = get_equation(ds, eq_id)
    if entry is None or not entry.python_expr:
        raise KeyError("lm51770 datasheet equation missing: " + eq_id)
    return _eval_node(ast.parse(entry.python_expr, mode="eval"), env)


def _find_repo_root(project_root: Path, datasheet_id: str) -> Path:
    start = Path(project_root).resolve()
    for candidate in (start, *start.parents):
        if (candidate / "datasheets" / datasheet_id / "manifest.json").is_file():
            return candidate
    raise FileNotFoundError("datasheets/" + datasheet_id + " not found above " + str(start))


@functools.lru_cache(maxsize=4)
def _load_ds_cached(repo_root_str: str, datasheet_id: str) -> DatasheetPackage:
    return load_datasheet(datasheet_id, Path(repo_root_str))


def load_lm51770_datasheet(spec: ProjectSpec, project_root: Path) -> DatasheetPackage:
    ds_id = spec.datasheet_id or "lm51770"
    return _load_ds_cached(str(_find_repo_root(project_root, ds_id)), ds_id)


def _r2d_index(ds: DatasheetPackage, r_cfg_ohm: float) -> int:
    best_idx = 0
    best_dist = float("inf")
    for row in find_specs(ds, category="electrical_characteristics", symbol="RCFG"):
        param = str(row.get("parameter") or "")
        marker = "#"
        if marker not in param:
            continue
        idx = int(param.split(marker, 1)[1].split(")", 1)[0].strip())
        unit = row.get("unit")
        r_min = row.get("min")
        r_max = row.get("max")
        r_typ = _scale(float(row["typ"]), unit)
        lo = _scale(float(r_min), unit) if isinstance(r_min, (int, float)) else None
        hi = _scale(float(r_max), unit) if isinstance(r_max, (int, float)) else None
        if hi is not None and r_cfg_ohm <= hi and (lo is None or r_cfg_ohm >= lo):
            return idx
        dist = abs(r_cfg_ohm - r_typ)
        if dist < best_dist:
            best_dist = dist
            best_idx = idx
    return best_idx


def _truthy(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _initial_charge_mode(scenario: ScenarioSpec) -> bool:
    if "initial_mode_code" in scenario.params:
        return int(round(float(scenario.params["initial_mode_code"]))) == 1
    return scenario.mode in ("charge", "bidirectional")


def lm51770_config_values(
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    ds: DatasheetPackage,
) -> dict[str, float | int]:
    c_extra = spec.control.extra
    p_extra = spec.plant.extra
    s_params = scenario.params
    variant = str(spec.electrical.extra.get("silicon_variant", "LM51770"))
    modes = ds.functional_modes

    v_ref = _ec(ds, "typ", symbol="VREF", cond="FB reference")
    r_rt_nom = float(s_params.get("r_rt_ohm", c_extra["r_rt_ohm"]))
    rt_offset_s = 1.0 / _eq(ds, "eq_u2_fsw_from_rt", {"R_RT": 0.0})
    rt_gain = r_rt_nom / (1.0 / _eq(ds, "eq_u2_fsw_from_rt", {"R_RT": r_rt_nom}) - rt_offset_s)
    slope_gain = _eq(ds, "eq_12", {"L": 1.0, "R_CS": 1.0})
    f_dtrk = float(s_params.get("dtrk_pwm_frequency_hz", c_extra["dtrk_pwm_frequency_hz"]))
    dtrk_cycles = _ec(ds, "max", symbol="td(Det,DTRK)")
    r_cfg = float(s_params.get("r_cfg_ohm", c_extra["r_cfg_ohm"]))
    if "dtrk_init_lpf_v" in s_params:
        dtrk_init = float(s_params["dtrk_init_lpf_v"])
    elif _initial_charge_mode(scenario):
        dtrk_init = v_ref * float(s_params.get("dtrk_charge_duty", c_extra["dtrk_charge_duty"]))
    else:
        dtrk_init = v_ref
    cold = _truthy(s_params.get("cold_start", False)) or (
        scenario.initial_bus_voltage_v is not None and float(scenario.initial_bus_voltage_v) <= 0.0
    )
    sync_strap = str(s_params.get("sync_strap", c_extra.get("sync_strap", "VCC"))).strip().upper()
    i_comp_max = _ec(ds, "typ", param="COMP sourcing current")

    return {
        "v_ref_v": v_ref,
        "gm_ea_s": _ec(ds, "typ", symbol="gm(ea)"),
        "i_ea_max_a": i_comp_max,
        "v_comp_lo_v": _ec(ds, "typ", symbol="V(COMP,CL-)"),
        "v_comp_hi_v": _ec(ds, "typ", symbol="V(COMP,CL+)"),
        "v_comp_cl0_v": float(modes["bidirectional_control"]["thresholds"]["comp_zero_current_midpoint_v"]),
        "a_cs_v_per_v": float(modes["control_loop_and_slope_comp"]["thresholds"]["a_cs_v_per_v"]),
        "v_cs_lim_v": _ec(ds, "typ", symbol="Vth+(CSB-CSA)", cond=variant + ", TJ = -40"),
        "gm_ilim_s": _ec(ds, "typ", symbol="gm(ILIM)"),
        "gm_imon_s": _ec(ds, "typ", symbol="gm(IMON)"),
        "i_ilim_max_a": i_comp_max,
        "dv_isns_lim_v": _ec(ds, "typ", symbol="ΔV(ISNS)"),
        "v_en_rise_v": _ec(ds, "typ", symbol="VT+(EN)"),
        "v_en_fall_v": _ec(ds, "typ", symbol="VT-(EN)"),
        "v_uvlo_rise_v": _ec(ds, "typ", symbol="VT+(UVLO)"),
        "v_uvlo_fall_v": _ec(ds, "typ", symbol="VT-(UVLO)"),
        "i_uvlo_hyst_a": _ec(ds, "typ", symbol="IUVLO"),
        "td_uvlo_s": _ec(ds, "typ", symbol="td(UVLO)"),
        "v_vdet_rise_v": _ec(ds, "typ", symbol="VDET+"),
        "v_vdet_fall_v": _ec(ds, "typ", symbol="VDET-"),
        "v_vcc_nom_v": _ec(ds, "typ", param="VCC regulation (from BIAS)"),
        "v_vcc_uvlo_rise_v": _ec(ds, "typ", symbol="VT+(VCC)"),
        "v_vcc_uvlo_fall_v": _ec(ds, "typ", symbol="VT-(VCC)"),
        "i_ss_charge_a": _ec(ds, "typ", symbol="I(SS)"),
        "v_ss_clamp_v": _ec(ds, "typ", symbol="V(SS,clamp)"),
        "v_rt_reg_v": _ec(ds, "typ", symbol="V(RT)"),
        "rt_gain_ohm_per_s": rt_gain,
        "rt_offset_s": rt_offset_s,
        "slope_gain_v_per_as": slope_gain,
        "drss_span_frac": _ec(ds, "typ", param="modulation range upper limit"),
        "drss_lf_amp_frac": float(c_extra["drss_lf_amp_frac"]),
        "drss_hf_amp_frac": float(c_extra["drss_hf_amp_frac"]),
        "drss_fmod_hz": float(c_extra["drss_fmod_hz"]),
        "v_dtrk_hi_v": _ec(ds, "max", symbol="VT+(DTRK)"),
        "v_dtrk_lo_v": _ec(ds, "min", symbol="VT-(DTRK)"),
        "fc_dtrk_lpf_hz": _ec(ds, "typ", symbol="fc(LPF)"),
        "dtrk_timeout_s": dtrk_cycles / f_dtrk,
        "ovp1_rise_frac": _ec(ds, "typ", symbol="VT+(OVP)"),
        "ovp1_fall_frac": _ec(ds, "typ", symbol="VT-(OVP)"),
        "td_ovp1_s": _ec(ds, "typ", param="Overvoltage de-glitch time"),
        "v_ovp2_rise_v": _ec(ds, "typ", symbol="VT+(OVP2)"),
        "v_ovp2_fall_v": _ec(ds, "min", symbol="VT+(OVP2)"),
        "pg_rise_frac": _ec(ds, "typ", param="Power good positive going threshold"),
        "pg_fall_frac": _ec(ds, "typ", param="Power good negative going threshold"),
        "v_mode_hi_v": _ec(ds, "max", symbol="VT+(MODE)"),
        "v_mode_lo_v": _ec(ds, "min", symbol="VT-(MODE)"),
        "v_ifb_sel_v": _ec(ds, "typ", symbol="VT+(SEL,iFB)"),
        "r_clamp_ohm": float(c_extra["ic_r_clamp_ohm"]),
        "ea_rolloff_v": float(c_extra["ic_ea_rolloff_v"]),
        "l_est_h": float(spec.plant.inductance_h),
        "r_cs_est_ohm": float(p_extra["r_cs_ohm"]),
        "f_sw_default_hz": float(spec.electrical.switching_frequency_hz),
        "r_slope_default_ohm": float(s_params.get("r_slope_ohm", c_extra["r_slope_ohm"])),
        "r_cfg_default_ohm": r_cfg,
        "dtrk_init_lpf_v": dtrk_init,
        "cfg_default_index": _r2d_index(ds, r_cfg),
        "init_steady_state": 0 if cold else 1,
        "sync_init_low": 1 if sync_strap == "AGND" else 0,
    }


def _c_literal(value: float | int) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    return fmt_c_double(value)


def render_lm51770_c_code(
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    project_root: Path,
) -> str:
    firmware_dir = Path(project_root) / "firmware"
    header_text = (firmware_dir / "lm51770_core.h").read_text(encoding="utf-8")
    source_raw = (firmware_dir / "lm51770_core.c").read_text(encoding="utf-8")
    source_text = strip_c_includes(
        source_raw,
        ('#include "lm51770_core.h"', "#include <math.h>", "#include <string.h>"),
    )
    ds = load_lm51770_datasheet(spec, project_root)
    cfg = lm51770_config_values(spec, stage, scenario, ds)
    cfg_lines = ",\n".join("    ." + name + " = " + _c_literal(value) for name, value in cfg.items())
    input_lines = [
        "    in_vals." + name + " = inputs[" + str(idx) + "];" for idx, name in enumerate(CORE_INPUTS)
    ]
    output_lines = [
        "    outputs[" + str(idx) + "] = out_vals." + name + ";" for idx, name in enumerate(CORE_OUTPUTS)
    ]
    glue = [
        "static const Lm51770Config LM_CFG = {",
        cfg_lines,
        "};",
        "typedef struct {",
        "    Lm51770State st;",
        "} model_data;",
        "model_data data;",
        "void initialize() {",
        "    memset(&data, 0, sizeof(data));",
        "    lm51770_init(&data.st, &LM_CFG);",
        "}",
        "void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {",
        "    Lm51770Inputs in_vals;",
        "    Lm51770Outputs out_vals;",
        "    int changed;",
        "    memset(&in_vals, 0, sizeof(in_vals));",
        "    memset(&out_vals, 0, sizeof(out_vals));",
        *input_lines,
        "    changed = lm51770_step(&LM_CFG, &data.st, &in_vals, time, time_step, &out_vals);",
        *output_lines,
        "    if (changed) {",
        "        discontinuity_event();",
        "    }",
        "}",
        "void terminate() {",
        "}",
        "double next_discontinuity_event(double time, double time_step) {",
        "    double t_next;",
        "    (void)time_step;",
        "    t_next = lm51770_next_event_time(&data.st, time);",
        "    if (t_next > time) {",
        "        return t_next;",
        "    }",
        "    return SIMBA_EVENT_TIME_UNDEFINED;",
        "}",
        "void* snapshot(snapshot_mode mode, void* snapshot_ptr) {",
        "    model_data* model_data_ptr;",
        "    switch (mode) {",
        "        case SNAPSHOT_CREATE:",
        "            model_data_ptr = (model_data*)malloc(sizeof(model_data));",
        "            if (model_data_ptr == 0) return 0;",
        "            *model_data_ptr = data;",
        "            return (void*)model_data_ptr;",
        "        case SNAPSHOT_UPDATE:",
        "            model_data_ptr = (model_data*)snapshot_ptr;",
        "            *model_data_ptr = data;",
        "            return snapshot_ptr;",
        "        case SNAPSHOT_LOAD:",
        "            model_data_ptr = (model_data*)snapshot_ptr;",
        "            data = *model_data_ptr;",
        "            return snapshot_ptr;",
        "        case SNAPSHOT_DELETE:",
        "            free(snapshot_ptr);",
        "            return 0;",
        "    }",
        "    return 0;",
        "}",
    ]
    return "\n".join([
        '#include "simba_library.h"',
        "#include <stdlib.h>",
        "#include <string.h>",
        "#include <math.h>",
        header_text,
        source_text,
        "\n".join(glue),
        "",
    ])


def _symbol_svg() -> str:
    width, height = SYMBOL_SIZE
    scale = 10
    w_px = width * scale
    h_px = height * scale
    inset = scale
    body_w = w_px - 2 * inset
    body_h = h_px - 2 * inset
    cx = w_px // 2
    return "".join([
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ',
        str(w_px),
        " ",
        str(h_px),
        '" width="',
        str(w_px),
        '" height="',
        str(h_px),
        '">',
        '<rect x="',
        str(inset),
        '" y="',
        str(inset),
        '" width="',
        str(body_w),
        '" height="',
        str(body_h),
        '" rx="6" ry="6" fill="#EEF3FA" stroke="#1E3A5F" stroke-width="3"/>',
        '<circle cx="',
        str(inset + 14),
        '" cy="',
        str(inset + 14),
        '" r="5" fill="#1E3A5F"/>',
        '<text x="',
        str(cx),
        '" y="',
        str(h_px // 2 - 10),
        '" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="22" font-weight="bold" fill="#0F2942">TI LM51770</text>',
        '<text x="',
        str(cx),
        '" y="',
        str(h_px // 2 + 16),
        '" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="14" fill="#334E68">4SBB Controller</text>',
        "</svg>",
    ])


_RIGHT_SIDE_PINS: frozenset[str] = frozenset({
    "HO1",
    "LO1",
    "HO2",
    "LO2",
    "HO1_LL",
    "HO2_LL",
    "HB1",
    "HB2",
    "VCC",
    "nFLT",
})


class _InnerCircuit:
    def __init__(self) -> None:
        self.devices: list[DeviceSpec] = []
        self.nets: dict[str, list[str]] = {}
        self.net_styles: dict[str, str] = {}

    def set_style(self, net_name: str, style: str) -> None:
        self.net_styles[net_name] = style

    def add(
        self,
        key: str,
        dev_type: str,
        parameters: dict[str, Any],
        pins: dict[str, str],
        position: tuple[int, int],
        rotation: int = ORIENT_HORIZ,
        flip_h: bool = False,
        flip_v: bool = False,
        anchor_pin: str | None = None,
    ) -> None:
        self.devices.append(
            DeviceSpec(
                key=key,
                type=dev_type,
                parameters=dict(parameters),
                position=position,
                rotation=rotation,
                flip_h=flip_h,
                flip_v=flip_v,
                anchor_pin=anchor_pin,
            )
        )
        for pin_name, net_name in pins.items():
            self.nets.setdefault(net_name, []).append(key + "." + pin_name)

    def net_specs(self) -> tuple[NetSpec, ...]:
        return tuple(
            NetSpec(
                key=name,
                endpoints=tuple(eps),
                kind="signal" if name.startswith("c_") else "power",
                style=self.net_styles.get(name, "auto"),
            )
            for name, eps in self.nets.items()
        )


def _pin_net(pin_name: str) -> str:
    return "pin_" + pin_name.lower()


def build_lm51770_subsystem(
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    project_root: Path,
    instance_key: str = DEFAULT_INSTANCE_KEY,
    position: tuple[float, float] | None = DEFAULT_BOARD_POSITION,
) -> SubsystemSpec:
    c_extra = spec.control.extra
    ctrl = spec.control
    profile = spec.component_profiles[stage.component_profile]
    ds = load_lm51770_datasheet(spec, project_root)
    cfg = lm51770_config_values(spec, stage, scenario, ds)
    sampling = float(ctrl.continuous_sampling_time)
    v_gain = float(ctrl.voltage_probe_gain)
    i_gain = float(ctrl.current_probe_gain)
    r_drv = float(c_extra["ic_r_drv_ohm"])
    sw_on = float(profile.switch_control_on_threshold)
    sw_off = float(profile.switch_control_off_threshold)

    inner = _InnerCircuit()
    agnd = _pin_net("AGND")
    pgnd = _pin_net("PGND")
    inner.set_style(agnd, "label")
    inner.set_style(pgnd, "label")
    for pin_name, _side, _x, _y in PIN_LAYOUT:
        if pin_name not in _RIGHT_SIDE_PINS:
            inner.set_style(_pin_net(pin_name), "label")

    left_pin_y = 8
    for pin_name, _side, _x, _y in PIN_LAYOUT:
        if pin_name in _RIGHT_SIDE_PINS:
            continue
        inner.add(pin_name, "electrical_pin", {}, {"P": _pin_net(pin_name)}, (8, left_pin_y), anchor_pin="P")
        left_pin_y += 10

    for idx, (key, pin_p, pin_n, signal) in enumerate(VOLTAGE_PROBES):
        inner.add(
            key,
            "differential_voltage_probe",
            {"Gain": v_gain, "SamplingTime": sampling},
            {"P": _pin_net(pin_p), "N": _pin_net(pin_n), "Out": "c_" + signal},
            (32, 8 + idx * 12),
            anchor_pin="P",
        )

    sense_sources = (
        ("RT", float(cfg["v_rt_reg_v"]), "i_rt"),
        ("SLOPE", float(c_extra["ic_v_sense_bias_v"]), "i_slope"),
        ("CFG", float(c_extra["ic_v_sense_bias_v"]), "i_cfg"),
    )
    for idx, (pin_name, bias_v, signal) in enumerate(sense_sources):
        sy = 182 + idx * 18
        src_node = "n_" + pin_name.lower() + "_src"
        inner.add("V_" + pin_name, "dc_voltage_source", {"Voltage": bias_v}, {"P": src_node, "N": agnd}, (32, sy), anchor_pin="P")
        inner.add(
            "I_" + pin_name,
            "current_probe",
            {"Gain": i_gain, "SamplingTime": sampling},
            {"P": src_node, "N": _pin_net(pin_name), "Out": "c_" + signal},
            (40, sy),
            anchor_pin="P",
        )

    core_pins: dict[str, str] = {}
    for idx, name in enumerate(CORE_INPUTS):
        core_pins["inputs[" + str(idx) + "]"] = "c_" + name
    for idx, name in enumerate(CORE_OUTPUTS):
        core_pins["outputs[" + str(idx) + "]"] = "c_" + name
    inner.add(
        "IC_CORE",
        "c_code",
        {
            "NumberOfInputs": len(CORE_INPUTS),
            "NumberOfOutputs": len(CORE_OUTPUTS),
            "SamplingTime": sampling,
            "Code": render_lm51770_c_code(spec, stage, scenario, project_root),
        },
        core_pins,
        (86, 60),
    )

    for idx, (pin_name, ref_pin, signal, drv_node) in enumerate(GATE_DRIVERS):
        gy = 8 + idx * 18
        node = "n_" + drv_node
        inner.add("DRV_" + pin_name, "controlled_voltage_source", {}, {"P": node, "N": _pin_net(ref_pin), "In": "c_" + signal}, (152, gy), anchor_pin="P")
        inner.add("R_" + pin_name, "resistor", {"Value": r_drv}, {"P": node, "N": _pin_net(pin_name)}, (160, gy), anchor_pin="P")
        inner.add(pin_name, "electrical_pin", {}, {"P": _pin_net(pin_name)}, (172, gy), flip_h=True, anchor_pin="P")

    inner.add("CCS_COMP", "controlled_current_source", {}, {"P": _pin_net("COMP"), "N": agnd, "In": "c_i_comp"}, (152, 120), anchor_pin="P")
    inner.add("CCS_IMON", "controlled_current_source", {}, {"P": _pin_net("IMONOUT"), "N": agnd, "In": "c_i_imon"}, (152, 138), anchor_pin="P")
    inner.add("CCS_SS", "controlled_current_source", {}, {"P": _pin_net("SS_ATRK"), "N": agnd, "In": "c_i_ss"}, (152, 156), anchor_pin="P")
    inner.add("CCS_UVLO", "controlled_current_source", {}, {"P": agnd, "N": _pin_net("EN_UVLO"), "In": "c_i_uvlo_hyst"}, (152, 174), anchor_pin="P")

    inner.add("BUF_IMON_CL", "controlled_voltage_source", {}, {"P": "n_imon_cl_buf", "N": agnd, "In": "c_v_ipeak_clamp_lo"}, (152, 194), anchor_pin="P")
    inner.add("R_IMON_CL", "resistor", {"Value": float(c_extra["ic_r_clamp_ohm"])}, {"P": "n_imon_cl_buf", "N": "n_imon_cl_ano"}, (160, 194), anchor_pin="P")
    inner.add(
        "D_IMON_CL",
        "ideal_diode",
        {"Vf": 0.0, "Rd": float(c_extra["ic_ipeak_clamp_rd_ohm"])},
        {"Anode": "n_imon_cl_ano", "Cathode": _pin_net("COMP")},
        (170, 194),
        anchor_pin="Anode",
    )

    inner.set_style(_pin_net("VCC"), "label")
    inner.add("LDO_VCC", "controlled_voltage_source", {}, {"P": "n_vcc_ldo", "N": pgnd, "In": "c_v_vcc_cmd"}, (152, 214), anchor_pin="P")
    inner.add("R_VCC_LDO", "resistor", {"Value": float(c_extra["ic_ldo_r_out_ohm"])}, {"P": "n_vcc_ldo", "N": _pin_net("VCC")}, (160, 214), anchor_pin="P")
    inner.add("VCC", "electrical_pin", {}, {"P": _pin_net("VCC")}, (172, 214), flip_h=True, anchor_pin="P")

    bst_params = {"Vf": float(c_extra["ic_bst_diode_vf_v"]), "Rd": float(c_extra["ic_bst_diode_rd_ohm"])}
    inner.add("D_BST1", "ideal_diode", bst_params, {"Anode": _pin_net("VCC"), "Cathode": _pin_net("HB1")}, (158, 232), anchor_pin="Anode")
    inner.add("HB1", "electrical_pin", {}, {"P": _pin_net("HB1")}, (170, 232), flip_h=True, anchor_pin="P")
    inner.add("D_BST2", "ideal_diode", bst_params, {"Anode": _pin_net("VCC"), "Cathode": _pin_net("HB2")}, (158, 242), anchor_pin="Anode")
    inner.add("HB2", "electrical_pin", {}, {"P": _pin_net("HB2")}, (170, 242), flip_h=True, anchor_pin="P")

    inner.add(
        "S_SS_DISCH",
        "controlled_switch_threshold",
        {"OnValue": sw_on, "OffValue": sw_off, "Ron": float(c_extra["ic_ss_disch_r_ohm"])},
        {"P": _pin_net("SS_ATRK"), "N": agnd, "In": "c_ss_discharge"},
        (158, 254),
        anchor_pin="P",
    )
    inner.add(
        "S_NFLT",
        "controlled_switch_threshold",
        {"OnValue": sw_on, "OffValue": sw_off, "Ron": float(c_extra["ic_nflt_ron_ohm"])},
        {"P": _pin_net("nFLT"), "N": agnd, "In": "c_nflt_pull_low"},
        (158, 266),
        anchor_pin="P",
    )
    inner.add("R_NFLT_OFF", "resistor", {"Value": float(c_extra["ic_nflt_roff_ohm"])}, {"P": _pin_net("nFLT"), "N": agnd}, (158, 276), anchor_pin="P")
    inner.add("nFLT", "electrical_pin", {}, {"P": _pin_net("nFLT")}, (174, 266), flip_h=True, anchor_pin="P")

    scopes: list[ScopeSpec] = []
    for idx, (scope_key, signal, _tele_key, _unit) in enumerate(TELEMETRY_SCOPES):
        inner.add(scope_key, "control_scope", {"SamplingTime": sampling}, {"In": "c_" + signal}, (200, 14 + idx * 14), anchor_pin="In")
        scopes.append(ScopeSpec(device=scope_key))

    pins = tuple(
        SubsystemPinSpec(
            name=pin_name,
            kind="ground" if pin_name in GROUND_PINS else "power",
            side=side,
            location=(x, y),
            show_label=True,
        )
        for pin_name, side, x, y in PIN_LAYOUT
    )

    return SubsystemSpec(
        key=instance_key,
        name=SUBCIRCUIT_NAME,
        pins=pins,
        devices=tuple(inner.devices),
        nets=inner.net_specs(),
        scopes=tuple(scopes),
        position=position,
        symbol_size=SYMBOL_SIZE,
        custom_svg_markup=_symbol_svg(),
        library_name=LIBRARY_NAME,
        metadata={
            "part": SUBCIRCUIT_NAME,
            "datasheet_id": spec.datasheet_id,
            "pin_count": len(PIN_LAYOUT),
            "core_inputs": list(CORE_INPUTS),
            "core_outputs": list(CORE_OUTPUTS),
            "config": dict(cfg),
        },
    )


def build_lm51770_ic(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    sense_bus: SenseBus,
    project_root: Path,
) -> None:
    instance_key = str(stage.plugin_params.get("ic_instance_key", DEFAULT_INSTANCE_KEY))
    raw_pos = stage.plugin_params.get(
        "ic_position",
        sense_bus.metadata.get("ic_position", DEFAULT_BOARD_POSITION),
    )
    pos = (int(round(float(raw_pos[0]))), int(round(float(raw_pos[1]))))
    subsystem = build_lm51770_subsystem(
        spec,
        stage,
        scenario,
        project_root,
        instance_key=instance_key,
        position=pos,
    )
    pin_nets = {}
    missing: list[str] = []
    for pin_name, _side, _x, _y in PIN_LAYOUT:
        net_key = pin_name.lower()
        if net_key in sense_bus.nets:
            pin_nets[pin_name] = sense_bus.net(net_key)
        elif pin_name not in OPTIONAL_PINS:
            missing.append(net_key)
    if missing:
        raise KeyError("lm51770 ic plugin: sense_bus missing pin nets: " + ", ".join(missing))
    builder.add_subsystem(subsystem, pins=pin_nets)
    for scope_key, _signal, tele_key, unit in TELEMETRY_SCOPES:
        builder.add_signal(tele_key, instance_key + ":" + scope_key + " - Value", unit)
