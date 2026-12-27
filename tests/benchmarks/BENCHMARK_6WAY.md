# Crimson MC 26.4.1 — 6-Way Competitive Server Benchmark

## Crimson `v2.6.0` Uncontended Performance Update (`--opt=3 --lto=full`)

Fresh uncontended benchmark (`tests/benchmarks/crimson_v260_mixed.json`, `crimson_v260_explore.json`, `stress_v260.json`) on identical hardware (`desktop`, Ryzen 5 5600G, `taskset` 4c/8t server · 2c/4t bots, seed `12345`, `view-distance=10`) with all 5 `v2.6.0` architecture optimizations active (4-thread sharded async I/O pool + cell-aggregated mover batching, O(1) ring-buffer chunk queues + dirty-player tracking, off-thread 4-bit/8-bit section & biome compaction + wire eviction, parallelized `<100 ms` cold startup, and two-level mob spatial index + 4-thread parallel cramming):

### Standard 6-Way Workloads (`v2.6.0`)

| Workload | **Crimson `v2.6.0`** | Crimson `v2.3.0` | Horizon (Rust) | Pumpkin (Rust) | Paper (Java) | Fabric+Lithium | Vanilla Java |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Cold Startup (Fresh / Existing)** | **`0.10 s`** (`51 / 36 ms`) | `2.15 s` | `5.89 s` | `0.62 s` | `14.12 s` | `12.63 s` | `12.71 s` |
| **0 Bots Idle (MSPT / RSS)** | **`0.0 ms` / `92.5 MB`** | `0.0 ms` / `113.7 MB` | `0.0 ms` / `234 MB` | `0.1 ms` / `219 MB` | `0.4 ms` / `1463 MB` | `0.3 ms` / `1369 MB` | `0.4 ms` / `1389 MB` |
| **100 Mixed MSPT (TPS)** | **`2.33 ms` (20.0)** | `3.43 ms` (20.0) | `27.17 ms` (20.0) | `31.59 ms` (20.0) | `40.72 ms` (20.0) | `90.57 ms` (11.0) | `101.20 ms` (9.9) |
| **100 Mixed P99 (wP99)** | **`6.35 ms` (`6.7`)** | `7.52 ms` (`11.8`) | `36.33 ms` | `55.67 ms` | `69.95 ms` | `117.87 ms` | `121.28 ms` |
| **100 Mixed RSS (Mean / Max)** | **`425.5 / 489.9 MB`** | `561.3 / 652.1 MB` | `872 MB` | `710 MB` | `4408 MB` | `3851 MB` | `3876 MB` |
| **100 Mixed Join P50 / Max** | **`20 / 30 ms`** | `20 / 26 ms` | `65 / 862 ms` | `24 / 352 ms` | `107 / 2813 ms` | `136 / 2327 ms` | `136 / 2425 ms` |
| **25 Explore MSPT (TPS)** | **`5.85 ms` (20.0)** | `5.10 ms` (20.0) | `51.80 ms` (19.3) | `65.44 ms` (15.3) | `22.62 ms` (20.0) | `21.88 ms` (20.0) | `25.63 ms` (20.0) |
| **25 Explore Chk/s (`New/s`)** | **`785.9` (`614.3`)** | `808.5` (`625.8`) | `548.4` (`496.6`) | `747.7`* (`672.4`*) | `69.5` (`66.6`) | `178.7` (`181.1`) | `149.8` (`148.0`) |
| **25 Explore RSS (Mean / Max)** | **`946.5 / 1107.1 MB`** | `1124.0 / 1228.0 MB` | `1185 / 1349 MB` | `1038 / 1179 MB` | `4707 / 4940 MB` | `4041 / 4448 MB` | `3989 / 4340 MB` |

### Stress & Torture Suite (`v2.6.0`, `stress_v260.json`)

