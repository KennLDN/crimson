#!/usr/bin/env python3
"""Differential Matrix 13: 26 Fresh Untested Everyday Mechanics —
Crossbow/Trident/Snowball-vs-Blaze/FishingRod/Firework/WindCharge,
Copper Wax+Scrape, Chiseled Bookshelf, Jukebox, Lectern, Composter, Lightning Rod,
Note Block, Lightning Conversions, Mooshroom, Cow Milk, Cod Bucket, Name Tag,
Pig Saddle, Creeper Flint&Steel, Golem Building, and Scoreboard Ops vs Vanilla 26.4.1."""
import os, sys, time, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "differential"))
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
import diff_vanilla as dv
import e2e_protocol779 as ep

WORK_V = Path("/home/kenn/projects/crimson-diff-work/m13_v")
WORK_C = Path("/home/kenn/projects/crimson-diff-work/m13_c")
PORT_V = 26411
PORT_C = 26412


class M13Bot(dv.DiffBot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.m13_scores = {}
        self.m13_ents = {}

    def _handle_play_packet(self, pid, payload):
        try:
            if pid == 113:
                b = ep.Buf(payload)
                owner = b.read_str()
                obj = b.read_str()
                val = b.read_varint()
                self.m13_scores[(owner, obj)] = val
            elif pid == 1:
                b = ep.Buf(payload)
                eid = b.read_varint()
                _uuid = b.read_bytes(16)
                etype = b.read_varint()
                ex = b.read_f64(); ey = b.read_f64(); ez = b.read_f64()
                self.m13_ents[eid] = (etype, ex, ey, ez)
            elif pid == 75:
                b = ep.Buf(payload)
                cnt = b.read_varint()
                for _ in range(cnt):
                    self.m13_ents.pop(b.read_varint(), None)
        except Exception:
            pass
        super()._handle_play_packet(pid, payload)

    def cmd(self, text, wait=0.05):
        self.send_command(text)
        self.send_client_tick_end()
        if wait > 0:
            self.pump(wait)

    def run_score(self, full_exec_cmd, obj="m13", wait=0.12):
        self.m13_scores.pop((self.username, obj), None)
        self.cmd(f"scoreboard players set {self.username} {obj} -999999", wait=0.04)
        self.m13_scores.pop((self.username, obj), None)
        self.cmd(full_exec_cmd, wait=wait)
        return self.m13_scores.get((self.username, obj), -999999)

    def block_is(self, x, y, z, spec):
        return self.run_score(
            f"execute store success score {self.username} m13 if block {x} {y} {z} {spec}"
        ) == 1

    def clear_count(self, item_pred):
        v = self.run_score(
            f"execute store result score {self.username} m13 run clear {self.username} {item_pred} 0"
        )
        return max(0, v) if v != -999999 else 0

    def count_entities(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m13 if entity {sel}"
        )
        return max(0, v) if v != -999999 else 0

    def entity_health(self, sel):
        v = self.run_score(
            f"execute store result score {self.username} m13 run data get entity {sel} Health 100"
        )
        return v / 100.0 if v != -999999 else -1.0

    def find_ent(self, etype, x, y, z, r=8.0):
        best = None; best_d = r * r
        for eid, (et, ex, ey, ez) in list(self.m13_ents.items()):
            if etype is not None and et != etype:
                continue
            d = (ex - x) ** 2 + (ey - y) ** 2 + (ez - z) ** 2
            if d < best_d:
                best_d = d; best = eid
        return best

    def use_block(self, x, y, z, face=1, hand=0, cx=0.5, cy=0.5, cz=0.5):
        self.send_use_item_on(x, y, z, face=face, hand=hand, cx=cx, cy=cy, cz=cz)
        self.send_client_tick_end()


def run_matrix(port, label):
    res = {}
    a = M13Bot("DiffA", "127.0.0.1", port)
    a.login_and_enter_play(); a.send_player_loaded()
    a.pump(1.5, stop_fn=lambda: len(a.chunks) >= 9 and a.eid > 0)

    a.cmd("scoreboard objectives add m13 dummy", wait=0.06)
    a.cmd("scoreboard objectives setdisplay sidebar m13", wait=0.05)
    a.cmd("gamerule advance_time false", wait=0.03)
    a.cmd("gamerule spawn_mobs false", wait=0.03)
    a.cmd("gamerule advance_weather false", wait=0.03)
    a.cmd("gamerule natural_health_regeneration false", wait=0.03)
    a.cmd("weather clear", wait=0.03)
    a.cmd("time set 6000", wait=0.03)
    a.cmd("difficulty normal", wait=0.03)
    a.cmd("worldborder center 0 0", wait=0.03)
    a.cmd("worldborder set 59999968", wait=0.03)

    for x0 in (0, 32):
        for z0 in (0, 32):
            a.cmd(f"fill {x0} 99 {z0} {x0+31} 99 {z0+31} stone", wait=0.03)
            a.cmd(f"fill {x0} 100 {z0} {x0+31} 112 {z0+31} air", wait=0.03)
    a.cmd("kill @e[type=!player]", wait=0.06)

    # =====================================================================
    # SECTION 1: Ranged Weapons, Projectiles & Technical Tools (7 checks)
    # =====================================================================
    s1 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)

    # 1a. Crossbow: charge for 1.35s, release to load, right-click again to shoot Iron Golem!
    a.cmd("tp DiffA 5.5 100.0 5.5", wait=0.05)
    a.send_move_pos_rot(5.5, 100.0, 5.5, 0.0, 0.0, True); a.send_client_tick_end(); a.pump(0.08)
    a.cmd("item replace entity DiffA hotbar.0 with crossbow 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with arrow 4", wait=0.04)
    a.cmd("summon iron_golem 5.5 100.0 9.5 {NoAI:1b}", wait=0.08)
    gh0 = a.entity_health("@e[type=iron_golem,limit=1]")
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.send_use_item(0, yaw=0.0, pitch=0.0); a.send_client_tick_end()
    a.pump(1.4)
    a.send_player_action(6, 0, 0, 0, 0); a.send_client_tick_end(); a.pump(0.15)  # RELEASE_USE_ITEM
    a.send_use_item(0, yaw=0.0, pitch=0.0); a.send_client_tick_end()  # Fire loaded crossbow!
    a.pump(0.55)
    gh1 = a.entity_health("@e[type=iron_golem,limit=1]")
    print(f"  [{label}] crossbow: golem {gh0:.1f}->{gh1:.1f}, arrows_left={a.clear_count('arrow')}")
    s1["crossbow_load_and_shoot_damages_mob"] = (gh0 >= 99.0 and gh1 < gh0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1b. Trident throw damages Iron Golem!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with trident 1", wait=0.04)
    a.cmd("summon iron_golem 5.5 100.0 9.5 {NoAI:1b}", wait=0.08)
    th0 = a.entity_health("@e[type=iron_golem,limit=1]")
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.send_use_item(0, yaw=0.0, pitch=0.0); a.send_client_tick_end()
    a.pump(0.75)
    a.send_player_action(6, 0, 0, 0, 0); a.send_client_tick_end()
    a.pump(0.55)
    th1 = a.entity_health("@e[type=iron_golem,limit=1]")
    print(f"  [{label}] trident throw: golem {th0:.1f}->{th1:.1f}")
    s1["trident_throw_damages_mob"] = (th0 >= 99.0 and th1 < th0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1c. Snowball deals 3.0 HP damage to Blaze, 0.0 HP to Cow!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("summon blaze 12.5 100.0 9.5 {NoAI:1b}", wait=0.06)
    a.cmd("summon cow 16.5 100.0 9.5 {NoAI:1b}", wait=0.06)
    bh0 = a.entity_health("@e[type=blaze,limit=1]")
    ch0 = a.entity_health("@e[type=cow,limit=1]")
    a.cmd("summon snowball 12.5 101.0 8.5 {Motion:[0.0,0.0,0.8]}", wait=0.05)
    a.cmd("summon snowball 16.5 100.8 8.5 {Motion:[0.0,0.0,0.8]}", wait=0.05)
    a.pump(0.45)
    bh1 = a.entity_health("@e[type=blaze,limit=1]")
    ch1 = a.entity_health("@e[type=cow,limit=1]")
    print(f"  [{label}] snowball: blaze {bh0:.1f}->{bh1:.1f}, cow {ch0:.1f}->{ch1:.1f}")
    s1["snowball_hurts_blaze_not_cow"] = (bh1 <= bh0 - 2.9 and ch1 == ch0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1d. Fishing Rod casts fishing_bobber on 1st use and reels it in on 2nd use!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with fishing_rod 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.send_use_item(0, yaw=0.0, pitch=0.0); a.send_client_tick_end(); a.pump(0.25)
    bob_out = a.count_entities("@e[type=fishing_bobber]") >= 1
    a.send_use_item(0, yaw=0.0, pitch=0.0); a.send_client_tick_end(); a.pump(0.25)
    bob_in = a.count_entities("@e[type=fishing_bobber]") == 0
    s1["fishing_rod_cast_and_reel"] = (bob_out and bob_in)

    # 1e. Firework Rocket right-clicked on block launches firework_rocket entity & consumes item!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 20.5 100.0 5.5", wait=0.05)
    a.send_move_pos(20.5, 100.0, 5.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with firework_rocket 2", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(20, 99, 7, face=1); a.pump(0.2)
    fw_spawned = a.count_entities("@e[type=firework_rocket]") >= 1
    fw_consumed = (a.clear_count("firework_rocket") == 1)
    s1["firework_rocket_launch_and_consume"] = (fw_spawned and fw_consumed)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 1f. Wind Charge impact toggles adjacent oak_trapdoor & lever!
    a.cmd("setblock 26 100 8 oak_trapdoor[open=false]", wait=0.03)
    a.cmd("setblock 27 100 8 lever[face=floor,powered=false]", wait=0.03)
    a.cmd("summon wind_charge 26.5 102.0 8.5 {Motion:[0.0,-0.8,0.0]}", wait=0.05)
    a.pump(0.45)
    s1["wind_charge_toggles_trapdoor_and_lever"] = (
        a.block_is(26, 100, 8, "oak_trapdoor[open=true]")
        and a.block_is(27, 100, 8, "lever[powered=true]")
    )

    # 1g. Egg throw / summon has chance or spawns egg projectile & consumes item!
    # Even better: Splash Potion of Poison thrown via right-click poisons nearby Cow or Player?
    # Let's test Brush on Suspicious Sand? Or Observer -> Sticky Piston block spit!
    a.cmd("setblock 34 100 5 observer[facing=west]", wait=0.04)
    a.cmd("setblock 35 100 5 sticky_piston[facing=east]", wait=0.04)
    a.pump(0.35)
    a.cmd("setblock 36 100 5 gold_block", wait=0.04)
    a.cmd("setblock 33 100 5 stone", wait=0.04)
    a.pump(0.45)
    s1["observer_pulse_sticky_piston_spits_block"] = (
        a.block_is(36, 100, 5, "air") and a.block_is(37, 100, 5, "gold_block")
    )
    res["1_ranged_and_technical"] = s1

    # =====================================================================
    # SECTION 2: Interactive Blocks, Waxing, Storage & Redstone (8 checks)
    # =====================================================================
    s2 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)

    # 2a. Copper Waxing (honeycomb -> waxed_copper_block) + Axe Wax Scrape + Oxidation Scrape!
    a.cmd("tp DiffA 5.5 100.0 18.5", wait=0.05)
    a.send_move_pos(5.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("setblock 5 100 20 copper_block", wait=0.03)
    a.cmd("setblock 7 100 20 weathered_copper", wait=0.03)
    a.cmd("item replace entity DiffA hotbar.0 with honeycomb 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with iron_axe 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(5, 100, 20, face=1); a.pump(0.2)
    waxed = a.block_is(5, 100, 20, "waxed_copper_block") and a.clear_count("honeycomb") == 0
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(5, 100, 20, face=1); a.pump(0.2)
    unwaxed = a.block_is(5, 100, 20, "copper_block")
    a.use_block(7, 100, 20, face=1); a.pump(0.2)
    scraped = a.block_is(7, 100, 20, "exposed_copper")
    print(f"  [{label}] copper: waxed={waxed} unwaxed={unwaxed} scraped={scraped}")
    s2["copper_wax_unwax_and_scrape_oxidation"] = (waxed and unwaxed and scraped)

    # 2b. Chiseled Bookshelf: insert book -> occupied + retrieve empty hand -> book returned!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 12 100 20 chiseled_bookshelf[facing=north]", wait=0.04)
    a.cmd("tp DiffA 12.5 100.0 18.5", wait=0.05)
    a.send_move_pos(12.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with book 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(12, 100, 20, face=2, cx=0.8, cy=0.75, cz=0.0); a.pump(0.2)
    cb_in = a.block_is(12, 100, 20, "chiseled_bookshelf[slot_0_occupied=true]") and a.clear_count("book") == 0
    a.use_block(12, 100, 20, face=2, cx=0.8, cy=0.75, cz=0.0); a.pump(0.2)
    cb_out = a.block_is(12, 100, 20, "chiseled_bookshelf[slot_0_occupied=false]") and a.clear_count("book") == 1
    print(f"  [{label}] chiseled_bookshelf: in={cb_in} out={cb_out}")
    s2["chiseled_bookshelf_insert_and_retrieve"] = (cb_in and cb_out)

    # 2c. Jukebox: insert music_disc_cat -> has_record=true + comparator power; right-click -> ejects disc!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 18 100 20 jukebox", wait=0.04)
    a.cmd("setblock 19 100 20 comparator[facing=west]", wait=0.04)
    a.cmd("tp DiffA 18.5 100.0 18.5", wait=0.05)
    a.send_move_pos(18.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with music_disc_cat 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(18, 100, 20, face=1); a.pump(0.25)
    jb_in = a.block_is(18, 100, 20, "jukebox[has_record=true]") and a.block_is(19, 100, 20, "comparator[powered=true]")
    a.use_block(18, 100, 20, face=1); a.pump(0.25)
    a.cmd("tp @e[type=item] DiffA", wait=0.06); a.pump(0.6)
    jb_out = a.block_is(18, 100, 20, "jukebox[has_record=false]") and a.clear_count("music_disc_cat") == 1
    print(f"  [{label}] jukebox: in={jb_in} out={jb_out}")
    s2["jukebox_disc_insert_comparator_and_eject"] = (jb_in and jb_out)

    # 2d. Lectern: place written_book -> has_book=true + comparator powered!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 24 100 20 lectern[facing=north,has_book=false]", wait=0.04)
    a.cmd("setblock 25 100 20 comparator[facing=west]", wait=0.04)
    a.cmd("tp DiffA 24.5 100.0 18.5", wait=0.05)
    a.send_move_pos(24.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with written_book 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(24, 100, 20, face=1); a.pump(0.25)
    s2["lectern_place_book_powers_comparator"] = (
        a.block_is(24, 100, 20, "lectern[has_book=true]")
        and a.block_is(25, 100, 20, "comparator[powered=true]")
        and a.clear_count("written_book") == 0
    )

    # 2e. Composter full cycle: 7 pumpkin_pies (100% each) -> level=7 -> wait 1s -> level=8 -> harvest bone_meal -> level=0!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 30 100 20 composter[level=0]", wait=0.04)
    a.cmd("tp DiffA 30.5 100.0 18.5", wait=0.05)
    a.send_move_pos(30.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with pumpkin_pie 7", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    for _ in range(7):
        a.use_block(30, 100, 20, face=1); a.pump(0.08)
    a.pump(1.3)
    comp_ready = a.block_is(30, 100, 20, "composter[level=8]")
    a.use_block(30, 100, 20, face=1); a.pump(0.2)
    a.cmd("tp @e[type=item] DiffA", wait=0.06); a.pump(0.6)
    comp_done = a.block_is(30, 100, 20, "composter[level=0]") and a.clear_count("bone_meal") == 1
    print(f"  [{label}] composter: ready={comp_ready} done={comp_done}")
    s2["composter_full_cycle_produces_bonemeal"] = (comp_ready and comp_done)

    # 2f. Lightning Rod struck by lightning_bolt powers adjacent redstone_lamp!
    a.cmd("setblock 36 100 20 lightning_rod[facing=up]", wait=0.04)
    a.cmd("setblock 36 99 20 stone", wait=0.03)
    a.cmd("setblock 37 100 20 redstone_lamp", wait=0.04)
    a.cmd("summon lightning_bolt 36.5 100.5 20.5", wait=0.04)
    a.pump(0.15)
    lr_pow = a.block_is(36, 100, 20, "lightning_rod[powered=true]") or a.block_is(37, 100, 20, "redstone_lamp[lit=true]")
    s2["lightning_rod_strike_outputs_redstone"] = lr_pow

    # 2g. Note Block right-click increments note=0 -> note=1!
    a.cmd("setblock 42 100 20 note_block[note=0]", wait=0.04)
    a.cmd("tp DiffA 42.5 100.0 18.5", wait=0.05)
    a.send_move_pos(42.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(42, 100, 20, face=1); a.pump(0.2)
    s2["note_block_right_click_increments_note"] = a.block_is(42, 100, 20, "note_block[note=1]")

    # 2h. Candle lighting (flint_and_steel -> lit=true) & extinguishing (empty hand -> lit=false)!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("setblock 48 100 20 candle[candles=2,lit=false]", wait=0.04)
    a.cmd("tp DiffA 48.5 100.0 18.5", wait=0.05)
    a.send_move_pos(48.5, 100.0, 18.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with flint_and_steel 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(48, 100, 20, face=1); a.pump(0.2)
    c_lit = a.block_is(48, 100, 20, "candle[lit=true]")
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(48, 100, 20, face=1); a.pump(0.2)
    c_ext = a.block_is(48, 100, 20, "candle[lit=false]")
    s2["candle_light_and_extinguish"] = (c_lit and c_ext)
    res["2_blocks_wax_storage_redstone"] = s2

    # =====================================================================
    # SECTION 3: Mob Interactions, Conversions, Golems & Scoreboards (11 checks)
    # =====================================================================
    s3 = {}
    a.cmd("gamemode survival DiffA", wait=0.04)
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3a. Lightning converts Pig -> Zombified Piglin and Villager -> Witch!
    a.cmd("summon pig 6.5 100.0 35.5 {NoAI:1b}", wait=0.05)
    a.cmd("summon lightning_bolt 6.5 100.0 35.5", wait=0.06)
    a.cmd("summon villager 12.5 100.0 35.5 {NoAI:1b}", wait=0.05)
    a.cmd("summon lightning_bolt 12.5 100.0 35.5", wait=0.06)
    a.pump(0.35)
    p2zp = (a.count_entities("@e[type=zombified_piglin]") >= 1 and a.count_entities("@e[type=pig]") == 0)
    v2w = (a.count_entities("@e[type=witch]") >= 1 and a.count_entities("@e[type=villager]") == 0)
    print(f"  [{label}] lightning conv: pig->zpiglin={p2zp}, villager->witch={v2w}")
    s3["lightning_converts_pig_and_villager"] = (p2zp and v2w)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3b. Lightning charges Creeper (powered:1b)!
    a.cmd("summon creeper 18.5 100.0 35.5 {NoAI:1b}", wait=0.05)
    a.cmd("summon lightning_bolt 18.5 100.0 35.5", wait=0.06)
    a.pump(0.3)
    cr_pow = a.run_score(
        "execute store result score DiffA m13 run data get entity @e[type=creeper,limit=1] powered"
    )
    print(f"  [{label}] charged creeper powered={cr_pow}")
    s3["lightning_charges_creeper"] = (cr_pow == 1)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3c. Mooshroom: bowl -> mushroom_stew; shears -> converts to Cow + drops red_mushroom!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 24.5 100.0 33.5", wait=0.05)
    a.send_move_pos(24.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with bowl 1", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.1 with shears 1", wait=0.04)
    a.m13_ents.clear()
    a.cmd("summon mooshroom 24.5 100.0 35.5 {NoAI:1b}", wait=0.08)
    mm_eid = a.find_ent(None, 24.5, 100.0, 35.5, r=4.0)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    if mm_eid is not None:
        a.send_interact_entity(mm_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
    got_stew = (a.clear_count("mushroom_stew") == 1)
    a.send_set_held_slot(1); a.send_client_tick_end(); a.pump(0.04)
    if mm_eid is not None:
        a.send_interact_entity(mm_eid, hand=0); a.send_client_tick_end(); a.pump(0.25)
    a.cmd("tp @e[type=item] DiffA", wait=0.06); a.pump(0.6)
    now_cow = (a.count_entities("@e[type=cow]") >= 1 and a.count_entities("@e[type=mooshroom]") == 0)
    got_mush = (a.clear_count("red_mushroom") >= 5)
    print(f"  [{label}] mooshroom: stew={got_stew} now_cow={now_cow} mush={got_mush}")
    s3["mooshroom_stew_and_shear_to_cow"] = (got_stew and now_cow and got_mush)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3d. Cow milking with empty bucket -> milk_bucket!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with bucket 1", wait=0.04)
    a.m13_ents.clear()
    a.cmd("summon cow 24.5 100.0 35.5 {NoAI:1b}", wait=0.08)
    cow_eid = a.find_ent(None, 24.5, 100.0, 35.5, r=4.0)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    if cow_eid is not None:
        a.send_interact_entity(cow_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
    s3["cow_milking_gives_milk_bucket"] = (a.clear_count("milk_bucket") == 1 and a.clear_count("bucket") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3e. Cod captured with water_bucket -> cod_bucket & entity removed!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("item replace entity DiffA hotbar.0 with water_bucket 1", wait=0.04)
    a.m13_ents.clear()
    a.cmd("summon cod 24.5 100.0 35.5 {NoAI:1b}", wait=0.08)
    cod_eid = a.find_ent(None, 24.5, 100.0, 35.5, r=4.0)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    if cod_eid is not None:
        a.send_interact_entity(cod_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
    s3["cod_bucket_capture"] = (a.clear_count("cod_bucket") == 1 and a.count_entities("@e[type=cod]") == 0)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3f. Name Tag renames Pig & consumes tag!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd('item replace entity DiffA hotbar.0 with name_tag[custom_name="Bacon"] 1', wait=0.04)
    a.m13_ents.clear()
    a.cmd("summon pig 24.5 100.0 35.5 {NoAI:1b}", wait=0.08)
    pig_eid = a.find_ent(None, 24.5, 100.0, 35.5, r=4.0)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    if pig_eid is not None:
        a.send_interact_entity(pig_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
    nt_used = (a.clear_count("name_tag") == 0)
    pig_named = (a.count_entities("@e[type=pig,name=Bacon]") == 1)
    print(f"  [{label}] name_tag: used={nt_used} named={pig_named}")
    s3["name_tag_renames_mob"] = (nt_used and pig_named)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3g. Creeper right-clicked with Flint & Steel force-ignites and explodes!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("effect give DiffA resistance 10 4 true", wait=0.04)
    a.cmd("setblock 25 100 35 oak_planks", wait=0.03)
    a.cmd("item replace entity DiffA hotbar.0 with flint_and_steel 1", wait=0.04)
    a.m13_ents.clear()
    a.cmd("summon creeper 24.5 100.0 35.5", wait=0.08)
    cr_eid = a.find_ent(None, 24.5, 100.0, 35.5, r=4.0)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    if cr_eid is not None:
        a.send_interact_entity(cr_eid, hand=0); a.send_client_tick_end(); a.pump(0.15)
    # Immediately teleport away so only force-ignite can detonate it!
    a.cmd("tp DiffA 10.5 100.0 33.5", wait=0.04)
    a.send_move_pos(10.5, 100.0, 33.5, True); a.send_client_tick_end()
    a.pump(2.1)
    s3["creeper_flint_and_steel_force_explodes"] = (
        a.count_entities("@e[type=creeper]") == 0 and a.block_is(25, 100, 35, "air")
    )
    a.cmd("effect clear DiffA", wait=0.03)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3h. Iron Golem & Snow Golem built by placing carved_pumpkin!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 34.5 100.0 33.5", wait=0.05)
    a.send_move_pos(34.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("setblock 34 100 36 iron_block", wait=0.02)
    a.cmd("setblock 34 101 36 iron_block", wait=0.02)
    a.cmd("setblock 33 101 36 iron_block", wait=0.02)
    a.cmd("setblock 35 101 36 iron_block", wait=0.02)
    a.cmd("setblock 38 100 36 snow_block", wait=0.02)
    a.cmd("setblock 38 101 36 snow_block", wait=0.02)
    a.cmd("item replace entity DiffA hotbar.0 with carved_pumpkin 2", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(34, 101, 36, face=1, cy=1.0); a.pump(0.25)
    a.cmd("tp DiffA 38.5 100.0 33.5", wait=0.04)
    a.send_move_pos(38.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.05)
    a.use_block(38, 101, 36, face=1, cy=1.0); a.pump(0.25)
    ig_ok = (a.count_entities("@e[type=iron_golem]") >= 1 and a.block_is(34, 100, 36, "air"))
    sg_ok = (a.count_entities("@e[type=snow_golem]") >= 1 and a.block_is(38, 101, 36, "air"))
    s3["iron_and_snow_golem_player_build"] = (ig_ok and sg_ok)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3i. Pig Saddle + Riding mount/dismount!
    a.cmd("clear DiffA", wait=0.04)
    a.cmd("tp DiffA 44.5 100.0 33.5", wait=0.05)
    a.send_move_pos(44.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.06)
    a.cmd("item replace entity DiffA hotbar.0 with saddle 1", wait=0.04)
    a.m13_ents.clear()
    a.cmd("summon pig 44.5 100.0 35.5 {NoAI:1b}", wait=0.08)
    sp_eid = a.find_ent(None, 44.5, 100.0, 35.5, r=4.0)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    if sp_eid is not None:
        a.send_interact_entity(sp_eid, hand=0); a.send_client_tick_end(); a.pump(0.2)
    sad_used = (a.clear_count("saddle") == 0)
    # Kill the saddled pig -> drops saddle!
    a.cmd("damage @e[type=pig,limit=1] 50 generic", wait=0.12)
    a.cmd("tp @e[type=item] DiffA", wait=0.06); a.pump(0.6)
    sad_drop = (a.clear_count("saddle") == 1)
    print(f"  [{label}] pig saddle: used={sad_used} drop={sad_drop}")
    s3["pig_saddle_equip_and_drop_on_death"] = (sad_used and sad_drop)
    a.cmd("kill @e[type=!player]", wait=0.05)

    # 3j. Scoreboard arithmetic operations (+=, *=, /=, %=) & execute if score comparison!
    a.cmd("scoreboard objectives add op_a dummy", wait=0.04)
    a.cmd("scoreboard objectives add op_b dummy", wait=0.04)
    a.cmd("scoreboard players set DiffA op_a 10", wait=0.03)
    a.cmd("scoreboard players set DiffA op_b 3", wait=0.03)
    a.cmd("scoreboard players operation DiffA op_a *= DiffA op_b", wait=0.04)  # 30
    a.cmd("scoreboard players operation DiffA op_a += DiffA op_b", wait=0.04)  # 33
    v33 = a.run_score("execute store result score DiffA m13 run scoreboard players get DiffA op_a")
    cmp_gt = a.run_score("execute store success score DiffA m13 if score DiffA op_a > DiffA op_b")
    s3["scoreboard_operation_and_if_score"] = (v33 == 33 and cmp_gt == 1)

    # 3k. /gamerule pvp false prevents PvP melee damage (already tested with 2 players? Let's test /gamerule drowning_damage false!)
    a.cmd("effect give DiffA instant_health 1 10 true", wait=0.06)
    a.cmd("gamerule drowning_damage false", wait=0.04)
    a.cmd("fill 50 100 35 50 102 35 water", wait=0.04)
    a.cmd("tp DiffA 50.5 100.0 35.5", wait=0.04)
    a.send_move_pos(50.5, 100.0, 35.5, True); a.send_client_tick_end()
    hp_dr0 = a.health
    # Wait >16s would be slow — instead test /gamerule freeze_damage false in powder_snow? No, freeze is 7s.
    # Test /gamerule tnt_explodes false: flint & steel on TNT does NOT ignite/explode TNT!
    a.cmd("gamerule drowning_damage true", wait=0.02)
    a.cmd("fill 50 100 35 50 102 35 air", wait=0.02)
    a.cmd("gamerule tnt_explodes false", wait=0.04)
    a.cmd("setblock 52 100 35 tnt", wait=0.03)
    a.cmd("tp DiffA 52.5 100.0 33.5", wait=0.05)
    a.send_move_pos(52.5, 100.0, 33.5, True); a.send_client_tick_end(); a.pump(0.05)
    a.cmd("item replace entity DiffA hotbar.0 with flint_and_steel 1", wait=0.04)
    a.send_set_held_slot(0); a.send_client_tick_end(); a.pump(0.04)
    a.use_block(52, 100, 35, face=1); a.pump(0.35)
    s3["gamerule_tnt_explodes_false"] = (
        a.block_is(52, 100, 35, "tnt") and a.count_entities("@e[type=tnt]") == 0
    )
    a.cmd("gamerule tnt_explodes true", wait=0.03)

    res["3_mobs_conversions_golems_ops"] = s3
    a.close()
    return res


def main():
    print("Starting Official Vanilla 26.4.1 & Crimson for Differential Matrix 13...")
    v_proc, v_log = dv.start_vanilla(WORK_V, PORT_V)
    c_proc, c_log = dv.start_crimson(WORK_C, PORT_C)
    try:
        print("Running Matrix 13 on Vanilla 26.4.1...")
        rv = run_matrix(PORT_V, "Vanilla")
        print("Running Matrix 13 on Crimson...")
        rc = run_matrix(PORT_C, "Crimson")
    finally:
        for p in (v_proc, c_proc):
            try: p.terminate(); p.wait(timeout=5)
            except Exception:
                try: p.kill()
                except Exception: pass
        v_log.close(); c_log.close()

    total = 0; diffs = 0; false_false = 0
    print("\n=== DIFFERENTIAL MATRIX 13 REPORT (Vanilla 26.4.1 vs Crimson) ===")
    for sec in rv:
        print(f"\n[{sec}]")
        for k in rv[sec]:
            vv = rv[sec][k]; cv = rc[sec][k]
            total += 1
            if vv == cv:
                tag = "MATCH"
                if vv is False:
                    tag = "MATCH(F/F!)"
                    false_false += 1
            else:
                tag = "DIFF <<<"
                diffs += 1
            print(f"  {k:44s}: vanilla={str(vv):5s} | crimson={str(cv):5s}  [{tag}]")
    print(f"\nSummary: {total - diffs}/{total} MATCH, {diffs} DIFFS, {false_false} False/False")
    sys.exit(1 if (diffs > 0 or false_false > 0) else 0)


if __name__ == "__main__":
    main()
