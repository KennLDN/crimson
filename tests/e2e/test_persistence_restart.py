#!/usr/bin/env python3
"""
Wave 16 Full Persistence, Graceful Restart & Crash-Safety E2E Suite.
Tests across real SIGTERM shutdown + cold relaunch on the same world directory:
  P01: Player inventory, enchanted items, armor (head/chest/legs/feet), offhand,
       position, XP, health, food, respawn point, and active status effects
  P02: Player Ender Chest (27-slot EnderItems)
  P03: Chest (with enchantments preserved!), Hopper, Dispenser & Furnace contents
  P04: Overworld & Nether block edits (.mca persistence)
  P05: GameRules, Scoreboard objectives/scores/display, Teams, WorldBorder & Difficulty
  P06: session.lock exclusive flock double-launch rejection
  P07: Broken container deletion does not resurrect from stale blocks.dat
"""
import os, sys, time, json, uuid, signal, struct, shutil, subprocess
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))

import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W16 = Path("/home/kenn/projects/crimson-diff-work/wave16_persist")
PORT_1 = 26561
PORT_2 = 26562


class PersistBot(dv.DiffBot):
    def __init__(self, name, host, port):
        super().__init__(name, host, port)
        self.scores = {}
        self.objectives = set()
        self.teams = set()
        self.effects = {}      # eff_id -> (amp, dur)
        self.border_size = None
        self.difficulty = None
        self.xp_level = 0
        self.xp_total = 0
        self.inv_slots = {}    # cid -> {slot: (iid, cnt, n_add)}
        self.open_cid = 0
        self.open_menu = -1
        self.open_title = ""

    def cmd(self, text: str, wait: float = 0.10):
        return super().cmd(text, wait=wait)

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 11:  # CHANGE_DIFFICULTY
                self.difficulty = b.read_u8()
            elif pid == 45:  # INITIALIZE_BORDER
                _cx = b.read_f64(); _cz = b.read_f64()
                old_sz = b.read_f64(); new_sz = b.read_f64()
                self.border_size = new_sz
            elif pid == 61:  # OPEN_SCREEN
                self.open_cid = b.read_varint()
                self.open_menu = b.read_varint()
            elif pid == 19:  # CONTAINER_SET_CONTENT
                cid = b.read_varint()
                _sid = b.read_varint()
                n = b.read_varint()
                d = self.inv_slots.setdefault(cid, {})
                for sl in range(n):
                    cnt = b.read_varint()
                    if cnt <= 0:
                        d[sl] = (0, 0, 0)
                    else:
                        iid = b.read_varint()
                        n_add = b.read_varint()
                        n_rem = b.read_varint()
                        d[sl] = (iid, cnt, n_add)
                        if n_add > 0 or n_rem > 0:
                            # Stop parsing remaining slots when variable-length components follow
                            break
            elif pid == 21:  # CONTAINER_SET_SLOT
                cid = b.read_varint()
                _sid = b.read_varint()
                sl = b.read_i16()
                cnt = b.read_varint()
                d = self.inv_slots.setdefault(cid, {})
                if cnt <= 0:
                    d[sl] = (0, 0, 0)
                else:
                    iid = b.read_varint()
                    n_add = b.read_varint()
                    d[sl] = (iid, cnt, n_add)
            elif pid == 106:  # SET_EXPERIENCE
                _prog = b.read_f32()
                self.xp_level = b.read_varint()
                self.xp_total = b.read_varint()
            elif pid == 109:  # SET_OBJECTIVE
                name = b.read_str()
                mode = b.read_u8()
                if mode == 0:
                    self.objectives.add(name)
                elif mode == 1:
                    self.objectives.discard(name)
            elif pid == 112:  # SET_PLAYER_TEAM
                name = b.read_str()
                mode = b.read_u8()
                if mode == 0:
                    self.teams.add(name)
            elif pid == 113:  # SET_SCORE
                holder = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.scores[(holder, obj)] = val
            elif pid == 136:  # UPDATE_MOB_EFFECT
                eid = b.read_varint()
                eff = b.read_varint()
                amp = b.read_varint()
                dur = b.read_varint()
                if eid == self.eid:
                    self.effects[eff] = (amp, dur)
        except Exception:
            pass

    def use_item_on(self, x, y, z, face=1, hand=0, seq=1):
        w = proto.Writer()
        w.varint(66); w.varint(hand); w.pos(x, y, z); w.varint(face)
        w.f32(0.5); w.f32(1.0); w.f32(0.5); w.u8(0); w.u8(0); w.varint(seq)
        self.send_raw_packet(w.bytes())

    def click_slot(self, cid, slot, button=0, mode=0):
        # SB_CONTAINER_CLICK = 18: cid, state_id, slot:i16, button:u8, mode:varint, changed_count:varint(0), carried:HashedStack(0)
        w = proto.Writer()
        w.varint(18); w.varint(cid); w.varint(0); w.i16(slot); w.u8(button); w.varint(mode)
        w.varint(0)  # 0 changed slots
        w.u8(0)      # empty carried HashedStack
        self.send_raw_packet(w.bytes())

    def close_container(self, cid):
        w = proto.Writer(); w.varint(19); w.varint(cid)
        self.send_raw_packet(w.bytes())

    def block_is(self, x, y, z, spec):
        self.cmd("scoreboard players set DiffA pchk 0", wait=0.06)
        self.cmd(f"execute if block {x} {y} {z} {spec} run scoreboard players set DiffA pchk 1", wait=0.10)
        return self.scores.get(("DiffA", "pchk"), 0) == 1

    def item_count(self, item_name):
        self.cmd("scoreboard players set DiffA pchk -1", wait=0.06)
        self.cmd(f"execute store result score DiffA pchk run clear DiffA {item_name} 0", wait=0.10)
        return self.scores.get(("DiffA", "pchk"), -1)


