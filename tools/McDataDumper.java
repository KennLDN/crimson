// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn
import it.unimi.dsi.fastutil.objects.Object2IntMap;
import java.io.*;
import java.lang.reflect.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

import net.minecraft.SharedConstants;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.Holder;
import net.minecraft.core.MappedRegistry;
import net.minecraft.core.Registry;
import net.minecraft.core.component.DataComponentMap;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.syncher.EntityDataAccessor;
import net.minecraft.network.syncher.EntityDataSerializers;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.Bootstrap;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.TagKey;
import net.minecraft.world.effect.MobEffect;
import net.minecraft.world.entity.*;
import net.minecraft.world.entity.ai.attributes.Attribute;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.attributes.DefaultAttributes;
import net.minecraft.world.food.FoodProperties;
import net.minecraft.world.item.*;
import net.minecraft.world.item.component.*;
import net.minecraft.world.item.enchantment.Enchantable;
import net.minecraft.world.item.equipment.Equippable;
import net.minecraft.world.level.BlockGetter;
import net.minecraft.world.level.EmptyBlockGetter;
import net.minecraft.world.level.biome.*;
import net.minecraft.world.level.block.*;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.*;
import net.minecraft.world.level.levelgen.structure.templatesystem.BlackstoneReplaceProcessor;
import net.minecraft.world.level.material.*;
import net.minecraft.world.level.pathfinder.PathComputationType;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.level.pathfinder.WalkNodeEvaluator;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.shapes.CollisionContext;
import net.minecraft.world.phys.shapes.Shapes;
import net.minecraft.world.phys.shapes.VoxelShape;

/**
 * Clean-room runtime property extractor for Crimson.
 * Compiles and runs locally against the user's own official Minecraft 26.4.1
 * server JAR to populate local gitignored data/ binary tables.
 */
public class McDataDumper {
    static final String B64_CUSTOM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_";

    static void putU16(ByteArrayOutputStream out, int v) {
        out.write(v & 0xFF);
        out.write((v >>> 8) & 0xFF);
    }

    static void putI32(ByteArrayOutputStream out, int v) {
        out.write(v & 0xFF);
        out.write((v >>> 8) & 0xFF);
        out.write((v >>> 16) & 0xFF);
        out.write((v >>> 24) & 0xFF);
    }

    static void putU64(ByteArrayOutputStream out, long v) {
        for (int i = 0; i < 8; i++) out.write((int) ((v >>> (i * 8)) & 0xFF));
    }

    static void putF32(ByteArrayOutputStream out, float v) {
        putI32(out, Float.floatToRawIntBits(v));
    }

    static void putF64(ByteArrayOutputStream out, double v) {
        putU64(out, Double.doubleToRawLongBits(v));
    }

    static void putStr16(ByteArrayOutputStream out, String s) {
        byte[] b = s.getBytes(StandardCharsets.UTF_8);
        putU16(out, b.length);
        out.write(b, 0, b.length);
    }

    static BlockGetter singleStateGetter(final BlockState st) {
        return new BlockGetter() {
            @Override public BlockEntity getBlockEntity(BlockPos pos) { return null; }
            @Override public BlockState getBlockState(BlockPos pos) {
                return pos.equals(BlockPos.ZERO) ? st : Blocks.AIR.defaultBlockState();
            }
            @Override public FluidState getFluidState(BlockPos pos) {
                return getBlockState(pos).getFluidState();
            }
            @Override public int getHeight() { return 384; }
            @Override public int getMinY() { return -64; }
        };
    }

    static Map<String, Set<String>> loadTags(Path innerJar, String prefix) throws Exception {
        Map<String, List<String>> raw = new HashMap<>();
        try (ZipFile zf = new ZipFile(innerJar.toFile())) {
            Enumeration<? extends ZipEntry> en = zf.entries();
            while (en.hasMoreElements()) {
                ZipEntry ze = en.nextElement();
                String nm = ze.getName();
                if (nm.startsWith(prefix) && nm.endsWith(".json")) {
                    String tag = nm.substring(prefix.length(), nm.length() - 5);
                    String txt = new String(zf.getInputStream(ze).readAllBytes(), StandardCharsets.UTF_8);
                    List<String> vals = new ArrayList<>();
                    int vi = txt.indexOf("\"values\"");
                    if (vi >= 0) {
                        int lb = txt.indexOf('[', vi);
                        int rb = txt.lastIndexOf(']');
                        if (lb >= 0 && rb > lb) {
                            String body = txt.substring(lb + 1, rb);
                            int p = 0;
                            while (p < body.length()) {
                                int q1 = body.indexOf('"', p);
                                if (q1 < 0) break;
                                int q2 = body.indexOf('"', q1 + 1);
                                if (q2 < 0) break;
                                String s = body.substring(q1 + 1, q2);
                                if (!s.equals("id") && !s.equals("required") && (s.contains(":") || s.startsWith("#"))) {
                                    vals.add(s);
                                }
                                p = q2 + 1;
                            }
                        }
                    }
                    raw.put(tag, vals);
                }
            }
        }
        Map<String, Set<String>> resolved = new HashMap<>();
        for (String tag : raw.keySet()) {
            resolveTag(tag, raw, resolved, new HashSet<>());
        }
        return resolved;
    }

    static Set<String> resolveTag(String tag, Map<String, List<String>> raw,
                                  Map<String, Set<String>> resolved, Set<String> visiting) {
        if (resolved.containsKey(tag)) return resolved.get(tag);
        Set<String> out = new HashSet<>();
        if (!visiting.add(tag)) return out;
        for (String v : raw.getOrDefault(tag, List.of())) {
            if (v.startsWith("#")) {
                String sub = v.substring(1);
                if (sub.startsWith("minecraft:")) sub = sub.substring(10);
                out.addAll(resolveTag(sub, raw, resolved, visiting));
            } else {
                String b = v.startsWith("minecraft:") ? v.substring(10) : v;
                out.add(b);
            }
        }
        resolved.put(tag, out);
        return out;
    }

    @SuppressWarnings("unchecked")
    static <T> void bindRegistryTags(Registry<T> reg, Map<String, Set<String>> tagMap) {
        Map<TagKey<T>, List<Holder<T>>> bound = new HashMap<>();
        for (Map.Entry<String, Set<String>> e : tagMap.entrySet()) {
            TagKey<T> tk = TagKey.create(reg.key(), Identifier.withDefaultNamespace(e.getKey()));
            List<Holder<T>> holders = new ArrayList<>();
            for (String path : e.getValue()) {
                ResourceKey<T> rk = ResourceKey.create(reg.key(), Identifier.withDefaultNamespace(path));
                reg.get(rk).ifPresent(holders::add);
            }
            bound.put(tk, holders);
        }
        reg.prepareTagReload(new net.minecraft.tags.TagLoader.LoadResult<>(reg.key(), bound)).apply();
    }

    static List<String> loadSortedEntries(Path innerJar, String prefix) throws Exception {
        List<String> out = new ArrayList<>();
        try (ZipFile zf = new ZipFile(innerJar.toFile())) {
            Enumeration<? extends ZipEntry> en = zf.entries();
            while (en.hasMoreElements()) {
                String nm = en.nextElement().getName();
                if (nm.startsWith(prefix) && nm.endsWith(".json")) {
                    out.add("minecraft:" + nm.substring(prefix.length(), nm.length() - 5));
                }
            }
        }
        Collections.sort(out);
        return out;
    }

    // 1. data/wg_rtree.bin
    @SuppressWarnings("unchecked")
    static void dumpWgRtree(Path innerJar, Path outPath) throws Exception {
        List<String> biomes = loadSortedEntries(innerJar, "data/minecraft/worldgen/biome/");
        Map<String, Integer> biomeId = new HashMap<>();
        for (int i = 0; i < biomes.size(); i++) biomeId.put(biomes.get(i), i);

        ByteArrayOutputStream out = new ByteArrayOutputStream(600_000);
        for (MultiNoiseBiomeSourceParameterList.Preset preset : new MultiNoiseBiomeSourceParameterList.Preset[]{
                MultiNoiseBiomeSourceParameterList.Preset.OVERWORLD,
                MultiNoiseBiomeSourceParameterList.Preset.NETHER
        }) {
            Object prov = preset.provider();
            Method applyM = null;
            for (Method m : prov.getClass().getDeclaredMethods()) {
                if (m.getName().equals("apply") && m.getParameterCount() == 1) {
                    applyM = m;
                    break;
                }
            }
            applyM.setAccessible(true);
            java.util.function.Function<ResourceKey<Biome>, Integer> fn = key -> {
                String id = key.identifier().toString();
                Integer v = biomeId.get(id);
                if (v == null) throw new RuntimeException("Unknown biome: " + id);
                return v;
            };
            Climate.ParameterList<Integer> plist = (Climate.ParameterList<Integer>) applyM.invoke(prov, fn);
            Field idxF = Climate.ParameterList.class.getDeclaredField("index");
            idxF.setAccessible(true);
            Object rtree = idxF.get(plist);
            Field rootF = rtree.getClass().getDeclaredField("root");
            rootF.setAccessible(true);
            Object root = rootF.get(rtree);

            List<Object> queue = new ArrayList<>();
            queue.add(root);
            int[] startIdx = new int[32768];
            int[] endIdx = new int[32768];
            Class<?> subCls = Class.forName("net.minecraft.world.level.biome.Climate$RTree$SubTree");
            Class<?> leafCls = Class.forName("net.minecraft.world.level.biome.Climate$RTree$Leaf");
            Class<?> nodeCls = Class.forName("net.minecraft.world.level.biome.Climate$RTree$Node");
            Field chF = subCls.getDeclaredField("children");
            chF.setAccessible(true);
            Field valF = leafCls.getDeclaredField("value");
            valF.setAccessible(true);
            Field psF = nodeCls.getDeclaredField("parameterSpace");
            psF.setAccessible(true);

            for (int i = 0; i < queue.size(); i++) {
                Object nd = queue.get(i);
                if (subCls.isInstance(nd)) {
                    Object[] ch = (Object[]) chF.get(nd);
                    startIdx[i] = queue.size();
                    for (Object c : ch) queue.add(c);
                    endIdx[i] = queue.size();
                } else {
                    startIdx[i] = -1;
                    endIdx[i] = ((Integer) valF.get(nd)).intValue();
                }
            }
            putI32(out, queue.size());
            for (int i = 0; i < queue.size(); i++) {
                Climate.Parameter[] ps = (Climate.Parameter[]) psF.get(queue.get(i));
                for (int d = 0; d < 7; d++) putI32(out, (int) ps[d].min());
                for (int d = 0; d < 7; d++) putI32(out, (int) ps[d].max());
                putI32(out, startIdx[i]);
                putI32(out, endIdx[i]);
            }
        }
        Files.write(outPath, out.toByteArray());
        System.out.println("Wrote " + outPath + " (" + out.size() + " B)");
    }

