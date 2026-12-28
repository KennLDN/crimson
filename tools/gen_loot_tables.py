#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate data/tables/entity_loot.bin and data/tables/loot_tables.bin from MC 26.4.1 inner JAR."""
import json, os, re, struct, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, "ref", "inner-server-26.4.1.jar")
REG_PATH = os.path.join(ROOT, "ref", "generated", "reports", "registries.json")
BLOCKS_PATH = os.path.join(ROOT, "ref", "generated", "reports", "blocks.json")
BLOCK_META_BLOOD = os.path.join(ROOT, "pkgs", "crimson-gameplay", "block_meta.blood")
OUT_ENT = os.path.join(ROOT, "data", "tables", "entity_loot.bin")
OUT_BLK = os.path.join(ROOT, "data", "tables", "loot_tables.bin")


def norm_id(s):
    if not s:
        return ""
    return s if ":" in s else "minecraft:" + s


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
                out.extend(res(v[1:].removeprefix("minecraft:"), seen))
            else:
                out.append(norm_id(v))
        resolved[t] = out
        return out
    for t in raw:
        res(t)
    return resolved


def parse_pname_map():
    m = {}
    if os.path.exists(BLOCK_META_BLOOD):
        for line in open(BLOCK_META_BLOOD):
            mo = re.match(r"\s*pub const PNAME_([A-Z0-9_]+):\s*u8\s*=\s*(\d+)u8", line)
            if mo:
                m[mo.group(1).lower()] = int(mo.group(2))
    return m


def get_cond_list(obj):
    c = obj.get("condition")
    if c is None:
        c = obj.get("conditions")
    if c is None:
        return []
    return c if isinstance(c, list) else [c]


def get_mod_list(obj):
    m = obj.get("modifier")
    if m is None:
        m = obj.get("functions")
    if m is None:
        return []
    return m if isinstance(m, list) else [m]


def load_predicates(zf):
    preds = {}
    for nm in zf.namelist():
        if nm.startswith("data/minecraft/predicate/") and nm.endswith(".json"):
            k = "minecraft:" + nm[len("data/minecraft/predicate/"):-5]
            preds[k] = json.loads(zf.read(nm))
    return preds


def resolve_cond_obj(c, preds):
    if isinstance(c, str):
        return preds.get(norm_id(c), {})
    if isinstance(c, dict) and norm_id(c.get("type") or c.get("condition") or "") == "minecraft:reference":
        return preds.get(norm_id(c.get("name", "")), {})
    return c


