#!/usr/bin/env python3
"""
Wave 21 Differential Parity Oracle: Official Vanilla 26.4.1 vs Crimson.
Tests 12 everyday Survival world/block/workstation/mob interactions head-to-head:
  W21_01: Lava + Water -> Obsidian (lava source) & Cobblestone (flowing lava)
  W21_02: Dry Sponge placed in water pool -> wet_sponge & drains water
  W21_03: Bone Meal on wheat -> age=7 & on oak_sapling -> grows oak_log tree
  W21_04: Composter filled with pumpkin_pie -> level=8 -> harvest drops bone_meal & resets to 0
  W21_05: Cauldron fill water_bucket -> level=3, glass_bottle -> level=2 + potion, lava_bucket -> lava_cauldron
  W21_06: Jukebox insert music_disc_13 -> has_record=true & comparator powered, eject -> false
  W21_07: Lectern place writable_book -> has_book=true & comparator powered
  W21_08: Campfire extinguish with shovel -> lit=false, relight with flint_and_steel & fire_charge -> lit=true
  W21_09: Red Concrete Powder placed next to water -> hardens immediately into red_concrete
  W21_10: Copper waxing (honeycomb) & axe scraping (waxed_copper_block -> copper_block, oxidized_copper -> weathered_copper)
  W21_11: Tool right-click transforms: axe strips oak_log, shovel flattens grass_block -> dirt_path, hoe tills dirt -> farmland
  W21_12: Villager live trade: open Merchant GUI, receive MERCHANT_OFFERS, execute trade 0 -> emeralds spent & item received
"""
import os, re, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/wave21_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/wave21_c")
PORT_V = 26351
PORT_C = 26352


class W21Bot(ep.McBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
        self.merchant_offers_count = 0

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        if pid == 113:  # SET_SCORE
            try:
                b = ep.Buf(payload)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            except Exception:
                pass

    def cmd(self, text, wait=0.14):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="w21"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.06)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.18)
        return self.scores.get((self.username, obj), -1)

    def clear_count(self, item_pred):
        return self.score_of(f"execute store result score {self.username} w21 run clear {self.username} {item_pred} 0")

    def block_is(self, x, y, z, block_pred):
        return self.score_of(f"execute if block {x} {y} {z} {block_pred} run scoreboard players set {self.username} w21 1") == 1

    def find_nearest_eid(self, exclude_eids=()):
        best = None
        best_d2 = 1e18
        for eid, ed in self.entities.items():
            if eid == self.eid or eid in exclude_eids:
                continue
            dx = ed.get("x", 0) - self.x
            dy = ed.get("y", 0) - self.y
            dz = ed.get("z", 0) - self.z
            d2 = dx * dx + dy * dy + dz * dz
            if d2 < best_d2:
                best_d2 = d2
                best = eid
        return best

    def interact_entity(self, eid, hand=0):
        w = ep.Writer()
        w.varint(26)
        w.varint(eid)
        w.varint(hand)
        w.u8(0)
        w.bool(False)
        self.send_raw_packet(w.bytes())


