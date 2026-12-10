from lab.core.registry import register_plugin
from lab.plugins.controller.c_firmware.csil import ConformanceResult, OcpSilDriver, compile_firmware_dll, run_conformance

register_plugin("controller", "c_firmware", {"driver": OcpSilDriver, "conformance": run_conformance})

__all__ = ["ConformanceResult", "OcpSilDriver", "compile_firmware_dll", "run_conformance"]
