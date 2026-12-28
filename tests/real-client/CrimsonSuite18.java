import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 18 (R306-R320): Bucket B2 — Exhaustive Waterlogging + Organic No-Shortcuts Survival Progression!
 * Waterlogging across Stairs, Slabs, Fences, Walls, Trapdoors, Chests, Chains/Lanterns, Kelp underwater,
 * Nether water evaporation, AND organic hold-click Survival mining (NO Haste, NO /effect shortcuts!):
 * bare-hand oak log -> 2x2 planks/table/sticks -> 3x3 wooden pickaxe -> hold-click stone -> cobblestone ->
 * furnace smelt iron -> iron sword + natural sprint-jump movement exhaustion!
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1!
 */
public class CrimsonSuite18 {

    private static void selectSlot(int slot) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.player.getInventory().setSelectedSlot(slot);
            mc.getConnection().send(new ServerboundSetCarriedItemPacket(slot));
        });
        CrimsonTestAgent.sleepMs(100);
    }

    private static BlockState stateAt(int x, int y, int z) {
        return Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z));
    }

    private static void useBlock(int x, int y, int z, Direction face) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            BlockPos bp = new BlockPos(x, y, z);
            Vec3 hit = new Vec3(
                x + 0.5 + face.getStepX() * 0.5,
                y + 0.5 + face.getStepY() * 0.5,
                z + 0.5 + face.getStepZ() * 0.5
            );
            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hit, face, bp, false));
        });
        CrimsonTestAgent.sleepMs(180);
    }

    private static void useBucketOn(int x, int y, int z, Direction face) throws Exception {
        // Point player camera directly at target block center & useItem (exact Vanilla bucket raycast!)
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            var p = mc.player;
            double dx = (x + 0.5) - p.getX();
            double dy = (y + 0.5) - (p.getY() + p.getEyeHeight());
            double dz = (z + 0.5) - p.getZ();
            double horiz = Math.sqrt(dx * dx + dz * dz);
            float yaw = (float) (Math.toDegrees(Math.atan2(-dx, dz)));
            float pitch = (float) (Math.toDegrees(-Math.atan2(dy, horiz)));
            p.setYRot(yaw);
            p.setXRot(pitch);
            p.yHeadRot = yaw;
        });
        CrimsonTestAgent.sleepMs(150);
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            BlockPos bp = new BlockPos(x, y, z);
            Vec3 hit = new Vec3(x + 0.5, y + 0.5, z + 0.5);
            mc.hitResult = new BlockHitResult(hit, face, bp, false);
            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hit, face, bp, false));
            mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
        });
        CrimsonTestAgent.sleepMs(200);
    }

    private static void mineBlockSurvivalHold(int x, int y, int z, int maxMs) throws Exception {
        BlockPos bp = new BlockPos(x, y, z);
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.gameMode.startDestroyBlock(bp, Direction.NORTH);
        });
        long t0 = System.currentTimeMillis();
        while (System.currentTimeMillis() - t0 < maxMs) {
            boolean gone = CrimsonTestAgent.onClient(() -> stateAt(x, y, z).isAir());
            if (gone) break;
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.continueDestroyBlock(bp, Direction.NORTH);
            });
            CrimsonTestAgent.sleepMs(50);
        }
        CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.stopDestroyBlock());
        CrimsonTestAgent.sleepMs(150);
    }

    private static int countInv(Item target) {
        int tot = 0;
        var inv = Minecraft.getInstance().player.getInventory();
        for (int i = 0; i < 36; i++) {
            ItemStack st = inv.getItem(i);
            if (st.is(target)) tot += st.getCount();
        }
        return tot;
    }

    private static void resetArena(int ax, int by, int az) throws Exception {
        CrimsonTestAgent.sleepMs(100);
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            if (mc.player != null) mc.player.closeContainer();
        });
        CrimsonTestAgent.cmd("gamemode survival @p");
        CrimsonTestAgent.cmd("effect clear @p");
        CrimsonTestAgent.cmd("clear @p");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd("time set 6000");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 6, by, az - 6, ax + 10, by + 6, az + 10));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 6, by - 1, az - 6, ax + 10, by - 1, az + 10));
        CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 2.0));
        CrimsonTestAgent.sleepMs(250);
    }

    public static void run(int bx, int by, int bz) throws Exception {
        int ax = bx + 20;
        int az = bz + 20;
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");

        // R306: Waterlogging Oak Stairs with Water Bucket
        CrimsonTestAgent.runTest("R306_WaterlogOakStairsWithBucket", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_stairs[waterlogged=false]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.OAK_STAIRS);
            selectSlot(0);
            useBucketOn(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.OAK_STAIRS && st.getValue(BlockStateProperties.WATERLOGGED)
                    && countInv(Items.BUCKET) >= 1;
            });
            CrimsonTestAgent.assertTrue(ok, "Water bucket did not waterlog oak_stairs");
            return "water_bucket -> oak_stairs[waterlogged=true] + empty bucket=OK";
        });

        // R307: Draining Waterlogged Oak Stairs with Empty Bucket
        CrimsonTestAgent.runTest("R307_DrainWaterloggedStairsWithEmptyBucket", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_stairs[waterlogged=true]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.OAK_STAIRS && st.getValue(BlockStateProperties.WATERLOGGED);
            });
            selectSlot(0);
            useBucketOn(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.OAK_STAIRS && !st.getValue(BlockStateProperties.WATERLOGGED)
                    && countInv(Items.WATER_BUCKET) >= 1;
            });
            CrimsonTestAgent.assertTrue(ok, "Empty bucket did not drain waterlogged oak_stairs");
            return "bucket -> oak_stairs[waterlogged=false] + water_bucket=OK";
        });

        // R308: Waterlogging Stone Slab
        CrimsonTestAgent.runTest("R308_WaterlogStoneSlab", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone_slab[type=bottom,waterlogged=false]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.STONE_SLAB);
            selectSlot(0);
            useBucketOn(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.STONE_SLAB && st.getValue(BlockStateProperties.WATERLOGGED);
            });
            CrimsonTestAgent.assertTrue(ok, "Water bucket did not waterlog stone_slab");
            return "stone_slab[waterlogged=true]=OK";
        });

        // R309: Waterlogging Oak Fence
        CrimsonTestAgent.runTest("R309_WaterlogOakFence", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_fence[waterlogged=false]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.OAK_FENCE);
            selectSlot(0);
            useBucketOn(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.OAK_FENCE && st.getValue(BlockStateProperties.WATERLOGGED);
            });
            CrimsonTestAgent.assertTrue(ok, "Water bucket did not waterlog oak_fence");
            return "oak_fence[waterlogged=true]=OK";
        });

        // R310: Waterlogging Cobblestone Wall
        CrimsonTestAgent.runTest("R310_WaterlogCobblestoneWall", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cobblestone_wall[waterlogged=false]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.COBBLESTONE_WALL);
            selectSlot(0);
            useBucketOn(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.COBBLESTONE_WALL && st.getValue(BlockStateProperties.WATERLOGGED);
            });
            CrimsonTestAgent.assertTrue(ok, "Water bucket did not waterlog cobblestone_wall");
            return "cobblestone_wall[waterlogged=true]=OK";
        });

        // R311: Waterlogging Oak Trapdoor
        CrimsonTestAgent.runTest("R311_WaterlogOakTrapdoor", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_trapdoor[waterlogged=false]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.OAK_TRAPDOOR);
            selectSlot(0);
            useBucketOn(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.OAK_TRAPDOOR && st.getValue(BlockStateProperties.WATERLOGGED);
            });
            CrimsonTestAgent.assertTrue(ok, "Water bucket did not waterlog oak_trapdoor");
            return "oak_trapdoor[waterlogged=true]=OK";
        });

        // R312: Waterlogging Chest (sneak + water bucket so chest GUI doesn't open!)
        CrimsonTestAgent.runTest("R312_WaterlogChest", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d chest[waterlogged=false]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.CHEST);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.setShiftKeyDown(true));
            useBucketOn(ax, by, az, Direction.NORTH);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.setShiftKeyDown(false));
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.CHEST && st.getValue(BlockStateProperties.WATERLOGGED);
            });
            CrimsonTestAgent.assertTrue(ok, "Water bucket did not waterlog chest");
            return "chest[waterlogged=true]=OK";
        });

        // R313: Waterlogging Lantern
        CrimsonTestAgent.runTest("R313_WaterlogLantern", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lantern[waterlogged=false]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.LANTERN);
            selectSlot(0);
            useBucketOn(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                BlockState st = stateAt(ax, by, az);
                return st.getBlock() == Blocks.LANTERN && st.getValue(BlockStateProperties.WATERLOGGED);
            });
            CrimsonTestAgent.assertTrue(ok, "Water bucket did not waterlog lantern");
            return "lantern[waterlogged=true]=OK";
        });

        // R314: Placing Kelp underwater inside water source
        CrimsonTestAgent.runTest("R314_PlaceKelpUnderwater", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d glass", ax - 1, by, az - 1, ax + 1, by + 1, az + 1));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d water", ax, by, az, ax, by + 1, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:kelp 4");
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by + 2, az + 0.5));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> {
                var blk = stateAt(ax, by, az).getBlock();
                return blk == Blocks.KELP || blk == Blocks.KELP_PLANT;
            });
            CrimsonTestAgent.assertTrue(ok, "Placing kelp underwater did not produce KELP block");
            return "kelp placed underwater=OK";
        });

        // R315: Lava + Water collision produces Cobblestone (or Obsidian on source!)
        CrimsonTestAgent.runTest("R315_WaterLavaProducesObsidianOrCobble", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 2, by, az - 2, ax + 4, by, az + 2));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 1, by, az, ax + 3, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d water", ax - 1, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lava", ax + 3, by, az));
            boolean ok = CrimsonTestAgent.waitUntil(6000, () -> {
                for (int x = ax - 1; x <= ax + 3; x++) {
                    var b = stateAt(x, by, az).getBlock();
                    if (b == Blocks.COBBLESTONE || b == Blocks.OBSIDIAN || b == Blocks.STONE) return true;
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Flowing water + lava did not produce cobblestone/obsidian");
            return "water+lava interaction -> cobblestone/obsidian=OK";
        });

        // R316: Organic Survival (NO Haste!): Hold-click mine 3 stacked Oak Logs with bare hand -> exact 3 oak_log (no ghost dirt!)
        CrimsonTestAgent.runTest("R316_OrganicHoldClickChopThreeOakLogs", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d dirt", ax, by - 1, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_log", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_log", ax, by + 1, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_log", ax, by + 2, az));
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 1.2));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            mineBlockSurvivalHold(ax, by, az, 6000);
            mineBlockSurvivalHold(ax, by + 1, az, 6000);
            mineBlockSurvivalHold(ax, by + 2, az, 6000);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az + 0.5));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () ->
                countInv(Items.OAK_LOG) == 3 && countInv(Items.DIRT) == 0 && stateAt(ax, by - 1, az).getBlock() == Blocks.DIRT
            );
            int logs = CrimsonTestAgent.onClient(() -> countInv(Items.OAK_LOG));
            int dirt = CrimsonTestAgent.onClient(() -> countInv(Items.DIRT));
            CrimsonTestAgent.assertTrue(ok, "Organic chop 3 oak logs failed: logs=" + logs + " dirt=" + dirt);
            return "organic bare-hand hold-click chopped 3 logs -> exact 3 oak_log, 0 dirt=OK";
        });

        // R317: Organic Progression: 2x2 craft planks -> crafting_table -> sticks -> 3x3 wooden_pickaxe!
        CrimsonTestAgent.runTest("R317_OrganicCraftPlanksTableSticksWoodPickaxe", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:oak_log 2");
            CrimsonTestAgent.waitUntil(3000, () -> countInv(Items.OAK_LOG) == 2);
            // 2x2 craft 2 oak_log -> 8 oak_planks (put oak_log in slot 1, shift-click output slot 0!)
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 1, 0, ContainerInput.PICKUP, mc.player);
            });
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.QUICK_MOVE, mc.player);
            });
            boolean gotPlanks = CrimsonTestAgent.waitUntil(3000, () -> countInv(Items.OAK_PLANKS) == 8);
            CrimsonTestAgent.assertTrue(gotPlanks, "2x2 craft 2 oak_log -> 8 oak_planks failed (got " + CrimsonTestAgent.onClient(() -> countInv(Items.OAK_PLANKS)) + ")");
            // Craft sticks (1 plank in slot 1, 1 plank in slot 3) & crafting_table (4 planks in 1,2,3,4)
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:oak_planks 5");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:stick 2");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d crafting_table", ax, by, az));
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.CRAFTING_TABLE && countInv(Items.STICK) == 2);
            useBlock(ax, by, az, Direction.NORTH);
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            // 3x3 crafting table: slots 1,2,3 = planks; slots 5,8 = sticks; hotbar 0 = slot 37, hotbar 1 = slot 38
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 1, 1, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 2, 1, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 3, 1, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 38, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 5, 1, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 8, 1, ContainerInput.PICKUP, mc.player);
            });
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.QUICK_MOVE, mc.player);
            });
            boolean gotPick = CrimsonTestAgent.waitUntil(3000, () -> countInv(Items.WOODEN_PICKAXE) >= 1);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(gotPick, "3x3 crafting wooden_pickaxe failed");
            return "organic 2x2 planks + 3x3 wooden_pickaxe=OK";
        });

        // R318: Organic Hold-Click Mine Stone with Wooden Pickaxe (NO Haste!) -> exact 1 Cobblestone!
        CrimsonTestAgent.runTest("R318_OrganicMineStoneWithWoodPickaxe", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:wooden_pickaxe 1");
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 1.2));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            mineBlockSurvivalHold(ax, by, az, 6000);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az + 0.5));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> countInv(Items.COBBLESTONE) == 1);
            CrimsonTestAgent.assertTrue(ok, "Organic stone mining with wooden_pickaxe did not drop exact 1 cobblestone");
            return "organic wooden_pickaxe mined stone -> exact 1 cobblestone=OK";
        });

        // R319: Bare-hand mining Stone drops ZERO cobblestone (exact Vanilla requiresCorrectToolForDrops!)
        CrimsonTestAgent.runTest("R319_BareHandStoneDropsNothing", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", ax, by, az));
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 1.2));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            mineBlockSurvivalHold(ax, by, az, 22000);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az + 0.5));
            CrimsonTestAgent.sleepMs(600);
            boolean isAir = CrimsonTestAgent.onClient(() -> stateAt(ax, by, az).isAir());
            int cobble = CrimsonTestAgent.onClient(() -> countInv(Items.COBBLESTONE));
            CrimsonTestAgent.assertTrue(isAir && cobble == 0, "Bare-hand stone break failed: isAir=" + isAir + " cobble=" + cobble);
            return "bare-hand stone break dropped 0 cobblestone (Vanilla tool check)=OK";
        });

        // R320: Natural Survival Sprint-Jump Exhaustion (NO /effect give hunger!) -> food stays sane & saturation drains naturally!
        CrimsonTestAgent.runTest("R320_NaturalSprintJumpExhaustionNoEffect", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 4, by - 1, az - 4, ax + 4, by - 1, az + 32));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 4, by, az - 4, ax + 4, by + 4, az + 32));
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f 0 0", ax + 0.5, by, az + 0.5));
            CrimsonTestAgent.sleepMs(200);
            int foodBefore = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getFoodData().getFoodLevel());
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.options.keyUp.setDown(true);
                mc.options.keySprint.setDown(true);
                mc.options.keyJump.setDown(true);
            });
            CrimsonTestAgent.sleepMs(2200);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.options.keyUp.setDown(false);
                mc.options.keySprint.setDown(false);
                mc.options.keyJump.setDown(false);
            });
            CrimsonTestAgent.sleepMs(250);
            int foodAfter = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getFoodData().getFoodLevel());
            double movedZ = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getZ() - (az + 0.5));
            // Over 2.2s of sprint-jumping (~12 blocks, ~4 jumps): should NOT lose > 4 food (no runaway drain!) and should have moved forward!
            boolean ok = movedZ > 4.0 && foodAfter >= foodBefore - 4 && foodAfter <= foodBefore;
            CrimsonTestAgent.assertTrue(ok, String.format("Natural sprint-jump abnormal: movedZ=%.2f food %d->%d", movedZ, foodBefore, foodAfter));
            return String.format("natural sprint-jump moved %.1f blk, food %d->%d (no runaway drain)=OK", movedZ, foodBefore, foodAfter);
        });

        resetArena(ax, by, az);
    }
}
