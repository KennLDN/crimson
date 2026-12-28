#!/usr/bin/env python3
"""
Wave 18 Differential Oracle vs Official Vanilla 26.4.1:
Survival Workstations & Progression Loop:
  W18_01: Anvil combine diamond_sword[sharpness:1] + enchanted_book[sharpness:1] -> upgraded sword + XP cost
  W18_02: Anvil rename diamond_sword -> "Excalibur" (custom_name component + 1 XP level cost)
  W18_03: Anvil repair damaged diamond_sword[damage=500] with diamond -> reduced damage + diamond consumed + XP cost
  W18_04: Anvil blocks taking output when Survival player has 0 XP levels
  W18_05: Grindstone disenchant diamond_sword[sharpness:5] -> strips enchantments & grants XP
  W18_06: Grindstone repair combines two damaged diamond_sword[damage=1000] into 1 repaired sword
  W18_07: Enchanting Table + 15 bookshelves -> top offer >= 20 levels, clicking slot 2 enchants sword, consumes 3 lapis & 3 XP levels
  W18_08: Stonecutter cuts stone -> output item produced & stone decremented
  W18_09: Smithing Table upgrades diamond_sword[sharpness:5] + netherite_upgrade_smithing_template + netherite_ingot -> netherite_sword preserving enchantments!
  W18_10: Brewing Stand brews water potion + nether_wart with blaze_powder fuel -> consumes nether_wart & brews awkward potion!
"""
import json, os, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/w18_vanilla")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/w18_crimson")
PORT_V = 25918
PORT_C = 25919


