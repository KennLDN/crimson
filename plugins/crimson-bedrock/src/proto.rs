// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use crate::mappings::{CreativeGroupEntry, CreativeItemEntry, RuntimeItemEntry};
use crate::nbt::{write_le_nbt, write_network_nbt, NbtTag};
use flate2::read::DeflateDecoder;
use flate2::write::DeflateEncoder;
use flate2::Compression;
use std::collections::BTreeMap;
use std::io::{Read, Write};

// ---- Bedrock Protocol 2193 (1.26.50 / 26.52) Packet IDs ----
pub const PKT_LOGIN: u32 = 1;
pub const PKT_PLAY_STATUS: u32 = 2;
pub const PKT_SERVER_TO_CLIENT_HANDSHAKE: u32 = 3;
pub const PKT_CLIENT_TO_SERVER_HANDSHAKE: u32 = 4;
pub const PKT_DISCONNECT: u32 = 5;
pub const PKT_RESOURCE_PACKS_INFO: u32 = 6;
pub const PKT_RESOURCE_PACK_STACK: u32 = 7;
pub const PKT_RESOURCE_PACK_CLIENT_RESPONSE: u32 = 8;
pub const PKT_TEXT: u32 = 9;
pub const PKT_SET_TIME: u32 = 10;
pub const PKT_START_GAME: u32 = 11;
pub const PKT_ADD_PLAYER: u32 = 12;
pub const PKT_ADD_ACTOR: u32 = 13;
pub const PKT_REMOVE_ACTOR: u32 = 14;
pub const PKT_ADD_ITEM_ACTOR: u32 = 15;
pub const PKT_TAKE_ITEM_ACTOR: u32 = 17;
pub const PKT_MOVE_ACTOR_ABSOLUTE: u32 = 18;
pub const PKT_MOVE_PLAYER: u32 = 19;
pub const PKT_UPDATE_BLOCK: u32 = 21;
pub const PKT_LEVEL_EVENT: u32 = 25;
pub const PKT_BLOCK_EVENT: u32 = 26;
pub const PKT_ACTOR_EVENT: u32 = 27;
pub const PKT_MOB_EFFECT: u32 = 28;
pub const PKT_UPDATE_ATTRIBUTES: u32 = 29;
pub const PKT_INVENTORY_TRANSACTION: u32 = 30;
pub const PKT_MOB_EQUIPMENT: u32 = 31;
pub const PKT_MOB_ARMOR_EQUIPMENT: u32 = 32;
pub const PKT_INTERACT: u32 = 33;
pub const PKT_PLAYER_ACTION: u32 = 36;
pub const PKT_SET_ACTOR_DATA: u32 = 39;
pub const PKT_SET_ACTOR_MOTION: u32 = 40;
pub const PKT_SET_ACTOR_LINK: u32 = 41;
pub const PKT_SET_HEALTH: u32 = 42;
pub const PKT_SET_SPAWN_POSITION: u32 = 43;
pub const PKT_ANIMATE: u32 = 44;
pub const PKT_RESPAWN: u32 = 45;
pub const PKT_CONTAINER_OPEN: u32 = 46;
pub const PKT_CONTAINER_CLOSE: u32 = 47;
pub const PKT_INVENTORY_CONTENT: u32 = 49;
pub const PKT_INVENTORY_SLOT: u32 = 50;
pub const PKT_CONTAINER_SET_DATA: u32 = 51;
pub const PKT_CRAFTING_DATA: u32 = 52;
pub const PKT_BLOCK_ACTOR_DATA: u32 = 56;
pub const PKT_LEVEL_CHUNK: u32 = 58;
pub const PKT_SET_DIFFICULTY: u32 = 60;
pub const PKT_CHANGE_DIMENSION: u32 = 61;
pub const PKT_SET_PLAYER_GAME_TYPE: u32 = 62;
pub const PKT_PLAYER_LIST: u32 = 63;
pub const PKT_REQUEST_CHUNK_RADIUS: u32 = 69;
pub const PKT_CHUNK_RADIUS_UPDATED: u32 = 70;
pub const PKT_GAME_RULES_CHANGED: u32 = 72;
pub const PKT_BOSS_EVENT: u32 = 74;
pub const PKT_AVAILABLE_COMMANDS: u32 = 76;
pub const PKT_COMMAND_REQUEST: u32 = 77;
pub const PKT_COMMAND_OUTPUT: u32 = 79;
pub const PKT_UPDATE_TRADE: u32 = 80;
pub const PKT_PLAY_SOUND: u32 = 86;
pub const PKT_SET_TITLE: u32 = 88;
pub const PKT_MODAL_FORM_REQUEST: u32 = 100;
pub const PKT_MODAL_FORM_RESPONSE: u32 = 101;
pub const PKT_REMOVE_OBJECTIVE: u32 = 106;
pub const PKT_SET_DISPLAY_OBJECTIVE: u32 = 107;
pub const PKT_SET_SCORE: u32 = 108;
pub const PKT_SET_LOCAL_PLAYER_INITIALIZED: u32 = 113;
pub const PKT_NETWORK_STACK_LATENCY: u32 = 115;
pub const PKT_SPAWN_PARTICLE_EFFECT: u32 = 118;
pub const PKT_AVAILABLE_ENTITY_IDENTIFIERS: u32 = 119;
pub const PKT_NETWORK_CHUNK_PUBLISHER_UPDATE: u32 = 121;
pub const PKT_BIOME_DEFINITION_LIST: u32 = 122;
pub const PKT_LEVEL_SOUND_EVENT: u32 = 123;
pub const PKT_CLIENT_CACHE_STATUS: u32 = 129;
pub const PKT_NETWORK_SETTINGS: u32 = 143;
pub const PKT_PLAYER_AUTH_INPUT: u32 = 144;
pub const PKT_CREATIVE_CONTENT: u32 = 145;
pub const PKT_PLAYER_ENCHANT_OPTIONS: u32 = 146;
pub const PKT_ITEM_STACK_REQUEST: u32 = 147;
pub const PKT_ITEM_STACK_RESPONSE: u32 = 148;
pub const PKT_PACKET_VIOLATION_WARNING: u32 = 156;
pub const PKT_ITEM_COMPONENT: u32 = 162;
pub const PKT_SUB_CHUNK: u32 = 174;
pub const PKT_SUB_CHUNK_REQUEST: u32 = 175;
pub const PKT_UPDATE_ABILITIES: u32 = 187;
pub const PKT_REQUEST_NETWORK_SETTINGS: u32 = 193;

// ---- Binary Buffer Helpers ----

pub struct BufWriter {
    pub buf: Vec<u8>,
}

impl BufWriter {
    pub fn new() -> Self {
        Self { buf: Vec::with_capacity(256) }
    }
    pub fn with_cap(cap: usize) -> Self {
        Self { buf: Vec::with_capacity(cap) }
    }
    #[inline] pub fn u8(&mut self, v: u8) { self.buf.push(v); }
    #[inline] pub fn bool(&mut self, v: bool) { self.buf.push(if v { 1 } else { 0 }); }
    #[inline] pub fn i16_le(&mut self, v: i16) { self.buf.extend_from_slice(&v.to_le_bytes()); }
    #[inline] pub fn u16_le(&mut self, v: u16) { self.buf.extend_from_slice(&v.to_le_bytes()); }
    #[inline] pub fn i32_le(&mut self, v: i32) { self.buf.extend_from_slice(&v.to_le_bytes()); }
    #[inline] pub fn u32_le(&mut self, v: u32) { self.buf.extend_from_slice(&v.to_le_bytes()); }
    #[inline] pub fn i32_be(&mut self, v: i32) { self.buf.extend_from_slice(&v.to_be_bytes()); }
    #[inline] pub fn i64_le(&mut self, v: i64) { self.buf.extend_from_slice(&v.to_le_bytes()); }
    #[inline] pub fn u64_le(&mut self, v: u64) { self.buf.extend_from_slice(&v.to_le_bytes()); }
    #[inline] pub fn f32_le(&mut self, v: f32) { self.buf.extend_from_slice(&v.to_le_bytes()); }
    #[inline] pub fn raw(&mut self, b: &[u8]) { self.buf.extend_from_slice(b); }