| Scenario | MSPT (P50 / P99) | TPS | Mean / Max RSS | CPU | Live State (`/crimson profile`) |
|---|---:|---:|---:|---:|---|
| **S1a: 250 Mixed Bots** | **`17.98 ms`** (`16.4 / 46.7`) | **20.0** | **`936.7 / 1141.1 MB`** | 702% | `9,030` chunks · `1,345` mobs |
| **S1b: 500 Mixed Bots** | **`37.24 ms`** (`34.8 / 98.5`) | **20.0** | **`1097.4 / 1280.6 MB`** | 716% | `10,219` chunks · `1,507` mobs (**-55.6% RAM**) |
| **S1c: 750 Mixed Bots** | **`55.25 ms`** (`52.4 / 141.2`) | **18.1** | **`1133.2 / 1315.2 MB`** | 700% | `9,586` chunks · `1,255` mobs (**-58.3% RAM**) |
| **S1c: 1,000 Mixed Bots** | **`88.17 ms`** (`86.1 / 200.9`) | **11.3** | **`1254.4 / 1482.3 MB`** | 638% | **-57.5% RAM** vs `v2.3.0` (`2,953 MB`) |
| **S2: 60 Explore Blitz (22 blk/s)** | **`6.80 ms`** (`5.9 / 32.6`) | **20.0** | **`681.2 / 910.0 MB`** | 700% | `7,359` chunks · `688` mobs (**-55.5% RAM**) |
| **S3: 100 Build Storm (2k blk/s)** | **`4.70 ms`** (`4.5 / 9.5`) | **20.0** | **`272.0 / 272.7 MB`** | 121% | `900` chunks · `250` mobs |
| **S4a: 500 Live AI Mobs** | **`0.34 ms`** (`0.30 / 1.20`) | **20.0** | **`173.6 / 175.4 MB`** | 1% | `mobs=0.26 ms` |
| **S4b: 1,500 Live AI Mobs** | **`1.02 ms`** (`1.04 / 3.12`) | **20.0** | **`175.2 / 175.2 MB`** | 3% | `mobs=0.84 ms` (**2.8× faster** vs `2.90 ms`) |
| **S5: 50 Mixed + 4 Abusers** | **`4.08 ms`** (`3.7 / 10.0`) | **20.0** | **`521.5 / 688.9 MB`** | 694% | `4,167` chunks · `755` mobs · `0` drops |

---

## Crimson `v2.3.0` Uncontended Update (`--opt=3 --lto=full`, All 6 Roadmap Buckets Active)

Fresh uncontended benchmark (`tests/benchmarks/crimson_v230_mixed.json` + `crimson_v230_explore.json`) on identical hardware (`desktop`, Ryzen 5 5600G, 4c/8t server, 2c/4t bots, seed `12345`, `view-distance=10`) with 9-module server refactor, 3-dim chunk eviction, `session.lock`, `SIGTERM` + atomic persistence, Velocity/BungeeCord/RP, `/crimson profile` + `/metrics`, technical redstone, recursive nested components, and full external datapacks active:

| Workload | Crimson `v2.3.0` | Horizon (Rust) | Pumpkin (Rust) | Paper (Java) | Fabric+Lithium | Vanilla Java |
|---|---:|---:|---:|---:|---:|---:|
| **0 Bots Idle (MSPT / RSS)** | **`0.0 ms` / `113.7 MB`** | `0.0 ms` / `234 MB` | `0.1 ms` / `219 MB` | `0.4 ms` / `1463 MB` | `0.3 ms` / `1369 MB` | `0.4 ms` / `1389 MB` |
| **100 Mixed MSPT (TPS)** | **`3.43 ms` (20.0)** | `27.17 ms` (20.0) | `31.59 ms` (20.0) | `40.72 ms` (20.0) | `90.57 ms` (11.0) | `101.20 ms` (9.9) |
| **100 Mixed P99 (wP99)** | **`7.52 ms` (`11.8`)** | `36.33 ms` | `55.67 ms` | `69.95 ms` | `117.87 ms` | `121.28 ms` |
| **100 Mixed RSS (Mean / Max)** | **`561.3 / 652.1 MB`** | `872 MB` | `710 MB` | `4408 MB` | `3851 MB` | `3876 MB` |
| **100 Mixed Join P50 / Max** | **`20 / 26 ms`** | `65 / 862 ms` | `24 / 352 ms` | `107 / 2813 ms` | `136 / 2327 ms` | `136 / 2425 ms` |
| **25 Explore MSPT (TPS)** | **`5.10 ms` (20.0)** | `51.80 ms` (19.3) | `65.44 ms` (15.3) | `22.62 ms` (20.0) | `21.88 ms` (20.0) | `25.63 ms` (20.0) |
| **25 Explore P50 / P99** | **`2.35 / 35.05 ms`** | `51.1 / 67.3 ms` | `65.3 / 92.0 ms` | `21.7 / 74.6 ms` | `19.0 / 100.9 ms` | `23.5 / 69.7 ms` |
| **25 Explore Chk/s (`New/s`)** | **`808.5` (`625.8`)** | `548.4` (`496.6`) | `747.7`* (`672.4`*) | `69.5` (`66.6`) | `178.7` (`181.1`) | `149.8` (`148.0`) |
| **25 Explore RSS (Mean / Max)** | **`1124.0 / 1228.0 MB`** | `1185 / 1349 MB` | `1038 / 1179 MB` | `4707 / 4940 MB` | `4041 / 4448 MB` | `3989 / 4340 MB` |

