// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use std::net::SocketAddr;
use std::sync::mpsc::Sender;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum TransportKind {
    RakNet,
    NetherNet,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct PeerId {
    pub kind: TransportKind,
    pub id: u64,
}

#[derive(Debug)]
pub enum TransportToSession {
    Connected {
        peer: PeerId,
        remote_addr: SocketAddr,
        reply: Sender<SessionToTransport>,
    },
    /// Raw game payload:
    /// - For RakNet: payload AFTER the leading 0xFE byte (compressed or uncompressed batch)
    /// - For NetherNet: assembled frame payload (direct batch without 0xFE prefix)
    Batch {
        peer: PeerId,
        payload: Vec<u8>,
        has_compression_header: bool,
    },
    Disconnected {
        peer: PeerId,
    },
}

#[derive(Debug)]
pub enum SessionToTransport {
    /// Send a game batch payload (for RakNet, transport prepends 0xFE; for NetherNet, transport segments with countdown byte).
    SendBatch {
        peer: PeerId,
        payload: Vec<u8>,
        reliable: bool,
    },
    Close {
        peer: PeerId,
    },
}
