#!/usr/bin/env python3
"""Wave 13 Vanilla 26.4.1 vs Crimson Commands, Selectors, Execute, Scoreboards, Clear & WorldBorder Oracle."""
import sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W13 = Path("/home/kenn/projects/crimson-diff-work/wave13")
V_PORT = 26531
C_PORT = 26532


class CmdBot(dv.DiffBot):
    def __init__(self, name, host, port):
        super().__init__(name, host, port)
        self.slots = {}
        self.scores = {}         # (holder, obj) -> val
        self.objectives = {}     # name -> present
        self.removed_objs = set()
        self.reset_scores = []
        self.border_events = []
        self.combat_kills = 0

    def cmd(self, text: str):
        super().cmd(text)
        self.pump(0.06)

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 19:  # CONTAINER_SET_CONTENT
                cid = b.read_varint()
                _sid = b.read_varint()
                cnt = b.read_varint()
                for i in range(cnt):
                    st = b.read_slot()
                    self.slots[(cid, i)] = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
            elif pid == 21:  # CONTAINER_SET_SLOT
                cid = b.read_varint()
                _sid = b.read_varint()
                slot = b.read_i16()
                st = b.read_slot()
                self.slots[(cid, slot)] = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
            elif pid == 109:  # SET_OBJECTIVE
                name = b.read_str()
                method = b.read_u8()
                if method == 0:
                    self.objectives[name] = True
                elif method == 1:
                    self.objectives.pop(name, None)
                    self.removed_objs.add(name)
            elif pid == 113:  # SET_SCORE
                holder = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.scores[(holder, obj)] = val
            elif pid == 81:   # RESET_SCORE
                holder = b.read_str()
                has_obj = b.read_bool()
                obj = b.read_str() if has_obj else ""
                self.reset_scores.append((holder, obj))
                if obj:
                    self.scores.pop((holder, obj), None)
                else:
                    for k in list(self.scores.keys()):
                        if k[0] == holder:
                            self.scores.pop(k, None)
            elif pid == 70:   # PLAYER_COMBAT_KILL
                self.combat_kills += 1
            elif pid == 45:   # INITIALIZE_BORDER
                cx = b.read_f64(); cz = b.read_f64(); osz = b.read_f64(); nsz = b.read_f64()
                self.border_events.append((cx, cz, osz, nsz))
        except Exception:
            pass

    def inv_count(self, item_id):
        return sum(cnt for (cid, sl), (iid, cnt) in self.slots.items() if cid == 0 and iid == item_id)


