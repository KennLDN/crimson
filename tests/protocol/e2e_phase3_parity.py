#!/usr/bin/env python3
"""
Crimson MC 26.4.1 (Protocol 779) Phase 3 Live E2E Parity & Stress Suite (T26-T30).
Pure Python 3 stdlib, zero protocol error tolerance.

Tests:
  T26: Full NBT Persistence Across Server Restart (XP level/total, Bed respawn point,
       Difficulty, Weather, WorldBorder, Blast Furnace & Smoker kind + contents)
  T27: Vanilla Tools & Container Break Drops (Hoe -> farmland, Shovel -> dirt_path,
       Axe -> stripped_oak_log preserving X/Y/Z axis, Bone Meal -> wheat growth,
       Hopper/Dispenser/Brewing Stand break drops incl. contained items)
  T28: Multiplayer Visual Sync & Vehicles (LEVEL_EVENT 2001, SET_EQUIPMENT, ANIMATE,
       PLAYER_INFO_UPDATE UPDATE_GAME_MODE, Boat & Minecart spawn/mount/MOVE_VEHICLE/shift-dismount)
  T29: Snow Golem & Iron Golem Multiblocks + End Portal Frame (12x ender_eye -> 9x end_portal -> Overworld <-> End travel)
  T30: 8-Bot Concurrent Protocol 779 Stress Test (simultaneous login, chunks, movement, blocks, chat -> 0 errors, 0 crashes)
"""
import http.server
import json
import math
import os
import socket
import struct
import sys
import threading
import time
import traceback
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e2e_protocol779 import (
    ENTITY_ITEM,
    ITEM_BEEF,
    ITEM_COAL,
    ITEM_DIAMOND,
    ITEM_DIAMOND_PICKAXE,
    ITEM_DIAMOND_SWORD,
    ITEM_RAW_IRON,
    McBot,
    ServerRunner,
    TestResult,
)

CRIMSON_PORT = 25570

# Exact MC 26.4.1 Item IDs (copper tools sit at 1064..1067, iron tools at 1069..1072)
ITEM_OAK_LOG = 175
ITEM_CARVED_PUMPKIN = 359
ITEM_MINECART = 989
ITEM_OAK_BOAT = 998
ITEM_LAPIS_LAZULI = 1037
ITEM_IRON_SHOVEL = 1069
ITEM_IRON_AXE = 1071
ITEM_IRON_HOE = 1072
ITEM_DIAMOND_CHESTPLATE = 1106
ITEM_BONE_MEAL = 1239
ITEM_BONE = 1240
ITEM_WHEAT = 1089
ITEM_GOLDEN_APPLE = 1123
ITEM_OAK_SIGN = 1125
ITEM_BUCKET = 1151
ITEM_MILK_BUCKET = 1158
ITEM_NETHER_WART = 1293
ITEM_GLASS_BOTTLE = 1294
ITEM_POTION = 1295
ITEM_BLAZE_POWDER = 1298
ITEM_ENDER_EYE = 1302
ITEM_WITHER_SKELETON_SKULL = 1410
ITEM_NETHER_STAR = 1416
ITEM_TOTEM_OF_UNDYING = 1479
ITEM_MUSIC_DISC_CAT = 1486
ITEM_SHULKER_BOX = 678
ITEM_BOW = 1031
ITEM_ARROW = 1032
ITEM_END_CRYSTAL = 1458
ITEM_SPLASH_POTION = 1467
ITEM_OAK_PLANKS = 75
ITEM_WIND_CHARGE = 1395
ITEM_OMINOUS_BOTTLE = 1685
ITEM_EMERALD = 1036
ITEM_PUMPKIN_PIE = 1417
ITEM_MACE = 1399
ITEM_ITEM_FRAME = 1400
ITEM_ARMOR_STAND = 1430
ITEM_CROSSBOW = 1517
ITEM_TRIAL_KEY = 1682
ITEM_GLOWSTONE = 457
ITEM_WRITABLE_BOOK = 1397
ITEM_WRITTEN_BOOK = 1398

# Entity Types (extra for T32/T34/T35/T36/T37/T38/T39/T40)
ENTITY_ARMOR_STAND = 5
ENTITY_ARROW = 6
ENTITY_BREEZE = 17
ENTITY_COW = 30
ENTITY_ENDER_DRAGON = 44
ENTITY_END_CRYSTAL = 46
ENTITY_EVOKER = 47
ENTITY_EYE_OF_ENDER = 51
ENTITY_ITEM_FRAME = 76
ENTITY_PIG = 103
ENTITY_PILLAGER = 106
ENTITY_SPLASH_POTION = 110
ENTITY_RAVAGER = 114
ENTITY_SLIME = 122
ENTITY_VILLAGER = 145
ENTITY_VINDICATOR = 146
ENTITY_WARDEN = 148
ENTITY_WIND_CHARGE = 149
ENTITY_WITHER = 151
ENTITY_WOLF = 154

# Menu types (extra for T33/T34/T35/T37)
MENU_CRAFTER_3X3 = 7
MENU_BEACON = 10
MENU_LECTERN = 18
MENU_MERCHANT = 20
MENU_SHULKER_BOX = 21

# Extra Enchantment IDs (T34/T35)
ENCH_FIRE_ASPECT = 10
ENCH_FLAME = 12
ENCH_LOOTING = 18
ENCH_MENDING = 23
ENCH_PUNCH = 29
ENCH_SMITE = 35
ENCH_SWEEPING_EDGE = 37
ENCH_THORNS = 39

# Extra BlockStates (T34)
ST_SCULK = 33076

# Enchantment IDs (MC 26.4.1 registry order)
ENCH_FORTUNE = 13
ENCH_PROTECTION = 28
ENCH_SHARPNESS = 33
ENCH_UNBREAKING = 40

# Exact MC 26.4.1 Block States
ST_AIR = 0
ST_OAK_LOG_X = 139
ST_OAK_LOG_Y = 140
ST_OAK_LOG_Z = 141
ST_STRIPPED_OAK_LOG_X = 198
ST_STRIPPED_OAK_LOG_Y = 199
ST_STRIPPED_OAK_LOG_Z = 200
ST_WHEAT_0 = 6867
ST_WHEAT_7 = 6874
ST_FARMLAND = 6875
ST_END_PORTAL = 11615
ST_DIRT_PATH = 17621

# Exact MC 26.4.1 Entity Types
ENTITY_IRON_GOLEM = 73
ENTITY_MINECART = 88
ENTITY_OAK_BOAT = 92
ENTITY_SNOW_GOLEM = 126

# Menu types
MENU_GENERIC_3X3 = 6
MENU_ANVIL = 9
MENU_BLAST_FURNACE = 11
MENU_BREWING_STAND = 12
MENU_ENCHANTMENT = 14
MENU_GRINDSTONE = 16
MENU_HOPPER = 17
MENU_SMOKER = 23


def login_ready(bot: McBot, min_chunks: int = 9):
    bot.login_and_enter_play()
    bot.pump(2.5, stop_fn=lambda: len(bot.player_positions) > 0 and len(bot.chunks) >= min_chunks)


def clear_inv_and_equip(bot: McBot, item_name: str, count: int, expected_item_id: Optional[int] = None) -> int:
    """Give item and ensure it is in the selected hotbar slot (no /clear dependency)."""
    prev_slots = {k: (v.get("item_id", 0), v.get("count", 0)) for k, v in bot.inv_slots.items()}
    bot.send_command(f"give {item_name} {count}")
    bot.pump(0.35)
    target_id = expected_item_id
    if target_id is None:
        # Detect newly populated/incremented slot
        for s in list(range(36, 45)) + list(range(9, 36)):
            cur = bot.inv_slots.get(s, {})
            cid, ccnt = cur.get("item_id", 0), cur.get("count", 0)
            pid, pcnt = prev_slots.get(s, (0, 0))
            if cid > 0 and (cid != pid or ccnt > pcnt):
                target_id = cid
                break
    if target_id is not None:
        # Prefer moving to hotbar slot 0 (slot 36) so container clicks always find it at hotbar 0
        cur0 = bot.inv_slots.get(36, {})
        if cur0.get("item_id") != target_id:
            src = bot.find_inv_slot(target_id)
            if src is not None and src != 36:
                bot.send_container_click(0, src, 0, 0, bot.inv_state_id)
                bot.pump(0.1)
                bot.send_container_click(0, 36, 0, 0, bot.inv_state_id)
                bot.pump(0.1)
                bot.send_container_click(0, src, 0, 0, bot.inv_state_id)
                bot.pump(0.1)
    bot.send_set_held_slot(0)
    bot.pump(0.08)
    return bot.inv_slots.get(36, {}).get("item_id", 0)


def open_menu_at(bot: McBot, x: int, y: int, z: int, face: int = 1, wait: float = 2.0, need_slots: bool = True) -> Tuple[int, int]:
    bot.pump(0.3)
    bot.open_cid = 0
    bot.open_menu_type = -1
    bot.open_slots = {}
    bot.send_use_item_on(x, y, z, face=face, hand=0)
    if need_slots:
        bot.pump(wait, stop_fn=lambda: bot.open_cid > 0 and bot.open_menu_type >= 0 and len(bot.open_slots) > 0)
    else:
        bot.pump(wait, stop_fn=lambda: bot.open_cid > 0 and bot.open_menu_type >= 0)
    return bot.open_cid, bot.open_menu_type


def find_item_entity_near(bot: McBot, item_id: int, x: float, y: float, z: float, radius: float = 5.0) -> Optional[int]:
    for eid, ent in list(bot.entities.items()):
        if ent.get("type") != ENTITY_ITEM:
            continue
        dx = ent["x"] - x
        dy = ent["y"] - y
        dz = ent["z"] - z
        if dx * dx + dy * dy + dz * dz > radius * radius:
            continue
        meta = bot.entity_meta.get(eid, {})
        slot = meta.get(8)
        if isinstance(slot, dict) and slot.get("item_id") == item_id and slot.get("count", 0) > 0:
            return eid
    return None


def prepare_flat_pad(bot: McBot, cx: int, base_y: int, cz: int, r: int = 6):
    bot.send_command(f"fill {cx - r} {base_y - 1} {cz - r} {cx + r} {base_y - 1} {cz + r} stone")
    bot.send_command(f"fill {cx - r} {base_y} {cz - r} {cx + r} {base_y + 5} {cz + r} air")
    bot.pump(0.45)
    bot.send_move_pos(cx + 0.5, float(base_y), cz + 0.5, True)
    bot.pump(0.25)