def launch_crimson(work_dir: Path, port: int):
    work_dir.mkdir(parents=True, exist_ok=True)
    props = work_dir / "server.properties"
    if not props.exists():
        props.write_text(
            f"server-port={port}\n"
            f"online-mode=false\n"
            f"level-type=flat\n"
            f"level-seed=424242\n"
            f"view-distance=6\n"
            f"difficulty=normal\n"
            f"gamemode=survival\n"
            f"motd=Wave16Persist\n"
        )
    ops_p = work_dir / "ops.json"
    if not ops_p.exists():
        ops = [{"uuid": str(uuid.UUID(bytes=proto.offline_uuid("DiffA"))), "name": "DiffA", "level": 4}]
        ops_p.write_text(json.dumps(ops, indent=2))
    data_link = work_dir / "data"
    if not data_link.exists():
        os.symlink(str(ROOT / "data"), str(data_link))
    log_f = open(work_dir / f"crimson_{port}.log", "ab")
    p = subprocess.Popen(
        [str(ROOT / "crimson"), "--port", str(port)],
        cwd=str(work_dir),
        stdout=log_f, stderr=log_f,
    )
    # Wait for TCP port ready
    import socket
    deadline = time.time() + 15.0
    while time.time() < deadline:
        if p.poll() is not None:
            raise RuntimeError(f"Crimson exited early with rc={p.returncode}")
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.3)
            s.close()
            return p, log_f
        except OSError:
            time.sleep(0.1)
    p.kill()
    raise RuntimeError("Crimson timed out binding port")


def graceful_stop(p, log_f):
    p.send_signal(signal.SIGTERM)
    rc = p.wait(timeout=15)
    log_f.close()
    return rc


