#!/usr/bin/env python3
"""Differential Matrix 7: Enchants/Tools/XP, Modern 1.21+ (Copper Bulb/Mace/Wind Charge/Crafter),
& Vitals/Difficulty (Starvation, Powder Snow, Soul Fire, Bubble Columns) vs Official Vanilla 26.4.1."""
import os, sys, time, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m7_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m7_c")
PORT_V = 26393
PORT_C = 26394


class M7Bot(dv.DiffBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.m7_ents = {}
        self.m7_cid = 0
        self.m7_state_id = 0

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:
                b = ep.Buf(pl)
                self.m7_cid = b.read_varint()
            elif pid == 18:
                self.m7_cid = 0
            elif pid == 19:
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint()
                if cid == self.m7_cid: self.m7_state_id = sid
            elif pid == 1:
                b = ep.Buf(pl)
                eid = b.read_varint(); _u = b.read_bytes(16); etype = b.read_varint()
                x, y, z = b.read_f64(), b.read_f64(), b.read_f64()
                self.m7_ents[eid] = [etype, x, y, z]
            elif pid == 77:
                b = ep.Buf(pl)
                n = b.read_varint()
                for _ in range(n):
                    self.m7_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def cmd(self, text, wait=0.1):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="m7"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999", wait=0.04)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.14)
        return self.scores.get((self.username, obj), -999)

    def block_is(self, x, y, z, pred):
        return self.score_of(f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} m7 1") == 1

    def clear_count(self, pred):
        return self.score_of(f"execute store result score {self.username} m7 run clear {self.username} {pred} 0")

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} m7 if entity {sel}")

    def entity_health(self, sel):
        return self.score_of(f"execute store result score {self.username} m7 run data get entity {sel} Health 10") / 10.0

    def find_ent(self, etype, x, y, z, r=6.0):
        best = None; bd = r * r
        for eid, (et, ex, ey, ez) in list(self.m7_ents.items()):
            if et != etype: continue
            d = (ex - x)**2 + (ey - y)**2 + (ez - z)**2
            if d < bd: bd = d; best = eid
        return best

    def break_block_surv(self, x, y, z, hold_s=0.45):
        self.send_player_action(0, x, y, z, face=1); self.send_client_tick_end()
        self.pump(hold_s)
        self.send_player_action(3, x, y, z, face=1); self.send_client_tick_end()
        self.pump(0.2)


