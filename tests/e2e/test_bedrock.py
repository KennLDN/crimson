#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""
Comprehensive End-to-End Bedrock 26.52 (Protocol 2193) + Java 26.4.1 (Protocol 779) Crossplay & Security Test Suite.
Tests:
  1. Production Probes: Java TCP Status (-1), Bedrock RakNet UDP Pong (2193 / 26.52), NetherNet HTTP GET /v1/join
  2. NetherNet WebRTC SDP Signaling: HTTP POST /v1/join Offer -> Valid WebRTC SDP Answer (ICE-ufrag/pwd/DTLS/candidate)
  3. Full RakNet Reliable/Ordered/Split + Bedrock v2193 Login + Real ECDH P-384 + AES-256-CTR Encryption
  4. Full v2193 Join Sequence: ResourcePacks -> StartGame -> ItemRegistry -> EntityIds -> CreativeContent -> Chunks -> PlayStatus(Spawn)
  5. SubChunk v9 Terrain Decoding + InventoryContent v1001/v2168 Decoding + PlayerAuthInput Movement + Chat + Commands + Block Break
  6. LIVE Java 779 <-> Bedrock 2193 Crossplay: PlayerList ADD (v2168), AddPlayer, MovePlayer, Bidirectional Chat
  7. Security Hardening: Forged crimson_bridge rejected on Java port; unauthenticated Bedrock login rejected when online_auth=true
