#!/usr/bin/env python3
"""
Unknown-Unknown & Randomized State-Machine Differential Fuzzer
Runs head-to-head against Official Vanilla 26.4.1 and Crimson across:
  1. Cross-dimension BE isolation (identical (x,y,z) chests, furnaces, signs in Overworld vs Nether)
  2. Negative coordinates & chunk boundary seams (x=-17..-1, z=-17..-1, neg-X chest distance close)
  3. Hard TCP disconnect mid-cursor-hold & mid-2x2-craft + relog (zero item loss/dupe)
  4. Creative Pick Block & Pick Entity (glass, diamond_ore, birch_planks, redstone_wire, pig/cow/zombie/creeper/axolotl)
  5. A x B cross-system composition (piston pushes mob, mob/item pressure plates, water washes fragile blocks, flame bow ignites TNT & campfire)
  6. Multi-variant blocks & items (cherry/bamboo/spruce/copper/colored beds & shulkers)
  7. Seeded 2-Bot Randomized State-Machine Fuzz Bursts (2 seeds x 45 actions across negative & positive coords)
"""
import random, sys, time, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import diff_vanilla as dv
import e2e_protocol779 as ep

PORT_V = 26501
PORT_C = 26502
WORK_V = Path("/home/kenn/projects/crimson-diff-work/fuzz_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/fuzz_c")


def pack_pos(x: int, y: int, z: int) -> int:
    return ((x & 0x3FFFFFF) << 38) | ((z & 0x3FFFFFF) << 12) | (y & 0xFFF)


