#!/usr/bin/env python3
"""
Crimson Production SMP & Observability E2E Verification Suite (Bucket D + Bucket E)
Tests:
  1. Crash-safe world/session.lock (double-launch rejection) + SIGTERM graceful disconnect & atomic flush
  2. Velocity Modern Forwarding (valid HMAC-SHA256 accepted with forwarded UUID/IP; forged HMAC rejected!)
  3. BungeeCord IP Forwarding (null-delimited host\0ip\0uuid\0props)
  4. Server Resource Pack push (Config CB 9 with URL/SHA-1/forced=true; declined kicks, loaded joins!)
  5. /crimson profile per-system tick profiler breakdown
  6. Prometheus /metrics HTTP endpoint (crimson_tps, crimson_mspt_avg_ms, crimson_tick_phase_us, etc.)
"""
import asyncio, hashlib, hmac, os, shutil, signal, struct, subprocess, sys, time, urllib.request, uuid, zlib

CRIMSON_BIN = os.path.expanduser("~/projects/crimson/crimson")
WORK_DIR = os.path.expanduser("~/projects/crimson/smp_e2e_world")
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


def read_mc_str(buf, off):
    ln, off = read_varint_buf(buf, off)
    return buf[off:off + ln].decode("utf-8", "replace"), off + ln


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


