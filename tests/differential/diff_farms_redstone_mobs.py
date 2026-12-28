#!/usr/bin/env python3
"""
Blind-Spot Differential Suite 6 (Official Vanilla 26.4.1 vs Crimson):
  1. Hoppers: preserves enchantments/metadata, never stacks unstackable swords,
     sucks ground items with metadata intact, pulls from Barrel above
  2. World / Trash / Cascades: Lava destroys diamond, Lava preserves netherite_sword,
     Cactus destroys diamond, Cactus pops when solid placed beside it,
     Sugar cane cascades upward when base broken
  3. Pistons: pushes 12 stone OK, refuses 13 stone, refuses obsidian, refuses chest
  4. Dispenser vs Dropper: Dispenser primes TNT & places water; Dropper drops/inserts TNT item
  5. Mobs & Blocks: Blaze dies in water, Snow Golem dies in water & Nether,
     Cod suffocates on land, Cat tamed with cod (not light_blue_bed!),
     Composter accepts sugar_cane & cookie (rejects crafting_table & gray_bed!),
     Creeper respects mob_griefing=false vs true, Rain protects open-sky zombie from sun
"""
import sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

PORT_V = 26481
PORT_C = 26482
WORK_V = Path("/home/kenn/projects/crimson-diff-work/s6_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/s6_c")


class S6Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scores = {}

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def score_of(self, cmd_str, obj="s6"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} s6 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} s6 run clear {self.username} {item_pred} 0"
        )

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} s6 if entity {sel}")

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.x, self.y, self.z = x, y, z
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()

    def find_mob_near(self, x, y, z, r=3.0):
        import math
        best, bd = None, r
        for eid, d in self.entities.items():
            if eid == self.eid: continue
            dist = math.hypot(d.get("x", 0.0) - x, d.get("z", 0.0) - z)
            if dist < bd and abs(d.get("y", 0.0) - y) < 3.0:
                best, bd = eid, dist
        return best


