#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Build data/feat_data.bin (AOT-compiled MC 26.4.1 worldgen feature tables v4).

Reads ONLY from the user's local ref/inner-server-26.4.1.jar,
ref/generated/reports/blocks.json, ref/generated/reports/registries.json,
and ref/java_facts.json (produced by McDataDumper.java).
"""

import gzip
import json
import math
import os
import struct
import sys
import zipfile
from collections import defaultdict, deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, "ref", "inner-server-26.4.1.jar")
BLOCKS_PATH = os.path.join(ROOT, "ref", "generated", "reports", "blocks.json")
REGS_PATH = os.path.join(ROOT, "ref", "generated", "reports", "registries.json")
FACTS_PATH = os.path.join(ROOT, "ref", "java_facts.json")
OUT_PATH = os.path.join(ROOT, "data", "feat_data.bin")

MAGIC = 0x46454154  # "FEAT"
VERSION = 4

DIRS6 = ["down", "up", "north", "south", "west", "east"]
DIR6_MAP = {d: i for i, d in enumerate(DIRS6)}
HORIZ4 = ["north", "east", "south", "west"]

HM_MAP = {
    "WORLD_SURFACE_WG": 0,
    "WORLD_SURFACE": 1,
    "OCEAN_FLOOR_WG": 2,
    "OCEAN_FLOOR": 3,
    "MOTION_BLOCKING": 4,
    "MOTION_BLOCKING_NO_LEAVES": 5,
}


def norm_id(s):
    if not isinstance(s, str):
        return ""
    return s if ":" in s else "minecraft:" + s


def f32_bits(v):
    return struct.unpack("<i", struct.pack("<f", float(v)))[0]


def f64_words(v):
    lo, hi = struct.unpack("<ii", struct.pack("<d", float(v)))
    return lo, hi


def parse_nbt(data):
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    pos = 0

    def u8():
        nonlocal pos
        v = data[pos]
        pos += 1
        return v

    def i16():
        nonlocal pos
        v, = struct.unpack_from(">h", data, pos)
        pos += 2
        return v

    def i32():
        nonlocal pos
        v, = struct.unpack_from(">i", data, pos)
        pos += 4
        return v

    def i64():
        nonlocal pos
        v, = struct.unpack_from(">q", data, pos)
        pos += 8
        return v

    def f32():
        nonlocal pos
        v, = struct.unpack_from(">f", data, pos)
        pos += 4
        return v

    def f64():
        nonlocal pos
        v, = struct.unpack_from(">d", data, pos)
        pos += 8
        return v

    def rstr():
        nonlocal pos
        n, = struct.unpack_from(">H", data, pos)
        pos += 2
        s = data[pos:pos + n].decode("utf-8", errors="replace")
        pos += n
        return s

    def rpay(t):
        nonlocal pos
        if t == 1:
            v = u8()
            return v - 256 if v >= 128 else v
        if t == 2:
            return i16()
        if t == 3:
            return i32()
        if t == 4:
            return i64()
        if t == 5:
            return f32()
        if t == 6:
            return f64()
        if t == 7:
            n = i32()
            pos += n
            return b""
        if t == 8:
            return rstr()
        if t == 9:
            et = u8()
            n = i32()
            return [rpay(et) for _ in range(n)]
        if t == 10:
            d = {}
            while True:
                ct = u8()
                if ct == 0:
                    return d
                nm = rstr()
                d[nm] = rpay(ct)
        if t == 11:
            n = i32()
            arr = struct.unpack_from(f">{n}i", data, pos)
            pos += 4 * n
            return list(arr)
        if t == 12:
            n = i32()
            pos += 8 * n
            return []
        raise ValueError(f"Unknown NBT tag {t}")

    rt = u8()
    assert rt == 10
    _ = rstr()
    return rpay(10)


def load_block_tags(zf):
    raw = {}
    prefix = "data/minecraft/tags/block/"
    for nm in zf.namelist():
        if nm.startswith(prefix) and nm.endswith(".json"):
            tname = "minecraft:" + nm[len(prefix):-5]
            raw[tname] = json.loads(zf.read(nm)).get("values", [])
    resolved = {}

    def resolve(tn, seen=None):
        if tn in resolved:
            return resolved[tn]
        if seen is None:
            seen = set()
        if tn in seen:
            return set()
        seen.add(tn)
        out = set()
        for entry in raw.get(tn, []):
            e = entry["id"] if isinstance(entry, dict) else entry
            if e.startswith("#"):
                out |= resolve(norm_id(e[1:]), seen)
            else:
                out.add(norm_id(e))
        resolved[tn] = out
        return out

    for tn in sorted(raw):
        resolve(tn)
    return resolved


def main():
    zf = zipfile.ZipFile(JAR_PATH, "r")
    blocks_json = json.load(open(BLOCKS_PATH, "r", encoding="utf-8"))
    regs_json = json.load(open(REGS_PATH, "r", encoding="utf-8"))
    facts = json.load(open(FACTS_PATH, "r", encoding="utf-8"))

    block_entries = regs_json["minecraft:block"]["entries"]
    block_name_to_id = {k: int(v["protocol_id"]) for k, v in block_entries.items()}
    num_blocks = max(block_name_to_id.values()) + 1

    # Map states
    num_states = 0
    state_block_id = []
    state_lookup = {}
    state_props_by_id = {}
    state_bname_by_id = {}
    block_default_state = [0] * num_blocks

    for bnm, binfo in blocks_json.items():
        bid = block_name_to_id.get(bnm, 0)
        for st in binfo["states"]:
            sid = int(st["id"])
            if sid + 1 > num_states:
                num_states = sid + 1
            props = {str(k): str(v) for k, v in st.get("properties", {}).items()}
            state_lookup[(bnm, tuple(sorted(props.items())))] = sid
            state_props_by_id[sid] = props
            state_bname_by_id[sid] = bnm
            if st.get("default"):
                block_default_state[bid] = sid

    state_block_id = [0] * num_states
    for sid, bnm in state_bname_by_id.items():
        state_block_id[sid] = block_name_to_id.get(bnm, 0)

    def lookup_state(bnm, overrides=None):
        bnm = norm_id(bnm)
        bid = block_name_to_id.get(bnm)
        if bid is None:
            return 0
        def_sid = block_default_state[bid]
        if not overrides:
            return def_sid
        props = dict(state_props_by_id.get(def_sid, {}))
        for k, v in overrides.items():
            if k in props:
                props[k] = str(v).lower() if isinstance(v, bool) else str(v)
        return state_lookup.get((bnm, tuple(sorted(props.items()))), def_sid)

    def lookup_state_obj(obj):
        if isinstance(obj, str):
            return lookup_state(obj)
        if isinstance(obj, dict):
            bnm = obj.get("Name") or obj.get("id") or "minecraft:air"
            props = obj.get("Properties") or obj.get("properties") or {}
            return lookup_state(bnm, props)
        return 0

    def try_set_prop(sid, prop, val):
        bnm = state_bname_by_id.get(sid)
        if not bnm:
            return sid
        props = state_props_by_id.get(sid, {})
        if prop not in props:
            return sid
        np = dict(props)
        np[prop] = str(val).lower() if isinstance(val, bool) else str(val)
        return state_lookup.get((bnm, tuple(sorted(np.items()))), sid)

    def try_set_prop_or_none(sid, prop, val):
        bnm = state_bname_by_id.get(sid)
        if not bnm:
            return 0xFFFF
        props = state_props_by_id.get(sid, {})
        if prop not in props:
            return 0xFFFF
        np = dict(props)
        np[prop] = str(val).lower() if isinstance(val, bool) else str(val)
        return state_lookup.get((bnm, tuple(sorted(np.items()))), 0xFFFF)

    # State flags & extra from McDataDumper
    state_flags = [int(x) & 0xFFFFFFFF for x in facts["feat_state_flags"]]
    state_extra = [int(x) & 0xFFFFFFFF for x in facts["feat_state_extra"]]
    assert len(state_flags) == num_states and len(state_extra) == num_states
    all_block_tags = load_block_tags(zf)
    snow_cannot = all_block_tags.get("minecraft:cannot_support_snow_layer", set())
    snow_override = all_block_tags.get("minecraft:support_override_snow_layer", set())
    for sid in range(num_states):
        bnm = state_bname_by_id[sid]
        e = state_extra[sid] & ~((1 << 10) | (1 << 11))
        if bnm in snow_cannot:
            e |= (1 << 10)
        if bnm in snow_override:
            e |= (1 << 11)
        state_extra[sid] = e

    # Per-state transition arrays
    state_snowy_true = [0xFFFF] * num_states
    state_axis_x = [0xFFFF] * num_states
    state_axis_z = [0xFFFF] * num_states
    state_wl_true = [0xFFFF] * num_states
    state_wl_false = [0xFFFF] * num_states
    state_upper_half = [0xFFFF] * num_states
    state_leaves_base = [0xFFFF] * num_states
    state_leaves_dist = [0] * num_states
    state_leaves_step = [0] * num_states
    state_mf_mask = [255] * num_states
    state_mc_code = [255] * num_states

    side_code = {"none": 0, "low": 1, "tall": 2}
    for sid in range(num_states):
        bnm = state_bname_by_id[sid]
        props = state_props_by_id[sid]
        state_snowy_true[sid] = try_set_prop_or_none(sid, "snowy", "true")
        state_axis_x[sid] = try_set_prop_or_none(sid, "axis", "x")
        state_axis_z[sid] = try_set_prop_or_none(sid, "axis", "z")
        state_wl_true[sid] = try_set_prop_or_none(sid, "waterlogged", "true")
        state_wl_false[sid] = try_set_prop_or_none(sid, "waterlogged", "false")
        state_upper_half[sid] = try_set_prop_or_none(sid, "half", "upper")
        if "distance" in props and (state_extra[sid] & (1 << 21)):
            d = int(props["distance"])
            state_leaves_dist[sid] = d
            s1 = try_set_prop(sid, "distance", "1")
            s2 = try_set_prop(sid, "distance", "2")
            state_leaves_base[sid] = s1
            step = s2 - s1
            state_leaves_step[sid] = step
        if bnm in ("minecraft:glow_lichen", "minecraft:sculk_vein", "minecraft:resin_clump"):
            m = 0
            for di, dn in enumerate(DIRS6):
                if props.get(dn) == "true":
                    m |= (1 << di)
            state_mf_mask[sid] = m
        if bnm == "minecraft:pale_moss_carpet":
            is_b = 1 if props.get("bottom") == "true" else 0
            n = side_code.get(props.get("north", "none"), 0)
            e = side_code.get(props.get("east", "none"), 0)
            s = side_code.get(props.get("south", "none"), 0)
            w = side_code.get(props.get("west", "none"), 0)
            state_mc_code[sid] = is_b * 81 + n * 27 + e * 9 + s * 3 + w

    # 13 Fixed lookup tables
    mf_blocks = ["minecraft:glow_lichen", "minecraft:sculk_vein", "minecraft:resin_clump"]
    mf_table = []
    for mb in mf_blocks:
        for wl in ("false", "true"):
            for mask in range(64):
                ov = {"waterlogged": wl}
                for di, dn in enumerate(DIRS6):
                    ov[dn] = "true" if (mask & (1 << di)) else "false"
                mf_table.append(lookup_state(mb, ov))

    vine_face_states = [0]
    for dn in ("up", "north", "south", "west", "east"):
        ov = {k: ("true" if k == dn else "false") for k in ("up", "north", "south", "west", "east")}
        vine_face_states.append(lookup_state("minecraft:vine", ov))

    mush_table = []
    for mb in ("minecraft:red_mushroom_block", "minecraft:brown_mushroom_block"):
        for mask in range(64):
            ov = {dn: ("true" if (mask & (1 << di)) else "false") for di, dn in enumerate(DIRS6)}
            mush_table.append(lookup_state(mb, ov))

    shelf_table = []
    for h in HORIZ4:
        for age in ("0", "1"):
            shelf_table.append(lookup_state("minecraft:shelf_mushroom", {"facing": h, "age": age}))

    weeping_table = [lookup_state("minecraft:weeping_vines", {"age": str(a)}) for a in range(26)]

    cocoa_table = []
    for h in HORIZ4:
        for age in ("0", "1", "2"):
            cocoa_table.append(lookup_state("minecraft:cocoa", {"facing": h, "age": age}))

    mossy_carpet_table = []
    sv_names = ["none", "low", "tall"]
    for is_b in ("false", "true"):
        for n in sv_names:
            for e in sv_names:
                for s in sv_names:
                    for w in sv_names:
                        mossy_carpet_table.append(lookup_state("minecraft:pale_moss_carpet", {
                            "bottom": is_b, "north": n, "east": e, "south": s, "west": w
                        }))

    speleothem_table = []
    sp_blocks = ["minecraft:pointed_dripstone", "minecraft:icicle", "minecraft:sulfur_spike"]
    th_names = ["tip_merge", "tip", "frustum", "middle", "base"]
    for sb in sp_blocks:
        for du in ("down", "up"):
            for th in th_names:
                for wl in ("false", "true"):
                    for att in ("false", "true"):
                        speleothem_table.append(lookup_state(sb, {
                            "vertical_direction": du, "thickness": th, "waterlogged": wl, "attached": att
                        }))

    amethyst_table = []
    for ab in ("minecraft:small_amethyst_bud", "minecraft:medium_amethyst_bud",
               "minecraft:large_amethyst_bud", "minecraft:amethyst_cluster"):
        for dn in DIRS6:
            for wl in ("false", "true"):
                amethyst_table.append(lookup_state(ab, {"facing": dn, "waterlogged": wl}))

    chorus_plant_table = []
    for mask in range(64):
        ov = {dn: ("true" if (mask & (1 << di)) else "false") for di, dn in enumerate(DIRS6)}
        chorus_plant_table.append(lookup_state("minecraft:chorus_plant", ov))

    iron_bars_table = []
    for mask in range(16):
        ov = {
            "north": "true" if (mask & 1) else "false",
            "south": "true" if (mask & 2) else "false",
            "west": "true" if (mask & 4) else "false",
            "east": "true" if (mask & 8) else "false",
            "waterlogged": "false",
        }
        iron_bars_table.append(lookup_state("minecraft:iron_bars", ov))

    wall_torch_table = [lookup_state("minecraft:wall_torch", {"facing": h}) for h in HORIZ4]
    chest_table = [lookup_state("minecraft:chest", {"type": "single", "facing": h, "waterlogged": "false"}) for h in HORIZ4]

    # Biomes (sorted alphabetically matching MC 26.4.1 / wg_rtree.bin!)
    biome_files = sorted(
        n for n in zf.namelist()
        if n.startswith("data/minecraft/worldgen/biome/") and n.endswith(".json")
    )
    biome_names = ["minecraft:" + n[len("data/minecraft/worldgen/biome/"):-5] for n in biome_files]
    biome_id_map = {nm: i for i, nm in enumerate(biome_names)}
    num_biomes = len(biome_names)
    biome_jsons = [json.loads(zf.read(fn)) for fn in biome_files]
    biome_has_precip = [1 if bj.get("has_precipitation", True) else 0 for bj in biome_jsons]

    # Block tags (loaded above)
    tag_words = (num_blocks + 63) // 64
    tag_names_sorted = sorted(all_block_tags.keys())
    tag_id_map = {tn: i for i, tn in enumerate(tag_names_sorted)}

    def get_tag_id(tn):
        tn = norm_id(tn.lstrip("#"))
        if tn not in tag_id_map:
            tag_id_map[tn] = len(tag_names_sorted)
            tag_names_sorted.append(tn)
            all_block_tags[tn] = set()
        return tag_id_map[tn]

    # Named JSON registries from JAR
    named_features = {}
    for n in sorted(zf.namelist()):
        if n.startswith("data/minecraft/worldgen/feature/") and n.endswith(".json"):
            k = "minecraft:" + n[len("data/minecraft/worldgen/feature/"):-5]
            named_features[k] = json.loads(zf.read(n))

    named_placed = {}
    for n in sorted(zf.namelist()):
        if n.startswith("data/minecraft/worldgen/placed_feature/") and n.endswith(".json"):
            k = "minecraft:" + n[len("data/minecraft/worldgen/placed_feature/"):-5]
            named_placed[k] = json.loads(zf.read(n))

    named_bsp = {}
    for n in sorted(zf.namelist()):
        if n.startswith("data/minecraft/worldgen/block_state_provider/") and n.endswith(".json"):
            k = "minecraft:" + n[len("data/minecraft/worldgen/block_state_provider/"):-5]
            named_bsp[k] = json.loads(zf.read(n))

    # Pool & tables (reserve pool[0..120] for well-known constants)
    pool = [0] * 121
    int_provs = []
    float_provs = []
    height_provs = []
    preds = []
    rule_tests = []
    state_provs = []
    mods = []
    noise_raw = []
    features = []
    placed = []

    feat_id_by_name = {}
    placed_id_by_name = {}

    # Fill pool[0..120] well-known constants matching feat_tables.blood C_*
    const_tags = [
        (0, "minecraft:supports_vegetation"),
        (1, "minecraft:supports_dry_vegetation"),
        (2, "minecraft:supports_azalea"),
        (3, "minecraft:supports_sugar_cane"),
        (4, "minecraft:supports_sugar_cane_adjacently"),
        (5, "minecraft:supports_cactus"),
        (6, "minecraft:supports_crimson_roots"),
        (7, "minecraft:supports_warped_roots"),
        (8, "minecraft:supports_nether_sprouts"),
        (9, "minecraft:supports_crimson_fungus"),
        (10, "minecraft:supports_warped_fungus"),
        (11, "minecraft:supports_mangrove_propagule"),
        (12, "minecraft:supports_lily_pad"),
        (13, "minecraft:soul_fire_base_blocks"),
        (14, "minecraft:replaceable_by_trees"),
        (15, "minecraft:logs"),
        (16, "minecraft:leaves"),
        (17, "minecraft:replaceable_by_mushrooms"),
        (18, "minecraft:supports_small_dripleaf"),
        (19, "minecraft:supports_big_dripleaf"),
        (60, "minecraft:supports_bamboo"),
        (61, "minecraft:beneath_bamboo_podzol_replaceable"),
        (62, "minecraft:features_cannot_replace"),
        (63, "minecraft:base_stone_overworld"),
        (64, "minecraft:supports_chorus_plant"),
        (102, "minecraft:sculk_replaceable"),
        (103, "minecraft:sculk_replaceable_world_gen"),
        (104, "minecraft:sculk_growth_inhibitors"),
        (105, "minecraft:fire"),
        (117, "minecraft:corals"),
        (118, "minecraft:wall_corals"),
        (120, "minecraft:supports_hanging_mangrove_propagule"),
    ]
    for idx, tnm in const_tags:
        pool[idx] = get_tag_id(tnm)

    const_blks = [
        (20, "minecraft:vine"),
        (21, "minecraft:fire"),
        (22, "minecraft:soul_fire"),
        (23, "minecraft:seagrass"),
        (24, "minecraft:tall_seagrass"),
        (25, "minecraft:spore_blossom"),
        (26, "minecraft:lily_pad"),
        (27, "minecraft:sugar_cane"),
        (28, "minecraft:cactus"),
        (29, "minecraft:brown_mushroom"),
        (30, "minecraft:red_mushroom"),
        (31, "minecraft:dead_bush"),
        (32, "minecraft:crimson_roots"),
        (33, "minecraft:warped_roots"),
        (34, "minecraft:nether_sprouts"),
        (35, "minecraft:crimson_fungus"),
        (36, "minecraft:warped_fungus"),
        (37, "minecraft:azalea"),
        (38, "minecraft:flowering_azalea"),
        (39, "minecraft:small_dripleaf"),
        (40, "minecraft:big_dripleaf"),
        (41, "minecraft:big_dripleaf_stem"),
        (42, "minecraft:nether_wart_block"),
        (43, "minecraft:weeping_vines_plant"),
        (44, "minecraft:shelf_mushroom"),
        (45, "minecraft:bee_nest"),
        (46, "minecraft:red_mushroom_block"),
        (47, "minecraft:brown_mushroom_block"),
        (48, "minecraft:glow_lichen"),
        (49, "minecraft:sculk_vein"),
        (50, "minecraft:resin_clump"),
        (51, "minecraft:magma_block"),
        (52, "minecraft:mangrove_propagule"),
        (58, "minecraft:pale_moss_carpet"),
        (65, "minecraft:podzol"),
        (66, "minecraft:dirt_path"),
        (67, "minecraft:packed_ice"),
        (68, "minecraft:blue_ice"),
        (69, "minecraft:snow_block"),
        (70, "minecraft:chest"),
        (71, "minecraft:spawner"),
        (72, "minecraft:nether_bricks"),
        (73, "minecraft:nether_brick_fence"),
        (74, "minecraft:nether_brick_stairs"),
        (75, "minecraft:nether_wart"),
        (76, "minecraft:chorus_plant"),
        (77, "minecraft:chorus_flower"),
        (78, "minecraft:obsidian"),
        (79, "minecraft:end_stone"),
        (80, "minecraft:end_gateway"),
        (81, "minecraft:end_portal"),
        (82, "minecraft:cobblestone"),
        (83, "minecraft:mossy_cobblestone"),
        (84, "minecraft:stone"),
        (85, "minecraft:coal_ore"),
        (86, "minecraft:deepslate_diamond_ore"),
        (87, "minecraft:cave_air"),
        (88, "minecraft:torch"),
        (89, "minecraft:pointed_dripstone"),
        (90, "minecraft:icicle"),
        (91, "minecraft:sulfur_spike"),
        (101, "minecraft:hanging_roots"),
        (106, "minecraft:sculk"),
        (107, "minecraft:sculk_catalyst"),
        (108, "minecraft:sculk_sensor"),
        (109, "minecraft:sculk_shrieker"),
        (110, "minecraft:moving_piston"),
        (111, "minecraft:suspicious_sand"),
        (115, "minecraft:short_dry_grass"),
        (116, "minecraft:tall_dry_grass"),
        (119, "minecraft:sea_pickle"),
    ]
    for idx, bnm in const_blks:
        pool[idx] = block_name_to_id.get(bnm, 0)

    pool[53] = lookup_state("minecraft:bee_nest", {"facing": "south", "honey_level": "0"})
    pool[54] = lookup_state("minecraft:weeping_vines_plant")
    pool[55] = lookup_state("minecraft:creaking_heart", {"axis": "y", "creaking_heart_state": "dormant", "natural": "true"})
    pool[56] = lookup_state("minecraft:pale_hanging_moss", {"tip": "true"})
    pool[57] = lookup_state("minecraft:pale_hanging_moss", {"tip": "false"})
    pool[92] = lookup_state("minecraft:bamboo", {"age": "1", "leaves": "none", "stage": "0"})
    pool[93] = lookup_state("minecraft:bamboo", {"age": "1", "leaves": "large", "stage": "1"})
    pool[94] = lookup_state("minecraft:bamboo", {"age": "1", "leaves": "large", "stage": "0"})
    pool[95] = lookup_state("minecraft:bamboo", {"age": "1", "leaves": "small", "stage": "0"})
    pool[96] = lookup_state("minecraft:chorus_flower", {"age": "5"})
    pool[97] = lookup_state("minecraft:bone_block", {"axis": "x"})
    pool[98] = lookup_state("minecraft:bone_block", {"axis": "y"})
    pool[99] = lookup_state("minecraft:bone_block", {"axis": "z"})
    pool[100] = lookup_state("minecraft:fire")
    pool[112] = lookup_state("minecraft:sculk_shrieker", {"can_summon": "true", "shrieking": "false", "waterlogged": "false"})
    pool[113] = lookup_state("minecraft:sculk_shrieker", {"can_summon": "true", "shrieking": "false", "waterlogged": "true"})
    pool[114] = lookup_state("minecraft:sculk_sensor", {"waterlogged": "true"})

    # Helpers to resolve block lists (string, "#tag", or list of strings)
    def resolve_block_ids(spec):
        if isinstance(spec, str):
            if spec.startswith("#"):
                return sorted(block_name_to_id[b] for b in all_block_tags.get(norm_id(spec[1:]), set()) if b in block_name_to_id)
            bid = block_name_to_id.get(norm_id(spec))
            return [bid] if bid is not None else []
        if isinstance(spec, list):
            out = []
            for x in spec:
                out.extend(resolve_block_ids(x))
            return out
        return []

    def encode_anchor(a):
        if isinstance(a, dict):
            if "absolute" in a:
                return 0, int(a["absolute"])
            if "above_bottom" in a:
                return 1, int(a["above_bottom"])
            if "below_top" in a:
                return 2, int(a["below_top"])
            if "relative_to_sea_level" in a:
                return 3, int(a["relative_to_sea_level"])
        if isinstance(a, int):
            return 0, int(a)
        return 0, 0

    def compile_int_prov(obj):
        if isinstance(obj, (int, float)):
            idx = len(int_provs)
            int_provs.append((0, int(obj), 0, 0))
            return idx
        if not isinstance(obj, dict):
            idx = len(int_provs)
            int_provs.append((0, 0, 0, 0))
            return idx
        t = norm_id(obj.get("type", "minecraft:constant"))
        v = obj.get("value", obj)
        if not isinstance(v, dict):
            v = obj
        if t == "minecraft:constant":
            val = int(obj["value"]) if isinstance(obj.get("value"), (int, float)) else 0
            idx = len(int_provs)
            int_provs.append((0, val, 0, 0))
            return idx
        if t == "minecraft:uniform":
            mn = int(v.get("min_inclusive", 0))
            mx = int(v.get("max_inclusive", mn))
            idx = len(int_provs)
            int_provs.append((1, mn, mx, 0))
            return idx
        if t == "minecraft:biased_to_bottom":
            mn = int(v.get("min_inclusive", 0))
            mx = int(v.get("max_inclusive", mn))
            idx = len(int_provs)
            int_provs.append((2, mn, mx, 0))
            return idx
        if t == "minecraft:trapezoid":
            mn = int(v.get("min", v.get("min_inclusive", 0)))
            mx = int(v.get("max", v.get("max_inclusive", mn)))
            pl = int(v.get("plateau", 0))
            idx = len(int_provs)
            int_provs.append((3, mn, mx, pl))
            return idx
        if t == "minecraft:clamped":
            src = compile_int_prov(v.get("source", 0))
            mn = int(v.get("min_inclusive", 0))
            mx = int(v.get("max_inclusive", mn))
            idx = len(int_provs)
            int_provs.append((4, src, mn, mx))
            return idx
        if t == "minecraft:clamped_normal":
            off = len(pool)
            pool.extend([
                f32_bits(v.get("mean", 0.0)),
                f32_bits(v.get("deviation", 1.0)),
                int(v.get("min_inclusive", 0)),
                int(v.get("max_inclusive", 0)),
            ])
            idx = len(int_provs)
            int_provs.append((5, off, 0, 0))
            return idx
        if t == "minecraft:weighted_list":
            dist = obj.get("distribution", v.get("distribution", []))
            pairs = []
            tot = 0
            for e in dist:
                w = int(e.get("weight", 1))
                cid = compile_int_prov(e.get("data", 0))
                pairs.extend([w, cid])
                tot += w
            off = len(pool)
            pool.extend(pairs)
            idx = len(int_provs)
            int_provs.append((6, off, len(dist), tot))
            return idx
        raise ValueError(f"Unknown IntProvider {t}: {obj}")

    def compile_float_prov(obj):
        if isinstance(obj, (int, float)):
            idx = len(float_provs)
            float_provs.append((0, f32_bits(obj), 0, 0, 0))
            return idx
        t = norm_id(obj.get("type", "minecraft:constant"))
        v = obj.get("value", obj)
        if not isinstance(v, dict):
            v = obj
        if t == "minecraft:constant":
            val = float(obj.get("value", 0.0))
            idx = len(float_provs)
            float_provs.append((0, f32_bits(val), 0, 0, 0))
            return idx
        if t == "minecraft:uniform":
            mn = float(v.get("min_inclusive", 0.0))
            mx = float(v.get("max_exclusive", mn))
            idx = len(float_provs)
            float_provs.append((1, f32_bits(mn), f32_bits(mx), 0, 0))
            return idx
        if t == "minecraft:clamped_normal":
            mean = float(v.get("mean", 0.0))
            dev = float(v.get("deviation", 1.0))
            mn = float(v.get("min", 0.0))
            mx = float(v.get("max", 1.0))
            idx = len(float_provs)
            float_provs.append((2, f32_bits(mean), f32_bits(dev), f32_bits(mn), f32_bits(mx)))
            return idx
        if t == "minecraft:trapezoid":
            mn = float(v.get("min", 0.0))
            mx = float(v.get("max", mn))
            pl = float(v.get("plateau", 0.0))
            idx = len(float_provs)
            float_provs.append((3, f32_bits(mn), f32_bits(mx), f32_bits(pl), 0))
            return idx
        raise ValueError(f"Unknown FloatProvider {t}: {obj}")

    def compile_height_prov(obj):
        if isinstance(obj, dict) and any(k in obj for k in ("absolute", "above_bottom", "below_top", "relative_to_sea_level")):
            mk, mv = encode_anchor(obj)
            idx = len(height_provs)
            height_provs.append((0, mk, mv, mk, mv, 0))
            return idx
        t = norm_id(obj.get("type", "minecraft:constant"))
        if t == "minecraft:constant":
            mk, mv = encode_anchor(obj.get("value", {}))
            idx = len(height_provs)
            height_provs.append((0, mk, mv, mk, mv, 0))
            return idx
        if t == "minecraft:uniform":
            mk, mv = encode_anchor(obj.get("min_inclusive", {}))
            xk, xv = encode_anchor(obj.get("max_inclusive", {}))
            idx = len(height_provs)
            height_provs.append((1, mk, mv, xk, xv, 0))
            return idx
        if t == "minecraft:trapezoid":
            mk, mv = encode_anchor(obj.get("min_inclusive", {}))
            xk, xv = encode_anchor(obj.get("max_inclusive", {}))
            pl = int(obj.get("plateau", 0))
            idx = len(height_provs)
            height_provs.append((2, mk, mv, xk, xv, pl))
            return idx
        if t == "minecraft:biased_to_bottom":
            mk, mv = encode_anchor(obj.get("min_inclusive", {}))
            xk, xv = encode_anchor(obj.get("max_inclusive", {}))
            inn = int(obj.get("inner", 1))
            idx = len(height_provs)
            height_provs.append((3, mk, mv, xk, xv, inn))
            return idx
        if t == "minecraft:very_biased_to_bottom":
            mk, mv = encode_anchor(obj.get("min_inclusive", {}))
            xk, xv = encode_anchor(obj.get("max_inclusive", {}))
            inn = int(obj.get("inner", 1))
            idx = len(height_provs)
            height_provs.append((4, mk, mv, xk, xv, inn))
            return idx
        if t == "minecraft:weighted_list":
            dist = obj.get("distribution", [])
            pairs = []
            tot = 0
            for e in dist:
                w = int(e.get("weight", 1))
                cid = compile_height_prov(e.get("data", {}))
                pairs.extend([w, cid])
                tot += w
            off = len(pool)
            pool.extend(pairs)
            idx = len(height_provs)
            height_provs.append((5, 0, off, 0, len(dist), tot))
            return idx
        raise ValueError(f"Unknown HeightProvider {t}: {obj}")

    def compile_rule_test(obj):
        t = norm_id(obj.get("predicate_type") or obj.get("type") or "minecraft:always_true")
        if t == "minecraft:always_true":
            idx = len(rule_tests)
            rule_tests.append((0, 0, 0, 0))
            return idx
        if t == "minecraft:block_match":
            bid = block_name_to_id.get(norm_id(obj.get("block", "minecraft:air")), 0)
            idx = len(rule_tests)
            rule_tests.append((1, bid, 0, 0))
            return idx
        if t == "minecraft:blockstate_match":
            sid = lookup_state_obj(obj.get("block_state", {}))
            idx = len(rule_tests)
            rule_tests.append((2, sid, 0, 0))
            return idx
        if t == "minecraft:tag_match":
            tid = get_tag_id(obj.get("tag", ""))
            idx = len(rule_tests)
            rule_tests.append((3, tid, 0, 0))
            return idx
        if t == "minecraft:height_range":
            mn = int(obj.get("min_inclusive", -2048))
            mx = int(obj.get("max_inclusive", 2048))
            idx = len(rule_tests)
            rule_tests.append((4, mn, mx, 0))
            return idx
        if t == "minecraft:all_of":
            ch = [compile_rule_test(c) for c in obj.get("predicates", [])]
            off = len(pool)
            pool.extend(ch)
            idx = len(rule_tests)
            rule_tests.append((5, off, len(ch), 0))
            return idx
        if t == "minecraft:any_of":
            ch = [compile_rule_test(c) for c in obj.get("predicates", [])]
            off = len(pool)
            pool.extend(ch)
            idx = len(rule_tests)
            rule_tests.append((6, off, len(ch), 0))
            return idx
        if t == "minecraft:random_block_match":
            bid = block_name_to_id.get(norm_id(obj.get("block", "minecraft:air")), 0)
            pr = f32_bits(obj.get("probability", 1.0))
            idx = len(rule_tests)
            rule_tests.append((7, bid, pr, 0))
            return idx
        if t == "minecraft:random_blockstate_match":
            sid = lookup_state_obj(obj.get("block_state", {}))
            pr = f32_bits(obj.get("probability", 1.0))
            idx = len(rule_tests)
            rule_tests.append((8, sid, pr, 0))
            return idx
        raise ValueError(f"Unknown RuleTest {t}: {obj}")

    def compile_pred(obj):
        if not obj or not isinstance(obj, dict):
            idx = len(preds)
            preds.append((0, 0, 0, 0, 0))
            return idx
        t = norm_id(obj.get("type", "minecraft:true"))
        off = obj.get("offset", [0, 0, 0])
        ox, oy, oz = int(off[0]), int(off[1]), int(off[2])
        if t == "minecraft:true":
            idx = len(preds)
            preds.append((0, 0, 0, 0, 0))
            return idx
        if t == "minecraft:matching_block_tag":
            tid = get_tag_id(obj.get("tag", ""))
            idx = len(preds)
            preds.append((1, ox, oy, oz, tid))
            return idx
        if t == "minecraft:matching_blocks":
            bids = resolve_block_ids(obj.get("blocks", []))
            po = len(pool)
            pool.append(len(bids))
            pool.extend(bids)
            idx = len(preds)
            preds.append((2, ox, oy, oz, po))
            return idx
        if t == "minecraft:matching_fluids":
            fls = obj.get("fluids", [])
            if isinstance(fls, str):
                fls = [fls]
            mask = 0
            for f in fls:
                fn = norm_id(f)
                if fn == "minecraft:empty": mask |= 1
                elif fn == "minecraft:water": mask |= 2
                elif fn == "minecraft:flowing_water": mask |= 4
                elif fn == "minecraft:lava": mask |= 8
                elif fn == "minecraft:flowing_lava": mask |= 16
            idx = len(preds)
            preds.append((3, ox, oy, oz, mask))
            return idx
        if t == "minecraft:all_of":
            ch = [compile_pred(c) for c in obj.get("predicates", [])]
            po = len(pool)
            pool.extend(ch)
            idx = len(preds)
            preds.append((4, po, len(ch), 0, 0))
            return idx
        if t == "minecraft:any_of":
            ch = [compile_pred(c) for c in obj.get("predicates", [])]
            po = len(pool)
            pool.extend(ch)
            idx = len(preds)
            preds.append((5, po, len(ch), 0, 0))
            return idx
        if t == "minecraft:not":
            cid = compile_pred(obj.get("predicate", {}))
            idx = len(preds)
            preds.append((6, cid, 0, 0, 0))
            return idx
        if t == "minecraft:solid":
            idx = len(preds)
            preds.append((7, ox, oy, oz, 0))
            return idx
        if t == "minecraft:replaceable":
            idx = len(preds)
            preds.append((8, ox, oy, oz, 0))
            return idx
        if t == "minecraft:has_sturdy_face":
            d = DIR6_MAP.get(obj.get("direction", "up"), 1)
            idx = len(preds)
            preds.append((9, ox, oy, oz, d))
            return idx
        if t == "minecraft:inside_world_bounds":
            idx = len(preds)
            preds.append((10, ox, oy, oz, 0))
            return idx
        if t == "minecraft:below_heightmap":
            hm = HM_MAP.get(obj.get("heightmap", "WORLD_SURFACE_WG"), 0)
            idx = len(preds)
            preds.append((11, hm, 0, 0, 0))
            return idx
        if t == "minecraft:height_range":
            mk, mv = encode_anchor(obj.get("min_inclusive", {"above_bottom": 0}))
            xk, xv = encode_anchor(obj.get("max_inclusive", {"below_top": 0}))
            idx = len(preds)
            preds.append((12, mk, mv, xk, xv))
            return idx
        if t == "minecraft:would_survive":
            sid = lookup_state_obj(obj.get("state", {}))
            idx = len(preds)
            preds.append((13, ox, oy, oz, sid))
            return idx
        if t == "minecraft:volume_match":
            bmin = obj.get("min_inclusive", obj.get("from", [0, 0, 0]))
            bmax = obj.get("max_inclusive", obj.get("to", [0, 0, 0]))
            cp = compile_pred(obj.get("predicate", {}))
            po = len(pool)
            pool.extend([int(bmin[0]), int(bmin[1]), int(bmin[2]), int(bmax[0]), int(bmax[1]), int(bmax[2]), cp])
            idx = len(preds)
            preds.append((14, po, 0, 0, 0))
            return idx
        raise ValueError(f"Unknown BlockPredicate {t}: {obj}")

    def add_noise(seed, noise_obj):
        base_oct = int(noise_obj.get("base_octave", noise_obj.get("firstOctave", 0)))
        mods_f = noise_obj.get("amplitudes", noise_obj.get("octave_modifiers", []))
        if "base_amplitude" in noise_obj:
            base_amp = float(noise_obj["base_amplitude"])
            oct_cnt = int(noise_obj.get("octave_count", max(1, len(mods_f))))
            m_list = [float(x) for x in mods_f]
        else:
            # Legacy NormalNoise amplitudes list -> base_amp = 1.0, oct_cnt = len(amps)
            m_list = [float(x) for x in mods_f]
            oct_cnt = max(1, len(m_list))
            base_amp = 0.955388882960065
        m_off = len(pool)
        for mv in m_list:
            lo, hi = f64_words(mv)
            pool.extend([lo, hi])
        slo = int(seed) & 0xFFFFFFFF
        shi = (int(seed) >> 32) & 0xFFFFFFFF
        if slo >= 0x80000000: slo -= 0x100000000
        if shi >= 0x80000000: shi -= 0x100000000
        alo, ahi = f64_words(base_amp)
        ni = len(noise_raw)
        noise_raw.append((slo, shi, base_oct, oct_cnt, alo, ahi, len(m_list), m_off))
        return ni

    def collect_possible_states(sp_id, visited=None):
        if visited is None:
            visited = set()
        if sp_id < 0 or sp_id in visited:
            return []
        visited.add(sp_id)
        k, a, b, c = state_provs[sp_id]
        if k == 0:
            return [a]
        if k == 1:
            out = []
            for i in range(b):
                out.extend(collect_possible_states(pool[a + i * 2 + 1], visited))
            return out
        if k == 2:
            out = []
            nb = pool[c]
            for bi in range(nb):
                off = c + 1 + bi * 7
                out.extend(pool[off + 1:off + 7])
            return out
        if k == 3:
            out = []
            if a >= 0:
                out.extend(collect_possible_states(a, visited))
            for i in range(c):
                out.extend(collect_possible_states(pool[b + i * 2 + 1], visited))
            return out
        if k == 4:
            out = []
            cnt_v = pool[c + 1]
            nb = pool[c + 2]
            stride = 1 + cnt_v
            for bi in range(nb):
                off = c + 3 + bi * stride
                out.extend(pool[off + 1:off + 1 + cnt_v])
            return out
        if k == 5:
            return list(pool[a:a + b])
        return []

    def compile_state_prov(obj):
        if obj is None:
            return -1
        if isinstance(obj, str):
            nm = norm_id(obj)
            if nm in named_bsp:
                return compile_state_prov(named_bsp[nm])
            sid = lookup_state(nm)
            idx = len(state_provs)
            state_provs.append((0, sid, 0, 0))
            return idx
        if not isinstance(obj, dict):
            return -1
        if "type" not in obj:
            sid = lookup_state_obj(obj)
            idx = len(state_provs)
            state_provs.append((0, sid, 0, 0))
            return idx
        t = norm_id(obj["type"])
        if t in ("minecraft:simple_state_provider", "minecraft:simple"):
            sid = lookup_state_obj(obj.get("state", {}))
            idx = len(state_provs)
            state_provs.append((0, sid, 0, 0))
            return idx
        if t in ("minecraft:weighted_state_provider", "minecraft:weighted"):
            ents = obj.get("entries", [])
            pairs = []
            tot = 0
            for e in ents:
                w = int(e.get("weight", 1))
                cid = compile_state_prov(e.get("data"))
                pairs.extend([w, cid])
                tot += w
            off = len(pool)
            pool.extend(pairs)
            idx = len(state_provs)
            state_provs.append((1, off, len(ents), tot))
            return idx
        if t in ("minecraft:rotated_block_provider", "minecraft:rotated"):
            inner_obj = obj.get("state") or obj.get("source") or obj.get("block") or "minecraft:air"
            inner_id = compile_state_prov(inner_obj)
            opt_dir = obj.get("direction")
            dval = DIR6_MAP[opt_dir] if isinstance(opt_dir, str) and opt_dir in DIR6_MAP else -1
            bases = sorted(set(collect_possible_states(inner_id)))
            po = len(pool)
            pool.append(len(bases))
            axis_for_dir = ["y", "y", "z", "z", "x", "x"]
            for bsid in bases:
                pool.append(bsid)
                for di, dn in enumerate(DIRS6):
                    s = bsid
                    s = try_set_prop(s, "axis", axis_for_dir[di])
                    props = state_props_by_id.get(s, {})
                    if "facing" in props:
                        ns2 = try_set_prop(s, "facing", dn)
                        s = ns2
                    pool.append(s)
            idx = len(state_provs)
            state_provs.append((2, inner_id, dval, po))
            return idx
        if t in ("minecraft:rule_based", "minecraft:rule_based_state_provider"):
            fb = compile_state_prov(obj["fallback"]) if "fallback" in obj and obj["fallback"] is not None else -1
            rules = obj.get("rules", [])
            pairs = []
            for r in rules:
                pr = compile_pred(r.get("if_true", {}))
                th = compile_state_prov(r.get("then"))
                pairs.extend([pr, th])
            off = len(pool)
            pool.extend(pairs)
            idx = len(state_provs)
            state_provs.append((3, fb, off, len(rules)))
            return idx
        if t in ("minecraft:randomized_int_state_provider", "minecraft:randomized_int"):
            src = compile_state_prov(obj.get("source"))
            ip = compile_int_prov(obj.get("values", 0))
            prop = obj.get("property", "age")
            bases = sorted(set(collect_possible_states(src)))
            # Determine valid int range for property across base blocks
            vals = set()
            for bsid in bases:
                bnm = state_bname_by_id.get(bsid)
                if bnm and bnm in blocks_json:
                    for st in blocks_json[bnm]["states"]:
                        pv = st.get("properties", {}).get(prop)
                        if pv is not None and pv.lstrip("-").isdigit():
                            vals.add(int(pv))
            min_v = min(vals) if vals else 0
            max_v = max(vals) if vals else 0
            cnt_v = max_v - min_v + 1
            po = len(pool)
            pool.extend([min_v, cnt_v, len(bases)])
            for bsid in bases:
                pool.append(bsid)
                for vv in range(min_v, max_v + 1):
                    pool.append(try_set_prop(bsid, prop, str(vv)))
            idx = len(state_provs)
            state_provs.append((4, src, ip, po))
            return idx
        if t == "minecraft:random_block":
            bids = resolve_block_ids(obj.get("blocks", []))
            sids = [block_default_state[b] for b in bids]
            po = len(pool)
            pool.extend(sids)
            idx = len(state_provs)
            state_provs.append((5, po, len(sids), 0))
            return idx
        if t in ("minecraft:noise_provider", "minecraft:noise"):
            ni = add_noise(obj.get("seed", 0), obj.get("noise", {}))
            sc = f32_bits(obj.get("scale", 1.0))
            sids = [lookup_state_obj(s) for s in obj.get("states", [])]
            po = len(pool)
            pool.append(len(sids))
            pool.extend(sids)
            idx = len(state_provs)
            state_provs.append((6, ni, sc, po))
            return idx
        if t in ("minecraft:dual_noise_provider", "minecraft:dual_noise"):
            ni = add_noise(obj.get("seed", 0), obj.get("noise", {}))
            sni = add_noise(obj.get("seed", 0), obj.get("slow_noise", {}))
            vr = obj.get("variety", [1, 1])
            if isinstance(vr, dict):
                vmin, vmax = int(vr.get("min_inclusive", 1)), int(vr.get("max_inclusive", 1))
            elif isinstance(vr, list):
                vmin, vmax = int(vr[0]), int(vr[1])
            else:
                vmin = vmax = int(vr)
            sids = [lookup_state_obj(s) for s in obj.get("states", [])]
            po = len(pool)
            pool.extend([f32_bits(obj.get("scale", 1.0)), f32_bits(obj.get("slow_scale", 1.0)), vmin, vmax, len(sids)])
            pool.extend(sids)
            idx = len(state_provs)
            state_provs.append((7, ni, sni, po))
            return idx
        if t in ("minecraft:noise_threshold_provider", "minecraft:noise_threshold"):
            ni = add_noise(obj.get("seed", 0), obj.get("noise", {}))
            sc = f32_bits(obj.get("scale", 1.0))
            thresh = f32_bits(obj.get("threshold", 0.0))
            hch = f32_bits(obj.get("high_chance", 0.0))
            def_st = lookup_state_obj(obj.get("default_state", "minecraft:air"))
            low_s = [lookup_state_obj(s) for s in obj.get("low_states", [])]
            high_s = [lookup_state_obj(s) for s in obj.get("high_states", [])]
            po = len(pool)
            pool.extend([thresh, hch, def_st, len(low_s)])
            pool.extend(low_s)
            pool.append(len(high_s))
            pool.extend(high_s)
            idx = len(state_provs)
            state_provs.append((8, ni, sc, po))
            return idx
        raise ValueError(f"Unknown BlockStateProvider {t}: {obj}")

    def compile_mod(obj):
        t = norm_id(obj.get("type", ""))
        if t == "minecraft:biome":
            idx = len(mods); mods.append((0, 0, 0, 0, 0)); return idx
        if t == "minecraft:in_square":
            idx = len(mods); mods.append((1, 0, 0, 0, 0)); return idx
        if t == "minecraft:count":
            ip = compile_int_prov(obj.get("count", 1))
            idx = len(mods); mods.append((2, ip, 0, 0, 0)); return idx
        if t == "minecraft:rarity_filter":
            idx = len(mods); mods.append((3, int(obj.get("chance", 1)), 0, 0, 0)); return idx
        if t == "minecraft:height_range":
            hp = compile_height_prov(obj.get("height", {}))
            idx = len(mods); mods.append((4, hp, 0, 0, 0)); return idx
        if t == "minecraft:heightmap":
            hm = HM_MAP.get(obj.get("heightmap", "WORLD_SURFACE_WG"), 0)
            idx = len(mods); mods.append((5, hm, 0, 0, 0)); return idx
        if t == "minecraft:offset":
            xz = compile_int_prov(obj.get("xz_spread", 0))
            y = compile_int_prov(obj.get("y_spread", 0))
            dx = compile_int_prov(obj.get("x_spread", obj.get("xz_spread", 0))) if "x_spread" in obj else xz
            dz = compile_int_prov(obj.get("z_spread", obj.get("xz_spread", 0))) if "z_spread" in obj else xz
            idx = len(mods); mods.append((6, dx, y, dz, 0)); return idx
        if t == "minecraft:block_predicate_filter":
            pr = compile_pred(obj.get("predicate", {}))
            idx = len(mods); mods.append((7, pr, 0, 0, 0)); return idx
        if t == "minecraft:surface_water_depth_filter":
            idx = len(mods); mods.append((8, int(obj.get("max_water_depth", 0)), 0, 0, 0)); return idx
        if t == "minecraft:environment_scan":
            dy = 1 if obj.get("direction_of_search", "down") == "up" else -1
            tp = compile_pred(obj.get("target_condition", {}))
            ap = compile_pred(obj.get("allowed_search_condition", {"type": "minecraft:true"}))
            ms = int(obj.get("max_steps", 1))
            idx = len(mods); mods.append((9, dy, tp, ap, ms)); return idx
        if t == "minecraft:count_on_every_layer":
            ip = compile_int_prov(obj.get("count", 1))
            idx = len(mods); mods.append((10, ip, 0, 0, 0)); return idx
        if t == "minecraft:noise_based_count":
            ratio = int(obj.get("noise_to_count_ratio", 1))
            f_lo, f_hi = f64_words(obj.get("noise_factor", 1.0))
            o_lo, o_hi = f64_words(obj.get("noise_offset", 0.0))
            po = len(pool)
            pool.extend([ratio, f_lo, f_hi, o_lo, o_hi])
            idx = len(mods); mods.append((11, po, 0, 0, 0)); return idx
        if t == "minecraft:noise_threshold_count":
            l_lo, l_hi = f64_words(obj.get("noise_level", 0.0))
            below = int(obj.get("below_noise", 0))
            above = int(obj.get("above_noise", 0))
            po = len(pool)
            pool.extend([l_lo, l_hi, below, above])
            idx = len(mods); mods.append((12, po, 0, 0, 0)); return idx
        if t == "minecraft:surface_relative_threshold_filter":
            hm = HM_MAP.get(obj.get("heightmap", "OCEAN_FLOOR_WG"), 2)
            mn = int(obj.get("min_inclusive", -2147483648))
            mx = int(obj.get("max_inclusive", 2147483647))
            idx = len(mods); mods.append((13, hm, mn, mx, 0)); return idx
        if t == "minecraft:fixed_placement":
            pos_list = obj.get("positions", [])
            po = len(pool)
            for p in pos_list:
                pool.extend([int(p[0]), int(p[1]), int(p[2])])
            idx = len(mods); mods.append((14, po, len(pos_list), 0, 0)); return idx
        if t == "minecraft:random_chance":
            ch = f32_bits(obj.get("chance", 1.0))
            idx = len(mods); mods.append((15, ch, 0, 0, 0)); return idx
        if t == "minecraft:randomly_selected":
            ch_mods = [compile_mod(m) for m in obj.get("placement_modifiers", obj.get("modifiers", []))]
            po = len(pool)
            pool.extend(ch_mods)
            idx = len(mods); mods.append((16, po, len(ch_mods), 0, 0)); return idx
        if t == "minecraft:cuboid":
            w_ip = compile_int_prov(obj.get("width", obj.get("size", 1)))
            h_ip = compile_int_prov(obj.get("height", 1))
            inc_e = 1 if obj.get("include_edges", True) else 0
            inc_i = 1 if obj.get("include_interior", True) else 0
            idx = len(mods); mods.append((17, w_ip, h_ip, inc_e, inc_i)); return idx
        raise ValueError(f"Unknown PlacementModifier {t}: {obj}")

    def compile_tree_decorator(d):
        t = norm_id(d.get("type", ""))
        if t == "minecraft:place_on_ground":
            bsp = compile_state_prov(d.get("block_state_provider"))
            po = len(pool)
            pool.extend([1, int(d.get("tries", 128)), int(d.get("radius", 2)), int(d.get("height", 1)), bsp])
            return po
        if t == "minecraft:beehive":
            po = len(pool)
            pool.extend([2, f32_bits(d.get("probability", 0.0))])
            return po
        if t == "minecraft:attached_to_logs":
            bsp = compile_state_prov(d.get("block_provider"))
            dirs = [DIR6_MAP[x] for x in d.get("directions", ["up"])]
            po = len(pool)
            pool.extend([3, f32_bits(d.get("probability", 0.0)), bsp, len(dirs)])
            pool.extend(dirs)
            return po
        if t == "minecraft:shelf_mushroom":
            po = len(pool)
            pool.extend([4, f32_bits(d.get("probability", 0.0))])
            return po
        if t == "minecraft:trunk_vine":
            po = len(pool)
            pool.extend([5])
            return po
        if t == "minecraft:leave_vine":
            po = len(pool)
            pool.extend([6, f32_bits(d.get("probability", 0.0))])
            return po
        if t == "minecraft:alter_ground":
            bsp = compile_state_prov(d.get("provider"))
            po = len(pool)
            pool.extend([7, bsp])
            return po
        if t == "minecraft:cocoa":
            po = len(pool)
            pool.extend([8, f32_bits(d.get("probability", 0.0))])
            return po
        if t == "minecraft:attached_to_leaves":
            bsp = compile_state_prov(d.get("block_provider"))
            dirs = [DIR6_MAP[x] for x in d.get("directions", ["down"])]
            po = len(pool)
            pool.extend([
                9, f32_bits(d.get("probability", 0.0)),
                int(d.get("exclusion_radius_xz", 0)), int(d.get("exclusion_radius_y", 0)),
                bsp, int(d.get("required_empty_blocks", 1)), len(dirs),
            ])
            pool.extend(dirs)
            return po
        if t == "minecraft:pale_moss":
            po = len(pool)
            pool.extend([
                10,
                f32_bits(d.get("leaves_probability", 0.0)),
                f32_bits(d.get("trunk_probability", 0.0)),
                f32_bits(d.get("ground_probability", 0.0)),
            ])
            return po
        if t == "minecraft:creaking_heart":
            po = len(pool)
            pool.extend([11, f32_bits(d.get("probability", 0.0))])
            return po
        raise ValueError(f"Unknown TreeDecorator {t}: {d}")

    def compile_nbt_template_raw(loc, is_fossil=False):
        loc = norm_id(loc)
        nbt_path = "data/minecraft/structure/" + loc.removeprefix("minecraft:") + ".nbt"
        nbt = parse_nbt(zf.read(nbt_path))
        sz = nbt.get("size", [0, 0, 0])
        sx, sy, szz = int(sz[0]), int(sz[1]), int(sz[2])
        pal = nbt.get("palette") or (nbt.get("palettes", [[]])[0])
        pal_sids = [lookup_state_obj(e) for e in pal]
        blks = []
        for b in nbt.get("blocks", []):
            p = b["pos"]
            sid = pal_sids[int(b["state"])]
            bnm = state_bname_by_id.get(sid, "minecraft:air")
            if bnm == "minecraft:structure_void":
                continue
            if is_fossil:
                # 0=bone_x, 1=bone_y, 2=bone_z, 3=coal_ore, 4=deepslate_diamond_ore
                if bnm == "minecraft:bone_block":
                    ax = state_props_by_id.get(sid, {}).get("axis", "y")
                    code = 0 if ax == "x" else (2 if ax == "z" else 1)
                elif bnm == "minecraft:coal_ore":
                    code = 3
                elif bnm == "minecraft:deepslate_diamond_ore":
                    code = 4
                else:
                    continue
                blks.extend([int(p[0]), int(p[1]), int(p[2]), code])
            else:
                blks.extend([int(p[0]), int(p[1]), int(p[2]), sid])
        po = len(pool)
        pool.extend([sx, sy, szz, len(blks) // 4])
        pool.extend(blks)
        return po

    def compile_placed(obj):
        if isinstance(obj, str):
            nm = norm_id(obj)
            if nm in placed_id_by_name:
                return placed_id_by_name[nm]
            if nm not in named_placed:
                # fallback no-op placed feature
                pid = len(placed)
                placed_id_by_name[nm] = pid
                placed.append((0, 0, 0))
                return pid
            pid = len(placed)
            placed_id_by_name[nm] = pid
            placed.append((0, 0, 0))  # reserve slot
            d = named_placed[nm]
            fid = compile_feature(d.get("feature"))
            m_ids = [compile_mod(m) for m in d.get("placement", [])]
            moff = len(pool)
            pool.extend(m_ids)
            placed[pid] = (fid, moff, len(m_ids))
            return pid
        # inline placed feature dict
        fid = compile_feature(obj.get("feature"))
        m_ids = [compile_mod(m) for m in obj.get("placement", [])]
        moff = len(pool)
        pool.extend(m_ids)
        pid = len(placed)
        placed.append((fid, moff, len(m_ids)))
        return pid

    def compile_feature(obj):
        if isinstance(obj, str):
            nm = norm_id(obj)
            if nm in feat_id_by_name:
                return feat_id_by_name[nm]
            fid = len(features)
            feat_id_by_name[nm] = fid
            features.append((0, 0, 0))  # reserve
            d = named_features.get(nm, {"type": "minecraft:no_op"})
            kind, poff = encode_feature_body(d)
            features[fid] = (kind, poff, 0)
            return fid
        if isinstance(obj, dict):
            fid = len(features)
            features.append((0, 0, 0))
            kind, poff = encode_feature_body(obj)
            features[fid] = (kind, poff, 0)
            return fid
        fid = len(features)
        features.append((48, 0, 0))
        return fid

    def encode_feature_body(d):
        t = norm_id(d.get("type", "minecraft:no_op"))
        cfg = d.get("config", d) if isinstance(d.get("config"), dict) else d

        if t in ("minecraft:ore", "minecraft:scattered_ore"):
            kind = 1 if t == "minecraft:ore" else 2
            size = int(cfg.get("size", 1))
            disc = f32_bits(cfg.get("discard_chance_on_air_exposure", 0.0))
            targs = cfg.get("targets", [])
            pairs = []
            for tg in targs:
                rt = compile_rule_test(tg.get("target", {}))
                st = lookup_state_obj(tg.get("state", {}))
                pairs.extend([rt, st])
            po = len(pool)
            pool.extend([size, disc, len(targs)])
            pool.extend(pairs)
            return kind, po

        if t == "minecraft:disk":
            sp = compile_state_prov(cfg.get("state_provider"))
            tp = compile_pred(cfg.get("target", {}))
            rad = compile_int_prov(cfg.get("radius", 1))
            hh = int(cfg.get("half_height", 1))
            po = len(pool)
            pool.extend([sp, tp, rad, hh])
            return 3, po

        if t == "minecraft:underwater_magma":
            po = len(pool)
            pool.extend([
                int(cfg.get("floor_search_range", 5)),
                int(cfg.get("placement_radius_around_floor", 1)),
                f32_bits(cfg.get("placement_probability_per_valid_position", 0.5)),
            ])
            return 4, po

        if t == "minecraft:spring_feature":
            fl_st = lookup_state_obj(cfg.get("state", "minecraft:water"))
            req_b = 1 if cfg.get("requires_block_below", True) else 0
            tr = int(cfg.get("rock_count", 4))
            th = int(cfg.get("hole_count", 1))
            vbs = resolve_block_ids(cfg.get("valid_blocks", []))
            po = len(pool)
            pool.extend([fl_st, req_b, tr, th, len(vbs)])
            pool.extend(vbs)
            return 5, po

        if t == "minecraft:freeze_top_layer":
            return 6, 0

        if t == "minecraft:simple_block":
            sp = compile_state_prov(cfg.get("to_place"))
            st_tick = 1 if cfg.get("schedule_tick", False) else 0
            po = len(pool)
            pool.extend([sp, st_tick])
            return 7, po

        if t == "minecraft:sequence":
            ch = [compile_placed(x) for x in cfg.get("features", [])]
            po = len(pool)
            pool.append(len(ch))
            pool.extend(ch)
            return 8, po

        if t == "minecraft:random_selector":
            def_p = compile_placed(cfg.get("default"))
            flist = cfg.get("features", [])
            pairs = []
            for e in flist:
                pid = compile_placed(e.get("feature"))
                ch = f32_bits(e.get("chance", 0.0))
                pairs.extend([pid, ch])
            po = len(pool)
            pool.extend([def_p, len(flist)])
            pool.extend(pairs)
            return 9, po

        if t == "minecraft:weighted_random_selector":
            flist = cfg.get("features", [])
            pairs = []
            tot = 0
            for e in flist:
                w = int(e.get("weight", 1))
                pid = compile_placed(e.get("data", e.get("feature")))
                pairs.extend([w, pid])
                tot += w
            po = len(pool)
            pool.extend([tot, len(flist)])
            pool.extend(pairs)
            return 10, po

        if t == "minecraft:simple_random_selector":
            ch = [compile_placed(x) for x in cfg.get("features", [])]
            po = len(pool)
            pool.append(len(ch))
            pool.extend(ch)
            return 11, po

        if t == "minecraft:random_boolean_selector":
            p_true = compile_placed(cfg.get("feature_true"))
            p_false = compile_placed(cfg.get("feature_false"))
            po = len(pool)
            pool.extend([p_true, p_false])
            return 12, po

        if t == "minecraft:overlay":
            ch = [compile_placed(x) for x in cfg.get("features", [])]
            po = len(pool)
            pool.append(len(ch))
            pool.extend(ch)
            return 13, po

        if t == "minecraft:block_column":
            d_idx = DIR6_MAP.get(cfg.get("direction", "up"), 1)
            ap = compile_pred(cfg.get("allowed_placement", {"type": "minecraft:true"}))
            ptip = 1 if cfg.get("prioritize_tip", False) else 0
            layers = cfg.get("layers", [])
            pairs = []
            for ly in layers:
                hip = compile_int_prov(ly.get("height", 1))
                sp = compile_state_prov(ly.get("provider"))
                pairs.extend([hip, sp])
            po = len(pool)
            pool.extend([d_idx, ap, ptip, len(layers)])
            pool.extend(pairs)
            return 14, po

        if t in ("minecraft:vegetation_patch", "minecraft:waterlogged_vegetation_patch"):
            is_wl = 1 if t == "minecraft:waterlogged_vegetation_patch" else 0
            inw = 1 if cfg.get("surface", "floor") == "ceiling" else 0
            gsp = compile_state_prov(cfg.get("ground_state"))
            vpid = compile_placed(cfg.get("vegetation_feature"))
            dip = compile_int_prov(cfg.get("depth", 1))
            ebot = f32_bits(cfg.get("extra_bottom_block_chance", 0.0))
            vr = int(cfg.get("vertical_range", 5))
            vch = f32_bits(cfg.get("vegetation_chance", 0.0))
            xzr = compile_int_prov(cfg.get("xz_radius", 1))
            eedge = f32_bits(cfg.get("extra_edge_column_chance", 0.0))
            repls = resolve_block_ids(cfg.get("replaceable", []))
            po = len(pool)
            pool.extend([is_wl, inw, gsp, vpid, dip, ebot, vr, vch, xzr, eedge, len(repls)])
            pool.extend(repls)
            return 15, po

        if t == "minecraft:multiface_growth":
            blk = norm_id(cfg.get("block", "minecraft:glow_lichen"))
            mf_k = 0 if blk == "minecraft:glow_lichen" else (1 if blk == "minecraft:sculk_vein" else 2)
            sr = int(cfg.get("search_range", 10))
            cf = 1 if cfg.get("can_place_on_floor", False) else 0
            cc = 1 if cfg.get("can_place_on_ceiling", False) else 0
            cw = 1 if cfg.get("can_place_on_wall", False) else 0
            sch = f32_bits(cfg.get("chance_of_spreading", 0.5))
            cpo = resolve_block_ids(cfg.get("can_be_placed_on", []))
            po = len(pool)
            pool.extend([mf_k, sr, cf, cc, cw, sch, len(cpo)])
            pool.extend(cpo)
            return 16, po

        if t == "minecraft:vines":
            return 17, 0

        if t in ("minecraft:huge_red_mushroom", "minecraft:huge_brown_mushroom"):
            kind = 18 if t == "minecraft:huge_red_mushroom" else 19
            cap = compile_state_prov(cfg.get("cap_provider"))
            stem = compile_state_prov(cfg.get("stem_provider"))
            fr = int(cfg.get("foliage_radius", 2))
            con = compile_pred(cfg.get("can_place_on", {"type": "minecraft:matching_block_tag", "tag": "minecraft:supports_huge_mushroom"}))
            po = len(pool)
            pool.extend([cap, stem, fr, con])
            return kind, po

        if t == "minecraft:huge_fungus":
            vb = block_name_to_id.get(norm_id(cfg.get("valid_base_block", "minecraft:crimson_nylium") if isinstance(cfg.get("valid_base_block"), str) else cfg.get("valid_base_block", {}).get("Name", cfg.get("valid_base_block", {}).get("id", "minecraft:crimson_nylium"))), 0)
            stem = lookup_state_obj(cfg.get("stem_state", "minecraft:crimson_stem"))
            hat = lookup_state_obj(cfg.get("hat_state", "minecraft:nether_wart_block"))
            dec = lookup_state_obj(cfg.get("decor_state", "minecraft:shroomlight"))
            rpred = compile_pred(cfg.get("replaceable_blocks", {"type": "minecraft:true"}))
            pl = 1 if cfg.get("planted", False) else 0
            po = len(pool)
            pool.extend([vb, stem, hat, dec, rpred, pl])
            return 20, po

        if t == "minecraft:tree":
            tp_sp = compile_state_prov(cfg.get("trunk_provider"))
            fp_sp = compile_state_prov(cfg.get("foliage_provider"))
            bt_sp = compile_state_prov(cfg.get("below_trunk_provider", cfg.get("dirt_provider", "minecraft:dirt")))
            ign_v = 1 if cfg.get("ignore_vines", False) else 0

            # Trunk placer
            tp = cfg.get("trunk_placer", {})
            tpt = norm_id(tp.get("type", "minecraft:straight_trunk_placer"))
            bh = int(tp.get("base_height", 4))
            ha = int(tp.get("height_rand_a", 0))
            hb = int(tp.get("height_rand_b", 0))
            tp_extra = []
            if tpt == "minecraft:straight_trunk_placer":
                tp_k = 1
                tp_extra = [compile_int_prov(tp.get("trunk_width", 1))]
            elif tpt == "minecraft:dark_oak_trunk_placer":
                tp_k = 2
            elif tpt == "minecraft:fancy_trunk_placer":
                tp_k = 3
            elif tpt == "minecraft:forking_trunk_placer":
                tp_k = 4
            elif tpt == "minecraft:giant_trunk_placer":
                tp_k = 5
            elif tpt == "minecraft:mega_jungle_trunk_placer":
                tp_k = 6
            elif tpt == "minecraft:bending_trunk_placer":
                tp_k = 7
                tp_extra = [int(tp.get("min_height_for_leaves", 1)), compile_int_prov(tp.get("bend_length", 1))]
            elif tpt == "minecraft:cherry_trunk_placer":
                tp_k = 8
                bc = compile_int_prov(tp.get("branch_count", 1))
                bhl = compile_int_prov(tp.get("branch_horizontal_length", 2))
                bs = tp.get("branch_start_offset_from_top", {})
                bs_min = int(bs.get("min_inclusive", -4))
                bs_max = int(bs.get("max_inclusive", -3))
                be = compile_int_prov(tp.get("branch_end_offset_from_top", 0))
                tp_extra = [bc, bhl, bs_min, bs_max, be]
            elif tpt == "minecraft:upwards_branching_trunk_placer":
                tp_k = 9
                ebs = compile_int_prov(tp.get("extra_branch_steps", 1))
                pr = f32_bits(tp.get("place_branch_per_log_probability", 0.5))
                ebl = compile_int_prov(tp.get("extra_branch_length", 1))
                cgt = resolve_block_ids(tp.get("can_grow_through", []))
                tp_extra = [ebs, pr, ebl, len(cgt)] + cgt
            elif tpt == "minecraft:poplar_trunk_placer":
                tp_k = 10
                thab = compile_int_prov(tp.get("trunk_height_above_branches", 1))
                ba = compile_int_prov(tp.get("branch_amount", 1))
                tp_extra = [thab, ba]
            else:
                raise ValueError(f"Unknown trunk_placer {tpt}")
            tp_off = len(pool)
            pool.extend([tp_k, bh, ha, hb])
            pool.extend(tp_extra)

            # Foliage placer
            fp = cfg.get("foliage_placer", {})
            fpt = norm_id(fp.get("type", "minecraft:blob_foliage_placer"))
            fr_ip = compile_int_prov(fp.get("radius", 2))
            fo_ip = compile_int_prov(fp.get("offset", 0))
            fp_extra = []
            if fpt == "minecraft:blob_foliage_placer":
                fp_k = 1; fp_extra = [int(fp.get("height", 3))]
            elif fpt == "minecraft:dark_oak_foliage_placer":
                fp_k = 2
            elif fpt == "minecraft:fancy_foliage_placer":
                fp_k = 3; fp_extra = [int(fp.get("height", 4))]
            elif fpt == "minecraft:bush_foliage_placer":
                fp_k = 4; fp_extra = [int(fp.get("height", 2))]
            elif fpt == "minecraft:spruce_foliage_placer":
                fp_k = 5; fp_extra = [compile_int_prov(fp.get("trunk_height", 1))]
            elif fpt == "minecraft:pine_foliage_placer":
                fp_k = 6; fp_extra = [compile_int_prov(fp.get("height", 3))]
            elif fpt == "minecraft:acacia_foliage_placer":
                fp_k = 7
            elif fpt in ("minecraft:mega_jungle_foliage_placer", "minecraft:jungle_foliage_placer"):
                fp_k = 8; fp_extra = [int(fp.get("height", 2))]
            elif fpt == "minecraft:mega_pine_foliage_placer":
                fp_k = 9; fp_extra = [compile_int_prov(fp.get("crown_height", 3))]
            elif fpt == "minecraft:cherry_foliage_placer":
                fp_k = 10
                fp_extra = [
                    compile_int_prov(fp.get("height", 5)),
                    f32_bits(fp.get("wide_bottom_layer_hole_chance", 0.0)),
                    f32_bits(fp.get("corner_hole_chance", 0.0)),
                    f32_bits(fp.get("hanging_leaves_chance", 0.0)),
                    f32_bits(fp.get("hanging_leaves_extension_chance", 0.0)),
                ]
            elif fpt == "minecraft:random_spread_foliage_placer":
                fp_k = 11
                fp_extra = [compile_int_prov(fp.get("foliage_height", 2)), int(fp.get("leaf_placement_attempts", 50))]
            elif fpt == "minecraft:poplar_foliage_placer":
                fp_k = 12
                fp_extra = [
                    compile_int_prov(fp.get("height", 5)),
                    f32_bits(fp.get("side_hole_chance", 0.0)),
                ]
            else:
                raise ValueError(f"Unknown foliage_placer {fpt}")
            fp_off = len(pool)
            pool.extend([fp_k, fr_ip, fo_ip])
            pool.extend(fp_extra)

            # Min size
            ms = cfg.get("minimum_size", {})
            mst = norm_id(ms.get("type", "minecraft:two_layers_feature_size"))
            mc = int(ms.get("min_clipped_height", -1)) if ms.get("min_clipped_height") is not None else -1
            ms_off = len(pool)
            if mst == "minecraft:two_layers_feature_size":
                pool.extend([1, mc, int(ms.get("limit", 1)), int(ms.get("lower_size", 0)), int(ms.get("upper_size", 1))])
            else:
                pool.extend([2, mc, int(ms.get("limit", 1)), int(ms.get("upper_limit", 1)),
                             int(ms.get("lower_size", 0)), int(ms.get("middle_size", 1)), int(ms.get("upper_size", 1))])

            # Root placer (optional)
            rp = cfg.get("root_placer")
            rp_off = -1
            if isinstance(rp, dict):
                to_ip = compile_int_prov(rp.get("trunk_offset_y", 0))
                rsp = compile_state_prov(rp.get("root_provider"))
                ar = rp.get("above_root_placement")
                has_ab = 1 if isinstance(ar, dict) else 0
                ab_sp = compile_state_prov(ar.get("above_root_provider")) if has_ab else -1
                ab_ch = f32_bits(ar.get("above_root_placement_chance", 0.0)) if has_ab else 0
                mr = rp.get("mangrove_root_placement", {})
                mud_sp = compile_state_prov(mr.get("muddy_roots_provider", "minecraft:muddy_mangrove_roots"))
                max_w = int(mr.get("max_root_width", 8))
                max_l = int(mr.get("max_root_length", 15))
                skew = f32_bits(mr.get("random_skew_chance", 0.2))
                cgt = resolve_block_ids(mr.get("can_grow_through", []))
                mri = resolve_block_ids(mr.get("muddy_roots_in", []))
                rp_off = len(pool)
                pool.extend([1, to_ip, rsp, has_ab, ab_sp, ab_ch, mud_sp, max_w, max_l, skew, len(cgt)])
                pool.extend(cgt)
                pool.append(len(mri))
                pool.extend(mri)

            dec_offs = [compile_tree_decorator(dec) for dec in cfg.get("decorators", [])]
            po = len(pool)
            pool.extend([tp_sp, tp_off, fp_sp, fp_off, ms_off, bt_sp, ign_v, rp_off, len(dec_offs)])
            pool.extend(dec_offs)
            return 21, po

        if t == "minecraft:fallen_tree":
            tp_sp = compile_state_prov(cfg.get("trunk_provider"))
            ll = compile_int_prov(cfg.get("log_length", 5))
            sdecs = [compile_tree_decorator(dec) for dec in cfg.get("stump_decorators", [])]
            ldecs = [compile_tree_decorator(dec) for dec in cfg.get("log_decorators", [])]
            po = len(pool)
            pool.extend([tp_sp, ll, len(sdecs), len(ldecs)])
            pool.extend(sdecs)
            pool.extend(ldecs)
            return 22, po

        if t == "minecraft:block_blob":
            st = lookup_state_obj(cfg.get("state", "minecraft:mossy_cobblestone"))
            pr = compile_pred(cfg.get("can_place_on", {"type": "minecraft:matching_block_tag", "tag": "minecraft:dirt"}))
            po = len(pool)
            pool.extend([st, pr])
            return 23, po

        if t == "minecraft:block_pile":
            sp = compile_state_prov(cfg.get("state_provider"))
            po = len(pool)
            pool.append(sp)
            return 24, po

        if t == "minecraft:bamboo":
            po = len(pool)
            pool.append(f32_bits(cfg.get("probability", 0.0)))
            return 25, po

        if t == "minecraft:blue_ice":
            return 26, 0

        if t == "minecraft:delta_feature":
            cont = lookup_state_obj(cfg.get("contents", "minecraft:lava"))
            rim = lookup_state_obj(cfg.get("rim", "minecraft:magma_block"))
            sz = compile_int_prov(cfg.get("size", 3))
            rsz = compile_int_prov(cfg.get("rim_size", 1))
            po = len(pool)
            pool.extend([cont, rim, sz, rsz])
            return 27, po

        if t == "minecraft:netherrack_replace_blobs":
            tgt = block_name_to_id.get(norm_id(cfg.get("target") if isinstance(cfg.get("target"), str) else cfg.get("target", {}).get("Name", cfg.get("target", {}).get("id", "minecraft:netherrack"))), 0)
            repl = lookup_state_obj(cfg.get("state", "minecraft:magma_block"))
            rad = compile_int_prov(cfg.get("radius", 3))
            po = len(pool)
            pool.extend([tgt, repl, rad])
            return 28, po

        if t == "minecraft:random_neighbor_spread":
            sp = compile_state_prov(cfg.get("block"))
            cr = compile_pred(cfg.get("can_replace", {"type": "minecraft:matching_block_tag", "tag": "minecraft:air"}))
            att = compile_int_prov(cfg.get("attempts", 1))
            xz = compile_int_prov(cfg.get("xz_offset", 0))
            yo = compile_int_prov(cfg.get("y_offset", 0))
            nbs = resolve_block_ids(cfg.get("accepted_neighbors", []))
            po = len(pool)
            pool.extend([sp, cr, att, xz, yo, len(nbs)])
            pool.extend(nbs)
            return 29, po

        if t == "minecraft:root_system":
            tpf = compile_placed(cfg.get("feature"))
            rr_list = resolve_block_ids(cfg.get("root_replaceable", []))
            po = len(pool)
            pool.extend([
                tpf,
                int(cfg.get("required_vertical_space_for_tree", 3)),
                int(cfg.get("level_test_distance", 0)),
                int(cfg.get("max_level_deviation", 0)),
                int(cfg.get("root_radius", 3)),
                compile_state_prov(cfg.get("root_state_provider")),
                int(cfg.get("root_placement_attempts", 20)),
                int(cfg.get("root_column_max_height", 100)),
                int(cfg.get("hanging_root_radius", 3)),
                int(cfg.get("hanging_roots_vertical_span", 2)),
                compile_state_prov(cfg.get("hanging_root_state_provider")),
                int(cfg.get("hanging_root_placement_attempts", 20)),
                int(cfg.get("allowed_vertical_water_for_tree", 0)),
                compile_pred(cfg.get("allowed_tree_position", {"type": "minecraft:true"})),
                len(rr_list),
            ])
            pool.extend(rr_list)
            return 30, po

        if t == "minecraft:spike":
            st = lookup_state_obj(cfg.get("state", "minecraft:packed_ice"))
            con = compile_pred(cfg.get("can_place_on", {}))
            cr = compile_pred(cfg.get("can_replace", {}))
            po = len(pool)
            pool.extend([st, con, cr])
            return 31, po

        if t == "minecraft:crevasse":
            carve = compile_int_prov(cfg.get("carve_depth", 8))
            fill = compile_int_prov(cfg.get("fill_depth", 4))
            ssp = compile_state_prov(cfg.get("surface_block", "minecraft:ice"))
            fsp = compile_state_prov(cfg.get("fill_block", "minecraft:water"))
            cpred = compile_pred(cfg.get("carvable_blocks", {}))
            bpred = compile_pred(cfg.get("acceptable_barrier", {}))
            po = len(pool)
            pool.extend([
                int(cfg.get("max_width", 4)),
                int(cfg.get("max_length", 32)),
                int(cfg.get("min_flat_perimeter", 3)),
                int(cfg.get("cursor_surface_search_range", 8)),
                int(cfg.get("column_surface_search_range", 8)),
                f32_bits(cfg.get("twist", 0.3)),
                f32_bits(cfg.get("taper_factor", 0.4)),
                f32_bits(cfg.get("turn_factor", 0.25)),
                carve, fill, ssp, fsp, cpred, bpred,
            ])
            return 32, po

        if t == "minecraft:lake":
            fl = compile_state_prov(cfg.get("fluid"))
            bar = compile_state_prov(cfg.get("barrier"))
            cpl = compile_pred(cfg.get("can_place", {"type": "minecraft:true"}))
            cair = compile_pred(cfg.get("can_replace_with_air", {"type": "minecraft:true"}))
            cbar = compile_pred(cfg.get("can_replace_with_barrier", {"type": "minecraft:true"}))
            po = len(pool)
            pool.extend([fl, bar, cpl, cair, cbar])
            return 33, po

        if t == "minecraft:iceberg":
            st = lookup_state_obj(cfg.get("state", "minecraft:packed_ice"))
            po = len(pool)
            pool.append(st)
            return 34, po

        if t == "minecraft:geode":
            blks = cfg.get("blocks", {})
            lays = cfg.get("layers", {})
            crk = cfg.get("crack", {})
            fill_sp = compile_state_prov(blks.get("filling_provider"))
            inn_sp = compile_state_prov(blks.get("inner_layer_provider"))
            alt_sp = compile_state_prov(blks.get("alternate_inner_layer_provider"))
            mid_sp = compile_state_prov(blks.get("middle_layer_provider"))
            out_sp = compile_state_prov(blks.get("outer_layer_provider"))
            cr_tag = get_tag_id(blks.get("cannot_replace", "minecraft:features_cannot_replace"))
            inv_tag = get_tag_id(blks.get("invalid_blocks", "minecraft:geode_invalid_blocks"))
            owd = compile_int_prov(cfg.get("outer_wall_distance", 4))
            dpts = compile_int_prov(cfg.get("distribution_points", 3))
            poff_ip = compile_int_prov(cfg.get("point_offset", 1))
            bud_map = {
                "minecraft:small_amethyst_bud": 0,
                "minecraft:medium_amethyst_bud": 1,
                "minecraft:large_amethyst_bud": 2,
                "minecraft:amethyst_cluster": 3,
            }
            in_pl = []
            for e in blks.get("inner_placements", []):
                bnm = norm_id(e if isinstance(e, str) else (e.get("Name") or e.get("id") or ""))
                in_pl.append(bud_map.get(bnm, 0))
            po = len(pool)
            pool.extend([fill_sp, inn_sp, alt_sp, mid_sp, out_sp, cr_tag, inv_tag])
            pool.extend(f64_words(lays.get("filling", 1.7)))
            pool.extend(f64_words(lays.get("inner_layer", 2.2)))
            pool.extend(f64_words(lays.get("middle_layer", 3.2)))
            pool.extend(f64_words(lays.get("outer_layer", 4.2)))
            pool.extend(f64_words(crk.get("generate_crack_chance", 1.0)))
            pool.extend(f64_words(crk.get("base_crack_size", 2.0)))
            pool.append(int(crk.get("crack_point_offset", 2)))
            pool.extend(f64_words(cfg.get("use_potential_placements_chance", 0.35)))
            pool.extend(f64_words(cfg.get("use_alternate_layer0_chance", 0.0)))
            pool.append(1 if cfg.get("placements_require_layer0_alternate", True) else 0)
            pool.extend([
                owd, 6, dpts, poff_ip,
                int(cfg.get("min_gen_offset", -16)),
                int(cfg.get("max_gen_offset", 16)),
            ])
            pool.extend(f64_words(cfg.get("noise_multiplier", 0.05)))
            pool.append(int(cfg.get("invalid_blocks_threshold", 1)))
            pool.append(len(in_pl))
            pool.extend(in_pl)
            return 35, po

        if t == "minecraft:speleothem_cluster":
            bb = norm_id(cfg.get("base_block", "minecraft:dripstone_block"))
            pb = norm_id(cfg.get("pointed_block", "minecraft:pointed_dripstone"))
            sp_k = 0 if pb == "minecraft:pointed_dripstone" else (1 if pb == "minecraft:icicle" else 2)
            hip = compile_int_prov(cfg.get("height", 4))
            rip = compile_int_prov(cfg.get("radius", 4))
            tip = compile_int_prov(cfg.get("speleothem_layer_thickness", cfg.get("dripstone_block_layer_thickness", 2)))
            dfp = compile_float_prov(cfg.get("density", 0.5))
            wfp = compile_float_prov(cfg.get("wetness", 0.5))
            pmode_s = cfg.get("pool_mode", "water")
            pmode = 0 if pmode_s == "water" else (1 if pmode_s == "lava" else 2)
            repls = resolve_block_ids(cfg.get("replaceable_blocks", []))
            po = len(pool)
            pool.extend([
                lookup_state(bb), block_name_to_id.get(bb, 0), sp_k, block_name_to_id.get(pb, 0),
                int(cfg.get("floor_to_ceiling_search_range", 12)),
                hip, rip,
                int(cfg.get("max_stalagmite_stalactite_height_diff", 1)),
                int(cfg.get("height_deviation", 3)),
                tip, dfp, wfp,
                f32_bits(cfg.get("chance_of_speleothem_at_max_distance_from_center", 0.1)),
                int(cfg.get("max_distance_from_edge_affecting_chance_of_speleothem", 3)),
                int(cfg.get("max_distance_from_center_affecting_height_bias", 8)),
                pmode,
                1 if cfg.get("set_attached", False) else 0,
                1 if cfg.get("allow_underwater", False) else 0,
                len(repls),
            ])
            pool.extend(repls)
            return 36, po

        if t == "minecraft:large_speleothem":
            bb = norm_id(cfg.get("base_block", "minecraft:dripstone_block"))
            cr = cfg.get("column_radius", {})
            cr_min = int(cr.get("min_inclusive", 3)) if isinstance(cr, dict) else int(cr)
            cr_max = int(cr.get("max_inclusive", 16)) if isinstance(cr, dict) else int(cr)
            hs = compile_float_prov(cfg.get("height_scale", 1.0))
            tite = compile_float_prov(cfg.get("stalactite_bluntness", 0.5))
            mite = compile_float_prov(cfg.get("stalagmite_bluntness", 0.5))
            wind = compile_float_prov(cfg.get("wind_speed", 0.1))
            repls = resolve_block_ids(cfg.get("replaceable_blocks", []))
            po = len(pool)
            pool.extend([
                lookup_state(bb), block_name_to_id.get(bb, 0),
                int(cfg.get("floor_to_ceiling_search_range", 30)),
                cr_min, cr_max, hs,
                f32_bits(cfg.get("max_column_radius_to_cave_height_ratio", 0.33)),
                tite, mite, wind,
                int(cfg.get("min_radius_for_wind", 4)),
                f32_bits(cfg.get("min_bluntness_for_wind", 0.6)),
                len(repls),
            ])
            pool.extend(repls)
            return 37, po

        if t == "minecraft:monster_room":
            return 38, 0

        if t == "minecraft:fossil":
            ovp = norm_id(cfg.get("overlay_processors", ""))
            ov_k = 1 if "diamond" in ovp else 0
            fsts = cfg.get("fossil_structures", [])
            osts = cfg.get("overlay_structures", [])
            boffs = [compile_nbt_template_raw(loc, is_fossil=True) for loc in fsts]
            ooffs = [compile_nbt_template_raw(loc, is_fossil=True) for loc in osts]
            po = len(pool)
            pool.extend([int(cfg.get("max_empty_corners_allowed", 4)), ov_k, len(boffs)])
            pool.extend(boffs)
            pool.extend(ooffs)
            return 39, po

        if t == "minecraft:chorus_plant":
            return 40, 0

        if t == "minecraft:end_spike":
            sps = cfg.get("spikes", [])
            po = len(pool)
            pool.append(len(sps))
            for s in sps:
                pool.extend([
                    int(s.get("centerX", 0)), int(s.get("centerZ", 0)),
                    int(s.get("radius", 3)), int(s.get("height", 76)),
                    1 if s.get("guarded", False) else 0,
                ])
            return 41, po

        if t == "minecraft:end_island":
            return 42, 0
        if t == "minecraft:end_gateway":
            return 43, 0
        if t == "minecraft:end_podium":
            po = len(pool)
            pool.append(1 if cfg.get("active", False) else 0)
            return 44, po
        if t == "minecraft:end_platform":
            return 45, 0
        if t == "minecraft:void_start_platform":
            return 46, 0
        if t == "minecraft:bonus_chest":
            return 47, 0
        if t == "minecraft:no_op":
            return 48, 0

        if t == "minecraft:coral_claw":
            pf = compile_placed(cfg.get("feature"))
            po = len(pool); pool.append(pf)
            return 49, po

        if t == "minecraft:coral_tree":
            pf = compile_placed(cfg.get("feature"))
            po = len(pool); pool.append(pf)
            return 50, po

        if t == "minecraft:projected_random_patchy_square":
            sp = compile_state_prov(cfg.get("block"))
            pp = compile_pred(cfg.get("project_through", {}))
            sz = compile_int_prov(cfg.get("size", 3))
            mp = int(cfg.get("max_projection_height", 3))
            po = len(pool)
            pool.extend([sp, pp, sz, mp])
            return 51, po

        if t == "minecraft:single_block_pillar":
            sp = compile_state_prov(cfg.get("block"))
            cr = compile_pred(cfg.get("can_replace", {}))
            di = DIR6_MAP.get(cfg.get("direction", "up"), 1)
            ch = f32_bits(cfg.get("chance_to_continue", cfg.get("continue_chance", 0.5)))
            cpf = compile_placed(cfg["cap_feature"]) if "cap_feature" in cfg and cfg["cap_feature"] is not None else -1
            po = len(pool)
            pool.extend([sp, cr, di, ch, cpf])
            return 52, po

        if t == "minecraft:stepped_column_cluster":
            sp = compile_state_prov(cfg.get("block"))
            cp = compile_pred(cfg.get("continue_while", {"type": "minecraft:true"}))
            cr = compile_pred(cfg.get("can_replace", {}))
            clus = compile_int_prov(cfg.get("cluster_size", 1))
            cnt = compile_int_prov(cfg.get("columns_per_cluster", 1))
            colr = compile_int_prov(cfg.get("column_radius", 1))
            hip = compile_int_prov(cfg.get("column_height", cfg.get("height", 1)))
            cpo = resolve_block_ids(cfg.get("cannot_place_on", []))
            po = len(pool)
            pool.extend([sp, cp, cr, clus, cnt, colr, hip, len(cpo)])
            pool.extend(cpo)
            return 53, po

        if t == "minecraft:speleothem":
            bb = norm_id(cfg.get("base_block", "minecraft:dripstone_block"))
            pb = norm_id(cfg.get("pointed_block", "minecraft:pointed_dripstone"))
            sp_k = 0 if pb == "minecraft:pointed_dripstone" else (1 if pb == "minecraft:icicle" else 2)
            repls = resolve_block_ids(cfg.get("replaceable_blocks", []))
            po = len(pool)
            pool.extend([
                lookup_state(bb), block_name_to_id.get(bb, 0), sp_k,
                f32_bits(cfg.get("chance_of_taller_dripstone", cfg.get("chance_of_taller_speleothem", 0.2))),
                f32_bits(cfg.get("chance_of_directional_spread", 0.7)),
                f32_bits(cfg.get("chance_of_spread_radius2", 0.5)),
                f32_bits(cfg.get("chance_of_spread_radius3", 0.5)),
                len(repls),
            ])
            pool.extend(repls)
            return 54, po

        if t == "minecraft:sculk_patch":
            po = len(pool)
            pool.extend([
                int(cfg.get("charge_count", 10)),
                int(cfg.get("amount_per_charge", 32)),
                int(cfg.get("spread_attempts", 64)),
                int(cfg.get("growth_rounds", 0)),
                int(cfg.get("spread_rounds", 1)),
            ])
            return 55, po

        if t == "minecraft:template":
            rot_map = {"none": 0, "clockwise_90": 1, "clockwise_180": 2, "counterclockwise_90": 3}
            tmps = cfg.get("templates", [])
            has_susp = 1 if cfg.get("has_suspicious_sand", False) else 0
            entries = []
            tot_w = 0
            for ent in tmps:
                w = int(ent.get("weight", 1))
                tot_w += w
                dat = ent.get("data", ent)
                loc = dat.get("id", dat) if isinstance(dat, dict) else dat
                toff = compile_nbt_template_raw(loc, is_fossil=False)
                rots = [rot_map.get(r, 0) for r in (dat.get("rotations", []) if isinstance(dat, dict) else [])]
                entries.append((w, toff, rots))
            po = len(pool)
            pool.extend([has_susp, tot_w, len(entries)])
            for w, toff, rots in entries:
                pool.extend([w, toff, len(rots)])
                pool.extend(rots)
            return 56, po

        raise ValueError(f"Unknown feature type {t}: {d}")

    # Compile all named placed_features in sorted order so IDs are deterministic (matches struct_data.py!)
    for nm in sorted(named_placed.keys()):
        compile_placed(nm)

    # Also ensure pale_moss_patch feature is compiled and stored at pool[59]
    if "minecraft:pale_moss_patch" in named_features:
        pool[59] = compile_feature("minecraft:pale_moss_patch")
    else:
        pool[59] = 0

    # Per-biome step lists (68 biomes x 11 steps)
    biome_step_off = []
    biome_step_cnt = []
    biome_step_lists = []
    for bi, bj in enumerate(biome_jsons):
        fsteps = bj.get("features", [])
        b_steps = []
        for s in range(11):
            lst = fsteps[s] if s < len(fsteps) else []
            pids = [compile_placed(norm_id(x)) for x in lst]
            off = len(pool)
            pool.extend(pids)
            biome_step_off.append(off)
            biome_step_cnt.append(len(pids))
            b_steps.append(pids)
        biome_step_lists.append(b_steps)

    # Dimension biomes -> topological FeatureSorter per step (3 dims x 11 steps = 33)
    nether_set = {
        "minecraft:nether_wastes", "minecraft:soul_sand_valley",
        "minecraft:crimson_forest", "minecraft:warped_forest", "minecraft:basalt_deltas",
    }
    end_set = {
        "minecraft:the_end", "minecraft:small_end_islands",
        "minecraft:end_midlands", "minecraft:end_highlands", "minecraft:end_barrens",
    }
    dim_biomes = [
        [i for i, nm in enumerate(biome_names) if nm not in nether_set and nm not in end_set and nm != "minecraft:the_void"],
        [i for i, nm in enumerate(biome_names) if nm in nether_set],
        [i for i, nm in enumerate(biome_names) if nm in end_set],
    ]

    def topo_sort_step(b_indices, step):
        # Collect directed edges from each biome's ordered list in this step
        nodes = []
        node_set = set()
        edges = defaultdict(set)
        indeg = defaultdict(int)
        for bi in b_indices:
            seq = biome_step_lists[bi][step]
            for pid in seq:
                if pid not in node_set:
                    node_set.add(pid)
                    nodes.append(pid)
            for a, b in zip(seq, seq[1:]):
                if a != b and b not in edges[a]:
                    edges[a].add(b)
                    indeg[b] += 1
        # Deterministic Kahn topological sort preserving first-seen order
        order_idx = {pid: i for i, pid in enumerate(nodes)}
        ready = sorted([pid for pid in nodes if indeg[pid] == 0], key=lambda x: order_idx[x])
        res = []
        while ready:
            u = ready.pop(0)
            res.append(u)
            for v in sorted(edges[u], key=lambda x: order_idx[x]):
                indeg[v] -= 1
                if indeg[v] == 0:
                    ready.append(v)
                    ready.sort(key=lambda x: order_idx[x])
        if len(res) < len(nodes):
            # Fallback for any cycle
            seen = set(res)
            for pid in nodes:
                if pid not in seen:
                    res.append(pid)
        return res

    dim_step_off = []
    dim_step_cnt = []
    java_dim_steps = facts.get("dim_step_features")
    for dim in range(3):
        for s in range(11):
            if java_dim_steps is not None:
                seq = [compile_placed(norm_id(x)) for x in java_dim_steps[dim][s] if x]
            else:
                seq = topo_sort_step(dim_biomes[dim], s)
            off = len(pool)
            pool.extend(seq)
            dim_step_off.append(off)
            dim_step_cnt.append(len(seq))

    # Build tag_bits after all tags are registered
    num_tags = len(tag_names_sorted)
    tag_bits = [0] * (num_tags * tag_words)
    for tid, tnm in enumerate(tag_names_sorted):
        for bnm in all_block_tags.get(tnm, set()):
            bid = block_name_to_id.get(bnm)
            if bid is not None:
                tag_bits[tid * tag_words + (bid >> 6)] |= (1 << (bid & 63))

    # Write binary v4
    buf = bytearray()
    buf += struct.pack(
        "<18I",
        MAGIC, VERSION,
        num_states, num_blocks, num_tags, tag_words, num_biomes,
        len(placed), len(features), len(int_provs), len(float_provs),
        len(height_provs), len(preds), len(rule_tests), len(state_provs),
        len(mods), len(pool), len(noise_raw),
    )
    buf += struct.pack(f"<{num_states}I", *state_flags)
    buf += struct.pack(f"<{num_states}I", *state_extra)
    buf += struct.pack(f"<{num_states}H", *state_block_id)
    buf += struct.pack(f"<{num_states}H", *state_snowy_true)
    buf += struct.pack(f"<{num_states}H", *state_axis_x)
    buf += struct.pack(f"<{num_states}H", *state_axis_z)
    buf += struct.pack(f"<{num_states}H", *state_wl_true)
    buf += struct.pack(f"<{num_states}H", *state_wl_false)
    buf += struct.pack(f"<{num_states}H", *state_upper_half)
    buf += struct.pack(f"<{num_states}H", *state_leaves_base)
    buf += bytes(state_leaves_dist)
    buf += struct.pack(f"<{num_states}b", *state_leaves_step)
    buf += bytes(state_mf_mask)
    buf += bytes(state_mc_code)

    for tbl in (
        mf_table, vine_face_states, mush_table, shelf_table, weeping_table,
        cocoa_table, mossy_carpet_table, speleothem_table, amethyst_table,
        chorus_plant_table, iron_bars_table, wall_torch_table, chest_table,
    ):
        buf += struct.pack(f"<{len(tbl)}H", *tbl)
    buf += bytes(biome_has_precip)
    buf += struct.pack(f"<{num_blocks}H", *block_default_state)
    buf += struct.pack(f"<{len(tag_bits)}Q", *tag_bits)

    for i in range(33):
        buf += struct.pack("<2i", dim_step_off[i], dim_step_cnt[i])
    for i in range(num_biomes * 11):
        buf += struct.pack("<2i", biome_step_off[i], biome_step_cnt[i])

    for rec in placed:
        buf += struct.pack("<3i", *rec)
    for rec in features:
        buf += struct.pack("<3i", *rec)
    for rec in int_provs:
        buf += struct.pack("<4i", *rec)
    for rec in float_provs:
        buf += struct.pack("<5i", *rec)
    for rec in height_provs:
        buf += struct.pack("<6i", *rec)
    for rec in preds:
        buf += struct.pack("<5i", *rec)
    for rec in rule_tests:
        buf += struct.pack("<4i", *rec)
    for rec in state_provs:
        buf += struct.pack("<4i", *rec)
    for rec in mods:
        buf += struct.pack("<5i", *rec)
    for rec in noise_raw:
        buf += struct.pack("<8i", *rec)
    buf += struct.pack(f"<{len(pool)}i", *pool)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "wb") as f:
        f.write(buf)
    print(
        f"Wrote {OUT_PATH} ({len(buf)} B: placed={len(placed)}, feats={len(features)}, "
        f"ip={len(int_provs)}, fp={len(float_provs)}, hp={len(height_provs)}, "
        f"preds={len(preds)}, rt={len(rule_tests)}, sp={len(state_provs)}, "
        f"mods={len(mods)}, pool={len(pool)}, noises={len(noise_raw)})"
    )


if __name__ == "__main__":
    main()
