from __future__ import annotations

from typing import Any

from powersim.ir.builder import CircuitBlueprint
from powersim.schema.models import DeviceCatalogSpec


def inspect_blueprint(
    blueprint: CircuitBlueprint,
    catalog: DeviceCatalogSpec | None = None,
) -> dict[str, Any]:
    erc_errors: list[dict[str, str]] = []
    seen_devices: set[str] = set()
    device_map: dict[str, str] = {}

    if not blueprint.devices:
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
        if catalog is not None and dev.type not in catalog.devices:
            erc_errors.append({
                "code": "ERC_UNKNOWN_DEVICE_TYPE",
                "target": dev.key,
                "message": "unknown device type " + dev.type + " on " + dev.key,
            })
        if dev.type == "capacitor" and "Vinit" not in dev.parameters:
            erc_errors.append({
                "code": "ERC_MISSING_CAPACITOR_VINIT",
                "target": dev.key,
                "message": "capacitor " + dev.key + " is missing Vinit parameter",
            })
        if dev.type == "inductor" and "Iinit" not in dev.parameters:
            erc_errors.append({
                "code": "ERC_MISSING_INDUCTOR_IINIT",
                "target": dev.key,
                "message": "inductor " + dev.key + " is missing Iinit parameter",
            })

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
            dev_key = ep.split(".", 1)[0]
            if dev_key not in seen_devices:
                erc_errors.append({
                    "code": "ERC_UNKNOWN_NET_DEVICE",
                    "target": net.key,
                    "message": "net " + net.key + " references unknown device " + dev_key,
                })

    for scope in blueprint.scopes:
        if scope.device not in seen_devices:
            erc_errors.append({
                "code": "ERC_UNKNOWN_SCOPE_DEVICE",
                "target": scope.device,
                "message": "scope references unknown device " + scope.device,
            })

    seen_subsystems: set[str] = set()
    for sub in blueprint.subsystems:
        if sub.key in seen_subsystems:
            erc_errors.append({
                "code": "ERC_DUPLICATE_SUBSYSTEM",
                "target": sub.key,
                "message": "duplicate subsystem key: " + sub.key,
            })
        else:
            seen_subsystems.add(sub.key)
        for dev in sub.devices:
            if catalog is not None and dev.type not in catalog.devices:
                erc_errors.append({
                    "code": "ERC_UNKNOWN_DEVICE_TYPE",
                    "target": sub.key + "." + dev.key,
                    "message": "unknown device type " + dev.type + " on subsystem device " + sub.key + "." + dev.key,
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
