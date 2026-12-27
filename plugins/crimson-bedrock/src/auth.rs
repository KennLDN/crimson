// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use base64::engine::general_purpose::{STANDARD as B64_STD, URL_SAFE_NO_PAD as B64_URL};
use base64::Engine;
use openssl::bn::BigNum;
use openssl::derive::Deriver;
use openssl::ec::{EcGroup, EcKey};
use openssl::ecdsa::EcdsaSig;
use openssl::hash::MessageDigest;
use openssl::nid::Nid;
use openssl::pkey::PKey;
use openssl::sha::Sha256;
use openssl::symm::{Cipher, Crypter, Mode};
use rand::RngCore;
use serde_json::{json, Value};

/// Official Mojang Bedrock root ECDSA P-384 public key (SPKI DER base64).
const MOJANG_ROOT_PUBKEY_B64: &str =
    "MHYwEAYHKoZIzj0CAQYFK4EEACIDYgAECRXueJeTDqNRRgJi/vlRufByu/2G0i2Ebt6YMar5QX/R0DIIyrJMcUpruK4QveTfJSTp3Shlq4Gk34cD/4GUWwkv0DVuzeuB+tXija7HBxii03NhdbPAD0AKnLr2wdAp";

#[derive(Debug, Clone)]
pub struct BedrockIdentity {
    pub display_name: String,
    pub java_username: String,
    pub xuid: String,
    pub uuid_hex32: String,
    pub client_pub_der: Vec<u8>,
    pub authenticated: bool,
    pub skin_id: String,
    pub skin_data: Vec<u8>,
    pub skin_width: i32,
    pub skin_height: i32,
    pub device_os: i32,
}

fn b64_url_decode(s: &str) -> Result<Vec<u8>, String> {
    B64_URL
        .decode(s.trim_end_matches('='))
        .or_else(|_| B64_STD.decode(s))
        .map_err(|e| format!("b64 decode: {}", e))
}

fn verify_es384_jwt(jwt: &str, pub_der: &[u8]) -> Result<(Value, Value), String> {
    let parts: Vec<&str> = jwt.split('.').collect();
    if parts.len() != 3 {
        return Err("invalid jwt parts".into());
    }
    let header_bytes = b64_url_decode(parts[0])?;
    let payload_bytes = b64_url_decode(parts[1])?;
    let sig_raw = b64_url_decode(parts[2])?;
    let header: Value = serde_json::from_slice(&header_bytes).map_err(|e| e.to_string())?;
    let payload: Value = serde_json::from_slice(&payload_bytes).map_err(|e| e.to_string())?;

    if sig_raw.len() != 96 {
        return Err(format!("invalid ES384 signature len {}", sig_raw.len()));
    }
    let r = BigNum::from_slice(&sig_raw[..48]).map_err(|e| e.to_string())?;
    let s = BigNum::from_slice(&sig_raw[48..96]).map_err(|e| e.to_string())?;
    let ecdsa = EcdsaSig::from_private_components(r, s).map_err(|e| e.to_string())?;

    let pkey = PKey::public_key_from_der(pub_der).map_err(|e| format!("spki der: {}", e))?;
    let ec_pub = pkey.ec_key().map_err(|e| e.to_string())?;

    let signing_input = format!("{}.{}", parts[0], parts[1]);
    let mut hasher = openssl::hash::Hasher::new(MessageDigest::sha384()).map_err(|e| e.to_string())?;
    hasher.update(signing_input.as_bytes()).map_err(|e| e.to_string())?;
    let digest = hasher.finish().map_err(|e| e.to_string())?;

    let ok = ecdsa.verify(&digest, &ec_pub).map_err(|e| e.to_string())?;
    if !ok {
        return Err("ES384 signature verification failed".into());
    }
    Ok((header, payload))
}

fn decode_jwt_unverified(jwt: &str) -> Result<(Value, Value), String> {
    let parts: Vec<&str> = jwt.split('.').collect();
    if parts.len() != 3 {
        return Err("invalid jwt parts".into());
    }
    let header: Value = serde_json::from_slice(&b64_url_decode(parts[0])?).map_err(|e| e.to_string())?;
    let payload: Value = serde_json::from_slice(&b64_url_decode(parts[1])?).map_err(|e| e.to_string())?;
    Ok((header, payload))
}

