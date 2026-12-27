// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn

use std::collections::HashMap;
use std::fs;
use std::path::Path;

#[derive(Debug, Clone, Copy)]
pub struct BlockMapEntry {
    pub network_id: i32,
    pub flags: u8, // bit0=waterlogged, bit1=air, bit2=fluid, bit3=block_entity
}

#[derive(Debug, Clone)]
pub struct ItemMapEntry {
    pub runtime_id: i32,
    pub damage: i16,
    pub block_runtime_id: i32,
    pub is_block: bool,
    pub java_name: String,
}

#[derive(Debug, Clone)]
pub struct EntityMapEntry {
    pub bedrock_id: String,
    pub height: f32,
    pub width: f32,
}

#[derive(Debug, Clone, serde::Deserialize)]
pub struct RuntimeItemEntry {
    pub name: String,
    pub id: i16,
    #[serde(default)]
    pub version: i32,
    #[serde(rename = "componentBased", default)]
    pub component_based: bool,
}

#[derive(Debug, Clone)]
pub struct CreativeGroupEntry {
    pub category: u8,
    pub name: String,
    pub icon_runtime_id: i32,
    pub icon_damage: i16,
}

#[derive(Debug, Clone)]
pub struct CreativeItemEntry {
    pub net_id: u32,
    pub runtime_id: i32,
    pub damage: i16,
    pub group_id: u32,
}

pub struct BedrockMappings {
    pub air_network_id: i32,
    pub water_network_id: i32,
    pub stone_network_id: i32,
    pub blocks: Vec<BlockMapEntry>,
    pub rev_blocks: Vec<(i32, u32)>,
    pub items: Vec<ItemMapEntry>,
    pub rev_items: HashMap<(i32, i16), i32>,
    pub rev_items_any: HashMap<i32, i32>,
    pub biomes: Vec<u16>,
    pub entities: Vec<EntityMapEntry>,
    pub sounds: HashMap<String, String>,
    pub particles: HashMap<u32, String>,
    pub runtime_items: Vec<RuntimeItemEntry>,
    pub entity_identifiers_nbt: Vec<u8>,
    pub biome_definitions_raw: Vec<u8>,
    pub creative_groups: Vec<CreativeGroupEntry>,
    pub creative_items: Vec<CreativeItemEntry>,
}

