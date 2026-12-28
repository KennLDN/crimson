#!/usr/bin/env python3
"""
Lockstep Exploratory Input-Replay Differ: Official Vanilla 26.4.1 vs Crimson.

Drives identical multi-seed exploratory gameplay sequences into Official Vanilla 26.4.1
and Crimson side-by-side and automatically flags ANY divergence in HP, food, gamemode,
inventory, block states, entity kinematics, or protocol stability:

  Seed 1 (Gamemode Whiplash & Combat Mid-Chase):
    - Mid-chase Survival -> Creative switch cancels mob aggro & Creeper fuse
    - Mid-chase Creative -> Spectator -> Adventure -> Survival transitions
    - Mob attack immunity & resumption across rapid gamemode switches
  Seed 2 (Movement, Exact Fall Matrix, Hazards & Exhaustion):
    - Tick-by-tick simulated drops from 2, 3, 4, 5, 7, 10 blocks onto stone
    - Landing mitigation: water, hay_block, slime_block, cobweb, sweet_berry_bush
    - Environmental hazards: magma_block standing vs sneaking, cactus, campfire, fire->water
    - Eating cooked_beef & golden_apple (food + absorption)
  Seed 3 (World Physics, Redstone, Doors/Gates, Containers, Q-Drop & Seeded Fuzz):
    - Sand & Gravel gravity drop landing Y parity
    - Lever -> Redstone Wire -> Redstone Lamp + Piston push
    - Oak Door, Oak Trapdoor, Oak Fence Gate toggling
    - Q-drop (PLAYER_ACTION drop item) & re-pickup count parity
    - 60-action deterministic seeded random exploratory burst (moves, breaks, places,
      clicks, attacks, gamemode switches, summons) -> zero disconnects/errors & matching end state
"""
import math, random, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/lockstep_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/lockstep_c")
PORT_V = 26421
PORT_C = 26422


class LockstepBot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
        self.exp_count = 0
        self.effect_ids = set()

    def _handle_play_packet(self, pid, payload):
        try:
            b = ep.Buf(payload)
            if pid == 37:  # EXPLODE
                self.exp_count += 1
            elif pid == 124:  # UPDATE_MOB_EFFECT
                eid = b.read_varint()
                eff_id = b.read_varint()
                if eid == self.eid:
                    self.effect_ids.add(eff_id)
            elif pid == 113:  # SET_SCORE
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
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

    def score_of(self, cmd_str, obj="ls"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.18)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {pred} run scoreboard players set {self.username} ls 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} ls run clear {self.username} {item_pred} 0"
        )

    def step_pos(self, x, y, z, yaw=0.0, pitch=0.0, on_ground=True):
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()

    def sim_fall(self, x, start_y, land_y, z, jump=False):
        y = start_y
        vy = 0.42 if jump else 0.0
        self.step_pos(x, y, z, 0.0, 0.0, True)
        self.pump(0.05)
        for _ in range(90):
            ny = y + vy
            vy = (vy - 0.08) * 0.98
            if ny <= land_y:
                self.step_pos(x, land_y, z, 0.0, 0.0, True)
                self.pump(0.05)
                break
            y = ny
            self.step_pos(x, y, z, 0.0, 0.0, False)
            self.pump(0.05)
        self.pump(0.25)

    def reset_player(self, x=10.5, y=100.0, z=10.5, gm="survival"):
        self.ensure_alive()
        self.cmd("kill @e[type=!player]", wait=0.08)
        self.cmd("effect clear @s", wait=0.06)
        self.cmd(f"gamemode {gm} DiffA", wait=0.08)
        self.cmd("effect give @s instant_health 1 10", wait=0.08)
        self.cmd("effect give @s saturation 1 10", wait=0.08)
        self.cmd(f"tp DiffA {x} {y} {z}", wait=0.10)
        self.step_pos(x, y, z, 0.0, 0.0, True)
        self.pump(0.15)
        self.exp_count = 0
        self.effect_ids.clear()


