#!/usr/bin/env python3
"""Verify the public SDL archive before the private job receives its ROM."""
import hashlib
import re
import sys
import tarfile
from pathlib import Path, PurePosixPath

archive = Path(sys.argv[1])
digest = sys.argv[2]
if not re.fullmatch(r"[0-9a-f]{64}", digest):
    raise SystemExit("Expected the exact SHA-256 from the reviewed public run")
if archive.stat().st_size > 16 * 1024**2:
    raise SystemExit("Dependency archive exceeds 16 MiB")
if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
    raise SystemExit("Public SDL package SHA-256 mismatch")

roots = {"include", "lib", "share"}
stamps = {"rally-xcode.txt", "rally-sdk.txt", "rally-sdl-revision.txt"}
with tarfile.open(archive, "r:gz") as package:
    members = {}
    total = 0
    for item in package:
        name = PurePosixPath(item.name)
        if name == PurePosixPath(".") and item.isdir():
            continue
        if name.is_absolute() or ".." in name.parts or name in members:
            raise SystemExit(f"Unsafe or duplicate archive entry: {name}")
        if not name.parts or name.parts[0] not in roots | stamps:
            raise SystemExit(f"Unexpected archive entry: {name}")
        if not (item.isdir() or item.isreg()):
            raise SystemExit(f"Unsupported archive entry type: {name}")
        members[name] = item
        total += item.size
        if total > 64 * 1024**2 or len(members) > 1024:
            raise SystemExit("Unpacked dependency exceeds size or member limit")
    required = stamps | {"lib/libSDL3.a", "lib/cmake/SDL3/SDL3Config.cmake"}
    if any(PurePosixPath(name) not in members or not members[PurePosixPath(name)].isreg()
           for name in required):
        raise SystemExit("Incomplete public SDL package")
print(f"Verified SDL dependency ({len(members)} entries, {total} unpacked bytes)")
