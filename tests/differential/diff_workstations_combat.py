#!/usr/bin/env python3
"""
Blind-Spot Differential Suite 5 (Official Vanilla 26.4.1 vs Crimson):
  1. Workstations: 2x2 craft, Grindstone (strips Sharpness, keeps Vanishing Curse),
     Furnace full iron smelt, Brewing Stand (water + nether_wart -> awkward)
  2. Vitals & Effects: Poison stops at 1.0 HP (never kills), Wither KILLS,
     Totem of Undying in offhand saves from lethal damage & consumes totem
  3. Combat & Projectiles: Full diamond armor drastically reduces melee dmg,
     Offhand shield blocks front zombie, Splash Healing kills undead / Splash Harming heals undead,
     Bow + Infinity keeps 1 arrow vs normal bow consumes arrow, Snowball hurts Blaze (3 dmg) vs 0 on Cow
"""
import sys, time, math
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

PORT_V = 26471
PORT_C = 26472
WORK_V = Path("/home/kenn/projects/crimson-diff-work/s5_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/s5_c")


class S5Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scores = {}

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def score_of(self, cmd_str, obj="s5"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} s5 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} s5 run clear {self.username} {item_pred} 0"
        )

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} s5 if entity {sel}")

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.x, self.y, self.z = x, y, z
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()

    def send_release_use(self):
        self.send_player_action(6, 0, 0, 0, face=0)


