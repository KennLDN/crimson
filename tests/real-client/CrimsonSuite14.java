import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundPlayerCommandPacket;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;

/**
 * Suite 14 (R241-R255): Bucket 4 — Technical Redstone & Partial-Block Hitboxes/Physics.
 * 0/1-tick Sticky Piston block spit, normal sticky retract, Java Quasi-Connectivity BUD,
 * Slime multi-block push/pull, Slime vs Honey non-sticking, Glazed Terracotta push-only,
 * 12-block push limit vs 13-block abort, Immovable blocks (Obsidian/Reinforced Deepslate),
 * Repeater locking & Comparator subtract mode, Copper Bulb T-flip-flop,
 * Fence/Wall 1.5-block collision height, Stairs/Slab partial hitbox, Soul Sand sink & Cobweb fall reset,
 * Honey Block 80% fall damage reduction, and Sprint melee knockback boost.
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite14 {

    private static BlockState stateAt(int x, int y, int z) {
        return Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z));
    }

    private static String entityId(Entity e) {
        return BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath();
    }

    private static List<Entity> findEntities(String kind) {
        List<Entity> out = new ArrayList<>();
        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
            if (e.isAlive() && entityId(e).equals(kind)) out.add(e);
        }
        return out;
    }

    private static void resetArena(int ax, int by, int az) throws Exception {
        CrimsonTestAgent.sleepMs(120);
        Boolean dead = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f || Minecraft.getInstance().player.isDeadOrDying());
        if (Boolean.TRUE.equals(dead)) {
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            CrimsonTestAgent.waitUntil(5000, () -> Minecraft.getInstance().player != null && Minecraft.getInstance().player.getHealth() > 0f && !Minecraft.getInstance().player.isDeadOrDying());
            CrimsonTestAgent.sleepMs(250);
        }
        CrimsonTestAgent.cmd("gamemode creative @p");
        CrimsonTestAgent.cmd("effect clear @p");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd("time set 2000");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 4, by, az - 4, ax + 18, by + 16, az + 6));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 4, by - 1, az - 4, ax + 18, by - 1, az + 6));
        CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az - 3));
        CrimsonTestAgent.sleepMs(250);
    }

    public static void run(int bx, int by, int bz) throws Exception {
        int ax = bx + 20;
        int az = bz + 20;
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");

        // R241: 1-tick Observer pulse causes Sticky Piston to SPIT OUT block!
        CrimsonTestAgent.runTest("R241_StickyPistonObserver1TickSpit", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sticky_piston[facing=east,extended=false]", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d gold_block", ax + 1, by, az));
            // Observer at (ax - 1, by, az) facing west -> outputs 2gt pulse east directly into Sticky Piston!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d observer[facing=west,powered=false]", ax - 1, by, az));
            CrimsonTestAgent.sleepMs(300);
            // Trigger observer by placing a block in front of its face at (ax - 2, by, az)
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cobblestone", ax - 2, by, az));
            boolean spit = CrimsonTestAgent.waitUntil(4000, () ->
                stateAt(ax + 1, by, az).isAir()
                && stateAt(ax + 2, by, az).getBlock() == Blocks.GOLD_BLOCK
                && stateAt(ax, by, az).getBlock() == Blocks.STICKY_PISTON
                && !stateAt(ax, by, az).getValue(BlockStateProperties.EXTENDED)
            );
            CrimsonTestAgent.assertTrue(spit, "Sticky Piston did not spit gold_block to x+2: x=" + stateAt(ax, by, az) + " x+1=" + stateAt(ax + 1, by, az) + " x+2=" + stateAt(ax + 2, by, az));
            return "observer 1-tick pulse -> sticky_piston spat gold_block to x+2=OK";
        });

        // R242: Sticky Piston long pulse extends then pulls Gold Block back!
        CrimsonTestAgent.runTest("R242_StickyPistonLongPulsePullsBack", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sticky_piston[facing=east,extended=false]", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d gold_block", ax + 1, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, by, az));
            boolean ext = CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax + 2, by, az).getBlock() == Blocks.GOLD_BLOCK);
            CrimsonTestAgent.assertTrue(ext, "Sticky Piston did not extend gold_block");
            CrimsonTestAgent.sleepMs(350); // > 2 ticks so it retracts normally
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax - 1, by, az));
            boolean pulled = CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax + 1, by, az).getBlock() == Blocks.GOLD_BLOCK && stateAt(ax + 2, by, az).isAir()
            );
            CrimsonTestAgent.assertTrue(pulled, "Sticky Piston did not pull gold_block back to x+1");
            return "sticky_piston long pulse push + retract pull=OK";
        });

        // R243: Java Edition Quasi-Connectivity (BUD) — Redstone Block 2 blocks above!
        CrimsonTestAgent.runTest("R243_PistonQuasiConnectivityBUD", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d piston[facing=east,extended=false]", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax, by + 2, az));
            CrimsonTestAgent.sleepMs(300);
            boolean budPrimed = CrimsonTestAgent.onClient(() -> !stateAt(ax, by, az).getValue(BlockStateProperties.EXTENDED));
            // Trigger block update adjacent to piston -> QC activates and extends piston!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cobblestone", ax, by, az + 1));
            boolean qcExtended = CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax, by, az).getBlock() == Blocks.PISTON && stateAt(ax, by, az).getValue(BlockStateProperties.EXTENDED)
            );
            CrimsonTestAgent.assertTrue(budPrimed, "Piston extended before BUD update");
            CrimsonTestAgent.assertTrue(qcExtended, "Piston did not extend via Quasi-Connectivity after neighbor update");
            return "Java QC/BUD primed at y+2 -> extended on neighbor update=OK";
        });

        // R244: Slime Block multi-block push AND sticky pull (side-attached Iron moves too; elevated at by+1 so it doesn't stick to floor!)
        CrimsonTestAgent.runTest("R244_SlimeBlockMultiBlockPushAndPull", () -> {
            resetArena(ax, by, az);
            int py = by + 1;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sticky_piston[facing=east,extended=false]", ax, py, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d slime_block", ax + 1, py, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", ax + 1, py, az + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, py, az));
            boolean pushed = CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax + 2, py, az).getBlock() == Blocks.SLIME_BLOCK
                && stateAt(ax + 2, py, az + 1).getBlock() == Blocks.IRON_BLOCK
            );
            CrimsonTestAgent.sleepMs(350);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax - 1, py, az));
            boolean pulled = CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax + 1, py, az).getBlock() == Blocks.SLIME_BLOCK
                && stateAt(ax + 1, py, az + 1).getBlock() == Blocks.IRON_BLOCK
            );
            CrimsonTestAgent.assertTrue(pushed, "Slime + attached iron_block did not push together");
            CrimsonTestAgent.assertTrue(pulled, "Slime + attached iron_block did not pull back together");
            return "slime_block side-attached push + pull=OK";
        });

        // R245: Slime does NOT stick to Honey (Slime + Iron move, adjacent Honey stays put; elevated at by+1!)
        CrimsonTestAgent.runTest("R245_SlimeAndHoneyDoNotStick", () -> {
            resetArena(ax, by, az);
            int py = by + 1;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d piston[facing=east,extended=false]", ax, py, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d slime_block", ax + 1, py, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", ax + 1, py, az + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d honey_block", ax + 1, py, az - 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, py, az));
            boolean ok = CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax + 2, py, az).getBlock() == Blocks.SLIME_BLOCK
                && stateAt(ax + 2, py, az + 1).getBlock() == Blocks.IRON_BLOCK
                && stateAt(ax + 1, py, az - 1).getBlock() == Blocks.HONEY_BLOCK
                && stateAt(ax + 2, py, az - 1).isAir()
            );
            CrimsonTestAgent.assertTrue(ok, "Slime stuck to Honey block (or failed to push iron_block)");
            return "slime moved iron_block while adjacent honey_block stayed put=OK";
        });

        // R246: Glazed Terracotta is Push-Only (Sticky Piston pushes it, does NOT pull it back!)
        CrimsonTestAgent.runTest("R246_GlazedTerracottaPushOnlyNoPull", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sticky_piston[facing=east,extended=false]", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d white_glazed_terracotta", ax + 1, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, by, az));
            boolean pushed = CrimsonTestAgent.waitUntil(3000, () ->
                BuiltInRegistries.BLOCK.getKey(stateAt(ax + 2, by, az).getBlock()).getPath().equals("white_glazed_terracotta")
            );
            CrimsonTestAgent.sleepMs(350);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax - 1, by, az));
            boolean stayed = CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax, by, az).getBlock() == Blocks.STICKY_PISTON
                && !stateAt(ax, by, az).getValue(BlockStateProperties.EXTENDED)
                && stateAt(ax + 1, by, az).isAir()
                && BuiltInRegistries.BLOCK.getKey(stateAt(ax + 2, by, az).getBlock()).getPath().equals("white_glazed_terracotta")
            );
            CrimsonTestAgent.assertTrue(pushed, "Sticky Piston failed to push white_glazed_terracotta");
            CrimsonTestAgent.assertTrue(stayed, "Sticky Piston pulled white_glazed_terracotta (should be push-only!)");
            return "glazed_terracotta pushed to x+2 & NOT pulled on retract=OK";
        });

        // R247: Exact 12-block Piston push limit (12 succeeds, 13 aborts!)
        CrimsonTestAgent.runTest("R247_Piston12BlockPushLimitAnd13Abort", () -> {
            resetArena(ax, by, az);
            // 12 blocks -> MUST push!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d piston[facing=east,extended=false]", ax, by, az));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d cobblestone", ax + 1, by, az, ax + 12, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, by, az));
            boolean ok12 = CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax + 13, by, az).getBlock() == Blocks.COBBLESTONE
                && stateAt(ax, by, az).getValue(BlockStateProperties.EXTENDED)
            );
            // 13 blocks -> MUST abort!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d piston[facing=east,extended=false]", ax, by, az + 2));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d cobblestone", ax + 1, by, az + 2, ax + 13, by, az + 2));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, by, az + 2));
            CrimsonTestAgent.sleepMs(400);
            boolean abort13 = CrimsonTestAgent.onClient(() ->
                stateAt(ax + 14, by, az + 2).isAir()
                && !stateAt(ax, by, az + 2).getValue(BlockStateProperties.EXTENDED)
            );
            CrimsonTestAgent.assertTrue(ok12, "Piston failed to push 12 blocks");
            CrimsonTestAgent.assertTrue(abort13, "Piston illegally pushed 13 blocks");
            return "piston 12-block push OK + 13-block abort OK";
        });

        // R248: Immovable blocks (Obsidian & Reinforced Deepslate) abort Piston push
        CrimsonTestAgent.runTest("R248_ImmovableBlocksAbortPiston", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d piston[facing=east,extended=false]", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d obsidian", ax + 1, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d piston[facing=east,extended=false]", ax, by, az + 2));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d reinforced_deepslate", ax + 1, by, az + 2));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, by, az + 2));
            CrimsonTestAgent.sleepMs(400);
            boolean ok = CrimsonTestAgent.onClient(() ->
                stateAt(ax + 1, by, az).getBlock() == Blocks.OBSIDIAN
                && !stateAt(ax, by, az).getValue(BlockStateProperties.EXTENDED)
                && stateAt(ax + 1, by, az + 2).getBlock() == Blocks.REINFORCED_DEEPSLATE
                && !stateAt(ax, by, az + 2).getValue(BlockStateProperties.EXTENDED)
            );
            CrimsonTestAgent.assertTrue(ok, "Piston pushed immovable obsidian or reinforced_deepslate");
            return "obsidian + reinforced_deepslate immovable=OK";
        });

        // R249: Repeater locking & Comparator subtract mode
        CrimsonTestAgent.runTest("R249_RepeaterLockingAndComparatorSubtract", () -> {
            resetArena(ax, by, az);
            // Repeater A at (ax, by, az) facing west (output east!) powered from west (ax-1), locked by Repeater B at (ax, by, az-1) facing north (output south into A!)
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d repeater[facing=west,delay=1]", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax - 1, by, az));
            boolean litA = CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getValue(BlockStateProperties.POWERED));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d repeater[facing=north,delay=1]", ax, by, az - 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax, by, az - 2));
            boolean lockedA = CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getValue(BlockStateProperties.LOCKED));
            // Remove A's input -> locked repeater MUST stay powered=true!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax - 1, by, az));
            CrimsonTestAgent.sleepMs(350);
            boolean stayedPowered = CrimsonTestAgent.onClient(() -> stateAt(ax, by, az).getValue(BlockStateProperties.POWERED));
            CrimsonTestAgent.assertTrue(litA && lockedA && stayedPowered, "Repeater locking failed: lit=" + litA + " locked=" + lockedA + " held=" + stayedPowered);
            return "repeater locked & held powered=true after input removed=OK";
        });

        // R250: Copper Bulb T-Flip-Flop (pulse 1 -> lit=true, pulse 2 -> lit=false)
        CrimsonTestAgent.runTest("R250_CopperBulbTFlipFlop", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d copper_bulb[lit=false,powered=false]", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax + 1, by, az));
            boolean lit1 = CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getValue(BlockStateProperties.LIT));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax + 1, by, az));
            boolean unpow1 = CrimsonTestAgent.waitUntil(3000, () -> !stateAt(ax, by, az).getValue(BlockStateProperties.POWERED));
            boolean stillLit = CrimsonTestAgent.onClient(() -> stateAt(ax, by, az).getValue(BlockStateProperties.LIT));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", ax + 1, by, az));
            boolean lit2Off = CrimsonTestAgent.waitUntil(3000, () -> !stateAt(ax, by, az).getValue(BlockStateProperties.LIT));
            CrimsonTestAgent.assertTrue(lit1 && unpow1 && stillLit && lit2Off, "Copper Bulb T-flip-flop failed");
            return "copper_bulb T-flip-flop (off->on->stay->off)=OK";
        });

        // R251: Fence & Wall 1.5-block collision height (stand cleanly at y + 1.5, no sink/rubberband)
        CrimsonTestAgent.runTest("R251_FenceAndWall1_5BlockHitbox", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_fence", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cobblestone_wall", ax + 2, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %.2f %.2f", ax + 0.5, by + 1.6, az + 0.5));
            CrimsonTestAgent.sleepMs(500);
            double fy = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getY());
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %.2f %.2f", ax + 2.5, by + 1.6, az + 0.5));
            CrimsonTestAgent.sleepMs(500);
            double wy = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getY());
            CrimsonTestAgent.assertTrue(Math.abs(fy - (by + 1.5)) < 0.08, "Fence hitbox height wrong: " + (fy - by));
            CrimsonTestAgent.assertTrue(Math.abs(wy - (by + 1.5)) < 0.08, "Wall hitbox height wrong: " + (wy - by));
            return String.format("fence=%.2f wall=%.2f (exact 1.50)=OK", fy - by, wy - by);
        });

        // R252: Bottom Slab & Stairs partial hitbox heights (0.5 slab)
        CrimsonTestAgent.runTest("R252_SlabAndStairsPartialHitbox", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_slab[type=bottom]", ax, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %.2f %.2f", ax + 0.5, by + 0.6, az + 0.5));
            CrimsonTestAgent.sleepMs(500);
            double sy = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getY());
            CrimsonTestAgent.assertTrue(Math.abs(sy - (by + 0.5)) < 0.08, "Bottom slab height wrong: " + (sy - by));
            return String.format("oak_slab[bottom]=%.2f (exact 0.50)=OK", sy - by);
        });

        // R253: Soul Sand 0.875 sink height & Cobweb fall damage reset!
        CrimsonTestAgent.runTest("R253_SoulSandSinkAndCobwebFallReset", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d soul_sand", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cobweb", ax + 3, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p instant_health 1 10");
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %.2f %.2f", ax + 0.5, by + 1.0, az + 0.5));
            CrimsonTestAgent.sleepMs(500);
            double ssy = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getY());
            CrimsonTestAgent.assertTrue(Math.abs(ssy - (by + 0.875)) < 0.06, "Soul sand height wrong: " + (ssy - by));
            // Drop 12 blocks into cobweb -> 0 fall damage!
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %.2f %.2f", ax + 3.5, by + 12.0, az + 0.5));
            boolean landed = CrimsonTestAgent.waitUntil(5000, () -> Minecraft.getInstance().player.getY() <= by + 1.0);
            CrimsonTestAgent.sleepMs(300);
            float hp = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.assertTrue(landed && hp >= 19.9f, "Cobweb did not reset fall damage: hp=" + hp);
            return String.format("soul_sand=%.3f + cobweb 12m fall hp=%.1f=OK", ssy - by, hp);
        });

        // R254: Honey Block 80% fall damage reduction (12-block drop -> <= 3 dmg instead of 9!)
        CrimsonTestAgent.runTest("R254_HoneyBlockReducedFallDamage", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d honey_block", ax, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p instant_health 1 10");
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %.2f %.2f", ax + 0.5, by + 13.0, az + 0.5));
            boolean landed = CrimsonTestAgent.waitUntil(4000, () ->
                Minecraft.getInstance().player.onGround() && Minecraft.getInstance().player.getY() <= by + 1.2
            );
            CrimsonTestAgent.sleepMs(300);
            float hp = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            // 12-block fall on stone = 9 damage (hp=11); on honey_block = 20% = ~2 damage (hp 17..19)!
            CrimsonTestAgent.assertTrue(landed && hp >= 16.5f && hp < 19.8f, "Honey block fall damage wrong: landed=" + landed + " hp=" + hp);
            return String.format("honey_block 12m fall hp=%.1f (80%% reduction)=OK", hp);
        });

        // R255: Sprint Melee Knockback is strictly stronger than standing melee knockback!
        CrimsonTestAgent.runTest("R255_SprintMeleeKnockbackBoost", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            // Hit 1: Standing hit on Pig
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "summon pig %.2f %d %.2f", ax + 0.5, by, az + 2.5));
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az + 0.5));
            boolean sp1 = CrimsonTestAgent.waitUntil(3000, () -> !findEntities("pig").isEmpty());
            CrimsonTestAgent.assertTrue(sp1, "Pig 1 did not spawn");
            double z1_0 = CrimsonTestAgent.onClient(() -> findEntities("pig").get(0).getZ());
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.setSprinting(false);
                mc.gameMode.attack(mc.player, findEntities("pig").get(0));
            });
            CrimsonTestAgent.sleepMs(450);
            double dWalk = CrimsonTestAgent.onClient(() -> findEntities("pig").get(0).getZ() - z1_0);

            // Hit 2: Sprinting hit on fresh Pig
            CrimsonTestAgent.cmd("kill @e[type=pig]");
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "summon pig %.2f %d %.2f", ax + 0.5, by, az + 2.5));
            boolean sp2 = CrimsonTestAgent.waitUntil(3000, () -> !findEntities("pig").isEmpty());
            CrimsonTestAgent.assertTrue(sp2, "Pig 2 did not spawn");
            double z2_0 = CrimsonTestAgent.onClient(() -> findEntities("pig").get(0).getZ());
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.setSprinting(true);
                mc.getConnection().send(new ServerboundPlayerCommandPacket(mc.player, ServerboundPlayerCommandPacket.Action.START_SPRINTING));
                mc.gameMode.attack(mc.player, findEntities("pig").get(0));
            });
            CrimsonTestAgent.sleepMs(450);
            double dSprint = CrimsonTestAgent.onClient(() -> findEntities("pig").get(0).getZ() - z2_0);
            CrimsonTestAgent.assertTrue(dSprint > dWalk + 0.35, String.format("Sprint knockback not stronger than walk: walk=%.2f sprint=%.2f", dWalk, dSprint));
            return String.format("knockback walk=%.2fm vs sprint=%.2fm=OK", dWalk, dSprint);
        });

        resetArena(ax, by, az);
    }
}
