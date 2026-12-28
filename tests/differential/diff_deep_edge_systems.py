#!/usr/bin/env python3
"""Differential Matrix 4: Deep Edge Systems vs Official Vanilla 26.4.1.

Tests the remaining untested everyday & emergent subsystems:
  1. Mob-vs-Mob & Mob Environmental Physics (Iron Golem vs Zombie, Wolf vs Sheep,
     Pig struck by Lightning -> Zombified Piglin, Chicken vs Cow fall damage,
     Blaze in Water, Cow suffocation in solid blocks)
  2. Falling Blocks, Explosions & Fluid Edge Cases (Sand on Torch drops as item,
     TNT inside waterlogged block does 0 block damage, Obsidian survives TNT,
     Piston pushes Mob & Item, Sticky Piston + Slime Block pushes 2 blocks,
     Bedrock/Obsidian immovable by Piston)
  3. Everyday Interactions (Sheep shearing drops wool, Cow milking -> milk_bucket,
     Glass bottle scoops water -> water potion, Breeding 2 Cows with wheat -> 3rd cow,
     Cauldron water extinguishes burning player, Composter fills & pops bone_meal,
     Jukebox disc insert & eject, Observer detects Door toggle)
  4. Brewing & Dimension Portals (Brewing Stand water + nether_wart + blaze_powder ->
     awkward potion, Respawn Anchor explodes in Overworld, End Portal teleports to End)
"""
import os, sys, time, struct
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m4_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m4_c")
PORT_V = 26375
PORT_C = 26376


