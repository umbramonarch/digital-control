from __future__ import annotations

from collections.abc import Callable
from typing import Any

from powersim.plugins.contracts import PluginSlot, TopologySchemaBundle

_VALID_SLOTS: tuple[PluginSlot, ...] = (
    "plant",
    "afe",
    "controller",
    "stimulus",
    "calculator",
    "ic",
    "sil_verifier",
    "parity",
    "analyzer",
    "backend",
)

_REGISTRY: dict[PluginSlot, dict[str, Callable[..., Any]]] = {
    slot: {} for slot in _VALID_SLOTS
}
_TOPOLOGY_SCHEMAS: dict[str, TopologySchemaBundle] = {}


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


def register_sil_verifier(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("sil_verifier", name, plugin, overwrite=overwrite)


def register_parity(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("parity", name, plugin, overwrite=overwrite)


def register_analyzer(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("analyzer", name, plugin, overwrite=overwrite)


def register_backend(name: str, plugin: Callable[..., Any], overwrite: bool = False) -> Callable[..., Any]:
    return register("backend", name, plugin, overwrite=overwrite)


def get_plugin(slot: PluginSlot, name: str) -> Callable[..., Any]:
    if slot not in _REGISTRY:
        raise KeyError("unknown plugin slot: " + str(slot))
    bucket = _REGISTRY[slot]
    if name not in bucket:
        available = ", ".join(sorted(bucket.keys()))
        raise KeyError("unsupported " + slot + " plugin '" + name + "'; available: " + available)
    return bucket[name]


def has_plugin(slot: PluginSlot, name: str) -> bool:
    return slot in _REGISTRY and name in _REGISTRY[slot]


def list_plugins(slot: PluginSlot | None = None) -> dict[str, list[str]] | list[str]:
    if slot is not None:
        if slot not in _REGISTRY:
            raise KeyError("unknown plugin slot: " + str(slot))
        return sorted(_REGISTRY[slot].keys())
    return {key: sorted(bucket.keys()) for key, bucket in _REGISTRY.items()}


def register_topology_schema(bundle: TopologySchemaBundle, overwrite: bool = False) -> TopologySchemaBundle:
    key = bundle.topology.strip()
    if not key:
        raise ValueError("topology name must be non-empty")
    if not overwrite and key in _TOPOLOGY_SCHEMAS and _TOPOLOGY_SCHEMAS[key] is not bundle:
        raise ValueError("topology schema already registered: " + key)
    _TOPOLOGY_SCHEMAS[key] = bundle
    return bundle


def get_topology_schema(topology: str) -> TopologySchemaBundle:
    if topology not in _TOPOLOGY_SCHEMAS:
        available = ", ".join(sorted(_TOPOLOGY_SCHEMAS.keys()))
        raise KeyError("unknown topology schema '" + topology + "'; available: " + available)
    return _TOPOLOGY_SCHEMAS[topology]


def has_topology_schema(topology: str) -> bool:
    return topology in _TOPOLOGY_SCHEMAS


def list_topologies() -> list[str]:
    return sorted(_TOPOLOGY_SCHEMAS.keys())