def run_suite(name, port):
    b = W21Bot("DiffA", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
    b.cmd("scoreboard objectives add w21 dummy")
    b.cmd("scoreboard objectives setdisplay sidebar w21")
    b.cmd("gamerule keep_inventory true")
    b.cmd("difficulty peaceful")
    b.cmd("time set 6000")
    b.cmd("fill -5 99 -5 35 99 35 stone")
    b.cmd("fill -5 100 -5 35 112 35 air")
    b.cmd("gamemode survival DiffA")
    b.pump(0.2)

    res = {}

    # --- W21_01: Lava + Water -> Obsidian (lava source) & Cobblestone (flowing lava) ---
    b.cmd("tp DiffA 4.5 100.0 0.5", wait=0.15)
    # Obsidian chamber at (2, 100, 2): contain with stone ring
    b.cmd("fill 1 100 1 4 100 3 stone")
    b.cmd("setblock 2 100 2 lava")
    b.cmd("setblock 3 100 2 water")
    # Classic Vanilla Cobblestone generator at z=6: pit at (3,99,6) stops water from reaching lava source (1,100,6)!
    b.cmd("fill 0 100 5 5 100 7 stone")
    b.cmd("fill 1 100 6 4 100 6 air")
    b.cmd("setblock 3 99 6 air")
    b.cmd("setblock 4 100 6 water")
    b.pump(0.4)
    b.cmd("setblock 1 100 6 lava")
    b.pump(3.0)
    got_obs = b.block_is(2, 100, 2, "obsidian")
    got_cobble = b.block_is(2, 100, 6, "cobblestone") or b.block_is(3, 100, 6, "cobblestone")
    res["W21_01_cobble_obsidian_gen"] = {"obsidian": got_obs, "cobblestone": got_cobble}

    # --- W21_02: Dry Sponge absorbs water pool -> wet_sponge + drains water ---
    b.cmd("tp DiffA 9.5 101.0 0.5", wait=0.15)
    b.cmd("fill 7 100 1 11 101 5 stone")
    b.cmd("fill 8 100 2 10 101 4 water")
    b.cmd("clear DiffA")
    b.cmd("give DiffA sponge 1")
    b.send_set_held_slot(0)
    b.pump(0.15)
    b.send_use_item_on(9, 99, 3, face=1, hand=0)
    b.pump(0.4)
    is_wet = b.block_is(9, 100, 3, "wet_sponge")
    drained = b.block_is(8, 100, 2, "air") and b.block_is(10, 101, 4, "air")
    res["W21_02_sponge_absorbs_water"] = {"wet_sponge": is_wet, "water_drained": drained}

    # --- W21_03: Bone Meal on wheat -> age=7 & on oak_sapling -> grows oak_log ---
    b.cmd("tp DiffA 15.5 100.0 0.5", wait=0.15)
    b.cmd("setblock 15 99 2 farmland[moisture=7]")
    b.cmd("setblock 15 100 2 wheat[age=0]")
    b.cmd("setblock 19 99 2 dirt")
    b.cmd("setblock 19 100 2 oak_sapling")
    b.cmd("clear DiffA")
    b.cmd("give DiffA bone_meal 32")
    b.send_set_held_slot(0)
    b.pump(0.15)
    for _ in range(6):
        b.send_use_item_on(15, 100, 2, face=1, hand=0)
        b.pump(0.08)
    wheat_grown = b.block_is(15, 100, 2, "wheat[age=7]")
    b.cmd("tp DiffA 19.5 100.0 0.5", wait=0.15)
    for _ in range(16):
        b.send_use_item_on(19, 100, 2, face=1, hand=0)
        b.pump(0.08)
        if b.block_is(19, 101, 2, "oak_log"):
            break
    tree_grown = b.block_is(19, 100, 2, "oak_log") or b.block_is(19, 101, 2, "oak_log")
    res["W21_03_bonemeal_crop_sapling"] = {"wheat_age7": wheat_grown, "oak_tree_grown": tree_grown}

    # --- W21_04: Composter filled with pumpkin_pie -> level=8 -> harvest drops bone_meal ---
    b.cmd("tp DiffA 2.5 100.0 10.5", wait=0.15)
    b.cmd("setblock 2 100 12 composter[level=0]")
    b.cmd("clear DiffA")
    b.cmd("give DiffA pumpkin_pie 10")
    b.send_set_held_slot(0)
    b.pump(0.15)
    for _ in range(7):
        b.send_use_item_on(2, 100, 12, face=1, hand=0)
        b.pump(0.1)
    # Wait 1.3s for level=7 -> level=8 transition (20 ticks in Vanilla)
    b.pump(1.4)
    reached_8 = b.block_is(2, 100, 12, "composter[level=8]")
    b.send_use_item_on(2, 100, 12, face=1, hand=0)
    b.pump(0.3)
    reset_0 = b.block_is(2, 100, 12, "composter[level=0]")
    b.cmd("tp DiffA 2.5 101.0 12.5", wait=0.4)
    got_bm = b.clear_count("bone_meal") >= 1
    res["W21_04_composter_bonemeal"] = {"reached_8": reached_8, "reset_0": reset_0, "got_bone_meal": got_bm}

    # --- W21_05: Cauldron water_bucket -> level=3, glass_bottle -> level=2 + potion, lava_bucket -> lava_cauldron ---
    b.cmd("tp DiffA 7.0 100.0 10.5", wait=0.15)
    b.cmd("setblock 6 100 12 cauldron")
    b.cmd("setblock 8 100 12 cauldron")
    b.cmd("clear DiffA")
    b.cmd("give DiffA water_bucket 1")
    b.cmd("give DiffA glass_bottle 1")
    b.cmd("give DiffA lava_bucket 1")
    b.send_set_held_slot(0)
    b.pump(0.15)
    b.send_use_item_on(6, 100, 12, face=1, hand=0)
    b.pump(0.2)
    w_lvl3 = b.block_is(6, 100, 12, "water_cauldron[level=3]")
    b.send_set_held_slot(1)
    b.pump(0.1)
    b.send_use_item_on(6, 100, 12, face=1, hand=0)
    b.pump(0.2)
    w_lvl2 = b.block_is(6, 100, 12, "water_cauldron[level=2]")
    got_potion = b.clear_count("potion") >= 1
    b.send_set_held_slot(2)
    b.pump(0.1)
    b.send_use_item_on(8, 100, 12, face=1, hand=0)
    b.pump(0.2)
    is_lava_c = b.block_is(8, 100, 12, "lava_cauldron")
    got_2_buckets = b.clear_count("bucket") == 2
    res["W21_05_cauldron_water_lava"] = {
        "water_lvl3": w_lvl3, "water_lvl2": w_lvl2, "got_potion": got_potion,
        "lava_cauldron": is_lava_c, "got_2_buckets": got_2_buckets,
    }

    # --- W21_06: Jukebox insert music_disc_13 -> has_record & comparator powered, eject -> false ---
    b.cmd("tp DiffA 12.5 100.0 10.5", wait=0.15)
    b.cmd("setblock 12 100 12 jukebox[has_record=false]")
    b.cmd("setblock 13 100 12 comparator[facing=west,mode=compare]")
    b.cmd("setblock 14 100 12 redstone_wire")
    b.cmd("clear DiffA")
    b.cmd("give DiffA music_disc_13 1")
    b.send_set_held_slot(0)
    b.pump(0.15)
    b.send_use_item_on(12, 100, 12, face=1, hand=0)
    b.pump(0.3)
    has_rec = b.block_is(12, 100, 12, "jukebox[has_record=true]")
    comp_on = b.block_is(13, 100, 12, "comparator[powered=true]")
    wire_p1 = b.block_is(14, 100, 12, "redstone_wire[power=1]")
    # Eject disc
    b.send_use_item_on(12, 100, 12, face=1, hand=0)
    b.pump(0.35)
    ejected = b.block_is(12, 100, 12, "jukebox[has_record=false]")
    comp_off = b.block_is(13, 100, 12, "comparator[powered=false]")
    res["W21_06_jukebox_comparator"] = {
        "has_record": has_rec, "comp_on": comp_on, "wire_power1": wire_p1,
        "ejected": ejected, "comp_off": comp_off,
    }

    # --- W21_07: Lectern place writable_book -> has_book=true & comparator powered ---
    b.cmd("tp DiffA 18.5 100.0 10.5", wait=0.15)
    b.cmd("setblock 18 100 12 lectern[facing=north,has_book=false]")
    b.cmd("setblock 19 100 12 comparator[facing=west,mode=compare]")
    b.cmd("clear DiffA")
    b.cmd("give DiffA writable_book 1")
    b.send_set_held_slot(0)
    b.pump(0.15)
    b.send_use_item_on(18, 100, 12, face=1, hand=0)
    b.pump(0.3)
    has_bk = b.block_is(18, 100, 12, "lectern[has_book=true]")
    lec_comp = b.block_is(19, 100, 12, "comparator[powered=true]")
    res["W21_07_lectern_book_comparator"] = {"has_book": has_bk, "comp_on": lec_comp}

    # --- W21_08: Campfire extinguish with shovel & relight with flint_and_steel + fire_charge ---
    b.cmd("tp DiffA 2.5 100.0 16.5", wait=0.15)
    b.cmd("setblock 2 100 18 campfire[lit=true]")
    b.cmd("clear DiffA")
    b.cmd("give DiffA iron_shovel 1")
    b.cmd("give DiffA flint_and_steel 1")
    b.cmd("give DiffA fire_charge 1")
    b.send_set_held_slot(0)
    b.pump(0.1)
    b.send_use_item_on(2, 100, 18, face=1, hand=0)
    b.pump(0.2)
    ext1 = b.block_is(2, 100, 18, "campfire[lit=false]")
    b.send_set_held_slot(1)
    b.pump(0.1)
    b.send_use_item_on(2, 100, 18, face=1, hand=0)
    b.pump(0.2)
    relit_fas = b.block_is(2, 100, 18, "campfire[lit=true]")
    b.send_set_held_slot(0)
    b.pump(0.1)
    b.send_use_item_on(2, 100, 18, face=1, hand=0)
    b.pump(0.2)
    b.send_set_held_slot(2)
    b.pump(0.1)
    b.send_use_item_on(2, 100, 18, face=1, hand=0)
    b.pump(0.2)
    relit_fc = b.block_is(2, 100, 18, "campfire[lit=true]")
    res["W21_08_campfire_extinguish_relight"] = {"extinguished": ext1, "relit_flint": relit_fas, "relit_fire_charge": relit_fc}

    # --- W21_09: Concrete Powder placed next to water hardens immediately into concrete ---
    b.cmd("tp DiffA 7.5 100.0 16.5", wait=0.15)
    b.cmd("fill 5 100 17 8 100 19 stone")
    b.cmd("setblock 6 100 18 water")
    b.cmd("setblock 7 100 18 air")
    b.cmd("clear DiffA")
    b.cmd("give DiffA red_concrete_powder 1")
    b.send_set_held_slot(0)
    b.pump(0.15)
    b.send_use_item_on(7, 99, 18, face=1, hand=0)
    b.pump(0.25)
    hardened = b.block_is(7, 100, 18, "red_concrete")
    res["W21_09_concrete_powder_hardens"] = {"hardened_to_concrete": hardened}

    # --- W21_10: Copper waxing with honeycomb & scraping with axe ---
    b.cmd("tp DiffA 12.5 100.0 16.5", wait=0.15)
    b.cmd("setblock 12 100 18 copper_block")
    b.cmd("setblock 14 100 18 oxidized_copper")
    b.cmd("clear DiffA")
    b.cmd("give DiffA honeycomb 2")
    b.cmd("give DiffA iron_axe 1")
    b.send_set_held_slot(0)
    b.pump(0.1)
    b.send_use_item_on(12, 100, 18, face=1, hand=0)
    b.pump(0.2)
    waxed = b.block_is(12, 100, 18, "waxed_copper_block")
    b.send_set_held_slot(1)
    b.pump(0.1)
    b.send_use_item_on(12, 100, 18, face=1, hand=0)
    b.pump(0.2)
    unwaxed = b.block_is(12, 100, 18, "copper_block")
    b.send_use_item_on(14, 100, 18, face=1, hand=0)
    b.pump(0.2)
    scraped = b.block_is(14, 100, 18, "weathered_copper")
    res["W21_10_copper_wax_scrape"] = {"waxed": waxed, "unwaxed": unwaxed, "scraped_oxidized": scraped}

    # --- W21_11: Tool right-click transforms (strip log, dirt_path, farmland) ---
    b.cmd("tp DiffA 20.5 100.0 16.5", wait=0.15)
    b.cmd("setblock 19 100 18 oak_log")
    b.cmd("setblock 20 99 18 grass_block")
    b.cmd("setblock 21 99 18 dirt")
    b.cmd("clear DiffA")
    b.cmd("give DiffA iron_axe 1")
    b.cmd("give DiffA iron_shovel 1")
    b.cmd("give DiffA iron_hoe 1")
    b.send_set_held_slot(0); b.pump(0.1)
    b.send_use_item_on(19, 100, 18, face=1, hand=0); b.pump(0.2)
    stripped = b.block_is(19, 100, 18, "stripped_oak_log")
    b.send_set_held_slot(1); b.pump(0.1)
    b.send_use_item_on(20, 99, 18, face=1, hand=0); b.pump(0.2)
    pathed = b.block_is(20, 99, 18, "dirt_path")
    b.send_set_held_slot(2); b.pump(0.1)
    b.send_use_item_on(21, 99, 18, face=1, hand=0); b.pump(0.2)
    tilled = b.block_is(21, 99, 18, "farmland")
    res["W21_11_tool_block_transforms"] = {"stripped_log": stripped, "dirt_path": pathed, "farmland": tilled}

    # --- W21_12: Villager live trade execution ---
    b.cmd("tp DiffA 4.5 100.0 24.5", wait=0.15)
    b.cmd("clear DiffA")
    b.cmd("give DiffA emerald 8")
    before = set(b.entities.keys())
    b.cmd('summon villager 4.5 100 26.0 {NoAI:1b,VillagerData:{profession:"minecraft:farmer",level:1},Offers:{Recipes:[{buy:{id:"minecraft:wheat",count:20},sell:{id:"minecraft:emerald",count:1},maxUses:16},{buy:{id:"minecraft:emerald",count:1},sell:{id:"minecraft:bread",count:6},maxUses:16}]}}', wait=0.3)
    v_eid = b.find_nearest_eid(exclude_eids=before)
    b.open_cid = 0
    if v_eid is not None:
        b.interact_entity(v_eid, hand=0)
    b.pump(0.35, stop_fn=lambda: b.open_cid > 0)
    opened_merchant = b.open_cid > 0
    if opened_merchant:
        # Select trade 1 (1 emerald -> 6 bread): SB_SELECT_TRADE = 52 auto-populates slot 0 in Vanilla & Crimson!
        wt = ep.Writer(); wt.varint(52); wt.varint(1)
        b.send_raw_packet(wt.bytes())
        b.pump(0.2)
        # Shift-click merchant output slot 2!
        b.send_container_click(b.open_cid, 2, button=0, mode=1, state_id=0)
        b.pump(0.25)
        b.send_container_close(b.open_cid)
        b.pump(0.15)
    b.cmd("kill @e[type=villager]", wait=0.1)
    got_bread = b.clear_count("bread") >= 1
    spent_em = b.clear_count("emerald") < 8
    res["W21_12_villager_live_trade"] = {"opened_merchant": opened_merchant, "got_bread": got_bread, "spent_emerald": spent_em}

    b.close()
    return res


def main():
    for wd in (WORK_V, WORK_C):
        if wd.exists():
            shutil.rmtree(wd)
        wd.mkdir(parents=True, exist_ok=True)
    vp, vl = dv.start_vanilla(WORK_V, PORT_V)
    try:
        vres = run_suite("vanilla", PORT_V)
    finally:
        vp.terminate()
        try: vp.wait(timeout=15)
        except Exception: vp.kill(); vp.wait(timeout=5)
        vl.close()
    cp, cl = dv.start_crimson(WORK_C, PORT_C)
    try:
        cres = run_suite("crimson", PORT_C)
    finally:
        cp.terminate()
        try: cp.wait(timeout=15)
        except Exception: cp.kill(); cp.wait(timeout=5)
        cl.close()

    print("\n=== WAVE 21 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
    diffs = 0
    for k in vres:
        vv, cv = vres[k], cres.get(k)
        ok = (vv == cv)
        if not ok: diffs += 1
        print(f"  [{'MATCH' if ok else 'DIFF '}] {k}")
        if ok:
            print(f"      Both:    {vv}")
        else:
            print(f"      Vanilla: {vv}")
            print(f"      Crimson: {cv}")
    print(f"\nWAVE 21 TOTAL DIFFS: {diffs}")
    for wd in (WORK_V, WORK_C):
        shutil.rmtree(wd, ignore_errors=True)
    sys.exit(0 if diffs == 0 else 1)

if __name__ == "__main__":
    main()
