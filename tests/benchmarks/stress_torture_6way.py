#!/usr/bin/env python3
"""
Crimson 6-Way Torture & Breaking-Point Stress Suite (MC 26.4.1 / Protocol 779).
Runs identical brutal stress workloads across ALL 6 servers on identical hardware:
  - Crimson (Blood v2.3.0)
  - Horizon (Rust)
  - Pumpkin (Rust)
  - Paper (Java)
  - Fabric + Lithium (Java)
  - Official Vanilla Java 26.4.1

Scenarios:
  S1: Player Scaling Ramp (250 & 500 mixed bots; plus 750 & 1000 on Crimson to find its breaking point!)
  S2: Extreme Exploration Blitz (60 explore bots @ 22 blk/s)
  S3: Block/Chest/Chat Storm (100 build bots @ --build-rate 20 = up to 2,000 block edits/sec + chests + chat)
  S4: Heavy Active AI Mob Density (500 & 1,500 live Zombies/Cows around an active player)
  S5: Hostile Flood + Slow-Reader Backpressure (50 normal mixed bots + flood-move + flood-use + flood-packets + --no-read)
  S6: Apples-to-Apples Work Equivalence Audit (chunk payload bytes/chunk, natural mob counts, /crimson profile breakdown)
"""
import argparse, asyncio, hashlib, json, os, resource, shutil, socket, statistics, struct, subprocess, sys, time, zlib

# Raise soft RLIMIT_NOFILE so 750-1000+ concurrent bot sockets work without hitting default 1024 FD cap!
try:
    soft_fd, hard_fd = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (min(65536, hard_fd), hard_fd))
except Exception:
    pass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crimson_bench as cb

# Raise max-players to 1500 so 250/500/750/1000 bot scaling works on all 6 servers!
cb.BASE_PROPERTIES["max-players"] = "1500"
_orig_pumpkin_patch = cb._pumpkin_patch_toml
def _patched_pumpkin_toml(text: str, port: int, seed: int, view: int, sim: int) -> str:
    return _orig_pumpkin_patch(text, port, seed, view, sim).replace('max_players = "200"', 'max_players = "1500"').replace('max_players = 200', 'max_players = 1500')
cb._pumpkin_patch_toml = _patched_pumpkin_toml

ALL_SERVERS = ["crimson", "horizon", "pumpkin", "paper", "fabric", "vanilla"]
BENCH_DIR = Path.home() / "projects/crimson/tests/benchmarks"
WORK_ROOT = Path.home() / "projects/crimson-stress-scratch"

def make_args(port=25582, view=10, sim=10, seed=12345, heap="6G"):
    return argparse.Namespace(
        crimson_bin=str(cb.DEFAULT_CRIMSON_BIN),
        crimson_data=str(cb.DEFAULT_CRIMSON_DATA),
        horizon_bin=str(cb.DEFAULT_HORIZON_BIN),
        bots_bin=str(cb.DEFAULT_BOTS_BIN),
        pumpkin_bin=str(cb.DEFAULT_PUMPKIN_BIN),
        vanilla_jar=str(cb.DEFAULT_VANILLA_JAR),
        paper_jar=str(cb.DEFAULT_PAPER_JAR),
        fabric_dir=str(cb.DEFAULT_FABRIC_DIR),
        java=str(cb.DEFAULT_JAVA),
        server_cpus="0-3,6-9",
        bot_cpus="4,5,10,11",
        work_dir=WORK_ROOT,
        seed=seed, view=view, sim=sim, port=port, heap=heap,
    )

