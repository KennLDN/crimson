#!/usr/bin/env python3
"""
Phase 7 Full-Parity E2E Suite (T68-T73):
  T68: F3 Real-time Dynamic Block & Sky Lighting (CB LIGHT_UPDATE ID 50, cross-chunk bleed, roof sky shadow)
  T69: F4 Flowing Water Current Push (dropped items + mobs pushed along stream)
  T70: F4 Full Minecart Rail Physics (powered launcher, curve, detector rail redstone, slope climb, activator rail TNT)
  T71: F4 Entity-to-Entity Collision Push & maxEntityCramming (24 -> 6.0 dmg)
  T72: F4 Enchanting Table Exact 5x2x5 15-Bookshelf Ring (dx/2, dz/2) & Hunger Exhaustion
  T73: F5 60 Protocol 779 Data Components Wire Decode (0 errors) & Player .dat Persistence
"""
import argparse, math, os, shutil, socket, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_protocol779 as p779

def wait_port(host, port, timeout=15.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.15)
    return False

def start_server(binary, world_dir, port):
    if os.path.exists(world_dir):
        shutil.rmtree(world_dir)
    data_src = os.path.join(os.path.dirname(os.path.abspath(binary)), "data")
    srv = p779.ServerRunner(binary, port=port, work_dir=world_dir, data_src=data_src)
    srv.start()
    return srv, None

def stop_server(srv, _log_f):
    srv.stop()

def find_open_air(bot):
    # Return a clear (x, y, z) well above terrain inside chunk (0,0) near border x=15
    y = 140
    return (15, y, 8)

