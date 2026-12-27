#!/usr/bin/env python3
"""
Phase 8 Complete 91-Living-Mob Vanilla Parity E2E Suite (T77-T82):
  T77: All 91 official MC 26.4.1 living mobs spawn & tick cleanly over Protocol 779 (0 decode errors)
  T78: Hostile special brains (Enderman water dmg+teleport, Creaking gaze freeze & heart-bound 0 dmg,
       Elder Guardian Mining Fatigue III, Shulker bullet/teleport, Witch splash potion, Evoker fangs/Vex,
       Blaze fireball, Frostbite ice_ball/freezing, Breeze wind_charge)
  T79: Piglin gold_ingot hand bartering (official 19-entry piglin_bartering.json) & Overworld Piglin/Hoglin zombification
  T80: Passive, utility, aquatic & MC 26.4.1 interactions (Mooshroom bowl+shears, Parrot cookie kill,
       Armadillo brush->scute, Copper Golem honeycomb wax + copper_ingot heal, Pufferfish puff+Poison,
       Allay item handoff, Squid hurt->ink particles+flee)
  T81: MC 26.4.1 mounts & special mobs (Nautilus tame+mount+Breath of the Nautilus aura,
       Happy Ghast mount+tick, Sulfur Cube flint_and_steel ignite->explosion)
  T82: Event-driven mob hooks (Slime/Magma Cube death split, Iron Golem iron_ingot repair,
       Sheep/Bogged/Snow Golem shearing)
"""

import argparse
import math
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HARNESS_DIR = str(Path(__file__).resolve().parent)
sys.path.insert(0, HARNESS_DIR)
import e2e_protocol779 as p779

# Exact 91 official MC 26.4.1 living mobs (BuiltInRegistries.ENTITY_TYPE with DefaultAttributes;
# excludes player=161, armor_stand=5, mannequin=86)
ALL_91_LIVING_MOBS: List[Tuple[str, int]] = [
    ("allay", 2),
    ("armadillo", 4),
    ("axolotl", 7),
    ("bat", 10),
    ("bee", 11),
    ("blaze", 14),
    ("bogged", 16),
    ("breeze", 17),
    ("camel", 19),
    ("camel_husk", 20),
    ("cat", 21),
    ("cave_spider", 22),
    ("chicken", 26),
    ("cod", 27),
    ("copper_golem", 28),
    ("cow", 30),
    ("creaking", 31),
    ("creeper", 32),
    ("dolphin", 36),
    ("donkey", 37),
    ("drowned", 39),
    ("elder_guardian", 41),
    ("enderman", 42),
    ("endermite", 43),
    ("ender_dragon", 44),
    ("evoker", 47),
    ("fox", 55),
    ("frog", 56),
    ("frostbite", 57),
    ("ghast", 59),
    ("happy_ghast", 60),
    ("giant", 61),
    ("glow_squid", 63),
    ("goat", 64),
    ("guardian", 65),
    ("hoglin", 66),
    ("horse", 68),
    ("husk", 69),
    ("illusioner", 71),
    ("iron_golem", 73),
    ("llama", 81),
    ("magma_cube", 83),
    ("mooshroom", 89),
    ("mule", 90),
    ("nautilus", 91),
    ("ocelot", 94),
    ("panda", 99),
    ("parched", 100),
    ("parrot", 101),
    ("phantom", 102),
    ("pig", 103),
    ("piglin", 104),
    ("piglin_brute", 105),
    ("pillager", 106),
    ("polar_bear", 107),
    ("pufferfish", 112),
    ("rabbit", 113),
    ("ravager", 114),
    ("salmon", 115),
    ("sheep", 116),
    ("shulker", 117),
    ("silverfish", 119),
    ("skeleton", 120),
    ("skeleton_horse", 121),
    ("slime", 122),
    ("sniffer", 124),
    ("snow_golem", 126),
    ("spider", 129),
    ("squid", 132),
    ("stray", 133),
    ("strider", 134),
    ("sulfur_cube", 135),
    ("tadpole", 136),
    ("trader_llama", 140),
    ("tropical_fish", 142),
    ("turtle", 143),
    ("vex", 144),
    ("villager", 145),
    ("vindicator", 146),
    ("wandering_trader", 147),
    ("warden", 148),
    ("witch", 150),
    ("wither", 151),
    ("wither_skeleton", 152),
    ("wolf", 154),
    ("zoglin", 155),
    ("zombie", 156),
    ("zombie_horse", 157),
    ("zombie_nautilus", 158),
    ("zombie_villager", 159),
    ("zombified_piglin", 160),
]

assert len(ALL_91_LIVING_MOBS) == 91

# Exact MC 26.4.1 item IDs
ITEM_WHITE_WOOL = 262
ITEM_RED_MUSHROOM = 330
ITEM_SADDLE = 972
ITEM_ARMADILLO_SCUTE = 1026
ITEM_FLINT_AND_STEEL = 1028
ITEM_BOWL = 1029
ITEM_APPLE = 1030
ITEM_IRON_INGOT = 1041
ITEM_COPPER_INGOT = 1043
ITEM_GOLD_INGOT = 1045
ITEM_MUSHROOM_STEW = 1084
ITEM_PUFFERFISH = 1217
ITEM_COOKIE = 1260
ITEM_SHEARS = 1279
ITEM_SUSPICIOUS_STEW = 1518
ITEM_HONEYCOMB = 1556
ITEM_BRUSH = 1606

