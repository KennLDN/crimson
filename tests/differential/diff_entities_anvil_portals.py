#!/usr/bin/env python3
"""Differential Matrix 8: Anvil/Grindstone, Entities/Bosses/Shield-Disable, Portals/Fluids/Farming/XP
vs Official Vanilla 26.4.1."""
import os, sys, time, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m8_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m8_c")
PORT_V = 26395
PORT_C = 26396


class M8Bot(dv.DiffBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.m8_cid = 0
        self.m8_state_id = 0
        self.m8_ents = {}

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:
                b = ep.Buf(pl)
                self.m8_cid = b.read_varint()
            elif pid == 18:
                self.m8_cid = 0
            elif pid == 19:
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint()
                if cid == self.m8_cid: self.m8_state_id = sid
            elif pid == 1:
                b = ep.Buf(pl)
                eid = b.read_varint(); _u = b.read_bytes(16); etype = b.read_varint()
                x, y, z = b.read_f64(), b.read_f64(), b.read_f64()
                self.m8_ents[eid] = [etype, x, y, z]
            elif pid == 77:
                b = ep.Buf(pl)
                n = b.read_varint()
                for _ in range(n):
                    self.m8_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def cmd(self, text, wait=0.1):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="m8"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999", wait=0.04)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.14)
        return self.scores.get((self.username, obj), -999)

    def block_is(self, x, y, z, pred):
        return self.score_of(f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} m8 1") == 1

    def clear_count(self, pred):
        return self.score_of(f"execute store result score {self.username} m8 run clear {self.username} {pred} 0")

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} m8 if entity {sel}")

    def entity_health(self, sel):
        return self.score_of(f"execute store result score {self.username} m8 run data get entity {sel} Health 10") / 10.0

    def player_data(self, path):
        return self.score_of(f"execute store result score {self.username} m8 run data get entity {self.username} {path}")

    def find_ent(self, etype, x, y, z, r=6.0):
        best = None; bd = r * r
        for eid, (et, ex, ey, ez) in list(self.m8_ents.items()):
            if et != etype: continue
            d = (ex - x)**2 + (ey - y)**2 + (ez - z)**2
            if d < bd: bd = d; best = eid
        return best

    def use_block(self, x, y, z, face=1, hand=0):
        self.send_use_item_on(x, y, z, face=face, hand=hand)
        self.send_client_tick_end()

    def shift_click(self, cid, slot):
        self.send_container_click(cid, slot, button=0, mode=1, state_id=self.m8_state_id)
        self.send_client_tick_end()


