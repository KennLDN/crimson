#!/usr/bin/env python3
"""Wave 10 Vanilla 26.4.1 vs Crimson Differential Oracle:
Real lighting in random ticks (Ice melts next to torch, Snow layer 2 melts next to torch,
Wheat does NOT grow in pitch-black darkness, Wheat DOES grow in torchlight inside dark room),
Support-block break cascades (Sand under 3-tall Cactus, Sand under 3-tall Sugar Cane,
Placing solid block adjacent to Cactus breaks column, Breaking stone under Door breaks BOTH halves,
Breaking support under Torch, Rail, Carpet, Pressure Plate, Redstone Wire, and Wall Torch).
"""
import sys
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W10 = Path("/home/kenn/projects/crimson-diff-work/wave10")
V_PORT = 26501
C_PORT = 26502


class W10Bot(dv.DiffBot):
    def __init__(self, name: str, host: str, port: int):
        super().__init__(name, host, port)
        self.blocks = {}

    def _handle_play_packet(self, pid: int, payload: bytes):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 9:  # BLOCK_UPDATE
                x, y, z = b.read_pos()
                st = b.read_varint()
                self.blocks[(x, y, z)] = st
            elif pid == 87:  # SECTION_BLOCKS_UPDATE
                sec_pos = b.read_i64()
                sx = (sec_pos >> 42)
                if sx >= (1 << 21): sx -= (1 << 22)
                sz = (sec_pos >> 20) & 0x3FFFFF
                if sz >= (1 << 21): sz -= (1 << 22)
                sy = sec_pos & 0xFFFFF
                if sy >= (1 << 19): sy -= (1 << 20)
                cnt = b.read_varint()
                for _ in range(cnt):
                    v = b.read_varint()
                    st = v >> 12
                    lx = (v >> 8) & 0xF
                    lz = (v >> 4) & 0xF
                    ly = v & 0xF
                    self.blocks[(sx * 16 + lx, sy * 16 + ly, sz * 16 + lz)] = st
        except Exception:
            pass


def dig_creative(bot, x, y, z, seq=1):
    w = proto.Writer()
    w.varint(41)  # SB_PLAYER_ACTION
    w.varint(0)   # START_DESTROY_BLOCK (instant in Creative!)
    w.pos(x, y, z)
    w.u8(1)
    w.varint(seq)
    bot.send_raw_packet(w.bytes())


def place_block(bot, x, y, z, face=1, seq=1):
    w = proto.Writer()
    w.varint(66)  # SB_USE_ITEM_ON
    w.varint(0)
    w.pos(x, y, z)
    w.varint(face)
    w.f32(0.5); w.f32(0.5); w.f32(0.5)
    w.bool(False); w.bool(False)
    w.varint(seq)
    bot.send_raw_packet(w.bytes())


def send_held(bot, slot):
    w = proto.Writer()
    w.varint(54)
    w.i16(slot)
    bot.send_raw_packet(w.bytes())