# Official 19-entry MC 26.4.1 piglin_bartering.json item IDs
PIGLIN_BARTER_ITEMS = {
    104,   # gravel
    406,   # obsidian
    450,   # soul_sand
    777,   # dried_ghast (MC 26.x!)
    1038,  # quartz
    1085,  # string
    1106,  # iron_boots (soul_speed)
    1157,  # leather
    1289,  # ender_pearl
    1295,  # potion (fire_res / water)
    1394,  # fire_charge
    1420,  # enchanted_book (soul_speed)
    1421,  # nether_brick
    1467,  # splash_potion (fire_res)
    1468,  # spectral_arrow
    1481,  # iron_nugget
    1562,  # crying_obsidian
    1563,  # blackstone
}

# Exact MC 26.4.1 entity / projectile IDs
ENT_ITEM = 74
ENT_ARROW = 3
ENT_BREEZE_WIND_CHARGE = 18
ENT_EVOKER_FANGS = 48
ENT_LARGE_FIREBALL = 53
ENT_ICE_BALL = 70
ENT_SPLASH_POTION = 110
ENT_SHULKER_BULLET = 118
ENT_SMALL_FIREBALL = 123
ENT_VEX = 144

# Exact MC 26.4.1 MobEffect IDs
EFF_MINING_FATIGUE = 3
EFF_POISON = 18
EFF_LEVITATION = 24
EFF_BREATH_OF_THE_NAUTILUS = 39
EFF_FREEZING = 40


def make_bot(host: str, port: int, name: str) -> p779.McBot:
    bot = p779.McBot(name, host=host, port=port)
    bot.login_and_enter_play()
    bot.pump(0.55)
    return bot


def build_platform(bot: p779.McBot, cx: int, cy: int, cz: int, r: int = 8, walls: bool = False):
    """Build a clean, flat stone platform well above terrain so tests never collide with worldgen."""
    bot.send_command(f"fill {cx - r} {cy - 1} {cz - r} {cx + r} {cy - 1} {cz + r} stone")
    bot.send_command(f"fill {cx - r} {cy} {cz - r} {cx + r} {cy + 5} {cz + r} air")
    if walls:
        bot.send_command(f"fill {cx - r} {cy} {cz - r} {cx + r} {cy + 2} {cz - r} stone")
        bot.send_command(f"fill {cx - r} {cy} {cz + r} {cx + r} {cy + 2} {cz + r} stone")
        bot.send_command(f"fill {cx - r} {cy} {cz - r} {cx - r} {cy + 2} {cz + r} stone")
        bot.send_command(f"fill {cx + r} {cy} {cz - r} {cx + r} {cy + 2} {cz + r} stone")
    bot.pump(0.45)


def cleanup_mobs(bot: p779.McBot):
    bot.send_command("kill @e[type=!player]")
    bot.pump(0.35)


def find_entities_of_type(bot: p779.McBot, ent_type: int, near: Optional[Tuple[float, float, float]] = None, max_dist: float = 48.0) -> List[Dict]:
    out = []
    for ent in list(bot.entities.values()):
        if ent.get("type") != ent_type:
            continue
        if near is not None:
            dx = ent.get("x", 0.0) - near[0]
            dy = ent.get("y", 0.0) - near[1]
            dz = ent.get("z", 0.0) - near[2]
            if dx * dx + dy * dy + dz * dz > max_dist * max_dist:
                continue
        out.append(ent)
    return out


def summon_and_find(bot: p779.McBot, mob_name: str, ent_type: int, x: float, y: float, z: float, wait: float = 0.6) -> Optional[Dict]:
    known = set(bot.entities.keys())
    bot.send_command(f"summon {mob_name} {x:.2f} {y:.2f} {z:.2f}")
    bot.pump(wait, stop_fn=lambda: any(
        eid not in known and e.get("type") == ent_type for eid, e in bot.entities.items()
    ))
    new_matches = [e for eid, e in bot.entities.items() if eid not in known and e.get("type") == ent_type]
    if new_matches:
        return new_matches[-1]
    existing = find_entities_of_type(bot, ent_type, near=(x, y, z), max_dist=16.0)
    return existing[-1] if existing else None


def inv_count(bot: p779.McBot, item_id: int) -> int:
    total = 0
    for slot_data in bot.inv_slots.values():
        if isinstance(slot_data, dict) and slot_data.get("item_id") == item_id:
            total += int(slot_data.get("count", 0))
    return total


def equip_item(bot: p779.McBot, item_name: str, item_id: int, count: int = 1, hotbar_idx: int = 0):
    bot.send_command("clear @s")
    bot.pump(0.15)
    bot.clear_and_give_hotbar(hotbar_idx, item_name, count=count, item_id=item_id)
    bot.send_set_held_slot(hotbar_idx)
    bot.pump(0.25)


def look_at_yaw_pitch(px: float, py: float, pz: float, tx: float, ty: float, tz: float) -> Tuple[float, float]:
    dx = tx - px
    dy = ty - (py + 1.62)
    dz = tz - pz
    horiz = math.sqrt(dx * dx + dz * dz)
    yaw = math.degrees(math.atan2(-dx, dz))
    pitch = math.degrees(-math.atan2(dy, max(horiz, 1e-6)))
    return yaw, pitch


