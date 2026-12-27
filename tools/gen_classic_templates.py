#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate data/classic_templates.bin from ref/inner-server-26.4.1.jar + ref/generated/reports/blocks.json."""
import gzip
import io
import json
import os
import struct
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, "ref", "inner-server-26.4.1.jar")
BLOCKS_PATH = os.path.join(ROOT, "ref", "generated", "reports", "blocks.json")
OUT_PATH = os.path.join(ROOT, "data", "classic_templates.bin")

PREFIXES = (
    "end_city/",
    "igloo/",
    "nether_fossils/",
    "ruined_portal/",
    "shipwreck/",
    "underwater_ruin/",
    "woodland_mansion/",
)


# Minimal clean-room NBT reader
def read_nbt(data):
    bio = io.BytesIO(data)
    def r(fmt):
        sz = struct.calcsize(fmt)
        return struct.unpack(fmt, bio.read(sz))[0]
    def rstr():
        n = r(">H")
        return bio.read(n).decode("utf-8", errors="replace")
    def rtag(tid):
        if tid == 1: return r(">b")
        if tid == 2: return r(">h")
        if tid == 3: return r(">i")
        if tid == 4: return r(">q")
        if tid == 5: return r(">f")
        if tid == 6: return r(">d")
        if tid == 7:
            n = r(">i"); return bio.read(n)
        if tid == 8: return rstr()
        if tid == 9:
            et = r(">B"); n = r(">i")
            return [rtag(et) for _ in range(n)]
        if tid == 10:
            d = {}
            while True:
                ct = r(">B")
                if ct == 0: break
                k = rstr()
                d[k] = rtag(ct)
            return d
        if tid == 11:
            n = r(">i"); return list(struct.unpack(f">{n}i", bio.read(4 * n)))
        if tid == 12:
            n = r(">i"); return list(struct.unpack(f">{n}q", bio.read(8 * n)))
        raise ValueError(f"Unknown NBT tag {tid}")
    root_t = r(">B")
    assert root_t == 10
    _ = rstr()
    return rtag(10)


def build_state_lookup(blocks):
    # (block_name, frozenset(props)) -> state_id; also block_name -> default_id
    by_props = {}
    defaults = {}
    for bname, bdata in blocks.items():
        def_id = bdata["states"][0]["id"]
        for st in bdata["states"]:
            if st.get("default"):
                def_id = st["id"]
            key = (bname, tuple(sorted(st.get("properties", {}).items())))
            by_props[key] = st["id"]
        defaults[bname] = def_id
    return by_props, defaults


def resolve_palette_entry(entry, by_props, defaults):
    name = entry.get("Name") or entry.get("id") or "minecraft:air"
    props = entry.get("Properties") or entry.get("properties")
    if not props:
        return defaults.get(name, 0)
    key = (name, tuple(sorted((str(k), str(v)) for k, v in props.items())))
    if key in by_props:
        return by_props[key]
    return defaults.get(name, 0)


def parse_block_state_str(s, by_props, defaults):
    if not s:
        return 0
    if "[" in s and s.endswith("]"):
        bname, rest = s[:-1].split("[", 1)
        if ":" not in bname:
            bname = "minecraft:" + bname
        props = {}
        for part in rest.split(","):
            if "=" in part:
                k, v = part.split("=", 1)
                props[k.strip()] = v.strip()
        key = (bname, tuple(sorted(props.items())))
        if key in by_props:
            return by_props[key]
        return defaults.get(bname, 0)
    bname = s if ":" in s else "minecraft:" + s
    return defaults.get(bname, 0)


def w_str16(buf, s):
    b = s.encode("utf-8")
    buf += struct.pack("<H", len(b)) + b


def main():
    with open(BLOCKS_PATH) as f:
        blocks = json.load(f)
    by_props, defaults = build_state_lookup(blocks)

    with zipfile.ZipFile(JAR_PATH) as z:
        tpl_files = sorted(
            n for n in z.namelist()
            if n.startswith("data/minecraft/structure/") and n.endswith(".nbt")
            and any(n[len("data/minecraft/structure/"):].startswith(p) for p in PREFIXES)
        )
        out = bytearray(struct.pack("<i", len(tpl_files)))
        for fn in tpl_files:
            rel = fn[len("data/minecraft/structure/"):-4]
            tname = f"minecraft:{rel}"
            raw_nbt = z.read(fn)
            if raw_nbt[:2] == b"\x1f\x8b":
                raw_nbt = gzip.decompress(raw_nbt)
            root = read_nbt(raw_nbt)
            sx, sy, sz = root["size"]
            w_str16(out, tname)
            out += struct.pack("<iii", sx, sy, sz)

            if "palettes" in root:
                pals = root["palettes"]
            else:
                pals = [root.get("palette", [])]
            out += struct.pack("<H", len(pals))
            for pal in pals:
                out += struct.pack("<H", len(pal))
                for entry in pal:
                    out += struct.pack("<H", resolve_palette_entry(entry, by_props, defaults))

            blks = root.get("blocks", [])
            out += struct.pack("<i", len(blks))
            for blk in blks:
                px, py, pz = blk["pos"]
                pidx = int(blk["state"])
                nbt = blk.get("nbt")
                has_nbt = 1 if nbt is not None else 0
                jfin = 65535
                mstr = ""
                lstr = ""
                if isinstance(nbt, dict):
                    if "final_state" in nbt:
                        jfin = parse_block_state_str(str(nbt["final_state"]), by_props, defaults)
                    if nbt.get("id") == "minecraft:structure_block" and nbt.get("mode") == "DATA":
                        mstr = str(nbt.get("metadata", ""))
                    if "LootTable" in nbt:
                        lstr = str(nbt["LootTable"])
                out += struct.pack("<BBBH", px, py, pz, pidx)
                out += struct.pack("<BH", has_nbt, jfin)
                w_str16(out, mstr)
                w_str16(out, lstr)

            ents = root.get("entities", [])
            out += struct.pack("<H", len(ents))
            for ent in ents:
                bx, by, bz = ent["blockPos"]
                px, py, pz = ent["pos"]
                eid = str((ent.get("nbt") or {}).get("id", ""))
                out += struct.pack("<iii", bx, by, bz)
                out += struct.pack("<ddd", float(px), float(py), float(pz))
                w_str16(out, eid)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "wb") as f:
        f.write(out)
    print(f"Wrote {OUT_PATH} ({len(out)} B, {len(tpl_files)} templates)")


if __name__ == "__main__":
    main()
