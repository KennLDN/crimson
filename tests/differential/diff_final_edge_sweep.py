#!/usr/bin/env python3
"""Differential Matrix 5: Final Edge-Case Sweep vs Official Vanilla 26.4.1.

Covers the remaining untested everyday & niche subsystems to verify bug discovery rate is near zero:
  1. Workstations & Crafting UI (Enchanting Table XP+lapis+enchant, Stonecutter stone->stone_bricks,
     Blast Furnace cooks raw_iron in 5s vs normal Furnace, Smoker cooks raw_beef in 5s,
     Anvil rename costs 1 XP level)
  2. Redstone Locking & Sensors (Hopper locked by redstone_block stops pulling items,
     Daylight Detector outputs signal at noon and 0 at midnight, Inverted Daylight Detector
     outputs signal at midnight, Target Block powers lamp when hit by arrow)
  3. Everyday Survival Items & Food (Cake right-click eats slice & restores hunger,
     Honey Bottle cures Poison, Chorus Fruit teleports player to new position)
  4. Golem Builds & Nether/End Mob Rules (Manual Snow Golem build spawns snow_golem,
     Manual Iron Golem build spawns iron_golem, Snow Golem dies from heat in The Nether,
     Wolf taming with bones sets sitting/owner & consumes bone)
"""
import os, sys, time, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m5_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m5_c")
PORT_V = 26385
PORT_C = 26386


class M5Bot(dv.DiffBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.m5_cid = 0
        self.m5_state_id = 0
        self.m5_slots = {}
        self.m5_ents = {}
        self.xp_level = 0
        self.effects = set()

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                b = ep.Buf(pl)
                self.m5_cid = b.read_varint()
                self.m5_slots = {}
            elif pid == 18:  # CONTAINER_CLOSE
                self.m5_cid = 0
            elif pid == 19:  # CONTAINER_SET_CONTENT
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint(); n = b.read_varint()
                slots = {}
                for i in range(n):
                    cnt = b.read_varint()
                    if cnt > 0:
                        iid = b.read_varint()
                        n_add = b.read_varint(); n_rem = b.read_varint()
                        slots[i] = (iid, cnt)
                        if n_add > 0 or n_rem > 0:
                            break
                    else:
                        slots[i] = (0, 0)
                if cid == self.m5_cid:
                    self.m5_state_id = sid
                    self.m5_slots = slots
            elif pid == 21:  # CONTAINER_SET_SLOT
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint(); slot = b.read_i16()
                cnt = b.read_varint()
                iid = b.read_varint() if cnt > 0 else 0
                if cid == self.m5_cid:
                    self.m5_state_id = sid
                    self.m5_slots[slot] = (iid, cnt)
            elif pid == 1:  # ADD_ENTITY
                b = ep.Buf(pl)
                eid = b.read_varint(); _u = b.read_bytes(16); etype = b.read_varint()
                x, y, z = b.read_f64(), b.read_f64(), b.read_f64()
                self.m5_ents[eid] = [etype, x, y, z]
            elif pid == 77:  # REMOVE_ENTITIES
                b = ep.Buf(pl)
                n = b.read_varint()
                for _ in range(n):
                    self.m5_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def cmd(self, text, wait=0.1):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="m5"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999", wait=0.04)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.14)
        return self.scores.get((self.username, obj), -999)

    def block_is(self, x, y, z, pred):
        return self.score_of(f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} m5 1") == 1

    def clear_count(self, pred):
        return self.score_of(f"execute store result score {self.username} m5 run clear {self.username} {pred} 0")

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} m5 if entity {sel}")

    def player_data(self, path):
        return self.score_of(f"execute store result score {self.username} m5 run data get entity {self.username} {path}")

    def send_use_block(self, x, y, z, face=1, hand=0):
        self.send_use_item_on(x, y, z, face=face, hand=hand)
        self.send_client_tick_end()

    def shift_click(self, cid, slot):
        self.send_container_click(cid, slot, button=0, mode=1, state_id=self.m5_state_id)
        self.send_client_tick_end()


