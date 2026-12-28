#!/usr/bin/env python3
"""Differential Matrix 11: 28 Brand-New Untested Survival, Enchantment, Interactive Block,
Entity & Respawn Anchor Edge Cases vs Official Vanilla 26.4.1."""
import os, sys, time, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m11_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m11_c")
PORT_V = 26405
PORT_C = 26406


class M11Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.m11_cid = 0
        self.m11_scores = {}
        self.m11_ents = {}   # eid -> (etype, x, y, z)
        self.m11_effects = set()

    def _handle_play_packet(self, pid, payload):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(payload)
                owner = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.m11_scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                b = ep.Buf(payload)
                self.m11_cid = b.read_varint()
            elif pid == 18:  # CONTAINER_CLOSE
                self.m11_cid = 0
            elif pid == 1:  # ADD_ENTITY
                b = ep.Buf(payload)
                eid = b.read_varint()
                _uuid = b.read_bytes(16)
                etype = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                self.m11_ents[eid] = (etype, ex, ey, ez)
            elif pid == 75:  # REMOVE_ENTITIES
                b = ep.Buf(payload)
                cnt = b.read_varint()
                for _ in range(cnt):
                    self.m11_ents.pop(b.read_varint(), None)
            elif pid == 136:  # UPDATE_MOB_EFFECT
                b = ep.Buf(payload)
                eid = b.read_varint()
                eff_id = b.read_varint()
                if eid == self.eid:
                    self.m11_effects.add(eff_id)
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.05):
        self.send_command(text)
        self.send_client_tick_end()
        if wait > 0:
            self.pump(wait)

    def run_score(self, full_exec_cmd, obj="m11", wait=0.12):
        self.m11_scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999999", wait=0.04)
        self.m11_scores.pop((self.username, obj), None)
        self.cmd(full_exec_cmd, wait=wait)
        return self.m11_scores.get((self.username, obj), -999999)

    def block_is(self, x, y, z, spec):
        return self.run_score(
            f"execute store success score {self.username} m11 if block {x} {y} {z} {spec}"
        ) == 1

    def block_is_nether(self, x, y, z, spec):
        return self.run_score(
            f"execute store success score {self.username} m11 in minecraft:the_nether if block {x} {y} {z} {spec}",
            wait=0.25,
        ) == 1

    def clear_count(self, item_pred):
        v = self.run_score(
            f"execute store result score {self.username} m11 run clear {self.username} {item_pred} 0"
        )
        return max(0, v) if v != -999999 else 0

    def count_entities(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m11 if entity {sel}"
        )
        return max(0, v) if v != -999999 else 0

    def entity_health(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m11 run data get entity {sel} Health 100"
        )
        return v / 100.0 if v != -999999 else -1.0

    def player_data(self, path, scale=1):
        return self.run_score(
            f"execute store result score {self.username} m11 run data get entity {self.username} {path} {scale}"
        )

    def find_ent(self, etype, x, y, z, r=8.0):
        best = None; best_d = r * r
        for eid, (et, ex, ey, ez) in list(self.m11_ents.items()):
            if etype is not None and et != etype:
                continue
            d = (ex - x) ** 2 + (ey - y) ** 2 + (ez - z) ** 2
            if d < best_d:
                best_d = d; best = eid
        return best

    def use_block(self, x, y, z, face=1, hand=0, cx=0.5, cy=0.5, cz=0.5):
        self.send_use_item_on(x, y, z, face=face, hand=hand, cx=cx, cy=cy, cz=cz)
        self.send_client_tick_end()

    def click(self, cid, slot, button=0, mode=0):
        self.send_container_click(cid, slot, button=button, mode=mode)
        self.send_client_tick_end()

    def break_surv(self, x, y, z, hold_s=0.55):
        self.send_player_action(0, x, y, z, face=1); self.send_client_tick_end()
        self.pump(hold_s)
        self.send_player_action(3, x, y, z, face=1); self.send_client_tick_end()
        self.pump(0.15)


