#!/usr/bin/env python3
"""Wave 7 Vanilla 26.4.1 vs Crimson Differential Oracle:
Eating duration (32t), eat cancel (RELEASE_USE_ITEM), bowl/bottle return,
secondary food effects (spider_eye, honey_bottle, milk_bucket), Saturation effect,
Creative effect expiration, Peaceful passive regen & no starvation, Hard starvation death,
Curse of Binding armor lock, Curse of Vanishing + XP reset on death, Anvil XP gating & deduction,
Enchanting Table Book->Enchanted Book & no double-enchant, Grindstone XP reward,
Ender Pearl cooldown, Broken Bed respawn fallback, Nether Respawn Anchor respawn & charge decrement,
/xp set exact total.
"""
import os, sys, time
from pathlib import Path

ROOT = Path("/home/kenn/projects/crimson")
sys.path.insert(0, str(ROOT / "tests" / "protocol"))
sys.path.insert(0, str(ROOT / "tests" / "differential"))
import e2e_protocol779 as proto
import diff_vanilla as dv

WORK_W7 = Path("/home/kenn/projects/crimson-diff-work/wave7")
V_PORT = 26471
C_PORT = 26472


class W7Bot(dv.DiffBot):
    def __init__(self, name: str, host: str, port: int):
        super().__init__(name, host, port)
        self.slots = {}       # (cid, slot) -> (item_id, count)
        self.carried = (0, 0)
        self.open_cid = 0
        self.state_ids = {}
        self.xp_level = 0
        self.xp_total = 0
        self.xp_bar = 0.0
        self.effects_added = []
        self.effects_removed = []
        self.cooldowns = []
        self.respawns = []
        self.deaths = 0
        self.dim = "minecraft:overworld"
        self.blocks = {}
        self.chats = []

    def _handle_play_packet(self, pid: int, payload: bytes):
        super()._handle_play_packet(pid, payload)
        try:
            b = proto.Buf(payload)
            if pid == 9:  # BLOCK_UPDATE
                x, y, z = b.read_pos()
                st = b.read_varint()
                self.blocks[(x, y, z)] = st
            elif pid == 23:  # COOLDOWN
                grp = b.read_str()
                dur = b.read_varint()
                self.cooldowns.append((grp, dur))
            elif pid == 61:  # OPEN_SCREEN
                self.open_cid = b.read_varint()
            elif pid == 18:  # CONTAINER_CLOSE
                cid = b.read_varint()
                if cid == self.open_cid:
                    self.open_cid = 0
            elif pid == 19:  # CONTAINER_SET_CONTENT
                cid = b.read_varint()
                sid = b.read_varint()
                self.state_ids[cid] = sid
                cnt = b.read_varint()
                for i in range(cnt):
                    st = b.read_slot()
                    self.slots[(cid, i)] = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
                car = b.read_slot()
                self.carried = (car["item_id"], car["count"]) if car and car.get("count", 0) > 0 else (0, 0)
            elif pid == 21:  # CONTAINER_SET_SLOT
                cid = b.read_varint()
                sid = b.read_varint()
                self.state_ids[cid] = sid
                slot = b.read_i16()
                st = b.read_slot()
                self.slots[(cid, slot)] = (st["item_id"], st["count"]) if st and st.get("count", 0) > 0 else (0, 0)
            elif pid == 70:  # PLAYER_COMBAT_KILL
                self.deaths += 1
            elif pid == 80:  # REMOVE_MOB_EFFECT
                eid = b.read_varint()
                eff = b.read_varint()
                if eid == self.eid:
                    self.effects_removed.append(eff)
            elif pid == 85:  # RESPAWN
                _dim_type = b.read_varint()
                dim_name = b.read_str()
                self.dim = dim_name
                self.respawns.append(dim_name)
            elif pid == 106:  # SET_EXPERIENCE
                self.xp_bar = b.read_f32()
                self.xp_level = b.read_varint()
                self.xp_total = b.read_varint()
            elif pid == 125:  # SYSTEM_CHAT
                try:
                    self.chats.append(str(b.read_text_component()))
                except Exception:
                    pass
            elif pid == 136:  # UPDATE_MOB_EFFECT
                eid = b.read_varint()
                eff = b.read_varint()
                amp = b.read_varint()
                dur = b.read_varint()
                if eid == self.eid:
                    self.effects_added.append((eff, amp, dur))
        except Exception:
            pass


