#!/usr/bin/env python3
"""Terracide (SIMIS/Eidos, 1997) unofficial patch: wine fixes, high resolutions,
16:9 field of view and runtime video-mode switching.

Usage:
    python3 terracide_patch.py [GAME_DIR] [--only GROUP,...] [--skip GROUP,...] [--revert] [--list]

GAME_DIR is the folder with TERAWIN.EXE and S3DTKW.DLL (default: current folder).
Before the first change, each file is backed up as <name>.orig.
Every patch checks the original bytes first: on an unknown file nothing is written.
"""
import argparse
import hashlib
import os
import shutil
import sys

ORIGINAL_SHA256 = {
    "TERAWIN.EXE": "e9722ee03441f16eac2b86cd9aee7c8e27231b209178a1c89150e63e9ce46de1",
    "S3DTKW.DLL": "7eab77650a766669e2135d53bbc26e2b35e932082e567f78fbfea2e6c5005ad6",
}

TEXTURE_TOUCH_STUB = (  # see texture_touch_stub.s, placed at VA 0x4c5e70
    "6083ec70c704246c00000089e16a006a01516a00508b10ff526485c075128b84"
    "248c0000006a00508b10ff928000000083c47061ff3424c7442404d8654c00c3"
)

# (file, file offset, original bytes, patched bytes, note)
GROUPS = {
    "boot": ("Boot fixes (the game hangs on the SIMIS splash under wine, and newer Windows crashes in S3DTKW.DLL)", [
        ("TERAWIN.EXE", 0x9CD45, "83f8011bff", "31ff909090",
         "VA 0x49d945: GetSystemPaletteEntries check forced OK"),
        ("S3DTKW.DLL", 0x9B83, "ee", "90", "out %al,(%dx) -> nop (privileged instruction)"),
        ("S3DTKW.DLL", 0x9B8B, "ec", "90", "in (%dx),%al -> nop (privileged instruction)"),
    ]),
    "modes": ("Shows display modes wider than 1024 in Graphics Configuration", [
        ("TERAWIN.EXE", 0x73A70, "00040000", "00100000",
         "VA 0x47466f: cmp $0x400,%eax -> cmp $0x1000,%eax"),
    ]),
    "fov": ("Hor+ field of view: focal factor = screen height/240 instead of width/320 (16:9 + full HUD)", [
        ("TERAWIN.EXE", 0x0FC2B, "db05ec8b4c00", "db05f8694d00", "VA 0x41082b fildl width -> height"),
        ("TERAWIN.EXE", 0x15F2B, "db05ec8b4c00", "db05f8694d00", "VA 0x416b2b fildl width -> height"),
        ("TERAWIN.EXE", 0x56574, "db05ec8b4c00", "db05f8694d00", "VA 0x457174 fildl width -> height"),
        ("TERAWIN.EXE", 0x6E558, "db05ec8b4c00", "db05f8694d00", "VA 0x46f158 fildl width -> height"),
        ("TERAWIN.EXE", 0x72E8A, "db05ec8b4c00", "db05f8694d00", "VA 0x473a8a fildl width -> height"),
        ("TERAWIN.EXE", 0x40204, "898c2400010000", "89942400010000",
         "VA 0x440e04 mov %ecx -> mov %edx (height)"),
        ("TERAWIN.EXE", 0xC5494, "cdcc4c3b", "8988883b", ".rdata 0x4c6094: 1/320 -> 1/240"),
        ("TERAWIN.EXE", 0xC54B4, "cdcc4c3b", "8988883b", ".rdata 0x4c60b4: 1/320 -> 1/240"),
        ("TERAWIN.EXE", 0xC5570, "cdcc4c3b", "8988883b", ".rdata 0x4c6170: 1/320 -> 1/240"),
        ("TERAWIN.EXE", 0xC561C, "cdcc4c3b", "8988883b", ".rdata 0x4c621c: 1/320 -> 1/240"),
        ("TERAWIN.EXE", 0xC56AC, "cdcc4c3b", "8988883b", ".rdata 0x4c62ac: 1/320 -> 1/240"),
        ("TERAWIN.EXE", 0xC56C4, "cdcc4c3b", "8988883b", ".rdata 0x4c62c4: 1/320 -> 1/240"),
        ("TERAWIN.EXE", 0x8641E, "7d0c", "9090",
         "VA 0x48701e: projection level capped at 2 (otherwise at >=1440 lines the near plane doubles and clips the HUD)"),
        ("TERAWIN.EXE", 0x85649, "0c", "0a",
         "VA 0x486249: near clip plane no longer grows with resolution (the weapon close to the camera was clipped)"),
    ]),
    "modeswitch": ("Changing the video mode while the game runs no longer leaves a black screen (wine)", [
        ("TERAWIN.EXE", 0x180, "6d4e0c00", "00500c00", ".text VirtualSize 0xc4e6d -> 0xc5000"),
        ("TERAWIN.EXE", 0xC5270, "00" * (len(TEXTURE_TOUCH_STUB) // 2), TEXTURE_TOUCH_STUB,
         "texture Lock/Unlock stub at VA 0x4c5e70"),
        ("TERAWIN.EXE", 0x9AFEA, "68d8654c00", "e881a20200", "VA 0x49bbea push IID -> call stub"),
        ("TERAWIN.EXE", 0x9B09B, "68d8654c00", "e8d0a10200", "VA 0x49bc9b push IID -> call stub"),
    ]),
}


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game_dir", nargs="?", default=".")
    ap.add_argument("--only", help="comma-separated groups to apply")
    ap.add_argument("--skip", help="comma-separated groups to leave out")
    ap.add_argument("--revert", action="store_true", help="undo the selected patches")
    ap.add_argument("--list", action="store_true", help="list the groups and exit")
    args = ap.parse_args()

    if args.list:
        for name, (desc, patches) in GROUPS.items():
            print(f"{name:11s} {desc}")
        return 0

    selected = list(GROUPS)
    if args.only:
        selected = [g.strip() for g in args.only.split(",")]
    if args.skip:
        selected = [g for g in selected if g not in args.skip.split(",")]
    for g in selected:
        if g not in GROUPS:
            sys.exit(f"Unknown group: {g} (see --list)")

    # Load files and validate every patch before writing anything.
    data, work = {}, []
    for g in selected:
        for fname, off, old, new, note in GROUPS[g][1]:
            if fname not in data:
                path = os.path.join(args.game_dir, fname)
                if not os.path.isfile(path):
                    sys.exit(f"Not found: {path}")
                with open(path, "rb") as f:
                    data[fname] = bytearray(f.read())
            old_b, new_b = bytes.fromhex(old), bytes.fromhex(new)
            if args.revert:
                old_b, new_b = new_b, old_b
            cur = bytes(data[fname][off:off + len(old_b)])
            if cur == new_b:
                state = "already done"
            elif cur == old_b:
                state = "apply"
            else:
                sys.exit(f"{fname} @0x{off:x}: unexpected bytes {cur.hex()} ({note}).\n"
                         "This is not the original 1997 version (or it was patched some other way). Nothing was changed.")
            work.append((g, fname, off, new_b, state, note))

    for fname in data:
        path = os.path.join(args.game_dir, fname)
        backup = path + ".orig"
        if not args.revert and not os.path.exists(backup) and any(w[1] == fname and w[4] == "apply" for w in work):
            if sha256(path) != ORIGINAL_SHA256[fname]:
                print(f"Warning: {fname} does not match the known original (sha256); the bytes match, carrying on.")
            shutil.copy2(path, backup)
            print(f"Backup: {backup}")

    for g, fname, off, new_b, state, note in work:
        if state == "apply":
            data[fname][off:off + len(new_b)] = new_b
        print(f"[{g}] {fname} @0x{off:06x}: {state:12s} {note}")

    for fname, buf in data.items():
        with open(os.path.join(args.game_dir, fname), "wb") as f:
            f.write(buf)
    print("Done." if not args.revert else "Reverted.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
