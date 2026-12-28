#!/usr/bin/env python3
"""
Global Invariant Matrix Differential Oracle: Official Vanilla 26.4.1 vs Crimson.

Tests systemic cross-cutting invariants across mobs, gamemodes, lighting, difficulty,
and kinematics side-by-side against Official Vanilla 26.4.1:
  Matrix A: Creative & Spectator mob immunity (26 mob archetypes) + hovering-above spin audit
  Matrix B: Survival pillar-above kinematics & yaw spin-rate audit (spider, zombie, creeper, skeleton)
  Matrix C: Conditional neutrality, sky/roof light, gold armor, provocation, Peaceful despawn
  Matrix D: Gamemode x World/Player invariants (pickup, break, place, Adventure tools,
            Spectator container click, Creative/Spectator/Adventure damage & Void)
"""
import math, os, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/invariants_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/invariants_c")
PORT_V = 26411
PORT_C = 26412


def angle_diff_deg(a: float, b: float) -> float:
    d = (b - a + 180.0) % 360.0 - 180.0
    return abs(d)


class InvBot(dv.DiffBot):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.scores = {}
        self.entity_types = {}      # eid -> entity_type_id
        self.spawned_types = []     # (ts, eid, type_id, x, y, z)
        self.effect_pkts = []       # (ts, eid, eff_id, amp)
        self.exp_count = 0

    def _handle_play_packet(self, pid, payload):
        now = time.monotonic()
        try:
            b = ep.Buf(payload)
            if pid == 1:  # ADD_ENTITY
                eid = b.read_varint()
                _uuid = b.read_bytes(16)
                etype = b.read_varint()
                x = b.read_f64(); y = b.read_f64(); z = b.read_f64()
                self.entity_types[eid] = etype
                self.spawned_types.append((now, eid, etype, x, y, z))
            elif pid == 124:  # UPDATE_MOB_EFFECT
                eid = b.read_varint()
                eff_id = b.read_varint()
                amp = b.read_varint()
                self.effect_pkts.append((now, eid, eff_id, amp))
            elif pid == 37:  # EXPLODE
                self.exp_count += 1
            elif pid == 113:  # SET_SCORE
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.12):
        self.send_command(text)
        self.pump(wait)

    def score_of(self, cmd_str, obj="inv"):
        self.scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -1", wait=0.05)
        self.scores.pop((self.username, obj), None)
        self.cmd(cmd_str, wait=0.14)
        return self.scores.get((self.username, obj), -1)

    def block_is(self, x, y, z, block_pred):
        return self.score_of(
            f"execute if block {x} {y} {z} {block_pred} run scoreboard players set {self.username} inv 1"
        ) == 1

    def clear_count(self, item_pred):
        return self.score_of(
            f"execute store result score {self.username} inv run clear {self.username} {item_pred} 0"
        )

    def count_entities(self, selector):
        return self.score_of(
            f"execute if entity {selector} run scoreboard players set {self.username} inv 1"
        )

    def step_pos_rot(self, x, y, z, yaw, pitch, on_ground=True):
        self.send_move_pos_rot(x, y, z, yaw, pitch, on_ground)
        self.send_client_tick_end()

    def find_mob_near(self, tx, ty, tz, r=8.0, exclude=()):
        best = None
        for eid, hist in self.entity_pos_hist.items():
            if eid == self.eid or eid in exclude or not hist:
                continue
            if eid not in self.entities:
                continue
            _, _, x, y, z, _, _ = hist[-1]
            d2 = (x - tx) ** 2 + (y - ty) ** 2 + (z - tz) ** 2
            if d2 <= r * r and (best is None or d2 < best[0]):
                best = (d2, eid)
        return best[1] if best else None

    def ensure_alive(self):
        if self.health <= 0.0:
            self.send_client_command(0)
            self.pump(0.35)

    def clear_arena(self):
        self.ensure_alive()
        self.cmd("kill @e[type=!player]", wait=0.10)
        self.cmd("effect clear @s", wait=0.06)
        self.exp_count = 0
        self.effect_pkts.clear()
        self.spawned_types.clear()
        self.entity_pos_hist.clear()


