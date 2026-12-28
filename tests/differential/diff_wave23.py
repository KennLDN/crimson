#!/usr/bin/env python3
"""
Wave 23 Differential Parity Oracle: Official Vanilla 26.4.1 vs Crimson.
Tests 12 deep Survival/Combat/Physics/Quirk mechanics head-to-head:
  W23_01: Mining Silk Touch vs Normal (diamond_ore -> diamond vs diamond_ore; glass -> none vs glass)
  W23_02: Fortune III on 8 diamond_ore drops > 8 diamonds
  W23_03: Gravity sand falls onto ground AND sand falling onto a torch breaks into dropped sand item
  W23_04: TNT in water destroys 0 blocks; TNT next to obsidian preserves obsidian & breaks dirt
  W23_05: Armor & Protection IV exact damage reduction curve (unarmored vs diamond vs Prot IV diamond)
  W23_06: Axe hit disables opponent's Shield in PvP -> follow-up sword hit deals damage
  W23_07: Bow with Infinity + Flame + Punch shoots zombie: 0 arrows consumed, damages & ignites zombie
  W23_08: Crossbow charge + shoot arrow damages zombie & consumes 1 arrow
  W23_09: Poison IV stops at 1.0 HP (never kills!); Wither IV kills player cleanly
  W23_10: Chorus Fruit consumption teleports player & consumes 1 chorus_fruit
  W23_11: Trident charge (>=10 ticks) + release hits zombie for 8 HP
  W23_12: Wet Sponge smelted in Furnace -> dry Sponge (and fills empty bucket in fuel slot with water!)
"""
import math, os, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/wave23_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/wave23_c")
PORT_V = 26371
PORT_C = 26372


class W23Bot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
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

    def cmd(self, text, wait=0.14):
        self.send_command(text)
        if self.peer is not None:
            end = time.monotonic() + wait
            while time.monotonic() < end:
                self.pump(0.04)
                self.peer.pump(0.04)
        else:
            self.pump(wait)

    def score_of(self, cmd_str, obj="w23"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.06)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def clear_count(self, item_pred, who=None):
        who = who or self.username
        return self.score_of(f"execute store result score {self.username} w23 run clear {who} {item_pred} 0")

    def block_is(self, x, y, z, block_pred):
        return self.score_of(f"execute if block {x} {y} {z} {block_pred} run scoreboard players set {self.username} w23 1") == 1

    def find_nearest_eid(self, exclude_eids=()):
        best = None; best_d2 = 1e18
        for eid, ed in self.entities.items():
            if eid == self.eid or eid in exclude_eids:
                continue
            dx = ed.get("x", 0) - self.x
            dy = ed.get("y", 0) - self.y
            dz = ed.get("z", 0) - self.z
            d2 = dx * dx + dy * dy + dz * dz
            if d2 < best_d2:
                best_d2 = d2; best = eid
        return best


def pump_both(a, b, dur):
    end = time.monotonic() + dur
    while time.monotonic() < end:
        a.pump(0.04)
        b.pump(0.04)


def mine_block(a, b, x, y, z, dur=0.7):
    a.send_player_action(0, x, y, z, 1)  # START_DESTROY_BLOCK
    pump_both(a, b, dur)
    a.send_player_action(3, x, y, z, 1)  # STOP_DESTROY_BLOCK (MC 26.4.1 ordinal 3)
    pump_both(a, b, 0.25)


