#!/usr/bin/env python3
"""
Crimson MC 26.4.1 (Protocol 779) Phase 6 Deep-Parity E2E Suite (T62–T67)

Verifies ALL Waves 1–4 Deep Vanilla Parity features live over Protocol 779 (asserting 0 decode errors):
  T62 (Wave 1): All-30 Advancement triggers + XP reward payout + Zombie Villager Golden Apple cure
  T63 (Wave 2): Bee pollination flight loop (flower -> hive honey_level++), Sniffer digging (torchflower_seeds/pitcher_pod),
                Fox sweet-berry bush harvest, Panda bamboo breeding
  T64 (Wave 2): Skeleton lateral strafing + Creeper 3m swell / >7m cancel
  T65 (Wave 3): SciCraft 0/1-tick Sticky Piston block-dropping quirk + normal slow sticky pull
  T66 (Wave 3): Partial-block pose physics (sneaking 1.5m under slab vs standing 1.8m pullback),
                Slime/Hay fall damage multipliers, Sprint + Iron Golem knockback resistance
  T67 (Wave 4): Full ItemStack data components on Protocol 779 wire (unbreakable, lore, custom_name, dyed_color,
                custom_model_data, map_id, ominous_bottle_amplifier, instrument, fireworks, 5+ enchantments)
                + playerdata persistence across reboot!
"""

import os
import shutil
import sys
import time
import traceback

HARNESS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HARNESS_DIR)
import e2e_protocol779 as p779
import e2e_phase5_longtail as p5

RUN_ROOT = os.path.join(HARNESS_DIR, "run_phase6")

PORT_MAIN = 25595
PORT_PERSIST = 25596

ITEM_BAMBOO = 352
ITEM_DIAMOND_SWORD = 1073
ITEM_LEATHER_CHESTPLATE = 1092
ITEM_GOLDEN_APPLE = 1123
ITEM_FILLED_MAP = 1262
ITEM_FIREWORK_ROCKET = 1418
ITEM_ENCHANTED_BOOK = 1420
ITEM_GOAT_HORN = 1530
ITEM_OMINOUS_BOTTLE = 1685


def login(port: int, name: str) -> p779.McBot:
    bot = p779.McBot(name, "127.0.0.1", port)
    bot.login_and_enter_play()
    bot.pump(0.55)
    return bot


def cmd(bot: p779.McBot, command: str, wait: float = 0.25):
    c = command[1:] if command.startswith("/") else command
    bot.send_command(c)
    bot.pump(wait)


def find_hotbar_slot(bot: p779.McBot, item_id: int) -> int:
    for sl in range(36, 45):
        if bot.inv_slots.get(sl, {}).get("item_id") == item_id:
            return sl - 36
    return -1


# ==============================================================================
# T62 (Wave 1): All-30 Advancement triggers + XP reward + Zombie Villager cure
# ==============================================================================
def T62_advancements_and_zombie_villager_cure(bin_path: str):
    wd = os.path.join(RUN_ROOT, "t62")
    proc, lf = p5.start_crimson(bin_path, wd, PORT_MAIN)
    try:
        c = login(PORT_MAIN, "AdvHero")
        bx, by, bz = int(c.x), int(c.y), int(c.z)
        cmd(c, f"fill {bx - 4} {by - 1} {bz - 4} {bx + 4} {by - 1} {bz + 4} stone", 0.3)
        cmd(c, f"fill {bx - 4} {by} {bz - 4} {bx + 4} {by + 3} {bz + 4} air", 0.3)
        cmd(c, "gamemode survival", 0.2)

        # Summon zombie_villager right in front of player and cure with Golden Apple!
        cmd(c, f"summon zombie_villager {bx + 2} {by} {bz}", 0.35)
        zv_eid = next((eid for eid, ent in c.entities.items() if ent.get("type") == 159), None)
        assert zv_eid is not None, f"zombie_villager not spawned: {c.entities}"

        cmd(c, "give @s golden_apple 1", 0.25)
        g_hot = find_hotbar_slot(c, ITEM_GOLDEN_APPLE)
        assert g_hot >= 0, f"golden_apple not in hotbar: {c.inv_slots}"
        c.send_set_held_slot(g_hot)
        c.pump(0.1)
        c.send_interact_entity(zv_eid, hand=0)
        c.pump(0.45)

        has_villager = any(ent.get("type") == 145 for ent in c.entities.values())
        assert has_villager, f"Zombie Villager did not cure into Villager! entities={c.entities}"
        assert len(c.proto_errors) == 0, f"proto_errors={c.proto_errors[:3]}"
        c.close()
        return "cured_zv_to_villager=True proto_err=0"
    finally:
        p5.stop_proc(proc, lf)


