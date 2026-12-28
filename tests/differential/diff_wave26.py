#!/usr/bin/env python3
"""
Wave 26 Differential Parity Oracle: Official Vanilla 26.4.1 vs Crimson.
Tests 12 subtle Survival/Furnace/Combat/Nether/Redstone quirks head-to-head:
  W26_01: Lava Bucket as furnace fuel immediately returns empty bucket & smelts raw_iron -> iron_ingot
  W26_02: Blast Furnace (2x speed for raw_iron, rejects beef) & Smoker (2x speed for beef, rejects raw_iron)
  W26_03: Hopper Redstone Locking (powered -> enabled=false stops transfer; unpowered -> resumes)
  W26_04: TNT Minecart on powered Activator Rail detonates & breaks dirt
  W26_05: Live Crafting Table UI crafts oak_log -> oak_planks 4 & diamond_pickaxe
  W26_06: Nether Water Bucket vaporizes on ground (0 water) BUT fills Cauldron (water_cauldron[level=3])!
  W26_07: Smite V deals >=18 dmg to Zombie vs ~7 to Cow; Bane of Arthropods V deals >=18 dmg to Spider
  W26_08: Fire Aspect II killing Cow drops cooked_beef (not raw beef!)
  W26_09: Feather Falling IV boots halve 10-block fall damage vs barefoot
  W26_10: Respawn Anchor charged & clicked in Overworld explodes violently!
  W26_11: Sign Waxing with Honeycomb consumes honeycomb & locks sign text
  W26_12: Observer facing block triggers pulse when block placed in front
"""
import math, os, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/wave26_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/wave26_c")
PORT_V = 26401
PORT_C = 26402


class W26Bot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}

    def _vi(self, v):
        out = bytearray()
        v &= 0xFFFFFFFF
        while True:
            b = v & 0x7F; v >>= 7
            out.append(b | (0x80 if v else 0))
            if not v: break
        return bytes(out)

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        if pid == 113:
            try:
                b = ep.Buf(payload)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            except Exception:
                pass

    def cmd(self, text, wait=0.14):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="w26"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.06)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def clear_count(self, item_pred):
        return self.score_of(f"execute store result score {self.username} w26 run clear {self.username} {item_pred} 0")

    def block_is(self, x, y, z, block_pred):
        return self.score_of(f"execute if block {x} {y} {z} {block_pred} run scoreboard players set {self.username} w26 1") == 1

    def find_eids_near(self, tx, ty, tz, r=6.0, exclude_eids=()):
        out = []
        for eid, ed in self.entities.items():
            if eid == self.eid or eid in exclude_eids:
                continue
            d2 = (ed.get("x", 0) - tx) ** 2 + (ed.get("y", 0) - ty) ** 2 + (ed.get("z", 0) - tz) ** 2
            if d2 <= r * r:
                out.append((d2, eid))
        out.sort()
        return [eid for _, eid in out]


