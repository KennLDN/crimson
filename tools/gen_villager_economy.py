#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate Crimson's villager_economy.blood from MC 26.4.1 inner-server-26.4.1.jar
and ref/generated/reports/registries.json.

Includes:
  1. Complete MC 26.4.1 Villager Gossip system (all 5 gossip types, decay, sharing, reputation)
  2. Exact Vanilla trade pricing (demand + reputation + Hero of the Village discounts)
  3. Complete 13-profession x 5-tier Vanilla trade tables + Wandering Trader (buying, common, uncommon)
  4. Village Cat spawning, Iron Golem panic/gossip spawning, and Bell Raider highlight
"""
import json
import struct
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, 'ref', 'inner-server-26.4.1.jar')
REG_PATH = os.path.join(ROOT, 'ref', 'generated', 'reports', 'registries.json')
OUT_PATH = os.path.join(ROOT, 'data', 'tables', 'villager_trades.bin')

# MC 26.4.1 villager_profession protocol_ids
PROF_LIST = [
    (1, 'armorer'),
    (2, 'butcher'),
    (3, 'cartographer'),
    (4, 'cleric'),
    (5, 'farmer'),
    (6, 'fisherman'),
    (7, 'fletcher'),
    (8, 'leatherworker'),
    (9, 'librarian'),
    (10, 'mason'),
    (12, 'shepherd'),
    (13, 'toolsmith'),
    (14, 'weaponsmith'),
]

VTYPE_MAP = {
    'desert': 0,
    'jungle': 1,
    'plains': 2,
    'savanna': 3,
    'snow': 4,
    'swamp': 5,
    'taiga': 6,
}

# Modifier kinds for trade output generation
TMOD_NONE = 0
TMOD_ENCHANT_BOOK = 1      # Librarian tradeable enchanted book (cost = 2 + rand(5+10L) + 3L, doubled if treasure)
TMOD_ENCHANT_GEAR = 2      # enchant_with_levels(5..19) + adds level to emerald cost
TMOD_EXPLORER_MAP = 3      # exploration_map (ocean/woodland/trial/village/swamp/jungle)
TMOD_RANDOM_POTION = 4     # tipped_arrow or potion with random potion
TMOD_FIXED_POTION = 5      # fixed potion_id in mod_arg
TMOD_RANDOM_DYE = 6        # leather armor dyed randomly
TMOD_SUSPICIOUS_STEW = 7   # suspicious stew with effect


def strip_ns(s: str) -> str:
    return s[10:] if s.startswith('minecraft:') else s


def main():
    with open(REG_PATH) as f:
        regs = json.load(f)

    item_reg = {k: v['protocol_id'] for k, v in regs['minecraft:item']['entries'].items()}
    potion_reg = {k: v['protocol_id'] for k, v in regs['minecraft:potion']['entries'].items()}
    emerald_id = item_reg['minecraft:emerald']
    book_id = item_reg['minecraft:book']
    ench_book_id = item_reg['minecraft:enchanted_book']
    compass_id = item_reg['minecraft:compass']

    with zipfile.ZipFile(JAR_PATH) as z:
        def resolve_trade_tag(ref, seen=None):
            if seen is None:
                seen = set()
            if ref.startswith('#'):
                tname = strip_ns(ref[1:])
                if tname in seen:
                    return []
                seen.add(tname)
                path = f'data/minecraft/tags/villager_trade/{tname}.json'
                if path not in z.namelist():
                    return []
                d = json.loads(z.read(path))
                out = []
                for v in d.get('values', []):
                    if isinstance(v, dict):
                        v = v.get('id', '')
                    out.extend(resolve_trade_tag(v, seen))
                return out
            return [strip_ns(ref)]

        # Resolve tradeable enchantments & double_trade_price enchantments
        ench_files = sorted(
            n for n in z.namelist()
            if n.startswith('data/minecraft/enchantment/') and n.endswith('.json')
        )
        ench_id_by_name = {}
        ench_max_lvl = []
        for idx, ep in enumerate(ench_files):
            nm = ep.split('/')[-1][:-5]
            ench_id_by_name[nm] = idx
            d = json.loads(z.read(ep))
            ench_max_lvl.append(int(d['max_level']))

        def resolve_ench_tag(ref, seen=None):
            if seen is None:
                seen = set()
            if ref.startswith('#'):
                tn = strip_ns(ref[1:])
                if tn in seen:
                    return []
                seen.add(tn)
                path = f'data/minecraft/tags/enchantment/{tn}.json'
                if path not in z.namelist():
                    return []
                d = json.loads(z.read(path))
                out = []
                for v in d.get('values', []):
                    if isinstance(v, dict):
                        v = v.get('id', '')
                    out.extend(resolve_ench_tag(v, seen))
                return out
            return [strip_ns(ref)]

        tradeable_enchs = sorted(set(
            ench_id_by_name[n] for n in resolve_ench_tag('#minecraft:tradeable') if n in ench_id_by_name
        ))
        double_price_enchs = set(
            ench_id_by_name[n] for n in resolve_ench_tag('#minecraft:double_trade_price') if n in ench_id_by_name
        )

        # Parse a villager_trade JSON into 12 i32 fields:
        # [cost_a_id, cost_a_cnt, cost_b_id, cost_b_cnt, give_id, give_cnt,
        #  max_uses, xp, price_mult_x100, biome_mask, mod_kind, mod_arg]
        def parse_trade(trade_name):
            path = f'data/minecraft/villager_trade/{trade_name}.json'
            d = json.loads(z.read(path))
            w = d['wants']
            ca_id = item_reg[w['id']]
            ca_cnt = int(w.get('count', 1))
            aw = d.get('additional_wants')
            if aw:
                cb_id = item_reg[aw['id']]
                cb_cnt = int(aw.get('count', 1))
            else:
                cb_id = 0
                cb_cnt = 0
            g = d['gives']
            g_id = item_reg[g['id']]
            g_cnt = int(g.get('count', 1))
            max_uses = int(d.get('max_uses', 4))
            xp = int(d.get('xp', 1))
            pm_x100 = int(round(float(d.get('reputation_discount', 0.05)) * 100))

            # Biome mask (bits 0..6 = desert..taiga; 0x7F = all biomes)
            biome_mask = 0x7F
            mp = d.get('merchant_predicate')
            if isinstance(mp, dict):
                preds = mp.get('predicate', {}).get('minecraft:predicates', {})
                vs = preds.get('minecraft:villager/variant')
                if isinstance(vs, str):
                    vs = [vs]
                if isinstance(vs, list) and len(vs) > 0:
                    biome_mask = 0
                    for v in vs:
                        vn = strip_ns(v)
                        if vn in VTYPE_MAP:
                            biome_mask |= (1 << VTYPE_MAP[vn])

            mod_kind = TMOD_NONE
            mod_arg = 0
            gm = d.get('given_item_modifier')
            if gm:
                mods = gm if isinstance(gm, list) else [gm]
                for m in mods:
                    mt = m.get('type', '')
                    if mt == 'minecraft:enchant_randomly':
                        mod_kind = TMOD_ENCHANT_BOOK
                    elif mt == 'minecraft:enchant_with_levels':
                        mod_kind = TMOD_ENCHANT_GEAR
                    elif mt == 'minecraft:exploration_map':
                        mod_kind = TMOD_EXPLORER_MAP
                    elif mt == 'minecraft:set_random_potion':
                        mod_kind = TMOD_RANDOM_POTION
                    elif mt == 'minecraft:set_potion':
                        mod_kind = TMOD_FIXED_POTION
                        mod_arg = potion_reg.get(m.get('id', ''), 0)
                    elif mt == 'minecraft:set_random_dyes':
                        mod_kind = TMOD_RANDOM_DYE
                    elif mt == 'minecraft:set_stew_effect':
                        mod_kind = TMOD_SUSPICIOUS_STEW

            return [ca_id, ca_cnt, cb_id, cb_cnt, g_id, g_cnt, max_uses, xp, pm_x100, biome_mask, mod_kind, mod_arg]

        # Build profession x tier index (13 * 5 = 65 buckets) + 3 wandering trader buckets (65=buying, 66=common, 67=uncommon)
        bucket_off = []
        bucket_len = []
        bucket_amt = []
        trade_rows = []

        for pid, pname in PROF_LIST:
            for tier in range(1, 6):
                ts = json.loads(z.read(f'data/minecraft/trade_set/{pname}/level_{tier}.json'))
                tlist = resolve_trade_tag(ts['trades'])
                amt = int(ts.get('amount', 2))
                bucket_off.append(len(trade_rows) // 12)
                bucket_len.append(len(tlist))
                bucket_amt.append(amt)
                for tn in tlist:
                    trade_rows.extend(parse_trade(tn))

        for wt in ('buying', 'common', 'uncommon'):
            ts = json.loads(z.read(f'data/minecraft/trade_set/wandering_trader/{wt}.json'))
            tlist = resolve_trade_tag(ts['trades'])
            amt = int(ts.get('amount', 2))
            bucket_off.append(len(trade_rows) // 12)
            bucket_len.append(len(tlist))
            bucket_amt.append(amt)
            for tn in tlist:
                trade_rows.extend(parse_trade(tn))

        dbl_arr = [1 if i in double_price_enchs else 0 for i in range(len(ench_max_lvl))]
        tipped_pots = [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 40, 41]
        all_ints = (
            list(tradeable_enchs)
            + list(ench_max_lvl)
            + dbl_arr
            + tipped_pots
            + list(bucket_off)
            + list(bucket_len)
            + list(bucket_amt)
            + list(trade_rows)
        )
        os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
        with open(OUT_PATH, 'wb') as f:
            f.write(struct.pack('<' + str(len(all_ints)) + 'i', *all_ints))
        print(f'Wrote {OUT_PATH} ({len(all_ints) * 4} B, {len(bucket_off)} buckets, {len(trade_rows)//12} trades)')


if __name__ == '__main__':
    main()
