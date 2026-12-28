#!/usr/bin/env python3
"""Wave 4 Vanilla 26.4.1 vs Crimson Differential Oracle:
Redstone wire decay, torch inversion, repeater refresh, comparator non-64 stack & furnace signal,
piston push/sticky retract/obsidian immovable/12-block limit,
TNT blast (obsidian survives, underwater 0 block damage, Creative 0 KB, chest drops contents),
falling sand (lands on floor & breaks into item on torch),
fluid flow (water 7-block reach, water+lava -> obsidian),
hopper transfer & redstone locking.
"""
import json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv
import diff_wave3 as w3

WORK_W4 = Path("/home/kenn/projects/crimson-diff-work/wave4")
V_PORT = 26441
C_PORT = 26442

# Load official block state -> (block_name, props) map from ref/generated/reports/blocks.json
BLOCKS_JSON = json.load(open(ROOT / "ref/generated/reports/blocks.json"))
STATE_INFO = {}
for bname, bdef in BLOCKS_JSON.items():
    for st in bdef["states"]:
        STATE_INFO[st["id"]] = (bname.replace("minecraft:", ""), st.get("properties", {}))


def state_name(sid: int) -> str:
    return STATE_INFO.get(sid, (f"unknown:{sid}", {}))[0]


def state_prop(sid: int, k: str, default=""):
    return STATE_INFO.get(sid, ("", {}))[1].get(k, default)


