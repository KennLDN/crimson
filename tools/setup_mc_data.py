#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""
Extract local runtime protocol/worldgen data tables into ./data/ and AOT-compile
worldgen density functions & surface rules from a user-supplied official
Minecraft 26.4.1 server JAR.

Crimson distributes zero Mojang code, worldgen rule expressions, or copyrighted
game assets. Run this script once with your own server-26.4.1.jar (requires
JDK 25+ for java/javac and Python 3.10+) before building or running ./crimson.

Usage:
    python3 tools/setup_mc_data.py /path/to/server-26.4.1.jar [--java /path/to/java]
"""
import argparse, json, os, shutil, struct, subprocess, sys, zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

GENERATORS = (
    "gen_anvil_lut.py",
    "gen_blocks_items.py",
    "gen_names.py",
    "gen_registries.py",
    "gen_survival_data.py",
    "gen_simple_luts.py",
    "gen_structure_loot.py",
    "gen_villager_economy.py",
    "gen_classic_templates.py",
    "gen_advancements.py",
    "gen_mob_ai.py",
    "gen_recipes.py",
    "gen_loot_tables.py",
    "gen_struct_data.py",
    "gen_feat_data.py",
    "gen_worldgen_code.py",
)


def resolve_jdk(java_arg):
    java_bin = java_arg or shutil.which("java") or "java"
    java_real = shutil.which(java_bin) or java_bin
    if not os.path.isfile(java_real):
        sys.exit(f"[setup] error: Java binary not found: {java_bin}")
    sibling_javac = os.path.join(os.path.dirname(os.path.realpath(java_real)), "javac")
    if os.path.isfile(sibling_javac):
        javac_bin = sibling_javac
    else:
        javac_bin = shutil.which("javac")
    if not javac_bin or not os.path.isfile(javac_bin):
        sys.exit(
            "[setup] error: javac not found (JDK 25+ is required to compile tools/McDataDumper.java).\n"
            "Pass --java /path/to/jdk25/bin/java or add JDK 25 bin/ to PATH."
        )
    return java_real, javac_bin


def extract_bundler_contents(bundle_jar, dst_inner, libs_dir):
    """Extract inner server JAR and bundled libraries from MC 26.4.1 server.jar."""
    os.makedirs(libs_dir, exist_ok=True)
    with zipfile.ZipFile(bundle_jar) as z:
        names = z.namelist()
        inners = [n for n in names if n.startswith("META-INF/versions/") and n.endswith(".jar")]
        if inners:
            with open(dst_inner, "wb") as f:
                f.write(z.read(inners[0]))
        else:
            shutil.copy2(bundle_jar, dst_inner)

        lib_entries = [n for n in names if n.startswith("META-INF/libraries/") and n.endswith(".jar")]
        extracted = 0
        for entry in lib_entries:
            rel = entry[len("META-INF/libraries/"):]
            out_path = os.path.join(libs_dir, rel)
            if not os.path.isfile(out_path):
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                with open(out_path, "wb") as f:
                    f.write(z.read(entry))
                extracted += 1
        if extracted:
            print(f"[setup] extracted {extracted} bundled library JARs into {libs_dir}")
    return dst_inner


def run_mc_data_dumper(java_bin, javac_bin, inner_jar, libs_dir, ref_dir):
    """Compile and run tools/McDataDumper.java against the user's server JAR."""
    dumper_src = os.path.join(REPO, "tools", "McDataDumper.java")
    build_dir = os.path.join(ref_dir, "dumper_build")
    if os.path.isdir(build_dir):
        shutil.rmtree(build_dir)
    os.makedirs(build_dir, exist_ok=True)

    jars = [inner_jar]
    for root, _, files in os.walk(libs_dir):
        for fn in sorted(files):
            if fn.endswith(".jar"):
                jars.append(os.path.join(root, fn))
    cp = os.pathsep.join(jars)

    try:
        print("[setup] compiling tools/McDataDumper.java...")
        subprocess.run(
            [javac_bin, "-cp", cp, "-d", build_dir, dumper_src],
            cwd=REPO,
            check=True,
        )
        print("[setup] running McDataDumper...")
        subprocess.run(
            [java_bin, "-cp", build_dir + os.pathsep + cp, "McDataDumper", REPO],
            cwd=REPO,
            check=True,
        )
    finally:
        if os.path.isdir(build_dir):
            shutil.rmtree(build_dir)