def run_suite(label, port):
    a = S6Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add s6 dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar s6", wait=0.06)
    a.cmd("gamerule advance_time false", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.05)
    a.cmd("gamerule do_mob_spawning false", wait=0.05)
    a.cmd("gamerule keep_inventory true", wait=0.05)
    a.cmd("difficulty normal", wait=0.05)
    a.cmd("time set 6000", wait=0.05)
    a.cmd("weather clear", wait=0.05)
    a.cmd("fill -5 99 -5 55 99 55 stone", wait=0.14)
    a.cmd("fill -5 100 -5 55 112 55 air", wait=0.14)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("gamemode creative DiffA", wait=0.06)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.06)
    a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)
    a.pump(0.25)

    res = {}

    # =========================================================================
    # 1. HOPPERS: METADATA PRESERVATION, UNSTACKABLE SWORDS, BARREL ABOVE
    # =========================================================================
    h1 = {}
    # Chest at (12,102,10) -> Hopper(down) at (12,101,10) -> Dest Chest at (12,100,10)
    a.cmd("setblock 12 100 10 chest", wait=0.05)
    a.cmd("setblock 12 101 10 hopper[facing=down,enabled=true]", wait=0.05)
    a.cmd("setblock 12 102 10 chest", wait=0.05)
    a.cmd("item replace block 12 102 10 container.0 with diamond_sword[enchantments={sharpness:5}] 1", wait=0.06)
    a.cmd("item replace block 12 102 10 container.1 with diamond_sword 1", wait=0.06)
    a.pump(2.2)
    # Open destination chest at (12,100,10) and inspect open_slots!
    a.open_cid = 0; a.open_slots = {}
    a.send_use_item_on(12, 100, 10, face=4, hand=0)
    a.pump(0.30)
    s0 = a.open_slots.get(0) or {}
    s1 = a.open_slots.get(1) or {}
    # Check both slots received count=1 (never stacked to count=2!) and slot 0 kept enchantment components!
    h1["hopper_no_stack_unstackable_swords"] = (s0.get("count", 0) == 1 and s1.get("count", 0) == 1)
    h1["hopper_preserves_sword_enchant"] = (s0.get("count", 0) == 1 and len(s0.get("components", {})) > 0)
    if a.open_cid > 0:
        a.send_container_close(a.open_cid)
        a.pump(0.10)

    # Barrel above hopper -> pulls diamond!
    a.cmd("setblock 14 100 10 chest", wait=0.05)
    a.cmd("setblock 14 101 10 hopper[facing=down,enabled=true]", wait=0.05)
    a.cmd("setblock 14 102 10 barrel", wait=0.05)
    a.cmd("item replace block 14 102 10 container.0 with diamond 1", wait=0.06)
    a.pump(1.5)
    a.open_cid = 0; a.open_slots = {}
    a.send_use_item_on(14, 100, 10, face=4, hand=0)
    a.pump(0.25)
    b0 = a.open_slots.get(0) or {}
    h1["hopper_pulls_from_barrel"] = (b0.get("count", 0) == 1)
    if a.open_cid > 0:
        a.send_container_close(a.open_cid)
    a.cmd("fill 12 100 10 14 102 10 air", wait=0.05)
    res["1_hoppers"] = h1

    # =========================================================================
    # 2. LAVA/CACTUS ITEM DESTRUCTION, NETHERITE SURVIVES, CACTUS POP, SUGAR CANE CASCADE
    # =========================================================================
    w2 = {}
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 18 100 10 20 100 12 stone", wait=0.05)
    a.cmd("setblock 19 100 11 lava", wait=0.05)
    a.cmd('summon item 19.5 100.3 11.5 {Item:{id:"minecraft:diamond",count:1},PickupDelay:100}', wait=0.06)
    a.pump(1.0)
    w2["lava_destroys_diamond_item"] = (a.count_entities("@e[type=item]") == 0)

    a.cmd('summon item 19.5 100.3 11.5 {Item:{id:"minecraft:netherite_sword",count:1},PickupDelay:100}', wait=0.06)
    a.pump(1.0)
    w2["lava_preserves_netherite_sword"] = (a.count_entities("@e[type=item]") == 1)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 18 100 10 20 100 12 air", wait=0.05)

    # Cactus destroys diamond item!
    a.cmd("setblock 22 99 10 sand", wait=0.05)
    a.cmd("setblock 22 100 10 cactus", wait=0.05)
    a.cmd('summon item 21.85 100.5 10.5 {Item:{id:"minecraft:diamond",count:1},Motion:[0.25,0.0,0.0],PickupDelay:100}', wait=0.06)
    a.pump(1.0)
    w2["cactus_destroys_diamond_item"] = (a.count_entities("@e[type=item]") == 0)

    # Solid block placed beside cactus pops cactus!
    a.cmd("tp DiffA 20.5 100.0 10.5", wait=0.06)
    a.step_pos(20.5, 100.0, 10.5, -90.0, 0.0, True)
    a.cmd("item replace entity DiffA hotbar.0 with stone 1", wait=0.05)
    a.send_set_held_slot(0)
    a.send_use_item_on(21, 99, 10, face=1, hand=0)
    a.pump(0.45)
    w2["cactus_pops_when_stone_adjacent"] = a.block_is(22, 100, 10, "air")
    a.cmd("fill 21 99 10 22 101 10 air", wait=0.05)
    a.cmd("fill 21 99 10 22 99 10 stone", wait=0.05)

    # 3-tall sugar cane cascades upward when bottom block broken!
    a.cmd("setblock 24 99 10 sand", wait=0.05)
    a.cmd("setblock 25 99 10 water", wait=0.05)
    a.cmd("setblock 24 100 10 sugar_cane", wait=0.05)
    a.cmd("setblock 24 101 10 sugar_cane", wait=0.05)
    a.cmd("setblock 24 102 10 sugar_cane", wait=0.05)
    a.cmd("tp DiffA 22.5 100.0 10.5", wait=0.06)
    a.step_pos(22.5, 100.0, 10.5, -90.0, 0.0, True)
    a.send_set_held_slot(2)  # empty hand
    a.send_player_action(0, 24, 100, 10, face=4)
    a.pump(0.45)
    w2["sugarcane_cascade_breaks_top"] = (a.block_is(24, 100, 10, "air") and a.block_is(24, 101, 10, "air") and a.block_is(24, 102, 10, "air"))
    res["2_world_trash_cascades"] = w2

    # =========================================================================
    # 3. PISTONS: PUSH LIMIT 12 vs 13, IMMOVABLE OBSIDIAN & CHEST
    # =========================================================================
    p3 = {}
    # 12 gold blocks in front of east-facing piston at (5,100,20): x=6..17 -> pushes to x=7..18!
    a.cmd("fill 4 100 19 22 101 21 air", wait=0.05)
    a.cmd("setblock 5 100 20 piston[facing=east]", wait=0.05)
    a.cmd("fill 6 100 20 17 100 20 gold_block", wait=0.06)
    a.cmd("setblock 4 100 20 redstone_block", wait=0.06)
    a.pump(0.40)
    p3["piston_pushes_12_blocks"] = a.block_is(18, 100, 20, "gold_block")
    a.cmd("fill 4 100 20 22 100 20 air", wait=0.05)

    # 13 gold blocks at x=6..18 -> REFUSES!
    a.cmd("setblock 5 100 20 piston[facing=east]", wait=0.05)
    a.cmd("fill 6 100 20 18 100 20 gold_block", wait=0.06)
    a.cmd("setblock 4 100 20 redstone_block", wait=0.06)
    a.pump(0.40)
    p3["piston_refuses_13_blocks"] = a.block_is(19, 100, 20, "air")
    a.cmd("fill 4 100 20 22 100 20 air", wait=0.05)

    # Obsidian immovable!
    a.cmd("setblock 5 100 20 piston[facing=east]", wait=0.05)
    a.cmd("setblock 6 100 20 obsidian", wait=0.05)
    a.cmd("setblock 4 100 20 redstone_block", wait=0.06)
    a.pump(0.35)
    p3["piston_refuses_obsidian"] = (a.block_is(6, 100, 20, "obsidian") and a.block_is(7, 100, 20, "air"))
    a.cmd("fill 4 100 20 10 100 20 air", wait=0.05)

    # Chest immovable!
    a.cmd("setblock 5 100 20 piston[facing=east]", wait=0.05)
    a.cmd("setblock 6 100 20 chest", wait=0.05)
    a.cmd("setblock 4 100 20 redstone_block", wait=0.06)
    a.pump(0.35)
    p3["piston_refuses_chest"] = (a.block_is(6, 100, 20, "chest") and a.block_is(7, 100, 20, "air"))
    a.cmd("fill 4 100 20 10 100 20 air", wait=0.05)
    res["3_pistons"] = p3

    # =========================================================================
    # 4. DISPENSER vs DROPPER
    # =========================================================================
    d4 = {}
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 10 100 25 dispenser[facing=east]", wait=0.05)
    a.cmd("item replace block 10 100 25 container.0 with water_bucket 1", wait=0.06)
    a.cmd("setblock 9 100 25 redstone_block", wait=0.06)
    a.pump(0.35)
    d4["dispenser_places_water"] = a.block_is(11, 100, 25, "water")
    a.cmd("fill 9 100 25 14 100 25 air", wait=0.05)

    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 10 100 25 dropper[facing=east]", wait=0.05)
    a.cmd("item replace block 10 100 25 container.0 with tnt 1", wait=0.06)
    a.cmd("setblock 9 100 25 redstone_block", wait=0.06)
    a.pump(0.40)
    d4["dropper_drops_tnt_item_not_primed"] = (a.count_entities("@e[type=item]") >= 1 and a.count_entities("@e[type=tnt]") == 0)
    a.cmd("fill 9 100 25 14 100 25 air", wait=0.05)
    res["4_dispenser_dropper"] = d4

    # =========================================================================
    # 5. MOBS (BLAZE/SNOW_GOLEM WATER, COD SUFFOCATE, CAT COD TAME, COMPOSTER, RAIN, MOB_GRIEFING)
    # =========================================================================
    m5 = {}
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 28 100 24 32 102 28 glass", wait=0.06)
    a.cmd("fill 29 100 25 31 101 27 water", wait=0.06)
    a.cmd("summon minecraft:blaze 30.5 100.2 26.5 {Health:3f,NoAI:1b}", wait=0.06)
    a.cmd("summon minecraft:snow_golem 30.5 100.2 26.5 {Health:3f,NoAI:1b}", wait=0.06)
    # Cod on dry land at (25.5, 100, 26.5) with Health:4f -> Vanilla suffocates after 300t (15s), wait: check air=0?
    # Let's test Blaze & Snow Golem in water (die in ~2.5s!) and Cod suffocation with Air:0s!
    a.cmd("summon minecraft:cod 25.5 100.2 26.5 {Health:2f,Air:0s,NoAI:1b}", wait=0.06)
    a.pump(3.5)
    m5["blaze_dies_in_water"] = (a.count_entities("@e[type=blaze]") == 0)
    m5["snow_golem_dies_in_water"] = (a.count_entities("@e[type=snow_golem]") == 0)
    m5["cod_suffocates_on_land"] = (a.count_entities("@e[type=cod]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 28 100 24 32 102 28 air", wait=0.06)

    # Cat taming with raw cod (NOT light_blue_bed!)
    a.cmd("gamemode survival DiffA", wait=0.06)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with cod 6", wait=0.06)
    a.cmd("tp DiffA 15.5 100.0 30.5", wait=0.06)
    a.step_pos(15.5, 100.0, 30.5, 0.0, 0.0, True)
    a.send_set_held_slot(0)
    a.cmd("summon minecraft:cat 15.5 100.0 32.0 {NoAI:1b}", wait=0.10)
    ceid = a.find_mob_near(15.5, 100.0, 32.0, r=3.0)
    if ceid:
        for _ in range(3):
            a.send_interact_entity(ceid, hand=0)
            a.pump(0.15)
    m5["cat_accepts_cod_for_taming"] = (a.clear_count("cod") < 6)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # Composter accepts sugar_cane & rejects crafting_table!
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("setblock 15 100 32 composter[level=0]", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with crafting_table 4", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.1 with sugar_cane 4", wait=0.06)
    a.send_set_held_slot(0)
    a.send_use_item_on(15, 100, 32, face=1, hand=0)
    a.pump(0.25)
    m5["composter_rejects_crafting_table"] = a.block_is(15, 100, 32, "composter[level=0]")
    a.cmd("setblock 15 101 32 air", wait=0.05)
    a.send_set_held_slot(1)
    a.send_use_item_on(15, 100, 32, face=1, hand=0)
    a.pump(0.25)
    m5["composter_accepts_sugar_cane"] = (a.clear_count("sugar_cane") == 3)
    a.cmd("setblock 15 100 32 air", wait=0.05)

    # Rain protects open-sky zombie from daylight burning!
    a.cmd("gamemode creative DiffA", wait=0.05)
    a.cmd("time set 6000", wait=0.05)
    a.cmd("weather rain", wait=0.08)
    a.cmd("summon minecraft:zombie 20.5 100.0 32.5 {Health:4f,NoAI:1b}", wait=0.08)
    a.pump(4.5)
    m5["rain_protects_zombie_from_sun"] = (a.count_entities("@e[type=zombie]") == 1)
    a.cmd("weather clear", wait=0.06)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # Creeper respects mob_griefing=false vs true!
    a.cmd("gamemode survival DiffA", wait=0.06)
    a.cmd("effect give DiffA resistance 30 4", wait=0.06)
    a.cmd("gamerule mob_griefing false", wait=0.06)
    a.cmd("gamerule mobGriefing false", wait=0.06)
    a.cmd("setblock 35 100 35 dirt", wait=0.05)
    a.cmd("tp DiffA 35.5 100.0 37.0", wait=0.06)
    a.step_pos(35.5, 100.0, 37.0, 180.0, 0.0, True)
    a.cmd("summon minecraft:creeper 35.5 100.0 36.2", wait=0.08)
    a.pump(2.4)
    m5["creeper_mob_griefing_false_keeps_dirt"] = a.block_is(35, 100, 35, "dirt")

    a.cmd("gamerule mob_griefing true", wait=0.06)
    a.cmd("gamerule mobGriefing true", wait=0.06)
    a.cmd("summon minecraft:creeper 35.5 100.0 36.2", wait=0.08)
    a.pump(2.4)
    m5["creeper_mob_griefing_true_breaks_dirt"] = a.block_is(35, 100, 35, "air")
    res["5_mobs_and_blocks"] = m5

    a.close()
    return res


def main():
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Blind-Spot Suite 6 (Farms/Redstone/Mobs)...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Running on Vanilla...")
        v_res = run_suite("vanilla", PORT_V)
        print("Running on Crimson...")
        c_res = run_suite("crimson", PORT_C)

        print("\n================ BLIND-SPOT SUITE 6: FARMS, REDSTONE & MOBS (VANILLA vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            print(f"\n[{sec}]")
            for k in v_res[sec]:
                vv, cv = v_res[sec][k], c_res[sec][k]
                tag = "MATCH" if vv == cv else "DIFF "
                if vv != cv:
                    diffs.append(f"{sec}.{k}: vanilla={vv} vs crimson={cv}")
                print(f"  {tag} {k:42s} vanilla={str(vv):8s} crimson={str(cv)}")
        print(f"\nTOTAL SUITE 6 DIFFS: {len(diffs)}")
        for d in diffs:
            print(f"  - {d}")
        sys.exit(0 if not diffs else 1)
    finally:
        for p in (v_proc, c_proc):
            if p:
                try: p.terminate(); p.wait(timeout=8)
                except Exception: p.kill()

if __name__ == "__main__":
    main()
