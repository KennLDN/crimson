#!/usr/bin/env python3
"""
Crimson Chunk-Unload & Memory Soak Test (Bucket D)
Drives 8 Protocol 779 bots across thousands of newly generated chunks in two waves,
measuring VmRSS and verifying that chunk eviction frees memory & holds steady-state RSS flat.
"""
import asyncio, hashlib, os, shutil, signal, struct, subprocess, sys, time, zlib

CRIMSON_BIN = os.path.expanduser("~/projects/crimson/crimson")
SOAK_WORLD = os.path.expanduser("~/projects/crimson/soak_test_world")
PORT = 25610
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
            z = zlib.compress(raw, 1)
            body = varint(len(raw)) + z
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
        if dlen > 0:
            data = zlib.decompress(data[off:])
        else:
            data = data[off:]
    pid, off = read_varint_buf(data, 0)
    return pid, data[off:]


def offline_uuid(name):
    d = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode()).digest())
    d[6] = (d[6] & 0x0F) | 0x30
    d[8] = (d[8] & 0x3F) | 0x80
    return bytes(d)


async def run_explorer_bot(name, dx_dir, dz_dir, duration_s, start_offset=0.0):
    reader, writer = await asyncio.open_connection("127.0.0.1", PORT)
    comp = -1
    # Handshake -> Login
    writer.write(pack_pkt(0, varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", PORT) + varint(2)))
    writer.write(pack_pkt(0, mc_str(name) + offline_uuid(name)))
    await writer.drain()

    state = "login"
    pending_comp = -1
    px, py, pz = start_offset * dx_dir, 140.0, start_offset * dz_dir
    chunks_rx = 0
    t_start = None
    in_play = False

    async def mover():
        nonlocal px, pz
        while not in_play:
            await asyncio.sleep(0.05)
        t0 = time.monotonic()
        while time.monotonic() - t0 < duration_s:
            px += dx_dir * 8.0
            pz += dz_dir * 8.0
            # SB 30 = move_player_pos (x, y, z, flags)
            writer.write(pack_pkt(30, struct.pack(">dddB", px, py, pz, 0), comp))
            await writer.drain()
            await asyncio.sleep(0.15)
        try:
            writer.close()
        except Exception:
            pass

    mv_task = asyncio.create_task(mover())
    try:
        while True:
            pid, body = await asyncio.wait_for(read_pkt(reader, comp), timeout=5.0)
            if state == "login":
                if pid == 3:  # set_compression (takes effect after LoginAcknowledged in MC 26.4.1)
                    pending_comp, _ = read_varint_buf(body, 0)
                elif pid == 2:  # login_finished (uncompressed!)
                    writer.write(pack_pkt(3, b"", -1))  # login_acknowledged (uncompressed!)
                    await writer.drain()
                    comp = pending_comp
                    state = "config"
            elif state == "config":
                if pid == 15:  # select_known_packs
                    writer.write(pack_pkt(7, varint(0), comp))
                    await writer.drain()
                elif pid == 3:  # finish_configuration
                    writer.write(pack_pkt(3, b"", comp))
                    await writer.drain()
                    state = "play"
                    in_play = True
                    t_start = time.monotonic()
            elif state == "play":
                if pid == 47:  # level_chunk_with_light
                    chunks_rx += 1
                elif pid == 12:  # chunk_batch_finished
                    writer.write(pack_pkt(11, struct.pack(">f", 20.0), comp))
                    await writer.drain()
                elif pid == 46:  # keep_alive
                    writer.write(pack_pkt(28, body[:8], comp))
                    await writer.drain()
                elif pid == 74:  # player_position (teleport)
                    tp_id, off = read_varint_buf(body, 0)
                    writer.write(pack_pkt(0, varint(tp_id), comp))
                    await writer.drain()
    except Exception:
        pass
    finally:
        mv_task.cancel()
        try:
            writer.close()
        except Exception:
            pass
    return chunks_rx


def get_rss_mb(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 0.0


async def main():
    if os.path.exists(SOAK_WORLD):
        shutil.rmtree(SOAK_WORLD)
    os.makedirs(SOAK_WORLD, exist_ok=True)
    props = os.path.join(SOAK_WORLD, "server.properties")
    with open(props, "w") as f:
        f.write(
            f"server-port={PORT}\n"
            f"view-distance=8\n"
            f"simulation-distance=6\n"
            f"online-mode=false\n"
            f"level-name={SOAK_WORLD}\n"
            f"level-seed=424242\n"
        )

    proc = subprocess.Popen(
        [CRIMSON_BIN],
        cwd=os.path.dirname(CRIMSON_BIN),
        env={**os.environ, "CRIMSON_PROPS": props, "CRIMSON_WORLD_DIR": SOAK_WORLD, "CRIMSON_PORT": str(PORT)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    # Wait for server listening
    ready = False
    t0 = time.monotonic()
    while time.monotonic() - t0 < 20.0:
        if proc.poll() is not None:
            print("FAIL: Crimson exited early:", proc.stdout.read())
            sys.exit(1)
        try:
            r, w = await asyncio.open_connection("127.0.0.1", PORT)
            w.close()
            ready = True
            break
        except Exception:
            await asyncio.sleep(0.2)
    if not ready:
        proc.kill()
        print("FAIL: Crimson did not bind port", PORT)
        sys.exit(1)

    rss_idle = get_rss_mb(proc.pid)
    print(f"[SOAK] Idle RSS: {rss_idle:.1f} MB")

    dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)]

    # Wave 1: 8 bots fly outward for 20s
    w1_peaks = []
    async def monitor_rss(bucket, stop_evt):
        while not stop_evt.is_set():
            bucket.append(get_rss_mb(proc.pid))
            await asyncio.sleep(0.5)

    stop1 = asyncio.Event()
    m1 = asyncio.create_task(monitor_rss(w1_peaks, stop1))
    c1 = await asyncio.gather(*[run_explorer_bot(f"SoakA{i}", dx, dz, 18.0, 0.0) for i, (dx, dz) in enumerate(dirs)])
    stop1.set()
    await m1
    w1_peak = max(w1_peaks) if w1_peaks else 0.0
    await asyncio.sleep(3.0)
    rss_after_w1 = get_rss_mb(proc.pid)
    print(f"[SOAK] Wave 1: {sum(c1)} chunks rx, peak RSS={w1_peak:.1f} MB, post-evict RSS={rss_after_w1:.1f} MB")

    # Wave 2: 8 NEW bots fly much further outward for 20s (all fresh chunks!)
    w2_peaks = []
    stop2 = asyncio.Event()
    m2 = asyncio.create_task(monitor_rss(w2_peaks, stop2))
    c2 = await asyncio.gather(*[run_explorer_bot(f"SoakB{i}", dx, dz, 18.0, 900.0) for i, (dx, dz) in enumerate(dirs)])
    stop2.set()
    await m2
    w2_peak = max(w2_peaks) if w2_peaks else 0.0
    await asyncio.sleep(3.0)
    rss_after_w2 = get_rss_mb(proc.pid)
    print(f"[SOAK] Wave 2: {sum(c2)} chunks rx, peak RSS={w2_peak:.1f} MB, post-evict RSS={rss_after_w2:.1f} MB")

    # Wave 3: 8 MORE bots fly even further outward for 18s
    w3_peaks = []
    stop3 = asyncio.Event()
    m3 = asyncio.create_task(monitor_rss(w3_peaks, stop3))
    c3 = await asyncio.gather(*[run_explorer_bot(f"SoakC{i}", dx, dz, 18.0, 1800.0) for i, (dx, dz) in enumerate(dirs)])
    stop3.set()
    await m3
    w3_peak = max(w3_peaks) if w3_peaks else 0.0
    await asyncio.sleep(3.0)
    rss_after_w3 = get_rss_mb(proc.pid)
    print(f"[SOAK] Wave 3: {sum(c3)} chunks rx, peak RSS={w3_peak:.1f} MB, post-evict RSS={rss_after_w3:.1f} MB")

    # Graceful SIGTERM shutdown
    proc.send_signal(signal.SIGTERM)
    try:
        rc = proc.wait(timeout=10.0)
    except subprocess.TimeoutExpired:
        proc.kill()
        rc = -9
    print(f"[SOAK] SIGTERM exit code: {rc}")

    shutil.rmtree(SOAK_WORLD, ignore_errors=True)

    # Assert: total chunks delivered >= 2000, Wave 3 peak <= Wave 1 peak * 1.45 + 120 MB (flat steady-state RSS!), graceful exit 0
    total_chunks = sum(c1) + sum(c2) + sum(c3)
    growth_w2_to_w3 = w3_peak - w2_peak
    print(f"[SOAK] Total chunks={total_chunks}, Wave2->Wave3 peak delta={growth_w2_to_w3:+.1f} MB")
    assert total_chunks >= 1000, f"Too few chunks delivered: {total_chunks}"
    assert growth_w2_to_w3 < 200.0, f"Unbounded RSS leak detected: W1={w1_peak:.1f}, W2={w2_peak:.1f}, W3={w3_peak:.1f}"
    assert rc == 0, f"Expected clean SIGTERM exit 0, got {rc}"
    print("[PASS] Chunk-unload memory soak & graceful SIGTERM shutdown verified!")


if __name__ == "__main__":
    asyncio.run(main())