    pub fn varu32(&mut self, mut v: u32) {
        loop {
            if (v & !0x7f) == 0 {
                self.buf.push(v as u8);
                return;
            }
            self.buf.push(((v & 0x7f) | 0x80) as u8);
            v >>= 7;
        }
    }
    pub fn vari32(&mut self, v: i32) {
        let zz = ((v << 1) ^ (v >> 31)) as u32;
        self.varu32(zz);
    }
    pub fn varu64(&mut self, mut v: u64) {
        loop {
            if (v & !0x7f) == 0 {
                self.buf.push(v as u8);
                return;
            }
            self.buf.push(((v & 0x7f) | 0x80) as u8);
            v >>= 7;
        }
    }
    pub fn vari64(&mut self, v: i64) {
        let zz = ((v << 1) ^ (v >> 63)) as u64;
        self.varu64(zz);
    }
    pub fn string(&mut self, s: &str) {
        self.varu32(s.len() as u32);
        self.buf.extend_from_slice(s.as_bytes());
    }
    pub fn bytes(&mut self, b: &[u8]) {
        self.varu32(b.len() as u32);
        self.buf.extend_from_slice(b);
    }
    pub fn vec2f(&mut self, x: f32, y: f32) {
        self.f32_le(x);
        self.f32_le(y);
    }
    pub fn vec3f(&mut self, x: f32, y: f32, z: f32) {
        self.f32_le(x);
        self.f32_le(y);
        self.f32_le(z);
    }
    /// Bedrock unsigned-Y block position (used in UpdateBlock, StartGame spawn, etc.)
    pub fn block_pos(&mut self, x: i32, y: i32, z: i32) {
        self.vari32(x);
        self.varu32(y as u32);
        self.vari32(z);
    }
    /// Bedrock signed-Y block position (used in SetSpawnPosition, etc.)
    pub fn signed_block_pos(&mut self, x: i32, y: i32, z: i32) {
        self.vari32(x);
        self.vari32(y);
        self.vari32(z);
    }
    /// Bedrock UUID wire format: two little-endian u64s (msb LE, lsb LE).
    pub fn uuid(&mut self, msb: u64, lsb: u64) {
        self.u64_le(msb);
        self.u64_le(lsb);
    }
    pub fn uuid_hex(&mut self, hex32: &str) {
        let msb = u64::from_str_radix(hex32.get(0..16).unwrap_or("0"), 16).unwrap_or(0);
        let lsb = u64::from_str_radix(hex32.get(16..32).unwrap_or("0"), 16).unwrap_or(0);
        self.uuid(msb, lsb);
    }
    pub fn packet_header(&mut self, packet_id: u32) {
        // bits 0..9 = packet_id, bits 10..11 = sender_sub_client(0), bits 12..13 = target_sub_client(0)
        self.varu32(packet_id & 0x3ff);
    }
    /// Bedrock v2168/v2193 NetworkItemStackDescriptor (writeItem)
    pub fn item_descriptor(&mut self, item: &BedrockItem) {
        if item.runtime_id == 0 || item.count == 0 {
            self.i16_le(0);
            return;
        }
        self.i16_le(item.runtime_id as i16);
        self.u16_le(item.count);
        self.varu32(item.damage as u32);
        self.bool(item.stack_net_id != 0);
        if item.stack_net_id != 0 {
            self.vari32(item.stack_net_id);
        }
        self.varu32(item.block_runtime_id as u32);
        let mut extra = Vec::new();
        if let Some(ref nbt) = item.nbt {
            extra.extend_from_slice(&(-1i16).to_le_bytes());
            extra.push(1);
            write_le_nbt(&mut extra, "", nbt);
        } else {
            extra.extend_from_slice(&0u16.to_le_bytes());
        }
        extra.extend_from_slice(&0i32.to_le_bytes());
        extra.extend_from_slice(&0i32.to_le_bytes());
        self.bytes(&extra);
    }

    /// Bedrock v2168/v2193 ItemInstance (used in CreativeContent)
    pub fn item_instance(&mut self, item: &BedrockItem) {
        if item.runtime_id == 0 || item.count == 0 {
            self.vari32(0);
            return;
        }
        self.vari32(item.runtime_id);
        self.u16_le(item.count);
        self.varu32(item.damage as u32);
        self.vari32(item.block_runtime_id);
        let mut extra = Vec::new();
        if let Some(ref nbt) = item.nbt {
            extra.extend_from_slice(&(-1i16).to_le_bytes());
            extra.push(1);
            write_le_nbt(&mut extra, "", nbt);
        } else {
            extra.extend_from_slice(&0u16.to_le_bytes());
        }
        extra.extend_from_slice(&0i32.to_le_bytes());
        extra.extend_from_slice(&0i32.to_le_bytes());
        self.bytes(&extra);
    }
    pub fn into_vec(self) -> Vec<u8> {
        self.buf
    }
}

pub struct BufReader<'a> {
    pub buf: &'a [u8],
    pub pos: usize,
}

impl<'a> BufReader<'a> {
    pub fn new(buf: &'a [u8]) -> Self {
        Self { buf, pos: 0 }
    }
    pub fn remaining(&self) -> usize {
        self.buf.len().saturating_sub(self.pos)
    }
    pub fn u8(&mut self) -> Option<u8> {
        if self.pos >= self.buf.len() { return None; }
        let v = self.buf[self.pos]; self.pos += 1; Some(v)
    }
    pub fn bool(&mut self) -> Option<bool> { Some(self.u8()? != 0) }
    pub fn u16_le(&mut self) -> Option<u16> {
        if self.pos + 2 > self.buf.len() { return None; }
        let v = u16::from_le_bytes([self.buf[self.pos], self.buf[self.pos + 1]]);
        self.pos += 2;
        Some(v)
    }
    pub fn i32_le(&mut self) -> Option<i32> {
        if self.pos + 4 > self.buf.len() { return None; }
        let v = i32::from_le_bytes(self.buf[self.pos..self.pos + 4].try_into().ok()?);
        self.pos += 4;
        Some(v)
    }
    pub fn i32_be(&mut self) -> Option<i32> {
        if self.pos + 4 > self.buf.len() { return None; }
        let v = i32::from_be_bytes(self.buf[self.pos..self.pos + 4].try_into().ok()?);
        self.pos += 4;
        Some(v)
    }
    pub fn i64_le(&mut self) -> Option<i64> {
        if self.pos + 8 > self.buf.len() { return None; }
        let v = i64::from_le_bytes(self.buf[self.pos..self.pos + 8].try_into().ok()?);
        self.pos += 8;
        Some(v)
    }
    pub fn f32_le(&mut self) -> Option<f32> {
        if self.pos + 4 > self.buf.len() { return None; }
        let v = f32::from_le_bytes(self.buf[self.pos..self.pos + 4].try_into().ok()?);
        self.pos += 4;
        Some(v)
    }
    pub fn varu32(&mut self) -> Option<u32> {
        let mut res = 0u32;
        for shift in (0..35).step_by(7) {
            let b = self.u8()?;
            res |= ((b & 0x7f) as u32) << shift;
            if (b & 0x80) == 0 {
                return Some(res);
            }
        }
        None
    }
    pub fn vari32(&mut self) -> Option<i32> {
        let u = self.varu32()?;
        Some(((u >> 1) as i32) ^ -((u & 1) as i32))
    }
    pub fn varu64(&mut self) -> Option<u64> {
        let mut res = 0u64;
        for shift in (0..70).step_by(7) {
            let b = self.u8()?;
            res |= ((b & 0x7f) as u64) << shift;
            if (b & 0x80) == 0 {
                return Some(res);
            }
        }
        None
    }
    pub fn vari64(&mut self) -> Option<i64> {
        let u = self.varu64()?;
        Some(((u >> 1) as i64) ^ -((u & 1) as i64))
    }
    pub fn varu128(&mut self) -> Option<u128> {
        let mut res = 0u128;
        for shift in (0..133).step_by(7) {
            let b = self.u8()?;
            if shift < 128 {
                res |= ((b & 0x7f) as u128) << shift;
            }
            if (b & 0x80) == 0 {
                return Some(res);
            }
        }
        None
    }
    pub fn slice(&mut self, len: usize) -> Option<&'a [u8]> {
        if self.pos + len > self.buf.len() { return None; }
        let s = &self.buf[self.pos..self.pos + len];
        self.pos += len;
        Some(s)
    }
    pub fn string(&mut self) -> Option<String> {
        let len = self.varu32()? as usize;
        if len > 1_048_576 { return None; }
        let b = self.slice(len)?;
        Some(String::from_utf8_lossy(b).to_string())
    }
    pub fn bytes(&mut self) -> Option<&'a [u8]> {
        let len = self.varu32()? as usize;
        self.slice(len)
    }
    pub fn vec2f(&mut self) -> Option<(f32, f32)> {
        Some((self.f32_le()?, self.f32_le()?))
    }
    pub fn vec3f(&mut self) -> Option<(f32, f32, f32)> {
        Some((self.f32_le()?, self.f32_le()?, self.f32_le()?))
    }
    pub fn block_pos(&mut self) -> Option<(i32, i32, i32)> {
        Some((self.vari32()?, self.varu32()? as i32, self.vari32()?))
    }
    pub fn skip_item_descriptor(&mut self) -> Option<i32> {
        let rid = self.vari32()?;
        if rid == 0 { return Some(0); }
        let _cnt = self.u16_le()?;
        let _dmg = self.varu32()?;
        let has_net = self.bool()?;
        if has_net { let _ = self.vari32()?; }
        let _blk = self.vari32()?;
        let _extra = self.bytes()?;
        Some(rid)
    }
}

// ---- Batch Framing (zlib / snappy / uncompressed) ----

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BatchCompression {
    None,
    Zlib,
    Snappy,
}

pub fn pack_batch(packets: &[Vec<u8>], comp: BatchCompression, include_algo_header: bool) -> Vec<u8> {
    let mut raw = Vec::with_capacity(packets.iter().map(|p| p.len() + 4).sum());
    for pkt in packets {
        let mut w = BufWriter::with_cap(5);
        w.varu32(pkt.len() as u32);
        raw.extend_from_slice(&w.buf);
        raw.extend_from_slice(pkt);
    }

    if !include_algo_header {
        return raw;
    }

    match comp {
        BatchCompression::None => {
            let mut out = Vec::with_capacity(1 + raw.len());
            out.push(0xff);
            out.extend_from_slice(&raw);
            out
        }
        BatchCompression::Zlib => {
            if raw.len() < 256 {
                let mut out = Vec::with_capacity(1 + raw.len());
                out.push(0xff);
                out.extend_from_slice(&raw);
                return out;
            }
            let mut out = Vec::with_capacity(1 + raw.len() / 2);
            out.push(0x00); // zlib raw deflate
            let mut enc = DeflateEncoder::new(&mut out, Compression::fast());
            let _ = enc.write_all(&raw);
            let _ = enc.finish();
            out
        }
        BatchCompression::Snappy => {
            if raw.len() < 256 {
                let mut out = Vec::with_capacity(1 + raw.len());
                out.push(0xff);
                out.extend_from_slice(&raw);
                return out;
            }
            let mut enc = snap::raw::Encoder::new();
            match enc.compress_vec(&raw) {
                Ok(c) => {
                    let mut out = Vec::with_capacity(1 + c.len());
                    out.push(0x01);
                    out.extend_from_slice(&c);
                    out
                }
                Err(_) => {
                    let mut out = Vec::with_capacity(1 + raw.len());
                    out.push(0xff);
                    out.extend_from_slice(&raw);
                    out
                }
            }
        }
    }
}

