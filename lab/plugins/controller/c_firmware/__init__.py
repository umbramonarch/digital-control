from lab.core.registry import register_plugin
from lab.plugins.controller.c_firmware.amalgamate import amalgamate_for_simba, write_and_verify_amalgamation
from lab.plugins.controller.c_firmware.csil import ConformanceResult, OcpSilDriver, compile_firmware_dll, run_conformance

register_plugin(
    "controller",
    "c_firmware",
    {
        "driver": OcpSilDriver,
        "conformance": run_conformance,
        "amalgamate": amalgamate_for_simba,
    },
)

__all__ = [
    "ConformanceResult",
    "OcpSilDriver",
    "amalgamate_for_simba",
    "compile_firmware_dll",
    "run_conformance",
    "write_and_verify_amalgamation",
]
