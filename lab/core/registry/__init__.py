from typing import Any

_FEATURES: dict[str, Any] = {}
_PLUGINS: dict[tuple[str, str], Any] = {}


def register_feature(feature_id: str, entry: Any) -> Any:
    if feature_id in _FEATURES:
        raise ValueError("duplicate feature registration: " + feature_id)
    _FEATURES[feature_id] = entry
    return entry


def get_feature(feature_id: str) -> Any:
    if feature_id not in _FEATURES:
        raise KeyError("unknown feature: " + feature_id)
    return _FEATURES[feature_id]


def list_features() -> dict[str, Any]:
    return dict(_FEATURES)


def register_plugin(slot: str, plugin_id: str, entry: Any) -> Any:
    key = (slot, plugin_id)
    if key in _PLUGINS:
        raise ValueError(f"duplicate plugin registration: {slot}/{plugin_id}")
    _PLUGINS[key] = entry
    return entry


def get_plugin(slot: str, plugin_id: str) -> Any:
    key = (slot, plugin_id)
    if key not in _PLUGINS:
        raise KeyError(f"unknown plugin: {slot}/{plugin_id}")
    return _PLUGINS[key]


def list_plugins(slot: str | None = None) -> dict[tuple[str, str], Any]:
    if slot is None:
        return dict(_PLUGINS)
    return {k: v for k, v in _PLUGINS.items() if k[0] == slot}
