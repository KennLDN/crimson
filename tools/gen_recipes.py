#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate data/tables/recipe_tables.bin from MC 26.4.1 inner JAR + java_facts.json."""
import json, os, struct, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, "ref", "inner-server-26.4.1.jar")
REG_PATH = os.path.join(ROOT, "ref", "generated", "reports", "registries.json")
FACTS_PATH = os.path.join(ROOT, "ref", "java_facts.json")
OUT_PATH = os.path.join(ROOT, "data", "tables", "recipe_tables.bin")

DYE_RGB = [
    0xF9FFFE, 0xF9801D, 0xC74EBD, 0x3AB3DA,
    0xFED83D, 0x80C71F, 0xF38BAA, 0x474F52,
    0x9D9D97, 0x169C9C, 0x8932B8, 0x3C44AA,
    0x835432, 0x5E7C16, 0xB02E26, 0x1D1D21,
]


def load_tags(zf, prefix):
    raw = {}
    for nm in zf.namelist():
        if nm.startswith(prefix) and nm.endswith(".json"):
            tname = nm[len(prefix):-5]
            d = json.loads(zf.read(nm))
            raw[tname] = [v["id"] if isinstance(v, dict) else v for v in d.get("values", [])]
    resolved = {}
    def res(t, seen=None):
        if t in resolved:
            return resolved[t]
        if seen is None:
            seen = set()
        if t in seen:
            return []
        seen.add(t)
        out = []
        for v in raw.get(t, []):
            if v.startswith("#"):
                sub = v[1:].removeprefix("minecraft:")
                out.extend(res(sub, seen))
            else:
                out.append(v if ":" in v else "minecraft:" + v)
        resolved[t] = out
        return out
    for t in raw:
        res(t)
    return raw, resolved


