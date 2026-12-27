#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
import json, os, struct
base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
reg = json.load(open(os.path.join(base, "ref/generated/reports/registries.json")))
blocks = json.load(open(os.path.join(base, "ref/generated/reports/blocks.json")))
items = reg["minecraft:item"]["entries"]
# Format:
# [u32 n_items] -> for each: [u16 id, u8 name_len, utf8 short_name (without "minecraft:")]
# [u32 n_blocks] -> for each: [u16 default_state, u8 name_len, utf8 short_name]
out = bytearray()
item_list = []
for name, info in items.items():
    short = name[10:] if name.startswith("minecraft:") else name
    item_list.append((info["protocol_id"], short.encode("utf-8")))
item_list.sort()
out += struct.pack("<I", len(item_list))
for pid, nb in item_list:
    out += struct.pack("<HB", pid, len(nb)) + nb

block_list = []
for name, bdata in blocks.items():
    short = name[10:] if name.startswith("minecraft:") else name
    def_st = next((s["id"] for s in bdata["states"] if s.get("default")), bdata["states"][0]["id"])
    block_list.append((def_st, short.encode("utf-8")))
block_list.sort()
out += struct.pack("<I", len(block_list))
for st, nb in block_list:
    out += struct.pack("<HB", st, len(nb)) + nb

p = os.path.join(base, "data/names.bin")
open(p, "wb").write(out)
print(f"Wrote {p} ({len(out)} B): {len(item_list)} items, {len(block_list)} blocks")
