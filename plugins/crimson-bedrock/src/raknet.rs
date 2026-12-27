// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use crate::config::{BedrockConfig, LiveStatus};
use crate::transport::{PeerId, SessionToTransport, TransportKind, TransportToSession};
use std::collections::{BTreeMap, HashMap, VecDeque};
use std::net::{IpAddr, Ipv4Addr, SocketAddr, UdpSocket};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::Arc;
use std::time::{Duration, Instant};

const RAKNET_MAGIC: [u8; 16] = [
    0x00, 0xff, 0xff, 0x00, 0xfe, 0xfe, 0xfe, 0xfe,
    0xfd, 0xfd, 0xfd, 0xfd, 0x12, 0x34, 0x56, 0x78,
];

const ID_CONNECTED_PING: u8 = 0x00;
const ID_UNCONNECTED_PING: u8 = 0x01;
const ID_UNCONNECTED_PING_OPEN: u8 = 0x02;
const ID_CONNECTED_PONG: u8 = 0x03;
const ID_OPEN_CONN_REQ_1: u8 = 0x05;
const ID_OPEN_CONN_REP_1: u8 = 0x06;
const ID_OPEN_CONN_REQ_2: u8 = 0x07;
const ID_OPEN_CONN_REP_2: u8 = 0x08;
const ID_CONN_REQ: u8 = 0x09;
const ID_CONN_REQ_ACCEPTED: u8 = 0x10;
const ID_NEW_INCOMING_CONN: u8 = 0x13;
const ID_DISCONNECT: u8 = 0x15;
const ID_INCOMPATIBLE_PROTO: u8 = 0x19;
const ID_UNCONNECTED_PONG: u8 = 0x1c;
const ID_NACK: u8 = 0xa0;
const ID_ACK: u8 = 0xc0;
const ID_GAME_PACKET: u8 = 0xfe;

const RAKNET_PROTOCOL: u8 = 11;
const MAX_SPLIT_PARTS: usize = 512;
const MAX_CONCURRENT_SPLITS: usize = 64;
const PEER_TIMEOUT: Duration = Duration::from_secs(15);

fn write_u24_le(out: &mut Vec<u8>, v: u32) {
    out.push((v & 0xff) as u8);
    out.push(((v >> 8) & 0xff) as u8);
    out.push(((v >> 16) & 0xff) as u8);
}

fn read_u24_le(b: &[u8], off: usize) -> Option<u32> {
    if off + 3 > b.len() {
        return None;
    }
    Some((b[off] as u32) | ((b[off + 1] as u32) << 8) | ((b[off + 2] as u32) << 16))
}

fn write_raknet_addr(out: &mut Vec<u8>, addr: SocketAddr) {
    match addr.ip() {
        IpAddr::V4(v4) => {
            out.push(4);
            for oct in v4.octets() {
                out.push(!oct);
            }
            out.extend_from_slice(&addr.port().to_be_bytes());
        }
        IpAddr::V6(v6) => {
            out.push(6);
            out.extend_from_slice(&10u16.to_le_bytes()); // AF_INET6
            out.extend_from_slice(&addr.port().to_be_bytes());
            out.extend_from_slice(&0u32.to_be_bytes());
            out.extend_from_slice(&v6.octets());
            out.extend_from_slice(&0u32.to_be_bytes());
        }
    }
}

fn skip_raknet_addr(b: &[u8], off: usize) -> Option<usize> {
    if off >= b.len() {
        return None;
    }
    match b[off] {
        4 => {
            if off + 7 <= b.len() { Some(off + 7) } else { None }
        }
        6 => {
            if off + 29 <= b.len() { Some(off + 29) } else { None }
        }
        _ => None,
    }
}

struct SplitBucket {
    count: usize,
    parts: Vec<Option<Vec<u8>>>,
    received: usize,
    created: Instant,
}

struct SentDatagram {
    bytes: Vec<u8>,
    sent_at: Instant,
    retries: u32,
}

