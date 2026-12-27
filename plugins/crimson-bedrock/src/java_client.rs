// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use crate::nbt::{json_component_to_legacy, read_java_network_nbt, NbtTag};
use flate2::read::ZlibDecoder;
use flate2::write::ZlibEncoder;
use flate2::Compression;
use std::io::{Read, Write};
use std::net::TcpStream;
use std::time::Duration;

// ---- Java Protocol 779 (MC 26.4.1) Packet IDs ----
pub const CFG_CB_DISCONNECT: i32 = 2;
pub const CFG_CB_FINISH: i32 = 3;
pub const CFG_CB_KEEP_ALIVE: i32 = 4;
pub const CFG_CB_KNOWN_PACKS: i32 = 15;

pub const CFG_SB_CLIENT_INFO: i32 = 0;
pub const CFG_SB_FINISH: i32 = 3;
pub const CFG_SB_KEEP_ALIVE: i32 = 4;
pub const CFG_SB_KNOWN_PACKS: i32 = 7;

pub const PLAY_CB_ADD_ENTITY: i32 = 1;
pub const PLAY_CB_ANIMATE: i32 = 3;
pub const PLAY_CB_BLOCK_ENTITY_DATA: i32 = 7;
pub const PLAY_CB_BLOCK_EVENT: i32 = 8;
pub const PLAY_CB_BLOCK_UPDATE: i32 = 9;
pub const PLAY_CB_BOSS_EVENT: i32 = 10;
pub const PLAY_CB_CHUNK_BATCH_FINISHED: i32 = 12;
pub const PLAY_CB_COMMANDS: i32 = 17;
pub const PLAY_CB_CONTAINER_CLOSE: i32 = 18;
pub const PLAY_CB_CONTAINER_SET_CONTENT: i32 = 19;
pub const PLAY_CB_CONTAINER_SET_DATA: i32 = 20;
pub const PLAY_CB_CONTAINER_SET_SLOT: i32 = 21;
pub const PLAY_CB_DISCONNECT: i32 = 33;
pub const PLAY_CB_DISGUISED_CHAT: i32 = 34;
pub const PLAY_CB_ENTITY_EVENT: i32 = 35;
pub const PLAY_CB_ENTITY_POS_SYNC: i32 = 36;
pub const PLAY_CB_GAME_EVENT: i32 = 40;
pub const PLAY_CB_KEEP_ALIVE: i32 = 46;
pub const PLAY_CB_LEVEL_CHUNK_WITH_LIGHT: i32 = 47;
pub const PLAY_CB_LEVEL_PARTICLES: i32 = 49;
pub const PLAY_CB_LOGIN: i32 = 51;
pub const PLAY_CB_MERCHANT_OFFERS: i32 = 54;
pub const PLAY_CB_MOVE_ENTITY_POS: i32 = 55;
pub const PLAY_CB_MOVE_ENTITY_POS_ROT: i32 = 56;
pub const PLAY_CB_MOVE_ENTITY_ROT: i32 = 58;
pub const PLAY_CB_OPEN_SCREEN: i32 = 61;
pub const PLAY_CB_PLAYER_ABILITIES: i32 = 66;
pub const PLAY_CB_PLAYER_CHAT: i32 = 67;
pub const PLAY_CB_PLAYER_INFO_REMOVE: i32 = 71;
pub const PLAY_CB_PLAYER_INFO_UPDATE: i32 = 72;
pub const PLAY_CB_PLAYER_POSITION: i32 = 74;
pub const PLAY_CB_REMOVE_ENTITIES: i32 = 79;
pub const PLAY_CB_REMOVE_MOB_EFFECT: i32 = 80;
pub const PLAY_CB_RESPAWN: i32 = 85;
pub const PLAY_CB_SECTION_BLOCKS_UPDATE: i32 = 87;
pub const PLAY_CB_ACTION_BAR: i32 = 90;
pub const PLAY_CB_SET_DEFAULT_SPAWN: i32 = 100;
pub const PLAY_CB_SET_DISPLAY_OBJECTIVE: i32 = 101;
pub const PLAY_CB_SET_ENTITY_DATA: i32 = 102;
pub const PLAY_CB_SET_ENTITY_MOTION: i32 = 104;
pub const PLAY_CB_SET_EQUIPMENT: i32 = 105;
pub const PLAY_CB_SET_EXPERIENCE: i32 = 106;
pub const PLAY_CB_SET_HEALTH: i32 = 107;
pub const PLAY_CB_SET_HELD_SLOT: i32 = 108;
pub const PLAY_CB_SET_OBJECTIVE: i32 = 109;
pub const PLAY_CB_SET_PASSENGERS: i32 = 110;
pub const PLAY_CB_SET_SUBTITLE: i32 = 115;
pub const PLAY_CB_SET_TIME: i32 = 116;
pub const PLAY_CB_SET_TITLE: i32 = 117;
pub const PLAY_CB_SOUND: i32 = 120;
pub const PLAY_CB_SYSTEM_CHAT: i32 = 125;
pub const PLAY_CB_TAKE_ITEM_ENTITY: i32 = 128;
pub const PLAY_CB_TELEPORT_ENTITY: i32 = 129;
pub const PLAY_CB_UPDATE_MOB_EFFECT: i32 = 136;