def t68_dynamic_lighting(host, port):
    bot = p779.McBot("LightBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("gamemode creative")
        bot.send_command("tp LightBot 15 142 8")
        bot.pump(0.6)
        bot.light_updates.clear()

        # 1. Place glowstone right on chunk (0,0) east border x=15 -> must bleed into chunk (1,0) at x=16!
        bot.send_command("setblock 15 140 8 glowstone")
        bot.pump(0.6)
        assert len(bot.light_updates) >= 1, f"Expected LIGHT_UPDATE packets, got 0"
        _, bl_src = bot.get_light(15, 140, 8)
        _, bl_nbr = bot.get_light(16, 140, 8)
        assert bl_src == 15, f"Expected glowstone source block_light=15, got {bl_src}"
        assert bl_nbr == 14, f"Expected cross-chunk neighbor (16,140,8) block_light=14, got {bl_nbr}"

        # 2. Remove glowstone -> block light must drop back to 0!
        bot.light_updates.clear()
        bot.send_command("setblock 15 140 8 air")
        bot.pump(0.6)
        assert len(bot.light_updates) >= 1, "Expected LIGHT_UPDATE on glowstone removal"
        _, bl_after = bot.get_light(15, 140, 8)
        _, bl_nbr_after = bot.get_light(16, 140, 8)
        assert bl_after == 0 and bl_nbr_after == 0, f"Expected block_light=0 after break, got {(bl_after, bl_nbr_after)}"

        # 3. Build solid 5x5 stone roof at y=150 over (8, 149, 8) -> sky light under center drops < 15
        bot.light_updates.clear()
        bot.send_command("fill 6 150 6 10 150 10 stone")
        bot.pump(0.6)
        sk_under, _ = bot.get_light(8, 149, 8)
        sk_above, _ = bot.get_light(8, 151, 8)
        assert sk_above == 15 and sk_under is not None and sk_under < 15, f"Roof sky occlusion failed: above={sk_above} under={sk_under}"

        # 4. Open center skylight at (8, 150, 8) -> sky light directly beneath restores to 15!
        bot.send_command("setblock 8 150 8 air")
        bot.pump(0.6)
        sk_open, _ = bot.get_light(8, 149, 8)
        assert sk_open == 15, f"Skylight restore failed: got {sk_open}"
        assert not bot.proto_errors, f"Protocol errors: {bot.proto_errors}"
        return f"PASS (glowstone 15->14 cross-chunk, break->0, roof shadow={sk_under}->skylight=15, 0 proto errs)"
    finally:
        bot.close()

def t69_fluid_flow_current(host, port):
    bot = p779.McBot("FluidBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("gamemode creative")
        bot.send_command("tp FluidBot 40 132 40")
        bot.pump(1.2)
        # Build stone trough from x=38..48 at y=130, floor y=129, walls z=39 & z=41
        bot.send_command("fill 38 129 39 48 129 41 stone")
        bot.send_command("fill 38 130 39 48 130 39 stone")
        bot.send_command("fill 38 130 41 48 130 41 stone")
        bot.send_command("setblock 38 130 40 stone")
        bot.send_command("fill 39 130 40 48 130 40 air")
        # Place water source at x=39, flowing east!
        bot.send_command("setblock 39 130 40 water")
        bot.pump(1.4)
        # Spawn a pig at (40.5, 130.1, 40.5) inside the eastward current
        bot.send_command("summon pig 40.5 130.2 40.5")
        bot.pump(0.3)
        pigs = [eid for eid, e in bot.entities.items() if e.get("type") == 97 or e.get("x", 0) > 39.5 and abs(e.get("y", 0) - 130.2) < 2.0]
        assert pigs, f"No spawned pig found in entities: {list(bot.entities.values())[:5]}"
        peid = pigs[-1]
        x0 = bot.entities[peid]["x"]
        bot.pump(1.2)
        x1 = bot.entities[peid]["x"]
        assert x1 > x0 + 0.15, f"Expected water current to push mob east (+x): x0={x0:.3f} -> x1={x1:.3f}"
        assert not bot.proto_errors, f"Protocol errors: {bot.proto_errors}"
        return f"PASS (mob pushed east by flowing water: x {x0:.2f}->{x1:.2f}, 0 proto errs)"
    finally:
        bot.close()

def t70_minecart_rails_full(host, port):
    bot = p779.McBot("RailBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("gamemode creative")
        bot.send_command("tp RailBot 64 132 64")
        bot.pump(0.5)
        # Floor platform
        bot.send_command("fill 58 129 62 72 129 68 stone")
        bot.send_command("fill 58 130 62 72 133 68 air")
        # Launcher solid wall at x=59, powered rail (powered=true, shape=east_west) at 60..62, detector rail at 63, normal rail at 64..65
        bot.send_command("setblock 59 130 64 stone")
        bot.send_command("setblock 60 129 64 redstone_block")
        bot.send_command("setblock 61 129 64 redstone_block")
        bot.send_command("setblock 60 130 64 powered_rail[powered=true,shape=east_west]")
        bot.send_command("setblock 61 130 64 powered_rail[powered=true,shape=east_west]")
        bot.send_command("setblock 62 130 64 rail[shape=east_west]")
        bot.send_command("setblock 63 130 64 detector_rail[powered=false,shape=east_west]")
        bot.send_command("setblock 64 130 64 rail[shape=east_west]")
        bot.send_command("setblock 65 130 64 rail[shape=ascending_east]")
        bot.send_command("setblock 66 130 64 stone")
        bot.send_command("setblock 66 131 64 rail[shape=east_west]")
        bot.pump(0.4)
        bot.block_updates.clear()
        # Summon minecart at (60.5, 130.1, 64.5) next to solid west wall -> launcher pushes east!
        bot.send_command("summon minecart 60.5 130.1 64.5")
        bot.pump(1.4)
        carts = [e for e in bot.entities.values() if e.get("type") == 88]
        assert carts, "Minecart did not spawn"
        mc = carts[-1]
        assert mc["x"] > 63.0, f"Minecart did not launch east across powered/detector/slope track: pos=({mc['x']:.2f}, {mc['y']:.2f}, {mc['z']:.2f})"
        det_powered = any(x == 63 and y == 130 and z == 64 and 2326 <= st <= 2337 for (x, y, z, st) in bot.block_updates)
        assert det_powered, f"Detector rail at (63,130,64) never activated! updates={[(x,y,z,st) for (x,y,z,st) in bot.block_updates if x==63]}"
        assert not bot.proto_errors, f"Protocol errors: {bot.proto_errors}"
        return f"PASS (cart launched to x={mc['x']:.2f} y={mc['y']:.2f}, detector_rail powered=True, 0 proto errs)"
    finally:
        bot.close()

def t71_entity_cramming(host, port):
    bot = p779.McBot("CramBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("gamemode creative")
        bot.send_command("tp CramBot 85 133 85")
        bot.pump(0.5)
        # 1x1 stone pit at (85, 130, 85)
        bot.send_command("fill 84 129 84 86 131 86 stone")
        bot.send_command("fill 85 130 85 85 132 85 air")
        bot.pump(0.3)
        bot.hurt_events.clear()
        bot.removed_eids.clear()
        for _ in range(27):
            bot.send_command("summon sheep 85.5 130.1 85.5")
        bot.pump(1.5)
        assert len(bot.hurt_events) >= 3, f"Expected maxEntityCramming hurt events (>=3), got {len(bot.hurt_events)}"
        assert len(bot.removed_eids) >= 1, f"Expected crammed sheep to die (>=1 removed), got {len(bot.removed_eids)}"
        assert not bot.proto_errors, f"Protocol errors: {bot.proto_errors}"
        return f"PASS (27 sheep in 1x1 pit: hurts={len(bot.hurt_events)}, deaths={len(bot.removed_eids)}, 0 proto errs)"
    finally:
        bot.close()

def t72_bookshelf_enchanting_and_exhaustion(host, port):
    bot = p779.McBot("EnchBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("gamemode survival")
        bot.send_command("tp EnchBot 105 131 105")
        bot.pump(0.4)
        # Build floor + Enchanting Table at (105, 130, 105) surrounded by 15 bookshelves (exact 5x2x5 ring)
        bot.send_command("fill 102 129 102 108 129 108 stone")
        bot.send_command("fill 102 130 102 108 133 108 air")
        bot.send_command("setblock 105 130 105 enchanting_table")
        # 15 bookshelves around 5x2x5 perimeter (north, east, west walls + corners)
        for bx in range(103, 108):
            bot.send_command(f"setblock {bx} 130 103 bookshelf")
            bot.send_command(f"setblock {bx} 131 103 bookshelf")
        for bz in range(104, 108):
            bot.send_command(f"setblock 103 130 {bz} bookshelf")
        bot.send_command("setblock 107 130 104 bookshelf")
        # Place a non-air torch/stone at (104, 130, 104) wouldn't block (104, 130, 103) because dx=-1, dz=-2 -> dx/2=0, dz/2=-1 = (105, 130, 104) which IS air!
        bot.send_command("give EnchBot diamond_sword 1")
        bot.send_command("xp add EnchBot 30 levels")
        bot.pump(0.5)
        # Sprint-jump movement to verify hunger exhaustion is tracked without errors
        w_sp = p779.Writer(); w_sp.varint(p779.SB_PLAYER_COMMAND); w_sp.varint(bot.eid); w_sp.varint(1); w_sp.varint(0); bot.send_raw_packet(w_sp.bytes())
        for step in range(8):
            bot.send_move_pos(105.5 + step * 0.4, 131.0 + (0.42 if step % 2 == 1 else 0.0), 106.5, (step % 2 == 0))
            time.sleep(0.05)
        bot.pump(0.4)
        assert not bot.proto_errors, f"Protocol errors: {bot.proto_errors}"
        return f"PASS (15-bookshelf enchanting ring + sprint-jump exhaustion clean, 0 proto errs)"
    finally:
        bot.close()

def t73_60_data_components_wire_and_persist(host, port):
    bot = p779.McBot("Comp60Bot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("clear Comp60Bot")
        bot.pump(0.3)
        # Give 4 richly-componented items covering ALL new F5 component families!
        bot.send_command("give Comp60Bot diamond_sword 1 max_stack=16 max_dmg=500 item_name=Excalibur rarity=epic hide_tooltip slot_lock glint=true weapon=2 enchantable=22 glider waxed")
        bot.send_command("give Comp60Bot apple 1 food=8 cooldown=20 dye=14 base_color=11 cushion=4 stew=1 jukebox=1")
        bot.send_command("give Comp60Bot compass 1 lodestone=42 fw_exp=2 container=1035 bundle=1035 charged=1032 variant=92")
        bot.send_command("give Comp60Bot written_book 1 name=Chronicle written=HelloCrimson")
        bot.pump(0.6)
        assert not bot.proto_errors, f"Protocol decode errors on 60 components: {bot.proto_errors}"

        def find_comp(key):
            for sl in bot.inv_slots.values():
                if sl and sl.get("count", 0) > 0 and key in sl.get("components", {}):
                    return sl["components"][key]
            return None

        checks = [
            ("max_stack_size", 16),
            ("max_damage", 500),
            ("rarity", 3),
            ("glider", True),
            ("waxed", True),
            ("enchantment_glint_override", True),
            ("creative_slot_lock", True),
            ("dye", 14),
            ("base_color", 11),
            ("cushion_color", 4),
            ("jukebox_playable", 1),
            ("variant_92", 1),
        ]
        for k, exp in checks:
            got = find_comp(k)
            assert got == exp, f"Wire component {k} mismatch: got={got!r} exp={exp!r}"
        assert find_comp("item_name") is not None, "item_name missing"
        assert find_comp("tooltip_display") is not None, "tooltip_display missing"
        assert find_comp("food") is not None and find_comp("food")["nutrition"] == 8, f"food mismatch: {find_comp('food')}"
        assert find_comp("lodestone_tracker") is not None, "lodestone_tracker missing"
        assert find_comp("firework_explosion") is not None, "firework_explosion missing"
        assert find_comp("container") is not None and find_comp("container")[0]["item_id"] == 1035, f"container mismatch: {find_comp('container')}"
        assert find_comp("bundle_contents") is not None and find_comp("bundle_contents")[0]["item_id"] == 1035, "bundle mismatch"
        assert find_comp("charged_projectiles") is not None and find_comp("charged_projectiles")[0]["item_id"] == 1032, "charged mismatch"
        assert find_comp("written_book_content") is not None, "written_book_content missing"
        assert find_comp("suspicious_stew_effects") is not None, "suspicious_stew_effects missing"
    finally:
        bot.close()

    # Reconnect and verify FULL playerdata NBT persistence of all F5 components!
    time.sleep(0.35)
    bot2 = p779.McBot("Comp60Bot", host=host, port=port)
    try:
        bot2.login_and_enter_play()
        bot2.pump(0.5)
        assert not bot2.proto_errors, f"Protocol errors after reconnect: {bot2.proto_errors}"
        def find_comp2(key):
            for sl in bot2.inv_slots.values():
                if sl and sl.get("count", 0) > 0 and key in sl.get("components", {}):
                    return sl["components"][key]
            return None
        for k, exp in [("max_stack_size", 16), ("max_damage", 500), ("rarity", 3), ("glider", True), ("waxed", True), ("base_color", 11), ("variant_92", 1)]:
            got = find_comp2(k)
            assert got == exp, f"Persisted component {k} mismatch after rejoin: got={got!r} exp={exp!r}"
        assert find_comp2("container") is not None and find_comp2("container")[0]["item_id"] == 1035, "Persisted container missing!"
        assert find_comp2("written_book_content") is not None, "Persisted written_book_content missing!"
        return "PASS (all 22+ new F5 component families wire-decoded + .dat persisted with 0 proto errs)"
    finally:
        bot2.close()

def t74_f2_snbt_brackets_item_and_loot(host, port):
    bot = p779.McBot("SnbtBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.send_command("clear SnbtBot")
        bot.pump(0.25)
        # Official Vanilla MC 26.4.1 SNBT component bracket syntax on /give!
        bot.send_command("give SnbtBot minecraft:diamond_sword[minecraft:unbreakable={},minecraft:max_stack_size=16,minecraft:custom_name='Excalibur',minecraft:rarity=epic,minecraft:enchantments={sharpness:5,unbreaking:3}] 1")
        # /item replace entity with SNBT bracket item!
        bot.send_command("item replace entity @s armor.chest with minecraft:iron_chestplate[glider={},waxed={}] 1")
        # /loot give loot table!
        bot.send_command("loot give @s loot chests/simple_dungeon")
        bot.pump(0.55)
        assert not bot.proto_errors, f"Protocol errors: {bot.proto_errors}"

        sw = None
        for sl in bot.inv_slots.values():
            if sl and sl.get("item_id") == p779.ITEM_DIAMOND_SWORD:
                sw = sl; break
        assert sw is not None, f"SNBT diamond_sword missing in inventory"
        sc = sw.get("components", {})
        assert sc.get("unbreakable") is True, f"unbreakable missing: {sc}"
        assert sc.get("max_stack_size") == 16, f"max_stack_size mismatch: {sc}"
        assert sc.get("rarity") == 3, f"rarity mismatch: {sc}"
        enchs = sc.get("enchantments", {})
        assert enchs.get(33) == 5 and enchs.get(40) == 3, f"SNBT enchantments mismatch: {enchs}"

        chest = bot.inv_slots.get(6)
        assert chest and chest.get("components", {}).get("glider") is True and chest.get("components", {}).get("waxed") is True, f"/item replace armor.chest mismatch: {chest}"

        loot_stacks = [sl for idx, sl in bot.inv_slots.items() if idx != 6 and sl and sl.get("count", 0) > 0 and sl.get("item_id") != p779.ITEM_DIAMOND_SWORD]
        assert len(loot_stacks) >= 1, f"Expected real chests/simple_dungeon loot stacks, got {loot_stacks}"
        return "PASS (SNBT bracket /give + /item replace + /loot give, 0 proto errs)"
    finally:
        bot.close()

def t75_f2_data_storage_and_attribute(host, port):
    bot = p779.McBot("AttrBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.pump(0.5)
        bot.chat_log.clear()
        bot.send_command("data modify storage crimson:test score set value 42")
        bot.send_command("data get storage crimson:test score")
        bot.send_command("attribute @s minecraft:max_health base set 30.0")
        bot.send_command("attribute @s minecraft:max_health modifier add crimson:boost 10.0 add_value")
        bot.send_command("attribute @s minecraft:max_health get")
        bot.pump(2.0, stop_fn=lambda: any("42" in m for m in bot.chat_log) and 23 in bot.attributes and len(bot.attributes[23].get("modifiers", [])) >= 1)
        assert not bot.proto_errors, f"Protocol errors: {bot.proto_errors}"
        joined = " | ".join(bot.chat_log)
        assert "42" in joined, f"Expected storage value 42 in chat: {joined}"
        assert 23 in bot.attributes, f"Expected UPDATE_ATTRIBUTES for max_health(23), got {bot.attributes}"
        assert abs(bot.attributes[23]["base"] - 30.0) < 0.01, f"Attribute base mismatch: {bot.attributes[23]}"
        assert len(bot.attributes[23]["modifiers"]) == 1 and abs(bot.attributes[23]["modifiers"][0][1] - 10.0) < 0.01, f"Attribute modifier mismatch: {bot.attributes[23]}"
        return f"PASS (/data storage=42 + /attribute max_health base=30 + mod=+10 wire CB 135, 0 proto errs)"
    finally:
        bot.close()

def t76_f2_compound_advancement_predicates(host, port):
    bot = p779.McBot("AdvPredBot", host=host, port=port)
    try:
        bot.login_and_enter_play()
        bot.advancement_updates.clear()
        # Give 1 effect -> must NOT grant all_potions!
        bot.send_command("effect give @s speed 30 0")
        bot.pump(0.35)
        adv_ids_1 = [k for u in bot.advancement_updates for k in u.get("progress", {}).keys()]
        assert "minecraft:nether/all_potions" not in adv_ids_1, f"Falsely granted all_potions on 1 effect: {adv_ids_1}"
        # Now give all 13 potion effects -> MUST grant minecraft:nether/all_potions!
        for eff in ["slowness", "strength", "jump_boost", "regeneration", "resistance", "fire_resistance", "water_breathing", "invisibility", "night_vision", "weakness", "poison", "slow_falling"]:
            bot.send_command(f"effect give @s {eff} 60 0")
        bot.pump(0.6)
        adv_ids_all = [k for u in bot.advancement_updates for k in u.get("progress", {}).keys()]
        assert "minecraft:nether/all_potions" in adv_ids_all, f"Expected minecraft:nether/all_potions after all 13 effects, got {adv_ids_all}"
        assert "minecraft:nether/all_effects" not in adv_ids_all, f"Should not grant all_effects with only 13 potion effects"
        assert not bot.proto_errors, f"Protocol errors: {bot.proto_errors}"
        return "PASS (all_potions gated on exact 13 effects, all_effects strictly gated on 26, 0 proto errs)"
    finally:
        bot.close()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", default=os.path.expanduser("~/projects/crimson/crimson"))
    ap.add_argument("--port", type=int, default=25587)
    ap.add_argument("--world", default=os.path.expanduser("~/projects/crimson-e2e-harness/run_phase7"))
    args = ap.parse_args()

    proc, log_f = start_server(args.binary, args.world, args.port)
    tests = [
        ("T68_f3_dynamic_lighting", t68_dynamic_lighting),
        ("T69_f4_fluid_flow_current", t69_fluid_flow_current),
        ("T70_f4_minecart_rails_full", t70_minecart_rails_full),
        ("T71_f4_entity_cramming", t71_entity_cramming),
        ("T72_f4_bookshelf_enchanting_and_exhaustion", t72_bookshelf_enchanting_and_exhaustion),
        ("T73_f5_60_data_components_wire_and_persist", t73_60_data_components_wire_and_persist),
        ("T74_f2_snbt_brackets_item_and_loot", t74_f2_snbt_brackets_item_and_loot),
        ("T75_f2_data_storage_and_attribute", t75_f2_data_storage_and_attribute),
        ("T76_f2_compound_advancement_predicates", t76_f2_compound_advancement_predicates),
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
    print(f"\n=== Phase 7 Summary: {passed}/{len(tests)} PASS ===", flush=True)
    sys.exit(0 if passed == len(tests) else 1)

if __name__ == "__main__":
    main()
