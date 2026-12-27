// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

mod auth;
mod config;
mod java_client;
mod mappings;
mod nbt;
mod nethernet;
mod proto;
mod raknet;
mod session;
mod transport;

use config::{BedrockConfig, LiveStatus};
use mappings::BedrockMappings;
use std::ffi::c_void;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{mpsc, Arc, Mutex};
use std::thread::JoinHandle;
use transport::TransportToSession;

const CRIMSON_EVT_SERVER_START: i32 = 1;
const CRIMSON_EVT_SERVER_STOP: i32 = 2;
const CRIMSON_EVT_TICK: i32 = 3;

#[repr(C)]
pub struct CrimsonEvent {
    pub evt_type: i32,
    pub player_fd: i32,
    pub dim: i32,
    pub x: i32,
    pub y: i32,
    pub z: i32,
    pub arg: i32,
    pub player_name: *const u8,
    pub player_name_len: usize,
    pub text: *const u8,
    pub text_len: usize,
}

#[repr(C)]
pub struct CrimsonHostCtx {
    pub priv_ptr: *mut c_void,
    pub log: extern "C" fn(*mut c_void, *const u8, usize),
    pub broadcast: extern "C" fn(*mut c_void, *const u8, usize),
    pub send_message: extern "C" fn(*mut c_void, i32, *const u8, usize),
    pub set_text: extern "C" fn(*mut c_void, *const u8, usize),
    pub cancel: extern "C" fn(*mut c_void),
    pub teleport: extern "C" fn(*mut c_void, i32, f64, f64, f64),
    pub give_item: extern "C" fn(*mut c_void, i32, i32, i32),
    pub set_block: extern "C" fn(*mut c_void, i32, i32, i32, i32, i32),
    pub register_command: extern "C" fn(*mut c_void, *const u8, usize),
}

struct RuntimeState {
    shutdown: Arc<AtomicBool>,
    status: Arc<LiveStatus>,
    handles: Vec<JoinHandle<()>>,
}

static RUNTIME: Mutex<Option<RuntimeState>> = Mutex::new(None);

fn host_log(ctx: &CrimsonHostCtx, msg: &str) {
    (ctx.log)(ctx.priv_ptr, msg.as_ptr(), msg.len());
}

#[no_mangle]
pub extern "C" fn crimson_plugin_id() -> *const u8 {
    b"crimson-bedrock\0".as_ptr()
}

#[no_mangle]
pub extern "C" fn crimson_plugin_version() -> *const u8 {
    b"0.1.0\0".as_ptr()
}

#[no_mangle]
pub extern "C" fn crimson_on_event(ev: *const CrimsonEvent, ctx: *mut CrimsonHostCtx) -> i32 {
    if ev.is_null() || ctx.is_null() {
        return 0;
    }
    let ev = unsafe { &*ev };
    let ctx = unsafe { &*ctx };

    match ev.evt_type {
        CRIMSON_EVT_SERVER_START => {
            let meta = if !ev.text.is_null() && ev.text_len > 0 {
                let sl = unsafe { std::slice::from_raw_parts(ev.text, ev.text_len) };
                String::from_utf8_lossy(sl).to_string()
            } else {
                String::new()
            };
            let cfg = Arc::new(BedrockConfig::load(&meta));
            let mappings = match BedrockMappings::load(&cfg.data_dir) {
                Ok(m) => Arc::new(m),
                Err(e) => {
                    host_log(ctx, &format!("[crimson-bedrock] Failed to load mappings from {}: {}", cfg.data_dir, e));
                    return 0;
                }
            };
            let status = Arc::new(LiveStatus::from_cfg(&cfg));
            let shutdown = Arc::new(AtomicBool::new(false));
            let (tx, rx) = mpsc::channel::<TransportToSession>();

            let mut handles = Vec::new();
            match session::spawn_session_router(cfg.clone(), status.clone(), mappings.clone(), rx, shutdown.clone()) {
                Ok(h) => handles.push(h),
                Err(e) => host_log(ctx, &format!("[crimson-bedrock] Session router spawn failed: {}", e)),
            }
            match raknet::spawn_raknet_server(cfg.clone(), status.clone(), tx.clone(), shutdown.clone()) {
                Ok(h) => handles.push(h),
                Err(e) => host_log(ctx, &format!("[crimson-bedrock] RakNet bind failed: {}", e)),
            }
            match nethernet::spawn_nethernet_server(cfg.clone(), status.clone(), tx, shutdown.clone()) {
                Ok((h1, h2)) => {
                    handles.push(h1);
                    handles.push(h2);
                }
                Err(e) => host_log(ctx, &format!("[crimson-bedrock] NetherNet bind failed: {}", e)),
            }

            host_log(
                ctx,
                &format!(
                    "[crimson-bedrock] Ready (Bedrock 26.52 proto 2193 | {} blocks, {} items, {} biomes, {} entities | RakNet UDP :{} | NetherNet TCP :{} + WebRTC UDP :{})",
                    mappings.blocks.len(),
                    mappings.items.len(),
                    mappings.biomes.len(),
                    mappings.entities.len(),
                    cfg.bedrock_port,
                    cfg.bedrock_port,
                    cfg.webrtc_port
                ),
            );
            if let Ok(mut g) = RUNTIME.lock() {
                *g = Some(RuntimeState { shutdown, status, handles });
            }
        }
        CRIMSON_EVT_TICK => {
            if let Ok(g) = RUNTIME.lock() {
                if let Some(rt) = g.as_ref() {
                    rt.status.online_players.store(ev.x.max(0), Ordering::Relaxed);
                    if ev.y > 0 {
                        rt.status.max_players.store(ev.y, Ordering::Relaxed);
                    }
                }
            }
        }
        CRIMSON_EVT_SERVER_STOP => {
            if let Ok(mut g) = RUNTIME.lock() {
                if let Some(rt) = g.take() {
                    rt.shutdown.store(true, Ordering::Relaxed);
                    for h in rt.handles {
                        let _ = h.join();
                    }
                }
            }
        }
        _ => {}
    }
    0
}