def run_matrix(port, label):
    a = M7Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m7 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m7", wait=0.05)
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
    a.cmd("fill 0 99 0 50 99 50 stone", wait=0.14)
    a.cmd("fill 0 100 0 50 120 50 air", wait=0.14)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.06)
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.pump(0.15)

    res = {}

    # === 1. ENCHANTS, SILK TOUCH, FORTUNE, MENDING & BOW INFINITY ===
    s1 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 1a. Silk Touch mines glass, grass_block, stone, diamond_ore intact!
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with diamond_pickaxe[enchantments={silk_touch:1,efficiency:5}]", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.cmd("setblock 10 100 12 glass", wait=0.04)
    a.break_block_surv(10, 100, 12, hold_s=0.65)
    a.cmd("setblock 10 100 12 diamond_ore", wait=0.04)
    a.break_block_surv(10, 100, 12, hold_s=0.55)
    a.cmd("tp DiffA 10.5 100.0 12.0", wait=0.08)
    a.send_move_pos(10.5, 100.0, 12.0, True); a.send_client_tick_end()
    a.pump(0.35)
    s1["silk_touch_drops_glass"] = (a.clear_count("glass") == 1)
    s1["silk_touch_drops_diamond_ore"] = (a.clear_count("diamond_ore") == 1)
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=item]", wait=0.04)

    # 1b. Mending repairs damaged diamond_pickaxe on XP orb pickup!
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with diamond_pickaxe[damage=100,enchantments={mending:1}]", wait=0.06)
    a.send_set_held_slot(0); a.pump(0.05)
    a.cmd("summon experience_orb 10.5 100.2 10.5 {Value:50s}", wait=0.1)
    a.pump(0.6)
    # After mending with 50 XP (100 durability), damage should be 0 (matches damage=0 or < 100)!
    s1["mending_repaired_pickaxe"] = (a.clear_count("diamond_pickaxe[damage=100]") == 0 and a.clear_count("diamond_pickaxe") == 1)
    a.cmd("clear DiffA", wait=0.04)

    # 1c. Bow with Infinity does NOT consume the 1 arrow when shot!
    a.cmd("item replace entity DiffA hotbar.0 with bow[enchantments={infinity:1}]", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.1 with arrow 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0); a.send_client_tick_end()
    a.pump(0.45)
    a.send_player_action(5, 0, 0, 0, face=0); a.send_client_tick_end()  # RELEASE_USE_ITEM
    a.pump(0.25)
    s1["bow_infinity_keeps_arrow"] = (a.clear_count("arrow") == 1)
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=!player]", wait=0.04)

    # 1d. Fortune III on 6 diamond_ore drops > 6 diamonds on average (deterministic with 8 ores!)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_pickaxe[enchantments={fortune:3,efficiency:5}]", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    for k in range(8):
        a.cmd("setblock 10 100 12 diamond_ore", wait=0.03)
        a.break_block_surv(10, 100, 12, hold_s=0.45)
    a.cmd("tp DiffA 10.5 100.0 12.0", wait=0.08)
    a.send_move_pos(10.5, 100.0, 12.0, True); a.send_client_tick_end()
    a.pump(0.4)
    s1["fortune3_multiplies_diamonds"] = (a.clear_count("diamond") > 8)
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=!player]", wait=0.04)

    res["1_enchants_tools_xp"] = s1

    # === 2. MODERN 1.21+ / 26.4.1 MECHANICS (COPPER BULB, MACE, WIND CHARGE, CRAFTER) ===
    s2 = {}
    a.cmd("gamemode creative DiffA", wait=0.04)

    # 2a. Copper Bulb T-flip-flop + Comparator output 15 when lit!
    a.cmd("setblock 20 100 10 copper_bulb[lit=false,powered=false]", wait=0.04)
    a.cmd("setblock 21 100 10 comparator[facing=west,mode=compare]", wait=0.04)
    a.cmd("setblock 22 100 10 redstone_lamp", wait=0.04)
    a.cmd("setblock 19 100 10 redstone_block", wait=0.25)
    s2["copper_bulb_turns_lit_on_pulse"] = a.block_is(20, 100, 10, "copper_bulb[lit=true]")
    a.cmd("setblock 19 100 10 air", wait=0.25)
    s2["copper_bulb_stays_lit_unpowered"] = a.block_is(20, 100, 10, "copper_bulb[lit=true]")
    s2["copper_bulb_comparator_lights_lamp"] = a.block_is(22, 100, 10, "redstone_lamp[lit=true]")
    a.cmd("setblock 19 100 10 redstone_block", wait=0.25)
    s2["copper_bulb_toggles_off_2nd_pulse"] = a.block_is(20, 100, 10, "copper_bulb[lit=false]")
    a.cmd("fill 19 100 10 22 100 10 air", wait=0.04)

    # 2b. Mace smash attack while falling 6 blocks deals huge bonus damage (>15 HP)!
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("summon iron_golem 25.5 100.0 15.5 {NoAI:1b}", wait=0.1)
    a.pump(0.2)
    ig_eid = a.find_ent(73, 25.5, 100.0, 15.5, r=4.0)
    a.cmd("item replace entity DiffA hotbar.0 with mace 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.1)
    # Simulate 6-block fall right onto iron golem & strike while airborne!
    a.cmd("tp DiffA 25.5 106.5 14.5", wait=0.06)
    a.send_move_pos(25.5, 106.5, 14.5, False); a.send_client_tick_end(); a.pump(0.06)
    for fy in (105.5, 104.2, 102.7, 101.2):
        a.send_move_pos(25.5, fy, 14.5, False); a.send_client_tick_end(); a.pump(0.05)
    hp_ig0 = a.entity_health("@e[type=iron_golem,limit=1]")
    if ig_eid is not None:
        a.send_attack(ig_eid); a.send_client_tick_end()
    a.send_move_pos(25.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.pump(0.25)
    hp_ig1 = a.entity_health("@e[type=iron_golem,limit=1]")
    s2["mace_smash_deals_gt15_dmg"] = ((hp_ig0 - hp_ig1) > 15.0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2c. Wind Charge flips a lever / oak_door!
    a.cmd("setblock 30 100 15 lever[face=floor,powered=false]", wait=0.05)
    a.cmd("tp DiffA 30.5 100.0 13.0", wait=0.06)
    a.send_move_pos_rot(30.5, 100.0, 13.0, 0.0, 28.0, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with wind_charge 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.send_use_item(hand=0, yaw=0.0, pitch=28.0); a.send_client_tick_end()
    a.pump(0.55)
    s2["wind_charge_flips_lever"] = a.block_is(30, 100, 15, "lever[powered=true]")
    a.cmd("kill @e[type=!player]", wait=0.04)

    res["2_modern_1_21_mechanics"] = s2

    # === 3. VITALS & ENVIRONMENTAL HAZARDS (POWDER SNOW, SOUL FIRE, STARVATION) ===
    s3 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.04)

    # 3a. Powder Snow freezes bare player vs leather boots keeps player safe!
    a.cmd("fill 35 100 20 35 101 20 powder_snow", wait=0.05)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("tp DiffA 35.5 100.0 20.5", wait=0.06)
    a.send_move_pos(35.5, 100.0, 20.5, True); a.send_client_tick_end()
    hp_ps0 = a.health
    a.pump(9.5)  # 140 ticks (7s) to freeze + 40 ticks (2s) for first freeze damage
    s3["powder_snow_freezes_bare"] = (a.health < hp_ps0)

    a.cmd("tp DiffA 33.5 100.0 20.5", wait=0.06)
    a.send_move_pos(33.5, 100.0, 20.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA armor.feet with leather_boots 1", wait=0.05)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.pump(1.0)
    a.cmd("tp DiffA 35.5 100.0 20.5", wait=0.06)
    a.send_move_pos(35.5, 100.0, 20.5, True); a.send_client_tick_end()
    hp_lb0 = a.health
    a.pump(8.5)
    s3["leather_boots_blocks_freeze"] = (a.health == hp_lb0)
    a.cmd("fill 35 100 20 35 101 20 air", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)

    # 3b. Soul Fire deals 2.0 HP per hit vs regular Fire 1.0 HP!
    a.cmd("setblock 40 99 20 soul_sand", wait=0.04)
    a.cmd("setblock 40 100 20 soul_fire", wait=0.04)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.pump(0.5)
    hp_sf0 = a.health
    a.cmd("tp DiffA 40.5 100.0 20.5", wait=0.05)
    a.send_move_pos(40.5, 100.0, 20.5, True); a.send_client_tick_end()
    a.pump(0.3)
    a.cmd("tp DiffA 38.5 100.0 20.5", wait=0.05)
    a.send_move_pos(38.5, 100.0, 20.5, True); a.send_client_tick_end()
    a.cmd("setblock 38 100 20 water", wait=0.05)  # extinguish immediately
    a.pump(0.15)
    a.cmd("setblock 38 100 20 air", wait=0.04)
    s3["soul_fire_deals_2hp"] = (round(hp_sf0 - a.health, 1) >= 2.0)

    # 3c. Starvation stops at 10 HP on Easy!
    a.cmd("difficulty easy", wait=0.04)
    a.cmd("tp DiffA 42.5 100.0 25.5", wait=0.05)
    a.send_move_pos(42.5, 100.0, 25.5, True); a.send_client_tick_end()
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("damage DiffA 9 generic", wait=0.1)  # drop to 11 HP
    a.cmd("effect give DiffA hunger 10 120 true", wait=0.05)
    a.pump(9.5)  # drains saturation (5) + food (20) to 0
    a.cmd("effect clear DiffA", wait=0.05)
    a.pump(6.0)  # 80 ticks = 4s for starvation tick -> drops 11 -> 10, then stops at 10!
    s3["starvation_easy_stops_at_10"] = (a.health == 10.0)

    res["3_vitals_and_hazards"] = s3

    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 7...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 7 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 7 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            p.terminate()
            try: p.wait(timeout=5)
            except Exception: p.kill()
        v_log.close(); c_log.close()

    total = 0; diffs = 0
    print("\n================ MATRIX 7: ENCHANTS, MODERN 1.21+ & VITALS (VANILLA vs CRIMSON) ================")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]; cv = rc[sec][k]
            total += 1
            eq = (vv == cv)
            tag = "MATCH" if eq else "DIFF "
            if not eq: diffs += 1
            print(f"  {tag} | {k:38s} | vanilla={str(vv):10s} | crimson={str(cv):10s}")
    print(f"\nMATRIX 7 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(1 if diffs else 0)


if __name__ == "__main__":
    main()
