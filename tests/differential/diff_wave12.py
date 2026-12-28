#!/usr/bin/env python3
"""Wave 12 Vanilla 26.4.1 vs Crimson Redstone, Hoppers, Furnaces, Dispensers & Comparators Oracle."""
import sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W12 = Path("/home/kenn/projects/crimson-diff-work/wave12")
V_PORT = 26521
C_PORT = 26522


class RSBot(dv.DiffBot):
    def cmd(self, text: str):
        super().cmd(text)
        self.pump(0.08)

    def __init__(self, name, host, port):
        super().__init__(name, host, port)
        self.slots = {}
        self.open_cid = 0
        self.state_ids = {}
        self.exp_count = 0

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 61:  # OPEN_SCREEN
                self.open_cid = b.read_varint()
            elif pid == 18:  # CONTAINER_CLOSE
                cid = b.read_varint()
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
            elif pid == 37:  # EXPLODE
                self.exp_count += 1
        except Exception:
            pass


def open_container(bot, x, y, z, seq=1):
    bot.open_cid = 0
    w = proto.Writer()
    w.varint(66); w.varint(0); w.pos(x, y, z); w.varint(1)
    w.f32(0.5); w.f32(0.5); w.f32(0.5); w.bool(False); w.bool(False); w.varint(seq)
    bot.send_raw_packet(w.bytes())
    bot.pump(0.4, stop_fn=lambda: bot.open_cid > 0)
    return bot.open_cid


def close_container(bot, cid):
    if cid <= 0: return
    w = proto.Writer()
    w.varint(19); w.varint(cid)
    bot.send_raw_packet(w.bytes())
    bot.open_cid = 0
    bot.pump(0.1)


def click_slot(bot, cid, slot, button=0, mode=0):
    w = proto.Writer()
    w.varint(18); w.varint(cid); w.varint(bot.state_ids.get(cid, 0))
    w.i16(slot); w.i8(button); w.varint(mode); w.varint(0); w.bool(False)
    bot.send_raw_packet(w.bytes())


def put_hotbar0_into_container(bot, x, y, z, cont_slots, target_slot, seq=1):
    cid = open_container(bot, x, y, z, seq=seq)
    if cid <= 0:
        return False
    # Hotbar slot 0 is at menu index cont_slots + 27
    hb0 = cont_slots + 27
    click_slot(bot, cid, hb0, 0, 0); bot.pump(0.15)
    click_slot(bot, cid, target_slot, 0, 0); bot.pump(0.15)
    close_container(bot, cid)
    return True


def read_container_total(bot, x, y, z, n_slots, item_id=None, seq=1):
    cid = open_container(bot, x, y, z, seq=seq)
    if cid <= 0:
        return -1
    bot.pump(0.25)
    tot = 0
    for i in range(n_slots):
        iid, cnt = bot.slots.get((cid, i), (0, 0))
        if cnt > 0 and (item_id is None or iid == item_id):
            tot += cnt
    close_container(bot, cid)
    return tot