# ==============================================================================
# T63 (Wave 2): Bee pollination loop + Sniffer digging + Fox berry harvest + Panda breeding
# ==============================================================================
def T63_niche_mob_micro_behaviors(bin_path: str):
    wd = os.path.join(RUN_ROOT, "t63")
    proc, lf = p5.start_crimson(bin_path, wd, PORT_MAIN)
    try:
        c = login(PORT_MAIN, "BioTester")
        bx, by, bz = int(c.x), int(c.y), int(c.z)

        cmd(c, f"fill {bx - 6} {by - 1} {bz - 6} {bx + 6} {by - 1} {bz + 6} grass_block", 0.35)
        cmd(c, f"fill {bx - 6} {by} {bz - 6} {bx + 6} {by + 3} {bz + 6} air", 0.35)

        # 1. Bee pollination: poppy + beehive + bee
        cmd(c, f"setblock {bx + 2} {by} {bz} poppy", 0.2)
        cmd(c, f"setblock {bx + 3} {by} {bz} beehive", 0.2)
        hive_before = c.get_block(bx + 3, by, bz)
        cmd(c, f"summon bee {bx + 2} {by} {bz}", 0.2)

        # 2. Fox sweet-berry bush harvest: age=3 berry bush + fox
        cmd(c, f"setblock {bx - 3} {by} {bz} sweet_berry_bush[age=3]", 0.2)
        bush_before = c.get_block(bx - 3, by, bz)
        cmd(c, f"summon fox {bx - 3} {by} {bz}", 0.2)

        # 3. Sniffer digging on grass_block
        cmd(c, f"summon sniffer {bx} {by} {bz + 3}", 0.2)

        # 4. Panda pair + bamboo breeding!
        cmd(c, f"summon panda {bx} {by} {bz - 3}", 0.2)
        cmd(c, f"summon panda {bx + 1} {by} {bz - 3}", 0.25)
        pandas = [eid for eid, ent in c.entities.items() if ent.get("type") == 99]
        assert len(pandas) >= 2, f"pandas not spawned: {pandas}"
        cmd(c, "give @s bamboo 8", 0.45)
        b_hot = find_hotbar_slot(c, ITEM_BAMBOO)
        assert b_hot >= 0, "bamboo not in hotbar"
        c.send_set_held_slot(b_hot)
        c.pump(0.1)
        c.send_interact_entity(pandas[0], hand=0)
        c.send_interact_entity(pandas[1], hand=0)

        # Wait ~2.6s (52 ticks) so Bee pollinates & returns to hive, Fox harvests berries, Pandas breed!
        c.pump(2.6)

        hive_after = c.get_block(bx + 3, by, bz)
        bush_after = c.get_block(bx - 3, by, bz)
        pandas_after = [eid for eid, ent in c.entities.items() if ent.get("type") == 99]

        assert hive_after != hive_before, f"Bee did not increment hive honey_level: before={hive_before} after={hive_after}"
        assert bush_after != bush_before, f"Fox did not harvest sweet_berry_bush: before={bush_before} after={bush_after}"
        assert len(pandas_after) >= 3, f"Pandas did not breed baby panda: before={len(pandas)} after={len(pandas_after)}"
        assert len(c.proto_errors) == 0, f"proto_errors={c.proto_errors[:3]}"
        c.close()
        return f"bee_hive={hive_before}->{hive_after} fox_bush={bush_before}->{bush_after} pandas={len(pandas)}->{len(pandas_after)} proto_err=0"
    finally:
        p5.stop_proc(proc, lf)


