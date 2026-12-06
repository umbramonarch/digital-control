from __future__ import annotations

from collections.abc import Callable
from typing import Any

from powersim.plugins.contracts import PluginSlot
from powersim.plugins.registry import (
    get_plugin,
    has_plugin,
    list_plugins,
    register,
    register_afe,
    register_analyzer,
    register_backend,
    register_calculator,
    register_controller,
    register_ic,
    register_parity,
    register_plant,
    register_sil_verifier,
    register_stimulus,
    register_topology_schema,
)

_BUILTINS_LOADED = False


def register_builtin_plugins() -> None:
    global _BUILTINS_LOADED
    if _BUILTINS_LOADED:
        return

    from catalog.afe.buck_afe import build_buck_afe
    from catalog.afe.lm51770_board_afe import build_lm51770_board_afe
    from catalog.afe.sbb_ideal_afe import build_sbb_ideal_afe
    from catalog.analyzers import (
        analyze_buck_control,
        analyze_buck_thermal,
        analyze_buck_wca,
        analyze_lm51770_thermal,
        analyze_lm51770_wca,
        analyze_sbb_control,
        build_buck_ac_sweep_blueprint,
        build_sbb_ac_sweep_blueprint,
    )
    from catalog.calculators.lm51770_ti import calculate_lm51770_ti
    from catalog.controllers.c_sil_buck_ocp import build_c_sil_buck_ocp
    from catalog.controllers.c_sil_sbb import build_c_sil
    from catalog.controllers.lm51770_supervisor import build_lm51770_supervisor
    from catalog.controllers.open_loop_buck import build_open_loop_buck
    from catalog.controllers.open_loop_sbb import build_open_loop
    from catalog.ics.lm51770 import build_lm51770_ic
    from catalog.parity.lm51770_4sbb_parity import audit_lm51770_4sbb_parity
    from catalog.plants.buck_nonsync import build_buck_nonsync
    from catalog.plants.buck_nonsync_detailed import build_buck_nonsync_detailed
    from catalog.plants.sbb_4switch_ideal import build_sbb_4switch_ideal
    from catalog.plants.sbb_4switch_lm51770 import build_sbb_4switch_lm51770
    from catalog.schemas import BUCK_NONSYNC_SCHEMA, SBB_4SWITCH_SCHEMA
    from catalog.sil_verifiers import (
        verify_lm51770_core_sil,
        verify_ocp_control_sil,
        verify_sbb_control_sil,
    )
    from catalog.stimuli.fault_load import build_fault_load
    from catalog.stimuli.ups_bidirectional import build_ups_bidirectional
    from catalog.stimuli.ups_lm51770_stimulus import build_ups_lm51770_stimulus

    register_topology_schema(SBB_4SWITCH_SCHEMA)
    register_topology_schema(BUCK_NONSYNC_SCHEMA)

    register_plant("sbb_4switch_ideal", build_sbb_4switch_ideal)
    register_plant("sbb_4switch_lm51770", build_sbb_4switch_lm51770)
    register_plant("buck_nonsync", build_buck_nonsync)
    register_plant("buck_nonsync_detailed", build_buck_nonsync_detailed)

    register_afe("sbb_ideal_afe", build_sbb_ideal_afe)
    register_afe("lm51770_board_afe", build_lm51770_board_afe)
    register_afe("buck_afe", build_buck_afe)

    register_controller("open_loop_sbb", build_open_loop)
    register_controller("c_sil_sbb", build_c_sil)
    register_controller("lm51770_supervisor", build_lm51770_supervisor)
    register_controller("open_loop_buck", build_open_loop_buck)
    register_controller("c_sil_buck_ocp", build_c_sil_buck_ocp)

    register_stimulus("ups_bidirectional", build_ups_bidirectional)
    register_stimulus("ups_lm51770_stimulus", build_ups_lm51770_stimulus)
    register_stimulus("fault_load", build_fault_load)

    register_calculator("lm51770_ti", calculate_lm51770_ti)

    register_ic("lm51770", build_lm51770_ic)

    register_sil_verifier("lm51770_core_sil", verify_lm51770_core_sil)
    register_sil_verifier("sbb_control_sil", verify_sbb_control_sil)
    register_sil_verifier("ocp_control_sil", verify_ocp_control_sil)

    register_parity("lm51770_4sbb_parity", audit_lm51770_4sbb_parity)

    register_analyzer("sbb_control_analyzer", analyze_sbb_control)
    register_analyzer("sbb_ac_sweep_builder", build_sbb_ac_sweep_blueprint)
    register_analyzer("buck_control_analyzer", analyze_buck_control)
    register_analyzer("buck_ac_sweep_builder", build_buck_ac_sweep_blueprint)
    register_analyzer("lm51770_thermal_analyzer", analyze_lm51770_thermal)
    register_analyzer("lm51770_wca_analyzer", analyze_lm51770_wca)
    register_analyzer("buck_thermal_analyzer", analyze_buck_thermal)
    register_analyzer("buck_wca_analyzer", analyze_buck_wca)

    _BUILTINS_LOADED = True


def get(slot: PluginSlot, name: str) -> Callable[..., Any]:
    register_builtin_plugins()
    return get_plugin(slot, name)


__all__ = [
    "PluginSlot",
    "get",
    "get_plugin",
    "has_plugin",
    "list_plugins",
    "register",
    "register_afe",
    "register_analyzer",
    "register_backend",
    "register_builtin_plugins",
    "register_calculator",
    "register_controller",
    "register_ic",
    "register_parity",
    "register_plant",
    "register_sil_verifier",
    "register_stimulus",
    "register_topology_schema",
]
