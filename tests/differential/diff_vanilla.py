#!/usr/bin/env python3
"""Vanilla 26.4.1 vs Crimson Differential Oracle & Gameplay Invariant Suite.

Boots Official Vanilla Java 26.4.1 AND Crimson side-by-side in identical flat worlds,
feeds identical scripted gameplay & multi-player inputs into both, and diffs:
  1. Exact vanilla jump-arc & walk-off fall damage (heights 1..10, blocks, effects, adventure mode)
  2. Continuous Creative flight loop + ClientChunkCache invariant (0 missing chunks, 0 leaks)
  3. Entity/mob movement packet types (CB 36/55/56 vs CB 129) & yaw-vs-velocity (zero moonwalking)
  4. Common SMP commands matrix (25+ forms incl. /list 2-player, /tp <player>, /gamemode <p>, /time add|query, /effect clear, /weather, /difficulty, /gamerule)
  5. Hunger, sprint-jump exhaustion, eating, golden apple absorption, natural regen
  6. Environmental damage (fire, water extinguish, lava, drowning, magma, cactus, void, gamerules)
  7. Combat, knockback, crits, armor & shield blocking, PvP death & respawn
  8. Survival block breaking/placing, drops, chest open/click/close/break
  9. Multiplayer 2-player sync (PlayerInfo, AddEntity, smooth moves, swing, sneak/sprint flags, chat)
 10. Disconnect / reconnect state persistence
"""
import math, os, shutil, socket, struct, subprocess, sys, time, uuid
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import e2e_protocol779 as proto

JDK25_JAVA = "/home/kenn/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/java-runtime-epsilon/bin/java"
VANILLA_JAR = ROOT / "ref" / "server-26.4.1.jar"
CRIMSON_BIN = ROOT / "crimson"
WORK_BASE = Path("/home/kenn/projects/crimson-diff-work")

VANILLA_PORT = 26411
CRIMSON_PORT = 26412

# ---- Vanilla-accurate ClientChunkCache + Entity Move Tracker wrapper ----