---


> **36 / 36 runs completed cleanly with `0` bot errors and `0` crashes** across **Crimson (Blood)**, **Horizon (Rust)**, **Pumpkin (Rust)**, **Paper (Java 25)**, **Fabric + Lithium (Java 25)**, and **Official Vanilla MC 26.4.1 (Java 25)**.

## Headline Results (100 Mixed Bots, Protocol 779)

- **MSPT (`100` mixed bots):** Crimson **`4.17 ms`** (`P50 4.23 ms`, `P99 11.22 ms`, `worst P99 17.3 ms`, locked **20.0 TPS**)
  - **`6.5×` faster** than Horizon (Rust) (`27.17 ms`, `20.0` TPS)
  - **`7.6×` faster** than Pumpkin (Rust) (`31.59 ms`, `20.0` TPS)
  - **`9.8×` faster** than Paper (Java 25) (`40.72 ms`, `20.0` TPS)
  - **`21.7×` faster** than Fabric + Lithium (`90.57 ms`, `11.0` TPS)
  - **`24.3×` faster** than Vanilla MC 26.4.1 (`101.20 ms`, `9.9` TPS)
- **Memory (`100` mixed bots):** Crimson **`596 MB`** mean RSS — lowest RAM of ALL 6 servers, beating Pumpkin and Horizon (`872 MB`), **`6.5×`** less RAM than Fabric+Lithium, **`6.5×`** less than Vanilla, and **`7.4×`** less than Paper (`4408 MB`).
- **Binary Footprint:** **`6.7 MB`** single native Blood binary — **`36×`** smaller than Horizon (`241 MB`) and **`36×`** smaller than Pumpkin (`244 MB`).
- **Join Latency (`100` mixed bots):** **`20 ms`** median / **`29 ms`** max across all 100 bots — `0` resent chunks, `0` pullbacks, `0` waited ticks, and highest new chunk delivery (**`206.8` new chunks/s**).
- **Full-Speed Exploration (`25` explore bots):** Crimson holds **20.0 TPS** (`4.18 ms` P50 MSPT, `515.8` new chunks/s — **`7.7×`** Paper, **`3.49×`** Vanilla, **`2.85×`** Fabric+Lithium) with `0` pullbacks, while Horizon (`19.3` TPS) and Pumpkin (`15.3` TPS) both drop below 20 TPS.
- **Vanilla Parity:** **270/270 Real Official MC 26.4.1 Client Tests (Suites 1-15) + 5/5 Cold Server Restart** + **22/22 Dual-Client Multiplayer (42/42 checks)** + **35/35 Security** + **115/115 Exhaustive Diff** + **89/89 Protocol E2E** + **80/80 Release Unit Tests PASS** (0 decode errors), **100.00% 3-dimension Voronoi biome parity**, all 91/91 living mobs, 123/123 item data components, 94/94 Vanilla commands, and native Anvil (.mca) persistence.

## Methodology & Hardware

Matches Horizon's published `server-benchmarks.md` protocol verbatim via `tools/crimson_bench.py`:

| Parameter | Setting |
|---|---|
| **Host CPU** | AMD Ryzen 5 5600G with Radeon Graphics (6c / 12t) |
| **CPU Pinning** | Server: `taskset -c 0-3,6-9` (4c / 8t) · Bots: `taskset -c 4,5,10,11` (2c / 4t) |
| **Bot Client** | Official `horizon-bots` release binary (MC 26.4.1 / Protocol 779) |
| **World Config** | Fresh world per run, `seed=12345`, `view-distance=10`, `simulation-distance=10`, `gamemode=creative`, `difficulty=easy`, `online-mode=false`, `sync-chunk-writes=true` |
| **JVM Flags (Java servers)** | OpenJDK 25 (`java-runtime-epsilon`), `-Xms4g -Xmx4g -Duser.timezone=UTC`, Paper `connection-throttle: -1` |
| **Pass A (`mixed`)** | `0, 10, 25, 50, 100` bots (`60%` walk, `20%` explore @ `4 blk/s`, `20%` idle), staggered join `0.5s/bot`, `15s` warmup + `30s` measure |
| **Pass B (`explore`)** | `25` bots flying outward at full speed (`15s` warmup + `30s` measure) |
| **Telemetry** | Console `tick query` every `5s` (avg / P50 / P95 / P99 / worst P99), `/proc` process-tree RSS & CPU every `1s`, `horizon-bots` `--report` JSON |
| **Isolation** | Uncontended CPU, isolated scratch dirs, benchmark port `25580` |

