// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use std::collections::BTreeMap;

#[derive(Debug, Clone, PartialEq)]
pub enum NbtTag {
    Byte(i8),
    Short(i16),
    Int(i32),
    Long(i64),
    Float(f32),
    Double(f64),
    ByteArray(Vec<u8>),
    String(String),
    List(u8, Vec<NbtTag>),
    Compound(BTreeMap<String, NbtTag>),
    IntArray(Vec<i32>),
    LongArray(Vec<i64>),
}

impl NbtTag {
    pub fn tag_id(&self) -> u8 {
        match self {
            NbtTag::Byte(_) => 1,
            NbtTag::Short(_) => 2,
            NbtTag::Int(_) => 3,
            NbtTag::Long(_) => 4,
            NbtTag::Float(_) => 5,
            NbtTag::Double(_) => 6,
            NbtTag::ByteArray(_) => 7,
            NbtTag::String(_) => 8,
            NbtTag::List(_, _) => 9,
            NbtTag::Compound(_) => 10,
            NbtTag::IntArray(_) => 11,
            NbtTag::LongArray(_) => 12,
        }
    }

    pub fn as_compound(&self) -> Option<&BTreeMap<String, NbtTag>> {
        if let NbtTag::Compound(m) = self { Some(m) } else { None }
    }

    pub fn as_str(&self) -> Option<&str> {
        if let NbtTag::String(s) = self { Some(s.as_str()) } else { None }
    }

    pub fn as_i32(&self) -> Option<i32> {
        match self {
            NbtTag::Byte(v) => Some(*v as i32),
            NbtTag::Short(v) => Some(*v as i32),
            NbtTag::Int(v) => Some(*v),
            NbtTag::Long(v) => Some(*v as i32),
            _ => None,
        }
    }
}

fn write_varu32(out: &mut Vec<u8>, mut v: u32) {
    loop {
        if (v & !0x7f) == 0 {
            out.push(v as u8);
            return;
        }
        out.push(((v & 0x7f) | 0x80) as u8);
        v >>= 7;
    }
}

fn write_vari32(out: &mut Vec<u8>, v: i32) {
    let zz = ((v << 1) ^ (v >> 31)) as u32;
    write_varu32(out, zz);
}

fn write_varu64(out: &mut Vec<u8>, mut v: u64) {
    loop {
        if (v & !0x7f) == 0 {
            out.push(v as u8);
            return;
        }
        out.push(((v & 0x7f) | 0x80) as u8);
        v >>= 7;
    }
}

fn write_vari64(out: &mut Vec<u8>, v: i64) {
    let zz = ((v << 1) ^ (v >> 63)) as u64;
    write_varu64(out, zz);
}

/// Write Network Little-Endian NBT (Bedrock wire format: VarUInt string lengths, ZigZag Int/Long).
pub fn write_network_nbt(out: &mut Vec<u8>, root_name: &str, tag: &NbtTag) {
    out.push(tag.tag_id());
    write_net_str(out, root_name);
    write_net_payload(out, tag);
}

fn write_net_str(out: &mut Vec<u8>, s: &str) {
    write_varu32(out, s.len() as u32);
    out.extend_from_slice(s.as_bytes());
}

fn write_net_payload(out: &mut Vec<u8>, tag: &NbtTag) {
    match tag {
        NbtTag::Byte(v) => out.push(*v as u8),
        NbtTag::Short(v) => out.extend_from_slice(&v.to_le_bytes()),
        NbtTag::Int(v) => write_vari32(out, *v),
        NbtTag::Long(v) => write_vari64(out, *v),
        NbtTag::Float(v) => out.extend_from_slice(&v.to_le_bytes()),
        NbtTag::Double(v) => out.extend_from_slice(&v.to_le_bytes()),
        NbtTag::ByteArray(b) => {
            write_vari32(out, b.len() as i32);
            out.extend_from_slice(b);
        }
        NbtTag::String(s) => write_net_str(out, s),
        NbtTag::List(elem_ty, items) => {
            out.push(*elem_ty);
            write_vari32(out, items.len() as i32);
            for it in items {
                write_net_payload(out, it);
            }
        }
        NbtTag::Compound(map) => {
            for (k, v) in map {
                out.push(v.tag_id());
                write_net_str(out, k);
                write_net_payload(out, v);
            }
            out.push(0); // TAG_End
        }
        NbtTag::IntArray(arr) => {
            write_vari32(out, arr.len() as i32);
            for &x in arr {
                write_vari32(out, x);
            }
        }
        NbtTag::LongArray(arr) => {
            write_vari32(out, arr.len() as i32);
            for &x in arr {
                write_vari64(out, x);
            }
        }
    }
}

/// Write standard Little-Endian disk NBT (used in ItemStack extra data in Bedrock).
pub fn write_le_nbt(out: &mut Vec<u8>, root_name: &str, tag: &NbtTag) {
    out.push(tag.tag_id());
    out.extend_from_slice(&(root_name.len() as u16).to_le_bytes());
    out.extend_from_slice(root_name.as_bytes());
    write_le_payload(out, tag);
}

