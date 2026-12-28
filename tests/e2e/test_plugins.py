#!/usr/bin/env python3
"""
Crimson Plugin API Live Protocol 779 E2E Test Suite
Tests BOTH native (.so via dlopen C ABI) AND sandboxed WebAssembly (.wasm via pure-Blood WASM interpreter):
  1. Native .so PLAYER_JOIN welcome message
  2. Native .so PLAYER_CHAT cancel ("forbidden") and text rewrite ("ping" -> "pong (rewritten by greeter_native)")
  3. Native .so custom COMMAND (/hello) + host GIVE_ITEM (diamond id=868)
  4. Sandboxed .wasm custom COMMAND (/wasmtest)
  5. Sandboxed .wasm BLOCK_BREAK spawn guard cancel at (1, 100, -1) and allow at (8, 100, 8)
  6. /crimson plugins list
  7. Live hot-reload (/crimson plugins reload) of recompiled greeter_native.so v2.0.0 with zero disconnect!
  8. Live unload (/crimson plugins unload spawn_guard_wasm) + verify (1, 100, -1) can now be broken!
"""
import asyncio, os, shutil, signal, struct, subprocess, sys, time, uuid, zlib

REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CRIMSON_BIN = os.path.join(REPO_DIR, "build/release/crimson")
if not os.path.exists(CRIMSON_BIN):
    CRIMSON_BIN = os.path.join(REPO_DIR, "crimson")
WORK_DIR = os.path.join(REPO_DIR, "plugin_e2e_world")
PROTO_VER = 779
PORT = 25620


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


def pack_pos(x, y, z):
    return ((x & 0x3FFFFFF) << 38) | ((z & 0x3FFFFFF) << 12) | (y & 0xFFF)


def unpack_pos(val):
    x = val >> 38
    if x >= (1 << 25):
        x -= (1 << 26)
    z = (val >> 12) & 0x3FFFFFF
    if z >= (1 << 25):
        z -= (1 << 26)
    y = val & 0xFFF
    if y >= (1 << 11):
        y -= (1 << 12)
    return x, y, z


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


def decode_nbt_text(payload):
    if not payload:
        return ""
    tag = payload[0]
    if tag == 8 and len(payload) >= 3:
        ln = struct.unpack(">H", payload[1:3])[0]
        return payload[3:3 + ln].decode("utf-8", "replace")
    return payload.decode("utf-8", "replace")


