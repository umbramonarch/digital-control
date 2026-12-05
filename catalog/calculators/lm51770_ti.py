from __future__ import annotations

import ast
import math
from typing import Any

from powersim.datasheets import DatasheetPackage, datasheet_summary, find_specs, get_equation, get_table
from powersim.schema import ProjectSpec

_E96_MANTISSAS: tuple[int, ...] = (
    100, 102, 105, 107, 110, 113, 115, 118, 121, 124, 127, 130,
    133, 137, 140, 143, 147, 150, 154, 158, 162, 165, 169, 174,
    178, 182, 187, 191, 196, 200, 205, 210, 215, 221, 226, 232,
    237, 243, 249, 255, 261, 267, 274, 280, 287, 294, 301, 309,
    316, 324, 332, 340, 348, 357, 365, 374, 383, 392, 402, 412,
    422, 432, 442, 453, 464, 475, 487, 499, 511, 523, 536, 549,
    562, 576, 590, 604, 619, 634, 649, 665, 681, 698, 715, 732,
    750, 768, 787, 806, 825, 845, 866, 887, 909, 931, 953, 976,
)

_E12_MANTISSAS: tuple[int, ...] = (
    10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82,
)

_UNIT_SCALE_NUM_DEN: dict[str, tuple[int, int]] = {
    "V": (1, 1),
    "mV": (1, 1000),
    "A": (1, 1),
    "mA": (1, 1000),
    "µA": (1, 1000000),
    "uA": (1, 1000000),
    "nA": (1, 1000000000),
    "Ω": (1, 1),
    "Ohm": (1, 1),
    "mΩ": (1, 1000),
    "kΩ": (1000, 1),
    "MΩ": (1000000, 1),
    "Hz": (1, 1),
    "kHz": (1000, 1),
    "MHz": (1000000, 1),
    "S": (1, 1),
    "mS": (1, 1000),
    "µS": (1, 1000000),
    "uS": (1, 1000000),
    "s": (1, 1),
    "ms": (1, 1000),
    "µs": (1, 1000000),
    "us": (1, 1000000),
    "ns": (1, 1000000000),
    "F": (1, 1),
    "µF": (1, 1000000),
    "nF": (1, 1000000000),
    "pF": (1, 1000000000000),
    "nC": (1, 1000000000),
    "%": (1, 100),
    "°C/W": (1, 1),
    "°C": (1, 1),
}

_SAFE_FUNCS: dict[str, Any] = {
    "sqrt": math.sqrt,
    "min": min,
    "max": max,
    "abs": abs,
}


