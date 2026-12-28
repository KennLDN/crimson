#!/usr/bin/env python3
"""
Blind-Spot Differential Suite 3: Deep Real-Playthrough Edge Cases vs Official Vanilla 26.4.1!
  1. Creative sword/trident/mace cannot break blocks + Creative 12m far-reach rejected
  2. Bed sleep: daytime refused, night with monster nearby refused, night clear skips, Nether bed explodes
  3. Mobs in Fire & Lava + Undead sunlight burning (open sky vs helmet vs roof)
  4. Wrong tool tier ore drops (wooden pick on iron_ore=0, stone pick on iron_ore=1,
     stone pick on diamond_ore=0, iron pick on diamond_ore=1)
  5. Water draining when source block removed
  6. Dropped item stack merging (2 nearby identical diamonds merge into 1 entity with count=2)
  7. Survival armor slot validation (cobblestone rejected in helmet slot 5)
  8. Closing Crafting Table returns input items to player inventory (no item loss!)
  9. Double Chest opens 54-slot MENU_GENERIC_9X6 (menu_type=5)
"""
import shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/deep_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/deep_c")
PORT_V = 26451
PORT_C = 26452


class DeepBot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
        self.open_cid = 0
        self.open_menu_type = -1
        self.exp_count = 0

    def _handle_play_packet(self, pid, payload):
        try:
            b = ep.Buf(payload)
            if pid == 113:  # SET_SCORE
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                self.open_cid = b.read_varint()
                self.open_menu_type = b.read_varint()
            elif pid == 37:  # EXPLODE
                self.exp_count += 1
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.10):
        self.send_command(text)
        self.pump(wait)

    def ensure_alive(self):
        if self.health <= 0.0:
            self.send_client_command(0)
            self.pump(0.35)

    def score_of(self, cmd_str, obj="dp"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} dp 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} dp run clear {self.username} {item_pred} 0"
        )

    def count_entities(self, sel):
        return self.score_of(
            f"execute store result score {self.username} dp if entity {sel}"
        )

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()