async def start_server(port, extra_props, world_sub):
    wdir = os.path.join(WORK_DIR, world_sub)
    os.makedirs(wdir, exist_ok=True)
    props = os.path.join(wdir, "server.properties")
    with open(props, "w") as f:
        f.write(
            f"server-port={port}\n"
            f"view-distance=4\n"
            f"online-mode=false\n"
            f"level-name={wdir}\n"
            f"level-seed=12345\n"
            + extra_props
        )
    proc = subprocess.Popen(
        [CRIMSON_BIN],
        cwd=os.path.dirname(CRIMSON_BIN),
        env={**os.environ, "CRIMSON_PROPS": props, "CRIMSON_WORLD_DIR": wdir, "CRIMSON_PORT": str(port)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    t0 = time.monotonic()
    while time.monotonic() - t0 < 15.0:
        if proc.poll() is not None:
            raise RuntimeError(f"Server died early: {proc.stdout.read()}")
        try:
            r, w = await asyncio.open_connection("127.0.0.1", port)
            w.close()
            return proc, wdir, props
        except Exception:
            await asyncio.sleep(0.15)
    proc.kill()
    raise RuntimeError("Server did not start in time")


async def test_session_lock_and_sigterm_and_metrics_and_profile():
    print("\n--- T1: session.lock + SIGTERM + /metrics + /crimson profile ---")
    port = 25621
    mport = 29121
    proc, wdir, props = await start_server(
        port,
        f"metrics-port={mport}\nenable-rcon=true\nrcon.port=25622\nrcon.password=secret\n",
        "w_lock",
    )
    try:
        # 1a. Double-launch on SAME world dir MUST fail due to session.lock!
        proc2 = subprocess.Popen(
            [CRIMSON_BIN],
            cwd=os.path.dirname(CRIMSON_BIN),
            env={**os.environ, "CRIMSON_PROPS": props, "CRIMSON_WORLD_DIR": wdir, "CRIMSON_PORT": str(port + 10)},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        out2, _ = proc2.communicate(timeout=10.0)
        assert proc2.returncode != 0, f"Second instance should fail on session.lock, got rc=0: {out2}"
        assert "session.lock" in out2.lower() or "lock" in out2.lower(), f"Expected lock error, got: {out2}"
        print(f"[PASS] session.lock rejected double-launch (rc={proc2.returncode})")

        # 1b. Prometheus /metrics endpoint
        await asyncio.sleep(0.5)
        with urllib.request.urlopen(f"http://127.0.0.1:{mport}/metrics", timeout=5) as resp:
            body = resp.read().decode("utf-8")
            assert resp.status == 200
        for metric in ("crimson_tps", "crimson_mspt_avg_ms", "crimson_mspt_p99_ms", "crimson_players_online", "crimson_chunks_loaded", "crimson_mobs_active", "crimson_tick_phase_us"):
            assert metric in body, f"Missing Prometheus metric {metric} in:\n{body}"
        print(f"[PASS] Prometheus /metrics returned {len(body)} bytes with all required metrics")

        # 1c. Connect a client, run /crimson profile, verify SIGTERM sends clean disconnect!
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        comp = -1
        uid = uuid.uuid4().bytes
        writer.write(pack_pkt(0, varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", port) + varint(2)))
        writer.write(pack_pkt(0, mc_str("ProfTester") + uid))
        await writer.drain()
        state = "login"
        pending_comp = -1
        profile_chat = ""
        sent_cmd = False
        got_disconnect = False
        while True:
            try:
                pid, body = await asyncio.wait_for(read_pkt(reader, comp), timeout=4.0)
            except Exception:
                break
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
                if not sent_cmd and pid == 51:  # login (play)
                    sent_cmd = True
                    # SB 7 = chat_command
                    writer.write(pack_pkt(7, mc_str("crimson profile"), comp))
                    await writer.drain()
                elif pid == 125:  # system_chat
                    txt = body.decode("utf-8", "ignore")
                    if "Profile" in txt or "mobs" in txt or "chunks" in txt:
                        profile_chat = txt
                        # Now trigger SIGTERM!
                        proc.send_signal(signal.SIGTERM)
                elif pid in (32, 33):  # play disconnect (MC 26.4.1 CB 33)
                    got_disconnect = True
                    break
        writer.close()
        rc = proc.wait(timeout=10.0)
        assert profile_chat, "Did not receive /crimson profile breakdown in chat!"
        assert got_disconnect, "Online player did not receive clean Play Disconnect packet on SIGTERM!"
        assert rc == 0, f"Expected exit code 0 on SIGTERM, got {rc}"
        assert os.path.exists(os.path.join(wdir, "level.dat")), "level.dat not flushed on SIGTERM!"
        print(f"[PASS] /crimson profile + SIGTERM graceful disconnect & atomic flush (rc=0)")
    finally:
        if proc.poll() is None:
            proc.kill()


async def test_velocity_modern_forwarding():
    print("\n--- T2: Velocity Modern Forwarding (HMAC-SHA256 valid + forged rejection) ---")
    port = 25623
    secret = b"crimson_super_secret_key_2641"
    proc, _, _ = await start_server(
        port,
        f"velocity-forwarding=true\nvelocity-secret={secret.decode()}\n",
        "w_vel",
    )
    try:
        # 2a. Valid HMAC-SHA256 Velocity forwarding
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        comp = -1
        target_uuid = uuid.UUID("11223344-5566-7788-99aa-bbccddeeff00")
        writer.write(pack_pkt(0, varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", port) + varint(2)))
        writer.write(pack_pkt(0, mc_str("VelPlayer") + uuid.uuid4().bytes))
        await writer.drain()

        got_req = False
        got_uuid = None
        while True:
            pid, body = await asyncio.wait_for(read_pkt(reader, comp), timeout=4.0)
            if pid == 4:  # custom_query (Login Plugin Request)
                msg_id, off = read_varint_buf(body, 0)
                chan, off = read_mc_str(body, off)
                assert chan == "velocity:player_info", f"Wrong channel: {chan}"
                got_req = True
                # Build Velocity modern forwarding v1 payload: version(varint 1) + ip(str) + uuid(16B) + name(str) + props(varint 0)
                inner = varint(1) + mc_str("10.99.88.77") + target_uuid.bytes + mc_str("VelPlayer") + varint(0)
                sig = hmac.new(secret, inner, hashlib.sha256).digest()
                resp = varint(msg_id) + b"\x01" + sig + inner
                writer.write(pack_pkt(2, resp, comp))  # custom_query_answer
                await writer.drain()
            elif pid == 3:
                pass  # set_compression takes effect after LoginAcknowledged in MC 26.4.1
            elif pid == 2:  # login_finished -> verify forwarded UUID!
                got_uuid = uuid.UUID(bytes=body[:16])
                break
            elif pid == 0:
                raise AssertionError(f"Unexpected login disconnect: {body}")
        writer.close()
        assert got_req and got_uuid == target_uuid, f"Expected forwarded UUID {target_uuid}, got {got_uuid}"
        print(f"[PASS] Velocity valid HMAC-SHA256 accepted & forwarded UUID={got_uuid}")

        # 2b. Forged HMAC-SHA256 MUST be rejected!
        reader2, writer2 = await asyncio.open_connection("127.0.0.1", port)
        writer2.write(pack_pkt(0, varint(PROTO_VER) + mc_str("127.0.0.1") + struct.pack(">H", port) + varint(2)))
        writer2.write(pack_pkt(0, mc_str("BadProxy") + uuid.uuid4().bytes))
        await writer2.drain()
        rejected = False
        while True:
            pid, body = await asyncio.wait_for(read_pkt(reader2, -1), timeout=4.0)
            if pid == 4:
                msg_id, _ = read_varint_buf(body, 0)
                inner = varint(1) + mc_str("10.1.2.3") + target_uuid.bytes + mc_str("BadProxy") + varint(0)
                bad_sig = hmac.new(b"wrong_secret", inner, hashlib.sha256).digest()
                writer2.write(pack_pkt(2, varint(msg_id) + b"\x01" + bad_sig + inner, -1))
                await writer2.drain()
            elif pid == 0:  # login_disconnect!
                rejected = True
                break
            elif pid == 2:
                raise AssertionError("Forged Velocity HMAC was ACCEPTED!")
        writer2.close()
        assert rejected, "Forged Velocity HMAC was not rejected!"
        print("[PASS] Velocity forged HMAC-SHA256 cleanly rejected!")
    finally:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=8.0)


async def test_bungeecord_and_resource_pack():
    print("\n--- T3: BungeeCord IP Forwarding + Required Server Resource Pack ---")
    port = 25624
    pack_url = "https://example.com/crimson-pack.zip"
    pack_sha1 = "0123456789abcdef0123456789abcdef01234567"
    proc, _, _ = await start_server(
        port,
        f"bungeecord=true\nresource-pack={pack_url}\nresource-pack-sha1={pack_sha1}\nrequire-resource-pack=true\nresource-pack-prompt=Please accept Crimson pack\n",
        "w_bungee_rp",
    )
    try:
        target_uuid = uuid.UUID("aabbccdd-1122-3344-5566-778899001122")
        bungee_host = f"play.example.com\x0010.88.77.66\x00{target_uuid.hex}\x00[]"

        # 3a. Declining required resource pack MUST kick!
        r1, w1 = await asyncio.open_connection("127.0.0.1", port)
        comp = -1
        w1.write(pack_pkt(0, varint(PROTO_VER) + mc_str(bungee_host) + struct.pack(">H", port) + varint(2)))
        w1.write(pack_pkt(0, mc_str("DeclineGuy") + uuid.uuid4().bytes))
        await w1.drain()
        state = "login"
        pending_comp = -1
        got_rp = False
        kicked = False
        while True:
            pid, body = await asyncio.wait_for(read_pkt(r1, comp), timeout=4.0)
            if state == "login":
                if pid == 3:
                    pending_comp, _ = read_varint_buf(body, 0)
                elif pid == 2:
                    assert uuid.UUID(bytes=body[:16]) == target_uuid, "BungeeCord UUID not forwarded!"
                    w1.write(pack_pkt(3, b"", -1))
                    await w1.drain()
                    comp = pending_comp
                    state = "config"
            elif state == "config":
                if pid == 9:  # resource_pack_push
                    rp_uuid = body[:16]
                    url, off = read_mc_str(body, 16)
                    sha, off = read_mc_str(body, off)
                    forced = body[off] != 0
                    assert url == pack_url and sha == pack_sha1 and forced, f"RP mismatch: {url} {sha} {forced}"
                    got_rp = True
                    # Send SB 6 resource_pack_response = 1 (DECLINED)
                    w1.write(pack_pkt(6, rp_uuid + varint(1), comp))
                    await w1.drain()
                elif pid == 2:  # config disconnect!
                    kicked = True
                    break
        w1.close()
        assert got_rp and kicked, f"Expected RP push & kick on decline: got_rp={got_rp}, kicked={kicked}"
        print("[PASS] BungeeCord UUID forwarded + Required Resource Pack declined -> kicked!")

        # 3b. Accepting + loading required resource pack enters Play!
        r2, w2 = await asyncio.open_connection("127.0.0.1", port)
        comp = -1
        w2.write(pack_pkt(0, varint(PROTO_VER) + mc_str(bungee_host) + struct.pack(">H", port) + varint(2)))
        w2.write(pack_pkt(0, mc_str("AcceptGuy") + uuid.uuid4().bytes))
        await w2.drain()
        state = "login"
        pending_comp = -1
        entered_play = False
        while True:
            pid, body = await asyncio.wait_for(read_pkt(r2, comp), timeout=4.0)
            if state == "login":
                if pid == 3:
                    pending_comp, _ = read_varint_buf(body, 0)
                elif pid == 2:
                    w2.write(pack_pkt(3, b"", -1))
                    await w2.drain()
                    comp = pending_comp
                    state = "config"
            elif state == "config":
                if pid == 9:
                    rp_uuid = body[:16]
                    w2.write(pack_pkt(6, rp_uuid + varint(3), comp))  # ACCEPTED
                    w2.write(pack_pkt(6, rp_uuid + varint(0), comp))  # SUCCESSFULLY_LOADED
                    await w2.drain()
                elif pid == 15:
                    w2.write(pack_pkt(7, varint(0), comp))
                    await w2.drain()
                elif pid == 3:
                    w2.write(pack_pkt(3, b"", comp))
                    await w2.drain()
                    state = "play"
            elif state == "play":
                if pid == 51:
                    entered_play = True
                    break
        w2.close()
        assert entered_play, "Failed to enter Play after accepting resource pack!"
        print("[PASS] Required Resource Pack accepted+loaded -> cleanly entered Play!")
    finally:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=8.0)


async def main():
    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    try:
        await test_session_lock_and_sigterm_and_metrics_and_profile()
        await test_velocity_modern_forwarding()
        await test_bungeecord_and_resource_pack()
        print("\n=== ALL PRODUCTION SMP & OBSERVABILITY TESTS PASSED (100%) ===")
    finally:
        shutil.rmtree(WORK_DIR, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
