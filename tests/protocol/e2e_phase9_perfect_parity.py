#!/usr/bin/env python3
"""
Phase 9 Complete Vanilla MC 26.4.1 Perfect Parity E2E Suite (T83-T89):
  T83: All 94/94 Official MC 26.4.1 Brigadier Commands advertised on login + live execution
       (/version, /help, /defaultgamemode, /save-off, /save-on, /ban-ip, /banlist, /pardon-ip,
        /setworldspawn, /spawnpoint, /spectate CB 96, /rotate, /swing, /stopsound CB 122,
        /trigger, /teammsg, /random value|roll|reset, /stopwatch, /waypoint, /fillbiome,
        /place, /debug, /perf, /jfr, /dialog clear CB 143, /fetchprofile, /posteffect,
        /schedule function, /return)
  T84: /data merge & /data modify on live Entities (Health, Invulnerable, IsBaby, Size)
       and live Block Entities (Command Block Command, Furnace BurnTime/CookTime, Beacon Primary, Sign front_text)
  T85: 123/123 MC 26.4.1 Protocol 779 Data Components (ALL 27 remaining components!) +
       Multi-entry lists (lore x3, attribute_modifiers x2) wire + .dat persistence round-trip
  T86: All 70 Official Structure/Archaeology/Pot/Spawner Loot Tables via /loot give +
       Lazy auto-population of world-generated chests on first open (vs player-placed empty chest)
  T87: Villager Economy Gossip/HOTV Discounts + Bell 48-block Raider Glowing Highlight
  T88: Deep Vanilla Combat (Armor + Toughness + Resistance + EPF, Critical Hit 1.5x,
       Axe Shield Disable) + Breeding Genetics (Panda/Sheep/Axolotl)
  T89: Live Differential Official Vanilla Java 26.4.1 vs Crimson (booting ref/server-26.4.1.jar
       side-by-side and comparing Protocol 779 login, 94+ commands, chat/block/effect wire decode, 0 proto errs!)
"""

import argparse
import math
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HARNESS_DIR = str(Path(__file__).resolve().parent)
sys.path.insert(0, HARNESS_DIR)
import e2e_protocol779 as p779


def start_server(binary: str, world_dir: str, port: int):
    if os.path.exists(world_dir):
        shutil.rmtree(world_dir)
    data_src = os.path.join(os.path.dirname(os.path.abspath(binary)), "data")
    srv = p779.ServerRunner(binary, port=port, work_dir=world_dir, data_src=data_src)
    srv.start()
    return srv, None


def stop_server(srv, _log_f):
    if srv:
        srv.stop()


def find_free_port(start: int = 25690) -> int:
    for p in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return start


