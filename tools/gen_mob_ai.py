#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate data/tables/mob_ai.bin and data/tables/mob_trades.bin from MC 26.4.1 server JAR."""
import json
import os
import struct
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, "ref", "inner-server-26.4.1.jar")
REG_PATH = os.path.join(ROOT, "ref", "generated", "reports", "registries.json")
OUT_AI = os.path.join(ROOT, "data", "tables", "mob_ai.bin")
OUT_TRADES = os.path.join(ROOT, "data", "tables", "mob_trades.bin")

MOB_CATEGORIES = [
    ("monster", 70, 0, 128, 32),
    ("creature", 10, 3, 128, 32),
    ("ambient", 15, 1, 128, 32),
    ("axolotls", 5, 1, 128, 32),
    ("underground_water_creature", 5, 1, 128, 32),
    ("water_creature", 5, 1, 128, 32),
    ("water_ambient", 20, 1, 64, 32),
    ("misc", -1, 3, 128, 32),
]
CAT_INDEX = {c[0]: i for i, c in enumerate(MOB_CATEGORIES)}

GOSSIP_TYPES = [
    ("major_negative", -5, 100, 10, 10),
    ("minor_negative", -1, 200, 20, 20),
    ("minor_positive", 1, 25, 1, 5),
    ("major_positive", 5, 20, 0, 20),
    ("trading", 1, 25, 2, 20),
]


def w_str16(buf, s):
    b = s.encode("utf-8")
    buf += struct.pack("<H", len(b)) + b


def strip_ns(s):
    return s[10:] if s.startswith("minecraft:") else s


def parse_count(c):
    if isinstance(c, int):
        return c, c
    if isinstance(c, float):
        return int(c), int(c)
    if isinstance(c, dict):
        t = c.get("type", "")
        if "uniform" in t:
            return int(c.get("min_inclusive", c.get("min", 1))), int(c.get("max_inclusive", c.get("max", 1)))
        if "value" in c:
            v = int(c["value"])
            return v, v
    return 1, 1