## Server Footprints

| Server | Language | Build / Version | Artifact Size | 0-Bot Idle RSS | Cold Start |
|---|---|---|---:|---:|---:|
| **Crimson (Blood)** | Blood v0.0.20 | `crimson (v2.2.0, --opt=3 --lto=full, 270 Real-Client + 5 Cold-Restart + 22 MP)` | **6.7 MB** (Single native binary) | 113.9 MB | 2.00s |
| **Horizon (Rust)** | Rust | `MC 26.4.1 (no anticheat)` | **240.9 MB** (horizon-server + engine) | 317.3 MB | 1.65s |
| **Pumpkin (Rust)** | Rust | `0.3.1+26.4.1 (thin-LTO)` | **244.5 MB** (Single native binary) | 96.2 MB | 0.05s |
| **Paper (Java 25)** | Java 25 | `paper-26.4.1-90 (-Xmx4g)` | **53.2 MB** (JAR + JVM) | 2720.5 MB | 9.37s |
| **Fabric + Lithium** | Java 25 | `Fabric 0.20.1 + Lithium 0.27.1` | **62.1 MB** (JAR + Lithium + JVM) | 1732.8 MB | 8.52s |
| **Vanilla MC 26.4.1** | Java 25 | `Official Mojang (-Xmx4g)` | **61.2 MB** (JAR + JVM) | 1789.7 MB | 7.92s |

## Pass A — `mixed` Workload (`0 / 10 / 25 / 50 / 100` Bots)

### 0 Bot (Idle)

| Server | Start | MSPT | P50 | P95 | P99 | wP99 | TPS | CPU% | RSS (Mean / Max) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Crimson (Blood)** | 2.00s | 0.00 | 0.00 | 0.00 | 0.00 | 0.0 | 20.0 | 0.1% | 114 / 114 MB |
| Horizon (Rust) | 1.65s | 0.27 | 0.30 | 0.30 | 0.55 | 1.4 | 20.0 | 0.8% | 317 / 322 MB |
| Pumpkin (Rust) | 0.05s | 0.08 | 0.07 | 0.10 | 0.11 | 0.1 | 20.0 | 1.2% | 96 / 96 MB |
| Paper (Java 25) | 9.37s | 0.35 | 0.30 | 0.38 | 6.38 | 31.4 | 20.0 | 2.5% | 2720 / 2726 MB |
| Fabric + Lithium | 8.52s | 0.22 | 0.20 | 0.33 | 1.58 | 3.7 | 20.0 | 1.1% | 1733 / 1734 MB |
| Vanilla MC 26.4.1 | 7.92s | 0.23 | 0.20 | 0.33 | 3.63 | 13.3 | 20.0 | 1.4% | 1790 / 1790 MB |

### 10 Mixed Bots

| Server | MSPT | P50 | P95 | P99 | wP99 | TPS | CPU% | RSS (Mean / Max) | Chk/s | New/s | Pull/s | Join P50 / Max | Err |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Crimson (Blood)** | 0.43 | 0.42 | 0.70 | 1.30 | 2.7 | 20.0 | 42% | 300 / 345 MB | 66.1 | 25.9 | 0.0 | 20 / 22 ms | 0 |
| Horizon (Rust) | 9.07 | 8.72 | 11.93 | 15.95 | 18.6 | 20.0 | 46% | 563 / 589 MB | 69.5 | 24.6 | 22.6 | 76 / 1322 ms | 0 |
| Pumpkin (Rust) | 7.42 | 6.86 | 10.91 | 15.58 | 18.0 | 20.0 | 57% | 353 / 385 MB | 77.6 | 25.3 | 0.0 | 25 / 347 ms | 0 |
| Paper (Java 25) | 9.58 | 9.25 | 12.50 | 17.80 | 28.7 | 20.0 | 80% | 4027 / 4042 MB | 71.2 | 27.3 | 4.7 | 441 / 2458 ms | 0 |
| Fabric + Lithium | 11.53 | 10.88 | 15.63 | 37.83 | 99.7 | 20.0 | 134% | 3576 / 3584 MB | 62.3 | 25.3 | 20.0 | 169 / 2072 ms | 0 |
| Vanilla MC 26.4.1 | 14.43 | 13.72 | 19.12 | 37.42 | 45.8 | 20.0 | 147% | 3571 / 3601 MB | 77.3 | 31.1 | 0.0 | 216 / 2549 ms | 0 |

