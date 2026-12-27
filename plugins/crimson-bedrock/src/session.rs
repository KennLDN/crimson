// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use crate::auth::{authenticate_login, BedrockCipher, BedrockIdentity};
use crate::config::{BedrockConfig, LiveStatus, BEDROCK_VERSION_PRIMARY, SUPPORTED_PROTOCOLS};
use crate::java_client::{
    unpack_block_pos, JReader, JavaClient, PLAY_CB_ACTION_BAR, PLAY_CB_ADD_ENTITY,
    PLAY_CB_ANIMATE, PLAY_CB_BLOCK_ENTITY_DATA, PLAY_CB_BLOCK_EVENT, PLAY_CB_BLOCK_UPDATE,
    PLAY_CB_BOSS_EVENT, PLAY_CB_CHUNK_BATCH_FINISHED, PLAY_CB_COMMANDS, PLAY_CB_CONTAINER_CLOSE,
    PLAY_CB_CONTAINER_SET_CONTENT, PLAY_CB_CONTAINER_SET_DATA, PLAY_CB_CONTAINER_SET_SLOT,
    PLAY_CB_DISCONNECT, PLAY_CB_DISGUISED_CHAT, PLAY_CB_ENTITY_EVENT, PLAY_CB_ENTITY_POS_SYNC,
    PLAY_CB_GAME_EVENT, PLAY_CB_KEEP_ALIVE, PLAY_CB_LEVEL_CHUNK_WITH_LIGHT,
    PLAY_CB_LEVEL_PARTICLES, PLAY_CB_LOGIN, PLAY_CB_MOVE_ENTITY_POS, PLAY_CB_MOVE_ENTITY_POS_ROT,
    PLAY_CB_MOVE_ENTITY_ROT, PLAY_CB_OPEN_SCREEN, PLAY_CB_PLAYER_ABILITIES, PLAY_CB_PLAYER_CHAT,
    PLAY_CB_PLAYER_INFO_REMOVE, PLAY_CB_PLAYER_INFO_UPDATE, PLAY_CB_PLAYER_POSITION,
    PLAY_CB_REMOVE_ENTITIES, PLAY_CB_REMOVE_MOB_EFFECT, PLAY_CB_RESPAWN, PLAY_CB_SECTION_BLOCKS_UPDATE,
    PLAY_CB_SET_DEFAULT_SPAWN, PLAY_CB_SET_DISPLAY_OBJECTIVE, PLAY_CB_SET_ENTITY_DATA,
    PLAY_CB_SET_ENTITY_MOTION, PLAY_CB_SET_EQUIPMENT, PLAY_CB_SET_EXPERIENCE, PLAY_CB_SET_HEALTH,
    PLAY_CB_SET_HELD_SLOT, PLAY_CB_SET_OBJECTIVE, PLAY_CB_SET_PASSENGERS, PLAY_CB_SET_SUBTITLE, PLAY_CB_SET_TIME,
    PLAY_CB_SET_TITLE, PLAY_CB_SOUND, PLAY_CB_SYSTEM_CHAT, PLAY_CB_TAKE_ITEM_ENTITY,
    PLAY_CB_TELEPORT_ENTITY, PLAY_CB_UPDATE_MOB_EFFECT,
};
use crate::mappings::BedrockMappings;
use crate::nbt::{read_java_network_nbt, NbtTag};
use crate::proto::{
    decode_command_request, decode_interact, decode_inventory_transaction,
    decode_item_stack_requests, decode_login, decode_player_auth_input,
    decode_resource_pack_response, decode_text_message, encode_actor_event, encode_add_actor,
    encode_add_item_actor, encode_add_player, encode_animate,
    encode_available_commands, encode_available_entity_identifiers,
    encode_biome_definition_list_minimal, encode_block_actor_data, encode_block_event,
    encode_boss_event_remove, encode_boss_event_show, encode_change_dimension,
    encode_chunk_biomes, encode_chunk_radius_updated, encode_container_close,
    encode_container_open, encode_container_set_data, encode_crafting_data_empty,
    encode_creative_content, encode_mob_effect, encode_player_list_add, encode_set_entity_link, encode_disconnect, encode_inventory_content,
    encode_inventory_slot, encode_item_registry, encode_item_stack_response_ok,
    encode_level_chunk, encode_level_event, encode_mob_armor_equipment, encode_mob_equipment,
    encode_move_actor_absolute, encode_move_player, encode_network_chunk_publisher_update,
    encode_network_settings, encode_play_sound, encode_play_status, encode_player_list_remove,
    encode_remove_actor, encode_remove_objective, encode_resource_pack_stack,
    encode_resource_packs_info, encode_respawn, encode_server_to_client_handshake,
    encode_set_actor_data_flags, encode_set_actor_motion, encode_set_difficulty,
    encode_set_display_objective, encode_set_health, encode_set_player_game_type,
    encode_set_spawn_position, encode_set_time, encode_set_title, encode_spawn_particle_effect,
    encode_start_game, encode_subchunk_v9, encode_take_item_actor, encode_text_actionbar,
    encode_text_chat, encode_text_system, encode_update_abilities, encode_update_attributes,
    encode_update_block, pack_batch, unpack_batch, AttributeEntry, BatchCompression, BedrockItem,
    BufReader, DecodedInvTx, StartGameParams, PKT_CLIENT_CACHE_STATUS,
    PKT_CLIENT_TO_SERVER_HANDSHAKE, PKT_COMMAND_REQUEST, PKT_CONTAINER_CLOSE, PKT_INTERACT,
    PKT_INVENTORY_TRANSACTION, PKT_ITEM_STACK_REQUEST, PKT_LOGIN, PKT_MOB_EQUIPMENT,
    PKT_NETWORK_STACK_LATENCY, PKT_PACKET_VIOLATION_WARNING, PKT_PLAYER_ACTION,
    PKT_PLAYER_AUTH_INPUT, PKT_REQUEST_CHUNK_RADIUS, PKT_REQUEST_NETWORK_SETTINGS,
    PKT_RESOURCE_PACK_CLIENT_RESPONSE, PKT_RESPAWN, PKT_SET_LOCAL_PLAYER_INITIALIZED, PKT_TEXT,
};
use crate::transport::{PeerId, SessionToTransport, TransportKind, TransportToSession};
use std::collections::{BTreeMap, HashMap};
use std::net::SocketAddr;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{Receiver, Sender};
use std::sync::Arc;
use std::time::Duration;

const BEDROCK_EYE_OFFSET: f32 = 1.62;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum SessionStage {
    AwaitingNetworkSettings,
    AwaitingLogin,
    AwaitingHandshakeAck,
    AwaitingResourcePacks,
    Playing,
    Closed,
}

#[derive(Debug, Clone)]
struct TrackedEntity {
    java_id: i32,
    is_player: bool,
    x: f64,
    y: f64,
    z: f64,
    yaw: f32,
    pitch: f32,
    flags: u64,
}

struct BedrockSession {
    peer: PeerId,
    remote_addr: SocketAddr,
    reply: Sender<SessionToTransport>,
    stage: SessionStage,
    protocol: i32,
    compression: BatchCompression,
    compression_active: bool,
    cipher: Option<BedrockCipher>,
    identity: Option<BedrockIdentity>,
    java: Option<JavaClient>,

    // Player & World state
    java_entity_id: i32,
    bedrock_runtime_id: u64,
    dimension: i32, // 0=overworld, 1=nether, 2=end
    gamemode: i32,
    pos: (f64, f64, f64),
    yaw: f32,
    pitch: f32,
    on_ground: bool,
    sneaking: bool,
    sprinting: bool,
    hotbar_slot: i16,
    tick: u64,
    action_seq: i32,
    spawned: bool,
    open_window_id: i32,
    open_window_type: u8,
    window_state_id: i32,
    next_stack_net_id: i32,

    // Tracked remote players & entities
    player_names: HashMap<String, String>, // uuid_hex -> name
    entities: HashMap<i32, TrackedEntity>,
    bedrock_to_java_eid: HashMap<u64, i32>,
    java_inv: Vec<BedrockItem>,
    out_queue: Vec<Vec<u8>>,
}

impl BedrockSession {
    fn new(peer: PeerId, remote_addr: SocketAddr, reply: Sender<SessionToTransport>) -> Self {
        Self {
            peer,
            remote_addr,
            reply,
            stage: SessionStage::AwaitingNetworkSettings,
            protocol: 2193,
            compression: BatchCompression::None,
            compression_active: false,
            cipher: None,
            identity: None,
            java: None,
            java_entity_id: 1,
            bedrock_runtime_id: 1,
            dimension: 0,
            gamemode: 0,
            pos: (0.0, 64.0, 0.0),
            yaw: 0.0,
            pitch: 0.0,
            on_ground: true,
            sneaking: false,
            sprinting: false,
            hotbar_slot: 0,
            tick: 0,
            action_seq: 1,
            spawned: false,
            open_window_id: 0,
            open_window_type: 0,
            window_state_id: 0,
            next_stack_net_id: 1,
            player_names: HashMap::new(),
            entities: HashMap::new(),
            bedrock_to_java_eid: HashMap::new(),
            java_inv: vec![BedrockItem::empty(); 46],
            out_queue: Vec::new(),
        }
    }

    fn java_to_br_rid(&self, jeid: i32) -> u64 {
        if jeid == self.java_entity_id {
            self.bedrock_runtime_id
        } else {
            (jeid.max(0) as u64).saturating_add(1000)
        }
    }

    fn queue(&mut self, pkt: Vec<u8>) {
        self.out_queue.push(pkt);
    }

    fn flush_bedrock(&mut self, reliable: bool) {
        if self.out_queue.is_empty() {
            return;
        }
        let pkts = std::mem::take(&mut self.out_queue);
        let include_hdr = self.compression_active && self.peer.kind == TransportKind::RakNet;
        let mut payload = pack_batch(&pkts, self.compression, include_hdr);
        if let Some(ref mut c) = self.cipher {
            if let Ok(enc) = c.encrypt_batch(&payload) {
                payload = enc;
            }
        }
        let _ = self.reply.send(SessionToTransport::SendBatch {
            peer: self.peer,
            payload,
            reliable,
        });
    }

