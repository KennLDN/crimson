#!/usr/bin/env python3
"""
Differential Matrix 1: Combat, Armor, Enchantments, Potions, Totems & Curses
Official Vanilla 26.4.1 vs Crimson (exact numeric & boolean parity).
"""
import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

PORT_V = 26801
PORT_C = 26802
WORK_V = Path("/home/kenn/projects/crimson-diff-work/m1_combat_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m1_combat_c")


class CombatBot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scores = {}
        self.totem_events = 0

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 33:  # ENTITY_EVENT
                b = ep.Buf(pl)
                eid = b.read_i32(); st = b.read_u8()
                if eid == self.eid and st == 35:
                    self.totem_events += 1
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def score_of(self, cmd_str, obj="m1"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -999)

    def clear_count(self, pred):
        return self.score_of(f"execute store result score {self.username} m1 run clear {self.username} {pred} 0")

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} m1 if entity {sel}")

    def mob_health_x10(self, tag):
        return self.score_of(f"execute store result score {self.username} m1 run data get entity @e[tag={tag},limit=1] Health 10")

    def find_mob_near(self, x, y, z, radius=5.0):
        best = None; best_d = radius
        for eid, hist in list(self.entity_pos_hist.items()):
            if eid == self.eid or not hist: continue
            _, _, ex, ey, ez, _, _ = hist[-1]
            d = ((ex - x) ** 2 + (ey - y) ** 2 + (ez - z) ** 2) ** 0.5
            if d < best_d:
                best_d = d; best = eid
        return best

    def reset_player(self, x=10.5, y=101.0, z=10.5, gm="survival"):
        if self.health <= 0.0:
            self.send_client_command(0)
            self.pump(0.45)
        self.cmd(f"gamemode {gm} {self.username}", wait=0.06)
        self.cmd(f"effect clear {self.username}", wait=0.05)
        self.cmd(f"clear {self.username}", wait=0.05)
        self.cmd(f"tp {self.username} {x} {y} {z}", wait=0.08)
        self.send_move_pos(x, y, z, True)
        self.send_client_tick_end()
        self.cmd(f"effect give {self.username} instant_health 1 10 true", wait=0.1)
        self.cmd(f"effect clear {self.username}", wait=0.05)
        self.pump(0.65)

    def damage_and_measure(self, dmg_cmd):
        self.pump(0.65)
        hp0 = self.health
        self.cmd(dmg_cmd, wait=0.2)
        self.pump(0.2)
        return round(hp0 - self.health, 2)


