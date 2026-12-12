import hashlib
import os
import shutil
import subprocess
from pathlib import Path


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


def compile_dll(
    sources: list[Path],
    include_dirs: list[Path],
    shim_source: str,
    prefix: str,
    cache_dir: Path,
    compiler: Path,
) -> tuple[Path | None, str]:
    hasher = hashlib.sha256()
    for src in sorted(sources):
        if not src.is_file():
            return None, "missing source file: " + str(src)
        hasher.update(src.read_bytes())
    for inc in sorted(include_dirs):
        for hdr in sorted(inc.rglob("*.h")):
            hasher.update(hdr.read_bytes())
    hasher.update(shim_source.encode("utf-8"))
    hasher.update(str(compiler).encode("utf-8"))
    digest = hasher.hexdigest()[:16]

    cache_dir.mkdir(parents=True, exist_ok=True)
    dll_path = cache_dir / f"{prefix}_{digest}.dll"
    if dll_path.is_file():
        return dll_path, ""

    shim_path = cache_dir / f"{prefix}_shim_{digest}.c"
    shim_path.write_text(shim_source, encoding="utf-8")
    tmp_dll = cache_dir / f".{prefix}_{digest}.{os.getpid()}.tmp.dll"
    cmd: list[str] = [
        str(compiler),
        "-shared",
        "-O2",
        "-std=c99",
        "-Wall",
        "-Wextra",
        "-Werror",
    ]
    for inc in include_dirs:
        cmd.extend(["-I", str(inc)])
    for src in sources:
        cmd.append(str(src))
    cmd.extend([str(shim_path), "-o", str(tmp_dll), "-lm"])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    stderr_text = (proc.stderr or "").strip()
    if proc.returncode != 0 or stderr_text:
        if tmp_dll.exists():
            tmp_dll.unlink()
        return None, stderr_text or (proc.stdout or "").strip() or "compiler failed"
    os.replace(tmp_dll, dll_path)
    return dll_path, ""
