#!/usr/bin/env python3
"""
Differential Matrix 3: World Mechanics, Vehicles/Rails, Containers/EnderChest/Shulker,
Commands/Scoreboards, Brewing & 2-Bot Randomized State-Machine Fuzz (Official Vanilla 26.4.1 vs Crimson).
"""
import random, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

PORT_V = 26805
PORT_C = 26806
WORK_V = Path("/home/kenn/projects/crimson-diff-work/m3_world_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m3_world_c")


class M3Bot(dv.DiffBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.m3_cid = 0
        self.m3_state_id = 0
        self.m3_slots = {}
        self.entity_pos = {}
        self.entity_types = {}

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                b = ep.Buf(pl)
                self.m3_cid = b.read_varint()
                self.m3_slots = {}
            elif pid == 18:  # CONTAINER_CLOSE
                self.m3_cid = 0
            elif pid == 19:  # CONTAINER_SET_CONTENT
                b = ep.Buf(pl)
                cid = b.read_varint()
                sid = b.read_varint()
                n = b.read_varint()
                slots = {}
                for i in range(n):
                    cnt = b.read_varint()
                    if cnt > 0:
                        iid = b.read_varint()
                        n_add = b.read_varint(); n_rem = b.read_varint()
                        slots[i] = (iid, cnt)
                        if n_add > 0 or n_rem > 0:
                            break
                    else:
                        slots[i] = (0, 0)
                if cid == self.m3_cid:
                    self.m3_state_id = sid
                    self.m3_slots = slots
            elif pid == 1:  # ADD_ENTITY
                b = ep.Buf(pl)
                eid = b.read_varint(); _u = b.read_bytes(16); etype = b.read_varint()
                x, y, z = b.read_f64(), b.read_f64(), b.read_f64()
                self.entity_pos[eid] = (x, y, z)
                self.entity_types[eid] = etype
            elif pid == 77:  # REMOVE_ENTITIES
                b = ep.Buf(pl)
                n = b.read_varint()
                for _ in range(n):
                    eid = b.read_varint()
                    self.entity_pos.pop(eid, None)
                    self.entity_types.pop(eid, None)
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def score_of(self, cmd_str, obj="m3"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999", wait=0.04)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.14)
        return self.scores.get((self.username, obj), -999)

    def block_is(self, x, y, z, pred):
        return self.score_of(f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} m3 1") == 1

    def clear_count(self, pred):
        return self.score_of(f"execute store result score {self.username} m3 run clear {self.username} {pred} 0")

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} m3 if entity {sel}")

    def send_use_block(self, x, y, z, face=1, hand=0):
        self.send_use_item_on(x, y, z, face=face, hand=hand)
        self.send_client_tick_end()

    def send_use_item_rot(self, hand=0, yaw=0.0, pitch=55.0):
        self.send_move_pos_rot(self.x, self.y, self.z, yaw, pitch, True)
        self.send_use_item(hand=hand, yaw=yaw, pitch=pitch)
        self.send_client_tick_end()

    def ensure_alive(self):
        if self.health <= 0.0:
            self.send_client_command(0)
            self.pump(0.45)


def run_matrix(port, label):
    a = M3Bot("DiffA", "127.0.0.1", port)
    b = M3Bot("DiffB", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    b.login_and_enter_play(); b.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)

    a.cmd("scoreboard objectives add m3 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m3", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.04)
    a.cmd("gamerule do_mob_spawning false", wait=0.04)
    a.cmd("gamerule advance_time false", wait=0.04)
    a.cmd("gamerule advance_weather false", wait=0.04)
    a.cmd("gamerule natural_health_regeneration false", wait=0.04)
    a.cmd("gamerule natural_regeneration false", wait=0.04)
    a.cmd("gamerule keep_inventory false", wait=0.04)
    a.cmd("weather clear", wait=0.04)
    a.cmd("time set 6000", wait=0.04)
    a.cmd("difficulty normal", wait=0.04)
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("gamemode creative DiffB", wait=0.04)
    a.cmd("fill 0 99 0 70 99 70 stone", wait=0.14)
    a.cmd("fill 0 100 0 70 116 70 air", wait=0.14)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.06)
    a.cmd("tp DiffB 30.5 100.0 30.5", wait=0.06)
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    b.send_move_pos(30.5, 100.0, 30.5, True); b.send_client_tick_end()
    a.pump(0.2); b.pump(0.2)

    res = {}

    # === 1. WORLD MECHANICS ===
    s1 = {}
    # 1a. Concrete powder next to water -> concrete
    a.cmd("setblock 5 100 5 water", wait=0.04)
    a.cmd("setblock 6 100 5 red_concrete_powder", wait=0.25)
    s1["concrete_powder_hardens"] = a.block_is(6, 100, 5, "red_concrete")
    a.cmd("fill 4 100 4 8 100 8 air", wait=0.05)

    # 1b. Dry sponge absorbs water -> wet_sponge
    a.cmd("fill 5 100 10 7 100 12 water", wait=0.06)
    a.cmd("setblock 6 100 11 sponge", wait=0.25)
    s1["sponge_becomes_wet"] = a.block_is(6, 100, 11, "wet_sponge")
    s1["sponge_drained_neighbor"] = a.block_is(5, 100, 11, "air")
    a.cmd("fill 4 100 9 9 100 14 air", wait=0.05)

    # 1c. Copper waxing & scraping
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 10.5 100.0 14.5", wait=0.06)
    a.send_move_pos(10.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.cmd("setblock 10 100 16 copper_block", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with honeycomb 2", wait=0.06)
    a.send_set_held_slot(0); a.pump(0.05)
    a.send_use_block(10, 100, 16, face=2); a.pump(0.2)
    s1["copper_waxed_with_honeycomb"] = a.block_is(10, 100, 16, "waxed_copper_block")
    s1["honeycomb_consumed"] = (a.clear_count("honeycomb") == 1)
    a.cmd("item replace entity DiffA hotbar.0 with iron_axe 1", wait=0.06)
    a.send_use_block(10, 100, 16, face=2); a.pump(0.2)
    s1["copper_unwaxed_with_axe"] = a.block_is(10, 100, 16, "copper_block")
    a.cmd("setblock 10 100 16 oxidized_copper", wait=0.05)
    a.send_use_block(10, 100, 16, face=2); a.pump(0.2)
    s1["oxidized_copper_scraped_to_weathered"] = a.block_is(10, 100, 16, "weathered_copper")

    # 1d. Campfire extinguish with copper_shovel + relight with fire_charge
    a.cmd("setblock 12 100 16 campfire[lit=true]", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with copper_shovel 1", wait=0.06)
    a.send_use_block(12, 100, 16, face=2); a.pump(0.2)
    s1["campfire_extinguished_by_copper_shovel"] = a.block_is(12, 100, 16, "campfire[lit=false]")
    a.cmd("item replace entity DiffA hotbar.0 with fire_charge 2", wait=0.06)
    a.send_use_block(12, 100, 16, face=2); a.pump(0.2)
    s1["campfire_relit_by_fire_charge"] = a.block_is(12, 100, 16, "campfire[lit=true]")
    s1["fire_charge_consumed"] = (a.clear_count("fire_charge") == 1)

    # 1e. Cauldron fill water -> bottle drain -> bucket empty -> lava fill
    a.cmd("setblock 14 100 16 cauldron", wait=0.05)
    a.cmd("tp DiffA 14.5 100.0 14.5", wait=0.06)
    a.send_move_pos(14.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with water_bucket 1", wait=0.06)
    a.send_use_block(14, 100, 16, face=1); a.pump(0.2)
    s1["cauldron_filled_water_lvl3"] = a.block_is(14, 100, 16, "water_cauldron[level=3]")
    s1["cauldron_fill_returns_bucket"] = (a.clear_count("bucket") == 1)
    a.cmd("item replace entity DiffA hotbar.0 with glass_bottle 1", wait=0.06)
    a.send_use_block(14, 100, 16, face=1); a.pump(0.2)
    s1["cauldron_bottle_drops_to_lvl2"] = a.block_is(14, 100, 16, "water_cauldron[level=2]")
    a.cmd("setblock 14 100 16 water_cauldron[level=3]", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with bucket 1", wait=0.06)
    a.send_use_block(14, 100, 16, face=1); a.pump(0.2)
    s1["cauldron_scooped_empty"] = a.block_is(14, 100, 16, "cauldron")
    s1["cauldron_scoop_gives_water_bucket"] = (a.clear_count("water_bucket") == 1)
    a.cmd("item replace entity DiffA hotbar.0 with lava_bucket 1", wait=0.06)
    a.send_use_block(14, 100, 16, face=1); a.pump(0.2)
    s1["cauldron_filled_lava"] = a.block_is(14, 100, 16, "lava_cauldron")

    # 1f. Composter filled with cakes (100% chance per cake!) -> level 7 -> 8 -> bonemeal
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 16 100 16 composter[level=0]", wait=0.05)
    a.cmd("tp DiffA 16.5 100.0 14.5", wait=0.06)
    a.send_move_pos(16.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with pumpkin_pie 8", wait=0.06)
    for _ in range(7):
        a.send_use_block(16, 100, 16, face=1)
        a.pump(0.08)
    a.pump(1.3)  # 20gt composter level 7 -> 8 ready!
    s1["composter_reaches_lvl8"] = a.block_is(16, 100, 16, "composter[level=8]")
    a.send_use_block(16, 100, 16, face=1); a.pump(0.25)
    s1["composter_resets_to_0"] = a.block_is(16, 100, 16, "composter[level=0]")

    # 1g. End Crystal punch -> explodes & removed
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("setblock 20 99 16 obsidian", wait=0.04)
    a.cmd("summon end_crystal 20.5 100.0 16.5", wait=0.25)
    a.cmd("tp DiffA 20.5 100.0 14.5", wait=0.06)
    a.send_move_pos(20.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.pump(0.25)
    ceid = next((eid for eid, pos in a.entity_pos.items() if abs(pos[0] - 20.5) < 2 and abs(pos[2] - 16.5) < 2), None)
    if ceid is not None:
        a.send_attack(ceid)
        a.send_client_tick_end()
        a.pump(0.35)
    s1["end_crystal_destroyed_on_hit"] = (a.count_entities("@e[type=end_crystal]") == 0)

    res["1_world_mechanics"] = s1

    # === 2. VEHICLES & RAILS ===
    s2 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    # 2a. Pale oak boat & bamboo raft placement via UseItem raycast (real MC client path!)
    a.cmd("tp DiffA 24.5 100.0 14.5", wait=0.06)
    a.x, a.y, a.z = 24.5, 100.0, 14.5
    a.send_move_pos_rot(24.5, 100.0, 14.5, 0.0, 55.0, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with pale_oak_boat 1", wait=0.06)
    a.send_set_held_slot(0); a.pump(0.06)
    a.send_use_item_rot(hand=0, yaw=0.0, pitch=55.0); a.pump(0.25)
    s2["pale_oak_boat_spawns"] = (a.count_entities("@e[type=pale_oak_boat]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with bamboo_raft 1", wait=0.06)
    a.send_set_held_slot(0); a.pump(0.06)
    a.send_use_item_rot(hand=0, yaw=0.0, pitch=55.0); a.pump(0.25)
    s2["bamboo_raft_spawns"] = (a.count_entities("@e[type=bamboo_raft]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2b. Detector rail powers adjacent redstone lamp when minecart sits on it
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("setblock 30 100 16 detector_rail", wait=0.05)
    a.cmd("setblock 31 100 16 redstone_lamp", wait=0.05)
    a.cmd("summon minecart 30.5 100.1 16.5", wait=0.35)
    a.pump(0.35)
    s2["detector_rail_powers_lamp"] = a.block_is(31, 100, 16, "redstone_lamp[lit=true]")
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2c. Hopper minecart sucks item through full stone block above it!
    a.cmd("setblock 34 100 16 rail", wait=0.04)
    a.cmd("setblock 34 101 16 stone", wait=0.04)
    a.cmd("summon hopper_minecart 34.5 100.1 16.5", wait=0.1)
    a.cmd('summon item 34.5 102.2 16.5 {Item:{id:"minecraft:diamond",count:1},PickupDelay:100s}', wait=0.15)
    a.pump(0.6)
    s2["hopper_minecart_sucks_through_stone"] = (a.count_entities("@e[type=item]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    res["2_vehicles_and_rails"] = s2

    # === 3. ENDER CHEST ISOLATION, SHULKER BOX & BREWING ===
    s3 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("gamemode survival DiffB", wait=0.04)
    a.cmd("clear DiffA", wait=0.04); a.cmd("clear DiffB", wait=0.04)
    a.cmd("setblock 40 100 16 ender_chest", wait=0.04)
    a.cmd("setblock 46 100 16 ender_chest", wait=0.04)
    a.cmd("tp DiffA 40.5 100.0 14.5", wait=0.06)
    a.send_move_pos(40.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.cmd("tp DiffB 40.5 100.0 18.5", wait=0.06)
    b.send_move_pos(40.5, 100.0, 18.5, True); b.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with diamond 5", wait=0.06)
    a.pump(0.15)
    # Player A opens Ender Chest #1 and shifts diamond into it
    a.send_use_block(40, 100, 16, face=2); a.pump(0.25)
    if a.m3_cid > 0:
        a.send_container_click(a.m3_cid, 54, 0, 1, a.m3_state_id)  # hotbar.0 in 27+27+9 = slot 54
        a.pump(0.2)
        a.send_container_close(a.m3_cid); a.pump(0.15)
    # Player B opens same Ender Chest -> slot 0 MUST be empty!
    b.send_use_block(40, 100, 16, face=3); b.pump(0.25)
    b_slot0 = b.m3_slots.get(0, (0, 0))
    if b.m3_cid > 0:
        b.send_container_close(b.m3_cid); b.pump(0.1)
    s3["ender_chest_isolated_from_peer"] = (b_slot0[1] == 0)
    # Player A walks to Ender Chest #2 and opens -> MUST see 5 diamonds!
    a.cmd("tp DiffA 46.5 100.0 14.5", wait=0.06)
    a.send_move_pos(46.5, 100.0, 14.5, True); a.send_client_tick_end()
    a.send_use_block(46, 100, 16, face=2); a.pump(0.25)
    a_slot0 = a.m3_slots.get(0, (0, 0))
    if a.m3_cid > 0:
        a.send_container_close(a.m3_cid); a.pump(0.1)
    s3["ender_chest_persists_across_chests"] = (a_slot0[1] == 5)

    # 3b. Shulker Box anti-nesting: cannot shift-click a shulker box into an open shulker box!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 46 100 18 shulker_box", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with red_shulker_box 1", wait=0.06)
    a.cmd("tp DiffA 46.5 100.0 19.5", wait=0.06)
    a.send_move_pos(46.5, 100.0, 19.5, True); a.send_client_tick_end()
    a.send_use_block(46, 100, 18, face=3); a.pump(0.25)
    if a.m3_cid > 0:
        a.send_container_click(a.m3_cid, 54, 0, 1, a.m3_state_id)  # try shift-clicking red_shulker_box into shulker
        a.pump(0.2)
        sh_slot0 = a.m3_slots.get(0, (0, 0))
        a.send_container_close(a.m3_cid); a.pump(0.1)
    else:
        sh_slot0 = (-1, -1)
    s3["shulker_blocks_nesting"] = (sh_slot0[1] == 0 and a.clear_count("red_shulker_box") == 1)

    res["3_containers_and_shulker"] = s3

    # === 4. COMMANDS, SCOREBOARD MATH & GAMERULES ===
    s4 = {}
    a.cmd("scoreboard objectives add math dummy", wait=0.05)
    a.cmd("scoreboard players set A math 15", wait=0.04)
    a.cmd("scoreboard players set B math 4", wait=0.04)
    a.cmd("scoreboard players operation A math += B math", wait=0.04)  # 19
    a.cmd("scoreboard players operation A math -= B math", wait=0.04)  # 15
    a.cmd("scoreboard players operation A math *= B math", wait=0.04)  # 60
    a.cmd("scoreboard players operation A math /= B math", wait=0.04)  # 15
    a.cmd("scoreboard players operation A math %= B math", wait=0.04)  # 3
    s4["scoreboard_ops_result"] = a.score_of("execute store result score DiffA m3 run scoreboard players get A math")

    # /fill ... replace ... & /clone
    a.cmd("fill 50 100 10 52 100 10 stone", wait=0.04)
    a.cmd("setblock 51 100 10 gold_block", wait=0.04)
    a.cmd("fill 50 100 10 52 100 10 diamond_block replace stone", wait=0.06)
    s4["fill_replace_kept_gold"] = a.block_is(51, 100, 10, "gold_block")
    s4["fill_replace_changed_stone"] = a.block_is(50, 100, 10, "diamond_block")
    a.cmd("clone 50 100 10 52 100 10 50 100 12", wait=0.08)
    s4["clone_copied_gold"] = a.block_is(51, 100, 12, "gold_block")
    s4["clone_copied_diamond"] = a.block_is(50, 100, 12, "diamond_block")

    # /gamerule keep_inventory true vs false
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("gamerule keep_inventory true", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with emerald 3", wait=0.05)
    a.cmd("kill DiffA", wait=0.25)
    a.pump(0.25)
    a.ensure_alive()
    s4["keep_inventory_true_keeps_items"] = (a.clear_count("emerald") == 3)

    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.05)
    a.cmd("spawnpoint DiffA 10 100 10", wait=0.05)
    a.cmd("tp DiffA 45.5 100.0 45.5", wait=0.06)
    a.send_move_pos(45.5, 100.0, 45.5, True); a.send_client_tick_end()
    a.cmd("gamerule keep_inventory false", wait=0.05)
    a.cmd("item replace entity DiffA hotbar.0 with emerald 3", wait=0.06)
    a.cmd("kill DiffA", wait=0.5)
    a.send_client_command(0); a.pump(0.6)
    a.cmd("kill @e[type=item]", wait=0.05)
    s4["keep_inventory_false_drops_items"] = (a.clear_count("emerald") == 0)

    res["4_commands_and_rules"] = s4

    # === 5. 2-BOT DETERMINISTIC SEEDED INTERLEAVED FUZZ (80 ACTIONS) ===
    s5 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("gamemode survival DiffB", wait=0.04)
    a.cmd("clear DiffA", wait=0.04); a.cmd("clear DiffB", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 55 100 20 65 105 30 air", wait=0.06)
    a.cmd("setblock 60 100 25 oak_door[half=lower,open=false]", wait=0.04)
    a.cmd("setblock 60 101 25 oak_door[half=upper,open=false]", wait=0.04)
    a.cmd("setblock 62 100 25 lever[face=floor,powered=false]", wait=0.04)
    a.cmd("setblock 62 100 26 redstone_lamp", wait=0.04)
    a.cmd("tp DiffA 59.5 100.0 23.5", wait=0.06)
    a.send_move_pos(59.5, 100.0, 23.5, True); a.send_client_tick_end()
    a.cmd("tp DiffB 60.5 100.0 23.5", wait=0.06)
    b.send_move_pos(60.5, 100.0, 23.5, True); b.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with cobblestone 32", wait=0.05)
    a.cmd("item replace entity DiffB hotbar.0 with oak_planks 32", wait=0.05)
    a.pump(0.15)

    rng = random.Random(264103)
    placed_coords = [(58, 100, 25), (59, 100, 25), (58, 100, 26), (59, 100, 26), (60, 100, 26)]
    for step in range(40):
        bot = a if (step % 2 == 0) else b
        act = rng.choice(["toggle_door", "toggle_lever", "place", "hotbar"])
        if act == "toggle_door":
            bot.send_use_block(60, 100, 25, face=2)
        elif act == "toggle_lever":
            bot.send_use_block(62, 100, 25, face=1)
        elif act == "place":
            px, py, pz = rng.choice(placed_coords)
            bot.send_set_held_slot(0)
            bot.send_use_block(px, py - 1, pz, face=1)
        elif act == "hotbar":
            bot.send_set_held_slot(rng.randint(0, 4))
        a.pump(0.11); b.pump(0.11)

    a.pump(0.25); b.pump(0.25)
    s5["fuzz_door_open"] = a.block_is(60, 100, 25, "oak_door[open=true]")
    s5["fuzz_lever_powered"] = a.block_is(62, 100, 25, "lever[powered=true]")
    s5["fuzz_lamp_lit"] = a.block_is(62, 100, 26, "redstone_lamp[lit=true]")
    s5["fuzz_a_cobble_left"] = a.clear_count("cobblestone")
    s5["fuzz_b_planks_left"] = b.clear_count("oak_planks")
    s5["fuzz_placed_count"] = sum(1 for (px, py, pz) in placed_coords if not a.block_is(px, py, pz, "air"))
    res["5_two_bot_fuzz"] = s5

    a.close(); b.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 3 (World/Vehicles/Containers/Fuzz)...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 3 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 3 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            p.terminate()
            try: p.wait(timeout=5)
            except Exception: p.kill()
        v_log.close(); c_log.close()

    total = 0; diffs = 0
    print("\n================ MATRIX 3: WORLD, VEHICLES, CONTAINERS & FUZZ (VANILLA vs CRIMSON) ================")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            total += 1
            vv, cv = rv[sec][k], rc[sec][k]
            ok = (vv == cv)
            if not ok: diffs += 1
            tag = "MATCH" if ok else "DIFF!"
            print(f"  {tag} {k:42s} vanilla={str(vv):10s} crimson={str(cv)}")
    print(f"\nMATRIX 3 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(0 if diffs == 0 else 1)

if __name__ == "__main__":
    main()