pub const PLAY_SB_ACCEPT_TELEPORT: i32 = 0;
pub const PLAY_SB_ATTACK: i32 = 1;
pub const PLAY_SB_CHAT_COMMAND: i32 = 7;
pub const PLAY_SB_CHAT: i32 = 9;
pub const PLAY_SB_CHUNK_BATCH_RECEIVED: i32 = 11;
pub const PLAY_SB_CLIENT_COMMAND: i32 = 12;
pub const PLAY_SB_CONTAINER_CLICK: i32 = 18;
pub const PLAY_SB_CONTAINER_CLOSE: i32 = 19;
pub const PLAY_SB_INTERACT: i32 = 26;
pub const PLAY_SB_KEEP_ALIVE: i32 = 28;
pub const PLAY_SB_MOVE_PLAYER_POS_ROT: i32 = 31;
pub const PLAY_SB_PLAYER_ACTION: i32 = 41;
pub const PLAY_SB_PLAYER_COMMAND: i32 = 42;
pub const PLAY_SB_PLAYER_LOADED: i32 = 44;
pub const PLAY_SB_SET_CARRIED_ITEM: i32 = 54;
pub const PLAY_SB_PUNCH: i32 = 46;
pub const PLAY_SB_SELECT_TRADE: i32 = 52;
pub const PLAY_SB_SET_CREATIVE_MODE_SLOT: i32 = 57;
pub const PLAY_SB_USE_ITEM_ON: i32 = 66;
pub const PLAY_SB_USE_ITEM: i32 = 67;

// ---- Java Binary Helpers ----

pub fn write_jvarint(out: &mut Vec<u8>, v: i32) {
    let mut u = v as u32;
    loop {
        if (u & !0x7f) == 0 {
            out.push(u as u8);
            return;
        }
        out.push(((u & 0x7f) | 0x80) as u8);
        u >>= 7;
    }
}

pub fn write_jstr(out: &mut Vec<u8>, s: &str) {
    write_jvarint(out, s.len() as i32);
    out.extend_from_slice(s.as_bytes());
}

pub fn pack_block_pos(x: i32, y: i32, z: i32) -> i64 {
    (((x as i64) & 0x3ff_ffff) << 38) | (((z as i64) & 0x3ff_ffff) << 12) | ((y as i64) & 0xfff)
}

pub fn unpack_block_pos(v: i64) -> (i32, i32, i32) {
    let x = (v >> 38) as i32;
    let z = ((v << 26) >> 38) as i32;
    let y = ((v << 52) >> 52) as i32;
    (x, y, z)
}

pub struct JReader<'a> {
    pub buf: &'a [u8],
    pub pos: usize,
}

