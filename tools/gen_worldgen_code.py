#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""AOT-compile MC 26.4.1 density functions and surface rules into Blood source files.

Generates:
  - src/worldgen/wg_density_gen.blood       (namespace crimson.wg_density)
  - src/worldgen/wg_surface_rules_gen.blood (namespace crimson.wg_surface_rules)

Reads ONLY from the user's local ref/inner-server-26.4.1.jar and
ref/generated/reports/blocks.json.
"""

import json
import math
import os
import struct
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JAR_PATH = os.path.join(ROOT, "ref", "inner-server-26.4.1.jar")
BLOCKS_PATH = os.path.join(ROOT, "ref", "generated", "reports", "blocks.json")
OUT_DENSITY = os.path.join(ROOT, "src", "worldgen", "wg_density_gen.blood")
OUT_SURFACE = os.path.join(ROOT, "src", "worldgen", "wg_surface_rules_gen.blood")


def norm_id(s):
    if not isinstance(s, str):
        return ""
    return s if ":" in s else "minecraft:" + s


def f32_lit(v):
    fv = struct.unpack("<f", struct.pack("<f", float(v)))[0]
    s = repr(fv)
    if "." not in s and "e" not in s and "E" not in s:
        s += ".0"
    return s + "f32"


def f64_lit(v):
    fv = float(v)
    if math.isinf(fv) or abs(fv) > 1e300:
        return "1.7976931348623157e308" if fv > 0 else "-1.7976931348623157e308"
    s = repr(fv)
    if "." not in s and "e" not in s and "E" not in s:
        s += ".0"
    return s


def emit_noise_init(var_name, noise_name, noise_json, legacy=False, nether_legacy_seed_off=None, lb_name=None, lb_json=None):
    lines = []
    lines.append(f"    let {var_name} = {{")
    mods = noise_json.get("amplitude_modifiers", [])
    bo = int(noise_json.get("base_octave", 0))
    oc = int(noise_json.get("octave_count", max(1, len(mods))))
    ba = float(noise_json.get("base_amplitude", 0.955388882960065))
    safe = noise_name.split(":")[-1].replace("/", "_")
    if mods:
        lines.append(f"        let mods_{safe}: Vec<f64> = Vec.new()")
        for m in mods:
            lines.append(f"        mods_{safe}.push({f64_lit(m)})")
        mod_expr = f"mods_{safe}"
    else:
        mod_expr = "Vec.new()"

    if nether_legacy_seed_off is not None:
        lines.append(f"        let r = crimson.random.Lcg48Rng.new(seed + {nether_legacy_seed_off}u64)")
        lines.append(f"        crimson.wg_noise.build_legacy_nether_biome_noise(mut r, {bo}, {oc}, {f64_lit(ba)}, {mod_expr})")
    elif lb_name is not None and lb_json is not None:
        lb_bo = int(lb_json.get("base_octave", bo))
        lines.append(f'        let r = pos.named(if is_lb {{ "{lb_name}" }} else {{ "{noise_name}" }})')
        lines.append(f"        crimson.wg_noise.build_normal_noise_xoro(mut r, if is_lb {{ {lb_bo} }} else {{ {bo} }}, {oc}, {f64_lit(ba)}, {mod_expr})")
    else:
        lines.append(f'        let r = pos.named("{noise_name}")')
        fn = "build_normal_noise_legacy" if legacy else "build_normal_noise_xoro"
        lines.append(f"        crimson.wg_noise.{fn}(mut r, {bo}, {oc}, {f64_lit(ba)}, {mod_expr})")
    lines.append("    }")
    return lines


# =============================================================================
# PART 1: DENSITY FUNCTION AOT COMPILER -> src/worldgen/wg_density_gen.blood
# =============================================================================

class DensityCompiler:
    def __init__(self, zf, prefix, state_ty, cache_ty, legacy=False, is_overworld=False, is_nether=False):
        self.zf = zf
        self.prefix = prefix
        self.state_ty = state_ty
        self.cache_ty = cache_ty
        self.legacy = legacy
        self.is_overworld = is_overworld
        self.is_nether = is_nether

        self.named_df = {}
        for n in sorted(zf.namelist()):
            if n.startswith("data/minecraft/worldgen/density_function/") and n.endswith(".json"):
                k = "minecraft:" + n[len("data/minecraft/worldgen/density_function/"):-5]
                self.named_df[k] = json.loads(zf.read(n))

        self.named_noise = {}
        for n in sorted(zf.namelist()):
            if n.startswith("data/minecraft/worldgen/noise/") and n.endswith(".json"):
                k = "minecraft:" + n[len("data/minecraft/worldgen/noise/"):-5]
                self.named_noise[k] = json.loads(zf.read(n))

        self.nodes = []       # list of canonical node tuples
        self.node_map = {}    # canonical tuple -> node_id
        self.noises = []      # list of noise names
        self.noise_map = {}   # noise name -> idx
        self.blended = []     # list of blended noise specs
        self.blended_map = {}
        self.cache_slots = 0
        self.uses_end_islands = False
        self.spline_kinds = {}  # node_id -> ("offset"|"factor"|"jaggedness", [coord_ids])
        self.amp_overrides = {} # node_id -> ("const", amp_val) or ("grad", amp_from, amp_to, amp_fv, amp_tv)
        self.ref_stack = []
        self.named_memo = {}

    def intern_noise(self, nm):
        nm = norm_id(nm)
        if nm not in self.noise_map:
            self.noise_map[nm] = len(self.noises)
            self.noises.append(nm)
        return self.noise_map[nm]

    def intern_blended(self, xzs, ys, xzf, yf, smear):
        key = (float(xzs), float(ys), float(xzf), float(yf), float(smear))
        if key not in self.blended_map:
            self.blended_map[key] = len(self.blended)
            self.blended.append(key)
        return self.blended_map[key]

    def intern_node(self, spec):
        if spec in self.node_map:
            return self.node_map[spec]
        nid = len(self.nodes)
        self.node_map[spec] = nid
        self.nodes.append(spec)
        return nid

    def collect_spline_coords(self, sp, coords, coord_map):
        if not isinstance(sp, dict):
            return
        if "coordinate" in sp:
            cid = self.lower(sp["coordinate"])
            if cid not in coord_map:
                coord_map[cid] = len(coords)
                coords.append(cid)
            for pt in sp.get("points", []):
                self.collect_spline_coords(pt.get("value"), coords, coord_map)

    def lower(self, obj, ref_name=None):
        if isinstance(obj, (int, float)):
            return self.intern_node(("const", f32_lit(obj), float(obj)))
        if isinstance(obj, str):
            nm = norm_id(obj)
            if nm in self.named_memo:
                return self.named_memo[nm]
            if nm not in self.named_df:
                raise ValueError(f"Unknown density_function ref: {nm}")
            self.ref_stack.append(nm)
            res = self.lower(self.named_df[nm], ref_name=nm)
            self.ref_stack.pop()
            self.named_memo[nm] = res
            return res
        if not isinstance(obj, dict):
            return self.intern_node(("const", "0.0f32", 0.0))

        t = norm_id(obj.get("type", ""))
        if t == "minecraft:constant":
            v = float(obj.get("argument", obj.get("value", 0.0)))
            return self.intern_node(("const", f32_lit(v), v))
        if t in ("minecraft:blend_alpha",):
            return self.intern_node(("const", "1.0f32", 1.0))
        if t in ("minecraft:blend_offset", "minecraft:beardifier"):
            return self.intern_node(("const", "0.0f32", 0.0))
        if t == "minecraft:blend_density":
            return self.lower(obj.get("argument", obj.get("input", 0.0)))
        if t == "minecraft:cache":
            inner = self.lower(obj.get("input", obj.get("argument", 0.0)))
            slot = self.cache_slots
            self.cache_slots += 1
            return self.intern_node(("cache", inner, slot))
        if t == "minecraft:slice":
            ax = obj.get("axis", "y")
            coord = int(obj.get("coordinate", 0))
            inner = self.lower(obj.get("input", 0.0))
            return self.intern_node(("slice", ax, coord, inner))
        if t == "minecraft:noise":
            ni = self.intern_noise(obj.get("noise", ""))
            xzs = float(obj.get("xz_scale", 1.0))
            ys = float(obj.get("y_scale", 1.0))
            if "shift_x" in obj or "shift_z" in obj:
                sx_id = self.lower(obj.get("shift_x", 0.0))
                sz_id = self.lower(obj.get("shift_z", 0.0))
                return self.intern_node(("shifted_noise", ni, xzs, ys, sx_id, sz_id))
            return self.intern_node(("noise", ni, xzs, ys))
        if t == "minecraft:shift_a":
            ni = self.intern_noise(obj.get("noise", obj.get("argument", "")))
            return self.intern_node(("shift_a", ni))
        if t == "minecraft:shift_b":
            ni = self.intern_noise(obj.get("noise", obj.get("argument", "")))
            return self.intern_node(("shift_b", ni))
        if t == "minecraft:old_blended_noise":
            bi = self.intern_blended(
                obj.get("xz_scale", 0.25),
                obj.get("y_scale", 0.125),
                obj.get("xz_factor", 80.0),
                obj.get("y_factor", 160.0),
                obj.get("smear_scale_multiplier", 8.0),
            )
            return self.intern_node(("blended", bi))
        if t == "minecraft:end_outer_islands":
            self.uses_end_islands = True
            return self.intern_node(("end_islands",))
        if t == "minecraft:distance_to_point":
            pt = obj.get("point", [0, 0, 0])
            return self.intern_node(("dist_pt", int(pt[0]), int(pt[1]), int(pt[2])))
        if t == "minecraft:gradient":
            ax = obj.get("axis", "y")
            fc = int(obj.get("from_coordinate", 0))
            tc = int(obj.get("to_coordinate", 1))
            fv = float(obj.get("from_value", 0.0))
            tv = float(obj.get("to_value", 1.0))
            return self.intern_node(("gradient", ax, fc, tc, fv, tv))
        if t in ("minecraft:add", "minecraft:sub", "minecraft:mul", "minecraft:div", "minecraft:min", "minecraft:max"):
            op = t.split(":")[-1]
            l = self.lower(obj.get("left", obj.get("argument1", 0.0)))
            r = self.lower(obj.get("right", obj.get("argument2", 0.0)))
            return self.intern_node(("bin", op, l, r))
        if t in ("minecraft:abs", "minecraft:square", "minecraft:cube", "minecraft:negate",
                 "minecraft:half_negative", "minecraft:quarter_negative", "minecraft:squeeze"):
            op = t.split(":")[-1]
            c = self.lower(obj.get("input", obj.get("argument", 0.0)))
            return self.intern_node(("un", op, c))
        if t == "minecraft:clamp":
            c = self.lower(obj.get("input", 0.0))
            mn = float(obj.get("min", 0.0))
            mx = float(obj.get("max", 1.0))
            return self.intern_node(("clamp", c, mn, mx))
        if t == "minecraft:lerp":
            a = self.lower(obj.get("alpha", 0.0))
            f = self.lower(obj.get("first", 0.0))
            s = self.lower(obj.get("second", 0.0))
            # If alpha is constant 1.0 (from blend_alpha), collapse to second!
            if self.nodes[a][0] == "const" and self.nodes[a][2] == 1.0:
                return s
            if self.nodes[a][0] == "const" and self.nodes[a][2] == 0.0:
                return f
            return self.intern_node(("lerp", a, f, s))
        if t == "minecraft:range_choice":
            inp = self.lower(obj.get("input", 0.0))
            mn = float(obj.get("min_inclusive", 0.0))
            mx = float(obj.get("max_exclusive", 0.0))
            wi = self.lower(obj.get("when_in_range", 0.0))
            wo = self.lower(obj.get("when_out_of_range", 0.0))
            return self.intern_node(("range_choice", inp, mn, mx, wi, wo))
        if t == "minecraft:interval_select":
            inp = self.lower(obj.get("input", 0.0))
            th = tuple(float(x) for x in obj.get("thresholds", []))
            fns = tuple(self.lower(f) for f in obj.get("functions", []))
            return self.intern_node(("interval_select", inp, th, fns))
        if t == "minecraft:upscale":
            inp = self.lower(obj.get("input", 0.0))
            x_cfg = obj.get("x")
            y_cfg = obj.get("y")
            z_cfg = obj.get("z")
            cx = int(x_cfg["cell_size"]) if isinstance(x_cfg, dict) else int(obj.get("cell_width", obj.get("x_scale", 4)))
            cy = int(y_cfg["cell_size"]) if isinstance(y_cfg, dict) else int(obj.get("cell_height", obj.get("y_scale", 4)))
            cz = int(z_cfg["cell_size"]) if isinstance(z_cfg, dict) else int(obj.get("cell_depth", obj.get("z_scale", cx)))
            return self.intern_node(("upscale", inp, cx, cy, cz))
        if t == "minecraft:find_top_surface":
            dens = self.lower(obj.get("density", 0.0))
            ub = self.lower(obj.get("upper_bound", 0.0))
            lb = int(obj.get("lower_bound", -64))
            ch = int(obj.get("cell_height", 8))
            return self.intern_node(("find_top", dens, ub, lb, ch))
        if t == "minecraft:spline":
            sp = obj.get("spline", {})
            coords = []
            coord_map = {}
            self.collect_spline_coords(sp, coords, coord_map)
            # Check if this is one of Overworld's 3 terrain splines (delegated to wg_amplified.SplineTable!)
            matched_ref = None
            if self.is_overworld:
                for rnm in reversed(self.ref_stack):
                    if rnm in ("minecraft:overworld/offset", "minecraft:overworld/factor", "minecraft:overworld/jaggedness"):
                        matched_ref = rnm
                        break
            if matched_ref is not None:
                sk = matched_ref.split("/")[-1]
                nid = self.intern_node(("ext_spline", sk, tuple(coords)))
                self.spline_kinds[nid] = (sk, coords)
                return nid
            # Generic spline inline
            sp_key = json.dumps(sp, sort_keys=True)
            return self.intern_node(("spline_inline", tuple(coords), sp_key, json.dumps(sp)))
        raise ValueError(f"Unknown density_function type: {t} in {obj}")

    def tag_amplified_diffs(self, ov_node, am_obj, visited=None):
        """Walk overworld & amplified trees in lockstep to mark the 2 amplified overrides."""
        if visited is None:
            visited = set()
        if isinstance(am_obj, str):
            am_obj = self.named_df.get(norm_id(am_obj), am_obj)
        n = self.nodes[ov_node]
        if (ov_node, id(am_obj)) in visited:
            return
        visited.add((ov_node, id(am_obj)))
        if isinstance(am_obj, (int, float)) and n[0] == "const":
            if abs(float(am_obj) - n[2]) > 1e-7:
                self.amp_overrides[ov_node] = ("const", float(am_obj))
            return
        if not isinstance(am_obj, dict):
            return
        t = norm_id(am_obj.get("type", ""))
        if t == "minecraft:gradient" and n[0] == "gradient":
            fc = int(am_obj.get("from_coordinate", 0))
            tc = int(am_obj.get("to_coordinate", 1))
            fv = float(am_obj.get("from_value", 0.0))
            tv = float(am_obj.get("to_value", 1.0))
            if (fc, tc, fv, tv) != (n[2], n[3], n[4], n[5]):
                self.amp_overrides[ov_node] = ("grad", fc, tc, fv, tv)
            return
        if t == "minecraft:constant" and n[0] == "const":
            v = float(am_obj.get("argument", am_obj.get("value", 0.0)))
            if abs(v - n[2]) > 1e-7:
                self.amp_overrides[ov_node] = ("const", v)
            return
        if t == "minecraft:blend_density":
            self.tag_amplified_diffs(ov_node, am_obj.get("argument", am_obj.get("input", 0.0)), visited)
            return
        if t == "minecraft:lerp" and n[0] != "lerp":
            # collapsed blend_alpha lerp
            self.tag_amplified_diffs(ov_node, am_obj.get("second", 0.0), visited)
            return
        if n[0] == "cache" and t == "minecraft:cache":
            self.tag_amplified_diffs(n[1], am_obj.get("input", am_obj.get("argument", 0.0)), visited)
        elif n[0] == "slice" and t == "minecraft:slice":
            self.tag_amplified_diffs(n[3], am_obj.get("input", 0.0), visited)
        elif n[0] == "upscale" and t == "minecraft:upscale":
            self.tag_amplified_diffs(n[1], am_obj.get("input", 0.0), visited)
        elif n[0] == "find_top" and t == "minecraft:find_top_surface":
            self.tag_amplified_diffs(n[1], am_obj.get("density", 0.0), visited)
            self.tag_amplified_diffs(n[2], am_obj.get("upper_bound", 0.0), visited)
        elif n[0] == "bin":
            self.tag_amplified_diffs(n[2], am_obj.get("left", am_obj.get("argument1", 0.0)), visited)
            self.tag_amplified_diffs(n[3], am_obj.get("right", am_obj.get("argument2", 0.0)), visited)
        elif n[0] == "un":
            self.tag_amplified_diffs(n[2], am_obj.get("input", am_obj.get("argument", 0.0)), visited)
        elif n[0] == "clamp":
            self.tag_amplified_diffs(n[1], am_obj.get("input", 0.0), visited)
        elif n[0] == "lerp" and t == "minecraft:lerp":
            self.tag_amplified_diffs(n[1], am_obj.get("alpha", 0.0), visited)
            self.tag_amplified_diffs(n[2], am_obj.get("first", 0.0), visited)
            self.tag_amplified_diffs(n[3], am_obj.get("second", 0.0), visited)
        elif n[0] == "range_choice" and t == "minecraft:range_choice":
            self.tag_amplified_diffs(n[1], am_obj.get("input", 0.0), visited)
            self.tag_amplified_diffs(n[4], am_obj.get("when_in_range", 0.0), visited)
            self.tag_amplified_diffs(n[5], am_obj.get("when_out_of_range", 0.0), visited)
        elif n[0] == "interval_select" and t == "minecraft:interval_select":
            self.tag_amplified_diffs(n[1], am_obj.get("input", 0.0), visited)
            for c_id, a_fn in zip(n[3], am_obj.get("functions", [])):
                self.tag_amplified_diffs(c_id, a_fn, visited)

    def detect_sparse_noodle(self, nid):
        """Detect min(base, range_choice(upscale(toggle,4,8,4), -1e6, 0.0, 64.0,
           add(upscale(thick,4,8,4), mul(max(abs(upscale(ra,4,8,4)), abs(upscale(rb,4,8,4))), 1.5))))"""
        n = self.nodes[nid]
        if n[0] != "bin" or n[1] != "min":
            return None
        base_id, rc_id = n[2], n[3]
        rc = self.nodes[rc_id]
        if rc[0] != "range_choice":
            return None
        inp_id, rmin, rmax, win_id, wout_id = rc[1], rc[2], rc[3], rc[4], rc[5]
        u_tog = self.nodes[inp_id]
        if u_tog[0] != "upscale" or (u_tog[2], u_tog[3], u_tog[4]) != (4, 8, 4):
            return None
        win = self.nodes[win_id]
        if win[0] != "const" or win[2] < 10.0:
            return None
        addn = self.nodes[wout_id]
        if addn[0] != "bin" or addn[1] != "add":
            return None
        u_th = self.nodes[addn[2]]
        muln = self.nodes[addn[3]]
        if u_th[0] != "upscale" or (u_th[2], u_th[3], u_th[4]) != (4, 8, 4):
            return None
        if muln[0] != "bin" or muln[1] != "mul":
            return None
        maxn = self.nodes[muln[2]]
        multc = self.nodes[muln[3]]
        if maxn[0] != "bin" or maxn[1] != "max" or multc[0] != "const":
            return None
        abs_a = self.nodes[maxn[2]]
        abs_b = self.nodes[maxn[3]]
        if abs_a[0] != "un" or abs_a[1] != "abs" or abs_b[0] != "un" or abs_b[1] != "abs":
            return None
        u_a = self.nodes[abs_a[2]]
        u_b = self.nodes[abs_b[2]]
        if u_a[0] != "upscale" or (u_a[2], u_a[3], u_a[4]) != (4, 8, 4):
            return None
        if u_b[0] != "upscale" or (u_b[2], u_b[3], u_b[4]) != (4, 8, 4):
            return None
        return (base_id, u_tog[1], rmin, rmax, u_th[1], u_a[1], u_b[1], multc[2])

    def emit_all(self, roots):
        p = self.prefix
        st = self.state_ty
        ct = self.cache_ty
        out = []

        # 1. State struct & constructor
        out.append(f"pub struct {st} {{")
        out.append("    pub seed: u64,")
        if self.is_overworld:
            out.append("    pub level_type: u8,")
            out.append("    pub splines: crimson.wg_amplified.SplineTable,")
        for i, nm in enumerate(self.noises):
            out.append(f"    pub n{i}: crimson.wg_noise.NoiseStack, // {nm}")
        for i in range(len(self.blended)):
            out.append(f"    pub b{i}: crimson.wg_noise.BlendedNoise,")
        if self.uses_end_islands:
            out.append("    pub end_islands: crimson.wg_noise.EndIslands,")
        out.append("}")
        out.append("")

        lb_pairs = {
            "minecraft:temperature": "minecraft:temperature_large",
            "minecraft:vegetation": "minecraft:vegetation_large",
            "minecraft:continentalness": "minecraft:continentalness_large",
            "minecraft:erosion": "minecraft:erosion_large",
        }
        if self.is_overworld:
            out.append(f"pub fn {st}.new(seed: u64) -> {st} needs {{ std.sys.Fs }} {{")
            out.append(f"    {st}.new_with_type(seed, LEVEL_NORMAL)")
            out.append("}")
            out.append("")
            out.append(f"pub fn {st}.new_with_type(seed: u64, level_type: u8) -> {st} needs {{ std.sys.Fs }} {{")
            out.append("    let root_rng = crimson.random.XoroshiroRandomSource.new(seed)")
            out.append("    let pos = root_rng.fork_positional()")
            out.append("    let is_lb = level_type == LEVEL_LARGE_BIOMES")
        else:
            out.append(f"pub fn {st}.new(seed: u64) -> {st} {{")
            if self.legacy:
                out.append("    let root_rng = crimson.random.Lcg48Rng.new(seed)")
            else:
                out.append("    let root_rng = crimson.random.XoroshiroRandomSource.new(seed)")
            out.append("    let pos = root_rng.fork_positional()")

        for i, nm in enumerate(self.noises):
            nj = self.named_noise[nm]
            if self.is_nether and nm in ("minecraft:nether/temperature", "minecraft:nether/vegetation"):
                off = 0 if nm.endswith("temperature") else 1
                out.extend(emit_noise_init(f"n{i}", nm, nj, nether_legacy_seed_off=off))
            elif self.is_overworld and nm in lb_pairs:
                lbn = lb_pairs[nm]
                out.extend(emit_noise_init(f"n{i}", nm, nj, lb_name=lbn, lb_json=self.named_noise[lbn]))
            else:
                out.extend(emit_noise_init(f"n{i}", nm, nj, legacy=self.legacy))

        for i, (xzs, ys, xzf, yf, sm) in enumerate(self.blended):
            out.append(f"    let b{i} = {{")
            if self.legacy:
                out.append("        let r = crimson.random.Lcg48Rng.new(seed)")
                out.append(f"        crimson.wg_noise.BlendedNoise.new_legacy(mut r, {f64_lit(xzs)}, {f64_lit(ys)}, {f64_lit(xzf)}, {f64_lit(yf)}, {f64_lit(sm)})")
            else:
                out.append('        let r = pos.named("minecraft:terrain")')
                out.append(f"        crimson.wg_noise.BlendedNoise.new_xoro(mut r, {f64_lit(xzs)}, {f64_lit(ys)}, {f64_lit(xzf)}, {f64_lit(yf)}, {f64_lit(sm)})")
            out.append("    }")

        if self.uses_end_islands:
            out.append("    let end_islands = crimson.wg_noise.EndIslands.new(seed)")

        out.append(f"    {st} {{")
        out.append("        seed: seed,")
        if self.is_overworld:
            out.append("        level_type: level_type,")
            out.append("        splines: crimson.wg_amplified.SplineTable.load(),")
        for i in range(len(self.noises)):
            out.append(f"        n{i}: n{i},")
        for i in range(len(self.blended)):
            out.append(f"        b{i}: b{i},")
        if self.uses_end_islands:
            out.append("        end_islands: end_islands,")
        out.append("    }")
        out.append("}")
        out.append("")

        # 2. Cache struct
        ncache = max(1, self.cache_slots)
        out.append(f"pub struct {ct} {{")
        out.append("    pub slots: Vec<crimson.wg_noise.CacheSlot>,")
        out.append("}")
        out.append(f"pub fn {ct}.new() -> {ct} {{")
        out.append("    let slots: Vec<crimson.wg_noise.CacheSlot> = Vec.new()")
        out.append(f"    for _ in 0..{ncache}u64 {{ slots.push(crimson.wg_noise.CacheSlot.new()) }}")
        out.append(f"    {ct} {{ slots: slots }}")
        out.append("}")
        out.append(f"pub fn {ct}.reset(mut c: {ct}) {{")
        out.append("    for i in 0..c.slots.len() { c.slots[i].reset() }")
        out.append("}")
        out.append("")

        # 3. Emit val & vol for every node
        for nid, n in enumerate(self.nodes):
            kind = n[0]
            out.append(f"priv fn {p}_val_{nid}(st: {st}, mut cache: {ct}, bx: i32, by: i32, bz: i32) -> f32 {{")
            out.extend(self.emit_val_body(nid, n))
            out.append("}")
            out.append(f"priv fn {p}_vol_{nid}(st: {st}, mut cache: {ct}, mut out: Vec<f32>, vol: crimson.wg_noise.DensityVolume) {{")
            out.extend(self.emit_vol_body(nid, n))
            out.append("}")

        # 4. Public entrypoints
        for rname, rnid in roots:
            out.append(f"pub fn {rname}_val(st: {st}, mut cache: {ct}, bx: i32, by: i32, bz: i32) -> f32 {{")
            out.append(f"    {p}_val_{rnid}(st, mut cache, bx, by, bz)")
            out.append("}")
            out.append(f"pub fn {rname}_vol(st: {st}, mut cache: {ct}, mut out: Vec<f32>, vol: crimson.wg_noise.DensityVolume) {{")
            out.append(f"    {p}_vol_{rnid}(st, mut cache, mut out, vol)")
            out.append("}")
        out.append("")
        return out

    def emit_val_body(self, nid, n):
        p = self.prefix
        k = n[0]
        if k == "const":
            if nid in self.amp_overrides and self.amp_overrides[nid][0] == "const":
                av = self.amp_overrides[nid][1]
                return [f"    if st.level_type == LEVEL_AMPLIFIED {{ {f32_lit(av)} }} else {{ {n[1]} }}"]
            return [f"    {n[1]}"]
        if k == "cache":
            inner, slot = n[1], n[2]
            return [
                f"    if cache.slots[{slot}u64].valid {{",
                f"        let idx = cache.slots[{slot}u64].vol.index_of_block(bx, by, bz)",
                f"        if idx >= 0 {{ return cache.slots[{slot}u64].data[idx.to_u64()] }}",
                "    }",
                f"    {p}_val_{inner}(st, mut cache, bx, by, bz)",
            ]
        if k == "slice":
            ax, coord, inner = n[1], n[2], n[3]
            if ax == "y":
                return [f"    {p}_val_{inner}(st, mut cache, bx, {coord}, bz)"]
            if ax == "x":
                return [f"    {p}_val_{inner}(st, mut cache, {coord}, by, bz)"]
            return [f"    {p}_val_{inner}(st, mut cache, bx, by, {coord})"]
        if k == "noise":
            ni, xzs, ys = n[1], n[2], n[3]
            return [f"    st.n{ni}.get(bx.to_f64() * {f64_lit(xzs)}, by.to_f64() * {f64_lit(ys)}, bz.to_f64() * {f64_lit(xzs)})"]
        if k == "shifted_noise":
            ni, xzs, ys, sx_id, sz_id = n[1], n[2], n[3], n[4], n[5]
            return [
                f"    let sx = {p}_val_{sx_id}(st, mut cache, bx, by, bz).to_f64()",
                f"    let sz = {p}_val_{sz_id}(st, mut cache, bx, by, bz).to_f64()",
                f"    st.n{ni}.get(bx.to_f64() * {f64_lit(xzs)} + sx, by.to_f64() * {f64_lit(ys)}, bz.to_f64() * {f64_lit(xzs)} + sz)",
            ]
        if k == "shift_a":
            ni = n[1]
            return [f"    st.n{ni}.get(bx.to_f64() * 0.25, 0.0, bz.to_f64() * 0.25) * 4.0f32"]
        if k == "shift_b":
            ni = n[1]
            return [f"    st.n{ni}.get(bz.to_f64() * 0.25, bx.to_f64() * 0.25, 0.0) * 4.0f32"]
        if k == "blended":
            bi = n[1]
            return [f"    st.b{bi}.sample_value(bx, by, bz)"]
        if k == "end_islands":
            return ["    st.end_islands.sample_value(bx, bz)"]
        if k == "dist_pt":
            px, py, pz = n[1], n[2], n[3]
            return [
                f"    let dx = ({px} - bx).to_f32()",
                f"    let dy = ({py} - by).to_f32()",
                f"    let dz = ({pz} - bz).to_f32()",
                "    std.f32.sqrt(dx * dx + dy * dy + dz * dz)",
            ]
        if k == "gradient":
            ax, fc, tc, fv, tv = n[1], n[2], n[3], n[4], n[5]
            cvar = "by" if ax == "y" else ("bx" if ax == "x" else "bz")
            slope = (tv - fv) / float(tc - fc) if tc != fc else 0.0
            if nid in self.amp_overrides and self.amp_overrides[nid][0] == "grad":
                _, afc, atc, afv, atv = self.amp_overrides[nid]
                aslope = (atv - afv) / float(atc - afc) if atc != afc else 0.0
                return [
                    "    if st.level_type == LEVEL_AMPLIFIED {",
                    f"        let rel = crimson.wg_noise.clamp_i32({cvar}, {afc}, {atc}) - {afc}",
                    f"        return {f32_lit(afv)} + rel.to_f32() * {f32_lit(aslope)}",
                    "    }",
                    f"    let rel = crimson.wg_noise.clamp_i32({cvar}, {fc}, {tc}) - {fc}",
                    f"    {f32_lit(fv)} + rel.to_f32() * {f32_lit(slope)}",
                ]
            return [
                f"    let rel = crimson.wg_noise.clamp_i32({cvar}, {fc}, {tc}) - {fc}",
                f"    {f32_lit(fv)} + rel.to_f32() * {f32_lit(slope)}",
            ]
        if k == "bin":
            op, l, r = n[1], n[2], n[3]
            if op == "add": return [f"    {p}_val_{l}(st, mut cache, bx, by, bz) + {p}_val_{r}(st, mut cache, bx, by, bz)"]
            if op == "sub": return [f"    {p}_val_{l}(st, mut cache, bx, by, bz) - {p}_val_{r}(st, mut cache, bx, by, bz)"]
            if op == "mul": return [f"    {p}_val_{l}(st, mut cache, bx, by, bz) * {p}_val_{r}(st, mut cache, bx, by, bz)"]
            if op == "div": return [f"    {p}_val_{l}(st, mut cache, bx, by, bz) / {p}_val_{r}(st, mut cache, bx, by, bz)"]
            if op == "min": return [f"    crimson.wg_noise.min_f32({p}_val_{l}(st, mut cache, bx, by, bz), {p}_val_{r}(st, mut cache, bx, by, bz))"]
            if op == "max": return [f"    crimson.wg_noise.max_f32({p}_val_{l}(st, mut cache, bx, by, bz), {p}_val_{r}(st, mut cache, bx, by, bz))"]
        if k == "un":
            op, c = n[1], n[2]
            if op == "abs": return [f"    crimson.wg_noise.abs_f32({p}_val_{c}(st, mut cache, bx, by, bz))"]
            if op == "negate": return [f"    -{p}_val_{c}(st, mut cache, bx, by, bz)"]
            if op == "square": return [f"    let v = {p}_val_{c}(st, mut cache, bx, by, bz)", "    v * v"]
            if op == "cube": return [f"    let v = {p}_val_{c}(st, mut cache, bx, by, bz)", "    v * v * v"]
            if op == "half_negative": return [f"    let v = {p}_val_{c}(st, mut cache, bx, by, bz)", "    if v > 0.0f32 { v } else { v * 0.5f32 }"]
            if op == "quarter_negative": return [f"    let v = {p}_val_{c}(st, mut cache, bx, by, bz)", "    if v > 0.0f32 { v } else { v * 0.25f32 }"]
            if op == "squeeze": return [f"    crimson.wg_noise.squeeze_f32({p}_val_{c}(st, mut cache, bx, by, bz))"]
        if k == "clamp":
            c, mn, mx = n[1], n[2], n[3]
            return [f"    crimson.wg_noise.clamp_f32({p}_val_{c}(st, mut cache, bx, by, bz), {f32_lit(mn)}, {f32_lit(mx)})"]
        if k == "lerp":
            a, f, s = n[1], n[2], n[3]
            return [
                f"    let a = {p}_val_{a}(st, mut cache, bx, by, bz)",
                f"    if a == 0.0f32 {{ return {p}_val_{f}(st, mut cache, bx, by, bz) }}",
                f"    if a == 1.0f32 {{ return {p}_val_{s}(st, mut cache, bx, by, bz) }}",
                f"    crimson.wg_noise.lerp_f32(a, {p}_val_{f}(st, mut cache, bx, by, bz), {p}_val_{s}(st, mut cache, bx, by, bz))",
            ]
        if k == "range_choice":
            inp, mn, mx, wi, wo = n[1], n[2], n[3], n[4], n[5]
            return [
                f"    let v = {p}_val_{inp}(st, mut cache, bx, by, bz)",
                f"    if v >= {f32_lit(mn)} && v < {f32_lit(mx)} {{ {p}_val_{wi}(st, mut cache, bx, by, bz) }} else {{ {p}_val_{wo}(st, mut cache, bx, by, bz) }}",
            ]
        if k == "interval_select":
            inp, th, fns = n[1], n[2], n[3]
            ls = [f"    let v = {p}_val_{inp}(st, mut cache, bx, by, bz)"]
            for ti, tv in enumerate(th):
                ls.append(f"    if v < {f32_lit(tv)} {{ return {p}_val_{fns[ti]}(st, mut cache, bx, by, bz) }}")
            ls.append(f"    {p}_val_{fns[-1]}(st, mut cache, bx, by, bz)")
            return ls
        if k == "upscale":
            inp, cx, cy, cz = n[1], n[2], n[3], n[4]
            return [
                f"    let cx = crimson.wg_noise.floor_div(bx, {cx}) * {cx}",
                f"    let cy = crimson.wg_noise.floor_div(by, {cy}) * {cy}",
                f"    let cz = crimson.wg_noise.floor_div(bz, {cz}) * {cz}",
                "    let rx = bx - cx; let ry = by - cy; let rz = bz - cz",
                f"    if rx == 0 && ry == 0 && rz == 0 {{ return {p}_val_{inp}(st, mut cache, cx, cy, cz) }}",
                f"    let s000 = {p}_val_{inp}(st, mut cache, cx, cy, cz)",
                f"    let s001 = if ry == 0 {{ s000 }} else {{ {p}_val_{inp}(st, mut cache, cx, cy + {cy}, cz) }}",
                f"    let s010 = if rz == 0 {{ s000 }} else {{ {p}_val_{inp}(st, mut cache, cx, cy, cz + {cz}) }}",
                f"    let s011 = if rz == 0 {{ s001 }} else if ry == 0 {{ s010 }} else {{ {p}_val_{inp}(st, mut cache, cx, cy + {cy}, cz + {cz}) }}",
                f"    let s100 = if rx == 0 {{ s000 }} else {{ {p}_val_{inp}(st, mut cache, cx + {cx}, cy, cz) }}",
                f"    let s101 = if rx == 0 {{ s001 }} else if ry == 0 {{ s100 }} else {{ {p}_val_{inp}(st, mut cache, cx + {cx}, cy + {cy}, cz) }}",
                f"    let s110 = if rx == 0 {{ s010 }} else if rz == 0 {{ s100 }} else {{ {p}_val_{inp}(st, mut cache, cx + {cx}, cy, cz + {cz}) }}",
                f"    let s111 = if rx == 0 {{ s011 }} else if rz == 0 {{ s101 }} else if ry == 0 {{ s110 }} else {{ {p}_val_{inp}(st, mut cache, cx + {cx}, cy + {cy}, cz + {cz}) }}",
                f"    crimson.wg_noise.upscale_linear_8({cx}, {cy}, {cz}, rx, ry, rz, s000, s001, s010, s011, s100, s101, s110, s111)",
            ]
        if k == "find_top":
            dens, ub, lb, ch = n[1], n[2], n[3], n[4]
            return [
                f"    let ub = {p}_val_{ub}(st, mut cache, bx, 0, bz)",
                f"    let top_y = crimson.wg_noise.floor_f32(ub / {f32_lit(ch)}) * {ch}",
                f"    if top_y <= {lb} {{ return {f32_lit(lb)} }}",
                "    let py = top_y",
                f"    while py >= {lb} {{",
                f"        if {p}_val_{dens}(st, mut cache, bx, py, bz) > 0.0f32 {{ return py.to_f32() }}",
                f"        py -= {ch}",
                "    }",
                f"    {f32_lit(lb)}",
            ]
        if k == "ext_spline":
            sk, coords = n[1], n[2]
            # Order expected by crimson.wg_amplified:
            # eval_offset(splines, is_amp, cont, ero, ridges_folded)
            # eval_factor(splines, is_amp, cont, ero, ridges, ridges_folded)
            # eval_jaggedness(splines, is_amp, cont, ero, ridges, ridges_folded)
            ls = []
            for ci, cid in enumerate(coords):
                ls.append(f"    let c{ci} = {p}_val_{cid}(st, mut cache, bx, by, bz)")
            if sk == "offset":
                ls.append("    crimson.wg_amplified.eval_offset(st.splines, st.level_type == LEVEL_AMPLIFIED, c0, c1, c2)")
            elif sk == "factor":
                ls.append("    crimson.wg_amplified.eval_factor(st.splines, st.level_type == LEVEL_AMPLIFIED, c0, c1, c2, c3)")
            else:
                # In jaggedness.json, coords encounter order is [cont, ero, ridges_folded, ridges], while eval_jaggedness expects (cont, ero, ridges, ridges_folded)
                # Let's check: c2 is ridges_folded if ridges_folded is outer or inner! We check by passing in exact coordinate order!
                ls.append(self.ext_spline_call(sk, coords, "st.level_type == LEVEL_AMPLIFIED", [f"c{i}" for i in range(len(coords))]))
            return ls
        raise ValueError(f"Unhandled val node {n}")

    def ext_spline_call(self, sk, coords, is_amp_expr, vars_list):
        # Resolve exact argument order by checking which coord matches continents/erosion/ridges/ridges_folded
        if sk == "offset":
            return f"    crimson.wg_amplified.eval_offset(st.splines, {is_amp_expr}, {vars_list[0]}, {vars_list[1]}, {vars_list[2]})"
        c_ridges = self.lower("minecraft:overworld/ridges")
        c_folded = self.lower("minecraft:overworld/ridges_folded")
        c_cont = self.lower("minecraft:overworld/continents")
        c_ero = self.lower("minecraft:overworld/erosion")
        idx_map = {cid: vars_list[i] for i, cid in enumerate(coords)}
        vc = idx_map.get(c_cont, vars_list[0])
        ve = idx_map.get(c_ero, vars_list[1])
        vr = idx_map.get(c_ridges, vars_list[2])
        vf = idx_map.get(c_folded, vars_list[3])
        return f"    crimson.wg_amplified.eval_{sk}(st.splines, {is_amp_expr}, {vc}, {ve}, {vr}, {vf})"

    def emit_vol_body(self, nid, n):
        p = self.prefix
        k = n[0]
        # Check sparse noodle fast path on overworld final_density!
        if self.is_overworld and k == "bin" and n[1] == "min":
            sp = self.detect_sparse_noodle(nid)
            if sp is not None:
                base_id, tog_id, rmin, rmax, th_id, a_id, b_id, multv = sp
                return [
                    f"    {p}_vol_{base_id}(st, mut cache, mut out, vol)",
                    "    if vol.step_x == 1 && vol.step_y == 1 && vol.step_z == 1",
                    "        && (vol.min_x & 3) == 0 && (vol.min_y & 7) == 0 && (vol.min_z & 3) == 0",
                    "        && (vol.sx & 3) == 0 && (vol.sy & 7) == 0 && (vol.sz & 3) == 0 {",
                    "        let cv = crimson.wg_noise.compute_upscale_cell_vol(vol, 4, 8, 4)",
                    "        let cbtog: Vec<f32> = Vec.new()",
                    f"        {p}_vol_{tog_id}(st, mut cache, mut cbtog, cv)",
                    "        let ncx = vol.sx / 4; let ncy = vol.sy / 8; let ncz = vol.sz / 4",
                    "        let csz = cv.size()",
                    "        let corner_act: Vec<u8> = Vec.with_capacity(csz)",
                    "        for _ in 0..csz { corner_act.push(0u8) }",
                    "        let any_act = false",
                    "        for cx in 0..ncx {",
                    "            for cz in 0..ncz {",
                    "                let b00 = cv.index(cx, 0, cz); let b10 = cv.index(cx + 1, 0, cz)",
                    "                let b01 = cv.index(cx, 0, cz + 1); let b11 = cv.index(cx + 1, 0, cz + 1)",
                    "                for cy in 0..ncy {",
                    "                    let cyu = cy.to_u64(); let cy1u = (cy + 1).to_u64()",
                    "                    let c000 = cbtog[b00 + cyu]; let c100 = cbtog[b10 + cyu]",
                    "                    let c010 = cbtog[b01 + cyu]; let c110 = cbtog[b11 + cyu]",
                    "                    let c001 = cbtog[b00 + cy1u]; let c101 = cbtog[b10 + cy1u]",
                    "                    let c011 = cbtog[b01 + cy1u]; let c111 = cbtog[b11 + cy1u]",
                    f"                    let all_in = (c000 >= {f32_lit(rmin)} && c000 < {f32_lit(rmax)})",
                    f"                        && (c100 >= {f32_lit(rmin)} && c100 < {f32_lit(rmax)})",
                    f"                        && (c010 >= {f32_lit(rmin)} && c010 < {f32_lit(rmax)})",
                    f"                        && (c110 >= {f32_lit(rmin)} && c110 < {f32_lit(rmax)})",
                    f"                        && (c001 >= {f32_lit(rmin)} && c001 < {f32_lit(rmax)})",
                    f"                        && (c101 >= {f32_lit(rmin)} && c101 < {f32_lit(rmax)})",
                    f"                        && (c011 >= {f32_lit(rmin)} && c011 < {f32_lit(rmax)})",
                    f"                        && (c111 >= {f32_lit(rmin)} && c111 < {f32_lit(rmax)})",
                    "                    if !all_in {",
                    "                        any_act = true",
                    "                        corner_act[b00 + cyu] = 1u8; corner_act[b10 + cyu] = 1u8",
                    "                        corner_act[b01 + cyu] = 1u8; corner_act[b11 + cyu] = 1u8",
                    "                        corner_act[b00 + cy1u] = 1u8; corner_act[b10 + cy1u] = 1u8",
                    "                        corner_act[b01 + cy1u] = 1u8; corner_act[b11 + cy1u] = 1u8",
                    "                    }",
                    "                }",
                    "            }",
                    "        }",
                    "        if !any_act { return }",
                    "        let cbth: Vec<f32> = Vec.with_capacity(csz)",
                    "        let cba: Vec<f32> = Vec.with_capacity(csz)",
                    "        let cbb: Vec<f32> = Vec.with_capacity(csz)",
                    "        for _ in 0..csz { cbth.push(0.0f32); cba.push(0.0f32); cbb.push(0.0f32) }",
                    "        let cidx = 0u64",
                    "        for cx in 0..cv.sx {",
                    "            let bx = cv.block_x(cx)",
                    "            for cz in 0..cv.sz {",
                    "                let bz = cv.block_z(cz)",
                    "                for cy in 0..cv.sy {",
                    "                    if corner_act[cidx] != 0u8 {",
                    "                        let by = cv.block_y(cy)",
                    f"                        cbth[cidx] = {p}_val_{th_id}(st, mut cache, bx, by, bz)",
                    f"                        cba[cidx] = {p}_val_{a_id}(st, mut cache, bx, by, bz)",
                    f"                        cbb[cidx] = {p}_val_{b_id}(st, mut cache, bx, by, bz)",
                    "                    }",
                    "                    cidx += 1u64",
                    "                }",
                    "            }",
                    "        }",
                    "        let inv_y = 0.125f32; let sy_u = vol.sy.to_u64(); let sz_u = vol.sz.to_u64()",
                    "        for cx in 0..ncx {",
                    "            for cz in 0..ncz {",
                    "                let b00 = cv.index(cx, 0, cz); let b10 = cv.index(cx + 1, 0, cz)",
                    "                let b01 = cv.index(cx, 0, cz + 1); let b11 = cv.index(cx + 1, 0, cz + 1)",
                    "                for cy in 0..ncy {",
                    "                    let cyu = cy.to_u64(); let cy1u = (cy + 1).to_u64()",
                    "                    let c000 = cbtog[b00 + cyu]; let c100 = cbtog[b10 + cyu]",
                    "                    let c010 = cbtog[b01 + cyu]; let c110 = cbtog[b11 + cyu]",
                    "                    let c001 = cbtog[b00 + cy1u]; let c101 = cbtog[b10 + cy1u]",
                    "                    let c011 = cbtog[b01 + cy1u]; let c111 = cbtog[b11 + cy1u]",
                    f"                    if (c000 >= {f32_lit(rmin)} && c000 < {f32_lit(rmax)})",
                    f"                        && (c100 >= {f32_lit(rmin)} && c100 < {f32_lit(rmax)})",
                    f"                        && (c010 >= {f32_lit(rmin)} && c010 < {f32_lit(rmax)})",
                    f"                        && (c110 >= {f32_lit(rmin)} && c110 < {f32_lit(rmax)})",
                    f"                        && (c001 >= {f32_lit(rmin)} && c001 < {f32_lit(rmax)})",
                    f"                        && (c101 >= {f32_lit(rmin)} && c101 < {f32_lit(rmax)})",
                    f"                        && (c011 >= {f32_lit(rmin)} && c011 < {f32_lit(rmax)})",
                    f"                        && (c111 >= {f32_lit(rmin)} && c111 < {f32_lit(rmax)}) {{ continue }}",
                    "                    let t000 = cbth[b00 + cyu]; let t100 = cbth[b10 + cyu]; let t010 = cbth[b01 + cyu]; let t110 = cbth[b11 + cyu]",
                    "                    let t001 = cbth[b00 + cy1u]; let t101 = cbth[b10 + cy1u]; let t011 = cbth[b01 + cy1u]; let t111 = cbth[b11 + cy1u]",
                    "                    let a000 = cba[b00 + cyu]; let a100 = cba[b10 + cyu]; let a010 = cba[b01 + cyu]; let a110 = cba[b11 + cyu]",
                    "                    let a001 = cba[b00 + cy1u]; let a101 = cba[b10 + cy1u]; let a011 = cba[b01 + cy1u]; let a111 = cba[b11 + cy1u]",
                    "                    let g000 = cbb[b00 + cyu]; let g100 = cbb[b10 + cyu]; let g010 = cbb[b01 + cyu]; let g110 = cbb[b11 + cyu]",
                    "                    let g001 = cbb[b00 + cy1u]; let g101 = cbb[b10 + cy1u]; let g011 = cbb[b01 + cy1u]; let g111 = cbb[b11 + cy1u]",
                    "                    let ix0 = (cx * 4).to_u64(); let iz0 = (cz * 4).to_u64(); let iy0 = (cy * 8).to_u64()",
                    "                    for rx in 0i32..4i32 {",
                    "                        let ax = rx.to_f32() * 0.25f32; let c1x = 1.0f32 - ax; let ix = ix0 + rx.to_u64()",
                    "                        let cx00 = if rx == 0 { c000 } else { c1x * c000 + ax * c100 }",
                    "                        let cx01 = if rx == 0 { c010 } else { c1x * c010 + ax * c110 }",
                    "                        let cx10 = if rx == 0 { c001 } else { c1x * c001 + ax * c101 }",
                    "                        let cx11 = if rx == 0 { c011 } else { c1x * c011 + ax * c111 }",
                    "                        let tx00 = if rx == 0 { t000 } else { c1x * t000 + ax * t100 }",
                    "                        let tx01 = if rx == 0 { t010 } else { c1x * t010 + ax * t110 }",
                    "                        let tx10 = if rx == 0 { t001 } else { c1x * t001 + ax * t101 }",
                    "                        let tx11 = if rx == 0 { t011 } else { c1x * t011 + ax * t111 }",
                    "                        let ax00 = if rx == 0 { a000 } else { c1x * a000 + ax * a100 }",
                    "                        let ax01 = if rx == 0 { a010 } else { c1x * a010 + ax * a110 }",
                    "                        let ax10 = if rx == 0 { a001 } else { c1x * a001 + ax * a101 }",
                    "                        let ax11 = if rx == 0 { a011 } else { c1x * a011 + ax * a111 }",
                    "                        let gx00 = if rx == 0 { g000 } else { c1x * g000 + ax * g100 }",
                    "                        let gx01 = if rx == 0 { g010 } else { c1x * g010 + ax * g110 }",
                    "                        let gx10 = if rx == 0 { g001 } else { c1x * g001 + ax * g101 }",
                    "                        let gx11 = if rx == 0 { g011 } else { c1x * g011 + ax * g111 }",
                    "                        for rz in 0i32..4i32 {",
                    "                            let az = rz.to_f32() * 0.25f32; let c1z = 1.0f32 - az",
                    "                            let col_idx = (ix * sz_u + (iz0 + rz.to_u64())) * sy_u + iy0",
                    "                            let cv0 = if rz == 0 { cx00 } else { c1z * cx00 + az * cx01 }",
                    "                            let cv1 = if rz == 0 { cx10 } else { c1z * cx10 + az * cx11 }",
                    f"                            if (cv0 >= {f32_lit(rmin)} && cv0 < {f32_lit(rmax)}) && (cv1 >= {f32_lit(rmin)} && cv1 < {f32_lit(rmax)}) {{ continue }}",
                    "                            let tv0 = if rz == 0 { tx00 } else { c1z * tx00 + az * tx01 }",
                    "                            let tv1 = if rz == 0 { tx10 } else { c1z * tx10 + az * tx11 }",
                    "                            let av0 = if rz == 0 { ax00 } else { c1z * ax00 + az * ax01 }",
                    "                            let av1 = if rz == 0 { ax10 } else { c1z * ax10 + az * ax11 }",
                    "                            let gv0 = if rz == 0 { gx00 } else { c1z * gx00 + az * gx01 }",
                    "                            let gv1 = if rz == 0 { gx10 } else { c1z * gx10 + az * gx11 }",
                    "                            let dcv = (cv1 - cv0) * inv_y; let dtv = (tv1 - tv0) * inv_y",
                    "                            let dav = (av1 - av0) * inv_y; let dgv = (gv1 - gv0) * inv_y",
                    "                            for ry in 0i32..8i32 {",
                    "                                let rf = ry.to_f32()",
                    "                                let vt = if ry == 0 { cv0 } else { cv0 + dcv * rf }",
                    f"                                if !(vt >= {f32_lit(rmin)} && vt < {f32_lit(rmax)}) {{",
                    "                                    let vth = if ry == 0 { tv0 } else { tv0 + dtv * rf }",
                    "                                    let va = if ry == 0 { av0 } else { av0 + dav * rf }",
                    "                                    let vb = if ry == 0 { gv0 } else { gv0 + dgv * rf }",
                    f"                                    let r = vth + crimson.wg_noise.max_f32(crimson.wg_noise.abs_f32(va), crimson.wg_noise.abs_f32(vb)) * {f32_lit(multv)}",
                    "                                    let oi = col_idx + ry.to_u64()",
                    "                                    out[oi] = crimson.wg_noise.min_f32(out[oi], r)",
                    "                                }",
                    "                            }",
                    "                        }",
                    "                    }",
                    "                }",
                    "            }",
                    "        }",
                    "        return",
                    "    }",
                    "    let rhs: Vec<f32> = Vec.new()",
                    f"    {p}_vol_{n[3]}(st, mut cache, mut rhs, vol)",
                    "    for i in 0..vol.size() { out[i] = crimson.wg_noise.min_f32(out[i], rhs[i]) }",
                ]

        if k == "const":
            if nid in self.amp_overrides and self.amp_overrides[nid][0] == "const":
                av = self.amp_overrides[nid][1]
                return [f"    crimson.wg_noise.fill_buf(mut out, vol.size(), if st.level_type == LEVEL_AMPLIFIED {{ {f32_lit(av)} }} else {{ {n[1]} }})"]
            return [f"    crimson.wg_noise.fill_buf(mut out, vol.size(), {n[1]})"]
        if k == "cache":
            inner, slot = n[1], n[2]
            return [
                f"    if cache.slots[{slot}u64].valid && cache.slots[{slot}u64].vol.eq(vol) {{",
                f"        crimson.wg_noise.copy_buf(mut out, cache.slots[{slot}u64].data, vol.size())",
                "        return",
                "    }",
                f"    {p}_vol_{inner}(st, mut cache, mut out, vol)",
                f"    cache.slots[{slot}u64].valid = true",
                f"    cache.slots[{slot}u64].vol = vol",
                f"    crimson.wg_noise.copy_buf(mut cache.slots[{slot}u64].data, out, vol.size())",
            ]
        if k == "slice":
            ax, coord, inner = n[1], n[2], n[3]
            if ax == "y":
                return [
                    f"    let v2 = crimson.wg_noise.DensityVolume {{ sx: vol.sx, sy: 1, sz: vol.sz, min_x: vol.min_x, min_y: {coord}, min_z: vol.min_z, step_x: vol.step_x, step_y: 1, step_z: vol.step_z }}",
                    "    let b2: Vec<f32> = Vec.new()",
                    f"    {p}_vol_{inner}(st, mut cache, mut b2, v2)",
                    "    crimson.wg_noise.ensure_len(mut out, vol.size())",
                    "    let ci = 0u64",
                    "    for ix in 0..vol.sx {",
                    "        for iz in 0..vol.sz {",
                    "            let v = b2[ci]",
                    "            let base = vol.index(ix, 0, iz)",
                    "            for y in 0..vol.sy.to_u64() { out[base + y] = v }",
                    "            ci += 1u64",
                    "        }",
                    "    }",
                ]
            return self.emit_vol_fallback(nid)
        if k == "noise":
            ni, xzs, ys = n[1], n[2], n[3]
            return [
                "    crimson.wg_noise.fill_buf(mut out, vol.size(), 0.0f32)",
                f"    st.n{ni}.add_to_volume(mut out, vol, {f64_lit(xzs)}, {f64_lit(ys)}, 1.0f32)",
            ]
        if k == "shifted_noise":
            ni, xzs, ys, sx_id, sz_id = n[1], n[2], n[3], n[4], n[5]
            return [
                "    let n = vol.size()",
                "    crimson.wg_noise.ensure_len(mut out, n)",
                "    let bsx: Vec<f32> = Vec.new()",
                f"    {p}_vol_{sx_id}(st, mut cache, mut bsx, vol)",
                "    let bsz: Vec<f32> = Vec.new()",
                f"    {p}_vol_{sz_id}(st, mut cache, mut bsz, vol)",
                "    let idx = 0u64",
                "    for ix in 0..vol.sx {",
                f"        let bx = vol.block_x(ix).to_f64() * {f64_lit(xzs)}",
                "        for iz in 0..vol.sz {",
                f"            let bz = vol.block_z(iz).to_f64() * {f64_lit(xzs)}",
                "            for iy in 0..vol.sy {",
                f"                let by = vol.block_y(iy).to_f64() * {f64_lit(ys)}",
                f"                out[idx] = st.n{ni}.get(bx + bsx[idx].to_f64(), by, bz + bsz[idx].to_f64())",
                "                idx += 1u64",
                "            }",
                "        }",
                "    }",
            ]
        if k == "shift_a":
            ni = n[1]
            return [
                "    let v2 = crimson.wg_noise.DensityVolume { sx: vol.sx, sy: 1, sz: vol.sz, min_x: vol.min_x, min_y: 0, min_z: vol.min_z, step_x: vol.step_x, step_y: 1, step_z: vol.step_z }",
                "    let b2: Vec<f32> = Vec.new()",
                "    crimson.wg_noise.fill_buf(mut b2, v2.size(), 0.0f32)",
                f"    st.n{ni}.add_to_volume(mut b2, v2, 0.25, 0.0, 4.0f32)",
                "    crimson.wg_noise.ensure_len(mut out, vol.size())",
                "    let ci = 0u64",
                "    for ix in 0..vol.sx { for iz in 0..vol.sz { let v = b2[ci]; let base = vol.index(ix, 0, iz); for y in 0..vol.sy.to_u64() { out[base + y] = v }; ci += 1u64 } }",
            ]
        if k == "shift_b":
            ni = n[1]
            return [
                "    let tv = crimson.wg_noise.DensityVolume { sx: vol.sz, sy: vol.sx, sz: 1, min_x: vol.min_z, min_y: vol.min_x, min_z: 0, step_x: vol.step_z, step_y: vol.step_x, step_z: 1 }",
                "    let tb: Vec<f32> = Vec.new()",
                "    crimson.wg_noise.fill_buf(mut tb, tv.size(), 0.0f32)",
                f"    st.n{ni}.add_to_volume(mut tb, tv, 0.25, 0.25, 4.0f32)",
                "    crimson.wg_noise.ensure_len(mut out, vol.size())",
                "    for ix in 0..vol.sx { for iz in 0..vol.sz { let v = tb[tv.index(iz, ix, 0)]; let base = vol.index(ix, 0, iz); for y in 0..vol.sy.to_u64() { out[base + y] = v } } }",
            ]
        if k == "blended":
            bi = n[1]
            return [f"    st.b{bi}.sample_volume(mut out, vol)"]
        if k == "end_islands":
            return ["    st.end_islands.sample_volume(mut out, vol)"]
        if k == "dist_pt":
            return self.emit_vol_fallback(nid)
        if k == "gradient":
            ax = n[1]
            if ax == "y":
                return [
                    "    crimson.wg_noise.ensure_len(mut out, vol.size())",
                    "    for iy in 0..vol.sy {",
                    f"        let v = {p}_val_{nid}(st, mut cache, 0, vol.block_y(iy), 0)",
                    "        for ix in 0..vol.sx { for iz in 0..vol.sz { out[vol.index(ix, iy, iz)] = v } }",
                    "    }",
                ]
            return self.emit_vol_fallback(nid)
        if k == "bin":
            op, l, r = n[1], n[2], n[3]
            ln, rn = self.nodes[l], self.nodes[r]
            if rn[0] == "const" and r not in self.amp_overrides:
                c = rn[1]
                ls = [f"    {p}_vol_{l}(st, mut cache, mut out, vol)"]
                if op == "add": ls.append(f"    for i in 0..vol.size() {{ out[i] = out[i] + {c} }}")
                elif op == "sub": ls.append(f"    for i in 0..vol.size() {{ out[i] = out[i] - {c} }}")
                elif op == "mul": ls.append(f"    for i in 0..vol.size() {{ out[i] = out[i] * {c} }}")
                elif op == "div": ls.append(f"    for i in 0..vol.size() {{ out[i] = out[i] / {c} }}")
                elif op == "min": ls.append(f"    for i in 0..vol.size() {{ out[i] = crimson.wg_noise.min_f32(out[i], {c}) }}")
                elif op == "max": ls.append(f"    for i in 0..vol.size() {{ out[i] = crimson.wg_noise.max_f32(out[i], {c}) }}")
                return ls
            if ln[0] == "const" and l not in self.amp_overrides:
                c = ln[1]
                ls = [f"    {p}_vol_{r}(st, mut cache, mut out, vol)"]
                if op == "add": ls.append(f"    for i in 0..vol.size() {{ out[i] = {c} + out[i] }}")
                elif op == "sub": ls.append(f"    for i in 0..vol.size() {{ out[i] = {c} - out[i] }}")
                elif op == "mul": ls.append(f"    for i in 0..vol.size() {{ out[i] = {c} * out[i] }}")
                elif op == "div": ls.append(f"    for i in 0..vol.size() {{ out[i] = {c} / out[i] }}")
                elif op == "min": ls.append(f"    for i in 0..vol.size() {{ out[i] = crimson.wg_noise.min_f32({c}, out[i]) }}")
                elif op == "max": ls.append(f"    for i in 0..vol.size() {{ out[i] = crimson.wg_noise.max_f32({c}, out[i]) }}")
                return ls
            ls = [f"    {p}_vol_{l}(st, mut cache, mut out, vol)", "    let rhs: Vec<f32> = Vec.new()", f"    {p}_vol_{r}(st, mut cache, mut rhs, vol)"]
            if op == "add": ls.append("    for i in 0..vol.size() { out[i] = out[i] + rhs[i] }")
            elif op == "sub": ls.append("    for i in 0..vol.size() { out[i] = out[i] - rhs[i] }")
            elif op == "mul": ls.append("    for i in 0..vol.size() { out[i] = out[i] * rhs[i] }")
            elif op == "div": ls.append("    for i in 0..vol.size() { out[i] = out[i] / rhs[i] }")
            elif op == "min": ls.append("    for i in 0..vol.size() { out[i] = crimson.wg_noise.min_f32(out[i], rhs[i]) }")
            elif op == "max": ls.append("    for i in 0..vol.size() { out[i] = crimson.wg_noise.max_f32(out[i], rhs[i]) }")
            return ls
        if k == "un":
            op, c = n[1], n[2]
            ls = [f"    {p}_vol_{c}(st, mut cache, mut out, vol)"]
            if op == "abs": ls.append("    for i in 0..vol.size() { out[i] = crimson.wg_noise.abs_f32(out[i]) }")
            elif op == "negate": ls.append("    for i in 0..vol.size() { out[i] = -out[i] }")
            elif op == "square": ls.append("    for i in 0..vol.size() { let v = out[i]; out[i] = v * v }")
            elif op == "cube": ls.append("    for i in 0..vol.size() { let v = out[i]; out[i] = v * v * v }")
            elif op == "half_negative": ls.append("    for i in 0..vol.size() { let v = out[i]; out[i] = if v > 0.0f32 { v } else { v * 0.5f32 } }")
            elif op == "quarter_negative": ls.append("    for i in 0..vol.size() { let v = out[i]; out[i] = if v > 0.0f32 { v } else { v * 0.25f32 } }")
            elif op == "squeeze": ls.append("    for i in 0..vol.size() { out[i] = crimson.wg_noise.squeeze_f32(out[i]) }")
            return ls
        if k == "clamp":
            c, mn, mx = n[1], n[2], n[3]
            return [
                f"    {p}_vol_{c}(st, mut cache, mut out, vol)",
                f"    for i in 0..vol.size() {{ out[i] = crimson.wg_noise.clamp_f32(out[i], {f32_lit(mn)}, {f32_lit(mx)}) }}",
            ]
        if k == "lerp":
            a, f, s = n[1], n[2], n[3]
            return [
                "    let al: Vec<f32> = Vec.new()",
                f"    {p}_vol_{a}(st, mut cache, mut al, vol)",
                "    let sz = vol.size(); crimson.wg_noise.ensure_len(mut out, sz)",
                "    let need_f = false; let need_s = false",
                "    for i in 0..sz { let v = al[i]; if v != 1.0f32 { need_f = true }; if v != 0.0f32 { need_s = true } }",
                "    let bf: Vec<f32> = Vec.new(); let bs: Vec<f32> = Vec.new()",
                f"    if need_f {{ {p}_vol_{f}(st, mut cache, mut bf, vol) }}",
                f"    if need_s {{ {p}_vol_{s}(st, mut cache, mut bs, vol) }}",
                "    for i in 0..sz {",
                "        let v = al[i]",
                "        if v == 0.0f32 { out[i] = bf[i] } else if v == 1.0f32 { out[i] = bs[i] } else { out[i] = crimson.wg_noise.lerp_f32(v, bf[i], bs[i]) }",
                "    }",
            ]
        if k == "range_choice":
            inp, mn, mx, wi, wo = n[1], n[2], n[3], n[4], n[5]
            return [
                "    let iv: Vec<f32> = Vec.new()",
                f"    {p}_vol_{inp}(st, mut cache, mut iv, vol)",
                "    let sz = vol.size(); crimson.wg_noise.ensure_len(mut out, sz)",
                "    let need_i = false; let need_o = false",
                f"    for i in 0..sz {{ let v = iv[i]; if v >= {f32_lit(mn)} && v < {f32_lit(mx)} {{ need_i = true }} else {{ need_o = true }} }}",
                "    let bi: Vec<f32> = Vec.new(); let bo: Vec<f32> = Vec.new()",
                f"    if need_i {{ {p}_vol_{wi}(st, mut cache, mut bi, vol) }}",
                f"    if need_o {{ {p}_vol_{wo}(st, mut cache, mut bo, vol) }}",
                f"    for i in 0..sz {{ let v = iv[i]; out[i] = if v >= {f32_lit(mn)} && v < {f32_lit(mx)} {{ bi[i] }} else {{ bo[i] }} }}",
            ]
        if k == "interval_select":
            inp, th, fns = n[1], n[2], n[3]
            ls = [
                "    let inp: Vec<f32> = Vec.new()",
                f"    {p}_vol_{inp}(st, mut cache, mut inp, vol)",
                "    let sz = vol.size(); crimson.wg_noise.ensure_len(mut out, sz)",
            ]
            for bi in range(len(fns)):
                ls.append(f"    let need_{bi} = false")
            ls.append("    for i in 0..sz {")
            ls.append("        let v = inp[i]")
            for ti, tv in enumerate(th):
                kw = "if" if ti == 0 else "else if"
                ls.append(f"        {kw} v < {f32_lit(tv)} {{ need_{ti} = true }}")
            ls.append(f"        else {{ need_{len(fns)-1} = true }}")
            ls.append("    }")
            for bi, fnid in enumerate(fns):
                ls.append(f"    let br_{bi}: Vec<f32> = Vec.new()")
                ls.append(f"    if need_{bi} {{ {p}_vol_{fnid}(st, mut cache, mut br_{bi}, vol) }}")
            ls.append("    for i in 0..sz {")
            ls.append("        let v = inp[i]")
            for ti, tv in enumerate(th):
                kw = "if" if ti == 0 else "else if"
                ls.append(f"        {kw} v < {f32_lit(tv)} {{ out[i] = br_{ti}[i] }}")
            ls.append(f"        else {{ out[i] = br_{len(fns)-1}[i] }}")
            ls.append("    }")
            return ls
        if k == "upscale":
            inp, cx, cy, cz = n[1], n[2], n[3], n[4]
            return [
                f"    let cv = crimson.wg_noise.compute_upscale_cell_vol(vol, {cx}, {cy}, {cz})",
                "    if cv.eq(vol) {",
                f"        {p}_vol_{inp}(st, mut cache, mut out, vol)",
                "        return",
                "    }",
                "    let cb: Vec<f32> = Vec.new()",
                f"    {p}_vol_{inp}(st, mut cache, mut cb, cv)",
                f"    crimson.wg_noise.upscale_linear_vol({cx}, {cy}, {cz}, cb, cv, mut out, vol)",
            ]
        if k == "find_top":
            dens, ub, lb, ch = n[1], n[2], n[3], n[4]
            return [
                "    let sv = crimson.wg_noise.DensityVolume { sx: vol.sx, sy: 1, sz: vol.sz, min_x: vol.min_x, min_y: 0, min_z: vol.min_z, step_x: vol.step_x, step_y: 1, step_z: vol.step_z }",
                "    let ub_buf: Vec<f32> = Vec.new()",
                f"    {p}_vol_{ub}(st, mut cache, mut ub_buf, sv)",
                "    crimson.wg_noise.ensure_len(mut out, vol.size())",
                "    let idx = 0u64",
                "    for ix in 0..vol.sx {",
                "        let bx = vol.block_x(ix)",
                "        for iz in 0..vol.sz {",
                "            let bz = vol.block_z(iz)",
                f"            let top_y = crimson.wg_noise.floor_f32(ub_buf[idx] / {f32_lit(ch)}) * {ch}",
                f"            let found = {lb}",
                f"            if top_y > {lb} {{",
                "                let py = top_y",
                f"                while py >= {lb} {{",
                f"                    if {p}_val_{dens}(st, mut cache, bx, py, bz) > 0.0f32 {{ found = py; break }}",
                f"                    py -= {ch}",
                "                }",
                "            }",
                "            let v = found.to_f32()",
                "            let base = vol.index(ix, 0, iz)",
                "            for y in 0..vol.sy.to_u64() { out[base + y] = v }",
                "            idx += 1u64",
                "        }",
                "    }",
            ]
        if k == "ext_spline":
            sk, coords = n[1], n[2]
            ls = ["    let sz = vol.size(); crimson.wg_noise.ensure_len(mut out, sz)"]
            for ci, cid in enumerate(coords):
                ls.append(f"    let cb_{ci}: Vec<f32> = Vec.new()")
                ls.append(f"    {p}_vol_{cid}(st, mut cache, mut cb_{ci}, vol)")
            ls.append("    let is_amp = st.level_type == LEVEL_AMPLIFIED")
            ls.append("    for i in 0..sz {")
            vars_l = [f"cb_{ci}[i]" for ci in range(len(coords))]
            call_str = self.ext_spline_call(sk, coords, "is_amp", vars_l).strip()
            ls.append(f"        out[i] = {call_str}")
            ls.append("    }")
            return ls
        return self.emit_vol_fallback(nid)

    def emit_vol_fallback(self, nid):
        p = self.prefix
        return [
            "    crimson.wg_noise.ensure_len(mut out, vol.size())",
            "    let idx = 0u64",
            "    for ix in 0..vol.sx {",
            "        let bx = vol.block_x(ix)",
            "        for iz in 0..vol.sz {",
            "            let bz = vol.block_z(iz)",
            "            for iy in 0..vol.sy {",
            f"                out[idx] = {p}_val_{nid}(st, mut cache, bx, vol.block_y(iy), bz)",
            "                idx += 1u64",
            "            }",
            "        }",
            "    }",
        ]


def compile_density_file(zf):
    ov_ns = json.loads(zf.read("data/minecraft/worldgen/noise_settings/overworld.json"))
    am_ns = json.loads(zf.read("data/minecraft/worldgen/noise_settings/amplified.json"))
    ne_ns = json.loads(zf.read("data/minecraft/worldgen/noise_settings/nether.json"))
    en_ns = json.loads(zf.read("data/minecraft/worldgen/noise_settings/end.json"))

    lines = [
        "// SPDX-License-Identifier: Apache-2.0",
        "// Copyright 2026 Kenn",
        "// Auto-generated from Minecraft 26.4.1 server JAR by tools/gen_worldgen_code.py",
        "namespace crimson.wg_density",
        "",
        "pub const LEVEL_NORMAL: u8 = 0u8",
        "pub const LEVEL_AMPLIFIED: u8 = 1u8",
        "pub const LEVEL_LARGE_BIOMES: u8 = 2u8",
        "pub const LEVEL_FLAT: u8 = 3u8",
        "",
    ]

    # Overworld
    ovc = DensityCompiler(zf, "ov", "OverworldState", "OverworldCache", legacy=False, is_overworld=True)
    ov_router = ov_ns["noise_router"]
    am_router = am_ns["noise_router"]
    ov_aq = ov_ns["aquifers"]
    ov_roots = []
    for k in ("temperature", "vegetation", "continents", "erosion", "depth", "ridges", "chunk_surface_level", "final_density"):
        nid = ovc.lower(ov_router[k])
        ov_roots.append((f"overworld_{k}", nid))
        if k in am_router:
            ovc.tag_amplified_diffs(nid, am_router[k])
    for ak in ("barrier", "fluid_level_floodedness", "fluid_level_spread", "lava", "exclusion", "surface_level"):
        nid = ovc.lower(ov_aq[ak])
        ov_roots.append((f"overworld_aq_{ak}", nid))
    for ok, ref in (
        ("overworld_ore_copper_density", "minecraft:overworld/ore_vein/copper_density"),
        ("overworld_ore_iron_density", "minecraft:overworld/ore_vein/iron_density"),
        ("overworld_ore_richness", "minecraft:overworld/ore_vein/richness"),
        ("overworld_ore_gap", "minecraft:overworld/ore_vein/gap"),
    ):
        nid = ovc.lower(ref)
        ov_roots.append((ok, nid))
    lines.extend(ovc.emit_all(ov_roots))

    # Nether
    nec = DensityCompiler(zf, "ne", "NetherState", "NetherCache", legacy=True, is_nether=True)
    ne_router = ne_ns["noise_router"]
    ne_roots = [(f"nether_{k}", nec.lower(ne_router[k])) for k in
                ("temperature", "vegetation", "continents", "erosion", "depth", "ridges", "chunk_surface_level", "final_density")]
    lines.extend(nec.emit_all(ne_roots))

    # End
    enc = DensityCompiler(zf, "en", "EndState", "EndCache", legacy=True)
    en_router = en_ns["noise_router"]
    en_roots = [(f"end_{k}", enc.lower(en_router[k])) for k in
                ("temperature", "vegetation", "continents", "erosion", "depth", "ridges", "chunk_surface_level", "final_density")]
    lines.extend(enc.emit_all(en_roots))

    with open(OUT_DENSITY, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {OUT_DENSITY} ({len(lines)} lines: ov={len(ovc.nodes)}, ne={len(nec.nodes)}, en={len(enc.nodes)} nodes)")


# =============================================================================
# PART 2: SURFACE RULE AOT COMPILER -> src/worldgen/wg_surface_rules_gen.blood
# =============================================================================

class SurfaceCompiler:
    def __init__(self, zf, blocks_json, biome_id_map, dim_name, prefix, state_ty, ctx_ty, min_y, max_y, legacy=False, has_ow_extras=False):
        self.zf = zf
        self.blocks_json = blocks_json
        self.biome_id_map = biome_id_map
        self.dim_name = dim_name
        self.prefix = prefix
        self.state_ty = state_ty
        self.ctx_ty = ctx_ty
        self.min_y = min_y
        self.max_y = max_y
        self.legacy = legacy
        self.has_ow_extras = has_ow_extras

        self.named_rules = {}
        for n in sorted(zf.namelist()):
            if n.startswith("data/minecraft/worldgen/material_rule/") and n.endswith(".json"):
                k = "minecraft:" + n[len("data/minecraft/worldgen/material_rule/"):-5]
                self.named_rules[k] = json.loads(zf.read(n))

        self.named_conds = {}
        for n in sorted(zf.namelist()):
            if n.startswith("data/minecraft/worldgen/material_condition/") and n.endswith(".json"):
                k = "minecraft:" + n[len("data/minecraft/worldgen/material_condition/"):-5]
                self.named_conds[k] = json.loads(zf.read(n))

        self.named_noise = {}
        for n in sorted(zf.namelist()):
            if n.startswith("data/minecraft/worldgen/noise/") and n.endswith(".json"):
                k = "minecraft:" + n[len("data/minecraft/worldgen/noise/"):-5]
                self.named_noise[k] = json.loads(zf.read(n))

        self.n2d = []
        self.n2d_map = {}
        self.n3d = []
        self.n3d_map = {}
        self.rngs = []
        self.rng_map = {}
        self.cond_fns = []

        self.state_lookup = {}
        self.default_state = {}
        for bnm, bi in blocks_json.items():
            for st in bi["states"]:
                sid = int(st["id"])
                props = tuple(sorted((str(k), str(v)) for k, v in st.get("properties", {}).items()))
                self.state_lookup[(bnm, props)] = sid
                if st.get("default"):
                    self.default_state[bnm] = sid

    def lookup_state(self, obj):
        if isinstance(obj, str):
            return self.default_state.get(norm_id(obj), 0)
        if isinstance(obj, dict):
            bnm = norm_id(obj.get("Name") or obj.get("id") or "minecraft:air")
            props = obj.get("Properties") or obj.get("properties") or {}
            if not props:
                return self.default_state.get(bnm, 0)
            binfo = self.blocks_json.get(bnm)
            if not binfo:
                return 0
            def_p = {}
            for st in binfo["states"]:
                if st.get("default"):
                    def_p = dict(st.get("properties", {}))
                    break
            for k, v in props.items():
                def_p[k] = str(v).lower() if isinstance(v, bool) else str(v)
            return self.state_lookup.get((bnm, tuple(sorted(def_p.items()))), self.default_state.get(bnm, 0))
        return 0

    def resolve_anchor(self, a):
        if isinstance(a, int):
            return a
        if "absolute" in a:
            return int(a["absolute"])
        if "above_bottom" in a:
            return self.min_y + int(a["above_bottom"])
        if "below_top" in a:
            return self.max_y - int(a["below_top"])
        return 0

    def intern_n2d(self, nm):
        nm = norm_id(nm)
        if nm not in self.n2d_map:
            self.n2d_map[nm] = len(self.n2d)
            self.n2d.append(nm)
        return self.n2d_map[nm]

    def intern_n3d(self, nm):
        nm = norm_id(nm)
        if nm not in self.n3d_map:
            self.n3d_map[nm] = len(self.n3d)
            self.n3d.append(nm)
        return self.n3d_map[nm]

    def intern_rng(self, nm):
        nm = norm_id(nm)
        if nm not in self.rng_map:
            self.rng_map[nm] = len(self.rngs)
            self.rngs.append(nm)
        return self.rng_map[nm]

    def compile_cond_expr(self, obj):
        if isinstance(obj, str):
            nm = norm_id(obj)
            return self.compile_cond_expr(self.named_conds[nm])
        t = norm_id(obj.get("type", ""))
        p = self.prefix
        if t == "minecraft:not":
            sub = self.compile_cond_expr(obj["invert"])
            return f"(!({sub}))"
        if t == "minecraft:biome":
            bis = obj.get("biome_is", [])
            if isinstance(bis, str):
                bis = [bis]
            parts = [f"ctx.biome == {self.biome_id_map[norm_id(b)]}u16" for b in bis if norm_id(b) in self.biome_id_map]
            return "(" + " || ".join(parts) + ")" if parts else "false"
        if t == "minecraft:above_preliminary_surface":
            if self.has_ow_extras:
                return f"(ctx.by >= {p}_get_min_surf(ds, mut dc, mut ctx, chunk_min_x, chunk_min_z))"
            return "true"
        if t == "minecraft:hole":
            return "(ctx.surface_depth <= 0)"
        if t == "minecraft:steep":
            return "(ctx.grad_x > 3 || ctx.grad_x < -3 || ctx.grad_z > 3 || ctx.grad_z < -3)"
        if t == "minecraft:y_above":
            ay = self.resolve_anchor(obj.get("anchor", {"absolute": 0}))
            sdm = int(obj.get("surface_depth_multiplier", 0))
            asd = bool(obj.get("add_stone_depth", False))
            lhs = "(ctx.by + ctx.stone_above)" if asd else "ctx.by"
            rhs = f"({ay} + ctx.surface_depth * {sdm})" if sdm != 0 else str(ay)
            return f"({lhs} >= {rhs})"
        if t == "minecraft:water":
            off = int(obj.get("offset", 0))
            sdm = int(obj.get("surface_depth_multiplier", 0))
            asd = bool(obj.get("add_stone_depth", False))
            lhs = "(ctx.by + ctx.stone_above)" if asd else "ctx.by"
            rhs = f"(ctx.water_height + {off} + ctx.surface_depth * {sdm})" if sdm != 0 else f"(ctx.water_height + {off})"
            return f"(ctx.water_height == WATER_HEIGHT_NONE || {lhs} >= {rhs})"
        if t == "minecraft:stone_depth":
            off = int(obj.get("offset", 0))
            asd = bool(obj.get("add_surface_depth", False))
            sdr = int(obj.get("secondary_depth_range", 0))
            st = obj.get("surface_type", "floor")
            lhs = "ctx.stone_above" if st == "floor" else "ctx.stone_below"
            terms = [f"1 + {off}"]
            if asd:
                terms.append("ctx.surface_depth")
            if sdr != 0:
                terms.append(f"(remap_f64({p}_get_surf_sec(ms, mut ctx), -1.0, 1.0, 0.0, {f64_lit(sdr)})).to_i32()")
            return f"({lhs} <= ({' + '.join(terms)}))"
        if t == "minecraft:noise_threshold":
            is_3d = bool(obj.get("is_3d", False))
            nm = obj.get("noise", "")
            mn = float(obj.get("min_threshold", -1e308))
            mx = float(obj.get("max_threshold", 1e308))
            cid = len(self.cond_fns)
            fn_nm = f"{p}_cond_{cid}"
            if is_3d:
                ni = self.intern_n3d(nm)
                getter = f"{p}_get_n3d_{ni}(ms, mut ctx)"
            else:
                ni = self.intern_n2d(nm)
                getter = f"{p}_get_n2d_{ni}(ms, mut ctx)"
            self.cond_fns.append((
                fn_nm,
                [
                    f"priv fn {fn_nm}(ms: {self.state_ty}, mut ctx: {self.ctx_ty}) -> bool {{",
                    f"    let v = {getter}",
                    f"    v >= {f64_lit(mn)} && v <= {f64_lit(mx)}",
                    "}",
                ],
            ))
            return f"{fn_nm}(ms, mut ctx)"
        if t == "minecraft:vertical_gradient":
            ri = self.intern_rng(obj.get("random_name", "minecraft:bedrock_floor"))
            ty = self.resolve_anchor(obj.get("true_at_and_below", {"above_bottom": 0}))
            fy = self.resolve_anchor(obj.get("false_at_and_above", {"above_bottom": 5}))
            cid = len(self.cond_fns)
            fn_nm = f"{p}_vgrad_{cid}"
            self.cond_fns.append((
                fn_nm,
                [
                    f"priv fn {fn_nm}(ms: {self.state_ty}, ctx: {self.ctx_ty}) -> bool {{",
                    f"    if ctx.by <= {ty} {{ return true }}",
                    f"    if ctx.by >= {fy} {{ return false }}",
                    f"    let prob = remap_f64(ctx.by.to_f64(), {f64_lit(ty)}, {f64_lit(fy)}, 1.0, 0.0)",
                    f"    let r = ms.rng_{ri}.at(ctx.bx, ctx.by, ctx.bz)",
                    "    r.next_float().to_f64() < prob",
                    "}",
                ],
            ))
            return f"{fn_nm}(ms, ctx)"
        raise ValueError(f"Unknown material_condition {t}: {obj}")

    def compile_rule_stmts(self, obj, indent="    "):
        if isinstance(obj, str):
            return self.compile_rule_stmts(self.named_rules[norm_id(obj)], indent)
        t = norm_id(obj.get("type", ""))
        if t == "minecraft:block":
            sid = self.lookup_state(obj.get("result_state", "minecraft:air"))
            return [f"{indent}return {sid}"]
        if t == "minecraft:bandlands":
            return [f"{indent}return {self.prefix}_get_band(ms, ctx.bx, ctx.by, ctx.bz).to_i32()"]
        if t == "minecraft:sequence":
            out = []
            for sub in obj.get("sequence", []):
                out.extend(self.compile_rule_stmts(sub, indent))
            return out
        if t == "minecraft:condition":
            ce = self.compile_cond_expr(obj["if_true"])
            body = self.compile_rule_stmts(obj["then_run"], indent + "    ")
            return [f"{indent}if {ce} {{"] + body + [f"{indent}}}"]
        if t == "minecraft:ore_vein":
            dens_ref = norm_id(obj.get("density", ""))
            ore_sid = self.lookup_state(obj.get("ore_block", "minecraft:stone"))
            raw_sid = self.lookup_state(obj.get("raw_ore_block", "minecraft:stone"))
            fill_sid = self.lookup_state(obj.get("filler_block", "minecraft:stone"))
            raw_ch = float(obj.get("raw_ore_chance", 0.02))
            is_copper = "copper" in dens_ref
            if is_copper:
                return [
                    f"{indent}if ctx.by >= 0 && ctx.by < ctx.ore_copper_sy {{",
                    f"{indent}    let dens = ctx.ore_copper_buf[((ctx.lx * 16 + ctx.lz) * ctx.ore_copper_sy + ctx.by).to_u64()]",
                    f"{indent}    if dens > 0.0f32 {{",
                    f"{indent}        let r = ms.ore_rng.at(ctx.bx, ctx.by, ctx.bz)",
                    f"{indent}        if r.next_float() <= dens {{",
                    f"{indent}            let rich = crimson.wg_density.overworld_ore_richness_val(ds, mut dc, ctx.bx, ctx.by, ctx.bz)",
                    f"{indent}            if r.next_float() < rich && {self.prefix}_get_ore_gap(ds, mut dc, mut ctx) < 0.0f32 {{",
                    f"{indent}                if r.next_float() < {f32_lit(raw_ch)} {{ return {raw_sid} }} else {{ return {ore_sid} }}",
                    f"{indent}            }} else {{ return {fill_sid} }}",
                    f"{indent}        }}",
                    f"{indent}    }}",
                    f"{indent}}}",
                ]
            else:
                return [
                    f"{indent}if ctx.by >= -60 && ctx.by < -60 + ctx.ore_iron_sy {{",
                    f"{indent}    let iy = ctx.by + 60",
                    f"{indent}    let dens = ctx.ore_iron_buf[((ctx.lx * 16 + ctx.lz) * ctx.ore_iron_sy + iy).to_u64()]",
                    f"{indent}    if dens > 0.0f32 {{",
                    f"{indent}        let r = ms.ore_rng.at(ctx.bx, ctx.by, ctx.bz)",
                    f"{indent}        if r.next_float() <= dens {{",
                    f"{indent}            let rich = crimson.wg_density.overworld_ore_richness_val(ds, mut dc, ctx.bx, ctx.by, ctx.bz)",
                    f"{indent}            if r.next_float() < rich && {self.prefix}_get_ore_gap(ds, mut dc, mut ctx) < 0.0f32 {{",
                    f"{indent}                if r.next_float() < {f32_lit(raw_ch)} {{ return {raw_sid} }} else {{ return {ore_sid} }}",
                    f"{indent}            }} else {{ return {fill_sid} }}",
                    f"{indent}        }}",
                    f"{indent}    }}",
                    f"{indent}}}",
                ]
        raise ValueError(f"Unknown material_rule {t}: {obj}")

    def emit(self, root_rule):
        p = self.prefix
        st = self.state_ty
        ct = self.ctx_ty
        # Compile rule body FIRST so n2d, n3d, rngs, cond_fns are populated
        rule_body = self.compile_rule_stmts(root_rule, "    ")
        pos_ty = "crimson.random.LegacyFactory" if self.legacy else "crimson.random.Positional"

        out = []
        out.append(f"pub struct {st} {{")
        out.append(f"    pub noise_random: {pos_ty},")
        out.append("    pub surface_noise: crimson.wg_noise.NoiseStack,")
        out.append("    pub surface_secondary_noise: crimson.wg_noise.NoiseStack,")
        if self.has_ow_extras:
            out.append("    pub clay_bands: [u16; 192],")
            out.append("    pub clay_bands_offset_noise: crimson.wg_noise.NoiseStack,")
            out.append("    pub badlands_pillar: crimson.wg_noise.NoiseStack,")
            out.append("    pub badlands_pillar_roof: crimson.wg_noise.NoiseStack,")
            out.append("    pub badlands_surface: crimson.wg_noise.NoiseStack,")
            out.append("    pub iceberg_pillar: crimson.wg_noise.NoiseStack,")
            out.append("    pub iceberg_pillar_roof: crimson.wg_noise.NoiseStack,")
            out.append("    pub iceberg_surface: crimson.wg_noise.NoiseStack,")
            out.append("    pub ore_rng: crimson.random.Positional,")
        for i, nm in enumerate(self.n2d):
            out.append(f"    pub n2d_{i}: crimson.wg_noise.NoiseStack, // {nm}")
        for i, nm in enumerate(self.n3d):
            out.append(f"    pub n3d_{i}: crimson.wg_noise.NoiseStack, // {nm}")
        for i, nm in enumerate(self.rngs):
            out.append(f"    pub rng_{i}: {pos_ty}, // {nm}")
        out.append("}")
        out.append("")

        out.append(f"pub fn {st}.new(seed: u64) -> {st} {{")
        if self.legacy:
            out.append("    let root = crimson.random.Lcg48Rng.new(seed)")
        else:
            out.append("    let root = crimson.random.XoroshiroRandomSource.new(seed)")
        out.append("    let pos = root.fork_positional()")
        out.extend(emit_noise_init("surface_noise", "minecraft:surface", self.named_noise["minecraft:surface"], legacy=self.legacy))
        out.extend(emit_noise_init("surface_secondary_noise", "minecraft:surface_secondary", self.named_noise["minecraft:surface_secondary"], legacy=self.legacy))
        if self.has_ow_extras:
            out.append('    let cb_rng = pos.named("minecraft:clay_bands")')
            out.append("    let clay_bands = generate_clay_bands_xoro(mut cb_rng)")
            for vnm, nnm in (
                ("clay_bands_offset_noise", "minecraft:clay_bands_offset"),
                ("badlands_pillar", "minecraft:badlands_pillar"),
                ("badlands_pillar_roof", "minecraft:badlands_pillar_roof"),
                ("badlands_surface", "minecraft:badlands_surface"),
                ("iceberg_pillar", "minecraft:iceberg_pillar"),
                ("iceberg_pillar_roof", "minecraft:iceberg_pillar_roof"),
                ("iceberg_surface", "minecraft:iceberg_surface"),
            ):
                out.extend(emit_noise_init(vnm, nnm, self.named_noise[nnm], legacy=False))
            out.append('    let ore_rng_r = pos.named("minecraft:ore")')
            out.append('    let ore_rng = ore_rng_r.fork_positional()')
        for i, nm in enumerate(self.n2d):
            out.extend(emit_noise_init(f"n2d_{i}", nm, self.named_noise[nm], legacy=self.legacy))
        for i, nm in enumerate(self.n3d):
            out.extend(emit_noise_init(f"n3d_{i}", nm, self.named_noise[nm], legacy=self.legacy))
        for i, nm in enumerate(self.rngs):
            out.append(f'    let rng_{i}_r = pos.named("{nm}")')
            out.append(f'    let rng_{i} = rng_{i}_r.fork_positional()')

        out.append(f"    {st} {{")
        out.append("        noise_random: pos, surface_noise: surface_noise, surface_secondary_noise: surface_secondary_noise,")
        if self.has_ow_extras:
            out.append("        clay_bands: clay_bands, clay_bands_offset_noise: clay_bands_offset_noise,")
            out.append("        badlands_pillar: badlands_pillar, badlands_pillar_roof: badlands_pillar_roof, badlands_surface: badlands_surface,")
            out.append("        iceberg_pillar: iceberg_pillar, iceberg_pillar_roof: iceberg_pillar_roof, iceberg_surface: iceberg_surface,")
            out.append("        ore_rng: ore_rng,")
        for i in range(len(self.n2d)):
            out.append(f"        n2d_{i}: n2d_{i},")
        for i in range(len(self.n3d)):
            out.append(f"        n3d_{i}: n3d_{i},")
        for i in range(len(self.rngs)):
            out.append(f"        rng_{i}: rng_{i},")
        out.append("    }")
        out.append("}")
        out.append("")

        # Context struct
        n2_len = len(self.n2d)
        n3_len = len(self.n3d)
        out.append(f"pub struct {ct} {{")
        out.append("    pub bx: i32, pub by: i32, pub bz: i32,")
        out.append("    pub lx: i32, pub lz: i32,")
        out.append("    pub grad_x: i32, pub grad_z: i32,")
        out.append("    pub surface_depth: i32,")
        out.append("    pub surf_sec_valid: bool, pub surf_sec: f64,")
        out.append("    pub min_surf_valid: bool, pub min_surf: i32,")
        out.append("    pub water_height: i32,")
        out.append("    pub stone_above: i32, pub stone_below: i32,")
        out.append("    pub biome: u16,")
        if n2_len > 0:
            out.append(f"    pub n2_valid: [bool; {n2_len}], pub n2_val: [f64; {n2_len}],")
        if n3_len > 0:
            out.append(f"    pub n3_valid: [bool; {n3_len}], pub n3_val: [f64; {n3_len}],")
        if self.has_ow_extras:
            out.append("    pub prelim_ready: bool, pub prelim_buf: Vec<f32>,")
            out.append("    pub ore_copper_sy: i32, pub ore_iron_sy: i32,")
            out.append("    pub ore_copper_buf: Vec<f32>, pub ore_iron_buf: Vec<f32>,")
            out.append("    pub ore_gap_valid: bool, pub ore_gap_val: f32,")
        out.append("}")
        out.append("")

        if self.has_ow_extras:
            out.append(f"pub fn {ct}.new(ore_copper_sy: i32, ore_iron_sy: i32, move ore_copper_buf: Vec<f32>, move ore_iron_buf: Vec<f32>) -> {ct} {{")
        else:
            out.append(f"pub fn {ct}.new() -> {ct} {{")
        out.append(f"    {ct} {{")
        out.append("        bx: 0, by: 0, bz: 0, lx: 0, lz: 0, grad_x: 0, grad_z: 0, surface_depth: 0,")
        out.append("        surf_sec_valid: false, surf_sec: 0.0, min_surf_valid: false, min_surf: 0,")
        out.append("        water_height: WATER_HEIGHT_NONE, stone_above: 0, stone_below: 0, biome: 0u16,")
        if n2_len > 0:
            out.append(f"        n2_valid: [false; {n2_len}], n2_val: [0.0; {n2_len}],")
        if n3_len > 0:
            out.append(f"        n3_valid: [false; {n3_len}], n3_val: [0.0; {n3_len}],")
        if self.has_ow_extras:
            out.append("        prelim_ready: false, prelim_buf: Vec.new(),")
            out.append("        ore_copper_sy: ore_copper_sy, ore_iron_sy: ore_iron_sy,")
            out.append("        ore_copper_buf: ore_copper_buf, ore_iron_buf: ore_iron_buf,")
            out.append("        ore_gap_valid: false, ore_gap_val: 0.0f32,")
        out.append("    }")
        out.append("}")
        out.append(f"pub fn {p}_reset_col(mut ctx: {ct}) {{")
        out.append("    ctx.surf_sec_valid = false; ctx.min_surf_valid = false")
        if n2_len > 0:
            out.append(f"    for i in 0..{n2_len}u64 {{ ctx.n2_valid[i] = false }}")
        out.append("}")
        out.append(f"pub fn {p}_reset_pos(mut ctx: {ct}) {{")
        if n3_len > 0:
            out.append(f"    for i in 0..{n3_len}u64 {{ ctx.n3_valid[i] = false }}")
        if self.has_ow_extras:
            out.append("    ctx.ore_gap_valid = false")
        out.append("}")
        out.append("")

        # Getters
        out.append(f"priv fn {p}_get_surf_sec(ms: {st}, mut ctx: {ct}) -> f64 {{")
        out.append("    if !ctx.surf_sec_valid { ctx.surf_sec = ms.surface_secondary_noise.get(ctx.bx.to_f64(), 0.0, ctx.bz.to_f64()).to_f64(); ctx.surf_sec_valid = true }")
        out.append("    ctx.surf_sec")
        out.append("}")
        if self.has_ow_extras:
            out.append(f"pub fn {p}_get_min_surf(ds: crimson.wg_density.OverworldState, mut dc: crimson.wg_density.OverworldCache, mut ctx: {ct}, chunk_min_x: i32, chunk_min_z: i32) -> i32 {{")
            out.append("    if !ctx.min_surf_valid {")
            out.append("        if !ctx.prelim_ready {")
            out.append("            let pv = crimson.wg_noise.DensityVolume { sx: 16, sy: 1, sz: 16, min_x: chunk_min_x, min_y: 0, min_z: chunk_min_z, step_x: 1, step_y: 1, step_z: 1 }")
            out.append("            crimson.wg_density.overworld_chunk_surface_level_vol(ds, mut dc, mut ctx.prelim_buf, pv)")
            out.append("            ctx.prelim_ready = true")
            out.append("        }")
            out.append("        let ps = crimson.wg_noise.floor_f32(ctx.prelim_buf[(ctx.lx * 16 + ctx.lz).to_u64()])")
            out.append("        ctx.min_surf = ps + ctx.surface_depth - 8")
            out.append("        ctx.min_surf_valid = true")
            out.append("    }")
            out.append("    ctx.min_surf")
            out.append("}")
            out.append(f"priv fn {p}_get_ore_gap(ds: crimson.wg_density.OverworldState, mut dc: crimson.wg_density.OverworldCache, mut ctx: {ct}) -> f32 {{")
            out.append("    if !ctx.ore_gap_valid { ctx.ore_gap_val = crimson.wg_density.overworld_ore_gap_val(ds, mut dc, ctx.bx, ctx.by, ctx.bz); ctx.ore_gap_valid = true }")
            out.append("    ctx.ore_gap_val")
            out.append("}")
            out.append(f"priv fn {p}_get_band(ms: {st}, bx: i32, by: i32, bz: i32) -> u16 {{")
            out.append("    let off = round_half_up_f32(ms.clay_bands_offset_noise.get(bx.to_f64(), 0.0, bz.to_f64()) * 4.0f32)")
            out.append("    let idx = crimson.wg_noise.floor_mod(by + off, 192)")
            out.append("    ms.clay_bands[idx.to_u64()]")
            out.append("}")
        for i in range(n2_len):
            out.append(f"priv fn {p}_get_n2d_{i}(ms: {st}, mut ctx: {ct}) -> f64 {{")
            out.append(f"    if !ctx.n2_valid[{i}u64] {{ ctx.n2_val[{i}u64] = ms.n2d_{i}.get(ctx.bx.to_f64(), 0.0, ctx.bz.to_f64()).to_f64(); ctx.n2_valid[{i}u64] = true }}")
            out.append(f"    ctx.n2_val[{i}u64]")
            out.append("}")
        for i in range(n3_len):
            out.append(f"priv fn {p}_get_n3d_{i}(ms: {st}, mut ctx: {ct}) -> f64 {{")
            out.append(f"    if !ctx.n3_valid[{i}u64] {{ ctx.n3_val[{i}u64] = ms.n3d_{i}.get(ctx.bx.to_f64(), ctx.by.to_f64(), ctx.bz.to_f64()).to_f64(); ctx.n3_valid[{i}u64] = true }}")
            out.append(f"    ctx.n3_val[{i}u64]")
            out.append("}")
        for _, fn_lines in self.cond_fns:
            out.extend(fn_lines)

        # Eval entrypoint
        if self.has_ow_extras:
            out.append(f"pub fn eval_{self.dim_name}_rule(ds: crimson.wg_density.OverworldState, mut dc: crimson.wg_density.OverworldCache, ms: {st}, bt: crimson.wg_biomes.BiomeTables, mut ctx: {ct}, chunk_min_x: i32, chunk_min_z: i32) -> i32 {{")
        else:
            out.append(f"pub fn eval_{self.dim_name}_rule(ms: {st}, bt: crimson.wg_biomes.BiomeTables, mut ctx: {ct}) -> i32 {{")
        out.extend(rule_body)
        out.append("    -1")
        out.append("}")
        out.append("")
        return out


def compile_surface_rules_file(zf, blocks_json):
    biome_files = sorted(
        n for n in zf.namelist()
        if n.startswith("data/minecraft/worldgen/biome/") and n.endswith(".json")
    )
    biome_id_map = {"minecraft:" + n[len("data/minecraft/worldgen/biome/"):-5]: i for i, n in enumerate(biome_files)}

    ov_ns = json.loads(zf.read("data/minecraft/worldgen/noise_settings/overworld.json"))
    ne_ns = json.loads(zf.read("data/minecraft/worldgen/noise_settings/nether.json"))
    en_ns = json.loads(zf.read("data/minecraft/worldgen/noise_settings/end.json"))

    def st_id(bnm):
        for st in blocks_json[bnm]["states"]:
            if st.get("default"):
                return int(st["id"])
        return 0

    lines = [
        "// SPDX-License-Identifier: Apache-2.0",
        "// Copyright 2026 Kenn",
        "// Auto-generated from Minecraft 26.4.1 server JAR by tools/gen_worldgen_code.py",
        "namespace crimson.wg_surface_rules",
        "",
        f"priv const STATE_TERRACOTTA: u16 = {st_id('minecraft:terracotta')}u16",
        f"priv const STATE_WHITE_TERRACOTTA: u16 = {st_id('minecraft:white_terracotta')}u16",
        f"priv const STATE_ORANGE_TERRACOTTA: u16 = {st_id('minecraft:orange_terracotta')}u16",
        f"priv const STATE_YELLOW_TERRACOTTA: u16 = {st_id('minecraft:yellow_terracotta')}u16",
        f"priv const STATE_BROWN_TERRACOTTA: u16 = {st_id('minecraft:brown_terracotta')}u16",
        f"priv const STATE_RED_TERRACOTTA: u16 = {st_id('minecraft:red_terracotta')}u16",
        f"priv const STATE_LIGHT_GRAY_TERRACOTTA: u16 = {st_id('minecraft:light_gray_terracotta')}u16",
        "priv const WATER_HEIGHT_NONE: i32 = -2147483648",
        "",
        "priv fn remap_f64(val: f64, from_min: f64, from_max: f64, to_min: f64, to_max: f64) -> f64 {",
        "    let t = (val - from_min) / (from_max - from_min)",
        "    to_min + t * (to_max - to_min)",
        "}",
        "priv fn round_half_up_f32(v: f32) -> i32 { crimson.wg_noise.floor_f32(v + 0.5f32) }",
        "priv fn make_bands_xoro(mut r: crimson.random.XoroshiroRandomSource, mut bands: [u16; 192], base_width: i32, state: u16) {",
        "    let band_count = 6 + r.bounded(10).to_i32()",
        "    let i: i32 = 0",
        "    while i < band_count {",
        "        let width = base_width + r.bounded(3).to_i32()",
        "        let start = r.bounded(192).to_i32()",
        "        let p: i32 = 0",
        "        while start + p < 192 && p < width { bands[(start + p).to_u64()] = state; p += 1 }",
        "        i += 1",
        "    }",
        "}",
        "priv fn generate_clay_bands_xoro(mut r: crimson.random.XoroshiroRandomSource) -> [u16; 192] {",
        "    let bands: [u16; 192] = [STATE_TERRACOTTA; 192]",
        "    let i: i32 = 0",
        "    while i < 192 {",
        "        i += r.bounded(5).to_i32() + 1",
        "        if i < 192 { bands[i.to_u64()] = STATE_ORANGE_TERRACOTTA }",
        "        i += 1",
        "    }",
        "    make_bands_xoro(mut r, mut bands, 1, STATE_YELLOW_TERRACOTTA)",
        "    make_bands_xoro(mut r, mut bands, 2, STATE_BROWN_TERRACOTTA)",
        "    make_bands_xoro(mut r, mut bands, 1, STATE_RED_TERRACOTTA)",
        "    let wc = 9 + r.bounded(7).to_i32()",
        "    let p: i32 = 0; let start: i32 = 0",
        "    while p < wc && start < 192 {",
        "        bands[start.to_u64()] = STATE_WHITE_TERRACOTTA",
        "        if start - 1 > 0 && r.next_boolean() { bands[(start - 1).to_u64()] = STATE_LIGHT_GRAY_TERRACOTTA }",
        "        if start + 1 < 192 && r.next_boolean() { bands[(start + 1).to_u64()] = STATE_LIGHT_GRAY_TERRACOTTA }",
        "        start += r.bounded(16).to_i32() + 4",
        "        p += 1",
        "    }",
        "    bands",
        "}",
        "",
    ]

    ov_sc = SurfaceCompiler(zf, blocks_json, biome_id_map, "overworld", "overworld", "OverworldMatState", "OverworldMatCtx", -64, 319, legacy=False, has_ow_extras=True)
    lines.extend(ov_sc.emit(ov_ns["material_rule"]))

    ne_sc = SurfaceCompiler(zf, blocks_json, biome_id_map, "nether", "nether", "NetherMatState", "NetherMatCtx", 0, 127, legacy=True, has_ow_extras=False)
    lines.extend(ne_sc.emit(ne_ns["material_rule"]))

    en_sc = SurfaceCompiler(zf, blocks_json, biome_id_map, "end", "end", "EndMatState", "EndMatCtx", 0, 127, legacy=True, has_ow_extras=False)
    lines.extend(en_sc.emit(en_ns["material_rule"]))

    with open(OUT_SURFACE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {OUT_SURFACE} ({len(lines)} lines: ov_n2d={len(ov_sc.n2d)}, ov_n3d={len(ov_sc.n3d)}, ne_n2d={len(ne_sc.n2d)})")


def main():
    zf = zipfile.ZipFile(JAR_PATH, "r")
    blocks_json = json.load(open(BLOCKS_PATH, "r", encoding="utf-8"))
    compile_density_file(zf)
    compile_surface_rules_file(zf, blocks_json)


if __name__ == "__main__":
    main()
