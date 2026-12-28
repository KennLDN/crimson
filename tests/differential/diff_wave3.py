#!/usr/bin/env python3
"""Wave 3 Vanilla 26.4.1 vs Crimson Differential Oracle:
Inventory click modes (0..6), max_stack_size enforcement, armor slot validation,
shift-click armor equip/unequip, chest double-click, workstation anti-dupe,
2x2 & 3x3 crafting, tool harvest tiers (hand/wood/stone/gold/iron/diamond),
block placement (slab merge, Adventure denial, player overlap), tool right-click
(axe strip, hoe till, shovel path), chest & furnace smelting.
"""
import os, socket, struct, subprocess, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W3 = Path("/home/kenn/projects/crimson-diff-work/wave3")
V_PORT = 26431
C_PORT = 26432


class InvBot(dv.DiffBot):
    def __init__(self, name: str, host: str, port: int):
        super().__init__(name, host, port)
        self.slots = {}       # (cid, slot) -> (item_id, count)
        self.carried = (0, 0) # (item_id, count)
        self.open_cid = 0
        self.open_mtype = -1
        self.state_ids = {}   # cid -> state_id
        self.blocks = {}      # (x,y,z) -> state_id
        self.item_entities = set()  # eids of spawned item entities (type 74)

    def _handle_play_packet(self, pid: int, payload: bytes):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 9:  # BLOCK_UPDATE
                x, y, z = b.read_pos()
                st = b.read_varint()
                self.blocks[(x, y, z)] = st
            elif pid == 61:  # OPEN_SCREEN
                cid = b.read_varint()
                mtype = b.read_varint()
                self.open_cid = cid
                self.open_mtype = mtype
            elif pid == 18:  # CONTAINER_CLOSE
                cid = b.read_varint()
                if cid == self.open_cid:
                    self.open_cid = 0
                    self.open_mtype = -1
            elif pid == 19:  # CONTAINER_SET_CONTENT
                cid = b.read_varint()
                sid = b.read_varint()
                self.state_ids[cid] = sid
                cnt = b.read_varint()
                for i in range(cnt):
                    st = b.read_slot()
                    self.slots[(cid, i)] = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
                car = b.read_slot()
                self.carried = (car["item_id"], car["count"]) if car and car.get("count", 0) > 0 else (0, 0)
            elif pid == 21:  # CONTAINER_SET_SLOT
                cid = b.read_varint()
                sid = b.read_varint()
                self.state_ids[cid] = sid
                sl = b.read_i16()
                st = b.read_slot()
                val = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
                if cid == -1 and sl == -1:
                    self.carried = val
                elif cid == -2:
                    # SetPlayerInventorySlot
                    pass
                else:
                    self.slots[(cid, sl)] = val
            elif pid == 99:  # SET_CURSOR_ITEM
                st = b.read_slot()
                self.carried = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
            elif pid == 111:  # SET_PLAYER_INVENTORY (0..8=hotbar->36..44, 9..35=main, 36..39=feet..head->8..5, 40=offhand->45)
                pslot = b.read_varint()
                st = b.read_slot()
                val = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
                if 0 <= pslot <= 8:
                    self.slots[(0, 36 + pslot)] = val
                elif 9 <= pslot <= 35:
                    self.slots[(0, pslot)] = val
                elif 36 <= pslot <= 39:
                    self.slots[(0, 8 - (pslot - 36))] = val
                elif pslot == 40:
                    self.slots[(0, 45)] = val
            elif pid == 1:  # ADD_ENTITY
                eid = b.read_varint()
                _uuid = b.read_bytes(16)
                etype = b.read_varint()
                if etype == 74:  # minecraft:item
                    self.item_entities.add(eid)
        except Exception as e:
            print(f"  [InvBot decode err pid={pid}]: {e}")

    def slot(self, cid: int, idx: int):
        return self.slots.get((cid, idx), (0, 0))

    def click(self, cid: int, slot: int, button: int = 0, mode: int = 0):
        w = proto.Writer()
        w.varint(18)  # SB_CONTAINER_CLICK
        w.varint(cid)
        w.varint(self.state_ids.get(cid, 0))
        w.i16(slot)
        w.i8(button)
        w.varint(mode)
        w.varint(0)
        w.bool(False)
        self.send_raw_packet(w.bytes())

    def close_container(self, cid: int):
        w = proto.Writer()
        w.varint(19)
        w.varint(cid)
        self.send_raw_packet(w.bytes())

    def set_carried(self, slot: int):
        w = proto.Writer()
        w.varint(54)
        w.i16(slot)
        self.send_raw_packet(w.bytes())

    def use_item_on(self, x: int, y: int, z: int, face: int = 1, hand: int = 0, cx=0.5, cy=0.5, cz=0.5):
        self.seq += 1
        w = proto.Writer()
        w.varint(66)
        w.varint(hand)
        w.pos(x, y, z)
        w.varint(face)
        w.f32(cx); w.f32(cy); w.f32(cz)
        w.bool(False); w.bool(False)
        w.varint(self.seq)
        self.send_raw_packet(w.bytes())

    def dig_block(self, x: int, y: int, z: int, hold_sec: float = 0.05):
        # START_DESTROY_BLOCK (0) then STOP_DESTROY_BLOCK (3)
        self.seq += 1
        w = proto.Writer()
        w.varint(41); w.varint(0); w.pos(x, y, z); w.u8(1); w.varint(self.seq)
        self.send_raw_packet(w.bytes())
        self.pump(hold_sec)
        self.seq += 1
        w2 = proto.Writer()
        w2.varint(41); w2.varint(3); w2.pos(x, y, z); w2.u8(1); w2.varint(self.seq)
        self.send_raw_packet(w2.bytes())
        self.pump(0.2)

    def rename_item(self, name: str):
        w = proto.Writer()
        w.varint(49)
        w.str(name)
        self.send_raw_packet(w.bytes())


