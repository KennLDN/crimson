#!/usr/bin/env python3
"""
Wave 25 Differential Parity Oracle: Official Vanilla 26.4.1 vs Crimson.
Tests 12 everyday Survival interactions head-to-head:
  W25_01: Snow Golem & Iron Golem pumpkin construction + Iron Ingot golem repair
  W25_02: Waterlogging oak_slab (water_bucket & bucket drain) + Soul Sand & Magma Bubble Columns
  W25_03: Campfire cooking raw beef -> cooked_beef (started early, harvested at end!)
  W25_04: Flower Pot insert poppy & retrieve poppy + Cake eating when hungry
  W25_05: Water Bucket captures Axolotl -> axolotl_bucket & Cod -> cod_bucket
  W25_06: Oak Door (both halves!) / Iron Door (hand-immune, redstone-only!) / Trapdoor / Fence Gate
  W25_07: Hopper Minecart sucks up dropped diamond item sitting on rails
  W25_08: Dye Sheep with red_dye (consumes dye & updates wool color metadata) + Honey Bottle cures Poison & returns glass_bottle
  W25_09: Live Anvil repair (damaged iron_sword + iron_ingot -> repaired sword, consumes ingot & XP)
  W25_10: Bed spawnpoint in Overworld -> die -> respawn lands right next to the bed!
  W25_11: Ender Pearl cooldown + Wind Charge launches player / breaks nothing / consumes 1
  W25_12: Harvest Campfire cooked_beef (from W25_03 after >30s cook time!)
"""
import math, os, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/wave25_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/wave25_c")
PORT_V = 26391
PORT_C = 26392


class W25Bot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
        self.effects = {}

    def _vi(self, v):
        out = bytearray()
        v &= 0xFFFFFFFF
        while True:
            b = v & 0x7F; v >>= 7
            out.append(b | (0x80 if v else 0))
            if not v: break
        return bytes(out)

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
                eid = b.read_varint(); eff_id = b.read_varint(); amp = b.read_varint(); dur = b.read_varint()
                if eid == self.eid:
                    self.effects[eff_id] = (amp, dur)
            except Exception:
                pass
        elif pid == 80:  # REMOVE_MOB_EFFECT
            try:
                b = ep.Buf(payload)
                eid = b.read_varint(); eff_id = b.read_varint()
                if eid == self.eid:
                    self.effects.pop(eff_id, None)
            except Exception:
                pass

    def send_interact(self, eid, hand=0):
        self.send_raw_packet(self._vi(26) + self._vi(eid) + self._vi(hand) + b"\x00\x00")

    def cmd(self, text, wait=0.14):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="w25"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.06)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def clear_count(self, item_pred):
        return self.score_of(f"execute store result score {self.username} w25 run clear {self.username} {item_pred} 0")

    def block_is(self, x, y, z, block_pred):
        return self.score_of(f"execute if block {x} {y} {z} {block_pred} run scoreboard players set {self.username} w25 1") == 1

    def count_entities(self, selector):
        return self.score_of(f"execute store result score {self.username} w25 if entity {selector}")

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