    fn disconnect(&mut self, msg: &str) {
        self.queue(encode_disconnect(0, msg));
        self.flush_bedrock(true);
        let _ = self.reply.send(SessionToTransport::Close { peer: self.peer });
        self.stage = SessionStage::Closed;
        self.java = None;
    }

    fn next_seq(&mut self) -> i32 {
        let s = self.action_seq;
        self.action_seq = self.action_seq.wrapping_add(1);
        s
    }

    fn alloc_stack_net_id(&mut self) -> i32 {
        let id = self.next_stack_net_id;
        self.next_stack_net_id = self.next_stack_net_id.wrapping_add(1).max(1);
        id
    }

    fn map_java_item(&mut self, mappings: &BedrockMappings, java_item_id: i32, count: i32) -> BedrockItem {
        if java_item_id <= 0 || count <= 0 {
            return BedrockItem::empty();
        }
        if let Some(m) = mappings.item_entry(java_item_id) {
            BedrockItem {
                runtime_id: m.runtime_id,
                count: count.clamp(1, 64) as u16,
                damage: m.damage,
                block_runtime_id: m.block_runtime_id,
                stack_net_id: self.alloc_stack_net_id(),
                nbt: None,
            }
        } else {
            BedrockItem::empty()
        }
    }

    fn on_bedrock_batch(
        &mut self,
        raw_payload: &[u8],
        transport_has_comp_hdr: bool,
        cfg: &BedrockConfig,
        mappings: &BedrockMappings,
    ) {
        if self.stage == SessionStage::Closed {
            return;
        }
        let decrypted_storage: Vec<u8>;
        let batch_slice: &[u8] = if let Some(ref mut c) = self.cipher {
            match c.decrypt_batch(raw_payload) {
                Ok(dec) => {
                    decrypted_storage = dec;
                    &decrypted_storage
                }
                Err(e) => {
                    eprintln!("[crimson-bedrock] Decrypt err from {}: {}", self.remote_addr, e);
                    self.disconnect("Encryption error");
                    return;
                }
            }
        } else {
            raw_payload
        };

        let expect_hdr = self.compression_active && transport_has_comp_hdr;
        let packets = match unpack_batch(batch_slice, expect_hdr) {
            Ok(p) => p,
            Err(e) => {
                eprintln!("[crimson-bedrock] Batch decode err from {}: {}", self.remote_addr, e);
                return;
            }
        };

        for (pid, body) in packets {
            self.handle_bedrock_packet(pid, &body, cfg, mappings);
            if self.stage == SessionStage::Closed {
                return;
            }
        }
        self.flush_bedrock(true);
    }

    fn handle_bedrock_packet(
        &mut self,
        pid: u32,
        body: &[u8],
        cfg: &BedrockConfig,
        mappings: &BedrockMappings,
    ) {
        match pid {
            PKT_REQUEST_NETWORK_SETTINGS => {
                let mut r = BufReader::new(body);
                let client_proto = r.i32_be().unwrap_or(2193);
                self.protocol = client_proto;
                if !SUPPORTED_PROTOCOLS.contains(&client_proto) {
                    let status = if client_proto < 2168 { 1 } else { 2 }; // outdated client / server
                    self.queue(encode_play_status(status));
                    self.flush_bedrock(true);
                    self.stage = SessionStage::Closed;
                    return;
                }
                // Send NetworkSettings UNCOMPRESSED (compression becomes active AFTER this packet!)
                self.queue(encode_network_settings(256, 0)); // 0 = zlib
                self.flush_bedrock(true);
                self.compression = BatchCompression::Zlib;
                self.compression_active = true;
                self.stage = SessionStage::AwaitingLogin;
            }
            PKT_LOGIN => {
                let login = match decode_login(body) {
                    Ok(l) => l,
                    Err(e) => {
                        self.disconnect(&format!("Invalid login packet: {}", e));
                        return;
                    }
                };
                self.protocol = login.protocol_version;
                let ident = match authenticate_login(
                    &login.auth_json,
                    &login.client_data_jwt,
                    cfg.online_auth,
                    &cfg.username_prefix,
                    cfg.replace_spaces,
                ) {
                    Ok(id) => id,
                    Err(e) => {
                        eprintln!("[crimson-bedrock] Auth failed for {}: {}", self.remote_addr, e);
                        self.disconnect(&format!("Authentication failed: {}", e));
                        return;
                    }
                };

                eprintln!(
                    "[crimson-bedrock] Authenticated '{}' -> '{}' (xuid={}, uuid={}, auth={})",
                    ident.display_name, ident.java_username, ident.xuid, ident.uuid_hex32, ident.authenticated
                );

                // Enable Bedrock ECDH P-384 + AES-256-CTR encryption when client supplies a valid P-384 pubkey
                if !ident.client_pub_der.is_empty() {
                    match BedrockCipher::start_handshake(&ident.client_pub_der) {
                        Ok((jwt, cipher)) => {
                            self.identity = Some(ident);
                            self.queue(encode_server_to_client_handshake(&jwt));
                            self.flush_bedrock(true);
                            self.cipher = Some(cipher);
                            self.stage = SessionStage::AwaitingHandshakeAck;
                            return;
                        }
                        Err(e) => {
                            if cfg.online_auth {
                                self.disconnect(&format!("Key exchange failed: {}", e));
                                return;
                            }
                        }
                    }
                }

                self.identity = Some(ident);
                self.begin_resource_packs();
            }
            PKT_CLIENT_TO_SERVER_HANDSHAKE => {
                if self.stage == SessionStage::AwaitingHandshakeAck {
                    self.begin_resource_packs();
                }
            }
            PKT_RESOURCE_PACK_CLIENT_RESPONSE => {
                let status = decode_resource_pack_response(body).unwrap_or(0);
                match status {
                    3 => {
                        // HAVE_ALL_PACKS -> send ResourcePackStack
                        self.queue(encode_resource_pack_stack(BEDROCK_VERSION_PRIMARY));
                    }
                    4 => {
                        // COMPLETED -> connect to Crimson Java loopback and enter Play!
                        self.enter_play(cfg, mappings);
                    }
                    1 => {
                        self.disconnect("Resource pack refused");
                    }
                    _ => {}
                }
            }
            PKT_CLIENT_CACHE_STATUS => {
                // Client reports blob cache capability; we send full chunks directly
            }
            PKT_REQUEST_CHUNK_RADIUS => {
                let mut r = BufReader::new(body);
                let req = r.vari32().unwrap_or(8).clamp(4, 16);
                self.queue(encode_chunk_radius_updated(req));
            }
            PKT_SET_LOCAL_PLAYER_INITIALIZED => {
                // Client finished loading spawn screen
                if !self.spawned {
                    self.spawned = true;
                }
            }
            PKT_PLAYER_AUTH_INPUT => {
                if self.stage != SessionStage::Playing {
                    return;
                }
                if let Some(inp) = decode_player_auth_input(body) {
                    self.tick = inp.tick;
                    // Bedrock position is at eye height (feet + 1.62)
                    let feet_y = (inp.pos.1 - BEDROCK_EYE_OFFSET) as f64;
                    let nx = inp.pos.0 as f64;
                    let nz = inp.pos.2 as f64;

                    // Handle sneak/sprint state transitions (input_flags bits: 29=start_sprint, 30=stop_sprint, 31=start_sneak, 32=stop_sneak, 33=start_swim, 34=stop_swim, 37=start_gliding)
                    let start_sprint = (inp.input_flags & (1u128 << 29)) != 0;
                    let stop_sprint = (inp.input_flags & (1u128 << 30)) != 0;
                    let start_sneak = (inp.input_flags & (1u128 << 31)) != 0;
                    let stop_sneak = (inp.input_flags & (1u128 << 32)) != 0;
                    let start_glide = (inp.input_flags & (1u128 << 37)) != 0;

                    if let Some(ref mut jc) = self.java {
                        if start_sprint && !self.sprinting {
                            self.sprinting = true;
                            jc.send_player_command(self.java_entity_id, 3);
                        } else if stop_sprint && self.sprinting {
                            self.sprinting = false;
                            jc.send_player_command(self.java_entity_id, 4);
                        }
                        if start_sneak && !self.sneaking {
                            self.sneaking = true;
                            jc.send_player_command(self.java_entity_id, 0);
                        } else if stop_sneak && self.sneaking {
                            self.sneaking = false;
                            jc.send_player_command(self.java_entity_id, 1);
                        }
                        if start_glide {
                            jc.send_player_command(self.java_entity_id, 8);
                        }
                    }

                    let moved = (nx - self.pos.0).abs() > 1e-4
                        || (feet_y - self.pos.1).abs() > 1e-4
                        || (nz - self.pos.2).abs() > 1e-4
                        || (inp.yaw - self.yaw).abs() > 0.05
                        || (inp.pitch - self.pitch).abs() > 0.05;

                    if moved {
                        self.pos = (nx, feet_y, nz);
                        self.yaw = inp.yaw;
                        self.pitch = inp.pitch;
                        if let Some(ref mut jc) = self.java {
                            jc.send_move_pos_rot(nx, feet_y, nz, inp.yaw, inp.pitch, self.on_ground);
                        }
                    }

                    // Translate block breaking actions (0=start, 1=abort, 2=stop, 25=predict_destroy)
                    for ba in &inp.block_actions {
                        let seq = self.next_seq();
                        if let Some(ref mut jc) = self.java {
                            match ba.action {
                                0 => jc.send_player_action(0, ba.x, ba.y, ba.z, ba.face as u8, seq),
                                1 => jc.send_player_action(1, ba.x, ba.y, ba.z, ba.face as u8, seq),
                                2 | 25 => jc.send_player_action(2, ba.x, ba.y, ba.z, ba.face as u8, seq),
                                _ => {}
                            }
                        }
                    }

                    // Translate item use / block placement inside PlayerAuthInput
                    if let Some(ref iu) = inp.item_use {
                        self.handle_item_use(iu.action_type, iu.block_pos, iu.face, iu.hotbar_slot, iu.click_pos);
                    }
                }
            }
            PKT_INVENTORY_TRANSACTION => {
                if self.stage != SessionStage::Playing { return; }
                if let Some(tx) = decode_inventory_transaction(body) {
                    match tx {
                        DecodedInvTx::AttackEntity { target_runtime_id, hotbar_slot } => {
                            self.sync_hotbar(hotbar_slot);
                            if let Some(&jeid) = self.bedrock_to_java_eid.get(&target_runtime_id) {
                                if let Some(ref mut jc) = self.java {
                                    jc.send_interact(jeid, true, self.sneaking);
                                }
                            }
                        }
                        DecodedInvTx::InteractEntity { target_runtime_id, hotbar_slot } => {
                            self.sync_hotbar(hotbar_slot);
                            if let Some(&jeid) = self.bedrock_to_java_eid.get(&target_runtime_id) {
                                if let Some(ref mut jc) = self.java {
                                    jc.send_interact(jeid, false, self.sneaking);
                                }
                            }
                        }
                        DecodedInvTx::UseItem(iu) => {
                            self.handle_item_use(iu.action_type, iu.block_pos, iu.face, iu.hotbar_slot, iu.click_pos);
                        }
                        DecodedInvTx::ReleaseItem { hotbar_slot, .. } => {
                            self.sync_hotbar(hotbar_slot);
                            let seq = self.next_seq();
                            if let Some(ref mut jc) = self.java {
                                jc.send_player_action(5, 0, 0, 0, 0, seq); // RELEASE_USE_ITEM
                            }
                        }
                        DecodedInvTx::Other => {}
                    }
                }
            }
            PKT_INTERACT => {
                if self.stage != SessionStage::Playing { return; }
                if let Some((act, target_rid)) = decode_interact(body) {
                    if act == 6 {
                        // Open player inventory
                        self.queue(encode_container_open(0, 0xff, (self.pos.0 as i32, self.pos.1 as i32, self.pos.2 as i32), self.bedrock_runtime_id as i64));
                    } else if act == 3 || act == 4 {
                        if let Some(&jeid) = self.bedrock_to_java_eid.get(&target_rid) {
                            if let Some(ref mut jc) = self.java {
                                jc.send_interact(jeid, false, self.sneaking);
                            }
                        }
                    }
                }
            }
            PKT_PLAYER_ACTION => {
                if self.stage != SessionStage::Playing { return; }
                let mut r = BufReader::new(body);
                let _rid = r.varu64();
                let act = r.vari32().unwrap_or(-1);
                let bp = r.block_pos().unwrap_or((0, 0, 0));
                let _result_bp = r.block_pos();
                let face = r.vari32().unwrap_or(1) as u8;
                let seq = self.next_seq();
                if let Some(ref mut jc) = self.java {
                    match act {
                        0 => jc.send_player_action(0, bp.0, bp.1, bp.2, face, seq), // start break
                        1 => jc.send_player_action(1, bp.0, bp.1, bp.2, face, seq), // abort
                        2 | 36 => jc.send_player_action(2, bp.0, bp.1, bp.2, face, seq), // stop/creative break
                        7 => {
                            // DimensionChangeAck -> resend spawn status
                            self.queue(encode_play_status(3));
                        }
                        _ => {}
                    }
                }
            }
            PKT_MOB_EQUIPMENT => {
                if self.stage != SessionStage::Playing { return; }
                let mut r = BufReader::new(body);
                let _rid = r.varu64();
                let _ = r.skip_item_descriptor();
                let _inv_slot = r.u8();
                if let Some(hb) = r.u8() {
                    self.sync_hotbar(hb as i32);
                }
            }
            PKT_ITEM_STACK_REQUEST => {
                if self.stage != SessionStage::Playing { return; }
                let reqs = decode_item_stack_requests(body);
                for req in reqs {
                    for act in &req.actions {
                        let win_id = self.open_window_id;
                        let st_id = self.window_state_id;
                        let src_jslot = bedrock_slot_to_java(win_id, act.src_container, act.src_slot);
                        let dst_jslot = bedrock_slot_to_java(win_id, act.dst_container, act.dst_slot);
                        if let Some(ref mut jc) = self.java {
                            match act.action_type {
                                0 | 1 | 2 => {
                                    // Pickup from src, place at dst
                                    if src_jslot >= 0 {
                                        jc.send_container_click(win_id, st_id, src_jslot, 0, 0);
                                    }
                                    if dst_jslot >= 0 {
                                        jc.send_container_click(win_id, st_id, dst_jslot, 0, 0);
                                    }
                                }
                                3 => {
                                    // Drop item
                                    if src_jslot >= 0 {
                                        jc.send_container_click(win_id, st_id, src_jslot, if act.count > 1 { 1 } else { 0 }, 4);
                                    }
                                }
                                _ => {}
                            }
                        }
                    }
                    self.queue(encode_item_stack_response_ok(req.request_id));
                }
            }
            PKT_CONTAINER_CLOSE => {
                if self.stage != SessionStage::Playing { return; }
                let mut r = BufReader::new(body);
                let wid = r.u8().unwrap_or(0) as i32;
                if wid != 0 && wid == self.open_window_id {
                    self.open_window_id = 0;
                    if let Some(ref mut jc) = self.java {
                        jc.send_container_close(wid);
                    }
                }
                self.queue(encode_container_close(wid as u8, self.open_window_type, false));
            }
            PKT_TEXT => {
                if self.stage != SessionStage::Playing { return; }
                if let Some(msg) = decode_text_message(body) {
                    if !msg.is_empty() {
                        if let Some(ref mut jc) = self.java {
                            if let Some(cmd) = msg.strip_prefix('/') {
                                jc.send_command(cmd);
                            } else {
                                jc.send_chat(&msg);
                            }
                        }
                    }
                }
            }
            PKT_COMMAND_REQUEST => {
                if self.stage != SessionStage::Playing { return; }
                if let Some(cmd) = decode_command_request(body) {
                    if !cmd.is_empty() {
                        if let Some(ref mut jc) = self.java {
                            jc.send_command(&cmd);
                        }
                    }
                }
            }
            PKT_RESPAWN => {
                if self.stage != SessionStage::Playing { return; }
                let mut r = BufReader::new(body);
                let _pos = r.vec3f();
                let state = r.u8().unwrap_or(0);
                if state == 2 {
                    // Client ready to respawn -> tell Java server Perform Respawn
                    if let Some(ref mut jc) = self.java {
                        jc.send_client_command(0);
                    }
                }
            }
            PKT_NETWORK_STACK_LATENCY => {
                // Echo back if client requested response
                let mut r = BufReader::new(body);
                if let (Some(ts), Some(needs_resp)) = (r.i64_le(), r.bool()) {
                    if needs_resp {
                        let mut w = crate::proto::BufWriter::with_cap(16);
                        w.packet_header(PKT_NETWORK_STACK_LATENCY);
                        w.i64_le(ts);
                        w.bool(false);
                        self.queue(w.into_vec());
                    }
                }
            }
            PKT_PACKET_VIOLATION_WARNING => {
                let mut r = BufReader::new(body);
                let ty = r.vari32().unwrap_or(0);
                let sev = r.vari32().unwrap_or(0);
                let vpid = r.vari32().unwrap_or(0);
                let ctx = r.string().unwrap_or_default();
                eprintln!(
                    "[crimson-bedrock] Client PacketViolationWarning from {}: type={} sev={} pkt={} ctx='{}'",
                    self.remote_addr, ty, sev, vpid, ctx
                );
            }
            _ => {}
        }
    }

