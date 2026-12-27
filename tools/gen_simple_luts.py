#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate data/waterlog_lut.bin and data/rt_states.bin from ref/generated/reports/blocks.json."""
import json
import os
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOCKS_PATH = os.path.join(ROOT, "ref", "generated", "reports", "blocks.json")


def gen_waterlog_lut(blocks):
    max_id = max(st["id"] for b in blocks.values() for st in b["states"])
    n = max_id + 1
    toggled = [0] * n
    flags = [0] * n
    for bdata in blocks.values():
        props_def = bdata.get("properties", {})
        if "waterlogged" not in props_def:
            continue
        by_key = {}
        for st in bdata["states"]:
            p = st.get("properties", {})
            key = tuple(sorted((k, v) for k, v in p.items() if k != "waterlogged"))
            by_key.setdefault(key, {})[p["waterlogged"]] = st["id"]
        for pair in by_key.values():
            f_id = pair.get("false")
            t_id = pair.get("true")
            if f_id is not None and t_id is not None:
                toggled[f_id] = t_id
                flags[f_id] = 1
                toggled[t_id] = f_id
                flags[t_id] = 2
    out = bytearray(struct.pack("<I", n))
    for i in range(n):
        out += struct.pack("<HB", toggled[i], flags[i])
    dst = os.path.join(ROOT, "data", "waterlog_lut.bin")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as f:
        f.write(out)
    print(f"Wrote {dst} ({len(out)} B, {n} states)")


def find_state(blocks, block_name, want=None):
    bdata = blocks[f"minecraft:{block_name}"]
    if not want:
        for st in bdata["states"]:
            if st.get("default"):
                return st["id"]
        return bdata["states"][0]["id"]
    for st in bdata["states"]:
        p = st.get("properties", {})
        if all(p.get(k) == str(v) for k, v in want.items()):
            return st["id"]
    raise KeyError(f"Missing state {block_name} {want}")


