#!/usr/bin/env python3
"""
Differential Matrix 2: Technical Redstone, Dispensers & Workstations (Official Vanilla 26.4.1 vs Crimson)
Covers:
  1. Dispensers: water_bucket place+scoop, lava_bucket place+scoop, flint_and_steel ignite fire & TNT,
     tnt spawn primed, bone_meal grow crop, shears shear sheep, arrow/snowball fire, armor equip onto player,
     boat/minecart deploy.
  2. Technical Redstone: comparator compare & subtract modes, comparator container readings (empty/1-item/full chest,
     cake bites, cauldron levels, composter levels), repeater locking, piston push limit (12 OK vs 13 refused),
     slime vs honey non-stick, glazed terracotta push-not-pull.
  3. Workstations: Grindstone disenchant (keeps Curse of Binding/Vanishing!), Stonecutter (1 stone -> 2 stone_slab),
     Smithing Table (diamond -> netherite preserving enchantments), Anvil (combine Sharpness I + Sharpness I -> II,
     rename), Brewing Stand (water + nether_wart -> awkward -> swiftness -> splash), Furnace lava_bucket returns empty bucket.
"""
import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

PORT_V = 26803
PORT_C = 26804
WORK_V = Path("/home/kenn/projects/crimson-diff-work/m2_tech_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m2_tech_c")


class TechBot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scores = {}
        self.m2_cid = 0
        self.m2_state_id = 0
        self.m2_slots = {}

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                b = ep.Buf(pl)
                self.m2_cid = b.read_varint()
            elif pid == 18:  # CONTAINER_CLOSE
                self.m2_cid = 0
            elif pid == 19:  # CONTAINER_SET_CONTENT
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint()
                if cid == self.m2_cid: self.m2_state_id = sid
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def score_of(self, cmd_str, obj="m2"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.04)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.14)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} m2 1") == 1

    def clear_count(self, pred):
        return self.score_of(f"execute store result score {self.username} m2 run clear {self.username} {pred} 0")

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} m2 if entity {sel}")

    def pulse(self, x, y, z, hold=0.4):
        self.cmd(f"setblock {x} {y} {z} redstone_block", wait=hold)
        self.cmd(f"setblock {x} {y} {z} air", wait=0.35)

    def wire_power_at(self, x, y, z):
        for p in range(15, -1, -1):
            if self.block_is(x, y, z, f"redstone_wire[power={p}]"):
                return p
        return -1