class Bot:
    def __init__(self, name="PluginTester"):
        self.name = name
        self.uid = uuid.uuid5(uuid.NAMESPACE_DNS, f"OfflinePlayer:{name}")
        self.comp_thr = -1
        self.chats = []
        self.block_updates = {}
        self.items_seen = set()
        self.acked_seq = -1

    async def connect(self, port):
        self.r, self.w = await asyncio.open_connection("127.0.0.1", port)
        # Handshake next=2 (Login)
        hs = varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", port) + varint(2)
        self.w.write(pack_pkt(0, hs, -1))
        self.w.write(pack_pkt(0, mc_str(self.name) + self.uid.bytes, -1))
        await self.w.drain()

        # Login phase
        pending_comp = -1
        while True:
            pid, pl = await asyncio.wait_for(read_pkt(self.r, self.comp_thr), timeout=10.0)
            if pid == 3:  # setup_compression
                pending_comp, _ = read_varint_buf(pl, 0)
            elif pid == 2:  # login_finished
                self.w.write(pack_pkt(3, b"", self.comp_thr))  # login_acknowledged
                await self.w.drain()
                self.comp_thr = pending_comp
                break
            elif pid == 0:
                raise RuntimeError(f"Login disconnect: {pl}")

        # Config phase
        while True:
            pid, pl = await asyncio.wait_for(read_pkt(self.r, self.comp_thr), timeout=10.0)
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

        # Play phase: wait for CB 51 (login) and initial chat
        got_login = False
        t0 = time.monotonic()
        while time.monotonic() - t0 < 5.0:
            try:
                pid, pl = await asyncio.wait_for(read_pkt(self.r, self.comp_thr), timeout=0.35)
                self._handle_play(pid, pl)
                if pid == 51:
                    got_login = True
            except asyncio.TimeoutError:
                if got_login:
                    break
        assert got_login, "Never received Play Login (CB 51)"

    def _handle_play(self, pid, pl):
        if pid == 46:  # keep_alive
            self.w.write(pack_pkt(28, pl, self.comp_thr))
        elif pid == 70:  # player_position
            tid, _ = read_varint_buf(pl, 0)
            self.w.write(pack_pkt(0, varint(tid), self.comp_thr))
        elif pid == 125:  # system_chat
            msg = decode_nbt_text(pl)
            self.chats.append(msg)
        elif pid == 5:  # block_changed_ack
            self.acked_seq, _ = read_varint_buf(pl, 0)
        elif pid == 9:  # block_update
            pos_val = struct.unpack(">Q", pl[:8])[0]
            st, _ = read_varint_buf(pl, 8)
            self.block_updates[unpack_pos(pos_val)] = st
        elif pid == 19:  # container_set_content
            # scan varints for item count > 0 followed by item_id
            # Quick exact decode: container_id, state_id, slot_count
            off = 0
            cid, off = read_varint_buf(pl, off)
            sid, off = read_varint_buf(pl, off)
            scnt, off = read_varint_buf(pl, off)
            for _ in range(scnt):
                cnt, off = read_varint_buf(pl, off)
                if cnt > 0:
                    iid, off = read_varint_buf(pl, off)
                    self.items_seen.add(iid)
                    # components_to_add, components_to_remove (assuming 0, 0 for plain given items)
                    ca, off = read_varint_buf(pl, off)
                    cr, off = read_varint_buf(pl, off)
                    if ca != 0 or cr != 0:
                        break

    async def pump(self, secs=0.4):
        await self.w.drain()
        t0 = time.monotonic()
        while time.monotonic() - t0 < secs:
            try:
                pid, pl = await asyncio.wait_for(read_pkt(self.r, self.comp_thr), timeout=0.1)
                self._handle_play(pid, pl)
            except asyncio.TimeoutError:
                pass
        await self.w.drain()

    async def send_chat(self, msg):
        self.w.write(pack_pkt(9, mc_str(msg), self.comp_thr))
        await self.pump(0.35)

    async def send_cmd(self, cmd):
        self.w.write(pack_pkt(7, mc_str(cmd), self.comp_thr))
        await self.pump(0.45)

    async def dig_block(self, x, y, z, seq=1):
        pl = varint(0) + struct.pack(">Q", pack_pos(x, y, z)) + bytes([1]) + varint(seq)
        self.acked_seq = -1
        self.w.write(pack_pkt(41, pl, self.comp_thr))
        for _ in range(50):  # the server acknowledges every dig, so wait for that instead of a fixed time
            await self.pump(0.2)
            if self.acked_seq >= seq:
                break

    async def close(self):
        self.w.close()
        try:
            await self.w.wait_closed()
        except Exception:
            pass


