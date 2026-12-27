#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
import json, os

base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
blocks_json = json.load(open(os.path.join(base, "ref/generated/reports/blocks.json")))
regs_json = json.load(open(os.path.join(base, "ref/generated/reports/registries.json")))

# 1. Map block name -> default state id, and track state metadata
block_default_state = {}
max_state = 0
air_states = set()
fluid_states = set()
non_solid_names = {
    "air", "cave_air", "void_air", "water", "lava", "short_grass", "tall_grass",
    "fern", "large_fern", "seagrass", "tall_seagrass", "kelp", "kelp_plant",
    "torch", "wall_torch", "soul_torch", "soul_wall_torch", "redstone_torch",
    "redstone_wall_torch", "redstone_wire", "fire", "soul_fire", "vine",
    "snow", "sugar_cane", "dead_bush", "dandelion", "poppy", "blue_orchid",
    "allium", "azure_bluet", "red_tulip", "orange_tulip", "white_tulip",
    "pink_tulip", "oxeye_daisy", "cornflower", "lily_of_the_valley",
    "brown_mushroom", "red_mushroom", "wheat", "carrots", "potatoes", "beetroots",
    "rail", "powered_rail", "detector_rail", "activator_rail", "lever",
    "cobweb", "tripwire", "string", "ladder", "glow_lichen", "sculk_vein",
}

state_to_block_id = {}
block_reg = regs_json["minecraft:block"]["entries"]
for bname, binfo in blocks_json.items():
    short = bname.split(":", 1)[1] if ":" in bname else bname
    bid = block_reg.get(bname, {}).get("protocol_id", 0)
    def_id = binfo["states"][0]["id"]
    for st in binfo["states"]:
        sid = st["id"]
        if sid > max_state:
            max_state = sid
        if st.get("default"):
            def_id = sid
        state_to_block_id[sid] = bid
        if short in ("air", "cave_air", "void_air"):
            air_states.add(sid)
        if short in ("water", "lava"):
            fluid_states.add(sid)
    block_default_state[bname] = def_id

# Build compact state flags byte per state (bit 0 = is_air, bit 1 = is_fluid, bit 2 = is_solid)
state_flags = bytearray(max_state + 1)
for bname, binfo in blocks_json.items():
    short = bname.split(":", 1)[1] if ":" in bname else bname
    is_air = short in ("air", "cave_air", "void_air")
    is_fluid = short in ("water", "lava")
    is_solid = (not is_air) and (not is_fluid) and (short not in non_solid_names)
    flag = (1 if is_air else 0) | (2 if is_fluid else 0) | (4 if is_solid else 0)
    for st in binfo["states"]:
        state_flags[st["id"]] = flag

# 2. Build item_id -> default block state id (u16, 0 = not a placeable block)
item_entries = regs_json["minecraft:item"]["entries"]
max_item = max(v["protocol_id"] for v in item_entries.values())
item_to_state = [0] * (max_item + 1)
mapped_items = 0
ITEM_BLOCK_ALIASES = {
    "minecraft:redstone": "minecraft:redstone_wire",
    "minecraft:string": "minecraft:tripwire",
}
for iname, idata in item_entries.items():
    iid = idata["protocol_id"]
    bkey = ITEM_BLOCK_ALIASES.get(iname, iname)
    if bkey in block_default_state:
        item_to_state[iid] = block_default_state[bkey]
        mapped_items += 1

# Also build compact binary table file data/tables.bin:
# [u32 max_state+1][u8 * (max_state+1) state_flags][u32 max_item+1][u16_le * (max_item+1) item_to_state]
import struct
tables_path = os.path.join(base, "data/tables.bin")
with open(tables_path, "wb") as f:
    f.write(struct.pack("<I", len(state_flags)))
    f.write(state_flags)
    f.write(struct.pack("<I", len(item_to_state)))
    for st in item_to_state:
        f.write(struct.pack("<H", st))

# Build key block & entity constants in blocks.blood
entity_entries = regs_json["minecraft:entity_type"]["entries"]
def bstate(name):
    return block_default_state["minecraft:" + name]

print(f"Wrote {tables_path} ({os.path.getsize(tables_path)} B): {len(state_flags)} block states, {mapped_items}/{len(item_to_state)} items mapped to block states")
