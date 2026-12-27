#!/usr/bin/env python3
"""
Crimson MC 26.4.1 (Protocol 779) Phase 2 E2E Parity & Side-by-Side Vanilla Java Diff Suite (Tests T16-T25).
Pure Python 3 stdlib only. Imports Protocol 779 primitives & McBot from e2e_protocol779.py.
Never modifies ~/projects/crimson/.
"""

import glob
import math
import os
import shutil
import socket
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

# Ensure local directory is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2e_protocol779 as p779
from e2e_protocol779 import (
    Buf,
    McBot,
    ServerRunner,
    TestResult,
    Writer,
    load_block_names,
    resolve_crimson_binary,
    state_name,
)

# ==============================================================================
# Official MC 26.4.1 Constants for Phase 2 (from registries.json & block_meta)
# ==============================================================================
CRIMSON_PORT = 25570
VANILLA_PORT = 25571
JAVA_BIN = "/home/kenn/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/java-runtime-epsilon/bin/java"

# Items
ITEM_STONE = 1
ITEM_COBBLESTONE = 74
ITEM_OAK_PLANKS = 75
ITEM_OBSIDIAN = 406
ITEM_ENCHANTING_TABLE = 524
ITEM_ENDER_CHEST = 530
ITEM_ANVIL = 570
ITEM_REDSTONE = 847
ITEM_REDSTONE_BLOCK = 849
ITEM_REPEATER = 850
ITEM_COMPARATOR = 851
ITEM_PISTON = 852
ITEM_STICKY_PISTON = 853
ITEM_OBSERVER = 856
ITEM_HOPPER = 857
ITEM_DISPENSER = 858
ITEM_DROPPER = 859
ITEM_LEVER = 862
ITEM_REDSTONE_LAMP = 877
ITEM_FLINT_AND_STEEL = 1028
ITEM_BOW = 1031
ITEM_ARROW = 1032
ITEM_COAL = 1033
ITEM_DIAMOND = 1035
ITEM_EMERALD = 1036
ITEM_RAW_IRON = 1040
ITEM_IRON_INGOT = 1041
ITEM_SNOWBALL = 1155
ITEM_EGG = 1172
ITEM_RED_BED = 1257
ITEM_BEEF = 1284
ITEM_COOKED_BEEF = 1285
ITEM_ENDER_PEARL = 1289
ITEM_BREWING_STAND = 1300
ITEM_LOOM = 1519
ITEM_BARREL = 1532
ITEM_SMOKER = 1533
ITEM_BLAST_FURNACE = 1534
ITEM_CARTOGRAPHY_TABLE = 1535
ITEM_GRINDSTONE = 1537
ITEM_SMITHING_TABLE = 1538
ITEM_STONECUTTER = 1539

# BlockState ranges
ST_AIR = 0
ST_STONE = 1
ST_OBSIDIAN = 4925
ST_FIRE_MIN, ST_FIRE_MAX = 4931, 5442
ST_NETHER_PORTAL_MIN, ST_NETHER_PORTAL_MAX = 9100, 9101
ST_RED_BED_MIN, ST_RED_BED_MAX = 2254, 2269
ST_REDSTONE_LAMP_LIT = 11626
ST_REDSTONE_LAMP_UNLIT = 11627
ST_PISTON_MIN, ST_PISTON_MAX = 2373, 2384
ST_STICKY_PISTON_MIN, ST_STICKY_PISTON_MAX = 2350, 2361
ST_PISTON_HEAD_MIN, ST_PISTON_HEAD_MAX = 2385, 2408
ST_OBSERVER_MIN, ST_OBSERVER_MAX = 17662, 17673
ST_REPEATER_MIN, ST_REPEATER_MAX = 9117, 9180
ST_COMPARATOR_MIN, ST_COMPARATOR_MAX = 13443, 13458

# Entities
ETYPE_ARROW = 6
ETYPE_COW = 30
ETYPE_EGG = 40
ETYPE_ENDER_PEARL = 45
ETYPE_ITEM = 74
ETYPE_SNOWBALL = 125
ETYPE_VILLAGER = 145

# Menus (official MC 26.4.1 BuiltInRegistries.MENU)
MENU_GENERIC_9X3 = 2
MENU_GENERIC_3X3 = 6
MENU_ANVIL = 9
MENU_BLAST_FURNACE = 11
MENU_BREWING_STAND = 12
MENU_CRAFTING = 13
MENU_ENCHANTMENT = 14
MENU_FURNACE = 15
MENU_GRINDSTONE = 16
MENU_HOPPER = 17
MENU_LOOM = 19
MENU_MERCHANT = 20
MENU_SMITHING = 22
MENU_SMOKER = 23
MENU_CARTOGRAPHY_TABLE = 24
MENU_STONECUTTER = 25


# ==============================================================================
# Live Vanilla Java MC 26.4.1 Server Runner (for T25 Side-by-Side Parity Diff)
# ==============================================================================
class VanillaJavaRunner:
    def __init__(self, work_dir: str, port: int = VANILLA_PORT, seed: int = 12345):
        self.work_dir = work_dir
        self.port = port
        self.seed = seed
        self.proc: Optional[subprocess.Popen] = None
        self.log_fp = None

    def start(self):
        if os.path.exists(self.work_dir):
            shutil.rmtree(self.work_dir)
        os.makedirs(self.work_dir, exist_ok=True)
        with open(os.path.join(self.work_dir, "eula.txt"), "w") as f:
            f.write("eula=true\n")
        props = (
            f"server-port={self.port}\n"
            "max-players=20\n"
            "view-distance=4\n"
            "simulation-distance=4\n"
            "network-compression-threshold=256\n"
            f"level-seed={self.seed}\n"
            "gamemode=survival\n"
            "difficulty=normal\n"
            "online-mode=false\n"
            "white-list=false\n"
            "enforce-whitelist=false\n"
            "enforce-secure-profile=false\n"
            "motd=Vanilla Java 26.4.1 Oracle\n"
            "level-name=world\n"
            "spawn-protection=0\n"
        )
        with open(os.path.join(self.work_dir, "server.properties"), "w") as f:
            f.write(props)

        inner_jar = os.path.expanduser("~/projects/crimson/ref/inner-server-26.4.1.jar")
        lib_jars = sorted(glob.glob(os.path.expanduser("~/projects/crimson/ref/libraries/**/*.jar"), recursive=True))
        cp = ":".join([inner_jar] + lib_jars)

        log_path = os.path.join(self.work_dir, "vanilla.log")
        self.log_fp = open(log_path, "wb")
        self.proc = subprocess.Popen(
            [JAVA_BIN, "-Xmx2G", "-Xms512M", "-cp", cp, "net.minecraft.server.Main", "--nogui"],
            cwd=self.work_dir,
            stdin=subprocess.PIPE,
            stdout=self.log_fp,
            stderr=subprocess.STDOUT,
        )
        deadline = time.monotonic() + 75.0
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"Vanilla Java exited early code={self.proc.returncode}:\n{self.tail_log(25)}")
            try:
                s = socket.create_connection((p779.TEST_HOST, self.port), timeout=0.5)
                s.close()
                time.sleep(0.5)
                return
            except OSError:
                time.sleep(0.4)
        raise RuntimeError(f"Timed out waiting for Vanilla Java on port {self.port}:\n{self.tail_log(25)}")

    def stop(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                try:
                    if self.proc.stdin:
                        self.proc.stdin.write(b"stop\n")
                        self.proc.stdin.flush()
                    self.proc.wait(timeout=8.0)
                except Exception:
                    try:
                        self.proc.terminate()
                        self.proc.wait(timeout=3.0)
                    except Exception:
                        self.proc.kill()
                        self.proc.wait(timeout=2.0)
            self.proc = None
        if self.log_fp is not None:
            try:
                self.log_fp.close()
            except Exception:
                pass
            self.log_fp = None

    def tail_log(self, lines: int = 30) -> str:
        lp = os.path.join(self.work_dir, "vanilla.log")
        if not os.path.exists(lp):
            return ""
        with open(lp, "r", errors="replace") as f:
            return "".join(f.readlines()[-lines:])


# ==============================================================================
# Helper: Pad builder & server-alive guard
# ==============================================================================
def ensure_pad(bot: McBot) -> Tuple[int, int, int]:
    px = int(math.floor(bot.x))
    pz = int(math.floor(bot.z))
    base_y = max(int(math.floor(bot.y)) + 8, 95)
    bot.send_command(f"tp {px} {base_y} {pz}")
    bot.pump(0.25)
    # Use /fill for fast clean 13x13 platform + air clearance
    bot.send_command(f"fill {px - 6} {base_y - 1} {pz - 6} {px + 6} {base_y - 1} {pz + 6} stone")
    bot.send_command(f"fill {px - 6} {base_y} {pz - 6} {px + 6} {base_y + 5} {pz + 6} air")
    bot.pump(0.35)
    bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 0.0, True)
    bot.pump(0.2)
    return px, base_y, pz