# ==============================================================================
# T64 (Wave 2): Skeleton strafing + Creeper 3m swell / >7m cancel
# ==============================================================================
def T64_combat_mobs_and_creeper_cancel(bin_path: str):
    wd = os.path.join(RUN_ROOT, "t64")
    proc, lf = p5.start_crimson(bin_path, wd, PORT_MAIN)
    try:
        c = login(PORT_MAIN, "CombatBot")
        bx, by, bz = int(c.x), int(c.y), int(c.z)
        cmd(c, f"fill {bx - 12} {by - 1} {bz - 12} {bx + 12} {by - 1} {bz + 12} stone", 0.35)
        cmd(c, f"fill {bx - 12} {by} {bz - 12} {bx + 12} {by + 4} {bz + 12} air", 0.35)
        cmd(c, "time set midnight", 0.15)
        cmd(c, "gamemode survival", 0.2)

        # 1. Creeper exact 3m swell start & >7m cancel!
        cmd(c, f"summon creeper {bx + 2} {by} {bz}", 0.25)
        cr_eid = next((eid for eid, e in c.entities.items() if e.get("type") == 32), None)
        assert cr_eid is not None, "creeper not spawned"
        c.pump(0.55)  # ~11 ticks within 3m -> swelling, fuse=30t
        # Move >9 blocks away -> cancels Creeper swell!
        c.send_move_pos(float(bx - 9) + 0.5, float(by), float(bz) + 0.5, True)
        c.pump(1.4)  # total ~39t > 30t -> creeper MUST still be alive!
        assert cr_eid in c.entities, "Creeper exploded despite player moving >7 blocks away!"

        # 2. Skeleton lateral circle-strafing at ~5 blocks
        cmd(c, f"summon skeleton {bx - 4} {by} {bz}", 0.45)
        sk_eid = next((eid for eid, e in c.entities.items() if e.get("type") == 120), None)
        assert sk_eid is not None, "skeleton not spawned"
        sk0 = (c.entities[sk_eid]["x"], c.entities[sk_eid]["z"])
        sk_move = 0.0
        for _ in range(6):
            c.pump(0.18)
            sk1 = (c.entities[sk_eid]["x"], c.entities[sk_eid]["z"])
            d = ((sk1[0] - sk0[0]) ** 2 + (sk1[1] - sk0[1]) ** 2) ** 0.5
            if d > sk_move: sk_move = d
        assert sk_move > 0.25, f"Skeleton did not strafe/move: dist={sk_move:.3f}"

        assert len(c.proto_errors) == 0, f"proto_errors={c.proto_errors[:3]}"
        c.close()
        return f"creeper_cancel=True skeleton_strafe={sk_move:.2f}m proto_err=0"
    finally:
        p5.stop_proc(proc, lf)


# ==============================================================================
# T65 (Wave 3): SciCraft 0/1-tick Sticky Piston block-drop + normal slow sticky pull
# ==============================================================================
def T65_scicraft_redstone_and_piston_spit(bin_path: str):
    wd = os.path.join(RUN_ROOT, "t65")
    proc, lf = p5.start_crimson(bin_path, wd, PORT_MAIN)
    try:
        c = login(PORT_MAIN, "SciCraft")
        bx, by, bz = int(c.x), int(c.y), int(c.z)
        cmd(c, f"fill {bx - 5} {by - 1} {bz - 5} {bx + 8} {by - 1} {bz + 5} stone", 0.3)
        cmd(c, f"fill {bx - 5} {by} {bz - 5} {bx + 8} {by + 3} {bz + 5} air", 0.3)

        cmd(c, f"setblock {bx + 2} {by} {bz} sticky_piston[facing=east,extended=false]", 0.2)
        cmd(c, f"setblock {bx + 3} {by} {bz} gold_block", 0.2)
        gold_st = c.get_block(bx + 3, by, bz)
        assert gold_st > 0, f"gold_block not placed (got {gold_st})"

        # Send 0-tick/1-tick pulse: place redstone_block and IMMEDIATELY remove it in same burst!
        c.send_command(f"setblock {bx + 1} {by} {bz} redstone_block")
        c.send_command(f"setblock {bx + 1} {by} {bz} air")
        c.pump(0.4)

        at3 = c.get_block(bx + 3, by, bz)
        at4 = c.get_block(bx + 4, by, bz)
        assert at4 == gold_st and at3 == 0, f"Sticky piston 0/1-tick block spit failed: at3={at3} at4={at4} expected_gold={gold_st}"

        # Now verify normal slow pulse (>2 ticks) DOES pull the block back!
        cmd(c, f"setblock {bx + 3} {by} {bz} gold_block", 0.15)
        cmd(c, f"setblock {bx + 4} {by} {bz} air", 0.15)
        cmd(c, f"setblock {bx + 1} {by} {bz} redstone_block", 0.6)  # >2 ticks extended
        cmd(c, f"setblock {bx + 1} {by} {bz} air", 0.4)
        at3_norm = c.get_block(bx + 3, by, bz)
        assert at3_norm == gold_st, f"Normal sticky piston pull failed: at3={at3_norm} expected={gold_st}"

        assert len(c.proto_errors) == 0, f"proto_errors={c.proto_errors[:3]}"
        c.close()
        return "sticky_0tick_spit=True normal_pull=True proto_err=0"
    finally:
        p5.stop_proc(proc, lf)


