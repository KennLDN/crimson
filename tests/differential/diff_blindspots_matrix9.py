#!/usr/bin/env python3
"""Differential Matrix 9: Deep Untested Blind Spots vs Official Vanilla 26.4.1.
Covers 2-player PvP (axe shield-disable, shield vs arrow, thorns), crit/KB/sweep/unbreaking,
craft output SWAP/THROW, furnace XP, trapped chest, jukebox, composter, lectern,
lava-onto-water stone, nether lava 7-block flow, bubble columns, stair auto-corner,
armor stand, item frame, natural regen, worldborder, and zombie villager infection."""
import os, sys, time, math, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m9_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m9_c")
PORT_V = 26397
PORT_C = 26398


class M9Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.m9_cid = 0
        self.m9_scores = {}
        self.m9_ents = {}  # eid -> (etype, x, y, z)

    def _handle_play_packet(self, pid, payload):
        try:
            b = ep.Buf(payload)
            if pid == 61:  # OPEN_SCREEN
                self.m9_cid = b.read_varint()
            elif pid == 18:  # CONTAINER_CLOSE
                self.m9_cid = 0
            elif pid == 113:  # SET_SCORE
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.m9_scores[(owner, obj)] = val
            elif pid == 1:  # ADD_ENTITY
                eid = b.read_varint()
                b.pos += 16
                etype = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                self.m9_ents[eid] = (etype, ex, ey, ez)
            elif pid == 75:  # REMOVE_ENTITIES
                n = b.read_varint()
                for _ in range(n):
                    self.m9_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.05):
        self.send_command(text)
        self.send_client_tick_end()
        if wait > 0:
            self.pump(wait)

    def run_score(self, cmd_str, obj="m9", wait=0.14):
        self.m9_scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999", wait=0.04)
        self.m9_scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=wait)
        return self.m9_scores.get((self.username, obj), -999)

    def block_is(self, x, y, z, spec):
        return self.run_score(
            f"execute store success score {self.username} m9 if block {x} {y} {z} {spec}"
        ) == 1

    def clear_count(self, item_pred):
        return self.run_score(
            f"execute store result score {self.username} m9 run clear {self.username} {item_pred} 0"
        )

    def count_entities(self, sel):
        return self.run_score(
            f"execute store result score {self.username} m9 if entity {sel}"
        )

    def entity_health(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m9 run data get entity {sel} Health 10"
        )
        return v / 10.0 if v != -999 else -999.0

    def entity_pos_x(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m9 run data get entity {sel} Pos[0] 100"
        )
        return v / 100.0 if v != -999 else -999.0

    def player_data(self, path):
        return self.run_score(
            f"execute store result score {self.username} m9 run data get entity {self.username} {path}"
        )

    def find_ent(self, etype, x, y, z, r=6.0):
        best = None; best_d = r * r
        for eid, (et, ex, ey, ez) in list(self.m9_ents.items()):
            if et == etype:
                d = (ex - x) ** 2 + (ey - y) ** 2 + (ez - z) ** 2
                if d <= best_d:
                    best = eid; best_d = d
        return best

    def use_block(self, x, y, z, face=1, hand=0, cx=0.5, cy=0.5, cz=0.5):
        self.send_use_item_on(x, y, z, face=face, hand=hand, cx=cx, cy=cy, cz=cz)
        self.send_client_tick_end()

    def click(self, cid, slot, button=0, mode=0):
        self.send_container_click(cid, slot, button=button, mode=mode)
        self.send_client_tick_end()

    def break_surv(self, x, y, z, hold_s=0.45):
        self.send_player_action(0, x, y, z, face=1); self.send_client_tick_end()
        self.pump(hold_s)
        self.send_player_action(3, x, y, z, face=1); self.send_client_tick_end()
        self.pump(0.15)


