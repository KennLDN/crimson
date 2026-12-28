#!/usr/bin/env python3
"""Hostile & Randomized Protocol / Play / Command / Chunk-Flight Fuzzer for Crimson.
Proves zero crashes, zero panics, zero OOMs, bounded RSS, and clean post-fuzz recovery.
"""
import math, os, random, shutil, socket, struct, subprocess, sys, threading, time, uuid, zlib
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_FUZZ = Path("/home/kenn/projects/crimson-diff-work/fuzz")
PORT = 26455


def get_rss_mb(pid: int) -> float:
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        return -1.0
    return -1.0



def pack_pos(x: int, y: int, z: int) -> int:
    v = ((x & 0x3FFFFFF) << 38) | ((z & 0x3FFFFFF) << 12) | (y & 0xFFF)
    if v >= (1 << 63):
        v -= (1 << 64)
    return v


def send_play(b, pid: int, payload: bytes):
    w = proto.Writer()
    w.varint(pid)
    w.raw(payload)
    b.send_raw_packet(w.bytes())

def raw_frame(payload: bytes) -> bytes:
    w = proto.Writer()
    w.varint(len(payload))
    return w.bytes() + payload


def fuzz_framing_and_handshake(port: int, rng: random.Random, stats: dict):
    """Bombard server with malformed VarInts, OOM length prefixes, corrupt zlib, random bytes, rapid RSTs."""
    payloads = [
        b"",
        b"\x00",
        b"\xff\xff\xff\xff\xff\xff\xff\xff",            # overlong VarInt
        b"\xff\xff\xff\xff\x07" + b"\x00" * 16,         # 2GB claimed frame length!
        b"\xfe\xff\xff\xff\x0f" + b"A" * 32,            # negative VarInt length
        raw_frame(b"\x00" + b"\xff" * 40),              # garbage handshake
        raw_frame(b"\x00\x8b\x06\xff\xff\xff\x07AAAA"), # huge string len in handshake
        b"\x05\x00\x00\x00\x00\x00",
    ]
    # Add 120 random hostile connections
    for i in range(120):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.25)
        try:
            s.connect(("127.0.0.1", port))
            if i < len(payloads):
                s.sendall(payloads[i])
            elif i % 4 == 0:
                # Valid handshake -> Login -> garbage login start (huge name / bad UTF-8 / truncated UUID)
                hs = proto.Writer()
                hs.varint(0); hs.varint(779); hs.str("localhost"); hs.u16(port); hs.varint(2)
                s.sendall(raw_frame(hs.bytes()))
                bad_login = proto.Writer()
                bad_login.varint(0)
                if i % 8 == 0:
                    bad_login.varint(500000); bad_login.raw(b"X" * 64)
                else:
                    bad_login.raw(bytes([rng.randrange(256) for _ in range(rng.randint(1, 64))]))
                s.sendall(raw_frame(bad_login.bytes()))
            elif i % 4 == 1:
                # Valid handshake -> Status -> random bytes
                hs = proto.Writer()
                hs.varint(0); hs.varint(779); hs.str("localhost"); hs.u16(port); hs.varint(1)
                s.sendall(raw_frame(hs.bytes()))
                s.sendall(os.urandom(rng.randint(1, 256)))
            elif i % 4 == 2:
                # Rapid connect + immediate RST (SO_LINGER=0)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                s.sendall(os.urandom(rng.randint(1, 16)))
            else:
                # Pure random garbage stream
                s.sendall(os.urandom(rng.randint(1, 1024)))
            try:
                s.recv(512)
            except Exception:
                pass
            stats["raw_conns"] += 1
        except Exception:
            stats["raw_errs"] += 1
        finally:
            try:
                s.close()
            except Exception:
                pass


