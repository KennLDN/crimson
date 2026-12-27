// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use crate::config::{BedrockConfig, LiveStatus, BEDROCK_PROTOCOL_PRIMARY, BEDROCK_VERSION_PRIMARY};
use crate::transport::{PeerId, SessionToTransport, TransportKind, TransportToSession};
use rand::Rng;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{Read, Write};
use std::net::{IpAddr, Ipv4Addr, SocketAddr, TcpListener, TcpStream, ToSocketAddrs, UdpSocket};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::Arc;
use std::time::{Duration, Instant};
use str0m::channel::ChannelId;
use str0m::net::{Protocol, Receive};
use str0m::{Candidate, Event, Input, Output, Rtc};

const NETHERNET_MAX_SEG_PAYLOAD: usize = 10_000;
const NETHERNET_MAX_MESSAGE_SIZE: usize = 2_559_744;

struct SignalOfferReq {
    remote_addr: SocketAddr,
    sdp_offer: String,
    resp_tx: Sender<Result<String, String>>,
}

struct MessageAssembler {
    buf: Vec<u8>,
    expected_remaining: Option<u8>,
}

impl MessageAssembler {
    fn new() -> Self {
        Self {
            buf: Vec::new(),
            expected_remaining: None,
        }
    }

    /// NetherNet DataChannel countdown framing:
    /// byte 0 = remaining segments (N-1 down to 0), followed by up to 10,000 payload bytes.
    fn push_segment(&mut self, data: &[u8]) -> Option<Vec<u8>> {
        if data.is_empty() {
            return None;
        }
        let rem = data[0];
        let payload = &data[1..];
        if let Some(exp) = self.expected_remaining {
            if rem != exp {
                // Gap or out-of-order reset
                self.buf.clear();
                self.expected_remaining = None;
                if rem == 0 {
                    return Some(payload.to_vec());
                }
                return None;
            }
        }
        if self.buf.len() + payload.len() > NETHERNET_MAX_MESSAGE_SIZE {
            self.buf.clear();
            self.expected_remaining = None;
            return None;
        }
        self.buf.extend_from_slice(payload);
        if rem == 0 {
            self.expected_remaining = None;
            let done = std::mem::take(&mut self.buf);
            Some(done)
        } else {
            self.expected_remaining = Some(rem - 1);
            None
        }
    }
}

fn segment_message(payload: &[u8]) -> Vec<Vec<u8>> {
    if payload.is_empty() {
        return vec![vec![0u8]];
    }
    let chunks: Vec<&[u8]> = payload.chunks(NETHERNET_MAX_SEG_PAYLOAD).collect();
    if chunks.len() > 256 {
        return Vec::new();
    }
    let total = chunks.len();
    let mut out = Vec::with_capacity(total);
    for (i, ch) in chunks.into_iter().enumerate() {
        let rem = (total - 1 - i) as u8;
        let mut seg = Vec::with_capacity(1 + ch.len());
        seg.push(rem);
        seg.extend_from_slice(ch);
        out.push(seg);
    }
    out
}

struct WebRtcPeer {
    peer_id: PeerId,
    rtc: Rtc,
    remote_addr: SocketAddr,
    reliable_ch: Option<ChannelId>,
    unreliable_ch: Option<ChannelId>,
    reliable_asm: MessageAssembler,
    unreliable_asm: MessageAssembler,
    notified_connected: bool,
    created: Instant,
    last_activity: Instant,
}

fn resolve_local_candidates(cfg: &BedrockConfig, local_bound: SocketAddr) -> Vec<SocketAddr> {
    let mut addrs = Vec::new();
    for adv in &cfg.advertise_addresses {
        if let Ok(iter) = adv.to_socket_addrs() {
            for a in iter {
                if a.is_ipv4() && !addrs.contains(&a) {
                    addrs.push(a);
                }
            }
        }
    }
    if local_bound.ip().is_unspecified() {
        let loop_addr = SocketAddr::new(IpAddr::V4(Ipv4Addr::LOCALHOST), local_bound.port());
        if !addrs.contains(&loop_addr) {
            addrs.push(loop_addr);
        }
        // Discover primary non-loopback local IPv4 via dummy UDP connect
        if let Ok(tmp) = UdpSocket::bind("0.0.0.0:0") {
            if tmp.connect("1.1.1.1:80").is_ok() {
                if let Ok(la) = tmp.local_addr() {
                    let pub_cand = SocketAddr::new(la.ip(), local_bound.port());
                    if !addrs.contains(&pub_cand) {
                        addrs.push(pub_cand);
                    }
                }
            }
        }
    } else if !addrs.contains(&local_bound) {
        addrs.push(local_bound);
    }
    addrs
}