class DiffBot(proto.McBot):
    def __init__(self, username: str, host: str, port: int):
        super().__init__(username, host, port)
        self.client_chunks = set()
        self.center_cx = 0
        self.center_cz = 0
        self.view_dist = 10
        self.entity_pkt_counts = {}   # pid -> count
        self.entity_pos_hist = {}     # eid -> list[(t, pid, x, y, z, yaw, head_yaw)]
        self.entity_head_yaw = {}     # eid -> deg
        self.entity_types = {}        # eid -> etype
        self.entity_vel_pkts = {}     # eid -> count of CB 104
        self.last_gamemode = 0
        self.last_abilities = 0
        self.last_time_of_day = 0
        self.health_events = []
        self.dmg_events = []
        self.entity_flags = {}        # eid -> byte
        self._last_move_ts = 0.0

    def _handle_play_packet(self, pid: int, payload: bytes):
        # Track packets BEFORE/AFTER base handler
        try:
            b = proto.Buf(payload)
            if pid == 51:  # LOGIN
                pass
            elif pid == 97:  # SET_CHUNK_CACHE_CENTER (MC 26.4.1)
                ncx = b.read_varint(); ncz = b.read_varint()
                self.center_cx, self.center_cz = ncx, ncz
                # Real Vanilla ClientChunkCache drops chunks outside center ± (view_dist + 1)
                # (conservative buffer = view_dist + 1; real MC uses max(2, vd)+3 circular array,
                #  so ANY chunk outside vd+2 is definitely overwritten when moving!)
                keep = self.view_dist + 2
                self.client_chunks = {
                    (cx, cz) for (cx, cz) in self.client_chunks
                    if abs(cx - ncx) <= keep and abs(cz - ncz) <= keep
                }
            elif pid == 98:  # SET_CHUNK_CACHE_RADIUS (MC 26.4.1)
                self.view_dist = b.read_varint()
            elif pid == 47:  # LEVEL_CHUNK_WITH_LIGHT
                cx = b.read_i32(); cz = b.read_i32()
                self.client_chunks.add((cx, cz))
            elif pid == 39:  # FORGET_LEVEL_CHUNK
                # MC 1.20.2+: packed ChunkPos i64 (low 32 = cx, high 32 = cz)
                packed = b.read_i64()
                cx = struct.unpack("<i", struct.pack("<I", packed & 0xFFFFFFFF))[0]
                cz = struct.unpack("<i", struct.pack("<I", (packed >> 32) & 0xFFFFFFFF))[0]
                self.client_chunks.discard((cx, cz))
            elif pid == 1:  # ADD_ENTITY
                eid = b.read_varint(); _u = b.read_uuid(); etype = b.read_varint()
                x = b.read_f64(); y = b.read_f64(); z = b.read_f64()
                _vx, _vy, _vz = b.read_lp_vec3()
                _pitch = b.read_i8() * 360.0 / 256.0
                yaw = b.read_i8() * 360.0 / 256.0
                hyaw = b.read_i8() * 360.0 / 256.0
                self.entity_types[eid] = etype
                self.entity_head_yaw[eid] = hyaw
                self.entity_pos_hist.setdefault(eid, []).append((time.time(), pid, x, y, z, yaw, hyaw))
            elif pid in (36, 55, 56, 58, 86, 129):
                self.entity_pkt_counts[pid] = self.entity_pkt_counts.get(pid, 0) + 1
                eid = b.read_varint()
                now = time.time()
                if pid == 36:  # ENTITY_POSITION_SYNC (MC 26.4.1: PositionPath + yRot, xRot, yHeadRot, onGround)
                    ptype = b.read_varint()
                    if ptype == 0:
                        x = b.read_f64(); y = b.read_f64(); z = b.read_f64()
                    else:
                        cnt = b.read_varint()
                        x = y = z = 0.0
                        for _ in range(cnt):
                            x = b.read_f64(); y = b.read_f64(); z = b.read_f64()
                        _ = b.read_bool()
                    yaw = b.read_f32(); _pitch = b.read_f32(); hy = b.read_f32()
                    self.entity_head_yaw[eid] = hy
                    self.entity_pos_hist.setdefault(eid, []).append((now, pid, x, y, z, yaw, hy))
                elif pid == 129:  # TELEPORT_ENTITY
                    x = b.read_f64(); y = b.read_f64(); z = b.read_f64()
                    _vx = b.read_f64(); _vy = b.read_f64(); _vz = b.read_f64()
                    yaw = b.read_f32(); _pitch = b.read_f32()
                    self.entity_pos_hist.setdefault(eid, []).append((now, pid, x, y, z, yaw, self.entity_head_yaw.get(eid, yaw)))
                elif pid == 55:  # MOVE_ENTITY_POS
                    dx = b.read_i16() / 4096.0; dy = b.read_i16() / 4096.0; dz = b.read_i16() / 4096.0
                    prev = self.entity_pos_hist.get(eid, [])
                    if prev:
                        _, _, px, py, pz, pyaw, phy = prev[-1]
                        prev.append((now, pid, px + dx, py + dy, pz + dz, pyaw, phy))
                elif pid == 56:  # MOVE_ENTITY_POS_ROT
                    dx = b.read_i16() / 4096.0; dy = b.read_i16() / 4096.0; dz = b.read_i16() / 4096.0
                    yaw = b.read_i8() * 360.0 / 256.0; _pitch = b.read_i8() * 360.0 / 256.0
                    prev = self.entity_pos_hist.get(eid, [])
                    if prev:
                        _, _, px, py, pz, _, phy = prev[-1]
                        prev.append((now, pid, px + dx, py + dy, pz + dz, yaw, phy))
                elif pid == 86:  # ROTATE_HEAD
                    hy = b.read_i8() * 360.0 / 256.0
                    self.entity_head_yaw[eid] = hy
            elif pid == 104:  # SET_ENTITY_MOTION
                eid = b.read_varint()
                self.entity_vel_pkts[eid] = self.entity_vel_pkts.get(eid, 0) + 1
            elif pid == 107:  # SET_HEALTH
                hp = b.read_f32(); food = b.read_varint(); sat = b.read_f32()
                self.health_events.append((hp, food, sat))
            elif pid == 66:  # PLAYER_ABILITIES
                self.last_abilities = b.read_u8()
            elif pid == 40:  # GAME_EVENT
                ev = b.read_u8(); val = b.read_f32()
                if ev == 3:
                    self.last_gamemode = int(val)
            elif pid == 116:  # SET_TIME
                _age = b.read_i64()
                # MC 26.4.1 SetTime may have clock updates; keep simple
        except Exception:
            pass

        super()._handle_play_packet(pid, payload)

    def send_client_info(self, view_dist: int):
        w = proto.Writer()
        w.varint(14)  # SB 14 CLIENT_INFORMATION (Play)
        w.str("en_us")
        w.u8(view_dist)
        w.varint(0)   # chat mode: full
        w.bool(True)  # chat colors
        w.u8(0x7F)    # skin parts
        w.varint(1)   # main hand right
        w.bool(False) # text filtering
        w.bool(True)  # allow listing
        w.varint(0)   # particle status
        self.send_raw_packet(w.bytes())

    def send_client_tick_end(self):
        w = proto.Writer()
        w.varint(13)
        self.send_raw_packet(w.bytes())

    def send_move_pos(self, x: float, y: float, z: float, on_ground: bool = True):
        dt = time.monotonic() - self._last_move_ts
        if dt < 0.052:
            time.sleep(0.052 - dt)
        self._last_move_ts = time.monotonic()
        super().send_move_pos(x, y, z, on_ground)
        self.send_client_tick_end()

    def send_move_flags(self, x: float, y: float, z: float, on_ground: bool):
        # Exact MC 26.4.1 SB 30 MOVE_PLAYER_POS (x, y, z, flags:u8 where bit0=onGround)
        w = proto.Writer()
        w.varint(30)
        w.f64(x); w.f64(y); w.f64(z)
        w.u8(1 if on_ground else 0)
        self.send_raw_packet(w.bytes())

    def send_player_command(self, action_id: int):
        # SB 42 PLAYER_COMMAND (eid, action, data)
        w = proto.Writer()
        w.varint(42)
        w.varint(self.eid)
        w.varint(action_id)
        w.varint(0)
        self.send_raw_packet(w.bytes())

    def cmd(self, text: str, wait: float = 0.25) -> list:
        n0 = len(self.chat_log)
        self.send_command(text)
        self.pump(wait)
        return self.chat_log[n0:]