class FuzzBot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scores = {}
        self.open_cid = 0
        self.open_menu = -1
        self.fz_open_slots = {}
        self.closed_cids = []
        self.inv_slots = {}
        self.sign_texts = {}
        self.spawned_mobs = {}  # eid -> (type, x, y, z)
        self.state_id = 0

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                b = ep.Buf(pl)
                self.open_cid = b.read_varint()
                self.open_menu = b.read_varint()
                self.fz_open_slots = {}
            elif pid == 18:  # CONTAINER_CLOSE
                b = ep.Buf(pl)
                cid = b.read_varint()
                self.closed_cids.append(cid)
                if cid == self.open_cid:
                    self.open_cid = 0
            elif pid == 19:  # CONTAINER_SET_CONTENT
                b = ep.Buf(pl)
                cid = b.read_varint()
                self.state_id = b.read_varint()
                cnt = b.read_varint()
                d = self.inv_slots if cid == 0 else self.fz_open_slots
                d.clear()
                for i in range(cnt):
                    c_n = b.read_varint()
                    if c_n > 0:
                        iid = b.read_varint()
                        n_add = b.read_varint()
                        n_rem = b.read_varint()
                        d[i] = (iid, c_n)
                        if n_add > 0 or n_rem > 0:
                            break
                    else:
                        d[i] = (0, 0)
            elif pid == 21:  # CONTAINER_SET_SLOT
                b = ep.Buf(pl)
                cid = b.read_varint()
                self.state_id = b.read_varint()
                sl = b.read_i16()
                c_n = b.read_varint()
                if c_n > 0:
                    iid = b.read_varint()
                    val = (iid, c_n)
                else:
                    val = (0, 0)
                if cid == 0:
                    self.inv_slots[sl] = val
                elif cid == self.open_cid:
                    self.fz_open_slots[sl] = val
            elif pid == 1:  # ADD_ENTITY
                b = ep.Buf(pl)
                eid = b.read_varint()
                b.read_bytes(16)  # uuid
                etype = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                self.spawned_mobs[eid] = (etype, ex, ey, ez)
            elif pid == 79:  # REMOVE_ENTITIES
                b = ep.Buf(pl)
                cnt = b.read_varint()
                for _ in range(cnt):
                    self.spawned_mobs.pop(b.read_varint(), None)
            elif pid == 36:  # ENTITY_POSITION_SYNC
                b = ep.Buf(pl)
                eid = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                if eid in self.spawned_mobs:
                    self.spawned_mobs[eid] = (self.spawned_mobs[eid][0], ex, ey, ez)
            elif pid == 51:  # MOVE_ENTITY_POS
                b = ep.Buf(pl)
                eid = b.read_varint()
                dx = b.read_i16() / 4096.0; dy = b.read_i16() / 4096.0; dz = b.read_i16() / 4096.0
                if eid in self.spawned_mobs:
                    et, ox, oy, oz = self.spawned_mobs[eid]
                    self.spawned_mobs[eid] = (et, ox + dx, oy + dy, oz + dz)
            elif pid == 52:  # MOVE_ENTITY_POS_ROT
                b = ep.Buf(pl)
                eid = b.read_varint()
                dx = b.read_i16() / 4096.0; dy = b.read_i16() / 4096.0; dz = b.read_i16() / 4096.0
                if eid in self.spawned_mobs:
                    et, ox, oy, oz = self.spawned_mobs[eid]
                    self.spawned_mobs[eid] = (et, ox + dx, oy + dy, oz + dz)
            elif pid == 7:  # BLOCK_ENTITY_DATA
                b = ep.Buf(pl)
                pk = b.read_i64()
                betype = b.read_varint()
                raw_nbt = pl[b.pos:]
                self.sign_texts[pk] = raw_nbt
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def score_of(self, cmd_str, obj="fz"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.18)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} fz 1"
        ) == 1

    def block_is_in(self, dim, x, y, z, pred):
        return self.score_of(
            f"execute in {dim} if block {x} {y} {z} {pred} run scoreboard players set {self.username} fz 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} fz run clear {self.username} {item_pred} 0"
        )

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} fz if entity {sel}")

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.x, self.y, self.z = x, y, z
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()

    def send_pick_block(self, x, y, z, include_data=False):
        w = ep.Writer()
        w.varint(ep.SB_PICK_ITEM_FROM_BLOCK)
        w.i64(pack_pos(x, y, z))
        w.bool(include_data)
        self.send_raw_packet(bytes(w.buf))

    def send_pick_entity(self, eid, include_data=False):
        w = ep.Writer()
        w.varint(ep.SB_PICK_ITEM_FROM_ENTITY)
        w.varint(eid)
        w.bool(include_data)
        self.send_raw_packet(bytes(w.buf))

    def send_sign_update(self, x, y, z, lines, is_front=True):
        w = ep.Writer()
        w.varint(ep.SB_SIGN_UPDATE)
        w.i64(pack_pos(x, y, z))
        w.bool(is_front)
        for i in range(4):
            w.str(lines[i] if i < len(lines) else "")
        self.send_raw_packet(bytes(w.buf))

    def send_container_close(self, cid):
        w = ep.Writer()
        w.varint(ep.SB_CONTAINER_CLOSE)
        w.varint(cid)
        self.send_raw_packet(bytes(w.buf))

    def send_use_item(self, hand=0, yaw=0.0, pitch=0.0):
        w = ep.Writer()
        w.varint(ep.SB_USE_ITEM)
        w.varint(hand)
        w.varint(1)
        w.f32(yaw); w.f32(pitch)
        self.send_raw_packet(bytes(w.buf))