def run_suite(name, port):
    a = DeepBot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add dp dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar dp", wait=0.06)
    a.cmd("gamerule keep_inventory true", wait=0.06)
    a.cmd("gamerule spawn_mobs false", wait=0.06)
    a.cmd("gamerule do_mob_spawning false", wait=0.06)
    a.cmd("difficulty normal", wait=0.06)
    a.cmd("time set 6000", wait=0.06)
    a.cmd("weather clear", wait=0.06)
    a.cmd("fill -5 99 -5 55 99 55 stone", wait=0.18)
    a.cmd("fill -5 100 -5 55 115 55 air", wait=0.18)
    a.pump(0.2)

    res = {}

    # =========================================================================
    # 1. CREATIVE SWORD/TRIDENT/MACE NO-BREAK + FAR REACH REJECTED
    # =========================================================================
    c1 = {}
    a.cmd("gamemode creative DiffA", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.08)
    a.step_pos(10.5, 100.0, 10.5, -90.0, 0.0, True)

    for w_item in ("diamond_sword", "trident", "mace"):
        a.cmd("setblock 12 100 10 stone", wait=0.05)
        a.cmd(f"item replace entity DiffA hotbar.0 with {w_item} 1", wait=0.06)
        a.send_set_held_slot(0)
        a.send_player_action(0, 12, 100, 10, face=4)
        a.pump(0.20)
        c1[f"cre_{w_item}_cannot_break_stone"] = a.block_is(12, 100, 10, "stone")

    # Bare hand in Creative CAN break stone at 2m, CANNOT break stone at 12m!
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("setblock 12 100 10 stone", wait=0.05)
    a.cmd("setblock 22 100 10 stone", wait=0.05)
    a.send_player_action(0, 12, 100, 10, face=4)
    a.send_player_action(0, 22, 100, 10, face=4)
    a.pump(0.20)
    c1["cre_hand_2m_breaks"] = a.block_is(12, 100, 10, "air")
    c1["cre_hand_12m_rejected"] = a.block_is(22, 100, 10, "stone")
    a.cmd("setblock 22 100 10 air", wait=0.05)
    res["1_creative_rules"] = c1

    # =========================================================================
    # 2. BED SLEEP RULES (DAYTIME REFUSED, MONSTERS NEARBY REFUSED, NETHER EXPLODES)
    # =========================================================================
    b2 = {}
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("setblock 12 100 14 red_bed[facing=east,part=foot]", wait=0.05)
    a.cmd("setblock 13 100 14 red_bed[facing=east,part=head]", wait=0.05)
    a.cmd("tp DiffA 11.5 100.0 14.5", wait=0.08)
    a.step_pos(11.5, 100.0, 14.5, -90.0, 15.0, True)

    # 2a. Daytime -> does NOT skip time (stays ~6000)
    a.cmd("time set 6000", wait=0.06)
    a.send_use_item_on(12, 100, 14, face=1, hand=0)
    a.pump(0.45)
    t_day = (a.time_updates[-1]["clocks"][0][0] % 24000) if a.time_updates and 0 in a.time_updates[-1].get("clocks", {}) else -1
    b2["bed_daytime_refused"] = (5500 <= t_day <= 7500)

    # 2b. Night with Zombie 3 blocks away -> refuses sleep (stays ~18000!)
    a.cmd("time set 18000", wait=0.06)
    a.cmd("summon minecraft:zombie 15.5 100.0 14.5", wait=0.10)
    a.send_use_item_on(12, 100, 14, face=1, hand=0)
    a.pump(0.60)
    t_mon = (a.time_updates[-1]["clocks"][0][0] % 24000) if a.time_updates and 0 in a.time_updates[-1].get("clocks", {}) else -1
    b2["bed_monsters_nearby_refused"] = (17500 <= t_mon <= 19500)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("fill 12 100 14 13 100 14 air", wait=0.05)

    # 2c. Nether bed -> EXPLODES!
    a.cmd("gamemode creative DiffA", wait=0.06)
    a.cmd("execute in minecraft:the_nether run tp DiffA 10.5 70.0 10.5", wait=0.35)
    a.pump(0.5)
    a.cmd("fill 8 69 8 14 69 14 netherrack", wait=0.08)
    a.cmd("fill 8 70 8 14 73 14 air", wait=0.08)
    a.cmd("setblock 12 70 10 red_bed[facing=east,part=foot]", wait=0.06)
    a.cmd("setblock 13 70 10 red_bed[facing=east,part=head]", wait=0.06)
    a.step_pos(10.5, 70.0, 10.5, -90.0, 10.0, True)
    a.exp_count = 0
    a.send_use_item_on(12, 70, 10, face=1, hand=0)
    a.pump(0.50)
    b2["bed_nether_exploded"] = (a.exp_count > 0 and a.block_is(12, 70, 10, "air"))

    # Return to Overworld!
    a.cmd("execute in minecraft:overworld run tp DiffA 10.5 100.0 10.5", wait=0.35)
    a.pump(0.5)
    res["2_bed_rules"] = b2

    # =========================================================================
    # 3. MOB FIRE/LAVA DAMAGE & UNDEAD SUNLIGHT BURN (OPEN SKY vs HELMET vs ROOF)
    # =========================================================================
    m3 = {}
    a.cmd("gamemode creative DiffA", wait=0.06)
    a.cmd("time set 6000", wait=0.06)
    a.cmd("weather clear", wait=0.06)
    a.cmd("kill @e[type=!player]", wait=0.06)

    # 3a. Cow in lava dies within 2.5s; Blaze in lava survives!
    a.cmd("fill 18 100 18 22 101 22 stone", wait=0.06)
    a.cmd("fill 19 100 19 21 101 21 air", wait=0.06)
    a.cmd("fill 19 100 19 21 100 21 lava", wait=0.06)
    a.cmd("summon minecraft:cow 20.5 100.2 20.5", wait=0.08)
    a.cmd("summon minecraft:blaze 20.5 100.2 20.5", wait=0.08)
    a.pump(3.2)
    m3["cow_in_lava_died"] = (a.count_entities("@e[type=cow]") == 0)
    m3["blaze_in_lava_survived"] = (a.count_entities("@e[type=blaze]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("fill 18 100 18 22 101 22 air", wait=0.06)

    # 3b. Undead sunlight burn: bare zombie in open sky burns & dies; helmeted zombie survives; roofed zombie survives!
    a.cmd("fill 26 103 18 30 103 22 stone", wait=0.06)  # solid roof
    # Trap each zombie in a 1x1 stone ring so it doesn't wander out from under the roof
    for zx in (20, 24, 28):
        for zy in (100, 101):
            a.cmd(f"setblock {zx-1} {zy} 20 stone", wait=0.02)
            a.cmd(f"setblock {zx+1} {zy} 20 stone", wait=0.02)
            a.cmd(f"setblock {zx} {zy} 19 stone", wait=0.02)
            a.cmd(f"setblock {zx} {zy} 21 stone", wait=0.02)
    # Give bare zombie low HP (Health:4f) so daylight fire kills it in ~4s!
    a.cmd("summon minecraft:zombie 20.5 100.0 20.5 {Health:4f}", wait=0.08)
    a.cmd('summon minecraft:zombie 24.5 100.0 20.5 {Health:4f,equipment:{head:{id:"minecraft:iron_helmet",count:1}}}', wait=0.08)
    a.cmd("summon minecraft:zombie 28.5 100.0 20.5 {Health:4f}", wait=0.08)
    a.pump(5.5)
    m3["zombie_open_sky_burned"] = (a.count_entities("@e[type=zombie,x=20.5,y=100.0,z=20.5,distance=..1.5]") == 0)
    m3["zombie_helmet_safe_in_sun"] = (a.count_entities("@e[type=zombie,x=24.5,y=100.0,z=20.5,distance=..1.5]") >= 1)
    m3["zombie_under_roof_safe"] = (a.count_entities("@e[type=zombie,x=28.5,y=100.0,z=20.5,distance=..1.5]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("fill 18 100 18 32 104 23 air", wait=0.08)
    res["3_mob_fire_lava_sun"] = m3

    # =========================================================================
    # 4. WRONG TOOL TIER ORE DROPS
    # =========================================================================
    t4 = {}
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.cmd("tp DiffA 10.5 100.0 25.5", wait=0.08)
    a.step_pos(10.5, 100.0, 25.5, -90.0, 0.0, True)

    def mine_check(ore, tool, drop_item, dig_s):
        a.cmd("kill @e[type=!player]", wait=0.05)
        a.cmd("clear DiffA", wait=0.06)
        a.cmd(f"setblock 12 100 25 {ore}", wait=0.06)
        a.cmd(f"item replace entity DiffA hotbar.0 with {tool} 1", wait=0.06)
        a.send_set_held_slot(0)
        a.cmd("tp DiffA 10.5 100.0 25.5", wait=0.06)
        a.step_pos(10.5, 100.0, 25.5, -90.0, 0.0, True)
        a.send_player_action(0, 12, 100, 25, face=4)
        a.pump(dig_s)
        a.send_player_action(3, 12, 100, 25, face=4)
        a.pump(0.25)
        a.cmd("tp DiffA 12.5 100.0 25.5", wait=0.08)
        a.step_pos(12.5, 100.0, 25.5, 0.0, 0.0, True)
        a.pump(0.55)
        return a.clear_count(drop_item)

    t4["wood_pick_iron_ore_0_drops"] = (mine_check("iron_ore", "wooden_pickaxe", "raw_iron", 7.6) == 0)
    t4["stone_pick_iron_ore_1_drop"] = (mine_check("iron_ore", "stone_pickaxe", "raw_iron", 1.3) >= 1)
    t4["stone_pick_diamond_ore_0_drops"] = (mine_check("diamond_ore", "stone_pickaxe", "diamond", 3.9) == 0)
    t4["iron_pick_diamond_ore_1_drop"] = (mine_check("diamond_ore", "iron_pickaxe", "diamond", 0.9) >= 1)
    res["4_tool_tiers"] = t4

    # =========================================================================
    # 5. WATER DRAINING, ITEM STACK MERGING, ARMOR REJECTION, CRAFT RETURN, DOUBLE CHEST
    # =========================================================================
    w5 = {}
    # 5a. Water draining when source block removed!
    a.cmd("setblock 35 100 35 water", wait=0.08)
    a.pump(1.0)
    flowed = not a.block_is(36, 100, 35, "air")
    a.cmd("setblock 35 100 35 air", wait=0.08)
    a.pump(2.0)
    w5["water_flowed_then_drained_cleanly"] = (flowed and a.block_is(36, 100, 35, "air") and a.block_is(37, 100, 35, "air"))

    # 5b. Dropped item stack merging: 2 separate diamonds at same spot -> merge into 1 entity!
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("tp DiffA 40.5 100.0 40.5", wait=0.06)
    a.cmd('summon item 35.5 100.2 35.5 {Item:{id:"minecraft:diamond",count:1},PickupDelay:40}', wait=0.06)
    a.cmd('summon item 35.6 100.2 35.5 {Item:{id:"minecraft:diamond",count:1},PickupDelay:40}', wait=0.06)
    a.pump(2.4)
    w5["two_diamonds_merged_into_1_entity"] = (a.count_entities("@e[type=item]") == 1)
    a.cmd("kill @e[type=!player]", wait=0.06)

    # 5c. Armor slot validation: cannot put cobblestone into helmet slot 5 in Survival!
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with cobblestone 4", wait=0.08)
    a.send_container_click(0, 36, button=0, mode=0, state_id=1)  # pick up cobblestone
    a.pump(0.10)
    a.send_container_click(0, 5, button=0, mode=0, state_id=2)   # try placing into helmet slot 5!
    a.pump(0.15)
    a.send_container_click(0, 36, button=0, mode=0, state_id=3)  # put back
    a.pump(0.15)
    w5["armor_slot_rejects_cobblestone"] = (a.clear_count("cobblestone") == 4)

    # 5d. Closing Crafting Table returns items left in 3x3 grid!
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with emerald 3", wait=0.08)
    a.cmd("setblock 42 100 40 crafting_table", wait=0.06)
    a.cmd("tp DiffA 40.5 100.0 40.5", wait=0.08)
    a.step_pos(40.5, 100.0, 40.5, -90.0, 0.0, True)
    a.open_cid = 0
    a.send_use_item_on(42, 100, 40, face=4, hand=0)
    a.pump(0.25)
    ccid = a.open_cid
    if ccid > 0:
        # Crafting menu: slot 0=out, 1..9=grid, 10..36=main, 37..45=hotbar!
        a.send_container_click(ccid, 37, button=0, mode=0, state_id=1)  # pick up 3 emeralds
        a.pump(0.10)
        a.send_container_click(ccid, 1, button=0, mode=0, state_id=2)   # put in craft slot 1
        a.pump(0.10)
        a.send_container_close(ccid)
        a.pump(0.25)
    w5["craft_close_returned_3_emeralds"] = (a.clear_count("emerald") == 3)
    a.cmd("setblock 42 100 40 air", wait=0.05)

    # 5e. Double Chest opens 54-slot MENU_GENERIC_9X6 (menu_type=5)!
    a.cmd("setblock 42 100 42 chest[facing=west,type=right]", wait=0.06)
    a.cmd("setblock 42 100 43 chest[facing=west,type=left]", wait=0.06)
    a.cmd("tp DiffA 40.5 100.0 42.5", wait=0.08)
    a.step_pos(40.5, 100.0, 42.5, -90.0, 0.0, True)
    a.open_cid = 0; a.open_menu_type = -1
    a.send_use_item_on(42, 100, 42, face=4, hand=0)
    a.pump(0.25)
    w5["double_chest_is_9x6"] = (a.open_menu_type == 5)
    if a.open_cid > 0:
        a.send_container_close(a.open_cid)
    res["5_drain_merge_inv_chest"] = w5

    a.close()
    return res


def main():
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Blind-Spot Suite 3 (Deep Edge Cases)...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Running on Vanilla...")
        v_res = run_suite("vanilla", PORT_V)
        print("Running on Crimson...")
        c_res = run_suite("crimson", PORT_C)

        print("\n================ BLIND-SPOT SUITE 3: DEEP EDGE CASES (VANILLA vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            vv = v_res[sec]; cv = c_res.get(sec, {})
            print(f"\n[{sec}]")
            for k in vv:
                eq = (vv[k] == cv.get(k))
                mark = "MATCH" if eq else "DIFF "
                if not eq:
                    diffs.append((sec, k, vv[k], cv.get(k)))
                print(f"  {mark} {k:38s} vanilla={vv[k]!r:8s} crimson={cv.get(k)!r}")
        print(f"\nTOTAL SUITE 3 DIFFS: {len(diffs)}")
        for s, k, vv, cv in diffs:
            print(f"  - {s}.{k}: vanilla={vv!r} vs crimson={cv!r}")
        sys.exit(1 if diffs else 0)
    finally:
        for p in (v_proc, c_proc):
            if p:
                try:
                    p.terminate(); p.wait(timeout=8)
                except Exception:
                    p.kill()
        for f in (v_log, c_log):
            if f:
                f.close()


if __name__ == "__main__":
    main()