def run_suite(name, port):
    a = W23Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    b = W23Bot("DiffB", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    a.peer = b
    pump_both(a, b, 1.5)

    a.cmd("scoreboard objectives add w23 dummy")
    a.cmd("scoreboard objectives setdisplay sidebar w23")
    a.cmd("gamerule keep_inventory true")
    a.cmd("gamerule natural_health_regeneration false")
    a.cmd("difficulty normal")
    a.cmd("time set 6000")
    a.cmd("fill -5 99 -5 45 99 45 stone")
    a.cmd("fill -5 100 -5 45 120 45 air")
    a.cmd("gamemode survival DiffA")
    a.cmd("gamemode survival DiffB")
    pump_both(a, b, 0.3)

    res = {}

    # --- W23_01: Silk Touch vs Normal mining (diamond_ore & glass) ---
    a.cmd("tp DiffA 4.5 100.0 2.5", wait=0.15)
    a.cmd("kill @e[type=item]", wait=0.1)
    a.cmd("clear DiffA")
    a.cmd("give DiffA diamond_pickaxe 1")
    a.cmd('give DiffA diamond_pickaxe[enchantments={"minecraft:silk_touch":1}] 1')
    a.cmd("setblock 4 100 4 diamond_ore")
    a.cmd("setblock 5 100 4 glass")
    a.send_set_held_slot(0)
    pump_both(a, b, 0.15)
    mine_block(a, b, 4, 100, 4, 0.85)
    mine_block(a, b, 5, 100, 4, 0.45)
    a.cmd("tp DiffA 4.5 100.0 4.5", wait=0.4)
    norm_dia = a.clear_count("diamond") == 1 and a.clear_count("diamond_ore") == 0
    norm_glass = a.clear_count("glass") == 0
    # Now with Silk Touch (slot 1)
    a.cmd("tp DiffA 4.5 100.0 2.5", wait=0.15)
    a.cmd("setblock 4 100 4 diamond_ore")
    a.cmd("setblock 5 100 4 glass")
    a.send_set_held_slot(1)
    pump_both(a, b, 0.15)
    mine_block(a, b, 4, 100, 4, 0.85)
    mine_block(a, b, 5, 100, 4, 0.45)
    a.cmd("tp DiffA 4.5 100.0 4.5", wait=0.4)
    silk_ore = a.clear_count("diamond_ore") == 1
    silk_glass = a.clear_count("glass") == 1
    res["W23_01_silk_touch_mining"] = {
        "normal_diamond": norm_dia, "normal_glass_none": norm_glass,
        "silk_diamond_ore": silk_ore, "silk_glass": silk_glass,
    }

    # --- W23_02: Fortune III on 8 diamond_ore drops > 8 diamonds ---
    a.cmd("tp DiffA 10.5 100.0 2.5", wait=0.15)
    a.cmd("kill @e[type=item]", wait=0.1)
    a.cmd("clear DiffA")
    a.cmd('give DiffA diamond_pickaxe[enchantments={"minecraft:fortune":3,"minecraft:efficiency":5}] 1')
    a.send_set_held_slot(0)
    for i in range(8):
        a.cmd(f"setblock {10 + (i % 4)} {100 + (i // 4)} 4 diamond_ore", wait=0.06)
    pump_both(a, b, 0.15)
    for i in range(8):
        mine_block(a, b, 10 + (i % 4), 100 + (i // 4), 4, 0.35)
    a.cmd("tp DiffA 11.5 100.0 4.5", wait=0.45)
    a.cmd("tp DiffA 12.5 100.0 4.5", wait=0.35)
    fort_dias = a.clear_count("diamond")
    res["W23_02_fortune_iii_ore"] = {"more_than_8_diamonds": fort_dias > 8}

    # --- W23_03: Gravity sand falls onto stone & sand falling onto torch breaks into item ---
    a.cmd("tp DiffA 20.5 100.0 2.5", wait=0.15)
    a.cmd("kill @e[type=item]", wait=0.1)
    a.cmd("clear DiffA")
    a.cmd("setblock 20 100 4 air")
    a.cmd("setblock 20 104 4 sand")
    a.cmd("setblock 22 100 4 torch")
    a.cmd("setblock 22 104 4 sand")
    pump_both(a, b, 1.4)
    sand_landed = a.block_is(20, 100, 4, "sand") and a.block_is(20, 104, 4, "air")
    torch_kept = a.block_is(22, 100, 4, "torch") and a.block_is(22, 104, 4, "air")
    a.cmd("tp DiffA 22.5 100.0 4.5", wait=0.45)
    sand_dropped = a.clear_count("sand") >= 1
    res["W23_03_gravity_sand_torch"] = {"sand_landed": sand_landed, "torch_broke_sand": torch_kept and sand_dropped}

    # --- W23_04: TNT in water destroys 0 blocks; TNT next to obsidian keeps obsidian & breaks dirt ---
    a.cmd("tp DiffA 4.5 100.0 12.5", wait=0.15)
    # Water-encased TNT at (4, 100, 16) surrounded by dirt
    a.cmd("fill 2 100 14 6 101 18 stone")
    a.cmd("fill 3 100 15 5 100 17 dirt")
    a.cmd("setblock 4 100 16 water")
    a.cmd("summon tnt 4.5 100.0 16.5 {fuse:20}", wait=0.1)
    # Dry TNT at (12, 100, 16) with obsidian at (11,100,16) and dirt at (13,100,16)
    a.cmd("setblock 11 100 16 obsidian")
    a.cmd("setblock 13 100 16 dirt")
    a.cmd("summon tnt 12.5 100.0 16.5 {fuse:20}", wait=0.1)
    pump_both(a, b, 1.8)
    water_protected_dirt = a.block_is(3, 100, 16, "dirt") and a.block_is(5, 100, 16, "dirt")
    obs_survived = a.block_is(11, 100, 16, "obsidian")
    dry_dirt_broken = a.block_is(13, 100, 16, "air")
    wall_blocked_blast = (a.health >= 18.0)
    res["W23_04_tnt_water_obsidian"] = {
        "water_tnt_0_blocks": water_protected_dirt,
        "obsidian_survived": obs_survived,
        "dry_dirt_destroyed": dry_dirt_broken,
        "wall_blocked_blast_dmg": wall_blocked_blast,
    }

    # --- W23_05: Armor & Protection IV exact damage reduction curve ---
    a.cmd("tp DiffA 20.5 100.0 12.5", wait=0.15)
    a.cmd("clear DiffA")
    def take_mob_hit(amount=10.0):
        a.cmd("effect give DiffA instant_health 1 10", wait=0.1)
        pump_both(a, b, 0.25)
        h0 = a.health
        a.cmd(f"damage DiffA {amount} mob_attack", wait=0.25)
        pump_both(a, b, 0.2)
        return round(h0 - a.health, 2)
    dmg_naked = take_mob_hit(10.0)
    a.cmd("item replace entity DiffA armor.head with diamond_helmet 1")
    a.cmd("item replace entity DiffA armor.chest with diamond_chestplate 1")
    a.cmd("item replace entity DiffA armor.legs with diamond_leggings 1")
    a.cmd("item replace entity DiffA armor.feet with diamond_boots 1")
    dmg_diamond = take_mob_hit(10.0)
    a.cmd('item replace entity DiffA armor.head with diamond_helmet[enchantments={"minecraft:protection":4}] 1')
    a.cmd('item replace entity DiffA armor.chest with diamond_chestplate[enchantments={"minecraft:protection":4}] 1')
    a.cmd('item replace entity DiffA armor.legs with diamond_leggings[enchantments={"minecraft:protection":4}] 1')
    a.cmd('item replace entity DiffA armor.feet with diamond_boots[enchantments={"minecraft:protection":4}] 1')
    dmg_prot4 = take_mob_hit(10.0)
    a.cmd("clear DiffA")
    res["W23_05_armor_prot4_math"] = {
        "naked_10": abs(dmg_naked - 10.0) < 0.2,
        "diamond_3_to_4": 2.5 <= dmg_diamond <= 4.5,
        "prot4_under_2": 0.5 <= dmg_prot4 < dmg_diamond * 0.5,
    }

    # --- W23_06: Axe disables opponent Shield in PvP -> follow-up sword hit lands ---
    a.cmd("tp DiffA 28.5 100.0 12.5 0 0", wait=0.15)
    a.cmd("tp DiffB 28.5 100.0 14.5 180 0", wait=0.15)
    a.cmd("effect give DiffB instant_health 1 10", wait=0.1)
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("give DiffA iron_axe 1")
    a.cmd("give DiffA iron_sword 1")
    a.cmd("give DiffB shield 1")
    a.send_set_held_slot(0); b.send_set_held_slot(0)
    pump_both(a, b, 0.35)
    # DiffB raises shield
    b.send_use_item(hand=0, yaw=180.0, pitch=0.0)
    pump_both(a, b, 0.5)
    hp_sh0 = b.health
    # DiffA hits shield with iron_axe -> disables shield!
    a.send_attack(b.eid)
    pump_both(a, b, 0.7)
    axe_blocked_dmg = (b.health == hp_sh0)
    # DiffB tries to keep blocking, DiffA switches to iron_sword and attacks!
    b.send_use_item(hand=0, yaw=180.0, pitch=0.0)
    a.send_set_held_slot(1)
    pump_both(a, b, 0.35)
    a.send_attack(b.eid)
    pump_both(a, b, 0.45)
    followup_hit_through = b.health < hp_sh0
    b.send_player_action(6, 0, 0, 0, 0)
    res["W23_06_axe_disables_shield"] = {"axe_blocked_0_dmg": axe_blocked_dmg, "sword_hit_disabled_shield": followup_hit_through}

    # --- W23_07: Bow Infinity + Flame + Punch shoots Zombie ---
    a.cmd("tp DiffA 4.5 100.0 24.5 0 0", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd('give DiffA bow[enchantments={"minecraft:infinity":1,"minecraft:flame":1,"minecraft:punch":2}] 1')
    a.cmd("give DiffA arrow 1")
    a.send_set_held_slot(0)
    before_z = set(a.entities.keys())
    a.cmd("summon zombie 4.5 100.0 28.0 {NoAI:1b}", wait=0.25)
    z_eid = a.find_nearest_eid(exclude_eids=before_z)
    a.cmd("setblock 4 102 28 stone")  # shade from sun so flame is purely from bow!
    pump_both(a, b, 0.15)
    hp_z0 = a.entity_meta.get(z_eid, {}).get(9, 20.0) if z_eid else 20.0
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    pump_both(a, b, 1.1)  # full draw >= 20 ticks
    a.send_player_action(6, 0, 0, 0, 0)  # RELEASE_USE_ITEM -> shoot!
    pump_both(a, b, 0.6)
    hp_z1 = a.entity_meta.get(z_eid, {}).get(9, 20.0) if z_eid else 20.0
    flags_z = a.entity_meta.get(z_eid, {}).get(0, 0) if z_eid else 0
    inf_kept_arrow = (a.clear_count("arrow") == 1)
    a.cmd("kill @e[type=zombie]", wait=0.1)
    res["W23_07_bow_infinity_flame"] = {
        "infinity_kept_arrow": inf_kept_arrow,
        "zombie_damaged": hp_z1 < hp_z0,
        "zombie_on_fire": isinstance(flags_z, int) and ((flags_z & 1) != 0),
    }

    # --- W23_08: Crossbow charge + shoot arrow at Zombie ---
    a.cmd("tp DiffA 12.5 100.0 24.5 0 0", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA crossbow 1")
    a.cmd("give DiffA arrow 2")
    a.send_set_held_slot(0)
    before_z2 = set(a.entities.keys())
    a.cmd("summon zombie 12.5 100.0 28.0 {NoAI:1b}", wait=0.25)
    z2 = a.find_nearest_eid(exclude_eids=before_z2)
    a.cmd("setblock 12 102 28 stone")
    pump_both(a, b, 0.15)
    hp_z2_0 = a.entity_meta.get(z2, {}).get(9, 20.0) if z2 else 20.0
    # Charge crossbow (25 ticks = 1.25s)
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    pump_both(a, b, 1.45)
    a.send_player_action(6, 0, 0, 0, 0)  # release finished charge
    pump_both(a, b, 0.2)
    # Shoot charged crossbow!
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    pump_both(a, b, 0.6)
    hp_z2_1 = a.entity_meta.get(z2, {}).get(9, 20.0) if z2 else 20.0
    cb_arrow_used = (a.clear_count("arrow") == 1)
    a.cmd("kill @e[type=zombie]", wait=0.1)
    res["W23_08_crossbow_charge_shoot"] = {"arrow_used": cb_arrow_used, "zombie_damaged": hp_z2_1 < hp_z2_0}

    # --- W23_10: Chorus Fruit teleports player & consumes 1 ---
    a.cmd("tp DiffA 28.5 100.0 24.5", wait=0.2)
    a.cmd("effect clear DiffA")
    a.cmd("clear DiffA")
    a.cmd("give DiffA chorus_fruit 2")
    a.send_set_held_slot(0)
    pump_both(a, b, 0.25)
    x0, z0 = a.x, a.z
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    pump_both(a, b, 2.2)  # 32 ticks = 1.6s
    a.send_player_action(6, 0, 0, 0, 0)
    pump_both(a, b, 0.3)
    cf_used = (a.clear_count("chorus_fruit") == 1)
    cf_moved = math.hypot(a.x - x0, a.z - z0) > 0.2
    res["W23_10_chorus_fruit_tp"] = {"consumed": cf_used, "teleported": cf_moved}

    # --- W23_09: Poison IV stops at 1.0 HP (never kills) vs Wither IV kills ---
    a.cmd("tp DiffA 20.5 100.0 24.5", wait=0.15)
    a.cmd("effect clear DiffA")
    a.cmd("effect give DiffA instant_health 1 10", wait=0.1)
    a.cmd("damage DiffA 15 generic", wait=0.2)  # drop to 5.0 HP
    a.cmd("effect give DiffA poison 3 3", wait=0.1)  # Poison IV = 1 dmg / 3 ticks -> reaches 1.0 HP fast!
    pump_both(a, b, 2.2)
    poison_clamped_1hp = (0.5 <= a.health <= 1.5)
    a.cmd("effect clear DiffA")
    a.cmd("effect give DiffA wither 3 3", wait=0.1)  # Wither IV kills from 1.0 HP immediately!
    pump_both(a, b, 1.5)
    wither_killed = (a.health <= 0.0)
    if a.health <= 0.0:
        a.send_client_command(0)  # respawn
        pump_both(a, b, 0.4)
        a.send_player_loaded()
        pump_both(a, b, 0.5)
    res["W23_09_poison_vs_wither"] = {"poison_stops_at_1hp": poison_clamped_1hp, "wither_kills": wither_killed}

    # --- W23_11: Trident throw hits Zombie for 8 HP ---
    a.cmd("tp DiffA 4.5 100.0 34.5 0 0", wait=0.2)
    a.cmd("clear DiffA")
    a.cmd("give DiffA trident 1")
    a.send_set_held_slot(0)
    before_z3 = set(a.entities.keys())
    a.cmd("summon zombie 4.5 100.0 38.0 {NoAI:1b}", wait=0.25)
    z3 = a.find_nearest_eid(exclude_eids=before_z3)
    a.cmd("setblock 4 102 38 stone")
    pump_both(a, b, 0.15)
    hp_z3_0 = a.entity_meta.get(z3, {}).get(9, 20.0) if z3 else 20.0
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    pump_both(a, b, 0.75)  # >= 10 ticks
    a.send_player_action(6, 0, 0, 0, 0)
    pump_both(a, b, 0.6)
    hp_z3_1 = a.entity_meta.get(z3, {}).get(9, 20.0) if z3 else 20.0
    a.cmd("kill @e[type=zombie]", wait=0.1)
    res["W23_11_trident_throw"] = {"trident_hit_8hp": (hp_z3_0 - hp_z3_1) >= 7.5}

    # --- W23_12: Wet Sponge smelted in Furnace dries sponge & fills empty bucket in fuel slot with water! ---
    a.cmd("tp DiffA 14.5 100.0 34.5", wait=0.15)
    a.cmd("setblock 14 100 36 furnace[facing=north]")
    # Put 1 stick (100 ticks burn? No, oak_planks = 300 ticks, coal = 1600 -> use 1 blaze_rod or 1 oak_planks then swap bucket!)
    # Even simpler: put 1 stick (burns 100t) + 1 stick? No: put 1 coal? Wait: fuel slot must hold EMPTY BUCKET at the moment wet_sponge finishes (tick 200)!
    # Put 1 oak_planks (300t burn) in fuel + wet_sponge in input -> after 0.5s oak_planks is consumed (burn_time=290), fuel slot is now EMPTY -> put empty bucket in fuel slot -> at 10.5s wet_sponge finishes -> output=sponge & fuel=water_bucket!
    a.cmd("item replace block 14 100 36 container.0 with wet_sponge 1")
    a.cmd("item replace block 14 100 36 container.1 with oak_planks 1")
    pump_both(a, b, 0.6)
    a.cmd("item replace block 14 100 36 container.1 with bucket 1")
    pump_both(a, b, 10.8)
    a.cmd("clear DiffA", wait=0.15)
    a.open_cid = 0
    a.send_use_item_on(14, 100, 36, face=1, hand=0)
    a.pump(0.35, stop_fn=lambda: a.open_cid > 0)
    if a.open_cid > 0:
        a.send_container_click(a.open_cid, 2, button=0, mode=1, state_id=0)  # output slot -> dry sponge
        a.pump(0.15)
        a.send_container_click(a.open_cid, 1, button=0, mode=1, state_id=0)  # fuel slot -> water_bucket!
        a.pump(0.15)
        a.send_container_close(a.open_cid)
        a.pump(0.15)
    got_dry_sponge = (a.clear_count("sponge") == 1)
    got_water_bucket = (a.clear_count("water_bucket") == 1)
    res["W23_12_wet_sponge_bucket_quirk"] = {"dried_sponge": got_dry_sponge, "filled_water_bucket": got_water_bucket}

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

    print("\n=== WAVE 23 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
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
    print(f"\nWAVE 23 TOTAL DIFFS: {diffs}")
    for wd in (WORK_V, WORK_C):
        shutil.rmtree(wd, ignore_errors=True)
    sys.exit(0 if diffs == 0 else 1)

if __name__ == "__main__":
    main()
