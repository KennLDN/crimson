<p align="center">
  <img src="assets/crimson.svg" alt="Crimson: an ultra-performant Minecraft server written in Blood" width="100%">
</p>

<p align="center">
  <strong>Minecraft 26.4.1 (Protocol 779 · DataVersion 5141)</strong> ·
  <strong>6.3 MB Native Binary</strong> · <strong>0.10s Cold Boot</strong> ·
  <strong>Zero GC</strong> ·
  <strong>1:1 Vanilla Parity</strong>
</p>

---

**Crimson** is a ground-up, zero-GC Minecraft 26.4.1 server written in [Blood](https://blood-lang.org) (`~105k LOC`). It compiles to a single **6.3 MB** native binary that cold-boots in **0.10s** (`92 MB` idle RAM) with off-thread I/O writers, multi-threaded chunk generation, lighting, and compression—delivering **20.0 TPS at 500 concurrent players with 1,500+ live mobs** (`1.09 GB` RAM) while matching Official Vanilla Java 26.4.1 across worldgen, redstone, mobs, commands, and Anvil persistence.

## Performance at a Glance (7-Way Benchmark)

Benchmarked uncontended on identical hardware (Ryzen 5 5600G, `taskset` 4c/8t server · 2c/4t bots, `seed=12345`, `view-distance=10`, official `horizon-bots` Protocol 779). Full methodology and raw JSON logs in [`tests/benchmarks/BENCHMARK_6WAY.md`](tests/benchmarks/BENCHMARK_6WAY.md).

### Standard 7-Way Benchmark

| Workload | **Crimson (Blood)** | Calcite (Calx) | Horizon (Rust) | Pumpkin (Rust) | Paper (Java 25) | Fabric + Lithium | Vanilla 26.4.1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Binary / Cold Boot / Idle RAM** | **6.3 MB · 0.10s · 92.5 MB** | 127 MB · — · 103 MB | 241 MB · 5.89s · 234 MB | 245 MB · 0.62s · 219 MB | 53 MB* · 14.1s · 1.46 GB | 62 MB* · 12.6s · 1.37 GB | 61 MB* · 12.7s · 1.39 GB |
| **100 Mixed — MSPT (TPS)** | **2.33 ms (20.0)** | 64.56 ms (15.5)‡ | 27.17 ms (20.0) | 31.59 ms (20.0) | 40.72 ms (20.0) | 90.57 ms (11.0) | 101.20 ms (9.9) |
| **100 Mixed — P99 / RAM** | **6.35 ms · 426 MB** | 91.7 ms · 1.12 GB‡ | 35.7 ms · 872 MB | 56.1 ms · 705 MB | 70.0 ms · 4.4 GB | 117.9 ms · 3.9 GB | 121.3 ms · 3.9 GB |
| **100 Mixed — Join P50 / Max** | **20 / 30 ms** | 159 / 444 ms‡ | 65 / 860 ms | 24 / 352 ms | 107 / 2813 ms | 136 / 2327 ms | 136 / 2425 ms |
| **25 Explore — MSPT (TPS)** | **2.72 ms (20.0)**‡ | 38.72 ms (20.0)‡ | 51.80 ms (19.3) | 65.44 ms (15.3) | 22.62 ms (20.0) | 21.88 ms (20.0) | 25.63 ms (20.0) |
| **25 Explore — Chunks/s** | **1,393 /s**‡ | 1,133 /s‡ | 548 /s | 748 /s† | 70 /s | 179 /s | 150 /s |

### 7-Way Stress Torture Suite (`v2.6.0`)

| Torture Scenario | **Crimson `v2.6.0`** | Calcite (Calx) | Horizon (Rust) | Pumpkin (Rust) | Paper (Java 25) | Fabric + Lithium | Vanilla 26.4.1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **250 Mixed Bots** | **17.98 ms (20.0 · 937 MB)** | 167.98 ms (6.0) | 135.74 ms (7.4) | 168.23 ms (5.9) | 186.65 ms (5.4) | 66.35 ms (15.1) | Stall (0.0) |
| **500 Mixed Bots** | **37.24 ms (20.0 · 1.10 GB)** | 348.88 ms (2.9) | 324.26 ms (3.1) | 300.91 ms (3.3) | 238.85 ms (4.2) | — | — |
| **750 / 1,000 Mixed Ceiling** | **55.25 (18.1) / 88.17 (11.3)** | — | — | — | — | — | — |
| **60 Explore Blitz (22 blk/s)** | **6.80 ms (20.0 · 681 MB)** | 65.20 ms (15.3) | 59.36 ms (16.8) | 81.00 ms (12.3) | 22.74 ms (20.0) | 24.34 ms (20.0) | 29.08 ms (20.0) |
| **100 Builders @ 20 blk/s** | **4.70 ms (20.0 · 272 MB)** | 29.62 ms (20.0) | 26.62 ms (20.0) | 13.19 ms (20.0) | 66.48 ms (15.0) | 59.52 ms (16.8) | 58.86 ms (17.0) |
| **1,500 Live Mobs (AI)** | **1.02 ms (20.0 · 175 MB)** | —§ | —§ | —§ | 22.86 ms (20.0) | —§ | —§ |
| **50 Mixed + 4 Hostile Flooders** | **4.08 ms (20.0 · 522 MB)** | 43.30 ms (20.0) | 27.44 ms (20.0) | 36.74 ms (20.0) | 44.50 ms (20.0) | 28.10 ms (20.0) | 35.32 ms (20.0) |

<sub>*Java JARs exclude the OpenJDK 25 runtime (~300 MB). †Pumpkin omits full 26.4.1 structures/aquifers/3D noise caves and drops to 15.3 TPS. ‡Calcite (`5067d40c`, 2026-12-27 nightly) was benchmarked head-to-head against Crimson `v2.4.0` (`--join-every 0.1` for 100 mixed where Crimson scored `6.06 ms` / `20.0 TPS` / `957 MB`, and `25_explore` where Crimson delivered `34,815` vs `28,329` chunks in 25s at `2.72 ms` vs `38.72 ms`). §In `S4`, only Crimson (`1.02 ms`) and Paper (`22.86 ms`) executed bot `/summon` and ticked 1,500 live mobs.</sub>

---

## Quick Start

Requires the [Blood](https://blood-lang.org) toolchain (`v0.0.20+`), **JDK 25+** (`java`/`javac`), and **Python 3.10+**.

```bash
# 1. Extract local gitignored data/ tables & AOT-compile worldgen density/surface rules from your own Minecraft 26.4.1 server.jar
#    (Crimson distributes zero Mojang code, worldgen rule expressions, or copyrighted game assets.)
python3 tools/setup_mc_data.py /path/to/server-26.4.1.jar

# 2. Build native release binary (full LTO, ~6.3 MB)
blood build --release --opt=3 --lto=full

# 3. Run server (reads server.properties, writes Anvil world/)
./crimson

# Run behind the Zero-Downtime Gate (clients stay connected across /crimson restart & crashes)
./crimson --gate

# Headless parallel chunk pregenerator (e.g. ±512 blocks = 4,225 full Vanilla chunks in ~15.5s, 307 MB RSS)
./crimson --pregen 512 --threads 12

# Run release unit test suite (85/85 tests)
blood test --release
```

### Key `server.properties` Options

| Property | Values / Example | Description |
|---|---|---|
| `level-type` | `normal`, `amplified`, `large_biomes`, `flat` | 1:1 Official MC 26.4.1 world generation presets |
| `level-seed` | `12345` | 64-bit world seed (integer or Java `String.hashCode`) |
| `view-distance` | `10` | Chunk view & simulation radius |
| `online-mode` | `true` / `false` | Mojang RSA + AES-128-CFB8 auth & `enforce-secure-profile` |
| `proxy-mode` | `none`, `velocity`, `bungeecord` | Velocity Modern Forwarding (HMAC-SHA256) & BungeeCord IP forwarding |
| `resource-pack` | `https://...` + `resource-pack-sha1` | Server resource pack push during Configuration/Play |
| `metrics-port` | `9100` | Lightweight Prometheus `/metrics` HTTP endpoint (`0` = off) |

In-game or console profiling: run `/crimson profile` for a live Spark-style per-system tick breakdown (`chunks`, `mobs`, `redstone`, `entities`, `lighting`, `net`, P99, loaded chunks, and mob count).

---

## Feature Highlights

### Worldgen & Lighting
- **100.00% 3-Dimension Voronoi Biome Parity** across Overworld, Nether, and End (0 biome diffs vs Official Vanilla Java 26.4.1).
- **All 4 Vanilla World Types:** `normal`, `amplified` (exact Vanilla Hermite splines up to `Y=268`), `large_biomes` (4× zoomed climate noises), and `flat` (`Y=-64..-61`, `is_flat=true`, `sea_level=-63`).
- **Full 3D Density Functions & Aquifers:** Cheese/spaghetti/noodle caves, ore veins, surface rules, 15+ Jigsaw & Classic structure types (Villages, Ancient Cities, Trial Chambers, Strongholds, Fortresses, Bastions, End Cities), and 70/70 official structure loot tables.
- **Off-Thread Worker Pool:** Parallel terrain, structure decoration, cross-chunk BFS sky+block lighting, and zlib wire encoding—zero main-thread stalls.

### Gameplay, Mobs & Technical Mechanics
- **91 / 91 Living Mobs** with dedicated brains, A* wall-routing, genetics (Panda, Horse, Axolotl, Wolf, Frog, Fox, Sheep, Cat, Tropical Fish), raids, Warden vibrations, and Ender Dragon / Wither boss fights.
- **Technical Redstone & Physics:** Sub-tick wire/repeater/comparator/observer/piston/slime-block/crafter/copper-bulb/sculk-sensor updates, fluid currents, full minecart rail physics, entity cramming, and exact Vanilla Armor/Toughness/EPF/Crit/Sweeping combat.
- **Complete Protocol 779 Surface:** **123 / 123** item data components, **94 / 94** Vanilla commands (Brigadier tree + `/execute`, `/data`, `/item`, `/loot`, `/schedule`, `/return`, `/attribute`), **1,919 / 1,919** advancements with all 51 triggers, crafting/smelting/brewing/enchanting/villager trading.

### Performance Architecture (`v2.6.0`)
- **4-Thread Sharded Async Network I/O Pool (`io_pool.blood`):** Non-blocking socket writes, FIFO AES-128-CFB8 encryption, deferred safe `close_fd`, shared per-tick packet pre-encoding, and `32×32` cell-aggregated mover batching.
- **Compacted Chunk Sections & O(1) Ring Queues:** Off-thread 4-bit (`2 KB`, ≤16 states) and 8-bit (`4 KB`, ≤256 states) section compaction + quart biome compaction + idle `wire_cache` eviction cut 500–1,000 bot RAM by **55–58%** (`2.47 GB` → `1.10 GB` at 500 bots, `946 MB` at 25 explore).
- **Sub-100ms Cold Startup (`50.7 ms` fresh / `35.6 ms` existing):** Parallelized data table & worldgen pipeline loaders, early `level.dat` seed resolution, cloned background pipeline tables, and async spawn warm-up.
- **Two-Level Mob Spatial Index & Parallel Cramming:** `16×16` fine + `128×128` coarse player lookup, `32×32` cell-aggregated mob broadcasts, and 4-thread parallel cramming repulsion (**`1.02 ms` for 1,500 live AI mobs**, `3%` CPU).

### Platform & Ecosystem (`v2.5.0`)
- **Plugin API (native `.so` and sandboxed `.wasm`):** Write plugins in Blood, C, Rust or anything that builds a shared library or WASM. ABI v2 (`plugins/crimson_plugin.h`) adds bulk section edits, background chunk loading, player state, block registries and click events. `/crimson plugins list|load|reload|unload` works without a restart, and world access needs the owner's approval in `plugins/<id>.permissions.toml`. Guide: [docs/PLUGINS.md](docs/PLUGINS.md). Example: [crimson-worldedit](https://git.kenn.to/kenn/crimson-worldedit).
- **Zero-Downtime Restart & Crash-Surviving Gate (`./crimson --gate`):** Holds MC 26.4.1 TCP connections across graceful `/crimson restart` and hard `kill -9` backend crashes via Protocol 779 Configuration Re-entry (`CB 121` → `CB 4` keep-alives → seamless re-attach).
- **Parallel Headless Chunk Pregenerator (`--pregen` / `/crimson pregen`):** Multi-threaded terrain, 3×3 structure decoration, lighting, and atomic region-batched `.mca` writes at **272.3 full Vanilla chunks/s** (`4,225` chunks in `15.5s`, flat `306.9 MB` peak RSS).

### Production SMP, Persistence & Datapacks
- **1:1 Official Vanilla 26.4.1 Anvil Persistence:** Bidirectional `.mca`, `level.dat`, and `playerdata/<uuid>.dat` compatibility verified directly against Mojang's `server-26.4.1.jar` (`0` load errors in both directions), plus `session.lock` and graceful `SIGTERM`/`SIGINT` flush.
- **Datapacks:** Loads custom functions (`#minecraft:load` / `#minecraft:tick`), tags, recipes, loot tables, advancements, and predicates from `world/datapacks/`.
- **Hardened Networking:** Per-client outbox/inbox caps (evicts slow readers), per-tick packet & action rate guards, strict reach/bounds/slot validation, and mutation-fuzzed Protocol 779 + NBT decoders.

---

## Verification

| Suite | Result | What It Verifies |
|---|---:|---|
| **Release Unit Tests (`blood test --release`)** | **85 / 85 PASS** | Noise, density, biomes, presets, redstone, NBT, packets, WASM, permissions |
| **Plugin API + Zero-Downtime Gate** | **22 / 22 PASS** | Events + WASM sandbox + hot-reload (`8/8`), ABI v2 (`8/8`), the examples in `docs/PLUGINS.md` (`1/1`), Gate restart & `kill -9` (`5/5`) |
| **Bidirectional Vanilla 26.4.1 World Round-Trip** | **100% PASS** | Crimson ↔ Mojang `server-26.4.1.jar` `.mca` / `level.dat` / `playerdata` (`0` errors) |
| **Real MC 26.4.1 Client Harness (Suites 1–15)** | **270 / 270 PASS** | Live official Minecraft 26.4.1 client gameplay, UI, combat, physics, audio |
| **Dual-Client Multiplayer + Cold Restart** | **27 / 27 PASS** | Two live clients interacting + `.mca` / `playerdata` / `level.dat` restart |
| **Security & Anti-Exploit Suite** | **35 / 35 PASS** | Reach, illegal clicks, packet floods, malformed VarInts/NBT, spoofed state |
| **World-Type 1:1 Vanilla Diff** | **100.00% Biomes** | `flat` 100.00% blocks · `large_biomes` 99.96% · `amplified` 99.31% vs Mojang JAR |
| **Protocol 779 E2E + Vanilla Diff + SMP** | **204+ PASS** | 89 E2E + 115 Vanilla diff + Velocity/Bungee/ResourcePack/Prometheus/Fuzz |

---

## Repository Layout

```text
crimson/
├── assets/             # Project artwork (crimson.svg)
├── csrc/               # Thin POSIX C bridge (dlopen, Gate spawn/reap)
├── docs/               # Plugin guide
├── plugins/            # Plugin ABI header (`crimson_plugin.h`) + samples in Blood, C and WASM
├── src/
│   ├── main.blood      # Entrypoint (--gate, --pregen, server)
│   ├── config.blood    # server.properties parser & level-type presets
│   ├── server/         # Main loop, packet dispatch, chunks, mobs, redstone, commands, HTTP/RCON
│   ├── net/            # Protocol 779 framing, VarInt/NBT, auth, encryption, query, SLP
│   ├── worldgen/       # 3D density, aquifers, amplified splines, biomes, structures, loot tables
│   ├── lighting/       # Parallel cross-chunk BFS skylight & blocklight engine
│   ├── mobs/           # 91-mob AI brains, A* pathfinding, mob attributes
│   ├── gameplay/       # Combat, survival, crafting, smelting, brewing, redstone, datapacks
│   └── persist/        # Anvil .mca regions, level.dat, playerdata, NBT codec
├── pkgs/               # Runtime data loaders & gameplay crates (blocks, entities, items, recipes, mobs)
├── tests/
│   ├── benchmarks/     # 7-way benchmark & torture suites + full reports
│   ├── e2e/            # Protocol 779 E2E, world-type diff, SMP, fuzzing, soak tests
│   └── client_harness/ # Automated real MC 26.4.1 client test harness
└── tools/              # Codegen & benchmark helper scripts
```

---

## License

Copyright 2026 **Kenn** (`matt@kenn.pro`).

Licensed under the **Apache License, Version 2.0** — see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE) for details.

> **Disclaimer:** Minecraft is a trademark of Mojang Synergies AB. Crimson is an independent, clean-room server implementation written from scratch in Blood and is not affiliated with, endorsed by, or approved by Mojang Synergies AB or Microsoft Corporation. No Mojang source code or copyrighted game assets are distributed in this repository.