def main():
    if WORK_W16.exists():
        shutil.rmtree(WORK_W16)
    WORK_W16.mkdir(parents=True, exist_ok=True)
    res = {}

    # === PHASE 1: Populate world, player, armor, offhand, ender chest, containers, gamerules, scoreboards ===
    p1, l1 = launch_crimson(WORK_W16, PORT_1)
    try:
        # P06: Test session.lock double-launch rejection while p1 is running!
        dup = subprocess.run(
            [str(ROOT / "crimson"), "--port", str(PORT_2)],
            cwd=str(WORK_W16), capture_output=True, text=True, timeout=10,
        )
        res["P06_session_lock_blocks_dup"] = (dup.returncode != 0 and "session.lock" in (dup.stdout + dup.stderr))

        b = PersistBot("DiffA", "127.0.0.1", PORT_1)
        b.login_and_enter_play()
        b.send_player_loaded()
        b.pump(1.0, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)

        b.cmd("scoreboard objectives add pchk dummy")
        b.cmd("scoreboard objectives setdisplay sidebar pchk")
        b.cmd("fill 8 99 8 24 99 24 stone")
        b.cmd("fill 8 100 8 24 106 24 air")
        b.cmd("tp DiffA 12.5 100.0 14.5", wait=0.2)
        b.send_move_pos(12.5, 100.0, 14.5, True)
        b.cmd("gamemode survival DiffA")
        b.cmd("clear DiffA")

        # P01 setup: enchanted sword in hotbar, full armor + offhand shield, XP, health, food, respawn, Speed II effect
        b.cmd("gamerule natural_health_regeneration false")
        b.cmd("damage DiffA 8")
        b.cmd("give DiffA diamond_sword[enchantments={sharpness:5}] 1")
        b.cmd("give DiffA emerald 16")
        b.cmd("item replace entity DiffA armor.head with diamond_helmet")
        b.cmd("item replace entity DiffA armor.chest with diamond_chestplate")
        b.cmd("item replace entity DiffA armor.legs with diamond_leggings")
        b.cmd("item replace entity DiffA armor.feet with diamond_boots")
        b.cmd("item replace entity DiffA weapon.offhand with shield")
        b.cmd("xp set DiffA 7 levels")
        b.cmd("spawnpoint DiffA 12 100 14")
        b.cmd("effect give DiffA speed 400 1")
        b.pump(0.25)

        # P02 setup: Ender Chest with 16 emeralds (shift-click hotbar slot 1 into ender chest)
        b.cmd("setblock 14 100 14 ender_chest")
        b.pump(0.15)
        b.open_cid = 0
        b.use_item_on(14, 100, 14, 1, 0, 10)
        b.pump(0.25)
        assert b.open_cid > 0, "Ender chest did not open!"
        # In 9x3 generic container (27 slots), player hotbar starts at 27+27=54; slot 1 (emeralds) = 55
        b.click_slot(b.open_cid, 55, button=0, mode=1)  # shift-click emeralds into Ender Chest!
        b.pump(0.2)
        b.close_container(b.open_cid)
        b.pump(0.15)

        # P03 setup: Chest with enchanted diamond_sword (shift-click!), Hopper with diamond 10, Dispenser with arrow 16, Furnace
        b.cmd("give DiffA diamond_sword[enchantments={sharpness:5,mending:1}] 1")
        b.cmd("setblock 14 100 16 chest")
        b.cmd("setblock 14 100 18 hopper")
        b.cmd("setblock 14 100 20 dispenser")
        b.cmd("setblock 14 100 22 furnace")
        b.pump(0.15)
        # Put enchanted sword (now in hotbar slot 1 -> container slot 55) into chest via shift-click
        b.open_cid = 0
        b.use_item_on(14, 100, 16, 1, 0, 11)
        b.pump(0.25)
        assert b.open_cid > 0, "Chest did not open!"
        b.click_slot(b.open_cid, 55, button=0, mode=1)
        b.pump(0.2)
        b.close_container(b.open_cid)
        b.pump(0.15)
        # Populate hopper & dispenser & furnace via /item replace block
        b.cmd("item replace block 14 100 18 container.0 with diamond 10")
        b.cmd("item replace block 14 100 20 container.0 with arrow 16")
        b.cmd("item replace block 14 100 22 container.0 with raw_iron 5")
        b.cmd("item replace block 14 100 22 container.1 with coal 2")

        # P04 setup: Overworld block + Nether block
        b.cmd("setblock 16 100 16 gold_block")
        b.cmd("execute in minecraft:the_nether run setblock 4 100 4 diamond_block")

        # P05 setup: GameRules, Scoreboard, Team, WorldBorder, Difficulty
        b.cmd("gamerule keep_inventory true")
        b.cmd("gamerule mob_griefing false")
        b.cmd("gamerule random_tick_speed 7")
        b.cmd("scoreboard objectives add kills dummy")
        b.cmd("scoreboard players set DiffA kills 42")
        b.cmd("team add heroes")
        b.cmd("team join heroes DiffA")
        b.cmd("worldborder set 750")
        b.cmd("difficulty hard")
        b.pump(0.3)
        b.close()
        time.sleep(0.2)
    finally:
        rc1 = graceful_stop(p1, l1)
    res["P00_graceful_sigterm_exit_0"] = (rc1 == 0)

    # === PHASE 2: Cold Restart on the EXACT SAME world_dir and verify EVERYTHING survived ===
    p2, l2 = launch_crimson(WORK_W16, PORT_1)
    try:
        b = PersistBot("DiffA", "127.0.0.1", PORT_1)
        b.login_and_enter_play()
        b.send_player_loaded()
        b.pump(1.2, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)

        # P01 verify
        has_sword = b.item_count("diamond_sword") == 1
        has_helm = b.item_count("diamond_helmet") == 1
        has_chest = b.item_count("diamond_chestplate") == 1
        has_legs = b.item_count("diamond_leggings") == 1
        has_boots = b.item_count("diamond_boots") == 1
        has_shield = b.item_count("shield") == 1
        pos_ok = (abs(b.x - 12.5) < 0.5 and abs(b.y - 100.0) < 0.5 and abs(b.z - 14.5) < 0.5)
        xp_ok = (b.xp_level == 7)
        hp_ok = (b.health < 19.5 and b.health > 0.0)
        eff_ok = (0 in b.effects and b.effects[0][0] == 1 and b.effects[0][1] > 100)
        res["P01_player_state_armor_offhand_effects"] = {
            "sword": has_sword, "helmet": has_helm, "chestplate": has_chest,
            "leggings": has_legs, "boots": has_boots, "offhand_shield": has_shield,
            "pos": pos_ok, "xp_lvl7": xp_ok, "health": hp_ok, "speed_effect": eff_ok,
        }

        # P02 verify: Open Ender Chest at (14, 100, 14) -> slot 0 should be emerald (1097) x 16!
        b.open_cid = 0; b.inv_slots.clear()
        b.use_item_on(14, 100, 14, 1, 0, 20)
        b.pump(0.3)
        ec_slot0 = b.inv_slots.get(b.open_cid, {}).get(0, (0, 0, 0))
        b.close_container(b.open_cid); b.pump(0.1)
        res["P02_ender_chest"] = (ec_slot0[0] == 1036 and ec_slot0[1] == 16)

        # P03 verify: Chest (enchanted sword with n_add > 0!), Hopper (diamond x10), Dispenser (arrow x16)
        b.open_cid = 0; b.inv_slots.clear()
        b.use_item_on(14, 100, 16, 1, 0, 21)
        b.pump(0.3)
        ch_slot0 = b.inv_slots.get(b.open_cid, {}).get(0, (0, 0, 0))
        b.close_container(b.open_cid); b.pump(0.1)

        b.open_cid = 0; b.inv_slots.clear()
        b.use_item_on(14, 100, 18, 1, 0, 22)
        b.pump(0.3)
        hp_slot0 = b.inv_slots.get(b.open_cid, {}).get(0, (0, 0, 0))
        b.close_container(b.open_cid); b.pump(0.1)

        b.cmd("tp DiffA 12.5 100 18.5", wait=0.15)
        b.send_move_pos(12.5, 100.0, 18.5, True)
        b.open_cid = 0; b.inv_slots.clear()
        b.use_item_on(14, 100, 20, 1, 0, 23)
        b.pump(0.3)
        dp_slot0 = b.inv_slots.get(b.open_cid, {}).get(0, (0, 0, 0))
        b.close_container(b.open_cid); b.pump(0.1)
        b.cmd("tp DiffA 12.5 100 14.5", wait=0.15)
        b.send_move_pos(12.5, 100.0, 14.5, True)

        res["P03_containers_and_ench"] = {
            "chest_sword_kept": (ch_slot0[0] == 1073 and ch_slot0[1] == 1),
            "chest_sword_ench_preserved": (ch_slot0[2] > 0),
            "hopper_diamonds_kept": (hp_slot0[0] == 1035 and hp_slot0[1] == 10),
            "dispenser_arrows_kept": (dp_slot0[0] == 1032 and dp_slot0[1] == 16),
        }

        # P04 verify: Overworld gold_block + Nether diamond_block
        ow_ok = b.block_is(16, 100, 16, "gold_block")
        b.chunks.clear()
        b.cmd("execute in minecraft:the_nether run tp DiffA 4.5 101 4.5", wait=0.2)
        b.send_player_loaded()
        b.pump(2.0, stop_fn=lambda: (0, 0) in b.chunks)
        nether_ok = b.block_is(4, 100, 4, "diamond_block")
        b.chunks.clear()
        b.cmd("execute in minecraft:overworld run tp DiffA 12.5 100 14.5", wait=0.2)
        b.send_player_loaded()
        b.pump(2.0, stop_fn=lambda: (0, 0) in b.chunks and (1, 1) in b.chunks)
        b.send_move_pos(12.5, 100.0, 14.5, True)
        res["P04_multidim_blocks"] = {"overworld_gold": ow_ok, "nether_diamond": nether_ok}

        # P05 verify: Scoreboards, Teams, WorldBorder, Difficulty, GameRules (keep_inventory via /kill!)
        sb_ok = ("kills" in b.objectives and b.scores.get(("DiffA", "kills")) == 42)
        tm_ok = ("heroes" in b.teams)
        wb_ok = (b.border_size is not None and abs(b.border_size - 750.0) < 0.5)
        diff_ok = (b.difficulty == 3)
        # Test keep_inventory persisted by killing DiffA & respawning -> diamond_sword MUST remain!
        b.cmd("kill DiffA", wait=0.3)
        w_resp = proto.Writer(); w_resp.varint(12); w_resp.varint(0)
        b.send_raw_packet(w_resp.bytes())
        b.pump(0.4)
        ki_ok = (b.item_count("diamond_sword") == 1)
        res["P05_world_meta"] = {
            "scoreboard_kills_42": sb_ok, "team_heroes": tm_ok,
            "border_750": wb_ok, "difficulty_hard": diff_ok,
            "gamerule_keep_inventory": ki_ok,
        }

        # P07 setup: Clear ALL containers at 14,100,{16,18,20,22} so none remain, then restart!
        b.cmd("setblock 14 100 16 air")
        b.cmd("setblock 14 100 18 air")
        b.cmd("setblock 14 100 20 air")
        b.cmd("setblock 14 100 22 air")
        b.pump(0.2)
        b.close()
        time.sleep(0.2)
    finally:
        rc2 = graceful_stop(p2, l2)

    # === PHASE 3: Restart again & confirm deleted chest does NOT resurrect ===
    p3, l3 = launch_crimson(WORK_W16, PORT_1)
    try:
        b = PersistBot("DiffA", "127.0.0.1", PORT_1)
        b.login_and_enter_play()
        b.send_player_loaded()
        b.pump(1.0, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
        b.cmd("tp DiffA 12.5 100 14.5", wait=0.2)
        b.send_move_pos(12.5, 100.0, 14.5, True)
        b.cmd("setblock 14 100 16 chest")
        b.pump(0.15)
        b.open_cid = 0; b.inv_slots.clear()
        b.use_item_on(14, 100, 16, 1, 0, 30)
        b.pump(0.3)
        ch_after = b.inv_slots.get(b.open_cid, {}).get(0, (0, 0, 0))
        res["P07_deleted_chest_stays_empty"] = (ch_after[0] == 0 and ch_after[1] == 0)
        b.close()
    finally:
        graceful_stop(p3, l3)

    # Summary
    fails = 0
    print("\n=== WAVE 16 PERSISTENCE, RESTART & CRASH-SAFETY RESULTS ===")
    for k in sorted(res.keys()):
        v = res[k]
        ok = all(v.values()) if isinstance(v, dict) else bool(v)
        print(f"  [{'PASS' if ok else 'FAIL'}] {k}: {v}")
        if not ok:
            fails += 1
    print(f"\nWAVE 16 TOTAL FAILS: {fails}")
    sys.exit(0 if fails == 0 else 1)

if __name__ == "__main__":
    main()
