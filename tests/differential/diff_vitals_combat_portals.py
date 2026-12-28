#!/usr/bin/env python3
"""
Blind-Spot Differential Suite 4 (Official Vanilla 26.4.1 vs Crimson):
  1. Drowning (ankle-deep safe, water_breathing safe, head underwater hurts)
  2. Eating when full (cooked_beef refused vs golden_apple allowed)
  3. Shield blocking from front vs exposed from behind
  4. Broken-bed respawn fallback to world spawn
  5. Bone meal advances wheat crop growth + consumes 1 in Survival
  6. 2-player live chest sync (A deposits diamond -> B sees slot 0 update live)
  7. Creative empty bucket removes water source
  8. Nether portal ignition with flint_and_steel fills frame with nether_portal
"""
import sys, time, math, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as p779

PORT_V = 26461
PORT_C = 26462
WORK_V = Path("/home/kenn/projects/crimson-diff-work/s4_vanilla")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/s4_crimson")

class S4Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.scores = {}
        self.open_cid = 0
        self.open_menu_type = -1
        self.container_slots = {}

    def _handle_play_packet(self, pid, pl):
        try:
            b = p779.Buf(pl)
            if pid == 113:  # SET_SCORE
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            elif pid == 61:  # OPEN_SCREEN
                self.open_cid = b.read_varint()
                self.open_menu_type = b.read_varint()
                self.container_slots[self.open_cid] = {}
            elif pid == 21:  # CONTAINER_SET_SLOT
                cid = b.read_varint()
                _st = b.read_varint()
                slot = struct.unpack(">h", b.read(2))[0]
                cnt = b.read_varint()
                iid = b.read_varint() if cnt > 0 else 0
                self.container_slots.setdefault(cid, {})[slot] = (iid, cnt)
        except Exception:
            pass
        super()._handle_play_packet(pid, pl)

    def score_of(self, cmd_str, obj="s4"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.16)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} s4 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} s4 run clear {self.username} {item_pred} 0"
        )

    def send_release_use(self):
        self.send_player_action(6, 0, 0, 0, face=0)

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.x, self.y, self.z = x, y, z
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()