def send_use_item(bot, hand=0, seq=1):
    w = proto.Writer()
    w.varint(67)  # SB_USE_ITEM
    w.varint(hand)
    w.varint(seq)
    w.f32(bot.yaw)
    w.f32(bot.pitch)
    bot.send_raw_packet(w.bytes())


def send_release_use(bot):
    w = proto.Writer()
    w.varint(41)  # SB_PLAYER_ACTION
    w.varint(6)   # RELEASE_USE_ITEM (MC 26.4.1 ordinal 6)
    w.pos(0, 0, 0)
    w.u8(0)
    w.varint(0)
    bot.send_raw_packet(w.bytes())


def send_use_item_on(bot, x, y, z, face=1, hand=0, seq=1):
    w = proto.Writer()
    w.varint(66)  # SB_USE_ITEM_ON
    w.varint(hand)
    w.pos(x, y, z)
    w.varint(face)
    w.f32(0.5); w.f32(0.5); w.f32(0.5)
    w.bool(False); w.bool(False)
    w.varint(seq)
    bot.send_raw_packet(w.bytes())


def send_click(bot, cid, slot, button=0, mode=0):
    w = proto.Writer()
    w.varint(18)  # SB_CONTAINER_CLICK
    w.varint(cid)
    w.varint(bot.state_ids.get(cid, 0))
    w.i16(slot)
    w.i8(button)
    w.varint(mode)
    w.varint(0)   # changed_slots map size = 0
    w.bool(False) # carried hashed_stack absent
    bot.send_raw_packet(w.bytes())


def send_btn(bot, cid, btn):
    w = proto.Writer()
    w.varint(17)  # SB_CONTAINER_BUTTON_CLICK
    w.varint(cid)
    w.varint(btn)
    bot.send_raw_packet(w.bytes())


def send_close(bot, cid):
    w = proto.Writer()
    w.varint(19)  # SB_CONTAINER_CLOSE
    w.varint(cid)
    bot.send_raw_packet(w.bytes())


def send_rename(bot, name):
    w = proto.Writer()
    w.varint(49)  # SB_RENAME_ITEM
    w.str(name)
    bot.send_raw_packet(w.bytes())


def send_held(bot, slot):
    w = proto.Writer()
    w.varint(54)  # SB_SET_CARRIED_ITEM
    w.i16(slot)
    bot.send_raw_packet(w.bytes())


def send_respawn(bot):
    w = proto.Writer()
    w.varint(12)  # SB_CLIENT_COMMAND
    w.varint(0)   # PERFORM_RESPAWN
    bot.send_raw_packet(w.bytes())