    fn sync_hotbar(&mut self, slot: i32) {
        let s = slot.clamp(0, 8) as i16;
        if s != self.hotbar_slot {
            self.hotbar_slot = s;
            if let Some(ref mut jc) = self.java {
                jc.send_set_carried_item(s);
            }
        }
    }

    fn handle_item_use(&mut self, action_type: u32, bp: (i32, i32, i32), face: i32, hotbar_slot: i32, click: (f32, f32, f32)) {
        self.sync_hotbar(hotbar_slot);
        let seq = self.next_seq();
        if let Some(ref mut jc) = self.java {
            match action_type {
                0 => {
                    // CLICK_BLOCK -> UseItemOn
                    jc.send_use_item_on(0, bp.0, bp.1, bp.2, face.clamp(0, 5), click.0, click.1, click.2, seq);
                }
                1 => {
                    // CLICK_AIR -> UseItem
                    jc.send_use_item(0, seq, self.yaw, self.pitch);
                }
                2 => {
                    // DESTROY -> finish break
                    jc.send_player_action(2, bp.0, bp.1, bp.2, face.clamp(0, 5) as u8, seq);
                }
                _ => {}
            }
        }
    }

    fn begin_resource_packs(&mut self) {
        self.stage = SessionStage::AwaitingResourcePacks;
        self.queue(encode_play_status(0)); // LOGIN_SUCCESS
        self.queue(encode_resource_packs_info());
    }

    fn enter_play(&mut self, cfg: &BedrockConfig, mappings: &BedrockMappings) {
        let Some(ref ident) = self.identity else {
            self.disconnect("Missing identity");
            return;
        };
        let jc = match JavaClient::connect_bridge(
            &cfg.java_host,
            cfg.java_port,
            &self.remote_addr.ip().to_string(),
            &ident.uuid_hex32,
            &ident.java_username,
            &cfg.bridge_secret,
        ) {
            Ok(c) => c,
            Err(e) => {
                eprintln!("[crimson-bedrock] Java bridge connect failed: {}", e);
                self.disconnect(&format!("Backend connection failed: {}", e));
                return;
            }
        };

        self.java = Some(jc);
        self.stage = SessionStage::Playing;

        // Send StartGame + mandatory 26.50 registries + initial spawn handshake
        let sg = encode_start_game(&StartGameParams {
            unique_entity_id: self.bedrock_runtime_id as i64,
            runtime_entity_id: self.bedrock_runtime_id,
            gamemode: self.gamemode,
            pos: (self.pos.0 as f32, self.pos.1 as f32 + BEDROCK_EYE_OFFSET, self.pos.2 as f32),
            rot: (self.pitch, self.yaw),
            seed: 0,
            dimension: self.dimension,
            difficulty: 2,
            spawn: (0, 64, 0),
            hardcore: false,
            level_name: &cfg.motd,
            vanilla_version: BEDROCK_VERSION_PRIMARY,
            current_tick: 0,
            runtime_items: &mappings.runtime_items,
        });
        self.queue(sg);
        self.queue(encode_item_registry(&mappings.runtime_items));
        self.queue(encode_available_entity_identifiers(&mappings.entity_identifiers_nbt));
        self.queue(encode_biome_definition_list_minimal());
        self.queue(encode_creative_content(&mappings.creative_groups, &mappings.creative_items));
        self.queue(encode_crafting_data_empty());
        self.queue(encode_chunk_radius_updated(10));
        self.queue(encode_network_chunk_publisher_update(0, 64, 0, 160));
        self.queue(encode_update_abilities(self.bedrock_runtime_id as i64, self.gamemode == 1, 0.05, 0.1));
        self.queue(encode_update_attributes(
            self.bedrock_runtime_id,
            &[
                AttributeEntry { name: "minecraft:health", min: 0.0, max: 20.0, value: 20.0, default: 20.0 },
                AttributeEntry { name: "minecraft:player.hunger", min: 0.0, max: 20.0, value: 20.0, default: 20.0 },
                AttributeEntry { name: "minecraft:player.saturation", min: 0.0, max: 20.0, value: 5.0, default: 5.0 },
                AttributeEntry { name: "minecraft:movement", min: 0.0, max: 3.4e38, value: 0.1, default: 0.1 },
            ],
            0,
        ));
        self.flush_bedrock(true);
    }