def main():
    with open(REG_PATH) as f:
        reg = json.load(f)
    ent_reg = {k: v["protocol_id"] for k, v in reg["minecraft:entity_type"]["entries"].items()}
    item_reg = {k: v["protocol_id"] for k, v in reg["minecraft:item"]["entries"].items()}

    with zipfile.ZipFile(JAR_PATH) as z:
        # 1. mob_ai.bin
        out = bytearray()
        out.append(len(MOB_CATEGORIES))
        for nm, mpc, fl, dd, ndd in MOB_CATEGORIES:
            w_str16(out, nm)
            out += struct.pack("<iBii", mpc, fl, dd, ndd)

        out.append(len(GOSSIP_TYPES))
        for nm, w, mv, dpd, dpt in GOSSIP_TYPES:
            w_str16(out, nm)
            out += struct.pack("<iiii", w, mv, dpd, dpt)

        biome_files = sorted(
            n for n in z.namelist()
            if n.startswith("data/minecraft/worldgen/biome/") and n.endswith(".json")
        )
        out += struct.pack("<H", len(biome_files))
        for fn in biome_files:
            bname = fn[len("data/minecraft/worldgen/biome/"):-5]
            doc = json.loads(z.read(fn))
            attrs = doc.get("attributes") or {}
            prob_raw = attrs.get("minecraft:gameplay/creature_world_gen_spawn_probability", doc.get("creature_spawn_probability", 0.1))
            prob = float(prob_raw["argument"]) if isinstance(prob_raw, dict) else float(prob_raw)
            nms = attrs.get("minecraft:gameplay/natural_mob_spawns") or {}
            spawners = (nms.get("argument") or {}).get("spawns_by_category", doc.get("spawners", {}))
            entries = []
            for cat_name, _, _, _, _ in MOB_CATEGORIES:
                cid = CAT_INDEX[cat_name]
                for sp in spawners.get(cat_name, []):
                    eid = ent_reg.get(sp["type"], 0)
                    wt = int(sp.get("weight", 1))
                    if "count" in sp:
                        mn, mx = parse_count(sp["count"])
                    else:
                        mn = int(sp.get("minCount", 1))
                        mx = int(sp.get("maxCount", 1))
                    entries.append((cid, eid, wt, mn, mx))
            w_str16(out, bname)
            out += struct.pack("<fH", prob, len(entries))
            for cid, eid, wt, mn, mx in entries:
                out += struct.pack("<BHHBB", cid, eid, wt, mn, mx)

        os.makedirs(os.path.dirname(OUT_AI), exist_ok=True)
        with open(OUT_AI, "wb") as f:
            f.write(out)
        print(f"Wrote {OUT_AI} ({len(out)} B, {len(biome_files)} biomes)")

        # 2. mob_trades.bin
        trade_files = sorted(
            n for n in z.namelist()
            if n.startswith("data/minecraft/villager_trade/") and n.endswith(".json")
        )
        trade_idx = {}
        tout = bytearray(struct.pack("<H", len(trade_files)))
        for idx, fn in enumerate(trade_files):
            tname = fn[len("data/minecraft/villager_trade/"):-5]
            trade_idx[tname] = idx
            trade_idx["minecraft:" + tname] = idx
            doc = json.loads(z.read(fn))
            wa = doc.get("wants") or {}
            wb = doc.get("additional_wants") or {}
            gv = doc.get("gives") or {}
            wa_id = item_reg.get(wa.get("id", ""), 0)
            wa_min, wa_max = parse_count(wa.get("count", 1))
            wb_id = item_reg.get(wb.get("id", ""), 0) if wb else 0
            wb_min, wb_max = parse_count(wb.get("count", 0)) if wb else (0, 0)
            gv_id = item_reg.get(gv.get("id", ""), 0)
            gv_cnt = int(gv.get("count", 1)) if isinstance(gv.get("count", 1), (int, float)) else 1
            max_uses = int(doc.get("max_uses", 12))
            xp = int(doc.get("xp", 1))
            flags = 0
            if doc.get("given_item_modifiers"):
                flags |= 1
            if doc.get("merchant_predicate"):
                flags |= 2
            pm = float(doc.get("reputation_discount", 0.05))
            tout += struct.pack(
                "<HBBHBBHBBBBfB",
                wa_id, wa_min, wa_max,
                wb_id, wb_min, wb_max,
                gv_id, gv_cnt, max_uses, xp, flags, pm, 0,
            )

        def resolve_trade_tag(ref, seen=None):
            if seen is None:
                seen = set()
            if isinstance(ref, list):
                res = []
                for x in ref:
                    res.extend(resolve_trade_tag(x, seen))
                return res
            if ref.startswith("#"):
                tpath = f"data/minecraft/tags/villager_trade/{strip_ns(ref[1:])}.json"
                if tpath in seen:
                    return []
                seen.add(tpath)
                tdoc = json.loads(z.read(tpath))
                res = []
                for v in tdoc.get("values", []):
                    val = v["id"] if isinstance(v, dict) else v
                    res.extend(resolve_trade_tag(val, seen))
                return res
            return [strip_ns(ref)]

        set_files = sorted(
            n for n in z.namelist()
            if n.startswith("data/minecraft/trade_set/") and n.endswith(".json")
        )
        tout += struct.pack("<H", len(set_files))
        members = []
        for fn in set_files:
            sname = fn[len("data/minecraft/trade_set/"):-5]
            doc = json.loads(z.read(fn))
            amin, amax = parse_count(doc.get("amount", 2))
            dup = 1 if doc.get("allow_duplicates", False) else 0
            tlist = resolve_trade_tag(doc.get("trades", []))
            moff = len(members)
            for tn in tlist:
                members.append(trade_idx[tn])
            w_str16(tout, sname)
            tout += struct.pack("<BBBHH", amin, amax, dup, moff, len(tlist))
        tout += struct.pack("<I", len(members))
        for m in members:
            tout += struct.pack("<H", m)

        with open(OUT_TRADES, "wb") as f:
            f.write(tout)
        print(f"Wrote {OUT_TRADES} ({len(tout)} B, {len(trade_files)} trades, {len(set_files)} sets, {len(members)} members)")


if __name__ == "__main__":
    main()
