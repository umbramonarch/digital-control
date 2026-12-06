from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


def locate_compiler() -> Path | None:
    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        candidates.append(
            Path(local_app_data) / "AESIM_SIMBA" / "GCC_64_Compiler" / "GCC-64" / "bin" / "x86_64-w64-mingw32-gcc.exe"
        )
    candidates.append(
        Path.home() / "AppData" / "Local" / "AESIM_SIMBA" / "GCC_64_Compiler" / "GCC-64" / "bin" / "x86_64-w64-mingw32-gcc.exe"
    )
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    for tool in ("x86_64-w64-mingw32-gcc", "gcc", "clang"):
        resolved = shutil.which(tool)
        if resolved:
            return Path(resolved)
    return None


def compile_sil_dll(
    firmware_dir: Path,
    header_name: str,
    source_name: str,
    shim_source: str,
    prefix: str,
    cache_dir: Path,
    compiler: Path,
) -> tuple[Path | None, str]:
    header_path = firmware_dir / header_name
    source_path = firmware_dir / source_name
    if not header_path.is_file() or not source_path.is_file():
        return None, f"missing firmware files ({header_name} / {source_name}) in {firmware_dir}"

    digest_input = (
        header_path.read_bytes()
        + source_path.read_bytes()
        + shim_source.encode("utf-8")
        + str(compiler).encode("utf-8")
    )
    digest = hashlib.sha256(digest_input).hexdigest()[:16]
    cache_dir.mkdir(parents=True, exist_ok=True)
    dll_path = cache_dir / f"{prefix}_{digest}.dll"
    if dll_path.is_file():
        return dll_path, ""

    shim_path = cache_dir / f"{prefix}_shim_{digest}.c"
    shim_path.write_text(shim_source, encoding="utf-8")
    tmp_dll = cache_dir / f".{prefix}_{digest}.{os.getpid()}.tmp.dll"
    cmd = [
        str(compiler),
        "-shared",
        "-O2",
        "-std=c99",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-I",
        str(firmware_dir),
        str(source_path),
        str(shim_path),
        "-o",
        str(tmp_dll),
        "-lm",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    stderr_text = (proc.stderr or "").strip()
    if proc.returncode != 0 or stderr_text:
        if tmp_dll.exists():
            tmp_dll.unlink()
        return None, stderr_text or (proc.stdout or "").strip() or "compiler failed"
    os.replace(tmp_dll, dll_path)
    return dll_path, ""


def check_result(check_id: str, ok: bool, detail: str = "", **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": check_id,
        "name": check_id,
        "ok": ok,
        "detail": detail,
    }
    payload.update(extra)
    return payload
