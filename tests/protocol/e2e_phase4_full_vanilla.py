#!/usr/bin/env python3
"""
Crimson MC 26.4.1 (Protocol 779) Phase 4 Full Vanilla Parity E2E Suite (T41–T52)

Verifies ALL 5 Drive-It-Home Frontiers live over Protocol 779 (asserting 0 decode errors):
  T41: Full MC 26.4.1 mob roster /summon + live A* wall-routing verification
  T42: Rideable mount (horse & happy_ghast) + INTERACT mount + MOVE_VEHICLE
  T43: Mob specialties (Piglin bartering, Armadillo brushing, Shulker Levitation,
       Elder Guardian Mining Fatigue, Frog slime-eat -> froglight, Villager trading)
  T44: Brigadier /execute chains (as, at, positioned, if|unless block|entity|score, store result score, run)
  T45: Full target selectors (@e[type=!player,tag=...,distance=..20,limit=2,sort=nearest,scores={...}])
       + /tag, /damage, /kill <selector>
  T46: Live .mcfunction datapack loader (#minecraft:load, #minecraft:tick, /function, /reload)
  T47: Admin/world commands (/clone, /bossbar, /forceload, /ride, /data, /clear)
  T48: Redstone Quasi-Connectivity (piston powered via block at y+1 extends & retracts)
  T49: Slime/Honey 12-block BFS Piston Cluster (Slime pulls Stone, does NOT pull Honey)
  T50: All-522 Waterlogging (oak_slab waterlogged true/false) + Bubble Columns (soul_sand UP / magma DOWN)
  T51: Niche Block Entities (Composter, Cauldron, Beehive, Chiseled Bookshelf, Decorated Pot,
       Archaeology Brush on suspicious_sand, Conduit Power aura)
  T52: LIVE 3-STAGE VANILLA JAVA 26.4.1 -> CRIMSON -> VANILLA JAVA 26.4.1 .mca WORLD ROUND-TRIP!

Ports used: 25585–25589 (isolated from production :25565 and Phase 1-3 :25570-25579).
"""

import glob
import json
import math
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import traceback
from typing import Any, Dict, List, Optional, Tuple

HARNESS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HARNESS_DIR)
import e2e_protocol779 as p779

JAVA_BIN = "/home/kenn/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/java-runtime-epsilon/bin/java"
DATA_SRC = os.path.expanduser("~/projects/crimson/data")
VANILLA_SEED_WORLD = os.path.join(HARNESS_DIR, "vanilla_oracle", "world")
RUN_ROOT = os.path.join(HARNESS_DIR, "run_phase4")

PORT_MAIN = 25585
PORT_DP = 25586
PORT_T52_CRIMSON = 25588
PORT_T52_VANILLA = 25589

# Exact MC 26.4.1 Item IDs
ITEM_ARMADILLO_SCUTE = 1026
ITEM_DIAMOND = 1035
ITEM_EMERALD = 1036
ITEM_GOLD_INGOT = 1045
ITEM_DIAMOND_PICKAXE = 1075
ITEM_WHEAT_SEEDS = 1088
ITEM_WHEAT = 1089
ITEM_BUCKET = 1151
ITEM_WATER_BUCKET = 1152
ITEM_BOOK = 1170
ITEM_BONE_MEAL = 1239
ITEM_BONE_MEAL_SERVER = 1241
ITEM_SHEARS = 1279
ITEM_GLASS_BOTTLE = 1294
ITEM_POTION = 1295
ITEM_HONEYCOMB = 1556
ITEM_OCHRE_FROGLIGHT = 1601
ITEM_BRUSH = 1606

# Exact MC 26.4.1 Blockstate IDs
ST_AIR = 0
ST_STONE = 1
ST_SAND = 121
ST_SUSPICIOUS_SAND_0 = 122
ST_DIAMOND_BLOCK = 6865
ST_SOUL_SAND = 9081
ST_CAULDRON_EMPTY = 11607
ST_CAULDRON_WATER_2 = 11609
ST_CAULDRON_WATER_3 = 11610
ST_SLIME_BLOCK = 14792
ST_PRISMARINE = 14796
ST_OAK_SLAB_WL_TRUE = 16004
ST_OAK_SLAB_WL_FALSE = 16005
ST_MAGMA_BLOCK = 17655
ST_BUBBLE_DOWN = 19480
ST_BUBBLE_UP = 19481
ST_COMPOSTER_0 = 25929
ST_COMPOSTER_8 = 25937
ST_HONEY_BLOCK = 26002

# Exact MC 26.4.1 Entity Type IDs
ENT_ALLAY = 2
ENT_ARMADILLO = 4
ENT_BEE = 10
ENT_BREEZE = 17
ENT_COW = 30
ENT_ELDER_GUARDIAN = 41
ENT_ENDER_DRAGON = 44
ENT_FROG = 56
ENT_HAPPY_GHAST = 60
ENT_HORSE = 68
ENT_ITEM = 69
ENT_PIG = 103
ENT_PIGLIN = 104
ENT_SHULKER = 117
ENT_SHULKER_BULLET = 118
ENT_SLIME = 123
ENT_SNIFFER = 124
ENT_VILLAGER = 145
ENT_ZOMBIE = 156


class RawCrimsonRunner:
    """Starts Crimson on an existing or fresh work_dir without clobbering world/."""

    def __init__(self, binary_path: str, work_dir: str, port: int, seed: int = 12345,
                 clean: bool = True, view_dist: int = 4):
        self.binary_path = binary_path
        self.work_dir = work_dir
        self.port = port
        self.seed = seed
        self.clean = clean
        self.view_dist = view_dist
        self.proc: Optional[subprocess.Popen] = None
        self.log_fp = None
        self.log_path = os.path.join(work_dir, "crimson.log")

    def start(self):
        if self.clean and os.path.exists(self.work_dir):
            shutil.rmtree(self.work_dir)
        os.makedirs(self.work_dir, exist_ok=True)
        data_dst = os.path.join(self.work_dir, "data")
        if not os.path.exists(data_dst):
            os.symlink(DATA_SRC, data_dst)
        props = (
            f"server-port={self.port}\n"
            "max-players=20\n"
            f"view-distance={self.view_dist}\n"
            f"simulation-distance={self.view_dist}\n"
            f"level-seed={self.seed}\n"
            "gamemode=survival\n"
            "difficulty=normal\n"
            "online-mode=false\n"
            "level-name=world\n"
            "motd=Crimson Phase4 E2E\n"
        )
        with open(os.path.join(self.work_dir, "server.properties"), "w") as f:
            f.write(props)
        self.log_fp = open(self.log_path, "wb")
        env = os.environ.copy()
        env["CRIMSON_PORT"] = str(self.port)
        self.proc = subprocess.Popen(
            [self.binary_path],
            cwd=self.work_dir,
            stdin=subprocess.PIPE,
            stdout=self.log_fp,
            stderr=subprocess.STDOUT,
            env=env,
        )
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"Crimson exited early ({self.proc.returncode}):\n{self.tail_log(30)}")
            try:
                s = socket.create_connection((p779.TEST_HOST, self.port), timeout=0.4)
                s.close()
                time.sleep(0.25)
                return
            except OSError:
                time.sleep(0.15)
        raise RuntimeError(f"Timed out waiting for Crimson on {self.port}:\n{self.tail_log(30)}")

    def stop(self) -> int:
        rc = 0
        if self.proc is not None:
            if self.proc.poll() is None:
                try:
                    if self.proc.stdin:
                        self.proc.stdin.write(b"stop\n")
                        self.proc.stdin.flush()
                    rc = self.proc.wait(timeout=12.0)
                except Exception:
                    try:
                        self.proc.send_signal(signal.SIGTERM)
                        rc = self.proc.wait(timeout=6.0)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        rc = self.proc.wait(timeout=5.0)
            else:
                rc = self.proc.returncode or 0
            self.proc = None
        if self.log_fp is not None:
            self.log_fp.close()
            self.log_fp = None
        return rc

    def tail_log(self, n: int = 30) -> str:
        if not os.path.exists(self.log_path):
            return ""
        with open(self.log_path, "r", errors="replace") as f:
            lines = f.readlines()
        return "".join(lines[-n:])


