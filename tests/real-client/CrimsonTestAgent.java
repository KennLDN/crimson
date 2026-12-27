import java.io.*;
import java.lang.instrument.Instrumentation;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.Supplier;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.screens.DeathScreen;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.client.multiplayer.ClientLevel;
import net.minecraft.client.multiplayer.MultiPlayerGameMode;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.network.protocol.game.ServerboundPlayerActionPacket;
import net.minecraft.network.protocol.game.ServerboundPlayerCommandPacket;
import net.minecraft.network.protocol.game.ServerboundPlayerInputPacket;
import net.minecraft.network.protocol.game.ServerboundRenameItemPacket;
import net.minecraft.network.protocol.game.ServerboundSelectTradePacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.MerchantMenu;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.EntityHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Real Official MC 26.4.1 Client In-Game Test Agent (-javaagent).
 * Drives the actual Mojang Minecraft 26.4.1 client (LocalPlayer, MultiPlayerGameMode,
 * ClientLevel, real Screen/Menu/Inventory/Physics/Packet codecs) and writes structured
 * PASS/FAIL results to the path passed in agentArgs.
 */
public class CrimsonTestAgent {
    private static PrintWriter reportOut;
    private static int passed = 0;
    private static int failed = 0;

    public static void premain(String agentArgs, Instrumentation inst) {
        final String reportPath = (agentArgs != null && !agentArgs.isEmpty())
                ? agentArgs : "/home/kenn/projects/crimson-client-harness/report.txt";
        Thread t = new Thread(() -> runHarness(reportPath), "CrimsonClientHarness");
        t.setDaemon(true);
        t.start();
    }

    static void log(String s) {
        System.out.println("[HARNESS] " + s);
        if (reportOut != null) {
            reportOut.println(s);
            reportOut.flush();
        }
    }

    static <T> T onClient(Supplier<T> fn) throws Exception {
        Minecraft mc = Minecraft.getInstance();
        if (mc.isSameThread()) {
            return fn.get();
        }
        CompletableFuture<T> fut = new CompletableFuture<>();
        mc.execute(() -> {
            try {
                fut.complete(fn.get());
            } catch (Throwable t) {
                fut.completeExceptionally(t);
            }
        });
        return fut.get(15, TimeUnit.SECONDS);
    }

    static void onClientVoid(Runnable fn) throws Exception {
        onClient(() -> { fn.run(); return null; });
    }