    fn poll_java(&mut self, mappings: &BedrockMappings) -> bool {
        let Some(ref mut jc) = self.java else {
            return self.stage != SessionStage::Closed;
        };
        let pkts = match jc.poll_packets(false) {
            Ok(p) => p,
            Err(e) => {
                eprintln!("[crimson-bedrock] Java stream closed for {}: {}", self.remote_addr, e);
                self.disconnect("Server disconnected");
                return false;
            }
        };

        for (pid, body) in pkts {
            self.translate_java_packet(pid, &body, mappings);
            if self.stage == SessionStage::Closed {
                return false;
            }
        }
        self.flush_bedrock(true);
        true
    }

    fn translate_java_packet(&mut self, pid: i32, body: &[u8], mappings: &BedrockMappings) {
        match pid {
            PLAY_CB_KEEP_ALIVE => {
                let mut r = JReader::new(body);
                if let Some(id) = r.i64() {
                    if let Some(ref mut jc) = self.java {
                        jc.send_keep_alive(id);
                    }
                }
            }
            PLAY_CB_CHUNK_BATCH_FINISHED => {
                if let Some(ref mut jc) = self.java {
                    jc.send_chunk_batch_received(16.0);
                }
            }
            PLAY_CB_LOGIN => {
                let mut r = JReader::new(body);
                if let Some(eid) = r.i32() {
                    self.java_entity_id = eid;
                }
                let _hardcore = r.bool();
                // Skip dimension names list
                if let Some(dc) = r.varint() {
                    for _ in 0..dc.clamp(0, 16) { let _ = r.string(); }
                }
                let _max_p = r.varint();
                let vd = r.varint().unwrap_or(10);
                let _sd = r.varint();
                let _rdi = r.bool();
                let _ers = r.bool();
                let _dlc = r.bool();
                let dim_ty = r.varint().unwrap_or(0);
                let dim_name = r.string().unwrap_or_default();
                self.dimension = java_dim_to_bedrock(dim_ty, &dim_name);
                let _seed_hash = r.i64();
                let gm = r.u8().unwrap_or(0) as i32;
                self.gamemode = gm;
                self.queue(encode_set_player_game_type(gm));
                self.queue(encode_update_abilities(self.bedrock_runtime_id as i64, gm == 1, 0.05, 0.1));
                self.queue(encode_chunk_radius_updated(vd));
            }
            PLAY_CB_PLAYER_POSITION => {
                let mut r = JReader::new(body);
                let Some(tid) = r.varint() else { return; };
                let Some(x) = r.f64() else { return; };
                let Some(y) = r.f64() else { return; };
                let Some(z) = r.f64() else { return; };
                let _vx = r.f64();
                let _vy = r.f64();
                let _vz = r.f64();
                let yaw = r.f32().unwrap_or(0.0);
                let pitch = r.f32().unwrap_or(0.0);
                let _rel = r.i32();
                self.pos = (x, y, z);
                self.yaw = yaw;
                self.pitch = pitch;
                if let Some(ref mut jc) = self.java {
                    jc.send_accept_teleport(tid);
                    jc.send_move_pos_rot(x, y, z, yaw, pitch, true);
                }
                self.queue(encode_network_chunk_publisher_update(x as i32, y as i32, z as i32, 160));
                self.queue(encode_move_player(
                    self.bedrock_runtime_id,
                    (x as f32, y as f32 + BEDROCK_EYE_OFFSET, z as f32),
                    pitch,
                    yaw,
                    yaw,
                    2, // TELEPORT
                    true,
                    self.tick,
                ));
                if !self.spawned {
                    self.spawned = true;
                    self.queue(encode_play_status(3)); // PLAYER_SPAWN
                }
            }
            PLAY_CB_LEVEL_CHUNK_WITH_LIGHT => {
                if let Some(pkt) = translate_java_chunk_to_bedrock(body, self.dimension, mappings) {
                    self.queue(pkt);
                }
            }
            PLAY_CB_BLOCK_UPDATE => {
                let mut r = JReader::new(body);
                if let (Some(packed), Some(jstate)) = (r.i64(), r.varint()) {
                    let (x, y, z) = unpack_block_pos(packed);
                    let entry = mappings.block_entry(jstate as u32);
                    self.queue(encode_update_block(x, y, z, entry.network_id as u32, 0));
                    let l1 = if (entry.flags & 1) != 0 { mappings.water_network_id } else { mappings.air_network_id };
                    self.queue(encode_update_block(x, y, z, l1 as u32, 1));
                }
            }
            PLAY_CB_SECTION_BLOCKS_UPDATE => {
                let mut r = JReader::new(body);
                let Some(sec_pos) = r.i64() else { return; };
                let sx = (sec_pos >> 42) as i32;
                let sz = ((sec_pos << 22) >> 42) as i32;
                let sy = ((sec_pos << 44) >> 44) as i32;
                let Some(cnt) = r.varint() else { return; };
                for _ in 0..cnt.clamp(0, 4096) {
                    let Some(val) = r.varlong() else { break; };
                    let jstate = (val >> 12) as u32;
                    let lx = ((val >> 8) & 15) as i32;
                    let lz = ((val >> 4) & 15) as i32;
                    let ly = (val & 15) as i32;
                    let entry = mappings.block_entry(jstate);
                    self.queue(encode_update_block(sx * 16 + lx, sy * 16 + ly, sz * 16 + lz, entry.network_id as u32, 0));
                }
            }
            PLAY_CB_BLOCK_EVENT => {
                let mut r = JReader::new(body);
                if let (Some(packed), Some(a), Some(b)) = (r.i64(), r.u8(), r.u8()) {
                    let (x, y, z) = unpack_block_pos(packed);
                    self.queue(encode_block_event(x, y, z, a as i32, b as i32));
                }
            }
            PLAY_CB_BLOCK_ENTITY_DATA => {
                let mut r = JReader::new(body);
                if let (Some(packed), Some(_bty)) = (r.i64(), r.varint()) {
                    let (x, y, z) = unpack_block_pos(packed);
                    if let Some(tag) = read_java_network_nbt(r.buf, &mut r.pos) {
                        let mut m = match tag {
                            NbtTag::Compound(c) => c,
                            _ => BTreeMap::new(),
                        };
                        m.insert("x".into(), NbtTag::Int(x));
                        m.insert("y".into(), NbtTag::Int(y));
                        m.insert("z".into(), NbtTag::Int(z));
                        self.queue(encode_block_actor_data(x, y, z, &NbtTag::Compound(m)));
                    }
                }
            }
            PLAY_CB_SET_TIME => {
                let mut r = JReader::new(body);
                let _age = r.i64();
                if let Some(tod) = r.i64() {
                    self.queue(encode_set_time((tod.abs() % 24000) as i32));
                }
            }
            PLAY_CB_SET_DEFAULT_SPAWN => {
                let mut r = JReader::new(body);
                if let Some(packed) = r.i64() {
                    let pos = unpack_block_pos(packed);
                    self.queue(encode_set_spawn_position(self.dimension, pos));
                }
            }
            PLAY_CB_GAME_EVENT => {
                let mut r = JReader::new(body);
                if let (Some(ev), Some(val)) = (r.u8(), r.f32()) {
                    match ev {
                        1 => self.queue(encode_level_event(3003, (0.0, 0.0, 0.0), 0)), // stop rain
                        2 => self.queue(encode_level_event(3001, (0.0, 0.0, 0.0), 65535)), // start rain
                        3 => {
                            // Change gamemode
                            let gm = val as i32;
                            self.gamemode = gm;
                            self.queue(encode_set_player_game_type(gm));
                            self.queue(encode_update_abilities(self.bedrock_runtime_id as i64, gm == 1, 0.05, 0.1));
                        }
                        7 => self.queue(encode_level_event(3001, (0.0, 0.0, 0.0), (val * 65535.0) as i32)),
                        8 => self.queue(encode_level_event(3002, (0.0, 0.0, 0.0), (val * 65535.0) as i32)),
                        _ => {}
                    }
                }
            }
            PLAY_CB_SET_HEALTH => {
                let mut r = JReader::new(body);
                if let (Some(hp), Some(food), Some(sat)) = (r.f32(), r.varint(), r.f32()) {
                    self.queue(encode_set_health(hp.ceil() as i32));
                    self.queue(encode_update_attributes(
                        self.bedrock_runtime_id,
                        &[
                            AttributeEntry { name: "minecraft:health", min: 0.0, max: 20.0, value: hp.clamp(0.0, 20.0), default: 20.0 },
                            AttributeEntry { name: "minecraft:player.hunger", min: 0.0, max: 20.0, value: food.clamp(0, 20) as f32, default: 20.0 },
                            AttributeEntry { name: "minecraft:player.saturation", min: 0.0, max: 20.0, value: sat.clamp(0.0, 20.0), default: 5.0 },
                        ],
                        self.tick,
                    ));
                    if hp <= 0.0 {
                        self.queue(encode_respawn((self.pos.0 as f32, self.pos.1 as f32 + BEDROCK_EYE_OFFSET, self.pos.2 as f32), 1, self.bedrock_runtime_id));
                    }
                }
            }
            PLAY_CB_SET_EXPERIENCE => {
                let mut r = JReader::new(body);
                if let (Some(prog), Some(lvl), Some(_tot)) = (r.f32(), r.varint(), r.varint()) {
                    self.queue(encode_update_attributes(
                        self.bedrock_runtime_id,
                        &[
                            AttributeEntry { name: "minecraft:player.experience", min: 0.0, max: 1.0, value: prog.clamp(0.0, 1.0), default: 0.0 },
                            AttributeEntry { name: "minecraft:player.level", min: 0.0, max: 24791.0, value: lvl.max(0) as f32, default: 0.0 },
                        ],
                        self.tick,
                    ));
                }
            }
            PLAY_CB_PLAYER_ABILITIES => {
                let mut r = JReader::new(body);
                if let (Some(flags), Some(fly_s), Some(walk_s)) = (r.u8(), r.f32(), r.f32()) {
                    let creative = (flags & 0x08) != 0 || (flags & 0x04) != 0;
                    self.queue(encode_update_abilities(self.bedrock_runtime_id as i64, creative, fly_s, walk_s));
                }
            }
            PLAY_CB_SET_HELD_SLOT => {
                let mut r = JReader::new(body);
                if let Some(slot) = r.varint() {
                    self.hotbar_slot = slot.clamp(0, 8) as i16;
                    let item = self.java_inv.get(36 + self.hotbar_slot as usize).cloned().unwrap_or_else(BedrockItem::empty);
                    self.queue(encode_mob_equipment(self.bedrock_runtime_id, &item, self.hotbar_slot as u8, self.hotbar_slot as u8, 0));
                }
            }
            PLAY_CB_CONTAINER_SET_CONTENT => {
                let mut r = JReader::new(body);
                let Some(win_id) = r.varint() else { return; };
                let state_id = r.varint().unwrap_or(0);
                self.window_state_id = state_id;
                let Some(cnt) = r.varint() else { return; };
                let mut items = Vec::with_capacity(cnt.clamp(0, 128) as usize);
                for _ in 0..cnt.clamp(0, 128) {
                    let (iid, icnt) = r.item_slot().unwrap_or((0, 0));
                    items.push(self.map_java_item(mappings, iid, icnt));
                }
                if win_id == 0 {
                    // Player inventory: Java 0..45 -> Bedrock main 0..35 (hotbar 36..44 -> 0..8, main 9..35 -> 9..35), armor 5..8 -> container 120, offhand 45 -> container 119
                    self.java_inv = items.clone();
                    let mut bd_main = vec![BedrockItem::empty(); 36];
                    for hb in 0..9 {
                        if let Some(it) = items.get(36 + hb) { bd_main[hb] = it.clone(); }
                    }
                    for inv in 9..36 {
                        if let Some(it) = items.get(inv) { bd_main[inv] = it.clone(); }
                    }
                    self.queue(encode_inventory_content(0, &bd_main));
                    let armor = [
                        items.get(5).cloned().unwrap_or_else(BedrockItem::empty),
                        items.get(6).cloned().unwrap_or_else(BedrockItem::empty),
                        items.get(7).cloned().unwrap_or_else(BedrockItem::empty),
                        items.get(8).cloned().unwrap_or_else(BedrockItem::empty),
                    ];
                    self.queue(encode_inventory_content(120, &armor));
                    if let Some(off) = items.get(45) {
                        self.queue(encode_inventory_content(119, &[off.clone()]));
                    }
                } else {
                    // Open container (chest/furnace/etc.): send top container slots
                    let top_len = items.len().saturating_sub(36);
                    if top_len > 0 {
                        self.queue(encode_inventory_content(win_id as u32, &items[..top_len]));
                    }
                }
            }
            PLAY_CB_CONTAINER_SET_SLOT => {
                let mut r = JReader::new(body);
                let Some(win_id) = r.varint() else { return; };
                let state_id = r.varint().unwrap_or(0);
                self.window_state_id = state_id;
                let Some(slot) = r.i16() else { return; };
                let (iid, icnt) = r.item_slot().unwrap_or((0, 0));
                let item = self.map_java_item(mappings, iid, icnt);
                if win_id == 0 {
                    if (slot as usize) < self.java_inv.len() {
                        self.java_inv[slot as usize] = item.clone();
                    }
                    if (36..=44).contains(&slot) {
                        self.queue(encode_inventory_slot(0, (slot - 36) as u32, &item));
                    } else if (9..=35).contains(&slot) {
                        self.queue(encode_inventory_slot(0, slot as u32, &item));
                    } else if (5..=8).contains(&slot) {
                        self.queue(encode_inventory_slot(120, (slot - 5) as u32, &item));
                    } else if slot == 45 {
                        self.queue(encode_inventory_slot(119, 0, &item));
                    }
                } else if slot >= 0 {
                    self.queue(encode_inventory_slot(win_id as u32, slot as u32, &item));
                }
            }
            PLAY_CB_OPEN_SCREEN => {
                let mut r = JReader::new(body);
                let Some(win_id) = r.varint() else { return; };
                let Some(menu_ty) = r.varint() else { return; };
                let bd_type = java_menu_to_bedrock_container_type(menu_ty);
                self.open_window_id = win_id;
                self.open_window_type = bd_type;
                let bp = (self.pos.0 as i32, self.pos.1 as i32, self.pos.2 as i32);
                self.queue(encode_container_open(win_id as u8, bd_type, bp, -1));
            }
            PLAY_CB_CONTAINER_CLOSE => {
                let mut r = JReader::new(body);
                let win_id = r.varint().unwrap_or(self.open_window_id);
                if win_id == self.open_window_id {
                    self.open_window_id = 0;
                }
                self.queue(encode_container_close(win_id as u8, self.open_window_type, true));
            }
            PLAY_CB_CONTAINER_SET_DATA => {
                let mut r = JReader::new(body);
                if let (Some(wid), Some(prop), Some(val)) = (r.varint(), r.i16(), r.i16()) {
                    self.queue(encode_container_set_data(wid as u8, prop as i32, val as i32));
                }
            }
            PLAY_CB_UPDATE_MOB_EFFECT => {
                let mut r = JReader::new(body);
                if let (Some(jeid), Some(eff_id), Some(amp), Some(dur), Some(flags)) =
                    (r.varint(), r.varint(), r.varint(), r.varint(), r.u8())
                {
                    let rid = self.java_to_br_rid(jeid);
                    let ambient = (flags & 0x01) != 0;
                    let particles = (flags & 0x02) != 0;
                    self.queue(encode_mob_effect(rid, 1, eff_id + 1, amp, particles, dur, self.tick, ambient));
                }
            }
            PLAY_CB_REMOVE_MOB_EFFECT => {
                let mut r = JReader::new(body);
                if let (Some(jeid), Some(eff_id)) = (r.varint(), r.varint()) {
                    let rid = self.java_to_br_rid(jeid);
                    self.queue(encode_mob_effect(rid, 3, eff_id + 1, 0, false, 0, self.tick, false));
                }
            }
            PLAY_CB_SET_PASSENGERS => {
                let mut r = JReader::new(body);
                if let (Some(veh_jeid), Some(cnt)) = (r.varint(), r.varint()) {
                    let veh_uid = self.java_to_br_rid(veh_jeid) as i64;
                    for i in 0..cnt.clamp(0, 16) {
                        if let Some(p_jeid) = r.varint() {
                            let p_uid = self.java_to_br_rid(p_jeid) as i64;
                            let ltype = if i == 0 { 1u8 } else { 2u8 };
                            self.queue(encode_set_entity_link(veh_uid, p_uid, ltype, true));
                        }
                    }
                }
            }
            PLAY_CB_PLAYER_INFO_UPDATE => {
                let mut r = JReader::new(body);
                let Some(actions) = r.u8() else { return; };
                let Some(cnt) = r.varint() else { return; };
                for _ in 0..cnt.clamp(0, 64) {
                    let Some(uuid) = r.uuid_hex() else { break; };
                    if (actions & 0x01) != 0 {
                        if let Some(name) = r.string() {
                            self.player_names.insert(uuid.clone(), name.clone());
                            // Emit Bedrock PlayerList ADD (v2168) with skin so remote players render properly!
                            let uid_hash = i64::from_str_radix(uuid.get(0..15).unwrap_or("1"), 16).unwrap_or(1).abs().max(2);
                            self.queue(encode_player_list_add(&uuid, uid_hash, &name, "", None));
                        }
                        if let Some(pc) = r.varint() {
                            for _ in 0..pc.clamp(0, 16) {
                                let _ = r.string();
                                let _ = r.string();
                                if r.bool().unwrap_or(false) { let _ = r.string(); }
                            }
                        }
                    }
                    if (actions & 0x02) != 0 { if r.bool().unwrap_or(false) { let _ = r.slice(16); let _ = r.i64(); let _ = r.bytes(); let _ = r.bytes(); } }
                    if (actions & 0x04) != 0 { let _ = r.varint(); }
                    if (actions & 0x08) != 0 { let _ = r.bool(); }
                    if (actions & 0x10) != 0 { let _ = r.varint(); }
                    if (actions & 0x20) != 0 { if r.bool().unwrap_or(false) { let _ = r.text_component_nbt(); } }
                    if (actions & 0x40) != 0 { let _ = r.varint(); }
                    if (actions & 0x80) != 0 { let _ = r.bool(); }
                }
            }
            PLAY_CB_PLAYER_INFO_REMOVE => {
                let mut r = JReader::new(body);
                if let Some(cnt) = r.varint() {
                    for _ in 0..cnt.clamp(0, 64) {
                        if let Some(uuid) = r.uuid_hex() {
                            self.player_names.remove(&uuid);
                            self.queue(encode_player_list_remove(&uuid));
                        }
                    }
                }
            }
            PLAY_CB_ADD_ENTITY => {
                let mut r = JReader::new(body);
                let Some(jeid) = r.varint() else { return; };
                let Some(uuid) = r.uuid_hex() else { return; };
                let Some(etype) = r.varint() else { return; };
                let Some(x) = r.f64() else { return; };
                let Some(y) = r.f64() else { return; };
                let Some(z) = r.f64() else { return; };
                let pitch = r.u8().unwrap_or(0) as i8 as f32 * 360.0 / 256.0;
                let yaw = r.u8().unwrap_or(0) as i8 as f32 * 360.0 / 256.0;
                let head_yaw = r.u8().unwrap_or(0) as i8 as f32 * 360.0 / 256.0;
                let _data = r.varint().unwrap_or(0);
                let vx = r.i16().unwrap_or(0) as f32 / 8000.0;
                let vy = r.i16().unwrap_or(0) as f32 / 8000.0;
                let vz = r.i16().unwrap_or(0) as f32 / 8000.0;

                if jeid == self.java_entity_id { return; }
                let bd_rid = (jeid as u64).saturating_add(1000);
                let ent_info = mappings.entity_entry(etype);
                let bd_type = ent_info.map(|e| e.bedrock_id.as_str()).unwrap_or("minecraft:pig");
                let is_player = bd_type == "minecraft:player";
                let is_item = bd_type == "minecraft:item";

                self.entities.insert(jeid, TrackedEntity { java_id: jeid, is_player, x, y, z, yaw, pitch, flags: 0 });
                self.bedrock_to_java_eid.insert(bd_rid, jeid);

                if is_player {
                    let pname = self.player_names.get(&uuid).cloned().unwrap_or_else(|| format!("Player{}", jeid));
                    self.queue(encode_add_player(
                        &uuid,
                        &pname,
                        bd_rid,
                        (x as f32, y as f32 + BEDROCK_EYE_OFFSET, z as f32),
                        (vx, vy, vz),
                        pitch,
                        yaw,
                        head_yaw,
                        &BedrockItem::empty(),
                    ));
                } else if is_item {
                    self.queue(encode_add_item_actor(
                        bd_rid as i64,
                        bd_rid,
                        &BedrockItem { runtime_id: 1, count: 1, damage: 0, block_runtime_id: 0, stack_net_id: 0, nbt: None },
                        (x as f32, y as f32, z as f32),
                        (vx, vy, vz),
                    ));
                } else {
                    self.queue(encode_add_actor(
                        bd_rid as i64,
                        bd_rid,
                        bd_type,
                        (x as f32, y as f32, z as f32),
                        (vx, vy, vz),
                        pitch,
                        yaw,
                        head_yaw,
                        0,
                    ));
                }
            }
            PLAY_CB_REMOVE_ENTITIES => {
                let mut r = JReader::new(body);
                if let Some(cnt) = r.varint() {
                    for _ in 0..cnt.clamp(0, 512) {
                        if let Some(jeid) = r.varint() {
                            if self.entities.remove(&jeid).is_some() {
                                let bd_rid = (jeid as u64).saturating_add(1000);
                                self.bedrock_to_java_eid.remove(&bd_rid);
                                self.queue(encode_remove_actor(bd_rid as i64));
                            }
                        }
                    }
                }
            }
            PLAY_CB_MOVE_ENTITY_POS | PLAY_CB_MOVE_ENTITY_POS_ROT => {
                let mut r = JReader::new(body);
                let Some(jeid) = r.varint() else { return; };
                let Some(dx) = r.i16() else { return; };
                let Some(dy) = r.i16() else { return; };
                let Some(dz) = r.i16() else { return; };
                let mut new_rot = None;
                if pid == PLAY_CB_MOVE_ENTITY_POS_ROT {
                    let yaw = r.u8().unwrap_or(0) as i8 as f32 * 360.0 / 256.0;
                    let pitch = r.u8().unwrap_or(0) as i8 as f32 * 360.0 / 256.0;
                    new_rot = Some((yaw, pitch));
                }
                let on_ground = r.bool().unwrap_or(true);
                let moved = if let Some(ent) = self.entities.get_mut(&jeid) {
                    ent.x += dx as f64 / 4096.0;
                    ent.y += dy as f64 / 4096.0;
                    ent.z += dz as f64 / 4096.0;
                    if let Some((y, p)) = new_rot { ent.yaw = y; ent.pitch = p; }
                    let py = if ent.is_player { ent.y as f32 + BEDROCK_EYE_OFFSET } else { ent.y as f32 };
                    Some((ent.is_player, ent.x as f32, py, ent.z as f32, ent.pitch, ent.yaw))
                } else { None };
                if let Some((is_p, ex, py, ez, ep, ey)) = moved {
                    let bd_rid = (jeid as u64).saturating_add(1000);
                    if is_p {
                        self.queue(encode_move_player(bd_rid, (ex, py, ez), ep, ey, ey, 0, on_ground, self.tick));
                    } else {
                        self.queue(encode_move_actor_absolute(bd_rid, (ex, py, ez), ep, ey, ey, on_ground, false));
                    }
                }
            }
            PLAY_CB_MOVE_ENTITY_ROT => {
                let mut r = JReader::new(body);
                let Some(jeid) = r.varint() else { return; };
                let yaw = r.u8().unwrap_or(0) as i8 as f32 * 360.0 / 256.0;
                let pitch = r.u8().unwrap_or(0) as i8 as f32 * 360.0 / 256.0;
                let on_ground = r.bool().unwrap_or(true);
                let rot_pos = if let Some(ent) = self.entities.get_mut(&jeid) {
                    ent.yaw = yaw;
                    ent.pitch = pitch;
                    let py = if ent.is_player { ent.y as f32 + BEDROCK_EYE_OFFSET } else { ent.y as f32 };
                    Some((ent.x as f32, py, ent.z as f32))
                } else { None };
                if let Some((ex, py, ez)) = rot_pos {
                    let bd_rid = (jeid as u64).saturating_add(1000);
                    self.queue(encode_move_actor_absolute(bd_rid, (ex, py, ez), pitch, yaw, yaw, on_ground, false));
                }
            }
            PLAY_CB_TELEPORT_ENTITY | PLAY_CB_ENTITY_POS_SYNC => {
                let mut r = JReader::new(body);
                let Some(jeid) = r.varint() else { return; };
                let Some(x) = r.f64() else { return; };
                let Some(y) = r.f64() else { return; };
                let Some(z) = r.f64() else { return; };
                let _vx = r.f64(); let _vy = r.f64(); let _vz = r.f64();
                let yaw = r.f32().unwrap_or(0.0);
                let pitch = r.f32().unwrap_or(0.0);
                if let Some(ent) = self.entities.get_mut(&jeid) {
                    ent.x = x; ent.y = y; ent.z = z; ent.yaw = yaw; ent.pitch = pitch;
                    let bd_rid = (jeid as u64).saturating_add(1000);
                    let py = if ent.is_player { y as f32 + BEDROCK_EYE_OFFSET } else { y as f32 };
                    self.queue(encode_move_actor_absolute(bd_rid, (x as f32, py, z as f32), pitch, yaw, yaw, true, true));
                }
            }
            PLAY_CB_SET_ENTITY_MOTION => {
                let mut r = JReader::new(body);
                if let (Some(jeid), Some(vx), Some(vy), Some(vz)) = (r.varint(), r.i16(), r.i16(), r.i16()) {
                    let bd_rid = if jeid == self.java_entity_id { self.bedrock_runtime_id } else { (jeid as u64).saturating_add(1000) };
                    self.queue(encode_set_actor_motion(bd_rid, (vx as f32 / 8000.0, vy as f32 / 8000.0, vz as f32 / 8000.0), self.tick));
                }
            }
            PLAY_CB_SET_ENTITY_DATA => {
                let mut r = JReader::new(body);
                let Some(jeid) = r.varint() else { return; };
                let bd_rid = if jeid == self.java_entity_id { self.bedrock_runtime_id } else { (jeid as u64).saturating_add(1000) };
                let mut flags = self.entities.get(&jeid).map(|e| e.flags).unwrap_or(0);
                let mut custom_name = None;
                while let Some(idx) = r.u8() {
                    if idx == 0xff { break; }
                    let Some(ty) = r.varint() else { break; };
                    match (idx, ty) {
                        (0, 0) => {
                            let jflags = r.u8().unwrap_or(0);
                            flags = 0;
                            if (jflags & 0x01) != 0 { flags |= 1 << 0; } // ON_FIRE
                            if (jflags & 0x02) != 0 { flags |= 1 << 1; } // SNEAKING
                            if (jflags & 0x08) != 0 { flags |= 1 << 3; } // SPRINTING
                            if (jflags & 0x10) != 0 { flags |= 1 << 56; } // SWIMMING
                            if (jflags & 0x20) != 0 { flags |= 1 << 5; } // INVISIBLE
                        }
                        (2, 6) => {
                            // Optional custom name text component
                            if r.bool().unwrap_or(false) {
                                custom_name = r.text_component_nbt();
                            }
                        }
                        _ => break,
                    }
                }
                if let Some(ent) = self.entities.get_mut(&jeid) { ent.flags = flags; }
                self.queue(encode_set_actor_data_flags(bd_rid, flags, custom_name.as_deref(), self.tick));
            }
            PLAY_CB_SET_EQUIPMENT => {
                let mut r = JReader::new(body);
                let Some(jeid) = r.varint() else { return; };
                let bd_rid = (jeid as u64).saturating_add(1000);
                let mut armor = [BedrockItem::empty(), BedrockItem::empty(), BedrockItem::empty(), BedrockItem::empty()];
                let mut has_armor = false;
                loop {
                    let Some(sb) = r.u8() else { break; };
                    let more = (sb & 0x80) != 0;
                    let slot = sb & 0x7f;
                    let (iid, icnt) = r.item_slot().unwrap_or((0, 0));
                    let item = self.map_java_item(mappings, iid, icnt);
                    match slot {
                        0 => self.queue(encode_mob_equipment(bd_rid, &item, 0, 0, 0)),
                        1 => self.queue(encode_mob_equipment(bd_rid, &item, 0, 0, 119)),
                        2 => { armor[3] = item; has_armor = true; } // boots
                        3 => { armor[2] = item; has_armor = true; } // leggings
                        4 => { armor[1] = item; has_armor = true; } // chestplate
                        5 => { armor[0] = item; has_armor = true; } // helmet
                        _ => {}
                    }
                    if !more { break; }
                }
                if has_armor {
                    self.queue(encode_mob_armor_equipment(bd_rid, &armor, &BedrockItem::empty()));
                }
            }
            PLAY_CB_ENTITY_EVENT => {
                let mut r = JReader::new(body);
                if let (Some(jeid), Some(st)) = (r.i32(), r.u8()) {
                    let bd_rid = if jeid == self.java_entity_id { self.bedrock_runtime_id } else { (jeid as u64).saturating_add(1000) };
                    let bd_ev = match st {
                        2 => Some(2),  // HURT
                        3 => Some(3),  // DEATH
                        7 => Some(7),  // TAME_SUCCESS
                        6 => Some(6),  // TAME_FAIL
                        18 => Some(18), // LOVE_HEARTS
                        35 => Some(65), // TOTEM
                        _ => None,
                    };
                    if let Some(ev) = bd_ev {
                        self.queue(encode_actor_event(bd_rid, ev, 0));
                    }
                }
            }
            PLAY_CB_ANIMATE => {
                let mut r = JReader::new(body);
                if let (Some(jeid), Some(act)) = (r.varint(), r.u8()) {
                    let bd_rid = if jeid == self.java_entity_id { self.bedrock_runtime_id } else { (jeid as u64).saturating_add(1000) };
                    let bd_act = match act {
                        0 => 1, // SWING_ARM
                        4 => 4, // CRITICAL_HIT
                        5 => 5, // MAGIC_CRITICAL_HIT
                        _ => 1,
                    };
                    self.queue(encode_animate(bd_act, bd_rid));
                }
            }
            PLAY_CB_TAKE_ITEM_ENTITY => {
                let mut r = JReader::new(body);
                if let (Some(item_e), Some(taker_e)) = (r.varint(), r.varint()) {
                    let ir = (item_e as u64).saturating_add(1000);
                    let tr = if taker_e == self.java_entity_id { self.bedrock_runtime_id } else { (taker_e as u64).saturating_add(1000) };
                    self.queue(encode_take_item_actor(ir, tr));
                }
            }
            PLAY_CB_SYSTEM_CHAT => {
                let mut r = JReader::new(body);
                if let Some(msg) = r.text_component_nbt() {
                    let overlay = r.bool().unwrap_or(false);
                    if overlay {
                        self.queue(encode_text_actionbar(&msg));
                    } else {
                        self.queue(encode_text_system(&msg));
                    }
                }
            }
            PLAY_CB_DISGUISED_CHAT => {
                let mut r = JReader::new(body);
                if let Some(msg) = r.text_component_nbt() {
                    let _ct = r.varint();
                    let sender = r.text_component_nbt().unwrap_or_default();
                    self.queue(encode_text_chat(&sender, &msg, ""));
                }
            }
            PLAY_CB_PLAYER_CHAT => {
                let mut r = JReader::new(body);
                let _global_idx = r.varint();
                let _sender_uuid = r.uuid_hex();
                let _idx = r.varint();
                if r.bool().unwrap_or(false) { let _ = r.slice(256); }
                if let Some(body_msg) = r.string() {
                    self.queue(encode_text_chat("", &body_msg, ""));
                }
            }
            PLAY_CB_COMMANDS => {
                // Extract root literal command names from Java Brigadier graph -> Bedrock AvailableCommands
                let cmds = extract_brigadier_root_literals(body);
                if !cmds.is_empty() {
                    self.queue(encode_available_commands(&cmds));
                }
            }
            PLAY_CB_BOSS_EVENT => {
                let mut r = JReader::new(body);
                if let (Some(uuid), Some(act)) = (r.uuid_hex(), r.varint()) {
                    let uid = u64::from_str_radix(&uuid[..16], 16).unwrap_or(1) as i64;
                    match act {
                        0 => {
                            let title = r.text_component_nbt().unwrap_or_default();
                            let hp = r.f32().unwrap_or(1.0);
                            let col = r.varint().unwrap_or(0) as u8;
                            let div = r.varint().unwrap_or(0) as u8;
                            self.queue(encode_boss_event_show(uid, &title, hp, col, div));
                        }
                        1 => self.queue(encode_boss_event_remove(uid)),
                        _ => {}
                    }
                }
            }
            PLAY_CB_SET_TITLE => {
                let mut r = JReader::new(body);
                if let Some(t) = r.text_component_nbt() {
                    self.queue(encode_set_title(2, &t, 10, 70, 20));
                }
            }
            PLAY_CB_SET_SUBTITLE => {
                let mut r = JReader::new(body);
                if let Some(t) = r.text_component_nbt() {
                    self.queue(encode_set_title(3, &t, 10, 70, 20));
                }
            }
            PLAY_CB_ACTION_BAR => {
                let mut r = JReader::new(body);
                if let Some(t) = r.text_component_nbt() {
                    self.queue(encode_text_actionbar(&t));
                }
            }
            PLAY_CB_SET_DISPLAY_OBJECTIVE => {
                let mut r = JReader::new(body);
                if let (Some(pos), Some(name)) = (r.varint(), r.string()) {
                    let slot = match pos { 0 => "list", 2 => "belowname", _ => "sidebar" };
                    self.queue(encode_set_display_objective(slot, &name, &name));
                }
            }
            PLAY_CB_SET_OBJECTIVE => {
                let mut r = JReader::new(body);
                if let (Some(name), Some(mode)) = (r.string(), r.u8()) {
                    if mode == 1 {
                        self.queue(encode_remove_objective(&name));
                    }
                }
            }
            PLAY_CB_SOUND => {
                let mut r = JReader::new(body);
                let Some(sid) = r.varint() else { return; };
                let sname = if sid == 0 {
                    let n = r.string().unwrap_or_default();
                    if r.bool().unwrap_or(false) { let _ = r.f32(); }
                    n
                } else {
                    String::new()
                };
                let _cat = r.varint();
                if let (Some(x), Some(y), Some(z), Some(vol), Some(pitch)) = (r.i32(), r.i32(), r.i32(), r.f32(), r.f32()) {
                    if !sname.is_empty() {
                        let key = sname.strip_prefix("minecraft:").unwrap_or(&sname);
                        let bd_snd = mappings.sounds.get(key).map(|s| s.as_str()).unwrap_or(key);
                        self.queue(encode_play_sound(bd_snd, (x as f32 / 8.0, y as f32 / 8.0, z as f32 / 8.0), vol, pitch));
                    }
                }
            }
            PLAY_CB_LEVEL_PARTICLES => {
                let mut r = JReader::new(body);
                let _long_dist = r.bool();
                let _always = r.bool();
                if let (Some(x), Some(y), Some(z)) = (r.f64(), r.f64(), r.f64()) {
                    let _ox = r.f32(); let _oy = r.f32(); let _oz = r.f32();
                    let _spd = r.f32(); let _cnt = r.i32();
                    if let Some(pid) = r.varint() {
                        if let Some(bpart) = mappings.particles.get(&(pid as u32)) {
                            self.queue(encode_spawn_particle_effect(self.dimension as u8, (x as f32, y as f32, z as f32), bpart));
                        }
                    }
                }
            }
            PLAY_CB_RESPAWN => {
                let mut r = JReader::new(body);
                let dim_ty = r.varint().unwrap_or(0);
                let dim_name = r.string().unwrap_or_default();
                let new_dim = java_dim_to_bedrock(dim_ty, &dim_name);
                let _seed_hash = r.i64();
                let gm = r.u8().unwrap_or(0) as i32;
                self.gamemode = gm;
                if new_dim != self.dimension {
                    self.dimension = new_dim;
                    self.entities.clear();
                    self.bedrock_to_java_eid.clear();
                    self.queue(encode_change_dimension(new_dim, (self.pos.0 as f32, self.pos.1 as f32 + BEDROCK_EYE_OFFSET, self.pos.2 as f32), true));
                }
                self.queue(encode_set_player_game_type(gm));
                self.queue(encode_set_difficulty(2));
            }
            PLAY_CB_DISCONNECT => {
                let mut r = JReader::new(body);
                let reason = r.text_component_nbt().unwrap_or_else(|| "Disconnected".into());
                self.disconnect(&reason);
            }
            _ => {}
        }
    }
}