fn make_join_json(cfg: &BedrockConfig, status: &LiveStatus) -> String {
    let mut rng = rand::thread_rng();
    let nonce_val: u64 = rng.gen();
    let nonce = format!("{:016x}", nonce_val);
    let motd = status.motd.read().map(|s| s.clone()).unwrap_or_else(|_| cfg.motd.clone());
    let sub = status.sub_motd.read().map(|s| s.clone()).unwrap_or_else(|_| cfg.sub_motd.clone());
    let online = status.online_players.load(Ordering::Relaxed).max(0);
    let max = status.max_players.load(Ordering::Relaxed).max(1);
    json!({
        "dataVersion": 7,
        "name": motd,
        "protocol": BEDROCK_PROTOCOL_PRIMARY,
        "version": BEDROCK_VERSION_PRIMARY,
        "level": sub,
        "players": online,
        "maxPlayers": max,
        "gameType": status.game_type_id(),
        "editor": false,
        "hardcore": false,
        "onlineAuth": cfg.online_auth,
        "selfSignedAuth": !cfg.online_auth,
        "nonce": nonce,
        "transportLayer": 2,
        "connection": 4
    })
    .to_string()
}

fn send_http(stream: &mut TcpStream, status_line: &str, content_type: &str, body: &[u8]) {
    let hdr = format!(
        "HTTP/1.1 {}\r\nContent-Type: {}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
        status_line,
        content_type,
        body.len()
    );
    let _ = stream.write_all(hdr.as_bytes());
    let _ = stream.write_all(body);
    let _ = stream.flush();
}

