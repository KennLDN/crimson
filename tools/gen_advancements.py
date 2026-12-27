#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate data/tables/advancements.bin from ref/inner-server-26.4.1.jar."""
import json
import os
import struct
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, "ref", "inner-server-26.4.1.jar")
OUT_PATH = os.path.join(ROOT, "data", "tables", "advancements.bin")

TAB_MAP = {
    "story": 0, "nether": 1, "end": 2,
    "adventure": 3, "husbandry": 4, "recipes": 5,
}
FRAME_MAP = {"task": 0, "goal": 1, "challenge": 2}
TRIG_MAP = {
    "minecraft:inventory_changed": 1,
    "minecraft:enter_block": 2,
    "minecraft:location": 3,
    "minecraft:changed_dimension": 4,
    "minecraft:player_killed_entity": 5,
    "minecraft:entity_killed_player": 6,
    "minecraft:consume_item": 7,
    "minecraft:enchanted_item": 8,
    "minecraft:placed_block": 9,
    "minecraft:recipe_unlocked": 10,
    "minecraft:bred_animals": 11,
    "minecraft:tame_animal": 12,
    "minecraft:impossible": 13,
    "minecraft:tick": 14,
    "minecraft:slept_in_bed": 15,
    "minecraft:summoned_entity": 16,
    "minecraft:filled_bucket": 17,
    "minecraft:cured_zombie_villager": 18,
    "minecraft:used_totem": 19,
    "minecraft:nether_travel": 20,
    "minecraft:brewed_potion": 21,
    "minecraft:construct_beacon": 22,
    "minecraft:item_durability_changed": 23,
    "minecraft:effects_changed": 24,
    "minecraft:villager_trade": 25,
    "minecraft:player_hurt_entity": 26,
    "minecraft:entity_hurt_player": 27,
    "minecraft:shot_crossbow": 28,
    "minecraft:levitation": 29,
    "minecraft:fishing_rod_hooked": 30,
    "minecraft:item_used_on_block": 31,
    "minecraft:player_interacted_with_entity": 32,
    "minecraft:recipe_crafted": 33,
    "minecraft:killed_by_arrow": 34,
    "minecraft:using_item": 35,
    "minecraft:player_generates_container_loot": 36,
    "minecraft:thrown_item_picked_up_by_entity": 37,
    "minecraft:allay_drop_item_on_block": 38,
    "minecraft:avoid_vibration": 39,
    "minecraft:bee_nest_destroyed": 40,
    "minecraft:channeled_lightning": 41,
    "minecraft:crafter_recipe_crafted": 42,
    "minecraft:fall_after_explosion": 43,
    "minecraft:fall_from_height": 44,
    "minecraft:hero_of_the_village": 45,
    "minecraft:kill_mob_near_sculk_catalyst": 46,
    "minecraft:lightning_strike": 47,
    "minecraft:player_sheared_equipment": 48,
    "minecraft:ride_entity_in_lava": 49,
    "minecraft:slide_down_block": 50,
    "minecraft:spear_mobs": 51,
    "minecraft:started_riding": 52,
    "minecraft:target_hit": 53,
    "minecraft:thrown_item_picked_up_by_player": 54,
}


def first_str(v):
    if isinstance(v, str):
        return v
    if isinstance(v, list) and v:
        return first_str(v[0])
    return ""


def first_item(it):
    if isinstance(it, str):
        return it
    if isinstance(it, list) and it:
        return first_item(it[0])
    if isinstance(it, dict):
        for k in ("items", "item"):
            if k in it:
                r = first_item(it[k])
                if r:
                    return r
    return ""


def find_key_deep(obj, keys):
    if isinstance(obj, dict):
        for k in keys:
            if k in obj:
                r = first_str(obj[k])
                if r:
                    return r
        for v in obj.values():
            r = find_key_deep(v, keys)
            if r:
                return r
    elif isinstance(obj, list):
        for el in obj:
            r = find_key_deep(el, keys)
            if r:
                return r
    return ""