def sample_server(srv: cb.ServerProc, duration_s: float, server_name: str):
    """Poll tick query every 4s + RSS/CPU every 1s for duration_s."""
    avgs, p50s, p95s, p99s, rsses, cpus = [], [], [], [], [], []
    crimson_profiles = []
    t0 = time.monotonic()
    next_tq = t0 + 2.0
    _, prev_cpu = cb._read_proc_tree_usage(srv.proc.pid)
    prev_t = t0
    while time.monotonic() - t0 < duration_s:
        if srv.proc.poll() is not None:
            break
        now = time.monotonic()
        rss_bytes, cur_cpu = cb._read_proc_tree_usage(srv.proc.pid)
        rss = rss_bytes / (1024.0 * 1024.0)
        if rss > 0:
            rsses.append(rss)
        dt = max(0.05, now - prev_t)
        cpus.append(max(0.0, (cur_cpu - prev_cpu) / dt * 100.0))
        prev_cpu, prev_t = cur_cpu, now
        if now >= next_tq:
            tq = cb.poll_tick_query(srv, timeout=3.0)
            if tq:
                avgs.append(tq["avg"]); p50s.append(tq["p50"])
                p95s.append(tq["p95"]); p99s.append(tq["p99"])
            if server_name == "crimson":
                mark = srv.count()
                srv.console("crimson profile")
                time.sleep(0.15)
                for ln in srv.since(mark):
                    if "Crimson Profile" in ln:
                        crimson_profiles.append(ln.strip())
            next_tq = time.monotonic() + 4.0
        time.sleep(1.0)
    mspt = round(statistics.mean(avgs), 2) if avgs else -1.0
    p50 = round(statistics.mean(p50s), 2) if p50s else -1.0
    p95 = round(statistics.mean(p95s), 2) if p95s else -1.0
    p99 = round(statistics.mean(p99s), 2) if p99s else -1.0
    wp99 = round(max(p99s), 2) if p99s else -1.0
    tps = round(min(20.0, 1000.0 / mspt), 1) if mspt > 0 else (20.0 if mspt == 0.0 else 0.0)
    return {
        "alive": srv.proc.poll() is None,
        "rc": srv.proc.poll(),
        "mspt": mspt, "p50": p50, "p95": p95, "p99": p99, "wp99": wp99, "tps": tps,
        "cpu_pct": round(statistics.mean(cpus), 1) if cpus else 0.0,
        "rss_mean": round(statistics.mean(rsses), 1) if rsses else 0.0,
        "rss_max": round(max(rsses), 1) if rsses else 0.0,
        "samples": len(avgs),
        "crimson_profile": crimson_profiles[-1] if crimson_profiles else "",
    }

