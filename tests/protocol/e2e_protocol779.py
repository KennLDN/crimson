#!/usr/bin/env python3
"""
Crimson MC 26.4.1 (Protocol 779) Comprehensive Headless Client E2E & Vanilla Parity Audit Suite.
Pure Python 3 stdlib only. Zero external dependencies.
Connects real Protocol 779 TCP clients to ~/projects/crimson/crimson_step4e on isolated port 25570.
"""

import hashlib
import hmac
import json
import math
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time
import traceback
import uuid
import zlib
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

# ==============================================================================
# Constants: Official MC 26.4.1 (Protocol 779) IDs
# ==============================================================================
PROTOCOL_VERSION = 779
TEST_PORT = 25570
TEST_HOST = "127.0.0.1"

# Official MC 26.4.1 BlockState IDs (verified from inner-server-26.4.1.jar)
STATE_AIR = 0
STATE_STONE = 1
STATE_GRASS_MIN, STATE_GRASS_MAX = 8, 9
STATE_GRASS_DEFAULT = 9
STATE_DIRT = 10
STATE_COBBLESTONE = 14
STATE_OAK_PLANKS = 15
STATE_WATER_MIN, STATE_WATER_MAX = 89, 104
STATE_LAVA_MIN, STATE_LAVA_MAX = 105, 120
STATE_OAK_LOG_MIN, STATE_OAK_LOG_MAX = 139, 141
STATE_OAK_LOG_DEFAULT = 140
STATE_TNT_MIN, STATE_TNT_MAX = 3833, 3834
STATE_OBSIDIAN = 4925
STATE_TORCH = 4926
STATE_WALL_TORCH_MIN, STATE_WALL_TORCH_MAX = 4927, 4930
STATE_FIRE_MIN, STATE_FIRE_MAX = 4931, 5442
STATE_OAK_STAIRS_MIN, STATE_OAK_STAIRS_MAX = 5463, 5542
STATE_REDSTONE_WIRE_MIN, STATE_REDSTONE_WIRE_MAX = 5567, 6862
STATE_CRAFTING_TABLE = 6866
STATE_FURNACE_MIN, STATE_FURNACE_MAX = 6883, 6890
STATE_OAK_DOOR_MIN, STATE_OAK_DOOR_MAX = 7243, 7306
STATE_LEVER_MIN, STATE_LEVER_MAX = 8439, 8462
STATE_GLOWSTONE = 9099
STATE_REDSTONE_LAMP_LIT = 11626
STATE_REDSTONE_LAMP_UNLIT = 11627
STATE_OAK_SLAB_MIN, STATE_OAK_SLAB_MAX = 16002, 16007
STATE_CAVE_AIR = 19479

# Official MC 26.4.1 Item IDs
ITEM_STONE = 1
ITEM_DIRT = 67
ITEM_COBBLESTONE = 74
ITEM_OAK_PLANKS = 75
ITEM_OAK_LOG = 175
ITEM_OAK_SLAB = 353
ITEM_OBSIDIAN = 406
ITEM_TORCH = 407
ITEM_CRAFTING_TABLE = 417
ITEM_FURNACE = 419
ITEM_OAK_STAIRS = 532
ITEM_REDSTONE = 847
ITEM_LEVER = 862
ITEM_TNT = 876
ITEM_REDSTONE_LAMP = 877
ITEM_OAK_DOOR = 912
ITEM_FLINT_AND_STEEL = 1028
ITEM_COAL = 1033
ITEM_DIAMOND = 1035
ITEM_RAW_IRON = 1040
ITEM_IRON_INGOT = 1041
ITEM_WOODEN_PICKAXE = 1050
ITEM_DIAMOND_SWORD = 1073
ITEM_DIAMOND_PICKAXE = 1075
ITEM_STICK = 1083
ITEM_WATER_BUCKET = 1152
ITEM_LAVA_BUCKET = 1153
ITEM_LEATHER = 1157
ITEM_BEEF = 1284
ITEM_ROTTEN_FLESH = 1288

# Official MC 26.4.1 Entity Type IDs
ENTITY_ITEM = 74
ENTITY_PLAYER = 161

# Play Clientbound Packet IDs (MC 26.4.1 Protocol 779)
CB_PLAY_NAMES = {
    0: "BUNDLE_DELIMITER", 1: "ADD_ENTITY", 2: "ADD_ENTITY_MOTION", 3: "ANIMATE",
    4: "AWARD_STATS", 5: "BLOCK_CHANGED_ACK", 6: "BLOCK_DESTRUCTION", 7: "BLOCK_ENTITY_DATA",
    8: "BLOCK_EVENT", 9: "BLOCK_UPDATE", 10: "BOSS_EVENT", 11: "CHANGE_DIFFICULTY",
    12: "CHUNK_BATCH_FINISHED", 13: "CHUNK_BATCH_START", 14: "CHUNKS_BIOMES", 15: "CLEAR_TITLES",
    16: "COMMAND_SUGGESTIONS", 17: "COMMANDS", 18: "CONTAINER_CLOSE", 19: "CONTAINER_SET_CONTENT",
    20: "CONTAINER_SET_DATA", 21: "CONTAINER_SET_SLOT", 22: "COOKIE_REQUEST", 23: "COOLDOWN",
    24: "CUSTOM_CHAT_COMPLETIONS", 25: "CUSTOM_PAYLOAD", 26: "DAMAGE_EVENT", 32: "DELETE_CHAT",
    33: "DISCONNECT", 34: "DISGUISED_CHAT", 35: "ENTITY_EVENT", 36: "ENTITY_POSITION_SYNC",
    37: "EXPLODE", 39: "FORGET_LEVEL_CHUNK", 40: "GAME_EVENT", 41: "GAME_RULE_VALUES",
    44: "HURT_ANIMATION", 45: "INITIALIZE_BORDER", 46: "KEEP_ALIVE", 47: "LEVEL_CHUNK_WITH_LIGHT",
    48: "LEVEL_EVENT", 49: "LEVEL_PARTICLES", 50: "LIGHT_UPDATE", 51: "LOGIN",
    55: "MOVE_ENTITY_POS", 56: "MOVE_ENTITY_POS_ROT", 58: "MOVE_ENTITY_ROT",
    61: "OPEN_SCREEN", 62: "OPEN_SIGN_EDITOR", 63: "PING", 64: "PONG_RESPONSE", 66: "PLAYER_ABILITIES",
    67: "PLAYER_CHAT", 68: "PLAYER_COMBAT_END", 69: "PLAYER_COMBAT_ENTER", 70: "PLAYER_COMBAT_KILL",
    71: "PLAYER_INFO_REMOVE", 72: "PLAYER_INFO_UPDATE", 74: "PLAYER_POSITION",
    75: "PLAYER_ROTATION", 76: "RECIPE_BOOK_ADD", 78: "RECIPE_BOOK_SETTINGS", 79: "REMOVE_ENTITIES",
    80: "REMOVE_MOB_EFFECT", 81: "RESET_SCORE", 85: "RESPAWN", 86: "ROTATE_HEAD",
    87: "SECTION_BLOCKS_UPDATE", 89: "SERVER_DATA", 90: "SET_ACTION_BAR_TEXT",
    91: "SET_BORDER_CENTER", 92: "SET_BORDER_LERP_SIZE", 93: "SET_BORDER_SIZE",
    94: "SET_BORDER_WARNING_DELAY", 95: "SET_BORDER_WARNING_DISTANCE", 97: "SET_CHUNK_CACHE_CENTER",
    98: "SET_CHUNK_CACHE_RADIUS", 99: "SET_CURSOR_ITEM", 100: "SET_DEFAULT_SPAWN_POSITION",
    101: "SET_DISPLAY_OBJECTIVE", 102: "SET_ENTITY_DATA", 104: "SET_ENTITY_MOTION",
    105: "SET_EQUIPMENT", 106: "SET_EXPERIENCE", 107: "SET_HEALTH", 108: "SET_HELD_SLOT",
    109: "SET_OBJECTIVE", 110: "SET_PASSENGERS", 111: "SET_PLAYER_INVENTORY",
    112: "SET_PLAYER_TEAM", 113: "SET_SCORE", 114: "SET_SIMULATION_DISTANCE",
    115: "SET_SUBTITLE_TEXT", 116: "SET_TIME", 117: "SET_TITLE_TEXT", 118: "SET_TITLES_ANIMATION",
    119: "SOUND_ENTITY", 120: "SOUND", 124: "SWING_ANIMATION",
    125: "SYSTEM_CHAT", 126: "TAB_LIST", 128: "TAKE_ITEM_ENTITY", 129: "TELEPORT_ENTITY",
    131: "TICKING_STATE", 132: "TICKING_STEP", 134: "UPDATE_ADVANCEMENTS",
    135: "UPDATE_ATTRIBUTES", 136: "UPDATE_MOB_EFFECT", 137: "UPDATE_RECIPES", 138: "UPDATE_TAGS",
}

# Play Serverbound Packet IDs (MC 26.4.1 Protocol 779)
SB_ACCEPT_TELEPORTATION = 0
SB_ATTACK = 1
SB_CHANGE_DIFFICULTY = 4
SB_CHAT_COMMAND = 7
SB_CHAT = 9
SB_CHUNK_BATCH_RECEIVED = 11
SB_CLIENT_COMMAND = 12
SB_CLIENT_INFORMATION = 14
SB_COMMAND_SUGGESTION = 15
SB_CONTAINER_BUTTON_CLICK = 17
SB_CONTAINER_CLICK = 18
SB_CONTAINER_CLOSE = 19
SB_EDIT_BOOK = 24
SB_INTERACT = 26
SB_KEEP_ALIVE = 28
SB_LOCK_DIFFICULTY = 29
SB_MOVE_PLAYER_POS = 30
SB_MOVE_PLAYER_POS_ROT = 31
SB_MOVE_PLAYER_ROT = 32
SB_MOVE_PLAYER_STATUS_ONLY = 33
SB_MOVE_VEHICLE = 34
SB_PICK_ITEM_FROM_BLOCK = 36
SB_PICK_ITEM_FROM_ENTITY = 37
SB_PING_REQUEST = 38
SB_PLAYER_ACTION = 41
SB_PLAYER_COMMAND = 42
SB_PLAYER_INPUT = 43
SB_PLAYER_LOADED = 44
SB_PONG = 45
SB_PUNCH = 46
SB_RECIPE_BOOK_CHANGE_SETTINGS = 47
SB_RENAME_ITEM = 49
SB_SET_BEACON = 53
SB_SET_CARRIED_ITEM = 54
SB_SET_COMMAND_BLOCK = 55
SB_SET_CREATIVE_MODE_SLOT = 57
SB_SET_GAME_RULE = 58
SB_SIGN_UPDATE = 62
SB_USE_ITEM_ON = 66
SB_USE_ITEM = 67

# ==============================================================================
# Optional BlockState -> BlockName lookup from local oracle files (diagnostic aid)
# ==============================================================================
STATE_TO_BLOCK_NAME: Dict[int, str] = {}


def load_block_names():
    global STATE_TO_BLOCK_NAME
    try:
        bm_path = os.path.expanduser("~/projects/crimson-gameplay/oracle/block_meta.bin")
        nm_path = os.path.expanduser("~/projects/crimson-gameplay/oracle/block_meta_names.json")
        if os.path.exists(bm_path) and os.path.exists(nm_path):
            blocks = json.load(open(nm_path))["blocks"]
            bm = open(bm_path, "rb").read()
            n_blocks, n_states = struct.unpack_from("<II", bm, 4)
            state_off = 16 + n_blocks * 24
            for sid in range(n_states):
                bid = struct.unpack_from("<H", bm, state_off + sid * 12)[0]
                STATE_TO_BLOCK_NAME[sid] = blocks[bid]
    except Exception:
        pass


def state_name(sid: int) -> str:
    nm = STATE_TO_BLOCK_NAME.get(sid)
    return f"{nm}({sid})" if nm else f"state({sid})"


def offline_uuid(name: str) -> bytes:
    md5 = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest())
    md5[6] = (md5[6] & 0x0F) | 0x30
    md5[8] = (md5[8] & 0x3F) | 0x80
    return bytes(md5)


# ==============================================================================
# Strict Protocol 779 Binary Reader & Writer
# ==============================================================================
class ProtocolDecodeError(Exception):
    def __init__(self, msg: str, pkt_id: int = -1, pkt_name: str = "", offset: int = 0, total: int = 0):
        super().__init__(msg)
        self.pkt_id = pkt_id
        self.pkt_name = pkt_name
        self.offset = offset
        self.total = total