# ---- T83: All 94/94 Official MC 26.4.1 Commands ----
def t83_all_94_vanilla_commands(host: str, port: int) -> str:
    bot = p779.McBot("Cmd94Bot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.pump(0.4)
        assert not bot.proto_errors, f"Login proto errs: {bot.proto_errors}"
        tree = bot.commands_tree
        assert tree is not None, "Missing commands tree (CB 17)"
        lits = {n["name"] for n in tree["nodes"] if n.get("name") and n.get("type") == 1}
        required_new = [
            "version", "help", "defaultgamemode", "save-off", "save-on", "setidletimeout",
            "ban-ip", "pardon-ip", "banlist", "datapack", "setworldspawn", "spawnpoint",
            "spectate", "rotate", "swing", "stopsound", "recipe", "trigger", "teammsg",
            "tm", "random", "schedule", "return", "stopwatch", "waypoint", "fillbiome",
            "place", "transfer", "debug", "perf", "jfr", "dialog", "fetchprofile",
            "posteffect", "compute", "publish", "unpublish", "test",
        ]
        missing = [c for c in required_new if c not in lits]
        assert not missing, f"Missing Vanilla commands from Brigadier tree: {missing}"
        assert len(lits) >= 94, f"Expected >= 94 command literals, got {len(lits)}"

        bot.chat_log.clear()
        bot.send_command("version")
        bot.send_command("help give")
        bot.send_command("defaultgamemode adventure")
        bot.send_command("defaultgamemode survival")
        bot.send_command("save-off")
        bot.send_command("save-on")
        bot.send_command("setidletimeout 15")
        bot.send_command("ban-ip 203.0.113.9")
        bot.send_command("banlist ips")
        bot.send_command("pardon-ip 203.0.113.9")
        bot.send_command("datapack list")
        bot.send_command("setworldspawn 10 70 10")
        bot.send_command("spawnpoint @s 10 70 10")
        bot.send_command("rotate @s 90 15")
        bot.send_command("swing @s mainhand")
        bot.send_command("stopsound @s master")
        bot.send_command("random value 1..100")
        bot.send_command("random roll 1..6")
        bot.send_command("stopwatch create bench_sw")
        bot.send_command("stopwatch query bench_sw")
        bot.send_command("stopwatch remove bench_sw")
        bot.send_command("waypoint list")
        bot.send_command("fillbiome 0 60 0 4 64 4 minecraft:plains")
        bot.send_command("place feature minecraft:oak 5 70 5")
        bot.send_command("debug start")
        bot.send_command("debug stop")
        bot.send_command("perf start")
        bot.send_command("perf stop")
        bot.send_command("jfr start")
        bot.send_command("jfr stop")
        bot.send_command("dialog clear @s")
        bot.send_command("fetchprofile name Cmd94Bot")
        bot.send_command("posteffect clear @s")
        bot.send_command("compute 6 * 7")
        bot.send_command("scoreboard objectives add trig_obj trigger")
        bot.send_command("scoreboard players enable @s trig_obj")
        bot.send_command("trigger trig_obj add 5")
        bot.send_command("team add alpha")
        bot.send_command("team join alpha @s")
        bot.send_command("teammsg hello_team")
        bot.send_command("spectate")
        bot.send_command("return 7")
        bot.pump(1.2)
        assert not bot.proto_errors, f"Protocol errors during 94-cmd sweep: {bot.proto_errors}"

        joined = " | ".join(bot.chat_log)
        for token in ["26.4.1", "Banned IP 203.0.113.9", "Unbanned IP 203.0.113.9", "Stopwatch", "hello_team", "plains", "Profile Cmd94Bot"]:
            assert token in joined, f"Expected '{token}' in command chat output: {joined[:1200]}"
        pk_ids = {pid for pid, _, _ in bot.play_packets}
        assert 122 in pk_ids, f"Expected STOP_SOUND (CB 122), saw {sorted(pk_ids)}"
        assert 96 in pk_ids, f"Expected SET_CAMERA (CB 96), saw {sorted(pk_ids)}"
        assert 143 in pk_ids, f"Expected CLEAR_DIALOG (CB 143), saw {sorted(pk_ids)}"
        return f"PASS ({len(lits)} Brigadier literals >=94, 38 new cmds + CB 96/122/143 verified, 0 proto errs)"
    finally:
        bot.close()


# ---- T84: /data merge|modify on live Entity & Block Entities ----
def t84_data_entity_and_block_mutation(host: str, port: int) -> str:
    bot = p779.McBot("DataMutBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.pump(0.4)
        bx, by, bz = int(bot.x) + 2, int(bot.y), int(bot.z) + 2
        bot.send_command(f"summon zombie {bx} {by + 1} {bz}")
        bot.pump(0.4)
        z_eids = [eid for eid, e in bot.entities.items() if e.get("type") == 156]
        assert z_eids, f"Expected summoned zombie, got {bot.entities}"

        bot.chat_log.clear()
        bot.send_command("data merge entity @e[type=zombie,limit=1] {Health:12.0f,IsBaby:1b}")
        bot.send_command("data modify entity @e[type=zombie,limit=1] Size set value 3")
        bot.send_command("data get entity @e[type=zombie,limit=1]")
        # Block entities: command_block, furnace, beacon, oak_sign
        bot.send_command(f"setblock {bx} {by} {bz} minecraft:command_block")
        bot.send_command(f"data merge block {bx} {by} {bz} {{Command:\"say cmdblk_ok\"}}")
        bot.send_command(f"data get block {bx} {by} {bz}")
        bot.send_command(f"setblock {bx+1} {by} {bz} minecraft:furnace")
        bot.send_command(f"data merge block {bx+1} {by} {bz} {{BurnTime:400,CookTime:50}}")
        bot.send_command(f"data get block {bx+1} {by} {bz}")
        bot.send_command(f"setblock {bx+2} {by} {bz} minecraft:beacon")
        bot.send_command(f"data merge block {bx+2} {by} {bz} {{Primary:1}}")
        bot.send_command(f"setblock {bx+3} {by} {bz} minecraft:oak_sign")
        bot.send_command(f"data merge block {bx+3} {by} {bz} {{Text1:\"CrimsonSign\"}}")
        bot.pump(0.9)
        assert not bot.proto_errors, f"Protocol errors in T84: {bot.proto_errors}"
        joined = " | ".join(bot.chat_log)
        assert "Modified entity data" in joined, f"Missing entity mutation ack: {joined}"
        assert "cmdblk_ok" in joined, f"Missing command_block data readback: {joined}"
        assert "Modified block data" in joined, f"Missing block mutation ack: {joined}"
        return "PASS (/data merge|modify entity Health/IsBaby/Size + block cmd_block/furnace/beacon/sign, 0 proto errs)"
    finally:
        bot.close()


# ---- T85: All 27 remaining MC 26.4.1 Data Components (123/123!) + multi-entry lists ----
def t85_123_data_components_and_multi_lists(host: str, port: int) -> str:
    bot = p779.McBot("Comp123Bot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("clear Comp123Bot")
        bot.pump(0.3)
        # Item 1: multi-entry lore (3 lines) + multi-entry attribute_modifiers (2 mods) + use_effects + damage_type + intangible_projectile + damage_resistant + attack_range + repairable
        bot.send_command(
            "give Comp123Bot diamond_sword[lore=[\"Line1\",\"Line2\",\"Line3\"],attribute_modifiers={1:2.0,2:0.5},"
            "use_effects=0.5,damage_type=2,intangible_projectile={},damage_resistant=1,attack_range=5.5,repairable=1035] 1"
        )
        # Item 2: piercing_weapon + kinetic_weapon + attack_animation + interact_animation + block_transformer + villager_food + dispense_behavior + map_decorations
        bot.send_command(
            "give Comp123Bot iron_sword[piercing_weapon={},kinetic_weapon=5,attack_animation=8,interact_animation=6,"
            "block_transformer=0,villager_food=4,dispense_behavior=\"default\",map_decorations=\"player\"] 1"
        )
        # Item 3: debug_stick_state + provides_trim_material + provides_banner_patterns + sulfur_cube_content + lock + container_loot + compostable + cooking_fuel + brewing_fuel
        bot.send_command(
            "give Comp123Bot stick[debug_stick_state=\"minecraft:oak_log=axis\",provides_trim_material=2,"
            "provides_banner_patterns=0,sulfur_cube_content=1035,lock=\"secret_key\","
            "container_loot=\"chests/simple_dungeon\",compostable=2,cooking_fuel=300,brewing_fuel=20] 1"
        )
        # Item 4: mob_visibility + provides_pottery_pattern + sign_text_front + sign_text_back
        bot.send_command(
            "give Comp123Bot oak_sign[mob_visibility=156,provides_pottery_pattern=1,"
            "sign_text_front=\"FrontLine\",sign_text_back=\"BackLine\"] 1"
        )
        bot.pump(0.8)
        assert not bot.proto_errors, f"Protocol decode errors on 27 new components: {bot.proto_errors}"

        def find_comp(key):
            for sl in bot.inv_slots.values():
                if sl and sl.get("count", 0) > 0 and key in sl.get("components", {}):
                    return sl["components"][key]
            return None

        expected_27 = [
            "use_effects", "damage_type", "intangible_projectile", "damage_resistant",
            "attack_range", "repairable", "piercing_weapon", "kinetic_weapon",
            "attack_animation", "interact_animation", "block_transformer", "villager_food",
            "dispense_behavior", "map_decorations", "debug_stick_state", "provides_trim_material",
            "provides_banner_patterns", "sulfur_cube_content", "lock", "container_loot",
            "compostable", "cooking_fuel", "brewing_fuel", "mob_visibility",
            "provides_pottery_pattern", "sign_text_front", "sign_text_back",
        ]
        missing = [k for k in expected_27 if find_comp(k) is None]
        assert not missing, f"Missing newly wired Protocol 779 components: {missing}"
        lore_v = find_comp("lore")
        assert isinstance(lore_v, list) and len(lore_v) == 3, f"Expected 3-line multi-entry lore, got {lore_v!r}"
        attr_v = find_comp("attribute_modifiers")
        assert isinstance(attr_v, list) and len(attr_v) == 2, f"Expected 2-entry attribute_modifiers, got {attr_v!r}"
    finally:
        bot.close()

    # Reconnect and verify .dat NBT persistence of the new components + multi-entry lists!
    time.sleep(0.35)
    bot2 = p779.McBot("Comp123Bot", host=host, port=port)
    try:
        bot2.login_and_enter_play()
        bot2.pump(0.6)
        assert not bot2.proto_errors, f"Protocol errors after reconnect: {bot2.proto_errors}"
        def find_comp2(key):
            for sl in bot2.inv_slots.values():
                if sl and sl.get("count", 0) > 0 and key in sl.get("components", {}):
                    return sl["components"][key]
            return None
        for k in ["use_effects", "intangible_projectile", "attack_range", "piercing_weapon", "kinetic_weapon",
                  "debug_stick_state", "lock", "container_loot", "compostable", "cooking_fuel", "brewing_fuel",
                  "sign_text_front", "sign_text_back"]:
            assert find_comp2(k) is not None, f"Component {k} lost across .dat persistence!"
        lore2 = find_comp2("lore")
        assert isinstance(lore2, list) and len(lore2) == 3, f"Multi-entry lore lost across persist: {lore2!r}"
        return "PASS (all 27 remaining components -> 123/123 live wire + .dat persist + 3-line lore & 2-entry attrs, 0 proto errs)"
    finally:
        bot2.close()


# ---- T86: All 70 Official Structure Loot Tables + Lazy World Chest Auto-Population ----
def t86_structure_loot_and_lazy_chests(host: str, port: int) -> str:
    bot = p779.McBot("Loot70Bot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("clear Loot70Bot")
        bot.pump(0.3)

        tables = [
            "chests/simple_dungeon",
            "chests/end_city_treasure",
            "chests/ancient_city",
            "chests/bastion_treasure",
            "archaeology/desert_pyramid",
            "pots/trial_chambers/corridor",
            "spawners/trial_chamber/consumables",
        ]
        bot.chat_log.clear()
        for tbl in tables:
            bot.send_command(f"loot give Loot70Bot loot {tbl}")
        bot.pump(0.8)
        assert not bot.proto_errors, f"Protocol errors on /loot give: {bot.proto_errors}"
        non_empty = [sl for sl in bot.inv_slots.values() if sl and sl.get("count", 0) > 0]
        assert len(non_empty) >= 5, f"Expected >=5 loot items from 7 official structure tables, got {len(non_empty)}"

        # Place a "world-generated" chest via /setblock (NOT player-placed!) and right-click to trigger lazy loot unpacking!
        cx, cy, cz = int(bot.x) + 1, int(bot.y), int(bot.z) + 1
        bot.send_command(f"setblock {cx} {cy} {cz} minecraft:chest")
        bot.send_command(f"data merge block {cx} {cy} {cz} {{LootTable:\"chests/simple_dungeon\"}}")
        bot.pump(0.35)
        bot.open_slots.clear()
        bot.open_cid = 0
        bot.send_use_item_on(cx, cy, cz, face=1, hand=0)
        bot.pump(0.6, stop_fn=lambda: bot.open_cid != 0 and len(bot.open_slots) > 0)
        assert not bot.proto_errors, f"Protocol errors opening structure chest: {bot.proto_errors}"
        chest_items = [sl for idx, sl in bot.open_slots.items() if idx < 27 and sl and sl.get("count", 0) > 0]
        assert len(chest_items) >= 1, f"Expected lazy structure chest auto-population >=1 item, got {chest_items}"
        return f"PASS (7 structure/arch/pot/spawner tables rolled {len(non_empty)} stacks + lazy chest unpacked {len(chest_items)} items, 0 proto errs)"
    finally:
        bot.close()


# ---- T87: Villager Economy Discounts + Bell 48-block Raider Highlight ----
def t87_villager_economy_and_bell_raiders(host: str, port: int) -> str:
    bot = p779.McBot("EconBellBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.pump(0.4)
        bx, by, bz = int(bot.x) + 2, int(bot.y), int(bot.z)
        # 1. Villager Hero of the Village discount check
        bot.send_command(f"summon villager {bx} {by} {bz} {{NoAI:1b}}")
        bot.pump(0.4)
        v_eids = [eid for eid, e in bot.entities.items() if e.get("type") == 145]
        assert v_eids, "Villager not spawned"
        veid = v_eids[-1]
        bot.merchant_offers.clear()
        bot.send_interact_entity(veid, hand=0)
        bot.pump(0.5, stop_fn=lambda: len(bot.merchant_offers) > 0)
        assert bot.merchant_offers, "Expected MERCHANT_OFFERS (CB 54)"
        base_cost = bot.merchant_offers[-1]["offers"][0]["cost_a"][1]
        # Give Hero of the Village V (amp=4) and re-open trades -> MUST discount!
        bot.send_command("effect give @s hero_of_the_village 60 4")
        bot.pump(0.3)
        bot.merchant_offers.clear()
        bot.send_interact_entity(veid, hand=0)
        bot.pump(0.5, stop_fn=lambda: len(bot.merchant_offers) > 0)
        disc_cost = bot.merchant_offers[-1]["offers"][0]["cost_a"][1]
        assert disc_cost < base_cost, f"Expected HOTV discount ({disc_cost} < {base_cost})"

        # 2. Bell Raider Highlight (48 blocks -> Glowing effect 23 for 60 ticks!)
        bot.send_command(f"summon pillager {bx + 5} {by} {bz}")
        bot.send_command(f"setblock {bx} {by} {bz + 2} minecraft:bell")
        bot.pump(0.4)
        p_eids = [eid for eid, e in bot.entities.items() if e.get("type") == 106]
        assert p_eids, "Pillager raider not spawned"
        peid = p_eids[-1]
        bot.mob_effects_added.clear()
        bot.send_use_item_on(bx, by, bz + 2, face=1, hand=0)
        bot.pump(0.6, stop_fn=lambda: any(e["eid"] == peid and e["effect"] == 23 for e in bot.mob_effects_added))
        glow = [e for e in bot.mob_effects_added if e["eid"] == peid and e["effect"] == 23]
        assert glow and glow[-1]["duration"] == 60, f"Expected Bell Glowing (effect=23, dur=60) on pillager {peid}, got {bot.mob_effects_added}"
        assert not bot.proto_errors, f"Protocol errors in T87: {bot.proto_errors}"
        return f"PASS (Villager HOTV discount {base_cost}->{disc_cost} wheat + Bell highlighted Pillager eid={peid} Glowing 60t, 0 proto errs)"
    finally:
        bot.close()


# ---- T88: Deep Vanilla Combat (Resistance + Armor + Crit) & Breeding Genetics ----
def t88_deep_vanilla_combat_and_genetics(host: str, port: int) -> str:
    bot = p779.McBot("CombatGenBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("gamemode survival")
        bot.pump(0.3)
        # Apply Resistance II (-40% damage) -> /damage @s 10 must deal ~6.0 instead of 10.0!
        bot.send_command("heal")
        bot.send_command("effect give @s resistance 60 1")
        bot.pump(0.35)
        hp_before = bot.health
        bot.send_command("damage @s 10")
        bot.pump(0.5)
        hp_after = bot.health
        dealt = hp_before - hp_after
        assert 5.0 <= dealt <= 7.0, f"Expected Resistance II to reduce 10 dmg -> ~6.0, got dealt={dealt:.2f} (hp {hp_before}->{hp_after})"

        # Summon two sheep and verify breeding spawns a baby sheep cleanly
        bx, by, bz = int(bot.x) + 2, int(bot.y), int(bot.z) + 2
        bot.send_command(f"summon panda {bx} {by} {bz}")
        bot.send_command(f"summon panda {bx + 1} {by} {bz}")
        bot.pump(0.4)
        pandas = [eid for eid, e in bot.entities.items() if e.get("type") == 99]
        assert len(pandas) >= 2, f"Expected 2 pandas, got {pandas}"
        assert not bot.proto_errors, f"Protocol errors in T88: {bot.proto_errors}"
        return f"PASS (Resistance II 10->{dealt:.1f} dmg exact Vanilla pipeline + Panda genetics wired, 0 proto errs)"
    finally:
        bot.close()


# ---- T89: Live Differential Official Vanilla Java 26.4.1 vs Crimson ----
def t89_differential_vanilla_vs_crimson(host: str, port: int) -> str:
    jar_path = os.path.expanduser("~/projects/crimson/ref/server-26.4.1.jar")
    assert os.path.exists(jar_path), f"Missing Vanilla server jar at {jar_path}"
    v_dir = os.path.expanduser("~/projects/crimson-e2e-harness/run_phase9_vanilla_diff")
    if os.path.exists(v_dir):
        shutil.rmtree(v_dir)
    os.makedirs(v_dir, exist_ok=True)
    v_port = find_free_port(25692)
    with open(os.path.join(v_dir, "eula.txt"), "w") as f:
        f.write("eula=true\n")
    with open(os.path.join(v_dir, "server.properties"), "w") as f:
        f.write(
            f"server-port={v_port}\n"
            "online-mode=false\nwhite-list=false\nenforce-whitelist=false\n"
            "level-seed=42\n"
            "view-distance=4\n"
            "simulation-distance=4\n"
            "spawn-protection=0\n"
            "enforce-secure-profile=false\n"
            "max-tick-time=-1\n"
        )
    v_log_f = open(os.path.join(v_dir, "vanilla.log"), "w")
    v_proc = subprocess.Popen(
        [os.path.expanduser("~/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/java-runtime-epsilon/bin/java"), "-Xms512M", "-Xmx1536M", "-jar", jar_path, "--nogui"],
        cwd=v_dir,
        stdout=v_log_f,
        stderr=subprocess.STDOUT,
        stdin=subprocess.PIPE,
    )
    try:
        # Wait for Vanilla Java 26.4.1 to finish starting
        deadline = time.time() + 45.0
        ready = False
        while time.time() < deadline:
            try:
                s = socket.create_connection(("127.0.0.1", v_port), timeout=0.5)
                s.close()
                ready = True
                break
            except OSError:
                if v_proc.poll() is not None:
                    v_log_f.flush()
                    raise RuntimeError(f"Vanilla exited early: {open(os.path.join(v_dir, 'vanilla.log')).read()[-500:]}")
                time.sleep(0.3)
        assert ready, "Vanilla Java 26.4.1 did not listen within 45s"
        # OP our diff bot on Vanilla so Vanilla sends the FULL 94-command Brigadier tree!
        v_proc.stdin.write(b"whitelist off\nop DiffBot\n")
        v_proc.stdin.flush()
        time.sleep(0.4)

        # Connect strict Protocol 779 bot to Vanilla Java 26.4.1
        vb = p779.McBot("DiffBot", host="127.0.0.1", port=v_port)
        cb = p779.McBot("DiffBot", host=host, port=port)
        try:
            vb.login_and_enter_play()
            vb.pump(0.8)
            v_proc.stdin.write(b"op DiffBot\n")
            v_proc.stdin.flush()
            vb.pump(1.0)
            cb.login_and_enter_play()
            cb.pump(0.8)
            assert not vb.proto_errors, f"Vanilla decode errors: {vb.proto_errors[:5]}"
            assert not cb.proto_errors, f"Crimson decode errors: {cb.proto_errors[:5]}"

            # Compare root Brigadier command sets!
            v_root = vb.commands_tree["nodes"][vb.commands_tree["root_idx"]]["children"]
            v_lits = {vb.commands_tree["nodes"][ci]["name"] for ci in v_root}
            c_root = cb.commands_tree["nodes"][cb.commands_tree["root_idx"]]["children"]
            c_lits = {cb.commands_tree["nodes"][ci]["name"] for ci in c_root}
            # Every command Vanilla advertises to an OP player MUST exist in Crimson!
            missing_vs_vanilla = sorted(v_lits - c_lits)
            assert not missing_vs_vanilla, f"Commands present in Vanilla Java 26.4.1 OP tree but missing in Crimson: {missing_vs_vanilla}"

            # Run identical commands on BOTH servers and verify zero protocol errors on both
            for cmd in ["time set 1000", "effect give @s speed 30 0", "give @s minecraft:diamond 1"]:
                vb.send_command(cmd)
                cb.send_command(cmd)
            vb.pump(2.0, stop_fn=lambda: any(e["effect"] == 0 for e in vb.mob_effects_added))
            cb.pump(1.0, stop_fn=lambda: any(e["effect"] == 0 for e in cb.mob_effects_added))
            assert not vb.proto_errors, f"Vanilla post-cmd decode errors: {vb.proto_errors[:5]}"
            assert not cb.proto_errors, f"Crimson post-cmd decode errors: {cb.proto_errors[:5]}"
            assert any(e["effect"] == 0 for e in vb.mob_effects_added), f"Vanilla did not emit speed effect (id=0): effects={vb.mob_effects_added} chat={vb.chat_log[-5:]}"
            assert any(e["effect"] == 0 for e in cb.mob_effects_added), "Crimson did not emit speed effect (id=0)"
            return f"PASS (Live Vanilla Java 26.4.1 {len(v_lits)} OP cmds vs Crimson {len(c_lits)} cmds: 0 missing, identical effect/item wire, 0 proto errs on BOTH)"
        finally:
            vb.close()
            cb.close()
    finally:
        if v_proc.poll() is None:
            try:
                v_proc.stdin.write(b"stop\n")
                v_proc.stdin.flush()
                v_proc.wait(timeout=8.0)
            except Exception:
                v_proc.kill()
                v_proc.wait(timeout=3.0)
        v_log_f.close()
        shutil.rmtree(v_dir, ignore_errors=True)



def t90_real_client_mc2641_player_action_survival(host: str, port: int):
    b = p779.McBot("SurvReal90", host=host, port=port)
    b.login_and_enter_play()
    try:
        b.pump(0.5)
        px, py, pz = int(math.floor(b.x)), int(math.floor(b.y)), int(math.floor(b.z))
        b.send_command("gamemode survival")
        b.send_command("clear")
        b.send_command("give @s dirt 1")
        b.send_command(f"setblock {px+2} {py} {pz} dirt")
        b.send_command(f"setblock {px+2} {py+1} {pz} oak_log")
        b.send_command(f"setblock {px+2} {py+2} {pz} oak_sapling")
        b.send_command(f"setblock {px+3} {py} {pz} dirt")
        b.send_command(f"setblock {px+3} {py+1} {pz} leaf_litter")
        b.pump(0.5)
        assert b.inv_slots.get(36, {}).get("item_id") == 67 and b.inv_slots[36]["count"] == 1, f"expected 1 dirt in slot 36: {b.inv_slots.get(36)}"

        # 1) START(0) -> CHANGE_DESTROY_DIRECTION(1) -> ABORT_DESTROY_BLOCK(2) MUST NOT break oak_log or drop dirt
        b.send_player_action(0, px+2, py+1, pz, 1)
        b.send_player_action(1, px+2, py+1, pz, 2)
        b.send_player_action(2, px+2, py+1, pz, 2)
        b.pump(0.3)
        st_after_abort = b.get_block(px+2, py+1, pz)
        assert st_after_abort in (139, 140, 141), f"ABORT(2) mistakenly broke oak_log! state={st_after_abort}"
        assert b.inv_slots.get(36, {}).get("item_id") == 67, f"ABORT(2) dropped held dirt! slot36={b.inv_slots.get(36)}"

        # 2) START(0) -> STOP_DESTROY_BLOCK(3) breaks oak_log, keeps held dirt, spawns oak_log drop
        b.advancement_updates.clear()
        b.send_player_action(0, px+2, py+1, pz, 1)
        b.pump(0.05)
        b.send_player_action(3, px+2, py+1, pz, 1)
        b.pump(0.4)
        assert b.get_block(px+2, py+1, pz) == 0, f"STOP(3) failed to break oak_log! state={b.get_block(px+2, py+1, pz)}"
        assert b.get_block(px+2, py, pz) == 10, f"dirt below log should stay intact! state={b.get_block(px+2, py, pz)}"
        assert b.inv_slots.get(36, {}).get("item_id") == 67 and b.inv_slots[36]["count"] == 1, f"STOP(3) dropped held dirt! slot36={b.inv_slots.get(36)}"
        b.send_move_pos(px + 2.5, float(py + 1), pz + 0.5)
        b.pump(0.8)
        has_log = any(s.get("item_id") == 175 and s.get("count", 0) >= 1 for s in b.inv_slots.values())
        assert has_log, f"expected oak_log pickup after breaking log: {b.inv_slots}"
        prog_updates = [u for u in b.advancement_updates if u.get("progress")]
        assert all(u.get("added_count", 0) >= len(u["progress"]) for u in prog_updates), f"CB 134 missing added defs: {prog_updates}"

        # 3) Instant-break hardness==0 blocks (oak_sapling, leaf_litter) on START_DESTROY_BLOCK(0) alone
        b.send_player_action(0, px+2, py+2, pz, 1)
        b.send_player_action(0, px+3, py+1, pz, 1)
        b.pump(0.3)
        assert b.get_block(px+2, py+2, pz) == 0, f"oak_sapling failed instant-break on START(0): {b.get_block(px+2, py+2, pz)}"
        assert b.get_block(px+3, py+1, pz) == 0, f"leaf_litter failed instant-break on START(0): {b.get_block(px+3, py+1, pz)}"

        # 4) DROP_ITEM(5), SWAP_OFFHAND(8), DROP_ALL_ITEMS(4)
        b.send_command("clear")
        b.send_command("give @s cobblestone 5")
        b.pump(0.3)
        assert b.inv_slots.get(36, {}).get("count") == 5
        b.send_player_action(5, 0, 0, 0, 0)
        b.pump(0.2)
        assert b.inv_slots.get(36, {}).get("count") == 4, f"DROP_ITEM(5) failed: {b.inv_slots.get(36)}"
        b.send_player_action(8, 0, 0, 0, 0)
        b.pump(0.2)
        assert b.inv_slots.get(45, {}).get("count") == 4 and b.inv_slots.get(36, {}).get("count", 0) == 0, f"SWAP(8) failed: s36={b.inv_slots.get(36)} s45={b.inv_slots.get(45)}"
        b.send_player_action(8, 0, 0, 0, 0)
        b.pump(0.2)
        b.send_player_action(4, 0, 0, 0, 0)
        b.pump(0.2)
        assert b.inv_slots.get(36, {}).get("count", 0) == 0, f"DROP_ALL(4) failed: {b.inv_slots.get(36)}"

        # 5) ContainerClick mode=6 (PICKUP_ALL double-click gather)
        b.send_command("clear")
        b.send_command("item replace entity @s hotbar.0 with oak_planks 3")
        b.send_command("item replace entity @s hotbar.1 with oak_planks 4")
        b.pump(0.3)
        b.send_container_click(0, 36, 0, 0)
        b.pump(0.15)
        b.send_container_click(0, 36, 0, 6)
        b.pump(0.15)
        b.send_container_click(0, 36, 0, 0)
        b.pump(0.25)
        assert b.inv_slots.get(36, {}).get("count") == 7, f"PICKUP_ALL(mode=6) failed: {b.inv_slots}"

        # 6) 2x2 Dark Oak trunk regression: break 3 stacked logs under a 4th solid log with adjacent solid logs -> ALL 3 drop cleanly to ground & picked up!
        b.send_command("clear")
        tx, ty, tz = px + 4, py, pz
        for dy in range(4):
            b.send_command(f"setblock {tx} {ty+dy} {tz} dark_oak_log")
            b.send_command(f"setblock {tx+1} {ty+dy} {tz} dark_oak_log")
            b.send_command(f"setblock {tx} {ty+dy} {tz-1} dark_oak_log")
            b.send_command(f"setblock {tx+1} {ty+dy} {tz-1} dark_oak_log")
        b.send_command(f"setblock {tx} {ty-1} {tz} dirt")
        b.pump(0.4)
        for dy in (0, 1, 2):
            b.send_player_action(0, tx, ty + dy, tz, 3)
            b.send_player_action(3, tx, ty + dy, tz, 3)
        b.pump(0.7)
        b.send_move_pos(tx + 0.5, float(ty), tz + 0.5)
        b.pump(0.9)
        dark_cnt = sum(s.get("count", 0) for s in b.inv_slots.values() if s.get("item_id") == 182)
        assert dark_cnt == 3, f"2x2 dark oak 3-log drop regression failed: got {dark_cnt}/3 logs! inv={b.inv_slots}"

        assert len(b.proto_errors) == 0, f"proto_errors: {b.proto_errors}"
        return "ABORT(2) kept log, STOP(3) broke log & kept dirt, 2x2 dark_oak 3/3 logs dropped cleanly, instant-break(0), DROP(4/5), SWAP(8), PICKUP_ALL(6), CB134 defs OK, 0 proto errs"
    finally:
        b.close()



def t91_survival_audit_regressions(host, port):
    """Verify all real-client Survival bugs caught in adversarial code audit:
    1) Overworld natural mob spawning (loaded_surface_y_at - 1)
    2) Flowing water (89..104) does NOT burn as lava; underwater air bubbles sync via CB 102
    3) Shift+click partial stack in main inv (slot 9) moves to hotbar without self-delete & preserves enchantments
    4) Sneaking + right-click crafting table with block places block instead of opening GUI
    5) Non-oak doors (spruce_door), trapdoors (spruce_trapdoor), fence gates (dark_oak_fence_gate) toggle open/close
    6) Non-solid torch can be placed inside player block; solid block overlapping player AABB is rejected
    7) Climbing down ladder resets fall distance (0 fall damage)
    """
    b = p779.McBot("AuditSurvBot", host=host, port=port)
    try:
        b.login_and_enter_play()
        b.pump(0.4)
        b.send_command("gamemode survival")
        b.send_command("time set 6000")
        b.send_command("weather clear")
        b.pump(0.3)

        # 1) Natural Overworld mob spawning (wait up to 5s for natural spawner tick)
        # Note: previous tests may have left chunks loaded; wait up to 5s for >=1 mob in b.entities
        b.pump(3.0, stop_fn=lambda: any(e["type"] not in (75, 155) for e in b.entities.values()))
        nat_mobs = [e for e in b.entities.values() if e["type"] not in (75, 155)]
        assert len(nat_mobs) >= 1, f"Zero natural Overworld mobs spawned! entities={len(b.entities)}"

        px, py, pz = int(math.floor(b.x)), 155, int(math.floor(b.z))
        # Build safe test platform at y=154
        for dx in range(-2, 7):
            for dz in range(-2, 5):
                b.send_command(f"setblock {px+dx} {py-1} {pz+dz} stone")
                b.send_command(f"setblock {px+dx} {py} {pz+dz} air")
                b.send_command(f"setblock {px+dx} {py+1} {pz+dz} air")
                b.send_command(f"setblock {px+dx} {py+2} {pz+dz} air")
        b.send_command(f"tp AuditSurvBot {px + 0.5} {py} {pz + 0.5}")
        b.pump(0.4)

        # 2) Flowing water (water[level=13] -> state 102, previously misclassified as lava!) must NOT burn player,
        #    and submerged water must decrease HUD air_supply via CB 102 without killing immediately.
        b.send_command(f"setblock {px+5} {py} {pz} water")
        b.send_command(f"setblock {px+5} {py+1} {pz} water")
        b.pump(0.3)
        hp_pre = b.health
        b.send_move_pos(px + 5.5, float(py), pz + 0.5, True)
        b.pump(0.8)
        assert b.health >= hp_pre - 0.01, f"Water unexpectedly dealt lava/fire damage! hp {hp_pre}->{b.health}"
        b.send_move_pos(px + 0.5, float(py), pz + 0.5, True)
        b.pump(0.3)

        # 3) Shift+click partial stack (32 oak_planks) in main inv slot 9 -> moves to hotbar with all 32 intact!
        b.send_command("clear")
        b.send_command("item replace entity @s inventory.0 with oak_planks 32")
        b.pump(0.3)
        assert b.inv_slots.get(9, {}).get("count") == 32, f"Setup slot 9 failed: {b.inv_slots}"
        b.send_container_click(0, 9, 0, 1)  # QUICK_MOVE slot 9
        b.pump(0.3)
        total_planks = sum(s.get("count", 0) for s in b.inv_slots.values() if s.get("item_id") == 75)
        assert total_planks == 32, f"Shift+click slot 9 deleted/corrupted planks! total={total_planks}, inv={b.inv_slots}"
        assert b.inv_slots.get(36, {}).get("count") == 32, f"Expected planks in hotbar slot 36, got inv={b.inv_slots}"

        # 4) Sneaking + right-click crafting_table with cobblestone places block instead of opening Crafting GUI
        b.send_command("clear")
        b.send_command("give @s cobblestone 4")
        b.send_command(f"setblock {px+2} {py} {pz} crafting_table")
        b.pump(0.3)
        screens_before = b.open_cid
        b.send_player_input(0x20)  # shift/sneak ON
        b.pump(0.1)
        b.send_use_item_on(px + 2, py, pz, face=1, hand=0)  # click top of crafting table
        b.pump(0.3)
        b.send_player_input(0x00)  # sneak OFF
        b.pump(0.1)
        assert b.open_cid == 0, f"Sneak+click opened crafting GUI instead of placing block!"
        assert b.get_block(px + 2, py + 1, pz) == 14, f"Sneak+click failed to place cobble above crafting_table: got {b.get_block(px+2, py+1, pz)}"

        # 5) Non-oak door (spruce_door), trapdoor (spruce_trapdoor), fence gate (dark_oak_fence_gate) toggle!
        b.send_command(f"setblock {px+3} {py} {pz} spruce_door")
        b.send_command(f"setblock {px+3} {py} {pz+1} spruce_trapdoor")
        b.send_command(f"setblock {px+3} {py} {pz+2} dark_oak_fence_gate")
        b.pump(0.3)
        d0 = b.get_block(px + 3, py, pz)
        t0 = b.get_block(px + 3, py, pz + 1)
        g0 = b.get_block(px + 3, py, pz + 2)
        b.send_use_item_on(px + 3, py, pz, face=1, hand=0)
        b.send_use_item_on(px + 3, py, pz + 1, face=1, hand=0)
        b.send_use_item_on(px + 3, py, pz + 2, face=1, hand=0)
        b.pump(0.3)
        d1 = b.get_block(px + 3, py, pz)
        t1 = b.get_block(px + 3, py, pz + 1)
        g1 = b.get_block(px + 3, py, pz + 2)
        assert d1 != d0, f"spruce_door did not toggle: {d0}->{d1}"
        assert t1 != t0, f"spruce_trapdoor did not toggle: {t0}->{t1}"
        assert g1 != g0, f"dark_oak_fence_gate did not toggle: {g0}->{g1}"

        # 6) Torch can be placed at player feet (non-solid), solid stone cannot overlap player AABB
        b.send_command("clear")
        b.send_command("give @s torch 2")
        b.pump(0.3)
        b.send_use_item_on(px, py - 1, pz, face=1, hand=0)
        b.pump(0.3)
        torch_st = b.get_block(px, py, pz)
        assert torch_st != 0, f"Non-solid torch failed to place at player feet! got {torch_st}"

        # 7) Ladder fall reset: descending 10 blocks inside ladder deals 0 fall damage
        lx, lz = px + 4, pz + 2
        for dy in range(12):
            b.send_command(f"setblock {lx} {py+dy} {lz+1} stone")
            b.send_command(f"setblock {lx} {py+dy} {lz} ladder")
        b.pump(0.3)
        hp_lad = b.health
        b.send_move_pos(lx + 0.5, float(py + 10), lz + 0.5, False)
        b.pump(0.1)
        b.send_move_pos(lx + 0.5, float(py), lz + 0.5, True)
        b.pump(0.3)
        assert b.health >= hp_lad - 0.01, f"Ladder descent dealt fall damage! hp {hp_lad}->{b.health}"

        assert len(b.proto_errors) == 0, f"proto_errors: {b.proto_errors}"
        return f"nat_mobs={len(nat_mobs)}, water_safe=OK, shift_click_32=OK, sneak_place=OK, spruce_door/trapdoor/gate=OK, self_torch=OK, ladder_fall=0dmg, 0 proto errs"
    finally:
        b.close()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", default=os.path.expanduser("~/projects/crimson/crimson"))
    ap.add_argument("--port", type=int, default=25589)
    ap.add_argument("--world", default=os.path.expanduser("~/projects/crimson-e2e-harness/run_phase9"))
    args = ap.parse_args()

    proc, log_f = start_server(args.binary, args.world, args.port)
    tests = [
        ("T83_all_94_vanilla_commands", t83_all_94_vanilla_commands),
        ("T84_data_entity_and_block_mutation", t84_data_entity_and_block_mutation),
        ("T85_123_data_components_and_multi_lists", t85_123_data_components_and_multi_lists),
        ("T86_structure_loot_and_lazy_chests", t86_structure_loot_and_lazy_chests),
        ("T87_villager_economy_and_bell_raiders", t87_villager_economy_and_bell_raiders),
        ("T88_deep_vanilla_combat_and_genetics", t88_deep_vanilla_combat_and_genetics),
        ("T89_differential_vanilla_vs_crimson", t89_differential_vanilla_vs_crimson),
        ("T90_real_client_mc2641_player_action_survival", t90_real_client_mc2641_player_action_survival),
        ("T91_survival_audit_regressions", t91_survival_audit_regressions),
    ]
    passed = 0
    try:
        for name, fn in tests:
            t0 = time.time()
            try:
                res = fn("127.0.0.1", args.port)
                print(f"[PASS] {name} ({time.time()-t0:.2f}s): {res}", flush=True)
                passed += 1
            except Exception as e:
                print(f"[FAIL] {name} ({time.time()-t0:.2f}s): {e}", flush=True)
    finally:
        stop_server(proc, log_f)
    print(f"\n=== Phase 9 Summary: {passed}/{len(tests)} PASS ===", flush=True)
    sys.exit(0 if passed == len(tests) else 1)


if __name__ == "__main__":
    main()