pub fn unpack_batch(payload: &[u8], has_algo_header: bool) -> Result<Vec<(u32, Vec<u8>)>, String> {
    let raw_storage: Vec<u8>;
    let raw: &[u8] = if has_algo_header {
        if payload.is_empty() {
            return Ok(Vec::new());
        }
        match payload[0] {
            0xff => &payload[1..],
            0x00 => {
                let mut dec = DeflateDecoder::new(&payload[1..]);
                let mut out = Vec::new();
                dec.read_to_end(&mut out).map_err(|e| format!("deflate: {}", e))?;
                raw_storage = out;
                &raw_storage
            }
            0x01 => {
                let mut dec = snap::raw::Decoder::new();
                raw_storage = dec.decompress_vec(&payload[1..]).map_err(|e| format!("snappy: {}", e))?;
                &raw_storage
            }
            _ => {
                // Pre-NetworkSettings uncompressed RequestNetworkSettings batch has no algo header!
                payload
            }
        }
    } else {
        payload
    };

    let mut r = BufReader::new(raw);
    let mut out = Vec::new();
    while r.remaining() > 0 {
        let Some(pkt_len) = r.varu32() else { break; };
        let Some(pkt_bytes) = r.slice(pkt_len as usize) else { break; };
        let mut pr = BufReader::new(pkt_bytes);
        if let Some(hdr) = pr.varu32() {
            let pid = hdr & 0x3ff;
            out.push((pid, pkt_bytes[pr.pos..].to_vec()));
        }
    }
    Ok(out)
}

// ---- Core Bedrock Data Structures ----

#[derive(Debug, Clone)]
pub struct BedrockItem {
    pub runtime_id: i32,
    pub count: u16,
    pub damage: i16,
    pub block_runtime_id: i32,
    pub stack_net_id: i32,
    pub nbt: Option<NbtTag>,
}

impl BedrockItem {
    pub fn empty() -> Self {
        Self {
            runtime_id: 0,
            count: 0,
            damage: 0,
            block_runtime_id: 0,
            stack_net_id: 0,
            nbt: None,
        }
    }
}

// ---- Outbound Packet Encoders (Bedrock v2193 / 26.50-26.52 Exact Wire Format) ----

pub fn encode_network_settings(compression_threshold: u16, algo: u16) -> Vec<u8> {
    let mut w = BufWriter::with_cap(16);
    w.packet_header(PKT_NETWORK_SETTINGS);
    w.u16_le(compression_threshold);
    w.u16_le(algo); // 0 = zlib, 1 = snappy
    w.bool(false);  // client_throttle_enabled
    w.u8(0);        // client_throttle_threshold
    w.f32_le(0.0);  // client_throttle_scalar
    w.into_vec()
}

pub fn encode_server_to_client_handshake(jwt: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(jwt.len() + 16);
    w.packet_header(PKT_SERVER_TO_CLIENT_HANDSHAKE);
    w.string(jwt);
    w.into_vec()
}

pub fn encode_play_status(status: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(8);
    w.packet_header(PKT_PLAY_STATUS);
    w.i32_be(status);
    w.into_vec()
}

/// DisconnectPacket (v975 wire format): reason(vari32), messageSkipped(varu32), kickMessage(str), filteredMessage(str)
pub fn encode_disconnect(reason: i32, msg: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(msg.len() + 24);
    w.packet_header(PKT_DISCONNECT);
    w.vari32(reason);
    w.varu32(if msg.is_empty() { 1 } else { 0 });
    if !msg.is_empty() {
        w.string(msg);
        w.string(msg);
    }
    w.into_vec()
}

/// ResourcePacksInfo (v2168 wire format)
pub fn encode_resource_packs_info() -> Vec<u8> {
    let mut w = BufWriter::with_cap(32);
    w.packet_header(PKT_RESOURCE_PACKS_INFO);
    w.bool(false); // forced_to_accept
    w.bool(false); // has_addon_packs
    w.bool(false); // scripting_enabled
    w.bool(false); // vibrant_visuals_force_disabled
    w.uuid(0, 0);  // world_template_id
    w.string("");  // world_template_version
    w.varu32(0);   // resource_pack_infos array (v2168 uses VarUInt array length)
    w.into_vec()
}

/// ResourcePackStack (v898 wire format)
pub fn encode_resource_pack_stack(game_version: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(32);
    w.packet_header(PKT_RESOURCE_PACK_STACK);
    w.bool(false);        // forced_to_accept
    w.varu32(0);          // resource_packs array
    w.string(game_version);
    w.i32_le(0);          // experiments count (LE int32)
    w.bool(false);        // experiments_previously_toggled
    w.bool(false);        // has_editor_packs
    w.into_vec()
}

pub struct StartGameParams<'a> {
    pub unique_entity_id: i64,
    pub runtime_entity_id: u64,
    pub gamemode: i32,
    pub pos: (f32, f32, f32),
    pub rot: (f32, f32),
    pub seed: u64,
    pub dimension: i32,
    pub difficulty: i32,
    pub spawn: (i32, i32, i32),
    pub hardcore: bool,
    pub level_name: &'a str,
    pub vanilla_version: &'a str,
    pub current_tick: i64,
    pub runtime_items: &'a [RuntimeItemEntry],
}

/// StartGamePacket — exact Bedrock v2168/v2193 (1.26.50 / 26.52) wire layout.
pub fn encode_start_game(p: &StartGameParams<'_>) -> Vec<u8> {
    let mut w = BufWriter::with_cap(4096);
    w.packet_header(PKT_START_GAME);

    // Header (v428 base)
    w.vari64(p.unique_entity_id);
    w.varu64(p.runtime_entity_id);
    w.vari32(p.gamemode);
    w.vec3f(p.pos.0, p.pos.1, p.pos.2);
    w.vec2f(p.rot.0, p.rot.1);

    // ---- LevelSettings (v2168 exact order) ----
    w.u64_le(p.seed);
    w.i16_le(0);                      // spawn_biome_type
    w.string("plains");               // custom_biome_name
    w.vari32(p.dimension);            // dimension_id (0=overworld, 1=nether, 2=end)
    w.vari32(1);                      // generator_id (1=infinite)
    w.vari32(p.gamemode);             // level_game_type
    w.bool(p.hardcore);               // hardcore
    w.vari32(p.difficulty);           // difficulty
    w.block_pos(p.spawn.0, p.spawn.1, p.spawn.2);
    w.bool(true);                     // achievements_disabled
    w.vari32(0);                      // editor_world_type (0=not_editor)
    w.bool(false);                    // created_in_editor
    w.bool(false);                    // exported_from_editor
    w.vari32(-1);                     // day_cycle_stop_time
    w.varu32(0);                      // edu_edition_offers (v2168 VarUInt)
    w.bool(false);                    // edu_features_enabled
    w.string("");                     // education_production_id
    w.f32_le(0.0);                    // rain_level
    w.f32_le(0.0);                    // lightning_level
    w.bool(false);                    // platform_locked_content_confirmed
    w.bool(true);                     // multiplayer_game
    w.bool(true);                     // broadcasting_to_lan
    w.vari32(3);                      // xbl_broadcast_mode (3=friends_of_friends)
    w.vari32(3);                      // platform_broadcast_mode
    w.bool(true);                     // commands_enabled
    w.bool(false);                    // texture_packs_required
    w.varu32(0);                      // gamerules array
    w.i32_le(0);                      // experiments count (LE i32)
    w.bool(false);                    // experiments_previously_toggled
    w.bool(false);                    // bonus_chest_enabled
    w.bool(false);                    // starting_with_map
    w.u8(1);                          // default_player_permission (v2168 u8: 1=member)
    w.i32_le(4);                      // server_chunk_tick_range
    w.bool(false);                    // behavior_pack_locked
    w.bool(false);                    // resource_pack_locked
    w.bool(false);                    // from_locked_world_template
    w.bool(false);                    // using_msa_gamertags_only
    w.bool(false);                    // from_world_template
    w.bool(false);                    // world_template_option_locked
    w.bool(false);                    // only_spawning_v1_villagers
    w.bool(false);                    // disabling_personas
    w.bool(false);                    // disabling_custom_skins
    w.bool(false);                    // emote_chat_muted
    w.string(p.vanilla_version);      // vanilla_version
    w.i32_le(16);                     // limited_world_width
    w.i32_le(16);                     // limited_world_height
    w.bool(false);                    // nether_type
    w.string("");                     // edu_shared_uri button_name
    w.string("");                     // edu_shared_uri link_uri
    w.bool(false);                    // force_experimental_gameplay optional (absent)
    w.u8(0);                          // chat_restriction_level
    w.bool(false);                    // disabling_player_interactions
    w.vari32(0);                      // server_editor_connection_policy (v2168)
    w.bool(false);                    // allow_anonymous_block_drops_in_editor_worlds (v2168)

    // ---- Post-LevelSettings (v428 -> v924) ----
    w.string("crimson");              // level_id
    w.string(p.level_name);           // level_name
    w.string("");                     // premium_world_template_id
    w.bool(false);                    // is_trial

    // SyncedPlayerMovementSettings (v818: rewind_history_size + server_auth_block_breaking)
    w.vari32(40);                     // rewind_history_size
    w.bool(true);                     // server_authoritative_block_breaking

    w.i64_le(p.current_tick);         // current_tick
    w.vari32(0);                      // enchantment_seed
    w.varu32(0);                      // block_properties (custom blocks = 0)
    // Item definitions moved to ItemComponentPacket in v776+, empty here in v2168:
    w.string("");                     // multiplayer_correlation_id
    w.bool(true);                     // inventories_server_authoritative
    w.string("Crimson");              // server_engine (v440)
    // Player property data (v527): empty Network NBT compound
    write_network_nbt(&mut w.buf, "", &NbtTag::Compound(BTreeMap::new()));
    w.u64_le(0);                      // block_registry_checksum
    w.uuid(0, 0);                     // world_template_id
    w.bool(false);                    // client_side_generation_enabled (v544)
    w.bool(true);                     // block_network_ids_hashed (v582: MUST be true for FNV-1a network_id!)
    w.bool(true);                     // network_permissions.server_auth_sounds (v589/v898)
    w.bool(false);                    // server_configuration_join_info optional (v924: absent)
    w.string("crimson");              // server_id (v924)
    w.string("");                     // scenario_id (v924)
    w.string("world");                // world_id (v924)
    w.string("");                     // owner_id (v924)

    w.into_vec()
}