def compile_terrain_splines(inner_jar, out_bin):
    coord_map = {
        "minecraft:overworld/continents": 0,
        "minecraft:overworld/erosion": 1,
        "minecraft:overworld/ridges": 2,
        "minecraft:overworld/ridges_folded": 3,
    }
    nodes, points = [], []

    def find_spline(obj):
        if isinstance(obj, dict):
            if obj.get("type") == "minecraft:spline":
                return obj["spline"]
            for v in obj.values():
                r = find_spline(v)
                if r is not None:
                    return r
        elif isinstance(obj, list):
            for v in obj:
                r = find_spline(v)
                if r is not None:
                    return r
        return None

    def compile_node(obj):
        if isinstance(obj, (int, float)):
            idx = len(nodes)
            nodes.append((255, 0, 0, float(obj)))
            return idx
        cid = coord_map[obj["coordinate"]]
        pts_spec = obj["points"]
        child_nodes = [compile_node(p["value"]) for p in pts_spec]
        first_pt = len(points)
        for p, cn in zip(pts_spec, child_nodes):
            points.append((float(p["location"]), float(p["derivative"]), cn))
        idx = len(nodes)
        nodes.append((cid, len(pts_spec), first_pt, 0.0))
        return idx

    z = zipfile.ZipFile(inner_jar)
    files = [
        "data/minecraft/worldgen/density_function/overworld/offset.json",
        "data/minecraft/worldgen/density_function/overworld/factor.json",
        "data/minecraft/worldgen/density_function/overworld/jaggedness.json",
        "data/minecraft/worldgen/density_function/overworld_amplified/offset.json",
        "data/minecraft/worldgen/density_function/overworld_amplified/factor.json",
        "data/minecraft/worldgen/density_function/overworld_amplified/jaggedness.json",
    ]
    roots = [compile_node(find_spline(json.loads(z.read(f)))) for f in files]
    buf = bytearray(b"CSPL")
    buf += struct.pack("<II", len(nodes), len(points))
    for r in roots:
        buf += struct.pack("<I", r)
    for (cid, cnt, fpt, cval) in nodes:
        buf += struct.pack("<BBHIf", cid, 0, cnt, fpt, cval)
    for (loc, deriv, vnode) in points:
        buf += struct.pack("<ffI", loc, deriv, vnode)
    os.makedirs(os.path.dirname(out_bin), exist_ok=True)
    with open(out_bin, "wb") as f:
        f.write(buf)
    print(f"[setup] wrote {out_bin} ({len(nodes)} nodes, {len(points)} points)")


def main():
    ap = argparse.ArgumentParser(
        description="Populate local ./data/ tables and AOT worldgen modules from a user-supplied MC 26.4.1 server JAR"
    )
    ap.add_argument("server_jar", help="Path to official Minecraft 26.4.1 server.jar")
    ap.add_argument("--java", default=None, help="Path to Java 25+ binary (JDK with sibling javac)")
    ap.add_argument("--force-reports", action="store_true", help="Re-run official server --reports even if cached")
    args = ap.parse_args()

    java_bin, javac_bin = resolve_jdk(args.java)

    ref_dir = os.path.join(REPO, "ref")
    libs_dir = os.path.join(ref_dir, "libraries")
    os.makedirs(ref_dir, exist_ok=True)
    os.makedirs(os.path.join(REPO, "data", "tables"), exist_ok=True)

    jar_dst = os.path.join(ref_dir, "server-26.4.1.jar")
    if os.path.abspath(args.server_jar) != os.path.abspath(jar_dst):
        shutil.copy2(args.server_jar, jar_dst)
    inner_jar = extract_bundler_contents(jar_dst, os.path.join(ref_dir, "inner-server-26.4.1.jar"), libs_dir)

    gen_dir = os.path.join(ref_dir, "generated")
    blocks_rep = os.path.join(gen_dir, "reports", "blocks.json")
    regs_rep = os.path.join(gen_dir, "reports", "registries.json")
    if args.force_reports or not (os.path.isfile(blocks_rep) and os.path.isfile(regs_rep)):
        print("[setup] running official server data reports generator...")
        subprocess.run(
            [java_bin, "-DbundlerMainClass=net.minecraft.data.Main", "-jar", jar_dst, "--reports", "--output", gen_dir],
            cwd=ref_dir,
            check=True,
        )

    run_mc_data_dumper(java_bin, javac_bin, inner_jar, libs_dir, ref_dir)
    compile_terrain_splines(inner_jar, os.path.join(REPO, "data", "tables", "terrain_splines.bin"))

    for script in GENERATORS:
        sp = os.path.join(REPO, "tools", script)
        print(f"[setup] running tools/{script}...")
        subprocess.run([sys.executable, sp], cwd=REPO, check=True)

    print("[setup] done! All local data/ tables and generated worldgen modules are ready.")
    print("[setup] next: blood build --release --opt=3")


if __name__ == "__main__":
    main()