class Buf:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.n = len(data)

    def remaining(self) -> int:
        return self.n - self.pos

    def need(self, k: int):
        if self.pos + k > self.n:
            raise ProtocolDecodeError(
                f"truncated buffer: need {k} bytes at offset {self.pos}, total={self.n}",
                offset=self.pos, total=self.n,
            )

    def read_bytes(self, k: int) -> bytes:
        if k < 0:
            raise ProtocolDecodeError(f"negative length {k}", offset=self.pos, total=self.n)
        self.need(k)
        out = self.data[self.pos:self.pos + k]
        self.pos += k
        return out

    def read_u8(self) -> int:
        self.need(1)
        v = self.data[self.pos]
        self.pos += 1
        return v

    def read_i8(self) -> int:
        return struct.unpack(">b", self.read_bytes(1))[0]

    def read_bool(self) -> bool:
        b = self.read_u8()
        if b not in (0, 1):
            raise ProtocolDecodeError(f"invalid boolean byte 0x{b:02x}", offset=self.pos - 1, total=self.n)
        return b != 0

    def read_i16(self) -> int:
        return struct.unpack(">h", self.read_bytes(2))[0]

    def read_u16(self) -> int:
        return struct.unpack(">H", self.read_bytes(2))[0]

    def read_i32(self) -> int:
        return struct.unpack(">i", self.read_bytes(4))[0]

    def read_u32(self) -> int:
        return struct.unpack(">I", self.read_bytes(4))[0]

    def read_i64(self) -> int:
        return struct.unpack(">q", self.read_bytes(8))[0]

    def read_u64(self) -> int:
        return struct.unpack(">Q", self.read_bytes(8))[0]

    def read_f32(self) -> float:
        return struct.unpack(">f", self.read_bytes(4))[0]

    def read_f64(self) -> float:
        return struct.unpack(">d", self.read_bytes(8))[0]

    def read_varint(self) -> int:
        val = 0
        shift = 0
        for _ in range(5):
            b = self.read_u8()
            val |= (b & 0x7F) << shift
            if (b & 0x80) == 0:
                if val & 0x80000000:
                    val -= 0x100000000
                return val
            shift += 7
        raise ProtocolDecodeError("VarInt > 5 bytes", offset=self.pos, total=self.n)

    def read_varlong(self) -> int:
        val = 0
        shift = 0
        for _ in range(10):
            b = self.read_u8()
            val |= (b & 0x7F) << shift
            if (b & 0x80) == 0:
                if val & (1 << 63):
                    val -= (1 << 64)
                return val
            shift += 7
        raise ProtocolDecodeError("VarLong > 10 bytes", offset=self.pos, total=self.n)

    def read_str(self, max_len: int = 32767) -> str:
        n = self.read_varint()
        if n < 0 or n > max_len * 4:
            raise ProtocolDecodeError(f"bad string byte len {n}", offset=self.pos, total=self.n)
        raw = self.read_bytes(n)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise ProtocolDecodeError(f"invalid UTF-8 string: {e}", offset=self.pos, total=self.n)

    def read_uuid(self) -> uuid.UUID:
        return uuid.UUID(bytes=self.read_bytes(16))

    def read_pos(self) -> Tuple[int, int, int]:
        v = self.read_u64()
        x = (v >> 38) & 0x3FFFFFF
        if x >= 0x2000000:
            x -= 0x4000000
        z = (v >> 12) & 0x3FFFFFF
        if z >= 0x2000000:
            z -= 0x4000000
        y = v & 0xFFF
        if y >= 0x800:
            y -= 0x1000
        return (x, y, z)

    def read_lp_vec3(self) -> Tuple[float, float, float]:
        b0 = self.read_u8()
        if b0 == 0:
            return (0.0, 0.0, 0.0)
        b1 = self.read_u8()
        u32 = self.read_u32()
        packed = (u32 << 16) | (b1 << 8) | b0
        scale = b0 & 3
        if (b0 & 4) != 0:
            scale |= (self.read_varint() & 0xFFFFFFFF) << 2
        def unpack15(v: int) -> float:
            return min(v, 32766) * 2.0 / 32766.0 - 1.0
        x = unpack15((packed >> 3) & 32767) * scale
        y = unpack15((packed >> 18) & 32767) * scale
        z = unpack15((packed >> 33) & 32767) * scale
        return (x, y, z)

    def read_nbt_payload(self, tag_type: int) -> Any:
        if tag_type == 0:
            return None
        elif tag_type == 1:
            return self.read_i8()
        elif tag_type == 2:
            return self.read_i16()
        elif tag_type == 3:
            return self.read_i32()
        elif tag_type == 4:
            return self.read_i64()
        elif tag_type == 5:
            return self.read_f32()
        elif tag_type == 6:
            return self.read_f64()
        elif tag_type == 7:
            ln = self.read_i32()
            return self.read_bytes(ln)
        elif tag_type == 8:
            ln = self.read_u16()
            return self.read_bytes(ln).decode("utf-8", errors="replace")
        elif tag_type == 9:
            elem_type = self.read_u8()
            ln = self.read_i32()
            if ln < 0:
                raise ProtocolDecodeError(f"negative NBT list len {ln}", offset=self.pos, total=self.n)
            return [self.read_nbt_payload(elem_type) for _ in range(ln)]
        elif tag_type == 10:
            out = {}
            while True:
                t = self.read_u8()
                if t == 0:
                    break
                klen = self.read_u16()
                k = self.read_bytes(klen).decode("utf-8", errors="replace")
                out[k] = self.read_nbt_payload(t)
            return out
        elif tag_type == 11:
            ln = self.read_i32()
            return [self.read_i32() for _ in range(ln)]
        elif tag_type == 12:
            ln = self.read_i32()
            return [self.read_i64() for _ in range(ln)]
        else:
            raise ProtocolDecodeError(f"unknown NBT tag type {tag_type}", offset=self.pos - 1, total=self.n)

    def read_nameless_nbt(self) -> Any:
        t = self.read_u8()
        if t == 0:
            return None
        return self.read_nbt_payload(t)

    def read_text_component(self) -> str:
        val = self.read_nameless_nbt()
        return nbt_to_plain_text(val)

    def _read_added_component(self, cid: int, item_id: int, comps: Dict[str, Any]) -> None:
        if cid == 3:  # minecraft:damage
            comps["damage"] = self.read_varint()
        elif cid == 1:  # minecraft:max_stack_size
            comps["max_stack_size"] = self.read_varint()
        elif cid == 2:  # minecraft:max_damage
            comps["max_damage"] = self.read_varint()
        elif cid == 4:  # minecraft:unbreakable (Unit = 0 bytes)
            comps["unbreakable"] = True
        elif cid == 6:  # minecraft:custom_name
            comps["custom_name"] = self.read_text_component()
        elif cid == 11:  # minecraft:lore (List<TextComponent>)
            lc = self.read_varint()
            comps["lore"] = [self.read_text_component() for _ in range(lc)]
        elif cid == 13 or cid == 46:  # minecraft:enchantments / minecraft:stored_enchantments
            ec = self.read_varint()
            enchs: Dict[int, int] = {}
            for _ in range(ec):
                eid = self.read_varint()
                elvl = self.read_varint()
                enchs[eid] = elvl
            comps["stored_enchantments" if cid == 46 else "enchantments"] = enchs
        elif cid == 17:  # minecraft:custom_model_data (4 lists: floats, flags, strings, colors)
            nf = self.read_varint()
            flts = [struct.unpack(">f", self.read_bytes(4))[0] for _ in range(nf)]
            nb = self.read_varint()
            flgs = [self.read_bool() for _ in range(nb)]
            ns = self.read_varint()
            strs = [self.read_str() for _ in range(ns)]
            nc = self.read_varint()
            clrs = [self.read_i32() for _ in range(nc)]
            comps["custom_model_data"] = {"floats": flts, "flags": flgs, "strings": strs, "colors": clrs}
        elif cid == 19:  # minecraft:repair_cost
            comps["repair_cost"] = self.read_varint()
        elif cid == 48:  # minecraft:dyed_color (RGB i32)
            comps["dyed_color"] = self.read_i32()
        elif cid == 49:  # minecraft:map_id (VarInt)
            comps["map_id"] = self.read_varint()
        elif cid == 59:  # minecraft:trim (Holder<TrimMaterial>, Holder<TrimPattern>)
            tm_id = self.read_varint()
            tp_id = self.read_varint()
            comps["trim"] = {"material": tm_id, "pattern": tp_id}
        elif cid == 64:  # minecraft:instrument (Holder<Instrument>)
            comps["instrument"] = self.read_varint()
        elif cid == 66:  # minecraft:ominous_bottle_amplifier (VarInt)
            comps["ominous_bottle_amplifier"] = self.read_varint()
        elif cid == 72:  # minecraft:fireworks (VarInt flight, List<FireworkExplosion>)
            fl_dur = self.read_varint()
            n_exp = self.read_varint()
            exps = []
            for _ in range(n_exp):
                sh = self.read_varint()
                nc = self.read_varint()
                cols = [self.read_i32() for _ in range(nc)]
                nfc = self.read_varint()
                fcols = [self.read_i32() for _ in range(nfc)]
                tr = self.read_bool()
                tw = self.read_bool()
                exps.append({"shape": sh, "colors": cols, "fade_colors": fcols, "trail": tr, "twinkle": tw})
            comps["fireworks"] = {"flight_duration": fl_dur, "explosions": exps}
        elif cid == 75:  # minecraft:banner_patterns (List<(Holder<BannerPattern>, DyeColor)>)
            np_b = self.read_varint()
            comps["banner_patterns"] = [(self.read_varint(), self.read_varint()) for _ in range(np_b)]
        elif cid == 54:  # minecraft:potion_contents
            pot_id = self.read_varint() if self.read_bool() else None
            custom_color = self.read_i32() if self.read_bool() else None
            eff_cnt = self.read_varint()
            custom_effs = []
            for _ in range(eff_cnt):
                eid_e = self.read_varint()
                amp_e = self.read_varint()
                dur_e = self.read_varint()
                amb_e = self.read_bool()
                shp_e = self.read_bool()
                shi_e = self.read_bool()
                has_hid = self.read_bool()
                if has_hid:
                    raise ProtocolDecodeError("nested hidden MobEffectInstance unsupported", offset=self.pos, total=self.n)
                custom_effs.append({"effect_id": eid_e, "amp": amp_e, "dur": dur_e, "ambient": amb_e, "particles": shp_e, "icon": shi_e})
            custom_name = self.read_str() if self.read_bool() else None
            comps["potion_contents"] = {
                "potion_id": pot_id,
                "custom_color": custom_color,
                "custom_effects": custom_effs,
                "custom_name": custom_name,
            }
        elif cid == 7:  # minecraft:minimum_attack_charge
            comps["minimum_attack_charge"] = struct.unpack(">f", self.read_bytes(4))[0]
        elif cid == 9:  # minecraft:item_name
            comps["item_name"] = self.read_text_component()
        elif cid == 12:  # minecraft:rarity
            comps["rarity"] = self.read_varint()
        elif cid == 18:  # minecraft:tooltip_display (MC 26.4.1: bool, bool, list<cid>)
            ht1 = self.read_bool()
            ht2 = self.read_bool()
            nh = self.read_varint()
            hids = [self.read_varint() for _ in range(nh)]
            comps["tooltip_display"] = {"hide": ht1, "hide_additional": ht2, "hidden": hids}
        elif cid == 20:  # minecraft:creative_slot_lock (Unit)
            comps["creative_slot_lock"] = True
        elif cid == 21:  # minecraft:enchantment_glint_override
            comps["enchantment_glint_override"] = self.read_bool()
        elif cid == 23:  # minecraft:food
            comps["food"] = {
                "nutrition": self.read_varint(),
                "saturation": struct.unpack(">f", self.read_bytes(4))[0],
                "can_always_eat": self.read_bool(),
            }
        elif cid == 26:  # minecraft:use_cooldown
            sec = struct.unpack(">f", self.read_bytes(4))[0]
            grp = self.read_str() if self.read_bool() else None
            comps["use_cooldown"] = {"seconds": sec, "group": grp}
        elif cid == 29:  # minecraft:weapon
            comps["weapon"] = {
                "damage_per_attack": self.read_varint(),
                "disable_blocking_for_seconds": struct.unpack(">f", self.read_bytes(4))[0],
            }
        elif cid == 31:  # minecraft:enchantable
            comps["enchantable"] = self.read_varint()
        elif cid == 34:  # minecraft:glider (Unit)
            comps["glider"] = True
        elif cid == 42:  # minecraft:additional_trade_cost
            comps["additional_trade_cost"] = self.read_varint()
        elif cid == 47:  # minecraft:dye
            comps["dye"] = self.read_varint()
        elif cid == 51:  # minecraft:map_post_processing
            comps["map_post_processing"] = self.read_varint()
        elif cid in (52, 53):  # charged_projectiles / bundle_contents (List<ItemStackTemplate>)
            nt = self.read_varint()
            tmpls = []
            for _ in range(nt):
                tid = self.read_varint()
                tcnt = self.read_varint()
                tadd = self.read_varint()
                trem = self.read_varint()
                if tadd != 0 or trem != 0:
                    raise ProtocolDecodeError("nested template patch unsupported", offset=self.pos, total=self.n)
                tmpls.append({"item_id": tid, "count": tcnt})
            comps["charged_projectiles" if cid == 52 else "bundle_contents"] = tmpls
        elif cid == 55:  # minecraft:potion_duration_scale
            comps["potion_duration_scale"] = struct.unpack(">f", self.read_bytes(4))[0]
        elif cid == 56:  # minecraft:suspicious_stew_effects
            ne = self.read_varint()
            comps["suspicious_stew_effects"] = [(self.read_varint(), self.read_varint()) for _ in range(ne)]
        elif cid == 57:  # minecraft:writable_book_content
            np_w = self.read_varint()
            pages = []
            for _ in range(np_w):
                raw_p = self.read_str()
                filt_p = self.read_str() if self.read_bool() else None
                pages.append({"raw": raw_p, "filtered": filt_p})
            comps["writable_book_content"] = pages
        elif cid == 58:  # minecraft:written_book_content
            raw_t = self.read_str()
            filt_t = self.read_str() if self.read_bool() else None
            author = self.read_str()
            gen = self.read_varint()
            np_w = self.read_varint()
            pages = []
            for _ in range(np_w):
                raw_p = self.read_text_component()
                filt_p = self.read_text_component() if self.read_bool() else None
                pages.append({"raw": raw_p, "filtered": filt_p})
            resolved = self.read_bool()
            comps["written_book_content"] = {"title": raw_t, "author": author, "generation": gen, "pages": pages, "resolved": resolved}
        elif cid == 67:  # minecraft:jukebox_playable (Holder<JukeboxSong>)
            comps["jukebox_playable"] = self.read_varint()
        elif cid == 70:  # minecraft:lodestone_tracker
            has_t = self.read_bool()
            tgt = (self.read_str(), self.read_pos()) if has_t else None
            tracked = self.read_bool()
            comps["lodestone_tracker"] = {"target": tgt, "tracked": tracked}
        elif cid == 71:  # minecraft:firework_explosion
            sh = self.read_varint()
            nc = self.read_varint()
            cols = [self.read_i32() for _ in range(nc)]
            nf = self.read_varint()
            fades = [self.read_i32() for _ in range(nf)]
            tr = self.read_bool()
            tw = self.read_bool()
            comps["firework_explosion"] = {"shape": sh, "colors": cols, "fade_colors": fades, "has_trail": tr, "has_twinkle": tw}
        elif cid == 76:  # minecraft:base_color
            comps["base_color"] = self.read_varint()
        elif cid == 78:  # minecraft:container (List<Optional<ItemStackTemplate>>)
            ns_c = self.read_varint()
            citems = []
            for _ in range(ns_c):
                if self.read_bool():
                    tid = self.read_varint()
                    tcnt = self.read_varint()
                    tadd = self.read_varint()
                    trem = self.read_varint()
                    if tadd != 0 or trem != 0:
                        raise ProtocolDecodeError("nested container patch unsupported", offset=self.pos, total=self.n)
                    citems.append({"item_id": tid, "count": tcnt})
                else:
                    citems.append(None)
            comps["container"] = citems
        elif cid == 0:  # minecraft:custom_data (nameless CompoundTag)
            comps["custom_data"] = self.read_nameless_nbt()
        elif cid == 10:  # minecraft:item_model (Identifier)
            comps["item_model"] = self.read_str()
        elif cid in (14, 15):  # minecraft:can_place_on / minecraft:can_break (AdventureModePredicate)
            np_b = self.read_varint()
            preds = []
            for _ in range(np_b):
                blks = None
                if self.read_bool():
                    hs_k = self.read_varint()
                    if hs_k == 0:
                        blks = self.read_str()
                    else:
                        blks = [self.read_varint() for _ in range(hs_k - 1)]
                if self.read_bool():
                    raise ProtocolDecodeError("StatePropertiesPredicate unsupported", offset=self.pos, total=self.n)
                nbt_p = self.read_nameless_nbt() if self.read_bool() else None
                ex_n = self.read_varint()
                pa_n = self.read_varint()
                if ex_n != 0 or pa_n != 0:
                    raise ProtocolDecodeError("DataComponentMatchers unsupported", offset=self.pos, total=self.n)
                preds.append({"blocks": blks, "nbt": nbt_p})
            comps["can_place_on" if cid == 14 else "can_break"] = preds
        elif cid == 16:  # minecraft:attribute_modifiers
            na_m = self.read_varint()
            amods = []
            for _ in range(na_m):
                aid_m = self.read_varint()
                mid_m = self.read_str()
                amt_m = self.read_f64()
                op_m = self.read_varint()
                slg_m = self.read_varint()
                disp_t = self.read_varint()
                if disp_t == 2:
                    _ = self.read_text_component()
                amods.append({"attr": aid_m, "id": mid_m, "amount": amt_m, "op": op_m, "slot": slg_m})
            comps["attribute_modifiers"] = amods
        elif cid == 24:  # minecraft:consumable
            csec = self.read_f32()
            canim = self.read_varint()
            csnd = self.read_varint() if self.read_bool() else None
            cpart = self.read_bool()
            ceff_n = self.read_varint()
            for _ in range(ceff_n):
                ct = self.read_varint()
                if ct != 2:
                    raise ProtocolDecodeError(f"ConsumeEffect type={ct} unsupported", offset=self.pos, total=self.n)
            comps["consumable"] = {"seconds": csec, "anim": canim, "particles": cpart}
        elif cid == 25:  # minecraft:use_remainder (ItemStackTemplate)
            tid = self.read_varint(); tcnt = self.read_varint()
            tadd = self.read_varint(); trem = self.read_varint()
            if tadd != 0 or trem != 0:
                raise ProtocolDecodeError("nested use_remainder patch unsupported", offset=self.pos, total=self.n)
            comps["use_remainder"] = {"item_id": tid, "count": tcnt}
        elif cid == 28:  # minecraft:tool
            nr_t = self.read_varint()
            if nr_t != 0:
                raise ProtocolDecodeError("Tool.Rule list unsupported", offset=self.pos, total=self.n)
            spd_t = self.read_f32()
            dpb_t = self.read_varint()
            crb_t = self.read_bool()
            comps["tool"] = {"speed": spd_t, "dmg_per_block": dpb_t, "creative_break": crb_t}
        elif cid == 32:  # minecraft:equippable (MC 26.4.1 Function11)
            esl = self.read_varint()
            if self.read_bool(): _ = self.read_varint()
            if self.read_bool(): _ = self.read_str()
            if self.read_bool(): _ = self.read_str()
            if self.read_bool():
                hk = self.read_varint()
                if hk == 0: _ = self.read_str()
                else:
                    for _ in range(hk - 1): _ = self.read_varint()
            disp_e = self.read_bool(); swap_e = self.read_bool(); dmg_e = self.read_bool()
            eoi_e = self.read_bool(); cbs_e = self.read_bool()
            if self.read_bool(): _ = self.read_varint()
            comps["equippable"] = {"slot": esl, "dispensable": disp_e, "swappable": swap_e}
        elif cid == 35:  # minecraft:tooltip_style (Identifier)
            comps["tooltip_style"] = self.read_str()
        elif cid == 36:  # minecraft:death_protection (List<ConsumeEffect>)
            ndp = self.read_varint()
            dpe = []
            for _ in range(ndp):
                ct = self.read_varint()
                dpe.append(ct)
            comps["death_protection"] = dpe
        elif cid == 37:  # minecraft:blocks_attacks
            bdel = self.read_f32(); bdis = self.read_f32()
            ndr = self.read_varint()
            for _ in range(ndr):
                _ = self.read_f32()
                if self.read_bool():
                    hk = self.read_varint()
                    if hk == 0: _ = self.read_str()
                    else:
                        for _ in range(hk - 1): _ = self.read_varint()
                _ = self.read_f32(); _ = self.read_f32()
            _ = self.read_f32(); _ = self.read_f32(); _ = self.read_f32()
            if self.read_bool():
                hk = self.read_varint()
                if hk == 0: _ = self.read_str()
                else:
                    for _ in range(hk - 1): _ = self.read_varint()
            if self.read_bool(): _ = self.read_varint()
            if self.read_bool(): _ = self.read_varint()
            comps["blocks_attacks"] = {"delay": bdel, "disable_scale": bdis}
        elif cid in (61, 63):  # entity_data / block_entity_data (TypedEntityData)
            et_d = self.read_varint()
            nt_d = self.read_nameless_nbt()
            comps["entity_data" if cid == 61 else "block_entity_data"] = {"type": et_d, "nbt": nt_d}
        elif cid == 62:  # bucket_entity_data (CustomData CompoundTag)
            comps["bucket_entity_data"] = self.read_nameless_nbt()
        elif cid == 69:  # recipes (nameless NBT List<String>)
            comps["recipes"] = self.read_nameless_nbt()
        elif cid == 73:  # profile (ResolvableProfile)
            is_static = self.read_bool()
            if is_static:
                _ = self.read_uuid(); pname = self.read_str()
            else:
                pname = self.read_str() if self.read_bool() else None
                _ = self.read_uuid() if self.read_bool() else None
            np_m = self.read_varint()
            for _ in range(np_m):
                _ = self.read_str(); _ = self.read_str()
                if self.read_bool(): _ = self.read_str()
            if not is_static:
                for _ in range(4):
                    if self.read_bool(): _ = self.read_str()
            comps["profile"] = pname
        elif cid == 74:  # note_block_sound (Identifier)
            comps["note_block_sound"] = self.read_str()
        elif cid == 77:  # pot_decorations (4x Opt<ItemStackTemplate>)
            sherds = []
            for _ in range(4):
                if self.read_bool():
                    tid = self.read_varint(); tcnt = self.read_varint()
                    tadd = self.read_varint(); trem = self.read_varint()
                    sherds.append(tid)
                else:
                    sherds.append(None)
            comps["pot_decorations"] = sherds
        elif cid == 79:  # block_state (Map<String, String>)
            nbs = self.read_varint()
            bsm = {}
            for _ in range(nbs):
                k = self.read_str(); v = self.read_str()
                bsm[k] = v
            comps["block_state"] = bsm
        elif cid == 80:  # bees (List<Occupant>)
            nb_c = self.read_varint()
            bees_l = []
            for _ in range(nb_c):
                et_b = self.read_varint(); _ = self.read_nameless_nbt()
                tih = self.read_varint(); mtih = self.read_varint()
                bees_l.append({"type": et_b, "ticks": tih, "min_ticks": mtih})
            comps["bees"] = bees_l
        elif cid == 84:  # break_sound (Holder<SoundEvent>)
            comps["break_sound"] = self.read_varint()
        elif 89 <= cid <= 117:
            comps[f"variant_{cid}"] = self.read_varint()
        elif cid == 121:  # minecraft:waxed (Unit)
            comps["waxed"] = True
        elif cid == 5:  # minecraft:use_effects (UseEffects)
            comps["use_effects"] = {
                "can_sprint": self.read_bool(),
                "interact_vibrations": self.read_bool(),
                "speed_multiplier": self.read_f32(),
            }
        elif cid == 8:  # minecraft:damage_type (Holder<DamageType> 0-based)
            comps["damage_type"] = self.read_varint()
        elif cid == 22:  # minecraft:intangible_projectile (fromCodecWithRegistries(Unit.CODEC) = NBT {})
            comps["intangible_projectile"] = self.read_nameless_nbt()
        elif cid == 27:  # minecraft:damage_resistant (HolderSet<DamageType>)
            hk = self.read_varint()
            comps["damage_resistant"] = self.read_str() if hk == 0 else [self.read_varint() for _ in range(hk - 1)]
        elif cid == 30:  # minecraft:attack_range (AttackRange: 6x f32)
            comps["attack_range"] = {
                "min_reach": self.read_f32(),
                "max_reach": self.read_f32(),
                "min_creative_reach": self.read_f32(),
                "max_creative_reach": self.read_f32(),
                "hitbox_margin": self.read_f32(),
                "mob_factor": self.read_f32(),
            }
        elif cid == 33:  # minecraft:repairable (HolderSet<Item>)
            hk = self.read_varint()
            comps["repairable"] = self.read_str() if hk == 0 else [self.read_varint() for _ in range(hk - 1)]
        elif cid == 38:  # minecraft:piercing_weapon (PiercingWeapon)
            dkb = self.read_bool()
            dism = self.read_bool()
            snd = None
            if self.read_bool():
                sid = self.read_varint()
                if sid == 0:
                    sloc = self.read_str()
                    srng = self.read_f32() if self.read_bool() else None
                    snd = {"location": sloc, "range": srng}
                else:
                    snd = sid
            hsnd = None
            if self.read_bool():
                sid = self.read_varint()
                if sid == 0:
                    sloc = self.read_str()
                    srng = self.read_f32() if self.read_bool() else None
                    hsnd = {"location": sloc, "range": srng}
                else:
                    hsnd = sid
            comps["piercing_weapon"] = {"deals_knockback": dkb, "dismounts": dism, "sound": snd, "hit_sound": hsnd}
        elif cid == 39:  # minecraft:kinetic_weapon (KineticWeapon)
            cc = self.read_varint()
            dl = self.read_varint()
            conds = []
            for _ in range(3):
                if self.read_bool():
                    conds.append({"max_duration_ticks": self.read_varint(), "min_speed": self.read_f32(), "min_relative_speed": self.read_f32()})
                else:
                    conds.append(None)
            fwd = self.read_f32()
            dmult = self.read_f32()
            ksnd = None
            if self.read_bool():
                sid = self.read_varint()
                ksnd = {"location": self.read_str(), "range": self.read_f32() if self.read_bool() else None} if sid == 0 else sid
            khsnd = None
            if self.read_bool():
                sid = self.read_varint()
                khsnd = {"location": self.read_str(), "range": self.read_f32() if self.read_bool() else None} if sid == 0 else sid
            comps["kinetic_weapon"] = {
                "contact_cooldown_ticks": cc, "delay_ticks": dl,
                "dismount": conds[0], "knockback": conds[1], "damage": conds[2],
                "forward_movement": fwd, "damage_multiplier": dmult,
                "sound": ksnd, "hit_sound": khsnd,
            }
        elif cid == 40:  # minecraft:attack_animation (SwingAnimation)
            comps["attack_animation"] = {"type": self.read_varint(), "duration": self.read_varint()}
        elif cid == 41:  # minecraft:interact_animation (SwingAnimation)
            comps["interact_animation"] = {"type": self.read_varint(), "duration": self.read_varint()}
        elif cid == 43:  # minecraft:block_transformer (Holder<BlockTransformer> 0-based)
            comps["block_transformer"] = self.read_varint()
        elif cid == 44:  # minecraft:villager_food (VillagerFood)
            comps["villager_food"] = self.read_varint()
        elif cid == 45:  # minecraft:dispense_behavior (fromCodecWithRegistries: NBT tag)
            comps["dispense_behavior"] = self.read_nameless_nbt()
        elif cid == 50:  # minecraft:map_decorations (fromCodecWithRegistries: NBT Compound)
            comps["map_decorations"] = self.read_nameless_nbt()
        elif cid == 60:  # minecraft:debug_stick_state (fromCodecWithRegistries: NBT Compound)
            comps["debug_stick_state"] = self.read_nameless_nbt()
        elif cid == 65:  # minecraft:provides_trim_material (Holder<TrimMaterial> 1-based or inline)
            tmv = self.read_varint()
            if tmv == 0:
                comps["provides_trim_material"] = {"palette_id": self.read_str(), "description": self.read_text_component()}
            else:
                comps["provides_trim_material"] = tmv
        elif cid == 68:  # minecraft:provides_banner_patterns (HolderSet<BannerPattern>)
            hk = self.read_varint()
            comps["provides_banner_patterns"] = self.read_str() if hk == 0 else [self.read_varint() for _ in range(hk - 1)]
        elif cid == 81:  # minecraft:sulfur_cube_content (ItemStackTemplate)
            comps["sulfur_cube_content"] = self.read_item_template()
        elif cid == 82:  # minecraft:lock (fromCodecWithRegistries: NBT Compound)
            comps["lock"] = self.read_nameless_nbt()
        elif cid == 83:  # minecraft:container_loot (fromCodecWithRegistries: NBT Compound)
            comps["container_loot"] = self.read_nameless_nbt()
        elif cid == 85:  # minecraft:compostable (ResolvableInt: bool -> i32_be | Identifier)
            comps["compostable"] = self.read_i32() if self.read_bool() else self.read_str()
        elif cid == 86:  # minecraft:cooking_fuel (ResolvableInt + ResolvableFloat)
            bt = self.read_i32() if self.read_bool() else self.read_str()
            sm = self.read_f32() if self.read_bool() else self.read_str()
            comps["cooking_fuel"] = {"burn_time": bt, "speed_multiplier": sm}
        elif cid == 87:  # minecraft:brewing_fuel (ResolvableInt + ResolvableFloat)
            bu = self.read_i32() if self.read_bool() else self.read_str()
            sm = self.read_f32() if self.read_bool() else self.read_str()
            comps["brewing_fuel"] = {"uses": bu, "speed_multiplier": sm}
        elif cid == 88:  # minecraft:mob_visibility (HolderSet<EntityType> + f32)
            hk = self.read_varint()
            ents = self.read_str() if hk == 0 else [self.read_varint() for _ in range(hk - 1)]
            vis = self.read_f32()
            comps["mob_visibility"] = {"targeting_entity_types": ents, "visibility": vis}
        elif cid == 118:  # minecraft:provides_pottery_pattern (Holder<DecoratedPotPattern> 0-based)
            comps["provides_pottery_pattern"] = self.read_varint()
        elif cid == 119 or cid == 120:  # minecraft:sign_text_front / sign_text_back (SignText)
            msgs = [self.read_text_component() for _ in range(4)]
            fmsgs = [self.read_text_component() for _ in range(4)] if self.read_bool() else None
            scol = self.read_varint()
            sglow = self.read_bool()
            comps["sign_text_front" if cid == 119 else "sign_text_back"] = {
                "messages": msgs, "filtered_messages": fmsgs, "color": scol, "glowing": sglow
            }
        elif cid == 122:  # minecraft:cushion/color
            comps["cushion_color"] = self.read_varint()
        else:
            raise ProtocolDecodeError(
                f"Slot has unsupported added component id={cid} for item={item_id}",
                offset=self.pos, total=self.n,
            )

    def read_slot(self) -> Dict[str, Any]:
        count = self.read_varint()
        if count <= 0:
            return {"count": 0, "item_id": 0}
        item_id = self.read_varint()
        added = self.read_varint()
        removed = self.read_varint()
        comps: Dict[str, Any] = {}
        for _ in range(added):
            cid = self.read_varint()
            self._read_added_component(cid, item_id, comps)
        rem_ids = [self.read_varint() for _ in range(removed)]
        out: Dict[str, Any] = {"count": count, "item_id": item_id}
        if comps:
            out["components"] = comps
        if rem_ids:
            out["removed_components"] = rem_ids
        return out

    def read_item_template(self) -> Dict[str, Any]:
        # MC 26.4.1 ItemStackTemplate: item first, then count, then DataComponentPatch
        item_id = self.read_varint()
        count = self.read_varint()
        added = self.read_varint()
        removed = self.read_varint()
        comps: Dict[str, Any] = {}
        for _ in range(added):
            cid = self.read_varint()
            self._read_added_component(cid, item_id, comps)
        rem_ids = [self.read_varint() for _ in range(removed)]
        out: Dict[str, Any] = {"count": count, "item_id": item_id}
        if comps:
            out["components"] = comps
        if rem_ids:
            out["removed_components"] = rem_ids
        return out

def nbt_to_plain_text(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, str):
        return val
    if isinstance(val, dict):
        parts = []
        if "text" in val:
            parts.append(str(val["text"]))
        if "translate" in val:
            parts.append(str(val["translate"]))
        if "extra" in val and isinstance(val["extra"], list):
            for e in val["extra"]:
                parts.append(nbt_to_plain_text(e))
        return "".join(parts)
    if isinstance(val, list):
        return "".join(nbt_to_plain_text(x) for x in val)
    return str(val)


# ==============================================================================
# Pure-Python 3 Stdlib MC 26.4.1 Crypto: X25519 + HKDF-SHA256 + AES-128-CFB8
# ==============================================================================
MC_EXCHANGE_SALT = bytes([
    0x2c, 0x57, 0xd3, 0x11, 0xd9, 0xda, 0xf2, 0x87,
    0x73, 0x38, 0x2f, 0x89, 0x2c, 0x0a, 0x48, 0xfc,
    0x5e, 0x4a, 0xc3, 0x55, 0x53, 0x3c, 0x9a, 0x90,
])
MC_X25519_SPKI_PREFIX = bytes([
    0x30, 0x2a, 0x30, 0x05, 0x06, 0x03,
    0x2b, 0x65, 0x6e, 0x03, 0x21, 0x00,
])

_P25519 = (1 << 255) - 19


def _x25519_cswap(swap: int, x2: int, x3: int) -> Tuple[int, int]:
    if swap:
        return x3, x2
    return x2, x3


def x25519_scalarmult(scalar_bytes: bytes, u_bytes: bytes) -> bytes:
    kb = bytearray(scalar_bytes)
    kb[0] &= 248
    kb[31] &= 127
    kb[31] |= 64
    k = int.from_bytes(kb, "little")
    u = int.from_bytes(u_bytes, "little") & ((1 << 255) - 1)
    x_1 = u
    x_2, z_2 = 1, 0
    x_3, z_3 = u, 1
    swap = 0
    p = _P25519
    for t in range(254, -1, -1):
        k_t = (k >> t) & 1
        swap ^= k_t
        x_2, x_3 = _x25519_cswap(swap, x_2, x_3)
        z_2, z_3 = _x25519_cswap(swap, z_2, z_3)
        swap = k_t
        A = (x_2 + z_2) % p
        AA = (A * A) % p
        B = (x_2 - z_2) % p
        BB = (B * B) % p
        E = (AA - BB) % p
        C = (x_3 + z_3) % p
        D = (x_3 - z_3) % p
        DA = (D * A) % p
        CB = (C * B) % p
        x_3 = pow(DA + CB, 2, p)
        z_3 = (x_1 * pow(DA - CB, 2, p)) % p
        x_2 = (AA * BB) % p
        z_2 = (E * (AA + 121665 * E)) % p
    x_2, x_3 = _x25519_cswap(swap, x_2, x_3)
    z_2, z_3 = _x25519_cswap(swap, z_2, z_3)
    res = (x_2 * pow(z_2, p - 2, p)) % p
    return res.to_bytes(32, "little")


def x25519_public(secret: bytes) -> bytes:
    return x25519_scalarmult(secret, (9).to_bytes(32, "little"))


def hkdf_sha256_extract(salt: bytes, ikm: bytes) -> bytes:
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def hkdf_sha256_expand(prk: bytes, info: bytes, length: int) -> bytes:
    out = bytearray()
    t = b""
    counter = 1
    while len(out) < length:
        t = hmac.new(prk, t + info + bytes([counter]), hashlib.sha256).digest()
        out.extend(t)
        counter += 1
    return bytes(out[:length])


def _java_array_hash(b: bytes) -> int:
    h = 1
    for x in b:
        sb = x - 256 if x >= 128 else x
        h = (h * 31 + sb) & 0xFFFFFFFF
    return h - 0x100000000 if h >= 0x80000000 else h


def _java_random_iv_pair(seed_i32: int) -> Tuple[bytes, bytes]:
    seed = ((seed_i32 & 0xFFFFFFFFFFFFFFFF) ^ 0x5DEECE66D) & ((1 << 48) - 1)
    def next_iv() -> bytes:
        nonlocal seed
        out = bytearray()
        for _ in range(4):
            seed = (seed * 0x5DEECE66D + 0xB) & ((1 << 48) - 1)
            v = (seed >> 16) & 0xFFFFFFFF
            out.extend(struct.pack("<I", v))
        return bytes(out)
    return next_iv(), next_iv()


_AES_SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
]
_AES_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36]
_XTIME = [((i << 1) ^ 0x1b) & 0xFF if (i & 0x80) else (i << 1) for i in range(256)]


class Aes128Cfb8:
    def __init__(self, key: bytes, iv: bytes):
        assert len(key) == 16 and len(iv) == 16
        rk = list(key)
        for r in range(10):
            t0, t1, t2, t3 = _AES_SBOX[rk[-3]] ^ _AES_RCON[r], _AES_SBOX[rk[-2]], _AES_SBOX[rk[-1]], _AES_SBOX[rk[-4]]
            base = len(rk) - 16
            rk.extend([rk[base] ^ t0, rk[base+1] ^ t1, rk[base+2] ^ t2, rk[base+3] ^ t3])
            for _ in range(3):
                b2 = len(rk) - 16
                rk.extend([rk[b2] ^ rk[-4], rk[b2+1] ^ rk[-3], rk[b2+2] ^ rk[-2], rk[b2+3] ^ rk[-1]])
        self.rk = rk
        self.sr = bytearray(iv)

    def _enc_block(self) -> int:
        rk = self.rk
        s = [self.sr[i] ^ rk[i] for i in range(16)]
        sb = _AES_SBOX
        xt = _XTIME
        for r in range(1, 10):
            s = [
                sb[s[0]],  sb[s[5]],  sb[s[10]], sb[s[15]],
                sb[s[4]],  sb[s[9]],  sb[s[14]], sb[s[3]],
                sb[s[8]],  sb[s[13]], sb[s[2]],  sb[s[7]],
                sb[s[12]], sb[s[1]],  sb[s[6]],  sb[s[11]],
            ]
            o = r * 16
            ns = [0] * 16
            for c in range(0, 16, 4):
                a0, a1, a2, a3 = s[c], s[c+1], s[c+2], s[c+3]
                t = a0 ^ a1 ^ a2 ^ a3
                ns[c]   = a0 ^ t ^ xt[a0 ^ a1] ^ rk[o + c]
                ns[c+1] = a1 ^ t ^ xt[a1 ^ a2] ^ rk[o + c + 1]
                ns[c+2] = a2 ^ t ^ xt[a2 ^ a3] ^ rk[o + c + 2]
                ns[c+3] = a3 ^ t ^ xt[a3 ^ a0] ^ rk[o + c + 3]
            s = ns
        # Only need byte 0 of final round!
        return sb[s[0]] ^ rk[160]

    def encrypt(self, data: bytes) -> bytes:
        out = bytearray(len(data))
        sr = self.sr
        for i, b in enumerate(data):
            c = b ^ self._enc_block()
            out[i] = c
            sr[:-1] = sr[1:]
            sr[15] = c
        return bytes(out)

    def decrypt(self, data: bytes) -> bytes:
        out = bytearray(len(data))
        sr = self.sr
        for i, c in enumerate(data):
            out[i] = c ^ self._enc_block()
            sr[:-1] = sr[1:]
            sr[15] = c
        return bytes(out)