def run_suite(binary_path: str) -> Tuple[List[TestResult], List[str]]:
    harness_dir = os.path.dirname(os.path.abspath(__file__))
    work_dir = os.path.join(harness_dir, "run_test_p3")
    data_src = os.path.expanduser("~/projects/crimson/data")
    srv = ServerRunner(binary_path, work_dir, data_src, port=CRIMSON_PORT)

    results: List[TestResult] = []
    all_proto_errors: List[str] = []

    def record(name: str, passed: bool, detail: str, gaps: Optional[List[str]] = None):
        results.append(TestResult(name=name, passed=passed, detail=detail, gaps=gaps or []))
        tag = "PASS" if passed else "FAIL"
        print(f"[{tag}] {name}: {detail}", flush=True)
        for g in (gaps or []):
            print(f"       GAP: {g}", flush=True)

    srv.start(preserve_world=False)
    only_t38 = os.environ.get("ONLY_T38", "") == "1"
    try:
        if not only_t38:
            pass
        # ======================================================================
        # T26: Full NBT Persistence Across Server Restart
        # ======================================================================
        b26: Optional[McBot] = None
        b26_re: Optional[McBot] = None
        try:
            b26 = McBot("Persist3Bot", port=CRIMSON_PORT)
            login_ready(b26)

            px = int(math.floor(b26.x))
            pz = int(math.floor(b26.z))
            base_y = int(math.floor(b26.y))
            prepare_flat_pad(b26, px, base_y, pz, r=5)

            # 1) XP
            b26.xp_updates.clear()
            b26.send_command("xp add Persist3Bot 250 points")
            b26.pump(1.5, stop_fn=lambda: any(u.get("total", 0) > 0 for u in b26.xp_updates))
            xp_before = b26.xp_updates[-1] if b26.xp_updates else {"level": 0, "total": 0}

            # 2) Bed respawn point FIRST (before /weather rain, since clicking bed during rain sleeps & clears rain!)
            bed_x, bed_y, bed_z = px + 5, base_y, pz
            b26.send_command(f"setblock {bed_x} {bed_y} {bed_z} red_bed")
            b26.pump(0.25)
            b26.chat_log.clear()
            b26.send_set_held_slot(8)  # empty hand
            b26.pump(0.05)
            b26.send_use_item_on(bed_x, bed_y, bed_z, face=1, hand=0)
            b26.pump(0.6, stop_fn=lambda: any("respawn" in str(m).lower() for m in b26.chat_log))
            bed_set_before = any("respawn" in str(m).lower() for m in b26.chat_log)

            # 3) Difficulty, Weather, WorldBorder (AFTER bed click!)
            b26.send_command("difficulty hard")
            b26.send_command("weather rain")
            b26.send_command("worldborder set 750")
            b26.pump(0.35)

            # 4) Blast Furnace (kind=1) & Smoker (kind=2) with items inside
            bf_x, bf_y, bf_z = px - 2, base_y, pz + 2
            sm_x, sm_y, sm_z = px - 1, base_y, pz + 2
            b26.send_command(f"setblock {bf_x} {bf_y} {bf_z} blast_furnace")
            b26.send_command(f"setblock {sm_x} {sm_y} {sm_z} smoker")
            b26.pump(0.3)

            # Put raw_iron into Blast Furnace input slot 0 (no fuel so it stays in input across restart)
            clear_inv_and_equip(b26, "raw_iron", 3, ITEM_RAW_IRON)
            cid_bf, mt_bf = open_menu_at(b26, bf_x, bf_y, bf_z)
            if cid_bf > 0:
                # Furnace menu: slots 0..2 = furnace, 3..29 = main inv, 30..38 = hotbar (slot 30 = hotbar 0)
                b26.send_container_click(cid_bf, 30, 0, 0, 0)
                b26.pump(0.1)
                b26.send_container_click(cid_bf, 0, 0, 0, 0)
                b26.pump(0.15)
                b26.send_container_close(cid_bf)
                b26.pump(0.15)

            # Put beef into Smoker input slot 0
            clear_inv_and_equip(b26, "beef", 4, ITEM_BEEF)
            cid_sm, mt_sm = open_menu_at(b26, sm_x, sm_y, sm_z)
            if cid_sm > 0:
                b26.send_container_click(cid_sm, 30, 0, 0, 0)
                b26.pump(0.1)
                b26.send_container_click(cid_sm, 0, 0, 0, 0)
                b26.pump(0.15)
                b26.send_container_close(cid_sm)
                b26.pump(0.15)

            b26.send_command("save")
            b26.pump(0.5)
            all_proto_errors.extend(b26.proto_errors)
            b26.close()
            b26 = None
            time.sleep(0.3)

            # FULL SERVER RESTART (preserving world/!)
            srv.stop()
            time.sleep(0.3)
            srv.start(preserve_world=True)

            b26_re = McBot("Persist3Bot", port=CRIMSON_PORT)
            login_ready(b26_re)

            xp_after = b26_re.xp_updates[-1] if b26_re.xp_updates else {"level": -1, "total": -1}
            xp_ok = (xp_after["level"] == xp_before["level"] and xp_after["total"] == xp_before["total"] and xp_before["total"] > 0)
            diff_ok = (b26_re.difficulty == 3)
            rain_ok = any(ev == 2 or (ev == 7 and val > 0.0) for ev, val in b26_re.game_events)
            border_sizes = [e.get("new_size", e.get("size")) for e in b26_re.border_events]
            border_ok = any(s is not None and abs(float(s) - 750.0) < 0.5 for s in border_sizes)

            # Check Blast Furnace & Smoker kind + persisted contents
            b26_re.send_set_held_slot(8)  # empty hand
            b26_re.pump(0.1)
            bf_blk = b26_re.get_block(bf_x, bf_y, bf_z)
            sm_blk = b26_re.get_block(sm_x, sm_y, sm_z)
            cid_bf2, mt_bf2 = open_menu_at(b26_re, bf_x, bf_y, bf_z)
            bf_in = b26_re.open_slots.get(0, {})
            if cid_bf2 > 0:
                b26_re.send_container_close(cid_bf2)
                b26_re.pump(0.1)
            cid_sm2, mt_sm2 = open_menu_at(b26_re, sm_x, sm_y, sm_z)
            sm_in = b26_re.open_slots.get(0, {})
            if cid_sm2 > 0:
                b26_re.send_container_close(cid_sm2)
                b26_re.pump(0.1)
            bf_ok = (mt_bf2 == MENU_BLAST_FURNACE and bf_in.get("item_id") == ITEM_RAW_IRON and bf_in.get("count") == 3)
            sm_ok = (mt_sm2 == MENU_SMOKER and sm_in.get("item_id") == ITEM_BEEF and sm_in.get("count") == 4)

            # Check Bed Respawn survives restart: /kill -> wait health<=0 -> PERFORM_RESPAWN -> should land at bed_x, bed_z!
            b26_re.send_command("kill")
            b26_re.pump(0.6, stop_fn=lambda: b26_re.health <= 0.0)
            b26_re.respawns.clear()
            b26_re.player_positions.clear()
            b26_re.send_client_command(0)  # PERFORM_RESPAWN
            b26_re.pump(1.0, stop_fn=lambda: len(b26_re.respawns) > 0 and len(b26_re.player_positions) > 0)
            bed_dist = math.hypot(b26_re.x - (bed_x + 0.5), b26_re.z - (bed_z + 0.5))
            bed_respawn_ok = (bed_dist <= 1.5)

            all_proto_errors.extend(b26_re.proto_errors)
            gaps = []
            if not xp_ok: gaps.append(f"XP not persisted across restart: before={xp_before} after={xp_after}")
            if not diff_ok: gaps.append(f"Difficulty not persisted: got {b26_re.difficulty} expected 3")
            if not rain_ok: gaps.append(f"Weather rain not persisted across restart: game_events={b26_re.game_events}")
            if not border_ok: gaps.append(f"WorldBorder 750 not persisted: border_events={border_sizes}")
            if not bf_ok: gaps.append(f"BlastFurnace not persisted: blk={bf_blk} menu={mt_bf2} slot0={bf_in}")
            if not sm_ok: gaps.append(f"Smoker not persisted: blk={sm_blk} menu={mt_sm2} slot0={sm_in}")
            if not bed_respawn_ok: gaps.append(f"Bed respawn not persisted: set={bed_set_before} pos=({b26_re.x:.1f},{b26_re.y:.1f},{b26_re.z:.1f}) bed=({bed_x},{bed_y},{bed_z}) dist={bed_dist:.1f}")
            ok = xp_ok and diff_ok and rain_ok and border_ok and bf_ok and sm_ok and bed_respawn_ok and len(b26_re.proto_errors) == 0
            record(
                "T26_nbt_persistence_across_restart", ok,
                f"xp={xp_ok}({xp_after['level']}/{xp_after['total']}), diff={diff_ok}({b26_re.difficulty}), rain={rain_ok}, border={border_ok}, bf={bf_ok}, sm={sm_ok}, bed_respawn={bed_respawn_ok}(d={bed_dist:.1f}), proto_err={len(b26_re.proto_errors)}",
                gaps,
            )
            # Reset weather & difficulty for remaining tests
            b26_re.send_command("weather clear")
            b26_re.send_command("difficulty normal")
            b26_re.send_command("worldborder set 59999968")
            b26_re.pump(0.25)
            b26_re.close()
            b26_re = None
        except Exception as e:
            record("T26_nbt_persistence_across_restart", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b26: b26.close()
            if b26_re: b26_re.close()

        # ======================================================================
        # T27: Vanilla Tools & Container Break Drops
        # ======================================================================
        b27: Optional[McBot] = None
        try:
            b27 = McBot("ToolsBot", port=CRIMSON_PORT)
            login_ready(b27)
            b27.send_command("weather clear")
            b27.send_command("gamemode survival")
            b27.pump(0.2)

            px = int(math.floor(b27.x))
            pz = int(math.floor(b27.z))
            base_y = int(math.floor(b27.y))
            prepare_flat_pad(b27, px, base_y, pz, r=6)

            # 1) Hoe: grass_block -> farmland (6875)
            gx, gy, gz = px + 2, base_y - 1, pz
            b27.send_command(f"setblock {gx} {gy} {gz} grass_block")
            b27.send_command(f"setblock {gx} {gy + 1} {gz} air")
            b27.pump(0.2)
            hoe_held = clear_inv_and_equip(b27, "iron_hoe", 1, ITEM_IRON_HOE)
            b27.send_use_item_on(gx, gy, gz, face=1, hand=0)
            b27.pump(0.6, stop_fn=lambda: b27.get_block(gx, gy, gz) == ST_FARMLAND)
            hoe_st = b27.get_block(gx, gy, gz)
            hoe_ok = (hoe_st == ST_FARMLAND)

            # 2) Shovel: grass_block -> dirt_path (17621)
            sx, sy, sz = px + 3, base_y - 1, pz
            b27.send_command(f"setblock {sx} {sy} {sz} grass_block")
            b27.send_command(f"setblock {sx} {sy + 1} {sz} air")
            b27.pump(0.2)
            shov_held = clear_inv_and_equip(b27, "iron_shovel", 1, ITEM_IRON_SHOVEL)
            b27.send_use_item_on(sx, sy, sz, face=1, hand=0)
            b27.pump(0.3)
            shovel_st = b27.get_block(sx, sy, sz)
            shovel_ok = (shovel_st == ST_DIRT_PATH)

            # 3) Axe: oak_log (X/Y/Z axis) -> stripped_oak_log preserving exact axis!
            lx_pos = (px + 2, base_y, pz + 2)
            ly_pos = (px + 3, base_y, pz + 2)
            lz_pos = (px + 4, base_y, pz + 2)
            # Place logs on different faces to get X, Y, Z axes via real placement!
            clear_inv_and_equip(b27, "oak_log", 16, ITEM_OAK_LOG)
            # Place a support pillar so we can place logs along X, Y, Z faces
            b27.send_command(f"setblock {px + 1} {base_y} {pz + 2} stone")
            b27.send_command(f"setblock {px + 4} {base_y} {pz + 1} stone")
            b27.pump(0.2)
            b27.send_use_item_on(px + 1, base_y, pz + 2, face=5, hand=0)  # +X -> axis=x (139)
            b27.send_use_item_on(px + 3, base_y - 1, pz + 2, face=1, hand=0)  # +Y -> axis=y (140)
            b27.send_use_item_on(px + 4, base_y, pz + 1, face=3, hand=0)  # +Z -> axis=z (141)
            b27.pump(0.3)
            log_pre = (b27.get_block(*lx_pos), b27.get_block(*ly_pos), b27.get_block(*lz_pos))
            clear_inv_and_equip(b27, "iron_axe", 1, ITEM_IRON_AXE)
            b27.send_use_item_on(*lx_pos, face=1, hand=0)
            b27.send_use_item_on(*ly_pos, face=1, hand=0)
            b27.send_use_item_on(*lz_pos, face=1, hand=0)
            b27.pump(0.35)
            log_post = (b27.get_block(*lx_pos), b27.get_block(*ly_pos), b27.get_block(*lz_pos))
            axe_ok = (
                log_pre == (ST_OAK_LOG_X, ST_OAK_LOG_Y, ST_OAK_LOG_Z)
                and log_post == (ST_STRIPPED_OAK_LOG_X, ST_STRIPPED_OAK_LOG_Y, ST_STRIPPED_OAK_LOG_Z)
            )

            # 4) Bone Meal on wheat (6867 -> >6867)
            b27.send_command(f"setblock {gx} {gy + 1} {gz} wheat")
            b27.pump(0.25)
            wheat_pre = b27.get_block(gx, gy + 1, gz)
            clear_inv_and_equip(b27, "bone_meal", 4, ITEM_BONE_MEAL)
            bm_cnt_pre = b27.inv_slots.get(36, {}).get("count", 0)
            b27.send_use_item_on(gx, gy + 1, gz, face=1, hand=0)
            b27.pump(0.3)
            wheat_post = b27.get_block(gx, gy + 1, gz)
            bm_cnt_post = b27.inv_slots.get(36, {}).get("count", 0)
            bonemeal_ok = (wheat_pre == ST_WHEAT_0 and ST_WHEAT_0 < wheat_post <= ST_WHEAT_7 and bm_cnt_post == bm_cnt_pre - 1)

            # 5) Container Break Drops: hopper, dispenser, brewing_stand containing diamonds
            drop_results = {}
            for idx_c, (cname, expected_menu, inv_hotbar_slot) in enumerate([
                ("hopper", MENU_HOPPER, 32),        # 5 + 27 = 32
                ("dispenser", MENU_GENERIC_3X3, 36), # 9 + 27 = 36
                ("brewing_stand", MENU_BREWING_STAND, 32), # 5 + 27 = 32
            ]):
                cx_b, cy_b, cz_b = px - 2 - idx_c, base_y, pz - 2
                b27.send_command(f"setblock {cx_b} {cy_b} {cz_b} {cname}")
                b27.pump(0.25)
                clear_inv_and_equip(b27, "diamond", 2, ITEM_DIAMOND)
                cid_c, mt_c = open_menu_at(b27, cx_b, cy_b, cz_b)
                placed_item = False
                if cid_c > 0 and mt_c == expected_menu:
                    # Brewing stand slot 3 is ingredient (accepts any/reagent) or slot 0..4; hopper/dispenser slot 0
                    dst_slot = 3 if cname == "brewing_stand" else 0
                    b27.send_container_click(cid_c, inv_hotbar_slot, 0, 0, 0)
                    b27.pump(0.1)
                    b27.send_container_click(cid_c, dst_slot, 0, 0, 0)
                    b27.pump(0.15)
                    placed_item = b27.open_slots.get(dst_slot, {}).get("item_id") == ITEM_DIAMOND
                    b27.send_container_close(cid_c)
                    b27.pump(0.15)

                # Move slightly back so bot doesn't instantly auto-pickup drops
                b27.send_move_pos(px + 0.5, float(base_y), cz_b + 3.5, True)
                b27.pump(0.15)
                clear_inv_and_equip(b27, "diamond_pickaxe", 1, ITEM_DIAMOND_PICKAXE)
                pre_eids = set(b27.entities.keys())
                b27.send_player_action(0, cx_b, cy_b, cz_b, face=1)
                b27.send_player_action(3, cx_b, cy_b, cz_b, face=1)
                b27.pump(0.45)
                new_items = []
                for eid in set(b27.entities.keys()) - pre_eids:
                    if b27.entities[eid].get("type") == ENTITY_ITEM:
                        sl = b27.entity_meta.get(eid, {}).get(8, {})
                        if isinstance(sl, dict):
                            new_items.append((sl.get("item_id"), sl.get("count")))
                broken = b27.get_block(cx_b, cy_b, cz_b) == 0
                got_diamond = any(iid == ITEM_DIAMOND for iid, _ in new_items)
                got_container_block = any(iid != ITEM_DIAMOND and iid not in (None, 0) for iid, _ in new_items)
                drop_results[cname] = (mt_c == expected_menu, placed_item, broken, got_diamond, got_container_block, new_items)

            drops_ok = all(r[0] and r[1] and r[2] and r[3] and r[4] for r in drop_results.values())
            all_proto_errors.extend(b27.proto_errors)
            gaps = []
            if not hoe_ok: gaps.append(f"Hoe till failed: held={hoe_held} above={b27.get_block(gx, gy+1, gz)} got state {hoe_st} expected {ST_FARMLAND}")
            if not shovel_ok: gaps.append(f"Shovel flatten failed: held={shov_held} got state {shovel_st} expected {ST_DIRT_PATH}")
            if not axe_ok: gaps.append(f"Axe strip failed: pre={log_pre} post={log_post}")
            if not bonemeal_ok: gaps.append(f"Bone meal failed: wheat {wheat_pre}->{wheat_post}, count {bm_cnt_pre}->{bm_cnt_post}")
            for cname, r in drop_results.items():
                if not (r[0] and r[1] and r[2] and r[3] and r[4]):
                    gaps.append(f"Container break drop {cname}: menu_ok={r[0]} placed={r[1]} broken={r[2]} diamond_drop={r[3]} block_drop={r[4]} drops={r[5]}")
            ok = hoe_ok and shovel_ok and axe_ok and bonemeal_ok and drops_ok and len(b27.proto_errors) == 0
            record(
                "T27_vanilla_tools_and_container_drops", ok,
                f"hoe={hoe_ok}({hoe_st}), shovel={shovel_ok}({shovel_st}), axe={axe_ok}({log_post}), bonemeal={bonemeal_ok}({wheat_pre}->{wheat_post}), drops={drops_ok}, proto_err={len(b27.proto_errors)}",
                gaps,
            )
            b27.close()
            b27 = None
        except Exception as e:
            record("T27_vanilla_tools_and_container_drops", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b27: b27.close()

        # ======================================================================
        # T28: Multiplayer Visual Sync & Vehicles (Boat + Minecart)
        # ======================================================================
        ba: Optional[McBot] = None
        bb: Optional[McBot] = None
        try:
            ba = McBot("VisBotA", port=CRIMSON_PORT)
            bb = McBot("VisBotB", port=CRIMSON_PORT)
            login_ready(ba)
            login_ready(bb)

            px = int(math.floor(ba.x))
            pz = int(math.floor(ba.z))
            base_y = int(math.floor(ba.y))
            prepare_flat_pad(ba, px, base_y, pz, r=6)
            bb.send_move_pos(px + 2.5, float(base_y), pz + 0.5, True)
            ba.pump(0.25)
            bb.pump(0.25)

            # 1) LEVEL_EVENT(2001) on block break
            bx_t, by_t, bz_t = px, base_y, pz + 2
            ba.send_command(f"setblock {bx_t} {by_t} {bz_t} stone")
            ba.pump(0.2)
            bb.pump(0.2)
            bb.level_events.clear()
            clear_inv_and_equip(ba, "diamond_pickaxe", 1, ITEM_DIAMOND_PICKAXE)
            ba.send_player_action(0, bx_t, by_t, bz_t, face=1)
            ba.send_player_action(3, bx_t, by_t, bz_t, face=1)
            ba.pump(0.25)
            bb.pump(0.7, stop_fn=lambda: any(ev["event"] == 2001 and ev["pos"] == (bx_t, by_t, bz_t) for ev in bb.level_events))
            lvl_evt_ok = any(
                ev["event"] == 2001 and ev["pos"] == (bx_t, by_t, bz_t)
                for ev in bb.level_events
            )

            # 2) SET_EQUIPMENT when VisBotA switches held slot to diamond_sword
            bb.equipment_updates.clear()
            clear_inv_and_equip(ba, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
            ba.send_set_held_slot(1)
            ba.pump(0.15)
            ba.send_set_held_slot(0)
            ba.pump(0.2)
            def _has_equip():
                return any(
                    eq["eid"] == ba.eid and any(s_id == 0 and it.get("item_id") == ITEM_DIAMOND_SWORD for s_id, it in eq["equipment"])
                    for eq in bb.equipment_updates
                )
            bb.pump(1.5, stop_fn=_has_equip)
            equip_ok = _has_equip()

            # 3) MC 26.4.1 CB 124 SWING_ANIMATION on SB 46 PUNCH
            bb.swing_events.clear()
            ba.send_punch()
            ba.pump(0.15)
            bb.pump(1.0, stop_fn=lambda: any(sw["eid"] == ba.eid and sw["hand"] == 0 and sw["swing_type"] == 1 for sw in bb.swing_events))
            animate_ok = any(sw["eid"] == ba.eid and sw["hand"] == 0 and sw["swing_type"] == 1 for sw in bb.swing_events)

            # 4) PLAYER_INFO_UPDATE(UPDATE_GAME_MODE) on /gamemode creative -> survival
            bb.player_info_adds.clear()
            ba.send_command("gamemode creative")
            ba.pump(0.2)
            bb.pump(0.35)
            gm_upd_ok = any(
                (pi["actions"] & 0x04) != 0 and any(e.get("gamemode") == 1 for e in pi["entries"])
                for pi in bb.player_info_adds
            )
            ba.send_command("gamemode survival")
            ba.pump(0.2)

            # 5) Boat & Minecart: spawn, mount (SET_PASSENGERS), MOVE_VEHICLE, shift dismount (PLAYER_INPUT 0x20)
            veh_results = {}
            for vname, vitem, vtype, vx0, vz0 in [
                ("oak_boat", ITEM_OAK_BOAT, ENTITY_OAK_BOAT, px - 2, pz),
                ("minecart", ITEM_MINECART, ENTITY_MINECART, px - 2, pz - 2),
            ]:
                if vname == "minecart":
                    ba.send_command(f"setblock {vx0} {base_y} {vz0} rail")
                    ba.pump(0.2)
                clear_inv_and_equip(ba, vname, 1, vitem)
                pre_veids = set(ba.entities.keys())
                ba.send_use_item_on(vx0, base_y - 1 if vname == "oak_boat" else base_y, vz0, face=1, hand=0)
                ba.pump(0.35)
                bb.pump(0.35)
                veid = None
                for eid in set(ba.entities.keys()) - pre_veids:
                    if ba.entities[eid].get("type") == vtype:
                        veid = eid
                        break
                spawned = veid is not None and veid in bb.entities
                mounted = False
                moved_bcast = False
                dismounted = False
                if veid is not None:
                    ba.passenger_updates.clear()
                    bb.passenger_updates.clear()
                    ba.send_interact_entity(veid, hand=0, sneaking=False)
                    ba.pump(0.3)
                    bb.pump(0.3)
                    mounted = (
                        any(p["vehicle_eid"] == veid and ba.eid in p["passengers"] for p in ba.passenger_updates)
                        and any(p["vehicle_eid"] == veid and ba.eid in p["passengers"] for p in bb.passenger_updates)
                    )
                    bb.entity_moves.clear()
                    tx_v, ty_v, tz_v = vx0 + 1.5, float(base_y), vz0 + 0.5
                    ba.send_move_vehicle(tx_v, ty_v, tz_v, 90.0, 0.0)
                    ba.pump(0.25)
                    bb.pump(0.35)
                    moved_bcast = any(
                        m_d.get("eid") == veid and abs(m_d.get("x", 0.0) - tx_v) < 0.2 and abs(m_d.get("z", 0.0) - tz_v) < 0.2
                        for _, m_d in bb.entity_moves
                    )
                    ba.passenger_updates.clear()
                    bb.passenger_updates.clear()
                    ba.send_player_input(0x20)  # shift dismount
                    ba.pump(0.25)
                    bb.pump(0.35)
                    dismounted = (
                        any(p["vehicle_eid"] == veid and len(p["passengers"]) == 0 for p in ba.passenger_updates)
                        and any(p["vehicle_eid"] == veid and len(p["passengers"]) == 0 for p in bb.passenger_updates)
                    )
                veh_results[vname] = (spawned, mounted, moved_bcast, dismounted)

            veh_ok = all(all(v) for v in veh_results.values())
            all_proto_errors.extend(ba.proto_errors)
            all_proto_errors.extend(bb.proto_errors)
            gaps = []
            if not lvl_evt_ok: gaps.append(f"LEVEL_EVENT(2001) missing on peer: {bb.level_events}")
            if not equip_ok: gaps.append(f"SET_EQUIPMENT missing on peer: {bb.equipment_updates}")
            if not animate_ok: gaps.append(f"ANIMATE(0) missing on peer: {bb.animate_events}")
            if not gm_upd_ok: gaps.append(f"PLAYER_INFO_UPDATE(UPDATE_GAME_MODE) missing on peer: {bb.player_info_adds}")
            for vn, vr in veh_results.items():
                if not all(vr):
                    gaps.append(f"Vehicle {vn}: spawned={vr[0]} mounted={vr[1]} moved={vr[2]} dismounted={vr[3]}")
            ok = lvl_evt_ok and equip_ok and animate_ok and gm_upd_ok and veh_ok and len(ba.proto_errors) == 0 and len(bb.proto_errors) == 0
            record(
                "T28_multiplayer_visual_sync_and_vehicles", ok,
                f"lvl2001={lvl_evt_ok}, equip={equip_ok}, animate={animate_ok}, gm_upd={gm_upd_ok}, boat={veh_results['oak_boat']}, cart={veh_results['minecart']}, proto_err={len(ba.proto_errors)+len(bb.proto_errors)}",
                gaps,
            )
            ba.close(); bb.close()
            ba = bb = None
        except Exception as e:
            record("T28_multiplayer_visual_sync_and_vehicles", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if ba: ba.close()
            if bb: bb.close()

        # ======================================================================
        # T29: Snow Golem & Iron Golem Multiblocks + End Portal Frame (12x Eye -> Travel)
        # ======================================================================
        b29: Optional[McBot] = None
        try:
            b29 = McBot("GolemEndBot", port=CRIMSON_PORT)
            login_ready(b29)
            b29.send_command("gamemode survival")
            b29.pump(0.2)

            px = int(math.floor(b29.x))
            pz = int(math.floor(b29.z))
            base_y = int(math.floor(b29.y))
            prepare_flat_pad(b29, px, base_y, pz, r=7)

            # 1) Snow Golem: 2 snow_block + carved_pumpkin placed on top
            sgx, sgy, sgz = px + 3, base_y, pz
            b29.send_command(f"setblock {sgx} {sgy} {sgz} snow_block")
            b29.send_command(f"setblock {sgx} {sgy + 1} {sgz} snow_block")
            b29.pump(0.25)
            clear_inv_and_equip(b29, "carved_pumpkin", 4, ITEM_CARVED_PUMPKIN)
            pre_eids = set(b29.entities.keys())
            b29.send_use_item_on(sgx, sgy + 1, sgz, face=1, hand=0)
            b29.pump(0.4)
            sg_spawned = any(
                b29.entities[eid].get("type") == ENTITY_SNOW_GOLEM
                for eid in set(b29.entities.keys()) - pre_eids
            )
            sg_cleared = (
                b29.get_block(sgx, sgy, sgz) == 0
                and b29.get_block(sgx, sgy + 1, sgz) == 0
                and b29.get_block(sgx, sgy + 2, sgz) == 0
            )
            snow_golem_ok = sg_spawned and sg_cleared

            # 2) Iron Golem: T-shape of 4 iron_block + carved_pumpkin on top
            igx, igy, igz = px - 3, base_y, pz
            b29.send_command(f"setblock {igx} {igy} {igz} iron_block")
            b29.send_command(f"setblock {igx} {igy + 1} {igz} iron_block")
            b29.send_command(f"setblock {igx - 1} {igy + 1} {igz} iron_block")
            b29.send_command(f"setblock {igx + 1} {igy + 1} {igz} iron_block")
            b29.pump(0.25)
            pre_eids = set(b29.entities.keys())
            b29.send_use_item_on(igx, igy + 1, igz, face=1, hand=0)
            b29.pump(0.4)
            ig_spawned = any(
                b29.entities[eid].get("type") == ENTITY_IRON_GOLEM
                for eid in set(b29.entities.keys()) - pre_eids
            )
            ig_cleared = all(
                b29.get_block(x, y, z) == 0
                for x, y, z in [
                    (igx, igy, igz), (igx, igy + 1, igz), (igx, igy + 2, igz),
                    (igx - 1, igy + 1, igz), (igx + 1, igy + 1, igz),
                ]
            )
            iron_golem_ok = ig_spawned and ig_cleared

            # 3) End Portal Frame: 12x empty frames around (epx, base_y, epz) -> 12x ender_eye -> 9x end_portal (11615) -> Overworld <-> End
            epx, epy, epz = px, base_y, pz + 4
            ring_coords = []
            for d in (-1, 0, 1):
                ring_coords.append((epx + d, epy, epz - 2))
                ring_coords.append((epx + d, epy, epz + 2))
                ring_coords.append((epx - 2, epy, epz + d))
                ring_coords.append((epx + 2, epy, epz + d))
            for rx, ry, rz in ring_coords:
                b29.send_command(f"setblock {rx} {ry} {rz} end_portal_frame")
            b29.pump(0.4)

            clear_inv_and_equip(b29, "ender_eye", 16, ITEM_ENDER_EYE)
            for rx, ry, rz in ring_coords:
                b29.send_use_item_on(rx, ry, rz, face=1, hand=0)
                b29.pump(0.06)
            b29.pump(0.4)

            filled_frames = sum(1 for rx, ry, rz in ring_coords if 11616 <= b29.get_block(rx, ry, rz) <= 11619)
            portal_cells = sum(
                1 for dz in (-1, 0, 1) for dx in (-1, 0, 1)
                if b29.get_block(epx + dx, epy, epz + dz) == ST_END_PORTAL
            )

            # Walk into End Portal -> should RESPAWN into minecraft:the_end (16 sections)
            b29.respawns.clear()
            b29.player_positions.clear()
            b29.send_move_pos(epx + 0.5, float(epy), epz + 0.5, True)
            b29.pump(2.5, stop_fn=lambda: b29.dim == "minecraft:the_end" and len(b29.player_positions) > 0 and len(b29.chunks) >= 4)
            in_end_ok = (b29.dim == "minecraft:the_end" and len(b29.respawns) >= 1 and len(b29.chunks) >= 4)

            # Return to Overworld by stepping into an end_portal block in The End
            back_ov_ok = False
            if in_end_ok:
                ex_p = int(math.floor(b29.x))
                ey_p = int(math.floor(b29.y))
                ez_p = int(math.floor(b29.z))
                b29.send_command(f"setblock {ex_p} {ey_p} {ez_p + 1} end_portal")
                b29.pump(0.25)
                b29.respawns.clear()
                # Wait for 80-tick (4.0s) portal cooldown before stepping into return portal
                b29.pump(4.3)
                b29.send_move_pos(ex_p + 0.5, float(ey_p), ez_p + 1.5, True)
                b29.pump(2.0, stop_fn=lambda: b29.dim == "minecraft:overworld" and len(b29.chunks) >= 4)
                back_ov_ok = (b29.dim == "minecraft:overworld" and len(b29.respawns) >= 1)

            all_proto_errors.extend(b29.proto_errors)
            gaps = []
            if not snow_golem_ok: gaps.append(f"Snow Golem failed: spawned={sg_spawned} cleared={sg_cleared}")
            if not iron_golem_ok: gaps.append(f"Iron Golem failed: spawned={ig_spawned} cleared={ig_cleared}")
            if filled_frames != 12 or portal_cells != 9:
                gaps.append(f"End Portal ignition failed: filled_frames={filled_frames}/12 portal_cells={portal_cells}/9")
            if not in_end_ok: gaps.append(f"End Portal travel to End failed: dim={b29.dim} respawns={len(b29.respawns)}")
            if not back_ov_ok: gaps.append(f"End Portal return to Overworld failed: dim={b29.dim}")
            ok = snow_golem_ok and iron_golem_ok and filled_frames == 12 and portal_cells == 9 and in_end_ok and back_ov_ok and len(b29.proto_errors) == 0
            record(
                "T29_golems_and_end_portal_travel", ok,
                f"snow_golem={snow_golem_ok}, iron_golem={iron_golem_ok}, end_portal={filled_frames}/12->{portal_cells}/9, to_end={in_end_ok}, to_overworld={back_ov_ok}, proto_err={len(b29.proto_errors)}",
                gaps,
            )
            b29.close()
            b29 = None
        except Exception as e:
            record("T29_golems_and_end_portal_travel", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b29: b29.close()

        # ======================================================================
        # T30: 8-Bot Concurrent Protocol 779 Stress Test
        # ======================================================================
        try:
            N_BOTS = 8
            bot_status: List[Dict[str, Any]] = [{} for _ in range(N_BOTS)]
            barrier = threading.Barrier(N_BOTS)

            def stress_worker(idx: int):
                bot: Optional[McBot] = None
                st = {"idx": idx, "ok": False, "chunks": 0, "proto_errors": [], "err": ""}
                try:
                    bot = McBot(f"StressBot{idx}", port=CRIMSON_PORT)
                    # Synchronize login burst!
                    try:
                        barrier.wait(timeout=10.0)
                    except threading.BrokenBarrierError:
                        pass
                    bot.login_and_enter_play()
                    bot.pump(2.5, stop_fn=lambda: len(bot.chunks) >= 9)
                    st["chunks"] = len(bot.chunks)
                    st["regs"] = len(bot.config_registries)
                    # 5 movement steps
                    x0, y0, z0 = bot.x, bot.y, bot.z
                    for step in range(1, 6):
                        bot.send_move_pos(x0 + 0.15 * step * (1 if idx % 2 == 0 else -1), y0, z0 + 0.15 * step, True)
                        bot.pump(0.08)
                    # Place + break a block at unique offset
                    bx = int(math.floor(x0)) + (idx - 4)
                    by = int(math.floor(y0))
                    bz = int(math.floor(z0)) + 3
                    bot.send_command(f"setblock {bx} {by} {bz} stone")
                    bot.pump(0.15)
                    bot.send_command(f"setblock {bx} {by} {bz} air")
                    bot.pump(0.15)
                    # Chat broadcast
                    bot.send_chat(f"stress-ping-{idx}")
                    bot.pump(0.35)
                    st["proto_errors"] = list(bot.proto_errors)
                    st["ok"] = (st["chunks"] >= 4 and st["regs"] == 34 and len(bot.proto_errors) == 0)
                except Exception as ex:
                    st["err"] = f"{ex}"
                finally:
                    if bot:
                        bot.close()
                    bot_status[idx] = st

            threads = [threading.Thread(target=stress_worker, args=(i,)) for i in range(N_BOTS)]
            t0 = time.monotonic()
            for t in threads: t.start()
            for t in threads: t.join(timeout=30.0)
            elapsed = time.monotonic() - t0

            ok_cnt = sum(1 for s in bot_status if s.get("ok"))
            tot_chunks = sum(s.get("chunks", 0) for s in bot_status)
            stress_proto_errs = [e for s in bot_status for e in s.get("proto_errors", [])]
            all_proto_errors.extend(stress_proto_errs)
            # Verify server is still alive and responsive after stress burst
            srv_alive = (srv.proc is not None and srv.proc.poll() is None)
            ping_ok = False
            if srv_alive:
                probe = McBot("PostStressPing", port=CRIMSON_PORT)
                try:
                    probe.login_and_enter_play()
                    probe.pump(0.5)
                    ping_ok = (len(probe.config_registries) == 34 and len(probe.proto_errors) == 0)
                finally:
                    probe.close()

            gaps = []
            for s in bot_status:
                if not s.get("ok"):
                    gaps.append(f"StressBot{s.get('idx')}: chunks={s.get('chunks')} regs={s.get('regs')} proto_err={len(s.get('proto_errors', []))} err={s.get('err')}")
            if not srv_alive or not ping_ok:
                gaps.append(f"Server health after stress: alive={srv_alive} ping={ping_ok}")
            ok = (ok_cnt == N_BOTS and len(stress_proto_errs) == 0 and srv_alive and ping_ok)
            record(
                "T30_8bot_concurrent_stress", ok,
                f"bots={ok_cnt}/{N_BOTS}, total_chunks={tot_chunks}, elapsed={elapsed:.2f}s, srv_alive={srv_alive}, post_ping={ping_ok}, proto_err={len(stress_proto_errs)}",
                gaps,
            )
        except Exception as e:
            record("T30_8bot_concurrent_stress", False, f"{e}\n{traceback.format_exc(limit=3)}")

        # ======================================================================
        # T31: Step 4M Data Components (/enchant, Enchanting Table, Anvil,
        #      Grindstone, Durability Damage, Potion Drinking, Restart Persistence)
        # ======================================================================
        b31: Optional[McBot] = None
        b31_re: Optional[McBot] = None
        try:
            b31 = McBot("CompBot31", port=CRIMSON_PORT)
            login_ready(b31)
            b31.send_command("gamemode survival")
            b31.pump(0.2)

            px = int(math.floor(b31.x))
            pz = int(math.floor(b31.z))
            base_y = int(math.floor(b31.y))
            prepare_flat_pad(b31, px, base_y, pz, r=6)

            gaps = []
            checks = []

            # 31a. /enchant sharpness 5, unbreaking 3 on diamond_sword + fortune 3 on pickaxe + protection 4 on chestplate
            clear_inv_and_equip(b31, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
            b31.send_command("enchant sharpness 5")
            b31.send_command("enchant unbreaking 3")
            b31.pump(0.4)
            sw_enchs = b31.inv_slots.get(36, {}).get("components", {}).get("enchantments", {})
            ench_sw_ok = (sw_enchs.get(ENCH_SHARPNESS) == 5 and sw_enchs.get(ENCH_UNBREAKING) == 3)

            # Give pickaxe in fresh slot (slot 37 -> hotbar 1) & enchant fortune 3
            b31.send_command("give diamond_pickaxe 1")
            b31.pump(0.3)
            pk_slot = b31.find_inv_slot(ITEM_DIAMOND_PICKAXE)
            ench_pk_ok = False
            dur_ok = False
            dmg_val = 0
            if pk_slot is not None and 36 <= pk_slot < 45:
                b31.send_set_held_slot(pk_slot - 36)
                b31.held_slot = pk_slot - 36
                b31.pump(0.1)
                # 31b. Test durability damage BEFORE fortune/unbreaking (guaranteed damage=1 on break!)
                b31.send_command(f"setblock {px + 2} {base_y} {pz} stone")
                b31.pump(0.2)
                b31.send_player_action(0, px + 2, base_y, pz, face=1)
                b31.send_player_action(3, px + 2, base_y, pz, face=1)
                b31.pump(0.35)
                dmg_val = b31.inv_slots.get(pk_slot, {}).get("components", {}).get("damage", 0)
                dur_ok = dmg_val >= 1
                # Now enchant fortune 3
                b31.send_command("enchant fortune 3")
                b31.pump(0.3)
                pk_enchs = b31.inv_slots.get(pk_slot, {}).get("components", {}).get("enchantments", {})
                ench_pk_ok = (pk_enchs.get(ENCH_FORTUNE) == 3)

            # Give diamond_chestplate & enchant protection 4
            b31.send_command("give diamond_chestplate 1")
            b31.pump(0.3)
            cp_slot = next((s for s in range(36, 45) if b31.inv_slots.get(s, {}).get("item_id") == ITEM_DIAMOND_CHESTPLATE), None)
            if cp_slot is None:
                # detect newly added chestplate in hotbar
                cp_slot = next((s for s in range(36, 45) if s not in (36, pk_slot) and b31.inv_slots.get(s, {}).get("count", 0) > 0), None)
            ench_cp_ok = False
            if cp_slot is not None:
                b31.send_set_held_slot(cp_slot - 36)
                b31.held_slot = cp_slot - 36
                b31.pump(0.1)
                b31.send_command("enchant protection 4")
                b31.pump(0.3)
                cp_enchs = b31.inv_slots.get(cp_slot, {}).get("components", {}).get("enchantments", {})
                ench_cp_ok = (cp_enchs.get(ENCH_PROTECTION) == 4)

            if ench_sw_ok and ench_pk_ok and ench_cp_ok:
                checks.append("enchant_cmd(sharp5+unb3+fort3+prot4)")
            else:
                gaps.append(f"/enchant failed: sw={sw_enchs} pk_ok={ench_pk_ok} cp_ok={ench_cp_ok}")
            if dur_ok:
                checks.append(f"durability(dmg={dmg_val})")
            else:
                gaps.append(f"durability damage not incremented on survival break (dmg={dmg_val})")

            # 31c. Enchanting Table real roll (put fresh iron_sword + lapis, press button 0)
            b31.send_command("xp add CompBot31 30 levels")
            b31.send_command("give lapis_lazuli 4")
            b31.send_command("give iron_sword 1")
            b31.send_command(f"setblock {px - 2} {base_y} {pz} enchanting_table")
            b31.pump(0.4)
            b31.send_set_held_slot(8)
            cid_e, mt_e = open_menu_at(b31, px - 2, base_y, pz, wait=0.7)
            etable_ok = False
            if cid_e > 0 and mt_e == MENU_ENCHANTMENT:
                # Slots: 0=item, 1=lapis, 2..28=main, 29..37=hotbar
                lap_s = next((s for s in range(2, 38) if b31.open_slots.get(s, {}).get("item_id") == ITEM_LAPIS_LAZULI), None)
                isw_s = next((s for s in range(2, 38) if b31.open_slots.get(s, {}).get("item_id") not in (0, None, ITEM_DIAMOND_SWORD, ITEM_DIAMOND_PICKAXE, ITEM_LAPIS_LAZULI, ITEM_DIAMOND_CHESTPLATE) and b31.open_slots.get(s, {}).get("count", 0) > 0), None)
                if lap_s is not None and isw_s is not None:
                    b31.send_container_click(cid_e, isw_s, 0, 0, 0); b31.pump(0.08)
                    b31.send_container_click(cid_e, 0, 0, 0, 0); b31.pump(0.08)
                    b31.send_container_click(cid_e, lap_s, 0, 0, 0); b31.pump(0.08)
                    b31.send_container_click(cid_e, 1, 0, 0, 0); b31.pump(0.12)
                    b31.send_container_button(cid_e, 0)
                    b31.pump(0.3)
                    rolled_enchs = b31.open_slots.get(0, {}).get("components", {}).get("enchantments", {})
                    etable_ok = len(rolled_enchs) >= 1
                    # Take enchanted iron sword back out to inv
                    b31.send_container_click(cid_e, 0, 0, 0, 0); b31.pump(0.08)
                    b31.send_container_click(cid_e, isw_s, 0, 0, 0); b31.pump(0.08)
                b31.send_container_close(cid_e); b31.pump(0.15)
            if etable_ok:
                checks.append("enchanting_table(rolled)")
            else:
                gaps.append(f"enchanting_table roll failed: cid={cid_e} menu={mt_e}")

            # 31d. Anvil combine + repair_cost (id=19)
            b31.send_command("give diamond_sword 1")
            b31.pump(0.3)
            # Find the 2nd (unenchanted) diamond_sword in hotbar/main and enchant fire_aspect 2
            sw2_slot = next((s for s in list(range(37, 45)) + list(range(9, 36)) if b31.inv_slots.get(s, {}).get("item_id") == ITEM_DIAMOND_SWORD and not b31.inv_slots.get(s, {}).get("components", {}).get("enchantments")), None)
            if sw2_slot is not None and 36 <= sw2_slot < 45:
                b31.send_set_held_slot(sw2_slot - 36); b31.pump(0.08)
                b31.send_command("enchant fire_aspect 2"); b31.pump(0.3)
            b31.send_command(f"setblock {px - 2} {base_y} {pz + 1} anvil")
            b31.pump(0.25)
            b31.send_set_held_slot(8)
            cid_a, mt_a = open_menu_at(b31, px - 2, base_y, pz + 1, wait=0.7)
            anvil_ok = False
            anvil_rc = 0
            if cid_a > 0 and mt_a == MENU_ANVIL:
                # Slots: 0=left, 1=right, 2=out, 3..29=main, 30..38=hotbar (30 = slot 36)
                sw_slots = [s for s in range(3, 39) if b31.open_slots.get(s, {}).get("item_id") == ITEM_DIAMOND_SWORD]
                if len(sw_slots) >= 2:
                    b31.send_container_click(cid_a, sw_slots[0], 0, 0, 0); b31.pump(0.08)
                    b31.send_container_click(cid_a, 0, 0, 0, 0); b31.pump(0.08)
                    b31.send_container_click(cid_a, sw_slots[1], 0, 0, 0); b31.pump(0.08)
                    b31.send_container_click(cid_a, 1, 0, 0, 0); b31.pump(0.2)
                    out_st = b31.open_slots.get(2, {})
                    out_comps = out_st.get("components", {})
                    anvil_rc = out_comps.get("repair_cost", 0)
                    anvil_enchs = out_comps.get("enchantments", {})
                    anvil_ok = (out_st.get("item_id") == ITEM_DIAMOND_SWORD and anvil_rc >= 1 and len(anvil_enchs) >= 2)
                    if anvil_ok:
                        # Take combined sword into hotbar slot 0 (menu slot 30)
                        b31.send_container_click(cid_a, 2, 0, 0, 0); b31.pump(0.1)
                        b31.send_container_click(cid_a, 30, 0, 0, 0); b31.pump(0.15)
                b31.send_container_close(cid_a); b31.pump(0.15)
            if anvil_ok:
                checks.append(f"anvil(rc={anvil_rc})")
            else:
                gaps.append(f"anvil combine failed: cid={cid_a} menu={mt_a} rc={anvil_rc}")

            # 31e. Grindstone strip enchantments (specifically strip the chestplate or iron_sword — keep combined sword AND damaged pickaxe intact for 31g!)
            b31.send_command(f"setblock {px - 2} {base_y} {pz + 2} grindstone")
            b31.pump(0.25)
            cid_g, mt_g = open_menu_at(b31, px - 2, base_y, pz + 2, wait=1.0)
            grind_ok = False
            if cid_g > 0 and mt_g == MENU_GRINDSTONE:
                gs_s = next((s for s in range(3, 39) if b31.open_slots.get(s, {}).get("item_id") not in (ITEM_DIAMOND_SWORD, ITEM_DIAMOND_PICKAXE) and b31.open_slots.get(s, {}).get("components", {}).get("enchantments")), None)
                if gs_s is not None:
                    b31.send_container_click(cid_g, gs_s, 0, 0, 0); b31.pump(0.08)
                    b31.send_container_click(cid_g, 0, 0, 0, 0); b31.pump(0.2)
                    g_out = b31.open_slots.get(2, {})
                    g_enchs = g_out.get("components", {}).get("enchantments", {})
                    grind_ok = (g_out.get("count", 0) > 0 and len(g_enchs) == 0)
                    if grind_ok:
                        b31.send_container_click(cid_g, 2, 0, 0, 0); b31.pump(0.1)
                        b31.send_container_click(cid_g, gs_s, 0, 0, 0); b31.pump(0.1)
                b31.send_container_close(cid_g); b31.pump(0.15)
            if grind_ok:
                checks.append("grindstone(stripped)")
            else:
                gaps.append(f"grindstone strip failed: cid={cid_g} menu={mt_g}")

            # 31f. Potion drinking (speed_potion -> potion_contents id=54 potion_id=13 -> Speed effect + glass_bottle=1294)
            b31.mob_effects_added.clear()
            b31.send_command("give speed_potion 1")
            b31.pump(0.35)
            pot_s = next((s for s in range(36, 45) if b31.inv_slots.get(s, {}).get("item_id") == ITEM_POTION), None)
            if pot_s is None:
                # If hotbar was full, swap from main inv into hotbar slot 7 (slot 43)
                ms = next((s for s in range(9, 36) if b31.inv_slots.get(s, {}).get("item_id") == ITEM_POTION), None)
                if ms is not None:
                    b31.send_container_click(0, ms, 0, 0, b31.inv_state_id); b31.pump(0.08)
                    b31.send_container_click(0, 43, 0, 0, b31.inv_state_id); b31.pump(0.08)
                    b31.send_container_click(0, ms, 0, 0, b31.inv_state_id); b31.pump(0.08)
                    pot_s = 43
            pot_ok = False
            pot_comp = None
            if pot_s is not None:
                pot_comp = b31.inv_slots.get(pot_s, {}).get("components", {}).get("potion_contents")
                pot_pid = pot_comp.get("potion_id") if isinstance(pot_comp, dict) else pot_comp
                b31.send_set_held_slot(pot_s - 36); b31.pump(0.08)
                b31.send_use_item(0, 0.0, 0.0)
                b31.pump(0.35)
                after_pot = b31.inv_slots.get(pot_s, {}).get("item_id", 0)
                pot_ok = (pot_pid == 13 and len(b31.mob_effects_added) > 0 and after_pot == ITEM_GLASS_BOTTLE)
            if pot_ok:
                checks.append("potion_drink(speed+bottle)")
            else:
                gaps.append(f"potion drink failed: slot={pot_s} potion_contents={pot_comp} effects={len(b31.mob_effects_added)}")

            # 31g. Restart persistence of Data Components (enchantments + damage + repair_cost!)
            pre_sword = b31.inv_slots.get(36, {})
            pre_pick = b31.inv_slots.get(pk_slot, {}) if pk_slot is not None else {}
            b31.send_command("save-all")
            b31.pump(0.4)
            all_proto_errors.extend(b31.proto_errors)
            b31.close()
            b31 = None
            time.sleep(0.25)

            srv.stop()
            time.sleep(0.25)
            srv.start(preserve_world=True)

            b31_re = McBot("CompBot31", port=CRIMSON_PORT)
            login_ready(b31_re)
            post_sword = b31_re.inv_slots.get(36, {})
            post_pick = b31_re.inv_slots.get(pk_slot, {}) if pk_slot is not None else {}
            pers_sw_ok = (
                post_sword.get("item_id") == pre_sword.get("item_id")
                and post_sword.get("components", {}).get("enchantments") == pre_sword.get("components", {}).get("enchantments")
                and bool(post_sword.get("components", {}).get("enchantments"))
                and post_sword.get("components", {}).get("repair_cost", 0) == pre_sword.get("components", {}).get("repair_cost", 0)
            )
            pers_pk_ok = (
                post_pick.get("components", {}).get("damage", 0) == pre_pick.get("components", {}).get("damage", 0)
                and post_pick.get("components", {}).get("damage", 0) >= 1
            )
            if pers_sw_ok and pers_pk_ok:
                checks.append("persist_components(ench+rc+dmg)")
            else:
                gaps.append(f"component persistence failed: pre_sw={pre_sword} post_sw={post_sword} pre_pk={pre_pick} post_pk={post_pick}")

            all_proto_errors.extend(b31_re.proto_errors)
            ok = (len(gaps) == 0 and len(b31_re.proto_errors) == 0)
            record(
                "T31_data_components_enchant_anvil_grindstone_potion", ok,
                f"checks={checks}, proto_err={len(b31_re.proto_errors)}",
                gaps,
            )
            b31_re.close()
            b31_re = None
        except Exception as e:
            record("T31_data_components_enchant_anvil_grindstone_potion", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b31: b31.close()
            if b31_re: b31_re.close()

        # ======================================================================
        # T32: Step 4N — Chunk Block Entities, Brewing potion_id, Milk Bucket,
        #      Slime Split, Wolf Tame, Cow Breed, Wither & Ender Dragon Bosses
        # ======================================================================
        b32: Optional[McBot] = None
        try:
            b32 = McBot("BossBot32", port=CRIMSON_PORT)
            login_ready(b32)
            b32.send_command("gamemode survival")
            b32.pump(0.25)

            px = int(math.floor(b32.x))
            pz = int(math.floor(b32.z))
            base_y = int(math.floor(b32.y))
            prepare_flat_pad(b32, px, base_y, pz, r=7)

            checks: List[str] = []
            gaps: List[str] = []

            # 32a. LEVEL_CHUNK_WITH_LIGHT block_entities count > 0 on generated chunks (or after placing chest/furnace/sign + reconnect)
            total_be = sum(len(ch.get("block_entities", [])) for ch in b32.chunks.values())
            if total_be == 0:
                b32.send_command(f"setblock {px + 3} {base_y} {pz + 3} chest")
                b32.send_command(f"setblock {px + 4} {base_y} {pz + 3} furnace")
                b32.pump(0.25)
                b32.close()
                b32 = McBot("BossBot32", port=CRIMSON_PORT)
                login_ready(b32)
                total_be = sum(len(ch.get("block_entities", [])) for ch in b32.chunks.values())
            if total_be > 0:
                checks.append(f"chunk_be({total_be})")
            else:
                gaps.append("LEVEL_CHUNK_WITH_LIGHT block_entities=0 across all chunks")

            # 32b. Brewing Stand preserves potion_id (water_bottle potion_id=0 + nether_wart + blaze_powder) + milk_bucket clears effect -> bucket(1151)
            bx_br, by_br, bz_br = px - 2, base_y, pz - 2
            b32.send_command(f"setblock {bx_br} {by_br} {bz_br} brewing_stand")
            b32.send_command("clear")
            b32.pump(0.2)
            b32.send_command("give water_bottle 1")
            b32.send_command("give nether_wart 1")
            b32.send_command("give blaze_powder 1")
            b32.pump(0.6)
            b32.send_set_held_slot(8)
            cid_br, mt_br = open_menu_at(b32, bx_br, by_br, bz_br)
            brew_ok = False
            brew_detail = ""
            if cid_br > 0 and mt_br == MENU_BREWING_STAND:
                # Slots: 0..2=bottles, 3=ingredient, 4=fuel, 5..31=main, 32..40=hotbar
                wb_s = next((s for s in range(5, 41) if b32.open_slots.get(s, {}).get("item_id") == ITEM_POTION), None)
                nw_s = next((s for s in range(5, 41) if b32.open_slots.get(s, {}).get("item_id") == ITEM_NETHER_WART), None)
                bp_s = next((s for s in range(5, 41) if b32.open_slots.get(s, {}).get("item_id") == ITEM_BLAZE_POWDER), None)
                if wb_s is not None and nw_s is not None and bp_s is not None:
                    b32.send_container_click(cid_br, wb_s, 0, 0, 0); b32.pump(0.15)
                    b32.send_container_click(cid_br, 0, 0, 0, 0); b32.pump(0.2)
                    b32.send_container_click(cid_br, nw_s, 0, 0, 0); b32.pump(0.15)
                    b32.send_container_click(cid_br, 3, 0, 0, 0); b32.pump(0.2)
                    b32.send_container_click(cid_br, bp_s, 0, 0, 0); b32.pump(0.15)
                    b32.send_container_click(cid_br, 4, 0, 0, 0); b32.pump(0.45)
                    slot0 = b32.open_slots.get(0, {})
                    p0 = slot0.get("components", {}).get("potion_contents")
                    p0_id = p0.get("potion_id") if isinstance(p0, dict) else p0
                    # Confirm potion_id component preserved in brewing stand slot 0 (0=water or 3=awkward) AND brewing timer/fuel active
                    bt_val = b32.container_data.get((cid_br, 0), 0)
                    fl_val = b32.container_data.get((cid_br, 1), 0)
                    brew_ok = (slot0.get("item_id") == ITEM_POTION and p0_id in (0, 3) and (bt_val > 0 or fl_val > 0))
                    brew_detail = f"p0={p0_id},bt={bt_val},fl={fl_val},s0={slot0.get('item_id')}"
                else:
                    brew_detail = f"missing_slots(wb={wb_s},nw={nw_s},bp={bp_s})"
                b32.send_container_close(cid_br); b32.pump(0.15)
            if brew_ok:
                checks.append(f"brewing({brew_detail})")
            else:
                gaps.append(f"brewing stand potion_id check failed: cid={cid_br} menu={mt_br} {brew_detail}")

            # Milk bucket clears active effect -> returns empty bucket(1151)
            b32.mob_effects_removed.clear()
            b32.send_command("effect give BossBot32 speed 30 0")
            b32.pump(0.25)
            clear_inv_and_equip(b32, "milk_bucket", 1, ITEM_MILK_BUCKET)
            b32.send_use_item(0, 0.0, 0.0)
            b32.pump(0.35)
            milk_after = b32.inv_slots.get(36, {}).get("item_id", 0)
            if len(b32.mob_effects_removed) > 0 and milk_after == ITEM_BUCKET:
                checks.append("milk_bucket(cleared->bucket)")
            else:
                gaps.append(f"milk_bucket failed: removed={len(b32.mob_effects_removed)} after_item={milk_after}")

            # 32c. Slime split on death + Wolf taming (bone -> ENTITY_EVENT 7) + Cow breeding (wheat -> ENTITY_EVENT 18 + baby cow)
            clear_inv_and_equip(b32, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
            b32.send_command("enchant sharpness 5")
            b32.pump(0.2)
            pre_slimes = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_SLIME}
            b32.send_command(f"summon slime {px + 2} {base_y} {pz}")
            b32.pump(0.35)
            new_slimes = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_SLIME} - pre_slimes
            slime_split_ok = False
            if new_slimes:
                s_eid = next(iter(new_slimes))
                b32.removed_eids.clear()
                for _ in range(10):
                    if s_eid in b32.removed_eids:
                        break
                    b32.send_attack(s_eid)
                    b32.pump(0.18)
                b32.pump(0.3)
                child_slimes = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_SLIME} - pre_slimes - {s_eid}
                slime_split_ok = (s_eid in b32.removed_eids and len(child_slimes) >= 2)
            if slime_split_ok:
                checks.append(f"slime_split({len(child_slimes)})")
            else:
                gaps.append(f"slime split failed: spawned={new_slimes}")

            # Wolf taming with bone (1240) -> ENTITY_EVENT 7 (tame hearts)
            pre_wolves = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_WOLF}
            b32.send_command(f"summon wolf {px + 2} {base_y} {pz + 2}")
            b32.pump(0.35)
            new_wolves = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_WOLF} - pre_wolves
            wolf_ok = False
            if new_wolves:
                w_eid = next(iter(new_wolves))
                clear_inv_and_equip(b32, "bone", 16, ITEM_BONE)
                b32.entity_events.clear()
                for _ in range(12):
                    if any(eid == w_eid and ev == 7 for eid, ev in b32.entity_events):
                        wolf_ok = True
                        break
                    b32.send_interact_entity(w_eid, hand=0)
                    b32.pump(0.15)
            if wolf_ok:
                checks.append("wolf_tamed(ev7)")
            else:
                gaps.append(f"wolf taming failed: wolves={new_wolves} events={b32.entity_events[-6:]}")

            # Cow breeding with wheat (1089) -> ENTITY_EVENT 18 + baby cow spawned!
            pre_cows = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_COW}
            b32.send_command(f"summon cow {px - 2} {base_y} {pz + 2}")
            b32.send_command(f"summon cow {px - 1} {base_y} {pz + 2}")
            b32.pump(0.4)
            pair_cows = sorted({eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_COW} - pre_cows)
            breed_ok = False
            if len(pair_cows) >= 2:
                clear_inv_and_equip(b32, "wheat", 8, ITEM_WHEAT)
                b32.entity_events.clear()
                b32.send_interact_entity(pair_cows[0], hand=0)
                b32.pump(0.2)
                b32.send_interact_entity(pair_cows[1], hand=0)
                b32.pump(0.45)
                post_cows = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_COW} - pre_cows - set(pair_cows)
                has_ev18 = any(ev == 18 for _, ev in b32.entity_events)
                breed_ok = (has_ev18 and len(post_cows) >= 1)
            if breed_ok:
                checks.append("cow_breed(ev18+baby)")
            else:
                gaps.append(f"cow breeding failed: pair={pair_cows} evs={b32.entity_events[-6:]}")

            # 32d. Wither multiblock summon (4x soul_sand + 3x wither_skeleton_skull) -> BOSS_EVENT Add, UpdateProgress, Remove + Nether Star(1416)
            wx, wy, wz = px, base_y, pz - 4
            b32.send_command(f"fill {wx - 2} {wy} {wz - 1} {wx + 2} {wy + 3} {wz + 1} air")
            b32.send_command(f"setblock {wx} {wy} {wz} soul_sand")
            b32.send_command(f"setblock {wx} {wy + 1} {wz} soul_sand")
            b32.send_command(f"setblock {wx - 1} {wy + 1} {wz} soul_sand")
            b32.send_command(f"setblock {wx + 1} {wy + 1} {wz} soul_sand")
            b32.send_command(f"setblock {wx - 1} {wy + 2} {wz} wither_skeleton_skull")
            b32.send_command(f"setblock {wx + 1} {wy + 2} {wz} wither_skeleton_skull")
            b32.pump(0.35)
            clear_inv_and_equip(b32, "wither_skeleton_skull", 2, ITEM_WITHER_SKELETON_SKULL)
            b32.boss_events.clear()
            pre_withers = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_WITHER}
            b32.send_use_item_on(wx, wy + 1, wz, face=1, hand=0)
            b32.pump(0.5)
            new_withers = {eid for eid, e in b32.entities.items() if e.get("type") == ENTITY_WITHER} - pre_withers
            wither_add = any(be.get("action") == 0 for be in b32.boss_events)
            wither_prog = False
            wither_rem = False
            wither_star = False
            if new_withers:
                wid = next(iter(new_withers))
                # Wither is undead (300 HP): Smite 5 diamond sword deals ~19.5 dmg/hit -> ~16 hits!
                clear_inv_and_equip(b32, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
                b32.send_command("enchant smite 5"); b32.pump(0.25)
                b32.send_command("gamemode creative"); b32.pump(0.15)  # stay alive during fight
                b32.removed_eids.clear()
                pre_items = set(b32.entities.keys())
                for _ in range(45):
                    if wid in b32.removed_eids:
                        break
                    we = b32.entities.get(wid)
                    if we:
                        b32.send_move_pos(we["x"], we["y"], we["z"] + 1.5, True)
                    b32.send_attack(wid)
                    b32.pump(0.55, stop_fn=lambda: wid in b32.removed_eids)
                b32.pump(0.5)
                wither_prog = any(be.get("action") == 2 for be in b32.boss_events)
                wither_rem = any(be.get("action") == 1 for be in b32.boss_events)
                for eid in set(b32.entities.keys()) - pre_items:
                    if b32.entities[eid].get("type") == ENTITY_ITEM:
                        sl = b32.entity_meta.get(eid, {}).get(8, {})
                        if isinstance(sl, dict) and sl.get("item_id") == ITEM_NETHER_STAR:
                            wither_star = True
                            break
                if not wither_star and b32.find_inv_slot(ITEM_NETHER_STAR) is not None:
                    wither_star = True
                # Always ensure no leftover Wither survives in Overworld to snipe T33/T34 bots!
                if wid not in b32.removed_eids:
                    b32.send_command("kill @e[type=wither]"); b32.pump(0.3)
            if wither_add and wither_prog and wither_rem and wither_star:
                checks.append("wither(add+prog+rem+star)")
            else:
                gaps.append(f"wither boss failed: spawned={len(new_withers)} add={wither_add} prog={wither_prog} rem={wither_rem} star={wither_star}")

            # 32e. Entering The End auto-spawns Ender Dragon (type=44) + emits BOSS_EVENT Add!
            b32.boss_events.clear()
            b32.send_command("dim end")
            b32.pump(2.5, stop_fn=lambda: any(e.get("type") == ENTITY_ENDER_DRAGON for e in b32.entities.values()) and any(be.get("action") == 0 for be in b32.boss_events))
            has_dragon = any(e.get("type") == ENTITY_ENDER_DRAGON for e in b32.entities.values())
            dragon_boss = any(be.get("action") == 0 for be in b32.boss_events)
            if has_dragon and dragon_boss:
                checks.append("ender_dragon(spawn+bossbar)")
            else:
                gaps.append(f"ender_dragon failed: dim={b32.dim} has_dragon={has_dragon} bossbar={dragon_boss}")

            all_proto_errors.extend(b32.proto_errors)
            ok = (len(gaps) == 0 and len(b32.proto_errors) == 0)
            record(
                "T32_step4n_block_entities_brewing_mob_ai_bosses", ok,
                f"checks={checks}, proto_err={len(b32.proto_errors)}",
                gaps,
            )
            b32.close()
            b32 = None
        except Exception as e:
            record("T32_step4n_block_entities_brewing_mob_ai_bosses", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b32: b32.close()

        # ======================================================================
        # T33: Step 4O — Advancements, Totem, Golden Apple, Beacon, Sign, Jukebox
        # ======================================================================
        b33: Optional[McBot] = None
        try:
            b33 = McBot("Step4OBot", port=CRIMSON_PORT)
            login_ready(b33)
            b33.send_command("gamemode survival")
            b33.pump(0.25)

            px = int(math.floor(b33.x))
            pz = int(math.floor(b33.z))
            base_y = int(math.floor(b33.y))
            prepare_flat_pad(b33, px, base_y, pz, r=6)

            checks33: List[str] = []
            gaps33: List[str] = []

            # 33a. enter_play sent CB 134 UPDATE_ADVANCEMENTS (0 decode errors)
            if len(b33.advancement_updates) >= 1:
                checks33.append(f"advancements(n={len(b33.advancement_updates)},reset={b33.advancement_updates[0].get('reset')})")
            else:
                gaps33.append("no CB 134 UPDATE_ADVANCEMENTS received on enter_play")

            # 33b. Totem of Undying (1479) saves player from fatal damage (hp=1.0, ENTITY_EVENT 35, Regen+Abs+FireRes)
            clear_inv_and_equip(b33, "totem_of_undying", 1, ITEM_TOTEM_OF_UNDYING)
            b33.entity_events.clear()
            b33.mob_effects_added.clear()
            # Trigger lethal fall damage (>23 blocks)
            b33.send_move_pos(px + 0.5, float(base_y) + 28.0, pz + 0.5, False)
            b33.pump(0.15)
            b33.send_move_pos(px + 0.5, float(base_y), pz + 0.5, True)
            b33.pump(0.45)
            has_ev35 = any(ev == 35 for _, ev in b33.entity_events)
            eff_set = {e["effect"] for e in b33.mob_effects_added}
            totem_ok = (has_ev35 and b33.health >= 0.5 and 9 in eff_set and 21 in eff_set and 11 in eff_set)
            if totem_ok:
                checks33.append(f"totem(ev35,hp={b33.health:.1f},effs={sorted(eff_set)})")
            else:
                gaps33.append(f"totem failed: ev35={has_ev35} hp={b33.health:.1f} effs={sorted(eff_set)}")

            # 33c. Golden Apple (1123) grants Regeneration(9) + Absorption(21)
            # Heal back to full HP first so no natural mob one-shots Step4OBot at 1.3 HP before Beacon!
            b33.send_command("heal")
            b33.send_command("effect clear Step4OBot")
            b33.pump(0.25)
            b33.mob_effects_added.clear()
            ga_held = clear_inv_and_equip(b33, "golden_apple", 1, ITEM_GOLDEN_APPLE)
            b33.send_use_item(0, 0.0, 0.0)
            b33.pump(0.4)
            gapple_effs = {e["effect"] for e in b33.mob_effects_added}
            if 9 in gapple_effs and 21 in gapple_effs:
                checks33.append("golden_apple(regen+abs)")
            else:
                gaps33.append(f"golden_apple failed: held={ga_held} food={b33.food} slot36={b33.inv_slots.get(36)} effs={sorted(gapple_effs)}")

            # 33d. Beacon (MENU_BEACON=10) on 3x3 iron_block base -> level>=1 + SB 53 SET_BEACON -> aura effect
            bx_bc, by_bc, bz_bc = px + 3, base_y, pz
            b33.send_command(f"fill {bx_bc - 1} {by_bc - 1} {bz_bc - 1} {bx_bc + 1} {by_bc - 1} {bz_bc + 1} iron_block")
            b33.send_command(f"setblock {bx_bc} {by_bc} {bz_bc} beacon")
            b33.pump(0.35)
            b33.send_set_held_slot(8)
            cid_bc, mt_bc = open_menu_at(b33, bx_bc, by_bc, bz_bc, need_slots=False)
            b33.pump(0.25)
            bc_lvl = b33.container_data.get((cid_bc, 0), 0)
            bc_ok = False
            if cid_bc > 0 and mt_bc == MENU_BEACON and bc_lvl >= 1:
                b33.send_set_beacon(0, None)  # Speed (0)
                b33.pump(0.25)
                bc_p = b33.container_data.get((cid_bc, 1), -1)
                b33.send_container_close(cid_bc)
                # Beacon aura ticks every 80 ticks (4.0s) — wait up to 5.5s for Speed(0)
                b33.mob_effects_added.clear()
                b33.pump(5.5, stop_fn=lambda: any(e["effect"] == 0 for e in b33.mob_effects_added))
                bc_aura = any(e["effect"] == 0 for e in b33.mob_effects_added)
                bc_ok = (bc_p == 0 and bc_aura)
            if bc_ok:
                checks33.append(f"beacon(lvl={bc_lvl},speed_aura)")
            else:
                gaps33.append(f"beacon failed: cid={cid_bc} menu={mt_bc} lvl={bc_lvl} data={b33.container_data} effs={b33.mob_effects_added}")

            # 33e. Sign right-click -> CB 62 OPEN_SIGN_EDITOR + SB 62 SIGN_UPDATE -> CB 7 BLOCK_ENTITY_DATA with front_text!
            sx_sg, sy_sg, sz_sg = px - 2, base_y, pz + 2
            b33.send_command(f"setblock {sx_sg} {sy_sg} {sz_sg} oak_sign")
            b33.pump(0.25)
            b33.open_sign_editors.clear()
            b33.block_entity_updates.clear()
            b33.send_set_held_slot(8)
            b33.send_use_item_on(sx_sg, sy_sg, sz_sg, face=1, hand=0)
            b33.pump(0.5, stop_fn=lambda: len(b33.open_sign_editors) > 0)
            sign_opened = any(e.get("pos") == (sx_sg, sy_sg, sz_sg) for e in b33.open_sign_editors)
            sign_saved = False
            if sign_opened:
                b33.send_sign_update(sx_sg, sy_sg, sz_sg, ["Hello", "Crimson", "26.4.1", "!"], is_front=True)
                b33.pump(0.5, stop_fn=lambda: len(b33.block_entity_updates) > 0)
                for beu in b33.block_entity_updates:
                    if beu.get("pos") == (sx_sg, sy_sg, sz_sg):
                        ft = beu.get("nbt", {}).get("front_text", {}).get("messages", [])
                        if ft == ["Hello", "Crimson", "26.4.1", "!"]:
                            sign_saved = True
                            break
            if sign_opened and sign_saved:
                checks33.append("sign(open+front_text)")
            else:
                gaps33.append(f"sign failed: opened={sign_opened} saved={sign_saved} be={b33.block_entity_updates[-2:]}")

            # 33f. Jukebox + music_disc_cat(1486) -> LEVEL_EVENT 1010, 2nd click ejects -> LEVEL_EVENT 1011!
            jx, jy, jz = px - 2, base_y, pz - 2
            b33.send_command(f"setblock {jx} {jy} {jz} jukebox")
            b33.pump(0.25)
            clear_inv_and_equip(b33, "music_disc_cat", 1, ITEM_MUSIC_DISC_CAT)
            b33.level_events.clear()
            b33.send_use_item_on(jx, jy, jz, face=1, hand=0)
            b33.pump(0.4)
            play_1010 = any(ev.get("event") == 1010 and ev.get("pos") == (jx, jy, jz) for ev in b33.level_events)
            b33.send_use_item_on(jx, jy, jz, face=1, hand=0)
            b33.pump(0.4)
            stop_1011 = any(ev.get("event") == 1011 and ev.get("pos") == (jx, jy, jz) for ev in b33.level_events)
            if play_1010 and stop_1011:
                checks33.append("jukebox(1010+1011)")
            else:
                gaps33.append(f"jukebox failed: play_1010={play_1010} stop_1011={stop_1011} evs={b33.level_events[-4:]}")

            all_proto_errors.extend(b33.proto_errors)
            ok33 = (len(gaps33) == 0 and len(b33.proto_errors) == 0)
            record(
                "T33_step4o_totem_gapple_beacon_sign_jukebox_advancements", ok33,
                f"checks={checks33}, proto_err={len(b33.proto_errors)}",
                gaps33,
            )
            b33.close()
            b33 = None
        except Exception as e:
            record("T33_step4o_totem_gapple_beacon_sign_jukebox_advancements", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b33: b33.close()

        # ======================================================================
        # T34: Steps 4P + 4Q — Anvil custom_name, Mending, Smite/FireAspect/Thorns,
        #      /kill @e[type=cow], End Crystal, Sculk Catalyst, Crafter autocraft
        # ======================================================================
        b34: Optional[McBot] = None
        try:
            b34 = McBot("Step4PQBot", port=CRIMSON_PORT)
            login_ready(b34)
            b34.send_command("gamemode survival")
            b34.pump(0.25)
            px = int(math.floor(b34.x))
            pz = int(math.floor(b34.z))
            base_y = int(math.floor(b34.y))
            prepare_flat_pad(b34, px, base_y, pz, r=7)

            checks34: List[str] = []
            gaps34: List[str] = []

            # 34a. Anvil minecraft:custom_name (id=6) rename round-trip
            b34.send_command("xp add Step4PQBot 20 levels")
            b34.send_command(f"setblock {px + 2} {base_y} {pz} anvil")
            clear_inv_and_equip(b34, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
            b34.pump(0.25)
            b34.send_set_held_slot(8)
            cid_rn, mt_rn = open_menu_at(b34, px + 2, base_y, pz)
            rename_ok = False
            got_name = None
            if cid_rn > 0 and mt_rn == MENU_ANVIL:
                sw_s = next((s for s in range(3, 39) if b34.open_slots.get(s, {}).get("item_id") == ITEM_DIAMOND_SWORD), None)
                if sw_s is not None:
                    b34.send_container_click(cid_rn, sw_s, 0, 0, 0); b34.pump(0.08)
                    b34.send_container_click(cid_rn, 0, 0, 0, 0); b34.pump(0.1)
                    b34.send_rename_item("Excalibur")
                    b34.pump(0.25)
                    out_rn = b34.open_slots.get(2, {})
                    got_name = out_rn.get("components", {}).get("custom_name")
                    if got_name == "Excalibur":
                        # Take renamed sword back into hotbar slot 0 (menu slot 30)
                        b34.send_container_click(cid_rn, 2, 0, 0, 0); b34.pump(0.1)
                        b34.send_container_click(cid_rn, 30, 0, 0, 0); b34.pump(0.15)
                        rename_ok = True
                b34.send_container_close(cid_rn); b34.pump(0.15)
            if rename_ok and b34.inv_slots.get(36, {}).get("components", {}).get("custom_name") == "Excalibur":
                checks34.append("anvil_rename(Excalibur)")
            else:
                gaps34.append(f"anvil custom_name failed: got={got_name} slot36={b34.inv_slots.get(36)}")

            # 34b. Mending (23) XP durability repair
            clear_inv_and_equip(b34, "diamond_pickaxe", 1, ITEM_DIAMOND_PICKAXE)
            b34.send_command(f"setblock {px + 2} {base_y} {pz + 1} stone")
            b34.pump(0.25)
            b34.send_player_action(0, px + 2, base_y, pz + 1, face=1)
            b34.send_player_action(3, px + 2, base_y, pz + 1, face=1)
            b34.pump(0.6, stop_fn=lambda: b34.inv_slots.get(36, {}).get("components", {}).get("damage", 0) >= 1)
            dmg_pre = b34.inv_slots.get(36, {}).get("components", {}).get("damage", 0)
            b34.send_command("enchant mending 1")
            b34.pump(0.25)
            b34.send_command("xp add Step4PQBot 50 points")
            b34.pump(0.35)
            dmg_post = b34.inv_slots.get(36, {}).get("components", {}).get("damage", 0)
            if dmg_pre >= 1 and dmg_post < dmg_pre:
                checks34.append(f"mending(dmg {dmg_pre}->{dmg_post})")
            else:
                gaps34.append(f"mending repair failed: dmg {dmg_pre}->{dmg_post} slot36={b34.inv_slots.get(36)}")

            # 34c. Smite (35) + Fire Aspect (10) + Thorns (39) + /kill @e[type=cow]
            clear_inv_and_equip(b34, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
            b34.send_command("enchant smite 5")
            b34.send_command("enchant fire_aspect 2")
            b34.pump(0.3)
            sw_e34 = b34.inv_slots.get(36, {}).get("components", {}).get("enchantments", {})
            clear_inv_and_equip(b34, "diamond_chestplate", 1, ITEM_DIAMOND_CHESTPLATE)
            b34.pump(0.3, stop_fn=lambda: b34.inv_slots.get(36, {}).get("item_id") == ITEM_DIAMOND_CHESTPLATE)
            b34.send_command("enchant thorns 3")
            b34.pump(0.35, stop_fn=lambda: ENCH_THORNS in b34.inv_slots.get(36, {}).get("components", {}).get("enchantments", {}))
            cp_e34 = b34.inv_slots.get(36, {}).get("components", {}).get("enchantments", {})
            ench34_ok = (sw_e34.get(ENCH_SMITE) == 5 and sw_e34.get(ENCH_FIRE_ASPECT) == 2 and cp_e34.get(ENCH_THORNS) == 3)

            b34.send_command(f"summon cow {px - 3} {base_y} {pz}")
            b34.pump(0.35)
            cows_before = [eid for eid, e in b34.entities.items() if e.get("type") == ENTITY_COW]
            b34.removed_eids.clear()
            b34.send_command("kill @e[type=cow]")
            b34.pump(0.4)
            kill_sel_ok = (len(cows_before) >= 1 and all(cid_c in b34.removed_eids for cid_c in cows_before))
            if ench34_ok and kill_sel_ok:
                checks34.append("enchants(smite+fa+thorns)+kill_sel")
            else:
                gaps34.append(f"enchants/kill_sel failed: sw={sw_e34} cp={cp_e34} cows_before={cows_before} kill_ok={kill_sel_ok}")

            # 34d. End Crystal (1458 -> entity 46) placement on obsidian & detonation!
            ecx, ecy, ecz = px + 4, base_y - 1, pz + 4
            b34.send_command(f"setblock {ecx} {ecy} {ecz} obsidian")
            b34.pump(0.25)
            clear_inv_and_equip(b34, "end_crystal", 2, ITEM_END_CRYSTAL)
            pre_crys = {eid for eid, e in b34.entities.items() if e.get("type") == ENTITY_END_CRYSTAL}
            b34.send_use_item_on(ecx, ecy, ecz, face=1, hand=0)
            b34.pump(0.45)
            new_crys = {eid for eid, e in b34.entities.items() if e.get("type") == ENTITY_END_CRYSTAL} - pre_crys
            crys_det_ok = False
            if new_crys:
                ceid = next(iter(new_crys))
                b34.explosions.clear()
                b34.send_attack(ceid)
                b34.pump(0.45)
                crys_det_ok = (len(b34.explosions) >= 1)
            if new_crys and crys_det_ok:
                checks34.append("end_crystal(place+explode)")
            else:
                gaps34.append(f"end_crystal failed: spawned={new_crys} explode={len(b34.explosions)}")

            # 34e. Sculk Catalyst (33205) spread on mob kill!
            scx, scy, scz = px - 3, base_y, pz - 3
            b34.send_command(f"setblock {scx} {scy} {scz} sculk_catalyst")
            b34.send_command(f"setblock {scx + 1} {scy - 1} {scz} stone")
            b34.pump(0.25)
            pre_cows_sc = {eid for eid, e in b34.entities.items() if e.get("type") == ENTITY_COW}
            b34.send_command(f"summon cow {scx + 1} {scy} {scz}")
            b34.pump(0.35)
            sc_cows = {eid for eid, e in b34.entities.items() if e.get("type") == ENTITY_COW} - pre_cows_sc
            sculk_ok = False
            if sc_cows:
                sc_eid = next(iter(sc_cows))
                clear_inv_and_equip(b34, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
                b34.send_command("enchant sharpness 5"); b34.pump(0.15)
                b34.removed_eids.clear()
                for _ in range(8):
                    if sc_eid in b34.removed_eids:
                        break
                    b34.send_attack(sc_eid)
                    b34.pump(0.28)
                b34.pump(0.3)
                sculk_ok = any(
                    b34.get_block(scx + 1 + ddx, scy - 1, scz + ddz) == ST_SCULK
                    for ddx in (-1, 0, 1) for ddz in (-1, 0, 1)
                )
            if sculk_ok:
                checks34.append("sculk_catalyst(spread)")
            else:
                gaps34.append(f"sculk_catalyst spread failed: floor={b34.get_block(scx + 1, scy - 1, scz)}")

            # 34f. Crafter (37576, menu=7) GUI + redstone autocrafting (LEVEL_EVENT 1049)!
            crx, cry, crz = px, base_y, pz - 3
            b34.send_command(f"setblock {crx} {cry} {crz} crafter")
            b34.send_command(f"setblock {crx + 1} {cry} {crz} lever")
            b34.pump(0.3)
            clear_inv_and_equip(b34, "oak_log", 2, ITEM_OAK_LOG)
            b34.send_set_held_slot(8)
            cid_cr, mt_cr = open_menu_at(b34, crx, cry, crz)
            crafter_ok = False
            if cid_cr > 0 and mt_cr == MENU_CRAFTER_3X3:
                # 3x3 slots 0..8, main 9..35, hotbar 36..44
                log_s = next((s for s in range(9, 45) if b34.open_slots.get(s, {}).get("item_id") == ITEM_OAK_LOG), None)
                if log_s is not None:
                    b34.send_container_click(cid_cr, log_s, 0, 0, 0); b34.pump(0.08)
                    b34.send_container_click(cid_cr, 0, 0, 0, 0); b34.pump(0.12)
                b34.send_container_close(cid_cr); b34.pump(0.15)
                # Flip lever next to Crafter -> triggers autocraft + LEVEL_EVENT 1049!
                b34.level_events.clear()
                pre_cr_items = set(b34.entities.keys())
                b34.send_use_item_on(crx + 1, cry, crz, face=1, hand=0)
                b34.pump(0.5)
                has_1049 = any(ev.get("event") == 1049 for ev in b34.level_events)
                got_planks = any(
                    b34.entities[e].get("type") == ENTITY_ITEM
                    and b34.entity_meta.get(e, {}).get(8, {}).get("item_id") == ITEM_OAK_PLANKS
                    for e in (set(b34.entities.keys()) - pre_cr_items)
                )
                crafter_ok = (has_1049 and got_planks)
            if crafter_ok:
                checks34.append("crafter(menu=7+1049+planks)")
            else:
                gaps34.append(f"crafter failed: cid={cid_cr} menu={mt_cr} evs={b34.level_events[-3:]}")

            all_proto_errors.extend(b34.proto_errors)
            ok34 = (len(gaps34) == 0 and len(b34.proto_errors) == 0)
            record(
                "T34_step4pq_rename_mending_enchants_crystal_sculk_crafter", ok34,
                f"checks={checks34}, proto_err={len(b34.proto_errors)}",
                gaps34,
            )
            b34.close()
            b34 = None
        except Exception as e:
            record("T34_step4pq_rename_mending_enchants_crystal_sculk_crafter", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b34: b34.close()

        # ======================================================================
        # T35: Step 4R — Live X25519 + HKDF-SHA256 + AES-128-CFB8 Encrypted Login,
        #      Splash Potion, Lectern, Shulker Box Retention, Looting/Sweeping/Flame/Punch
        # ======================================================================
        b35: Optional[McBot] = None
        enc_srv: Optional[ServerRunner] = None
        enc_bot: Optional[McBot] = None
        try:
            checks35: List[str] = []
            gaps35: List[str] = []

            # 35a. LIVE MC 26.4.1 X25519 + HKDF-SHA256 + AES-128-CFB8 Encrypted Login on alt port 25572!
            enc_port = 25572
            enc_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_test_enc")
            enc_srv = ServerRunner(
                binary_path, enc_dir, os.path.expanduser("~/projects/crimson/data"),
                port=enc_port, extra_env={"ENCRYPT_NO_AUTH": "1"},
            )
            enc_srv.start()
            enc_bot = McBot("CryptoBot", port=enc_port)
            enc_bot.login_and_enter_play()
            enc_bot.pump(2.0, stop_fn=lambda: len(enc_bot.player_positions) > 0 and len(enc_bot.chunks) >= 9)
            enc_bot.chat_log.clear()
            enc_bot.send_command("seed")
            enc_bot.send_chat("encrypted hello 26.4.1")
            enc_bot.pump(
                5.0,
                stop_fn=lambda: (
                    any("12345" in str(m) for m in enc_bot.chat_log)
                    and any("encrypted hello 26.4.1" in str(m) for m in enc_bot.chat_log)
                ),
            )
            enc_seed_ok = any("12345" in str(m) for m in enc_bot.chat_log)
            enc_chat_ok = any("encrypted hello 26.4.1" in str(m) for m in enc_bot.chat_log)
            enc_ok = (
                enc_bot.encrypted
                and len(enc_bot.config_registries) == 34
                and len(enc_bot.chunks) >= 9
                and enc_seed_ok
                and enc_chat_ok
                and len(enc_bot.proto_errors) == 0
            )
            all_proto_errors.extend(enc_bot.proto_errors)
            if enc_ok:
                checks35.append(f"x25519_aes_cfb8(regs=34,chunks={len(enc_bot.chunks)},chat+seed)")
            else:
                gaps35.append(f"encrypted login failed: encrypted={enc_bot.encrypted} regs={len(enc_bot.config_registries)} chunks={len(enc_bot.chunks)} seed={enc_seed_ok} chat={enc_chat_ok} pe={enc_bot.proto_errors[:2]}")
            enc_bot.close(); enc_bot = None
            enc_srv.stop(); enc_srv = None

            # 35b-35e on main server
            b35 = McBot("Step4RBot", port=CRIMSON_PORT)
            login_ready(b35)
            b35.send_command("gamemode survival")
            b35.pump(0.25)
            px = int(math.floor(b35.x))
            pz = int(math.floor(b35.z))
            base_y = int(math.floor(b35.y))
            prepare_flat_pad(b35, px, base_y, pz, r=6)

            # 35b. Splash Potion (1467 -> entity 110) throw + LEVEL_EVENT 2002 + AOE heal/effect!
            b35.level_events.clear()
            clear_inv_and_equip(b35, "splash_potion", 1, ITEM_SPLASH_POTION)
            pre_sp = {eid for eid, e in b35.entities.items() if e.get("type") == ENTITY_SPLASH_POTION}
            b35.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 75.0, True)
            b35.pump(0.1)
            b35.send_use_item(0, 0.0, 75.0)
            b35.pump(1.2, stop_fn=lambda: any(ev.get("event") == 2002 for ev in b35.level_events))
            sp_spawned = len({eid for eid, e in b35.entities.items() if e.get("type") == ENTITY_SPLASH_POTION} - pre_sp) > 0 or any(pid == 1 and d.get("type") == ENTITY_SPLASH_POTION for pid, _, d in b35.play_packets[-40:])
            has_2002 = any(ev.get("event") == 2002 for ev in b35.level_events)
            if sp_spawned and has_2002:
                checks35.append("splash_potion(110+2002)")
            else:
                gaps35.append(f"splash_potion failed: spawned={sp_spawned} ev2002={has_2002}")

            # 35c. Lectern (24970, menu=18) open + SB 17 CONTAINER_BUTTON_CLICK page change -> CB 20 SET_DATA!
            lx_l, ly_l, lz_l = px + 2, base_y, pz - 2
            b35.send_command(f"setblock {lx_l} {ly_l} {lz_l} lectern")
            b35.pump(0.25)
            b35.send_set_held_slot(8)
            cid_lc, mt_lc = open_menu_at(b35, lx_l, ly_l, lz_l, need_slots=False)
            lectern_ok = False
            pg_val = -1
            if cid_lc > 0 and mt_lc == MENU_LECTERN:
                b35.send_container_button(cid_lc, 2)  # Next page -> page 1
                b35.pump(0.35)
                pg_val = b35.container_data.get((cid_lc, 0), -1)
                b35.send_container_close(cid_lc); b35.pump(0.15)
                lectern_ok = (pg_val == 1)
            if lectern_ok:
                checks35.append(f"lectern(menu=18,page={pg_val})")
            else:
                gaps35.append(f"lectern failed: cid={cid_lc} menu={mt_lc} page={pg_val}")

            # 35d. Shulker Box (17674, menu=21): put diamond inside -> break -> re-place -> open -> diamond retained!
            shx, shy, shz = px - 2, base_y, pz - 2
            b35.send_command(f"setblock {shx} {shy} {shz} shulker_box")
            b35.pump(0.25)
            clear_inv_and_equip(b35, "diamond", 5, ITEM_DIAMOND)
            b35.send_set_held_slot(8)
            cid_sh, mt_sh = open_menu_at(b35, shx, shy, shz)
            shulker_ok = False
            sh_ret = {}
            if cid_sh > 0 and mt_sh == MENU_SHULKER_BOX:
                # 27 shulker slots 0..26, main 27..53, hotbar 54..62
                dm_s = next((s for s in range(27, 63) if b35.open_slots.get(s, {}).get("item_id") == ITEM_DIAMOND), None)
                if dm_s is not None:
                    b35.send_container_click(cid_sh, dm_s, 0, 0, 0); b35.pump(0.08)
                    b35.send_container_click(cid_sh, 0, 0, 0, 0); b35.pump(0.12)
                b35.send_container_close(cid_sh); b35.pump(0.15)
                # Break shulker box in survival (stashes contents)
                clear_inv_and_equip(b35, "diamond_pickaxe", 1, ITEM_DIAMOND_PICKAXE)
                b35.send_player_action(0, shx, shy, shz, face=1)
                b35.send_player_action(3, shx, shy, shz, face=1)
                b35.pump(0.4)
                # Re-place shulker box at a new position (shx - 1, shy, shz) via USE_ITEM_ON!
                clear_inv_and_equip(b35, "shulker_box", 1, ITEM_SHULKER_BOX)
                b35.send_use_item_on(shx - 1, shy - 1, shz, face=1, hand=0)
                b35.pump(0.35)
                b35.send_set_held_slot(8)
                cid_sh2, mt_sh2 = open_menu_at(b35, shx - 1, shy, shz)
                sh_ret = b35.open_slots.get(0, {})
                if cid_sh2 > 0:
                    b35.send_container_close(cid_sh2); b35.pump(0.1)
                shulker_ok = (mt_sh2 == MENU_SHULKER_BOX and sh_ret.get("item_id") == ITEM_DIAMOND and sh_ret.get("count", 0) >= 5)
            if shulker_ok:
                checks35.append("shulker_box(retain_diamond)")
            else:
                gaps35.append(f"shulker_box retention failed: mt1={mt_sh} ret={sh_ret}")

            # 35e. Looting (18) + Sweeping Edge (37) + Bow Flame (12) + Punch (29)!
            clear_inv_and_equip(b35, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
            b35.send_command("enchant looting 3")
            b35.send_command("enchant sweeping_edge 3")
            b35.pump(0.3)
            sw_e35 = b35.inv_slots.get(36, {}).get("components", {}).get("enchantments", {})
            clear_inv_and_equip(b35, "bow", 1, ITEM_BOW)
            b35.send_command("enchant flame 1")
            b35.send_command("enchant punch 2")
            b35.pump(0.3)
            bw_e35 = b35.inv_slots.get(36, {}).get("components", {}).get("enchantments", {})
            if (sw_e35.get(ENCH_LOOTING) == 3 and sw_e35.get(ENCH_SWEEPING_EDGE) == 3
                    and bw_e35.get(ENCH_FLAME) == 1 and bw_e35.get(ENCH_PUNCH) == 2):
                checks35.append("enchants(looting3+sweep3+flame1+punch2)")
            else:
                gaps35.append(f"step4r enchants failed: sw={sw_e35} bow={bw_e35}")

            all_proto_errors.extend(b35.proto_errors)
            ok35 = (len(gaps35) == 0 and len(b35.proto_errors) == 0)
            record(
                "T35_step4r_x25519_aes_cfb8_splash_lectern_shulker_enchants", ok35,
                f"checks={checks35}, proto_err={len(b35.proto_errors)}",
                gaps35,
            )
            b35.close()
            b35 = None
        except Exception as e:
            record("T35_step4r_x25519_aes_cfb8_splash_lectern_shulker_enchants", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if enc_bot: enc_bot.close()
            if enc_srv: enc_srv.stop()
            if b35: b35.close()

        # ======================================================================
        # T36: Steps 4T + 4U — Scoreboard, Teams, Titles, Sound, Particles, Tick,
        #      Kick/Ban/Pardon/Whitelist, Live Source RCON, Wind Charge, Ominous
        #      Bottle, and Warden Sonic Boom
        # ======================================================================
        rcon_srv: Optional[ServerRunner] = None
        b36: Optional[McBot] = None
        b36_peer: Optional[McBot] = None
        try:
            checks36: List[str] = []
            gaps36: List[str] = []

            # 36a. Scoreboard & Teams + 2nd-bot join sync
            b36 = McBot("Bot36", port=CRIMSON_PORT)
            login_ready(b36)
            b36.send_command("gamemode survival")
            b36.pump(0.25)
            px = int(math.floor(b36.x))
            pz = int(math.floor(b36.z))
            base_y = int(math.floor(b36.y))
            prepare_flat_pad(b36, px, base_y, pz, r=7)

            b36.scoreboard_objectives.clear()
            b36.scoreboard_displays.clear()
            b36.scoreboard_scores.clear()
            b36.team_updates.clear()
            b36.send_command("scoreboard objectives add kills dummy")
            b36.send_command("scoreboard objectives setdisplay sidebar kills")
            b36.send_command("scoreboard players set Bot36 kills 42")
            b36.send_command("team add red")
            b36.send_command("team join red Bot36")
            b36.pump(0.6)

            sb_obj_ok = any(o.get("name") == "kills" and o.get("method") == 0 for o in b36.scoreboard_objectives)
            sb_disp_ok = any(d.get("slot") == 1 and d.get("objective") == "kills" for d in b36.scoreboard_displays)
            sb_sc_ok = any(s.get("owner") == "Bot36" and s.get("objective") == "kills" and s.get("score") == 42 for s in b36.scoreboard_scores)
            tm_ok = (
                any(t.get("name") == "red" and t.get("method") == 0 for t in b36.team_updates)
                and any(t.get("name") == "red" and "Bot36" in t.get("players", []) for t in b36.team_updates)
            )
            # Second bot joins and must receive synced scoreboard on join!
            b36_peer = McBot("Bot36Peer", port=CRIMSON_PORT)
            login_ready(b36_peer)
            b36_peer.pump(0.4)
            peer_sync_ok = (
                any(o.get("name") == "kills" for o in b36_peer.scoreboard_objectives)
                and any(s.get("owner") == "Bot36" and s.get("score") == 42 for s in b36_peer.scoreboard_scores)
                and any(t.get("name") == "red" for t in b36_peer.team_updates)
            )
            if sb_obj_ok and sb_disp_ok and sb_sc_ok and tm_ok and peer_sync_ok:
                checks36.append("scoreboard+teams+peer_sync")
            else:
                gaps36.append(
                    f"scoreboard/teams failed: obj={sb_obj_ok} disp={sb_disp_ok} sc={sb_sc_ok} "
                    f"tm={tm_ok} peer={peer_sync_ok} (peer_objs={b36_peer.scoreboard_objectives[:2]} peer_sc={b36_peer.scoreboard_scores[:2]})"
                )

            # 36b. Titles, Sound, Particles, Tick, Social
            b36.title_events.clear()
            b36.sounds.clear()
            b36.particles.clear()
            b36.ticking_states.clear()
            b36.chat_log.clear()
            b36.send_command("title @s times 5 20 5")
            b36.send_command("title @s title Hello")
            b36.send_command("title @s subtitle World")
            b36.send_command("title @s actionbar Bar")
            b36.send_command("title @s clear")
            b36.send_command("playsound minecraft:entity.experience_orb.pickup master")
            b36.send_command("particle flame")
            b36.send_command("tick rate 40")
            b36.send_command("tick freeze")
            b36.send_command("tick unfreeze")
            b36.send_command("tick rate 20")
            b36.send_command("seed")
            b36.send_command("list")
            b36.send_command("say hi")
            b36.send_command("me waves")
            b36.send_command("tellraw @s RawMsg")
            b36.pump(0.8)

            tnames = {n for n, _ in b36.title_events}
            titles_ok = (
                {"SET_TITLES_ANIMATION", "SET_TITLE_TEXT", "SET_SUBTITLE_TEXT", "SET_ACTION_BAR_TEXT", "CLEAR_TITLES"} <= tnames
            )
            sound_ok = any(s.get("sound") == "minecraft:entity.experience_orb.pickup" for s in b36.sounds)
            part_ok = len(b36.particles) >= 1
            tick_ok = (
                any(abs(t.get("tick_rate", 0.0) - 40.0) < 0.1 for t in b36.ticking_states)
                and any(t.get("frozen") is True for t in b36.ticking_states)
                and any(t.get("frozen") is False for t in b36.ticking_states[-2:])
            )
            chats_joined = "\n".join(str(m) for m in b36.chat_log)
            social_ok = all(k in chats_joined for k in ("12345", "players online", "hi", "waves", "RawMsg"))
            if titles_ok and sound_ok and part_ok and tick_ok and social_ok:
                checks36.append(f"titles+sound+particle+tick+social")
            else:
                gaps36.append(
                    f"titles/sound/particle/tick/social failed: titles={titles_ok}({sorted(tnames)}) "
                    f"sound={sound_ok} part={part_ok} tick={tick_ok}({b36.ticking_states}) social={social_ok}"
                )

            # 36c. Kick (CB 33), Ban (Login CB 0) + Pardon, Whitelist on/add/off
            b36_peer.disconnect_reasons.clear()
            b36.send_command("kick Bot36Peer Bye")
            b36_peer.pump(0.6, stop_fn=lambda: len(b36_peer.disconnect_reasons) > 0)
            kick_ok = any("Bye" in str(r) for r in b36_peer.disconnect_reasons)
            all_proto_errors.extend(b36_peer.proto_errors)
            b36_peer.close(); b36_peer = None

            b36.send_command("ban Bot36Peer Grief")
            b36.pump(0.3)
            ban_refused = False
            ban_bot = McBot("Bot36Peer", port=CRIMSON_PORT)
            try:
                ban_bot.login_and_enter_play()
            except RuntimeError as e:
                ban_refused = (ban_bot.login_disconnect_reason is not None and "ban" in ban_bot.login_disconnect_reason.lower()) or ("Login disconnected" in str(e))
            finally:
                all_proto_errors.extend(ban_bot.proto_errors)
                ban_bot.close()

            b36.send_command("pardon Bot36Peer")
            b36.pump(0.3)
            pardon_ok = False
            pardon_bot = McBot("Bot36Peer", port=CRIMSON_PORT)
            try:
                login_ready(pardon_bot)
                pardon_ok = True
            finally:
                all_proto_errors.extend(pardon_bot.proto_errors)
                pardon_bot.close()

            b36.send_command("whitelist on")
            b36.pump(0.3)
            wl_refused = False
            wl_bot1 = McBot("Bot36Peer", port=CRIMSON_PORT)
            try:
                wl_bot1.login_and_enter_play()
            except RuntimeError as e:
                wl_refused = (wl_bot1.login_disconnect_reason is not None and "whitelist" in wl_bot1.login_disconnect_reason.lower()) or ("Login disconnected" in str(e))
            finally:
                all_proto_errors.extend(wl_bot1.proto_errors)
                wl_bot1.close()

            b36.send_command("whitelist add Bot36Peer")
            b36.pump(0.3)
            wl_allowed = False
            wl_bot2 = McBot("Bot36Peer", port=CRIMSON_PORT)
            try:
                login_ready(wl_bot2)
                wl_allowed = True
            finally:
                all_proto_errors.extend(wl_bot2.proto_errors)
                wl_bot2.close()
            b36.send_command("whitelist off")
            b36.pump(0.25)

            if kick_ok and ban_refused and pardon_ok and wl_refused and wl_allowed:
                checks36.append("kick+ban+pardon+whitelist")
            else:
                gaps36.append(
                    f"admin kick/ban/wl failed: kick={kick_ok} ban_refused={ban_refused} "
                    f"pardon={pardon_ok} wl_refused={wl_refused} wl_allowed={wl_allowed}"
                )

            # 36d. Live Source RCON TCP (RCON_PORT=25576, RCON_PASSWORD=crimsonrcon)
            rcon_port = 25576
            rcon_mc_port = 25573
            rcon_work = os.path.join(harness_dir, "run_test_rcon")
            rcon_srv = ServerRunner(
                binary_path, rcon_work, data_src, port=rcon_mc_port,
                extra_env={"RCON_PORT": str(rcon_port), "RCON_PASSWORD": "crimsonrcon"},
            )
            rcon_srv.start()

            def _rcon_send_recv(sock: socket.socket, req_id: int, ptype: int, body: str) -> Tuple[int, int, str]:
                b_bytes = body.encode("utf-8")
                frame = struct.pack("<iii", 10 + len(b_bytes), req_id, ptype) + b_bytes + b"\x00\x00"
                sock.sendall(frame)
                hdr = b""
                while len(hdr) < 4:
                    c = sock.recv(4 - len(hdr))
                    if not c:
                        raise RuntimeError("RCON EOF reading length")
                    hdr += c
                plen = struct.unpack("<i", hdr)[0]
                rest = b""
                while len(rest) < plen:
                    c = sock.recv(plen - len(rest))
                    if not c:
                        raise RuntimeError("RCON EOF reading payload")
                    rest += c
                r_id, r_type = struct.unpack("<ii", rest[:8])
                r_body = rest[8:-2].decode("utf-8", errors="replace")
                return r_id, r_type, r_body

            rcon_bad_ok = False
            rcon_auth_ok = False
            rcon_seed_ok = False
            rcon_list_ok = False
            rs1 = socket.create_connection(("127.0.0.1", rcon_port), timeout=4.0)
            try:
                rid_b, rtp_b, _ = _rcon_send_recv(rs1, 7, 3, "wrongpass")
                rcon_bad_ok = (rid_b == -1 and rtp_b == 2)
            finally:
                rs1.close()

            rs2 = socket.create_connection(("127.0.0.1", rcon_port), timeout=4.0)
            try:
                rid_a, rtp_a, _ = _rcon_send_recv(rs2, 42, 3, "crimsonrcon")
                rcon_auth_ok = (rid_a == 42 and rtp_a == 2)
                rid_s, rtp_s, body_s = _rcon_send_recv(rs2, 43, 2, "seed")
                rcon_seed_ok = (rid_s == 43 and rtp_s == 0 and "12345" in body_s)
                rid_l, rtp_l, body_l = _rcon_send_recv(rs2, 44, 2, "list")
                rcon_list_ok = (rid_l == 44 and rtp_l == 0 and ("0" in body_l or "online" in body_l.lower()))
            finally:
                rs2.close()
            rcon_srv.stop(); rcon_srv = None

            if rcon_bad_ok and rcon_auth_ok and rcon_seed_ok and rcon_list_ok:
                checks36.append("source_rcon(bad_auth+auth+seed+list)")
            else:
                gaps36.append(
                    f"source_rcon failed: bad={rcon_bad_ok} auth={rcon_auth_ok} seed={rcon_seed_ok} list={rcon_list_ok}"
                )

            # 36e. Wind Charge (1395 -> entity 149 + CB 49 particle 34 + upward velocity),
            #      Ominous Bottle (1685 -> Bad Omen 30), Warden (148) Sonic Boom (CB 49 particle 36)
            b36.particles.clear()
            b36.entity_motions.clear()
            clear_inv_and_equip(b36, "wind_charge", 2, ITEM_WIND_CHARGE)
            b36.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 80.0, True)
            b36.pump(0.1)
            pkt_wc0 = len(b36.play_packets)
            b36.send_use_item(0, 0.0, 80.0)
            b36.pump(
                1.5,
                stop_fn=lambda: (
                    any(p.get("particle_id") == 34 for p in b36.particles)
                    and any(m.get("eid") == b36.eid and m.get("vel", (0.0, 0.0, 0.0))[1] > 0.1 for m in b36.entity_motions)
                ),
            )
            wc_ent = any(pid == 1 and d.get("type") == ENTITY_WIND_CHARGE for pid, _, d in b36.play_packets[pkt_wc0:])
            wc_part = any(p.get("particle_id") == 34 for p in b36.particles)
            wc_vel = any(m.get("eid") == b36.eid and m.get("vel", (0.0, 0.0, 0.0))[1] > 0.1 for m in b36.entity_motions)
            if wc_ent and wc_part and wc_vel:
                checks36.append("wind_charge(149+part34+vy)")
            else:
                gaps36.append(f"wind_charge failed: ent={wc_ent} part34={wc_part} vel={wc_vel} motions={b36.entity_motions[-3:]}")

            b36.mob_effects_added.clear()
            b36.send_command("clear")
            b36.pump(0.2)
            clear_inv_and_equip(b36, "ominous_bottle", 1, ITEM_OMINOUS_BOTTLE)
            b36.pump(0.25, stop_fn=lambda: b36.inv_slots.get(36, {}).get("item_id") == ITEM_OMINOUS_BOTTLE)
            b36.send_use_item(0, 0.0, 0.0)
            b36.pump(0.5, stop_fn=lambda: any(e.get("effect") == 30 for e in b36.mob_effects_added))
            if any(e.get("effect") == 30 for e in b36.mob_effects_added):
                checks36.append("ominous_bottle(bad_omen=30)")
            else:
                gaps36.append(f"ominous_bottle failed: effs={b36.mob_effects_added}")

            b36.send_command("heal")
            b36.send_command("gamemode survival")
            b36.pump(0.2)
            b36.particles.clear()
            b36.send_command(f"summon warden {px + 5} {base_y} {pz}")
            b36.pump(3.5, stop_fn=lambda: any(p.get("particle_id") == 36 for p in b36.particles))
            warden_boom = any(p.get("particle_id") == 36 for p in b36.particles)
            b36.send_command("kill @e[type=warden]")
            b36.pump(0.25)
            if warden_boom:
                checks36.append("warden_sonic_boom(part36)")
            else:
                gaps36.append(f"warden sonic boom failed: particles={b36.particles}")

            all_proto_errors.extend(b36.proto_errors)
            ok36 = (len(gaps36) == 0 and len(b36.proto_errors) == 0)
            record(
                "T36_step4tu_scoreboard_titles_admin_rcon_wind_warden", ok36,
                f"checks={checks36}, proto_err={len(b36.proto_errors)}",
                gaps36,
            )
            b36.close(); b36 = None
        except Exception as e:
            record("T36_step4tu_scoreboard_titles_admin_rcon_wind_warden", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b36_peer: b36_peer.close()
            if b36: b36.close()
            if rcon_srv: rcon_srv.stop()

        # ======================================================================
        # T37: Step 4V — /op+/deop, /locate, /spreadplayers, Villager XP Level-Up,
        #      End Gateway Outer-End Teleport, and Persistent Entities (entities.dat)
        # ======================================================================
        b37: Optional[McBot] = None
        b37_re: Optional[McBot] = None
        try:
            checks37: List[str] = []
            gaps37: List[str] = []

            b37 = McBot("Bot37", port=CRIMSON_PORT)
            login_ready(b37)
            b37.send_command("gamemode survival")
            b37.send_command("heal")
            b37.pump(0.25)
            px = int(math.floor(b37.x))
            pz = int(math.floor(b37.z))
            base_y = int(math.floor(b37.y))
            prepare_flat_pad(b37, px, base_y, pz, r=6)

            # 37a. /op & /deop + ops.txt persistence
            ops_path = os.path.join(work_dir, "world", "ops.txt")
            b37.chat_log.clear()
            b37.send_command("op Bot37")
            b37.pump(0.35)
            op_chat_ok = any("operator" in str(m).lower() and "Bot37" in str(m) for m in b37.chat_log)
            ops_file_has = os.path.isfile(ops_path) and "Bot37" in open(ops_path, encoding="utf-8").read()
            b37.chat_log.clear()
            b37.send_command("deop Bot37")
            b37.pump(0.35)
            deop_chat_ok = any("no longer" in str(m).lower() and "Bot37" in str(m) for m in b37.chat_log)
            ops_file_clr = os.path.isfile(ops_path) and "Bot37" not in open(ops_path, encoding="utf-8").read()
            if op_chat_ok and ops_file_has and deop_chat_ok and ops_file_clr:
                checks37.append("op+deop(ops.txt)")
            else:
                gaps37.append(f"op/deop failed: op_chat={op_chat_ok} file_has={ops_file_has} deop_chat={deop_chat_ok} file_clr={ops_file_clr}")

            # 37b. /locate biome plains, /locate structure village_plains, /spreadplayers
            b37.chat_log.clear()
            b37.send_command("locate biome plains")
            b37.pump(0.8, stop_fn=lambda: any("plains" in str(m).lower() for m in b37.chat_log))
            loc_b_ok = any("plains" in str(m).lower() and ("[" in str(m) or "nearest" in str(m).lower()) for m in b37.chat_log)
            b37.chat_log.clear()
            b37.send_command("locate structure village_plains")
            b37.pump(0.8, stop_fn=lambda: any("village" in str(m).lower() for m in b37.chat_log))
            loc_s_ok = any("village" in str(m).lower() and ("[" in str(m) or "nearest" in str(m).lower()) for m in b37.chat_log)
            tp_pre = len(b37.player_positions)
            b37.chat_log.clear()
            b37.send_command("spreadplayers 0 0 5 25 false @s")
            b37.pump(1.2, stop_fn=lambda: len(b37.player_positions) > tp_pre)
            sp_ok = (len(b37.player_positions) > tp_pre and abs(b37.x) <= 26.5 and abs(b37.z) <= 26.5)
            if loc_b_ok and loc_s_ok and sp_ok:
                checks37.append(f"locate(biome+struct)+spreadplayers({b37.x:.1f},{b37.z:.1f})")
            else:
                gaps37.append(f"locate/spreadplayers failed: loc_b={loc_b_ok} loc_s={loc_s_ok} sp={sp_ok} pos=({b37.x:.1f},{b37.z:.1f}) chats={b37.chat_log[-3:]}")

            # Return to clean test pad for Villager XP Level-Up + Entity Persistence
            b37.send_command(f"tp {px} {base_y} {pz}")
            b37.pump(0.6)

            # 37c. Villager XP Level-Up: open merchant (3 offers, lvl=1), complete 2 trades -> lvl=2, xp=10, 4 offers (pumpkin_pie=1417) + happy_villager(54)!
            b37.send_command("kill @e[type=villager]")
            b37.pump(0.25)
            pre_v = {eid for eid, e in b37.entities.items() if e.get("type") == ENTITY_VILLAGER}
            b37.send_command(f"summon villager {px + 2} {base_y} {pz}")
            b37.pump(0.8, stop_fn=lambda: any(eid not in pre_v and e.get("type") == ENTITY_VILLAGER for eid, e in b37.entities.items()))
            new_v = [eid for eid, e in b37.entities.items() if eid not in pre_v and e.get("type") == ENTITY_VILLAGER]
            vil_ok = False
            vil_detail = ""
            if new_v:
                veid = new_v[0]
                clear_inv_and_equip(b37, "emerald", 8, ITEM_EMERALD)
                b37.merchant_offers.clear()
                b37.particles.clear()
                b37.open_cid = 0
                b37.open_menu_type = -1
                b37.open_slots = {}
                b37.send_interact_entity(veid, hand=0)
                b37.pump(1.0, stop_fn=lambda: b37.open_cid > 0 and len(b37.merchant_offers) >= 1 and len(b37.open_slots) > 0)
                cid_v = b37.open_cid
                mo0 = b37.merchant_offers[0] if b37.merchant_offers else {}
                init_ok = (b37.open_menu_type == MENU_MERCHANT and mo0.get("offer_count") == 3 and mo0.get("level") == 1)
                if init_ok:
                    # Merchant slots: 0,1=inputs, 2=output, 3..29=main, 30..38=hotbar
                    em_s = next((s for s in range(3, 39) if b37.open_slots.get(s, {}).get("item_id") == ITEM_EMERALD), None)
                    empty_s = next((s for s in range(3, 39) if b37.open_slots.get(s, {}).get("item_id", 0) == 0 and s != em_s), 35)
                    if em_s is not None:
                        # Put emerald stack into merchant input slot 0
                        b37.send_container_click(cid_v, em_s, 0, 0, 0); b37.pump(0.12)
                        b37.send_container_click(cid_v, 0, 0, 0, 0); b37.pump(0.15)
                        # Trade 1 (idx 1: 1 emerald -> 6 bread -> +5 XP)
                        b37.send_select_trade(1); b37.pump(0.2)
                        b37.send_container_click(cid_v, 2, 0, 0, 0)
                        b37.pump(0.8, stop_fn=lambda: any(mo.get("xp", 0) >= 5 for mo in b37.merchant_offers))
                        b37.send_container_click(cid_v, empty_s, 0, 0, 0); b37.pump(0.2)
                        # Trade 2 (idx 1 again -> +5 XP -> XP=10 -> Level 2, 4 offers incl. pumpkin_pie=1417 + happy_villager=54!)
                        b37.send_select_trade(1); b37.pump(0.2)
                        b37.send_container_click(cid_v, 2, 0, 0, 0)
                        b37.pump(1.0, stop_fn=lambda: any(mo.get("level", 1) >= 2 for mo in b37.merchant_offers) and any(p.get("particle_id") == 54 for p in b37.particles))
                        b37.send_container_click(cid_v, empty_s, 0, 0, 0); b37.pump(0.2)
                if cid_v > 0:
                    b37.send_container_close(cid_v); b37.pump(0.15)
                last_mo = b37.merchant_offers[-1] if b37.merchant_offers else {}
                has_pie = any(o.get("result", {}).get("item_id") == ITEM_PUMPKIN_PIE for o in last_mo.get("offers", []))
                has_happy = any(p.get("particle_id") == 54 for p in b37.particles)
                vil_ok = (init_ok and last_mo.get("level") == 2 and last_mo.get("xp", 0) >= 10 and last_mo.get("offer_count") == 4 and has_pie and has_happy)
                vil_detail = f"init={init_ok},lvl={last_mo.get('level')},xp={last_mo.get('xp')},offers={last_mo.get('offer_count')},pie={has_pie},happy54={has_happy}"
            if vil_ok:
                checks37.append(f"villager_levelup(lvl=2,xp=10,offers=4,pie+happy54)")
            else:
                gaps37.append(f"villager levelup failed: spawned={new_v} {vil_detail}")

            # 37d. End Gateway (17622): /dim end -> /setblock 100 50 3 minecraft:end_gateway -> walk into (100.5, 50.0, 3.5) -> teleport to outer End (x >= 1000)!
            b37.send_command("dim end")
            b37.pump(2.0, stop_fn=lambda: b37.dim == "minecraft:the_end" and len(b37.chunks) >= 9)
            b37.send_command("setblock 100 50 3 minecraft:end_gateway")
            b37.pump(0.4)
            tp_gw0 = len(b37.player_positions)
            b37.send_move_pos(100.5, 50.0, 3.5, True)
            b37.pump(1.2, stop_fn=lambda: len(b37.player_positions) > tp_gw0 and b37.x >= 900.0)
            gw_ok = (b37.x >= 1000.0)
            if gw_ok:
                checks37.append(f"end_gateway(outer_x={b37.x:.1f})")
            else:
                gaps37.append(f"end_gateway teleport failed: dim={b37.dim} pos=({b37.x:.1f},{b37.y:.1f},{b37.z:.1f})")

            # Return to Overworld near our leveled villager and save-all!
            b37.send_command("dim overworld")
            b37.pump(2.0, stop_fn=lambda: b37.dim == "minecraft:overworld" and len(b37.chunks) >= 9)
            b37.send_command(f"tp {px} {base_y} {pz}")
            b37.pump(0.4)
            b37.send_command("save-all")
            b37.pump(0.5)
            all_proto_errors.extend(b37.proto_errors)
            b37.close(); b37 = None

            # 37e. Entity Persistence (entities.dat): restart server, rejoin -> leveled villager (kind=145, lvl=2) still present!
            srv.stop()
            ent_dat_exists = os.path.isfile(os.path.join(work_dir, "world", "entities.dat"))
            srv.start(preserve_world=True)
            b37_re = McBot("Bot37", port=CRIMSON_PORT)
            login_ready(b37_re)
            b37_re.pump(0.8, stop_fn=lambda: any(e.get("type") == ENTITY_VILLAGER for e in b37_re.entities.values()))
            re_vils = [eid for eid, e in b37_re.entities.items() if e.get("type") == ENTITY_VILLAGER]
            re_lvl_ok = False
            if re_vils:
                rv = b37_re.entities.get(re_vils[0])
                if rv:
                    b37_re.send_command(f"tp {int(math.floor(rv['x']))} {int(math.floor(rv['y']))} {int(math.floor(rv['z'])) + 1}")
                    b37_re.pump(0.3)
                b37_re.merchant_offers.clear()
                b37_re.send_interact_entity(re_vils[0], hand=0)
                b37_re.pump(0.8, stop_fn=lambda: len(b37_re.merchant_offers) >= 1)
                if b37_re.merchant_offers:
                    re_mo = b37_re.merchant_offers[-1]
                    re_lvl_ok = (re_mo.get("level") == 2 and re_mo.get("offer_count") == 4)
            if ent_dat_exists and len(re_vils) >= 1 and re_lvl_ok:
                checks37.append(f"entities_persist(villagers={len(re_vils)},lvl=2)")
            else:
                gaps37.append(f"entities.dat persistence failed: file={ent_dat_exists} re_vils={re_vils} re_lvl_ok={re_lvl_ok} mo={b37_re.merchant_offers[-1:]}")

            all_proto_errors.extend(b37_re.proto_errors)
            ok37 = (len(gaps37) == 0 and len(b37_re.proto_errors) == 0)
            record(
                "T37_step4v_op_locate_spread_villager_gateway_entities_persist", ok37,
                f"checks={checks37}, proto_err={len(b37_re.proto_errors)}",
                gaps37,
            )
            b37_re.close(); b37_re = None
        except Exception as e:
            record("T37_step4v_op_locate_spread_villager_gateway_entities_persist", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b37: b37.close()
            if b37_re: b37_re.close()

        # ======================================================================
        # T38: Step 4W — GameSpy4 UDP Query, Raid Engine, Trial Spawner & Vault,
        #      Mace Smash + Crossbow, Armor Stand & Item Frame, Sticky Piston Pull
        # ======================================================================
        q_srv: Optional[ServerRunner] = None
        b38: Optional[McBot] = None
        try:
            checks38: List[str] = []
            gaps38: List[str] = []

            # 38a. GameSpy4 UDP Query (QUERY_PORT=25577) on a dedicated Query-enabled instance
            q_port = 25577
            q_mc_port = 25574
            q_work = os.path.join(harness_dir, "run_test_query")
            q_srv = ServerRunner(
                binary_path, q_work, data_src, port=q_mc_port,
                extra_env={"QUERY_PORT": str(q_port)},
            )
            q_srv.start()
            q_bot = McBot("QueryPlayer", port=q_mc_port)
            login_ready(q_bot)
            q_bot.pump(0.3)

            usock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            usock.settimeout(3.0)
            q_hs_ok = False
            q_basic_ok = False
            q_full_ok = False
            try:
                sid = 0x01020304
                # Handshake (Type 9)
                usock.sendto(struct.pack(">BBBI", 0xFE, 0xFD, 9, sid), ("127.0.0.1", q_port))
                r_hs, _ = usock.recvfrom(4096)
                if len(r_hs) >= 6 and r_hs[0] == 9 and struct.unpack(">I", r_hs[1:5])[0] == sid:
                    tok_str = r_hs[5:].rstrip(b"\x00").decode("ascii", errors="replace")
                    tok = int(tok_str)
                    q_hs_ok = True
                    # Basic Stat (Type 0, 11B)
                    usock.sendto(struct.pack(">BBBII", 0xFE, 0xFD, 0, sid, tok & 0xFFFFFFFF), ("127.0.0.1", q_port))
                    r_bs, _ = usock.recvfrom(4096)
                    if len(r_bs) >= 12 and r_bs[0] == 0 and struct.unpack(">I", r_bs[1:5])[0] == sid:
                        # 5 NUL-terminated strings: motd, gametype("SMP"), map, numplayers, maxplayers, then u16_le port + hostip\0
                        parts_b = r_bs[5:].split(b"\x00")
                        if len(parts_b) >= 6:
                            b_motd = parts_b[0].decode("utf-8", errors="replace")
                            b_gt = parts_b[1].decode("utf-8", errors="replace")
                            b_num = parts_b[3].decode("utf-8", errors="replace")
                            q_basic_ok = (len(b_motd) > 0 and b_gt == "SMP" and b_num == "1")
                    # Full Stat (Type 0, 15B with 4 zero bytes)
                    usock.sendto(struct.pack(">BBBIII", 0xFE, 0xFD, 0, sid, tok & 0xFFFFFFFF, 0), ("127.0.0.1", q_port))
                    r_fs, _ = usock.recvfrom(4096)
                    if len(r_fs) >= 24 and r_fs[0] == 0 and struct.unpack(">I", r_fs[1:5])[0] == sid:
                        marker = b"\x00\x01player_\x00\x00"
                        if marker in r_fs:
                            kv_raw, pl_raw = r_fs[16:].split(marker, 1)
                            kv_toks = [x.decode("utf-8", errors="replace") for x in kv_raw.split(b"\x00")]
                            kv = {}
                            for ki in range(0, len(kv_toks) - 1, 2):
                                if kv_toks[ki]:
                                    kv[kv_toks[ki]] = kv_toks[ki + 1]
                            pl_names = [x.decode("utf-8", errors="replace") for x in pl_raw.split(b"\x00") if x]
                            q_full_ok = (
                                kv.get("version") == "26.4.1"
                                and kv.get("game_id") == "MINECRAFT"
                                and kv.get("plugins", "") in ("", "Crimson")
                                and "QueryPlayer" in pl_names
                            )
            finally:
                usock.close()
                all_proto_errors.extend(q_bot.proto_errors)
                q_bot.close()
                q_srv.stop(); q_srv = None

            if q_hs_ok and q_basic_ok and q_full_ok:
                checks38.append("gamespy4_query(hs+basic+full+players)")
            else:
                gaps38.append(f"gamespy4_query failed: hs={q_hs_ok} basic={q_basic_ok} full={q_full_ok}")

            # 38b-38f on main server
            b38 = McBot("Bot38", port=CRIMSON_PORT)
            login_ready(b38)
            b38.send_command("gamemode survival")
            b38.send_command("heal")
            b38.pump(0.25)
            px = int(math.floor(b38.x))
            pz = int(math.floor(b38.z))
            base_y = int(math.floor(b38.y))
            prepare_flat_pad(b38, px, base_y, pz, r=8)

            # 38b. Real Raid Engine: villager + Bad Omen(30) -> Raid Omen(34) + "Raid" BossBar + raiders -> kill all waves -> BossBar Remove + Hero of the Village(31) + happy_villager(54)
            b38.send_command(f"summon villager {px + 2} {base_y} {pz}")
            b38.pump(0.4)
            b38.boss_events.clear()
            b38.mob_effects_added.clear()
            b38.particles.clear()
            raider_types = {ENTITY_PILLAGER, ENTITY_VINDICATOR, ENTITY_EVOKER, ENTITY_RAVAGER}
            b38.send_command("effect give Bot38 bad_omen 30 0")
            b38.pump(2.0, stop_fn=lambda: (
                any(be.get("action") == 0 and "raid" in str(be.get("title", "")).lower() for be in b38.boss_events)
                and any(e.get("type") in raider_types for e in b38.entities.values())
            ))
            raid_omen_ok = any(e.get("effect") == 34 for e in b38.mob_effects_added)
            raid_add_ok = any(be.get("action") == 0 and "raid" in str(be.get("title", "")).lower() for be in b38.boss_events)
            raid_spawn_ok = any(e.get("type") in raider_types for e in b38.entities.values())
            # Kill raiders across all 3 waves with Sharpness 5 diamond sword
            b38.send_command("clear"); b38.pump(0.15)
            clear_inv_and_equip(b38, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
            b38.send_command("enchant sharpness 5"); b38.pump(0.2)
            b38.send_command("gamemode creative"); b38.pump(0.15)
            for _round in range(45):
                if any(be.get("action") == 1 for be in b38.boss_events) and any(e.get("effect") == 31 for e in b38.mob_effects_added):
                    break
                cur_raiders = [eid for eid, e in list(b38.entities.items()) if e.get("type") in raider_types]
                if not cur_raiders:
                    b38.pump(0.25)
                    continue
                for reid in cur_raiders:
                    re = b38.entities.get(reid)
                    if re:
                        b38.send_move_pos(re["x"], re["y"], re["z"] + 1.0, True)
                        b38.send_attack(reid)
                b38.pump(0.55)
            b38.pump(0.4)
            raid_rem_ok = any(be.get("action") == 1 for be in b38.boss_events)
            raid_hero_ok = any(e.get("effect") == 31 for e in b38.mob_effects_added)
            raid_happy_ok = any(p.get("particle_id") == 54 for p in b38.particles)
            if raid_omen_ok and raid_add_ok and raid_spawn_ok and raid_rem_ok and raid_hero_ok and raid_happy_ok:
                checks38.append("raid(omen+bar+3waves+victory+hero31+happy54)")
            else:
                gaps38.append(
                    f"raid failed: omen={raid_omen_ok} add={raid_add_ok} spawn={raid_spawn_ok} "
                    f"rem={raid_rem_ok} hero31={raid_hero_ok} happy54={raid_happy_ok}"
                )

            # Return to survival at test pad (clean any leftover raiders and /tp cleanly back so 38c/38d are isolated)
            b38.send_command("kill @e[type=pillager]")
            b38.send_command("kill @e[type=vindicator]")
            b38.send_command("kill @e[type=evoker]")
            b38.send_command("kill @e[type=ravager]")
            b38.send_command("gamemode survival")
            b38.send_command("heal")
            b38.send_command(f"tp {px} {base_y} {pz}")
            b38.pump(0.4)

            # 38c. Trial Spawner (37630 -> 37632 + Breeze 17 + trial_key 1682) & Vault (37640 + trial_key -> loot + flame 40)
            tsx, tsy, tsz = px + 3, base_y, pz + 2
            pre_breeze = {eid for eid, e in b38.entities.items() if e.get("type") == ENTITY_BREEZE}
            pre_ts_items = set(b38.entities.keys())
            b38.send_command(f"setblock {tsx} {tsy} {tsz} trial_spawner")
            def _has_ts_key():
                return any(
                    eid not in pre_ts_items and isinstance(b38.entity_meta.get(eid, {}).get(8), dict)
                    and b38.entity_meta[eid][8].get("item_id") == ITEM_TRIAL_KEY
                    for eid in b38.entity_meta
                ) or (b38.find_inv_slot(ITEM_TRIAL_KEY) is not None)
            b38.pump(2.5, stop_fn=lambda: (
                b38.get_block(tsx, tsy, tsz) == 37632
                and any(eid not in pre_breeze and e.get("type") == ENTITY_BREEZE for eid, e in b38.entities.items())
                and _has_ts_key()
            ))
            ts_act_ok = (b38.get_block(tsx, tsy, tsz) == 37632)
            ts_breeze_ok = any(eid not in pre_breeze and e.get("type") == ENTITY_BREEZE for eid, e in b38.entities.items())
            ts_key_ok = _has_ts_key()

            vx_v, vy_v, vz_v = px - 3, base_y, pz + 2
            b38.send_command(f"setblock {vx_v} {vy_v} {vz_v} vault")
            b38.pump(0.3)
            b38.send_command("clear"); b38.pump(0.15)
            clear_inv_and_equip(b38, "trial_key", 1, ITEM_TRIAL_KEY)
            b38.pump(0.2, stop_fn=lambda: b38.inv_slots.get(36, {}).get("item_id") == ITEM_TRIAL_KEY)
            pre_v_items = set(b38.entities.keys())
            b38.particles.clear()
            b38.send_use_item_on(vx_v, vy_v, vz_v, face=1, hand=0)
            b38.pump(0.7)
            v_key_used = (b38.inv_slots.get(36, {}).get("item_id", 0) != ITEM_TRIAL_KEY)
            v_loot_ok = any(
                eid not in pre_v_items and isinstance(b38.entity_meta.get(eid, {}).get(8), dict)
                and b38.entity_meta[eid][8].get("item_id") in (ITEM_DIAMOND, ITEM_EMERALD)
                for eid in b38.entity_meta
            ) or (b38.find_inv_slot(ITEM_DIAMOND) is not None or b38.find_inv_slot(ITEM_EMERALD) is not None)
            v_flame_ok = any(p.get("particle_id") == 40 for p in b38.particles)
            if ts_act_ok and ts_breeze_ok and ts_key_ok and v_key_used and v_loot_ok:
                checks38.append(f"trial(spawner+breeze+key+vault_loot,flame={v_flame_ok})")
            else:
                gaps38.append(
                    f"trial/vault failed: act={ts_act_ok}({b38.get_block(tsx, tsy, tsz)}) breeze={ts_breeze_ok} "
                    f"key={ts_key_ok} v_used={v_key_used} v_loot={v_loot_ok} v_flame={v_flame_ok}"
                )

            # 38d. Mace (1399) Smash Attack (fall >2.5 blocks -> bonus damage + particle 30) & Crossbow (1517 -> arrow 6)
            b38.send_command("clear"); b38.pump(0.15)
            clear_inv_and_equip(b38, "mace", 1, ITEM_MACE)
            pre_m_cows = {eid for eid, e in b38.entities.items() if e.get("type") == ENTITY_COW}
            b38.send_command(f"summon cow {px} {base_y} {pz + 2}")
            b38.pump(0.6, stop_fn=lambda: any(eid not in pre_m_cows and e.get("type") == ENTITY_COW for eid, e in b38.entities.items()))
            m_cows = [eid for eid, e in b38.entities.items() if eid not in pre_m_cows and e.get("type") == ENTITY_COW]
            mace_kill_ok = False
            mace_part30_ok = False
            if m_cows:
                mcid = m_cows[0]
                b38.particles.clear()
                b38.removed_eids.clear()
                # Fall 5 blocks (in air -> near ground, still falling so fall_distance=5.0) and smash cow in 1 hit!
                b38.send_move_pos(px + 0.5, float(base_y) + 6.0, pz + 1.5, False)
                b38.pump(0.08)
                b38.send_move_pos(px + 0.5, float(base_y) + 1.0, pz + 1.5, False)
                b38.pump(0.08)
                b38.send_attack(mcid)
                b38.pump(0.5)
                b38.send_move_pos(px + 0.5, float(base_y), pz + 0.5, True)
                b38.pump(0.15)
                mace_kill_ok = (mcid in b38.removed_eids)
                mace_part30_ok = any(p.get("particle_id") == 30 for p in b38.particles)

            b38.send_command("clear"); b38.pump(0.15)
            b38.send_command("give arrow 4"); b38.pump(0.25)
            clear_inv_and_equip(b38, "crossbow", 1, ITEM_CROSSBOW)
            b38.pump(0.25, stop_fn=lambda: b38.inv_slots.get(36, {}).get("item_id") == ITEM_CROSSBOW)
            pkt_cb0 = len(b38.play_packets)
            b38.send_use_item(0, 0.0, 0.0)
            b38.pump(0.5)
            cb_arrow_ok = any(pid == 1 and d.get("type") == ENTITY_ARROW for pid, _, d in b38.play_packets[pkt_cb0:])
            if mace_kill_ok and mace_part30_ok and cb_arrow_ok:
                checks38.append("mace(smash+part30)+crossbow(arrow6)")
            else:
                gaps38.append(f"mace/crossbow failed: mace_1hit={mace_kill_ok} part30={mace_part30_ok} crossbow_arrow={cb_arrow_ok} pos=({b38.x:.1f},{b38.y:.1f},{b38.z:.1f}) hp={b38.health:.1f} cow={b38.entities.get(m_cows[0]) if m_cows else None}")

            # 38e. Armor Stand (1430 -> entity 5) & Item Frame (1400 -> entity 76)
            b38.send_command("clear"); b38.pump(0.15)
            clear_inv_and_equip(b38, "armor_stand", 1, ITEM_ARMOR_STAND)
            b38.pump(0.2, stop_fn=lambda: b38.inv_slots.get(36, {}).get("item_id") == ITEM_ARMOR_STAND)
            pkt_as0 = len(b38.play_packets)
            b38.send_use_item_on(px + 2, base_y - 1, pz - 2, face=1, hand=0)
            b38.pump(0.4)
            as_ok = any(pid == 1 and d.get("type") == ENTITY_ARMOR_STAND for pid, _, d in b38.play_packets[pkt_as0:])

            clear_inv_and_equip(b38, "item_frame", 1, ITEM_ITEM_FRAME)
            b38.pump(0.2, stop_fn=lambda: b38.inv_slots.get(36, {}).get("item_id") == ITEM_ITEM_FRAME)
            pkt_if0 = len(b38.play_packets)
            b38.send_use_item_on(px - 2, base_y - 1, pz - 2, face=1, hand=0)
            b38.pump(0.4)
            if_ok = any(pid == 1 and d.get("type") == ENTITY_ITEM_FRAME for pid, _, d in b38.play_packets[pkt_if0:])
            if as_ok and if_ok:
                checks38.append("armor_stand(5)+item_frame(76)")
            else:
                gaps38.append(f"armor_stand/item_frame failed: as5={as_ok} if76={if_ok}")

            # 38f. Sticky Piston Push + Pull: sticky_piston facing +X(east) -> stone pushed to +2 -> unpower -> stone pulled back to +1!
            spx, spy, spz = px - 4, base_y, pz - 4
            # Place sticky_piston via player looking west so it faces east (+X) OR setblock sticky_piston (default facing north = -Z!)
            # Default sticky_piston state is facing north (0,0,-1), so block in front is (spx, spy, spz - 1) and pushed to (spx, spy, spz - 2)!
            b38.send_command(f"fill {spx - 1} {spy} {spz - 3} {spx + 2} {spy + 1} {spz + 1} air")
            b38.send_command(f"setblock {spx} {spy} {spz} sticky_piston")
            b38.send_command(f"setblock {spx} {spy} {spz - 1} stone")
            b38.send_command(f"setblock {spx + 1} {spy} {spz} lever")
            b38.pump(0.35)
            b38.send_set_held_slot(8)
            # Power lever -> piston extends, head at spz-1, stone pushed to spz-2!
            b38.send_use_item_on(spx + 1, spy, spz, face=1, hand=0)
            b38.pump(0.6)
            st_head = b38.get_block(spx, spy, spz - 1)
            st_pushed = b38.get_block(spx, spy, spz - 2)
            push_ok = (2385 <= st_head <= 2408 and st_pushed == 1)
            # Unpower lever -> sticky piston retracts & pulls stone back to spz-1!
            b38.send_use_item_on(spx + 1, spy, spz, face=1, hand=0)
            b38.pump(0.6)
            st_pulled = b38.get_block(spx, spy, spz - 1)
            st_after2 = b38.get_block(spx, spy, spz - 2)
            pull_ok = (st_pulled == 1 and st_after2 == 0)
            if push_ok and pull_ok:
                checks38.append(f"sticky_piston(push_head={st_head}+pull_stone)")
            else:
                gaps38.append(f"sticky_piston failed: push_ok={push_ok}(head={st_head},pushed={st_pushed}) pull_ok={pull_ok}(pulled={st_pulled},after2={st_after2})")

            all_proto_errors.extend(b38.proto_errors)
            ok38 = (len(gaps38) == 0 and len(b38.proto_errors) == 0)
            record(
                "T38_step4w_query_raid_trial_mace_crossbow_stands_pistons", ok38,
                f"checks={checks38}, proto_err={len(b38.proto_errors)}",
                gaps38,
            )
            b38.close(); b38 = None
        except Exception as e:
            record("T38_step4w_query_raid_trial_mace_crossbow_stands_pistons", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if q_srv: q_srv.stop()
            if b38: b38.close()

        # ======================================================================
        # T39: Step 4X — CB 137 UPDATE_RECIPES, CB 78 / SB 47 RECIPE_BOOK_SETTINGS,
        #      CB 4 AWARD_STATS / SB 12 REQUEST_STATS, CB 126 TAB_LIST,
        #      and Live Online-Mode Mojang hasJoined HTTP Verification + Properties
        # ======================================================================
        b39: Optional[McBot] = None
        online_srv: Optional[ServerRunner] = None
        httpd: Optional[http.server.ThreadingHTTPServer] = None
        b39_bad: Optional[McBot] = None
        b39_ok: Optional[McBot] = None
        try:
            checks39: List[str] = []
            gaps39: List[str] = []

            # 39a. Join Sync: CB 137 UPDATE_RECIPES (7 property sets + >200 stonecutter) & CB 78 RECIPE_BOOK_SETTINGS
            b39 = McBot("Bot39", port=CRIMSON_PORT)
            login_ready(b39)
            b39.pump(0.3)

            expected_psets = {
                "minecraft:furnace_input",
                "minecraft:blast_furnace_input",
                "minecraft:smoker_input",
                "minecraft:campfire_input",
                "minecraft:smithing_base",
                "minecraft:smithing_template",
                "minecraft:smithing_addition",
            }
            rec_ok = False
            sc_len = 0
            ps_keys = set()
            if b39.update_recipes:
                ur = b39.update_recipes[-1]
                ps = ur.get("property_sets", {})
                ps_keys = set(ps.keys())
                sc_len = len(ur.get("stonecutter", []))
                rec_ok = (expected_psets.issubset(ps_keys) and all(len(ps[k]) > 0 for k in expected_psets) and sc_len > 200)
            rb_init_ok = (len(b39.recipe_book_settings) >= 1 and len(b39.recipe_book_settings[-1].get("books", [])) == 4)
            if rec_ok and rb_init_ok:
                checks39.append(f"join_recipes(psets=7,sc={sc_len})+rb_settings")
            else:
                gaps39.append(f"join recipes/rb failed: rec_ok={rec_ok}(ps={len(ps_keys)},sc={sc_len}) rb_init={rb_init_ok}")

            # 39b. SB 47 RECIPE_BOOK_CHANGE_SETTINGS -> updated CB 78 RECIPE_BOOK_SETTINGS
            b39.recipe_book_settings.clear()
            b39.send_recipe_book_change_settings(0, True, True)
            b39.pump(0.6, stop_fn=lambda: len(b39.recipe_book_settings) >= 1)
            rb_rt_ok = (
                len(b39.recipe_book_settings) >= 1
                and b39.recipe_book_settings[-1].get("books", [None])[0] == (True, True)
            )
            if rb_rt_ok:
                checks39.append("recipe_book_roundtrip(book0=T,T)")
            else:
                gaps39.append(f"recipe_book round-trip failed: {b39.recipe_book_settings}")

            # 39c. Live Stats: kill pig(103), send SB 12 action=1 -> CB 4 AWARD_STATS
            b39.send_command("gamemode survival")
            b39.send_command("heal")
            b39.pump(0.2)
            px = int(math.floor(b39.x))
            pz = int(math.floor(b39.z))
            base_y = int(math.floor(b39.y))
            prepare_flat_pad(b39, px, base_y, pz, r=6)
            clear_inv_and_equip(b39, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
            b39.send_command("enchant sharpness 5")
            b39.pump(0.2)
            pre_pigs = {eid for eid, e in b39.entities.items() if e.get("type") == ENTITY_PIG}
            b39.send_command(f"summon pig {px + 2} {base_y} {pz}")
            b39.pump(0.6, stop_fn=lambda: any(eid not in pre_pigs and e.get("type") == ENTITY_PIG for eid, e in b39.entities.items()))
            new_pigs = [eid for eid, e in b39.entities.items() if eid not in pre_pigs and e.get("type") == ENTITY_PIG]
            if new_pigs:
                peid = new_pigs[0]
                b39.removed_eids.clear()
                for _ in range(8):
                    if peid in b39.removed_eids:
                        break
                    pe = b39.entities.get(peid)
                    if pe:
                        b39.send_move_pos(pe["x"], pe["y"], pe["z"] + 1.2, True)
                    b39.send_attack(peid)
                    b39.pump(0.35, stop_fn=lambda: peid in b39.removed_eids)
            b39.stats_updates.clear()
            b39.send_client_command(1)  # REQUEST_STATS
            b39.pump(0.6, stop_fn=lambda: len(b39.stats_updates) >= 1)
            stats_map: Dict[Tuple[int, int], int] = {}
            if b39.stats_updates:
                for st_t, st_id, st_v in b39.stats_updates[-1].get("stats", []):
                    stats_map[(st_t, st_id)] = st_v
            st_play = stats_map.get((8, 1), 0)
            st_dmg = stats_map.get((8, 25), 0)
            st_kills = stats_map.get((8, 33), 0)
            st_pig = stats_map.get((6, ENTITY_PIG), 0)
            if st_play > 0 and st_dmg > 0 and st_kills >= 1 and st_pig >= 1:
                checks39.append(f"award_stats(play={st_play},dmg={st_dmg},kills={st_kills},pig={st_pig})")
            else:
                gaps39.append(f"award_stats failed: pigs={new_pigs} stats={stats_map}")

            # 39d. Live TabList: /tablist Welcome to Crimson | MC 26.4.1 -> CB 126 TAB_LIST
            b39.tab_lists.clear()
            b39.send_command("tablist Welcome to Crimson | MC 26.4.1")
            b39.pump(0.6, stop_fn=lambda: len(b39.tab_lists) >= 1)
            tl_ok = (
                len(b39.tab_lists) >= 1
                and b39.tab_lists[-1].get("header") == "Welcome to Crimson"
                and b39.tab_lists[-1].get("footer") == "MC 26.4.1"
            )
            if tl_ok:
                checks39.append("tablist(Welcome to Crimson|MC 26.4.1)")
            else:
                gaps39.append(f"tablist failed: {b39.tab_lists}")

            all_proto_errors.extend(b39.proto_errors)
            b39.close(); b39 = None

            # 39e. Real Online-Mode Mojang hasJoined HTTP Verification + Properties Forwarding!
            mock_state: Dict[str, Any] = {"mode": "reject", "requests": []}

            class MockMojangHandler(http.server.BaseHTTPRequestHandler):
                def log_message(self, format, *args):
                    pass

                def do_GET(self):
                    parsed = urllib.parse.urlparse(self.path)
                    qs = urllib.parse.parse_qs(parsed.query)
                    uname = qs.get("username", [""])[0]
                    sid = qs.get("serverId", [""])[0]
                    mock_state["requests"].append((parsed.path, uname, sid))
                    if mock_state["mode"] == "accept":
                        body = json.dumps({
                            "id": "069a79f444e94726a5befca90e38aaf5",
                            "name": "NotchTest",
                            "properties": [
                                {"name": "textures", "value": "e30=", "signature": "MOJANG_SIG"}
                            ],
                        }).encode("utf-8")
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                    else:
                        self.send_response(404)
                        self.send_header("Content-Length", "0")
                        self.end_headers()

            mock_http_port = 25578
            online_mc_port = 25575
            httpd = http.server.ThreadingHTTPServer(("127.0.0.1", mock_http_port), MockMojangHandler)
            t_http = threading.Thread(target=httpd.serve_forever, daemon=True)
            t_http.start()

            online_work = os.path.join(harness_dir, "run_test_online")
            online_srv = ServerRunner(
                binary_path, online_work, data_src, port=online_mc_port,
                extra_env={
                    "ONLINE_MODE": "true",
                    "SESSION_SERVER_URL": f"http://127.0.0.1:{mock_http_port}/hasJoined",
                },
            )
            online_srv.start()

            # Case A: Mock returns 404 -> Login CB 0 Disconnect "Failed to verify username!"
            mock_state["mode"] = "reject"
            mock_state["requests"].clear()
            b39_bad = McBot("BadAuthBot", port=online_mc_port)
            rej_ok = False
            rej_reason = None
            try:
                b39_bad.login_and_enter_play()
            except RuntimeError as ex:
                rej_reason = str(ex)
                rej_ok = (
                    b39_bad.login_disconnect_reason is not None
                    and "Failed to verify username!" in b39_bad.login_disconnect_reason
                )
            rej_req_ok = any(
                u == "BadAuthBot" and sid == b39_bad.auth_digest and bool(b39_bad.auth_digest)
                for _, u, sid in mock_state["requests"]
            )
            all_proto_errors.extend(b39_bad.proto_errors)
            b39_bad.close(); b39_bad = None

            # Case B: Mock returns 200 JSON -> Encrypted login succeeds, serverId matches auth_digest,
            #         UUID + textures + MOJANG_SIG forwarded in BOTH LoginFinished & PlayerInfoUpdate!
            mock_state["mode"] = "accept"
            mock_state["requests"].clear()
            b39_ok = McBot("NotchTest", port=online_mc_port)
            lf = b39_ok.login_and_enter_play()
            b39_ok.pump(1.5, stop_fn=lambda: b39_ok.eid != -1 and len(b39_ok.player_info_adds) >= 1)
            expected_uuid = "069a79f4-44e9-4726-a5be-fca90e38aaf5"
            expected_prop = ("textures", "e30=", "MOJANG_SIG")
            acc_req_ok = any(
                u == "NotchTest" and sid == b39_ok.auth_digest and bool(b39_ok.auth_digest)
                for _, u, sid in mock_state["requests"]
            )
            lf_ok = (
                b39_ok.encrypted
                and lf is not None
                and lf.get("uuid") == expected_uuid
                and expected_prop in lf.get("props", [])
            )
            pi_ok = any(
                ent.get("uuid") == expected_uuid and expected_prop in ent.get("props", [])
                for pkt in b39_ok.player_info_adds
                for ent in pkt.get("entries", [])
            )
            all_proto_errors.extend(b39_ok.proto_errors)
            b39_ok.close(); b39_ok = None

            online_srv.stop(); online_srv = None
            httpd.shutdown(); httpd.server_close(); httpd = None

            if rej_ok and rej_req_ok and acc_req_ok and lf_ok and pi_ok:
                checks39.append("online_hasJoined(404_reject+200_enc+uuid+textures_sig)")
            else:
                gaps39.append(
                    f"online_hasJoined failed: rej_ok={rej_ok}(reason={rej_reason}) rej_req={rej_req_ok} "
                    f"acc_req={acc_req_ok} lf_ok={lf_ok}(lf={lf}) pi_ok={pi_ok} reqs={mock_state['requests']}"
                )

            ok39 = (len(gaps39) == 0 and len(all_proto_errors) == 0)
            record(
                "T39_step4x_recipes_stats_tablist_online_auth", ok39,
                f"checks={checks39}, proto_err={len(all_proto_errors)}",
                gaps39,
            )
        except Exception as e:
            record("T39_step4x_recipes_stats_tablist_online_auth", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b39: b39.close()
            if b39_bad: b39_bad.close()
            if b39_ok: b39_ok.close()
            if online_srv: online_srv.stop()
            if httpd:
                try: httpd.shutdown(); httpd.server_close()
                except Exception: pass

        # ======================================================================
        # T40: Steps 4Y + 4Z — Tab-Complete, Ping/Pong, GameRules UI, Difficulty Lock,
        #      Pick Block, Edit Book, Command Block, End Portal 12-Eye + LEVEL_EVENT 1038,
        #      Eye of Ender Throw, and Nether Respawn Anchor Charge/Set/Explode!
        # ======================================================================
        b40: Optional[McBot] = None
        try:
            checks40: List[str] = []
            gaps40: List[str] = []

            b40 = McBot("Bot40", port=CRIMSON_PORT)
            login_ready(b40)
            b40.send_command("gamemode creative")
            b40.send_command("heal")
            b40.pump(0.25)
            px = int(math.floor(b40.x))
            pz = int(math.floor(b40.z))
            base_y = int(math.floor(b40.y))
            prepare_flat_pad(b40, px, base_y, pz, r=8)

            # 40a. SB 15 COMMAND_SUGGESTION("/game") -> CB 16 COMMAND_SUGGESTIONS includes gamemode & gamerule
            b40.command_suggestions.clear()
            b40.send_command_suggestion(42, "/game")
            b40.pump(0.6, stop_fn=lambda: len(b40.command_suggestions) >= 1)
            cs_matches = {m[0] for cs in b40.command_suggestions for m in cs.get("matches", [])}
            if "gamemode" in cs_matches and "gamerule" in cs_matches:
                checks40.append("tab_complete(/game->gamemode+gamerule)")
            else:
                gaps40.append(f"tab_complete failed: {b40.command_suggestions}")

            # 40b. SB 38 PING_REQUEST(0x123456789ABC) -> CB 64 PONG_RESPONSE exact echo
            b40.pong_responses.clear()
            ping_val = 0x123456789ABC
            b40.send_ping_request(ping_val)
            b40.pump(0.5, stop_fn=lambda: ping_val in b40.pong_responses)
            if ping_val in b40.pong_responses:
                checks40.append("play_ping_pong(exact_i64)")
            else:
                gaps40.append(f"play ping/pong failed: {b40.pong_responses}")

            # 40c. SB 12 (action=2 REQUEST_GAME_RULES) -> CB 41 (>=58 rules) + SB 58 SET_GAME_RULE(18 -> "true")
            b40.game_rule_updates.clear()
            b40.send_client_command(2)
            b40.pump(0.6, stop_fn=lambda: len(b40.game_rule_updates) >= 1)
            gr0 = b40.game_rule_updates[-1] if b40.game_rule_updates else {}
            b40.game_rule_updates.clear()
            b40.send_set_game_rule([(18, "true")])
            b40.pump(0.6, stop_fn=lambda: len(b40.game_rule_updates) >= 1)
            gr1 = b40.game_rule_updates[-1] if b40.game_rule_updates else {}
            # Restore keep_inventory=false cleanly
            b40.send_set_game_rule([(18, "false")]); b40.pump(0.2)
            if len(gr0) >= 58 and gr1.get("minecraft:keep_inventory") == "true":
                checks40.append(f"gamerules_ui(n={len(gr0)},keep_inv=true)")
            else:
                gaps40.append(f"gamerules_ui failed: n={len(gr0)} keep_inv={gr1.get('minecraft:keep_inventory')}")

            # 40d. SB 36 PICK_ITEM_FROM_BLOCK (in Creative on stone block -> held slot becomes stone=1)
            b40.send_command(f"setblock {px + 2} {base_y} {pz} stone")
            b40.send_command("clear")
            b40.pump(0.25)
            b40.send_set_held_slot(0); b40.pump(0.1)
            b40.send_pick_item_from_block(px + 2, base_y, pz, False)
            b40.pump(0.5, stop_fn=lambda: b40.inv_slots.get(36 + b40.held_slot, {}).get("item_id") == 1)
            picked_id = b40.inv_slots.get(36 + b40.held_slot, {}).get("item_id", 0)
            if picked_id == 1:
                checks40.append("pick_block(stone=1)")
            else:
                gaps40.append(f"pick_block failed: held={b40.held_slot} item={picked_id}")

            # 40e. SB 24 EDIT_BOOK (writable_book 1397 -> signed written_book 1398 with title "Crimson Manual")
            clear_inv_and_equip(b40, "writable_book", 1, ITEM_WRITABLE_BOOK)
            b40.send_edit_book(0, ["Page 1 of Crimson", "Protocol 779"], title="Crimson Manual")
            b40.pump(0.5, stop_fn=lambda: b40.inv_slots.get(36, {}).get("item_id") == ITEM_WRITTEN_BOOK)
            wb_slot = b40.inv_slots.get(36, {})
            if wb_slot.get("item_id") == ITEM_WRITTEN_BOOK and wb_slot.get("components", {}).get("custom_name") == "Crimson Manual":
                checks40.append("edit_book(written_book+title)")
            else:
                gaps40.append(f"edit_book failed: slot36={wb_slot}")

            # 40f. SB 55 SET_COMMAND_BLOCK (flags=4 auto, "say CB_LIVE") -> chat contains "CB_LIVE"
            b40.send_command(f"setblock {px - 2} {base_y} {pz} command_block")
            b40.pump(0.2)
            b40.chat_log.clear()
            b40.send_set_command_block(px - 2, base_y, pz, "say CB_LIVE", mode=2, flags=4)
            b40.pump(0.6, stop_fn=lambda: any("CB_LIVE" in str(m) for m in b40.chat_log))
            if any("CB_LIVE" in str(m) for m in b40.chat_log):
                checks40.append("command_block(CB_LIVE)")
            else:
                gaps40.append(f"command_block failed: chat={b40.chat_log[-3:]}")

            # 40g. End Portal Frame 12-eye lighting + LEVEL_EVENT 1038!
            epx, epy, epz = px, base_y, pz + 4
            b40.send_command(f"fill {epx - 2} {epy} {epz - 2} {epx + 2} {epy + 1} {epz + 2} air")
            ring = [
                (epx - 1, epz - 2), (epx, epz - 2), (epx + 1, epz - 2),
                (epx - 1, epz + 2), (epx, epz + 2), (epx + 1, epz + 2),
                (epx - 2, epz - 1), (epx - 2, epz), (epx - 2, epz + 1),
                (epx + 2, epz - 1), (epx + 2, epz), (epx + 2, epz + 1),
            ]
            for rx, rz in ring:
                b40.send_command(f"setblock {rx} {epy} {rz} end_portal_frame")
            b40.pump(0.35)
            clear_inv_and_equip(b40, "ender_eye", 16, ITEM_ENDER_EYE)
            b40.level_events.clear()
            for rx, rz in ring:
                b40.send_use_item_on(rx, epy, rz, face=1, hand=0)
                b40.pump(0.05)
            b40.pump(0.5)
            lit_cnt = sum(
                1 for ix in (-1, 0, 1) for iz in (-1, 0, 1)
                if b40.get_block(epx + ix, epy, epz + iz) == 11615
            )
            has_1038 = any(ev.get("event") == 1038 for ev in b40.level_events)
            if lit_cnt == 9 and has_1038:
                checks40.append("end_portal(9/9+ev1038)")
            else:
                gaps40.append(f"end_portal failed: lit={lit_cnt}/9 ev1038={has_1038}")

            # 40h. Eye of Ender (1302) throw via USE_ITEM -> ADD_ENTITY (eye_of_ender = 51)
            b40.send_command("gamemode survival")
            b40.pump(0.2)
            clear_inv_and_equip(b40, "ender_eye", 4, ITEM_ENDER_EYE)
            pkt_e0 = len(b40.play_packets)
            b40.send_use_item(0, 0.0, -15.0)
            b40.pump(0.5, stop_fn=lambda: any(pid == 1 and d.get("type") == ENTITY_EYE_OF_ENDER for pid, _, d in b40.play_packets[pkt_e0:]))
            eye_ok = any(pid == 1 and d.get("type") == ENTITY_EYE_OF_ENDER for pid, _, d in b40.play_packets[pkt_e0:])
            if eye_ok:
                checks40.append("eye_of_ender(ent51)")
            else:
                gaps40.append("eye_of_ender throw did not spawn entity 51")

            # 40i. Nether Respawn Anchor: charge(26007->26008) + set respawn in Nether + explode in Overworld!
            b40.send_command("dim nether")
            b40.pump(2.0, stop_fn=lambda: b40.dim == "minecraft:the_nether" and len(b40.chunks) >= 9)
            nx, ny, nz = int(math.floor(b40.x)), int(math.floor(b40.y)), int(math.floor(b40.z))
            b40.send_command(f"setblock {nx + 2} {ny} {nz} respawn_anchor")
            b40.pump(0.3)
            clear_inv_and_equip(b40, "glowstone", 4, ITEM_GLOWSTONE)
            b40.send_use_item_on(nx + 2, ny, nz, face=1, hand=0)
            b40.pump(0.4)
            ra_charged_nether = b40.get_block(nx + 2, ny, nz)
            b40.chat_log.clear()
            b40.send_set_held_slot(8); b40.pump(0.08)
            b40.send_use_item_on(nx + 2, ny, nz, face=1, hand=0)
            b40.pump(0.45, stop_fn=lambda: any("respawn point set" in str(m).lower() for m in b40.chat_log))
            ra_nether_respawn = any("respawn point set" in str(m).lower() for m in b40.chat_log)

            # Overworld Respawn Anchor explosion!
            b40.send_command("dim overworld")
            b40.pump(2.0, stop_fn=lambda: b40.dim == "minecraft:overworld" and len(b40.chunks) >= 9)
            b40.send_command(f"tp {px} {base_y} {pz}")
            b40.send_command("heal")
            b40.pump(0.4)
            rax, ray, raz = px - 3, base_y, pz - 3
            b40.send_command(f"setblock {rax} {ray} {raz} respawn_anchor")
            b40.pump(0.3)
            clear_inv_and_equip(b40, "glowstone", 2, ITEM_GLOWSTONE)
            b40.send_use_item_on(rax, ray, raz, face=1, hand=0)
            b40.pump(0.35)
            b40.explosions.clear()
            b40.send_set_held_slot(8); b40.pump(0.08)
            b40.send_use_item_on(rax, ray, raz, face=1, hand=0)
            b40.pump(0.5)
            ra_ow_cleared = (b40.get_block(rax, ray, raz) == 0)
            ra_ow_exp = (len(b40.explosions) >= 1)
            if ra_charged_nether == 26008 and ra_nether_respawn and ra_ow_cleared:
                checks40.append(f"respawn_anchor(nether_26008+set+ow_explode={ra_ow_exp})")
            else:
                gaps40.append(
                    f"respawn_anchor failed: nether_st={ra_charged_nether} set={ra_nether_respawn} "
                    f"ow_air={ra_ow_cleared} ow_exp={ra_ow_exp}"
                )

            # 40j. SB 4 CHANGE_DIFFICULTY(3) + SB 29 LOCK_DIFFICULTY(true) -> CB 11 (3, locked=True)
            b40.difficulty_updates.clear()
            b40.send_change_difficulty(3)
            b40.pump(0.4, stop_fn=lambda: b40.difficulty == 3)
            b40.send_lock_difficulty(True)
            b40.pump(0.4, stop_fn=lambda: b40.difficulty_locked)
            if b40.difficulty == 3 and b40.difficulty_locked:
                checks40.append("difficulty(hard+locked)")
            else:
                gaps40.append(f"difficulty/lock failed: diff={b40.difficulty} locked={b40.difficulty_locked} upds={b40.difficulty_updates}")

            all_proto_errors.extend(b40.proto_errors)
            ok40 = (len(gaps40) == 0 and len(b40.proto_errors) == 0)
            record(
                "T40_step4yz_protocol_rituals_and_blocks", ok40,
                f"checks={checks40}, proto_err={len(b40.proto_errors)}",
                gaps40,
            )
            b40.close(); b40 = None
        except Exception as e:
            record("T40_step4yz_protocol_rituals_and_blocks", False, f"{e}\n{traceback.format_exc(limit=3)}")
            if b40: b40.close()

    finally:
        srv.stop()

    return results, all_proto_errors


def main():
    binary_path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/projects/crimson/crimson_step4z")
    print(f"=== Crimson MC 26.4.1 (Protocol 779) Phase 3 Parity & Stress Suite (T26-T40) ===")
    print(f"Binary: {binary_path}", flush=True)
    results, proto_errors = run_suite(binary_path)
    passed = sum(1 for r in results if r.passed)
    print(f"\n=== PHASE 3 SUMMARY: {passed}/{len(results)} PASSED | TOTAL PROTO 779 ERRORS: {len(proto_errors)} ===", flush=True)
    for err in proto_errors[:15]:
        print(f"  PROTO_ERR: {err}", flush=True)
    sys.exit(0 if passed == len(results) and len(proto_errors) == 0 else 1)


if __name__ == "__main__":
    main()