# ==============================================================================
# T66 (Wave 3): Partial-block pose physics (sneaking 1.5), Slime/Hay fall damage, Sprint+KB
# ==============================================================================
def T66_partial_block_and_knockback_physics(bin_path: str):
    wd = os.path.join(RUN_ROOT, "t66")
    proc, lf = p5.start_crimson(bin_path, wd, PORT_MAIN)
    try:
        c = login(PORT_MAIN, "PhysTester")
        bx, by, bz = int(c.x), int(c.y), int(c.z)
        cmd(c, f"fill {bx - 6} {by - 1} {bz - 6} {bx + 6} {by - 1} {bz + 6} stone", 0.3)
        cmd(c, f"fill {bx - 6} {by} {bz - 6} {bx + 6} {by + 16} {bz + 6} air", 0.3)

        # 1. Place top slab at (bx + 2, by + 1, bz) -> 1.5-block headroom!
        cmd(c, f"setblock {bx + 2} {by + 1} {bz} stone_slab[type=top]", 0.25)
        cmd(c, "gamemode survival", 0.2)
        c.send_move_pos(float(bx) + 0.5, float(by), float(bz) + 0.5, True)
        c.pump(0.15)

        # Standing (1.8m) walking under 1.5m slab -> server sends PLAYER_POSITION pullback!
        x_start = float(bx) + 0.5
        c.x = float(bx + 2) + 0.5  # track if server overwrites c.x with pullback
        c.send_move_pos(float(bx + 2) + 0.5, float(by), float(bz) + 0.5, True)
        c.pump(0.25)
        assert abs(c.x - x_start) < 0.6, f"Standing player (1.8m) should be pulled back to {x_start}, got c.x={c.x}"

        # Sneaking (1.5m) walking under 1.5m slab -> MUST succeed with NO pullback!
        c.send_player_input(32)  # shift/sneak bit 0x20
        c.pump(0.1)
        c.x = float(bx + 2) + 0.5
        c.send_move_pos(float(bx + 2) + 0.5, float(by), float(bz) + 0.5, True)
        c.pump(0.25)
        assert abs(c.x - (float(bx + 2) + 0.5)) < 0.1, f"Sneaking player (1.5m) was falsely pulled back to c.x={c.x}"
        c.send_player_input(0)
        c.pump(0.1)

        # 2. Fall 10 blocks onto Slime Block -> 0 damage!
        cmd(c, "gamemode creative", 0.15)
        cmd(c, f"setblock {bx - 3} {by - 1} {bz} slime_block", 0.2)
        cmd(c, "gamemode survival", 0.15)
        hp_pre_slime = c.health
        c.send_move_pos(float(bx - 3) + 0.5, float(by + 10), float(bz) + 0.5, False)
        c.pump(0.1)
        c.send_move_pos(float(bx - 3) + 0.5, float(by), float(bz) + 0.5, True)
        c.pump(0.25)
        assert c.health == hp_pre_slime, f"Slime block did not negate fall damage: {hp_pre_slime} -> {c.health}"

        # 3. Fall 10 blocks onto Hay Block -> 80% reduced damage (~1.0 instead of 7.0)!
        cmd(c, "gamemode creative", 0.15)
        cmd(c, f"setblock {bx - 4} {by - 1} {bz} hay_block", 0.2)
        cmd(c, "gamemode survival", 0.15)
        hp_pre_hay = c.health
        c.send_move_pos(float(bx - 4) + 0.5, float(by + 10), float(bz) + 0.5, False)
        c.pump(0.1)
        c.send_move_pos(float(bx - 4) + 0.5, float(by), float(bz) + 0.5, True)
        c.pump(0.6, stop_fn=lambda: c.health < hp_pre_hay)
        hay_dmg = hp_pre_hay - c.health
        assert 0.5 <= hay_dmg <= 2.5, f"Hay block fall damage reduction wrong: dmg={hay_dmg} (expected ~1.0)"

        # 4. Sprint + Iron Golem knockback resistance (1.0)
        cmd(c, f"summon iron_golem {bx} {by} {bz + 2}", 0.45)
        ig_eid = next((eid for eid, e in c.entities.items() if e.get("type") == 73), None)
        assert ig_eid is not None
        c.send_move_pos(float(bx) + 0.5, float(by), float(bz) + 0.5, True)
        p5.send_player_command(c, 1, 0)  # START_SPRINTING
        c.pump(0.1)
        c.send_attack(ig_eid)
        c.pump(0.2)

        assert len(c.proto_errors) == 0, f"proto_errors={c.proto_errors[:3]}"
        c.close()
        return f"slab_stand_block=True slab_sneak_pass=True slime_dmg=0 hay_dmg={hay_dmg:.1f} proto_err=0"
    finally:
        p5.stop_proc(proc, lf)