def fuzz_play_bot(name: str, port: int, seed: int, duration_s: float, stats: dict):
    """Connect a valid Play bot and fuzz Play packets: clicks, NaN moves, bad entity IDs, commands, corrupt compressed packets."""
    rng = random.Random(seed)
    t_end = time.time() + duration_s
    while time.time() < t_end:
        b = dv.DiffBot(name, "127.0.0.1", port)
        try:
            b.connect()
            b.login_and_enter_play()
            b.send_player_loaded()
            b.pump(0.15)
            stats["play_sessions"] += 1
        except Exception:
            try: b.close()
            except Exception: pass
            time.sleep(0.1)
            continue

        try:
            for step in range(180):
                if time.time() >= t_end:
                    break
                act = rng.randrange(10)
                if act == 0:
                    # Extreme / NaN / Inf movement coordinates!
                    w = proto.Writer()
                    vals = [
                        (float("nan"), 64.0, 0.0),
                        (float("inf"), -float("inf"), 0.0),
                        (1e30, 1e30, -1e30),
                        (30000001.0, -5000.0, -30000001.0),
                        (rng.uniform(-200, 200), rng.uniform(-100, 400), rng.uniform(-200, 200)),
                    ]
                    x, y, z = rng.choice(vals)
                    w.f64(x); w.f64(y); w.f64(z); w.u8(rng.randrange(4))
                    send_play(b, proto.SB_MOVE_PLAYER_POS, w.bytes())
                elif act == 1:
                    # Hostile container_click (OOB cid, slot, button, mode, huge count)
                    w = proto.Writer()
                    w.varint(rng.choice([-1, 0, 1, 2, 99, 255]))
                    w.varint(rng.randint(-5, 500))
                    w.i16(rng.choice([-999, -1, 0, 1, 5, 45, 53, 120, 32767]))
                    w.i8(rng.choice([-128, -1, 0, 1, 2, 8, 9, 40, 127]))
                    w.varint(rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 99]))
                    w.varint(0)  # 0 changed slots
                    w.u8(0)      # empty carried hash
                    send_play(b, proto.SB_CONTAINER_CLICK, w.bytes())
                elif act == 2:
                    # Hostile Attack / Interact on bogus entity IDs
                    w = proto.Writer()
                    w.varint(rng.choice([-1, 0, b.eid, 99999999, 2147483647]))
                    send_play(b, proto.SB_ATTACK, w.bytes())
                elif act == 3:
                    # Hostile PlayerAction (dig / drop / swap offhand / release) with OOB coords & faces
                    w = proto.Writer()
                    w.varint(rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 99]))
                    bx = rng.choice([-29999999, 0, 10, 29999999])
                    by = rng.choice([-2048, -64, 0, 64, 320, 2047])
                    bz = rng.choice([-29999999, 0, 10, 29999999])
                    w.i64(pack_pos(bx, by, bz))
                    w.u8(rng.randrange(256))
                    w.varint(step)
                    send_play(b, proto.SB_PLAYER_ACTION, w.bytes())
                elif act == 4:
                    # Hostile UseItemOn (OOB coords, NaN cursor, bad hand)
                    w = proto.Writer()
                    w.varint(rng.choice([0, 1, 2, 99]))
                    w.i64(pack_pos(rng.randint(-1000, 1000), rng.randint(-200, 400), rng.randint(-1000, 1000)))
                    w.varint(rng.randrange(10))
                    w.f32(rng.choice([0.5, float("nan"), 1e20, -1.0]))
                    w.f32(0.5); w.f32(0.5)
                    w.u8(rng.randrange(2)); w.u8(rng.randrange(2))
                    w.varint(step)
                    send_play(b, proto.SB_USE_ITEM_ON, w.bytes())
                elif act == 5:
                    # Hostile commands
                    bad_cmds = [
                        "",
                        "   ",
                        "nonexistent_cmd_xyz 1 2 3",
                        "tp @s NaN NaN NaN",
                        "tp @s 999999999 999999 -999999999",
                        "give @s diamond 999999999",
                        "give @s diamond -50",
                        "give @s invalid_item_999 1",
                        "fill 0 0 0 1000 1000 1000 stone",
                        "setblock 9999999 99999 9999999 stone",
                        "summon tnt ~ ~ ~ {fuse:-9999}",
                        "summon invalid_mob ~ ~ ~",
                        "effect give @s 999 999999 255",
                        "effect give @s poison -10 -5",
                        "xp set @s -999999 levels",
                        "kill @e[type=nonexistent]",
                        "gamemode invalid",
                        "a" * 250,
                    ]
                    w = proto.Writer()
                    w.str(rng.choice(bad_cmds))
                    send_play(b, proto.SB_CHAT_COMMAND, w.bytes())
                elif act == 6:
                    # Hostile SetCarriedItem (invalid hotbar slots)
                    w = proto.Writer()
                    w.i16(rng.choice([-32768, -1, 0, 8, 9, 100, 32767]))
                    send_play(b, proto.SB_SET_CARRIED_ITEM, w.bytes())
                elif act == 7:
                    # Hostile Creative inventory slot packet
                    w = proto.Writer()
                    w.i16(rng.choice([-1, 0, 36, 45, 999]))
                    w.varint(rng.choice([0, 1, 64, 100000, -5]))
                    if rng.random() < 0.5:
                        w.varint(rng.choice([0, 1, 99999]))
                        w.varint(0); w.varint(0)
                    send_play(b, proto.SB_SET_CREATIVE_MODE_SLOT, w.bytes())
                elif act == 8:
                    # Truncated / random-ID Play packet
                    pid = rng.choice([0, 1, 10, 15, 29, 30, 42, 54, 57, 65, 99, 255, 99999])
                    send_play(b, pid, os.urandom(rng.randint(0, 48)))
                else:
                    # Corrupt compressed frame (if threshold >= 0) — server may kick, must NOT crash!
                    if b.threshold >= 0 and rng.random() < 0.15:
                        # Claim 500MB uncompressed size with garbage zlib body!
                        bad_c = proto.Writer()
                        bad_c.varint(500_000_000)
                        bad_c.raw(b"\x78\x9c\xff\xff\x00\x00\x01")
                        b.sock.sendall(raw_frame(bad_c.bytes()))
                        stats["zlib_bombs"] += 1
                        break
                    else:
                        b.pump(0.02)
                stats["play_pkts"] += 1
                if step % 15 == 0:
                    b.pump(0.02)
        except Exception:
            stats["play_kicks"] += 1
        finally:
            try: b.close()
            except Exception: pass


