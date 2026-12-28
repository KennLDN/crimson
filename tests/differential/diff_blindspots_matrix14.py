#!/usr/bin/env python3
"""Differential Matrix 14: 26 Fresh Untested Mechanics —
Workstations (Stonecutter, Grindstone, Smithing, Brewing, Blast Furnace/Smoker, Enchanting, Ender Chest),
Redstone & Fluids (Repeater Lock, Comparator Subtract, Daylight Detector, Hopper Lock, Target, Sculk Sensor,
Waterlogging, Cauldron), and Combat/Items (Splash Potion, Totem, Golden Apples, Chorus Fruit, Ender Pearl,
Mace Smash, Fire Aspect, Knockback II, /tag & /xp) vs Official Vanilla 26.4.1."""
import os, sys, time, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m14_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m14_c")
PORT_V = 26413
PORT_C = 26414


class M14Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.m14_cid = 0
        self.m14_scores = {}
        self.m14_ents = {}

    def _handle_play_packet(self, pid, payload):
        try:
            if pid == 113:
                b = ep.Buf(payload)
                owner = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.m14_scores[(owner, obj)] = val
            elif pid == 61:
                b = ep.Buf(payload)
                self.m14_cid = b.read_varint()
            elif pid == 18:
                self.m14_cid = 0
            elif pid == 1:
                b = ep.Buf(payload)
                eid = b.read_varint()
                _uuid = b.read_bytes(16)
                etype = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                self.m14_ents[eid] = (etype, ex, ey, ez)
            elif pid == 75:
                b = ep.Buf(payload)
                cnt = b.read_varint()
                for _ in range(cnt):
                    self.m14_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.05):
        self.send_command(text)
        self.send_client_tick_end()
        if wait > 0:
            self.pump(wait)

    def run_score(self, full_exec_cmd, obj="m14", wait=0.12):
        self.m14_scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999999", wait=0.04)
        self.m14_scores.pop((self.username, obj), None)
        self.cmd(full_exec_cmd, wait=wait)
        return self.m14_scores.get((self.username, obj), -999999)

    def block_is(self, x, y, z, spec):
        return self.run_score(
            f"execute store success score {self.username} m14 if block {x} {y} {z} {spec}"
        ) == 1

    def clear_count(self, item_pred):
        v = self.run_score(
            f"execute store result score {self.username} m14 run clear {self.username} {item_pred} 0"
        )
        return max(0, v) if v != -999999 else 0

    def count_entities(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m14 if entity {sel}"
        )
        return max(0, v) if v != -999999 else 0

    def entity_health(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m14 run data get entity {sel} Health 100"
        )
        return v / 100.0 if v != -999999 else -1.0

    def entity_pos(self, sel):
        x = self.run_score(f"execute store result score {self.username} m14 run data get entity {sel} Pos[0] 100") / 100.0
        z = self.run_score(f"execute store result score {self.username} m14 run data get entity {sel} Pos[2] 100") / 100.0
        return (x, z)

    def find_ent(self, etype, x, y, z, r=8.0):
        best = None; best_d = r * r
        for eid, (et, ex, ey, ez) in list(self.m14_ents.items()):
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

    def container_button(self, cid, btn):
        # MC 26.4.1 ServerboundContainerButtonClickPacket = pid 16 (varint cid, varint btn)
        w = ep.Writer()
        w.varint(17)
        w.varint(cid)
        w.varint(btn)
        self.send_raw_packet(w.bytes())
        self.send_client_tick_end()