def run_suite(label, host, port):
    res = {}
    bot = CmdBot("DiffA", host, port)
    bot.login_and_enter_play()
    bot.pump(1.2, stop_fn=lambda: len(bot.chunks) >= 9 and bot.eid > 0)

    bot.cmd("gamerule do_mob_spawning false")
    bot.cmd("gamerule natural_health_regeneration false")
    bot.cmd("gamemode creative DiffA")
    bot.cmd("fill -10 138 -10 10 139 10 stone")
    bot.cmd("fill -10 140 -10 10 148 10 air")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.pump(0.5)

    # W13_01: /fill with relative ~ coordinates & /execute store result score
    bot.cmd("scoreboard objectives add res dummy")
    bot.cmd("scoreboard objectives setdisplay sidebar res")
    bot.cmd("execute store result score DiffA res run fill ~1 ~0 ~0 ~2 ~1 ~0 gold_block")
    bot.pump(0.35)
    # 2x2x1 = 4 blocks at (1..2, 140..141, 0)
    b1 = bot.get_block(1, 140, 0)
    b2 = bot.get_block(2, 141, 0)
    sc_fill = bot.scores.get(("DiffA", "res"), -1)
    res["W13_01_fill_relative_and_store"] = (b1 != 0 and b1 == b2 and sc_fill == 4)

    # W13_02: /fill keep, hollow, outline, replace <filter>
    bot.cmd("fill 0 140 0 2 142 2 air")
    bot.cmd("setblock 1 141 1 diamond_block")
    bot.cmd("fill 0 140 0 2 142 2 stone keep")
    bot.pump(0.25)
    kept_center = (bot.get_block(1, 141, 1) != 1 and bot.get_block(0, 140, 0) == 1)
    bot.cmd("fill 0 140 0 2 142 2 glass hollow")
    bot.pump(0.25)
    hollow_ok = (bot.get_block(1, 141, 1) == 0 and bot.get_block(0, 140, 0) != 0 and bot.get_block(0, 140, 0) != 1)
    bot.cmd("fill 0 140 0 2 142 2 stone replace glass")
    bot.pump(0.25)
    repl_ok = (bot.get_block(0, 140, 0) == 1 and bot.get_block(1, 141, 1) == 0)
    res["W13_02_fill_modes"] = (kept_center and hollow_ok and repl_ok)

    # W13_03: /execute if block matches non-default states (oak_stairs) AND subset properties (oak_stairs[half=top])!
    bot.cmd("setblock 0 140 0 oak_stairs[facing=east,half=top]")
    bot.pump(0.2)
    bot.cmd("scoreboard players set DiffA res 0")
    bot.cmd("execute if block 0 140 0 oak_stairs run scoreboard players set DiffA res 10")
    bot.pump(0.2)
    m_any = (bot.scores.get(("DiffA", "res"), 0) == 10)
    bot.cmd("execute if block 0 140 0 oak_stairs[half=top] run scoreboard players set DiffA res 20")
    bot.pump(0.2)
    m_prop_true = (bot.scores.get(("DiffA", "res"), 0) == 20)
    bot.cmd("execute if block 0 140 0 oak_stairs[half=bottom] run scoreboard players set DiffA res 99")
    bot.pump(0.2)
    m_prop_false = (bot.scores.get(("DiffA", "res"), 0) == 20)
    res["W13_03_execute_if_block_props"] = (m_any and m_prop_true and m_prop_false)

    # W13_04: /clear <target> <item> 0 (dry-run count!) + /clear <target> <item> <maxCount> partial clear!
    bot.cmd("clear DiffA")
    bot.cmd("give DiffA diamond 5")
    bot.cmd("give DiffA emerald 3")
    bot.pump(0.3)
    bot.cmd("execute store result score DiffA res run clear DiffA diamond 0")
    bot.pump(0.25)
    dry_cnt = bot.scores.get(("DiffA", "res"), -1)
    dry_kept = (bot.inv_count(1035) == 5 and bot.inv_count(1299) == 3)  # diamond=?, let's check via clear res
    # Partial clear 2 diamonds -> should leave 3 diamonds and 3 emeralds!
    bot.cmd("execute store result score DiffA res run clear DiffA diamond 2")
    bot.pump(0.25)
    part_rem = bot.scores.get(("DiffA", "res"), -1)
    bot.cmd("execute store result score DiffA res run clear DiffA diamond 0")
    bot.pump(0.25)
    left_dia = bot.scores.get(("DiffA", "res"), -1)
    bot.cmd("execute store result score DiffA res run clear DiffA emerald 0")
    bot.pump(0.25)
    left_eme = bot.scores.get(("DiffA", "res"), -1)
    res["W13_04_clear_item_and_maxcount"] = (dry_cnt == 5 and part_rem == 2 and left_dia == 3 and left_eme == 3)

    # W13_05: /scoreboard players set/add/remove/operation/reset + /scoreboard objectives remove!
    bot.cmd("scoreboard objectives add calc dummy")
    bot.cmd("scoreboard objectives setdisplay list calc")
    bot.cmd("scoreboard players set A calc 10")
    bot.cmd("scoreboard players set B calc 4")
    bot.cmd("scoreboard players operation A calc *= B calc")
    bot.pump(0.25)
    op_ok = (bot.scores.get(("A", "calc"), 0) == 40)
    bot.reset_scores.clear()
    bot.cmd("scoreboard players reset A calc")
    bot.pump(0.25)
    reset_ok = any(h == "A" for h, _ in bot.reset_scores)
    bot.removed_objs.clear()
    bot.cmd("scoreboard objectives remove calc")
    bot.pump(0.25)
    rem_obj_ok = ("calc" in bot.removed_objs)
    res["W13_05_scoreboard_ops_reset_remove"] = (op_ok and reset_ok and rem_obj_ok)

    # W13_06: /execute positioned + /execute align + /execute if score matches
    bot.cmd("setblock 3 140 3 air")
    bot.cmd("scoreboard players set DiffA res 7")
    bot.cmd("execute if score DiffA res matches 5..10 positioned 3.8 140.9 3.7 align xyz run setblock ~ ~ ~ emerald_block")
    bot.pump(0.3)
    res["W13_06_execute_pos_align_score"] = (bot.get_block(3, 140, 3) != 0)

    # W13_07: /clone masked preserves destination blocks where source is air!
    bot.cmd("fill 0 140 0 1 140 1 air")
    bot.cmd("setblock 0 140 0 gold_block")
    bot.cmd("setblock 1 140 0 air")
    bot.cmd("setblock 4 140 0 diamond_block")
    bot.cmd("setblock 5 140 0 emerald_block")
    bot.cmd("clone 0 140 0 1 140 0 4 140 0 masked")
    bot.pump(0.3)
    st_g = bot.get_block(0, 140, 0)
    st_4 = bot.get_block(4, 140, 0)
    st_5 = bot.get_block(5, 140, 0)
    res["W13_07_clone_masked"] = (st_4 == st_g and st_5 != 0 and st_5 != st_g)

    # W13_08: /tag add/remove + @e[tag=...] selector filter!
    bot.cmd("kill @e[type=!player]")
    bot.cmd("summon cow 2.5 140.0 0.5")
    bot.cmd("summon pig -2.5 140.0 0.5")
    bot.pump(0.3)
    bot.cmd("tag @e[type=cow] add VIP")
    bot.cmd("execute store result score DiffA res if entity @e[tag=VIP]")
    bot.pump(0.25)
    tag_1 = (bot.scores.get(("DiffA", "res"), 0) == 1)
    bot.cmd("kill @e[tag=VIP]")
    bot.cmd("execute store result score DiffA res if entity @e[type=pig]")
    bot.pump(0.25)
    pig_alive = (bot.scores.get(("DiffA", "res"), 0) == 1)
    bot.cmd("kill @e[type=!player]")
    res["W13_08_tag_and_selector"] = (tag_1 and pig_alive)

    # W13_09: /worldborder center + set + damage buffer 0 -> outside player takes damage!
    bot.cmd("gamemode survival DiffA")
    bot.cmd("effect give DiffA instant_health 1 4")
    bot.cmd("worldborder center 0 0")
    bot.cmd("worldborder set 10")
    bot.cmd("worldborder damage buffer 0")
    bot.cmd("worldborder damage amount 1")
    bot.cmd("tp DiffA 9.5 140.0 0.5")
    bot.pump(0.3)
    hp0 = bot.health
    bot.pump(1.4, stop_fn=lambda: bot.health < hp0)
    wb_hurt = (bot.health < hp0)
    # Restore large worldborder so clean state
    bot.cmd("worldborder set 10000")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    res["W13_09_worldborder_outside_damage"] = wb_hurt

    # W13_10: /kill @a kills ANOTHER online player too!
    bot.cmd("gamemode creative DiffA")
    bot.pump(0.2)
    b2 = CmdBot("DiffB", host, port)
    b2.login_and_enter_play()
    b2.send_player_loaded()
    end_w = time.time() + 1.5
    while time.time() < end_w and (b2.eid == 0 or len(b2.chunks) < 9):
        bot.pump(0.02); b2.pump(0.02)
    bot.cmd("gamemode survival DiffB")
    bot.cmd("effect give DiffB instant_health 1 4")
    bot.cmd("tp DiffB 1.5 140.0 0.5")
    for _ in range(15):
        bot.pump(0.02); b2.pump(0.02)
    b2.pump(0.5)
    bot.cmd("kill @a[name=DiffB]")
    end_k = time.time() + 2.5
    while time.time() < end_k and b2.health > 0:
        bot.pump(0.02); b2.pump(0.05)
    print(f"  [{label}] W13_10 DiffB health={b2.health} events={b2.health_events[-3:]} combat_kills={b2.combat_kills}", flush=True)
    res["W13_10_kill_selector_peer_player"] = (b2.health <= 0.0 or b2.combat_kills > 0)
    b2.close()

    bot.close()
    return res


def main():
    WORK_W13.mkdir(parents=True, exist_ok=True)
    print("=== Starting Official Vanilla 26.4.1 & Crimson for Wave 13 Commands/Selectors/Border Oracle ===")
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W13 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W13 / "crimson", C_PORT)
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
    print("\n=== WAVE 13 COMMANDS, SELECTORS & WORLDBORDER RESULTS (VANILLA 26.4.1 vs CRIMSON) ===")
    for k in sorted(v_res.keys()):
        vv, cv = v_res[k], c_res.get(k)
        ok = (vv == cv and cv is True)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:36s} vanilla={vv!r:8s} crimson={cv!r:8s}")
    print(f"\nWAVE 13 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