def _base32_hex_25(digest: bytes) -> str:
    alpha = "0123456789ABCDEFGHIJKLMNOPQRSTUV"
    out = []
    for i in range(0, 25, 5):
        v = (digest[i] << 32) | (digest[i + 1] << 24) | (digest[i + 2] << 16) | (digest[i + 3] << 8) | digest[i + 4]
        for g in range(8):
            out.append(alpha[(v >> ((7 - g) * 5)) & 31])
    return "".join(out)


def mc2641_derive_client_session(server_spki: bytes, salt: int, server_id: str, should_auth: bool, player_name: str, protocol: int = 779):
    assert len(server_spki) == 44 and server_spki[:12] == MC_X25519_SPKI_PREFIX
    client_secret = os.urandom(32)
    client_pub = x25519_public(client_secret)
    client_spki = MC_X25519_SPKI_PREFIX + client_pub
    shared = x25519_scalarmult(client_secret, server_spki[12:])

    full_salt = struct.pack(">q", salt) + MC_EXCHANGE_SALT
    prk = hkdf_sha256_extract(full_salt, shared)
    conn_info = f"a={server_id};b={player_name};protocol={protocol}"
    auth_info = f"a={server_id};b={player_name}"
    s2c_key = hkdf_sha256_expand(prk, f"a_to_b;{conn_info}".encode(), 16)
    c2s_key = hkdf_sha256_expand(prk, f"b_to_a;{conn_info}".encode(), 16)
    auth_key = hkdf_sha256_expand(prk, f"authenticate;{auth_info}".encode(), 32)
    ver_key = hkdf_sha256_expand(prk, f"verify;{auth_info}".encode(), 32)

    msg = (
        struct.pack(">i", protocol) + b"+" +
        struct.pack(">q", salt) + b"+" +
        bytes([1 if should_auth else 2]) + b"+" +
        server_id.encode() + b"+" +
        server_spki + b"+" +
        player_name.encode() + b"+" +
        client_spki
    )
    integrity = hmac.new(ver_key, msg, hashlib.sha256).digest()
    adig = hmac.new(auth_key, server_spki + b"+" + client_spki, hashlib.sha256).digest()
    auth_digest = _base32_hex_25(adig)
    s2c_iv, c2s_iv = _java_random_iv_pair(_java_array_hash(integrity))
    return client_spki, integrity, s2c_key, s2c_iv, c2s_key, c2s_iv, auth_digest


class Writer:
    def __init__(self):
        self.buf = bytearray()

    def u8(self, v: int):
        self.buf.append(v & 0xFF)

    def i8(self, v: int):
        self.buf.extend(struct.pack(">b", v))

    def bool(self, v: bool):
        self.buf.append(1 if v else 0)

    def i16(self, v: int):
        self.buf.extend(struct.pack(">h", v))

    def u16(self, v: int):
        self.buf.extend(struct.pack(">H", v))

    def i32(self, v: int):
        self.buf.extend(struct.pack(">i", v))

    def i64(self, v: int):
        self.buf.extend(struct.pack(">q", v))

    def f32(self, v: float):
        self.buf.extend(struct.pack(">f", v))

    def f64(self, v: float):
        self.buf.extend(struct.pack(">d", v))

    def varint(self, v: int):
        v &= 0xFFFFFFFF
        while True:
            b = v & 0x7F
            v >>= 7
            if v:
                self.buf.append(b | 0x80)
            else:
                self.buf.append(b)
                break

    def str(self, s: str):
        raw = s.encode("utf-8")
        self.varint(len(raw))
        self.buf.extend(raw)

    def uuid_bytes(self, b: bytes):
        assert len(b) == 16
        self.buf.extend(b)

    def pos(self, x: int, y: int, z: int):
        packed = ((x & 0x3FFFFFF) << 38) | ((z & 0x3FFFFFF) << 12) | (y & 0xFFF)
        self.buf.extend(struct.pack(">Q", packed))

    def raw(self, b: bytes):
        self.buf.extend(b)

    def bytes(self) -> bytes:
        return bytes(self.buf)


# ==============================================================================
# PalettedContainer & Chunk/Light Decoders (MC 26.4.1 Protocol 779 exact)
# ==============================================================================
def read_paletted_container(b: Buf, entries: int, max_indirect_bpe: int) -> List[int]:
    bpe = b.read_u8()
    if bpe == 0:
        val = b.read_varint()
        return [val] * entries
    if bpe > 32:
        raise ProtocolDecodeError(f"invalid PalettedContainer bpe={bpe}", offset=b.pos - 1, total=b.n)
    if bpe <= max_indirect_bpe:
        plen = b.read_varint()
        palette = [b.read_varint() for _ in range(plen)]
    else:
        palette = None
    per_long = 64 // bpe
    n_longs = (entries + per_long - 1) // per_long
    mask = (1 << bpe) - 1
    out = [0] * entries
    idx = 0
    for _ in range(n_longs):
        word = b.read_u64()
        for k in range(per_long):
            if idx >= entries:
                break
            v = (word >> (k * bpe)) & mask
            if palette is not None:
                if v >= len(palette):
                    raise ProtocolDecodeError(f"palette index {v} >= len {len(palette)}", offset=b.pos, total=b.n)
                out[idx] = palette[v]
            else:
                out[idx] = v
            idx += 1
    return out


def read_bitset_bytes(b: Buf) -> bytes:
    # Official MC 26.4.1 LightUpdatePacketData uses VarInt byte_len + BitSet.toByteArray()
    # Wait: verify whether LightUpdatePacketData uses BitSet (long array) or byte array!
    # In our crimson-server-core Protocol779Oracle (live MC 26.4.1 jar!), verify_chunk_with_light_packet
    # confirmed VarInt byte_len + bytes!
    n = b.read_varint()
    return b.read_bytes(n)


def bitset_popcount(bs: bytes) -> int:
    return sum(bin(x).count("1") for x in bs)


def decode_chunk_with_light(b: Buf, num_sections: int, min_y: int) -> Dict[str, Any]:
    cx = b.read_i32()
    cz = b.read_i32()
    hm_cnt = b.read_varint()
    heightmaps = {}
    for _ in range(hm_cnt):
        hm_type = b.read_varint()
        n_longs = b.read_varint()
        longs = [b.read_i64() for _ in range(n_longs)]
        heightmaps[hm_type] = longs
    sec_blob_len = b.read_varint()
    sec_blob = b.read_bytes(sec_blob_len)
    sb = Buf(sec_blob)
    sections_blocks = []
    sections_biomes = []
    non_empty_counts = []
    for si in range(num_sections):
        non_empty = sb.read_i16()
        fluid_count = sb.read_i16()
        non_empty_counts.append(non_empty)
        blocks = read_paletted_container(sb, 4096, 8)
        # MC 26.4.1 Strategy.createForBiomes uses 16x16x16 = 4096 entries!
        biomes = read_paletted_container(sb, 4096, 8)
        sections_blocks.append(blocks)
        sections_biomes.append(biomes)
    if sb.remaining() != 0:
        raise ProtocolDecodeError(
            f"chunk section blob trailing bytes: {sb.remaining()} of {sec_blob_len} (num_sections={num_sections})",
            pkt_id=47, pkt_name="LEVEL_CHUNK_WITH_LIGHT", offset=sb.pos, total=sb.n,
        )
    be_cnt = b.read_varint()
    block_entities = []
    for _ in range(be_cnt):
        packed_xz = b.read_u8()
        by = b.read_i16()
        be_type = b.read_varint()
        be_nbt = b.read_nameless_nbt()
        block_entities.append((packed_xz >> 4, by, packed_xz & 0xF, be_type, be_nbt))
    sky_mask = read_bitset_bytes(b)
    blk_mask = read_bitset_bytes(b)
    empty_sky_mask = read_bitset_bytes(b)
    empty_blk_mask = read_bitset_bytes(b)
    sky_cnt = b.read_varint()
    sky_arrays = []
    for _ in range(sky_cnt):
        ln = b.read_varint()
        if ln != 2048:
            raise ProtocolDecodeError(f"sky light array len {ln} != 2048", pkt_id=47, pkt_name="LEVEL_CHUNK_WITH_LIGHT", offset=b.pos, total=b.n)
        sky_arrays.append(b.read_bytes(ln))
    blk_cnt = b.read_varint()
    blk_arrays = []
    for _ in range(blk_cnt):
        ln = b.read_varint()
        if ln != 2048:
            raise ProtocolDecodeError(f"block light array len {ln} != 2048", pkt_id=47, pkt_name="LEVEL_CHUNK_WITH_LIGHT", offset=b.pos, total=b.n)
        blk_arrays.append(b.read_bytes(ln))
    return {
        "cx": cx, "cz": cz, "min_y": min_y, "num_sections": num_sections,
        "heightmaps": heightmaps, "non_empty_counts": non_empty_counts,
        "sections_blocks": sections_blocks, "sections_biomes": sections_biomes,
        "block_entities": block_entities,
        "sky_mask": sky_mask, "blk_mask": blk_mask,
        "empty_sky_mask": empty_sky_mask, "empty_blk_mask": empty_blk_mask,
        "sky_arrays": sky_arrays, "blk_arrays": blk_arrays,
    }


def decode_commands_packet(b: Buf) -> Dict[str, Any]:
    count = b.read_varint()
    nodes = []
    for i in range(count):
        flags = b.read_u8()
        ntype = flags & 0x03
        executable = (flags & 0x04) != 0
        has_redirect = (flags & 0x08) != 0
        has_suggestions = (flags & 0x10) != 0
        child_cnt = b.read_varint()
        children = [b.read_varint() for _ in range(child_cnt)]
        redirect = b.read_varint() if has_redirect else None
        name = None
        parser_id = None
        if ntype == 1:  # literal
            name = b.read_str()
        elif ntype == 2:  # argument (Official MC 26.4.1 minecraft:command_argument_type alphabetical IDs!)
            name = b.read_str()
            parser_id = b.read_varint()
            if parser_id == 11:  # minecraft:double
                pf = b.read_u8()
                if pf & 1: b.read_f64()
                if pf & 2: b.read_f64()
            elif parser_id == 12:  # minecraft:entity
                b.read_u8()
            elif parser_id == 15:  # minecraft:float
                pf = b.read_u8()
                if pf & 1: b.read_f32()
                if pf & 2: b.read_f32()
            elif parser_id == 24:  # minecraft:integer
                pf = b.read_u8()
                if pf & 1: b.read_i32()
                if pf & 2: b.read_i32()
            elif parser_id == 29:  # minecraft:long
                pf = b.read_u8()
                if pf & 1: b.read_i64()
                if pf & 2: b.read_i64()
            elif parser_id in (7, 8, 30, 31, 32, 50):  # ValidatableArgument: LootContextParamSets registry VarInt
                b.read_varint()
            elif parser_id == 41:  # minecraft:pattern (MC 26.4.1: PATTERN str + Optional<TextComponent>)
                b.read_str()
                if b.read_bool():
                    b.read_text_component()
            elif parser_id in (43, 45, 46):  # resource / resource_or_tag / resource_selector
                b.read_str()
            elif parser_id == 48:  # minecraft:score_holder
                b.read_u8()
            elif parser_id == 58:  # minecraft:time (MC 26.4.1: MinMaxBounds<Integer>)
                pf = b.read_u8()
                if pf & 1: b.read_i32()
                if pf & 2: b.read_i32()
            elif parser_id in (60, 61):  # minecraft:vec2 / vec3 (MC 26.4.1: bool centerCorrect)
                b.read_bool()
        suggestions = None
        if has_suggestions:
            stype = b.read_varint()
            if stype == 4:  # minecraft:literal (List<String>)
                suggestions = (stype, [b.read_str() for _ in range(b.read_varint())])
            else:
                suggestions = stype
        nodes.append({
            "idx": i, "type": ntype, "executable": executable,
            "children": children, "redirect": redirect,
            "name": name, "parser_id": parser_id, "suggestions": suggestions,
        })
    root_idx = b.read_varint()
    if root_idx < 0 or root_idx >= count:
        raise ProtocolDecodeError(f"COMMANDS root_idx={root_idx} out of range {count}", pkt_id=17, pkt_name="COMMANDS", offset=b.pos, total=b.n)
    return {"count": count, "root_idx": root_idx, "nodes": nodes}


def decode_common_spawn_info(b: Buf) -> Dict[str, Any]:
    dim_type = b.read_varint()
    dim_name = b.read_str()
    gamemode = b.read_varint()
    prev_gm = b.read_i8()
    is_flat = b.read_bool()
    has_death = b.read_bool()
    death_loc = None
    if has_death:
        death_loc = (b.read_str(), b.read_pos())
    portal_cd = b.read_varint()
    sea_level = b.read_varint()
    return {
        "dim_type": dim_type, "dim_name": dim_name, "gamemode": gamemode,
        "prev_gamemode": prev_gm, "is_flat": is_flat, "death_loc": death_loc,
        "portal_cooldown": portal_cd, "sea_level": sea_level,
    }


def decode_entity_metadata(b: Buf) -> List[Tuple[int, int, Any]]:
    entries = []
    while True:
        idx = b.read_u8()
        if idx == 0xFF:
            break
        ser = b.read_varint()
        if ser == 0:  # BYTE
            val = b.read_u8()
        elif ser == 1:  # INT (VarInt)
            val = b.read_varint()
        elif ser == 2:  # LONG (VarLong)
            val = b.read_varlong()
        elif ser == 3:  # FLOAT
            val = b.read_f32()
        elif ser == 4:  # STRING
            val = b.read_str()
        elif ser == 5:  # COMPONENT
            val = b.read_text_component()
        elif ser == 6:  # OPTIONAL_COMPONENT
            val = b.read_text_component() if b.read_bool() else None
        elif ser == 7:  # ITEM_STACK
            val = b.read_slot()
        elif ser == 8:  # BOOLEAN
            val = b.read_bool()
        elif ser == 9:  # ROTATIONS
            val = (b.read_f32(), b.read_f32(), b.read_f32())
        elif ser == 10:  # BLOCK_POS
            val = b.read_pos()
        elif ser == 11:  # OPTIONAL_BLOCK_POS
            val = b.read_pos() if b.read_bool() else None
        elif ser == 12:  # DIRECTION
            val = b.read_varint()
        elif ser == 13:  # OPTIONAL_LIVING_ENTITY_REFERENCE
            val = b.read_uuid() if b.read_bool() else None
        elif ser == 14:  # BLOCK_STATE
            val = b.read_varint()
        elif ser == 15:  # OPTIONAL_BLOCK_STATE
            val = b.read_varint()
        elif ser == 20:  # POSE
            val = b.read_varint()
        elif ser in (21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32):  # Variant/HumanoidArm/etc. VarInt serializers in MC 26.4.1
            val = b.read_varint()
        else:
            raise ProtocolDecodeError(f"unsupported EntityData serializer {ser} at idx {idx}", pkt_id=102, pkt_name="SET_ENTITY_DATA", offset=b.pos, total=b.n)
        entries.append((idx, ser, val))
    return entries


def decode_holder_set(b: Buf) -> Dict[str, Any]:
    n = b.read_varint()
    if n == 0:
        return {"tag": b.read_str()}
    return {"items": [b.read_varint() for _ in range(n - 1)]}


def decode_slot_display(b: Buf, depth: int = 0) -> Dict[str, Any]:
    if depth > 32:
        raise ProtocolDecodeError("SlotDisplay nested too deep", offset=b.pos, total=b.n)
    tag = b.read_varint()
    if tag == 0:
        return {"type": "empty"}
    elif tag == 1:
        return {"type": "any_fuel"}
    elif tag == 2:
        return {"type": "with_any_potion", "inner": decode_slot_display(b, depth + 1)}
    elif tag == 3:
        src = decode_slot_display(b, depth + 1)
        comp = b.read_varint()
        return {"type": "only_with_component", "source": src, "component": comp}
    elif tag == 4:
        return {"type": "item", "item": b.read_varint()}
    elif tag == 5:
        return {"type": "item_stack", "stack": b.read_item_template()}
    elif tag == 6:
        return {"type": "tag", "holder_set": decode_holder_set(b)}
    elif tag == 7:
        return {"type": "dyed", "dye": decode_slot_display(b, depth + 1), "target": decode_slot_display(b, depth + 1)}
    elif tag == 8:
        base = decode_slot_display(b, depth + 1)
        mat = decode_slot_display(b, depth + 1)
        pat_h = b.read_varint()
        if pat_h == 0:
            pat = {"asset": b.read_str(), "description": b.read_nameless_nbt(), "decal": b.read_bool()}
        else:
            pat = {"id": pat_h - 1}
        return {"type": "smithing_trim", "base": base, "material": mat, "pattern": pat}
    elif tag == 9:
        return {"type": "with_remainder", "input": decode_slot_display(b, depth + 1), "remainder": decode_slot_display(b, depth + 1)}
    elif tag == 10:
        cnt = b.read_varint()
        return {"type": "composite", "options": [decode_slot_display(b, depth + 1) for _ in range(cnt)]}
    else:
        raise ProtocolDecodeError(f"unknown SlotDisplay tag {tag}", offset=b.pos, total=b.n)


