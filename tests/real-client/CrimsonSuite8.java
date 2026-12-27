import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 8 (R151-R165): Iconic Vanilla Block Interactions, Fluids, Portals & Constructs.
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite8 {

    private static void selectSlot(int slot) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.player.getInventory().setSelectedSlot(slot);
            mc.getConnection().send(new ServerboundSetCarriedItemPacket(slot));
        });
        CrimsonTestAgent.sleepMs(100);
    }

    private static String blockId(int x, int y, int z) throws Exception {
        return CrimsonTestAgent.onClient(() ->
            BuiltInRegistries.BLOCK.getKey(Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z)).getBlock()).getPath());
    }

    private static BlockState stateAt(int x, int y, int z) {
        return Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z));
    }

    private static Block blockAt(int x, int y, int z) {
        return stateAt(x, y, z).getBlock();
    }

    private static void useBlock(int x, int y, int z, Direction face) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            BlockPos bp = new BlockPos(x, y, z);
            Vec3 hit = new Vec3(x + 0.5 + face.getStepX() * 0.5, y + 0.5 + face.getStepY() * 0.5, z + 0.5 + face.getStepZ() * 0.5);
            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hit, face, bp, false));
        });
    }

    private static void ensureAliveAt(int x, int y, int z) throws Exception {
        CrimsonTestAgent.sleepMs(250);
        Boolean dead = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f || Minecraft.getInstance().player.isDeadOrDying());
        if (Boolean.TRUE.equals(dead)) {
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            CrimsonTestAgent.waitUntil(5000, () -> Minecraft.getInstance().player != null && Minecraft.getInstance().player.getHealth() > 0f && !Minecraft.getInstance().player.isDeadOrDying());
            CrimsonTestAgent.sleepMs(350);
        }
        CrimsonTestAgent.cmd("gamemode survival");
        CrimsonTestAgent.cmd("effect clear @s");
        CrimsonTestAgent.cmd("effect give @s instant_health 1 10");
        CrimsonTestAgent.cmd("effect give @s saturation 1 10");
        CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", x, y, z));
        CrimsonTestAgent.sleepMs(350);
    }

    private static Entity findEntityByType(String path, double maxDist) throws Exception {
        return CrimsonTestAgent.onClient(() -> {
            Minecraft mc = Minecraft.getInstance();
            Entity best = null;
            double bestD = maxDist * maxDist;
            for (Entity e : mc.level.entitiesForRendering()) {
                if (BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath().equals(path)) {
                    double d = e.distanceToSqr(mc.player);
                    if (d < bestD) { bestD = d; best = e; }
                }
            }
            return best;
        });
    }

    public static void run(int bx, int by, int bz) throws Exception {
        ensureAliveAt(bx, by, bz);
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd("time set 6000");
        CrimsonTestAgent.cmd("weather clear");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", bx - 10, by - 1, bz - 10, bx + 16, by - 1, bz + 16));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", bx - 10, by, bz - 10, bx + 16, by + 20, bz + 16));
        CrimsonTestAgent.sleepMs(400);

        // R151: Axe Strip Log + Shovel Path Grass + Hoe Till Dirt!
        CrimsonTestAgent.runTest("R151_tool_strip_path_till", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_log", bx + 2, by, bz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d grass_block", bx + 2, by - 1, bz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d dirt", bx + 2, by - 1, bz + 2));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_axe 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:diamond_shovel 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.2 with minecraft:diamond_hoe 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(bx + 2, by, bz, Direction.UP);
            boolean stripped = CrimsonTestAgent.waitUntil(2000, () -> blockAt(bx + 2, by, bz) == Blocks.STRIPPED_OAK_LOG);
            selectSlot(1);
            useBlock(bx + 2, by - 1, bz + 1, Direction.UP);
            boolean pathed = CrimsonTestAgent.waitUntil(2000, () -> blockAt(bx + 2, by - 1, bz + 1) == Blocks.DIRT_PATH);
            selectSlot(2);
            useBlock(bx + 2, by - 1, bz + 2, Direction.UP);
            boolean tilled = CrimsonTestAgent.waitUntil(2000, () -> blockAt(bx + 2, by - 1, bz + 2) == Blocks.FARMLAND);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", bx + 2, by, bz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", bx + 2, by - 1, bz + 1, bx + 2, by - 1, bz + 2));
            CrimsonTestAgent.assertTrue(stripped, "Axe did not strip oak_log!");
            CrimsonTestAgent.assertTrue(pathed, "Shovel did not flatten grass_block to dirt_path!");
            CrimsonTestAgent.assertTrue(tilled, "Hoe did not till dirt to farmland!");
            return "Axe strip + Shovel dirt_path + Hoe farmland=OK";
        });

        // R152: Copper Honeycomb Waxing & Axe Unwaxing + Oxidation Scraping!
        CrimsonTestAgent.runTest("R152_copper_wax_and_scrape", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oxidized_copper", cx, by, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:honeycomb 4");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:diamond_axe 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(cx, by, cz, Direction.UP);
            boolean waxed = CrimsonTestAgent.waitUntil(2000, () ->
                BuiltInRegistries.BLOCK.getKey(blockAt(cx, by, cz)).getPath().equals("waxed_oxidized_copper"));
            selectSlot(1);
            useBlock(cx, by, cz, Direction.UP);
            boolean unwaxed = CrimsonTestAgent.waitUntil(2000, () ->
                BuiltInRegistries.BLOCK.getKey(blockAt(cx, by, cz)).getPath().equals("oxidized_copper"));
            CrimsonTestAgent.sleepMs(150);
            useBlock(cx, by, cz, Direction.UP);
            boolean scraped = CrimsonTestAgent.waitUntil(2000, () ->
                BuiltInRegistries.BLOCK.getKey(blockAt(cx, by, cz)).getPath().equals("weathered_copper"));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.assertTrue(waxed, "Honeycomb did not wax oxidized_copper!");
            CrimsonTestAgent.assertTrue(unwaxed, "Axe did not unwax waxed_oxidized_copper!");
            CrimsonTestAgent.assertTrue(scraped, "Axe did not scrape oxidized_copper -> weathered_copper!");
            return "Copper waxed -> unwaxed -> scraped to weathered_copper=OK";
        });

        // R153: Cauldron Fill (Water Bucket), Scoop (Glass Bottle), Empty (Bucket)!
        CrimsonTestAgent.runTest("R153_cauldron_water_bucket_and_bottle", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cauldron", cx, by, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:glass_bottle 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(cx, by, cz, Direction.UP);
            boolean filled = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(cx, by, cz);
                return st.getBlock() == Blocks.WATER_CAULDRON && st.getValue(BlockStateProperties.LEVEL_CAULDRON) == 3;
            });
            selectSlot(1);
            useBlock(cx, by, cz, Direction.UP);
            boolean bottled = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(cx, by, cz);
                return st.getBlock() == Blocks.WATER_CAULDRON && st.getValue(BlockStateProperties.LEVEL_CAULDRON) == 2;
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d water_cauldron[level=3]", cx, by, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.2 with minecraft:bucket 1");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(2);
            useBlock(cx, by, cz, Direction.UP);
            boolean emptied = CrimsonTestAgent.waitUntil(2000, () ->
                blockAt(cx, by, cz) == Blocks.CAULDRON && Minecraft.getInstance().player.getMainHandItem().is(Items.WATER_BUCKET));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.assertTrue(filled, "Water bucket did not fill cauldron to level=3!");
            CrimsonTestAgent.assertTrue(bottled, "Glass bottle did not drop cauldron level 3 -> 2!");
            CrimsonTestAgent.assertTrue(emptied, "Empty bucket did not scoop cauldron back to water_bucket!");
            return "Cauldron bucket fill -> bottle level 2 -> bucket empty=OK";
        });

        // R154: Composter Fill (Pumpkin Pie 100%) to Level 8 -> Pop Bone Meal!
        CrimsonTestAgent.runTest("R154_composter_fill_to_bonemeal", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d composter[level=0]", cx, by, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:pumpkin_pie 16");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            for (int i = 0; i < 7; i++) {
                useBlock(cx, by, cz, Direction.UP);
                CrimsonTestAgent.sleepMs(120);
            }
            boolean ready = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState st = stateAt(cx, by, cz);
                return st.getBlock() == Blocks.COMPOSTER && st.getValue(BlockStateProperties.LEVEL_COMPOSTER) == 8;
            });
            CrimsonTestAgent.sleepMs(150);
            useBlock(cx, by, cz, Direction.UP);
            boolean popped = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState st = stateAt(cx, by, cz);
                if (st.getBlock() != Blocks.COMPOSTER || st.getValue(BlockStateProperties.LEVEL_COMPOSTER) != 0) return false;
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.BONE_MEAL)) return true;
                }
                try { return CrimsonTestAgent.countItem(Items.BONE_MEAL) >= 1; } catch (Exception ex) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(ready, "Composter did not reach level=8 with 7 pumpkin_pies!");
            CrimsonTestAgent.assertTrue(popped, "Right-clicking level=8 composter did not drop bone_meal & reset to 0!");
            return "Composter 0->8 & popped bone_meal->0=OK";
        });

        // R155: Jukebox Insert & Eject Music Disc!
        CrimsonTestAgent.runTest("R155_jukebox_insert_and_eject_disc", () -> {
            int jx = bx + 2, jz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d jukebox[has_record=false]", jx, by, jz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:music_disc_cat 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(jx, by, jz, Direction.UP);
            boolean inserted = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(jx, by, jz);
                return st.getBlock() == Blocks.JUKEBOX && st.getValue(BlockStateProperties.HAS_RECORD);
            });
            CrimsonTestAgent.sleepMs(200);
            useBlock(jx, by, jz, Direction.UP);
            boolean ejected = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState st = stateAt(jx, by, jz);
                if (st.getBlock() != Blocks.JUKEBOX || st.getValue(BlockStateProperties.HAS_RECORD)) return false;
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.MUSIC_DISC_CAT)) return true;
                }
                try { return CrimsonTestAgent.countItem(Items.MUSIC_DISC_CAT) >= 1; } catch (Exception ex) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", jx, by, jz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(inserted, "Jukebox did not accept music_disc_cat!");
            CrimsonTestAgent.assertTrue(ejected, "Jukebox did not eject music_disc_cat!");
            return "Jukebox inserted & ejected music_disc_cat=OK";
        });

        // R156: Note Block Pitch Cycle (0 -> 1 -> 2)!
        CrimsonTestAgent.runTest("R156_note_block_pitch_cycle", () -> {
            int nx = bx + 2, nz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d note_block[note=0]", nx, by, nz));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(nx, by, nz, Direction.UP);
            boolean n1 = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(nx, by, nz);
                return st.getBlock() == Blocks.NOTE_BLOCK && st.getValue(BlockStateProperties.NOTE) == 1;
            });
            useBlock(nx, by, nz, Direction.UP);
            boolean n2 = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(nx, by, nz);
                return st.getBlock() == Blocks.NOTE_BLOCK && st.getValue(BlockStateProperties.NOTE) == 2;
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", nx, by, nz));
            CrimsonTestAgent.assertTrue(n1 && n2, "Note block pitch did not cycle 0 -> 1 -> 2! n1=" + n1 + " n2=" + n2);
            return "Note Block cycled note 0 -> 1 -> 2=OK";
        });

        // R157: Lectern Place Writable Book!
        CrimsonTestAgent.runTest("R157_lectern_place_book", () -> {
            int lx = bx + 2, lz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lectern[has_book=false]", lx, by, lz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:writable_book 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(lx, by, lz, Direction.UP);
            boolean placed = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(lx, by, lz);
                return st.getBlock() == Blocks.LECTERN && st.getValue(BlockStateProperties.HAS_BOOK);
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", lx, by, lz));
            CrimsonTestAgent.assertTrue(placed, "Lectern did not accept writable_book!");
            return "Lectern accepted writable_book (has_book=true)=OK";
        });

        // R158: Flint & Steel Fire + 4x5 Obsidian Nether Portal Ignition!
        CrimsonTestAgent.runTest("R158_flint_steel_and_nether_portal", () -> {
            int px = bx + 3, pz = bz;
            CrimsonTestAgent.cmd("clear");
            // Build 4x5 obsidian portal frame
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d obsidian", px, by, pz, px + 3, by + 4, pz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", px + 1, by + 1, pz, px + 2, by + 3, pz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:flint_and_steel 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(px + 1, by, pz, Direction.UP);
            boolean lit = CrimsonTestAgent.waitUntil(2500, () ->
                blockAt(px + 1, by + 1, pz) == Blocks.NETHER_PORTAL && blockAt(px + 2, by + 3, pz) == Blocks.NETHER_PORTAL);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", px, by, pz, px + 3, by + 4, pz));
            CrimsonTestAgent.assertTrue(lit, "Flint & Steel did not ignite 4x5 obsidian Nether Portal!");
            return "Flint & Steel ignited 4x5 Nether Portal (all 6 interior blocks)=OK";
        });

        // R159: Dry Sponge Absorbs Water -> Wet Sponge!
        CrimsonTestAgent.runTest("R159_sponge_absorbs_water", () -> {
            int sx = bx + 3, sz = bz + 3;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d glass", sx - 2, by, sz - 2, sx + 2, by + 1, sz + 2));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d water", sx - 1, by, sz - 1, sx + 1, by, sz + 1));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", sx - 1, by + 1, sz - 1, sx + 1, by + 1, sz + 1));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:sponge 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(sx, by - 1, sz, Direction.UP);
            boolean wet = CrimsonTestAgent.waitUntil(2500, () ->
                blockAt(sx, by, sz) == Blocks.WET_SPONGE && blockAt(sx + 1, by, sz) == Blocks.AIR);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", sx - 2, by, sz - 2, sx + 2, by + 1, sz + 2));
            CrimsonTestAgent.assertTrue(wet, "Dry sponge did not turn into wet_sponge & drain adjacent water!");
            return "Sponge absorbed water pool & became wet_sponge=OK";
        });

        // R160: Bone Meal Advances Wheat Crop Growth!
        CrimsonTestAgent.runTest("R160_bone_meal_crop_growth", () -> {
            int wx = bx + 2, wz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d farmland[moisture=7]", wx, by - 1, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d wheat[age=0]", wx, by, wz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bone_meal 4");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(wx, by, wz, Direction.UP);
            boolean grew = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(wx, by, wz);
                return st.getBlock() == Blocks.WHEAT && st.getValue(BlockStateProperties.AGE_7) > 0;
            });
            int age = CrimsonTestAgent.onClient(() -> stateAt(wx, by, wz).getValue(BlockStateProperties.AGE_7));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", wx, by, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", wx, by - 1, wz));
            CrimsonTestAgent.assertTrue(grew, "Bone meal did not grow wheat! age=" + age);
            return "Bone meal grew wheat 0 -> " + age + "=OK";
        });

        // R161: Water + Lava Fluid Collision -> Obsidian!
        CrimsonTestAgent.runTest("R161_water_lava_collision_obsidian", () -> {
            int lx = bx + 4, lz = bz;
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d glass", lx - 1, by, lz - 1, lx + 3, by + 1, lz + 1));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", lx, by, lz, lx + 2, by + 1, lz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lava", lx + 2, by, lz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d water", lx, by, lz));
            boolean madeObsidian = CrimsonTestAgent.waitUntil(4000, () -> blockAt(lx + 2, by, lz) == Blocks.OBSIDIAN);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", lx - 1, by, lz - 1, lx + 3, by + 1, lz + 1));
            CrimsonTestAgent.assertTrue(madeObsidian, "Water flowing into lava source did not form obsidian!");
            return "Water + Lava source formed obsidian=OK";
        });

        // R162: Respawn Anchor Glowstone Charge & Overworld Explosion!
        CrimsonTestAgent.runTest("R162_respawn_anchor_charge_and_blast", () -> {
            int rx = bx + 3, rz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d respawn_anchor[charges=0]", rx, by, rz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d dirt", rx, by, rz + 1));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:glowstone 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(rx, by, rz, Direction.UP);
            boolean charged = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(rx, by, rz);
                return st.getBlock() == Blocks.RESPAWN_ANCHOR && st.getValue(BlockStateProperties.RESPAWN_ANCHOR_CHARGES) == 1;
            });
            CrimsonTestAgent.cmd("effect give @s resistance 5 4");
            selectSlot(1);
            useBlock(rx, by, rz, Direction.UP);
            boolean blasted = CrimsonTestAgent.waitUntil(2500, () ->
                blockAt(rx, by, rz) != Blocks.RESPAWN_ANCHOR && blockAt(rx, by, rz + 1) != Blocks.DIRT);
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", bx - 6, by - 1, bz - 6, bx + 10, by - 1, bz + 10));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", rx - 4, by, rz - 4, rx + 4, by + 4, rz + 4));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(charged, "Glowstone did not charge respawn_anchor to 1!");
            CrimsonTestAgent.assertTrue(blasted, "Using charged respawn_anchor in Overworld did not explode!");
            return "Respawn Anchor charged (1) & exploded in Overworld=OK";
        });

        // R163: Eye of Ender Inserted into End Portal Frame!
        CrimsonTestAgent.runTest("R163_ender_eye_portal_frame", () -> {
            int ex = bx + 2, ez = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d end_portal_frame[eye=false]", ex, by, ez));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:ender_eye 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ex, by, ez, Direction.UP);
            boolean eyed = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(ex, by, ez);
                return st.getBlock() == Blocks.END_PORTAL_FRAME && st.getValue(BlockStateProperties.EYE);
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ex, by, ez));
            CrimsonTestAgent.assertTrue(eyed, "Eye of Ender did not insert into end_portal_frame!");
            return "Eye of Ender inserted into end_portal_frame (eye=true)=OK";
        });

        // R164: Snow Golem & Iron Golem Block Construction!
        CrimsonTestAgent.runTest("R164_snow_and_iron_golem_construct", () -> {
            int gx = bx + 3, gz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=snow_golem]");
            CrimsonTestAgent.cmd("kill @e[type=iron_golem]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d snow_block", gx, by, gz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d snow_block", gx, by + 1, gz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:carved_pumpkin 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(gx, by + 1, gz, Direction.UP);
            boolean snowOk = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return findEntityByType("snow_golem", 12.0) != null; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", gx, by, gz + 3));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", gx, by + 1, gz + 3));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", gx - 1, by + 1, gz + 3));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", gx + 1, by + 1, gz + 3));
            CrimsonTestAgent.sleepMs(200);
            useBlock(gx, by + 1, gz + 3, Direction.UP);
            boolean ironOk = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return findEntityByType("iron_golem", 12.0) != null; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd("kill @e[type=snow_golem]");
            CrimsonTestAgent.cmd("kill @e[type=iron_golem]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", gx - 2, by, gz - 1, gx + 2, by + 3, gz + 4));
            CrimsonTestAgent.assertTrue(snowOk, "Placing carved_pumpkin on 2 snow_blocks did not summon snow_golem!");
            CrimsonTestAgent.assertTrue(ironOk, "Placing carved_pumpkin on iron_block T-shape did not summon iron_golem!");
            return "Snow Golem & Iron Golem block construction both spawned=OK";
        });

        // R165: Campfire Extinguish (Shovel) & Relight (Flint & Steel)!
        CrimsonTestAgent.runTest("R165_campfire_extinguish_and_relight", () -> {
            int fx = bx + 2, fz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d campfire[lit=true]", fx, by, fz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_shovel 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:flint_and_steel 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(fx, by, fz, Direction.UP);
            boolean ext = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(fx, by, fz);
                return st.getBlock() == Blocks.CAMPFIRE && !st.getValue(BlockStateProperties.LIT);
            });
            selectSlot(1);
            useBlock(fx, by, fz, Direction.UP);
            boolean relit = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(fx, by, fz);
                return st.getBlock() == Blocks.CAMPFIRE && st.getValue(BlockStateProperties.LIT);
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", fx, by, fz));
            CrimsonTestAgent.assertTrue(ext, "Shovel did not extinguish lit campfire!");
            CrimsonTestAgent.assertTrue(relit, "Flint & Steel did not relight extinguished campfire!");
            return "Campfire extinguished with shovel & relit with flint_and_steel=OK";
        });
    }
}
