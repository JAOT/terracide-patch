#!/usr/bin/env python3
"""Terracide (SIMIS/Eidos, 1997) unofficial patch: wine fixes, high resolutions,
16:9 field of view, runtime video-mode switching and a longer draw distance.

Usage:
    python3 terracide_patch.py [GAME_DIR] [--only GROUP,...] [--skip GROUP,...] [--revert] [--list]
                               [--drawdist-scale N] [--drawdist-max N]

GAME_DIR is the folder with TERAWIN.EXE and S3DTKW.DLL (default: current folder).
Before the first change, each file is backed up as <name>.orig.
Every patch checks the original bytes first: on an unknown file nothing is written.
The drawdist group rewrites the level shape archives (Shapes/levels/*/teracide.zap),
always starting from the .orig copy, so it can be re-run with other values.
"""
import argparse
import hashlib
import os
import shutil
import struct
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


# Level shape archives (Shapes/levels/<name>/teracide.zap), original 1997 sha256.
LEVEL_ZAP_SHA256 = {
    "battle": "88496ddb262333d9b5b83a231550633e98df144383327e58deae86afe6e110db",
    "carrier": "919015232e84d3af25656b78cc0bfb17286d8ab928741dd4b15140738a86e750",
    "mining": "609e82727e993e43c957fe858a9e668f0499755e141c6b771ab3a9ded86ee92b",
    "net1": "d700f6d80443d5f0e6eeeeadb9379e8480359e0632f6addad0d65d90da857428",
    "net2": "d755a2790a0ea0e2c448918266b54aff7a4292a6514059594ed9ec28c1eaf979",
    "net3": "b22aea7529878234bf012e9ef474622b7a899ed8a68d20cbbb2df1de2ff63040",
    "net4": "753781908197b7da71d1c207cf3f3e122ba57767da451906b7b684522d0ccaf4",
    "net5": "bcb003b9c7f8e7d00dd886e6a3e4f6eff22d042a64aaa131a0188a7630d62de2",
    "net6": "fb677989c99045b78a35c03ca014f9d77d3f52bce525c4b89013c380118206b8",
    "net7": "ad0dfc3f94d6851e88d40d4ba1b8d9c9f7cda0168558e36e29b1c86a6c6e8c78",
    "net8": "3dfc9ace854a7bebdd2246d089063acf6dde1ded66e72f465fce1fd78dc2ef98",
    "net9": "a3d9760f1cce41f25299b7cf8a0dea830e7246b541fefdb8e4a50492ed689142",
    "repair": "dfbd15d3494661853ebcecdf73f2a97b00e99441a3ef3c6593c16ec2895be9d3",
    "scout": "20722c2edf53255ce67bdeca1f5eb7a5eaa88eb372053821c5115b9d6a0c6bcb",
    "station": "437a25646a584dd83ac734a0675a5ddf390244c1eb4973aa210aa6808f733cbc",
    "storage": "c76bef2f9cb3f4fd150406cf8ee1f7aaf0c2f45090ceccdd5431e84556496f0a",
}

# Groups that rewrite game data instead of patching bytes in the executables.
DATA_GROUPS = {
    "drawdist": "Longer draw distance: each level shape's own draw range (line 3 of its .FSD) is multiplied",
}


def rewrite_zap(raw, scale, cap):
    """Rebuild a FASTF101 archive with every .FSD draw range set to max(v, min(v*scale, cap)).

    Layout: "FASTF101", entry count at 0x18, 24-byte entries from 0x1c (name[12], offset,
    size, pad). Files are stored in directory order and each one is followed by a 0x1A
    byte that is not counted in its size (the game needs it).
    Returns (new bytes, number of shapes changed)."""
    if raw[:8] != b"FASTF101":
        raise ValueError("not a FASTF101 archive")
    count = struct.unpack_from("<I", raw, 0x18)[0]
    entries = [list(struct.unpack_from("<12sIII", raw, 0x1C + 24 * i)) for i in range(count)]
    if [e[1] for e in entries] != sorted(e[1] for e in entries):
        raise ValueError("unexpected file order")
    first = entries[0][1]
    header, body, changed = bytearray(raw[:first]), bytearray(), 0
    for i, e in enumerate(entries):
        name, off, size = e[0].split(b"\0")[0], e[1], e[2]
        data = raw[off:off + size]
        if raw[off + size:off + size + 1] != b"\x1a":
            raise ValueError(f"missing end marker after {name.decode(errors='replace')}")
        if name.upper().endswith(b".FSD"):
            lines = data.split(b"\n")
            if len(lines) > 2 and lines[0].strip() == b"2 FSTShape" and lines[1].strip() == b"1":
                old = int(lines[2].strip())
                new = max(old, min(old * scale, cap))
                if new != old:
                    lines[2] = str(new).encode() + (b"\r" if lines[2].endswith(b"\r") else b"")
                    changed += 1
                data = b"\n".join(lines)
        struct.pack_into("<II", header, 0x1C + 24 * i + 12, first + len(body), len(data))
        body += data + b"\x1a"
    return bytes(header) + bytes(body), changed


