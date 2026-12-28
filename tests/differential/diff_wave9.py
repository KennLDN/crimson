#!/usr/bin/env python3
"""Wave 9 Vanilla 26.4.1 vs Crimson Differential Oracle:
Peaceful despawns hostile mobs (keeps passive + Shulker), Creeper defuse when player leaves range,
Creeper mob_griefing=false preserves blocks while STILL dealing blast damage,
Iron Golem ignores Creepers & kills Zombies, Mob fall damage (kills Cow, spares Chicken),
Mob lava damage (kills Cow, spares Blaze), Mob void death.
"""
import sys
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W9 = Path("/home/kenn/projects/crimson-diff-work/wave9")
V_PORT = 26491
C_PORT = 26492


class W9Bot(dv.DiffBot):
    def __init__(self, name: str, host: str, port: int):
        super().__init__(name, host, port)
        self.mob_types = {}   # eid -> type_id
        self.removed = set()
        self.blocks = {}
        self.w9_explosions = 0

    def _handle_play_packet(self, pid: int, payload: bytes):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 1:  # ADD_ENTITY
                eid = b.read_varint()
                _uuid = b.read_bytes(16)
                etype = b.read_varint()
                self.mob_types[eid] = etype
                self.removed.discard(eid)
            elif pid == 79:  # REMOVE_ENTITIES
                cnt = b.read_varint()
                for _ in range(cnt):
                    eid = b.read_varint()
                    self.mob_types.pop(eid, None)
                    self.removed.add(eid)
            elif pid == 9:  # BLOCK_UPDATE
                x, y, z = b.read_pos()
                st = b.read_varint()
                self.blocks[(x, y, z)] = st
            elif pid == 37:  # EXPLODE
                self.w9_explosions += 1
        except Exception:
            pass

    def count_type(self, etype: int) -> int:
        return sum(1 for t in self.mob_types.values() if t == etype)

    def eids_of(self, etype: int) -> list:
        return [e for e, t in self.mob_types.items() if t == etype]


# Exact MC 26.4.1 entity type protocol IDs (verified from registries.json)
ENT_BLAZE = 14
ENT_CHICKEN = 26
ENT_COW = 30
ENT_CREEPER = 32
ENT_IRON_GOLEM = 73
ENT_SHULKER = 117
ENT_SKELETON = 120
ENT_ZOMBIE = 156