def run_matrix(port, label):
    a = M8Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m8 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m8", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.04)
    a.cmd("gamerule do_mob_spawning false", wait=0.04)
    a.cmd("gamerule advance_time false", wait=0.04)
    a.cmd("gamerule advance_weather false", wait=0.04)
    a.cmd("weather clear", wait=0.04)
    a.cmd("time set 6000", wait=0.04)
    a.cmd("difficulty normal", wait=0.04)
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("fill 0 99 0 55 99 55 stone", wait=0.14)
    a.cmd("fill 0 100 0 55 120 55 air", wait=0.14)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.06)
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.pump(0.15)

    res = {}

    # === 1. ANVIL & GRINDSTONE DEEP MECHANICS ===
    s1 = {}
    # 1a. Falling Anvil from 6 blocks crushes Cow (> 4 HP damage)!
    a.cmd("summon cow 12.5 100.0 12.5 {NoAI:1b}", wait=0.08)
    hp_c0 = a.entity_health("@e[type=cow,limit=1]")
    a.cmd("setblock 12 106 12 anvil", wait=0.05)
    a.pump(1.2)
    hp_c1 = a.entity_health("@e[type=cow,limit=1]")
    s1["falling_anvil_hurts_cow"] = (a.count_entities("@e[type=cow]") == 0 or (hp_c0 - hp_c1) >= 4.0)
    a.cmd("kill @e[type=!player]", wait=0.04)
    a.cmd("setblock 12 100 12 air", wait=0.04)

    # 1b. Anvil raw-material repair (damaged iron_sword + iron_ingot) + Anvil rename costs 1 XP!
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("xp set DiffA 10 levels", wait=0.05)
    a.cmd("setblock 12 100 10 anvil", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with iron_sword[damage=150]", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.1 with iron_ingot 1", wait=0.05)
    a.m8_cid = 0
    a.use_block(12, 100, 10, face=1); a.pump(0.25)
    cid = a.m8_cid
    if cid > 0:
        # Anvil: 0=left, 1=right, 2=out, inv 3..29, hotbar 30..38
        a.shift_click(cid, 30); a.pump(0.08)
        a.shift_click(cid, 31); a.pump(0.08)
        a.shift_click(cid, 2); a.pump(0.12)
        a.send_container_close(cid); a.pump(0.15)
    s1["anvil_raw_material_repaired"] = (a.clear_count("iron_sword[damage=150]") == 0 and a.clear_count("iron_sword") == 1)
    s1["anvil_repair_consumed_ingot"] = (a.clear_count("iron_ingot") == 0)
    a.cmd("clear DiffA", wait=0.04)

    # 1c. Anvil rename costs 1 XP level!
    a.cmd("xp set DiffA 10 levels", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with iron_sword 1", wait=0.05)
    a.m8_cid = 0
    a.use_block(12, 100, 10, face=1); a.pump(0.25)
    cid = a.m8_cid
    if cid > 0:
        a.shift_click(cid, 30); a.pump(0.08)
        a.send_rename_item("Excalibur"); a.send_client_tick_end(); a.pump(0.12)
        a.shift_click(cid, 2); a.pump(0.12)
        a.send_container_close(cid); a.pump(0.15)
    s1["anvil_rename_cost_1_xp"] = (a.player_data("XpLevel") == 9)
    a.cmd("clear DiffA", wait=0.04)

    # 1d. Grindstone combines two damaged iron_swords into one repaired iron_sword!
    a.cmd("setblock 12 100 14 grindstone", wait=0.04)
    a.cmd("tp DiffA 10.5 100.0 14.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with iron_sword[damage=150]", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with iron_sword[damage=150]", wait=0.04)
    a.m8_cid = 0
    a.use_block(12, 100, 14, face=1); a.pump(0.25)
    cid = a.m8_cid
    if cid > 0:
        a.shift_click(cid, 30); a.pump(0.08)
        a.shift_click(cid, 31); a.pump(0.08)
        a.shift_click(cid, 2); a.pump(0.12)
        a.send_container_close(cid); a.pump(0.15)
    s1["grindstone_combined_repaired"] = (a.clear_count("iron_sword[damage=150]") == 0 and a.clear_count("iron_sword") == 1)
    a.cmd("clear DiffA", wait=0.04)

    res["1_anvil_and_grindstone"] = s1

    # === 2. ENTITIES, BOAT/MINECART BREAK, ENDERMAN & WITHER BUILD ===
    s2 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2a. Breaking a minecart with sword/punch drops minecart item!
    a.cmd("tp DiffA 20.5 100.0 10.5", wait=0.05)
    a.send_move_pos(20.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.cmd("summon minecart 20.5 100.1 12.0", wait=0.1)
    a.pump(0.2)
    mc_eid = a.find_ent(88, 20.5, 100.1, 12.0, r=4.0)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.1)
    if mc_eid is not None:
        for _ in range(3):
            a.send_attack(mc_eid); a.send_client_tick_end(); a.pump(0.2)
    s2["minecart_break_drops_item"] = (a.count_entities("@e[type=minecart]") == 0 and a.count_entities("@e[type=item]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2b. Enderman is immune to arrows (0 damage taken from arrow!)
    a.cmd("summon enderman 24.5 100.0 15.5 {NoAI:1b}", wait=0.08)
    a.cmd("effect give @e[type=enderman] slow_falling 10 0 true", wait=0.05)
    hp_e0 = a.entity_health("@e[type=enderman,limit=1]")
    a.cmd("summon arrow 24.5 103.5 15.5 {Motion:[0.0,-0.8,0.0]}", wait=0.08)
    a.pump(0.6)
    hp_e1 = a.entity_health("@e[type=enderman,limit=1]")
    print(f"  [{label}] enderman arrow hp: {hp_e0} -> {hp_e1}")
    s2["enderman_immune_to_arrow"] = (hp_e0 >= 39.0 and hp_e1 == hp_e0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2c. Manual Wither build (4 soul_sand T + 3 wither_skeleton_skull) spawns Wither!
    a.cmd("setblock 30 100 15 soul_sand", wait=0.04)
    a.cmd("setblock 30 101 15 soul_sand", wait=0.04)
    a.cmd("setblock 29 101 15 soul_sand", wait=0.04)
    a.cmd("setblock 31 101 15 soul_sand", wait=0.04)
    a.cmd("setblock 29 102 15 wither_skeleton_skull", wait=0.04)
    a.cmd("setblock 31 102 15 wither_skeleton_skull", wait=0.04)
    a.cmd("tp DiffA 30.5 100.0 13.0", wait=0.05)
    a.send_move_pos(30.5, 100.0, 13.0, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with wither_skeleton_skull 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.use_block(30, 101, 15, face=1); a.pump(0.45)
    s2["wither_manual_build_spawns"] = (a.count_entities("@e[type=wither]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.06)

    res["2_entities_vehicles_bosses"] = s2

    # === 3. PORTALS, FARMING, LEAVES, FULL-INV /GIVE & ORE XP ===
    s3 = {}
    a.cmd("gamemode creative DiffA", wait=0.04)
    # 3a. Breaking 1 obsidian frame block collapses adjacent nether_portal!
    a.cmd("fill 35 100 20 38 104 20 obsidian", wait=0.05)
    a.cmd("fill 36 101 20 37 103 20 air", wait=0.05)
    a.cmd("tp DiffA 36.5 100.0 18.5", wait=0.05)
    a.send_move_pos(36.5, 100.0, 18.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with flint_and_steel 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.use_block(36, 100, 20, face=1); a.pump(0.25)
    s3["nether_portal_lit"] = a.block_is(36, 101, 20, "nether_portal")
    a.cmd("setblock 35 101 20 air", wait=0.25)
    s3["nether_portal_collapses_on_break"] = a.block_is(36, 101, 20, "air") and a.block_is(37, 103, 20, "air")
    a.cmd("fill 35 100 20 38 104 20 air", wait=0.05)

    # 3b. Player-placed oak_leaves gets persistent=true!
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 40.5 100.0 23.5", wait=0.05)
    a.send_move_pos(40.5, 100.0, 23.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with oak_leaves 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.use_block(40, 99, 25, face=1); a.pump(0.2)
    s3["placed_leaves_persistent_true"] = a.block_is(40, 100, 25, "oak_leaves[persistent=true]")

    # 3c. Jumping on farmland tramples it to dirt!
    a.cmd("setblock 42 99 25 farmland", wait=0.05)
    a.cmd("tp DiffA 42.5 101.6 25.5", wait=0.06)
    a.send_move_pos(42.5, 101.6, 25.5, False); a.send_client_tick_end(); a.pump(0.06)
    a.send_move_pos(42.5, 100.8, 25.5, False); a.send_client_tick_end(); a.pump(0.06)
    a.send_move_pos(42.5, 99.9375, 25.5, True); a.send_client_tick_end(); a.pump(0.25)
    s3["jump_tramples_farmland_to_dirt"] = a.block_is(42, 99, 25, "dirt")

    # 3d. Breaking diamond_ore without Silk Touch drops XP (raises player XP or spawns experience_orb)!
    a.cmd("xp set DiffA 0 points", wait=0.04)
    a.cmd("xp set DiffA 0 levels", wait=0.04)
    a.cmd("tp DiffA 44.5 100.0 23.5", wait=0.05)
    a.send_move_pos(44.5, 100.0, 23.5, True); a.send_client_tick_end()
    a.cmd("setblock 44 100 25 diamond_ore", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_pickaxe[enchantments={efficiency:5}]", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.send_player_action(0, 44, 100, 25, face=1); a.send_client_tick_end()
    a.pump(0.45)
    a.send_player_action(3, 44, 100, 25, face=1); a.send_client_tick_end()
    a.pump(0.35)
    has_orb = (a.count_entities("@e[type=experience_orb]") >= 1)
    a.cmd("tp DiffA 44.5 100.0 25.5", wait=0.08)
    a.send_move_pos(44.5, 100.0, 25.5, True); a.send_client_tick_end()
    a.pump(0.4)
    s3["diamond_ore_drops_xp"] = (has_orb or a.player_data("XpTotal") > 0 or a.player_data("XpLevel") > 0)

    # 3e. /give when all 36 main inventory slots are full drops the overflow item on ground!
    a.cmd("kill @e[type=item]", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    for slot_i in range(9):
        a.cmd(f"item replace entity DiffA hotbar.{slot_i} with stone 64", wait=0.02)
    for slot_i in range(27):
        a.cmd(f"item replace entity DiffA inventory.{slot_i} with stone 64", wait=0.02)
    a.pump(0.1)
    a.cmd("give DiffA diamond 1", wait=0.15)
    s3["give_full_inv_drops_item"] = (a.count_entities("@e[type=item]") >= 1)
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=!player]", wait=0.04)

    res["3_portals_farming_xp_give"] = s3

    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 8...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 8 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 8 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            p.terminate()
            try: p.wait(timeout=5)
            except Exception: p.kill()
        v_log.close(); c_log.close()

    total = 0; diffs = 0
    print("\n================ MATRIX 8: ANVIL, ENTITIES, PORTALS & FARMING (VANILLA vs CRIMSON) ================")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]; cv = rc[sec][k]
            total += 1
            eq = (vv == cv)
            tag = "MATCH" if eq else "DIFF "
            if not eq: diffs += 1
            print(f"  {tag} | {k:38s} | vanilla={str(vv):10s} | crimson={str(cv):10s}")
    print(f"\nMATRIX 8 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(1 if diffs else 0)


if __name__ == "__main__":
    main()
