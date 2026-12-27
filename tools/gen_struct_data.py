#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Generate data/struct_data.bin from MC 26.4.1 inner JAR + classic_state_tables.bin + java_facts.json."""
import gzip, json, os, struct, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, "ref", "inner-server-26.4.1.jar")
BLOCKS_PATH = os.path.join(ROOT, "ref", "generated", "reports", "blocks.json")
REG_PATH = os.path.join(ROOT, "ref", "generated", "reports", "registries.json")
FACTS_PATH = os.path.join(ROOT, "ref", "java_facts.json")
CLASSIC_TBL_PATH = os.path.join(ROOT, "data", "classic_state_tables.bin")
OUT_PATH = os.path.join(ROOT, "data", "struct_data.bin")

STRUCT_TYPE_MAP = {
    "minecraft:jigsaw": 0,
    "minecraft:buried_treasure": 1,
    "minecraft:desert_pyramid": 2,
    "minecraft:end_city": 3,
    "minecraft:fortress": 4,
    "minecraft:igloo": 5,
    "minecraft:jungle_temple": 6,
    "minecraft:mineshaft": 7,
    "minecraft:nether_fossil": 8,
    "minecraft:ocean_monument": 9,
    "minecraft:ocean_ruin": 10,
    "minecraft:ruined_portal": 11,
    "minecraft:shipwreck": 12,
    "minecraft:stronghold": 13,
    "minecraft:swamp_hut": 14,
    "minecraft:woodland_mansion": 15,
}

STEP_MAP = {
    "raw_generation": 0, "lakes": 1, "local_modifications": 2,
    "underground_structures": 3, "surface_structures": 4, "strongholds": 5,
    "underground_ores": 6, "underground_decoration": 7, "fluid_springs": 8,
    "vegetal_decoration": 9, "top_layer_modification": 10,
}

TERRAIN_ADAPT_MAP = {
    "none": 0, "bury": 1, "beard_thin": 2, "beard_box": 3, "encapsulate": 4,
}

HM_MAP = {
    "WORLD_SURFACE_WG": 0, "WORLD_SURFACE": 1,
    "OCEAN_FLOOR_WG": 2, "OCEAN_FLOOR": 3,
    "MOTION_BLOCKING": 4, "MOTION_BLOCKING_NO_LEAVES": 5,
}

FMETH_MAP = {
    "default": 0, "legacy_type_1": 1, "legacy_type_2": 2, "legacy_type_3": 3,
}

DIR_ORD = {"down": 0, "up": 1, "north": 2, "south": 3, "west": 4, "east": 5}


def norm_id(s):
    if not s:
        return ""
    return s if ":" in s else "minecraft:" + s


def parse_nbt(data):
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    pos = 0
    def u8():
        nonlocal pos; v = data[pos]; pos += 1; return v
    def i16():
        nonlocal pos; v, = struct.unpack_from(">h", data, pos); pos += 2; return v
    def i32():
        nonlocal pos; v, = struct.unpack_from(">i", data, pos); pos += 4; return v
    def i64():
        nonlocal pos; v, = struct.unpack_from(">q", data, pos); pos += 8; return v
    def f32():
        nonlocal pos; v, = struct.unpack_from(">f", data, pos); pos += 4; return v
    def f64():
        nonlocal pos; v, = struct.unpack_from(">d", data, pos); pos += 8; return v
    def rstr():
        nonlocal pos
        n, = struct.unpack_from(">H", data, pos); pos += 2
        s = data[pos:pos + n].decode("utf-8", errors="replace"); pos += n
        return s
    def rpay(t):
        nonlocal pos
        if t == 1: v = u8(); return v - 256 if v >= 128 else v
        if t == 2: return i16()
        if t == 3: return i32()
        if t == 4: return i64()
        if t == 5: return f32()
        if t == 6: return f64()
        if t == 7: n = i32(); pos += n; return b""
        if t == 8: return rstr()
        if t == 9:
            et = u8(); n = i32()
            return [rpay(et) for _ in range(n)]
        if t == 10:
            d = {}
            while True:
                ct = u8()
                if ct == 0:
                    return d
                nm = rstr()
                d[nm] = rpay(ct)
        if t == 11:
            n = i32(); arr = struct.unpack_from(f">{n}i", data, pos); pos += 4 * n; return list(arr)
        if t == 12:
            n = i32(); pos += 8 * n; return []
        raise ValueError(f"Unknown NBT tag {t}")
    rt = u8()
    assert rt == 10
    _ = rstr()
    return rpay(10)