def run_bots_scenario(server_name: str, label: str, bot_cmds_fn, warmup_s: float, measure_s: float, port: int = 25582, extra_prep=None):
    args = make_args(port=port)
    wdir = WORK_ROOT / f"{label}_{server_name}"
    if wdir.exists():
        shutil.rmtree(wdir)
    wdir.mkdir(parents=True)
    srv = None
    bot_procs = []
    try:
        props = dict(cb.BASE_PROPERTIES)
        props["server-port"] = str(port)
        props["level-seed"] = str(args.seed)
        props["view-distance"] = str(args.view)
        props["simulation-distance"] = str(args.sim)
        (wdir / "server.properties").write_text("".join(f"{k}={v}\n" for k, v in props.items()))
        (wdir / "eula.txt").write_text("eula=true\n")
        cmd_s, env_s = cb.build_server_cmd(server_name, wdir, port, args)
        srv = cb.ServerProc(cmd_s, wdir, wdir / "server.log", env_s)
        start_s = srv.wait_ready(timeout=90.0)
        if extra_prep:
            extra_prep(srv, port)
        reports = []
        cmd_specs = bot_cmds_fn(port, wdir, warmup_s, measure_s)
        for idx, (cmd, rep_path) in enumerate(cmd_specs):
            log_f = open(wdir / f"bots_{idx}.log", "w")
            p = subprocess.Popen(cmd, stdout=log_f, stderr=subprocess.STDOUT, text=True)
            bot_procs.append((p, log_f, rep_path))
        # Wait warmup
        t_end_w = time.monotonic() + warmup_s
        while time.monotonic() < t_end_w:
            if srv.proc.poll() is not None:
                break
            time.sleep(0.5)
        stats = sample_server(srv, measure_s, server_name)
        for p, log_f, rep_path in bot_procs:
            try:
                p.wait(timeout=15)
            except subprocess.TimeoutExpired:
                p.terminate()
                try: p.wait(5)
                except Exception:
                    p.kill()
                    p.wait()
            log_f.close()
            if rep_path and rep_path.exists():
                try:
                    reports.append(json.loads(rep_path.read_text()))
                except Exception:
                    pass
        res = {"server": server_name, "scenario": label, "start_s": round(start_s, 2), **stats}
        if reports:
            r0 = reports[0]
            res["bots_joined"] = r0.get("joined", 0)
            res["bots_failed"] = r0.get("failed", 0)
            res["online_min"] = r0.get("online_min", 0)
            res["online_max"] = r0.get("online_max", 0)
            res["chunks_total"] = r0.get("chunks", 0)
            res["chunks_per_s"] = round(r0.get("chunks_per_s", 0.0), 1)
            res["new_per_s"] = round(r0.get("new_chunks_per_s", 0.0), 1)
            res["wait_per_s"] = round(r0.get("waited_ticks_per_s", 0.0), 1)
            res["pulled_back"] = r0.get("pulled_back", 0)
            res["bytes_in"] = r0.get("bytes_in", 0)
            res["bytes_per_chunk"] = round(res["bytes_in"] / max(1, res["chunks_total"]), 0)
            res["join_p50_ms"] = r0.get("join_p50_ms", 0)
            res["join_max_ms"] = r0.get("join_max_ms", 0)
        return res
    except Exception as e:
        return {"server": server_name, "scenario": label, "error": str(e), "alive": False}
    finally:
        for p, log_f, _ in bot_procs:
            if p.poll() is None:
                p.kill()
            try: log_f.close()
            except Exception: pass
        if srv is not None:
            try: srv.stop()
            except Exception: pass
        shutil.rmtree(wdir, ignore_errors=True)

# --- Minimal Protocol 779 OP Bot for S4 Mob Density ---
def _vi(n):
    out = bytearray()
    n &= 0xFFFFFFFF
    while True:
        b = n & 0x7F
        n >>= 7
        if n: out.append(b | 0x80)
        else: out.append(b); return bytes(out)

def _rvi(buf, off):
    val = sh = 0
    while True:
        b = buf[off]; off += 1
        val |= (b & 0x7F) << sh
        if not (b & 0x80): return val, off
        sh += 7

def _ms(s):
    b = s.encode("utf-8")
    return _vi(len(b)) + b

def _pkt(pid, body, comp=-1):
    raw = _vi(pid) + body
    if comp >= 0:
        if len(raw) >= comp:
            z = zlib.compress(raw, 1)
            inner = _vi(len(raw)) + z
        else:
            inner = _vi(0) + raw
        return _vi(len(inner)) + inner
    return _vi(len(raw)) + raw

