#!/usr/bin/env python3
"""
Blind-Spot Differential Suite 2: Inventory, Combat, Beds, Death, Survival Vitals,
Multiplayer Sync, Boats & Animal Breeding vs Official Vanilla 26.4.1!
"""
import math, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/surv_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/surv_c")
PORT_V = 26441
PORT_C = 26442


class SurvBot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
        self.equip_events = []      # (eid, [(slot, has_item)])
        self.block_updates = []     # (x, y, z, state)
        self.rem_eids = set()
        self.closed_containers = 0
        self.open_cid = 0
        self.swing_eids = []
        self.exp_count = 0
        self.effect_removed = []
        self.last_day_time = None

    def _handle_play_packet(self, pid, payload):
        try:
            b = ep.Buf(payload)
            if pid == 113:  # SET_SCORE
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 105:  # SET_EQUIPMENT
                eid = b.read_varint()
                slots = []
                while True:
                    sb = b.read_u8()
                    slot = sb & 0x7F
                    cnt = b.read_varint()
                    slots.append((slot, cnt > 0))
                    if not (sb & 0x80):
                        break
                    # remaining item fields could follow; stop parsing after recording first slot
                    break
                self.equip_events.append((eid, slots))
            elif pid == 8:  # BLOCK_UPDATE
                x, y, z = b.read_pos()
                st = b.read_varint()
                self.block_updates.append((x, y, z, st))
            elif pid == 79:  # REMOVE_ENTITIES
                n = b.read_varint()
                for _ in range(n):
                    self.rem_eids.add(b.read_varint())
            elif pid == 18:  # CONTAINER_CLOSE
                self.closed_containers += 1
                self.open_cid = 0
            elif pid == 61:  # OPEN_SCREEN
                self.open_cid = b.read_varint()
            elif pid == 124:  # SWING_ANIMATION
                eid = b.read_varint()
                self.swing_eids.append(eid)
            elif pid == 37:  # EXPLODE
                self.exp_count += 1
            elif pid == 80:  # REMOVE_MOB_EFFECT
                eid = b.read_varint(); eff = b.read_varint()
                self.effect_removed.append((eid, eff))
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.10):
        self.send_command(text)
        self.pump(wait)

    def ensure_alive(self):
        if self.health <= 0.0:
            self.send_client_command(0)
            self.pump(0.35)

    def score_of(self, cmd_str, obj="sv"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} sv 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} sv run clear {self.username} {item_pred} 0"
        )

    def count_entities(self, sel):
        return self.score_of(
            f"execute store result score {self.username} sv if entity {sel}"
        )

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()

    def find_mob_near(self, tx, ty, tz, r=6.0, exclude=()):
        best = None
        for eid, hist in self.entity_pos_hist.items():
            if eid == self.eid or eid in exclude or not hist or eid not in self.entities:
                continue
            _, _, x, y, z, _, _ = hist[-1]
            d2 = (x - tx) ** 2 + (y - ty) ** 2 + (z - tz) ** 2
            if d2 <= r * r and (best is None or d2 < best[0]):
                best = (d2, eid)
        return best[1] if best else None