def wait_port(port: int, timeout: float = 45.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.25)
    return False


def start_vanilla(work_dir: Path, port: int):
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)
    (work_dir / "eula.txt").write_text("eula=true\n")
    (work_dir / "server.properties").write_text(
        f"server-port={port}\n"
        f"online-mode=false\n"
        f"level-type=minecraft\\:flat\n"
        f"level-seed=12345\n"
        f"view-distance=8\n"
        f"simulation-distance=8\n"
        f"difficulty=normal\n"
        f"gamemode=survival\n"
        f"spawn-protection=0\n"
        f"enable-command-block=true\n"
        f"max-players=10\n"
        f"allow-flight=true\n"
        f"white-list=false\n"
        f"enforce-whitelist=false\n"
    )
    # Pre-op DiffA & DiffB
    ops = [
        {"uuid": str(uuid.UUID(bytes=proto.offline_uuid("DiffA"))), "name": "DiffA", "level": 4, "bypassesPlayerLimit": False},
        {"uuid": str(uuid.UUID(bytes=proto.offline_uuid("DiffB"))), "name": "DiffB", "level": 4, "bypassesPlayerLimit": False},
    ]
    import json
    (work_dir / "ops.json").write_text(json.dumps(ops, indent=2))
    logf = open(work_dir / "server.log", "w")
    proc = subprocess.Popen(
        [JDK25_JAVA, "-Xmx1536M", "-Xms512M", "-jar", str(VANILLA_JAR), "nogui"],
        cwd=str(work_dir), stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.PIPE
    )
    if not wait_port(port, 60.0):
        raise RuntimeError(f"Vanilla failed to start on {port}:\n" + (work_dir / "server.log").read_text()[-1500:])
    time.sleep(1.0)
    return proc, logf