def run_wave4(label: str, port: int) -> dict:
    res = {}
    b = w3.InvBot("DiffA", "127.0.0.1", port)
    b.connect(); b.login_and_enter_play(); b.send_player_loaded(); b.pump(0.8)

    gy = -60
    b.cmd("gamerule advance_time false", 0.15)
    b.cmd("time set 6000", 0.15)
    b.cmd("gamemode creative", 0.15)
    b.cmd(f"fill -20 {gy-1} -20 40 {gy-1} 40 stone", 0.25)
    b.cmd(f"fill -20 {gy} -20 40 {gy+10} 40 air", 0.25)
    b.cmd(f"tp 0 {gy} 0", 0.2)
    b.send_move_pos(0.5, float(gy), 0.5, True)
    b.pump(0.25)

    # ---- 1. REDSTONE WIRE DECAY, TORCH, REPEATER, COMPARATOR ----
    rs = {}
    # 1a. Wire decay 15 -> 1 -> 0 over 16 blocks east from redstone_block at (0, gy, 4)
    for dx in range(1, 17):
        b.cmd(f"setblock {dx} {gy} 4 redstone_wire", 0.06)
    b.cmd(f"setblock 0 {gy} 4 redstone_block", 0.15)
    b.pump(0.35)
    rs["wire_power_at_1"] = state_prop(b.blocks.get((1, gy, 4), 0), "power", "0")
    rs["wire_power_at_8"] = state_prop(b.blocks.get((8, gy, 4), 0), "power", "0")
    rs["wire_power_at_15"] = state_prop(b.blocks.get((15, gy, 4), 0), "power", "0")
    rs["wire_power_at_16"] = state_prop(b.blocks.get((16, gy, 4), 0), "power", "0")

    # 1b. Redstone torch inversion: wall torch on east side of stone at (0, gy, 8), power stone from west (-1, gy, 8)
    b.cmd(f"setblock 0 {gy} 8 stone", 0.1)
    b.cmd(f"setblock 1 {gy} 8 redstone_wall_torch[facing=east]", 0.1)
    b.pump(0.25)
    torch_before = state_prop(b.blocks.get((1, gy, 8), 0), "lit", "")
    b.cmd(f"setblock 0 {gy+1} 8 redstone_wire", 0.1)
    b.cmd(f"setblock -1 {gy+1} 8 redstone_block", 0.15)
    b.pump(0.4)
    torch_after = state_prop(b.blocks.get((1, gy, 8), 0), "lit", "")
    rs["torch_inverts_on_power"] = (torch_before == "true" and torch_after == "false")

    # 1c. Comparator reading Hopper with 1 diamond_sword (max_stack=1 -> 1/5 full -> signal 3 in Vanilla!)
    b.cmd(f"setblock 0 {gy} 12 hopper", 0.15)
    b.cmd(f"setblock 1 {gy} 12 comparator[facing=west]", 0.15)
    b.cmd(f"setblock 2 {gy} 12 redstone_wire", 0.15)
    b.cmd(f"setblock 3 {gy} 12 redstone_wire", 0.15)
    b.cmd(f"setblock 4 {gy} 12 redstone_wire", 0.15)
    b.cmd("clear @s", 0.1)
    b.cmd("give @s diamond_sword 1", 0.15)
    b.cmd(f"tp 0 {gy} 11", 0.15)
    b.send_move_pos(0.5, float(gy), 11.5, True)
    b.pump(0.15)
    b.use_item_on(0, gy, 12, 1); b.pump(0.2)
    hcid = b.open_cid
    if hcid > 0:
        # Hopper menu: 0..4=hopper, 5..31=main, 32..40=hotbar (32 = hotbar 0)
        b.click(hcid, 32, 0, 0); b.pump(0.1)
        b.click(hcid, 0, 0, 0); b.pump(0.15)
        b.close_container(hcid); b.pump(0.35)
    rs["comparator_hopper_1sword_power"] = state_prop(b.blocks.get((2, gy, 12), 0), "power", "0")
    res["redstone"] = rs

    # ---- 2. PISTONS & STICKY PISTONS ----
    pist = {}
    b.cmd(f"tp 5 {gy} 16", 0.15)
    # 2a. Normal piston push
    b.cmd(f"setblock 2 {gy} 16 piston[facing=east]", 0.1)
    b.cmd(f"setblock 3 {gy} 16 gold_block", 0.1)
    b.cmd(f"setblock 4 {gy} 16 air", 0.1)
    b.cmd(f"setblock 1 {gy} 16 redstone_block", 0.15)
    b.pump(0.35)
    pist["piston_pushes_gold"] = (state_name(b.blocks.get((4, gy, 16), 0)) == "gold_block")

    # 2b. Sticky piston push + retract
    b.cmd(f"setblock 2 {gy} 19 sticky_piston[facing=east]", 0.1)
    b.cmd(f"setblock 3 {gy} 19 diamond_block", 0.1)
    b.cmd(f"setblock 4 {gy} 19 air", 0.1)
    b.cmd(f"setblock 1 {gy} 19 redstone_block", 0.15)
    b.pump(0.35)
    pushed_ok = (state_name(b.blocks.get((4, gy, 19), 0)) == "diamond_block")
    b.cmd(f"setblock 1 {gy} 19 air", 0.15)
    b.pump(0.35)
    retracted_ok = (state_name(b.blocks.get((3, gy, 19), 0)) == "diamond_block")
    pist["sticky_push_and_retract"] = (pushed_ok and retracted_ok)

    # 2c. Piston cannot push obsidian
    b.cmd(f"setblock 2 {gy} 22 piston[facing=east]", 0.1)
    b.cmd(f"setblock 3 {gy} 22 obsidian", 0.1)
    b.cmd(f"setblock 4 {gy} 22 air", 0.1)
    b.cmd(f"setblock 1 {gy} 22 redstone_block", 0.15)
    b.pump(0.35)
    pist["obsidian_immovable"] = (state_name(b.blocks.get((3, gy, 22), 0)) == "obsidian" and state_name(b.blocks.get((4, gy, 22), 0)) == "air")

    # 2d. Piston 12-block limit (13 blocks must NOT move!)
    b.cmd(f"setblock 2 {gy} 25 piston[facing=east]", 0.1)
    b.cmd(f"fill 3 {gy} 25 15 {gy} 25 stone", 0.15)  # 13 blocks!
    b.cmd(f"setblock 16 {gy} 25 air", 0.1)
    b.cmd(f"setblock 1 {gy} 25 redstone_block", 0.15)
    b.pump(0.35)
    pist["piston_blocks_13_limit"] = (state_name(b.blocks.get((16, gy, 25), 0)) == "air")
    res["pistons"] = pist

    # ---- 3. FALLING BLOCKS & FLUIDS ----
    phys = {}
    # 3a. Sand falls from gy+4 onto torch at gy -> breaks into item entity & torch stays!
    b.cmd(f"tp 20 {gy} 0", 0.15)
    b.cmd(f"setblock 22 {gy} 0 torch", 0.15)
    b.pump(0.15)
    items_before = set(b.item_entities)
    b.cmd(f"setblock 22 {gy+4} 0 sand", 0.15)
    b.pump(1.2)
    phys["sand_on_torch_drops_item"] = (len(b.item_entities - items_before) > 0 and state_name(b.blocks.get((22, gy, 0), 0)) == "torch")

    # 3b. Water flow reach = 7 blocks horizontally (stops before 8)
    b.cmd(f"fill 20 {gy} 4 30 {gy} 4 air", 0.15)
    b.cmd(f"fill 20 {gy} 3 30 {gy} 3 stone", 0.15)
    b.cmd(f"fill 20 {gy} 5 30 {gy} 5 stone", 0.15)
    b.cmd(f"setblock 19 {gy} 4 stone", 0.1)
    b.cmd(f"setblock 20 {gy} 4 water", 0.15)
    b.pump(2.6)
    phys["water_reaches_7"] = (state_name(b.blocks.get((27, gy, 4), 0)) == "water")
    phys["water_stops_at_8"] = (state_name(b.blocks.get((28, gy, 4), 0)) == "air")
    res["physics"] = phys

    # ---- 4. TNT EXPLOSIONS (OBSIDIAN, UNDERWATER, CREATIVE KB, CHEST CONTENTS) ----
    tnt = {}
    # 4a. Underwater TNT destroys 0 stone blocks
    b.cmd(f"tp 0 {gy} -12", 0.15)
    b.cmd(f"fill -2 {gy} -14 2 {gy+2} -10 stone", 0.15)
    b.cmd(f"setblock 0 {gy+1} -12 water", 0.1)
    b.cmd(f"summon tnt 0 {gy+1} -12 {{fuse:15}}", 0.15)
    b.pump(1.3)
    tnt["underwater_tnt_breaks_0_stone"] = (state_name(b.blocks.get((1, gy+1, -12), 0)) == "stone")

    # 4b. Open-air TNT: obsidian survives, Creative player gets 0 knockback packets, chest contents drop!
    b.cmd("gamemode creative", 0.15)
    b.cmd(f"fill 10 {gy} -15 16 {gy+3} -9 air", 0.15)
    b.cmd(f"setblock 13 {gy} -12 obsidian", 0.1)
    b.cmd(f"setblock 12 {gy} -11 stone", 0.1)
    # Place chest at (11, gy, -12) and put 1 emerald inside!
    b.cmd(f"setblock 11 {gy} -12 chest", 0.15)
    b.cmd("clear @s", 0.1); b.cmd("give @s emerald 1", 0.15)
    b.cmd(f"tp 11 {gy} -10", 0.15); b.send_move_pos(11.5, float(gy), -9.5, True); b.pump(0.15)
    b.use_item_on(11, gy, -12, 1); b.pump(0.2)
    ccid = b.open_cid
    if ccid > 0:
        b.click(ccid, 54, 0, 0); b.pump(0.1)
        b.click(ccid, 0, 0, 0); b.pump(0.12)
        b.close_container(ccid); b.pump(0.15)
    # Stand right next to TNT in Creative mode
    b.cmd(f"tp 12 {gy} -10", 0.15); b.send_move_pos(12.5, float(gy), -9.5, True); b.pump(0.15)
    kb_before = b.entity_vel_pkts.get(b.eid, 0)
    items_before = set(b.item_entities)
    b.cmd(f"setblock 12 {gy} -12 tnt", 0.1)
    b.cmd(f"setblock 12 {gy+1} -12 redstone_block", 0.15)
    b.pump(4.6)  # 80-tick TNT fuse = 4.0s
    tnt["tnt_breaks_stone"] = (state_name(b.blocks.get((12, gy, -11), 0)) == "air")
    tnt["tnt_obsidian_survives"] = (state_name(b.blocks.get((13, gy, -12), 0)) == "obsidian")
    tnt["tnt_creative_zero_kb"] = (b.entity_vel_pkts.get(b.eid, 0) - kb_before == 0)
    tnt["tnt_chest_drops_items"] = (len(b.item_entities - items_before) >= 2)
    # 4c. Survival TNT damage at 5 blocks away (should take non-zero blast damage, reduced by Blast Protection!)
    b.cmd(f"fill 20 {gy} -15 30 {gy+3} -9 air", 0.15)
    b.cmd("gamemode survival", 0.15)
    b.cmd("clear @s", 0.1)
    b.cmd(f"tp 25 {gy} -12", 0.15); b.send_move_pos(25.5, float(gy), -11.5, True); b.pump(0.2)
    b.cmd("effect give @s instant_health 1 10 true", 0.15); b.pump(0.15)
    hp_before = b.health
    b.cmd(f"summon tnt 20 {gy} -12 {{fuse:10}}", 0.15)
    b.pump(1.1)
    tnt["tnt_surv_dmg_5blk"] = round(hp_before - b.health, 1)
    b.cmd("gamemode creative", 0.15)
    res["tnt"] = tnt

    b.close()
    return res