pub fn encode_item_registry(items: &[RuntimeItemEntry]) -> Vec<u8> {
    let mut w = BufWriter::with_cap(items.len() * 28 + 16);
    w.packet_header(PKT_ITEM_COMPONENT);
    w.varu32(items.len() as u32);
    let empty_nbt = NbtTag::Compound(BTreeMap::new());
    for it in items {
        w.string(&it.name);
        w.i16_le(it.id);
        w.bool(it.component_based);
        w.vari32(it.version);
        write_network_nbt(&mut w.buf, "", &empty_nbt);
    }
    w.into_vec()
}

pub fn encode_available_entity_identifiers(raw_nbt: &[u8]) -> Vec<u8> {
    let mut w = BufWriter::with_cap(raw_nbt.len() + 8);
    w.packet_header(PKT_AVAILABLE_ENTITY_IDENTIFIERS);
    if !raw_nbt.is_empty() {
        w.raw(raw_nbt);
    } else {
        write_network_nbt(&mut w.buf, "", &NbtTag::Compound(BTreeMap::new()));
    }
    w.into_vec()
}

pub fn encode_biome_definition_list_minimal() -> Vec<u8> {
    // v1001 BiomeDefinitionListPacket: array of definitions (0) + string table (0)
    let mut w = BufWriter::with_cap(16);
    w.packet_header(PKT_BIOME_DEFINITION_LIST);
    w.varu32(0); // definitions count
    w.varu32(0); // string table count
    w.into_vec()
}

/// CreativeContentPacket (v2168/v2193 exact layout)
pub fn encode_creative_content(groups: &[CreativeGroupEntry], items: &[CreativeItemEntry]) -> Vec<u8> {
    let mut w = BufWriter::with_cap(groups.len() * 48 + items.len() * 16 + 32);
    w.packet_header(PKT_CREATIVE_CONTENT);
    w.varu32(groups.len() as u32);
    for g in groups {
        w.u8(g.category);
        w.string(&g.name);
        let icon = if g.icon_runtime_id != 0 {
            BedrockItem {
                runtime_id: g.icon_runtime_id,
                count: 1,
                damage: g.icon_damage,
                block_runtime_id: 0,
                stack_net_id: 0,
                nbt: None,
            }
        } else {
            BedrockItem::empty()
        };
        w.item_instance(&icon);
    }
    w.varu32(items.len() as u32);
    for it in items {
        w.varu32(it.net_id);
        let item = BedrockItem {
            runtime_id: it.runtime_id,
            count: 1,
            damage: it.damage,
            block_runtime_id: 0,
            stack_net_id: 0,
            nbt: None,
        };
        w.item_instance(&item);
        w.varu32(it.group_id);
    }
    w.into_vec()
}

pub fn encode_crafting_data_empty() -> Vec<u8> {
    let mut w = BufWriter::with_cap(16);
    w.packet_header(PKT_CRAFTING_DATA);
    w.varu32(0); // recipes
    w.varu32(0); // potion_mixes
    w.varu32(0); // container_mixes
    w.varu32(0); // material_reducers
    w.bool(true); // clean_recipes
    w.into_vec()
}

pub fn encode_set_time(time: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(8);
    w.packet_header(PKT_SET_TIME);
    w.vari32(time);
    w.into_vec()
}

pub fn encode_set_difficulty(diff: u32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(8);
    w.packet_header(PKT_SET_DIFFICULTY);
    w.varu32(diff);
    w.into_vec()
}

pub fn encode_set_player_game_type(gm: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(8);
    w.packet_header(PKT_SET_PLAYER_GAME_TYPE);
    w.vari32(gm);
    w.into_vec()
}

pub fn encode_set_health(hp: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(8);
    w.packet_header(PKT_SET_HEALTH);
    w.vari32(hp);
    w.into_vec()
}

pub fn encode_set_spawn_position(dim: i32, pos: (i32, i32, i32)) -> Vec<u8> {
    let mut w = BufWriter::with_cap(32);
    w.packet_header(PKT_SET_SPAWN_POSITION);
    w.vari32(1); // 1 = world spawn
    w.block_pos(pos.0, pos.1, pos.2);
    w.vari32(dim);
    w.block_pos(pos.0, pos.1, pos.2);
    w.into_vec()
}

pub fn encode_chunk_radius_updated(radius: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(8);
    w.packet_header(PKT_CHUNK_RADIUS_UPDATED);
    w.vari32(radius);
    w.into_vec()
}

pub fn encode_network_chunk_publisher_update(x: i32, y: i32, z: i32, radius_blocks: u32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(24);
    w.packet_header(PKT_NETWORK_CHUNK_PUBLISHER_UPDATE);
    w.signed_block_pos(x, y, z);
    w.varu32(radius_blocks);
    w.i32_le(0); // saved_chunks count (LE i32)
    w.into_vec()
}

/// LevelChunkPacket (v2168 wire layout)
pub fn encode_level_chunk(cx: i32, cz: i32, dim: i32, subchunk_count: u32, payload: &[u8]) -> Vec<u8> {
    let mut w = BufWriter::with_cap(payload.len() + 32);
    w.packet_header(PKT_LEVEL_CHUNK);
    w.vari32(cx);
    w.vari32(cz);
    w.vari32(dim);
    w.varu32(subchunk_count);
    w.bool(false); // subChunkLimit optional (absent when sending full subchunks directly)
    w.bool(false); // caching_enabled
    w.bytes(payload);
    w.into_vec()
}

pub fn encode_update_block(x: i32, y: i32, z: i32, runtime_id: u32, layer: u32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(24);
    w.packet_header(PKT_UPDATE_BLOCK);
    w.block_pos(x, y, z);
    w.varu32(runtime_id);
    w.varu32(3); // flags: NEIGHBORS | NETWORK
    w.varu32(layer);
    w.into_vec()
}

pub fn encode_block_actor_data(x: i32, y: i32, z: i32, tag: &NbtTag) -> Vec<u8> {
    let mut w = BufWriter::with_cap(128);
    w.packet_header(PKT_BLOCK_ACTOR_DATA);
    w.block_pos(x, y, z);
    write_network_nbt(&mut w.buf, "", tag);
    w.into_vec()
}

pub fn encode_block_event(x: i32, y: i32, z: i32, event_type: i32, event_data: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(24);
    w.packet_header(PKT_BLOCK_EVENT);
    w.block_pos(x, y, z);
    w.vari32(event_type);
    w.vari32(event_data);
    w.into_vec()
}

/// MovePlayerPacket (v2168 wire layout)
pub fn encode_move_player(
    runtime_id: u64,
    pos: (f32, f32, f32),
    pitch: f32,
    yaw: f32,
    head_yaw: f32,
    mode: u8, // 0=normal, 1=reset, 2=teleport
    on_ground: bool,
    tick: u64,
) -> Vec<u8> {
    let mut w = BufWriter::with_cap(48);
    w.packet_header(PKT_MOVE_PLAYER);
    w.varu64(runtime_id);
    w.vec3f(pos.0, pos.1, pos.2);
    w.vec3f(pitch, yaw, head_yaw);
    w.u8(mode);
    w.bool(on_ground);
    w.varu64(0); // riding_runtime_id
    if mode == 2 {
        w.bool(true);  // v2168 optional teleport info present
        w.i32_le(3);   // cause = command/server
        w.i32_le(0);   // entity_type
    } else {
        w.bool(false);
    }
    w.varu64(tick);
    w.into_vec()
}

pub fn encode_change_dimension(dim: i32, pos: (f32, f32, f32), respawn: bool) -> Vec<u8> {
    let mut w = BufWriter::with_cap(24);
    w.packet_header(PKT_CHANGE_DIMENSION);
    w.vari32(dim);
    w.vec3f(pos.0, pos.1, pos.2);
    w.bool(respawn);
    w.bool(false); // loading_screen_id optional (v712)
    w.into_vec()
}

pub fn encode_respawn(pos: (f32, f32, f32), state: u8, runtime_id: u64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(24);
    w.packet_header(PKT_RESPAWN);
    w.vec3f(pos.0, pos.1, pos.2);
    w.u8(state); // 0=searching, 1=ready_to_spawn, 2=client_ready
    w.varu64(runtime_id);
    w.into_vec()
}