def run_matrix(port, label):
    res = {}
    a = M11Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m11 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m11", wait=0.05)
    a.cmd("gamerule doDaylightCycle false", wait=0.03)
    a.cmd("gamerule advance_time false", wait=0.03)
    a.cmd("gamerule doMobSpawning false", wait=0.03)
    a.cmd("gamerule spawn_mobs false", wait=0.03)
    a.cmd("gamerule doWeatherCycle false", wait=0.03)
    a.cmd("gamerule advance_weather false", wait=0.03)
    a.cmd("gamerule natural_health_regeneration false", wait=0.03)
    a.cmd("weather clear", wait=0.03)
    a.cmd("time set 6000", wait=0.03)
    a.cmd("difficulty normal", wait=0.03)
    a.cmd("worldborder center 0 0", wait=0.03)
    a.cmd("worldborder set 59999968", wait=0.03)

    for x0 in (0, 32):
        for z0 in (0, 32):
            a.cmd(f"fill {x0} 99 {z0} {x0+31} 99 {z0+31} stone", wait=0.03)
            a.cmd(f"fill {x0} 100 {z0} {x0+31} 112 {z0+31} air", wait=0.03)
    a.cmd("kill @e[type=!player]", wait=0.06)

    # =====================================================================
    # SECTION 1: Enchantments, Combat Specialties & Workstations (10 checks)
    # =====================================================================
    s1 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)

    # 1a. Grindstone strips Sharpness III & awards XP!
    a.cmd("setblock 5 100 5 grindstone", wait=0.04)
    a.cmd("tp DiffA 5.5 100.0 3.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("xp set DiffA 0 points", wait=0.03)
    a.cmd("xp set DiffA 0 levels", wait=0.03)
    xp0_gs = a.player_data("XpTotal")
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[enchantments={sharpness:3}] 1", wait=0.04)
    a.m11_cid = 0
    a.use_block(5, 100, 5, face=1); a.pump(0.25)
    cid = a.m11_cid
    if cid > 0:
        # Grindstone: 0=top, 1=bot, 2=out, 3..29=main, 30..38=hotbar
        a.click(cid, 30, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.08)
        a.click(cid, 2, 0, 1); a.pump(0.15)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.15)
    # Walk slightly closer to pick up any spawned XP orb!
    a.cmd("tp DiffA 5.5 100.0 5.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.6)
    xp1_gs = a.player_data("XpTotal")
    s1["grindstone_strips_enchant_awards_xp"] = (
        a.clear_count("diamond_sword[enchantments={sharpness:3}]") == 0
        and a.clear_count("diamond_sword") == 1
        and xp1_gs > xp0_gs
    )

    # 1b. Grindstone removes Sharpness III but PRESERVES Curse of Vanishing!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 5.5 100.0 3.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[enchantments={sharpness:3,vanishing_curse:1}] 1", wait=0.04)
    a.m11_cid = 0
    a.use_block(5, 100, 5, face=1); a.pump(0.25)
    cid = a.m11_cid
    if cid > 0:
        a.click(cid, 30, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.08)
        a.click(cid, 2, 0, 1); a.pump(0.15)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.15)
    s1["grindstone_preserves_curse"] = (
        a.clear_count("diamond_sword[enchantments={sharpness:3}]") == 0
        and a.clear_count("diamond_sword[enchantments={vanishing_curse:1}]") == 1
    )

    # 1c. Fire Aspect II sword killing a Cow drops cooked_beef (steak)!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("tp DiffA 10.5 100.0 3.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[enchantments={fire_aspect:2}] 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.7)
    a.m11_ents.clear()
    a.cmd("summon cow 10.5 100.0 5.5 {NoAI:1b,Health:5.0f}", wait=0.1)
    cow_eid = a.find_ent(30, 10.5, 100.0, 5.5, r=5.0)
    if cow_eid is not None:
        a.send_attack(cow_eid); a.send_client_tick_end(); a.pump(0.25)
    a.cmd("tp DiffA 10.5 100.0 5.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.85)
    s1["fire_aspect_cow_drops_cooked_beef"] = (a.clear_count("cooked_beef") >= 1)

    # 1d. Smite V deals strictly more damage to Zombie than unenchanted Diamond Sword!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("tp DiffA 15.5 100.0 3.5", wait=0.05)
    a.send_move_pos(15.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("fill 14 103 4 17 103 7 stone", wait=0.03)  # shade so zombie doesn't burn
    a.m11_ents.clear()
    a.cmd("summon zombie 15.5 100.0 5.5 {NoAI:1b,Health:50.0f}", wait=0.1)
    z1_eid = a.find_ent(None, 15.5, 100.0, 5.5, r=4.0)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.75)
    hp_z_before = a.entity_health("@e[type=zombie,limit=1]")
    if z1_eid is not None:
        a.send_attack(z1_eid); a.send_client_tick_end(); a.pump(0.15)
    dmg_plain = hp_z_before - a.entity_health("@e[type=zombie,limit=1]")
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.m11_ents.clear()
    a.cmd("summon zombie 15.5 100.0 5.5 {NoAI:1b,Health:50.0f}", wait=0.1)
    z2_eid = a.find_ent(None, 15.5, 100.0, 5.5, r=4.0)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[enchantments={smite:5}] 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.75)
    hp_z2_before = a.entity_health("@e[type=zombie,limit=1]")
    if z2_eid is not None:
        a.send_attack(z2_eid); a.send_client_tick_end(); a.pump(0.15)
    dmg_smite = hp_z2_before - a.entity_health("@e[type=zombie,limit=1]")
    print(f"  [{label}] smite5 dmg={dmg_smite:.1f} vs plain={dmg_plain:.1f}")
    s1["smite5_deals_more_to_zombie"] = (dmg_smite >= dmg_plain + 8.0)

    # 1e. Feather Falling IV reduces 10-block fall damage!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.03)
    a.cmd("tp DiffA 20.5 110.0 5.5", wait=0.05)
    a.send_move_pos(20.5, 110.0, 5.5, False); a.send_client_tick_end(); a.pump(0.1)
    hp_f0 = a.health
    for fy in (108.0, 105.0, 102.0):
        a.send_move_pos(20.5, fy, 5.5, False); a.send_client_tick_end(); a.pump(0.05)
    a.send_move_pos(20.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.3)
    dmg_bare = hp_f0 - a.health
    # Heal & equip Feather Falling IV boots!
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.1)
    a.cmd("item replace entity DiffA armor.feet with diamond_boots[enchantments={feather_falling:4}] 1", wait=0.05)
    a.cmd("tp DiffA 20.5 110.0 5.5", wait=0.05)
    a.send_move_pos(20.5, 110.0, 5.5, False); a.send_client_tick_end(); a.pump(0.15)
    hp_f1 = a.health
    for fy in (108.0, 105.0, 102.0):
        a.send_move_pos(20.5, fy, 5.5, False); a.send_client_tick_end(); a.pump(0.05)
    a.send_move_pos(20.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.3)
    dmg_ff = hp_f1 - a.health
    print(f"  [{label}] fall 10b bare={dmg_bare:.1f} vs ff4={dmg_ff:.1f}")
    s1["feather_falling4_reduces_fall"] = (dmg_bare >= 6.0 and dmg_ff < dmg_bare - 1.5)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)

    # 1f. Mending repairs damaged pickaxe when collecting XP orb!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 24.5 100.0 5.5", wait=0.05)
    a.send_move_pos(24.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_pickaxe[damage=40,enchantments={mending:1}] 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.cmd("summon experience_orb 24.5 100.5 5.5 {Value:10}", wait=0.05)
    a.pump(0.6)
    s1["mending_repairs_on_xp_orb"] = (
        a.clear_count("diamond_pickaxe[damage=40]") == 0 and a.clear_count("diamond_pickaxe") == 1
    )

    # 1g. Frost Walker freezes adjacent water source at y=99 into frosted_ice!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 29 99 5 water", wait=0.04)
    a.cmd("item replace entity DiffA armor.feet with diamond_boots[enchantments={frost_walker:1}] 1", wait=0.04)
    a.cmd("tp DiffA 27.5 100.0 5.5", wait=0.05)
    a.send_move_pos(27.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.1)
    a.send_move_pos(28.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.35)
    s1["frost_walker_freezes_water"] = a.block_is(29, 99, 5, "frosted_ice")
    a.cmd("clear DiffA", wait=0.04)

    # 1h. Beacon Tier-1 pyramid grants Speed (effect id 0) to nearby player!
    a.cmd("fill 34 99 4 36 99 6 iron_block", wait=0.04)
    a.cmd("setblock 35 100 5 beacon", wait=0.04)
    a.cmd("tp DiffA 35.5 100.0 3.0", wait=0.05)
    a.send_move_pos(35.5, 100.0, 3.0, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("effect clear DiffA", wait=0.04)
    a.m11_effects.clear()
    a.cmd("item replace entity DiffA hotbar.0 with iron_ingot 1", wait=0.04)
    a.m11_cid = 0
    a.use_block(35, 100, 5, face=1); a.pump(0.25)
    cid = a.m11_cid
    if cid > 0:
        # Beacon: 0=payment, 1..27=main, 28..36=hotbar
        a.click(cid, 28, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.08)
        a.send_set_beacon(0, None); a.send_client_tick_end(); a.pump(0.2)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    a.pump(4.6)
    s1["beacon_tier1_grants_speed"] = (0 in a.m11_effects)
    a.cmd("effect clear DiffA", wait=0.04)

    # 1i. Villager Trade: buy 1 emerald for 20 wheat via Merchant GUI!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("tp DiffA 42.5 100.0 3.5", wait=0.05)
    a.send_move_pos(42.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.m11_ents.clear()
    a.cmd('summon villager 42.5 100.0 5.5 {NoAI:1b,VillagerData:{profession:"minecraft:farmer",level:1},Offers:{Recipes:[{buy:{id:"minecraft:wheat",count:20},sell:{id:"minecraft:emerald",count:1},maxUses:16,xp:2}]}}', wait=0.1)
    vil_eid = a.find_ent(145, 42.5, 100.0, 5.5, r=5.0)
    a.cmd("item replace entity DiffA hotbar.0 with wheat 20", wait=0.04)
    a.m11_cid = 0
    if vil_eid is not None:
        a.send_interact_entity(vil_eid, hand=0); a.send_client_tick_end(); a.pump(0.25)
    cid = a.m11_cid
    if cid > 0:
        a.send_select_trade(0); a.send_client_tick_end(); a.pump(0.1)
        a.click(cid, 2, 0, 1); a.pump(0.15)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s1["villager_trade_executes"] = (a.clear_count("emerald") >= 1 and a.clear_count("wheat") == 0)

    # 1j. Silk Touch drops diamond_ore block vs plain pickaxe drops diamond gem!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 48 100 5 diamond_ore", wait=0.04)
    a.cmd("setblock 50 100 5 diamond_ore", wait=0.04)
    a.cmd("tp DiffA 48.5 100.0 3.5", wait=0.05)
    a.send_move_pos(48.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_pickaxe[enchantments={silk_touch:1,efficiency:5}] 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond_pickaxe[enchantments={efficiency:5}] 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.break_surv(48, 100, 5, hold_s=0.35)
    a.cmd("tp DiffA 48.5 100.0 5.5", wait=0.04)
    a.send_move_pos(48.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.85)
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.05)
    a.break_surv(50, 100, 5, hold_s=0.35)
    a.cmd("tp DiffA 50.5 100.0 5.5", wait=0.04)
    a.send_move_pos(50.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.85)
    s1["silk_touch_vs_plain_diamond_ore"] = (
        a.clear_count("diamond_ore") == 1 and a.clear_count("diamond") == 1
    )
    res["1_enchants_and_workstations"] = s1

    # =====================================================================
    # SECTION 2: Interactive Blocks, Agriculture & Liquids (10 checks)
    # =====================================================================
    s2 = {}
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2a. Farmland trample: landing on farmland from 2 blocks high turns it to dirt!
    a.cmd("setblock 5 99 20 farmland[moisture=7]", wait=0.04)
    a.cmd("tp DiffA 5.5 102.5 20.5", wait=0.05)
    a.send_move_pos(5.5, 102.5, 20.5, False); a.send_client_tick_end(); a.pump(0.05)
    a.send_move_pos(5.5, 101.0, 20.5, False); a.send_client_tick_end(); a.pump(0.05)
    a.send_move_pos(5.5, 99.9375, 20.5, True); a.send_client_tick_end(); a.pump(0.25)
    s2["farmland_trample_turns_to_dirt"] = a.block_is(5, 99, 20, "dirt")

    # 2b. Wheat bone meal advances age, breaking age=7 drops wheat + seeds!
    a.cmd("setblock 10 99 20 farmland[moisture=7]", wait=0.04)
    a.cmd("setblock 10 100 20 wheat[age=0]", wait=0.04)
    a.cmd("tp DiffA 10.5 100.0 18.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with bone_meal 5", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(10, 100, 20, face=1); a.pump(0.2)
    bm_grew = not a.block_is(10, 100, 20, "wheat[age=0]")
    a.cmd("setblock 10 100 20 wheat[age=7]", wait=0.04)
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.send_player_action(0, 10, 100, 20, face=1); a.send_client_tick_end(); a.pump(0.15)
    a.cmd("tp DiffA 10.5 100.0 20.5", wait=0.04)
    a.send_move_pos(10.5, 100.0, 20.5, True); a.send_client_tick_end(); a.pump(0.85)
    s2["wheat_bone_meal_and_harvest_drops"] = (
        bm_grew and a.clear_count("wheat") >= 1 and a.clear_count("wheat_seeds") >= 1
    )

    # 2c. Cauldron water fill (water_bucket), glass_bottle scoop (level 3->2), bucket empty!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 15 100 20 cauldron", wait=0.04)
    a.cmd("tp DiffA 15.5 100.0 18.5", wait=0.05)
    a.send_move_pos(15.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with water_bucket 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with glass_bottle 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(15, 100, 20, face=1); a.pump(0.2)
    c_fill = a.block_is(15, 100, 20, "water_cauldron[level=3]") and a.clear_count("bucket") == 1
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(15, 100, 20, face=1); a.pump(0.2)
    c_bot = a.block_is(15, 100, 20, "water_cauldron[level=2]") and a.clear_count("potion") == 1
    a.cmd("setblock 15 100 20 water_cauldron[level=3]", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(15, 100, 20, face=1); a.pump(0.2)
    c_emp = a.block_is(15, 100, 20, "cauldron") and a.clear_count("water_bucket") == 1
    s2["cauldron_water_fill_bottle_empty"] = (c_fill and c_bot and c_emp)

    # 2d. Lava Cauldron hurts player standing inside it!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("setblock 20 100 20 lava_cauldron", wait=0.04)
    a.cmd("tp DiffA 20.5 100.3 20.5", wait=0.05)
    hp_lc0 = a.health
    a.send_move_pos(20.5, 100.3, 20.5, True); a.send_client_tick_end(); a.pump(0.8)
    s2["lava_cauldron_hurts_player"] = (a.health < hp_lc0)
    a.cmd("tp DiffA 20.5 100.0 18.0", wait=0.05)
    a.send_move_pos(20.5, 100.0, 18.0, True); a.send_client_tick_end()
    a.cmd("setblock 20 100 18 water", wait=0.03); a.pump(0.15)
    a.cmd("setblock 20 100 18 air", wait=0.03)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)

    # 2e. Lit Campfire extinguished by Shovel right-click!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 25 100 20 campfire[lit=true]", wait=0.04)
    a.cmd("tp DiffA 25.5 100.0 18.5", wait=0.05)
    a.send_move_pos(25.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_shovel 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(25, 100, 20, face=1); a.pump(0.25)
    s2["campfire_extinguished_by_shovel"] = a.block_is(25, 100, 20, "campfire[lit=false]")

    # 2f. Flint & Steel ignites TNT directly into primed TNT entity!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 30 100 20 tnt", wait=0.04)
    a.cmd("tp DiffA 30.5 100.0 18.5", wait=0.05)
    a.send_move_pos(30.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with flint_and_steel 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(30, 100, 20, face=1); a.pump(0.25)
    s2["flint_and_steel_ignites_tnt"] = (
        a.block_is(30, 100, 20, "air") and a.count_entities("@e[type=tnt]") >= 1
    )
    a.cmd("kill @e[type=tnt]", wait=0.05)

    # 2g. Scaffolding bottom break collapses entire 4-high pillar!
    a.cmd("fill 35 100 20 35 103 20 scaffolding", wait=0.04)
    a.cmd("tp DiffA 35.5 100.0 18.5", wait=0.05)
    a.send_move_pos(35.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.send_player_action(0, 35, 100, 20, face=1); a.send_client_tick_end(); a.pump(0.35)
    s2["scaffolding_bottom_break_collapses"] = (
        a.block_is(35, 100, 20, "air") and a.block_is(35, 103, 20, "air")
    )

    # 2h. Copper waxing with Honeycomb & wax scraping with Axe!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 40 100 20 copper_block", wait=0.04)
    a.cmd("tp DiffA 40.5 100.0 18.5", wait=0.05)
    a.send_move_pos(40.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with honeycomb 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond_axe 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(40, 100, 20, face=1); a.pump(0.2)
    waxed = a.block_is(40, 100, 20, "waxed_copper_block")
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(40, 100, 20, face=1); a.pump(0.2)
    scraped = a.block_is(40, 100, 20, "copper_block")
    s2["copper_wax_and_axe_scrape"] = (waxed and scraped)

    # 2i. Shears carves Pumpkin into Carved Pumpkin & drops pumpkin_seeds!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 45 100 20 pumpkin", wait=0.04)
    a.cmd("tp DiffA 45.5 100.0 18.5", wait=0.05)
    a.send_move_pos(45.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with shears 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(45, 100, 20, face=2); a.pump(0.25)
    carved = a.block_is(45, 100, 20, "carved_pumpkin")
    a.cmd("tp DiffA 45.5 100.0 19.2", wait=0.04)
    a.send_move_pos(45.5, 100.0, 19.2, True); a.send_client_tick_end(); a.pump(0.85)
    s2["pumpkin_shears_carves_and_drops_seeds"] = (carved and a.clear_count("pumpkin_seeds") >= 1)

    # 2j. Chiseled Bookshelf stores book & powers comparator -> redstone_lamp!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 50 100 20 chiseled_bookshelf[facing=north]", wait=0.04)
    a.cmd("setblock 50 100 21 comparator[facing=north]", wait=0.04)
    a.cmd("setblock 50 100 22 redstone_lamp", wait=0.04)
    a.cmd("tp DiffA 50.5 100.0 18.5", wait=0.05)
    a.send_move_pos(50.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with book 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(50, 100, 20, face=2, cx=0.2, cy=0.75, cz=0.0); a.pump(0.35)
    s2["chiseled_bookshelf_book_and_comparator"] = (
        a.clear_count("book") == 0 and a.block_is(50, 100, 22, "redstone_lamp[lit=true]")
    )
    res["2_blocks_agri_liquids"] = s2

    # =====================================================================
    # SECTION 3: Iconic Entities, Boss Objects, Pistons & Respawn Anchor (8 checks)
    # =====================================================================
    s3 = {}
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3a. Sheep shearing drops wool once and prevents immediate re-shearing!
    a.cmd("tp DiffA 5.5 100.0 33.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with shears 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.m11_ents.clear()
    a.cmd("summon sheep 5.5 100.0 35.5 {NoAI:1b}", wait=0.1)
    sh_eid = a.find_ent(116, 5.5, 100.0, 35.5, r=5.0)
    if sh_eid is not None:
        a.send_interact_entity(sh_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
    a.cmd("tp DiffA 5.5 100.0 35.5", wait=0.04)
    a.send_move_pos(5.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.85)
    w1 = a.clear_count("white_wool")
    a.cmd("clear DiffA white_wool", wait=0.04)
    if sh_eid is not None:
        a.send_interact_entity(sh_eid, hand=0); a.send_client_tick_end(); a.pump(0.7)
    w2 = a.clear_count("white_wool")
    print(f"  [{label}] sheep shear sh_eid={sh_eid} w1={w1} w2={w2}")
    s3["sheep_shear_drops_wool_once"] = (w1 >= 1 and w2 == 0)

    # 3b. Cow milking (bucket -> milk_bucket) & Mooshroom stew (bowl -> mushroom_stew)!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("tp DiffA 12.5 100.0 33.5", wait=0.05)
    a.send_move_pos(12.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with bucket 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with bowl 1", wait=0.04)
    a.m11_ents.clear()
    a.cmd("summon cow 11.5 100.0 35.5 {NoAI:1b}", wait=0.1)
    a.cmd("summon mooshroom 13.5 100.0 35.5 {NoAI:1b}", wait=0.1)
    c_eid = a.find_ent(30, 11.5, 100.0, 35.5, r=4.0)
    m_eid = a.find_ent(89, 13.5, 100.0, 35.5, r=4.0)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    if c_eid is not None:
        a.send_interact_entity(c_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    if m_eid is not None:
        a.send_interact_entity(m_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
    s3["cow_milk_and_mooshroom_stew"] = (
        a.clear_count("milk_bucket") == 1 and a.clear_count("mushroom_stew") == 1
    )

    # 3c. Decorated Pot shatters when hit by arrow!
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 20 100 35 decorated_pot", wait=0.04)
    a.cmd("summon arrow 20.5 102.0 35.5 {Motion:[0.0,-0.8,0.0]}", wait=0.05)
    a.pump(0.35)
    s3["decorated_pot_shatters_on_arrow"] = (
        a.block_is(20, 100, 35, "air") and a.count_entities("@e[type=item]") >= 1
    )

    # 3d. End Crystal punch explodes & craters surrounding stone!
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 26 99 35 obsidian", wait=0.04)
    a.cmd("setblock 27 100 35 oak_planks", wait=0.04)
    a.cmd("tp DiffA 26.5 100.0 33.5", wait=0.05)
    a.send_move_pos(26.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.m11_ents.clear()
    a.cmd("summon end_crystal 26.5 100.0 35.5", wait=0.1)
    ec_eid = a.find_ent(46, 26.5, 100.0, 35.5, r=5.0)
    if ec_eid is not None:
        a.send_attack(ec_eid); a.send_client_tick_end(); a.pump(0.3)
    s3["end_crystal_punch_explodes"] = (
        a.count_entities("@e[type=end_crystal]") == 0 and a.block_is(27, 100, 35, "air")
    )

    # 3e. Dragon Egg teleports away when right-clicked!
    a.cmd("setblock 34 100 35 dragon_egg", wait=0.04)
    a.cmd("tp DiffA 34.5 100.0 33.5", wait=0.05)
    a.send_move_pos(34.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.use_block(34, 100, 35, face=1); a.pump(0.25)
    s3["dragon_egg_teleports_on_click"] = a.block_is(34, 100, 35, "air")

    # 3f. Sticky Piston retracts gold_block vs Normal Piston leaves it + Obsidian immovable!
    a.cmd("setblock 40 100 35 sticky_piston[facing=east]", wait=0.03)
    a.cmd("setblock 41 100 35 gold_block", wait=0.03)
    a.cmd("setblock 39 100 35 redstone_block", wait=0.03); a.pump(0.3)
    sp_ext = a.block_is(42, 100, 35, "gold_block")
    a.cmd("setblock 39 100 35 air", wait=0.03); a.pump(0.3)
    sp_ret = a.block_is(41, 100, 35, "gold_block")

    a.cmd("setblock 40 100 38 piston[facing=east]", wait=0.03)
    a.cmd("setblock 41 100 38 gold_block", wait=0.03)
    a.cmd("setblock 39 100 38 redstone_block", wait=0.03); a.pump(0.3)
    a.cmd("setblock 39 100 38 air", wait=0.03); a.pump(0.3)
    np_left = a.block_is(42, 100, 38, "gold_block")

    a.cmd("setblock 40 100 41 piston[facing=east]", wait=0.03)
    a.cmd("setblock 41 100 41 obsidian", wait=0.03)
    a.cmd("setblock 39 100 41 redstone_block", wait=0.03); a.pump(0.3)
    obs_immov = a.block_is(41, 100, 41, "obsidian")
    s3["sticky_vs_normal_piston_and_obsidian"] = (sp_ext and sp_ret and np_left and obs_immov)

    # 3g. Respawn Anchor: Glowstone charges 0 -> 1, empty-hand right-click in Overworld EXPLODES!
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("effect give DiffA resistance 10 4 true", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 50 100 35 respawn_anchor[charges=0]", wait=0.04)
    a.cmd("setblock 51 100 35 oak_planks", wait=0.04)
    a.cmd("tp DiffA 50.5 100.0 33.5", wait=0.05)
    a.send_move_pos(50.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with glowstone 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(50, 100, 35, face=1); a.pump(0.2)
    ra_chg = a.block_is(50, 100, 35, "respawn_anchor[charges=1]")
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(50, 100, 35, face=1); a.pump(0.35)
    ra_boom = a.block_is(50, 100, 35, "air") and a.block_is(51, 100, 35, "air")
    s3["respawn_anchor_charge_and_overworld_boom"] = (ra_chg and ra_boom)
    # Respawn if killed by the Overworld explosion
    if a.health <= 0.0:
        a.send_client_command(0); a.send_client_tick_end(); a.pump(0.4)

    # 3h. Respawn Anchor in Nether sets spawn without exploding & consumes 1 charge on respawn!
    a.cmd("effect clear DiffA", wait=0.04)
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("execute in minecraft:the_nether run tp DiffA 20.5 100.0 18.5", wait=0.15)
    a.pump(0.45)
    a.send_move_pos(20.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.12)
    a.cmd("execute in minecraft:the_nether run fill 17 99 17 23 99 23 netherrack", wait=0.05)
    a.cmd("execute in minecraft:the_nether run fill 17 100 17 23 104 23 air", wait=0.05)
    a.cmd("execute in minecraft:the_nether run setblock 20 100 20 respawn_anchor[charges=2]", wait=0.05)
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.pump(0.3)
    a.send_move_pos(20.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.15)
    a.use_block(20, 100, 20, face=1); a.pump(0.35)
    no_boom = a.block_is_nether(20, 100, 20, "respawn_anchor[charges=2]")
    a.cmd("kill DiffA", wait=0.5)
    a.send_client_command(0); a.send_client_tick_end(); a.pump(1.2)
    used_chg = a.block_is_nether(20, 100, 20, "respawn_anchor[charges=1]")
    print(f"  [{label}] respawn_anchor nether pos=({a.x:.1f},{a.y:.1f},{a.z:.1f}) hp={a.health} no_boom={no_boom} used_chg={used_chg}")
    s3["respawn_anchor_nether_spawn_consumes_charge"] = (no_boom and used_chg)

    res["3_entities_pistons_anchor"] = s3
    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 11...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 11 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 11 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            try: p.terminate(); p.wait(timeout=5)
            except Exception:
                try: p.kill()
                except Exception: pass
        v_log.close(); c_log.close()

    total = 0; diffs = 0; false_false = 0
    print("\n=== DIFFERENTIAL MATRIX 11 REPORT (Vanilla 26.4.1 vs Crimson) ===")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]; cv = rc[sec][k]
            total += 1
            if vv == cv:
                tag = "MATCH"
                if vv is False:
                    tag = "MATCH(F/F!)"
                    false_false += 1
            else:
                tag = "DIFF <<<"
                diffs += 1
            print(f"  {k:44s}: vanilla={str(vv):5s} | crimson={str(cv):5s}  [{tag}]")
    print(f"\nSummary: {total - diffs}/{total} MATCH, {diffs} DIFFS, {false_false} False/False")
    sys.exit(1 if (diffs > 0 or false_false > 0) else 0)


if __name__ == "__main__":
    main()