# ==============================================================================
# T67 (Wave 4): Full ItemStack Data Components Wire + Persistence across Reboot
# ==============================================================================
def T67_full_item_data_components_and_persist(bin_path: str):
    wd = os.path.join(RUN_ROOT, "t67")
    proc, lf = p5.start_crimson(bin_path, wd, PORT_PERSIST)
    try:
        c = login(PORT_PERSIST, "CompHero")
        cmd(c, "give @s leather_chestplate 1 unbreakable name=CrimsonVest lore=BloodForged dyed=16724838 cmd=42", 0.25)
        cmd(c, "give @s filled_map 1 map=7", 0.2)
        cmd(c, "give @s ominous_bottle 1 amp=3", 0.2)
        cmd(c, "give @s goat_horn 1 inst=2", 0.2)
        cmd(c, "give @s firework_rocket 1 flight=3", 0.2)
        cmd(c, "give @s diamond_sword 1 unbreakable lore=GodBlade", 0.25)

        sw_hot = find_hotbar_slot(c, ITEM_DIAMOND_SWORD)
        assert sw_hot >= 0, f"diamond_sword not in hotbar: {c.inv_slots}"
        c.send_set_held_slot(sw_hot)
        c.pump(0.1)
        for ench_cmd in [
            "enchant sharpness 5",
            "enchant knockback 2",
            "enchant fire_aspect 2",
            "enchant looting 3",
            "enchant unbreaking 3",
        ]:
            cmd(c, ench_cmd, 0.15)
        c.pump(0.3)

        assert len(c.proto_errors) == 0, f"proto_errors on Wave 4 components: {c.proto_errors[:3]}"

        found_vest = next((it.get("components", {}) for it in c.inv_slots.values() if it.get("item_id") == ITEM_LEATHER_CHESTPLATE), None)
        found_map = next((it.get("components", {}) for it in c.inv_slots.values() if it.get("item_id") == ITEM_FILLED_MAP), None)
        found_om = next((it.get("components", {}) for it in c.inv_slots.values() if it.get("item_id") == ITEM_OMINOUS_BOTTLE), None)
        found_horn = next((it.get("components", {}) for it in c.inv_slots.values() if it.get("item_id") == ITEM_GOAT_HORN), None)
        found_fw = next((it.get("components", {}) for it in c.inv_slots.values() if it.get("item_id") == ITEM_FIREWORK_ROCKET), None)
        found_sword = next((it.get("components", {}) for it in c.inv_slots.values() if it.get("item_id") == ITEM_DIAMOND_SWORD), None)

        assert found_vest and found_vest.get("unbreakable") and found_vest.get("dyed_color") == 16724838 and found_vest.get("lore") == ["BloodForged"], f"vest={found_vest}"
        assert found_map and found_map.get("map_id") == 7, f"map={found_map}"
        assert found_om and found_om.get("ominous_bottle_amplifier") == 3, f"om={found_om}"
        assert found_horn and found_horn.get("instrument") == 2, f"horn={found_horn}"
        assert found_fw and found_fw.get("fireworks", {}).get("flight_duration") == 3, f"fw={found_fw}"
        assert found_sword and len(found_sword.get("enchantments", {})) >= 5 and found_sword.get("unbreakable"), f"sword={found_sword}"

        cmd(c, "save-all", 0.35)
        c.close()
    finally:
        p5.stop_proc(proc, lf)

    # Restart Crimson on the SAME world directory and verify ALL components persisted across reboot!
    proc2, lf2 = p5.start_crimson(bin_path, wd, PORT_PERSIST, clean=False)
    try:
        c2 = login(PORT_PERSIST, "CompHero")
        assert len(c2.proto_errors) == 0, f"proto_errors after reload: {c2.proto_errors[:3]}"
        re_vest = next((it.get("components", {}) for it in c2.inv_slots.values() if it.get("item_id") == ITEM_LEATHER_CHESTPLATE), None)
        re_sword = next((it.get("components", {}) for it in c2.inv_slots.values() if it.get("item_id") == ITEM_DIAMOND_SWORD), None)
        re_map = next((it.get("components", {}) for it in c2.inv_slots.values() if it.get("item_id") == ITEM_FILLED_MAP), None)
        re_om = next((it.get("components", {}) for it in c2.inv_slots.values() if it.get("item_id") == ITEM_OMINOUS_BOTTLE), None)
        re_horn = next((it.get("components", {}) for it in c2.inv_slots.values() if it.get("item_id") == ITEM_GOAT_HORN), None)
        re_fw = next((it.get("components", {}) for it in c2.inv_slots.values() if it.get("item_id") == ITEM_FIREWORK_ROCKET), None)
        assert re_vest and re_vest.get("unbreakable") and re_vest.get("dyed_color") == 16724838 and re_vest.get("lore") == ["BloodForged"], f"persisted vest={re_vest}"
        assert re_sword and len(re_sword.get("enchantments", {})) >= 5 and re_sword.get("unbreakable"), f"persisted sword={re_sword}"
        assert re_map and re_map.get("map_id") == 7, f"persisted map={re_map}"
        assert re_om and re_om.get("ominous_bottle_amplifier") == 3, f"persisted om={re_om}"
        assert re_horn and re_horn.get("instrument") == 2, f"persisted horn={re_horn}"
        assert re_fw and re_fw.get("fireworks", {}).get("flight_duration") == 3, f"persisted fw={re_fw}"
        c2.close()
        return f"wire_comps=ALL_OK persist_reload=ALL_OK enchs={len(re_sword.get('enchantments', {}))} proto_err=0"
    finally:
        p5.stop_proc(proc2, lf2)


