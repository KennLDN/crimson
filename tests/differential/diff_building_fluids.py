#!/usr/bin/env python3
"""
Blind-Spot Differential Suite 1: Building, Block Placement, Support Rules & Fluids.
Head-to-head against Official Vanilla 26.4.1:
  - Slabs: bottom, top (upper half click), double merge
  - Stairs: bottom vs top half & directional facing
  - Logs: Y / X / Z axis from clicked face
  - Support pop-off: floor torch, wall torch, wall lever, ladder, redstone dust,
    door (break lower -> upper pops; break upper -> lower pops),
    bed (break foot -> head pops; break head -> foot pops)
  - Fluids & Buckets: 2x2 infinite water regeneration, Survival bucket empties/fills,
    Creative water_bucket stays water_bucket, Creative empty bucket on water,
    Water + Lava source -> Obsidian, Water + Flowing Lava -> Cobblestone
  - Ice breaking: bare hand over stone -> water; Silk Touch -> air + drops ice
"""
import shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/bld_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/bld_c")
PORT_V = 26431
PORT_C = 26432


class BldBot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}

    def _handle_play_packet(self, pid, payload):
        if pid == 113:
            try:
                b = ep.Buf(payload)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            except Exception:
                pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.10):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="bld"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} bld 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} bld run clear {self.username} {item_pred} 0"
        )

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()

    def break_creative(self, x, y, z, face=1):
        self.send_player_action(0, x, y, z, face=face)
        self.pump(0.18)

    def break_survival(self, x, y, z, face=1, dig_s=0.05):
        self.send_player_action(0, x, y, z, face=face)
        if dig_s > 0:
            self.pump(dig_s)
        self.send_player_action(3, x, y, z, face=face)
        self.pump(0.20)