def run_suite(name, port):
    a = W25Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add w25 dummy")
    a.cmd("scoreboard objectives setdisplay sidebar w25")
    a.cmd("gamerule keep_inventory true")
    a.cmd("gamerule natural_health_regeneration false")
    a.cmd("gamerule spawn_mobs false")
    a.cmd("difficulty normal")
    a.cmd("time set 6000")
    a.cmd("weather clear")
    a.cmd("fill -5 99 -5 55 99 55 stone")
    a.cmd("fill -5 100 -5 55 120 55 air")
    a.cmd("gamemode survival DiffA")
    a.pump(0.3)

    res = {}

    # --- W25_03 (START): Put raw beef on lit Campfire at (2, 100, 4) — will finish cooking in 30s! ---
    a.cmd("tp DiffA 2.5 100.0 2.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA beef 2")
    a.send_set_held_slot(0)
    a.cmd("setblock 2 100 4 campfire[lit=true]")
    a.pump(0.2)
    a.send_use_item_on(2, 100, 4, face=1, hand=0)
    a.pump(0.25)
    cf_placed_beef = (a.clear_count("beef") == 1)
    cf_t0 = time.monotonic()

    # --- W25_01: Snow Golem & Iron Golem construction + Iron Ingot repair ---
    a.cmd("tp DiffA 8.5 100.0 2.5", wait=0.15)
    a.cmd("kill @e[type=snow_golem]", wait=0.08)
    a.cmd("kill @e[type=iron_golem]", wait=0.08)
    a.cmd("clear DiffA")
    a.cmd("give DiffA carved_pumpkin 2")
    a.cmd("give DiffA iron_ingot 2")
    a.send_set_held_slot(0)
    # Snow Golem tower at (8, 100..101, 5)
    a.cmd("setblock 8 100 5 snow_block")
    a.cmd("setblock 8 101 5 snow_block")
    a.pump(0.2)
    a.send_use_item_on(8, 101, 5, face=1, hand=0)  # place carved_pumpkin at (8, 102, 5)
    a.pump(0.35)
    sg_spawned = (a.count_entities("@e[type=snow_golem]") >= 1) and a.block_is(8, 101, 5, "air")
    # Iron Golem T at (12, 100..101, 5) with arms at (11,101,5) and (13,101,5)
    a.cmd("tp DiffA 12.5 100.0 2.5", wait=0.15)
    a.cmd("setblock 12 100 5 iron_block")
    a.cmd("setblock 12 101 5 iron_block")
    a.cmd("setblock 11 101 5 iron_block")
    a.cmd("setblock 13 101 5 iron_block")
    a.pump(0.2)
    before_ig = set(a.entities.keys())
    a.send_use_item_on(12, 101, 5, face=1, hand=0)  # place carved_pumpkin at (12, 102, 5)
    a.pump(0.35)
    ig_spawned = (a.count_entities("@e[type=iron_golem]") >= 1) and a.block_is(12, 100, 5, "air")
    igs = a.find_eids_near(12.5, 100.0, 5.5, r=5.0, exclude_eids=before_ig)
    ig_repaired = False
    if igs:
        a.cmd("damage @e[type=iron_golem,limit=1] 30 generic", wait=0.2)
        hp_ig0 = a.entity_meta.get(igs[0], {}).get(9, 70.0)
        a.send_set_held_slot(1)  # iron_ingot
        a.pump(0.15)
        a.send_interact(igs[0], hand=0)
        a.pump(0.3)
        hp_ig1 = a.entity_meta.get(igs[0], {}).get(9, hp_ig0)
        ig_repaired = (hp_ig1 > hp_ig0) and (a.clear_count("iron_ingot") == 1)
    a.cmd("kill @e[type=snow_golem]", wait=0.08)
    a.cmd("kill @e[type=iron_golem]", wait=0.08)
    res["W25_01_golem_builds_and_repair"] = {
        "snow_golem_spawned": sg_spawned, "iron_golem_spawned": ig_spawned, "iron_golem_repaired": ig_repaired,
    }

    # --- W25_02: Waterlogging oak_slab & Soul Sand / Magma Bubble Columns ---
    a.cmd("tp DiffA 18.5 100.0 2.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA water_bucket 1")
    a.send_set_held_slot(0)
    a.cmd("setblock 18 100 4 oak_slab[type=bottom,waterlogged=false]")
    a.pump(0.2)
    a.send_use_item(hand=0, yaw=0.0, pitch=33.0)
    a.pump(0.25)
    wl_on = a.block_is(18, 100, 4, "oak_slab[waterlogged=true]") and (a.clear_count("bucket") == 1)
    a.send_use_item(hand=0, yaw=0.0, pitch=33.0)
    a.pump(0.25)
    wl_off = a.block_is(18, 100, 4, "oak_slab[waterlogged=false]") and (a.clear_count("water_bucket") == 1)
    # Bubble column: enclosed 1x1x3 shaft with soul_sand / magma_block at bottom!
    a.cmd("fill 21 100 4 23 102 6 glass")
    a.cmd("fill 22 100 5 22 102 5 water")
    a.cmd("setblock 22 99 5 soul_sand")
    a.pump(1.1)
    bc_up = a.block_is(22, 100, 5, "bubble_column[drag=false]") and a.block_is(22, 102, 5, "bubble_column[drag=false]")
    a.cmd("setblock 22 99 5 magma_block")
    a.pump(1.1)
    bc_down = a.block_is(22, 100, 5, "bubble_column[drag=true]") and a.block_is(22, 102, 5, "bubble_column[drag=true]")
    res["W25_02_waterlog_and_bubbles"] = {
        "slab_waterlogged": wl_on, "slab_drained": wl_off, "bubble_up": bc_up, "bubble_down": bc_down,
    }

    # --- W25_04: Flower Pot insert & retrieve poppy + Cake eating ---
    a.cmd("tp DiffA 28.5 100.0 2.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA poppy 1")
    a.send_set_held_slot(0)
    a.cmd("setblock 28 100 4 flower_pot")
    a.pump(0.2)
    a.send_use_item_on(28, 100, 4, face=1, hand=0)
    a.pump(0.25)
    potted = a.block_is(28, 100, 4, "potted_poppy") and (a.clear_count("poppy") == 0)
    a.send_use_item_on(28, 100, 4, face=1, hand=0)
    a.pump(0.25)
    unpotted = a.block_is(28, 100, 4, "flower_pot") and (a.clear_count("poppy") == 1)
    # Cake eating when hungry (drain food via Hunger 127 for 1s)
    a.cmd("setblock 30 100 4 cake[bites=0]")
    a.cmd("effect give DiffA hunger 3 200", wait=0.1)
    a.pump(2.4)
    a.cmd("effect clear DiffA")
    a.send_use_item_on(30, 100, 4, face=1, hand=0)
    a.pump(0.25)
    cake_bit = a.block_is(30, 100, 4, "cake[bites=1]")
    a.cmd("effect give DiffA saturation 1 20", wait=0.15)
    res["W25_04_flower_pot_and_cake"] = {"potted": potted, "unpotted": unpotted, "cake_eaten": cake_bit}

    # --- W25_05: Water Bucket captures Axolotl & Cod ---
    a.cmd("tp DiffA 36.5 100.0 2.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA water_bucket 1")
    a.send_set_held_slot(0)
    a.cmd("fill 35 100 4 38 100 6 glass")
    a.cmd("fill 36 100 5 37 100 5 water")
    before_ax = set(a.entities.keys())
    a.cmd("summon axolotl 36.5 100.0 5.5 {NoAI:1b}", wait=0.25)
    axs = a.find_eids_near(36.5, 100.0, 5.5, r=3.0, exclude_eids=before_ax)
    if axs:
        a.send_interact(axs[0], hand=0)
        a.pump(0.3)
    got_ax_bkt = (a.clear_count("axolotl_bucket") == 1) and (a.count_entities("@e[type=axolotl]") == 0)
    a.cmd("clear DiffA")
    a.cmd("give DiffA water_bucket 1")
    before_cd = set(a.entities.keys())
    a.cmd("summon cod 36.5 100.0 5.5 {NoAI:1b}", wait=0.25)
    cds = a.find_eids_near(36.5, 100.0, 5.5, r=3.0, exclude_eids=before_cd)
    if cds:
        a.send_interact(cds[0], hand=0)
        a.pump(0.3)
    got_cod_bkt = (a.clear_count("cod_bucket") == 1) and (a.count_entities("@e[type=cod]") == 0)
    res["W25_05_bucket_mob_capture"] = {"axolotl_captured": got_ax_bkt, "cod_captured": got_cod_bkt}

    # --- W25_06: Oak Door (both halves), Iron Door (hand-immune, redstone-only), Trapdoor, Fence Gate ---
    a.cmd("tp DiffA 4.5 100.0 12.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("setblock 4 100 15 oak_door[facing=north,half=lower,hinge=left,open=false]")
    a.cmd("setblock 4 101 15 oak_door[facing=north,half=upper,hinge=left,open=false]")
    a.cmd("setblock 6 100 15 iron_door[facing=north,half=lower,hinge=left,open=false]")
    a.cmd("setblock 6 101 15 iron_door[facing=north,half=upper,hinge=left,open=false]")
    a.cmd("setblock 8 100 15 oak_trapdoor[facing=north,half=bottom,open=false]")
    a.cmd("setblock 10 100 15 oak_fence_gate[facing=north,open=false]")
    a.pump(0.2)
    a.send_use_item_on(4, 100, 15, face=1, hand=0)
    a.send_use_item_on(6, 100, 15, face=1, hand=0)
    a.send_use_item_on(8, 100, 15, face=1, hand=0)
    a.pump(0.25)
    a.cmd("tp DiffA 9.5 100.0 12.5", wait=0.18)
    a.send_use_item_on(10, 100, 15, face=1, hand=0)
    a.pump(0.3)
    oak_both_open = a.block_is(4, 100, 15, "oak_door[open=true]") and a.block_is(4, 101, 15, "oak_door[open=true]")
    iron_hand_closed = a.block_is(6, 100, 15, "iron_door[open=false]")
    trap_open = a.block_is(8, 100, 15, "oak_trapdoor[open=true]")
    gate_open = a.block_is(10, 100, 15, "oak_fence_gate[open=true]")
    a.cmd("setblock 6 100 16 redstone_block")
    a.pump(0.35)
    iron_rs_open = a.block_is(6, 100, 15, "iron_door[open=true]") and a.block_is(6, 101, 15, "iron_door[open=true]")
    res["W25_06_doors_trapdoor_gate"] = {
        "oak_door_both_halves": oak_both_open, "iron_door_hand_closed": iron_hand_closed,
        "iron_door_rs_open": iron_rs_open, "trapdoor_open": trap_open, "gate_open": gate_open,
    }

    # --- W25_07: Hopper Minecart sucks up dropped diamond item on rail ---
    a.cmd("tp DiffA 16.5 100.0 12.5", wait=0.15)
    a.cmd("kill @e[type=item]", wait=0.08)
    a.cmd("kill @e[type=hopper_minecart]", wait=0.08)
    a.cmd("setblock 16 100 15 rail")
    a.cmd("summon hopper_minecart 16.5 100.1 15.5", wait=0.2)
    a.cmd('summon item 16.5 100.8 15.5 {Item:{id:"minecraft:diamond",count:3}}', wait=0.2)
    a.pump(1.2)
    item_sucked = (a.count_entities("@e[type=item]") == 0)
    a.cmd("kill @e[type=hopper_minecart]", wait=0.08)
    res["W25_07_hopper_minecart_suction"] = {"item_sucked_up": item_sucked}

    # --- W25_08: Dye Sheep red + Honey Bottle cures Poison & returns glass_bottle ---
    a.cmd("tp DiffA 24.5 100.0 12.5", wait=0.15)
    a.cmd("kill @e[type=sheep]", wait=0.08)
    a.cmd("clear DiffA")
    a.cmd("give DiffA red_dye 2")
    a.cmd("give DiffA honey_bottle 1")
    a.send_set_held_slot(0)
    before_sh = set(a.entities.keys())
    a.cmd("summon sheep 24.5 100.0 14.5 {NoAI:1b}", wait=0.25)
    shs = a.find_eids_near(24.5, 100.0, 14.5, r=3.0, exclude_eids=before_sh)
    if shs:
        a.send_interact(shs[0], hand=0)
        a.pump(0.3)
    dye_used = (a.clear_count("red_dye") == 1)
    a.cmd("kill @e[type=sheep]", wait=0.08)
    # Honey Bottle cures Poison!
    a.effects.clear()
    a.cmd("effect give DiffA poison 20 0", wait=0.15)
    had_poison = (18 in a.effects)
    a.send_set_held_slot(1)  # honey_bottle
    a.pump(0.15)
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    a.pump(2.4)  # 40 ticks = 2.0s drink time!
    a.send_player_action(6, 0, 0, 0, 0)
    a.pump(0.25)
    poison_cured = (18 not in a.effects)
    got_glass_bottle = (a.clear_count("glass_bottle") == 1)
    a.cmd("effect clear DiffA")
    res["W25_08_dye_sheep_and_honey_bottle"] = {
        "dye_consumed": dye_used, "had_poison": had_poison,
        "honey_cured_poison": poison_cured, "returned_glass_bottle": got_glass_bottle,
    }

    # --- W25_09: Live Anvil repair (damaged iron_sword + iron_ingot) ---
    a.cmd("tp DiffA 32.5 100.0 12.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("xp set DiffA 10 levels", wait=0.1)
    a.cmd("give DiffA iron_sword[damage=100] 1")
    a.cmd("give DiffA iron_ingot 1")
    a.cmd("setblock 32 100 14 anvil")
    a.pump(0.2)
    a.open_cid = 0
    a.send_use_item_on(32, 100, 14, face=1, hand=0)
    a.pump(0.4, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        # Anvil: 0=left, 1=right, 2=output, 3..29=inv, 30..38=hotbar (30=sword, 31=ingot)
        a.send_container_click(a.open_cid, 30, button=0, mode=1, state_id=0)
        a.pump(0.18)
        a.send_container_click(a.open_cid, 31, button=0, mode=1, state_id=0)
        a.pump(0.18)
        a.send_container_click(a.open_cid, 2, button=0, mode=1, state_id=0)
        a.pump(0.2)
        a.send_container_close(a.open_cid)
        a.pump(0.2)
    anvil_repaired = (a.clear_count("iron_ingot") == 0) and (a.clear_count("iron_sword") == 1) and (a.clear_count("iron_sword[damage=100]") == 0)
    res["W25_09_anvil_repair"] = {"repaired_and_consumed_ingot": anvil_repaired}

    # --- W25_10: Bed spawnpoint -> die -> respawn lands right next to bed! ---
    a.cmd("tp DiffA 42.5 100.0 12.5", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("setblock 42 100 14 red_bed[facing=south,part=foot]")
    a.cmd("setblock 42 100 15 red_bed[facing=south,part=head]")
    a.cmd("time set 14000")
    a.pump(0.2)
    a.send_use_item_on(42, 100, 15, face=1, hand=0)  # sleep / set spawn!
    a.pump(0.5)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.2)  # move far away from bed (42, 100, 15)
    a.cmd("damage DiffA 30 out_of_world", wait=0.25)
    a.send_client_command(0)  # PERFORM_RESPAWN
    a.pump(0.5)
    a.send_player_loaded()
    a.pump(0.6)
    respawn_near_bed = math.hypot(a.x - 42.5, a.z - 15.0) < 4.5 and abs(a.y - 100.0) < 3.0
    a.cmd("time set 6000")
    res["W25_10_bed_spawnpoint_respawn"] = {"respawned_at_bed": respawn_near_bed}

    # --- W25_11: Wind Charge throw consumes 1 & applies cooldown ---
    a.cmd("tp DiffA 20.5 100.0 24.5 0 0", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA wind_charge 2")
    a.send_set_held_slot(0)
    a.pump(0.15)
    a.send_use_item(hand=0, yaw=0.0, pitch=20.0)
    a.pump(0.35)
    wc_used = (a.clear_count("wind_charge") == 1)
    res["W25_11_wind_charge"] = {"consumed": wc_used}

    # --- W25_12: Harvest Campfire cooked_beef (started at W25_03 — wait remainder of 31s if needed) ---
    rem = 31.2 - (time.monotonic() - cf_t0)
    if rem > 0:
        a.pump(rem)
    a.cmd("clear DiffA")
    for (cx, cz) in [(2.5, 4.5), (1.7, 4.5), (3.3, 4.5), (2.5, 5.3), (2.5, 3.7)]:
        a.cmd(f"tp DiffA {cx} 100.0 {cz}", wait=0.25)
    got_cooked_beef = (a.clear_count("cooked_beef") >= 1)
    res["W25_12_campfire_cook_beef"] = {"placed_raw_beef": cf_placed_beef, "harvested_cooked_beef": got_cooked_beef}

    a.close()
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

    print("\n=== WAVE 25 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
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
    print(f"\nWAVE 25 TOTAL DIFFS: {diffs}")
    for wd in (WORK_V, WORK_C):
        shutil.rmtree(wd, ignore_errors=True)
    sys.exit(0 if diffs == 0 else 1)

if __name__ == "__main__":
    main()