def kinematics_stats(hist):
    """Compute horizontal speed, yaw step, total cumulative yaw spin, and 180-deg velocity reversals."""
    if len(hist) < 2:
        return {"samples": len(hist), "max_yaw_step": 0.0, "total_yaw_spin": 0.0,
                "max_step_dist": 0.0, "reversals": 0}
    max_yaw_step = 0.0
    total_yaw_spin = 0.0
    max_step_dist = 0.0
    reversals = 0
    prev_vx = prev_vz = 0.0
    for i in range(1, len(hist)):
        t0, _, x0, _, z0, y0, _ = hist[i - 1]
        t1, pid1, x1, _, z1, y1, _ = hist[i]
        dyaw = angle_diff_deg(y0, y1)
        if dyaw > max_yaw_step:
            max_yaw_step = dyaw
        total_yaw_spin += dyaw
        dx = x1 - x0; dz = z1 - z0
        d = math.hypot(dx, dz)
        if pid1 in (55, 56):
            max_step_dist += d
        if d > 0.04:
            if (prev_vx * prev_vx + prev_vz * prev_vz) > 0.0016:
                dot = (dx * prev_vx + dz * prev_vz) / (d * math.hypot(prev_vx, prev_vz))
                if dot < -0.5:
                    reversals += 1
            prev_vx, prev_vz = dx, dz
    return {
        "samples": len(hist),
        "max_yaw_step": round(max_yaw_step, 1),
        "total_yaw_spin": round(total_yaw_spin, 1),
        "max_step_dist": round(max_step_dist / max(0.5, hist[-1][0] - hist[0][0]) / 20.0, 3),
        "reversals": reversals,
    }


