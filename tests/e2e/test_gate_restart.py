#!/usr/bin/env python3
"""
Crimson Zero-Downtime Restart & Crash-Surviving Gate (--gate) E2E Test
Tests BOTH:
  1. Graceful `/crimson restart` while a live Protocol 779 client is in Play:
     - Same TCP socket stays connected!
     - Receives CB 121 (start_configuration) -> sends SB 16 (configuration_acknowledged)
     - Answers CB 4 config keep-alives while backend restarts (~2s)
     - Receives CB 3 (finish_configuration) -> sends SB 3 -> receives new CB 51 (play login)!
     - Verifies backend OS PID changed and player can run commands after reattach!
  2. Hard `kill -9` crash of the backend process while player is in Play:
     - Same TCP socket STILL stays connected!
     - Gate auto-recovers, puts client into Config re-entry, respawns backend, reattaches into Play!
     - Verifies backend OS PID changed again and player plays normally with 0 protocol errors!
"""
import asyncio, os, shutil, signal, struct, subprocess, sys, time, uuid, zlib

REPO_DIR = os.path.expanduser("~/projects/crimson")
CRIMSON_BIN = os.path.join(REPO_DIR, "build/release/crimson")
if not os.path.exists(CRIMSON_BIN):
    CRIMSON_BIN = os.path.join(REPO_DIR, "crimson")
WORK_DIR = os.path.join(REPO_DIR, "gate_e2e_world")
PROTO_VER = 779
PORT = 25625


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


def decode_nbt_text(payload):
    if not payload:
        return ""
    if payload[0] == 8 and len(payload) >= 3:
        ln = struct.unpack(">H", payload[1:3])[0]
        return payload[3:3 + ln].decode("utf-8", "replace")
    return payload.decode("utf-8", "replace")


def find_child_pid(parent_pid):
    out = subprocess.check_output(["pgrep", "-P", str(parent_pid)], text=True).strip()
    pids = [int(x) for x in out.splitlines() if x.strip()]
    return pids[0] if pids else None


async def wait_for_reattach(reader, writer, comp_thr, label, timeout=20.0):
    t0 = time.monotonic()
    state = "play"
    saw_start_config = False
    saw_finish_config = False
    saw_new_play_login = False
    chats = []
    while time.monotonic() - t0 < timeout:
        pid, pl = await asyncio.wait_for(read_pkt(reader, comp_thr), timeout=10.0)
        if state == "play":
            if pid == 46:  # keep_alive
                writer.write(pack_pkt(28, pl, comp_thr))
                await writer.drain()
            elif pid == 70:  # player_position
                tid, _ = read_varint_buf(pl, 0)
                writer.write(pack_pkt(0, varint(tid), comp_thr))
                await writer.drain()
            elif pid == 125:
                chats.append(decode_nbt_text(pl))
            elif pid == 121:  # start_configuration!
                saw_start_config = True
                writer.write(pack_pkt(16, b"", comp_thr))  # SB 16 configuration_acknowledged
                await writer.drain()
                state = "config"
            elif pid == 33:
                raise RuntimeError(f"[{label}] Unexpected Play Disconnect: {decode_nbt_text(pl)}")
        elif state == "config":
            if pid == 4:  # config keep_alive
                writer.write(pack_pkt(4, pl, comp_thr))
                await writer.drain()
            elif pid == 15:  # select_known_packs
                writer.write(pack_pkt(7, varint(0), comp_thr))
                await writer.drain()
            elif pid == 3:  # finish_configuration
                saw_finish_config = True
                writer.write(pack_pkt(3, b"", comp_thr))
                await writer.drain()
                state = "reattached_play"
            elif pid == 2:
                raise RuntimeError(f"[{label}] Unexpected Config Disconnect: {decode_nbt_text(pl)}")
        elif state == "reattached_play":
            if pid == 51:  # play login!
                saw_new_play_login = True
                break
            elif pid == 46:
                writer.write(pack_pkt(28, pl, comp_thr))
                await writer.drain()
            elif pid == 33:
                raise RuntimeError(f"[{label}] Disconnect right after reattach: {decode_nbt_text(pl)}")
    assert saw_start_config, f"[{label}] Never received CB 121 start_configuration"
    assert saw_finish_config, f"[{label}] Never received CB 3 finish_configuration"
    assert saw_new_play_login, f"[{label}] Never received new CB 51 play login"
    return chats