def run_suite(name, port):
    a = SurvBot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add sv dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar sv", wait=0.06)
    a.cmd("gamerule keep_inventory true", wait=0.06)
    a.cmd("gamerule natural_health_regeneration false", wait=0.06)
    a.cmd("gamerule spawn_mobs false", wait=0.06)
    a.cmd("gamerule do_mob_spawning false", wait=0.06)
    a.cmd("difficulty normal", wait=0.06)
    a.cmd("time set 6000", wait=0.06)
    a.cmd("weather clear", wait=0.06)
    a.cmd("fill -5 99 -5 55 99 55 stone", wait=0.18)
    a.cmd("fill -5 100 -5 55 115 55 air", wait=0.18)
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.10)
    a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)
    a.pump(0.2)

    b = SurvBot("DiffB", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.2, stop_fn=lambda: len(b.chunks) >= 4 and b.eid > 0)
    a.cmd("gamemode survival DiffB", wait=0.08)
    a.cmd("tp DiffB 13.5 100.0 10.5", wait=0.10)
    b.step_pos(13.5, 100.0, 10.5, 90.0, 0.0, True)
    a.pump(0.3); b.pump(0.3)

    res = {}

    # =========================================================================
    # 1. MULTIPLAYER SYNC (EQUIPMENT, SURVIVAL ARMOR CLICK, BLOCKS, SNEAK, SWING, CHEST BREAK)
    # =========================================================================
    mp = {}
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_sword 1", wait=0.08)
    a.cmd("item replace entity DiffA hotbar.1 with diamond_chestplate 1", wait=0.08)
    a.pump(0.2); b.pump(0.2)

    # 1a. Hotbar switch broadcasts SET_EQUIPMENT to DiffB
    a.send_set_held_slot(2)
    a.pump(0.1); b.pump(0.1)
    b.equip_events.clear()
    a.send_set_held_slot(0)
    a.pump(0.2); b.pump(0.3)
    mp["mp_hotbar_switch_equip_sync"] = any(eid == a.eid for eid, _ in b.equip_events)

    # 1b. Survival inventory shift-click equip diamond_chestplate (slot 37 -> slot 6 chest!)
    b.equip_events.clear()
    a.send_container_click(0, 37, button=0, mode=1, state_id=1)  # Shift-click hotbar.1 -> chest armor!
    a.pump(0.25); b.pump(0.35)
    mp["mp_surv_armor_click_equip_sync"] = any(eid == a.eid for eid, _ in b.equip_events)

    # 1c. Offhand swap (F key = PLAYER_ACTION status 6 in Vanilla? Wait: check MC 26.4.1 ordinal!)
    # Check PLAYER_ACTION offhand swap (we'll test swing & block update too)
    b.swing_eids.clear()
    a.send_punch()
    a.pump(0.2); b.pump(0.3)
    mp["mp_swing_broadcast"] = (a.eid in b.swing_eids)

    # 1d. Block place/break sync
    b.block_updates.clear()
    a.cmd("setblock 12 100 10 gold_block", wait=0.10)
    b.pump(0.25)
    mp["mp_block_update_sync"] = any((x, y, z) == (12, 100, 10) for x, y, z, _ in b.block_updates)
    a.cmd("setblock 12 100 10 air", wait=0.06)

    # 1e. Concurrent chest break: DiffB opens chest with 3 diamonds; DiffA breaks it -> DiffB's GUI closes & diamonds drop!
    a.cmd("setblock 12 100 11 chest", wait=0.06)
    a.cmd("item replace block 12 100 11 container.0 with diamond 3", wait=0.08)
    a.cmd("clear DiffB", wait=0.06)
    b.closed_containers = 0
    b.open_cid = 0
    b.send_use_item_on(12, 100, 11, face=5, hand=0)
    b.pump(0.30); a.pump(0.15)
    mp["mp_chest_opened_by_b"] = (b.open_cid > 0)
    # DiffA breaks chest in Creative (empty hand slot 2, not diamond sword!)
    a.cmd("gamemode creative DiffA", wait=0.06)
    a.send_set_held_slot(2)
    a.pump(0.08)
    a.send_player_action(0, 12, 100, 11, face=4)
    a.pump(0.25); b.pump(0.35)
    mp["mp_chest_break_closed_b_gui"] = (b.closed_containers > 0)
    # DiffB tries to shift-click slot 0 of the closed container -> steals 0 diamonds!
    if b.open_cid > 0:
        b.send_container_click(b.open_cid, 0, button=0, mode=1, state_id=1)
        b.pump(0.25)
    a.cmd("gamemode survival DiffA", wait=0.06)
    # DiffA walks onto (12.5, 100, 11.5) -> picks up the 3 dropped diamonds!
    a.cmd("clear DiffA", wait=0.06)
    a.step_pos(12.5, 100.0, 11.5, 0.0, 0.0, True)
    a.pump(0.55)
    mp["chest_break_dropped_3_diamonds"] = (a.clear_count("diamond") + b.clear_count("diamond") == 3)
    res["1_multiplayer_and_containers"] = mp

    # =========================================================================
    # 2. INVENTORY CLICKS, EATING/DRINKING, TOOL DURABILITY & DEATH DROPS
    # =========================================================================
    inv = {}
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("kill @e[type=!player]", wait=0.06)

    # 2a. Shift-click raw_iron + coal into Furnace -> auto-routes to input (0) and fuel (1)!
    a.cmd("setblock 15 100 10 furnace[facing=west]", wait=0.06)
    a.cmd("tp DiffA 13.5 100.0 10.5", wait=0.08)
    a.step_pos(13.5, 100.0, 10.5, -90.0, 0.0, True)
    a.cmd("item replace entity DiffA hotbar.0 with raw_iron 1", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.1 with coal 1", wait=0.06)
    a.open_cid = 0
    a.send_use_item_on(15, 100, 10, face=4, hand=0)
    a.pump(0.25)
    fcid = a.open_cid
    if fcid > 0:
        # Furnace menu: slots 0=input, 1=fuel, 2=output, 3..29=main, 30..38=hotbar!
        a.send_container_click(fcid, 30, button=0, mode=1, state_id=1)  # shift-click raw_iron
        a.pump(0.15)
        a.send_container_click(fcid, 31, button=0, mode=1, state_id=2)  # shift-click coal
        a.pump(0.15)
        a.send_container_close(fcid)
    a.pump(0.45)
    inv["furnace_shift_click_lit"] = a.block_is(15, 100, 10, "furnace[lit=true]")
    a.cmd("setblock 15 100 10 air", wait=0.05)

    # 2b. Tool durability: wooden_pickaxe with 1 durability left (damage=58/59) breaks on 1 stone!
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("setblock 15 100 12 stone", wait=0.06)
    a.cmd("give DiffA wooden_pickaxe[damage=58] 1", wait=0.08)
    a.send_set_held_slot(0)
    a.step_pos(13.5, 100.0, 12.5, -90.0, 0.0, True)
    a.send_player_action(0, 15, 100, 12, face=4)
    a.pump(1.25)
    a.send_player_action(3, 15, 100, 12, face=4)
    a.pump(0.25)
    inv["tool_broke_stone"] = a.block_is(15, 100, 12, "air")
    inv["tool_snapped_at_0_durability"] = (a.clear_count("wooden_pickaxe") == 0)

    # 2c. Drinking Milk Bucket clears Speed effect and returns empty bucket!
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("effect give DiffA speed 60 1", wait=0.08)
    a.cmd("item replace entity DiffA hotbar.0 with milk_bucket 1", wait=0.08)
    a.send_set_held_slot(0)
    a.effect_removed.clear()
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    a.pump(1.9)  # 32 ticks = 1.6s drink time
    inv["milk_returned_empty_bucket"] = (a.clear_count("bucket") == 1 and a.clear_count("milk_bucket") == 0)
    inv["milk_cleared_effect"] = any(eid == a.eid for eid, _ in a.effect_removed)

    # 2d. Death drops with keep_inventory=false!
    a.cmd("gamerule keep_inventory false", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with emerald 5", wait=0.08)
    a.cmd("item replace entity DiffA armor.head with iron_helmet 1", wait=0.08)
    a.cmd("tp DiffA 18.5 100.0 18.5", wait=0.10)
    a.step_pos(18.5, 100.0, 18.5, 0.0, 0.0, True)
    a.cmd("kill DiffA", wait=0.25)
    a.send_client_command(0)  # Respawn!
    a.pump(0.45)
    inv["death_cleared_inv_when_keepinv_false"] = (a.clear_count("emerald") == 0 and a.clear_count("iron_helmet") == 0)
    a.cmd("tp DiffA 18.5 100.0 18.5", wait=0.10)
    for ox_d, oz_d in ((0.0, 0.0), (0.8, 0.0), (-0.8, 0.0), (0.0, 0.8), (0.0, -0.8)):
        a.step_pos(18.5 + ox_d, 100.0, 18.5 + oz_d, 0.0, 0.0, True)
        a.pump(0.18)
    a.pump(0.35)
    inv["death_dropped_items_recoverable"] = (a.clear_count("emerald") == 5 and a.clear_count("iron_helmet") == 1)
    a.cmd("gamerule keep_inventory true", wait=0.06)
    res["2_inv_durability_milk_death"] = inv

    # =========================================================================
    # 3. COMBAT (KNOCKBACK DIRECTION, ENDER PEARL, SHIELD), BEDS & SURVIVAL VITALS
    # =========================================================================
    cb = {}
    a.cmd("kill @e[type=!player]", wait=0.08)
    a.cmd("effect clear DiffA", wait=0.06)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.08)
    a.cmd("effect give DiffA saturation 1 10", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)

    # 3a. Knockback direction: player at (20.5, 100, 20.5) looking South (+Z) hits Pig at (20.5, 100, 22.3) -> Pig moves +Z!
    a.cmd("tp DiffA 20.5 100.0 20.5", wait=0.08)
    a.step_pos(20.5, 100.0, 20.5, 0.0, 0.0, True)
    a.cmd("summon minecraft:pig 20.5 100.0 22.3", wait=0.15)
    peid = a.find_mob_near(20.5, 100.0, 22.3, r=3.0, exclude=(b.eid,))
    z_before = a.entity_pos_hist[peid][-1][4] if peid and peid in a.entity_pos_hist else 22.3
    if peid:
        a.send_attack(peid)
    a.pump(0.40)
    z_after = a.entity_pos_hist[peid][-1][4] if peid and peid in a.entity_pos_hist else z_before
    cb["knockback_pushes_away_plus_z"] = (z_after > z_before + 0.15)
    a.cmd("kill @e[type=!player]", wait=0.06)

    # 3b. Ender Pearl teleports thrower & deals ~5 HP fall damage in Survival!
    a.cmd("tp DiffA 20.5 100.0 20.5", wait=0.08)
    a.step_pos(20.5, 100.0, 20.5, 0.0, 20.0, True)  # look South (+Z) slightly down
    a.cmd("item replace entity DiffA hotbar.0 with ender_pearl 1", wait=0.08)
    a.send_set_held_slot(0)
    a.pump(0.10)
    hp0 = a.health
    z0 = a.z
    a.send_use_item(hand=0, yaw=0.0, pitch=20.0)
    a.pump(1.4)
    cb["ender_pearl_teleported"] = (a.z > z0 + 3.0)
    cb["ender_pearl_dealt_5dmg"] = (hp0 - a.health >= 4.0)

    # 3c. Natural Health Regeneration when full hunger!
    a.cmd("gamerule natural_health_regeneration true", wait=0.06)
    a.cmd("tp DiffA 20.5 100.0 20.5", wait=0.08)
    a.step_pos(20.5, 100.0, 20.5, 0.0, 0.0, True)
    a.cmd("effect give DiffA saturation 1 10", wait=0.08)
    a.cmd("damage DiffA 6", wait=0.10)
    hp_low = a.health
    a.pump(2.0)
    cb["natural_regen_heals"] = (a.health > hp_low + 0.5)
    a.cmd("gamerule natural_health_regeneration false", wait=0.06)

    # 3d. Bed Sleep at Night skips to morning (if only 1 player -> disconnect DiffB first after MP disconnect test!)
    # First test DiffB disconnect cleanup -> DiffA receives REMOVE_ENTITIES!
    b_eid = b.eid
    a.rem_eids.clear()
    b.close()
    a.pump(0.6)
    cb["mp_disconnect_removed_entity"] = (b_eid in a.rem_eids)

    # Now DiffA is alone -> sleep in bed at Night!
    a.cmd("time set 18000", wait=0.08)
    a.cmd("setblock 22 100 20 red_bed[facing=east,part=foot]", wait=0.06)
    a.cmd("setblock 23 100 20 red_bed[facing=east,part=head]", wait=0.06)
    a.cmd("tp DiffA 21.5 100.0 20.5", wait=0.08)
    a.step_pos(21.5, 100.0, 20.5, -90.0, 10.0, True)
    a.send_use_item_on(22, 100, 20, face=1, hand=0)
    a.pump(6.5)  # Vanilla sleeps 100 ticks (5.0s) then skips to morning!
    t_day = (a.time_updates[-1]["clocks"][0][0] % 24000) if a.time_updates and 0 in a.time_updates[-1].get("clocks", {}) else -1
    cb["bed_night_skips_to_morning"] = (0 <= t_day < 1500)

    # 3e. Boat place + break drops oak_boat item!
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with oak_boat 1", wait=0.08)
    a.send_set_held_slot(0)
    a.cmd("tp DiffA 25.5 100.0 25.5", wait=0.08)
    a.step_pos(25.5, 100.0, 25.5, -90.0, 35.0, True)
    a.send_use_item_on(27, 99, 25, face=1, hand=0)
    a.send_use_item(hand=0, yaw=-90.0, pitch=35.0)
    a.pump(0.30)
    cb["boat_placed_entity"] = (a.count_entities("@e[type=oak_boat]") >= 1)

    # 3f. Cow breeding: 2 cows + feed wheat -> 3rd cow spawns!
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with wheat 4", wait=0.08)
    a.send_set_held_slot(0)
    a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.08)
    a.step_pos(30.5, 100.0, 30.5, 0.0, 0.0, True)
    a.cmd("summon minecraft:cow 30.2 100.0 32.0", wait=0.10)
    a.cmd("summon minecraft:cow 30.8 100.0 32.0", wait=0.10)
    a.pump(0.20)
    cows = [eid for eid, hist in a.entity_pos_hist.items()
            if eid != a.eid and eid in a.entities and hist and math.hypot(hist[-1][2]-30.5, hist[-1][4]-32.0) < 4.0]
    for ceid in cows[:2]:
        a.send_interact_entity(ceid, hand=0)
        a.pump(0.15)
    a.pump(2.5)
    cb["cow_breeding_spawned_baby"] = (a.count_entities("@e[type=cow]") >= 3)

    res["3_combat_beds_boats_breeding"] = cb
    a.close()
    return res