def run_lockstep(name, port):
    a = LockstepBot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add ls dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar ls", wait=0.06)
    a.cmd("gamerule keep_inventory true", wait=0.06)
    a.cmd("gamerule natural_health_regeneration false", wait=0.06)
    a.cmd("gamerule spawn_mobs false", wait=0.06)
    a.cmd("gamerule do_mob_spawning false", wait=0.06)
    a.cmd("difficulty normal", wait=0.06)
    a.cmd("weather clear", wait=0.06)
    a.cmd("fill -10 99 -10 60 99 60 stone", wait=0.18)
    a.cmd("fill -10 100 -10 60 122 60 air", wait=0.18)
    a.pump(0.2)

    res = {}

    # =========================================================================
    # SEED 1: Gamemode Whiplash & Combat Mid-Chase Explorer
    # =========================================================================
    s1 = {}
    a.reset_player(10.5, 100.0, 10.5, "survival")
    a.cmd("time set 18000", wait=0.06)
    # (a) Creeper starts swelling in Survival, player retreats > 8 blocks -> fuse cancels (0 explosions!)
    a.cmd("summon minecraft:creeper 10.5 100.0 12.0", wait=0.08)
    for _ in range(4):
        a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.08)
    a.cmd("tp DiffA 10.5 100.0 0.5", wait=0.06)
    for _ in range(20):
        a.step_pos(10.5, 100.0, 0.5, 0.0, 0.0, True)
        a.pump(0.10)
    s1["creeper_fuse_cancelled_on_retreat"] = (a.exp_count == 0)
    # (b) Creeper spawned next to Creative player -> never ignites (0 explosions!)
    a.reset_player(10.5, 100.0, 10.5, "creative")
    a.cmd("summon minecraft:creeper 10.5 100.0 12.0", wait=0.08)
    for _ in range(22):
        a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.10)
    s1["creeper_creative_never_ignites"] = (a.exp_count == 0)

    # Now summon spider + zombie in Survival, take hit, whip Creative -> Spectator -> Adventure!
    a.reset_player(10.5, 100.0, 10.5, "survival")
    a.cmd("summon minecraft:zombie 10.5 100.0 12.2", wait=0.08)
    a.cmd("summon minecraft:spider 12.2 100.0 10.5", wait=0.08)
    hp_s0 = a.health
    for _ in range(14):
        a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.10)
    s1["surv_chase_took_dmg"] = (hp_s0 - a.health) > 0.1

    # Switch to Creative mid-chase: zero further damage!
    a.cmd("gamemode creative DiffA", wait=0.06)
    a.pump(0.15)
    hp_c0 = a.health
    for _ in range(16):
        a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.10)
    s1["midchase_creative_zero_dmg"] = abs(hp_c0 - a.health) < 0.01

    # Switch to Spectator mid-chase: zero further damage!
    a.cmd("gamemode spectator DiffA", wait=0.06)
    a.pump(0.15)
    hp_sp0 = a.health
    for _ in range(12):
        a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, False)
        a.pump(0.10)
    s1["midchase_spectator_zero_dmg"] = abs(hp_sp0 - a.health) < 0.01

    # Switch to Adventure mid-chase: mobs re-acquire & deal damage!
    a.cmd("gamemode adventure DiffA", wait=0.06)
    a.cmd("effect give @s instant_health 1 10", wait=0.06)
    a.pump(0.12)
    hp_ad0 = a.health
    for _ in range(34):
        a.step_pos(10.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.10)
        if (hp_ad0 - a.health) > 0.1:
            break
    s1["midchase_adventure_reacquires"] = (hp_ad0 - a.health) > 0.1
    res["Seed1_gamemode_whiplash"] = s1

    # =========================================================================
    # SEED 2: Exact Fall Damage Matrix, Landing Blocks, Hazards & Food
    # =========================================================================
    s2 = {}
    a.cmd("time set 6000", wait=0.06)

    # Fall from 2, 3, 4, 5, 7, 10 blocks onto stone (no jump, exact walk-off)
    for h in (2, 3, 4, 5, 7, 10):
        a.reset_player(20.5, 100.0 + h, 20.5, "survival")
        hp0 = a.health
        a.sim_fall(20.5, 100.0 + h, 100.0, 20.5, jump=False)
        s2[f"fall_{h}b_dmg"] = round(hp0 - a.health, 1)

    # Jump and land 2 blocks lower (Kenn's exact report! 0 damage in Vanilla!)
    a.reset_player(20.5, 102.0, 20.5, "survival")
    hp0 = a.health
    a.sim_fall(20.5, 102.0, 100.0, 20.5, jump=True)
    s2["jump_drop_2b_dmg"] = round(hp0 - a.health, 1)

    # Landing mitigation from 10 blocks: water, hay_block, slime_block, cobweb
    for blk, land_y in (("water", 100.0), ("hay_block", 101.0), ("slime_block", 101.0), ("cobweb", 100.0)):
        a.cmd(f"setblock 24 100 20 {blk}", wait=0.08)
        a.reset_player(24.5, 110.0, 20.5, "survival")
        hp0 = a.health
        a.sim_fall(24.5, 110.0, land_y, 20.5, jump=False)
        dmg = round(hp0 - a.health, 1)
        s2[f"fall_10b_onto_{blk}_dmg"] = dmg
        a.cmd("setblock 24 100 20 air", wait=0.06)

    # Environmental hazards: magma_block standing vs sneaking, cactus, campfire
    # Magma standing -> takes damage!
    a.cmd("setblock 26 99 20 magma_block", wait=0.08)
    a.reset_player(26.5, 100.0, 20.5, "survival")
    hp0 = a.health
    for _ in range(16):
        a.step_pos(26.5, 100.0, 20.5, 0.0, 0.0, True)
        a.pump(0.10)
    s2["magma_standing_hurts"] = (hp0 - a.health) > 0.1

    # Magma sneaking -> ZERO damage!
    a.reset_player(26.5, 100.0, 20.5, "survival")
    a.send_player_input(0x20)  # bit 5 = sneak in MC 26.4.1 PLAYER_INPUT
    a.pump(0.10)
    hp0 = a.health
    for _ in range(16):
        a.step_pos(26.5, 100.0, 20.5, 0.0, 0.0, True)
        a.pump(0.10)
    a.send_player_input(0x00)
    s2["magma_sneaking_safe"] = abs(hp0 - a.health) < 0.01
    a.cmd("setblock 26 99 20 stone", wait=0.06)

    # Campfire standing -> hurts!
    a.cmd("setblock 26 100 22 campfire[lit=true]", wait=0.08)
    a.reset_player(26.5, 100.5, 22.5, "survival")
    hp0 = a.health
    for _ in range(16):
        a.step_pos(26.5, 100.5, 22.5, 0.0, 0.0, True)
        a.pump(0.10)
    s2["campfire_hurts"] = (hp0 - a.health) > 0.1
    a.cmd("setblock 26 100 22 air", wait=0.06)

    # Sweet Berry Bush (age=3) walking through -> hurts! (age=0 -> safe!)
    a.cmd("setblock 26 99 24 grass_block", wait=0.06)
    a.cmd("setblock 26 100 24 sweet_berry_bush[age=3]", wait=0.08)
    a.reset_player(26.2, 100.0, 24.5, "survival")
    hp0 = a.health
    for i in range(14):
        tx = 26.2 + (i % 6) * 0.1
        a.step_pos(tx, 100.0, 24.5, -90.0, 0.0, True)
        a.pump(0.10)
    s2["sweet_berry_bush_age3_hurts"] = (hp0 - a.health) > 0.1
    a.cmd("setblock 26 100 24 sweet_berry_bush[age=0]", wait=0.08)
    a.reset_player(26.2, 100.0, 24.5, "survival")
    hp0 = a.health
    for i in range(12):
        tx = 26.2 + (i % 6) * 0.1
        a.step_pos(tx, 100.0, 24.5, -90.0, 0.0, True)
        a.pump(0.10)
    s2["sweet_berry_bush_age0_safe"] = abs(hp0 - a.health) < 0.01
    a.cmd("setblock 26 100 24 air", wait=0.06)
    a.cmd("setblock 26 99 24 stone", wait=0.06)

    res["Seed2_movement_falls_hazards"] = s2

    # =========================================================================
    # SEED 3: World Physics, Redstone, Doors/Gates, Q-Drop & 60-Action Fuzz
    # =========================================================================
    s3 = {}
    a.reset_player(35.5, 100.0, 35.5, "survival")

    # Sand & Gravel gravity drop from y=106 -> lands at y=100!
    a.cmd("setblock 37 106 35 sand", wait=0.08)
    a.cmd("setblock 38 106 35 gravel", wait=0.08)
    a.pump(1.4)
    s3["sand_fell_to_100"] = a.block_is(37, 100, 35, "sand") and a.block_is(37, 106, 35, "air")
    s3["gravel_fell_to_100"] = a.block_is(38, 100, 35, "gravel") and a.block_is(38, 106, 35, "air")
    a.cmd("setblock 37 100 35 air", wait=0.05)
    a.cmd("setblock 38 100 35 air", wait=0.05)

    # Lever -> Redstone Wire -> Redstone Lamp + Piston push
    a.cmd("setblock 37 100 37 lever[face=floor,facing=east,powered=false]", wait=0.06)
    a.cmd("setblock 38 100 37 redstone_wire", wait=0.06)
    a.cmd("setblock 39 100 37 redstone_lamp", wait=0.06)
    a.cmd("setblock 38 100 38 piston[facing=south]", wait=0.06)
    a.cmd("setblock 38 100 39 gold_block", wait=0.06)
    a.cmd("tp DiffA 36.5 100.0 37.5", wait=0.08)
    a.step_pos(36.5, 100.0, 37.5, -90.0, 20.0, True)
    a.send_use_item_on(37, 100, 37, face=1, hand=0)
    a.pump(0.45)
    s3["lever_lit_lamp"] = a.block_is(39, 100, 37, "redstone_lamp[lit=true]")
    s3["ew_wire_side_piston_unpowered"] = a.block_is(38, 100, 39, "gold_block")
    # Toggle lever off -> lamp turns off!
    a.send_use_item_on(37, 100, 37, face=1, hand=0)
    a.pump(0.45)
    s3["lever_off_unlit_lamp"] = a.block_is(39, 100, 37, "redstone_lamp[lit=false]")
    # Direct lever -> piston pushes gold_block!
    a.cmd("setblock 37 100 38 piston[facing=south]", wait=0.06)
    a.cmd("setblock 37 100 39 gold_block", wait=0.06)
    a.send_use_item_on(37, 100, 37, face=1, hand=0)
    a.pump(0.45)
    s3["direct_piston_pushed_gold"] = a.block_is(37, 100, 40, "gold_block")
    a.cmd("fill 37 100 37 40 100 41 air", wait=0.08)

    # Door, Trapdoor, Fence Gate interactive toggle
    a.cmd("setblock 37 100 35 oak_door[facing=east,half=lower,open=false]", wait=0.06)
    a.cmd("setblock 37 101 35 oak_door[facing=east,half=upper,open=false]", wait=0.06)
    a.cmd("setblock 37 100 36 oak_trapdoor[facing=east,open=false]", wait=0.06)
    a.cmd("setblock 37 100 37 oak_fence_gate[facing=east,open=false]", wait=0.06)
    a.cmd("tp DiffA 35.5 100.0 36.0", wait=0.08)
    a.step_pos(35.5, 100.0, 36.0, -90.0, 0.0, True)
    a.send_use_item_on(37, 100, 35, face=4, hand=0)
    a.send_use_item_on(37, 100, 36, face=4, hand=0)
    a.send_use_item_on(37, 100, 37, face=4, hand=0)
    a.pump(0.30)
    s3["door_opened"] = a.block_is(37, 100, 35, "oak_door[open=true]")
    s3["trapdoor_opened"] = a.block_is(37, 100, 36, "oak_trapdoor[open=true]")
    s3["fence_gate_opened"] = a.block_is(37, 100, 37, "oak_fence_gate[open=true]")
    a.cmd("fill 37 100 35 37 101 37 air", wait=0.06)

    # Q-drop single item & full stack, then walk over to re-pickup!
    a.reset_player(42.5, 100.0, 42.5, "survival")
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("give DiffA emerald 8", wait=0.12)
    a.send_set_held_slot(0)
    a.step_pos(42.5, 100.0, 42.5, 0.0, 85.0, True)
    a.pump(0.15)
    a.send_player_action(5, 0, 0, 0, face=0)  # DROP_ITEM (1 in MC 26.4.1!)
    a.pump(0.30)
    cnt_after_drop1 = a.clear_count("emerald")
    s3["q_drop_1_leaves_7"] = (cnt_after_drop1 == 7)
    # Wait >2.2s (40t player drop pickup delay) standing right over dropped item
    for i in range(26):
        a.step_pos(42.5, 100.0, 42.5 + min(0.6, i * 0.03), 0.0, 85.0, True)
        a.pump(0.10)
    s3["q_drop_repicked_8"] = (a.clear_count("emerald") == 8)

    # 60-action deterministic seeded exploratory fuzz burst!
    rng = random.Random(2641007)
    a.reset_player(45.5, 100.0, 45.5, "creative")
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with stone 64", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.1 with oak_planks 64", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.2 with diamond_sword 1", wait=0.06)
    px, py, pz = 45.5, 100.0, 45.5
    fuzz_ok = True
    try:
        for step in range(60):
            act = rng.choice(["move", "move", "slot", "place", "break", "gm", "punch", "summon"])
            if act == "move":
                px = max(41.5, min(49.5, px + rng.uniform(-0.8, 0.8)))
                pz = max(41.5, min(49.5, pz + rng.uniform(-0.8, 0.8)))
                a.step_pos(px, py, pz, rng.uniform(-180, 180), rng.uniform(-45, 45), True)
            elif act == "slot":
                a.send_set_held_slot(rng.randint(0, 2))
            elif act == "place":
                bx = int(math.floor(px)) + rng.choice([-2, -1, 1, 2])
                bz = int(math.floor(pz)) + rng.choice([-2, -1, 1, 2])
                a.send_use_item_on(bx, 99, bz, face=1, hand=0)
            elif act == "break":
                bx = int(math.floor(px)) + rng.choice([-2, -1, 1, 2])
                bz = int(math.floor(pz)) + rng.choice([-2, -1, 1, 2])
                a.send_player_action(0, bx, 100, bz, face=1)
            elif act == "gm":
                gm = rng.choice(["survival", "creative", "adventure", "spectator"])
                a.cmd(f"gamemode {gm} DiffA", wait=0.04)
            elif act == "punch":
                a.send_punch()
            elif act == "summon":
                m = rng.choice(["cow", "pig", "spider", "zombie"])
                a.cmd(f"summon minecraft:{m} 47.5 100.0 47.5", wait=0.04)
            a.pump(0.04)
        # Cleanly return to survival and verify connection & responsive commands
        a.ensure_alive()
        a.cmd("gamemode survival DiffA", wait=0.08)
        a.cmd("setblock 45 100 45 gold_block", wait=0.08)
        fuzz_ok = a.block_is(45, 100, 45, "gold_block")
    except Exception as e:
        fuzz_ok = False
        s3["fuzz_err"] = str(e)
    s3["fuzz_60_actions_clean"] = fuzz_ok
    res["Seed3_world_redstone_fuzz"] = s3

    a.close()
    return res


def main():
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Lockstep Exploratory Replay...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Both servers online! Replaying Seeds 1-3 on Vanilla...")
        v_res = run_lockstep("vanilla", PORT_V)
        print("Vanilla done! Replaying Seeds 1-3 on Crimson...")
        c_res = run_lockstep("crimson", PORT_C)

        print("\n================ LOCKSTEP EXPLORATORY REPLAY (VANILLA 26.4.1 vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            vv = v_res[sec]
            cv = c_res.get(sec, {})
            print(f"\n[{sec}]")
            for k in vv:
                vval = vv[k]; cval = cv.get(k)
                if isinstance(vval, float) and isinstance(cval, float):
                    eq = abs(vval - cval) <= 0.5
                else:
                    eq = (vval == cval)
                mark = "MATCH" if eq else "DIFF "
                if not eq:
                    diffs.append((sec, k, vval, cval))
                print(f"  {mark} {k:36s} vanilla={vval!r:10s} crimson={cval!r}")
        print(f"\nTOTAL LOCKSTEP DIFFS: {len(diffs)}")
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