### 25 Mixed Bots

| Server | MSPT | P50 | P95 | P99 | wP99 | TPS | CPU% | RSS (Mean / Max) | Chk/s | New/s | Pull/s | Join P50 / Max | Err |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Crimson (Blood)** | 0.82 | 0.78 | 1.18 | 2.02 | 3.5 | 20.0 | 59% | 350 / 400 MB | 167.1 | 65.1 | 0.0 | 20 / 22 ms | 0 |
| Horizon (Rust) | 12.63 | 12.25 | 16.43 | 20.10 | 22.2 | 20.0 | 60% | 634 / 676 MB | 191.1 | 63.8 | 0.0 | 91 / 2970 ms | 0 |
| Pumpkin (Rust) | 11.43 | 10.71 | 16.96 | 21.50 | 25.7 | 20.0 | 89% | 416 / 456 MB | 191.8 | 63.8 | 0.0 | 25 / 347 ms | 0 |
| Paper (Java 25) | 12.72 | 12.47 | 15.92 | 23.30 | 38.5 | 20.0 | 118% | 4067 / 4071 MB | 178.1 | 63.9 | 0.0 | 118 / 2445 ms | 0 |
| Fabric + Lithium | 19.02 | 18.35 | 24.10 | 46.23 | 64.2 | 20.0 | 218% | 3635 / 3694 MB | 150.4 | 55.3 | 78.9 | 130 / 2425 ms | 0 |
| Vanilla MC 26.4.1 | 23.17 | 22.23 | 29.45 | 56.82 | 66.4 | 20.0 | 227% | 3650 / 3720 MB | 180.3 | 63.2 | 9.3 | 146 / 2480 ms | 0 |

### 50 Mixed Bots

| Server | MSPT | P50 | P95 | P99 | wP99 | TPS | CPU% | RSS (Mean / Max) | Chk/s | New/s | Pull/s | Join P50 / Max | Err |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Crimson (Blood)** | 1.72 | 1.68 | 2.65 | 5.62 | 7.5 | 20.0 | 86% | 430 / 504 MB | 318.3 | 113.6 | 0.0 | 20 / 26 ms | 0 |
| Horizon (Rust) | 17.73 | 17.53 | 21.42 | 25.30 | 30.5 | 20.0 | 90% | 727 / 785 MB | 346.6 | 103.4 | 60.0 | 67 / 1845 ms | 0 |
| Pumpkin (Rust) | 17.18 | 16.23 | 25.54 | 32.93 | 41.1 | 20.0 | 136% | 514 / 569 MB | 372.3 | 112.2 | 0.0 | 24 / 352 ms | 0 |
| Paper (Java 25) | 20.03 | 19.73 | 25.13 | 46.10 | 63.1 | 20.0 | 196% | 4273 / 4306 MB | 355.7 | 116.0 | 36.4 | 118 / 2345 ms | 0 |
| Fabric + Lithium | 37.53 | 37.17 | 46.02 | 64.87 | 74.2 | 20.0 | 386% | 3741 / 3795 MB | 336.7 | 109.3 | 78.9 | 109 / 2341 ms | 0 |
| Vanilla MC 26.4.1 | 40.53 | 40.17 | 48.03 | 61.33 | 69.0 | 20.0 | 349% | 3751 / 3805 MB | 359.2 | 103.2 | 39.5 | 112 / 2260 ms | 0 |

### 100 Mixed Bots

| Server | MSPT | P50 | P95 | P99 | wP99 | TPS | CPU% | RSS (Mean / Max) | Chk/s | New/s | Pull/s | Join P50 / Max | Err |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Crimson (Blood)** | 4.17 | 4.23 | 6.68 | 11.22 | 17.3 | 20.0 | 114% | 596 / 696 MB | 625.3 | 206.8 | 0.0 | 20 / 29 ms | 0 |
| Horizon (Rust) | 27.17 | 26.95 | 32.27 | 35.70 | 40.0 | 20.0 | 122% | 872 / 938 MB | 685.1 | 161.8 | 155.9 | 65 / 860 ms | 0 |
| Pumpkin (Rust) | 31.59 | 30.14 | 45.52 | 56.13 | 62.4 | 20.0 | 224% | 705 / 770 MB | 741.2 | 199.3 | 0.0 | 24 / 352 ms | 0 |
| Paper (Java 25) | 40.72 | 39.68 | 52.12 | 69.95 | 78.6 | 20.0 | 370% | 4408 / 4514 MB | 662.7 | 170.5 | 147.7 | 107 / 2813 ms | 0 |
| Fabric + Lithium | 90.57 | 89.70 | 101.43 | 117.87 | 125.1 | 11.0 | 370% | 3851 / 3892 MB | 649.9 | 138.9 | 93.4 | 136 / 2327 ms | 0 |
| Vanilla MC 26.4.1 | 101.20 | 100.55 | 115.88 | 121.28 | 121.3 | 9.9 | 306% | 3876 / 3911 MB | 634.5 | 126.6 | 105.3 | 136 / 2425 ms | 0 |