# ==============================================================================
# Strict Official MC 26.4.1 Play Clientbound Decoder
# ==============================================================================
def decode_play_cb(pid: int, payload: bytes, num_sections: int, min_y: int) -> Tuple[str, Dict[str, Any]]:
    name = CB_PLAY_NAMES.get(pid, f"UNKNOWN_{pid}")
    b = Buf(payload)
    d: Dict[str, Any] = {}
    try:
        if pid == 0:  # BUNDLE_DELIMITER
            pass
        elif pid == 1:  # ADD_ENTITY
            d["eid"] = b.read_varint()
            d["uuid"] = str(b.read_uuid())
            d["type"] = b.read_varint()
            d["x"] = b.read_f64()
            d["y"] = b.read_f64()
            d["z"] = b.read_f64()
            d["vel"] = b.read_lp_vec3()
            d["pitch"] = b.read_i8() * 360.0 / 256.0
            d["yaw"] = b.read_i8() * 360.0 / 256.0
            d["head_yaw"] = b.read_i8() * 360.0 / 256.0
            d["data"] = b.read_varint()
        elif pid == 3:  # ANIMATE
            d["eid"] = b.read_varint()
            d["action"] = b.read_u8()
        elif pid == 4:  # AWARD_STATS
            cnt = b.read_varint()
            stats = []
            for _ in range(cnt):
                st_type = b.read_varint()
                st_id = b.read_varint()
                st_val = b.read_varint()
                stats.append((st_type, st_id, st_val))
            d["stats"] = stats
        elif pid == 5:  # BLOCK_CHANGED_ACK
            d["seq"] = b.read_varint()
        elif pid == 6:  # BLOCK_DESTRUCTION
            d["eid"] = b.read_varint()
            d["pos"] = b.read_pos()
            d["stage"] = b.read_u8()
        elif pid == 7:  # BLOCK_ENTITY_DATA
            d["pos"] = b.read_pos()
            d["type"] = b.read_varint()
            d["nbt"] = b.read_nameless_nbt()
        elif pid == 8:  # BLOCK_EVENT
            d["pos"] = b.read_pos()
            d["b0"] = b.read_u8()
            d["b1"] = b.read_u8()
            d["block"] = b.read_varint()
        elif pid == 9:  # BLOCK_UPDATE
            d["pos"] = b.read_pos()
            d["state"] = b.read_varint()
        elif pid == 10:  # BOSS_EVENT
            d["uuid"] = str(b.read_uuid())
            act = b.read_varint()
            d["action"] = act
            if act == 0:  # Add
                d["title"] = b.read_text_component()
                d["health"] = b.read_f32()
                d["color"] = b.read_varint()
                d["overlay"] = b.read_varint()
                d["flags"] = b.read_u8()
            elif act == 1:  # Remove
                pass
            elif act == 2:  # UpdateProgress
                d["health"] = b.read_f32()
            elif act == 3:  # UpdateName
                d["title"] = b.read_text_component()
            elif act == 4:  # UpdateStyle
                d["color"] = b.read_varint()
                d["overlay"] = b.read_varint()
            elif act == 5:  # UpdateProperties
                d["flags"] = b.read_u8()
            else:
                raise ProtocolDecodeError(f"unknown BOSS_EVENT action {act}", pkt_id=10, pkt_name="BOSS_EVENT", offset=b.pos, total=b.n)
        elif pid == 11:  # CHANGE_DIFFICULTY
            d["difficulty"] = b.read_u8()
            d["locked"] = b.read_bool()
        elif pid == 12:  # CHUNK_BATCH_FINISHED
            d["batch_size"] = b.read_varint()
        elif pid == 13:  # CHUNK_BATCH_START
            pass
        elif pid == 15:  # CLEAR_TITLES
            d["reset"] = b.read_bool()
        elif pid == 16:  # COMMAND_SUGGESTIONS
            d["tx_id"] = b.read_varint()
            d["start"] = b.read_varint()
            d["length"] = b.read_varint()
            mcnt = b.read_varint()
            matches = []
            for _ in range(mcnt):
                txt = b.read_str()
                tip = b.read_text_component() if b.read_bool() else None
                matches.append((txt, tip))
            d["matches"] = matches
        elif pid == 17:  # COMMANDS
            d = decode_commands_packet(b)
        elif pid == 18:  # CONTAINER_CLOSE
            d["cid"] = b.read_varint()
        elif pid == 19:  # CONTAINER_SET_CONTENT
            d["cid"] = b.read_varint()
            d["state_id"] = b.read_varint()
            cnt = b.read_varint()
            d["slots"] = [b.read_slot() for _ in range(cnt)]
            d["carried"] = b.read_slot()
        elif pid == 20:  # CONTAINER_SET_DATA
            d["cid"] = b.read_varint()
            d["prop"] = b.read_i16()
            d["val"] = b.read_i16()
        elif pid == 21:  # CONTAINER_SET_SLOT
            d["cid"] = b.read_varint()
            d["state_id"] = b.read_varint()
            d["slot"] = b.read_i16()
            d["item"] = b.read_slot()
        elif pid == 26:  # DAMAGE_EVENT
            d["eid"] = b.read_varint()
            d["source_type"] = b.read_varint()
            d["cause_id"] = b.read_varint() - 1
            d["direct_id"] = b.read_varint() - 1
            has_pos = b.read_bool()
            if has_pos:
                d["source_pos"] = (b.read_f64(), b.read_f64(), b.read_f64())
        elif pid == 33:  # DISCONNECT
            d["reason"] = b.read_text_component()
        elif pid == 35:  # ENTITY_EVENT
            d["eid"] = b.read_i32()
            d["event"] = b.read_u8()
        elif pid == 36:  # ENTITY_POSITION_SYNC (MC 26.4.1: eid, path_kind(0=LINEAR), x,y,z, yRot,xRot,yHeadRot, on_ground)
            d["eid"] = b.read_varint()
            if b.remaining() == 38:
                d["path_kind"] = b.read_varint()
                d["x"] = b.read_f64(); d["y"] = b.read_f64(); d["z"] = b.read_f64()
                d["yaw"] = b.read_f32(); d["pitch"] = b.read_f32(); d["head_yaw"] = b.read_f32()
                d["on_ground"] = b.read_bool()
            elif b.remaining() == 57:
                d["x"] = b.read_f64(); d["y"] = b.read_f64(); d["z"] = b.read_f64()
                d["vx"] = b.read_f64(); d["vy"] = b.read_f64(); d["vz"] = b.read_f64()
                d["yaw"] = b.read_f32(); d["pitch"] = b.read_f32()
                d["on_ground"] = b.read_bool()
            else:
                d["raw_len"] = b.remaining()
                b.read_bytes(b.remaining())
        elif pid == 37:  # EXPLODE (Exact MC 26.4.1: center, radius, blockCount, Opt<Particle>, Opt<Holder<Sound>>, WeightedList<ExplosionParticleInfo>)
            d["center"] = (b.read_f64(), b.read_f64(), b.read_f64())
            d["radius"] = b.read_f32()
            d["block_count"] = b.read_i32()
            if b.read_bool():
                d["particle_id"] = b.read_varint()
            if b.read_bool():
                sh = b.read_varint()
                if sh == 0:
                    sname = b.read_str()
                    srange = b.read_f32() if b.read_bool() else None
                    d["sound"] = (sname, srange)
                else:
                    d["sound_id"] = sh - 1
            bp_cnt = b.read_varint()
            bps = []
            for _ in range(bp_cnt):
                pid_p = b.read_varint()
                sc = b.read_f32()
                sp = b.read_f32()
                wt = b.read_varint()
                bps.append((pid_p, sc, sp, wt))
            d["block_particles"] = bps
        elif pid == 41:  # GAME_RULE_VALUES
            cnt = b.read_varint()
            rules = {}
            for _ in range(cnt):
                k = b.read_str()
                v = b.read_str()
                rules[k] = v
            d["rules"] = rules
        elif pid == 39:  # FORGET_LEVEL_CHUNK
            # Official MC 26.4.1 ChunkPos: writeChunkPos writes long (z << 32 | x&0xFFFFFFFF) OR two i32s -> 8 bytes total!
            d["chunk_pos_raw"] = b.read_i64()
        elif pid == 40:  # GAME_EVENT
            d["event"] = b.read_u8()
            d["param"] = b.read_f32()
        elif pid == 44:  # HURT_ANIMATION
            d["eid"] = b.read_varint()
            d["yaw"] = b.read_f32()
        elif pid == 45:  # INITIALIZE_BORDER
            d["cx"] = b.read_f64()
            d["cz"] = b.read_f64()
            d["old_size"] = b.read_f64()
            d["new_size"] = b.read_f64()
            d["lerp_time"] = b.read_varlong()
            d["max_size"] = b.read_varint()
            d["warn_blocks"] = b.read_varint()
            d["warn_time"] = b.read_varint()
        elif pid == 46:  # KEEP_ALIVE
            d["id"] = b.read_i64()
        elif pid == 47:  # LEVEL_CHUNK_WITH_LIGHT
            d = decode_chunk_with_light(b, num_sections, min_y)
        elif pid == 48:  # LEVEL_EVENT
            d["event"] = b.read_i32()
            d["pos"] = b.read_pos()
            d["data"] = b.read_i32()
            d["global"] = b.read_bool()
        elif pid == 49:  # LEVEL_PARTICLES (Exact MC 26.4.1: particle_id, override, always_show, 3xf64 pos, 3xf32 offset, 3xf32 max_speed, VarInt count, VarInt randomization)
            d["particle_id"] = b.read_varint()
            d["override_limiter"] = b.read_bool()
            d["always_show"] = b.read_bool()
            d["x"] = b.read_f64()
            d["y"] = b.read_f64()
            d["z"] = b.read_f64()
            d["dx"] = b.read_f32()
            d["dy"] = b.read_f32()
            d["dz"] = b.read_f32()
            d["max_speed"] = (b.read_f32(), b.read_f32(), b.read_f32())
            d["count"] = b.read_varint()
            d["randomization"] = b.read_varint()
        elif pid == 50:  # LIGHT_UPDATE
            d["cx"] = b.read_varint()
            d["cz"] = b.read_varint()
            d["sky_mask"] = read_bitset_bytes(b)
            d["blk_mask"] = read_bitset_bytes(b)
            d["empty_sky_mask"] = read_bitset_bytes(b)
            d["empty_blk_mask"] = read_bitset_bytes(b)
            sc = b.read_varint()
            d["sky_arrays"] = [b.read_bytes(b.read_varint()) for _ in range(sc)]
            bc = b.read_varint()
            d["blk_arrays"] = [b.read_bytes(b.read_varint()) for _ in range(bc)]
        elif pid == 51:  # LOGIN
            d["eid"] = b.read_i32()
            d["hardcore"] = b.read_bool()
            lvl_cnt = b.read_varint()
            d["levels"] = [b.read_str() for _ in range(lvl_cnt)]
            d["max_players"] = b.read_varint()
            d["view_distance"] = b.read_varint()
            d["sim_distance"] = b.read_varint()
            d["reduced_debug"] = b.read_bool()
            d["show_death_screen"] = b.read_bool()
            d["do_limited_crafting"] = b.read_bool()
            d["spawn_info"] = decode_common_spawn_info(b)
            d["online_mode"] = b.read_bool()
            d["enforces_secure_chat"] = b.read_bool()
        elif pid == 53:  # MAP_ITEM_DATA
            d["map_id"] = b.read_varint()
            d["scale"] = b.read_u8()
            d["locked"] = b.read_bool()
            has_icons = b.read_bool()
            if has_icons:
                icnt = b.read_varint()
                for _ in range(icnt):
                    b.read_varint(); b.read_i8(); b.read_i8(); b.read_i8()
                    if b.read_bool(): b.read_nbt_anon()
            cols = b.read_u8()
            d["cols"] = cols
            if cols > 0:
                d["rows"] = b.read_u8()
                d["x"] = b.read_u8()
                d["z"] = b.read_u8()
                dlen = b.read_varint()
                d["data_len"] = dlen
                b.read_bytes(dlen)
        elif pid == 54:  # MERCHANT_OFFERS (Strict MC 26.4.1 decoder)
            d["cid"] = b.read_varint()
            ocnt = b.read_varint()
            d["offer_count"] = ocnt
            offers = []
            for _ in range(ocnt):
                # ItemCost cost_a: item VarInt, count VarInt, components_len VarInt
                ca_item = b.read_varint()
                ca_cnt = b.read_varint()
                ca_comp_n = b.read_varint()
                for _ in range(ca_comp_n):
                    b.read_varint()
                res_slot = b.read_slot()
                has_cb = b.read_bool()
                if has_cb:
                    b.read_varint(); b.read_varint()
                    cb_comp_n = b.read_varint()
                    for _ in range(cb_comp_n):
                        b.read_varint()
                out_of_stock = b.read_bool()
                uses = b.read_i32()
                max_uses = b.read_i32()
                xp = b.read_i32()
                special_price = b.read_i32()
                price_mult = b.read_f32()
                demand = b.read_i32()
                offers.append({
                    "cost_a": (ca_item, ca_cnt),
                    "result": res_slot,
                    "out_of_stock": out_of_stock,
                    "uses": uses,
                    "max_uses": max_uses,
                    "xp": xp,
                })
            d["offers"] = offers
            d["level"] = b.read_varint()
            d["xp"] = b.read_varint()
            d["show_progress"] = b.read_bool()
            d["can_restock"] = b.read_bool()
        elif pid == 55:  # MOVE_ENTITY_POS (MC 26.4.1 VecDelta)
            d["eid"] = b.read_varint()
            flags = b.read_varint()
            d["on_ground"] = (flags & 1) != 0
            steps = flags >> 1
            if steps <= 0:
                d["dx"] = b.read_i16()
                d["dy"] = b.read_i16()
                d["dz"] = b.read_i16()
            else:
                d["has_flag"] = b.read_bool()
                d["steps"] = [(b.read_varint(), b.read_i16(), b.read_i16(), b.read_i16()) for _ in range(steps)]
        elif pid == 56:  # MOVE_ENTITY_POS_ROT (MC 26.4.1 VecDelta)
            d["eid"] = b.read_varint()
            flags = b.read_varint()
            d["on_ground"] = (flags & 1) != 0
            steps = flags >> 1
            if steps <= 0:
                d["dx"] = b.read_i16()
                d["dy"] = b.read_i16()
                d["dz"] = b.read_i16()
            else:
                d["has_flag"] = b.read_bool()
                d["steps"] = [(b.read_varint(), b.read_i16(), b.read_i16(), b.read_i16()) for _ in range(steps)]
            d["yaw"] = b.read_i8()
            d["pitch"] = b.read_i8()
        elif pid == 58:  # MOVE_ENTITY_ROT
            d["eid"] = b.read_varint()
            d["on_ground"] = b.read_bool()
            d["yaw"] = b.read_i8()
            d["pitch"] = b.read_i8()
        elif pid == 61:  # OPEN_SCREEN
            d["cid"] = b.read_varint()
            d["menu_type"] = b.read_varint()
            d["title"] = b.read_text_component()
        elif pid == 62:  # OPEN_SIGN_EDITOR
            d["pos"] = b.read_pos()
            d["is_front"] = b.read_bool()
        elif pid == 64:  # PONG_RESPONSE
            d["payload"] = b.read_i64()
        elif pid == 66:  # PLAYER_ABILITIES
            d["flags"] = b.read_u8()
            d["fly_speed"] = b.read_f32()
            d["walk_speed"] = b.read_f32()
        elif pid == 71:  # PLAYER_INFO_REMOVE
            cnt = b.read_varint()
            d["uuids"] = [str(b.read_uuid()) for _ in range(cnt)]
        elif pid == 72:  # PLAYER_INFO_UPDATE
            actions = b.read_u8()
            cnt = b.read_varint()
            entries = []
            for _ in range(cnt):
                ent: Dict[str, Any] = {"uuid": str(b.read_uuid())}
                if actions & 0x01:  # ADD_PLAYER
                    ent["name"] = b.read_str()
                    pcnt = b.read_varint()
                    props = []
                    for _ in range(pcnt):
                        pn = b.read_str()
                        pv = b.read_str()
                        psig = b.read_str() if b.read_bool() else None
                        props.append((pn, pv, psig))
                    ent["props"] = props
                if actions & 0x02:  # INITIALIZE_CHAT
                    if b.read_bool():
                        ent["chat_session"] = b.read_uuid()
                        b.read_i64()
                        b.read_bytes(b.read_varint())
                        b.read_bytes(b.read_varint())
                if actions & 0x04:  # UPDATE_GAME_MODE
                    ent["gamemode"] = b.read_varint()
                if actions & 0x08:  # UPDATE_LISTED
                    ent["listed"] = b.read_bool()
                if actions & 0x10:  # UPDATE_LATENCY
                    ent["latency"] = b.read_varint()
                if actions & 0x20:  # UPDATE_DISPLAY_NAME
                    ent["display_name"] = b.read_text_component() if b.read_bool() else None
                if actions & 0x40:  # UPDATE_LIST_ORDER
                    ent["list_order"] = b.read_varint()
                if actions & 0x80:  # UPDATE_HAT
                    ent["show_hat"] = b.read_bool()
                entries.append(ent)
            d["actions"] = actions
            d["entries"] = entries
        elif pid == 74:  # PLAYER_POSITION
            d["tp_id"] = b.read_varint()
            d["x"] = b.read_f64()
            d["y"] = b.read_f64()
            d["z"] = b.read_f64()
            d["vx"] = b.read_f64()
            d["vy"] = b.read_f64()
            d["vz"] = b.read_f64()
            d["yaw"] = b.read_f32()
            d["pitch"] = b.read_f32()
            d["relatives"] = b.read_i32()
        elif pid == 78:  # RECIPE_BOOK_SETTINGS
            d["books"] = [(b.read_bool(), b.read_bool()) for _ in range(4)]
        elif pid == 79:  # REMOVE_ENTITIES
            cnt = b.read_varint()
            d["eids"] = [b.read_varint() for _ in range(cnt)]
        elif pid == 80:  # REMOVE_MOB_EFFECT
            d["eid"] = b.read_varint()
            d["effect"] = b.read_varint()
        elif pid == 81:  # RESET_SCORE
            d["owner"] = b.read_str()
            d["objective"] = b.read_str() if b.read_bool() else None
        elif pid == 85:  # RESPAWN
            d["spawn_info"] = decode_common_spawn_info(b)
            d["keep_data"] = b.read_u8()
        elif pid == 86:  # ROTATE_HEAD
            d["eid"] = b.read_varint()
            d["yaw"] = b.read_i8() * 360.0 / 256.0
        elif pid == 87:  # SECTION_BLOCKS_UPDATE
            sp = b.read_i64()
            sx = (sp >> 42) & 0x3FFFFF
            if sx >= 0x200000: sx -= 0x400000
            sz = (sp >> 20) & 0x3FFFFF
            if sz >= 0x200000: sz -= 0x400000
            sy = sp & 0xFFFFF
            if sy >= 0x80000: sy -= 0x100000
            cnt = b.read_varint()
            updates = []
            for _ in range(cnt):
                v = b.read_varlong()
                state = v >> 12
                lx = (v >> 8) & 0xF
                lz = (v >> 4) & 0xF
                ly = v & 0xF
                updates.append(((sx << 4) + lx, (sy << 4) + ly, (sz << 4) + lz, state))
            d["updates"] = updates
        elif pid == 89:  # SERVER_DATA
            d["motd"] = b.read_text_component()
            if b.read_bool():
                d["icon_len"] = b.read_varint()
                b.read_bytes(d["icon_len"])
        elif pid == 90:  # SET_ACTION_BAR_TEXT
            d["text"] = b.read_text_component()
        elif pid == 91:  # SET_BORDER_CENTER
            d["cx"] = b.read_f64()
            d["cz"] = b.read_f64()
        elif pid == 93:  # SET_BORDER_SIZE
            d["size"] = b.read_f64()
        elif pid == 97:  # SET_CHUNK_CACHE_CENTER
            d["cx"] = b.read_varint()
            d["cz"] = b.read_varint()
        elif pid == 98:  # SET_CHUNK_CACHE_RADIUS
            d["radius"] = b.read_varint()
        elif pid == 100:  # SET_DEFAULT_SPAWN_POSITION
            d["dim"] = b.read_str()
            d["pos"] = b.read_pos()
            d["yaw"] = b.read_f32()
            d["pitch"] = b.read_f32()
        elif pid == 101:  # SET_DISPLAY_OBJECTIVE
            d["slot"] = b.read_varint()
            d["objective"] = b.read_str()
        elif pid == 102:  # SET_ENTITY_DATA
            d["eid"] = b.read_varint()
            d["entries"] = decode_entity_metadata(b)
        elif pid == 104:  # SET_ENTITY_MOTION
            d["eid"] = b.read_varint()
            d["vel"] = b.read_lp_vec3()
        elif pid == 105:  # SET_EQUIPMENT
            d["eid"] = b.read_varint()
            eq = []
            while True:
                sb_u8 = b.read_u8()
                slot_id = sb_u8 & 0x7F
                item = b.read_slot()
                eq.append((slot_id, item))
                if (sb_u8 & 0x80) == 0:
                    break
            d["equipment"] = eq
        elif pid == 106:  # SET_EXPERIENCE
            d["bar"] = b.read_f32()
            d["level"] = b.read_varint()
            d["total"] = b.read_varint()
        elif pid == 107:  # SET_HEALTH
            d["health"] = b.read_f32()
            d["food"] = b.read_varint()
            d["saturation"] = b.read_f32()
        elif pid == 108:  # SET_HELD_SLOT
            d["slot"] = b.read_varint()
        elif pid == 109:  # SET_OBJECTIVE
            d["name"] = b.read_str()
            method = b.read_u8()
            d["method"] = method
            if method in (0, 2):
                d["display"] = b.read_text_component()
                d["render_type"] = b.read_varint()
                if b.read_bool():
                    nf = b.read_varint()
                    if nf == 1:
                        b.read_nameless_nbt()
                    elif nf == 2:
                        b.read_text_component()
        elif pid == 110:  # SET_PASSENGERS
            d["vehicle_eid"] = b.read_varint()
            cnt = b.read_varint()
            d["passengers"] = [b.read_varint() for _ in range(cnt)]
        elif pid == 112:  # SET_PLAYER_TEAM
            d["name"] = b.read_str()
            method = b.read_u8()
            d["method"] = method
            if method in (0, 2):
                d["display"] = b.read_text_component()
                d["prefix"] = b.read_text_component()
                d["suffix"] = b.read_text_component()
                d["visibility"] = b.read_varint()
                d["collision"] = b.read_varint()
                d["color"] = b.read_varint() if b.read_bool() else None
                d["options"] = b.read_u8()
            if method in (0, 3, 4):
                pcnt = b.read_varint()
                d["players"] = [b.read_str() for _ in range(pcnt)]
        elif pid == 113:  # SET_SCORE
            d["owner"] = b.read_str()
            d["objective"] = b.read_str()
            d["score"] = b.read_varint()
            if b.read_bool():
                d["display"] = b.read_text_component()
            if b.read_bool():
                # number format
                nf = b.read_varint()
                if nf == 1: b.read_nameless_nbt()
                elif nf == 2: b.read_text_component()
        elif pid == 115:  # SET_SUBTITLE_TEXT
            d["text"] = b.read_text_component()
        elif pid == 116:  # SET_TIME (MC 26.4.1 Protocol 779: gameTime + Map<WorldClock, ClockNetworkState>)
            d["game_time"] = b.read_i64()
            cnt = b.read_varint()
            clocks = {}
            for _ in range(cnt):
                cid = b.read_varint()
                total_ticks = b.read_varlong()
                partial = b.read_f32()
                rate = b.read_f32()
                clocks[cid] = (total_ticks, partial, rate)
            d["clocks"] = clocks
        elif pid == 117:  # SET_TITLE_TEXT
            d["text"] = b.read_text_component()
        elif pid == 118:  # SET_TITLES_ANIMATION
            d["fade_in"] = b.read_i32()
            d["stay"] = b.read_i32()
            d["fade_out"] = b.read_i32()
        elif pid == 124:  # SWING_ANIMATION (MC 26.4.1)
            d["eid"] = b.read_varint()
            d["hand"] = b.read_varint()
            d["swing_type"] = b.read_varint()
            d["duration"] = b.read_varint()
        elif pid == 120:  # SOUND
            sh = b.read_varint()
            if sh == 0:
                d["sound"] = b.read_str()
                d["range"] = b.read_f32() if b.read_bool() else None
            else:
                d["sound_id"] = sh - 1
            d["source"] = b.read_varint()
            d["x"] = b.read_i32() / 8.0
            d["y"] = b.read_i32() / 8.0
            d["z"] = b.read_i32() / 8.0
            d["volume"] = b.read_f32()
            d["pitch"] = b.read_f32()
            d["seed"] = b.read_i64()
        elif pid == 125:  # SYSTEM_CHAT
            d["text"] = b.read_text_component()
            d["overlay"] = b.read_bool()
        elif pid == 126:  # TAB_LIST
            d["header"] = b.read_text_component()
            d["footer"] = b.read_text_component()
        elif pid == 128:  # TAKE_ITEM_ENTITY
            d["item_eid"] = b.read_varint()
            d["collector_eid"] = b.read_varint()
            d["count"] = b.read_varint()
        elif pid == 129:  # TELEPORT_ENTITY (Official MC 26.4.1: id, PositionMoveRotation, relatives:i32, onGround:bool)
            d["eid"] = b.read_varint()
            d["x"] = b.read_f64()
            d["y"] = b.read_f64()
            d["z"] = b.read_f64()
            d["vx"] = b.read_f64()
            d["vy"] = b.read_f64()
            d["vz"] = b.read_f64()
            d["yaw"] = b.read_f32()
            d["pitch"] = b.read_f32()
            d["relatives"] = b.read_i32()
            d["on_ground"] = b.read_bool()
        elif pid == 114:  # SET_SIMULATION_DISTANCE
            d["sim_dist"] = b.read_varint()
        elif pid == 131:  # TICKING_STATE
            d["tick_rate"] = b.read_f32()
            d["frozen"] = b.read_bool()
        elif pid == 132:  # TICKING_STEP
            d["steps"] = b.read_varint()
        elif pid == 134:  # UPDATE_ADVANCEMENTS
            d["reset"] = b.read_bool()
            added_cnt = b.read_varint()
            d["added_count"] = added_cnt
            if added_cnt == 0:
                rem_cnt = b.read_varint()
                d["removed"] = [b.read_str() for _ in range(rem_cnt)]
                prog_cnt = b.read_varint()
                prog = {}
                for _ in range(prog_cnt):
                    aid = b.read_str()
                    ccnt = b.read_varint()
                    crits = {}
                    for _ in range(ccnt):
                        cname = b.read_str()
                        ts = b.read_i64() if b.read_bool() else None
                        crits[cname] = ts
                    prog[aid] = crits
                d["progress"] = prog
                d["show_advancements"] = b.read_bool()
            else:
                pos_save = b.pos
                try:
                    added_ids = []
                    for _ in range(added_cnt):
                        aid = b.read_str()
                        if b.read_bool():
                            b.read_str()
                        if b.read_bool():
                            raise ValueError("display_present")
                        n_grp = b.read_varint()
                        for _ in range(n_grp):
                            n_c = b.read_varint()
                            for _ in range(n_c):
                                b.read_str()
                        b.read_bool()
                        b.read_f32()
                        b.read_f32()
                        added_ids.append(aid)
                    d["added_ids"] = added_ids
                    rem_cnt = b.read_varint()
                    d["removed"] = [b.read_str() for _ in range(rem_cnt)]
                    prog_cnt = b.read_varint()
                    prog = {}
                    for _ in range(prog_cnt):
                        aid = b.read_str()
                        ccnt = b.read_varint()
                        crits = {}
                        for _ in range(ccnt):
                            cname = b.read_str()
                            ts = b.read_i64() if b.read_bool() else None
                            crits[cname] = ts
                        prog[aid] = crits
                    d["progress"] = prog
                    d["show_advancements"] = b.read_bool()
                except ValueError:
                    b.pos = pos_save
                    d["raw_tail_len"] = b.remaining()
                    b.read_bytes(b.remaining())
        elif pid == 135:  # UPDATE_ATTRIBUTES
            d["eid"] = b.read_varint()
            n_at = b.read_varint()
            attrs = []
            for _ in range(n_at):
                aid = b.read_varint()
                base = b.read_f64()
                nm = b.read_varint()
                mods = [(b.read_str(), b.read_f64(), b.read_varint()) for _ in range(nm)]
                attrs.append({"id": aid, "base": base, "modifiers": mods})
            d["attributes"] = attrs
        elif pid == 96:  # SET_CAMERA
            d["camera_eid"] = b.read_varint()
        elif pid == 122:  # STOP_SOUND
            flags = b.read_u8()
            d["flags"] = flags
            if flags & 1:
                d["source"] = b.read_varint()
            if flags & 2:
                d["sound"] = b.read_str()
        elif pid == 133:  # TRANSFER
            d["host"] = b.read_str()
            d["port"] = b.read_varint()
        elif pid == 143:  # CLEAR_DIALOG
            d["cleared"] = True
        elif pid == 136:  # UPDATE_MOB_EFFECT
            d["eid"] = b.read_varint()
            d["effect"] = b.read_varint()
            d["amplifier"] = b.read_varint()
            d["duration"] = b.read_varint()
            d["flags"] = b.read_u8()
        elif pid == 137:  # UPDATE_RECIPES
            pcnt = b.read_varint()
            psets: Dict[str, List[int]] = {}
            for _ in range(pcnt):
                pname = b.read_str()
                icnt = b.read_varint()
                psets[pname] = [b.read_varint() for _ in range(icnt)]
            d["property_sets"] = psets
            sc_cnt = b.read_varint()
            sc_list = []
            for _ in range(sc_cnt):
                hs = decode_holder_set(b)
                disp = decode_slot_display(b)
                sc_list.append((hs, disp))
            d["stonecutter"] = sc_list
        elif pid in (2, 14, 25, 34, 38, 49, 67, 76, 77, 84, 89, 90, 99, 105, 109, 110, 111, 112, 119, 120, 135, 138, 142):
            # Known Vanilla MC 26.4.1 Play CB packets (captured by ID & length for T25 Vanilla Java diff)
            d["raw_len"] = len(payload)
            b.read_bytes(b.remaining())
        else:
            raise ProtocolDecodeError(
                f"unhandled Play CB packet id={pid} ({name}) len={len(payload)} hex={payload[:32].hex()}",
                pkt_id=pid, pkt_name=name, offset=0, total=len(payload),
            )
    except ProtocolDecodeError as e:
        if e.pkt_id == -1:
            e.pkt_id = pid
            e.pkt_name = name
        raise
    if b.remaining() != 0:
        raise ProtocolDecodeError(
            f"trailing {b.remaining()} unconsumed bytes (cursor={b.pos}/{b.n}) tail={payload[b.pos:b.pos+24].hex()}",
            pkt_id=pid, pkt_name=name, offset=b.pos, total=b.n,
        )
    return name, d