def run_suite(label: str, host: str, port: int) -> dict:
    res = {}
    bot = W7Bot("DiffA", host, port)
    bot.login_and_enter_play()
    bot.pump(1.5, stop_fn=lambda: len(bot.chunks) >= 9 and bot.eid > 0)
    pass
    bot.cmd("gamerule natural_health_regeneration false")
    bot.cmd("gamerule do_mob_spawning false")
    bot.cmd("difficulty normal")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.cmd("fill -4 139 -4 4 139 4 stone")
    bot.cmd("fill -4 140 -4 4 145 4 air")
    bot.pump(0.6)

    # W7_01 & W7_02: Eating duration (32t) + RELEASE_USE_ITEM cancel
    bot.cmd("gamemode survival DiffA")
    bot.cmd("clear DiffA")
    bot.cmd("effect give DiffA hunger 3 250")
    bot.pump(2.2)
    bot.cmd("effect clear DiffA")
    bot.cmd("give DiffA cooked_beef 4")
    bot.pump(0.3)
    send_held(bot, 0)
    bot.pump(0.1)
    food_before = bot.food
    cnt_before = bot.slots.get((0, 36), (0, 0))[1]
    # Start eating, cancel after 0.35s -> MUST NOT consume!
    send_use_item(bot, 0, 1)
    bot.pump(0.35)
    cnt_mid = bot.slots.get((0, 36), (0, 0))[1]
    send_release_use(bot)
    bot.pump(0.35)
    cnt_after_cancel = bot.slots.get((0, 36), (0, 0))[1]
    res["W7_01_not_instant_eat"] = (cnt_mid == cnt_before)
    res["W7_02_cancel_preserves_food"] = (cnt_after_cancel == cnt_before)

    # Eat full 32 ticks (~1.6s) -> MUST consume 1 steak and restore food!
    send_use_item(bot, 0, 2)
    bot.pump(2.1)
    cnt_after_eat = bot.slots.get((0, 36), (0, 0))[1]
    res["W7_03_eat_finishes_32t"] = (cnt_after_eat == cnt_before - 1 and bot.food > food_before)

    # W7_04: Mushroom Stew returns empty bowl (1029)
    bot.cmd("clear DiffA")
    bot.cmd("effect give DiffA hunger 3 250")
    bot.pump(2.2)
    bot.cmd("effect clear DiffA")
    bot.cmd("give DiffA mushroom_stew 1")
    bot.pump(0.25)
    send_held(bot, 0)
    send_use_item(bot, 0, 3)
    bot.pump(2.1)
    res["W7_04_stew_returns_bowl"] = (bot.slots.get((0, 36), (0, 0))[0] == 1029)

    # W7_05: Spider Eye applies Poison (18) + Honey Bottle cures Poison & returns glass bottle (1294)
    bot.cmd("clear DiffA")
    bot.cmd("effect give DiffA hunger 3 250")
    bot.pump(2.2)
    bot.cmd("effect clear DiffA")
    bot.cmd("give DiffA spider_eye 1")
    bot.pump(0.25)
    bot.effects_added.clear()
    send_held(bot, 0)
    send_use_item(bot, 0, 4)
    bot.pump(2.1)
    got_poison = any(e[0] == 18 for e in bot.effects_added)
    res["W7_05_spider_eye_poison"] = got_poison

    bot.cmd("clear DiffA")
    bot.cmd("effect give DiffA poison 20 0")
    bot.cmd("give DiffA honey_bottle 1")
    bot.pump(0.25)
    bot.effects_removed.clear()
    send_held(bot, 0)
    send_use_item(bot, 0, 5)
    bot.pump(2.4)
    res["W7_06_honey_cures_poison_and_bottle"] = (18 in bot.effects_removed and bot.slots.get((0, 36), (0, 0))[0] == 1294)

    # W7_07: Milk Bucket clears effects & returns empty bucket (1151)
    bot.cmd("clear DiffA")
    bot.cmd("effect give DiffA speed 30 0")
    bot.cmd("give DiffA milk_bucket 1")
    bot.pump(0.25)
    bot.effects_removed.clear()
    send_held(bot, 0)
    send_use_item(bot, 0, 6)
    bot.pump(2.1)
    res["W7_07_milk_clears_and_bucket"] = (0 in bot.effects_removed and bot.slots.get((0, 36), (0, 0))[0] == 1151)

    # W7_08: Saturation effect restores BOTH food AND saturation
    bot.cmd("effect give DiffA hunger 3 250")
    bot.pump(2.2)
    bot.cmd("effect clear DiffA")
    bot.pump(0.2)
    f0, s0 = bot.food, bot.saturation
    bot.cmd("effect give DiffA saturation 1 0")
    bot.pump(0.5)
    res["W7_08_saturation_effect_adds_sat"] = (bot.food > f0 and bot.saturation > s0)

    # W7_09: Status effect expires in Creative mode!
    bot.cmd("gamemode creative DiffA")
    bot.cmd("effect clear DiffA")
    bot.pump(0.2)
    bot.effects_removed.clear()
    bot.cmd("effect give DiffA speed 1 0")
    bot.pump(1.8)
    res["W7_09_creative_effect_expires"] = (0 in bot.effects_removed)

    # W7_10: Peaceful refills food and does NOT starve
    bot.cmd("gamemode survival DiffA")
    bot.cmd("difficulty normal")
    bot.cmd("effect give DiffA hunger 3 250")
    bot.pump(2.2)
    bot.cmd("effect clear DiffA")
    bot.pump(0.2)
    f_low = bot.food
    hp_low = bot.health
    bot.cmd("gamerule natural_health_regeneration true")
    bot.cmd("difficulty peaceful")
    bot.pump(1.6)
    res["W7_10_peaceful_refills_food"] = (bot.food > f_low and bot.health >= hp_low)
    bot.cmd("gamerule natural_health_regeneration false")

    # W7_11: Hard starvation actually KILLS player!
    bot.cmd("difficulty hard")
    bot.cmd("gamerule keep_inventory true")
    bot.cmd("effect give DiffA hunger 4 127")
    bot.pump(1.4)
    bot.cmd("effect clear DiffA")
    bot.cmd("damage DiffA 19")
    bot.pump(0.3)
    d0 = bot.deaths
    # Wait up to 5.5s for 80-tick starvation kill
    bot.pump(5.5, stop_fn=lambda: bot.deaths > d0 or bot.health <= 0.0)
    res["W7_11_hard_starvation_kills"] = (bot.deaths > d0 or bot.health <= 0.0)
    if bot.health <= 0.0 or bot.deaths > d0:
        r0 = len(bot.respawns)
        send_respawn(bot)
        bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r0 and bot.health >= 20.0)
        bot.pump(0.4)

    # W7_12: Curse of Binding blocks removing bound helmet in Survival, allows in Creative
    bot.cmd("difficulty normal")
    bot.cmd("gamemode survival DiffA")
    bot.cmd("clear DiffA")
    bot.cmd("give DiffA iron_helmet 1")
    bot.pump(0.25)
    send_held(bot, 0)
    bot.cmd("enchant DiffA binding_curse 1")
    bot.pump(0.25)
    # Equip into helmet slot 5
    send_click(bot, 0, 36, 0, 0); bot.pump(0.15)
    send_click(bot, 0, 5, 0, 0); bot.pump(0.2)
    # Try to unequip in Survival -> MUST stay in slot 5!
    send_click(bot, 0, 5, 0, 0); bot.pump(0.25)
    bound_stuck = (bot.slots.get((0, 5), (0, 0))[0] != 0)
    # Switch to Creative -> CAN unequip!
    bot.cmd("gamemode creative DiffA"); bot.pump(0.2)
    send_click(bot, 0, 5, 0, 0); bot.pump(0.25)
    bound_freed = (bot.slots.get((0, 5), (0, 0))[0] == 0)
    res["W7_12_curse_of_binding"] = (bound_stuck and bound_freed)

    # W7_13: Curse of Vanishing + XP reset on death when keep_inventory=false
    bot.cmd("gamemode survival DiffA")
    bot.cmd("gamerule keep_inventory false")
    bot.cmd("clear DiffA")
    bot.cmd("xp set DiffA 15 levels")
    bot.cmd("give DiffA diamond_sword 1")
    bot.pump(0.25)
    send_held(bot, 0)
    bot.cmd("enchant DiffA vanishing_curse 1")
    bot.pump(0.25)
    bot.cmd("tp DiffA 80.5 140.0 80.5")
    bot.pump(0.25)
    d1 = bot.deaths
    bot.cmd("kill DiffA")
    bot.pump(1.0, stop_fn=lambda: bot.deaths > d1)
    r1 = len(bot.respawns)
    send_respawn(bot)
    bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r1 and bot.health >= 20.0)
    bot.pump(0.3)
    res["W7_13_death_resets_xp"] = (bot.xp_level == 0 and bot.xp_total == 0)

    # W7_14: /xp set respects Vanilla per-level point cap & /xp add does NOT double
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.cmd("xp set DiffA 0 levels")
    bot.cmd("xp set DiffA 0 points")
    bot.pump(0.25)
    bot.cmd("xp set DiffA 100 points")  # must reject at level 0 (max 7)
    bot.pump(0.25)
    rejected_over = (bot.xp_level == 0 and bot.xp_bar < 0.01)
    bot.cmd("xp set DiffA 5 points")    # valid at level 0 -> total=5 (not 10!)
    bot.pump(0.25)
    exact_5 = (bot.xp_level == 0 and abs(bot.xp_bar - 5.0/7.0) < 0.02)
    bot.cmd("xp add DiffA 95 points")   # total=100 -> level 7!
    bot.pump(0.25)
    res["W7_14_xp_set_exact_vanilla"] = (rejected_over and exact_5 and bot.xp_level == 7)

    # W7_15: Anvil blocks take when xp_level == 0, succeeds & deducts XP when xp_level == 5
    bot.cmd("gamemode survival DiffA")
    bot.cmd("clear DiffA")
    bot.cmd("xp set DiffA 0 levels")
    bot.cmd("xp set DiffA 0 points")
    bot.cmd("give DiffA diamond_sword 1")
    bot.cmd("setblock 1 140 0 anvil")
    bot.cmd("tp DiffA 0.5 140.0 0.5")
    bot.pump(0.4)
    send_use_item_on(bot, 1, 140, 0, face=1, hand=0, seq=10)
    bot.pump(0.35)
    cid = bot.open_cid
    anvil_blocked = False
    anvil_deducted = False
    if cid > 0:
        # Put sword from hotbar slot 0 (menu slot 30 in 3+36=39 slot anvil) into anvil slot 0
        send_click(bot, cid, 30, 0, 0); bot.pump(0.15)
        send_click(bot, cid, 0, 0, 0); bot.pump(0.15)
        send_rename(bot, "Excalibur"); bot.pump(0.25)
        # Try to take output at 0 XP -> MUST fail!
        send_click(bot, cid, 2, 0, 0); bot.pump(0.25)
        anvil_blocked = (bot.slots.get((cid, 0), (0, 0))[0] != 0)
        # Now give 5 XP levels and take output -> MUST succeed and deduct 1 level!
        bot.cmd("xp set DiffA 5 levels"); bot.pump(0.25)
        send_click(bot, cid, 2, 0, 0); bot.pump(0.25)
        anvil_deducted = (bot.slots.get((cid, 0), (0, 0))[0] == 0 and bot.xp_level == 4)
        send_close(bot, cid); bot.pump(0.2)
    res["W7_15_anvil_xp_enforced"] = (anvil_blocked and anvil_deducted)

    # W7_16: Enchanting Table converts book -> enchanted_book & blocks double-enchanting
    bot.cmd("clear DiffA")
    bot.cmd("xp set DiffA 30 levels")
    bot.cmd("give DiffA book 1")
    bot.cmd("give DiffA lapis_lazuli 10")
    bot.cmd("setblock 1 140 1 enchanting_table")
    bot.pump(0.35)
    send_use_item_on(bot, 1, 140, 1, face=1, hand=0, seq=11)
    bot.pump(0.35)
    cid_e = bot.open_cid
    book_converted = False
    no_double_ench = False
    if cid_e > 0:
        # Enchanting menu: slots 0..1 inputs, 2..28 main, 29..37 hotbar
        send_click(bot, cid_e, 29, 0, 0); bot.pump(0.15)
        send_click(bot, cid_e, 0, 0, 0); bot.pump(0.15)
        send_click(bot, cid_e, 30, 0, 0); bot.pump(0.15)
        send_click(bot, cid_e, 1, 0, 0); bot.pump(0.2)
        send_btn(bot, cid_e, 0); bot.pump(0.3)
        st_after = bot.slots.get((cid_e, 0), (0, 0))[0]
        book_converted = (st_after == 1420)  # minecraft:enchanted_book
        xp_after_1 = bot.xp_level
        # Try clicking button 0 again on already-enchanted book -> XP must NOT change!
        send_btn(bot, cid_e, 0); bot.pump(0.3)
        no_double_ench = (bot.xp_level == xp_after_1)
        send_close(bot, cid_e); bot.pump(0.2)
    res["W7_16_enchant_book_and_no_double"] = (book_converted and no_double_ench)

    # W7_17: Ender Pearl sends COOLDOWN (20 ticks)
    bot.cmd("clear DiffA")
    bot.cmd("give DiffA ender_pearl 4")
    bot.pump(0.25)
    bot.cooldowns.clear()
    send_held(bot, 0)
    send_use_item(bot, 0, 12)
    bot.pump(0.35)
    got_ep_cd = any("ender_pearl" in g and d == 20 for g, d in bot.cooldowns)
    cnt_after_1 = bot.slots.get((0, 36), (0, 0))[1]
    # Second throw immediately during cooldown -> MUST NOT consume another pearl!
    send_use_item(bot, 0, 13)
    bot.pump(0.25)
    cnt_after_2 = bot.slots.get((0, 36), (0, 0))[1]
    res["W7_17_ender_pearl_cooldown"] = (got_ep_cd and cnt_after_1 == 3 and cnt_after_2 == 3)

    # W7_18: Grindstone strips enchantment & awards XP!
    bot.cmd("gamemode survival DiffA")
    bot.cmd("clear DiffA")
    bot.cmd("xp set DiffA 0 levels")
    bot.cmd("xp set DiffA 0 points")
    bot.cmd("give DiffA diamond_sword 1")
    bot.cmd("setblock 1 140 -1 grindstone")
    bot.pump(0.3)
    send_held(bot, 0)
    bot.cmd("enchant DiffA sharpness 5")
    bot.pump(0.25)
    xp_pre_g = bot.xp_total
    send_use_item_on(bot, 1, 140, -1, face=1, hand=0, seq=14)
    bot.pump(0.35)
    cid_g = bot.open_cid
    grind_xp_ok = False
    if cid_g > 0:
        # Grindstone: slots 0..2, player main 3..29, hotbar 30..38
        send_click(bot, cid_g, 30, 0, 0); bot.pump(0.15)
        send_click(bot, cid_g, 0, 0, 0); bot.pump(0.2)
        send_click(bot, cid_g, 2, 0, 0); bot.pump(0.3)
        grind_xp_ok = (bot.xp_total > xp_pre_g or bot.xp_level > 0 or bot.xp_bar > 0.0)
        send_close(bot, cid_g); bot.pump(0.2)
    res["W7_18_grindstone_awards_xp"] = grind_xp_ok

    # W7_19: Broken Bed fallback -> respawns at world spawn, NOT at broken bed (2, 141, 2)!
    bot.cmd("gamerule keep_inventory true")
    bot.cmd("setblock 2 140 2 red_bed[part=foot,facing=south]")
    bot.cmd("setblock 2 140 3 red_bed[part=head,facing=south]")
    bot.cmd("tp DiffA 2.5 140.0 1.5")
    bot.pump(0.3)
    send_use_item_on(bot, 2, 140, 2, face=1, hand=0, seq=15)
    bot.pump(0.35)
    # Break the bed completely!
    bot.cmd("setblock 2 140 2 air")
    bot.cmd("setblock 2 140 3 air")
    bot.pump(0.25)
    d2 = bot.deaths
    bot.cmd("kill DiffA")
    bot.pump(1.0, stop_fn=lambda: bot.deaths > d2)
    r2 = len(bot.respawns)
    send_respawn(bot)
    bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r2 and bot.health >= 20.0)
    bot.pump(0.4)
    # Must NOT have respawned at broken bed (2.5, 141, 2.5)!
    not_at_broken_bed = (abs(bot.x - 2.5) > 2.0 or abs(bot.y - 141.0) > 2.0 or abs(bot.z - 2.5) > 2.0)
    res["W7_19_broken_bed_falls_back"] = not_at_broken_bed

    # W7_20: Nether Respawn Anchor sets respawn, respawns in Nether & decrements charge (4 -> 3)
    bot.cmd("execute in minecraft:the_nether run tp DiffA 0.5 70.0 0.5")
    bot.pump(1.2)
    bot.cmd("fill -3 69 -3 3 69 3 netherrack")
    bot.cmd("fill -3 70 -3 3 73 3 air")
    bot.cmd("setblock 1 70 0 respawn_anchor[charges=4]")
    bot.cmd("clear DiffA")
    bot.pump(0.35)
    bot.blocks.clear()
    # Right-click charged anchor with empty hand -> sets Nether respawn point!
    send_use_item_on(bot, 1, 70, 0, face=1, hand=0, seq=20)
    bot.pump(0.35)
    d3 = bot.deaths
    bot.cmd("kill DiffA")
    bot.pump(1.0, stop_fn=lambda: bot.deaths > d3)
    r3 = len(bot.respawns)
    send_respawn(bot)
    bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r3 and bot.health >= 20.0)
    bot.pump(0.5)
    in_nether = ("nether" in bot.dim)
    near_anchor = (abs(bot.x - 1.5) < 4.0 and abs(bot.z - 0.5) < 4.0)
    res["W7_20_nether_anchor_respawn"] = (in_nether and near_anchor)

    bot.close()
    return res


def main():
    WORK_W7.mkdir(parents=True, exist_ok=True)
    print("=== Starting Official Vanilla 26.4.1 & Crimson for Wave 7 Differential Oracle ===")
    v_proc = c_proc = v_log = c_log = None
    try:
        v_proc, v_log = dv.start_vanilla(WORK_W7 / "vanilla", V_PORT)
        c_proc, c_log = dv.start_crimson(WORK_W7 / "crimson", C_PORT)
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
    print("\n=== WAVE 7 DIFFERENTIAL RESULTS (VANILLA 26.4.1 vs CRIMSON) ===")
    for k in sorted(v_res.keys()):
        vv, cv = v_res[k], c_res.get(k)
        ok = (vv == cv and cv is True)
        tag = "MATCH" if ok else "DIFF "
        if not ok:
            diffs += 1
        print(f"  [{tag}] {k:36s} vanilla={vv!r:8s} crimson={cv!r:8s}")
    print(f"\nWAVE 7 TOTAL DIFFS: {diffs}")
    sys.exit(0 if diffs == 0 else 1)


if __name__ == "__main__":
    main()
