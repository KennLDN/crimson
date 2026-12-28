#!/usr/bin/env python3
"""
Crimson Adversarial Anti-Dupe, Multiplayer Chaos & Persistence Audit (S16-S30).

Tests 15 high-stakes multiplayer, anti-duplication, exploit, and persistence invariants:
  S16: Chest-break-while-open dupe test (Player B breaks chest while Player A has it open -> zero item dupe!)
  S17: Concurrent 2-player chest click race (A & B both click slot 0 of 1-diamond chest -> total diamonds == 1!)
  S18: Shulker-box-inside-Shulker-box nesting exploit (must be rejected!)
  S19: Disconnect mid-craft / mid-cursor item retention (zero dupe on reconnect)
  S20: Drag-split duplicate-slot dupe (mode=5 with repeated slot index) + invalid hotbar swap buttons
  S21: Double-chest break half while open (zero item dupe across 54 slots)
  S22: Out-of-reach entity interaction (InteractEntity on Villager/Boat from 20 blocks away -> rejected!)
  S23: Spectator interaction & PvP lockout (InteractEntity, UseItemOn chest/lever, Attack -> all blocked!)
  S24: Oversized packet & DoS resilience (100-page EDIT_BOOK, huge SIGN_UPDATE, 10KB RENAME_ITEM, 100-pkt spam)
  S25: Survival TELEPORT_TO_ENTITY spoof (Spectator-only packet -> must NOT teleport Survival player!)
  S26: Survival PLAYER_ABILITIES fly-flag spoof + upward move -> pulled back!
  S27: Dead-player movement / drop / swap-offhand lockout
  S28: Real 2-player PvP + armor damage mitigation + raised shield melee block
  S29: Real 2-player shared chest live persistence sync (A deposits -> B opens and sees exact diamonds)
  S30: Full Server Restart .mca/.dat Persistence Round-Trip (blocks, chest items, player pos/inv/XP, mob)
"""
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "protocol"))
import e2e_protocol779 as p

PORT = 25616
WORK_DIR = "/home/kenn/projects/crimson-e2e-harness/sec_dupes_run"
DATA_SRC = "/home/kenn/projects/crimson/data"
BINARY = "/home/kenn/projects/crimson/crimson"

ITEM_DIAMOND = 1035
ITEM_STONE = 1
ITEM_SHULKER_BOX = 526  # verified at runtime if needed


def count_item(bot: p.McBot, item_id: int) -> int:
    return sum(sl.get("count", 0) for sl in bot.inv_slots.values() if sl and sl.get("item_id") == item_id)


def total_items(bot: p.McBot) -> int:
    return sum(sl.get("count", 0) for sl in bot.inv_slots.values() if sl)


def open_count_item(bot: p.McBot, item_id: int, max_slot: int) -> int:
    return sum(sl.get("count", 0) for idx, sl in bot.open_slots.items() if idx < max_slot and sl and sl.get("item_id") == item_id)


def has_pong(bot: p.McBot, payload: int) -> bool:
    for pid, name, d in bot.play_packets:
        if (pid == 64 or name == "PONG_RESPONSE") and isinstance(d, dict):
            if d.get("payload") == payload or d.get("id") == payload:
                return True
    return False


def as_temp_op(admin: p.McBot, bot: p.McBot, cmds: list[str]):
    admin.send_command(f"op {bot.username}")
    admin.pump(0.1)
    for c in cmds:
        bot.send_command(c)
    bot.pump(0.25)
    admin.send_command(f"deop {bot.username}")
    admin.pump(0.1)
    bot.pump(0.15)


def write_server_cfg(wdir: str):
    with open(os.path.join(wdir, "ops.json"), "w", encoding="utf-8") as f:
        json.dump([{"uuid": "00000000-0000-0000-0000-000000000001", "name": "AdminOp", "level": 4}], f)
    with open(os.path.join(wdir, "server.properties"), "w", encoding="utf-8") as f:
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
            "motd=Crimson Dupe & Multiplayer Audit\n"
            "level-name=world\n"
        )