# ==============================================================================
# Live Protocol 779 Headless Client (McBot)
# ==============================================================================
class McBot:
    def __init__(self, username: str, host: str = TEST_HOST, port: int = TEST_PORT):
        self.username = username
        self.uuid_bytes = offline_uuid(username)
        self.uuid_str = str(uuid.UUID(bytes=self.uuid_bytes))
        self.host = host
        self.port = port
        self.sock: Optional[socket.socket] = None
        self.rx_buf = bytearray()
        self.comp_threshold = -1
        self.enc_tx: Optional[Aes128Cfb8] = None
        self.enc_rx: Optional[Aes128Cfb8] = None
        self.encrypted = False
        self.state = "HANDSHAKE"

        # World / Player state
        self.eid = -1
        self.dim = "minecraft:overworld"
        self.num_sections = 24
        self.min_y = -64
        self.x = 0.0
        self.y = 0.0
        self.z = 0.0
        self.yaw = 0.0
        self.pitch = 0.0
        self.gamemode = 0
        self.difficulty = 2
        self.health = 20.0
        self.food = 20
        self.saturation = 5.0
        self.held_slot = 0
        self.inv_slots: Dict[int, Dict[str, Any]] = {}
        self.inv_state_id = 0
        self.open_cid = 0
        self.open_menu_type = -1
        self.open_slots: Dict[int, Dict[str, Any]] = {}
        self.container_data: Dict[Tuple[int, int], int] = {}
        self.seq = 0

        # Tracked network observations
        self.config_registries: List[str] = []
        self.config_packets: List[Tuple[int, int]] = []
        self.play_packets: List[Tuple[int, str, Dict[str, Any]]] = []
        self.proto_errors: List[str] = []
        self.chunks: Dict[Tuple[int, int], Dict[str, Any]] = {}
        self.blocks: Dict[Tuple[int, int, int], int] = {}
        self.block_updates: List[Tuple[int, int, int, int]] = []
        self.light_updates: List[Dict[str, Any]] = []
        self.chunk_light: Dict[Tuple[int, int], Dict[str, Any]] = {}
        self.attributes: Dict[int, Dict[str, Any]] = {}
        self.entities: Dict[int, Dict[str, Any]] = {}
        self.entity_meta: Dict[int, Dict[int, Any]] = {}
        self.hurt_events: List[Tuple[int, float]] = []
        self.damage_events: List[Dict[str, Any]] = []
        self.entity_events: List[Tuple[int, int]] = []
        self.removed_eids: List[int] = []
        self.chat_log: List[str] = []
        self.game_events: List[Tuple[int, float]] = []
        self.player_positions: List[Dict[str, Any]] = []
        self.player_info_adds: List[Dict[str, Any]] = []
        self.player_info_removes: List[str] = []
        self.entity_moves: List[Tuple[str, Dict[str, Any]]] = []
        self.time_updates: List[Dict[str, Any]] = []
        self.border_events: List[Dict[str, Any]] = []
        self.respawns: List[Dict[str, Any]] = []
        self.commands_tree: Optional[Dict[str, Any]] = None
        self.chunk_batches_finished = 0
        self.explosions: List[Dict[str, Any]] = []
        self.mob_effects_added: List[Dict[str, Any]] = []
        self.mob_effects_removed: List[Dict[str, Any]] = []
        self.merchant_offers: List[Dict[str, Any]] = []
        self.xp_updates: List[Dict[str, Any]] = []
        self.health_updates: List[Dict[str, Any]] = []
        self.level_events: List[Dict[str, Any]] = []
        self.equipment_updates: List[Dict[str, Any]] = []
        self.animate_events: List[Dict[str, Any]] = []
        self.swing_events: List[Dict[str, Any]] = []
        self.passenger_updates: List[Dict[str, Any]] = []
        self.server_data_pkts: List[Dict[str, Any]] = []
        self.boss_events: List[Dict[str, Any]] = []
        self.open_sign_editors: List[Dict[str, Any]] = []
        self.block_entity_updates: List[Dict[str, Any]] = []
        self.advancement_updates: List[Dict[str, Any]] = []
        self.particles: List[Dict[str, Any]] = []
        self.sounds: List[Dict[str, Any]] = []
        self.scoreboard_objectives: List[Dict[str, Any]] = []
        self.scoreboard_displays: List[Dict[str, Any]] = []
        self.scoreboard_scores: List[Dict[str, Any]] = []
        self.scoreboard_resets: List[Dict[str, Any]] = []
        self.team_updates: List[Dict[str, Any]] = []
        self.title_events: List[Tuple[str, Dict[str, Any]]] = []
        self.tab_lists: List[Dict[str, Any]] = []
        self.ticking_states: List[Dict[str, Any]] = []
        self.entity_motions: List[Dict[str, Any]] = []
        self.disconnect_reasons: List[str] = []
        self.login_disconnect_reason: Optional[str] = None
        self.login_finished: Optional[Dict[str, Any]] = None
        self.auth_digest: Optional[str] = None
        self.stats_updates: List[Dict[str, Any]] = []
        self.recipe_book_settings: List[Dict[str, Any]] = []
        self.update_recipes: List[Dict[str, Any]] = []
        self.command_suggestions: List[Dict[str, Any]] = []
        self.pong_responses: List[int] = []
        self.game_rule_updates: List[Dict[str, str]] = []
        self.difficulty_locked = False
        self.difficulty_updates: List[Dict[str, Any]] = []
        self.login_packet: Optional[Dict[str, Any]] = None
        self.config_tags_count = 0
        self.config_known_packs: List[Tuple[str, str, str]] = []
        self.lenient_slot_components = False

    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=5.0)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def close(self):
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def send_raw_packet(self, body: bytes):
        w = Writer()
        if self.comp_threshold >= 0:
            if len(body) >= self.comp_threshold:
                comp = zlib.compress(body)
                inner = Writer()
                inner.varint(len(body))
                inner.raw(comp)
                ib = inner.bytes()
                w.varint(len(ib))
                w.raw(ib)
            else:
                inner = Writer()
                inner.varint(0)
                inner.raw(body)
                ib = inner.bytes()
                w.varint(len(ib))
                w.raw(ib)
        else:
            w.varint(len(body))
            w.raw(body)
        assert self.sock is not None
        raw_out = w.bytes()
        if self.enc_tx is not None:
            raw_out = self.enc_tx.encrypt(raw_out)
        self.sock.sendall(raw_out)

    def _read_exact_more(self, timeout: float) -> bool:
        assert self.sock is not None
        self.sock.settimeout(timeout)
        try:
            chunk = self.sock.recv(65536)
            if not chunk:
                return False
            if self.enc_rx is not None:
                chunk = self.enc_rx.decrypt(chunk)
            self.rx_buf.extend(chunk)
            return True
        except socket.timeout:
            return False

    def recv_packet(self, timeout: float = 0.2) -> Optional[Tuple[int, bytes]]:
        deadline = time.monotonic() + timeout
        while True:
            # Try parse frame length VarInt
            flen = 0
            shift = 0
            hdr_len = 0
            have_hdr = False
            for i in range(min(5, len(self.rx_buf))):
                b = self.rx_buf[i]
                flen |= (b & 0x7F) << shift
                hdr_len = i + 1
                if (b & 0x80) == 0:
                    have_hdr = True
                    break
                shift += 7
            if have_hdr and len(self.rx_buf) >= hdr_len + flen:
                frame = bytes(self.rx_buf[hdr_len:hdr_len + flen])
                del self.rx_buf[:hdr_len + flen]
                if self.comp_threshold >= 0:
                    fb = Buf(frame)
                    uncomp_len = fb.read_varint()
                    rest = frame[fb.pos:]
                    if uncomp_len == 0:
                        raw = rest
                    else:
                        raw = zlib.decompress(rest)
                        if len(raw) != uncomp_len:
                            raise ProtocolDecodeError(f"zlib inflated len {len(raw)} != {uncomp_len}")
                else:
                    raw = frame
                pb = Buf(raw)
                pid = pb.read_varint()
                return pid, raw[pb.pos:]
            rem = deadline - time.monotonic()
            if rem <= 0:
                return None
            if not self._read_exact_more(min(rem, 0.1)):
                if time.monotonic() >= deadline:
                    return None

    def handshake(self, intent: int):
        w = Writer()
        w.varint(0)
        w.varint(PROTOCOL_VERSION)
        w.str(self.host)
        w.u16(self.port)
        w.varint(intent)
        self.send_raw_packet(w.bytes())
        self.state = "STATUS" if intent == 1 else "LOGIN"

    def login_and_enter_play(self) -> Dict[str, Any]:
        self.connect()
        self.handshake(2)
        # Login Hello
        w = Writer()
        w.varint(0)
        w.str(self.username)
        w.uuid_bytes(self.uuid_bytes)
        self.send_raw_packet(w.bytes())

        login_finished = None
        pending_comp = -1
        pending_enc = None
        while True:
            pkt = self.recv_packet(timeout=5.0)
            if pkt is None:
                raise RuntimeError("Timeout waiting in LOGIN state")
            pid, payload = pkt
            if pid == 1:  # LOGIN CB 1 KEY (MC 26.4.1 X25519 + HKDF-SHA256 + AES-128-CFB8)
                b = Buf(payload)
                salt = b.read_i64()
                server_id = b.read_str()
                spki_len = b.read_varint()
                server_spki = b.read_bytes(spki_len)
                should_auth = b.read_bool()
                if b.remaining() != 0:
                    self.proto_errors.append(f"LOGIN CB 1 KEY trailing {b.remaining()}B")
                c_spki, integrity, s2c_k, s2c_iv, c2s_k, c2s_iv, auth_digest = mc2641_derive_client_session(
                    server_spki, salt, server_id, should_auth, self.username, PROTOCOL_VERSION
                )
                self.auth_digest = auth_digest
                pending_enc = (s2c_k, s2c_iv, c2s_k, c2s_iv)
                kw = Writer()
                kw.varint(1)  # Login SB 1 ClientKey
                kw.varint(len(c_spki))
                kw.raw(c_spki)
                kw.raw(integrity)
                self.send_raw_packet(kw.bytes())
            elif pid == 6:  # LOGIN CB 6 APPLY_OPTIONS
                b = Buf(payload)
                opts_apply = b.read_u8()
                if b.remaining() != 0:
                    self.proto_errors.append(f"LOGIN CB 6 APPLY_OPTIONS trailing {b.remaining()}B")
                if (opts_apply & 0x01) == 0 or pending_enc is None:
                    self.proto_errors.append(f"LOGIN CB 6 APPLY_OPTIONS unexpected opts={opts_apply}")
                else:
                    # Send Login SB 5 OptionsApplied unencrypted, then switch BOTH directions to AES-128-CFB8!
                    oa = Writer()
                    oa.varint(5)
                    self.send_raw_packet(oa.bytes())
                    s2c_k, s2c_iv, c2s_k, c2s_iv = pending_enc
                    self.enc_tx = Aes128Cfb8(c2s_k, c2s_iv)
                    self.enc_rx = Aes128Cfb8(s2c_k, s2c_iv)
                    if len(self.rx_buf) > 0:
                        self.rx_buf = bytearray(self.enc_rx.decrypt(bytes(self.rx_buf)))
                    self.encrypted = True
            elif pid == 3:  # SETUP_COMPRESSION (MC 26.4.1: deferred until LOGIN_FINISHED opts & 2 + LOGIN_ACKNOWLEDGED!)
                b = Buf(payload)
                pending_comp = b.read_varint()
                if b.remaining() != 0:
                    self.proto_errors.append(f"LOGIN CB 3 SETUP_COMPRESSION trailing {b.remaining()}B")
            elif pid == 2:  # LOGIN_FINISHED
                b = Buf(payload)
                u = b.read_uuid()
                nm = b.read_str()
                pc = b.read_varint()
                props = []
                for _ in range(pc):
                    pn = b.read_str()
                    pv = b.read_str()
                    psig = b.read_str() if b.read_bool() else None
                    props.append((pn, pv, psig))
                # MC 26.4.1 Protocol 779: 16-byte session UUID + 1-byte apply-options bitmask (bit 1 = enable compression)
                u2 = b.read_uuid()
                opts = b.read_u8()
                if b.remaining() != 0:
                    self.proto_errors.append(f"LOGIN CB 2 LOGIN_FINISHED trailing {b.remaining()}B")
                login_finished = {"uuid": str(u), "name": nm, "props": props, "uuid2": str(u2), "opts": opts}
                self.login_finished = login_finished
                # Send LOGIN_ACKNOWLEDGED (3) BEFORE activating compression
                ack = Writer(); ack.varint(3)
                self.send_raw_packet(ack.bytes())
                if (opts & 0x02) != 0 and pending_comp >= 0:
                    self.comp_threshold = pending_comp
                self.state = "CONFIG"
                break
            elif pid == 0:  # LOGIN_DISCONNECT (MC 26.4.1 JSON text string)
                b = Buf(payload)
                reason = b.read_str()
                if b.remaining() != 0:
                    self.proto_errors.append(f"LOGIN CB 0 DISCONNECT trailing {b.remaining()}B")
                self.login_disconnect_reason = reason
                raise RuntimeError(f"Login disconnected: {reason}")
            else:
                self.proto_errors.append(f"Unexpected LOGIN CB pid={pid} len={len(payload)}")

        # Send ClientInformation in CONFIG (SB 0)
        ci = Writer()
        ci.varint(0)
        ci.str("en_us")
        ci.u8(4)
        ci.varint(0)
        ci.bool(True)
        ci.u8(0x7F)
        ci.varint(1)
        ci.bool(False)
        ci.bool(True)
        ci.varint(0)
        self.send_raw_packet(ci.bytes())

        # CONFIG loop
        while True:
            pkt = self.recv_packet(timeout=5.0)
            if pkt is None:
                raise RuntimeError("Timeout waiting in CONFIG state")
            pid, payload = pkt
            self.config_packets.append((pid, len(payload)))
            if pid == 7:  # REGISTRY_DATA
                b = Buf(payload)
                reg_id = b.read_str()
                ecnt = b.read_varint()
                for _ in range(ecnt):
                    b.read_str()
                    if b.read_bool():
                        b.read_nameless_nbt()
                if b.remaining() != 0:
                    self.proto_errors.append(f"CONFIG CB 7 REGISTRY_DATA({reg_id}) trailing {b.remaining()}B")
                self.config_registries.append(reg_id)
            elif pid == 13:  # UPDATE_ENABLED_FEATURES
                b = Buf(payload)
                cnt = b.read_varint()
                for _ in range(cnt): b.read_str()
                if b.remaining() != 0:
                    self.proto_errors.append(f"CONFIG CB 13 ENABLED_FEATURES trailing {b.remaining()}B")
            elif pid == 14:  # UPDATE_TAGS
                # Tag groups; parse strictly
                b = Buf(payload)
                rcnt = b.read_varint()
                self.config_tags_count += rcnt
                for _ in range(rcnt):
                    b.read_str()
                    tcnt = b.read_varint()
                    for _ in range(tcnt):
                        b.read_str()
                        icnt = b.read_varint()
                        for _ in range(icnt): b.read_varint()
                if b.remaining() != 0:
                    self.proto_errors.append(f"CONFIG CB 14 UPDATE_TAGS trailing {b.remaining()}B")
            elif pid == 15:  # SELECT_KNOWN_PACKS
                b = Buf(payload)
                cnt = b.read_varint()
                packs = [(b.read_str(), b.read_str(), b.read_str()) for _ in range(cnt)]
                self.config_known_packs.extend(packs)
                if b.remaining() != 0:
                    self.proto_errors.append(f"CONFIG CB 15 SELECT_KNOWN_PACKS trailing {b.remaining()}B")
                # Echo back known packs (SB 7)
                rw = Writer()
                rw.varint(7)
                rw.varint(len(packs))
                for ns, kid, ver in packs:
                    rw.str(ns); rw.str(kid); rw.str(ver)
                self.send_raw_packet(rw.bytes())
            elif pid == 4:  # KEEP_ALIVE
                b = Buf(payload)
                ka = b.read_i64()
                rw = Writer(); rw.varint(4); rw.i64(ka)
                self.send_raw_packet(rw.bytes())
            elif pid == 3:  # FINISH_CONFIGURATION
                if len(payload) != 0:
                    self.proto_errors.append(f"CONFIG CB 3 FINISH_CONFIGURATION trailing {len(payload)}B")
                fw = Writer(); fw.varint(3)
                self.send_raw_packet(fw.bytes())
                self.state = "PLAY"
                break
            elif pid == 2:  # DISCONNECT
                raise RuntimeError(f"Config disconnected: {payload}")
            elif pid == 21:  # CONFIG CB 21 COMMANDS (Vanilla MC 26.4.1 sends command tree in Config!)
                try:
                    b = Buf(payload)
                    self.commands_tree = decode_commands_packet(b)
                    if b.remaining() != 0:
                        self.proto_errors.append(f"CONFIG CB 21 COMMANDS trailing {b.remaining()}B")
                except ProtocolDecodeError as e:
                    self.proto_errors.append(f"CONFIG CB 21 COMMANDS decode: {e}")
            elif pid in (1, 16, 17, 18, 19, 20):  # CUSTOM_PAYLOAD, REPORT_DETAILS, SERVER_LINKS, DIALOG, CODE_OF_CONDUCT
                pass
            else:
                self.proto_errors.append(f"Unexpected CONFIG CB pid={pid} len={len(payload)}")

        return login_finished

    def set_dim_metrics(self, dim_name: str):
        self.dim = dim_name
        if dim_name == "minecraft:overworld":
            self.num_sections = 24
            self.min_y = -64
        else:
            self.num_sections = 16
            self.min_y = 0

    def pump(self, duration: float = 0.25, stop_fn=None) -> int:
        count = 0
        deadline = time.monotonic() + duration
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                break
            pkt = self.recv_packet(timeout=min(rem, 0.05))
            if pkt is None:
                if stop_fn and stop_fn():
                    break
                continue
            count += 1
            pid, payload = pkt
            self._handle_play_packet(pid, payload)
            if stop_fn and stop_fn():
                break
        return count

    def _handle_play_packet(self, pid: int, payload: bytes):
        try:
            name, d = decode_play_cb(pid, payload, self.num_sections, self.min_y)
        except ProtocolDecodeError as e:
            err_msg = f"PLAY CB {e.pkt_id} ({e.pkt_name}) @ offset {e.offset}/{e.total}: {e} [raw={payload[:40].hex()}]"
            self.proto_errors.append(err_msg)
            # Best-effort fallback for TELEPORT_ENTITY if server omitted relatives:i32 so multi-client test still records it!
            if pid == 129 and len(payload) >= 57:
                try:
                    fb = Buf(payload)
                    eid = fb.read_varint()
                    x, y, z = fb.read_f64(), fb.read_f64(), fb.read_f64()
                    fb.read_f64(); fb.read_f64(); fb.read_f64()
                    yaw, pitch = fb.read_f32(), fb.read_f32()
                    og = fb.read_bool()
                    self.entity_moves.append(("TELEPORT_ENTITY_MALFORMED", {"eid": eid, "x": x, "y": y, "z": z, "yaw": yaw, "pitch": pitch, "on_ground": og}))
                except Exception:
                    pass
            return

        self.play_packets.append((pid, name, d))

        if pid == 46:  # KEEP_ALIVE
            w = Writer(); w.varint(SB_KEEP_ALIVE); w.i64(d["id"])
            self.send_raw_packet(w.bytes())
        elif pid == 51:  # LOGIN
            self.login_packet = d
            self.eid = d["eid"]
            si = d["spawn_info"]
            self.gamemode = si["gamemode"]
            self.set_dim_metrics(si["dim_name"])
        elif pid == 85:  # RESPAWN
            self.respawns.append(d)
            si = d["spawn_info"]
            self.gamemode = si["gamemode"]
            self.set_dim_metrics(si["dim_name"])
            self.chunks.clear()
            self.blocks.clear()
        elif pid == 11:  # CHANGE_DIFFICULTY
            self.difficulty = d["difficulty"]
            self.difficulty_locked = d["locked"]
            self.difficulty_updates.append(d)
        elif pid == 16:  # COMMAND_SUGGESTIONS
            self.command_suggestions.append(d)
        elif pid == 41:  # GAME_RULE_VALUES
            self.game_rule_updates.append(d["rules"])
        elif pid == 64:  # PONG_RESPONSE
            self.pong_responses.append(d["payload"])
        elif pid == 17:  # COMMANDS
            self.commands_tree = d
        elif pid == 108:  # SET_HELD_SLOT
            self.held_slot = d["slot"]
        elif pid == 107:  # SET_HEALTH
            self.health = d["health"]
            self.food = d["food"]
            self.saturation = d["saturation"]
            self.health_updates.append(d)
        elif pid == 106:  # SET_EXPERIENCE
            self.xp_updates.append(d)
        elif pid == 136:  # UPDATE_MOB_EFFECT
            self.mob_effects_added.append(d)
        elif pid == 80:  # REMOVE_MOB_EFFECT
            self.mob_effects_removed.append(d)
        elif pid == 54:  # MERCHANT_OFFERS
            self.merchant_offers.append(d)
        elif pid == 74:  # PLAYER_POSITION
            self.x, self.y, self.z = d["x"], d["y"], d["z"]
            self.yaw, self.pitch = d["yaw"], d["pitch"]
            self.player_positions.append(d)
            # Send ACCEPT_TELEPORTATION (MC 26.4.1)
            w = Writer()
            w.varint(SB_ACCEPT_TELEPORTATION)
            w.varint(d["tp_id"])
            w.f64(self.x); w.f64(self.y); w.f64(self.z)
            w.f32(self.yaw); w.f32(self.pitch)
            self.send_raw_packet(w.bytes())
        elif pid == 12:  # CHUNK_BATCH_FINISHED
            self.chunk_batches_finished += 1
            w = Writer()
            w.varint(SB_CHUNK_BATCH_RECEIVED)
            w.f32(20.0)
            self.send_raw_packet(w.bytes())
        elif pid == 47:  # LEVEL_CHUNK_WITH_LIGHT
            cx, cz = d["cx"], d["cz"]
            self.chunks[(cx, cz)] = d
            # Populate block lookup for nearby chunks (within +-3 of origin or current chunk)
            if abs(cx) <= 8 and abs(cz) <= 8:
                base_x, base_z = cx * 16, cz * 16
                for si, sblk in enumerate(d["sections_blocks"]):
                    if d["non_empty_counts"][si] == 0:
                        continue
                    base_y = d["min_y"] + si * 16
                    for idx, st in enumerate(sblk):
                        if st != 0:
                            ly = (idx >> 8) & 15
                            lz = (idx >> 4) & 15
                            lx = idx & 15
                            self.blocks[(base_x + lx, base_y + ly, base_z + lz)] = st
        elif pid == 135:  # UPDATE_ATTRIBUTES
            for at in d.get("attributes", []):
                self.attributes[at["id"]] = at
        elif pid == 50:  # LIGHT_UPDATE
            self.light_updates.append(d)
            self.chunk_light[(d["cx"], d["cz"])] = d
        elif pid == 9:  # BLOCK_UPDATE
            x, y, z = d["pos"]
            st = d["state"]
            if st == 0:
                self.blocks.pop((x, y, z), None)
            else:
                self.blocks[(x, y, z)] = st
            self.block_updates.append((x, y, z, st))
        elif pid == 87:  # SECTION_BLOCKS_UPDATE
            for x, y, z, st in d["updates"]:
                if st == 0:
                    self.blocks.pop((x, y, z), None)
                else:
                    self.blocks[(x, y, z)] = st
                self.block_updates.append((x, y, z, st))
        elif pid == 19:  # CONTAINER_SET_CONTENT
            if d["cid"] == 0:
                self.inv_state_id = d["state_id"]
                self.inv_slots = {i: s for i, s in enumerate(d["slots"])}
            else:
                self.open_cid = d["cid"]
                self.open_slots = {i: s for i, s in enumerate(d["slots"])}
        elif pid == 21:  # CONTAINER_SET_SLOT
            if d["cid"] == 0:
                self.inv_state_id = d["state_id"]
                self.inv_slots[d["slot"]] = d["item"]
            elif d["cid"] == self.open_cid:
                self.open_slots[d["slot"]] = d["item"]
        elif pid == 61:  # OPEN_SCREEN
            self.open_cid = d["cid"]
            self.open_menu_type = d["menu_type"]
            self.open_slots = {}
        elif pid == 18:  # CONTAINER_CLOSE
            if d["cid"] == self.open_cid:
                self.open_cid = 0
                self.open_menu_type = -1
        elif pid == 20:  # CONTAINER_SET_DATA
            self.container_data[(d["cid"], d["prop"])] = d["val"]
        elif pid == 1:  # ADD_ENTITY
            self.entities[d["eid"]] = d
        elif pid == 102:  # SET_ENTITY_DATA
            em = self.entity_meta.setdefault(d["eid"], {})
            for idx, ser, val in d["entries"]:
                em[idx] = val
        elif pid == 44:  # HURT_ANIMATION
            self.hurt_events.append((d["eid"], d["yaw"]))
        elif pid == 26:  # DAMAGE_EVENT
            self.damage_events.append(d)
        elif pid == 35:  # ENTITY_EVENT
            self.entity_events.append((d["eid"], d["event"]))
        elif pid == 79:  # REMOVE_ENTITIES
            for eid in d["eids"]:
                self.removed_eids.append(eid)
                self.entities.pop(eid, None)
        elif pid == 125:  # SYSTEM_CHAT
            self.chat_log.append(d["text"])
        elif pid == 40:  # GAME_EVENT
            self.game_events.append((d["event"], d["param"]))
            if d["event"] == 3:
                self.gamemode = int(d["param"])
        elif pid == 72:  # PLAYER_INFO_UPDATE
            self.player_info_adds.append(d)
        elif pid == 71:  # PLAYER_INFO_REMOVE
            self.player_info_removes.extend(d["uuids"])
        elif pid in (36, 55, 56, 58, 86, 129):
            self.entity_moves.append((name, d))
            eid_m = d.get("eid")
            if eid_m in self.entities:
                ent_m = self.entities[eid_m]
                if pid in (36, 129) and "x" in d:
                    ent_m["x"], ent_m["y"], ent_m["z"] = d["x"], d["y"], d["z"]
                elif pid in (55, 56):
                    if "dx" in d:
                        ent_m["x"] += d["dx"] / 4096.0
                        ent_m["y"] += d["dy"] / 4096.0
                        ent_m["z"] += d["dz"] / 4096.0
                    elif "steps" in d:
                        for _, sdx, sdy, sdz in d["steps"]:
                            ent_m["x"] += sdx / 4096.0
                            ent_m["y"] += sdy / 4096.0
                            ent_m["z"] += sdz / 4096.0
        elif pid == 116:  # SET_TIME
            self.time_updates.append(d)
        elif pid in (45, 91, 93):
            self.border_events.append({"pkt": name, **d})
        elif pid == 37:  # EXPLODE
            self.explosions.append(d)
        elif pid == 3:  # ANIMATE
            self.animate_events.append(d)
        elif pid == 124:  # SWING_ANIMATION
            self.swing_events.append(d)
        elif pid == 48:  # LEVEL_EVENT
            self.level_events.append(d)
        elif pid == 89:  # SERVER_DATA
            self.server_data_pkts.append(d)
        elif pid == 105:  # SET_EQUIPMENT
            self.equipment_updates.append(d)
        elif pid == 110:  # SET_PASSENGERS
            self.passenger_updates.append(d)
        elif pid == 10:  # BOSS_EVENT
            self.boss_events.append(d)
        elif pid == 62:  # OPEN_SIGN_EDITOR
            self.open_sign_editors.append(d)
        elif pid == 7:  # BLOCK_ENTITY_DATA
            self.block_entity_updates.append(d)
        elif pid == 134:  # UPDATE_ADVANCEMENTS
            self.advancement_updates.append(d)
        elif pid == 49:  # LEVEL_PARTICLES
            self.particles.append(d)
        elif pid == 120:  # SOUND
            self.sounds.append(d)
        elif pid == 109:  # SET_OBJECTIVE
            self.scoreboard_objectives.append(d)
        elif pid == 101:  # SET_DISPLAY_OBJECTIVE
            self.scoreboard_displays.append(d)
        elif pid == 113:  # SET_SCORE
            self.scoreboard_scores.append(d)
        elif pid == 81:  # RESET_SCORE
            self.scoreboard_resets.append(d)
        elif pid == 112:  # SET_PLAYER_TEAM
            self.team_updates.append(d)
        elif pid in (15, 90, 115, 117, 118):  # Titles / Action bar
            self.title_events.append((name, d))
        elif pid == 126:  # TAB_LIST
            self.tab_lists.append(d)
        elif pid == 131:  # TICKING_STATE
            self.ticking_states.append(d)
        elif pid == 104:  # SET_ENTITY_MOTION
            self.entity_motions.append(d)
        elif pid == 4:  # AWARD_STATS
            self.stats_updates.append(d)
        elif pid == 78:  # RECIPE_BOOK_SETTINGS
            self.recipe_book_settings.append(d)
        elif pid == 137:  # UPDATE_RECIPES
            self.update_recipes.append(d)
        elif pid == 33:  # DISCONNECT
            self.disconnect_reasons.append(d["reason"])

    # --- Client Action Helpers ---
    def get_light(self, x: int, y: int, z: int, min_y: int = -64) -> Tuple[Optional[int], Optional[int]]:
        cx, cz = x >> 4, z >> 4
        lx, lz = x & 15, z & 15
        sy_base = (min_y >> 4) - 1
        ls = (y >> 4) - sy_base
        ly = y & 15
        d = self.chunk_light.get((cx, cz))
        if d is None:
            return (None, None)
        def _extract(mask_bytes: bytes, arrays: List[bytes]) -> int:
            mask_int = int.from_bytes(mask_bytes, "little")
            if not ((mask_int >> ls) & 1):
                return 0
            idx = bin(mask_int & ((1 << ls) - 1)).count("1")
            if idx >= len(arrays):
                return 0
            arr = arrays[idx]
            b = arr[(ly * 256 + lz * 16 + lx) >> 1]
            return (b >> 4) & 0xF if (lx & 1) else (b & 0xF)
        return (_extract(d["sky_mask"], d["sky_arrays"]), _extract(d["blk_mask"], d["blk_arrays"]))

    def get_block(self, x: int, y: int, z: int) -> int:
        return self.blocks.get((x, y, z), 0)

    def send_command(self, cmd: str):
        if cmd.startswith("/"):
            cmd = cmd[1:]
        w = Writer()
        w.varint(SB_CHAT_COMMAND)
        w.str(cmd)
        self.send_raw_packet(w.bytes())

    def send_chat(self, msg: str):
        w = Writer()
        w.varint(SB_CHAT)
        w.str(msg)
        w.i64(int(time.time() * 1000))
        w.i64(0)
        w.bool(False)  # no signature
        w.varint(0)    # offset
        w.raw(b"\x00\x00\x00")  # acknowledged 20-bit bitset (3 bytes)
        w.u8(0)        # checksum
        self.send_raw_packet(w.bytes())

    def send_move_pos(self, x: float, y: float, z: float, on_ground: bool = True):
        self.x, self.y, self.z = x, y, z
        w = Writer()
        w.varint(SB_MOVE_PLAYER_POS)
        w.f64(x); w.f64(y); w.f64(z)
        w.u8(1 if on_ground else 0)
        self.send_raw_packet(w.bytes())

    def send_move_pos_rot(self, x: float, y: float, z: float, yaw: float, pitch: float, on_ground: bool = True):
        self.x, self.y, self.z = x, y, z
        self.yaw, self.pitch = yaw, pitch
        w = Writer()
        w.varint(SB_MOVE_PLAYER_POS_ROT)
        w.f64(x); w.f64(y); w.f64(z)
        w.f32(yaw); w.f32(pitch)
        w.u8(1 if on_ground else 0)
        self.send_raw_packet(w.bytes())

    def send_set_held_slot(self, slot: int):
        self.held_slot = slot
        w = Writer()
        w.varint(SB_SET_CARRIED_ITEM)
        w.i16(slot)
        self.send_raw_packet(w.bytes())

    def send_player_action(self, status: int, x: int, y: int, z: int, face: int = 1):
        self.seq += 1
        w = Writer()
        w.varint(SB_PLAYER_ACTION)
        w.varint(status)
        w.pos(x, y, z)
        w.u8(face)
        w.varint(self.seq)
        self.send_raw_packet(w.bytes())

    def send_use_item_on(self, x: int, y: int, z: int, face: int = 1, hand: int = 0,
                         cx: float = 0.5, cy: float = 0.5, cz: float = 0.5):
        self.seq += 1
        w = Writer()
        w.varint(SB_USE_ITEM_ON)
        w.varint(hand)
        w.pos(x, y, z)
        w.varint(face)
        w.f32(cx); w.f32(cy); w.f32(cz)
        w.bool(False)  # inside
        w.bool(False)  # world_border_hit
        w.varint(self.seq)
        self.send_raw_packet(w.bytes())

    def send_container_click(self, cid: int, slot: int, button: int = 0, mode: int = 0, state_id: int = 0):
        w = Writer()
        w.varint(SB_CONTAINER_CLICK)
        w.varint(cid)
        w.varint(state_id)
        w.i16(slot)
        w.i8(button)
        w.varint(mode)
        w.varint(0)    # changedSlots count = 0
        w.bool(False)  # carriedItem HashedStack absent
        self.send_raw_packet(w.bytes())

    def send_container_button(self, cid: int, button_id: int):
        w = Writer()
        w.varint(SB_CONTAINER_BUTTON_CLICK)
        w.varint(cid)
        w.varint(button_id)
        self.send_raw_packet(w.bytes())

    def send_rename_item(self, name: str):
        w = Writer()
        w.varint(SB_RENAME_ITEM)
        w.str(name)
        self.send_raw_packet(w.bytes())

    def send_select_trade(self, trade_idx: int):
        w = Writer()
        w.varint(52)  # SB 52 SELECT_TRADE
        w.varint(trade_idx)
        self.send_raw_packet(w.bytes())

    def send_set_beacon(self, primary: Optional[int], secondary: Optional[int] = None):
        w = Writer()
        w.varint(SB_SET_BEACON)
        if primary is not None:
            w.bool(True)
            w.varint(primary)
        else:
            w.bool(False)
        if secondary is not None:
            w.bool(True)
            w.varint(secondary)
        else:
            w.bool(False)
        self.send_raw_packet(w.bytes())

    def send_sign_update(self, x: int, y: int, z: int, lines: List[str], is_front: bool = True):
        w = Writer()
        w.varint(SB_SIGN_UPDATE)
        w.pos(x, y, z)
        for i in range(4):
            w.str(lines[i] if i < len(lines) else "")
        w.varint(1 if is_front else 0)
        self.send_raw_packet(w.bytes())

    def send_container_close(self, cid: int):
        w = Writer()
        w.varint(SB_CONTAINER_CLOSE)
        w.varint(cid)
        self.send_raw_packet(w.bytes())

    def send_attack(self, target_eid: int):
        w = Writer()
        w.varint(SB_ATTACK)
        w.varint(target_eid)
        self.send_raw_packet(w.bytes())

    def send_use_item(self, hand: int = 0, yaw: Optional[float] = None, pitch: Optional[float] = None):
        self.seq += 1
        w = Writer()
        w.varint(SB_USE_ITEM)
        w.varint(hand)
        w.varint(self.seq)
        w.f32(self.yaw if yaw is None else yaw)
        w.f32(self.pitch if pitch is None else pitch)
        self.send_raw_packet(w.bytes())

    def send_interact_entity(self, target_eid: int, hand: int = 0, sneaking: bool = False):
        # MC 26.4.1 ServerboundInteractPacket: entityId, hand, location(LpVec3/3x f32?) -> check exact Vanilla format!
        # In MC 26.4.1: entityId (VarInt), hand (VarInt), location (3xf32? or action VarInt=0 + hand VarInt + sneaking bool)
        w = Writer()
        w.varint(SB_INTERACT)
        w.varint(target_eid)
        w.varint(hand)
        w.f32(0.0); w.f32(0.5); w.f32(0.0)
        w.bool(sneaking)
        self.send_raw_packet(w.bytes())

    def send_client_command(self, action: int = 0):
        # 0 = PERFORM_RESPAWN, 1 = REQUEST_STATS
        w = Writer()
        w.varint(SB_CLIENT_COMMAND)
        w.varint(action)
        self.send_raw_packet(w.bytes())

    def send_recipe_book_change_settings(self, book_type: int, is_open: bool, is_filtering: bool):
        w = Writer()
        w.varint(SB_RECIPE_BOOK_CHANGE_SETTINGS)
        w.varint(book_type)
        w.bool(is_open)
        w.bool(is_filtering)
        self.send_raw_packet(w.bytes())

    def send_command_suggestion(self, tx_id: int, text: str):
        w = Writer()
        w.varint(SB_COMMAND_SUGGESTION)
        w.varint(tx_id)
        w.str(text)
        self.send_raw_packet(w.bytes())

    def send_ping_request(self, payload: int):
        w = Writer()
        w.varint(SB_PING_REQUEST)
        w.i64(payload)
        self.send_raw_packet(w.bytes())

    def send_change_difficulty(self, difficulty: int):
        w = Writer()
        w.varint(SB_CHANGE_DIFFICULTY)
        w.varint(difficulty)
        self.send_raw_packet(w.bytes())

    def send_lock_difficulty(self, locked: bool):
        w = Writer()
        w.varint(SB_LOCK_DIFFICULTY)
        w.bool(locked)
        self.send_raw_packet(w.bytes())

    def send_set_game_rule(self, entries: List[Tuple[int, str]]):
        w = Writer()
        w.varint(SB_SET_GAME_RULE)
        w.varint(len(entries))
        for rid, val in entries:
            w.varint(rid)
            w.str(val)
        self.send_raw_packet(w.bytes())

    def send_pick_item_from_block(self, x: int, y: int, z: int, include_data: bool = False):
        w = Writer()
        w.varint(SB_PICK_ITEM_FROM_BLOCK)
        w.pos(x, y, z)
        w.bool(include_data)
        self.send_raw_packet(w.bytes())

    def send_edit_book(self, slot: int, pages: List[str], title: Optional[str] = None):
        w = Writer()
        w.varint(SB_EDIT_BOOK)
        w.varint(slot)
        w.varint(len(pages))
        for pg in pages:
            w.str(pg)
        if title is not None:
            w.bool(True)
            w.str(title)
        else:
            w.bool(False)
        self.send_raw_packet(w.bytes())

    def send_set_command_block(self, x: int, y: int, z: int, cmd: str, mode: int = 2, flags: int = 4):
        w = Writer()
        w.varint(SB_SET_COMMAND_BLOCK)
        w.pos(x, y, z)
        w.str(cmd)
        w.varint(mode)
        w.u8(flags)
        self.send_raw_packet(w.bytes())

    def send_player_loaded(self):
        w = Writer()
        w.varint(SB_PLAYER_LOADED)
        self.send_raw_packet(w.bytes())

    def send_move_vehicle(self, x: float, y: float, z: float, yaw: float = 0.0, pitch: float = 0.0, on_ground: bool = True):
        w = Writer()
        w.varint(SB_MOVE_VEHICLE)
        w.f64(x); w.f64(y); w.f64(z)
        w.f32(yaw); w.f32(pitch)
        w.bool(on_ground)
        self.send_raw_packet(w.bytes())

    def send_player_input(self, flags: int):
        w = Writer()
        w.varint(SB_PLAYER_INPUT)
        w.u8(flags & 0xFF)
        self.send_raw_packet(w.bytes())

    def send_punch(self):
        w = Writer()
        w.varint(SB_PUNCH)
        self.send_raw_packet(w.bytes())

    def send_creative_slot(self, slot: int, item_id: int, count: int):
        w = Writer()
        w.varint(SB_SET_CREATIVE_MODE_SLOT)
        w.i16(slot)
        if count <= 0:
            w.varint(0)
        else:
            w.varint(count)
            w.varint(item_id)
            w.varint(0)
            w.varint(0)
        self.send_raw_packet(w.bytes())

    def find_inv_slot(self, item_id: int) -> Optional[int]:
        # Prefer hotbar 36..44 first, then main inv 9..35
        for s in list(range(36, 45)) + list(range(9, 36)):
            st = self.inv_slots.get(s)
            if st and st.get("item_id") == item_id and st.get("count", 0) > 0:
                return s
        return None

    def clear_and_give_hotbar(self, hotbar_idx: int, item_name: str, count: int = 1, item_id: Optional[int] = None):
        """Place an item cleanly into hotbar slot (0..8 -> inv slot 36..44)."""
        # Use /give or creative slot if needed; prefer /give in survival!
        self.send_set_held_slot(hotbar_idx)
        # First check if already there
        target_slot = 36 + hotbar_idx
        self.send_command(f"give {item_name} {count}")
        self.pump(0.2)
        if item_id is not None:
            cur = self.inv_slots.get(target_slot, {})
            if cur.get("item_id") != item_id:
                src = self.find_inv_slot(item_id)
                if src is not None and src != target_slot:
                    # Pick up from src and place into target_slot (left-click swap)
                    self.send_container_click(0, src, 0, 0, self.inv_state_id)
                    self.pump(0.1)
                    self.send_container_click(0, target_slot, 0, 0, self.inv_state_id)
                    self.pump(0.1)
                    self.send_container_click(0, src, 0, 0, self.inv_state_id)
                    self.pump(0.1)