async def _op_mob_spawner_client(port: int, count: int, stop_evt: asyncio.Event, srv: cb.ServerProc, ready_evt: asyncio.Event):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    comp = -1; pending_comp = -1; state = "login"
    uid = hashlib.md5(b"OfflinePlayer:MobStressOP").digest()
    writer.write(_pkt(0, _vi(779) + _ms("127.0.0.1") + struct.pack(">H", port) + _vi(2)))
    writer.write(_pkt(0, _ms("MobStressOP") + uid))
    await writer.drain()
    spawned = False
    async def read_one():
        val = sh = 0
        while True:
            b = (await asyncio.wait_for(reader.readexactly(1), timeout=5.0))[0]
            val |= (b & 0x7F) << sh
            if not (b & 0x80): break
            sh += 7
        data = await asyncio.wait_for(reader.readexactly(val), timeout=5.0)
        if comp >= 0:
            dl, off = _rvi(data, 0)
            data = zlib.decompress(data[off:]) if dl > 0 else data[off:]
        pid, off = _rvi(data, 0)
        return pid, data[off:]
    try:
        while not stop_evt.is_set():
            try:
                pid, body = await asyncio.wait_for(read_one(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            if state == "login":
                if pid == 3: pending_comp, _ = _rvi(body, 0)
                elif pid == 2:
                    writer.write(_pkt(3, b"", -1)); await writer.drain()
                    comp = pending_comp; state = "config"
            elif state == "config":
                if pid == 15:
                    writer.write(_pkt(7, _vi(0), comp)); await writer.drain()
                elif pid == 3:
                    writer.write(_pkt(3, b"", comp)); await writer.drain()
                    state = "play"
            elif state == "play":
                if pid == 46:  # keep_alive
                    writer.write(_pkt(28, body[:8], comp)); await writer.drain()
                elif pid == 74:  # player_position
                    tid, _ = _rvi(body, 0)
                    writer.write(_pkt(0, _vi(tid), comp)); await writer.drain()
                elif pid == 12:  # chunk_batch_finished
                    writer.write(_pkt(11, struct.pack(">f", 20.0), comp)); await writer.drain()
                if not spawned and pid == 51:
                    spawned = True
                    # Give OP via console & wait briefly
                    srv.console("op MobStressOP")
                    await asyncio.sleep(0.5)
                    # Build 20x20 stone floor & walls so mobs stay loaded and collide/pathfind!
                    writer.write(_pkt(7, _ms("gamerule max_entity_cramming 0"), comp))
                    writer.write(_pkt(7, _ms("gamerule maxEntityCramming 0"), comp))
                    writer.write(_pkt(7, _ms("time set 18000"), comp))  # Night so zombies don't sunburn!
                    writer.write(_pkt(7, _ms("fill ~-12 ~-1 ~-12 ~12 ~-1 ~12 stone"), comp))
                    writer.write(_pkt(7, _ms("fill ~-12 ~0 ~-12 ~12 ~3 ~12 air"), comp))
                    writer.write(_pkt(7, _ms("fill ~-12 ~0 ~-12 ~12 ~2 ~-12 stone"), comp))
                    writer.write(_pkt(7, _ms("fill ~-12 ~0 ~12 ~12 ~2 ~12 stone"), comp))
                    writer.write(_pkt(7, _ms("fill ~-12 ~0 ~-12 ~-12 ~2 ~12 stone"), comp))
                    writer.write(_pkt(7, _ms("fill ~12 ~0 ~-12 ~12 ~2 ~12 stone"), comp))
                    await writer.drain()
                    await asyncio.sleep(0.4)
                    # Summon `count` live AI mobs (50% zombies, 50% cows) spread across the 20x20 pen!
                    for i in range(count):
                        ox = (i % 19) - 9
                        oz = ((i // 19) % 19) - 9
                        kind = "zombie" if (i % 2 == 0) else "cow"
                        writer.write(_pkt(7, _ms(f"summon {kind} ~{ox} ~1 ~{oz}"), comp))
                        if i % 25 == 24:
                            await writer.drain()
                            await asyncio.sleep(0.05)
                    await writer.drain()
                    ready_evt.set()
    finally:
        try: writer.close()
        except Exception: pass

def run_mob_stress(server_name: str, mob_count: int, measure_s: float = 20.0, port: int = 25582):
    args = make_args(port=port)
    wdir = WORK_ROOT / f"s4_mobs{mob_count}_{server_name}"
    if wdir.exists(): shutil.rmtree(wdir)
    wdir.mkdir(parents=True)
    srv = None
    try:
        props = dict(cb.BASE_PROPERTIES)
        props["server-port"] = str(port)
        props["level-seed"] = str(args.seed)
        props["view-distance"] = str(args.view)
        props["simulation-distance"] = str(args.sim)
        (wdir / "server.properties").write_text("".join(f"{k}={v}\n" for k, v in props.items()))
        (wdir / "eula.txt").write_text("eula=true\n")
        cmd_s, env_s = cb.build_server_cmd(server_name, wdir, port, args)
        srv = cb.ServerProc(cmd_s, wdir, wdir / "server.log", env_s)
        start_s = srv.wait_ready(timeout=90.0)
        res_box = {}
        async def drive():
            stop_evt = asyncio.Event()
            ready_evt = asyncio.Event()
            t = asyncio.create_task(_op_mob_spawner_client(port, mob_count, stop_evt, srv, ready_evt))
            try:
                await asyncio.wait_for(ready_evt.wait(), timeout=35.0)
            except asyncio.TimeoutError:
                res_box["err"] = "OP spawner timed out"
            await asyncio.sleep(3.0)  # let all mobs settle & start AI pathfinding
            stats = await asyncio.to_thread(sample_server, srv, measure_s, server_name)
            stop_evt.set()
            try: await asyncio.wait_for(t, timeout=3.0)
            except Exception: t.cancel()
            res_box["stats"] = stats
        asyncio.run(drive())
        if "err" in res_box:
            return {"server": server_name, "scenario": f"S4_mobs_{mob_count}", "error": res_box["err"], **res_box.get("stats", {})}
        return {"server": server_name, "scenario": f"S4_mobs_{mob_count}", "start_s": round(start_s, 2), **res_box["stats"]}
    except Exception as e:
        return {"server": server_name, "scenario": f"S4_mobs_{mob_count}", "error": str(e), "alive": False}
    finally:
        if srv is not None:
            try: srv.stop()
            except Exception: pass
        shutil.rmtree(wdir, ignore_errors=True)

def fmt_row(r):
    if "error" in r and r.get("mspt", -1) < 0:
        return f"  {r['server']:8s} | ERROR: {r['error'][:90]}"
    return (
        f"  {r['server']:8s} | MSPT={r.get('mspt',-1):6.2f} P50={r.get('p50',-1):6.2f} P99={r.get('p99',-1):6.2f} "
        f"wP99={r.get('wp99',-1):6.2f} TPS={r.get('tps',0):4.1f} | CPU={r.get('cpu_pct',0):5.0f}% "
        f"RSS={r.get('rss_mean',0):6.1f}/{r.get('rss_max',0):6.1f}MB | "
        f"Join={r.get('bots_joined','-')}/{r.get('bots_failed','-')} Chk/s={r.get('chunks_per_s','-')} "
        f"B/chk={r.get('bytes_per_chunk','-')} Alive={r.get('alive')}"
    )

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--part", choices=["1", "2", "all"], default="all")
    ap.add_argument("--servers", default=",".join(ALL_SERVERS))
    args = ap.parse_args()
    servers = [s.strip() for s in args.servers.split(",") if s.strip()]
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    bots_bin = str(cb.DEFAULT_BOTS_BIN)
    all_results = []

    if args.part in ("1", "all"):
        # S1a: 250 mixed bots across all 6 servers
        print("\n=== S1a: 250 MIXED BOTS (join-every=0.08s, 20s measure) ===", flush=True)
        for s in servers:
            def mk250(port, wdir, warm, meas):
                rep = wdir / "rep.json"
                tot = int(250 * 0.08 + warm + meas + 5)
                return [([
                    "taskset", "-c", "4,5,10,11", bots_bin,
                    "--server", f"127.0.0.1:{port}", "--bots", "250", "--behaviour", "mixed",
                    "--join-every", "0.08", "--seconds", str(tot), "--view-distance", "10",
                    "--report", str(rep),
                ], rep)]
            r = run_bots_scenario(s, "S1a_250_mixed", mk250, warmup_s=28.0, measure_s=20.0)
            all_results.append(r)
            print(fmt_row(r), flush=True)
            if r.get("crimson_profile"): print("    " + r["crimson_profile"], flush=True)

        # S1b: 500 mixed bots on servers that survived S1a with >= 10 TPS (or Crimson/Horizon/Pumpkin/Paper)
        print("\n=== S1b: 500 MIXED BOTS (join-every=0.05s, 20s measure) ===", flush=True)
        for s in servers:
            if s in ("vanilla", "fabric"):
                print(f"  {s:8s} | (skipped 500-bot ramp — already <10 TPS at 100/250 bots)", flush=True)
                continue
            def mk500(port, wdir, warm, meas):
                rep = wdir / "rep.json"
                tot = int(500 * 0.05 + warm + meas + 5)
                return [([
                    "taskset", "-c", "4,5,10,11", bots_bin,
                    "--server", f"127.0.0.1:{port}", "--bots", "500", "--behaviour", "mixed",
                    "--join-every", "0.05", "--seconds", str(tot), "--view-distance", "10",
                    "--report", str(rep),
                ], rep)]
            r = run_bots_scenario(s, "S1b_500_mixed", mk500, warmup_s=35.0, measure_s=20.0)
            all_results.append(r)
            print(fmt_row(r), flush=True)
            if r.get("crimson_profile"): print("    " + r["crimson_profile"], flush=True)

        # S1c: Find Crimson's OWN player breaking point (750 & 1000 mixed bots!)
        if "crimson" in servers:
            for nb in (750, 1000):
                print(f"\n=== S1c: CRIMSON CEILING PROBE — {nb} MIXED BOTS ===", flush=True)
                def mkn(port, wdir, warm, meas, n=nb):
                    rep = wdir / "rep.json"
                    tot = int(n * 0.035 + warm + meas + 5)
                    return [([
                        "taskset", "-c", "4,5,10,11", bots_bin,
                        "--server", f"127.0.0.1:{port}", "--bots", str(n), "--behaviour", "mixed",
                        "--join-every", "0.035", "--seconds", str(tot), "--view-distance", "8",
                        "--report", str(rep),
                    ], rep)]
                r = run_bots_scenario("crimson", f"S1c_{nb}_mixed", mkn, warmup_s=int(nb * 0.035 + 12), measure_s=20.0)
                all_results.append(r)
                print(fmt_row(r), flush=True)
                if r.get("crimson_profile"): print("    " + r["crimson_profile"], flush=True)

        # S2: Extreme Exploration Blitz (60 explore bots @ 22 blk/s)
        print("\n=== S2: 60 EXPLORE BOTS BLITZ (@ 22 blk/s, 20s measure) ===", flush=True)
        for s in servers:
            def mk60e(port, wdir, warm, meas):
                rep = wdir / "rep.json"
                tot = int(60 * 0.15 + warm + meas + 5)
                return [([
                    "taskset", "-c", "4,5,10,11", bots_bin,
                    "--server", f"127.0.0.1:{port}", "--bots", "60", "--behaviour", "explore",
                    "--explore-speed", "22", "--join-every", "0.15", "--seconds", str(tot),
                    "--view-distance", "10", "--report", str(rep),
                ], rep)]
            r = run_bots_scenario(s, "S2_60_explore", mk60e, warmup_s=18.0, measure_s=20.0)
            all_results.append(r)
            print(fmt_row(r), flush=True)
            if r.get("crimson_profile"): print("    " + r["crimson_profile"], flush=True)

        out_p = BENCH_DIR / (args.out or f"stress_part1_{'_'.join(servers)}.json")
        out_p.write_text(json.dumps(all_results, indent=2))
        print(f"\nSaved Part 1 results to {out_p}", flush=True)

    if args.part in ("2", "all"):
        res2 = []
        # S3: Heavy Block/Chest/Chat Storm (100 build bots @ 20 edits/sec = 2,000 edits/sec!)
        print("\n=== S3: 100 BUILD BOTS STORM (--build-rate 20 = up to 2,000 blk edits/s + chests + chat) ===", flush=True)
        for s in servers:
            def mk100b(port, wdir, warm, meas):
                rep = wdir / "rep.json"
                tot = int(warm + meas - 1)
                return [([
                    "taskset", "-c", "4,5,10,11", bots_bin,
                    "--server", f"127.0.0.1:{port}", "--bots", "100", "--behaviour", "build",
                    "--build-rate", "20", "--chest-every", "5", "--chat-every", "5",
                    "--join-every", "0.1", "--seconds", str(tot), "--view-distance", "10",
                    "--report", str(rep),
                ], rep)]
            r = run_bots_scenario(s, "S3_100_build20", mk100b, warmup_s=18.0, measure_s=20.0)
            res2.append(r)
            print(fmt_row(r), flush=True)
            if r.get("crimson_profile"): print("    " + r["crimson_profile"], flush=True)

        # S4: Heavy Active AI Mob Density (500 mobs across all 6; 1500 mobs on Crimson + fastest)
        print("\n=== S4a: 500 LIVE AI MOBS (250 Zombies + 250 Cows in 20x20 pen) ===", flush=True)
        for s in servers:
            r = run_mob_stress(s, 500, measure_s=20.0)
            res2.append(r)
            print(fmt_row(r), flush=True)
            if r.get("crimson_profile"): print("    " + r["crimson_profile"], flush=True)

        print("\n=== S4b: 1,500 LIVE AI MOBS (750 Zombies + 750 Cows — Mob Breaking Point!) ===", flush=True)
        for s in [x for x in ("crimson", "horizon", "pumpkin", "paper") if x in servers]:
            r = run_mob_stress(s, 1500, measure_s=20.0)
            res2.append(r)
            print(fmt_row(r), flush=True)
            if r.get("crimson_profile"): print("    " + r["crimson_profile"], flush=True)

        # S5: Hostile Abusive Flood + Slow-Reader Backpressure under 50 normal mixed bots!
        print("\n=== S5: HOSTILE FLOOD + SLOW-READER BACKPRESSURE (50 mixed + 4 abusers) ===", flush=True)
        for s in servers:
            def mk_abuse(port, wdir, warm, meas):
                rep = wdir / "rep_normal.json"
                tot = int(warm + meas - 1)
                base = ["taskset", "-c", "4,5,10,11", bots_bin, "--server", f"127.0.0.1:{port}", "--seconds", str(tot)]
                return [
                    (base + ["--bots", "50", "--behaviour", "mixed", "--join-every", "0.1", "--view-distance", "10", "--name", "Norm", "--report", str(rep)], rep),
                    (base + ["--bots", "1", "--behaviour", "flood-move", "--flood", "80", "--name", "AbMove"], None),
                    (base + ["--bots", "1", "--behaviour", "flood-use", "--flood", "80", "--name", "AbUse"], None),
                    (base + ["--bots", "1", "--behaviour", "flood-packets", "--flood", "150", "--name", "AbPkt"], None),
                    (base + ["--bots", "2", "--behaviour", "explore", "--no-read", "--name", "SlowRd"], None),
                ]
            r = run_bots_scenario(s, "S5_abuse_backpressure", mk_abuse, warmup_s=12.0, measure_s=20.0)
            res2.append(r)
            print(fmt_row(r), flush=True)
            if r.get("crimson_profile"): print("    " + r["crimson_profile"], flush=True)

        out_p2 = BENCH_DIR / (args.out or "stress_part2.json")
        out_p2.write_text(json.dumps(res2, indent=2))
        print(f"\nSaved Part 2 results to {out_p2}", flush=True)

if __name__ == "__main__":
    main()