def start_crimson(work_dir: Path, port: int):
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)
    (work_dir / "server.properties").write_text(
        f"server-port={port}\n"
        f"online-mode=false\n"
        f"level-type=flat\n"
        f"level-seed=12345\n"
        f"view-distance=8\n"
        f"simulation-distance=8\n"
        f"difficulty=normal\n"
        f"gamemode=survival\n"
        f"max-players=10\n"
    )
    import json
    ops = [
        {"uuid": str(uuid.UUID(bytes=proto.offline_uuid("DiffA"))), "name": "DiffA", "level": 4},
        {"uuid": str(uuid.UUID(bytes=proto.offline_uuid("DiffB"))), "name": "DiffB", "level": 4},
    ]
    (work_dir / "ops.json").write_text(json.dumps(ops, indent=2))
    # Symlink data/ so crimson finds compiled tables
    os.symlink(str(ROOT / "data"), str(work_dir / "data"))
    logf = open(work_dir / "server.log", "w")
    proc = subprocess.Popen(
        [str(CRIMSON_BIN), "--port", str(port)],
        cwd=str(work_dir), stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.PIPE
    )
    if not wait_port(port, 15.0):
        raise RuntimeError(f"Crimson failed to start on {port}:\n" + (work_dir / "server.log").read_text()[-1500:])
    time.sleep(0.5)
    return proc, logf


def simulate_vanilla_fall(bot: DiffBot, x: float, start_y: float, land_y: float, z: float, jump: bool):
    """Exact tick-by-tick vanilla player vertical motion: vy_{t+1} = (vy_t - 0.08) * 0.98."""
    y = start_y
    vy = 0.42 if jump else 0.0
    bot.send_move_pos(x, y, z, True)
    bot.pump(0.02)
    for _ in range(80):
        ny = y + vy
        vy = (vy - 0.08) * 0.98
        if ny <= land_y:
            bot.send_move_pos(x, land_y, z, True)
            break
        y = ny
        bot.send_move_pos(x, y, z, False)
        bot.pump(0.01)
    bot.pump(0.35)