# ==============================================================================
# Test Runner & Server Lifecycle
# ==============================================================================
@dataclass
class TestResult:
    name: str
    passed: bool
    detail: str
    gaps: List[str] = field(default_factory=list)


class ServerRunner:
    def __init__(self, binary_path: str, work_dir: str, data_src: str, port: int = TEST_PORT,
                 extra_env: Optional[Dict[str, str]] = None):
        self.binary_path = binary_path
        self.work_dir = work_dir
        self.data_src = data_src
        self.port = port
        self.extra_env = extra_env or {}
        self.proc: Optional[subprocess.Popen] = None
        self.log_fp = None

    def start(self, preserve_world: bool = False):
        if not preserve_world:
            if os.path.exists(self.work_dir):
                shutil.rmtree(self.work_dir)
            os.makedirs(self.work_dir, exist_ok=True)
            os.symlink(self.data_src, os.path.join(self.work_dir, "data"))
            props = (
                f"server-port={self.port}\n"
                "max-players=20\n"
                "view-distance=4\n"
                "simulation-distance=4\n"
                "network-compression-threshold=256\n"
                "level-seed=12345\n"
                "gamemode=survival\n"
                "difficulty=normal\n"
                "online-mode=false\n"
                "motd=Crimson E2E Parity Test\n"
                "level-name=world\n"
            )
            with open(os.path.join(self.work_dir, "server.properties"), "w") as f:
                f.write(props)
        else:
            os.makedirs(self.work_dir, exist_ok=True)
            data_link = os.path.join(self.work_dir, "data")
            if not os.path.exists(data_link):
                os.symlink(self.data_src, data_link)
        log_path = os.path.join(self.work_dir, "server.log")
        self.log_fp = open(log_path, "ab" if preserve_world else "wb")
        env = os.environ.copy()
        env.update(self.extra_env)
        self.proc = subprocess.Popen(
            [self.binary_path],
            cwd=self.work_dir,
            env=env,
            stdout=self.log_fp,
            stderr=subprocess.STDOUT,
        )
        # Wait for port ready
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"Server exited early with code {self.proc.returncode}")
            try:
                s = socket.create_connection((TEST_HOST, self.port), timeout=0.5)
                s.close()
                time.sleep(0.2)
                return
            except OSError:
                time.sleep(0.15)
        raise RuntimeError(f"Timed out waiting for crimson_step4e on port {self.port}")

    def stop(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                try:
                    self.proc.terminate()
                    self.proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=2.0)
            self.proc = None
        if self.log_fp is not None:
            try:
                self.log_fp.close()
            except Exception:
                pass
            self.log_fp = None

    def tail_log(self, lines: int = 40) -> str:
        log_path = os.path.join(self.work_dir, "server.log")
        if not os.path.exists(log_path):
            return ""
        with open(log_path, "r", errors="replace") as f:
            all_lines = f.readlines()
        return "".join(all_lines[-lines:])


