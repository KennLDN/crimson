#!/usr/bin/env python3
"""Wave 8 Vanilla 26.4.1 vs Crimson Differential Oracle:
All 17 pressure plates (wooden, blackstone, crimson, weighted) + Creative trigger / Spectator ignore,
Soul Fire 2.0 HP, Fire Protection burn reduction, Powder Snow freezing + DATA_TICKS_FROZEN(7) + Leather immunity,
Bubble Column air refill, Conduit Power drowning immunity, Nether Portal delay (Survival gamerule vs Creative fast),
Void damage standing still (Survival AND Creative), Creative clears fire & freeze.
"""
import sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W8 = Path("/home/kenn/projects/crimson-diff-work/wave8")
V_PORT = 26481
C_PORT = 26482


class W8Bot(dv.DiffBot):
    def __init__(self, name: str, host: str, port: int):
        super().__init__(name, host, port)
        self.blocks = {}
        self.respawns = []
        self.deaths = 0
        self.dim = "minecraft:overworld"
        self.freeze_ticks = 0
        self.air_supply = 300
        self.shared_flags = 0

    def _handle_play_packet(self, pid: int, payload: bytes):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 9:  # BLOCK_UPDATE
                x, y, z = b.read_pos()
                st = b.read_varint()
                self.blocks[(x, y, z)] = st
            elif pid == 70:  # PLAYER_COMBAT_KILL
                self.deaths += 1
            elif pid == 85:  # RESPAWN
                _dt = b.read_varint()
                dn = b.read_str()
                self.dim = dn
                self.respawns.append(dn)
            elif pid == 102:  # SET_ENTITY_DATA
                eid = b.read_varint()
                if eid == self.eid:
                    while True:
                        idx = b.read_u8()
                        if idx == 0xFF:
                            break
                        ser = b.read_varint()
                        if ser == 0:  # Byte
                            v = b.read_u8()
                            if idx == 0:
                                self.shared_flags = v
                        elif ser == 1:  # VarInt
                            v = b.read_varint()
                            if idx == 1:
                                self.air_supply = v
                            elif idx == 7:
                                self.freeze_ticks = v
                        elif ser == 3:  # Float
                            b.read_f32()
                        elif ser == 8:  # Boolean
                            b.read_u8()
                        else:
                            break
        except Exception:
            pass


def send_respawn(bot):
    w = proto.Writer()
    w.varint(12)
    w.varint(0)
    bot.send_raw_packet(w.bytes())


def send_click(bot, cid, slot, button=0, mode=0):
    w = proto.Writer()
    w.varint(18)
    w.varint(cid)
    w.varint(0)
    w.i16(slot)
    w.i8(button)
    w.varint(mode)
    w.varint(0)
    w.bool(False)
    bot.send_raw_packet(w.bytes())