fn java_dim_to_bedrock(dim_ty: i32, dim_name: &str) -> i32 {
    if dim_name.contains("nether") || dim_ty == 2 { 1 }
    else if dim_name.contains("the_end") || dim_ty == 3 { 2 }
    else { 0 }
}

fn java_menu_to_bedrock_container_type(menu_ty: i32) -> u8 {
    match menu_ty {
        0..=5 => 0,   // generic 9x1..9x6 -> CONTAINER (chest/barrel)
        6 => 6,       // generic 3x3 -> DISPENSER
        7 => 32,      // crafter
        8 => 5,       // anvil
        9 => 13,      // beacon
        10 => 27,     // blast_furnace
        11 => 4,      // brewing_stand
        12 => 1,      // crafting -> WORKBENCH
        13 => 3,      // enchantment
        14 => 2,      // furnace
        15 => 26,     // grindstone
        16 => 8,      // hopper
        18 => 24,     // loom
        19 => 15,     // merchant (villager)
        20 => 0,      // shulker_box
        21 => 33,     // smithing
        22 => 28,     // smoker
        23 => 25,     // cartography
        24 => 29,     // stonecutter
        _ => 0,
    }
}

fn bedrock_slot_to_java(win_id: i32, container: u8, slot: u8) -> i16 {
    if win_id == 0 {
        match container {
            27 | 28 => {
                // HOTBAR (27) / INVENTORY (28) / COMBINED_HOTBAR_AND_INVENTORY (12)
                if slot < 9 { 36 + slot as i16 } else if slot < 36 { slot as i16 } else { -1 }
            }
            12 => {
                if slot < 9 { 36 + slot as i16 } else if slot < 36 { slot as i16 } else { -1 }
            }
            6 => {
                // ARMOR (0=head..3=feet -> Java 5..8)
                if slot < 4 { 5 + slot as i16 } else { -1 }
            }
            33 => 45, // OFFHAND
            _ => slot as i16,
        }
    } else {
        slot as i16
    }
}