# ============================================================================
# 1. Entity Loot DB -> data/tables/entity_loot.bin
# ============================================================================
def build_entity_loot(zf, item_id, item_tags, preds):
    ent_files = sorted(
        n for n in zf.namelist()
        if (n.startswith("data/minecraft/loot_table/entities/")
            or n == "data/minecraft/loot_table/gameplay/piglin_bartering.json")
        and n.endswith(".json")
    )
    tbl_names = [n[len("data/minecraft/loot_table/"):-5] for n in ent_files]
    tbl_name_idx = {nm: i for i, nm in enumerate(tbl_names)}

    conds = []
    cond_children = []
    mods = []
    entries = []
    pools = []
    pool_entries = []

    def add_cond(op, a=0, b=0, f0=0.0, f1=0.0, f2=0.0):
        idx = len(conds)
        conds.append((op, a, b, float(f0), float(f1), float(f2)))
        return idx

    def compile_cond(c):
        c = resolve_cond_obj(c, preds)
        if not c or not isinstance(c, dict):
            return 65535
        ct = norm_id(c.get("type") or c.get("condition") or "")
        if ct == "minecraft:killed_by_player":
            return add_cond(2)
        if ct == "minecraft:random_chance":
            ch = c.get("chance", 0.0)
            if isinstance(ch, dict):
                ch = ch.get("value", 0.0)
            return add_cond(5, f0=float(ch))
        if ct == "minecraft:random_chance_with_enchanted_bonus":
            base = float(c.get("unenchanted_chance", 0.0))
            ec = c.get("enchanted_chance", {})
            if isinstance(ec, dict) and ec.get("type") == "minecraft:linear":
                eb = float(ec.get("base", base))
                ep = float(ec.get("per_level_above_first", 0.0))
            else:
                eb, ep = base, 0.0
            return add_cond(6, f0=base, f1=eb, f2=ep)
        if ct == "minecraft:entity_properties":
            pred = c.get("predicate", {})
            if isinstance(pred.get("flags"), dict) and pred["flags"].get("is_on_fire") is True:
                return add_cond(3)
            ts = pred.get("type_specific", {})
            if isinstance(ts, dict) and ts.get("type") == "minecraft:slime":
                sz = ts.get("size", {})
                if isinstance(sz, int):
                    mn = mx = sz
                elif isinstance(sz, dict):
                    mn = int(sz.get("min", 0))
                    mx = int(sz.get("max", 255))
                else:
                    mn, mx = 0, 255
                return add_cond(7, a=mn & 0xFFFF, b=mx & 0xFFFF)
            # Check equipment / weapon enchantments / flags
            return add_cond(11, a=0)
        if ct == "minecraft:damage_source_properties":
            pred = c.get("predicate", {})
            se = pred.get("source_entity", {})
            if isinstance(se, dict) and se.get("type"):
                # e.g., creeper killed by skeleton -> default false unless flagged
                return add_cond(11, a=1)
            return add_cond(11, a=0)
        if ct == "minecraft:all_of":
            kids = [compile_cond(x) for x in c.get("terms", [])]
            st = len(cond_children)
            cond_children.extend(kids)
            return add_cond(8, a=st, b=len(kids))
        if ct == "minecraft:any_of":
            kids = [compile_cond(x) for x in c.get("terms", [])]
            st = len(cond_children)
            cond_children.extend(kids)
            return add_cond(9, a=st, b=len(kids))
        if ct == "minecraft:inverted":
            sub = compile_cond(c.get("term"))
            return add_cond(10, a=sub)
        return add_cond(0)

    def compile_cond_list(clist):
        if not clist:
            return 65535
        if len(clist) == 1:
            return compile_cond(clist[0])
        kids = [compile_cond(x) for x in clist]
        st = len(cond_children)
        cond_children.extend(kids)
        return add_cond(8, a=st, b=len(kids))

    def is_smelts_loot_cond(clist):
        if not clist:
            return False
        s = json.dumps(clist)
        return "smelts_loot" in s or "is_on_fire" in s

    def parse_num_provider(np):
        if isinstance(np, (int, float)):
            return 0, float(np), float(np)
        if isinstance(np, dict):
            nt = norm_id(np.get("type", "minecraft:uniform" if "min" in np else "minecraft:constant"))
            if nt == "minecraft:constant":
                v = float(np.get("value", 1.0))
                return 0, v, v
            if nt == "minecraft:uniform":
                return 1, float(np.get("min", 0.0)), float(np.get("max", 0.0))
            if nt == "minecraft:binomial":
                return 2, float(np.get("n", 0.0)), float(np.get("p", 0.0))
        return 0, 1.0, 1.0

    def compile_mods(flist):
        mo = len(mods)
        for fn in flist or []:
            ft = norm_id(fn.get("type") or fn.get("function") or "")
            clist = get_cond_list(fn)
            if ft == "minecraft:furnace_smelt":
                cidx = add_cond(4) if is_smelts_loot_cond(clist) else compile_cond_list(clist)
                mods.append((2, 0, 0, cidx, 0.0, 0.0, 0))
            elif ft == "minecraft:set_count":
                cidx = compile_cond_list(clist)
                mode, a, b = parse_num_provider(fn.get("count", 1))
                af = 1 if fn.get("add") else 0
                mods.append((0, mode, af, cidx, a, b, 0))
            elif ft == "minecraft:enchanted_count_increase":
                cidx = compile_cond_list(clist)
                _, a, b = parse_num_provider(fn.get("count", 0))
                lim = int(fn.get("limit", 0))
                mods.append((1, 0, 0, cidx, a, b, lim))
            elif ft == "minecraft:enchant_randomly":
                cidx = compile_cond_list(clist)
                mods.append((3, 0, 0, cidx, 0.0, 0.0, 0))
            elif ft == "minecraft:set_ominous_bottle_amplifier":
                cidx = compile_cond_list(clist)
                mods.append((5, 0, 0, cidx, 0.0, 0.0, 0))
        return mo, len(mods) - mo

    def compile_entry(e):
        et = norm_id(e.get("type", ""))
        w = int(e.get("weight", 1))
        cidx = compile_cond_list(get_cond_list(e))
        mo, mc = compile_mods(get_mod_list(e))
        if et == "minecraft:item":
            iid = item_id.get(norm_id(e.get("name", "")), 0)
            idx = len(entries)
            entries.append((0, iid, w, cidx, mo, mc, 0, 0))
            return idx
        if et == "minecraft:empty":
            idx = len(entries)
            entries.append((1, 0, w, cidx, mo, mc, 0, 0))
            return idx
        if et == "minecraft:loot_table":
            val = e.get("value", "")
            sub_idx = 65535
            if isinstance(val, str):
                sub_idx = tbl_name_idx.get(val.removeprefix("minecraft:"), 65535)
            idx = len(entries)
            entries.append((2, sub_idx, w, cidx, mo, mc, 0, 0))
            return idx
        if et == "minecraft:tag":
            idx = len(entries)
            entries.append((3, 0, w, cidx, mo, mc, 0, 0))
            return idx
        if et == "minecraft:alternatives":
            kids = e.get("children", [])
            # Reserve parent slot after or emit children contiguously
            cstart = len(entries)
            # Pre-allocate children contiguous block
            child_slots = [None] * len(kids)
            # First allocate placeholders for direct children
            for k in range(len(kids)):
                entries.append(None)
            for k, ke in enumerate(kids):
                ket = norm_id(ke.get("type", ""))
                kw = int(ke.get("weight", 1))
                kc = compile_cond_list(get_cond_list(ke))
                kmo, kmc = compile_mods(get_mod_list(ke))
                if ket == "minecraft:item":
                    entries[cstart + k] = (0, item_id.get(norm_id(ke.get("name", "")), 0), kw, kc, kmo, kmc, 0, 0)
                elif ket == "minecraft:loot_table":
                    val = ke.get("value", "")
                    sidx = tbl_name_idx.get(val.removeprefix("minecraft:"), 65535) if isinstance(val, str) else 65535
                    entries[cstart + k] = (2, sidx, kw, kc, kmo, kmc, 0, 0)
                elif ket == "minecraft:tag":
                    entries[cstart + k] = (3, 0, kw, kc, kmo, kmc, 0, 0)
                else:
                    entries[cstart + k] = (1, 0, kw, kc, kmo, kmc, 0, 0)
            idx = len(entries)
            entries.append((4, 0, w, cidx, mo, mc, cstart, len(kids)))
            return idx
        idx = len(entries)
        entries.append((1, 0, w, cidx, mo, mc, 0, 0))
        return idx

    tables = []
    for fn, tnm in zip(ent_files, tbl_names):
        d = json.loads(zf.read(fn))
        po = len(pools)
        for pl in d.get("pools", []):
            rm, ra, rb = parse_num_provider(pl.get("rolls", 1))
            ci = compile_cond_list(get_cond_list(pl))
            mo, mc = compile_mods(get_mod_list(pl))
            eo = len(pool_entries)
            for ent in pl.get("entries", []):
                pool_entries.append(compile_entry(ent))
            pools.append((rm, int(round(ra)), int(round(rb)), ci, mo, mc, eo, len(pool_entries) - eo))
        tables.append((tnm, po, len(pools) - po))

    # Smelt map from smelting recipes
    smelt_pairs = {}
    for fn in sorted(zf.namelist()):
        if fn.startswith("data/minecraft/recipe/") and fn.endswith(".json"):
            d = json.loads(zf.read(fn))
            if d.get("type") == "minecraft:smelting":
                ing = d.get("ingredient")
                res = d.get("result", {})
                rnm = norm_id(res["id"] if isinstance(res, dict) else res)
                if rnm not in item_id:
                    continue
                cid = item_id[rnm]
                inms = [ing] if isinstance(ing, str) else (ing if isinstance(ing, list) else [])
                for x in inms:
                    if isinstance(x, str) and not x.startswith("#"):
                        xnm = norm_id(x)
                        if xnm in item_id:
                            smelt_pairs[item_id[xnm]] = cid
    smelt_list = sorted(smelt_pairs.items())
    creeper_discs = sorted(set(item_id[x] for x in item_tags.get("creeper_drop_music_discs", []) if x in item_id))

    out = bytearray()
    out += struct.pack("<H", len(tables))
    for nm, po, pc in tables:
        nb = nm.encode("utf-8")
        out += struct.pack("<H", len(nb)) + nb + struct.pack("<HH", po, pc)
    out += struct.pack("<H", len(pools))
    for rm, ra, rb, ci, mo, mc, eo, ec in pools:
        out += struct.pack("<BhhHHHHH", rm, ra, rb, ci, mo, mc, eo, ec)
    out += struct.pack("<H", len(pool_entries))
    for pe in pool_entries:
        out += struct.pack("<H", pe)
    out += struct.pack("<H", len(entries))
    for k, v, w, ci, mo, mc, cs, cc in entries:
        out += struct.pack("<BHHHHHHH", k, v, w, ci, mo, mc, cs, cc)
    out += struct.pack("<H", len(conds))
    for op, a, b, f0, f1, f2 in conds:
        out += struct.pack("<BHHfff", op, a, b, f0, f1, f2)
    out += struct.pack("<H", len(cond_children))
    for cc in cond_children:
        out += struct.pack("<H", cc)
    out += struct.pack("<H", len(mods))
    for op, md, af, ci, a, b, lim in mods:
        out += struct.pack("<BBBHffh", op, md, af, ci, a, b, lim)
    out += struct.pack("<H", len(smelt_list))
    for ri, ci in smelt_list:
        out += struct.pack("<HH", ri, ci)
    out += struct.pack("<HH", item_id["minecraft:book"], item_id["minecraft:enchanted_book"])
    out += struct.pack("<H", len(creeper_discs))
    for d in creeper_discs:
        out += struct.pack("<H", d)

    os.makedirs(os.path.dirname(OUT_ENT), exist_ok=True)
    with open(OUT_ENT, "wb") as f:
        f.write(out)
    print(f"Wrote {OUT_ENT} ({len(out)} B: tables={len(tables)}, pools={len(pools)}, entries={len(entries)}, conds={len(conds)}, mods={len(mods)})")