def run_suite(label: str, host: str, port: int) -> dict:
    res = {}
    bot = W10Bot("DiffA", host, port)
    bot.login_and_enter_play()
    bot.pump(1.5, stop_fn=lambda: len(bot.chunks) >= 9 and bot.eid > 0)
    bot.cmd("gamerule do_mob_spawning false")
    bot.cmd("gamerule do_daylight_cycle false")
    bot.cmd("time set 6000")
    bot.cmd("gamemode creative DiffA")
    bot.cmd("fill -12 139 -12 12 139 12 stone")
    bot.cmd("fill -12 140 -12 12 150 12 air")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.pump(0.5)

    # W10_01 & W10_02: Ice (8597) and Snow layer=2 (8590) melt next to Torch!
    bot.cmd("gamerule random_tick_speed 0")
    bot.cmd("setblock 3 140 0 torch")
    bot.cmd("setblock 4 140 0 ice")
    bot.cmd("setblock 2 140 0 snow[layers=2]")
    bot.pump(0.35)
    bot.blocks.clear()
    bot.cmd("gamerule random_tick_speed 2500")
    bot.pump(4.0, stop_fn=lambda: bot.blocks.get((4, 140, 0)) == 89 and bot.blocks.get((2, 140, 0)) == 0)
    res["W10_01_ice_melts_near_torch"] = (bot.blocks.get((4, 140, 0)) == 89)
    res["W10_02_snow_layer2_melts_near_torch"] = (bot.blocks.get((2, 140, 0)) == 0)

    # W10_03 & W10_04: Sealed pitch-black room -> Wheat stays age=0; add Torch -> Wheat grows!
    bot.cmd("gamerule random_tick_speed 0")
    bot.cmd("fill -8 140 -4 -4 144 0 stone")
    bot.cmd("fill -7 141 -3 -5 143 -1 air")
    bot.cmd("setblock -6 140 -2 farmland[moisture=7]")
    bot.cmd("setblock -5 140 -2 water")
    bot.cmd("setblock -6 141 -2 wheat[age=0]")
    bot.pump(0.4)
    bot.blocks.clear()
    bot.cmd("gamerule random_tick_speed 2500")
    bot.pump(2.0)
    wheat_dark = bot.blocks.get((-6, 141, -2), 6867)
    res["W10_03_wheat_no_grow_in_dark"] = (wheat_dark == 6867)

    bot.cmd("gamerule random_tick_speed 0")
    bot.cmd("setblock -7 141 -2 torch")
    bot.pump(0.35)
    bot.cmd("setblock -6 141 -2 wheat[age=0]")
    bot.pump(0.25)
    bot.blocks.clear()
    bot.cmd("gamerule random_tick_speed 2500")
    bot.pump(4.0, stop_fn=lambda: bot.blocks.get((-6, 141, -2), 6867) > 6867)
    res["W10_04_wheat_grows_with_torch"] = (bot.blocks.get((-6, 141, -2), 6867) > 6867)
    bot.cmd("gamerule random_tick_speed 3")

    # W10_05: Break sand under 3-tall cactus -> all 3 cactus blocks break!
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.cmd("setblock 2 140 3 sand")
    bot.cmd("setblock 2 141 3 cactus")
    bot.cmd("setblock 2 142 3 cactus")
    bot.cmd("setblock 2 143 3 cactus")
    bot.pump(0.3)
    bot.blocks.clear()
    dig_creative(bot, 2, 140, 3, seq=10)
    bot.pump(0.45)
    res["W10_05_break_sand_under_cactus"] = (
        bot.blocks.get((2, 141, 3)) == 0
        and bot.blocks.get((2, 142, 3)) == 0
        and bot.blocks.get((2, 143, 3)) == 0
    )

    # W10_06: Break sand under 3-tall sugar cane -> all 3 break!
    bot.cmd("setblock 4 140 3 water")
    bot.cmd("setblock 3 140 3 sand")
    bot.cmd("setblock 3 141 3 sugar_cane")
    bot.cmd("setblock 3 142 3 sugar_cane")
    bot.cmd("setblock 3 143 3 sugar_cane")
    bot.pump(0.3)
    bot.blocks.clear()
    dig_creative(bot, 3, 140, 3, seq=11)
    bot.pump(0.45)
    res["W10_06_break_sand_under_sugarcane"] = (
        bot.blocks.get((3, 141, 3)) == 0
        and bot.blocks.get((3, 142, 3)) == 0
        and bot.blocks.get((3, 143, 3)) == 0
    )

    # W10_07: Place solid block horizontally next to 2-tall cactus -> cactus pops!
    bot.cmd("clear DiffA")
    bot.cmd("give DiffA stone 16")
    bot.cmd("setblock -2 140 3 sand")
    bot.cmd("setblock -2 141 3 cactus")
    bot.cmd("setblock -2 142 3 cactus")
    bot.cmd("setblock -1 140 3 stone")
    bot.cmd("setblock -1 141 3 air")
    bot.pump(0.3)
    send_held(bot, 0)
    bot.blocks.clear()
    place_block(bot, -1, 140, 3, face=1, seq=12)
    bot.pump(0.45)
    res["W10_07_place_beside_cactus_pops"] = (
        bot.blocks.get((-2, 141, 3)) == 0
        and bot.blocks.get((-2, 142, 3)) == 0
    )

    # W10_08: Break stone under Door -> BOTH lower & upper halves break!
    bot.cmd("setblock 0 140 3 stone")
    bot.cmd("setblock 0 141 3 oak_door[half=lower,facing=north]")
    bot.cmd("setblock 0 142 3 oak_door[half=upper,facing=north]")
    bot.pump(0.3)
    bot.blocks.clear()
    dig_creative(bot, 0, 140, 3, seq=13)
    bot.pump(0.45)
    res["W10_08_break_under_door_both_halves"] = (
        bot.blocks.get((0, 141, 3)) == 0
        and bot.blocks.get((0, 142, 3)) == 0
    )

    # W10_09: Break stone under Torch -> Torch pops!
    bot.cmd("setblock 1 140 3 stone")
    bot.cmd("setblock 1 141 3 torch")
    bot.pump(0.25)
    bot.blocks.clear()
    dig_creative(bot, 1, 140, 3, seq=14)
    bot.pump(0.35)
    res["W10_09_break_under_torch_pops"] = (bot.blocks.get((1, 141, 3)) == 0)

    # W10_10: Break stone under Rail & White Carpet -> both pop!
    bot.cmd("setblock 0 140 -2 stone")
    bot.cmd("setblock 0 141 -2 rail")
    bot.cmd("setblock 1 140 -2 stone")
    bot.cmd("setblock 1 141 -2 white_carpet")
    bot.pump(0.25)
    bot.blocks.clear()
    dig_creative(bot, 0, 140, -2, seq=15)
    dig_creative(bot, 1, 140, -2, seq=16)
    bot.pump(0.4)
    res["W10_10_break_under_rail_carpet"] = (
        bot.blocks.get((0, 141, -2)) == 0
        and bot.blocks.get((1, 141, -2)) == 0
    )

    # W10_11: Break stone under Pressure Plate & Redstone Wire -> both pop!
    bot.cmd("setblock 2 140 -2 stone")
    bot.cmd("setblock 2 141 -2 oak_pressure_plate")
    bot.cmd("setblock 3 140 -2 stone")
    bot.cmd("setblock 3 141 -2 redstone_wire")
    bot.pump(0.25)
    bot.blocks.clear()
    dig_creative(bot, 2, 140, -2, seq=17)
    dig_creative(bot, 3, 140, -2, seq=18)
    bot.pump(0.4)
    res["W10_11_break_under_plate_wire"] = (
        bot.blocks.get((2, 141, -2)) == 0
        and bot.blocks.get((3, 141, -2)) == 0
    )

    # W10_12: Break wall behind Wall Torch -> Wall Torch pops!
    bot.cmd("setblock -2 140 -2 stone")
    bot.cmd("setblock -2 141 -2 stone")
    bot.cmd("setblock -1 141 -2 wall_torch[facing=east]")
    bot.pump(0.25)
    bot.blocks.clear()
    dig_creative(bot, -2, 141, -2, seq=19)
    bot.pump(0.4)
    res["W10_12_break_behind_wall_torch"] = (bot.blocks.get((-1, 141, -2)) == 0)

    bot.close()
    return res


def main():
    WORK_W10.mkdir(parents=True, exist_ok=True)
    print("=== Starting Official Vanilla 26.4.1 & Crimson for Wave 10 Differential Oracle ===")
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W10 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W10 / "crimson", C_PORT)
        v_res = run_suite("VANILLA", "127.0.0.1", V_PORT)
        c_res = run_suite("CRIMSON", "127.0.0.1", C_PORT)
    finally:
        for pr in (v_proc, c_proc):
            if pr:
                try: pr.terminate(); pr.wait(timeout=5)
                except Exception:
                    try: pr.kill()
                    except Exception: pass
        for lg in (v_log, c_log):
            if lg:
                try: lg.close()
                except Exception: pass

    diffs = 0
    print("\n=== WAVE 10 DIFFERENTIAL RESULTS (VANILLA 26.4.1 vs CRIMSON) ===")
    for k in sorted(v_res.keys()):
        vv, cv = v_res[k], c_res.get(k)
        ok = (vv == cv and cv is True)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:36s} vanilla={vv!r:8s} crimson={cv!r:8s}")
    print(f"\nWAVE 10 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