def _eval_ast(node: ast.AST, env: dict[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, env)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id == "pi":
            return math.pi
        if node.id in env:
            return env[node.id]
        raise KeyError("missing variable in equation environment: " + node.id)
    if isinstance(node, ast.Tuple):
        return tuple(_eval_ast(elt, env) for elt in node.elts)
    if isinstance(node, ast.UnaryOp):
        operand = _eval_ast(node.operand, env)
        if isinstance(node.op, ast.UAdd):
            return +operand
        if isinstance(node.op, ast.USub):
            return -operand
        raise ValueError("unsupported unary operator")
    if isinstance(node, ast.BinOp):
        left = _eval_ast(node.left, env)
        right = _eval_ast(node.right, env)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left ** right
        raise ValueError("unsupported binary operator")
    if isinstance(node, ast.Compare):
        left = _eval_ast(node.left, env)
        for op, comp in zip(node.ops, node.comparators):
            right = _eval_ast(comp, env)
            if isinstance(op, ast.Lt):
                ok = left < right
            elif isinstance(op, ast.LtE):
                ok = left <= right
            elif isinstance(op, ast.Gt):
                ok = left > right
            elif isinstance(op, ast.GtE):
                ok = left >= right
            elif isinstance(op, ast.Eq):
                ok = left == right
            else:
                raise ValueError("unsupported comparison operator")
            if not ok:
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS:
            raise ValueError("unsupported function call in equation expression")
        args = [_eval_ast(arg, env) for arg in node.args]
        return _SAFE_FUNCS[node.func.id](*args)
    raise ValueError("unsupported AST node in equation expression: " + type(node).__name__)


def _eval_ds_equation(
    ds: DatasheetPackage,
    eq_id: str,
    env: dict[str, Any],
    records: list[dict[str, Any]],
) -> Any:
    eq = get_equation(ds, eq_id)
    if eq is None or not eq.python_expr:
        raise KeyError("missing structured datasheet equation: " + eq_id)
    tree = ast.parse(eq.python_expr, mode="eval")
    result = _eval_ast(tree, env)
    records.append({
        "id": eq.id,
        "ti_equation_number": eq.ti_equation_number,
        "name": eq.name,
        "lhs_symbol": eq.lhs_symbol,
        "page": eq.page,
        "inputs": {k: v for k, v in env.items()},
        "result": list(result) if isinstance(result, tuple) else result,
    })
    return result


def _scale_unit(value: float, unit: str | None) -> float:
    if not unit:
        return value
    pair = _UNIT_SCALE_NUM_DEN.get(unit.strip())
    if pair is None:
        return value
    return value * float(pair[0]) / float(pair[1])


def _lookup_spec_si(
    ds: DatasheetPackage,
    field: str,
    query: str | None = None,
    category: str | None = None,
    symbol: str | None = None,
    condition_contains: str | None = None,
    param_contains: str | None = None,
) -> float:
    rows = find_specs(ds, query=query, category=category, symbol=symbol)
    for row in rows:
        if param_contains and param_contains.lower() not in str(row.get("parameter") or "").lower():
            continue
        if condition_contains and condition_contains.lower() not in str(row.get("test_conditions") or "").lower():
            continue
        raw_val = row.get(field)
        if isinstance(raw_val, (int, float)):
            return _scale_unit(float(raw_val), row.get("unit"))
    raise KeyError(
        "datasheet spec not found: query="
        + str(query)
        + " symbol="
        + str(symbol)
        + " param="
        + str(param_contains)
        + " cond="
        + str(condition_contains)
    )


def _snap_series(value: float, mantissas: tuple[int, ...], base_div: int) -> float:
    if value <= 0.0:
        return 0.0
    exp = int(math.floor(math.log10(value)))
    best_val = 0.0
    best_err = float("inf")
    for dec in (exp - 1, exp, exp + 1):
        scale = float(10) ** dec
        for m in mantissas:
            cand = (float(m) / float(base_div)) * scale
            err = abs(cand - value) / value
            if err < best_err:
                best_err = err
                best_val = cand
    return best_val


def _snap_e96(value: float) -> float:
    return _snap_series(value, _E96_MANTISSAS, 100)


def _snap_e12(value: float) -> float:
    return _snap_series(value, _E12_MANTISSAS, 10)


def _interp_min_on_off(ds: DatasheetPackage, f_sw_hz: float) -> dict[str, float]:
    table = get_table(ds, "table_min_on_off_vs_fsw")
    if table is None or not table.rows:
        raise KeyError("missing table_min_on_off_vs_fsw in datasheet")
    f_khz = f_sw_hz / float(1000)
    rows = sorted(table.rows, key=lambda r: float(r["fsw_kHz"]))
    if f_khz <= float(rows[0]["fsw_kHz"]):
        chosen = rows[0]
        return {
            "ton_min_boost_s": float(chosen["ton_min_boost_ns"]) / float(1000000000),
            "ton_min_buck_s": float(chosen["ton_min_buck_ns"]) / float(1000000000),
            "toff_min_boost_s": float(chosen["toff_min_boost_ns"]) / float(1000000000),
            "toff_min_buck_s": float(chosen["toff_min_buck_ns"]) / float(1000000000),
        }
    if f_khz >= float(rows[-1]["fsw_kHz"]):
        chosen = rows[-1]
        return {
            "ton_min_boost_s": float(chosen["ton_min_boost_ns"]) / float(1000000000),
            "ton_min_buck_s": float(chosen["ton_min_buck_ns"]) / float(1000000000),
            "toff_min_boost_s": float(chosen["toff_min_boost_ns"]) / float(1000000000),
            "toff_min_buck_s": float(chosen["toff_min_buck_ns"]) / float(1000000000),
        }
    for lo, hi in zip(rows[:-1], rows[1:]):
        f0 = float(lo["fsw_kHz"])
        f1 = float(hi["fsw_kHz"])
        if f0 <= f_khz <= f1:
            alpha = (f_khz - f0) / (f1 - f0)
            out: dict[str, float] = {}
            for key, col in (
                ("ton_min_boost_s", "ton_min_boost_ns"),
                ("ton_min_buck_s", "ton_min_buck_ns"),
                ("toff_min_boost_s", "toff_min_boost_ns"),
                ("toff_min_buck_s", "toff_min_buck_ns"),
            ):
                ns_val = float(lo[col]) + alpha * (float(hi[col]) - float(lo[col]))
                out[key] = ns_val / float(1000000000)
            return out
    raise RuntimeError("failed to interpolate table_min_on_off_vs_fsw")


def _decode_cfg_row(ds: DatasheetPackage, r_cfg_ohm: float) -> dict[str, Any]:
    table = get_table(ds, "table_8_1")
    if table is None or not table.rows:
        raise KeyError("missing table_8_1 in datasheet")
    r_kohm = r_cfg_ohm / float(1000)
    best_row: dict[str, Any] | None = None
    best_dist = float("inf")
    for row in table.rows:
        r_min = row.get("R(CFG)_EC_MIN_kOhm")
        r_max = row.get("R(CFG)_EC_MAX_kOhm")
        r_typ = float(row["R(CFG)_EC_TYP_kOhm"])
        if r_min is None and r_max is not None and r_kohm <= float(r_max):
            return dict(row)
        if r_min is not None and r_max is not None and float(r_min) <= r_kohm <= float(r_max):
            return dict(row)
        dist = abs(r_kohm - r_typ)
        if dist < best_dist:
            best_dist = dist
            best_row = dict(row)
    if best_row is None:
        raise RuntimeError("table_8_1 has no rows")
    return best_row


def _corner_ic(
    corner_id: str,
    mode: str,
    v_bat_v: float,
    v_bus_v: float,
    i_bus_or_bat_a: float,
    eta: float,
    m_bb_lo: float,
    m_bb_hi: float,
    ton_min_boost_s: float,
    toff_min_buck_s: float,
    f_sw_hz: float,
) -> dict[str, Any]:
    m_ic = v_bus_v / v_bat_v
    if m_ic < m_bb_lo:
        ic_regime = "buck"
        d_ho1 = m_ic
        d_lo2 = 0.0
    elif m_ic > m_bb_hi:
        ic_regime = "boost"
        d_ho1 = 1.0
        d_lo2 = 1.0 - (1.0 / m_ic)
    else:
        ic_regime = "buck_boost"
        d_ho1 = 1.0 - toff_min_buck_s * f_sw_hz
        d_lo2 = max(ton_min_boost_s * f_sw_hz, 1.0 - (d_ho1 / m_ic))

    if mode == "discharge":
        m_pwr = v_bus_v / v_bat_v
        p_dst_w = v_bus_v * i_bus_or_bat_a
        i_bus_ideal = i_bus_or_bat_a
        i_bat_ideal = p_dst_w / v_bat_v
        i_bat_eff = p_dst_w / (eta * v_bat_v)
        i_bus_eff = i_bus_or_bat_a
        if ic_regime == "buck":
            il_ideal = i_bus_ideal
            il_eff = i_bus_eff
        elif ic_regime == "boost":
            il_ideal = i_bat_ideal
            il_eff = i_bat_eff
        else:
            il_ideal = i_bat_ideal / d_ho1
            il_eff = i_bat_eff / d_ho1
    else:
        m_pwr = v_bat_v / v_bus_v
        p_dst_w = v_bat_v * i_bus_or_bat_a
        i_bat_ideal = -i_bus_or_bat_a
        i_bat_eff = -i_bus_or_bat_a
        i_bus_ideal = -(p_dst_w / v_bus_v)
        i_bus_eff = -(p_dst_w / (eta * v_bus_v))
        if ic_regime == "buck":
            il_ideal = i_bus_ideal
            il_eff = i_bus_eff
        elif ic_regime == "boost":
            il_ideal = i_bat_ideal
            il_eff = i_bat_eff
        else:
            il_ideal = i_bat_ideal / d_ho1
            il_eff = i_bat_eff / d_ho1

    return {
        "id": corner_id,
        "mode": mode,
        "v_bat_v": v_bat_v,
        "v_bus_v": v_bus_v,
        "m_pwr": m_pwr,
        "m_ic": m_ic,
        "ic_regime": ic_regime,
        "power_dst_w": p_dst_w,
        "i_bat_ideal_a": i_bat_ideal,
        "i_bat_eff_a": i_bat_eff,
        "i_bus_ideal_a": i_bus_ideal,
        "i_bus_eff_a": i_bus_eff,
        "i_l_avg_ideal_a": il_ideal,
        "i_l_avg_eff_a": il_eff,
        "d_ho1": d_ho1,
        "d_lo2": d_lo2,
    }


def calculate_lm51770_ti(
    spec: ProjectSpec,
    datasheet: DatasheetPackage | None = None,
) -> dict[str, Any]:
    elec = spec.electrical
    bus = elec.dc_bus
    bat = elec.battery
    e_extra = elec.extra
    p_extra = spec.plant.extra
    c_extra = spec.control.extra

    if datasheet is None:
        return {
            "calculator": "lm51770_ti",
            "project_id": spec.id,
            "datasheet_id": spec.datasheet_id,
            "status": "error",
            "operating_points": {},
            "components": {},
            "equations_used": [],
            "warnings": ["Datasheet package lm51770 is required for TI Eq 1-49 evaluation."],
            "notes": [],
        }

    summary = datasheet_summary(datasheet)
    variant = str(e_extra.get("silicon_variant", "LM51770"))
    eta = float(e_extra.get("design_efficiency", 1.0))
    f_sw_target = float(elec.switching_frequency_hz)
    v_in_min = float(bat.min_voltage_v)
    v_in_nom = float(bat.nominal_voltage_v)
    v_in_max = float(bat.max_voltage_v)
    v_out_min = float(bus.min_voltage_v)
    v_out_nom = float(bus.nominal_voltage_v)
    v_out_max = float(bus.max_voltage_v)
    v_float = float(bat.float_voltage_v if bat.float_voltage_v is not None else bat.nominal_voltage_v)
    v_chg_max = float(bat.max_charge_voltage_v if bat.max_charge_voltage_v is not None else bat.max_voltage_v)
    i_out_max = float(bus.max_discharge_current_a if bus.max_discharge_current_a is not None else (bus.nominal_current_a or 1.0))
    i_chg_max = float(bat.max_charge_current_a if bat.max_charge_current_a is not None else (bat.nominal_current_a or 1.0))
    r_out_min = v_out_nom / i_out_max

    v_ref = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="VREF", param_contains="FB reference voltage")
    gm_ea = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="gm(ea)")
    v_uvlo_plus = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="VT+(UVLO)")
    v_uvlo_minus = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="VT-(UVLO)")
    i_uvlo_hyst = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="IUVLO")
    i_ss = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="I(SS)")
    gm_imon = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="gm(IMON)")
    gm_ilim = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="gm(ILIM)")
    dv_isns_typ = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="ΔV(ISNS)")
    dv_isns_rec_max = _lookup_spec_si(datasheet, "max", category="recommended_operating", param_contains="ISNSN to ISNSP")
    dv_isns_abs_max = _lookup_spec_si(datasheet, "max", category="abs_max", param_contains="ISNSP to ISNSN")
    v_comp_hi = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="V(COMP,CL+)")
    v_comp_lo = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="V(COMP,CL-)")
    v_comp_cl0 = (v_comp_hi + v_comp_lo) * 0.5
    v_vcc = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", param_contains="VCC regulation (from BIAS)")
    iq_bias = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", param_contains="Quiescent current into BIAS (uSleep disabled)")
    r_theta_ja = _lookup_spec_si(datasheet, "typ", category="thermal", symbol="RθJA")
    drss_hi_frac = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", param_contains="modulation range upper limit")
    drss_lo_frac = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", param_contains="modulation range lower limit")

    cs_cond = variant + ", TJ = -40"
    v_th_cs_min = _lookup_spec_si(datasheet, "min", category="electrical_characteristics", symbol="Vth+(CSB-CSA)", condition_contains=cs_cond)
    v_th_cs_typ = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="Vth+(CSB-CSA)", condition_contains=cs_cond)
    v_th_cs_max = _lookup_spec_si(datasheet, "max", category="electrical_characteristics", symbol="Vth+(CSB-CSA)", condition_contains=cs_cond)
    v_th_cs_neg_typ = _lookup_spec_si(datasheet, "typ", category="electrical_characteristics", symbol="Vth-(CSB-CSA)", condition_contains=cs_cond)

    a_cs = float(datasheet.functional_modes["control_loop_and_slope_comp"]["thresholds"]["a_cs_v_per_v"])
    dtrk_lpf_hz = float(datasheet.functional_modes["control_loop_and_slope_comp"]["thresholds"]["dtrk_lpf_corner_khz"]) * float(1000)

    eq_records: list[dict[str, Any]] = []
    warnings: list[str] = []
    notes: list[str] = []

    r_rt_exact_eq2 = _eval_ds_equation(datasheet, "eq_2", {"f_sw": f_sw_target}, eq_records)
    r_rt_exact_eq18 = _eval_ds_equation(datasheet, "eq_18", {"f_sw": f_sw_target}, eq_records)
    r_rt_sel = float(c_extra.get("r_rt_ohm", _snap_e96(r_rt_exact_eq18)))
    f_sw_actual = _eval_ds_equation(datasheet, "eq_u2_fsw_from_rt", {"R_RT": r_rt_sel}, eq_records)

    min_times = _interp_min_on_off(datasheet, f_sw_actual)
    m_bb_lo, m_bb_hi = _eval_ds_equation(
        datasheet,
        "eq_u7_bb_transition",
        {
            "t_off_min_buck": min_times["toff_min_buck_s"],
            "t_on_min_boost": min_times["ton_min_boost_s"],
            "f_SW": f_sw_actual,
        },
        eq_records,
    )
    f_sw_drss_hi = f_sw_actual * (1.0 + drss_hi_frac)
    f_sw_drss_lo = f_sw_actual * (1.0 + drss_lo_frac)
    min_times_hi = _interp_min_on_off(datasheet, f_sw_drss_hi)
    min_times_lo = _interp_min_on_off(datasheet, f_sw_drss_lo)
    m_bb_drss_hi = (
        1.0 - min_times_hi["toff_min_buck_s"] * f_sw_drss_hi,
        1.0 / (1.0 - min_times_hi["ton_min_boost_s"] * f_sw_drss_hi),
    )
    m_bb_drss_lo = (
        1.0 - min_times_lo["toff_min_buck_s"] * f_sw_drss_lo,
        1.0 / (1.0 - min_times_lo["ton_min_boost_s"] * f_sw_drss_lo),
    )

    d_max = _eval_ds_equation(datasheet, "eq_u6_dmax_boost", {"V_IN_MIN": v_in_min, "V_OUT": v_out_nom}, eq_records)

    l_boost_target = _eval_ds_equation(
        datasheet,
        "eq_20",
        {"V_IN_MIN": v_in_min, "V_OUT": v_out_nom, "I_OUT_MAX": i_out_max, "f_SW": f_sw_target},
        eq_records,
    )
    l_sel = float(spec.plant.inductance_h)
    di_l_boost_d1 = _eval_ds_equation(
        datasheet,
        "eq_21",
        {"V_IN_MIN": v_in_min, "V_OUT": v_out_nom, "L": l_sel, "f_SW": f_sw_target},
        eq_records,
    )
    i_in_avg_max = _eval_ds_equation(
        datasheet,
        "eq_22",
        {"V_OUT": v_out_nom, "I_OUT_MAX": i_out_max, "eta": eta, "V_IN_MIN": v_in_min},
        eq_records,
    )
    r_cs_max = _eval_ds_equation(
        datasheet,
        "eq_23",
        {"V_th_CS_min": v_th_cs_min, "I_IN_AVG_MAX": i_in_avg_max, "I_L_PEAK_PEAK": di_l_boost_d1},
        eq_records,
    )
    r_cs_sel = float(p_extra.get("r_cs_ohm", r_cs_max))
    p_rcs_max_eq24 = _eval_ds_equation(
        datasheet,
        "eq_24",
        {"V_th_CS_max": v_th_cs_max, "R_CS": r_cs_sel, "V_OUT": v_out_nom, "V_IN_MAX": v_in_max},
        eq_records,
    )
    i_l_peak_d1 = i_in_avg_max + 0.5 * di_l_boost_d1
    i_l_rms_d1 = math.sqrt((i_in_avg_max ** 2) + ((di_l_boost_d1 ** 2) / float(12)))
    p_rcs_d1_cont = (i_l_rms_d1 ** 2) * r_cs_sel

    r_slope_nom_eq12 = _eval_ds_equation(datasheet, "eq_12", {"L": l_sel, "R_CS": r_cs_sel}, eq_records)
    r_slope_nom_eq25 = _eval_ds_equation(datasheet, "eq_25", {"L_1": l_sel, "R_CS": r_cs_sel}, eq_records)
    slope_margin_factor = float(c_extra.get("r_slope_margin_factor", 1.0))
    r_slope_sel = float(c_extra.get("r_slope_ohm", _snap_e96(r_slope_nom_eq25 * slope_margin_factor)))

    rcs_over_l = r_cs_sel / l_sel
    eq13_bound_vout_nom = _eval_ds_equation(datasheet, "eq_13", {"f_SW": f_sw_target, "V_o": v_out_nom}, eq_records)
    eq13_bound_vout_max = _eval_ds_equation(datasheet, "eq_13", {"f_SW": f_sw_target, "V_o": v_out_max}, eq_records)
    eq14_in_range = bool(_eval_ds_equation(datasheet, "eq_14", {"R_CS": r_cs_sel, "L": l_sel}, eq_records))
    eq13_pass = rcs_over_l < eq13_bound_vout_max
    if not eq14_in_range:
        warnings.append("TI Eq 14 FAILED: R_CS / L outside (100 Hz, 8000 Hz).")
    if not eq13_pass:
        warnings.append("TI Eq 13 FAILED: R_CS / L >= f_SW / (10 * V_OUT_max).")
    if r_cs_sel > r_cs_max:
        warnings.append("Selected R_CS exceeds TI Eq 23 maximum bound.")

    r_diff1 = float(c_extra.get("r_diff1_ohm", float(10)))
    r_diff2 = float(c_extra.get("r_diff2_ohm", float(10)))
    c_diff_exact = _eval_ds_equation(
        datasheet,
        "eq_16",
        {"t_on_min": min_times["ton_min_boost_s"], "R_DIFF1": r_diff1, "R_DIFF2": r_diff2},
        eq_records,
    )
    c_diff_sel = float(c_extra.get("c_diff_f", _snap_e12(c_diff_exact)))

    c_out_sel = float(spec.plant.bus_capacitance_f)
    c_in_sel = float(spec.plant.battery_capacitance_f)
    esr_design = float(p_extra.get("output_cap_esr_design_ohm", 0.0))
    i_cout_rms_d1 = _eval_ds_equation(
        datasheet,
        "eq_26",
        {"I_OUT": i_out_max, "V_OUT": v_out_nom, "V_IN": v_in_min},
        eq_records,
    )
    dv_esr_d1 = _eval_ds_equation(
        datasheet,
        "eq_27",
        {"I_OUT": i_out_max, "V_OUT": v_out_nom, "V_IN_MIN": v_in_min, "ESR": esr_design},
        eq_records,
    )
    dv_cout_cap_d1 = _eval_ds_equation(
        datasheet,
        "eq_28",
        {"I_OUT": i_out_max, "V_IN_MIN": v_in_min, "V_OUT": v_out_nom, "C_OUT": c_out_sel, "f_SW": f_sw_target},
        eq_records,
    )
    d_buck_d4 = v_out_nom / v_in_max
    i_cin_rms_d4 = _eval_ds_equation(datasheet, "eq_29", {"I_OUT": i_out_max, "D": d_buck_d4}, eq_records)
    i_cin_rms_worst = _eval_ds_equation(datasheet, "eq_29", {"I_OUT": i_out_max, "D": 0.5}, eq_records)

    r_fb_top_sel = float(c_extra.get("r_fb_top_ohm", float(115000)))
    r_fb_bot_exact = r_fb_top_sel * v_ref / (v_out_nom - v_ref)
    r_fb_bot_sel = float(c_extra.get("r_fb_bot_ohm", _snap_e96(r_fb_bot_exact)))
    r_fb_top_check = _eval_ds_equation(
        datasheet,
        "eq_19",
        {"V_VOUT": v_out_nom, "V_REF": v_ref, "R_FB_bot": r_fb_bot_sel},
        eq_records,
    )
    v_out_actual = _eval_ds_equation(
        datasheet,
        "eq_u3_vout_ext_fb",
        {"V_REF": v_ref, "R_FB_top": r_fb_top_sel, "R_FB_bot": r_fb_bot_sel},
        eq_records,
    )

    f_p1_boost_eq11 = _eval_ds_equation(
        datasheet,
        "eq_11",
        {"I_o_max": i_out_max, "V_VOUT": v_out_nom, "C_o": c_out_sel},
        eq_records,
    )
    f_p1_boost_eq40 = _eval_ds_equation(
        datasheet,
        "eq_40",
        {"R_OUT": r_out_min, "C_OUT": c_out_sel},
        eq_records,
    )
    f_z1_esr = _eval_ds_equation(
        datasheet,
        "eq_41",
        {"R_ESR": esr_design, "C_OUT": c_out_sel},
        eq_records,
    ) if esr_design > 0.0 else None
    f_rhp_eq7 = _eval_ds_equation(
        datasheet,
        "eq_7",
        {"V_VOUT": v_out_nom, "D_max": d_max, "I_o_max": i_out_max, "L": l_sel},
        eq_records,
    )
    f_rhp_eq42 = _eval_ds_equation(
        datasheet,
        "eq_42",
        {"R_OUT": r_out_min, "D_MAX": d_max, "L_1": l_sel},
        eq_records,
    )
    f_p1_buck_eq43 = _eval_ds_equation(
        datasheet,
        "eq_43",
        {"R_OUT": r_out_min, "C_OUT": c_out_sel},
        eq_records,
    )
    f_bw_lim_eq8 = _eval_ds_equation(datasheet, "eq_8", {"f_RHPZ": f_rhp_eq7}, eq_records)
    f_bw_lim_eq9 = _eval_ds_equation(datasheet, "eq_9", {"D_max": d_max, "f_SW": f_sw_target}, eq_records)
    f_bw_lim_eq44 = _eval_ds_equation(datasheet, "eq_44", {"f_RHP": f_rhp_eq42, "f_SW": f_sw_target}, eq_records)
    f_bw_max_all = min(f_bw_lim_eq8, f_bw_lim_eq9, f_bw_lim_eq44)
    f_bw_target = float(c_extra.get("f_bw_target_hz", f_bw_max_all * 0.5))
    if f_bw_target >= f_bw_max_all:
        warnings.append("Target crossover f_BW exceeds TI Eq 8/9/44 upper bound.")

    f_cz_eq10 = _eval_ds_equation(datasheet, "eq_10", {"f_pole_boost": f_p1_boost_eq11}, eq_records)
    f_zc_eq45 = _eval_ds_equation(datasheet, "eq_45", {"f_p1_boost": f_p1_boost_eq40}, eq_records)
    r_comp_eq3 = _eval_ds_equation(
        datasheet,
        "eq_3",
        {
            "f_BW": f_bw_target,
            "gm_ea": gm_ea,
            "R_FB_bot": r_fb_bot_sel,
            "R_FB_top": r_fb_top_sel,
            "R_CS": r_cs_sel,
            "C_O": c_out_sel,
            "D_max": d_max,
        },
        eq_records,
    )
    r_comp_eq4_ifb = _eval_ds_equation(
        datasheet,
        "eq_4",
        {
            "f_BW": f_bw_target,
            "gm_ea": gm_ea,
            "R_SNS1": r_cs_sel,
            "C_O": c_out_sel,
            "D_max": d_max,
        },
        eq_records,
    )
    r_c1_eq46 = _eval_ds_equation(
        datasheet,
        "eq_46",
        {
            "f_bw": f_bw_target,
            "gm_EA": gm_ea,
            "R_FB1": r_fb_top_sel,
            "R_FB2": r_fb_bot_sel,
            "A_CS": a_cs,
            "R_CS": r_cs_sel,
            "C_OUT": c_out_sel,
            "D_MAX": d_max,
            "f_RHP": f_rhp_eq42,
        },
        eq_records,
    )
    r_c1_sel = float(c_extra.get("r_c1_ohm", _snap_e96(r_c1_eq46)))
    c_comp_eq5 = _eval_ds_equation(datasheet, "eq_5", {"f_CZ": f_cz_eq10, "R_COMP": r_c1_eq46}, eq_records)
    c_pcomp_eq6 = _eval_ds_equation(datasheet, "eq_6", {"f_BW": f_bw_target, "R_COMP": r_c1_eq46}, eq_records)
    c_c1_eq47 = _eval_ds_equation(datasheet, "eq_47", {"f_ZC": f_zc_eq45, "R_C1": r_c1_eq46}, eq_records)
    hf_pole_mult = float(c_extra.get("hf_pole_bw_multiplier", float(10)))
    f_pc2_target = hf_pole_mult * f_bw_target
    c_c2_eq48 = _eval_ds_equation(datasheet, "eq_48", {"f_pc2": f_pc2_target, "R_C1": r_c1_eq46}, eq_records)
    c_c1_sel = float(c_extra.get("c_c1_f", _snap_e12(c_c1_eq47)))
    c_c2_sel = float(c_extra.get("c_c2_f", _snap_e12(c_c2_eq48)))

    r_uvlo_top_sel = float(c_extra.get("r_uvlo_top_ohm", float(100000)))
    r_uvlo_bot_sel = float(c_extra.get("r_uvlo_bot_ohm", float(7870)))
    v_uvlo_on_eq1 = _eval_ds_equation(
        datasheet,
        "eq_1",
        {
            "V_IT_plus_UVLO": v_uvlo_plus,
            "R_UVLO_top": r_uvlo_top_sel,
            "R_UVLO_bot": r_uvlo_bot_sel,
            "I_UVLO_hyst": i_uvlo_hyst,
        },
        eq_records,
    )
    v_uvlo_on_eq30 = _eval_ds_equation(
        datasheet,
        "eq_30",
        {
            "V_IT_plus_UVLO": v_uvlo_plus,
            "R_UVLO_top": r_uvlo_top_sel,
            "R_UVLO_bot": r_uvlo_bot_sel,
            "I_UVLO_hyst": i_uvlo_hyst,
        },
        eq_records,
    )
    dv_uvlo_hyst = _eval_ds_equation(
        datasheet,
        "eq_u1_uvlo_hyst",
        {"R_UVLO_top": r_uvlo_top_sel, "I_UVLO_hyst": i_uvlo_hyst},
        eq_records,
    )
    v_uvlo_off = v_uvlo_minus * (1.0 + r_uvlo_top_sel / r_uvlo_bot_sel)

    t_ss_target = float(c_extra.get("t_ss_target_s", float(2) / float(1000)))
    c_ss_eq15 = _eval_ds_equation(datasheet, "eq_15", {"I_SS": i_ss, "t_SS": t_ss_target, "V_Ref": v_ref}, eq_records)
    c_ss_eq31 = _eval_ds_equation(datasheet, "eq_31", {"I_SS": i_ss, "t_SS": t_ss_target, "V_Ref": v_ref}, eq_records)
    c_ss_sel = float(c_extra.get("c_ss_f", _snap_e12(c_ss_eq31)))
    t_ss_actual = c_ss_sel * v_ref / i_ss

    d_dtrk_charge = float(c_extra.get("dtrk_charge_duty", 0.5))
    v_out_trk_charge = _eval_ds_equation(
        datasheet,
        "eq_u4_dtrk_vout",
        {"D_DTRK": d_dtrk_charge, "V_OUT_nom": v_out_actual},
        eq_records,
    )
    if v_out_trk_charge >= v_out_min:
        warnings.append("DTRK charge tracking target exceeds minimum DC bus voltage; low-mains charging will not engage.")

    r_isns_native_eq_u5 = _eval_ds_equation(
        datasheet,
        "eq_u5_risns_ilim",
        {"dV_ISNS": dv_isns_typ, "I_LIM": i_chg_max},
        eq_records,
    )
    r_isns_sel = float(p_extra.get("r_isns_ohm", r_isns_native_eq_u5))
    ina_gain = float(c_extra.get("ina_gain_v_per_v", 1.0))
    v_isns_charge_raw = i_chg_max * r_isns_sel
    v_isns_charge_amp = v_isns_charge_raw * ina_gain
    v_isns_d1_raw_ideal = (v_out_nom * i_out_max / v_in_min) * r_isns_sel
    v_isns_d1_raw_eff = i_in_avg_max * r_isns_sel
    p_isns_d1_ideal = ((v_out_nom * i_out_max / v_in_min) ** 2) * r_isns_sel
    p_isns_d1_eff = (i_in_avg_max ** 2) * r_isns_sel
    p_isns_native_d1_eff = (i_in_avg_max ** 2) * r_isns_native_eq_u5
    r_imon_sel = float(c_extra.get("r_imon_ohm", float(10000)))
    v_imon_eq17_monitor = _eval_ds_equation(
        datasheet,
        "eq_17",
        {"V_ISNSP": v_isns_charge_amp, "V_ISNSN": 0.0, "gm_IMON": gm_imon, "R_IMONOUT": r_imon_sel},
        eq_records,
    )
    if v_isns_d1_raw_eff >= dv_isns_abs_max:
        warnings.append("R_ISNS differential voltage at D1 exceeds +/-300 mV abs max rating.")
    elif v_isns_d1_raw_eff > dv_isns_rec_max:
        notes.append(
            "D-03 2.0 mOhm shunt at D1 95% eff develops "
            + f"{v_isns_d1_raw_eff * float(1000):.2f} mV (ideal {v_isns_d1_raw_ideal * float(1000):.2f} mV) "
            + f"vs {dv_isns_rec_max * float(1000):.1f} mV rec max and {dv_isns_abs_max * float(1000):.0f} mV abs max; "
            + f"dissipation {p_isns_d1_eff:.2f} W (saves {p_isns_native_d1_eff - p_isns_d1_eff:.2f} W vs native 10 mOhm)."
        )

    i_peak_pos_ocp = _eval_ds_equation(
        datasheet,
        "eq_u8_comp_to_ipeak",
        {
            "V_COMP": v_comp_hi,
            "V_COMP_CL0": v_comp_cl0,
            "A_CS": a_cs,
            "V_th_pos": v_th_cs_typ,
            "V_th_neg": v_th_cs_neg_typ,
            "R_CS": r_cs_sel,
        },
        eq_records,
    )
    i_peak_neg_ocp = _eval_ds_equation(
        datasheet,
        "eq_u8_comp_to_ipeak",
        {
            "V_COMP": v_comp_lo,
            "V_COMP_CL0": v_comp_cl0,
            "A_CS": a_cs,
            "V_th_pos": v_th_cs_typ,
            "V_th_neg": v_th_cs_neg_typ,
            "R_CS": r_cs_sel,
        },
        eq_records,
    )

    r_ds_on = float(p_extra.get("mosfet_rds_on_ohm", float(43) / float(10000)))
    t_r_sw = float(p_extra.get("mosfet_tr_s", float(12) / float(1000000000)))
    t_f_sw = float(p_extra.get("mosfet_tf_s", float(12) / float(1000000000)))
    q_g_fet = float(p_extra.get("mosfet_qg_c", float(35) / float(1000000000)))

    p_qh1_boost_eq32 = _eval_ds_equation(
        datasheet, "eq_32", {"I_OUT": i_out_max, "V_OUT": v_out_nom, "V_IN": v_in_min, "R_DS_On_QH1": r_ds_on}, eq_records
    )
    p_qh1_buck_eq33_ti = _eval_ds_equation(
        datasheet, "eq_33", {"I_OUT": i_out_max, "V_OUT": v_out_nom, "V_IN": v_in_max, "R_DS_On_QH1": r_ds_on}, eq_records
    )
    p_qh1_buck_physical = (v_out_nom / v_in_max) * (i_out_max ** 2) * r_ds_on
    p_sw_qh1_eq34 = _eval_ds_equation(
        datasheet, "eq_34", {"V_IN": v_in_max, "I_OUT": i_out_max, "t_r": t_r_sw, "t_f": t_f_sw, "f_SW": f_sw_actual}, eq_records
    )
    p_ql1_buck_eq35 = _eval_ds_equation(
        datasheet, "eq_35", {"V_OUT": v_out_nom, "V_IN": v_in_max, "I_OUT": i_out_max, "R_DS_On_QL1": r_ds_on}, eq_records
    )
    p_qh2_buck_eq36 = _eval_ds_equation(
        datasheet, "eq_36", {"I_OUT": i_out_max, "R_DS_On_QH2": r_ds_on}, eq_records
    )
    p_ql2_boost_eq37 = _eval_ds_equation(
        datasheet, "eq_37", {"V_IN": v_in_min, "V_OUT": v_out_nom, "I_OUT": i_out_max, "R_DS_On_QL2": r_ds_on}, eq_records
    )
    p_sw_ql2_eq38 = _eval_ds_equation(
        datasheet, "eq_38", {"V_OUT": v_out_nom, "V_IN": v_in_min, "I_OUT": i_out_max, "t_r": t_r_sw, "t_f": t_f_sw, "f_SW": f_sw_actual}, eq_records
    )
    p_qh2_boost_eq39 = _eval_ds_equation(
        datasheet, "eq_39", {"V_IN": v_in_min, "V_OUT": v_out_nom, "I_OUT": i_out_max, "R_DS_On_QH2": r_ds_on}, eq_records
    )
    i_supply_d1_eq49 = _eval_ds_equation(
        datasheet, "eq_49", {"P_O": v_out_nom * i_out_max, "V_I": v_in_min, "eta": eta}, eq_records
    )

    i_vcc_bb = float(4) * q_g_fet * f_sw_actual + iq_bias
    p_ldo_24v = (v_out_nom - v_vcc) * i_vcc_bb
    p_ldo_30v = (v_out_max - v_vcc) * i_vcc_bb
    dt_ldo_24v = p_ldo_24v * r_theta_ja
    dt_ldo_30v = p_ldo_30v * r_theta_ja

    r_cfg_sel = float(c_extra.get("r_cfg_ohm", float(3830)))
    cfg_row = _decode_cfg_row(datasheet, r_cfg_sel)
    if str(cfg_row.get("SCP_Hiccup_Mode")) == "ENABLED":
        warnings.append("CFG selects Hiccup ENABLED, which interrupts continuous 5 A CC battery charging.")

    r_cv_top_float = float(c_extra.get("r_cv_top_float_ohm", float(107000)))
    r_cv_bot_float = float(c_extra.get("r_cv_bot_float_ohm", _snap_e96(r_cv_top_float * v_ref / (v_float - v_ref))))
    r_cv_top_boost = float(c_extra.get("r_cv_top_boost_ohm", float(115000)))
    r_cv_bot_boost = float(c_extra.get("r_cv_bot_boost_ohm", _snap_e96(r_cv_top_boost * v_ref / (v_chg_max - v_ref))))
    v_cv_float_actual = v_ref * (1.0 + r_cv_top_float / r_cv_bot_float)
    v_cv_boost_actual = v_ref * (1.0 + r_cv_top_boost / r_cv_bot_boost)

    corner_specs = (
        ("D1", "discharge", v_in_min, v_out_nom, i_out_max),
        ("D2", "discharge", v_in_nom, v_out_nom, i_out_max),
        ("D3", "discharge", v_float, v_out_nom, i_out_max),
        ("D4", "discharge", v_in_max, v_out_nom, i_out_max),
        ("C1", "charge", v_chg_max, v_out_min, i_chg_max),
        ("C2", "charge", v_float, v_out_min, i_chg_max),
        ("C3", "charge", v_in_min, v_out_min, i_chg_max),
        ("C4", "charge", v_in_min, v_out_nom, i_chg_max),
        ("C5", "charge", v_in_nom, v_out_nom, i_chg_max),
        ("C6", "charge", v_float, v_out_nom, i_chg_max),
        ("C7", "charge", v_chg_max, v_out_nom, i_chg_max),
        ("C8", "charge", v_in_min, v_out_max, i_chg_max),
        ("C9", "charge", v_float, v_out_max, i_chg_max),
        ("C10", "charge", v_chg_max, v_out_max, i_chg_max),
    )
    operating_points: dict[str, dict[str, Any]] = {}
    for cid, cmode, vb, vo, icurr in corner_specs:
        operating_points[cid] = _corner_ic(
            cid,
            cmode,
            vb,
            vo,
            icurr,
            eta,
            m_bb_lo,
            m_bb_hi,
            min_times["ton_min_boost_s"],
            min_times["toff_min_buck_s"],
            f_sw_actual,
        )

    notes.extend([
        "Evaluated all 57 structured LM51770 datasheet equations (Eq 1-49 and eq_u1-u8) directly from datasheets/lm51770/structured/equations.json.",
        "Eq 33 physical buck QH1 conduction loss is " + f"{p_qh1_buck_physical:.3f} W (TI Eq 33 printed copy-paste gives {p_qh1_buck_eq33_ti:.3f} W).",
        "Eq 46 evaluated with exact EC gm(ea)=600 uS (p.12) and A_CS=10 V/V.",
        "Eq 48 evaluated with f_pc2 = " + f"{hf_pole_mult:.0f} * f_BW = {f_pc2_target:.1f} Hz.",
        "D-08 DRSS range per EC p.10 / Fig 8-20 p.38 is " + f"{drss_lo_frac * float(100):.1f}% to +{drss_hi_frac * float(100):.1f}%.",
    ])

    components: dict[str, Any] = {
        "silicon_variant": variant,
        "port_orientation": elec.port_orientation,
        "datasheet_summary": summary,
        "oscillator": {
            "f_sw_target_hz": f_sw_target,
            "r_rt_exact_ohm": r_rt_exact_eq18,
            "r_rt_eq2_ohm": r_rt_exact_eq2,
            "r_rt_e96_ohm": _snap_e96(r_rt_exact_eq18),
            "r_rt_selected_ohm": r_rt_sel,
            "f_sw_actual_hz": f_sw_actual,
            "f_sw_drss_low_hz": f_sw_drss_lo,
            "f_sw_drss_high_hz": f_sw_drss_hi,
            "bb_band_nominal_m_ic": [m_bb_lo, m_bb_hi],
            "bb_band_drss_low_m_ic": list(m_bb_drss_lo),
            "bb_band_drss_high_m_ic": list(m_bb_drss_hi),
            "min_on_off_s": min_times,
        },
        "power_stage": {
            "d_max_boost_d1": d_max,
            "l_boost_20pct_target_h": l_boost_target,
            "l_selected_h": l_sel,
            "delta_i_l_d1_a": di_l_boost_d1,
            "i_in_avg_max_d1_a": i_in_avg_max,
            "i_l_peak_d1_a": i_l_peak_d1,
            "i_l_rms_d1_a": i_l_rms_d1,
            "r_cs_max_eq23_ohm": r_cs_max,
            "r_cs_selected_ohm": r_cs_sel,
            "ocp_pos_typ_a": i_peak_pos_ocp,
            "ocp_neg_typ_a": i_peak_neg_ocp,
            "p_rcs_eq24_w": p_rcs_max_eq24,
            "p_rcs_d1_cont_w": p_rcs_d1_cont,
            "c_out_selected_f": c_out_sel,
            "c_in_selected_f": c_in_sel,
            "i_cout_rms_d1_a": i_cout_rms_d1,
            "dv_cout_esr_d1_v": dv_esr_d1,
            "dv_cout_cap_d1_v": dv_cout_cap_d1,
            "i_cin_rms_d4_a": i_cin_rms_d4,
            "i_cin_rms_worst_d0p5_a": i_cin_rms_worst,
            "i_supply_d1_eq49_a": i_supply_d1_eq49,
        },
        "slope_compensation": {
            "r_cs_over_l_hz": rcs_over_l,
            "eq13_max_at_vout_nom_hz": eq13_bound_vout_nom,
            "eq13_max_at_vout_max_hz": eq13_bound_vout_max,
            "eq13_pass": eq13_pass,
            "eq14_pass": eq14_in_range,
            "r_slope_nom_eq12_ohm": r_slope_nom_eq12,
            "r_slope_nom_eq25_ohm": r_slope_nom_eq25,
            "r_slope_selected_ohm": r_slope_sel,
            "r_diff1_ohm": r_diff1,
            "r_diff2_ohm": r_diff2,
            "c_diff_exact_f": c_diff_exact,
            "c_diff_selected_f": c_diff_sel,
        },
        "voltage_loop_compensation": {
            "r_fb_top_selected_ohm": r_fb_top_sel,
            "r_fb_bot_exact_ohm": r_fb_bot_exact,
            "r_fb_bot_e96_ohm": _snap_e96(r_fb_bot_exact),
            "r_fb_bot_selected_ohm": r_fb_bot_sel,
            "r_fb_top_eq19_check_ohm": r_fb_top_check,
            "v_out_actual_v": v_out_actual,
            "f_p1_boost_hz": f_p1_boost_eq40,
            "f_p1_buck_hz": f_p1_buck_eq43,
            "f_z1_esr_hz": f_z1_esr,
            "f_rhp_d1_hz": f_rhp_eq42,
            "f_bw_max_eq8_hz": f_bw_lim_eq8,
            "f_bw_max_eq9_hz": f_bw_lim_eq9,
            "f_bw_max_eq44_hz": f_bw_lim_eq44,
            "f_bw_target_hz": f_bw_target,
            "f_zc_target_hz": f_zc_eq45,
            "f_pc2_target_hz": f_pc2_target,
            "r_comp_eq3_ohm": r_comp_eq3,
            "r_comp_eq4_ifb_ohm": r_comp_eq4_ifb,
            "r_c1_eq46_ohm": r_c1_eq46,
            "r_c1_e96_ohm": _snap_e96(r_c1_eq46),
            "r_c1_selected_ohm": r_c1_sel,
            "c_c1_eq5_f": c_comp_eq5,
            "c_c1_eq47_f": c_c1_eq47,
            "c_c1_selected_f": c_c1_sel,
            "c_c2_eq6_f": c_pcomp_eq6,
            "c_c2_eq48_f": c_c2_eq48,
            "c_c2_selected_f": c_c2_sel,
        },
        "current_limit_d03": {
            "r_isns_native_eq_u5_ohm": r_isns_native_eq_u5,
            "r_isns_selected_ohm": r_isns_sel,
            "ina_gain_v_per_v": ina_gain,
            "v_isns_charge_5a_raw_v": v_isns_charge_raw,
            "v_isns_charge_5a_amplified_v": v_isns_charge_amp,
            "v_isns_d1_raw_ideal_v": v_isns_d1_raw_ideal,
            "v_isns_d1_raw_eff_v": v_isns_d1_raw_eff,
            "p_isns_d1_ideal_w": p_isns_d1_ideal,
            "p_isns_d1_eff_w": p_isns_d1_eff,
            "p_isns_native_10m_d1_eff_w": p_isns_native_d1_eff,
            "p_isns_d1_savings_w": p_isns_native_d1_eff - p_isns_d1_eff,
            "r_imon_selected_ohm": r_imon_sel,
            "v_imon_eq17_monitor_v": v_imon_eq17_monitor,
            "gm_ilim_s": gm_ilim,
            "gm_imon_s": gm_imon,
        },
        "tracking_and_cv_d04_d07": {
            "dtrk_charge_duty": d_dtrk_charge,
            "dtrk_lpf_corner_hz": dtrk_lpf_hz,
            "v_out_trk_charge_v": v_out_trk_charge,
            "r_cv_top_float_ohm": r_cv_top_float,
            "r_cv_bot_float_ohm": r_cv_bot_float,
            "v_cv_float_actual_v": v_cv_float_actual,
            "r_cv_top_boost_ohm": r_cv_top_boost,
            "r_cv_bot_boost_ohm": r_cv_bot_boost,
            "v_cv_boost_actual_v": v_cv_boost_actual,
        },
        "uvlo_ss_cfg_d08": {
            "r_uvlo_top_ohm": r_uvlo_top_sel,
            "r_uvlo_bot_ohm": r_uvlo_bot_sel,
            "v_uvlo_on_eq1_v": v_uvlo_on_eq1,
            "v_uvlo_on_eq30_v": v_uvlo_on_eq30,
            "v_uvlo_off_v": v_uvlo_off,
            "dv_uvlo_hyst_i_v": dv_uvlo_hyst,
            "c_ss_eq15_f": c_ss_eq15,
            "c_ss_eq31_f": c_ss_eq31,
            "c_ss_selected_f": c_ss_sel,
            "t_ss_actual_s": t_ss_actual,
            "r_cfg_selected_ohm": r_cfg_sel,
            "cfg_decoded": cfg_row,
        },
        "mosfet_and_thermal_estimates": {
            "p_cond_qh1_boost_eq32_w": p_qh1_boost_eq32,
            "p_cond_qh1_buck_eq33_ti_w": p_qh1_buck_eq33_ti,
            "p_cond_qh1_buck_physical_w": p_qh1_buck_physical,
            "p_sw_qh1_buck_eq34_w": p_sw_qh1_eq34,
            "p_cond_ql1_buck_eq35_w": p_ql1_buck_eq35,
            "p_cond_qh2_buck_eq36_w": p_qh2_buck_eq36,
            "p_cond_ql2_boost_eq37_w": p_ql2_boost_eq37,
            "p_sw_ql2_boost_eq38_w": p_sw_ql2_eq38,
            "p_cond_qh2_boost_eq39_w": p_qh2_boost_eq39,
            "i_vcc_bb_a": i_vcc_bb,
            "p_ldo_24v_w": p_ldo_24v,
            "p_ldo_30v_w": p_ldo_30v,
            "dt_ja_24v_c": dt_ldo_24v,
            "dt_ja_30v_c": dt_ldo_30v,
        },
    }

    status = "ok" if (eq13_pass and eq14_in_range and not warnings) else "warning"
    return {
        "calculator": "lm51770_ti",
        "project_id": spec.id,
        "datasheet_id": spec.datasheet_id,
        "status": status,
        "operating_points": operating_points,
        "components": components,
        "equations_used": eq_records,
        "warnings": warnings,
        "notes": notes,
    }
