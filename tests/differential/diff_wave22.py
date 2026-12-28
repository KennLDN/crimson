#!/usr/bin/env python3
"""
Wave 22 Differential Parity Oracle: Official Vanilla 26.4.1 vs Crimson.
Tests 12 multiplayer, combat, potion, projectile, survival-item & dimension mechanics head-to-head:
  W22_01: Two-player drop & pickup (DiffA drops diamond via PlayerAction=4 -> DiffB picks it up!)
  W22_02: Two-player PvP melee damage + Shield blocking (DiffB raises shield -> takes 0 dmg!)
  W22_03: Fire Aspect II sword ignites target & deals fire damage over time
  W22_04: Splash Potion of Poison / Healing affects nearby players (AoE)
  W22_05: Lingering Potion creates AreaEffectCloud & applies Regeneration
  W22_06: Ender Pearl throw teleports player & deals 5.0 fall damage
  W22_07: Totem of Undying in offhand prevents lethal damage, consumes totem & grants Absorption/Regen
  W22_08: Milk Bucket clears active status effects & leaves empty bucket
  W22_09: Golden Apple restores hunger/health & grants Absorption + Regeneration
  W22_10: Hay Bale 80% fall-damage reduction vs stone fall damage + Water 0 fall damage
  W22_11: Snowball damages Blaze (3 HP) & consumes snowball
  W22_12: Live Survival Nether Portal traversal (stand in portal 4s -> enters minecraft:the_nether!)
"""
import math, os, shutil, struct, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/wave22_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/wave22_c")
PORT_V = 26361
PORT_C = 26362


class W22Bot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
        self.active_effects = {}  # effect_id -> (amp, dur)
        self.respawn_dims = []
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
                eff = b.read_varint()
                amp = b.read_varint()
                dur = b.read_varint()
                if eid == self.eid:
                    self.active_effects[eff] = (amp, dur)
            except Exception:
                pass
        elif pid == 80:  # REMOVE_MOB_EFFECT
            try:
                b = ep.Buf(payload)
                eid = b.read_varint()
                eff = b.read_varint()
                if eid == self.eid:
                    self.active_effects.pop(eff, None)
            except Exception:
                pass
        elif pid == 85:  # RESPAWN
            try:
                b = ep.Buf(payload)
                _dim_type = b.read_varint()
                dim_name = b.read_str()
                self.respawn_dims.append(dim_name)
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

    def score_of(self, cmd_str, obj="w22"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.06)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def clear_count(self, item_pred, who=None):
        who = who or self.username
        return self.score_of(f"execute store result score {self.username} w22 run clear {who} {item_pred} 0")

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