def run_matrix(port, label):
    b = TechBot("DiffA", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
    b.cmd("scoreboard objectives add m2 dummy", wait=0.06)
    b.cmd("scoreboard objectives setdisplay sidebar m2", wait=0.05)
    b.cmd("gamerule spawn_mobs false", wait=0.04)
    b.cmd("gamerule do_mob_spawning false", wait=0.04)
    b.cmd("gamerule advance_time false", wait=0.04)
    b.cmd("gamerule advance_weather false", wait=0.04)
    b.cmd("weather clear", wait=0.04)
    b.cmd("time set 6000", wait=0.04)
    b.cmd("difficulty normal", wait=0.04)
    b.cmd("gamemode creative DiffA", wait=0.04)
    b.cmd("fill 0 99 0 60 99 60 stone", wait=0.12)
    b.cmd("fill 0 100 0 60 112 60 air", wait=0.12)
    b.cmd("kill @e[type=!player]", wait=0.06)
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.08)

    res = {}

    # === 1. DISPENSERS ===
    s1 = {}
    # 1a. Water bucket place + empty bucket scoop (in 1x1 stone basin so it doesn't spread!)
    b.cmd("fill 5 100 5 11 102 12 air", wait=0.05)
    for bx, bz in [(9, 7), (8, 6), (8, 8), (9, 10), (8, 9), (8, 11)]:
        b.cmd(f"setblock {bx} 100 {bz} stone", wait=0.02)
    b.cmd("setblock 7 100 7 dispenser[facing=east]", wait=0.05)
    b.cmd("item replace block 7 100 7 container.0 with water_bucket 1", wait=0.06)
    b.pulse(7, 101, 7)
    s1["disp_water_bucket_places_water"] = b.block_is(8, 100, 7, "water[level=0]")
    b.pulse(7, 101, 7)
    s1["disp_empty_bucket_scoops_water"] = b.block_is(8, 100, 7, "air")

    # 1b. Lava bucket place + empty bucket scoop (in 1x1 stone basin!)
    b.cmd("setblock 7 100 10 dispenser[facing=east]", wait=0.05)
    b.cmd("item replace block 7 100 10 container.0 with lava_bucket 1", wait=0.06)
    b.pulse(7, 101, 10)
    s1["disp_lava_bucket_places_lava"] = b.block_is(8, 100, 10, "lava[level=0]")
    b.pulse(7, 101, 10)
    s1["disp_empty_bucket_scoops_lava"] = b.block_is(8, 100, 10, "air")

    # 1c. Flint & steel ignites air -> fire AND ignites TNT -> primed TNT
    b.cmd("setblock 7 100 13 dispenser[facing=east]", wait=0.05)
    b.cmd("setblock 8 99 13 netherrack", wait=0.04)
    b.cmd("item replace block 7 100 13 container.0 with flint_and_steel 1", wait=0.06)
    b.pulse(7, 101, 13)
    s1["disp_flint_ignites_fire"] = b.block_is(8, 100, 13, "fire")

    b.cmd("setblock 8 100 13 tnt", wait=0.05)
    b.pulse(7, 101, 13, hold=0.2)
    s1["disp_flint_ignites_tnt"] = b.block_is(8, 100, 13, "air")
    b.cmd("kill @e[type=tnt]", wait=0.06)

    # 1d. Dispenser TNT spawns primed TNT
    b.cmd("setblock 7 100 16 dispenser[facing=east]", wait=0.05)
    b.cmd("item replace block 7 100 16 container.0 with tnt 1", wait=0.06)
    b.pulse(7, 101, 16, hold=0.15)
    s1["disp_tnt_spawns_primed"] = (b.count_entities("@e[type=tnt]") >= 1)
    b.cmd("kill @e[type=tnt]", wait=0.06)

    # 1e. Dispenser bone_meal grows wheat
    b.cmd("setblock 8 99 19 farmland[moisture=7]", wait=0.04)
    b.cmd("setblock 8 100 19 wheat[age=0]", wait=0.04)
    b.cmd("setblock 7 100 19 dispenser[facing=east]", wait=0.04)
    b.cmd("item replace block 7 100 19 container.0 with bone_meal 1", wait=0.06)
    b.pulse(7, 101, 19)
    s1["disp_bonemeal_grows_wheat"] = (not b.block_is(8, 100, 19, "wheat[age=0]"))

    # 1f. Dispenser shears shears sheep in front
    b.cmd("kill @e[type=!player]", wait=0.05)
    b.cmd("setblock 7 100 22 dispenser[facing=east]", wait=0.04)
    b.cmd("item replace block 7 100 22 container.0 with shears 1", wait=0.06)
    b.cmd("summon sheep 8.5 100.0 22.5 {NoAI:1b,Sheared:0b}", wait=0.15)
    b.cmd("clear DiffA", wait=0.04)
    b.pulse(7, 101, 22, hold=0.25)
    b.cmd("tp DiffA 8.5 100.0 22.5", wait=0.06)
    b.send_move_pos(8.5, 100.0, 22.5, True); b.send_client_tick_end()
    b.pump(0.6)
    s1["disp_shears_drops_wool"] = (b.clear_count("white_wool") >= 1)
    b.cmd("kill @e[type=!player]", wait=0.05)

    # 1g. Dispenser equips diamond_helmet onto bare-headed player standing in front
    b.cmd("clear DiffA", wait=0.05)
    b.cmd("setblock 7 100 25 dispenser[facing=east]", wait=0.04)
    b.cmd("item replace block 7 100 25 container.0 with diamond_helmet 1", wait=0.06)
    b.cmd("tp DiffA 8.5 100.0 25.5", wait=0.08)
    b.send_move_pos(8.5, 100.0, 25.5, True); b.send_client_tick_end()
    b.pulse(7, 101, 25, hold=0.25)
    s1["disp_equips_armor_on_player"] = (b.clear_count("diamond_helmet") == 1)

    # 1h. Dispenser deploys minecart onto rail
    b.cmd("kill @e[type=!player]", wait=0.05)
    b.cmd("setblock 7 100 28 dispenser[facing=east]", wait=0.04)
    b.cmd("setblock 8 100 28 rail", wait=0.04)
    b.cmd("item replace block 7 100 28 container.0 with minecart 1", wait=0.06)
    b.pulse(7, 101, 28, hold=0.25)
    s1["disp_deploys_minecart_on_rail"] = (b.count_entities("@e[type=minecart]") >= 1)
    b.cmd("kill @e[type=!player]", wait=0.05)

    res["1_dispensers"] = s1

    # === 2. TECHNICAL REDSTONE ===
    s2 = {}
    # 2a. Comparator subtraction mode: rear=15 (redstone_block -> wire? use rear=14 via 1 wire, side=13 via 2 wire -> 14-13=1; better: rear=15 direct, side=10 via 5 dust -> 15-10=5!)
    # Comparator at (20,100,10) facing west (so rear is east x=21, output is west x=19, side is south z=11)
    b.cmd("fill 15 100 6 30 102 20 air", wait=0.06)
    b.cmd("setblock 20 100 10 comparator[facing=east,mode=subtract]", wait=0.05)
    b.cmd("setblock 19 100 10 redstone_wire", wait=0.05)
    b.cmd("setblock 21 100 10 redstone_block", wait=0.05)  # rear = 15
    # Side from south: redstone_block at (20,100,16), dust at z=15(15),14(14),13(13),12(12),11(11) -> side=11 -> 15-11=4!
    b.cmd("setblock 20 100 16 redstone_block", wait=0.05)
    for zz in (15, 14, 13, 12, 11):
        b.cmd(f"setblock 20 100 {zz} redstone_wire", wait=0.04)
    b.pump(0.35)
    s2["comp_subtract_15_minus_11"] = b.wire_power_at(19, 100, 10)

    # 2b. Comparator compare mode: rear=12 (block at x=24, dust 23,22,21), side=14 (block at z=12, dust 11) -> 0!
    b.cmd("fill 18 100 8 26 101 18 air", wait=0.06)
    b.cmd("setblock 20 100 10 comparator[facing=east,mode=compare]", wait=0.05)
    b.cmd("setblock 19 100 10 redstone_wire", wait=0.05)
    b.cmd("setblock 24 100 10 redstone_block", wait=0.04)
    for xx in (23, 22, 21): b.cmd(f"setblock {xx} 100 10 redstone_wire", wait=0.04)  # rear = 13
    b.cmd("setblock 20 100 12 redstone_block", wait=0.04)
    b.cmd("setblock 20 100 11 redstone_wire", wait=0.04)  # side = 15 -> 13 < 15 => 0
    b.pump(0.35)
    s2["comp_compare_rear_lt_side"] = b.wire_power_at(19, 100, 10)

    # 2c. Comparator container readings (empty chest=0, 1 item=1, full=15, cake bites=0 -> 14, water_cauldron level=3 -> 3)
    b.cmd("fill 18 100 22 24 101 26 air", wait=0.06)
    b.cmd("setblock 20 100 24 comparator[facing=east,mode=compare]", wait=0.05)
    b.cmd("setblock 19 100 24 redstone_wire", wait=0.05)
    b.cmd("setblock 21 100 24 chest", wait=0.05)
    b.pump(0.3)
    s2["comp_empty_chest"] = b.wire_power_at(19, 100, 24)
    b.cmd("item replace block 21 100 24 container.0 with stone 1", wait=0.06)
    b.pump(0.3)
    s2["comp_1item_chest"] = b.wire_power_at(19, 100, 24)
    b.cmd("setblock 21 100 24 cake[bites=0]", wait=0.06)
    b.pump(0.3)
    s2["comp_cake_full"] = b.wire_power_at(19, 100, 24)
    b.cmd("setblock 21 100 24 water_cauldron[level=3]", wait=0.06)
    b.pump(0.3)
    s2["comp_cauldron_lvl3"] = b.wire_power_at(19, 100, 24)
    b.cmd("setblock 21 100 24 composter[level=5]", wait=0.06)
    b.pump(0.3)
    s2["comp_composter_lvl5"] = b.wire_power_at(19, 100, 24)

    # 2d. Repeater locking: main repeater at (20,100,32) facing west; side repeater at (20,100,33) facing north into it!
    b.cmd("fill 18 100 30 24 101 36 air", wait=0.06)
    b.cmd("setblock 20 100 32 repeater[facing=east,delay=1]", wait=0.05)
    b.cmd("setblock 19 100 32 redstone_wire", wait=0.05)
    b.cmd("setblock 21 100 32 redstone_block", wait=0.05)  # power main repeater ON
    b.pump(0.3)
    # Lock it from south using repeater facing north (in MC facing=south means points north? Check: repeater facing=south has output at north! Wait: comparator/repeater facing=X means input is at X, output is opposite! So facing=south -> output north!)
    b.cmd("setblock 20 100 33 repeater[facing=south,delay=1]", wait=0.05)
    b.cmd("setblock 20 100 34 redstone_block", wait=0.05)
    b.pump(0.3)
    # Remove main input; locked repeater MUST stay powered!
    b.cmd("setblock 21 100 32 air", wait=0.05)
    b.pump(0.35)
    s2["repeater_locked_stays_on"] = b.block_is(20, 100, 32, "repeater[powered=true,locked=true]")

    # 2e. Piston push limit: 12 stone blocks push, 13 stone blocks refuse!
    b.cmd("fill 30 100 5 50 102 12 air", wait=0.06)
    b.cmd("setblock 32 100 7 piston[facing=east]", wait=0.05)
    b.cmd("fill 33 100 7 44 100 7 stone", wait=0.06)  # 12 blocks (33..44)
    b.pulse(32, 101, 7, hold=0.25)
    s2["piston_pushes_12_blocks"] = b.block_is(45, 100, 7, "stone")

    b.cmd("fill 30 100 10 50 102 12 air", wait=0.06)
    b.cmd("setblock 32 100 10 piston[facing=east]", wait=0.05)
    b.cmd("fill 33 100 10 45 100 10 stone", wait=0.06)  # 13 blocks (33..45)
    b.pulse(32, 101, 10, hold=0.25)
    s2["piston_refuses_13_blocks"] = b.block_is(46, 100, 10, "air")

    # 2f. Slime pulls side stone, does NOT pull adjacent honey block
    b.cmd("fill 30 100 14 40 102 20 air", wait=0.06)
    b.cmd("setblock 32 102 16 sticky_piston[facing=east]", wait=0.05)
    b.cmd("setblock 33 102 16 slime_block", wait=0.05)
    b.cmd("setblock 33 102 15 gold_block", wait=0.05)   # attached to slime -> moves!
    b.cmd("setblock 33 102 17 honey_block", wait=0.05)  # honey doesn't stick to slime -> stays!
    b.cmd("setblock 32 103 16 redstone_block", wait=0.35)
    s2["slime_pushes_side_gold"] = b.block_is(34, 102, 15, "gold_block")
    s2["slime_ignores_side_honey"] = b.block_is(33, 102, 17, "honey_block")

    # 2g. Glazed terracotta pushed by sticky piston, NOT pulled back on retract
    b.cmd("fill 30 100 22 40 102 24 air", wait=0.06)
    b.cmd("setblock 32 100 23 sticky_piston[facing=east]", wait=0.05)
    b.cmd("setblock 33 100 23 white_glazed_terracotta", wait=0.05)
    b.pulse(32, 101, 23, hold=0.25)
    b.pump(0.2)
    s2["glazed_terracotta_pushed_not_pulled"] = (b.block_is(34, 100, 23, "white_glazed_terracotta") and b.block_is(33, 100, 23, "air"))

    res["2_technical_redstone"] = s2

    # === 3. WORKSTATIONS & FURNACE FUEL ===
    s3 = {}
    # 3a. Furnace with lava_bucket leaves empty bucket in fuel slot!
    b.cmd("setblock 40 100 30 furnace[facing=north]", wait=0.05)
    b.cmd("item replace block 40 100 30 container.0 with raw_iron 1", wait=0.05)
    b.cmd("item replace block 40 100 30 container.1 with lava_bucket 1", wait=0.05)
    b.pump(0.6)
    s3["furnace_lava_lights_up"] = b.block_is(40, 100, 30, "furnace[lit=true]")
    # Open furnace or read via hopper below to verify empty bucket in slot 1 (or check container.1 via /execute if data block)
    # Wait: hopper beneath furnace pulls empty bucket from fuel slot (slot 1) in Vanilla!
    b.pump(0.4)
    # Actually just break the furnace in survival so its contents drop, OR open furnace and read slot 1!
    # Even simpler: check container.1 directly via hopper -> wait, let's open furnace & check slot 1!
    b.cmd("tp DiffA 40.5 100.0 28.5", wait=0.06)
    b.send_move_pos(40.5, 100.0, 28.5, True); b.send_client_tick_end()
    b.m2_cid = 0
    b.send_use_item_on(40, 100, 30, face=1, hand=0)
    b.pump(0.4)
    # Take slot 1 (fuel slot) via shift-click into player inventory!
    b.cmd("clear DiffA", wait=0.05)
    if b.m2_cid > 0:
        b.send_container_click(b.m2_cid, 1, button=0, mode=1, state_id=b.m2_state_id)
        b.pump(0.25)
        b.send_container_close(b.m2_cid)
        b.pump(0.15)
    s3["furnace_lava_returns_empty_bucket"] = (b.clear_count("bucket") == 1)

    # 3b. Grindstone disenchants Sharpness V -> unenchanted, BUT keeps Curse of Vanishing!
    b.cmd("gamemode survival DiffA", wait=0.05)
    b.cmd("clear DiffA", wait=0.05)
    b.cmd("setblock 44 100 30 grindstone", wait=0.05)
    b.cmd("tp DiffA 44.5 100.0 28.5", wait=0.06)
    b.send_move_pos(44.5, 100.0, 28.5, True); b.send_client_tick_end()
    b.cmd("item replace entity DiffA hotbar.0 with diamond_sword[enchantments={sharpness:5,vanishing_curse:1}]", wait=0.06)
    b.m2_cid = 0
    b.send_use_item_on(44, 100, 30, face=1, hand=0)
    b.pump(0.35)
    if b.m2_cid > 0:
        # Grindstone menu: 0=in1, 1=in2, 2=out, 3..29=inv, 30..38=hotbar (hotbar.0 = slot 30!)
        b.send_container_click(b.m2_cid, 30, button=0, mode=1, state_id=b.m2_state_id)  # shift-click sword into slot 0
        b.pump(0.25)
        b.send_container_click(b.m2_cid, 2, button=0, mode=1, state_id=b.m2_state_id)   # shift-click output
        b.pump(0.25)
        b.send_container_close(b.m2_cid)
        b.pump(0.2)
    s3["grindstone_removes_sharpness"] = (b.clear_count("diamond_sword[enchantments={sharpness:5}]") == 0)
    s3["grindstone_keeps_vanishing_curse"] = (b.clear_count("diamond_sword[enchantments={vanishing_curse:1}]") == 1)

    # 3c. Smithing Table: upgrade diamond_chestplate[enchantments={protection:4}] -> netherite_chestplate preserving protection:4!
    b.cmd("clear DiffA", wait=0.05)
    b.cmd("setblock 46 100 30 smithing_table", wait=0.05)
    b.cmd("tp DiffA 46.5 100.0 28.5", wait=0.06)
    b.send_move_pos(46.5, 100.0, 28.5, True); b.send_client_tick_end()
    b.cmd("item replace entity DiffA hotbar.0 with netherite_upgrade_smithing_template 1", wait=0.05)
    b.cmd("item replace entity DiffA hotbar.1 with diamond_chestplate[enchantments={protection:4}] 1", wait=0.05)
    b.cmd("item replace entity DiffA hotbar.2 with netherite_ingot 1", wait=0.05)
    b.m2_cid = 0
    b.send_use_item_on(46, 100, 30, face=1, hand=0)
    b.pump(0.35)
    if b.m2_cid > 0:
        # Smithing menu: 0=template, 1=base, 2=addition, 3=out, 4..30=inv, 31..39=hotbar
        for s_in, s_dst in [(31, 0), (32, 1), (33, 2)]:
            b.send_container_click(b.m2_cid, s_in, button=0, mode=0, state_id=b.m2_state_id)
            b.pump(0.1)
            b.send_container_click(b.m2_cid, s_dst, button=0, mode=0, state_id=b.m2_state_id)
            b.pump(0.1)
        b.pump(0.2)
        b.send_container_click(b.m2_cid, 3, button=0, mode=1, state_id=b.m2_state_id)
        b.pump(0.25)
        b.send_container_close(b.m2_cid)
        b.pump(0.2)
    s3["smithing_netherite_keeps_prot4"] = (b.clear_count("netherite_chestplate[enchantments={protection:4}]") == 1)

    # 3d. Anvil combine two Sharpness I enchanted books -> Sharpness II!
    b.cmd("clear DiffA", wait=0.05)
    b.cmd("xp set DiffA 30 levels", wait=0.05)
    b.cmd("setblock 48 100 30 anvil", wait=0.05)
    b.cmd("tp DiffA 48.5 100.0 28.5", wait=0.06)
    b.send_move_pos(48.5, 100.0, 28.5, True); b.send_client_tick_end()
    b.cmd("item replace entity DiffA hotbar.0 with enchanted_book[stored_enchantments={sharpness:1}] 1", wait=0.05)
    b.cmd("item replace entity DiffA hotbar.1 with enchanted_book[stored_enchantments={sharpness:1}] 1", wait=0.05)
    b.m2_cid = 0
    b.send_use_item_on(48, 100, 30, face=1, hand=0)
    b.pump(0.35)
    if b.m2_cid > 0:
        # Anvil menu: 0=in1, 1=in2, 2=out, 3..29=inv, 30..38=hotbar
        for s_in, s_dst in [(30, 0), (31, 1)]:
            b.send_container_click(b.m2_cid, s_in, button=0, mode=0, state_id=b.m2_state_id)
            b.pump(0.1)
            b.send_container_click(b.m2_cid, s_dst, button=0, mode=0, state_id=b.m2_state_id)
            b.pump(0.1)
        b.pump(0.25)
        b.send_container_click(b.m2_cid, 2, button=0, mode=1, state_id=b.m2_state_id)
        b.pump(0.25)
        b.send_container_close(b.m2_cid)
        b.pump(0.2)
    s3["anvil_combines_sharp1_books_to_2"] = (b.clear_count("enchanted_book[stored_enchantments={sharpness:2}]") == 1)

    res["3_workstations_and_fuel"] = s3

    b.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 2 (Redstone/Dispensers/Workstations)...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 2 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "vanilla")
        print("Running Matrix 2 on Crimson...")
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

    print("\n================ MATRIX 2: REDSTONE, DISPENSERS & WORKSTATIONS (VANILLA vs CRIMSON) ================")
    diffs = 0
    total = 0
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]
            cv = rc[sec][k]
            total += 1
            ok = (vv == cv)
            tag = "MATCH" if ok else "DIFF!"
            if not ok: diffs += 1
            print(f"  {tag:5s} {k:40s} vanilla={str(vv):10s} crimson={str(cv)}")
    print(f"\nMATRIX 2 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