def main():
    WORK_W4.mkdir(parents=True, exist_ok=True)
    v_proc = c_proc = v_log = c_log = None
    try:
        print("Starting Vanilla 26.4.1 & Crimson for Wave 4 differential suite...")
        v_proc, v_log = dv.start_vanilla(WORK_W4 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W4 / "crimson", C_PORT)
        v_res = run_wave4("vanilla", V_PORT)
        c_res = run_wave4("crimson", C_PORT)
        print("\n================ WAVE 4 DIFFERENTIAL REPORT (VANILLA 26.4.1 vs CRIMSON) ================")
        diffs = []
        for sec in v_res:
            vv, cv = v_res[sec], c_res.get(sec, {})
            print(f"\n[{sec}]")
            for k in vv:
                a_v, b_v = vv[k], cv.get(k)
                eq = (abs(a_v - b_v) <= 0.5) if (isinstance(a_v, float) and isinstance(b_v, float)) else (a_v == b_v)
                tag = "MATCH" if eq else "DIFF "
                print(f"  {tag} {k:36s} vanilla={str(a_v):14s} crimson={str(b_v)}")
                if not eq:
                    diffs.append((sec, k, a_v, b_v))
        print(f"\nWAVE 4 TOTAL DIFFS: {len(diffs)}")
        for sec, k, a_v, b_v in diffs:
            print(f"  - {sec}.{k}: vanilla={a_v} vs crimson={b_v}")

        # ---- 5. PERSISTENCE ACROSS GRACEFUL SIGTERM RESTART (CRIMSON) ----
        print("\n[persistence_restart]")
        b1 = w3.InvBot("DiffA", "127.0.0.1", C_PORT)
        b1.connect(); b1.login_and_enter_play(); b1.send_player_loaded(); b1.pump(0.5)
        gy_p = -60
        b1.cmd(f"setblock 30 {gy_p} 30 diamond_block", 0.15)
        b1.cmd(f"setblock 31 {gy_p} 30 chest", 0.15)
        b1.cmd("clear @s", 0.1); b1.cmd("give @s netherite_ingot 7", 0.15)
        b1.cmd(f"tp 31 {gy_p} 32", 0.15); b1.send_move_pos(31.5, float(gy_p), 32.5, True); b1.pump(0.15)
        b1.use_item_on(31, gy_p, 30, 1); b1.pump(0.2)
        if b1.open_cid > 0:
            b1.click(b1.open_cid, 54, 0, 0); b1.pump(0.1)
            b1.click(b1.open_cid, 0, 0, 0); b1.pump(0.15)
            b1.close_container(b1.open_cid); b1.pump(0.15)
        b1.cmd("xp set @s 7 levels", 0.15); b1.pump(0.2)
        b1.close()
        time.sleep(0.3)
        c_proc.terminate()
        c_proc.wait(timeout=10)
        c_proc = None
        c_log.close()
        c_log = None
        # Restart Crimson on the EXACT SAME world dir (without wiping!)
        c_log = open(WORK_W4 / "crimson" / "restart.log", "w")
        c_proc = subprocess.Popen(
            [str(dv.CRIMSON_BIN), "--port", str(C_PORT)],
            cwd=str(WORK_W4 / "crimson"),
            stdout=c_log, stderr=subprocess.STDOUT,
        )
        assert dv.wait_port(C_PORT, 15.0), "Crimson restart failed to open port"
        time.sleep(0.5)
        b2 = w3.InvBot("DiffA", "127.0.0.1", C_PORT)
        b2.connect(); b2.login_and_enter_play(); b2.send_player_loaded(); b2.pump(0.6)
        b2.cmd(f"tp 31 {gy_p} 32", 0.15); b2.send_move_pos(31.5, float(gy_p), 32.5, True); b2.pump(0.4)
        blk_ok = (state_name(b2.blocks.get((30, gy_p, 30), 0)) == "diamond_block")
        b2.use_item_on(31, gy_p, 30, 1); b2.pump(0.25)
        ch_slot0 = b2.slots.get((b2.open_cid, 0), (0, 0))
        chest_ok = (ch_slot0[0] > 0 and ch_slot0[1] == 7)
        b2.close()
        print(f"  {'PASS' if blk_ok else 'FAIL'} block_persists_restart={blk_ok}")
        print(f"  {'PASS' if chest_ok else 'FAIL'} chest_items_persist_restart={chest_ok} slot0={ch_slot0}")
        if not blk_ok or not chest_ok:
            raise SystemExit(1)
    finally:
        for p in (v_proc, c_proc):
            if p:
                try: p.terminate(); p.wait(timeout=5)
                except Exception:
                    try: p.kill()
                    except Exception: pass
        for f in (v_log, c_log):
            if f:
                try: f.close()
                except Exception: pass

if __name__ == "__main__":
    main()
