#!/usr/bin/env python3
"""
Crimson Competitive 6-Way MC 26.4.1 (Protocol 779) Server Benchmark Runner.
Matches Horizon's exact server-benchmarks.md methodology (pure Python 3 stdlib):
  - Same `horizon-bots` binary (MC 26.4.1 Protocol 779)
  - Same world seed (12345), view-distance=10, simulation-distance=10, creative, offline
  - Same CPU pinning: Server on 4c/8t (0-3,6-9), Bots on 2c/4t (4,5,10,11)
  - Same 5s console `tick query` polling + 1s process-tree RSS/CPU sampling
  - Never touches live port 25565 (uses isolated scratch dirs & port 25580+)

Supports: crimson, horizon, pumpkin, vanilla, paper, fabric.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

HOME = Path.home()
DEFAULT_JAVA = HOME / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/java-runtime-epsilon/bin/java"
DEFAULT_CRIMSON_BIN = HOME / "projects/crimson/crimson"
DEFAULT_CRIMSON_DATA = HOME / "projects/crimson/data"
DEFAULT_HORIZON_BIN = HOME / "projects/crimson-ref/horizon/target/release/horizon-server"
DEFAULT_BOTS_BIN = HOME / "projects/crimson-ref/horizon/target/release/horizon-bots"
DEFAULT_PUMPKIN_BIN = HOME / "projects/crimson-ref/pumpkin/target/release/pumpkin"
DEFAULT_VANILLA_JAR = HOME / "projects/crimson/ref/server-26.4.1.jar"
DEFAULT_PAPER_JAR = HOME / "projects/crimson-e2e-harness/bench_jars/paper-26.4.1-90.jar"
DEFAULT_FABRIC_DIR = HOME / "projects/crimson-e2e-harness/bench_jars/fabric-26.4.1"

READY_RE = re.compile(r"Done \(|Server is now running")
TICK_AVG_RE = re.compile(r"Average time per tick:\s*([0-9.]+)\s*ms")
TICK_PCT_RE = re.compile(r"P50:\s*([0-9.]+)\s*ms\s+P95:\s*([0-9.]+)\s*ms\s+P99:\s*([0-9.]+)\s*ms")

BASE_PROPERTIES = {
    "level-seed": "12345",
    "view-distance": "10",
    "simulation-distance": "10",
    "online-mode": "false",
    "white-list": "false",
    "gamemode": "creative",
    "force-gamemode": "true",
    "spawn-protection": "0",
    "max-players": "200",
    "difficulty": "easy",
    "sync-chunk-writes": "true",
}

PUMPKIN_SEED = """[networking.java]
address = "127.0.0.1:{port}"
online_mode = false
encryption = false

[networking.query]
enabled = false
address = "127.0.0.1:{qport}"

[networking.bedrock]
enabled = false

[networking.bedrock.nethernet]
enabled = false
address = "127.0.0.1:0"

[networking.lan_broadcast]
enabled = false

[networking.management]
enabled = false

[plugins]
enabled = false