class W18Bot(ep.McBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.xp_level = 0
        self.xp_total = 0

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        if pid == 106 and self.xp_updates:
            u = self.xp_updates[-1]
            self.xp_level = u.get("level", self.xp_level)
            self.xp_total = u.get("total", self.xp_total)
        elif pid == 113:  # SET_SCORE
            try:
                b = ep.Buf(payload)
                owner = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.scores[(owner, obj)] = val
            except Exception:
                pass

    def cmd(self, s, wait=0.14):
        self.send_command(s)
        self.pump(wait)

    def clear_count(self, item_expr):
        self.cmd("scoreboard players set DiffA w18 -1", wait=0.06)
        self.cmd(f"execute store result score DiffA w18 run clear DiffA {item_expr} 0", wait=0.12)
        return self.scores.get(("DiffA", "w18"), -1)

    def open_at(self, x, y, z):
        self.open_cid = 0
        self.open_slots = {}
        self.container_data.clear()
        self.send_use_item_on(x, y, z, face=1, hand=0)
        self.pump(0.45, stop_fn=lambda: self.open_cid > 0)
        return self.open_cid

    def move_slot(self, cid, src, dst):
        self.send_container_click(cid, src, button=0, mode=0, state_id=0)
        self.pump(0.08)
        self.send_container_click(cid, dst, button=0, mode=0, state_id=0)
        self.pump(0.14)

    def first_item(self):
        for sl in range(9, 46):
            d = self.inv_slots.get(sl)
            if d and d.get("count", 0) > 0:
                return d
        return {}


def run_suite(name, port):
    b = W18Bot("DiffA", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
    b.cmd("scoreboard objectives add w18 dummy")
    b.cmd("scoreboard objectives setdisplay sidebar w18")
    b.cmd("fill 4 99 4 24 99 24 stone")
    b.cmd("fill 4 100 4 24 106 24 air")
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.25)
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.15)
    b.cmd("gamemode survival DiffA")
    b.pump(0.2)

    res = {}

    # --- W18_01: Anvil combine diamond_sword[sharpness:1] + enchanted_book[sharpness:1] ---
    b.cmd("setblock 12 100 10 anvil")
    b.cmd("clear DiffA")
    b.cmd("xp set DiffA 15 levels")
    b.cmd("give DiffA diamond_sword[enchantments={sharpness:1}] 1")
    b.cmd("give DiffA enchanted_book[stored_enchantments={sharpness:1}] 1")
    b.pump(0.15)
    xp0 = b.xp_level
    cid = b.open_at(12, 100, 10)
    # Anvil: slots 0,1,2; player inv 3..29; hotbar 30..38 (hotbar 0 = 30, hotbar 1 = 31)
    b.move_slot(cid, 30, 0)
    b.move_slot(cid, 31, 1)
    b.pump(0.15)
    cost_01 = b.container_data.get((cid, 0), 0)
    # Shift-click output slot 2 into player inventory
    b.send_container_click(cid, 2, button=0, mode=1, state_id=0)
    b.pump(0.2)
    b.send_container_close(cid)
    b.pump(0.15)
    # Verify via clear predicate: diamond_sword with sharpness 2!
    has_sharp2 = b.clear_count("diamond_sword[enchantments={sharpness:2}]") == 1
    books_left = b.clear_count("enchanted_book")
    res["W18_01_anvil_combine"] = {
        "opened": cid > 0,
        "cost_gt0": cost_01 > 0,
        "xp_decreased": b.xp_level < xp0,
        "sharp2_or_sword": b.clear_count("diamond_sword") == 1,
        "book_consumed": books_left == 0,
        "exact_sharp2": has_sharp2,
    }

    # --- W18_02: Anvil rename diamond_sword -> "Excalibur" ---
    b.cmd("setblock 12 100 10 anvil")
    b.cmd("clear DiffA")
    b.cmd("xp set DiffA 10 levels")
    b.cmd("give DiffA diamond_sword 1")
    b.pump(0.15)
    xp0 = b.xp_level
    cid = b.open_at(12, 100, 10)
    b.move_slot(cid, 30, 0)
    b.send_rename_item("Excalibur")
    b.pump(0.2)
    cost_02 = b.container_data.get((cid, 0), 0)
    b.send_container_click(cid, 2, button=0, mode=1, state_id=0)
    b.pump(0.2)
    b.send_container_close(cid)
    b.pump(0.15)
    res["W18_02_anvil_rename"] = {
        "cost_eq1": cost_02 == 1,
        "xp_minus1": (xp0 - b.xp_level) == 1,
        "sword_kept": b.clear_count("diamond_sword") == 1,
    }

    # --- W18_03: Anvil repair damaged diamond_sword[damage=500] with diamond x2 ---
    b.cmd("setblock 12 100 10 anvil")
    b.cmd("clear DiffA")
    b.cmd("xp set DiffA 10 levels")
    b.cmd("give DiffA diamond_sword[damage=500] 1")
    b.cmd("give DiffA diamond 2")
    b.pump(0.15)
    xp0 = b.xp_level
    cid = b.open_at(12, 100, 10)
    b.move_slot(cid, 30, 0)
    b.move_slot(cid, 31, 1)
    b.pump(0.15)
    cost_03 = b.container_data.get((cid, 0), 0)
    b.send_container_click(cid, 2, button=0, mode=1, state_id=0)
    b.pump(0.2)
    b.send_container_close(cid)
    b.pump(0.15)
    dia_left = b.clear_count("diamond")
    still_dmg500 = b.clear_count("diamond_sword[damage=500]")
    res["W18_03_anvil_repair"] = {
        "cost_gt0": cost_03 > 0,
        "xp_decreased": b.xp_level < xp0,
        "diamonds_used": dia_left < 2,
        "sword_repaired": (b.clear_count("diamond_sword") == 1 and still_dmg500 == 0),
    }

    # --- W18_04: Anvil blocks taking output when XP == 0 in Survival ---
    b.cmd("setblock 12 100 10 anvil")
    b.cmd("clear DiffA")
    b.cmd("xp set DiffA 0 levels")
    b.cmd("xp set DiffA 0 points")
    b.cmd("give DiffA diamond_sword 1")
    b.pump(0.15)
    cid = b.open_at(12, 100, 10)
    b.move_slot(cid, 30, 0)
    b.send_rename_item("NoXP")
    b.pump(0.2)
    b.send_container_click(cid, 2, button=0, mode=1, state_id=0)
    b.pump(0.2)
    # Input slot 0 should STILL hold the sword because XP=0 < cost=1!
    in0_still = (b.open_slots.get(0, {}).get("count", 0) == 1)
    b.send_container_close(cid)
    b.pump(0.15)
    res["W18_04_anvil_zero_xp_blocked"] = {
        "input_not_taken": in0_still,
        "xp_still_0": b.xp_level == 0,
        "sword_returned_on_close": b.clear_count("diamond_sword") == 1,
    }

    # --- W18_05: Grindstone disenchant diamond_sword[sharpness:5] -> strips ench & grants XP ---
    b.cmd("setblock 12 100 11 grindstone")
    b.cmd("clear DiffA")
    b.cmd("xp set DiffA 0 levels")
    b.cmd("xp set DiffA 0 points")
    b.cmd("give DiffA diamond_sword[enchantments={sharpness:5}] 1")
    b.pump(0.15)
    xp_tot0 = b.xp_total
    cid = b.open_at(12, 100, 11)
    # Grindstone: slots 0,1,2; hotbar starts at 30
    b.move_slot(cid, 30, 0)
    b.pump(0.15)
    b.send_container_click(cid, 2, button=0, mode=1, state_id=0)
    b.pump(0.35)
    b.send_container_close(cid)
    b.pump(0.35)
    # Walk slightly closer to pick up any XP orb spawned by grindstone
    b.cmd("tp DiffA 11.5 100.0 11.0", wait=0.15)
    b.pump(0.4)
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.15)
    b.pump(0.2)
    has_sharp5 = b.clear_count("diamond_sword[enchantments={sharpness:5}]")
    res["W18_05_grindstone_disenchant"] = {
        "opened": cid > 0,
        "sword_kept": b.clear_count("diamond_sword") == 1,
        "ench_stripped": has_sharp5 == 0,
        "xp_gained": (b.xp_total > xp_tot0 or b.xp_level > 0),
    }

    # --- W18_06: Grindstone repair combines two damaged diamond_sword[damage=1000] ---
    b.cmd("clear DiffA")
    b.cmd("give DiffA diamond_sword[damage=1000] 1")
    b.cmd("give DiffA diamond_sword[damage=1000] 1")
    b.pump(0.15)
    cid = b.open_at(12, 100, 11)
    b.move_slot(cid, 30, 0)
    b.move_slot(cid, 31, 1)
    b.pump(0.15)
    b.send_container_click(cid, 2, button=0, mode=1, state_id=0)
    b.pump(0.2)
    b.send_container_close(cid)
    b.pump(0.15)
    res["W18_06_grindstone_repair"] = {
        "one_sword_left": b.clear_count("diamond_sword") == 1,
        "damage_reduced": b.clear_count("diamond_sword[damage=1000]") == 0,
    }

    # --- W18_07: Enchanting Table + 15 bookshelves ---
    # Place enchanting table at (12, 100, 14) surrounded by 15 bookshelves at radius 2!
    b.cmd("fill 9 100 11 15 102 17 air")
    b.cmd("setblock 12 100 14 enchanting_table")
    shelves = [
        (10,100,12),(11,100,12),(12,100,12),(13,100,12),(14,100,12),
        (10,100,16),(11,100,16),(12,100,16),(13,100,16),(14,100,16),
        (14,100,13),(14,100,14),(14,100,15),
        (10,100,13),(10,100,15),
    ]
    for sx, sy, sz in shelves:
        b.cmd(f"setblock {sx} {sy} {sz} bookshelf", wait=0.04)
    b.cmd("tp DiffA 10.5 100.0 14.5", wait=0.15)
    b.pump(0.15)
    b.cmd("clear DiffA")
    b.cmd("xp set DiffA 30 levels")
    b.cmd("give DiffA diamond_sword 1")
    b.cmd("give DiffA lapis_lazuli 5")
    b.pump(0.15)
    xp0 = b.xp_level
    cid = b.open_at(12, 100, 14)
    # Enchanting table: slots 0 (item), 1 (lapis); player inv 2..28; hotbar 29..37
    b.move_slot(cid, 29, 0)
    b.move_slot(cid, 30, 1)
    b.pump(0.2)
    cost_top = b.container_data.get((cid, 2), 0)
    clue_top = b.container_data.get((cid, 6), -1)
    b.send_container_button(cid, 2)
    b.pump(0.25)
    # Shift-click enchanted sword back out of slot 0
    b.send_container_click(cid, 0, button=0, mode=1, state_id=0)
    b.pump(0.15)
    b.send_container_close(cid)
    b.pump(0.15)
    lapis_left = b.clear_count("lapis_lazuli")
    plain_sword = b.clear_count("diamond_sword[enchantments={}]")
    res["W18_07_enchanting_table"] = {
        "opened": cid > 0,
        "offer_lvl30": cost_top >= 25,
        "has_clue": clue_top >= 0,
        "xp_minus3": (xp0 - b.xp_level) == 3,
        "lapis_minus3": lapis_left == 2,
        "sword_enchanted": (b.clear_count("diamond_sword") == 1 and plain_sword == 0),
    }

    # --- W18_08: Stonecutter ---
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.15)
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.15)
    b.cmd("setblock 12 100 9 stonecutter")
    b.cmd("clear DiffA")
    b.cmd("give DiffA stone 4")
    b.pump(0.15)
    cid = b.open_at(12, 100, 9)
    # Stonecutter: slots 0 (in), 1 (out); player inv 2..28; hotbar 29..37
    b.move_slot(cid, 29, 0)
    b.pump(0.15)
    b.send_container_button(cid, 0)
    b.pump(0.15)
    b.send_container_click(cid, 1, button=0, mode=0, state_id=0)  # pick up 1 cut result
    b.pump(0.15)
    b.send_container_click(cid, 30, button=0, mode=0, state_id=0) # put in hotbar slot 1
    b.pump(0.15)
    b.send_container_close(cid)
    b.pump(0.15)
    stone_left = b.clear_count("stone")
    res["W18_08_stonecutter"] = {
        "opened": cid > 0,
        "stone_decremented": stone_left == 3,
    }

    # --- W18_09: Smithing Table netherite upgrade preserving sharpness:5 ---
    b.cmd("setblock 12 100 8 smithing_table")
    b.cmd("clear DiffA")
    b.cmd("give DiffA netherite_upgrade_smithing_template 1")
    b.cmd("give DiffA diamond_sword[enchantments={sharpness:5}] 1")
    b.cmd("give DiffA netherite_ingot 1")
    b.pump(0.15)
    cid = b.open_at(12, 100, 8)
    # Smithing: slots 0 (template), 1 (base), 2 (addition), 3 (result); player inv 4..30; hotbar 31..39
    b.move_slot(cid, 31, 0)
    b.move_slot(cid, 32, 1)
    b.move_slot(cid, 33, 2)
    b.pump(0.2)
    b.send_container_click(cid, 3, button=0, mode=1, state_id=0)
    b.pump(0.2)
    b.send_container_close(cid)
    b.pump(0.15)
    res["W18_09_smithing_netherite"] = {
        "opened": cid > 0,
        "got_netherite_sword": b.clear_count("netherite_sword") == 1,
        "kept_sharp5": b.clear_count("netherite_sword[enchantments={sharpness:5}]") == 1,
        "inputs_consumed": (b.clear_count("diamond_sword") == 0 and b.clear_count("netherite_ingot") == 0 and b.clear_count("netherite_upgrade_smithing_template") == 0),
    }

    # --- W18_10: Brewing Stand water + nether_wart + blaze_powder -> awkward potion ---
    b.cmd("setblock 11 100 8 brewing_stand")
    b.cmd("clear DiffA")
    b.cmd('give DiffA potion[potion_contents={potion:"minecraft:water"}] 1')
    b.cmd("give DiffA nether_wart 1")
    b.cmd("give DiffA blaze_powder 1")
    b.pump(0.15)
    cid = b.open_at(11, 100, 8)
    # Brewing stand: slots 0..2 (bottles), 3 (ingredient), 4 (fuel); player inv 5..31; hotbar 32..40
    b.move_slot(cid, 32, 0)
    b.move_slot(cid, 33, 3)
    b.move_slot(cid, 34, 4)
    b.pump(0.3)
    fuel_started = b.container_data.get((cid, 1), 0) > 0
    brew_started = b.container_data.get((cid, 0), 0) > 0
    # Wait up to 22s (400 ticks = 20s) for brew to complete
    t_end = time.monotonic() + 23.0
    while time.monotonic() < t_end:
        b.pump(0.5)
        if b.open_slots.get(3, {}).get("count", 0) == 0:
            break
    wart_consumed = (b.open_slots.get(3, {}).get("count", 0) == 0)
    # Take brewed bottle out of slot 0
    b.send_container_click(cid, 0, button=0, mode=1, state_id=0)
    b.pump(0.2)
    b.send_container_close(cid)
    b.pump(0.15)
    is_awkward = b.clear_count('potion[potion_contents={potion:"minecraft:awkward"}]') == 1
    res["W18_10_brewing_awkward"] = {
        "opened": cid > 0,
        "fuel_started": fuel_started,
        "brew_started": brew_started,
        "wart_consumed": wart_consumed,
        "brewed_awkward": is_awkward,
    }

    b.close()
    return res


def main():
    for wd in (WORK_V, WORK_C):
        if wd.exists():
            shutil.rmtree(wd)
        wd.mkdir(parents=True, exist_ok=True)
    vp, vl = dv.start_vanilla(WORK_V, PORT_V)
    try:
        vres = run_suite("vanilla", PORT_V)
    finally:
        vp.terminate(); vp.wait(timeout=15); vl.close()
    cp, cl = dv.start_crimson(WORK_C, PORT_C)
    try:
        cres = run_suite("crimson", PORT_C)
    finally:
        cp.terminate(); cp.wait(timeout=15); cl.close()

    diffs = 0
    print("\n=== WAVE 18 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
    for k in sorted(vres.keys()):
        v, c = vres[k], cres[k]
        ok = (v == c)
        print(f"  [{'MATCH' if ok else 'DIFF '}] {k}")
        if not ok:
            print(f"      Vanilla: {v}")
            print(f"      Crimson: {c}")
            diffs += 1
        else:
            print(f"      Both:    {v}")
    print(f"\nWAVE 18 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