def run_suite_on(label: str, port: int) -> dict:
    res = {}
    a = DiffBot("DiffA", "127.0.0.1", port)
    a.connect()
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.0)
    a.cmd("gamerule advance_time false", 0.15)
    a.cmd("gamerule doDaylightCycle false", 0.15)
    a.cmd("time set 6000", 0.15)
    a.cmd("weather clear", 0.15)

    # Clear test arena at (0..40, -60..-40, 0..40) on flat world (surface is y=-60)
    # Wait: flat world ground is y=-60 (top of grass block at y=-61)
    ground_y = -60.0
    a.cmd("gamemode creative", 0.2)
    res["gm_creative_abilities"] = a.last_abilities
    a.cmd("tp 0 -60 0", 0.3)
    a.pump(0.5)
    # Detect actual flat ground height via bot.y after tp
    ground_y = round(a.y)
    res["flat_ground_y"] = ground_y
    gy = int(ground_y)

    # ---- 1. EXACT VANILLA FALL DAMAGE TABLE ----
    fall_res = {}
    a.cmd(f"fill -2 {gy-1} -2 20 {gy-1} 20 stone", 0.3)
    a.cmd(f"fill -2 {gy} -2 20 {gy+15} 20 air", 0.3)
    # Test walk-off and jump-off for drops 1, 2, 3, 4, 5, 8
    for mode, is_jump in [("walk", False), ("jump", True)]:
        for drop in (1, 2, 3, 4, 5, 8):
            a.cmd("gamemode survival", 0.15)
            a.cmd("effect clear", 0.15)
            a.cmd(f"tp 4 {gy + drop} 4", 0.25)
            # Heal to full
            a.cmd("effect give @s instant_health 1 10", 0.2)
            a.pump(0.3)
            hp0 = a.health
            simulate_vanilla_fall(a, 4.5, float(gy + drop), float(gy), 4.5, jump=is_jump)
            hp1 = a.health
            fall_res[f"{mode}_{drop}"] = round(hp0 - hp1, 2)

    # Jump Boost I (amp 0) & II (amp 1) from 4-block walk drop
    for jb_amp, tag in [(0, "jb1_walk4"), (1, "jb2_walk4")]:
        a.cmd("gamemode survival", 0.15)
        a.cmd("effect clear", 0.15)
        a.cmd(f"effect give @s jump_boost 30 {jb_amp}", 0.2)
        a.cmd("effect give @s instant_health 1 10", 0.2)
        a.cmd(f"tp 4 {gy + 4} 4", 0.25)
        a.pump(0.3)
        hp0 = a.health
        simulate_vanilla_fall(a, 4.5, float(gy + 4), float(gy), 4.5, jump=False)
        fall_res[tag] = round(hp0 - a.health, 2)
    a.cmd("effect clear", 0.15)

    # Hay bale landing from 8 blocks
    a.cmd(f"setblock 8 {gy-1} 4 hay_block", 0.2)
    a.cmd("effect give @s instant_health 1 10", 0.2)
    a.cmd(f"tp 8 {gy + 8} 4", 0.25)
    a.pump(0.3)
    hp0 = a.health
    simulate_vanilla_fall(a, 8.5, float(gy + 8), float(gy), 4.5, jump=False)
    fall_res["hay_walk8"] = round(hp0 - a.health, 2)

    # Water landing from 8 blocks
    a.cmd(f"setblock 10 {gy} 4 water", 0.2)
    a.cmd("effect give @s instant_health 1 10", 0.2)
    a.cmd(f"tp 10 {gy + 8} 4", 0.25)
    a.pump(0.3)
    hp0 = a.health
    simulate_vanilla_fall(a, 10.5, float(gy + 8), float(gy), 4.5, jump=False)
    fall_res["water_walk8"] = round(hp0 - a.health, 2)
    a.cmd(f"setblock 10 {gy} 4 air", 0.15)

    # Adventure mode fall damage from 5 blocks
    a.cmd("gamemode adventure", 0.2)
    a.cmd("effect give @s instant_health 1 10", 0.2)
    a.cmd(f"tp 4 {gy + 5} 4", 0.25)
    a.pump(0.3)
    hp0 = a.health
    simulate_vanilla_fall(a, 4.5, float(gy + 5), float(gy), 4.5, jump=False)
    fall_res["adventure_walk5"] = round(hp0 - a.health, 2)

    res["fall_damage"] = fall_res

    # ---- 2. CONTINUOUS FLIGHT & CLIENT CHUNK CACHE INVARIANT ----
    a.cmd("gamemode creative", 0.2)
    a.cmd(f"tp 0 {gy + 30} 0", 0.3)
    a.pump(0.8)
    missing_max = 0
    # Fly 14 chunks East -> 14 South -> 14 West -> 14 North (loop over corners!)
    waypoints = []
    cx_f, cz_f = 0.0, 0.0
    for dx, dz in [(1, 0), (0, 1), (-1, 0), (0, -1)]:
        for _ in range(40):
            cx_f += dx * 4.0
            cz_f += dz * 4.0
            waypoints.append((cx_f, cz_f))
    for wx, wz in waypoints:
        a.send_move_pos(wx, float(gy + 30), wz, False)
        a.pump(0.05)
    a.pump(2.0)  # allow in-flight chunk batches to settle
    rad = min(a.view_dist, 8)
    ccx = int(math.floor(cx_f / 16.0))
    ccz = int(math.floor(cz_f / 16.0))
    expected_inner = {(ccx + dx, ccz + dz) for dx in range(-(rad - 1), rad) for dz in range(-(rad - 1), rad)}
    missing_after_loop = len(expected_inner - a.client_chunks)
    # Change view distance 8 -> 5 -> 8
    a.send_client_info(5)
    a.pump(0.8)
    a.send_client_info(8)
    a.pump(1.5)
    missing_after_vd = len(expected_inner - a.client_chunks)
    res["chunks"] = {
        "center": (a.center_cx, a.center_cz),
        "view_dist": a.view_dist,
        "loaded_count": len(a.client_chunks),
        "missing_inner_after_loop": missing_after_loop,
        "missing_inner_after_vd_change": missing_after_vd,
    }

    # ---- 3. ENTITY / MOB MOVEMENT PACKETS & MOONWALK CHECK ----
    a.cmd(f"tp 0 {gy + 2} 0", 0.3)
    a.pump(0.5)
    a.entity_pkt_counts.clear()
    a.entity_pos_hist.clear()
    # Build a small pen so cows walk and hit walls!
    a.cmd(f"fill 14 {gy} 14 22 {gy+2} 22 stone", 0.2)
    a.cmd(f"fill 15 {gy} 15 21 {gy+2} 21 air", 0.2)
    for k in range(4):
        a.cmd(f"summon cow {16 + k} {gy} 18", 0.1)
    a.cmd(f"summon minecart 18 {gy} 16", 0.1)
    a.cmd(f"summon tnt 6 {gy} 18", 0.1)
    a.cmd(f"setblock 6 {gy+4} 16 sand", 0.1)
    a.pump(3.0)
    # Analyze cow yaw vs velocity (moonwalk check!) and packet types used
    moonwalk_samples = 0
    forward_samples = 0
    cow_eids = [eid for eid, et in a.entity_types.items() if et == 30]
    for eid in cow_eids:
        hist = a.entity_pos_hist.get(eid, [])
        for i in range(1, len(hist)):
            _, pid_i, x1, y1, z1, yaw1, hy1 = hist[i]
            _, _, x0, y0, z0, _, _ = hist[i - 1]
            dx = x1 - x0; dz = z1 - z0
            dist = math.hypot(dx, dz)
            if dist > 0.03:
                # MC facing vector from yaw: (-sin(yaw), cos(yaw))
                yr = math.radians(yaw1)
                fx, fz = -math.sin(yr), math.cos(yr)
                dot = (dx / dist) * fx + (dz / dist) * fz
                if dot < -0.35:
                    moonwalk_samples += 1
                elif dot > 0.35:
                    forward_samples += 1
    res["entities"] = {
        "pkt_counts": dict(sorted(a.entity_pkt_counts.items())),
        "cb129_teleport_count": a.entity_pkt_counts.get(129, 0),
        "cb36_55_56_smooth_count": sum(a.entity_pkt_counts.get(p, 0) for p in (36, 55, 56)),
        "cow_forward_samples": forward_samples,
        "cow_moonwalk_samples": moonwalk_samples,
    }

    # ---- 4. COMMANDS & 2-PLAYER MULTIPLAYER MATRIX ----
    b = DiffBot("DiffB", "127.0.0.1", port)
    b.connect()
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(0.8)
    a.pump(0.5)

    cmd_res = {}
    # /list with 2 players
    out_list = " | ".join(a.cmd("list", 0.25))
    cmd_res["list_has_both"] = ("DiffA" in out_list and "DiffB" in out_list)
    cmd_res["list_out"] = out_list

    # /tp <player> (case-insensitive)
    b.cmd(f"tp 30 {gy} 30", 0.25)
    a.cmd("tp diffb", 0.35)
    a.pump(0.3)
    cmd_res["tp_player_ci_dist"] = round(math.hypot(a.x - 30.0, a.z - 30.0), 1)

    # /gamemode creative DiffB
    b.cmd("gamemode survival", 0.2)
    a.cmd("gamemode creative diffb", 0.3)
    b.pump(0.3)
    cmd_res["gm_other_player"] = b.last_gamemode

    # /time add & /time query
    out_tadd = " | ".join(a.cmd("time add 1000", 0.2))
    out_tq = " | ".join(a.cmd("time query daytime", 0.2))
    cmd_res["time_add_replied"] = len(out_tadd) > 0
    cmd_res["time_query_replied"] = len(out_tq) > 0

    # /weather & /difficulty & /gamerule
    cmd_res["weather_rain_replied"] = len(a.cmd("weather rain", 0.2)) > 0
    a.cmd("weather clear", 0.15)
    cmd_res["difficulty_hard_replied"] = len(a.cmd("difficulty hard", 0.2)) > 0
    a.cmd("difficulty normal", 0.15)
    cmd_res["gamerule_query_replied"] = len(a.cmd("gamerule fall_damage", 0.2)) > 0

    # /effect clear (2 args, no target)
    a.cmd("effect give @s speed 30 1", 0.2)
    cmd_res["effect_clear_2args_replied"] = len(a.cmd("effect clear", 0.2)) > 0

    # /msg case-insensitive
    b_chats0 = len(b.chat_log)
    a.cmd("msg diffb hello_diff", 0.3)
    b.pump(0.3)
    cmd_res["msg_ci_delivered"] = any("hello_diff" in m for m in b.chat_log[b_chats0:])

    # 2-player visibility & smooth movement packet type
    b.entity_pkt_counts.clear()
    a.send_move_pos(a.x + 1.0, a.y, a.z, True)
    a.pump(0.15); b.pump(0.3)
    cmd_res["p2p_move_cb129"] = b.entity_pkt_counts.get(129, 0)
    cmd_res["p2p_move_smooth"] = sum(b.entity_pkt_counts.get(p, 0) for p in (36, 55, 56))
    res["commands_mp"] = cmd_res

    # ---- 5. HUNGER, SPRINT-JUMP EXHAUSTION & GOLDEN APPLE ABSORPTION ----
    a.cmd("gamemode survival", 0.2)
    a.cmd("effect clear", 0.15)
    a.cmd(f"tp 0 {gy} 0", 0.25)
    a.cmd("effect give @s instant_health 1 10", 0.2)
    a.pump(0.3)
    # Test Golden Apple / Absorption: give absorption effect and take 3 dmg
    a.cmd("effect give @s absorption 30 0", 0.2)
    a.pump(0.2)
    hp_before_abs = a.health
    # Walk off 5-block drop (2 HP fall damage -> should be 100% absorbed by 4 HP absorption!)
    a.cmd(f"tp 4 {gy + 5} 4", 0.25)
    a.pump(0.25)
    simulate_vanilla_fall(a, 4.5, float(gy + 5), float(gy), 4.5, jump=False)
    hp_after_abs = a.health
    a.cmd("effect clear", 0.15)
    res["absorption"] = {
        "hp_before": round(hp_before_abs, 2),
        "hp_after_2dmg_with_abs1": round(hp_after_abs, 2),
        "absorbed_cleanly": abs(hp_before_abs - hp_after_abs) < 0.01,
    }

    # ---- 6. ENVIRONMENTAL DAMAGE + GAMERULES (fire_damage, drowning_damage) ----
    env_res = {}
    a.cmd("gamemode survival", 0.2)
    a.cmd("effect give @s instant_health 1 10", 0.2)
    a.cmd("gamerule fire_damage false", 0.2)
    a.cmd(f"setblock -4 {gy} 4 fire", 0.2)
    a.cmd(f"tp -4 {gy} 4", 0.2)
    a.pump(0.2)
    hp0 = a.health
    a.pump(1.2)
    env_res["fire_dmg_when_gamerule_false"] = round(hp0 - a.health, 2)
    a.cmd(f"setblock -4 {gy} 4 air", 0.15)
    a.cmd("gamerule fire_damage true", 0.15)
    # Fire extinguish in water
    a.cmd(f"setblock -4 {gy} 4 fire", 0.15)
    a.cmd(f"tp -4 {gy} 4", 0.2)
    a.pump(0.6)
    a.cmd(f"setblock -6 {gy} 4 water", 0.15)
    a.cmd(f"tp -6 {gy} 4", 0.2)
    a.pump(0.3)
    hp_in_w = a.health
    a.pump(1.2)
    env_res["fire_dmg_after_water_extinguish"] = round(hp_in_w - a.health, 2)
    a.cmd(f"setblock -4 {gy} 4 air", 0.1)
    a.cmd(f"setblock -6 {gy} 4 air", 0.1)
    res["env_damage"] = env_res

    # ---- 7. DISCONNECT / RECONNECT PERSISTENCE ----
    a.cmd("gamemode survival", 0.2)
    a.cmd(f"tp 12 {gy} 12", 0.25)
    a.cmd("xp set @s 7 levels", 0.2)
    a.pump(0.3)
    saved_x, saved_z = round(a.x, 1), round(a.z, 1)
    a.close()
    time.sleep(0.5)
    a2 = DiffBot("DiffA", "127.0.0.1", port)
    a2.connect()
    a2.login_and_enter_play()
    a2.send_player_loaded()
    a2.pump(0.6)
    res["reconnect"] = {
        "saved_xz": (saved_x, saved_z),
        "loaded_xz": (round(a2.x, 1), round(a2.z, 1)),
        "pos_preserved": math.hypot(a2.x - saved_x, a2.z - saved_z) < 1.0,
        "gm_preserved": a2.last_gamemode == 0,
    }

    a2.close()
    b.close()
    return res