# ============================================================================
# 2. Block Loot Tables -> self-describing data/tables/loot_tables.bin ("CLOT")
# ============================================================================
def build_block_loot(zf, reg, item_id, item_tags, blocks_json, pname_map, preds):
    blk_entries = reg["minecraft:block"]["entries"]
    blk_id = {k: v["protocol_id"] for k, v in blk_entries.items()}
    n_blocks = len(blk_entries)

    # Map (block_name, prop_name) -> {val_str: val_idx}
    blk_prop_vals = {}
    for bnm, binfo in blocks_json.items():
        for pname, vals in binfo.get("properties", {}).items():
            blk_prop_vals[(bnm, pname)] = {v: i for i, v in enumerate(vals)}

    shears_id = item_id["minecraft:shears"]
    cluster_picks = sorted(set(item_id[x] for x in item_tags.get("cluster_max_harvestables", []) if x in item_id))

    floats = [0.0]
    float_map = {0.0: 0}
    def intern_float(v):
        v = float(v)
        if v not in float_map:
            float_map[v] = len(floats)
            floats.append(v)
        return float_map[v]

    bonus_floats = []
    conds = [(0, 0, 0, 0)]  # cond 0 = ALWAYS_TRUE
    cond_children = []
    prop_checks = []
    mods = []
    entries = []
    pools = []
    tables = [(0, 0, 0, 0)]  # table 0 = empty

    COMP_BITS = {
        "minecraft:custom_name": 1,
        "minecraft:banner_patterns": 2,
        "minecraft:bees": 4,
        "minecraft:block_state": 8,
        "minecraft:container": 16,
        "minecraft:lock": 32,
        "minecraft:note_block_sound": 64,
        "minecraft:pot_decorations": 128,
        "minecraft:profile": 256,
        "minecraft:ominous_bottle_amplifier": 512,
    }

    def add_cond(op, a=0, b=0, c=0):
        idx = len(conds)
        conds.append((op, a, b, c))
        return idx

    def is_silk_touch_pred(pred):
        s = json.dumps(pred)
        return "minecraft:silk_touch" in s

    def compile_cond(c):
        c = resolve_cond_obj(c, preds)
        if not c or not isinstance(c, dict):
            return 0
        ct = norm_id(c.get("type") or c.get("condition") or "")
        if ct == "minecraft:survives_explosion":
            return add_cond(1)
        if ct == "minecraft:match_tool":
            pred = c.get("predicate", {})
            if is_silk_touch_pred(pred):
                return add_cond(2)
            items = pred.get("items")
            if items == "minecraft:shears" or items == ["minecraft:shears"]:
                return add_cond(3)
            if items == "#minecraft:cluster_max_harvestables":
                return add_cond(4)
            return 0
        if ct == "minecraft:entity_properties":
            return add_cond(5)
        if ct == "minecraft:random_chance":
            ch = c.get("chance", 0.0)
            if isinstance(ch, dict):
                ch = ch.get("value", 0.0)
            return add_cond(6, a=intern_float(ch))
        if ct == "minecraft:table_bonus":
            chs = [float(x) for x in c.get("chances", [1.0])]
            st = len(bonus_floats)
            bonus_floats.extend(chs)
            return add_cond(7, a=st, b=len(chs))
        if ct == "minecraft:block_state_property":
            bnm = norm_id(c.get("block", ""))
            bid = blk_id.get(bnm, 0)
            ps = len(prop_checks)
            for pk, pv in c.get("properties", {}).items():
                pid = pname_map.get(pk, 255)
                vmap = blk_prop_vals.get((bnm, pk), {})
                vidx = vmap.get(str(pv), 0)
                prop_checks.append((pid, vidx))
            return add_cond(8, a=bid, b=ps, c=len(prop_checks) - ps)
        if ct == "minecraft:location_check":
            off_y = int(c.get("offsetY", 0))
            bp = c.get("predicate", {}).get("block", {})
            blks = bp.get("blocks", "")
            bnm = norm_id(blks[0] if isinstance(blks, list) else blks)
            bid = blk_id.get(bnm, 0)
            ps = len(prop_checks)
            for pk, pv in bp.get("state", {}).items():
                pid = pname_map.get(pk, 255)
                vmap = blk_prop_vals.get((bnm, pk), {})
                vidx = vmap.get(str(pv), 0)
                prop_checks.append((pid, vidx))
            sub = add_cond(8, a=bid, b=ps, c=len(prop_checks) - ps)
            return add_cond(9, a=(off_y + 16) & 0xFFFF, b=sub)
        if ct == "minecraft:inverted":
            return add_cond(10, a=compile_cond(c.get("term")))
        if ct == "minecraft:all_of":
            kids = [compile_cond(x) for x in c.get("terms", [])]
            st = len(cond_children)
            cond_children.extend(kids)
            return add_cond(11, a=st, b=len(kids))
        if ct == "minecraft:any_of":
            kids = [compile_cond(x) for x in c.get("terms", [])]
            st = len(cond_children)
            cond_children.extend(kids)
            return add_cond(12, a=st, b=len(kids))
        return 0

    def compile_cond_list(clist):
        if not clist:
            return 0
        if len(clist) == 1:
            return compile_cond(clist[0])
        kids = [compile_cond(x) for x in clist]
        st = len(cond_children)
        cond_children.extend(kids)
        return add_cond(11, a=st, b=len(kids))

    def compile_mods(flist):
        ms = len(mods)
        for fn in flist or []:
            ft = norm_id(fn.get("type") or fn.get("function") or "")
            ci = compile_cond_list(get_cond_list(fn))
            if ft == "minecraft:set_count":
                cnt = fn.get("count", 1)
                add_f = 1 if fn.get("add") else 0
                if isinstance(cnt, (int, float)):
                    mods.append((1, ci, int(round(cnt)) + 64, add_f))
                elif isinstance(cnt, dict):
                    nt = norm_id(cnt.get("type", "minecraft:uniform" if "min" in cnt else "minecraft:constant"))
                    if nt == "minecraft:constant":
                        mods.append((1, ci, int(round(cnt.get("value", 1))) + 64, add_f))
                    elif nt == "minecraft:uniform":
                        mn = int(round(cnt.get("min", 0))) + 64
                        mx = int(round(cnt.get("max", 0))) + 64
                        mods.append((2, ci, mn, (mx << 1) | add_f))
                    elif nt == "minecraft:binomial":
                        n = int(round(cnt.get("n", 0)))
                        p = intern_float(cnt.get("p", 0.0))
                        mods.append((3, ci, (n << 1) | add_f, p))
            elif ft == "minecraft:explosion_decay":
                mods.append((4, ci, 0, 0))
            elif ft == "minecraft:apply_bonus":
                form = norm_id(fn.get("formula", ""))
                params = fn.get("parameters", {})
                if form == "minecraft:ore_drops":
                    mods.append((5, ci, 0, 0))
                elif form == "minecraft:binomial_with_bonus_count":
                    extra = int(params.get("extra", 0))
                    prob = intern_float(params.get("probability", 0.0))
                    mods.append((6, ci, extra, prob))
                elif form == "minecraft:uniform_bonus_count":
                    mult = int(params.get("bonusMultiplier", 1))
                    mods.append((7, ci, mult, 0))
            elif ft == "minecraft:limit_count":
                lim = fn.get("limit", {})
                mn = int(lim.get("min", -1000)) if isinstance(lim, dict) and "min" in lim else -1000
                mx = int(lim.get("max", 1000)) if isinstance(lim, dict) and "max" in lim else 1000
                mods.append((8, ci, mn + 1000, mx + 1000))
            elif ft == "minecraft:copy_components":
                mask = 0
                for inc in fn.get("include", []):
                    mask |= COMP_BITS.get(norm_id(inc), 0)
                mods.append((9, ci, mask, 0))
            elif ft == "minecraft:copy_state":
                props = fn.get("properties", [])
                mods.append((10, ci, len(props), 0))
        return ms, len(mods) - ms

    def compile_entries_block(elist):
        # Allocate children contiguously before/after parents cleanly
        start = len(entries)
        for _ in elist:
            entries.append(None)
        for i, e in enumerate(elist):
            et = norm_id(e.get("type", ""))
            ci = compile_cond_list(get_cond_list(e))
            if et == "minecraft:item":
                iid = item_id.get(norm_id(e.get("name", "")), 0)
                ms, mc = compile_mods(get_mod_list(e))
                entries[start + i] = (1, ci, iid, ms, mc)
            elif et == "minecraft:alternatives":
                kids = e.get("children", [])
                cs, cc = compile_entries_block(kids)
                entries[start + i] = (2, ci, cs, cc, 0)
            elif et == "minecraft:group":
                kids = e.get("children", [])
                cs, cc = compile_entries_block(kids)
                entries[start + i] = (3, ci, cs, cc, 0)
            elif et == "minecraft:sequence":
                kids = e.get("children", [])
                cs, cc = compile_entries_block(kids)
                entries[start + i] = (4, ci, cs, cc, 0)
            elif et == "minecraft:dynamic":
                entries[start + i] = (5, ci, 0, 0, 0)
            else:
                entries[start + i] = (0, ci, 0, 0, 0)
        return start, len(elist)

    blk_table_idx = {}
    blk_files = sorted(
        n for n in zf.namelist()
        if n.startswith("data/minecraft/loot_table/blocks/") and n.endswith(".json")
    )
    for fn in blk_files:
        bname = "minecraft:" + fn[len("data/minecraft/loot_table/blocks/"):-5]
        d = json.loads(zf.read(fn))
        ms, mc = compile_mods(get_mod_list(d))
        pls_data = d.get("pools", [])
        ps = len(pools)
        for pl in pls_data:
            rolls = pl.get("rolls", 1)
            r_int = int(round(rolls)) if isinstance(rolls, (int, float)) else int(round(rolls.get("value", 1)))
            ci = compile_cond_list(get_cond_list(pl))
            pms, pmc = compile_mods(get_mod_list(pl))
            es, ec = compile_entries_block(pl.get("entries", []))
            pools.append((r_int, ci, es, ec, pms, pmc))
        tid = len(tables)
        tables.append((ps, len(pls_data), ms, mc))
        blk_table_idx[bname] = tid

    block_tables = [0] * n_blocks
    for bnm, bid in blk_id.items():
        if bnm in blk_table_idx:
            block_tables[bid] = blk_table_idx[bnm]
        else:
            alt = bnm.replace(":wall_", ":").replace("_wall_", "_")
            if alt != bnm and alt in blk_table_idx:
                block_tables[bid] = blk_table_idx[alt]

    out = bytearray()
    out += struct.pack("<I", 0x544F4C43)  # "CLOT"
    out += struct.pack(
        "<10I",
        len(block_tables), len(tables), len(pools), len(entries),
        len(mods), len(conds), len(cond_children), len(prop_checks),
        len(floats), len(bonus_floats),
    )
    out += struct.pack("<HH", shears_id, len(cluster_picks))
    for x in cluster_picks:
        out += struct.pack("<H", x)
    for x in block_tables:
        out += struct.pack("<H", x)
    for ps, pc, ms, mc in tables:
        out += struct.pack("<HBHB", ps, pc, ms, mc)
    for rolls, ci, es, ec, ms, mc in pools:
        out += struct.pack("<BHHBHB", rolls, ci, es, ec, ms, mc)
    for op, ci, a, b, c in entries:
        out += struct.pack("<BHHHB", op, ci, a, b, c)
    for op, ci, a, b in mods:
        out += struct.pack("<BHHH", op, ci, a, b)
    for op, a, b, c in conds:
        out += struct.pack("<BHHB", op, a, b, c)
    for x in cond_children:
        out += struct.pack("<H", x)
    for pn, val in prop_checks:
        out += struct.pack("<BB", pn, val)
    for v in floats:
        out += struct.pack("<f", v)
    for v in bonus_floats:
        out += struct.pack("<f", v)

    os.makedirs(os.path.dirname(OUT_BLK), exist_ok=True)
    with open(OUT_BLK, "wb") as f:
        f.write(out)
    print(f"Wrote {OUT_BLK} ({len(out)} B: tables={len(tables)}, pools={len(pools)}, entries={len(entries)}, mods={len(mods)}, conds={len(conds)}, floats={len(floats)}, bonus={len(bonus_floats)})")


def main():
    reg = json.load(open(REG_PATH))
    item_id = {k: v["protocol_id"] for k, v in reg["minecraft:item"]["entries"].items()}
    blocks_json = json.load(open(BLOCKS_PATH))
    pname_map = parse_pname_map()
    zf = zipfile.ZipFile(JAR_PATH)
    item_tags = load_tags(zf, "data/minecraft/tags/item/")
    preds = load_predicates(zf)
    build_entity_loot(zf, item_id, item_tags, preds)
    build_block_loot(zf, reg, item_id, item_tags, blocks_json, pname_map, preds)


if __name__ == "__main__":
    main()
