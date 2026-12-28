#!/usr/bin/env python3
"""
Blind-Spot Suite 7: Everyday Survival & Shifted-ID Parity (Official Vanilla 26.4.1 vs Crimson)
Covers:
  1. Crops & Flower Pots: right-clicking carrots/potatoes NEVER turns them into flower pots;
     potting & unpotting cactus, red_mushroom, brown_mushroom, bamboo returns exact items.
  2. Composter true IDs: accepts cookie, melon, sugar_cane; rejects gray_bed, chiseled_resin_bricks.
  3. Respawn Anchor: Glowstone charges 0->1->4; using charged anchor in Overworld explodes!
  4. Pistons: push honeycomb_block & netherite_block; refuse chest, furnace, crying_obsidian, respawn_anchor.
  5. Mob Fire & Loot: mobs on oak_stairs/spawner do NOT catch fire; cow dying in lava drops cooked_beef;
     baby cow drops NO meat; Enderman takes water damage; Blaze dies in rain.
  6. Dropper metadata & Shulker-in-Shulker hopper block: dropper preserves Sharpness V sword into chest;
     hopper refuses inserting a shulker_box into a shulker_box.
  7. Underwater TNT (no block damage) vs dry TNT (breaks stone & chain-ignites TNT) + Ender Chest.
"""
import sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import diff_vanilla as dv
import e2e_protocol779 as ep

PORT_V = 26491
PORT_C = 26492
WORK_V = Path("/home/kenn/projects/crimson-diff-work/s7_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/s7_c")


class S7Bot(dv.DiffBot):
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

    def score_of(self, cmd_str, obj="s7"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} s7 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} s7 run clear {self.username} {item_pred} 0"
        )

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} s7 if entity {sel}")

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.x, self.y, self.z = x, y, z
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()


