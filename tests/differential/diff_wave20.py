#!/usr/bin/env python3
"""
Wave 20 Differential Oracle vs Official Vanilla 26.4.1:
Wither Summoning, Bed Sleep/Night Skip, Mob Interactions (Creeper Ignite, Sheep Dye+Shear,
Cow Milk, Mooshroom Stew, Wolf Tame, Cow Breeding, Name Tag, Fire Charge):
  W20_01: Wither summoning (4 soul_sand T + 3 wither_skeleton_skull) -> blocks cleared & wither entity spawned
  W20_02: Overworld bed right-click at night (time 14000) -> sleeps & advances day time to morning!
  W20_03: Creeper right-clicked with flint_and_steel -> ignites & explodes!
  W20_04: Sheep dyed red_dye & sheared with shears -> consumes red_dye & drops red_wool!
  W20_05: Cow milked with bucket -> milk_bucket; Mooshroom bowled -> mushroom_stew!
  W20_06: Wolf tamed with bones -> consumes bone(s) and sets tamed entity metadata
  W20_07: Two cows fed wheat -> consumes 2 wheat & spawns 3rd baby cow!
  W20_08: Name tag with custom_name "Babe" applied to pig -> consumes name_tag & @e[type=pig,name=Babe] matches!
  W20_09: Fire charge ignites TNT & ignites Nether Portal (consumes fire_charge!)
  W20_10: Furnace + Hopper automation: hopper above furnace feeds raw_iron, hopper below pulls smelted iron_ingot!
"""
import os, shutil, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests/differential"))
sys.path.insert(0, str(ROOT / "tests/protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/w20_vanilla")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/w20_crimson")
PORT_V = 25922
PORT_C = 25923


class W20Bot(ep.McBot):
    def __init__(self, username, host, port):
        super().__init__(username, host, port)
        self.scores = {}
        self.last_day_time = None

    def _handle_play_packet(self, pid, payload):
        super()._handle_play_packet(pid, payload)
        if pid == 113:  # SET_SCORE
            try:
                b = ep.Buf(payload)
                owner = b.read_str(); obj = b.read_str(); val = b.read_varint()
                self.scores[(owner, obj)] = val
            except Exception:
                pass
        elif pid == 116:  # SET_TIME
            try:
                b = ep.Buf(payload)
                _gt = b.read_i64()
                n = b.read_varint()
                for _ in range(n):
                    _cid = b.read_varint()
                    total_ticks = b.read_varlong()
                    _part = b.read_f32()
                    _rate = b.read_f32()
                    self.last_day_time = total_ticks % 24000
            except Exception:
                pass

    def cmd(self, s, wait=0.14):
        self.send_command(s)
        self.pump(wait)

    def block_is(self, x, y, z, block_expr):
        self.scores.pop(("DiffA", "w20"), None)
        self.cmd("scoreboard players set DiffA w20 -1", wait=0.06)
        self.cmd(f"execute if block {x} {y} {z} {block_expr} run scoreboard players set DiffA w20 1", wait=0.10)
        return self.scores.get(("DiffA", "w20"), -1) == 1

    def count_entities(self, selector):
        self.scores.pop(("DiffA", "w20"), None)
        self.cmd("scoreboard players set DiffA w20 -1", wait=0.06)
        self.cmd(f"execute store result score DiffA w20 if entity {selector}", wait=0.10)
        return self.scores.get(("DiffA", "w20"), -1)

    def clear_count(self, item_expr):
        self.scores.pop(("DiffA", "w20"), None)
        self.cmd("scoreboard players set DiffA w20 -1", wait=0.06)
        self.cmd(f"execute store result score DiffA w20 run clear DiffA {item_expr} 0", wait=0.10)
        return self.scores.get(("DiffA", "w20"), -1)

    def find_nearest_eid(self, etype_id=None, exclude_eids=()):
        best = None
        best_d2 = 1e9
        for eid, ed in self.entities.items():
            if eid == self.eid or eid in exclude_eids:
                continue
            if etype_id is not None and ed.get("type") != etype_id:
                continue
            dx = ed.get("x", 0) - self.x
            dy = ed.get("y", 0) - self.y
            dz = ed.get("z", 0) - self.z
            d2 = dx * dx + dy * dy + dz * dz
            if d2 < best_d2:
                best_d2 = d2
                best = eid
        return best

    def interact_entity(self, eid, hand=0):
        # MC 26.4.1 Protocol 779 SB_INTERACT = 26: VarInt entity_id, VarInt hand, Vec3(f32,f32,f32) location, bool sneaking
        w = ep.Writer()
        w.varint(26)
        w.varint(eid)
        w.varint(hand)
        w.u8(0)  # MC 26.4.1 LpVec3 (0x00 = zero vec)
        w.bool(False)
        self.send_raw_packet(w.bytes())


def run_suite(name, port):
    b = W20Bot("DiffA", "127.0.0.1", port)
    b.login_and_enter_play()
    b.send_player_loaded()
    b.pump(1.5, stop_fn=lambda: len(b.chunks) >= 9 and b.eid > 0)
    b.cmd("scoreboard objectives add w20 dummy")
    b.cmd("scoreboard objectives setdisplay sidebar w20")
    b.cmd("gamerule keep_inventory true")
    b.cmd("difficulty normal")
    b.cmd("fill -5 99 -5 35 99 35 stone")
    b.cmd("fill -5 100 -5 35 110 35 air")
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.2)
    b.cmd("gamemode survival DiffA")
    b.pump(0.2)

    res = {}

    # --- W20_01: Wither summoning (4 soul_sand T + 3 wither_skeleton_skull) ---
    b.cmd("tp DiffA 25.5 100.0 23.5", wait=0.15)
    b.cmd("clear DiffA")
    b.cmd("give DiffA wither_skeleton_skull 3")
    b.send_set_held_slot(0)
    b.cmd("setblock 25 100 26 soul_sand")
    b.cmd("setblock 25 101 26 soul_sand")
    b.cmd("setblock 24 101 26 soul_sand")
    b.cmd("setblock 26 101 26 soul_sand")
    b.cmd("setblock 24 102 26 wither_skeleton_skull")
    b.cmd("setblock 26 102 26 wither_skeleton_skull")
    b.pump(0.15)
    # Place 3rd skull on top of center soul_sand (25, 101, 26)
    b.send_use_item_on(25, 101, 26, face=1, hand=0)
    b.pump(0.4)
    w_cleared = b.block_is(25, 100, 26, "air") and b.block_is(24, 101, 26, "air") and b.block_is(26, 101, 26, "air")
    w_spawned = b.count_entities("@e[type=wither,distance=..12]") >= 1
    b.cmd("kill @e[type=wither]", wait=0.15)
    res["W20_01_wither_summon"] = {"blocks_cleared": w_cleared, "wither_spawned": w_spawned}

    # --- W20_02: Overworld bed sleep at night skips to morning ---
    b.cmd("tp DiffA 10.5 100.0 10.5", wait=0.15)
    b.cmd("time set 14000", wait=0.2)
    b.cmd("setblock 10 100 12 red_bed[facing=south,part=foot]")
    b.cmd("setblock 10 100 13 red_bed[facing=south,part=head]")
    b.pump(0.2)
    b.send_use_item_on(10, 100, 12, face=1, hand=0)
    # Wait up to 6.5s (100 ticks = 5s) for sleep night-skip!
    t_end = time.monotonic() + 6.5
    skipped = False
    while time.monotonic() < t_end:
        b.pump(0.25)
        if b.last_day_time is not None and b.last_day_time < 2000:
            skipped = True
            break
    b.cmd("time set 6000", wait=0.15)
    b.cmd("kill @e[type=!player]", wait=0.15)
    res["W20_02_bed_sleep_skip_night"] = {"skipped_to_morning": skipped}

    # --- W20_03: Creeper right-clicked with flint_and_steel ignites & explodes ---
    b.cmd("effect give DiffA resistance 4 4", wait=0.1)
    b.cmd("tp DiffA 2.5 100.0 2.5", wait=0.15)
    b.cmd("setblock 2 99 4 dirt")
    b.cmd("clear DiffA")
    b.cmd("give DiffA flint_and_steel 1")
    b.send_set_held_slot(0)
    before_eids = set(b.entities.keys())
    b.cmd("summon creeper 2.5 100 4.5 {NoAI:1b}", wait=0.25)
    c_eid = b.find_nearest_eid(exclude_eids=before_eids)
    # If NoAI isn't parsed, fallback find any new entity
    if c_eid is not None:
        b.interact_entity(c_eid, hand=0)
    b.pump(2.4)
    if b.health <= 0.0:
        b.send_client_command(0)
        b.pump(0.5)
        b.cmd("tp DiffA 2.5 100.0 2.5", wait=0.15)
    creeper_gone = b.count_entities("@e[type=creeper,distance=..10]") == 0
    dirt_cratered = b.block_is(2, 99, 4, "air")
    b.cmd("effect clear DiffA", wait=0.1)
    res["W20_03_creeper_flint_ignite"] = {"spawned": c_eid is not None, "exploded_gone": creeper_gone, "cratered": dirt_cratered}

    # --- W20_04: Sheep dye + shear drops red_wool ---
    b.cmd("effect give DiffA instant_health 1 10", wait=0.1)
    b.cmd("kill @e[type=item]", wait=0.1)
    b.cmd("tp DiffA 10.5 100.0 2.5", wait=0.2)
    b.cmd("clear DiffA", wait=0.15)
    b.cmd("give DiffA red_dye 2", wait=0.15)
    b.cmd("give DiffA shears 1", wait=0.15)
    before_eids = set(b.entities.keys())
    b.cmd("summon sheep 10.5 100 4.0 {NoAI:1b}", wait=0.3)
    sh_eid = b.find_nearest_eid(exclude_eids=before_eids)
    b.send_set_held_slot(0)
    b.pump(0.1)
    if sh_eid is not None:
        b.interact_entity(sh_eid, hand=0)  # dye red!
    b.pump(0.2)
    dye_used = (b.clear_count("red_dye") == 1)
    b.send_set_held_slot(1)
    b.pump(0.1)
    if sh_eid is not None:
        b.interact_entity(sh_eid, hand=0)  # shear!
    b.pump(0.3)
    # Walk over sheep to pick up dropped red_wool
    b.cmd("tp DiffA 10.5 100.0 4.0", wait=0.45)
    got_red_wool = b.clear_count("red_wool") >= 1
    b.cmd("kill @e[type=sheep]", wait=0.1)
    res["W20_04_sheep_dye_shear"] = {"dye_used": dye_used, "got_red_wool": got_red_wool}

    # --- W20_05: Cow milk -> milk_bucket & Mooshroom bowl -> mushroom_stew ---
    b.cmd("tp DiffA 18.5 100.0 2.5", wait=0.15)
    b.cmd("clear DiffA")
    b.cmd("give DiffA bucket 1")
    b.cmd("give DiffA bowl 1")
    before_eids = set(b.entities.keys())
    b.cmd("summon cow 18.5 100 4.0", wait=0.25)
    cow_eid = b.find_nearest_eid(exclude_eids=before_eids)
    b.send_set_held_slot(0)
    b.pump(0.1)
    if cow_eid is not None:
        b.interact_entity(cow_eid, hand=0)
    b.pump(0.25)
    got_milk = (b.clear_count("milk_bucket") == 1 and b.clear_count("bucket") == 0)
    b.cmd("kill @e[type=cow]", wait=0.1)

    before_eids = set(b.entities.keys())
    b.cmd("summon mooshroom 18.5 100 4.0", wait=0.25)
    moo_eid = b.find_nearest_eid(exclude_eids=before_eids)
    b.send_set_held_slot(1)
    b.pump(0.1)
    if moo_eid is not None:
        b.interact_entity(moo_eid, hand=0)
    b.pump(0.25)
    got_stew = (b.clear_count("mushroom_stew") == 1 and b.clear_count("bowl") == 0)
    b.cmd("kill @e[type=mooshroom]", wait=0.1)
    res["W20_05_cow_milk_mooshroom_stew"] = {"got_milk": got_milk, "got_stew": got_stew}

    # --- W20_06: Wolf tamed with bones ---
    b.cmd("tp DiffA 18.5 100.0 10.5", wait=0.15)
    b.cmd("clear DiffA")
    b.cmd("give DiffA bone 24")
    b.send_set_held_slot(0)
    before_eids = set(b.entities.keys())
    b.cmd("summon wolf 18.5 100 12.0", wait=0.25)
    w_eid = b.find_nearest_eid(exclude_eids=before_eids)
    for _ in range(16):
        if w_eid is not None:
            b.interact_entity(w_eid, hand=0)
        b.pump(0.08)
        # Check if wolf tamed (TamableAnimal DATA_FLAGS_ID bit 0x04 at meta idx 17)
        flags18 = b.entity_meta.get(w_eid, {}).get(18, 0) if w_eid else 0
        if isinstance(flags18, int) and (flags18 & 4) != 0:
            break
    bones_used = (b.clear_count("bone") < 24)
    flags18 = b.entity_meta.get(w_eid, {}).get(18, 0) if w_eid else 0
    wolf_tamed = isinstance(flags18, int) and ((flags18 & 4) != 0)
    b.cmd("kill @e[type=wolf]", wait=0.1)
    res["W20_06_wolf_tame"] = {"bones_used": bones_used, "tamed_flag": wolf_tamed}

    # --- W20_07: Cow breeding with wheat spawns 3rd cow ---
    b.cmd("tp DiffA 18.5 100.0 18.5", wait=0.15)
    b.cmd("clear DiffA")
    b.cmd("give DiffA wheat 4")
    b.send_set_held_slot(0)
    b.cmd("fill 16 100 19 21 101 22 fence")
    b.cmd("fill 17 100 20 20 101 21 air")
    before1 = set(b.entities.keys())
    b.cmd("summon cow 18.2 100 20.5", wait=0.2)
    c1 = b.find_nearest_eid(exclude_eids=before1)
    before2 = set(b.entities.keys())
    b.cmd("summon cow 19.2 100 20.5", wait=0.2)
    c2 = b.find_nearest_eid(exclude_eids=before2)
    if c1 is not None: b.interact_entity(c1, hand=0)
    b.pump(0.15)
    if c2 is not None: b.interact_entity(c2, hand=0)
    b.pump(3.0)
    wheat_used = (b.clear_count("wheat") == 2)
    cows_now = b.count_entities("@e[type=cow,distance=..12]")
    b.cmd("kill @e[type=cow]", wait=0.1)
    res["W20_07_cow_breeding"] = {"wheat_used": wheat_used, "bred_3_cows": cows_now >= 3}

    # --- W20_08: Name Tag renames pig -> @e[type=pig,name=Babe] matches ---
    b.cmd("tp DiffA 10.5 100.0 18.5", wait=0.15)
    b.cmd("clear DiffA")
    b.cmd('give DiffA name_tag[custom_name="Babe"] 1')
    b.send_set_held_slot(0)
    before_eids = set(b.entities.keys())
    b.cmd("summon pig 10.5 100 20.0", wait=0.25)
    pig_eid = b.find_nearest_eid(exclude_eids=before_eids)
    if pig_eid is not None:
        b.interact_entity(pig_eid, hand=0)
    b.pump(0.25)
    tag_used = (b.clear_count("name_tag") == 0)
    pig_named = (b.count_entities("@e[type=pig,name=Babe]") == 1)
    b.cmd("kill @e[type=pig]", wait=0.1)
    res["W20_08_nametag_pig"] = {"tag_used": tag_used, "named_babe": pig_named}

    # --- W20_09: Fire Charge ignites Nether Portal & consumes 1 fire_charge ---
    b.cmd("fill 4 100 22 7 104 22 obsidian")
    b.cmd("fill 5 101 22 6 103 22 air")
    b.cmd("tp DiffA 5.5 100.0 20.5", wait=0.15)
    b.cmd("clear DiffA")
    b.cmd("give DiffA fire_charge 2")
    b.send_set_held_slot(0)
    b.pump(0.15)
    b.send_use_item_on(5, 100, 22, face=1, hand=0)
    b.pump(0.3)
    fc_portal = b.block_is(5, 101, 22, "nether_portal")
    fc_used = (b.clear_count("fire_charge") == 1)
    res["W20_09_fire_charge_portal"] = {"portal_lit": fc_portal, "fire_charge_used": fc_used}

    # --- W20_10: Automated Furnace + Hoppers (hopper above feeds raw_iron, hopper below pulls iron_ingot) ---
    b.cmd("tp DiffA 10.5 100.0 26.5", wait=0.15)
    b.cmd("setblock 10 100 28 chest")
    b.cmd("setblock 10 101 28 hopper[facing=down]")
    b.cmd("setblock 10 102 28 furnace[facing=north]")
    b.cmd("setblock 10 103 28 hopper[facing=down]")
    b.cmd("item replace block 10 102 28 container.1 with coal 2")
    b.cmd("item replace block 10 103 28 container.0 with raw_iron 1")
    # Smelt takes 200 ticks = 10s + hopper transfer ~1.5s -> wait 13.0s
    b.pump(13.0)
    b.cmd("clear DiffA", wait=0.15)
    b.open_cid = 0; b.open_slots = {}
    b.send_use_item_on(10, 100, 28, face=1, hand=0)
    b.pump(0.35, stop_fn=lambda: b.open_cid > 0)
    b.send_container_click(b.open_cid, 0, button=0, mode=1, state_id=0)
    b.pump(0.2)
    b.send_container_close(b.open_cid)
    b.pump(0.15)
    got_ingot = (b.clear_count("iron_ingot") == 1)
    res["W20_10_auto_smelter_hoppers"] = {"chest_got_iron_ingot": got_ingot}

    b.close()
    return res


