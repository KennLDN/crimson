#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate Crimson's structure_loot.blood directly from MC 26.4.1 inner-server-26.4.1.jar
and ref/generated/reports/registries.json.

Covers all 70 official worldgen/structure loot tables:
  - 58 data/minecraft/loot_table/chests/*.json
  -  6 data/minecraft/loot_table/archaeology/*.json
  -  1 data/minecraft/loot_table/pots/*.json
  -  5 data/minecraft/loot_table/spawners/*.json
"""
import json
import struct
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, 'ref', 'inner-server-26.4.1.jar')
REG_PATH = os.path.join(ROOT, 'ref', 'generated', 'reports', 'registries.json')
OUT_PATH = os.path.join(ROOT, 'data', 'tables', 'structure_loot.bin')


def strip_ns(s: str) -> str:
    return s[10:] if s.startswith('minecraft:') else s


def resolve_ench_tag(z: zipfile.ZipFile, tag_ref: str, seen=None) -> list:
    if seen is None:
        seen = set()
    if tag_ref.startswith('#'):
        tag_name = strip_ns(tag_ref[1:])
        if tag_name in seen:
            return []
        seen.add(tag_name)
        path = f'data/minecraft/tags/enchantment/{tag_name}.json'
        if path not in z.namelist():
            return []
        data = json.loads(z.read(path))
        out = []
        for v in data.get('values', []):
            if isinstance(v, dict):
                v = v.get('id', '')
            if v.startswith('#'):
                out.extend(resolve_ench_tag(z, v, seen))
            else:
                out.append(strip_ns(v))
        return out
    return [strip_ns(tag_ref)]


def parse_number_provider(p):
    """Return (kind, a, b):
      kind=0: constant (a=int(val), b=0)
      kind=1: uniform (a=int(min), b=int(max))
      kind=2: binomial (a=int(n), b=int(round(p*10000)))
    """
    if isinstance(p, (int, float)):
        return (0, int(round(p)), 0)
    if isinstance(p, dict):
        t = p.get('type', 'minecraft:constant')
        if t == 'minecraft:constant':
            return (0, int(round(p.get('value', 1))), 0)
        if t == 'minecraft:uniform':
            return (1, int(round(p.get('min', 1))), int(round(p.get('max', 1))))
        if t == 'minecraft:binomial':
            n_val = p.get('n', 1)
            p_val = p.get('p', 0.5)
            if isinstance(n_val, dict):
                n_val = n_val.get('value', 1)
            if isinstance(p_val, dict):
                p_val = p_val.get('value', 0.5)
            return (2, int(round(n_val)), int(round(float(p_val) * 10000)))
    return (0, 1, 0)


def parse_float_range_x10000(p):
    if isinstance(p, (int, float)):
        v = int(round(float(p) * 10000))
        return (v, v)
    if isinstance(p, dict):
        t = p.get('type', 'minecraft:constant')
        if t == 'minecraft:uniform':
            return (int(round(float(p.get('min', 0.0)) * 10000)),
                    int(round(float(p.get('max', 1.0)) * 10000)))
        if t == 'minecraft:constant':
            v = int(round(float(p.get('value', 0.0)) * 10000))
            return (v, v)
    return (0, 10000)


# Item category bitmasks for Vanilla enchantment compatibility
CAT_SWORD = 1 << 0
CAT_AXE = 1 << 1
CAT_PICKAXE = 1 << 2
CAT_SHOVEL = 1 << 3
CAT_HOE = 1 << 4
CAT_HELMET = 1 << 5
CAT_CHEST = 1 << 6
CAT_LEGS = 1 << 7
CAT_BOOTS = 1 << 8
CAT_BOW = 1 << 9
CAT_CROSSBOW = 1 << 10
CAT_FISHING = 1 << 11
CAT_TRIDENT = 1 << 12
CAT_MACE = 1 << 13
CAT_SPEAR = 1 << 14
CAT_SHEARS_ETC = 1 << 15
CAT_BOOK = 1 << 16

CAT_ARMOR = CAT_HELMET | CAT_CHEST | CAT_LEGS | CAT_BOOTS
CAT_MINING = CAT_PICKAXE | CAT_SHOVEL | CAT_AXE | CAT_HOE
CAT_DURABILITY = (CAT_SWORD | CAT_AXE | CAT_PICKAXE | CAT_SHOVEL | CAT_HOE
                  | CAT_ARMOR | CAT_BOW | CAT_CROSSBOW | CAT_FISHING
                  | CAT_TRIDENT | CAT_MACE | CAT_SPEAR | CAT_SHEARS_ETC)

SUPPORTED_TAG_MASK = {
    '#minecraft:enchantable/head_armor': CAT_HELMET,
    '#minecraft:enchantable/chest_armor': CAT_CHEST,
    '#minecraft:enchantable/leg_armor': CAT_LEGS,
    '#minecraft:enchantable/foot_armor': CAT_BOOTS,
    '#minecraft:enchantable/armor': CAT_ARMOR,
    '#minecraft:enchantable/equippable': CAT_ARMOR,
    '#minecraft:enchantable/weapon': CAT_SWORD | CAT_AXE | CAT_MACE | CAT_SPEAR,
    '#minecraft:enchantable/sharp_weapon': CAT_SWORD | CAT_AXE | CAT_SPEAR,
    '#minecraft:enchantable/melee_weapon': CAT_SWORD | CAT_SPEAR,
    '#minecraft:enchantable/fire_aspect': CAT_SWORD | CAT_MACE | CAT_SPEAR,
    '#minecraft:enchantable/sweeping': CAT_SWORD,
    '#minecraft:enchantable/mining': CAT_MINING,
    '#minecraft:enchantable/mining_loot': CAT_MINING,
    '#minecraft:enchantable/bow': CAT_BOW,
    '#minecraft:enchantable/crossbow': CAT_CROSSBOW,
    '#minecraft:enchantable/fishing': CAT_FISHING,
    '#minecraft:enchantable/trident': CAT_TRIDENT,
    '#minecraft:enchantable/mace': CAT_MACE,
    '#minecraft:enchantable/lunge': CAT_SPEAR,
    '#minecraft:enchantable/durability': CAT_DURABILITY,
    '#minecraft:enchantable/vanishing': CAT_DURABILITY,
}

EXCL_GROUP_MAP = {
    '#minecraft:exclusive_set/armor': 1,
    '#minecraft:exclusive_set/boots': 2,
    '#minecraft:exclusive_set/bow': 3,
    '#minecraft:exclusive_set/crossbow': 4,
    '#minecraft:exclusive_set/damage': 5,
    '#minecraft:exclusive_set/mining': 6,
    '#minecraft:exclusive_set/riptide': 7,
}


def item_category_and_stats(name: str):
    """Return (cat_mask, max_damage, enchantability) for an item name (no namespace)."""
    if name == 'book' or name == 'enchanted_book':
        return (CAT_BOOK, 0, 1)
    if name == 'bow':
        return (CAT_BOW, 384, 1)
    if name == 'crossbow':
        return (CAT_CROSSBOW, 465, 1)
    if name == 'fishing_rod':
        return (CAT_FISHING, 64, 1)
    if name == 'trident':
        return (CAT_TRIDENT, 250, 1)
    if name == 'mace':
        return (CAT_MACE, 500, 15)
    if name == 'shield':
        return (CAT_SHEARS_ETC, 336, 0)
    if name == 'shears':
        return (CAT_SHEARS_ETC, 238, 0)
    if name == 'flint_and_steel':
        return (CAT_SHEARS_ETC, 64, 0)
    if name == 'elytra':
        return (CAT_SHEARS_ETC, 432, 0)
    if name == 'brush':
        return (CAT_SHEARS_ETC, 64, 0)
    if name == 'turtle_helmet':
        return (CAT_HELMET, 275, 9)

    mat_tool_dur = {
        'wooden': (59, 15),
        'stone': (131, 5),
        'copper': (190, 13),
        'iron': (250, 14),
        'golden': (32, 22),
        'diamond': (1561, 10),
        'netherite': (2031, 15),
    }
    mat_armor_dur = {
        'leather': ((55, 80, 75, 65), 15),
        'copper': ((121, 176, 165, 143), 8),
        'chainmail': ((165, 240, 225, 195), 12),
        'iron': ((165, 240, 225, 195), 9),
        'golden': ((77, 112, 105, 91), 25),
        'diamond': ((363, 528, 495, 429), 10),
        'netherite': ((407, 592, 555, 481), 15),
    }
    for mat, (dur, ench) in mat_tool_dur.items():
        if name == f'{mat}_sword':
            return (CAT_SWORD, dur, ench)
        if name == f'{mat}_axe':
            return (CAT_AXE, dur, ench)
        if name == f'{mat}_pickaxe':
            return (CAT_PICKAXE, dur, ench)
        if name == f'{mat}_shovel':
            return (CAT_SHOVEL, dur, ench)
        if name == f'{mat}_hoe':
            return (CAT_HOE, dur, ench)
        if name == f'{mat}_spear':
            return (CAT_SPEAR, dur, ench)
    for mat, ((hd, cd, ld, bd), ench) in mat_armor_dur.items():
        if name == f'{mat}_helmet':
            return (CAT_HELMET, hd, ench)
        if name == f'{mat}_chestplate':
            return (CAT_CHEST, cd, ench)
        if name == f'{mat}_leggings':
            return (CAT_LEGS, ld, ench)
        if name == f'{mat}_boots':
            return (CAT_BOOTS, bd, ench)
    return (0, 0, 0)


def main():
    with open(REG_PATH) as f:
        regs = json.load(f)

    item_reg = {k: v['protocol_id'] for k, v in regs['minecraft:item']['entries'].items()}
    potion_reg = {k: v['protocol_id'] for k, v in regs['minecraft:potion']['entries'].items()}
    effect_reg = {k: v['protocol_id'] for k, v in regs['minecraft:mob_effect']['entries'].items()}

    with zipfile.ZipFile(JAR_PATH) as z:
        ench_files = sorted(
            n for n in z.namelist()
            if n.startswith('data/minecraft/enchantment/') and n.endswith('.json')
        )
        ench_id_by_name = {}
        ench_meta = []
        on_random_loot = set(resolve_ench_tag(z, '#minecraft:on_random_loot'))
        in_table_set = set(resolve_ench_tag(z, '#minecraft:in_enchanting_table'))

        for idx, ep in enumerate(ench_files):
            nm = ep.split('/')[-1][:-5]
            ench_id_by_name[nm] = idx
            d = json.loads(z.read(ep))
            excl = EXCL_GROUP_MAP.get(d.get('exclusive_set', ''), 0)
            supp = SUPPORTED_TAG_MASK.get(d.get('supported_items', ''), 0)
            ench_meta.append({
                'id': idx,
                'name': nm,
                'max_level': int(d['max_level']),
                'weight': int(d['weight']),
                'min_base': int(d['min_cost']['base']),
                'min_step': int(d['min_cost']['per_level_above_first']),
                'max_base': int(d['max_cost']['base']),
                'max_step': int(d['max_cost']['per_level_above_first']),
                'excl': excl,
                'supp': supp,
                'on_random_loot': 1 if nm in on_random_loot else 0,
                'in_table': 1 if nm in in_table_set else 0,
            })

        table_paths = []
        for cat in ('chests', 'archaeology', 'pots', 'spawners'):
            table_paths.extend(sorted(
                n for n in z.namelist()
                if n.startswith(f'data/minecraft/loot_table/{cat}/') and n.endswith('.json')
            ))
        assert len(table_paths) == 70, f'Expected 70 tables, got {len(table_paths)}'

        table_names = [
            p[len('data/minecraft/loot_table/'):-len('.json')]
            for p in table_paths
        ]
        table_idx_by_name = {nm: i for i, nm in enumerate(table_names)}

        tbl_pool_off = []
        tbl_pool_len = []
        pool_data = []   # 10 ints per pool
        entry_data = []  # 6 ints per entry
        mod_data = []    # 5 ints per modifier
        stew_data = []   # 3 ints per stew effect
        ench_opt_data = []

        map_dest_ids = {}
        map_deco_ids = {}
        all_used_items = {}
        table_valid_items = {}
        table_nested_refs = {}

        def add_modifiers(mods_raw):
            if mods_raw is None:
                return (0, 0)
            mods = mods_raw if isinstance(mods_raw, list) else [mods_raw]
            start = len(mod_data) // 5
            count = 0
            for m in mods:
                mt = m.get('type', '')
                if mt == 'minecraft:set_count':
                    rk, ra, rb = parse_number_provider(m.get('count', 1))
                    add_flag = 1 if m.get('add', False) else 0
                    mod_data.extend([1, rk, ra, rb, add_flag])
                    count += 1
                elif mt == 'minecraft:set_damage':
                    lo, hi = parse_float_range_x10000(m.get('damage', 1.0))
                    add_flag = 1 if m.get('add', False) else 0
                    mod_data.extend([2, lo, hi, add_flag, 0])
                    count += 1
                elif mt == 'minecraft:set_potion':
                    pid = potion_reg[m['id']]
                    mod_data.extend([3, pid, 0, 0, 0])
                    count += 1
                elif mt == 'minecraft:set_stew_effect':
                    s_off = len(stew_data) // 3
                    effs = m.get('effects', [])
                    for ef in effs:
                        eid = effect_reg[ef['type']]
                        _, dlo, dhi = parse_number_provider(ef.get('duration', 5))
                        if dhi == 0 and isinstance(ef.get('duration'), (int, float)):
                            dhi = dlo
                        stew_data.extend([eid, dlo, max(dlo, dhi)])
                    mod_data.extend([4, s_off, len(effs), 0, 0])
                    count += 1
                elif mt == 'minecraft:set_ominous_bottle_amplifier':
                    rk, ra, rb = parse_number_provider(m.get('amplifier', 0))
                    if rk == 0:
                        rb = ra
                    mod_data.extend([5, ra, rb, 0, 0])
                    count += 1
                elif mt == 'minecraft:set_instrument':
                    mod_data.extend([6, 1, 4, 0, 0])
                    count += 1
                elif mt == 'minecraft:enchant_randomly':
                    opts = m.get('options', '#minecraft:on_random_loot')
                    if opts == '#minecraft:on_random_loot':
                        mod_data.extend([7, -1, 0, 0, 0])
                    else:
                        e_off = len(ench_opt_data)
                        if isinstance(opts, str):
                            elist = resolve_ench_tag(z, opts)
                        elif isinstance(opts, list):
                            elist = []
                            for o in opts:
                                elist.extend(resolve_ench_tag(z, o))
                        else:
                            elist = []
                        eids = [ench_id_by_name[x] for x in elist if x in ench_id_by_name]
                        ench_opt_data.extend(eids)
                        mod_data.extend([7, e_off, len(eids), 0, 0])
                    count += 1
                elif mt == 'minecraft:enchant_with_levels':
                    rk, ra, rb = parse_number_provider(m.get('levels', 30))
                    if rk == 0:
                        rb = ra
                    allow_treasure = 1 if m.get('options', '#minecraft:on_random_loot') == '#minecraft:on_random_loot' else 0
                    mod_data.extend([8, ra, rb, allow_treasure, 0])
                    count += 1
                elif mt == 'minecraft:set_enchantments':
                    for ek, ev in m.get('enchantments', {}).items():
                        eid = ench_id_by_name[strip_ns(ek)]
                        _, lvl, _ = parse_number_provider(ev)
                        mod_data.extend([9, eid, lvl, 0, 0])
                        count += 1
                elif mt == 'minecraft:exploration_map':
                    dest = m.get('destination', '')
                    deco = m.get('decoration', '')
                    zoom = int(m.get('zoom', 2))
                    if dest not in map_dest_ids:
                        map_dest_ids[dest] = len(map_dest_ids)
                    if deco not in map_deco_ids:
                        map_deco_ids[deco] = len(map_deco_ids)
                    mod_data.extend([10, map_dest_ids[dest], map_deco_ids[deco], zoom, 0])
                    count += 1
                elif mt in ('minecraft:filtered', 'minecraft:set_name', 'minecraft:discard'):
                    pass
            return (start, count)

        for tidx, (tpath, tname) in enumerate(zip(table_paths, table_names)):
            d = json.loads(z.read(tpath))
            pools = d.get('pools', [])
            p_start = len(pool_data) // 10
            tbl_pool_off.append(p_start)
            tbl_pool_len.append(len(pools))
            table_valid_items[tidx] = set()
            table_nested_refs[tidx] = set()

            for p in pools:
                rk, ra, rb = parse_number_provider(p.get('rolls', 1))
                br = p.get('bonus_rolls', 0)
                br_x100 = int(round(float(br) * 100)) if isinstance(br, (int, float)) else 0
                chance_x10000 = 10000
                cond = p.get('condition')
                if isinstance(cond, dict) and cond.get('type') == 'minecraft:random_chance':
                    chance_x10000 = int(round(float(cond.get('chance', 1.0)) * 10000))
                pmod_off, pmod_len = add_modifiers(p.get('modifier'))

                entries = p.get('entries', [])
                e_start = len(entry_data) // 6
                for e in entries:
                    et = e.get('type', 'minecraft:empty')
                    weight = int(e.get('weight', 1))
                    quality = int(e.get('quality', 0))
                    emod_off, emod_len = add_modifiers(e.get('modifier'))
                    if et == 'minecraft:item':
                        iname = e['name']
                        iid = item_reg[iname]
                        all_used_items[iid] = strip_ns(iname)
                        table_valid_items[tidx].add(iid)
                        if iid == item_reg['minecraft:book']:
                            table_valid_items[tidx].add(item_reg['minecraft:enchanted_book'])
                        entry_data.extend([0, iid, weight, quality, emod_off, emod_len])
                    elif et == 'minecraft:empty':
                        entry_data.extend([1, 0, weight, quality, emod_off, emod_len])
                    elif et == 'minecraft:loot_table':
                        ref = strip_ns(e['value'])
                        ref_idx = table_idx_by_name[ref]
                        table_nested_refs[tidx].add(ref_idx)
                        entry_data.extend([2, ref_idx, weight, quality, emod_off, emod_len])
                    else:
                        raise ValueError(f'Unsupported entry type {et} in {tpath}')

                pool_data.extend([rk, ra, rb, br_x100, chance_x10000, e_start, len(entries), pmod_off, pmod_len, 0])

        for _ in range(3):
            for tidx in range(70):
                for child in table_nested_refs[tidx]:
                    table_valid_items[tidx].update(table_valid_items[child])

        book_id = item_reg['minecraft:book']
        ench_book_id = item_reg['minecraft:enchanted_book']
        heart_of_sea_id = item_reg['minecraft:heart_of_the_sea']
        susp_stew_id = item_reg['minecraft:suspicious_stew']
        ominous_bottle_id = item_reg['minecraft:ominous_bottle']
        goat_horn_id = item_reg['minecraft:goat_horn']
        buried_map_id = item_reg['minecraft:buried_treasure_map']
        potion_item_id = item_reg['minecraft:potion']

        item_stats_rows = []
        for iid, iname in sorted(all_used_items.items()):
            cat, dur, ench = item_category_and_stats(iname)
            if cat != 0 or dur != 0 or ench != 0:
                item_stats_rows.append((iid, cat, dur, ench, iname))

        valid_off, valid_len, valid_flat = [], [], []
        for tidx in range(len(table_names)):
            s = sorted(table_valid_items[tidx])
            valid_off.append(len(valid_flat))
            valid_len.append(len(s))
            valid_flat.extend(s)
        all_ints = (
            [e['max_level'] for e in ench_meta]
            + [e['weight'] for e in ench_meta]
            + [e['min_base'] for e in ench_meta]
            + [e['min_step'] for e in ench_meta]
            + [e['max_base'] for e in ench_meta]
            + [e['max_step'] for e in ench_meta]
            + [e['excl'] for e in ench_meta]
            + [e['supp'] for e in ench_meta]
            + [e['on_random_loot'] for e in ench_meta]
            + [e['in_table'] for e in ench_meta]
            + tbl_pool_off
            + tbl_pool_len
            + pool_data
            + entry_data
            + mod_data
            + stew_data
            + ench_opt_data
            + valid_off
            + valid_len
            + valid_flat
        )
        os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
        with open(OUT_PATH, 'wb') as f:
            f.write(struct.pack('<' + str(len(all_ints)) + 'i', *all_ints))
        print(f'Wrote {OUT_PATH} ({len(all_ints) * 4} B, {len(table_names)} tables)')


if __name__ == '__main__':
    main()