/// TextPacket (v924 tagged union layout)
pub fn encode_text_chat(source: &str, msg: &str, xuid: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(source.len() + msg.len() + 32);
    w.packet_header(PKT_TEXT);
    w.bool(false); // needs_translation
    if source.is_empty() {
        // Category 0: MessageOnly -> type 0 (RAW)
        w.u8(0);
        w.u8(0);
        w.string(msg);
    } else {
        // Category 1: Authored -> type 1 (CHAT)
        w.u8(1);
        w.u8(1);
        w.string(source);
        w.string(msg);
    }
    w.string(xuid);
    w.string(""); // platform_chat_id
    w.bool(false); // filtered_message optional
    w.into_vec()
}

pub fn encode_text_system(msg: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(msg.len() + 24);
    w.packet_header(PKT_TEXT);
    w.bool(false);
    w.u8(0); // MessageOnly category
    w.u8(5); // SYSTEM type
    w.string(msg);
    w.string("");
    w.string("");
    w.bool(false);
    w.into_vec()
}

pub fn encode_text_actionbar(msg: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(msg.len() + 24);
    w.packet_header(PKT_TEXT);
    w.bool(false);
    w.u8(0); // MessageOnly category
    w.u8(10); // JUKEBOX_POPUP / TIP (4 = TIP)
    w.string(msg);
    w.string("");
    w.string("");
    w.bool(false);
    w.into_vec()
}

pub struct AttributeEntry<'a> {
    pub name: &'a str,
    pub min: f32,
    pub max: f32,
    pub value: f32,
    pub default: f32,
}

pub fn encode_update_attributes(runtime_id: u64, attrs: &[AttributeEntry<'_>], tick: u64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(attrs.len() * 48 + 24);
    w.packet_header(PKT_UPDATE_ATTRIBUTES);
    w.varu64(runtime_id);
    w.varu32(attrs.len() as u32);
    for a in attrs {
        w.f32_le(a.min);
        w.f32_le(a.max);
        w.f32_le(a.value);
        w.f32_le(a.min); // default_min (v729)
        w.f32_le(a.max); // default_max (v729)
        w.f32_le(a.default);
        w.string(a.name);
        w.varu32(0); // modifiers count
    }
    w.varu64(tick);
    w.into_vec()
}

pub fn encode_update_abilities(unique_id: i64, creative: bool, fly_speed: f32, walk_speed: f32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(48);
    w.packet_header(PKT_UPDATE_ABILITIES);
    w.i64_le(unique_id);
    w.u8(if creative { 2 } else { 1 }); // player_permission (1=member, 2=operator)
    w.u8(if creative { 1 } else { 0 }); // command_permission
    w.u8(1); // 1 ability layer (BASE)
    w.u16_le(1); // layer_type = BASE
    // abilities_set (bitmask of known abilities)
    let set_mask: u32 = 0x3ffff;
    // ability_values
    let mut val_mask: u32 = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 11) | (1 << 12);
    if creative {
        val_mask |= (1 << 7) | (1 << 8) | (1 << 9) | (1 << 10); // invulnerable, flying, mayfly, instabuild
    }
    w.u32_le(set_mask);
    w.u32_le(val_mask);
    w.f32_le(fly_speed);
    w.f32_le(1.0); // vertical_fly_speed
    w.f32_le(walk_speed);
    w.into_vec()
}

pub fn encode_add_actor(
    unique_id: i64,
    runtime_id: u64,
    bedrock_type: &str,
    pos: (f32, f32, f32),
    vel: (f32, f32, f32),
    pitch: f32,
    yaw: f32,
    head_yaw: f32,
    flags: u64,
) -> Vec<u8> {
    let mut w = BufWriter::with_cap(128);
    w.packet_header(PKT_ADD_ACTOR);
    w.vari64(unique_id);
    w.varu64(runtime_id);
    w.string(bedrock_type);
    w.vec3f(pos.0, pos.1, pos.2);
    w.vec3f(vel.0, vel.1, vel.2);
    w.f32_le(pitch);
    w.f32_le(yaw);
    w.f32_le(head_yaw);
    w.f32_le(yaw); // body_yaw
    w.varu32(0);   // attributes
    // Entity metadata: flags (key 0, type 7 = long)
    w.varu32(1);
    w.varu32(0);   // DATA_FLAGS
    w.varu32(7);   // TYPE_LONG
    w.vari64(flags as i64);
    // Synced properties (v557)
    w.varu32(0);   // int_properties
    w.varu32(0);   // float_properties
    w.varu32(0);   // links
    w.into_vec()
}

pub fn encode_add_player(
    uuid_hex: &str,
    username: &str,
    runtime_id: u64,
    pos: (f32, f32, f32),
    vel: (f32, f32, f32),
    pitch: f32,
    yaw: f32,
    head_yaw: f32,
    held: &BedrockItem,
) -> Vec<u8> {
    let mut w = BufWriter::with_cap(160);
    w.packet_header(PKT_ADD_PLAYER);
    w.uuid_hex(uuid_hex);
    w.string(username);
    w.varu64(runtime_id);
    w.string(""); // platform_chat_id
    w.vec3f(pos.0, pos.1, pos.2);
    w.vec3f(vel.0, vel.1, vel.2);
    w.f32_le(pitch);
    w.f32_le(yaw);
    w.f32_le(head_yaw);
    w.item_descriptor(held);
    w.vari32(0); // gamemode
    // Metadata: nametag (key 4, type 4 = string)
    w.varu32(1);
    w.varu32(4);
    w.varu32(4);
    w.string(username);
    // Synced properties (v557)
    w.varu32(0);
    w.varu32(0);
    // Ability data
    w.i64_le(runtime_id as i64);
    w.u8(1); // member
    w.u8(0); // normal cmd
    w.u8(0); // 0 layers
    w.varu32(0); // links
    w.string(""); // device_id
    w.i32_le(7);  // build_platform (Win10)
    w.into_vec()
}

pub fn encode_add_item_actor(
    unique_id: i64,
    runtime_id: u64,
    item: &BedrockItem,
    pos: (f32, f32, f32),
    vel: (f32, f32, f32),
) -> Vec<u8> {
    let mut w = BufWriter::with_cap(96);
    w.packet_header(PKT_ADD_ITEM_ACTOR);
    w.vari64(unique_id);
    w.varu64(runtime_id);
    w.item_descriptor(item);
    w.vec3f(pos.0, pos.1, pos.2);
    w.vec3f(vel.0, vel.1, vel.2);
    w.varu32(0); // metadata
    w.bool(false); // from_fishing
    w.into_vec()
}

pub fn encode_remove_actor(unique_id: i64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(12);
    w.packet_header(PKT_REMOVE_ACTOR);
    w.vari64(unique_id);
    w.into_vec()
}

pub fn encode_move_actor_absolute(
    runtime_id: u64,
    pos: (f32, f32, f32),
    pitch: f32,
    yaw: f32,
    head_yaw: f32,
    on_ground: bool,
    teleported: bool,
) -> Vec<u8> {
    let mut w = BufWriter::with_cap(32);
    w.packet_header(PKT_MOVE_ACTOR_ABSOLUTE);
    w.varu64(runtime_id);
    let mut flags = 0u8;
    if on_ground { flags |= 1; }
    if teleported { flags |= 2; }
    w.u8(flags);
    w.vec3f(pos.0, pos.1, pos.2);
    w.u8((pitch * 256.0 / 360.0) as i8 as u8);
    w.u8((yaw * 256.0 / 360.0) as i8 as u8);
    w.u8((head_yaw * 256.0 / 360.0) as i8 as u8);
    w.into_vec()
}

pub fn encode_set_actor_motion(runtime_id: u64, vel: (f32, f32, f32), tick: u64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(28);
    w.packet_header(PKT_SET_ACTOR_MOTION);
    w.varu64(runtime_id);
    w.vec3f(vel.0, vel.1, vel.2);
    w.varu64(tick); // v662
    w.into_vec()
}

pub fn encode_set_actor_data_flags(runtime_id: u64, flags: u64, custom_name: Option<&str>, tick: u64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(64);
    w.packet_header(PKT_SET_ACTOR_DATA);
    w.varu64(runtime_id);
    let count = if custom_name.is_some() { 2 } else { 1 };
    w.varu32(count);
    w.varu32(0); // DATA_FLAGS
    w.varu32(7); // LONG
    w.vari64(flags as i64);
    if let Some(name) = custom_name {
        w.varu32(4); // NAMETAG
        w.varu32(4); // STRING
        w.string(name);
    }
    w.varu32(0); // int_properties
    w.varu32(0); // float_properties
    w.varu64(tick);
    w.into_vec()
}

pub fn encode_actor_event(runtime_id: u64, event_id: u8, data: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(16);
    w.packet_header(PKT_ACTOR_EVENT);
    w.varu64(runtime_id);
    w.u8(event_id);
    w.vari32(data);
    w.into_vec()
}

pub fn encode_animate(action: i32, runtime_id: u64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(16);
    w.packet_header(PKT_ANIMATE);
    w.u8(action as u8);
    w.varu64(runtime_id);
    w.f32_le(0.0); // data
    w.bool(false); // swing_source optional (v898)
    w.into_vec()
}

pub fn encode_take_item_actor(item_rid: u64, taker_rid: u64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(20);
    w.packet_header(PKT_TAKE_ITEM_ACTOR);
    w.varu64(item_rid);
    w.varu64(taker_rid);
    w.into_vec()
}