def gen_rt_states(blocks):
    entries = []
    def add(k, block_name, want=None):
        entries.append((k, find_state(blocks, block_name, want)))

    add("air", "air")
    add("stone", "stone")
    add("dirt", "dirt")
    add("sand", "sand")
    add("soul_sand", "soul_sand")
    add("mud", "mud")
    add("clay", "clay")
    add("water", "water", {"level": "0"})
    add("lava", "lava", {"level": "0"})
    add("ice", "ice")
    add("snow_1", "snow", {"layers": "1"})
    add("snow_3", "snow", {"layers": "3"})
    add("grass_block_false", "grass_block", {"snowy": "false"})
    add("grass_block_true", "grass_block", {"snowy": "true"})
    add("mycelium_false", "mycelium", {"snowy": "false"})
    add("mycelium_true", "mycelium", {"snowy": "true"})
    add("cactus_flower", "cactus_flower")
    add("pumpkin", "pumpkin")
    add("melon", "melon")
    add("jungle_log", "jungle_log", {"axis": "y"})
    add("end_stone", "end_stone")
    add("dripstone_block", "dripstone_block")
    add("cauldron", "cauldron")
    add("obsidian", "obsidian")
    add("bedrock", "bedrock")
    add("end_portal", "end_portal")
    add("nether_portal_x", "nether_portal", {"axis": "x"})
    add("nether_portal_z", "nether_portal", {"axis": "z"})
    for d, short in (("north", "n"), ("south", "s"), ("west", "w"), ("east", "e")):
        add(f"wall_torch_{short}", "wall_torch", {"facing": d})
    for idx, cname in enumerate(("copper_block", "exposed_copper", "weathered_copper", "oxidized_copper")):
        add(f"copper_{idx}", cname)
    add("budding_amethyst", "budding_amethyst")
    add("oak_sapling_0", "oak_sapling", {"stage": "0"})
    add("oak_sapling_1", "oak_sapling", {"stage": "1"})
    add("oak_leaves_d7_np", "oak_leaves", {"distance": "7", "persistent": "false", "waterlogged": "false"})
    add("oak_leaves_d7_p", "oak_leaves", {"distance": "7", "persistent": "true", "waterlogged": "false"})
    add("oak_leaves_d3_np", "oak_leaves", {"distance": "3", "persistent": "false", "waterlogged": "false"})
    add("glowstone", "glowstone")
    add("oak_slab_bottom", "oak_slab", {"type": "bottom", "waterlogged": "false"})
    add("oak_slab_top", "oak_slab", {"type": "top", "waterlogged": "false"})
    for i in range(8):
        add(f"wheat_{i}", "wheat", {"age": str(i)})
    for i in range(8):
        add(f"pumpkin_stem_{i}", "pumpkin_stem", {"age": str(i)})
    for d in ("north", "east", "south", "west"):
        add(f"attached_pumpkin_stem_{d}", "attached_pumpkin_stem", {"facing": d})
    for i in range(8):
        add(f"farmland_{i}", "farmland", {"moisture": str(i)})
    for i in range(16):
        add(f"sugar_cane_{i}", "sugar_cane", {"age": str(i)})
    for i in range(16):
        add(f"cactus_{i}", "cactus", {"age": str(i)})
    for i in range(4):
        add(f"nether_wart_{i}", "nether_wart", {"age": str(i)})
    for i in range(3):
        add(f"cocoa_n_{i}", "cocoa", {"age": str(i), "facing": "north"})
    for i in range(4):
        add(f"sweet_berry_{i}", "sweet_berry_bush", {"age": str(i)})
    for ba in range(2):
        for bl in ("none", "small", "large"):
            for bs in range(2):
                add(f"bamboo_{ba}_{bl}_{bs}", "bamboo", {"age": str(ba), "leaves": bl, "stage": str(bs)})
    for i in range(26):
        add(f"kelp_{i}", "kelp", {"age": str(i)})
    add("kelp_plant", "kelp_plant")
    for i in range(26):
        add(f"weeping_vines_{i}", "weeping_vines", {"age": str(i)})
    add("weeping_vines_plant", "weeping_vines_plant")
    for bpref, bname in (
        ("small_bud", "small_amethyst_bud"),
        ("medium_bud", "medium_amethyst_bud"),
        ("large_bud", "large_amethyst_bud"),
        ("amethyst_cluster", "amethyst_cluster"),
    ):
        for d in ("down", "up", "north", "south", "west", "east"):
            for wl in (0, 1):
                add(f"{bpref}_{d}_{wl}", bname, {"facing": d, "waterlogged": "true" if wl else "false"})
    add("dripstone_down_tip", "pointed_dripstone", {"thickness": "tip", "vertical_direction": "down", "waterlogged": "false"})
    for i in range(6):
        add(f"chorus_flower_{i}", "chorus_flower", {"age": str(i)})
    # chorus_plant bitmask: bits 0..5 -> down, up, north, south, west, east? Verify exact order!
    dirs = ("north", "east", "south", "west", "up", "down")
    for mask in range(64):
        want = {d: ("true" if (mask & (1 << i)) else "false") for i, d in enumerate(dirs)}
        add(f"chorus_plant_{mask}", "chorus_plant", want)
    for h in range(3):
        for e in range(1, 5):
            add(f"turtle_egg_{h}_{e}", "turtle_egg", {"hatch": str(h), "eggs": str(e)})

    out = bytearray(struct.pack("<i", len(entries)))
    for k, sid in entries:
        kb = k.encode("utf-8")
        out += struct.pack("<i", len(kb)) + kb + struct.pack("<i", sid)
    dst = os.path.join(ROOT, "data", "rt_states.bin")
    with open(dst, "wb") as f:
        f.write(out)
    print(f"Wrote {dst} ({len(out)} B, {len(entries)} entries)")


def main():
    with open(BLOCKS_PATH) as f:
        blocks = json.load(f)
    gen_waterlog_lut(blocks)
    gen_rt_states(blocks)


if __name__ == "__main__":
    main()
