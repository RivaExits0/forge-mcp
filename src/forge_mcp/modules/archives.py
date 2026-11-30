"""Archive unpack/repack with plugin system and zip-slip protection."""

from __future__ import annotations

import os
import re
import stat
import tarfile
import zipfile
from typing import Any, Dict, Optional

from forge_mcp.core.external import find_executable, run_tool
from forge_mcp.core.platform_utils import ensure_dir


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, str(default))))
    except ValueError:
        return default


MAX_EXTRACT_ENTRIES = _env_int("FORGE_MAX_EXTRACT_ENTRIES", 200_000)
MAX_EXTRACT_BYTES = _env_int("FORGE_MAX_EXTRACT_BYTES", 8 * 1024**3)


def _safe_target(base: str, name: str) -> str:
    """Resolve an archive member below *base*; reject absolute/parent paths."""
    if not name or "\x00" in name:
        raise ValueError("invalid empty archive member name")
    # Windows drive/UNC and POSIX absolute names are never valid here.
    if name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name):
        raise ValueError(f"absolute archive member path is not allowed: {name}")
    target = os.path.realpath(os.path.join(base, name))
    if target != base and not target.startswith(base + os.sep):
        raise ValueError(f"archive member escapes output directory: {name}")
    return target


def _extract_zip(archive_path: str, out_dir: str, password: Optional[str] = None) -> Dict[str, Any]:
    base = os.path.realpath(out_dir)
    with zipfile.ZipFile(archive_path) as z:
        if password:
            z.setpassword(password.encode())
        infos = z.infolist()
        if len(infos) > MAX_EXTRACT_ENTRIES:
            raise ValueError(
                f"archive has too many entries ({len(infos)} > {MAX_EXTRACT_ENTRIES})"
            )
        declared = sum(max(0, info.file_size) for info in infos)
        if declared > MAX_EXTRACT_BYTES:
            raise ValueError(
                f"archive expands to too many bytes ({declared} > {MAX_EXTRACT_BYTES})"
            )
        # Validate every member before writing anything, so a malicious entry
        # cannot leave a partially extracted archive behind.
        for info in infos:
            _safe_target(base, info.filename)
            mode = (info.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise ValueError(f"symlink archive member is not allowed: {info.filename}")
        total = 0
        for info in infos:
            target = _safe_target(base, info.filename)
            if info.is_dir():
                ensure_dir(target)
                continue
            ensure_dir(os.path.dirname(target))
            with z.open(info) as src, open(target, "wb") as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_EXTRACT_BYTES:
                        raise ValueError(
                            f"archive expands beyond {MAX_EXTRACT_BYTES} bytes"
                        )
                    dst.write(chunk)
    return {
        "ok": True,
        "format": "zip",
        "count": len(infos),
        "files": [i.filename for i in infos][:200],
    }


def _extract_tar(archive_path: str, out_dir: str) -> Dict[str, Any]:
    base = os.path.realpath(out_dir)
    with tarfile.open(archive_path) as t:
        members = t.getmembers()
        if len(members) > MAX_EXTRACT_ENTRIES:
            raise ValueError(
                f"archive has too many entries ({len(members)} > {MAX_EXTRACT_ENTRIES})"
            )
        declared = sum(max(0, m.size) for m in members)
        if declared > MAX_EXTRACT_BYTES:
            raise ValueError(
                f"archive expands to too many bytes ({declared} > {MAX_EXTRACT_BYTES})"
            )
        for m in members:
            if m.issym() or m.islnk():
                raise ValueError(f"link archive member is not allowed: {m.name}")
            if m.isdev() or m.isfifo():
                raise ValueError(f"special archive member is not allowed: {m.name}")
            _safe_target(base, m.name)
        total = 0
        for m in members:
            target = _safe_target(base, m.name)
            if m.isdir():
                ensure_dir(target)
                continue
            if not m.isfile():
                continue
            ensure_dir(os.path.dirname(target))
            src = t.extractfile(m)
            if src is None:
                continue
            with src, open(target, "wb") as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_EXTRACT_BYTES:
                        raise ValueError(
                            f"archive expands beyond {MAX_EXTRACT_BYTES} bytes"
                        )
                    dst.write(chunk)
    return {
        "ok": True,
        "format": "tar",
        "count": len(members),
        "files": [m.name for m in members][:200],
    }


def unpack_archive(archive_path: str, out_dir: str, password: Optional[str] = None) -> Dict[str, Any]:
    ensure_dir(out_dir)
    try:
        if archive_path.lower().endswith(".zip"):
            return _extract_zip(archive_path, out_dir, password)
        if tarfile.is_tarfile(archive_path):
            return _extract_tar(archive_path, out_dir)
    except ValueError as exc:
        # Never leave a partially extracted malicious archive behind.
        return {"ok": False, "error": str(exc)}

    for tool in ("7z", "7zz", "7za", "unrar", "bsdtar"):
        exe = find_executable(tool)
        if exe:
            args = ["x", f"-o{out_dir}", archive_path, "-y"]
            if tool == "unrar":
                args = ["x", "-y", archive_path, out_dir]
            tr = run_tool(tool, args, timeout=600)
            return {"ok": tr.ok, "tool": tool, "stdout": tr.stdout[-2000:],
                    "stderr": tr.stderr[-2000:]}
    return {"error": "unsupported archive or no tool found (install 7z / unrar / bsdtar)"}


def repack_archive(src_dir: str, out_path: str, format: str = "zip") -> Dict[str, Any]:
    if not os.path.isdir(src_dir):
        return {"error": f"source directory not found: {src_dir}"}
    ensure_dir(os.path.dirname(os.path.abspath(out_path)) or ".")
    if format == "zip":
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
            for root, _, files in os.walk(src_dir):
                for fn in files:
                    full = os.path.join(root, fn)
                    arc = os.path.relpath(full, src_dir)
                    z.write(full, arc)
        return {"ok": True, "format": "zip", "path": out_path}
    if format == "tar":
        with tarfile.open(out_path, "w") as t:
            t.add(src_dir, arcname=".")
        return {"ok": True, "format": "tar", "path": out_path}
    exe = find_executable("7z") or find_executable("7zz") or find_executable("7za")
    if exe:
        tr = run_tool(os.path.basename(exe), ["a", out_path, f"{src_dir}/*"], timeout=600)
        return {"ok": tr.ok, "tool": os.path.basename(exe), "path": out_path,
                "stderr": tr.stderr[-2000:]}
    return {"error": f"unsupported format {format} (install 7z for more formats)"}