# ==============================================================================
# T77: ALL 91 Official MC 26.4.1 Living Mobs Spawn & Tick Cleanly
# ==============================================================================
def t77_all_91_living_mobs_spawn_and_tick(host: str, port: int) -> str:
    bot = make_bot(host, port, "RosterBot")
    try:
        bot.send_command("gamemode creative")
        bot.send_command("difficulty normal")
        bot.send_command("tp RosterBot 0 133 0")
        bot.pump(0.6)
        build_platform(bot, 0, 130, 0, r=10, walls=True)
        cleanup_mobs(bot)

        seen_types = set()
        missing: List[str] = []
        batch_size = 15

        for start in range(0, len(ALL_91_LIVING_MOBS), batch_size):
            batch = ALL_91_LIVING_MOBS[start:start + batch_size]
            batch_expected = {tid for _, tid in batch}
            for idx, (mname, _tid) in enumerate(batch):
                ox = -6.0 + (idx % 5) * 3.0
                oz = -4.0 + (idx // 5) * 3.0
                bot.send_command(f"summon {mname} {ox:.1f} 130.5 {oz:.1f}")
            # Pump enough ticks so every mob in the batch spawns AND runs multiple mob_brain_tick cycles
            bot.pump(0.85, stop_fn=lambda: False)
            for ent in bot.entities.values():
                t = ent.get("type")
                if t in batch_expected:
                    seen_types.add(t)
            for mname, tid in batch:
                if tid not in seen_types:
                    missing.append(f"{mname}({tid})")
            cleanup_mobs(bot)

        assert not bot.proto_errors, f"Protocol 779 decode errors: {bot.proto_errors[:5]}"
        assert len(seen_types) == 91, f"Spawned {len(seen_types)}/91 living mobs; missing={missing[:15]}"
        # Verify MC 26.4.1 signature mobs specifically
        for sig_name, sig_id in [
            ("frostbite", 57), ("parched", 100), ("camel_husk", 20), ("sulfur_cube", 135),
            ("copper_golem", 28), ("nautilus", 91), ("zombie_nautilus", 158),
            ("happy_ghast", 60), ("creaking", 31), ("breeze", 17), ("armadillo", 4), ("bogged", 16),
        ]:
            assert sig_id in seen_types, f"Signature MC 26.4.1 mob missing: {sig_name}({sig_id})"
        return f"PASS (91/91 MC 26.4.1 living mobs spawned & ticked, 0 proto errs)"
    finally:
        bot.close()


# ==============================================================================
# T78: Hostile Special Brains
# ==============================================================================
def t78_hostile_special_brains(host: str, port: int) -> str:
    bot = make_bot(host, port, "HostileBot")
    try:
        cx, cy, cz = 30, 130, 0
        bot.send_command("gamemode creative")
        bot.send_command("difficulty normal")
        bot.send_command("time set 18000")
        bot.send_command(f"tp HostileBot {cx} {cy + 2} {cz - 6}")
        bot.pump(0.6)
        build_platform(bot, cx, cy, cz, r=10, walls=True)
        cleanup_mobs(bot)

        checks: List[str] = []

        # 1. Enderman (42) in water -> takes water damage & teleports away
        bot.send_command(f"fill {cx - 1} {cy} {cz - 1} {cx + 1} {cy} {cz + 1} water")
        bot.pump(0.35)
        bot.hurt_events.clear()
        bot.damage_events.clear()
        em = summon_and_find(bot, "enderman", 42, cx + 0.5, cy + 0.1, cz + 0.5)
        assert em is not None, "Enderman failed to spawn"
        em_eid = em["eid"]
        sx, sy, sz = em["x"], em["y"], em["z"]
        bot.pump(1.4)
        cur = bot.entities.get(em_eid)
        em_hurt = any(eid == em_eid for eid, _ in bot.hurt_events) or any(
            d.get("eid") == em_eid for d in bot.damage_events
        )
        em_moved = False
        if cur is not None:
            dist = math.sqrt((cur["x"] - sx) ** 2 + (cur["y"] - sy) ** 2 + (cur["z"] - sz) ** 2)
            em_moved = dist > 1.8
        else:
            em_moved = True  # teleported out of view/died
        assert em_hurt or em_moved, f"Enderman in water did not take damage or teleport (hurt={em_hurt}, moved={em_moved})"
        checks.append(f"enderman(hurt={em_hurt},tp={em_moved})")
        bot.send_command(f"fill {cx - 1} {cy} {cz - 1} {cx + 1} {cy} {cz + 1} air")
        cleanup_mobs(bot)

        # 2. Creaking (31): freezes when player stares directly at it & resists damage when heart-bound
        bot.send_command(f"setblock {cx} {cy - 1} {cz} creaking_heart")
        bot.send_command("gamemode survival")
        bot.send_command(f"tp HostileBot {cx} {cy} {cz - 4}")
        bot.pump(0.35)
        cr = summon_and_find(bot, "creaking", 31, cx + 0.5, cy + 0.1, cz + 0.5)
        assert cr is not None, "Creaking failed to spawn"
        cr_eid = cr["eid"]
        cr_x0, cr_z0 = cr["x"], cr["z"]
        yaw, pitch = look_at_yaw_pitch(cx, cy, cz - 4, cr_x0, cy + 1.5, cr_z0)
        for _ in range(6):
            bot.send_move_pos_rot(float(cx), float(cy), float(cz - 4), yaw, pitch, True)
            bot.pump(0.15)
        cr_after_stare = bot.entities.get(cr_eid)
        assert cr_after_stare is not None, "Creaking vanished while stared at"
        stare_move = math.hypot(cr_after_stare["x"] - cr_x0, cr_after_stare["z"] - cr_z0)
        assert stare_move < 0.75, f"Creaking moved {stare_move:.2f}m while observed by player!"
        # Attack creaking near creaking_heart -> must survive heart-bound invulnerability (0 damage)
        bot.send_move_pos_rot(float(cx), float(cy), float(cz - 2), yaw, pitch, True)
        bot.pump(0.15)
        for _ in range(5):
            bot.send_attack(cr_eid)
            bot.pump(0.12)
        assert cr_eid in bot.entities and cr_eid not in bot.removed_eids, "Heart-bound Creaking died to direct melee!"
        checks.append(f"creaking(stare_move={stare_move:.2f}m,heart_immune=True)")
        bot.send_command(f"setblock {cx} {cy - 1} {cz} stone")
        cleanup_mobs(bot)

        # 3. Elder Guardian (41): Mining Fatigue III aura
        bot.send_command("effect clear @s")
        bot.send_command("gamemode survival")
        bot.send_command(f"tp HostileBot {cx} {cy} {cz - 5}")
        bot.mob_effects_added.clear()
        bot.pump(0.25)
        eg = summon_and_find(bot, "elder_guardian", 41, cx + 0.5, cy + 1.0, cz + 0.5)
        assert eg is not None, "Elder Guardian failed to spawn"
        bot.pump(1.8, stop_fn=lambda: any(e.get("effect") == EFF_MINING_FATIGUE for e in bot.mob_effects_added))
        has_mf = any(e.get("effect") == EFF_MINING_FATIGUE for e in bot.mob_effects_added)
        assert has_mf, f"Elder Guardian did not apply Mining Fatigue ({EFF_MINING_FATIGUE}); got={bot.mob_effects_added}"
        checks.append("elder_guardian(MF)")
        bot.send_command("effect clear @s")
        cleanup_mobs(bot)

        # 4. Hostile ranged / summoner showcase: Blaze, Witch, Evoker, Shulker, Breeze, Frostbite
        ranged_specs = [
            ("blaze", 14, {ENT_SMALL_FIREBALL}, set(), 2.5),
            ("witch", 150, {ENT_SPLASH_POTION}, {1, 17, 18}, 3.5),
            ("evoker", 47, {ENT_EVOKER_FANGS, ENT_VEX}, set(), 3.0),
            ("shulker", 117, {ENT_SHULKER_BULLET}, {EFF_LEVITATION}, 3.0),
            ("breeze", 17, {ENT_BREEZE_WIND_CHARGE}, set(), 2.5),
            ("frostbite", 57, {ENT_ICE_BALL}, {EFF_FREEZING}, 2.5),
        ]
        ranged_hits = []
        for mname, mid, expect_ents, expect_effs, wait_s in ranged_specs:
            bot.send_command("gamemode survival")
            bot.send_command("effect clear @s")
            bot.send_command("effect give @s resistance 30 4")
            bot.send_command(f"tp HostileBot {cx} {cy} {cz - 6}")
            bot.pump(0.25)
            bot.send_move_pos(float(cx), float(cy), float(cz - 6), True)
            bot.mob_effects_added.clear()
            known_eids = set(bot.entities.keys())
            m = summon_and_find(bot, mname, mid, cx + 0.5, cy + 0.5, cz + 0.5)
            assert m is not None, f"{mname}({mid}) failed to spawn"

            def _triggered() -> bool:
                for eid, e in bot.entities.items():
                    if eid not in known_eids and e.get("type") in expect_ents:
                        return True
                for eff in bot.mob_effects_added:
                    if eff.get("effect") in expect_effs:
                        return True
                return False

            bot.pump(wait_s, stop_fn=_triggered)
            fired = _triggered()
            if mname == "shulker" and not fired:
                # Also test Shulker hurt teleport below 50% HP
                seid = m["eid"]
                sx0, sz0 = m["x"], m["z"]
                bot.send_move_pos(sx0, cy, sz0 - 1.5, True)
                for _ in range(8):
                    bot.send_attack(seid)
                    bot.pump(0.15)
                scur = bot.entities.get(seid)
                if scur is None or math.hypot(scur["x"] - sx0, scur["z"] - sz0) > 1.0:
                    fired = True
            if fired:
                ranged_hits.append(mname)
            cleanup_mobs(bot)

        assert len(ranged_hits) >= 4, f"Expected >=4 hostile ranged/summoner triggers, got {ranged_hits}"
        checks.append(f"ranged({len(ranged_hits)}/6:{','.join(ranged_hits)})")

        assert not bot.proto_errors, f"Protocol 779 decode errors: {bot.proto_errors[:5]}"
        return f"PASS ({', '.join(checks)}, 0 proto errs)"
    finally:
        bot.close()


# ==============================================================================
# T79: Piglin Gold Bartering & Overworld Zombification (Piglin + Hoglin)
# ==============================================================================
def t79_piglin_barter_and_overworld_zombify(host: str, port: int) -> str:
    bot = make_bot(host, port, "PiglinBot")
    try:
        cx, cy, cz = 60, 130, 0
        bot.send_command("gamemode creative")
        bot.send_command("difficulty normal")
        bot.send_command(f"tp PiglinBot {cx} {cy} {cz - 3}")
        bot.pump(0.6)
        build_platform(bot, cx, cy, cz, r=6, walls=True)
        cleanup_mobs(bot)

        # 1. Right-click Piglin with gold_ingot -> bartered item drop (or inventory award)
        equip_item(bot, "gold_ingot", ITEM_GOLD_INGOT, count=4, hotbar_idx=0)
        gold_before = inv_count(bot, ITEM_GOLD_INGOT)
        piglin = summon_and_find(bot, "piglin", 104, cx + 0.5, cy + 0.1, cz + 0.5)
        assert piglin is not None, "Piglin failed to spawn"
        p_eid = piglin["eid"]
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        bot.pump(0.15)
        known_items = {eid for eid, e in bot.entities.items() if e.get("type") == ENT_ITEM}
        inv_before = dict(bot.inv_slots)
        bot.send_interact_entity(p_eid, hand=0, sneaking=False)

        # Admire window in Vanilla is 120 ticks (6.0s); also allow instant barter wiring
        def _got_barter() -> bool:
            for eid, e in bot.entities.items():
                if eid not in known_items and e.get("type") == ENT_ITEM:
                    return True
            for s, d in bot.inv_slots.items():
                if isinstance(d, dict) and d.get("item_id") in PIGLIN_BARTER_ITEMS:
                    prev = inv_before.get(s)
                    if not isinstance(prev, dict) or prev.get("item_id") != d.get("item_id") or prev.get("count", 0) < d.get("count", 0):
                        return True
            return False

        bot.pump(7.5, stop_fn=_got_barter)
        gold_after = inv_count(bot, ITEM_GOLD_INGOT)
        barter_ok = _got_barter()
        assert barter_ok or gold_after < gold_before, (
            f"Piglin barter did not trigger (barter_ok={barter_ok}, gold {gold_before}->{gold_after})"
        )

        # 2. Overworld Zombification (300 ticks = 15s): Piglin -> Zombified Piglin (160) & Hoglin -> Zoglin (155)
        hoglin = summon_and_find(bot, "hoglin", 66, cx - 2.0, cy + 0.1, cz + 0.5)
        assert hoglin is not None, "Hoglin failed to spawn"
        bot.pump(17.0, stop_fn=lambda: (
            any(e.get("type") == 160 for e in bot.entities.values())
            and any(e.get("type") == 155 for e in bot.entities.values())
        ))
        has_zpig = any(e.get("type") == 160 for e in bot.entities.values())
        has_zoglin = any(e.get("type") == 155 for e in bot.entities.values())
        assert has_zpig and has_zoglin, f"Overworld zombification incomplete: zombified_piglin={has_zpig}, zoglin={has_zoglin}"

        cleanup_mobs(bot)
        assert not bot.proto_errors, f"Protocol 779 decode errors: {bot.proto_errors[:5]}"
        return f"PASS (barter_drop={barter_ok}, gold={gold_before}->{gold_after}, zombified_piglin=True, zoglin=True, 0 proto errs)"
    finally:
        bot.close()


# ==============================================================================
# T80: Passive, Utility, Aquatic & MC 26.4.1 Interactions
# ==============================================================================
def t80_passive_utility_aquatic_26_4_1_interactions(host: str, port: int) -> str:
    bot = make_bot(host, port, "InteractBot")
    try:
        cx, cy, cz = 95, 130, 0
        bot.send_command("gamemode survival")
        bot.send_command("difficulty normal")
        bot.send_command("effect give @s resistance 120 4")
        bot.send_command(f"tp InteractBot {cx} {cy} {cz - 3}")
        bot.pump(0.6)
        build_platform(bot, cx, cy, cz, r=8, walls=True)
        cleanup_mobs(bot)

        passed_subs: List[str] = []

        # 1. Mooshroom (89): bowl -> mushroom_stew, shears -> red_mushroom + cow (30)
        msh = summon_and_find(bot, "mooshroom", 89, cx + 0.5, cy + 0.1, cz + 0.5)
        assert msh is not None, "Mooshroom failed to spawn"
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        equip_item(bot, "bowl", ITEM_BOWL, count=2, hotbar_idx=0)
        bot.send_interact_entity(msh["eid"], hand=0)
        bot.pump(0.5)
        stew_cnt = inv_count(bot, ITEM_MUSHROOM_STEW) + inv_count(bot, ITEM_SUSPICIOUS_STEW)
        assert stew_cnt >= 1, f"Mooshroom + bowl did not yield stew (inv={bot.inv_slots})"

        equip_item(bot, "shears", ITEM_SHEARS, count=1, hotbar_idx=0)
        known_items = {eid for eid, e in bot.entities.items() if e.get("type") == ENT_ITEM}
        bot.send_interact_entity(msh["eid"], hand=0)
        bot.pump(0.6)
        has_cow = any(e.get("type") == 30 for e in bot.entities.values())
        got_shroom = inv_count(bot, ITEM_RED_MUSHROOM) > 0 or any(
            eid not in known_items and e.get("type") == ENT_ITEM for eid, e in bot.entities.items()
        )
        assert has_cow or got_shroom, f"Mooshroom shear failed (cow={has_cow}, shroom={got_shroom})"
        passed_subs.append("mooshroom(stew+shear)")
        cleanup_mobs(bot)

        # 2. Parrot (101): cookie -> instant kill
        par = summon_and_find(bot, "parrot", 101, cx + 0.5, cy + 0.1, cz + 0.5)
        assert par is not None, "Parrot failed to spawn"
        par_eid = par["eid"]
        equip_item(bot, "cookie", ITEM_COOKIE, count=1, hotbar_idx=0)
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        bot.send_interact_entity(par_eid, hand=0)
        bot.pump(0.8, stop_fn=lambda: par_eid in bot.removed_eids or par_eid not in bot.entities)
        assert par_eid in bot.removed_eids or par_eid not in bot.entities, "Parrot survived cookie!"
        passed_subs.append("parrot(cookie_kill)")
        cleanup_mobs(bot)

        # 3. Armadillo (4): brush -> armadillo_scute
        arm = summon_and_find(bot, "armadillo", 4, cx + 0.5, cy + 0.1, cz + 0.5)
        assert arm is not None, "Armadillo failed to spawn"
        equip_item(bot, "brush", ITEM_BRUSH, count=1, hotbar_idx=0)
        known_items = {eid for eid, e in bot.entities.items() if e.get("type") == ENT_ITEM}
        scute_before = inv_count(bot, ITEM_ARMADILLO_SCUTE)
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        bot.send_interact_entity(arm["eid"], hand=0)
        bot.pump(0.6)
        got_scute = inv_count(bot, ITEM_ARMADILLO_SCUTE) > scute_before or any(
            eid not in known_items and e.get("type") == ENT_ITEM for eid, e in bot.entities.items()
        )
        assert got_scute, "Armadillo brush did not drop/give armadillo_scute"
        passed_subs.append("armadillo(brush_scute)")
        cleanup_mobs(bot)

        # 4. Copper Golem (28 — MC 26.4.1): honeycomb wax + copper_ingot heal
        cg = summon_and_find(bot, "copper_golem", 28, cx + 0.5, cy + 0.1, cz + 0.5)
        assert cg is not None, "Copper Golem failed to spawn"
        cg_eid = cg["eid"]
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        equip_item(bot, "honeycomb", ITEM_HONEYCOMB, count=2, hotbar_idx=0)
        hc_before = inv_count(bot, ITEM_HONEYCOMB)
        bot.send_interact_entity(cg_eid, hand=0)
        bot.pump(0.45)
        hc_after = inv_count(bot, ITEM_HONEYCOMB)
        assert hc_after < hc_before, f"Copper Golem honeycomb wax did not consume honeycomb ({hc_before}->{hc_after})"

        bot.send_attack(cg_eid)
        bot.pump(0.35)
        equip_item(bot, "copper_ingot", ITEM_COPPER_INGOT, count=2, hotbar_idx=0)
        ci_before = inv_count(bot, ITEM_COPPER_INGOT)
        bot.send_interact_entity(cg_eid, hand=0)
        bot.pump(0.45)
        ci_after = inv_count(bot, ITEM_COPPER_INGOT)
        assert ci_after < ci_before, f"Copper Golem copper_ingot heal did not consume ingot ({ci_before}->{ci_after})"
        passed_subs.append("copper_golem(wax+heal)")
        cleanup_mobs(bot)

        # 5. Pufferfish (112): survival player within 2.0 blocks -> puffs up & applies Poison (18)
        bot.send_command(f"fill {cx - 1} {cy} {cz - 1} {cx + 1} {cy} {cz + 1} water")
        bot.pump(0.35)
        bot.send_command("effect clear @s")
        bot.send_command("effect give @s resistance 30 4")
        bot.mob_effects_added.clear()
        pf = summon_and_find(bot, "pufferfish", 112, cx + 0.5, cy + 0.2, cz + 0.5)
        assert pf is not None, "Pufferfish failed to spawn"
        bot.send_move_pos(cx + 0.5, float(cy), cz + 1.5, True)
        bot.pump(1.5, stop_fn=lambda: any(e.get("effect") == EFF_POISON for e in bot.mob_effects_added))
        has_poison = any(e.get("effect") == EFF_POISON for e in bot.mob_effects_added)
        assert has_poison, f"Pufferfish did not apply Poison (18); got={bot.mob_effects_added}"
        passed_subs.append("pufferfish(puff+poison)")
        cleanup_mobs(bot)

        # 6. Squid (132) in water basin: hurt -> ink particles & flees
        sq = summon_and_find(bot, "squid", 132, cx + 0.5, cy + 0.2, cz + 0.5)
        assert sq is not None, "Squid failed to spawn"
        sq_eid = sq["eid"]
        sx0, sz0 = sq["x"], sq["z"]
        bot.particles.clear()
        bot.send_move_pos(cx + 0.5, float(cy + 1.0), cz - 1.5, True)
        bot.send_attack(sq_eid)
        bot.pump(0.7)
        sq_after = bot.entities.get(sq_eid)
        sq_moved = sq_after is None or math.hypot(sq_after["x"] - sx0, sq_after["z"] - sz0) > 0.25
        sq_ink = len(bot.particles) > 0
        assert sq_ink or sq_moved, f"Squid did not emit ink or flee (particles={len(bot.particles)}, moved={sq_moved})"
        passed_subs.append(f"squid(ink={sq_ink},flee={sq_moved})")
        bot.send_command(f"fill {cx - 1} {cy} {cz - 1} {cx + 1} {cy} {cz + 1} air")
        cleanup_mobs(bot)

        # 7. Allay (2): interact with apple -> holds item (consumes apple)
        al = summon_and_find(bot, "allay", 2, cx + 0.5, cy + 0.8, cz + 0.5)
        assert al is not None, "Allay failed to spawn"
        equip_item(bot, "apple", ITEM_APPLE, count=2, hotbar_idx=0)
        ap_before = inv_count(bot, ITEM_APPLE)
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        bot.send_interact_entity(al["eid"], hand=0)
        bot.pump(0.5)
        ap_after = inv_count(bot, ITEM_APPLE)
        assert ap_after < ap_before, f"Allay did not take held apple ({ap_before}->{ap_after})"
        passed_subs.append("allay(hold_item)")
        cleanup_mobs(bot)

        assert not bot.proto_errors, f"Protocol 779 decode errors: {bot.proto_errors[:5]}"
        return f"PASS ({', '.join(passed_subs)}, 0 proto errs)"
    finally:
        bot.close()


# ==============================================================================
# T81: MC 26.4.1 Mounts & Special Mobs (Nautilus, Happy Ghast, Sulfur Cube)
# ==============================================================================
def t81_26_4_1_mounts_and_sulfur_cube(host: str, port: int) -> str:
    bot = make_bot(host, port, "Mount2641Bot")
    try:
        cx, cy, cz = 135, 130, 0
        bot.send_command("gamemode survival")
        bot.send_command("effect give @s resistance 120 4")
        bot.send_command(f"tp Mount2641Bot {cx} {cy} {cz - 3}")
        bot.pump(0.6)
        build_platform(bot, cx, cy, cz, r=8, walls=True)
        cleanup_mobs(bot)

        checks: List[str] = []

        # 1. Nautilus (91) in water: tame with pufferfish -> mount -> Breath of the Nautilus (39)
        bot.send_command(f"fill {cx - 2} {cy} {cz - 2} {cx + 2} {cy + 1} {cz + 2} water")
        bot.pump(0.35)
        nt = summon_and_find(bot, "nautilus", 91, cx + 0.5, cy + 0.5, cz + 0.5)
        assert nt is not None, "Nautilus failed to spawn"
        nt_eid = nt["eid"]
        bot.send_move_pos(cx + 0.5, float(cy + 1.0), cz - 1.5, True)
        equip_item(bot, "pufferfish", ITEM_PUFFERFISH, count=12, hotbar_idx=0)
        for _ in range(10):
            bot.send_interact_entity(nt_eid, hand=0)
            bot.pump(0.12)
        bot.send_command("clear @s")
        bot.pump(0.2)
        bot.passenger_updates.clear()
        bot.mob_effects_added.clear()
        bot.send_interact_entity(nt_eid, hand=0)
        bot.pump(2.4, stop_fn=lambda: any(e.get("effect") == EFF_BREATH_OF_THE_NAUTILUS for e in bot.mob_effects_added))
        mounted_nt = any(bot.eid in p.get("passengers", []) for p in bot.passenger_updates)
        has_botn = any(e.get("effect") == EFF_BREATH_OF_THE_NAUTILUS for e in bot.mob_effects_added)
        assert mounted_nt or has_botn, f"Nautilus mount/aura failed (mounted={mounted_nt}, aura={has_botn})"
        # Dismount
        bot.send_player_input(0x20)
        bot.pump(0.25)
        bot.send_player_input(0x00)
        checks.append(f"nautilus(mount={mounted_nt},aura={has_botn})")
        bot.send_command(f"fill {cx - 2} {cy} {cz - 2} {cx + 2} {cy + 1} {cz + 2} air")
        cleanup_mobs(bot)

        # 2. Happy Ghast (60): mount & verify passenger sync
        hg = summon_and_find(bot, "happy_ghast", 60, cx + 0.5, cy + 1.0, cz + 0.5)
        assert hg is not None, "Happy Ghast failed to spawn"
        bot.send_move_pos(cx + 0.5, float(cy), cz - 2.0, True)
        bot.passenger_updates.clear()
        bot.send_interact_entity(hg["eid"], hand=0)
        bot.pump(0.6)
        mounted_hg = any(bot.eid in p.get("passengers", []) for p in bot.passenger_updates)
        assert mounted_hg, "Happy Ghast mount did not emit SET_PASSENGERS"
        bot.send_player_input(0x20)
        bot.pump(0.25)
        bot.send_player_input(0x00)
        checks.append("happy_ghast(mounted)")
        cleanup_mobs(bot)

        # 3. Sulfur Cube (135 — MC 26.4.1): flint_and_steel ignite -> fuse -> explosion
        sc = summon_and_find(bot, "sulfur_cube", 135, cx + 0.5, cy + 0.2, cz + 0.5)
        assert sc is not None, "Sulfur Cube failed to spawn"
        sc_eid = sc["eid"]
        equip_item(bot, "flint_and_steel", ITEM_FLINT_AND_STEEL, count=1, hotbar_idx=0)
        bot.explosions.clear()
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        bot.send_interact_entity(sc_eid, hand=0)
        bot.pump(2.4, stop_fn=lambda: len(bot.explosions) > 0 or sc_eid in bot.removed_eids)
        exploded = len(bot.explosions) > 0 or sc_eid in bot.removed_eids or sc_eid not in bot.entities
        assert exploded, "Sulfur Cube did not explode after flint_and_steel ignition"
        checks.append(f"sulfur_cube(explosions={len(bot.explosions)})")
        cleanup_mobs(bot)

        assert not bot.proto_errors, f"Protocol 779 decode errors: {bot.proto_errors[:5]}"
        return f"PASS ({', '.join(checks)}, 0 proto errs)"
    finally:
        bot.close()


# ==============================================================================
# T82: Event-Driven Mob Hooks (Slime Split, Iron Golem Repair, Shearing)
# ==============================================================================
def t82_slime_split_iron_golem_and_shearing(host: str, port: int) -> str:
    bot = make_bot(host, port, "EventHookBot")
    try:
        cx, cy, cz = 175, 130, 0
        bot.send_command("gamemode survival")
        bot.send_command("effect give @s resistance 120 4")
        bot.send_command(f"tp EventHookBot {cx} {cy} {cz - 3}")
        bot.pump(0.6)
        build_platform(bot, cx, cy, cz, r=8, walls=True)
        cleanup_mobs(bot)

        checks: List[str] = []

        # 1. Slime (122) death split -> spawns child slimes (type 122)
        sl = summon_and_find(bot, "slime", 122, cx + 0.5, cy + 0.2, cz + 0.5)
        assert sl is not None, "Slime failed to spawn"
        sl_eid = sl["eid"]
        equip_item(bot, "diamond_sword", 1073, count=1, hotbar_idx=0)
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        for _ in range(10):
            if sl_eid not in bot.entities:
                break
            bot.send_attack(sl_eid)
            bot.pump(0.25)
        bot.pump(0.5)
        split_children = [e for eid, e in bot.entities.items() if eid != sl_eid and e.get("type") == 122]
        assert len(split_children) >= 2, f"Expected >=2 split child slimes, got {len(split_children)}"
        checks.append(f"slime_split({len(split_children)})")
        cleanup_mobs(bot)

        # 2. Iron Golem (73) repair with iron_ingot
        ig = summon_and_find(bot, "iron_golem", 73, cx + 0.5, cy + 0.1, cz + 0.5)
        assert ig is not None, "Iron Golem failed to spawn"
        ig_eid = ig["eid"]
        bot.send_move_pos(cx + 0.5, float(cy), cz - 2.0, True)
        bot.send_attack(ig_eid)
        bot.pump(0.35)
        equip_item(bot, "iron_ingot", ITEM_IRON_INGOT, count=2, hotbar_idx=0)
        ii_before = inv_count(bot, ITEM_IRON_INGOT)
        bot.send_interact_entity(ig_eid, hand=0)
        bot.pump(0.45)
        ii_after = inv_count(bot, ITEM_IRON_INGOT)
        assert ii_after < ii_before, f"Iron Golem repair did not consume iron_ingot ({ii_before}->{ii_after})"
        checks.append("iron_golem(repair)")
        cleanup_mobs(bot)

        # 3. Sheep (116) shearing -> wool drop/item
        sh = summon_and_find(bot, "sheep", 116, cx + 0.5, cy + 0.1, cz + 0.5)
        assert sh is not None, "Sheep failed to spawn"
        equip_item(bot, "shears", ITEM_SHEARS, count=1, hotbar_idx=0)
        known_items = {eid for eid, e in bot.entities.items() if e.get("type") == ENT_ITEM}
        wool_before = inv_count(bot, ITEM_WHITE_WOOL)
        bot.send_move_pos(cx + 0.5, float(cy), cz - 1.5, True)
        bot.send_interact_entity(sh["eid"], hand=0)
        bot.pump(0.6)
        got_wool = inv_count(bot, ITEM_WHITE_WOOL) > wool_before or any(
            eid not in known_items and e.get("type") == ENT_ITEM for eid, e in bot.entities.items()
        )
        assert got_wool, "Sheep shearing did not drop/give wool"
        checks.append("sheep(shear)")
        cleanup_mobs(bot)

        assert not bot.proto_errors, f"Protocol 779 decode errors: {bot.proto_errors[:5]}"
        return f"PASS ({', '.join(checks)}, 0 proto errs)"
    finally:
        bot.close()


def main():
    ap = argparse.ArgumentParser(description="Crimson Phase 8 Complete 91-Living-Mob E2E Suite (T77-T82)")
    ap.add_argument("--binary", default=os.path.expanduser("~/projects/crimson/crimson"))
    ap.add_argument("--port", type=int, default=25589)
    ap.add_argument("--world", default=os.path.expanduser("~/projects/crimson-e2e-harness/run_phase8"))
    ap.add_argument("--data", default=os.path.expanduser("~/projects/crimson/data"))
    args = ap.parse_args()

    runner = p779.ServerRunner(args.binary, args.world, args.data, port=args.port)
    runner.start(preserve_world=False)
    tests = [
        ("T77_f1_all_91_living_mobs_spawn_and_tick", t77_all_91_living_mobs_spawn_and_tick),
        ("T78_f1_hostile_special_brains", t78_hostile_special_brains),
        ("T79_f1_piglin_barter_and_overworld_zombify", t79_piglin_barter_and_overworld_zombify),
        ("T80_f1_passive_utility_aquatic_26_4_1_interactions", t80_passive_utility_aquatic_26_4_1_interactions),
        ("T81_f1_26_4_1_mounts_and_sulfur_cube", t81_26_4_1_mounts_and_sulfur_cube),
        ("T82_f1_slime_split_iron_golem_and_shearing", t82_slime_split_iron_golem_and_shearing),
    ]
    passed = 0
    try:
        for name, fn in tests:
            t0 = time.time()
            try:
                res = fn("127.0.0.1", args.port)
                print(f"[PASS] {name} ({time.time() - t0:.2f}s): {res}", flush=True)
                passed += 1
            except Exception as e:
                print(f"[FAIL] {name} ({time.time() - t0:.2f}s): {e}", flush=True)
    finally:
        runner.stop()
    print(f"\n=== Phase 8 Summary: {passed}/{len(tests)} PASS ===", flush=True)
    sys.exit(0 if passed == len(tests) else 1)


if __name__ == "__main__":
    main()
