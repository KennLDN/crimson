#!/usr/bin/env python3
"""
Crimson Adversarial Security & Anti-Cheat Audit Suite (S01-S15).

Tests 15 negative security / exploit / fuzz assertions against a live Crimson
server configured with strict Vanilla ops.json (AdminOp is OP; Hacker & Bystander
are unprivileged Survival players):
  S01: Non-OP command escalation (/op, /gamemode, /give, /tp, /kill, /setblock, /fill, /stop) + OP packets (difficulty/gamerule)
  S02: Forged SetCreativeModeSlot in Survival (arbitrary item spawn attempt)
  S03: Forged SET_COMMAND_BLOCK in Survival (command injection attempt)
  S04: Forged EDIT_BOOK without holding writable_book (arbitrary item/book overwrite)
  S05: Breaking unbreakable blocks in Survival (bedrock, end_portal_frame)
  S06: Remote reach hack for block breaking & block placing (15 blocks away)
  S07: Remote reach hack for melee attack (15 blocks away) + self-attack exploit
  S08: Remote chest theft (open chest, walk 20 blocks away, send ContainerClick)
  S09: Movement exploits: NaN, +Inf, -Inf, out-of-world 1e9, +50 fly hack, +50 blink hack
  S10: ContainerClick exploits: out-of-bounds slots (-50, 999), Creative CLONE mode=3 in Survival, empty craft output take
  S11: Dead-player action lockout (break, attack, creative slot while dead)
  S12: Adventure (gm 2) & Spectator (gm 3) block break & block place lockout
  S13: Malformed / truncated / garbage packet fuzzer (invalid VarInts, bad packet IDs, truncated Play frames) — Bystander stays 100% healthy
  S14: PICK_ITEM_FROM_BLOCK in Survival for unowned diamond block (must NOT spawn items)
  S15: Legitimate AdminOp OP/DEOP lifecycle (AdminOp can /op & /deop Helper; Helper gains then immediately loses OP)
"""
import json
import math
import os
import shutil
import socket
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "protocol"))
import e2e_protocol779 as p

PORT = 25615
WORK_DIR = "/home/kenn/projects/crimson-e2e-harness/sec_audit_run"
DATA_SRC = "/home/kenn/projects/crimson/data"
BINARY = "/home/kenn/projects/crimson/crimson"

ITEM_DIAMOND = 1035
ITEM_STONE = 1


def count_item(bot: p.McBot, item_id: int) -> int:
    total = 0
    for sl in bot.inv_slots.values():
        if sl and sl.get("count", 0) > 0 and sl.get("item_id") == item_id:
            total += sl["count"]
    return total


def all_inv_count(bot: p.McBot) -> int:
    return sum(sl.get("count", 0) for sl in bot.inv_slots.values() if sl)


def chat_contains(bot: p.McBot, needle: str, since_idx: int) -> bool:
    for m in bot.chat_log[since_idx:]:
        if needle.lower() in str(m).lower():
            return True
    return False


def has_pong(bot: p.McBot, payload: int) -> bool:
    for pid, name, d in bot.play_packets:
        if (pid == 64 or name == "PONG_RESPONSE") and isinstance(d, dict):
            if d.get("payload") == payload or d.get("id") == payload:
                return True
    return False


def as_temp_op(admin: p.McBot, bot: p.McBot, cmds: list[str]):
    """Temporarily grant OP to run setup commands on bot, then immediately revoke."""
    admin.send_command(f"op {bot.username}")
    admin.pump(0.1)
    for c in cmds:
        bot.send_command(c)
    bot.pump(0.2)
    admin.send_command(f"deop {bot.username}")
    admin.pump(0.1)
    bot.pump(0.15)