class RawVanillaRunner:
    """Starts official MC 26.4.1 Vanilla Java server on an EXISTING work_dir."""

    def __init__(self, work_dir: str, port: int, seed: int = 12345):
        self.work_dir = work_dir
        self.port = port
        self.seed = seed
        self.proc: Optional[subprocess.Popen] = None
        self.log_fp = None
        self.log_path = os.path.join(work_dir, "vanilla.log")

    def start(self):
        os.makedirs(self.work_dir, exist_ok=True)
        with open(os.path.join(self.work_dir, "eula.txt"), "w") as f:
            f.write("eula=true\n")
        lock_p = os.path.join(self.work_dir, "world", "session.lock")
        if os.path.exists(lock_p):
            try:
                os.remove(lock_p)
            except OSError:
                pass
        props = (
            f"server-port={self.port}\n"
            "max-players=20\n"
            "view-distance=6\n"
            "simulation-distance=6\n"
            "network-compression-threshold=256\n"
            f"level-seed={self.seed}\n"
            "gamemode=survival\n"
            "difficulty=normal\n"
            "online-mode=false\n"
            "white-list=false\n"
            "enforce-whitelist=false\n"
            "enforce-secure-profile=false\n"
            "motd=Vanilla Java 26.4.1 RoundTrip\n"
            "level-name=world\n"
            "spawn-protection=0\n"
        )
        with open(os.path.join(self.work_dir, "server.properties"), "w") as f:
            f.write(props)
        inner_jar = os.path.expanduser("~/projects/crimson/ref/inner-server-26.4.1.jar")
        lib_jars = sorted(glob.glob(os.path.expanduser("~/projects/crimson/ref/libraries/**/*.jar"), recursive=True))
        cp = ":".join([inner_jar] + lib_jars)
        self.log_fp = open(self.log_path, "wb")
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
                raise RuntimeError(f"Vanilla exited early ({self.proc.returncode}):\n{self.read_log()[-2000:]}")
            if os.path.exists(self.log_path):
                txt = self.read_log()
                if "Done (" in txt:
                    time.sleep(0.5)
                    return
            time.sleep(0.35)
        raise RuntimeError(f"Timed out waiting for Vanilla on {self.port}:\n{self.read_log()[-2000:]}")

    def stop(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                try:
                    if self.proc.stdin:
                        self.proc.stdin.write(b"stop\n")
                        self.proc.stdin.flush()
                    self.proc.wait(timeout=12.0)
                except Exception:
                    try:
                        self.proc.terminate()
                        self.proc.wait(timeout=5.0)
                    except Exception:
                        self.proc.kill()
            self.proc = None
        if self.log_fp is not None:
            self.log_fp.close()
            self.log_fp = None

    def read_log(self) -> str:
        if not os.path.exists(self.log_path):
            return ""
        with open(self.log_path, "r", errors="replace") as f:
            return f.read()


def join_bot(name: str, port: int, drain: float = 0.8, min_chunks: int = 9) -> p779.McBot:
    bot = p779.McBot(name, p779.TEST_HOST, port)
    bot.login_and_enter_play()
    bot.pump(3.0, stop_fn=lambda: len(bot.player_positions) > 0 and len(bot.chunks) >= min_chunks)
    # Drain remaining initial chunk burst until quiet (no packets for 0.18s)
    deadline = time.monotonic() + max(2.0, drain + 1.2)
    while time.monotonic() < deadline:
        n = bot.pump(0.18)
        if n == 0:
            break
    return bot


def give_in_slot0(bot: p779.McBot, item_name: str, item_id: int, count: int = 1) -> bool:
    """Clears inventory, gives item into hotbar slot 0 (inv 36), selects slot 0."""
    bot.send_command("clear")
    bot.pump(0.18)
    bot.send_command(f"give @s {item_name} {count}")
    bot.pump(0.28, stop_fn=lambda: bot.find_inv_slot(item_id) is not None)
    slot = bot.find_inv_slot(item_id)
    if slot is None:
        return False
    if 36 <= slot <= 44:
        bot.send_set_held_slot(slot - 36)
        bot.pump(0.12)
        return True
    return False


def find_spawned_item_or_inv(bot: p779.McBot, wanted_ids: set, prev_item_eids: set) -> Optional[int]:
    """Returns matched item_id if found in inventory OR in newly spawned item entity metadata."""
    for iid in wanted_ids:
        if bot.find_inv_slot(iid) is not None:
            return iid
    for eid, ent in bot.entities.items():
        if eid in prev_item_eids:
            continue
        if ent.get("type") == ENT_ITEM:
            meta = bot.entity_meta.get(eid, {})
            slot_val = meta.get(8)
            if isinstance(slot_val, dict) and slot_val.get("item_id") in wanted_ids:
                return slot_val.get("item_id")
    return None


def find_clear_y(bot: p779.McBot, x: int, z: int) -> int:
    """Returns a flat open Y just above ground around (x, z)."""
    y = int(math.floor(bot.y))
    return max(y, 70)


def main():
    binary = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/projects/crimson/crimson_unified")
    if not os.path.exists(binary):
        print(f"ERROR: binary not found: {binary}")
        sys.exit(2)

    os.makedirs(RUN_ROOT, exist_ok=True)
    results: List[Tuple[str, bool, str, List[str]]] = []
    all_proto_errors: List[str] = []

    def record(name: str, ok: bool, detail: str, gaps: Optional[List[str]] = None):
        g = gaps or []
        results.append((name, ok, detail, g))
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}: {detail}", flush=True)
        for gap in g:
            print(f"       GAP: {gap}", flush=True)

    main_srv = RawCrimsonRunner(binary, os.path.join(RUN_ROOT, "main_srv"), PORT_MAIN, seed=12345, clean=True)
    try:
        main_srv.start()
        print(f"=== Started main Crimson server ({os.path.basename(binary)}) on :{PORT_MAIN} ===", flush=True)

        # ======================================================================
        # T41: Full MC 26.4.1 Mob Roster /summon + Live A* Wall-Routing
        # ======================================================================
        b41 = None
        try:
            b41 = join_bot("Bot41", PORT_MAIN, drain=1.0)
            checks41, gaps41 = [], []
            px, base_y, pz = int(math.floor(b41.x)), max(int(math.floor(b41.y)) + 8, 85), int(math.floor(b41.z))
            # Build clean platform high enough to be obstacle-free
            b41.send_command(f"fill {px - 10} {base_y - 1} {pz - 10} {px + 10} {base_y - 1} {pz + 10} stone")
            b41.send_command(f"fill {px - 10} {base_y} {pz - 10} {px + 10} {base_y + 6} {pz + 10} air")
            b41.send_command(f"tp {px + 0.5} {base_y} {pz + 0.5}")
            b41.pump(0.45)

            roster = [
                ("armadillo", ENT_ARMADILLO),
                ("allay", ENT_ALLAY),
                ("frog", ENT_FROG),
                ("sniffer", ENT_SNIFFER),
                ("shulker", ENT_SHULKER),
                ("happy_ghast", ENT_HAPPY_GHAST),
                ("piglin", ENT_PIGLIN),
                ("breeze", ENT_BREEZE),
                ("ender_dragon", ENT_ENDER_DRAGON),
            ]
            spawned_types = set()
            for mname, etype in roster:
                prev_eids = set(b41.entities.keys())
                b41.send_command(f"summon {mname} {px + 3} {base_y} {pz}")
                b41.pump(0.25, stop_fn=lambda et=etype, pe=prev_eids: any(
                    eid not in pe and e.get("type") == et for eid, e in b41.entities.items()
                ))
                found = [eid for eid, e in b41.entities.items() if eid not in prev_eids and e.get("type") == etype]
                if found:
                    spawned_types.add(mname)
                else:
                    gaps41.append(f"summon {mname} (type={etype}) not seen in ADD_ENTITY")
            if len(spawned_types) == len(roster):
                checks41.append(f"roster({len(spawned_types)}/9)")

            # Clean all mobs before A* wall-routing test
            b41.send_command("kill @e[type=!player]")
            b41.pump(0.35)

            # Build A* wall arena: solid 3-high wall along z=pz from x=px-2..px+2
            b41.send_command(f"fill {px - 2} {base_y} {pz} {px + 2} {base_y + 2} {pz} stone")
            # Stand in survival at (px+0.5, base_y, pz+4.5)
            b41.send_command("gamemode survival")
            b41.send_command(f"tp {px + 0.5} {base_y} {pz + 4.5}")
            b41.send_move_pos(px + 0.5, float(base_y), pz + 4.5, True)
            b41.pump(0.3)

            prev_z = set(b41.entities.keys())
            b41.send_command(f"summon zombie {px} {base_y} {pz - 4}")
            b41.pump(0.35, stop_fn=lambda: any(
                eid not in prev_z and e.get("type") == ENT_ZOMBIE for eid, e in b41.entities.items()
            ))
            z_eids = [eid for eid, e in b41.entities.items() if eid not in prev_z and e.get("type") == ENT_ZOMBIE]
            if not z_eids:
                gaps41.append("A* zombie failed to spawn")
            else:
                zeid = z_eids[0]
                max_lat_dev = 0.0
                max_z_reached = b41.entities[zeid]["z"]
                went_through_wall = False
                end_t = time.monotonic() + 5.5
                while time.monotonic() < end_t:
                    b41.send_move_pos(px + 0.5, float(base_y), pz + 4.5, True)
                    b41.pump(0.25)
                    ent = b41.entities.get(zeid)
                    if ent:
                        zx, zz = ent["x"], ent["z"]
                        lat = abs(zx - (px + 0.5))
                        if lat > max_lat_dev:
                            max_lat_dev = lat
                        if zz > max_z_reached:
                            max_z_reached = zz
                        if abs(zz - (pz + 0.5)) < 0.35 and (px - 1.7) < zx < (px + 2.7):
                            went_through_wall = True
                        if max_lat_dev >= 2.1 and max_z_reached > pz + 0.5:
                            break
                if max_lat_dev >= 1.8 and max_z_reached > pz - 0.5 and not went_through_wall:
                    checks41.append(f"astar_wall_route(lat={max_lat_dev:.2f},dz={max_z_reached - (pz - 4):.2f})")
                else:
                    gaps41.append(
                        f"astar_wall_route failed: lat={max_lat_dev:.2f}, max_z={max_z_reached:.2f} (wall z={pz}), "
                        f"through_wall={went_through_wall}"
                    )

            b41.send_command("kill @e[type=!player]")
            b41.send_command(f"fill {px - 2} {base_y} {pz} {px + 2} {base_y + 2} {pz} air")
            b41.pump(0.25)
            all_proto_errors.extend(b41.proto_errors)
            ok41 = len(gaps41) == 0 and len(b41.proto_errors) == 0
            record("T41_mob_roster_and_astar_wall_routing", ok41,
                   f"checks={checks41}, proto_err={len(b41.proto_errors)}", gaps41)
            b41.close(); b41 = None
        except Exception as e:
            record("T41_mob_roster_and_astar_wall_routing", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b41: b41.close()

        # ======================================================================
        # T42: Rideable Mount (Horse + Happy Ghast) + INTERACT + MOVE_VEHICLE
        # ======================================================================
        b42 = None
        try:
            b42 = join_bot("Bot42", PORT_MAIN, drain=0.8)
            checks42, gaps42 = [], []
            b42.send_command(f"tp {px + 0.5} {base_y} {pz + 0.5}")
            b42.send_command("kill @e[type=!player]")
            b42.pump(0.35)

            for mname, etype in [("horse", ENT_HORSE), ("happy_ghast", ENT_HAPPY_GHAST)]:
                prev_eids = set(b42.entities.keys())
                b42.send_command(f"summon {mname} {px + 2} {base_y} {pz}")
                b42.pump(0.35, stop_fn=lambda et=etype, pe=prev_eids: any(
                    eid not in pe and e.get("type") == et for eid, e in b42.entities.items()
                ))
                meids = [eid for eid, e in b42.entities.items() if eid not in prev_eids and e.get("type") == etype]
                if not meids:
                    gaps42.append(f"{mname} failed to spawn")
                    continue
                meid = meids[0]
                prev_pass = len(b42.passenger_updates)
                b42.send_interact_entity(meid, hand=0)
                b42.pump(0.4, stop_fn=lambda pp=prev_pass: len(b42.passenger_updates) > pp)
                mounted = any(
                    pu.get("vehicle_eid") == meid and b42.eid in pu.get("passengers", [])
                    for pu in b42.passenger_updates[prev_pass:]
                )
                if not mounted:
                    gaps42.append(f"{mname} INTERACT mount did not emit SET_PASSENGERS (got {b42.passenger_updates[prev_pass:]})")
                    continue
                # Move vehicle +5 blocks in X
                tx, ty, tz = float(px + 6), float(base_y), float(pz + 1)
                b42.send_move_vehicle(tx, ty, tz, yaw=45.0, pitch=0.0, on_ground=True)
                b42.pump(0.25)
                prev_chat = len(b42.chat_log)
                b42.send_command("data get entity @s")
                b42.pump(0.3, stop_fn=lambda pc=prev_chat: len(b42.chat_log) > pc)
                chat_str = " ".join(b42.chat_log[prev_chat:])
                moved_ok = (f"{px + 6}" in chat_str)
                # Dismount
                prev_pass2 = len(b42.passenger_updates)
                b42.send_command("ride @s dismount")
                b42.pump(0.3, stop_fn=lambda pp=prev_pass2: len(b42.passenger_updates) > pp)
                dismounted = any(
                    pu.get("vehicle_eid") == meid and len(pu.get("passengers", [])) == 0
                    for pu in b42.passenger_updates[prev_pass2:]
                )
                if mounted and moved_ok and dismounted:
                    checks42.append(f"{mname}(mount+move_veh+dismount)")
                else:
                    gaps42.append(f"{mname} incomplete: mounted={mounted}, moved={moved_ok} ({chat_str!r}), dismount={dismounted}")

            b42.send_command("kill @e[type=!player]")
            b42.pump(0.25)
            all_proto_errors.extend(b42.proto_errors)
            ok42 = len(gaps42) == 0 and len(b42.proto_errors) == 0
            record("T42_rideable_mounts_interact_move_vehicle", ok42,
                   f"checks={checks42}, proto_err={len(b42.proto_errors)}", gaps42)
            b42.close(); b42 = None
        except Exception as e:
            record("T42_rideable_mounts_interact_move_vehicle", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b42: b42.close()

        # ======================================================================
        # T43: Mob Specialties (Piglin, Armadillo, Shulker, Elder Guardian, Frog, Villager)
        # ======================================================================
        b43 = None
        try:
            b43 = join_bot("Bot43", PORT_MAIN, drain=0.8)
            checks43, gaps43 = [], []
            b43.send_command("gamemode survival")
            b43.send_command("heal")
            b43.send_command("effect clear @s")
            b43.send_command(f"tp {px + 0.5} {base_y} {pz + 0.5}")
            b43.send_move_pos(px + 0.5, float(base_y), pz + 0.5, True)
            b43.send_command("kill @e[type=!player]")
            b43.pump(0.35)

            # 43a. Piglin Gold Bartering
            give_in_slot0(b43, "gold_ingot", ITEM_GOLD_INGOT, 4)
            prev_eids = set(b43.entities.keys())
            b43.send_command(f"summon piglin {px + 1} {base_y} {pz}")
            b43.pump(0.35, stop_fn=lambda: any(
                eid not in prev_eids and e.get("type") == ENT_PIGLIN for eid, e in b43.entities.items()
            ))
            peids = [eid for eid, e in b43.entities.items() if eid not in prev_eids and e.get("type") == ENT_PIGLIN]
            if peids:
                inv_before = {k: (v.get("item_id"), v.get("count")) for k, v in b43.inv_slots.items()}
                item_eids_before = {eid for eid, e in b43.entities.items() if e.get("type") == ENT_ITEM}
                b43.send_interact_entity(peids[0], hand=0)
                b43.pump(0.8)
                gold_now = sum(v.get("count", 0) for v in b43.inv_slots.values() if v.get("item_id") == ITEM_GOLD_INGOT)
                new_items = [v.get("item_id") for v in b43.inv_slots.values() if v.get("item_id", 0) not in (0, ITEM_GOLD_INGOT)]
                spawned_barter = [eid for eid, e in b43.entities.items() if eid not in item_eids_before and e.get("type") == ENT_ITEM]
                if gold_now < 4 and (len(new_items) > 0 or len(spawned_barter) > 0):
                    checks43.append(f"piglin_barter(gold_left={gold_now},got={new_items or spawned_barter})")
                else:
                    gaps43.append(f"piglin_barter failed: gold_now={gold_now}, new_items={new_items}, spawned={spawned_barter}")
            else:
                gaps43.append("piglin failed to spawn")
            b43.send_command("kill @e[type=!player]")
            b43.pump(0.25)

            # 43b. Armadillo Brushing -> armadillo_scute (1026)
            give_in_slot0(b43, "brush", ITEM_BRUSH, 1)
            prev_eids = set(b43.entities.keys())
            b43.send_command(f"summon armadillo {px + 1} {base_y} {pz}")
            b43.pump(0.35, stop_fn=lambda: any(
                eid not in prev_eids and e.get("type") == ENT_ARMADILLO for eid, e in b43.entities.items()
            ))
            aeids = [eid for eid, e in b43.entities.items() if eid not in prev_eids and e.get("type") == ENT_ARMADILLO]
            if aeids:
                item_eids_before = {eid for eid, e in b43.entities.items() if e.get("type") == ENT_ITEM}
                b43.send_interact_entity(aeids[0], hand=0)
                b43.pump(1.1, stop_fn=lambda: find_spawned_item_or_inv(b43, {ITEM_ARMADILLO_SCUTE}, item_eids_before) is not None)
                got_scute = find_spawned_item_or_inv(b43, {ITEM_ARMADILLO_SCUTE}, item_eids_before)
                if got_scute == ITEM_ARMADILLO_SCUTE:
                    checks43.append("armadillo_brush(scute=1026)")
                else:
                    gaps43.append(f"armadillo_brush did not yield scute 1026 (inv={b43.inv_slots})")
            else:
                gaps43.append("armadillo failed to spawn")
            b43.send_command("kill @e[type=!player]")
            b43.pump(0.25)

            # 43c. Shulker Levitation (effect 24) + Shulker Bullet (118)
            b43.send_command("effect clear @s")
            b43.send_command("heal")
            b43.pump(0.2)
            prev_eff = len(b43.mob_effects_added)
            prev_eids = set(b43.entities.keys())
            b43.send_command(f"summon shulker {px + 3} {base_y} {pz}")
            b43.pump(1.5, stop_fn=lambda: any(e.get("effect") == 24 for e in b43.mob_effects_added[prev_eff:]))
            got_lev = any(e.get("effect") == 24 for e in b43.mob_effects_added[prev_eff:])
            got_bul = any(eid not in prev_eids and e.get("type") == ENT_SHULKER_BULLET for eid, e in b43.entities.items())
            if got_lev:
                checks43.append(f"shulker(levitation=24,bullet={got_bul})")
            else:
                gaps43.append(f"shulker failed: lev={got_lev}, bullet={got_bul}, effs={b43.mob_effects_added[prev_eff:]}")
            b43.send_command("kill @e[type=!player]")
            b43.send_command("effect clear @s")
            b43.send_command(f"tp {px + 0.5} {base_y} {pz + 0.5}")
            b43.send_move_pos(px + 0.5, float(base_y), pz + 0.5, True)
            b43.pump(0.25)

            # 43d. Elder Guardian Mining Fatigue III (effect 3, amp 2) + GameEvent 10
            prev_eff = len(b43.mob_effects_added)
            prev_ge = len(b43.game_events)
            b43.send_command(f"summon elder_guardian {px + 4} {base_y} {pz}")
            b43.pump(2.0, stop_fn=lambda: (
                any(e.get("effect") == 3 for e in b43.mob_effects_added[prev_eff:])
                and any(ev == 10 for ev, _ in b43.game_events[prev_ge:])
            ))
            got_mf = any(e.get("effect") == 3 for e in b43.mob_effects_added[prev_eff:])
            got_ge10 = any(ev == 10 for ev, _ in b43.game_events[prev_ge:])
            if got_mf and got_ge10:
                checks43.append("elder_guardian(mining_fatigue=3+ge10)")
            else:
                gaps43.append(f"elder_guardian failed: mf={got_mf}, ge10={got_ge10}")
            b43.send_command("kill @e[type=!player]")
            b43.send_command("effect clear @s")
            b43.send_command("heal")
            b43.pump(0.25)

            # 43e. Frog eats tiny Slime (size==1) -> Ochre Froglight (1601)
            b43.send_command("clear")
            b43.pump(0.18)
            item_eids_before = {eid for eid, e in b43.entities.items() if e.get("type") == ENT_ITEM}
            b43.send_command(f"summon frog {px + 1} {base_y} {pz}")
            b43.send_command(f"summon slime {px + 1} {base_y} {pz}")
            b43.pump(0.35)
            # Split size 4 -> size 2 -> size 1 via /damage (triggers on_mob_killed_conn split!)
            b43.send_command("damage @e[type=slime] 50")
            b43.pump(0.3)
            b43.send_command("damage @e[type=slime] 50")
            b43.pump(1.2, stop_fn=lambda: find_spawned_item_or_inv(b43, {ITEM_OCHRE_FROGLIGHT}, item_eids_before) is not None)
            got_fl = find_spawned_item_or_inv(b43, {ITEM_OCHRE_FROGLIGHT}, item_eids_before)
            if got_fl == ITEM_OCHRE_FROGLIGHT:
                checks43.append("frog_slime_eat(froglight=1601)")
            else:
                gaps43.append(f"frog_slime_eat did not drop froglight 1601 (inv={b43.inv_slots})")
            b43.send_command("kill @e[type=!player]")
            b43.pump(0.25)

            # 43f. Villager Trade Offers
            prev_eids = set(b43.entities.keys())
            prev_offers = len(b43.merchant_offers)
            b43.send_command(f"summon villager {px + 2} {base_y} {pz}")
            b43.pump(0.35, stop_fn=lambda: any(
                eid not in prev_eids and e.get("type") == ENT_VILLAGER for eid, e in b43.entities.items()
            ))
            veids = [eid for eid, e in b43.entities.items() if eid not in prev_eids and e.get("type") == ENT_VILLAGER]
            if veids:
                b43.send_interact_entity(veids[0], hand=0)
                b43.pump(0.5, stop_fn=lambda: len(b43.merchant_offers) > prev_offers)
                if len(b43.merchant_offers) > prev_offers and b43.merchant_offers[-1].get("offer_count", 0) >= 1:
                    checks43.append(f"villager_trade(offers={b43.merchant_offers[-1]['offer_count']})")
                    b43.send_container_close(b43.open_cid)
                else:
                    gaps43.append(f"villager_trade did not receive MERCHANT_OFFERS (got {b43.merchant_offers[prev_offers:]})")
            else:
                gaps43.append("villager failed to spawn")

            b43.send_command("kill @e[type=!player]")
            b43.pump(0.25)
            all_proto_errors.extend(b43.proto_errors)
            ok43 = len(gaps43) == 0 and len(b43.proto_errors) == 0
            record("T43_mob_specialties_barter_brush_shulker_eg_frog_villager", ok43,
                   f"checks={checks43}, proto_err={len(b43.proto_errors)}", gaps43)
            b43.close(); b43 = None
        except Exception as e:
            record("T43_mob_specialties_barter_brush_shulker_eg_frog_villager", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b43: b43.close()

        # ======================================================================
        # T44: Brigadier /execute Chains
        # ======================================================================
        b44 = None
        try:
            b44 = join_bot("Bot44", PORT_MAIN, drain=0.8)
            checks44, gaps44 = [], []
            ex, ey, ez = px - 4, base_y, pz - 4
            b44.send_command(f"fill {ex - 1} {ey} {ez - 1} {ex + 7} {ey + 4} {ez + 2} air")
            b44.send_command("kill @e[type=!player]")
            b44.send_command("scoreboard objectives add ex_res dummy")
            b44.pump(0.25)

            # positioned + if block + run setblock
            b44.send_command(f"setblock {ex} {ey} {ez} diamond_block")
            b44.send_command(f"execute positioned {ex} {ey} {ez} if block ~ ~ ~ diamond_block run setblock {ex + 1} {ey} {ez} gold_block")
            # unless block (true branch) & unless block (false branch)
            b44.send_command(f"execute unless block {ex} {ey} {ez} stone run setblock {ex + 2} {ey} {ez} iron_block")
            b44.send_command(f"execute unless block {ex} {ey} {ez} diamond_block run setblock {ex + 3} {ey} {ez} iron_block")
            b44.pump(0.35)

            st_gold = b44.get_block(ex + 1, ey, ez)
            st_iron_t = b44.get_block(ex + 2, ey, ez)
            st_iron_f = b44.get_block(ex + 3, ey, ez)
            if st_gold != 0 and st_iron_t != 0 and st_iron_f == 0:
                checks44.append(f"pos_if_unless_block(gold={st_gold},iron={st_iron_t},skip=0)")
            else:
                gaps44.append(f"pos_if_unless_block failed: gold={st_gold}, iron_t={st_iron_t}, iron_f={st_iron_f}")

            # as + at + if entity + run
            b44.send_command(f"summon cow {ex + 4} {ey} {ez}")
            b44.pump(0.25)
            b44.send_command(f"execute as @e[type=cow] at @s if entity @s run setblock {ex + 4} {ey + 2} {ez} emerald_block")
            b44.pump(0.3)
            st_em = b44.get_block(ex + 4, ey + 2, ez)
            if st_em != 0:
                checks44.append(f"as_at_if_entity(emerald={st_em})")
            else:
                gaps44.append(f"as_at_if_entity failed: block at ({ex+4},{ey+2},{ez})={st_em}")

            # store result score + if score ... matches
            b44.send_command(f"execute store result score @s ex_res run clone {ex} {ey} {ez} {ex + 1} {ey} {ez} {ex} {ey + 3} {ez}")
            b44.pump(0.25)
            b44.send_command(f"execute if score @s ex_res matches 2..5 run setblock {ex + 5} {ey} {ez} lapis_block")
            b44.send_command(f"execute if score @s ex_res matches 10..20 run setblock {ex + 6} {ey} {ez} lapis_block")
            b44.pump(0.3)
            st_lap_t = b44.get_block(ex + 5, ey, ez)
            st_lap_f = b44.get_block(ex + 6, ey, ez)
            if st_lap_t != 0 and st_lap_f == 0:
                checks44.append(f"store_result_if_score(lapis={st_lap_t},skip=0)")
            else:
                gaps44.append(f"store_result_if_score failed: lap_t={st_lap_t}, lap_f={st_lap_f}")

            b44.send_command("kill @e[type=!player]")
            b44.pump(0.2)
            all_proto_errors.extend(b44.proto_errors)
            ok44 = len(gaps44) == 0 and len(b44.proto_errors) == 0
            record("T44_brigadier_execute_chains", ok44,
                   f"checks={checks44}, proto_err={len(b44.proto_errors)}", gaps44)
            b44.close(); b44 = None
        except Exception as e:
            record("T44_brigadier_execute_chains", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b44: b44.close()

        # ======================================================================
        # T45: Target Selectors + /tag + /damage + /kill <selector>
        # ======================================================================
        b45 = None
        try:
            b45 = join_bot("Bot45", PORT_MAIN, drain=0.8)
            checks45, gaps45 = [], []
            b45.send_command(f"tp {px + 0.5} {base_y} {pz + 0.5}")
            b45.send_command("kill @e[type=!player]")
            b45.pump(0.3)

            # Summon 3 cows at dist 2, 4, 7 + 1 pig at dist 3
            prev_eids = set(b45.entities.keys())
            b45.send_command(f"summon cow {px + 2} {base_y} {pz}")
            b45.send_command(f"summon cow {px + 4} {base_y} {pz}")
            b45.send_command(f"summon cow {px + 7} {base_y} {pz}")
            b45.send_command(f"summon pig {px + 3} {base_y} {pz}")
            b45.pump(0.4)
            cow_eids = [eid for eid, e in b45.entities.items() if eid not in prev_eids and e.get("type") == ENT_COW]
            pig_eids = [eid for eid, e in b45.entities.items() if eid not in prev_eids and e.get("type") == ENT_PIG]

            # Tag 2 nearest cows
            prev_chat = len(b45.chat_log)
            b45.send_command("tag @e[type=cow,distance=..20,limit=2,sort=nearest] add marked")
            b45.pump(0.3, stop_fn=lambda: len(b45.chat_log) > prev_chat)
            tag_msg = " ".join(b45.chat_log[prev_chat:])
            if "Added tag 'marked' to 2" in tag_msg:
                checks45.append("tag_limit2_nearest(2)")
            else:
                gaps45.append(f"tag_limit2_nearest failed: {tag_msg!r}")

            # scores={...} selector test on player
            b45.send_command("scoreboard objectives add sel_sc dummy")
            b45.send_command("scoreboard players set Bot45 sel_sc 42")
            prev_chat2 = len(b45.chat_log)
            b45.send_command("execute if entity @a[scores={sel_sc=40..50}] run say SCORE_SEL_OK")
            b45.send_command("execute if entity @a[scores={sel_sc=100..200}] run say SCORE_SEL_BAD")
            b45.pump(0.35)
            sc_msg = " ".join(b45.chat_log[prev_chat2:])
            if "SCORE_SEL_OK" in sc_msg and "SCORE_SEL_BAD" not in sc_msg:
                checks45.append("scores_selector(ok)")
            else:
                gaps45.append(f"scores_selector failed: {sc_msg!r}")

            # /damage 1 nearest marked cow
            prev_hurt = len(b45.hurt_events)
            prev_chat3 = len(b45.chat_log)
            b45.send_command("damage @e[type=cow,tag=marked,limit=1,sort=nearest] 4")
            b45.pump(0.35, stop_fn=lambda: len(b45.chat_log) > prev_chat3)
            dmg_msg = " ".join(b45.chat_log[prev_chat3:])
            if "Applied 4" in dmg_msg and "1 target" in dmg_msg and len(b45.hurt_events) > prev_hurt:
                checks45.append("damage_selector(1_cow+hurt)")
            else:
                gaps45.append(f"damage_selector failed: msg={dmg_msg!r}, hurts={len(b45.hurt_events) - prev_hurt}")

            # /kill @e[type=!player,tag=marked] -> kills ONLY the 2 marked cows, leaves 3rd cow & pig alive!
            prev_rem = len(b45.removed_eids)
            b45.send_command("kill @e[type=!player,tag=marked]")
            b45.pump(0.4)
            rem_now = set(b45.removed_eids[prev_rem:])
            killed_cows = [e for e in cow_eids if e in rem_now]
            killed_pigs = [e for e in pig_eids if e in rem_now]
            if len(killed_cows) == 2 and len(killed_pigs) == 0 and b45.health > 0:
                checks45.append("kill_selector(2_marked_cows_only)")
            else:
                gaps45.append(f"kill_selector failed: killed_cows={len(killed_cows)}/3, killed_pigs={len(killed_pigs)}/1")

            b45.send_command("kill @e[type=!player]")
            b45.pump(0.25)
            all_proto_errors.extend(b45.proto_errors)
            ok45 = len(gaps45) == 0 and len(b45.proto_errors) == 0
            record("T45_selectors_tag_damage_kill", ok45,
                   f"checks={checks45}, proto_err={len(b45.proto_errors)}", gaps45)
            b45.close(); b45 = None
        except Exception as e:
            record("T45_selectors_tag_damage_kill", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b45: b45.close()

        # ======================================================================
        # T47: Admin/World Commands (/clone, /bossbar, /forceload, /ride, /data, /clear)
        # ======================================================================
        b47 = None
        try:
            b47 = join_bot("Bot47", PORT_MAIN, drain=0.8)
            checks47, gaps47 = [], []
            cx, cy, cz = px - 6, base_y, pz + 3
            b47.send_command(f"tp {px + 0.5} {base_y} {pz + 0.5}")
            b47.send_command("kill @e[type=!player]")
            b47.pump(0.25)

            # /clone
            b47.send_command(f"setblock {cx} {cy} {cz} diamond_block")
            b47.send_command(f"setblock {cx + 1} {cy} {cz} gold_block")
            b47.send_command(f"setblock {cx} {cy + 2} {cz} air")
            b47.send_command(f"setblock {cx + 1} {cy + 2} {cz} air")
            b47.send_command(f"clone {cx} {cy} {cz} {cx + 1} {cy} {cz} {cx} {cy + 2} {cz}")
            b47.pump(0.35)
            if b47.get_block(cx, cy + 2, cz) == ST_DIAMOND_BLOCK and b47.get_block(cx + 1, cy + 2, cz) != 0:
                checks47.append("clone(2blks)")
            else:
                gaps47.append(f"clone failed: dst0={b47.get_block(cx, cy+2, cz)}, dst1={b47.get_block(cx+1, cy+2, cz)}")

            # /bossbar add / set max / set value / list / remove
            prev_bb = len(b47.boss_events)
            b47.send_command("bossbar add test:bar MyBoss")
            b47.send_command("bossbar set test:bar max 200")
            b47.send_command("bossbar set test:bar value 100")
            b47.send_command("bossbar list")
            b47.send_command("bossbar remove test:bar")
            b47.pump(0.4)
            bb_acts = [ev.get("action") for ev in b47.boss_events[prev_bb:]]
            if 0 in bb_acts and 2 in bb_acts and 1 in bb_acts:
                checks47.append(f"bossbar(acts={bb_acts})")
            else:
                gaps47.append(f"bossbar missing add/progress/remove: acts={bb_acts}")

            # /forceload
            prev_chat = len(b47.chat_log)
            b47.send_command("forceload add 160 160")
            b47.send_command("forceload query 160 160")
            b47.send_command("forceload remove 160 160")
            b47.pump(0.3)
            fl_msg = " ".join(b47.chat_log[prev_chat:])
            if "Marked chunk [10, 10]" in fl_msg and "Unmarked chunk [10, 10]" in fl_msg:
                checks47.append("forceload(add+query+remove)")
            else:
                gaps47.append(f"forceload failed: {fl_msg!r}")

            # /ride mount + dismount
            prev_eids = set(b47.entities.keys())
            b47.send_command(f"summon cow {px + 2} {base_y} {pz}")
            b47.pump(0.3)
            ceids = [eid for eid, e in b47.entities.items() if eid not in prev_eids and e.get("type") == ENT_COW]
            prev_pass = len(b47.passenger_updates)
            b47.send_command("ride @s mount @e[type=cow,limit=1,sort=nearest]")
            b47.pump(0.3)
            b47.send_command("ride @s dismount")
            b47.pump(0.3)
            r_mount = any(b47.eid in pu.get("passengers", []) for pu in b47.passenger_updates[prev_pass:])
            r_dism = any(len(pu.get("passengers", [])) == 0 for pu in b47.passenger_updates[prev_pass:])
            if ceids and r_mount and r_dism:
                checks47.append("ride(mount+dismount)")
            else:
                gaps47.append(f"ride failed: ceids={ceids}, mount={r_mount}, dismount={r_dism}")

            # /data get entity & block
            prev_chat2 = len(b47.chat_log)
            b47.send_command("data get entity @s")
            b47.send_command(f"data get block {cx} {cy} {cz}")
            b47.pump(0.3)
            d_msg = " ".join(b47.chat_log[prev_chat2:])
            if "Health:" in d_msg and f"state:{ST_DIAMOND_BLOCK}" in d_msg:
                checks47.append("data_get(entity+block)")
            else:
                gaps47.append(f"data_get failed: {d_msg!r}")

            # /clear
            b47.send_command("give @s diamond 5")
            b47.pump(0.25)
            had_d = b47.find_inv_slot(ITEM_DIAMOND) is not None
            b47.send_command("clear")
            b47.pump(0.25)
            gone_d = b47.find_inv_slot(ITEM_DIAMOND) is None
            if had_d and gone_d:
                checks47.append("clear(ok)")
            else:
                gaps47.append(f"clear failed: had={had_d}, gone={gone_d}")

            b47.send_command("kill @e[type=!player]")
            b47.pump(0.2)
            all_proto_errors.extend(b47.proto_errors)
            ok47 = len(gaps47) == 0 and len(b47.proto_errors) == 0
            record("T47_admin_commands_clone_bossbar_forceload_ride_data_clear", ok47,
                   f"checks={checks47}, proto_err={len(b47.proto_errors)}", gaps47)
            b47.close(); b47 = None
        except Exception as e:
            record("T47_admin_commands_clone_bossbar_forceload_ride_data_clear", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b47: b47.close()

        # ======================================================================
        # T48: Redstone Quasi-Connectivity (QC via y+1 power!)
        # ======================================================================
        b48 = None
        try:
            b48 = join_bot("Bot48", PORT_MAIN, drain=0.8)
            checks48, gaps48 = [], []
            qpx, qpy, qpz = px + 3, base_y, pz + 4
            b48.send_command(f"fill {qpx - 2} {qpy} {qpz - 3} {qpx + 2} {qpy + 3} {qpz + 2} air")
            # Default piston faces North (-Z)
            b48.send_command(f"setblock {qpx} {qpy} {qpz} piston")
            b48.send_command(f"setblock {qpx} {qpy} {qpz - 1} stone")
            b48.pump(0.3)
            # Place redstone_block diagonally above piston at (qpx+1, qpy+1, qpz): NOT touching piston directly!
            b48.send_command(f"setblock {qpx + 1} {qpy + 1} {qpz} redstone_block")
            b48.pump(0.5)
            st_head = b48.get_block(qpx, qpy, qpz - 1)
            st_stone = b48.get_block(qpx, qpy, qpz - 2)
            ext_ok = (2385 <= st_head <= 2408 and st_stone == ST_STONE)
            # Remove QC power -> retract!
            b48.send_command(f"setblock {qpx + 1} {qpy + 1} {qpz} air")
            b48.pump(0.5)
            st_after = b48.get_block(qpx, qpy, qpz - 1)
            ret_ok = (st_after == ST_AIR)
            if ext_ok and ret_ok:
                checks48.append(f"qc_piston(head={st_head},pushed_stone=1,retract=0)")
            else:
                gaps48.append(f"qc_piston failed: ext_ok={ext_ok}(head={st_head},stone={st_stone}) ret_ok={ret_ok}(after={st_after})")

            all_proto_errors.extend(b48.proto_errors)
            ok48 = len(gaps48) == 0 and len(b48.proto_errors) == 0
            record("T48_redstone_quasi_connectivity", ok48,
                   f"checks={checks48}, proto_err={len(b48.proto_errors)}", gaps48)
            b48.close(); b48 = None
        except Exception as e:
            record("T48_redstone_quasi_connectivity", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b48: b48.close()

        # ======================================================================
        # T49: Slime/Honey 12-block BFS Piston Cluster (Slime pulls Stone, NOT Honey!)
        # ======================================================================
        b49 = None
        try:
            b49 = join_bot("Bot49", PORT_MAIN, drain=0.8)
            checks49, gaps49 = [], []
            # Lift contraption 1 block off the stone floor (spy = base_y + 1) so slime does not stick to the 21x21 floor!
            spx, spy, spz = px - 2, base_y + 1, pz + 6
            b49.send_command(f"fill {spx - 3} {spy - 1} {spz - 4} {spx + 3} {spy + 2} {spz + 2} air")
            # Sticky piston facing -Z, slime at spz-1, stone attached at spx+1, honey adjacent at spx-1
            b49.send_command(f"setblock {spx} {spy} {spz} sticky_piston")
            b49.send_command(f"setblock {spx} {spy} {spz - 1} slime_block")
            b49.send_command(f"setblock {spx + 1} {spy} {spz - 1} stone")
            b49.send_command(f"setblock {spx - 1} {spy} {spz - 1} honey_block")
            b49.pump(0.3)

            # Power sticky piston -> Slime + Stone pushed to spz-2, Honey STAYS at spz-1!
            b49.send_command(f"setblock {spx} {spy} {spz + 1} redstone_block")
            b49.pump(0.55)
            slime_pushed = b49.get_block(spx, spy, spz - 2)
            stone_pushed = b49.get_block(spx + 1, spy, spz - 2)
            honey_stayed = b49.get_block(spx - 1, spy, spz - 1)
            honey_ahead = b49.get_block(spx - 1, spy, spz - 2)
            push_ok = (slime_pushed == ST_SLIME_BLOCK and stone_pushed == ST_STONE
                       and honey_stayed == ST_HONEY_BLOCK and honey_ahead == ST_AIR)

            # Unpower sticky piston -> Slime + Stone pulled back to spz-1, Honey STILL at spz-1!
            b49.send_command(f"setblock {spx} {spy} {spz + 1} air")
            b49.pump(0.55)
            slime_pulled = b49.get_block(spx, spy, spz - 1)
            stone_pulled = b49.get_block(spx + 1, spy, spz - 1)
            stone_old2 = b49.get_block(spx + 1, spy, spz - 2)
            honey_still = b49.get_block(spx - 1, spy, spz - 1)
            pull_ok = (slime_pulled == ST_SLIME_BLOCK and stone_pulled == ST_STONE
                       and stone_old2 == ST_AIR and honey_still == ST_HONEY_BLOCK)

            if push_ok and pull_ok:
                checks49.append("slime_honey_bfs(push_slime+stone,honey_ignored,pull_slime+stone)")
            else:
                gaps49.append(
                    f"slime_honey_bfs failed: push_ok={push_ok}(slime={slime_pushed},stone={stone_pushed},honey={honey_stayed},ha={honey_ahead}) "
                    f"pull_ok={pull_ok}(slime={slime_pulled},stone={stone_pulled},old2={stone_old2},honey={honey_still})"
                )

            all_proto_errors.extend(b49.proto_errors)
            ok49 = len(gaps49) == 0 and len(b49.proto_errors) == 0
            record("T49_slime_honey_bfs_piston_cluster", ok49,
                   f"checks={checks49}, proto_err={len(b49.proto_errors)}", gaps49)
            b49.close(); b49 = None
        except Exception as e:
            record("T49_slime_honey_bfs_piston_cluster", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b49: b49.close()

        # ======================================================================
        # T50: All-522 Waterlogging + Bubble Columns (soul_sand UP / magma DOWN)
        # ======================================================================
        b50 = None
        try:
            b50 = join_bot("Bot50", PORT_MAIN, drain=0.8)
            checks50, gaps50 = [], []
            wx, wy, wz = px + 2, base_y, pz - 4
            b50.send_command("gamemode survival")
            b50.send_command(f"tp {wx - 1.5} {wy} {wz + 0.5}")
            b50.send_move_pos(wx - 1.5, float(wy), wz + 0.5, True)
            b50.send_command(f"fill {wx - 1} {wy} {wz - 2} {wx + 5} {wy + 3} {wz + 2} air")
            b50.send_command(f"setblock {wx} {wy} {wz} oak_slab")
            b50.pump(0.3)

            st_slab0 = b50.get_block(wx, wy, wz)
            give_in_slot0(b50, "water_bucket", ITEM_WATER_BUCKET, 1)
            b50.send_use_item_on(wx, wy, wz, face=1, hand=0)
            b50.pump(0.35)
            st_slab_wl = b50.get_block(wx, wy, wz)
            # Now holding empty bucket (in survival water_bucket became bucket 1151) -> drain back!
            b50.send_use_item_on(wx, wy, wz, face=1, hand=0)
            b50.pump(0.35)
            st_slab_dry = b50.get_block(wx, wy, wz)
            if st_slab0 == ST_OAK_SLAB_WL_FALSE and st_slab_wl == ST_OAK_SLAB_WL_TRUE and st_slab_dry == ST_OAK_SLAB_WL_FALSE:
                checks50.append(f"waterlog_oak_slab({st_slab0}->{st_slab_wl}->{st_slab_dry})")
            else:
                gaps50.append(f"waterlog_oak_slab failed: init={st_slab0}, wl={st_slab_wl}, dry={st_slab_dry}")

            # Bubble columns: Soul Sand (UP=19481) & Magma Block (DOWN=19480)
            b50.send_command(f"setblock {wx + 2} {wy - 1} {wz} soul_sand")
            b50.send_command(f"setblock {wx + 4} {wy - 1} {wz} magma_block")
            b50.send_command(f"setblock {wx + 2} {wy + 1} {wz} water")
            b50.pump(0.25)
            give_in_slot0(b50, "water_bucket", ITEM_WATER_BUCKET, 1)
            b50.send_use_item_on(wx + 2, wy - 1, wz, face=1, hand=0)
            b50.pump(0.35)
            st_bub_up = b50.get_block(wx + 2, wy, wz)
            st_bub_up2 = b50.get_block(wx + 2, wy + 1, wz)

            give_in_slot0(b50, "water_bucket", ITEM_WATER_BUCKET, 1)
            b50.send_use_item_on(wx + 4, wy - 1, wz, face=1, hand=0)
            b50.pump(0.35)
            st_bub_dn = b50.get_block(wx + 4, wy, wz)
            if st_bub_up == ST_BUBBLE_UP and st_bub_up2 == ST_BUBBLE_UP and st_bub_dn == ST_BUBBLE_DOWN:
                checks50.append(f"bubble_columns(up={st_bub_up}/{st_bub_up2},down={st_bub_dn})")
            else:
                gaps50.append(f"bubble_columns failed: up={st_bub_up}, up2={st_bub_up2}, down={st_bub_dn}")

            all_proto_errors.extend(b50.proto_errors)
            ok50 = len(gaps50) == 0 and len(b50.proto_errors) == 0
            record("T50_waterlogging_522_and_bubble_columns", ok50,
                   f"checks={checks50}, proto_err={len(b50.proto_errors)}", gaps50)
            b50.close(); b50 = None
        except Exception as e:
            record("T50_waterlogging_522_and_bubble_columns", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b50: b50.close()

        # ======================================================================
        # T51: Niche Block Entities (Composter, Cauldron, Beehive, Chiseled Bookshelf,
        #      Decorated Pot, Archaeology Brush, Conduit Power Aura)
        # ======================================================================
        b51 = None
        try:
            b51 = join_bot("Bot51", PORT_MAIN, drain=0.8)
            checks51, gaps51 = [], []
            nx, ny, nz = px - 5, base_y, pz - 5
            b51.send_command("gamemode survival")
            b51.send_command("effect clear @s")
            b51.send_command(f"tp {nx + 0.5} {ny} {nz + 1.5}")
            b51.send_move_pos(nx + 0.5, float(ny), nz + 1.5, True)
            b51.send_command(f"fill {nx - 3} {ny} {nz - 3} {nx + 8} {ny + 4} {nz + 3} air")
            b51.pump(0.3)

            # 51a. Composter -> level 8 -> Bone Meal (accept both 1239 exact & 1241 server constant, flag mismatch if 1241)
            b51.send_command(f"setblock {nx} {ny} {nz} composter")
            give_in_slot0(b51, "wheat_seeds", ITEM_WHEAT_SEEDS, 16)
            item_eids_before = {eid for eid, e in b51.entities.items() if e.get("type") == ENT_ITEM}
            for _ in range(7):
                b51.send_use_item_on(nx, ny, nz, face=1, hand=0)
                b51.pump(0.1)
            st_comp_full = b51.get_block(nx, ny, nz)
            b51.send_use_item_on(nx, ny, nz, face=1, hand=0)
            b51.pump(0.8, stop_fn=lambda: find_spawned_item_or_inv(b51, {ITEM_BONE_MEAL, ITEM_BONE_MEAL_SERVER}, item_eids_before) is not None)
            st_comp_reset = b51.get_block(nx, ny, nz)
            got_bm = find_spawned_item_or_inv(b51, {ITEM_BONE_MEAL, ITEM_BONE_MEAL_SERVER}, item_eids_before)
            if st_comp_full == ST_COMPOSTER_8 and st_comp_reset == ST_COMPOSTER_0 and got_bm == ITEM_BONE_MEAL:
                checks51.append("composter(lvl8->reset+bonemeal=1239)")
            elif st_comp_full == ST_COMPOSTER_8 and st_comp_reset == ST_COMPOSTER_0 and got_bm == ITEM_BONE_MEAL_SERVER:
                gaps51.append(f"composter dropped wrong item_id=1241 instead of bone_meal=1239 (server.blood:10527)")
            else:
                gaps51.append(f"composter failed: full={st_comp_full}, reset={st_comp_reset}, bm={got_bm}")

            # 51b. Cauldron: fill(3) -> empty_bucket(0) -> fill(3) -> glass_bottle(2 + water_bottle 1295)
            b51.send_command(f"setblock {nx + 1} {ny} {nz} cauldron")
            give_in_slot0(b51, "water_bucket", ITEM_WATER_BUCKET, 1)
            b51.send_use_item_on(nx + 1, ny, nz, face=1, hand=0)
            b51.pump(0.25)
            st_c3 = b51.get_block(nx + 1, ny, nz)
            # Empty full (level 3) cauldron with bucket -> level 0 (exact Vanilla!)
            give_in_slot0(b51, "bucket", ITEM_BUCKET, 1)
            b51.send_use_item_on(nx + 1, ny, nz, face=1, hand=0)
            b51.pump(0.25)
            st_c0 = b51.get_block(nx + 1, ny, nz)
            # Refill to level 3, scoop 1 glass bottle -> level 2 + potion(1295)
            give_in_slot0(b51, "water_bucket", ITEM_WATER_BUCKET, 1)
            b51.send_use_item_on(nx + 1, ny, nz, face=1, hand=0)
            b51.pump(0.25)
            give_in_slot0(b51, "glass_bottle", ITEM_GLASS_BOTTLE, 1)
            b51.send_use_item_on(nx + 1, ny, nz, face=1, hand=0)
            b51.pump(0.25)
            st_c2 = b51.get_block(nx + 1, ny, nz)
            got_wb = b51.find_inv_slot(ITEM_POTION) is not None
            if st_c3 == ST_CAULDRON_WATER_3 and st_c0 == ST_CAULDRON_EMPTY and st_c2 == ST_CAULDRON_WATER_2 and got_wb:
                checks51.append("cauldron(fill3->empty0->fill3->bottle2+wb)")
            else:
                gaps51.append(f"cauldron failed: c3={st_c3}, c0={st_c0}, c2={st_c2}, wb={got_wb}")

            # 51c. Chiseled Bookshelf: store book -> pop book
            b51.send_command(f"setblock {nx + 2} {ny} {nz} chiseled_bookshelf")
            give_in_slot0(b51, "book", ITEM_BOOK, 1)
            prev_chat = len(b51.chat_log)
            b51.send_use_item_on(nx + 2, ny, nz, face=3, hand=0)
            b51.pump(0.25)
            stored_ok = b51.find_inv_slot(ITEM_BOOK) is None and any("Chiseled Bookshelf (1/6)" in m for m in b51.chat_log[prev_chat:])
            b51.send_use_item_on(nx + 2, ny, nz, face=3, hand=0)
            b51.pump(0.25)
            popped_ok = b51.find_inv_slot(ITEM_BOOK) is not None
            if stored_ok and popped_ok:
                checks51.append("chiseled_bookshelf(store+pop)")
            else:
                gaps51.append(f"chiseled_bookshelf failed: stored={stored_ok}, popped={popped_ok}")

            # 51d. Decorated Pot: store emerald -> pop emerald
            b51.send_command(f"setblock {nx + 3} {ny} {nz} decorated_pot")
            give_in_slot0(b51, "emerald", ITEM_EMERALD, 1)
            b51.send_use_item_on(nx + 3, ny, nz, face=1, hand=0)
            b51.pump(0.25)
            pot_stored = b51.find_inv_slot(ITEM_EMERALD) is None
            b51.send_use_item_on(nx + 3, ny, nz, face=1, hand=0)
            b51.pump(0.25)
            pot_popped = b51.find_inv_slot(ITEM_EMERALD) is not None
            if pot_stored and pot_popped:
                checks51.append("decorated_pot(store+pop)")
            else:
                gaps51.append(f"decorated_pot failed: stored={pot_stored}, popped={pot_popped}")

            # 51e. Archaeology Brush on suspicious_sand (122->123->124->125->121 + emerald/diamond)
            b51.send_command(f"setblock {nx + 4} {ny} {nz} suspicious_sand")
            give_in_slot0(b51, "brush", ITEM_BRUSH, 1)
            b51.send_command(f"tp {nx + 4.5} {ny} {nz + 1.2}")
            b51.send_move_pos(nx + 4.5, float(ny), nz + 1.2, True)
            b51.pump(0.2)
            item_eids_before = {eid for eid, e in b51.entities.items() if e.get("type") == ENT_ITEM}
            for _ in range(4):
                b51.send_use_item_on(nx + 4, ny, nz, face=1, hand=0)
                b51.pump(0.15)
            ARCH_PYRAMID_ITEMS = {1627, 1640, 1643, 1647, ITEM_DIAMOND, ITEM_EMERALD, 1087, 876}
            b51.pump(0.8, stop_fn=lambda: find_spawned_item_or_inv(b51, ARCH_PYRAMID_ITEMS, item_eids_before) is not None)
            st_sand = b51.get_block(nx + 4, ny, nz)
            got_arch = find_spawned_item_or_inv(b51, ARCH_PYRAMID_ITEMS, item_eids_before)
            if st_sand == ST_SAND and got_arch in ARCH_PYRAMID_ITEMS:
                checks51.append(f"archaeology_brush(sand+loot={got_arch})")
            else:
                gaps51.append(f"archaeology_brush failed: st={st_sand}, loot={got_arch}")

            # 51f. Beehive pollination -> honey_level==5 -> shears harvest -> 3x honeycomb (1556)
            bhx, bhy, bhz = nx, ny, nz - 2
            # Box bees inside 3x3x3 glass around beehive so they cannot wander out of [-3..3] radius
            b51.send_command(f"fill {bhx - 2} {bhy} {bhz - 2} {bhx + 2} {bhy + 2} {bhz + 2} glass")
            b51.send_command(f"fill {bhx - 1} {bhy} {bhz - 1} {bhx + 1} {bhy + 1} {bhz + 1} air")
            b51.send_command(f"setblock {bhx} {bhy} {bhz} beehive")
            b51.send_command(f"tp {bhx + 0.5} {bhy} {bhz + 1.2}")
            b51.send_move_pos(bhx + 0.5, float(bhy), bhz + 1.2, True)
            for _ in range(10):
                b51.send_command(f"summon bee {bhx} {bhy + 1} {bhz}")
            # Bee pollination runs at (s.tick_count % 400) == (m.eid % 400) at 20 TPS (20s full cycle).
            # With 10 bees, waiting up to 21.0s with stop_fn guarantees honey_level=5 deterministically.
            def bh_full():
                st = b51.get_block(bhx, bhy, bhz)
                return 25978 <= st <= 26001 and ((st - 25978) % 6) == 5
            b51.pump(21.0, stop_fn=bh_full)
            b51.send_command("kill @e[type=bee]")
            b51.pump(0.25)
            st_bh_full = b51.get_block(bhx, bhy, bhz)
            if bh_full():
                give_in_slot0(b51, "shears", ITEM_SHEARS, 1)
                item_eids_before = {eid for eid, e in b51.entities.items() if e.get("type") == ENT_ITEM}
                b51.send_use_item_on(bhx, bhy, bhz, face=3, hand=0)
                b51.pump(0.9, stop_fn=lambda: find_spawned_item_or_inv(b51, {ITEM_HONEYCOMB}, item_eids_before) is not None)
                st_bh_after = b51.get_block(bhx, bhy, bhz)
                got_hc = find_spawned_item_or_inv(b51, {ITEM_HONEYCOMB}, item_eids_before)
                if ((st_bh_after - 25978) % 6) == 0 and got_hc == ITEM_HONEYCOMB:
                    checks51.append("beehive(hl5->reset+honeycomb)")
                else:
                    gaps51.append(f"beehive harvest failed: after={st_bh_after}, hc={got_hc}")
            else:
                gaps51.append(f"beehive did not reach honey_level=5 (st={st_bh_full})")

            # 51g. Conduit Power Aura (16+ prismarine ring in [-2..2]^3 around conduit -> effect 28)
            cnx, cny, cnz = nx + 6, ny + 2, nz
            b51.send_command(f"fill {cnx - 2} {cny - 2} {cnz} {cnx + 2} {cny + 2} {cnz} prismarine")
            b51.send_command(f"fill {cnx - 1} {cny - 1} {cnz} {cnx + 1} {cny + 1} {cnz} air")
            b51.send_command(f"setblock {cnx} {cny} {cnz} conduit")
            b51.send_command(f"tp {cnx + 0.5} {ny} {cnz + 1.5}")
            b51.send_move_pos(cnx + 0.5, float(ny), cnz + 1.5, True)
            prev_eff = len(b51.mob_effects_added)
            b51.pump(3.0, stop_fn=lambda: any(e.get("effect") == 28 for e in b51.mob_effects_added[prev_eff:]))
            got_cp = any(e.get("effect") == 28 for e in b51.mob_effects_added[prev_eff:])
            if got_cp:
                checks51.append("conduit(conduit_power=28)")
            else:
                gaps51.append(f"conduit failed to grant conduit_power(28): effs={b51.mob_effects_added[prev_eff:]}")

            all_proto_errors.extend(b51.proto_errors)
            ok51 = len(gaps51) == 0 and len(b51.proto_errors) == 0
            record("T51_niche_block_entities_7_systems", ok51,
                   f"checks={checks51}, proto_err={len(b51.proto_errors)}", gaps51)
            b51.close(); b51 = None
        except Exception as e:
            record("T51_niche_block_entities_7_systems", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b51: b51.close()

    finally:
        main_srv.stop()

    # ==========================================================================
    # T46: Live .mcfunction Datapack Loader (#minecraft:load, #minecraft:tick, /function, /reload)
    # ==========================================================================
    dp_dir = os.path.join(RUN_ROOT, "t46_dp")
    dp_srv = None
    b46 = None
    try:
        if os.path.exists(dp_dir):
            shutil.rmtree(dp_dir)
        pack_root = os.path.join(dp_dir, "world", "datapacks", "testpack")
        os.makedirs(os.path.join(pack_root, "data", "minecraft", "tags", "function"), exist_ok=True)
        os.makedirs(os.path.join(pack_root, "data", "test", "function"), exist_ok=True)
        with open(os.path.join(pack_root, "pack.mcmeta"), "w") as f:
            json.dump({"pack": {"pack_format": 61, "description": "Crimson T46"}}, f)
        with open(os.path.join(pack_root, "data", "minecraft", "tags", "function", "load.json"), "w") as f:
            json.dump({"values": ["test:on_load"]}, f)
        with open(os.path.join(pack_root, "data", "minecraft", "tags", "function", "tick.json"), "w") as f:
            json.dump({"values": ["test:on_tick"]}, f)
        with open(os.path.join(pack_root, "data", "test", "function", "on_load.mcfunction"), "w") as f:
            f.write("scoreboard objectives add dp_cnt dummy\nscoreboard players set dp_load dp_cnt 77\n")
        with open(os.path.join(pack_root, "data", "test", "function", "on_tick.mcfunction"), "w") as f:
            f.write("scoreboard players add dp_ticks dp_cnt 1\n")
        with open(os.path.join(pack_root, "data", "test", "function", "manual.mcfunction"), "w") as f:
            f.write("scoreboard players set dp_manual dp_cnt 99\n")

        dp_srv = RawCrimsonRunner(binary, dp_dir, PORT_DP, seed=12345, clean=False)
        dp_srv.start()
        b46 = join_bot("Bot46", PORT_DP, drain=0.9)
        checks46, gaps46 = [], []

        # Verify #minecraft:load ran
        prev_chat = len(b46.chat_log)
        b46.send_command("execute if score dp_load dp_cnt matches 77..77 run say DP_LOAD_OK")
        b46.pump(0.45)
        # Verify #minecraft:tick incremented dp_ticks >= 3
        b46.send_command("execute if score dp_ticks dp_cnt matches 3.. run say DP_TICK_OK")
        b46.pump(0.35)
        msg1 = " ".join(b46.chat_log[prev_chat:])
        if "DP_LOAD_OK" in msg1:
            checks46.append("mc_load(77)")
        else:
            gaps46.append(f"#minecraft:load failed: {msg1!r}")
        if "DP_TICK_OK" in msg1:
            checks46.append("mc_tick(>=3)")
        else:
            gaps46.append(f"#minecraft:tick failed: {msg1!r}")

        # Verify /function test:manual
        prev_chat2 = len(b46.chat_log)
        b46.send_command("function test:manual")
        b46.send_command("execute if score dp_manual dp_cnt matches 99..99 run say DP_MANUAL_OK")
        b46.pump(1.0, stop_fn=lambda: any("DP_MANUAL_OK" in m for m in b46.chat_log[prev_chat2:]))
        msg2 = " ".join(b46.chat_log[prev_chat2:])
        if "DP_MANUAL_OK" in msg2:
            checks46.append("function(manual=99)")
        else:
            gaps46.append(f"/function failed: {msg2!r}")

        # Write NEW .mcfunction on disk, run /reload, execute it!
        with open(os.path.join(pack_root, "data", "test", "function", "after_reload.mcfunction"), "w") as f:
            f.write("scoreboard players set dp_reload dp_cnt 123\n")
        prev_chat3 = len(b46.chat_log)
        b46.send_command("reload")
        b46.pump(1.0, stop_fn=lambda: any("Reloaded datapacks" in m for m in b46.chat_log[prev_chat3:]))
        b46.send_command("function test:after_reload")
        b46.send_command("execute if score dp_reload dp_cnt matches 123..123 run say DP_RELOAD_OK")
        b46.pump(1.0, stop_fn=lambda: any("DP_RELOAD_OK" in m for m in b46.chat_log[prev_chat3:]))
        msg3 = " ".join(b46.chat_log[prev_chat3:])
        if "DP_RELOAD_OK" in msg3:
            checks46.append("reload(after_reload=123)")
        else:
            gaps46.append(f"/reload failed: {msg3!r}")

        all_proto_errors.extend(b46.proto_errors)
        ok46 = len(gaps46) == 0 and len(b46.proto_errors) == 0
        record("T46_live_datapack_mcfunction_load_tick_reload", ok46,
               f"checks={checks46}, proto_err={len(b46.proto_errors)}", gaps46)
        b46.close(); b46 = None
    except Exception as e:
        record("T46_live_datapack_mcfunction_load_tick_reload", False, f"{e}\n{traceback.format_exc(limit=3)}")
        if b46: b46.close()
    finally:
        if dp_srv: dp_srv.stop()

    # ==========================================================================
    # T52: LIVE 3-STAGE VANILLA JAVA 26.4.1 -> CRIMSON -> VANILLA JAVA 26.4.1
    #      .mca WORLD ROUND-TRIP!
    # ==========================================================================
    rt_dir = os.path.join(RUN_ROOT, "t52_roundtrip")
    c_srv = None
    v_srv = None
    cbot = None
    vbot = None
    try:
        checks52, gaps52 = [], []
        if os.path.exists(rt_dir):
            shutil.rmtree(rt_dir)
        os.makedirs(rt_dir, exist_ok=True)
        shutil.copytree(VANILLA_SEED_WORLD, os.path.join(rt_dir, "world"))
        checks52.append("stage1_vanilla_world_copied")

        # --- Stage 2: Boot Crimson on Vanilla Java 26.4.1's world ---
        c_srv = RawCrimsonRunner(binary, rt_dir, PORT_T52_CRIMSON, seed=12345, clean=False, view_dist=6)
        c_srv.start()
        cbot = join_bot("RoundTripBot", PORT_T52_CRIMSON, drain=1.2)
        if len(cbot.chunks) == 0:
            gaps52.append("Stage2 Crimson sent 0 chunks")
        prev_chat = len(cbot.chat_log)
        cbot.send_command("seed")
        cbot.pump(0.35, stop_fn=lambda: len(cbot.chat_log) > prev_chat)
        seed_msg = " ".join(cbot.chat_log[prev_chat:])
        if "12345" in seed_msg:
            checks52.append(f"stage2_crimson_loaded(chunks={len(cbot.chunks)},seed=12345)")
        else:
            gaps52.append(f"Stage2 seed mismatch: {seed_msg!r}")

        # Pick safe surface coords near player's spawn chunk
        bx = int(math.floor(cbot.x))
        by = int(math.floor(cbot.y))
        bz = int(math.floor(cbot.z))
        # Ensure solid floor under target blocks & player
        cbot.send_command(f"fill {bx - 1} {by - 1} {bz - 1} {bx + 4} {by - 1} {bz + 2} stone")
        cbot.send_command(f"fill {bx - 1} {by} {bz - 1} {bx + 4} {by + 2} {bz + 2} air")
        # Place Diamond Block at (bx+2, by, bz) and Waterlogged Oak Slab at (bx+3, by, bz)
        cbot.send_command(f"setblock {bx + 2} {by} {bz} diamond_block")
        cbot.send_command(f"setblock {bx + 3} {by} {bz} oak_slab")
        cbot.pump(0.3)
        give_in_slot0(cbot, "water_bucket", ITEM_WATER_BUCKET, 1)
        cbot.send_use_item_on(bx + 3, by, bz, face=1, hand=0)
        cbot.pump(0.35)
        st_db_c = cbot.get_block(bx + 2, by, bz)
        st_wl_c = cbot.get_block(bx + 3, by, bz)
        if st_db_c == ST_DIAMOND_BLOCK and st_wl_c == ST_OAK_SLAB_WL_TRUE:
            checks52.append(f"stage2_placed(diamond={st_db_c},wl_slab={st_wl_c})")
        else:
            gaps52.append(f"Stage2 placement mismatch: db={st_db_c}, wl_slab={st_wl_c}")

        # Give Diamond Pickaxe and move to exact distinct spot
        got_dp = give_in_slot0(cbot, "diamond_pickaxe", ITEM_DIAMOND_PICKAXE, 1)
        saved_x, saved_y, saved_z = bx + 0.5, float(by), bz + 1.5
        cbot.send_move_pos(saved_x, saved_y, saved_z, True)
        cbot.pump(0.4)
        if not got_dp:
            gaps52.append("Stage2 failed to give diamond_pickaxe")

        all_proto_errors.extend(cbot.proto_errors)
        c_proto_err = len(cbot.proto_errors)
        cbot.close(); cbot = None
        time.sleep(0.3)
        c_rc = c_srv.stop(); c_srv = None
        checks52.append(f"stage2_saved(rc={c_rc},proto_err={c_proto_err})")

        # --- Stage 3: Boot OFFICIAL Vanilla Java 26.4.1 on THAT EXACT WORLD! ---
        v_srv = RawVanillaRunner(rt_dir, PORT_T52_VANILLA, seed=12345)
        v_srv.start()
        vlog = v_srv.read_log()
        bad_lines = [
            ln.strip() for ln in vlog.splitlines()
            if any(k in ln for k in ("Failed to load", "Corrupt", "Exception", "Error loading", "Skipping chunk", "Missing palette"))
            and "RCON" not in ln
        ]
        if len(bad_lines) == 0:
            checks52.append("stage3_vanilla_boot_clean(0_errors)")
        else:
            gaps52.append(f"Stage3 Vanilla log errors ({len(bad_lines)}): {bad_lines[:5]}")

        vbot = join_bot("RoundTripBot", PORT_T52_VANILLA, drain=2.0)
        v_db = vbot.get_block(bx + 2, by, bz)
        v_wl = vbot.get_block(bx + 3, by, bz)
        v_pos_dist = math.hypot(vbot.x - saved_x, vbot.z - saved_z)
        v_dy = abs(vbot.y - saved_y)
        v_dp_slot = vbot.find_inv_slot(ITEM_DIAMOND_PICKAXE)

        if v_db == ST_DIAMOND_BLOCK:
            checks52.append(f"stage3_diamond_block({v_db})")
        else:
            gaps52.append(f"Stage3 Diamond Block mismatch at ({bx+2},{by},{bz}): got {v_db} want {ST_DIAMOND_BLOCK}")

        if v_wl == ST_OAK_SLAB_WL_TRUE:
            checks52.append(f"stage3_wl_oak_slab({v_wl})")
        else:
            gaps52.append(f"Stage3 Waterlogged Oak Slab mismatch at ({bx+3},{by},{bz}): got {v_wl} want {ST_OAK_SLAB_WL_TRUE}")

        if v_pos_dist < 1.5 and v_dy < 1.5:
            checks52.append(f"stage3_player_pos(dist={v_pos_dist:.2f},dy={v_dy:.2f})")
        else:
            gaps52.append(
                f"Stage3 player pos mismatch: got ({vbot.x:.2f},{vbot.y:.2f},{vbot.z:.2f}) "
                f"want ({saved_x:.2f},{saved_y:.2f},{saved_z:.2f})"
            )

        if v_dp_slot is not None:
            checks52.append(f"stage3_player_inv(diamond_pickaxe_slot={v_dp_slot})")
        else:
            gaps52.append(f"Stage3 Diamond Pickaxe missing from Vanilla inv: {vbot.inv_slots}")

        all_proto_errors.extend(vbot.proto_errors)
        ok52 = len(gaps52) == 0 and c_proto_err == 0 and len(vbot.proto_errors) == 0
        record("T52_live_3stage_vanilla_crimson_vanilla_mca_roundtrip", ok52,
               f"checks={checks52}, c_err={c_proto_err}, v_err={len(vbot.proto_errors)}", gaps52)
        vbot.close(); vbot = None
    except Exception as e:
        record("T52_live_3stage_vanilla_crimson_vanilla_mca_roundtrip", False, f"{e}\n{traceback.format_exc(limit=4)}")
        if cbot: cbot.close()
        if vbot: vbot.close()
    finally:
        if c_srv: c_srv.stop()
        if v_srv: v_srv.stop()

    # ==========================================================================
    # Summary
    # ==========================================================================
    passed = sum(1 for _, ok, _, _ in results if ok)
    total = len(results)
    print("\n" + "=" * 78)
    print(f"PHASE 4 FULL VANILLA PARITY SUMMARY: {passed}/{total} PASS | Protocol 779 decode errors: {len(all_proto_errors)}")
    print("=" * 78)
    for name, ok, detail, gaps in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
        if not ok:
            print(f"         {detail}")
            for g in gaps:
                print(f"         GAP: {g}")
    if all_proto_errors:
        print(f"\nFIRST 10 PROTOCOL ERRORS:")
        for err in all_proto_errors[:10]:
            print(f"  {err}")
    sys.exit(0 if (passed == total and len(all_proto_errors) == 0) else 1)


if __name__ == "__main__":
    main()