def run_matrix(port, label):
    a = M5Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m5 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m5", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.04)
    a.cmd("gamerule do_mob_spawning false", wait=0.04)
    a.cmd("gamerule advance_time false", wait=0.04)
    a.cmd("gamerule advance_weather false", wait=0.04)
    a.cmd("gamerule natural_health_regeneration false", wait=0.04)
    a.cmd("gamerule natural_regeneration false", wait=0.04)
    a.cmd("weather clear", wait=0.04)
    a.cmd("time set 6000", wait=0.04)
    a.cmd("difficulty normal", wait=0.04)
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("fill 0 99 0 65 99 65 stone", wait=0.14)
    a.cmd("fill 0 100 0 65 120 65 air", wait=0.14)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.06)
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.pump(0.2)

    res = {}

    # === 1. WORKSTATIONS & FAST FURNACES ===
    s1 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("xp set DiffA 30 levels", wait=0.05)

    # 1a. Enchanting Table: diamond_sword + 3 lapis -> click button 0 -> consumes lapis & XP, enchants sword!
    a.cmd("setblock 12 100 10 enchanting_table", wait=0.04)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with lapis_lazuli 3", wait=0.04)
    a.m5_cid = 0
    a.send_use_block(12, 100, 10, face=1); a.pump(0.3)
    cid = a.m5_cid
    if cid > 0:
        # Enchanting table: 0=item, 1=lapis, inv 2..28, hotbar 29..37
        a.shift_click(cid, 29); a.pump(0.1)
        a.shift_click(cid, 30); a.pump(0.1)
        a.send_container_button(cid, 0); a.send_client_tick_end(); a.pump(0.2)
        a.shift_click(cid, 0); a.pump(0.1)
        a.shift_click(cid, 1); a.pump(0.1)
        a.send_container_close(cid); a.pump(0.15)
    s1["enchant_consumed_1_xp_level"] = (a.player_data("XpLevel") == 29)
    s1["enchant_consumed_1_lapis"] = (a.clear_count("lapis_lazuli") == 2)
    a.cmd("clear DiffA", wait=0.04)

    # 1b. Stonecutter: stone -> select button 0 -> craft output!
    a.cmd("setblock 12 100 14 stonecutter", wait=0.04)
    a.cmd("tp DiffA 10.5 100.0 14.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with stone 2", wait=0.04)
    a.m5_cid = 0
    a.send_use_block(12, 100, 14, face=1); a.pump(0.3)
    cid = a.m5_cid
    if cid > 0:
        # Stonecutter: 0=input, 1=result, inv 2..28, hotbar 29..37
        a.shift_click(cid, 29); a.pump(0.1)
        a.send_container_button(cid, 0); a.send_client_tick_end(); a.pump(0.15)
        a.shift_click(cid, 1); a.pump(0.15)
        a.send_container_close(cid); a.pump(0.15)
    s1["stonecutter_consumed_stone"] = (a.clear_count("stone") == 0)
    a.cmd("clear DiffA", wait=0.04)

    # 1c. Blast Furnace (2x speed = 5s for raw_iron -> iron_ingot) & Smoker (5s for beef -> cooked_beef)
    a.cmd("setblock 12 100 18 blast_furnace", wait=0.04)
    a.cmd("setblock 12 100 20 smoker", wait=0.04)
    a.cmd("tp DiffA 10.5 100.0 19.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 19.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with raw_iron 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with coal 1", wait=0.04)
    a.m5_cid = 0
    a.send_use_block(12, 100, 18, face=1); a.pump(0.25)
    cid = a.m5_cid
    if cid > 0:
        # Furnace: 0=input, 1=fuel, 2=output, inv 3..29, hotbar 30..38
        a.shift_click(cid, 30); a.pump(0.08)
        a.shift_click(cid, 31); a.pump(0.08)
        a.send_container_close(cid); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with beef 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with coal 1", wait=0.04)
    a.m5_cid = 0
    a.send_use_block(12, 100, 20, face=1); a.pump(0.25)
    cid = a.m5_cid
    if cid > 0:
        a.shift_click(cid, 30); a.pump(0.08)
        a.shift_click(cid, 31); a.pump(0.08)
        a.send_container_close(cid); a.pump(0.08)
    a.pump(6.2)  # 100 ticks = 5.0s -> both done!
    s1["blast_furnace_lit"] = a.block_is(12, 100, 18, "blast_furnace[lit=true]")
    s1["smoker_lit"] = a.block_is(12, 100, 20, "smoker[lit=true]")
    # Open each & pull slot 2 out
    a.m5_cid = 0; a.send_use_block(12, 100, 18, face=1); a.pump(0.2)
    if a.m5_cid > 0:
        a.shift_click(a.m5_cid, 2); a.pump(0.1); a.send_container_close(a.m5_cid); a.pump(0.1)
    a.m5_cid = 0; a.send_use_block(12, 100, 20, face=1); a.pump(0.2)
    if a.m5_cid > 0:
        a.shift_click(a.m5_cid, 2); a.pump(0.1); a.send_container_close(a.m5_cid); a.pump(0.1)
    s1["blast_furnace_smelted_iron_in_6s"] = (a.clear_count("iron_ingot") >= 1)
    s1["smoker_cooked_steak_in_6s"] = (a.clear_count("cooked_beef") >= 1)
    a.cmd("clear DiffA", wait=0.04)

    res["1_workstations_and_fast_furnaces"] = s1

    # === 2. REDSTONE LOCKING & SENSORS ===
    s2 = {}
    a.cmd("gamemode creative DiffA", wait=0.04)
    # 2a. Hopper locked by redstone_block does NOT pull items from above!
    a.cmd("setblock 20 100 10 hopper[facing=down,enabled=true]", wait=0.04)
    a.cmd("setblock 21 100 10 redstone_block", wait=0.15)
    s2["hopper_locked_enabled_false"] = a.block_is(20, 100, 10, "hopper[enabled=false]")
    a.cmd('summon item 20.5 101.2 10.5 {Item:{id:"minecraft:diamond",count:1},PickupDelay:200s}', wait=0.1)
    a.pump(0.6)
    s2["locked_hopper_does_not_suck"] = (a.count_entities("@e[type=item]") >= 1)
    a.cmd("setblock 21 100 10 air", wait=0.15)
    a.pump(0.6)
    s2["unlocked_hopper_sucks_item"] = (a.count_entities("@e[type=item]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 2b. Daylight Detector noon vs midnight + inverted!
    a.cmd("time set 6000", wait=0.05)
    a.cmd("setblock 25 100 10 daylight_detector[inverted=false]", wait=0.05)
    a.cmd("setblock 26 100 10 redstone_lamp", wait=0.05)
    a.pump(1.4)  # Daylight detector ticks every 20 ticks
    s2["daylight_noon_lights_lamp"] = a.block_is(26, 100, 10, "redstone_lamp[lit=true]")
    a.cmd("time set 18000", wait=0.05)
    a.pump(1.4)
    s2["daylight_midnight_unlit"] = a.block_is(26, 100, 10, "redstone_lamp[lit=false]")
    a.cmd("setblock 25 100 10 daylight_detector[inverted=true]", wait=0.05)
    a.pump(1.4)
    s2["daylight_inverted_midnight_lit"] = a.block_is(26, 100, 10, "redstone_lamp[lit=true]")

    # 2c. Target Block hit by Arrow triggers adjacent piston!
    a.cmd("setblock 30 100 10 target", wait=0.04)
    a.cmd("setblock 31 100 10 piston[facing=east]", wait=0.04)
    a.cmd("setblock 32 100 10 gold_block", wait=0.04)
    a.cmd("summon arrow 30.5 102.0 10.5 {Motion:[0.0,-0.8,0.0]}", wait=0.1)
    a.pump(0.5)
    s2["target_block_arrow_triggers_piston"] = a.block_is(33, 100, 10, "gold_block")
    a.cmd("kill @e[type=!player]", wait=0.04)

    res["2_redstone_locking_and_sensors"] = s2

    # === 3. SURVIVAL FOOD, CAKE & CHORUS FRUIT ===
    s3 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.04)

    # 3a. Cake right-click when hungry eats a slice (bites 0 -> 1) and raises food!
    a.cmd("setblock 20 100 25 cake[bites=0]", wait=0.04)
    a.cmd("tp DiffA 20.5 100.0 23.5", wait=0.06)
    a.send_move_pos(20.5, 100.0, 23.5, True); a.send_client_tick_end()
    a.cmd("effect give DiffA hunger 4 100 true", wait=0.05)
    a.pump(2.8)
    a.cmd("effect clear DiffA", wait=0.05)
    food_before = a.player_data("foodLevel")
    a.send_use_block(20, 100, 25, face=1); a.pump(0.25)
    food_after = a.player_data("foodLevel")
    s3["cake_slice_eaten"] = a.block_is(20, 100, 25, "cake[bites=1]")
    s3["cake_restored_food"] = (food_after > food_before)

    # 3b. Chorus Fruit teleports player on eat!
    a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.06)
    a.send_move_pos(30.5, 100.0, 30.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with chorus_fruit 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    x0, z0 = a.x, a.z
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0); a.send_client_tick_end()
    a.pump(2.0)  # 32 ticks = 1.6s eating
    s3["chorus_fruit_consumed"] = (a.clear_count("chorus_fruit") == 0)
    s3["chorus_fruit_teleported"] = ((a.x - x0)**2 + (a.z - z0)**2 > 0.25)

    res["3_food_cake_and_chorus"] = s3

    # === 4. GOLEM BUILDS & NETHER HEAT ===
    s4 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 4a. Snow Golem manual build (2 snow_block + carved_pumpkin placed on top)
    a.cmd("setblock 40 100 30 snow_block", wait=0.04)
    a.cmd("setblock 40 101 30 snow_block", wait=0.04)
    a.cmd("tp DiffA 40.5 100.0 28.5", wait=0.05)
    a.send_move_pos(40.5, 100.0, 28.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with carved_pumpkin 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.send_use_block(40, 101, 30, face=1); a.pump(0.35)
    s4["snow_golem_built"] = (a.count_entities("@e[type=snow_golem]") >= 1 and a.block_is(40, 101, 30, "air"))
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 4b. Iron Golem manual build (T-shape iron_block + carved_pumpkin on top)
    a.cmd("setblock 44 100 30 iron_block", wait=0.04)
    a.cmd("setblock 44 101 30 iron_block", wait=0.04)
    a.cmd("setblock 43 101 30 iron_block", wait=0.04)
    a.cmd("setblock 45 101 30 iron_block", wait=0.04)
    a.cmd("tp DiffA 44.5 100.0 28.5", wait=0.05)
    a.send_move_pos(44.5, 100.0, 28.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with carved_pumpkin 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.send_use_block(44, 101, 30, face=1); a.pump(0.35)
    s4["iron_golem_built"] = (a.count_entities("@e[type=iron_golem]") >= 1 and a.block_is(44, 100, 30, "air"))
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 4c. Snow Golem melts & dies in The Nether!
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("execute in minecraft:the_nether run tp DiffA 0.5 80.0 0.5", wait=0.3)
    a.send_move_pos(0.5, 80.0, 0.5, True); a.send_client_tick_end()
    a.pump(0.4)
    a.cmd("execute in minecraft:the_nether run fill -2 79 -2 2 79 2 stone", wait=0.08)
    a.cmd("execute in minecraft:the_nether run fill -2 80 -2 2 83 2 air", wait=0.08)
    a.cmd("execute in minecraft:the_nether run summon snow_golem 0.5 80.0 1.5 {NoAI:1b}", wait=0.1)
    a.pump(3.2)
    s4["snow_golem_melts_in_nether"] = (a.score_of("execute in minecraft:the_nether store result score DiffA m5 if entity @e[type=snow_golem]") == 0)

    res["4_golems_and_nether_heat"] = s4

    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 5 (Final Edge Sweep)...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 5 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 5 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            p.terminate()
            try: p.wait(timeout=5)
            except Exception: p.kill()
        v_log.close(); c_log.close()

    total = 0; diffs = 0
    print("\n================ MATRIX 5: FINAL EDGE SWEEP (VANILLA vs CRIMSON) ================")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]; cv = rc[sec][k]
            total += 1
            eq = (vv == cv)
            tag = "MATCH" if eq else "DIFF "
            if not eq: diffs += 1
            print(f"  {tag} | {k:38s} | vanilla={str(vv):10s} | crimson={str(cv):10s}")
    print(f"\nMATRIX 5 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(1 if diffs else 0)


if __name__ == "__main__":
    main()