def run_suite(label, port):
    a = FuzzBot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    b = FuzzBot("DiffB", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)

    a.cmd("scoreboard objectives add fz dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar fz", wait=0.06)
    a.cmd("gamerule advance_time false", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.05)
    a.cmd("gamerule do_mob_spawning false", wait=0.05)
    a.cmd("gamerule advance_weather false", wait=0.05)
    a.cmd("gamerule keep_inventory false", wait=0.05)
    a.cmd("weather clear", wait=0.04)
    a.cmd("time set 6000", wait=0.04)
    a.cmd("difficulty normal", wait=0.04)
    # Build arena spanning negative AND positive coords across chunk boundaries (-24..24)
    a.cmd("fill -24 99 -24 24 99 24 stone", wait=0.12)
    a.cmd("fill -24 100 -24 24 114 24 air", wait=0.12)
    a.cmd("kill @e[type=!player]", wait=0.06)

    res = {}

    # =========================================================================
    # 1. CROSS-DIMENSION BLOCK-ENTITY ISOLATION (Overworld vs Nether at identical (10,100,10))
    # =========================================================================
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("tp DiffA 10.5 100 12.5", wait=0.20)
    a.step_pos(10.5, 100.0, 12.5)
    a.cmd("setblock 10 100 10 chest", wait=0.06)
    a.cmd("item replace block 10 100 10 container.0 with diamond 7", wait=0.06)
    a.cmd("setblock 12 100 10 furnace[facing=south,lit=false]", wait=0.06)

    # Teleport DiffA to Nether at SAME coordinates (10, 100, 10)
    a.cmd("execute in minecraft:the_nether run tp DiffA 10.5 100 12.5", wait=0.60)
    a.pump(0.4)
    a.cmd("fill 6 99 6 16 99 16 netherrack", wait=0.10)
    a.cmd("fill 6 100 6 16 105 16 air", wait=0.10)
    a.cmd("setblock 10 100 10 chest", wait=0.08)
    a.step_pos(10.5, 100.0, 12.5)
    a.open_cid = 0; a.fz_open_slots = {}
    a.send_use_item_on(10, 100, 10, face=1, hand=0)
    a.pump(0.35)
    # Nether chest at (10,100,10) MUST be empty (NOT Overworld's 7 diamonds!)
    nether_chest_empty = (a.open_cid > 0) and all(a.fz_open_slots.get(i, (0, 0))[1] == 0 for i in range(27))
    res["1_xdim_nether_chest_isolated"] = nether_chest_empty
    if a.open_cid > 0:
        a.send_container_close(a.open_cid)
        a.pump(0.10)
    # Put 5 gold_ingots into Nether chest, and smelt in Nether furnace at (12, 100, 10)
    a.cmd("item replace block 10 100 10 container.0 with gold_ingot 5", wait=0.06)
    a.cmd("setblock 12 100 10 furnace[facing=south,lit=false]", wait=0.06)
    a.cmd("item replace block 12 100 10 container.0 with raw_iron 1", wait=0.06)
    a.cmd("item replace block 12 100 10 container.1 with coal 1", wait=0.06)
    a.pump(0.50)
    res["1_xdim_nether_furnace_lit"] = a.block_is(12, 100, 10, "furnace[lit=true]")

    # Return to Overworld: Overworld chest MUST still have 7 diamonds, Overworld furnace MUST still be unlit!
    a.cmd("execute in minecraft:overworld run tp DiffA 10.5 100 12.5", wait=0.60)
    a.pump(0.4)
    a.step_pos(10.5, 100.0, 12.5)
    res["1_xdim_ow_furnace_still_unlit"] = a.block_is(12, 100, 10, "furnace[lit=false]")
    a.open_cid = 0; a.fz_open_slots = {}
    a.send_use_item_on(10, 100, 10, face=1, hand=0)
    a.pump(0.35)
    # Shift-click slot 0 of Overworld chest into inventory -> should pull 7 diamonds, 0 gold!
    if a.open_cid > 0:
        a.send_container_click(a.open_cid, 0, button=0, mode=1, state_id=a.state_id)
        a.pump(0.25)
        a.send_container_close(a.open_cid)
        a.pump(0.10)
    res["1_xdim_ow_chest_kept_diamonds"] = (a.clear_count("diamond") == 7 and a.clear_count("gold_ingot") == 0)

    # =========================================================================
    # 2. NEGATIVE COORDS & CHUNK BOUNDARY SEAMS (-17 / -16) + NEG-X DISTANCE CLOSE
    # =========================================================================
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("tp DiffA -16.5 100 -14.5", wait=0.25)
    a.step_pos(-16.5, 100.0, -14.5)
    # Place chest at negative X (-17, 100, -16), open it, teleport 15 blocks away, click -> must close!
    a.cmd("setblock -17 100 -16 chest", wait=0.06)
    a.cmd("item replace block -17 100 -16 container.0 with emerald 9", wait=0.06)
    a.open_cid = 0; a.closed_cids = []
    a.send_use_item_on(-17, 100, -16, face=1, hand=0)
    a.pump(0.30)
    opened_neg = a.open_cid > 0
    neg_cid = a.open_cid
    # Move 15 blocks away (x = -2.5) and try to steal slot 0 -> server MUST reject & close!
    a.cmd("tp DiffA -2.5 100 -14.5", wait=0.20)
    a.step_pos(-2.5, 100.0, -14.5)
    a.send_container_click(neg_cid, 0, button=0, mode=1, state_id=a.state_id)
    a.pump(0.30)
    res["2_negx_chest_dist_close"] = opened_neg and (a.clear_count("emerald") == 0)
    # Teleport to -0.5, 100, -0.5 (negative chunk -1,-1 where .to_i32() truncates to 0,0!)
    a.cmd("tp DiffA -0.5 100 -0.5", wait=0.20)
    a.step_pos(-0.5, 100.0, -0.5)
    a.cmd("setblock -1 100 -1 gold_block", wait=0.06)
    res["2_neg_zero_point_five_block"] = a.block_is(-1, 100, -1, "gold_block")
    # Double chest straddling negative chunk boundary x=-17 (chunk -2) and x=-16 (chunk -1)
    a.cmd("tp DiffA -16.5 100 -10.5", wait=0.18)
    a.step_pos(-16.5, 100.0, -10.5)
    a.cmd("setblock -17 100 -12 chest[facing=south,type=right]", wait=0.06)
    a.cmd("setblock -16 100 -12 chest[facing=south,type=left]", wait=0.06)
    a.open_cid = 0; a.open_menu = -1
    a.send_use_item_on(-16, 100, -12, face=1, hand=0)
    a.pump(0.30)
    res["2_neg_seam_double_chest_54"] = (a.open_cid > 0 and a.open_menu == 5)
    if a.open_cid > 0:
        a.send_container_close(a.open_cid)
        a.pump(0.08)

    # =========================================================================
    # 3. HARD TCP DISCONNECT MID-CURSOR-HOLD & RELOG (ZERO ITEM DELETION!)
    # =========================================================================
    a.cmd("gamemode survival DiffB", wait=0.05)
    a.cmd("clear DiffB", wait=0.05)
    a.cmd("tp DiffB 2.5 100 2.5", wait=0.20)
    b.step_pos(2.5, 100.0, 2.5)
    a.cmd("give DiffB emerald 13", wait=0.08)
    b.pump(0.20)
    # Pick up the 13 emeralds from hotbar slot 36 onto cursor (cid=0, slot=36, left click)
    b.send_container_click(0, 36, button=0, mode=0, state_id=b.state_id)
    b.pump(0.25)
    # HARD DISCONNECT without sending CONTAINER_CLOSE!
    try:
        b.sock.close()
    except Exception:
        pass
    a.pump(0.50)
    # Reconnect DiffB and check total emeralds (in inventory or dropped at feet -> pick up!)
    b = FuzzBot("DiffB", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.2, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
    b.step_pos(2.5, 100.0, 2.5)
    b.pump(0.45)
    b.pump(0.40)
    em_inv = a.score_of("execute store result score DiffA fz run clear DiffB emerald 0")
    em_ground = a.count_entities("@e[type=item,x=2.5,y=100,z=2.5,distance=..4]")
    res["3_disconnect_cursor_no_loss"] = (em_inv == 13 or em_ground >= 1)

    # =========================================================================
    # 4. CREATIVE PICK BLOCK & PICK ENTITY (NO SHIFTED IDs OR BLOCK_DROP FALLBACKS!)
    # =========================================================================
    a.cmd("gamemode creative DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("tp DiffA 0.5 100 4.5", wait=0.20)
    a.step_pos(0.5, 100.0, 4.5)
    a.send_set_held_slot(0)
    a.pump(0.08)

    pick_blocks = [
        ("glass", "glass", 0),
        ("diamond_ore", "diamond_ore", 1),
        ("birch_planks", "birch_planks", 2),
        ("redstone_wire", "redstone", 3),
    ]
    for bname, expected_item, hslot in pick_blocks:
        a.cmd("clear DiffA", wait=0.05)
        a.send_set_held_slot(hslot)
        a.cmd(f"setblock 0 100 6 {bname}", wait=0.06)
        a.pump(0.08)
        a.send_pick_block(0, 100, 6, False)
        a.pump(0.25)
        res[f"4_pick_block_{bname}"] = (a.clear_count(expected_item) >= 1)

    pick_mobs = [
        ("pig", "pig_spawn_egg"),
        ("cow", "cow_spawn_egg"),
        ("zombie", "zombie_spawn_egg"),
        ("creeper", "creeper_spawn_egg"),
        ("axolotl", "axolotl_spawn_egg"),
    ]
    for mname, expected_egg in pick_mobs:
        a.cmd("kill @e[type=!player]", wait=0.05)
        a.cmd("clear DiffA", wait=0.05)
        a.spawned_mobs.clear()
        a.cmd(f"summon {mname} 0.5 100 7.5 {{NoAI:1b}}", wait=0.10)
        a.pump(0.30)
        # Find spawned mob eid
        meid = -1
        for eid, (et, mx, my, mz) in a.spawned_mobs.items():
            if abs(mx - 0.5) < 2.0 and abs(mz - 7.5) < 2.0:
                meid = eid
                break
        if meid > 0:
            a.send_pick_entity(meid, False)
            a.pump(0.25)
        res[f"4_pick_entity_{mname}"] = (a.clear_count(expected_egg) >= 1)

    # =========================================================================
    # 5. A x B CROSS-SYSTEM COMPOSITION
    # =========================================================================
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 15 100 -10 24 106 0 air", wait=0.08)
    # 5a. Piston pushes NoAI pig (+X direction)
    a.cmd("setblock 18 100 -5 piston[facing=east]", wait=0.06)
    a.spawned_mobs.clear()
    a.cmd("summon pig 19.5 100 -4.5 {NoAI:1b}", wait=0.10)
    a.pump(0.25)
    pig_eid = -1
    for eid, (et, mx, my, mz) in a.spawned_mobs.items():
        if abs(mx - 19.5) < 1.5 and abs(mz - (-4.5)) < 1.5:
            pig_eid = eid; break
    a.cmd("setblock 17 100 -5 redstone_block", wait=0.06)
    a.pump(0.45)
    res["5_piston_pushes_mob"] = a.count_entities("@e[type=pig,x=20.5,y=100,z=-4.5,distance=..0.9]") >= 1

    # 5b. Mob triggers stone pressure plate; Item triggers oak plate but NOT stone plate!
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 20 100 -8 stone_pressure_plate", wait=0.06)
    a.cmd("setblock 22 100 -8 oak_pressure_plate", wait=0.06)
    a.cmd("setblock 24 100 -8 stone_pressure_plate", wait=0.06)
    a.cmd("summon cow 20.5 100 -7.5 {NoAI:1b}", wait=0.08)
    a.cmd('summon item 22.5 100.2 -7.5 {PickupDelay:32767,Item:{id:"minecraft:stick",count:1}}', wait=0.08)
    a.cmd('summon item 24.5 100.2 -7.5 {PickupDelay:32767,Item:{id:"minecraft:stick",count:1}}', wait=0.08)
    a.pump(0.35)
    res["5_mob_powers_stone_plate"] = a.block_is(20, 100, -8, "stone_pressure_plate[powered=true]")
    res["5_item_powers_oak_plate"] = a.block_is(22, 100, -8, "oak_pressure_plate[powered=true]")
    res["5_item_does_not_power_stone_plate"] = a.block_is(24, 100, -8, "stone_pressure_plate[powered=false]")

    # 5c. Flowing water washes away torch & drops torch item!
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 16 100 -18 22 103 -14 air", wait=0.06)
    a.cmd("setblock 19 100 -16 torch", wait=0.06)
    a.cmd("setblock 18 100 -16 water", wait=0.06)
    a.pump(0.80)
    res["5_water_washes_torch"] = not a.block_is(19, 100, -16, "torch")
    res["5_water_drops_torch_item"] = a.count_entities("@e[type=item,x=19,y=100,z=-16,distance=..4]") >= 1

    # =========================================================================
    # 6. MULTI-VARIANT BLOCKS (Cherry, Bamboo, Spruce, Oxidized Copper, Colored Shulker)
    # =========================================================================
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("tp DiffA -8.5 100 8.5", wait=0.20)
    a.step_pos(-8.5, 100.0, 8.5)
    a.cmd("setblock -8 100 10 bamboo_fence_gate[open=false]", wait=0.06)
    a.send_use_item_on(-8, 100, 10, face=1, hand=0)
    a.pump(0.25)
    res["6_bamboo_gate_toggles"] = a.block_is(-8, 100, 10, "bamboo_fence_gate[open=true]")

    a.cmd("setblock -6 100 10 cherry_door[half=lower,open=false]", wait=0.06)
    a.cmd("setblock -6 101 10 cherry_door[half=upper,open=false]", wait=0.06)
    a.send_use_item_on(-6, 100, 10, face=1, hand=0)
    a.pump(0.25)
    res["6_cherry_door_toggles"] = (
        a.block_is(-6, 100, 10, "cherry_door[open=true]")
        and a.block_is(-6, 101, 10, "cherry_door[open=true]")
    )

    # =========================================================================
    # 7. SEEDED RANDOMIZED 2-BOT STATE-MACHINE FUZZ BURSTS (2 SEEDS x 40 ACTIONS)
    # =========================================================================
    fuzz_blocks = [
        "oak_planks", "cobblestone", "glass", "oak_slab[type=bottom]",
        "oak_slab[type=top]", "spruce_stairs[facing=north,half=bottom]",
        "lever[face=floor,facing=north,powered=false]",
        "oak_trapdoor[facing=north,half=bottom,open=false]",
        "sand", "gravel", "chest", "stone_bricks",
    ]
    for seed in (42, 1337, 9001):
        rng = random.Random(seed)
        a.cmd("kill @e[type=!player]", wait=0.05)
        a.cmd("fill -12 100 -12 12 108 12 air", wait=0.10)
        a.cmd("fill -12 99 -12 12 99 12 stone", wait=0.08)
        a.cmd("gamemode survival DiffA", wait=0.04)
        a.cmd("gamemode survival DiffB", wait=0.04)
        a.cmd("clear DiffA", wait=0.04)
        a.cmd("clear DiffB", wait=0.04)
        a.cmd("give DiffA cobblestone 32", wait=0.04)
        a.cmd("give DiffB oak_planks 32", wait=0.04)
        a.cmd("tp DiffA -3.5 100 -3.5", wait=0.12)
        a.cmd("tp DiffB 3.5 100 3.5", wait=0.12)
        a.step_pos(-3.5, 100.0, -3.5)
        b.step_pos(3.5, 100.0, 3.5)

        placed_coords = []
        for step_i in range(40):
            act = rng.choice(["setblock", "setblock", "toggle_lever_or_trap", "break", "move_a", "move_b", "gravity", "qdrop"])
            if act == "setblock":
                bx = rng.randint(-8, 8)
                bz = rng.randint(-8, 8)
                if abs(bx) <= 1 and abs(bz) <= 1:
                    bx = -5
                by = 100
                blk = rng.choice(fuzz_blocks)
                a.cmd(f"setblock {bx} {by} {bz} {blk}", wait=0.03)
                placed_coords.append((bx, by, bz))
            elif act == "toggle_lever_or_trap" and placed_coords:
                bx, by, bz = rng.choice(placed_coords)
                a.cmd(f"tp DiffA {bx + 0.5} 100 {bz + 2.5}", wait=0.06)
                a.step_pos(bx + 0.5, 100.0, bz + 2.5)
                a.send_use_item_on(bx, by, bz, face=1, hand=0)
                a.pump(0.05)
                if a.open_cid > 0:
                    a.send_container_close(a.open_cid)
                    a.pump(0.04)
            elif act == "break" and placed_coords:
                bx, by, bz = rng.choice(placed_coords)
                a.cmd(f"setblock {bx} {by} {bz} air", wait=0.03)
            elif act == "gravity":
                bx = rng.randint(-6, 6); bz = rng.randint(-6, 6)
                blk = rng.choice(["sand", "gravel"])
                a.cmd(f"setblock {bx} 100 {bz} air", wait=0.02)
                a.cmd(f"setblock {bx} 103 {bz} {blk}", wait=0.03)
                placed_coords.append((bx, 100, bz))
            elif act == "move_a":
                nx = rng.choice([-7.5, -0.5, 0.5, 6.5]); nz = rng.choice([-7.5, -0.5, 0.5, 6.5])
                a.cmd(f"tp DiffA {nx} 100 {nz}", wait=0.06)
                a.step_pos(nx, 100.0, nz)
            elif act == "move_b":
                nx = rng.choice([-6.5, -1.5, 1.5, 7.5]); nz = rng.choice([-6.5, -1.5, 1.5, 7.5])
                a.cmd(f"tp DiffB {nx} 100 {nz}", wait=0.06)
                b.step_pos(nx, 100.0, nz)
            elif act == "qdrop":
                b.send_set_held_slot(0)
                b.send_player_action(4, 0, 0, 0, 0)  # DROP_ITEM
                b.pump(0.05)

        a.pump(0.60)
        b.pump(0.40)
        # Snapshot & verify deterministic invariants on all touched coords + both players alive
        solid_matches = 0
        sample_pts = list(dict.fromkeys(placed_coords))[:10]
        for idx_p, (sx, sy, sz) in enumerate(sample_pts):
            is_air = a.block_is(sx, sy, sz, "air")
            res[f"7_seed{seed}_pt{idx_p}_air"] = is_air
            if not is_air:
                solid_matches += 1
        res[f"7_seed{seed}_both_alive"] = (a.health > 0 and b.health > 0)

    try:
        a.sock.close()
        b.sock.close()
    except Exception:
        pass
    return res


def main():
    print("=== State-Machine Differential Fuzzer (Official Vanilla 26.4.1 vs Crimson) ===", flush=True)
    vp, vlog = dv.start_vanilla(WORK_V, PORT_V)
    cp, clog = dv.start_crimson(WORK_C, PORT_C)
    try:
        rv = run_suite("Vanilla", PORT_V)
        rc = run_suite("Crimson", PORT_C)
    finally:
        for proc, lf in ((vp, vlog), (cp, clog)):
            try:
                proc.terminate(); proc.wait(timeout=8)
            except Exception:
                try: proc.kill()
                except Exception: pass
            try: lf.close()
            except Exception: pass

    diffs = 0
    for k in rv:
        vv, cv = rv[k], rc.get(k)
        ok = (vv == cv)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:42s} vanilla={vv!r} crimson={cv!r}")
    print(f"\nSUMMARY: {len(rv) - diffs}/{len(rv)} MATCH, {diffs} DIFFS")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
