#!/usr/bin/env python3
"""
Wave 15 Differential Oracle: Survival Block Interactions, Tools, Ice, Sponge,
Cauldrons, Composters, Powder Snow Buckets, Stacked Buckets & Ore Mining XP/Tiers.
Runs identical Protocol 779 packets against Official Vanilla 26.4.1 AND Crimson.
"""
import os, sys, time, struct, math
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))

import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W15 = Path("/home/kenn/projects/crimson-diff-work/wave15")
V_PORT = 26551
C_PORT = 26552

class W15Bot(dv.DiffBot):
    def __init__(self, name, host, port):
        super().__init__(name, host, port)
        self.scores = {}
        self.xp_level = 0
        self.xp_total = 0
        self.xp_progress = 0.0
        self.spawned_items = 0

    def cmd(self, text: str, wait: float = 0.10):
        return super().cmd(text, wait=wait)

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 113:  # SET_SCORE
                holder = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.scores[(holder, obj)] = val
            elif pid == 106:  # SET_EXPERIENCE
                self.xp_progress = b.read_f32()
                self.xp_level = b.read_varint()
                self.xp_total = b.read_varint()
            elif pid == 1:  # ADD_ENTITY
                _eid = b.read_varint()
                _u = b.read_bytes(16)
                et = b.read_varint()
                if et == 74:  # minecraft:item in MC 26.4.1
                    self.spawned_items += 1
        except Exception:
            pass

    def select_slot(self, hotbar_idx):
        w = proto.Writer(); w.varint(54); w.i16(hotbar_idx)
        self.send_raw_packet(w.bytes())

    def send_look(self, yaw, pitch, on_ground=True):
        w = proto.Writer(); w.varint(32); w.f32(yaw); w.f32(pitch); w.u8(1 if on_ground else 0)
        self.send_raw_packet(w.bytes())

    def use_item(self, hand=0, seq=1, yaw=0.0, pitch=0.0):
        w = proto.Writer(); w.varint(67); w.varint(hand); w.varint(seq); w.f32(yaw); w.f32(pitch)
        self.send_raw_packet(w.bytes())

    def use_item_on(self, x, y, z, face=1, hand=0, seq=1):
        w = proto.Writer()
        w.varint(66); w.varint(hand); w.pos(x, y, z); w.varint(face)
        w.f32(0.5); w.f32(1.0); w.f32(0.5); w.u8(0); w.u8(0); w.varint(seq)
        self.send_raw_packet(w.bytes())

    def break_block_survival(self, x, y, z, face=1, hold_sec=0.25, seq=1, instant=False):
        w0 = proto.Writer(); w0.varint(41); w0.varint(0); w0.pos(x, y, z); w0.u8(face); w0.varint(seq)
        self.send_raw_packet(w0.bytes())
        if instant:
            self.pump(0.20)
            return
        self.pump(hold_sec)
        w2 = proto.Writer(); w2.varint(41); w2.varint(2); w2.pos(x, y, z); w2.u8(face); w2.varint(seq + 1)
        self.send_raw_packet(w2.bytes())
        self.pump(0.15)

    def block_is(self, x, y, z, spec):
        self.scores[("DiffA", "w15")] = -1
        self.cmd("scoreboard players set DiffA w15 0", wait=0.08)
        self.cmd(f"execute if block {x} {y} {z} {spec} run scoreboard players set DiffA w15 1", wait=0.14)
        return self.scores.get(("DiffA", "w15"), 0) == 1

    def item_count(self, item_name):
        self.scores[("DiffA", "w15")] = -1
        self.cmd("scoreboard players set DiffA w15 -1", wait=0.06)
        self.cmd(f"execute store result score DiffA w15 run clear DiffA {item_name} 0", wait=0.12)
        return self.scores.get(("DiffA", "w15"), -1)


def look_at(px, py_eye, pz, tx, ty, tz):
    dx = tx - px
    dy = ty - py_eye
    dz = tz - pz
    horiz = math.hypot(dx, dz)
    yaw = math.degrees(math.atan2(-dx, dz))
    pitch = math.degrees(-math.atan2(dy, horiz))
    return yaw, pitch


