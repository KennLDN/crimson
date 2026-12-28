#!/usr/bin/env python3
"""Launch Real Official MC 26.4.1 Client inside nested Hyprland (DP-2) with CrimsonTestAgent.
Supports running against Crimson OR Official Vanilla Java 26.4.1 for differential comparison!
"""
import argparse, hashlib, json, os, shutil, socket, subprocess, sys, time, uuid
from pathlib import Path

def offline_uuid(name: str) -> str:
    h = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(h)))

PRISM_BASE = Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher"
JDK25 = Path("/home/kenn/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/java-runtime-epsilon/bin")
HARNESS_DIR = Path.home() / "projects/crimson-client-harness"

def maven_to_path(name: str, classifier: str = "") -> Path:
    parts = name.split(":")
    group, artifact, ver = parts[0], parts[1], parts[2]
    if len(parts) >= 4 and not classifier:
        classifier = parts[3]
    jar = f"{artifact}-{ver}-{classifier}.jar" if classifier else f"{artifact}-{ver}.jar"
    return PRISM_BASE / "libraries" / Path(*group.split(".")) / artifact / ver / jar

def build_classpath():
    jars = []
    seen = set()
    def add_meta(meta_path: Path):
        data = json.loads(meta_path.read_text())
        for lib in data.get("libraries", []):
            # Skip non-linux or arm64/x86_32 libraries
            rules = lib.get("rules", [])
            if rules:
                allow = False
                for r in rules:
                    os_name = r.get("os", {}).get("name", "")
                    if not os_name or os_name == "linux":
                        allow = (r.get("action") == "allow")
                if not allow:
                    continue
            lname = lib["name"]
            if any(x in lname for x in ("macos", "windows", "arm64", "arm32", "riscv", "ppc64")):
                continue
            p = maven_to_path(lname)
            if p.exists() and str(p) not in seen:
                seen.add(str(p))
                jars.append(str(p))
            # Also check linux classifier in downloads.classifiers
            dl = lib.get("downloads", {})
            for ck, cv in dl.get("classifiers", {}).items():
                if "linux" in ck and not any(x in ck for x in ("arm", "riscv", "ppc")):
                    cp = PRISM_BASE / "libraries" / cv.get("path", "")
                    if not cp.exists():
                        cp = maven_to_path(lname, ck)
                    if cp.exists() and str(cp) not in seen:
                        seen.add(str(cp))
                        jars.append(str(cp))

    add_meta(PRISM_BASE / "meta/org.lwjgl3/3.4.3-mojang.json")
    add_meta(PRISM_BASE / "meta/net.minecraft/26.4.1.json")
    client_jar = PRISM_BASE / "libraries/com/mojang/minecraft/26.4.1/minecraft-26.4.1-client.jar"
    assert client_jar.exists(), f"Missing client jar: {client_jar}"
    jars.append(str(client_jar))
    return jars