def main():
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Blind-Spot Suite 2 (Survival/Combat/MP)...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Running on Vanilla...")
        v_res = run_suite("vanilla", PORT_V)
        print("Running on Crimson...")
        c_res = run_suite("crimson", PORT_C)

        print("\n================ BLIND-SPOT SUITE 2: SURVIVAL/COMBAT/MP (VANILLA vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            vv = v_res[sec]; cv = c_res.get(sec, {})
            print(f"\n[{sec}]")
            for k in vv:
                eq = (vv[k] == cv.get(k))
                mark = "MATCH" if eq else "DIFF "
                if not eq:
                    diffs.append((sec, k, vv[k], cv.get(k)))
                print(f"  {mark} {k:38s} vanilla={vv[k]!r:8s} crimson={cv.get(k)!r}")
        print(f"\nTOTAL SUITE 2 DIFFS: {len(diffs)}")
        for s, k, vv, cv in diffs:
            print(f"  - {s}.{k}: vanilla={vv!r} vs crimson={cv!r}")
        sys.exit(1 if diffs else 0)
    finally:
        for p in (v_proc, c_proc):
            if p:
                try:
                    p.terminate(); p.wait(timeout=8)
                except Exception:
                    p.kill()
        for f in (v_log, c_log):
            if f:
                f.close()


if __name__ == "__main__":
    main()