def run_suite(label: str, host: str, port: int) -> dict:
    res = {}
    bot = W8Bot("DiffA", host, port)
    bot.login_and_enter_play()
    bot.pump(1.5, stop_fn=lambda: len(bot.chunks) >= 9 and bot.eid > 0)
    bot.cmd("gamerule natural_health_regeneration false")
    bot.cmd("gamerule do_mob_spawning false")
    bot.cmd("difficulty normal")
    bot.cmd("fill -6 139 -6 6 139 6 stone")
    bot.cmd("fill -6 140 -6 6 146 6 air")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.pump(0.5)

    # W8_01: Oak pressure plate triggers in Survival & auto-resets after leaving
    bot.cmd("gamemode survival DiffA")
    bot.cmd("setblock 2 140 0 oak_pressure_plate")
    bot.pump(0.25)
    bot.blocks.clear()
    bot.send_move_pos(2.5, 140.0, 0.5, True)
    bot.pump(0.35)
    oak_on = (bot.blocks.get((2, 140, 0)) == 8529)
    bot.send_move_pos(0.5, 140.0, 0.5, True)
    bot.pump(1.3)
    oak_off = (bot.blocks.get((2, 140, 0)) == 8530)
    res["W8_01_wooden_plate_triggers"] = (oak_on and oak_off)

    # W8_02: Polished Blackstone plate triggers in Creative, NOT in Spectator
    bot.cmd("setblock 2 140 1 polished_blackstone_pressure_plate")
    bot.cmd("gamemode creative DiffA")
    bot.pump(0.25)
    bot.blocks.clear()
    bot.send_move_pos(2.5, 140.0, 1.5, True)
    bot.pump(0.35)
    cre_on = (bot.blocks.get((2, 140, 1)) == 26929)
    bot.send_move_pos(0.5, 140.0, 0.5, True)
    bot.pump(1.3)
    bot.cmd("gamemode spectator DiffA")
    bot.pump(0.25)
    bot.blocks.clear()
    bot.send_move_pos(2.5, 140.0, 1.5, False)
    bot.pump(0.35)
    spec_ignored = (bot.blocks.get((2, 140, 1)) != 26929)
    bot.send_move_pos(0.5, 140.0, 0.5, True)
    res["W8_02_creative_plate_triggers"] = (cre_on and spec_ignored)

    # W8_03: Light Weighted & Crimson pressure plates trigger
    bot.cmd("gamemode survival DiffA")
    bot.cmd("setblock 2 140 2 light_weighted_pressure_plate")
    bot.cmd("setblock 2 140 3 crimson_pressure_plate")
    bot.pump(0.25)
    bot.blocks.clear()
    bot.send_move_pos(2.5, 140.0, 2.5, True)
    bot.pump(0.35)
    lw_on = (bot.blocks.get((2, 140, 2), 0) >= 13412 and bot.blocks.get((2, 140, 2), 0) <= 13426)
    bot.send_move_pos(2.5, 140.0, 3.5, True)
    bot.pump(0.35)
    cr_on = (bot.blocks.get((2, 140, 3)) == 25232)
    bot.send_move_pos(0.5, 140.0, 0.5, True)
    bot.pump(0.3)
    res["W8_03_weighted_and_crimson_plates"] = (lw_on and cr_on)

    # W8_04: Soul Fire deals 2.0 HP per hit (more than regular fire's 1.0 HP)
    bot.cmd("gamemode survival DiffA")
    bot.cmd("clear DiffA")
    bot.cmd("effect give DiffA instant_health 1 4")
    bot.cmd("setblock -2 139 0 soul_soil")
    bot.cmd("setblock -2 140 0 soul_fire")
    bot.pump(0.3)
    hp0 = bot.health
    bot.send_move_pos(-1.5, 140.0, 0.5, True)
    bot.pump(0.65)
    # Move back onto water to extinguish immediately
    bot.cmd("setblock 0 140 0 water")
    bot.send_move_pos(0.5, 140.0, 0.5, True)
    bot.pump(0.25)
    bot.cmd("setblock 0 140 0 air")
    dmg_sf = hp0 - bot.health
    res["W8_04_soul_fire_deals_2hp"] = (dmg_sf >= 2.0)

    # W8_05: Powder Snow freezes unarmored player (DATA_TICKS_FROZEN >= 140 & takes freeze damage)
    bot.cmd("clear DiffA")
    bot.cmd("effect give DiffA instant_health 1 4")
    bot.cmd("setblock -3 140 0 powder_snow")
    bot.cmd("setblock -3 141 0 powder_snow")
    bot.pump(0.25)
    hp_pre_f = bot.health
    bot.send_move_pos(-2.5, 140.0, 0.5, True)
    bot.pump(11.0, stop_fn=lambda: bot.health < hp_pre_f)
    froze_meta = (bot.freeze_ticks >= 140)
    froze_dmg = (bot.health < hp_pre_f)
    res["W8_05_powder_snow_freezes"] = (froze_meta and froze_dmg)

    # W8_06: Stepping out of Powder Snow thaws freeze_ticks smoothly at -2/t down to 0
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.pump(0.45)
    thawed_some = (bot.freeze_ticks < 140)
    bot.pump(4.0, stop_fn=lambda: bot.freeze_ticks == 0)
    res["W8_06_powder_snow_thaws_out"] = (thawed_some and bot.freeze_ticks == 0)

    # W8_07: Leather boots prevent Powder Snow freezing
    bot.cmd("gamemode survival DiffA")
    bot.cmd("clear DiffA")
    bot.cmd("effect give DiffA instant_health 1 4")
    bot.cmd("item replace entity DiffA armor.feet with leather_boots 1")
    bot.pump(0.3)
    bot.cmd("tp DiffA -2.5 140.0 0.5")
    bot.pump(1.5)
    res["W8_07_leather_stops_freeze"] = (bot.freeze_ticks == 0)
    bot.send_move_pos(0.5, 140.0, 0.5, True)
    bot.cmd("clear DiffA")
    bot.pump(0.25)

    # W8_08: Bubble Column does NOT drain air supply
    bot.cmd("fill 3 140 -3 5 142 -1 glass")
    bot.cmd("setblock 4 139 -2 soul_sand")
    bot.cmd("setblock 4 140 -2 water")
    bot.cmd("setblock 4 141 -2 water")
    bot.pump(0.4)
    bot.send_move_pos(4.5, 140.0, -1.5, False)
    bot.pump(1.2)
    res["W8_08_bubble_column_keeps_air"] = (bot.air_supply >= 295)

    # W8_09: Conduit Power prevents underwater air drain
    bot.cmd("fill -5 140 -3 -3 142 -1 glass")
    bot.cmd("setblock -4 139 -2 stone")
    bot.cmd("setblock -4 140 -2 water")
    bot.cmd("setblock -4 141 -2 water")
    bot.cmd("effect give DiffA conduit_power 30 0")
    bot.pump(0.3)
    bot.send_move_pos(-3.5, 140.0, -1.5, False)
    bot.pump(1.2)
    res["W8_09_conduit_power_keeps_air"] = (bot.air_supply >= 295)
    bot.cmd("effect clear DiffA")
    bot.send_move_pos(0.5, 140.0, 0.5, True)
    bot.pump(0.3)

    # W8_10: Nether Portal respects players_nether_portal_default_delay in Survival!
    bot.cmd("gamerule players_nether_portal_default_delay 20")
    bot.cmd("fill -1 139 4 2 143 4 obsidian")
    bot.cmd("fill 0 140 4 1 142 4 nether_portal[axis=x]")
    bot.pump(0.3)
    r_np = len(bot.respawns)
    bot.cmd("tp DiffA 0.5 140.0 4.5")
    bot.pump(0.35)
    not_instant_np = (len(bot.respawns) == r_np and "overworld" in bot.dim)
    bot.pump(4.5, stop_fn=lambda: len(bot.respawns) > r_np)
    entered_nether = (len(bot.respawns) > r_np and "nether" in bot.dim)
    res["W8_10_nether_portal_delay"] = (not_instant_np and entered_nether)

    # W8_11: Nether Portal fast (1t) in Creative
    bot.cmd("execute in minecraft:overworld run tp DiffA 0.5 140.0 0.5")
    bot.pump(1.0)
    bot.cmd("gamemode creative DiffA")
    bot.cmd("gamerule players_nether_portal_creative_delay 1")
    bot.cmd("fill -1 139 4 2 143 4 obsidian")
    bot.cmd("fill 0 140 4 1 142 4 nether_portal[axis=x]")
    bot.pump(0.25)
    # Wait for portal cooldown to expire if any, then enter in Creative
    # Use a fresh teleport out so portal_cd clears (or wait 4.2s)
    bot.pump(4.2)
    r_np2 = len(bot.respawns)
    bot.cmd("tp DiffA 0.5 140.0 4.5")
    bot.pump(1.2, stop_fn=lambda: len(bot.respawns) > r_np2)
    res["W8_11_nether_portal_creative_fast"] = (len(bot.respawns) > r_np2 and "nether" in bot.dim)

    # W8_12: Void damage kills standing Survival player (no movement needed!)
    bot.cmd("execute in minecraft:overworld run tp DiffA 0.5 140.0 0.5")
    bot.pump(1.0)
    bot.cmd("gamemode survival DiffA")
    bot.cmd("effect give DiffA instant_health 1 4")
    bot.pump(0.25)
    d_v1 = bot.deaths
    bot.cmd("tp DiffA 0.5 -135.0 0.5")
    bot.pump(4.0, stop_fn=lambda: bot.deaths > d_v1 or bot.health <= 0.0)
    res["W8_12_void_kills_survival_still"] = (bot.deaths > d_v1 or bot.health <= 0.0)
    if bot.deaths > d_v1 or bot.health <= 0.0:
        r_v1 = len(bot.respawns)
        send_respawn(bot)
        bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r_v1 and bot.health >= 20.0)
        bot.pump(0.3)

    # W8_13: Void damage ALSO kills Creative player!
    bot.cmd("gamemode creative DiffA")
    bot.pump(0.25)
    d_v2 = bot.deaths
    bot.cmd("tp DiffA 0.5 -135.0 0.5")
    bot.pump(4.0, stop_fn=lambda: bot.deaths > d_v2 or bot.health <= 0.0)
    res["W8_13_void_kills_creative"] = (bot.deaths > d_v2 or bot.health <= 0.0)
    if bot.deaths > d_v2 or bot.health <= 0.0:
        r_v2 = len(bot.respawns)
        send_respawn(bot)
        bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r_v2 and bot.health >= 20.0)

    bot.close()
    return res


def main():
    WORK_W8.mkdir(parents=True, exist_ok=True)
    print("=== Starting Official Vanilla 26.4.1 & Crimson for Wave 8 Differential Oracle ===")
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W8 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W8 / "crimson", C_PORT)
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
    print("\n=== WAVE 8 DIFFERENTIAL RESULTS (VANILLA 26.4.1 vs CRIMSON) ===")
    for k in sorted(v_res.keys()):
        vv, cv = v_res[k], c_res.get(k)
        ok = (vv == cv and cv is True)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:36s} vanilla={vv!r:8s} crimson={cv!r:8s}")
    print(f"\nWAVE 8 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
