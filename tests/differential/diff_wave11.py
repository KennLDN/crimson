#!/usr/bin/env python3
"""Wave 11 Vanilla 26.4.1 vs Crimson 2-Player Multiplayer Differential Oracle:
Mutual visibility, movement sync, sneak shared-flag broadcast, equipment broadcast,
shared chest live slot sync, breaking open chest closes other viewer's screen,
PvP damage + gamerule pvp false, team friendlyFire false/true, item drop + pickup by peer,
chat broadcast, and disconnect entity removal.
"""
import sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W11 = Path("/home/kenn/projects/crimson-diff-work/wave11")
V_PORT = 26511
C_PORT = 26512


class MPBot(dv.DiffBot):
    def __init__(self, name: str, host: str, port: int):
        super().__init__(name, host, port)
        self.seen_eids = {}       # eid -> (etype, x, y, z)
        self.mp_removed = set()
        self.peer_flags = {}      # eid -> flags byte
        self.peer_equip = {}      # (eid, slot) -> item_id
        self.slots = {}           # (cid, slot) -> (item_id, count)
        self.open_cid = 0
        self.closed_cids = []
        self.state_ids = {}
        self.peer_chats = []
        self.take_events = []

    def _handle_play_packet(self, pid: int, payload: bytes):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 1:  # ADD_ENTITY
                eid = b.read_varint()
                _u = b.read_bytes(16)
                et = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                self.seen_eids[eid] = [et, ex, ey, ez]
                self.mp_removed.discard(eid)
            elif pid == 36:  # ENTITY_POSITION_SYNC (Protocol 779)
                eid = b.read_varint()
                _path = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                if eid in self.seen_eids:
                    self.seen_eids[eid][1] = ex
                    self.seen_eids[eid][2] = ey
                    self.seen_eids[eid][3] = ez
            elif pid == 129:  # TELEPORT_ENTITY (Protocol 779)
                eid = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                if eid in self.seen_eids:
                    self.seen_eids[eid][1] = ex
                    self.seen_eids[eid][2] = ey
                    self.seen_eids[eid][3] = ez
            elif pid == 55 or pid == 56:  # MOVE_ENTITY_POS / POS_ROT (Protocol 779 VecDelta)
                eid = b.read_varint()
                flags = b.read_varint()
                steps = flags >> 1
                dx = dy = dz = 0.0
                if steps <= 0:
                    dx = b.read_i16() / 4096.0
                    dy = b.read_i16() / 4096.0
                    dz = b.read_i16() / 4096.0
                else:
                    _hf = b.read_bool()
                    for _ in range(steps):
                        _dt = b.read_varint()
                        dx += b.read_i16() / 4096.0
                        dy += b.read_i16() / 4096.0
                        dz += b.read_i16() / 4096.0
                if eid in self.seen_eids:
                    self.seen_eids[eid][1] += dx
                    self.seen_eids[eid][2] += dy
                    self.seen_eids[eid][3] += dz
            elif pid == 128:  # TAKE_ITEM_ENTITY
                _ieid = b.read_varint()
                ceid = b.read_varint()
                self.take_events.append(ceid)
            elif pid == 79:  # REMOVE_ENTITIES
                cnt = b.read_varint()
                for _ in range(cnt):
                    eid = b.read_varint()
                    self.seen_eids.pop(eid, None)
                    self.mp_removed.add(eid)
            elif pid == 102:  # SET_ENTITY_DATA
                eid = b.read_varint()
                while True:
                    idx = b.read_u8()
                    if idx == 0xFF: break
                    ser = b.read_varint()
                    if ser == 0:
                        v = b.read_u8()
                        if idx == 0:
                            self.peer_flags[eid] = v
                    else:
                        break
            elif pid == 105:  # SET_EQUIPMENT
                eid = b.read_varint()
                while True:
                    sb = b.read_u8()
                    slot = sb & 0x7F
                    st = b.read_slot()
                    self.peer_equip[(eid, slot)] = st["item_id"] if st and st.get("count", 0) > 0 else 0
                    if (sb & 0x80) == 0:
                        break
            elif pid == 61:  # OPEN_SCREEN
                self.open_cid = b.read_varint()
            elif pid == 18:  # CONTAINER_CLOSE
                cid = b.read_varint()
                self.closed_cids.append(cid)
                if cid == self.open_cid:
                    self.open_cid = 0
            elif pid == 19:  # CONTAINER_SET_CONTENT
                cid = b.read_varint()
                sid = b.read_varint()
                self.state_ids[cid] = sid
                cnt = b.read_varint()
                for i in range(cnt):
                    st = b.read_slot()
                    self.slots[(cid, i)] = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
            elif pid == 21:  # CONTAINER_SET_SLOT
                cid = b.read_varint()
                sid = b.read_varint()
                self.state_ids[cid] = sid
                slot = b.read_i16()
                st = b.read_slot()
                self.slots[(cid, slot)] = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
            elif pid == 125 or pid == 65 or pid == 32:  # SYSTEM_CHAT / PLAYER_CHAT / DISGUISED_CHAT
                self.peer_chats.append(payload)
        except Exception:
            pass