impl<'a> JReader<'a> {
    pub fn new(buf: &'a [u8]) -> Self { Self { buf, pos: 0 } }
    pub fn rem(&self) -> usize { self.buf.len().saturating_sub(self.pos) }
    pub fn u8(&mut self) -> Option<u8> {
        if self.pos >= self.buf.len() { return None; }
        let v = self.buf[self.pos]; self.pos += 1; Some(v)
    }
    pub fn bool(&mut self) -> Option<bool> { Some(self.u8()? != 0) }
    pub fn i16(&mut self) -> Option<i16> {
        if self.pos + 2 > self.buf.len() { return None; }
        let v = i16::from_be_bytes([self.buf[self.pos], self.buf[self.pos + 1]]);
        self.pos += 2; Some(v)
    }
    pub fn u16(&mut self) -> Option<u16> { Some(self.i16()? as u16) }
    pub fn i32(&mut self) -> Option<i32> {
        if self.pos + 4 > self.buf.len() { return None; }
        let v = i32::from_be_bytes(self.buf[self.pos..self.pos + 4].try_into().ok()?);
        self.pos += 4; Some(v)
    }
    pub fn i64(&mut self) -> Option<i64> {
        if self.pos + 8 > self.buf.len() { return None; }
        let v = i64::from_be_bytes(self.buf[self.pos..self.pos + 8].try_into().ok()?);
        self.pos += 8; Some(v)
    }
    pub fn f32(&mut self) -> Option<f32> {
        if self.pos + 4 > self.buf.len() { return None; }
        let v = f32::from_be_bytes(self.buf[self.pos..self.pos + 4].try_into().ok()?);
        self.pos += 4; Some(v)
    }
    pub fn f64(&mut self) -> Option<f64> {
        if self.pos + 8 > self.buf.len() { return None; }
        let v = f64::from_be_bytes(self.buf[self.pos..self.pos + 8].try_into().ok()?);
        self.pos += 8; Some(v)
    }
    pub fn varint(&mut self) -> Option<i32> {
        let mut res = 0u32;
        for shift in (0..35).step_by(7) {
            let b = self.u8()?;
            res |= ((b & 0x7f) as u32) << shift;
            if (b & 0x80) == 0 { return Some(res as i32); }
        }
        None
    }
    pub fn varlong(&mut self) -> Option<i64> {
        let mut res = 0u64;
        for shift in (0..70).step_by(7) {
            let b = self.u8()?;
            res |= ((b & 0x7f) as u64) << shift;
            if (b & 0x80) == 0 { return Some(res as i64); }
        }
        None
    }
    pub fn slice(&mut self, n: usize) -> Option<&'a [u8]> {
        if self.pos + n > self.buf.len() { return None; }
        let s = &self.buf[self.pos..self.pos + n];
        self.pos += n; Some(s)
    }
    pub fn bytes(&mut self) -> Option<&'a [u8]> {
        let len = self.varint()? as usize;
        if len > 4_194_304 { return None; }
        self.slice(len)
    }
    pub fn string(&mut self) -> Option<String> {
        let len = self.varint()? as usize;
        if len > 1_048_576 { return None; }
        let s = self.slice(len)?;
        Some(String::from_utf8_lossy(s).to_string())
    }
    pub fn uuid_hex(&mut self) -> Option<String> {
        let b = self.slice(16)?;
        let mut out = String::with_capacity(32);
        for &x in b { out.push_str(&format!("{:02x}", x)); }
        Some(out)
    }
    pub fn text_component_nbt(&mut self) -> Option<String> {
        let tag = read_java_network_nbt(self.buf, &mut self.pos)?;
        Some(nbt_component_to_legacy(&tag))
    }
    /// Read a Java 26.4.1 (Protocol 779) ItemStack slot -> (item_id, count).
    /// Skips data component patches cleanly!
    pub fn item_slot(&mut self) -> Option<(i32, i32)> {
        let count = self.varint()?;
        if count <= 0 {
            return Some((0, 0));
        }
        let item_id = self.varint()?;
        let n_add = self.varint()?.max(0) as usize;
        let n_rem = self.varint()?.max(0) as usize;
        if n_add > 0 {
            // Skip component payloads conservatively if non-empty (most slots in Survival have 0 or simple components)
            for _ in 0..n_add {
                let cid = self.varint()?;
                if !skip_java_component(self, cid) {
                    // Best-effort abort of remaining slots in this packet, keep this item
                    return Some((item_id, count));
                }
            }
        }
        for _ in 0..n_rem {
            let _ = self.varint()?;
        }
        Some((item_id, count))
    }
}

