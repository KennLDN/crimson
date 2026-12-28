#!/usr/bin/env python3
"""Differential Matrix 6: Inventory Click Modes, Cross-Chunk Seams & Block Placement/Waterlogging
vs Official Vanilla 26.4.1."""
import os, sys, time, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m6_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m6_c")
PORT_V = 26391
PORT_C = 26392


class M6Bot(dv.DiffBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.m6_cid = 0
        self.m6_state_id = 0
        self.inv_state_id = 0
        self.m6_slots = {}
        self.m6_inv = {}

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:
                b = ep.Buf(pl)
                self.m6_cid = b.read_varint()
                self.m6_slots = {}
            elif pid == 18:
                self.m6_cid = 0
            elif pid == 19:
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint(); n = b.read_varint()
                slots = {}
                for i in range(n):
                    cnt = b.read_varint()
                    if cnt > 0:
                        iid = b.read_varint()
                        na = b.read_varint(); nr = b.read_varint()
                        slots[i] = (iid, cnt)
                        if na > 0 or nr > 0: break
                    else:
                        slots[i] = (0, 0)
                if cid == 0:
                    self.inv_state_id = sid
                    self.m6_inv = slots
                elif cid == self.m6_cid:
                    self.m6_state_id = sid
                    self.m6_slots = slots
            elif pid == 21:
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint(); slot = b.read_i16()
                cnt = b.read_varint()
                iid = b.read_varint() if cnt > 0 else 0
                if cid == 0:
                    self.inv_state_id = sid
                    self.m6_inv[slot] = (iid, cnt)
                elif cid == self.m6_cid:
                    self.m6_state_id = sid
                    self.m6_slots[slot] = (iid, cnt)
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def cmd(self, text, wait=0.1):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="m6"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999", wait=0.04)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.14)
        return self.scores.get((self.username, obj), -999)

    def block_is(self, x, y, z, pred):
        return self.score_of(f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} m6 1") == 1

    def clear_count(self, pred):
        return self.score_of(f"execute store result score {self.username} m6 run clear {self.username} {pred} 0")

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} m6 if entity {sel}")

    def click(self, cid, slot, button=0, mode=0):
        sid = self.inv_state_id if cid == 0 else self.m6_state_id
        self.send_container_click(cid, slot, button=button, mode=mode, state_id=sid)
        self.send_client_tick_end()

    def use_block(self, x, y, z, face=1, hand=0):
        self.send_use_item_on(x, y, z, face=face, hand=hand)
        self.send_client_tick_end()