impl BedrockMappings {
    pub fn load(data_dir: &str) -> Result<Self, String> {
        let dir = Path::new(data_dir);
        let bin_path = dir.join("bedrock_mappings.bin");
        let raw = fs::read(&bin_path)
            .map_err(|e| format!("failed to read {}: {}", bin_path.display(), e))?;
        if raw.len() < 24 || &raw[0..4] != b"CRBM" {
            return Err("invalid bedrock_mappings.bin magic".into());
        }
        let mut pos = 4usize;
        let r_u8 = |p: &mut usize| -> Result<u8, String> {
            if *p >= raw.len() { return Err("EOF u8".into()); }
            let v = raw[*p]; *p += 1; Ok(v)
        };
        let r_u16 = |p: &mut usize| -> Result<u16, String> {
            if *p + 2 > raw.len() { return Err("EOF u16".into()); }
            let v = u16::from_le_bytes([raw[*p], raw[*p + 1]]); *p += 2; Ok(v)
        };
        let r_i16 = |p: &mut usize| -> Result<i16, String> {
            Ok(r_u16(p)? as i16)
        };
        let r_u32 = |p: &mut usize| -> Result<u32, String> {
            if *p + 4 > raw.len() { return Err("EOF u32".into()); }
            let v = u32::from_le_bytes(raw[*p..*p + 4].try_into().unwrap()); *p += 4; Ok(v)
        };
        let r_i32 = |p: &mut usize| -> Result<i32, String> {
            Ok(r_u32(p)? as i32)
        };
        let r_f32 = |p: &mut usize| -> Result<f32, String> {
            Ok(f32::from_bits(r_u32(p)?))
        };
        let r_str = |p: &mut usize| -> Result<String, String> {
            let n = r_u16(p)? as usize;
            if *p + n > raw.len() { return Err("EOF str".into()); }
            let s = String::from_utf8_lossy(&raw[*p..*p + n]).to_string();
            *p += n;
            Ok(s)
        };

        let _ver = r_u32(&mut pos)?;
        let n_states = r_u32(&mut pos)? as usize;
        let air_network_id = r_i32(&mut pos)?;
        let water_network_id = r_i32(&mut pos)?;
        let stone_network_id = r_i32(&mut pos)?;

        let mut blocks = Vec::with_capacity(n_states);
        for _ in 0..n_states {
            let network_id = r_i32(&mut pos)?;
            let flags = r_u8(&mut pos)?;
            blocks.push(BlockMapEntry { network_id, flags });
        }
        let n_rev = r_u32(&mut pos)? as usize;
        let mut rev_blocks = Vec::with_capacity(n_rev);
        for _ in 0..n_rev {
            let nid = r_i32(&mut pos)?;
            let sid = r_u32(&mut pos)?;
            rev_blocks.push((nid, sid));
        }

        let n_items = r_u32(&mut pos)? as usize;
        let mut items = Vec::with_capacity(n_items);
        let mut rev_items = HashMap::with_capacity(n_items);
        let mut rev_items_any = HashMap::with_capacity(n_items);
        for iid in 0..n_items {
            let runtime_id = r_i32(&mut pos)?;
            let damage = r_i16(&mut pos)?;
            let block_runtime_id = r_i32(&mut pos)?;
            let flg = r_u8(&mut pos)?;
            let java_name = r_str(&mut pos)?;
            if runtime_id != 0 {
                rev_items.entry((runtime_id, damage)).or_insert(iid as i32);
                rev_items_any.entry(runtime_id).or_insert(iid as i32);
            }
            items.push(ItemMapEntry {
                runtime_id,
                damage,
                block_runtime_id,
                is_block: (flg & 1) != 0,
                java_name,
            });
        }

        let n_biomes = r_u32(&mut pos)? as usize;
        let mut biomes = Vec::with_capacity(n_biomes);
        for _ in 0..n_biomes {
            biomes.push(r_u16(&mut pos)?);
        }

        let n_ents = r_u32(&mut pos)? as usize;
        let mut entities = Vec::with_capacity(n_ents);
        for _ in 0..n_ents {
            let bedrock_id = r_str(&mut pos)?;
            let height = r_f32(&mut pos)?;
            let width = r_f32(&mut pos)?;
            entities.push(EntityMapEntry { bedrock_id, height, width });
        }

        let n_sounds = r_u32(&mut pos)? as usize;
        let mut sounds = HashMap::with_capacity(n_sounds);
        for _ in 0..n_sounds {
            let js = r_str(&mut pos)?;
            let bs = r_str(&mut pos)?;
            sounds.insert(js, bs);
        }

        let n_parts = r_u32(&mut pos)? as usize;
        let mut particles = HashMap::with_capacity(n_parts);
        for _ in 0..n_parts {
            let pid = r_u32(&mut pos)?;
            let bp = r_str(&mut pos)?;
            particles.insert(pid, bp);
        }

        let runtime_items: Vec<RuntimeItemEntry> = fs::read_to_string(dir.join("runtime_items.json"))
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or_default();

        let entity_identifiers_nbt = fs::read(dir.join("entity_identifiers.dat")).unwrap_or_default();
        let biome_definitions_raw = fs::read(dir.join("biome_definitions.dat")).unwrap_or_default();

        // Parse creative_items.json for full Bedrock v2168 CreativeContent!
        let mut name_to_rid: HashMap<String, i32> = HashMap::with_capacity(runtime_items.len());
        for ri in &runtime_items {
            name_to_rid.insert(ri.name.clone(), ri.id as i32);
        }
        let mut creative_groups = Vec::new();
        let mut creative_items = Vec::new();
        if let Ok(cjs) = fs::read_to_string(dir.join("creative_items.json")) {
            if let Ok(val) = serde_json::from_str::<serde_json::Value>(&cjs) {
                if let Some(groups) = val.get("groups").and_then(|v| v.as_array()) {
                    for g in groups {
                        let cat_str = g.get("category").and_then(|v| v.as_str()).unwrap_or("items");
                        let category = match cat_str {
                            "construction" => 1u8,
                            "nature" => 2u8,
                            "equipment" => 3u8,
                            "items" => 4u8,
                            _ => 4u8,
                        };
                        let name = g.get("name").and_then(|v| v.as_str()).unwrap_or("").to_string();
                        let icon_id = g.get("icon").and_then(|v| v.get("id")).and_then(|v| v.as_str()).unwrap_or("");
                        let icon_dmg = g.get("icon").and_then(|v| v.get("damage")).and_then(|v| v.as_i64()).unwrap_or(0) as i16;
                        let icon_rid = name_to_rid.get(icon_id).copied().unwrap_or(0);
                        creative_groups.push(CreativeGroupEntry {
                            category,
                            name,
                            icon_runtime_id: icon_rid,
                            icon_damage: icon_dmg,
                        });
                    }
                }
                if let Some(citems) = val.get("items").and_then(|v| v.as_array()) {
                    let mut nid = 1u32;
                    for it in citems {
                        let id_str = it.get("id").and_then(|v| v.as_str()).unwrap_or("");
                        let Some(&rid) = name_to_rid.get(id_str) else { continue; };
                        if rid == 0 { continue; }
                        let dmg = it.get("damage").and_then(|v| v.as_i64()).unwrap_or(0) as i16;
                        let gid = it.get("groupId").and_then(|v| v.as_u64()).unwrap_or(0) as u32;
                        if (gid as usize) >= creative_groups.len() && !creative_groups.is_empty() { continue; }
                        creative_items.push(CreativeItemEntry {
                            net_id: nid,
                            runtime_id: rid,
                            damage: dmg,
                            group_id: gid,
                        });
                        nid += 1;
                    }
                }
            }
        }

        Ok(Self {
            air_network_id,
            water_network_id,
            stone_network_id,
            blocks,
            rev_blocks,
            items,
            rev_items,
            rev_items_any,
            biomes,
            entities,
            sounds,
            particles,
            runtime_items,
            entity_identifiers_nbt,
            biome_definitions_raw,
            creative_groups,
            creative_items,
        })
    }

    #[inline]
    pub fn block_entry(&self, java_state: u32) -> BlockMapEntry {
        self.blocks.get(java_state as usize).copied().unwrap_or(BlockMapEntry {
            network_id: self.air_network_id,
            flags: 2,
        })
    }

    #[inline]
    pub fn biome_id(&self, java_biome: u32) -> u16 {
        self.biomes.get(java_biome as usize).copied().unwrap_or(1)
    }

    pub fn item_entry(&self, java_item: i32) -> Option<&ItemMapEntry> {
        if java_item <= 0 { return None; }
        self.items.get(java_item as usize)
    }

    pub fn bedrock_item_to_java(&self, runtime_id: i32, damage: i16) -> i32 {
        if runtime_id == 0 { return 0; }
        if let Some(&id) = self.rev_items.get(&(runtime_id, damage)) {
            return id;
        }
        self.rev_items_any.get(&runtime_id).copied().unwrap_or(1)
    }

    pub fn entity_entry(&self, java_entity_type: i32) -> Option<&EntityMapEntry> {
        if java_entity_type < 0 { return None; }
        self.entities.get(java_entity_type as usize)
    }
}