async def main():
    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    os.makedirs(os.path.join(WORK_DIR, "plugins"), exist_ok=True); os.symlink(os.path.join(REPO_DIR, "data"), os.path.join(WORK_DIR, "data"))
    shutil.copy2(os.path.join(REPO_DIR, "plugins/samples/greeter_native.so"), os.path.join(WORK_DIR, "plugins/greeter_native.so"))
    shutil.copy2(os.path.join(REPO_DIR, "plugins/samples/guard_wasm.wasm"), os.path.join(WORK_DIR, "plugins/guard_wasm.wasm"))

    props = os.path.join(WORK_DIR, "server.properties")
    with open(props, "w") as f:
        f.write(
            f"server-port={PORT}\n"
            f"view-distance=4\n"
            f"online-mode=false\n"
            f"level-name={os.path.join(WORK_DIR, 'world')}\n"
            f"level-seed=12345\n"
        )
    # Give PluginTester OP level 4
    uid = uuid.uuid5(uuid.NAMESPACE_DNS, "OfflinePlayer:PluginTester")
    with open(os.path.join(WORK_DIR, "ops.json"), "w") as f:
        f.write(f'[{{"uuid":"{uid}","name":"PluginTester","level":4}}]\n')

    proc = subprocess.Popen(
        [CRIMSON_BIN],
        cwd=WORK_DIR,
        env={**os.environ, "CRIMSON_PROPS": props, "CRIMSON_WORLD_DIR": os.path.join(WORK_DIR, "world"), "CRIMSON_PORT": str(PORT)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        # Wait for port
        t0 = time.monotonic()
        while time.monotonic() - t0 < 15.0:
            if proc.poll() is not None:
                raise RuntimeError(f"Server exited early:\n{proc.stdout.read()}")
            try:
                r, w = await asyncio.open_connection("127.0.0.1", PORT)
                w.close()
                break
            except Exception:
                await asyncio.sleep(0.15)
        else:
            raise RuntimeError("Server never opened port")

        bot = Bot("PluginTester")
        await bot.connect(PORT)
        await bot.pump(0.4)

        # 1. Native .so PLAYER_JOIN welcome
        assert any("[Plugin] Welcome to Crimson, PluginTester!" in m for m in bot.chats), f"Missing join welcome: {bot.chats}"
        print("[PASS] 1. Native .so PLAYER_JOIN welcome received")

        # 2. Native .so PLAYER_CHAT cancel + rewrite
        bot.chats.clear()
        await bot.send_chat("this is forbidden text")
        assert any("[Plugin] Blocked forbidden word!" in m for m in bot.chats), f"Missing block msg: {bot.chats}"
        assert not any("this is forbidden text" in m for m in bot.chats), f"Forbidden chat leaked: {bot.chats}"
        bot.chats.clear()
        await bot.send_chat("ping")
        assert any("pong (rewritten by greeter_native)" in m for m in bot.chats), f"Missing chat rewrite: {bot.chats}"
        print("[PASS] 2. Native .so PLAYER_CHAT cancel + text rewrite verified")

        # 3. Native .so custom /hello command + GIVE_ITEM diamond (868)
        bot.chats.clear()
        bot.items_seen.clear()
        await bot.send_cmd("hello")
        assert any("[Plugin] Hello PluginTester from native .so plugin!" in m for m in bot.chats), f"Missing /hello msg: {bot.chats}"
        assert 868 in bot.items_seen, f"Missing diamond item (868) in inventory: {bot.items_seen}"
        print("[PASS] 3. Native .so custom /hello + diamond GIVE_ITEM verified")

        # 4. WASM .wasm custom /wasmtest command
        bot.chats.clear()
        await bot.send_cmd("wasmtest")
        assert any("[WASM Guard] Sandboxed WebAssembly plugin responding!" in m for m in bot.chats), f"Missing /wasmtest msg: {bot.chats}"
        print("[PASS] 4. Sandboxed .wasm custom /wasmtest command verified")

        # 5. WASM .wasm BLOCK_BREAK spawn guard cancel at (1, 100, -1) and allow at (8, 100, 8)
        await bot.send_cmd("gamemode creative")
        await bot.send_cmd("setblock 1 100 -1 stone")
        await bot.send_cmd("setblock 8 100 8 stone")
        await bot.send_cmd("tp PluginTester 4 100 4")
        # The first setblock may have to generate its chunk: wait for the replies instead of a fixed time
        for _ in range(60):
            if any("Teleported" in m for m in bot.chats):
                break
            await bot.pump(0.25)
        bot.chats.clear()
        bot.block_updates.clear()
        # A chunk that is being relit reads as air for a moment, and digging air fires no event: dig again until it is
        # back. A block that was really broken stays air, so it never gets the deny message and still fails here.
        for attempt in range(20):
            await bot.dig_block(1, 100, -1, seq=1 + attempt)
            if bot.chats:
                break
            print("  (chunk busy, digging again)")
            await bot.pump(0.25)
        assert any("[WASM Guard] Spawn area is protected!" in m for m in bot.chats), f"Missing WASM guard deny: {bot.chats}"
        assert bot.block_updates.get((1, 100, -1), -1) != 0, f"Protected block turned to air! {bot.block_updates}"
        bot.chats.clear()
        bot.block_updates.clear()
        await bot.dig_block(8, 100, 8, seq=2)
        assert not any("Spawn area is protected" in m for m in bot.chats), f"Unexpected guard deny outside spawn: {bot.chats}"
        assert bot.block_updates.get((8, 100, 8), -1) == 0, f"Unprotected block did not turn to air: {bot.block_updates}"
        print("[PASS] 5. Sandboxed .wasm BLOCK_BREAK spawn guard cancel + allow verified")

        # 6. /crimson plugins list
        bot.chats.clear()
        await bot.send_cmd("crimson plugins list")
        assert any("greeter_native@1.0.0[native" in m and "spawn_guard_wasm@1.0.0[wasm" in m for m in bot.chats), f"Bad plugins list: {bot.chats}"
        print("[PASS] 6. /crimson plugins list verified")

        # 7. Live hot-reload of recompiled greeter_native.so v2.0.0!
        v2_c = os.path.join(WORK_DIR, "greeter_v2.c")
        with open(os.path.join(REPO_DIR, "plugins/samples/greeter_native.c")) as f:
            csrc = f.read()
        csrc = csrc.replace('"../crimson_plugin.h"', '"crimson_plugin.h"').replace('"1.0.0"', '"2.0.0"').replace("from native .so plugin!", "from HOT-RELOADED v2 .so!")
        with open(v2_c, "w") as f:
            f.write(csrc)
        subprocess.run(
            ["cc", "-O2", "-shared", "-fPIC", f"-I{os.path.join(REPO_DIR, 'plugins')}", "-o", os.path.join(WORK_DIR, "plugins/greeter_native.so"), v2_c],
            check=True,
        )
        bot.chats.clear()
        await bot.send_cmd("crimson plugins reload")
        assert any("Reloaded 2 plugin(s)" in m and "greeter_native@2.0.0[native" in m for m in bot.chats), f"Reload failed: {bot.chats}"
        bot.chats.clear()
        await bot.send_cmd("hello")
        assert any("from HOT-RELOADED v2 .so!" in m for m in bot.chats), f"Hot-reloaded v2 did not run: {bot.chats}"
        print("[PASS] 7. Live hot-reload (/crimson plugins reload -> greeter_native@2.0.0) verified with zero disconnect!")

        # 8. Live unload of spawn_guard_wasm + verify (1, 100, -1) now breaks!
        bot.chats.clear()
        await bot.send_cmd("crimson plugins unload spawn_guard_wasm")
        assert any("Unloaded plugin 'spawn_guard_wasm'" in m for m in bot.chats), f"Unload failed: {bot.chats}"
        bot.chats.clear()
        bot.block_updates.clear()
        await bot.dig_block(1, 100, -1, seq=3)
        assert not any("Spawn area is protected" in m for m in bot.chats), f"Guard still active after unload: {bot.chats}"
        assert bot.block_updates.get((1, 100, -1), -1) == 0, f"Block did not break after unload: {bot.block_updates}"
        print("[PASS] 8. Live unload (/crimson plugins unload spawn_guard_wasm) verified!")

        await bot.close()
        print("\nALL 8/8 PLUGIN E2E CHECKS PASSED (NATIVE .SO + SANDBOXED .WASM + HOT-RELOAD)!")
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        if os.path.exists(WORK_DIR):
            shutil.rmtree(WORK_DIR, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
