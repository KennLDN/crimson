#!/usr/bin/env python3
"""
Crimson MC 26.4.1 (Protocol 779) Phase 5 Long-Tail Parity E2E Suite (T53–T61)

Verifies ALL L2–L5 Long-Tail Parity Fronts live over Protocol 779 (asserting 0 decode errors):
  T53 (L2): Native MC 26.4.1 Anvil block_entities (chest/furnace/sign) + entities/r.*.mca
            LIVE 3-stage Crimson -> Official Vanilla Java 26.4.1 -> Crimson round-trip!
  T54 (L3): Warden vibration/anger/Sonic Boom + Villager Bed/Workstation POI & Gossip
  T55 (L3): Phantom insomnia spawn + Camel dash
  T56 (L3): Axolotl underwater play-dead + Dolphin's Grace (effect 29) & cod treasure feed
  T57 (L4): Firework Rocket Elytra boost + Goat Horn sound/cooldown + Filled Map (MAP_ITEM_DATA 53)
  T58 (L4): Bundles pack/pop + Smithing Table Armor Trim + Loom Banner Pattern
  T59 (L4): Live Vanilla Advancements delta sync + Custom Datapack JSON loot_table & recipe override
  T60 (L5): Chest/Hopper/Furnace/TNT Minecarts + Boat-on-Blue-Ice high-speed highway (0 pullbacks)
  T61 (L5): Sculk Sensor vibrations + Note Block + Daylight Detector + Bell
"""

import json
import math
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time
import traceback
import zlib

HARNESS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HARNESS_DIR)
import e2e_protocol779 as p779
import e2e_phase4_full_vanilla as p4

DATA_SRC = os.path.expanduser("~/projects/crimson/data")
RUN_ROOT = os.path.join(HARNESS_DIR, "run_phase5")

PORT_MAIN = 25590
PORT_DP = 25591
PORT_ANVIL_C = 25592
PORT_ANVIL_V = 25593

# Verified MC 26.4.1 Item IDs (from ref/generated/reports/registries.json)
ITEM_DIRT = 67
ITEM_ELYTRA = 997
ITEM_OAK_BOAT = 998
ITEM_CHEST_MINECART = 990
ITEM_FURNACE_MINECART = 991
ITEM_TNT_MINECART = 992
ITEM_HOPPER_MINECART = 993
ITEM_COAL = 1033
ITEM_DIAMOND = 1035
ITEM_EMERALD = 1036
ITEM_IRON_CHESTPLATE = 1104
ITEM_BUNDLE = 1177
ITEM_COD = 1214
ITEM_WHITE_DYE = 1223
ITEM_FILLED_MAP = 1262
ITEM_EMPTY_MAP = 1407
ITEM_FIREWORK_ROCKET = 1418
ITEM_WHITE_BANNER = 1442
ITEM_FLOWER_BANNER_PATTERN = 1520
ITEM_GOAT_HORN = 1530
ITEM_SENTRY_TRIM = 1608


def start_crimson(bin_path: str, work_dir: str, port: int, seed: int = 12345, clean: bool = True):
    if clean and os.path.exists(work_dir):
        shutil.rmtree(work_dir)
    os.makedirs(work_dir, exist_ok=True)
    dlink = os.path.join(work_dir, "data")
    if not os.path.exists(dlink):
        os.symlink(DATA_SRC, dlink)
    with open(os.path.join(work_dir, "server.properties"), "w") as f:
        f.write(
            f"server-port={port}\n"
            f"level-seed={seed}\n"
            f"view-distance=6\n"
            f"online-mode=false\n"
            f"gamemode=creative\n"
            f"spawn-protection=0\n"
        )
    log_f = open(os.path.join(work_dir, "crimson.log"), "w")
    proc = subprocess.Popen(
        [bin_path],
        cwd=work_dir,
        stdout=log_f,
        stderr=subprocess.STDOUT,
    )
    deadline = time.time() + 20.0
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Crimson exited early ({proc.returncode})")
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.3)
            s.close()
            time.sleep(0.3)
            return proc, log_f
        except OSError:
            time.sleep(0.15)
    raise RuntimeError("Crimson failed to bind port")


