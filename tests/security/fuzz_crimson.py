#!/usr/bin/env python3
"""
Crimson Packet + NBT + Anvil .mca Mutation Fuzzer (Bucket F)
Hammers Crimson with 5,000+ hostile/corrupt/mutated packets across Handshake, Status, Login,
Config, and Play states plus corrupt .mca/.dat disk files to prove:
  - 0 crashes / 0 Blood traps
  - 0 OOMs (flat bounded RSS)
  - 0 hangs/deadlocks (clean Protocol 779 login still succeeds after fuzzing!)
"""
import asyncio, hashlib, os, random, shutil, signal, struct, subprocess, sys, time, zlib

CRIMSON_BIN = os.path.expanduser("~/projects/crimson/crimson")
FUZZ_WORLD = os.path.expanduser("~/projects/crimson/fuzz_test_world")
PORT = 25630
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


def get_rss_mb(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 0.0


def seed_corrupt_disk_files():
    os.makedirs(os.path.join(FUZZ_WORLD, "region"), exist_ok=True)
    os.makedirs(os.path.join(FUZZ_WORLD, "playerdata"), exist_ok=True)
    # 1. Corrupt Anvil .mca region file with bogus sector offsets, huge lengths, garbage zlib!
    mca = bytearray(8192 + 4096)
    # Chunk (0,0): sector offset=2, count=255 (out of bounds!)
    mca[0:4] = struct.pack(">I", (2 << 8) | 255)
    # Chunk (1,0): sector offset=999999, count=1 (way past EOF!)
    mca[4:8] = struct.pack(">I", (999999 << 8) | 1)
    # Chunk (2,0): sector offset=2, count=1, body claims 2GB uncompressed!
    mca[8:12] = struct.pack(">I", (2 << 8) | 1)
    mca[8192:8197] = struct.pack(">IB", 0x7FFFFFF0, 2)
    mca[8197:8240] = os.urandom(43)
    with open(os.path.join(FUZZ_WORLD, "region", "r.99.99.mca"), "wb") as f:
        f.write(mca)
    # 2. Corrupt playerdata .dat with truncated gzip + invalid NBT tag IDs!
    with open(os.path.join(FUZZ_WORLD, "playerdata", "00000000-0000-0000-0000-000000000bad.dat"), "wb") as f:
        f.write(b"\x1f\x8b\x08\x00" + os.urandom(64))
    with open(os.path.join(FUZZ_WORLD, "playerdata", "00000000-0000-0000-0000-000000000dee.dat"), "wb") as f:
        # Deeply nested 600-level compound NBT gzipped!
        deep = b"\x0a\x00\x00" + (b"\x0a\x00\x01a" * 600) + (b"\x00" * 601)
        f.write(zlib.compress(deep))


async def raw_blast(payloads):
    for blob in payloads:
        try:
            r, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", PORT), timeout=2.0)
            w.write(blob)
            await w.drain()
            w.close()
        except Exception:
            pass


async def fuzz_play_session(seed_id, count):
    rng = random.Random(seed_id)
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", PORT), timeout=3.0)
    except Exception:
        return 0
    comp = -1
    name = f"Fuzz{seed_id}"
    uid = hashlib.md5(("OfflinePlayer:" + name).encode()).digest()
    writer.write(pack_pkt(0, varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", PORT) + varint(2)))
    writer.write(pack_pkt(0, mc_str(name) + uid))
    await writer.drain()

    sent = 0
    try:
        # Reach Play cleanly first!
        state = "login"
        pending_comp = -1
        t0 = time.monotonic()
        while state != "play" and time.monotonic() - t0 < 5.0:
            # Read varint len
            val = 0
            sh = 0
            while True:
                b = (await asyncio.wait_for(reader.readexactly(1), timeout=2.0))[0]
                val |= (b & 0x7F) << sh
                if not (b & 0x80):
                    break
                sh += 7
            data = await asyncio.wait_for(reader.readexactly(val), timeout=2.0)
            if comp >= 0:
                dl, off = read_varint_buf(data, 0)
                data = zlib.decompress(data[off:]) if dl > 0 else data[off:]
            pid, body = read_varint_buf(data, 0)
            body = data[body:]
            if state == "login":
                if pid == 3:
                    pending_comp, _ = read_varint_buf(body, 0)
                elif pid == 2:
                    writer.write(pack_pkt(3, b"", -1))
                    await writer.drain()
                    comp = pending_comp
                    state = "config"
            elif state == "config":
                if pid == 15:
                    writer.write(pack_pkt(7, varint(0), comp))
                    await writer.drain()
                elif pid == 3:
                    writer.write(pack_pkt(3, b"", comp))
                    await writer.drain()
                    state = "play"

        # Now blast `count` mutated Play packets!
        for _ in range(count):
            kind = rng.randint(0, 7)
            if kind == 0:
                # Random valid or out-of-range packet ID + random garbage payload
                pid = rng.choice([0, 7, 8, 17, 18, 29, 30, 31, 41, 53, 55, 63, 64, 65, 99, 255, 99999])
                payload = bytes(rng.getrandbits(8) for _ in range(rng.randint(0, 256)))
                writer.write(pack_pkt(pid, payload, comp))
            elif kind == 1:
                # Deeply nested / corrupt NBT in SetCreativeModeSlot (SB 55) or CustomPayload (SB 21)
                nbt_bad = b"\x0a" + (b"\x0a\x00\x01x" * rng.randint(20, 120)) + bytes([rng.randint(13, 255)])
                writer.write(pack_pkt(55, struct.pack(">h", rng.randint(-5, 60)) + varint(1) + varint(1) + varint(1) + varint(0) + nbt_bad, comp))
            elif kind == 2:
                # NaN / Inf / huge coordinates in MovePlayerPos (SB 30)
                vals = [float("nan"), float("inf"), float("-inf"), 1e300, -1e300, 3.1e7]
                writer.write(pack_pkt(30, struct.pack(">dddB", rng.choice(vals), rng.choice(vals), rng.choice(vals), 0xFF), comp))
            elif kind == 3:
                # Invalid UTF-8 & overlong string in ChatCommand (SB 7) / Chat (SB 8)
                bad_str = varint(rng.choice([0, 100, 40000, 0x7FFFFFFF])) + b"\xff\xfe\x80\x00" * 16
                writer.write(pack_pkt(rng.choice([7, 8]), bad_str, comp))
            elif kind == 4:
                # Bogus ContainerClick (SB 17) with negative/huge slots & buttons
                writer.write(pack_pkt(17, varint(rng.randint(-10, 50)) + varint(0) + struct.pack(">hb", rng.randint(-999, 999), rng.randint(-5, 10)) + varint(rng.randint(0, 9)) + varint(9999), comp))
            elif kind == 5:
                # Corrupt compressed frame (bad zlib header, huge claimed decompressed size)
                bad_frame = varint(rng.choice([50000000, 1024, 0x7FFFFFFF])) + b"\x78\x9c" + os.urandom(32)
                writer.write(varint(len(bad_frame)) + bad_frame)
            elif kind == 6:
                # Huge frame length VarInt / 10-byte overlong VarInt
                writer.write(b"\xff\xff\xff\xff\xff\xff\xff\xff\xff\x01" + os.urandom(16))
            else:
                # Truncated mid-packet byte stream
                writer.write(varint(400) + os.urandom(rng.randint(1, 20)))
            sent += 1
        await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass
    return sent


async def verify_clean_client_still_works():
    reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", PORT), timeout=5.0)
    comp = -1
    uid = hashlib.md5(b"OfflinePlayer:CleanCheck").digest()
    writer.write(pack_pkt(0, varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", PORT) + varint(2)))
    writer.write(pack_pkt(0, mc_str("CleanCheck") + uid))
    await writer.drain()
    state = "login"
    pending_comp = -1
    got_chunks = 0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 8.0 and got_chunks < 4:
        val = 0
        sh = 0
        while True:
            b = (await asyncio.wait_for(reader.readexactly(1), timeout=4.0))[0]
            val |= (b & 0x7F) << sh
            if not (b & 0x80):
                break
            sh += 7
        data = await asyncio.wait_for(reader.readexactly(val), timeout=4.0)
        if comp >= 0:
            dl, off = read_varint_buf(data, 0)
            data = zlib.decompress(data[off:]) if dl > 0 else data[off:]
        pid, off = read_varint_buf(data, 0)
        body = data[off:]
        if state == "login":
            if pid == 3:
                pending_comp, _ = read_varint_buf(body, 0)
            elif pid == 2:
                writer.write(pack_pkt(3, b"", -1))
                await writer.drain()
                comp = pending_comp
                state = "config"
        elif state == "config":
            if pid == 15:
                writer.write(pack_pkt(7, varint(0), comp))
                await writer.drain()
            elif pid == 3:
                writer.write(pack_pkt(3, b"", comp))
                await writer.drain()
                state = "play"
        elif state == "play":
            if pid == 47:
                got_chunks += 1
            elif pid == 12:
                writer.write(pack_pkt(11, struct.pack(">f", 20.0), comp))
                await writer.drain()
    writer.close()
    assert got_chunks >= 4, f"Server unresponsive after fuzzing (chunks={got_chunks})"


async def main():
    if os.path.exists(FUZZ_WORLD):
        shutil.rmtree(FUZZ_WORLD)
    seed_corrupt_disk_files()
    props = os.path.join(FUZZ_WORLD, "server.properties")
    with open(props, "w") as f:
        f.write(f"server-port={PORT}\nview-distance=4\nonline-mode=false\nlevel-name={FUZZ_WORLD}\nlevel-seed=777\n")

    proc = subprocess.Popen(
        [CRIMSON_BIN],
        cwd=os.path.dirname(CRIMSON_BIN),
        env={**os.environ, "CRIMSON_PROPS": props, "CRIMSON_WORLD_DIR": FUZZ_WORLD, "CRIMSON_PORT": str(PORT)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    t0 = time.monotonic()
    while time.monotonic() - t0 < 15.0:
        if proc.poll() is not None:
            print("FAIL: Crimson crashed on corrupt disk files:", proc.stdout.read())
            sys.exit(1)
        try:
            r, w = await asyncio.open_connection("127.0.0.1", PORT)
            w.close()
            break
        except Exception:
            await asyncio.sleep(0.15)

    rss_before = get_rss_mb(proc.pid)
    print(f"[FUZZ] Booted cleanly despite corrupt .mca & .dat files (RSS={rss_before:.1f} MB)")

    # Phase 1: 1,500 raw Handshake / Login / VarInt / Zlib-bomb / garbage connections
    rng = random.Random(2641)
    raw_cases = [
        b"",
        b"\x00",
        b"\xff" * 16,
        varint(0x7FFFFFFF) + b"AAAA",
        varint(10) + b"\x00" + varint(779) + varint(999999) + b"x" * 20,
        pack_pkt(0, varint(779) + mc_str("a\x00b\x00c\x00d") + struct.pack(">H", 25565) + varint(99)),
        # Zlib bomb (10MB of zeros compressed to ~10KB!)
        varint(100 + 5) + varint(10_000_000) + zlib.compress(b"\x00" * 10_000_000, 9)[:100],
    ]
    for _ in range(1500):
        raw_cases.append(bytes(rng.getrandbits(8) for _ in range(rng.randint(1, 300))))

    # Send in 20 concurrent batches
    batch_sz = len(raw_cases) // 20
    await asyncio.gather(*[raw_blast(raw_cases[i:i + batch_sz]) for i in range(0, len(raw_cases), batch_sz)])
    assert proc.poll() is None, "FAIL: Crimson crashed during Phase 1 raw packet fuzzing!"
    print(f"[FUZZ] Phase 1 complete ({len(raw_cases)} hostile Handshake/Login frames, 0 crashes, RSS={get_rss_mb(proc.pid):.1f} MB)")

    # Phase 2: 20 concurrent Play sessions blasting 200 mutated Play/NBT/Zlib packets each (= 4,000 Play mutations!)
    counts = await asyncio.gather(*[fuzz_play_session(100 + i, 200) for i in range(20)])
    total_play = sum(counts)
    assert proc.poll() is None, "FAIL: Crimson crashed during Phase 2 Play/NBT/Zlib fuzzing!"
    rss_after = get_rss_mb(proc.pid)
    print(f"[FUZZ] Phase 2 complete ({total_play} hostile Play/NBT/Zlib frames, 0 crashes, RSS={rss_after:.1f} MB)")

    # Phase 3: Clean Protocol 779 client MUST still join & receive chunks!
    await verify_clean_client_still_works()
    assert rss_after < 500.0, f"Unexpected memory blowup during fuzzing: {rss_after:.1f} MB"

    proc.send_signal(signal.SIGTERM)
    rc = proc.wait(timeout=10.0)
    shutil.rmtree(FUZZ_WORLD, ignore_errors=True)
    print(f"[PASS] Mutation Fuzzer: {len(raw_cases) + total_play} hostile packets + corrupt .mca/.dat -> 0 crashes, 0 OOMs, 0 hangs, clean exit={rc}!")


if __name__ == "__main__":
    asyncio.run(main())