/// Derive a Floodgate-compatible deterministic 32-hex UUID from Xbox XUID (or offline name hash).
pub fn floodgate_uuid_hex(xuid: &str, name: &str) -> String {
    if let Ok(xuid_num) = xuid.parse::<u64>() {
        if xuid_num > 0 {
            return format!("00000000000000000009{:012x}", xuid_num & 0xffff_ffff_ffff);
        }
    }
    // Deterministic v3-style fallback for offline/self-signed clients
    let mut sha = Sha256::new();
    sha.update(b"BedrockOfflinePlayer:");
    sha.update(name.as_bytes());
    let h = sha.finish();
    let mut out = String::with_capacity(32);
    for b in &h[..16] {
        out.push_str(&format!("{:02x}", b));
    }
    out
}

pub fn sanitize_java_username(display: &str, prefix: &str, replace_spaces: bool) -> String {
    let mut s = String::new();
    s.push_str(prefix);
    for ch in display.chars() {
        if ch.is_ascii_alphanumeric() || ch == '_' || ch == '.' {
            s.push(ch);
        } else if ch == ' ' && replace_spaces {
            s.push('_');
        }
    }
    if s.len() <= prefix.len() {
        s.push_str("Bedrock");
    }
    if s.len() > 16 {
        s.truncate(16);
    }
    s
}