[telemetry]
enabled = false
endpoint = ""
"""


def _read_proc_tree_usage(root_pid: int) -> Tuple[int, float]:
    """Return (total_rss_bytes, total_cpu_seconds) for root_pid and all descendants via /proc."""
    clk = os.sysconf("SC_CLK_TCK")
    page_sz = os.sysconf("SC_PAGE_SIZE")
    children: Dict[int, List[int]] = {}
    stats: Dict[int, Tuple[int, float]] = {}
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            with open(f"/proc/{pid}/stat", "r", encoding="utf-8", errors="replace") as f:
                s = f.read()
            rp = s.rindex(")")
            fields = s[rp + 2:].split()
            ppid = int(fields[1])
            utime = int(fields[11])
            stime = int(fields[12])
            rss_pages = int(fields[21])
            children.setdefault(ppid, []).append(pid)
            stats[pid] = (rss_pages * page_sz, (utime + stime) / clk)
        except OSError:
            continue
    seen = {root_pid}
    stack = [root_pid]
    while stack:
        p = stack.pop()
        for ch in children.get(p, ()):
            if ch not in seen:
                seen.add(ch)
                stack.append(ch)
    total_rss = sum(stats[p][0] for p in seen if p in stats)
    total_cpu = sum(stats[p][1] for p in seen if p in stats)
    return total_rss, total_cpu


class ServerProc:
    def __init__(self, cmd: List[str], cwd: Path, log_path: Path, env: Optional[Dict[str, str]] = None):
        self.lines: List[str] = []
        self.lock = threading.Lock()
        self.log = open(log_path, "w", encoding="utf-8")
        full_env = os.environ.copy()
        if env:
            full_env.update(env)
        self.t_start = time.monotonic()
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=full_env,
        )
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        assert self.proc.stdout is not None
        for ln in self.proc.stdout:
            with self.lock:
                self.lines.append(ln.rstrip("\n"))
            self.log.write(ln)
            self.log.flush()

    def count(self) -> int:
        with self.lock:
            return len(self.lines)

    def since(self, idx: int) -> List[str]:
        with self.lock:
            return list(self.lines[idx:])

    def wait_ready(self, timeout: float = 180.0) -> float:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self.lock:
                for ln in self.lines:
                    if READY_RE.search(ln):
                        return time.monotonic() - self.t_start
            if self.proc.poll() is not None:
                tail = "\n".join(self.since(max(0, self.count() - 25)))
                raise RuntimeError(f"Server exited early (rc={self.proc.returncode}):\n{tail}")
            time.sleep(0.05)
        raise RuntimeError(f"Server did not become ready within {timeout}s")

    def console(self, line: str):
        if self.proc.stdin is not None and self.proc.poll() is None:
            try:
                self.proc.stdin.write(line + "\n")
                self.proc.stdin.flush()
            except BrokenPipeError:
                pass

    def stop(self):
        if self.proc.poll() is None:
            try:
                self.console("stop")
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait()
        self.log.close()


def poll_tick_query(srv: ServerProc, timeout: float = 3.0) -> Optional[Dict[str, float]]:
    mark = srv.count()
    srv.console("tick query")
    deadline = time.monotonic() + timeout
    avg = None
    p50 = p95 = p99 = None
    while time.monotonic() < deadline:
        for ln in srv.since(mark):
            m1 = TICK_AVG_RE.search(ln)
            if m1:
                avg = float(m1.group(1))
            m2 = TICK_PCT_RE.search(ln)
            if m2:
                p50, p95, p99 = float(m2.group(1)), float(m2.group(2)), float(m2.group(3))
        if avg is not None and p99 is not None:
            return {"avg": avg, "p50": p50, "p95": p95, "p99": p99}
        time.sleep(0.05)
    return None


_PUMPKIN_TEMPLATE_CACHE: Optional[Dict[Path, str]] = None


def _toml_set_key(body: str, key: str, value: str) -> str:
    pat = r"(?m)^[ \t]*" + re.escape(key) + r"[ \t]*=[ \t]*.*$"
    line = f"{key} = {value}"
    if re.search(pat, body):
        return re.sub(pat, line, body)
    stripped = body.rstrip("\n")
    trailing = body[len(stripped):] or "\n"
    return stripped + ("\n" if stripped else "") + line + trailing


def _pumpkin_patch_toml(text: str, port: int, seed: int, view: int, sim: int) -> str:
    top = {
        "seed": f'"{seed}"',
        "default_difficulty": '"Easy"',
        "default_gamemode": '"Creative"',
        "force_gamemode": "true",
        "spawn_protection": "0",
        "white_list": "false",
        "use_tty": "false",
    }
    sections = {
        "logging": {"color": "false"},
        "networking.java": {
            "address": f'"127.0.0.1:{port}"',
            "online_mode": "false",
            "encryption": "false",
            "max_players": "200",
            "view_distance": str(view),
            "simulation_distance": str(sim),
        },
        "networking.java.authentication": {"enabled": "false"},
        "networking.java.authentication.textures": {"enabled": "false"},
        "networking.query": {"enabled": "false", "address": f'"127.0.0.1:{port + 1}"'},
        "networking.management": {"enabled": "false"},
        "networking.bedrock": {"enabled": "false"},
        "networking.bedrock.nethernet": {"enabled": "false", "address": '"127.0.0.1:0"'},
        "networking.lan_broadcast": {"enabled": "false"},
        "plugins": {"enabled": "false"},
        "telemetry": {"enabled": "false", "endpoint": '""'},
    }
    m0 = re.search(r"(?m)^[ \t]*\[", text)
    head = text[: m0.start()] if m0 else text
    rest = text[len(head):]
    for k, v in top.items():
        head = _toml_set_key(head, k, v)
    for sec, kv in sections.items():
        m = re.search(
            r"(?ms)^[ \t]*\[" + re.escape(sec) + r"\][ \t]*(?:#[^\n]*)?(?:\n|\Z)(.*?)(?=^[ \t]*\[|\Z)",
            rest,
        )
        if not m:
            rest = rest.rstrip("\n") + "\n[" + sec + "]\n" + "".join(f"{k} = {v}\n" for k, v in kv.items())
            continue
        body = m.group(1)
        for k, v in kv.items():
            body = _toml_set_key(body, k, v)
        rest = rest[: m.start(1)] + body + rest[m.end(1):]
    return head + rest


def configure_pumpkin(pumpkin_bin: Path, run_dir: Path, port: int, seed: int, view: int, sim: int):
    global _PUMPKIN_TEMPLATE_CACHE
    if _PUMPKIN_TEMPLATE_CACHE is None:
        init_dir = run_dir.parent / "pumpkin-defaults-init"
        shutil.rmtree(init_dir, ignore_errors=True)
        init_dir.mkdir(parents=True, exist_ok=True)
        (init_dir / "pumpkin.toml").write_text(PUMPKIN_SEED.format(port=port + 50, qport=port + 51))
        srv = ServerProc([str(pumpkin_bin)], init_dir, run_dir.parent / "pumpkin-defaults-init.log")
        try:
            srv.wait_ready(timeout=180.0)
        finally:
            srv.stop()
        files = {p.relative_to(init_dir): p.read_text(encoding="utf-8") for p in init_dir.rglob("*.toml")}
        if not any("[networking.java]" in t for t in files.values()):
            raise RuntimeError(f"Pumpkin wrote no [networking.java] config in {init_dir}")
        _PUMPKIN_TEMPLATE_CACHE = files
        shutil.rmtree(init_dir, ignore_errors=True)
    for rel, txt in _PUMPKIN_TEMPLATE_CACHE.items():
        dst = run_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if "[networking.java]" in txt:
            dst.write_text(_pumpkin_patch_toml(txt, port, seed, view, sim), encoding="utf-8")
        else:
            dst.write_text(txt, encoding="utf-8")


def build_server_cmd(kind: str, run_dir: Path, port: int, args: argparse.Namespace) -> Tuple[List[str], Dict[str, str]]:
    prefix = ["taskset", "-c", args.server_cpus] if args.server_cpus else []
    env: Dict[str, str] = {}
    if kind == "crimson":
        data_dst = run_dir / "data"
        if not data_dst.exists():
            shutil.copytree(args.crimson_data, data_dst)
        env["PORT"] = str(port)
        cmd = prefix + [str(args.crimson_bin)]
    elif kind == "horizon":
        hbin = str(args.horizon_bin)
        subprocess.run([hbin, "--dir", str(run_dir), "import", str(run_dir / "server.properties")], check=True, capture_output=True)
        toml_p = run_dir / "server.toml"
        txt = toml_p.read_text(encoding="utf-8")
        txt = re.sub(r'(?m)^bind = "127\.0\.0\.1:8130"', 'bind = ""', txt)
        txt += "\n[anticheat]\nenabled = false\n"
        toml_p.write_text(txt, encoding="utf-8")
        h_home = run_dir / ".horizon-home"
        h_home.mkdir(exist_ok=True)
        env["HORIZON_NO_AUDIO"] = "1"
        env["HORIZON_LAUNCHER_NO_SELF_UPDATE"] = "1"
        env["HORIZON_TEST_LOOPBACK"] = "1"
        env["RUST_MIN_STACK"] = "16777216"
        env["HORIZON_HOME"] = str(h_home)
        env["XDG_DATA_HOME"] = str(h_home / "xdg-data")
        env["XDG_CONFIG_HOME"] = str(h_home / "xdg-config")
        cmd = prefix + [hbin, "--dir", str(run_dir), "run"]
    elif kind == "pumpkin":
        configure_pumpkin(args.pumpkin_bin, run_dir, port, args.seed, args.view, args.sim)
        cmd = prefix + [str(args.pumpkin_bin)]
    elif kind == "vanilla":
        cmd = prefix + [str(args.java), f"-Xms{args.heap}", f"-Xmx{args.heap}", "-Duser.timezone=UTC", "-jar", str(args.vanilla_jar), "--nogui"]
    elif kind == "paper":
        if not args.paper_jar or not Path(args.paper_jar).is_file():
            raise RuntimeError("--paper-jar required for paper")
        (run_dir / "bukkit.yml").write_text("settings:\n  connection-throttle: -1\n", encoding="utf-8")
        shared = args.work_dir / "paper-shared"
        cache = shared / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        mojang = cache / "mojang_26.4.1.jar"
        if not mojang.exists() and Path(args.vanilla_jar).is_file():
            shutil.copy2(args.vanilla_jar, mojang)
        for sub in ("cache", "libraries", "versions"):
            (shared / sub).mkdir(exist_ok=True)
            dst = run_dir / sub
            if not dst.exists():
                os.symlink(shared / sub, dst)
        cmd = prefix + [str(args.java), f"-Xms{args.heap}", f"-Xmx{args.heap}", "-Duser.timezone=UTC", "-jar", str(args.paper_jar), "--nogui"]
    elif kind == "fabric":
        fdir = Path(args.fabric_dir)
        launcher = fdir / "fabric-server-launch.jar"
        if not launcher.is_file():
            raise RuntimeError(f"fabric-server-launch.jar not found in {fdir}")
        for name in ("libraries", "mods", "server.jar"):
            src = fdir / name
            dst = run_dir / name
            if src.exists() and not dst.exists():
                os.symlink(src, dst)
        cmd = prefix + [
            str(args.java), f"-Xms{args.heap}", f"-Xmx{args.heap}",
            "-Duser.timezone=UTC", "-Dfabric.log.disableAnsi=true",
            "-jar", str(launcher), "nogui",
        ]
    else:
        raise ValueError(f"Unknown server kind: {kind}")
    return cmd, env


def run_benchmark_case(kind: str, bots: int, behaviour: str, args: argparse.Namespace, work_root: Path, run_idx: int) -> Dict[str, Any]:
    run_dir = work_root / f"{kind}-{behaviour}-{bots}-r{run_idx}"
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True, exist_ok=True)
    port = args.port

    props = dict(BASE_PROPERTIES)
    props["server-port"] = str(port)
    props["level-seed"] = str(args.seed)
    props["view-distance"] = str(args.view)
    props["simulation-distance"] = str(args.sim)
    (run_dir / "server.properties").write_text("".join(f"{k}={v}\n" for k, v in props.items()))
    (run_dir / "eula.txt").write_text("eula=true\n")

    cmd, env = build_server_cmd(kind, run_dir, port, args)
    srv_log = run_dir / "server.log"
    result: Dict[str, Any] = {
        "server": kind,
        "bots": bots,
        "behaviour": behaviour,
        "round": run_idx,
        "seed": args.seed,
        "view": args.view,
        "sim": args.sim,
    }

    srv = ServerProc(cmd, run_dir, srv_log, env=env)
    bot_proc: Optional[subprocess.Popen] = None
    bot_lines: List[Dict[str, Any]] = []
    bot_lock = threading.Lock()

    try:
        start_s = srv.wait_ready(timeout=240.0)
        result["start_s"] = round(start_s, 3)

        report_path = run_dir / "bots-report.json"
        if bots > 0:
            join_window = bots * args.join_every
            total_bot_s = int(join_window + args.warmup + args.seconds + 15)
            bprefix = ["taskset", "-c", args.bot_cpus] if args.bot_cpus else []
            bcmd = bprefix + [
                str(args.bots_bin),
                "--server", f"127.0.0.1:{port}",
                "--bots", str(bots),
                "--behaviour", behaviour,
                "--seed", str(args.seed),
                "--join-every", str(args.join_every),
                "--seconds", str(total_bot_s),
                "--stdin-stop",
                "--report", str(report_path),
            ]
            if behaviour == "mixed" and args.explore_speed is not None:
                bcmd += ["--explore-speed", str(args.explore_speed)]
            bot_log = open(run_dir / "bots.log", "w", encoding="utf-8")
            bot_proc = subprocess.Popen(
                bcmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

            def _read_bots():
                assert bot_proc is not None and bot_proc.stdout is not None
                for ln in bot_proc.stdout:
                    bot_log.write(ln)
                    bot_log.flush()
                    s_ln = ln.strip()
                    if s_ln.startswith("{") and s_ln.endswith("}"):
                        try:
                            obj = json.loads(s_ln)
                            if "chunks_per_second" in obj or "online" in obj:
                                with bot_lock:
                                    bot_lines.append(obj)
                        except json.JSONDecodeError:
                            pass
                bot_log.close()

            threading.Thread(target=_read_bots, daemon=True).start()
            # Wait for all bots to join + warmup
            time.sleep(join_window + args.warmup)
        else:
            time.sleep(min(args.warmup, 5.0))

        # Measurement window
        t0 = time.monotonic()
        with bot_lock:
            bot_start_idx = len(bot_lines)
        rss_samples: List[int] = []
        tick_samples: List[Dict[str, float]] = []
        r0, cpu0 = _read_proc_tree_usage(srv.proc.pid)
        rss_samples.append(r0)
        next_sample = t0 + 1.0
        next_query = t0 + 0.5
        t_end = t0 + args.seconds

        while True:
            now = time.monotonic()
            if now >= t_end:
                break
            if now >= next_sample:
                r, _ = _read_proc_tree_usage(srv.proc.pid)
                rss_samples.append(r)
                next_sample += 1.0
            if now >= next_query:
                tq = poll_tick_query(srv, timeout=2.5)
                if tq is not None:
                    tick_samples.append(tq)
                next_query += 5.0
            time.sleep(0.1)

        t1 = time.monotonic()
        r1, cpu1 = _read_proc_tree_usage(srv.proc.pid)
        rss_samples.append(r1)
        with bot_lock:
            window_bots = list(bot_lines[bot_start_idx:])

        elapsed = max(t1 - t0, 0.001)
        cpu_pct = 100.0 * max(0.0, cpu1 - cpu0) / elapsed
        result["measure_s"] = round(elapsed, 2)
        result["cpu_pct"] = round(cpu_pct, 1)
        result["rss_mb_mean"] = round(statistics.mean(rss_samples) / 1e6, 1)
        result["rss_mb_max"] = round(max(rss_samples) / 1e6, 1)
        result["tick_queries"] = len(tick_samples)
        if tick_samples:
            avg_mspt = statistics.mean(t["avg"] for t in tick_samples)
            result["mspt_avg"] = round(avg_mspt, 2)
            result["mspt_p50"] = round(statistics.mean(t["p50"] for t in tick_samples), 2)
            result["mspt_p95"] = round(statistics.mean(t["p95"] for t in tick_samples), 2)
            result["mspt_p99"] = round(statistics.mean(t["p99"] for t in tick_samples), 2)
            result["worst_p99"] = round(max(t["p99"] for t in tick_samples), 2)
            result["tps"] = round(min(20.0, 1000.0 / avg_mspt) if avg_mspt > 0 else 20.0, 2)

        # Stop bots gracefully via --stdin-stop so bots-report.json flushes cleanly
        if bot_proc is not None:
            if bot_proc.poll() is None:
                if bot_proc.stdin is not None:
                    try:
                        bot_proc.stdin.write("stop\n")
                        bot_proc.stdin.flush()
                    except BrokenPipeError:
                        pass
                try:
                    bot_proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    bot_proc.terminate()
                    try:
                        bot_proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        bot_proc.kill()
                        bot_proc.wait()
            if report_path.is_file():
                summary = json.loads(report_path.read_text(encoding="utf-8"))
                result["bots_joined"] = summary.get("joined")
                result["bots_failed"] = len([b for b in summary.get("per_bot", []) if b.get("error")])
                result["chunks_total"] = summary.get("chunks")
                result["resent"] = summary.get("resent")
                result["pulled_back"] = summary.get("pulled_back")
                result["bytes_in"] = summary.get("bytes_in")
                result["bytes_out"] = summary.get("bytes_out")
                jt = summary.get("join_time") or {}
                result["join_p50_ms"] = jt.get("p50_ms", jt.get("p50"))
                result["join_p99_ms"] = jt.get("p99_ms", jt.get("p99"))
                result["join_max_ms"] = jt.get("max_ms", jt.get("max"))

        if len(window_bots) >= 2:
            cps = [x["chunks_per_second"] for x in window_bots if "chunks_per_second" in x]
            if cps:
                result["chunks_per_s"] = round(statistics.mean(cps), 1)
            dt_w = max(len(window_bots) - 1, 1)
            for k, out_k in (("unique", "new_chunks_per_s"), ("waited_ticks", "waited_ticks_per_s"), ("pulled_back", "pulled_back_per_s")):
                if k in window_bots[0] and k in window_bots[-1]:
                    result[out_k] = round((window_bots[-1][k] - window_bots[0][k]) / dt_w, 2)
            onl = [x["online"] for x in window_bots if "online" in x]
            if onl:
                result["online_min"] = min(onl)
                result["online_max"] = max(onl)
    except Exception as e:
        result["error"] = str(e)
    finally:
        if bot_proc is not None and bot_proc.poll() is None:
            bot_proc.kill()
            bot_proc.wait()
        srv.stop()
        if not args.keep_worlds:
            shutil.rmtree(run_dir / "world", ignore_errors=True)
            shutil.rmtree(run_dir / "data", ignore_errors=True)
    return result


def print_table(results: List[Dict[str, Any]]):
    hdr = (
        f"{'Server':<10} {'Mode':<8} {'Bots':>4} | {'Start':>6} | {'MSPT':>6} {'P50':>5} {'P95':>5} {'P99':>5} {'wP99':>5} {'TPS':>5} | "
        f"{'CPU%':>5} {'RSS':>7} {'MaxRSS':>7} | {'Chk/s':>6} {'New/s':>6} {'Wait':>5} | {'Join50':>6} {'JoinMx':>6} {'Err':>3}"
    )
    print("\n" + hdr)
    print("-" * len(hdr))
    for r in results:
        def fmt(k, f=".1f"):
            v = r.get(k)
            return "-" if v is None else format(v, f)
        err = "ERR" if r.get("error") else str(r.get("bots_failed", 0))
        print(
            f"{r['server']:<10} {r['behaviour']:<8} {r['bots']:>4} | {fmt('start_s','.2f'):>6} | "
            f"{fmt('mspt_avg','.1f'):>6} {fmt('mspt_p50','.1f'):>5} {fmt('mspt_p95','.1f'):>5} {fmt('mspt_p99','.1f'):>5} {fmt('worst_p99','.1f'):>5} {fmt('tps','.1f'):>5} | "
            f"{fmt('cpu_pct','.0f'):>5} {fmt('rss_mb_mean','.1f'):>7} {fmt('rss_mb_max','.1f'):>7} | "
            f"{fmt('chunks_per_s','.1f'):>6} {fmt('new_chunks_per_s','.1f'):>6} {fmt('waited_ticks_per_s','.1f'):>5} | "
            f"{fmt('join_p50_ms','.0f'):>6} {fmt('join_max_ms','.0f'):>6} {err:>3}"
        )
        if r.get("error"):
            print(f"   ERROR: {r['error']}")


def main():
    ap = argparse.ArgumentParser(description="Crimson Competitive 6-Way MC 26.4.1 Benchmark Runner")
    ap.add_argument("--servers", default="crimson", help="Comma-separated: crimson,horizon,pumpkin,vanilla,paper,fabric")
    ap.add_argument("--bots", default="10", help="Comma-separated bot counts, e.g. 0,10,25,50,100")
    ap.add_argument("--behaviour", default="mixed", help="mixed, explore, walk, idle, build")
    ap.add_argument("--explore-speed", type=float, default=4.0, help="Explore bot speed in mixed mode (default 4.0 blk/s)")
    ap.add_argument("--join-every", type=float, default=0.5, help="Seconds between bot joins (default 0.5)")
    ap.add_argument("--warmup", type=float, default=15.0, help="Warmup seconds after last bot joins")
    ap.add_argument("--seconds", type=float, default=30.0, help="Measurement window seconds")
    ap.add_argument("--repeat", type=int, default=1, help="Rounds per configuration")
    ap.add_argument("--seed", type=int, default=12345)
    ap.add_argument("--view", type=int, default=10)
    ap.add_argument("--sim", type=int, default=10)
    ap.add_argument("--port", type=int, default=25580, help="Benchmark port (never 25565)")
    ap.add_argument("--heap", default="4g", help="JVM heap for vanilla/paper/fabric")
    ap.add_argument("--server-cpus", default="0-3,6-9", help="taskset CPUs for server (4c/8t)")
    ap.add_argument("--bot-cpus", default="4,5,10,11", help="taskset CPUs for horizon-bots (2c/4t)")
    ap.add_argument("--crimson-bin", type=Path, default=DEFAULT_CRIMSON_BIN)
    ap.add_argument("--crimson-data", type=Path, default=DEFAULT_CRIMSON_DATA)
    ap.add_argument("--horizon-bin", type=Path, default=DEFAULT_HORIZON_BIN)
    ap.add_argument("--bots-bin", type=Path, default=DEFAULT_BOTS_BIN)
    ap.add_argument("--pumpkin-bin", type=Path, default=DEFAULT_PUMPKIN_BIN)
    ap.add_argument("--vanilla-jar", type=Path, default=DEFAULT_VANILLA_JAR)
    ap.add_argument("--paper-jar", type=Path, default=DEFAULT_PAPER_JAR)
    ap.add_argument("--fabric-dir", type=Path, default=DEFAULT_FABRIC_DIR)
    ap.add_argument("--java", type=Path, default=DEFAULT_JAVA)
    ap.add_argument("--work-dir", type=Path, default=HOME / "projects/crimson-e2e-harness/bench_work")
    ap.add_argument("--out", type=Path, default=None, help="Output JSON path")
    ap.add_argument("--keep-worlds", action="store_true")
    args = ap.parse_args()

    if args.port == 25565:
        raise SystemExit("Refusing to run benchmark on live production port 25565!")

    servers = [s.strip() for s in args.servers.split(",") if s.strip()]
    bot_counts = [int(b.strip()) for b in args.bots.split(",") if b.strip()]
    behaviours = [b.strip() for b in args.behaviour.split(",") if b.strip()]
    args.work_dir.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    for r_idx in range(1, args.repeat + 1):
        for beh in behaviours:
            for n_bots in bot_counts:
                for srv_kind in servers:
                    print(f"\n>>> [Round {r_idx}/{args.repeat}] {srv_kind} | {beh} | {n_bots} bots (port {args.port})...", flush=True)
                    res = run_benchmark_case(srv_kind, n_bots, beh, args, args.work_dir, r_idx)
                    results.append(res)
                    print(f"    Result: {json.dumps(res)}", flush=True)

    print_table(results)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved JSON report to {args.out}", flush=True)


if __name__ == "__main__":
    main()