## Pass B — `explore` Workload (`25` Bots Full-Speed Chunk Generation)

| Server | MSPT | P50 | P95 | P99 | wP99 | TPS | CPU% | RSS (Mean / Max) | Chk/s | New/s | Wait/s | Pull/s | Join P50 / Max | Err |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Crimson (Blood)** | 4.70 | 4.18 | 9.65 | 13.12 | 18.9 | 20.0 | 714% | 1188 / 1230 MB | 666.1 | 515.8 | 101.8 | 0.0 | 20 / 22 ms | 0 |
| Horizon (Rust) | 51.80 | 51.13 | 60.73 | 67.27 | 92.8 | 19.3 | 342% | 1185 / 1349 MB | 548.4 | 496.6 | 5.2 | 127.7 | 78 / 5515 ms | 0 |
| Pumpkin (Rust) | 65.44 | 65.27 | 80.75 | 92.00 | 100.1 | 15.3 | 568% | 1038 / 1178 MB | 747.7 | 672.4 | 0.0 | 0.0 | 25 / 352 ms | 0 |
| Paper (Java 25) | 22.62 | 21.70 | 26.78 | 74.57 | 95.6 | 20.0 | 312% | 4707 / 4940 MB | 69.5 | 66.6 | 94.1 | 189.5 | 105 / 2628 ms | 0 |
| Fabric + Lithium | 21.88 | 19.00 | 36.03 | 100.85 | 218.1 | 20.0 | 442% | 4041 / 4448 MB | 178.7 | 181.1 | 24.3 | 154.9 | 147 / 2415 ms | 0 |
| Vanilla MC 26.4.1 | 25.63 | 23.48 | 37.88 | 69.67 | 130.5 | 20.0 | 455% | 3989 / 4340 MB | 149.8 | 148.0 | 46.2 | 183.0 | 147 / 2493 ms | 0 |

## Crimson Speedup & Efficiency Multiples (at 100 Mixed Bots + 25 Explore)

| Opponent | 10-Bot MSPT | 25-Bot MSPT | 50-Bot MSPT | 100-Bot MSPT | 100-Bot P99 | 100-Bot RSS | 100-Bot Join P50 | 100-Bot Join Max | Explore 25 New/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| vs **Horizon (Rust)** | **21.1×** | **15.4×** | **10.3×** | **6.5×** | **3.2×** | 1.46× | **3.2×** | **29.7×** | 1.04× |
| vs **Pumpkin (Rust)** | **17.3×** | **13.9×** | **10.0×** | **7.6×** | **5.0×** | 1.18× | **1.2×** | **12.1×** | 0.77× |
| vs **Paper (Java 25)** | **22.3×** | **15.5×** | **11.6×** | **9.8×** | **6.2×** | 7.40× | **5.3×** | **97.0×** | 7.74× |
| vs **Fabric + Lithium** | **26.8×** | **23.2×** | **21.8×** | **21.7×** | **10.5×** | 6.47× | **6.8×** | **80.2×** | 2.85× |
| vs **Vanilla MC 26.4.1** | **33.6×** | **28.3×** | **23.6×** | **24.3×** | **10.8×** | 6.51× | **6.8×** | **83.6×** | 3.49× |

## Raw Data & Reproduction

- Raw JSON results: `~/projects/crimson-e2e-harness/bench_results/{crimson_final,horizon,pumpkin,paper,fabric,vanilla}_pass{A,B}.json`
- Interactive HTML dashboard: `~/projects/crimson/benchmark_report.html` (also at `~/projects/crimson-e2e-harness/bench_results/benchmark_report.html`)
- Benchmark runner: `tools/crimson_bench.py`

## Stress Torture Suite (`v2.4.0`)

Beyond the standard `100`-mixed and `25`-explore workloads above, `tests/benchmarks/stress_torture_6way.py` pushes all 6 servers to their breaking points (same hardware & pinning, `RLIMIT_NOFILE=65536`, fresh worlds per run, raw JSONs in `stress_part1*.json`, `stress_part2.json`, `stress_v240_p1.json`, `stress_v240_p2.json`).