fn extract_brigadier_root_literals(body: &[u8]) -> Vec<String> {
    let mut r = JReader::new(body);
    let Some(cnt) = r.varint() else { return Vec::new(); };
    let n = cnt.clamp(0, 4096) as usize;
    let mut nodes: Vec<(u8, Vec<i32>, String)> = Vec::with_capacity(n);
    for _ in 0..n {
        let Some(flags) = r.u8() else { break; };
        let Some(cc) = r.varint() else { break; };
        let mut children = Vec::with_capacity(cc.clamp(0, 512) as usize);
        for _ in 0..cc.clamp(0, 512) {
            if let Some(c) = r.varint() { children.push(c); }
        }
        if (flags & 0x08) != 0 { let _ = r.varint(); } // redirect
        let kind = flags & 0x03;
        let name = if kind == 1 || kind == 2 {
            r.string().unwrap_or_default()
        } else {
            String::new()
        };
        if kind == 2 {
            // Argument node: skip parser id + properties conservatively -> stop parsing deeper if complex
            break;
        }
        nodes.push((kind, children, name));
    }
    let mut cmds = Vec::new();
    if let Some((_, children, _)) = nodes.first() {
        for &cid in children {
            if let Some((kind, _, name)) = nodes.get(cid as usize) {
                if *kind == 1 && !name.is_empty() {
                    cmds.push(name.clone());
                }
            }
        }
    }
    // Always guarantee core survival commands exist even if Brigadier graph had argument nodes before root
    if cmds.is_empty() {
        for c in ["help", "list", "me", "msg", "tp", "gamemode", "give", "time", "weather", "seed", "kill", "setblock", "fill", "summon", "op", "deop", "ban", "kick", "say", "stop"] {
            cmds.push(c.to_string());
        }
    }
    cmds
}

