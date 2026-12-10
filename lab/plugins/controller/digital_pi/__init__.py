from lab.core.registry import register_plugin
from lab.plugins.controller.digital_pi.design import (
    RegulatingCorner,
    build_regulating_corners,
    evaluate_loop_bode,
    evaluate_plant_gid,
    loop_design_equations,
    quantisation_audit,
    tune_pi_grid,
)

register_plugin(
    "controller",
    "digital_pi",
    {
        "corners": build_regulating_corners,
        "bode": evaluate_loop_bode,
        "tune": tune_pi_grid,
    },
)

__all__ = [
    "RegulatingCorner",
    "build_regulating_corners",
    "evaluate_loop_bode",
    "evaluate_plant_gid",
    "loop_design_equations",
    "quantisation_audit",
    "tune_pi_grid",
]