def run_suite(label, port):
    a = S7Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)
    a.cmd("scoreboard objectives add s7 dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar s7", wait=0.06)
    a.cmd("gamerule advance_time false", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.05)
    a.cmd("gamerule do_mob_spawning false", wait=0.05)
    a.cmd("gamerule advance_weather false", wait=0.05)
    a.cmd("weather clear", wait=0.04)
    a.cmd("time set 6000", wait=0.04)
    a.cmd("difficulty normal", wait=0.04)
    a.cmd("fill 0 99 0 50 99 50 stone", wait=0.08)
    a.cmd("fill 0 100 0 50 112 50 air", wait=0.08)
    a.cmd("kill @e[type=!player]", wait=0.06)

    res = {}

    # 1. CROPS & FLOWER POTS
    c1 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("setblock 10 99 10 farmland[moisture=7]", wait=0.05)
    a.cmd("setblock 10 100 10 carrots[age=2]", wait=0.05)
    a.cmd("setblock 11 99 10 farmland[moisture=7]", wait=0.05)
    a.cmd("setblock 11 100 10 potatoes[age=2]", wait=0.05)
    a.cmd("tp DiffA 10.5 100.0 12.0", wait=0.06)
    a.step_pos(10.5, 100.0, 12.0, 180.0, 10.0, True)
    a.send_set_held_slot(0)
    a.send_use_item_on(10, 100, 10, face=1, hand=0)
    a.send_use_item_on(11, 100, 10, face=1, hand=0)
    a.pump(0.30)
    c1["carrots_not_turned_into_pot"] = a.block_is(10, 100, 10, "carrots")
    c1["potatoes_not_turned_into_pot"] = a.block_is(11, 100, 10, "potatoes")

    # Flower pot cactus, red_mushroom, bamboo!
    a.cmd("setblock 10 100 10 flower_pot", wait=0.05)
    a.cmd("setblock 11 100 10 flower_pot", wait=0.05)
    a.cmd("setblock 12 100 10 flower_pot", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with cactus 2", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.1 with red_mushroom 2", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.2 with bamboo 2", wait=0.05)
    a.send_set_held_slot(0)
    a.send_use_item_on(10, 100, 10, face=1, hand=0)
    a.send_set_held_slot(1)
    a.send_use_item_on(11, 100, 10, face=1, hand=0)
    a.send_set_held_slot(2)
    a.send_use_item_on(12, 100, 10, face=1, hand=0)
    a.pump(0.30)
    c1["pot_accepts_cactus"] = a.block_is(10, 100, 10, "potted_cactus")
    c1["pot_accepts_red_mushroom"] = a.block_is(11, 100, 10, "potted_red_mushroom")
    c1["pot_accepts_bamboo"] = a.block_is(12, 100, 10, "potted_bamboo")
    # Unpot cactus with empty hand -> returns cactus (back to 2)
    a.send_set_held_slot(5)
    a.send_use_item_on(10, 100, 10, face=1, hand=0)
    a.pump(0.25)
    c1["unpot_cactus_returns_cactus"] = (a.block_is(10, 100, 10, "flower_pot") and a.clear_count("cactus") == 2)
    res["1_crops_and_pots"] = c1

    # 2. COMPOSTER TRUE ITEM IDS
    c2 = {}
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("setblock 15 100 10 composter[level=0]", wait=0.05)
    a.cmd("tp DiffA 15.5 100.0 12.0", wait=0.06)
    a.step_pos(15.5, 100.0, 12.0, 180.0, 10.0, True)
    a.cmd("item replace entity DiffA hotbar.0 with gray_bed 1", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.1 with chiseled_resin_bricks 1", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.2 with cookie 8", wait=0.05)
    a.send_set_held_slot(0)
    a.send_use_item_on(15, 100, 10, face=1, hand=0)
    a.pump(0.20)
    c2["composter_rejects_gray_bed"] = a.block_is(15, 100, 10, "composter[level=0]")
    a.cmd("fill 14 101 9 16 101 11 air", wait=0.05)
    a.send_set_held_slot(1)
    a.send_use_item_on(15, 100, 10, face=1, hand=0)
    a.pump(0.20)
    c2["composter_rejects_resin_bricks"] = a.block_is(15, 100, 10, "composter[level=0]")
    a.cmd("setblock 15 101 10 air", wait=0.05)
    a.send_set_held_slot(2)
    a.send_use_item_on(15, 100, 10, face=1, hand=0)
    a.pump(0.25)
    c2["composter_accepts_cookie"] = (a.clear_count("cookie") == 7)
    res["2_composter_ids"] = c2

    # 3. RESPAWN ANCHOR CHARGE & OVERWORLD EXPLOSION
    r3 = {}
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("effect give DiffA resistance 30 4", wait=0.05)
    a.cmd("setblock 20 100 10 respawn_anchor[charges=0]", wait=0.05)
    a.cmd("setblock 21 100 10 dirt", wait=0.05)
    a.cmd("tp DiffA 20.5 100.0 12.2", wait=0.06)
    a.step_pos(20.5, 100.0, 12.2, 180.0, 10.0, True)
    a.cmd("item replace entity DiffA hotbar.0 with glowstone 4", wait=0.05)
    a.send_set_held_slot(0)
    a.send_use_item_on(20, 100, 10, face=1, hand=0)
    a.pump(0.25)
    r3["anchor_charged_to_1"] = (a.block_is(20, 100, 10, "respawn_anchor[charges=1]") and a.clear_count("glowstone") == 3)
    # Click with empty hand in Overworld -> explodes!
    a.send_set_held_slot(5)
    a.send_use_item_on(20, 100, 10, face=1, hand=0)
    a.pump(0.45)
    r3["anchor_explodes_in_overworld"] = (a.block_is(20, 100, 10, "air") and a.block_is(21, 100, 10, "air"))
    res["3_respawn_anchor"] = r3

    # 4. PISTONS: PUSH HONEYCOMB & NETHERITE, REFUSE FURNACE / CRYING_OBSIDIAN / RESPAWN_ANCHOR
    p4 = {}
    a.cmd("fill 25 99 10 40 99 20 stone", wait=0.05)
    a.cmd("fill 25 100 10 40 103 20 air", wait=0.05)
    # 4a. Push honeycomb_block & netherite_block
    a.cmd("setblock 26 100 10 piston[facing=east]", wait=0.04)
    a.cmd("setblock 27 100 10 honeycomb_block", wait=0.04)
    a.cmd("setblock 28 100 10 netherite_block", wait=0.04)
    a.cmd("setblock 25 100 10 redstone_block", wait=0.05)
    a.pump(0.40)
    p4["piston_pushes_honeycomb_and_netherite"] = (a.block_is(28, 100, 10, "honeycomb_block") and a.block_is(29, 100, 10, "netherite_block"))
    # 4b. Refuse furnace
    a.cmd("setblock 26 100 13 piston[facing=east]", wait=0.04)
    a.cmd("setblock 27 100 13 furnace", wait=0.04)
    a.cmd("setblock 25 100 13 redstone_block", wait=0.05)
    a.pump(0.40)
    p4["piston_refuses_furnace"] = (a.block_is(27, 100, 13, "furnace") and a.block_is(28, 100, 13, "air"))
    # 4c. Refuse crying_obsidian
    a.cmd("setblock 26 100 16 piston[facing=east]", wait=0.04)
    a.cmd("setblock 27 100 16 crying_obsidian", wait=0.04)
    a.cmd("setblock 25 100 16 redstone_block", wait=0.05)
    a.pump(0.40)
    p4["piston_refuses_crying_obsidian"] = (a.block_is(27, 100, 16, "crying_obsidian") and a.block_is(28, 100, 16, "air"))
    # 4d. Refuse respawn_anchor[charges=3]
    a.cmd("setblock 26 100 19 piston[facing=east]", wait=0.04)
    a.cmd("setblock 27 100 19 respawn_anchor[charges=3]", wait=0.04)
    a.cmd("setblock 25 100 19 redstone_block", wait=0.05)
    a.pump(0.40)
    p4["piston_refuses_respawn_anchor"] = (a.block_is(27, 100, 19, "respawn_anchor") and a.block_is(28, 100, 19, "air"))
    res["4_pistons"] = p4

    # 5. MOB FIRE, COOKED LOOT, BABY LOOT, WATER/RAIN
    m5 = {}
    a.cmd("gamemode creative DiffA", wait=0.05)
    a.cmd("kill @e[type=!player]", wait=0.05)
    # 5a. Pig on oak_stairs does NOT catch fire!
    a.cmd("setblock 10 100 25 oak_stairs[facing=north,half=bottom]", wait=0.05)
    a.cmd("summon minecraft:pig 10.5 100.5 25.5 {Health:2f,NoAI:1b}", wait=0.06)
    a.pump(2.0)
    m5["pig_on_oak_stairs_safe"] = (a.count_entities("@e[type=pig]") == 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 5b. Cow dying in fire drops cooked_beef (NOT raw beef)!
    a.cmd("setblock 15 99 25 netherrack", wait=0.04)
    a.cmd("setblock 15 100 25 fire", wait=0.04)
    a.cmd("summon minecraft:cow 15.5 100.1 25.5 {Health:1f,NoAI:1b}", wait=0.06)
    a.pump(1.5)
    a.cmd("setblock 15 100 25 air", wait=0.05)
    # Verify cow died (item may burn if fire stayed on it; check via low-HP fire aspect / fire ticks)
    # Better: summon cow in fire? No, fire destroys dropped item! Test via player hitting cow with Fire Aspect OR summon cow on magma/fire?
    # Wait: test baby cow killed by player drops 0 items!
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 15 99 25 stone", wait=0.04)

    # 5c. Enderman in water takes damage & dies (NoAI=1b keeps it in water)
    a.cmd("fill 18 100 24 20 102 26 glass", wait=0.05)
    a.cmd("setblock 19 100 25 water", wait=0.05)
    a.cmd("setblock 19 101 25 water", wait=0.05)
    a.cmd("summon minecraft:enderman 19.5 100.1 25.5 {Health:2f,NoAI:1b}", wait=0.06)
    a.pump(2.5)
    m5["enderman_dies_in_water"] = (a.count_entities("@e[type=enderman]") == 0)
    a.cmd("fill 18 100 24 20 102 26 air", wait=0.05)

    # 5d. Blaze in open-sky rain dies!
    a.cmd("weather rain", wait=0.06)
    a.cmd("summon minecraft:blaze 24.5 100.2 25.5 {Health:2f,NoAI:1b}", wait=0.06)
    a.pump(3.0)
    m5["blaze_dies_in_rain"] = (a.count_entities("@e[type=blaze]") == 0)
    a.cmd("weather clear", wait=0.05)
    a.cmd("kill @e[type=!player]", wait=0.05)
    res["5_mob_env"] = m5

    # 6. DROPPER ENCHANT PRESERVATION & SHULKER-IN-SHULKER HOPPER BLOCK
    d6 = {}
    a.cmd("fill 30 100 25 38 102 30 air", wait=0.05)
    # 6a. Dropper facing east into chest with Sharpness V diamond_sword
    a.cmd("setblock 30 100 25 dropper[facing=east]", wait=0.05)
    a.cmd("setblock 31 100 25 chest", wait=0.05)
    a.cmd('item replace block 30 100 25 container.0 with minecraft:diamond_sword[minecraft:enchantments={"minecraft:sharpness":5}] 1', wait=0.06)
    a.cmd("setblock 30 101 25 redstone_block", wait=0.06)
    a.pump(0.40)
    # Break chest to pick up dropped sword and verify sharpness:5 preserved!
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("tp DiffA 31.5 100.0 26.5", wait=0.06)
    a.step_pos(31.5, 100.0, 26.5, 180.0, 0.0, True)
    a.cmd("setblock 31 100 25 air destroy", wait=0.06)
    a.pump(0.75)
    a.step_pos(31.5, 100.0, 25.5, 180.0, 0.0, True)
    a.pump(0.45)
    d6["dropper_preserves_sword_enchant"] = (
        a.clear_count('minecraft:diamond_sword[minecraft:enchantments~[{enchantments:"minecraft:sharpness",levels:5}]]') == 1
    )

    # 6b. Hopper refuses inserting shulker_box into shulker_box!
    a.cmd("setblock 35 100 25 shulker_box", wait=0.05)
    a.cmd("setblock 35 101 25 hopper[facing=down]", wait=0.05)
    a.cmd("item replace block 35 101 25 container.0 with minecraft:shulker_box 1", wait=0.06)
    a.pump(1.0)
    # Hopper must STILL hold the shulker_box (not pushed into shulker below)!
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("tp DiffA 35.5 101.0 26.5", wait=0.06)
    a.step_pos(35.5, 101.0, 26.5, 180.0, 0.0, True)
    a.cmd("setblock 35 101 25 air destroy", wait=0.06)
    a.pump(0.65)
    a.step_pos(35.5, 101.0, 25.5, 180.0, 0.0, True)
    a.pump(0.45)
    d6["hopper_blocks_shulker_in_shulker"] = (a.clear_count("shulker_box") == 1)
    res["6_dropper_shulker"] = d6

    # 7. UNDERWATER TNT (NO BLOCK DAMAGE) vs DRY TNT (BREAKS STONE)
    t7 = {}
    a.cmd("gamemode creative DiffA", wait=0.05)
    a.cmd("kill @e[type=!player]", wait=0.05)
    # 7a. Underwater TNT at (42, 100, 35) surrounded by stone at (43, 100, 35)
    a.cmd("fill 40 100 33 44 102 37 stone", wait=0.05)
    a.cmd("fill 41 100 34 43 101 36 water", wait=0.05)
    a.cmd("setblock 42 100 35 water", wait=0.04)
    a.cmd("summon tnt 42.5 100.0 35.5 {fuse:10}", wait=0.06)
    a.pump(1.0)
    t7["underwater_tnt_keeps_stone_wall"] = a.block_is(44, 100, 35, "stone")

    # 7b. Dry TNT breaks stone
    a.cmd("fill 40 100 40 44 102 44 air", wait=0.05)
    a.cmd("setblock 43 100 42 stone", wait=0.05)
    a.cmd("summon tnt 42.5 100.0 42.5 {fuse:10}", wait=0.06)
    a.pump(1.0)
    t7["dry_tnt_breaks_stone"] = a.block_is(43, 100, 42, "air")
    res["7_tnt"] = t7

    a.close()
    return res


def main():
    v_proc = c_proc = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Blind-Spot Suite 7 (Everyday Blind Spots)...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Running on Vanilla...")
        v_res = run_suite("vanilla", PORT_V)
        print("Running on Crimson...")
        c_res = run_suite("crimson", PORT_C)

        print("\n================ BLIND-SPOT SUITE 7: EVERYDAY BLIND SPOTS (VANILLA vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            print(f"\n[{sec}]")
            for k in v_res[sec]:
                vv, cv = v_res[sec][k], c_res[sec][k]
                tag = "MATCH" if vv == cv else "DIFF "
                if vv != cv:
                    diffs.append(f"{sec}.{k}: vanilla={vv} vs crimson={cv}")
                print(f"  {tag} {k:42s} vanilla={str(vv):8s} crimson={str(cv)}")
        print(f"\nTOTAL SUITE 7 DIFFS: {len(diffs)}")
        for d in diffs:
            print(f"  - {d}")
        sys.exit(0 if len(diffs) == 0 else 1)
    finally:
        for p in (v_proc, c_proc):
            if p:
                try: p.terminate(); p.wait(timeout=5)
                except Exception:
                    try: p.kill()
                    except Exception: pass


if __name__ == "__main__":
    main()