/// Translate Java 26.4.1 (Protocol 779) CB 47 `LevelChunkWithLight` directly into Bedrock v2193 `LevelChunk` (SubChunk v9)!
fn translate_java_chunk_to_bedrock(body: &[u8], bedrock_dim: i32, mappings: &BedrockMappings) -> Option<Vec<u8>> {
    let mut r = JReader::new(body);
    let cx = r.i32()?;
    let cz = r.i32()?;

    // 1. Skip heightmaps array: count + (type, num_longs, longs...)
    let hm_cnt = r.varint()?.clamp(0, 16);
    for _ in 0..hm_cnt {
        let _ty = r.varint()?;
        let nlongs = r.varint()?.clamp(0, 128) as usize;
        let _ = r.slice(nlongs * 8)?;
    }

    // 2. Read chunk section buffer
    let sec_len = r.varint()?.clamp(0, 4_194_304) as usize;
    let sec_bytes = r.slice(sec_len)?;

    let (num_sections, min_sub_y): (usize, i8) = match bedrock_dim {
        1 => (8, 0),   // Nether: 0..128
        2 => (16, 0),  // End: 0..256
        _ => (24, -4), // Overworld: -64..320
    };

    let mut sr = JReader::new(sec_bytes);
    let mut bd_payload = Vec::with_capacity(8192);
    let mut section_biomes = Vec::with_capacity(num_sections);
    let mut layer0 = [mappings.air_network_id; 4096];
    let mut layer1 = [mappings.air_network_id; 4096];

    let mut actual_sections = 0u32;
    for s_idx in 0..num_sections {
        if sr.rem() < 4 {
            break;
        }
        let _block_count = sr.i16()?;
        let _fluid_count = sr.i16()?; // MC 26.4.1 (Protocol 779) per-section fluid count

        // Decode Java block PalettedContainer
        let mut has_waterlog = false;
        let bpb = sr.u8()?;
        if bpb == 0 {
            let jstate = sr.varint()? as u32;
            let entry = mappings.block_entry(jstate);
            layer0.fill(entry.network_id);
            if (entry.flags & 1) != 0 {
                layer1.fill(mappings.water_network_id);
                has_waterlog = true;
            }
        } else {
            let palette: Option<Vec<u32>> = if bpb <= 8 {
                let plen = sr.varint()?.clamp(0, 4096) as usize;
                let mut pal = Vec::with_capacity(plen);
                for _ in 0..plen {
                    pal.push(sr.varint()? as u32);
                }
                Some(pal)
            } else {
                None
            };
            let epw = 64usize / (bpb as usize);
            let nlongs = (4096 + epw - 1) / epw;
            let mask = (1u64 << bpb) - 1;
            layer1.fill(mappings.air_network_id);
            let mut bi = 0usize;
            for _ in 0..nlongs {
                let word = sr.i64()? as u64;
                for slot in 0..epw {
                    if bi >= 4096 { break; }
                    let raw_idx = ((word >> (slot * (bpb as usize))) & mask) as usize;
                    let jstate = match &palette {
                        Some(pal) => pal.get(raw_idx).copied().unwrap_or(0),
                        None => raw_idx as u32,
                    };
                    // Java order: y*256 + z*16 + x  ->  Bedrock order: x*256 + z*16 + y!
                    let lx = bi & 15;
                    let lz = (bi >> 4) & 15;
                    let ly = (bi >> 8) & 15;
                    let b_idx = (lx << 8) | (lz << 4) | ly;
                    let entry = mappings.block_entry(jstate);
                    layer0[b_idx] = entry.network_id;
                    if (entry.flags & 1) != 0 {
                        layer1[b_idx] = mappings.water_network_id;
                        has_waterlog = true;
                    }
                    bi += 1;
                }
            }
        }

        // Decode Java biome PalettedContainer (MC 26.4.1 Protocol 779: 16x16x16 = 4096 entries!)
        let bbpb = sr.u8()?;
        let sec_biome = if bbpb == 0 {
            let jb = sr.varint()? as u32;
            mappings.biome_id(jb)
        } else {
            let mut first_jb = 0u32;
            if bbpb <= 7 {
                let plen = sr.varint()?.clamp(0, 256) as usize;
                for pi in 0..plen {
                    let v = sr.varint()? as u32;
                    if pi == 0 { first_jb = v; }
                }
            }
            let epw = 64usize / (bbpb as usize);
            let nlongs = (4096 + epw - 1) / epw;
            let _ = sr.slice(nlongs * 8)?;
            mappings.biome_id(first_jb)
        };
        section_biomes.push(sec_biome);

        let sub_y = min_sub_y.wrapping_add(s_idx as i8);
        encode_subchunk_v9(sub_y, &layer0, if has_waterlog { Some(&layer1) } else { None }, &mut bd_payload);
        actual_sections += 1;
    }

    // Pad biome array to full dimension height
    while section_biomes.len() < num_sections {
        section_biomes.push(1);
    }
    encode_chunk_biomes(&section_biomes, &mut bd_payload);

    // Border blocks count = 0
    bd_payload.push(0);

    // Decode & append Java chunk block entities as Bedrock LE-NBT!
    if let Some(be_cnt) = r.varint() {
        for _ in 0..be_cnt.clamp(0, 256) {
            let Some(xz) = r.u8() else { break; };
            let Some(by) = r.i16() else { break; };
            let Some(_bty) = r.varint() else { break; };
            if let Some(tag) = read_java_network_nbt(r.buf, &mut r.pos) {
                let lx = (xz >> 4) as i32;
                let lz = (xz & 15) as i32;
                let mut m = match tag {
                    NbtTag::Compound(c) => c,
                    _ => BTreeMap::new(),
                };
                m.insert("x".into(), NbtTag::Int(cx * 16 + lx));
                m.insert("y".into(), NbtTag::Int(by as i32));
                m.insert("z".into(), NbtTag::Int(cz * 16 + lz));
                crate::nbt::write_network_nbt(&mut bd_payload, "", &NbtTag::Compound(m));
            }
        }
    }

    Some(encode_level_chunk(cx, cz, bedrock_dim, actual_sections, &bd_payload))
}