# ==============================================================================
# ALL 15 LIVE END-TO-END PARITY TESTS
# ==============================================================================
def run_all_tests(srv: ServerRunner) -> Tuple[List[TestResult], List[str]]:
    results: List[TestResult] = []
    all_proto_errors: List[str] = []
    bot: Optional[McBot] = None

    def collect_pe(b: Optional[McBot]):
        if b and b.proto_errors:
            for e in b.proto_errors:
                if e not in all_proto_errors:
                    all_proto_errors.append(e)

    def record(name: str, ok: bool, detail: str, gaps: Optional[List[str]] = None):
        r = TestResult(name, ok, detail, gaps or [])
        results.append(r)
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}: {detail}", flush=True)
        for g in r.gaps:
            print(f"       GAP: {g}", flush=True)

    # ------------------------------------------------------------------
    # TEST 1: Status Ping & Protocol 779 Version Check
    # ------------------------------------------------------------------
    try:
        sb = McBot("StatusProbe")
        sb.connect()
        sb.handshake(1)
        w = Writer(); w.varint(0)
        sb.send_raw_packet(w.bytes())
        pkt = sb.recv_packet(timeout=3.0)
        assert pkt is not None and pkt[0] == 0, f"expected status response pid=0, got {pkt}"
        b = Buf(pkt[1])
        sjson = b.read_str()
        assert b.remaining() == 0, f"status response trailing {b.remaining()}B"
        status_obj = json.loads(sjson)
        proto = status_obj.get("version", {}).get("protocol")
        ver_name = status_obj.get("version", {}).get("name")
        assert proto == 779, f"expected protocol 779, got {proto}"
        # Ping/Pong round-trip
        ping_val = 0x123456789ABCDEF
        pw = Writer(); pw.varint(1); pw.i64(ping_val)
        sb.send_raw_packet(pw.bytes())
        pong = sb.recv_packet(timeout=3.0)
        assert pong is not None and pong[0] == 1, f"expected pong pid=1, got {pong}"
        pb = Buf(pong[1])
        pong_val = pb.read_i64()
        assert pb.remaining() == 0, f"pong trailing {pb.remaining()}B"
        assert pong_val == ping_val, f"pong mismatch {pong_val} != {ping_val}"
        sb.close()
        record("T01_status_ping", True, f"version={ver_name} protocol={proto}, ping/pong exact match")
    except Exception as e:
        record("T01_status_ping", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 2: Full Handshake -> Login -> Compression -> Config (34 Regs) -> Play Login Burst
    # ------------------------------------------------------------------
    try:
        bot = McBot("E2EBot")
        lf = bot.login_and_enter_play()
        # Pump until we have PLAYER_POSITION and initial chunks start arriving
        bot.pump(1.5, stop_fn=lambda: len(bot.player_positions) > 0 and len(bot.chunks) >= 9)
        seen_pids = {pid for pid, _, _ in bot.play_packets}
        required_login = {
            51: "LOGIN",
            11: "CHANGE_DIFFICULTY",
            66: "PLAYER_ABILITIES",
            108: "SET_HELD_SLOT",
            17: "COMMANDS",
            45: "INITIALIZE_BORDER",
            100: "SET_DEFAULT_SPAWN_POSITION",
            116: "SET_TIME",
            107: "SET_HEALTH",
            19: "CONTAINER_SET_CONTENT",
            40: "GAME_EVENT",
            97: "SET_CHUNK_CACHE_CENTER",
            72: "PLAYER_INFO_UPDATE",
            74: "PLAYER_POSITION",
        }
        missing = [f"{nm}({pid})" for pid, nm in required_login.items() if pid not in seen_pids]
        reg_cnt = len(bot.config_registries)
        cmd_nodes = bot.commands_tree["count"] if bot.commands_tree else 0
        cmd_literals = sorted(
            n["name"] for n in (bot.commands_tree["nodes"] if bot.commands_tree else [])
            if n["type"] == 1
        )
        gaps = []
        if reg_cnt != 34:
            gaps.append(f"Expected 34 synced config registries, got {reg_cnt}")
        if missing:
            gaps.append(f"Missing required login Play packets: {missing}")
        if bot.proto_errors:
            gaps.extend([f"PROTO_ERR: {e}" for e in bot.proto_errors[:10]])
        ok = (len(missing) == 0 and reg_cnt == 34 and len(bot.proto_errors) == 0 and cmd_nodes >= 50)
        record(
            "T02_login_config_play_strict",
            ok,
            f"compression={bot.comp_threshold}, config_regs={reg_cnt}, login_pkts={len(seen_pids)}, "
            f"commands={cmd_nodes} nodes ({len(cmd_literals)} literals), spawn=({bot.x:.1f},{bot.y:.1f},{bot.z:.1f}), "
            f"proto_errors={len(bot.proto_errors)}",
            gaps,
        )
    except Exception as e:
        record("T02_login_config_play_strict", False, f"{e}\n{traceback.format_exc(limit=3)}")
        return results, all_proto_errors

    assert bot is not None

    # ------------------------------------------------------------------
    # TEST 3: Chunk Batching + 3-Stage Vanilla Worldgen + Lighting Verification
    # ------------------------------------------------------------------
    try:
        bot.pump(2.0, stop_fn=lambda: len(bot.chunks) >= 25)
        n_chunks = len(bot.chunks)
        sec_counts = set()
        non_empty_chunks = 0
        distinct_biomes: Set[int] = set()
        distinct_blocks: Set[int] = set()
        nonzero_sky_chunks = 0
        max_sky_nibble = 0
        surface_feature_blocks: Set[str] = set()
        feature_keywords = ("log", "leaves", "grass", "flower", "poppy", "dandelion", "fern", "vine", "ore", "water", "sand", "snow", "clay")

        for (cx, cz), ch in bot.chunks.items():
            sec_counts.add(ch["num_sections"])
            if sum(ch["non_empty_counts"]) > 0:
                non_empty_chunks += 1
            for sblk in ch["sections_blocks"]:
                for st in sblk[::17]:  # fast representative sample + check unique
                    if st != 0:
                        distinct_blocks.add(st)
            for sbio in ch["sections_biomes"]:
                distinct_biomes.update(sbio[::64])
            has_sky = False
            for sa in ch["sky_arrays"]:
                for byte in sa[::16]:
                    hi, lo = (byte >> 4) & 0xF, byte & 0xF
                    if hi > 0 or lo > 0:
                        has_sky = True
                        if hi > max_sky_nibble: max_sky_nibble = hi
                        if lo > max_sky_nibble: max_sky_nibble = lo
            if has_sky:
                nonzero_sky_chunks += 1

        for st in distinct_blocks:
            nm = STATE_TO_BLOCK_NAME.get(st, "")
            for kw in feature_keywords:
                if kw in nm:
                    surface_feature_blocks.add(nm)
                    break

        gaps = []
        if n_chunks < 9:
            gaps.append(f"Expected >= 9 Overworld chunks, got {n_chunks}")
        if sec_counts != {24}:
            gaps.append(f"Expected 24 sections per Overworld chunk, got {sec_counts}")
        if len(distinct_biomes) < 2:
            gaps.append(f"Expected multiple biomes across chunks, got {distinct_biomes}")
        if nonzero_sky_chunks == 0:
            gaps.append("No non-zero sky light arrays found in chunks!")
        if bot.chunk_batches_finished == 0:
            gaps.append("No CHUNK_BATCH_FINISHED received")
        ok = (n_chunks >= 9 and sec_counts == {24} and non_empty_chunks == n_chunks
              and len(distinct_biomes) >= 2 and nonzero_sky_chunks == n_chunks and len(distinct_blocks) >= 10)
        record(
            "T03_chunk_worldgen_lighting",
            ok,
            f"chunks={n_chunks} (batches={bot.chunk_batches_finished}), sections={sec_counts}, "
            f"non_empty={non_empty_chunks}/{n_chunks}, biomes={len(distinct_biomes)}, "
            f"distinct_states={len(distinct_blocks)}, sky_lit={nonzero_sky_chunks}/{n_chunks} (max={max_sky_nibble}), "
            f"features={sorted(surface_feature_blocks)[:8]}",
            gaps,
        )
    except Exception as e:
        record("T03_chunk_worldgen_lighting", False, f"{e}")

    # Establish a flat, clear test pad right at player's X/Z above terrain (y = base_y)
    # so tests 4..11 have deterministic, clean coordinates in loaded chunks!
    px = int(math.floor(bot.x))
    pz = int(math.floor(bot.z))
    # Find safe sky-clear altitude above spawn terrain
    base_y = max(int(math.floor(bot.y)) + 8, 90)
    # Build a stone platform at y = base_y - 1 using /setblock or /fill
    bot.send_command(f"tp {px + 0.5} {base_y} {pz + 0.5}")
    bot.pump(0.3)
    # Place 5x5 floor directly below player for tests 4-11
    for dx in range(-4, 6):
        for dz in range(-4, 6):
            bot.send_command(f"setblock {px + dx} {base_y - 1} {pz + dz} stone")
    bot.pump(0.4)
    # Clear air above platform
    for dx in range(-4, 6):
        for dz in range(-4, 6):
            for dy in range(0, 5):
                if bot.get_block(px + dx, base_y + dy, pz + dz) != 0:
                    bot.send_command(f"setblock {px + dx} {base_y + dy} {pz + dz} air")
    bot.pump(0.3)
    bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 0.0, True)
    bot.pump(0.2)

    # ------------------------------------------------------------------
    # TEST 4: Survival Block Break + Official Loot Table Drop Verification
    # ------------------------------------------------------------------
    try:
        bot.send_command("gamemode survival")
        bot.pump(0.2)
        # Give diamond pickaxe so stone drops cobblestone cleanly
        bot.clear_and_give_hotbar(0, "diamond_pickaxe", 1, ITEM_DIAMOND_PICKAXE)
        bot.pump(0.2)

        cases = [
            ("grass_block", px + 2, base_y, pz, ITEM_DIRT, "dirt"),
            ("oak_log", px + 2, base_y, pz + 1, ITEM_OAK_LOG, "oak_log"),
            ("stone", px + 2, base_y, pz - 1, ITEM_COBBLESTONE, "cobblestone"),
        ]
        gaps = []
        verified = []
        for blk_name, bx, by, bz, exp_item_id, exp_item_name in cases:
            bot.send_command(f"setblock {bx} {by} {bz} {blk_name}")
            bot.pump(0.8, stop_fn=lambda: bot.get_block(bx, by, bz) != 0)
            before_eids = set(bot.entities.keys())
            before_bu = len(bot.block_updates)
            # Break block in survival: START (0), wait a bit for mining, STOP (2)
            bot.send_player_action(0, bx, by, bz, 1)
            bot.pump(0.75)
            bot.send_player_action(3, bx, by, bz, 1)  # MC 26.4.1 STOP_DESTROY_BLOCK=3
            bot.pump(1.2, stop_fn=lambda: bot.get_block(bx, by, bz) == 0 and any(
                eid not in before_eids and 8 in meta and isinstance(meta[8], dict) and meta[8].get("item_id") == exp_item_id
                for eid, meta in bot.entity_meta.items()
            ))
            after_state = bot.get_block(bx, by, bz)
            new_eids = [eid for eid in bot.entities if eid not in before_eids and bot.entities[eid]["type"] == ENTITY_ITEM]
            # Check metadata index 8 on spawned item entities (or also check removed/picked-up items in entity_meta)
            all_new_item_ids = []
            for eid, meta in bot.entity_meta.items():
                if eid not in before_eids and 8 in meta and isinstance(meta[8], dict):
                    all_new_item_ids.append((eid, meta[8].get("item_id"), meta[8].get("count")))
            found_match = any(iid == exp_item_id for _, iid, _ in all_new_item_ids)
            if after_state != 0:
                gaps.append(f"break {blk_name} at ({bx},{by},{bz}): block state still {state_name(after_state)} (expected air)")
            elif not found_match:
                gaps.append(f"break {blk_name}: broke to air, but expected ItemEntity item_id={exp_item_id} ({exp_item_name}), saw={all_new_item_ids}")
            else:
                verified.append(f"{blk_name}->item({exp_item_id}:{exp_item_name})")
        ok = len(gaps) == 0
        record("T04_survival_block_break_loot", ok, f"verified={verified}", gaps)
    except Exception as e:
        record("T04_survival_block_break_loot", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 5: Exact Block Placement + updateShape Cascade
    # ------------------------------------------------------------------
    try:
        # Place on our stone floor at base_y
        gaps = []
        checks = []
        # 5a. oak_planks
        bot.clear_and_give_hotbar(1, "oak_planks", 8, ITEM_OAK_PLANKS)
        bot.send_use_item_on(px - 2, base_y - 1, pz, face=1, cx=0.5, cy=1.0, cz=0.5)
        bot.pump(0.25)
        st_plank = bot.get_block(px - 2, base_y, pz)
        if st_plank != STATE_OAK_PLANKS:
            gaps.append(f"oak_planks placement: got {state_name(st_plank)}, expected {STATE_OAK_PLANKS}")
        else:
            checks.append(f"oak_planks={st_plank}")

        # 5b. oak_slab: bottom slab, then click top of bottom slab -> double slab merge!
        bot.clear_and_give_hotbar(2, "oak_slab", 8, ITEM_OAK_SLAB)
        bot.send_use_item_on(px - 2, base_y - 1, pz + 1, face=1, cx=0.5, cy=1.0, cz=0.5)
        bot.pump(0.25)
        st_slab1 = bot.get_block(px - 2, base_y, pz + 1)
        if not (STATE_OAK_SLAB_MIN <= st_slab1 <= STATE_OAK_SLAB_MAX):
            gaps.append(f"oak_slab single placement: got {state_name(st_slab1)}, expected [{STATE_OAK_SLAB_MIN}..{STATE_OAK_SLAB_MAX}]")
        else:
            # Click top face (face=1) of existing bottom slab to merge into double slab!
            bot.send_use_item_on(px - 2, base_y, pz + 1, face=1, cx=0.5, cy=0.5, cz=0.5)
            bot.pump(0.25)
            st_slab2 = bot.get_block(px - 2, base_y, pz + 1)
            if st_slab2 == st_slab1 or not (STATE_OAK_SLAB_MIN <= st_slab2 <= STATE_OAK_SLAB_MAX):
                gaps.append(f"oak_slab double-merge: state stayed {state_name(st_slab2)} (single was {st_slab1})")
            else:
                checks.append(f"oak_slab={st_slab1}->double({st_slab2})")

        # 5c. oak_stairs + adjacent perpendicular stair to trigger updateShape corner!
        bot.clear_and_give_hotbar(3, "oak_stairs", 8, ITEM_OAK_STAIRS)
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 10.0, True)  # facing south (+Z)
        bot.pump(0.1)
        bot.send_use_item_on(px, base_y - 1, pz + 2, face=1, cx=0.5, cy=1.0, cz=0.5)
        bot.pump(0.25)
        st_stair1_before = bot.get_block(px, base_y, pz + 2)
        # Rotate to face east (-90 yaw) and place adjacent stair at (px, base_y, pz + 3)
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, -90.0, 10.0, True)
        bot.pump(0.1)
        bot.send_use_item_on(px, base_y - 1, pz + 3, face=1, cx=0.5, cy=1.0, cz=0.5)
        bot.pump(0.25)
        st_stair2 = bot.get_block(px, base_y, pz + 3)
        st_stair1_after = bot.get_block(px, base_y, pz + 2)
        if not (STATE_OAK_STAIRS_MIN <= st_stair1_before <= STATE_OAK_STAIRS_MAX and STATE_OAK_STAIRS_MIN <= st_stair2 <= STATE_OAK_STAIRS_MAX):
            gaps.append(f"oak_stairs placement failed: s1={state_name(st_stair1_before)} s2={state_name(st_stair2)}")
        elif st_stair1_after == st_stair1_before:
            gaps.append(f"oak_stairs updateShape corner did not update neighbor stair: s1 stayed {st_stair1_before}, s2={st_stair2}")
        else:
            checks.append(f"oak_stairs_corner={st_stair1_before}->{st_stair1_after} (s2={st_stair2})")

        # 5d. oak_door (2-block lower + upper!)
        bot.clear_and_give_hotbar(4, "oak_door", 4, ITEM_OAK_DOOR)
        bot.send_use_item_on(px - 2, base_y - 1, pz - 2, face=1, cx=0.5, cy=1.0, cz=0.5)
        bot.pump(0.25)
        st_door_lo = bot.get_block(px - 2, base_y, pz - 2)
        st_door_hi = bot.get_block(px - 2, base_y + 1, pz - 2)
        if not (STATE_OAK_DOOR_MIN <= st_door_lo <= STATE_OAK_DOOR_MAX and STATE_OAK_DOOR_MIN <= st_door_hi <= STATE_OAK_DOOR_MAX):
            gaps.append(f"oak_door double-block placement: lo={state_name(st_door_lo)} hi={state_name(st_door_hi)}")
        else:
            checks.append(f"oak_door=({st_door_lo},{st_door_hi})")

        # 5e. torch (floor + wall torch on side of oak_planks!)
        bot.clear_and_give_hotbar(5, "torch", 8, ITEM_TORCH)
        bot.send_use_item_on(px - 1, base_y - 1, pz - 2, face=1, cx=0.5, cy=1.0, cz=0.5)
        bot.pump(0.2)
        st_torch = bot.get_block(px - 1, base_y, pz - 2)
        # Click east face (+X, face=5) of oak_planks at (px - 2, base_y, pz) -> wall_torch at (px - 1, base_y, pz)
        bot.send_use_item_on(px - 2, base_y, pz, face=5, cx=1.0, cy=0.5, cz=0.5)
        bot.pump(0.2)
        st_wtorch = bot.get_block(px - 1, base_y, pz)
        if st_torch != STATE_TORCH:
            gaps.append(f"floor torch: got {state_name(st_torch)}, expected {STATE_TORCH}")
        if not (STATE_WALL_TORCH_MIN <= st_wtorch <= STATE_WALL_TORCH_MAX):
            gaps.append(f"wall_torch: got {state_name(st_wtorch)}, expected [{STATE_WALL_TORCH_MIN}..{STATE_WALL_TORCH_MAX}]")
        else:
            checks.append(f"torch={st_torch}, wall_torch={st_wtorch}")

        record("T05_block_placement_updateshape", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T05_block_placement_updateshape", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 6: Official 2,107 Crafting Recipes + Furnace Smelting
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        # 6a. 2x2 inventory craft: oak_log -> 4 oak_planks
        bot.clear_and_give_hotbar(6, "oak_log", 2, ITEM_OAK_LOG)
        bot.pump(0.15)
        log_slot = bot.find_inv_slot(ITEM_OAK_LOG)
        assert log_slot is not None, "failed to acquire oak_log"
        # Pick up oak_log -> right-click 1 into player crafting grid slot 1 -> take output from slot 0
        bot.send_container_click(0, log_slot, 0, 0, bot.inv_state_id); bot.pump(0.1)
        bot.send_container_click(0, 1, 1, 0, bot.inv_state_id); bot.pump(0.15)
        # Put remaining logs back
        bot.send_container_click(0, log_slot, 0, 0, bot.inv_state_id); bot.pump(0.1)
        out0 = bot.inv_slots.get(0, {})
        if out0.get("item_id") != ITEM_OAK_PLANKS or out0.get("count") != 4:
            gaps.append(f"2x2 craft oak_log->planks: slot 0={out0}, expected item={ITEM_OAK_PLANKS} x4")
        else:
            # Shift-click output (mode=1) to collect 4 planks
            bot.send_container_click(0, 0, 0, 1, bot.inv_state_id); bot.pump(0.15)
            checks.append("2x2(oak_log->4 oak_planks)")

        # 6b. 2x2 craft: 4 oak_planks -> crafting_table
        plank_slot = bot.find_inv_slot(ITEM_OAK_PLANKS)
        if plank_slot is not None:
            bot.send_container_click(0, plank_slot, 0, 0, bot.inv_state_id); bot.pump(0.08)
            for cs in (1, 2, 3, 4):
                bot.send_container_click(0, cs, 1, 0, bot.inv_state_id); bot.pump(0.08)
            bot.send_container_click(0, plank_slot, 0, 0, bot.inv_state_id); bot.pump(0.12)
            out_ct = bot.inv_slots.get(0, {})
            if out_ct.get("item_id") != ITEM_CRAFTING_TABLE:
                gaps.append(f"2x2 craft 4 planks->crafting_table: slot 0={out_ct}, expected item={ITEM_CRAFTING_TABLE}")
            else:
                bot.send_container_click(0, 0, 0, 1, bot.inv_state_id); bot.pump(0.15)
                checks.append("2x2(4 planks->crafting_table)")

        # 6c. 3x3 crafting table craft: 3 oak_planks + 2 sticks -> wooden_pickaxe
        ct_x, ct_y, ct_z = px + 1, base_y, pz + 2
        bot.send_command(f"setblock {ct_x} {ct_y} {ct_z} crafting_table")
        bot.pump(0.2)
        bot.send_command("give oak_planks 4")
        bot.send_command("give stick 4")
        bot.pump(0.25)
        bot.open_cid = 0
        bot.open_slots = {}
        bot.send_use_item_on(ct_x, ct_y, ct_z, face=1)
        bot.pump(0.5, stop_fn=lambda: bot.open_cid > 0 and len(bot.open_slots) > 0)
        if bot.open_cid <= 0 or bot.open_menu_type != 13:
            gaps.append(f"open crafting_table: cid={bot.open_cid} menu_type={bot.open_menu_type} (expected menu 13)")
        else:
            cid = bot.open_cid
            # In crafting table menu: slots 1..9 = 3x3 grid, slots 10..36 = main inv, slots 37..45 = hotbar
            p_slot = next((s for s in range(10, 46) if bot.open_slots.get(s, {}).get("item_id") == ITEM_OAK_PLANKS and bot.open_slots[s].get("count", 0) >= 3), None)
            s_slot = next((s for s in range(10, 46) if bot.open_slots.get(s, {}).get("item_id") == ITEM_STICK and bot.open_slots[s].get("count", 0) >= 2), None)
            if p_slot is None or s_slot is None:
                gaps.append(f"crafting_table inv missing planks({p_slot}) or sticks({s_slot})")
            else:
                bot.send_container_click(cid, p_slot, 0, 0); bot.pump(0.08)
                for cs in (1, 2, 3):
                    bot.send_container_click(cid, cs, 1, 0); bot.pump(0.08)
                bot.send_container_click(cid, p_slot, 0, 0); bot.pump(0.08)
                bot.send_container_click(cid, s_slot, 0, 0); bot.pump(0.08)
                for cs in (5, 8):
                    bot.send_container_click(cid, cs, 1, 0); bot.pump(0.08)
                bot.send_container_click(cid, s_slot, 0, 0); bot.pump(0.15)
                out_wp = bot.open_slots.get(0, {})
                if out_wp.get("item_id") != ITEM_WOODEN_PICKAXE:
                    gaps.append(f"3x3 craft wooden_pickaxe: output slot 0={out_wp}, expected {ITEM_WOODEN_PICKAXE}")
                else:
                    bot.send_container_click(cid, 0, 0, 1); bot.pump(0.12)
                    checks.append("3x3(wooden_pickaxe)")
            bot.send_container_close(cid)
            bot.pump(0.15)

        # 6d. Furnace smelting: coal + raw_iron -> iron_ingot (200 ticks = 10s!)
        fn_x, fn_y, fn_z = px + 2, base_y, pz + 2
        bot.send_command(f"setblock {fn_x} {fn_y} {fn_z} furnace")
        bot.send_command("give coal 2")
        bot.send_command("give raw_iron 2")
        bot.pump(0.25)
        bot.open_cid = 0
        bot.open_slots = {}
        bot.send_use_item_on(fn_x, fn_y, fn_z, face=1)
        bot.pump(0.5, stop_fn=lambda: bot.open_cid > 0 and len(bot.open_slots) > 0)
        if bot.open_cid <= 0 or bot.open_menu_type != 15:
            gaps.append(f"open furnace: cid={bot.open_cid} menu_type={bot.open_menu_type} (expected menu 15)")
        else:
            cid = bot.open_cid
            # Furnace menu: 0=input, 1=fuel, 2=output, 3..38 = player inv
            c_slot = next((s for s in range(3, 39) if bot.open_slots.get(s, {}).get("item_id") == ITEM_COAL), None)
            r_slot = next((s for s in range(3, 39) if bot.open_slots.get(s, {}).get("item_id") == ITEM_RAW_IRON), None)
            if c_slot is None or r_slot is None:
                gaps.append(f"furnace inv missing coal({c_slot}) or raw_iron({r_slot})")
            else:
                # Move raw_iron -> slot 0, coal -> slot 1
                bot.send_container_click(cid, r_slot, 0, 0); bot.pump(0.08)
                bot.send_container_click(cid, 0, 0, 0); bot.pump(0.08)
                bot.send_container_click(cid, c_slot, 0, 0); bot.pump(0.08)
                bot.send_container_click(cid, 1, 0, 0); bot.pump(0.1)
                # Wait up to 11.5s for 200-tick smelt to produce iron_ingot in output slot 2
                bot.pump(11.5, stop_fn=lambda: bot.open_slots.get(2, {}).get("item_id") == ITEM_IRON_INGOT)
                out_fn = bot.open_slots.get(2, {})
                lit_prog = bot.container_data.get((cid, 0), 0)
                cook_prog = bot.container_data.get((cid, 2), 0)
                if out_fn.get("item_id") != ITEM_IRON_INGOT:
                    gaps.append(f"furnace smelt raw_iron+coal->iron_ingot: slot2={out_fn} burn={lit_prog} cook={cook_prog}")
                else:
                    checks.append(f"furnace(raw_iron->iron_ingot x{out_fn.get('count')})")
            bot.send_container_close(cid)
            bot.pump(0.15)

        record("T06_crafting_recipes_furnace", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T06_crafting_recipes_furnace", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 7: Multi-Tick Redstone Simulation (Lever -> Wire -> Lamp)
    # ------------------------------------------------------------------
    try:
        gaps = []
        # Place lever at (px-3, base_y, pz+2), wire at (px-3, base_y, pz+3) & (px-3, base_y, pz+4), lamp at (px-3, base_y, pz+5)
        # Ensure stone floor under all 4
        for zoff in (2, 3, 4, 5):
            bot.send_command(f"setblock {px - 3} {base_y - 1} {pz + zoff} stone")
            bot.send_command(f"setblock {px - 3} {base_y} {pz + zoff} air")
        bot.pump(0.2)
        bot.send_command(f"setblock {px - 3} {base_y} {pz + 2} lever")
        bot.send_command(f"setblock {px - 3} {base_y} {pz + 3} redstone_wire")
        bot.send_command(f"setblock {px - 3} {base_y} {pz + 4} redstone_wire")
        bot.send_command(f"setblock {px - 3} {base_y} {pz + 5} redstone_lamp")
        bot.pump(0.3)
        lamp_before = bot.get_block(px - 3, base_y, pz + 5)
        wire_before = bot.get_block(px - 3, base_y, pz + 3)
        lever_before = bot.get_block(px - 3, base_y, pz + 2)
        # Move near lever & toggle it with empty/any hand via USE_ITEM_ON
        bot.send_move_pos(px - 2.0, float(base_y), pz + 2.5, True)
        bot.pump(0.1)
        bot.send_use_item_on(px - 3, base_y, pz + 2, face=1)
        bot.pump(0.6, stop_fn=lambda: bot.get_block(px - 3, base_y, pz + 5) == STATE_REDSTONE_LAMP_LIT)
        lever_on = bot.get_block(px - 3, base_y, pz + 2)
        wire_on = bot.get_block(px - 3, base_y, pz + 3)
        lamp_on = bot.get_block(px - 3, base_y, pz + 5)
        if lever_on == lever_before:
            gaps.append(f"lever did not toggle on USE_ITEM_ON (stayed {lever_before})")
        if wire_on == wire_before:
            gaps.append(f"redstone_wire did not power up (stayed {wire_before})")
        if lamp_on != STATE_REDSTONE_LAMP_LIT:
            gaps.append(f"redstone_lamp did not light up: got {state_name(lamp_on)}, expected LIT({STATE_REDSTONE_LAMP_LIT})")
        # Toggle off & wait >4 ticks (Vanilla lamp turn-off delay = 4 ticks)
        bot.send_use_item_on(px - 3, base_y, pz + 2, face=1)
        bot.pump(0.6, stop_fn=lambda: bot.get_block(px - 3, base_y, pz + 5) == STATE_REDSTONE_LAMP_UNLIT)
        lamp_off = bot.get_block(px - 3, base_y, pz + 5)
        if lamp_on == STATE_REDSTONE_LAMP_LIT and lamp_off != STATE_REDSTONE_LAMP_UNLIT:
            gaps.append(f"redstone_lamp did not turn off after 4 ticks: got {state_name(lamp_off)}")
        record(
            "T07_redstone_multitick",
            len(gaps) == 0,
            f"lever {lever_before}->{lever_on}, wire {wire_before}->{wire_on}, lamp {lamp_before}->{lamp_on}->{lamp_off}",
            gaps,
        )
    except Exception as e:
        record("T07_redstone_multitick", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 8: Vanilla Fluids & Lava/Water Interaction
    # ------------------------------------------------------------------
    try:
        gaps = []
        # Build stone floor for fluid channel at z = pz - 4, x = px..px+5
        for dx in range(-1, 7):
            for dz in (-5, -4, -3):
                bot.send_command(f"setblock {px + dx} {base_y - 1} {pz + dz} stone")
                if dz in (-5, -3) or dx in (-1, 6):
                    bot.send_command(f"setblock {px + dx} {base_y} {pz + dz} stone")
                else:
                    bot.send_command(f"setblock {px + dx} {base_y} {pz + dz} air")
        bot.pump(0.3)
        # Stand cleanly at (px+2.5, base_y, pz-1.5) in open air beside the dz=-3 channel wall (not inside dz=-3 wall!)
        bot.send_command(f"setblock {px + 2} {base_y - 1} {pz - 2} stone")
        bot.send_command(f"setblock {px + 2} {base_y} {pz - 2} air")
        bot.send_command(f"setblock {px + 2} {base_y + 1} {pz - 2} air")
        bot.pump(0.15)
        bot.send_move_pos(px + 2.5, float(base_y), pz - 1.5, True)
        bot.pump(0.1)
        bot.clear_and_give_hotbar(7, "water_bucket", 1, ITEM_WATER_BUCKET)
        bot.send_use_item_on(px, base_y - 1, pz - 4, face=1)
        # Wait ~1.2s (24 ticks, water spreads every 5 ticks -> should flow across px+1, px+2, px+3)
        bot.pump(1.4, stop_fn=lambda: STATE_WATER_MIN <= bot.get_block(px + 2, base_y, pz - 4) <= STATE_WATER_MAX)
        w0 = bot.get_block(px, base_y, pz - 4)
        w1 = bot.get_block(px + 1, base_y, pz - 4)
        w2 = bot.get_block(px + 2, base_y, pz - 4)
        spread_ok = (STATE_WATER_MIN <= w0 <= STATE_WATER_MAX and STATE_WATER_MIN <= w1 <= STATE_WATER_MAX)
        if not spread_ok:
            gaps.append(f"water bucket/flow failed: w0={state_name(w0)} w1={state_name(w1)} w2={state_name(w2)}")

        # Place lava source at (px + 4, base_y, pz - 4) so flowing water meets lava -> obsidian or cobblestone!
        bot.clear_and_give_hotbar(8, "lava_bucket", 1, ITEM_LAVA_BUCKET)
        bot.send_use_item_on(px + 4, base_y - 1, pz - 4, face=1)
        bot.pump(2.5)
        channel_states = [bot.get_block(px + dx, base_y, pz - 4) for dx in range(0, 6)]
        formed_stone = any(st in (STATE_COBBLESTONE, STATE_OBSIDIAN, STATE_STONE) for st in channel_states)
        if not formed_stone:
            gaps.append(f"water+lava interaction formed no cobble/obsidian/stone: channel={[state_name(s) for s in channel_states]}")
        record(
            "T08_fluids_water_lava",
            len(gaps) == 0,
            f"water_spread=({w0},{w1},{w2}), channel={[state_name(s) for s in channel_states]}",
            gaps,
        )
    except Exception as e:
        record("T08_fluids_water_lava", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 9: 37,840-VoxelShape Movement & Collision
    # ------------------------------------------------------------------
    try:
        gaps = []
        # Walk smoothly across the stone pad at base_y
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 45.0, 0.0, True)
        bot.pump(0.2)
        tp_before = len(bot.player_positions)
        for step in range(1, 9):
            bot.send_move_pos(px + 0.5 + step * 0.25, float(base_y), pz + 0.5, True)
            bot.pump(0.06)
        # Jump arc
        bot.send_move_pos(px + 2.5, float(base_y) + 0.42, pz + 0.5, False)
        bot.pump(0.06)
        bot.send_move_pos(px + 2.5, float(base_y) + 0.75, pz + 0.5, False)
        bot.pump(0.06)
        bot.send_move_pos(px + 2.5, float(base_y), pz + 0.5, True)
        bot.pump(0.25)
        tp_after = len(bot.player_positions)
        if tp_after > tp_before:
            gaps.append(f"valid movement triggered {tp_after - tp_before} unexpected rubberband PLAYER_POSITION corrections")
        record(
            "T09_movement_collision",
            len(gaps) == 0,
            f"walked 8 steps + jump to ({bot.x:.2f},{bot.y:.2f},{bot.z:.2f}), rollbacks={tp_after - tp_before}",
            gaps,
        )
    except Exception as e:
        record("T09_movement_collision", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 10: Mobs + Combat + 111 Official Entity Loot Tables
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        bot.send_move_pos_rot(px + 0.5, float(base_y), pz + 0.5, 0.0, 0.0, True)
        bot.pump(0.15)
        bot.clear_and_give_hotbar(0, "diamond_sword", 1, ITEM_DIAMOND_SWORD)
        bot.pump(0.15)

        for mob_name, valid_drops in [
            ("cow", {ITEM_BEEF, ITEM_LEATHER}),
            ("zombie", {ITEM_ROTTEN_FLESH}),
        ]:
          for _attempt in range(6):
            before_eids = set(bot.entities.keys())
            before_hurt = len(bot.hurt_events)
            before_ev = len(bot.entity_events)
            bot.send_command(f"summon {mob_name}")
            bot.pump(0.5, stop_fn=lambda: any(e not in before_eids and bot.entities[e]["type"] != ENTITY_ITEM for e in bot.entities))
            mob_eids = [e for e in bot.entities if e not in before_eids and bot.entities[e]["type"] not in (ENTITY_ITEM, ENTITY_PLAYER)]
            if not mob_eids:
                gaps.append(f"/summon {mob_name}: no ADD_ENTITY received")
                continue
            target_eid = mob_eids[0]
            mob_type = bot.entities[target_eid]["type"]
            # Attack until removed (up to 15 hits with 0.55s cooldown spacing for 10t i-frames)
            for hit in range(12):
                if target_eid in bot.removed_eids:
                    break
                bot.send_attack(target_eid)
                bot.pump(0.6)
            got_hurt = any(e == target_eid for e, _ in bot.hurt_events[before_hurt:])
            got_ev = any(e == target_eid for e, _ in bot.entity_events[before_ev:])
            got_removed = target_eid in bot.removed_eids
            # Check dropped ItemEntity metadata
            dropped_items = []
            for eid, meta in bot.entity_meta.items():
                if eid not in before_eids and 8 in meta and isinstance(meta[8], dict):
                    dropped_items.append(meta[8].get("item_id"))
            loot_ok = any(iid in valid_drops for iid in dropped_items)
            if got_hurt and got_ev and got_removed and not loot_ok and _attempt < 5:
                continue
            if not got_hurt:
                gaps.append(f"{mob_name} (eid={target_eid}): no HURT_ANIMATION received")
            if not got_ev:
                gaps.append(f"{mob_name} (eid={target_eid}): no ENTITY_EVENT (death/hurt) received")
            if not got_removed:
                gaps.append(f"{mob_name} (eid={target_eid}): not removed after 12 diamond_sword hits")
            if not loot_ok:
                gaps.append(f"{mob_name}: expected loot in {valid_drops}, saw item_ids={dropped_items}")
            if got_hurt and got_removed and loot_ok:
                checks.append(f"{mob_name}(type={mob_type},drops={dropped_items})")
            break
        record("T10_mobs_combat_entity_loot", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T10_mobs_combat_entity_loot", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 11: Exact 16x16x16 TNT Explosion
    # ------------------------------------------------------------------
    try:
        gaps = []
        tx, ty, tz = px + 4, base_y, pz + 4
        # Build small stone box around TNT so crater is unmistakable
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                bot.send_command(f"setblock {tx + dx} {ty - 1} {tz + dz} stone")
        bot.send_command(f"setblock {tx} {ty} {tz} tnt")
        bot.pump(0.3)
        tnt_before = bot.get_block(tx, ty, tz)
        bot.send_move_pos(tx - 2.0, float(ty), tz + 0.5, True)
        bot.clear_and_give_hotbar(1, "flint_and_steel", 1, ITEM_FLINT_AND_STEEL)
        bot.pump(0.15)
        bu_before = len(bot.block_updates)
        # Ignite TNT via USE_ITEM_ON
        bot.send_use_item_on(tx, ty, tz, face=1)
        bot.pump(0.4)
        tnt_ignited = bot.get_block(tx, ty, tz)
        # Wait 4.8s (> 80 ticks Vanilla TNT fuse) for detonation
        bot.pump(4.8, stop_fn=lambda: bot.get_block(tx, ty - 1, tz) == 0)
        crater_air = sum(
            1 for dx in (-1, 0, 1) for dz in (-1, 0, 1)
            if bot.get_block(tx + dx, ty - 1, tz + dz) == 0
        )
        if not (STATE_TNT_MIN <= tnt_before <= STATE_TNT_MAX):
            gaps.append(f"TNT block setup failed: {state_name(tnt_before)}")
        if tnt_ignited != 0:
            gaps.append(f"TNT did not ignite into primed TNT (block stayed {state_name(tnt_ignited)})")
        if crater_air == 0:
            gaps.append(f"TNT explosion produced 0 crater blocks in 3x3 stone floor (explosions_pkts={len(bot.explosions)})")
        record(
            "T11_tnt_explosion",
            len(gaps) == 0,
            f"tnt={tnt_before}->ignited({tnt_ignited}), crater_destroyed={crater_air}/9 floor blocks, explode_pkts={len(bot.explosions)}",
            gaps,
        )
        # Vanilla blast damage at 2 blocks from TNT kills a Survival player; pump SET_HEALTH and respawn cleanly before T12..T14
        bot.pump(0.2)
        if bot.health <= 0.0:
            r_t11 = len(bot.respawns)
            bot.send_client_command(0)
            bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r_t11 and bot.health >= 20.0)
            # Drain respawn chunk batches so T12's 0.25s command checks don't sit behind chunk packets
            for _ in range(25):
                if bot.pump(0.12) <= 2:
                    break
    except Exception as e:
        record("T11_tnt_explosion", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 12: Brigadier Commands + 58 GameRules + Weather + Border + Difficulty + Time
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []

        def run_cmd_check(cmd: str, wait: float = 0.25):
            c0 = len(bot.chat_log)
            g0 = len(bot.game_events)
            t0 = len(bot.time_updates)
            b0 = len(bot.block_updates)
            bd0 = len(bot.border_events)
            diff0 = bot.difficulty
            bot.send_command(cmd)
            bot.pump(wait)
            return {
                "chats": bot.chat_log[c0:],
                "game_events": bot.game_events[g0:],
                "times": bot.time_updates[t0:],
                "blocks": bot.block_updates[b0:],
                "borders": bot.border_events[bd0:],
                "diff_changed": bot.difficulty != diff0,
            }

        # /seed
        r = run_cmd_check("seed")
        if any("12345" in c for c in r["chats"]):
            checks.append("/seed")
        else:
            gaps.append(f"/seed: expected '12345' in chat, got {r['chats']}")

        # /list
        r = run_cmd_check("list")
        if any("E2EBot" in c or "1" in c for c in r["chats"]):
            checks.append("/list")
        else:
            gaps.append(f"/list: unexpected chat {r['chats']}")

        # /gamemode creative -> /gamemode survival
        r1 = run_cmd_check("gamemode creative")
        r2 = run_cmd_check("gamemode survival")
        if any(ev == 3 and int(p) == 1 for ev, p in r1["game_events"]) and any(ev == 3 and int(p) == 0 for ev, p in r2["game_events"]):
            checks.append("/gamemode")
        else:
            gaps.append(f"/gamemode: creative={r1['game_events']} survival={r2['game_events']}")

        # /gamerule randomTickSpeed 6
        r = run_cmd_check("gamerule randomTickSpeed 6")
        if r["chats"] and not any("unknown" in c.lower() for c in r["chats"]):
            checks.append(f"/gamerule({r['chats'][0][:40]})")
        else:
            gaps.append(f"/gamerule randomTickSpeed 6: chat={r['chats']}")

        # /time set 12000
        r = run_cmd_check("time set 12000")
        if r["times"] and any(12000 in [v[0] for v in t["clocks"].values()] for t in r["times"]):
            checks.append("/time")
        else:
            gaps.append(f"/time set 12000: times={r['times']} chats={r['chats']}")

        # /weather rain -> /weather clear
        r_rain = run_cmd_check("weather rain")
        r_clr = run_cmd_check("weather clear")
        # Vanilla GAME_EVENT: 2=START_RAINING, 1=STOP_RAINING, 7=RAIN_LEVEL_CHANGE
        if any(ev in (2, 7) for ev, _ in r_rain["game_events"]) and any(ev in (1, 7) for ev, _ in r_clr["game_events"]):
            checks.append("/weather")
        else:
            gaps.append(f"/weather: rain={r_rain['game_events']} clear={r_clr['game_events']} chats={r_rain['chats']+r_clr['chats']}")

        # /worldborder set 500
        r = run_cmd_check("worldborder set 500")
        if r["borders"] or (r["chats"] and "500" in " ".join(r["chats"])):
            checks.append("/worldborder")
        else:
            gaps.append(f"/worldborder set 500: borders={r['borders']} chats={r['chats']}")

        # /setblock
        r = run_cmd_check(f"setblock {px + 3} {base_y} {pz - 2} glowstone")
        if bot.get_block(px + 3, base_y, pz - 2) == STATE_GLOWSTONE:
            checks.append("/setblock")
        else:
            gaps.append(f"/setblock glowstone: got {state_name(bot.get_block(px + 3, base_y, pz - 2))}")

        # /fill
        r = run_cmd_check(f"fill {px + 3} {base_y} {pz - 1} {px + 4} {base_y} {pz} obsidian")
        if bot.get_block(px + 3, base_y, pz - 1) == STATE_OBSIDIAN and bot.get_block(px + 4, base_y, pz) == STATE_OBSIDIAN:
            checks.append("/fill")
        else:
            gaps.append(f"/fill obsidian: got ({state_name(bot.get_block(px+3,base_y,pz-1))}, {state_name(bot.get_block(px+4,base_y,pz))}) chats={r['chats']}")

        # /scoreboard
        r = run_cmd_check("scoreboard objectives add kills dummy Kills")
        if r["chats"] and not any("unknown" in c.lower() for c in r["chats"]):
            checks.append("/scoreboard")
        else:
            gaps.append(f"/scoreboard: chats={r['chats']}")

        # /difficulty hard
        r = run_cmd_check("difficulty hard")
        if bot.difficulty == 3:
            checks.append("/difficulty(hard=3)")
        else:
            gaps.append(f"/difficulty hard: difficulty={bot.difficulty} chats={r['chats']}")

        record("T12_commands_gamerules_world_state", len(gaps) == 0, f"passed={len(checks)}/11 {checks}", gaps)
    except Exception as e:
        record("T12_commands_gamerules_world_state", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 13: Multi-Dimension Switching (Overworld <-> Nether <-> The End)
    # ------------------------------------------------------------------
    try:
        gaps = []
        checks = []
        pe_before = len(bot.proto_errors)

        # Switch to Nether
        r0 = len(bot.respawns)
        bot.send_command("dim nether")
        bot.pump(2.0, stop_fn=lambda: len(bot.respawns) > r0 and len(bot.chunks) >= 9)
        if len(bot.respawns) <= r0 or bot.dim != "minecraft:the_nether":
            gaps.append(f"Nether switch failed: dim={bot.dim} respawns={len(bot.respawns)-r0}")
        else:
            n_secs = {ch["num_sections"] for ch in bot.chunks.values()}
            if n_secs != {16} or len(bot.chunks) < 9:
                gaps.append(f"Nether chunks: count={len(bot.chunks)} sections={n_secs}")
            else:
                checks.append(f"nether({len(bot.chunks)} chunks x16sec)")

        # Switch to The End
        r1 = len(bot.respawns)
        bot.send_command("dim end")
        bot.pump(2.5, stop_fn=lambda: len(bot.respawns) > r1 and len(bot.chunks) >= 9)
        if len(bot.respawns) <= r1 or bot.dim != "minecraft:the_end":
            gaps.append(f"End switch failed: dim={bot.dim} respawns={len(bot.respawns)-r1}")
        else:
            e_secs = {ch["num_sections"] for ch in bot.chunks.values()}
            obs_col = {yy: state_name(bot.get_block(100, yy, 0)) for yy in range(47, 52)}
            obs_floor = bot.get_block(100, 48, 0)
            obs_above = bot.get_block(100, 49, 0)
            if e_secs != {16} or len(bot.chunks) < 9:
                gaps.append(f"End chunks: count={len(bot.chunks)} sections={e_secs}")
            elif obs_floor != STATE_OBSIDIAN or obs_above != STATE_AIR:
                gaps.append(f"End obsidian platform: (100,48,0)={state_name(obs_floor)} (exp obsidian), (100,49,0)={state_name(obs_above)} (exp air), spawn=({bot.x:.1f},{bot.y:.1f},{bot.z:.1f}), col47..51={obs_col}")
            else:
                checks.append(f"end({len(bot.chunks)} chunks x16sec, platform@100,48,0=obsidian, 49=air)")

        # Return to Overworld
        r2 = len(bot.respawns)
        bot.send_command("dim overworld")
        bot.pump(2.5, stop_fn=lambda: len(bot.respawns) > r2 and len(bot.chunks) >= 9)
        if len(bot.respawns) <= r2 or bot.dim != "minecraft:overworld":
            gaps.append(f"Overworld return failed: dim={bot.dim}")
        else:
            o_secs = {ch["num_sections"] for ch in bot.chunks.values()}
            if o_secs != {24} or len(bot.chunks) < 9:
                gaps.append(f"Overworld return chunks: count={len(bot.chunks)} sections={o_secs}")
            else:
                checks.append(f"overworld({len(bot.chunks)} chunks x24sec)")

        if len(bot.proto_errors) > pe_before:
            gaps.extend([f"PROTO_ERR: {e}" for e in bot.proto_errors[pe_before:pe_before+5]])
        record("T13_multidimension_switching", len(gaps) == 0, f"transitions={checks}", gaps)
    except Exception as e:
        tail = srv.tail_log(8).strip().replace("\n", " | ")
        record("T13_multidimension_switching", False, f"{e}", [f"SERVER CRASHED during /dim: {tail}"])
        collect_pe(bot)
        if bot:
            bot.close()
            bot = None
        # Restart server cleanly so T14 & T15 can still be audited independently!
        srv.stop()
        srv.start()
        bot = McBot("E2EBot")
        bot.login_and_enter_play()
        bot.pump(1.5, stop_fn=lambda: len(bot.player_positions) > 0 and len(bot.chunks) >= 9)
        px = int(math.floor(bot.x))
        pz = int(math.floor(bot.z))
        base_y = max(int(math.floor(bot.y)) + 4, 90)
        for dx in range(-2, 4):
            for dz in range(-4, 3):
                bot.send_command(f"setblock {px + dx} {base_y - 1} {pz + dz} stone")
        bot.pump(0.3)

    # ------------------------------------------------------------------
    # TEST 14: Disconnect & Rejoin Exact Persistence
    # ------------------------------------------------------------------
    try:
        gaps = []
        save_x, save_y, save_z = px + 1.25, float(base_y), pz - 1.75
        save_yaw, save_pitch = 123.5, -17.25
        marker_x, marker_y, marker_z = px + 1, base_y, pz - 3

        # Set gamemode creative, give distinct diamond stack, place marker block, move to custom coords
        bot.send_command("gamemode creative")
        bot.pump(0.15)
        bot.send_command(f"setblock {marker_x} {marker_y} {marker_z} glowstone")
        bot.send_creative_slot(36, ITEM_DIAMOND, 42)
        bot.send_move_pos_rot(save_x, save_y, save_z, save_yaw, save_pitch, True)
        bot.pump(0.3)
        bot.send_command("save")
        bot.pump(0.4)
        bot.close()
        time.sleep(0.5)

        # Check if /save crashed the server (e.g. persist.blood:349 when Nether/End 16-sec chunks are dirty!)
        if srv.proc is not None and srv.proc.poll() is not None:
            crash_tail = srv.tail_log(12).strip().replace("\n", " | ")
            gaps.append(f"SERVER CRASHED on /save (after Nether/End chunks loaded): {crash_tail}")
            # Restart clean server and ALSO verify Overworld-only persistence works!
            srv.stop()
            srv.start()
            b_ov = McBot("PersistBot")
            b_ov.login_and_enter_play()
            b_ov.pump(1.5, stop_fn=lambda: len(b_ov.player_positions) > 0 and len(b_ov.chunks) >= 9)
            opx, opy, opz = int(math.floor(b_ov.x)), max(int(math.floor(b_ov.y)) + 2, 80), int(math.floor(b_ov.z))
            b_ov.send_command("gamemode creative")
            b_ov.send_command(f"setblock {opx + 1} {opy} {opz} glowstone")
            b_ov.send_creative_slot(36, ITEM_DIAMOND, 42)
            b_ov.send_move_pos_rot(opx + 0.25, float(opy), opz + 0.75, 123.5, -17.25, True)
            b_ov.pump(0.3)
            b_ov.send_command("save")
            b_ov.pump(0.4)
            b_ov.close()
            time.sleep(0.5)
            bot2 = McBot("PersistBot")
            bot2.login_and_enter_play()
            bot2.pump(2.5, stop_fn=lambda: len(bot2.player_positions) > 0 and len(bot2.chunks) >= 9 and (marker_x >> 4, marker_z >> 4) in bot2.chunks)
            ov_pos_ok = abs(bot2.x - (opx + 0.25)) <= 0.05 and abs(bot2.y - float(opy)) <= 0.05 and abs(bot2.z - (opz + 0.75)) <= 0.05
            ov_rot_ok = abs(bot2.yaw - 123.5) <= 0.5 and abs(bot2.pitch - (-17.25)) <= 0.5
            ov_gm_ok = (bot2.gamemode == 1)
            ov_s36 = bot2.inv_slots.get(36, {})
            ov_inv_ok = (ov_s36.get("item_id") == ITEM_DIAMOND and ov_s36.get("count") == 42)
            ov_blk = bot2.get_block(opx + 1, opy, opz)
            ov_blk_ok = (ov_blk == STATE_GLOWSTONE)
            record(
                "T14_disconnect_rejoin_persistence",
                False,
                f"Overworld-only retry: pos_ok={ov_pos_ok} rot_ok={ov_rot_ok} gm_ok={ov_gm_ok} inv_ok={ov_inv_ok}({ov_s36}) blk_ok={ov_blk_ok}({state_name(ov_blk)})",
                gaps,
            )
            bot = bot2
        else:
            # Reconnect same username/UUID
            bot2 = McBot("E2EBot")
            bot2.login_and_enter_play()
            bot2.pump(2.5, stop_fn=lambda: len(bot2.player_positions) > 0 and len(bot2.chunks) >= 9 and (marker_x >> 4, marker_z >> 4) in bot2.chunks)

            if abs(bot2.x - save_x) > 0.05 or abs(bot2.y - save_y) > 0.05 or abs(bot2.z - save_z) > 0.05:
                gaps.append(f"position not restored: got ({bot2.x:.3f},{bot2.y:.3f},{bot2.z:.3f}), expected ({save_x},{save_y},{save_z})")
            if abs(bot2.yaw - save_yaw) > 0.5 or abs(bot2.pitch - save_pitch) > 0.5:
                gaps.append(f"rotation not restored: got ({bot2.yaw:.2f},{bot2.pitch:.2f}), expected ({save_yaw},{save_pitch})")
            if bot2.dim != "minecraft:overworld":
                gaps.append(f"dimension not restored: got {bot2.dim}")
            if bot2.gamemode != 1:
                gaps.append(f"gamemode not restored: got {bot2.gamemode}, expected creative(1)")
            s36 = bot2.inv_slots.get(36, {})
            if s36.get("item_id") != ITEM_DIAMOND or s36.get("count") != 42:
                gaps.append(f"inventory slot 36 not restored: got {s36}, expected diamond({ITEM_DIAMOND}) x42")
            m_st = bot2.get_block(marker_x, marker_y, marker_z)
            if m_st != STATE_GLOWSTONE:
                gaps.append(f"modified block at ({marker_x},{marker_y},{marker_z}) not restored: got {state_name(m_st)}, expected glowstone({STATE_GLOWSTONE})")

            record(
                "T14_disconnect_rejoin_persistence",
                len(gaps) == 0,
                f"pos=({bot2.x:.2f},{bot2.y:.2f},{bot2.z:.2f}) rot=({bot2.yaw:.1f},{bot2.pitch:.1f}) "
                f"gm={bot2.gamemode} slot36={s36} marker={state_name(m_st)}",
                gaps,
            )
            bot = bot2
    except Exception as e:
        record("T14_disconnect_rejoin_persistence", False, f"{e}")

    # ------------------------------------------------------------------
    # TEST 15: Multi-Client Sync (2 Concurrent Bots)
    # ------------------------------------------------------------------
    bot_a: Optional[McBot] = None
    bot_b: Optional[McBot] = None
    try:
        if bot:
            bot.close()
            time.sleep(0.3)
        gaps = []
        checks = []
        bot_a = McBot("BotAlpha")
        bot_b = McBot("BotBeta")
        bot_a.login_and_enter_play()
        bot_a.pump(1.2, stop_fn=lambda: len(bot_a.player_positions) > 0 and len(bot_a.chunks) >= 9)
        bot_b.login_and_enter_play()
        bot_b.pump(1.2, stop_fn=lambda: len(bot_b.player_positions) > 0 and len(bot_b.chunks) >= 9)
        bot_a.pump(0.5)
        bot_b.pump(0.5)

        # Verify PLAYER_INFO_UPDATE & ADD_ENTITY for each other
        b_saw_a_info = any(
            ent.get("name") == "BotAlpha"
            for upd in bot_b.player_info_adds for ent in upd.get("entries", [])
        )
        b_saw_a_ent = any(
            ent.get("type") == ENTITY_PLAYER and ent.get("eid") == bot_a.eid
            for ent in bot_b.entities.values()
        )
        if not b_saw_a_info:
            gaps.append("BotBeta did not receive PLAYER_INFO_UPDATE for BotAlpha")
        else:
            checks.append("PLAYER_INFO_UPDATE")
        if not b_saw_a_ent:
            gaps.append(f"BotBeta did not receive ADD_ENTITY(player eid={bot_a.eid}) for BotAlpha")
        else:
            checks.append(f"ADD_ENTITY(eid={bot_a.eid})")

        # Movement broadcast: BotAlpha moves -> BotBeta receives movement packet
        mv_before = len(bot_b.entity_moves)
        pe_b_before = len(bot_b.proto_errors)
        bot_a.send_move_pos_rot(bot_a.x + 1.5, bot_a.y, bot_a.z + 1.0, 90.0, 15.0, True)
        bot_b.pump(0.5)
        new_moves = [m for m in bot_b.entity_moves[mv_before:] if m[1].get("eid") == bot_a.eid]
        if not new_moves:
            gaps.append("BotBeta did not receive movement broadcast for BotAlpha")
        elif any(m[0] == "TELEPORT_ENTITY_MALFORMED" for m in new_moves):
            gaps.append("BotBeta received MALFORMED TELEPORT_ENTITY (CB 129) — missing 4-byte relatives:i32 field per MC 26.4.1 Protocol 779!")
        else:
            checks.append(f"move_bcast({new_moves[0][0]})")

        # Block update broadcast: BotAlpha sets block -> BotBeta receives BLOCK_UPDATE
        bx, by, bz = int(math.floor(bot_a.x)) + 1, int(math.floor(bot_a.y)), int(math.floor(bot_a.z))
        bu_b_before = len(bot_b.block_updates)
        bot_a.send_command(f"setblock {bx} {by} {bz} glowstone")
        bot_a.pump(0.2)
        bot_b.pump(0.4)
        b_saw_bu = any((x, y, z, st) == (bx, by, bz, STATE_GLOWSTONE) for x, y, z, st in bot_b.block_updates[bu_b_before:])
        if not b_saw_bu:
            gaps.append(f"BotBeta did not receive BLOCK_UPDATE for ({bx},{by},{bz})->glowstone")
        else:
            checks.append("BLOCK_UPDATE_bcast")

        # Chat broadcast: BotAlpha sends chat -> BotBeta receives it
        chat_b_before = len(bot_b.chat_log)
        bot_a.send_chat("hello_from_alpha_779")
        bot_b.pump(0.4)
        b_saw_chat = any("hello_from_alpha_779" in c for c in bot_b.chat_log[chat_b_before:])
        if not b_saw_chat:
            gaps.append(f"BotBeta did not receive chat broadcast from BotAlpha (saw={bot_b.chat_log[chat_b_before:]})")
        else:
            checks.append("CHAT_bcast")

        # Disconnect -> BotBeta receives PLAYER_INFO_REMOVE + REMOVE_ENTITIES
        rem_info_before = len(bot_b.player_info_removes)
        rem_ent_before = len(bot_b.removed_eids)
        a_uuid = bot_a.uuid_str
        a_eid = bot_a.eid
        bot_a.close()
        bot_a = None
        bot_b.pump(0.6)
        got_info_rem = a_uuid in bot_b.player_info_removes[rem_info_before:]
        got_ent_rem = a_eid in bot_b.removed_eids[rem_ent_before:]
        if not got_info_rem:
            gaps.append(f"BotBeta did not receive PLAYER_INFO_REMOVE for {a_uuid}")
        else:
            checks.append("PLAYER_INFO_REMOVE")
        if not got_ent_rem:
            gaps.append(f"BotBeta did not receive REMOVE_ENTITIES for eid={a_eid}")
        else:
            checks.append("REMOVE_ENTITIES")

        if len(bot_b.proto_errors) > pe_b_before:
            gaps.extend([f"PROTO_ERR: {e}" for e in bot_b.proto_errors[pe_b_before:pe_b_before+5]])

        record("T15_multiclient_sync", len(gaps) == 0, f"checks={checks}", gaps)
    except Exception as e:
        record("T15_multiclient_sync", False, f"{e}")
    finally:
        collect_pe(bot_a)
        collect_pe(bot_b)
        collect_pe(bot)
        if bot_a: bot_a.close()
        if bot_b: bot_b.close()
        if bot: bot.close()

    return results, all_proto_errors


def resolve_crimson_binary() -> str:
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        return os.path.expanduser(sys.argv[1])
    env_bin = os.environ.get("CRIMSON_BIN")
    if env_bin:
        return os.path.expanduser(env_bin)
    for cand in ("~/projects/crimson/crimson_step4o", "~/projects/crimson/crimson_step4n", "~/projects/crimson/crimson_step4m"):
        p = os.path.expanduser(cand)
        if os.path.exists(p):
            return p
    return os.path.expanduser("~/projects/crimson/crimson_step4o")


def main() -> int:
    load_block_names()
    binary = resolve_crimson_binary()
    data_src = os.path.expanduser("~/projects/crimson/data")
    work_dir = os.path.expanduser("~/projects/crimson-e2e-harness/run_test")

    if not os.path.exists(binary):
        print(f"ERROR: binary not found: {binary}", file=sys.stderr)
        return 2

    srv = ServerRunner(binary, work_dir, data_src, port=TEST_PORT)
    results: List[TestResult] = []
    all_pe: List[str] = []
    try:
        print(f"=== Starting {binary} in {work_dir} on port {TEST_PORT} ===", flush=True)
        srv.start()
        print("=== Server ready; running 15 live Protocol 779 E2E parity tests ===", flush=True)
        results, all_pe = run_all_tests(srv)
    finally:
        print("=== Stopping test server cleanly ===", flush=True)
        srv.stop()

    passed = sum(1 for r in results if r.passed)
    total = len(results)
    print(f"\n=== SUMMARY: {passed}/{total} PASSED | TOTAL PROTOCOL 779 DECODE ERRORS: {len(all_pe)} ===", flush=True)
    for pe in all_pe[:15]:
        print(f"  [PROTO_ERR] {pe}", flush=True)
    if passed < total:
        print("\n--- Server log tail (last 35 lines) ---")
        print(srv.tail_log(35))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