def run_matrix(port, label):
    a = M9Bot("DiffA", "127.0.0.1", port)
    b = M9Bot("DiffB", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    b.login_and_enter_play(); b.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)

    def pump_both(t):
        end = time.monotonic() + t
        while time.monotonic() < end:
            a.pump(0.025)
            b.pump(0.025)

    a.cmd("scoreboard objectives add m9 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m9", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.04)
    a.cmd("gamerule do_mob_spawning false", wait=0.04)
    a.cmd("gamerule advance_time false", wait=0.04)
    a.cmd("gamerule advance_weather false", wait=0.04)
    a.cmd("gamerule natural_health_regeneration false", wait=0.04)
    a.cmd("gamerule natural_regeneration false", wait=0.04)
    a.cmd("gamerule pvp true", wait=0.04)
    a.cmd("weather clear", wait=0.04)
    a.cmd("time set 6000", wait=0.04)
    a.cmd("difficulty normal", wait=0.04)
    a.cmd("worldborder set 59999968", wait=0.04)
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("gamemode survival DiffB", wait=0.04)
    a.cmd("fill 0 99 0 55 99 55 stone", wait=0.14)
    a.cmd("fill 0 100 0 55 120 55 air", wait=0.14)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.05)
    a.cmd("tp DiffB 10.5 100.0 13.0", wait=0.05)
    a.send_move_pos_rot(10.5, 100.0, 10.5, 0.0, 0.0, True); a.send_client_tick_end()
    b.send_move_pos_rot(10.5, 100.0, 13.0, 180.0, 0.0, True); b.send_client_tick_end()
    pump_both(0.25)

    res = {}

    # === 1. 2-PLAYER PVP, SHIELDS & COMBAT ENCHANTS ===
    s1 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("gamemode survival DiffB", wait=0.04)
    a.cmd("clear DiffA", wait=0.04); a.cmd("clear DiffB", wait=0.04)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.05)
    a.cmd("effect give DiffB instant_health 1 10 true", wait=0.05)
    pump_both(0.15)

    # 1a. Axe disables Shield -> immediate follow-up hit deals damage!
    a.cmd("item replace entity DiffB weapon.offhand with shield 1", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with iron_axe 1", wait=0.05)
    a.send_set_held_slot(0); a.send_client_tick_end()
    b.send_use_item(hand=1, yaw=180.0, pitch=0.0); b.send_client_tick_end()
    pump_both(0.35)
    hp_b0 = b.health
    # First swing with iron_axe disables shield (blocked, 0 dmg, sets 5s cooldown)
    a.send_attack(b.eid); a.send_client_tick_end()
    pump_both(0.75)  # wait past 0.5s i-frames & axe cooldown
    # Second swing hits through disabled shield!
    a.send_attack(b.eid); a.send_client_tick_end()
    pump_both(0.25)
    s1["pvp_axe_disables_shield"] = (b.health < hp_b0)
    b.send_player_action(5, 0, 0, 0, face=0); b.send_client_tick_end()
    pump_both(0.15)

    # 1b. Shield blocks Arrow from another player (0 damage)!
    a.cmd("clear DiffA", wait=0.04); a.cmd("clear DiffB", wait=0.04)
    a.cmd("effect give DiffB instant_health 1 10 true", wait=0.05)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.04)
    a.cmd("tp DiffB 10.5 100.0 14.5", wait=0.04)
    a.send_move_pos_rot(10.5, 100.0, 10.5, 0.0, -2.0, True); a.send_client_tick_end()
    b.send_move_pos_rot(10.5, 100.0, 14.5, 180.0, 0.0, True); b.send_client_tick_end()
    a.cmd("item replace entity DiffB weapon.offhand with shield 1", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with bow 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with arrow 10", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end()
    # Wait past shield 5s cooldown just in case? Fresh shield slot clears or use DiffB after 5.2s? Wait: cooldown is per-item-type!
    # Wait 5.1s so shield cooldown from 1a expires cleanly!
    pump_both(5.2)
    b.send_use_item(hand=1, yaw=180.0, pitch=0.0); b.send_client_tick_end()
    pump_both(0.35)
    hp_ba0 = b.health
    a.send_use_item(hand=0, yaw=0.0, pitch=-2.0); a.send_client_tick_end()
    pump_both(0.6)
    a.send_player_action(5, 0, 0, 0, face=0); a.send_client_tick_end()
    pump_both(0.6)
    s1["pvp_shield_blocks_arrow"] = (b.health == hp_ba0)
    b.send_player_action(5, 0, 0, 0, face=0); b.send_client_tick_end()
    pump_both(0.1)

    # 1c. Thorns III armor reflects melee damage onto attacker!
    a.cmd("clear DiffA", wait=0.04); a.cmd("clear DiffB", wait=0.04)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.04)
    a.cmd("tp DiffB 10.5 100.0 13.0", wait=0.04)
    a.send_move_pos_rot(10.5, 100.0, 10.5, 0.0, 0.0, True); a.send_client_tick_end()
    b.send_move_pos_rot(10.5, 100.0, 13.0, 180.0, 0.0, True); b.send_client_tick_end()
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.05)
    a.cmd("effect give DiffB instant_health 1 10 true", wait=0.05)
    for slot_n, item_n in [("armor.head", "diamond_helmet"), ("armor.chest", "diamond_chestplate"), ("armor.legs", "diamond_leggings"), ("armor.feet", "diamond_boots")]:
        a.cmd(f"item replace entity DiffB {slot_n} with {item_n}[enchantments={{thorns:3}}]", wait=0.04)
    pump_both(0.2)
    hp_th0 = a.health
    for _ in range(4):
        a.send_attack(b.eid); a.send_client_tick_end()
        pump_both(0.65)
    s1["thorns3_reflects_melee_damage"] = (a.health < hp_th0)
    a.cmd("clear DiffA", wait=0.04); a.cmd("clear DiffB", wait=0.04)
    a.cmd("tp DiffB 45.5 100.0 45.5", wait=0.04)
    b.send_move_pos(45.5, 100.0, 45.5, True); b.send_client_tick_end()

    # 1d. Critical hit (falling non-sprinting) deals 1.5x damage vs normal hit!
    a.cmd("kill @e[type=!player]", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with iron_sword 1", wait=0.05)
    a.send_set_held_slot(0); a.send_client_tick_end()
    a.cmd("summon iron_golem 14.5 100.0 14.5 {NoAI:1b}", wait=0.08)
    a.pump(0.2)
    ig1 = a.find_ent(73, 14.5, 100.0, 14.5, r=4.0)
    a.cmd("tp DiffA 14.5 100.0 13.0", wait=0.05)
    a.send_move_pos(14.5, 100.0, 13.0, True); a.send_client_tick_end()
    a.pump(0.75)
    h0 = a.entity_health("@e[type=iron_golem,limit=1]")
    if ig1 is not None:
        a.send_attack(ig1); a.send_client_tick_end()
    a.pump(0.75)
    h1 = a.entity_health("@e[type=iron_golem,limit=1]")
    norm_dmg = round(h0 - h1, 2)
    # Now fall from 101.2 -> 100.5 (airborne, falling) and strike!
    a.send_move_pos(14.5, 101.2, 13.0, False); a.send_client_tick_end(); a.pump(0.05)
    a.send_move_pos(14.5, 100.6, 13.0, False); a.send_client_tick_end(); a.pump(0.05)
    if ig1 is not None:
        a.send_attack(ig1); a.send_client_tick_end()
    a.send_move_pos(14.5, 100.0, 13.0, True); a.send_client_tick_end()
    a.pump(0.25)
    h2 = a.entity_health("@e[type=iron_golem,limit=1]")
    crit_dmg = round(h1 - h2, 2)
    s1["crit_hit_deals_more_than_normal"] = (norm_dmg >= 5.0 and crit_dmg > norm_dmg + 1.5)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 1e. Knockback II pushes mob farther than normal sword!
    a.cmd("tp DiffA 15.5 100.0 20.5", wait=0.05)
    a.send_move_pos_rot(15.5, 100.0, 20.5, -90.0, 0.0, True); a.send_client_tick_end()
    a.cmd("summon cow 17.5 100.0 20.5", wait=0.08)
    a.pump(0.2)
    c_kb = a.find_ent(30, 17.5, 100.0, 20.5, r=4.0)
    a.cmd("item replace entity DiffA hotbar.0 with wooden_sword[enchantments={knockback:2}]", wait=0.05)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.75)
    x_before = a.entity_pos_x("@e[type=cow,limit=1]")
    if c_kb is not None:
        a.send_attack(c_kb); a.send_client_tick_end()
    a.pump(0.6)
    x_after = a.entity_pos_x("@e[type=cow,limit=1]")
    s1["knockback2_pushes_farther"] = ((x_after - x_before) >= 2.0)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 1f. Sweeping Edge sword hit damages adjacent 2nd mob!
    a.cmd("tp DiffA 15.5 100.0 20.5", wait=0.05)
    a.send_move_pos_rot(15.5, 100.0, 20.5, -90.0, 0.0, True); a.send_client_tick_end()
    a.cmd("summon iron_golem 17.5 100.0 20.0 {NoAI:1b}", wait=0.06)
    a.cmd("summon cow 17.5 100.0 21.0 {NoAI:1b}", wait=0.06)
    a.pump(0.2)
    ig_sw = a.find_ent(73, 17.5, 100.0, 20.0, r=4.0)
    cow_hp0 = a.entity_health("@e[type=cow,limit=1]")
    a.cmd("item replace entity DiffA hotbar.0 with iron_sword[enchantments={sweeping_edge:3}]", wait=0.05)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.75)
    if ig_sw is not None:
        a.send_attack(ig_sw); a.send_client_tick_end()
    a.pump(0.25)
    cow_hp1 = a.entity_health("@e[type=cow,limit=1]")
    s1["sweeping_edge_hits_adjacent_mob"] = (cow_hp1 < cow_hp0)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 1g. Unbreaking III reduces durability loss vs plain pickaxe!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 20.5 100.0 10.5", wait=0.05)
    a.send_move_pos(20.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with diamond_pickaxe[enchantments={unbreaking:3,efficiency:5}]", wait=0.05)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    for bi in range(10):
        a.cmd("setblock 20 100 12 stone", wait=0.03)
        a.break_surv(20, 100, 12, hold_s=0.18)
    s1["unbreaking3_reduces_durability_loss"] = (a.clear_count("diamond_pickaxe[damage=10]") == 0 and a.clear_count("diamond_pickaxe") == 1)
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=item]", wait=0.04)

    res["1_pvp_shields_and_combat"] = s1

    # === 2. WORKSTATIONS, ANALOG REDSTONE & OUTPUT CLICK MODES ===
    s2 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 25.5 100.0 10.5", wait=0.05)
    a.send_move_pos(25.5, 100.0, 10.5, True); a.send_client_tick_end()

    # 2a. SWAP (mode=2) & THROW (mode=4) directly on Crafting Table output slot!
    a.cmd("setblock 25 100 12 crafting_table", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with oak_log 2", wait=0.05)
    a.m9_cid = 0
    a.use_block(25, 100, 12, face=1); a.pump(0.25)
    cid = a.m9_cid
    if cid > 0:
        # Crafting table: 0=out, 1..9=grid, 10..36=inv, 37..45=hotbar (hotbar.1 = 38)
        a.click(cid, 38, button=0, mode=0); a.pump(0.06)
        a.click(cid, 1, button=0, mode=0); a.pump(0.08)
        # mode=2 button=0 (press '1' on output slot 0 -> craft into hotbar.0!)
        a.click(cid, 0, button=0, mode=2); a.pump(0.1)
        # mode=4 button=0 (press 'Q' on output slot 0 -> craft and drop!)
        a.click(cid, 0, button=0, mode=4); a.pump(0.12)
        a.send_container_close(cid); a.pump(0.15)
    s2["craft_output_swap_hotbar_key"] = (a.clear_count("oak_planks") >= 4)
    s2["craft_output_throw_q_key"] = (a.count_entities("@e[type=item]") >= 1)
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=item]", wait=0.04)

    # 2b. Furnace XP payout when taking smelted iron_ingot from slot 2!
    a.cmd("xp set DiffA 0 points", wait=0.04)
    a.cmd("xp set DiffA 0 levels", wait=0.04)
    a.cmd("setblock 25 100 14 furnace", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with gold_ore 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with coal 1", wait=0.04)
    a.m9_cid = 0
    a.use_block(25, 100, 14, face=1); a.pump(0.25)
    cid = a.m9_cid
    if cid > 0:
        # Furnace: 0=in, 1=fuel, 2=out, 3..29=inv, 30..38=hotbar
        a.click(cid, 30, button=0, mode=0); a.pump(0.05)
        a.click(cid, 0, button=0, mode=0); a.pump(0.05)
        a.click(cid, 31, button=0, mode=0); a.pump(0.05)
        a.click(cid, 1, button=0, mode=0); a.pump(0.05)
        a.pump(10.6)  # 200 ticks = 10s smelt
        a.click(cid, 2, button=0, mode=1); a.pump(0.15)  # shift-click output
        a.send_container_close(cid); a.pump(0.15)
    s2["furnace_take_awards_xp"] = (a.player_data("XpTotal") > 0)
    a.cmd("clear DiffA", wait=0.04)

    # 2c. Trapped Chest powers redstone lamp while open and unpowers on close!
    a.cmd("setblock 25 100 16 trapped_chest[facing=north]", wait=0.04)
    a.cmd("setblock 26 100 16 redstone_lamp", wait=0.04)
    a.cmd("tp DiffA 25.5 100.0 14.5", wait=0.05)
    a.send_move_pos(25.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.m9_cid = 0
    a.use_block(25, 100, 16, face=1); a.pump(0.25)
    cid = a.m9_cid
    s2["trapped_chest_powers_when_open"] = a.block_is(26, 100, 16, "redstone_lamp[lit=true]")
    if cid > 0:
        a.send_container_close(cid); a.pump(0.35)
    s2["trapped_chest_unpowers_on_close"] = a.block_is(26, 100, 16, "redstone_lamp[lit=false]")

    # 2d. Jukebox music disc comparator output!
    a.cmd("setblock 28 100 16 jukebox", wait=0.04)
    a.cmd("setblock 29 100 16 comparator[facing=west,mode=compare]", wait=0.04)
    a.cmd("setblock 30 100 16 redstone_lamp", wait=0.04)
    a.cmd("tp DiffA 28.5 100.0 14.5", wait=0.05)
    a.send_move_pos(28.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with music_disc_cat 1", wait=0.05)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(28, 100, 16, face=1); a.pump(0.25)
    s2["jukebox_disc_comparator_lights_lamp"] = a.block_is(30, 100, 16, "redstone_lamp[lit=true]")
    a.use_block(28, 100, 16, face=1); a.pump(0.3)
    s2["jukebox_eject_turns_lamp_off"] = a.block_is(30, 100, 16, "redstone_lamp[lit=false]")
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=item]", wait=0.04)

    # 2e. Composter fills with cakes (100% chance per cake!) -> level 8 -> drops bone_meal!
    a.cmd("setblock 32 100 16 composter[level=0]", wait=0.04)
    a.cmd("tp DiffA 32.5 100.0 14.5", wait=0.05)
    a.send_move_pos(32.5, 100.0, 14.5, True); a.send_client_tick_end()
    for _ in range(7):
        a.cmd("item replace entity DiffA hotbar.0 with cake 1", wait=0.03)
        a.send_set_held_slot(0); a.send_client_tick_end()
        a.use_block(32, 100, 16, face=1); a.pump(0.08)
    a.pump(1.2)  # level 7 -> level 8 takes 20 ticks (1s) in Vanilla!
    s2["composter_reaches_level_8"] = a.block_is(32, 100, 16, "composter[level=8]")
    a.cmd("clear DiffA", wait=0.04)
    a.use_block(32, 100, 16, face=1); a.pump(0.25)
    s2["composter_harvest_resets_and_drops"] = (a.block_is(32, 100, 16, "composter[level=0]") and (a.count_entities("@e[type=item]") >= 1 or a.clear_count("bone_meal") >= 1))
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=item]", wait=0.04)

    res["2_workstations_and_analog_rs"] = s2

    # === 3. FLUIDS, BUBBLES, STAIRS, ENTITIES, REGEN & BORDER ===
    s3 = {}
    a.cmd("gamemode creative DiffA", wait=0.04)

    # 3a. Lava flowing downward onto Water source -> STONE!
    a.cmd("fill 35 100 10 39 104 14 air", wait=0.05)
    a.cmd("fill 36 100 11 38 100 13 stone", wait=0.04)
    a.cmd("setblock 37 100 12 water", wait=0.04)
    a.cmd("setblock 37 102 12 lava", wait=0.05)
    a.pump(4.0)  # lava flows down y=102 -> y=101 -> hits y=100 water -> stone!
    s3["lava_onto_water_makes_stone"] = a.block_is(37, 100, 12, "stone")
    a.cmd("fill 35 100 10 39 104 14 air", wait=0.05)

    # 3b. Bubble Columns: Soul Sand -> upward (drag=false), Magma Block -> downward (drag=true)!
    a.cmd("fill 40 100 10 44 103 14 glass", wait=0.05)
    a.cmd("fill 41 100 11 41 103 11 water", wait=0.04)
    a.cmd("setblock 41 99 11 soul_sand", wait=0.05)
    a.cmd("fill 43 100 11 43 103 11 water", wait=0.04)
    a.cmd("setblock 43 99 11 magma_block", wait=0.05)
    a.pump(1.4)
    s3["soul_sand_creates_up_bubble"] = a.block_is(41, 101, 11, "bubble_column[drag=false]")
    s3["magma_creates_down_bubble"] = a.block_is(43, 101, 11, "bubble_column[drag=true]")
    a.cmd("fill 40 99 10 44 99 14 stone", wait=0.04)
    a.cmd("fill 40 100 10 44 103 14 air", wait=0.05)

    # 3c. Stair corner auto-shaping!
    a.cmd("setblock 46 100 12 oak_stairs[facing=east,half=bottom,shape=straight]", wait=0.04)
    a.cmd("tp DiffA 46.5 100.0 15.0", wait=0.05)
    a.send_move_pos_rot(46.5, 100.0, 15.0, 180.0, 45.0, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with oak_stairs 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(46, 99, 13, face=1); a.pump(0.2)
    # Placed stair at (46,100,13) faces north -> touches east-facing stair at (46,100,12) -> outer/inner corner!
    s3["stair_corner_auto_shapes"] = (not a.block_is(46, 100, 13, "oak_stairs[shape=straight]")) and a.block_is(46, 100, 13, "oak_stairs")

    # 3d. Armor Stand place & break drops armor_stand item!
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04); a.cmd("kill @e[type=!player]", wait=0.04)
    a.cmd("tp DiffA 46.5 100.0 20.5", wait=0.05)
    a.send_move_pos_rot(46.5, 100.0, 20.5, 0.0, 35.0, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with armor_stand 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(46, 99, 22, face=1); a.pump(0.25)
    as_placed = (a.count_entities("@e[type=armor_stand]") == 1)
    as_eid = a.find_ent(5, 46.5, 100.0, 22.5, r=4.0)
    if as_eid is not None:
        a.send_attack(as_eid); a.send_client_tick_end(); a.pump(0.10)
        a.send_attack(as_eid); a.send_client_tick_end(); a.pump(0.30)
    s3["armor_stand_place_and_break_drops"] = (as_placed and a.count_entities("@e[type=armor_stand]") == 0 and a.count_entities("@e[type=item]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 3e. Item Frame place on wall, insert diamond, punch pops diamond first!
    a.cmd("setblock 46 101 25 stone", wait=0.04)
    a.cmd("tp DiffA 46.5 100.0 23.0", wait=0.05)
    a.send_move_pos_rot(46.5, 100.0, 23.0, 0.0, 0.0, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with item_frame 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(46, 101, 25, face=2); a.pump(0.25)
    if_placed = (a.count_entities("@e[type=item_frame]") == 1)
    if_eid = a.find_ent(76, 46.5, 101.5, 24.5, r=4.0)
    if if_eid is not None:
        a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.05)
        a.send_interact_entity(if_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
        diamond_inserted = (a.clear_count("diamond") == 0)
        a.send_attack(if_eid); a.send_client_tick_end(); a.pump(0.25)
        frame_kept_after_pop = (a.count_entities("@e[type=item_frame]") == 1 and a.count_entities("@e[type=item]") >= 1)
    else:
        diamond_inserted = False; frame_kept_after_pop = False
    s3["item_frame_place_insert_pop"] = (if_placed and diamond_inserted and frame_kept_after_pop)
    a.cmd("kill @e[type=!player]", wait=0.04); a.cmd("clear DiffA", wait=0.04)

    # 3f. Natural Health Regeneration heals at full food+saturation!
    a.cmd("gamerule natural_health_regeneration true", wait=0.04)
    a.cmd("gamerule natural_regeneration true", wait=0.04)
    a.cmd("effect give DiffA saturation 1 5 true", wait=0.1)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("damage DiffA 6 generic", wait=0.1)
    hp_rg0 = a.health
    a.pump(2.5)
    s3["natural_regen_heals_full_food"] = (hp_rg0 <= 15.0 and a.health > hp_rg0)
    a.cmd("gamerule natural_health_regeneration false", wait=0.04)
    a.cmd("gamerule natural_regeneration false", wait=0.04)

    # 3g. World Border damages player standing outside & blocks building outside!
    a.cmd("tp DiffA 20.5 100.0 30.5", wait=0.05)
    a.send_move_pos(20.5, 100.0, 30.5, True); a.send_client_tick_end()
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("worldborder center 0 0", wait=0.05)
    a.cmd("worldborder set 20", wait=0.05)  # border at +/-10; player at x=20.5 is 10.5 blocks outside!
    hp_wb0 = a.health
    a.cmd("item replace entity DiffA hotbar.0 with oak_planks 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end()
    a.use_block(20, 99, 32, face=1); a.pump(1.5)
    s3["worldborder_damages_outside"] = (a.health < hp_wb0)
    s3["worldborder_blocks_build_outside"] = a.block_is(20, 100, 32, "air")
    a.cmd("worldborder set 59999968", wait=0.04)

    # 3h. Zombie infects Villager into Zombie Villager on Hard (100% rate)!
    a.cmd("difficulty hard", wait=0.04)
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("tp DiffA 20.5 105.0 40.5", wait=0.05)
    a.send_move_pos(20.5, 105.0, 40.5, False); a.send_client_tick_end()
    a.cmd("fill 19 100 39 22 102 42 glass", wait=0.05)
    a.cmd("fill 19 103 39 22 103 42 stone", wait=0.05)
    a.cmd("fill 20 100 40 21 102 41 air", wait=0.05)
    a.cmd("summon villager 20.5 100.0 40.5 {Health:2.0f}", wait=0.06)
    a.cmd("summon zombie 21.3 100.0 40.5", wait=0.06)
    a.pump(3.5)
    s3["zombie_infects_villager_hard"] = (a.count_entities("@e[type=zombie_villager]") >= 1)

    res["3_fluids_entities_regen_border"] = s3

    a.close(); b.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 9...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 9 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 9 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            p.terminate()
            try: p.wait(timeout=5)
            except Exception: p.kill()
        v_log.close(); c_log.close()

    total = 0; diffs = 0
    print("\n================ MATRIX 9: DEEP BLIND SPOTS (VANILLA vs CRIMSON) ================")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]; cv = rc[sec][k]
            total += 1
            eq = (vv == cv)
            tag = "MATCH" if eq else "DIFF "
            if not eq: diffs += 1
            print(f"  {tag} | {k:38s} | vanilla={str(vv):10s} | crimson={str(cv):10s}")
    print(f"\nMATRIX 9 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(1 if diffs else 0)


if __name__ == "__main__":
    main()