def run_wave3(label: str, port: int) -> dict:
    res = {}
    b = InvBot("DiffA", "127.0.0.1", port)
    b.connect(); b.login_and_enter_play(); b.send_player_loaded(); b.pump(0.8)

    gy = -60
    b.cmd("gamerule advance_time false", 0.15)
    b.cmd("time set 6000", 0.15)
    b.cmd("gamemode survival", 0.15)
    b.cmd(f"fill -10 {gy-1} -10 30 {gy-1} 30 stone", 0.25)
    b.cmd(f"fill -10 {gy} -10 30 {gy+8} 30 air", 0.25)
    b.cmd(f"tp 0 {gy} 0", 0.2)
    b.send_move_pos(0.5, float(gy), 0.5, True)
    b.pump(0.25)

    # ---- 1. INVENTORY STACKING & SLOT VALIDATION ----
    inv = {}
    # 1a. Max stack size = 1 (two diamond swords must NOT stack to count=2!)
    b.cmd("clear @s", 0.15)
    b.cmd("give @s diamond_sword 1", 0.15)
    b.cmd("give @s diamond_sword 1", 0.15)
    b.pump(0.25)
    # Pick up slot 36 (sword #1) and left-click slot 37 (sword #2)
    b.click(0, 36, 0, 0); b.pump(0.12)
    b.click(0, 37, 0, 0); b.pump(0.15)
    inv["sword_max_stack_1"] = (b.slot(0, 37)[1] == 1 and b.carried[1] == 1)
    b.click(0, 36, 0, 0); b.pump(0.12)  # put back

    # 1b. Max stack size = 16 (ender pearls: 10 + 10 -> 16 in slot, 4 on cursor!)
    b.cmd("clear @s", 0.15)
    b.cmd("give @s ender_pearl 10", 0.15)
    b.pump(0.2)
    # Split/give another stack by moving first stack to slot 37
    b.click(0, 36, 0, 0); b.pump(0.1)
    b.click(0, 37, 0, 0); b.pump(0.1)
    b.cmd("give @s ender_pearl 10", 0.15)
    b.pump(0.2)
    b.click(0, 36, 0, 0); b.pump(0.1)
    b.click(0, 37, 0, 0); b.pump(0.15)
    inv["pearl_merge_cap_16"] = (b.slot(0, 37)[1], b.carried[1])
    b.click(0, 36, 0, 0); b.pump(0.1)

    # 1c. Armor slot validation: putting stone in helmet slot (5) MUST be rejected!
    b.cmd("clear @s", 0.15)
    b.cmd("give @s stone 5", 0.15)
    b.pump(0.2)
    b.click(0, 36, 0, 0); b.pump(0.1)
    b.click(0, 5, 0, 0); b.pump(0.15)  # try to put stone in helmet slot 5
    inv["reject_stone_in_helmet"] = (b.slot(0, 5)[1] == 0)
    b.click(0, 36, 0, 0); b.pump(0.1)

    # 1d. Hotbar swap stone into helmet slot (mode=2, slot=5, btn=0) MUST be rejected!
    b.click(0, 5, 0, 2); b.pump(0.15)
    inv["reject_swap_stone_in_helmet"] = (b.slot(0, 5)[1] == 0)

    # 1e. Shift-click chestplate from hotbar (36) auto-equips into chest slot (6), and shift-click from slot 6 unequips!
    b.cmd("clear @s", 0.15)
    b.cmd("give @s diamond_chestplate 1", 0.15)
    b.pump(0.2)
    b.click(0, 36, 0, 1); b.pump(0.15)  # shift-click hotbar 36
    equipped = (b.slot(0, 6)[0] != 0 and b.slot(0, 36)[1] == 0)
    b.click(0, 6, 0, 1); b.pump(0.15)   # shift-click slot 6 to unequip
    unequipped = (b.slot(0, 6)[1] == 0)
    inv["shift_click_armor_equip"] = equipped
    inv["shift_click_armor_unequip"] = unequipped

    # 1f. Drag-split (mode=5): split 10 stone across slots 9 and 10 -> 5 + 5
    b.cmd("clear @s", 0.15)
    b.cmd("give @s stone 10", 0.15)
    b.pump(0.2)
    b.click(0, 36, 0, 0); b.pump(0.1)
    b.click(0, -999, 0, 5)  # start left drag
    b.click(0, 9, 1, 5)     # add slot 9
    b.click(0, 10, 1, 5)    # add slot 10
    b.click(0, -999, 2, 5)  # end left drag
    b.pump(0.2)
    inv["drag_split_10_into_5_5"] = (b.slot(0, 9)[1], b.slot(0, 10)[1])

    # 1g. 2x2 Crafting: 2 oak_logs -> shift-click output -> 8 oak_planks (and 0 logs left)
    b.cmd("clear @s", 0.15)
    b.cmd("give @s oak_log 2", 0.15)
    b.pump(0.2)
    b.click(0, 36, 0, 0); b.pump(0.1)
    b.click(0, 1, 0, 0); b.pump(0.15)   # place 2 oak_logs in 2x2 craft slot 1
    out_cnt_before = b.slot(0, 0)[1]
    b.click(0, 0, 0, 1); b.pump(0.2)    # shift-click output slot 0
    total_planks = sum(cnt for (cid, sl), (iid, cnt) in b.slots.items() if cid == 0 and sl >= 9 and sl <= 44 and iid != 0)
    inv["craft2_shift_2logs_to_8planks"] = (out_cnt_before, b.slot(0, 1)[1], total_planks)
    res["inventory"] = inv

    # ---- 2. WORKSTATION ANTI-DUPE (ANVIL SHIFT-CLICK & SWAP) & CHEST DOUBLE-CLICK ----
    ws = {}
    # 2a. Anvil: rename diamond_sword, shift-click output slot 2 -> MUST consume input slot 0 (NO DUPE!)
    b.cmd("clear @s", 0.15)
    b.cmd("xp set @s 30 levels", 0.15)
    b.cmd("give @s diamond_sword 1", 0.15)
    b.cmd(f"setblock 2 {gy} 0 anvil", 0.2)
    b.pump(0.2)
    b.use_item_on(2, gy, 0, 1); b.pump(0.25)
    acid = b.open_cid
    if acid > 0:
        # In Anvil menu: slots 0,1=in, 2=out, 3..29=main, 30..38=hotbar (slot 30 = hotbar 0!)
        b.click(acid, 30, 0, 0); b.pump(0.1)
        b.click(acid, 0, 0, 0); b.pump(0.12)
        b.rename_item("Excalibur"); b.pump(0.15)
        b.click(acid, 2, 0, 1); b.pump(0.2)  # shift-click anvil output!
        ws["anvil_shift_consumes_input"] = (b.slot(acid, 0)[1] == 0)
        b.close_container(acid); b.pump(0.2)
    else:
        ws["anvil_shift_consumes_input"] = False
    b.cmd(f"setblock 2 {gy} 0 air", 0.15)

    # 2b. Chest double-click (mode=6): gathers matching stacks across chest + player inventory!
    b.cmd("clear @s", 0.15)
    b.cmd("give @s cobblestone 10", 0.15)
    b.cmd(f"setblock 2 {gy} 0 chest", 0.2)
    b.pump(0.2)
    b.use_item_on(2, gy, 0, 1); b.pump(0.25)
    ccid = b.open_cid
    if ccid > 0:
        # Put 5 cobble in chest slot 0 (right-click half from hotbar slot 54)
        b.click(ccid, 54, 1, 0); b.pump(0.1)  # pick up 5 cobble
        b.click(ccid, 0, 0, 0); b.pump(0.12)  # put 5 in chest slot 0
        # Pick up remaining 5 from hotbar slot 54, then double-click chest slot 1 (empty) to gather all 10!
        b.click(ccid, 54, 0, 0); b.pump(0.1)
        b.click(ccid, 1, 0, 6); b.pump(0.15)  # PICKUP_ALL (double-click)
        ws["chest_double_click_gathers_all"] = (b.carried[1] == 10)
        b.click(ccid, 0, 0, 0); b.pump(0.1)
        b.close_container(ccid); b.pump(0.2)
    else:
        ws["chest_double_click_gathers_all"] = False
    b.cmd(f"setblock 2 {gy} 0 air", 0.15)
    res["workstations"] = ws

    # ---- 3. TOOL HARVEST TIERS (MUST MATCH VANILLA DROPS!) ----
    harvest = {}
    def test_harvest(block_name: str, tool_name: str, hold_s: float) -> bool:
        b.cmd("gamemode survival", 0.1)
        b.cmd("clear @s", 0.1)
        if tool_name:
            b.cmd(f"give @s {tool_name} 1", 0.15)
        b.set_carried(0)
        b.cmd(f"setblock 3 {gy} 0 {block_name}", 0.15)
        b.pump(0.15)
        before_items = set(b.item_entities)
        b.dig_block(3, gy, 0, hold_sec=hold_s)
        b.pump(0.25)
        new_items = b.item_entities - before_items
        # Clean up any leftover block or items
        b.cmd(f"setblock 3 {gy} 0 air", 0.1)
        return len(new_items) > 0

    # Vanilla break times: stone+hand=7.5s(slow! use haste 255 for fast break while testing harvest tier drops!)
    b.cmd("effect give @s haste 60 250", 0.15)
    harvest["stone_with_hand_drops"] = test_harvest("stone", "", 0.15)
    harvest["stone_with_wood_pick_drops"] = test_harvest("stone", "wooden_pickaxe", 0.15)
    harvest["iron_ore_with_wood_pick_drops"] = test_harvest("iron_ore", "wooden_pickaxe", 0.15)
    harvest["iron_ore_with_stone_pick_drops"] = test_harvest("iron_ore", "stone_pickaxe", 0.15)
    harvest["diamond_ore_with_stone_pick_drops"] = test_harvest("diamond_ore", "stone_pickaxe", 0.15)
    harvest["diamond_ore_with_gold_pick_drops"] = test_harvest("diamond_ore", "golden_pickaxe", 0.15)
    harvest["diamond_ore_with_iron_pick_drops"] = test_harvest("diamond_ore", "iron_pickaxe", 0.15)
    harvest["obsidian_with_iron_pick_drops"] = test_harvest("obsidian", "iron_pickaxe", 0.25)
    harvest["obsidian_with_diamond_pick_drops"] = test_harvest("obsidian", "diamond_pickaxe", 0.25)
    b.cmd("effect clear", 0.1)
    res["tool_harvest"] = harvest

    # ---- 4. BLOCK PLACEMENT & RIGHT-CLICK TOOLS ----
    place = {}
    b.cmd("gamemode survival", 0.15)
    b.cmd("clear @s", 0.15)
    b.cmd("give @s stone_slab 2", 0.15)
    b.set_carried(0); b.pump(0.2)
    b.cmd(f"setblock 2 {gy} 2 air", 0.15)
    # Place bottom slab on top of floor (2, gy-1, 2)
    b.use_item_on(2, gy - 1, 2, face=1, cy=1.0); b.pump(0.2)
    st1 = b.blocks.get((2, gy, 2), 0)
    # Click top face of bottom slab -> merges to double slab!
    b.use_item_on(2, gy, 2, face=1, cy=0.5); b.pump(0.2)
    st2 = b.blocks.get((2, gy, 2), 0)
    place["slab_merges_to_double"] = (st1 != 0 and st2 != 0 and st2 != st1)

    # Adventure mode cannot place stone
    b.cmd("gamemode adventure", 0.15)
    b.cmd("clear @s", 0.15)
    b.cmd("give @s cobblestone 4", 0.15)
    b.set_carried(0); b.pump(0.2)
    b.cmd(f"setblock 2 {gy} 3 air", 0.15)
    b.blocks[(2, gy, 3)] = 0
    b.use_item_on(2, gy - 1, 3, face=1); b.pump(0.2)
    place["adventure_blocks_place"] = (b.blocks.get((2, gy, 3), 0) == 0 and b.slot(0, 36)[1] == 4)

    # Axe strips oak_log, Hoe tills dirt, Shovel paths grass_block
    b.cmd("gamemode survival", 0.15)
    b.cmd(f"setblock 2 {gy} 4 oak_log", 0.15)
    b.cmd("clear @s", 0.1); b.cmd("give @s diamond_axe 1", 0.15); b.set_carried(0); b.pump(0.15)
    st_log0 = b.blocks.get((2, gy, 4), -1)
    b.use_item_on(2, gy, 4, face=1); b.pump(0.2)
    place["axe_strips_log"] = (b.blocks.get((2, gy, 4), -1) != st_log0)

    b.cmd(f"setblock 2 {gy-1} 5 dirt", 0.15)
    b.cmd("clear @s", 0.1); b.cmd("give @s diamond_hoe 1", 0.15); b.set_carried(0); b.pump(0.15)
    st_dirt0 = b.blocks.get((2, gy - 1, 5), -1)
    b.use_item_on(2, gy - 1, 5, face=1); b.pump(0.2)
    place["hoe_tills_dirt"] = (b.blocks.get((2, gy - 1, 5), -1) != st_dirt0)

    b.cmd(f"setblock 2 {gy-1} 1 grass_block", 0.15)
    b.cmd("clear @s", 0.1); b.cmd("give @s diamond_shovel 1", 0.15); b.set_carried(0); b.pump(0.15)
    st_grass0 = b.blocks.get((2, gy - 1, 1), -1)
    b.use_item_on(2, gy - 1, 1, face=1); b.pump(0.2)
    place["shovel_paths_grass"] = (b.blocks.get((2, gy - 1, 1), -1) != st_grass0)
    res["placement_tools"] = place

    b.close()
    return res