def pump_both(a, b, dur=0.4, stop_fn=None):
    end = time.time() + dur
    while time.time() < end:
        a.pump(0.02)
        b.pump(0.02)
        if stop_fn and stop_fn():
            break


def send_use_item_on(bot, x, y, z, face=1, hand=0, seq=1):
    w = proto.Writer()
    w.varint(66); w.varint(hand); w.pos(x, y, z); w.varint(face)
    w.f32(0.5); w.f32(0.5); w.f32(0.5); w.bool(False); w.bool(False); w.varint(seq)
    bot.send_raw_packet(w.bytes())


def send_click(bot, cid, slot, button=0, mode=0):
    w = proto.Writer()
    w.varint(18); w.varint(cid); w.varint(bot.state_ids.get(cid, 0))
    w.i16(slot); w.i8(button); w.varint(mode); w.varint(0); w.bool(False)
    bot.send_raw_packet(w.bytes())


def send_dig_creative(bot, x, y, z, seq=1):
    w = proto.Writer()
    w.varint(41); w.varint(0); w.pos(x, y, z); w.u8(1); w.varint(seq)
    bot.send_raw_packet(w.bytes())


def send_attack(bot, target_eid):
    w = proto.Writer()
    w.varint(1)   # SB_ATTACK (MC 26.4.1 Protocol 779)
    w.varint(target_eid)
    bot.send_raw_packet(w.bytes())


def send_player_input(bot, sneak=False, sprint=False):
    # MC 26.4.1 SB_PLAYER_INPUT (43) bitmask: fwd=1, back=2, left=4, right=8, jump=16, shift=32, sprint=64
    flags = (32 if sneak else 0) | (64 if sprint else 0)
    w = proto.Writer()
    w.varint(43)
    w.u8(flags)
    bot.send_raw_packet(w.bytes())


def send_drop_item(bot):
    w = proto.Writer()
    w.varint(41); w.varint(4); w.pos(0, 0, 0); w.u8(0); w.varint(0)
    bot.send_raw_packet(w.bytes())


def send_held(bot, slot):
    w = proto.Writer()
    w.varint(54); w.i16(slot)
    bot.send_raw_packet(w.bytes())


