#!/usr/bin/env python3
"""Patch the PYNQ boot files for an AntMiner T9 control board with 1 GB DDR.

The boot files from opensatellite/antminer_t9 were generated for a 512 MB board
(2x MT41K128M16JT-125, FBGA code D9PTK).  Boards fitted with 2x MT41K256M16LY-107
(FBGA code D9SDD, 4Gb x16, 15 row-address bits) actually have 1 GB.

This script patches:
  1. BOOT.BIN   - 22 DDRC register values inside the FSBL ps7_ddr_init_data_3_0
                  table, so the FSBL programs the DDR controller for 4Gb parts.
  2. system.dtb - /memory@0 reg size 0x20000000 -> 0x40000000 (1 GB)

Usage:
    python3 apply_patch.py <orig_dir> <out_dir>

    <orig_dir> must contain the unmodified BOOT.BIN and system.dtb
    (e.g. antminer_t9-master/boot from the original repo).
    The patched files are written to <out_dir>.

    python3 apply_patch.py --verify <dir>
    Checks whether the files in <dir> match the known original or patched hashes.

Only Python's standard library is required.  Tested with Python 3.8+.
"""

import hashlib
import os
import shutil
import struct
import sys

ORIG_BOOT_SHA256 = "07973be29ff12c2a09bee6a29f544f82f1f25ec1049817ee976ca24ef44a3307"
PATCHED_BOOT_SHA256 = "a89d903a255d18fcf8c0af2fccf65658649624e4226137feb637006181c23952"
ORIG_DTB_SHA256 = "e7abe802962101948fff0db61bc31021ad191a27321a726db2c234a54fce1592"
PATCHED_DTB_SHA256 = "ab87fc3866e77f1a696263b855da109bb316b8374966a07bd293f5942760e4a3"

# BOOT.BIN: file offset of the 32-bit value word in ps7_ddr_init_data_3_0,
# the value in the 512 MB (2Gb part) FSBL, and the value from the 1 GB
# (4Gb part) factory FSBL found in the board's NAND.
# The corresponding DDRC register is at offset-8 in the 16-byte table entry.
BOOT_PATCHES = [
    (0x12FF0, 0x00001082, 0x00001081),  # DDRC 0xF8006004
    (0x13030, 0x0004159B, 0x0004281A),  # DDRC 0xF8006014
    (0x13040, 0x44E458D3, 0x44E458D2),  # DDRC 0xF8006018
    (0x13050, 0x7282BCE5, 0x720238E5),  # DDRC 0xF800601C
    (0x130A0, 0x00040B30, 0x00040930),  # DDRC 0xF8006030
    (0x130F0, 0x0FF66666, 0x0F666666),  # DDRC 0xF8006044 address map: row_b14 enabled
    (0x132A0, 0x00029000, 0x0002C000),  # DDRC 0xF800612C PHY
    (0x132B0, 0x00029000, 0x0002C400),  # DDRC 0xF8006130 PHY
    (0x132C0, 0x00029000, 0x0002F003),  # DDRC 0xF8006134 PHY
    (0x132D0, 0x00029000, 0x0002EC03),  # DDRC 0xF8006138 PHY
    (0x13320, 0x00000080, 0x00000077),  # DDRC 0xF8006154 PHY
    (0x13330, 0x00000080, 0x00000077),  # DDRC 0xF8006158 PHY
    (0x13340, 0x00000080, 0x00000083),  # DDRC 0xF800615C PHY
    (0x13350, 0x00000080, 0x00000083),  # DDRC 0xF8006160 PHY
    (0x13360, 0x000000F9, 0x00000105),  # DDRC 0xF8006168 PHY
    (0x13370, 0x000000F9, 0x00000106),  # DDRC 0xF800616C PHY
    (0x13380, 0x000000F9, 0x00000111),  # DDRC 0xF8006170 PHY
    (0x13390, 0x000000F9, 0x00000110),  # DDRC 0xF8006174 PHY
    (0x133A0, 0x000000C0, 0x000000B7),  # DDRC 0xF800617C PHY
    (0x133B0, 0x000000C0, 0x000000B7),  # DDRC 0xF8006180 PHY
    (0x133C0, 0x000000C0, 0x000000C3),  # DDRC 0xF8006184 PHY
    (0x133D0, 0x000000C0, 0x000000C3),  # DDRC 0xF8006188 PHY
]

