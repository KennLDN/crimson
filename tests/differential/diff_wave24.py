#!/usr/bin/env python3
"""
Wave 24 Differential Parity Oracle: Official Vanilla 26.4.1 vs Crimson.
Tests 12 deep World/Container/Redstone/Mob/Dimension mechanics head-to-head:
  W24_01: Dispenser mechanics (water_bucket place & scoop, bone_meal grows wheat, tnt ignite, arrow hits zombie)
  W24_02: Beacon pyramid (3x3 iron_block + beacon + iron_ingot payment -> Speed effect applied)
  W24_03: Shulker Box place, store diamond 5, mine in Survival, re-place elsewhere -> diamond 5 persists!
  W24_04: Note Block right-click increments note=0->1->2 & lever powers note_block[powered=true]
  W24_05: Daylight Detector noon power > 10, midnight power == 0, inverted midnight power > 10
  W24_06: Ender Chest per-player personal storage (DiffA deposits at EC1 -> reads at EC2; DiffB sees empty)
  W24_07: Nether Respawn Anchor glowstone charging (0->4) & Red Bed Nether explosion!
  W24_08: End Crystal punched -> massive explosion breaks dirt & chains to adjacent End Crystal!
  W24_09: Live breeding for Sheep (wheat), Pig (carrot), Chicken (wheat_seeds) -> +1 baby each!
  W24_10: Flint & Steel ignites TNT block (no fire left, dirt destroyed) & lights Candle (lit=true)
  W24_11: Cactus hurts player & breaks when solid block placed adjacent; Magma hurts standing, 0 dmg sneaking
  W24_12: Stonecutter live UI crafts stone -> stone_bricks / slabs via ContainerButtonClick (pid 17)
"""
import math, os, shutil, struct, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/wave24_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/wave24_c")
PORT_V = 26381
PORT_C = 26382


class W24Bot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
        self.effects = {}
        self.peer = None

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        if pid == 113:  # SET_SCORE
            try:
                b = ep.Buf(payload)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            except Exception:
                pass
        elif pid == 136:  # UPDATE_MOB_EFFECT
            try:
                b = ep.Buf(payload)
                eid = b.read_varint()
                eff_id = b.read_varint()
                amp = b.read_varint()
                dur = b.read_varint()
                if eid == self.eid:
                    self.effects[eff_id] = (amp, dur)
            except Exception:
                pass
        elif pid == 80:  # REMOVE_MOB_EFFECT
            try:
                b = ep.Buf(payload)
                eid = b.read_varint()
                eff_id = b.read_varint()
                if eid == self.eid:
                    self.effects.pop(eff_id, None)
            except Exception:
                pass

    def _vi(self, v):
        out = bytearray()
        v &= 0xFFFFFFFF
        while True:
            b = v & 0x7F; v >>= 7
            out.append(b | (0x80 if v else 0))
            if not v: break
        return bytes(out)

    def send_container_button_click(self, cid, btn):
        self.send_raw_packet(self._vi(17) + self._vi(cid) + self._vi(btn))

    def send_set_beacon(self, primary_eff=None, secondary_eff=None):
        p = (b"\x01" + self._vi(primary_eff)) if primary_eff is not None else b"\x00"
        s = (b"\x01" + self._vi(secondary_eff)) if secondary_eff is not None else b"\x00"
        self.send_raw_packet(self._vi(53) + p + s)

    def send_shift(self, shift=False):
        self.send_player_input(0x20 if shift else 0x00)

    def send_interact(self, eid, hand=0):
        self.send_raw_packet(self._vi(26) + self._vi(eid) + self._vi(hand) + b"\x00\x00")

    def cmd(self, text, wait=0.14):
        self.send_command(text)
        if self.peer is not None:
            end = time.monotonic() + wait
            while time.monotonic() < end:
                self.pump(0.04)
                self.peer.pump(0.04)
        else:
            self.pump(wait)

    def score_of(self, cmd_str, obj="w24"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.06)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def clear_count(self, item_pred, who=None):
        who = who or self.username
        return self.score_of(f"execute store result score {self.username} w24 run clear {who} {item_pred} 0")

    def block_is(self, x, y, z, block_pred):
        return self.score_of(f"execute if block {x} {y} {z} {block_pred} run scoreboard players set {self.username} w24 1") == 1

    def count_entities(self, selector):
        return self.score_of(f"execute store result score {self.username} w24 if entity {selector}")

    def find_eids_near(self, tx, ty, tz, r=6.0, exclude_eids=()):
        out = []
        for eid, ed in self.entities.items():
            if eid == self.eid or eid in exclude_eids:
                continue
            d2 = (ed.get("x", 0) - tx) ** 2 + (ed.get("y", 0) - ty) ** 2 + (ed.get("z", 0) - tz) ** 2
            if d2 <= r * r:
                out.append((d2, eid))
        out.sort()
        return [eid for _, eid in out]