def main():
    reg = json.load(open(REG_PATH))
    item_entries = reg["minecraft:item"]["entries"]
    item_id = {k: v["protocol_id"] for k, v in item_entries.items()}
    n_items = len(item_entries)

    potion_entries = reg["minecraft:potion"]["entries"]
    potion_id = {k: v["protocol_id"] for k, v in potion_entries.items()}

    facts = json.load(open(FACTS_PATH))
    zf = zipfile.ZipFile(JAR_PATH)

    _, item_tags = load_tags(zf, "data/minecraft/tags/item/")
    ench_raw_tags, ench_tags = load_tags(zf, "data/minecraft/tags/enchantment/")

    trim_patterns = sorted(
        "minecraft:" + n[len("data/minecraft/trim_pattern/"):-5]
        for n in zf.namelist()
        if n.startswith("data/minecraft/trim_pattern/") and n.endswith(".json")
    )
    trim_pid = {k: i for i, k in enumerate(trim_patterns)}

    enchs = sorted(
        "minecraft:" + n[len("data/minecraft/enchantment/"):-5]
        for n in zf.namelist()
        if n.startswith("data/minecraft/enchantment/") and n.endswith(".json")
    )
    ench_idx = {k: i for i, k in enumerate(enchs)}

    # Ingredient table (deduplicated sorted item ID lists)
    ing_list = []
    ing_map = {}

    def intern_items(ids):
        key = tuple(sorted(set(x for x in ids if x is not None)))
        if not key:
            return 65535
        if key not in ing_map:
            ing_map[key] = len(ing_list)
            ing_list.append(key)
        return ing_map[key]

    def resolve_ing(obj):
        if obj is None:
            return 65535
        if isinstance(obj, str):
            if obj.startswith("#"):
                t = obj[1:].removeprefix("minecraft:")
                return intern_items([item_id[x] for x in item_tags.get(t, []) if x in item_id])
            nm = obj if ":" in obj else "minecraft:" + obj
            return intern_items([item_id[nm]]) if nm in item_id else 65535
        if isinstance(obj, list):
            ids = []
            for el in obj:
                if isinstance(el, str):
                    if el.startswith("#"):
                        t = el[1:].removeprefix("minecraft:")
                        ids.extend(item_id[x] for x in item_tags.get(t, []) if x in item_id)
                    else:
                        nm = el if ":" in el else "minecraft:" + el
                        if nm in item_id:
                            ids.append(item_id[nm])
                elif isinstance(el, dict):
                    if "item" in el:
                        nm = el["item"] if ":" in el["item"] else "minecraft:" + el["item"]
                        if nm in item_id:
                            ids.append(item_id[nm])
                    elif "tag" in el:
                        t = el["tag"].removeprefix("minecraft:")
                        ids.extend(item_id[x] for x in item_tags.get(t, []) if x in item_id)
            return intern_items(ids)
        if isinstance(obj, dict):
            if "item" in obj:
                return resolve_ing(obj["item"])
            if "tag" in obj:
                return resolve_ing("#" + obj["tag"])
        return 65535

    def res_item_cnt(res):
        if isinstance(res, str):
            nm = res if ":" in res else "minecraft:" + res
            return item_id.get(nm, 0), 1
        nm = res.get("id", "minecraft:air")
        if ":" not in nm:
            nm = "minecraft:" + nm
        return item_id.get(nm, 0), int(res.get("count", 1))

    shaped = []
    shapeless = []
    cooking = []
    stonecut = []
    smith_trans = []
    smith_trim = []
    brewing = []
    transmute = []
    dye_recs = []
    banner_dups = []
    brew_reagents = set()

    cook_kind_map = {
        "minecraft:smelting": 0,
        "minecraft:blasting": 1,
        "minecraft:smoking": 2,
        "minecraft:campfire_cooking": 3,
    }

    rec_files = sorted(
        n for n in zf.namelist()
        if n.startswith("data/minecraft/recipe/") and n.endswith(".json")
    )
    for fn in rec_files:
        d = json.loads(zf.read(fn))
        rt = d.get("type", "")
        if rt == "minecraft:crafting_shaped":
            pat = d.get("pattern", [])
            key_map = {k: resolve_ing(v) for k, v in d.get("key", {}).items()}
            h = len(pat)
            w = max((len(r) for r in pat), default=0)
            cells = []
            for r in pat:
                row = r.ljust(w)
                for ch in row:
                    cells.append(65535 if ch == " " else key_map.get(ch, 65535))
            # Check horizontal symmetry
            sym = 1
            for y in range(h):
                for x in range(w // 2):
                    if cells[y * w + x] != cells[y * w + (w - 1 - x)]:
                        sym = 0
                        break
            ri, rc = res_item_cnt(d["result"])
            shaped.append((w, h, sym, rc, ri, cells))
        elif rt == "minecraft:crafting_shapeless":
            ings = [resolve_ing(x) for x in d.get("ingredients", [])]
            ri, rc = res_item_cnt(d["result"])
            shapeless.append((len(ings), rc, ri, ings))
        elif rt in cook_kind_map:
            kind = cook_kind_map[rt]
            ing = resolve_ing(d.get("ingredient"))
            ri, rc = res_item_cnt(d["result"])
            ctime = int(d.get("cookingtime", 200 if kind == 0 else (100 if kind in (1, 2) else 600)))
            exp = float(d.get("experience", 0.0))
            exp_bits = struct.unpack("<I", struct.pack("<f", exp))[0]
            cooking.append((kind, rc, ing, ri, ctime, exp_bits))
        elif rt == "minecraft:stonecutting":
            ing = resolve_ing(d.get("ingredient"))
            ri, rc = res_item_cnt(d["result"])
            stonecut.append((ing, ri, rc))
        elif rt == "minecraft:smithing_transform":
            t = resolve_ing(d.get("template"))
            ba = resolve_ing(d.get("base"))
            ad = resolve_ing(d.get("addition"))
            ri, rc = res_item_cnt(d["result"])
            smith_trans.append((t, ba, ad, ri, rc))
        elif rt == "minecraft:smithing_trim":
            t = resolve_ing(d.get("template"))
            ba = resolve_ing(d.get("base"))
            ad = resolve_ing(d.get("addition"))
            pat_nm = d.get("pattern", "")
            if pat_nm and ":" not in pat_nm:
                pat_nm = "minecraft:" + pat_nm
            smith_trim.append((t, ba, ad, trim_pid.get(pat_nm, 0)))
        elif rt == "minecraft:brewing":
            inp = d.get("input", {})
            reag = d.get("reagent", {})
            out = d.get("output", {})
            in_ing = resolve_ing(inp.get("item"))
            in_pot = 65535
            pc = inp.get("potion_contents")
            if isinstance(pc, dict) and "potions" in pc:
                pnm = pc["potions"]
                if isinstance(pnm, str):
                    if ":" not in pnm:
                        pnm = "minecraft:" + pnm
                    in_pot = potion_id.get(pnm, 65535)
            reag_ing = resolve_ing(reag.get("item"))
            if reag_ing != 65535:
                for x in ing_list[reag_ing]:
                    brew_reagents.add(x)
            out_id, _ = res_item_cnt(out)
            out_pot = 65535
            oc = out.get("components", {}).get("minecraft:potion_contents", {})
            if isinstance(oc, dict) and "potion" in oc:
                pnm = oc["potion"]
                if ":" not in pnm:
                    pnm = "minecraft:" + pnm
                out_pot = potion_id.get(pnm, 65535)
            brewing.append((in_ing, in_pot, reag_ing, out_id, out_pot))
        elif rt == "minecraft:crafting_transmute":
            ii = resolve_ing(d.get("input"))
            mi = resolve_ing(d.get("material"))
            ri, rc = res_item_cnt(d["result"])
            am = 1 if d.get("add_material_count_to_result") else 0
            transmute.append((ii, mi, ri, rc, am))
        elif rt == "minecraft:crafting_dye":
            ti = resolve_ing(d.get("target"))
            di = resolve_ing(d.get("dye"))
            ri, _ = res_item_cnt(d["result"])
            dye_recs.append((ti, di, ri))
        elif rt == "minecraft:crafting_special_bannerduplicate":
            b = d.get("banner", "")
            if b and ":" not in b:
                b = "minecraft:" + b
            if b in item_id:
                banner_dups.append(item_id[b])

    # KeyItems
    keys = [
        resolve_ing("#minecraft:decorated_pot_ingredients"),
        resolve_ing("#minecraft:banners"),
        resolve_ing("#minecraft:dyes"),
        resolve_ing("#minecraft:skulls"),
        item_id["minecraft:book"],
        item_id["minecraft:enchanted_book"],
        item_id["minecraft:written_book"],
        item_id["minecraft:writable_book"],
        item_id["minecraft:paper"],
        item_id["minecraft:gunpowder"],
        item_id["minecraft:firework_rocket"],
        item_id["minecraft:firework_star"],
        item_id["minecraft:arrow"],
        item_id["minecraft:tipped_arrow"],
        item_id["minecraft:lingering_potion"],
        item_id["minecraft:shield"],
        item_id["minecraft:decorated_pot"],
        item_id["minecraft:wet_sponge"],
        item_id["minecraft:bucket"],
        item_id["minecraft:water_bucket"],
        item_id["minecraft:bone_meal"],
    ]

    # ItemBeMeta
    shulkers = set(item_id[x] for x in item_tags.get("shulker_boxes", []) if x in item_id)
    bucket_ids = {item_id["minecraft:bucket"], item_id["minecraft:water_bucket"]}
    item_metas = []
    for iid in range(n_items):
        row = facts["items"][iid]
        ff, ffast, bu, cp, ev, ms, jc, md, rm, dye_id, rep_ids = row
        fl = 0
        if iid in shulkers:
            fl |= 1
        else:
            fl |= 2
        if iid in bucket_ids:
            fl |= 4
        if iid in brew_reagents:
            fl |= 8
        if dye_id > 0:
            fl |= 16
        if cp > 0:
            fl |= 32
        rep_ing = intern_items(rep_ids) if rep_ids else 65535
        rgb = DYE_RGB[dye_id - 1] if dye_id > 0 else 0
        item_metas.append((ff, ffast, bu, cp, ev, ms, jc, fl, md, rm, rep_ing, rgb))

    # Enchantments
    in_table_set = set(ench_tags.get("in_enchanting_table", []))
    curse_set = set(ench_tags.get("curse", []))
    all_mask = (1 << len(enchs)) - 1
    ench_metas = []
    for eid, enm in enumerate(enchs):
        d = json.loads(zf.read("data/minecraft/enchantment/" + enm.removeprefix("minecraft:") + ".json"))
        minl = 1
        maxl = int(d.get("max_level", 1))
        w = int(d.get("weight", 1))
        ac = int(d.get("anvil_cost", 1))
        fl = 0
        if enm in in_table_set:
            fl |= 1
        if enm in curse_set:
            fl |= 2
        minc = d.get("min_cost", {})
        maxc = d.get("max_cost", {})
        minb, minp = int(minc.get("base", 1)), int(minc.get("per_level_above_first", 0))
        maxb, maxp = int(maxc.get("base", 1)), int(maxc.get("per_level_above_first", 0))
        sup = resolve_ing(d.get("supported_items"))
        pri = resolve_ing(d.get("primary_items", d.get("supported_items")))
        cmask = all_mask & ~(1 << eid)
        ex = d.get("exclusive_set")
        if ex:
            ex_list = []
            if isinstance(ex, str):
                if ex.startswith("#"):
                    ex_list = ench_tags.get(ex[1:].removeprefix("minecraft:"), [])
                else:
                    ex_list = [ex if ":" in ex else "minecraft:" + ex]
            elif isinstance(ex, list):
                ex_list = [x if ":" in x else "minecraft:" + x for x in ex]
            for ox in ex_list:
                if ox in ench_idx:
                    cmask &= ~(1 << ench_idx[ox])
        ench_metas.append((minl, maxl, w, ac, fl, minb, minp, maxb, maxp, sup, pri, cmask))

    # in_table_order from tag definition order
    in_table_order = []
    seen_ito = set()
    for nm in ench_tags.get("in_enchanting_table", []):
        if nm in ench_idx and ench_idx[nm] not in seen_ito:
            seen_ito.add(ench_idx[nm])
            in_table_order.append(ench_idx[nm])

    # Serialize binary
    out = bytearray()
    out += struct.pack("<I", len(ing_list))
    for grp in ing_list:
        out += struct.pack("<H", len(grp))
        for x in grp:
            out += struct.pack("<H", x)

    out += struct.pack("<H", len(shaped))
    for w, h, sym, rc, ri, cells in shaped:
        out += struct.pack("<BBBBH", w, h, sym, rc, ri)
        for c in cells:
            out += struct.pack("<H", c)

    out += struct.pack("<H", len(shapeless))
    for ic, rc, ri, ings in shapeless:
        out += struct.pack("<BBH", ic, rc, ri)
        for c in ings:
            out += struct.pack("<H", c)

    out += struct.pack("<H", len(cooking))
    for kind, rc, ing, ri, ct, eb in cooking:
        out += struct.pack("<BBHHHI", kind, rc, ing, ri, ct, eb)

    out += struct.pack("<H", len(stonecut))
    for ing, ri, rc in stonecut:
        out += struct.pack("<HHB", ing, ri, rc)

    out += struct.pack("<H", len(smith_trans))
    for t, ba, ad, ri, rc in smith_trans:
        out += struct.pack("<HHHHB", t, ba, ad, ri, rc)

    out += struct.pack("<H", len(smith_trim))
    for t, ba, ad, pid in smith_trim:
        out += struct.pack("<HHHH", t, ba, ad, pid)

    out += struct.pack("<H", len(brewing))
    for ii, ip, ri, oi, op in brewing:
        out += struct.pack("<HHHHH", ii, ip, ri, oi, op)

    out += struct.pack("<H", len(transmute))
    for ii, mi, ri, rc, am in transmute:
        out += struct.pack("<HHHBB", ii, mi, ri, rc, am)

    out += struct.pack("<H", len(dye_recs))
    for ti, di, ri in dye_recs:
        out += struct.pack("<HHH", ti, di, ri)

    out += struct.pack("<H", len(banner_dups))
    for bd in banner_dups:
        out += struct.pack("<H", bd)

    for k in keys:
        out += struct.pack("<H", k)

    out += struct.pack("<H", len(item_metas))
    for rec in item_metas:
        out += struct.pack("<HHBBBBBBHHHI", *rec)

    out += struct.pack("<H", len(ench_metas))
    for rec in ench_metas:
        out += struct.pack("<BBBBBhhhhHHQ", *rec)

    out += struct.pack("<H", len(in_table_order))
    for x in in_table_order:
        out.append(x)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "wb") as f:
        f.write(out)
    print(f"Wrote {OUT_PATH} ({len(out)} B: ings={len(ing_list)}, shaped={len(shaped)}, shapeless={len(shapeless)}, cook={len(cooking)}, sc={len(stonecut)}, brew={len(brewing)}, enchs={len(ench_metas)})")


if __name__ == "__main__":
    main()
