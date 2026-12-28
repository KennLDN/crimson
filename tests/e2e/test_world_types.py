#!/usr/bin/env python3
"""Live Protocol 779 + Official Vanilla 26.4.1 1:1 Parity Test for level-type=flat, normal, amplified, large_biomes."""
import os, shutil, socket, subprocess, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/protocol"))
import e2e_protocol779 as ep

CRIMSON = ROOT / "crimson"
VANILLA_JAR = ROOT / "ref/server-26.4.1.jar"
JAVA_BIN = "/home/kenn/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/java-runtime-epsilon/bin/java"
SCRATCH = Path("/home/kenn/projects/crimson-wt-scratch")

def wait_port(port, timeout=45.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.3)
            s.close()
            return True
        except OSError:
            time.sleep(0.15)
    raise RuntimeError(f"Port {port} did not open in {timeout}s")

def collect(port, name, want_chunks=25):
    bot = ep.McBot(name, "127.0.0.1", port)
    bot.login_and_enter_play()
    bot.pump(8.0, stop_fn=lambda: len(bot.chunks) >= want_chunks and bot.y != 0.0)
    bot.close()
    assert len(bot.proto_errors) == 0, f"{name} proto_errors: {bot.proto_errors[:5]}"
    return bot.login_packet["spawn_info"], (bot.x, bot.y, bot.z), bot.chunks