def fuzz_flight_bot(port: int, duration_s: float, stats: dict):
    """Fly rapidly across 1500+ blocks to stress chunk streaming, gen & unloading."""
    b = dv.DiffBot("FlyStress", "127.0.0.1", port)
    try:
        b.connect(); b.login_and_enter_play(); b.send_player_loaded(); b.pump(0.3)
        b.cmd("gamemode creative", 0.1)
        x, y, z = 0.5, 100.0, 0.5
        t_end = time.time() + duration_s
        step = 0
        while time.time() < t_end:
            angle = step * 0.25
            r = step * 16.0
            x = math.cos(angle) * r
            z = math.sin(angle) * r
            b.send_move_pos(x, y, z, False)
            b.pump(0.08)
            step += 1
            stats["flight_steps"] += 1
    except Exception:
        pass
    finally:
        try: b.close()
        except Exception: pass


def main():
    WORK_FUZZ.mkdir(parents=True, exist_ok=True)
    proc, logf = dv.start_crimson(WORK_FUZZ / "crimson", PORT)
    try:
        rss_start = get_rss_mb(proc.pid)
        print(f"Crimson started pid={proc.pid} rss_start={rss_start:.1f} MB")
        stats = {
            "raw_conns": 0, "raw_errs": 0, "play_sessions": 0,
            "play_pkts": 0, "play_kicks": 0, "zlib_bombs": 0, "flight_steps": 0,
        }
        duration_s = 25.0
        threads = [
            threading.Thread(target=fuzz_framing_and_handshake, args=(PORT, random.Random(101), stats)),
            threading.Thread(target=fuzz_framing_and_handshake, args=(PORT, random.Random(202), stats)),
            threading.Thread(target=fuzz_play_bot, args=("FuzzA", PORT, 1, duration_s, stats)),
            threading.Thread(target=fuzz_play_bot, args=("FuzzB", PORT, 2, duration_s, stats)),
            threading.Thread(target=fuzz_play_bot, args=("FuzzC", PORT, 3, duration_s, stats)),
            threading.Thread(target=fuzz_flight_bot, args=(PORT, duration_s, stats)),
        ]
        for t in threads:
            t.start()

        rss_peak = rss_start
        while any(t.is_alive() for t in threads):
            assert proc.poll() is None, f"CRIMSON CRASHED during fuzz! exit={proc.returncode}"
            r = get_rss_mb(proc.pid)
            if r > rss_peak:
                rss_peak = r
            time.sleep(0.5)
        for t in threads:
            t.join()

        assert proc.poll() is None, f"CRIMSON CRASHED after fuzz! exit={proc.returncode}"
        time.sleep(1.5)
        rss_after = get_rss_mb(proc.pid)

        # Post-fuzz Canary check: a clean normal client MUST connect, receive chunks, and run /list & /setblock!
        c = dv.DiffBot("DiffA", "127.0.0.1", PORT)
        t0 = time.time()
        c.connect(); c.login_and_enter_play(); c.send_player_loaded(); c.pump(0.6)
        c.cmd("setblock 5 -60 5 emerald_block", 0.2)
        c.pump(0.25)
        lat_ms = (time.time() - t0) * 1000.0
        chunks_rx = len(c.chunks)
        blk_ok = (c.blocks.get((5, -60, 5), 0) != 0)
        c.close()

        print("\n================ CRIMSON HOSTILE FUZZER REPORT ================")
        for k, v in stats.items():
            print(f"  {k:18s} = {v}")
        print(f"  rss_start_mb       = {rss_start:.1f}")
        print(f"  rss_peak_mb        = {rss_peak:.1f}")
        print(f"  rss_after_mb       = {rss_after:.1f}")
        print(f"  canary_chunks      = {chunks_rx}")
        print(f"  canary_setblock    = {blk_ok}")
        print(f"  canary_time_ms     = {lat_ms:.1f}")
        assert proc.poll() is None, "Crimson died!"
        assert chunks_rx > 0, "Canary received 0 chunks after fuzz!"
        assert blk_ok, "Canary setblock failed after fuzz!"
        assert rss_peak < 2048.0, f"OOM / RSS spike too high: {rss_peak:.1f} MB"
        print("FUZZ PASS: zero crashes, zero OOMs, clean canary recovery!")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except Exception: proc.kill()
        logf.close()


if __name__ == "__main__":
    main()