def run_suite(label: str, host: str, port: int) -> dict:
    res = {}
    bot = W9Bot("DiffA", host, port)
    bot.login_and_enter_play()
    bot.pump(1.5, stop_fn=lambda: len(bot.chunks) >= 9 and bot.eid > 0)
    bot.cmd("gamerule natural_health_regeneration false")
    bot.cmd("gamerule do_mob_spawning false")
    bot.cmd("gamerule do_daylight_cycle false")
    bot.cmd("time set 18000")  # night so undead don't burn from daylight
    bot.cmd("difficulty normal")
    bot.cmd("gamemode creative DiffA")
    bot.cmd("fill -10 139 -10 10 139 10 stone")
    bot.cmd("fill -10 140 -10 10 155 10 air")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.pump(0.5)

    # W9_01 & W9_02: Peaceful despawns Zombie/Skeleton/Creeper, keeps Cow & Shulker!
    bot.cmd("kill @e[type=!player]")
    bot.pump(0.25)
    bot.cmd("summon zombie 3 140 0")
    bot.cmd("summon skeleton 3 140 2")
    bot.cmd("summon creeper 3 140 -2")
    bot.cmd("summon cow -3 140 0")
    bot.cmd("summon shulker -3 140 2")
    bot.pump(0.5)
    had_all = (
        bot.count_type(ENT_ZOMBIE) >= 1
        and bot.count_type(ENT_SKELETON) >= 1
        and bot.count_type(ENT_CREEPER) >= 1
        and bot.count_type(ENT_COW) >= 1
        and bot.count_type(ENT_SHULKER) >= 1
    )
    bot.cmd("difficulty peaceful")
    bot.pump(0.6)
    hostiles_gone = (
        bot.count_type(ENT_ZOMBIE) == 0
        and bot.count_type(ENT_SKELETON) == 0
        and bot.count_type(ENT_CREEPER) == 0
    )
    peaceful_kept = (bot.count_type(ENT_COW) >= 1 and bot.count_type(ENT_SHULKER) >= 1)
    res["W9_01_peaceful_despawns_hostiles"] = (had_all and hostiles_gone)
    res["W9_02_peaceful_keeps_cow_shulker"] = (had_all and peaceful_kept)

    # W9_03: Creeper defuses cleanly when player moves far away
    bot.cmd("difficulty normal")
    bot.cmd("kill @e[type=!player]")
    bot.cmd("gamemode survival DiffA")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.pump(0.3)
    bot.cmd("summon creeper 2.0 140.0 0.5")
    bot.pump(0.65)
    # Teleport 14 blocks away (beyond 7-block defuse distance) before 1.5s detonation
    bot.cmd("tp DiffA -9.5 140.0 0.5")
    bot.pump(2.2)
    res["W9_03_creeper_defuses_when_far"] = (bot.count_type(ENT_CREEPER) >= 1)

    # W9_04: Creeper with mob_griefing=false keeps stone intact AND STILL damages player!
    bot.cmd("kill @e[type=!player]")
    bot.cmd("gamerule mob_griefing false")
    bot.cmd("effect give DiffA instant_health 1 4")
    bot.cmd("clear DiffA")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.pump(0.3)
    hp_pre_c = bot.health
    bot.blocks.clear()
    bot.cmd("item replace entity DiffA armor.chest with diamond_chestplate 1")
    bot.pump(0.2)
    bot.cmd("summon creeper 2.0 140.0 0.5")
    bot.pump(3.2, stop_fn=lambda: bot.health < hp_pre_c and bot.count_type(ENT_CREEPER) == 0)
    stone_intact = (bot.blocks.get((1, 139, 0)) != 0)
    player_hurt = (bot.health < hp_pre_c)
    res["W9_04_creeper_mg_false_still_hurts"] = (stone_intact and player_hurt)
    if bot.health <= 0.0:
        w = proto.Writer(); w.varint(12); w.varint(0); bot.send_raw_packet(w.bytes())
        bot.pump(1.5)
        bot.cmd("tp DiffA 0.5 140.0 0.5")
        bot.pump(0.4)
    bot.cmd("gamerule mob_griefing true")

    # W9_05: Iron Golem ignores Creeper!
    bot.cmd("gamemode creative DiffA")
    bot.cmd("kill @e[type=!player]")
    bot.pump(0.25)
    bot.cmd("summon iron_golem 0.5 140.0 0.5")
    bot.cmd("summon creeper 2.5 140.0 0.5")
    bot.pump(2.2)
    res["W9_05_iron_golem_ignores_creeper"] = (bot.count_type(ENT_CREEPER) >= 1)

    # W9_06: Iron Golem kills Zombie!
    bot.cmd("kill @e[type=!player]")
    bot.pump(0.25)
    bot.cmd("summon iron_golem 0.5 140.0 0.5")
    bot.cmd("summon zombie 2.0 140.0 0.5")
    bot.pump(4.0, stop_fn=lambda: bot.count_type(ENT_ZOMBIE) == 0)
    res["W9_06_iron_golem_kills_zombie"] = (bot.count_type(ENT_ZOMBIE) == 0)

    # W9_07 & W9_08: 20-block fall kills Cow, spares Chicken!
    bot.cmd("kill @e[type=!player]")
    bot.pump(0.25)
    bot.cmd("summon cow 0.5 162.0 0.5")
    bot.cmd("summon chicken 3.5 162.0 0.5")
    bot.pump(3.5)
    res["W9_07_fall_kills_cow"] = (bot.count_type(ENT_COW) == 0)
    res["W9_08_fall_spares_chicken"] = (bot.count_type(ENT_CHICKEN) >= 1)

    # W9_09 & W9_10: Lava kills Cow, spares Blaze!
    bot.cmd("kill @e[type=!player]")
    bot.cmd("fill 4 140 -4 6 142 -2 stone")
    bot.cmd("setblock 5 140 -3 lava")
    bot.cmd("setblock 5 141 -3 air")
    bot.cmd("setblock 5 142 -3 air")
    bot.cmd("fill -6 140 -4 -4 142 -2 stone")
    bot.cmd("setblock -5 140 -3 lava")
    bot.cmd("setblock -5 141 -3 air")
    bot.cmd("setblock -5 142 -3 air")
    bot.pump(0.3)
    bot.cmd("summon cow 5.5 140.2 -2.5")
    bot.cmd("summon blaze -4.5 140.2 -2.5")
    bot.pump(4.5, stop_fn=lambda: bot.count_type(ENT_COW) == 0)
    res["W9_09_lava_kills_cow"] = (bot.count_type(ENT_COW) == 0)
    res["W9_10_lava_spares_blaze"] = (bot.count_type(ENT_BLAZE) >= 1)

    # W9_11: Void kills mob cleanly
    bot.cmd("kill @e[type=!player]")
    bot.pump(0.25)
    bot.cmd("summon cow 0.5 -135.0 0.5")
    bot.pump(3.5, stop_fn=lambda: bot.count_type(ENT_COW) == 0)
    res["W9_11_void_kills_mob"] = (bot.count_type(ENT_COW) == 0)

    bot.close()
    return res


def main():
    WORK_W9.mkdir(parents=True, exist_ok=True)
    print("=== Starting Official Vanilla 26.4.1 & Crimson for Wave 9 Differential Oracle ===")
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W9 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W9 / "crimson", C_PORT)
        v_res = run_suite("VANILLA", "127.0.0.1", V_PORT)
        c_res = run_suite("CRIMSON", "127.0.0.1", C_PORT)
    finally:
        for pr in (v_proc, c_proc):
            if pr:
                try: pr.terminate(); pr.wait(timeout=5)
                except Exception:
                    try: pr.kill()
                    except Exception: pass
        for lg in (v_log, c_log):
            if lg:
                try: lg.close()
                except Exception: pass

    diffs = 0
    print("\n=== WAVE 9 DIFFERENTIAL RESULTS (VANILLA 26.4.1 vs CRIMSON) ===")
    for k in sorted(v_res.keys()):
        vv, cv = v_res[k], c_res.get(k)
        ok = (vv == cv and cv is True)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:36s} vanilla={vv!r:8s} crimson={cv!r:8s}")
    print(f"\nWAVE 9 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