def pump_both(a, b, dur):
    end = time.monotonic() + dur
    while time.monotonic() < end:
        a.pump(0.04)
        b.pump(0.04)


def mine_block(a, b, x, y, z, dur=0.8):
    a.send_player_action(0, x, y, z, 1)  # START_DESTROY_BLOCK
    pump_both(a, b, dur)
    a.send_player_action(3, x, y, z, 1)  # STOP_DESTROY_BLOCK (MC 26.4.1 ordinal 3)
    pump_both(a, b, 0.25)


def run_suite(name, port):
    a = W24Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    b = W24Bot("DiffB", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    a.peer = b
    pump_both(a, b, 1.5)

    a.cmd("scoreboard objectives add w24 dummy")
    a.cmd("scoreboard objectives setdisplay sidebar w24")
    a.cmd("gamerule keep_inventory true")
    a.cmd("gamerule natural_health_regeneration false")
    a.cmd("gamerule spawn_mobs false")
    a.cmd("difficulty normal")
    a.cmd("time set 6000")
    a.cmd("weather clear")
    a.cmd("fill -5 99 -5 55 99 55 stone")
    a.cmd("fill -5 100 -5 55 120 55 air")
    a.cmd("gamemode survival DiffA")
    a.cmd("gamemode survival DiffB")
    pump_both(a, b, 0.3)

    res = {}

    # --- W24_01: Dispenser (water_bucket place & scoop, bone_meal grows wheat, tnt ignite, arrow hits zombie) ---
    a.cmd("tp DiffA 4.5 100.0 2.5", wait=0.15)
    # 1a: Water bucket place & scoop
    a.cmd("setblock 3 100 6 stone"); a.cmd("setblock 5 100 6 stone"); a.cmd("setblock 4 100 7 stone")
    a.cmd("setblock 4 100 5 dispenser[facing=south]")
    a.cmd("item replace block 4 100 5 container.0 with water_bucket 1")
    a.cmd("setblock 4 100 4 redstone_block")
    pump_both(a, b, 0.45)
    water_placed = a.block_is(4, 100, 6, "water")
    a.cmd("setblock 4 100 4 air")
    pump_both(a, b, 0.25)
    a.cmd("setblock 4 100 4 redstone_block")
    pump_both(a, b, 0.45)
    water_scooped = a.block_is(4, 100, 6, "air")
    a.cmd("setblock 4 100 4 air")
    # 1b: Bone meal grows wheat
    a.cmd("setblock 8 99 6 farmland[moisture=7]")
    a.cmd("setblock 8 100 6 wheat[age=0]")
    a.cmd("setblock 8 100 5 dispenser[facing=south]")
    a.cmd("item replace block 8 100 5 container.0 with bone_meal 1")
    a.cmd("setblock 8 100 4 redstone_block")
    pump_both(a, b, 0.45)
    wheat_grew = not a.block_is(8, 100, 6, "wheat[age=0]")
    a.cmd("setblock 8 100 4 air")
    # 1c: TNT dispense & explode dirt
    a.cmd("setblock 12 100 5 dispenser[facing=south]")
    a.cmd("setblock 12 100 7 dirt")
    a.cmd("item replace block 12 100 5 container.0 with tnt 1")
    a.cmd("setblock 12 100 4 redstone_block")
    pump_both(a, b, 4.6)  # 80 ticks = 4.0s fuse
    tnt_blew_dirt = a.block_is(12, 100, 7, "air")
    a.cmd("setblock 12 100 4 air")
    # 1d: Arrow dispense hits zombie
    a.cmd("setblock 16 100 5 dispenser[facing=south]")
    a.cmd("item replace block 16 100 5 container.0 with arrow 1")
    before_z = set(a.entities.keys())
    a.cmd("summon zombie 16.5 100.0 7.5 {NoAI:1b}", wait=0.25)
    a.cmd("setblock 16 102 7 stone")
    z_list = a.find_eids_near(16.5, 100.0, 7.5, r=3.0, exclude_eids=before_z)
    z_eid = z_list[0] if z_list else None
    hp0 = a.entity_meta.get(z_eid, {}).get(9, 20.0) if z_eid else 20.0
    a.cmd("setblock 16 100 4 redstone_block")
    pump_both(a, b, 0.6)
    hp1 = a.entity_meta.get(z_eid, {}).get(9, 20.0) if z_eid else 20.0
    a.cmd("kill @e[type=zombie]", wait=0.1)
    res["W24_01_dispenser_mechanics"] = {
        "water_placed": water_placed, "water_scooped": water_scooped,
        "wheat_grew": wheat_grew, "tnt_blew_dirt": tnt_blew_dirt,
        "arrow_hit_zombie": hp1 < hp0,
    }

    # --- W24_02: Beacon pyramid 3x3 iron_block + iron_ingot payment -> Speed effect ---
    a.cmd("tp DiffA 24.5 100.0 2.5", wait=0.15)
    a.cmd("effect clear DiffA")
    a.cmd("clear DiffA")
    a.cmd("give DiffA iron_ingot 1")
    a.cmd("fill 23 100 5 25 100 7 iron_block")
    a.cmd("setblock 24 101 6 beacon")
    pump_both(a, b, 4.2)  # let BeaconBlockEntity run 80-tick pyramid scan!
    a.effects.clear()
    a.open_cid = 0
    a.send_use_item_on(24, 101, 6, face=1, hand=0)
    a.pump(0.4, stop_fn=lambda: a.open_cid > 0)
    beacon_opened = a.open_cid > 0
    if a.open_cid > 0:
        # Beacon container: slot 0 = payment slot; hotbar slot 0 = slot 28 (1 + 27 = 28)
        # Pick up iron_ingot (mode=0, btn=0) and place in slot 0 (mode=0, btn=0)!
        a.send_container_click(a.open_cid, 28, button=0, mode=0, state_id=0)
        pump_both(a, b, 0.15)
        a.send_container_click(a.open_cid, 0, button=0, mode=0, state_id=0)
        pump_both(a, b, 0.2)
        a.send_set_beacon(primary_eff=0, secondary_eff=None)  # 0 = minecraft:speed
        pump_both(a, b, 0.25)
        a.send_container_close(a.open_cid)
    pump_both(a, b, 4.5)  # Beacon ticks every 80 ticks (4.0s)
    got_speed = (0 in a.effects)
    ingot_paid = (a.clear_count("iron_ingot") == 0)
    a.cmd("setblock 24 101 6 air")
    a.cmd("effect clear DiffA")
    res["W24_02_beacon_pyramid_effects"] = {
        "opened": beacon_opened, "ingot_consumed": ingot_paid, "got_speed_effect": got_speed,
    }

    # --- W24_03: Shulker Box store diamond 5 -> mine in Survival -> re-place -> diamond 5 persists! ---
    a.cmd("tp DiffA 32.5 100.0 2.5", wait=0.15)
    a.cmd("kill @e[type=item]", wait=0.1)
    a.cmd("clear DiffA")
    a.cmd("give DiffA diamond_pickaxe 1")
    a.cmd("give DiffA diamond 5")
    a.cmd("setblock 32 100 4 shulker_box")
    pump_both(a, b, 0.2)
    a.open_cid = 0
    a.send_use_item_on(32, 100, 4, face=1, hand=0)
    a.pump(0.4, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        # Shulker box: slots 0..26, player inv 27..53, hotbar 54..62 (hotbar 1 = slot 55 = diamond 5)
        a.send_container_click(a.open_cid, 55, button=0, mode=1, state_id=0)
        pump_both(a, b, 0.2)
        a.send_container_close(a.open_cid)
        pump_both(a, b, 0.2)
    a.send_set_held_slot(0)  # diamond_pickaxe
    pump_both(a, b, 0.15)
    mine_block(a, b, 32, 100, 4, dur=0.9)
    a.cmd("tp DiffA 32.5 100.0 4.5", wait=0.45)  # pick up dropped shulker_box
    got_shulker = (a.clear_count("shulker_box") == 1)
    # Place shulker box at (34, 100, 4) from hotbar slot 1 (since diamond 5 left slot 1 empty!)
    a.cmd("tp DiffA 34.5 100.0 2.5", wait=0.15)
    a.send_set_held_slot(1)
    pump_both(a, b, 0.15)
    a.send_use_item_on(34, 99, 4, face=1, hand=0)
    pump_both(a, b, 0.3)
    placed_shulker = a.block_is(34, 100, 4, "shulker_box")
    # Open re-placed shulker box and shift-click slot 0 out!
    a.open_cid = 0
    a.send_use_item_on(34, 100, 4, face=1, hand=0)
    a.pump(0.4, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        a.send_container_click(a.open_cid, 0, button=0, mode=1, state_id=0)
        pump_both(a, b, 0.2)
        a.send_container_close(a.open_cid)
        pump_both(a, b, 0.2)
    diamonds_persisted = (a.clear_count("diamond") == 5)
    res["W24_03_shulker_box_place_mine_persist"] = {
        "dropped_shulker": got_shulker, "re_placed": placed_shulker, "diamonds_persisted": diamonds_persisted,
    }

    # --- W24_04: Note Block pitch increment + redstone power ---
    a.cmd("tp DiffA 40.5 100.0 2.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("setblock 40 100 4 note_block[note=0,powered=false]")
    a.cmd("setblock 41 100 4 lever[face=floor,facing=north,powered=false]")
    pump_both(a, b, 0.15)
    a.send_use_item_on(40, 100, 4, face=1, hand=0)
    pump_both(a, b, 0.2)
    note1 = a.block_is(40, 100, 4, "note_block[note=1]")
    a.send_use_item_on(40, 100, 4, face=1, hand=0)
    pump_both(a, b, 0.2)
    note2 = a.block_is(40, 100, 4, "note_block[note=2]")
    a.send_use_item_on(41, 100, 4, face=1, hand=0)  # flip lever on
    pump_both(a, b, 0.25)
    nb_powered = a.block_is(40, 100, 4, "note_block[powered=true]")
    res["W24_04_note_block_pitch_and_redstone"] = {"note_1": note1, "note_2": note2, "powered": nb_powered}

    # --- W24_05: Daylight Detector noon vs midnight vs inverted ---
    a.cmd("tp DiffA 4.5 100.0 14.5", wait=0.15)
    a.cmd("setblock 4 100 16 daylight_detector[inverted=false]")
    a.cmd("time set 6000")
    pump_both(a, b, 1.3)  # ticks every 20t (1.0s)
    noon_high = (not a.block_is(4, 100, 16, "daylight_detector[power=0]")) and (not a.block_is(4, 100, 16, "daylight_detector[power=1]"))
    a.cmd("time set 18000")
    pump_both(a, b, 1.3)
    night_zero = a.block_is(4, 100, 16, "daylight_detector[power=0]")
    a.send_use_item_on(4, 100, 16, face=1, hand=0)  # invert!
    pump_both(a, b, 1.3)
    inv_night_high = a.block_is(4, 100, 16, "daylight_detector[inverted=true]") and (not a.block_is(4, 100, 16, "daylight_detector[power=0]"))
    a.cmd("time set 6000")
    a.cmd("kill @e[type=!player]", wait=0.1)
    res["W24_05_daylight_detector"] = {"noon_high": noon_high, "night_zero": night_zero, "inv_night_high": inv_night_high}

    # --- W24_06: Ender Chest per-player personal storage ---
    a.cmd("tp DiffA 12.5 100.0 14.5", wait=0.15)
    a.cmd("tp DiffB 16.5 100.0 14.5", wait=0.15)
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("give DiffA diamond 7")
    a.cmd("setblock 12 100 16 ender_chest")
    a.cmd("setblock 16 100 16 ender_chest")
    pump_both(a, b, 0.2)
    a.open_cid = 0
    a.send_use_item_on(12, 100, 16, face=1, hand=0)
    a.pump(0.4, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        a.send_container_click(a.open_cid, 54, button=0, mode=1, state_id=0)  # hotbar 0 -> EC
        pump_both(a, b, 0.2)
        a.send_container_close(a.open_cid)
        pump_both(a, b, 0.2)
    # DiffB opens EC2 -> tries to take slot 0 -> should get 0 diamonds!
    b.open_cid = 0
    b.send_use_item_on(16, 100, 16, face=1, hand=0)
    b.pump(0.4, stop_fn=lambda: b.open_cid > 0)
    if b.open_cid > 0:
        b.send_container_click(b.open_cid, 0, button=0, mode=1, state_id=0)
        pump_both(a, b, 0.2)
        b.send_container_close(b.open_cid)
        pump_both(a, b, 0.2)
    b_saw_empty = (a.clear_count("diamond", who="DiffB") == 0)
    # DiffA walks to EC2 -> retrieves diamond 7!
    a.cmd("tp DiffA 16.5 100.0 14.5", wait=0.15)
    a.open_cid = 0
    a.send_use_item_on(16, 100, 16, face=1, hand=0)
    a.pump(0.4, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        a.send_container_click(a.open_cid, 0, button=0, mode=1, state_id=0)
        pump_both(a, b, 0.2)
        a.send_container_close(a.open_cid)
        pump_both(a, b, 0.2)
    a_got_7 = (a.clear_count("diamond", who="DiffA") == 7)
    res["W24_06_ender_chest_personal"] = {"b_saw_empty": b_saw_empty, "a_retrieved_7_from_ec2": a_got_7}

    # --- W24_07: End Crystal punch explosion & chain detonation ---
    a.cmd("tp DiffA 24.5 100.0 14.5", wait=0.15)
    a.cmd("effect give DiffA resistance 5 4", wait=0.1)
    a.cmd("setblock 24 99 17 obsidian")
    a.cmd("setblock 26 99 17 obsidian")
    a.cmd("setblock 27 100 17 dirt")
    before_ec = set(a.entities.keys())
    a.cmd("summon end_crystal 24.5 100.0 17.5", wait=0.2)
    a.cmd("summon end_crystal 26.5 100.0 17.5", wait=0.2)
    ecs = a.find_eids_near(24.5, 100.0, 17.5, r=2.0, exclude_eids=before_ec)
    if ecs:
        a.send_attack(ecs[0])
    pump_both(a, b, 0.8)
    ec_left = a.count_entities("@e[type=end_crystal]")
    dirt_blasted = a.block_is(27, 100, 17, "air")
    a.cmd("effect clear DiffA")
    res["W24_07_end_crystal_chain"] = {"all_crystals_detonated": ec_left == 0, "dirt_blasted": dirt_blasted}

    # --- W24_08: Mob breeding (Sheep+wheat, Pig+carrot, Chicken+wheat_seeds) ---
    # Fence pen 35..38 x 16..18 built BEFORE tp (no ceiling!)
    a.cmd("fill 34 100 15 39 100 19 oak_fence")
    a.cmd("fill 35 100 16 38 100 18 air")
    a.cmd("tp DiffA 36.5 100.0 16.0", wait=0.2)
    a.cmd("kill @e[type=sheep]", wait=0.08); a.cmd("kill @e[type=pig]", wait=0.08); a.cmd("kill @e[type=chicken]", wait=0.08)
    a.cmd("clear DiffA")
    a.cmd("give DiffA wheat 4"); a.cmd("give DiffA carrot 4"); a.cmd("give DiffA wheat_seeds 4")
    before_m = set(a.entities.keys())
    a.cmd("summon sheep 36.5 100.0 17.0"); a.cmd("summon sheep 36.7 100.0 17.0")
    pump_both(a, b, 0.25)
    sheeps = a.find_eids_near(36.5, 100.0, 17.0, r=4.0, exclude_eids=before_m)
    a.send_set_held_slot(0)  # wheat
    pump_both(a, b, 0.15)
    for sid in sheeps[:2]:
        a.send_interact(sid, hand=0)
        pump_both(a, b, 0.15)
    pump_both(a, b, 3.2)
    sheep_bred = (a.count_entities("@e[type=sheep]") >= 3)
    a.cmd("kill @e[type=sheep]", wait=0.1)

    before_m = set(a.entities.keys())
    a.cmd("summon pig 36.5 100.0 17.0"); a.cmd("summon pig 36.7 100.0 17.0")
    pump_both(a, b, 0.25)
    pigs = a.find_eids_near(36.5, 100.0, 17.0, r=4.0, exclude_eids=before_m)
    a.send_set_held_slot(1)  # carrot
    pump_both(a, b, 0.15)
    for pid_m in pigs[:2]:
        a.send_interact(pid_m, hand=0)
        pump_both(a, b, 0.15)
    pump_both(a, b, 3.2)
    pig_bred = (a.count_entities("@e[type=pig]") >= 3)
    a.cmd("kill @e[type=pig]", wait=0.1)

    before_m = set(a.entities.keys())
    a.cmd("summon chicken 36.5 100.0 17.0"); a.cmd("summon chicken 36.7 100.0 17.0")
    pump_both(a, b, 0.25)
    chicks = a.find_eids_near(36.5, 100.0, 17.0, r=4.0, exclude_eids=before_m)
    a.send_set_held_slot(2)  # wheat_seeds
    pump_both(a, b, 0.15)
    for cid_m in chicks[:2]:
        a.send_interact(cid_m, hand=0)
        pump_both(a, b, 0.15)
    pump_both(a, b, 3.2)
    chicken_bred = (a.count_entities("@e[type=chicken]") >= 3)
    a.cmd("kill @e[type=chicken]", wait=0.1)
    res["W24_08_mob_breeding_animals"] = {"sheep_bred": sheep_bred, "pig_bred": pig_bred, "chicken_bred": chicken_bred}

    # --- W24_09: Flint & Steel ignites TNT block & lights Candle ---
    a.cmd("tp DiffA 4.5 100.0 24.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA flint_and_steel 1")
    a.send_set_held_slot(0)
    a.cmd("setblock 4 100 27 tnt")
    a.cmd("setblock 5 100 27 dirt")
    a.cmd("setblock 7 100 27 candle[lit=false]")
    pump_both(a, b, 0.2)
    a.send_use_item_on(7, 100, 27, face=1, hand=0)
    pump_both(a, b, 0.25)
    candle_lit = a.block_is(7, 100, 27, "candle[lit=true]")
    a.send_use_item_on(4, 100, 27, face=1, hand=0)
    pump_both(a, b, 0.25)
    tnt_primed = a.block_is(4, 100, 27, "air")
    a.cmd("tp DiffA 12.5 100.0 24.5", wait=0.15)  # step safely away from TNT!
    pump_both(a, b, 4.4)
    tnt_broke_dirt = a.block_is(5, 100, 27, "air")
    res["W24_09_flint_tnt_candle"] = {"candle_lit": candle_lit, "tnt_primed": tnt_primed, "tnt_broke_dirt": tnt_broke_dirt}

    # --- W24_10: Cactus neighbor-break + Magma Block standing vs sneaking ---
    a.cmd("tp DiffA 16.5 100.0 24.5", wait=0.15)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.1)
    a.cmd("setblock 16 99 27 sand")
    a.cmd("setblock 16 100 27 cactus")
    a.cmd("setblock 17 100 27 stone")  # solid neighbor breaks cactus!
    pump_both(a, b, 0.4)
    cactus_broke = a.block_is(16, 100, 27, "air")
    # Magma block at (20, 99, 27)
    a.cmd("setblock 20 99 27 magma_block")
    a.cmd("tp DiffA 20.5 100.0 27.5", wait=0.15)
    a.send_move_pos(20.5, 100.0, 27.5, True)
    hp_m0 = a.health
    pump_both(a, b, 1.0)
    magma_hurt_standing = a.health < hp_m0
    # Now sneak on magma block -> 0 damage!
    a.send_shift(shift=True)
    pump_both(a, b, 0.3)
    hp_m1 = a.health
    pump_both(a, b, 1.2)
    magma_safe_sneaking = (a.health == hp_m1)
    a.send_shift(shift=False)
    a.cmd("tp DiffA 16.5 100.0 24.5", wait=0.15)
    res["W24_10_cactus_and_magma_sneak"] = {
        "cactus_neighbor_broke": cactus_broke,
        "magma_hurt_standing": magma_hurt_standing,
        "magma_safe_sneaking": magma_safe_sneaking,
    }

    # --- W24_11: Stonecutter UI crafts stone -> stone_slab / chiseled_stone_bricks via button click ---
    a.cmd("tp DiffA 26.5 100.0 24.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA stone 2")
    a.cmd("setblock 26 100 26 stonecutter")
    pump_both(a, b, 0.2)
    a.open_cid = 0
    a.send_use_item_on(26, 100, 26, face=1, hand=0)
    a.pump(0.4, stop_fn=lambda: a.open_cid > 0)
    sc_opened = a.open_cid > 0
    if a.open_cid > 0:
        # Stonecutter: slot 0 = input, slot 1 = result, player inv 2..28, hotbar 29..37 (hotbar 0 = 29)
        a.send_container_click(a.open_cid, 29, button=0, mode=1, state_id=0)
        pump_both(a, b, 0.2)
        a.send_container_button_click(a.open_cid, 0)  # select recipe 0!
        pump_both(a, b, 0.2)
        a.send_container_click(a.open_cid, 1, button=0, mode=1, state_id=0)  # shift-click craft all!
        pump_both(a, b, 0.2)
        a.send_container_close(a.open_cid)
        pump_both(a, b, 0.2)
    stone_consumed = (a.clear_count("stone") == 0)
    res["W24_11_stonecutter_ui"] = {"opened": sc_opened, "stone_crafted": stone_consumed}

    # --- W24_12: Nether Respawn Anchor glowstone charging (0->4) + Red Bed Nether Explosion! ---
    a.cmd("execute in minecraft:the_nether run tp DiffA 8.5 70.0 8.5", wait=0.5)
    pump_both(a, b, 0.5)
    a.cmd("fill 4 69 4 16 69 16 netherrack")
    a.cmd("fill 4 70 4 16 74 16 air")
    a.cmd("clear DiffA")
    a.cmd("give DiffA glowstone 4")
    a.send_set_held_slot(0)
    a.cmd("setblock 8 70 10 respawn_anchor[charges=0]")
    pump_both(a, b, 0.25)
    for _ in range(4):
        a.send_use_item_on(8, 70, 10, face=1, hand=0)
        pump_both(a, b, 0.18)
    anchor_4 = a.block_is(8, 70, 10, "respawn_anchor[charges=4]")
    glowstone_used = (a.clear_count("glowstone") == 0)
    # Place red_bed + netherrack next to it, step slightly back, right-click bed -> BOOM!
    a.cmd("setblock 12 70 10 red_bed[facing=east,part=foot]")
    a.cmd("setblock 13 70 10 red_bed[facing=east,part=head]")
    a.cmd("setblock 12 70 11 netherrack")
    a.cmd("tp DiffA 10.0 70.0 10.5", wait=0.15)
    a.cmd("effect give DiffA resistance 5 4", wait=0.1)  # survive explosion cleanly
    pump_both(a, b, 0.2)
    a.send_use_item_on(12, 70, 10, face=1, hand=0)
    pump_both(a, b, 0.7)
    bed_exploded = a.block_is(12, 70, 10, "air") and a.block_is(12, 70, 11, "air")
    res["W24_12_nether_anchor_and_bed_boom"] = {
        "anchor_charged_4": anchor_4, "glowstone_used": glowstone_used, "bed_exploded": bed_exploded,
    }

    a.close(); b.close()
    return res


def main():
    for wd in (WORK_V, WORK_C):
        if wd.exists():
            shutil.rmtree(wd)
        wd.mkdir(parents=True, exist_ok=True)
    vp, vl = dv.start_vanilla(WORK_V, PORT_V)
    try:
        vres = run_suite("vanilla", PORT_V)
    finally:
        vp.terminate()
        try: vp.wait(timeout=15)
        except Exception: vp.kill(); vp.wait(timeout=5)
        vl.close()
    cp, cl = dv.start_crimson(WORK_C, PORT_C)
    try:
        cres = run_suite("crimson", PORT_C)
    finally:
        cp.terminate()
        try: cp.wait(timeout=15)
        except Exception: cp.kill(); cp.wait(timeout=5)
        cl.close()

    print("\n=== WAVE 24 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
    diffs = 0
    for k in vres:
        vv, cv = vres[k], cres.get(k)
        ok = (vv == cv)
        if not ok: diffs += 1
        print(f"  [{'MATCH' if ok else 'DIFF '}] {k}")
        if ok:
            print(f"      Both:    {vv}")
        else:
            print(f"      Vanilla: {vv}")
            print(f"      Crimson: {cv}")
    print(f"\nWAVE 24 TOTAL DIFFS: {diffs}")
    for wd in (WORK_V, WORK_C):
        shutil.rmtree(wd, ignore_errors=True)
    sys.exit(0 if diffs == 0 else 1)

if __name__ == "__main__":
    main()