    // 2. data/tables/placement_data.dat
    static void dumpPlacementData(Path outPath) throws Exception {
        Map<Block, Integer> wallPartner = new HashMap<>();
        Field wallField = null;
        for (Field f : StandingAndWallBlockItem.class.getDeclaredFields()) {
            if (f.getType() == Block.class) {
                f.setAccessible(true);
                wallField = f;
                break;
            }
        }
        for (Item it : BuiltInRegistries.ITEM) {
            if (it instanceof StandingAndWallBlockItem sw && wallField != null) {
                Block standing = sw.getBlock();
                Block wall = (Block) wallField.get(sw);
                if (wall != null) {
                    wallPartner.put(standing, BuiltInRegistries.BLOCK.getId(wall));
                }
            }
        }

        StringBuilder sb = new StringBuilder(BuiltInRegistries.BLOCK.size() * 3);
        int n = BuiltInRegistries.BLOCK.size();
        for (int bid = 0; bid < n; bid++) {
            Block blk = BuiltInRegistries.BLOCK.byId(bid);
            String name = BuiltInRegistries.BLOCK.getKey(blk).getPath();
            int fam = 0;
            boolean isWall = (blk instanceof WallBlock);
            int wp = wallPartner.getOrDefault(blk, -1);
            if (blk instanceof StairBlock) fam = 1;
            else if (blk instanceof SlabBlock) fam = 2;
            else if (blk instanceof ChainBlock) fam = 22;
            else if (blk instanceof RotatedPillarBlock) fam = 3;
            else if (blk instanceof DoorBlock) fam = 8;
            else if (blk instanceof TrapDoorBlock) fam = 9;
            else if (blk instanceof FenceGateBlock) fam = 10;
            else if (blk instanceof BedBlock) fam = 11;
            else if (blk instanceof FaceAttachedHorizontalDirectionalBlock) fam = 12;
            else if (blk instanceof WallTorchBlock || blk instanceof RedstoneWallTorchBlock) fam = 14;
            else if (blk instanceof TorchBlock || blk instanceof RedstoneTorchBlock) fam = 13;
            else if (blk instanceof LadderBlock) fam = 15;
            else if (blk instanceof BaseRailBlock) fam = 16;
            else if (blk instanceof DoublePlantBlock || blk instanceof TallSeagrassBlock) fam = 17;
            else if (blk instanceof HopperBlock) fam = 18;
            else if (blk instanceof WallSignBlock) fam = 20;
            else if (blk instanceof StandingSignBlock) fam = 19;
            else if (blk instanceof VineBlock) fam = 21;
            else if (blk instanceof ObserverBlock) fam = 7;
            else if (blk instanceof DispenserBlock || blk instanceof net.minecraft.world.level.block.piston.PistonBaseBlock) fam = 6;
            else if (blk instanceof ChestBlock || blk instanceof AbstractFurnaceBlock || blk instanceof CarvedPumpkinBlock
                    || blk instanceof EnderChestBlock || blk instanceof LoomBlock || blk instanceof StonecutterBlock
                    || blk instanceof BeehiveBlock || blk instanceof LecternBlock || blk instanceof DiodeBlock
                    || name.equals("jack_o_lantern") || name.equals("pumpkin")) {
                if (blk.defaultBlockState().hasProperty(BlockStateProperties.HORIZONTAL_FACING)) fam = 4;
            }
            int c0 = (fam & 31) | (isWall ? 32 : 0);
            int wpEnc = wp + 1;
            sb.append(B64_CUSTOM.charAt(c0));
            sb.append(B64_CUSTOM.charAt((wpEnc >>> 6) & 63));
            sb.append(B64_CUSTOM.charAt(wpEnc & 63));
        }
        Files.writeString(outPath, sb.toString(), StandardCharsets.US_ASCII);
        System.out.println("Wrote " + outPath + " (" + sb.length() + " B)");
    }

    static String shapeKey(VoxelShape sh) {
        if (sh.isEmpty()) return "EMPTY";
        StringBuilder sb = new StringBuilder();
        for (AABB a : sh.toAabbs()) {
            sb.append(Double.doubleToRawLongBits(a.minX)).append(',')
              .append(Double.doubleToRawLongBits(a.minY)).append(',')
              .append(Double.doubleToRawLongBits(a.minZ)).append(',')
              .append(Double.doubleToRawLongBits(a.maxX)).append(',')
              .append(Double.doubleToRawLongBits(a.maxY)).append(',')
              .append(Double.doubleToRawLongBits(a.maxZ)).append(';');
        }
        return sb.toString();
    }

    // 3. data/tables/light_tables.bin
    static void dumpLightTables(Path outBin) throws Exception {
        Direction[] dirs = {Direction.DOWN, Direction.UP, Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST};
        List<VoxelShape> shapes = new ArrayList<>();
        Map<String, Integer> shapeMap = new HashMap<>();
        shapes.add(Shapes.empty()); shapeMap.put(shapeKey(Shapes.empty()), 0);
        shapes.add(Shapes.block()); shapeMap.put(shapeKey(Shapes.block()), 1);

        List<int[]> tuples = new ArrayList<>();
        Map<String, Integer> tupleMap = new HashMap<>();
        int[] zeroTuple = {0, 0, 0, 0, 0, 0};
        tuples.add(zeroTuple); tupleMap.put(Arrays.toString(zeroTuple), 0);

        int nStates = Block.BLOCK_STATE_REGISTRY.size();
        int[] packed = new int[nStates];
        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            int em = st.getLightEmission() & 15;
            int damp = st.getLightDampening() & 15;
            if (!st.propagatesSkylightDown() && damp == 0) damp = 1;
            int tid = 0;
            if (st.canOcclude() && st.useShapeForLightOcclusion()) {
                int[] tup = new int[6];
                boolean allEmpty = true;
                for (int d = 0; d < 6; d++) {
                    VoxelShape fs = st.getFaceOcclusionShape(dirs[d]);
                    String sk = shapeKey(fs);
                    Integer idx = shapeMap.get(sk);
                    if (idx == null) {
                        idx = shapes.size();
                        shapes.add(fs);
                        shapeMap.put(sk, idx);
                    }
                    tup[d] = idx;
                    if (idx != 0) allEmpty = false;
                }
                if (!allEmpty) {
                    String tk = Arrays.toString(tup);
                    Integer tIdx = tupleMap.get(tk);
                    if (tIdx == null) {
                        tIdx = tuples.size();
                        tuples.add(tup);
                        tupleMap.put(tk, tIdx);
                    }
                    tid = tIdx;
                }
            }
            int isAir = st.isAir() ? 1 : 0;
            packed[sid] = em | (damp << 4) | ((tid & 63) << 8) | (isAir << 14);
        }

        int ns = shapes.size();
        long[] occMask = new long[ns];
        for (int a = 0; a < ns; a++) {
            long m = 0L;
            for (int b = 0; b < ns; b++) {
                if (Shapes.faceShapeOccludes(shapes.get(a), shapes.get(b))) m |= (1L << b);
            }
            occMask[a] = m;
        }