def compile_agent(jars):
    srcs = sorted(str(p) for p in (HARNESS_DIR / "src").glob("*.java"))
    out_classes = HARNESS_DIR / "classes"
    out_classes.mkdir(parents=True, exist_ok=True)
    agent_jar = HARNESS_DIR / "crimson-test-agent.jar"
    manifest = HARNESS_DIR / "MANIFEST.MF"
    manifest.write_text("Manifest-Version: 1.0\nPremain-Class: CrimsonTestAgent\nCan-Retransform-Classes: false\n")
    cp = ":".join(jars)
    r = subprocess.run([str(JDK25 / "javac"), "-cp", cp, "-d", str(out_classes)] + srcs,
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("JAVAC FAILED:\n", r.stdout, r.stderr)
        sys.exit(1)
    r2 = subprocess.run([str(JDK25 / "jar"), "cfm", str(agent_jar), str(manifest), "-C", str(out_classes), "."],
                        capture_output=True, text=True)
    assert r2.returncode == 0, r2.stderr
    print(f"Compiled agent jar: {agent_jar} ({agent_jar.stat().st_size} bytes)")
    return agent_jar

def wait_port(port: int, timeout: float = 25.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.2)
    return False

def install_suite20_datapack(wdir: Path):
    dp = wdir / "world/datapacks/crimson_pack"
    if dp.exists():
        shutil.rmtree(dp)
    def wf(rel: str, content: str):
        p = dp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    wf("pack.mcmeta", json.dumps({
        "pack": {
            "description": "Crimson Suite 20 External Datapack",
            "min_format": 129,
            "max_format": 129,
        }
    }, indent=2))
    wf("data/minecraft/tags/function/load.json", json.dumps({"values": ["crimson_pack:load"]}))
    wf("data/minecraft/tags/function/tick.json", json.dumps({"values": ["crimson_pack:tick"]}))
    wf("data/crimson_pack/function/load.mcfunction",
       "scoreboard objectives add dp_state dummy\nscoreboard players add #boot dp_state 1\n")
    wf("data/crimson_pack/function/tick.mcfunction",
       "scoreboard players add #ticks dp_state 1\n")
    wf("data/crimson_pack/function/give_kit.mcfunction",
       "# Give kit with comments and blank lines\ngive @p emerald 3\n\ngive @p gold_ingot 2\n")
    wf("data/crimson_pack/function/nested_a.mcfunction",
       "scoreboard players set #nest_a dp_state 10\nfunction crimson_pack:nested_b\n")
    wf("data/crimson_pack/function/nested_b.mcfunction",
       "scoreboard players set #nest_b dp_state 20\n")
    wf("data/crimson_pack/function/mark_here.mcfunction",
       "setblock ~ ~-1 ~ diamond_block\n")
    wf("data/crimson_pack/function/hook1.mcfunction",
       "scoreboard players set #hook1 dp_state 1\n")
    wf("data/crimson_pack/function/hook2.mcfunction",
       "scoreboard players set #hook2 dp_state 2\n")
    wf("data/crimson_pack/tags/function/all_hooks.json",
       json.dumps({"values": ["crimson_pack:hook1", "crimson_pack:hook2"]}))
    wf("data/crimson_pack/recipe/dirt_to_emerald.json", json.dumps({
        "type": "minecraft:crafting_shapeless",
        "ingredients": ["minecraft:dirt", "minecraft:dirt"],
        "result": {"id": "minecraft:emerald", "count": 1},
    }))
    wf("data/crimson_pack/recipe/cobble_ring_to_diamond.json", json.dumps({
        "type": "minecraft:crafting_shaped",
        "pattern": ["###", "# #", "###"],
        "key": {"#": "minecraft:cobblestone"},
        "result": {"id": "minecraft:diamond", "count": 1},
    }))
    wf("data/crimson_pack/loot_table/custom_chest.json", json.dumps({
        "type": "minecraft:chest",
        "pools": [{
            "rolls": 1,
            "entries": [{
                "type": "minecraft:item",
                "name": "minecraft:netherite_ingot",
                "modifier": {"type": "minecraft:set_count", "count": 2},
            }],
        }],
    }))
    wf("data/crimson_pack/tags/block/special_stones.json",
       json.dumps({"values": ["minecraft:granite", "minecraft:diorite", "minecraft:andesite"]}))
    wf("data/crimson_pack/tags/entity_type/targets.json",
       json.dumps({"values": ["minecraft:cow", "minecraft:pig"]}))
    wf("data/crimson_pack/advancement/custom_root.json", json.dumps({
        "criteria": {"manual": {"trigger": "minecraft:impossible"}}
    }))
    wf("data/crimson_pack/predicate/is_day.json", json.dumps({
        "type": "minecraft:time_check",
        "clock": "minecraft:overworld",
        "value": {"min": 0, "max": 12000},
        "period": 24000,
    }))

def start_test_server(target: str, port: int, binary: str = "/home/kenn/projects/crimson/crimson", keep_world: bool = False):
    wdir = HARNESS_DIR / f"srv_{target}"
    if not keep_world:
        if wdir.exists():
            shutil.rmtree(wdir)
        wdir.mkdir(parents=True)
    else:
        wdir.mkdir(parents=True, exist_ok=True)
    install_suite20_datapack(wdir)
    log_f = open(HARNESS_DIR / f"srv_{target}.log", "w")
    if target == "crimson":
        (wdir / "server.properties").write_text(
            f"server-port={port}\nonline-mode=false\ngamemode=survival\ndifficulty=normal\n"
            f"level-seed=42\nview-distance=8\nsimulation-distance=8\nop-permission-level=4\n"
        )
        if not (wdir / "data").exists():
            os.symlink("/home/kenn/projects/crimson/data", wdir / "data")
        proc = subprocess.Popen([binary], cwd=str(wdir),
                                stdout=log_f, stderr=subprocess.STDOUT)
    else:
        (wdir / "eula.txt").write_text("eula=true\n")
        (wdir / "server.properties").write_text(
            f"server-port={port}\nonline-mode=false\nwhite-list=false\nenforce-whitelist=false\n"
            f"enforce-secure-profile=false\ngamemode=survival\ndifficulty=normal\n"
            f"level-seed=42\nview-distance=8\nsimulation-distance=8\nfunction-permission-level=4\n"
            f"op-permission-level=4\n"
        )
        (wdir / "ops.json").write_text(json.dumps([
            {"uuid": offline_uuid("CrimsonTester"), "name": "CrimsonTester", "level": 4, "bypassesPlayerLimit": False},
            {"uuid": offline_uuid("TestPlayerA"), "name": "TestPlayerA", "level": 4, "bypassesPlayerLimit": False},
            {"uuid": offline_uuid("TestPlayerB"), "name": "TestPlayerB", "level": 4, "bypassesPlayerLimit": False},
        ]))
        proc = subprocess.Popen(
            [str(JDK25 / "java"), "-Xmx2G", "-jar", "/home/kenn/projects/crimson/ref/server-26.4.1.jar", "nogui"],
            cwd=str(wdir), stdout=log_f, stderr=subprocess.STDOUT, stdin=subprocess.PIPE,
        )
    assert wait_port(port, 45.0), f"Server {target} failed to open port {port}!"
    time.sleep(1.5)
    return proc, log_f

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["crimson", "vanilla"], default="crimson")
    ap.add_argument("--binary", default="/home/kenn/projects/crimson/crimson")
    ap.add_argument("--suite", choices=["all", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "mp", "restart_write", "restart_verify"], default="all")
    ap.add_argument("--port", type=int, default=25599)
    ap.add_argument("--wayland", default="wayland-2")
    ap.add_argument("--display", default=":1")
    args = ap.parse_args()

    jars = build_classpath()
    agent_jar = compile_agent(jars)
    srv_proc, srv_log = start_test_server(args.target, args.port, args.binary, keep_world=(args.suite == "restart_verify"))

    run_dir = HARNESS_DIR / f"mc_run_{args.target}"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)
    # Pre-seed clean options.txt (pauseOnLostFocus:false, skip tutorial, 800x600 windowed, muted sound!)
    (run_dir / "options.txt").write_text(
        "pauseOnLostFocus:false\ntutorialStep:none\nfullscreen:false\n"
        "overrideWidth:1024\noverrideHeight:768\nrenderDistance:8\n"
        "soundCategory_master:0.0\nonboardAccessibility:false\n"
        "narrator:0\njoinedFirstServer:true\n"
    )
    report_path = HARNESS_DIR / f"report_{args.target}.txt"
    if report_path.exists():
        report_path.unlink()

    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
    if args.wayland:
        env["WAYLAND_DISPLAY"] = args.wayland
    else:
        env.pop("WAYLAND_DISPLAY", None)
    env["DISPLAY"] = args.display
    # Respect caller SDL_VIDEODRIVER (defaults to wayland; use x11 under Xvfb for multi-window offscreen MP)
    env["SDL_VIDEODRIVER"] = os.environ.get("SDL_VIDEODRIVER", "wayland" if args.wayland else "x11")

    if args.suite == "mp":
        sync_dir = HARNESS_DIR / f"mp_sync_{args.target}"
        if sync_dir.exists():
            shutil.rmtree(sync_dir)
        sync_dir.mkdir(parents=True)

        def make_client(username: str, suite_tag: str):
            rdir = HARNESS_DIR / f"mc_run_{args.target}_{username}"
            if rdir.exists():
                shutil.rmtree(rdir)
            rdir.mkdir(parents=True)
            (rdir / "options.txt").write_text(
                "pauseOnLostFocus:false\ntutorialStep:none\nfullscreen:false\n"
                "overrideWidth:720\noverrideHeight:540\nrenderDistance:6\n"
                "soundCategory_master:0.0\nonboardAccessibility:false\n"
                "narrator:0\njoinedFirstServer:true\n"
            )
            rpath = HARNESS_DIR / f"report_{args.target}_{username}.txt"
            if rpath.exists():
                rpath.unlink()
            c = [
                str(JDK25 / "java"), "-Xmx1536M",
                f"-Dcrimson.suite={suite_tag}",
                f"-Dcrimson.mp.sync={sync_dir}",
                f"-javaagent:{agent_jar}={rpath}",
                "-cp", ":".join(jars),
                "net.minecraft.client.main.Main",
                "--username", username,
                "--version", "26.4.1",
                "--gameDir", str(rdir),
                "--assetsDir", str(PRISM_BASE / "assets"),
                "--assetIndex", "36",
                "--uuid", offline_uuid(username),
                "--accessToken", "0",
                "--userType", "legacy",
                "--versionType", "release",
                "--width", "720", "--height", "540",
                "--quickPlayMultiplayer", f"127.0.0.1:{args.port}",
            ]
            return rdir, rpath, HARNESS_DIR / f"mc_stdout_{args.target}_{username}.log", c

        rdirA, rpathA, lpathA, cmdA = make_client("TestPlayerA", "mpA")
        rdirB, rpathB, lpathB, cmdB = make_client("TestPlayerB", "mpB")
        print(f"Launching TWO REAL MC 26.4.1 clients (TestPlayerA + TestPlayerB) against {args.target} on :{args.port}...")
        try:
            with open(lpathA, "w") as lfA, open(lpathB, "w") as lfB:
                pA = subprocess.Popen(cmdA, cwd=str(rdirA), env=env, stdout=lfA, stderr=subprocess.STDOUT)
                time.sleep(2.5)
                pB = subprocess.Popen(cmdB, cwd=str(rdirB), env=env, stdout=lfB, stderr=subprocess.STDOUT)
                t0 = time.time()
                oped = False
                while (pA.poll() is None or pB.poll() is None) and (time.time() - t0) < 240.0:
                    if args.target == "vanilla" and not oped and (time.time() - t0) > 10.0:
                        try:
                            srv_proc.stdin.write(b"op TestPlayerA\nop TestPlayerB\n")
                            srv_proc.stdin.flush()
                            oped = True
                        except Exception:
                            pass
                    time.sleep(0.5)
                for p in (pA, pB):
                    if p.poll() is None:
                        p.terminate()
                        try: p.wait(5)
                        except Exception: p.kill()
        finally:
            srv_proc.terminate()
            try: srv_proc.wait(15)
            except Exception: srv_proc.kill()
            srv_log.close()

        for uname, rpath, rdir, lpath in [("TestPlayerA", rpathA, rdirA, lpathA), ("TestPlayerB", rpathB, rdirB, lpathB)]:
            print(f"\n================ MP REPORT ({uname}) ================")
            if rpath.exists():
                print(rpath.read_text())
            else:
                print(f"NO REPORT FOR {uname}! Last 25 lines:")
                print("\n".join(lpath.read_text().splitlines()[-25:]))
            ll = rdir / "logs/latest.log"
            if ll.exists():
                bad = [ln for ln in ll.read_text().splitlines()
                       if any(k in ln for k in ("DecoderException", "unknown advancement", "Skipping Entity", "Failed to decode", "Wrong location", "Protocol"))]
                print(f"[{uname}] Protocol/decode audit errors: {len(bad)}")
                for b in bad[:10]:
                    print("  !", b[:160])
        return

    cmd = [
        str(JDK25 / "java"),
        "-Xmx2G",
        f"-Dcrimson.suite={args.suite}",
        f"-javaagent:{agent_jar}={report_path}",
        "-cp", ":".join(jars),
        "net.minecraft.client.main.Main",
        "--username", "CrimsonTester",
        "--version", "26.4.1",
        "--gameDir", str(run_dir),
        "--assetsDir", str(PRISM_BASE / "assets"),
        "--assetIndex", "36",
        "--uuid", offline_uuid("CrimsonTester"),
        "--accessToken", "0",
        "--userType", "legacy",
        "--versionType", "release",
        "--width", "1024",
        "--height", "768",
        "--quickPlayMultiplayer", f"127.0.0.1:{args.port}",
    ]
    print(f"Launching REAL MC 26.4.1 client against {args.target} on :{args.port} (WAYLAND_DISPLAY={args.wayland})...")
    mc_log_path = HARNESS_DIR / f"mc_stdout_{args.target}.log"
    try:
        with open(mc_log_path, "w") as lf:
            # For Vanilla, op CrimsonTester once connected
            p = subprocess.Popen(cmd, cwd=str(run_dir), env=env, stdout=lf, stderr=subprocess.STDOUT)
            t0 = time.time()
            oped = False
            while p.poll() is None and (time.time() - t0) < 300.0:
                if args.target == "vanilla" and not oped and (time.time() - t0) > 8.0:
                    try:
                        srv_proc.stdin.write(b"op CrimsonTester\n")
                        srv_proc.stdin.flush()
                        oped = True
                    except Exception:
                        pass
                time.sleep(0.5)
            if p.poll() is None:
                print("Client timed out after 120s, terminating...")
                p.terminate()
                try: p.wait(5)
                except Exception: p.kill()
    finally:
        srv_proc.terminate()
        try: srv_proc.wait(15)
        except Exception: srv_proc.kill()
        srv_log.close()

    print("\n================ HARNESS REPORT ================")
    if report_path.exists():
        print(report_path.read_text())
    else:
        print("NO REPORT GENERATED! Last 40 lines of MC client stdout:")
        print("\n".join(mc_log_path.read_text().splitlines()[-40:]))

    # Scan MC client latest.log for ANY real protocol/decoder/entity/advancement errors or warnings!
    latest_log = run_dir / "logs/latest.log"
    print("================ CLIENT LOG AUDIT ================")
    if latest_log.exists():
        bad = []
        for line in latest_log.read_text().splitlines():
            if any(k in line for k in ("/ERROR]", "DecoderException", "unknown advancement", "Skipping Entity", "Failed to decode", "Wrong location", "Mismatch", "Exception")):
                bad.append(line)
        print(f"Client log errors/warnings matching audit filter: {len(bad)}")
        for b in bad[:25]:
            print("  !", b[:160])
    else:
        print("No latest.log found")

if __name__ == "__main__":
    main()