def run_matrix(port, label):
    b = CombatBot("DiffA", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
    b.cmd("scoreboard objectives add m1 dummy", wait=0.08)
    b.cmd("scoreboard objectives setdisplay sidebar m1", wait=0.06)
    b.cmd("gamerule spawn_mobs false", wait=0.05)
    b.cmd("gamerule do_mob_spawning false", wait=0.05)
    b.cmd("gamerule natural_health_regeneration false", wait=0.05)
    b.cmd("gamerule natural_regeneration false", wait=0.05)
    b.cmd("gamerule advance_time false", wait=0.05)
    b.cmd("gamerule keep_inventory false", wait=0.05)
    b.cmd("time set 18000", wait=0.05)
    b.cmd("difficulty normal", wait=0.05)
    b.cmd("fill 0 99 0 30 100 30 stone", wait=0.1)
    b.cmd("fill 0 101 0 30 118 30 air", wait=0.1)
    b.cmd("kill @e[type=!player]", wait=0.08)

    res = {}

    # === 1. ARMOR, TOUGHNESS, ENCHANTMENT PROTECTION & RESISTANCE ===
    sec1 = {}
    for tier, pieces in [
        ("naked", []),
        ("leather", ["leather_helmet", "leather_chestplate", "leather_leggings", "leather_boots"]),
        ("copper", ["copper_helmet", "copper_chestplate", "copper_leggings", "copper_boots"]),
        ("iron", ["iron_helmet", "iron_chestplate", "iron_leggings", "iron_boots"]),
        ("diamond", ["diamond_helmet", "diamond_chestplate", "diamond_leggings", "diamond_boots"]),
        ("netherite", ["netherite_helmet", "netherite_chestplate", "netherite_leggings", "netherite_boots"]),
    ]:
        b.reset_player()
        for sl, it in zip(["armor.head", "armor.chest", "armor.legs", "armor.feet"], pieces):
            b.cmd(f"item replace entity {b.username} {sl} with {it}", wait=0.05)
        sec1[f"dmg10_generic_{tier}"] = b.damage_and_measure(f"damage {b.username} 10 generic")
        b.cmd(f"effect give {b.username} instant_health 1 10 true", wait=0.08)
        sec1[f"dmg10_mob_attack_{tier}"] = b.damage_and_measure(f"damage {b.username} 10 mob_attack")

    # Full Diamond + Protection IV vs generic, magic, sonic_boom, fall
    b.reset_player()
    for sl, it in zip(["armor.head", "armor.chest", "armor.legs", "armor.feet"],
                      ["diamond_helmet", "diamond_chestplate", "diamond_leggings", "diamond_boots"]):
        b.cmd(f"item replace entity {b.username} {sl} with {it}[enchantments={{protection:4}}]", wait=0.05)
    sec1["dmg10_generic_dia_prot4"] = b.damage_and_measure(f"damage {b.username} 10 generic")
    b.cmd(f"effect give {b.username} instant_health 1 10 true", wait=0.08)
    sec1["dmg10_magic_dia_prot4"] = b.damage_and_measure(f"damage {b.username} 10 magic")
    b.cmd(f"effect give {b.username} instant_health 1 10 true", wait=0.08)
    sec1["dmg10_sonic_boom_dia_prot4"] = b.damage_and_measure(f"damage {b.username} 10 sonic_boom")
    b.cmd(f"effect give {b.username} instant_health 1 10 true", wait=0.08)
    sec1["dmg10_fall_dia_prot4"] = b.damage_and_measure(f"damage {b.username} 10 fall")

    # Feather Falling IV boots vs 10 fall dmg
    b.reset_player()
    b.cmd(f"item replace entity {b.username} armor.feet with diamond_boots[enchantments={{feather_falling:4}}]", wait=0.06)
    sec1["dmg10_fall_ff4"] = b.damage_and_measure(f"damage {b.username} 10 fall")

    # Specialized Protections
    b.reset_player()
    b.cmd(f"item replace entity {b.username} armor.chest with iron_chestplate[enchantments={{fire_protection:4}}]", wait=0.06)
    sec1["dmg10_in_fire_fireprot4"] = b.damage_and_measure(f"damage {b.username} 10 in_fire")

    b.reset_player()
    b.cmd(f"item replace entity {b.username} armor.chest with iron_chestplate[enchantments={{blast_protection:4}}]", wait=0.06)
    sec1["dmg10_explosion_blastprot4"] = b.damage_and_measure(f"damage {b.username} 10 explosion")

    b.reset_player()
    b.cmd(f"item replace entity {b.username} armor.chest with iron_chestplate[enchantments={{projectile_protection:4}}]", wait=0.06)
    sec1["dmg10_arrow_projprot4"] = b.damage_and_measure(f"damage {b.username} 10 arrow")

    # Resistance I / II / V
    for amp, name in [(0, "res1"), (1, "res2"), (4, "res5")]:
        b.reset_player()
        b.cmd(f"effect give {b.username} resistance 10 {amp} true", wait=0.06)
        sec1[f"dmg10_generic_{name}"] = b.damage_and_measure(f"damage {b.username} 10 generic")

    # Fire Resistance in lava
    b.reset_player()
    b.cmd(f"effect give {b.username} fire_resistance 20 0 true", wait=0.06)
    b.cmd("setblock 10 101 10 lava", wait=0.06)
    b.pump(1.0)
    sec1["fire_res_lava_zero_dmg"] = (b.health == 20.0)
    b.cmd("setblock 10 101 10 air", wait=0.05)

    # Absorption hearts absorb damage before real HP drops
    b.reset_player()
    b.cmd(f"effect give {b.username} absorption 20 0 true", wait=0.08)
    sec1["dmg3_absorbed_hp_loss"] = b.damage_and_measure(f"damage {b.username} 3 generic")
    sec1["dmg6_overflow_hp_loss"] = b.damage_and_measure(f"damage {b.username} 6 generic")

    # Invulnerability differential damage (2 dmg then 10 dmg inside invuln window -> total loss 10, not 2!)
    b.reset_player()
    b.pump(0.25)
    hp0 = b.health
    b.cmd(f"damage {b.username} 2 generic", wait=0.06)
    b.cmd(f"damage {b.username} 10 generic", wait=0.25)
    b.pump(0.2)
    sec1["invuln_diff_dmg_2_then_10"] = round(hp0 - b.health, 2)

    res["1_armor_enchants_resistance"] = sec1

    # === 2. TOTEM OF UNDYING & CURSES ===
    sec2 = {}
    b.reset_player()
    b.totem_events = 0
    b.cmd(f"item replace entity {b.username} weapon.offhand with totem_of_undying", wait=0.06)
    b.cmd(f"damage {b.username} 25 generic", wait=0.25)
    b.pump(0.25)
    sec2["totem_offhand_saved_alive"] = (b.health > 0.0 and b.health <= 2.0)
    sec2["totem_consumed"] = (b.clear_count("totem_of_undying") == 0)

    # Void damage bypasses Totem
    b.reset_player()
    b.cmd(f"item replace entity {b.username} weapon.offhand with totem_of_undying", wait=0.06)
    b.cmd(f"damage {b.username} 100 out_of_world", wait=0.3)
    b.pump(0.25)
    sec2["totem_bypassed_by_void"] = (b.health <= 0.0)
    if b.health <= 0.0:
        b.send_client_command(0)
        b.pump(1.35)

    # Curse of Binding: cannot unequip in Survival
    b.reset_player(gm="survival")
    b.cmd(f"item replace entity {b.username} armor.head with diamond_helmet[enchantments={{binding_curse:1}}]", wait=0.08)
    b.pump(0.15)
    b.send_container_click(0, 5, button=0, mode=0, state_id=b.inv_state_id)
    b.pump(0.25)
    sec2["binding_curse_blocks_surv_unequip"] = (b.clear_count("diamond_helmet") == 1)

    res["2_totem_and_curses"] = sec2

    # === 3. WEAPONS, ENCHANTMENTS, STRENGTH/WEAKNESS & CRIT MATH ===
    sec3 = {}
    def hit_mob_once(mob_type, item_spec, effects=None, falling_crit=False):
        b.reset_player(15.5, 101.0, 15.5)
        b.cmd("kill @e[tag=t_mob]", wait=0.06)
        b.entity_pos_hist.clear()
        b.pump(0.12)
        b.cmd(f"summon {mob_type} 17.0 101.0 15.5 {{NoAI:1b,Tags:[\"t_mob\"]}}", wait=0.18)
        b.pump(0.12)
        if item_spec:
            b.cmd(f"item replace entity {b.username} weapon.mainhand with {item_spec}", wait=0.06)
        for ef in (effects or []):
            b.cmd(f"effect give {b.username} {ef}", wait=0.05)
        b.pump(1.35)  # full attack cooldown recharge (copper/stone axe = 1.25s)
        eid = b.find_mob_near(17.0, 101.0, 15.5, radius=3.5)
        if eid is None:
            return -1.0
        hp_before = b.mob_health_x10("t_mob")
        if falling_crit:
            b.send_move_pos(15.5, 102.2, 15.5, False)
            b.send_client_tick_end()
            time.sleep(0.05)
            b.send_move_pos(15.5, 101.6, 15.5, False)
            b.send_client_tick_end()
            time.sleep(0.03)
        b.send_attack(eid)
        b.send_client_tick_end()
        b.pump(0.25)
        if b.count_entities("@e[tag=t_mob]") == 0:
            return round(hp_before / 10.0, 2)
        hp_after = b.mob_health_x10("t_mob")
        return round((hp_before - hp_after) / 10.0, 2)

    sec3["fist_vs_cow"] = hit_mob_once("cow", None)
    sec3["wooden_sword_vs_cow"] = hit_mob_once("cow", "wooden_sword")
    sec3["copper_sword_vs_cow"] = hit_mob_once("cow", "copper_sword")
    sec3["iron_sword_vs_cow"] = hit_mob_once("cow", "iron_sword")
    sec3["diamond_sword_vs_cow"] = hit_mob_once("cow", "diamond_sword")
    sec3["netherite_sword_vs_cow"] = hit_mob_once("cow", "netherite_sword")
    sec3["iron_axe_vs_cow"] = hit_mob_once("cow", "iron_axe")
    sec3["copper_axe_vs_cow"] = hit_mob_once("cow", "copper_axe")
    sec3["diamond_sword_crit_vs_villager"] = hit_mob_once("villager", "diamond_sword", falling_crit=True)
    sec3["diamond_sword_sharp5_vs_villager"] = hit_mob_once("villager", "diamond_sword[enchantments={sharpness:5}]")
    sec3["iron_sword_smite5_vs_zombie"] = hit_mob_once("zombie", "iron_sword[enchantments={smite:5}]")
    sec3["iron_sword_smite5_vs_villager"] = hit_mob_once("villager", "iron_sword[enchantments={smite:5}]")
    sec3["iron_sword_bane5_vs_spider"] = hit_mob_once("spider", "iron_sword[enchantments={bane_of_arthropods:5}]")
    sec3["iron_sword_strength1_vs_villager"] = hit_mob_once("villager", "iron_sword", effects=["strength 10 0 true"])
    sec3["iron_sword_weakness1_vs_villager"] = hit_mob_once("villager", "iron_sword", effects=["weakness 10 0 true"])
    sec3["fist_weakness1_vs_villager"] = hit_mob_once("villager", None, effects=["weakness 10 0 true"])

    # Fire Aspect II on pig -> cooks porkchop on death
    b.reset_player(15.5, 101.0, 15.5)
    b.cmd("kill @e[type=!player]", wait=0.08)
    b.entity_pos_hist.clear()
    b.cmd("summon pig 17.0 101.0 15.5 {NoAI:1b,Health:4.0f,Tags:[\"t_pig\"]}", wait=0.18)
    b.cmd(f"item replace entity {b.username} weapon.mainhand with diamond_sword[enchantments={{fire_aspect:2}}]", wait=0.06)
    b.pump(0.8)
    peid = b.find_mob_near(17.0, 101.0, 15.5, radius=3.5)
    if peid is not None:
        b.send_attack(peid)
        b.send_client_tick_end()
    b.pump(0.45)
    b.send_move_pos(17.0, 101.0, 15.5, True)
    b.send_client_tick_end()
    b.pump(0.55)
    sec3["fire_aspect_drops_cooked_pork"] = (b.clear_count("cooked_porkchop") >= 1)

    res["3_melee_enchants_effects"] = sec3

    # === 4. POTION EFFECTS: POISON FLOOR, WITHER KILL, UNDEAD REVERSAL ===
    sec4 = {}
    b.reset_player()
    b.cmd(f"damage {b.username} 16 generic", wait=0.18)
    b.pump(0.55)
    b.cmd(f"effect give {b.username} poison 5 2 true", wait=0.06)
    b.pump(3.0)
    sec4["poison_leaves_player_at_1hp"] = (b.health == 1.0)

    b.reset_player()
    b.cmd(f"damage {b.username} 17 generic", wait=0.18)
    b.pump(0.55)
    b.cmd(f"effect give {b.username} wither 5 2 true", wait=0.06)
    b.pump(3.2)
    sec4["wither_kills_player"] = (b.health <= 0.0)
    if b.health <= 0.0:
        b.send_client_command(0)
        b.pump(1.35)

    # Instant Health DAMAGES undead (zombie), Instant Damage HEALS undead (zombie)
    b.reset_player()
    b.cmd("kill @e[tag=t_undead]", wait=0.06)
    b.cmd("summon zombie 17.0 101.0 15.5 {NoAI:1b,Health:10.0f,Tags:[\"t_undead\"]}", wait=0.18)
    b.cmd("effect give @e[tag=t_undead] instant_health 1 0 true", wait=0.22)
    sec4["instant_health_hurts_zombie"] = (b.mob_health_x10("t_undead") < 100)

    b.cmd("kill @e[tag=t_undead]", wait=0.06)
    b.cmd("summon zombie 17.0 101.0 15.5 {NoAI:1b,Health:10.0f,Tags:[\"t_undead\"]}", wait=0.18)
    b.cmd("effect give @e[tag=t_undead] instant_damage 1 0 true", wait=0.22)
    sec4["instant_damage_heals_zombie"] = (b.mob_health_x10("t_undead") > 100)

    b.cmd("kill @e[tag=t_undead]", wait=0.06)
    b.cmd("summon zombie 17.0 101.0 15.5 {NoAI:1b,Health:20.0f,Tags:[\"t_undead\"]}", wait=0.18)
    b.cmd("effect give @e[tag=t_undead] poison 3 2 true", wait=0.08)
    b.pump(2.0)
    sec4["poison_immune_zombie"] = (b.mob_health_x10("t_undead") == 200)

    res["4_potions_and_undead"] = sec4

    b.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 1 (Combat/Enchants/Potions)...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 1 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "vanilla")
        print("Running Matrix 1 on Crimson...")
        rc = run_matrix(PORT_C, "crimson")
    finally:
        for p in (v_proc, c_proc):
            try: p.terminate(); p.wait(timeout=5)
            except Exception:
                try: p.kill()
                except Exception: pass
        for lf in (v_log, c_log):
            try: lf.close()
            except Exception: pass

    print("\n================ MATRIX 1: COMBAT, ENCHANTS & POTIONS (VANILLA vs CRIMSON) ================")
    diffs = 0
    total = 0
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]
            cv = rc[sec][k]
            total += 1
            if isinstance(vv, float) and isinstance(cv, float):
                ok = abs(vv - cv) <= 0.05
            else:
                ok = (vv == cv)
            tag = "MATCH" if ok else "DIFF!"
            if not ok: diffs += 1
            print(f"  {tag:5s} {k:40s} vanilla={str(vv):10s} crimson={str(cv)}")
    print(f"\nMATRIX 1 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