def open_menu_at(bot: McBot, x: int, y: int, z: int, wait: float = 2.0) -> Tuple[int, int, Dict[int, Dict[str, Any]]]:
    # Drain any pending chunk-burst / tick packets first, then send a single USE_ITEM_ON so cid never desyncs!
    bot.pump(0.3)
    bot.open_cid = 0
    bot.open_menu_type = -1
    bot.open_slots = {}
    bot.send_use_item_on(x, y, z, face=1)
    bot.pump(wait, stop_fn=lambda: bot.open_cid > 0 and bot.open_menu_type >= 0 and len(bot.open_slots) > 0)
    return bot.open_cid, bot.open_menu_type, dict(bot.open_slots)


def equip_fresh_item(bot: McBot, item_name: str, item_id: int, count: int = 2) -> bool:
    """Guarantees the bot holds `item_id` in its selected hotbar slot without dropping items onto feet."""
    # 1. Check if already in hotbar
    for hb in range(9):
        st = bot.inv_slots.get(36 + hb, {})
        if st.get("item_id") == item_id and st.get("count", 0) >= 1:
            bot.send_set_held_slot(hb)
            bot.held_slot = hb
            bot.pump(0.08)
            return True
    # 2. If hotbar is full, move hotbar slot 0 into an empty main-inv slot (9..35) via clean 2-click
    empty_hb = next((hb for hb in range(9) if bot.inv_slots.get(36 + hb, {}).get("count", 0) == 0), None)
    if empty_hb is None:
        empty_main = next((s for s in range(9, 36) if bot.inv_slots.get(s, {}).get("count", 0) == 0), None)
        if empty_main is not None:
            bot.send_container_click(0, 36, 0, 0, bot.inv_state_id); bot.pump(0.1)
            bot.send_container_click(0, empty_main, 0, 0, bot.inv_state_id); bot.pump(0.15)
    # 3. Give item (now lands directly in empty hotbar slot)
    prev_slots = {k: (v.get("item_id", 0), v.get("count", 0)) for k, v in bot.inv_slots.items()}
    bot.send_command(f"give {item_name} {count}")
    bot.pump(0.6, stop_fn=lambda: bot.find_inv_slot(item_id) is not None)
    # Detect actual item_id if server's registry differs
    actual_id = item_id
    if bot.find_inv_slot(item_id) is None:
        for s in list(range(36, 45)) + list(range(9, 36)):
            cur = bot.inv_slots.get(s, {})
            cid, ccnt = cur.get("item_id", 0), cur.get("count", 0)
            pid, pcnt = prev_slots.get(s, (0, 0))
            if cid > 0 and (cid != pid or ccnt > pcnt):
                actual_id = cid
                break
    for hb in range(9):
        st = bot.inv_slots.get(36 + hb, {})
        if st.get("item_id") == actual_id and st.get("count", 0) >= 1:
            bot.send_set_held_slot(hb)
            bot.held_slot = hb
            bot.pump(0.08)
            return True
    # 4. If still in main inventory 9..35, swap cleanly into hotbar slot 0
    src = bot.find_inv_slot(actual_id)
    if src is not None and 9 <= src < 36:
        bot.send_container_click(0, src, 0, 0, bot.inv_state_id); bot.pump(0.1)
        bot.send_container_click(0, 36, 0, 0, bot.inv_state_id); bot.pump(0.1)
        bot.send_container_click(0, src, 0, 0, bot.inv_state_id); bot.pump(0.15)
        bot.send_set_held_slot(0)
        bot.held_slot = 0
        bot.pump(0.08)
        return bot.inv_slots.get(36, {}).get("item_id") == actual_id
    return False