pub fn encode_mob_equipment(runtime_id: u64, item: &BedrockItem, inv_slot: u8, hotbar_slot: u8, container_id: u8) -> Vec<u8> {
    let mut w = BufWriter::with_cap(64);
    w.packet_header(PKT_MOB_EQUIPMENT);
    w.varu64(runtime_id);
    w.item_descriptor(item);
    w.u8(inv_slot);
    w.u8(hotbar_slot);
    w.u8(container_id);
    w.into_vec()
}

pub fn encode_mob_armor_equipment(runtime_id: u64, armor: &[BedrockItem; 4], body: &BedrockItem) -> Vec<u8> {
    let mut w = BufWriter::with_cap(160);
    w.packet_header(PKT_MOB_ARMOR_EQUIPMENT);
    w.varu64(runtime_id);
    for a in armor {
        w.item_descriptor(a);
    }
    w.item_descriptor(body); // v1001 body slot
    w.into_vec()
}

/// InventoryContentPacket (v1001 exact layout)
pub fn encode_inventory_content(container_id: u32, items: &[BedrockItem]) -> Vec<u8> {
    let mut w = BufWriter::with_cap(items.len() * 24 + 32);
    w.packet_header(PKT_INVENTORY_CONTENT);
    w.varu32(container_id);
    w.varu32(items.len() as u32);
    for it in items {
        w.item_descriptor(it);
    }
    // FullContainerName (v748/v1001): container_enum(u8) + optional dynamic_id(bool)
    w.u8(0);
    w.bool(false);
    // storage_item (empty)
    w.item_descriptor(&BedrockItem::empty());
    w.into_vec()
}

/// InventorySlotPacket (v975 exact layout)
pub fn encode_inventory_slot(container_id: u32, slot: u32, item: &BedrockItem) -> Vec<u8> {
    let mut w = BufWriter::with_cap(64);
    w.packet_header(PKT_INVENTORY_SLOT);
    w.varu32(container_id);
    w.varu32(slot);
    w.bool(false); // optional container_name_data (v975)
    w.bool(false); // optional storage_item (v975)
    w.item_descriptor(item);
    w.into_vec()
}

pub fn encode_container_open(window_id: u8, container_type: u8, pos: (i32, i32, i32), unique_ent: i64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(24);
    w.packet_header(PKT_CONTAINER_OPEN);
    w.u8(window_id);
    w.u8(container_type);
    w.block_pos(pos.0, pos.1, pos.2);
    w.vari64(unique_ent);
    w.into_vec()
}

pub fn encode_container_close(window_id: u8, container_type: u8, server_initiated: bool) -> Vec<u8> {
    let mut w = BufWriter::with_cap(8);
    w.packet_header(PKT_CONTAINER_CLOSE);
    w.u8(window_id);
    w.u8(container_type); // v685
    w.bool(server_initiated);
    w.into_vec()
}

pub fn encode_container_set_data(window_id: u8, property: i32, value: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(16);
    w.packet_header(PKT_CONTAINER_SET_DATA);
    w.u8(window_id);
    w.vari32(property);
    w.vari32(value);
    w.into_vec()
}

/// ItemStackResponsePacket (v2193): ack client ItemStackRequest cleanly
pub fn encode_item_stack_response_ok(request_id: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(24);
    w.packet_header(PKT_ITEM_STACK_RESPONSE);
    w.varu32(1); // 1 response entry
    w.u8(0);     // status = OK
    w.vari32(request_id);
    w.varu32(0); // containers updated (server follows with authoritative InventoryContent/Slot)
    w.into_vec()
}

pub fn encode_level_event(event_id: i32, pos: (f32, f32, f32), data: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(24);
    w.packet_header(PKT_LEVEL_EVENT);
    w.vari32(event_id);
    w.vec3f(pos.0, pos.1, pos.2);
    w.vari32(data);
    w.into_vec()
}

/// PlaySoundPacket (v2193 layout)
pub fn encode_play_sound(sound: &str, pos: (f32, f32, f32), volume: f32, pitch: f32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(sound.len() + 36);
    w.packet_header(PKT_PLAY_SOUND);
    w.string(sound);
    w.block_pos((pos.0 * 8.0) as i32, (pos.1 * 8.0) as i32, (pos.2 * 8.0) as i32);
    w.f32_le(volume);
    w.f32_le(pitch);
    w.vari32(0);   // loop_count (v2193)
    w.bool(false); // bypass_listener_range_check (v2193)
    w.bool(false); // optional server_sound_handle
    w.bool(false); // optional playback_position_seconds
    w.into_vec()
}

pub fn encode_spawn_particle_effect(dim: u8, pos: (f32, f32, f32), ident: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(ident.len() + 32);
    w.packet_header(PKT_SPAWN_PARTICLE_EFFECT);
    w.u8(dim);
    w.vari64(-1); // unique_entity_id
    w.vec3f(pos.0, pos.1, pos.2);
    w.string(ident);
    w.bool(false); // molang_vars optional
    w.into_vec()
}

/// BossEventPacket (v2193 layout)
pub fn encode_boss_event_show(boss_uid: i64, title: &str, health_pct: f32, color: u8, overlay: u8) -> Vec<u8> {
    let mut w = BufWriter::with_cap(title.len() * 2 + 32);
    w.packet_header(PKT_BOSS_EVENT);
    w.vari64(boss_uid);
    w.u8(0); // CREATE
    w.string(title);
    w.string(title); // filtered_title
    w.f32_le(health_pct.clamp(0.0, 1.0));
    w.u8(color);
    w.u8(overlay);
    w.into_vec()
}

pub fn encode_boss_event_remove(boss_uid: i64) -> Vec<u8> {
    let mut w = BufWriter::with_cap(16);
    w.packet_header(PKT_BOSS_EVENT);
    w.vari64(boss_uid);
    w.u8(2); // REMOVE
    w.into_vec()
}

pub fn encode_set_title(action: i32, text: &str, fade_in: i32, stay: i32, fade_out: i32) -> Vec<u8> {
    let mut w = BufWriter::with_cap(text.len() + 36);
    w.packet_header(PKT_SET_TITLE);
    w.vari32(action);
    w.string(text);
    w.vari32(fade_in);
    w.vari32(stay);
    w.vari32(fade_out);
    w.string(""); // xuid
    w.string(""); // platform_online_id
    w.string(text); // filtered_title (v712)
    w.into_vec()
}

pub fn encode_set_display_objective(slot: &str, obj_name: &str, display_name: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(64);
    w.packet_header(PKT_SET_DISPLAY_OBJECTIVE);
    w.string(slot);
    w.string(obj_name);
    w.string(display_name);
    w.string("dummy");
    w.vari32(1); // descending
    w.into_vec()
}

pub fn encode_remove_objective(obj_name: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(32);
    w.packet_header(PKT_REMOVE_OBJECTIVE);
    w.string(obj_name);
    w.into_vec()
}

/// PlayerListPacket REMOVE (v2168/v2193 exact layout)
pub fn encode_player_list_remove(uuid_hex: &str) -> Vec<u8> {
    let mut w = BufWriter::with_cap(32);
    w.packet_header(PKT_PLAYER_LIST);
    w.varu32(1); // entries count
    w.varu32(0); // action tag (0 = REMOVE)
    w.u8(1);     // action ordinal (1 = REMOVE)
    w.uuid_hex(uuid_hex);
    w.into_vec()
}

/// PlayerListPacket ADD (v2168/v2193 exact layout with clean 64x64 RGBA skin)
pub fn encode_player_list_add(
    uuid_hex: &str,
    unique_id: i64,
    name: &str,
    xuid: &str,
    skin_rgba: Option<(u32, u32, &[u8])>,
) -> Vec<u8> {
    let default_skin: Vec<u8>;
    let (sw, sh, sbytes): (u32, u32, &[u8]) = if let Some((w, h, b)) = skin_rgba {
        if !b.is_empty() && b.len() == (w * h * 4) as usize {
            (w, h, b)
        } else {
            default_skin = vec![0x4a, 0x8b, 0xa8, 0xff].repeat(64 * 64);
            (64, 64, &default_skin)
        }
    } else {
        default_skin = vec![0x4a, 0x8b, 0xa8, 0xff].repeat(64 * 64);
        (64, 64, &default_skin)
    };
    let mut w = BufWriter::with_cap(sbytes.len() + 256);
    w.packet_header(PKT_PLAYER_LIST);
    w.varu32(1); // entries count
    w.varu32(1); // action tag (1 = ADD)
    w.u8(0);     // action ordinal (0 = ADD)
    w.uuid_hex(uuid_hex);
    w.vari64(unique_id);
    w.string(name);
    w.string(xuid);
    w.string(""); // platform_chat_id
    w.i32_le(-1); // build_platform
    // writeSkin (BedrockCodecHelper_v2168 exact field order)
    let skin_id = format!("{}_skin", uuid_hex);
    w.string(&skin_id);
    w.string(""); // playFabId
    w.string("{\"geometry\":{\"default\":\"geometry.humanoid.custom\"}}");
    w.u32_le(sw);
    w.u32_le(sh);
    w.bytes(sbytes);
    w.varu32(0); // animations
    w.u32_le(0);
    w.u32_le(0);
    w.bytes(&[]); // capeData
    w.string(""); // geometryData
    w.string("1.26.50"); // geometryDataEngineVersion
    w.string(""); // animationData
    w.string(""); // capeId
    w.string(&skin_id); // fullSkinId
    w.u8(0);      // armSize (v2168: 0=wide)
    w.i32_le(0);  // skinColor ARGB (v2168)
    w.varu32(0);  // personaPieces
    w.varu32(0);  // tintColors
    w.bool(false); // premium
    w.bool(false); // persona
    w.bool(false); // capeOnClassic
    w.bool(true);  // primaryUser
    w.bool(true);  // overridingPlayerAppearance
    w.string("");  // overrideData
    w.string("");  // profileHash
    w.bool(false); // isTeacher
    w.bool(false); // isHost
    w.bool(false); // isSubClient (v649)
    w.i32_le(-1);  // locatorBar color ARGB (v800)
    w.into_vec()
}