### Part 1 — High-Concurrency Scaling & Extreme Exploration (`S1a`, `S1b`, `S1c`, `S2`)

| Scenario | **Crimson `v2.4.0`** | Horizon (Rust) | Pumpkin (Rust) | Paper (Java 25) | Fabric + Lithium | Vanilla 26.4.1 |
|---|---:|---:|---:|---:|---:|---:|
| **`S1a` 250 Mixed — MSPT (TPS)** | **23.02 ms (20.0)** | 135.74 ms (7.4) | 168.23 ms (5.9) | 186.65 ms (5.4) | 66.35 ms (15.1) | Stall (0.0) |
| **`S1a` 250 Mixed — P50 / P99 / RSS** | **20.5 / 76.5 ms · 1.41 GB** | 133.7 / 199.2 ms · 1.41 GB | 167.3 / 257.6 ms · 1.28 GB | 3.7 / 683.3 ms · 5.76 GB | 57.2 / 345.7 ms · 4.85 GB | 4.87 GB |
| **`S1b` 500 Mixed — MSPT (TPS)** | **45.95 ms (20.0)** | 324.26 ms (3.1) | 300.91 ms (3.3) | 238.85 ms (4.2) | — | — |
| **`S1b` 500 Mixed — P50 / P99 / RSS** | **43.4 / 108.2 ms · 1.65 GB** | 276.8 / 1065.2 ms · 1.49 GB | 297.4 / 652.9 ms · 1.89 GB | 7.1 / 1035.9 ms · 6.00 GB | — | — |
| **`S1c` 750 Mixed — MSPT (TPS / RSS)** | **70.03 ms (14.3 · 1.66 GB)** | — | — | — | — | — |
| **`S1c` 1,000 Mixed — MSPT (TPS / RSS)** | **100.78 ms (9.9 · 1.96 GB)** | — | — | — | — | — |
| **`S2` 60 Explore @ 22 blk/s — MSPT (TPS)** | **11.84 ms (20.0)** | 59.36 ms (16.8) | 81.00 ms (12.3) | 22.74 ms (20.0) | 24.34 ms (20.0) | 29.08 ms (20.0) |
| **`S2` 60 Explore — P50 / RSS** | **9.66 ms · 925 MB** | 59.10 ms · 1.11 GB | 81.43 ms · 858 MB | 22.28 ms · 5.39 GB | 22.76 ms · 4.71 GB | 27.18 ms · 4.66 GB |

*Note:* In `v2.4.0`, Crimson's natural mob spawner scales across all online players (spawning **`1,330` live mobs** in `S1a`, **`1,314`** in `S1b`, **`998`** in `S1c`, and **`709`** in `S2`), backed by `O(1)` spatial player/mob/mover hash grids and batched per-player packet flushes.

### Part 2 — Rapid Block Churn, Mob AI Density & Hostile Abuse (`S3`, `S4`, `S5`)

| Scenario | **Crimson `v2.4.0`** | Horizon (Rust) | Pumpkin (Rust) | Paper (Java 25) | Fabric + Lithium | Vanilla 26.4.1 |
|---|---:|---:|---:|---:|---:|---:|
| **`S3` 100 Builders @ 20 blk/s — MSPT (TPS)** | **7.92 ms (20.0)** | 26.62 ms (20.0) | 13.19 ms (20.0) | 66.48 ms (15.0) | 59.52 ms (16.8) | 58.86 ms (17.0) |
| **`S3` 100 Builders — P99 / RSS** | **15.32 ms · 334 MB** | 33.54 ms · 592 MB | 20.15 ms · 486 MB | 241.58 ms · 5.26 GB | 143.74 ms · 4.69 GB | 156.18 ms · 4.46 GB |
| **`S4a` 500 Live Mobs — MSPT (P99 / RSS)** | **0.64 ms (2.38 / 208 MB)** | *0.30 ms*\* | *0.13 ms*\* | 4.94 ms (17.4 / 3.78 GB) | *0.54 ms*\* | *0.62 ms*\* |
| **`S4b` 1,500 Live Mobs — MSPT (P99 / RSS)** | **2.90 ms (7.50 / 204 MB)** | *0.46 ms*\* | *0.15 ms*\* | 22.86 ms (90.5 / 3.76 GB) | — | — |
| **`S5` 50 Mixed + 4 Abusers — MSPT (TPS)** | **7.58 ms (20.0)** | 27.44 ms (20.0) | 36.74 ms (20.0) | 44.50 ms (20.0) | 28.10 ms (20.0) | 35.32 ms (20.0) |
| **`S5` 50 Mixed + 4 Abusers — P99 / RSS** | **21.48 ms · 505 MB** | 36.66 ms · 796 MB | 59.97 ms · 725 MB | 128.38 ms · 5.08 GB | 92.44 ms · 4.52 GB | 134.32 ms · 4.64 GB |