struct RakPeer {
    peer_id: PeerId,
    addr: SocketAddr,
    mtu: u16,
    connected: bool,
    last_recv: Instant,
    send_seq: u32,
    reliable_idx: u32,
    order_idx: [u32; 32],
    split_id: u16,
    recv_ack_queue: Vec<u32>,
    recv_highest_seq: Option<u32>,
    recv_seen_reliable: HashMap<u32, Instant>,
    recv_order_next: [u32; 32],
    recv_order_buf: [BTreeMap<u32, Vec<u8>>; 32],
    splits: HashMap<u16, SplitBucket>,
    sent_cache: HashMap<u32, SentDatagram>,
    outbound_frames: VecDeque<(Vec<u8>, u8, u8)>, // (body, reliability, channel)
}

impl RakPeer {
    fn new(peer_id: PeerId, addr: SocketAddr, mtu: u16) -> Self {
        Self {
            peer_id,
            addr,
            mtu: mtu.clamp(576, 1492),
            connected: false,
            last_recv: Instant::now(),
            send_seq: 0,
            reliable_idx: 0,
            order_idx: [0; 32],
            split_id: 0,
            recv_ack_queue: Vec::new(),
            recv_highest_seq: None,
            recv_seen_reliable: HashMap::new(),
            recv_order_next: [0; 32],
            recv_order_buf: std::array::from_fn(|_| BTreeMap::new()),
            splits: HashMap::new(),
            sent_cache: HashMap::new(),
            outbound_frames: VecDeque::new(),
        }
    }

    fn queue_frame(&mut self, body: Vec<u8>, reliability: u8, channel: u8) {
        self.outbound_frames.push_back((body, reliability, channel & 31));
    }

    fn flush(&mut self, sock: &UdpSocket) {
        // Send ACKs first
        if !self.recv_ack_queue.is_empty() {
            self.recv_ack_queue.sort_unstable();
            self.recv_ack_queue.dedup();
            let mut pkt = Vec::with_capacity(64);
            pkt.push(ID_ACK);
            let mut ranges: Vec<(u32, u32)> = Vec::new();
            for &s in &self.recv_ack_queue {
                if let Some(last) = ranges.last_mut() {
                    if s == last.1 + 1 {
                        last.1 = s;
                        continue;
                    }
                }
                ranges.push((s, s));
            }
            let count = ranges.len().min(512) as u16;
            pkt.extend_from_slice(&count.to_be_bytes());
            for (lo, hi) in ranges.into_iter().take(count as usize) {
                if lo == hi {
                    pkt.push(1);
                    write_u24_le(&mut pkt, lo);
                } else {
                    pkt.push(0);
                    write_u24_le(&mut pkt, lo);
                    write_u24_le(&mut pkt, hi);
                }
            }
            let _ = sock.send_to(&pkt, self.addr);
            self.recv_ack_queue.clear();
        }

        let max_payload = (self.mtu as usize).saturating_sub(64).max(400);

        while let Some((body, reliability, channel)) = self.outbound_frames.pop_front() {
            let needs_rel = matches!(reliability, 2 | 3 | 4 | 6 | 7);
            let needs_ord = matches!(reliability, 1 | 3 | 4 | 7);

            if body.len() <= max_payload {
                let mut dgram = Vec::with_capacity(body.len() + 32);
                dgram.push(0x84);
                let seq = self.send_seq;
                self.send_seq = (self.send_seq + 1) & 0x00ff_ffff;
                write_u24_le(&mut dgram, seq);

                dgram.push((reliability & 7) << 5);
                dgram.extend_from_slice(&((body.len() * 8) as u16).to_be_bytes());
                if needs_rel {
                    let ri = self.reliable_idx;
                    self.reliable_idx = (self.reliable_idx + 1) & 0x00ff_ffff;
                    write_u24_le(&mut dgram, ri);
                }
                if needs_ord {
                    let oi = self.order_idx[channel as usize];
                    self.order_idx[channel as usize] = (oi + 1) & 0x00ff_ffff;
                    write_u24_le(&mut dgram, oi);
                    dgram.push(channel);
                }
                dgram.extend_from_slice(&body);
                let _ = sock.send_to(&dgram, self.addr);
                if needs_rel {
                    self.sent_cache.insert(seq, SentDatagram { bytes: dgram, sent_at: Instant::now(), retries: 0 });
                }
            } else {
                // Split into MTU-sized chunks with ReliableOrdered
                let chunk_sz = max_payload.saturating_sub(16).max(384);
                let chunks: Vec<&[u8]> = body.chunks(chunk_sz).collect();
                let split_count = chunks.len() as u32;
                let sid = self.split_id;
                self.split_id = self.split_id.wrapping_add(1);
                let oi = self.order_idx[channel as usize];
                self.order_idx[channel as usize] = (oi + 1) & 0x00ff_ffff;

                for (idx, chunk) in chunks.into_iter().enumerate() {
                    let mut dgram = Vec::with_capacity(chunk.len() + 40);
                    dgram.push(0x84);
                    let seq = self.send_seq;
                    self.send_seq = (self.send_seq + 1) & 0x00ff_ffff;
                    write_u24_le(&mut dgram, seq);

                    // reliability = 3 (ReliableOrdered), split bit = 0x10
                    dgram.push((3u8 << 5) | 0x10);
                    dgram.extend_from_slice(&((chunk.len() * 8) as u16).to_be_bytes());
                    let ri = self.reliable_idx;
                    self.reliable_idx = (self.reliable_idx + 1) & 0x00ff_ffff;
                    write_u24_le(&mut dgram, ri);
                    write_u24_le(&mut dgram, oi);
                    dgram.push(channel);
                    dgram.extend_from_slice(&split_count.to_be_bytes());
                    dgram.extend_from_slice(&sid.to_be_bytes());
                    dgram.extend_from_slice(&(idx as u32).to_be_bytes());
                    dgram.extend_from_slice(chunk);

                    let _ = sock.send_to(&dgram, self.addr);
                    self.sent_cache.insert(seq, SentDatagram { bytes: dgram, sent_at: Instant::now(), retries: 0 });
                }
            }
        }
    }