fn handle_http_conn(
    mut stream: TcpStream,
    peer_addr: SocketAddr,
    cfg: &BedrockConfig,
    status: &LiveStatus,
    offer_tx: &Sender<SignalOfferReq>,
) {
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));

    let mut req_buf = Vec::with_capacity(4096);
    let mut tmp = [0u8; 4096];
    let mut header_end: Option<usize> = None;
    let mut content_len: usize = 0;

    loop {
        match stream.read(&mut tmp) {
            Ok(0) => break,
            Ok(n) => {
                req_buf.extend_from_slice(&tmp[..n]);
                if req_buf.len() > 262_144 {
                    send_http(&mut stream, "413 Payload Too Large", "text/plain", b"too large");
                    return;
                }
                if header_end.is_none() {
                    if let Some(pos) = req_buf.windows(4).position(|w| w == b"\r\n\r\n") {
                        header_end = Some(pos + 4);
                        let hdr_str = String::from_utf8_lossy(&req_buf[..pos]);
                        for line in hdr_str.lines().skip(1) {
                            if let Some((k, v)) = line.split_once(':') {
                                if k.trim().eq_ignore_ascii_case("content-length") {
                                    content_len = v.trim().parse().unwrap_or(0);
                                }
                            }
                        }
                    }
                }
                if let Some(he) = header_end {
                    if req_buf.len() >= he + content_len {
                        break;
                    }
                }
            }
            Err(_) => break,
        }
    }

    let Some(he) = header_end else { return; };
    let hdr_str = String::from_utf8_lossy(&req_buf[..he]);
    let first_line = hdr_str.lines().next().unwrap_or("");
    let mut parts = first_line.split_whitespace();
    let method = parts.next().unwrap_or("");
    let raw_path = parts.next().unwrap_or("");
    let path = raw_path.split('?').next().unwrap_or(raw_path);

    let mut req_ct = String::new();
    for line in hdr_str.lines().skip(1) {
        if let Some((k, v)) = line.split_once(':') {
            if k.trim().eq_ignore_ascii_case("content-type") {
                req_ct = v.trim().to_lowercase();
            }
        }
    }

    if method == "GET" && (path == "/v1/join" || path == "/v1/join/") {
        let body = make_join_json(cfg, status);
        send_http(&mut stream, "200 OK", "application/json", body.as_bytes());
        return;
    }

    if method == "POST" && (path == "/v1/join" || path.starts_with("/v1/join/")) {
        let body = &req_buf[he..(he + content_len).min(req_buf.len())];
        let body_str = String::from_utf8_lossy(body).to_string();
        let wants_json = req_ct.contains("json") || body_str.trim_start().starts_with('{');

        let sdp_offer = if wants_json {
            match serde_json::from_str::<Value>(&body_str) {
                Ok(v) => v
                    .get("sdpOffer")
                    .or_else(|| v.get("offer"))
                    .or_else(|| v.get("sdp"))
                    .and_then(|x| x.as_str())
                    .map(|s| s.to_string()),
                Err(_) => None,
            }
        } else {
            Some(body_str)
        };

        let Some(offer) = sdp_offer else {
            send_http(&mut stream, "400 Bad Request", "application/json", b"{\"error\":\"missing sdpOffer\"}");
            return;
        };

        let (resp_tx, resp_rx) = mpsc::channel();
        if offer_tx
            .send(SignalOfferReq {
                remote_addr: peer_addr,
                sdp_offer: offer,
                resp_tx,
            })
            .is_err()
        {
            send_http(&mut stream, "503 Service Unavailable", "application/json", b"{\"error\":\"shutting down\"}");
            return;
        }

        match resp_rx.recv_timeout(Duration::from_secs(5)) {
            Ok(Ok(sdp_answer)) => {
                if wants_json {
                    let resp = json!({ "sdpAnswer": sdp_answer, "answer": sdp_answer }).to_string();
                    send_http(&mut stream, "200 OK", "application/json", resp.as_bytes());
                } else {
                    send_http(&mut stream, "200 OK", "application/sdp", sdp_answer.as_bytes());
                }
            }
            Ok(Err(err)) => {
                let resp = json!({ "error": err }).to_string();
                send_http(&mut stream, "400 Bad Request", "application/json", resp.as_bytes());
            }
            Err(_) => {
                send_http(&mut stream, "504 Gateway Timeout", "application/json", b"{\"error\":\"sdp timeout\"}");
            }
        }
        return;
    }

    send_http(&mut stream, "404 Not Found", "text/plain", b"not found");
}