# system.dtb: /memory@0 reg = <0x0 0x20000000>, big-endian size cell at 0x2AA4.
DTB_OFFSET = 0x2AA4
DTB_OLD = 0x20000000
DTB_NEW = 0x40000000


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_dir(directory: str) -> int:
    ok = True
    for name, orig, patched in (
        ("BOOT.BIN", ORIG_BOOT_SHA256, PATCHED_BOOT_SHA256),
        ("system.dtb", ORIG_DTB_SHA256, PATCHED_DTB_SHA256),
    ):
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            print(f"  {name}: MISSING ({path})")
            ok = False
            continue
        digest = sha256(open(path, "rb").read())
        if digest == patched:
            print(f"  {name}: PATCHED   {digest}")
        elif digest == orig:
            print(f"  {name}: original  {digest}")
        else:
            print(f"  {name}: UNKNOWN   {digest}")
            ok = False
    return 0 if ok else 1


def patch_boot(data: bytes) -> bytes:
    if sha256(data) == PATCHED_BOOT_SHA256:
        return data
    if sha256(data) != ORIG_BOOT_SHA256:
        raise SystemExit(
            "BOOT.BIN does not match the expected original PYNQ boot image.\n"
            f"  got:      {sha256(data)}\n"
            f"  expected: {ORIG_BOOT_SHA256}\n"
            "This script only patches the known 512 MB PYNQ boot files from "
            "opensatellite/antminer_t9."
        )
    out = bytearray(data)
    for offset, old, new in BOOT_PATCHES:
        cur = struct.unpack_from("<I", out, offset)[0]
        if cur != old:
            raise SystemExit(
                f"unexpected word at 0x{offset:X}: 0x{cur:08X} (expected 0x{old:08X})"
            )
        struct.pack_into("<I", out, offset, new)
    result = bytes(out)
    if sha256(result) != PATCHED_BOOT_SHA256:
        raise SystemExit("internal error: patched BOOT.BIN hash mismatch")
    return result


def patch_dtb(data: bytes) -> bytes:
    if sha256(data) == PATCHED_DTB_SHA256:
        return data
    if sha256(data) != ORIG_DTB_SHA256:
        raise SystemExit(
            "system.dtb does not match the expected original PYNQ device tree.\n"
            f"  got:      {sha256(data)}\n"
            f"  expected: {ORIG_DTB_SHA256}"
        )
    out = bytearray(data)
    old = struct.unpack_from(">I", out, DTB_OFFSET)[0]
    if old != DTB_OLD:
        raise SystemExit(
            f"unexpected /memory@0 size 0x{old:08X} at 0x{DTB_OFFSET:X} "
            f"(expected 0x{DTB_OLD:08X})"
        )
    struct.pack_into(">I", out, DTB_OFFSET, DTB_NEW)
    result = bytes(out)
    if sha256(result) != PATCHED_DTB_SHA256:
        raise SystemExit("internal error: patched system.dtb hash mismatch")
    return result


def main(argv):
    if len(argv) == 3 and argv[1] == "--verify":
        print(f"Verifying {argv[2]}:")
        return verify_dir(argv[2])
    if len(argv) != 3:
        print(__doc__)
        return 2
    src, dst = argv[1], argv[2]
    os.makedirs(dst, exist_ok=True)

    boot_in = os.path.join(src, "BOOT.BIN")
    dtb_in = os.path.join(src, "system.dtb")
    if not os.path.isfile(boot_in) or not os.path.isfile(dtb_in):
        raise SystemExit(f"BOOT.BIN and system.dtb must both exist in {src}")

    boot = patch_boot(open(boot_in, "rb").read())
    dtb = patch_dtb(open(dtb_in, "rb").read())
    open(os.path.join(dst, "BOOT.BIN"), "wb").write(boot)
    open(os.path.join(dst, "system.dtb"), "wb").write(dtb)

    print("Wrote:")
    print(f"  {os.path.join(dst, 'BOOT.BIN')}   sha256 {sha256(boot)}")
    print(f"  {os.path.join(dst, 'system.dtb')} sha256 {sha256(dtb)}")
    print()
    print("Next: backup the original files on the SD boot partition, then copy")
    print("these two files over BOOT.BIN / system.dtb and reboot.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