// ---- Session Router Loop ----

pub fn spawn_session_router(
    cfg: Arc<BedrockConfig>,
    _status: Arc<LiveStatus>,
    mappings: Arc<BedrockMappings>,
    rx: Receiver<TransportToSession>,
    shutdown: Arc<AtomicBool>,
) -> std::io::Result<std::thread::JoinHandle<()>> {
    std::thread::Builder::new()
        .name("crimson-bd-sessions".into())
        .spawn(move || {
            let mut sessions: HashMap<PeerId, BedrockSession> = HashMap::new();
            while !shutdown.load(Ordering::Relaxed) {
                // Drain transport events
                let timeout = if sessions.is_empty() {
                    Duration::from_millis(25)
                } else {
                    Duration::from_millis(2)
                };
                if let Ok(first) = rx.recv_timeout(timeout) {
                    handle_transport_msg(first, &mut sessions, &cfg, &mappings);
                    while let Ok(msg) = rx.try_recv() {
                        handle_transport_msg(msg, &mut sessions, &cfg, &mappings);
                    }
                }

                // Poll all active Java loopback connections and translate server->Bedrock packets
                let mut dead = Vec::new();
                for (&peer, sess) in sessions.iter_mut() {
                    if sess.stage == SessionStage::Closed || !sess.poll_java(&mappings) {
                        dead.push(peer);
                    }
                }
                for peer in dead {
                    sessions.remove(&peer);
                }
            }
            for (_, mut sess) in sessions {
                sess.disconnect("Server shutting down");
            }
        })
}

fn handle_transport_msg(
    msg: TransportToSession,
    sessions: &mut HashMap<PeerId, BedrockSession>,
    cfg: &BedrockConfig,
    mappings: &BedrockMappings,
) {
    match msg {
        TransportToSession::Connected { peer, remote_addr, reply } => {
            sessions.insert(peer, BedrockSession::new(peer, remote_addr, reply));
        }
        TransportToSession::Batch { peer, payload, has_compression_header } => {
            if let Some(sess) = sessions.get_mut(&peer) {
                sess.on_bedrock_batch(&payload, has_compression_header, cfg, mappings);
            }
        }
        TransportToSession::Disconnected { peer } => {
            sessions.remove(&peer);
        }
    }
}
