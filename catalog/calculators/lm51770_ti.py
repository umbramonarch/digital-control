from __future__ import annotations

from typing import Any

from powersim.datasheets import DatasheetPackage, datasheet_summary
from powersim.schema import ProjectSpec


def _corner(
    mode: str,
    v_src_v: float,
    v_dst_v: float,
    i_dst_a: float,
    margin: float,
) -> dict[str, Any]:
    ratio = v_dst_v / v_src_v
    if ratio < 1.0 - margin:
        region = "buck"
        d_buck = ratio
        d_boost = 0.0
        i_l_avg_a = i_dst_a
    elif ratio > 1.0 + margin:
        region = "boost"
        d_buck = 1.0
        d_boost = 1.0 - (v_src_v / v_dst_v)
        i_l_avg_a = i_dst_a * ratio
    else:
        region = "buck_boost"
        d_buck = 1.0 - margin
        d_boost = 1.0 - (d_buck / ratio)
        i_l_avg_a = i_dst_a * max(1.0, ratio)
    return {
        "mode": mode,
        "region": region,
        "v_src_v": v_src_v,
        "v_dst_v": v_dst_v,
        "conversion_ratio": ratio,
        "ideal_duty_buck": d_buck,
        "ideal_duty_boost": d_boost,
        "i_dst_a": i_dst_a,
        "ideal_inductor_avg_current_a": i_l_avg_a,
        "power_w": v_dst_v * i_dst_a,
    }


def calculate_lm51770_ti(
    spec: ProjectSpec,
    datasheet: DatasheetPackage | None = None,
) -> dict[str, Any]:
    elec = spec.electrical
    bus = elec.dc_bus
    bat = elec.battery
    margin = float(spec.control.buck_boost_transition_margin)

    i_chg = float(bat.max_charge_current_a if bat.max_charge_current_a is not None else (bat.nominal_current_a or 1.0))
    i_dis = float(bus.max_discharge_current_a if bus.max_discharge_current_a is not None else (bus.nominal_current_a or 1.0))
    v_float = float(bat.float_voltage_v if bat.float_voltage_v is not None else bat.nominal_voltage_v)
    v_chg_max = float(bat.max_charge_voltage_v if bat.max_charge_voltage_v is not None else bat.max_voltage_v)

    operating_points = {
        "charge_buck_corner": _corner("charge", float(bus.max_voltage_v), float(bat.min_voltage_v), i_chg, margin),
        "charge_nom_float": _corner("charge", float(bus.nominal_voltage_v), v_float, i_chg, margin),
        "charge_boost_corner": _corner("charge", float(bus.min_voltage_v), v_chg_max, i_chg, margin),
        "discharge_buck_corner": _corner("discharge", float(bat.max_voltage_v), float(bus.nominal_voltage_v), i_dis, margin),
        "discharge_nom_corner": _corner("discharge", float(bat.nominal_voltage_v), float(bus.nominal_voltage_v), i_dis, margin),
        "discharge_boost_corner": _corner("discharge", float(bat.min_voltage_v), float(bus.nominal_voltage_v), i_dis, margin),
        "discharge_max_bus_boost": _corner("discharge", float(bat.min_voltage_v), float(bus.max_voltage_v), i_dis, margin),
    }

    max_il_avg_a = max(float(item["ideal_inductor_avg_current_a"]) for item in operating_points.values())
    max_power_w = max(float(item["power_w"]) for item in operating_points.values())

    components: dict[str, Any] = {
        "port_orientation": elec.port_orientation,
        "switching_frequency_hz": float(elec.switching_frequency_hz),
        "baseline_inductance_h": float(spec.plant.inductance_h),
        "baseline_bus_capacitance_f": float(spec.plant.bus_capacitance_f),
        "baseline_battery_capacitance_f": float(spec.plant.battery_capacitance_f),
        "peak_avg_inductor_current_a": max_il_avg_a,
        "max_rated_power_w": max_power_w,
    }

    equations_used: list[dict[str, Any]] = []
    warnings: list[str] = []
    notes: list[str] = [
        "Operating-point envelope computed from spec.electrical without magic constants.",
    ]

    if datasheet is None:
        status = "awaiting_datasheet"
        warnings.append("Datasheet package not loaded; TI LM51770 equation sizing deferred until datasheets/lm51770 is populated.")
    else:
        summary = datasheet_summary(datasheet)
        status = "datasheet_indexed"
        components["datasheet_summary"] = summary
        for eq in datasheet.equations:
            equations_used.append({
                "id": eq.id,
                "ti_equation_number": eq.ti_equation_number,
                "name": eq.name,
                "page": eq.page,
            })
        notes.append("Loaded verified datasheet package " + summary["part_number"] + " for TI equation binding.")

    return {
        "calculator": "lm51770_ti",
        "project_id": spec.id,
        "datasheet_id": spec.datasheet_id,
        "status": status,
        "operating_points": operating_points,
        "components": components,
        "equations_used": equations_used,
        "warnings": warnings,
        "notes": notes,
    }