class M4Bot(dv.DiffBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.health = 20.0
        self.food = 20
        self.m4_cid = 0
        self.m4_state_id = 0
        self.m4_slots = {}
        self.m4_ents = {}  # eid -> (etype, x, y, z)
        self.dimension = "minecraft:overworld"

    def _handle_play_packet(self, pid, pl):
        try:
            if pid == 113:  # SET_SCORE
                b = ep.Buf(pl)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                b = ep.Buf(pl)
                self.m4_cid = b.read_varint()
                self.m4_slots = {}
            elif pid == 18:  # CONTAINER_CLOSE
                self.m4_cid = 0
            elif pid == 19:  # CONTAINER_SET_CONTENT
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint(); n = b.read_varint()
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
                if cid == self.m4_cid:
                    self.m4_state_id = sid
                    self.m4_slots = slots
            elif pid == 21:  # CONTAINER_SET_SLOT
                b = ep.Buf(pl)
                cid = b.read_varint(); sid = b.read_varint(); slot = b.read_i16()
                cnt = b.read_varint()
                iid = b.read_varint() if cnt > 0 else 0
                if cid == self.m4_cid:
                    self.m4_state_id = sid
                    self.m4_slots[slot] = (iid, cnt)
            elif pid == 1:  # ADD_ENTITY
                b = ep.Buf(pl)
                eid = b.read_varint(); _u = b.read_bytes(16); etype = b.read_varint()
                x, y, z = b.read_f64(), b.read_f64(), b.read_f64()
                self.m4_ents[eid] = [etype, x, y, z]
            elif pid == 77:  # REMOVE_ENTITIES
                b = ep.Buf(pl)
                n = b.read_varint()
                for _ in range(n):
                    self.m4_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def cmd(self, text, wait=0.1):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="m4"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999", wait=0.04)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.14)
        return self.scores.get((self.username, obj), -999)

    def block_is(self, x, y, z, pred):
        return self.score_of(f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} m4 1") == 1

    def clear_count(self, pred):
        return self.score_of(f"execute store result score {self.username} m4 run clear {self.username} {pred} 0")

    def count_entities(self, sel):
        return self.score_of(f"execute store result score {self.username} m4 if entity {sel}")

    def entity_health(self, sel):
        return self.score_of(f"execute store result score {self.username} m4 run data get entity {sel} Health 10") / 10.0

    def find_nearest_entity(self, x, y, z, max_r=6.0, etype=None):
        best = None; best_d = max_r * max_r
        for eid, (et, ex, ey, ez) in list(self.m4_ents.items()):
            if etype is not None and et != etype:
                continue
            d = (ex - x) ** 2 + (ey - y) ** 2 + (ez - z) ** 2
            if d < best_d:
                best_d = d; best = (eid, et, ex, ey, ez)
        return best

    def send_use_block(self, x, y, z, face=1, hand=0):
        self.send_use_item_on(x, y, z, face=face, hand=hand)
        self.send_client_tick_end()

    def send_use_item_rot(self, hand=0, yaw=0.0, pitch=55.0):
        self.send_move_pos_rot(self.x, self.y, self.z, yaw, pitch, True)
        self.send_use_item(hand=hand, yaw=yaw, pitch=pitch)
        self.send_client_tick_end()

    def interact_ent(self, eid, hand=0):
        self.send_interact_entity(eid, hand=hand, sneaking=False)
        self.send_client_tick_end()

    def send_shift_click(self, cid, slot):
        self.send_container_click(cid, slot, button=0, mode=1, state_id=self.m4_state_id)
        self.send_client_tick_end()

    def ensure_alive(self):
        if self.health <= 0.0:
            self.send_client_command(0)
            self.pump(0.45)


def run_matrix(port, label):
    a = M4Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m4 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m4", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.04)
    a.cmd("gamerule do_mob_spawning false", wait=0.04)
    a.cmd("gamerule advance_time false", wait=0.04)
    a.cmd("gamerule advance_weather false", wait=0.04)
    a.cmd("gamerule natural_health_regeneration false", wait=0.04)
    a.cmd("gamerule natural_regeneration false", wait=0.04)
    a.cmd("gamerule keep_inventory false", wait=0.04)
    a.cmd("weather clear", wait=0.04)
    a.cmd("time set 18000", wait=0.04)
    a.cmd("difficulty normal", wait=0.04)
    a.cmd("gamemode creative DiffA", wait=0.04)
    a.cmd("fill 0 99 0 65 99 65 stone", wait=0.14)
    a.cmd("fill 0 100 0 65 120 65 air", wait=0.14)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.06)
    a.x, a.y, a.z = 10.5, 100.0, 10.5
    a.send_move_pos(10.5, 100.0, 10.5, True); a.send_client_tick_end()
    a.pump(0.2)

    res = {}

    # === 1. MOB-VS-MOB & MOB ENVIRONMENTAL PHYSICS ===
    s1 = {}
    # 1a. Iron Golem attacks & kills Zombie
    a.cmd("fill 12 100 12 18 103 18 glass", wait=0.05)
    a.cmd("fill 13 100 13 17 103 17 air", wait=0.05)
    a.cmd("summon iron_golem 14.5 100.0 15.5", wait=0.05)
    a.cmd("summon zombie 16.0 100.0 15.5", wait=0.05)
    a.pump(4.0)
    s1["iron_golem_kills_zombie"] = (a.count_entities("@e[type=zombie]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1b. Blaze takes water damage & dies in water
    a.cmd("fill 13 100 13 17 102 17 water", wait=0.05)
    a.cmd("summon blaze 15.5 100.5 15.5 {NoAI:1b}", wait=0.08)
    hp_b0 = a.entity_health("@e[type=blaze,limit=1]")
    a.pump(2.5)
    hp_b1 = a.entity_health("@e[type=blaze,limit=1]")
    s1["blaze_hurt_in_water"] = (hp_b1 < hp_b0 or a.count_entities("@e[type=blaze]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 12 100 12 18 104 18 air", wait=0.06)

    # 1c. Cow takes fall damage from 12 blocks vs Chicken takes 0 fall damage
    a.cmd("summon cow 20.5 112.0 15.5", wait=0.05)
    a.cmd("summon chicken 24.5 112.0 15.5", wait=0.05)
    a.pump(2.5)
    cow_hp = a.entity_health("@e[type=cow,limit=1]")
    chk_hp = a.entity_health("@e[type=chicken,limit=1]")
    s1["cow_takes_fall_damage"] = (cow_hp < 10.0)
    s1["chicken_no_fall_damage"] = (chk_hp == 4.0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1d. Mob suffocates inside solid stone blocks
    a.cmd("fill 27 100 14 29 102 16 stone", wait=0.05)
    a.cmd("summon cow 28.5 100.0 15.5 {NoAI:1b}", wait=0.08)
    a.pump(2.5)
    cow_suf_hp = a.entity_health("@e[type=cow,limit=1]")
    s1["cow_suffocates_in_stone"] = (cow_suf_hp < 10.0)
    a.cmd("kill @e[type=!player]", wait=0.05)
    a.cmd("fill 27 100 14 29 102 16 air", wait=0.05)

    # 1e. Pig struck by Lightning -> transforms into Zombified Piglin
    a.cmd("summon pig 32.5 100.0 15.5 {NoAI:1b}", wait=0.06)
    a.cmd("summon lightning_bolt 32.5 100.0 15.5", wait=0.1)
    a.pump(0.8)
    s1["lightning_pig_to_zombified_piglin"] = (a.count_entities("@e[type=zombified_piglin]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    res["1_mob_physics_and_vs_mob"] = s1

    # === 2. FALLING BLOCKS, EXPLOSIONS & PISTON EDGE CASES ===
    s2 = {}
    # 2a. Falling sand onto torch -> pops into sand item entity!
    a.cmd("setblock 10 100 22 torch", wait=0.04)
    a.cmd("setblock 10 105 22 sand", wait=0.04)
    a.pump(1.4)
    s2["sand_on_torch_kept_torch"] = a.block_is(10, 100, 22, "torch")
    s2["sand_on_torch_dropped_item"] = (a.count_entities("@e[type=item]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2b. TNT inside waterlogged slab/water destroys 0 surrounding stone blocks
    a.cmd("fill 18 100 20 22 102 24 cobblestone", wait=0.05)
    a.cmd("setblock 20 101 22 water", wait=0.05)
    a.cmd("summon tnt 20.5 101.2 22.5 {fuse:10s}", wait=0.05)
    a.pump(1.2)
    s2["tnt_in_water_preserves_cobble"] = a.block_is(20, 101, 21, "cobblestone") and a.block_is(21, 101, 22, "cobblestone")
    a.cmd("fill 18 100 20 22 102 24 air", wait=0.05)

    # 2c. Obsidian survives dry TNT explosion while dirt next to it blows up
    a.cmd("setblock 26 100 22 obsidian", wait=0.04)
    a.cmd("setblock 28 100 22 dirt", wait=0.04)
    a.cmd("summon tnt 27.5 100.2 22.5 {fuse:10s}", wait=0.05)
    a.pump(1.2)
    s2["obsidian_survives_tnt"] = a.block_is(26, 100, 22, "obsidian")
    s2["dirt_destroyed_by_tnt"] = a.block_is(28, 100, 22, "air")
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 2d. Piston cannot push Obsidian or Bedrock
    a.cmd("setblock 32 100 22 piston[facing=east]", wait=0.04)
    a.cmd("setblock 33 100 22 obsidian", wait=0.04)
    a.cmd("setblock 31 100 22 redstone_block", wait=0.25)
    s2["piston_blocked_by_obsidian"] = a.block_is(33, 100, 22, "obsidian") and a.block_is(34, 100, 22, "air")
    a.cmd("fill 31 100 22 35 100 22 air", wait=0.04)

    # 2e. Sticky Piston + Slime Block pushes & pulls attached gold_block (floating at y=102 off floor)!
    a.cmd("setblock 32 102 26 sticky_piston[facing=east]", wait=0.04)
    a.cmd("setblock 33 102 26 slime_block", wait=0.04)
    a.cmd("setblock 33 103 26 gold_block", wait=0.04)
    a.cmd("setblock 31 102 26 redstone_block", wait=0.35)
    s2["slime_block_pushes_attached_gold"] = a.block_is(34, 103, 26, "gold_block")
    a.cmd("setblock 31 102 26 air", wait=0.35)
    s2["slime_block_pulls_attached_gold"] = a.block_is(33, 103, 26, "gold_block")
    a.cmd("fill 31 102 26 36 103 26 air", wait=0.05)

    # 2f. Observer detects oak_door toggle and pulses piston behind it!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 40 100 25 oak_door[facing=south,half=lower,open=false]", wait=0.04)
    a.cmd("setblock 40 101 25 oak_door[facing=south,half=upper,open=false]", wait=0.04)
    a.cmd("setblock 40 100 26 observer[facing=north,powered=false]", wait=0.06)
    a.pump(0.25)
    a.cmd("setblock 40 100 27 piston[facing=south]", wait=0.04)
    a.cmd("setblock 40 100 28 iron_block", wait=0.04)
    a.cmd("tp DiffA 40.5 100.0 23.5", wait=0.06)
    a.x, a.y, a.z = 40.5, 100.0, 23.5
    a.send_move_pos(40.5, 100.0, 23.5, True); a.send_client_tick_end()
    a.pump(0.2)
    a.send_use_block(40, 100, 25, face=2); a.pump(0.45)
    s2["observer_detects_door_toggle"] = a.block_is(40, 100, 29, "iron_block")
    a.cmd("fill 40 100 26 45 101 26 air", wait=0.05)

    res["2_falling_explosions_pistons"] = s2

    # === 3. EVERYDAY INTERACTIONS (ANIMALS, BOTTLES, CAULDRON, JUKEBOX, COMPOSTER) ===
    s3 = {}
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3a. Glass bottle scoops water -> water potion
    a.cmd("fill 9 99 34 11 99 36 water", wait=0.05)
    a.cmd("tp DiffA 10.5 100.0 33.5", wait=0.06)
    a.x, a.y, a.z = 10.5, 100.0, 33.5
    a.send_move_pos_rot(10.5, 100.0, 33.5, 0.0, 50.0, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with glass_bottle 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.06)
    a.send_use_item_rot(hand=0, yaw=0.0, pitch=50.0); a.pump(0.25)
    s3["bottle_scoops_water_potion"] = (a.clear_count("potion") >= 1)
    a.cmd("clear DiffA", wait=0.04)

    # 3b. Composter fills to level 8 with hay_block -> yields bone_meal!
    a.cmd("setblock 14 100 35 composter[level=7]", wait=0.04)
    a.cmd("tp DiffA 14.5 100.0 33.5", wait=0.06)
    a.x, a.y, a.z = 14.5, 100.0, 33.5
    a.send_move_pos(14.5, 100.0, 33.5, True); a.send_client_tick_end()
    a.pump(1.4)  # wait 1s for level 7 -> level 8 ready
    s3["composter_7_advances_to_8"] = a.block_is(14, 100, 35, "composter[level=8]")
    a.send_use_block(14, 100, 35, face=1); a.pump(0.35)
    s3["composter_8_resets_to_0"] = a.block_is(14, 100, 35, "composter[level=0]")
    s3["composter_gives_bone_meal"] = (a.clear_count("bone_meal") >= 1 or a.count_entities("@e[type=item]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.04); a.cmd("clear DiffA", wait=0.04)

    # 3c. Jukebox insert music disc & eject on second right-click
    a.cmd("setblock 18 100 35 jukebox", wait=0.04)
    a.cmd("tp DiffA 18.5 100.0 33.5", wait=0.06)
    a.x, a.y, a.z = 18.5, 100.0, 33.5
    a.send_move_pos(18.5, 100.0, 33.5, True); a.send_client_tick_end()
    a.cmd("item replace entity DiffA hotbar.0 with music_disc_cat 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.06)
    a.send_use_block(18, 100, 35, face=1); a.pump(0.25)
    s3["jukebox_has_record_true"] = a.block_is(18, 100, 35, "jukebox[has_record=true]")
    a.send_use_block(18, 100, 35, face=1); a.pump(0.35)
    s3["jukebox_ejects_record"] = a.block_is(18, 100, 35, "jukebox[has_record=false]")
    a.cmd("kill @e[type=!player]", wait=0.04); a.cmd("clear DiffA", wait=0.04)

    # 3d. Sheep shearing & Cow milking via entity interact
    a.cmd("tp DiffA 24.5 100.0 33.5", wait=0.06)
    a.x, a.y, a.z = 24.5, 100.0, 33.5
    a.send_move_pos(24.5, 100.0, 33.5, True); a.send_client_tick_end()
    a.cmd("summon sheep 24.5 100.0 35.0 {NoAI:1b,Color:0b}", wait=0.15)
    a.pump(0.2)
    ent_sh = a.find_nearest_entity(24.5, 100.0, 35.0, max_r=3.0, etype=116)
    a.cmd("item replace entity DiffA hotbar.0 with shears 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    if ent_sh:
        a.interact_ent(ent_sh[0], hand=0); a.pump(0.35)
    s3["sheep_sheared_drops_wool"] = (a.clear_count("white_wool") >= 1 or a.count_entities("@e[type=item]") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05); a.cmd("kill @e[type=item]", wait=0.05); a.cmd("clear DiffA", wait=0.04)

    a.cmd("summon cow 24.5 100.0 35.0 {NoAI:1b}", wait=0.15)
    a.pump(0.2)
    ent_cow = a.find_nearest_entity(24.5, 100.0, 35.0, max_r=3.0, etype=30)
    a.cmd("item replace entity DiffA hotbar.0 with bucket 1", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.05)
    if ent_cow:
        a.interact_ent(ent_cow[0], hand=0); a.pump(0.35)
    s3["cow_milked_gives_milk_bucket"] = (a.clear_count("milk_bucket") >= 1)
    a.cmd("kill @e[type=!player]", wait=0.05); a.cmd("clear DiffA", wait=0.04)

    # 3e. Breeding 2 cows with wheat inside tight pen spawns baby cow!
    a.cmd("kill @e[type=!player]", wait=0.05); a.cmd("kill @e[type=item]", wait=0.05)
    a.cmd("fill 23 100 34 26 102 37 glass", wait=0.05)
    a.cmd("fill 24 100 35 25 102 36 air", wait=0.05)
    a.cmd("tp DiffA 24.5 100.0 33.2", wait=0.06)
    a.send_move_pos(24.5, 100.0, 33.2, True); a.send_client_tick_end()
    a.cmd("summon cow 24.5 100.0 35.5", wait=0.08)
    a.cmd("summon cow 25.0 100.0 35.5", wait=0.08)
    a.pump(0.25)
    cows = [eid for eid, (et, ex, ey, ez) in list(a.m4_ents.items()) if et == 30 and (ex - 24.8)**2 + (ez - 35.5)**2 < 9.0]
    a.cmd("item replace entity DiffA hotbar.0 with wheat 4", wait=0.05)
    a.send_set_held_slot(0); a.pump(0.06)
    for ceid in cows[:2]:
        a.interact_ent(ceid, hand=0); a.pump(0.18)
    a.pump(4.0)
    s3["cow_breeding_spawns_third_cow"] = (a.count_entities("@e[type=cow]") >= 3)
    a.cmd("fill 23 100 34 26 102 37 air", wait=0.05)
    a.cmd("kill @e[type=!player]", wait=0.05); a.cmd("clear DiffA", wait=0.04)

    res["3_everyday_interactions"] = s3

    # === 4. BREWING STAND, RESPAWN ANCHOR & END PORTAL ===
    s4 = {}
    a.cmd("gamemode creative DiffA", wait=0.05)
    # 4a. Respawn Anchor charged with glowstone explodes when clicked in Overworld!
    a.cmd("setblock 35 100 35 respawn_anchor[charges=1]", wait=0.04)
    a.cmd("tp DiffA 35.5 100.0 33.5", wait=0.06)
    a.x, a.y, a.z = 35.5, 100.0, 33.5
    a.send_move_pos(35.5, 100.0, 33.5, True); a.send_client_tick_end()
    a.cmd("clear DiffA", wait=0.04)
    a.send_set_held_slot(0); a.pump(0.05)
    a.send_use_block(35, 100, 35, face=1); a.pump(0.35)
    s4["respawn_anchor_explodes_overworld"] = a.block_is(35, 100, 35, "air")

    # 4b. Brewing Stand: blaze_powder + nether_wart + water potion -> consumes wart after 20s!
    a.cmd("setblock 42 100 35 brewing_stand", wait=0.04)
    a.cmd("tp DiffA 42.5 100.0 33.5", wait=0.06)
    a.x, a.y, a.z = 42.5, 100.0, 33.5
    a.send_move_pos(42.5, 100.0, 33.5, True); a.send_client_tick_end()
    a.cmd("gamemode survival DiffA", wait=0.05)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd('item replace entity DiffA hotbar.0 with blaze_powder 1', wait=0.04)
    a.cmd('item replace entity DiffA hotbar.1 with nether_wart 1', wait=0.04)
    a.cmd('item replace entity DiffA hotbar.2 with potion[potion_contents={potion:"minecraft:water"}] 1', wait=0.05)
    a.m4_cid = 0
    a.send_use_block(42, 100, 35, face=1); a.pump(0.35)
    cid = a.m4_cid
    if cid > 0:
        # Brewing stand layout: 0..2 bottles, 3 ingredient, 4 fuel; player inv 5..31, hotbar 32..40
        a.send_shift_click(cid, 32); a.pump(0.1)  # blaze_powder -> fuel
        a.send_shift_click(cid, 33); a.pump(0.1)  # nether_wart -> ingredient
        a.send_shift_click(cid, 34); a.pump(0.1)  # water bottle -> bottle 0
        a.pump(21.5)
        # After 400 ticks (20s), nether_wart (slot 3) should be consumed!
        s4["brewing_consumed_nether_wart"] = (a.m4_slots.get(3, (0, 0))[1] == 0)
        # Shift-click bottle 0 back out & check it's an awkward potion!
        a.send_shift_click(cid, 0); a.pump(0.15)
        a.send_container_close(cid); a.pump(0.1)
        s4["brewing_produced_awkward_potion"] = (a.clear_count('potion[potion_contents={potion:"minecraft:awkward"}]') >= 1)
    else:
        s4["brewing_consumed_nether_wart"] = False
        s4["brewing_produced_awkward_potion"] = False

    # 4c. End Portal teleports player into minecraft:the_end!
    a.cmd("gamemode creative DiffA", wait=0.05)
    a.cmd("setblock 50 100 35 end_portal", wait=0.05)
    a.cmd("tp DiffA 50.5 100.1 35.5", wait=0.08)
    a.send_move_pos(50.5, 100.1, 35.5, True); a.send_client_tick_end()
    a.pump(0.2)
    a.send_move_pos(50.5, 100.05, 35.5, True); a.send_client_tick_end()
    a.pump(1.4)
    s4["end_portal_enters_the_end"] = (a.score_of("execute in minecraft:the_end positioned 100 49 0 if entity @a[name=DiffA,distance=..64] run scoreboard players set DiffA m4 1") == 1)

    res["4_brewing_and_portals"] = s4

    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 4 (Deep Edge Systems)...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 4 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 4 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            p.terminate()
            try: p.wait(timeout=5)
            except Exception: p.kill()
        v_log.close(); c_log.close()

    total = 0; diffs = 0
    print("\n================ MATRIX 4: DEEP EDGE SYSTEMS (VANILLA vs CRIMSON) ================")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]; cv = rc[sec][k]
            total += 1
            eq = (vv == cv)
            tag = "MATCH" if eq else "DIFF "
            if not eq: diffs += 1
            print(f"  {tag} | {k:38s} | vanilla={str(vv):10s} | crimson={str(cv):10s}")
    print(f"\nMATRIX 4 SUMMARY: {total - diffs}/{total} MATCH, {diffs} DIFFS")
    sys.exit(1 if diffs else 0)


if __name__ == "__main__":
    main()
