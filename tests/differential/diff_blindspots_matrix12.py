#!/usr/bin/env python3
"""Differential Matrix 12: 26 Fresh Untested Mechanics — Dispensers/Droppers, Anvil Books,
Status Effects & Undead Reversal, Special Minecarts & Rails, Beehive/FlowerPot/Cake,
Flame Bow, /clone, and Combat/Hazard Gamerules vs Official Vanilla 26.4.1."""
import os, sys, time, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m12_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m12_c")
PORT_V = 26409
PORT_C = 26410


class M12Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.m12_cid = 0
        self.m12_scores = {}
        self.m12_ents = {}

    def _handle_play_packet(self, pid, payload):
        try:
            if pid == 113:
                b = ep.Buf(payload)
                owner = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.m12_scores[(owner, obj)] = val
            elif pid == 61:
                b = ep.Buf(payload)
                self.m12_cid = b.read_varint()
            elif pid == 18:
                self.m12_cid = 0
            elif pid == 1:
                b = ep.Buf(payload)
                eid = b.read_varint()
                _uuid = b.read_bytes(16)
                etype = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                self.m12_ents[eid] = (etype, ex, ey, ez)
            elif pid == 75:
                b = ep.Buf(payload)
                cnt = b.read_varint()
                for _ in range(cnt):
                    self.m12_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.05):
        self.send_command(text)
        self.send_client_tick_end()
        if wait > 0:
            self.pump(wait)

    def run_score(self, full_exec_cmd, obj="m12", wait=0.12):
        self.m12_scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999999", wait=0.04)
        self.m12_scores.pop((self.username, obj), None)
        self.cmd(full_exec_cmd, wait=wait)
        return self.m12_scores.get((self.username, obj), -999999)

    def block_is(self, x, y, z, spec):
        return self.run_score(
            f"execute store success score {self.username} m12 if block {x} {y} {z} {spec}"
        ) == 1

    def clear_count(self, item_pred):
        v = self.run_score(
            f"execute store result score {self.username} m12 run clear {self.username} {item_pred} 0"
        )
        return max(0, v) if v != -999999 else 0

    def count_entities(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m12 if entity {sel}"
        )
        return max(0, v) if v != -999999 else 0

    def entity_health(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m12 run data get entity {sel} Health 100"
        )
        return v / 100.0 if v != -999999 else -1.0

    def player_data(self, path, scale=1):
        return self.run_score(
            f"execute store result score {self.username} m12 run data get entity {self.username} {path} {scale}"
        )

    def find_ent(self, etype, x, y, z, r=8.0):
        best = None; best_d = r * r
        for eid, (et, ex, ey, ez) in list(self.m12_ents.items()):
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


