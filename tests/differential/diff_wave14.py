#!/usr/bin/env python3
"""Wave 14 Vanilla 26.4.1 vs Crimson Combat, Shields, Thorns, Projectiles & Enchantments Oracle."""
import sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W14 = Path("/home/kenn/projects/crimson-diff-work/wave14")
V_PORT = 26541
C_PORT = 26542


class CmbBot(dv.DiffBot):
    def __init__(self, name, host, port):
        super().__init__(name, host, port)
        self.mob_hp = {}          # eid -> hp
        self.mob_types = {}       # eid -> etype
        self.mob_removed = set()
        self.mob_flags = {}       # eid -> shared flags
        self.cooldowns = {}       # key -> ticks
        self.effects = {}         # eid -> amp
        self.entity_events = []   # (eid, ev)

    def cmd(self, text: str):
        super().cmd(text)
        self.pump(0.06)

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 1:  # ADD_ENTITY
                eid = b.read_varint()
                _u = b.read_bytes(16)
                et = b.read_varint()
                self.mob_types[eid] = et
                self.mob_removed.discard(eid)
            elif pid == 79:  # REMOVE_ENTITIES
                cnt = b.read_varint()
                for _ in range(cnt):
                    eid = b.read_varint()
                    self.mob_removed.add(eid)
                    self.mob_types.pop(eid, None)
            elif pid == 102:  # SET_ENTITY_DATA
                eid = b.read_varint()
                while True:
                    idx = b.read_u8()
                    if idx == 0xFF: break
                    ser = b.read_varint()
                    if ser == 0:
                        v = b.read_u8()
                        if idx == 0: self.mob_flags[eid] = v
                    elif ser == 3:
                        fv = b.read_f32()
                        if idx == 9: self.mob_hp[eid] = fv
                    else:
                        break
            elif pid == 23:  # COOLDOWN
                key = b.read_str()
                ticks = b.read_varint()
                self.cooldowns[key] = ticks
            elif pid == 35:  # ENTITY_EVENT
                eid = b.read_i32()
                ev = b.read_u8()
                self.entity_events.append((eid, ev))
            elif pid == 136:  # UPDATE_MOB_EFFECT
                eid = b.read_varint()
                eff = b.read_varint()
                amp = b.read_varint()
                if eid == self.eid:
                    self.effects[eff] = amp
        except Exception:
            pass


def pump_both(a, b, dur=0.4, stop_fn=None):
    end = time.time() + dur
    while time.time() < end:
        a.pump(0.02); b.pump(0.02)
        if stop_fn and stop_fn(): break


def send_held(bot, slot):
    w = proto.Writer(); w.varint(54); w.i16(slot); bot.send_raw_packet(w.bytes())


def send_use_item(bot, hand=0, seq=1, yaw=0.0, pitch=0.0):
    w = proto.Writer()
    w.varint(67); w.varint(hand); w.varint(seq); w.f32(yaw); w.f32(pitch)
    bot.send_raw_packet(w.bytes())


def send_release_use(bot):
    w = proto.Writer()
    w.varint(41); w.varint(6); w.pos(0, 0, 0); w.u8(0); w.varint(0)
    bot.send_raw_packet(w.bytes())


def send_attack(bot, target_eid):
    w = proto.Writer(); w.varint(1); w.varint(target_eid); bot.send_raw_packet(w.bytes())


def send_look(bot, yaw, pitch, on_ground=True):
    w = proto.Writer()
    w.varint(32); w.f32(yaw); w.f32(pitch); w.u8(1 if on_ground else 0)
    bot.send_raw_packet(w.bytes())