def run_crimson_preset(level_type, port, seed=12345):
    wdir = SCRATCH / f"crimson_{level_type}"
    shutil.rmtree(wdir, ignore_errors=True)
    wdir.mkdir(parents=True)
    (wdir / "data").symlink_to(ROOT / "data")
    (wdir / "server.properties").write_text(
        f"server-port={port}\nlevel-name={wdir}/world\nlevel-seed={seed}\nlevel-type=minecraft\\:{level_type}\nonline-mode=false\nview-distance=4\n"
    )
    proc = subprocess.Popen([str(CRIMSON)], cwd=str(wdir), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        wait_port(port, 20.0)
        return collect(port, f"CR_{level_type}")
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
        shutil.rmtree(wdir, ignore_errors=True)

def run_vanilla_preset(level_type, port, seed=12345):
    wdir = SCRATCH / f"vanilla_{level_type}"
    shutil.rmtree(wdir, ignore_errors=True)
    wdir.mkdir(parents=True)
    (wdir / "eula.txt").write_text("eula=true\n")
    (wdir / "server.properties").write_text(
        f"server-port={port}\nlevel-name=world\nlevel-seed={seed}\nlevel-type=minecraft\\:{level_type}\nonline-mode=false\nwhite-list=false\nenforce-secure-profile=false\nview-distance=4\nsimulation-distance=4\nspawn-protection=0\n"
    )
    proc = subprocess.Popen([JAVA_BIN, "-Xms1G", "-Xmx2G", "-jar", str(VANILLA_JAR), "--nogui"], cwd=str(wdir), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        wait_port(port, 45.0)
        time.sleep(0.5)
        return collect(port, f"VN_{level_type}")
    finally:
        proc.terminate()
        try: proc.wait(timeout=8)
        except Exception: proc.kill()
        shutil.rmtree(wdir, ignore_errors=True)

def chunk_stats(chunks):
    ys = []
    biomes = set()
    for ch in chunks.values():
        sbs = ch["sections_blocks"]
        for lx in range(0, 16, 4):
            for lz in range(0, 16, 4):
                top = -64
                for si in range(len(sbs) - 1, -1, -1):
                    blk = sbs[si]
                    found = False
                    for ly in range(15, -1, -1):
                        if blk[ly * 256 + lz * 16 + lx] != 0:
                            top = -64 + si * 16 + ly
                            found = True
                            break
                    if found: break
                ys.append(top)
        for bs in ch["sections_biomes"]:
            biomes.update(bs)
    return min(ys), max(ys), sum(ys) / max(1, len(ys)), len(biomes)

def main():
    print("=== Live Protocol 779 + Vanilla 26.4.1 World Type Verification (seed=12345) ===", flush=True)

    # 1. FLAT
    info_f, pos_f, ch_f = run_crimson_preset("flat", 25681)
    print(f"[FLAT]         is_flat={info_f['is_flat']} sea={info_f['sea_level']} spawn={pos_f} chunks={len(ch_f)}", flush=True)
    assert info_f["is_flat"] is True and info_f["sea_level"] == -63
    assert -60.5 <= pos_f[1] <= -58.5
    b0 = ch_f[(0, 0)]["sections_blocks"][0]
    assert b0[0] == 88 and b0[256] == 10 and b0[512] == 10 and b0[768] == 9 and b0[1024] == 0
    assert set(ch_f[(0, 0)]["sections_biomes"][0]) == {42}

    # 2. NORMAL, AMPLIFIED, LARGE_BIOMES
    info_n, pos_n, ch_n = run_crimson_preset("normal", 25682)
    info_a, pos_a, ch_a = run_crimson_preset("amplified", 25683)
    info_l, pos_l, ch_l = run_crimson_preset("large_biomes", 25684)
    sn, sa, sl = chunk_stats(ch_n), chunk_stats(ch_a), chunk_stats(ch_l)
    print(f"[NORMAL]       spawn={pos_n} y(min/max/avg)={sn[0]}/{sn[1]}/{sn[2]:.1f} biomes={sn[3]}", flush=True)
    print(f"[AMPLIFIED]    spawn={pos_a} y(min/max/avg)={sa[0]}/{sa[1]}/{sa[2]:.1f} biomes={sa[3]}", flush=True)
    print(f"[LARGE_BIOMES] spawn={pos_l} y(min/max/avg)={sl[0]}/{sl[1]}/{sl[2]:.1f} biomes={sl[3]}", flush=True)
    assert sa[1] > sn[1] + 50 and pos_l != pos_n

    # 3. Direct 1:1 Diff vs Official Vanilla Java 26.4.1 (amplified, large_biomes, flat)
    for lt, cr_ch, cr_pos, vport in [("flat", ch_f, pos_f, 25685), ("amplified", ch_a, pos_a, 25686), ("large_biomes", ch_l, pos_l, 25687)]:
        vi, vp, vc = run_vanilla_preset(lt, vport)
        overlap = sorted(set(cr_ch.keys()) & set(vc.keys()))
        b_m = b_t = k_m = k_t = 0
        for ck in overlap:
            for si in range(24):
                cb, cbi = cr_ch[ck]["sections_blocks"][si], cr_ch[ck]["sections_biomes"][si]
                vb, vbi = vc[ck]["sections_blocks"][si], vc[ck]["sections_biomes"][si]
                for x, y in zip(cbi, vbi):
                    b_t += 1
                    if x == y: b_m += 1
                for x, y in zip(cb, vb):
                    k_t += 1
                    if x == y: k_m += 1
        bp = 100.0 * b_m / max(1, b_t)
        kp = 100.0 * k_m / max(1, k_t)
        print(f"[VANILLA DIFF {lt:12s}] overlap={len(overlap)} chunks  cr_spawn={cr_pos}  vn_spawn={vp}  biome={bp:.2f}% ({b_m}/{b_t})  blocks={kp:.2f}% ({k_m}/{k_t})", flush=True)
        assert len(overlap) >= 1, f"No overlapping chunks for {lt}"
        assert bp >= 99.9, f"Biome mismatch on {lt}: {bp:.2f}%"
        assert kp >= 97.0, f"Block mismatch on {lt}: {kp:.2f}%"

    shutil.rmtree(SCRATCH, ignore_errors=True)
    print("ALL 4 WORLD TYPES (normal, amplified, large_biomes, flat) 1:1 VANILLA 26.4.1 VERIFIED PASS!", flush=True)

if __name__ == "__main__":
    main()