pub fn spawn_nethernet_server(
    cfg: Arc<BedrockConfig>,
    status: Arc<LiveStatus>,
    to_session: Sender<TransportToSession>,
    shutdown: Arc<AtomicBool>,
) -> std::io::Result<(std::thread::JoinHandle<()>, std::thread::JoinHandle<()>)> {
    let http_bind = format!("{}:{}", cfg.bind_addr, cfg.bedrock_port);
    let webrtc_bind = format!("{}:{}", cfg.bind_addr, cfg.webrtc_port);

    let tcp = TcpListener::bind(&http_bind)?;
    tcp.set_nonblocking(true)?;

    let udp = UdpSocket::bind(&webrtc_bind)?;
    udp.set_read_timeout(Some(Duration::from_millis(5)))?;
    let local_udp = udp.local_addr()?;

    let (offer_tx, offer_rx): (Sender<SignalOfferReq>, Receiver<SignalOfferReq>) = mpsc::channel();
    let (from_session_tx, from_session_rx): (Sender<SessionToTransport>, Receiver<SessionToTransport>) = mpsc::channel();
    let next_peer_id = Arc::new(AtomicU64::new(1));

    // Thread 1: HTTP built-in signaling listener on TCP 19132
    let cfg_h = cfg.clone();
    let status_h = status.clone();
    let shutdown_h = shutdown.clone();
    let http_handle = std::thread::Builder::new()
        .name("crimson-nn-http".into())
        .spawn(move || {
            eprintln!("[crimson-bedrock] NetherNet HTTP signaling listening on {}", http_bind);
            while !shutdown_h.load(Ordering::Relaxed) {
                match tcp.accept() {
                    Ok((stream, addr)) => {
                        let c = cfg_h.clone();
                        let st = status_h.clone();
                        let otx = offer_tx.clone();
                        let _ = std::thread::Builder::new()
                            .name("crimson-nn-req".into())
                            .spawn(move || {
                                let _ = stream.set_nonblocking(false);
                                handle_http_conn(stream, addr, &c, &st, &otx);
                            });
                    }
                    Err(ref e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                        std::thread::sleep(Duration::from_millis(5));
                    }
                    Err(_) => {
                        std::thread::sleep(Duration::from_millis(10));
                    }
                }
            }
        })?;

    // Thread 2: WebRTC ICE/DTLS/SCTP multiplex loop on UDP 19133 via str0m
    let cfg_w = cfg.clone();
    let shutdown_w = shutdown.clone();
    let webrtc_handle = std::thread::Builder::new()
        .name("crimson-nn-webrtc".into())
        .spawn(move || {
            eprintln!("[crimson-bedrock] NetherNet WebRTC UDP listening on {}", webrtc_bind);
            let local_cands = resolve_local_candidates(&cfg_w, local_udp);
            let mut peers: HashMap<u64, WebRtcPeer> = HashMap::new();
            let mut buf = [0u8; 65536];

            while !shutdown_w.load(Ordering::Relaxed) {
                let now = Instant::now();

                // 1. Accept pending SDP offers from HTTP signaling
                while let Ok(req) = offer_rx.try_recv() {
                    let mut rtc = Rtc::builder().set_ice_lite(true).build(now);
                    for &ca in &local_cands {
                        if let Ok(cand) = Candidate::host(ca, "udp") {
                            rtc.add_local_candidate(cand);
                        }
                    }
                    match str0m::change::SdpOffer::from_sdp_string(&req.sdp_offer) {
                        Ok(offer) => match rtc.sdp_api().accept_offer(offer) {
                            Ok(answer) => {
                                let ans_str = answer.to_sdp_string();
                                let id = next_peer_id.fetch_add(1, Ordering::Relaxed);
                                let pid = PeerId { kind: TransportKind::NetherNet, id };
                                peers.insert(
                                    id,
                                    WebRtcPeer {
                                        peer_id: pid,
                                        rtc,
                                        remote_addr: req.remote_addr,
                                        reliable_ch: None,
                                        unreliable_ch: None,
                                        reliable_asm: MessageAssembler::new(),
                                        unreliable_asm: MessageAssembler::new(),
                                        notified_connected: false,
                                        created: now,
                                        last_activity: now,
                                    },
                                );
                                let _ = req.resp_tx.send(Ok(ans_str));
                            }
                            Err(e) => {
                                let _ = req.resp_tx.send(Err(format!("accept_offer failed: {}", e)));
                            }
                        },
                        Err(e) => {
                            let _ = req.resp_tx.send(Err(format!("invalid SDP offer: {}", e)));
                        }
                    }
                }

                // 2. Drain outbound batches from Bedrock sessions
                while let Ok(msg) = from_session_rx.try_recv() {
                    match msg {
                        SessionToTransport::SendBatch { peer, payload, reliable } => {
                            if peer.kind != TransportKind::NetherNet { continue; }
                            if let Some(p) = peers.get_mut(&peer.id) {
                                let cid = if reliable {
                                    p.reliable_ch.or(p.unreliable_ch)
                                } else {
                                    p.unreliable_ch.or(p.reliable_ch)
                                };
                                if let Some(ch_id) = cid {
                                    let segs = segment_message(&payload);
                                    if let Some(mut ch) = p.rtc.channel(ch_id) {
                                        for seg in segs {
                                            let _ = ch.write(true, &seg);
                                        }
                                    }
                                }
                            }
                        }
                        SessionToTransport::Close { peer } => {
                            if peer.kind != TransportKind::NetherNet { continue; }
                            if let Some(mut p) = peers.remove(&peer.id) {
                                p.rtc.disconnect();
                            }
                        }
                    }
                }

                // 3. Receive incoming UDP datagrams and route to matching str0m peer
                for _ in 0..64 {
                    let (n, src) = match udp.recv_from(&mut buf) {
                        Ok(r) => r,
                        Err(_) => break,
                    };
                    if n == 0 { continue; }
                    let recv_now = Instant::now();
                    let Ok(contents) = (&buf[..n]).try_into() else { continue; };
                    let recv = Receive {
                        proto: Protocol::Udp,
                        source: src,
                        destination: local_udp,
                        contents,
                    };
                    let input = Input::Receive(recv_now, recv);
                    let mut matched_id: Option<u64> = None;
                    for (&id, p) in peers.iter() {
                        if p.rtc.accepts(&input) {
                            matched_id = Some(id);
                            break;
                        }
                    }
                    if let Some(id) = matched_id {
                        if let Some(p) = peers.get_mut(&id) {
                            p.last_activity = recv_now;
                            let _ = p.rtc.handle_input(input);
                        }
                    }
                }

                // 4. Drive str0m outputs & timeouts for every active peer
                let poll_now = Instant::now();
                let mut dead = Vec::new();
                for (&id, p) in peers.iter_mut() {
                    if !p.rtc.is_alive()
                        || (!p.notified_connected && poll_now.duration_since(p.created) > Duration::from_secs(30))
                        || poll_now.duration_since(p.last_activity) > Duration::from_secs(60)
                    {
                        dead.push(id);
                        continue;
                    }
                    let _ = p.rtc.handle_input(Input::Timeout(poll_now));
                    loop {
                        match p.rtc.poll_output() {
                            Ok(Output::Timeout(_)) => break,
                            Ok(Output::Transmit(tx)) => {
                                let _ = udp.send_to(&tx.contents, tx.destination);
                            }
                            Ok(Output::Event(ev)) => match ev {
                                Event::ChannelOpen(cid, label) => {
                                    p.last_activity = poll_now;
                                    if label == "UnreliableDataChannel" {
                                        p.unreliable_ch = Some(cid);
                                    } else {
                                        p.reliable_ch = Some(cid);
                                    }
                                    if !p.notified_connected && p.reliable_ch.is_some() {
                                        p.notified_connected = true;
                                        let _ = to_session.send(TransportToSession::Connected {
                                            peer: p.peer_id,
                                            remote_addr: p.remote_addr,
                                            reply: from_session_tx.clone(),
                                        });
                                    }
                                }
                                Event::ChannelData(cd) => {
                                    p.last_activity = poll_now;
                                    let is_unrel = Some(cd.id) == p.unreliable_ch && Some(cd.id) != p.reliable_ch;
                                    let asm = if is_unrel { &mut p.unreliable_asm } else { &mut p.reliable_asm };
                                    if let Some(full) = asm.push_segment(&cd.data) {
                                        if !p.notified_connected {
                                            p.notified_connected = true;
                                            let _ = to_session.send(TransportToSession::Connected {
                                                peer: p.peer_id,
                                                remote_addr: p.remote_addr,
                                                reply: from_session_tx.clone(),
                                            });
                                        }
                                        let _ = to_session.send(TransportToSession::Batch {
                                            peer: p.peer_id,
                                            payload: full,
                                            has_compression_header: false,
                                        });
                                    }
                                }
                                Event::ChannelClose(_) => {
                                    dead.push(id);
                                }
                                _ => {}
                            },
                            Err(_) => {
                                dead.push(id);
                                break;
                            }
                        }
                    }
                }
                dead.sort_unstable();
                dead.dedup();
                for id in dead {
                    if let Some(p) = peers.remove(&id) {
                        if p.notified_connected {
                            let _ = to_session.send(TransportToSession::Disconnected { peer: p.peer_id });
                        }
                    }
                }
            }
        })?;

    Ok((http_handle, webrtc_handle))
}
