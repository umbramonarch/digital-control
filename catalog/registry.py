from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

PluginSlot = Literal["plant", "afe", "controller", "stimulus", "calculator", "ic"]

_VALID_SLOTS: tuple[PluginSlot, ...] = (
    "plant",
    "afe",
    "controller",
    "stimulus",
    "calculator",
    "ic",
)

_REGISTRY: dict[PluginSlot, dict[str, Callable[..., Any]]] = {
    slot: {} for slot in _VALID_SLOTS
}
_BUILTINS_LOADED: bool = False


def register(
    slot: PluginSlot,
    name: str,
    plugin: Callable[..., Any],
    overwrite: bool = False,
) -> Callable[..., Any]:
    if slot not in _REGISTRY:
        raise KeyError("unknown plugin slot: " + str(slot))
    if not name.strip():
        raise ValueError("plugin name must be non-empty")
    bucket = _REGISTRY[slot]
    if not overwrite and name in bucket and bucket[name] is not plugin:
        raise ValueError("plugin already registered in slot " + slot + ": " + name)
    bucket[name] = plugin
    return plugin


def register_plant(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("plant", name, plugin, overwrite=overwrite)


def register_afe(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("afe", name, plugin, overwrite=overwrite)


def register_controller(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("controller", name, plugin, overwrite=overwrite)


def register_stimulus(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("stimulus", name, plugin, overwrite=overwrite)


def register_calculator(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("calculator", name, plugin, overwrite=overwrite)


def register_ic(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("ic", name, plugin, overwrite=overwrite)


def register_builtin_plugins() -> None:
    global _BUILTINS_LOADED
    if _BUILTINS_LOADED:
        return
    from catalog.afe.lm51770_board_afe import build_lm51770_board_afe
    from catalog.afe.sbb_ideal_afe import build_sbb_ideal_afe
    from catalog.calculators.lm51770_ti import calculate_lm51770_ti
    from catalog.controllers.c_sil import build_c_sil
    from catalog.controllers.lm51770_supervisor import build_lm51770_supervisor
    from catalog.controllers.open_loop import build_open_loop
    from catalog.ics.lm51770 import build_lm51770_ic
    from catalog.plants.sbb_4switch_ideal import build_sbb_4switch_ideal
    from catalog.plants.sbb_4switch_lm51770 import build_sbb_4switch_lm51770
    from catalog.stimuli.ups_bidirectional import build_ups_bidirectional
    from catalog.stimuli.ups_lm51770_stimulus import build_ups_lm51770_stimulus

    register_plant("sbb_4switch_ideal", build_sbb_4switch_ideal, overwrite=True)
    register_plant("sbb_4switch_lm51770", build_sbb_4switch_lm51770, overwrite=True)
    register_afe("sbb_ideal_afe", build_sbb_ideal_afe, overwrite=True)
    register_afe("lm51770_board_afe", build_lm51770_board_afe, overwrite=True)
    register_controller("open_loop", build_open_loop, overwrite=True)
    register_controller("c_sil", build_c_sil, overwrite=True)
    register_controller("lm51770_supervisor", build_lm51770_supervisor, overwrite=True)
    register_stimulus("ups_bidirectional", build_ups_bidirectional, overwrite=True)
    register_stimulus("ups_lm51770_stimulus", build_ups_lm51770_stimulus, overwrite=True)
    register_calculator("lm51770_ti", calculate_lm51770_ti, overwrite=True)
    register_ic("lm51770", build_lm51770_ic, overwrite=True)
    _BUILTINS_LOADED = True


def get(slot: PluginSlot, name: str) -> Callable[..., Any]:
    register_builtin_plugins()
    if slot not in _REGISTRY:
        raise KeyError("unknown plugin slot: " + str(slot))
    bucket = _REGISTRY[slot]
    if name not in bucket:
        available = ", ".join(sorted(bucket.keys()))
        raise KeyError("unsupported " + slot + " plugin '" + name + "'; available: " + available)
    return bucket[name]


def has_plugin(slot: PluginSlot, name: str) -> bool:
    register_builtin_plugins()
    return slot in _REGISTRY and name in _REGISTRY[slot]


def list_plugins(slot: PluginSlot | None = None) -> dict[str, list[str]] | list[str]:
    register_builtin_plugins()
    if slot is not None:
        if slot not in _REGISTRY:
            raise KeyError("unknown plugin slot: " + str(slot))
        return sorted(_REGISTRY[slot].keys())
    return {key: sorted(bucket.keys()) for key, bucket in _REGISTRY.items()}