    fn check_retransmits(&mut self, sock: &UdpSocket, now: Instant) {
        let mut drop_seqs = Vec::new();
        for (&seq, entry) in self.sent_cache.iter_mut() {
            let rto = Duration::from_millis(250u64.saturating_mul(1u64 << entry.retries.min(4)));
            if now.duration_since(entry.sent_at) >= rto {
                if entry.retries >= 8 {
                    drop_seqs.push(seq);
                } else {
                    let _ = sock.send_to(&entry.bytes, self.addr);
                    entry.sent_at = now;
                    entry.retries += 1;
                }
            }
        }
        for s in drop_seqs {
            self.sent_cache.remove(&s);
        }
        // Evict stale split buckets (>10s) and old reliable dedup entries (>30s)
        self.splits.retain(|_, b| now.duration_since(b.created) < Duration::from_secs(10));
        if self.recv_seen_reliable.len() > 4096 {
            self.recv_seen_reliable.retain(|_, t| now.duration_since(*t) < Duration::from_secs(30));
        }
    }
}

pub fn spawn_raknet_server(
    cfg: Arc<BedrockConfig>,
    status: Arc<LiveStatus>,
    to_session: Sender<TransportToSession>,
    shutdown: Arc<AtomicBool>,
) -> std::io::Result<std::thread::JoinHandle<()>> {
    let bind = format!("{}:{}", cfg.bind_addr, cfg.bedrock_port);
    let sock = UdpSocket::bind(&bind)?;
    sock.set_read_timeout(Some(Duration::from_millis(5)))?;
    let (from_session_tx, from_session_rx): (Sender<SessionToTransport>, Receiver<SessionToTransport>) = mpsc::channel();

    let handle = std::thread::Builder::new()
        .name("crimson-raknet".into())
        .spawn(move || {
            eprintln!("[crimson-bedrock] RakNet UDP listening on {}", bind);
            let mut peers_by_addr: HashMap<SocketAddr, RakPeer> = HashMap::new();
            let mut addr_by_id: HashMap<u64, SocketAddr> = HashMap::new();
            let mut next_id: u64 = 1;
            let mut buf = [0u8; 4096];
            let mut last_maint = Instant::now();

            while !shutdown.load(Ordering::Relaxed) {
                // Drain outbound messages from session layer
                while let Ok(msg) = from_session_rx.try_recv() {
                    match msg {
                        SessionToTransport::SendBatch { peer, payload, reliable } => {
                            if peer.kind != TransportKind::RakNet { continue; }
                            if let Some(addr) = addr_by_id.get(&peer.id).copied() {
                                if let Some(p) = peers_by_addr.get_mut(&addr) {
                                    let mut body = Vec::with_capacity(1 + payload.len());
                                    body.push(ID_GAME_PACKET);
                                    body.extend_from_slice(&payload);
                                    p.queue_frame(body, if reliable { 3 } else { 0 }, 0);
                                    p.flush(&sock);
                                }
                            }
                        }
                        SessionToTransport::Close { peer } => {
                            if peer.kind != TransportKind::RakNet { continue; }
                            if let Some(addr) = addr_by_id.remove(&peer.id) {
                                if let Some(mut p) = peers_by_addr.remove(&addr) {
                                    p.queue_frame(vec![ID_DISCONNECT], 2, 0);
                                    p.flush(&sock);
                                }
                            }
                        }
                    }
                }

                // Receive incoming UDP packets
                for _ in 0..128 {
                    let (n, src) = match sock.recv_from(&mut buf) {
                        Ok(r) => r,
                        Err(_) => break,
                    };
                    if n == 0 { continue; }
                    let pkt = &buf[..n];
                    let pid = pkt[0];

                    match pid {
                        ID_UNCONNECTED_PING | ID_UNCONNECTED_PING_OPEN => {
                            if n >= 25 && pkt[9..25] == RAKNET_MAGIC {
                                let ping_time = &pkt[1..9];
                                let motd = status.raknet_motd_line(cfg.server_guid, cfg.bedrock_port);
                                let mb = motd.as_bytes();
                                let mut out = Vec::with_capacity(35 + mb.len());
                                out.push(ID_UNCONNECTED_PONG);
                                out.extend_from_slice(ping_time);
                                out.extend_from_slice(&cfg.server_guid.to_be_bytes());
                                out.extend_from_slice(&RAKNET_MAGIC);
                                out.extend_from_slice(&(mb.len() as u16).to_be_bytes());
                                out.extend_from_slice(mb);
                                let _ = sock.send_to(&out, src);
                            }
                        }
                        ID_OPEN_CONN_REQ_1 => {
                            if n >= 18 && pkt[1..17] == RAKNET_MAGIC {
                                let proto = pkt[17];
                                if proto != RAKNET_PROTOCOL {
                                    let mut out = Vec::with_capacity(26);
                                    out.push(ID_INCOMPATIBLE_PROTO);
                                    out.push(RAKNET_PROTOCOL);
                                    out.extend_from_slice(&RAKNET_MAGIC);
                                    out.extend_from_slice(&cfg.server_guid.to_be_bytes());
                                    let _ = sock.send_to(&out, src);
                                } else {
                                    let mtu = ((n + 28) as u16).clamp(576, 1492);
                                    let mut out = Vec::with_capacity(28);
                                    out.push(ID_OPEN_CONN_REP_1);
                                    out.extend_from_slice(&RAKNET_MAGIC);
                                    out.extend_from_slice(&cfg.server_guid.to_be_bytes());
                                    out.push(0); // use_security = false
                                    out.extend_from_slice(&mtu.to_be_bytes());
                                    let _ = sock.send_to(&out, src);
                                }
                            }
                        }
                        ID_OPEN_CONN_REQ_2 => {
                            if n >= 30 && pkt[1..17] == RAKNET_MAGIC {
                                if let Some(after_addr) = skip_raknet_addr(pkt, 17) {
                                    if after_addr + 10 <= n {
                                        let mtu = u16::from_be_bytes([pkt[after_addr], pkt[after_addr + 1]]).clamp(576, 1492);
                                        let mut out = Vec::with_capacity(36);
                                        out.push(ID_OPEN_CONN_REP_2);
                                        out.extend_from_slice(&RAKNET_MAGIC);
                                        out.extend_from_slice(&cfg.server_guid.to_be_bytes());
                                        write_raknet_addr(&mut out, src);
                                        out.extend_from_slice(&mtu.to_be_bytes());
                                        out.push(0); // encryption = false
                                        let _ = sock.send_to(&out, src);

                                        // Register or reset peer
                                        if let Some(old) = peers_by_addr.remove(&src) {
                                            addr_by_id.remove(&old.peer_id.id);
                                            let _ = to_session.send(TransportToSession::Disconnected { peer: old.peer_id });
                                        }
                                        let id = next_id;
                                        next_id += 1;
                                        let peer_id = PeerId { kind: TransportKind::RakNet, id };
                                        peers_by_addr.insert(src, RakPeer::new(peer_id, src, mtu));
                                        addr_by_id.insert(id, src);
                                    }
                                }
                            }
                        }
                        ID_ACK => {
                            if let Some(p) = peers_by_addr.get_mut(&src) {
                                p.last_recv = Instant::now();
                                if n >= 3 {
                                    let count = u16::from_be_bytes([pkt[1], pkt[2]]) as usize;
                                    let mut off = 3;
                                    for _ in 0..count {
                                        if off >= n { break; }
                                        let single = pkt[off] != 0;
                                        off += 1;
                                        if single {
                                            if let Some(seq) = read_u24_le(pkt, off) {
                                                p.sent_cache.remove(&seq);
                                            }
                                            off += 3;
                                        } else {
                                            if let (Some(lo), Some(hi)) = (read_u24_le(pkt, off), read_u24_le(pkt, off + 3)) {
                                                for s in lo..=hi.min(lo.saturating_add(256)) {
                                                    p.sent_cache.remove(&s);
                                                }
                                            }
                                            off += 6;
                                        }
                                    }
                                }
                            }
                        }
                        ID_NACK => {
                            if let Some(p) = peers_by_addr.get_mut(&src) {
                                p.last_recv = Instant::now();
                                if n >= 3 {
                                    let count = u16::from_be_bytes([pkt[1], pkt[2]]) as usize;
                                    let mut off = 3;
                                    for _ in 0..count {
                                        if off >= n { break; }
                                        let single = pkt[off] != 0;
                                        off += 1;
                                        if single {
                                            if let Some(seq) = read_u24_le(pkt, off) {
                                                if let Some(entry) = p.sent_cache.get_mut(&seq) {
                                                    let _ = sock.send_to(&entry.bytes, p.addr);
                                                    entry.sent_at = Instant::now();
                                                }
                                            }
                                            off += 3;
                                        } else {
                                            if let (Some(lo), Some(hi)) = (read_u24_le(pkt, off), read_u24_le(pkt, off + 3)) {
                                                for s in lo..=hi.min(lo.saturating_add(128)) {
                                                    if let Some(entry) = p.sent_cache.get_mut(&s) {
                                                        let _ = sock.send_to(&entry.bytes, p.addr);
                                                        entry.sent_at = Instant::now();
                                                    }
                                                }
                                            }
                                            off += 6;
                                        }
                                    }
                                }
                            }
                        }
                        0x80..=0x8f => {
                            if n < 4 { continue; }
                            let mut disconnected = false;
                            let mut peer_id_opt = None;
                            if let Some(p) = peers_by_addr.get_mut(&src) {
                                p.last_recv = Instant::now();
                                peer_id_opt = Some(p.peer_id);
                                if let Some(seq) = read_u24_le(pkt, 1) {
                                    p.recv_ack_queue.push(seq);
                                    p.recv_highest_seq = Some(p.recv_highest_seq.map_or(seq, |h| h.max(seq)));
                                }

                                let mut off = 4;
                                while off + 3 <= n {
                                    let flags = pkt[off];
                                    let reliability = (flags >> 5) & 7;
                                    let is_split = (flags & 0x10) != 0;
                                    let bit_len = u16::from_be_bytes([pkt[off + 1], pkt[off + 2]]) as usize;
                                    let byte_len = (bit_len + 7) / 8;
                                    off += 3;

                                    let mut rel_idx: Option<u32> = None;
                                    if matches!(reliability, 2 | 3 | 4 | 6 | 7) {
                                        rel_idx = read_u24_le(pkt, off);
                                        off += 3;
                                    }
                                    if matches!(reliability, 1 | 4) {
                                        off += 3; // sequenced frame index
                                    }
                                    let mut ord_info: Option<(u32, usize)> = None;
                                    if matches!(reliability, 1 | 3 | 4 | 7) {
                                        let oi = read_u24_le(pkt, off);
                                        let ch = pkt.get(off + 3).copied();
                                        off += 4;
                                        if let (Some(o), Some(c)) = (oi, ch) {
                                            ord_info = Some((o, (c & 31) as usize));
                                        }
                                    }
                                    let mut split_info: Option<(usize, u16, usize)> = None;
                                    if is_split {
                                        if off + 10 > n { break; }
                                        let sc = u32::from_be_bytes([pkt[off], pkt[off+1], pkt[off+2], pkt[off+3]]) as usize;
                                        let sid = u16::from_be_bytes([pkt[off+4], pkt[off+5]]);
                                        let sidx = u32::from_be_bytes([pkt[off+6], pkt[off+7], pkt[off+8], pkt[off+9]]) as usize;
                                        off += 10;
                                        split_info = Some((sc, sid, sidx));
                                    }
                                    if off + byte_len > n { break; }
                                    let fdata = pkt[off..off + byte_len].to_vec();
                                    off += byte_len;

                                    // Deduplicate reliable frames
                                    if let Some(ri) = rel_idx {
                                        if p.recv_seen_reliable.contains_key(&ri) {
                                            continue;
                                        }
                                        p.recv_seen_reliable.insert(ri, Instant::now());
                                    }

                                    // Reassemble splits if needed
                                    let assembled: Option<Vec<u8>> = if let Some((sc, sid, sidx)) = split_info {
                                        if sc == 0 || sc > MAX_SPLIT_PARTS || sidx >= sc {
                                            None
                                        } else {
                                            if !p.splits.contains_key(&sid) && p.splits.len() >= MAX_CONCURRENT_SPLITS {
                                                None
                                            } else {
                                                let bucket = p.splits.entry(sid).or_insert_with(|| SplitBucket {
                                                    count: sc,
                                                    parts: vec![None; sc],
                                                    received: 0,
                                                    created: Instant::now(),
                                                });
                                                if sidx < bucket.parts.len() && bucket.parts[sidx].is_none() {
                                                    bucket.parts[sidx] = Some(fdata);
                                                    bucket.received += 1;
                                                }
                                                if bucket.received == bucket.count {
                                                    let finished = p.splits.remove(&sid).unwrap();
                                                    let total: usize = finished.parts.iter().filter_map(|x| x.as_ref().map(|v| v.len())).sum();
                                                    let mut full = Vec::with_capacity(total);
                                                    for part in finished.parts.into_iter().flatten() {
                                                        full.extend_from_slice(&part);
                                                    }
                                                    Some(full)
                                                } else {
                                                    None
                                                }
                                            }
                                        }
                                    } else {
                                        Some(fdata)
                                    };

                                    let Some(payload) = assembled else { continue; };

                                    // Collect ready frames (handling ReliableOrdered ordering)
                                    let mut ready: Vec<Vec<u8>> = Vec::new();
                                    if reliability == 3 {
                                        if let Some((oi, ch)) = ord_info {
                                            let expected = p.recv_order_next[ch];
                                            if oi == expected {
                                                ready.push(payload);
                                                p.recv_order_next[ch] = (expected + 1) & 0x00ff_ffff;
                                                while let Some(next_p) = p.recv_order_buf[ch].remove(&p.recv_order_next[ch]) {
                                                    ready.push(next_p);
                                                    p.recv_order_next[ch] = (p.recv_order_next[ch] + 1) & 0x00ff_ffff;
                                                }
                                            } else if oi > expected && p.recv_order_buf[ch].len() < 256 {
                                                p.recv_order_buf[ch].insert(oi, payload);
                                            }
                                        } else {
                                            ready.push(payload);
                                        }
                                    } else {
                                        ready.push(payload);
                                    }

                                    for msg in ready {
                                        if msg.is_empty() { continue; }
                                        match msg[0] {
                                            ID_CONN_REQ => {
                                                if msg.len() >= 17 {
                                                    let req_time = &msg[9..17];
                                                    let mut rep = Vec::with_capacity(180);
                                                    rep.push(ID_CONN_REQ_ACCEPTED);
                                                    write_raknet_addr(&mut rep, p.addr);
                                                    rep.extend_from_slice(&0u16.to_be_bytes());
                                                    let dummy = SocketAddr::new(IpAddr::V4(Ipv4Addr::LOCALHOST), cfg.bedrock_port);
                                                    for _ in 0..20 {
                                                        write_raknet_addr(&mut rep, dummy);
                                                    }
                                                    rep.extend_from_slice(req_time);
                                                    let now_ms = std::time::SystemTime::now()
                                                        .duration_since(std::time::UNIX_EPOCH)
                                                        .map(|d| d.as_millis() as i64)
                                                        .unwrap_or(0);
                                                    rep.extend_from_slice(&now_ms.to_be_bytes());
                                                    p.queue_frame(rep, 3, 0);
                                                }
                                            }
                                            ID_NEW_INCOMING_CONN => {
                                                if !p.connected {
                                                    p.connected = true;
                                                    let _ = to_session.send(TransportToSession::Connected {
                                                        peer: p.peer_id,
                                                        remote_addr: p.addr,
                                                        reply: from_session_tx.clone(),
                                                    });
                                                }
                                            }
                                            ID_CONNECTED_PING => {
                                                if msg.len() >= 9 {
                                                    let mut pong = Vec::with_capacity(17);
                                                    pong.push(ID_CONNECTED_PONG);
                                                    pong.extend_from_slice(&msg[1..9]);
                                                    let now_ms = std::time::SystemTime::now()
                                                        .duration_since(std::time::UNIX_EPOCH)
                                                        .map(|d| d.as_millis() as i64)
                                                        .unwrap_or(0);
                                                    pong.extend_from_slice(&now_ms.to_be_bytes());
                                                    p.queue_frame(pong, 0, 0);
                                                }
                                            }
                                            ID_DISCONNECT => {
                                                disconnected = true;
                                            }
                                            ID_GAME_PACKET => {
                                                if !p.connected {
                                                    p.connected = true;
                                                    let _ = to_session.send(TransportToSession::Connected {
                                                        peer: p.peer_id,
                                                        remote_addr: p.addr,
                                                        reply: from_session_tx.clone(),
                                                    });
                                                }
                                                let _ = to_session.send(TransportToSession::Batch {
                                                    peer: p.peer_id,
                                                    payload: msg[1..].to_vec(),
                                                    has_compression_header: true,
                                                });
                                            }
                                            _ => {}
                                        }
                                    }
                                }
                                p.flush(&sock);
                            }
                            if disconnected {
                                if let Some(pid) = peer_id_opt {
                                    peers_by_addr.remove(&src);
                                    addr_by_id.remove(&pid.id);
                                    let _ = to_session.send(TransportToSession::Disconnected { peer: pid });
                                }
                            }
                        }
                        _ => {}
                    }
                }

                // Periodic maintenance: retransmits & timeouts
                let now = Instant::now();
                if now.duration_since(last_maint) >= Duration::from_millis(50) {
                    last_maint = now;
                    let mut timed_out = Vec::new();
                    for (&addr, p) in peers_by_addr.iter_mut() {
                        if now.duration_since(p.last_recv) > PEER_TIMEOUT {
                            timed_out.push((addr, p.peer_id));
                        } else {
                            p.check_retransmits(&sock, now);
                            p.flush(&sock);
                        }
                    }
                    for (addr, pid) in timed_out {
                        peers_by_addr.remove(&addr);
                        addr_by_id.remove(&pid.id);
                        let _ = to_session.send(TransportToSession::Disconnected { peer: pid });
                    }
                }
            }
        })?;
    Ok(handle)
}
