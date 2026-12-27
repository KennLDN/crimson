// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use std::collections::HashMap;
use std::env;
use std::fs;
use std::sync::atomic::{AtomicI32, Ordering};
use std::sync::RwLock;

pub const BEDROCK_PROTOCOL_PRIMARY: i32 = 2193;
pub const BEDROCK_VERSION_PRIMARY: &str = "26.52";
pub const SUPPORTED_PROTOCOLS: &[i32] = &[2168, 2169, 2193, 2225];

#[derive(Debug, Clone)]
pub struct BedrockConfig {
    pub bind_addr: String,
    pub bedrock_port: u16,
    pub webrtc_port: u16,
    pub advertise_addresses: Vec<String>,
    pub java_host: String,
    pub java_port: u16,
    pub bridge_secret: String,
    pub motd: String,
    pub sub_motd: String,
    pub max_players: i32,
    pub gamemode: String,
    pub online_auth: bool,
    pub username_prefix: String,
    pub replace_spaces: bool,
    pub data_dir: String,
    pub server_guid: u64,
}

pub struct LiveStatus {
    pub online_players: AtomicI32,
    pub max_players: AtomicI32,
    pub motd: RwLock<String>,
    pub sub_motd: RwLock<String>,
    pub gamemode: RwLock<String>,
}

impl LiveStatus {
    pub fn from_cfg(cfg: &BedrockConfig) -> Self {
        Self {
            online_players: AtomicI32::new(0),
            max_players: AtomicI32::new(cfg.max_players),
            motd: RwLock::new(cfg.motd.clone()),
            sub_motd: RwLock::new(cfg.sub_motd.clone()),
            gamemode: RwLock::new(cfg.gamemode.clone()),
        }
    }

    pub fn game_type_id(&self) -> i32 {
        let g = self.gamemode.read().map(|s| s.to_lowercase()).unwrap_or_default();
        match g.as_str() {
            "creative" | "1" => 1,
            "adventure" | "2" => 2,
            "spectator" | "3" => 3,
            _ => 0,
        }
    }

    pub fn gamemode_title(&self) -> String {
        match self.game_type_id() {
            1 => "Creative".to_string(),
            2 => "Adventure".to_string(),
            3 => "Spectator".to_string(),
            _ => "Survival".to_string(),
        }
    }

    pub fn raknet_motd_line(&self, guid: u64, port: u16) -> String {
        let motd = self.motd.read().map(|s| s.clone()).unwrap_or_else(|_| "Crimson".into());
        let sub = self.sub_motd.read().map(|s| s.clone()).unwrap_or_else(|_| "Java + Bedrock".into());
        let online = self.online_players.load(Ordering::Relaxed).max(0);
        let max = self.max_players.load(Ordering::Relaxed).max(1);
        let gm = self.gamemode_title();
        format!(
            "MCPE;{};{};{};{};{};{};{};{};1;{};{};",
            motd.replace(';', ""),
            BEDROCK_PROTOCOL_PRIMARY,
            BEDROCK_VERSION_PRIMARY,
            online,
            max,
            guid,
            sub.replace(';', ""),
            gm,
            port,
            port
        )
    }
}

pub fn parse_start_meta(text: &str) -> HashMap<String, String> {
    let mut map = HashMap::new();
    for line in text.lines() {
        if let Some((k, v)) = line.split_once('=') {
            map.insert(k.trim().to_string(), v.trim().to_string());
        }
    }
    map
}

fn load_kv_file(path: &str) -> HashMap<String, String> {
    let mut map = HashMap::new();
    if let Ok(content) = fs::read_to_string(path) {
        for line in content.lines() {
            let l = line.trim();
            if l.is_empty() || l.starts_with('#') || l.starts_with('[') {
                continue;
            }
            if let Some((k, v)) = l.split_once('=') {
                let v = v.trim().trim_matches('"').trim_matches('\'');
                map.insert(k.trim().to_string(), v.to_string());
            }
        }
    }
    map
}

impl BedrockConfig {
    pub fn load(start_meta: &str) -> Self {
        let meta = parse_start_meta(start_meta);
        let file = load_kv_file("plugins/crimson-bedrock.toml");

        let get_str = |env_k: &str, file_k: &str, meta_k: &str, default: &str| -> String {
            if let Ok(v) = env::var(env_k) {
                if !v.is_empty() {
                    return v;
                }
            }
            if let Some(v) = file.get(file_k) {
                if !v.is_empty() {
                    return v.clone();
                }
            }
            if let Some(v) = meta.get(meta_k) {
                if !v.is_empty() {
                    return v.clone();
                }
            }
            default.to_string()
        };

        let bedrock_port: u16 = get_str("BEDROCK_PORT", "port", "", "19132")
            .parse()
            .unwrap_or(19132);
        let webrtc_port: u16 = get_str("BEDROCK_WEBRTC_PORT", "webrtc_port", "", "19133")
            .parse()
            .unwrap_or(19133);
        let java_port: u16 = get_str("CRIMSON_JAVA_PORT", "java_port", "port", "25565")
            .parse()
            .unwrap_or(25565);
        let max_players: i32 = get_str("BEDROCK_MAX_PLAYERS", "max_players", "max_players", "20")
            .parse()
            .unwrap_or(20);
        let online_auth_str = get_str("BEDROCK_ONLINE_AUTH", "online_auth", "online_mode", "true");
        let online_auth = matches!(online_auth_str.to_lowercase().as_str(), "true" | "1" | "yes");

        let mut advertise = Vec::new();
        let adv_raw = get_str("BEDROCK_ADVERTISE_ADDRESSES", "advertise_addresses", "", "");
        if !adv_raw.is_empty() {
            for part in adv_raw.split(',') {
                let p = part.trim();
                if !p.is_empty() {
                    advertise.push(p.to_string());
                }
            }
        } else if let Ok(host) = env::var("CFG_MINECRAFT_HOST") {
            let h = host.trim();
            if !h.is_empty() {
                advertise.push(format!("{}:{}", h, webrtc_port));
            }
        }

        let motd = get_str("BEDROCK_MOTD", "motd", "motd", "Crimson Minecraft");
        let sub_motd = get_str("BEDROCK_SUB_MOTD", "sub_motd", "", "Java + Bedrock");
        let gamemode = get_str("BEDROCK_GAMEMODE", "gamemode", "gamemode", "survival");
        let username_prefix = get_str("BEDROCK_USERNAME_PREFIX", "username_prefix", "", ".");
        let replace_spaces = get_str("BEDROCK_REPLACE_SPACES", "replace_spaces", "", "true") != "false";
        let data_dir = get_str("BEDROCK_DATA_DIR", "data_dir", "", "data/bedrock");
        let bridge_secret = meta.get("bridge_secret").cloned().unwrap_or_default();

        let guid: u64 = rand::random::<u64>() | 1;

        Self {
            bind_addr: get_str("BEDROCK_BIND", "bind", "", "0.0.0.0"),
            bedrock_port,
            webrtc_port,
            advertise_addresses: advertise,
            java_host: "127.0.0.1".to_string(),
            java_port,
            bridge_secret,
            motd,
            sub_motd,
            max_players,
            gamemode,
            online_auth,
            username_prefix,
            replace_spaces,
            data_dir,
            server_guid: guid,
        }
    }
}