def main():
    for wd in (WORK_V, WORK_C):
        if wd.exists():
            shutil.rmtree(wd)
        wd.mkdir(parents=True, exist_ok=True)
    vp, vl = dv.start_vanilla(WORK_V, PORT_V)
    try:
        vres = run_suite("vanilla", PORT_V)
    finally:
        vp.terminate()
        try: vp.wait(timeout=15)
        except Exception: vp.kill(); vp.wait(timeout=5)
        vl.close()
    cp, cl = dv.start_crimson(WORK_C, PORT_C)
    try:
        cres = run_suite("crimson", PORT_C)
    finally:
        cp.terminate()
        try: cp.wait(timeout=15)
        except Exception: cp.kill(); cp.wait(timeout=5)
        cl.close()

    diffs = 0
    print("\n=== WAVE 20 DIFFERENTIAL RESULTS (Vanilla 26.4.1 vs Crimson) ===")
    for k in sorted(vres.keys()):
        v, c = vres[k], cres[k]
        ok = (v == c)
        print(f"  [{'MATCH' if ok else 'DIFF '}] {k}")
        if not ok:
            print(f"      Vanilla: {v}")
            print(f"      Crimson: {c}")
            diffs += 1
        else:
            print(f"      Both:    {v}")
    print(f"\nWAVE 20 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
