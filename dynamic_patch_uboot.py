#!/usr/bin/env python3
"""Dynamic RK3566 U-Boot 32MB read-limit (0xCC) patcher for Moaan InkPalm Plus."""

import hashlib
import sys
from pathlib import Path

# Pattern around the 0x10000 sector (32MB) limit check:
#   cmp x0, #0x10, lsl #12  -> 9F 40 40 F1
#   b.ls +0x28              -> 49 01 00 54  (patch to: b +0x28 -> 0A 00 00 14)
#   mov x19, x2             -> F3 03 02 AA
#   mov w1, #0xcc           -> 81 19 80 52
PATTERN = bytes.fromhex("9F4040F149010054F30302AA81198052")
OLD_INSN = bytes.fromhex("49010054")
NEW_INSN = bytes.fromhex("0A000014")
INSN_REL_OFFSET = 4


def main() -> None:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <uboot.bin> <uboot_patched.bin>")
        sys.exit(1)

    in_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    data = in_path.read_bytes()

    matches = []
    start = 0
    while True:
        idx = data.find(PATTERN, start)
        if idx == -1:
            break
        matches.append(idx)
        start = idx + 1

    orig_sha = hashlib.sha256(data).hexdigest().upper()
    print(f"Input size: {len(data)} bytes, SHA256: {orig_sha}")
    print(f"Pattern matches: {[hex(m) for m in matches]}")

    if len(matches) != 1:
        print(f"ERROR: Expected exactly 1 match, found {len(matches)}. Aborting.")
        sys.exit(2)

    patch_offset = matches[0] + INSN_REL_OFFSET
    actual = data[patch_offset : patch_offset + 4]
    assert actual == OLD_INSN, f"Unexpected bytes at {hex(patch_offset)}: {actual.hex()}"

    patched = data[:patch_offset] + NEW_INSN + data[patch_offset + 4 :]
    assert len(patched) == len(data)
    out_path.write_bytes(patched)

    new_sha = hashlib.sha256(patched).hexdigest().upper()
    print(f"Patched offset: {hex(patch_offset)} ({OLD_INSN.hex()} -> {NEW_INSN.hex()})")
    print(f"Output SHA256:  {new_sha}")
    print("OK")


if __name__ == "__main__":
    main()
