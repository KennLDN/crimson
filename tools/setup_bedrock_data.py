#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""
Clean-room build-time Bedrock 26.50/26.52 (Protocol 2193) mapping compiler for Crimson.
Reads local Java 26.4.1 generated reports (ref/generated/reports/) and an external Bedrock
26.50 runtime data bundle (--bundle <jar> or --download) to produce gitignored data/bedrock/.
Zero third-party or Mojang assets are ever committed to git.
"""
import argparse
import gzip
import json
import os
import struct
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BUNDLE_URL = (
    "https://download.geysermc.org/v2/projects/geyser/versions/2.12.0/builds/1269/downloads/spigot"
)

# Canonical Java -> Bedrock entity identifier overrides where names diverge
ENTITY_ID_MAP = {
    "minecraft:villager": "minecraft:villager_v2",
    "minecraft:zombie_villager": "minecraft:zombie_villager_v2",
    "minecraft:snow_golem": "minecraft:snow_golem",
    "minecraft:iron_golem": "minecraft:iron_golem",
    "minecraft:ender_dragon": "minecraft:ender_dragon",
    "minecraft:experience_orb": "minecraft:xp_orb",
    "minecraft:experience_bottle": "minecraft:xp_bottle",
    "minecraft:item": "minecraft:item",
    "minecraft:falling_block": "minecraft:falling_block",
    "minecraft:tnt": "minecraft:tnt",
    "minecraft:tnt_minecart": "minecraft:tnt_minecart",
    "minecraft:chest_minecart": "minecraft:chest_minecart",
    "minecraft:hopper_minecart": "minecraft:hopper_minecart",
    "minecraft:command_block_minecart": "minecraft:command_block_minecart",
    "minecraft:furnace_minecart": "minecraft:minecart",
    "minecraft:spawner_minecart": "minecraft:minecart",
    "minecraft:oak_boat": "minecraft:boat",
    "minecraft:spruce_boat": "minecraft:boat",
    "minecraft:birch_boat": "minecraft:boat",
    "minecraft:jungle_boat": "minecraft:boat",
    "minecraft:acacia_boat": "minecraft:boat",
    "minecraft:dark_oak_boat": "minecraft:boat",
    "minecraft:mangrove_boat": "minecraft:boat",
    "minecraft:cherry_boat": "minecraft:boat",
    "minecraft:pale_oak_boat": "minecraft:boat",
    "minecraft:bamboo_raft": "minecraft:boat",
    "minecraft:oak_chest_boat": "minecraft:chest_boat",
    "minecraft:spruce_chest_boat": "minecraft:chest_boat",
    "minecraft:birch_chest_boat": "minecraft:chest_boat",
    "minecraft:jungle_chest_boat": "minecraft:chest_boat",
    "minecraft:acacia_chest_boat": "minecraft:chest_boat",
    "minecraft:dark_oak_chest_boat": "minecraft:chest_boat",
    "minecraft:mangrove_chest_boat": "minecraft:chest_boat",
    "minecraft:cherry_chest_boat": "minecraft:chest_boat",
    "minecraft:pale_oak_chest_boat": "minecraft:chest_boat",
    "minecraft:bamboo_chest_raft": "minecraft:chest_boat",
    "minecraft:firework_rocket": "minecraft:fireworks_rocket",
    "minecraft:fishing_bobber": "minecraft:fishing_hook",
    "minecraft:lightning_bolt": "minecraft:lightning_bolt",
    "minecraft:leash_knot": "minecraft:leash_knot",
    "minecraft:end_crystal": "minecraft:ender_crystal",
    "minecraft:eye_of_ender": "minecraft:eye_of_ender_signal",
    "minecraft:potion": "minecraft:splash_potion",
    "minecraft:splash_potion": "minecraft:splash_potion",
    "minecraft:lingering_potion": "minecraft:lingering_potion",
    "minecraft:spectral_arrow": "minecraft:arrow",
    "minecraft:trident": "minecraft:thrown_trident",
    "minecraft:evoker": "minecraft:evocation_illager",
    "minecraft:evoker_fangs": "minecraft:evocation_fang",
    "minecraft:vindicator": "minecraft:vindicator",
    "minecraft:pillager": "minecraft:pillager",
    "minecraft:illusioner": "minecraft:evocation_illager",
    "minecraft:mooshroom": "minecraft:mooshroom",
    "minecraft:zombified_piglin": "minecraft:zombie_pigman",
    "minecraft:trader_llama": "minecraft:llama",
    "minecraft:glow_item_frame": "minecraft:item",
    "minecraft:item_frame": "minecraft:item",
    "minecraft:wind_charge": "minecraft:wind_charge_projectile",
    "minecraft:breeze_wind_charge": "minecraft:breeze_wind_charge_projectile",
    "minecraft:bogged": "minecraft:bogged",
    "minecraft:breeze": "minecraft:breeze",
    "minecraft:creaking": "minecraft:creaking",
    "minecraft:happy_ghast": "minecraft:happy_ghast",
}

BLOCK_ENTITY_PREFIXES = (
    "chest", "trapped_chest", "ender_chest", "barrel", "shulker_box",
    "furnace", "blast_furnace", "smoker", "sign", "hanging_sign",
    "banner", "beacon", "spawner", "trial_spawner", "vault",
    "enchanting_table", "brewing_stand", "hopper", "dispenser", "dropper",
    "crafter", "lectern", "campfire", "soul_campfire", "jukebox",
    "command_block", "bed", "skull", "head", "flower_pot", "decorated_pot",
    "chiseled_bookshelf", "beehive", "bee_nest", "bell", "conduit",
    "daylight_detector", "comparator", "sculk_sensor", "sculk_shrieker",
    "sculk_catalyst", "brushable", "suspicious_",
)


def read_nbt_be(buf: bytes):
    pos = 0

    def r_u8():
        nonlocal pos
        v = buf[pos]
        pos += 1
        return v

    def r_i16():
        nonlocal pos
        v = struct.unpack_from(">h", buf, pos)[0]
        pos += 2
        return v

    def r_i32():
        nonlocal pos
        v = struct.unpack_from(">i", buf, pos)[0]
        pos += 4
        return v

    def r_i64():
        nonlocal pos
        v = struct.unpack_from(">q", buf, pos)[0]
        pos += 8
        return v

    def r_f32():
        nonlocal pos
        v = struct.unpack_from(">f", buf, pos)[0]
        pos += 4
        return v

    def r_f64():
        nonlocal pos
        v = struct.unpack_from(">d", buf, pos)[0]
        pos += 8
        return v

    def r_str():
        nonlocal pos
        n = struct.unpack_from(">H", buf, pos)[0]
        pos += 2
        s = buf[pos : pos + n].decode("utf-8", "replace")
        pos += n
        return s

    def r_tag(t):
        nonlocal pos
        if t == 1:
            v = struct.unpack_from(">b", buf, pos)[0]
            pos += 1
            return v
        if t == 2:
            return r_i16()
        if t == 3:
            return r_i32()
        if t == 4:
            return r_i64()
        if t == 5:
            return r_f32()
        if t == 6:
            return r_f64()
        if t == 7:
            n = r_i32()
            b = buf[pos : pos + n]
            pos += n
            return b
        if t == 8:
            return r_str()
        if t == 9:
            et = r_u8()
            n = r_i32()
            return [r_tag(et) for _ in range(n)]
        if t == 10:
            d = {}
            while True:
                ct = r_u8()
                if ct == 0:
                    break
                cn = r_str()
                d[cn] = r_tag(ct)
            return d
        if t == 11:
            n = r_i32()
            v = list(struct.unpack_from(f">{n}i", buf, pos))
            pos += 4 * n
            return v
        if t == 12:
            n = r_i32()
            v = list(struct.unpack_from(f">{n}q", buf, pos))
            pos += 8 * n
            return v
        raise ValueError(f"Unknown NBT tag {t}")

    t = r_u8()
    _ = r_str()
    return r_tag(t)


def state_key(states: dict):
    return tuple(sorted((str(k), str(v)) for k, v in states.items()))


def load_biome_order():
    """Load Crimson's exact biome numeric ID order matching tools/gen_registries.py."""
    inner_jar = ROOT / "ref/inner-server-26.4.1.jar"
    if inner_jar.is_file():
        with zipfile.ZipFile(inner_jar, "r") as zj:
            prefix = "data/minecraft/worldgen/biome/"
            names = sorted(
                n[len(prefix):-5]
                for n in zj.namelist()
                if n.startswith(prefix) and n.endswith(".json") and "/" not in n[len(prefix):]
            )
            if names:
                return [f"minecraft:{n}" for n in names]
    bp_dir = ROOT / "ref/generated/data/minecraft/worldgen/biome"
    if bp_dir.is_dir():
        names = sorted(p.stem for p in bp_dir.glob("*.json"))
        return [f"minecraft:{n}" for n in names]
    # Fallback: read from src/worldgen/biomes.blood if present
    biomes_src = ROOT / "src/worldgen/biomes.blood"
    if biomes_src.is_file():
        out = []
        for line in biomes_src.read_text().splitlines():
            if '"minecraft:' in line:
                s = line.split('"')[1]
                if s.startswith("minecraft:"):
                    out.append(s)
        if out:
            return out
    return ["minecraft:plains"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", type=str, default="", help="Path to Bedrock 26.50 data bundle jar")
    ap.add_argument("--download", action="store_true", help="Download bundle to ref/bedrock_bundle.jar if missing")
    args = ap.parse_args()

    bundle_path = Path(args.bundle) if args.bundle else (ROOT / "ref/bedrock_bundle.jar")
    if not bundle_path.is_file():
        if args.download:
            bundle_path.parent.mkdir(parents=True, exist_ok=True)
            print(f"[bedrock-setup] Downloading Bedrock 26.50 runtime data bundle -> {bundle_path}")
            req = urllib.request.Request(DEFAULT_BUNDLE_URL, headers={"User-Agent": "crimson-setup/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp, open(bundle_path, "wb") as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
        else:
            sys.exit(f"[bedrock-setup] Bundle not found at {bundle_path}. Pass --bundle <path> or --download.")

    blocks_json_path = ROOT / "ref/generated/reports/blocks.json"
    reg_json_path = ROOT / "ref/generated/reports/registries.json"
    if not blocks_json_path.is_file() or not reg_json_path.is_file():
        sys.exit("[bedrock-setup] Run tools/setup_mc_data.py first so ref/generated/reports/ exists.")

    out_dir = ROOT / "data/bedrock"
    out_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(bundle_path, "r") as z:
        # 1. Extract raw Bedrock 26.50 static registries needed directly on the wire
        for src_name, dst_name in [
            ("bedrock/biome_definitions.dat", "biome_definitions.dat"),
            ("bedrock/entity_identifiers.dat", "entity_identifiers.dat"),
            ("bedrock/runtime_item_states.26_50.json", "runtime_items.json"),
            ("bedrock/creative_items.26_50.json", "creative_items.json"),
            ("bedrock/item_components.26_50.nbt", "item_components.nbt"),
        ]:
            if src_name in z.namelist():
                (out_dir / dst_name).write_bytes(z.read(src_name))

        # 2. Parse Bedrock 26.50 block palette -> (name, states) -> network_id AND name -> default network_id
        pal_raw = z.read("bedrock/block_palette.26_50.nbt")
        if pal_raw[:2] == b"\x1f\x8b":
            pal_raw = gzip.decompress(pal_raw)
        pal_root = read_nbt_be(pal_raw)
        pal_blocks = pal_root["blocks"]

        exact_pal = {}      # (name, state_key) -> network_id
        by_name_pal = {}    # name -> list of (states_dict, network_id)
        for entry in pal_blocks:
            bname = entry["name"]
            nid = int(entry["network_id"])
            st = entry.get("states", {}) or {}
            exact_pal[(bname, state_key(st))] = nid
            by_name_pal.setdefault(bname, []).append((st, nid))

        air_nid = by_name_pal["minecraft:air"][0][1]
        stone_nid = by_name_pal["minecraft:stone"][0][1]
        water_nid = exact_pal.get(("minecraft:water", state_key({"liquid_depth": 0})), by_name_pal["minecraft:water"][0][1])

        # 3. Parse mappings/blocks.nbt (index-aligned Bedrock state rules)
        mb_raw = z.read("mappings/blocks.nbt")
        if mb_raw[:2] == b"\x1f\x8b":
            mb_raw = gzip.decompress(mb_raw)
        mb_list = read_nbt_be(mb_raw).get("bedrock_mappings", [])

        # 4. Load Java 26.4.1 blocks.json
        jblocks = json.loads(blocks_json_path.read_text())
        max_state = 0
        jstate_info = {}  # state_id -> (block_name, props_dict)
        for bname, binfo in jblocks.items():
            for st in binfo["states"]:
                sid = int(st["id"])
                if sid > max_state:
                    max_state = sid
                jstate_info[sid] = (bname, st.get("properties", {}) or {})
        n_java_states = max_state + 1

        # Build Java block state -> Bedrock network_id table
        java_to_bedrock_block = [(air_nid, 0)] * n_java_states
        rev_map = {}  # bedrock_network_id -> first java_state_id
        exact_hits = 0
        name_hits = 0
        fallback_hits = 0

        # Canonical Bedrock name aliases for blocks whose base name differs from Java
        BLOCK_NAME_ALIAS = {
            "minecraft:grass_block": "minecraft:grass_block",
            "minecraft:short_grass": "minecraft:short_grass",
            "minecraft:tall_grass": "minecraft:tall_grass",
            "minecraft:snow": "minecraft:snow_layer",
            "minecraft:snow_block": "minecraft:snow",
            "minecraft:terracotta": "minecraft:hardened_clay",
            "minecraft:bricks": "minecraft:brick_block",
            "minecraft:nether_bricks": "minecraft:nether_brick",
            "minecraft:red_nether_bricks": "minecraft:red_nether_brick",
            "minecraft:oak_sign": "minecraft:standing_sign",
            "minecraft:oak_wall_sign": "minecraft:wall_sign",
            "minecraft:oak_trapdoor": "minecraft:trapdoor",
            "minecraft:oak_fence_gate": "minecraft:fence_gate",
            "minecraft:oak_door": "minecraft:wooden_door",
            "minecraft:oak_pressure_plate": "minecraft:wooden_pressure_plate",
            "minecraft:oak_button": "minecraft:wooden_button",
            "minecraft:note_block": "minecraft:noteblock",
            "minecraft:powered_rail": "minecraft:golden_rail",
            "minecraft:cobweb": "minecraft:web",
            "minecraft:spawner": "minecraft:mob_spawner",
            "minecraft:melon": "minecraft:melon_block",
            "minecraft:lily_pad": "minecraft:waterlily",
            "minecraft:end_stone_bricks": "minecraft:end_bricks",
            "minecraft:magma_block": "minecraft:magma",
            "minecraft:slime_block": "minecraft:slime",
            "minecraft:jack_o_lantern": "minecraft:lit_pumpkin",
            "minecraft:comparator": "minecraft:unpowered_comparator",
            "minecraft:repeater": "minecraft:unpowered_repeater",
            "minecraft:redstone_lamp": "minecraft:redstone_lamp",
            "minecraft:piston_head": "minecraft:piston_arm_collision",
            "minecraft:moving_piston": "minecraft:moving_block",
            "minecraft:cave_air": "minecraft:air",
            "minecraft:void_air": "minecraft:air",
            "minecraft:sugar_cane": "minecraft:reeds",
            "minecraft:nether_portal": "minecraft:portal",
            "minecraft:infested_stone": "minecraft:infested_stone",
            "minecraft:dead_bush": "minecraft:deadbush",
            "minecraft:light_weighted_pressure_plate": "minecraft:light_weighted_pressure_plate",
            "minecraft:heavy_weighted_pressure_plate": "minecraft:heavy_weighted_pressure_plate",
            "minecraft:cobblestone_stairs": "minecraft:stone_stairs",
            "minecraft:end_stone_brick_stairs": "minecraft:end_brick_stairs",
            "minecraft:prismarine_brick_stairs": "minecraft:prismarine_bricks_stairs",
            "minecraft:tripwire": "minecraft:trip_wire",
            "minecraft:flowering_azalea_leaves": "minecraft:azalea_leaves_flowered",
            "minecraft:light": "minecraft:light_block_15",
            "minecraft:water_cauldron": "minecraft:cauldron",
            "minecraft:lava_cauldron": "minecraft:cauldron",
            "minecraft:powder_snow_cauldron": "minecraft:cauldron",
            "minecraft:piston": "minecraft:piston",
            "minecraft:sticky_piston": "minecraft:sticky_piston",
            "minecraft:stone_slab": "minecraft:normal_stone_slab",
            "minecraft:smooth_stone_slab": "minecraft:smooth_stone_slab",
            "minecraft:oak_stairs": "minecraft:oak_stairs",
            "minecraft:stone_brick_stairs": "minecraft:stone_brick_stairs",
            "minecraft:snow_brick_wall": "minecraft:cobblestone_wall",
            "minecraft:snow_brick_stairs": "minecraft:quartz_stairs",
            "minecraft:snow_brick_slab": "minecraft:quartz_slab",
            "minecraft:calcite_wall": "minecraft:diorite_wall",
            "minecraft:calcite_stairs": "minecraft:diorite_stairs",
            "minecraft:calcite_slab": "minecraft:diorite_slab",
            "minecraft:polished_calcite_wall": "minecraft:diorite_wall",
            "minecraft:polished_calcite_stairs": "minecraft:polished_diorite_stairs",
            "minecraft:polished_calcite_slab": "minecraft:polished_diorite_slab",
            "minecraft:polished_calcite_brick_wall": "minecraft:diorite_wall",
            "minecraft:polished_calcite_brick_stairs": "minecraft:polished_diorite_stairs",
            "minecraft:polished_calcite_brick_slab": "minecraft:polished_diorite_slab",
            "minecraft:packed_ice_brick_wall": "minecraft:prismarine_wall",
            "minecraft:packed_ice_brick_stairs": "minecraft:prismarine_stairs",
            "minecraft:packed_ice_brick_slab": "minecraft:prismarine_slab",
            "minecraft:icicle": "minecraft:pointed_dripstone",
        }

        def resolve_bedrock_block(jname: str, jprops: dict, m_entry: dict):
            nonlocal exact_hits, name_hits, fallback_hits
            bname = m_entry.get("bedrock_identifier") if isinstance(m_entry, dict) else None
            if not bname:
                bname = BLOCK_NAME_ALIAS.get(jname, jname)
            mstates = m_entry.get("state") if isinstance(m_entry, dict) else None

            # 1. Exact state match using mapping rule if available
            if isinstance(mstates, dict) and bname in by_name_pal:
                nid = exact_pal.get((bname, state_key(mstates)))
                if nid is not None:
                    exact_hits += 1
                    return nid
                # Partial match: pick palette entry matching all keys in mstates
                best_nid = None
                best_score = -1
                for pst, pnid in by_name_pal[bname]:
                    score = sum(1 for k, v in mstates.items() if str(pst.get(k)) == str(v))
                    if score > best_score:
                        best_score = score
                        best_nid = pnid
                if best_nid is not None and best_score == len(mstates):
                    exact_hits += 1
                    return best_nid

            # 2. Direct property match by name (pillar_axis, facing, liquid_depth, age, etc.)
            candidates = by_name_pal.get(bname) or by_name_pal.get(BLOCK_NAME_ALIAS.get(jname, ""))
            if not candidates and jname.endswith("_sign") and not jname.endswith("_wall_sign") and not jname.endswith("_hanging_sign"):
                candidates = by_name_pal.get(jname[:-5] + "_standing_sign") or by_name_pal.get("minecraft:standing_sign")
            if not candidates and jname.endswith("_wall_sign") and not jname.endswith("_hanging_sign"):
                candidates = by_name_pal.get(jname) or by_name_pal.get("minecraft:wall_sign")
            if not candidates and jname.endswith("_wall_torch"):
                candidates = by_name_pal.get(jname.replace("_wall_torch", "_torch"))
            if not candidates and jname.endswith("_wall_banner"):
                candidates = by_name_pal.get("minecraft:wall_banner")
            if not candidates and jname.endswith("_banner"):
                candidates = by_name_pal.get("minecraft:standing_banner")
            if not candidates and jname.endswith("_bed"):
                candidates = by_name_pal.get("minecraft:bed")
            if not candidates and jname.endswith("_head") or jname.endswith("_skull"):
                candidates = by_name_pal.get("minecraft:skeleton_skull")
            if not candidates and jname.startswith("minecraft:potted_"):
                candidates = by_name_pal.get("minecraft:flower_pot")

            if candidates:
                if not jprops or len(candidates) == 1:
                    name_hits += 1
                    return candidates[0][1]
                # Score best matching Bedrock state from Java properties
                best_nid = candidates[0][1]
                best_score = -1
                j_axis = jprops.get("axis")
                j_facing = jprops.get("facing")
                j_level = jprops.get("level")
                j_half = jprops.get("half")
                j_open = jprops.get("open")
                j_lit = jprops.get("lit")
                for pst, pnid in candidates:
                    sc = 0
                    if j_axis and pst.get("pillar_axis") == j_axis:
                        sc += 4
                    if j_facing and (pst.get("minecraft:cardinal_direction") == j_facing or pst.get("minecraft:facing_direction") == j_facing):
                        sc += 4
                    if j_level is not None and str(pst.get("liquid_depth")) == str(j_level):
                        sc += 4
                    if j_half and (pst.get("minecraft:vertical_half") == j_half or (j_half == "top" and pst.get("upside_down_bit") == 1)):
                        sc += 3
                    if j_open is not None and str(pst.get("open_bit")) == ("1" if j_open == "true" else "0"):
                        sc += 2
                    if j_lit is not None and str(pst.get("lit")) == ("1" if j_lit == "true" else "0"):
                        sc += 2
                    for pk, pv in jprops.items():
                        if pk in pst and str(pst[pk]) == str(pv):
                            sc += 1
                    if sc > best_score:
                        best_score = sc
                        best_nid = pnid
                name_hits += 1
                return best_nid

            fallback_hits += 1
            return air_nid if "air" in jname else stone_nid

        for sid in range(n_java_states):
            jname, jprops = jstate_info.get(sid, ("minecraft:air", {}))
            m_entry = mb_list[sid] if sid < len(mb_list) else {}
            nid = resolve_bedrock_block(jname, jprops, m_entry)
            flags = 0
            if jprops.get("waterlogged") == "true" or jname in ("minecraft:kelp", "minecraft:kelp_plant", "minecraft:seagrass", "minecraft:tall_seagrass", "minecraft:bubble_column"):
                flags |= 1
            if jname in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air"):
                flags |= 2
            if jname in ("minecraft:water", "minecraft:lava"):
                flags |= 4
            short = jname.split(":", 1)[-1]
            if any(short.endswith(sfx) or short.startswith(sfx) for sfx in BLOCK_ENTITY_PREFIXES):
                flags |= 8
            java_to_bedrock_block[sid] = (nid, flags)
            if nid not in rev_map:
                rev_map[nid] = sid

        # 5. Items: Java 26.4.1 registries.json -> Bedrock 26.50 runtime_item_states
        regs = json.loads(reg_json_path.read_text())
        jitems_reg = regs["minecraft:item"]["entries"]
        max_item = max(v["protocol_id"] for v in jitems_reg.values())
        jitem_by_id = [None] * (max_item + 1)
        for iname, info in jitems_reg.items():
            jitem_by_id[info["protocol_id"]] = iname

        mitems = json.loads(z.read("mappings/items.json"))
        ris = json.loads(z.read("bedrock/runtime_item_states.26_50.json"))
        ris_by_name = {e["name"]: int(e["id"]) for e in ris}
        default_item_rid = ris_by_name.get("minecraft:stone", 1)

        java_to_bedrock_item = []
        item_hits = 0
        for iid, iname in enumerate(jitem_by_id):
            if not iname:
                java_to_bedrock_item.append((0, 0, 0, 0, ""))
                continue
            mi = mitems.get(iname, {})
            bident = mi.get("bedrock_identifier", iname)
            bdmg = int(mi.get("bedrock_data", 0))
            rid = ris_by_name.get(bident)
            if rid is None:
                rid = ris_by_name.get(iname)
            if rid is None:
                # Try block alias
                rid = ris_by_name.get(BLOCK_NAME_ALIAS.get(iname, ""), default_item_rid)
            else:
                item_hits += 1
            is_blk = 1 if (mi.get("is_block") or iname in jblocks) else 0
            blk_rid = 0
            if is_blk and iname in jblocks:
                def_sid = next((s["id"] for s in jblocks[iname]["states"] if s.get("default")), jblocks[iname]["states"][0]["id"])
                blk_rid = java_to_bedrock_block[def_sid][0]
            if iname == "minecraft:air":
                rid = 0
                blk_rid = 0
            java_to_bedrock_item.append((rid, bdmg, blk_rid, is_blk, iname))

        # 6. Biomes
        mbiomes = json.loads(z.read("mappings/biomes.json"))
        jbiomes = load_biome_order()
        java_to_bedrock_biome = []
        for bname in jbiomes:
            entry = mbiomes.get(bname, {})
            java_to_bedrock_biome.append(int(entry.get("bedrock_id", 1)))  # 1 = plains

        # 7. Entities
        jents_reg = regs["minecraft:entity_type"]["entries"]
        max_ent = max(v["protocol_id"] for v in jents_reg.values())
        jent_by_id = [""] * (max_ent + 1)
        for ename, info in jents_reg.items():
            jent_by_id[info["protocol_id"]] = ename
        java_to_bedrock_ent = []
        for ename in jent_by_id:
            if not ename:
                java_to_bedrock_ent.append(("minecraft:pig", 0.9, 0.9))
                continue
            bid = ENTITY_ID_MAP.get(ename, ename)
            # Standard eye/hitbox heights
            h, w = 1.8, 0.6
            if "player" in ename: h, w = 1.8, 0.6
            elif "villager" in ename or "zombie" in ename or "skeleton" in ename or "creeper" in ename: h, w = 1.95, 0.6
            elif "enderman" in ename: h, w = 2.9, 0.6
            elif "iron_golem" in ename: h, w = 2.7, 1.4
            elif "cow" in ename or "horse" in ename: h, w = 1.4, 0.9
            elif "pig" in ename or "sheep" in ename: h, w = 0.9, 0.9
            elif "chicken" in ename or "rabbit" in ename: h, w = 0.7, 0.4
            elif "spider" in ename: h, w = 0.9, 1.4
            elif "item" in ename: h, w = 0.25, 0.25
            java_to_bedrock_ent.append((bid, h, w))

        # 8. Sounds & Particles
        msounds = json.loads(z.read("mappings/sounds.json"))
        sound_pairs = []
        for js, sv in sorted(msounds.items()):
            ps = sv.get("playsound_mapping") or sv.get("bedrock_mapping")
            if ps:
                sound_pairs.append((js, ps))

        mparticles = json.loads(z.read("mappings/particles.json"))
        jparts_reg = regs["minecraft:particle_type"]["entries"]
        part_pairs = []
        for pname, pinfo in jparts_reg.items():
            short = pname.split(":", 1)[-1].upper()
            mp = mparticles.get(short, {})
            bid = mp.get("bedrockId") or f"minecraft:{pname.split(':', 1)[-1]}"
            part_pairs.append((int(pinfo["protocol_id"]), bid))
        part_pairs.sort()

    # Write compact binary data/bedrock/bedrock_mappings.bin
    buf = bytearray()
    buf += b"CRBM"
    buf += struct.pack("<I", 1)  # version 1
    buf += struct.pack("<Iiii", n_java_states, air_nid, water_nid, stone_nid)
    for nid, flags in java_to_bedrock_block:
        buf += struct.pack("<iB", nid, flags)
    rev_sorted = sorted(rev_map.items())
    buf += struct.pack("<I", len(rev_sorted))
    for nid, sid in rev_sorted:
        buf += struct.pack("<iI", nid, sid)

    buf += struct.pack("<I", len(java_to_bedrock_item))
    for rid, bdmg, blk_rid, flg, iname in java_to_bedrock_item:
        nb = iname.encode("utf-8")
        buf += struct.pack("<ihiBH", rid, bdmg, blk_rid, flg, len(nb))
        buf += nb

    buf += struct.pack("<I", len(java_to_bedrock_biome))
    for bid in java_to_bedrock_biome:
        buf += struct.pack("<H", bid)

    buf += struct.pack("<I", len(java_to_bedrock_ent))
    for bid, h, w in java_to_bedrock_ent:
        bb = bid.encode("utf-8")
        buf += struct.pack("<H", len(bb)) + bb + struct.pack("<ff", h, w)

    buf += struct.pack("<I", len(sound_pairs))
    for js, bs in sound_pairs:
        jb, bb = js.encode("utf-8"), bs.encode("utf-8")
        buf += struct.pack("<H", len(jb)) + jb + struct.pack("<H", len(bb)) + bb

    buf += struct.pack("<I", len(part_pairs))
    for pid, bp in part_pairs:
        bb = bp.encode("utf-8")
        buf += struct.pack("<IH", pid, len(bb)) + bb

    out_bin = out_dir / "bedrock_mappings.bin"
    out_bin.write_bytes(buf)
    print(
        f"[bedrock-setup] Wrote {out_bin} ({len(buf)/1024:.1f} KB): "
        f"{n_java_states} block states (exact={exact_hits}, name={name_hits}, fallback={fallback_hits}), "
        f"{len(java_to_bedrock_item)} items (hits={item_hits}), "
        f"{len(java_to_bedrock_biome)} biomes, {len(java_to_bedrock_ent)} entities, "
        f"{len(sound_pairs)} sounds, {len(part_pairs)} particles."
    )


if __name__ == "__main__":
    main()