def run_suite(name, port):
    a = W22Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    b = W22Bot("DiffB", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    a.peer = b
    pump_both(a, b, 1.5)

    a.cmd("scoreboard objectives add w22 dummy")
    a.cmd("scoreboard objectives setdisplay sidebar w22")
    a.cmd("gamerule keep_inventory true")
    a.cmd("gamerule natural_health_regeneration false")
    a.cmd("difficulty normal")
    a.cmd("time set 6000")
    a.cmd("fill -5 99 -5 40 99 40 stone")
    a.cmd("fill -5 100 -5 40 128 40 air")
    a.cmd("gamemode survival DiffA")
    a.cmd("gamemode survival DiffB")
    pump_both(a, b, 0.3)

    res = {}

    # --- W22_01: Two-player drop & pickup (DiffA drops diamond -> DiffB picks it up) ---
    a.cmd("tp DiffA 4.5 100.0 4.5 0 0", wait=0.15)
    a.cmd("tp DiffB 4.5 100.0 6.5 180 0", wait=0.15)
    pump_both(a, b, 0.2)
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("give DiffA diamond 1")
    a.send_set_held_slot(0)
    pump_both(a, b, 0.15)
    before_drop = set(b.entities.keys())
    a.send_player_action(4, 0, 0, 0, 0)  # DROP_ITEM
    pump_both(a, b, 1.0)
    drop_eid = b.find_nearest_eid(exclude_eids=before_drop | {a.eid, b.eid})
    if drop_eid is not None and drop_eid in b.entities:
        de = b.entities[drop_eid]
        a.cmd(f"tp DiffB {de['x']:.2f} {de['y']:.2f} {de['z']:.2f}", wait=0.2)
    else:
        a.cmd("tp DiffB 4.5 100.0 6.5 180 0", wait=0.2)
    pump_both(a, b, 0.8)
    a_left = a.clear_count("diamond", "DiffA")
    b_got = a.clear_count("diamond", "DiffB")
    res["W22_01_mp_drop_pickup"] = {"a_dropped": a_left == 0, "b_picked_up": b_got == 1}

    # --- W22_02: Two-player PvP melee damage + Shield blocking ---
    a.cmd("tp DiffA 10.5 100.0 4.5 0 0", wait=0.2)
    a.cmd("tp DiffB 10.5 100.0 6.5 180 0", wait=0.2)
    a.cmd("effect give DiffB instant_health 1 10", wait=0.1)
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("give DiffA stone_sword 1")
    a.cmd("give DiffB shield 1")
    a.send_set_held_slot(0); b.send_set_held_slot(0)
    pump_both(a, b, 0.25)
    hp_before_hit = b.health
    # Find DiffB's eid from DiffA's view (or use b.eid)
    b_eid_in_a = b.eid
    a.send_attack(b_eid_in_a)
    pump_both(a, b, 0.6)
    melee_damaged = b.health < hp_before_hit
    # Heal DiffB, raise shield for 0.4s (5 tick warmup in Vanilla!), then DiffA attacks
    a.cmd("effect give DiffB instant_health 1 10", wait=0.1)
    pump_both(a, b, 0.4)
    hp_before_block = b.health
    b.send_use_item(hand=0, yaw=180.0, pitch=0.0)
    pump_both(a, b, 0.45)
    a.send_attack(b_eid_in_a)
    pump_both(a, b, 0.4)
    shield_blocked = (b.health == hp_before_block)
    b.send_player_action(6, 0, 0, 0, 0)  # RELEASE_USE_ITEM
    pump_both(a, b, 0.15)
    res["W22_02_pvp_melee_and_shield"] = {"melee_damaged": melee_damaged, "shield_blocked": shield_blocked}

    # --- W22_03: Fire Aspect II sword ignites target & burns for additional damage ---
    a.cmd("effect give DiffB instant_health 1 10", wait=0.1)
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd('give DiffA wooden_sword[enchantments={"minecraft:fire_aspect":2}] 1')
    a.send_set_held_slot(0)
    pump_both(a, b, 0.4)
    hp0 = b.health
    a.send_attack(b.eid)
    pump_both(a, b, 0.25)
    hp_after_hit = b.health
    pump_both(a, b, 2.5)
    hp_after_burn = b.health
    res["W22_03_fire_aspect_burn"] = {"hit_damaged": hp_after_hit < hp0, "burn_damaged": hp_after_burn < hp_after_hit}

    # --- W22_04: Splash Potion of Swiftness applies speed to both DiffA and nearby DiffB ---
    a.cmd("effect clear DiffA"); a.cmd("effect clear DiffB")
    a.active_effects.clear(); b.active_effects.clear()
    a.cmd("tp DiffA 16.5 100.0 4.5 0 85", wait=0.15)
    a.cmd("tp DiffB 16.5 100.0 5.5 180 0", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd('give DiffA splash_potion[potion_contents={potion:"minecraft:swiftness"}] 1')
    a.send_set_held_slot(0)
    pump_both(a, b, 0.2)
    a.send_use_item(hand=0, yaw=0.0, pitch=85.0)
    pump_both(a, b, 0.8)
    # Speed effect ID = 0 in MC 26.4.1 (0-indexed registry: speed=0, slowness=1, ...)
    a_has_eff = len(a.active_effects) > 0
    b_has_eff = len(b.active_effects) > 0
    res["W22_04_splash_potion_aoe"] = {"a_got_effect": a_has_eff, "b_got_effect": b_has_eff}

    # --- W22_05: Lingering Potion of Regeneration creates AreaEffectCloud ---
    a.cmd("effect clear DiffA"); a.cmd("effect clear DiffB")
    a.active_effects.clear(); b.active_effects.clear()
    a.cmd("tp DiffA 22.5 100.0 4.5 0 85", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd('give DiffA lingering_potion[potion_contents={potion:"minecraft:regeneration"}] 1')
    a.send_set_held_slot(0)
    pump_both(a, b, 0.2)
    a.send_use_item(hand=0, yaw=0.0, pitch=85.0)
    pump_both(a, b, 1.2)
    res["W22_05_lingering_potion_cloud"] = {"got_regen_from_cloud": len(a.active_effects) > 0}

    # --- W22_06: Ender Pearl teleports player & deals 5.0 fall damage ---
    a.cmd("effect clear DiffA")
    a.cmd("effect give DiffA instant_health 1 10", wait=0.1)
    a.cmd("tp DiffA 4.5 100.0 14.5 0 5", wait=0.2)
    a.cmd("clear DiffA")
    a.cmd("give DiffA ender_pearl 1")
    a.send_set_held_slot(0)
    pump_both(a, b, 0.25)
    hp_ep0 = a.health; z_ep0 = a.z
    a.send_use_item(hand=0, yaw=0.0, pitch=5.0)
    pump_both(a, b, 2.5)
    ep_moved = abs(a.z - z_ep0) > 3.0
    ep_dmg = (hp_ep0 - a.health) >= 4.0
    res["W22_06_ender_pearl_tp_dmg"] = {"teleported": ep_moved, "took_5_dmg": ep_dmg}

    # --- W22_07: Totem of Undying in offhand prevents lethal damage ---
    a.cmd("tp DiffA 10.5 100.0 14.5 0 0", wait=0.15)
    a.cmd("effect clear DiffA")
    a.cmd("effect give DiffA instant_health 1 10", wait=0.1)
    a.cmd("clear DiffA")
    a.cmd("item replace entity DiffA weapon.offhand with totem_of_undying 1")
    a.active_effects.clear()
    pump_both(a, b, 0.25)
    a.cmd("damage DiffA 40 generic", wait=0.35)
    pump_both(a, b, 0.35)
    survived = a.health > 0.0
    totem_used = a.clear_count("totem_of_undying", "DiffA") == 0
    got_totem_fx = len(a.active_effects) >= 2
    res["W22_07_totem_of_undying"] = {"survived": survived, "totem_consumed": totem_used, "got_effects": got_totem_fx}

    # --- W22_08: Milk Bucket clears active status effects & leaves empty bucket ---
    a.cmd("effect clear DiffA")
    a.active_effects.clear()
    a.cmd("effect give DiffA speed 30 0", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA milk_bucket 1")
    a.send_set_held_slot(0)
    pump_both(a, b, 0.2)
    had_eff = len(a.active_effects) > 0
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    pump_both(a, b, 2.0)  # drinking takes 32 ticks = 1.6s
    a.send_player_action(6, 0, 0, 0, 0)
    pump_both(a, b, 0.2)
    cleared_eff = len(a.active_effects) == 0
    bkt_cnt = a.clear_count("bucket", "DiffA"); mlk_cnt = a.clear_count("milk_bucket", "DiffA")
    got_bucket = (bkt_cnt == 1)
    res["W22_08_milk_clears_effects"] = {"had_effect": had_eff, "cleared": cleared_eff, "got_empty_bucket": got_bucket}

    # --- W22_09: Golden Apple grants Absorption & Regeneration ---
    a.cmd("effect clear DiffA")
    a.active_effects.clear()
    a.cmd("clear DiffA")
    a.cmd("give DiffA golden_apple 1")
    a.send_set_held_slot(0)
    pump_both(a, b, 0.2)
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    pump_both(a, b, 2.0)  # eating takes 32 ticks = 1.6s
    a.send_player_action(6, 0, 0, 0, 0)
    pump_both(a, b, 0.2)
    gapple_used = a.clear_count("golden_apple", "DiffA") == 0
    gapple_fx = len(a.active_effects) >= 2
    res["W22_09_golden_apple"] = {"consumed": gapple_used, "got_regen_absorption": gapple_fx}

    # --- W22_10: Hay Bale 80% fall reduction vs Stone & Water 0 fall damage ---
    a.cmd("effect clear DiffA")
    a.cmd("effect give DiffA instant_health 1 10", wait=0.1)
    a.cmd("setblock 28 99 18 stone")
    a.cmd("setblock 30 99 18 hay_block")
    a.cmd("fill 31 99 17 33 99 19 stone")
    a.cmd("setblock 32 99 18 water")
    pump_both(a, b, 0.2)
    def sim_fall(tx, tz, fall_h=13.0):
        a.cmd("effect give DiffA instant_health 1 10", wait=0.1)
        a.cmd(f"tp DiffA {tx} {100.0 + fall_h} {tz}", wait=0.15)
        pump_both(a, b, 0.15)
        hp_s = a.health
        dv.simulate_vanilla_fall(a, tx, 100.0 + fall_h, 100.0, tz, False)
        pump_both(a, b, 0.35)
        return round(hp_s - a.health, 1)
    dmg_stone = sim_fall(28.5, 18.5, 13.0)
    dmg_hay = sim_fall(30.5, 18.5, 13.0)
    dmg_water = sim_fall(32.5, 18.5, 13.0)
    res["W22_10_fall_stone_hay_water"] = {
        "stone_damaged": dmg_stone >= 9.0,
        "hay_reduced_80pct": (0.5 <= dmg_hay <= 3.5) and (dmg_hay < dmg_stone * 0.4),
        "water_zero_dmg": dmg_water == 0.0,
    }

    # --- W22_11: Snowball damages Blaze (3 HP) & consumes snowball ---
    a.cmd("tp DiffA 10.5 100.0 24.5 0 0", wait=0.15)
    a.cmd("clear DiffA")
    a.cmd("give DiffA snowball 4")
    a.send_set_held_slot(0)
    before_bz = set(a.entities.keys())
    a.cmd("summon blaze 10.5 100.0 27.0 {NoAI:1b}", wait=0.25)
    bz_eid = a.find_nearest_eid(exclude_eids=before_bz)
    pump_both(a, b, 0.15)
    hp_bz0 = a.entity_meta.get(bz_eid, {}).get(9, 20.0) if bz_eid else 20.0
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    pump_both(a, b, 0.6)
    hp_bz1 = a.entity_meta.get(bz_eid, {}).get(9, 20.0) if bz_eid else 20.0
    sb_used = a.clear_count("snowball", "DiffA") == 3
    a.cmd("kill @e[type=blaze]", wait=0.1)
    res["W22_11_snowball_blaze"] = {"snowball_used": sb_used, "blaze_damaged_3hp": (hp_bz0 - hp_bz1) >= 2.5}

    # --- W22_12: Live Survival Nether Portal traversal (stand inside portal -> enters minecraft:the_nether) ---
    a.cmd("fill 18 100 28 21 104 28 obsidian")
    a.cmd("fill 19 101 28 20 103 28 nether_portal[axis=x]")
    a.respawn_dims.clear()
    a.cmd("tp DiffA 19.5 101.0 28.5", wait=0.15)
    a.send_move_pos(19.5, 101.0, 28.5, on_ground=False)
    # Wait up to 5.5s (80 ticks = 4.0s in survival) for dimension change RESPAWN!
    t_end = time.monotonic() + 5.5
    while time.monotonic() < t_end and not any("nether" in d for d in a.respawn_dims):
        a.send_move_pos(19.5, 101.0, 28.5, on_ground=False)
        pump_both(a, b, 0.15)
    entered_nether = any("nether" in d for d in a.respawn_dims)
    res["W22_12_nether_portal_travel"] = {"entered_nether": entered_nether}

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

    print("\n=== WAVE 22 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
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
    print(f"\nWAVE 22 TOTAL DIFFS: {diffs}")
    for wd in (WORK_V, WORK_C):
        shutil.rmtree(wd, ignore_errors=True)
    sys.exit(0 if diffs == 0 else 1)

if __name__ == "__main__":
    main()