def run_suite(name, port):
    a = BldBot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add bld dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar bld", wait=0.06)
    a.cmd("gamerule keep_inventory true", wait=0.06)
    a.cmd("gamerule spawn_mobs false", wait=0.06)
    a.cmd("gamerule do_mob_spawning false", wait=0.06)
    a.cmd("time set 6000", wait=0.06)
    a.cmd("weather clear", wait=0.06)
    a.cmd("fill -5 99 -5 55 99 55 stone", wait=0.18)
    a.cmd("fill -5 100 -5 55 115 55 air", wait=0.18)
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.pump(0.2)

    res = {}

    # =========================================================================
    # 1. SLABS, STAIRS & LOGS PLACEMENT ORIENTATION / MERGING
    # =========================================================================
    p_res = {}
    a.cmd("gamemode survival DiffA", wait=0.06)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.08)
    a.step_pos(10.5, 100.0, 10.5, -90.0, 20.0, True)  # facing East (+X)

    # Bottom slab (click top face of floor at 12,99,10)
    a.cmd("item replace entity DiffA hotbar.0 with oak_slab 8", wait=0.08)
    a.send_set_held_slot(0)
    a.send_use_item_on(12, 99, 10, face=1, hand=0, cx=0.5, cy=1.0, cz=0.5)
    a.pump(0.20)
    p_res["slab_bottom"] = a.block_is(12, 100, 10, "oak_slab[type=bottom]")

    # Double slab merge (click top face of bottom slab at 12,100,10)
    a.send_use_item_on(12, 100, 10, face=1, hand=0, cx=0.5, cy=0.5, cz=0.5)
    a.pump(0.20)
    p_res["slab_double_merge"] = a.block_is(12, 100, 10, "oak_slab[type=double]")

    # Top slab (place pillar at 13,100,11 and click upper half cy=0.8 of west face=4)
    a.cmd("setblock 13 100 11 stone", wait=0.06)
    a.send_use_item_on(13, 100, 11, face=4, hand=0, cx=0.0, cy=0.8, cz=0.5)
    a.pump(0.20)
    p_res["slab_top_from_upper_half"] = a.block_is(12, 100, 11, "oak_slab[type=top]")

    # Stairs: facing East when player looks East (-90 yaw); bottom vs top half
    a.cmd("item replace entity DiffA hotbar.0 with oak_stairs 8", wait=0.08)
    a.step_pos(10.5, 100.0, 12.5, -90.0, 15.0, True)
    a.send_use_item_on(12, 99, 12, face=1, hand=0, cx=0.5, cy=1.0, cz=0.5)
    a.pump(0.20)
    p_res["stairs_east_bottom"] = a.block_is(12, 100, 12, "oak_stairs[facing=east,half=bottom]")

    a.cmd("setblock 13 100 13 stone", wait=0.06)
    a.send_use_item_on(13, 100, 13, face=4, hand=0, cx=0.0, cy=0.8, cz=0.5)
    a.pump(0.20)
    p_res["stairs_east_top"] = a.block_is(12, 100, 13, "oak_stairs[facing=east,half=top]")

    # Logs: axis=y on top face, axis=x on east/west face, axis=z on north/south face
    a.cmd("item replace entity DiffA hotbar.0 with oak_log 8", wait=0.08)
    a.cmd("setblock 13 100 15 stone", wait=0.06)
    a.step_pos(10.5, 100.0, 15.5, -90.0, 10.0, True)
    a.send_use_item_on(12, 99, 14, face=1, hand=0, cx=0.5, cy=1.0, cz=0.5)
    a.send_use_item_on(13, 100, 15, face=4, hand=0, cx=0.0, cy=0.5, cz=0.5)
    a.send_use_item_on(13, 100, 15, face=3, hand=0, cx=0.5, cy=0.5, cz=1.0)
    a.pump(0.25)
    p_res["log_axis_y"] = a.block_is(12, 100, 14, "oak_log[axis=y]")
    p_res["log_axis_x"] = a.block_is(12, 100, 15, "oak_log[axis=x]")
    p_res["log_axis_z"] = a.block_is(13, 100, 16, "oak_log[axis=z]")

    # Furnace placed while looking East (-90 yaw) -> faces player (facing=west)!
    a.cmd("item replace entity DiffA hotbar.0 with furnace 2", wait=0.08)
    a.step_pos(10.5, 100.0, 18.5, -90.0, 15.0, True)
    a.send_use_item_on(12, 99, 18, face=1, hand=0, cx=0.5, cy=1.0, cz=0.5)
    a.pump(0.20)
    p_res["furnace_faces_player_west"] = a.block_is(12, 100, 18, "furnace[facing=west]")
    res["1_placement_orientation"] = p_res

    # =========================================================================
    # 2. SUPPORT POP-OFF & MULTI-BLOCK BREAKING (TORCH, WALL TORCH, LEVER, LADDER, DOOR, BED)
    # =========================================================================
    sup = {}
    a.cmd("gamemode creative DiffA", wait=0.06)
    a.cmd("tp DiffA 20.5 100.0 10.5", wait=0.08)
    a.step_pos(20.5, 100.0, 10.5, -90.0, 0.0, True)

    # Floor torch on stone -> break stone -> torch pops!
    a.cmd("setblock 22 100 10 stone", wait=0.05)
    a.cmd("setblock 22 101 10 torch", wait=0.05)
    a.break_creative(22, 100, 10)
    sup["floor_torch_pops"] = a.block_is(22, 101, 10, "air")

    # Wall torch on side of stone -> break stone -> wall_torch pops!
    a.cmd("setblock 22 100 12 stone", wait=0.05)
    a.cmd("setblock 21 100 12 wall_torch[facing=west]", wait=0.05)
    a.break_creative(22, 100, 12)
    sup["wall_torch_pops"] = a.block_is(21, 100, 12, "air")

    # Wall lever on side of stone -> break stone -> lever pops!
    a.cmd("setblock 22 100 14 stone", wait=0.05)
    a.cmd("setblock 21 100 14 lever[face=wall,facing=west,powered=false]", wait=0.05)
    a.break_creative(22, 100, 14)
    sup["wall_lever_pops"] = a.block_is(21, 100, 14, "air")

    # Ladder on side of stone -> break stone -> ladder pops!
    a.cmd("setblock 22 100 16 stone", wait=0.05)
    a.cmd("setblock 21 100 16 ladder[facing=west]", wait=0.05)
    a.break_creative(22, 100, 16)
    sup["ladder_pops"] = a.block_is(21, 100, 16, "air")

    # Redstone wire on stone -> break stone -> wire pops!
    a.cmd("tp DiffA 20.5 100.0 18.5", wait=0.06)
    a.step_pos(20.5, 100.0, 18.5, -90.0, 0.0, True)
    a.cmd("setblock 22 100 18 stone", wait=0.05)
    a.cmd("setblock 22 101 18 redstone_wire", wait=0.05)
    a.break_creative(22, 100, 18)
    sup["redstone_wire_pops"] = a.block_is(22, 101, 18, "air")

    # Wall sign on stone -> break stone -> wall sign pops!
    a.cmd("setblock 22 100 20 stone", wait=0.05)
    a.cmd("setblock 21 100 20 oak_wall_sign[facing=west]", wait=0.05)
    a.break_creative(22, 100, 20)
    sup["wall_sign_pops"] = a.block_is(21, 100, 20, "air")

    # Door: break lower -> upper pops; break upper -> lower pops!
    a.cmd("tp DiffA 20.5 100.0 23.5", wait=0.08)
    a.step_pos(20.5, 100.0, 23.5, -90.0, 0.0, True)
    a.cmd("setblock 22 100 22 oak_door[facing=east,half=lower,open=false]", wait=0.05)
    a.cmd("setblock 22 101 22 oak_door[facing=east,half=upper,open=false]", wait=0.05)
    a.break_creative(22, 100, 22)
    sup["door_break_lower_clears_upper"] = a.block_is(22, 101, 22, "air")

    a.cmd("setblock 22 100 24 oak_door[facing=east,half=lower,open=false]", wait=0.05)
    a.cmd("setblock 22 101 24 oak_door[facing=east,half=upper,open=false]", wait=0.05)
    a.break_creative(22, 101, 24)
    sup["door_break_upper_clears_lower"] = a.block_is(22, 100, 24, "air")

    # Bed: break foot -> head clears; break head -> foot clears!
    a.cmd("setblock 22 100 26 red_bed[facing=east,part=foot]", wait=0.05)
    a.cmd("setblock 23 100 26 red_bed[facing=east,part=head]", wait=0.05)
    a.break_creative(22, 100, 26)
    sup["bed_break_foot_clears_head"] = a.block_is(23, 100, 26, "air")

    a.cmd("setblock 22 100 28 red_bed[facing=east,part=foot]", wait=0.05)
    a.cmd("setblock 23 100 28 red_bed[facing=east,part=head]", wait=0.05)
    a.break_creative(23, 100, 28)
    sup["bed_break_head_clears_foot"] = a.block_is(22, 100, 28, "air")
    res["2_support_and_multiblock"] = sup

    # =========================================================================
    # 3. FLUIDS, INFINITE WATER, BUCKETS (SURVIVAL vs CREATIVE) & LAVA MIXING
    # =========================================================================
    fl = {}
    # 2x2 infinite water pool at (31..32, 100, 11..12) surrounded by stone rim!
    a.cmd("fill 30 100 10 33 100 13 stone", wait=0.08)
    a.cmd("fill 31 100 11 32 100 12 water", wait=0.08)
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with bucket 1", wait=0.08)
    a.send_set_held_slot(0)
    a.cmd("tp DiffA 30.5 101.0 11.5", wait=0.08)
    a.step_pos(30.5, 101.0, 11.5, -90.0, 45.0, True)
    a.send_use_item(hand=0, yaw=-90.0, pitch=45.0)
    a.pump(0.50)
    fl["surv_scoop_gave_water_bucket"] = (a.clear_count("water_bucket") == 1)
    fl["infinite_2x2_water_regenerated"] = a.block_is(31, 100, 11, "water[level=0]")

    # Survival pour water_bucket -> returns empty bucket!
    a.cmd("tp DiffA 30.5 100.0 16.5", wait=0.08)
    a.step_pos(30.5, 100.0, 16.5, -90.0, 35.0, True)
    a.send_use_item(hand=0, yaw=-90.0, pitch=35.0)
    a.pump(0.25)
    fl["surv_pour_placed_water"] = a.block_is(32, 100, 16, "water[level=0]")
    fl["surv_pour_returned_empty_bucket"] = (a.clear_count("bucket") == 1 and a.clear_count("water_bucket") == 0)
    a.cmd("fill 30 100 15 35 100 18 air", wait=0.08)

    # Creative pour water_bucket -> keeps water_bucket (does NOT turn into empty bucket!)
    a.cmd("gamemode creative DiffA", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with water_bucket 1", wait=0.08)
    a.send_set_held_slot(0)
    a.send_use_item(hand=0, yaw=-90.0, pitch=35.0)
    a.pump(0.25)
    fl["cre_pour_placed_water"] = a.block_is(32, 100, 16, "water[level=0]")
    fl["cre_pour_keeps_water_bucket"] = (a.clear_count("water_bucket") == 1)
    a.cmd("fill 29 100 14 36 100 19 air", wait=0.08)

    # Water + Lava source -> Obsidian!
    a.cmd("fill 36 100 10 40 100 14 stone", wait=0.06)
    a.cmd("setblock 37 100 12 air", wait=0.05)
    a.cmd("setblock 38 100 12 lava", wait=0.05)
    a.cmd("setblock 37 100 12 water", wait=0.05)
    a.pump(0.60)
    fl["water_plus_lava_src_obsidian"] = a.block_is(38, 100, 12, "obsidian")

    # Water + Flowing Lava -> Cobblestone!
    a.cmd("fill 36 100 16 42 100 20 stone", wait=0.06)
    a.cmd("fill 37 100 18 41 100 18 air", wait=0.05)
    a.cmd("setblock 37 100 18 lava", wait=0.05)
    a.pump(1.8)  # let lava flow to 38, 100, 18
    a.cmd("setblock 40 100 18 water", wait=0.05)
    a.pump(1.2)
    fl["water_plus_flowing_lava_cobble"] = (
        a.block_is(38, 100, 18, "cobblestone") or a.block_is(39, 100, 18, "cobblestone")
    )

    # Ice breaking: bare hand over stone -> water; Silk Touch -> air + drops ice!
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("setblock 44 100 12 ice", wait=0.06)
    a.cmd("tp DiffA 42.5 100.0 12.5", wait=0.08)
    a.step_pos(42.5, 100.0, 12.5, -90.0, 0.0, True)
    a.break_survival(44, 100, 12, face=4, dig_s=0.80)
    fl["ice_bare_hand_becomes_water"] = a.block_is(44, 100, 12, "water[level=0]")

    a.cmd("setblock 44 100 22 ice", wait=0.06)
    a.cmd("give DiffA diamond_pickaxe[enchantments={silk_touch:1}] 1", wait=0.08)
    a.send_set_held_slot(0)
    a.cmd("tp DiffA 42.5 100.0 22.5", wait=0.08)
    a.step_pos(42.5, 100.0, 22.5, -90.0, 0.0, True)
    a.break_survival(44, 100, 22, face=4, dig_s=0.35)
    a.cmd("tp DiffA 44.5 100.0 22.5", wait=0.08)
    a.step_pos(44.5, 100.0, 22.5, 0.0, 0.0, True)
    a.pump(0.45)
    fl["ice_silk_touch_stays_air"] = a.block_is(44, 100, 22, "air")
    fl["ice_silk_touch_drops_ice"] = (a.clear_count("ice") >= 1)
    res["3_fluids_buckets_ice"] = fl

    a.close()
    return res


def main():
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Blind-Spot Suite 1 (Building & Fluids)...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Running on Vanilla...")
        v_res = run_suite("vanilla", PORT_V)
        print("Running on Crimson...")
        c_res = run_suite("crimson", PORT_C)

        print("\n================ BLIND-SPOT SUITE 1: BUILDING & FLUIDS (VANILLA vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            vv = v_res[sec]; cv = c_res.get(sec, {})
            print(f"\n[{sec}]")
            for k in vv:
                eq = (vv[k] == cv.get(k))
                mark = "MATCH" if eq else "DIFF "
                if not eq:
                    diffs.append((sec, k, vv[k], cv.get(k)))
                print(f"  {mark} {k:34s} vanilla={vv[k]!r:8s} crimson={cv.get(k)!r}")
        print(f"\nTOTAL SUITE 1 DIFFS: {len(diffs)}")
        for s, k, vv, cv in diffs:
            print(f"  - {s}.{k}: vanilla={vv!r} vs crimson={cv!r}")
        sys.exit(1 if diffs else 0)
    finally:
        for p in (v_proc, c_proc):
            if p:
                try:
                    p.terminate(); p.wait(timeout=8)
                except Exception:
                    p.kill()
        for f in (v_log, c_log):
            if f:
                f.close()


if __name__ == "__main__":
    main()