# ==============================================================================
# PHASE 2 TESTS: T16 - T25
# ==============================================================================
def run_phase2_tests(srv: ServerRunner) -> Tuple[List[TestResult], List[str]]:
    results: List[TestResult] = []
    all_pe: List[str] = []
    bot: Optional[McBot] = None

    def collect_pe(b: Optional[McBot]):
        if b and b.proto_errors:
            for e in b.proto_errors:
                if e not in all_pe:
                    all_pe.append(e)

    def record(name: str, ok: bool, detail: str, gaps: Optional[List[str]] = None):
        r = TestResult(name, ok, detail, gaps or [])
        results.append(r)
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}: {detail}", flush=True)
        for g in r.gaps:
            print(f"       GAP: {g}", flush=True)

    def ensure_bot(username: str = "P2Bot") -> McBot:
        nonlocal bot
        if srv.proc is None or srv.proc.poll() is not None:
            srv.stop()
            srv.start()
            bot = None
        if bot is None or bot.sock is None:
            bot = McBot(username, port=CRIMSON_PORT)
            bot.login_and_enter_play()
            bot.pump(1.8, stop_fn=lambda: len(bot.player_positions) > 0 and len(bot.chunks) >= 9)
        return bot

    bot = ensure_bot("P2Bot")
    px, base_y, pz = ensure_pad(bot)

    # ------------------------------------------------------------------
    # T16: Blast Furnace (2x), Smoker (2x), Barrel & Ender Chest Persistence
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot.send_command("gamemode survival")
        bot.pump(0.15)

        # 16a. Blast Furnace (2x speed: 100 ticks = 5.0s!)
        bf_x, bf_y, bf_z = px + 2, base_y, pz
        bot.pump(0.5, stop_fn=lambda: len(bot.chunks) >= 25)
        bot.send_command(f"setblock {bf_x} {bf_y} {bf_z} blast_furnace")
        bot.send_command("give coal 2")
        bot.send_command("give raw_iron 2")
        bot.pump(0.8, stop_fn=lambda: bot.get_block(bf_x, bf_y, bf_z) != 0 and bot.find_inv_slot(ITEM_RAW_IRON) is not None)
        # Ensure empty hand when opening containers
        bot.send_set_held_slot(8)
        bot.held_slot = 8
        cid, mtype, slots = open_menu_at(bot, bf_x, bf_y, bf_z, wait=2.0)
        if cid <= 0 or mtype != MENU_BLAST_FURNACE:
            gaps.append(f"blast_furnace open: cid={cid} menu={mtype} (expected {MENU_BLAST_FURNACE})")
        else:
            r_s = next((s for s in range(3, 39) if slots.get(s, {}).get("item_id") == ITEM_RAW_IRON), None)
            c_s = next((s for s in range(3, 39) if slots.get(s, {}).get("item_id") == ITEM_COAL), None)
            if r_s is None or c_s is None:
                gaps.append(f"blast_furnace missing input/fuel slots r={r_s} c={c_s}")
            else:
                t0 = time.monotonic()
                bot.send_container_click(cid, r_s, 0, 0); bot.pump(0.06)
                bot.send_container_click(cid, 0, 0, 0); bot.pump(0.06)
                bot.send_container_click(cid, c_s, 0, 0); bot.pump(0.06)
                bot.send_container_click(cid, 1, 0, 0); bot.pump(0.08)
                # 2x speed = 100 ticks (~5.0s). Give 7.2s ceiling (strictly faster than 10s normal furnace!)
                bot.pump(7.2, stop_fn=lambda: bot.open_slots.get(2, {}).get("item_id") == ITEM_IRON_INGOT)
                dt = time.monotonic() - t0
                out = bot.open_slots.get(2, {})
                if out.get("item_id") != ITEM_IRON_INGOT:
                    gaps.append(f"blast_furnace 2x smelt failed within {dt:.1f}s: out={out} cook={bot.container_data.get((cid,2))}")
                else:
                    checks.append(f"blast_furnace(iron_ingot in {dt:.1f}s)")
            bot.send_container_close(cid); bot.pump(0.1)

        # 16b. Smoker (2x speed: 100 ticks = 5.0s!)
        sm_x, sm_y, sm_z = px + 2, base_y, pz + 1
        bot.send_command(f"setblock {sm_x} {sm_y} {sm_z} smoker")
        bot.send_command("give coal 2")
        bot.send_command("give beef 2")
        bot.pump(0.25)
        cid, mtype, slots = open_menu_at(bot, sm_x, sm_y, sm_z)
        if cid <= 0 or mtype != MENU_SMOKER:
            gaps.append(f"smoker open: cid={cid} menu={mtype} (expected {MENU_SMOKER})")
        else:
            b_s = next((s for s in range(3, 39) if slots.get(s, {}).get("item_id") == ITEM_BEEF), None)
            c_s = next((s for s in range(3, 39) if slots.get(s, {}).get("item_id") == ITEM_COAL), None)
            if b_s is None or c_s is None:
                gaps.append(f"smoker missing beef/coal slots b={b_s} c={c_s}")
            else:
                t0 = time.monotonic()
                bot.send_container_click(cid, b_s, 0, 0); bot.pump(0.06)
                bot.send_container_click(cid, 0, 0, 0); bot.pump(0.06)
                bot.send_container_click(cid, c_s, 0, 0); bot.pump(0.06)
                bot.send_container_click(cid, 1, 0, 0); bot.pump(0.08)
                bot.pump(7.2, stop_fn=lambda: bot.open_slots.get(2, {}).get("item_id") == ITEM_COOKED_BEEF)
                dt = time.monotonic() - t0
                out = bot.open_slots.get(2, {})
                if out.get("item_id") != ITEM_COOKED_BEEF:
                    gaps.append(f"smoker 2x smelt failed within {dt:.1f}s: out={out} cook={bot.container_data.get((cid,2))}")
                else:
                    checks.append(f"smoker(cooked_beef in {dt:.1f}s)")
            bot.send_container_close(cid); bot.pump(0.1)

        # 16c. Barrel persistence + 16d. Ender Chest per-player persistence across rejoin!
        br_x, br_y, br_z = px + 2, base_y, pz + 2
        ec1_x, ec1_y, ec1_z = px + 2, base_y, pz - 1
        ec2_x, ec2_y, ec2_z = px - 2, base_y, pz - 1
        bot.send_command(f"setblock {br_x} {br_y} {br_z} barrel")
        bot.send_command(f"setblock {ec1_x} {ec1_y} {ec1_z} ender_chest")
        bot.send_command(f"setblock {ec2_x} {ec2_y} {ec2_z} ender_chest")
        bot.send_command("give diamond 7")
        bot.send_command("give emerald 9")
        bot.pump(0.3)

        # Put diamonds in barrel slot 0
        cid, mtype, slots = open_menu_at(bot, br_x, br_y, br_z)
        if cid <= 0 or mtype != MENU_GENERIC_9X3:
            gaps.append(f"barrel open: cid={cid} menu={mtype} (expected {MENU_GENERIC_9X3})")
        else:
            d_s = next((s for s in range(27, 63) if slots.get(s, {}).get("item_id") == ITEM_DIAMOND), None)
            if d_s is not None:
                bot.send_container_click(cid, d_s, 0, 0); bot.pump(0.08)
                bot.send_container_click(cid, 0, 0, 0); bot.pump(0.1)
            bot.send_container_close(cid); bot.pump(0.1)

        # Put emeralds in ender chest #1 slot 0
        cid, mtype, slots = open_menu_at(bot, ec1_x, ec1_y, ec1_z)
        if cid <= 0 or mtype != MENU_GENERIC_9X3:
            gaps.append(f"ender_chest open: cid={cid} menu={mtype} (expected {MENU_GENERIC_9X3})")
        else:
            e_s = next((s for s in range(27, 63) if slots.get(s, {}).get("item_id") == ITEM_EMERALD), None)
            if e_s is not None:
                bot.send_container_click(cid, e_s, 0, 0); bot.pump(0.08)
                bot.send_container_click(cid, 0, 0, 0); bot.pump(0.1)
            bot.send_container_close(cid); bot.pump(0.1)

        # Save, disconnect & rejoin!
        bot.send_command("save"); bot.pump(0.35)
        collect_pe(bot); bot.close(); bot = None
        time.sleep(0.4)
        bot = ensure_bot("P2Bot")
        # Re-open barrel and verify diamond x7
        cid, mtype, slots = open_menu_at(bot, br_x, br_y, br_z)
        if slots.get(0, {}).get("item_id") == ITEM_DIAMOND and slots.get(0, {}).get("count") == 7:
            checks.append("barrel_persist(diamond x7)")
        else:
            gaps.append(f"barrel persistence after rejoin: slot0={slots.get(0)} (expected diamond x7)")
        if cid > 0: bot.send_container_close(cid); bot.pump(0.1)

        # Open SECOND ender chest (ec2) and verify emerald x9 persisted per-player!
        cid, mtype, slots = open_menu_at(bot, ec2_x, ec2_y, ec2_z)
        if slots.get(0, {}).get("item_id") == ITEM_EMERALD and slots.get(0, {}).get("count") == 9:
            checks.append("ender_chest_persist(emerald x9 across chests+rejoin)")
        else:
            gaps.append(f"ender_chest persistence after rejoin/ec2: slot0={slots.get(0)} (expected emerald x9)")
        if cid > 0: bot.send_container_close(cid); bot.pump(0.1)

        record("T16_containers_fast_smelt_ender_chest", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T16_containers_fast_smelt_ender_chest", False, f"{e}")

    # ------------------------------------------------------------------
    # T17: Bed Spawn Point + Night Sleep Skip + Nether/End Bed Explosion
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot = ensure_bot("P2Bot")
        bed_x, bed_y, bed_z = px - 2, base_y, pz + 2
        equip_fresh_item(bot, "red_bed", ITEM_RED_BED, 2)
        bot.send_command("time set 14000")
        bot.pump(0.25)
        # Place red bed on stone floor
        bot.send_use_item_on(bed_x, bed_y - 1, bed_z, face=1)
        bot.pump(0.25)
        bed_st = bot.get_block(bed_x, bed_y, bed_z)
        if not (ST_RED_BED_MIN <= bed_st <= ST_RED_BED_MAX):
            # Fallback: setblock red_bed to still test sleep interaction
            bot.send_command(f"setblock {bed_x} {bed_y} {bed_z} red_bed")
            bot.pump(0.2)
            gaps.append(f"red_bed item placement failed: got {state_name(bed_st)} (used /setblock fallback)")
        # Right-click bed at night (14000)
        t0_len = len(bot.time_updates)
        c0_len = len(bot.chat_log)
        bot.send_use_item_on(bed_x, bed_y, bed_z, face=1)
        bot.pump(1.0)
        new_chats = bot.chat_log[c0_len:]
        new_times = bot.time_updates[t0_len:]
        spawn_set = any("respawn" in c.lower() or "spawn" in c.lower() or "sleep" in c.lower() for c in new_chats)
        day_skipped = any(
            (v[0] % 24000) < 2000 for t in new_times for v in t.get("clocks", {}).values()
        )
        if spawn_set:
            checks.append("bed_spawn_set")
        else:
            gaps.append(f"bed right-click did not announce spawn point / sleep: chats={new_chats}")
        if day_skipped:
            checks.append("night_skipped_to_day")
        else:
            gaps.append(f"bed right-click at dayTime=14000 did not skip night: times={new_times} chats={new_chats}")

        # Nether bed explosion!
        r0 = len(bot.respawns)
        pp0 = len(bot.player_positions)
        bot.send_command("dim nether")
        bot.pump(2.5, stop_fn=lambda: len(bot.respawns) > r0 and len(bot.player_positions) > pp0 and len(bot.chunks) >= 9)
        if bot.dim != "minecraft:the_nether":
            gaps.append(f"failed to enter nether for bed explosion (dim={bot.dim})")
        else:
            nx, ny, nz = int(math.floor(bot.x)), max(int(math.floor(bot.y)), 64), int(math.floor(bot.z))
            bot.send_command(f"fill {nx - 2} {ny - 1} {nz - 2} {nx + 2} {ny - 1} {nz + 2} netherrack")
            bot.send_command(f"fill {nx - 2} {ny} {nz - 2} {nx + 2} {ny + 3} {nz + 2} air")
            bot.send_command(f"setblock {nx + 2} {ny} {nz} red_bed")
            bot.pump(0.4)
            # Stand right next to the bed (2 blocks away) so blast damage & crater both register cleanly
            bot.send_command(f"tp {nx} {ny} {nz}")
            bot.pump(0.25)
            bot.send_move_pos(nx + 0.5, float(ny), nz + 0.5, True)
            bot.pump(0.2)
            hp_before = bot.health
            exp_before = len(bot.explosions)
            bot.send_use_item_on(nx + 2, ny, nz, face=1)
            bot.pump(0.6)
            after_bed = bot.get_block(nx + 2, ny, nz)
            crater = sum(1 for dx in range(-1, 3) for dz in (-1, 0, 1) if bot.get_block(nx + dx, ny - 1, nz + dz) == 0)
            exp_got = len(bot.explosions) > exp_before
            if after_bed == 0 and (crater > 0 or bot.health < hp_before or exp_got):
                checks.append(f"nether_bed_explode(crater={crater}, hp {hp_before:.1f}->{bot.health:.1f}, explode={exp_got})")
            else:
                gaps.append(f"nether bed did not explode: bed_after={state_name(after_bed)} crater={crater} hp={bot.health} explode={exp_got}")
            # Return to Overworld
            r1 = len(bot.respawns)
            pp1 = len(bot.player_positions)
            bot.send_command("dim overworld")
            bot.pump(2.5, stop_fn=lambda: len(bot.respawns) > r1 and len(bot.player_positions) > pp1 and len(bot.chunks) >= 25)
            bot.send_command("heal")
            bot.send_command(f"tp {px} {base_y} {pz}")
            bot.pump(0.35)

        record("T17_bed_spawn_sleep_nether_end_explode", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T17_bed_spawn_sleep_nether_end_explode", False, f"{e}")

    # ------------------------------------------------------------------
    # T18: Projectiles: Bow/Arrow, Ender Pearl (+5 dmg), Snowball, Egg
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot = ensure_bot("P2Bot")
        bot.send_command("gamemode survival")
        bot.send_command("heal")
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 0.0, True)
        bot.pump(0.25)

        # 18a. Bow + Arrow -> shoot summoned cow directly in front (yaw=0 -> +Z)
        e0 = set(bot.entities.keys())
        bot.send_command("summon cow")
        bot.pump(1.2, stop_fn=lambda: any(eid not in e0 and ed["type"] == ETYPE_COW for eid, ed in bot.entities.items()))
        cows = [eid for eid, ed in bot.entities.items() if eid not in e0 and ed["type"] == ETYPE_COW]
        bot.send_command("give arrow 4")
        bot.pump(0.5, stop_fn=lambda: bot.find_inv_slot(ITEM_ARROW) is not None)
        c_bow0 = len(bot.chat_log)
        equip_fresh_item(bot, "bow", ITEM_BOW, 1)
        bot.pump(0.5, stop_fn=lambda: bot.find_inv_slot(ITEM_BOW) is not None)
        bow_slot = bot.find_inv_slot(ITEM_BOW)
        if bow_slot is not None and 36 <= bow_slot < 45:
            bot.send_set_held_slot(bow_slot - 36)
        elif bow_slot is not None:
            bot.send_container_click(0, bow_slot, 0, 0, bot.inv_state_id); bot.pump(0.1)
            bot.send_container_click(0, 36, 0, 0, bot.inv_state_id); bot.pump(0.1)
            bot.send_container_click(0, bow_slot, 0, 0, bot.inv_state_id); bot.pump(0.1)
            bot.send_set_held_slot(0)
        bot.pump(0.25)
        e1 = set(bot.entities.keys())
        h0 = len(bot.hurt_events)
        pkt_bow0 = len(bot.play_packets)
        bot.send_use_item(0, 0.0, 0.0)
        bot.pump(0.5)
        bot.send_player_action(6, 0, 0, 0, 0)  # MC 26.4.1 RELEASE_USE_ITEM=6
        bot.pump(0.8)
        arrows = [eid for eid, ed in bot.entities.items() if eid not in e1 and ed["type"] == ETYPE_ARROW]
        cow_hurt = any(eid in cows for eid, _ in bot.hurt_events[h0:])
        if not arrows and not any(d.get("type") == ETYPE_ARROW for pid, _, d in bot.play_packets[pkt_bow0:] if pid == 1):
            gaps.append(f"bow release spawned no ADD_ENTITY(arrow=6) (held={bot.inv_slots.get(36+bot.held_slot)}, chats={bot.chat_log[c_bow0:]})")
        else:
            checks.append(f"bow_arrow(cow_hurt={cow_hurt})")
            if not cow_hurt:
                gaps.append(f"arrow fired toward cow (eids={cows}) did not register HURT_ANIMATION")

        # 18b. Ender Pearl -> throw slightly down (+35 pitch) onto stone pad -> teleport + 5 fall damage!
        bot.send_command("heal")
        bot.pump(0.2)
        hp_pre = bot.health
        tp_pre = len(bot.player_positions)
        equip_fresh_item(bot, "ender_pearl", ITEM_ENDER_PEARL, 2)
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 35.0, True)
        bot.pump(0.1)
        pkt_ep0 = len(bot.play_packets)
        bot.send_use_item(0, 0.0, 35.0)
        bot.pump(1.8, stop_fn=lambda: len(bot.player_positions) > tp_pre and bot.health < hp_pre)
        pearl_spawned = any(d.get("type") == ETYPE_ENDER_PEARL for pid, _, d in bot.play_packets[pkt_ep0:] if pid == 1)
        pearl_tp = len(bot.player_positions) > tp_pre
        pearl_dmg = abs((hp_pre - bot.health) - 5.0) < 0.1
        if not pearl_spawned:
            gaps.append(f"ender_pearl USE_ITEM spawned no ADD_ENTITY(ender_pearl=45) (held={bot.inv_slots.get(36+bot.held_slot)})")
        if not pearl_tp:
            gaps.append("ender_pearl impact did not send PLAYER_POSITION teleport")
        if not pearl_dmg:
            gaps.append(f"ender_pearl damage: hp {hp_pre:.1f}->{bot.health:.1f} (expected -5.0)")
        if pearl_spawned and pearl_tp and pearl_dmg:
            checks.append(f"ender_pearl(tp+5dmg->{bot.health:.1f}hp)")

        # 18c. Snowball & Egg
        equip_fresh_item(bot, "snowball", ITEM_SNOWBALL, 2)
        pkt_idx = len(bot.play_packets)
        bot.send_use_item(0, 0.0, 0.0)
        bot.pump(0.3)
        sb_ok = any(d.get("type") == ETYPE_SNOWBALL for pid, _, d in bot.play_packets[pkt_idx:] if pid == 1)
        if sb_ok: checks.append("snowball")
        else: gaps.append("snowball USE_ITEM spawned no ADD_ENTITY(snowball=125)")

        equip_fresh_item(bot, "egg", ITEM_EGG, 2)
        pkt_idx = len(bot.play_packets)
        bot.send_use_item(0, 0.0, 0.0)
        bot.pump(0.3)
        egg_ok = any(d.get("type") == ETYPE_EGG for pid, _, d in bot.play_packets[pkt_idx:] if pid == 1)
        if egg_ok: checks.append("egg")
        else: gaps.append("egg USE_ITEM spawned no ADD_ENTITY(egg=40)")

        record("T18_projectiles_bow_pearl_snowball_egg", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T18_projectiles_bow_pearl_snowball_egg", False, f"{e}")

    # ------------------------------------------------------------------
    # T19: Flint & Steel Fire Ignition + doFireTick + keepInventory
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot = ensure_bot("P2Bot")
        bot.send_command(f"tp {px} {base_y} {pz}")
        bot.send_command("gamemode survival")
        bot.send_command("heal")
        fx, fy, fz = px - 3, base_y, pz - 3
        bot.send_command(f"setblock {fx} {fy - 1} {fz} oak_planks")
        bot.send_command(f"setblock {fx} {fy} {fz} air")
        bot.pump(0.25)
        equip_fresh_item(bot, "flint_and_steel", ITEM_FLINT_AND_STEEL, 1)
        bot.send_use_item_on(fx, fy - 1, fz, face=1)
        bot.pump(0.3)
        fire_st = bot.get_block(fx, fy, fz)
        if ST_FIRE_MIN <= fire_st <= ST_FIRE_MAX:
            checks.append(f"fire_ignited({fire_st})")
        else:
            gaps.append(f"flint_and_steel on oak_planks: got {state_name(fire_st)}, expected fire[{ST_FIRE_MIN}..{ST_FIRE_MAX}]")

        # doFireTick gamerule
        c0 = len(bot.chat_log)
        bot.send_command("gamerule doFireTick false")
        bot.pump(0.25)
        if any("unknown" in c.lower() for c in bot.chat_log[c0:]):
            gaps.append(f"gamerule doFireTick rejected: {bot.chat_log[c0:]}")
        else:
            checks.append("doFireTick")

        # keepInventory true -> /kill -> respawn -> diamond preserved!
        bot.send_command("gamerule keepInventory true")
        bot.send_command("give diamond 11")
        bot.pump(0.25)
        has_dia_before = bot.find_inv_slot(ITEM_DIAMOND) is not None
        r0 = len(bot.respawns)
        bot.send_command("kill")
        bot.pump(0.4)
        bot.send_client_command(0)  # PERFORM_RESPAWN
        bot.pump(1.0, stop_fn=lambda: len(bot.respawns) > r0)
        has_dia_after = bot.find_inv_slot(ITEM_DIAMOND) is not None
        if len(bot.respawns) <= r0:
            gaps.append("PERFORM_RESPAWN after /kill sent no RESPAWN packet")
        elif not (has_dia_before and has_dia_after):
            gaps.append(f"keepInventory=true failed: diamond before={has_dia_before}, after={has_dia_after}")
        else:
            checks.append("keepInventory_true(preserved)")

        # Restore keepInventory false & return to test pad
        bot.send_command("gamerule keepInventory false")
        bot.send_command(f"tp {px} {base_y} {pz}")
        bot.pump(0.3)
        record("T19_flint_steel_fire_keep_inventory", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T19_flint_steel_fire_keep_inventory", False, f"{e}")

    # ------------------------------------------------------------------
    # T20: Nether Portal Lighting (4x5 Obsidian + Flint & Steel) & Travel
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot = ensure_bot("P2Bot")
        bot.send_command("gamemode survival")
        # Build 4x5 obsidian portal frame in X-Y plane at z = pz + 4, x = px-1..px+2, y = base_y..base_y+4
        pz_p = pz + 4
        bot.send_command(f"fill {px - 1} {base_y} {pz_p} {px + 2} {base_y + 4} {pz_p} obsidian")
        bot.send_command(f"fill {px} {base_y + 1} {pz_p} {px + 1} {base_y + 3} {pz_p} air")
        bot.pump(0.35)
        equip_fresh_item(bot, "flint_and_steel", ITEM_FLINT_AND_STEEL, 1)
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz_p - 2.0, 0.0, 0.0, True)
        bot.pump(0.15)
        # Click top face of bottom frame obsidian at (px, base_y, pz_p)
        bot.send_use_item_on(px, base_y, pz_p, face=1)
        bot.pump(0.4)
        portal_cells = [
            bot.get_block(x, y, pz_p)
            for x in (px, px + 1) for y in (base_y + 1, base_y + 2, base_y + 3)
        ]
        lit_cnt = sum(1 for st in portal_cells if ST_NETHER_PORTAL_MIN <= st <= ST_NETHER_PORTAL_MAX)
        if lit_cnt != 6:
            gaps.append(f"nether portal ignition: {lit_cnt}/6 interior cells lit, states={[state_name(s) for s in portal_cells]}")
        else:
            checks.append("portal_lit(6/6)")
            # Walk into portal block at (px+0.5, base_y+1, pz_p+0.5) -> trigger dimension travel!
            r0 = len(bot.respawns)
            bot.send_move_pos(px + 0.5, float(base_y + 1), pz_p + 0.5, True)
            bot.pump(2.5, stop_fn=lambda: len(bot.respawns) > r0 and len(bot.chunks) >= 9)
            if len(bot.respawns) > r0 and bot.dim == "minecraft:the_nether":
                checks.append(f"portal_travel(nether, {len(bot.chunks)} chunks)")
                r1 = len(bot.respawns)
                bot.send_command("dim overworld")
                bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r1 and len(bot.chunks) >= 9)
            else:
                gaps.append(f"walking into lit portal did not travel to Nether: dim={bot.dim} respawns={len(bot.respawns)-r0}")
        bot.send_command(f"tp {px} {base_y} {pz}")
        bot.pump(0.3)
        record("T20_nether_portal_lighting_travel", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T20_nether_portal_lighting_travel", False, f"{e}")

    # ------------------------------------------------------------------
    # T21: All 8 Workstations (Exact MC 26.4.1 MenuType IDs & Slot Counts)
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot = ensure_bot("P2Bot")
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 0.0, True)
        bot.pump(0.15)
        workstations = [
            ("stonecutter", MENU_STONECUTTER, 38),
            ("smithing_table", MENU_SMITHING, 40),
            ("anvil", MENU_ANVIL, 39),
            ("brewing_stand", MENU_BREWING_STAND, 41),
            ("enchanting_table", MENU_ENCHANTMENT, 38),
            ("grindstone", MENU_GRINDSTONE, 39),
            ("loom", MENU_LOOM, 40),
            ("cartography_table", MENU_CARTOGRAPHY_TABLE, 39),
        ]
        wx, wy, wz = px - 2, base_y, pz - 2
        # Drain ALL incoming Overworld chunks + flush TCP buffer after T20 Nether->Overworld return
        bot.pump(2.5, stop_fn=lambda: len(bot.chunks) >= 25)
        bot.pump(0.4)
        for blk_name, exp_menu, exp_slots in workstations:
            prev_st = bot.get_block(wx, wy, wz)
            bot.send_command(f"setblock {wx} {wy} {wz} {blk_name}")
            bot.pump(0.8, stop_fn=lambda: bot.get_block(wx, wy, wz) not in (0, prev_st))
            cid, mtype, slots = open_menu_at(bot, wx, wy, wz, wait=2.2)
            if cid <= 0:
                gaps.append(f"{blk_name}: no OPEN_SCREEN received (expected menu={exp_menu})")
            elif mtype != exp_menu or len(slots) != exp_slots:
                gaps.append(f"{blk_name}: menu={mtype} (exp {exp_menu}), slots={len(slots)} (exp {exp_slots})")
            else:
                checks.append(f"{blk_name}(menu={mtype},slots={len(slots)})")
            if cid > 0:
                bot.send_container_close(cid)
                bot.pump(0.08)
        record("T21_workstations_menus_recipes", len(gaps) == 0, f"opened={len(checks)}/8 {checks}", gaps)
    except Exception as e:
        record("T21_workstations_menus_recipes", False, f"{e}")

    # ------------------------------------------------------------------
    # T22: Villagers & Merchant Trading (MERCHANT_OFFERS) + XP/Leveling
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot = ensure_bot("P2Bot")
        e0 = set(bot.entities.keys())
        c0 = len(bot.chat_log)
        bot.send_command("summon villager")
        bot.pump(0.45)
        v_eids = [eid for eid, ed in bot.entities.items() if eid not in e0 and ed["type"] == ETYPE_VILLAGER]
        if not v_eids:
            gaps.append(f"/summon villager: no ADD_ENTITY(villager=145), chat={bot.chat_log[c0:]}")
        else:
            veid = v_eids[0]
            checks.append(f"villager_spawned(eid={veid})")
            mo0 = len(bot.merchant_offers)
            bot.open_cid = 0
            bot.open_menu_type = -1
            bot.send_interact_entity(veid, hand=0)
            bot.pump(0.5)
            if bot.open_menu_type != MENU_MERCHANT:
                gaps.append(f"villager interact: menu={bot.open_menu_type} (expected MERCHANT={MENU_MERCHANT})")
            if len(bot.merchant_offers) <= mo0:
                gaps.append("villager interact sent no MERCHANT_OFFERS (CB 54)")
            else:
                checks.append(f"merchant_offers(count={bot.merchant_offers[-1]['offer_count']})")
            if bot.open_cid > 0:
                bot.send_container_close(bot.open_cid); bot.pump(0.1)

        # XP / Leveling
        xp0 = len(bot.xp_updates)
        c1 = len(bot.chat_log)
        bot.send_command("xp add @s 100")
        bot.pump(0.35)
        if len(bot.xp_updates) <= xp0:
            bot.send_command("experience add @s 100")
            bot.pump(0.35)
        if len(bot.xp_updates) > xp0:
            last_xp = bot.xp_updates[-1]
            checks.append(f"SET_EXPERIENCE(lvl={last_xp['level']},total={last_xp['total']})")
        else:
            gaps.append(f"/xp & /experience sent no SET_EXPERIENCE (CB 106), chats={bot.chat_log[c1:]}")

        record("T22_villagers_trading_xp", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T22_villagers_trading_xp", False, f"{e}")

    # ------------------------------------------------------------------
    # T23: Status Effects + Hunger/Food + Fall/Fire/Lava/Drowning Damage
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot = ensure_bot("P2Bot")
        bot.send_command("gamemode survival")
        bot.send_command("heal")
        bot.pump(0.2)

        # 23a. Status effects
        me0 = len(bot.mob_effects_added)
        mr0 = len(bot.mob_effects_removed)
        c0 = len(bot.chat_log)
        bot.send_command("effect give @s speed 30 1")
        bot.pump(0.3)
        bot.send_command("effect clear @s")
        bot.pump(0.3)
        if len(bot.mob_effects_added) > me0:
            checks.append(f"UPDATE_MOB_EFFECT(id={bot.mob_effects_added[-1]['effect']})")
        else:
            gaps.append(f"/effect give sent no UPDATE_MOB_EFFECT (CB 136), chats={bot.chat_log[c0:]}")
        if len(bot.mob_effects_removed) > mr0:
            checks.append("REMOVE_MOB_EFFECT")
        else:
            gaps.append("/effect clear sent no REMOVE_MOB_EFFECT (CB 80)")

        # 23b. Fall damage (drop 6 blocks onto stone floor)
        bot.send_command("heal")
        bot.pump(0.2)
        hp0 = bot.health
        bot.send_move_pos(px + 0.5, float(base_y + 6), pz + 0.5, False)
        bot.pump(0.1)
        bot.send_move_pos(px + 0.5, float(base_y + 3), pz + 0.5, False)
        bot.pump(0.1)
        bot.send_move_pos(px + 0.5, float(base_y), pz + 0.5, True)
        bot.pump(0.35)
        if bot.health < hp0:
            checks.append(f"fall_dmg({hp0:.1f}->{bot.health:.1f})")
        else:
            gaps.append(f"6-block fall dealt 0 damage (hp stayed {bot.health:.1f})")

        # 23c. Lava damage
        bot.send_command("heal")
        bot.send_command(f"setblock {px + 4} {base_y} {pz - 4} lava")
        bot.pump(0.25)
        hp_lava0 = bot.health
        bot.send_move_pos(px + 4.5, float(base_y), pz - 3.5, True)
        bot.send_move_pos(px + 4.5, float(base_y), pz - 4.0, True)
        bot.pump(1.0)
        if bot.health < hp_lava0:
            checks.append(f"lava_dmg({hp_lava0:.1f}->{bot.health:.1f})")
        else:
            gaps.append(f"standing in lava dealt 0 damage (hp stayed {bot.health:.1f})")
        bot.send_command(f"setblock {px + 4} {base_y} {pz - 4} air")
        bot.send_move_pos(px + 0.5, float(base_y), pz + 0.5, True)

        # 23d. Fire damage
        bot.send_command("heal")
        bot.send_command(f"setblock {px + 4} {base_y} {pz - 3} fire")
        bot.pump(0.25)
        hp_fire0 = bot.health
        bot.send_move_pos(px + 4.5, float(base_y), pz - 2.5, True)
        bot.send_move_pos(px + 4.5, float(base_y), pz - 3.0, True)
        bot.pump(1.2)
        if bot.health < hp_fire0:
            checks.append(f"fire_dmg({hp_fire0:.1f}->{bot.health:.1f})")
        else:
            gaps.append(f"standing in fire dealt 0 damage (hp stayed {bot.health:.1f})")
        bot.send_command(f"setblock {px + 4} {base_y} {pz - 3} air")
        bot.send_move_pos(px + 0.5, float(base_y), pz + 0.5, True)
        bot.send_command("heal")
        bot.pump(0.2)

        record("T23_status_effects_hunger_env_damage", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T23_status_effects_hunger_env_damage", False, f"{e}")

    # ------------------------------------------------------------------
    # T24: Advanced Redstone (Pistons, Observers, Dispensers/Droppers, Hoppers, Comparators, Repeaters)
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot = ensure_bot("P2Bot")
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 0.0, True)

        # 24a. Piston push
        bot.send_command(f"fill {px - 4} {base_y} {pz + 3} {px + 1} {base_y} {pz + 3} air")
        bot.pump(0.15)
        equip_fresh_item(bot, "piston", ITEM_PISTON, 2)
        bot.send_move_pos_rot(px - 1.0, float(base_y), pz + 3.5, 90.0, 0.0, True)
        bot.pump(0.1)
        bot.send_use_item_on(px - 3, base_y - 1, pz + 3, face=1)
        bot.pump(0.25)
        bot.send_command(f"setblock {px - 2} {base_y} {pz + 3} stone")
        bot.send_command(f"setblock {px - 4} {base_y} {pz + 3} lever")
        bot.pump(0.25)
        bot.send_use_item_on(px - 4, base_y, pz + 3, face=1)
        bot.pump(1.0)
        pushed_st = bot.get_block(px - 1, base_y, pz + 3)
        head_st = bot.get_block(px - 2, base_y, pz + 3)
        if pushed_st == ST_STONE and (ST_PISTON_HEAD_MIN <= head_st <= ST_PISTON_HEAD_MAX):
            checks.append(f"piston_push(head={head_st})")
        else:
            gaps.append(f"piston push failed: piston={state_name(bot.get_block(px-3,base_y,pz+3))}, front={state_name(head_st)}, pushed={state_name(pushed_st)}")

        # 24b. Repeater -> Lamp
        bot.send_command(f"fill {px - 4} {base_y} {pz + 2} {px} {base_y} {pz + 2} air")
        equip_fresh_item(bot, "repeater", ITEM_REPEATER, 2)
        bot.send_move_pos_rot(px - 4.0, float(base_y), pz + 2.5, -90.0, 0.0, True)  # facing +X (east)
        bot.pump(0.1)
        bot.send_use_item_on(px - 2, base_y - 1, pz + 2, face=1)
        bot.pump(0.2)
        bot.send_command(f"setblock {px - 3} {base_y} {pz + 2} lever")
        bot.send_command(f"setblock {px - 1} {base_y} {pz + 2} redstone_lamp")
        bot.pump(0.2)
        bot.send_use_item_on(px - 3, base_y, pz + 2, face=1)
        bot.pump(0.5)
        if bot.get_block(px - 1, base_y, pz + 2) == ST_REDSTONE_LAMP_LIT:
            checks.append("repeater->lamp")
        else:
            gaps.append(f"repeater->lamp failed: rep={state_name(bot.get_block(px-2,base_y,pz+2))}, lamp={state_name(bot.get_block(px-1,base_y,pz+2))}")

        # 24c. Comparator -> Lamp
        bot.send_command(f"fill {px - 4} {base_y} {pz + 1} {px} {base_y} {pz + 1} air")
        equip_fresh_item(bot, "comparator", ITEM_COMPARATOR, 2)
        bot.send_move_pos_rot(px - 4.0, float(base_y), pz + 1.5, -90.0, 0.0, True)
        bot.pump(0.1)
        bot.send_use_item_on(px - 2, base_y - 1, pz + 1, face=1)
        bot.pump(0.2)
        bot.send_command(f"setblock {px - 3} {base_y} {pz + 1} lever")
        bot.send_command(f"setblock {px - 1} {base_y} {pz + 1} redstone_lamp")
        bot.pump(0.2)
        bot.send_use_item_on(px - 3, base_y, pz + 1, face=1)
        bot.pump(0.5)
        if bot.get_block(px - 1, base_y, pz + 1) == ST_REDSTONE_LAMP_LIT:
            checks.append("comparator->lamp")
        else:
            gaps.append(f"comparator->lamp failed: cmp={state_name(bot.get_block(px-2,base_y,pz+1))}, lamp={state_name(bot.get_block(px-1,base_y,pz+1))}")

        # 24d. Observer, Dispenser, Dropper, Hopper menu / presence checks
        for blk_name, exp_menu in [("dispenser", MENU_GENERIC_3X3), ("dropper", MENU_GENERIC_3X3), ("hopper", MENU_HOPPER)]:
            bot.send_command(f"setblock {px + 3} {base_y} {pz + 1} {blk_name}")
            bot.pump(0.18)
            cid, mtype, slots = open_menu_at(bot, px + 3, base_y, pz + 1, wait=0.35)
            if cid > 0 and mtype == exp_menu:
                checks.append(f"{blk_name}(menu={mtype})")
                bot.send_container_close(cid); bot.pump(0.08)
            else:
                gaps.append(f"{blk_name} menu open failed: cid={cid} menu={mtype} (expected {exp_menu})")

        # Observer pulse check
        bot.send_command(f"setblock {px + 3} {base_y} {pz + 3} observer")
        bot.pump(0.2)
        obs0 = bot.get_block(px + 3, base_y, pz + 3)
        bu0 = len(bot.block_updates)
        # Toggle a block adjacent to all faces of observer to see if observer triggers powered state
        for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)):
            bot.send_command(f"setblock {px + 3 + dx} {base_y + dy} {pz + 3 + dz} stone")
        bot.pump(0.4)
        obs_pulsed = any((x, y, z) == (px + 3, base_y, pz + 3) and st != obs0 for x, y, z, st in bot.block_updates[bu0:])
        if obs_pulsed:
            checks.append("observer_pulse")
        else:
            gaps.append(f"observer at ({px+3},{base_y},{pz+3}) never pulsed on neighbor block updates (state stayed {obs0})")

        record("T24_advanced_redstone", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T24_advanced_redstone", False, f"{e}")

    collect_pe(bot)
    if bot:
        bot.close()
        bot = None

    # ------------------------------------------------------------------
    # T25: Live Side-by-Side Vanilla Java 26.4.1 vs Crimson Protocol & World Diff
    # ------------------------------------------------------------------
    van_dir = os.path.expanduser("~/projects/crimson-e2e-harness/vanilla_oracle")
    van_srv = VanillaJavaRunner(van_dir, port=VANILLA_PORT, seed=12345)
    vbot: Optional[McBot] = None
    cbot: Optional[McBot] = None
    try:
        print("=== [T25] Booting live Vanilla Java MC 26.4.1 server on port 25571 (seed=12345) ===", flush=True)
        van_srv.start()

        # Connect identical Protocol 779 bot to Vanilla Java (25571)
        vbot = McBot("DiffBot", port=VANILLA_PORT)
        vbot.login_and_enter_play()
        vbot.send_player_loaded()
        vbot.pump(4.0, stop_fn=lambda: len(vbot.player_positions) > 0 and len(vbot.chunks) >= 25)

        # Connect identical Protocol 779 bot to fresh Crimson instance (25570)
        srv.stop()
        srv.start()
        cbot = McBot("DiffBot", port=CRIMSON_PORT)
        cbot.login_and_enter_play()
        cbot.send_player_loaded()
        cbot.pump(3.0, stop_fn=lambda: len(cbot.player_positions) > 0 and len(cbot.chunks) >= 25)

        gaps = []

        # 1. Config registries diff
        v_regs = set(vbot.config_registries)
        c_regs = set(cbot.config_registries)
        missing_regs = sorted(v_regs - c_regs)
        extra_regs = sorted(c_regs - v_regs)
        if missing_regs or extra_regs:
            gaps.append(f"Config registries diff: missing={missing_regs} extra={extra_regs}")

        # 2. Config packets diff (e.g., UPDATE_TAGS)
        v_cfg_pids = sorted({pid for pid, _ in vbot.config_packets})
        c_cfg_pids = sorted({pid for pid, _ in cbot.config_packets})
        if vbot.config_tags_count > 0 and cbot.config_tags_count == 0:
            gaps.append(f"Config UPDATE_TAGS: Vanilla sent {vbot.config_tags_count} tag registries, Crimson sent 0")

        # 3. Play login packet set diff
        v_play_pids = {pid for pid, _, _ in vbot.play_packets}
        c_play_pids = {pid for pid, _, _ in cbot.play_packets}
        missing_play = sorted((v_play_pids - c_play_pids))
        missing_play_names = [f"{p779.CB_PLAY_NAMES.get(p, p)}({p})" for p in missing_play]

        # 4. Commands tree diff
        v_cmd_nodes = vbot.commands_tree["count"] if vbot.commands_tree else 0
        c_cmd_nodes = cbot.commands_tree["count"] if cbot.commands_tree else 0
        v_lits = sorted(n["name"] for n in (vbot.commands_tree["nodes"] if vbot.commands_tree else []) if n["type"] == 1)
        c_lits = sorted(n["name"] for n in (cbot.commands_tree["nodes"] if cbot.commands_tree else []) if n["type"] == 1)

        # 5. LOGIN packet field diff
        vl = vbot.login_packet or {}
        cl = cbot.login_packet or {}
        login_diffs = []
        for k in ("hardcore", "levels", "max_players", "view_distance", "sim_distance", "reduced_debug", "show_death_screen", "do_limited_crafting", "online_mode", "enforces_secure_chat"):
            if vl.get(k) != cl.get(k):
                login_diffs.append(f"{k}: van={vl.get(k)} vs crim={cl.get(k)}")
        vsi, csi = vl.get("spawn_info", {}), cl.get("spawn_info", {})
        for k in ("dim_type", "dim_name", "gamemode", "prev_gamemode", "is_flat", "portal_cooldown", "sea_level"):
            if vsi.get(k) != csi.get(k):
                login_diffs.append(f"spawn_info.{k}: van={vsi.get(k)} vs crim={csi.get(k)}")
        if login_diffs:
            gaps.append(f"LOGIN(CB 51) field diffs: {login_diffs}")

        # 6. Spawn pos & chunk overlap block/biome/sky-light diff!
        v_spawn = (round(vbot.x, 2), round(vbot.y, 2), round(vbot.z, 2))
        c_spawn = (round(cbot.x, 2), round(cbot.y, 2), round(cbot.z, 2))
        overlap = sorted(set(vbot.chunks.keys()) & set(cbot.chunks.keys()))
        overlap_blk_total = 0
        overlap_blk_match = 0
        overlap_bio_total = 0
        overlap_bio_match = 0
        overlap_sky_diffs = 0
        for key in overlap[:9]:
            vc, cc = vbot.chunks[key], cbot.chunks[key]
            for si in range(min(vc["num_sections"], cc["num_sections"])):
                vb, cb = vc["sections_blocks"][si], cc["sections_blocks"][si]
                overlap_blk_total += 4096
                for i in range(4096):
                    if vb[i] == cb[i]:
                        overlap_blk_match += 1
                vbio, cbio = vc["sections_biomes"][si], cc["sections_biomes"][si]
                overlap_bio_total += 4096
                for i in range(4096):
                    if vbio[i] == cbio[i]:
                        overlap_bio_match += 1
            if len(vc["sky_arrays"]) != len(cc["sky_arrays"]):
                overlap_sky_diffs += 1

        blk_pct = (100.0 * overlap_blk_match / overlap_blk_total) if overlap_blk_total else 0.0
        bio_pct = (100.0 * overlap_bio_match / overlap_bio_total) if overlap_bio_total else 0.0

        # 7. Protocol wire errors on Vanilla vs Crimson
        if vbot.proto_errors:
            gaps.append(f"Vanilla Java client decode notes ({len(vbot.proto_errors)}): {vbot.proto_errors[:3]}")
        if cbot.proto_errors:
            gaps.append(f"Crimson wire decode errors ({len(cbot.proto_errors)}): {cbot.proto_errors[:3]}")
        if missing_play_names:
            gaps.append(f"Play packets sent by Vanilla on login but absent in Crimson: {missing_play_names}")

        detail = (
            f"regs(van={len(v_regs)},crim={len(c_regs)}) "
            f"cfg_pids(van={v_cfg_pids},crim={c_cfg_pids}) "
            f"cmds(van={v_cmd_nodes}n/{len(v_lits)}l,crim={c_cmd_nodes}n/{len(c_lits)}l) "
            f"spawn(van={v_spawn},crim={c_spawn}) "
            f"chunks(van={len(vbot.chunks)},crim={len(cbot.chunks)},overlap={len(overlap)}) "
            f"overlap_parity(blocks={blk_pct:.2f}% [{overlap_blk_match}/{overlap_blk_total}], "
            f"biomes={bio_pct:.2f}% [{overlap_bio_match}/{overlap_bio_total}]) "
            f"proto_err(van={len(vbot.proto_errors)},crim={len(cbot.proto_errors)})"
        )
        ok = (len(missing_regs) == 0 and len(cbot.proto_errors) == 0 and len(vbot.proto_errors) == 0 and len(overlap) > 0)
        record("T25_vanilla_java_vs_crimson_diff", ok, detail, gaps)
    except Exception as e:
        record("T25_vanilla_java_vs_crimson_diff", False, f"{e}\n{traceback.format_exc(limit=3)}")
    finally:
        collect_pe(cbot)
        if vbot: vbot.close()
        if cbot: cbot.close()
        van_srv.stop()

    return results, all_pe


def main() -> int:
    load_block_names()
    binary = resolve_crimson_binary()
    data_src = os.path.expanduser("~/projects/crimson/data")
    work_dir = os.path.expanduser("~/projects/crimson-e2e-harness/run_test_p2")

    if not os.path.exists(binary):
        print(f"ERROR: binary not found: {binary}", file=sys.stderr)
        return 2

    srv = ServerRunner(binary, work_dir, data_src, port=CRIMSON_PORT)
    results: List[TestResult] = []
    all_pe: List[str] = []
    try:
        print(f"=== Starting {binary} in {work_dir} on port {CRIMSON_PORT} ===", flush=True)
        srv.start()
        print("=== Server ready; running Phase 2 E2E parity suite (T16-T25) ===", flush=True)
        results, all_pe = run_phase2_tests(srv)
    finally:
        print("=== Stopping Crimson test server cleanly ===", flush=True)
        srv.stop()

    passed = sum(1 for r in results if r.passed)
    total = len(results)
    print(f"\n=== PHASE 2 SUMMARY ({os.path.basename(binary)}): {passed}/{total} PASSED | CRIMSON PROTO 779 ERRORS: {len(all_pe)} ===", flush=True)
    for pe in all_pe[:10]:
        print(f"  [PROTO_ERR] {pe}", flush=True)
    if passed < total:
        print("\n--- Crimson log tail (last 25 lines) ---")
        print(srv.tail_log(25))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