def run_suite(label, host, port):
    res = {}
    a = CmbBot("DiffA", host, port)
    b = CmbBot("DiffB", host, port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.2, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)
    b.login_and_enter_play(); b.send_player_loaded()
    pump_both(a, b, 1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)

    a.cmd("gamerule do_mob_spawning false")
    a.cmd("gamerule natural_health_regeneration false")
    a.cmd("gamerule pvp true")
    a.cmd("fill -10 138 -10 10 139 10 stone")
    a.cmd("fill -10 140 -10 10 148 10 air")
    a.cmd("gamemode survival DiffA")
    a.cmd("gamemode survival DiffB")
    a.cmd("tp DiffA 0.5 140.0 0.5 -90 0")
    a.cmd("tp DiffB 2.5 140.0 0.5 90 0")
    pump_both(a, b, 0.5)

    # W14_01: Shield blocks front sword attack (0 dmg), Axe disables shield with 100t cooldown!
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("effect give DiffB instant_health 1 4")
    a.cmd("give DiffA diamond_sword 1")
    a.cmd("give DiffB shield 1")
    pump_both(a, b, 0.35)
    send_held(a, 0); send_held(b, 0)
    send_look(b, 90.0, 0.0)   # facing west (-X) toward DiffA at x=0.5!
    send_use_item(b, hand=0, seq=1, yaw=90.0, pitch=0.0)
    pump_both(a, b, 0.4)      # >= 5 ticks shield warmup in Vanilla!
    hp0 = b.health
    send_attack(a, b.eid)
    pump_both(a, b, 0.4)
    blocked_sword = (b.health == hp0)

    # Now A switches to diamond_axe -> disables B's shield with 100t cooldown!
    a.cmd("clear DiffA"); a.cmd("give DiffA diamond_axe 1")
    pump_both(a, b, 0.3)
    send_held(a, 0)
    b.cooldowns.clear()
    send_attack(a, b.eid)
    pump_both(a, b, 0.45)
    axe_disabled = any(v >= 90 for v in b.cooldowns.values())
    send_release_use(b)
    res["W14_01_shield_block_and_axe_disable"] = (blocked_sword and axe_disabled)

    # W14_02: Shield facing AWAY does NOT block attack from behind!
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("effect give DiffB instant_health 1 4")
    a.cmd("give DiffA diamond_sword 1")
    a.cmd("give DiffB shield 1")
    pump_both(a, b, 0.3)
    send_held(a, 0); send_held(b, 0)
    a.cmd("tp DiffB 2.5 140.0 0.5 -90 0")  # facing east (+X), AWAY from DiffA!
    pump_both(a, b, 0.25)
    send_look(b, -90.0, 0.0)
    send_use_item(b, hand=0, seq=2, yaw=-90.0, pitch=0.0)
    pump_both(a, b, 0.4)
    hp_back = b.health
    send_attack(a, b.eid)
    pump_both(a, b, 0.45)
    backstab_hit = (b.health < hp_back)
    send_release_use(b)
    res["W14_02_shield_backstab_not_blocked"] = backstab_hit

    # W14_03: Snowball deals 0 HP damage to Players (NOT 4 HP!)
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("effect give DiffB instant_health 1 4")
    a.cmd("give DiffA snowball 4")
    a.cmd("tp DiffA 0.5 140.0 0.5 -90 0")
    a.cmd("tp DiffB 3.0 140.0 0.5 90 0")
    pump_both(a, b, 0.3)
    send_held(a, 0)
    send_look(a, -90.0, 0.0)
    hp_sb = b.health
    send_use_item(a, hand=0, seq=3, yaw=-90.0, pitch=0.0)
    pump_both(a, b, 0.6)
    res["W14_03_snowball_zero_player_damage"] = (b.health == hp_sb)

    # W14_04: Snowball deals 3 HP damage to Blazes!
    a.cmd("kill @e[type=!player]")
    a.cmd("summon blaze 2.5 140.0 0.5 {NoAI:1b}")
    pump_both(a, b, 0.35)
    blaze_eid = next((eid for eid, et in a.mob_types.items() if et == 14), 0)
    a.cmd("give DiffA snowball 4")
    pump_both(a, b, 0.2)
    send_held(a, 0)
    send_look(a, -90.0, 0.0)
    send_use_item(a, hand=0, seq=4, yaw=-90.0, pitch=0.0)
    pump_both(a, b, 0.7)
    blaze_hurt = (blaze_eid > 0 and a.mob_hp.get(blaze_eid, 20.0) < 20.0)
    a.cmd("kill @e[type=!player]")
    res["W14_04_snowball_hurts_blaze"] = blaze_hurt

    # W14_05: Bow full-draw arrow damages peer when pvp=true AND is blocked when pvp=false!
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("effect give DiffB instant_health 1 4")
    a.cmd("give DiffA bow 1"); a.cmd("give DiffA arrow 16")
    a.cmd("tp DiffA 0.5 140.0 0.5 -90 0")
    a.cmd("tp DiffB 4.0 140.0 0.5 90 0")
    pump_both(a, b, 0.3)
    send_held(a, 0); send_look(a, -90.0, 0.0)
    hp_arr0 = b.health
    send_use_item(a, hand=0, seq=5, yaw=-90.0, pitch=0.0)
    pump_both(a, b, 1.1)  # full 20-tick draw
    send_release_use(a)
    pump_both(a, b, 0.7, stop_fn=lambda: b.health < hp_arr0)
    arr_hit_pvp_on = (b.health < hp_arr0)

    a.cmd("gamerule pvp false")
    a.cmd("effect give DiffB instant_health 1 4")
    pump_both(a, b, 0.3)
    hp_arr1 = b.health
    send_use_item(a, hand=0, seq=6, yaw=-90.0, pitch=0.0)
    pump_both(a, b, 1.1)
    send_release_use(a)
    pump_both(a, b, 0.7)
    arr_blocked_pvp_off = (b.health == hp_arr1)
    a.cmd("gamerule pvp true")
    res["W14_05_bow_pvp_and_gamerule"] = (arr_hit_pvp_on and arr_blocked_pvp_off)

    # W14_06: Spectral arrow applies Glowing (effect 23) to hit player!
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("effect clear DiffB")
    a.cmd("effect give DiffB instant_health 1 4")
    a.cmd("give DiffA bow 1"); a.cmd("give DiffA spectral_arrow 4")
    pump_both(a, b, 0.3)
    send_held(a, 0); send_look(a, -90.0, 0.0)
    b.effects.clear()
    send_use_item(a, hand=0, seq=7, yaw=-90.0, pitch=0.0)
    pump_both(a, b, 1.1)
    send_release_use(a)
    pump_both(a, b, 0.8, stop_fn=lambda: 23 in b.effects)
    res["W14_06_spectral_arrow_glowing"] = (23 in b.effects)

    # W14_07: Ender pearl teleports thrower & deals 5 HP fall damage!
    a.cmd("clear DiffA")
    a.cmd("effect give DiffA instant_health 1 4")
    a.cmd("give DiffA ender_pearl 1")
    a.cmd("tp DiffA 0.5 140.0 0.5 -90 45")
    pump_both(a, b, 0.35)
    send_held(a, 0); send_look(a, -90.0, 45.0)
    hp_ep0 = a.health
    x_ep0 = a.x
    send_use_item(a, hand=0, seq=8, yaw=-90.0, pitch=45.0)
    pump_both(a, b, 1.2, stop_fn=lambda: a.health < hp_ep0)
    res["W14_07_ender_pearl_tp_and_damage"] = (a.health < hp_ep0 and abs(a.x - x_ep0) > 1.0)

    # W14_08: Totem of Undying saves player from lethal PvP hit!
    a.cmd("clear DiffA"); a.cmd("clear DiffB")
    a.cmd("effect clear DiffB")
    a.cmd("effect give DiffB instant_health 1 4")
    a.cmd("give DiffA netherite_sword 1")
    a.cmd("item replace entity DiffB weapon.offhand with totem_of_undying 1")
    a.cmd("tp DiffA 0.5 140.0 0.5 -90 0")
    a.cmd("tp DiffB 2.0 140.0 0.5 90 0")
    pump_both(a, b, 0.35)
    send_held(a, 0)
    b.entity_events.clear()
    # Hit B repeatedly until totem triggers (entity_event 35)
    for _ in range(6):
        send_attack(a, b.eid)
        pump_both(a, b, 0.7)
        if any(ev == 35 for _, ev in b.entity_events):
            break
    totem_fired = any(ev == 35 for _, ev in b.entity_events) and b.health > 0.0
    res["W14_08_totem_saves_lethal_hit"] = totem_fired

    a.close(); b.close()
    return res


def main():
    WORK_W14.mkdir(parents=True, exist_ok=True)
    print("=== Starting Official Vanilla 26.4.1 & Crimson for Wave 14 Combat & Projectiles Oracle ===")
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W14 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W14 / "crimson", C_PORT)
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
    print("\n=== WAVE 14 COMBAT & PROJECTILES RESULTS (VANILLA 26.4.1 vs CRIMSON) ===")
    for k in sorted(v_res.keys()):
        vv, cv = v_res[k], c_res.get(k)
        ok = (vv == cv and cv is True)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:36s} vanilla={vv!r:8s} crimson={cv!r:8s}")
    print(f"\nWAVE 14 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
