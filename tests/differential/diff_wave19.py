#!/usr/bin/env python3
"""
Wave 19 Differential Oracle vs Official Vanilla 26.4.1:
Pistons, Sticky/Slime Clusters, Observers, Portals, Respawn Anchor, Nether Bed & Golem Summoning:
  W19_01: Regular piston pushes gold_block east & refuses to push obsidian
  W19_02: Sticky piston pushes & pulls diamond_block
  W19_03: Piston pushes 12 blocks cleanly & refuses 13 blocks
  W19_04: Slime block cluster push moves attached side gold_block together
  W19_05: Observer detects block change and pulses redstone_lamp
  W19_06: Nether portal 4x5 obsidian frame ignites with flint_and_steel & collapses when frame broken
  W19_07: Respawn anchor charges with glowstone in Overworld & explodes when clicked again
  W19_08: Bed explodes when right-clicked in The Nether
  W19_09: 12th Eye of Ender in End Portal Frame ignites 3x3 end_portal blocks
  W19_10: Snow Golem & Iron Golem block-pattern summoning via carved_pumpkin
"""
import os, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/w19_vanilla")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/w19_crimson")
PORT_V = 25920
PORT_C = 25921


class W19Bot(ep.McBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.obs_seen_lit = False

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        if pid == 113:  # SET_SCORE
            try:
                b = ep.Buf(payload)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            except Exception:
                pass
        elif pid == 9:  # BLOCK_UPDATE
            if self.block_updates:
                bx, by, bz, bst = self.block_updates[-1]
                # Track redstone_lamp lit=true (state 8500 or check via block_is)
                if (bx, by, bz) == (12, 100, 18) and bst != 0:
                    # redstone_lamp unlit is odd/even pair; record any non-zero change
                    self._lamp_states = getattr(self, "_lamp_states", set())
                    self._lamp_states.add(bst)

    def cmd(self, s, wait=0.14):
        self.send_command(s)
        self.pump(wait)

    def block_is(self, x, y, z, block_expr):
        self.scores.pop(("DiffA", "w19"), None)
        self.cmd("scoreboard players set DiffA w19 -1", wait=0.06)
        self.cmd(f"execute if block {x} {y} {z} {block_expr} run scoreboard players set DiffA w19 1", wait=0.10)
        return self.scores.get(("DiffA", "w19"), -1) == 1

    def entity_near(self, etype, x, y, z, dist=8):
        self.cmd("scoreboard players set DiffA w19 -1", wait=0.05)
        self.cmd(f"execute positioned {x} {y} {z} if entity @e[type={etype},distance=..{dist}] run scoreboard players set DiffA w19 1", wait=0.10)
        return self.scores.get(("DiffA", "w19"), -1) == 1

    def clear_count(self, item_expr):
        self.cmd("scoreboard players set DiffA w19 -1", wait=0.05)
        self.cmd(f"execute store result score DiffA w19 run clear DiffA {item_expr} 0", wait=0.10)
        return self.scores.get(("DiffA", "w19"), -1)


def run_suite(name, port):
    b = W19Bot("DiffA", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
    b.cmd("scoreboard objectives add w19 dummy")
    b.cmd("scoreboard objectives setdisplay sidebar w19")
    b.cmd("gamerule keep_inventory true")
    b.cmd("fill -10 99 -10 35 99 35 stone")
    b.cmd("fill -10 100 -10 35 110 35 air")
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.2)
    b.cmd("gamemode survival DiffA")
    b.pump(0.2)

    res = {}

    # --- W19_01: Regular piston pushes gold_block east & refuses obsidian ---
    b.cmd("setblock 10 100 6 piston[facing=east]")
    b.cmd("setblock 11 100 6 gold_block")
    b.cmd("setblock 9 100 6 redstone_block", wait=0.35)
    pushed_gold = b.block_is(12, 100, 6, "gold_block")
    b.cmd("setblock 10 100 4 piston[facing=east]")
    b.cmd("setblock 11 100 4 obsidian")
    b.cmd("setblock 9 100 4 redstone_block", wait=0.35)
    obs_stayed = b.block_is(11, 100, 4, "obsidian") and b.block_is(12, 100, 4, "air")
    res["W19_01_piston_and_obsidian"] = {"pushed_gold": pushed_gold, "obsidian_immovable": obs_stayed}

    # --- W19_02: Sticky piston push & pull diamond_block ---
    b.cmd("setblock 10 100 8 sticky_piston[facing=east]")
    b.cmd("setblock 11 100 8 diamond_block")
    b.cmd("setblock 9 100 8 redstone_block", wait=0.35)
    sp_ext = b.block_is(12, 100, 8, "diamond_block")
    b.cmd("setblock 9 100 8 air", wait=0.35)
    sp_ret = b.block_is(11, 100, 8, "diamond_block") and b.block_is(12, 100, 8, "air")
    res["W19_02_sticky_piston"] = {"pushed": sp_ext, "pulled_back": sp_ret}

    # --- W19_03: Piston push limit 12 ok, 13 blocked ---
    b.cmd("setblock 10 100 12 piston[facing=east]")
    b.cmd("fill 11 100 12 22 100 12 stone")  # 12 blocks
    b.cmd("setblock 9 100 12 redstone_block", wait=0.35)
    p12_ok = b.block_is(23, 100, 12, "stone")
    b.cmd("setblock 10 100 14 piston[facing=east]")
    b.cmd("fill 11 100 14 23 100 14 stone")  # 13 blocks
    b.cmd("setblock 9 100 14 redstone_block", wait=0.35)
    p13_blocked = b.block_is(24, 100, 14, "air")
    res["W19_03_piston_limit_12"] = {"pushes_12": p12_ok, "blocks_13": p13_blocked}

    # --- W19_04: Slime block sticks to stone floor (blocked) & floating slime pushes side gold_block ---
    b.cmd("setblock 10 100 16 sticky_piston[facing=east]")
    b.cmd("setblock 11 100 16 slime_block")
    b.cmd("setblock 11 100 17 gold_block")
    b.cmd("setblock 9 100 16 redstone_block", wait=0.35)
    floor_blocked = b.block_is(11, 100, 16, "slime_block") and b.block_is(12, 100, 16, "air")
    # Floating at y=102 (no stone floor touching slime!) -> pushes BOTH slime_block and side gold_block!
    b.cmd("setblock 10 102 16 sticky_piston[facing=east]")
    b.cmd("setblock 11 102 16 slime_block")
    b.cmd("setblock 11 102 17 gold_block")
    b.cmd("setblock 9 102 16 redstone_block", wait=0.35)
    slime_pushed = b.block_is(12, 102, 16, "slime_block")
    side_gold_pushed = b.block_is(12, 102, 17, "gold_block") and b.block_is(11, 102, 17, "air")
    res["W19_04_slime_cluster"] = {"floor_blocked": floor_blocked, "slime_pushed": slime_pushed, "side_gold_pushed": side_gold_pushed}

    # --- W19_05: Observer pulse on block change lights redstone_lamp ---
    # Observer at (11,100,19) facing west (watches 10,100,19, outputs east to 12,100,19)
    b.cmd("setblock 11 100 19 observer[facing=west]")
    b.cmd("setblock 12 100 19 redstone_lamp")
    b.pump(0.3)
    b._lamp_states = set()
    lamp_before = b.get_block(12, 100, 19)
    # Place stone at (10,100,19) -> observer emits 2-tick pulse -> lamp transitions to lit!
    # Also place a copper_bulb or sticky_piston? No, check a piston at (12,100,19) OR check block_updates for lamp lit!
    # Actually: observer -> repeater[delay=4] -> piston[facing=east] pushes emerald_block! Deterministic latch!
    b.cmd("setblock 12 100 19 piston[facing=east]")
    b.cmd("setblock 13 100 19 emerald_block")
    b.pump(0.2)
    b.cmd("setblock 10 100 19 stone", wait=0.45)
    obs_triggered_piston = b.block_is(14, 100, 19, "emerald_block")
    res["W19_05_observer_pulse"] = {"triggered_piston": obs_triggered_piston}

    # --- W19_06: Nether portal 4x5 obsidian frame ignite + collapse ---
    # Frame at z=22, x=10..13, y=100..104 (interior x=11..12, y=101..103)
    b.cmd("fill 10 100 22 13 104 22 obsidian")
    b.cmd("fill 11 101 22 12 103 22 air")
    b.cmd("tp DiffA 11.5 100.0 20.5", wait=0.2)
    b.cmd("clear DiffA")
    b.cmd("give DiffA flint_and_steel 1")
    b.send_set_held_slot(0)
    b.pump(0.15)
    # Right-click top face (face=1) of bottom inner obsidian at (11, 100, 22)
    b.send_use_item_on(11, 100, 22, face=1, hand=0)
    b.pump(0.35)
    portal_lit = (
        b.block_is(11, 101, 22, "nether_portal")
        and b.block_is(12, 103, 22, "nether_portal")
    )
    # Break one portal block (11,101,22) via setblock air -> neighbors collapse!
    b.cmd("setblock 11 101 22 air", wait=0.35)
    portal_collapsed = b.block_is(12, 103, 22, "air")
    res["W19_06_nether_portal"] = {"ignited": portal_lit, "collapsed_on_break": portal_collapsed}

    # --- W19_07: Respawn anchor charges in Overworld & explodes when clicked again ---
    b.cmd("tp DiffA 11.5 100.0 25.5", wait=0.2)
    b.cmd("effect give DiffA instant_health 1 10", wait=0.1)
    b.cmd("setblock 11 100 27 respawn_anchor")
    b.cmd("clear DiffA")
    b.cmd("give DiffA glowstone 2")
    b.send_set_held_slot(0)
    b.pump(0.15)
    # Click 1 with glowstone -> charges=1, anchor stays intact!
    b.send_use_item_on(11, 100, 27, face=1, hand=0)
    b.pump(0.25)
    charged_1 = b.block_is(11, 100, 27, "respawn_anchor[charges=1]")
    glow_used = (b.clear_count("glowstone") == 1)
    # Switch to empty hand (slot 1) and click anchor in Overworld -> BOOM!
    b.send_set_held_slot(1)
    b.pump(0.1)
    hp_pre = b.health
    b.send_use_item_on(11, 100, 27, face=1, hand=0)
    b.pump(0.45)
    if b.health <= 0.0:
        b.send_client_command(0)
        b.pump(0.6)
        b.cmd("tp DiffA 11.5 100.0 25.5", wait=0.2)
    anchor_exploded = b.block_is(11, 100, 27, "air")
    res["W19_07_respawn_anchor_ow"] = {"charged_1": charged_1, "glow_used": glow_used, "exploded_in_ow": anchor_exploded}

    # --- W19_08: Bed explodes in The Nether ---
    b.chunks.clear()
    b.cmd("execute in minecraft:the_nether run fill 4 99 4 12 99 12 netherrack")
    b.cmd("execute in minecraft:the_nether run fill 4 100 4 12 105 12 air")
    b.cmd("execute in minecraft:the_nether run tp DiffA 8.5 100.0 6.5", wait=0.25)
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: (0, 0) in b.chunks)
    b.cmd("setblock 8 100 8 red_bed[facing=south,part=foot]")
    b.cmd("setblock 8 100 9 red_bed[facing=south,part=head]")
    b.pump(0.2)
    b.send_use_item_on(8, 100, 8, face=1, hand=0)
    b.pump(0.5)
    if b.health <= 0.0:
        b.send_client_command(0)
        b.pump(0.6)
        b.chunks.clear()
        b.cmd("execute in minecraft:the_nether run tp DiffA 8.5 100.0 6.5", wait=0.25)
        b.send_player_loaded()
        b.pump(1.5, stop_fn=lambda: (0, 0) in b.chunks)
    bed_exploded = (not b.block_is(8, 100, 8, "red_bed")) and (not b.block_is(8, 100, 9, "red_bed"))
    # Return to Overworld
    b.chunks.clear()
    b.cmd("execute in minecraft:overworld run tp DiffA 20.5 100.0 25.5", wait=0.25)
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: (1, 1) in b.chunks)
    res["W19_08_bed_nether_explode"] = {"exploded": bed_exploded}

    # --- W19_09: End Portal 12th Eye ignites 3x3 end_portal ---
    # Ring centered at (24, 100, 26): interior x=23..25, z=25..27
    # North side (z=24, facing=south): x=23,24,25
    # South side (z=28, facing=north): x=23,24,25
    # West side  (x=22, facing=east):  z=25,26,27
    # East side  (x=26, facing=west):  z=25,26,27
    b.cmd("fill 21 100 23 27 102 29 air")
    for x in (23, 24, 25):
        b.cmd(f"setblock {x} 100 24 end_portal_frame[facing=south,eye=true]", wait=0.04)
        b.cmd(f"setblock {x} 100 28 end_portal_frame[facing=north,eye=true]", wait=0.04)
    for z in (25, 26, 27):
        b.cmd(f"setblock 26 100 {z} end_portal_frame[facing=west,eye=true]", wait=0.04)
    b.cmd("setblock 22 100 25 end_portal_frame[facing=east,eye=true]", wait=0.04)
    b.cmd("setblock 22 100 26 end_portal_frame[facing=east,eye=true]", wait=0.04)
    b.cmd("setblock 22 100 27 end_portal_frame[facing=east,eye=false]", wait=0.06)
    b.cmd("tp DiffA 20.5 100.0 27.5", wait=0.15)
    b.cmd("clear DiffA")
    b.cmd("give DiffA ender_eye 2")
    b.send_set_held_slot(0)
    b.pump(0.15)
    b.send_use_item_on(22, 100, 27, face=1, hand=0)
    b.pump(0.35)
    end_portal_lit = (
        b.block_is(24, 100, 26, "end_portal")
        and b.block_is(23, 100, 25, "end_portal")
        and b.block_is(25, 100, 27, "end_portal")
    )
    eye_consumed = (b.clear_count("ender_eye") == 1)
    res["W19_09_end_portal_ignite"] = {"portal_lit": end_portal_lit, "eye_consumed": eye_consumed}

    # --- W19_10: Snow Golem & Iron Golem block summoning ---
    b.cmd("tp DiffA 2.5 100.0 25.5", wait=0.2)
    b.cmd("clear DiffA")
    b.cmd("give DiffA carved_pumpkin 4")
    b.send_set_held_slot(0)
    # Snow Golem at (2, 100..101, 27)
    b.cmd("setblock 2 100 27 snow_block")
    b.cmd("setblock 2 101 27 snow_block")
    b.pump(0.15)
    b.send_use_item_on(2, 101, 27, face=1, hand=0)
    b.pump(0.35)
    sg_top_cleared = b.block_is(2, 101, 27, "air")
    sg_trail = b.block_is(2, 100, 27, "snow")
    sg_spawned = b.entity_near("snow_golem", 2, 101, 27, dist=6)
    # Iron Golem T-shape at (15, 100..101, 27) away from Snow Golem's snow trail!
    b.cmd("tp DiffA 15.5 100.0 25.5", wait=0.15)
    b.cmd("setblock 15 100 27 iron_block")
    b.cmd("setblock 15 101 27 iron_block")
    b.cmd("setblock 14 101 27 iron_block")
    b.cmd("setblock 16 101 27 iron_block")
    b.pump(0.15)
    b.send_use_item_on(15, 101, 27, face=1, hand=0)
    b.pump(0.35)
    ig_cleared = b.block_is(15, 100, 27, "air") and b.block_is(14, 101, 27, "air") and b.block_is(16, 101, 27, "air")
    ig_spawned = b.entity_near("iron_golem", 15, 101, 27, dist=6)
    res["W19_10_golem_summons"] = {
        "snow_top_cleared": sg_top_cleared, "snow_trail_placed": sg_trail, "snow_spawned": sg_spawned,
        "iron_cleared": ig_cleared, "iron_spawned": ig_spawned,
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
        vp.terminate()
        try: vp.wait(timeout=15)
        except Exception: vp.kill(); vp.wait(timeout=5)
        vl.close()
    cp, cl = dv.start_crimson(WORK_C, PORT_C)
    try:
        cres = run_suite("crimson", PORT_C)
    finally:
        cp.terminate()
        try: cp.wait(timeout=15)
        except Exception: cp.kill(); cp.wait(timeout=5)
        cl.close()

    diffs = 0
    print("\n=== WAVE 19 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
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
    print(f"\nWAVE 19 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