def drawdist(game_dir, revert, scale, cap):
    levels = os.path.join(game_dir, "Shapes", "levels")
    if not os.path.isdir(levels):
        sys.exit(f"Not found: {levels}")
    jobs = []
    for name in sorted(os.listdir(levels)):
        path = os.path.join(levels, name, "teracide.zap")
        if not os.path.isfile(path):
            continue
        backup = path + ".orig"
        with open(path, "rb") as f:
            cur = f.read()
        if revert:
            if not os.path.exists(backup):
                jobs.append((name, path, None, None, "nothing to revert"))
                continue
            with open(backup, "rb") as f:
                orig = f.read()
            jobs.append((name, path, None, orig, "already done" if cur == orig else "restore"))
            continue
        src = cur
        if os.path.exists(backup):
            with open(backup, "rb") as f:
                src = f.read()
        if hashlib.sha256(src).hexdigest() != LEVEL_ZAP_SHA256.get(name):
            print(f"Warning: Shapes/levels/{name}/teracide.zap does not match the known original (sha256); carrying on.")
        try:
            new, changed = rewrite_zap(src, scale, cap)
        except ValueError as e:
            sys.exit(f"Shapes/levels/{name}/teracide.zap: {e}. Nothing was changed.")
        jobs.append((name, path, None if os.path.exists(backup) else src, new,
                     "already done" if new == cur else f"apply ({changed} shapes)"))
    if not jobs:
        sys.exit(f"No level shape archives in {levels}")
    for name, path, backup_src, new, state in jobs:
        if backup_src is not None and new is not None and new != backup_src:
            with open(path + ".orig", "wb") as f:
                f.write(backup_src)
            print(f"Backup: {path}.orig")
        if new is not None and state not in ("already done",):
            with open(path, "wb") as f:
                f.write(new)
        print(f"[drawdist] Shapes/levels/{name}/teracide.zap: {state}")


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
    ap.add_argument("--drawdist-scale", type=int, default=8, help="drawdist: multiply each draw range by this (default 8)")
    ap.add_argument("--drawdist-max", type=int, default=2000,
                    help="drawdist: never raise a range above this (default 2000; ranges already above it are kept)")
    args = ap.parse_args()

    if args.list:
        for name, (desc, patches) in GROUPS.items():
            print(f"{name:11s} {desc}")
        for name, desc in DATA_GROUPS.items():
            print(f"{name:11s} {desc}")
        return 0

    selected = list(GROUPS) + list(DATA_GROUPS)
    if args.only:
        selected = [g.strip() for g in args.only.split(",")]
    if args.skip:
        selected = [g for g in selected if g not in args.skip.split(",")]
    for g in selected:
        if g not in GROUPS and g not in DATA_GROUPS:
            sys.exit(f"Unknown group: {g} (see --list)")
    if args.drawdist_scale < 1 or args.drawdist_max < 1:
        sys.exit("--drawdist-scale and --drawdist-max must be positive")

    # Load files and validate every patch before writing anything.
    data, work = {}, []
    for g in selected:
        if g in DATA_GROUPS:
            continue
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
    if "drawdist" in selected:
        drawdist(args.game_dir, args.revert, args.drawdist_scale, args.drawdist_max)
    print("Done." if not args.revert else "Reverted.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