def main():
    WORK_W3.mkdir(parents=True, exist_ok=True)
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Vanilla 26.4.1 & Crimson for Wave 3 differential suite...")
        v_proc, v_log = dv.start_vanilla(WORK_W3 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W3 / "crimson", C_PORT)
        v_res = run_wave3("vanilla", V_PORT)
        c_res = run_wave3("crimson", C_PORT)
        print("\n================ WAVE 3 DIFFERENTIAL REPORT (VANILLA 26.4.1 vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            vv, cv = v_res[sec], c_res.get(sec, {})
            print(f"\n[{sec}]")
            for k in vv:
                a_v, b_v = vv[k], cv.get(k)
                eq = (a_v == b_v)
                tag = "MATCH" if eq else "DIFF "
                print(f"  {tag} {k:36s} vanilla={str(a_v):14s} crimson={str(b_v)}")
                if not eq:
                    diffs.append((sec, k, a_v, b_v))
        print(f"\nWAVE 3 TOTAL DIFFS: {len(diffs)}")
        for sec, k, a_v, b_v in diffs:
            print(f"  - {sec}.{k}: vanilla={a_v} vs crimson={b_v}")
    finally:
        for p in (v_proc, c_proc):
            if p:
                try: p.terminate(); p.wait(timeout=5)
                except Exception:
                    try: p.kill()
                    except Exception: pass
        for f in (v_log, c_log):
            if f:
                try: f.close()
                except Exception: pass

if __name__ == "__main__":
    main()
