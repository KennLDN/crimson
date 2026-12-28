#!/usr/bin/env python3
"""Differential Matrix 10: Untested Workstations, Deep Redstone, Nether & Survival Edge Cases
vs Official Vanilla 26.4.1.
29 checks across:
  1. Workstations & storage: Anvil 40-level cap (Survival blocked vs Creative allowed),
     Smithing Table Netherite upgrade preserving enchantments, Stonecutter, Enchanting Table,
     Lectern book placement + comparator signal, Shulker Box break/place content preservation,
     Ender Chest per-player isolation & cross-chest sharing, Brewing Stand awkward potion,
     Crafter redstone auto-craft.
  2. Deep Redstone: Repeater locking, Comparator subtract mode exact math, Target Block arrow
     pulse, Slime Block piston drag, Slime + Honey non-sticking, Daylight Detector noon/midnight/
     inverted, Note Block pitch increment, Hopper redstone locking.
  3. World, Entities & Survival: Concrete Powder + Water hardening, TNT chain ignition,
     Iron Golem attacking Zombie, Wolf taming + sit + assist, Minecart powered vs unpowered rail,
     Name Tag renaming mob, Chorus Fruit teleport, Totem of Undying lethal save,
     Wet Sponge drying in Nether, Nether Lava 5+ block spread, Snow Golem melting in Nether.
"""
import os, sys, time, math, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m10_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m10_c")
PORT_V = 26401
PORT_C = 26402


class M10Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.m10_cid = 0
        self.m10_scores = {}
        self.m10_ents = {}  # eid -> (etype, x, y, z)

    def _handle_play_packet(self, pid, payload):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(payload)
                owner = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.m10_scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                b = ep.Buf(payload)
                self.m10_cid = b.read_varint()
            elif pid == 18:  # CONTAINER_CLOSE
                self.m10_cid = 0
            elif pid == 1:  # ADD_ENTITY
                b = ep.Buf(payload)
                eid = b.read_varint()
                _uuid = b.read_bytes(16)
                etype = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                self.m10_ents[eid] = (etype, ex, ey, ez)
            elif pid == 75:  # REMOVE_ENTITIES
                b = ep.Buf(payload)
                cnt = b.read_varint()
                for _ in range(cnt):
                    self.m10_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.05):
        self.send_command(text)
        self.send_client_tick_end()
        if wait > 0:
            self.pump(wait)

    def run_score(self, full_exec_cmd, obj="m10", wait=0.12):
        self.m10_scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999999", wait=0.04)
        self.m10_scores.pop((self.username, obj), None)
        self.cmd(full_exec_cmd, wait=wait)
        return self.m10_scores.get((self.username, obj), -999999)

    def block_is(self, x, y, z, spec):
        return self.run_score(
            f"execute store success score {self.username} m10 if block {x} {y} {z} {spec}"
        ) == 1

    def block_is_nether(self, x, y, z, spec):
        return self.run_score(
            f"execute store success score {self.username} m10 in minecraft:the_nether if block {x} {y} {z} {spec}"
        ) == 1

    def clear_count(self, item_pred):
        v = self.run_score(
            f"execute store result score {self.username} m10 run clear {self.username} {item_pred} 0"
        )
        return max(0, v) if v != -999999 else 0

    def count_entities(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m10 if entity {sel}"
        )
        return max(0, v) if v != -999999 else 0

    def entity_health(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m10 run data get entity {sel} Health 100"
        )
        return v / 100.0 if v != -999999 else -1.0

    def entity_pos_x(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m10 run data get entity {sel} Pos[0] 100"
        )
        return v / 100.0 if v != -999999 else -99999.0

    def player_data(self, path, scale=1):
        return self.run_score(
            f"execute store result score {self.username} m10 run data get entity {self.username} {path} {scale}"
        )

    def find_ent(self, etype, x, y, z, r=8.0):
        best = None; best_d = r * r
        for eid, (et, ex, ey, ez) in list(self.m10_ents.items()):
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

    def break_surv(self, x, y, z, hold_s=0.6):
        self.send_player_action(0, x, y, z, face=1)
        self.send_client_tick_end()
        self.pump(hold_s)
        self.send_player_action(3, x, y, z, face=1)
        self.send_client_tick_end()
        self.pump(0.15)