def run_suite(label: str, host: str, port: int) -> dict:
    res = {}
    a = MPBot("DiffA", host, port)
    b = MPBot("DiffB", host, port)
    a.login_and_enter_play()
    a.pump(1.2, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)
    b.login_and_enter_play()
    pump_both(a, b, 1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0 and a.eid in b.seen_eids and b.eid in a.seen_eids)

    a.cmd("gamerule do_mob_spawning false")
    a.cmd("gamerule natural_health_regeneration false")
    a.cmd("gamerule pvp true")
    a.cmd("fill -8 139 -8 8 139 8 stone")
    a.cmd("fill -8 140 -8 8 145 8 air")
    a.cmd("gamemode survival DiffA")
    a.cmd("gamemode survival DiffB")
    a.cmd("tp DiffA 0.5 140.0 0.5")
    a.cmd("tp DiffB 2.5 140.0 0.5")
    pump_both(a, b, 0.8)

    # W11_01: Mutual visibility
    res["W11_01_mutual_visibility"] = (a.eid in b.seen_eids and b.eid in a.seen_eids)

    # W11_02: Movement sync (A moves to (0.5, 140, 3.5) -> B sees A move!)
    a.send_move_pos(0.5, 140.0, 2.0, True)
    pump_both(a, b, 0.25)
    a.send_move_pos(0.5, 140.0, 3.5, True)
    pump_both(a, b, 0.45)
    pos_a_in_b = b.seen_eids.get(a.eid, [0, 0, 0, 0])
    res["W11_02_move_sync"] = (abs(pos_a_in_b[3] - 3.5) < 0.8)

    # W11_03: Sneak shared-flag (0x02) broadcast to peer!
    b.peer_flags.clear()
    send_player_input(a, sneak=True)
    pump_both(a, b, 0.4)
    sneak_on = ((b.peer_flags.get(a.eid, 0) & 0x02) != 0)
    send_player_input(a, sneak=False)
    pump_both(a, b, 0.4)
    sneak_off = ((b.peer_flags.get(a.eid, 0xFF) & 0x02) == 0)
    res["W11_03_sneak_broadcast"] = (sneak_on and sneak_off)

    # W11_04: Equipment sync (A equips diamond_sword & diamond_chestplate -> B sees SET_EQUIPMENT!)
    a.cmd("clear DiffA")
    b.peer_equip.clear()
    a.cmd("item replace entity DiffA weapon.mainhand with diamond_sword 1")
    a.cmd("item replace entity DiffA armor.chest with diamond_chestplate 1")
    pump_both(a, b, 0.45)
    saw_equip = (b.peer_equip.get((a.eid, 0), 0) != 0 and b.peer_equip.get((a.eid, 4), 0) != 0)
    res["W11_04_equipment_sync"] = saw_equip

    # W11_05: Shared chest LIVE slot sync between A and B!
    a.cmd("clear DiffA")
    a.cmd("clear DiffB")
    a.cmd("tp DiffA 0.5 140.0 0.5")
    a.cmd("tp DiffB 2.5 140.0 0.5")
    a.cmd("setblock 1 140 0 chest")
    a.cmd("give DiffA diamond 4")
    pump_both(a, b, 0.4)
    send_use_item_on(a, 1, 140, 0, face=1, hand=0, seq=10)
    send_use_item_on(b, 1, 140, 0, face=1, hand=0, seq=10)
    pump_both(a, b, 0.45)
    cid_a, cid_b = a.open_cid, b.open_cid
    live_sync = False
    if cid_a > 0 and cid_b > 0:
        # A clicks hotbar slot 0 (menu slot 54 in 27+36=63 chest) then chest slot 0
        send_click(a, cid_a, 54, 0, 0); pump_both(a, b, 0.2)
        send_click(a, cid_a, 0, 0, 0); pump_both(a, b, 0.35)
        live_sync = (b.slots.get((cid_b, 0), (0, 0))[1] == 4)
    res["W11_05_shared_chest_live_sync"] = live_sync

    # W11_06: Breaking open chest closes B's screen!
    a.cmd("gamemode creative DiffA")
    pump_both(a, b, 0.25)
    b.closed_cids.clear()
    send_dig_creative(a, 1, 140, 0, seq=11)
    pump_both(a, b, 0.45)
    res["W11_06_break_chest_closes_peer"] = (cid_b in b.closed_cids or b.open_cid == 0)

    # W11_07: PvP damage when pvp=true, blocked when pvp=false!
    a.cmd("gamemode survival DiffA")
    a.cmd("gamemode survival DiffB")
    a.cmd("clear DiffA")
    a.cmd("clear DiffB")
    a.cmd("effect give DiffB instant_health 1 4")
    a.cmd("tp DiffA 0.5 140.0 0.5")
    a.cmd("tp DiffB 2.0 140.0 0.5")
    pump_both(a, b, 0.4)
    hp0 = b.health
    send_attack(a, b.eid)
    pump_both(a, b, 0.45)
    pvp_hit = (b.health < hp0)

    a.cmd("gamerule pvp false")
    a.cmd("effect give DiffB instant_health 1 4")
    pump_both(a, b, 0.4)
    hp1 = b.health
    send_attack(a, b.eid)
    pump_both(a, b, 0.45)
    pvp_blocked = (b.health == hp1)
    res["W11_07_pvp_and_gamerule"] = (pvp_hit and pvp_blocked)

    # W11_08: Team friendlyFire false blocks PvP, true allows PvP!
    a.cmd("gamerule pvp true")
    a.cmd("team add squad")
    a.cmd("team join squad DiffA")
    a.cmd("team join squad DiffB")
    a.cmd("team modify squad friendlyFire false")
    a.cmd("effect give DiffB instant_health 1 4")
    pump_both(a, b, 0.4)
    hp2 = b.health
    send_attack(a, b.eid)
    pump_both(a, b, 0.45)
    ff_blocked = (b.health == hp2)

    a.cmd("team modify squad friendlyFire true")
    pump_both(a, b, 0.25)
    send_attack(a, b.eid)
    pump_both(a, b, 0.45)
    ff_allowed = (b.health < hp2)
    a.cmd("team remove squad")
    res["W11_08_team_friendly_fire"] = (ff_blocked and ff_allowed)

    # W11_09: A drops diamond -> B walks onto it and picks it up!
    a.cmd("clear DiffA")
    a.cmd("clear DiffB")
    a.cmd("tp DiffA 0.5 140.0 0.5 0 90")
    a.cmd("tp DiffB 5.5 140.0 0.5")
    a.cmd("give DiffA diamond 1")
    pump_both(a, b, 0.35)
    b.take_events.clear()
    b.slots.clear()
    known_eids = set(b.seen_eids.keys())
    send_held(a, 0)
    send_drop_item(a)
    pump_both(a, b, 0.5)
    # Find dropped item entity position (if seen), else default (0.5, 140.0, 0.5)
    drop_pos = (0.5, 140.0, 0.5)
    for eid, info in b.seen_eids.items():
        if eid not in known_eids:
            drop_pos = (info[1], info[2], info[3])
            break
    # Move A away and move B onto dropped item position!
    a.cmd("tp DiffA -6.5 140.0 0.5")
    pump_both(a, b, 0.25)
    b.cmd(f"tp DiffB {drop_pos[0]:.2f} 140.0 {drop_pos[2]:.2f}")
    pump_both(a, b, 1.8, stop_fn=lambda: (b.eid in b.take_events) or any(v[1] > 0 for (c_i, sl), v in b.slots.items() if c_i in (0, -2)))
    b_got_item = (b.eid in b.take_events) or any(v[1] > 0 for (c_i, sl), v in b.slots.items() if c_i in (0, -2))
    res["W11_09_drop_and_peer_pickup"] = b_got_item

    # W11_10: Disconnect removes peer entity from B!
    a_eid = a.eid
    a.close()
    b.pump(1.0, stop_fn=lambda: a_eid in b.mp_removed)
    res["W11_10_disconnect_removes_entity"] = (a_eid in b.mp_removed)

    b.close()
    return res


def main():
    WORK_W11.mkdir(parents=True, exist_ok=True)
    print("=== Starting Official Vanilla 26.4.1 & Crimson for Wave 11 2-Player Multiplayer Oracle ===")
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W11 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W11 / "crimson", C_PORT)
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
    print("\n=== WAVE 11 2-PLAYER MULTIPLAYER RESULTS (VANILLA 26.4.1 vs CRIMSON) ===")
    for k in sorted(v_res.keys()):
        vv, cv = v_res[k], c_res.get(k)
        ok = (vv == cv and cv is True)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:36s} vanilla={vv!r:8s} crimson={cv!r:8s}")
    print(f"\nWAVE 11 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
