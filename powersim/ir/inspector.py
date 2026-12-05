from __future__ import annotations

from typing import Any

from powersim.ir.builder import CircuitBlueprint, DeviceSpec, SubsystemSpec
from powersim.schema.models import DeviceCatalogSpec

_SUBSYSTEM_PIN_DEVICE_TYPES: frozenset[str] = frozenset({
    "electrical_pin",
    "control_in_pin",
    "control_out_pin",
})


def _validate_device(
    dev: DeviceSpec,
    target_key: str,
    catalog: DeviceCatalogSpec | None,
    erc_errors: list[dict[str, str]],
) -> None:
    if catalog is not None and dev.type not in catalog.devices:
        erc_errors.append({
            "code": "ERC_UNKNOWN_DEVICE_TYPE",
            "target": target_key,
            "message": "unknown device type " + dev.type + " on " + target_key,
        })
    if dev.type == "capacitor" and "Vinit" not in dev.parameters:
        erc_errors.append({
            "code": "ERC_MISSING_CAPACITOR_VINIT",
            "target": target_key,
            "message": "capacitor " + target_key + " is missing Vinit parameter",
        })
    if dev.type == "inductor" and "Iinit" not in dev.parameters:
        erc_errors.append({
            "code": "ERC_MISSING_INDUCTOR_IINIT",
            "target": target_key,
            "message": "inductor " + target_key + " is missing Iinit parameter",
        })


def _inspect_subsystem(
    sub: SubsystemSpec,
    catalog: DeviceCatalogSpec | None,
    erc_errors: list[dict[str, str]],
) -> set[str]:
    declared_pins: set[str] = set()
    if sub.symbol_size is not None:
        sym_w, sym_h = int(sub.symbol_size[0]), int(sub.symbol_size[1])
        if sym_w <= 0 or sym_h <= 0:
            erc_errors.append({
                "code": "ERC_INVALID_SYMBOL_SIZE",
                "target": sub.key,
                "message": "subsystem " + sub.key + " symbol_size must be positive",
            })
    else:
        sym_w, sym_h = 0, 0

    for pin in sub.pins:
        if pin.name in declared_pins:
            erc_errors.append({
                "code": "ERC_DUPLICATE_SUBSYSTEM_PIN",
                "target": sub.key + "." + pin.name,
                "message": "duplicate pin " + pin.name + " on subsystem " + sub.key,
            })
        else:
            declared_pins.add(pin.name)
        if pin.location is not None and sub.symbol_size is not None:
            px, py = int(pin.location[0]), int(pin.location[1])
            on_bounds = (
                0 <= px <= sym_w
                and 0 <= py <= sym_h
                and (px == 0 or px == sym_w or py == 0 or py == sym_h)
            )
            if not on_bounds:
                erc_errors.append({
                    "code": "ERC_INVALID_PIN_LOCATION",
                    "target": sub.key + "." + pin.name,
                    "message": "pin " + pin.name + " location lies outside symbol boundary on " + sub.key,
                })

    inner_devices: dict[str, DeviceSpec] = {}
    for dev in sub.devices:
        full_key = sub.key + "." + dev.key
        if dev.key in inner_devices:
            erc_errors.append({
                "code": "ERC_DUPLICATE_DEVICE",
                "target": full_key,
                "message": "duplicate subsystem device key: " + full_key,
            })
        else:
            inner_devices[dev.key] = dev
        _validate_device(dev, full_key, catalog, erc_errors)

    for pin_name in sorted(declared_pins):
        pin_dev = inner_devices.get(pin_name)
        if pin_dev is None or pin_dev.type not in _SUBSYSTEM_PIN_DEVICE_TYPES:
            erc_errors.append({
                "code": "ERC_MISSING_SUBSYSTEM_PIN_DEVICE",
                "target": sub.key + "." + pin_name,
                "message": "declared subsystem pin " + pin_name + " has no matching pin device inside " + sub.key,
            })

    for net in sub.nets:
        full_net = sub.key + ":" + net.key
        if len(net.endpoints) < 2:
            erc_errors.append({
                "code": "ERC_DANGLING_NET",
                "target": full_net,
                "message": "subsystem net " + full_net + " has fewer than 2 endpoints (" + str(len(net.endpoints)) + ")",
            })
        for ep in net.endpoints:
            if "." not in ep:
                erc_errors.append({
                    "code": "ERC_MALFORMED_ENDPOINT",
                    "target": full_net,
                    "message": "malformed endpoint " + ep + " in subsystem net " + full_net,
                })
                continue
            dev_key = ep.split(".", 1)[0]
            if dev_key not in inner_devices:
                erc_errors.append({
                    "code": "ERC_UNKNOWN_NET_DEVICE",
                    "target": full_net,
                    "message": "subsystem net " + full_net + " references unknown device " + dev_key,
                })

    for scope in sub.scopes:
        if scope.device not in inner_devices:
            erc_errors.append({
                "code": "ERC_UNKNOWN_SCOPE_DEVICE",
                "target": sub.key + "." + scope.device,
                "message": "subsystem scope references unknown device " + sub.key + "." + scope.device,
            })

    return declared_pins