def run_matrix(port, label):
    res = {}
    a = M10Bot("DiffA", "127.0.0.1", port)
    b = M10Bot("DiffB", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    b.login_and_enter_play(); b.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)

    def pump_both(t):
        end = time.monotonic() + t
        while time.monotonic() < end:
            a.pump(0.025); b.pump(0.025)

    a.cmd("scoreboard objectives add m10 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m10", wait=0.05)
    a.cmd("gamerule doDaylightCycle false", wait=0.03)
    a.cmd("gamerule advance_time false", wait=0.03)
    a.cmd("gamerule doMobSpawning false", wait=0.03)
    a.cmd("gamerule spawn_mobs false", wait=0.03)
    a.cmd("gamerule doWeatherCycle false", wait=0.03)
    a.cmd("gamerule advance_weather false", wait=0.03)
    a.cmd("weather clear", wait=0.03)
    a.cmd("time set 6000", wait=0.03)
    a.cmd("difficulty normal", wait=0.03)
    a.cmd("worldborder center 0 0", wait=0.03)
    a.cmd("worldborder set 59999968", wait=0.03)

    # Clear flat arena
    for x0 in (0, 32):
        for z0 in (0, 32):
            a.cmd(f"fill {x0} 99 {z0} {x0+31} 99 {z0+31} stone", wait=0.03)
            a.cmd(f"fill {x0} 100 {z0} {x0+31} 108 {z0+31} air", wait=0.03)
    a.cmd("kill @e[type=!player]", wait=0.06)

    # Park DiffB safely out of the way
    a.cmd("gamemode creative DiffB", wait=0.04)
    a.cmd("tp DiffB 60.5 100.0 60.5", wait=0.05)
    b.send_move_pos(60.5, 100.0, 60.5, True); b.send_client_tick_end(); b.pump(0.1)

    # =====================================================================
    # SECTION 1: Workstations, Storage & Brewing
    # =====================================================================
    s1 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)

    # 1i-setup: Start Brewing Stand at (5,100,5) right away so it brews (20s) during Section 1!
    a.cmd("setblock 5 100 5 brewing_stand", wait=0.04)
    a.cmd("tp DiffA 5.5 100.0 3.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with blaze_powder 2", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with nether_wart 2", wait=0.04)
    a.cmd('item replace entity DiffA hotbar.2 with potion[potion_contents={potion:"minecraft:water"}] 1', wait=0.04)
    a.m10_cid = 0
    a.use_block(5, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    brew_started_at = time.time()
    if cid > 0:
        # Brewing Stand container: slots 0..2=bottles, 3=ingredient, 4=fuel, 5..31=main, 32..40=hotbar
        a.click(cid, 32, 0, 0); a.pump(0.05); a.click(cid, 4, 0, 0); a.pump(0.05)  # blaze_powder -> fuel
        a.click(cid, 33, 0, 0); a.pump(0.05); a.click(cid, 3, 0, 0); a.pump(0.05)  # nether_wart -> ingredient
        a.click(cid, 34, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.05)  # water bottle -> slot 0
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)

    # 1a & 1b. Anvil 40-level "Too Expensive!" cap in Survival vs allowed in Creative!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 10 100 5 anvil", wait=0.04)
    a.cmd("tp DiffA 10.5 100.0 3.5", wait=0.05)
    a.send_move_pos(10.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("xp set DiffA 60 levels", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[damage=100,repair_cost=40] 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond 1", wait=0.04)
    a.m10_cid = 0
    a.use_block(10, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        # Anvil slots: 0=left, 1=right, 2=output, 3..29=main, 30..38=hotbar
        a.click(cid, 30, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.click(cid, 31, 0, 0); a.pump(0.05); a.click(cid, 1, 0, 0); a.pump(0.05)
        a.click(cid, 2, 0, 1); a.pump(0.12)  # try shift-take output -> must be BLOCKED!
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.15)
    s1["anvil_too_expensive_survival_blocked"] = (a.clear_count("diamond") == 1)

    # Now switch to Creative and try the exact same repair -> must be ALLOWED!
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword[damage=100,repair_cost=40] 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond 1", wait=0.04)
    a.m10_cid = 0
    a.use_block(10, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        a.click(cid, 30, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.click(cid, 31, 0, 0); a.pump(0.05); a.click(cid, 1, 0, 0); a.pump(0.05)
        a.click(cid, 2, 0, 1); a.pump(0.12)  # Creative bypass -> takes repaired sword & consumes diamond!
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.15)
    s1["anvil_too_expensive_creative_allowed"] = (a.clear_count("diamond") == 0 and a.clear_count("diamond_sword") == 1)
    a.cmd("gamemode survival DiffA", wait=0.04)

    # 1c. Smithing Table: Diamond Chestplate [Protection 4] -> Netherite Chestplate preserving enchant!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 12 100 5 smithing_table", wait=0.04)
    a.cmd("tp DiffA 12.5 100.0 3.5", wait=0.05)
    a.send_move_pos(12.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with netherite_upgrade_smithing_template 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond_chestplate[enchantments={protection:4}] 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.2 with netherite_ingot 1", wait=0.04)
    a.m10_cid = 0
    a.use_block(12, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        # Smithing: 0=template, 1=base, 2=addition, 3=output, 4..30=main, 31..39=hotbar
        a.click(cid, 31, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.click(cid, 32, 0, 0); a.pump(0.05); a.click(cid, 1, 0, 0); a.pump(0.05)
        a.click(cid, 33, 0, 0); a.pump(0.05); a.click(cid, 2, 0, 0); a.pump(0.05)
        a.click(cid, 3, 0, 1); a.pump(0.12)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s1["smithing_netherite_keeps_enchant"] = (
        a.clear_count("netherite_chestplate[enchantments={protection:4}]") == 1
        and a.clear_count("netherite_ingot") == 0
    )

    # 1d. Stonecutter: 1 stone -> craft button 0 -> consumes stone & produces carved/cut stone item!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 14 100 5 stonecutter", wait=0.04)
    a.cmd("tp DiffA 14.5 100.0 3.5", wait=0.05)
    a.send_move_pos(14.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with stone 1", wait=0.04)
    a.m10_cid = 0
    a.use_block(14, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        # Stonecutter: 0=input, 1=output, 2..28=main, 29..37=hotbar
        a.click(cid, 29, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.06)
        a.send_container_button(cid, 0); a.send_client_tick_end(); a.pump(0.08)
        a.click(cid, 1, 0, 1); a.pump(0.12)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s1["stonecutter_crafts_from_stone"] = (a.clear_count("stone") == 0 and a.clear_count("*") >= 1)

    # 1e. Enchanting Table: sword + lapis + 30 levels -> consumes lapis & XP level!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 16 100 5 enchanting_table", wait=0.04)
    a.cmd("tp DiffA 16.5 100.0 3.5", wait=0.05)
    a.send_move_pos(16.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("xp set DiffA 30 levels", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with lapis_lazuli 3", wait=0.04)
    a.m10_cid = 0
    a.use_block(16, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        # Enchantment: 0=item, 1=lapis, 2..28=main, 29..37=hotbar
        a.click(cid, 29, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.click(cid, 30, 0, 0); a.pump(0.05); a.click(cid, 1, 0, 0); a.pump(0.08)
        a.send_container_button(cid, 0); a.send_client_tick_end(); a.pump(0.12)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s1["enchanting_table_consumes_lapis_and_enchants"] = (
        a.clear_count("lapis_lazuli") == 2 and a.clear_count("diamond_sword") == 1
    )

    # 1f. Lectern: right-click with writable_book sets has_book=true & powers comparator -> lamp!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 20 100 5 lectern[facing=north,has_book=false]", wait=0.04)
    a.cmd("setblock 20 100 6 comparator[facing=north]", wait=0.04)
    a.cmd("setblock 20 100 7 redstone_lamp", wait=0.04)
    a.cmd("tp DiffA 20.5 100.0 3.5", wait=0.05)
    a.send_move_pos(20.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with writable_book 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(20, 100, 5, face=1); a.pump(0.35)
    s1["lectern_book_sets_has_book_and_comparator"] = (
        a.block_is(20, 100, 5, "lectern[has_book=true]")
        and a.block_is(20, 100, 7, "redstone_lamp[lit=true]")
    )

    # 1g. Shulker Box broken in Survival preserves contents when re-placed!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 24 100 5 shulker_box", wait=0.04)
    a.cmd("tp DiffA 24.5 100.0 3.5", wait=0.05)
    a.send_move_pos(24.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with diamond 5", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with diamond_pickaxe 1", wait=0.04)
    a.m10_cid = 0
    a.use_block(24, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        # Shulker 9x3: 0..26=shulker, 27..53=main, 54..62=hotbar
        a.click(cid, 54, 0, 1); a.pump(0.1)  # shift-click diamond 5 into shulker
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.05)
    a.break_surv(24, 100, 5, hold_s=0.7)
    # Walk onto (24.5, 100, 5.5) to pick up dropped shulker box
    a.cmd("tp DiffA 24.5 100.0 5.5", wait=0.05)
    a.send_move_pos(24.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(1.05)
    # Place it at (26, 100, 5) — it went into hotbar.0 (slot 0)!
    a.cmd("tp DiffA 26.5 100.0 3.5", wait=0.05)
    a.send_move_pos(26.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(26, 99, 5, face=1); a.pump(0.25)
    # Open newly placed shulker box and shift-click slot 0 back to inventory
    a.m10_cid = 0
    a.use_block(26, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s1["shulker_box_break_preserves_contents"] = (a.clear_count("diamond") == 5)

    # 1h. Ender Chest: per-player isolation (DiffB doesn't see DiffA's items) & shared across 2 chests!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("clear DiffB", wait=0.04)
    a.cmd("setblock 28 100 5 ender_chest", wait=0.04)
    a.cmd("setblock 32 100 5 ender_chest", wait=0.04)
    a.cmd("tp DiffA 28.5 100.0 3.5", wait=0.05)
    a.send_move_pos(28.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with emerald 3", wait=0.04)
    a.m10_cid = 0
    a.use_block(28, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        a.click(cid, 54, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    # DiffB opens same Ender Chest -> should get 0 emeralds
    a.cmd("tp DiffB 28.5 100.0 7.0", wait=0.05)
    b.send_move_pos(28.5, 100.0, 7.0, True); b.send_client_tick_end(); b.pump(0.08)
    b.m10_cid = 0
    b.use_block(28, 100, 5, face=1); b.pump(0.25)
    cid_b = b.m10_cid
    if cid_b > 0:
        b.click(cid_b, 0, 0, 1); b.pump(0.1)
        b.send_container_close(cid_b); b.send_client_tick_end(); b.pump(0.12)
    b_em = b.clear_count("emerald")
    a.cmd("tp DiffB 60.5 100.0 60.5", wait=0.05)
    b.send_move_pos(60.5, 100.0, 60.5, True); b.send_client_tick_end(); b.pump(0.05)
    # DiffA opens 2nd Ender Chest at (32,100,5) -> gets their 3 emeralds back!
    a.cmd("tp DiffA 32.5 100.0 3.5", wait=0.05)
    a.send_move_pos(32.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.m10_cid = 0
    a.use_block(32, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s1["ender_chest_per_player_and_shared"] = (b_em == 0 and a.clear_count("emerald") == 3)

    # 1j. Crafter auto-crafts oak_log -> 4 oak_planks into facing chest on redstone pulse!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 36 100 4 chest", wait=0.04)
    a.cmd("setblock 36 100 5 crafter[orientation=north_up]", wait=0.04)
    a.cmd("tp DiffA 36.5 100.0 7.0", wait=0.05)
    a.send_move_pos(36.5, 100.0, 7.0, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with oak_log 1", wait=0.04)
    a.m10_cid = 0
    a.use_block(36, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        # Crafter 3x3: 0..8=grid, 9..35=main, 36..44=hotbar
        a.click(cid, 36, 0, 0); a.pump(0.05); a.click(cid, 0, 0, 0); a.pump(0.05)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    a.cmd("setblock 37 100 5 redstone_block", wait=0.04)
    a.pump(0.5)
    # Open chest at (36,100,4) and shift-click slot 0 to verify 4 oak_planks!
    a.cmd("tp DiffA 36.5 100.0 2.5", wait=0.05)
    a.send_move_pos(36.5, 100.0, 2.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.m10_cid = 0
    a.use_block(36, 100, 4, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.1)
    s1["crafter_redstone_pulse_crafts_planks"] = (a.clear_count("oak_planks") == 4)

    # 1i-check: Check Brewing Stand finished brewing Awkward Potion (400 ticks = 20s)!
    a.cmd("clear DiffA", wait=0.04)
    rem_brew = 21.2 - (time.time() - brew_started_at)
    if rem_brew > 0:
        pump_both(rem_brew)
    a.cmd("tp DiffA 5.5 100.0 3.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 3.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.m10_cid = 0
    a.use_block(5, 100, 5, face=1); a.pump(0.25)
    cid = a.m10_cid
    if cid > 0:
        a.click(cid, 0, 0, 1); a.pump(0.1)
        a.send_container_close(cid); a.send_client_tick_end(); a.pump(0.12)
    s1["brewing_nether_wart_makes_awkward"] = (
        a.clear_count('potion[potion_contents={potion:"minecraft:awkward"}]') == 1
    )
    res["1_workstations_and_storage"] = s1

    # =====================================================================
    # SECTION 2: Deep Redstone & Technical Mechanics
    # =====================================================================
    s2 = {}
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)

    # 2a. Repeater locking: side powered repeater locks front repeater ON when rear input drops!
    # In MC, repeater[facing=east] takes input from EAST (x+1) and outputs WEST (x-1).
    # Side repeater[facing=north] at (5,100,19) takes input from NORTH (z-1) and outputs SOUTH into (5,100,20)!
    a.cmd("setblock 5 100 20 repeater[facing=east]", wait=0.04)
    a.cmd("setblock 6 100 20 redstone_block", wait=0.04)
    a.pump(0.25)
    a.cmd("setblock 5 100 19 repeater[facing=north]", wait=0.04)
    a.cmd("setblock 5 100 18 redstone_block", wait=0.04)
    a.pump(0.3)
    a.cmd("setblock 6 100 20 air", wait=0.04)
    a.pump(0.4)
    s2["repeater_lock_holds_state_when_input_drops"] = (
        a.block_is(5, 100, 20, "repeater[locked=true,powered=true]")
    )

    # 2b. Comparator subtract mode: rear 15 minus side 12 -> output 3!
    # Rear: redstone_block at (15,100,20) -> comparator[facing=east,mode=subtract] at (14,100,20)
    # Side: redstone_block at (14,100,25), wire at z=24(15),23(14),22(13),21(12)
    # Output west: wire at x=13(3),12(2),11(1),10(0)
    a.cmd("setblock 15 100 20 redstone_block", wait=0.03)
    a.cmd("setblock 14 100 20 comparator[facing=east,mode=subtract]", wait=0.03)
    for wz in (21, 22, 23, 24):
        a.cmd(f"setblock 14 100 {wz} redstone_wire", wait=0.02)
    a.cmd("setblock 14 100 25 redstone_block", wait=0.03)
    for wx in (10, 11, 12, 13):
        a.cmd(f"setblock {wx} 100 20 redstone_wire", wait=0.02)
    a.pump(0.45)
    s2["comparator_subtract_mode_exact"] = (
        a.block_is(13, 100, 20, "redstone_wire[power=3]")
        and a.block_is(11, 100, 20, "redstone_wire[power=1]")
        and a.block_is(10, 100, 20, "redstone_wire[power=0]")
    )

    # 2c. Target Block hit by arrow emits redstone pulse powering adjacent lamp!
    a.cmd("setblock 20 100 20 target", wait=0.04)
    a.cmd("setblock 21 100 20 redstone_lamp", wait=0.04)
    a.cmd("summon arrow 20.5 102.0 20.5 {Motion:[0.0,-0.8,0.0]}", wait=0.04)
    a.pump(0.28)
    s2["target_block_arrow_emits_pulse"] = a.block_is(21, 100, 20, "redstone_lamp[lit=true]")

    # 2d. Slime Block piston cohesion (at y=101 in mid-air so slime doesn't glue to stone floor!):
    a.cmd("setblock 25 101 20 piston[facing=east]", wait=0.04)
    a.cmd("setblock 26 101 20 slime_block", wait=0.04)
    a.cmd("setblock 26 101 21 gold_block", wait=0.04)
    a.cmd("setblock 24 101 20 redstone_block", wait=0.04)
    a.pump(0.4)
    s2["slime_block_piston_drags_attached"] = (
        a.block_is(27, 101, 20, "slime_block")
        and a.block_is(27, 101, 21, "gold_block")
    )

    # 2e. Slime Block & Honey Block do NOT stick to each other (at y=101 in mid-air!):
    a.cmd("setblock 32 101 20 piston[facing=east]", wait=0.04)
    a.cmd("setblock 33 101 20 slime_block", wait=0.04)
    a.cmd("setblock 33 101 21 honey_block", wait=0.04)
    a.cmd("setblock 31 101 20 redstone_block", wait=0.04)
    a.pump(0.4)
    s2["slime_and_honey_do_not_stick"] = (
        a.block_is(34, 101, 20, "slime_block")
        and a.block_is(33, 101, 21, "honey_block")
    )

    # 2f. Daylight Detector: noon ON, midnight OFF, inverted midnight ON!
    a.cmd("time set 6000", wait=0.04)
    a.cmd("setblock 40 100 20 daylight_detector", wait=0.04)
    a.cmd("setblock 41 100 20 redstone_lamp", wait=0.04)
    a.pump(1.1)
    dd_noon = a.block_is(41, 100, 20, "redstone_lamp[lit=true]")
    a.cmd("time set 18000", wait=0.04)
    a.pump(1.1)
    dd_mid = a.block_is(41, 100, 20, "redstone_lamp[lit=false]")
    a.cmd("tp DiffA 40.5 100.0 18.5", wait=0.04)
    a.send_move_pos(40.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.use_block(40, 100, 20, face=1); a.pump(1.1)
    dd_inv = a.block_is(41, 100, 20, "redstone_lamp[lit=true]")
    a.cmd("time set 6000", wait=0.04)
    s2["daylight_detector_noon_midnight_inverted"] = (dd_noon and dd_mid and dd_inv)

    # 2g. Note Block right-click increments note pitch 0 -> 1 -> 2!
    a.cmd("setblock 46 100 20 note_block", wait=0.04)
    a.cmd("tp DiffA 46.5 100.0 18.5", wait=0.04)
    a.send_move_pos(46.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.use_block(46, 100, 20, face=1); a.pump(0.12)
    a.use_block(46, 100, 20, face=1); a.pump(0.15)
    s2["note_block_right_click_increments_note"] = a.block_is(46, 100, 20, "note_block[note=2]")

    # 2h. Hopper redstone locking: powered hopper refuses to pull; unpowered hopper drains chest!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 52 100 20 hopper[facing=down]", wait=0.04)
    a.cmd("setblock 53 100 20 redstone_block", wait=0.04)
    a.cmd("setblock 52 101 20 chest", wait=0.04)
    a.cmd("item replace block 52 101 20 container.0 with diamond 4", wait=0.04)
    a.pump(0.9)
    # Check chest still has 4 diamonds while locked
    a.cmd("tp DiffA 52.5 100.0 18.5", wait=0.04)
    a.send_move_pos(52.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.m10_cid = 0
    a.use_block(52, 101, 20, face=1); a.pump(0.2)
    # Use comparator behind chest instead of clicking items out
    if a.m10_cid > 0:
        a.send_container_close(a.m10_cid); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("setblock 52 100 21 stone", wait=0.03)
    a.cmd("setblock 52 101 21 comparator[facing=north]", wait=0.04)
    a.cmd("setblock 52 101 22 redstone_lamp", wait=0.04)
    a.pump(0.3)
    locked_full = a.block_is(52, 101, 22, "redstone_lamp[lit=true]")
    a.cmd("setblock 53 100 20 air", wait=0.04)
    a.pump(2.8)
    unlocked_drained = a.block_is(52, 101, 22, "redstone_lamp[lit=false]")
    s2["hopper_redstone_lock_and_unlock"] = (locked_full and unlocked_drained)

    res["2_deep_redstone"] = s2

    # =====================================================================
    # SECTION 3: World, Entities, Survival & Nether Edge Cases
    # =====================================================================
    s3 = {}
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("gamemode creative DiffA", wait=0.04)

    # 3a. Concrete Powder touching water hardens to Concrete!
    a.cmd("setblock 5 100 35 white_concrete_powder", wait=0.04)
    a.cmd("setblock 6 100 35 water", wait=0.04)
    a.pump(0.35)
    s3["concrete_powder_water_hardens"] = a.block_is(5, 100, 35, "white_concrete")

    # 3b. TNT chain reaction: exploding TNT 1 ignites adjacent TNT 2 into a primed TNT entity!
    a.cmd("setblock 15 100 35 tnt", wait=0.04)
    a.cmd("setblock 17 100 35 tnt", wait=0.04)
    a.cmd("setblock 14 100 35 redstone_block", wait=0.04)
    # Wait ~4.15s: TNT 1 (80 ticks = 4.0s) explodes and ignites TNT 2 with 10..30 tick fuse!
    a.pump(4.25)
    tnt2_primed = (a.count_entities("@e[type=tnt]") >= 1 and a.block_is(17, 100, 35, "air"))
    a.pump(2.0)
    s3["tnt_chain_ignites_neighbor"] = tnt2_primed

    # 3c. Iron Golem attacks & kills nearby Zombie!
    a.cmd("fill 24 100 34 28 103 38 glass", wait=0.04)
    a.cmd("fill 25 100 35 27 102 37 air", wait=0.04)
    a.cmd("fill 24 103 34 28 103 38 stone", wait=0.04)
    a.cmd("summon iron_golem 25.5 100.0 36.0", wait=0.05)
    a.cmd("summon zombie 27.0 100.0 36.0 {Health:10.0f}", wait=0.05)
    a.pump(3.2)
    s3["iron_golem_kills_zombie"] = (a.count_entities("@e[type=zombie]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3d. Wolf tamed with bone sits on right-click & kills sheep player punches!
    a.cmd("fill 32 100 33 38 102 38 glass", wait=0.04)
    a.cmd("fill 33 100 34 37 102 37 air", wait=0.04)
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 34.0 100.0 35.5", wait=0.05)
    a.send_move_pos(34.0, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with bone 32", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.m10_ents.clear()
    a.cmd("summon wolf 35.5 100.0 35.5", wait=0.1)
    wolf_eid = a.find_ent(None, 35.5, 100.0, 35.5, r=5.0)
    tamed_ok = False
    if wolf_eid is not None:
        for _ in range(18):
            c_before = a.clear_count("bone")
            a.send_interact_entity(wolf_eid, hand=0); a.send_client_tick_end(); a.pump(0.09)
            c_after = a.clear_count("bone")
            if c_after == c_before and c_before < 32:
                tamed_ok = True
                break
        # Ensure standing (Sitting == 0) so wolf can assist
        a.cmd("item replace entity DiffA hotbar.0 with air", wait=0.03)
        sit_val = a.run_score(f"execute store result score {a.username} m10 run data get entity @e[type=wolf,limit=1] Sitting")
        if sit_val == 1:
            a.send_interact_entity(wolf_eid, hand=0); a.send_client_tick_end(); a.pump(0.15)
    # Summon sheep and punch it once -> wolf attacks & kills it!
    a.m10_ents.clear()
    a.cmd("summon sheep 36.2 100.0 35.5 {Health:4.0f}", wait=0.1)
    sheep_eid = a.find_ent(None, 36.2, 100.0, 35.5, r=3.0)
    if sheep_eid is not None:
        a.send_attack(sheep_eid); a.send_client_tick_end(); a.pump(3.2)
    s3["wolf_tame_and_assist_kills_target"] = (tamed_ok and a.count_entities("@e[type=sheep]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3e. Minecart powered rail accelerates vs unpowered powered rail brakes!
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("setblock 41 100 35 stone", wait=0.03)
    for rx in range(42, 51):
        a.cmd(f"setblock {rx} 99 35 redstone_block", wait=0.02)
        a.cmd(f"setblock {rx} 100 35 powered_rail[shape=east_west,powered=true]", wait=0.02)
    a.cmd("summon minecart 42.5 100.06 35.5 {Motion:[0.2,0.0,0.0]}", wait=0.06)
    a.pump(1.4)
    x_pow = a.entity_pos_x("@e[type=minecart,limit=1]")
    a.cmd("kill @e[type=!player]", wait=0.05)
    for rx in range(42, 51):
        a.cmd(f"setblock {rx} 99 35 stone", wait=0.02)
        a.cmd(f"setblock {rx} 100 35 powered_rail[shape=east_west,powered=false]", wait=0.02)
    a.cmd("summon minecart 42.5 100.06 35.5 {Motion:[0.2,0.0,0.0]}", wait=0.06)
    a.pump(1.4)
    x_unpow = a.entity_pos_x("@e[type=minecart,limit=1]")
    print(f"  [{label}] minecart powered x={x_pow:.2f}, unpowered x={x_unpow:.2f}")
    s3["minecart_powered_rail_vs_unpowered"] = (x_pow >= 47.0 and x_unpow <= 44.5)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3f. Name Tag renames mob & consumes tag in Survival!
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 54.0 100.0 35.5", wait=0.05)
    a.send_move_pos(54.0, 100.0, 35.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd('item replace entity DiffA hotbar.0 with name_tag[custom_name="Buddy"] 1', wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.m10_ents.clear()
    a.cmd("summon pig 55.5 100.0 35.5 {NoAI:1b}", wait=0.1)
    pig_eid = a.find_ent(None, 55.5, 100.0, 35.5, r=4.0)
    if pig_eid is not None:
        a.send_interact_entity(pig_eid, hand=0); a.send_client_tick_end(); a.pump(0.25)
    s3["name_tag_renames_mob"] = (
        a.clear_count("name_tag") == 0 and a.count_entities("@e[type=pig,name=Buddy]") == 1
    )
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3g. Chorus Fruit teleports player on eat!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 20.5 100.0 48.5", wait=0.05)
    a.send_move_pos(20.5, 100.0, 48.5, True); a.send_client_tick_end(); a.pump(0.1)
    x0_cf, z0_cf = a.x, a.z
    a.cmd("item replace entity DiffA hotbar.0 with chorus_fruit 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.send_use_item(0); a.send_client_tick_end()
    a.pump(1.9)
    dist_cf = math.hypot(a.x - x0_cf, a.z - z0_cf)
    print(f"  [{label}] chorus_fruit dist={dist_cf:.2f} left={a.clear_count('chorus_fruit')}")
    s3["chorus_fruit_teleports_player"] = (a.clear_count("chorus_fruit") == 0 and dist_cf >= 0.5)

    # 3h. Totem of Undying in offhand saves player from lethal damage!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect clear DiffA", wait=0.04)
    a.cmd("tp DiffA 20.5 100.0 48.5", wait=0.05)
    a.send_move_pos(20.5, 100.0, 48.5, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA weapon.offhand with totem_of_undying 1", wait=0.04)
    a.pump(0.1)
    a.cmd("damage DiffA 50 generic", wait=0.3)
    print(f"  [{label}] totem post-hp={a.health} left={a.clear_count('totem_of_undying')}")
    s3["totem_of_undying_saves_lethal"] = (a.health >= 1.0 and a.clear_count("totem_of_undying") == 0)

    # 3i, 3j, 3k. Nether mechanics: Wet Sponge drying, Nether Lava 5+ block spread, Snow Golem melting!
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("execute in minecraft:the_nether run tp DiffA 20.5 100.0 20.5", wait=0.15)
    a.pump(0.45)
    a.send_move_pos(20.5, 100.0, 20.5, True); a.send_client_tick_end(); a.pump(0.15)
    a.cmd("execute in minecraft:the_nether run fill 10 99 10 35 99 35 netherrack", wait=0.06)
    a.cmd("execute in minecraft:the_nether run fill 10 100 10 35 106 35 air", wait=0.06)

    # 3i. Wet Sponge placed in Nether dries immediately to dry sponge!
    a.cmd("item replace entity DiffA hotbar.0 with wet_sponge 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(22, 99, 20, face=1); a.pump(0.3)
    s3["wet_sponge_nether_dries"] = a.block_is_nether(22, 100, 20, "sponge")

    # 3j. Nether Lava flows >= 5 blocks (vs stopping at 3 in Overworld)!
    a.cmd("execute in minecraft:the_nether run setblock 15 100 25 lava", wait=0.04)
    # 3k. Snow Golem melts in Nether! (run concurrently while lava spreads!)
    a.cmd("execute in minecraft:the_nether run summon snow_golem 25.5 100.0 20.5 {NoAI:1b}", wait=0.18)
    sg_alive0 = a.run_score(f"execute store result score {a.username} m10 in minecraft:the_nether if entity @e[type=snow_golem]", wait=0.2)
    a.pump(5.2)
    sg_alive1 = a.run_score(f"execute store result score {a.username} m10 in minecraft:the_nether if entity @e[type=snow_golem]", wait=0.2)
    print(f"  [{label}] snow_golem nether count: {sg_alive0} -> {sg_alive1}")
    s3["nether_lava_reaches_5"] = a.block_is_nether(20, 100, 25, "lava")
    s3["snow_golem_melts_in_nether"] = (sg_alive0 >= 1 and sg_alive1 == 0)

    res["3_world_entities_nether"] = s3

    a.close(); b.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 10...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 10 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 10 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            try: p.terminate(); p.wait(timeout=5)
            except Exception:
                try: p.kill()
                except Exception: pass
        v_log.close(); c_log.close()

    total = 0; diffs = 0; false_false = 0
    print("\n=== DIFFERENTIAL MATRIX 10 REPORT (Vanilla 26.4.1 vs Crimson) ===")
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