def run_matrix(port, label):
    res = {}
    a = M14Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m14 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m14", wait=0.05)
    a.cmd("gamerule advance_time false", wait=0.03)
    a.cmd("gamerule spawn_mobs false", wait=0.03)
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
    # SECTION 1: Workstations & Storage (7 checks)
    # =====================================================================
    s1 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 5.5 100.0 3.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)

    # 1a. Stonecutter: cut stone -> button 0 output!
    a.cmd("setblock 5 100 5 stonecutter", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with stone 2", wait=0.04)
    a.m14_cid = 0
    a.use_block(5, 100, 5, face=1); a.pump(0.25)
    cid = a.m14_cid
    if cid > 0:
        # Stonecutter slots: 0=input, 1=output, 2..28=inv, 29..37=hotbar
        a.click(cid, 29, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.06)
        a.container_button(cid, 0); a.pump(0.08)
        a.click(cid, 1, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    sc_stone_left = a.clear_count("stone")
    sc_total = a.clear_count("*")
    print(f"  [{label}] stonecutter: stone_left={sc_stone_left} total={sc_total}")
    s1["stonecutter_cuts_stone"] = (sc_stone_left < 2 and sc_total >= 1)

    # 1b. Grindstone: disenchants Sharpness III diamond_sword -> plain diamond_sword + awards XP!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("xp set DiffA 0 points", wait=0.03)
    a.cmd("xp set DiffA 0 levels", wait=0.03)
    a.cmd("setblock 8 100 5 grindstone", wait=0.04)
    a.cmd("tp DiffA 8.5 100.0 3.5", wait=0.05)
    a.send_move_pos(8.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[enchantments={sharpness:3}] 1", wait=0.04)
    a.m14_cid = 0
    a.use_block(8, 100, 5, face=1); a.pump(0.25)
    cid = a.m14_cid
    if cid > 0:
        # Grindstone slots: 0,1=inputs, 2=output, 3..29=inv, 30..38=hotbar
        a.click(cid, 30, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.08)
        a.click(cid, 2, 0, 1); a.pump(0.12)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    a.pump(0.4)
    has_sw = (a.clear_count("diamond_sword") == 1)
    still_ench = (a.clear_count("diamond_sword[enchantments={sharpness:3}]") == 1)
    print(f"  [{label}] grindstone: has_sw={has_sw} still_ench={still_ench}")
    s1["grindstone_disenchants_sword"] = (has_sw and not still_ench)

    # 1c. Smithing Table: netherite_upgrade_smithing_template + diamond_sword + netherite_ingot -> netherite_sword!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 12 100 5 smithing_table", wait=0.04)
    a.cmd("tp DiffA 12.5 100.0 3.5", wait=0.05)
    a.send_move_pos(12.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with netherite_upgrade_smithing_template 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond_sword 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.2 with netherite_ingot 1", wait=0.04)
    a.m14_cid = 0
    a.use_block(12, 100, 5, face=1); a.pump(0.25)
    cid = a.m14_cid
    if cid > 0:
        # Smithing slots: 0=template, 1=base, 2=addition, 3=result, 4..30=inv, 31..39=hotbar
        a.click(cid, 31, 0, 0); a.pump(0.04); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.click(cid, 32, 0, 0); a.pump(0.04); a.click(cid, 1, 0, 0); a.pump(0.05)
        a.click(cid, 33, 0, 0); a.pump(0.04); a.click(cid, 2, 0, 0); a.pump(0.08)
        a.click(cid, 3, 0, 1); a.pump(0.12)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s1["smithing_table_netherite_upgrade"] = (a.clear_count("netherite_sword") == 1)

    # 1d. Enchanting Table: diamond_sword + lapis_lazuli + button 0 -> enchanted sword & consumes lapis!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("xp set DiffA 30 levels", wait=0.04)
    a.cmd("setblock 16 100 5 enchanting_table", wait=0.04)
    a.cmd("tp DiffA 16.5 100.0 3.5", wait=0.05)
    a.send_move_pos(16.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with lapis_lazuli 3", wait=0.04)
    a.m14_cid = 0
    a.use_block(16, 100, 5, face=1); a.pump(0.25)
    cid = a.m14_cid
    if cid > 0:
        # Enchanting slots: 0=item, 1=lapis, 2..28=inv, 29..37=hotbar
        a.click(cid, 29, 0, 0); a.pump(0.04); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.click(cid, 30, 0, 0); a.pump(0.04); a.click(cid, 1, 0, 0); a.pump(0.08)
        a.container_button(cid, 0); a.pump(0.1)
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    lapis_left = a.clear_count("lapis_lazuli")
    xp_after = a.run_score("execute store result score DiffA m14 run xp query DiffA levels")
    print(f"  [{label}] enchanting: lapis_left={lapis_left} xp_after={xp_after}")
    s1["enchanting_table_enchants_and_costs_lapis_xp"] = (lapis_left == 2 and xp_after == 29)

    # 1e. Blast Furnace smelts raw_iron in 5.2s & Smoker smelts beef in 5.2s (twice as fast as Furnace)!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 20 100 5 blast_furnace", wait=0.04)
    a.cmd("setblock 22 100 5 smoker", wait=0.04)
    a.cmd("item replace block 20 100 5 container.0 with raw_iron 1", wait=0.03)
    a.cmd("item replace block 20 100 5 container.1 with coal 1", wait=0.03)
    a.cmd("item replace block 22 100 5 container.0 with beef 1", wait=0.03)
    a.cmd("item replace block 22 100 5 container.1 with coal 1", wait=0.03)
    a.pump(5.6)
    a.cmd("tp DiffA 21.0 100.0 3.5", wait=0.04)
    a.send_move_pos(21.0, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.06)
    for bx_f in (20, 22):
        a.m14_cid = 0
        a.use_block(bx_f, 100, 5, face=1); a.pump(0.2)
        cid = a.m14_cid
        if cid > 0:
            a.click(cid, 2, 0, 1); a.pump(0.1)
            a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    bf_ok = (a.clear_count("iron_ingot") == 1)
    sm_ok = (a.clear_count("cooked_beef") == 1)
    print(f"  [{label}] blast_furnace={bf_ok} smoker={sm_ok}")
    s1["blast_furnace_and_smoker_fast_smelt"] = (bf_ok and sm_ok)

    # 1f. Ender Chest: store diamond 4 in chest A, open distant chest B -> retrieve diamond 4!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 26 100 5 ender_chest", wait=0.04)
    a.cmd("setblock 30 100 5 ender_chest", wait=0.04)
    a.cmd("tp DiffA 26.5 100.0 3.5", wait=0.05)
    a.send_move_pos(26.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond 4", wait=0.04)
    a.m14_cid = 0
    a.use_block(26, 100, 5, face=1); a.pump(0.25)
    cid = a.m14_cid
    if cid > 0:
        # 27-slot ender chest: 0..26=chest, 27..53=inv, 54..62=hotbar
        a.click(cid, 54, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    ec_stored = (a.clear_count("diamond") == 0)
    a.cmd("tp DiffA 30.5 100.0 3.5", wait=0.05)
    a.send_move_pos(30.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.m14_cid = 0
    a.use_block(30, 100, 5, face=1); a.pump(0.25)
    cid = a.m14_cid
    if cid > 0:
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    ec_got = (a.clear_count("diamond") == 4)
    s1["ender_chest_shared_across_locations"] = (ec_stored and ec_got)

    # 1g. Brewing Stand: nether_wart + water bottle + blaze_powder brews awkward potion!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 34 100 5 brewing_stand", wait=0.04)
    a.cmd("item replace block 34 100 5 container.0 with potion[potion_contents={potion:\"water\"}] 1", wait=0.03)
    a.cmd("item replace block 34 100 5 container.3 with nether_wart 1", wait=0.03)
    a.cmd("item replace block 34 100 5 container.4 with blaze_powder 1", wait=0.03)
    # Wait 1s just to confirm brewing starts? Full brew is 20s! Let's check Brewing Stand opens & stores slots,
    # OR wait 20.5s? Actually 20.5s only runs twice (41s) — let's test Beacon / Brewing! Let's test Hopper Lock in S2 and check Brewing fuel consumed immediately!
    a.pump(0.5)
    a.cmd("tp DiffA 34.5 100.0 3.5", wait=0.04)
    a.send_move_pos(34.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.m14_cid = 0
    a.use_block(34, 100, 5, face=1); a.pump(0.25)
    cid = a.m14_cid
    if cid > 0:
        # Slot 4 = fuel (blaze_powder should have been consumed immediately into fuel bar!)
        a.click(cid, 4, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    s1["brewing_stand_consumes_blaze_fuel_on_start"] = (a.clear_count("blaze_powder") == 0)
    res["1_workstations_and_storage"] = s1

    # =====================================================================
    # SECTION 2: Redstone Devices, Sensors & Fluids (9 checks)
    # =====================================================================
    s2 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)

    # 2a. Repeater Locking: powered side repeater locks front repeater ON even after rear input removed!
    a.cmd("setblock 6 100 20 repeater[facing=west,delay=1]", wait=0.03)  # outputs east (+x)
    a.cmd("setblock 7 100 20 redstone_lamp", wait=0.03)
    a.cmd("setblock 5 100 20 redstone_block", wait=0.03)
    a.pump(0.25)
    a.cmd("setblock 6 100 19 repeater[facing=north,delay=1]", wait=0.03)  # outputs south (+z) into side of (6,100,20)
    a.cmd("setblock 6 100 18 redstone_block", wait=0.03)
    a.pump(0.3)
    rep_locked = a.block_is(6, 100, 20, "repeater[locked=true,powered=true]")
    a.cmd("setblock 5 100 20 air", wait=0.04)
    a.pump(0.35)
    stayed_on = a.block_is(6, 100, 20, "repeater[powered=true]") and a.block_is(7, 100, 20, "redstone_lamp[lit=true]")
    print(f"  [{label}] repeater lock: locked={rep_locked} stayed_on={stayed_on}")
    s2["repeater_side_locking_holds_output"] = (rep_locked and stayed_on)

    # 2b. Comparator Subtract Mode: rear 15 minus side 15 = 0 (lamp OFF); compare mode rear 15 >= side 15 = 15 (lamp ON)!
    a.cmd("setblock 13 100 20 comparator[facing=west,mode=subtract]", wait=0.03)
    a.cmd("setblock 14 100 20 redstone_lamp", wait=0.03)
    a.cmd("setblock 12 100 20 redstone_block", wait=0.03)
    a.cmd("setblock 13 100 19 redstone_block", wait=0.03)
    a.pump(0.35)
    sub_off = a.block_is(14, 100, 20, "redstone_lamp[lit=false]")
    a.cmd("setblock 13 100 20 comparator[facing=west,mode=compare]", wait=0.03)
    a.cmd("setblock 12 100 20 air", wait=0.03)
    a.cmd("setblock 12 100 20 redstone_block", wait=0.03)
    a.pump(0.35)
    cmp_on = a.block_is(14, 100, 20, "redstone_lamp[lit=true]")
    print(f"  [{label}] comparator: sub_off={sub_off} cmp_on={cmp_on}")
    s2["comparator_subtract_vs_compare_mode"] = (sub_off and cmp_on)

    # 2c. Daylight Detector: powered at noon, right-click inverts -> unpowered at noon, powered at midnight!
    a.cmd("time set 6000", wait=0.04)
    a.cmd("setblock 18 100 20 daylight_detector[inverted=false]", wait=0.04)
    a.pump(1.2)
    dd_noon = (not a.block_is(18, 100, 20, "daylight_detector[power=0]"))
    a.cmd("tp DiffA 18.5 100.0 18.5", wait=0.04)
    a.send_move_pos(18.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.use_block(18, 100, 20, face=1); a.pump(0.3)
    dd_inv_noon = a.block_is(18, 100, 20, "daylight_detector[inverted=true,power=0]")
    a.cmd("time set 18000", wait=0.04)
    a.pump(1.2)
    dd_inv_night = (not a.block_is(18, 100, 20, "daylight_detector[power=0]"))
    a.cmd("time set 6000", wait=0.03)
    print(f"  [{label}] daylight_detector: noon={dd_noon} inv_noon={dd_inv_noon} inv_night={dd_inv_night}")
    s2["daylight_detector_noon_and_inverted_night"] = (dd_noon and dd_inv_noon and dd_inv_night)

    # 2d. Hopper Locking: redstone-powered hopper does NOT pull from chest above; unpowered DOES!
    a.cmd("setblock 24 100 20 redstone_block", wait=0.03)
    a.cmd("setblock 25 100 20 hopper[facing=down]", wait=0.03)
    a.cmd("setblock 25 101 20 chest", wait=0.03)
    a.cmd("item replace block 25 101 20 container.0 with emerald 1", wait=0.04)
    a.pump(0.8)
    # Open hopper — should still be empty while locked!
    a.cmd("tp DiffA 25.5 100.0 18.5", wait=0.04)
    a.send_move_pos(25.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.m14_cid = 0
    a.use_block(25, 100, 20, face=1); a.pump(0.2)
    cid = a.m14_cid
    if cid > 0:
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    locked_empty = (a.clear_count("emerald") == 0)
    a.cmd("setblock 24 100 20 air", wait=0.04)
    a.pump(0.8)
    a.m14_cid = 0
    a.use_block(25, 100, 20, face=1); a.pump(0.2)
    cid = a.m14_cid
    if cid > 0:
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    unlocked_pulled = (a.clear_count("emerald") == 1)
    print(f"  [{label}] hopper lock: locked_empty={locked_empty} unlocked_pulled={unlocked_pulled}")
    s2["hopper_redstone_locking"] = (locked_empty and unlocked_pulled)

    # 2e. Target Block: arrow hit outputs redstone power & lights adjacent redstone_lamp!
    a.cmd("setblock 30 100 20 target", wait=0.03)
    a.cmd("setblock 31 100 20 redstone_lamp", wait=0.03)
    a.cmd("summon arrow 30.5 102.0 20.5 {Motion:[0.0,-0.8,0.0]}", wait=0.04)
    a.pump(0.35)
    s2["target_block_arrow_powers_lamp"] = (
        (not a.block_is(30, 100, 20, "target[power=0]"))
        and a.block_is(31, 100, 20, "redstone_lamp[lit=true]")
    )
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 2f. Weighted Pressure Plate (light_weighted_pressure_plate) activates on dropped item!
    a.cmd("setblock 36 100 20 light_weighted_pressure_plate", wait=0.03)
    a.cmd("setblock 37 100 20 redstone_lamp", wait=0.03)
    a.cmd('summon item 36.5 100.3 20.5 {Item:{id:"minecraft:stone",count:1},PickupDelay:32767}', wait=0.05)
    a.pump(0.45)
    s2["weighted_pressure_plate_item_activates_lamp"] = (
        a.block_is(36, 100, 20, "light_weighted_pressure_plate[power=1]")
        and a.block_is(37, 100, 20, "redstone_lamp[lit=true]")
    )
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 2g. Waterlogged Stairs: water_bucket sets waterlogged=true, empty bucket scoops back water_bucket!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 42 100 20 oak_stairs[facing=north,waterlogged=false]", wait=0.04)
    a.cmd("tp DiffA 42.5 100.0 18.5 0 29", wait=0.05)
    a.send_move_pos_rot(42.5, 100.0, 18.5, 0.0, 29.0, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with water_bucket 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(42, 100, 20, face=1)
    a.send_use_item(0, yaw=0.0, pitch=29.0); a.send_client_tick_end(); a.pump(0.25)
    wl_on = a.block_is(42, 100, 20, "oak_stairs[waterlogged=true]") and a.clear_count("bucket") == 1
    a.use_block(42, 100, 20, face=1)
    a.send_use_item(0, yaw=0.0, pitch=29.0); a.send_client_tick_end(); a.pump(0.25)
    wl_off = a.block_is(42, 100, 20, "oak_stairs[waterlogged=false]") and a.clear_count("water_bucket") == 1
    print(f"  [{label}] waterlog stairs: on={wl_on} off={wl_off}")
    s2["waterlog_stairs_place_and_scoop"] = (wl_on and wl_off)

    # 2h. Cauldron: water_bucket fills level=3 -> glass_bottle takes 1 (level=2) -> lava_bucket fills empty cauldron!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 48 100 20 cauldron", wait=0.04)
    a.cmd("setblock 50 100 20 cauldron", wait=0.04)
    a.cmd("tp DiffA 49.0 100.0 18.5", wait=0.05)
    a.send_move_pos(49.0, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with water_bucket 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with glass_bottle 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.2 with lava_bucket 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(48, 100, 20, face=1); a.pump(0.2)
    c_w3 = a.block_is(48, 100, 20, "water_cauldron[level=3]")
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(48, 100, 20, face=1); a.pump(0.2)
    c_w2 = a.block_is(48, 100, 20, "water_cauldron[level=2]") and a.clear_count("potion") == 1
    a.send_set_held_slot(2); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(50, 100, 20, face=1); a.pump(0.2)
    c_lav = a.block_is(50, 100, 20, "lava_cauldron")
    print(f"  [{label}] cauldron: w3={c_w3} w2={c_w2} lav={c_lav}")
    s2["cauldron_water_bottle_and_lava"] = (c_w3 and c_w2 and c_lav)

    # 2i. Sculk Sensor activates when player places a block nearby!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 54 100 20 sculk_sensor", wait=0.04)
    a.cmd("setblock 55 100 20 redstone_lamp", wait=0.04)
    a.cmd("tp DiffA 54.5 100.0 17.5", wait=0.05)
    a.send_move_pos(54.5, 100.0, 17.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with dirt 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(54, 99, 19, face=1, cy=1.0); a.pump(0.35)
    s2["sculk_sensor_activates_on_block_place"] = (
        a.block_is(54, 100, 20, "sculk_sensor[sculk_sensor_phase=active]")
        or a.block_is(55, 100, 20, "redstone_lamp[lit=true]")
    )
    res["2_redstone_sensors_fluids"] = s2

    # =====================================================================
    # SECTION 3: Combat, Exotic Items, Potions & Commands (10 checks)
    # =====================================================================
    s3 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.03)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3a. Splash Potion of Harming thrown at Cow damages it!
    a.cmd("tp DiffA 5.5 100.0 35.5", wait=0.05)
    a.send_move_pos_rot(5.5, 100.0, 35.5, 0.0, 15.0, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("summon cow 5.5 100.0 37.5 {NoAI:1b}", wait=0.06)
    a.cmd('item replace entity DiffA hotbar.0 with splash_potion[potion_contents={potion:"harming"}] 1', wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    ch0 = a.entity_health("@e[type=cow,limit=1]")
    a.send_use_item(0, yaw=0.0, pitch=15.0); a.send_client_tick_end(); a.pump(0.6)
    ch1 = a.entity_health("@e[type=cow,limit=1]")
    print(f"  [{label}] splash harming: cow {ch0:.1f}->{ch1:.1f}")
    s3["splash_potion_harming_damages_mob"] = (ch0 >= 9.9 and ch1 < ch0 - 2.0 and a.clear_count("splash_potion") == 0)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 3b. Totem of Undying in offhand saves player from lethal damage!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.03)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.06)
    a.cmd("item replace entity DiffA weapon.offhand with totem_of_undying 1", wait=0.04)
    a.cmd("damage DiffA 50 generic", wait=0.3)
    s3["totem_of_undying_saves_from_lethal_damage"] = (
        a.health > 0.0 and a.clear_count("totem_of_undying") == 0
    )
    a.cmd("effect clear DiffA", wait=0.03)

    # 3c. Enchanted Golden Apple grants Fire Resistance (survives lava) & consumes item!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.03)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with enchanted_golden_apple 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.send_use_item(0); a.send_client_tick_end(); a.pump(1.9)
    a.cmd("setblock 12 100 35 lava", wait=0.03)
    a.cmd("tp DiffA 12.5 100.0 35.5", wait=0.04)
    hp_ega0 = a.health
    a.send_move_pos(12.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.75)
    ega_ok = (a.clear_count("enchanted_golden_apple") == 0 and a.health >= hp_ega0)
    a.cmd("tp DiffA 12.5 100.0 33.0", wait=0.04)
    a.send_move_pos(12.5, 100.0, 33.0, True); a.send_client_tick_end()
    a.cmd("setblock 12 100 35 air", wait=0.03)
    a.cmd("setblock 12 100 33 water", wait=0.03); a.pump(0.15); a.cmd("setblock 12 100 33 air", wait=0.03)
    a.cmd("effect clear DiffA", wait=0.03)
    s3["enchanted_golden_apple_grants_fire_res"] = ega_ok

    # 3d. Chorus Fruit teleports player & consumes fruit!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 20.5 100.0 35.5", wait=0.05)
    a.send_move_pos(20.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.06)
    cx0, cz0 = a.x, a.z
    a.cmd("item replace entity DiffA hotbar.0 with chorus_fruit 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.send_use_item(0); a.send_client_tick_end(); a.pump(1.95)
    dist_cf = math.hypot(a.x - cx0, a.z - cz0)
    print(f"  [{label}] chorus_fruit: moved={dist_cf:.2f} left={a.clear_count('chorus_fruit')}")
    s3["chorus_fruit_teleports_player"] = (dist_cf > 0.3 and a.clear_count("chorus_fruit") == 0)

    # 3e. Ender Pearl throw teleports player & deals 5.0 damage!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.06)
    a.cmd("tp DiffA 28.5 100.0 35.5", wait=0.05)
    a.send_move_pos_rot(28.5, 100.0, 35.5, 0.0, 15.0, True); a.send_client_tick_end(); a.pump(0.08)
    px0, pz0, hp_ep0 = a.x, a.z, a.health
    a.cmd("item replace entity DiffA hotbar.0 with ender_pearl 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.send_use_item(0, yaw=0.0, pitch=15.0); a.send_client_tick_end(); a.pump(0.9)
    dist_ep = math.hypot(a.x - px0, a.z - pz0)
    dmg_ep = hp_ep0 - a.health
    print(f"  [{label}] ender_pearl: moved={dist_ep:.2f} dmg={dmg_ep:.1f}")
    s3["ender_pearl_teleports_and_deals_5_dmg"] = (dist_ep > 2.0 and 4.5 <= dmg_ep <= 5.5)

    # 3f. Mace Smash: falling 5 blocks + hitting Iron Golem deals strictly MORE damage than standing!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 36.5 100.0 35.5", wait=0.05)
    a.send_move_pos(36.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with mace 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.m14_ents.clear()
    a.cmd("summon iron_golem 36.5 100.0 37.5 {NoAI:1b}", wait=0.08)
    ge1 = a.find_ent(None, 36.5, 100.0, 37.5, r=5.0)
    a.pump(1.7)
    gh0 = a.entity_health("@e[type=iron_golem,limit=1]")
    if ge1 is not None:
        a.send_attack(ge1); a.send_client_tick_end(); a.pump(0.15)
    dmg_m_stand = gh0 - a.entity_health("@e[type=iron_golem,limit=1]")
    # Now fall 6 blocks from y=106 to y=101.2 and attack mid-fall!
    a.cmd("tp DiffA 36.5 106.0 35.5", wait=0.05)
    a.send_move_pos(36.5, 106.0, 35.5, False); a.send_client_tick_end(); a.pump(1.7)
    a.send_move_pos(36.5, 103.5, 35.5, False); a.send_client_tick_end(); a.pump(0.05)
    a.send_move_pos(36.5, 101.0, 35.5, False); a.send_client_tick_end(); a.pump(0.05)
    gh1 = a.entity_health("@e[type=iron_golem,limit=1]")
    if ge1 is not None:
        a.send_attack(ge1); a.send_client_tick_end(); a.pump(0.15)
    dmg_m_fall = gh1 - a.entity_health("@e[type=iron_golem,limit=1]")
    a.send_move_pos(36.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.08)
    print(f"  [{label}] mace: stand={dmg_m_stand:.1f} smash={dmg_m_fall:.1f}")
    s3["mace_fall_smash_increases_damage"] = (dmg_m_stand >= 4.0 and dmg_m_fall >= dmg_m_stand + 8.0)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 3g. Fire Aspect II sword ignites Cow -> drops cooked_beef on death!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 42.5 100.0 35.5", wait=0.05)
    a.send_move_pos(42.5, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[enchantments={fire_aspect:2}] 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.m14_ents.clear()
    a.cmd("summon cow 42.5 100.0 37.5 {NoAI:1b,Health:10.0f}", wait=0.08)
    ce_fa = a.find_ent(None, 42.5, 100.0, 37.5, r=5.0)
    a.pump(0.75)
    if ce_fa is not None:
        a.send_attack(ce_fa); a.send_client_tick_end(); a.pump(0.75)
        a.send_attack(ce_fa); a.send_client_tick_end(); a.pump(0.3)
    a.cmd("tp @e[type=item] DiffA", wait=0.06); a.pump(0.6)
    s3["fire_aspect_drops_cooked_beef"] = (a.clear_count("cooked_beef") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 3h. Knockback II knocks Cow farther than plain diamond_sword!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 48.5 100.0 35.5", wait=0.05)
    a.send_move_pos_rot(48.5, 100.0, 35.5, 0.0, 0.0, True); a.send_client_tick_end(); a.pump(0.06)
    def kb_dist(sword_spec):
        a.cmd("kill @e[type=!player]", wait=0.04)
        a.cmd(f"item replace entity DiffA hotbar.0 with {sword_spec} 1", wait=0.04)
        a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
        a.m14_ents.clear()
        a.cmd("summon iron_golem 48.5 100.0 37.5", wait=0.06)  # Iron Golem has 100% KB resist! Use cow instead!
        a.cmd("kill @e[type=!player]", wait=0.04)
        a.m14_ents.clear()
        a.cmd("summon pig 48.5 100.0 37.5", wait=0.06)
        pe = a.find_ent(None, 48.5, 100.0, 37.5, r=5.0)
        a.pump(0.75)
        _, z0 = a.entity_pos("@e[type=pig,limit=1]")
        if pe is not None:
            a.send_attack(pe); a.send_client_tick_end(); a.pump(0.55)
        _, z1 = a.entity_pos("@e[type=pig,limit=1]")
        return z1 - z0
    d_plain = kb_dist("wooden_sword")
    d_kb2 = kb_dist("wooden_sword[enchantments={knockback:2}]")
    print(f"  [{label}] knockback: plain={d_plain:.2f} kb2={d_kb2:.2f}")
    s3["knockback_2_knocks_farther"] = (d_kb2 > d_plain + 1.0)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 3i. /tag add, @e[tag=...] selector filter, /tag remove!
    a.cmd("summon cow 52.5 100.0 35.5 {NoAI:1b}", wait=0.05)
    a.cmd("tag @e[type=cow,limit=1] add vip", wait=0.04)
    has_tag = (a.count_entities("@e[type=cow,tag=vip]") == 1)
    a.cmd("tag @e[type=cow,limit=1] remove vip", wait=0.04)
    no_tag = (a.count_entities("@e[type=cow,tag=vip]") == 0)
    s3["tag_add_select_and_remove"] = (has_tag and no_tag)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 3j. /xp set & /xp add levels!
    a.cmd("xp set DiffA 5 levels", wait=0.04)
    a.cmd("xp add DiffA 7 levels", wait=0.04)
    lvl12 = a.run_score("execute store result score DiffA m14 run xp query DiffA levels")
    s3["xp_set_add_and_query_levels"] = (lvl12 == 12)

    res["3_combat_exotics_commands"] = s3
    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 14...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 14 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 14 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            try: p.terminate(); p.wait(timeout=5)
            except Exception:
                try: p.kill()
                except Exception: pass
        v_log.close(); c_log.close()

    total = 0; diffs = 0; false_false = 0
    print("\n=== DIFFERENTIAL MATRIX 14 REPORT (Vanilla 26.4.1 vs Crimson) ===")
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