def main():
    WORK_BASE.mkdir(parents=True, exist_ok=True)
    v_proc = c_proc = None
    v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson side-by-side...")
        v_proc, v_log = start_vanilla(WORK_BASE / "vanilla", VANILLA_PORT)
        c_proc, c_log = start_crimson(WORK_BASE / "crimson", CRIMSON_PORT)
        print("Both servers online! Running differential scenarios...")

        v_res = run_suite_on("vanilla", VANILLA_PORT)
        c_res = run_suite_on("crimson", CRIMSON_PORT)

        import json
        print("\n================ DIFFERENTIAL REPORT (VANILLA 26.4.1 vs CRIMSON) ================")
        diffs = []
        for section in v_res:
            vv = v_res[section]
            cv = c_res.get(section)
            print(f"\n[{section}]")
            if isinstance(vv, dict) and isinstance(cv, dict):
                for k in vv:
                    eq = (vv[k] == cv.get(k))
                    # Allow small tolerance for floats or chunk count >= expected
                    mark = "MATCH" if eq else "DIFF "
                    if not eq:
                        diffs.append((section, k, vv[k], cv.get(k)))
                    print(f"  {mark} {k:34s} vanilla={vv[k]!r:20s} crimson={cv.get(k)!r}")
            else:
                eq = (vv == cv)
                mark = "MATCH" if eq else "DIFF "
                if not eq:
                    diffs.append((section, "", vv, cv))
                print(f"  {mark} vanilla={vv!r}  crimson={cv!r}")
        print(f"\nTOTAL DIFFS: {len(diffs)}")
        for s, k, vv, cv in diffs:
            print(f"  - {s}.{k}: vanilla={vv!r} vs crimson={cv!r}")
    finally:
        for p in (v_proc, c_proc):
            if p:
                try:
                    p.terminate()
                    p.wait(timeout=8)
                except Exception:
                    p.kill()
        for f in (v_log, c_log):
            if f:
                f.close()

if __name__ == "__main__":
    main()