def run_matrix(port, label):
    res = {}
    a = M12Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m12 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m12", wait=0.05)
    a.cmd("gamerule advance_time false", wait=0.03)
    a.cmd("gamerule spawn_mobs false", wait=0.03)
    a.cmd("gamerule advance_weather false", wait=0.03)
    a.cmd("gamerule natural_health_regeneration false", wait=0.03)
    a.cmd("gamerule fall_damage true", wait=0.03)
    a.cmd("gamerule fire_damage true", wait=0.03)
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
    # SECTION 1: Dispenser & Dropper Special Behaviors (7 checks)
    # =====================================================================
    s1 = {}
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)

    # 1a. Dispenser with shears shears a Sheep in front of it!
    a.cmd("setblock 5 100 5 dispenser[facing=east]", wait=0.03)
    a.cmd("item replace block 5 100 5 container.0 with shears 1", wait=0.03)
    a.cmd("summon sheep 6.5 100.0 5.5 {NoAI:1b}", wait=0.06)
    a.cmd("setblock 4 100 5 redstone_block", wait=0.04)
    a.pump(0.4)
    s1["dispenser_shears_sheep"] = (a.count_entities("@e[type=item]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1b. Dispenser with bone_meal grows wheat[age=0] in front!
    a.cmd("setblock 12 99 5 farmland[moisture=7]", wait=0.03)
    a.cmd("setblock 12 100 5 wheat[age=0]", wait=0.03)
    a.cmd("setblock 11 100 5 dispenser[facing=east]", wait=0.03)
    a.cmd("item replace block 11 100 5 container.0 with bone_meal 3", wait=0.03)
    a.cmd("setblock 10 100 5 redstone_block", wait=0.04)
    a.pump(0.4)
    s1["dispenser_bone_meal_grows_wheat"] = (not a.block_is(12, 100, 5, "wheat[age=0]"))

    # 1c. Dispenser with flint_and_steel ignites TNT in front!
    a.cmd("setblock 18 100 5 tnt", wait=0.03)
    a.cmd("setblock 17 100 5 dispenser[facing=east]", wait=0.03)
    a.cmd("item replace block 17 100 5 container.0 with flint_and_steel 1", wait=0.03)
    a.cmd("setblock 16 100 5 redstone_block", wait=0.04)
    a.pump(0.4)
    s1["dispenser_flint_and_steel_ignites_tnt"] = (
        a.block_is(18, 100, 5, "air") and a.count_entities("@e[type=tnt]") >= 1
    )
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1d. Dispenser with water_bucket places water, 2nd pulse scoops it back!
    a.cmd("setblock 25 100 5 stone", wait=0.02); a.cmd("setblock 24 100 4 stone", wait=0.02); a.cmd("setblock 24 100 6 stone", wait=0.02)
    a.cmd("setblock 23 100 5 dispenser[facing=east]", wait=0.03)
    a.cmd("item replace block 23 100 5 container.0 with water_bucket 1", wait=0.03)
    a.cmd("setblock 22 100 5 redstone_block", wait=0.04); a.pump(0.35)
    w_placed = a.block_is(24, 100, 5, "water[level=0]")
    a.cmd("setblock 22 100 5 air", wait=0.04); a.pump(0.25)
    a.cmd("setblock 22 100 5 redstone_block", wait=0.04); a.pump(0.35)
    w_scooped = a.block_is(24, 100, 5, "air")
    s1["dispenser_water_bucket_place_and_scoop"] = (w_placed and w_scooped)

    # 1e. Dispenser with TNT block spawns primed TNT entity in front!
    a.cmd("setblock 30 100 5 dispenser[facing=east]", wait=0.03)
    a.cmd("item replace block 30 100 5 container.0 with tnt 1", wait=0.03)
    a.cmd("setblock 29 100 5 redstone_block", wait=0.04); a.pump(0.35)
    s1["dispenser_tnt_spawns_primed_tnt"] = (a.count_entities("@e[type=tnt]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1f. Dropper facing a chest inserts gold_ingot directly into chest (0 dropped items)!
    a.cmd("setblock 37 100 5 chest", wait=0.03)
    a.cmd("setblock 36 100 5 dropper[facing=east]", wait=0.03)
    a.cmd("item replace block 36 100 5 container.0 with gold_ingot 1", wait=0.03)
    a.cmd("setblock 35 100 5 redstone_block", wait=0.04); a.pump(0.4)
    drop_no_ground = (a.count_entities("@e[type=item]") == 0)
    a.cmd("tp DiffA 37.5 100.0 3.5", wait=0.05)
    a.send_move_pos(37.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("clear DiffA", wait=0.03)
    a.m12_cid = 0
    a.use_block(37, 100, 5, face=1); a.pump(0.25)
    cid = a.m12_cid
    if cid > 0:
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    s1["dropper_inserts_into_facing_chest"] = (drop_no_ground and a.clear_count("gold_ingot") == 1)

    # 1g. Dispenser firing arrow damages cow in front!
    a.cmd("setblock 44 100 5 dispenser[facing=east]", wait=0.03)
    a.cmd("item replace block 44 100 5 container.0 with arrow 1", wait=0.03)
    a.cmd("summon cow 46.5 100.0 5.5 {NoAI:1b,Health:10.0f}", wait=0.06)
    hp_c0 = a.entity_health("@e[type=cow,limit=1]")
    a.cmd("setblock 43 100 5 redstone_block", wait=0.04); a.pump(0.45)
    hp_c1 = a.entity_health("@e[type=cow,limit=1]")
    s1["dispenser_arrow_damages_mob"] = (hp_c0 >= 9.9 and hp_c1 < hp_c0)
    a.cmd("kill @e[type=!player]", wait=0.05)
    res["1_dispensers_and_droppers"] = s1

    # =====================================================================
    # SECTION 2: Anvil Books, Status Effects & Potions (9 checks)
    # =====================================================================
    s2 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.04)

    # 2a. Anvil applies Enchanted Book (Sharpness III) to Diamond Sword!
    a.cmd("setblock 5 100 20 anvil", wait=0.04)
    a.cmd("tp DiffA 5.5 100.0 18.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("xp set DiffA 30 levels", wait=0.03)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with enchanted_book[stored_enchantments={sharpness:3}] 1", wait=0.04)
    a.m12_cid = 0
    a.use_block(5, 100, 20, face=1); a.pump(0.25)
    cid = a.m12_cid
    if cid > 0:
        a.click(cid, 30, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.click(cid, 31, 0, 0); a.pump(0.05); a.click(cid, 1, 0, 0); a.pump(0.08)
        a.click(cid, 2, 0, 1); a.pump(0.12)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s2["anvil_book_applies_sharpness_to_sword"] = (
        a.clear_count("diamond_sword[enchantments={sharpness:3}]") == 1
    )

    # 2b. Anvil combines two Sharpness I books -> Sharpness II book!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with enchanted_book[stored_enchantments={sharpness:1}] 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with enchanted_book[stored_enchantments={sharpness:1}] 1", wait=0.04)
    a.m12_cid = 0
    a.use_block(5, 100, 20, face=1); a.pump(0.25)
    cid = a.m12_cid
    if cid > 0:
        a.click(cid, 30, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.click(cid, 31, 0, 0); a.pump(0.05); a.click(cid, 1, 0, 0); a.pump(0.08)
        a.click(cid, 2, 0, 1); a.pump(0.12)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s2["anvil_combines_two_books_tier_up"] = (
        a.clear_count("enchanted_book[stored_enchantments={sharpness:2}]") == 1
    )

    # 2c. Strength II increases melee damage; Weakness II decreases melee damage!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.03)
    a.cmd("tp DiffA 12.5 100.0 18.5", wait=0.05)
    a.send_move_pos(12.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end()
    def hit_cow_dmg():
        a.cmd("kill @e[type=!player]", wait=0.04)
        a.m12_ents.clear()
        a.cmd("summon iron_golem 12.5 100.0 20.5 {NoAI:1b}", wait=0.08)
        ce = a.find_ent(None, 12.5, 100.0, 20.5, r=5.0)
        a.pump(0.75)
        h0 = a.entity_health("@e[type=iron_golem,limit=1]")
        if ce is not None:
            a.send_attack(ce); a.send_client_tick_end(); a.pump(0.15)
        return h0 - a.entity_health("@e[type=iron_golem,limit=1]")
    dmg_n = hit_cow_dmg()
    a.cmd("effect give DiffA strength 30 1 true", wait=0.04)
    dmg_s = hit_cow_dmg()
    a.cmd("effect clear DiffA", wait=0.03)
    a.cmd("effect give DiffA weakness 30 1 true", wait=0.04)
    dmg_w = hit_cow_dmg()
    a.cmd("effect clear DiffA", wait=0.03)
    print(f"  [{label}] melee dmg: plain={dmg_n:.1f} str2={dmg_s:.1f} weak2={dmg_w:.1f}")
    s2["strength_and_weakness_melee_scaling"] = (dmg_s >= dmg_n + 4.0 and dmg_w <= dmg_n - 4.0)

    # 2d. Slow Falling prevents 10-block fall damage (0.0 dmg)!
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("effect give DiffA slow_falling 30 0 true", wait=0.04)
    a.cmd("tp DiffA 18.5 110.0 20.5", wait=0.05)
    a.send_move_pos(18.5, 110.0, 20.5, False); a.send_client_tick_end(); a.pump(0.08)
    hp_sf0 = a.health
    for fy in (107.0, 104.0, 101.5):
        a.send_move_pos(18.5, fy, 20.5, False); a.send_client_tick_end(); a.pump(0.05)
    a.send_move_pos(18.5, 100.0, 20.5, True); a.send_client_tick_end(); a.pump(0.3)
    s2["slow_falling_prevents_fall_damage"] = (a.health == hp_sf0)
    a.cmd("effect clear DiffA", wait=0.03)

    # 2e. Fire Resistance prevents lava damage (0.0 dmg)!
    a.cmd("setblock 22 100 20 lava", wait=0.04)
    a.cmd("effect give DiffA fire_resistance 30 0 true", wait=0.04)
    a.cmd("tp DiffA 22.5 100.0 20.5", wait=0.05)
    hp_fr0 = a.health
    a.send_move_pos(22.5, 100.0, 20.5, True); a.send_client_tick_end(); a.pump(0.8)
    s2["fire_resistance_prevents_lava_damage"] = (a.health == hp_fr0)
    a.cmd("tp DiffA 22.5 100.0 18.0", wait=0.04)
    a.send_move_pos(22.5, 100.0, 18.0, True); a.send_client_tick_end()
    a.cmd("setblock 22 100 20 air", wait=0.03)
    a.cmd("effect clear DiffA", wait=0.04)
    a.cmd("setblock 22 100 18 water", wait=0.03); a.pump(0.15); a.cmd("setblock 22 100 18 air", wait=0.03)

    # 2f. Absorption absorbs 4.0 HP damage without reducing base health!
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("effect give DiffA absorption 30 0 true", wait=0.05)
    hp_ab0 = a.health
    a.cmd("damage DiffA 4 generic", wait=0.25)
    s2["absorption_absorbs_damage"] = (hp_ab0 >= 19.9 and a.health >= 19.9)
    a.cmd("effect clear DiffA", wait=0.03)

    # 2g. Milk Bucket clears Poison effect and leaves empty bucket!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("effect give DiffA poison 15 1 true", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with milk_bucket 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.send_use_item(0); a.send_client_tick_end(); a.pump(1.85)
    hp_after_milk = a.health
    a.pump(1.5)
    s2["milk_bucket_clears_poison"] = (a.clear_count("bucket") == 1 and a.health >= hp_after_milk)

    # 2h. Undead reversal: instant_health HURTS Zombie and HEALS injured Cow!
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 27 103 19 31 103 22 stone", wait=0.03)
    a.cmd("summon zombie 28.5 100.0 20.5 {NoAI:1b,Health:20.0f}", wait=0.06)
    a.cmd("summon cow 30.5 100.0 20.5 {NoAI:1b,Health:4.0f}", wait=0.06)
    zh0 = a.entity_health("@e[type=zombie,limit=1]")
    ch0 = a.entity_health("@e[type=cow,limit=1]")
    a.cmd("effect give @e[type=zombie] instant_health 1 0 true", wait=0.08)
    a.cmd("effect give @e[type=cow] instant_health 1 0 true", wait=0.08)
    zh1 = a.entity_health("@e[type=zombie,limit=1]")
    ch1 = a.entity_health("@e[type=cow,limit=1]")
    print(f"  [{label}] undead reversal: zombie {zh0:.1f}->{zh1:.1f}, cow {ch0:.1f}->{ch1:.1f}")
    s2["instant_health_undead_reversal"] = (zh1 < zh0 and ch1 > ch0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2i. Flame bow ignites unlit Campfire AND ignites TNT!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 38 100 20 campfire[lit=false]", wait=0.03)
    a.cmd("setblock 42 100 20 tnt", wait=0.03)
    a.cmd("summon arrow 38.5 102.0 20.5 {Motion:[0.0,-0.8,0.0],Fire:200s}", wait=0.05)
    a.cmd("summon arrow 42.5 102.0 20.5 {Motion:[0.0,-0.8,0.0],Fire:200s}", wait=0.05)
    a.pump(0.45)
    s2["flaming_arrow_lights_campfire_and_tnt"] = (
        a.block_is(38, 100, 20, "campfire[lit=true]")
        and a.block_is(42, 100, 20, "air")
        and a.count_entities("@e[type=tnt]") >= 1
    )
    a.cmd("kill @e[type=!player]", wait=0.05)
    res["2_anvil_effects_potions"] = s2

    # =====================================================================
    # SECTION 3: Special Carts/Rails, Blocks, /clone & Gamerules (10 checks)
    # =====================================================================
    s3 = {}
    a.cmd("clear DiffA", wait=0.04)

    # 3a. Chest Minecart: open GUI, store diamond 3, break -> drops chest_minecart + diamond 3!
    a.cmd("tp DiffA 5.5 100.0 33.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with diamond 3", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond_sword 1", wait=0.04)
    a.m12_ents.clear()
    a.cmd("summon chest_minecart 5.5 100.06 35.5", wait=0.1)
    cm_eid = a.find_ent(None, 5.5, 100.06, 35.5, r=5.0)
    a.m12_cid = 0
    if cm_eid is not None:
        a.send_interact_entity(cm_eid, hand=0); a.send_client_tick_end(); a.pump(0.25)
    cid = a.m12_cid
    if cid > 0:
        a.click(cid, 54, 0, 1); a.pump(0.1)  # shift-click diamond 3 into chest_minecart
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.05)
    if cm_eid is not None:
        for _ in range(3):
            a.send_attack(cm_eid); a.send_client_tick_end(); a.pump(0.2)
    a.cmd("tp DiffA 5.5 100.0 35.5", wait=0.04)
    a.send_move_pos(5.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(1.0)
    s3["chest_minecart_break_drops_contents"] = (
        a.clear_count("chest_minecart") == 1 and a.clear_count("diamond") == 3
    )

    # 3b. Detector Rail powers adjacent lamp when Minecart is on it!
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 12 100 35 detector_rail[shape=east_west]", wait=0.04)
    a.cmd("setblock 12 100 36 redstone_lamp", wait=0.04)
    a.cmd("summon minecart 12.5 100.06 35.5", wait=0.06)
    a.pump(0.4)
    s3["detector_rail_powers_lamp"] = a.block_is(12, 100, 36, "redstone_lamp[lit=true]")
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3c. TNT Minecart on powered Activator Rail detonates & breaks adjacent oak_planks!
    a.cmd("setblock 18 99 35 redstone_block", wait=0.03)
    a.cmd("setblock 18 100 35 activator_rail[shape=east_west,powered=true]", wait=0.03)
    a.cmd("setblock 18 100 36 oak_planks", wait=0.03)
    a.cmd("summon tnt_minecart 18.5 100.06 35.5", wait=0.06)
    a.pump(4.6)
    s3["tnt_minecart_activator_rail_explodes"] = (
        a.count_entities("@e[type=tnt_minecart]") == 0 and a.block_is(18, 100, 36, "air")
    )

    # 3d. Beehive honey_level=5 sheared -> 3 honeycomb + level 0; bottled -> honey_bottle + level 0!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 26 100 35 beehive[honey_level=5]", wait=0.04)
    a.cmd("tp DiffA 26.5 100.0 33.5", wait=0.05)
    a.send_move_pos(26.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with shears 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with glass_bottle 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(26, 100, 35, face=1); a.pump(0.2)
    bh_sh = a.block_is(26, 100, 35, "beehive[honey_level=0]")
    a.cmd("tp @e[type=item] DiffA", wait=0.06)
    a.pump(0.75)
    hc_cnt = a.clear_count("honeycomb")
    a.cmd("setblock 26 100 35 beehive[honey_level=5]", wait=0.04)
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(26, 100, 35, face=1); a.pump(0.25)
    bh_bot = a.block_is(26, 100, 35, "beehive[honey_level=0]") and a.clear_count("honey_bottle") == 1
    s3["beehive_shears_and_bottle_harvest"] = (bh_sh and hc_cnt >= 3 and bh_bot)

    # 3e. Flower Pot: insert poppy -> potted_poppy, empty hand -> retrieves poppy & restores flower_pot!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 32 100 35 flower_pot", wait=0.04)
    a.cmd("tp DiffA 32.5 100.0 33.5", wait=0.05)
    a.send_move_pos(32.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with poppy 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(32, 100, 35, face=1); a.pump(0.2)
    fp_in = a.block_is(32, 100, 35, "potted_poppy") and a.clear_count("poppy") == 0
    a.use_block(32, 100, 35, face=1); a.pump(0.2)
    fp_out = a.block_is(32, 100, 35, "flower_pot") and a.clear_count("poppy") == 1
    s3["flower_pot_insert_and_retrieve"] = (fp_in and fp_out)

    # 3f. Cake eating increments bites 0 -> 1 and restores hunger!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 38 100 35 cake[bites=0]", wait=0.04)
    a.cmd("tp DiffA 38.5 100.0 33.5", wait=0.05)
    a.send_move_pos(38.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("effect give DiffA hunger 4 127 true", wait=0.04)
    a.pump(2.4)
    a.cmd("effect clear DiffA", wait=0.04)
    food0 = a.player_data("foodLevel")
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(38, 100, 35, face=1); a.pump(0.25)
    food1 = a.player_data("foodLevel")
    s3["cake_eat_increments_bites_and_food"] = (
        a.block_is(38, 100, 35, "cake[bites=1]") and food1 > food0
    )

    # 3g. /clone copies a 2x2 structure accurately!
    a.cmd("setblock 44 100 35 gold_block", wait=0.03)
    a.cmd("setblock 45 100 35 diamond_block", wait=0.03)
    a.cmd("setblock 44 101 35 emerald_block", wait=0.03)
    a.cmd("clone 44 100 35 45 101 35 44 100 40", wait=0.08)
    s3["clone_command_copies_structure"] = (
        a.block_is(44, 100, 40, "gold_block")
        and a.block_is(45, 100, 40, "diamond_block")
        and a.block_is(44, 101, 40, "emerald_block")
    )

    # 3h. /gamerule fall_damage false prevents 10-block fall damage!
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("gamerule fall_damage false", wait=0.04)
    a.cmd("tp DiffA 50.5 110.0 35.5", wait=0.05)
    a.send_move_pos(50.5, 110.0, 35.5, False); a.send_client_tick_end(); a.pump(0.08)
    hp_gf0 = a.health
    for fy in (107.0, 104.0, 101.5):
        a.send_move_pos(50.5, fy, 35.5, False); a.send_client_tick_end(); a.pump(0.05)
    a.send_move_pos(50.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.3)
    s3["gamerule_fall_damage_false"] = (a.health == hp_gf0)
    a.cmd("gamerule fall_damage true", wait=0.03)

    # 3i. /gamerule fire_damage false prevents lava damage!
    a.cmd("gamerule fire_damage false", wait=0.04)
    a.cmd("setblock 54 100 35 lava", wait=0.04)
    a.cmd("tp DiffA 54.5 100.0 35.5", wait=0.05)
    hp_gfr0 = a.health
    a.send_move_pos(54.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.8)
    s3["gamerule_fire_damage_false"] = (a.health == hp_gfr0)
    a.cmd("tp DiffA 54.5 100.0 33.0", wait=0.04)
    a.send_move_pos(54.5, 100.0, 33.0, True); a.send_client_tick_end()
    a.cmd("setblock 54 100 35 air", wait=0.03)
    a.cmd("setblock 54 100 33 water", wait=0.03); a.pump(0.15); a.cmd("setblock 54 100 33 air", wait=0.03)
    a.cmd("gamerule fire_damage true", wait=0.03)

    # 3j. Shield blocks Creeper explosion damage (strictly less than bare)!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.03)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("tp DiffA 10.5 100.0 50.5", wait=0.05)
    a.send_move_pos_rot(10.5, 100.0, 50.5, 0.0, 0.0, True); a.send_client_tick_end(); a.pump(0.08)
    hp_cb0 = a.health
    a.cmd("summon creeper 10.5 100.0 52.0 {ignited:1b,Fuse:6}", wait=0.05)
    a.pump(0.6)
    dmg_cb_bare = hp_cb0 - a.health
    # Heal, hold shield facing South (+z = yaw 0.0), raise shield, explode Creeper at +1.5z!
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.08)
    a.cmd("fill 8 99 48 14 99 55 stone", wait=0.03)
    a.cmd("tp DiffA 10.5 100.0 50.5", wait=0.05)
    a.send_move_pos_rot(10.5, 100.0, 50.5, 0.0, 0.0, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA weapon.offhand with shield 1", wait=0.04)
    a.send_use_item(1, yaw=0.0, pitch=0.0); a.send_client_tick_end(); a.pump(0.35)
    hp_cb1 = a.health
    a.cmd("summon creeper 10.5 100.0 52.0 {ignited:1b,Fuse:6}", wait=0.05)
    a.pump(0.6)
    dmg_cb_sh = hp_cb1 - a.health
    print(f"  [{label}] creeper blast: bare={dmg_cb_bare:.1f} vs shield={dmg_cb_sh:.1f}")
    s3["shield_blocks_creeper_explosion"] = (dmg_cb_bare >= 6.0 and dmg_cb_sh < dmg_cb_bare - 4.0)

    res["3_carts_blocks_clone_rules"] = s3
    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 12...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 12 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 12 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            try: p.terminate(); p.wait(timeout=5)
            except Exception:
                try: p.kill()
                except Exception: pass
        v_log.close(); c_log.close()

    total = 0; diffs = 0; false_false = 0
    print("\n=== DIFFERENTIAL MATRIX 12 REPORT (Vanilla 26.4.1 vs Crimson) ===")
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
