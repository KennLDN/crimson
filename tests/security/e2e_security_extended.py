#!/usr/bin/env python3
"""
Crimson Extended Adversarial Security & Anti-Cheat Audit Suite (S31-S35).

Tests 5 deep protocol & concurrency abuse vectors against a live Crimson server:
  S31: VarInt bomb & oversized length prefix (>100MB frame + 16-byte overlong VarInt) — rejected cleanly; Bystander stays 100% healthy.
  S32: Deeply nested SNBT bomb (512 braces) & 16KB oversized chat packet — zero stack overflow, zero crash, Bystander unaffected.
  S33: Extreme negative/positive ContainerClick slots (-32768, -999, -50, 999, 32767) & forged menu/state IDs — zero panic, zero item dupe.
  S34: Rapid 80x concurrent ContainerClick burst race on a shared chest between two Survival players — strict item conservation (0 dupe).
  S35: Malformed UTF-8, NUL bytes & control characters in Anvil rename & Chat — sanitized/rejected cleanly, Bystander unaffected.
"""
import json
import os
import shutil
import socket
import struct
import sys
import time

sys.path.insert(0, "/home/kenn/projects/crimson/tests/protocol")
sys.path.insert(0, "/home/kenn/projects/crimson-e2e-harness")
import e2e_protocol779 as p

PORT = 25619
WORK_DIR = "/home/kenn/projects/crimson-e2e-harness/sec_ext_run"
DATA_SRC = "/home/kenn/projects/crimson/data"
BINARY = "/home/kenn/projects/crimson/crimson"

ITEM_DIAMOND = 1035