def run_suite(label, host, port):
    b = W15Bot("DiffA", host, port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.2, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
    res = {}
    seq = 10

    def reset_player(x, y, z):
        b.cmd("gamemode survival DiffA")
        b.cmd("clear DiffA")
        b.cmd("effect clear DiffA")
        b.cmd(f"tp DiffA {x} {y} {z}", wait=0.22)
        b.send_move_pos(x, y, z, True)
        b.pump(0.12)

    b.cmd("scoreboard objectives add w15 dummy")
    b.cmd("scoreboard objectives setdisplay sidebar w15")
    b.cmd("gamerule do_daylight_cycle false")
    b.cmd("gamerule do_weather_cycle false")
    b.cmd("gamerule do_mob_spawning false")
    b.cmd("time set 6000")
    b.cmd("fill -4 99 -4 44 99 20 stone")
    b.cmd("fill -4 100 -4 44 112 20 air")
    b.pump(0.25)

    # W15_01: Copper Hoe / Shovel / Axe (grass, coarse_dirt, rooted_dirt, crimson_stem, pale_oak_log, oak_wood)
    reset_player(2.5, 100.0, 2.5)
    b.cmd("setblock 4 100 2 grass_block")
    b.cmd("setblock 4 100 3 coarse_dirt")
    b.cmd("setblock 4 100 4 rooted_dirt")
    b.cmd("setblock 5 100 2 grass_block")
    b.cmd("setblock 5 100 3 crimson_stem[axis=y]")
    b.cmd("setblock 5 100 4 pale_oak_log[axis=z]")
    b.cmd("setblock 5 100 5 oak_wood[axis=y]")
    b.cmd("give DiffA copper_hoe 1")
    b.cmd("give DiffA copper_shovel 1")
    b.cmd("give DiffA copper_axe 1")
    b.select_slot(0); b.pump(0.05)
    for z in (2, 3, 4):
        seq += 1; b.use_item_on(4, 100, z, 1, 0, seq); b.pump(0.08)
    b.select_slot(1); b.pump(0.05)
    seq += 1; b.use_item_on(5, 100, 2, 1, 0, seq); b.pump(0.08)
    b.select_slot(2); b.pump(0.05)
    for z in (3, 4, 5):
        seq += 1; b.use_item_on(5, 100, z, 1, 0, seq); b.pump(0.08)
    b.pump(0.15)
    res["W15_01_tools"] = {
        "grass_to_farmland": b.block_is(4, 100, 2, "farmland"),
        "coarse_to_dirt": b.block_is(4, 100, 3, "dirt"),
        "rooted_to_dirt": b.block_is(4, 100, 4, "dirt"),
        "grass_to_path": b.block_is(5, 100, 2, "dirt_path"),
        "crimson_stripped": b.block_is(5, 100, 3, "stripped_crimson_stem[axis=y]"),
        "pale_oak_stripped": b.block_is(5, 100, 4, "stripped_pale_oak_log[axis=z]"),
        "oak_wood_stripped": b.block_is(5, 100, 5, "stripped_oak_wood[axis=y]"),
    }

    # W15_02: Ice break without Silk Touch over solid -> water; with Silk Touch -> air; floating over air -> air
    reset_player(11.5, 100.0, 3.5)
    b.cmd("effect give DiffA haste 30 255 true")
    b.cmd("setblock 12 100 2 ice")
    b.cmd("setblock 12 100 4 ice")
    b.cmd("setblock 12 102 3 ice")
    b.cmd("give DiffA diamond_pickaxe[enchantments={silk_touch:1}] 1")
    b.select_slot(0)
    seq += 2; b.break_block_survival(12, 100, 4, 1, 0.25, seq, instant=True)
    silk_ok = b.block_is(12, 100, 4, "air")
    b.select_slot(1)
    seq += 2; b.break_block_survival(12, 100, 2, 1, 0.25, seq, instant=True)
    seq += 2; b.break_block_survival(12, 102, 3, 1, 0.25, seq, instant=True)
    res["W15_02_ice_break"] = {
        "hand_over_solid_is_water": b.block_is(12, 100, 2, "water"),
        "hand_over_air_is_air": b.block_is(12, 102, 3, "air"),
        "silk_over_solid_is_air": silk_ok,
    }

    # W15_03: Sponge water absorption + Wet Sponge Nether drying
    reset_player(18.5, 101.0, 2.5)
    b.cmd("fill 19 99 1 23 102 5 stone")
    b.cmd("fill 20 100 2 22 101 4 water")
    b.cmd("give DiffA sponge 1")
    b.select_slot(0)
    seq += 1; b.use_item_on(21, 99, 3, 1, 0, seq)
    b.pump(0.3)
    sponge_wet = b.block_is(21, 100, 3, "wet_sponge")
    water_gone = b.block_is(20, 100, 2, "air") and b.block_is(22, 101, 4, "air")
    b.cmd("gamemode creative DiffA")
    b.cmd("execute in minecraft:the_nether run tp DiffA 0.5 100 0.5", wait=1.0)
    b.send_player_loaded()
    b.pump(0.4)
    b.cmd("fill -2 99 -2 4 99 4 netherrack", wait=0.25)
    b.cmd("fill -2 100 -2 4 103 4 air", wait=0.25)
    b.cmd("tp DiffA 0.5 100 0.5", wait=0.25)
    b.send_move_pos(0.5, 100.0, 0.5, True)
    b.cmd("gamemode survival DiffA")
    b.cmd("clear DiffA")
    b.cmd("give DiffA wet_sponge 1")
    b.pump(0.3)
    b.select_slot(0); b.pump(0.1)
    seq += 1; b.use_item_on(2, 99, 1, 1, 0, seq)
    b.pump(0.3)
    nether_dry = b.block_is(2, 100, 1, "sponge")
    b.cmd("execute in minecraft:overworld run tp DiffA 26.5 100 2.5", wait=0.8)
    b.send_player_loaded()
    b.pump(0.4)
    b.send_move_pos(26.5, 100.0, 2.5, True)
    res["W15_03_sponge"] = {
        "sponge_turned_wet": sponge_wet,
        "water_absorbed": water_gone,
        "nether_wet_dried": nether_dry,
    }

    # W15_04: Cauldron (water, bottle, lava, stacked bucket scoop, powder_snow)
    reset_player(26.5, 100.0, 2.5)
    b.cmd("setblock 28 100 2 cauldron")
    b.cmd("give DiffA water_bucket 1")
    b.cmd("give DiffA glass_bottle 1")
    b.cmd("give DiffA lava_bucket 1")
    b.cmd("give DiffA powder_snow_bucket 1")
    b.cmd("give DiffA bucket 3")
    b.select_slot(0); seq += 1; b.use_item_on(28, 100, 2, 1, 0, seq); b.pump(0.15)
    c_water3 = b.block_is(28, 100, 2, "water_cauldron[level=3]")
    b.select_slot(1); seq += 1; b.use_item_on(28, 100, 2, 1, 0, seq); b.pump(0.15)
    c_water2 = b.block_is(28, 100, 2, "water_cauldron[level=2]")
    b.select_slot(2); seq += 1; b.use_item_on(28, 100, 2, 1, 0, seq); b.pump(0.15)
    c_lava = b.block_is(28, 100, 2, "lava_cauldron")
    b.select_slot(4); seq += 1; b.use_item_on(28, 100, 2, 1, 0, seq); b.pump(0.15)
    c_empty_after_lava = b.block_is(28, 100, 2, "cauldron")
    empty_bkt_cnt = b.item_count("bucket")
    lava_bkt_cnt = b.item_count("lava_bucket")
    b.select_slot(3); seq += 1; b.use_item_on(28, 100, 2, 1, 0, seq); b.pump(0.15)
    c_powder3 = b.block_is(28, 100, 2, "powder_snow_cauldron[level=3]")
    res["W15_04_cauldron"] = {
        "water_lvl3": c_water3,
        "bottle_to_lvl2": c_water2,
        "lava_fill": c_lava,
        "scoop_lava_empty": c_empty_after_lava,
        "empty_buckets_after_scoop": empty_bkt_cnt,
        "got_lava_bucket": lava_bkt_cnt == 1,
        "powder_snow_lvl3": c_powder3,
    }

    # W15_05: Composter (7 pumpkin_pie -> level 7 -> 20t tick -> level 8 -> right-click -> level 0 + bone_meal)
    reset_player(32.5, 100.0, 2.5)
    b.cmd("setblock 34 100 2 composter")
    b.cmd("give DiffA pumpkin_pie 8")
    b.select_slot(0)
    for _ in range(7):
        seq += 1; b.use_item_on(34, 100, 2, 1, 0, seq); b.pump(0.08)
    b.pump(0.15)
    comp_lvl7 = b.block_is(34, 100, 2, "composter[level=7]")
    b.pump(1.4)
    comp_lvl8 = b.block_is(34, 100, 2, "composter[level=8]")
    items_before = b.spawned_items
    seq += 1; b.use_item_on(34, 100, 2, 1, 0, seq); b.pump(0.25)
    comp_reset = b.block_is(34, 100, 2, "composter[level=0]")
    comp_dropped_bonemeal = b.spawned_items > items_before
    res["W15_05_composter"] = {
        "reached_lvl7": comp_lvl7,
        "ticked_to_lvl8": comp_lvl8,
        "harvest_reset_lvl0": comp_reset,
        "dropped_item": comp_dropped_bonemeal,
    }

    # W15_06: Ore XP + wrong tier drop denial + Silk Touch no XP
    reset_player(36.5, 100.0, 2.5)
    b.cmd("xp set DiffA 0 levels")
    b.cmd("xp set DiffA 0 points")
    b.cmd("setblock 37 100 2 diamond_ore")
    b.cmd("setblock 37 100 3 diamond_ore")
    b.cmd("setblock 37 100 4 diamond_ore")
    b.cmd("give DiffA wooden_pickaxe 1")
    b.cmd("give DiffA iron_pickaxe 1")
    b.cmd("give DiffA diamond_pickaxe[enchantments={silk_touch:1}] 1")
    b.cmd("effect give DiffA haste 30 255 true")
    b.select_slot(0)
    b.xp_total = 0; b.xp_level = 0
    items_before = b.spawned_items
    seq += 2; b.break_block_survival(37, 100, 2, 1, 0.25, seq, instant=True)
    b.pump(0.2)
    wood_no_drop = (b.spawned_items == items_before)
    wood_no_xp = (b.xp_total == 0 and b.xp_level == 0)
    b.select_slot(1)
    items_before = b.spawned_items
    seq += 2; b.break_block_survival(37, 100, 3, 1, 0.25, seq, instant=True)
    b.send_move_pos(37.5, 100.0, 3.5, True)
    b.pump(0.6)
    iron_dropped = (b.spawned_items > items_before)
    iron_gained_xp = (b.xp_total > 0 or b.xp_level > 0)
    xp_before_silk = (b.xp_level, b.xp_total)
    b.select_slot(2)
    seq += 2; b.break_block_survival(37, 100, 4, 1, 0.25, seq, instant=True)
    b.send_move_pos(37.5, 100.0, 4.5, True)
    b.pump(0.6)
    silk_no_extra_xp = ((b.xp_level, b.xp_total) == xp_before_silk)
    res["W15_06_ore_xp_tiers"] = {
        "wood_no_drop": wood_no_drop,
        "wood_no_xp": wood_no_xp,
        "iron_dropped": iron_dropped,
        "iron_gained_xp": iron_gained_xp,
        "silk_no_extra_xp": silk_no_extra_xp,
    }

    # W15_07: Powder Snow Bucket place & scoop (using UseItem raycast just like real MC client!)
    reset_player(2.5, 100.0, 10.5)
    b.cmd("give DiffA powder_snow_bucket 1")
    b.select_slot(0)
    seq += 1; b.use_item_on(4, 99, 10, 1, 0, seq); b.pump(0.15)
    ps_placed = b.block_is(4, 100, 10, "powder_snow")
    ps_bkt_empty = b.item_count("bucket") == 1
    yaw, pitch = look_at(2.5, 101.62, 10.5, 4.5, 100.5, 10.5)
    b.send_look(yaw, pitch, True); b.pump(0.06)
    seq += 1; b.use_item(0, seq, yaw, pitch); b.pump(0.2)
    ps_scooped = b.block_is(4, 100, 10, "air")
    ps_bkt_full = b.item_count("powder_snow_bucket") == 1
    res["W15_07_powder_snow_bucket"] = {
        "placed": ps_placed,
        "became_empty_bucket": ps_bkt_empty,
        "scooped": ps_scooped,
        "became_powder_bucket": ps_bkt_full,
    }

    # W15_08: Stacked empty buckets scooping water (via UseItem raycast) preserves remaining stack
    reset_player(10.5, 100.0, 10.5)
    b.cmd("setblock 12 98 10 stone")
    b.cmd("setblock 12 99 10 water")
    b.cmd("give DiffA bucket 4")
    b.select_slot(0)
    yaw, pitch = look_at(10.5, 101.62, 10.5, 12.5, 99.5, 10.5)
    b.send_look(yaw, pitch, True); b.pump(0.06)
    seq += 1; b.use_item(0, seq, yaw, pitch); b.pump(0.2)
    res["W15_08_bucket_stack"] = {
        "water_cleared": b.block_is(12, 99, 10, "air"),
        "remaining_empty_3": b.item_count("bucket") == 3,
        "got_water_bucket": b.item_count("water_bucket") == 1,
    }

    b.close()
    print(f"[{label}] DONE")
    return res

def main():
    WORK_W15.mkdir(parents=True, exist_ok=True)
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W15 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W15 / "crimson", C_PORT)
        van = run_suite("VANILLA", "127.0.0.1", V_PORT)
        cri = run_suite("CRIMSON", "127.0.0.1", C_PORT)
    finally:
        for pr in (v_proc, c_proc):
            if pr:
                try: pr.terminate(); pr.wait(timeout=10)
                except Exception:
                    try: pr.kill()
                    except Exception: pass
        for lg in (v_log, c_log):
            if lg:
                try: lg.close()
                except Exception: pass

    diffs = 0
    print("\n=== WAVE 15 SURVIVAL BLOCKS, TOOLS, CAULDRON, COMPOSTER, SPONGE, ICE, ORE XP ===")
    for k in sorted(van.keys()):
        all_non_vacuous = all(v is not False for v in cri[k].values())
        ok = (van[k] == cri[k]) and all_non_vacuous
        print(f"  [{'MATCH' if ok else 'DIFF '}] {k}:")
        print(f"    VANILLA: {van[k]}")
        if not ok:
            print(f"    CRIMSON: {cri[k]}")
            diffs += 1
    print(f"\nWAVE 15 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)

if __name__ == "__main__":
    main()