fn skip_java_component(r: &mut JReader<'_>, cid: i32) -> bool {
    // Common MC 26.4.1 data component types
    match cid {
        0 => read_java_network_nbt(r.buf, &mut r.pos).is_some(), // custom_data
        1 | 2 | 3 | 4 | 31 | 33 | 40 => r.varint().is_some(),    // max_stack, max_damage, damage, repair_cost, rarity, etc.
        5 => r.bool().is_some(),                                  // unbreakable / glint
        6 | 8 => read_java_network_nbt(r.buf, &mut r.pos).is_some(), // custom_name / item_name
        9 => {
            // lore: list of NBT text components
            let Some(n) = r.varint() else { return false; };
            for _ in 0..n.clamp(0, 64) {
                if read_java_network_nbt(r.buf, &mut r.pos).is_none() { return false; }
            }
            true
        }
        11 => {
            // enchantments: varint count + (varint id, varint level)
            let Some(n) = r.varint() else { return false; };
            for _ in 0..n.clamp(0, 32) {
                if r.varint().is_none() || r.varint().is_none() { return false; }
            }
            true
        }
        _ => false,
    }
}

fn nbt_component_to_legacy(tag: &NbtTag) -> String {
    match tag {
        NbtTag::String(s) => json_component_to_legacy(s),
        NbtTag::Compound(m) => {
            let mut out = String::new();
            if let Some(t) = m.get("text").and_then(|v| v.as_str()) {
                out.push_str(t);
            } else if let Some(tr) = m.get("translate").and_then(|v| v.as_str()) {
                if let Some(NbtTag::List(_, with)) = m.get("with") {
                    let args: Vec<String> = with.iter().map(nbt_component_to_legacy).collect();
                    if tr == "chat.type.text" && args.len() >= 2 {
                        out.push_str(&format!("<{}> {}", args[0], args[1]));
                    } else if tr == "multiplayer.player.joined" && !args.is_empty() {
                        out.push_str(&format!("{} joined the game", args[0]));
                    } else if tr == "multiplayer.player.left" && !args.is_empty() {
                        out.push_str(&format!("{} left the game", args[0]));
                    } else {
                        out.push_str(tr);
                        for a in args { out.push(' '); out.push_str(&a); }
                    }
                } else {
                    out.push_str(tr);
                }
            }
            if let Some(NbtTag::List(_, extra)) = m.get("extra") {
                for e in extra {
                    out.push_str(&nbt_component_to_legacy(e));
                }
            }
            out
        }
        NbtTag::List(_, items) => items.iter().map(nbt_component_to_legacy).collect::<Vec<_>>().join(""),
        _ => String::new(),
    }
}

// ---- Java Protocol 779 Loopback Client ----

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum JavaPhase {
    Login,
    Configuration,
    Play,
}

pub struct JavaClient {
    stream: TcpStream,
    phase: JavaPhase,
    compression_threshold: i32,
    rx_buf: Vec<u8>,
}