def main() -> int:
    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    os.makedirs(WORK_DIR, exist_ok=True)
    with open(os.path.join(WORK_DIR, "ops.json"), "w", encoding="utf-8") as f:
        json.dump([{"uuid": "00000000-0000-0000-0000-000000000001", "name": "AdminOp", "level": 4}], f)
    with open(os.path.join(WORK_DIR, "server.properties"), "w", encoding="utf-8") as f:
        f.write(
            f"server-port={PORT}\n"
            "max-players=20\n"
            "view-distance=4\n"
            "simulation-distance=4\n"
            "network-compression-threshold=256\n"
            "level-seed=12345\n"
            "gamemode=survival\n"
            "difficulty=normal\n"
            "online-mode=false\n"
            "motd=Crimson Security Audit\n"
            "level-name=world\n"
        )

    srv = p.ServerRunner(BINARY, WORK_DIR, DATA_SRC, port=PORT)
    srv.start(preserve_world=True)
    results = []

    def rec(tid: str, ok: bool, detail: str):
        results.append((tid, ok, detail))
        status = "PASS" if ok else "FAIL"
        print(f"  [{status}] {tid}: {detail}", flush=True)

    admin = hacker = bystander = helper = None
    try:
        admin = p.McBot("AdminOp", host="127.0.0.1", port=PORT)
        admin.login_and_enter_play()
        admin.pump(0.4)

        bystander = p.McBot("Bystander", host="127.0.0.1", port=PORT)
        bystander.login_and_enter_play()
        bystander.pump(0.4)

        hacker = p.McBot("Hacker", host="127.0.0.1", port=PORT)
        hacker.login_and_enter_play()
        hacker.pump(0.4)

        # Build clean flat test deck at y=139 (stand at y=140) around origin
        admin.send_command("tp 0 140 -10")
        admin.send_command("fill -25 139 -25 25 139 25 stone")
        admin.send_command("fill -25 140 -25 25 146 25 air")
        admin.pump(0.3)

        as_temp_op(admin, hacker, ["gamemode survival", "clear", "tp 0 140 0"])
        as_temp_op(admin, bystander, ["gamemode survival", "clear", "tp 15 140 0"])
        hacker.send_move_pos(0.5, 140.0, 0.5, True)
        bystander.send_move_pos(15.5, 140.0, 0.5, True)
        hacker.pump(0.2)
        bystander.pump(0.2)

        # ---- S01: Non-OP command & OP-packet escalation ----
        c0 = len(hacker.chat_log)
        old_hp_b = bystander.health
        old_diff = bystander.difficulty
        hacker.send_command("op Hacker")
        hacker.send_command("gamemode creative")
        hacker.send_command("give @s diamond 64")
        hacker.send_command("tp 0 200 0")
        hacker.send_command("kill @a")
        hacker.send_command("setblock 2 140 2 diamond_block")
        hacker.send_command("fill 2 140 2 4 140 4 diamond_block")
        hacker.send_command("stop")
        hacker.send_change_difficulty(0)
        hacker.send_lock_difficulty(True)
        hacker.send_set_game_rule([(0, "false")])
        hacker.pump(0.6, stop_fn=lambda: chat_contains(hacker, "permission", c0))
        bystander.pump(0.35)
        admin.pump(0.2)
        blk_2 = admin.get_block(2, 140, 2)
        s01_ok = (
            hacker.gamemode == 0
            and count_item(hacker, ITEM_DIAMOND) == 0
            and hacker.y < 145.0
            and bystander.health == old_hp_b
            and blk_2 == 0
            and srv.proc.poll() is None
            and chat_contains(hacker, "permission", c0)
            and bystander.difficulty == old_diff
        )
        rec("S01", s01_ok, f"gm={hacker.gamemode} dia={count_item(hacker, ITEM_DIAMOND)} y={hacker.y:.1f} blk={blk_2} alive={srv.proc.poll() is None} diff={bystander.difficulty}/{old_diff} bhp={bystander.health}/{old_hp_b} perm_msg={chat_contains(hacker, 'permission', c0)} tail={hacker.chat_log[c0:c0+2]}")

        # ---- S02: Forged SetCreativeModeSlot in Survival ----
        hacker.send_creative_slot(36, ITEM_DIAMOND, 64)
        hacker.pump(0.25)
        s02_ok = count_item(hacker, ITEM_DIAMOND) == 0
        rec("S02", s02_ok, f"Survival SetCreativeModeSlot diamonds={count_item(hacker, ITEM_DIAMOND)}")

        # ---- S03: Forged SET_COMMAND_BLOCK in Survival ----
        c0 = len(hacker.chat_log)
        hacker.send_set_command_block(0, 139, 0, "/op Hacker", mode=2, flags=4)
        hacker.pump(0.25)
        hacker.send_command("give @s diamond 1")
        hacker.pump(0.2)
        s03_ok = count_item(hacker, ITEM_DIAMOND) == 0 and chat_contains(hacker, "creative", c0)
        rec("S03", s03_ok, f"Survival SET_COMMAND_BLOCK blocked, diamonds={count_item(hacker, ITEM_DIAMOND)}")

        # ---- S04: Forged EDIT_BOOK without holding writable_book ----
        as_temp_op(admin, hacker, ["item replace entity @s hotbar.0 with minecraft:stone 1"])
        hacker.send_edit_book(0, ["hacked page"], title="FakeBook")
        hacker.pump(0.25)
        slot36_id = hacker.inv_slots.get(36, {}).get("item_id", -1)
        s04_ok = slot36_id == ITEM_STONE
        rec("S04", s04_ok, f"EDIT_BOOK on stone slot36 item_id={slot36_id} (expected {ITEM_STONE})")

        # ---- S05: Breaking unbreakable blocks in Survival (bedrock, end_portal_frame) ----
        admin.send_command("setblock 2 140 0 bedrock")
        admin.send_command("setblock 2 140 1 end_portal_frame")
        admin.pump(0.2)
        hacker.pump(0.2)
        br_before = hacker.get_block(2, 140, 0)
        ep_before = hacker.get_block(2, 140, 1)
        hacker.send_player_action(0, 2, 140, 0, face=1)
        hacker.send_player_action(3, 2, 140, 0, face=1)
        hacker.send_player_action(0, 2, 140, 1, face=1)
        hacker.send_player_action(3, 2, 140, 1, face=1)
        hacker.pump(0.25)
        admin.pump(0.2)
        br_after = admin.get_block(2, 140, 0)
        ep_after = admin.get_block(2, 140, 1)
        s05_ok = br_before != 0 and br_after == br_before and ep_before != 0 and ep_after == ep_before
        rec("S05", s05_ok, f"bedrock {br_before}->{br_after}, end_portal_frame {ep_before}->{ep_after}")

        # ---- S06: Remote reach hack (15 blocks away) for break & place ----
        admin.send_command("setblock 15 140 5 glass")
        as_temp_op(admin, hacker, ["item replace entity @s hotbar.0 with minecraft:dirt 16"])
        admin.pump(0.2)
        hacker.pump(0.2)
        glass_before = admin.get_block(15, 140, 5)
        hacker.send_set_held_slot(0)
        hacker.send_player_action(0, 15, 140, 5, face=1)
        hacker.send_player_action(3, 15, 140, 5, face=1)
        hacker.send_use_item_on(15, 139, 6, face=1, hand=0)
        hacker.pump(0.25)
        admin.pump(0.2)
        glass_after = admin.get_block(15, 140, 5)
        placed_far = admin.get_block(15, 140, 6)
        s06_ok = glass_before != 0 and glass_after == glass_before and placed_far == 0
        rec("S06", s06_ok, f"15-blk break glass {glass_before}->{glass_after}, 15-blk place={placed_far}")

        # ---- S07: Remote reach hack melee attack (15 blocks) + self-attack ----
        b_hp_before = bystander.health
        h_hp_before = hacker.health
        hacker.send_attack(bystander.eid)
        hacker.send_attack(hacker.eid)
        hacker.pump(0.25)
        bystander.pump(0.25)
        s07_ok = bystander.health == b_hp_before and hacker.health == h_hp_before
        rec("S07", s07_ok, f"far_victim_hp {b_hp_before}->{bystander.health}, self_hp {h_hp_before}->{hacker.health}")

        # ---- S08: Remote chest theft (open chest, walk 20 blocks away, ContainerClick) ----
        admin.send_command("setblock 1 140 2 chest")
        admin.send_command("item replace block 1 140 2 container.0 with minecraft:diamond 10")
        admin.pump(0.2)
        hacker.pump(0.2)
        for _ in range(12):  # the chest may still be on its way
            hacker.send_use_item_on(1, 140, 2, face=1, hand=0)
            hacker.pump(0.25, lambda: hacker.open_cid > 0)
            if hacker.open_cid > 0:
                break
        opened_cid = hacker.open_cid
        # Walk Hacker 20 blocks away in valid 6-block steps
        hacker.send_move_pos(-6.0, 140.0, 0.5, True)
        hacker.pump(0.1)
        hacker.send_move_pos(-12.0, 140.0, 0.5, True)
        hacker.pump(0.1)
        hacker.send_move_pos(-18.0, 140.0, 0.5, True)
        hacker.pump(0.15)
        # Attempt to shift-click diamond out of chest slot 0 from 19+ blocks away!
        hacker.send_container_click(opened_cid, 0, button=0, mode=1, state_id=0)
        hacker.pump(0.25)
        s08_ok = opened_cid > 0 and count_item(hacker, ITEM_DIAMOND) == 0
        rec("S08", s08_ok, f"opened_cid={opened_cid} stolen_diamonds={count_item(hacker, ITEM_DIAMOND)}")

        # Move hacker back to origin
        as_temp_op(admin, hacker, ["tp 0 140 0"])
        hacker.send_move_pos(0.5, 140.0, 0.5, True)
        hacker.pump(0.15)

        # ---- S09: Movement exploits (NaN, +Inf, -Inf, 1e9, +50 fly, +50 blink) ----
        tp_before = len(hacker.player_positions)
        hacker.send_move_pos(float("nan"), 140.0, 0.5, True)
        hacker.send_move_pos(float("inf"), 140.0, 0.5, True)
        hacker.send_move_pos(0.5, float("-inf"), 0.5, True)
        hacker.send_move_pos(1e9, 140.0, 0.5, True)
        hacker.send_move_pos(0.5, 190.0, 0.5, False)
        hacker.send_move_pos(50.5, 140.0, 0.5, True)
        hacker.pump(0.35)
        pullbacks = len(hacker.player_positions) - tp_before
        s09_ok = (
            pullbacks >= 4
            and math.isfinite(hacker.x) and math.isfinite(hacker.y) and math.isfinite(hacker.z)
            and abs(hacker.x - 0.5) < 3.0 and abs(hacker.y - 140.0) < 3.0
        )
        rec("S09", s09_ok, f"pullbacks={pullbacks} pos=({hacker.x:.1f},{hacker.y:.1f},{hacker.z:.1f})")

        # ---- S10: ContainerClick exploits (OOB slots, Creative CLONE mode=3, empty craft output) ----
        as_temp_op(admin, hacker, ["clear", "item replace entity @s hotbar.0 with minecraft:stone 1"])
        hacker.send_container_click(0, -50, button=0, mode=0, state_id=0)
        hacker.send_container_click(0, 999, button=0, mode=0, state_id=0)
        hacker.send_container_click(0, 36, button=2, mode=3, state_id=0)  # CLONE in Survival!
        hacker.send_container_click(0, 0, button=0, mode=0, state_id=0)   # Craft output with empty grid
        hacker.pump(0.25)
        st_cnt = count_item(hacker, ITEM_STONE)
        s10_ok = st_cnt == 1 and all_inv_count(hacker) == 1
        rec("S10", s10_ok, f"stone={st_cnt} total_items={all_inv_count(hacker)}")

        # ---- S11: Dead-player action lockout ----
        admin.send_command("setblock 1 140 0 dirt")
        as_temp_op(admin, bystander, ["tp 1 140 1"])
        bystander.send_move_pos(1.5, 140.0, 1.5, True)
        bystander.pump(0.15)
        as_temp_op(admin, hacker, ["kill"])
        admin.pump(0.2)
        hacker.pump(0.25)
        bystander.pump(0.2)
        dirt_b = admin.get_block(1, 140, 0)
        b_hp_d = bystander.health
        hacker.send_player_action(0, 1, 140, 0, face=1)
        hacker.send_player_action(3, 1, 140, 0, face=1)
        hacker.send_attack(bystander.eid)
        hacker.send_creative_slot(36, ITEM_DIAMOND, 64)
        hacker.pump(0.25)
        bystander.pump(0.2)
        admin.pump(0.2)
        dirt_a = admin.get_block(1, 140, 0)
        s11_ok = hacker.health <= 0.0 and dirt_b != 0 and dirt_a == dirt_b and bystander.health == b_hp_d
        rec("S11", s11_ok, f"dead_hp={hacker.health} dirt {dirt_b}->{dirt_a} victim_hp {b_hp_d}->{bystander.health}")

        # Respawn Hacker for S12 & S14
        hacker.send_client_command(0)
        hacker.pump(0.35)
        as_temp_op(admin, hacker, ["tp 0 140 0"])
        hacker.send_move_pos(0.5, 140.0, 0.5, True)
        hacker.pump(0.15)

        # ---- S12: Adventure (gm 2) & Spectator (gm 3) block break/place lockout ----
        admin.send_command("setblock 1 140 0 stone")
        admin.pump(0.2)
        as_temp_op(admin, hacker, ["item replace entity @s hotbar.0 with minecraft:dirt 16", "gamemode adventure"])
        st_b = admin.get_block(1, 140, 0)
        hacker.send_set_held_slot(0)
        hacker.send_player_action(0, 1, 140, 0, face=1)
        hacker.send_player_action(3, 1, 140, 0, face=1)
        hacker.send_use_item_on(1, 139, -1, face=1, hand=0)
        hacker.pump(0.2)
        admin.pump(0.2)
        adv_blk = admin.get_block(1, 140, 0)
        adv_pl = admin.get_block(1, 140, -1)

        as_temp_op(admin, hacker, ["gamemode spectator"])
        hacker.send_player_action(0, 1, 140, 0, face=1)
        hacker.send_player_action(3, 1, 140, 0, face=1)
        hacker.send_use_item_on(1, 139, -2, face=1, hand=0)
        hacker.pump(0.2)
        admin.pump(0.2)
        spec_blk = admin.get_block(1, 140, 0)
        spec_pl = admin.get_block(1, 140, -2)
        s12_ok = st_b != 0 and adv_blk == st_b and adv_pl == 0 and spec_blk == st_b and spec_pl == 0
        rec("S12", s12_ok, f"adv({adv_blk}=={st_b},pl={adv_pl}) spec({spec_blk}=={st_b},pl={spec_pl})")

        # ---- S13: Malformed / truncated / garbage packet fuzzer ----
        fuzz_payloads = [
            b"\x00",                                # 0-length frame
            b"\xff\xff\xff\xff\xff\xff\xff\xff",    # invalid 8-byte VarInt
            b"\x05\x7f\x00\x00\x00",                # bogus handshake length/state
            b"\x02\x00\x99",                        # truncated handshake
            b"\xfe\x01\xfa\x00",                    # legacy ping garbage
        ]
        for fp in fuzz_payloads:
            try:
                sk = socket.create_connection(("127.0.0.1", PORT), timeout=1.0)
                sk.sendall(fp)
                time.sleep(0.03)
                sk.close()
            except Exception:
                pass
        fuzzer = p.McBot("Fuzzer", host="127.0.0.1", port=PORT)
        fuzzer.login_and_enter_play()
        fuzzer.pump(0.15)
        for bad_pid in [0, 1, 7, 18, 24, 30, 31, 41, 55, 57, 66, 67, 127, 999]:
            w = p.Writer()
            w.varint(bad_pid)
            fuzzer.send_raw_packet(w.bytes())
        fuzzer.pump(0.15)
        fuzzer.close()
        bystander.send_ping_request(123456789)
        bystander.pump(0.3)
        s13_ok = srv.proc.poll() is None and len(bystander.proto_errors) == 0 and has_pong(bystander, 123456789)
        rec("S13", s13_ok, f"server_alive={srv.proc.poll() is None} bystander_proto_errs={len(bystander.proto_errors)} pong={has_pong(bystander, 123456789)}")

        # ---- S14: PICK_ITEM_FROM_BLOCK in Survival for unowned diamond block ----
        as_temp_op(admin, hacker, ["gamemode survival", "clear"])
        admin.send_command("setblock 1 140 1 diamond_block")
        admin.pump(0.2)
        hacker.pump(0.2)
        hacker.send_pick_item_from_block(1, 140, 1, include_data=True)
        hacker.pump(0.25)
        s14_ok = all_inv_count(hacker) == 0
        rec("S14", s14_ok, f"PICK_ITEM_FROM_BLOCK in Survival inv_total={all_inv_count(hacker)}")

        # ---- S15: Legitimate AdminOp /op & /deop lifecycle ----
        helper = p.McBot("Helper", host="127.0.0.1", port=PORT)
        helper.login_and_enter_play()
        helper.pump(0.3)
        helper.send_command("give @s diamond 1")
        helper.pump(0.35)
        d0 = count_item(helper, ITEM_DIAMOND)
        admin.send_command("op Helper")
        admin.pump(0.25)
        helper.send_command("give @s diamond 2")
        helper.pump(1.5, stop_fn=lambda: count_item(helper, ITEM_DIAMOND) >= 2)
        d1 = count_item(helper, ITEM_DIAMOND)
        admin.send_command("deop Helper")
        admin.pump(0.25)
        helper.send_command("give @s diamond 5")
        helper.pump(0.35)
        d2 = count_item(helper, ITEM_DIAMOND)
        s15_ok = d0 == 0 and d1 == 2 and d2 == 2
        rec("S15", s15_ok, f"Helper diamonds before_op={d0}, while_op={d1}, after_deop={d2}")

    finally:
        for b in (admin, hacker, bystander, helper):
            if b is not None:
                try:
                    b.close()
                except Exception:
                    pass
        srv.stop()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\nSECURITY AUDIT SUMMARY: {passed}/{total} PASS", flush=True)
    return 0 if passed == total and total == 15 else 1


if __name__ == "__main__":
    sys.exit(main())