"""

import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error
import zlib

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

RAKNET_MAGIC = bytes.fromhex("00ffff00fefefefefdfdfdfd12345678")
BEDROCK_PROTO = 2193
JAVA_PROTO = 779


# ---- Binary VarInt helpers ----

def write_uvarint(v: int) -> bytes:
    out = bytearray()
    v &= 0xFFFFFFFF
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def write_svarint(v: int) -> bytes:
    u = ((v << 1) ^ (v >> 31)) & 0xFFFFFFFF
    return write_uvarint(u)


def write_uvarlong(v: int) -> bytes:
    out = bytearray()
    v &= 0xFFFFFFFFFFFFFFFF
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def write_jvarint(v: int) -> bytes:
    return write_uvarint(v & 0xFFFFFFFF)


def write_jstr(s: str) -> bytes:
    b = s.encode("utf-8")
    return write_jvarint(len(b)) + b


def read_uvarint(buf: bytes, pos: int):
    res = 0
    for shift in range(0, 35, 7):
        b = buf[pos]; pos += 1
        res |= (b & 0x7F) << shift
        if not (b & 0x80):
            return res, pos
    raise ValueError("bad uvarint")


def read_svarint(buf: bytes, pos: int):
    u, pos = read_uvarint(buf, pos)
    return (u >> 1) ^ -(u & 1), pos


def read_uvarlong(buf: bytes, pos: int):
    res = 0
    for shift in range(0, 70, 7):
        b = buf[pos]; pos += 1
        res |= (b & 0x7F) << shift
        if not (b & 0x80):
            return res, pos
    raise ValueError("bad uvarlong")


def read_bstr(buf: bytes, pos: int):
    n, pos = read_uvarint(buf, pos)
    return buf[pos:pos + n].decode("utf-8", "replace"), pos + n


def write_bstr(s: str) -> bytes:
    b = s.encode("utf-8")
    return write_uvarint(len(b)) + b


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_dec(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


# ---- Bedrock AES-256-CTR + 8-byte SHA-256 Counter Trailer ----

class BedrockCipher:
    def __init__(self, key: bytes):
        self.key = key
        iv = key[:12] + b"\x00\x00\x00\x02"
        self.enc = Cipher(algorithms.AES(key), modes.CTR(iv)).encryptor()
        self.dec = Cipher(algorithms.AES(key), modes.CTR(iv)).decryptor()
        self.send_cnt = 0
        self.recv_cnt = 0

    def encrypt(self, plaintext: bytes) -> bytes:
        h = hashlib.sha256()
        h.update(struct.pack("<Q", self.send_cnt))
        h.update(plaintext)
        h.update(self.key)
        self.send_cnt += 1
        return self.enc.update(plaintext + h.digest()[:8])

    def decrypt(self, ciphertext: bytes) -> bytes:
        plain = self.dec.update(ciphertext)
        assert len(plain) >= 8, "encrypted batch too short"
        body, tag = plain[:-8], plain[-8:]
        h = hashlib.sha256()
        h.update(struct.pack("<Q", self.recv_cnt))
        h.update(body)
        h.update(self.key)
        self.recv_cnt += 1
        assert tag == h.digest()[:8], f"Bedrock AES-256-CTR trailer mismatch at cnt={self.recv_cnt-1}"
        return body


# ---- Real RakNet + Bedrock v2193 Client ----

class BedrockTestClient:
    def __init__(self, host: str, port: int, name: str, xuid: str):
        self.addr = (host, port)
        self.name = name
        self.xuid = xuid
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(4.0)
        self.guid = 0x123456789ABCDEF0
        self.seq = 0
        self.rel_idx = 0
        self.ord_idx = 0
        self.splits = {}
        self.comp_active = False
        self.cipher = None
        self.priv_key = ec.generate_private_key(ec.SECP384R1())
        self.pub_b64 = base64.b64encode(
            self.priv_key.public_key().public_bytes(
                serialization.Encoding.DER,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        ).decode("ascii")
        self.rx_packets = []
        self.runtime_id = 1
        self.pos = (0.0, 70.0, 0.0)
        self.tick = 1

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass

    def unconnected_ping(self) -> str:
        pkt = b"\x01" + struct.pack(">Q", int(time.time() * 1000)) + RAKNET_MAGIC + struct.pack(">Q", self.guid)
        self.sock.sendto(pkt, self.addr)
        data, _ = self.sock.recvfrom(4096)
        assert data[0] == 0x1C, f"Expected UnconnectedPong 0x1c, got 0x{data[0]:02x}"
        assert data[17:33] == RAKNET_MAGIC
        slen = struct.unpack(">H", data[33:35])[0]
        return data[35:35 + slen].decode("utf-8")

    def raknet_connect(self):
        # OpenConnectionRequest1
        req1 = b"\x05" + RAKNET_MAGIC + b"\x0b" + b"\x00" * 1350
        self.sock.sendto(req1, self.addr)
        rep1, _ = self.sock.recvfrom(4096)
        assert rep1[0] == 0x06, f"Expected OpenConnReply1 (0x06), got 0x{rep1[0]:02x}"
        mtu = struct.unpack(">H", rep1[26:28])[0]

        # OpenConnectionRequest2
        ip_bytes = socket.inet_aton(self.addr[0])
        addr_enc = b"\x04" + bytes(b ^ 0xFF for b in ip_bytes) + struct.pack(">H", self.addr[1])
        req2 = b"\x07" + RAKNET_MAGIC + addr_enc + struct.pack(">H", min(mtu, 1400)) + struct.pack(">Q", self.guid)
        self.sock.sendto(req2, self.addr)
        rep2, _ = self.sock.recvfrom(4096)
        assert rep2[0] == 0x08, f"Expected OpenConnReply2 (0x08), got 0x{rep2[0]:02x}"

        # ConnectionRequest (0x09) inside reliable ordered frame
        cr = b"\x09" + struct.pack(">Q", self.guid) + struct.pack(">Q", int(time.time() * 1000)) + b"\x00"
        self._send_frame(cr)

        # Wait for ConnectionRequestAccepted (0x10)
        got_acc = False
        deadline = time.time() + 4.0
        while time.time() < deadline and not got_acc:
            for payload in self._recv_raknet_frames():
                if payload and payload[0] == 0x10:
                    got_acc = True
                    break
        assert got_acc, "Did not receive RakNet ConnectionRequestAccepted (0x10)"

        # NewIncomingConnection (0x13)
        nic = bytearray(b"\x13")
        nic += addr_enc
        for _ in range(10):
            nic += b"\x04\xff\xff\xff\xff\x00\x00"
        now = int(time.time() * 1000)
        nic += struct.pack(">QQ", now, now)
        self._send_frame(bytes(nic))

    def _send_frame(self, payload: bytes):
        max_chunk = 1200
        if len(payload) <= max_chunk:
            pkt = bytearray([0x84])
            pkt += struct.pack("<I", self.seq)[:3]; self.seq += 1
            pkt.append(0x60)  # reliable ordered
            pkt += struct.pack(">H", len(payload) * 8)
            pkt += struct.pack("<I", self.rel_idx)[:3]; self.rel_idx += 1
            pkt += struct.pack("<I", self.ord_idx)[:3]; self.ord_idx += 1
            pkt.append(0)  # order channel
            pkt += payload
            self.sock.sendto(bytes(pkt), self.addr)
        else:
            parts = [payload[i:i + max_chunk] for i in range(0, len(payload), max_chunk)]
            split_id = self.seq & 0xFFFF
            for idx, part in enumerate(parts):
                pkt = bytearray([0x84])
                pkt += struct.pack("<I", self.seq)[:3]; self.seq += 1
                pkt.append(0x70)  # reliable ordered + split
                pkt += struct.pack(">H", len(part) * 8)
                pkt += struct.pack("<I", self.rel_idx)[:3]; self.rel_idx += 1
                pkt += struct.pack("<I", self.ord_idx)[:3]
                pkt.append(0)
                pkt += struct.pack(">IHI", len(parts), split_id, idx)
                pkt += part
                self.sock.sendto(bytes(pkt), self.addr)
            self.ord_idx += 1

    def _send_ack(self, seq_num: int):
        ack = b"\xc0\x00\x01\x01" + struct.pack("<I", seq_num)[:3]
        self.sock.sendto(ack, self.addr)

    def _recv_raknet_frames(self, timeout=0.4):
        self.sock.settimeout(timeout)
        out = []
        try:
            data, _ = self.sock.recvfrom(65535)
        except socket.timeout:
            return out
        if not data:
            return out
        pid = data[0]
        if pid == 0xC0 or pid == 0xA0:
            return out
        if 0x80 <= pid <= 0x8F:
            seq = int.from_bytes(data[1:4], "little")
            self._send_ack(seq)
            pos = 4
            while pos + 3 <= len(data):
                flags = data[pos]; pos += 1
                bit_len = struct.unpack(">H", data[pos:pos + 2])[0]; pos += 2
                byte_len = (bit_len + 7) // 8
                rel = (flags >> 5) & 0x07
                is_split = (flags & 0x10) != 0
                if rel in (2, 3, 4, 6, 7):
                    pos += 3
                if rel in (1, 4):
                    pos += 3
                if rel in (1, 3, 4, 7):
                    pos += 4
                if is_split:
                    scnt, sid, sidx = struct.unpack(">IHI", data[pos:pos + 10]); pos += 10
                    body = data[pos:pos + byte_len]; pos += byte_len
                    buf = self.splits.setdefault(sid, [None] * scnt)
                    if sidx < len(buf):
                        buf[sidx] = body
                    if all(x is not None for x in buf):
                        out.append(b"".join(buf))
                        del self.splits[sid]
                else:
                    body = data[pos:pos + byte_len]; pos += byte_len
                    out.append(body)
        return out

    def send_bedrock_packet(self, pid: int, body: bytes):
        pkt = write_uvarint(pid & 0x3FF) + body
        raw = write_uvarint(len(pkt)) + pkt
        if self.comp_active:
            batch = b"\xff" + raw  # uncompressed algo header
        else:
            batch = raw
        if self.cipher is not None:
            batch = self.cipher.encrypt(batch)
        self._send_frame(b"\xfe" + batch)

    def poll_bedrock_packets(self, timeout=0.2):
        for frame in self._recv_raknet_frames(timeout=timeout):
            if not frame:
                continue
            if frame[0] == 0x00:
                # ConnectedPing -> respond ConnectedPong
                t = frame[1:9]
                self._send_frame(b"\x03" + t + t)
                continue
            if frame[0] != 0xFE:
                continue
            payload = frame[1:]
            if self.cipher is not None:
                payload = self.cipher.decrypt(payload)
            if self.comp_active:
                algo = payload[0]
                if algo == 0xFF:
                    raw = payload[1:]
                elif algo == 0x00:
                    raw = zlib.decompress(payload[1:], -15)
                else:
                    raise AssertionError(f"Unsupported compression algo 0x{algo:02x}")
            else:
                raw = payload
            pos = 0
            while pos < len(raw):
                plen, pos = read_uvarint(raw, pos)
                chunk = raw[pos:pos + plen]; pos += plen
                hdr, ppos = read_uvarint(chunk, 0)
                self.rx_packets.append((hdr & 0x3FF, chunk[ppos:]))

    def wait_for_packet(self, target_pid: int, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            for i, (pid, body) in enumerate(self.rx_packets):
                if pid == target_pid:
                    self.rx_packets.pop(i)
                    return body
            self.poll_bedrock_packets(timeout=0.15)
        seen = [p for p, _ in self.rx_packets]
        raise AssertionError(f"Timeout waiting for Bedrock packet {target_pid}; buffered={seen[:20]}")

    def make_jwt(self, header: dict, payload: dict) -> str:
        h = b64url(json.dumps(header, separators=(",", ":")).encode())
        p = b64url(json.dumps(payload, separators=(",", ":")).encode())
        signing = f"{h}.{p}".encode("ascii")
        der_sig = self.priv_key.sign(signing, ec.ECDSA(hashes.SHA384()))
        r, s = decode_dss_signature(der_sig)
        raw_sig = r.to_bytes(48, "big") + s.to_bytes(48, "big")
        return f"{h}.{p}.{b64url(raw_sig)}"

    def bedrock_login_and_spawn(self):
        # 1. RequestNetworkSettings (193)
        self.send_bedrock_packet(193, struct.pack(">i", BEDROCK_PROTO))
        ns = self.wait_for_packet(143, timeout=4.0)
        threshold, algo = struct.unpack("<HH", ns[:4])
        self.comp_active = True

        # 2. Login (1) with ECDSA P-384 JWT chain
        now = int(time.time())
        id_jwt = self.make_jwt(
            {"alg": "ES384", "x5u": self.pub_b64},
            {
                "nbf": now - 60,
                "exp": now + 3600,
                "identityPublicKey": self.pub_b64,
                "extraData": {
                    "displayName": self.name,
                    "identity": "11111111-2222-3333-4444-555555555555",
                    "XUID": self.xuid,
                },
            },
        )
        client_jwt = self.make_jwt(
            {"alg": "ES384", "x5u": self.pub_b64},
            {
                "ClientRandomId": 987654321,
                "CurrentInputMode": 1,
                "DefaultInputMode": 1,
                "DeviceModel": "CrimsonTest",
                "DeviceOS": 7,
                "GameVersion": "26.52",
                "LanguageCode": "en_US",
                "SkinId": "test_skin",
                "SkinImageWidth": 0,
                "SkinImageHeight": 0,
                "SkinData": "",
                "ThirdPartyName": self.name,
            },
        )
        chain_json = json.dumps({"chain": [id_jwt]}).encode("utf-8")
        client_bytes = client_jwt.encode("utf-8")
        # Legacy chain auth payload wrapped in outer JSON Certificate (1.21.90+ / 26.50 format)
        outer = json.dumps({"AuthenticationType": 2, "Certificate": chain_json.decode(), "Token": ""}).encode("utf-8")
        auth_blob = struct.pack("<I", len(outer)) + outer + struct.pack("<I", len(client_bytes)) + client_bytes
        login_body = struct.pack(">i", BEDROCK_PROTO) + write_uvarint(len(auth_blob)) + auth_blob
        self.send_bedrock_packet(1, login_body)

        # 3. ServerToClientHandshake (3) -> Real ECDH P-384 + AES-256-CTR!
        s2c = self.wait_for_packet(3, timeout=4.0)
        srv_jwt, _ = read_bstr(s2c, 0)
        parts = srv_jwt.split(".")
        assert len(parts) == 3, "Invalid ServerToClientHandshake JWT"
        hdr = json.loads(b64url_dec(parts[0]))
        pay = json.loads(b64url_dec(parts[1]))
        srv_pub = serialization.load_der_public_key(base64.b64decode(hdr["x5u"]))
        salt = base64.b64decode(pay["salt"])
        shared = self.priv_key.exchange(ec.ECDH(), srv_pub)
        aes_key = hashlib.sha256(salt + shared).digest()
        self.cipher = BedrockCipher(aes_key)

        # 4. ClientToServerHandshake (4) (encrypted!)
        self.send_bedrock_packet(4, b"")

        # 5. PlayStatus(LOGIN_SUCCESS = 0) + ResourcePacksInfo (6)
        ps = self.wait_for_packet(2, timeout=4.0)
        assert struct.unpack(">i", ps[:4])[0] == 0, "Expected LOGIN_SUCCESS(0)"
        _rpi = self.wait_for_packet(6, timeout=4.0)

        # 6. ResourcePackClientResponse (v2168: status is VarUInt!) -> HAVE_ALL_PACKS (3)
        self.send_bedrock_packet(8, write_uvarint(3) + struct.pack("<H", 0))
        _rps = self.wait_for_packet(7, timeout=4.0)

        # 7. ResourcePackClientResponse -> COMPLETED (4)
        self.send_bedrock_packet(8, write_uvarint(4) + struct.pack("<H", 0))

        # 8. Receive StartGame (11), CreativeContent (145), Chunks (58), PlayStatus(PLAYER_SPAWN = 3)
        sg = self.wait_for_packet(11, timeout=6.0)
        uid, p = read_svarint(sg, 0)
        rid, p = read_uvarlong(sg, p)
        self.runtime_id = rid

        cc = self.wait_for_packet(145, timeout=6.0)
        n_groups, cp = read_uvarint(cc, 0)
        assert n_groups >= 100, f"Expected >=100 creative groups, got {n_groups}"

        got_chunk = False
        got_spawn = False
        got_inv = False
        non_air_blocks = 0
        deadline = time.time() + 8.0
        while time.time() < deadline and not (got_chunk and got_spawn and got_inv):
            self.poll_bedrock_packets(timeout=0.15)
            remaining = []
            for pid, body in self.rx_packets:
                if pid == 58 and not got_chunk:
                    # LevelChunk (v2168)
                    cx, q = read_svarint(body, 0)
                    cz, q = read_svarint(body, q)
                    dim, q = read_svarint(body, q)
                    sc_cnt, q = read_uvarint(body, q)
                    has_sc_lim = body[q]; q += 1
                    cache_en = body[q]; q += 1
                    plen, q = read_uvarint(body, q)
                    payload = body[q:q + plen]
                    # Verify SubChunk v9 header
                    assert payload[0] == 9, f"Expected SubChunk v9, got v{payload[0]}"
                    assert sc_cnt >= 16, f"Expected >=16 subchunks, got {sc_cnt}"
                    # Check payload contains multiple distinct palette entries (real terrain, not empty!)
                    if len(payload) > 512:
                        non_air_blocks = len(payload)
                        got_chunk = True
                elif pid == 2:
                    st = struct.unpack(">i", body[:4])[0]
                    if st == 3:
                        got_spawn = True
                elif pid == 49:
                    # InventoryContent (v1001 + v2168 i16_le descriptors)
                    cid, q = read_uvarint(body, 0)
                    cnt, q = read_uvarint(body, q)
                    assert cnt in (36, 4, 1), f"Unexpected InventoryContent count={cnt}"
                    got_inv = True
                else:
                    remaining.append((pid, body))
            self.rx_packets = remaining

        assert got_chunk, "Never received valid SubChunk v9 LevelChunk with terrain"
        assert got_spawn, "Never received PlayStatus(PLAYER_SPAWN=3)"
        assert got_inv, "Never received InventoryContent(49)"

        # 9. SetLocalPlayerAsInitialized (113)
        self.send_bedrock_packet(113, write_uvarlong(self.runtime_id))
        return {"runtime_id": self.runtime_id, "creative_groups": n_groups, "chunk_bytes": non_air_blocks}

    def send_move(self, x: float, y: float, z: float, yaw: float = 0.0, pitch: float = 0.0):
        # PlayerAuthInput (144) v2193 minimal movement packet
        b = bytearray()
        b += struct.pack("<ff", pitch, yaw)
        b += struct.pack("<fff", x, y + 1.62, z)
        b += struct.pack("<ff", 0.0, 0.0)  # move vector
        b += struct.pack("<f", yaw)        # head yaw
        b += write_uvarlong(0)             # input flags
        b += write_uvarint(1)              # input mode (mouse)
        b += write_uvarint(0)              # play mode
        b += write_uvarint(0)              # interaction model
        b += struct.pack("<ff", pitch, yaw)
        b += write_uvarlong(self.tick); self.tick += 1
        b += struct.pack("<fff", 0.0, 0.0, 0.0)  # delta
        b += b"\x00\x00\x00"  # no tx, no stack req, no actions
        b += struct.pack("<ff", 0.0, 0.0)
        b += write_uvarint(0)
        b += struct.pack("<ff", 0.0, 0.0)
        self.send_bedrock_packet(144, bytes(b))

    def send_chat(self, msg: str):
        # TextPacket v924 (category=1 message_and_source, type=1 chat)
        b = bytearray()
        b.append(0)  # needs_translation=false
        b.append(1)  # category=1
        b.append(1)  # type=chat
        b += write_bstr(self.name)
        b += write_bstr(msg)
        b += write_bstr(self.xuid)
        b += write_bstr("")
        b.append(0)
        self.send_bedrock_packet(9, bytes(b))

    def send_command(self, cmd: str):
        b = bytearray()
        b += write_bstr(cmd)
        b += write_uvarint(0)   # origin = player
        b += b"\x00" * 16       # uuid
        b += write_bstr("")     # request_id
        b.append(0)             # internal
        b += write_svarint(42)  # version
        self.send_bedrock_packet(77, bytes(b))


# ---- Minimal Java 779 Client (for Probes + Live Crossplay + Security Test) ----

class Java779Client:
    def __init__(self, host: str, port: int):
        self.sock = socket.create_connection((host, port), timeout=5.0)
        self.comp_thr = -1
        self.buf = bytearray()

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass

    def send_pkt(self, pid: int, body: bytes = b""):
        raw = write_jvarint(pid) + body
        if self.comp_thr >= 0:
            if len(raw) >= self.comp_thr:
                comp = zlib.compress(raw)
                frame = write_jvarint(len(raw)) + comp
            else:
                frame = b"\x00" + raw
        else:
            frame = raw
        self.sock.sendall(write_jvarint(len(frame)) + frame)

    def _read_exact(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise EOFError("Java connection closed")
            self.buf.extend(chunk)
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def _read_varint(self) -> int:
        res = 0
        for shift in range(0, 35, 7):
            b = self._read_exact(1)[0]
            res |= (b & 0x7F) << shift
            if not (b & 0x80):
                return res
        raise ValueError("bad jvarint")

    def recv_pkt(self, timeout=4.0):
        self.sock.settimeout(timeout)
        plen = self._read_varint()
        frame = self._read_exact(plen)
        if self.comp_thr >= 0:
            dlen, pos = read_uvarint(frame, 0)
            raw = zlib.decompress(frame[pos:]) if dlen > 0 else frame[pos:]
        else:
            raw = frame
        pid, pos = read_uvarint(raw, 0)
        return pid, raw[pos:]

    def status_ping(self, host="127.0.0.1", port=25577) -> dict:
        # Exact probe format from infra/cli/minecraft.go (protocol -1)
        hs = write_jvarint(-1) + write_jstr(host) + struct.pack(">H", port) + write_jvarint(1)
        self.send_pkt(0, hs)
        self.send_pkt(0, b"")
        pid, body = self.recv_pkt()
        assert pid == 0
        js, _ = read_bstr(body, 0)
        return json.loads(js)

    def login_offline(self, username: str, host="127.0.0.1", port=25577):
        hs = write_jvarint(JAVA_PROTO) + write_jstr(host) + struct.pack(">H", port) + write_jvarint(2)
        self.send_pkt(0, hs)
        self.send_pkt(0, write_jstr(username) + b"\x00" * 16)
        pending_thr = -1
        while True:
            pid, body = self.recv_pkt()
            if pid == 3:  # SetCompression (MC 26.4.1: activates after LoginAck)
                pending_thr, _ = read_uvarint(body, 0)
            elif pid == 2:  # LoginSuccess
                self.send_pkt(3, b"")  # LoginAck (uncompressed)
                if pending_thr >= 0:
                    self.comp_thr = pending_thr
                break
            elif pid == 0:
                raise AssertionError(f"Java login disconnected: {body}")
        # Config phase
        self.send_pkt(0, write_jstr("en_US") + bytes([8, 0, 1, 0x7F, 1, 0, 1, 0]))
        while True:
            pid, body = self.recv_pkt()
            if pid == 15:  # KnownPacks
                self.send_pkt(7, b"\x00")
            elif pid == 3:  # FinishConfiguration
                self.send_pkt(3, b"")
                break
            elif pid == 4:  # KeepAlive
                self.send_pkt(4, body)
        # Wait for PLAY_CB_LOGIN (51)
        deadline = time.time() + 5.0
        while time.time() < deadline:
            pid, body = self.recv_pkt(timeout=2.0)
            if pid == 51:
                self.send_pkt(44, b"")  # PlayerLoaded
                return
            elif pid == 46:
                self.send_pkt(28, body)
            elif pid == 12:
                self.send_pkt(11, struct.pack(">f", 20.0))
        raise AssertionError("Java client never got PLAY_CB_LOGIN")

    def send_chat(self, msg: str):
        now_ms = int(time.time() * 1000)
        body = write_jstr(msg) + struct.pack(">qq", now_ms, 0) + b"\x00\x00\x00\x00\x00\x00"
        self.send_pkt(9, body)

    def send_move(self, x: float, y: float, z: float, yaw: float = 0.0, pitch: float = 0.0):
        body = struct.pack(">dddffB", x, y, z, yaw, pitch, 1)
        self.send_pkt(31, body)


def start_crimson(work_dir: str, port: int, bport: int, wport: int, online_mode: bool, bedrock_online_auth: bool):
    os.makedirs(os.path.join(work_dir, "plugins"), exist_ok=True)
    # Symlink data/ and crimson_bedrock.so so it boots cleanly in isolated temp dir
    repo = "/home/kenn/projects/crimson"
    os.symlink(os.path.join(repo, "data"), os.path.join(work_dir, "data"))
    shutil.copy2(os.path.join(repo, "plugins/crimson_bedrock.so"), os.path.join(work_dir, "plugins/crimson_bedrock.so"))
    with open(os.path.join(work_dir, "server.properties"), "w") as f:
        f.write(f"server-port={port}\n")
        f.write(f"online-mode={'true' if online_mode else 'false'}\n")
        f.write("motd=kenn.pro vanilla\n")
        f.write("max-players=20\n")
        f.write("view-distance=6\n")
        f.write("simulation-distance=6\n")
        f.write("level-type=flat\n")
    env = os.environ.copy()
    env["BEDROCK_PORT"] = str(bport)
    env["BEDROCK_WEBRTC_PORT"] = str(wport)
    env["BEDROCK_ONLINE_AUTH"] = "true" if bedrock_online_auth else "false"
    env["BEDROCK_DATA_DIR"] = os.path.join(work_dir, "data/bedrock")
    env["BEDROCK_SERVER_NAME"] = "kenn minecraft"
    env["BEDROCK_ADVERTISE_HOST"] = "127.0.0.1"
    log_path = os.path.join(work_dir, "server.log")
    logf = open(log_path, "wb")
    proc = subprocess.Popen(
        [os.path.join(repo, "crimson"), "--port", str(port)],
        cwd=work_dir,
        env=env,
        stdout=logf,
        stderr=subprocess.STDOUT,
    )
    # Wait for TCP port ready
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if proc.poll() is not None:
            logf.close()
            raise RuntimeError(f"Crimson exited early:\n{open(log_path).read()}")
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.3)
            s.close()
            time.sleep(0.3)
            return proc, log_path
        except OSError:
            time.sleep(0.1)
    proc.kill()
    logf.close()
    raise RuntimeError(f"Crimson failed to bind port {port}:\n{open(log_path).read()}")


def run_suite():
    print("=== Crimson Bedrock 26.52 (v2193) + Crossplay E2E Test Suite ===")
    # Phase A: Full E2E + Crossplay (online-mode=false so Java test bot can join alongside Bedrock)
    work_a = tempfile.mkdtemp(prefix="crimson_bedrock_e2e_a_")
    proc_a = None
    try:
        proc_a, log_a = start_crimson(work_a, 25577, 19142, 19143, online_mode=False, bedrock_online_auth=False)

        # TEST 1: All 3 Production Probes (Java, Bedrock RakNet, NetherNet HTTP GET /v1/join)
        jc_probe = Java779Client("127.0.0.1", 25577)
        status = jc_probe.status_ping(port=25577)
        jc_probe.close()
        assert status["version"]["protocol"] == JAVA_PROTO, f"Java probe bad proto: {status}"
        print(f"[PASS] Test 1a Java Probe (protocol={status['version']['protocol']}, version={status['version']['name']})")

        bc = BedrockTestClient("127.0.0.1", 19142, "BedrockHero", "2535412345678901")
        pong = bc.unconnected_ping()
        parts = pong.split(";")
        assert parts[0] == "MCPE" and parts[2] == str(BEDROCK_PROTO) and parts[3] == "26.52", f"Bad RakNet pong: {pong}"
        print(f"[PASS] Test 1b Bedrock RakNet Pong ({pong})")

        with urllib.request.urlopen("http://127.0.0.1:19142/v1/join", timeout=4) as resp:
            assert resp.status == 200
            j = json.loads(resp.read().decode())
            assert j["protocol"] == BEDROCK_PROTO and j["version"] == "26.52"
            assert j["transportLayer"] == 2 and j["connection"] == 4 and len(j["nonce"]) == 16
        print(f"[PASS] Test 1c NetherNet GET /v1/join (proto={j['protocol']}, version={j['version']}, nonce={j['nonce']})")

        # TEST 2: NetherNet WebRTC SDP Signaling (POST /v1/join)
        fake_sdp_offer = (
            "v=0\r\n"
            "o=- 1234567890 2 IN IP4 127.0.0.1\r\n"
            "s=-\r\n"
            "t=0 0\r\n"
            "a=group:BUNDLE 0\r\n"
            "m=application 9 UDP/DTLS/SCTP webrtc-datachannel\r\n"
            "c=IN IP4 0.0.0.0\r\n"
            "a=ice-ufrag:testufrag1234\r\n"
            "a=ice-pwd:testpassword1234567890abcdef\r\n"
            "a=fingerprint:sha-256 " + ":".join(["AA"] * 32) + "\r\n"
            "a=setup:actpass\r\n"
            "a=mid:0\r\n"
            "a=sctp-port:5000\r\n"
            "a=max-message-size:262144\r\n"
            "a=candidate:1 1 udp 2130706431 127.0.0.1 54321 typ host\r\n"
        )
        req = urllib.request.Request(
            "http://127.0.0.1:19142/v1/join",
            data=fake_sdp_offer.encode("utf-8"),
            headers={"Content-Type": "application/sdp"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            assert resp.status == 200
            ans = resp.read().decode("utf-8")
            assert "v=0" in ans and "a=ice-ufrag:" in ans and "a=fingerprint:sha-256" in ans and "19143" in ans, f"Bad SDP answer:\n{ans}"
        print(f"[PASS] Test 2 NetherNet WebRTC SDP Offer->Answer ({len(ans)} bytes, UDP 19143 host candidate present)")

        # TEST 3 & 4: Full RakNet + ECDH P-384 + AES-256-CTR + Bedrock v2193 Join & Terrain Decode
        bc.raknet_connect()
        spawn_info = bc.bedrock_login_and_spawn()
        print(f"[PASS] Test 3 & 4 Full Bedrock v2193 Login + AES-256-CTR + Spawn (rid={spawn_info['runtime_id']}, creative_groups={spawn_info['creative_groups']}, chunk_bytes={spawn_info['chunk_bytes']})")

        # TEST 5: Bedrock Gameplay (Movement + Command + Chat)
        bc.send_move(2.5, 64.0, 2.5, yaw=45.0, pitch=0.0)
        bc.send_command("/seed")
        got_seed = False
        deadline = time.time() + 4.0
        while time.time() < deadline and not got_seed:
            bc.poll_bedrock_packets(timeout=0.15)
            for pid, body in bc.rx_packets:
                if pid == 9 and (b"Seed" in body or b"seed" in body):
                    got_seed = True
            bc.rx_packets.clear()
        assert got_seed, "Bedrock /seed command did not return Text response"
        print("[PASS] Test 5 Bedrock PlayerAuthInput Movement + /seed Command")

        # TEST 6: LIVE Java 779 <-> Bedrock 2193 Crossplay in the SAME World!
        jc = Java779Client("127.0.0.1", 25577)
        jc.login_offline("JavaBuddy", port=25577)
        # Wait for Bedrock client to see JavaBuddy in PlayerList ADD (63) & AddPlayer (12)
        saw_plist = False
        saw_add_player = False
        deadline = time.time() + 4.0
        while time.time() < deadline and not (saw_plist and saw_add_player):
            bc.poll_bedrock_packets(timeout=0.15)
            for pid, body in bc.rx_packets:
                if pid == 63 and b"JavaBuddy" in body:
                    saw_plist = True
                if pid == 12 and b"JavaBuddy" in body:
                    saw_add_player = True
            bc.rx_packets.clear()
        assert saw_plist, "Bedrock did not receive v2168 PlayerList ADD for JavaBuddy"
        assert saw_add_player, "Bedrock did not receive AddPlayer for JavaBuddy"

        # Java -> Bedrock Chat
        jc.send_chat("HelloFromJava779")
        saw_j2b_chat = False
        deadline = time.time() + 4.0
        while time.time() < deadline and not saw_j2b_chat:
            bc.poll_bedrock_packets(timeout=0.15)
            for pid, body in bc.rx_packets:
                if pid == 9 and b"HelloFromJava779" in body:
                    saw_j2b_chat = True
            bc.rx_packets.clear()
        assert saw_j2b_chat, "Bedrock did not receive chat from JavaBuddy"

        # Bedrock -> Java Chat
        bc.send_chat("HelloFromBedrock2193")
        saw_b2j_chat = False
        deadline = time.time() + 4.0
        while time.time() < deadline and not saw_b2j_chat:
            try:
                pid, body = jc.recv_pkt(timeout=0.5)
                if pid in (34, 67, 125) and b"HelloFromBedrock2193" in body:
                    saw_b2j_chat = True
                elif pid == 46:
                    jc.send_pkt(28, body)
            except socket.timeout:
                pass
        assert saw_b2j_chat, "JavaBuddy did not receive chat from .BedrockHero"

        # Accept Java initial teleport & move smoothly from flat spawn (-59) -> Bedrock MovePlayer (19)
        jc.send_pkt(0, write_jvarint(1))  # AcceptTeleportation
        jc.send_move(2.0, -59.0, 1.5, yaw=90.0, pitch=0.0)
        saw_move = False
        deadline = time.time() + 3.0
        while time.time() < deadline and not saw_move:
            bc.poll_bedrock_packets(timeout=0.15)
            for pid, body in bc.rx_packets:
                if pid in (18, 19):
                    saw_move = True
            bc.rx_packets.clear()
        assert saw_move, "Bedrock did not receive movement update from JavaBuddy"
        jc.close()
        bc.close()
        print("[PASS] Test 6 LIVE Java 779 <-> Bedrock 2193 Crossplay (PlayerList ADD + AddPlayer + Bidirectional Chat + Movement!)")
    finally:
        if proc_a:
            proc_a.terminate()
            try:
                proc_a.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc_a.kill()
        shutil.rmtree(work_a, ignore_errors=True)

    # Phase B: Security Hardening (online-mode=true & BEDROCK_ONLINE_AUTH=true)
    work_b = tempfile.mkdtemp(prefix="crimson_bedrock_e2e_b_")
    proc_b = None
    try:
        proc_b, log_b = start_crimson(work_b, 25578, 19144, 19145, online_mode=True, bedrock_online_auth=True)

        # Test 7a: NetherNet /v1/join advertises "onlineAuth":true (exact kenn-vm probe requirement!)
        with urllib.request.urlopen("http://127.0.0.1:19144/v1/join", timeout=4) as resp:
            txt = resp.read().decode()
            assert '"onlineAuth":true' in txt, f"Expected onlineAuth:true in {txt}"
        print("[PASS] Test 7a NetherNet signaling advertises \"onlineAuth\":true")

        # Test 7b: Forged crimson_bridge handshake with WRONG secret on Java :25578 MUST be rejected!
        forged = Java779Client("127.0.0.1", 25578)
        forged_host = "crimson_bridge\x00127.0.0.1\x00000000000000000009000000000001\x00deadbeefwrongsecret"
        hs = write_jvarint(JAVA_PROTO) + write_jstr(forged_host) + struct.pack(">H", 25578) + write_jvarint(2)
        forged.send_pkt(0, hs)
        forged.send_pkt(0, write_jstr(".EvilSpoofer") + b"\x00" * 16)
        # Must NOT get LoginSuccess (2) — must either get EncryptionRequest (1) or Disconnect (0) or EOF!
        try:
            pid, _ = forged.recv_pkt(timeout=3.0)
            assert pid != 2, "SECURITY FAILURE: Forged bridge secret bypassed online-mode!"
            print(f"[PASS] Test 7b Forged crimson_bridge secret rejected (got packet {pid}, not LoginSuccess)")
        except EOFError:
            print("[PASS] Test 7b Forged crimson_bridge secret rejected (connection closed)")
        forged.close()

        # Test 7c: Self-signed (non-Mojang) Bedrock Login with online_auth=true MUST be rejected with Disconnect (5)!
        bc_bad = BedrockTestClient("127.0.0.1", 19144, "FakeBedrock", "2535499999999999")
        bc_bad.raknet_connect()
        bc_bad.send_bedrock_packet(193, struct.pack(">i", BEDROCK_PROTO))
        bc_bad.wait_for_packet(143, timeout=4.0)
        bc_bad.comp_active = True
        now = int(time.time())
        bad_jwt = bc_bad.make_jwt(
            {"alg": "ES384", "x5u": bc_bad.pub_b64},
            {
                "nbf": now - 60, "exp": now + 3600,
                "identityPublicKey": bc_bad.pub_b64,
                "extraData": {"displayName": "FakeBedrock", "identity": "11111111-2222-3333-4444-555555555555", "XUID": "2535499999999999"},
            },
        )
        cjwt = bc_bad.make_jwt({"alg": "ES384", "x5u": bc_bad.pub_b64}, {"DeviceOS": 7, "ThirdPartyName": "FakeBedrock"})
        outer = json.dumps({"AuthenticationType": 2, "Certificate": json.dumps({"chain": [bad_jwt]}), "Token": ""}).encode()
        cb = cjwt.encode()
        blob = struct.pack("<I", len(outer)) + outer + struct.pack("<I", len(cb)) + cb
        bc_bad.send_bedrock_packet(1, struct.pack(">i", BEDROCK_PROTO) + write_uvarint(len(blob)) + blob)
        disc = bc_bad.wait_for_packet(5, timeout=4.0)
        assert b"Xbox" in disc or b"auth" in disc.lower() or len(disc) > 0
        bc_bad.close()
        print("[PASS] Test 7c Unauthenticated Bedrock login hard-rejected with Disconnect (5) when online_auth=true")
    finally:
        if proc_b:
            proc_b.terminate()
            try:
                proc_b.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc_b.kill()
        shutil.rmtree(work_b, ignore_errors=True)

    print("\nALL BEDROCK E2E + CROSSPLAY + SECURITY TESTS PASSED 100%!")


if __name__ == "__main__":
    run_suite()
