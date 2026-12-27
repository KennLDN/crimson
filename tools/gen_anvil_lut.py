#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate data/anvil_lut.bin for 100% bijective MC 26.4.1 Anvil <-> Crimson state/biome/item/entity mapping."""
import io, json, os, struct, zipfile

base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
blocks_path = os.path.join(base, "ref/generated/reports/blocks.json")
reg_path = os.path.join(base, "ref/generated/reports/registries.json")
jar_path = os.path.join(base, "ref/server-26.4.1.jar")
out_path = os.path.join(base, "data/anvil_lut.bin")

blocks = json.load(open(blocks_path))
reg = json.load(open(reg_path))

# 1. Extract all block states indexed by protocol state ID
max_state_id = 0
for bdata in blocks.values():
    for st in bdata["states"]:
        if st["id"] > max_state_id:
            max_state_id = st["id"]
n_states = max_state_id + 1

state_entries = [None] * n_states
for bname, bdata in blocks.items():
    for st in bdata["states"]:
        sid = st["id"]
        is_def = 1 if st.get("default", False) else 0
        props = sorted(st.get("properties", {}).items())
        state_entries[sid] = (bname, is_def, props)

for i in range(n_states):
    if state_entries[i] is None:
        state_entries[i] = ("minecraft:air", 1, [])

# 2. Extract exact sorted worldgen/biome list from server jar (identical to gen_registries.py)
z = zipfile.ZipFile(jar_path)
inner_name = [n for n in z.namelist() if n.startswith("META-INF/versions/") and n.endswith(".jar")][0]
iz = zipfile.ZipFile(io.BytesIO(z.read(inner_name)))
biomes = []
for n in iz.namelist():
    if n.startswith("data/minecraft/worldgen/biome/") and n.endswith(".json"):
        biomes.append("minecraft:" + n[len("data/minecraft/worldgen/biome/"):-5])
biomes.sort()

# 3. Extract all items indexed by protocol_id
item_entries = reg["minecraft:item"]["entries"]
max_item_id = max(v["protocol_id"] for v in item_entries.values())
items = ["minecraft:air"] * (max_item_id + 1)
for iname, idata in item_entries.items():
    items[idata["protocol_id"]] = iname

# 4. Extract all entity_types indexed by protocol_id (all 163 MC 26.4.1 entities!)
ent_entries = reg["minecraft:entity_type"]["entries"]
max_ent_id = max(v["protocol_id"] for v in ent_entries.values())
entities = ["minecraft:pig"] * (max_ent_id + 1)
for ename, edata in ent_entries.items():
    entities[edata["protocol_id"]] = ename

# Intern all unique strings into a compact string table (u16 string IDs)
str_to_id = {}
strings = []
def intern(s):
    idx = str_to_id.get(s)
    if idx is None:
        idx = len(strings)
        str_to_id[s] = idx
        strings.append(s)
    return idx

state_records = []
prop_pairs = []
for bname, is_def, props in state_entries:
    name_sid = intern(bname)
    prop_off = len(prop_pairs)
    for k, v in props:
        prop_pairs.append((intern(k), intern(v)))
    state_records.append((name_sid, is_def, prop_off, len(props)))

biome_sids = [intern(b) for b in biomes]
item_sids = [intern(it) for it in items]
ent_sids = [intern(en) for en in entities]

# Binary format v2 (little-endian):
# Magic: b"ANV2"
# u32 n_strings, u32 n_states, u32 n_props, u32 n_biomes, u32 n_items, u32 n_entities
buf = bytearray()
buf.extend(b"ANV2")
buf.extend(struct.pack("<6I", len(strings), len(state_records), len(prop_pairs), len(biome_sids), len(item_sids), len(ent_sids)))
for s in strings:
    b = s.encode("utf-8")
    buf.extend(struct.pack("<H", len(b)))
    buf.extend(b)
for name_sid, is_def, prop_off, prop_len in state_records:
    buf.extend(struct.pack("<HBBI", name_sid, is_def, prop_len, prop_off))
for k_sid, v_sid in prop_pairs:
    buf.extend(struct.pack("<HH", k_sid, v_sid))
for b_sid in biome_sids:
    buf.extend(struct.pack("<H", b_sid))
for i_sid in item_sids:
    buf.extend(struct.pack("<H", i_sid))
for e_sid in ent_sids:
    buf.extend(struct.pack("<H", e_sid))

with open(out_path, "wb") as f:
    f.write(buf)

print(f"OK: wrote {out_path} ({len(buf)} bytes, {len(strings)} strings, {len(state_records)} states, {len(prop_pairs)} props, {len(biome_sids)} biomes, {len(item_sids)} items, {len(ent_sids)} entities)")
