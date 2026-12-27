#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
import zipfile, io, os, json

SYNCED = [
    "worldgen/biome",
    "chat_type",
    "trim_pattern",
    "trim_material",
    "wolf_variant",
    "wolf_sound_variant",
    "pig_variant",
    "pig_sound_variant",
    "frog_variant",
    "cat_variant",
    "cat_sound_variant",
    "cow_variant",
    "cow_sound_variant",
    "chicken_variant",
    "chicken_sound_variant",
    "zombie_nautilus_variant",
    "painting_variant",
    "dimension_type",
    "damage_type",
    "jukebox_song",
    "banner_pattern",
    "instrument",
    "enchantment",
    "timeline",
    "dialog",
    "world_clock",
    "test_environment",
    "test_instance",
    "sulfur_cube_archetype",
    "decorated_pot_pattern",
    "block_transformer",
    "worldgen/block_state_provider",
    "block_sound_set",
    "dispense_behavior",
]

def varint(v):
    v &= 0xFFFFFFFF
    out = bytearray()
    while True:
        if (v & ~0x7F) == 0:
            out.append(v)
            return bytes(out)
        out.append((v & 0x7F) | 0x80)
        v >>= 7

def mc_str(s):
    b = s.encode("utf-8")
    return varint(len(b)) + b

def frame(body):
    return varint(len(body)) + body

base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
jar_path = os.path.join(base, "ref/server-26.4.1.jar")
reg_report_path = os.path.join(base, "ref/generated/reports/registries.json")

z = zipfile.ZipFile(jar_path)
inner_name = [n for n in z.namelist() if n.startswith("META-INF/versions/") and n.endswith(".jar")][0]
iz = zipfile.ZipFile(io.BytesIO(z.read(inner_name)))

# 1. Load static builtin registries from registries.json
reg_report = json.load(open(reg_report_path))
id_maps = {} # "minecraft:<reg>" -> { "minecraft:<entry>": int_id }
for rname, rdata in reg_report.items():
    m = {}
    for ename, edata in rdata.get("entries", {}).items():
        m[ename] = edata["protocol_id"]
    id_maps[rname] = m

# 2. Collect synced data-driven registries from server jar
entries_by_reg = {r: [] for r in SYNCED}
for n in iz.namelist():
    if not (n.startswith("data/minecraft/") and n.endswith(".json")):
        continue
    rest = n[len("data/minecraft/"):-5]
    for r in SYNCED:
        prefix = r + "/"
        if rest.startswith(prefix):
            entries_by_reg[r].append(rest[len(prefix):])
            break

for r in SYNCED:
    entries_by_reg[r].sort()
    id_maps["minecraft:" + r] = {"minecraft:" + e: i for i, e in enumerate(entries_by_reg[r])}

# 3. Build all 34 RegistryData frames (Config CB ID 7)
out = bytearray()
for r in SYNCED:
    body = bytearray()
    body.extend(varint(7)) # REGISTRY_DATA
    body.extend(mc_str("minecraft:" + r))
    body.extend(varint(len(entries_by_reg[r])))
    for e in entries_by_reg[r]:
        body.extend(mc_str("minecraft:" + e))
        body.append(0) # has_data = false (known pack minecraft:core 26.4.1)
    out.extend(frame(body))

# 4. Collect and resolve ALL tags from data/minecraft/tags/<reg>/<tag>.json
raw_tags = {} # reg_key -> { tag_name -> [raw values] }
for n in iz.namelist():
    if not (n.startswith("data/minecraft/tags/") and n.endswith(".json")):
        continue
    rest = n[len("data/minecraft/tags/"):-5]
    # Find matching registry key (longest prefix match, e.g. worldgen/biome vs block)
    matched_reg = None
    matched_tag = None
    for rk in sorted(id_maps.keys(), key=len, reverse=True):
        short = rk[len("minecraft:"):]
        if rest.startswith(short + "/"):
            matched_reg = rk
            matched_tag = "minecraft:" + rest[len(short) + 1:]
            break
    if matched_reg is None:
        continue
    j = json.loads(iz.read(n))
    vals = []
    for item in j.get("values", []):
        if isinstance(item, str):
            vals.append(item)
        elif isinstance(item, dict) and "id" in item:
            vals.append(item["id"])
    raw_tags.setdefault(matched_reg, {})[matched_tag] = vals

def resolve_tag(reg, tag_name, seen=None):
    if seen is None:
        seen = set()
    if tag_name in seen:
        return []
    seen.add(tag_name)
    out_ids = []
    out_set = set()
    reg_ids = id_maps.get(reg, {})
    for v in raw_tags.get(reg, {}).get(tag_name, []):
        if v.startswith("#"):
            sub_name = v[1:]
            if ":" not in sub_name:
                sub_name = "minecraft:" + sub_name
            for sid in resolve_tag(reg, sub_name, seen):
                if sid not in out_set:
                    out_set.add(sid)
                    out_ids.append(sid)
        else:
            ev = v if ":" in v else "minecraft:" + v
            if ev in reg_ids:
                eid = reg_ids[ev]
                if eid not in out_set:
                    out_set.add(eid)
                    out_ids.append(eid)
    return out_ids

# Build UpdateTags packet (Config CB ID 14)
tags_body = bytearray()
tags_body.extend(varint(14)) # UPDATE_TAGS
reg_list = sorted(raw_tags.keys())
tags_body.extend(varint(len(reg_list)))
total_tags = 0
for reg in reg_list:
    tags_body.extend(mc_str(reg))
    tag_names = sorted(raw_tags[reg].keys())
    tags_body.extend(varint(len(tag_names)))
    for tn in tag_names:
        ids = resolve_tag(reg, tn)
        tags_body.extend(mc_str(tn))
        tags_body.extend(varint(len(ids)))
        for eid in ids:
            tags_body.extend(varint(eid))
        total_tags += 1

out.extend(frame(tags_body))

data_dir = os.path.join(base, "data")
os.makedirs(data_dir, exist_ok=True)
bin_path = os.path.join(data_dir, "config_burst.bin")
with open(bin_path, "wb") as f:
    f.write(out)

print(f"Wrote {bin_path}: {len(out)} bytes ({len(SYNCED)} registries + {total_tags} tags across {len(reg_list)} tag registries)")