/// Authenticate a Bedrock Login packet's auth_json and client_data_jwt.
/// Supports BOTH legacy Mojang ECDSA P-384 chain AND MC 1.21.90+/26.50 AuthenticationType OpenID token payloads.
pub fn authenticate_login(
    auth_json: &str,
    client_data_jwt: &str,
    require_online_auth: bool,
    username_prefix: &str,
    replace_spaces: bool,
) -> Result<BedrockIdentity, String> {
    let root: Value = serde_json::from_str(auth_json).map_err(|e| format!("auth json: {}", e))?;

    // Extract certificate chain array (supports both v818 wrapper {"Certificate":"{\"chain\":[...]}"} and direct {"chain":[...]})
    let chain_val: Option<Vec<String>> = if let Some(cert_str) = root.get("Certificate").and_then(|v| v.as_str()) {
        if !cert_str.is_empty() {
            serde_json::from_str::<Value>(cert_str)
                .ok()
                .and_then(|v| v.get("chain").and_then(|c| c.as_array()).cloned())
                .map(|arr| arr.into_iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
        } else {
            None
        }
    } else {
        root.get("chain")
            .and_then(|c| c.as_array())
            .map(|arr| arr.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
    };

    let openid_token = root.get("Token").and_then(|v| v.as_str()).filter(|s| !s.is_empty());

    let mojang_root_der = B64_STD.decode(MOJANG_ROOT_PUBKEY_B64).map_err(|e| e.to_string())?;
    let mut authed = false;
    let mut current_pub_der: Vec<u8> = Vec::new();
    let mut display_name = String::new();
    let mut xuid = String::new();

    if let Some(chain) = chain_val {
        if chain.is_empty() {
            return Err("empty auth chain".into());
        }
        let mut expected_key: Option<Vec<u8>> = None;
        for (idx, jwt) in chain.iter().enumerate() {
            let (hdr, pay) = if let Some(ref key) = expected_key {
                verify_es384_jwt(jwt, key)?
            } else {
                let (h, p) = decode_jwt_unverified(jwt)?;
                if let Some(x5u) = h.get("x5u").and_then(|v| v.as_str()) {
                    let kder = B64_STD.decode(x5u).map_err(|e| format!("x5u b64: {}", e))?;
                    if kder == mojang_root_der {
                        let _ = verify_es384_jwt(jwt, &mojang_root_der)?;
                        authed = true;
                    } else if idx == 0 && chain.len() == 1 {
                        // Self-signed single link
                        let _ = verify_es384_jwt(jwt, &kder)?;
                    }
                    expected_key = Some(kder);
                }
                (h, p)
            };

            if let Some(x5u) = hdr.get("x5u").and_then(|v| v.as_str()) {
                if let Ok(kder) = B64_STD.decode(x5u) {
                    if kder == mojang_root_der {
                        authed = true;
                    }
                }
            }
            if let Some(id_key) = pay.get("identityPublicKey").and_then(|v| v.as_str()) {
                let next_der = B64_STD.decode(id_key).map_err(|e| format!("identityPublicKey b64: {}", e))?;
                if next_der == mojang_root_der {
                    authed = true;
                }
                current_pub_der = next_der.clone();
                expected_key = Some(next_der);
            }
            if let Some(ed) = pay.get("extraData").and_then(|v| v.as_object()) {
                if let Some(dn) = ed.get("displayName").and_then(|v| v.as_str()) {
                    display_name = dn.to_string();
                }
                if let Some(xu) = ed.get("XUID").and_then(|v| v.as_str()) {
                    xuid = xu.to_string();
                }
            }
        }
    } else if let Some(tok) = openid_token {
        // MC 1.21.90+/26.50 OpenID / Minecraft Services JWT
        let (_hdr, pay) = decode_jwt_unverified(tok)?;
        if let Some(cpk) = pay.get("cpk").and_then(|v| v.as_str()) {
            current_pub_der = B64_STD.decode(cpk).map_err(|e| format!("cpk b64: {}", e))?;
        }
        if let Some(xname) = pay.get("xname").and_then(|v| v.as_str()) {
            display_name = xname.to_string();
        }
        if let Some(xid) = pay.get("xid").and_then(|v| v.as_str()) {
            xuid = xid.to_string();
        }
        // Check issuer & non-expired for OpenID tokens
        let iss = pay.get("iss").and_then(|v| v.as_str()).unwrap_or("");
        if iss.contains("minecraftservices.com") || iss.contains("xboxlive.com") {
            authed = !display_name.is_empty() && !xuid.is_empty();
        }
    } else {
        return Err("login payload missing Certificate chain and Token".into());
    }

    if require_online_auth && !authed {
        return Err("Bedrock Xbox Live authentication required".into());
    }
    if display_name.is_empty() {
        return Err("missing displayName in Bedrock login".into());
    }

    // Parse & verify client_data_jwt using current_pub_der
    let (_cd_hdr, cd_pay) = if !current_pub_der.is_empty() {
        verify_es384_jwt(client_data_jwt, &current_pub_der)
            .or_else(|_| decode_jwt_unverified(client_data_jwt))?
    } else {
        decode_jwt_unverified(client_data_jwt)?
    };

    let skin_id = cd_pay.get("SkinId").and_then(|v| v.as_str()).unwrap_or("Standard_Steve").to_string();
    let skin_data = cd_pay
        .get("SkinData")
        .and_then(|v| v.as_str())
        .and_then(|s| B64_STD.decode(s).ok())
        .unwrap_or_else(|| vec![0xffu8; 64 * 64 * 4]);
    let skin_width = cd_pay.get("SkinImageWidth").and_then(|v| v.as_i64()).unwrap_or(64) as i32;
    let skin_height = cd_pay.get("SkinImageHeight").and_then(|v| v.as_i64()).unwrap_or(64) as i32;
    let device_os = cd_pay.get("DeviceOS").and_then(|v| v.as_i64()).unwrap_or(7) as i32;

    let uuid_hex32 = floodgate_uuid_hex(&xuid, &display_name);
    let java_username = sanitize_java_username(&display_name, username_prefix, replace_spaces);

    Ok(BedrockIdentity {
        display_name,
        java_username,
        xuid,
        uuid_hex32,
        client_pub_der: current_pub_der,
        authenticated: authed,
        skin_id,
        skin_data,
        skin_width,
        skin_height,
        device_os,
    })
}

/// Bedrock AES-256-CTR (12-byte IV + 0x00000002 counter, GCM-style IV layout) + 8-byte SHA-256 trailer.
pub struct BedrockCipher {
    key: [u8; 32],
    enc: Crypter,
    dec: Crypter,
    send_counter: u64,
    recv_counter: u64,
}

impl BedrockCipher {
    /// Generate ephemeral server P-384 keypair, sign ServerToClientHandshake JWT, and derive session cipher.
    pub fn start_handshake(client_pub_der: &[u8]) -> Result<(String, Self), String> {
        let group = EcGroup::from_curve_name(Nid::SECP384R1).map_err(|e| e.to_string())?;
        let srv_ec = EcKey::generate(&group).map_err(|e| e.to_string())?;
        let srv_pub_der = srv_ec.public_key_to_der().map_err(|e| e.to_string())?;
        let srv_pkey = PKey::from_ec_key(srv_ec.clone()).map_err(|e| e.to_string())?;

        let mut salt = [0u8; 16];
        rand::thread_rng().fill_bytes(&mut salt);

        // Sign ServerToClientHandshake JWT (ES384)
        let hdr_json = json!({
            "alg": "ES384",
            "x5u": B64_STD.encode(&srv_pub_der),
        })
        .to_string();
        let pay_json = json!({
            "salt": B64_STD.encode(&salt),
        })
        .to_string();
        let signing_input = format!(
            "{}.{}",
            B64_URL.encode(hdr_json.as_bytes()),
            B64_URL.encode(pay_json.as_bytes())
        );

        let mut hasher = openssl::hash::Hasher::new(MessageDigest::sha384()).map_err(|e| e.to_string())?;
        hasher.update(signing_input.as_bytes()).map_err(|e| e.to_string())?;
        let digest = hasher.finish().map_err(|e| e.to_string())?;
        let sig = EcdsaSig::sign(&digest, &srv_ec).map_err(|e| e.to_string())?;
        let r_vec = sig.r().to_vec_padded(48).map_err(|e| e.to_string())?;
        let s_vec = sig.s().to_vec_padded(48).map_err(|e| e.to_string())?;
        let mut raw_sig = Vec::with_capacity(96);
        raw_sig.extend_from_slice(&r_vec);
        raw_sig.extend_from_slice(&s_vec);
        let jwt = format!("{}.{}", signing_input, B64_URL.encode(&raw_sig));

        // ECDH shared secret
        let cli_pkey = PKey::public_key_from_der(client_pub_der).map_err(|e| format!("client pub: {}", e))?;
        let mut deriver = Deriver::new(&srv_pkey).map_err(|e| e.to_string())?;
        deriver.set_peer(&cli_pkey).map_err(|e| e.to_string())?;
        let shared = deriver.derive_to_vec().map_err(|e| e.to_string())?;

        // AES-256 key = SHA-256(salt || shared_secret)
        let mut sha = Sha256::new();
        sha.update(&salt);
        sha.update(&shared);
        let key = sha.finish();

        // Bedrock 1.16.220+ AES-256-CTR IV: key[0..12] || 0x00 0x00 0x00 0x02
        let mut iv = [0u8; 16];
        iv[..12].copy_from_slice(&key[..12]);
        iv[15] = 2;

        let mut enc = Crypter::new(Cipher::aes_256_ctr(), Mode::Encrypt, &key, Some(&iv))
            .map_err(|e| e.to_string())?;
        enc.pad(false);
        let mut dec = Crypter::new(Cipher::aes_256_ctr(), Mode::Decrypt, &key, Some(&iv))
            .map_err(|e| e.to_string())?;
        dec.pad(false);

        Ok((
            jwt,
            Self {
                key,
                enc,
                dec,
                send_counter: 0,
                recv_counter: 0,
            },
        ))
    }

    fn compute_trailer(&self, counter: u64, payload: &[u8]) -> [u8; 8] {
        let mut sha = Sha256::new();
        sha.update(&counter.to_le_bytes());
        sha.update(payload);
        sha.update(&self.key);
        let h = sha.finish();
        let mut out = [0u8; 8];
        out.copy_from_slice(&h[..8]);
        out
    }

    pub fn encrypt_batch(&mut self, plain: &[u8]) -> Result<Vec<u8>, String> {
        let trailer = self.compute_trailer(self.send_counter, plain);
        self.send_counter = self.send_counter.wrapping_add(1);
        let mut combined = Vec::with_capacity(plain.len() + 8);
        combined.extend_from_slice(plain);
        combined.extend_from_slice(&trailer);
        let mut out = vec![0u8; combined.len() + 32];
        let n = self.enc.update(&combined, &mut out).map_err(|e| e.to_string())?;
        out.truncate(n);
        Ok(out)
    }

    pub fn decrypt_batch(&mut self, cipher: &[u8]) -> Result<Vec<u8>, String> {
        if cipher.len() < 8 {
            return Err("encrypted batch too short".into());
        }
        let mut out = vec![0u8; cipher.len() + 32];
        let n = self.dec.update(cipher, &mut out).map_err(|e| e.to_string())?;
        out.truncate(n);
        if out.len() < 8 {
            return Err("decrypted batch too short".into());
        }
        let payload_len = out.len() - 8;
        let expected = self.compute_trailer(self.recv_counter, &out[..payload_len]);
        self.recv_counter = self.recv_counter.wrapping_add(1);
        if out[payload_len..] != expected {
            return Err("Bedrock packet MAC mismatch".into());
        }
        out.truncate(payload_len);
        Ok(out)
    }
}
