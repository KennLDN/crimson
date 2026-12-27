#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
import zipfile, io, os, json, struct

base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
jar_path = os.path.join(base, "ref/server-26.4.1.jar")
blocks_json = json.load(open(os.path.join(base, "ref/generated/reports/blocks.json")))
regs_json = json.load(open(os.path.join(base, "ref/generated/reports/registries.json")))

z = zipfile.ZipFile(jar_path)
inner_name = [n for n in z.namelist() if n.startswith("META-INF/versions/") and n.endswith(".jar")][0]
iz = zipfile.ZipFile(io.BytesIO(z.read(inner_name)))

item_entries = regs_json["minecraft:item"]["entries"]
item_id_by_name = {k: v["protocol_id"] for k, v in item_entries.items()}
max_item = max(item_id_by_name.values())

# 1. Extract simple block drop item_id for every block from data/minecraft/loot_table/blocks/*.json
def find_first_item(obj):
    if isinstance(obj, dict):
        if obj.get("type") == "minecraft:item" and "name" in obj:
            return obj["name"]
        # For alternatives (silk touch vs normal), prefer the LAST child (non-silk-touch fallback!)
        if obj.get("type") == "minecraft:alternatives" and "children" in obj:
            for ch in reversed(obj["children"]):
                res = find_first_item(ch)
                if res:
                    return res
        for k in ("pools", "entries", "children"):
            if k in obj and isinstance(obj[k], list):
                for el in obj[k]:
                    res = find_first_item(el)
                    if res:
                        return res
    elif isinstance(obj, list):
        for el in obj:
            res = find_first_item(el)
            if res:
                return res
    return None

block_drop_by_name = {}
for n in iz.namelist():
    if n.startswith("data/minecraft/loot_table/blocks/") and n.endswith(".json"):
        bshort = n[len("data/minecraft/loot_table/blocks/"):-5]
        bname = "minecraft:" + bshort
        try:
            j = json.loads(iz.read(n))
            drop = find_first_item(j)
            if drop and drop in item_id_by_name:
                block_drop_by_name[bname] = item_id_by_name[drop]
        except Exception:
            pass

# Map every block state id (0..max_state) -> drop_item_id (i16, -1 = no drop)
max_state = 0
for bname, binfo in blocks_json.items():
    for st in binfo["states"]:
        if st["id"] > max_state:
            max_state = st["id"]

state_drop = [-1] * (max_state + 1)
for bname, binfo in blocks_json.items():
    did = block_drop_by_name.get(bname, -1)
    for st in binfo["states"]:
        state_drop[st["id"]] = did

# 2. Extract crafting recipes (shaped & shapeless) from data/minecraft/recipe/*.json
# Also load item tags so tag ingredients like #minecraft:planks resolve to a list of valid item IDs!
raw_item_tags = {}
for n in iz.namelist():
    if n.startswith("data/minecraft/tags/item/") and n.endswith(".json"):
        tname = "minecraft:" + n[len("data/minecraft/tags/item/"):-5]
        j = json.loads(iz.read(n))
        vals = []
        for it in j.get("values", []):
            vals.append(it if isinstance(it, str) else it["id"])
        raw_item_tags[tname] = vals

def resolve_item_tag(tname, seen=None):
    if seen is None: seen = set()
    if tname in seen: return []
    seen.add(tname)
    res = []
    for v in raw_item_tags.get(tname, []):
        if v.startswith("#"):
            sn = v[1:] if ":" in v[1:] else "minecraft:" + v[1:]
            res.extend(resolve_item_tag(sn, seen))
        else:
            ev = v if ":" in v else "minecraft:" + v
            if ev in item_id_by_name:
                res.append(item_id_by_name[ev])
    return sorted(set(res))

def parse_ingredient(ing):
    # Returns list of accepted item_ids
    if isinstance(ing, str):
        if ing.startswith("#"):
            sn = ing[1:] if ":" in ing[1:] else "minecraft:" + ing[1:]
            return resolve_item_tag(sn)
        ev = ing if ":" in ing else "minecraft:" + ing
        return [item_id_by_name[ev]] if ev in item_id_by_name else []
    if isinstance(ing, list):
        out = []
        for x in ing:
            out.extend(parse_ingredient(x))
        return sorted(set(out))
    if isinstance(ing, dict):
        if "item" in ing:
            return parse_ingredient(ing["item"])
        if "tag" in ing:
            return parse_ingredient("#" + ing["tag"])
    return []