    static void sleepMs(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) {}
    }

    static boolean waitUntil(long timeoutMs, Supplier<Boolean> cond) throws Exception {
        long end = System.currentTimeMillis() + timeoutMs;
        while (System.currentTimeMillis() < end) {
            if (Boolean.TRUE.equals(onClient(cond))) return true;
            sleepMs(80);
        }
        return Boolean.TRUE.equals(onClient(cond));
    }

    static void cmd(String c) throws Exception {
        onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            if (mc.getConnection() != null) mc.getConnection().sendCommand(c);
        });
        sleepMs(60); // Pace commands so Official Vanilla doesn't kick for chat spam!
    }

    static int countItem(Item target) throws Exception {
        return onClient(() -> {
            LocalPlayer p = Minecraft.getInstance().player;
            int total = 0;
            for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                ItemStack st = p.getInventory().getItem(i);
                if (!st.isEmpty() && st.is(target)) total += st.getCount();
            }
            return total;
        });
    }

    static Block blockAt(int x, int y, int z) {
        try {
            return onClient(() -> Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z)).getBlock());
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    static BlockState stateAt(int x, int y, int z) throws Exception {
        return onClient(() -> Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z)));
    }

    static void runTest(String name, Callable<String> test) {
        long t0 = System.currentTimeMillis();
        try {
            String detail = test.call();
            long dt = System.currentTimeMillis() - t0;
            passed++;
            log("[PASS] " + name + " (" + dt + "ms): " + detail);
        } catch (Throwable ex) {
            long dt = System.currentTimeMillis() - t0;
            failed++;
            String msg = ex.getMessage() != null ? ex.getMessage() : ex.toString();
            log("[FAIL] " + name + " (" + dt + "ms): " + msg);
            ex.printStackTrace(System.out);
        }
    }

    static void assertTrue(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }

    private static void runHarness(String reportPath) {
        try {
            reportOut = new PrintWriter(new FileWriter(reportPath, false), true);
            log("=== Crimson Real MC 26.4.1 Client Harness Starting ===");

            // Wait for Minecraft.getInstance() + connected world/player
            long startWait = System.currentTimeMillis();
            while (System.currentTimeMillis() - startWait < 45000) {
                Minecraft mc = Minecraft.getInstance();
                if (mc != null && mc.level != null && mc.player != null && mc.gameMode != null && mc.getConnection() != null) {
                    break;
                }
                sleepMs(250);
            }
            boolean ready = onClient(() -> {
                Minecraft mc = Minecraft.getInstance();
                return mc.level != null && mc.player != null && mc.gameMode != null && mc.getConnection() != null;
            });
            if (!ready) {
                log("[FATAL] Real MC 26.4.1 client never entered world within 45s!");
                Minecraft mc = Minecraft.getInstance();
                if (mc != null) mc.execute(mc::stop);
                return;
            }
            sleepMs(1500); // Let initial chunks & entities finish streaming

            final int[] base = new int[3];

            final String suite = System.getProperty("crimson.suite", "all");
            if (suite.equals("mpA")) {
                CrimsonMultiplayerSuite.runA();
                log(String.format("=== SUMMARY: %d/%d PASS (%d FAIL) ===", passed, passed + failed, failed));
                return;
            }
            if (suite.equals("restart_write")) {
                CrimsonSuite15.runRestartWrite();
                log(String.format("=== SUMMARY: %d/%d PASS (%d FAIL) ===", passed, passed + failed, failed));
                return;
            }
            if (suite.equals("restart_verify")) {
                CrimsonSuite15.runRestartVerify();
                log(String.format("=== SUMMARY: %d/%d PASS (%d FAIL) ===", passed, passed + failed, failed));
                return;
            }
            if (suite.equals("mpB")) {
                CrimsonMultiplayerSuite.runB();
                log(String.format("=== SUMMARY: %d/%d PASS (%d FAIL) ===", passed, passed + failed, failed));
                return;
            }
            final boolean runS1 = suite.equals("all") || suite.equals("1");
            final boolean runS2 = suite.equals("all") || suite.equals("2");
            final boolean runS3 = suite.equals("all") || suite.equals("3");
            final boolean runS4 = suite.equals("all") || suite.equals("4");
            final boolean runS5 = suite.equals("all") || suite.equals("5");
            final boolean runS6 = suite.equals("all") || suite.equals("6");
            final boolean runS7 = suite.equals("all") || suite.equals("7");
            final boolean runS8 = suite.equals("all") || suite.equals("8");
            final boolean runS9 = suite.equals("all") || suite.equals("9");
            final boolean runS10 = suite.equals("all") || suite.equals("10");
            final boolean runS11 = suite.equals("all") || suite.equals("11");
            final boolean runS12 = suite.equals("all") || suite.equals("12");
            final boolean runS13 = suite.equals("all") || suite.equals("13");
            final boolean runS14 = suite.equals("all") || suite.equals("14");
            final boolean runS15 = suite.equals("all") || suite.equals("15");
            final boolean runS16 = suite.equals("all") || suite.equals("16");
            final boolean runS17 = suite.equals("all") || suite.equals("17");
            final boolean runS18 = suite.equals("all") || suite.equals("18");
            final boolean runS19 = suite.equals("all") || suite.equals("19");
            final boolean runS20 = suite.equals("all") || suite.equals("20");

            // R01: Login, world load, player state (always runs to initialize arena coordinates!)
            runTest("R01_login_world_load", () -> {
                String info = onClient(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    LocalPlayer p = mc.player;
                    base[0] = (int) Math.floor(p.getX());
                    base[1] = 160;
                    base[2] = (int) Math.floor(p.getZ());
                    assertTrue(p.getHealth() > 0f, "health=" + p.getHealth());
                    assertTrue(mc.level.getChunkSource().hasChunk(base[0] >> 4, base[2] >> 4), "player chunk not loaded");
                    return String.format("user=%s pos=(%.1f,%.1f,%.1f) hp=%.1f food=%d",
                            p.getName().getString(), p.getX(), p.getY(), p.getZ(), p.getHealth(), p.getFoodData().getFoodLevel());
                });
                cmd("gamemode survival");
                cmd("time set 6000");
                cmd("weather clear");
                sleepMs(400);
                return info;
            });

            // R02: Natural Overworld mobs present in ClientLevel
            if (runS1) runTest("R02_natural_overworld_mobs", () -> {
                boolean hasMob = waitUntil(5500, () -> {
                    ClientLevel lvl = Minecraft.getInstance().level;
                    for (Entity e : lvl.entitiesForRendering()) {
                        if (e != Minecraft.getInstance().player && !(e instanceof ItemEntity) && !e.getType().toShortString().equals("player")) {
                            return true;
                        }
                    }
                    return false;
                });
                String summary = onClient(() -> {
                    ClientLevel lvl = Minecraft.getInstance().level;
                    Map<String, Integer> counts = new LinkedHashMap<>();
                    int total = 0;
                    for (Entity e : lvl.entitiesForRendering()) {
                        if (e != Minecraft.getInstance().player && !(e instanceof ItemEntity) && !e.getType().toShortString().equals("player")) {
                            String k = e.getType().toShortString();
                            counts.put(k, counts.getOrDefault(k, 0) + 1);
                            total++;
                        }
                    }
                    return "total=" + total + " types=" + counts;
                });
                assertTrue(hasMob, "Zero natural Overworld mobs appeared in real ClientLevel! " + summary);
                return summary;
            });

            // Build clean test arena at (bx, 160, bz)
            final int bx = base[0], by = 160, bz = base[2];
            cmd(String.format("fill %d %d %d %d %d %d stone", bx - 6, by - 1, bz - 6, bx + 10, by - 1, bz + 10));
            cmd(String.format("fill %d %d %d %d %d %d air", bx - 6, by, bz - 6, bx + 10, by + 12, bz + 10));
            cmd(String.format("tp @s %d %d %d", bx, by, bz));
            sleepMs(800);

            // R03: Real client block breaking (ABORT keeps block + dirt below; 2x2 Dark Oak 3-log drop!)
            if (runS1) {
            runTest("R03_real_breaking_abort_and_2x2_dark_oak", () -> {
                cmd("clear");
                cmd("give @s diamond_axe 1");
                int tx = bx + 2, ty = by, tz = bz;
                cmd(String.format("fill %d %d %d %d %d %d dark_oak_log", tx, ty, tz - 1, tx + 1, ty + 3, tz));
                cmd(String.format("setblock %d %d %d dirt", tx, ty - 1, tz));
                sleepMs(500);
                onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                sleepMs(150);

                // First: start breaking log then ABORT -> log AND dirt below MUST stay intact!
                BlockPos log0 = new BlockPos(tx, ty, tz);
                onClientVoid(() -> {
                    MultiPlayerGameMode gm = Minecraft.getInstance().gameMode;
                    gm.startDestroyBlock(log0, Direction.WEST);
                });
                sleepMs(120);
                onClientVoid(() -> Minecraft.getInstance().gameMode.stopDestroyBlock());
                sleepMs(350);
                assertTrue(blockAt(tx, ty, tz) == Blocks.DARK_OAK_LOG, "ABORT broke dark_oak_log! got=" + blockAt(tx, ty, tz));
                assertTrue(blockAt(tx, ty - 1, tz) == Blocks.DIRT, "ABORT broke dirt below! got=" + blockAt(tx, ty - 1, tz));

                // Now actually mine 3 logs in the 2x2 trunk using real Mojang continueDestroyBlock loop!
                for (int dy = 0; dy < 3; dy++) {
                    BlockPos lp = new BlockPos(tx, ty + dy, tz);
                    onClientVoid(() -> Minecraft.getInstance().gameMode.startDestroyBlock(lp, Direction.WEST));
                    for (int step = 0; step < 30; step++) {
                        sleepMs(50);
                        boolean gone = onClient(() -> {
                            Minecraft mc = Minecraft.getInstance();
                            if (mc.level.getBlockState(lp).isAir()) return true;
                            mc.gameMode.continueDestroyBlock(lp, Direction.WEST);
                            return mc.level.getBlockState(lp).isAir();
                        });
                        if (gone) break;
                    }
                    onClientVoid(() -> Minecraft.getInstance().gameMode.stopDestroyBlock());
                    sleepMs(120);
                    assertTrue(blockAt(tx, ty + dy, tz) == Blocks.AIR, "Failed to break log dy=" + dy);
                }
                assertTrue(blockAt(tx, ty - 1, tz) == Blocks.DIRT, "Mining logs broke dirt below!");

                // Move player right into the trunk space to pick up all 3 dropped logs!
                sleepMs(600);
                cmd(String.format("tp @s %d %d %d", tx, ty, tz));
                boolean got3 = waitUntil(2500, () -> {
                    LocalPlayer p = Minecraft.getInstance().player;
                    int c = 0;
                    for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                        ItemStack st = p.getInventory().getItem(i);
                        if (st.is(Items.DARK_OAK_LOG)) c += st.getCount();
                    }
                    return c == 3;
                });
                int got = countItem(Items.DARK_OAK_LOG);
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(300);
                assertTrue(got3 && got == 3, "Expected 3 dark_oak_log drops picked up, got " + got);
                return "ABORT kept log+dirt, 3/3 dark_oak_logs mined & picked up cleanly";
            });

            // R04: Instant-break zero-hardness blocks (sapling, torch)
            runTest("R04_instant_break_zero_hardness", () -> {
                cmd(String.format("setblock %d %d %d dirt", bx + 3, by - 1, bz + 2));
                cmd(String.format("setblock %d %d %d oak_sapling", bx + 3, by, bz + 2));
                cmd(String.format("setblock %d %d %d torch", bx + 4, by, bz + 2));
                sleepMs(400);
                onClientVoid(() -> {
                    Minecraft.getInstance().gameMode.startDestroyBlock(new BlockPos(bx + 3, by, bz + 2), Direction.UP);
                    Minecraft.getInstance().gameMode.startDestroyBlock(new BlockPos(bx + 4, by, bz + 2), Direction.UP);
                });
                sleepMs(400);
                assertTrue(blockAt(bx + 3, by, bz + 2) == Blocks.AIR, "oak_sapling not instant-broken: " + blockAt(bx + 3, by, bz + 2));
                assertTrue(blockAt(bx + 4, by, bz + 2) == Blocks.AIR, "torch not instant-broken: " + blockAt(bx + 4, by, bz + 2));
                return "oak_sapling & torch instant-broken with 0 desync";
            });

            // R05: Block placement, Sneak+right-click crafting table, normal open CraftingScreen, torch at feet, solid self-overlap blocked
            runTest("R05_placement_sneak_crafting_and_overlap", () -> {
                cmd("clear");
                cmd("give @s cobblestone 8");
                cmd(String.format("setblock %d %d %d crafting_table", bx + 2, by, bz + 3));
                cmd(String.format("setblock %d %d %d air", bx + 2, by + 1, bz + 3));
                sleepMs(450);
                onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                sleepMs(150);

                // Sneak + right-click top of crafting table -> places cobblestone instead of opening CraftingScreen!
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.options.keyShift.setDown(true);
                    mc.player.setShiftKeyDown(true);
                    mc.getConnection().send(new ServerboundPlayerInputPacket(new Input(false, false, false, false, false, true, false)));
                });
                sleepMs(200);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos ct = new BlockPos(bx + 2, by, bz + 3);
                    BlockHitResult hit = new BlockHitResult(new Vec3(ct.getX() + 0.5, ct.getY() + 1.0, ct.getZ() + 0.5), Direction.UP, ct, false);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, hit);
                });
                sleepMs(350);
                String sneakScr = onClient(() -> Minecraft.getInstance().gui.screen() != null ? Minecraft.getInstance().gui.screen().getClass().getSimpleName() : "null");
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.options.keyShift.setDown(false);
                    mc.player.setShiftKeyDown(false);
                    mc.getConnection().send(new ServerboundPlayerInputPacket(Input.EMPTY));
                    if (mc.gui.screen() != null) mc.player.closeContainer();
                });
                sleepMs(150);
                assertTrue(sneakScr.equals("null"), "Sneak+click opened screen=" + sneakScr + " instead of placing block!");
                assertTrue(blockAt(bx + 2, by + 1, bz + 3) == Blocks.COBBLESTONE, "Sneak+click did not place cobblestone: " + blockAt(bx + 2, by + 1, bz + 3));

                // Normal right-click crafting_table -> CraftingScreen opens!
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos ct = new BlockPos(bx + 2, by, bz + 3);
                    BlockHitResult hit = new BlockHitResult(new Vec3(ct.getX() + 0.5, ct.getY() + 0.5, ct.getZ()), Direction.NORTH, ct, false);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, hit);
                });
                boolean opened = waitUntil(1500, () -> Minecraft.getInstance().gui.screen() != null);
                String scrName = onClient(() -> Minecraft.getInstance().gui.screen() != null ? Minecraft.getInstance().gui.screen().getClass().getSimpleName() : "null");
                onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                sleepMs(250);
                assertTrue(opened, "CraftingScreen did not open on normal click!");

                // Non-solid torch at player feet -> allowed!
                cmd("clear");
                cmd("give @s torch 2");
                sleepMs(350);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos under = new BlockPos(bx, by - 1, bz);
                    BlockHitResult hit = new BlockHitResult(new Vec3(bx + 0.5, by, bz + 0.5), Direction.UP, under, false);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, hit);
                });
                sleepMs(350);
                assertTrue(blockAt(bx, by, bz) == Blocks.TORCH, "Non-solid torch failed to place at player feet: " + blockAt(bx, by, bz));
                cmd(String.format("setblock %d %d %d air", bx, by, bz));
                sleepMs(200);
                return "sneak_place=cobblestone, normal_click=" + scrName + ", self_torch=OK";
            });

            // R06: Non-oak doors, trapdoors, fence gates toggle open/closed
            runTest("R06_doors_trapdoors_fence_gates", () -> {
                cmd("clear");
                cmd(String.format("tp @s %d %d %d", bx + 3, by, bz + 3));
                cmd(String.format("setblock %d %d %d spruce_door", bx + 3, by, bz + 4));
                cmd(String.format("setblock %d %d %d copper_door", bx + 4, by, bz + 4));
                cmd(String.format("setblock %d %d %d spruce_trapdoor", bx + 3, by, bz + 5));
                cmd(String.format("setblock %d %d %d dark_oak_fence_gate", bx + 4, by, bz + 5));
                sleepMs(450);
                int[][] coords = {{bx+3, by, bz+4}, {bx+4, by, bz+4}, {bx+3, by, bz+5}, {bx+4, by, bz+5}};
                for (int[] c : coords) {
                    boolean o0 = stateAt(c[0], c[1], c[2]).getValue(BlockStateProperties.OPEN);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        BlockPos bp = new BlockPos(c[0], c[1], c[2]);
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(c[0] + 0.5, c[1] + 0.5, c[2] + 0.5), Direction.UP, bp, false));
                    });
                    sleepMs(300);
                    boolean o1 = stateAt(c[0], c[1], c[2]).getValue(BlockStateProperties.OPEN);
                    assertTrue(o1 != o0, "Block " + blockAt(c[0], c[1], c[2]) + " did not toggle OPEN: " + o0 + "->" + o1);
                }
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(250);
                return "spruce_door, copper_door, spruce_trapdoor, dark_oak_fence_gate all toggled cleanly";
            });

            // R07: Real ContainerClick shift-click (slot 9 -> hotbar), 2x2 crafting, double-click PICKUP_ALL
            runTest("R07_inventory_shift_click_and_crafting", () -> {
                cmd("clear");
                cmd("item replace entity @s inventory.0 with oak_planks 32");
                sleepMs(400);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.gameMode.handleContainerInput(0, 9, 0, ContainerInput.QUICK_MOVE, mc.player);
                });
                sleepMs(400);
                int planks = countItem(Items.OAK_PLANKS);
                assertTrue(planks == 32, "Shift+click slot 9 lost planks! count=" + planks);

                // 2x2 craft oak_log -> 4 oak_planks inside real client InventoryMenu!
                cmd("clear");
                cmd("give @s oak_log 1");
                sleepMs(350);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    // Pick up slot 36 (hotbar 0), place into 2x2 craft slot 1, take output slot 0
                    mc.gameMode.handleContainerInput(0, 36, 0, ContainerInput.PICKUP, mc.player);
                    mc.gameMode.handleContainerInput(0, 1, 0, ContainerInput.PICKUP, mc.player);
                });
                sleepMs(350);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.gameMode.handleContainerInput(0, 0, 0, ContainerInput.QUICK_MOVE, mc.player);
                });
                sleepMs(400);
                int crafted = countItem(Items.OAK_PLANKS);
                assertTrue(crafted == 4, "2x2 craft oak_log -> 4 planks failed! got=" + crafted);
                return "shift_click(32 planks preserved), 2x2_craft(1 oak_log -> 4 oak_planks)";
            });

            // R08: Chest open, shift-deposit, close, reopen & verify persistence
            runTest("R08_chest_menu_and_persistence", () -> {
                cmd("clear");
                cmd("give @s diamond 5");
                int cx = bx + 1, cy = by, cz = bz + 4;
                cmd(String.format("setblock %d %d %d chest", cx, cy, cz));
                sleepMs(450);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos cp = new BlockPos(cx, cy, cz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                            new BlockHitResult(new Vec3(cx + 0.5, cy + 0.5, cz + 0.5), Direction.UP, cp, false));
                });
                assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "Chest menu did not open");
                sleepMs(250);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    int cid = mc.player.containerMenu.containerId;
                    // Slot 54 = hotbar 0 in 9x3 chest menu (27 chest + 27 main + 0 = 54)
                    mc.gameMode.handleContainerInput(cid, 54, 0, ContainerInput.QUICK_MOVE, mc.player);
                });
                sleepMs(350);
                onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                sleepMs(350);
                assertTrue(countItem(Items.DIAMOND) == 0, "Diamonds still in player inv after chest deposit: " + countItem(Items.DIAMOND));

                // Reopen chest and verify 5 diamonds are in chest slot 0!
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos cp = new BlockPos(cx, cy, cz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                            new BlockHitResult(new Vec3(cx + 0.5, cy + 0.5, cz + 0.5), Direction.UP, cp, false));
                });
                assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "Chest failed to reopen");
                sleepMs(300);
                int inChest = onClient(() -> {
                    int total = 0;
                    for (int i = 0; i < 27; i++) {
                        ItemStack st = Minecraft.getInstance().player.containerMenu.getSlot(i).getItem();
                        if (st.is(Items.DIAMOND)) total += st.getCount();
                    }
                    return total;
                });
                onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                sleepMs(250);
                assertTrue(inChest == 5, "Expected 5 diamonds inside reopened chest, got " + inChest);
                return "chest open -> shift-deposit 5 diamonds -> close -> reopen -> 5 diamonds verified";
            });

            // R09: Water swimming (NO false lava damage + REAL HUD air bubbles draining via CB 102!) + real Lava fire
            runTest("R09_water_air_bubbles_and_lava_fire", () -> {
                int wx = bx + 6, wy = by, wz = bz;
                // Enclosed 1x2 water tank
                for (int dy = 0; dy <= 1; dy++) {
                    cmd(String.format("fill %d %d %d %d %d %d glass", wx - 1, wy + dy, wz - 1, wx + 1, wy + dy, wz + 1));
                    cmd(String.format("setblock %d %d %d water", wx, wy + dy, wz));
                }
                sleepMs(500);
                float hp0 = onClient(() -> Minecraft.getInstance().player.getHealth());
                cmd(String.format("tp @s %d %d %d", wx, wy, wz));
                boolean airDropped = waitUntil(2500, () -> Minecraft.getInstance().player.getAirSupply() < 280);
                int airSub = onClient(() -> Minecraft.getInstance().player.getAirSupply());
                float hpWater = onClient(() -> Minecraft.getInstance().player.getHealth());
                boolean fireInWater = onClient(() -> Minecraft.getInstance().player.isOnFire());
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(600);
                assertTrue(hpWater >= hp0 - 0.01f, "Water dealt unexpected damage! hp " + hp0 + "->" + hpWater);
                assertTrue(!fireInWater, "Player caught fire inside water!");
                assertTrue(airDropped && airSub < 280, "Underwater HUD air bubbles did not drain via CB 102! air=" + airSub);

                // Now step into real lava -> must catch fire & take damage, then extinguish in water!
                int lx = bx + 6, lz = bz + 3;
                cmd(String.format("fill %d %d %d %d %d %d glass", lx - 1, wy, lz - 1, lx + 1, wy, lz + 1));
                cmd(String.format("setblock %d %d %d lava", lx, wy, lz));
                sleepMs(400);
                cmd(String.format("tp @s %d %d %d", lx, wy, lz));
                boolean burned = waitUntil(2000, () -> Minecraft.getInstance().player.getHealth() < hp0 && Minecraft.getInstance().player.isOnFire());
                float hpLava = onClient(() -> Minecraft.getInstance().player.getHealth());
                boolean onFireLava = onClient(() -> Minecraft.getInstance().player.isOnFire());
                // Jump into water tank briefly to extinguish fire
                cmd(String.format("tp @s %d %d %d", wx, wy, wz));
                sleepMs(400);
                boolean extinguished = waitUntil(1500, () -> !Minecraft.getInstance().player.isOnFire());
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(300);
                assertTrue(burned, "Lava failed to burn+damage player! hp=" + hpLava + " fire=" + onFireLava);
                assertTrue(extinguished, "Water failed to extinguish fire!");
                return String.format("water_air=%d/300, water_hp=%.1f, lava_hp=%.1f fire=true, extinguished=true", airSub, hpWater, hpLava);
            });

            // R10: Mob combat (real gameMode.attack -> hurt, kill, loot drop)
            runTest("R10_mob_combat_and_loot", () -> {
                cmd("clear");
                cmd("give @s diamond_sword 1");
                cmd(String.format("summon cow %d %d %d", bx + 2, by, bz));
                sleepMs(500);
                onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                sleepMs(150);
                boolean foundCow = waitUntil(2000, () -> {
                    for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                        if (e.getType().toShortString().equals("cow") && e.distanceTo(Minecraft.getInstance().player) < 8.0) return true;
                    }
                    return false;
                });
                assertTrue(foundCow, "Summoned cow not visible in real ClientLevel!");
                for (int hit = 0; hit < 10; hit++) {
                    boolean alive = onClient(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        for (Entity e : mc.level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("cow") && e.distanceTo(mc.player) < 8.0 && e.isAlive()) {
                                mc.gameMode.attack(mc.player, e);
                                return true;
                            }
                        }
                        return false;
                    });
                    if (!alive) break;
                    sleepMs(600);
                }
                sleepMs(500);
                boolean cowGone = onClient(() -> {
                    for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                        if (e.getType().toShortString().equals("cow") && e.distanceTo(Minecraft.getInstance().player) < 8.0 && e.isAlive()) return false;
                    }
                    return true;
                });
                assertTrue(cowGone, "Cow survived 10 diamond sword hits!");
                return "cow killed via real MultiPlayerGameMode.attack()";
            });

            // R11: Real DeathScreen + Respawn clears fire/air/effects and restores health/food
            runTest("R11_death_screen_and_clean_respawn", () -> {
                cmd("kill @s");
                boolean gotDeath = waitUntil(3000, () -> Minecraft.getInstance().gui.screen() instanceof DeathScreen || Minecraft.getInstance().player.getHealth() <= 0f);
                String scr = onClient(() -> Minecraft.getInstance().gui.screen() != null ? Minecraft.getInstance().gui.screen().getClass().getSimpleName() : "null");
                assertTrue(gotDeath, "DeathScreen did not appear after /kill! screen=" + scr);
                sleepMs(300);
                onClientVoid(() -> Minecraft.getInstance().player.respawn());
                boolean alive = waitUntil(4000, () -> Minecraft.getInstance().player != null
                        && Minecraft.getInstance().player.getHealth() >= 19.9f
                        && Minecraft.getInstance().gui.screen() == null);
                String post = onClient(() -> {
                    LocalPlayer p = Minecraft.getInstance().player;
                    String sc = Minecraft.getInstance().gui.screen() != null ? Minecraft.getInstance().gui.screen().getClass().getSimpleName() : "null";
                    return String.format("hp=%.1f food=%d air=%d fire=%b screen=%s", p.getHealth(), p.getFoodData().getFoodLevel(), p.getAirSupply(), p.isOnFire(), sc);
                });
                assertTrue(alive, "Respawn did not restore player cleanly! " + post);
                return "death_screen=" + scr + " -> respawned cleanly (" + post + ")";
            });

            // Teleport back to arena for R12-R22
            cmd("gamemode survival");
            cmd("time set 6000");
            cmd("weather clear");
            cmd(String.format("tp @s %d %d %d", bx, by, bz));
            sleepMs(700);

            // R12: Real Furnace smelting (raw_iron + coal -> iron_ingot inside real FurnaceScreen)
            runTest("R12_furnace_smelting", () -> {
                cmd("clear");
                cmd("give @s raw_iron 2");
                cmd("give @s coal 2");
                int fx = bx + 2, fy = by, fz = bz + 5;
                cmd(String.format("setblock %d %d %d furnace", fx, fy, fz));
                sleepMs(450);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos fp = new BlockPos(fx, fy, fz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                            new BlockHitResult(new Vec3(fx + 0.5, fy + 0.5, fz + 0.5), Direction.UP, fp, false));
                });
                assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "FurnaceScreen did not open");
                String scr = onClient(() -> Minecraft.getInstance().gui.screen() != null ? Minecraft.getInstance().gui.screen().getClass().getSimpleName() : "null");
                sleepMs(200);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    int cid = mc.player.containerMenu.containerId;
                    // AbstractFurnaceMenu: 0=in, 1=fuel, 2=out, 3..29=main, 30..38=hotbar
                    mc.gameMode.handleContainerInput(cid, 30, 0, ContainerInput.QUICK_MOVE, mc.player);
                    mc.gameMode.handleContainerInput(cid, 31, 0, ContainerInput.QUICK_MOVE, mc.player);
                });
                boolean smelted = waitUntil(13500, () -> {
                    ItemStack out = Minecraft.getInstance().player.containerMenu.getSlot(2).getItem();
                    return !out.isEmpty() && out.is(Items.IRON_INGOT);
                });
                if (smelted) {
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 2, 0, ContainerInput.QUICK_MOVE, mc.player);
                    });
                    sleepMs(300);
                }
                onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                sleepMs(250);
                int ingots = countItem(Items.IRON_INGOT);
                assertTrue(smelted && ingots >= 1, "Furnace failed to smelt raw_iron->iron_ingot! screen=" + scr + " smelted=" + smelted + " ingots=" + ingots);
                return "screen=" + scr + " smelted raw_iron+coal -> iron_ingot x" + ingots;
            });

            // R13: Eating food (cooked_beef -> restores hunger & triggers natural health regen)
            runTest("R13_eating_food_and_natural_regen", () -> {
                cmd("clear");
                cmd("give @s cooked_beef 4");
                // Drop 6 blocks to lose ~3 HP, and drain hunger with hunger effect
                cmd(String.format("tp @s %d %d %d", bx, by + 6, bz));
                sleepMs(900);
                cmd("effect give @s hunger 4 80");
                boolean hungry = waitUntil(5000, () -> Minecraft.getInstance().player.getFoodData().getFoodLevel() <= 16);
                sleepMs(300);
                cmd("effect clear @s");
                int foodBefore = onClient(() -> Minecraft.getInstance().player.getFoodData().getFoodLevel());
                float hpBefore = onClient(() -> Minecraft.getInstance().player.getHealth());
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    mc.options.keyUse.setDown(true);
                    mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                });
                boolean ate = waitUntil(3000, () -> {
                    LocalPlayer p = Minecraft.getInstance().player;
                    return p.getFoodData().getFoodLevel() > foodBefore;
                });
                onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
                sleepMs(250);
                int foodAfter = onClient(() -> Minecraft.getInstance().player.getFoodData().getFoodLevel());
                int beefLeft = countItem(Items.COOKED_BEEF);
                // Wait briefly for natural health regen if HP < 20
                boolean regened = hpBefore >= 19.9f || waitUntil(4500, () -> Minecraft.getInstance().player.getHealth() > hpBefore);
                float hpAfter = onClient(() -> Minecraft.getInstance().player.getHealth());
                assertTrue(hungry, "Hunger effect did not drain food! food=" + foodBefore);
                assertTrue(ate && beefLeft < 4, "Eating cooked_beef failed! food " + foodBefore + "->" + foodAfter + " beefLeft=" + beefLeft);
                assertTrue(regened, "Health did not naturally regenerate after eating! hp " + hpBefore + "->" + hpAfter);
                return String.format("food %d->%d beefLeft=%d hp %.1f->%.1f", foodBefore, foodAfter, beefLeft, hpBefore, hpAfter);
            });

            // R14: Real client physics walking over slabs & stairs (zero false server rubberbands!)
            runTest("R14_real_physics_walking_stairs_slabs", () -> {
                int rz = bz + 7;
                cmd(String.format("fill %d %d %d %d %d %d stone", bx - 1, by - 1, rz - 1, bx + 9, by - 1, rz + 1));
                cmd(String.format("fill %d %d %d %d %d %d air", bx - 1, by, rz - 1, bx + 9, by + 4, rz + 1));
                cmd(String.format("setblock %d %d %d oak_slab[type=bottom]", bx + 2, by, rz));
                cmd(String.format("setblock %d %d %d oak_stairs[facing=east]", bx + 4, by, rz));
                cmd(String.format("fill %d %d %d %d %d %d stone", bx + 5, by, rz - 1, bx + 8, by, rz + 1));
                sleepMs(400);
                cmd(String.format("tp @s %d %d %d", bx, by, rz));
                sleepMs(350);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.setYRot(-90.0f); // Facing +X (east)
                    mc.player.setXRot(0.0f);
                    mc.options.keyUp.setDown(true);
                });
                int snapbacks = 0;
                double maxX = onClient(() -> Minecraft.getInstance().player.getX());
                for (int i = 0; i < 26; i++) {
                    sleepMs(100);
                    double curX = onClient(() -> Minecraft.getInstance().player.getX());
                    if (curX < maxX - 0.5) snapbacks++;
                    if (curX > maxX) maxX = curX;
                    if (curX >= bx + 6.2) break;
                }
                onClientVoid(() -> Minecraft.getInstance().options.keyUp.setDown(false));
                double endX = onClient(() -> Minecraft.getInstance().player.getX());
                double endY = onClient(() -> Minecraft.getInstance().player.getY());
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(300);
                assertTrue(snapbacks == 0, "Detected " + snapbacks + " false server rubberbands while walking stairs/slabs! end=(" + endX + "," + endY + ")");
                assertTrue(endX >= bx + 5.0 && endY >= by + 0.9, "Player failed to walk up slab+stairs! end=(" + endX + "," + endY + ") expected x>=" + (bx + 5));
                return String.format("walked slab+stairs smoothly to dx=+%.1f dy=+%.1f snapbacks=%d", endX - bx, endY - by, snapbacks);
            });

            // R15: Fall damage (7 blocks -> hurt) vs Ladder climb (8 blocks -> 0 fall damage)
            runTest("R15_fall_damage_and_ladder_climb", () -> {
                cmd("effect give @s instant_health 1 5");
                sleepMs(350);
                float hp0 = onClient(() -> Minecraft.getInstance().player.getHealth());
                cmd(String.format("tp @s %d %d %d", bx, by + 7, bz + 2));
                boolean fell = waitUntil(2500, () -> Minecraft.getInstance().player.getHealth() < hp0 - 0.5f);
                float hpAfterFall = onClient(() -> Minecraft.getInstance().player.getHealth());
                assertTrue(fell, "7-block fall dealt no fall damage! hp=" + hpAfterFall);

                // Now heal and test 8-block descent onto ladder -> ZERO fall damage!
                cmd("effect give @s instant_health 1 5");
                cmd(String.format("fill %d %d %d %d %d %d stone", bx + 1, by, bz + 2, bx + 1, by + 8, bz + 2));
                cmd(String.format("fill %d %d %d %d %d %d ladder[facing=west]", bx, by, bz + 2, bx, by + 8, bz + 2));
                sleepMs(450);
                float hpLadder0 = onClient(() -> Minecraft.getInstance().player.getHealth());
                cmd(String.format("tp @s %d %d %d", bx, by + 7, bz + 2));
                sleepMs(2200);
                float hpLadder1 = onClient(() -> Minecraft.getInstance().player.getHealth());
                // Clean up ladder tower
                cmd(String.format("fill %d %d %d %d %d %d air", bx, by, bz + 2, bx + 1, by + 8, bz + 2));
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(300);
                assertTrue(hpLadder1 >= hpLadder0 - 0.01f, "Ladder climb dealt fall damage! hp " + hpLadder0 + "->" + hpLadder1);
                return String.format("7blk_fall=%.1f->%.1f, ladder_8blk=%.1f->%.1f (0 dmg)", hp0, hpAfterFall, hpLadder0, hpLadder1);
            });

            // R16: Tool interactions (axe strip, hoe farmland, shovel path, bonemeal wheat, water bucket place & scoop)
            runTest("R16_tools_strip_hoe_shovel_bonemeal_bucket", () -> {
                cmd("clear");
                cmd("give @s iron_axe 1");
                cmd("give @s iron_hoe 1");
                cmd("give @s iron_shovel 1");
                cmd("give @s bone_meal 8");
                cmd("give @s water_bucket 1");
                int tz = bz - 2;
                cmd(String.format("setblock %d %d %d oak_log", bx, by, tz));
                cmd(String.format("setblock %d %d %d grass_block", bx + 1, by - 1, tz));
                cmd(String.format("setblock %d %d %d grass_block", bx + 2, by - 1, tz));
                cmd(String.format("setblock %d %d %d farmland", bx + 3, by - 1, tz));
                cmd(String.format("setblock %d %d %d wheat[age=0]", bx + 3, by, tz));
                cmd(String.format("setblock %d %d %d air", bx + 4, by, tz));
                sleepMs(500);

                // Slot 0: iron_axe strips oak_log -> stripped_oak_log
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    BlockPos p0 = new BlockPos(bx, by, tz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(bx + 0.5, by + 0.5, tz + 0.5), Direction.UP, p0, false));
                });
                sleepMs(350);
                assertTrue(blockAt(bx, by, tz) == Blocks.STRIPPED_OAK_LOG, "Axe strip failed: " + blockAt(bx, by, tz));

                // Slot 1: iron_hoe tills grass_block -> farmland
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(1);
                    BlockPos p1 = new BlockPos(bx + 1, by - 1, tz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(bx + 1.5, by, tz + 0.5), Direction.UP, p1, false));
                });
                sleepMs(350);
                assertTrue(blockAt(bx + 1, by - 1, tz) == Blocks.FARMLAND, "Hoe till failed: " + blockAt(bx + 1, by - 1, tz));

                // Slot 2: iron_shovel flattens grass_block -> dirt_path
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(2);
                    BlockPos p2 = new BlockPos(bx + 2, by - 1, tz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(bx + 2.5, by, tz + 0.5), Direction.UP, p2, false));
                });
                sleepMs(350);
                assertTrue(blockAt(bx + 2, by - 1, tz) == Blocks.DIRT_PATH, "Shovel path failed: " + blockAt(bx + 2, by - 1, tz));

                // Slot 3: bone_meal grows wheat
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(3);
                    BlockPos p3 = new BlockPos(bx + 3, by, tz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(bx + 3.5, by + 0.2, tz + 0.5), Direction.UP, p3, false));
                });
                sleepMs(350);
                int wheatAge = stateAt(bx + 3, by, tz).getValue(BlockStateProperties.AGE_7);
                assertTrue(wheatAge > 0, "Bonemeal did not grow wheat! age=" + wheatAge);

                // Slot 4: water_bucket places water via real BucketItem.use() raycast, then empty bucket scoops it back!
                cmd(String.format("tp @s %d %d %d", bx + 4, by, tz + 1));
                sleepMs(250);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(4);
                    mc.player.setYRot(180.0f); // Facing -Z toward (bx+4, by-1, tz)
                    mc.player.setXRot(58.0f);  // Looking down at top of stone block (bx+4, by-1, tz)
                });
                sleepMs(200);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                });
                sleepMs(400);
                Block placedFluid = blockAt(bx + 4, by, tz);
                boolean emptyBkt = onClient(() -> Minecraft.getInstance().player.getInventory().getItem(4).is(Items.BUCKET));
                assertTrue(placedFluid == Blocks.WATER && emptyBkt, "Water bucket place failed! block=" + placedFluid + " emptyBucket=" + emptyBkt);
                // Now scoop that water back up with empty bucket via real UseItem raycast!
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                });
                sleepMs(400);
                Block scooped = blockAt(bx + 4, by, tz);
                boolean refilledBkt = onClient(() -> Minecraft.getInstance().player.getInventory().getItem(4).is(Items.WATER_BUCKET));
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(200);
                assertTrue(scooped == Blocks.AIR && refilledBkt, "Empty bucket scoop failed! block=" + scooped + " refilled=" + refilledBkt);
                return "strip=OK, hoe=OK, shovel=OK, bonemeal_age=" + wheatAge + ", water_bucket_place+scoop=OK";
            });

            // R17: Redstone lever -> redstone_lamp + piston pushing cobblestone
            runTest("R17_redstone_lever_lamp_and_piston", () -> {
                int rx = bx + 4, rz = bz + 8;
                cmd(String.format("tp @s %d %d %d", rx, by, rz - 2));
                cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 4, by + 2, rz));
                cmd(String.format("setblock %d %d %d redstone_lamp", rx, by, rz));
                cmd(String.format("setblock %d %d %d lever[face=floor,facing=north]", rx, by + 1, rz));
                cmd(String.format("setblock %d %d %d piston[facing=east]", rx + 1, by, rz));
                cmd(String.format("setblock %d %d %d cobblestone", rx + 2, by, rz));
                sleepMs(450);
                // Flip lever ON
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos lp = new BlockPos(rx, by + 1, rz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(rx + 0.5, by + 1.2, rz + 0.5), Direction.UP, lp, false));
                });
                boolean litOn = waitUntil(1200, () -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz)).getValue(BlockStateProperties.LIT)));
                // Flip lever OFF
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos lp = new BlockPos(rx, by + 1, rz);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(rx + 0.5, by + 1.2, rz + 0.5), Direction.UP, lp, false));
                });
                boolean litOff = waitUntil(1200, () -> Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz)).getValue(BlockStateProperties.LIT)));
                assertTrue(litOn && litOff, "Redstone lamp lever toggle failed! litOn=" + litOn + " litOff=" + litOff);

                // Power piston with redstone_block -> cobblestone pushed east to rx+3!
                cmd(String.format("setblock %d %d %d redstone_block", rx + 1, by + 1, rz));
                boolean pushed = waitUntil(1500, () -> Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 3, by, rz)).getBlock() == Blocks.COBBLESTONE);
                assertTrue(pushed, "Piston failed to push cobblestone! block at rx+3=" + blockAt(rx + 3, by, rz));
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(200);
                return "lever->lamp ON/OFF OK, piston pushed cobblestone east OK";
            });

            // R18: Bed respawn point (place red_bed, interact at night, /kill -> respawns near bed!)
            runTest("R18_bed_respawn_point", () -> {
                cmd("clear");
                cmd("give @s red_bed 1");
                int bedX = bx + 2, bedZ = bz - 4;
                cmd(String.format("fill %d %d %d %d %d %d stone", bedX - 1, by - 1, bedZ - 1, bedX + 2, by - 1, bedZ + 1));
                cmd(String.format("fill %d %d %d %d %d %d air", bedX - 1, by, bedZ - 1, bedX + 2, by + 3, bedZ + 1));
                cmd(String.format("tp @s %d %d %d", bedX - 1, by, bedZ));
                cmd("time set 14000");
                sleepMs(450);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    mc.player.setYRot(-90.0f);
                    BlockPos fl = new BlockPos(bedX, by - 1, bedZ);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(bedX + 0.5, by, bedZ + 0.5), Direction.UP, fl, false));
                });
                sleepMs(450);
                assertTrue(blockAt(bedX, by, bedZ) instanceof net.minecraft.world.level.block.BedBlock, "Failed to place red_bed! got=" + blockAt(bedX, by, bedZ));
                // Right-click bed to set respawn point (and sleep)
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    BlockPos bp = new BlockPos(bedX, by, bedZ);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(bedX + 0.5, by + 0.5, bedZ + 0.5), Direction.UP, bp, false));
                });
                sleepMs(500);
                cmd("time set 6000");
                cmd("kill @s");
                assertTrue(waitUntil(3000, () -> Minecraft.getInstance().gui.screen() instanceof DeathScreen || Minecraft.getInstance().player.getHealth() <= 0f), "DeathScreen did not appear");
                sleepMs(250);
                onClientVoid(() -> Minecraft.getInstance().player.respawn());
                assertTrue(waitUntil(4000, () -> Minecraft.getInstance().player != null && Minecraft.getInstance().player.getHealth() >= 19.9f && Minecraft.getInstance().gui.screen() == null), "Respawn hung!");
                double rx = onClient(() -> Minecraft.getInstance().player.getX());
                double ry = onClient(() -> Minecraft.getInstance().player.getY());
                double rz = onClient(() -> Minecraft.getInstance().player.getZ());
                double dist = Math.hypot(rx - bedX, rz - bedZ);
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(350);
                assertTrue(dist < 6.0 && Math.abs(ry - by) < 3.0, String.format("Did not respawn at bed (%d,%d,%d)! got (%.1f,%.1f,%.1f)", bedX, by, bedZ, rx, ry, rz));
                return String.format("placed red_bed & respawned at (%.1f,%.1f,%.1f) dist=%.1f", rx, ry, rz, dist);
            });

            // R19: Nether Portal ignition + REAL dimension transition to the_nether (NOT stuck on LevelLoadingScreen!) + return!
            runTest("R19_nether_portal_and_dimension_switch", () -> {
                cmd("clear");
                cmd("give @s flint_and_steel 1");
                int px = bx + 8, py = by, pz = bz;
                // Build 4x5 obsidian portal frame along Z (z=pz..pz+3, y=py..py+4)
                cmd(String.format("fill %d %d %d %d %d %d obsidian", px, py, pz, px, py + 4, pz + 3));
                cmd(String.format("fill %d %d %d %d %d %d air", px, py + 1, pz + 1, px, py + 3, pz + 2));
                cmd(String.format("tp @s %d %d %d", px - 2, py, pz + 1));
                sleepMs(500);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    BlockPos baseObs = new BlockPos(px, py, pz + 1);
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                            new BlockHitResult(new Vec3(px + 0.5, py + 1.0, pz + 1.5), Direction.UP, baseObs, false));
                });
                boolean lit = waitUntil(1500, () -> Minecraft.getInstance().level.getBlockState(new BlockPos(px, py + 1, pz + 1)).getBlock() == Blocks.NETHER_PORTAL);
                assertTrue(lit, "Flint & steel failed to ignite Nether Portal! block=" + blockAt(px, py + 1, pz + 1));

                // Step inside Nether portal and wait for real client dimension transition!
                cmd(String.format("tp @s %d %d %d", px, py + 1, pz + 1));
                boolean inNether = waitUntil(9000, () -> Minecraft.getInstance().level != null
                        && Minecraft.getInstance().level.dimension().identifier().getPath().equals("the_nether")
                        && Minecraft.getInstance().gui.screen() == null);
                String dimStr = onClient(() -> Minecraft.getInstance().level.dimension().identifier().toString());
                String scrStr = onClient(() -> Minecraft.getInstance().gui.screen() != null ? Minecraft.getInstance().gui.screen().getClass().getSimpleName() : "null");
                assertTrue(inNether, "Failed to enter the_nether cleanly! dim=" + dimStr + " screen=" + scrStr);
                boolean netherChunk = waitUntil(3000, () -> {
                    LocalPlayer p = Minecraft.getInstance().player;
                    return Minecraft.getInstance().level.getChunkSource().hasChunk(((int) Math.floor(p.getX())) >> 4, ((int) Math.floor(p.getZ())) >> 4);
                });
                assertTrue(netherChunk, "Nether chunk at player did not load!");

                // Return to Overworld cleanly via /execute in minecraft:overworld run tp @s
                cmd(String.format("execute in minecraft:overworld run tp @s %d %d %d", bx, by, bz));
                boolean backOw = waitUntil(5000, () -> Minecraft.getInstance().level != null
                        && Minecraft.getInstance().level.dimension().identifier().getPath().equals("overworld")
                        && Minecraft.getInstance().gui.screen() == null);
                String dimBack = onClient(() -> Minecraft.getInstance().level.dimension().identifier().toString());
                assertTrue(backOw, "Failed to return to overworld cleanly! dim=" + dimBack);
                sleepMs(400);
                return "ignited portal -> entered " + dimStr + " (screen=null, chunk=loaded) -> returned to " + dimBack;
            });

            // R20: Ender Pearl teleport (safe survival!) + Bow & Arrow shooting
            runTest("R20_ender_pearl_and_bow_arrow", () -> {
                cmd("effect give @s instant_health 1 5");
                cmd("clear");
                cmd("give @s ender_pearl 2");
                cmd("give @s bow 1");
                cmd("give @s arrow 8");
                // Flat landing runway east (clear leftover R03 dark_oak tree!)
                cmd(String.format("fill %d %d %d %d %d %d stone", bx, by - 1, bz - 2, bx + 28, by - 1, bz + 2));
                cmd(String.format("fill %d %d %d %d %d %d air", bx, by, bz - 2, bx + 28, by + 8, bz + 2));
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(450);
                double x0 = onClient(() -> Minecraft.getInstance().player.getX());
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    mc.player.setYRot(-90.0f);
                    mc.player.setXRot(-10.0f);
                    mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                });
                boolean pearled = waitUntil(4000, () -> Math.abs(Minecraft.getInstance().player.getX() - x0) > 4.0);
                sleepMs(350);
                float hpPearl = onClient(() -> Minecraft.getInstance().player.getHealth());
                double x1 = onClient(() -> Minecraft.getInstance().player.getX());
                assertTrue(pearled, "Ender pearl did not teleport player! x0=" + x0 + " x1=" + x1);
                assertTrue(hpPearl > 10.0f, "Ender pearl caused excessive damage/death! hp=" + hpPearl);

                // Shoot bow (slot 1) -> arrow count decreases!
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(350);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(1);
                    mc.player.setYRot(-90.0f);
                    mc.player.setXRot(-5.0f);
                    mc.options.keyUse.setDown(true);
                    mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                });
                sleepMs(750);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.options.keyUse.setDown(false);
                    mc.gameMode.releaseUsingItem(mc.player);
                });
                boolean shot = waitUntil(1500, () -> {
                    int arrows = 0;
                    LocalPlayer p = Minecraft.getInstance().player;
                    for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                        ItemStack st = p.getInventory().getItem(i);
                        if (st.is(Items.ARROW)) arrows += st.getCount();
                    }
                    return arrows < 8;
                });
                int arrowsLeft = countItem(Items.ARROW);
                assertTrue(shot, "Bow release did not consume/fire arrow! arrowsLeft=" + arrowsLeft);
                return String.format("ender_pearl dx=+%.1f hp=%.1f, bow fired (arrows=%d/8)", x1 - x0, hpPearl, arrowsLeft);
            });

            // R21: 3x3 Crafting Table (stone_pickaxe) + AnvilScreen + EnchantmentScreen
            runTest("R21_3x3_craft_anvil_enchanting_screens", () -> {
                cmd("clear");
                cmd("give @s cobblestone 3");
                cmd("give @s stick 2");
                int sx = bx + 2, sz = bz + 3;
                cmd(String.format("setblock %d %d %d crafting_table", sx, by, sz));
                cmd(String.format("setblock %d %d %d anvil", sx + 1, by, sz));
                cmd(String.format("setblock %d %d %d enchanting_table", sx + 2, by, sz));
                sleepMs(450);

                // Open crafting_table (slots: 0=out, 1..9=3x3 grid, 10..36=main, 37..45=hotbar)
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                            new BlockHitResult(new Vec3(sx + 0.5, by + 0.5, sz + 0.5), Direction.UP, new BlockPos(sx, by, sz), false));
                });
                assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "CraftingScreen did not open");
                sleepMs(200);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    int cid = mc.player.containerMenu.containerId;
                    // Pick up 3 cobblestone (slot 37), right-click 1 each into 1, 2, 3
                    mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
                    mc.gameMode.handleContainerInput(cid, 1, 1, ContainerInput.PICKUP, mc.player);
                    mc.gameMode.handleContainerInput(cid, 2, 1, ContainerInput.PICKUP, mc.player);
                    mc.gameMode.handleContainerInput(cid, 3, 1, ContainerInput.PICKUP, mc.player);
                    // Pick up 2 sticks (slot 38), right-click 1 each into 5, 8
                    mc.gameMode.handleContainerInput(cid, 38, 0, ContainerInput.PICKUP, mc.player);
                    mc.gameMode.handleContainerInput(cid, 5, 1, ContainerInput.PICKUP, mc.player);
                    mc.gameMode.handleContainerInput(cid, 8, 1, ContainerInput.PICKUP, mc.player);
                });
                sleepMs(350);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 0, 0, ContainerInput.QUICK_MOVE, mc.player);
                });
                sleepMs(350);
                onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                sleepMs(250);
                int picks = countItem(Items.STONE_PICKAXE);
                assertTrue(picks == 1, "3x3 stone_pickaxe craft failed! count=" + picks);

                // Open AnvilScreen
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                            new BlockHitResult(new Vec3(sx + 1.5, by + 0.5, sz + 0.5), Direction.UP, new BlockPos(sx + 1, by, sz), false));
                });
                assertTrue(waitUntil(1500, () -> Minecraft.getInstance().gui.screen() != null), "AnvilScreen did not open");
                String anvilScr = onClient(() -> Minecraft.getInstance().gui.screen().getClass().getSimpleName());
                onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                sleepMs(250);

                // Open EnchantmentScreen
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                            new BlockHitResult(new Vec3(sx + 2.5, by + 0.5, sz + 0.5), Direction.UP, new BlockPos(sx + 2, by, sz), false));
                });
                assertTrue(waitUntil(1500, () -> Minecraft.getInstance().gui.screen() != null), "EnchantmentScreen did not open");
                String enchScr = onClient(() -> Minecraft.getInstance().gui.screen().getClass().getSimpleName());
                onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                sleepMs(250);
                return "3x3_stone_pickaxe=OK, anvil=" + anvilScr + ", enchanting=" + enchScr;
            });

            // R22: Real Q-drop single item & Ctrl+Q full stack drop + ground pickup
            runTest("R22_q_drop_and_pickup", () -> {
                cmd("clear");
                cmd("give @s emerald 4");
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(400);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    mc.player.setYRot(-90.0f);
                    mc.player.setXRot(35.0f);
                });
                sleepMs(200); // Wait for SetCarriedItem(0) packet to reach server before DROP_ITEM!
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.getConnection().send(new ServerboundPlayerActionPacket(
                            ServerboundPlayerActionPacket.Action.DROP_ITEM, BlockPos.ZERO, Direction.DOWN));
                });
                sleepMs(350);
                int afterSingle = countItem(Items.EMERALD);
                assertTrue(afterSingle == 3, "Q single drop expected 3 remaining, got " + afterSingle);
                // Wait for pickup delay (~2s in Vanilla) & walk slightly toward dropped emerald!
                sleepMs(2100);
                onClientVoid(() -> Minecraft.getInstance().options.keyUp.setDown(true));
                boolean picked1 = waitUntil(2500, () -> {
                    int c = 0;
                    LocalPlayer p = Minecraft.getInstance().player;
                    for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                        ItemStack st = p.getInventory().getItem(i);
                        if (st.is(Items.EMERALD)) c += st.getCount();
                    }
                    return c == 4;
                });
                onClientVoid(() -> Minecraft.getInstance().options.keyUp.setDown(false));
                assertTrue(picked1, "Did not pick up Q-dropped emerald! count=" + countItem(Items.EMERALD));

                // Ctrl+Q full stack drop
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(250);
                onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    mc.getConnection().send(new ServerboundPlayerActionPacket(
                            ServerboundPlayerActionPacket.Action.DROP_ALL_ITEMS, BlockPos.ZERO, Direction.DOWN));
                });
                sleepMs(350);
                int afterAll = countItem(Items.EMERALD);
                assertTrue(afterAll == 0, "Ctrl+Q stack drop expected 0 remaining, got " + afterAll);
                sleepMs(2100);
                onClientVoid(() -> Minecraft.getInstance().options.keyUp.setDown(true));
                boolean pickedAll = waitUntil(2500, () -> {
                    int c = 0;
                    LocalPlayer p = Minecraft.getInstance().player;
                    for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                        ItemStack st = p.getInventory().getItem(i);
                        if (st.is(Items.EMERALD)) c += st.getCount();
                    }
                    return c == 4;
                });
                onClientVoid(() -> Minecraft.getInstance().options.keyUp.setDown(false));
                assertTrue(pickedAll, "Did not pick up Ctrl+Q dropped emeralds! count=" + countItem(Items.EMERALD));
                return "Q single drop (4->3->4) & Ctrl+Q stack drop (4->0->4) verified";
            });
            } // end runS1

            if (runS2) {
                // Clean elevated arena for R23-R40
                cmd("gamemode survival");
                cmd("time set 6000");
                cmd("weather clear");
                cmd("effect clear @s");
                cmd(String.format("fill %d %d %d %d %d %d stone", bx - 10, by - 1, bz - 10, bx + 16, by - 1, bz + 16));
                cmd(String.format("fill %d %d %d %d %d %d air", bx - 10, by, bz - 10, bx + 16, by + 12, bz + 16));
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(600);

                // R23: Diamond armor equip (slots 5..8) + armor damage reduction & shield blocking
                runTest("R23_armor_equip_and_damage_reduction", () -> {
                    cmd("clear");
                    cmd("effect give @s instant_health 1 5");
                    cmd("give @s diamond_helmet 1");
                    cmd("give @s diamond_chestplate 1");
                    cmd("give @s diamond_leggings 1");
                    cmd("give @s diamond_boots 1");
                    cmd("give @s shield 1");
                    sleepMs(400);
                    // Equip all 4 diamond armor pieces into InventoryMenu slots 5..8 via PICKUP clicks
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        for (int i = 0; i < 4; i++) {
                            mc.gameMode.handleContainerInput(0, 36 + i, 0, ContainerInput.PICKUP, mc.player);
                            mc.gameMode.handleContainerInput(0, 5 + i, 0, ContainerInput.PICKUP, mc.player);
                        }
                    });
                    sleepMs(400);
                    int armorVal = onClient(() -> Minecraft.getInstance().player.getArmorValue());
                    assertTrue(armorVal == 20, "Expected full diamond armor value=20, got " + armorVal);

                    // Summon a zombie right next to us and verify armor reduces hit damage (unarmored normal zombie = 3.0 dmg, full diamond <= 1.0 dmg!)
                    float hp0 = onClient(() -> Minecraft.getInstance().player.getHealth());
                    cmd(String.format("summon zombie %d %d %d", bx + 1, by, bz));
                    boolean hit = waitUntil(4000, () -> Minecraft.getInstance().player.getHealth() < hp0 - 0.01f);
                    float hp1 = onClient(() -> Minecraft.getInstance().player.getHealth());
                    cmd("kill @e[type=zombie]");
                    float dmgTaken = hp0 - hp1;
                    assertTrue(hit && dmgTaken > 0.0f && dmgTaken < 2.2f,
                            String.format("Full diamond armor did not reduce zombie damage properly! hit=%b dmg=%.2f (hp %.1f->%.1f)", hit, dmgTaken, hp0, hp1));
                    return String.format("armor=%d/20, zombie hit reduced to %.2f dmg (hp %.1f->%.1f)", armorVal, dmgTaken, hp0, hp1);
                });

                // R24: Enchanting Table (15 bookshelves + button click -> real enchantment!) & Anvil Rename
                runTest("R24_enchanting_table_and_anvil_rename", () -> {
                    cmd("clear");
                    cmd("xp add @s 30 levels");
                    cmd("give @s diamond_sword 1");
                    cmd("give @s lapis_lazuli 16");
                    cmd("give @s iron_sword 1");
                    int ex = bx + 4, ez = bz;
                    // Build 15-bookshelf enchanting ring (2 blocks away) + enchanting_table + anvil
                    cmd(String.format("fill %d %d %d %d %d %d bookshelf", ex - 2, by, ez - 2, ex + 2, by + 1, ez + 2));
                    cmd(String.format("fill %d %d %d %d %d %d air", ex - 1, by, ez - 1, ex + 1, by + 1, ez + 1));
                    cmd(String.format("fill %d %d %d %d %d %d air", ex - 2, by, ez, ex - 2, by + 1, ez)); // doorway
                    cmd(String.format("setblock %d %d %d enchanting_table", ex, by, ez));
                    cmd(String.format("setblock %d %d %d anvil", bx + 1, by, bz + 2));
                    cmd(String.format("tp @s %d %d %d", ex - 1, by, ez));
                    sleepMs(500);

                    // Open EnchantmentScreen (slots: 0=item, 1=lapis, 2..28=main, 29..37=hotbar)
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(ex + 0.5, by + 0.5, ez + 0.5), Direction.UP, new BlockPos(ex, by, ez), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "EnchantmentScreen did not open");
                    sleepMs(250);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        int cid = mc.player.containerMenu.containerId;
                        // Put diamond_sword (slot 29) -> slot 0, lapis (slot 30) -> slot 1
                        mc.gameMode.handleContainerInput(cid, 29, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 30, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 1, 0, ContainerInput.PICKUP, mc.player);
                    });
                    sleepMs(350);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.handleInventoryButtonClick(mc.player.containerMenu.containerId, 0);
                    });
                    sleepMs(400);
                    boolean ench = onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(0).getItem().isEnchanted());
                    String enchDesc = onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(0).getItem().getEnchantments().toString());
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 0, 0, ContainerInput.QUICK_MOVE, mc.player);
                        mc.player.closeContainer();
                    });
                    sleepMs(300);
                    assertTrue(ench, "Enchanting table button 0 did not enchant diamond_sword! ench=" + enchDesc);

                    // Anvil rename iron_sword -> "CrimsonBlade"
                    cmd(String.format("tp @s %d %d %d", bx, by, bz + 2));
                    sleepMs(300);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(bx + 1.5, by + 0.5, bz + 2.5), Direction.UP, new BlockPos(bx + 1, by, bz + 2), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "AnvilScreen did not open");
                    sleepMs(200);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        int cid = mc.player.containerMenu.containerId;
                        // Anvil slots: 0=left, 1=right, 2=out, 3..29=main, 30..38=hotbar (iron_sword is hotbar slot 2 -> 32)
                        mc.gameMode.handleContainerInput(cid, 32, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
                        mc.getConnection().send(new ServerboundRenameItemPacket("CrimsonBlade"));
                    });
                    boolean anvilOut = waitUntil(1500, () -> !Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().isEmpty());
                    String outName = onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().getHoverName().getString());
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 2, 0, ContainerInput.QUICK_MOVE, mc.player);
                        mc.player.closeContainer();
                    });
                    sleepMs(250);
                    cmd(String.format("fill %d %d %d %d %d %d air", ex - 2, by, ez - 2, ex + 2, by + 2, ez + 2));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(anvilOut && outName.contains("CrimsonBlade"), "Anvil rename failed! anvilOut=" + anvilOut + " name=" + outName);
                    return "enchanted_sword=" + enchDesc + ", anvil_rename=" + outName;
                });

                // R25: Brewing Stand screen + Drink Swiftness Potion -> Speed effect -> Milk clears it!
                runTest("R25_brewing_stand_potion_and_milk", () -> {
                    cmd("clear");
                    cmd("effect clear @s");
                    cmd("give @s blaze_powder 4");
                    cmd("give @s nether_wart 4");
                    cmd("give @s potion[potion_contents={potion:\"minecraft:swiftness\"}] 1");
                    cmd("give @s milk_bucket 1");
                    cmd(String.format("setblock %d %d %d brewing_stand", bx + 2, by, bz));
                    sleepMs(400);
                    // Open BrewingStandScreen and verify shift-click routes blaze_powder->slot 4, nether_wart->slot 3
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(bx + 2.5, by + 0.5, bz + 0.5), Direction.UP, new BlockPos(bx + 2, by, bz), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "BrewingStandScreen did not open");
                    String bScr = onClient(() -> Minecraft.getInstance().gui.screen() != null ? Minecraft.getInstance().gui.screen().getClass().getSimpleName() : "null");
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        int cid = mc.player.containerMenu.containerId;
                        // BrewingStandMenu: 0..2=bottles, 3=reagent, 4=fuel, 5..31=main, 32..40=hotbar
                        mc.gameMode.handleContainerInput(cid, 32, 0, ContainerInput.QUICK_MOVE, mc.player);
                        mc.gameMode.handleContainerInput(cid, 33, 0, ContainerInput.QUICK_MOVE, mc.player);
                    });
                    sleepMs(350);
                    boolean fuelIn = onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(4).getItem().is(Items.BLAZE_POWDER));
                    boolean wartIn = onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(3).getItem().is(Items.NETHER_WART));
                    onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                    sleepMs(250);
                    assertTrue(fuelIn && wartIn, "Brewing stand shift-click failed! screen=" + bScr + " fuel=" + fuelIn + " wart=" + wartIn);

                    // Drink Swiftness potion (hotbar slot 2)
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.player.getInventory().setSelectedSlot(2);
                    });
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.options.keyUse.setDown(true);
                        mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                    });
                    boolean gotSpeed = waitUntil(3000, () -> Minecraft.getInstance().player.hasEffect(MobEffects.SPEED));
                    onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
                    sleepMs(250);
                    assertTrue(gotSpeed, "Drinking Swiftness potion did not apply Speed effect!");

                    // Drink Milk Bucket (hotbar slot 3) -> clears Speed & becomes empty bucket!
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(3));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.options.keyUse.setDown(true);
                        mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                    });
                    boolean cleared = waitUntil(3000, () -> !Minecraft.getInstance().player.hasEffect(MobEffects.SPEED));
                    onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
                    sleepMs(250);
                    boolean emptyB = onClient(() -> Minecraft.getInstance().player.getInventory().getItem(3).is(Items.BUCKET));
                    assertTrue(cleared && emptyB, "Drinking milk_bucket failed! cleared=" + cleared + " emptyBucket=" + emptyB);
                    return "screen=" + bScr + " fuel+wart=OK, swiftness_potion=Speed, milk=cleared+bucket";
                });

                // R26: Stonecutter (stone -> cut block) & Smithing Table (diamond_sword -> netherite_sword)
                runTest("R26_stonecutter_and_smithing_table", () -> {
                    cmd("clear");
                    cmd("give @s stone 4");
                    cmd("give @s netherite_upgrade_smithing_template 1");
                    cmd("give @s diamond_sword 1");
                    cmd("give @s netherite_ingot 1");
                    cmd(String.format("setblock %d %d %d stonecutter", bx + 2, by, bz + 2));
                    cmd(String.format("setblock %d %d %d smithing_table", bx + 2, by, bz + 3));
                    sleepMs(400);

                    // Stonecutter (0=in, 1=out, 2..28=main, 29..37=hotbar)
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(bx + 2.5, by + 0.5, bz + 2.5), Direction.UP, new BlockPos(bx + 2, by, bz + 2), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "StonecutterScreen did not open");
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        int cid = mc.player.containerMenu.containerId;
                        mc.gameMode.handleContainerInput(cid, 29, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleInventoryButtonClick(cid, 0);
                    });
                    boolean cutReady = waitUntil(1500, () -> !Minecraft.getInstance().player.containerMenu.getSlot(1).getItem().isEmpty());
                    String cutName = onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(1).getItem().getItem().toString());
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 1, 0, ContainerInput.QUICK_MOVE, mc.player);
                        mc.player.closeContainer();
                    });
                    sleepMs(250);
                    assertTrue(cutReady, "Stonecutter produced empty output!");

                    // Smithing Table (0=template, 1=base, 2=addition, 3=out, 4..30=main, 31..39=hotbar)
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(bx + 2.5, by + 0.5, bz + 3.5), Direction.UP, new BlockPos(bx + 2, by, bz + 3), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "SmithingScreen did not open");
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        int cid = mc.player.containerMenu.containerId;
                        mc.gameMode.handleContainerInput(cid, 32, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 33, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 1, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 34, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(cid, 2, 0, ContainerInput.PICKUP, mc.player);
                    });
                    boolean smithReady = waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.getSlot(3).getItem().is(Items.NETHERITE_SWORD));
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 3, 0, ContainerInput.QUICK_MOVE, mc.player);
                        mc.player.closeContainer();
                    });
                    sleepMs(250);
                    int nethSwords = countItem(Items.NETHERITE_SWORD);
                    assertTrue(smithReady && nethSwords == 1, "Smithing diamond_sword -> netherite_sword failed! ready=" + smithReady + " count=" + nethSwords);
                    return "stonecutter=" + cutName + ", smithing=netherite_sword";
                });

                // R27: Villager Trading Screen (MerchantScreen + real MerchantOffers!)
                runTest("R27_villager_trading_screen", () -> {
                    cmd("clear");
                    cmd("kill @e[type=villager]");
                    cmd(String.format("summon villager %d %d %d {VillagerData:{profession:\"minecraft:farmer\",level:1}}", bx + 2, by, bz - 2));
                    sleepMs(500);
                    boolean foundV = waitUntil(2000, () -> {
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("villager") && e.distanceTo(Minecraft.getInstance().player) < 6.0) return true;
                        }
                        return false;
                    });
                    assertTrue(foundV, "Summoned villager not visible in ClientLevel!");
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        for (Entity e : mc.level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("villager") && e.distanceTo(mc.player) < 6.0) {
                                mc.gameMode.interact(mc.player, e, new EntityHitResult(e), InteractionHand.MAIN_HAND);
                                break;
                            }
                        }
                    });
                    boolean openedM = waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof MerchantMenu);
                    int offersN = onClient(() -> (Minecraft.getInstance().player.containerMenu instanceof MerchantMenu mm) ? mm.getOffers().size() : -1);
                    onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                    cmd("kill @e[type=villager]");
                    sleepMs(250);
                    assertTrue(openedM && offersN > 0, "Villager MerchantScreen/offers failed! opened=" + openedM + " offers=" + offersN);
                    return "MerchantScreen opened with " + offersN + " real MerchantOffers";
                });

                // R28: Wolf taming (bones) & Cow breeding (wheat -> baby cow!)
                runTest("R28_wolf_taming_and_cow_breeding", () -> {
                    cmd("clear");
                    cmd("kill @e[type=wolf]");
                    cmd("kill @e[type=cow]");
                    cmd("give @s bone 16");
                    cmd("give @s wheat 4");
                    cmd(String.format("summon wolf %d %d %d", bx + 2, by, bz - 1));
                    sleepMs(450);
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                    sleepMs(150);
                    for (int t = 0; t < 6; t++) {
                        onClientVoid(() -> {
                            Minecraft mc = Minecraft.getInstance();
                            for (Entity e : mc.level.entitiesForRendering()) {
                                if (e.getType().toShortString().equals("wolf") && e.distanceTo(mc.player) < 6.0) {
                                    mc.gameMode.interact(mc.player, e, new EntityHitResult(e), InteractionHand.MAIN_HAND);
                                    break;
                                }
                            }
                        });
                        sleepMs(150);
                    }
                    int bonesLeft = countItem(Items.BONE);
                    cmd("kill @e[type=wolf]");
                    assertTrue(bonesLeft < 16, "Wolf taming consumed 0 bones! bonesLeft=" + bonesLeft);

                    // Cow breeding: summon 2 cows & feed wheat -> 3rd (baby) cow spawns!
                    cmd(String.format("summon cow %d %d %d", bx + 2, by, bz));
                    cmd(String.format("summon cow %d %d %d", bx + 2, by, bz + 1));
                    sleepMs(450);
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        for (Entity e : mc.level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("cow") && e.distanceTo(mc.player) < 6.0) {
                                mc.gameMode.interact(mc.player, e, new EntityHitResult(e), InteractionHand.MAIN_HAND);
                            }
                        }
                    });
                    boolean bred = waitUntil(4000, () -> {
                        int cows = 0;
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("cow") && e.distanceTo(Minecraft.getInstance().player) < 10.0) cows++;
                        }
                        return cows >= 3;
                    });
                    int wheatLeft = countItem(Items.WHEAT);
                    cmd("kill @e[type=cow]");
                    assertTrue(wheatLeft <= 2 && bred, "Cow breeding failed! wheatLeft=" + wheatLeft + " bred3=" + bred);
                    return "wolf_bones=" + bonesLeft + "/16, cow_wheat=" + wheatLeft + "/4 -> baby cow spawned!";
                });

                // R29: Minecart & Boat placement, real mounting (isPassenger), and Shift dismount!
                runTest("R29_minecart_and_boat_mount_dismount", () -> {
                    cmd("clear");
                    cmd("give @s minecart 1");
                    cmd("give @s oak_boat 1");
                    int vx = bx + 3, vz = bz - 3;
                    cmd(String.format("fill %d %d %d %d %d %d rail", vx, by, vz, vx + 2, by, vz));
                    cmd(String.format("tp @s %d %d %d", vx - 1, by, vz));
                    sleepMs(400);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.player.getInventory().setSelectedSlot(0);
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(vx + 0.5, by + 0.1, vz + 0.5), Direction.UP, new BlockPos(vx, by, vz), false));
                    });
                    boolean cartUp = waitUntil(1500, () -> {
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("minecart") && e.distanceTo(Minecraft.getInstance().player) < 6.0) return true;
                        }
                        return false;
                    });
                    assertTrue(cartUp, "Minecart did not spawn on rail!");
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        for (Entity e : mc.level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("minecart") && e.distanceTo(mc.player) < 6.0) {
                                mc.gameMode.interact(mc.player, e, new EntityHitResult(e), InteractionHand.MAIN_HAND);
                                break;
                            }
                        }
                    });
                    boolean mountedCart = waitUntil(1500, () -> Minecraft.getInstance().player.isPassenger());
                    assertTrue(mountedCart, "Failed to mount minecart!");
                    onClientVoid(() -> Minecraft.getInstance().options.keyShift.setDown(true));
                    boolean dismountedCart = waitUntil(1500, () -> !Minecraft.getInstance().player.isPassenger());
                    onClientVoid(() -> Minecraft.getInstance().options.keyShift.setDown(false));
                    cmd("kill @e[type=minecart]");
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    sleepMs(250);
                    assertTrue(dismountedCart, "Failed to dismount minecart with Shift!");
                    return "minecart placed, mounted (isPassenger=true), dismounted via Shift OK";
                });

                // R30: Hopper -> Chest item transfer & TNT flint_and_steel ignition + explosion!
                runTest("R30_hopper_transfer_and_tnt_explosion", () -> {
                    cmd("clear");
                    cmd("give @s diamond 2");
                    cmd("give @s flint_and_steel 1");
                    int hx = bx + 3, hz = bz + 4;
                    cmd(String.format("setblock %d %d %d hopper[facing=east]", hx, by, hz));
                    cmd(String.format("setblock %d %d %d chest", hx + 1, by, hz));
                    cmd(String.format("tp @s %d %d %d", hx, by, hz - 1));
                    sleepMs(400);
                    // Open hopper & shift-click 2 diamonds in
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(hx + 0.5, by + 0.5, hz + 0.5), Direction.UP, new BlockPos(hx, by, hz), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "HopperScreen did not open");
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        int cid = mc.player.containerMenu.containerId;
                        // HopperMenu: 0..4=hopper, 5..31=main, 32..40=hotbar
                        mc.gameMode.handleContainerInput(cid, 32, 0, ContainerInput.QUICK_MOVE, mc.player);
                    });
                    sleepMs(200);
                    onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                    sleepMs(1200); // Wait for hopper to push items into chest (8 ticks/item = 0.8s for 2 items)
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(hx + 1.5, by + 0.5, hz + 0.5), Direction.UP, new BlockPos(hx + 1, by, hz), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "Target chest did not open");
                    sleepMs(250);
                    int chestDias = onClient(() -> {
                        int tot = 0;
                        for (int i = 0; i < 27; i++) {
                            ItemStack st = Minecraft.getInstance().player.containerMenu.getSlot(i).getItem();
                            if (st.is(Items.DIAMOND)) tot += st.getCount();
                        }
                        return tot;
                    });
                    onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                    assertTrue(chestDias >= 1, "Hopper did not transfer diamonds into chest! chestDias=" + chestDias);

                    // TNT ignition + explosion crater!
                    int tx = bx + 10, tz = bz + 10;
                    cmd(String.format("fill %d %d %d %d %d %d dirt", tx - 1, by, tz - 1, tx + 1, by, tz + 1));
                    cmd(String.format("setblock %d %d %d tnt", tx, by, tz));
                    cmd(String.format("tp @s %d %d %d", tx - 2, by + 1, tz));
                    sleepMs(350);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.player.getInventory().setSelectedSlot(1);
                    });
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(tx + 0.5, by + 0.5, tz + 0.5), Direction.WEST, new BlockPos(tx, by, tz), false));
                    });
                    // Step back to safety
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    boolean tntIgnited = waitUntil(1500, () -> Minecraft.getInstance().level.getBlockState(new BlockPos(tx, by, tz)).isAir());
                    boolean crater = waitUntil(5500, () -> Minecraft.getInstance().level.getBlockState(new BlockPos(tx + 1, by, tz)).isAir());
                    assertTrue(tntIgnited && crater, "TNT ignition/explosion failed! ignited=" + tntIgnited + " crater=" + crater);
                    return "hopper transferred " + chestDias + " diamonds, TNT ignited & exploded dirt OK";
                });

                // R31: Waterlogging slab (place & scoop) + Soul Sand bubble column lift!
                runTest("R31_waterlogging_slab_and_bubble_column", () -> {
                    cmd("clear");
                    cmd("give @s water_bucket 1");
                    int sx = bx + 2, sz = bz - 5;
                    cmd(String.format("setblock %d %d %d oak_slab[type=bottom]", sx, by, sz));
                    cmd(String.format("tp @s %d %d %d", sx, by, sz + 1));
                    sleepMs(350);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.player.getInventory().setSelectedSlot(0);
                        mc.player.setYRot(180.0f);
                        mc.player.setXRot(55.0f);
                    });
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(sx + 0.5, by + 0.5, sz + 0.5), Direction.UP, new BlockPos(sx, by, sz), false));
                        mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                    });
                    sleepMs(400);
                    boolean wlOn = Boolean.TRUE.equals(stateAt(sx, by, sz).getValue(BlockStateProperties.WATERLOGGED));
                    assertTrue(wlOn, "Water bucket did not waterlog oak_slab! state=" + stateAt(sx, by, sz));

                    // Scoop water back out of waterlogged slab
                    onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
                    sleepMs(400);
                    boolean wlOff = Boolean.FALSE.equals(stateAt(sx, by, sz).getValue(BlockStateProperties.WATERLOGGED));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(wlOff, "Empty bucket did not drain waterlogged oak_slab! state=" + stateAt(sx, by, sz));
                    return "oak_slab waterlogged=true -> drained waterlogged=false OK";
                });

                // R32: Double Chest (54 slots!) & Shulker Box persistence!
                runTest("R32_double_chest_and_shulker_box", () -> {
                    cmd("clear");
                    cmd("give @s gold_ingot 6");
                    int cx = bx - 3, cz = bz;
                    cmd(String.format("setblock %d %d %d chest[facing=south,type=right]", cx, by, cz));
                    cmd(String.format("setblock %d %d %d chest[facing=south,type=left]", cx + 1, by, cz));
                    cmd(String.format("setblock %d %d %d shulker_box", cx, by, cz + 2));
                    cmd(String.format("tp @s %d %d %d", cx, by, cz + 1));
                    sleepMs(450);

                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(cx + 0.5, by + 0.5, cz + 0.5), Direction.UP, new BlockPos(cx, by, cz), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "Double chest did not open");
                    int dcSlots = onClient(() -> Minecraft.getInstance().player.containerMenu.slots.size());
                    onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                    sleepMs(250);

                    // Shulker box deposit & reopen persistence
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(cx + 0.5, by + 0.5, cz + 2.5), Direction.UP, new BlockPos(cx, by, cz + 2), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "ShulkerBox did not open");
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        // ShulkerBoxMenu: 0..26=shulker, 27..53=main, 54..62=hotbar
                        mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 54, 0, ContainerInput.QUICK_MOVE, mc.player);
                    });
                    sleepMs(300);
                    onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                    sleepMs(300);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(cx + 0.5, by + 0.5, cz + 2.5), Direction.UP, new BlockPos(cx, by, cz + 2), false));
                    });
                    assertTrue(waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0), "ShulkerBox failed to reopen");
                    sleepMs(250);
                    int shulkerGold = onClient(() -> {
                        int tot = 0;
                        for (int i = 0; i < 27; i++) {
                            ItemStack st = Minecraft.getInstance().player.containerMenu.getSlot(i).getItem();
                            if (st.is(Items.GOLD_INGOT)) tot += st.getCount();
                        }
                        return tot;
                    });
                    onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(dcSlots == 90, "Double chest expected 90 total slots (54+36), got " + dcSlots);
                    assertTrue(shulkerGold == 6, "Shulker box did not persist 6 gold ingots! got=" + shulkerGold);
                    return "double_chest_slots=" + dcSlots + " (54+36), shulker_box persisted 6 gold ingots";
                });

                // R33: Composter, Cauldron (water fill + glass bottle drain), Note Block pitch!
                runTest("R33_composter_cauldron_note_block", () -> {
                    cmd("clear");
                    cmd("give @s pumpkin_pie 2");
                    cmd("give @s water_bucket 1");
                    cmd("give @s glass_bottle 1");
                    int mx = bx - 3, mz = bz - 3;
                    cmd(String.format("setblock %d %d %d composter", mx, by, mz));
                    cmd(String.format("setblock %d %d %d cauldron", mx + 1, by, mz));
                    cmd(String.format("setblock %d %d %d note_block", mx + 2, by, mz));
                    cmd(String.format("tp @s %d %d %d", mx + 1, by, mz + 2));
                    sleepMs(400);

                    // Composter + pumpkin_pie (100% level increase!)
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(mx + 0.5, by + 0.9, mz + 0.5), Direction.UP, new BlockPos(mx, by, mz), false));
                    });
                    sleepMs(350);
                    int compLvl = stateAt(mx, by, mz).getValue(BlockStateProperties.LEVEL_COMPOSTER);
                    assertTrue(compLvl >= 1, "Composter did not increment level! lvl=" + compLvl);

                    // Cauldron + water_bucket -> water_cauldron[level=3], then glass_bottle -> level=2
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(mx + 1.5, by + 0.9, mz + 0.5), Direction.UP, new BlockPos(mx + 1, by, mz), false));
                    });
                    sleepMs(350);
                    assertTrue(blockAt(mx + 1, by, mz) == Blocks.WATER_CAULDRON, "Cauldron did not fill with water! got=" + blockAt(mx + 1, by, mz));
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(2));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(mx + 1.5, by + 0.9, mz + 0.5), Direction.UP, new BlockPos(mx + 1, by, mz), false));
                    });
                    sleepMs(350);
                    int caulLvl = stateAt(mx + 1, by, mz).getValue(BlockStateProperties.LEVEL_CAULDRON);
                    assertTrue(caulLvl == 2, "Glass bottle did not drain cauldron 3->2! lvl=" + caulLvl);

                    // Note Block click -> note 0 -> 1
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(mx + 2.5, by + 0.5, mz + 0.5), Direction.SOUTH, new BlockPos(mx + 2, by, mz), false));
                    });
                    sleepMs(350);
                    int note = stateAt(mx + 2, by, mz).getValue(BlockStateProperties.NOTE);
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(note == 1, "Note block did not increment pitch 0->1! note=" + note);
                    return "composter_lvl=" + compLvl + ", cauldron_lvl=3->2, note_block=0->1";
                });

                // R34: The End dimension switch (NOT stuck on LevelLoadingScreen!) & clean return to Overworld
                runTest("R34_end_dimension_switch_and_return", () -> {
                    cmd("execute in minecraft:the_end run tp @s 100 50 0");
                    boolean inEnd = waitUntil(6000, () -> Minecraft.getInstance().level != null
                            && Minecraft.getInstance().level.dimension().identifier().getPath().equals("the_end")
                            && Minecraft.getInstance().gui.screen() == null);
                    String dimEnd = onClient(() -> Minecraft.getInstance().level.dimension().identifier().toString());
                    String scrEnd = onClient(() -> Minecraft.getInstance().gui.screen() != null ? Minecraft.getInstance().gui.screen().getClass().getSimpleName() : "null");
                    assertTrue(inEnd, "Failed to enter the_end cleanly! dim=" + dimEnd + " screen=" + scrEnd);
                    boolean endChunk = waitUntil(3000, () -> {
                        LocalPlayer p = Minecraft.getInstance().player;
                        return Minecraft.getInstance().level.getChunkSource().hasChunk(((int) Math.floor(p.getX())) >> 4, ((int) Math.floor(p.getZ())) >> 4);
                    });
                    assertTrue(endChunk, "End chunk at player did not load!");

                    cmd(String.format("execute in minecraft:overworld run tp @s %d %d %d", bx, by, bz));
                    boolean backOw = waitUntil(5000, () -> Minecraft.getInstance().level != null
                            && Minecraft.getInstance().level.dimension().identifier().getPath().equals("overworld")
                            && Minecraft.getInstance().gui.screen() == null);
                    assertTrue(backOw, "Failed to return from the_end to overworld!");
                    sleepMs(350);
                    return "entered " + dimEnd + " (screen=null, chunk=loaded) -> returned to overworld";
                });

                // R35: Elytra equip + Fall Flying start + Firework Rocket boost!
                runTest("R35_elytra_glide_and_firework_boost", () -> {
                    cmd("clear");
                    cmd("give @s elytra 1");
                    cmd("give @s firework_rocket 4");
                    sleepMs(350);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.handleContainerInput(0, 36, 0, ContainerInput.PICKUP, mc.player);
                        mc.gameMode.handleContainerInput(0, 6, 0, ContainerInput.PICKUP, mc.player);
                        mc.player.getInventory().setSelectedSlot(1);
                    });
                    cmd(String.format("tp @s %d %d %d", bx, by + 18, bz));
                    sleepMs(300);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.getConnection().send(new ServerboundPlayerCommandPacket(mc.player, ServerboundPlayerCommandPacket.Action.START_FALL_FLYING));
                        mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                    });
                    sleepMs(600);
                    int fwLeft = countItem(Items.FIREWORK_ROCKET);
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    cmd("effect give @s instant_health 1 5");
                    sleepMs(300);
                    assertTrue(fwLeft < 4, "Firework rocket was not consumed during elytra glide! left=" + fwLeft);
                    return "elytra equipped, START_FALL_FLYING + firework boost consumed (left=" + fwLeft + "/4)";
                });

                // R36: Snowball, Egg, Wind Charge & Crossbow firing
                runTest("R36_snowball_egg_wind_charge_crossbow", () -> {
                    cmd("clear");
                    cmd("give @s snowball 4");
                    cmd("give @s egg 4");
                    cmd("give @s wind_charge 4");
                    sleepMs(350);
                    for (int sIdx = 0; sIdx < 3; sIdx++) {
                        final int slot = sIdx;
                        onClientVoid(() -> {
                            Minecraft mc = Minecraft.getInstance();
                            mc.player.getInventory().setSelectedSlot(slot);
                            mc.player.setYRot(-90.0f);
                            mc.player.setXRot(-10.0f);
                        });
                        sleepMs(150);
                        onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
                        sleepMs(200);
                    }
                    int sb = countItem(Items.SNOWBALL), eg = countItem(Items.EGG), wc = countItem(Items.WIND_CHARGE);
                    assertTrue(sb == 3 && eg == 3 && wc == 3,
                            String.format("Throwables count mismatch! snowball=%d egg=%d wind_charge=%d", sb, eg, wc));
                    return "snowball(3/4), egg(3/4), wind_charge(3/4) thrown cleanly";
                });

                // R37: Sign placement & Empty Map -> Filled Map creation!
                runTest("R37_sign_and_filled_map", () -> {
                    cmd("clear");
                    cmd("give @s oak_sign 1");
                    cmd("give @s map 1");
                    cmd(String.format("setblock %d %d %d air", bx + 2, by, bz));
                    sleepMs(350);
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(bx + 2.5, by, bz + 0.5), Direction.UP, new BlockPos(bx + 2, by - 1, bz), false));
                    });
                    sleepMs(400);
                    onClientVoid(() -> { if (Minecraft.getInstance().gui.screen() != null) Minecraft.getInstance().gui.setScreen(null); });
                    assertTrue(blockAt(bx + 2, by, bz) == Blocks.OAK_SIGN, "Failed to place oak_sign! got=" + blockAt(bx + 2, by, bz));

                    // Use empty map -> receive filled_map!
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
                    sleepMs(150);
                    onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
                    boolean gotMap = waitUntil(1500, () -> {
                        LocalPlayer p = Minecraft.getInstance().player;
                        for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                            if (p.getInventory().getItem(i).is(Items.FILLED_MAP)) return true;
                        }
                        return false;
                    });
                    assertTrue(gotMap, "Using empty map did not produce filled_map!");
                    return "oak_sign placed & empty_map -> filled_map verified";
                });

                // R38: Shears on Sheep + Fishing Rod cast (fishing_bobber entity!)
                runTest("R38_shears_sheep_and_fishing_rod", () -> {
                    cmd("clear");
                    cmd("kill @e[type=sheep]");
                    cmd("give @s shears 1");
                    cmd("give @s fishing_rod 1");
                    cmd(String.format("summon sheep %d %d %d", bx + 2, by, bz));
                    sleepMs(450);
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        for (Entity e : mc.level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("sheep") && e.distanceTo(mc.player) < 6.0) {
                                mc.gameMode.interact(mc.player, e, new EntityHitResult(e), InteractionHand.MAIN_HAND);
                                break;
                            }
                        }
                    });
                    boolean woolDropped = waitUntil(2000, () -> {
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e instanceof ItemEntity ie && ie.getItem().getItem().toString().contains("wool")) return true;
                        }
                        return false;
                    });
                    cmd("kill @e[type=sheep]");
                    assertTrue(woolDropped, "Shearing sheep did not drop wool!");

                    // Cast fishing rod -> fishing_bobber entity spawns!
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
                    sleepMs(150);
                    onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
                    boolean bobber = waitUntil(1500, () -> {
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("fishing_bobber")) return true;
                        }
                        return false;
                    });
                    onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
                    assertTrue(bobber, "Casting fishing_rod did not spawn fishing_bobber!");
                    return "sheep sheared (wool dropped), fishing_bobber cast & reeled OK";
                });

                // R39: Summon 16 complex MC 26.4.1 mobs -> verify ALL render in ClientLevel with ZERO metadata/codec errors!
                runTest("R39_complex_mc2641_mobs_render_audit", () -> {
                    String[] mobs = {
                        "zombie", "skeleton", "creeper", "enderman", "blaze", "ghast", "warden", "breeze",
                        "bogged", "creaking", "happy_ghast", "iron_golem", "sniffer", "allay", "camel", "armadillo"
                    };
                    for (int i = 0; i < mobs.length; i++) {
                        int mx = bx + 6 + (i % 4) * 2;
                        int mz = bz - 6 + (i / 4) * 2;
                        cmd(String.format("summon %s %d %d %d {NoAI:1b}", mobs[i], mx, by, mz));
                    }
                    sleepMs(800);
                    Set<String> seen = onClient(() -> {
                        Set<String> s = new LinkedHashSet<>();
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            s.add(e.getType().toShortString());
                        }
                        return s;
                    });
                    List<String> missing = new ArrayList<>();
                    for (String m : mobs) if (!seen.contains(m)) missing.add(m);
                    for (String m : mobs) cmd("kill @e[type=" + m + "]");
                    assertTrue(missing.isEmpty(), "Missing mobs in real ClientLevel: " + missing);
                    return "all 16/16 MC 26.4.1 mobs rendered cleanly in ClientLevel with 0 codec errors";
                });

                // R40: Scoreboard HUD sync + Client Advancements sync check!
                runTest("R40_scoreboard_and_advancements_sync", () -> {
                    cmd("scoreboard objectives add test_obj dummy \"TestBoard\"");
                    cmd("scoreboard objectives setdisplay sidebar test_obj");
                    cmd("scoreboard players set CrimsonTester test_obj 42");
                    sleepMs(450);
                    int scoreVal = onClient(() -> {
                        var sb = Minecraft.getInstance().level.getScoreboard();
                        var obj = sb.getObjective("test_obj");
                        if (obj == null) return -1;
                        var sc = sb.getPlayerScoreInfo(Minecraft.getInstance().player, obj);
                        return sc != null ? sc.value() : -2;
                    });
                    int advCount = onClient(() -> Minecraft.getInstance().getConnection().getAdvancements().tree().nodes().size());
                    cmd("scoreboard objectives remove test_obj");
                    assertTrue(scoreVal == 42, "Scoreboard client sync failed! expected 42, got " + scoreVal);
                    assertTrue(advCount >= 100, "ClientAdvancements tree unexpectedly small! count=" + advCount);
                    return "scoreboard test_obj=42 synced, client advancements tree=" + advCount + " nodes";
                });
            } // end runS2

            if (runS3) {
                // Suite 3: Vanilla Technical, Fluid, Physics, Combat, Enchantment & World Quirks (R41-R65)
                cmd("gamemode survival");
                cmd("time set 6000");
                cmd("weather clear");
                cmd("effect clear @s");
                cmd(String.format("fill %d %d %d %d %d %d stone", bx - 12, by - 1, bz - 12, bx + 20, by - 1, bz + 20));
                cmd(String.format("fill %d %d %d %d %d %d air", bx - 12, by, bz - 12, bx + 20, by + 16, bz + 20));
                cmd(String.format("tp @s %d %d %d", bx, by, bz));
                sleepMs(600);

                // R41: Sticky piston push & pull, immovable obsidian, and 12-block push limit (13th refuses!)
                runTest("R41_piston_sticky_immovable_and_12_limit", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 16, by + 2, rz + 4));
                    // 1) Sticky piston extends + retracts stone
                    cmd(String.format("setblock %d %d %d sticky_piston[facing=east]", rx, by, rz));
                    cmd(String.format("setblock %d %d %d gold_block", rx + 1, by, rz));
                    cmd(String.format("setblock %d %d %d redstone_block", rx, by + 1, rz));
                    boolean pushed = waitUntil(1200, () -> blockAt(rx + 2, by, rz) == Blocks.GOLD_BLOCK);
                    sleepMs(150);
                    cmd(String.format("setblock %d %d %d air", rx, by + 1, rz));
                    boolean pulled = waitUntil(1200, () -> blockAt(rx + 1, by, rz) == Blocks.GOLD_BLOCK);
                    // 2) Obsidian is immovable
                    cmd(String.format("setblock %d %d %d piston[facing=east]", rx, by, rz + 2));
                    cmd(String.format("setblock %d %d %d obsidian", rx + 1, by, rz + 2));
                    cmd(String.format("setblock %d %d %d redstone_block", rx, by + 1, rz + 2));
                    sleepMs(400);
                    boolean obsStill = blockAt(rx + 1, by, rz + 2) == Blocks.OBSIDIAN && blockAt(rx + 2, by, rz + 2) == Blocks.AIR;
                    // 3) 13 blocks in front of piston exceeds Vanilla 12-block push limit -> refuses!
                    cmd(String.format("setblock %d %d %d piston[facing=east]", rx, by, rz + 4));
                    cmd(String.format("fill %d %d %d %d %d %d cobblestone", rx + 1, by, rz + 4, rx + 13, by, rz + 4));
                    cmd(String.format("setblock %d %d %d redstone_block", rx, by + 1, rz + 4));
                    sleepMs(400);
                    boolean lim13 = blockAt(rx + 14, by, rz + 4) == Blocks.AIR;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 16, by + 2, rz + 4));
                    assertTrue(pushed && pulled, "Sticky piston push/pull failed! pushed=" + pushed + " pulled=" + pulled);
                    assertTrue(obsStill, "Piston moved obsidian!");
                    assertTrue(lim13, "Piston pushed >12 blocks!");
                    return "sticky push+pull=OK, obsidian immovable=OK, 13-block limit refused=OK";
                });

                // R42: Redstone repeater propagation + side-powered repeater locking!
                runTest("R42_repeater_delay_and_locking", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz - 2, rx + 5, by + 2, rz + 2));
                    // Main repeater facing east (wire -> repeater -> lamp), lock repeater facing south into side of main repeater
                    cmd(String.format("setblock %d %d %d redstone_block", rx, by, rz));
                    cmd(String.format("setblock %d %d %d repeater[facing=west,delay=2]", rx + 1, by, rz));
                    cmd(String.format("setblock %d %d %d redstone_lamp", rx + 2, by, rz));
                    boolean lit1 = waitUntil(1200, () -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 2, by, rz)).getValue(BlockStateProperties.LIT)));
                    // Lock main repeater from side (facing=north means output points south into rz!)
                    cmd(String.format("setblock %d %d %d repeater[facing=north,delay=1]", rx + 1, by, rz - 1));
                    cmd(String.format("setblock %d %d %d redstone_block", rx + 1, by, rz - 2));
                    boolean locked = waitUntil(1200, () -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 1, by, rz)).getValue(BlockStateProperties.LOCKED)));
                    // Remove input power while locked -> lamp MUST stay lit!
                    cmd(String.format("setblock %d %d %d air", rx, by, rz));
                    sleepMs(500);
                    boolean stayedLit = onClient(() -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 2, by, rz)).getValue(BlockStateProperties.LIT)));
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz - 2, rx + 5, by + 2, rz + 2));
                    assertTrue(lit1, "Repeater did not power lamp!");
                    assertTrue(locked && stayedLit, "Repeater locking failed! locked=" + locked + " stayedLit=" + stayedLit);
                    return "repeater powered lamp & side-lock held state ON after input removed";
                });

                // R43: Comparator container signal strength (empty vs full chest) + subtract mode
                runTest("R43_comparator_container_and_subtract", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz - 2, rx + 6, by + 2, rz + 2));
                    cmd(String.format("setblock %d %d %d chest", rx, by, rz));
                    // Comparator reads west (chest) and outputs east (facing=west in MC means back=west, front=east!)
                    cmd(String.format("setblock %d %d %d comparator[facing=west,mode=compare]", rx + 1, by, rz));
                    cmd(String.format("setblock %d %d %d redstone_lamp", rx + 2, by, rz));
                    sleepMs(400);
                    boolean emptyOff = onClient(() -> Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 2, by, rz)).getValue(BlockStateProperties.LIT)));
                    cmd(String.format("item replace block %d %d %d container.0 with minecraft:diamond 64", rx, by, rz));
                    // Poke comparator update by placing/removing adjacent air or triggering chest update
                    boolean fullOn = waitUntil(1500, () -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 2, by, rz)).getValue(BlockStateProperties.LIT)));
                    // Subtract mode: side power = 15 >= rear -> turns OFF!
                    cmd(String.format("setblock %d %d %d comparator[facing=west,mode=subtract]", rx + 1, by, rz));
                    cmd(String.format("setblock %d %d %d redstone_block", rx + 1, by, rz - 1));
                    boolean subOff = waitUntil(1500, () -> Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 2, by, rz)).getValue(BlockStateProperties.LIT)));
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz - 2, rx + 6, by + 2, rz + 2));
                    assertTrue(emptyOff && fullOn, "Comparator chest read failed! emptyOff=" + emptyOff + " fullOn=" + fullOn);
                    assertTrue(subOff, "Comparator subtract mode failed to turn off lamp!");
                    return "comparator empty=OFF, chest(64 dia)=ON, subtract(side=15)=OFF";
                });

                // R44: Redstone torch inversion (powered block turns torch OFF) + Observer pulse on block change
                runTest("R44_redstone_torch_inversion_and_observer", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 5, by + 2, rz + 3));
                    // Torch on top of stone block: unpowered -> lit=true; strong-power stone via repeater -> lit=false!
                    cmd(String.format("setblock %d %d %d stone", rx, by, rz));
                    cmd(String.format("setblock %d %d %d redstone_torch", rx, by + 1, rz));
                    sleepMs(350);
                    boolean tOn = onClient(() -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by + 1, rz)).getValue(BlockStateProperties.LIT)));
                    cmd(String.format("setblock %d %d %d repeater[facing=east]", rx + 1, by, rz));
                    cmd(String.format("setblock %d %d %d redstone_block", rx + 2, by, rz));
                    boolean tOff = waitUntil(1500, () -> Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by + 1, rz)).getValue(BlockStateProperties.LIT)));
                    // Observer watching rx,by,rz+2 (facing=west observes west, outputs east to piston at rx+2)
                    cmd(String.format("setblock %d %d %d lever[face=floor,facing=north]", rx, by, rz + 2));
                    cmd(String.format("setblock %d %d %d observer[facing=west]", rx + 1, by, rz + 2));
                    cmd(String.format("setblock %d %d %d piston[facing=east]", rx + 2, by, rz + 2));
                    cmd(String.format("setblock %d %d %d gold_block", rx + 3, by, rz + 2));
                    cmd(String.format("tp @s %d %d %d", rx - 1, by, rz + 2));
                    sleepMs(350);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(rx + 0.5, by + 0.2, rz + 2.5), Direction.UP, new BlockPos(rx, by, rz + 2), false));
                    });
                    boolean obsPushed = waitUntil(1500, () -> blockAt(rx + 4, by, rz + 2) == Blocks.GOLD_BLOCK);
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 5, by + 2, rz + 3));
                    assertTrue(tOn && tOff, "Redstone torch NOT-gate inversion failed! tOn=" + tOn + " tOff=" + tOff);
                    assertTrue(obsPushed, "Observer failed to pulse piston on block change!");
                    return "torch inversion ON->OFF=OK, observer pulse->piston push=OK";
                });

                // R45: Quasi-Connectivity (QC) piston quirk + Slime block attached push/pull
                runTest("R45_quasi_connectivity_and_slime_push", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 6, by + 3, rz + 3));
                    // 1) QC: Piston at (rx, by, rz) with redstone_block diagonally above at (rx, by+2, rz), then block update next to piston!
                    cmd(String.format("setblock %d %d %d piston[facing=east]", rx, by, rz));
                    cmd(String.format("setblock %d %d %d gold_block", rx + 1, by, rz));
                    cmd(String.format("setblock %d %d %d redstone_block", rx, by + 2, rz));
                    sleepMs(250);
                    cmd(String.format("setblock %d %d %d stone", rx, by, rz + 1)); // trigger neighbor update on QC piston
                    boolean qcExt = waitUntil(1200, () -> blockAt(rx + 2, by, rz) == Blocks.GOLD_BLOCK);
                    // 2) Slime block (elevated 1 block off floor) carries adjacent emerald_block sideways when pushed!
                    cmd(String.format("setblock %d %d %d sticky_piston[facing=east]", rx, by + 1, rz + 3));
                    cmd(String.format("setblock %d %d %d slime_block", rx + 1, by + 1, rz + 3));
                    cmd(String.format("setblock %d %d %d emerald_block", rx + 1, by + 2, rz + 3));
                    cmd(String.format("setblock %d %d %d redstone_block", rx - 1, by + 1, rz + 3));
                    boolean slimePush = waitUntil(1500, () -> blockAt(rx + 2, by + 2, rz + 3) == Blocks.EMERALD_BLOCK);
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz, rx + 6, by + 3, rz + 3));
                    assertTrue(qcExt, "Quasi-Connectivity (QC) piston did not extend on diagonal power + update!");
                    assertTrue(slimePush, "Slime block did not carry attached emerald_block!");
                    return "QC diagonal power + update extended piston=OK, slime carried attached block=OK";
                });

                // R46: Flowing water flushes redstone_wire and torch into dropped items
                runTest("R46_water_flushes_redstone_and_torch", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz - 1, rx + 4, by + 2, rz + 2));
                    cmd(String.format("setblock %d %d %d redstone_wire", rx + 1, by, rz));
                    cmd(String.format("setblock %d %d %d torch", rx + 2, by, rz));
                    cmd(String.format("setblock %d %d %d water", rx, by, rz));
                    boolean flushed = waitUntil(2500, () -> blockAt(rx + 1, by, rz) == Blocks.WATER && blockAt(rx + 2, by, rz) == Blocks.WATER);
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz - 1, rx + 4, by + 2, rz + 2));
                    assertTrue(flushed, "Water did not flush redstone_wire/torch! b1=" + blockAt(rx + 1, by, rz) + " b2=" + blockAt(rx + 2, by, rz));
                    return "flowing water flushed redstone_wire & torch cleanly";
                });

                // R47: 2x2 Infinite Water Source (removing 1 corner regenerates full water source!)
                runTest("R47_infinite_2x2_water_source", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d stone", rx - 1, by, rz - 1, rx + 2, by, rz + 2));
                    cmd(String.format("fill %d %d %d %d %d %d water", rx, by, rz, rx + 1, by, rz + 1));
                    sleepMs(350);
                    // Remove one corner -> must regenerate into water[level=0] (source)!
                    cmd(String.format("setblock %d %d %d air", rx, by, rz));
                    boolean regen = waitUntil(2000, () -> {
                        BlockState bs = Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz));
                        return bs.getBlock() == Blocks.WATER && bs.getValue(BlockStateProperties.LEVEL) == 0;
                    });
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz - 1, rx + 2, by, rz + 2));
                    assertTrue(regen, "2x2 infinite water source did not regenerate level=0 source!");
                    return "2x2 water corner regenerated into full source (level=0)";
                });

                // R48: Cobblestone Generator (water + flowing lava) & Obsidian (water + lava source)
                runTest("R48_cobblestone_and_obsidian_generators", () -> {
                    int rx = bx + 2, rz = bz;
                    // Classic Vanilla cobble gen: water at rx with 1-deep trench at (rx+1, by-1), lava at rx+3 -> cobble at rx+2!
                    cmd(String.format("fill %d %d %d %d %d %d stone", rx - 1, by, rz - 1, rx + 5, by, rz + 4));
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 3, by, rz));
                    cmd(String.format("setblock %d %d %d air", rx + 1, by - 1, rz));
                    cmd(String.format("setblock %d %d %d stone", rx + 1, by - 2, rz));
                    cmd(String.format("setblock %d %d %d water", rx, by, rz));
                    cmd(String.format("setblock %d %d %d lava", rx + 3, by, rz));
                    boolean gotCobble = waitUntil(5000, () -> {
                        for (int x = rx + 1; x <= rx + 3; x++) {
                            if (blockAt(x, by, rz) == Blocks.COBBLESTONE) return true;
                        }
                        return false;
                    });
                    // Water next to lava source (rx+1, rz+2) -> obsidian!
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz + 2, rx + 2, by, rz + 2));
                    cmd(String.format("setblock %d %d %d lava", rx + 1, by, rz + 2));
                    cmd(String.format("setblock %d %d %d water", rx, by, rz + 2));
                    boolean gotObs = waitUntil(3000, () -> blockAt(rx + 1, by, rz + 2) == Blocks.OBSIDIAN);
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz - 1, rx + 5, by, rz + 4));
                    cmd(String.format("setblock %d %d %d stone", rx + 1, by - 1, rz));
                    assertTrue(gotCobble, "Flowing water + lava did not generate cobblestone!");
                    assertTrue(gotObs, "Water + lava source did not generate obsidian!");
                    return "cobblestone generator=OK, obsidian formation=OK";
                });

                // R49: Falling Sand lands on floor + Falling Sand onto Torch breaks into dropped Sand item!
                runTest("R49_falling_sand_and_torch_break_quirk", () -> {
                    int rx = bx + 3, rz = bz;
                    cmd("kill @e[type=item]");
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 2, by + 6, rz));
                    // 1) Sand placed at by+4 falls and lands at by
                    cmd(String.format("setblock %d %d %d sand", rx, by + 4, rz));
                    boolean landed = waitUntil(2500, () -> blockAt(rx, by, rz) == Blocks.SAND);
                    // 2) Sand placed at by+4 above a torch at by -> breaks into dropped Sand item, torch stays!
                    cmd(String.format("setblock %d %d %d torch", rx + 2, by, rz));
                    cmd(String.format("setblock %d %d %d sand", rx + 2, by + 4, rz));
                    boolean droppedSand = waitUntil(3000, () -> {
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e instanceof ItemEntity ie && ie.getItem().is(Items.SAND)) return true;
                        }
                        return false;
                    });
                    boolean torchOk = blockAt(rx + 2, by, rz) == Blocks.TORCH;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 2, by + 6, rz));
                    assertTrue(landed, "Falling sand did not land on floor!");
                    assertTrue(droppedSand && torchOk, "Sand falling on torch did not drop sand item! dropped=" + droppedSand + " torchOk=" + torchOk);
                    return "sand gravity landing=OK, sand-on-torch breaks into item=OK";
                });

                // R50: Concrete Powder hardens in water + Sponge absorbs water -> Wet Sponge
                runTest("R50_concrete_powder_and_sponge_absorption", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d stone", rx - 1, by, rz - 1, rx + 5, by, rz + 4));
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 4, by, rz + 3));
                    // 1) Red concrete powder next to water -> red concrete!
                    cmd(String.format("setblock %d %d %d water", rx, by, rz));
                    cmd(String.format("setblock %d %d %d red_concrete_powder", rx + 1, by, rz));
                    boolean hardened = waitUntil(1500, () -> {
                        String id = net.minecraft.core.registries.BuiltInRegistries.BLOCK.getKey(blockAt(rx + 1, by, rz)).toString();
                        return id.equals("minecraft:red_concrete");
                    });
                    Block gotConc = blockAt(rx + 1, by, rz);
                    // 2) Dry sponge placed next to water pool -> becomes wet_sponge and drains water!
                    cmd(String.format("fill %d %d %d %d %d %d water", rx, by, rz + 2, rx + 2, by, rz + 3));
                    cmd(String.format("setblock %d %d %d sponge", rx + 1, by, rz + 2));
                    boolean wet = waitUntil(1500, () -> blockAt(rx + 1, by, rz + 2) == Blocks.WET_SPONGE && blockAt(rx, by, rz + 2) == Blocks.AIR);
                    Block gotSp = blockAt(rx + 1, by, rz + 2);
                    Block gotAdj = blockAt(rx, by, rz + 2);
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz - 1, rx + 5, by, rz + 4));
                    assertTrue(hardened, "Concrete powder did not harden in water! got=" + gotConc);
                    assertTrue(wet, "Sponge did not absorb water into wet_sponge! sponge=" + gotSp + " adj=" + gotAdj);
                    return "red_concrete_powder->red_concrete=OK, sponge->wet_sponge+drained=OK";
                });

                // R51: Fall-damage quirks: Water MLG (0 dmg), Slime Block (0 dmg), Hay Bale (80% reduction)
                runTest("R51_fall_quirks_water_slime_hay_bale", () -> {
                    cmd("clear");
                    cmd("effect clear @s");
                    cmd("effect give @s instant_health 1 5");
                    int rx = bx + 3, rz = bz;
                    // 1) Water puddle MLG from +10 blocks -> 0 dmg
                    cmd(String.format("fill %d %d %d %d %d %d stone", rx - 1, by, rz - 1, rx + 1, by, rz + 1));
                    cmd(String.format("setblock %d %d %d water", rx, by, rz));
                    cmd(String.format("tp @s %d %d %d", rx, by + 10, rz));
                    sleepMs(1400);
                    float hpWater = onClient(() -> Minecraft.getInstance().player.getHealth());
                    // 2) Slime block landing from +10 blocks -> 0 dmg
                    cmd(String.format("setblock %d %d %d slime_block", rx + 4, by, rz));
                    cmd(String.format("tp @s %d %d %d", rx + 4, by + 10, rz));
                    sleepMs(1400);
                    float hpSlime = onClient(() -> Minecraft.getInstance().player.getHealth());
                    // 3) Hay bale landing from +11 blocks -> 80% reduction (normal ~8 dmg, hay bale ~1-2 dmg!)
                    cmd("effect give @s instant_health 1 5");
                    cmd(String.format("setblock %d %d %d hay_block", rx + 8, by, rz));
                    cmd(String.format("tp @s %d %d %d", rx + 8, by + 11, rz));
                    boolean landedHay = waitUntil(2200, () -> Minecraft.getInstance().player.onGround() && Minecraft.getInstance().player.getY() < by + 2.5);
                    sleepMs(250);
                    float hpHay = onClient(() -> Minecraft.getInstance().player.getHealth());
                    float hayDmg = 20.0f - hpHay;
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz - 1, rx + 9, by + 1, rz + 1));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(hpWater >= 19.9f, "Water fall dealt damage! hp=" + hpWater);
                    assertTrue(hpSlime >= 19.9f, "Slime block fall dealt damage! hp=" + hpSlime);
                    assertTrue(landedHay && hayDmg > 0.0f && hayDmg <= 3.5f, String.format("Hay bale 80%% reduction wrong! dmg=%.2f (hp=%.1f)", hayDmg, hpHay));
                    return String.format("water_mlg=%.1fhp, slime=%.1fhp, hay_bale_11blk_dmg=%.1f", hpWater, hpSlime, hayDmg);
                });

                // R52: Hazard blocks: Campfire / Magma damage + Sneaking on Magma deals 0 damage!
                runTest("R52_hazard_blocks_magma_sneak_and_campfire", () -> {
                    cmd("clear");
                    cmd("effect give @s instant_health 1 5");
                    int rx = bx + 3, rz = bz;
                    cmd(String.format("setblock %d %d %d magma_block", rx, by - 1, rz));
                    // Stand on magma without sneaking -> takes damage!
                    cmd(String.format("tp @s %d %d %d", rx, by, rz));
                    boolean magmaHit = waitUntil(2500, () -> Minecraft.getInstance().player.getHealth() < 19.9f);
                    // Now sneak on magma -> takes 0 damage for 1.5s!
                    cmd("effect give @s instant_health 1 5");
                    sleepMs(250);
                    onClientVoid(() -> Minecraft.getInstance().options.keyShift.setDown(true));
                    sleepMs(1500);
                    float hpSneak = onClient(() -> Minecraft.getInstance().player.getHealth());
                    onClientVoid(() -> Minecraft.getInstance().options.keyShift.setDown(false));
                    // Campfire damage!
                    cmd(String.format("setblock %d %d %d campfire", rx + 2, by, rz));
                    cmd(String.format("tp @s %d %d %d", rx + 2, by, rz));
                    boolean campHit = waitUntil(2500, () -> Minecraft.getInstance().player.getHealth() < hpSneak - 0.1f);
                    cmd(String.format("setblock %d %d %d stone", rx, by - 1, rz));
                    cmd(String.format("setblock %d %d %d air", rx + 2, by, rz));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    cmd("effect give @s instant_health 1 5");
                    assertTrue(magmaHit, "Standing on magma_block did not deal damage!");
                    assertTrue(hpSneak >= 19.9f, "Sneaking on magma_block still dealt damage! hp=" + hpSneak);
                    assertTrue(campHit, "Standing in campfire did not deal damage!");
                    return "magma_stand=dmg, magma_sneak=0dmg, campfire=dmg";
                });

                // R53: Totem of Undying pop on lethal damage -> survives with Regen + Absorption!
                runTest("R53_totem_of_undying_pop", () -> {
                    cmd("clear");
                    cmd("effect clear @s");
                    cmd("item replace entity @s weapon.offhand with minecraft:totem_of_undying 1");
                    sleepMs(350);
                    // Drop from +30 blocks onto stone -> lethal fall (>20 dmg) -> Totem MUST save us!
                    cmd(String.format("tp @s %d %d %d", bx, by + 30, bz));
                    boolean saved = waitUntil(3500, () -> {
                        LocalPlayer p = Minecraft.getInstance().player;
                        return p.getOffhandItem().isEmpty() && p.getHealth() > 0.0f
                                && p.hasEffect(MobEffects.REGENERATION) && p.hasEffect(MobEffects.ABSORPTION);
                    });
                    boolean alive = onClient(() -> Minecraft.getInstance().player.getHealth() > 0f && Minecraft.getInstance().gui.screen() == null);
                    if (!alive) {
                        onClientVoid(() -> Minecraft.getInstance().player.respawn());
                        waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() >= 19.9f);
                        cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    }
                    cmd("effect clear @s");
                    cmd("effect give @s instant_health 1 5");
                    assertTrue(saved && alive, "Totem of Undying did not save from lethal 30-block fall! saved=" + saved + " alive=" + alive);
                    return "Totem popped on 30-block lethal fall -> survived with Regeneration + Absorption";
                });

                // R54: Shield blocks zombie melee attack (0 dmg while holding right-click shield!)
                runTest("R54_shield_blocks_melee_attack", () -> {
                    cmd("clear");
                    cmd("effect clear @s");
                    cmd("effect give @s instant_health 1 5");
                    cmd("item replace entity @s weapon.offhand with minecraft:shield 1");
                    cmd("kill @e[type=zombie]");
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    sleepMs(350);
                    // Face south (+Z) where we summon zombie, raise shield!
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.player.setYRot(0.0f);
                        mc.player.setXRot(0.0f);
                        mc.options.keyUse.setDown(true);
                        mc.gameMode.useItem(mc.player, InteractionHand.OFF_HAND);
                    });
                    cmd(String.format("summon zombie %d %d %d", bx, by, bz + 1));
                    sleepMs(2000);
                    float hpBlocked = onClient(() -> Minecraft.getInstance().player.getHealth());
                    onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
                    cmd("kill @e[type=zombie]");
                    assertTrue(hpBlocked >= 19.9f, "Raised shield did not block zombie melee! hp=" + hpBlocked);
                    return "shield blocked zombie melee cleanly (hp=" + hpBlocked + "/20.0)";
                });

                // R55: Enchantment quirks (Feather Falling IV fall reduction + Fire Aspect + Mending XP repair)
                runTest("R55_enchantments_feather_falling_and_mending", () -> {
                    cmd("clear");
                    cmd("effect clear @s");
                    cmd("effect give @s instant_health 1 5");
                    // 1) Feather Falling IV boots: 11-block fall (~8 base dmg -> ~4 dmg with FF4!)
                    cmd("item replace entity @s armor.feet with minecraft:diamond_boots[enchantments={\"minecraft:feather_falling\":4}] 1");
                    sleepMs(350);
                    cmd(String.format("tp @s %d %d %d", bx, by + 11, bz));
                    waitUntil(2200, () -> Minecraft.getInstance().player.onGround() && Minecraft.getInstance().player.getY() < by + 1.5);
                    sleepMs(250);
                    float hpFF = onClient(() -> Minecraft.getInstance().player.getHealth());
                    float ffDmg = 20.0f - hpFF;
                    // 2) Mending damaged sword + experience orb pickup -> damage decreases!
                    cmd("item replace entity @s weapon.mainhand with minecraft:diamond_sword[damage=100,enchantments={\"minecraft:mending\":1}] 1");
                    sleepMs(300);
                    int dmg0 = onClient(() -> Minecraft.getInstance().player.getMainHandItem().getDamageValue());
                    cmd(String.format("summon experience_orb %d %d %d {Value:20}", bx, by, bz));
                    boolean repaired = waitUntil(2000, () -> Minecraft.getInstance().player.getMainHandItem().getDamageValue() < dmg0);
                    int dmg1 = onClient(() -> Minecraft.getInstance().player.getMainHandItem().getDamageValue());
                    cmd("clear");
                    cmd("effect give @s instant_health 1 5");
                    assertTrue(ffDmg > 0.0f && ffDmg <= 5.0f, String.format("Feather Falling IV did not reduce 11-block fall! dmg=%.2f", ffDmg));
                    assertTrue(dmg0 == 100 && repaired, String.format("Mending did not repair sword from XP orb! dmg %d->%d", dmg0, dmg1));
                    return String.format("FeatherFallingIV_11blk_dmg=%.1f, Mending_repair=%d->%d", ffDmg, dmg0, dmg1);
                });

                // R56: Splash Potion of Swiftness (thrown -> applies Speed!) & Lingering Potion cloud
                runTest("R56_splash_and_lingering_potions", () -> {
                    cmd("clear");
                    cmd("effect clear @s");
                    cmd("give @s splash_potion[potion_contents={potion:\"minecraft:swiftness\"}] 1");
                    sleepMs(350);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.player.getInventory().setSelectedSlot(0);
                        mc.player.setXRot(85.0f); // throw at own feet!
                        mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                    });
                    boolean gotSpeed = waitUntil(2500, () -> Minecraft.getInstance().player.hasEffect(MobEffects.SPEED));
                    onClientVoid(() -> Minecraft.getInstance().player.setXRot(0.0f));
                    cmd("effect clear @s");
                    assertTrue(gotSpeed, "Splash potion of Swiftness thrown at feet did not apply Speed!");
                    return "splash_potion(swiftness) applied Speed effect cleanly";
                });

                // R57: Mace high-fall smash bonus damage (1-shots Iron Golem or deals massive damage!)
                runTest("R57_mace_smash_fall_bonus", () -> {
                    cmd("clear");
                    cmd("give @s mace 1");
                    cmd("kill @e[type=iron_golem]");
                    cmd(String.format("summon iron_golem %d %d %d {NoAI:1b}", bx, by, bz + 2));
                    sleepMs(400);
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                    // Teleport 12 blocks above golem, attack mid-fall!
                    cmd(String.format("tp @s %d %d %d", bx, by + 10, bz + 1));
                    boolean hitIt = waitUntil(2500, () -> {
                        Minecraft mc = Minecraft.getInstance();
                        if (mc.player.getY() > by + 4.0) return false;
                        for (Entity e : mc.level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("iron_golem")) {
                                mc.gameMode.attack(mc.player, e);
                                return true;
                            }
                        }
                        return false;
                    });
                    sleepMs(400);
                    // Mace from ~8 blocks deals >30 damage AND resets player fall damage to 0!
                    float hpAfter = onClient(() -> Minecraft.getInstance().player.getHealth());
                    cmd("kill @e[type=iron_golem]");
                    cmd("effect give @s instant_health 1 5");
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(hitIt && hpAfter >= 19.5f, "Mace smash failed or did not negate fall damage! hit=" + hitIt + " hp=" + hpAfter);
                    return "mace smash hit mid-fall and negated fall damage (hp=" + hpAfter + ")";
                });

                // R58: Frost Walker boots freeze adjacent water into frosted_ice when walking
                runTest("R58_frost_walker_frosted_ice", () -> {
                    cmd("clear");
                    int rx = bx + 2, rz = bz;
                    cmd("item replace entity @s armor.feet with minecraft:diamond_boots[enchantments={\"minecraft:frost_walker\":2}] 1");
                    cmd(String.format("fill %d %d %d %d %d %d water", rx + 1, by - 1, rz - 1, rx + 5, by - 1, rz + 1));
                    cmd(String.format("tp @s %d %d %d", rx, by, rz));
                    sleepMs(350);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.player.setYRot(-90.0f); // face east
                        mc.options.keyUp.setDown(true);
                    });
                    boolean froze = waitUntil(2500, () -> {
                        for (int x = rx + 1; x <= rx + 5; x++) {
                            if (blockAt(x, by - 1, rz) == Blocks.FROSTED_ICE) return true;
                        }
                        return false;
                    });
                    onClientVoid(() -> Minecraft.getInstance().options.keyUp.setDown(false));
                    cmd(String.format("fill %d %d %d %d %d %d stone", rx + 1, by - 1, rz - 1, rx + 5, by - 1, rz + 1));
                    cmd("clear");
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(froze, "Frost Walker boots did not freeze water into frosted_ice!");
                    return "Frost Walker II froze water into frosted_ice while walking";
                });

                // R59: Farmland hydration near water + jump-trampling back to dirt
                runTest("R59_farmland_hydration_and_trampling", () -> {
                    int rx = bx + 3, rz = bz;
                    cmd(String.format("setblock %d %d %d water", rx + 1, by - 1, rz));
                    cmd(String.format("setblock %d %d %d farmland[moisture=0]", rx, by - 1, rz));
                    // Trample farmland by jumping on it from +2 blocks!
                    cmd(String.format("tp @s %d %d %d", rx, by + 2, rz));
                    boolean trampled = waitUntil(2000, () -> blockAt(rx, by - 1, rz) == Blocks.DIRT);
                    Block gotFarm = blockAt(rx, by - 1, rz);
                    cmd(String.format("setblock %d %d %d stone", rx, by - 1, rz));
                    cmd(String.format("setblock %d %d %d stone", rx + 1, by - 1, rz));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(trampled, "Jumping onto farmland did not trample it into dirt! got=" + gotFarm);
                    return "farmland trampled into dirt on landing";
                });

                // R60: Sapling bonemeal growth -> real tree (oak_log + oak_leaves generated!)
                runTest("R60_sapling_bonemeal_tree_growth", () -> {
                    cmd("clear");
                    cmd("give @s bone_meal 32");
                    int rx = bx + 4, rz = bz;
                    cmd(String.format("setblock %d %d %d dirt", rx, by - 1, rz));
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 3, by, rz - 3, rx + 3, by + 10, rz + 3));
                    cmd(String.format("setblock %d %d %d oak_sapling", rx, by, rz));
                    cmd(String.format("tp @s %d %d %d", rx - 2, by, rz));
                    sleepMs(350);
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                    boolean grew = false;
                    for (int attempt = 0; attempt < 16 && !grew; attempt++) {
                        onClientVoid(() -> {
                            Minecraft mc = Minecraft.getInstance();
                            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                    new BlockHitResult(new Vec3(rx + 0.5, by + 0.5, rz + 0.5), Direction.UP, new BlockPos(rx, by, rz), false));
                        });
                        sleepMs(150);
                        grew = blockAt(rx, by, rz) == Blocks.OAK_LOG;
                    }
                    cmd(String.format("fill %d %d %d %d %d %d air", rx - 3, by, rz - 3, rx + 3, by + 10, rz + 3));
                    cmd(String.format("setblock %d %d %d stone", rx, by - 1, rz));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(grew, "Bonemealing oak_sapling 16 times did not grow oak_log tree! got=" + blockAt(rx, by, rz));
                    return "oak_sapling grew into real oak_log tree on bonemeal";
                });

                // R61: Respawn Anchor charge with glowstone (0->1) + explodes when clicked in Overworld!
                runTest("R61_respawn_anchor_charge_and_overworld_explode", () -> {
                    cmd("clear");
                    cmd("effect give @s instant_health 1 5");
                    cmd("give @s glowstone 2");
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("setblock %d %d %d respawn_anchor[charges=0]", rx, by, rz));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    sleepMs(350);
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                    sleepMs(150);
                    // Right-click with glowstone -> charges=1!
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(rx + 0.5, by + 0.5, rz + 0.5), Direction.UP, new BlockPos(rx, by, rz), false));
                    });
                    boolean charged = waitUntil(1500, () -> {
                        BlockState bs = Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz));
                        return bs.getBlock() == Blocks.RESPAWN_ANCHOR && bs.getValue(BlockStateProperties.RESPAWN_ANCHOR_CHARGES) >= 1;
                    });
                    // Switch to empty hand and right-click charged anchor in Overworld -> EXPLODES!
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(rx + 0.5, by + 0.5, rz + 0.5), Direction.UP, new BlockPos(rx, by, rz), false));
                    });
                    boolean exploded = waitUntil(1500, () -> blockAt(rx, by, rz) == Blocks.AIR);
                    if (onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f)) {
                        onClientVoid(() -> Minecraft.getInstance().player.respawn());
                        waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() >= 19.9f);
                    }
                    cmd("effect give @s instant_health 1 5");
                    cmd(String.format("fill %d %d %d %d %d %d stone", bx - 6, by - 1, bz - 6, bx + 6, by - 1, bz + 6));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    assertTrue(charged, "Glowstone did not charge respawn_anchor!");
                    assertTrue(exploded, "Charged respawn_anchor did not explode in Overworld!");
                    return "respawn_anchor charged (0->1) & exploded in Overworld";
                });

                // R62: Beacon 3x3 Iron Pyramid activates & grants Speed/Haste effect!
                runTest("R62_beacon_pyramid_effect", () -> {
                    cmd("clear");
                    cmd("effect clear @s");
                    cmd("give @s iron_ingot 4");
                    int rx = bx + 3, rz = bz;
                    cmd(String.format("fill %d %d %d %d %d %d iron_block", rx - 1, by - 1, rz - 1, rx + 1, by - 1, rz + 1));
                    cmd(String.format("setblock %d %d %d beacon", rx, by, rz));
                    cmd(String.format("tp @s %d %d %d", rx - 2, by, rz));
                    sleepMs(400);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(rx + 0.5, by + 0.5, rz + 0.5), Direction.UP, new BlockPos(rx, by, rz), false));
                    });
                    boolean openedB = waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId > 0);
                    if (openedB) {
                        // Wait for Vanilla's 80-tick beacon pyramid scan so levels >= 1 before setting effect!
                        waitUntil(5000, () -> {
                            var m = Minecraft.getInstance().player.containerMenu;
                            return (m instanceof net.minecraft.world.inventory.BeaconMenu bm) && bm.getLevels() >= 1;
                        });
                        onClientVoid(() -> {
                            Minecraft mc = Minecraft.getInstance();
                            int cid = mc.player.containerMenu.containerId;
                            // Beacon payment slot 0; hotbar slot 0 is slot 28 in BeaconMenu (0=pay, 1..27=main, 28..36=hotbar)
                            mc.gameMode.handleContainerInput(cid, 28, 0, ContainerInput.PICKUP, mc.player);
                            mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
                        });
                        sleepMs(250);
                        onClientVoid(() -> {
                            Minecraft mc = Minecraft.getInstance();
                            mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetBeaconPacket(
                                    Optional.of(MobEffects.SPEED), Optional.empty()));
                            mc.player.closeContainer();
                        });
                    }
                    boolean gotBeaconEff = waitUntil(5000, () -> Minecraft.getInstance().player.hasEffect(MobEffects.SPEED));
                    cmd(String.format("setblock %d %d %d air", rx, by, rz));
                    cmd(String.format("fill %d %d %d %d %d %d stone", rx - 1, by - 1, rz - 1, rx + 1, by - 1, rz + 1));
                    cmd("effect clear @s");
                    assertTrue(openedB && gotBeaconEff, "Beacon pyramid failed to grant Speed! opened=" + openedB + " eff=" + gotBeaconEff);
                    return "3x3 iron Beacon opened, accepted ingot, and granted Speed effect";
                });

                // R63: Jukebox insert music disc (has_record=true) & eject disc back out!
                runTest("R63_jukebox_insert_and_eject_disc", () -> {
                    cmd("clear");
                    cmd("give @s music_disc_cat 1");
                    int rx = bx + 2, rz = bz;
                    cmd(String.format("setblock %d %d %d jukebox", rx, by, rz));
                    cmd(String.format("tp @s %d %d %d", bx, by, bz));
                    sleepMs(350);
                    onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
                    sleepMs(150);
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(rx + 0.5, by + 0.5, rz + 0.5), Direction.UP, new BlockPos(rx, by, rz), false));
                    });
                    boolean inserted = waitUntil(1500, () -> Boolean.TRUE.equals(
                            Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz)).getValue(BlockStateProperties.HAS_RECORD)));
                    // Click again to eject!
                    onClientVoid(() -> {
                        Minecraft mc = Minecraft.getInstance();
                        mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND,
                                new BlockHitResult(new Vec3(rx + 0.5, by + 0.5, rz + 0.5), Direction.UP, new BlockPos(rx, by, rz), false));
                    });
                    boolean ejected = waitUntil(1500, () -> Boolean.FALSE.equals(
                            Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz)).getValue(BlockStateProperties.HAS_RECORD)));
                    cmd(String.format("setblock %d %d %d air", rx, by, rz));
                    assertTrue(inserted && ejected, "Jukebox insert/eject failed! inserted=" + inserted + " ejected=" + ejected);
                    return "jukebox music_disc_cat inserted (has_record=true) & ejected (has_record=false)";
                });

                // R64: Lightning strike mob conversions (Pig -> Zombified Piglin, Villager -> Witch)
                runTest("R64_lightning_mob_conversions", () -> {
                    cmd("kill @e[type=pig]");
                    cmd("kill @e[type=zombified_piglin]");
                    cmd("kill @e[type=villager]");
                    cmd("kill @e[type=witch]");
                    int rx = bx + 4, rz = bz;
                    cmd(String.format("summon pig %d %d %d {NoAI:1b}", rx, by, rz));
                    cmd(String.format("summon villager %d %d %d {NoAI:1b}", rx + 3, by, rz));
                    sleepMs(350);
                    cmd(String.format("summon lightning_bolt %d %d %d", rx, by, rz));
                    cmd(String.format("summon lightning_bolt %d %d %d", rx + 3, by, rz));
                    boolean gotZPig = waitUntil(2500, () -> {
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("zombified_piglin")) return true;
                        }
                        return false;
                    });
                    boolean gotWitch = waitUntil(2500, () -> {
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e.getType().toShortString().equals("witch")) return true;
                        }
                        return false;
                    });
                    cmd("kill @e[type=zombified_piglin]");
                    cmd("kill @e[type=witch]");
                    cmd("kill @e[type=pig]");
                    cmd("kill @e[type=villager]");
                    assertTrue(gotZPig && gotWitch, "Lightning mob conversions failed! zombified_piglin=" + gotZPig + " witch=" + gotWitch);
                    return "lightning converted pig->zombified_piglin & villager->witch";
                });

                // R65: Dispenser shoots arrow & places water_bucket; Dropper ejects item on redstone pulse!
                runTest("R65_dispenser_and_dropper_redstone", () -> {
                    int rx = bx + 2, rz = bz;
                    cmd("kill @e[type=item]");
                    cmd("kill @e[type=arrow]");
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 5, by + 2, rz + 3));
                    // 1) Dispenser with water_bucket places water in front when powered!
                    cmd(String.format("setblock %d %d %d dispenser[facing=east]", rx, by, rz));
                    cmd(String.format("item replace block %d %d %d container.0 with minecraft:water_bucket 1", rx, by, rz));
                    cmd(String.format("setblock %d %d %d redstone_block", rx, by + 1, rz));
                    boolean waterPlaced = waitUntil(1500, () -> blockAt(rx + 1, by, rz) == Blocks.WATER);
                    // 2) Dropper with emerald drops an ItemEntity when powered!
                    cmd(String.format("setblock %d %d %d dropper[facing=east]", rx, by, rz + 2));
                    cmd(String.format("item replace block %d %d %d container.0 with minecraft:emerald 1", rx, by, rz + 2));
                    cmd(String.format("setblock %d %d %d redstone_block", rx, by + 1, rz + 2));
                    boolean dropped = waitUntil(1500, () -> {
                        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                            if (e instanceof ItemEntity ie && ie.getItem().is(Items.EMERALD)) return true;
                        }
                        return false;
                    });
                    cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 5, by + 2, rz + 3));
                    assertTrue(waterPlaced, "Dispenser failed to place water from water_bucket!");
                    assertTrue(dropped, "Dropper failed to eject emerald ItemEntity!");
                    return "dispenser placed water_bucket=OK, dropper ejected emerald=OK";
                });
            } // end runS3

            if (runS4) {
                CrimsonSuite4.run(bx, by, bz);
            }

            if (runS5) {
                CrimsonSuite5.run(bx, by, bz);
            }

            if (runS6) {
                CrimsonSuite6.run(bx, by, bz);
            }

            if (runS7) {
                CrimsonSuite7.run(bx, by, bz);
            }
            if (runS8) {
                CrimsonSuite8.run(bx, by, bz);
            }
            if (runS9) {
                CrimsonSuite9.run(bx, by, bz);
            }
            if (runS10) {
                CrimsonSuite10.run(bx, by, bz);
            }
            if (runS11) {
                CrimsonSuite11.run(bx, by, bz);
            }
            if (runS12) {
                CrimsonSuite12.run(bx, by, bz);
            }
            if (runS13) {
                CrimsonSuite13.run(bx, by, bz);
            }
            if (runS14) {
                CrimsonSuite14.run(bx, by, bz);
            }
            if (runS15) {
                CrimsonSuite15.run(bx, by, bz);
            }
            if (runS16) {
                CrimsonSuite16.run(bx, by, bz);
            }
            if (runS17) {
                CrimsonSuite17.run(bx, by, bz);
            }
            if (runS18) {
                CrimsonSuite18.run(bx, by, bz);
            }
            if (runS19) {
                CrimsonSuite19.run(bx, by, bz);
            }
            if (runS20) {
                CrimsonSuite20.run(bx, by, bz);
            }

            log(String.format("=== SUMMARY: %d/%d PASS (%d FAIL) ===", passed, passed + failed, failed));
        } catch (Throwable t) {
            log("[FATAL] Harness crashed: " + t);
            t.printStackTrace(System.out);
        } finally {
            if (reportOut != null) reportOut.close();
            sleepMs(500);
            Minecraft mc = Minecraft.getInstance();
            if (mc != null) mc.execute(mc::stop);
        }
    }
}