fn write_le_payload(out: &mut Vec<u8>, tag: &NbtTag) {
    match tag {
        NbtTag::Byte(v) => out.push(*v as u8),
        NbtTag::Short(v) => out.extend_from_slice(&v.to_le_bytes()),
        NbtTag::Int(v) => out.extend_from_slice(&v.to_le_bytes()),
        NbtTag::Long(v) => out.extend_from_slice(&v.to_le_bytes()),
        NbtTag::Float(v) => out.extend_from_slice(&v.to_le_bytes()),
        NbtTag::Double(v) => out.extend_from_slice(&v.to_le_bytes()),
        NbtTag::ByteArray(b) => {
            out.extend_from_slice(&(b.len() as i32).to_le_bytes());
            out.extend_from_slice(b);
        }
        NbtTag::String(s) => {
            out.extend_from_slice(&(s.len() as u16).to_le_bytes());
            out.extend_from_slice(s.as_bytes());
        }
        NbtTag::List(elem_ty, items) => {
            out.push(*elem_ty);
            out.extend_from_slice(&(items.len() as i32).to_le_bytes());
            for it in items {
                write_le_payload(out, it);
            }
        }
        NbtTag::Compound(map) => {
            for (k, v) in map {
                out.push(v.tag_id());
                out.extend_from_slice(&(k.len() as u16).to_le_bytes());
                out.extend_from_slice(k.as_bytes());
                write_le_payload(out, v);
            }
            out.push(0);
        }
        NbtTag::IntArray(arr) => {
            out.extend_from_slice(&(arr.len() as i32).to_le_bytes());
            for &x in arr {
                out.extend_from_slice(&x.to_le_bytes());
            }
        }
        NbtTag::LongArray(arr) => {
            out.extend_from_slice(&(arr.len() as i32).to_le_bytes());
            for &x in arr {
                out.extend_from_slice(&x.to_le_bytes());
            }
        }
    }
}

/// Read Java 1.20.2+ Network Anonymous Big-Endian NBT (no root name; starts with tag_id 10 or 0).
pub fn read_java_network_nbt(buf: &[u8], pos: &mut usize) -> Option<NbtTag> {
    if *pos >= buf.len() {
        return None;
    }
    let tid = buf[*pos];
    *pos += 1;
    if tid == 0 {
        return Some(NbtTag::Compound(BTreeMap::new()));
    }
    read_be_payload(buf, pos, tid, 0)
}

fn read_be_str(buf: &[u8], pos: &mut usize) -> Option<String> {
    if *pos + 2 > buf.len() { return None; }
    let len = u16::from_be_bytes([buf[*pos], buf[*pos + 1]]) as usize;
    *pos += 2;
    if *pos + len > buf.len() { return None; }
    let s = String::from_utf8_lossy(&buf[*pos..*pos + len]).to_string();
    *pos += len;
    Some(s)
}

fn read_be_payload(buf: &[u8], pos: &mut usize, tid: u8, depth: usize) -> Option<NbtTag> {
    if depth > 64 { return None; }
    match tid {
        1 => {
            if *pos >= buf.len() { return None; }
            let v = buf[*pos] as i8; *pos += 1;
            Some(NbtTag::Byte(v))
        }
        2 => {
            if *pos + 2 > buf.len() { return None; }
            let v = i16::from_be_bytes([buf[*pos], buf[*pos + 1]]); *pos += 2;
            Some(NbtTag::Short(v))
        }
        3 => {
            if *pos + 4 > buf.len() { return None; }
            let v = i32::from_be_bytes(buf[*pos..*pos + 4].try_into().ok()?); *pos += 4;
            Some(NbtTag::Int(v))
        }
        4 => {
            if *pos + 8 > buf.len() { return None; }
            let v = i64::from_be_bytes(buf[*pos..*pos + 8].try_into().ok()?); *pos += 8;
            Some(NbtTag::Long(v))
        }
        5 => {
            if *pos + 4 > buf.len() { return None; }
            let v = f32::from_be_bytes(buf[*pos..*pos + 4].try_into().ok()?); *pos += 4;
            Some(NbtTag::Float(v))
        }
        6 => {
            if *pos + 8 > buf.len() { return None; }
            let v = f64::from_be_bytes(buf[*pos..*pos + 8].try_into().ok()?); *pos += 8;
            Some(NbtTag::Double(v))
        }
        7 => {
            if *pos + 4 > buf.len() { return None; }
            let n = i32::from_be_bytes(buf[*pos..*pos + 4].try_into().ok()?); *pos += 4;
            if n < 0 || *pos + n as usize > buf.len() { return None; }
            let v = buf[*pos..*pos + n as usize].to_vec(); *pos += n as usize;
            Some(NbtTag::ByteArray(v))
        }
        8 => Some(NbtTag::String(read_be_str(buf, pos)?)),
        9 => {
            if *pos + 5 > buf.len() { return None; }
            let et = buf[*pos]; *pos += 1;
            let n = i32::from_be_bytes(buf[*pos..*pos + 4].try_into().ok()?); *pos += 4;
            if n < 0 || n > 100_000 { return None; }
            let mut items = Vec::with_capacity((n as usize).min(256));
            for _ in 0..n {
                items.push(read_be_payload(buf, pos, et, depth + 1)?);
            }
            Some(NbtTag::List(et, items))
        }
        10 => {
            let mut map = BTreeMap::new();
            loop {
                if *pos >= buf.len() { return None; }
                let ct = buf[*pos]; *pos += 1;
                if ct == 0 { break; }
                let k = read_be_str(buf, pos)?;
                let v = read_be_payload(buf, pos, ct, depth + 1)?;
                map.insert(k, v);
            }
            Some(NbtTag::Compound(map))
        }
        11 => {
            if *pos + 4 > buf.len() { return None; }
            let n = i32::from_be_bytes(buf[*pos..*pos + 4].try_into().ok()?); *pos += 4;
            if n < 0 || *pos + (n as usize) * 4 > buf.len() { return None; }
            let mut v = Vec::with_capacity(n as usize);
            for _ in 0..n {
                v.push(i32::from_be_bytes(buf[*pos..*pos + 4].try_into().ok()?));
                *pos += 4;
            }
            Some(NbtTag::IntArray(v))
        }
        12 => {
            if *pos + 4 > buf.len() { return None; }
            let n = i32::from_be_bytes(buf[*pos..*pos + 4].try_into().ok()?); *pos += 4;
            if n < 0 || *pos + (n as usize) * 8 > buf.len() { return None; }
            let mut v = Vec::with_capacity(n as usize);
            for _ in 0..n {
                v.push(i64::from_be_bytes(buf[*pos..*pos + 8].try_into().ok()?));
                *pos += 8;
            }
            Some(NbtTag::LongArray(v))
        }
        _ => None,
    }
}