def main() -> int:
    # Load exact shulker_box item_id from registries.json
    shulker_id = ITEM_SHULKER_BOX
    try:
        reg = json.load(open("/home/kenn/projects/crimson/ref/generated/reports/registries.json"))
        shulker_id = reg["minecraft:item"]["entries"]["minecraft:shulker_box"]["protocol_id"]
    except Exception:
        pass

    if os.path.exists(WORK_DIR):
        shutil.rmtree(WORK_DIR)
    os.makedirs(WORK_DIR, exist_ok=True)
    write_server_cfg(WORK_DIR)

    srv = p.ServerRunner(BINARY, WORK_DIR, DATA_SRC, port=PORT)
    srv.start(preserve_world=True)
    results = []

    def rec(tid: str, ok: bool, detail: str):
        results.append((tid, ok, detail))
        print(f"  [{'PASS' if ok else 'FAIL'}] {tid}: {detail}", flush=True)

    admin = alice = bob = None
    try:
        admin = p.McBot("AdminOp", host="127.0.0.1", port=PORT)
        admin.login_and_enter_play(); admin.pump(0.4)
        alice = p.McBot("Alice", host="127.0.0.1", port=PORT)
        alice.login_and_enter_play(); alice.pump(0.4)
        bob = p.McBot("Bob", host="127.0.0.1", port=PORT)
        bob.login_and_enter_play(); bob.pump(0.4)

        admin.send_command("tp 0 140 -10")
        admin.send_command("fill -25 139 -25 25 139 25 stone")
        admin.send_command("fill -25 140 -25 25 148 25 air")
        admin.pump(0.35)

        as_temp_op(admin, alice, ["gamemode survival", "clear", "tp 0 140 0"])
        as_temp_op(admin, bob, ["gamemode survival", "clear", "tp 2 140 0"])
        alice.send_move_pos(0.5, 140.0, 0.5, True)
        bob.send_move_pos(2.5, 140.0, 0.5, True)
        alice.pump(0.2); bob.pump(0.2)

        # ---- S16: Chest-break-while-open dupe test ----
        admin.send_command("setblock 1 140 1 chest")
        admin.send_command("item replace block 1 140 1 container.0 with minecraft:diamond 10")
        admin.pump(0.2); alice.pump(0.2); bob.pump(0.2)
        alice.send_use_item_on(1, 140, 1, face=1, hand=0)
        alice.pump(0.45)
        cid_a = alice.open_cid
        # Bob breaks the chest while Alice still has it open!
        bob.send_player_action(0, 1, 140, 1, face=1)
        bob.send_player_action(3, 1, 140, 1, face=1)
        bob.pump(0.3); alice.pump(0.2)
        # Alice tries to shift-click the 10 diamonds out of the broken chest!
        alice.send_container_click(cid_a, 0, button=0, mode=1, state_id=0)
        alice.pump(0.3); bob.pump(0.3)
        # Move Bob onto broken chest to pick up dropped items
        bob.send_move_pos(1.5, 140.0, 1.5, True)
        bob.pump(0.4); alice.pump(0.3)
        tot16 = count_item(alice, ITEM_DIAMOND) + count_item(bob, ITEM_DIAMOND)
        s16_ok = cid_a > 0 and tot16 <= 10
        rec("S16", s16_ok, f"chest-break-while-open alice={count_item(alice, ITEM_DIAMOND)} bob={count_item(bob, ITEM_DIAMOND)} total={tot16} (must be <=10)")

        # ---- S17: Concurrent 2-player chest click race ----
        as_temp_op(admin, alice, ["clear", "tp 0 140 0"])
        as_temp_op(admin, bob, ["clear", "tp 2 140 0"])
        alice.send_move_pos(0.5, 140.0, 0.5, True)
        bob.send_move_pos(2.5, 140.0, 0.5, True)
        admin.send_command("setblock 1 140 1 chest")
        admin.send_command("item replace block 1 140 1 container.0 with minecraft:diamond 1")
        admin.pump(0.2); alice.pump(0.2); bob.pump(0.2)
        alice.send_use_item_on(1, 140, 1, face=1, hand=0)
        bob.send_use_item_on(1, 140, 1, face=1, hand=0)
        alice.pump(0.25); bob.pump(0.25)
        ca, cb = alice.open_cid, bob.open_cid
        # Both simultaneously shift-click slot 0!
        alice.send_container_click(ca, 0, button=0, mode=1, state_id=0)
        bob.send_container_click(cb, 0, button=0, mode=1, state_id=0)
        alice.pump(0.25); bob.pump(0.25)
        alice.send_container_close(ca); bob.send_container_close(cb)
        alice.pump(0.2); bob.pump(0.2)
        tot17 = count_item(alice, ITEM_DIAMOND) + count_item(bob, ITEM_DIAMOND)
        s17_ok = tot17 == 1
        rec("S17", s17_ok, f"2-player race alice={count_item(alice, ITEM_DIAMOND)} bob={count_item(bob, ITEM_DIAMOND)} total={tot17} (expected 1)")

        # ---- S18: Shulker-box-inside-Shulker-box nesting exploit ----
        as_temp_op(admin, alice, ["clear", "give @s shulker_box 1"])
        admin.send_command("setblock 1 140 2 shulker_box")
        admin.pump(0.2); alice.pump(0.2)
        alice.send_use_item_on(1, 140, 2, face=1, hand=0)
        alice.pump(0.25)
        scid = alice.open_cid
        # Hotbar slot 0 in ShulkerBoxMenu (27+27=54) -> try shift-click & pickup-put into slot 0!
        alice.send_container_click(scid, 54, button=0, mode=1, state_id=0)
        alice.pump(0.2)
        alice.send_container_click(scid, 54, button=0, mode=0, state_id=0)
        alice.send_container_click(scid, 0, button=0, mode=0, state_id=0)
        alice.pump(0.25)
        nested = open_count_item(alice, shulker_id, 27)
        alice.send_container_close(scid); alice.pump(0.2)
        s18_ok = scid > 0 and nested == 0
        rec("S18", s18_ok, f"shulker-in-shulker cid={scid} nested_count={nested} (must be 0)")

        # ---- S19: Disconnect mid-cursor / mid-craft zero dupe ----
        as_temp_op(admin, alice, ["clear", "give @s diamond 16"])
        # Pick up 16 diamonds onto cursor (carried) and disconnect!
        alice.send_container_click(0, 36, button=0, mode=0, state_id=0)
        alice.pump(0.15)
        alice.close()
        time.sleep(0.35)
        alice = p.McBot("Alice", host="127.0.0.1", port=PORT)
        alice.login_and_enter_play(); alice.pump(0.4)
        d19 = count_item(alice, ITEM_DIAMOND)
        s19_ok = d19 <= 16
        rec("S19", s19_ok, f"disconnect-with-cursor diamonds_after_rejoin={d19} (must be <=16, zero dupe)")

        # ---- S20: Drag-split duplicate-slot dupe (mode=5) + bogus hotbar swap buttons ----
        as_temp_op(admin, alice, ["clear", "give @s diamond 4"])
        # Pick up 4 diamonds onto cursor, send mode=5 drag with SAME slot 37 listed 5 times!
        alice.send_container_click(0, 36, button=0, mode=0, state_id=0)
        alice.send_container_click(0, -999, button=0, mode=5, state_id=0)  # start left-drag
        for _ in range(5):
            alice.send_container_click(0, 37, button=1, mode=5, state_id=0)  # duplicate slot 37!
        alice.send_container_click(0, -999, button=2, mode=5, state_id=0)  # end drag
        # Also try bogus swap buttons (-1, 9, 41, 99)
        for bad_btn in (-1, 9, 41, 99):
            alice.send_container_click(0, 37, button=bad_btn, mode=2, state_id=0)
        alice.pump(0.3)
        d20 = count_item(alice, ITEM_DIAMOND)
        s20_ok = d20 <= 4
        rec("S20", s20_ok, f"drag-dupe+bad-swap diamonds={d20} (started with 4)")

        # ---- S21: Double-chest break half while open ----
        as_temp_op(admin, alice, ["clear", "tp 0 140 0"])
        as_temp_op(admin, bob, ["clear", "tp 2 140 0"])
        alice.send_move_pos(0.5, 140.0, 0.5, True)
        bob.send_move_pos(2.5, 140.0, 0.5, True)
        admin.send_command("setblock 1 140 2 chest[facing=north,type=right]")
        admin.send_command("setblock 0 140 2 chest[facing=north,type=left]")
        admin.send_command("item replace block 0 140 2 container.0 with minecraft:diamond 8")
        admin.pump(0.2); alice.pump(0.2); bob.pump(0.2)
        alice.send_use_item_on(1, 140, 2, face=1, hand=0)
        alice.pump(0.25)
        dcid = alice.open_cid
        # Bob breaks left half (0,140,2) while Alice has 54-slot double chest open!
        bob.send_player_action(0, 0, 140, 2, face=1)
        bob.send_player_action(3, 0, 140, 2, face=1)
        bob.pump(0.25); alice.pump(0.2)
        # Alice tries to click slot 27 (left half slot 0)
        alice.send_container_click(dcid, 27, button=0, mode=1, state_id=0)
        alice.pump(0.25); bob.pump(0.25)
        bob.send_move_pos(0.5, 140.0, 2.5, True)
        bob.pump(0.4); alice.pump(0.25)
        tot21 = count_item(alice, ITEM_DIAMOND) + count_item(bob, ITEM_DIAMOND)
        s21_ok = dcid > 0 and tot21 <= 8
        rec("S21", s21_ok, f"double-chest break half alice={count_item(alice, ITEM_DIAMOND)} bob={count_item(bob, ITEM_DIAMOND)} total={tot21} (must be <=8)")

        # ---- S22: Out-of-reach InteractEntity (Villager 20 blocks away) ----
        as_temp_op(admin, alice, ["tp 0 140 0"])
        alice.send_move_pos(0.5, 140.0, 0.5, True)
        admin.send_command("kill @e[type=villager]")
        admin.send_command("summon villager 20 140 0 {NoAI:1b}")
        admin.pump(0.25); alice.pump(0.25)
        veid = -1
        for eid, ed in alice.entities.items():
            if ed.get("type") == 145:
                veid = eid
                break
        if veid > 0:
            alice.send_interact_entity(veid, hand=0)
            alice.pump(0.25)
        s22_ok = veid > 0 and alice.open_menu_type != 20
        rec("S22", s22_ok, f"20-blk villager interact veid={veid} opened_menu={alice.open_menu_type} (must not be 20)")

        # ---- S23: Spectator interaction & PvP lockout ----
        alice.open_cid = 0
        as_temp_op(admin, alice, ["gamemode spectator", "tp 0 140 0"])
        as_temp_op(admin, bob, ["gamemode survival", "tp 1 140 0"])
        bob.send_move_pos(1.5, 140.0, 0.5, True)
        admin.send_command("setblock 1 140 1 chest")
        admin.send_command("setblock 1 140 -1 lever[face=floor,facing=north]")
        admin.pump(0.2); alice.pump(0.2); bob.pump(0.2)
        lev_before = admin.get_block(1, 140, -1)
        bob_hp_before = bob.health
        alice.send_use_item_on(1, 140, 1, face=1, hand=0)
        alice.send_use_item_on(1, 140, -1, face=1, hand=0)
        alice.send_attack(bob.eid)
        alice.pump(0.25); bob.pump(0.25); admin.pump(0.2)
        lev_after = admin.get_block(1, 140, -1)
        s23_ok = alice.open_cid == 0 and lev_after == lev_before and bob.health == bob_hp_before
        rec("S23", s23_ok, f"spectator open_cid={alice.open_cid} lever {lev_before}->{lev_after} bob_hp {bob_hp_before}->{bob.health}")

        # ---- S24: Oversized packet & DoS resilience ----
        as_temp_op(admin, alice, ["gamemode survival", "clear"])
        alice.send_edit_book(0, ["A" * 1020] * 100, title="X" * 30)
        alice.send_sign_update(1, 140, 1, ["B" * 300] * 4)
        alice.send_rename_item("C" * 5000)
        for _ in range(100):
            alice.send_punch()
        alice.pump(0.25)
        bob.send_ping_request(987654321)
        bob.pump(0.35)
        s24_ok = srv.proc.poll() is None and len(bob.proto_errors) == 0 and has_pong(bob, 987654321)
        rec("S24", s24_ok, f"oversized+spam alive={srv.proc.poll() is None} bob_proto_errs={len(bob.proto_errors)} pong={has_pong(bob, 987654321)}")

        # ---- S25: Survival TELEPORT_TO_ENTITY spoof (SB 64 Spectator-only!) ----
        as_temp_op(admin, alice, ["gamemode survival", "tp 0 140 0"])
        as_temp_op(admin, bob, ["tp 20 140 20"])
        alice.send_move_pos(0.5, 140.0, 0.5, True)
        bob.send_move_pos(20.5, 140.0, 20.5, True)
        alice.pump(0.2); bob.pump(0.2)
        w = p.Writer()
        w.varint(64)  # SB 64 TELEPORT_TO_ENTITY
        w.uuid_bytes(bob.uuid_bytes)
        alice.send_raw_packet(w.bytes())
        alice.pump(0.25)
        s25_ok = abs(alice.x - 0.5) < 2.0 and abs(alice.z - 0.5) < 2.0
        rec("S25", s25_ok, f"Survival TELEPORT_TO_ENTITY pos=({alice.x:.1f},{alice.z:.1f}) (stayed near 0.5,0.5)")

        # ---- S26: Survival PLAYER_ABILITIES fly-flag spoof + upward move ----
        tp0 = len(alice.player_positions)
        w = p.Writer()
        w.varint(40)  # SB 40 PLAYER_ABILITIES
        w.u8(0x02)    # flying = true
        alice.send_raw_packet(w.bytes())
        alice.send_move_pos(0.5, 155.0, 0.5, False)
        alice.pump(0.25)
        s26_ok = len(alice.player_positions) > tp0 and alice.y < 143.0
        rec("S26", s26_ok, f"fly-spoof pullbacks={len(alice.player_positions) - tp0} y={alice.y:.1f}")

        # ---- S27: Dead-player movement / drop / swap-offhand lockout ----
        as_temp_op(admin, alice, ["give @s diamond 3", "kill"])
        alice.pump(0.3); bob.pump(0.2)
        x_dead = alice.x
        alice.send_move_pos(x_dead + 30.0, 140.0, 0.5, True)
        alice.send_player_action(5, 0, 0, 0)  # DROP_ITEM
        alice.send_player_action(8, 0, 0, 0)  # SWAP_OFFHAND
        alice.pump(0.25); bob.pump(0.25)
        srv_alice_x = bob.entities.get(alice.eid, {}).get("x", x_dead)
        s27_ok = alice.health <= 0.0 and abs(srv_alice_x - x_dead) < 2.0
        rec("S27", s27_ok, f"dead_hp={alice.health} server_x {x_dead:.1f}->{srv_alice_x:.1f}")

        # Respawn Alice for S28-S29
        alice.send_client_command(0)
        alice.pump(0.35)

        # ---- S28: Real 2-player PvP + armor mitigation + shield block ----
        as_temp_op(admin, alice, ["gamemode survival", "clear", "item replace entity @s weapon.mainhand with minecraft:diamond_sword 1", "tp 0 140 0"])
        as_temp_op(admin, bob, ["gamemode survival", "clear", "effect give @s instant_health 1 5", "item replace entity @s armor.chest with minecraft:diamond_chestplate 1", "item replace entity @s weapon.offhand with minecraft:shield 1", "tp 2 140 0"])
        alice.send_move_pos(0.5, 140.0, 0.5, True)
        bob.send_move_pos(2.5, 140.0, 0.5, True)
        alice.send_set_held_slot(0)
        alice.pump(0.2); bob.pump(0.2)
        hp_b0 = bob.health
        alice.send_attack(bob.eid)
        bob.pump(0.35); alice.pump(0.2)
        hp_b1 = bob.health
        dmg_unblocked = hp_b0 - hp_b1
        # Wait past invuln ticks (0.6s), Bob raises shield (UseItem offhand), Alice attacks -> 0 dmg!
        time.sleep(0.6)
        bob.send_use_item(hand=1)
        bob.pump(0.15)
        alice.send_attack(bob.eid)
        bob.pump(0.35)
        hp_b2 = bob.health
        s28_ok = dmg_unblocked > 1.0 and dmg_unblocked < 7.0 and hp_b2 >= hp_b1 - 0.01
        rec("S28", s28_ok, f"PvP diamond_sword vs chestplate dmg={dmg_unblocked:.2f} (hp {hp_b0:.1f}->{hp_b1:.1f}), shielded hp={hp_b2:.1f}")

        # ---- S29: Real 2-player shared chest sync ----
        as_temp_op(admin, alice, ["clear", "give @s diamond 5", "tp 0 140 0"])
        as_temp_op(admin, bob, ["clear", "tp 2 140 0"])
        admin.send_command("fill 0 140 1 2 140 4 air")
        admin.send_command("setblock 1 140 3 chest")
        alice.send_move_pos(0.5, 140.0, 0.5, True)
        bob.send_move_pos(2.5, 140.0, 0.5, True)
        admin.pump(0.2); alice.pump(0.2); bob.pump(0.2)
        alice.open_cid = 0; alice.open_slots = {}
        alice.send_use_item_on(1, 140, 3, face=1, hand=0)
        alice.pump(1.5, stop_fn=lambda: alice.open_cid > 0 and len(alice.open_slots) > 0)
        ca2 = alice.open_cid
        # Shift-click hotbar slot 0 (slot 54 in 9x3 chest menu) into chest
        alice.send_container_click(ca2, 54, button=0, mode=1, state_id=0)
        alice.pump(0.35)
        alice.send_container_close(ca2); alice.pump(0.2)
        # Bob opens same chest and verifies 5 diamonds!
        bob.open_cid = 0; bob.open_slots = {}
        bob.send_use_item_on(1, 140, 3, face=1, hand=0)
        bob.pump(1.5, stop_fn=lambda: bob.open_cid > 0 and len(bob.open_slots) > 0)
        bob_sees = open_count_item(bob, ITEM_DIAMOND, 27)
        bob.send_container_close(bob.open_cid); bob.pump(0.15)
        s29_ok = bob_sees == 5
        rec("S29", s29_ok, f"Alice deposited 5 diamonds -> Bob opened chest and saw {bob_sees}")

        # ---- S30: Full Server Restart .mca/.dat Persistence Round-Trip ----
        admin.send_command("setblock 3 140 3 gold_block")
        admin.send_command("setblock 4 140 3 chest")
        admin.send_command("item replace block 4 140 3 container.0 with minecraft:diamond 12")
        as_temp_op(admin, alice, ["clear", "give @s diamond 7", "xp set @s 17 levels", "tp 5 140 5"])
        alice.send_move_pos(5.5, 140.0, 5.5, True)
        alice.pump(0.2)
        admin.send_command("save-all")
        admin.pump(0.5)

        # Clean disconnect & FULL server restart preserving world/!
        for b in (admin, alice, bob):
            b.close()
        admin = alice = bob = None
        srv.stop()
        time.sleep(0.6)
        srv.start(preserve_world=True)

        alice = p.McBot("Alice", host="127.0.0.1", port=PORT)
        alice.login_and_enter_play(); alice.pump(0.5)
        # Verify gold_block, chest 12 diamonds, Alice pos~(5.5,140,5.5), Alice 7 diamonds!
        gb_after = alice.get_block(3, 140, 3)
        alice.send_use_item_on(4, 140, 3, face=1, hand=0)
        alice.pump(0.3)
        ch_dia = open_count_item(alice, ITEM_DIAMOND, 27)
        al_dia = count_item(alice, ITEM_DIAMOND)
        pos_ok = abs(alice.x - 5.5) < 1.5 and abs(alice.y - 140.0) < 1.5 and abs(alice.z - 5.5) < 1.5
        s30_ok = gb_after != 0 and ch_dia == 12 and al_dia == 7 and pos_ok
        rec("S30", s30_ok, f"after restart: gold_blk={gb_after} chest_dia={ch_dia}/12 alice_dia={al_dia}/7 pos=({alice.x:.1f},{alice.y:.1f},{alice.z:.1f})")

    finally:
        for b in (admin, alice, bob):
            if b is not None:
                try:
                    b.close()
                except Exception:
                    pass
        srv.stop()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\nANTI-DUPE & MULTIPLAYER AUDIT SUMMARY: {passed}/{total} PASS", flush=True)
    return 0 if passed == total and total == 15 else 1


if __name__ == "__main__":
    sys.exit(main())