def run_matrix(name, port):
    a = InvBot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play()
    a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add inv dummy", wait=0.08)
    a.cmd("scoreboard objectives setdisplay sidebar inv", wait=0.06)
    a.cmd("gamerule keep_inventory true", wait=0.06)
    a.cmd("gamerule natural_health_regeneration false", wait=0.06)
    a.cmd("gamerule spawn_mobs false", wait=0.06)
    a.cmd("gamerule do_mob_spawning false", wait=0.06)
    a.cmd("difficulty normal", wait=0.06)
    a.cmd("time set 18000", wait=0.06)
    a.cmd("weather clear", wait=0.06)
    a.cmd("fill -10 99 -10 50 99 50 stone", wait=0.18)
    a.cmd("fill -10 100 -10 50 116 50 air", wait=0.18)
    a.pump(0.2)

    res = {}

    # =========================================================================
    # MATRIX A: Creative & Spectator Immunity across 26 mob archetypes!
    # =========================================================================
    HOSTILE_WAVE = [
        "spider", "cave_spider", "zombie", "skeleton", "creeper", "blaze",
        "enderman", "piglin", "piglin_brute", "zombified_piglin", "witch",
        "slime", "magma_cube", "guardian", "phantom", "vindicator", "pillager", "breeze",
    ]
    NEUTRAL_WAVE = [
        "wolf", "iron_golem", "pufferfish", "goat", "fox", "ocelot", "armadillo", "rabbit",
    ]
    PROJ_TYPES = {6, 17, 36, 39, 43, 50, 81, 82, 118, 127, 128, 131, 132, 141, 153}
    for gm_name in ("creative", "spectator"):
        a.clear_arena()
        a.cmd(f"gamemode {gm_name} DiffA", wait=0.12)
        a.cmd("tp DiffA 10.5 100.0 10.5", wait=0.12)
        a.step_pos_rot(10.5, 100.0, 10.5, 0.0, 0.0, True)
        a.pump(0.15)
        hp0 = a.health
        eff0 = len([e for e in a.effect_pkts if e[1] == a.eid])
        exp0 = a.exp_count

        # Summon in 2 clean waves of 13 around player at radius 3.5 (so mobs don't crowd-push)
        wave_spawns = 0
        for batch in (HOSTILE_WAVE, NEUTRAL_WAVE):
            a.clear_arena()
            for i, mob in enumerate(batch):
                ang = (2.0 * math.pi * i) / len(batch)
                mx = 10.5 + 4.0 * math.cos(ang)
                mz = 10.5 + 4.0 * math.sin(ang)
                a.cmd(f"summon minecraft:{mob} {mx:.1f} 100.0 {mz:.1f}", wait=0.04)
            t_start = time.monotonic()
            for _ in range(18):
                a.step_pos_rot(10.5, 100.0, 10.5, 0.0, 0.0, True)
                a.pump(0.10)
            post_spawns = [s for s in a.spawned_types if s[0] > t_start + 0.15 and s[2] in PROJ_TYPES]
            wave_spawns += len(post_spawns)

        dmg = round(max(0.0, hp0 - a.health), 2)
        eff_added = len([e for e in a.effect_pkts if e[1] == a.eid]) - eff0
        exps = a.exp_count - exp0
        res[f"A_{gm_name}_26mobs"] = {
            "dmg_zero": dmg == 0.0,
            "effects_zero": eff_added == 0,
            "explosions_zero": exps == 0,
            "post_projectiles_zero": wave_spawns == 0,
        }

    # Matrix A2: Creative hovering directly above Spider & Zombie (Kenn's exact repro!)
    a.clear_arena()
    a.cmd("gamemode creative DiffA", wait=0.10)
    for mob in ("spider", "zombie", "creeper"):
        a.clear_arena()
        a.cmd("tp DiffA 10.5 103.5 10.5", wait=0.10)
        a.step_pos_rot(10.5, 103.5, 10.5, 0.0, 90.0, False)
        a.cmd(f"summon minecraft:{mob} 10.5 100.0 10.5", wait=0.15)
        eid = a.find_mob_near(10.5, 100.0, 10.5, r=4.0)
        if eid:
            a.entity_pos_hist[eid] = a.entity_pos_hist.get(eid, [])[-1:]
        for _ in range(20):
            a.step_pos_rot(10.5, 103.5, 10.5, 0.0, 90.0, False)
            a.pump(0.10)
        st = kinematics_stats(a.entity_pos_hist.get(eid, [])) if eid else {"samples": 0, "max_yaw_step": 0, "total_yaw_spin": 0, "max_step_dist": 0, "reversals": 0}
        res[f"A2_creative_hover_{mob}"] = {
            "no_beyblade_spin": st["total_yaw_spin"] < 400.0,
            "total_yaw_spin": st["total_yaw_spin"],
            "reversals": st["reversals"],
        }

    # =========================================================================
    # MATRIX B: Survival Pillar-Above Kinematics & Spin-Rate Check!
    # =========================================================================
    a.clear_arena()
    a.cmd("gamemode survival DiffA", wait=0.10)
    a.cmd("effect give @s instant_health 1 10", wait=0.08)
    a.cmd("setblock 10 102 10 stone", wait=0.08)
    for mob in ("spider", "zombie", "creeper", "skeleton"):
        a.clear_arena()
        a.cmd("time set 18000", wait=0.06)
        a.cmd("tp DiffA 10.5 103.0 10.5", wait=0.10)
        a.step_pos_rot(10.5, 103.0, 10.5, 0.0, 90.0, True)
        a.cmd(f"summon minecraft:{mob} 10.6 100.0 10.6", wait=0.15)
        eid = a.find_mob_near(10.6, 100.0, 10.6, r=4.0)
        if eid:
            a.entity_pos_hist[eid] = a.entity_pos_hist.get(eid, [])[-1:]
        for _ in range(22):
            a.step_pos_rot(10.5, 103.0, 10.5, 0.0, 90.0, True)
            a.pump(0.10)
        st = kinematics_stats(a.entity_pos_hist.get(eid, [])) if eid else {"samples": 0, "max_yaw_step": 0, "total_yaw_spin": 0, "max_step_dist": 0, "reversals": 0}
        res[f"B_surv_pillar_{mob}"] = {
            "no_beyblade_spin": st["total_yaw_spin"] < 400.0,
            "reasonable_speed": st["max_step_dist"] < 5.0,
            "total_yaw_spin": st["total_yaw_spin"],
            "max_yaw_step": st["max_yaw_step"],
            "reversals": st["reversals"],
        }
    a.cmd("setblock 10 102 10 air", wait=0.06)

    # =========================================================================
    # MATRIX C: Conditional Neutrality, Light, Gold Armor, Peaceful
    # =========================================================================
    def test_mob_attacks(mob, time_val, setup_cmds=(), wait_s=2.2, spawn_dist=2.2):
        a.clear_arena()
        a.cmd("gamemode survival DiffA", wait=0.08)
        a.cmd("clear DiffA", wait=0.06)
        a.cmd("effect give @s instant_health 1 10", wait=0.08)
        a.cmd(f"time set {time_val}", wait=0.06)
        a.cmd("tp DiffA 20.5 100.0 20.5", wait=0.10)
        a.step_pos_rot(20.5, 100.0, 20.5, 180.0, 0.0, True)  # look North (-Z), away from South (+Z) mob
        for sc in setup_cmds:
            a.cmd(sc, wait=0.08)
        a.pump(0.45 if setup_cmds else 0.12)
        hp0 = a.health
        a.cmd(f"summon minecraft:{mob} 20.5 100.0 {20.5 + spawn_dist:.1f}", wait=0.10)
        steps = int(wait_s / 0.10)
        for _ in range(steps):
            a.step_pos_rot(20.5, 100.0, 20.5, 180.0, 0.0, True)
            a.pump(0.10)
        return (hp0 - a.health) > 0.1

    # C1: Spider daylight open sky = neutral (no attack)
    c1_day_open = test_mob_attacks("spider", 6000)
    # C2: Spider night = hostile (attacks!)
    c2_night = test_mob_attacks("spider", 18000)
    # C3: Spider daylight under solid dark roof = hostile (attacks!)
    c3_day_roof = test_mob_attacks(
        "spider", 6000,
        setup_cmds=[
            "fill 14 103 14 27 103 27 stone",
            "fill 14 100 14 14 102 27 stone",
            "fill 27 100 14 27 102 27 stone",
            "fill 14 100 14 27 102 14 stone",
            "fill 14 100 27 27 102 27 stone",
        ],
    )
    a.cmd("fill 14 100 14 27 104 27 air", wait=0.12)
    # C4: Zombified Piglin unprovoked = neutral
    c4_zpig_calm = test_mob_attacks("zombified_piglin", 6000)
    # C5: Zombified Piglin provoked by Survival hit = hostile!
    a.clear_arena()
    a.cmd("gamemode survival DiffA", wait=0.08)
    a.cmd("effect give @s instant_health 1 10", wait=0.08)
    a.cmd("tp DiffA 20.5 100.0 20.5", wait=0.10)
    a.step_pos_rot(20.5, 100.0, 20.5, 0.0, 0.0, True)
    a.cmd("summon minecraft:zombified_piglin 20.5 100.0 22.0", wait=0.15)
    zpeid = a.find_mob_near(20.5, 100.0, 22.0, r=3.5)
    hp0 = a.health
    if zpeid:
        a.send_attack(zpeid)
    for _ in range(24):
        a.step_pos_rot(20.5, 100.0, 20.5, 0.0, 0.0, True)
        a.pump(0.10)
    c5_zpig_provoked = (hp0 - a.health) > 0.1
    c5_zpig_survived = a.health > 0.0

    # C6: Enderman unprovoked (looking away) = neutral
    c6_enderman_calm = test_mob_attacks("enderman", 18000)
    # C7: Piglin with gold helmet = neutral
    c7_piglin_gold = test_mob_attacks(
        "piglin", 18000,
        setup_cmds=["item replace entity DiffA armor.head with golden_helmet 1"],
    )
    a.cmd("clear DiffA", wait=0.06)

    # C8: Peaceful difficulty despawns hostiles
    a.clear_arena()
    a.cmd("difficulty peaceful", wait=0.10)
    for mob in ("zombie", "spider", "creeper", "skeleton"):
        a.cmd(f"summon minecraft:{mob} 25.5 100.0 25.5", wait=0.06)
    a.pump(0.4)
    c8_peaceful_any = (
        a.count_entities("@e[type=zombie]") == 1
        or a.count_entities("@e[type=spider]") == 1
        or a.count_entities("@e[type=creeper]") == 1
        or a.count_entities("@e[type=skeleton]") == 1
    )
    a.cmd("difficulty normal", wait=0.08)

    res["C_conditional_neutrality"] = {
        "spider_day_open_attacks": c1_day_open,
        "spider_night_attacks": c2_night,
        "spider_day_dark_roof_attacks": c3_day_roof,
        "zpig_unprovoked_attacks": c4_zpig_calm,
        "zpig_provoked_attacks": c5_zpig_provoked,
        "zpig_provoked_survived_2s": c5_zpig_survived,
        "enderman_unprovoked_attacks": c6_enderman_calm,
        "piglin_gold_helmet_attacks": c7_piglin_gold,
        "peaceful_hostiles_remain": c8_peaceful_any,
    }

    # =========================================================================
    # MATRIX D: Gamemode x World/Player Invariants
    # =========================================================================
    a.clear_arena()
    a.cmd("time set 6000", wait=0.06)
    d_res = {}

    # D1: Item pickup across all 4 gamemodes
    for gm in ("survival", "creative", "adventure", "spectator"):
        a.clear_arena()
        a.cmd(f"gamemode {gm} DiffA", wait=0.08)
        a.cmd("clear DiffA", wait=0.08)
        a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.10)
        a.step_pos_rot(30.5, 100.0, 30.5, 0.0, 0.0, True)
        a.cmd("summon item 30.5 100.0 30.5 {Item:{id:\"minecraft:diamond\",count:1},PickupDelay:0}", wait=0.10)
        a.pump(0.45)
        d_res[f"pickup_{gm}"] = a.clear_count("diamond") >= 1

    # D2: Block break (instant sandstone/dirt in Surv/Cre vs blocked in Adv/Spec)
    for gm in ("survival", "creative", "adventure", "spectator"):
        a.cmd(f"gamemode {gm} DiffA", wait=0.08)
        a.cmd("clear DiffA", wait=0.06)
        a.cmd("setblock 32 100 30 slime_block", wait=0.08)  # 0-hardness instant break!
        a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.08)
        a.step_pos_rot(30.5, 100.0, 30.5, -90.0, 0.0, True)
        a.send_player_action(0, 32, 100, 30, face=4)
        a.pump(0.25)
        d_res[f"break_slime_{gm}"] = a.block_is(32, 100, 30, "air")

    # D3: Block place across all 4 gamemodes
    for gm in ("survival", "creative", "adventure", "spectator"):
        a.cmd(f"gamemode {gm} DiffA", wait=0.08)
        a.cmd("clear DiffA", wait=0.06)
        a.cmd("item replace entity DiffA hotbar.0 with cobblestone 16", wait=0.08)
        a.send_set_held_slot(0)
        a.cmd("setblock 32 100 30 air", wait=0.08)
        a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.08)
        a.step_pos_rot(30.5, 100.0, 30.5, -90.0, 20.0, True)
        a.send_use_item_on(32, 99, 30, face=1, hand=0)
        a.pump(0.25)
        d_res[f"place_cobble_{gm}"] = a.block_is(32, 100, 30, "cobblestone")

    # D4: Adventure mode world-mutating tools MUST be blocked!
    a.cmd("gamemode adventure DiffA", wait=0.08)
    a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.08)
    a.step_pos_rot(30.5, 100.0, 30.5, -90.0, 15.0, True)
    # Flint & steel on stone
    a.cmd("setblock 32 100 30 air", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with flint_and_steel 1", wait=0.08)
    a.send_set_held_slot(0)
    a.send_use_item_on(32, 99, 30, face=1, hand=0)
    a.pump(0.20)
    d_res["adv_flint_blocked"] = a.block_is(32, 100, 30, "air")
    # Hoe on dirt
    a.cmd("setblock 32 99 30 dirt", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_hoe 1", wait=0.08)
    a.send_use_item_on(32, 99, 30, face=1, hand=0)
    a.pump(0.20)
    d_res["adv_hoe_blocked"] = a.block_is(32, 99, 30, "dirt")
    # Axe on oak_log
    a.cmd("setblock 32 100 30 oak_log", wait=0.06)
    a.cmd("item replace entity DiffA hotbar.0 with diamond_axe 1", wait=0.08)
    a.send_use_item_on(32, 100, 30, face=4, hand=0)
    a.pump(0.20)
    d_res["adv_axe_strip_blocked"] = a.block_is(32, 100, 30, "oak_log")
    a.cmd("setblock 32 100 30 air", wait=0.06)
    a.cmd("setblock 32 99 30 stone", wait=0.06)
    # Water bucket on stone
    a.cmd("item replace entity DiffA hotbar.0 with water_bucket 1", wait=0.08)
    a.send_use_item_on(32, 99, 30, face=1, hand=0)
    a.pump(0.20)
    d_res["adv_water_bucket_blocked"] = a.block_is(32, 100, 30, "air")

    # D5: Spectator cannot mutate chest contents
    a.cmd("gamemode spectator DiffA", wait=0.08)
    a.cmd("clear DiffA", wait=0.06)
    a.cmd("setblock 32 100 30 chest", wait=0.08)
    a.cmd("item replace block 32 100 30 container.0 with diamond 1", wait=0.08)
    a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.08)
    a.step_pos_rot(30.5, 100.0, 30.5, -90.0, 0.0, False)
    a.send_use_item_on(32, 100, 30, face=4, hand=0)
    a.pump(0.25)
    # Try shift-clicking slot 0 out of container 1 (if opened)
    a.send_container_click(1, 0, button=0, mode=1, state_id=1)
    a.pump(0.25)
    d_res["spec_chest_unmutated"] = a.clear_count("diamond") == 0
    a.cmd("setblock 32 100 30 air", wait=0.06)

    # D6: Adventure mode takes mob attack damage + falls like Survival
    a.clear_arena()
    a.cmd("gamemode adventure DiffA", wait=0.08)
    a.cmd("effect give @s instant_health 1 10", wait=0.08)
    a.cmd("time set 18000", wait=0.06)
    a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.10)
    a.step_pos_rot(30.5, 100.0, 30.5, 0.0, 0.0, True)
    hp0 = a.health
    a.cmd("summon minecraft:zombie 30.5 100.0 32.0", wait=0.10)
    for _ in range(20):
        a.step_pos_rot(30.5, 100.0, 30.5, 0.0, 0.0, True)
        a.pump(0.10)
    d_res["adv_takes_mob_dmg"] = (hp0 - a.health) > 0.1

    # D7: Void damage in Creative vs Spectator
    a.clear_arena()
    for gm in ("creative", "spectator"):
        a.cmd(f"gamemode {gm} DiffA", wait=0.08)
        a.cmd("effect give @s instant_health 1 10", wait=0.08)
        a.cmd("tp DiffA 30.5 -140.0 30.5", wait=0.10)
        hp0 = a.health
        for _ in range(15):
            a.step_pos_rot(30.5, -140.0, 30.5, 0.0, 0.0, False)
            a.pump(0.10)
        d_res[f"void_dmg_{gm}"] = (hp0 - a.health) > 0.1
        a.cmd("tp DiffA 30.5 100.0 30.5", wait=0.10)

    res["D_gamemode_invariants"] = d_res
    a.close()
    return res


def main():
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Official Vanilla 26.4.1 & Crimson for Global Invariant Matrix...")
        v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
        c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
        print("Both servers online! Running Matrix A-D on Vanilla...")
        v_res = run_matrix("vanilla", PORT_V)
        print("Vanilla done! Running Matrix A-D on Crimson...")
        c_res = run_matrix("crimson", PORT_C)

        print("\n================ GLOBAL INVARIANT MATRIX (VANILLA 26.4.1 vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            vv = v_res[sec]
            cv = c_res.get(sec, {})
            print(f"\n[{sec}]")
            for k in vv:
                # Diagnostic numeric telemetry keys (spin/step/reversals) printed for visibility; boolean invariants diffed!
                is_diag = k in ("total_yaw_spin", "max_yaw_step", "reversals")
                eq = (vv[k] == cv.get(k)) if not is_diag else True
                mark = "INFO " if is_diag else ("MATCH" if eq else "DIFF ")
                if not eq:
                    diffs.append((sec, k, vv[k], cv.get(k)))
                print(f"  {mark} {k:30s} vanilla={vv[k]!r:12s} crimson={cv.get(k)!r}")
        print(f"\nTOTAL MATRIX DIFFS: {len(diffs)}")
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