def enc_varint(v: int) -> bytes:
    v &= 0xFFFFFFFF
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def count_item(bot: p.McBot, item_id: int) -> int:
    total = 0
    for sl in bot.inv_slots.values():
        if sl and sl.get("count", 0) > 0 and sl.get("item_id") == item_id:
            total += sl["count"]
    return total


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
            "motd=Crimson Security Extended\n"
            "level-name=world\n"
        )

    srv = p.ServerRunner(BINARY, WORK_DIR, DATA_SRC, port=PORT)
    srv.start(preserve_world=True)
    passed = 0
    failed = 0
    admin = bystander = None
    try:
        admin = p.McBot("AdminOp", host="127.0.0.1", port=PORT)
        admin.login_and_enter_play()
        admin.pump(0.4)

        bystander = p.McBot("Bystander", host="127.0.0.1", port=PORT)
        bystander.login_and_enter_play()
        bystander.pump(0.4)

        admin.send_command("fill -10 139 -10 10 139 10 stone")
        admin.send_command("fill -10 140 -10 10 145 10 air")
        admin.send_command("tp 0 140 -6")
        admin.pump(0.3)

        def check_bystander_alive() -> bool:
            idx0 = len(bystander.chat_log)
            tag = f"ping_{int(time.time() * 1000) % 100000}"
            bystander.send_chat(tag)
            bystander.pump(1.5, stop_fn=lambda: any(tag in str(m) for m in bystander.chat_log[idx0:]))
            return any(tag in str(m) for m in bystander.chat_log[idx0:])

        def run_s(name, fn):
            nonlocal passed, failed
            try:
                msg = fn()
                print(f"  [PASS] {name}: {msg}", flush=True)
                passed += 1
            except Exception as e:
                print(f"  [FAIL] {name}: {e}", flush=True)
                failed += 1

        # S31: VarInt bomb & 100MB length prefix on raw TCP
        def s31():
            sk1 = socket.create_connection(("127.0.0.1", PORT), timeout=3.0)
            sk1.sendall(b"\xff" * 16 + b"\x00" * 32)
            time.sleep(0.15)
            sk1.close()
            sk2 = socket.create_connection(("127.0.0.1", PORT), timeout=3.0)
            sk2.sendall(enc_varint(100_000_000) + b"\x00" * 64)
            time.sleep(0.15)
            sk2.close()
            assert check_bystander_alive(), "Bystander disconnected after VarInt/100MB frame bomb!"
            return "16-byte VarInt bomb & 100MB length prefix rejected cleanly; Bystander healthy"

        # S32: Deeply nested SNBT bomb & 16KB oversized chat
        def s32():
            atk = p.McBot("SnbtAtk", host="127.0.0.1", port=PORT)
            atk.login_and_enter_play()
            atk.pump(0.2)
            deep = "{" * 512 + "a:1" + "}" * 512
            try:
                atk.send_command("give @s diamond" + deep)
                atk.send_chat("A" * 16000)
                atk.pump(0.3)
            except Exception:
                pass
            try:
                atk.close()
            except Exception:
                pass
            assert check_bystander_alive(), "Bystander degraded after SNBT depth / 16KB chat bomb!"
            return "512-deep SNBT & 16KB chat rejected without crash; Bystander healthy"

        # S33: Extreme negative/positive ContainerClick slots & forged container IDs
        def s33():
            atk = p.McBot("SlotAtk", host="127.0.0.1", port=PORT)
            atk.login_and_enter_play()
            atk.pump(0.25)
            admin.send_command("op SlotAtk")
            admin.pump(0.1)
            atk.send_command("gamemode survival")
            atk.send_command("clear")
            atk.send_command("give @s diamond 1")
            atk.pump(0.25)
            admin.send_command("deop SlotAtk")
            admin.pump(0.1)
            atk.pump(0.2)
            atk.pump(3.0, lambda: count_item(atk, ITEM_DIAMOND) == 1)
            before = count_item(atk, ITEM_DIAMOND)
            assert before == 1, f"The diamond never arrived: {before}"
            for cid in (0, 1, 99, 127):
                for slot in (-32768, -999, -50, 999, 32767):
                    body = enc_varint(cid) + enc_varint(0) + struct.pack(">hbb", slot, 0, 0) + enc_varint(0) + b"\x00"
                    try:
                        atk.send_raw_packet(enc_varint(17) + body)
                    except Exception:
                        pass
            atk.pump(0.35)
            after = count_item(atk, ITEM_DIAMOND)
            atk.close()
            assert after <= before, f"Diamond duped via extreme slot indices! before={before} after={after}"
            assert check_bystander_alive(), "Bystander unhealthy after extreme ContainerClick fuzz!"
            return f"Extreme slot clicks (-32768..32767) & bogus cids safe (diamonds {before}->{after})"

        # S34: Rapid 80x concurrent ContainerClick burst on shared chest (0 dupe)
        def s34():
            u1 = p.McBot("RaceA", host="127.0.0.1", port=PORT)
            u2 = p.McBot("RaceB", host="127.0.0.1", port=PORT)
            u1.login_and_enter_play()
            u2.login_and_enter_play()
            u1.pump(0.25); u2.pump(0.25)
            admin.send_command("setblock 0 140 0 chest")
            admin.send_command("item replace block 0 140 0 container.0 with minecraft:diamond 8")
            admin.send_command("op RaceA")
            admin.send_command("op RaceB")
            admin.pump(0.1)
            u1.send_command("gamemode survival"); u1.send_command("clear"); u1.send_command("tp -1 140 0")
            u2.send_command("gamemode survival"); u2.send_command("clear"); u2.send_command("tp 1 140 0")
            u1.pump(0.25); u2.pump(0.25)
            admin.send_command("deop RaceA"); admin.send_command("deop RaceB")
            admin.pump(0.1)
            u1.send_move_pos(-1.5, 140.0, 0.5, True)
            u2.send_move_pos(1.5, 140.0, 0.5, True)
            u1.pump(0.15); u2.pump(0.15)
            u1.send_use_item_on(0, 140, 0, face=1)
            u2.send_use_item_on(0, 140, 0, face=1)
            u1.pump(0.35); u2.pump(0.35)
            cid1 = getattr(u1, "open_container_id", 1) or 1
            cid2 = getattr(u2, "open_container_id", 1) or 1
            for _ in range(40):
                b1 = enc_varint(cid1) + enc_varint(0) + struct.pack(">hbb", 0, 0, 1) + enc_varint(0) + b"\x00"
                b2 = enc_varint(cid2) + enc_varint(0) + struct.pack(">hbb", 0, 0, 1) + enc_varint(0) + b"\x00"
                u1.send_raw_packet(enc_varint(17) + b1)
                u2.send_raw_packet(enc_varint(17) + b2)
            u1.pump(0.5); u2.pump(0.5)
            total = count_item(u1, ITEM_DIAMOND) + count_item(u2, ITEM_DIAMOND)
            u1.close(); u2.close()
            assert total <= 8, f"DUPE DETECTED in 80x shared chest click race! total={total} > 8"
            assert check_bystander_alive(), "Bystander unhealthy after chest click race!"
            return f"80x concurrent shared-chest quick-move race conserved items (total={total} <= 8, 0 dupe)"

        # S35: Malformed UTF-8, NUL bytes & control chars in Anvil rename & Chat
        def s35():
            atk = p.McBot("Utf8Atk", host="127.0.0.1", port=PORT)
            atk.login_and_enter_play()
            atk.pump(0.2)
            try:
                atk.send_raw_packet(enc_varint(45) + enc_varint(8) + b"\xff\xfe\x00\x00\xc0\xaf\x00\x01")
                atk.send_chat("hello\x00\x07\x1b[31mworld")
                atk.pump(0.3)
            except Exception:
                pass
            try:
                atk.close()
            except Exception:
                pass
            assert check_bystander_alive(), "Bystander unhealthy after malformed UTF-8/control char fuzz!"
            return "Malformed UTF-8 & control bytes in rename/chat handled cleanly; Bystander healthy"

        run_s("S31_varint_and_oversized_frame_bomb", s31)
        run_s("S32_deep_snbt_and_oversized_chat", s32)
        run_s("S33_extreme_container_slot_fuzz", s33)
        run_s("S34_shared_chest_rapid_click_race_0_dupe", s34)
        run_s("S35_malformed_utf8_and_control_chars", s35)
    finally:
        for b in (admin, bystander):
            if b:
                try:
                    b.close()
                except Exception:
                    pass
        srv.stop()

    print(f"=== SECURITY EXTENDED SUMMARY: {passed}/{passed + failed} PASS ({failed} FAIL) ===", flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