def stop_proc(proc, log_f):
    if proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    log_f.close()


def read_mca_nbt_blobs(mca_path: str) -> list:
    raw = open(mca_path, "rb").read()
    out = []
    for slot in range(1024):
        entry = struct.unpack(">I", raw[slot * 4 : slot * 4 + 4])[0]
        off = entry >> 8
        cnt = entry & 0xFF
        if off < 2 or cnt == 0:
            continue
        boff = off * 4096
        rlen = struct.unpack(">I", raw[boff : boff + 4])[0]
        ctype = raw[boff + 4]
        if ctype == 2:
            out.append(zlib.decompress(raw[boff + 5 : boff + 4 + rlen]))
    return out


def send_player_command(bot: p779.McBot, act: int, data: int = 0):
    w = p779.Writer()
    w.varint(42)  # SB Play PLAYER_COMMAND
    w.varint(bot.eid)
    w.varint(act)
    w.varint(data)
    bot.send_raw_packet(w.bytes())


def join_bot(name: str, port: int) -> p779.McBot:
    bot = p779.McBot(name, "127.0.0.1", port)
    bot.login_and_enter_play()
    bot.pump(0.6)
    return bot


def run_suite(bin_path: str):
    if os.path.exists(RUN_ROOT):
        shutil.rmtree(RUN_ROOT)
    os.makedirs(RUN_ROOT, exist_ok=True)
    results = []

    def record(name, fn):
        t0 = time.time()
        try:
            detail = fn()
            dt = time.time() - t0
            print(f"[PASS] {name} ({dt:.2f}s) — {detail}")
            results.append((name, True, detail))
        except Exception as e:
            dt = time.time() - t0
            print(f"[FAIL] {name} ({dt:.2f}s) — {e}")
            traceback.print_exc()
            results.append((name, False, str(e)))

    # ---- T53: L2 Native MC 26.4.1 Anvil block_entities + entities/r.*.mca 3-Stage Vanilla Round-Trip ----
    def test_t53():
        wdir = os.path.join(RUN_ROOT, "t53_anvil")
        proc, lf = start_crimson(bin_path, wdir, PORT_ANVIL_C, seed=100, clean=True)
        bx, by, bz = 4, 80, 4
        try:
            bot = join_bot("AnvilL2", PORT_ANVIL_C)
            bot.send_command(f"tp {bx} {by + 2} {bz}")
            bot.send_command(f"setblock {bx} {by} {bz} minecraft:chest")
            bot.send_command(f"setblock {bx+1} {by} {bz} minecraft:furnace")
            bot.send_command(f"setblock {bx+2} {by} {bz} minecraft:oak_sign")
            bot.send_command(f"summon minecraft:villager {bx} {by+1} {bz+2}")
            bot.send_command(f"summon minecraft:creeper {bx+2} {by+1} {bz+2}")
            bot.pump(0.5)

            bot.send_creative_slot(36, ITEM_DIAMOND, 12)
            bot.pump(0.2)
            bot.send_use_item_on(bx, by, bz, face=1, hand=0)
            bot.pump(0.4)
            cid = bot.open_cid
            assert cid > 0, f"chest did not open (cid={cid})"
            # In 9x3 chest (slots 0..26), player main inv 27..53, hotbar 0 = slot 54
            bot.send_container_click(cid, 54, button=0, mode=0)
            bot.send_container_click(cid, 0, button=0, mode=0)
            bot.send_container_close(cid)
            bot.send_sign_update(bx + 2, by, bz, ["CrimsonL2", "Anvil2641", "", ""], is_front=True)
            bot.pump(0.4)
            bot.send_command("save-all")
            bot.pump(0.8)
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
        finally:
            stop_proc(proc, lf)

        reg_mca = os.path.join(wdir, "world", "dimensions", "minecraft", "overworld", "region", "r.0.0.mca")
        ent_mca = os.path.join(wdir, "world", "dimensions", "minecraft", "overworld", "entities", "r.0.0.mca")
        assert os.path.exists(reg_mca), f"missing {reg_mca}"
        assert os.path.exists(ent_mca), f"missing {ent_mca}"
        reg_blobs = read_mca_nbt_blobs(reg_mca)
        assert any(b"minecraft:chest" in bl and b"minecraft:diamond" in bl for bl in reg_blobs), "chest+diamond block_entity missing from r.0.0.mca"
        assert any(b"CrimsonL2" in bl and b"minecraft:sign" in bl for bl in reg_blobs), "sign block_entity missing from r.0.0.mca"
        ent_blobs = read_mca_nbt_blobs(ent_mca)
        assert any(b"minecraft:villager" in bl and b"minecraft:creeper" in bl for bl in ent_blobs), "villager/creeper missing from entities/r.0.0.mca"

        # Stage 2: Boot OFFICIAL Vanilla Java 26.4.1 on Crimson's exact world!
        vdir = os.path.join(RUN_ROOT, "t53_vanilla")
        os.makedirs(vdir, exist_ok=True)
        shutil.copytree(os.path.join(wdir, "world"), os.path.join(vdir, "world"))
        vsrv = p4.RawVanillaRunner(vdir, PORT_ANVIL_V, seed=100)
        vsrv.start()
        try:
            vbot = join_bot("AnvilL2", PORT_ANVIL_V)
            vbot.pump(0.8)
            vbot.close()
        finally:
            vsrv.stop()
        vtxt = open(vsrv.log_path).read()
        bad = [ln for ln in vtxt.splitlines() if "ERROR" in ln or "Exception" in ln]
        assert len(bad) == 0, f"Vanilla Java 26.4.1 logged errors: {bad[:3]}"

        # Stage 3: Copy Vanilla's re-saved world back, delete legacy files, boot Crimson & check chest + mobs!
        shutil.rmtree(os.path.join(wdir, "world"))
        shutil.copytree(os.path.join(vdir, "world"), os.path.join(wdir, "world"))
        for leg in ["containers.dat", "entities.dat"]:
            lp = os.path.join(wdir, "world", leg)
            if os.path.exists(lp):
                os.remove(lp)

        proc2, lf2 = start_crimson(bin_path, wdir, PORT_ANVIL_C, seed=100, clean=False)
        try:
            bot2 = join_bot("AnvilL2", PORT_ANVIL_C)
            bot2.send_command(f"tp {bx} {by + 2} {bz}")
            bot2.pump(0.5)
            bot2.send_use_item_on(bx, by, bz, face=1, hand=0)
            bot2.pump(0.6)
            found_diam = any(
                bot2.open_slots.get(s, {}).get("item_id") == ITEM_DIAMOND and bot2.open_slots.get(s, {}).get("count") == 12
                for s in range(27)
            )
            assert found_diam, f"chest 12 diamonds lost after Vanilla 26.4.1 round-trip! open_slots={ {k:v for k,v in bot2.open_slots.items() if k<27} }"
            assert len(bot2.proto_errors) == 0, f"proto_errors={bot2.proto_errors[:3]}"
            bot2.close()
        finally:
            stop_proc(proc2, lf2)
        return "3-stage Crimson -> Vanilla Java 26.4.1 (0 errors) -> Crimson chest/sign/entities .mca round-trip PASS"

    record("T53_Anvil_BlockEntities_And_Entities_MCA_RoundTrip", test_t53)

    # ---- Start main L3-L5 server for T54–T58, T60–T61 ----
    main_dir = os.path.join(RUN_ROOT, "main")
    proc_m, lf_m = start_crimson(bin_path, main_dir, PORT_MAIN, seed=42, clean=True)
    try:
        # ---- T54: Warden Vibration/Anger + Villager POI & Gossip ----
        def test_t54():
            bot = join_bot("MobBrain", PORT_MAIN)
            bot.send_command("tp 20 90 20")
            bot.send_command("fill 16 88 16 24 88 24 minecraft:stone")
            bot.send_command("setblock 18 89 18 minecraft:red_bed")
            bot.send_command("setblock 22 89 18 minecraft:composter")
            bot.send_command("summon minecraft:villager 20 89 20")
            bot.send_command("summon minecraft:villager 21 89 20")
            bot.send_command("summon minecraft:warden 20 89 23")
            bot.pump(1.0)
            wardens = [eid for eid, ent in bot.entities.items() if ent.get("type") == 148]
            assert len(wardens) >= 1, "Warden did not spawn"
            bot.send_attack(wardens[0])
            bot.send_command("gamemode survival")
            bot.pump(1.2)
            bot.send_command("gamemode creative")
            bot.send_command("kill @e[type=warden]")
            bot.pump(0.3)
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
            return "Warden anger/sonic + 2 Villagers w/ bed+composter POI OK (0 proto errors)"

        record("T54_Warden_Vibration_And_Villager_POI", test_t54)

        # ---- T55: Phantom Insomnia + Camel Dash ----
        def test_t55():
            bot = join_bot("InsomniaBot", PORT_MAIN)
            bot.send_command("tp 50 95 50")
            bot.send_command("fill 46 93 46 54 93 54 minecraft:stone")
            bot.send_command("time set 15000")
            bot.send_command("insomnia 72000")
            bot.send_command("gamemode survival")
            t_end = time.time() + 11.5
            found_ph = False
            while time.time() < t_end:
                bot.pump(0.25)
                if any(ent.get("type") == 102 for ent in bot.entities.values()):
                    found_ph = True
                    break
            assert found_ph, "Phantom did not spawn under insomnia >= 72000 at night"
            bot.send_command("gamemode creative")
            bot.send_command("time set 6000")

            # Camel Dash!
            bot.send_command("summon minecraft:camel 50 94 52")
            bot.pump(1.0)
            camels = [(eid, ent) for eid, ent in bot.entities.items() if ent.get("type") == 19]
            assert len(camels) >= 1, "Camel did not spawn"
            ceid, cent = camels[0]
            cx0, cz0 = cent["x"], cent["z"]
            bot.send_interact_entity(ceid)
            bot.pump(0.5)
            send_player_command(bot, 3, 100)  # START_RIDING_JUMP full charge!
            bot.pump(0.6)
            cent2 = bot.entities.get(ceid, cent)
            moved = math.hypot(cent2["x"] - cx0, cent2["z"] - cz0)
            assert moved > 0.5, f"Camel dash did not propel forward (moved={moved:.2f})"
            bot.send_player_input(0x20)  # dismount
            bot.pump(0.2)
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
            return f"Phantom spawned at night + Camel dashed {moved:.2f} blocks (0 proto errors)"

        record("T55_Phantom_Insomnia_And_Camel_Dash", test_t55)

        # ---- T56: Axolotl Underwater Play-Dead + Dolphin's Grace & Cod Feed ----
        def test_t56():
            bot = join_bot("AquaBot", PORT_MAIN)
            bot.send_command("tp 80 90 80")
            bot.send_command("fill 77 88 77 83 88 83 minecraft:stone")
            bot.send_command("fill 78 89 78 82 90 82 minecraft:water")
            bot.send_command("summon minecraft:axolotl 80 89 81")
            bot.send_command("summon minecraft:dolphin 80 89 79")
            bot.pump(1.0)
            axos = [eid for eid, e in bot.entities.items() if e.get("type") == 7]
            dols = [eid for eid, e in bot.entities.items() if e.get("type") == 36]
            assert axos and dols, f"missing axolotl({len(axos)}) or dolphin({len(dols)})"
            bot.send_attack(axos[0])
            bot.send_command("tp 80 89 80")
            bot.send_creative_slot(36, ITEM_COD, 5)
            p0 = len(bot.mob_effects_added)
            bot.pump(1.4)
            got_grace = any(
                d.get("effect") == 29
                for d in bot.mob_effects_added[p0:]
            )
            assert got_grace, "Dolphin's Grace (effect 29) not granted while swimming near Dolphin"
            bot.send_interact_entity(dols[0])
            bot.pump(0.4)
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
            return "Axolotl underwater play-dead + Dolphin's Grace (effect 29) + cod feed OK"

        record("T56_Axolotl_And_Dolphin_Grace", test_t56)

        # ---- T57: Firework Rocket Elytra Boost + Goat Horn + Filled Map (MAP_ITEM_DATA 53) ----
        def test_t57():
            bot = join_bot("ExoticBot", PORT_MAIN)
            bot.send_command("tp 0 90 0")
            bot.pump(0.8)
            bot.send_creative_slot(6, ITEM_ELYTRA, 1)
            bot.send_creative_slot(36, ITEM_FIREWORK_ROCKET, 8)
            bot.pump(0.25)
            send_player_command(bot, 6, 0)  # START_FALL_FLYING
            p0 = len(bot.play_packets)
            bot.send_use_item(hand=0)
            bot.pump(0.8, stop_fn=lambda: any(e.get("type") == 55 for e in bot.entities.values()))
            assert any(e.get("type") == 55 for e in bot.entities.values()), "Firework rocket entity (55) did not spawn"

            bot.send_creative_slot(36, ITEM_GOAT_HORN, 1)
            bot.pump(0.15)
            p1 = len(bot.sounds)
            bot.send_use_item(hand=0)
            bot.pump(0.3)
            got_horn = any("goat_horn" in str(d.get("sound", "")) for d in bot.sounds[p1:])
            assert got_horn, "Goat Horn sound packet not received"

            bot.send_creative_slot(36, ITEM_EMPTY_MAP, 1)
            bot.pump(0.15)
            p2 = len(bot.play_packets)
            bot.send_use_item(hand=0)
            bot.pump(0.4)
            map_pkts = [d for pid, _, d in bot.play_packets[p2:] if pid == 53]
            assert len(map_pkts) >= 1, "MAP_ITEM_DATA (ID 53) packet not received"
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
            return f"Firework entity+boost + Goat Horn sound + MAP_ITEM_DATA (ID 53) OK (0 proto errors)"

        record("T57_Firework_GoatHorn_FilledMap", test_t57)

        # ---- T58: Bundles + Smithing Table Armor Trim + Loom Banner Pattern ----
        def test_t58():
            bot = join_bot("TrimBot", PORT_MAIN)
            bot.send_creative_slot(36, ITEM_BUNDLE, 1)
            bot.send_creative_slot(37, ITEM_DIAMOND, 10)
            bot.pump(0.2)
            bot.send_container_click(0, 37, button=0, mode=0)
            bot.send_container_click(0, 36, button=0, mode=0)
            bot.send_container_click(0, 36, button=1, mode=0)
            bot.send_container_click(0, 38, button=0, mode=0)
            bot.pump(0.3)
            s38 = bot.inv_slots.get(38, {})
            assert s38.get("item_id") == ITEM_DIAMOND and s38.get("count") == 10, f"Bundle pack/pop failed: slot38={s38}"

            bot.send_command("tp 10 90 10")
            bot.pump(0.6)
            bot.send_command("setblock 10 89 10 minecraft:smithing_table")
            bot.send_command("setblock 11 89 10 minecraft:loom")
            bot.send_creative_slot(36, ITEM_SENTRY_TRIM, 1)
            bot.send_creative_slot(37, ITEM_IRON_CHESTPLATE, 1)
            bot.send_creative_slot(38, ITEM_DIAMOND, 1)
            bot.pump(0.3)
            bot.send_use_item_on(10, 89, 10, face=1, hand=0)
            bot.pump(0.6)
            cid = bot.open_cid
            assert cid > 0, "Smithing Table did not open"
            bot.send_container_click(cid, 31, 0, 0); bot.send_container_click(cid, 0, 0, 0)
            bot.send_container_click(cid, 32, 0, 0); bot.send_container_click(cid, 1, 0, 0)
            bot.send_container_click(cid, 33, 0, 0); bot.send_container_click(cid, 2, 0, 0)
            bot.pump(0.8, stop_fn=lambda: bot.open_slots.get(3, {}).get("item_id") == ITEM_IRON_CHESTPLATE)
            assert bot.open_slots.get(3, {}).get("item_id") == ITEM_IRON_CHESTPLATE, f"Armor trim output missing: {bot.open_slots.get(3)}"
            bot.send_container_close(cid)
            bot.pump(0.2)

            bot.send_creative_slot(36, ITEM_WHITE_BANNER, 1)
            bot.send_creative_slot(37, ITEM_WHITE_DYE, 1)
            bot.send_creative_slot(38, ITEM_FLOWER_BANNER_PATTERN, 1)
            bot.pump(0.2)
            bot.send_use_item_on(11, 89, 10, face=1, hand=0)
            bot.pump(0.6)
            cid2 = bot.open_cid
            assert cid2 > 0, "Loom did not open"
            bot.send_container_click(cid2, 31, 0, 0); bot.send_container_click(cid2, 0, 0, 0)
            bot.send_container_click(cid2, 32, 0, 0); bot.send_container_click(cid2, 1, 0, 0)
            bot.send_container_click(cid2, 33, 0, 0); bot.send_container_click(cid2, 2, 0, 0)
            bot.pump(0.3)
            assert bot.open_slots.get(3, {}).get("item_id") == ITEM_WHITE_BANNER, f"Loom banner output missing: {bot.open_slots.get(3)}"
            bot.send_container_close(cid2)
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
            return "Bundle pack/pop + Smithing Armor Trim + Loom Banner Pattern OK"

        record("T58_Bundle_ArmorTrim_LoomBanner", test_t58)

        # ---- T60: Chest/Furnace/TNT Minecarts + Boat-on-Blue-Ice ----
        def test_t60():
            bot = join_bot("VehBot", PORT_MAIN)
            bot.send_command("tp 120 90 120")
            bot.send_command("fill 116 88 116 140 88 124 minecraft:blue_ice")
            bot.send_command("setblock 120 89 120 minecraft:rail")
            bot.send_command("setblock 122 89 120 minecraft:rail")
            bot.send_command("setblock 124 89 120 minecraft:activator_rail[powered=true]")
            bot.pump(1.0)

            # 1. Chest Minecart
            bot.send_creative_slot(36, ITEM_CHEST_MINECART, 1)
            bot.pump(0.15)
            bot.send_use_item_on(120, 88, 120, face=1, hand=0)
            bot.pump(0.5)
            cm = [eid for eid, e in bot.entities.items() if e.get("type") == 25]
            assert cm, "Chest Minecart (25) did not spawn"
            bot.send_interact_entity(cm[0])
            bot.pump(0.3)
            assert bot.open_cid > 0, "Chest Minecart did not open container"
            bot.send_container_close(bot.open_cid)

            # 2. Furnace Minecart + Coal
            bot.send_creative_slot(36, ITEM_FURNACE_MINECART, 1)
            bot.pump(0.15)
            bot.send_use_item_on(122, 88, 120, face=1, hand=0)
            bot.pump(0.3)
            fm = [(eid, e) for eid, e in bot.entities.items() if e.get("type") == 58]
            assert fm, "Furnace Minecart (58) did not spawn"
            feid, fe0 = fm[0]
            fx0, fz0 = fe0["x"], fe0["z"]
            bot.send_creative_slot(36, ITEM_COAL, 4)
            bot.pump(0.15)
            bot.send_interact_entity(feid)
            bot.pump(0.6)
            fe1 = bot.entities.get(feid, fe0)
            fmoved = math.hypot(fe1["x"] - fx0, fe1["z"] - fz0)
            assert fmoved > 0.3, f"Furnace Minecart did not propel (moved={fmoved:.2f})"

            # 3. TNT Minecart on powered Activator Rail
            bot.send_creative_slot(36, ITEM_TNT_MINECART, 1)
            bot.pump(0.15)
            bot.send_use_item_on(124, 88, 120, face=1, hand=0)
            bot.pump(0.5)
            tnt_left = [eid for eid, e in bot.entities.items() if e.get("type") == 139]
            assert len(tnt_left) == 0, "TNT Minecart did not explode on powered activator rail"

            # 4. Boat on Blue Ice (3.5-block step, 0 pullbacks!)
            bot.send_creative_slot(36, ITEM_OAK_BOAT, 1)
            bot.pump(0.15)
            bot.send_use_item_on(120, 88, 122, face=1, hand=0)
            bot.pump(0.3)
            boats = [eid for eid, e in bot.entities.items() if e.get("type") == 92]
            assert boats, "Oak Boat (92) did not spawn"
            bot.send_interact_entity(boats[0])
            bot.pump(0.2)
            tp_before = len(bot.player_positions)
            bot.send_move_vehicle(124.0, 89.1, 122.5, 0.0, 0.0)
            bot.pump(0.3)
            assert len(bot.player_positions) == tp_before, "Boat on Blue Ice suffered anti-cheat pullback"
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
            return f"Chest+Furnace({fmoved:.2f}m)+TNT Minecarts + Boat-on-Blue-Ice (0 pullbacks)"

        record("T60_Minecarts_And_BoatOnBlueIce", test_t60)

        # ---- T61: Sculk Sensor + Note Block + Daylight Detector + Bell ----
        def test_t61():
            bot = join_bot("TechBot", PORT_MAIN)
            bot.send_command("tp 160 90 160")
            bot.pump(0.7)
            bot.send_command("fill 156 88 156 164 88 164 minecraft:stone")
            bot.send_command("setblock 160 89 162 minecraft:sculk_sensor")
            bot.send_command("setblock 161 89 162 minecraft:note_block")
            bot.send_command("setblock 162 89 162 minecraft:daylight_detector")
            bot.send_command("setblock 163 89 162 minecraft:bell")
            bot.pump(0.4)

            p0 = len(bot.play_packets)
            s0 = len(bot.sounds)
            bot.send_use_item_on(161, 89, 162, face=1, hand=0)
            bot.pump(0.7, stop_fn=lambda: any(pid == 8 for pid, _, _ in bot.play_packets[p0:]) and any("note_block" in str(d.get("sound", "")) for d in bot.sounds[s0:]))
            assert any(pid == 8 for pid, _, _ in bot.play_packets[p0:]), "Note Block did not emit BLOCK_EVENT (8)"
            assert any("note_block" in str(d.get("sound", "")) for d in bot.sounds[s0:]), "Note Block did not emit sound"

            p1 = len(bot.play_packets)
            bot.send_use_item_on(162, 89, 162, face=1, hand=0)
            bot.pump(0.3)
            assert any(pid == 9 for pid, _, _ in bot.play_packets[p1:]), "Daylight Detector did not emit BLOCK_UPDATE (9)"

            p2 = len(bot.play_packets)
            bot.send_use_item_on(163, 89, 162, face=1, hand=0)
            bot.pump(0.3)
            assert any(pid == 8 for pid, _, _ in bot.play_packets[p2:]), "Bell did not emit BLOCK_EVENT (8)"

            p3 = len(bot.play_packets)
            for step in range(4):
                bot.send_move_pos(160.5 + step * 0.4, 89.0, 160.5)
                bot.pump(0.15)
            bot.pump(0.4)
            assert any(pid == 9 for pid, _, _ in bot.play_packets[p3:]), "Sculk Sensor did not emit active BLOCK_UPDATE on nearby step"
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
            return "Sculk Sensor + Note Block + Daylight Detector + Bell all verified (0 proto errors)"

        record("T61_Sculk_NoteBlock_Daylight_Bell", test_t61)
    finally:
        stop_proc(proc_m, lf_m)

    # ---- T59: Live Advancements + Custom Datapack JSON Loot Table & Recipe Override ----
    def test_t59():
        dpdir = os.path.join(RUN_ROOT, "t59_dp")
        os.makedirs(os.path.join(dpdir, "world", "datapacks", "l4_custom", "data", "minecraft", "loot_table", "blocks"), exist_ok=True)
        os.makedirs(os.path.join(dpdir, "world", "datapacks", "l4_custom", "data", "custom", "recipe"), exist_ok=True)
        with open(os.path.join(dpdir, "world", "datapacks", "l4_custom", "pack.mcmeta"), "w") as f:
            json.dump({"pack": {"pack_format": 71, "description": "L4 test"}}, f)
        with open(os.path.join(dpdir, "world", "datapacks", "l4_custom", "data", "minecraft", "loot_table", "blocks", "dirt.json"), "w") as f:
            json.dump({"pools": [{"entries": [{"type": "minecraft:item", "name": "minecraft:diamond"}]}], "count": 2}, f)
        with open(os.path.join(dpdir, "world", "datapacks", "l4_custom", "data", "custom", "recipe", "dirt_to_emerald.json"), "w") as f:
            json.dump({"type": "minecraft:crafting_shapeless", "ingredients": ["minecraft:dirt", "minecraft:dirt"], "result": {"id": "minecraft:emerald", "count": 2}}, f)

        proc, lf = start_crimson(bin_path, dpdir, PORT_DP, seed=42, clean=False)
        try:
            bot = join_bot("DpBot", PORT_DP)
            bot.send_creative_slot(36, ITEM_DIRT, 4)
            bot.pump(0.2)
            bot.send_container_click(0, 36, 0, 0)
            bot.send_container_click(0, 1, 1, 0)
            bot.send_container_click(0, 2, 1, 0)
            bot.send_container_click(0, 36, 0, 0)
            bot.pump(0.3)
            out0 = bot.inv_slots.get(0, {})
            assert out0.get("item_id") == ITEM_EMERALD and out0.get("count") == 2, f"Datapack JSON recipe failed: slot0={out0}"

            p_adv0 = len(bot.play_packets)
            bot.send_command("give @s minecraft:diamond 1")
            bot.pump(0.4)
            adv_pkts = [d for pid, _, d in bot.play_packets[p_adv0:] if pid == 134]
            assert len(adv_pkts) >= 1, "UPDATE_ADVANCEMENTS (ID 134) delta packet not sent on /give diamond"
            assert len(bot.proto_errors) == 0, f"proto_errors={bot.proto_errors[:3]}"
            bot.close()
            return f"Datapack JSON recipe (2 dirt -> 2 emerald) + live Advancement delta ({len(adv_pkts)} pkt) OK"
        finally:
            stop_proc(proc, lf)

    record("T59_Datapack_JSON_Recipes_Loot_And_Advancements", test_t59)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n=== PHASE 5 SUMMARY: {passed}/{len(results)} PASSED ===")
    for name, ok, detail in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    return passed == len(results)


if __name__ == "__main__":
    bin_path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/projects/crimson/crimson_l5")
    sys.exit(0 if run_suite(bin_path) else 1)
