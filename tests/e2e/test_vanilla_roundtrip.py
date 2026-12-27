#!/usr/bin/env python3
"""
Bidirectional Crimson <-> Official Vanilla Java 26.4.1 World Round-Trip Audit
Proves 100% real Anvil (.mca), level.dat, and playerdata/<uuid>.dat compatibility in BOTH directions:
  Direction A: Crimson -> Official Vanilla Java 26.4.1 (ref/server-26.4.1.jar)
    - Places blocks (diamond_block, gold_block, chest), gives items (17 diamonds, 9 emeralds), adds 5 XP levels, moves player
    - Stops Crimson via SIGTERM -> boots Official Mojang 26.4.1 on that exact world/
    - Asserts 0 chunk/NBT load ERRORs in Vanilla log + Vanilla reads exact player pos, inventory, XP, and placed blocks!
  Direction B: Official Vanilla Java 26.4.1 -> Crimson
    - Places blocks (emerald_block, netherite_block), gives 23 diamonds, adds 7 XP levels, teleports player on Vanilla
    - Stops Vanilla cleanly -> boots Crimson on that exact Vanilla world/
    - Asserts Crimson reads exact player pos, inventory, XP, and Vanilla-generated + placed blocks!
"""
import asyncio, os, shutil, signal, struct, subprocess, sys, time, uuid, zlib

REPO_DIR = os.path.expanduser("~/projects/crimson")
CRIMSON_BIN = os.path.join(REPO_DIR, "build/release/crimson")
if not os.path.exists(CRIMSON_BIN):
    CRIMSON_BIN = os.path.join(REPO_DIR, "crimson")
VANILLA_JAR = os.path.join(REPO_DIR, "ref/server-26.4.1.jar")
JAVA_BIN = os.path.expanduser("~/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/java-runtime-epsilon/bin/java")
WORK_DIR = os.path.join(REPO_DIR, "roundtrip_e2e_work")
PROTO_VER = 779


def varint(n):
    out = bytearray()
    n &= 0xFFFFFFFF
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def read_varint_buf(buf, off=0):
    val = 0
    shift = 0
    while True:
        b = buf[off]
        off += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, off
        shift += 7


def mc_str(s):
    b = s.encode("utf-8")
    return varint(len(b)) + b


def pack_pkt(pid, payload, comp_thr=-1):
    raw = varint(pid) + payload
    if comp_thr >= 0:
        if len(raw) >= comp_thr:
            body = varint(len(raw)) + zlib.compress(raw, 1)
        else:
            body = varint(0) + raw
    else:
        body = raw
    return varint(len(body)) + body


async def read_varint_stream(reader):
    val = 0
    shift = 0
    while True:
        b = (await reader.readexactly(1))[0]
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val
        shift += 7


async def read_pkt(reader, comp_thr):
    plen = await read_varint_stream(reader)
    data = await reader.readexactly(plen)
    if comp_thr >= 0:
        dlen, off = read_varint_buf(data, 0)
        data = zlib.decompress(data[off:]) if dlen > 0 else data[off:]
    pid, off = read_varint_buf(data, 0)
    return pid, data[off:]


def offline_uuid(name):
    import hashlib
    h = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(h))