/// Convert Java NBT text/sign component or compound to clean plain text with § codes.
pub fn json_component_to_legacy(s: &str) -> String {
    let trimmed = s.trim();
    if !trimmed.starts_with('{') && !trimmed.starts_with('[') && !trimmed.starts_with('"') {
        return s.to_string();
    }
    match serde_json::from_str::<serde_json::Value>(trimmed) {
        Ok(v) => value_to_legacy(&v),
        Err(_) => s.to_string(),
    }
}

fn color_to_code(c: &str) -> &'static str {
    match c {
        "black" => "§0",
        "dark_blue" => "§1",
        "dark_green" => "§2",
        "dark_aqua" => "§3",
        "dark_red" => "§4",
        "dark_purple" => "§5",
        "gold" => "§6",
        "gray" => "§7",
        "dark_gray" => "§8",
        "blue" => "§9",
        "green" => "§a",
        "aqua" => "§b",
        "red" => "§c",
        "light_purple" => "§d",
        "yellow" => "§e",
        "white" => "§f",
        _ => "",
    }
}

pub fn value_to_legacy(v: &serde_json::Value) -> String {
    match v {
        serde_json::Value::String(s) => s.clone(),
        serde_json::Value::Array(arr) => {
            let mut out = String::new();
            for item in arr {
                out.push_str(&value_to_legacy(item));
            }
            out
        }
        serde_json::Value::Object(map) => {
            let mut out = String::new();
            if let Some(c) = map.get("color").and_then(|x| x.as_str()) {
                out.push_str(color_to_code(c));
            }
            if map.get("bold").and_then(|x| x.as_bool()).unwrap_or(false) { out.push_str("§l"); }
            if map.get("italic").and_then(|x| x.as_bool()).unwrap_or(false) { out.push_str("§o"); }
            if map.get("underlined").and_then(|x| x.as_bool()).unwrap_or(false) { out.push_str("§n"); }
            if map.get("strikethrough").and_then(|x| x.as_bool()).unwrap_or(false) { out.push_str("§m"); }
            if map.get("obfuscated").and_then(|x| x.as_bool()).unwrap_or(false) { out.push_str("§k"); }
            if let Some(t) = map.get("text").and_then(|x| x.as_str()) {
                out.push_str(t);
            } else if let Some(tr) = map.get("translate").and_then(|x| x.as_str()) {
                if let Some(with) = map.get("with").and_then(|x| x.as_array()) {
                    let args: Vec<String> = with.iter().map(value_to_legacy).collect();
                    if tr == "chat.type.text" && args.len() >= 2 {
                        out.push_str(&format!("<{}> {}", args[0], args[1]));
                    } else if tr == "multiplayer.player.joined" && !args.is_empty() {
                        out.push_str(&format!("{} joined the game", args[0]));
                    } else if tr == "multiplayer.player.left" && !args.is_empty() {
                        out.push_str(&format!("{} left the game", args[0]));
                    } else {
                        out.push_str(tr);
                        for a in args {
                            out.push(' ');
                            out.push_str(&a);
                        }
                    }
                } else {
                    out.push_str(tr);
                }
            }
            if let Some(extra) = map.get("extra").and_then(|x| x.as_array()) {
                for e in extra {
                    out.push_str(&value_to_legacy(e));
                }
            }
            out
        }
        _ => String::new(),
    }
}
