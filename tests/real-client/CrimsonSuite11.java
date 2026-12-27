import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundPlayerInputPacket;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.inventory.ChestMenu;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.ChestType;
import net.minecraft.world.level.block.state.properties.RedstoneSide;
import net.minecraft.world.level.block.state.properties.StairsShape;
import net.minecraft.world.level.block.state.properties.WallSide;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 11 (R196-R210): Bucket 1 — Block State & updateShape Families.
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite11 {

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

    private static Block blockAt(int x, int y, int z) {
        return stateAt(x, y, z).getBlock();
    }

    private static String blockId(Block b) {
        return BuiltInRegistries.BLOCK.getKey(b).getPath();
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
        CrimsonTestAgent.sleepMs(120);
    }

    private static void useBlockSneaking(int x, int y, int z, Direction face) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.player.setShiftKeyDown(true);
            mc.getConnection().send(new ServerboundPlayerInputPacket(
                new Input(false, false, false, false, false, true, false)
            ));
            BlockPos bp = new BlockPos(x, y, z);
            Vec3 hit = new Vec3(
                x + 0.5 + face.getStepX() * 0.5,
                y + 0.5 + face.getStepY() * 0.5,
                z + 0.5 + face.getStepZ() * 0.5
            );
            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hit, face, bp, false));
            mc.player.setShiftKeyDown(false);
            mc.getConnection().send(new ServerboundPlayerInputPacket(
                new Input(false, false, false, false, false, false, false)
            ));
        });
        CrimsonTestAgent.sleepMs(150);
    }

    private static void breakCreative(int x, int y, int z) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.gameMode.startDestroyBlock(new BlockPos(x, y, z), Direction.UP);
        });
        CrimsonTestAgent.sleepMs(120);
    }

    private static void faceYawPitch(float yaw, float pitch) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.player.setYRot(yaw);
            mc.player.setXRot(pitch);
        });
        CrimsonTestAgent.sleepMs(150);
    }

    private static void clearArena(int ax, int by, int az) throws Exception {
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 3, by, az - 3, ax + 6, by + 5, az + 6));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 3, by - 1, az - 3, ax + 6, by - 1, az + 6));
        CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax + 1, by, az - 2));
        CrimsonTestAgent.sleepMs(250);
    }

    public static void run(int bx, int by, int bz) throws Exception {
        int ax = bx + 20;
        int az = bz + 20;
        CrimsonTestAgent.cmd("gamemode creative @p");
        CrimsonTestAgent.cmd("time set 6000");
        CrimsonTestAgent.cmd("weather clear");
        CrimsonTestAgent.sleepMs(200);

        // R196: Glass Pane & Stained Glass Pane auto-connect & disconnect
        CrimsonTestAgent.runTest("R196_GlassPaneAndStainedPaneUpdateShape", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:glass_pane 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:blue_stained_glass_pane 16");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", ax + 2, by, az));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ax + 1, by - 1, az, Direction.UP);
            boolean c1 = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState st = stateAt(ax + 1, by, az);
                return st.getBlock() == Blocks.GLASS_PANE && st.getValue(BlockStateProperties.EAST) && !st.getValue(BlockStateProperties.WEST);
            });
            selectSlot(1);
            useBlock(ax, by - 1, az, Direction.UP);
            boolean c2 = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState s0 = stateAt(ax, by, az);
                BlockState s1 = stateAt(ax + 1, by, az);
                return blockId(s0.getBlock()).equals("blue_stained_glass_pane")
                    && s1.getBlock() == Blocks.GLASS_PANE
                    && s0.getValue(BlockStateProperties.EAST)
                    && s1.getValue(BlockStateProperties.WEST)
                    && s1.getValue(BlockStateProperties.EAST);
            });
            breakCreative(ax + 2, by, az);
            boolean c3 = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState s1 = stateAt(ax + 1, by, az);
                return s1.getBlock() == Blocks.GLASS_PANE && !s1.getValue(BlockStateProperties.EAST) && s1.getValue(BlockStateProperties.WEST);
            });
            CrimsonTestAgent.assertTrue(c1, "Glass pane did not connect east to stone: " + stateAt(ax + 1, by, az));
            CrimsonTestAgent.assertTrue(c2, "Stained glass pane did not connect mutually: s0=" + stateAt(ax, by, az) + " s1=" + stateAt(ax + 1, by, az));
            CrimsonTestAgent.assertTrue(c3, "Glass pane did not disconnect east after stone broke: " + stateAt(ax + 1, by, az));
            return "glass_pane+blue_stained_pane connect+disconnect=OK";
        });

        // R197: Iron Bars & MC 26.4.1 Copper Bars connection
        CrimsonTestAgent.runTest("R197_IronBarsAndCopperBarsUpdateShape", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:iron_bars 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:copper_bars 16");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", ax + 2, by, az));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ax + 1, by - 1, az, Direction.UP);
            selectSlot(1);
            useBlock(ax, by - 1, az, Direction.UP);
            boolean ok = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState b0 = stateAt(ax, by, az);
                BlockState b1 = stateAt(ax + 1, by, az);
                return blockId(b0.getBlock()).equals("copper_bars")
                    && b1.getBlock() == Blocks.IRON_BARS
                    && b0.getValue(BlockStateProperties.EAST)
                    && b1.getValue(BlockStateProperties.WEST)
                    && b1.getValue(BlockStateProperties.EAST);
            });
            breakCreative(ax, by, az);
            boolean disc = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState b1 = stateAt(ax + 1, by, az);
                return b1.getBlock() == Blocks.IRON_BARS && !b1.getValue(BlockStateProperties.WEST);
            });
            CrimsonTestAgent.assertTrue(ok, "Iron bars + copper bars did not connect: b0=" + stateAt(ax, by, az) + " b1=" + stateAt(ax + 1, by, az));
            CrimsonTestAgent.assertTrue(disc, "Iron bars did not disconnect after copper bars broke: " + stateAt(ax + 1, by, az));
            return "iron_bars+copper_bars connect+disconnect=OK";
        });

        // R198: Stone Wall none/low + straight up=false vs T-junction up=true
        CrimsonTestAgent.runTest("R198_StoneWallLowStraightAndCornerUp", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:cobblestone_wall 16");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            useBlock(ax + 1, by - 1, az, Direction.UP);
            useBlock(ax + 2, by - 1, az, Direction.UP);
            boolean straight = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState m = stateAt(ax + 1, by, az);
                return m.getBlock() == Blocks.COBBLESTONE_WALL
                    && m.getValue(BlockStateProperties.WEST_WALL) == WallSide.LOW
                    && m.getValue(BlockStateProperties.EAST_WALL) == WallSide.LOW
                    && m.getValue(BlockStateProperties.NORTH_WALL) == WallSide.NONE
                    && m.getValue(BlockStateProperties.SOUTH_WALL) == WallSide.NONE
                    && !m.getValue(BlockStateProperties.UP);
            });
            useBlock(ax + 1, by - 1, az + 1, Direction.UP);
            boolean tee = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState m = stateAt(ax + 1, by, az);
                return m.getBlock() == Blocks.COBBLESTONE_WALL
                    && m.getValue(BlockStateProperties.SOUTH_WALL) == WallSide.LOW
                    && m.getValue(BlockStateProperties.UP);
            });
            CrimsonTestAgent.assertTrue(straight, "Straight 3-wall line failed: " + stateAt(ax + 1, by, az));
            CrimsonTestAgent.assertTrue(tee, "Wall T-junction failed: " + stateAt(ax + 1, by, az));
            return "wall straight up=false -> T-junction up=true OK";
        });

        // R199: Stone Wall Vertical Stacking (low -> tall) & Break Revert
        CrimsonTestAgent.runTest("R199_StoneWallTallStackAndRevert", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:cobblestone_wall 16");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            useBlock(ax + 1, by - 1, az, Direction.UP);
            useBlock(ax + 2, by - 1, az, Direction.UP);
            useBlock(ax, by, az, Direction.UP);
            useBlock(ax + 1, by, az, Direction.UP);
            useBlock(ax + 2, by, az, Direction.UP);
            boolean tall = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState bot = stateAt(ax + 1, by, az);
                return bot.getBlock() == Blocks.COBBLESTONE_WALL
                    && bot.getValue(BlockStateProperties.WEST_WALL) == WallSide.TALL
                    && bot.getValue(BlockStateProperties.EAST_WALL) == WallSide.TALL
                    && !bot.getValue(BlockStateProperties.UP);
            });
            breakCreative(ax + 1, by + 1, az);
            boolean reverted = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState bot = stateAt(ax + 1, by, az);
                return bot.getBlock() == Blocks.COBBLESTONE_WALL
                    && bot.getValue(BlockStateProperties.WEST_WALL) == WallSide.LOW
                    && bot.getValue(BlockStateProperties.EAST_WALL) == WallSide.LOW;
            });
            CrimsonTestAgent.assertTrue(tall, "Stacked walls did not promote to TALL: " + stateAt(ax + 1, by, az));
            CrimsonTestAgent.assertTrue(reverted, "Breaking upper wall did not revert to LOW: " + stateAt(ax + 1, by, az));
            return "wall low->tall->low vertical stack=OK";
        });

        // R200: Wall + Fence Gate in_wall=true & Wall connects to Gate + Glass Pane
        CrimsonTestAgent.runTest("R200_WallFenceGateInWallAndPaneConnect", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:cobblestone_wall 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:oak_fence_gate 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.2 with minecraft:glass_pane 16");
            CrimsonTestAgent.sleepMs(200);
            faceYawPitch(0f, 30f); // facing south (+Z) -> fence gate runs E-W
            selectSlot(0);
            useBlock(ax + 1, by - 1, az, Direction.UP);
            selectSlot(1);
            useBlock(ax + 2, by - 1, az, Direction.UP);
            selectSlot(2);
            useBlock(ax, by - 1, az, Direction.UP);
            boolean ok = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState w = stateAt(ax + 1, by, az);
                BlockState g = stateAt(ax + 2, by, az);
                BlockState p = stateAt(ax, by, az);
                return w.getBlock() == Blocks.COBBLESTONE_WALL
                    && g.getBlock() == Blocks.OAK_FENCE_GATE
                    && p.getBlock() == Blocks.GLASS_PANE
                    && g.getValue(BlockStateProperties.IN_WALL)
                    && w.getValue(BlockStateProperties.EAST_WALL) == WallSide.LOW
                    && w.getValue(BlockStateProperties.WEST_WALL) == WallSide.LOW
                    && p.getValue(BlockStateProperties.EAST);
            });
            CrimsonTestAgent.assertTrue(ok, "Wall/Gate/Pane failed: p=" + stateAt(ax, by, az) + " w=" + stateAt(ax + 1, by, az) + " g=" + stateAt(ax + 2, by, az));
            return "wall+gate(in_wall=true)+pane mutual connect=OK";
        });

        // R201: Wooden Fence vs Nether Brick Fence Separation
        CrimsonTestAgent.runTest("R201_WoodFenceVsNetherBrickFenceSeparation", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:oak_fence 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:spruce_fence 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.2 with minecraft:nether_brick_fence 16");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            useBlock(ax - 1, by - 1, az, Direction.UP);
            selectSlot(1);
            useBlock(ax, by - 1, az, Direction.UP);
            selectSlot(2);
            useBlock(ax + 1, by - 1, az, Direction.UP);
            useBlock(ax + 2, by - 1, az, Direction.UP);
            boolean ok = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState f0 = stateAt(ax - 1, by, az);
                BlockState f1 = stateAt(ax, by, az);
                BlockState f2 = stateAt(ax + 1, by, az);
                BlockState f3 = stateAt(ax + 2, by, az);
                return f0.getBlock() == Blocks.OAK_FENCE
                    && f1.getBlock() == Blocks.SPRUCE_FENCE
                    && f2.getBlock() == Blocks.NETHER_BRICK_FENCE
                    && f3.getBlock() == Blocks.NETHER_BRICK_FENCE
                    && f0.getValue(BlockStateProperties.EAST)
                    && f1.getValue(BlockStateProperties.WEST)
                    && !f1.getValue(BlockStateProperties.EAST)
                    && !f2.getValue(BlockStateProperties.WEST)
                    && f2.getValue(BlockStateProperties.EAST)
                    && f3.getValue(BlockStateProperties.WEST);
            });
            CrimsonTestAgent.assertTrue(ok, "Wood/nether fence separation failed: f1=" + stateAt(ax, by, az) + " f2=" + stateAt(ax + 1, by, az));
            return "oak+spruce connected, spruce!~nether_brick, nether+nether connected=OK";
        });

        // R202: Double Chest Auto-Join (left/right), 54-slot open, & Break Revert to single
        CrimsonTestAgent.runTest("R202_DoubleChestJoinOpenAndBreakRevert", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:chest 16");
            CrimsonTestAgent.sleepMs(200);
            faceYawPitch(0f, 30f); // looking south (+Z) -> chests face NORTH (-Z): west=LEFT, east=RIGHT
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            useBlock(ax + 1, by - 1, az, Direction.UP);
            boolean joined = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState c0 = stateAt(ax, by, az);
                BlockState c1 = stateAt(ax + 1, by, az);
                return c0.getBlock() == Blocks.CHEST
                    && c1.getBlock() == Blocks.CHEST
                    && c0.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.LEFT
                    && c1.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.RIGHT;
            });
            selectSlot(8); // empty hand to open chest cleanly
            useBlock(ax, by, az, Direction.NORTH);
            boolean opened54 = CrimsonTestAgent.waitUntil(2500, () ->
                Minecraft.getInstance().player.containerMenu instanceof ChestMenu cm && cm.getRowCount() == 6
            );
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.sleepMs(150);
            breakCreative(ax + 1, by, az);
            boolean reverted = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState c0 = stateAt(ax, by, az);
                return c0.getBlock() == Blocks.CHEST && c0.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.SINGLE;
            });
            CrimsonTestAgent.assertTrue(joined, "Adjacent chests did not join: c0=" + stateAt(ax, by, az) + " c1=" + stateAt(ax + 1, by, az));
            CrimsonTestAgent.assertTrue(opened54, "Double chest did not open 6-row (54-slot) ChestMenu");
            CrimsonTestAgent.assertTrue(reverted, "Remaining chest did not revert to SINGLE: " + stateAt(ax, by, az));
            return "double_chest left+right, 54-slot menu, break->single=OK";
        });

        // R203: Copper Chest Double Join & No Cross-Join Between Chest and Trapped Chest
        CrimsonTestAgent.runTest("R203_CopperChestJoinAndNoCrossJoin", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:copper_chest 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:chest 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.2 with minecraft:trapped_chest 16");
            CrimsonTestAgent.sleepMs(200);
            faceYawPitch(0f, 30f);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            useBlock(ax + 1, by - 1, az, Direction.UP);
            selectSlot(1);
            useBlock(ax, by - 1, az + 1, Direction.UP);
            selectSlot(2);
            useBlock(ax + 1, by - 1, az + 1, Direction.UP);
            boolean ok = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState cc0 = stateAt(ax, by, az);
                BlockState cc1 = stateAt(ax + 1, by, az);
                BlockState ch = stateAt(ax, by, az + 1);
                BlockState tr = stateAt(ax + 1, by, az + 1);
                return blockId(cc0.getBlock()).equals("copper_chest")
                    && blockId(cc1.getBlock()).equals("copper_chest")
                    && ch.getBlock() == Blocks.CHEST
                    && tr.getBlock() == Blocks.TRAPPED_CHEST
                    && cc0.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.LEFT
                    && cc1.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.RIGHT
                    && ch.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.SINGLE
                    && tr.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.SINGLE;
            });
            CrimsonTestAgent.assertTrue(ok, "Copper/chest/trapped failed: cc0=" + stateAt(ax, by, az) + " cc1=" + stateAt(ax + 1, by, az) + " ch=" + stateAt(ax, by, az + 1) + " tr=" + stateAt(ax + 1, by, az + 1));
            return "copper_chest double-join=OK, chest+trapped stay single=OK";
        });

        // R204: Sneak-Place Chest Next to Existing Chest Stays Single
        CrimsonTestAgent.runTest("R204_SneakPlaceChestStaysSingle", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:chest 16");
            CrimsonTestAgent.sleepMs(200);
            faceYawPitch(0f, 30f);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            useBlockSneaking(ax + 1, by - 1, az, Direction.UP);
            boolean ok = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState c0 = stateAt(ax, by, az);
                BlockState c1 = stateAt(ax + 1, by, az);
                return c0.getBlock() == Blocks.CHEST
                    && c1.getBlock() == Blocks.CHEST
                    && c0.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.SINGLE
                    && c1.getValue(BlockStateProperties.CHEST_TYPE) == ChestType.SINGLE;
            });
            CrimsonTestAgent.assertTrue(ok, "Sneak-placed chest did not stay SINGLE: c0=" + stateAt(ax, by, az) + " c1=" + stateAt(ax + 1, by, az));
            return "sneak-placed chest stays SINGLE=OK";
        });

        // R205: Redstone Wire Cross -> Straight Line -> L-Corner
        CrimsonTestAgent.runTest("R205_RedstoneWireCrossLineAndCorner", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:redstone 16");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            boolean cross = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState w = stateAt(ax, by, az);
                return w.getBlock() == Blocks.REDSTONE_WIRE
                    && w.getValue(BlockStateProperties.NORTH_REDSTONE) == RedstoneSide.SIDE
                    && w.getValue(BlockStateProperties.SOUTH_REDSTONE) == RedstoneSide.SIDE
                    && w.getValue(BlockStateProperties.EAST_REDSTONE) == RedstoneSide.SIDE
                    && w.getValue(BlockStateProperties.WEST_REDSTONE) == RedstoneSide.SIDE;
            });
            useBlock(ax + 1, by - 1, az, Direction.UP);
            boolean line = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState w = stateAt(ax, by, az);
                return w.getBlock() == Blocks.REDSTONE_WIRE
                    && w.getValue(BlockStateProperties.EAST_REDSTONE) == RedstoneSide.SIDE
                    && w.getValue(BlockStateProperties.WEST_REDSTONE) == RedstoneSide.SIDE
                    && w.getValue(BlockStateProperties.NORTH_REDSTONE) == RedstoneSide.NONE
                    && w.getValue(BlockStateProperties.SOUTH_REDSTONE) == RedstoneSide.NONE;
            });
            useBlock(ax, by - 1, az + 1, Direction.UP);
            boolean corner = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState w = stateAt(ax, by, az);
                return w.getBlock() == Blocks.REDSTONE_WIRE
                    && w.getValue(BlockStateProperties.EAST_REDSTONE) == RedstoneSide.SIDE
                    && w.getValue(BlockStateProperties.SOUTH_REDSTONE) == RedstoneSide.SIDE
                    && w.getValue(BlockStateProperties.NORTH_REDSTONE) == RedstoneSide.NONE
                    && w.getValue(BlockStateProperties.WEST_REDSTONE) == RedstoneSide.NONE;
            });
            CrimsonTestAgent.assertTrue(cross, "Isolated redstone wire failed: " + stateAt(ax, by, az));
            CrimsonTestAgent.assertTrue(line, "2-wire E-W line failed: " + stateAt(ax, by, az));
            CrimsonTestAgent.assertTrue(corner, "3-wire L-corner failed: " + stateAt(ax, by, az));
            return "redstone_wire cross->line->corner=OK";
        });

        // R206: Redstone Wire Step-Up (UP) & Step-Down (SIDE) on Ledge
        CrimsonTestAgent.runTest("R206_RedstoneWireStepUpOnLedge", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:redstone 16");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", ax + 1, by, az));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            useBlock(ax + 1, by, az, Direction.UP);
            boolean stepUp = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState lo = stateAt(ax, by, az);
                BlockState hi = stateAt(ax + 1, by + 1, az);
                return lo.getBlock() == Blocks.REDSTONE_WIRE
                    && hi.getBlock() == Blocks.REDSTONE_WIRE
                    && lo.getValue(BlockStateProperties.EAST_REDSTONE) == RedstoneSide.UP
                    && hi.getValue(BlockStateProperties.WEST_REDSTONE) == RedstoneSide.SIDE;
            });
            breakCreative(ax + 1, by + 1, az);
            boolean unstep = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState lo = stateAt(ax, by, az);
                return lo.getBlock() == Blocks.REDSTONE_WIRE && lo.getValue(BlockStateProperties.EAST_REDSTONE) != RedstoneSide.UP;
            });
            CrimsonTestAgent.assertTrue(stepUp, "Wire step-up failed: lo=" + stateAt(ax, by, az) + " hi=" + stateAt(ax + 1, by + 1, az));
            CrimsonTestAgent.assertTrue(unstep, "Wire break revert failed: lo=" + stateAt(ax, by, az));
            return "redstone_wire step-up UP/SIDE + break revert=OK";
        });

        // R207: Redstone Wire Repeater Axis-Only Connection & Target Block Connection
        CrimsonTestAgent.runTest("R207_RedstoneWireRepeaterAndTargetConnections", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:redstone 16");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d repeater[facing=east]", ax + 1, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d target", ax, by, az + 1));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            useBlock(ax + 1, by - 1, az + 1, Direction.UP);
            boolean ok = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState wA = stateAt(ax, by, az);
                BlockState wB = stateAt(ax + 1, by, az + 1);
                return wA.getBlock() == Blocks.REDSTONE_WIRE
                    && wB.getBlock() == Blocks.REDSTONE_WIRE
                    && wA.getValue(BlockStateProperties.EAST_REDSTONE) == RedstoneSide.SIDE
                    && wA.getValue(BlockStateProperties.SOUTH_REDSTONE) == RedstoneSide.SIDE
                    && wB.getValue(BlockStateProperties.WEST_REDSTONE) == RedstoneSide.SIDE
                    && wB.getValue(BlockStateProperties.NORTH_REDSTONE) == RedstoneSide.NONE;
            });
            CrimsonTestAgent.assertTrue(ok, "Wire repeater/target failed: wA=" + stateAt(ax, by, az) + " wB=" + stateAt(ax + 1, by, az + 1));
            return "wire connects to repeater axis + target, ignores repeater side=OK";
        });

        // R208: Stair Inner & Outer Corner Shape Update & Break Revert
        CrimsonTestAgent.runTest("R208_StairInnerOuterCornerAndRevert", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:oak_stairs 16");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            faceYawPitch(180f, 30f); // NORTH
            useBlock(ax, by - 1, az, Direction.UP);
            faceYawPitch(-90f, 30f); // EAST behind (az-1) -> OUTER_RIGHT
            useBlock(ax, by - 1, az - 1, Direction.UP);
            boolean outer = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState s1 = stateAt(ax, by, az);
                return s1.getBlock() == Blocks.OAK_STAIRS
                    && s1.getValue(BlockStateProperties.STAIRS_SHAPE) == StairsShape.OUTER_RIGHT;
            });
            breakCreative(ax, by, az - 1);
            boolean straight = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState s1 = stateAt(ax, by, az);
                return s1.getBlock() == Blocks.OAK_STAIRS
                    && s1.getValue(BlockStateProperties.STAIRS_SHAPE) == StairsShape.STRAIGHT;
            });
            faceYawPitch(-90f, 30f); // EAST in front (az+1) -> INNER_RIGHT
            useBlock(ax, by - 1, az + 1, Direction.UP);
            boolean inner = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState s1 = stateAt(ax, by, az);
                return s1.getBlock() == Blocks.OAK_STAIRS
                    && s1.getValue(BlockStateProperties.STAIRS_SHAPE) == StairsShape.INNER_RIGHT;
            });
            CrimsonTestAgent.assertTrue(outer, "Stair OUTER_RIGHT failed: " + stateAt(ax, by, az));
            CrimsonTestAgent.assertTrue(straight, "Stair STRAIGHT revert failed: " + stateAt(ax, by, az));
            CrimsonTestAgent.assertTrue(inner, "Stair INNER_RIGHT failed: " + stateAt(ax, by, az));
            return "oak_stairs OUTER_RIGHT -> STRAIGHT -> INNER_RIGHT=OK";
        });

        // R209: Waterlogging Placement Inside Water Source (Pane, Wall, Chest, Stair)
        CrimsonTestAgent.runTest("R209_WaterloggedPlacementAllFamilies", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:glass_pane 4");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:cobblestone_wall 4");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.2 with minecraft:chest 4");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.3 with minecraft:oak_stairs 4");
            int[][] pts = {{ax, az}, {ax + 2, az}, {ax, az + 1}, {ax + 2, az + 1}};
            for (int[] p : pts) {
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", p[0], by - 2, p[1]));
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d water", p[0], by - 1, p[1]));
            }
            CrimsonTestAgent.sleepMs(250);
            for (int i = 0; i < 4; i++) {
                selectSlot(i);
                useBlock(pts[i][0], by - 2, pts[i][1], Direction.UP);
            }
            boolean ok = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState b0 = stateAt(pts[0][0], by - 1, pts[0][1]);
                BlockState b1 = stateAt(pts[1][0], by - 1, pts[1][1]);
                BlockState b2 = stateAt(pts[2][0], by - 1, pts[2][1]);
                BlockState b3 = stateAt(pts[3][0], by - 1, pts[3][1]);
                return b0.getBlock() == Blocks.GLASS_PANE && b0.getValue(BlockStateProperties.WATERLOGGED)
                    && b1.getBlock() == Blocks.COBBLESTONE_WALL && b1.getValue(BlockStateProperties.WATERLOGGED)
                    && b2.getBlock() == Blocks.CHEST && b2.getValue(BlockStateProperties.WATERLOGGED)
                    && b3.getBlock() == Blocks.OAK_STAIRS && b3.getValue(BlockStateProperties.WATERLOGGED);
            });
            CrimsonTestAgent.assertTrue(ok, "Waterlogged placement failed: "
                + stateAt(pts[0][0], by - 1, pts[0][1]) + " / "
                + stateAt(pts[1][0], by - 1, pts[1][1]) + " / "
                + stateAt(pts[2][0], by - 1, pts[2][1]) + " / "
                + stateAt(pts[3][0], by - 1, pts[3][1]));
            return "pane+wall+chest+stair waterlogged=true on placement=OK";
        });

        // R210: Breaking Waterlogged Block Leaves Water Source Behind
        CrimsonTestAgent.runTest("R210_BreakWaterloggedBlockLeavesWater", () -> {
            clearArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", ax, by - 2, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_stairs[waterlogged=true]", ax, by - 1, az));
            CrimsonTestAgent.sleepMs(250);
            breakCreative(ax, by - 1, az);
            boolean leftWater = CrimsonTestAgent.waitUntil(2500, () ->
                blockAt(ax, by - 1, az) == Blocks.WATER
            );
            CrimsonTestAgent.assertTrue(leftWater, "Breaking waterlogged stair left: " + stateAt(ax, by - 1, az));
            return "breaking waterlogged stair -> leaves Blocks.WATER=OK";
        });

        clearArena(ax, by, az);
    }
}
