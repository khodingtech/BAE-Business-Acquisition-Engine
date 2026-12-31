"""Inspect trusted build output without executing its code. Run in a clean Windows VM."""

import ctypes
from functools import lru_cache
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import pefile

root = Path(sys.argv[1]).resolve()
system = Path(os.environ["SystemRoot"])
binaries = [x for x in root.rglob("*") if x.suffix.lower() in (".exe", ".pyd", ".dll")]
local = {p.name.lower(): p for p in binaries}
errors = []
stats = {"images": 0, "direct": 0, "delay": 0, "forwarded": 0, "graphics": 0}


@lru_cache(None)
def exports(file, arch):
    with pefile.PE(str(file), fast_load=True) as pe:
        if pe.FILE_HEADER.Machine != arch:
            raise ValueError(f"wrong architecture {file.name}")
        pe.parse_data_directories(directories=[0])
        table = {}
        for sym in pe.DIRECTORY_ENTRY_EXPORT.symbols:
            table[sym.ordinal] = sym.forwarder
            if sym.name:
                table[sym.name] = sym.forwarder
        return table


@lru_cache(None)
def api_contract(lib, sym):
    module = ctypes.WinDLL(lib, winmode=0x800)
    module[sym.decode() if isinstance(sym, bytes) else sym]
    return True


def resolve(lib, sym, arch, depth=0):
    if depth > 10 or Path(lib).name != lib:
        raise ValueError(lib)
    if lib.startswith(("api-ms-", "ext-ms-")) and arch == 0x8664:
        return api_contract(lib, sym)
    file = local.get(lib) if arch == 0x8664 else None
    if not file:
        file = system / ("System32" if arch == 0x8664 else "SysWOW64") / lib
    dest = exports(file, arch)[sym]
    if dest:
        stats["forwarded"] += 1
        target, key = dest.rsplit(b".", 1)
        return resolve(
            target.decode().lower() + ".dll",
            int(key[1:]) if key.startswith(b"#") else key,
            arch,
            depth + 1,
        )
    if sym in (b"SetBkMode", b"SetTextColor"):
        stats["graphics"] += 1
        if file.parent.parent != system or lib not in (
            "gdi32.dll",
            "gdi32full.dll",
            "win32u.dll",
        ):
            raise ValueError("Unexpected graphics provider")
    return True


def inspect(file, arch, resources):
    with pefile.PE(str(file), fast_load=True) as pe:
        if pe.FILE_HEADER.Machine != arch or pe.OPTIONAL_HEADER.Magic != (
            523 if arch == 0x8664 else 267
        ):
            raise ValueError(f"Unexpected PE type {file}")
        pe.parse_data_directories(directories=[1, 2, 13])
        stats["images"] += 1
        if resources:
            entries = {e.id: e for e in pe.DIRECTORY_ENTRY_RESOURCE.entries}
            assert 3 in entries and 14 in entries, file
            manifest = entries[24].directory.entries[0].directory.entries[0].data.struct
            xml = ET.fromstring(pe.get_data(manifest.OffsetToData, manifest.Size))
            assert xml.find(".//{*}requestedExecutionLevel").get("level") == "asInvoker"
            assert pe.OPTIONAL_HEADER.Subsystem == 2
        for key, attr in (
            ("direct", "DIRECTORY_ENTRY_IMPORT"),
            ("delay", "DIRECTORY_ENTRY_DELAY_IMPORT"),
        ):
            for row in getattr(pe, attr, []):
                for item in row.imports:
                    stats[key] += 1
                    try:
                        resolve(
                            row.dll.decode().lower(), item.name or item.ordinal, arch
                        )
                    except Exception as exc:
                        errors.append(
                            (file.name, row.dll, item.name or item.ordinal, str(exc))
                        )


assert (
    "bae.exe" in local and "python312.dll" in local and "vcruntime140.dll" in local
), sorted(local)
for f in binaries:
    inspect(f, 0x8664, f.name == "BAE.exe")
for arg in sys.argv[2:]:
    inspect(Path(arg), 0x14C, True)
print("PE checks", stats, "errors", len(errors))
for e in errors[:40]:
    print(e)
if errors:
    raise SystemExit(1)