*\*`S4` Caveat:* Horizon, Pumpkin, Fabric, and Vanilla did not grant `/summon` permission to the un-OP'd stress bot (so they ticked 0 summoned mobs). Only **Crimson (`2.90 ms`)** and **Paper (`22.86 ms`)** actually spawned and ticked all 1,500 live mobs (`7.9×` faster on Crimson, `18.5×` less RAM).

### Key `v2.4.0` Improvements Measured
- **`S3` (`100 builders @ 20 blk/s`):** `22.34 ms` -> **`7.92 ms`** (**2.8× faster**; `redstone` dropped `18.74 ms` -> `1.02 ms` via `RK_NONE` early-out).
- **`S5` (`50 mixed + 4 hostile abusers`):** `20.70 ms` (`P99 54.5 ms`) -> **`7.58 ms`** (`P99 21.48 ms`, **2.7× faster**, slow-reader 16 MB outbox eviction + per-tick packet/action rate guard).
- **`S1c` (`750–1,000` mixed bots):** Lifted the 510-player FD ceiling (`RLIMIT_NOFILE=65536`) and replaced `O(M×P)`, `O(M²)`, `O(P²)`, and `O(chunks×P)` loops with `O(1)` spatial hash grids—holding **20.0 TPS at 500 players with 1,314 live Vanilla mobs**.

## Head-to-Head: Crimson `v2.4.0` vs Calcite (Calx)

Direct uncontended head-to-head on identical hardware (`taskset` 4c/8t server · 2c/4t `horizon-bots`, `seed=12345`, `view-distance=10`, `simulation-distance=10`, fresh worlds per run, raw JSON in `calcite_vs_crimson_v240.json`). Calcite tested using official Linux x64 nightly `5067d40c` (2026-12-27, MC 26.4.1, `heartbeat=false`, cached Mojang data).

| Scenario | **Crimson `v2.4.0` (Blood)** | Calcite `5067d40c` (Calx) | Speedup |
|---|---:|---:|---:|
| **Binary Footprint** | **7.0 MB** | 127 MB (`97 MB` + `30 MB` wasmtime) | **18× smaller** |
| **Cold Start** | 1.95 s | **0.30 s** | 6.5× faster (Calcite) |
| **0 Idle — MSPT / P99 / RSS** | **0.00 / 0.00 ms · 108 MB** | 0.75 / 30.9 ms · **103 MB** | 0 ms idle tick |
| **100 Mixed — MSPT (TPS / P99 / RSS)** | **6.06 ms (20.0 · 22.3 ms · 957 MB)** | 64.56 ms (15.5 · 91.7 ms · 1.12 GB) | **10.7× faster** |
| **25 Explore — MSPT (TPS / P99 / RSS)** | **2.72 ms (20.0 · 19.1 ms · 920 MB)** | 38.72 ms (20.0 · 60.7 ms · 952 MB) | **14.2× faster** |
| **25 Explore — 25s Chunks / Join P50** | **34,815 chk · 20 ms** | 28,329 chk · 159 ms | **+23% chunks · 8× join** |
| **250 Mixed — MSPT (TPS / P99 / RSS)** | **15.94 ms (20.0 · 43.7 ms · 1.47 GB)** | 167.98 ms (6.0 · 259.5 ms · 1.83 GB) | **10.5× faster** |
| **500 Mixed — MSPT (TPS / P99 / RSS)** | **39.90 ms (20.0 · 105.3 ms · 1.97 GB)** | 348.88 ms (2.9 · 813.2 ms · 2.39 GB) | **8.7× faster** |
| **60 Explore @ 22 blk/s — MSPT (TPS / RSS)** | **5.14 ms (20.0 · 1.03 GB)** | 65.20 ms (15.3 · 1.09 GB) | **12.7× faster** |
| **100 Builders @ 20 blk/s — MSPT (Edits / RSS)** | **2.06 ms (`24,327` edits · 289 MB)** | 29.62 ms (`22,544` edits · 519 MB) | **14.4× faster** |
| **50 Mixed + 4 Abusers — MSPT (P99 / RSS)** | **2.64 ms (10.5 ms · 693 MB)** | 43.30 ms (63.1 ms · 879 MB) | **16.4× faster** |