        ByteArrayOutputStream out = new ByteArrayOutputStream(nStates * 2 + 4096);
        putI32(out, 0x54474C43); // "CLGT"
        putI32(out, nStates);
        putI32(out, ns);
        putI32(out, tuples.size());
        for (int a = 0; a < ns; a++) putU64(out, occMask[a]);
        for (int[] tup : tuples) {
            for (int d = 0; d < 6; d++) out.write(tup[d] & 0xFF);
        }
        for (int sid = 0; sid < nStates; sid++) putU16(out, packed[sid]);
        Files.write(outBin, out.toByteArray());
        System.out.println("Wrote " + outBin + " (" + out.size() + " B, shapes=" + ns + ", tuples=" + tuples.size() + ")");
    }

    static int copyCommonProps(BlockState src, Block dstBlock) {
        BlockState dst = dstBlock.defaultBlockState();
        for (Property<?> prop : src.getProperties()) {
            if (dst.hasProperty(prop)) dst = copyPropUnchecked(src, dst, prop);
        }
        return Block.BLOCK_STATE_REGISTRY.getId(dst);
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    static BlockState copyPropUnchecked(BlockState src, BlockState dst, Property prop) {
        return dst.setValue(prop, src.getValue(prop));
    }

    // 4. data/classic_state_tables.bin
    @SuppressWarnings("unchecked")
    static void dumpClassicStateTables(Map<String, Set<String>> tags, Path outPath) throws Exception {
        Field repF = BlackstoneReplaceProcessor.class.getDeclaredField("replacements");
        repF.setAccessible(true);
        Map<Block, Block> bsMap = (Map<Block, Block>) repF.get(BlackstoneReplaceProcessor.INSTANCE);

        Set<String> tagLeaves = tags.getOrDefault("leaves", Set.of());
        Set<String> tagPlanks = tags.getOrDefault("planks", Set.of());
        Set<String> tagLogs = tags.getOrDefault("logs", Set.of());
        Set<String> tagWoodenFences = tags.getOrDefault("wooden_fences", Set.of());
        Set<String> tagFences = tags.getOrDefault("fences", Set.of());
        Set<String> tagStoneBricks = tags.getOrDefault("stone_bricks", Set.of());
        Set<String> tagFeaturesCannotReplace = tags.getOrDefault("features_cannot_replace", Set.of());
        Set<String> tagDragonImmune = tags.getOrDefault("dragon_immune", Set.of());
        Set<String> tagReplaceable = tags.getOrDefault("replaceable", Set.of());
        Set<String> tagSand = tags.getOrDefault("sand", Set.of());
        Set<String> tagIce = tags.getOrDefault("ice", Set.of());
        Set<String> tagShulkerBoxes = tags.getOrDefault("shulker_boxes", Set.of());

        VoxelShape WALL_POST_TEST = Block.box(7.0, 0.0, 7.0, 9.0, 16.0, 9.0);
        VoxelShape WALL_NORTH_TEST = Block.box(7.0, 0.0, 0.0, 9.0, 16.0, 9.0);
        VoxelShape WALL_SOUTH_TEST = Block.box(7.0, 0.0, 7.0, 9.0, 16.0, 16.0);
        VoxelShape WALL_WEST_TEST = Block.box(0.0, 0.0, 7.0, 9.0, 16.0, 9.0);
        VoxelShape WALL_EAST_TEST = Block.box(7.0, 0.0, 7.0, 16.0, 16.0, 9.0);

        Direction[] faceDirs = {Direction.SOUTH, Direction.WEST, Direction.NORTH, Direction.EAST, Direction.DOWN, Direction.UP};
        Rotation[] rots = {Rotation.NONE, Rotation.CLOCKWISE_90, Rotation.CLOCKWISE_180, Rotation.COUNTERCLOCKWISE_90};
        Mirror[] mirs = {Mirror.NONE, Mirror.LEFT_RIGHT, Mirror.FRONT_BACK};

        int nStates = Block.BLOCK_STATE_REGISTRY.size();
        ByteArrayOutputStream out = new ByteArrayOutputStream(nStates * 37 + 4);
        putI32(out, nStates);

        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            Block blk = st.getBlock();
            int bid = BuiltInRegistries.BLOCK.getId(blk);
            String bname = BuiltInRegistries.BLOCK.getKey(blk).getPath();

            for (Rotation r : rots) putU16(out, Block.BLOCK_STATE_REGISTRY.getId(st.rotate(r)));
            for (Mirror m : mirs) putU16(out, Block.BLOCK_STATE_REGISTRY.getId(st.mirror(m)));

            int wlId = sid;
            if (st.hasProperty(BlockStateProperties.WATERLOGGED)) {
                wlId = Block.BLOCK_STATE_REGISTRY.getId(st.setValue(BlockStateProperties.WATERLOGGED, Boolean.TRUE));
            }
            putU16(out, wlId);
            putU16(out, bid);

            int bsId = 65535;
            Block bsDst = bsMap.get(blk);
            if (bsDst != null) bsId = copyCommonProps(st, bsDst);
            putU16(out, bsId);

            int mossyId = 65535;
            if (blk instanceof StairBlock) mossyId = copyCommonProps(st, Blocks.MOSSY_STONE_BRICK_STAIRS);
            else if (blk instanceof SlabBlock) mossyId = copyCommonProps(st, Blocks.MOSSY_STONE_BRICK_SLAB);
            else if (blk instanceof WallBlock) mossyId = copyCommonProps(st, Blocks.MOSSY_STONE_BRICK_WALL);
            putU16(out, mossyId);

            int faceFull = 0;
            VoxelShape csh = st.getCollisionShape(EmptyBlockGetter.INSTANCE, BlockPos.ZERO);
            for (int d = 0; d < 6; d++) {
                if (Block.isFaceFull(csh, faceDirs[d])) faceFull |= (1 << d);
            }
            out.write(faceFull);

            int stairMeta = 0;
            int stairBase = 0;
            if (blk instanceof StairBlock) {
                Direction f = st.getValue(StairBlock.FACING);
                int f2d = f.get2DDataValue();
                int htop = st.getValue(StairBlock.HALF) == Half.TOP ? 1 : 0;
                int shp = st.getValue(StairBlock.SHAPE).ordinal();
                stairMeta = 0x80 | f2d | (htop << 2) | (shp << 3);
                stairBase = Block.BLOCK_STATE_REGISTRY.getId(st.setValue(StairBlock.SHAPE, StairsShape.STRAIGHT));
            }
            out.write(stairMeta);
            putU16(out, stairBase);

            int crossKind = 0;
            int crossBase = 0;
            if (blk instanceof FenceBlock) {
                crossKind = tagWoodenFences.contains(bname) ? 1 : 2;
                crossBase = Block.BLOCK_STATE_REGISTRY.getId(
                        st.setValue(CrossCollisionBlock.NORTH, false)
                          .setValue(CrossCollisionBlock.EAST, false)
                          .setValue(CrossCollisionBlock.SOUTH, false)
                          .setValue(CrossCollisionBlock.WEST, false));
            } else if (blk instanceof IronBarsBlock) {
                crossKind = 3;
                crossBase = Block.BLOCK_STATE_REGISTRY.getId(
                        st.setValue(CrossCollisionBlock.NORTH, false)
                          .setValue(CrossCollisionBlock.EAST, false)
                          .setValue(CrossCollisionBlock.SOUTH, false)
                          .setValue(CrossCollisionBlock.WEST, false));
            }
            out.write(crossKind);
            putU16(out, crossBase);

            int smask = 0;
            for (int d = 0; d < 4; d++) {
                if (st.isFaceSturdy(EmptyBlockGetter.INSTANCE, BlockPos.ZERO, faceDirs[d])) smask |= (1 << d);
            }
            boolean isEx = tagLeaves.contains(bname) || blk == Blocks.BARRIER || blk == Blocks.CARVED_PUMPKIN
                    || blk == Blocks.JACK_O_LANTERN || blk == Blocks.MELON || blk == Blocks.PUMPKIN
                    || tagShulkerBoxes.contains(bname);
            if (isEx) smask |= 16;
            if (blk instanceof FenceGateBlock) {
                Direction.Axis ax = st.getValue(FenceGateBlock.FACING).getAxis();
                if (ax == Direction.Axis.Z) smask |= 32; else smask |= 64;
            }
            out.write(smask);

            FluidState fst = st.getFluidState();
            int fl = 0;
            if (st.isAir()) fl |= (1 << 0);
            if (st.isSolidRender()) fl |= (1 << 1);
            if (st.liquid()) fl |= (1 << 2);
            if (fst.getType() == Fluids.WATER) fl |= (1 << 3);
            if (fst.getType() == Fluids.LAVA) fl |= (1 << 4);
            if (tagReplaceable.contains(bname)) fl |= (1 << 5);
            if (tagFeaturesCannotReplace.contains(bname)) fl |= (1 << 6);
            if (st.hasProperty(BlockStateProperties.WATERLOGGED)) fl |= (1 << 7);
            if (blk instanceof StairBlock) fl |= (1 << 8);
            if (blk instanceof SlabBlock) fl |= (1 << 9);
            if (blk instanceof WallBlock) fl |= (1 << 10);
            if (blk instanceof FenceBlock || tagFences.contains(bname)) fl |= (1 << 11);
            if (blk == Blocks.CHEST || blk == Blocks.TRAPPED_CHEST) fl |= (1 << 12);
            if (blk == Blocks.DISPENSER) fl |= (1 << 13);
            if (blk == Blocks.STRUCTURE_BLOCK) fl |= (1 << 14);
            if (blk == Blocks.JIGSAW) fl |= (1 << 15);
            if (tagFeaturesCannotReplace.contains(bname) || tagDragonImmune.contains(bname)
                    || blk == Blocks.BARRIER || blk == Blocks.LIGHT || blk == Blocks.MOVING_PISTON
                    || blk == Blocks.END_GATEWAY || blk == Blocks.END_PORTAL || blk == Blocks.END_PORTAL_FRAME
                    || blk == Blocks.CHEST || blk == Blocks.IRON_BARS || blk == Blocks.SPAWNER
                    || blk == Blocks.STRUCTURE_BLOCK || blk == Blocks.JIGSAW || blk == Blocks.TRIAL_SPAWNER
                    || blk == Blocks.VAULT || blk == Blocks.TEST_BLOCK || blk == Blocks.TEST_INSTANCE_BLOCK) fl |= (1 << 16);
            if (st.isCollisionShapeFullBlock(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)) fl |= (1 << 17);
            if (st.isSolid()) fl |= (1 << 18);
            if (tagLeaves.contains(bname)) fl |= (1 << 19);
            if (fst.getType() == Fluids.WATER && fst.isSource()) fl |= (1 << 20);
            if (tagPlanks.contains(bname) || tagLogs.contains(bname)) fl |= (1 << 21);
            if (tagStoneBricks.contains(bname)) fl |= (1 << 22);
            if (blk == Blocks.WATER) fl |= (1 << 23);
            if (blk == Blocks.LAVA) fl |= (1 << 24);
            if (blk == Blocks.CAVE_AIR || blk == Blocks.VOID_AIR) fl |= (1 << 25);
            if (tagSand.contains(bname)) fl |= (1 << 26);
            if (tagIce.contains(bname)) fl |= (1 << 27);
            if (Block.isShapeFullBlock(st.getShape(EmptyBlockGetter.INSTANCE, BlockPos.ZERO, CollisionContext.empty()))) fl |= (1 << 28);
            if (blk == Blocks.STONE_BRICKS || blk == Blocks.MOSSY_STONE_BRICKS || blk == Blocks.CRACKED_STONE_BRICKS) fl |= (1 << 29);
            if (blk == Blocks.OBSIDIAN) fl |= (1 << 30);
            if (blk instanceof LiquidBlockContainer) fl |= (1 << 31);
            putI32(out, fl);

            int wallBase = 0;
            int wallTopMask = 0;
            if (blk instanceof WallBlock) {
                wallBase = Block.BLOCK_STATE_REGISTRY.getId(
                        st.setValue(WallBlock.UP, true)
                          .setValue(WallBlock.NORTH, WallSide.NONE)
                          .setValue(WallBlock.EAST, WallSide.NONE)
                          .setValue(WallBlock.SOUTH, WallSide.NONE)
                          .setValue(WallBlock.WEST, WallSide.NONE));
                if (st.getValue(WallBlock.UP)) wallTopMask |= 32;
            }
            VoxelShape topFace = csh.getFaceShape(Direction.DOWN);
            if (!Shapes.joinIsNotEmpty(WALL_NORTH_TEST, topFace, net.minecraft.world.phys.shapes.BooleanOp.ONLY_FIRST)) wallTopMask |= 1;
            if (!Shapes.joinIsNotEmpty(WALL_EAST_TEST, topFace, net.minecraft.world.phys.shapes.BooleanOp.ONLY_FIRST)) wallTopMask |= 2;
            if (!Shapes.joinIsNotEmpty(WALL_SOUTH_TEST, topFace, net.minecraft.world.phys.shapes.BooleanOp.ONLY_FIRST)) wallTopMask |= 4;
            if (!Shapes.joinIsNotEmpty(WALL_WEST_TEST, topFace, net.minecraft.world.phys.shapes.BooleanOp.ONLY_FIRST)) wallTopMask |= 8;
            if (st.is(BlockTags.WALL_POST_OVERRIDE) || !Shapes.joinIsNotEmpty(WALL_POST_TEST, topFace, net.minecraft.world.phys.shapes.BooleanOp.ONLY_FIRST)) wallTopMask |= 16;
            putU16(out, wallBase);
            out.write(wallTopMask);
        }
        Files.write(outPath, out.toByteArray());
        System.out.println("Wrote " + outPath + " (" + out.size() + " B)");
    }

    // 5. data/tables/fluids_fire_tables.bin
    @SuppressWarnings("unchecked")
    static void dumpFluidsFireTables(Map<String, Set<String>> tags, Path outPath) throws Exception {
        FireBlock fireBlk = (FireBlock) Blocks.FIRE;
        Field igF = FireBlock.class.getDeclaredField("igniteOdds");
        igF.setAccessible(true);
        Object2IntMap<Block> igMap = (Object2IntMap<Block>) igF.get(fireBlk);
        Field buF = FireBlock.class.getDeclaredField("burnOdds");
        buF.setAccessible(true);
        Object2IntMap<Block> buMap = (Object2IntMap<Block>) buF.get(fireBlk);

        Set<String> infOw = tags.getOrDefault("infiniburn_overworld", Set.of());
        Set<String> infNe = tags.getOrDefault("infiniburn_nether", Set.of());
        Set<String> iceTag = tags.getOrDefault("ice", Set.of());

        ByteArrayOutputStream out = new ByteArrayOutputStream(200_000);
        for (int lvl = 0; lvl < 16; lvl++) {
            putU16(out, Block.BLOCK_STATE_REGISTRY.getId(Blocks.WATER.defaultBlockState().setValue(LiquidBlock.LEVEL, lvl)));
        }
        for (int lvl = 0; lvl < 16; lvl++) {
            putU16(out, Block.BLOCK_STATE_REGISTRY.getId(Blocks.LAVA.defaultBlockState().setValue(LiquidBlock.LEVEL, lvl)));
        }
        // fire_ids[age * 32 + mask]: mask bits 0=N, 1=E, 2=S, 3=W, 4=UP
        for (int age = 0; age < 16; age++) {
            for (int mask = 0; mask < 32; mask++) {
                BlockState fs = Blocks.FIRE.defaultBlockState()
                        .setValue(FireBlock.AGE, age)
                        .setValue(FireBlock.NORTH, (mask & 1) != 0)
                        .setValue(FireBlock.EAST, (mask & 2) != 0)
                        .setValue(FireBlock.SOUTH, (mask & 4) != 0)
                        .setValue(FireBlock.WEST, (mask & 8) != 0)
                        .setValue(FireBlock.UP, (mask & 16) != 0);
                putU16(out, Block.BLOCK_STATE_REGISTRY.getId(fs));
            }
        }

        int nBlocks = BuiltInRegistries.BLOCK.size();
        for (int bid = 0; bid < nBlocks; bid++) {
            Block blk = BuiltInRegistries.BLOCK.byId(bid);
            String bname = BuiltInRegistries.BLOCK.getKey(blk).getPath();
            int ig = igMap.getOrDefault(blk, 0);
            int bu = buMap.getOrDefault(blk, 0);
            int bf = 0;
            if (infOw.contains(bname)) bf |= 1;
            if (infNe.contains(bname)) bf |= 2;
            if (blk instanceof TntBlock) bf |= 4;
            if (blk == Blocks.ICE || blk == Blocks.FROSTED_ICE || blk == Blocks.BRITTLE_ICE) bf |= 8;
            if (blk == Blocks.SOUL_SOIL) bf |= 16;
            if (blk == Blocks.BLUE_ICE) bf |= 32;
            if (blk instanceof LiquidBlockContainer) bf |= 64;
            if (blk instanceof LiquidBlock) bf |= 128;
            out.write(ig & 0xFF);
            out.write(bu & 0xFF);
            putU16(out, bf);
        }

        Method canHoldAnyM = FlowingFluid.class.getDeclaredMethod("canHoldAnyFluid", BlockState.class);
        canHoldAnyM.setAccessible(true);
        Method canHoldSpecM = FlowingFluid.class.getDeclaredMethod("canHoldSpecificFluid", BlockGetter.class, BlockPos.class, BlockState.class, FluidState.class);
        canHoldSpecM.setAccessible(true);
        FluidState waterFlow = Fluids.WATER.getFlowing(1);
        FluidState lavaFlow = Fluids.LAVA.getFlowing(1);

        int nStates = Block.BLOCK_STATE_REGISTRY.size();
        List<int[]> runs = new ArrayList<>();
        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            Block blk = st.getBlock();
            int bid = BuiltInRegistries.BLOCK.getId(blk);
            FluidState fst = st.getFluidState();
            int fkind = 0;
            if (fst.getType() == Fluids.WATER) fkind = 1;
            else if (fst.getType() == Fluids.LAVA) fkind = 2;
            int famt = fst.getAmount() & 15;
            int fsrc = fst.isSource() ? 1 : 0;
            int fpack = ((fkind & 3) << 5) | (fsrc << 4) | famt;

            int sf = 0;
            if (st.isAir()) sf |= 1;
            if (st.isSolid()) sf |= 2;
            if (st.isFaceSturdy(EmptyBlockGetter.INSTANCE, BlockPos.ZERO, Direction.UP)) sf |= 4;
            boolean wl = st.hasProperty(BlockStateProperties.WATERLOGGED) && st.getValue(BlockStateProperties.WATERLOGGED);
            if (wl) sf |= 8;
            boolean canHoldAny = (Boolean) canHoldAnyM.invoke(null, st);
            if (canHoldAny) {
                sf |= 16;
                if ((Boolean) canHoldSpecM.invoke(null, EmptyBlockGetter.INSTANCE, BlockPos.ZERO, st, waterFlow)) sf |= 32;
                if ((Boolean) canHoldSpecM.invoke(null, EmptyBlockGetter.INSTANCE, BlockPos.ZERO, st, lavaFlow)) sf |= 64;
            } else {
                sf |= 128;
            }
            int wlDelta = 0;
            if (st.hasProperty(BlockStateProperties.WATERLOGGED) && !wl) {
                int tgt = Block.BLOCK_STATE_REGISTRY.getId(st.setValue(BlockStateProperties.WATERLOGGED, Boolean.TRUE));
                wlDelta = tgt - sid;
            }
            if (!runs.isEmpty()) {
                int[] last = runs.get(runs.size() - 1);
                if (last[0] == bid && last[1] == fpack && last[2] == sf && last[3] == wlDelta && last[4] < 65535) {
                    last[4]++;
                    continue;
                }
            }
            runs.add(new int[]{bid, fpack, sf, wlDelta, 1});
        }
        putI32(out, runs.size());
        for (int[] r : runs) {
            putU16(out, r[0]);
            out.write(r[1] & 0xFF);
            out.write(r[2] & 0xFF);
            putU16(out, r[3] & 0xFFFF);
            putU16(out, r[4]);
        }
        Files.write(outPath, out.toByteArray());
        System.out.println("Wrote " + outPath + " (" + out.size() + " B, runs=" + runs.size() + ")");
    }

    // 6. data/tables/path_tables.bin
    static void dumpPathTables(Path outPath) throws Exception {
        Method getPt = WalkNodeEvaluator.class.getDeclaredMethod("getPathTypeFromState", BlockGetter.class, BlockPos.class);
        getPt.setAccessible(true);

        PathType[] pts = PathType.values();
        int nStates = Block.BLOCK_STATE_REGISTRY.size();

        List<int[]> runs = new ArrayList<>();
        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            BlockGetter bg = singleStateGetter(st);
            PathType pt;
            try {
                pt = (PathType) getPt.invoke(null, bg, BlockPos.ZERO);
            } catch (Throwable t) {
                pt = st.isSolid() ? PathType.BLOCKED : PathType.OPEN;
            }
            VoxelShape cs = st.getCollisionShape(bg, BlockPos.ZERO);
            double maxY = cs.isEmpty() ? 0.0 : cs.max(Direction.Axis.Y);
            int myQ = Math.max(0, Math.min(255, (int) Math.round(maxY * 64.0)));
            FluidState fst = st.getFluidState();
            int fl = 0;
            if (!cs.isEmpty()) fl |= 1;
            if (fst.getType() == Fluids.WATER) fl |= 2;
            if (fst.getType() == Fluids.WATER) fl |= 4;
            if (st.isAir()) fl |= 8;
            if (st.isPathfindable(PathComputationType.WATER)) fl |= 16;
            if (fst.isEmpty()) fl |= 32;
            int pto = pt.ordinal();
            if (!runs.isEmpty()) {
                int[] last = runs.get(runs.size() - 1);
                if (last[1] == pto && last[2] == myQ && last[3] == fl && last[0] < 65535) {
                    last[0]++;
                    continue;
                }
            }
            runs.add(new int[]{1, pto, myQ, fl});
        }

        ByteArrayOutputStream out = new ByteArrayOutputStream(runs.size() * 5 + 256);
        putI32(out, nStates);
        out.write(pts.length & 0xFF);
        for (PathType pt : pts) putF32(out, pt.getMalus());
        putI32(out, runs.size());
        for (int[] r : runs) {
            putU16(out, r[0]);
            out.write(r[1] & 0xFF);
            out.write(r[2] & 0xFF);
            out.write(r[3] & 0xFF);
        }
        Files.write(outPath, out.toByteArray());
        System.out.println("Wrote " + outPath + " (" + out.size() + " B, runs=" + runs.size() + ")");
    }

    // 7. data/tables/collision_tables.bin (self-describing binary format v2)
    static void dumpCollisionTables(Map<String, Set<String>> tags, Path outPath) throws Exception {
        Set<String> tagClimbable = tags.getOrDefault("climbable", Set.of());
        Set<String> tagFences = tags.getOrDefault("fences", Set.of());
        Set<String> tagWalls = tags.getOrDefault("walls", Set.of());
        Set<String> tagFenceGates = tags.getOrDefault("fence_gates", Set.of());

        int nBlocks = BuiltInRegistries.BLOCK.size();
        int nStates = Block.BLOCK_STATE_REGISTRY.size();

        List<double[]> boxes = new ArrayList<>();
        List<int[]> shapes = new ArrayList<>();
        Map<String, Integer> shapeIdx = new HashMap<>();
        shapes.add(new int[]{0, 0});
        shapeIdx.put("EMPTY", 0);

        List<int[]> stateRuns = new ArrayList<>();
        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            Block blk = st.getBlock();
            int bid = BuiltInRegistries.BLOCK.getId(blk);
            VoxelShape cs = st.getCollisionShape(EmptyBlockGetter.INSTANCE, BlockPos.ZERO);
            String sk = shapeKey(cs);
            Integer shId = shapeIdx.get(sk);
            if (shId == null) {
                shId = shapes.size();
                List<AABB> aabbs = cs.toAabbs();
                int start = boxes.size();
                for (AABB a : aabbs) {
                    boxes.add(new double[]{a.minX, a.minY, a.minZ, a.maxX, a.maxY, a.maxZ});
                }
                shapes.add(new int[]{start, aabbs.size()});
                shapeIdx.put(sk, shId);
            }
            FluidState fst = st.getFluidState();
            int fkind = 0;
            if (fst.getType() == Fluids.WATER) fkind = 1;
            else if (fst.getType() == Fluids.LAVA) fkind = 2;
            int fh9 = fst.isEmpty() ? 0 : Math.min(9, Math.max(1, (int) Math.round(fst.getOwnHeight() * 9.0)));
            int suff = st.isSuffocating(EmptyBlockGetter.INSTANCE, BlockPos.ZERO) ? 1 : 0;

            int w0 = (bid & 0xFFFF) | ((shId & 0xFFFF) << 16);
            int w1Base = (fkind & 15) | ((suff & 15) << 4) | ((fh9 & 255) << 8);
            if (!stateRuns.isEmpty()) {
                int[] last = stateRuns.get(stateRuns.size() - 1);
                if (last[0] == w0 && last[1] == w1Base && last[2] < 65535) {
                    last[2]++;
                    continue;
                }
            }
            stateRuns.add(new int[]{w0, w1Base, 1});
        }

        ByteArrayOutputStream out = new ByteArrayOutputStream(300_000);
        putI32(out, 0x4C4F4343); // "CCOL"
        putI32(out, shapes.size());
        putI32(out, boxes.size());
        putI32(out, nBlocks);
        putI32(out, nStates);
        for (int[] sh : shapes) {
            putU16(out, sh[0]);
            putU16(out, sh[1]);
        }
        for (double[] bx : boxes) {
            for (int k = 0; k < 6; k++) putF64(out, bx[k]);
        }
        for (int bid = 0; bid < nBlocks; bid++) {
            Block blk = BuiltInRegistries.BLOCK.byId(bid);
            String bname = BuiltInRegistries.BLOCK.getKey(blk).getPath();
            float friction = blk.getFriction();
            float speedF = blk.getSpeedFactor();
            float jumpF = blk.getJumpFactor();
            float bounce = 0.0f;
            float fallRed = 0.0f;
            float fallMult = 1.0f;
            int flags = 0;
            if (tagClimbable.contains(bname)) flags |= 1;
            if (blk == Blocks.COBWEB) flags |= 2;
            if (blk == Blocks.SWEET_BERRY_BUSH) { flags |= 4; fallMult = 0.0f; }
            if (blk == Blocks.POWDER_SNOW) { flags |= 8; fallMult = 0.0f; }
            if (blk == Blocks.BUBBLE_COLUMN) flags |= 16;
            if (blk == Blocks.CACTUS) flags |= 64;
            if (blk == Blocks.MAGMA_BLOCK) flags |= 128;
            if (blk instanceof BaseFireBlock) flags |= 256;
            if (blk instanceof SlimeBlock) { flags |= (4096 | 512); bounce = 1.0f; fallMult = 0.0f; }
            if (blk instanceof HoneyBlock) { flags |= (2048 | 512); fallMult = 0.2f; }
            if (blk instanceof BedBlock) { flags |= (8192 | 512); bounce = 0.66f; fallMult = 0.5f; }
            if (blk instanceof HayBlock) { flags |= 16384; fallMult = 0.2f; }
            if (tagFences.contains(bname) || tagWalls.contains(bname) || tagFenceGates.contains(bname)) flags |= 1024;
            if (blk.defaultBlockState().isSuffocating(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)) flags |= 32768;

            putF32(out, friction);
            putF32(out, speedF);
            putF32(out, jumpF);
            putF32(out, bounce);
            putF32(out, fallRed);
            putF32(out, fallMult);
            putI32(out, flags);
        }
        putI32(out, stateRuns.size());
        for (int[] r : stateRuns) {
            putI32(out, r[0]);
            putI32(out, r[1] | ((r[2] & 0xFFFF) << 16));
        }
        Files.write(outPath, out.toByteArray());
        System.out.println("Wrote " + outPath + " (" + out.size() + " B, shapes=" + shapes.size() + ", boxes=" + boxes.size() + ")");
    }

    // 8. data/tables/block_meta.bin (self-describing binary replacing 5 .dat files)
    static void dumpBlockMeta(Map<String, Set<String>> tags, Path outPath, List<String> propNameOrder) throws Exception {
        Set<String> pick = tags.getOrDefault("mineable/pickaxe", Set.of());
        Set<String> axe = tags.getOrDefault("mineable/axe", Set.of());
        Set<String> shov = tags.getOrDefault("mineable/shovel", Set.of());
        Set<String> hoe = tags.getOrDefault("mineable/hoe", Set.of());
        Set<String> swordEff = tags.getOrDefault("sword_efficient", Set.of());
        Set<String> swordInst = tags.getOrDefault("sword_instantly_mines", Set.of());
        Set<String> wool = tags.getOrDefault("wool", Set.of());
        Set<String> leaves = tags.getOrDefault("leaves", Set.of());
        Set<String> needStone = tags.getOrDefault("needs_stone_tool", Set.of());
        Set<String> needIron = tags.getOrDefault("needs_iron_tool", Set.of());
        Set<String> needDiam = tags.getOrDefault("needs_diamond_tool", Set.of());

        Map<String, Integer> pnameToId = new HashMap<>();
        for (int i = 0; i < propNameOrder.size(); i++) pnameToId.put(propNameOrder.get(i), i);

        int nBlocks = BuiltInRegistries.BLOCK.size();
        int nStates = Block.BLOCK_STATE_REGISTRY.size();

        // Build per-block metadata and prop_entries matching BlockStateDefinition order
        List<int[]> propEntries = new ArrayList<>(); // [prop_def_id, pname_id, num_vals, stride]
        List<String> propDefs = new ArrayList<>();
        Map<String, Integer> propDefMap = new HashMap<>();

        ByteArrayOutputStream blkOut = new ByteArrayOutputStream(nBlocks * 24);
        int[] stateBlockId = new int[nStates];
        for (int bid = 0; bid < nBlocks; bid++) {
            Block blk = BuiltInRegistries.BLOCK.byId(bid);
            String bname = BuiltInRegistries.BLOCK.getKey(blk).getPath();
            List<BlockState> sts = blk.getStateDefinition().getPossibleStates();
            int firstSt = Block.BLOCK_STATE_REGISTRY.getId(sts.get(0));
            int stCnt = sts.size();
            int defSt = Block.BLOCK_STATE_REGISTRY.getId(blk.defaultBlockState());
            for (int k = 0; k < stCnt; k++) stateBlockId[firstSt + k] = bid;

            float blast = blk.getExplosionResistance();
            int mm = 0;
            if (pick.contains(bname)) mm |= 1;
            if (axe.contains(bname)) mm |= 2;
            if (shov.contains(bname)) mm |= 4;
            if (hoe.contains(bname)) mm |= 8;
            if (swordEff.contains(bname)) mm |= 16;
            if (swordInst.contains(bname)) mm |= 32;
            if (wool.contains(bname)) mm |= 64;
            if (leaves.contains(bname)) mm |= 128;

            int tier = 0;
            if (needDiam.contains(bname)) tier = 3;
            else if (needIron.contains(bname)) tier = 2;
            else if (needStone.contains(bname)) tier = 1;

            int shears = 0;
            if (blk == Blocks.COBWEB || leaves.contains(bname)) shears = 3; // 15.0x
            else if (wool.contains(bname)) shears = 2; // 5.0x
            else if (blk == Blocks.VINE || blk == Blocks.GLOW_LICHEN) shears = 1; // 2.0x

            PushReaction pr = blk.defaultBlockState().getPistonPushReaction();
            int prCode = switch (pr) {
                case PUSH_PULL -> 0;
                case POPPED -> 1;
                case IMMOVEABLE -> 2;
                case IGNORE_ENTITY -> 3;
                case PUSH -> 4;
            };
            int extra = prCode;
            if (blk == Blocks.SLIME_BLOCK) extra |= 8;
            if (blk == Blocks.HONEY_BLOCK) extra |= 16;
            if (blk == Blocks.COBWEB) extra |= 32;

            List<Property<?>> props = new ArrayList<>(blk.getStateDefinition().getProperties());
            int pStart = propEntries.size();
            int stride = stCnt;
            for (Property<?> prop : props) {
                Collection<?> vals = prop.getPossibleValues();
                int nv = vals.size();
                stride = stride / nv;
                StringBuilder defSb = new StringBuilder(prop.getName()).append('=');
                boolean first = true;
                for (Object v : vals) {
                    if (!first) defSb.append(',');
                    first = false;
                    defSb.append(propValName(prop, v));
                }
                String defStr = defSb.toString();
                Integer defId = propDefMap.get(defStr);
                if (defId == null) {
                    defId = propDefs.size();
                    propDefs.add(defStr);
                    propDefMap.put(defStr, defId);
                }
                int pid = pnameToId.getOrDefault(prop.getName(), 255);
                propEntries.add(new int[]{defId, pid, nv, stride});
            }

            putU16(blkOut, firstSt);
            putU16(blkOut, stCnt);
            putU16(blkOut, defSt);
            putF32(blkOut, blast);
            blkOut.write(mm & 0xFF);
            blkOut.write(tier & 0xFF);
            blkOut.write(shears & 0xFF);
            blkOut.write(extra & 0xFF);
            putU16(blkOut, pStart);
            blkOut.write(props.size() & 0xFF);
        }

        Direction[] dirs = {Direction.DOWN, Direction.UP, Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST};
        ByteArrayOutputStream stOut = new ByteArrayOutputStream(nStates * 10);
        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            int bid = stateBlockId[sid];
            float hard = st.getDestroySpeed(EmptyBlockGetter.INSTANCE, BlockPos.ZERO);
            int fl = 0;
            if (st.requiresCorrectToolForDrops()) fl |= 1;
            if (st.isAir()) fl |= 2;
            if (st.canBeReplaced()) fl |= 4;
            if (st.isRedstoneConductor(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)) fl |= 8;
            if (st.isSignalSource()) fl |= 16;
            if (st.isCollisionShapeFullBlock(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)) fl |= 32;
            int wlTog = sid;
            if (st.hasProperty(BlockStateProperties.WATERLOGGED)) {
                fl |= 128;
                boolean wl = st.getValue(BlockStateProperties.WATERLOGGED);
                if (wl) fl |= 64;
                wlTog = Block.BLOCK_STATE_REGISTRY.getId(st.setValue(BlockStateProperties.WATERLOGGED, !wl));
            }
            int smask = 0;
            for (int d = 0; d < 6; d++) {
                if (st.isFaceSturdy(EmptyBlockGetter.INSTANCE, BlockPos.ZERO, dirs[d])) smask |= (1 << d);
            }
            putU16(stOut, bid);
            putF32(stOut, hard);
            stOut.write(fl & 0xFF);
            stOut.write(smask & 0xFF);
            putU16(stOut, wlTog);
        }

        ByteArrayOutputStream out = new ByteArrayOutputStream(500_000);
        putI32(out, 0x544D4243); // "CBMT"
        putI32(out, nBlocks);
        putI32(out, nStates);
        putI32(out, propEntries.size());
        out.write(blkOut.toByteArray());
        out.write(stOut.toByteArray());
        for (int[] pe : propEntries) {
            putU16(out, pe[0]);
            out.write(pe[1] & 0xFF);
            out.write(pe[2] & 0xFF);
            putU16(out, pe[3]);
        }
        Files.write(outPath, out.toByteArray());
        System.out.println("Wrote " + outPath + " (" + out.size() + " B, blocks=" + nBlocks + ", states=" + nStates + ", props=" + propEntries.size() + ")");
    }

    @SuppressWarnings({"unchecked", "rawtypes"})
    static String propValName(Property p, Object v) {
        return p.getName((Comparable) v);
    }

    // 9. data/tables/item_tables.bin
    static void dumpItemTables(Path innerJar, Map<String, Set<String>> itemTags, Path outPath) throws Exception {
        Set<String> swords = itemTags.getOrDefault("swords", Set.of());
        Set<String> axes = itemTags.getOrDefault("axes", Set.of());
        Set<String> picks = itemTags.getOrDefault("pickaxes", Set.of());
        Set<String> shovs = itemTags.getOrDefault("shovels", Set.of());
        Set<String> hoes = itemTags.getOrDefault("hoes", Set.of());
        Set<String> spears = itemTags.getOrDefault("spears", Set.of());

        int nItems = BuiltInRegistries.ITEM.size();
        List<byte[]> profList = new ArrayList<>();
        Map<String, Integer> profMap = new HashMap<>();
        int[] itemProfIdx = new int[nItems];

        for (int iid = 0; iid < nItems; iid++) {
            Item it = BuiltInRegistries.ITEM.byId(iid);
            String iname = BuiltInRegistries.ITEM.getKey(it).getPath();
            DataComponentMap cm = it.components();
            int maxStack = (it == Items.AIR) ? 1 : cm.getOrDefault(DataComponents.MAX_STACK_SIZE, 64);
            int maxDmg = cm.getOrDefault(DataComponents.MAX_DAMAGE, 0);

            int eqSlot = 0;
            Equippable eq = cm.get(DataComponents.EQUIPPABLE);
            if (eq != null) {
                eqSlot = switch (eq.slot()) {
                    case FEET -> 1;
                    case LEGS -> 2;
                    case CHEST -> 3;
                    case HEAD -> 4;
                    case BODY -> 5;
                    default -> 0;
                };
            }

            float atkDmg = 0.0f, atkSpd = 0.0f, armor = 0.0f, tough = 0.0f, kbRes = 0.0f;
            ItemAttributeModifiers mods = cm.get(DataComponents.ATTRIBUTE_MODIFIERS);
            if (mods != null) {
                for (ItemAttributeModifiers.Entry e : mods.modifiers()) {
                    Holder<Attribute> attr = e.attribute();
                    double amt = e.modifier().amount();
                    if (attr.equals(Attributes.ATTACK_DAMAGE)) atkDmg += (float) amt;
                    else if (attr.equals(Attributes.ATTACK_SPEED)) atkSpd += (float) amt;
                    else if (attr.equals(Attributes.ARMOR)) armor += (float) amt;
                    else if (attr.equals(Attributes.ARMOR_TOUGHNESS)) tough += (float) amt;
                    else if (attr.equals(Attributes.KNOCKBACK_RESISTANCE)) kbRes += (float) amt;
                }
            }

            int foodNut = 0, foodAlways = 0;
            float foodSat = 0.0f;
            FoodProperties fp = cm.get(DataComponents.FOOD);
            if (fp != null) {
                foodNut = fp.nutrition();
                foodAlways = fp.canAlwaysEat() ? 1 : 0;
                foodSat = fp.saturation();
            }

            int enchVal = 0;
            Enchantable en = cm.get(DataComponents.ENCHANTABLE);
            if (en != null) enchVal = en.value();

            int fl = 0;
            if (swords.contains(iname)) fl |= 1;
            if (axes.contains(iname)) fl |= 2;
            if (picks.contains(iname)) fl |= 4;
            if (shovs.contains(iname)) fl |= 8;
            if (hoes.contains(iname)) fl |= 16;
            if (it instanceof MaceItem) fl |= 32;
            if (spears.contains(iname)) fl |= 64;
            if (it instanceof TridentItem) fl |= 128;
            if (it instanceof BowItem) fl |= 256;
            if (it instanceof CrossbowItem) fl |= 512;
            if (it instanceof ShieldItem) fl |= 1024;
            if (fp != null) fl |= 2048;
            if (en != null) fl |= 4096;

            ByteArrayOutputStream rec = new ByteArrayOutputStream(36);
            rec.write(maxStack & 0xFF);
            rec.write(eqSlot & 0xFF);
            putU16(rec, maxDmg);
            putF32(rec, atkDmg);
            putF32(rec, atkSpd);
            putF32(rec, armor);
            putF32(rec, tough);
            putF32(rec, kbRes);
            rec.write(foodNut & 0xFF);
            rec.write(foodAlways & 0xFF);
            rec.write(enchVal & 0xFF);
            rec.write(0);
            putF32(rec, foodSat);
            putI32(rec, fl);
            byte[] rb = rec.toByteArray();
            String rk = Arrays.toString(rb);
            Integer pidx = profMap.get(rk);
            if (pidx == null) {
                pidx = profList.size();
                profList.add(rb);
                profMap.put(rk, pidx);
            }
            itemProfIdx[iid] = pidx;
        }

        // Enchantments from innerJar (sorted alphabetically = registry order)
        Map<String, Set<String>> enchTags = loadTags(innerJar, "data/minecraft/tags/enchantment/");
        Set<String> enchTreasure = enchTags.getOrDefault("treasure", Set.of());
        Set<String> enchCurse = enchTags.getOrDefault("curse", Set.of());
        Set<String> enchTable = enchTags.getOrDefault("in_enchanting_table", Set.of());
        List<String> enchs = loadSortedEntries(innerJar, "data/minecraft/enchantment/");
        ByteArrayOutputStream enchOut = new ByteArrayOutputStream(enchs.size() * 16);
        try (ZipFile zf = new ZipFile(innerJar.toFile())) {
            for (String eid : enchs) {
                String ename = eid.substring(10);
                String path = "data/minecraft/enchantment/" + ename + ".json";
                String txt = new String(zf.getInputStream(zf.getEntry(path)).readAllBytes(), StandardCharsets.UTF_8);
                int maxLvl = parseJsonInt(txt, "max_level", 1);
                int weight = parseJsonInt(txt, "weight", 1);
                int anvil = parseJsonInt(txt, "anvil_cost", 1);
                int minB = parseNestedInt(txt, "min_cost", "base", 1);
                int minP = parseNestedInt(txt, "min_cost", "per_level_above_first", 0);
                int maxB = parseNestedInt(txt, "max_cost", "base", 1);
                int maxP = parseNestedInt(txt, "max_cost", "per_level_above_first", 0);
                int efl = 0;
                if (enchTreasure.contains(ename)) efl |= 1;
                if (enchCurse.contains(ename)) efl |= 2;
                if (enchTable.contains(ename)) efl |= 4;
                enchOut.write(maxLvl & 0xFF);
                enchOut.write(weight & 0xFF);
                enchOut.write(anvil & 0xFF);
                enchOut.write(0);
                putU16(enchOut, minB & 0xFFFF);
                putU16(enchOut, minP & 0xFFFF);
                putU16(enchOut, maxB & 0xFFFF);
                putU16(enchOut, maxP & 0xFFFF);
                putI32(enchOut, efl);
            }
        }

        // MobEffects from BuiltInRegistries.MOB_EFFECT
        int nEff = BuiltInRegistries.MOB_EFFECT.size();
        ByteArrayOutputStream effOut = new ByteArrayOutputStream(nEff * 8);
        for (int i = 0; i < nEff; i++) {
            MobEffect me = BuiltInRegistries.MOB_EFFECT.byId(i);
            effOut.write(me.getCategory().ordinal() & 0xFF);
            effOut.write(me.isInstantaneous() ? 1 : 0);
            effOut.write(0);
            effOut.write(0);
            putI32(effOut, me.getColor());
        }

        ByteArrayOutputStream out = new ByteArrayOutputStream(16384);
        putI32(out, profList.size());
        for (byte[] p : profList) out.write(p);
        for (int iid = 0; iid < nItems; iid++) putU16(out, itemProfIdx[iid]);
        out.write(enchOut.toByteArray());
        out.write(effOut.toByteArray());
        Files.write(outPath, out.toByteArray());
        System.out.println("Wrote " + outPath + " (" + out.size() + " B, profs=" + profList.size() + ", enchs=" + enchs.size() + ", effs=" + nEff + ")");
    }

    static int parseJsonInt(String txt, String key, int defVal) {
        int i = txt.indexOf("\"" + key + "\"");
        if (i < 0) return defVal;
        int c = txt.indexOf(':', i + key.length() + 2);
        if (c < 0) return defVal;
        int p = c + 1;
        while (p < txt.length() && Character.isWhitespace(txt.charAt(p))) p++;
        int s = p;
        if (p < txt.length() && txt.charAt(p) == '-') p++;
        while (p < txt.length() && Character.isDigit(txt.charAt(p))) p++;
        if (p == s) return defVal;
        return Integer.parseInt(txt.substring(s, p));
    }

    static int parseNestedInt(String txt, String outer, String key, int defVal) {
        int i = txt.indexOf("\"" + outer + "\"");
        if (i < 0) return defVal;
        int lb = txt.indexOf('{', i);
        int rb = txt.indexOf('}', lb);
        if (lb < 0 || rb < 0) return defVal;
        return parseJsonInt(txt.substring(lb, rb + 1), key, defVal);
    }

    // 10. data/tables/entity_reg.bin
    @SuppressWarnings({"unchecked", "rawtypes"})
    static void dumpEntityReg(Path outPath) throws Exception {
        // Map each EntityType to its exact concrete Java class from EntityType<T> static fields
        Map<EntityType<?>, Class<?>> exactClassMap = new HashMap<>();
        for (Field f : EntityTypes.class.getDeclaredFields()) {
            if (Modifier.isStatic(f.getModifiers()) && f.getType() == EntityType.class) {
                try {
                    f.setAccessible(true);
                    EntityType<?> et = (EntityType<?>) f.get(null);
                    Type gt = f.getGenericType();
                    if (et != null && gt instanceof ParameterizedType pt) {
                        Type arg = pt.getActualTypeArguments()[0];
                        if (arg instanceof Class<?> c) {
                            exactClassMap.put(et, c);
                        } else if (arg instanceof ParameterizedType apt && apt.getRawType() instanceof Class<?> c) {
                            exactClassMap.put(et, c);
                        }
                    }
                } catch (Throwable ignored) {}
            }
        }
        int nEnt = BuiltInRegistries.ENTITY_TYPE.size();
        ByteArrayOutputStream out = new ByteArrayOutputStream(32768);
        putU16(out, nEnt);

        for (int i = 0; i < nEnt; i++) {
            EntityType<?> et = BuiltInRegistries.ENTITY_TYPE.byId(i);
            String ename = BuiltInRegistries.ENTITY_TYPE.getKey(et).getPath();
            EntityDimensions dim = et.getDimensions();
            float w = dim.width();
            float h = dim.height();
            float eh = dim.eyeHeight();
            float bs = 0.5f;
            float py = h;
            try {
                Object att = dim.attachments();
                Method getM = att.getClass().getMethod("getNullable", EntityAttachment.class, int.class, float.class);
                Object v = getM.invoke(att, EntityAttachment.PASSENGER, 0, 0.0f);
                if (v != null) {
                    Field yf = v.getClass().getField("y");
                    py = (float) yf.getDouble(v);
                }
            } catch (Throwable ignored) {}

            int cat = et.getCategory().ordinal();
            int fl = 0;
            if (et.fireImmune()) fl |= 1;
            if (et.canSummon()) fl |= 2;
            if (et.canSerialize()) fl |= 4;
            if (et.canSpawnFarFromPlayer() || DefaultAttributes.hasSupplier(et)) fl |= 8;
            int tr = et.clientTrackingRange();
            int ui = et.updateInterval();
            int xp = (cat == 0) ? 5 : 0;

            float hp = 0, ms = 0, ad = 0, fr = 0, ar = 0, kb = 0, fs = 0;
            if (DefaultAttributes.hasSupplier(et)) {
                AttributeSupplier sup = DefaultAttributes.getSupplier((EntityType<? extends LivingEntity>) et);
                hp = attrOrZero(sup, Attributes.MAX_HEALTH);
                ms = attrOrZero(sup, Attributes.MOVEMENT_SPEED);
                ad = attrOrZero(sup, Attributes.ATTACK_DAMAGE);
                fr = attrOrZero(sup, Attributes.FOLLOW_RANGE);
                ar = attrOrZero(sup, Attributes.ARMOR);
                kb = attrOrZero(sup, Attributes.KNOCKBACK_RESISTANCE);
                fs = attrOrZero(sup, Attributes.FLYING_SPEED);
            }

            // Reflect EntityDataAccessor static fields up the exact concrete class hierarchy
            List<int[]> synched = new ArrayList<>();
            Class<?> cls = exactClassMap.getOrDefault(et, et.getBaseClass());
            if (cls != null) {
                List<Class<?>> chain = new ArrayList<>();
                for (Class<?> c = cls; c != null && c != Object.class; c = c.getSuperclass()) chain.add(c);
                Collections.reverse(chain);
                Map<Integer, Integer> byIdx = new TreeMap<>();
                for (Class<?> c : chain) {
                    try { Class.forName(c.getName(), true, c.getClassLoader()); } catch (Throwable ignored) {}
                    for (Field f : c.getDeclaredFields()) {
                        if (Modifier.isStatic(f.getModifiers()) && f.getType() == EntityDataAccessor.class) {
                            try {
                                f.setAccessible(true);
                                EntityDataAccessor<?> acc = (EntityDataAccessor<?>) f.get(null);
                                if (acc != null) {
                                    int sid = EntityDataSerializers.getSerializedId(acc.serializer());
                                    if (sid >= 0) byIdx.put(acc.id(), sid);
                                }
                            } catch (Throwable ignored) {}
                        }
                    }
                }
                for (Map.Entry<Integer, Integer> e : byIdx.entrySet()) {
                    synched.add(new int[]{e.getKey(), e.getValue()});
                }
            }

            putStr16(out, ename);
            putF32(out, w); putF32(out, h); putF32(out, eh); putF32(out, bs); putF32(out, py);
            out.write(cat & 0xFF);
            out.write(fl & 0xFF);
            out.write(tr & 0xFF);
            out.write(ui & 0xFF);
            putU16(out, xp);
            putF32(out, hp); putF32(out, ms); putF32(out, ad); putF32(out, fr);
            putF32(out, ar); putF32(out, kb); putF32(out, fs);
            out.write(synched.size() & 0xFF);
            for (int[] sf : synched) {
                out.write(sf[0] & 0xFF);
                out.write(sf[1] & 0xFF);
            }
        }

        MobCategory[] cats = MobCategory.values();
        out.write(cats.length & 0xFF);
        for (MobCategory mc : cats) {
            int maxC = mc.getMaxInstancesPerChunk();
            putU16(out, maxC < 0 ? 65535 : maxC);
            int cfl = (mc.isFriendly() ? 1 : 0) | (mc.isPersistent() ? 2 : 0);
            out.write(cfl & 0xFF);
            putU16(out, mc.getDespawnDistance());
            putU16(out, mc.getNoDespawnDistance());
        }
        Files.write(outPath, out.toByteArray());
        System.out.println("Wrote " + outPath + " (" + out.size() + " B, types=" + nEnt + ")");
    }

    static float attrOrZero(AttributeSupplier sup, Holder<Attribute> attr) {
        return sup.hasAttribute(attr) ? (float) sup.getBaseValue(attr) : 0.0f;
    }

    // 11. ref/java_facts.json (for Python extractors: gen_recipes, gen_struct_data, gen_feat_data)
    static void dumpJavaFacts(Path outJson, Map<String, Set<String>> blockTags, net.minecraft.core.HolderLookup.Provider fullLookup, Path innerJar) throws Exception {
        // Load context_int_provider values (MC 26.4.1 data-driven fuel/brewing/compostable) from innerJar
        Map<String, Integer> cipVals = new HashMap<>();
        try (ZipFile zf = new ZipFile(innerJar.toFile())) {
            Enumeration<? extends ZipEntry> en = zf.entries();
            String pref = "data/minecraft/context_int_provider/";
            while (en.hasMoreElements()) {
                ZipEntry ze = en.nextElement();
                String nm = ze.getName();
                if (!nm.startsWith(pref) || !nm.endsWith(".json")) continue;
                String key = "minecraft:" + nm.substring(pref.length(), nm.length() - 5);
                String body = new String(zf.getInputStream(ze).readAllBytes(), StandardCharsets.UTF_8).trim();
                int val = 0;
                if (key.contains("compostable/")) {
                    if (body.equals("1")) {
                        val = 100;
                    } else {
                        int d1 = body.indexOf("\"data\": 1");
                        if (d1 < 0) d1 = body.indexOf("\"data\":1");
                        if (d1 >= 0) {
                            int wi = body.indexOf("\"weight\"", d1);
                            if (wi >= 0) val = extractFirstInt(body.substring(wi));
                        }
                    }
                } else {
                    int li = body.indexOf("\"left\"");
                    if (li >= 0) val = extractFirstInt(body.substring(li));
                    else val = extractFirstInt(body);
                }
                if (val > 0) cipVals.put(key, val);
            }
        }
        StringBuilder sb = new StringBuilder(1_000_000);
        sb.append("{\n");
        // Item metadata for recipe_tables (ItemBeMeta)
        sb.append("  \"items\": [\n");
        int nItems = BuiltInRegistries.ITEM.size();
        for (int iid = 0; iid < nItems; iid++) {
            Item it = BuiltInRegistries.ITEM.byId(iid);
            DataComponentMap cm = it.components();
            int maxStack = cm.getOrDefault(DataComponents.MAX_STACK_SIZE, 64);
            int maxDmg = cm.getOrDefault(DataComponents.MAX_DAMAGE, 0);
            int enchVal = cm.has(DataComponents.ENCHANTABLE) ? cm.get(DataComponents.ENCHANTABLE).value() : 0;
            int juke = cm.has(DataComponents.JUKEBOX_PLAYABLE) ? 1 : 0;
            int remId = 0;
            ItemStackTemplate rem = it.getCraftingRemainder();
            if (rem != null) {
                try {
                    Method m = rem.getClass().getMethod("item");
                    Object holder = m.invoke(rem);
                    Item ri = ((Holder<Item>) holder).value();
                    remId = BuiltInRegistries.ITEM.getId(ri);
                } catch (Throwable ignored) {}
            }
            int fuel = 0;
            CookingFuel cf = cm.get(DataComponents.COOKING_FUEL);
            if (cf != null) {
                try {
                    String s = cf.burnTime().toString();
                    int d = resolveCip(s, cipVals);
                    if (d <= 0) d = extractFirstInt(s);
                    if (d > 0) fuel = d;
                } catch (Throwable ignored) {}
            }
            int brewUses = 0;
            BrewingFuel bf = cm.get(DataComponents.BREWING_FUEL);
            if (bf != null) {
                String bs = bf.uses().toString();
                int d = resolveCip(bs, cipVals);
                if (d <= 0) d = extractFirstInt(bs);
                if (d > 0) brewUses = d;
            }
            int compPct = 0;
            Compostable comp = cm.get(DataComponents.COMPOSTABLE);
            if (comp != null) {
                String cs = comp.layers().toString();
                int pct = resolveCip(cs, cipVals);
                if (pct <= 0) pct = extractCompostPct(cs);
                if (pct > 0) compPct = pct;
            }
            int dyeId = 0;
            DyeColor dc = cm.get(DataComponents.DYE);
            if (dc != null) {
                dyeId = dc.getId() + 1;
            }
            StringBuilder repSb = new StringBuilder("[");
            net.minecraft.world.item.enchantment.Repairable rep = cm.get(DataComponents.REPAIRABLE);
            if (rep != null) {
                Iterable<Holder<Item>> hs = rep.items().unwrapKey()
                    .<Iterable<Holder<Item>>>map(tk -> BuiltInRegistries.ITEM.get(tk).map(x -> (Iterable<Holder<Item>>) x).orElse(List.of()))
                    .orElse(rep.items());
                boolean rf = true;
                for (Holder<Item> h : hs) {
                    if (!rf) repSb.append(',');
                    rf = false;
                    repSb.append(BuiltInRegistries.ITEM.getId(h.value()));
                }
            }
            repSb.append(']');
            if (iid > 0) sb.append(",\n");
            sb.append("    [")
              .append(fuel).append(',').append(fuel / 2).append(',').append(brewUses).append(',')
              .append(compPct).append(',').append(enchVal).append(',').append(maxStack).append(',')
              .append(juke).append(',').append(maxDmg).append(',').append(remId).append(',')
              .append(dyeId).append(',').append(repSb).append(']');
        }
        sb.append("\n  ],\n");

        // BlockState rot/mir/jigsaw/fluid flags for struct_data & feat_data
        int nStates = Block.BLOCK_STATE_REGISTRY.size();
        Rotation[] rots = {Rotation.NONE, Rotation.CLOCKWISE_90, Rotation.CLOCKWISE_180, Rotation.COUNTERCLOCKWISE_90};
        Mirror[] mirs = {Mirror.NONE, Mirror.LEFT_RIGHT, Mirror.FRONT_BACK};
        sb.append("  \"n_states\": ").append(nStates).append(",\n");
        sb.append("  \"state_flags\": [");
        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            Block blk = st.getBlock();
            FluidState fst = st.getFluidState();
            int sf = 0;
            if (fst.isSource()) sf |= 1;
            if (fst.getType() == Fluids.WATER && fst.isSource()) sf |= 2;
            if (blk instanceof LiquidBlockContainer) sf |= 4;
            if (blk == Blocks.JIGSAW) sf |= 8;
            if (blk == Blocks.STRUCTURE_BLOCK) sf |= 16;
            if (st.isAir()) sf |= 32;
            if (st.isSolidRender()) sf |= 64;
            if (st.canBeReplaced()) sf |= 128;
            if (st.isSolid()) sf |= 256;
            if (st.isCollisionShapeFullBlock(EmptyBlockGetter.INSTANCE, BlockPos.ZERO)) sf |= 512;
            if (sid > 0) sb.append(',');
            sb.append(sf);
        }
        sb.append("],\n");
        Direction[] dirs6 = {Direction.DOWN, Direction.UP, Direction.NORTH, Direction.SOUTH, Direction.WEST, Direction.EAST};
        sb.append("  \"feat_state_flags\": [");
        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            FluidState fst = st.getFluidState();
            long f = 0;
            if (st.isAir()) f |= (1L << 0);
            if (st.canBeReplaced()) f |= (1L << 1);
            if (st.isSolid()) f |= (1L << 2);
            if (!st.getCollisionShape(EmptyBlockGetter.INSTANCE, BlockPos.ZERO).isEmpty()) f |= (1L << 3);
            if (!fst.isEmpty()) f |= (1L << 4);
            if (fst.is(net.minecraft.tags.FluidTags.WATER)) f |= (1L << 5);
            if (fst.is(net.minecraft.tags.FluidTags.LAVA)) f |= (1L << 6);
            if (fst.isSource()) f |= (1L << 7);
            if (st.hasProperty(BlockStateProperties.WATERLOGGED) && st.getValue(BlockStateProperties.WATERLOGGED)) f |= (1L << 8);
            if (st.canOcclude()) f |= (1L << 9);
            if (st.is(BlockTags.LEAVES)) f |= (1L << 10);
            for (int d = 0; d < 6; d++) {
                if (st.isFaceSturdy(EmptyBlockGetter.INSTANCE, BlockPos.ZERO, dirs6[d])) f |= (1L << (26 + d));
            }
            if (sid > 0) sb.append(',');
            sb.append(f);
        }
        sb.append("],\n");
        sb.append("  \"feat_state_extra\": [");
        for (int sid = 0; sid < nStates; sid++) {
            BlockState st = Block.BLOCK_STATE_REGISTRY.byId(sid);
            Block blk = st.getBlock();
            long e = 0;
            if (Block.isFaceFull(st.getCollisionShape(EmptyBlockGetter.INSTANCE, BlockPos.ZERO), Direction.UP)) e |= (1L << 0);
            for (int d = 0; d < 6; d++) {
                if (Block.isFaceFull(st.getFaceOcclusionShape(dirs6[d]), dirs6[d])) e |= (1L << (1 + d));
            }
            if (blk instanceof LiquidBlock) e |= (1L << 7);
            String bKey = BuiltInRegistries.BLOCK.getKey(blk).toString();
            if (net.minecraft.world.level.levelgen.Heightmap.Types.OCEAN_FLOOR.isOpaque().test(st)) e |= (1L << 8);
            if (net.minecraft.world.level.levelgen.Heightmap.Types.OCEAN_FLOOR.isOpaque().test(st) && !(blk instanceof LeavesBlock)) e |= (1L << 9);
            if (blockTags.getOrDefault("minecraft:cannot_support_snow_layer", Set.of()).contains(bKey)) e |= (1L << 10);
            if (blockTags.getOrDefault("minecraft:support_override_snow_layer", Set.of()).contains(bKey)) e |= (1L << 11);
            if (st.isSolidRender()) e |= (1L << 12);
            if (st.hasProperty(BlockStateProperties.PERSISTENT) && st.getValue(BlockStateProperties.PERSISTENT)) e |= (1L << 13);
            for (int d = 0; d < 6; d++) {
                if (MultifaceBlock.canAttachTo(EmptyBlockGetter.INSTANCE, dirs6[d], BlockPos.ZERO, st)) e |= (1L << (14 + d));
            }
            if (st.is(BlockTags.REPLACEABLE_BY_MUSHROOMS)) e |= (1L << 20);
            if (blk instanceof LeavesBlock) e |= (1L << 21);
            if (blk instanceof DoublePlantBlock) e |= (1L << 22);
            if (blk instanceof MossyCarpetBlock) e |= (1L << 23);
            if (st.hasProperty(BlockStateProperties.WATERLOGGED)) e |= (1L << 24);
            int fdir = 0;
            if (st.hasProperty(BlockStateProperties.HORIZONTAL_FACING)) fdir = st.getValue(BlockStateProperties.HORIZONTAL_FACING).ordinal() + 1;
            else if (st.hasProperty(BlockStateProperties.FACING)) fdir = st.getValue(BlockStateProperties.FACING).ordinal() + 1;
            else if (st.hasProperty(BlockStateProperties.FACING_HOPPER)) fdir = st.getValue(BlockStateProperties.FACING_HOPPER).ordinal() + 1;
            e |= ((long)(fdir & 7) << 25);
            if (sid > 0) sb.append(',');
            sb.append(e);
        }
        sb.append("],\n  \"dim_step_features\": [");
        {
            var biomeLookup = fullLookup.lookupOrThrow(net.minecraft.core.registries.Registries.BIOME);
            var pfLookup = fullLookup.lookupOrThrow(net.minecraft.core.registries.Registries.PLACED_FEATURE);
            var mnLookup = fullLookup.lookupOrThrow(net.minecraft.core.registries.Registries.MULTI_NOISE_BIOME_SOURCE_PARAMETER_LIST);
            java.util.IdentityHashMap<net.minecraft.world.level.levelgen.placement.PlacedFeature, String> pfToKey = new java.util.IdentityHashMap<>();
            pfLookup.listElements().forEach(h -> pfToKey.put(h.value(), h.key().identifier().toString()));
            net.minecraft.world.level.biome.BiomeSource[] dimSources = new net.minecraft.world.level.biome.BiomeSource[] {
                net.minecraft.world.level.biome.MultiNoiseBiomeSource.createFromPreset(mnLookup.getOrThrow(net.minecraft.world.level.biome.MultiNoiseBiomeSourceParameterLists.OVERWORLD)),
                net.minecraft.world.level.biome.MultiNoiseBiomeSource.createFromPreset(mnLookup.getOrThrow(net.minecraft.world.level.biome.MultiNoiseBiomeSourceParameterLists.NETHER)),
                net.minecraft.world.level.biome.TheEndBiomeSource.create(biomeLookup)
            };
            for (int di = 0; di < 3; di++) {
                if (di > 0) sb.append(',');
                sb.append('[');
                List<net.minecraft.core.Holder<net.minecraft.world.level.biome.Biome>> blist = new ArrayList<>(dimSources[di].possibleBiomes());
                var steps = net.minecraft.world.level.biome.FeatureSorter.buildFeaturesPerStep(
                    blist,
                    b -> b.value().getGenerationSettings().features(),
                    true
                );
                for (int si = 0; si < 11; si++) {
                    if (si > 0) sb.append(',');
                    sb.append('[');
                    if (si < steps.size()) {
                        var feats = steps.get(si).features();
                        for (int fi = 0; fi < feats.size(); fi++) {
                            if (fi > 0) sb.append(',');
                            String k = pfToKey.get(feats.get(fi));
                            sb.append('"').append(k != null ? k : "").append('"');
                        }
                    }
                    sb.append(']');
                }
                sb.append(']');
            }
        }
        sb.append("]\n}\n");
        Files.writeString(outJson, sb.toString(), StandardCharsets.UTF_8);
        System.out.println("Wrote " + outJson + " (" + sb.length() + " B)");
    }

    static int resolveCip(String s, Map<String, Integer> cipVals) {
        int slash = s.indexOf(" / ");
        if (slash >= 0) {
            int end = s.indexOf(']', slash + 3);
            if (end > slash + 3) {
                String k = s.substring(slash + 3, end).trim();
                Integer v = cipVals.get(k);
                if (v != null) return v;
            }
        }
        return 0;
    }

    static int extractFirstInt(String s) {
        int i = 0;
        while (i < s.length() && !Character.isDigit(s.charAt(i))) i++;
        int st = i;
        while (i < s.length() && Character.isDigit(s.charAt(i))) i++;
        return i > st ? Integer.parseInt(s.substring(st, i)) : 0;
    }

    static int extractCompostPct(String s) {
        if (s.contains("1.0") || s.contains("Constant[value=1]")) return 100;
        if (s.contains("0.85")) return 85;
        if (s.contains("0.65")) return 65;
        if (s.contains("0.5")) return 50;
        if (s.contains("0.3")) return 30;
        return 30;
    }

    static List<String> readPropNamesFromBlockMeta(Path root) throws Exception {
        Path bm = root.resolve("pkgs/crimson-gameplay/block_meta.blood");
        if (!Files.exists(bm)) return List.of();
        List<String> out = new ArrayList<>();
        for (String line : Files.readAllLines(bm)) {
            line = line.trim();
            if (line.startsWith("pub const PNAME_") && line.contains("=")) {
                int eq = line.indexOf('=');
                String rhs = line.substring(eq + 1).trim();
                int u = rhs.indexOf("u8");
                if (u > 0) {
                    int idx = Integer.parseInt(rhs.substring(0, u).trim());
                    String nm = line.substring("pub const PNAME_".length(), line.indexOf(':')).trim().toLowerCase(Locale.ROOT);
                    while (out.size() <= idx) out.add("");
                    out.set(idx, nm);
                }
            }
        }
        return out;
    }

    public static void main(String[] args) throws Exception {
        Path root = Paths.get(args.length > 0 ? args[0] : ".").toAbsolutePath();
        Path repoRoot = Paths.get(args.length > 1 ? args[1] : args[0]).toAbsolutePath();
        Path innerJar = args.length > 2 ? Paths.get(args[2]).toAbsolutePath() : repoRoot.resolve("ref/inner-server-26.4.1.jar");
        Path dataDir = root.resolve("data");
        Path tblDir = dataDir.resolve("tables");
        Files.createDirectories(tblDir);
        Files.createDirectories(root.resolve("ref"));

        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        net.minecraft.core.HolderLookup.Provider fullLookup = net.minecraft.data.registries.VanillaRegistries.createReloadableLookup(
            net.minecraft.data.registries.VanillaRegistries.createWorldLookup()
        );
        for (net.minecraft.core.component.DataComponentInitializers.PendingComponents<?> pc : BuiltInRegistries.DATA_COMPONENT_INITIALIZERS.build(fullLookup)) {
            pc.apply();
        }

        Map<String, Set<String>> blockTags = loadTags(innerJar, "data/minecraft/tags/block/");
        Map<String, Set<String>> fluidTags = loadTags(innerJar, "data/minecraft/tags/fluid/");
        Map<String, Set<String>> itemTags = loadTags(innerJar, "data/minecraft/tags/item/");
        Map<String, Set<String>> entityTags = loadTags(innerJar, "data/minecraft/tags/entity_type/");
        bindRegistryTags(BuiltInRegistries.BLOCK, blockTags);
        bindRegistryTags(BuiltInRegistries.FLUID, fluidTags);
        bindRegistryTags(BuiltInRegistries.ITEM, itemTags);
        bindRegistryTags(BuiltInRegistries.ENTITY_TYPE, entityTags);
        List<String> propNames = readPropNamesFromBlockMeta(repoRoot);

        dumpWgRtree(innerJar, dataDir.resolve("wg_rtree.bin"));
        dumpPlacementData(tblDir.resolve("placement_data.dat"));
        dumpLightTables(tblDir.resolve("light_tables.bin"));
        dumpClassicStateTables(blockTags, dataDir.resolve("classic_state_tables.bin"));
        dumpFluidsFireTables(blockTags, tblDir.resolve("fluids_fire_tables.bin"));
        dumpPathTables(tblDir.resolve("path_tables.bin"));
        dumpCollisionTables(blockTags, tblDir.resolve("collision_tables.bin"));
        dumpBlockMeta(blockTags, tblDir.resolve("block_meta.bin"), propNames);
        dumpItemTables(innerJar, itemTags, tblDir.resolve("item_tables.bin"));
        dumpEntityReg(tblDir.resolve("entity_reg.bin"));
        dumpJavaFacts(root.resolve("ref/java_facts.json"), blockTags, fullLookup, innerJar);
    }
}