def run_matrix(port, label):
    a = M6Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m6 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m6", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.04)
    a.cmd("gamerule do_mob_spawning false", wait=0.04)
    a.cmd("gamerule advance_time false", wait=0.04)
    a.cmd("gamerule advance_weather false", wait=0.04)
    a.cmd("weather clear", wait=0.04)
    a.cmd("time set 6000", wait=0.04)
    a.cmd("difficulty normal", wait=0.04)
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("fill 0 99 0 40 99 40 stone", wait=0.12)
    a.cmd("fill 0 100 0 40 116 40 air", wait=0.12)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.06)
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.pump(0.15)

    res = {}

    # === 1. INVENTORY CLICK MODES & CRAFTING REMAINDERS ===
    s1 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.04)

    # 1a. Click outside window (slot=-999): pickup 5 diamonds, right-click -999 drops 1, left-click -999 drops rest (4)!
    a.cmd("item replace entity DiffA hotbar.0 with diamond 5", wait=0.06)
    a.click(0, 36, button=0, mode=0); a.pump(0.08)    # pick up 5 to cursor
    a.click(0, -999, button=1, mode=0); a.pump(0.1)  # drop 1 outside window
    a.click(0, 36, button=0, mode=0); a.pump(0.08)   # put remaining 4 back in hotbar.0
    s1["outside_click_r_drops_1"] = (a.clear_count("diamond") == 4)
    a.click(0, 36, button=0, mode=0); a.pump(0.08)   # pick up 4
    a.click(0, -999, button=0, mode=0); a.pump(0.1)  # drop all 4 outside window
    s1["outside_click_l_drops_all"] = (a.clear_count("diamond") == 0)
    a.cmd("kill @e[type=item]", wait=0.05); a.cmd("clear DiffA", wait=0.04)

    # 1b. SWAP mode=2 with hotbar (button=1) and offhand (button=40)
    a.cmd("item replace entity DiffA hotbar.0 with emerald 3", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.1 with gold_ingot 2", wait=0.05)
    a.click(0, 36, button=1, mode=2); a.pump(0.1)    # swap hotbar.0 <-> hotbar.1
    s1["swap_hotbar_moved_emerald"] = (a.m6_inv.get(37, (0, 0))[1] == 3)
    a.click(0, 37, button=40, mode=2); a.pump(0.1)   # swap hotbar.1 <-> offhand (slot 45)
    s1["swap_offhand_f_key"] = (a.m6_inv.get(45, (0, 0))[1] == 3)
    a.cmd("clear DiffA", wait=0.04)

    # 1c. THROW mode=4 inside inventory (button=0 drops 1, button=1 drops full stack)
    a.cmd("item replace entity DiffA hotbar.0 with iron_ingot 6", wait=0.05)
    a.click(0, 36, button=0, mode=4); a.pump(0.1)
    s1["throw_q_drops_1"] = (a.clear_count("iron_ingot") == 5)
    a.click(0, 36, button=1, mode=4); a.pump(0.1)
    s1["throw_ctrl_q_drops_stack"] = (a.clear_count("iron_ingot") == 0)
    a.cmd("kill @e[type=item]", wait=0.05); a.cmd("clear DiffA", wait=0.04)

    # 1d. QUICK_CRAFT mode=5 drag-split (left-drag 6 cobblestone across 3 slots -> 2 each!)
    a.cmd("item replace entity DiffA hotbar.0 with cobblestone 6", wait=0.05)
    a.click(0, 36, button=0, mode=0); a.pump(0.08)   # pick up 6
    a.click(0, -999, button=0, mode=5); a.pump(0.05) # start left drag
    a.click(0, 37, button=1, mode=5); a.pump(0.05)   # add slot 37
    a.click(0, 38, button=1, mode=5); a.pump(0.05)   # add slot 38
    a.click(0, 39, button=1, mode=5); a.pump(0.05)   # add slot 39
    a.click(0, -999, button=2, mode=5); a.pump(0.12) # end left drag
    s1["drag_split_6_across_3"] = (
        a.m6_inv.get(37, (0, 0))[1] == 2
        and a.m6_inv.get(38, (0, 0))[1] == 2
        and a.m6_inv.get(39, (0, 0))[1] == 2
    )

    # 1e. PICKUP_ALL mode=6 (double-click gathers all 3 stacks of 2 back into cursor -> put in slot 36 = 6!)
    a.click(0, 37, button=0, mode=0); a.pump(0.08)   # pick up 2
    a.click(0, 36, button=0, mode=6); a.pump(0.1)    # PICKUP_ALL gathers other 4 -> 6 on cursor
    a.click(0, 36, button=0, mode=0); a.pump(0.1)    # place 6 into slot 36
    s1["pickup_all_gathered_6"] = (a.m6_inv.get(36, (0, 0))[1] == 6)
    a.cmd("clear DiffA", wait=0.04)

    # 1f. Shift-click crafting max stack (4 oak_log -> 16 oak_planks in ONE shift-click!)
    a.cmd("item replace entity DiffA hotbar.0 with oak_log 4", wait=0.05)
    a.click(0, 36, button=0, mode=0); a.pump(0.06)
    a.click(0, 1, button=0, mode=0); a.pump(0.08)    # place 4 oak_log in 2x2 craft slot 1
    a.click(0, 0, button=0, mode=1); a.pump(0.15)    # shift-click craft output slot 0!
    s1["shift_craft_all_16_planks"] = (a.clear_count("oak_planks") == 16 and a.clear_count("oak_log") == 0)
    a.cmd("clear DiffA", wait=0.04)

    # 1g. Crafting container remainder: Cake (3 milk_bucket + 2 sugar + 1 egg + 3 wheat) leaves 3 empty buckets!
    a.cmd("setblock 12 100 10 crafting_table", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with milk_bucket 1", wait=0.03)
    a.cmd("item replace entity DiffA hotbar.1 with milk_bucket 1", wait=0.03)
    a.cmd("item replace entity DiffA hotbar.2 with milk_bucket 1", wait=0.03)
    a.cmd("item replace entity DiffA hotbar.3 with sugar 2", wait=0.03)
    a.cmd("item replace entity DiffA hotbar.4 with egg 1", wait=0.03)
    a.cmd("item replace entity DiffA hotbar.5 with wheat 3", wait=0.04)
    a.m6_cid = 0
    a.use_block(12, 100, 10, face=1); a.pump(0.25)
    cid = a.m6_cid
    if cid > 0:
        # Crafting table: 0=out, 1..9=3x3, 10..36=inv, 37..45=hotbar
        # Top row (1,2,3): 3 milk_bucket
        for hb, cs in [(37, 1), (38, 2), (39, 3)]:
            a.click(cid, hb, 0, 0); a.pump(0.04); a.click(cid, cs, 0, 0); a.pump(0.04)
        # Middle row (4,6): sugar, (5): egg
        a.click(cid, 40, 0, 0); a.pump(0.04); a.click(cid, 4, 1, 0); a.pump(0.04); a.click(cid, 6, 1, 0); a.pump(0.04)
        a.click(cid, 41, 0, 0); a.pump(0.04); a.click(cid, 5, 0, 0); a.pump(0.04)
        # Bottom row (7,8,9): wheat
        a.click(cid, 42, 0, 0); a.pump(0.04)
        for cs in (7, 8, 9):
            a.click(cid, cs, 1, 0); a.pump(0.04)
        a.pump(0.1)
        a.click(cid, 0, 0, 1); a.pump(0.15)  # shift-click cake!
        a.send_container_close(cid); a.pump(0.2)
    s1["cake_crafted"] = (a.clear_count("cake") == 1)
    s1["cake_returned_3_empty_buckets"] = (a.clear_count("bucket") == 3)
    a.cmd("kill @e[type=item]", wait=0.04); a.cmd("clear DiffA", wait=0.04)

    res["1_inventory_and_crafting"] = s1

    # === 2. CROSS-CHUNK BOUNDARY SEAMS (x=15 -> x=16) ===
    s2 = {}
    a.cmd("gamemode creative DiffA", wait=0.04)
    # 2a. Redstone wire across chunk border (15 -> 16) powers lamp at 17
    a.cmd("setblock 17 100 18 redstone_lamp", wait=0.04)
    a.cmd("setblock 15 100 18 redstone_wire[east=side,west=side]", wait=0.04)
    a.cmd("setblock 16 100 18 redstone_wire[east=side,west=side]", wait=0.04)
    a.cmd("setblock 14 100 18 redstone_block", wait=0.25)
    s2["seam_wire_lights_lamp"] = a.block_is(17, 100, 18, "redstone_lamp[lit=true]")
    a.cmd("fill 14 100 18 17 100 18 air", wait=0.04)

    # 2b. Sticky piston at x=15 pushes gold block from x=16 to x=17 and pulls it back across seam!
    a.cmd("setblock 15 100 22 sticky_piston[facing=east]", wait=0.04)
    a.cmd("setblock 16 100 22 gold_block", wait=0.04)
    a.cmd("setblock 14 100 22 redstone_block", wait=0.3)
    s2["seam_piston_pushes_into_x17"] = a.block_is(17, 100, 22, "gold_block")
    a.cmd("setblock 14 100 22 air", wait=0.3)
    s2["seam_piston_pulls_back_to_x16"] = a.block_is(16, 100, 22, "gold_block")
    a.cmd("fill 14 100 22 18 100 22 air", wait=0.04)

    # 2c. Water at x=15 flows across seam into x=16
    a.cmd("setblock 15 100 26 water", wait=0.45)
    s2["seam_water_flows_to_x16"] = a.block_is(16, 100, 26, "water")
    a.cmd("fill 13 100 24 19 100 28 air", wait=0.1)

    # 2d. TNT at x=15.5 blows up dirt across seam at x=16
    a.cmd("setblock 16 100 32 dirt", wait=0.04)
    a.cmd("summon tnt 15.5 100.2 32.5 {fuse:10s}", wait=0.05)
    a.pump(1.1)
    s2["seam_tnt_destroys_x16_dirt"] = a.block_is(16, 100, 32, "air")

    res["2_cross_chunk_seams"] = s2

    # === 3. BLOCK AUTO-CONNECT, DOUBLE CHESTS & WATERLOGGING ===
    s3 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 25.5 100.0 12.5", wait=0.06)
    a.send_move_pos_rot(25.5, 100.0, 12.5, 0.0, 35.0, True); a.send_client_tick_end()

    # 3a. Placing 2 chests side by side forms double chest (left/right); sneak-placing stays single!
    a.cmd("item replace entity DiffA hotbar.0 with chest 4", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.use_block(25, 99, 14, face=1); a.pump(0.15)
    a.use_block(26, 99, 14, face=1); a.pump(0.15)
    s3["adjacent_chests_form_double"] = (
        (a.block_is(25, 100, 14, "chest[type=left]") and a.block_is(26, 100, 14, "chest[type=right]"))
        or (a.block_is(25, 100, 14, "chest[type=right]") and a.block_is(26, 100, 14, "chest[type=left]"))
    )
    # Sneak-place 3rd chest next to (26,100,14) -> must stay single!
    a.send_player_command(0)  # PRESS_SHIFT_KEY? Wait: let's use player_input shift flag or check!
    # In MC 26.4.1, shift is PlayerInput bit 5 (0x20)
    a.send_player_input(0x20); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(27, 99, 14, face=1); a.pump(0.15)
    a.send_player_input(0x00); a.send_client_tick_end(); a.pump(0.05)
    s3["sneak_chest_stays_single"] = a.block_is(27, 100, 14, "chest[type=single]")
    a.cmd("fill 24 100 13 28 100 15 air", wait=0.05)

    # 3b. Fences auto-connect east/west when placed adjacent
    a.cmd("item replace entity DiffA hotbar.0 with oak_fence 2", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.use_block(25, 99, 14, face=1); a.pump(0.12)
    a.use_block(26, 99, 14, face=1); a.pump(0.12)
    s3["fences_auto_connect"] = (a.block_is(25, 100, 14, "oak_fence[east=true]") and a.block_is(26, 100, 14, "oak_fence[west=true]"))
    a.cmd("fill 24 100 13 28 100 15 air", wait=0.05)

    # 3c. Waterlogging oak_slab with water_bucket & scooping back out with empty bucket!
    a.cmd("tp DiffA 25.5 100.0 16.0", wait=0.05)
    a.send_move_pos_rot(25.5, 100.0, 16.0, 180.0, 42.0, True); a.send_client_tick_end()
    a.cmd("setblock 25 100 14 oak_slab[type=bottom,waterlogged=false]", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with water_bucket 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    a.use_block(25, 100, 14, face=1)
    a.send_use_item(hand=0, yaw=180.0, pitch=42.0); a.send_client_tick_end()
    a.pump(0.25)
    s3["water_bucket_waterlogs_slab"] = a.block_is(25, 100, 14, "oak_slab[waterlogged=true]")
    s3["waterlog_returns_empty_bucket"] = (a.clear_count("bucket") == 1)
    # Scoop water back out of waterlogged slab!
    a.use_block(25, 100, 14, face=1)
    a.send_use_item(hand=0, yaw=180.0, pitch=42.0); a.send_client_tick_end()
    a.pump(0.25)
    s3["empty_bucket_unwaterlogs_slab"] = a.block_is(25, 100, 14, "oak_slab[waterlogged=false]")
    s3["unwaterlog_returns_water_bucket"] = (a.clear_count("water_bucket") == 1)
    a.cmd("fill 20 100 10 38 100 18 air", wait=0.1)

    # 3d. Lava spreads 3 blocks in Overworld (stays within 3) vs >4 blocks in The Nether!
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("fill 30 100 14 38 100 14 air", wait=0.04)
    a.cmd("fill 30 100 13 38 100 13 stone", wait=0.04)
    a.cmd("fill 30 100 15 38 100 15 stone", wait=0.04)
    a.cmd("setblock 30 100 14 lava", wait=0.05)
    a.pump(6.5)  # 30t per step -> 3 steps = 4.5s
    s3["overworld_lava_reaches_3"] = a.block_is(33, 100, 14, "lava")
    s3["overworld_lava_stops_before_4"] = a.block_is(34, 100, 14, "air")

    res["3_placement_autoconnect_waterlog"] = s3

    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 6...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 6 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 6 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            p.terminate()
            try: p.wait(timeout=5)
            except Exception: p.kill()
        v_log.close(); c_log.close()

    total = 0; diffs = 0
    print("\n================ MATRIX 6: INVENTORY, CHUNK SEAMS & WATERLOGGING (VANILLA vs CRIMSON) ================")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]; cv = rc[sec][k]
            total += 1
            eq = (vv == cv)
            tag = "MATCH" if eq else "DIFF "
            if not eq: diffs += 1
            print(f"  {tag} | {k:38s} | vanilla={str(vv):10s} | crimson={str(cv):10s}")
    print(f"\nMATRIX 6 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(1 if diffs else 0)


if __name__ == "__main__":
    main()