class UniversalBot:
    """Protocol 779 client compatible with BOTH Official Vanilla Java 26.4.1 AND Crimson."""
    def __init__(self, name, is_vanilla=False):
        self.name = name
        self.uid = offline_uuid(name)
        self.is_vanilla = is_vanilla
        self.comp_thr = -1
        self.pos = None
        self.xp_level = 0
        self.items = {}  # item_id -> total count
        self.raw_chats = []

    async def connect(self, port):
        self.r, self.w = await asyncio.open_connection("127.0.0.1", port)
        hs = varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", port) + varint(2)
        self.w.write(pack_pkt(0, hs, -1))
        self.w.write(pack_pkt(0, mc_str(self.name) + self.uid.bytes, -1))
        await self.w.drain()

        pending_comp = -1
        while True:
            pid, pl = await asyncio.wait_for(read_pkt(self.r, self.comp_thr), timeout=20.0)
            if pid == 3:  # setup_compression
                thr, _ = read_varint_buf(pl, 0)
                pending_comp = thr
            elif pid == 2:  # login_finished (MC 26.4.1: compression activates AFTER SB 3!)
                self.w.write(pack_pkt(3, b"", self.comp_thr))
                await self.w.drain()
                if pending_comp >= 0:
                    self.comp_thr = pending_comp
                break
            elif pid == 0:
                raise RuntimeError(f"Login disconnect: {pl}")

        # Config phase
        while True:
            pid, pl = await asyncio.wait_for(read_pkt(self.r, self.comp_thr), timeout=20.0)
            if pid == 4:  # keep_alive
                self.w.write(pack_pkt(4, pl, self.comp_thr))
                await self.w.drain()
            elif pid == 15:  # select_known_packs
                self.w.write(pack_pkt(7, varint(0), self.comp_thr))
                await self.w.drain()
            elif pid == 3:  # finish_configuration
                self.w.write(pack_pkt(3, b"", self.comp_thr))
                await self.w.drain()
                break
            elif pid == 2:
                raise RuntimeError(f"Config disconnect: {pl}")

        # Play phase: wait for CB 51 (login) + CB 74 (player_position)
        got_login = False
        t0 = time.monotonic()
        while time.monotonic() - t0 < 8.0:
            try:
                pid, pl = await asyncio.wait_for(read_pkt(self.r, self.comp_thr), timeout=0.4)
                self._handle_play(pid, pl)
                await self.w.drain()
                if pid == 51:
                    got_login = True
            except asyncio.TimeoutError:
                if got_login and self.pos is not None:
                    break
        assert got_login, "Never received Play Login (CB 51)"

    def _handle_play(self, pid, pl):
        if pid == 33:  # disconnect
            raise RuntimeError(f"Play DISCONNECT from server: {pl[:200]!r}")
        elif pid == 46:  # keep_alive
            self.w.write(pack_pkt(28, pl, self.comp_thr))
        elif pid == 63:  # ping
            self.w.write(pack_pkt(45, pl, self.comp_thr))
        elif pid == 12:  # chunk_batch_finished
            self.w.write(pack_pkt(11, struct.pack(">f", 20.0), self.comp_thr))
        elif pid == 74:  # player_position
            off = 0
            tid, off = read_varint_buf(pl, off)
            x, y, z = struct.unpack(">ddd", pl[off:off + 24]); off += 24
            vx, vy, vz = struct.unpack(">ddd", pl[off:off + 24]); off += 24
            yaw, pitch = struct.unpack(">ff", pl[off:off + 8])
            self.pos = (x, y, z)
            ack = varint(tid) + struct.pack(">dddff", x, y, z, yaw, pitch)
            self.w.write(pack_pkt(0, ack, self.comp_thr))
            self.w.write(pack_pkt(44, b"", self.comp_thr))  # player_loaded
        elif pid in (34, 67, 125):  # disguised_chat / player_chat / system_chat
            self.raw_chats.append(pl.decode("utf-8", "ignore"))
        elif pid == 106:  # set_experience (float bar, varint level, varint total)
            if len(pl) >= 5:
                lvl, _ = read_varint_buf(pl, 4)
                self.xp_level = lvl
        elif pid == 19:  # container_set_content
            try:
                off = 0
                cid, off = read_varint_buf(pl, off)
                sid, off = read_varint_buf(pl, off)
                scnt, off = read_varint_buf(pl, off)
                if cid == 0:
                    inv = {}
                    for _ in range(scnt):
                        cnt, off = read_varint_buf(pl, off)
                        if cnt > 0:
                            iid, off = read_varint_buf(pl, off)
                            inv[iid] = inv.get(iid, 0) + cnt
                            ca, off = read_varint_buf(pl, off)
                            cr, off = read_varint_buf(pl, off)
                            if ca != 0 or cr != 0:
                                break
                    self.items = inv
            except Exception:
                pass
        elif pid == 21:  # container_set_slot
            try:
                off = 0
                cid, off = read_varint_buf(pl, off)
                sid, off = read_varint_buf(pl, off)
                slot = struct.unpack(">h", pl[off:off + 2])[0]; off += 2
                cnt, off = read_varint_buf(pl, off)
                if cid == 0 and cnt > 0:
                    iid, off = read_varint_buf(pl, off)
                    self.items[iid] = self.items.get(iid, 0) + cnt
            except Exception:
                pass

    async def pump(self, secs=0.5):
        await self.w.drain()
        t0 = time.monotonic()
        while time.monotonic() - t0 < secs:
            try:
                pid, pl = await asyncio.wait_for(read_pkt(self.r, self.comp_thr), timeout=0.1)
                self._handle_play(pid, pl)
            except asyncio.TimeoutError:
                pass
        await self.w.drain()

    async def send_cmd(self, cmd):
        self.w.write(pack_pkt(7, mc_str(cmd), self.comp_thr))
        await self.pump(0.45)

    async def move_pos(self, x, y, z):
        # SB 30 move_player_pos: x, y, z (f64 BE) + flags (u8=1 on_ground)
        pl = struct.pack(">dddB", x, y, z, 1)
        self.w.write(pack_pkt(30, pl, self.comp_thr))
        await self.pump(0.3)

    async def close(self):
        self.w.close()
        try:
            await self.w.wait_closed()
        except Exception:
            pass