def load_tags(zf, prefix):
    raw = {}
    for nm in zf.namelist():
        if nm.startswith(prefix) and nm.endswith(".json"):
            tname = nm[len(prefix):-5]
            d = json.loads(zf.read(nm))
            raw[tname] = [v["id"] if isinstance(v, dict) else v for v in d.get("values", [])]
    resolved = {}
    def res(t, seen=None):
        if t in resolved:
            return resolved[t]
        if seen is None:
            seen = set()
        if t in seen:
            return set()
        seen.add(t)
        out = set()
        for v in raw.get(t, []):
            if v.startswith("#"):
                out |= res(v[1:].removeprefix("minecraft:"), seen)
            else:
                out.add(norm_id(v))
        resolved[t] = out
        return out
    for t in raw:
        res(t)
    return resolved


def main():
    reg = json.load(open(REG_PATH))
    blk_entries = reg["minecraft:block"]["entries"]
    blk_id = {k: v["protocol_id"] for k, v in blk_entries.items()}
    n_blocks = len(blk_entries)

    blocks_json = json.load(open(BLOCKS_PATH))
    state_lookup = {}
    default_state = {}
    jigsaw_orient = []
    n_states = 0
    for bnm, binfo in blocks_json.items():
        for st in binfo["states"]:
            sid = st["id"]
            if sid + 1 > n_states:
                n_states = sid + 1
            props = tuple(sorted((str(k), str(v)) for k, v in st.get("properties", {}).items()))
            state_lookup[(bnm, props)] = sid
            if st.get("default"):
                default_state[bnm] = sid
    jigsaw_orient = [255] * n_states
    if "minecraft:jigsaw" in blocks_json:
        for st in blocks_json["minecraft:jigsaw"]["states"]:
            ori = st.get("properties", {}).get("orientation", "")
            if "_" in ori:
                f_s, t_s = ori.split("_", 1)
                jigsaw_orient[st["id"]] = DIR_ORD[f_s] | (DIR_ORD[t_s] << 3)

    def lookup_state_str(s):
        if not s:
            return 0
        s = s.strip()
        if "[" in s and s.endswith("]"):
            bnm, rest = s.split("[", 1)
            bnm = norm_id(bnm)
            props = {}
            for kv in rest[:-1].split(","):
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    props[k.strip()] = v.strip()
            # merge with default state properties
            binfo = blocks_json.get(bnm)
            if not binfo:
                return 0
            def_props = {}
            for st in binfo["states"]:
                if st.get("default"):
                    def_props = dict(st.get("properties", {}))
                    break
            def_props.update(props)
            key = (bnm, tuple(sorted((str(k), str(v)) for k, v in def_props.items())))
            return state_lookup.get(key, default_state.get(bnm, 0))
        bnm = norm_id(s)
        return default_state.get(bnm, 0)

    def lookup_state_dict(d):
        if isinstance(d, str):
            return default_state.get(norm_id(d), 0)
        if not isinstance(d, dict):
            return 0
        bnm = norm_id(d.get("Name") or d.get("id") or "minecraft:air")
        props = d.get("Properties") or d.get("properties") or {}
        if not props:
            return default_state.get(bnm, 0)
        binfo = blocks_json.get(bnm)
        if not binfo:
            return 0
        def_props = {}
        for st in binfo["states"]:
            if st.get("default"):
                def_props = dict(st.get("properties", {}))
                break
        for k, v in props.items():
            def_props[k] = str(v).lower() if isinstance(v, bool) else str(v)
        key = (bnm, tuple(sorted((str(k), str(v)) for k, v in def_props.items())))
        return state_lookup.get(key, default_state.get(bnm, 0))

    # Read rot, mir, waterlog, state_to_block from data/classic_state_tables.bin
    cb = open(CLASSIC_TBL_PATH, "rb").read()
    c_cnt, = struct.unpack_from("<i", cb, 0)
    assert c_cnt == n_states
    rot_state = []
    mir_state = []
    waterlog_state = []
    state_to_block = []
    for s in range(n_states):
        o = 4 + s * 37
        rot_state.extend(struct.unpack_from("<4H", cb, o))
        mir_state.extend(struct.unpack_from("<3H", cb, o + 8))
        wl, bid = struct.unpack_from("<2H", cb, o + 14)
        fl, = struct.unpack_from("<I", cb, o + 30)
        waterlog_state.append(wl if (fl & (1 << 7)) else 65535)
        state_to_block.append(bid)

    facts = json.load(open(FACTS_PATH))
    sf_raw = facts["state_flags"]
    # bit0:fluidSrc, bit1:waterSrc, bit2:liqCont, bit3:jigsaw, bit4:structBlk, bit5:air, bit6:waterlogged
    state_flags = []
    for s in range(n_states):
        f = sf_raw[s] & 0x3F
        # check waterlogged=true
        if waterlog_state[s] == s and waterlog_state[s] != 65535:
            f |= 64
        state_flags.append(f)

    zf = zipfile.ZipFile(JAR_PATH)
    biomes = sorted(
        "minecraft:" + n[len("data/minecraft/worldgen/biome/"):-5]
        for n in zf.namelist()
        if n.startswith("data/minecraft/worldgen/biome/") and n.endswith(".json")
    )
    biome_id = {b: i for i, b in enumerate(biomes)}
    biome_tags = load_tags(zf, "data/minecraft/tags/worldgen/biome/")
    block_tags = load_tags(zf, "data/minecraft/tags/block/")

    placed_feats = sorted(
        "minecraft:" + n[len("data/minecraft/worldgen/placed_feature/"):-5]
        for n in zf.namelist()
        if n.startswith("data/minecraft/worldgen/placed_feature/") and n.endswith(".json")
    )
    placed_feat_id = {k: i for i, k in enumerate(placed_feats)}

    def resolve_biome_set(spec):
        if isinstance(spec, str):
            if spec.startswith("#"):
                return biome_tags.get(spec[1:].removeprefix("minecraft:"), set())
            return {norm_id(spec)}
        if isinstance(spec, list):
            out = set()
            for x in spec:
                out |= resolve_biome_set(x)
            return out
        return set()

    def biome_mask_128(bset):
        m = 0
        for b in bset:
            if b in biome_id:
                m |= (1 << biome_id[b])
        return m

    # String pool (`names`)
    names = ["minecraft:empty"]
    name_map = {"minecraft:empty": 0}
    def intern_name(s):
        if not s:
            return 0
        if s not in name_map:
            name_map[s] = len(names)
            names.append(s)
        return name_map[s]

    # Block tags referenced by processors
    tag_words = (n_blocks + 63) // 64
    tag_names_used = []
    tag_map = {}
    tag_bits = []
    def intern_block_tag(tname):
        t = tname.removeprefix("#").removeprefix("minecraft:")
        if t in tag_map:
            return tag_map[t]
        tid = len(tag_names_used)
        tag_map[t] = tid
        tag_names_used.append(t)
        words = [0] * tag_words
        for bnm in block_tags.get(t, set()):
            if bnm in blk_id:
                bid = blk_id[bnm]
                words[bid >> 6] |= (1 << (bid & 63))
        tag_bits.extend(words)
        return tid

    pool_i32 = []

    # 1. Structure sets & structures names
    set_files = sorted(
        n for n in zf.namelist()
        if n.startswith("data/minecraft/worldgen/structure_set/") and n.endswith(".json")
    )
    set_names = ["minecraft:" + n[len("data/minecraft/worldgen/structure_set/"):-5] for n in set_files]
    set_id_map = {k: i for i, k in enumerate(set_names)}

    struct_files = sorted(
        n for n in zf.namelist()
        if n.startswith("data/minecraft/worldgen/structure/") and n.endswith(".json")
    )
    struct_names = ["minecraft:" + n[len("data/minecraft/worldgen/structure/"):-5] for n in struct_files]
    struct_id_map = {k: i for i, k in enumerate(struct_names)}

    pool_files = sorted(
        n for n in zf.namelist()
        if n.startswith("data/minecraft/worldgen/template_pool/") and n.endswith(".json")
    )
    pool_names = ["minecraft:" + n[len("data/minecraft/worldgen/template_pool/"):-5] for n in pool_files]
    pool_id_map = {k: i for i, k in enumerate(pool_names)}

    # 2. Processor lists
    proc_files = sorted(
        n for n in zf.namelist()
        if n.startswith("data/minecraft/worldgen/processor_list/") and n.endswith(".json")
    )
    proc_names = ["minecraft:" + n[len("data/minecraft/worldgen/processor_list/"):-5] for n in proc_files]
    proc_id_map = {k: i for i, k in enumerate(proc_names)}

    def encode_rule_test(rt):
        if not rt:
            return (0, 0, 0)
        pt = norm_id(rt.get("predicate_type", ""))
        if pt == "minecraft:always_true":
            return (0, 0, 0)
        if pt == "minecraft:block_match":
            return (1, blk_id.get(norm_id(rt.get("block", "")), 0), 0)
        if pt == "minecraft:blockstate_match":
            return (2, lookup_state_dict(rt.get("block_state", {})), 0)
        if pt == "minecraft:random_block_match":
            pb = struct.unpack("<i", struct.pack("<f", float(rt.get("probability", 1.0))))[0]
            return (3, blk_id.get(norm_id(rt.get("block", "")), 0), pb)
        if pt == "minecraft:tag_match":
            return (4, intern_block_tag(rt.get("tag", "")), 0)
        if pt == "minecraft:random_blockstate_match":
            pb = struct.unpack("<i", struct.pack("<f", float(rt.get("probability", 1.0))))[0]
            return (2, lookup_state_dict(rt.get("block_state", {})), pb)
        return (0, 0, 0)

    def encode_pos_test(pt_obj):
        if not pt_obj:
            return (0, 0, 0, 0, 0, 0)
        pt = norm_id(pt_obj.get("predicate_type", ""))
        if pt == "minecraft:axis_aligned_linear_pos":
            min_ch = struct.unpack("<i", struct.pack("<f", float(pt_obj.get("min_chance", 0.0))))[0]
            max_ch = struct.unpack("<i", struct.pack("<f", float(pt_obj.get("max_chance", 1.0))))[0]
            min_d = int(pt_obj.get("min_dist", 0))
            max_d = int(pt_obj.get("max_dist", 0))
            ax = {"x": 0, "y": 1, "z": 2}.get(pt_obj.get("axis", "y"), 1)
            return (1, min_ch, max_ch, min_d, max_d, ax)
        return (0, 0, 0, 0, 0, 0)

    def encode_single_processor(p):
        pt = norm_id(p.get("processor_type", ""))
        if pt == "minecraft:rule":
            rules = p.get("rules", [])
            off = len(pool_i32)
            pool_i32.append(0)
            pool_i32.append(len(rules))
            for r in rules:
                ik, ia, ib = encode_rule_test(r.get("input_predicate"))
                lk, la, lb = encode_rule_test(r.get("location_predicate"))
                pk, pa, pb, pc, pd, pe = encode_pos_test(r.get("position_predicate"))
                osid = lookup_state_dict(r.get("output_state", {}))
                bm = r.get("block_entity_modifier")
                has_loot = 1 if (isinstance(bm, dict) and norm_id(bm.get("type", "")) == "minecraft:append_loot") else 0
                pool_i32.extend([ik, ia, ib, lk, la, lb, pk, pa, pb, pc, pd, pe, osid, has_loot])
            return off
        if pt == "minecraft:block_rot":
            tid = intern_block_tag(p["rottable_blocks"]) if isinstance(p.get("rottable_blocks"), str) and p["rottable_blocks"].startswith("#") else -1
            integ = struct.unpack("<i", struct.pack("<f", float(p.get("integrity", 1.0))))[0]
            off = len(pool_i32)
            pool_i32.extend([1, tid, integ])
            return off
        if pt == "minecraft:protected_blocks":
            tid = intern_block_tag(p.get("value", "#minecraft:features_cannot_replace"))
            off = len(pool_i32)
            pool_i32.extend([2, tid])
            return off
        if pt == "minecraft:capped":
            del_off = encode_single_processor(p.get("delegate", {}))
            lim = p.get("limit", 0)
            if isinstance(lim, int):
                lk, la, lb = 0, lim, lim
            elif isinstance(lim, dict):
                lt = norm_id(lim.get("type", "minecraft:constant"))
                if lt == "minecraft:uniform":
                    lk, la, lb = 1, int(lim.get("min_inclusive", 0)), int(lim.get("max_inclusive", 0))
                else:
                    v = int(lim.get("value", 0))
                    lk, la, lb = 0, v, v
            else:
                lk, la, lb = 0, 0, 0
            off = len(pool_i32)
            pool_i32.extend([3, lk, la, lb, del_off])
            return off
        return -1

    proc_lists = []
    inline_proc_cache = {}

    def add_proc_list_objs(plist):
        offs = []
        for p in plist:
            po = encode_single_processor(p)
            if po >= 0:
                offs.append(po)
        lo = len(pool_i32)
        pool_i32.extend(offs)
        idx = len(proc_lists)
        proc_lists.append((lo, len(offs)))
        return idx

    for fn in proc_files:
        d = json.loads(zf.read(fn))
        add_proc_list_objs(d.get("processors", []))

    def resolve_proc_list(spec):
        if isinstance(spec, str):
            return proc_id_map.get(norm_id(spec), proc_id_map.get("minecraft:empty", 0))
        if isinstance(spec, dict):
            key = json.dumps(spec, sort_keys=True)
            if key not in inline_proc_cache:
                inline_proc_cache[key] = add_proc_list_objs(spec.get("processors", []))
            return inline_proc_cache[key]
        return proc_id_map.get("minecraft:empty", 0)

    # 3. NBT templates (lazy interned on reference, sorted or as encountered)
    tmpls = []
    tmpl_map = {}
    tmpl_blocks = []
    tmpl_jigsaws = []

    def intern_template(loc):
        loc = norm_id(loc)
        if loc in tmpl_map:
            return tmpl_map[loc]
        tid = len(tmpls)
        tmpl_map[loc] = tid
        nm_id = intern_name(loc)
        nbt_path = "data/minecraft/structure/" + loc.removeprefix("minecraft:") + ".nbt"
        if nbt_path not in zf.namelist():
            tmpls.append((0, 0, 0, 0, 0, nm_id))
            return tid
        nbt = parse_nbt(zf.read(nbt_path))
        sz = nbt.get("size", [0, 0, 0])
        sx, sy, szz = int(sz[0]), int(sz[1]), int(sz[2])
        raw_pals = nbt.get("palettes")
        if raw_pals is None:
            raw_pals = [nbt.get("palette", [])]
        raw_blocks = nbt.get("blocks", [])

        pal_meta = []
        for pal in raw_pals:
            pal_sids = [lookup_state_dict(e) for e in pal]
            blk_off = len(tmpl_blocks)
            jig_off = len(tmpl_jigsaws)
            for b in raw_blocks:
                pos = b["pos"]
                rx, ry, rz = int(pos[0]), int(pos[1]), int(pos[2])
                sid = pal_sids[int(b["state"])]
                bnbt = b.get("nbt")
                has_nbt = 1 if bnbt is not None else 0
                fsid = 65534
                if (state_flags[sid] & 8) != 0 and isinstance(bnbt, dict):
                    fs_str = bnbt.get("final_state", "minecraft:air")
                    if norm_id(fs_str) == "minecraft:structure_void":
                        fsid = 65535
                    else:
                        fsid = lookup_state_str(fs_str)
                    joint = 1 if bnbt.get("joint", "aligned") == "aligned" else 0
                    jname = intern_name(norm_id(bnbt.get("name", "minecraft:empty")))
                    jpool_nm = norm_id(bnbt.get("pool", "minecraft:empty"))
                    jpool = pool_id_map.get(jpool_nm, pool_id_map.get("minecraft:empty", 0))
                    jtgt = intern_name(norm_id(bnbt.get("target", "minecraft:empty")))
                    pprio = int(bnbt.get("placement_priority", 0))
                    sprio = int(bnbt.get("selection_priority", 0))
                    tmpl_jigsaws.append((rx, ry, rz, sid, joint, jname, jpool, jtgt, pprio, sprio))
                w0 = (rx & 255) | ((ry & 255) << 8) | ((rz & 255) << 16) | (has_nbt << 24)
                w1 = (sid & 65535) | ((fsid & 65535) << 16)
                # signed i32 pack
                if w0 >= 0x80000000: w0 -= 0x100000000
                if w1 >= 0x80000000: w1 -= 0x100000000
                tmpl_blocks.append((w0, w1))
            pal_meta.append((blk_off, len(tmpl_blocks) - blk_off, jig_off, len(tmpl_jigsaws) - jig_off))
        pal_off = len(pool_i32)
        for pm in pal_meta:
            pool_i32.extend(pm)
        tmpls.append((sx, sy, szz, pal_off, len(pal_meta), nm_id))
        return tid

    # 4. Template pools & elements
    elems = [(0, 0, 0, 0, -1, 1, 0, 0)]  # elem 0 = empty

    def parse_liq_override(v):
        if v == "apply_waterlogging":
            return 0
        if v == "ignore_waterlogging":
            return 1
        return -1

    def compile_element(el):
        et = norm_id(el.get("element_type", ""))
        proj = 1 if el.get("projection", "rigid") == "terrain_matching" else 0
        if et == "minecraft:empty_pool_element":
            return 0
        if et in ("minecraft:single_pool_element", "minecraft:legacy_single_pool_element"):
            kind = 1 if et == "minecraft:single_pool_element" else 2
            loc = norm_id(el.get("location", ""))
            tid = intern_template(loc)
            plid = resolve_proc_list(el.get("processors", "minecraft:empty"))
            ov_liq = parse_liq_override(el.get("override_liquid_settings"))
            tag = "Single" if kind == 1 else "LegacySingle"
            nm_id = intern_name(f"{tag}[Left[{loc}]]")
            eid = len(elems)
            elems.append((kind, proj, tid, plid, ov_liq, 1, nm_id, 0))
            return eid
        if et == "minecraft:feature_pool_element":
            feat = el.get("feature", "")
            fid = placed_feat_id.get(norm_id(feat), 0) if isinstance(feat, str) else 0
            nm_id = intern_name(f"Feature[{feat}]")
            eid = len(elems)
            elems.append((3, proj, fid, 0, -1, 1, nm_id, 0))
            return eid
        if et == "minecraft:list_pool_element":
            subs = [compile_element(sub) for sub in el.get("elements", [])]
            soff = len(pool_i32)
            pool_i32.extend(subs)
            eid = len(elems)
            elems.append((4, proj, soff, len(subs), -1, 1, 0, 0))
            return eid
        return 0

    pools = []
    for fn in pool_files:
        d = json.loads(zf.read(fn))
        fb = pool_id_map.get(norm_id(d.get("fallback", "minecraft:empty")), 0)
        expanded = []
        max_sz = 0
        for ent in d.get("elements", []):
            w = int(ent.get("weight", 1))
            eid = compile_element(ent.get("element", {}))
            if elems[eid][0] in (1, 2):
                tb = tmpls[elems[eid][2]]
                max_sz = max(max_sz, tb[1])
            elif elems[eid][0] == 3:
                max_sz = max(max_sz, 1)
            elif elems[eid][0] == 4:
                soff2, scnt2 = elems[eid][2], elems[eid][3]
                for se in pool_i32[soff2:soff2 + scnt2]:
                    if elems[se][0] in (1, 2):
                        max_sz = max(max_sz, tmpls[elems[se][2]][1])
            for _ in range(w):
                expanded.append(eid)
        poff = len(pool_i32)
        pool_i32.extend(expanded)
        pools.append((fb, poff, len(expanded), max_sz))

    # 5. Structures
    def encode_anchor(a):
        if isinstance(a, dict):
            if "absolute" in a:
                return (0, int(a["absolute"]))
            if "above_bottom" in a:
                return (1, int(a["above_bottom"]))
            if "below_top" in a:
                return (2, int(a["below_top"]))
        return (0, 0)

    def encode_height_provider(hp):
        off = len(pool_i32)
        if not hp or not isinstance(hp, dict):
            pool_i32.extend([0, 0, 0, 0, 0, 0])
            return off
        if "absolute" in hp or "above_bottom" in hp or "below_top" in hp:
            ak, av = encode_anchor(hp)
            pool_i32.extend([0, ak, av, ak, av, 0])
            return off
        ht = norm_id(hp.get("type", "minecraft:constant"))
        if ht == "minecraft:constant":
            ak, av = encode_anchor(hp.get("value", {}))
            pool_i32.extend([0, ak, av, ak, av, 0])
        elif ht == "minecraft:uniform":
            k1, v1 = encode_anchor(hp.get("min_inclusive", {}))
            k2, v2 = encode_anchor(hp.get("max_inclusive", {}))
            pool_i32.extend([1, k1, v1, k2, v2, 0])
        elif ht == "minecraft:biased_to_bottom":
            k1, v1 = encode_anchor(hp.get("min_inclusive", {}))
            k2, v2 = encode_anchor(hp.get("max_inclusive", {}))
            pool_i32.extend([2, k1, v1, k2, v2, int(hp.get("inner", 1))])
        elif ht == "minecraft:very_biased_to_bottom":
            k1, v1 = encode_anchor(hp.get("min_inclusive", {}))
            k2, v2 = encode_anchor(hp.get("max_inclusive", {}))
            pool_i32.extend([3, k1, v1, k2, v2, int(hp.get("inner", 1))])
        elif ht == "minecraft:trapezoid":
            k1, v1 = encode_anchor(hp.get("min_inclusive", {}))
            k2, v2 = encode_anchor(hp.get("max_inclusive", {}))
            pool_i32.extend([4, k1, v1, k2, v2, int(hp.get("plateau", 0))])
        else:
            pool_i32.extend([0, 0, 0, 0, 0, 0])
        return off

    def encode_alias(al):
        at = norm_id(al.get("type", ""))
        if at == "minecraft:direct":
            ap = pool_id_map.get(norm_id(al.get("alias", "")), 0)
            tp = pool_id_map.get(norm_id(al.get("target", "")), 0)
            off = len(pool_i32)
            pool_i32.extend([0, ap, tp])
            return off
        if at == "minecraft:random":
            ap = pool_id_map.get(norm_id(al.get("alias", "")), 0)
            tgts = al.get("targets", [])
            tot_w = sum(int(t.get("weight", 1)) for t in tgts)
            off = len(pool_i32)
            pool_i32.extend([1, ap, len(tgts), tot_w])
            for t in tgts:
                pool_i32.extend([int(t.get("weight", 1)), pool_id_map.get(norm_id(t.get("data", "")), 0)])
            return off
        if at == "minecraft:random_group":
            grps = al.get("groups", [])
            sub_info = []
            tot_w = 0
            for g in grps:
                w = int(g.get("weight", 1))
                tot_w += w
                subs = [encode_alias(x) for x in g.get("data", [])]
                soff = len(pool_i32)
                pool_i32.extend(subs)
                sub_info.append((w, soff, len(subs)))
            off = len(pool_i32)
            pool_i32.extend([2, len(sub_info), tot_w])
            for w, soff, scnt in sub_info:
                pool_i32.extend([w, soff, scnt])
            return off
        return -1

    structs = []
    struct_dims = []
    nether_biomes = {"minecraft:nether_wastes", "minecraft:crimson_forest", "minecraft:warped_forest", "minecraft:soul_sand_valley", "minecraft:basalt_deltas"}
    end_biomes = {"minecraft:the_end", "minecraft:end_highlands", "minecraft:end_midlands", "minecraft:small_end_islands", "minecraft:end_barrens"}

    for fn in struct_files:
        d = json.loads(zf.read(fn))
        stype = STRUCT_TYPE_MAP.get(norm_id(d.get("type", "")), 0)
        bset = resolve_biome_set(d.get("biomes", []))
        bm = biome_mask_128(bset)
        bm_words = [((bm >> (32 * k)) & 0xFFFFFFFF) for k in range(4)]
        bm_words = [w - 0x100000000 if w >= 0x80000000 else w for w in bm_words]
        dmask = 0
        if bset - nether_biomes - end_biomes:
            dmask |= 1
        if bset & nether_biomes:
            dmask |= 2
        if bset & end_biomes:
            dmask |= 4
        struct_dims.append(dmask)

        step = STEP_MAP.get(d.get("step", "surface_structures"), 4)
        ta = TERRAIN_ADAPT_MAP.get(d.get("terrain_adaptation", "none"), 0)
        start_pool = pool_id_map.get(norm_id(d.get("start_pool", "")), -1) if d.get("start_pool") else -1
        start_jig = intern_name(norm_id(d["start_jigsaw_name"])) if d.get("start_jigsaw_name") else -1
        max_depth = int(d.get("size", 0))
        sh_off = encode_height_provider(d.get("start_height"))
        exp_hack = 1 if d.get("use_expansion_hack") else 0
        proj_hm = HM_MAP.get(d.get("project_start_to_heightmap", ""), -1)
        md = d.get("max_distance_from_center", 80)
        if isinstance(md, dict):
            max_dh = int(md.get("horizontal", 80))
            max_dv = int(md.get("vertical", max_dh))
        else:
            max_dh = max_dv = int(md)
        aliases = [encode_alias(a) for a in d.get("pool_aliases", [])]
        aliases = [a for a in aliases if a >= 0]
        al_off = len(pool_i32)
        pool_i32.extend(aliases)
        dp = d.get("dimension_padding", 0)
        if isinstance(dp, dict):
            pad_b = int(dp.get("bottom", 0))
            pad_t = int(dp.get("top", 0))
        else:
            pad_b = pad_t = int(dp)
        liq = 1 if d.get("liquid_settings") == "ignore_waterlogging" else 0

        structs.append((
            stype, bm_words[0], bm_words[1], bm_words[2], bm_words[3],
            step, ta, start_pool, start_jig, max_depth, sh_off, exp_hack,
            proj_hm, max_dh, max_dv, al_off, len(aliases), pad_b, pad_t, liq,
        ))

    # 6. Structure sets
    sets = []
    sh_pref_mask = 0
    for fn in set_files:
        d = json.loads(zf.read(fn))
        pl = d.get("placement", {})
        pt = norm_id(pl.get("type", "minecraft:random_spread"))
        if pt == "minecraft:concentric_rings":
            pkind = 1
            p1 = int(pl.get("distance", 32))
            p2 = int(pl.get("spread", 3))
            p3 = int(pl.get("count", 128))
            sh_pref_mask = biome_mask_128(resolve_biome_set(pl.get("preferred_biomes", [])))
        else:
            pkind = 0
            p1 = int(pl.get("spacing", 1))
            p2 = int(pl.get("separation", 0))
            p3 = 1 if pl.get("spread_type") == "triangular" else 0
        salt = int(pl.get("salt", 0))
        freq = struct.unpack("<i", struct.pack("<f", float(pl.get("frequency", 1.0))))[0]
        fmeth = FMETH_MAP.get(pl.get("frequency_reduction_method", "default"), 0)
        ez = pl.get("exclusion_zone")
        if isinstance(ez, dict):
            excl_set = set_id_map.get(norm_id(ez.get("other_set", "")), -1)
            excl_cnt = int(ez.get("chunk_count", 0))
        else:
            excl_set, excl_cnt = -1, 0

        ents = d.get("structures", [])
        ent_off = len(pool_i32)
        dmask = 0
        for e in ents:
            sid = struct_id_map[norm_id(e["structure"])]
            w = int(e.get("weight", 1))
            pool_i32.extend([sid, w])
            dmask |= struct_dims[sid]
        sets.append((pkind, p1, p2, p3, salt, freq, fmeth, excl_set, excl_cnt, ent_off, len(ents), dmask))

    # Serialize binary
    out = bytearray()
    sh_lo = sh_pref_mask & 0xFFFFFFFFFFFFFFFF
    sh_hi = (sh_pref_mask >> 64) & 0xFFFFFFFFFFFFFFFF
    out += struct.pack(
        "<14IQQ",
        0x53545231, 1,
        n_states, n_blocks, len(sets), len(structs), len(pools), len(elems),
        len(proc_lists), len(tmpls), len(tmpl_blocks), len(tmpl_jigsaws),
        len(tag_names_used), len(pool_i32),
        sh_lo, sh_hi,
    )
    out += struct.pack(f"<{len(rot_state)}H", *rot_state)
    out += struct.pack(f"<{len(mir_state)}H", *mir_state)
    out += struct.pack(f"<{len(waterlog_state)}H", *waterlog_state)
    out += bytes(state_flags)
    out += bytes(jigsaw_orient)
    out += struct.pack(f"<{len(state_to_block)}H", *state_to_block)

    for r in sets: out += struct.pack("<12i", *r)
    for r in structs: out += struct.pack("<20i", *r)
    for r in pools: out += struct.pack("<4i", *r)
    for r in elems: out += struct.pack("<8i", *r)
    for r in proc_lists: out += struct.pack("<2i", *r)
    for r in tmpls: out += struct.pack("<6i", *r)
    for r in tmpl_blocks: out += struct.pack("<2i", *r)
    for r in tmpl_jigsaws: out += struct.pack("<10i", *r)
    if tag_bits:
        out += struct.pack(f"<{len(tag_bits)}Q", *tag_bits)
    if pool_i32:
        out += struct.pack(f"<{len(pool_i32)}i", *pool_i32)

    def wr_strs(lst):
        out.extend(struct.pack("<I", len(lst)))
        for s in lst:
            sb = s.encode("utf-8")
            out.extend(struct.pack("<H", len(sb)) + sb)

    wr_strs(set_names)
    wr_strs(struct_names)
    wr_strs(names)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "wb") as f:
        f.write(out)
    print(f"Wrote {OUT_PATH} ({len(out)} B: sets={len(sets)}, structs={len(structs)}, pools={len(pools)}, elems={len(elems)}, procs={len(proc_lists)}, tmpls={len(tmpls)}, tb={len(tmpl_blocks)}, tj={len(tmpl_jigsaws)}, tags={len(tag_names_used)})")


if __name__ == "__main__":
    main()