def extract_cond_target(tid, cond):
    if not isinstance(cond, dict) or not cond:
        return ""
    if tid == 1:
        return first_item(cond.get("items", []))
    if tid in (40, 50):
        return first_str(cond.get("blocks") or cond.get("block") or "")
    if tid == 4:
        return first_str(cond.get("to") or cond.get("from") or "")
    if tid == 5:
        return find_key_deep(cond.get("entity", {}), ("minecraft:entity_type",))
    if tid == 7:
        return first_item(cond.get("item", ""))
    if tid == 11:
        for k in ("parent", "partner"):
            if k in cond:
                r = find_key_deep(cond[k], ("minecraft:entity_type",))
                if r:
                    return r
        return ""
    if tid in (31, 38):
        if "location" in cond:
            r = find_key_deep(cond["location"], ("blocks", "block"))
            if r:
                return r
        return first_str(cond.get("blocks") or cond.get("block") or "")
    if tid == 32:
        ent = cond.get("entity", {})
        r = find_key_deep(ent, ("minecraft:frog/variant",))
        if r:
            return r
        return find_key_deep(ent, ("minecraft:entity_type",))
    if tid in (33, 42):
        return first_str(cond.get("recipes") or cond.get("recipe") or cond.get("recipe_id") or "")
    if tid == 34:
        return first_item(cond.get("fired_from_weapon", ""))
    if tid == 35:
        if "player" in cond:
            r = find_key_deep(cond["player"], ("minecraft:entity_type",))
            if r:
                return r
        return first_item(cond.get("item", ""))
    if tid == 36:
        return first_str(cond.get("loot_tables") or cond.get("loot_table") or "")
    if tid in (37, 41, 48):
        for k in ("entity", "victims"):
            if k in cond:
                r = find_key_deep(cond[k], ("minecraft:entity_type",))
                if r:
                    return r
        return ""
    return ""


def w_str16(buf, s):
    b = s.encode("utf-8")
    buf += struct.pack("<H", len(b)) + b


def main():
    with zipfile.ZipFile(JAR_PATH) as z:
        adv_files = sorted(
            n for n in z.namelist()
            if n.startswith("data/minecraft/advancement/") and n.endswith(".json")
        )
        raw = bytearray(struct.pack("<i", len(adv_files)))
        for fn in adv_files:
            rel = fn[len("data/minecraft/advancement/"):-5]
            aid = f"minecraft:{rel}"
            doc = json.loads(z.read(fn))
            par = doc.get("parent", "") or ""
            tab_name = rel.split("/", 1)[0]
            tab = TAB_MAP.get(tab_name, 5)
            frame = FRAME_MAP.get((doc.get("display") or {}).get("frame", "task"), 0)
            rew = doc.get("rewards") or {}
            rxp = int(rew.get("experience", 0))
            recs = list(rew.get("recipes") or [])
            loots = list(rew.get("loot") or [])
            crit_dict = doc.get("criteria") or {}
            crit_names = list(crit_dict.keys())
            crit_idx = {cn: i for i, cn in enumerate(crit_names)}

            w_str16(raw, aid)
            w_str16(raw, par)
            raw += struct.pack("<BBi", tab, frame, rxp)
            raw += struct.pack("<H", len(recs))
            for r in recs:
                w_str16(raw, r)
            raw += struct.pack("<H", len(loots))
            for l in loots:
                w_str16(raw, l)
            raw += struct.pack("<H", len(crit_names))
            for cn in crit_names:
                cobj = crit_dict[cn]
                trig = cobj.get("trigger", "")
                tid = TRIG_MAP.get(trig, 0)
                cond = extract_cond_target(tid, cobj.get("conditions") or {})
                w_str16(raw, cn)
                raw.append(tid)
                w_str16(raw, cond)
            reqs = doc.get("requirements")
            if not reqs:
                reqs = [[cn] for cn in crit_names]
            raw += struct.pack("<H", len(reqs))
            for grp in reqs:
                raw += struct.pack("<H", len(grp))
                for cn in grp:
                    raw += struct.pack("<H", crit_idx[cn])

    comp = zlib.compress(bytes(raw), 9)
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "wb") as f:
        f.write(comp)
    print(f"Wrote {OUT_PATH} ({len(comp)} B compressed, {len(raw)} B raw, {len(adv_files)} advancements)")


if __name__ == "__main__":
    main()