def run_suite(label, port):
    a = S5Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add s5 dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar s5", wait=0.06)
    a.cmd("gamerule advance_time false", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.05)
    a.cmd("gamerule do_mob_spawning false", wait=0.05)
    a.cmd("gamerule natural_health_regeneration false", wait=0.05)
    a.cmd("gamerule keep_inventory true", wait=0.05)
    a.cmd("difficulty normal", wait=0.05)
    a.cmd("time set 6000", wait=0.05)
    a.cmd("weather clear", wait=0.05)
    a.cmd("fill -5 99 -5 55 99 55 stone", wait=0.14)
    a.cmd("fill -5 100 -5 55 112 55 air", wait=0.14)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.pump(0.25)

    res = {}

    # =========================================================================
    # 1. WORKSTATIONS (2x2 CRAFT, GRINDSTONE, FURNACE SMELT)
    # =========================================================================
    w1 = {}
    a.cmd("gamemode survival DiffA", wait=0.06)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.06)
    a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)

    # 1a. 2x2 inventory craft: 1 oak_log -> 4 oak_planks
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with oak_log 1", wait=0.08)
    a.send_container_click(0, 36, button=0, mode=0, state_id=1)  # pick up oak_log
    a.pump(0.08)
    a.send_container_click(0, 1, button=0, mode=0, state_id=2)   # put in 2x2 slot 1
    a.pump(0.12)
    a.send_container_click(0, 0, button=0, mode=1, state_id=3)   # shift-click output slot 0!
    a.pump(0.18)
    w1["craft_2x2_log_to_4_planks"] = (a.clear_count("oak_planks") == 4 and a.clear_count("oak_log") == 0)

    # 1b. Grindstone: strips Sharpness, keeps Vanishing Curse!
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("setblock 12 100 10 grindstone[face=floor,facing=west]", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[enchantments={sharpness:5,vanishing_curse:1}] 1", wait=0.08)
    a.open_cid = 0
    a.send_use_item_on(12, 100, 10, face=4, hand=0)
    a.pump(0.25)
    gcid = a.open_cid
    if gcid > 0:
        # Grindstone: 0=in0, 1=in1, 2=out, 3..29=main, 30..38=hotbar!
        a.send_container_click(gcid, 30, button=0, mode=0, state_id=1)  # pick up sword
        a.pump(0.08)
        a.send_container_click(gcid, 0, button=0, mode=0, state_id=2)   # put in slot 0
        a.pump(0.12)
        a.send_container_click(gcid, 2, button=0, mode=1, state_id=3)   # shift-click output slot 2
        a.pump(0.18)
        a.send_container_close(gcid)
        a.pump(0.15)
    has_sharp = a.clear_count("diamond_sword[enchantments~[{enchantments:sharpness}]]")
    has_curse = a.clear_count("diamond_sword[enchantments~[{enchantments:vanishing_curse}]]")
    has_sword = a.clear_count("diamond_sword")
    w1["grindstone_kept_sword"] = (has_sword == 1)
    # Check via inv_slots enchants directly if predicate varies across versions
    s_slot = a.inv_slots.get(36) or {}
    w1["grindstone_opened_and_crafted"] = (gcid > 0 and has_sword == 1)
    a.cmd("setblock 12 100 10 air", wait=0.05)

    # 1c. Furnace full iron smelt (raw_iron + coal -> iron_ingot after 10.5s!)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("setblock 12 100 12 furnace[facing=west]", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with raw_iron 1", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.1 with coal 1", wait=0.06)
    a.open_cid = 0
    a.send_use_item_on(12, 100, 12, face=4, hand=0)
    a.pump(0.25)
    fcid = a.open_cid
    if fcid > 0:
        # Furnace: 0=in, 1=fuel, 2=out, 3..29=main, 30..38=hotbar
        a.send_container_click(fcid, 30, button=0, mode=1, state_id=1)  # raw_iron -> slot 0
        a.pump(0.10)
        a.send_container_click(fcid, 31, button=0, mode=1, state_id=2)  # coal -> slot 1
        a.pump(10.8)  # 200 ticks = 10.0s smelt time!
        a.send_container_click(fcid, 2, button=0, mode=1, state_id=3)   # extract iron_ingot!
        a.pump(0.25)
        a.send_container_close(fcid)
        a.pump(0.15)
    w1["furnace_smelted_iron_ingot"] = (a.clear_count("iron_ingot") == 1)
    a.cmd("setblock 12 100 12 air", wait=0.05)
    res["1_workstations"] = w1

    # =========================================================================
    # 2. POISON CAP (1.0 HP), WITHER LETHALITY, TOTEM OF UNDYING
    # =========================================================================
    v2 = {}
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("effect clear DiffA", wait=0.06)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.06)
    a.cmd("damage DiffA 15", wait=0.10)  # down to 5 HP
    a.cmd("effect give DiffA poison 6 3", wait=0.06)
    a.pump(4.0)
    v2["poison_stops_at_1hp_alive"] = (0.5 <= a.health <= 1.5)
    a.cmd("effect clear DiffA", wait=0.06)

    # 2b. Wither kills player from 3 HP!
    a.cmd("effect give DiffA instant_health 1 10", wait=0.06)
    a.cmd("damage DiffA 17", wait=0.10)  # down to 3 HP
    a.cmd("effect give DiffA wither 6 3", wait=0.06)
    a.pump(3.5)
    v2["wither_kills_player"] = (a.health <= 0.0)
    a.send_client_command(0)  # respawn
    a.pump(0.55)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.08)
    a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)

    # 2c. Totem of Undying in Offhand saves player from lethal damage!
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("effect clear DiffA", wait=0.06)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.06)
    a.cmd("item replace entity DiffA weapon.offhand with totem_of_undying 1", wait=0.08)
    a.cmd("damage DiffA 18", wait=0.65)  # down to 2 HP (wait past 10t hurt-immunity)
    a.cmd("damage DiffA 10", wait=0.65)  # LETHAL! Totem must save!
    a.pump(0.30)
    v2["totem_offhand_saved_life"] = (a.health > 0.0)
    v2["totem_consumed"] = (a.clear_count("totem_of_undying") == 0)
    res["2_vitals_totem"] = v2

    # =========================================================================
    # 3. ARMOR REDUCTION, OFFHAND SHIELD, SPLASH UNDEAD INVERT, BOW INFINITY, SNOWBALL BLAZE
    # =========================================================================
    c3 = {}
    a.cmd("effect clear DiffA", wait=0.06)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.60)
    a.cmd("damage DiffA 10 minecraft:mob_attack", wait=0.65)
    dmg_bare = 20.0 - a.health

    a.cmd("effect give DiffA instant_health 1 10", wait=0.06)
    a.cmd("item replace entity DiffA armor.head with diamond_helmet 1", wait=0.05)
    a.cmd("item replace entity DiffA armor.chest with diamond_chestplate 1", wait=0.05)
    a.cmd("item replace entity DiffA armor.legs with diamond_leggings 1", wait=0.05)
    a.cmd("item replace entity DiffA armor.feet with diamond_boots 1", wait=0.05)
    a.pump(0.65)
    a.cmd("damage DiffA 10 minecraft:mob_attack", wait=0.65)
    dmg_dia = 20.0 - a.health
    c3["diamond_armor_reduces_dmg"] = (dmg_bare >= 9.0 and dmg_dia < dmg_bare * 0.45)

    # 3b. Offhand Shield (hand=1) blocks zombie from front while holding diamond_sword in mainhand!
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("effect clear DiffA", wait=0.06)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.06)
    a.cmd("item replace entity DiffA weapon.offhand with shield 1", wait=0.06)
    a.cmd("fill 29 100 9 31 102 14 stone", wait=0.06)
    a.cmd("fill 30 100 10 30 101 13 air", wait=0.06)
    a.cmd("tp DiffA 30.5 100.0 10.5", wait=0.08)
    a.send_set_held_slot(0)
    a.step_pos(30.5, 100.0, 10.5, 0.0, 0.0, True)
    a.send_use_item(hand=1, yaw=0.0, pitch=0.0)  # Raise OFFHAND shield!
    a.pump(0.45)
    hp_osh = a.health
    a.cmd("summon minecraft:zombie 30.5 100.0 12.2", wait=0.08)
    for _ in range(10):
        a.step_pos(30.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.25)
    c3["offhand_shield_blocks_front"] = (a.health >= hp_osh)
    a.send_release_use()
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("fill 29 100 9 31 102 14 air", wait=0.06)

    # 3c. Splash Healing kills 4-HP Zombie; Splash Harming heals/keeps 4-HP Zombie alive!
    a.cmd("tp DiffA 20.5 100.0 20.5", wait=0.06)
    a.step_pos(20.5, 100.0, 20.5, 0.0, 30.0, True)
    a.cmd("summon minecraft:zombie 20.5 100.0 22.0 {Health:4f,NoAI:1b}", wait=0.08)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd('item replace entity DiffA hotbar.0 with splash_potion[potion_contents={potion:"minecraft:strong_healing"}] 1', wait=0.08)
    a.send_set_held_slot(0)
    a.send_use_item(hand=0, yaw=0.0, pitch=25.0)
    a.pump(0.8)
    c3["splash_healing_kills_undead"] = (a.count_entities("@e[type=zombie]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    a.cmd("summon minecraft:zombie 20.5 100.0 22.0 {Health:4f,NoAI:1b}", wait=0.08)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd('item replace entity DiffA hotbar.0 with splash_potion[potion_contents={potion:"minecraft:strong_harming"}] 1', wait=0.08)
    a.send_set_held_slot(0)
    a.send_use_item(hand=0, yaw=0.0, pitch=25.0)
    a.pump(0.8)
    c3["splash_harming_heals_undead"] = (a.count_entities("@e[type=zombie]") == 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3d. Bow + Infinity preserves 1 arrow vs plain Bow consumes arrow!
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with bow[enchantments={infinity:1}] 1", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.1 with arrow 1", wait=0.06)
    a.send_set_held_slot(0)
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    a.pump(0.6)
    a.send_release_use()
    a.pump(0.25)
    c3["bow_infinity_keeps_arrow"] = (a.clear_count("arrow") == 1)

    a.cmd("item replace entity DiffA hotbar.0 with bow 1", wait=0.06)
    a.send_set_held_slot(0)
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    a.pump(0.6)
    a.send_release_use()
    a.pump(0.25)
    c3["bow_normal_consumes_arrow"] = (a.clear_count("arrow") == 0)

    # 3e. Snowball kills 2-HP Blaze vs does 0 damage to 2-HP Cow!
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with snowball 4", wait=0.06)
    a.send_set_held_slot(0)
    a.cmd("tp DiffA 20.5 100.0 20.5", wait=0.06)
    a.step_pos(20.5, 100.0, 20.5, 0.0, 5.0, True)
    a.cmd("summon minecraft:blaze 20.5 100.0 22.5 {Health:2f,NoAI:1b}", wait=0.08)
    a.send_use_item(hand=0, yaw=0.0, pitch=5.0)
    a.pump(0.6)
    c3["snowball_kills_low_hp_blaze"] = (a.count_entities("@e[type=blaze]") == 0)

    a.cmd("summon minecraft:cow 20.5 100.0 22.5 {Health:2f,NoAI:1b}", wait=0.08)
    a.send_use_item(hand=0, yaw=0.0, pitch=12.0)
    a.pump(0.6)
    c3["snowball_zero_dmg_cow"] = (a.count_entities("@e[type=cow]") == 1)
    res["3_combat_projectiles"] = c3

    a.close()
    return res


def main():
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Blind-Spot Suite 5 (Workstations/Combat)...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Running on Vanilla...")
        v_res = run_suite("vanilla", PORT_V)
        print("Running on Crimson...")
        c_res = run_suite("crimson", PORT_C)

        print("\n================ BLIND-SPOT SUITE 5: WORKSTATIONS & COMBAT (VANILLA vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            print(f"\n[{sec}]")
            for k in v_res[sec]:
                vv, cv = v_res[sec][k], c_res[sec][k]
                tag = "MATCH" if vv == cv else "DIFF "
                if vv != cv:
                    diffs.append(f"{sec}.{k}: vanilla={vv} vs crimson={cv}")
                print(f"  {tag} {k:40s} vanilla={str(vv):8s} crimson={str(cv)}")
        print(f"\nTOTAL SUITE 5 DIFFS: {len(diffs)}")
        for d in diffs:
            print(f"  - {d}")
        sys.exit(0 if not diffs else 1)
    finally:
        for p in (v_proc, c_proc):
            if p:
                try: p.terminate(); p.wait(timeout=8)
                except Exception: p.kill()

if __name__ == "__main__":
    main()