def inspect_blueprint(
    blueprint: CircuitBlueprint,
    catalog: DeviceCatalogSpec | None = None,
) -> dict[str, Any]:
    erc_errors: list[dict[str, str]] = []
    seen_devices: set[str] = set()
    device_map: dict[str, str] = {}
    seen_subsystems: set[str] = set()
    subsystem_pins: dict[str, set[str]] = {}

    if not blueprint.devices and not blueprint.subsystems:
        erc_errors.append({
            "code": "ERC_EMPTY_BLUEPRINT",
            "target": blueprint.design_name,
            "message": "blueprint has no devices",
        })

    for dev in blueprint.devices:
        if dev.key in seen_devices:
            erc_errors.append({
                "code": "ERC_DUPLICATE_DEVICE",
                "target": dev.key,
                "message": "duplicate device key: " + dev.key,
            })
        else:
            seen_devices.add(dev.key)
            device_map[dev.key] = dev.type
        _validate_device(dev, dev.key, catalog, erc_errors)

    for sub in blueprint.subsystems:
        if sub.key in seen_subsystems or sub.key in seen_devices:
            erc_errors.append({
                "code": "ERC_DUPLICATE_SUBSYSTEM",
                "target": sub.key,
                "message": "duplicate subsystem key: " + sub.key,
            })
        else:
            seen_subsystems.add(sub.key)
        subsystem_pins[sub.key] = _inspect_subsystem(sub, catalog, erc_errors)

    net_table: list[dict[str, Any]] = []
    for net in blueprint.nets:
        pin_count = len(net.endpoints)
        net_table.append({
            "net": net.key,
            "pin_count": pin_count,
            "endpoints": list(net.endpoints),
        })
        if pin_count < 2:
            erc_errors.append({
                "code": "ERC_DANGLING_NET",
                "target": net.key,
                "message": "net " + net.key + " has fewer than 2 endpoints (" + str(pin_count) + ")",
            })
        for ep in net.endpoints:
            if "." not in ep:
                erc_errors.append({
                    "code": "ERC_MALFORMED_ENDPOINT",
                    "target": net.key,
                    "message": "malformed endpoint " + ep + " in net " + net.key,
                })
                continue
            dev_key, pin_name = ep.split(".", 1)
            if dev_key in seen_subsystems:
                if pin_name not in subsystem_pins.get(dev_key, set()):
                    erc_errors.append({
                        "code": "ERC_UNKNOWN_SUBSYSTEM_PIN",
                        "target": net.key,
                        "message": "net " + net.key + " references undeclared pin " + pin_name + " on subsystem " + dev_key,
                    })
            elif dev_key not in seen_devices:
                erc_errors.append({
                    "code": "ERC_UNKNOWN_NET_DEVICE",
                    "target": net.key,
                    "message": "net " + net.key + " references unknown device " + dev_key,
                })

    for scope in blueprint.scopes:
        if scope.device not in seen_devices and scope.device not in seen_subsystems:
            erc_errors.append({
                "code": "ERC_UNKNOWN_SCOPE_DEVICE",
                "target": scope.device,
                "message": "scope references unknown device " + scope.device,
            })

    seen_signals: set[str] = set()
    for sig in blueprint.signals:
        if sig.key in seen_signals:
            erc_errors.append({
                "code": "ERC_DUPLICATE_SIGNAL",
                "target": sig.key,
                "message": "duplicate signal key: " + sig.key,
            })
        else:
            seen_signals.add(sig.key)

    b_hash = blueprint.blueprint_hash()
    lines: list[str] = [
        "DESIGN " + blueprint.design_name + " [" + b_hash[:12] + "]",
        "COUNTS devices="
        + str(len(blueprint.devices))
        + " subsystems="
        + str(len(blueprint.subsystems))
        + " nets="
        + str(len(blueprint.nets))
        + " scopes="
        + str(len(blueprint.scopes))
        + " signals="
        + str(len(blueprint.signals))
        + " erc_errors="
        + str(len(erc_errors)),
        "DEVICES:",
    ]
    for dev in blueprint.devices:
        pos_str = (
            "(" + str(dev.position[0]) + "," + str(dev.position[1]) + ")"
            if dev.position is not None
            else "auto"
        )
        lines.append("  " + dev.key + ": " + dev.type + " @" + pos_str)
    if blueprint.subsystems:
        lines.append("SUBSYSTEMS:")
        for sub in blueprint.subsystems:
            pos_str = (
                "(" + str(sub.position[0]) + "," + str(sub.position[1]) + ")"
                if sub.position is not None
                else "auto"
            )
            lines.append(
                "  "
                + sub.key
                + ": "
                + sub.name
                + " pins="
                + str(len(sub.pins))
                + " inner_devices="
                + str(len(sub.devices))
                + " @"
                + pos_str
            )
    lines.append("NETS:")
    for row in net_table:
        lines.append("  " + row["net"] + " (" + str(row["pin_count"]) + "): " + ", ".join(row["endpoints"]))
    lines.append("SIGNALS:")
    for sig in blueprint.signals:
        sample_str = (
            " dt=" + str(sig.uniform_sampling_time_s)
            if sig.uniform_sampling_time_s is not None
            else ""
        )
        lines.append("  " + sig.key + " <- " + sig.simba_name + " [" + sig.unit + "]" + sample_str)
    if erc_errors:
        lines.append("ERC_ERRORS:")
        for err in erc_errors:
            lines.append("  [" + err["code"] + "] " + err["message"])

    return {
        "blueprint_hash": b_hash,
        "device_count": len(blueprint.devices),
        "subsystem_count": len(blueprint.subsystems),
        "net_count": len(blueprint.nets),
        "scope_count": len(blueprint.scopes),
        "signal_count": len(blueprint.signals),
        "erc_errors": erc_errors,
        "net_table": net_table,
        "summary_text": "\n".join(lines),
    }
