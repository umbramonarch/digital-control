from typing import Any, Callable
from lab.core.schema import SpecModel


def evaluate_margin_table(
    spec: SpecModel,
    corners: list[Any],
    eval_bode_fn: Callable[[Any], dict[str, Any]],
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    min_pm: float | None = None
    min_gm: float | None = None
    all_ok = True

    for c in corners:
        bode = eval_bode_fn(c)
        m = bode["margins"]
        pm = m["pm_deg"]
        gm = m["gm_db"]
        fc = m["fc_hz"]
        f180 = m["f180_hz"]
        passed = (
            pm is not None
            and gm is not None
            and pm >= spec.targets.min_pm_deg
            and gm >= spec.targets.min_gm_db
        )
        if not passed:
            all_ok = False
        if pm is not None and (min_pm is None or pm < min_pm):
            min_pm = pm
        if gm is not None and (min_gm is None or gm < min_gm):
            min_gm = gm
        rows.append({
            "corner_id": c.id,
            "profile": c.profile_name,
            "vin_v": c.vin_v,
            "load_label": c.load_label,
            "iref_a": c.iref_a,
            "temp_c": c.temp_c,
            "fc_hz": fc,
            "pm_deg": pm,
            "f180_hz": f180,
            "gm_db": gm,
            "passed": passed,
        })

    return {
        "ok": all_ok,
        "count": len(rows),
        "min_pm_deg": min_pm,
        "min_gm_db": min_gm,
        "rows": rows,
    }