def wire_power(st: int) -> int:
    # MC 26.4.1 redstone_wire states: 3934..=5229 (1296 states = 81*16; power = ((st - 3934) // 9) % 16)
    if 5567 <= st <= 6862:
        return ((st - 5567) // 9) % 16
    return -1


def run_suite(label, host, port):
    res = {}
    bot = RSBot("DiffA", host, port)
    bot.login_and_enter_play()
    bot.pump(1.2, stop_fn=lambda: len(bot.chunks) >= 9 and bot.eid > 0)

    bot.cmd("gamerule do_mob_spawning false")
    bot.cmd("gamemode creative DiffA")
    bot.cmd("fill -12 138 -12 12 139 12 stone")
    bot.cmd("fill -12 140 -12 12 150 12 air")
    bot.cmd("tp DiffA 0.5 140.0 2.5")
    bot.pump(0.6)

    # W12_01: Hopper pulls from chest above and pushes into chest below
    bot.cmd("setblock 0 140 0 chest")
    bot.cmd("setblock 0 141 0 hopper[facing=down,enabled=true]")
    bot.cmd("setblock 0 142 0 chest")
    bot.cmd("clear DiffA")
    bot.cmd("give DiffA diamond 3")
    bot.pump(0.3)
    put_hotbar0_into_container(bot, 0, 142, 0, 27, 0, seq=1)
    bot.pump(1.6)
    moved_cnt = read_container_total(bot, 0, 140, 0, 27, seq=2)
    res["W12_01_hopper_chest_to_chest"] = (moved_cnt >= 2)

    # W12_02: Redstone block locks hopper (enabled=false) and stops transfer; removing resumes!
    bot.cmd("fill -2 140 -2 2 144 2 air")
    bot.cmd("setblock 0 140 0 chest")
    bot.cmd("setblock 0 141 0 hopper[facing=down,enabled=true]")
    bot.cmd("setblock 0 142 0 chest")
    bot.cmd("setblock 1 141 0 redstone_block")
    bot.pump(0.35)
    locked_st = bot.get_block(0, 141, 0)
    is_locked_state = (13498 <= locked_st <= 13502)
    bot.cmd("clear DiffA")
    bot.cmd("give DiffA emerald 3")
    bot.pump(0.2)
    put_hotbar0_into_container(bot, 0, 142, 0, 27, 0, seq=3)
    bot.pump(0.9)
    while_locked = read_container_total(bot, 0, 140, 0, 27, seq=4)
    bot.cmd("setblock 1 141 0 air")
    bot.pump(1.4)
    unlocked_st = bot.get_block(0, 141, 0)
    after_unlock = read_container_total(bot, 0, 140, 0, 27, seq=5)
    res["W12_02_hopper_redstone_lock"] = (is_locked_state and while_locked == 0 and (13493 <= unlocked_st <= 13497) and after_unlock >= 1)

    # W12_03 + W12_04: Full auto-smelter (top hopper -> blast_furnace <- side hopper coal -> bottom hopper -> chest) + lit=true toggle!
    bot.cmd("fill -3 140 -3 3 145 3 air")
    bot.cmd("setblock 0 140 0 chest")
    bot.cmd("setblock 0 141 0 hopper[facing=down,enabled=true]")
    bot.cmd("setblock 0 142 0 blast_furnace[facing=south,lit=false]")
    bot.cmd("setblock 0 143 0 hopper[facing=down,enabled=true]")
    bot.cmd("setblock 1 142 0 hopper[facing=west,enabled=true]")
    bot.pump(0.3)
    # Put 1 stick (50 ticks burn in blast_furnace = 2.5s? No, coal=800t, use 1 oak_planks=150t=7.5s, cooks 1 raw_iron in 100t=5s!)
    bot.cmd("clear DiffA")
    bot.cmd("give DiffA raw_iron 1")
    bot.pump(0.2)
    put_hotbar0_into_container(bot, 0, 143, 0, 5, 0, seq=6)
    bot.cmd("clear DiffA")
    bot.cmd("give DiffA oak_planks 1")
    bot.pump(0.2)
    put_hotbar0_into_container(bot, 1, 142, 0, 5, 0, seq=7)
    bot.pump(1.2)
    bf_lit_st = bot.get_block(0, 142, 0)
    bf_was_lit = (24948 <= bf_lit_st <= 24955 and ((bf_lit_st - 24948) % 2 == 0))
    # Wait for smelt (100t = 5.0s) + hopper pull + fuel finish (150t = 7.5s)
    bot.pump(7.5)
    bf_end_st = bot.get_block(0, 142, 0)
    bf_went_unlit = (24948 <= bf_end_st <= 24955 and ((bf_end_st - 24948) % 2 == 1))
    ingots_in_chest = read_container_total(bot, 0, 140, 0, 27, item_id=1041, seq=8)
    res["W12_03_hopper_auto_smelter"] = (ingots_in_chest == 1)
    res["W12_04_furnace_lit_toggle"] = (bf_was_lit and bf_went_unlit)

    # W12_05: Blast furnace refuses food (beef), Smoker cooks beef -> cooked_beef and refuses raw_iron!
    bot.cmd("fill -3 140 -3 3 145 3 air")
    bot.cmd("setblock 0 140 0 blast_furnace[facing=south,lit=false]")
    bot.cmd("setblock 2 140 0 smoker[facing=south,lit=false]")
    bot.pump(0.25)
    # Try beef + coal in blast_furnace -> must NOT light up
    bot.cmd("clear DiffA"); bot.cmd("give DiffA beef 1"); bot.pump(0.15)
    put_hotbar0_into_container(bot, 0, 140, 0, 3, 0, seq=9)
    bot.cmd("clear DiffA"); bot.cmd("give DiffA coal 1"); bot.pump(0.15)
    put_hotbar0_into_container(bot, 0, 140, 0, 3, 1, seq=10)
    # Put raw_iron + coal in smoker -> must NOT light up
    bot.cmd("clear DiffA"); bot.cmd("give DiffA raw_iron 1"); bot.pump(0.15)
    put_hotbar0_into_container(bot, 2, 140, 0, 3, 0, seq=11)
    bot.cmd("clear DiffA"); bot.cmd("give DiffA coal 1"); bot.pump(0.15)
    put_hotbar0_into_container(bot, 2, 140, 0, 3, 1, seq=12)
    bot.pump(0.6)
    bf_refused = ((bot.get_block(0, 140, 0) - 24948) % 2 == 1)
    sm_refused = ((bot.get_block(2, 140, 0) - 24940) % 2 == 1)
    res["W12_05_blast_and_smoker_filter"] = (bf_refused and sm_refused)

    # W12_06: Dropper pushes directly into facing chest!
    bot.cmd("fill -3 140 -3 3 145 3 air")
    bot.cmd("setblock 0 140 0 dropper[facing=east,triggered=false]")
    bot.cmd("setblock 1 140 0 chest")
    bot.cmd("clear DiffA"); bot.cmd("give DiffA diamond 1"); bot.pump(0.2)
    put_hotbar0_into_container(bot, 0, 140, 0, 9, 0, seq=13)
    bot.cmd("setblock -1 140 0 redstone_block")
    bot.pump(0.5)
    dropper_in_chest = read_container_total(bot, 1, 140, 0, 27, seq=14)
    res["W12_06_dropper_pushes_into_chest"] = (dropper_in_chest == 1)

    # W12_07: Dispenser water_bucket places water (89), second trigger scoops water back!
    bot.cmd("fill -3 140 -3 3 145 3 air")
    bot.cmd("setblock 2 140 0 stone")
    bot.cmd("setblock 1 140 1 stone")
    bot.cmd("setblock 1 140 -1 stone")
    bot.cmd("setblock 0 140 0 dispenser[facing=east,triggered=false]")
    bot.cmd("clear DiffA"); bot.cmd("give DiffA water_bucket 1"); bot.pump(0.2)
    put_hotbar0_into_container(bot, 0, 140, 0, 9, 0, seq=15)
    bot.cmd("setblock -1 140 0 redstone_block")
    bot.pump(0.45)
    placed_water = (bot.get_block(1, 140, 0) == 89)
    bot.cmd("setblock -1 140 0 air")
    bot.pump(0.3)
    bot.cmd("setblock -1 140 0 redstone_block")
    bot.pump(0.45)
    scooped_air = (bot.get_block(1, 140, 0) == 0)
    res["W12_07_dispenser_water_bucket"] = (placed_water and scooped_air)

    # W12_08: Dispenser flint_and_steel sets fire on air over stone!
    bot.cmd("fill -3 140 -3 3 145 3 air")
    bot.cmd("setblock 0 140 0 dispenser[facing=east,triggered=false]")
    bot.cmd("clear DiffA"); bot.cmd("give DiffA flint_and_steel 1"); bot.pump(0.2)
    put_hotbar0_into_container(bot, 0, 140, 0, 9, 0, seq=16)
    bot.cmd("setblock -1 140 0 redstone_block")
    bot.pump(0.45)
    st_fire = bot.get_block(1, 140, 0)
    res["W12_08_dispenser_flint_and_steel"] = (4931 <= st_fire <= 5442)

    # W12_09: Dispenser bone_meal grows wheat!
    bot.cmd("fill -3 140 -3 3 145 3 air")
    bot.cmd("setblock 1 139 0 farmland[moisture=7]")
    bot.cmd("setblock 1 140 0 wheat[age=0]")
    bot.cmd("setblock 0 140 0 dispenser[facing=east,triggered=false]")
    bot.cmd("clear DiffA"); bot.cmd("give DiffA bone_meal 1"); bot.pump(0.2)
    put_hotbar0_into_container(bot, 0, 140, 0, 9, 0, seq=17)
    bot.cmd("setblock -1 140 0 redstone_block")
    bot.pump(0.45)
    st_wheat = bot.get_block(1, 140, 0)
    res["W12_09_dispenser_bone_meal"] = (st_wheat > 6867 and st_wheat <= 6874)

    # W12_10: Comparator analog output for Cake (14), Water Cauldron level=2 (2), Composter level=5 (5)!
    bot.cmd("fill -3 139 -3 6 139 3 stone")
    bot.cmd("fill -3 140 -3 6 145 3 air")
    # Cake at (0,140,0) -> comparator at (1,140,0) facing west (reads from west, outputs east) -> wire at (2,140,0)
    bot.cmd("setblock 0 140 0 cake[bites=0]")
    bot.cmd("setblock 1 140 0 comparator[facing=west,mode=compare]")
    bot.cmd("setblock 2 140 0 redstone_wire")
    bot.pump(0.45)
    p_cake = wire_power(bot.get_block(2, 140, 0))
    # Water cauldron level=2 -> signal 2
    bot.cmd("setblock 0 140 0 water_cauldron[level=2]")
    bot.pump(0.45)
    p_caul = wire_power(bot.get_block(2, 140, 0))
    # Composter level=5 -> signal 5
    bot.cmd("setblock 0 140 0 composter[level=5]")
    bot.pump(0.45)
    p_comp = wire_power(bot.get_block(2, 140, 0))
    print(f"  [{label}] W12_10 comparator wire powers: cake={p_cake} caul={p_caul} comp={p_comp}", flush=True)
    res["W12_10_comparator_analog_signals"] = (p_cake == 14 and p_caul == 2 and p_comp == 5)

    # W12_11: Underwater TNT deals zero block damage to surrounding stone!
    bot.cmd("fill -4 140 -4 4 146 4 air")
    bot.cmd("fill -2 140 -2 2 142 2 stone")
    bot.cmd("setblock 0 141 0 water")
    bot.cmd("setblock 0 142 0 air")
    bot.exp_count = 0
    bot.cmd("summon tnt 0.5 141.0 0.5 {fuse:15}")
    bot.pump(1.4, stop_fn=lambda: bot.exp_count > 0)
    bot.pump(0.3)
    stone_intact = (bot.get_block(1, 141, 0) == 1 and bot.get_block(-1, 141, 0) == 1 and bot.get_block(0, 140, 0) == 1)
    res["W12_11_underwater_tnt_no_break"] = (bot.exp_count > 0 and stone_intact)

    bot.close()
    return res


def main():
    WORK_W12.mkdir(parents=True, exist_ok=True)
    print("=== Starting Official Vanilla 26.4.1 & Crimson for Wave 12 Redstone/Containers Oracle ===")
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W12 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W12 / "crimson", C_PORT)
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
    print("\n=== WAVE 12 REDSTONE & CONTAINERS RESULTS (VANILLA 26.4.1 vs CRIMSON) ===")
    for k in sorted(v_res.keys()):
        vv, cv = v_res[k], c_res.get(k)
        ok = (vv == cv and cv is True)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:36s} vanilla={vv!r:8s} crimson={cv!r:8s}")
    print(f"\nWAVE 12 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