async def main():
    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    os.makedirs(WORK_DIR, exist_ok=True)
    os.symlink(os.path.join(REPO_DIR, "data"), os.path.join(WORK_DIR, "data"))
    props = os.path.join(WORK_DIR, "server.properties")
    with open(props, "w") as f:
        f.write(
            f"server-port={PORT}\n"
            f"view-distance=4\n"
            f"online-mode=false\n"
            f"level-name={os.path.join(WORK_DIR, 'world')}\n"
            f"level-seed=12345\n"
        )
    uid = uuid.uuid5(uuid.NAMESPACE_DNS, "OfflinePlayer:GateHero")
    with open(os.path.join(WORK_DIR, "ops.json"), "w") as f:
        f.write(f'[{{"uuid":"{uid}","name":"GateHero","level":4}}]\n')

    gate_proc = subprocess.Popen(
        [CRIMSON_BIN, "--gate"],
        cwd=WORK_DIR,
        env={**os.environ, "CRIMSON_PROPS": props, "CRIMSON_WORLD_DIR": os.path.join(WORK_DIR, "world"), "CRIMSON_PORT": str(PORT)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        # Wait for Gate + initial backend
        t0 = time.monotonic()
        while time.monotonic() - t0 < 20.0:
            if gate_proc.poll() is not None:
                raise RuntimeError(f"Gate exited early:\n{gate_proc.stdout.read()}")
            try:
                r, w = await asyncio.open_connection("127.0.0.1", PORT)
                w.close()
                break
            except Exception:
                await asyncio.sleep(0.2)
        else:
            raise RuntimeError("Gate never opened port")

        # Give backend a moment to finish booting too
        await asyncio.sleep(2.5)
        pid1 = find_child_pid(gate_proc.pid)
        assert pid1 is not None, "Gate has no backend child process!"
        print(f"[INFO] Gate PID={gate_proc.pid}, Backend #1 PID={pid1}")

        # Connect persistent Protocol 779 client
        r, w = await asyncio.open_connection("127.0.0.1", PORT)
        comp_thr = -1
        w.write(pack_pkt(0, varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", PORT) + varint(2), -1))
        w.write(pack_pkt(0, mc_str("GateHero") + uid.bytes, -1))
        await w.drain()

        # Login -> Config -> Play
        pending_comp = -1
        while True:
            pid, pl = await asyncio.wait_for(read_pkt(r, comp_thr), timeout=15.0)
            if pid == 3:
                pending_comp, _ = read_varint_buf(pl, 0)
            elif pid == 2:
                w.write(pack_pkt(3, b"", comp_thr))
                await w.drain()
                comp_thr = pending_comp
                break
        while True:
            pid, pl = await asyncio.wait_for(read_pkt(r, comp_thr), timeout=15.0)
            if pid == 4:
                w.write(pack_pkt(4, pl, comp_thr))
                await w.drain()
            elif pid == 15:
                w.write(pack_pkt(7, varint(0), comp_thr))
                await w.drain()
            elif pid == 3:
                w.write(pack_pkt(3, b"", comp_thr))
                await w.drain()
                break
        while True:
            pid, pl = await asyncio.wait_for(read_pkt(r, comp_thr), timeout=15.0)
            if pid == 51:
                break
            elif pid == 46:
                w.write(pack_pkt(28, pl, comp_thr))
                await w.drain()
        print(f"[PASS] 1. Client GateHero joined through Gate into Play (comp_thr={comp_thr})")

        # TEST A: Graceful /crimson restart!
        w.write(pack_pkt(7, mc_str("crimson restart"), comp_thr))
        await w.drain()
        await wait_for_reattach(r, w, comp_thr, "GracefulRestart")
        pid2 = find_child_pid(gate_proc.pid)
        assert pid2 is not None and pid2 != pid1, f"Expected new backend PID, got {pid2} (old {pid1})"
        print(f"[PASS] 2. Graceful /crimson restart kept TCP socket alive! Backend PID {pid1} -> {pid2}")

        # Verify commands still work on Backend #2
        w.write(pack_pkt(7, mc_str("list"), comp_thr))
        await w.drain()
        got_list = False
        t0 = time.monotonic()
        while time.monotonic() - t0 < 5.0:
            try:
                pid, pl = await asyncio.wait_for(read_pkt(r, comp_thr), timeout=0.4)
                if pid == 125 and "GateHero" in decode_nbt_text(pl):
                    got_list = True
                    break
                elif pid == 70:
                    tid, _ = read_varint_buf(pl, 0)
                    w.write(pack_pkt(0, varint(tid), comp_thr))
                    await w.drain()
            except asyncio.TimeoutError:
                pass
        assert got_list, "Player command /list did not respond after graceful restart!"
        print("[PASS] 3. Live gameplay command (/list) verified after graceful restart")

        # TEST B: Hard kill -9 crash survival!
        os.kill(pid2, signal.SIGKILL)
        await wait_for_reattach(r, w, comp_thr, "SIGKILLCrash")
        pid3 = find_child_pid(gate_proc.pid)
        assert pid3 is not None and pid3 != pid2, f"Expected new backend PID after kill -9, got {pid3}"
        print(f"[PASS] 4. Hard `kill -9` backend crash survived with ZERO client disconnect! Backend PID {pid2} -> {pid3}")

        # Verify commands still work on Backend #3
        w.write(pack_pkt(7, mc_str("list"), comp_thr))
        await w.drain()
        got_list2 = False
        t0 = time.monotonic()
        while time.monotonic() - t0 < 5.0:
            try:
                pid, pl = await asyncio.wait_for(read_pkt(r, comp_thr), timeout=0.4)
                if pid == 125 and "GateHero" in decode_nbt_text(pl):
                    got_list2 = True
                    break
                elif pid == 70:
                    tid, _ = read_varint_buf(pl, 0)
                    w.write(pack_pkt(0, varint(tid), comp_thr))
                    await w.drain()
            except asyncio.TimeoutError:
                pass
        assert got_list2, "Player command /list did not respond after SIGKILL crash recovery!"
        print("[PASS] 5. Live gameplay command (/list) verified after SIGKILL crash recovery!")

        w.close()
        print("\nALL 5/5 ZERO-DOWNTIME GATE E2E CHECKS PASSED (GRACEFUL RESTART + KILL -9 CRASH SURVIVAL)!")
    except Exception:
        try:
            gate_proc.terminate()
            print("--- GATE LOG ---\n" + gate_proc.stdout.read())
        except Exception:
            pass
        raise
    finally:
        gate_proc.send_signal(signal.SIGTERM)
        try:
            gate_proc.wait(timeout=8)
        except Exception:
            gate_proc.kill()
        if os.path.exists(WORK_DIR):
            shutil.rmtree(WORK_DIR, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