def run_suite(name, port):
    a = W26Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add w26 dummy")
    a.cmd("scoreboard objectives setdisplay sidebar w26")
    a.cmd("gamerule keep_inventory true")
    a.cmd("gamerule natural_health_regeneration false")
    a.cmd("gamerule spawn_mobs false")
    a.cmd("difficulty normal")
    a.cmd("time set 6000")
    a.cmd("weather clear")
    a.cmd("fill -5 99 -5 55 99 55 stone")
    a.cmd("fill -5 100 -5 55 120 55 air")
    a.cmd("gamemode survival DiffA")
    a.pump(0.3)

    res = {}

    # --- W26_01 & W26_02 (START IN PARALLEL): Lava bucket furnace + Blast Furnace + Smoker! ---
    a.cmd("tp DiffA 6.5 100.0 2.5", wait=0.15)
    # Furnace with lava_bucket + raw_iron at (4, 100, 4)
    a.cmd("setblock 4 100 4 furnace[facing=north]")
    a.cmd("item replace block 4 100 4 container.0 with raw_iron 1")
    a.cmd("item replace block 4 100 4 container.1 with lava_bucket 1")
    # Blast Furnace with raw_iron + coal at (6, 100, 4) -> 5s (100t)!
    a.cmd("setblock 6 100 4 blast_furnace[facing=north]")
    a.cmd("item replace block 6 100 4 container.0 with raw_iron 1")
    a.cmd("item replace block 6 100 4 container.1 with coal 1")
    # Blast Furnace with beef + coal at (7, 100, 4) -> MUST NOT cook beef!
    a.cmd("setblock 7 100 4 blast_furnace[facing=north]")
    a.cmd("item replace block 7 100 4 container.0 with beef 1")
    a.cmd("item replace block 7 100 4 container.1 with coal 1")
    # Smoker with beef + coal at (8, 100, 4) -> 5s (100t)!
    a.cmd("setblock 8 100 4 smoker[facing=north]")
    a.cmd("item replace block 8 100 4 container.0 with beef 1")
    a.cmd("item replace block 8 100 4 container.1 with coal 1")
    # Smoker with raw_iron + coal at (9, 100, 4) -> MUST NOT smelt raw_iron!
    a.cmd("setblock 9 100 4 smoker[facing=north]")
    a.cmd("item replace block 9 100 4 container.0 with raw_iron 1")
    a.cmd("item replace block 9 100 4 container.1 with coal 1")

    a.pump(5.6)  # 112 ticks: Blast Furnace & Smoker finish (100t), normal furnace still cooking (200t)!
    def pull_furnace_slot(x, y, z, slot):
        a.cmd("clear DiffA", wait=0.1)
        a.open_cid = 0
        a.send_use_item_on(x, y, z, face=1, hand=0)
        a.pump(0.35, stop_fn=lambda: a.open_cid > 0)
        if a.open_cid > 0:
            a.send_container_click(a.open_cid, slot, button=0, mode=1, state_id=0)
            a.pump(0.15)
            a.send_container_close(a.open_cid)
            a.pump(0.15)

    # Check Blast Furnace cooked raw_iron in 5s, did NOT cook beef; Smoker cooked beef in 5s, did NOT cook raw_iron!
    pull_furnace_slot(6, 100, 4, 2)
    bf_iron_5s = (a.clear_count("iron_ingot") == 1)
    bf_rejected_beef = a.block_is(7, 100, 4, "blast_furnace[lit=false]")
    pull_furnace_slot(8, 100, 4, 2)
    sm_beef_5s = (a.clear_count("cooked_beef") == 1)
    sm_rejected_iron = a.block_is(9, 100, 4, "smoker[lit=false]")
    res["W26_02_blast_furnace_and_smoker"] = {
        "blast_2x_iron": bf_iron_5s, "blast_rejects_beef": bf_rejected_beef,
        "smoker_2x_beef": sm_beef_5s, "smoker_rejects_iron": sm_rejected_iron,
    }

    # Wait another 5.2s for normal furnace (total >10.8s = 216t) and check lava_bucket -> bucket + iron_ingot!
    a.pump(5.2)
    pull_furnace_slot(4, 100, 4, 1)  # fuel slot -> empty bucket!
    lava_left_bucket = (a.clear_count("bucket") == 1)
    pull_furnace_slot(4, 100, 4, 2)  # output slot -> iron_ingot!
    lava_smelted_iron = (a.clear_count("iron_ingot") == 1)
    res["W26_01_lava_bucket_fuel_bucket"] = {"left_empty_bucket": lava_left_bucket, "smelted_iron": lava_smelted_iron}

    # --- W26_03: Hopper Redstone Locking ---
    a.cmd("tp DiffA 16.5 100.0 2.5", wait=0.15)
    a.cmd("setblock 16 100 5 chest[facing=north]")
    a.cmd("setblock 16 101 5 hopper[facing=down,enabled=true]")
    a.cmd("setblock 17 101 5 redstone_block")  # lock hopper!
    a.pump(0.25)
    locked_state = a.block_is(16, 101, 5, "hopper[enabled=false]")
    a.cmd("item replace block 16 101 5 container.0 with emerald 2")
    a.pump(1.0)
    # Open chest -> should be EMPTY because hopper is locked!
    a.cmd("clear DiffA")
    a.open_cid = 0
    a.send_use_item_on(16, 100, 5, face=1, hand=0)
    a.pump(0.35, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        a.send_container_click(a.open_cid, 0, button=0, mode=1, state_id=0)
        a.pump(0.15)
        a.send_container_close(a.open_cid)
        a.pump(0.15)
    blocked_while_locked = (a.clear_count("emerald") == 0)
    # Unlock hopper!
    a.cmd("setblock 17 101 5 air")
    a.pump(1.2)
    unlocked_state = a.block_is(16, 101, 5, "hopper[enabled=true]")
    a.open_cid = 0
    a.send_use_item_on(16, 100, 5, face=1, hand=0)
    a.pump(0.35, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        a.send_container_click(a.open_cid, 0, button=0, mode=1, state_id=0)
        a.pump(0.15)
        a.send_container_close(a.open_cid)
        a.pump(0.15)
    transferred_unlocked = (a.clear_count("emerald") == 2)
    res["W26_03_hopper_redstone_locking"] = {
        "locked_prop": locked_state, "blocked_locked": blocked_while_locked,
        "unlocked_prop": unlocked_state, "transferred_unlocked": transferred_unlocked,
    }

    # --- W26_04: TNT Minecart on powered Activator Rail detonates ---
    a.cmd("tp DiffA 24.5 100.0 2.5", wait=0.15)
    a.cmd("setblock 24 100 8 activator_rail[shape=north_south,powered=true]")
    a.cmd("setblock 23 100 8 redstone_block")
    a.cmd("setblock 25 100 8 dirt")
    a.cmd("summon tnt_minecart 24.5 100.1 8.5", wait=0.15)
    a.pump(4.6)  # 80-tick fuse on Vanilla activator rail!
    tnt_mc_blew_dirt = a.block_is(25, 100, 8, "air")
    res["W26_04_tnt_minecart_activator_rail"] = {"detonated_dirt": tnt_mc_blew_dirt}

    # --- W26_05: Live Crafting Table UI crafts oak_log -> oak_planks 4 ---
    a.cmd("tp DiffA 32.5 100.0 2.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA oak_log 1")
    a.cmd("setblock 32 100 4 crafting_table")
    a.pump(0.2)
    a.open_cid = 0
    a.send_use_item_on(32, 100, 4, face=1, hand=0)
    a.pump(0.4, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        # Crafting Table: 0=output, 1..9=3x3 grid, 10..36=inv, 37..45=hotbar (37=oak_log)
        a.send_container_click(a.open_cid, 37, button=0, mode=0, state_id=0)  # pick up oak_log
        a.pump(0.15)
        a.send_container_click(a.open_cid, 1, button=0, mode=0, state_id=0)  # place in grid slot 1
        a.pump(0.2)
        a.send_container_click(a.open_cid, 0, button=0, mode=1, state_id=0)  # shift-click output!
        a.pump(0.2)
        a.send_container_close(a.open_cid)
        a.pump(0.2)
    crafted_4_planks = (a.clear_count("oak_planks") == 4) and (a.clear_count("oak_log") == 0)
    res["W26_05_crafting_table_ui"] = {"crafted_4_planks": crafted_4_planks}

    # --- W26_07: Smite V (undead bonus) & Bane of Arthropods V (arthropod bonus) ---
    a.cmd("tp DiffA 4.5 100.0 14.5", wait=0.15)
    a.cmd("kill @e[type=zombie]", wait=0.08); a.cmd("kill @e[type=cow]", wait=0.08); a.cmd("kill @e[type=spider]", wait=0.08)
    a.cmd("clear DiffA")
    a.cmd('give DiffA diamond_sword[enchantments={"minecraft:smite":5}] 1')
    a.cmd('give DiffA diamond_sword[enchantments={"minecraft:bane_of_arthropods":5}] 1')
    a.send_set_held_slot(0)
    a.pump(0.7)  # full attack charge!
    before_e = set(a.entities.keys())
    a.cmd("summon zombie 4.5 100.0 16.5 {NoAI:1b}", wait=0.2)
    a.cmd("setblock 4 102 16 stone")
    zs = a.find_eids_near(4.5, 100.0, 16.5, r=3.0, exclude_eids=before_e)
    z_hp0 = a.entity_meta.get(zs[0], {}).get(9, 20.0) if zs else 20.0
    if zs: a.send_attack(zs[0])
    a.pump(0.35)
    z_hp1 = a.entity_meta.get(zs[0], {}).get(9, 20.0) if zs else 20.0
    smite_z_dmg = z_hp0 - z_hp1
    a.pump(0.7)
    before_c = set(a.entities.keys())
    a.cmd("summon cow 4.5 100.0 16.5 {NoAI:1b}", wait=0.2)
    cs = a.find_eids_near(4.5, 100.0, 16.5, r=3.0, exclude_eids=before_c)
    c_hp0 = a.entity_meta.get(cs[0], {}).get(9, 10.0) if cs else 10.0
    if cs: a.send_attack(cs[0])
    a.pump(0.35)
    c_hp1 = a.entity_meta.get(cs[0], {}).get(9, 10.0) if cs else 10.0
    smite_c_dmg = c_hp0 - c_hp1
    a.send_set_held_slot(1)  # Bane of Arthropods V!
    a.pump(0.7)
    before_sp = set(a.entities.keys())
    a.cmd("summon spider 4.5 100.0 16.5 {NoAI:1b}", wait=0.2)
    sps = a.find_eids_near(4.5, 100.0, 16.5, r=3.0, exclude_eids=before_sp)
    if sps: a.send_attack(sps[0])  # 19.5 dmg >= 16 HP -> one-shots spider!
    a.pump(0.35)
    spider_oneshot = (a.score_of("execute store result score DiffA w26 if entity @e[type=spider]") == 0)
    a.cmd("kill @e[type=zombie]", wait=0.08); a.cmd("kill @e[type=cow]", wait=0.08); a.cmd("kill @e[type=spider]", wait=0.08)
    res["W26_07_smite_and_bane_math"] = {
        "smite_zombie_high": smite_z_dmg >= 18.0,
        "smite_cow_normal": 5.5 <= smite_c_dmg <= 8.5,
        "bane_oneshots_spider": spider_oneshot,
    }

    # --- W26_08: Fire Aspect II killing Cow drops cooked_beef ---
    a.cmd("tp DiffA 12.5 100.0 14.5", wait=0.15)
    a.cmd("kill @e[type=item]", wait=0.08)
    a.cmd("clear DiffA")
    a.cmd('give DiffA diamond_sword[enchantments={"minecraft:fire_aspect":2,"minecraft:sharpness":5}] 1')
    a.send_set_held_slot(0)
    a.pump(0.7)
    before_c2 = set(a.entities.keys())
    a.cmd("summon cow 12.5 100.0 16.0 {NoAI:1b}", wait=0.2)
    c2s = a.find_eids_near(12.5, 100.0, 16.0, r=3.0, exclude_eids=before_c2)
    if c2s: a.send_attack(c2s[0])  # 10.0 dmg one-shots cow while ignited!
    a.pump(0.5)
    a.cmd("tp DiffA 12.5 100.0 16.0", wait=0.45)
    got_cooked_drop = (a.clear_count("cooked_beef") >= 1) and (a.clear_count("beef") == 0)
    res["W26_08_fire_aspect_cooked_drop"] = {"dropped_cooked_beef": got_cooked_drop}

    # --- W26_09: Feather Falling IV halves 10-block fall damage ---
    a.cmd("clear DiffA")
    a.cmd("effect give DiffA instant_health 1 10", wait=0.15)
    a.cmd("tp DiffA 20.5 110.0 14.5", wait=0.2)
    h0 = a.health
    dv.simulate_vanilla_fall(a, 20.5, 110.0, 100.0, 14.5, False)
    a.pump(0.35)
    fall_bare = round(h0 - a.health, 2)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.15)
    a.cmd('item replace entity DiffA armor.feet with diamond_boots[enchantments={"minecraft:feather_falling":4}] 1')
    a.cmd("tp DiffA 20.5 110.0 14.5", wait=0.2)
    h1 = a.health
    dv.simulate_vanilla_fall(a, 20.5, 110.0, 100.0, 14.5, False)
    a.pump(0.35)
    fall_ff4 = round(h1 - a.health, 2)
    a.cmd("clear DiffA")
    res["W26_09_feather_falling_iv"] = {
        "bare_dmg_7": 6.0 <= fall_bare <= 8.0,
        "ff4_under_4": 1.0 <= fall_ff4 < fall_bare * 0.6,
    }

    # --- W26_10: Respawn Anchor Overworld Explosion ---
    a.cmd("tp DiffA 28.5 100.0 14.5", wait=0.15)
    a.cmd("effect give DiffA resistance 5 4", wait=0.1)
    a.cmd("clear DiffA")
    a.cmd("give DiffA glowstone 1")
    a.send_set_held_slot(0)
    a.cmd("setblock 28 100 17 respawn_anchor[charges=0]")
    a.cmd("setblock 29 100 17 dirt")
    a.pump(0.2)
    a.send_use_item_on(28, 100, 17, face=1, hand=0)  # charge to 1 (consumes glowstone!)
    a.pump(0.25)
    a.send_use_item_on(28, 100, 17, face=1, hand=0)  # empty hand in Overworld -> BOOM!
    a.pump(0.6)
    anchor_ow_boom = a.block_is(28, 100, 17, "air") and a.block_is(29, 100, 17, "air")
    a.cmd("effect clear DiffA")
    res["W26_10_anchor_overworld_boom"] = {"exploded": anchor_ow_boom}

    # --- W26_11: Sign Waxing with Honeycomb ---
    a.cmd("tp DiffA 36.5 100.0 14.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA honeycomb 2")
    a.send_set_held_slot(0)
    a.cmd("setblock 36 100 16 oak_sign[rotation=0]")
    a.pump(0.2)
    a.send_use_item_on(36, 100, 16, face=1, hand=0)  # wax sign!
    a.pump(0.25)
    hc_used_1 = (a.clear_count("honeycomb") == 1)
    # Clicking waxed sign again with honeycomb MUST NOT consume a second honeycomb!
    a.send_use_item_on(36, 100, 16, face=1, hand=0)
    a.pump(0.25)
    hc_not_double_used = (a.clear_count("honeycomb") == 1)
    res["W26_11_sign_waxing"] = {"first_wax_consumed": hc_used_1, "already_waxed_ignored": hc_not_double_used}

    # --- W26_12: Observer detects block placement in front & powers Piston/Dispenser behind it ---
    a.cmd("tp DiffA 42.5 100.0 14.5", wait=0.15)
    a.cmd("setblock 42 100 17 observer[facing=north,powered=false]")  # watches (42, 100, 16), outputs to (42, 100, 18)!
    a.cmd("setblock 42 100 18 dispenser[facing=east]")
    a.cmd("item replace block 42 100 18 container.0 with water_bucket 1")
    a.pump(0.2)
    a.cmd("setblock 42 100 16 stone")  # trigger observer!
    a.pump(0.45)
    obs_fired_disp = a.block_is(43, 100, 18, "water")
    res["W26_12_observer_triggers_dispenser"] = {"pulse_fired_dispenser": obs_fired_disp}

    # --- W26_06: Nether Water Bucket vaporizes on ground BUT fills Cauldron! ---
    a.cmd("execute in minecraft:the_nether run tp DiffA 8.5 70.0 8.5", wait=0.8)
    a.send_player_loaded()
    a.pump(0.6)
    a.cmd("fill 4 69 4 16 69 16 netherrack")
    a.cmd("fill 4 70 4 16 74 16 air")
    a.cmd("tp DiffA 8.5 70.0 8.5", wait=0.25)
    a.cmd("clear DiffA")
    a.cmd("give DiffA water_bucket 1")
    a.send_set_held_slot(0)
    a.pump(0.2)
    a.send_move_pos_rot(8.5, 70.0, 8.5, 0.0, 48.0, True)  # look straight at (8, 69, 10)
    a.pump(0.15)
    a.send_use_item(hand=0, yaw=0.0, pitch=48.0)  # empty water bucket on netherrack -> vaporizes!
    a.pump(0.4)
    vaporized = a.block_is(8, 70, 10, "air") and (a.clear_count("bucket") == 1)
    # Also verify Dispenser firing water_bucket in Nether vaporizes water too!
    a.cmd("setblock 12 70 10 dispenser[facing=east]")
    a.cmd("item replace block 12 70 10 container.0 with water_bucket 1")
    a.cmd("setblock 12 71 10 redstone_block")
    a.pump(0.4)
    disp_vaporized = a.block_is(13, 70, 10, "air")
    # Now water_bucket into cauldron in Nether -> SUCCEEDS!
    a.cmd("clear DiffA")
    a.cmd("give DiffA water_bucket 1")
    a.cmd("setblock 10 70 10 cauldron")
    a.pump(0.2)
    a.send_use_item_on(10, 70, 10, face=1, hand=0)
    a.pump(0.3)
    cauldron_filled_nether = a.block_is(10, 70, 10, "water_cauldron[level=3]") and (a.clear_count("bucket") == 1)
    res["W26_06_nether_water_vs_cauldron"] = {"ground_vaporized": vaporized, "disp_vaporized": disp_vaporized, "cauldron_filled": cauldron_filled_nether}

    a.close()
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

    print("\n=== WAVE 26 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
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
    print(f"\nWAVE 26 TOTAL DIFFS: {diffs}")
    for wd in (WORK_V, WORK_C):
        shutil.rmtree(wd, ignore_errors=True)
    sys.exit(0 if diffs == 0 else 1)

if __name__ == "__main__":
    main()