def run_suite(label, port):
    a = S4Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)
    a.cmd("gamerule advance_time false", wait=0.05)
    a.cmd("gamerule doDaylightCycle false", wait=0.05)
    a.cmd("gamerule spawn_mobs false", wait=0.05)
    a.cmd("gamerule doMobSpawning false", wait=0.05)
    a.cmd("gamerule natural_health_regeneration false", wait=0.05)
    a.cmd("gamerule naturalRegeneration false", wait=0.05)
    a.cmd("gamerule keep_inventory true", wait=0.05)
    a.cmd("gamerule keepInventory true", wait=0.05)
    a.cmd("difficulty normal", wait=0.05)
    a.cmd("time set 6000", wait=0.05)
    a.cmd("scoreboard objectives add s4 dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar s4", wait=0.06)
    a.cmd("fill -10 99 -10 65 99 65 stone", wait=0.10)
    a.cmd("fill -10 100 -10 65 108 65 air", wait=0.10)
    a.cmd("setworldspawn 0 100 0", wait=0.06)
    a.cmd("kill @e[type=!player]", wait=0.06)
    a.pump(0.3)

    res = {}

    # ---- 1. Drowning vs Ankle-Deep vs Water Breathing ----
    d1 = {}
    a.cmd("fill 8 100 8 12 103 12 glass", wait=0.06)
    a.cmd("fill 9 100 9 11 102 11 water", wait=0.06)
    a.cmd("fill 16 100 8 20 100 12 glass", wait=0.06)
    a.cmd("fill 17 100 9 19 100 11 water", wait=0.06)
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.cmd("effect clear DiffA", wait=0.05)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.08)

    # 1a. Ankle-deep (head in air): 4s -> safe (no drown damage; also tests no instant/bogus drown)
    a.cmd("tp DiffA 18.5 100.0 10.5", wait=0.08)
    a.step_pos(18.5, 100.0, 10.5, 0.0, 0.0, True)
    hp0 = a.health
    for _ in range(16):
        a.step_pos(18.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.25)
    d1["ankle_deep_no_drown"] = (a.health >= hp0)

    # 1b. Head underwater WITH water_breathing: 17.5s -> safe!
    a.cmd("effect give DiffA water_breathing 60 0", wait=0.06)
    a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.08)
    hp0 = a.health
    t0 = time.time()
    while time.time() - t0 < 17.5:
        a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, False)
        a.pump(0.5)
    d1["water_breathing_no_drown"] = (a.health >= hp0)

    # 1c. Head underwater WITHOUT water_breathing: 18.5s -> drowns!
    a.cmd("effect clear DiffA", wait=0.06)
    hp0 = a.health
    t0 = time.time()
    while time.time() - t0 < 18.5:
        a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, False)
        a.pump(0.5)
    d1["head_underwater_drowns"] = (a.health < hp0)

    a.cmd("tp DiffA 0.5 100.0 0.5", wait=0.08)
    a.step_pos(0.5, 100.0, 0.5, 0.0, 0.0, True)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.06)
    a.cmd("effect give DiffA saturation 2 10", wait=0.06)
    a.pump(0.4)
    res["1_drowning"] = d1

    # ---- 2. Eating When Full: cooked_beef refused vs golden_apple allowed ----
    f2 = {}
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with cooked_beef 5", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.1 with golden_apple 5", wait=0.06)
    a.send_set_held_slot(0)
    a.pump(0.15)
    a.send_use_item(hand=0)
    for _ in range(22):
        a.step_pos(0.5, 100.0, 0.5, 0.0, 0.0, True)
        a.pump(0.10)
    a.send_release_use()
    a.pump(0.25)
    beef_left = a.clear_count("cooked_beef")
    f2["full_hunger_refuses_beef"] = (beef_left == 5)

    a.send_set_held_slot(1)
    a.pump(0.15)
    a.send_use_item(hand=0)
    for _ in range(22):
        a.step_pos(0.5, 100.0, 0.5, 0.0, 0.0, True)
        a.pump(0.10)
    a.send_release_use()
    a.pump(0.25)
    gap_left = a.clear_count("golden_apple")
    f2["full_hunger_allows_golden_apple"] = (gap_left == 4)
    print(f"  [{label}] eating debug: food={a.food} beef_left={beef_left} gap_left={gap_left}")
    res["2_eating_full"] = f2

    # ---- 3. Shield Blocking Front vs Exposed Behind ----
    s3 = {}
    a.cmd("effect clear DiffA", wait=0.06)
    a.cmd("effect give DiffA instant_health 1 10", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with shield 1", wait=0.06)
    a.cmd("fill 29 100 9 31 102 14 stone", wait=0.06)
    a.cmd("fill 30 100 10 30 101 13 air", wait=0.06)
    a.cmd("tp DiffA 30.5 100.0 10.5", wait=0.08)
    a.send_set_held_slot(0)
    a.step_pos(30.5, 100.0, 10.5, 0.0, 0.0, True)
    a.send_use_item(hand=0, yaw=0.0, pitch=0.0)
    a.pump(0.45)  # 5-tick shield raise delay
    hp_f = a.health
    a.cmd("summon minecraft:zombie 30.5 100.0 12.2", wait=0.08)
    for _ in range(10):
        a.step_pos(30.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.25)
    s3["shield_blocks_front_zombie"] = (a.health >= hp_f)

    # Turn around (yaw=180 -> back to zombie at +Z!)
    hp_b = a.health
    for _ in range(12):
        a.step_pos(30.5, 100.0, 10.5, 180.0, 0.0, True)
        a.pump(0.25)
    s3["shield_exposed_from_behind"] = (a.health < hp_b)
    a.send_release_use()
    a.cmd("kill @e[type=zombie]", wait=0.06)
    a.cmd("fill 29 100 9 31 102 14 air", wait=0.06)
    res["3_shield"] = s3

    # ---- 4. Broken Bed Respawn Fallback to World Spawn ----
    b4 = {}
    a.cmd("effect give DiffA instant_health 1 10", wait=0.06)
    a.cmd("tp DiffA 50.5 100.0 50.5", wait=0.08)
    a.step_pos(50.5, 100.0, 50.5, -90.0, 0.0, True)
    a.cmd("setblock 52 100 50 red_bed[facing=east,part=foot]", wait=0.06)
    a.cmd("setblock 53 100 50 red_bed[facing=east,part=head]", wait=0.06)
    a.send_use_item_on(52, 100, 50, face=1, hand=0)
    a.pump(0.35)
    # Break the bed!
    a.cmd("setblock 52 100 50 air", wait=0.06)
    a.cmd("setblock 53 100 50 air", wait=0.06)
    a.cmd("kill DiffA", wait=0.25)
    a.send_client_command(0)
    a.pump(0.65)
    d_ws = math.hypot(a.x - 0.5, a.z - 0.5)
    d_bed = math.hypot(a.x - 52.5, a.z - 50.5)
    b4["broken_bed_falls_back_to_world_spawn"] = (d_ws < 14.0 and d_bed > 25.0)
    res["4_broken_bed_respawn"] = b4

    # ---- 5. Bone Meal on Wheat + 6. 2-Player Live Chest Sync + 7. Creative Bucket + 8. Nether Portal ----
    m5 = {}
    a.cmd("gamemode survival DiffA", wait=0.06)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with bone_meal 4", wait=0.06)
    a.send_set_held_slot(0)
    a.cmd("setblock 4 99 4 water", wait=0.05)
    a.cmd("setblock 5 99 4 farmland[moisture=7]", wait=0.05)
    a.cmd("setblock 5 100 4 wheat[age=0]", wait=0.05)
    a.cmd("tp DiffA 5.5 100.0 5.5", wait=0.08)
    a.step_pos(5.5, 100.0, 5.5, 180.0, 45.0, True)
    a.send_use_item_on(5, 100, 4, face=1, hand=0)
    a.pump(0.35)
    m5["bonemeal_grew_wheat"] = (not a.block_is(5, 100, 4, "wheat[age=0]")) and a.block_is(5, 100, 4, "wheat")
    m5["bonemeal_consumed_one"] = (a.clear_count("bone_meal") == 3)

    # 6. 2-Player live chest sync
    b = S4Bot("DiffB", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.2, stop_fn=lambda: len(b.chunks) >= 4 and b.eid > 0)
    a.cmd("setblock 2 100 4 chest[facing=south]", wait=0.06)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond 3", wait=0.06)
    a.cmd("tp DiffA 2.5 100.0 6.0", wait=0.06)
    a.cmd("tp DiffB 3.5 100.0 6.0", wait=0.06)
    a.step_pos(2.5, 100.0, 6.0, 180.0, 0.0, True)
    b.step_pos(3.5, 100.0, 6.0, 180.0, 0.0, True)
    a.open_cid = 0; b.open_cid = 0
    a.send_use_item_on(2, 100, 4, face=3, hand=0)
    b.send_use_item_on(2, 100, 4, face=3, hand=0)
    a.pump(0.35); b.pump(0.35)
    if a.open_cid > 0:
        a.send_container_click(a.open_cid, 54, button=0, mode=1, state_id=1)
    a.pump(0.30); b.pump(0.45)
    slot0_b = b.open_slots.get(0) or {}
    m5["mp_chest_live_sync"] = (a.open_cid > 0 and b.open_cid > 0 and slot0_b.get("count", 0) == 3)
    if a.open_cid > 0: a.send_container_close(a.open_cid)
    if b.open_cid > 0: b.send_container_close(b.open_cid)
    b.close()

    # 7. Creative empty bucket removes water source
    a.cmd("gamemode creative DiffA", wait=0.06)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with bucket 1", wait=0.06)
    a.send_set_held_slot(0)
    a.cmd("setblock 2 100 8 water[level=0]", wait=0.06)
    a.cmd("tp DiffA 2.5 100.0 10.5", wait=0.08)
    a.step_pos(2.5, 100.0, 10.5, 180.0, 29.2, True)
    a.send_use_item(hand=0, yaw=180.0, pitch=29.2)
    a.pump(0.35)
    m5["creative_bucket_scoops_water"] = a.block_is(2, 100, 8, "air")

    # 8. Nether portal ignition with flint_and_steel
    a.cmd("fill 2 100 16 5 104 16 obsidian", wait=0.06)
    a.cmd("fill 3 101 16 4 103 16 air", wait=0.06)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with flint_and_steel 1", wait=0.06)
    a.send_set_held_slot(0)
    a.cmd("tp DiffA 3.5 100.0 18.0", wait=0.08)
    a.step_pos(3.5, 100.0, 18.0, 180.0, 0.0, True)
    a.send_use_item_on(3, 100, 16, face=1, hand=0)
    a.pump(0.40)
    m5["nether_portal_ignites"] = a.block_is(3, 101, 16, "nether_portal") and a.block_is(4, 103, 16, "nether_portal")
    res["5_misc_mechanics"] = m5

    a.close()
    return res

def main():
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Blind-Spot Suite 4 (Vitals/Combat/Portals)...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Running on Vanilla...")
        v_res = run_suite("vanilla", PORT_V)
        print("Running on Crimson...")
        c_res = run_suite("crimson", PORT_C)

        print("\n================ BLIND-SPOT SUITE 4: VITALS/COMBAT/PORTALS (VANILLA vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            print(f"\n[{sec}]")
            for k in v_res[sec]:
                vv = v_res[sec][k]
                cv = c_res[sec][k]
                tag = "MATCH" if vv == cv else "DIFF "
                if vv != cv:
                    diffs.append(f"{sec}.{k}: vanilla={vv} vs crimson={cv}")
                print(f"  {tag} {k:40s} vanilla={str(vv):8s} crimson={str(cv)}")
        print(f"\nTOTAL SUITE 4 DIFFS: {len(diffs)}")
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