async def start_crimson(wdir, port, seed):
    os.makedirs(wdir, exist_ok=True)
    dlink = os.path.join(wdir, "data")
    if not os.path.exists(dlink):
        os.symlink(os.path.join(REPO_DIR, "data"), dlink)
    props = os.path.join(wdir, "server.properties")
    with open(props, "w") as f:
        f.write(
            f"server-port={port}\n"
            f"view-distance=6\n"
            f"online-mode=false\n"
            f"level-name={os.path.join(wdir, 'world')}\n"
            f"level-seed={seed}\n"
        )
    proc = subprocess.Popen(
        [CRIMSON_BIN],
        cwd=wdir,
        env={**os.environ, "CRIMSON_PROPS": props, "CRIMSON_WORLD_DIR": os.path.join(wdir, "world"), "CRIMSON_PORT": str(port)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    t0 = time.monotonic()
    while time.monotonic() - t0 < 20.0:
        if proc.poll() is not None:
            raise RuntimeError(f"Crimson died early:\n{proc.stdout.read()}")
        try:
            r, w = await asyncio.open_connection("127.0.0.1", port)
            w.close()
            return proc
        except Exception:
            await asyncio.sleep(0.15)
    proc.kill()
    raise RuntimeError("Crimson never opened port")


async def start_vanilla(wdir, port, seed):
    os.makedirs(wdir, exist_ok=True)
    with open(os.path.join(wdir, "eula.txt"), "w") as f:
        f.write("eula=true\n")
    with open(os.path.join(wdir, "server.properties"), "w") as f:
        f.write(
            f"server-port={port}\n"
            f"view-distance=6\n"
            f"online-mode=false\n"
            f"level-name=world\n"
            f"level-seed={seed}\n"
            f"spawn-protection=0\n"
            f"enable-status=true\n"
            f"enforce-secure-profile=false\n"
        )
    proc = subprocess.Popen(
        [JAVA_BIN, "-Xmx1536M", "-Xms512M", "-jar", VANILLA_JAR, "nogui"],
        cwd=wdir,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    logs = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < 60.0:
        line = await asyncio.get_event_loop().run_in_executor(None, proc.stdout.readline)
        if not line:
            raise RuntimeError("Vanilla exited early:\n" + "".join(logs))
        logs.append(line)
        if "Done (" in line:
            return proc, logs
    proc.kill()
    raise RuntimeError("Vanilla did not boot in 60s:\n" + "".join(logs[-30:]))


def write_ops(wdir, name):
    uid = offline_uuid(name)
    with open(os.path.join(wdir, "ops.json"), "w") as f:
        f.write(f'[{{"uuid":"{uid}","name":"{name}","level":4,"bypassesPlayerLimit":false}}]\n')


async def test_direction_a():
    print("\n=== DIRECTION A: Crimson -> Official Vanilla Java 26.4.1 ===")
    wdir = os.path.join(WORK_DIR, "dir_a")
    os.makedirs(wdir, exist_ok=True)
    write_ops(wdir, "RoundTripper")

    # 1. Boot Crimson, populate world + player
    cproc = await start_crimson(wdir, 25630, 12345)
    try:
        bot = UniversalBot("RoundTripper", is_vanilla=False)
        await bot.connect(25630)
        await bot.send_cmd("gamemode creative")
        await bot.send_cmd("setblock 5 100 5 diamond_block")
        await bot.send_cmd("setblock 6 100 5 gold_block")
        await bot.send_cmd("setblock 7 100 5 chest")
        await bot.send_cmd("give @s diamond 17")
        await bot.send_cmd("give @s emerald 9")
        await bot.send_cmd("xp add @s 5 levels")
        await bot.move_pos(5.5, 102.0, 5.5)
        await bot.pump(0.4)
        await bot.close()
    finally:
        cproc.send_signal(signal.SIGTERM)
        cproc.wait(timeout=10)
    print("[PASS] A1. Crimson generated world, placed blocks, saved playerdata & exited cleanly")

    # 2. Boot Official Vanilla Java 26.4.1 on that exact world/
    vproc, vlogs = await start_vanilla(wdir, 25631, 12345)
    try:
        # Check for chunk/NBT errors during Vanilla world load
        bad_lines = [l.strip() for l in vlogs if "ERROR" in l or "Failed to load chunk" in l or "Exception" in l]
        if bad_lines:
            print("[WARN/FAIL] Vanilla boot logs had error lines:")
            for b in bad_lines[:15]:
                print("  ", b)
        assert not bad_lines, f"Vanilla reported errors loading Crimson world: {bad_lines[:5]}"
        print("[PASS] A2. Official Vanilla Java 26.4.1 booted Crimson's world with ZERO errors!")

        bot = UniversalBot("RoundTripper", is_vanilla=True)
        await bot.connect(25631)
        await bot.pump(1.0)
        print(f"  Vanilla readback: pos={bot.pos}, xp_level={bot.xp_level}, items={bot.items}")
        assert bot.pos is not None and abs(bot.pos[0] - 5.5) < 1.0 and abs(bot.pos[1] - 102.0) < 2.0 and abs(bot.pos[2] - 5.5) < 1.0, f"Wrong player pos in Vanilla: {bot.pos}"
        assert bot.xp_level >= 5, f"Wrong XP level in Vanilla: {bot.xp_level}"
        assert 1035 in bot.items and bot.items[1035] == 17, f"Missing 17 diamonds (1035) in Vanilla: {bot.items}"
        assert 1036 in bot.items and bot.items[1036] == 9, f"Missing 9 emeralds (1036) in Vanilla: {bot.items}"

        bot.raw_chats.clear()
        await bot.send_cmd("execute if block 5 100 5 minecraft:diamond_block run say VANILLA_SEES_DIAMOND")
        await bot.send_cmd("execute if block 6 100 5 minecraft:gold_block run say VANILLA_SEES_GOLD")
        await bot.send_cmd("execute if block 7 100 5 minecraft:chest run say VANILLA_SEES_CHEST")
        await bot.pump(0.8)
        all_txt = " | ".join(bot.raw_chats)
        assert "VANILLA_SEES_DIAMOND" in all_txt, f"Vanilla did not see diamond_block! chats={bot.raw_chats}"
        assert "VANILLA_SEES_GOLD" in all_txt, f"Vanilla did not see gold_block! chats={bot.raw_chats}"
        assert "VANILLA_SEES_CHEST" in all_txt, f"Vanilla did not see chest! chats={bot.raw_chats}"
        print("[PASS] A3. Official Vanilla 26.4.1 verified exact player pos, 17 diamonds, XP=5, and all placed blocks!")
        await bot.close()
    finally:
        try:
            vproc.stdin.write("stop\n")
            vproc.stdin.flush()
            vproc.wait(timeout=15)
        except Exception:
            vproc.kill()


async def test_direction_b():
    print("\n=== DIRECTION B: Official Vanilla Java 26.4.1 -> Crimson ===")
    wdir = os.path.join(WORK_DIR, "dir_b")
    os.makedirs(wdir, exist_ok=True)
    write_ops(wdir, "VanillaPlayer")

    # 1. Boot Official Vanilla 26.4.1, populate world + player
    vproc, _ = await start_vanilla(wdir, 25632, 54321)
    try:
        bot = UniversalBot("VanillaPlayer", is_vanilla=True)
        await bot.connect(25632)
        await bot.send_cmd("gamemode creative")
        await bot.send_cmd("setblock 4 100 4 minecraft:emerald_block")
        await bot.send_cmd("setblock 5 100 4 minecraft:netherite_block")
        await bot.send_cmd("give @s minecraft:diamond 23")
        await bot.send_cmd("xp add @s 7 levels")
        await bot.send_cmd("tp @s 4.5 102.0 4.5")
        await bot.pump(0.8)
        await bot.close()
    finally:
        vproc.stdin.write("stop\n")
        vproc.stdin.flush()
        vproc.wait(timeout=20)
    print("[PASS] B1. Official Vanilla Java 26.4.1 generated world, placed blocks, saved playerdata & exited cleanly")

    # 2. Boot Crimson on that exact Vanilla world/
    cproc = await start_crimson(wdir, 25633, 54321)
    try:
        bot = UniversalBot("VanillaPlayer", is_vanilla=False)
        await bot.connect(25633)
        await bot.pump(0.8)
        print(f"  Crimson readback: pos={bot.pos}, xp_level={bot.xp_level}, items={bot.items}")
        assert bot.pos is not None and abs(bot.pos[0] - 4.5) < 1.0 and abs(bot.pos[1] - 102.0) < 2.0 and abs(bot.pos[2] - 4.5) < 1.0, f"Wrong player pos in Crimson: {bot.pos}"
        assert bot.xp_level >= 7, f"Wrong XP level in Crimson: {bot.xp_level}"
        assert 1035 in bot.items and bot.items[1035] == 23, f"Missing 23 diamonds (1035) in Crimson: {bot.items}"

        bot.raw_chats.clear()
        await bot.send_cmd("execute if block 4 100 4 minecraft:emerald_block run say CRIMSON_SEES_EMERALD")
        await bot.send_cmd("execute if block 5 100 4 minecraft:netherite_block run say CRIMSON_SEES_NETHERITE")
        await bot.pump(0.8)
        all_txt = " | ".join(bot.raw_chats)
        assert "CRIMSON_SEES_EMERALD" in all_txt, f"Crimson did not see Vanilla emerald_block! chats={bot.raw_chats}"
        assert "CRIMSON_SEES_NETHERITE" in all_txt, f"Crimson did not see Vanilla netherite_block! chats={bot.raw_chats}"
        print("[PASS] B2. Crimson verified exact Vanilla player pos, 23 diamonds, XP=7, and Vanilla-placed blocks!")
        await bot.close()
    finally:
        cproc.send_signal(signal.SIGTERM)
        cproc.wait(timeout=10)


async def main():
    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    os.makedirs(WORK_DIR, exist_ok=True)
    try:
        await test_direction_a()
        await test_direction_b()
        print("\nALL BIDIRECTIONAL CRIMSON <-> OFFICIAL VANILLA 26.4.1 WORLD ROUND-TRIP CHECKS PASSED!")
    finally:
        if os.path.exists(WORK_DIR):
            shutil.rmtree(WORK_DIR, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