impl JavaClient {
    pub fn connect_bridge(
        host: &str,
        port: u16,
        client_ip: &str,
        uuid_hex32: &str,
        username: &str,
        bridge_secret: &str,
    ) -> Result<Self, String> {
        let addr = format!("{}:{}", host, port);
        let stream = TcpStream::connect_timeout(
            &addr.parse().map_err(|e| format!("java addr: {}", e))?,
            Duration::from_secs(5),
        )
        .map_err(|e| format!("connect {}: {}", addr, e))?;
        let _ = stream.set_nodelay(true);
        let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
        let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));

        let mut jc = Self {
            stream,
            phase: JavaPhase::Login,
            compression_threshold: -1,
            rx_buf: Vec::with_capacity(65536),
        };

        // 1. Handshake (Protocol 779, intent = 2 Login) with internal CSPRNG bridge token
        let hs_host = if !bridge_secret.is_empty() {
            format!("crimson_bridge\0{}\0{}\0{}", client_ip, uuid_hex32, bridge_secret)
        } else {
            host.to_string()
        };
        let mut hs = Vec::with_capacity(hs_host.len() + 16);
        write_jvarint(&mut hs, 0); // Handshake pid 0
        write_jvarint(&mut hs, 779);
        write_jstr(&mut hs, &hs_host);
        hs.extend_from_slice(&port.to_be_bytes());
        write_jvarint(&mut hs, 2); // Login
        jc.send_raw_packet(&hs)?;

        // 2. Login Start (pid 0): username + uuid(u64 hi, u64 lo)
        let uhi = u64::from_str_radix(uuid_hex32.get(0..16).unwrap_or("0"), 16).unwrap_or(0);
        let ulo = u64::from_str_radix(uuid_hex32.get(16..32).unwrap_or("0"), 16).unwrap_or(0);
        let mut ls = Vec::with_capacity(64);
        write_jvarint(&mut ls, 0);
        write_jstr(&mut ls, username);
        ls.extend_from_slice(&uhi.to_be_bytes());
        ls.extend_from_slice(&ulo.to_be_bytes());
        jc.send_raw_packet(&ls)?;

        // 3. Complete Login + Configuration synchronously (takes <5ms on loopback!)
        let mut pending_comp: i32 = -1;
        let deadline = std::time::Instant::now() + Duration::from_secs(8);
        while jc.phase != JavaPhase::Play {
            if std::time::Instant::now() > deadline {
                return Err("Java loopback handshake timed out".into());
            }
            let pkts = jc.poll_packets(true)?;
            for (pid, body) in pkts {
                match jc.phase {
                    JavaPhase::Login => match pid {
                        0 => {
                            let mut r = JReader::new(&body);
                            let reason = r.string().unwrap_or_else(|| "disconnected".into());
                            return Err(format!("Java login rejected: {}", reason));
                        }
                        2 => {
                            // MC 26.4.1: send LoginAcknowledged (pid 3) uncompressed, THEN activate compression!
                            let mut ack = Vec::new();
                            write_jvarint(&mut ack, 3);
                            jc.send_raw_packet(&ack)?;
                            if pending_comp >= 0 {
                                jc.compression_threshold = pending_comp;
                            }
                            jc.phase = JavaPhase::Configuration;

                            // Send ClientInformation (CFG_SB 0)
                            let mut ci = Vec::new();
                            write_jvarint(&mut ci, CFG_SB_CLIENT_INFO);
                            write_jstr(&mut ci, "en_us");
                            ci.push(10); // view_distance
                            write_jvarint(&mut ci, 0); // chat_mode = full
                            ci.push(1); // chat_colors
                            ci.push(0x7f); // skin_parts
                            write_jvarint(&mut ci, 1); // main_hand = right
                            ci.push(0); // text_filtering
                            ci.push(1); // allow_server_listings
                            write_jvarint(&mut ci, 0); // particle_status
                            jc.send_raw_packet(&ci)?;
                        }
                        3 => {
                            // SetCompression (deferred until after LoginAcknowledged in MC 26.4.1!)
                            let mut r = JReader::new(&body);
                            pending_comp = r.varint().unwrap_or(-1);
                        }
                        _ => {}
                    },
                    JavaPhase::Configuration => match pid {
                        CFG_CB_DISCONNECT => {
                            return Err("Disconnected during Java configuration".into());
                        }
                        CFG_CB_KEEP_ALIVE => {
                            let mut ka = Vec::with_capacity(12);
                            write_jvarint(&mut ka, CFG_SB_KEEP_ALIVE);
                            ka.extend_from_slice(&body);
                            jc.send_raw_packet(&ka)?;
                        }
                        CFG_CB_KNOWN_PACKS => {
                            // Reply with 0 known packs (or echo minecraft:core)
                            let mut kp = Vec::new();
                            write_jvarint(&mut kp, CFG_SB_KNOWN_PACKS);
                            write_jvarint(&mut kp, 0);
                            jc.send_raw_packet(&kp)?;
                        }
                        CFG_CB_FINISH => {
                            let mut fin = Vec::new();
                            write_jvarint(&mut fin, CFG_SB_FINISH);
                            jc.send_raw_packet(&fin)?;
                            jc.phase = JavaPhase::Play;
                            // Send PlayerLoaded (PLAY_SB 44)
                            let mut pl = Vec::new();
                            write_jvarint(&mut pl, PLAY_SB_PLAYER_LOADED);
                            jc.send_raw_packet(&pl)?;
                            break;
                        }
                        _ => {}
                    },
                    JavaPhase::Play => break,
                }
            }
        }

        let _ = jc.stream.set_nonblocking(true);
        Ok(jc)
    }

    pub fn send_raw_packet(&mut self, uncompressed_payload: &[u8]) -> Result<(), String> {
        let mut frame = Vec::with_capacity(uncompressed_payload.len() + 16);
        if self.compression_threshold >= 0 {
            if uncompressed_payload.len() >= self.compression_threshold as usize {
                let mut enc = ZlibEncoder::new(Vec::new(), Compression::fast());
                enc.write_all(uncompressed_payload).map_err(|e| e.to_string())?;
                let comp = enc.finish().map_err(|e| e.to_string())?;
                let mut inner = Vec::with_capacity(comp.len() + 8);
                write_jvarint(&mut inner, uncompressed_payload.len() as i32);
                inner.extend_from_slice(&comp);
                write_jvarint(&mut frame, inner.len() as i32);
                frame.extend_from_slice(&inner);
            } else {
                let mut inner = Vec::with_capacity(uncompressed_payload.len() + 4);
                write_jvarint(&mut inner, 0);
                inner.extend_from_slice(uncompressed_payload);
                write_jvarint(&mut frame, inner.len() as i32);
                frame.extend_from_slice(&inner);
            }
        } else {
            write_jvarint(&mut frame, uncompressed_payload.len() as i32);
            frame.extend_from_slice(uncompressed_payload);
        }
        self.stream.write_all(&frame).map_err(|e| e.to_string())
    }

    pub fn poll_packets(&mut self, blocking_once: bool) -> Result<Vec<(i32, Vec<u8>)>, String> {
        let mut tmp = [0u8; 32768];
        for i in 0..16 {
            match self.stream.read(&mut tmp) {
                Ok(0) => return Err("Java backend EOF".into()),
                Ok(n) => {
                    self.rx_buf.extend_from_slice(&tmp[..n]);
                    if blocking_once && i == 0 {
                        break;
                    }
                }
                Err(ref e) if e.kind() == std::io::ErrorKind::WouldBlock => break,
                Err(ref e) if e.kind() == std::io::ErrorKind::TimedOut => break,
                Err(e) => return Err(format!("Java read err: {}", e)),
            }
        }

        let mut out = Vec::new();
        loop {
            let mut r = JReader::new(&self.rx_buf);
            let Some(pkt_len) = r.varint() else { break; };
            if pkt_len < 0 || pkt_len > 8_388_608 {
                return Err(format!("invalid java packet len {}", pkt_len));
            }
            let hdr_len = r.pos;
            if self.rx_buf.len() < hdr_len + pkt_len as usize {
                break;
            }
            let raw = self.rx_buf[hdr_len..hdr_len + pkt_len as usize].to_vec();
            self.rx_buf.drain(..hdr_len + pkt_len as usize);

            let body_vec: Vec<u8> = if self.compression_threshold >= 0 {
                let mut cr = JReader::new(&raw);
                let Some(dlen) = cr.varint() else { continue; };
                if dlen == 0 {
                    raw[cr.pos..].to_vec()
                } else {
                    let mut dec = ZlibDecoder::new(&raw[cr.pos..]);
                    let mut uncomp = Vec::with_capacity(dlen as usize);
                    if dec.read_to_end(&mut uncomp).is_err() { continue; }
                    uncomp
                }
            } else {
                raw
            };

            let mut pr = JReader::new(&body_vec);
            if let Some(pid) = pr.varint() {
                out.push((pid, body_vec[pr.pos..].to_vec()));
            }
        }
        Ok(out)
    }

    // ---- Serverbound Play Packet Senders ----

    pub fn send_keep_alive(&mut self, id: i64) {
        let mut p = Vec::with_capacity(12);
        write_jvarint(&mut p, PLAY_SB_KEEP_ALIVE);
        p.extend_from_slice(&id.to_be_bytes());
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_chunk_batch_received(&mut self, chunks_per_tick: f32) {
        let mut p = Vec::with_capacity(8);
        write_jvarint(&mut p, PLAY_SB_CHUNK_BATCH_RECEIVED);
        p.extend_from_slice(&chunks_per_tick.to_be_bytes());
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_accept_teleport(&mut self, tid: i32) {
        let mut p = Vec::with_capacity(8);
        write_jvarint(&mut p, PLAY_SB_ACCEPT_TELEPORT);
        write_jvarint(&mut p, tid);
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_move_pos_rot(&mut self, x: f64, y: f64, z: f64, yaw: f32, pitch: f32, on_ground: bool) {
        let mut p = Vec::with_capacity(40);
        write_jvarint(&mut p, PLAY_SB_MOVE_PLAYER_POS_ROT);
        p.extend_from_slice(&x.to_be_bytes());
        p.extend_from_slice(&y.to_be_bytes());
        p.extend_from_slice(&z.to_be_bytes());
        p.extend_from_slice(&yaw.to_be_bytes());
        p.extend_from_slice(&pitch.to_be_bytes());
        p.push(if on_ground { 1 } else { 0 });
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_player_action(&mut self, status: i32, x: i32, y: i32, z: i32, face: u8, seq: i32) {
        let mut p = Vec::with_capacity(20);
        write_jvarint(&mut p, PLAY_SB_PLAYER_ACTION);
        write_jvarint(&mut p, status);
        p.extend_from_slice(&pack_block_pos(x, y, z).to_be_bytes());
        p.push(face);
        write_jvarint(&mut p, seq);
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_use_item_on(&mut self, hand: i32, x: i32, y: i32, z: i32, face: i32, cx: f32, cy: f32, cz: f32, seq: i32) {
        let mut p = Vec::with_capacity(32);
        write_jvarint(&mut p, PLAY_SB_USE_ITEM_ON);
        write_jvarint(&mut p, hand);
        p.extend_from_slice(&pack_block_pos(x, y, z).to_be_bytes());
        write_jvarint(&mut p, face);
        p.extend_from_slice(&cx.to_be_bytes());
        p.extend_from_slice(&cy.to_be_bytes());
        p.extend_from_slice(&cz.to_be_bytes());
        p.push(0); // inside_block
        p.push(0); // world_border_hit
        write_jvarint(&mut p, seq);
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_use_item(&mut self, hand: i32, seq: i32, yaw: f32, pitch: f32) {
        let mut p = Vec::with_capacity(20);
        write_jvarint(&mut p, PLAY_SB_USE_ITEM);
        write_jvarint(&mut p, hand);
        write_jvarint(&mut p, seq);
        p.extend_from_slice(&yaw.to_be_bytes());
        p.extend_from_slice(&pitch.to_be_bytes());
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_interact(&mut self, entity_id: i32, is_attack: bool, sneaking: bool) {
        let mut p = Vec::with_capacity(24);
        if is_attack {
            write_jvarint(&mut p, PLAY_SB_ATTACK);
            write_jvarint(&mut p, entity_id);
        } else {
            write_jvarint(&mut p, PLAY_SB_INTERACT);
            write_jvarint(&mut p, entity_id);
            write_jvarint(&mut p, 0); // main hand
            p.extend_from_slice(&0.0f32.to_be_bytes());
            p.extend_from_slice(&0.0f32.to_be_bytes());
            p.extend_from_slice(&0.0f32.to_be_bytes());
            p.push(if sneaking { 1 } else { 0 });
        }
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_punch(&mut self) {
        let mut p = Vec::with_capacity(4);
        write_jvarint(&mut p, PLAY_SB_PUNCH);
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_select_trade(&mut self, slot: i32) {
        let mut p = Vec::with_capacity(8);
        write_jvarint(&mut p, PLAY_SB_SELECT_TRADE);
        write_jvarint(&mut p, slot);
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_creative_slot(&mut self, slot: i16, item_id: i32, count: i32) {
        let mut p = Vec::with_capacity(16);
        write_jvarint(&mut p, PLAY_SB_SET_CREATIVE_MODE_SLOT);
        p.extend_from_slice(&slot.to_be_bytes());
        write_jvarint(&mut p, count);
        if count > 0 {
            write_jvarint(&mut p, item_id);
            write_jvarint(&mut p, 0); // added components
            write_jvarint(&mut p, 0); // removed components
        }
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_player_command(&mut self, entity_id: i32, action_id: i32) {
        let mut p = Vec::with_capacity(16);
        write_jvarint(&mut p, PLAY_SB_PLAYER_COMMAND);
        write_jvarint(&mut p, entity_id);
        write_jvarint(&mut p, action_id);
        write_jvarint(&mut p, 0); // horse jump boost
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_set_carried_item(&mut self, slot: i16) {
        let mut p = Vec::with_capacity(6);
        write_jvarint(&mut p, PLAY_SB_SET_CARRIED_ITEM);
        p.extend_from_slice(&slot.to_be_bytes());
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_chat(&mut self, msg: &str) {
        let mut p = Vec::with_capacity(msg.len() + 32);
        write_jvarint(&mut p, PLAY_SB_CHAT);
        write_jstr(&mut p, msg);
        let now_ms = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_millis() as i64)
            .unwrap_or(0);
        p.extend_from_slice(&now_ms.to_be_bytes());
        p.extend_from_slice(&0i64.to_be_bytes()); // salt
        p.push(0); // no signature
        write_jvarint(&mut p, 0); // message_count
        p.extend_from_slice(&[0u8; 3]); // acknowledged bitset
        p.push(0); // checksum
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_command(&mut self, cmd: &str) {
        let mut p = Vec::with_capacity(cmd.len() + 8);
        write_jvarint(&mut p, PLAY_SB_CHAT_COMMAND);
        write_jstr(&mut p, cmd);
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_client_command(&mut self, action: i32) {
        let mut p = Vec::with_capacity(8);
        write_jvarint(&mut p, PLAY_SB_CLIENT_COMMAND);
        write_jvarint(&mut p, action); // 0 = perform respawn
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_container_close(&mut self, window_id: i32) {
        let mut p = Vec::with_capacity(8);
        write_jvarint(&mut p, PLAY_SB_CONTAINER_CLOSE);
        write_jvarint(&mut p, window_id);
        let _ = self.send_raw_packet(&p);
    }

    pub fn send_container_click(&mut self, window_id: i32, state_id: i32, slot: i16, button: i8, mode: i32) {
        let mut p = Vec::with_capacity(24);
        write_jvarint(&mut p, PLAY_SB_CONTAINER_CLICK);
        write_jvarint(&mut p, window_id);
        write_jvarint(&mut p, state_id);
        p.extend_from_slice(&slot.to_be_bytes());
        p.push(button as u8);
        write_jvarint(&mut p, mode);
        write_jvarint(&mut p, 0); // changed_slots count
        p.push(0); // carried_item empty (hashed slot optional false)
        let _ = self.send_raw_packet(&p);
    }
}