/// MobEffectPacket (v898/v2193 exact layout)
pub fn encode_mob_effect(
    runtime_id: u64,
    event: u8,
    effect_id: i32,
    amplifier: i32,
    particles: bool,
    duration: i32,
    tick: u64,
    ambient: bool,
) -> Vec<u8> {
    let mut w = BufWriter::with_cap(32);
    w.packet_header(PKT_MOB_EFFECT);
    w.varu64(runtime_id);
    w.u8(event);
    w.vari32(effect_id);
    w.vari32(amplifier);
    w.bool(particles);
    w.vari32(duration);
    w.varu64(tick);
    w.bool(ambient);
    w.into_vec()
}

/// SetActorLinkPacket (v712/v2193 exact layout)
pub fn encode_set_entity_link(
    vehicle_uid: i64,
    rider_uid: i64,
    link_type: u8,
    immediate: bool,
) -> Vec<u8> {
    let mut w = BufWriter::with_cap(32);
    w.packet_header(PKT_SET_ACTOR_LINK);
    w.vari64(vehicle_uid);
    w.vari64(rider_uid);
    w.u8(link_type);
    w.bool(immediate);
    w.bool(false);
    w.f32_le(0.0);
    w.into_vec()
}

pub fn encode_available_commands(cmds: &[String]) -> Vec<u8> {
    let mut w = BufWriter::with_cap(cmds.len() * 24 + 64);
    w.packet_header(PKT_AVAILABLE_COMMANDS);
    w.varu32(0); // enum_values
    w.varu32(0); // chained_subcommand_values
    w.varu32(0); // suffixes
    w.varu32(0); // enums
    w.varu32(0); // chained_subcommands
    w.varu32(cmds.len() as u32);
    for cmd in cmds {
        w.string(cmd);
        w.string(""); // description
        w.u16_le(0);  // flags
        w.string("any"); // permission_level (v898 string!)
        w.i32_le(-1); // aliases enum index
        w.varu32(0);  // subcommands
        w.varu32(1);  // 1 overload with optional rawtext arg so Bedrock accepts any args
        w.bool(false); // chaining
        w.varu32(1);   // 1 param
        w.string("args");
        w.u32_le(0x0010_0000 | 58); // ARG_FLAG_VALID | ARG_TYPE_RAWTEXT
        w.bool(true);  // optional
        w.u8(0);       // options
    }
    w.varu32(0); // dynamic_enums
    w.varu32(0); // enum_constraints
    w.into_vec()
}

// ---- Inbound Packet Decoders ----

#[derive(Debug)]
pub struct DecodedLogin {
    pub protocol_version: i32,
    pub auth_json: String,
    pub client_data_jwt: String,
}

pub fn decode_login(payload: &[u8]) -> Result<DecodedLogin, String> {
    let mut r = BufReader::new(payload);
    let protocol_version = r.i32_be().ok_or("login missing protocol")?;
    let blob = r.bytes().ok_or("login missing payload blob")?;
    let mut br = BufReader::new(blob);
    let auth_len = br.i32_le().ok_or("login missing auth len")? as usize;
    let auth_bytes = br.slice(auth_len).ok_or("login truncated auth json")?;
    let cd_len = br.i32_le().ok_or("login missing client_data len")? as usize;
    let cd_bytes = br.slice(cd_len).ok_or("login truncated client_data")?;
    Ok(DecodedLogin {
        protocol_version,
        auth_json: String::from_utf8_lossy(auth_bytes).to_string(),
        client_data_jwt: String::from_utf8_lossy(cd_bytes).to_string(),
    })
}

#[derive(Debug, Clone)]
pub struct DecodedBlockAction {
    pub action: i32, // 0=start_break, 1=abort_break, 2=stop_break, 25=predict_destroy, 26=continue_destroy
    pub x: i32,
    pub y: i32,
    pub z: i32,
    pub face: i32,
}

#[derive(Debug, Clone)]
pub struct DecodedItemUse {
    pub action_type: u32, // 0=click_block, 1=click_air, 2=break_block
    pub block_pos: (i32, i32, i32),
    pub face: i32,
    pub hotbar_slot: i32,
    pub click_pos: (f32, f32, f32),
}

#[derive(Debug, Clone)]
pub struct DecodedAuthInput {
    pub pitch: f32,
    pub yaw: f32,
    pub pos: (f32, f32, f32),
    pub head_yaw: f32,
    pub input_flags: u128,
    pub tick: u64,
    pub item_use: Option<DecodedItemUse>,
    pub block_actions: Vec<DecodedBlockAction>,
}

/// PlayerAuthInputPacket (v2193 exact wire layout)
pub fn decode_player_auth_input(payload: &[u8]) -> Option<DecodedAuthInput> {
    let mut r = BufReader::new(payload);
    let pitch = r.f32_le()?;
    let yaw = r.f32_le()?;
    let pos = r.vec3f()?;
    let _move_x = r.f32_le()?;
    let _move_z = r.f32_le()?;
    let head_yaw = r.f32_le()?;
    let input_flags = r.varu128()?;
    let _input_mode = r.varu32()?;
    let _play_mode = r.varu32()?;
    let _interaction_model = r.vari32()?;
    let _interact_rot = r.vec2f()?;
    let tick = r.varu64()?;
    let _delta = r.vec3f()?;

    // v2193 uses explicit boolean guards for optional sub-sections!
    let has_item_use = r.bool().unwrap_or(false);
    let mut item_use = None;
    if has_item_use {
        let _legacy_req_id = r.vari32().unwrap_or(0);
        if _legacy_req_id != 0 {
            let n = r.varu32().unwrap_or(0) as usize;
            for _ in 0..n.min(64) {
                let _ = r.u8();
                let _ = r.bytes();
            }
        }
        // inventory actions array
        let act_n = r.varu32().unwrap_or(0) as usize;
        for _ in 0..act_n.min(64) {
            let src_type = r.varu32().unwrap_or(0);
            if src_type == 0 { let _ = r.vari32(); }
            else if src_type == 2 { let _ = r.varu32(); }
            else if src_type == 99999 { let _ = r.vari32(); }
            let _slot = r.varu32();
            let _ = r.skip_item_descriptor();
            let _ = r.skip_item_descriptor();
        }
        let action_type = r.varu32().unwrap_or(0);
        let _trigger_type = r.varu32().unwrap_or(0);
        let block_pos = r.block_pos().unwrap_or((0, 0, 0));
        let face = r.vari32().unwrap_or(1);
        let hotbar_slot = r.vari32().unwrap_or(0);
        let _ = r.skip_item_descriptor();
        let _player_pos = r.vec3f().unwrap_or((0.0, 0.0, 0.0));
        let click_pos = r.vec3f().unwrap_or((0.5, 0.5, 0.5));
        let _block_rid = r.varu32().unwrap_or(0);
        let _client_pred = r.u8().unwrap_or(0);
        let _cooldown = r.u8().unwrap_or(0);
        item_use = Some(DecodedItemUse { action_type, block_pos, face, hotbar_slot, click_pos });
    }

    let has_item_stack_req = r.bool().unwrap_or(false);
    if has_item_stack_req {
        // Item stack request embedded in PlayerAuthInput — skip cleanly if present
        let _ = r.vari32();
    }

    let has_block_actions = r.bool().unwrap_or(false);
    let mut block_actions = Vec::new();
    if has_block_actions {
        let count = r.vari32().unwrap_or(0).clamp(0, 64) as usize;
        for _ in 0..count {
            let Some(action) = r.vari32() else { break; };
            if matches!(action, 0 | 1 | 2 | 25 | 26 | 27 | 35) {
                let x = r.vari32().unwrap_or(0);
                let y = r.vari32().unwrap_or(0);
                let z = r.vari32().unwrap_or(0);
                let face = r.vari32().unwrap_or(1);
                block_actions.push(DecodedBlockAction { action, x, y, z, face });
            }
        }
    }

    Some(DecodedAuthInput {
        pitch,
        yaw,
        pos,
        head_yaw,
        input_flags,
        tick,
        item_use,
        block_actions,
    })
}

/// Decode TextPacket (v924) inbound chat message from Bedrock client.
pub fn decode_text_message(payload: &[u8]) -> Option<String> {
    let mut r = BufReader::new(payload);
    let _needs_tr = r.bool()?;
    let cat = r.u8()?;
    let _ty = r.u8()?;
    match cat {
        0 => r.string(), // MessageOnly
        1 => {
            let _src = r.string()?;
            r.string()
        }
        2 => r.string(),
        _ => None,
    }
}

/// Decode CommandRequestPacket (v898): command(str), origin...
pub fn decode_command_request(payload: &[u8]) -> Option<String> {
    let mut r = BufReader::new(payload);
    let cmd = r.string()?;
    Some(cmd.trim_start_matches('/').to_string())
}

/// Decode ResourcePackClientResponse (v2168): status(varu32)
pub fn decode_resource_pack_response(payload: &[u8]) -> Option<u32> {
    let mut r = BufReader::new(payload);
    r.varu32()
}