shaped_recipes = []   # (w, h, [ing_list_len = w*h], out_item, out_count)
shapeless_recipes = [] # ([ing_lists], out_item, out_count)
smelting_recipes = []  # (in_item, out_item)

for n in iz.namelist():
    if not (n.startswith("data/minecraft/recipe/") and n.endswith(".json")):
        continue
    j = json.loads(iz.read(n))
    rtype = j.get("type", "")
    res = j.get("result")
    if not isinstance(res, dict) or "id" not in res:
        continue
    out_name = res["id"]
    if out_name not in item_id_by_name:
        continue
    out_id = item_id_by_name[out_name]
    out_cnt = int(res.get("count", 1))

    if rtype == "minecraft:crafting_shaped":
        pat = j.get("pattern", [])
        key = j.get("key", {})
        if not pat: continue
        h = len(pat)
        w = max(len(row) for row in pat)
        grid = []
        valid = True
        for row in pat:
            for c in range(w):
                ch = row[c] if c < len(row) else " "
                if ch == " ":
                    grid.append([])
                elif ch in key:
                    opts = parse_ingredient(key[ch])
                    if not opts: valid = False
                    grid.append(opts)
                else:
                    valid = False
        if valid:
            shaped_recipes.append((w, h, grid, out_id, out_cnt))
    elif rtype == "minecraft:crafting_shapeless":
        ings = [parse_ingredient(x) for x in j.get("ingredients", [])]
        if ings and all(ings):
            shapeless_recipes.append((ings, out_id, out_cnt))
    elif rtype == "minecraft:smelting":
        opts = parse_ingredient(j.get("ingredient"))
        for iid in opts:
            smelting_recipes.append((iid, out_id))

# Write data/survival.bin:
# [u32 n_states][i16_le * n_states drop_item_id]
# [u32 n_shaped] -> for each: [u8 w, u8 h, u16 out_item, u8 out_cnt] + w*h * ([u16 n_opts] + u16_le * n_opts)
# [u32 n_shapeless] -> for each: [u8 n_ings, u16 out_item, u8 out_cnt] + n_ings * ([u16 n_opts] + u16_le * n_opts)
# [u32 n_smelt] -> for each: [u16 in_item, u16 out_item]
surv_path = os.path.join(base, "data/survival.bin")
with open(surv_path, "wb") as f:
    f.write(struct.pack("<I", len(state_drop)))
    for d in state_drop:
        f.write(struct.pack("<h", d))
    f.write(struct.pack("<I", len(shaped_recipes)))
    for w, h, grid, oid, ocnt in shaped_recipes:
        f.write(struct.pack("<BBHB", w, h, oid, ocnt))
        for opts in grid:
            f.write(struct.pack("<H", len(opts)))
            for opt in opts:
                f.write(struct.pack("<H", opt))
    f.write(struct.pack("<I", len(shapeless_recipes)))
    for ings, oid, ocnt in shapeless_recipes:
        f.write(struct.pack("<BHB", len(ings), oid, ocnt))
        for opts in ings:
            f.write(struct.pack("<H", len(opts)))
            for opt in opts:
                f.write(struct.pack("<H", opt))
    f.write(struct.pack("<I", len(smelting_recipes)))
    for iid, oid in smelting_recipes:
        f.write(struct.pack("<HH", iid, oid))

print(f"Wrote {surv_path} ({os.path.getsize(surv_path)} B):")
print(f"  block drops mapped: {sum(1 for x in state_drop if x >= 0)}/{len(state_drop)} states")
gb = state_drop[blocks_json['minecraft:grass_block']['states'][0]['id']]; di = item_id_by_name['minecraft:dirt']; print(f'  grass_block drops item {gb} (dirt={di})')
st = state_drop[blocks_json['minecraft:stone']['states'][0]['id']]; cb = item_id_by_name['minecraft:cobblestone']; print(f'  stone drops item {st} (cobblestone={cb})')
print(f"  shaped={len(shaped_recipes)}, shapeless={len(shapeless_recipes)}, smelting={len(smelting_recipes)}")