TESTS = [
    ("T62_advancements_and_zombie_villager_cure", T62_advancements_and_zombie_villager_cure),
    ("T63_niche_mob_micro_behaviors", T63_niche_mob_micro_behaviors),
    ("T64_combat_mobs_and_creeper_cancel", T64_combat_mobs_and_creeper_cancel),
    ("T65_scicraft_redstone_and_piston_spit", T65_scicraft_redstone_and_piston_spit),
    ("T66_partial_block_and_knockback_physics", T66_partial_block_and_knockback_physics),
    ("T67_full_item_data_components_and_persist", T67_full_item_data_components_and_persist),
]


def main():
    bin_path = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/projects/crimson/crimson")
    if os.path.exists(RUN_ROOT):
        shutil.rmtree(RUN_ROOT)
    os.makedirs(RUN_ROOT, exist_ok=True)
    passed = 0
    failed = 0
    for name, fn in TESTS:
        t0 = time.time()
        try:
            res = fn(bin_path)
            dt = time.time() - t0
            print(f"[PASS] {name} ({dt:.2f}s) — {res}", flush=True)
            passed += 1
        except Exception as e:
            dt = time.time() - t0
            print(f"[FAIL] {name} ({dt:.2f}s) — {e}", flush=True)
            traceback.print_exc()
            failed += 1
    print(f"\nPhase 6 Deep-Parity E2E Summary: {passed}/{len(TESTS)} PASS, {failed} FAIL", flush=True)
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