/// Decode InteractPacket (v898): action(u8), target_runtime_id(varu64)
pub fn decode_interact(payload: &[u8]) -> Option<(u8, u64)> {
    let mut r = BufReader::new(payload);
    let act = r.u8()?;
    let target = r.varu64()?;
    Some((act, target))
}

/// Decode InventoryTransactionPacket (v2193) — handles UseItemOnEntity (attack/interact) & UseItem & ReleaseItem!
#[derive(Debug)]
pub enum DecodedInvTx {
    AttackEntity { target_runtime_id: u64, hotbar_slot: i32 },
    InteractEntity { target_runtime_id: u64, hotbar_slot: i32 },
    UseItem(DecodedItemUse),
    ReleaseItem { action_type: u32, hotbar_slot: i32 },
    Other,
}

pub fn decode_inventory_transaction(payload: &[u8]) -> Option<DecodedInvTx> {
    let mut r = BufReader::new(payload);
    let legacy_req_id = r.vari32()?;
    if legacy_req_id != 0 {
        let n = r.varu32()? as usize;
        for _ in 0..n.min(64) {
            let _ = r.u8()?;
            let _ = r.bytes()?;
        }
    }
    let tx_type = r.varu32()?;
    let act_n = r.varu32()? as usize;
    for _ in 0..act_n.min(64) {
        let src_type = r.varu32()?;
        if src_type == 0 || src_type == 99999 { let _ = r.vari32()?; }
        else if src_type == 2 { let _ = r.varu32()?; }
        let _slot = r.varu32()?;
        let _ = r.skip_item_descriptor()?;
        let _ = r.skip_item_descriptor()?;
    }
    match tx_type {
        2 => {
            // ITEM_USE
            let action_type = r.varu32()?;
            let _trigger_type = r.varu32()?;
            let block_pos = r.block_pos()?;
            let face = r.vari32()?;
            let hotbar_slot = r.vari32()?;
            let _ = r.skip_item_descriptor()?;
            let _ppos = r.vec3f()?;
            let click_pos = r.vec3f()?;
            Some(DecodedInvTx::UseItem(DecodedItemUse { action_type, block_pos, face, hotbar_slot, click_pos }))
        }
        3 => {
            // ITEM_USE_ON_ENTITY
            let target_rid = r.varu64()?;
            let action_type = r.varu32()?; // 0=interact, 1=attack
            let hotbar_slot = r.vari32()?;
            if action_type == 1 {
                Some(DecodedInvTx::AttackEntity { target_runtime_id: target_rid, hotbar_slot })
            } else {
                Some(DecodedInvTx::InteractEntity { target_runtime_id: target_rid, hotbar_slot })
            }
        }
        4 => {
            // ITEM_RELEASE
            let action_type = r.varu32()?;
            let hotbar_slot = r.vari32()?;
            Some(DecodedInvTx::ReleaseItem { action_type, hotbar_slot })
        }
        _ => Some(DecodedInvTx::Other),
    }
}

/// Decode ItemStackRequestPacket (first request ID + actions for server-authoritative inventory transfers).
#[derive(Debug, Clone)]
pub struct DecodedStackAction {
    pub action_type: u8, // 0=take, 1=place, 2=swap, 3=drop, 4=destroy, 5=consume, 12=craft_recipe
    pub count: u8,
    pub src_container: u8,
    pub src_slot: u8,
    pub dst_container: u8,
    pub dst_slot: u8,
}

#[derive(Debug)]
pub struct DecodedStackRequest {
    pub request_id: i32,
    pub actions: Vec<DecodedStackAction>,
}

fn read_slot_info(r: &mut BufReader<'_>) -> Option<(u8, u8)> {
    let cont = r.u8()?;
    let has_dyn = r.bool()?;
    if has_dyn { let _ = r.i32_le()?; }
    let slot = r.u8()?;
    let _net_id = r.i32_le()?;
    Some((cont, slot))
}

pub fn decode_item_stack_requests(payload: &[u8]) -> Vec<DecodedStackRequest> {
    let mut out = Vec::new();
    let mut r = BufReader::new(payload);
    let Some(req_cnt) = r.varu32() else { return out; };
    for _ in 0..req_cnt.min(16) {
        let Some(request_id) = r.vari32() else { break; };
        let Some(act_cnt) = r.varu32() else { break; };
        let mut actions = Vec::new();
        for _ in 0..act_cnt.min(32) {
            let Some(atype) = r.u8() else { break; };
            match atype {
                0 | 1 => {
                    // Take / Place
                    let Some(count) = r.u8() else { break; };
                    let Some((sc, ss)) = read_slot_info(&mut r) else { break; };
                    let Some((dc, ds)) = read_slot_info(&mut r) else { break; };
                    actions.push(DecodedStackAction { action_type: atype, count, src_container: sc, src_slot: ss, dst_container: dc, dst_slot: ds });
                }
                2 => {
                    // Swap
                    let Some((sc, ss)) = read_slot_info(&mut r) else { break; };
                    let Some((dc, ds)) = read_slot_info(&mut r) else { break; };
                    actions.push(DecodedStackAction { action_type: 2, count: 0, src_container: sc, src_slot: ss, dst_container: dc, dst_slot: ds });
                }
                3 => {
                    // Drop
                    let Some(count) = r.u8() else { break; };
                    let Some((sc, ss)) = read_slot_info(&mut r) else { break; };
                    let _randomly = r.bool();
                    actions.push(DecodedStackAction { action_type: 3, count, src_container: sc, src_slot: ss, dst_container: 0, dst_slot: 0 });
                }
                4 | 5 => {
                    // Destroy / Consume
                    let Some(count) = r.u8() else { break; };
                    let Some((sc, ss)) = read_slot_info(&mut r) else { break; };
                    actions.push(DecodedStackAction { action_type: atype, count, src_container: sc, src_slot: ss, dst_container: 0, dst_slot: 0 });
                }
                _ => break,
            }
        }
        // Skip filter strings + filter cause
        if let Some(fc) = r.varu32() {
            for _ in 0..fc.min(16) { let _ = r.string(); }
        }
        let _ = r.i32_le();
        out.push(DecodedStackRequest { request_id, actions });
    }
    out
}

// ---- Bedrock SubChunk v9 Paletted Encoder (Y-X-Z order, dual-layer waterlogging!) ----

/// Encode a single 16x16x16 Bedrock SubChunk (version 9) from Java state IDs.
/// `blocks_yxz`: 4096 entries in Bedrock order `idx = (x << 8) | (z << 4) | y`!
pub fn encode_subchunk_v9(
    subchunk_y: i8,
    layer0_nids: &[i32; 4096],
    layer1_nids: Option<&[i32; 4096]>,
    out: &mut Vec<u8>,
) {
    out.push(9); // SubChunk format version 9
    let num_layers: u8 = if layer1_nids.is_some() { 2 } else { 1 };
    out.push(num_layers);
    out.push(subchunk_y as u8);

    encode_paletted_storage(layer0_nids, out);
    if let Some(l1) = layer1_nids {
        encode_paletted_storage(l1, out);
    }
}

fn encode_paletted_storage(values: &[i32; 4096], out: &mut Vec<u8>) {
    // Build compact palette preserving insertion order
    let mut palette: Vec<i32> = Vec::with_capacity(32);
    let mut indices = [0u16; 4096];
    let mut fast_map: std::collections::HashMap<i32, u16> = std::collections::HashMap::with_capacity(64);
    for (i, &v) in values.iter().enumerate() {
        let idx = if let Some(&existing) = fast_map.get(&v) {
            existing
        } else {
            let ni = palette.len() as u16;
            palette.push(v);
            fast_map.insert(v, ni);
            ni
        };
        indices[i] = idx;
    }

    if palette.len() == 1 {
        // 0-bit single-value storage: header = (0 << 1) | 1 (network runtime flag)
        out.push(1);
        let mut w = BufWriter::with_cap(8);
        w.vari32(palette[0]);
        out.extend_from_slice(&w.buf);
        return;
    }

    let bpb: u8 = match palette.len() {
        2 => 1,
        3..=4 => 2,
        5..=8 => 3,
        9..=16 => 4,
        17..=32 => 5,
        33..=64 => 6,
        65..=256 => 8,
        _ => 16,
    };

    // Header byte: (bits_per_block << 1) | 1 (runtime flag)
    out.push((bpb << 1) | 1);
    let blocks_per_word = 32usize / (bpb as usize);
    let word_count = (4096 + blocks_per_word - 1) / blocks_per_word;
    let mask = (1u32 << bpb) - 1;
    let mut bi = 0usize;
    for _ in 0..word_count {
        let mut word = 0u32;
        for slot in 0..blocks_per_word {
            if bi < 4096 {
                word |= ((indices[bi] as u32) & mask) << (slot * (bpb as usize));
                bi += 1;
            }
        }
        out.extend_from_slice(&word.to_le_bytes());
    }

    let mut w = BufWriter::with_cap(palette.len() * 5 + 8);
    w.vari32(palette.len() as i32);
    for &nid in &palette {
        w.vari32(nid);
    }
    out.extend_from_slice(&w.buf);
}

/// Encode 24 uniform/paletted Bedrock 3D biome sections (Overworld: 24, Nether: 8, End: 16).
pub fn encode_chunk_biomes(section_biomes: &[u16], out: &mut Vec<u8>) {
    for &bid in section_biomes {
        // 0-bit uniform biome section: header = (0 << 1) | 1, followed by ZigZag VarInt biome ID
        out.push(1);
        let mut w = BufWriter::with_cap(4);
        w.vari32(bid as i32);
        out.extend_from_slice(&w.buf);
    }
}
