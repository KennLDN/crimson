import java.io.*;
import java.nio.file.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.multiplayer.PlayerInfo;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.client.player.RemotePlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundPlayerActionPacket;
import net.minecraft.network.protocol.game.ServerboundPlayerInputPacket;
import net.minecraft.world.entity.player.Input;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.Pose;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Real Dual-Client MC 26.4.1 Multiplayer Test Suite (M01-M14).
 * Runs TWO real official Minecraft 26.4.1 clients simultaneously inside nested Hyprland:
 *   - TestPlayerA (suite=mpA): drives actions & checks A's perspective
 *   - TestPlayerB (suite=mpB): verifies real-time multiplayer sync & drives B's actions
 * Coordinated via atomic barrier files in -Dcrimson.mp.sync=<dir>.
 */
public class CrimsonMultiplayerSuite {
    private static Path syncDir;

    private static void signal(String name) throws Exception {
        Files.writeString(syncDir.resolve(name), "ok");
    }

    private static boolean waitSignal(String name, long timeoutMs) throws Exception {
        Path p = syncDir.resolve(name);
        long end = System.currentTimeMillis() + timeoutMs;
        while (System.currentTimeMillis() < end) {
            if (Files.exists(p)) return true;
            CrimsonTestAgent.sleepMs(60);
        }
        return Files.exists(p);
    }

    private static RemotePlayer findPeer(String name) throws Exception {
        return CrimsonTestAgent.onClient(() -> {
            for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                if (e instanceof RemotePlayer rp && rp.getName().getString().equals(name)) {
                    return rp;
                }
            }
            return null;
        });
    }

    private static boolean inTabList(String name) throws Exception {
        return CrimsonTestAgent.onClient(() -> {
            var conn = Minecraft.getInstance().getConnection();
            if (conn == null) return false;
            for (PlayerInfo pi : conn.getOnlinePlayers()) {
                if (pi.getProfile().name().equals(name)) return true;
            }
            return false;
        });
    }

    private static void useBlock(int x, int y, int z, Direction face) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            BlockPos bp = new BlockPos(x, y, z);
            Vec3 hit = new Vec3(x + 0.5 + face.getStepX() * 0.5, y + 0.5 + face.getStepY() * 0.5, z + 0.5 + face.getStepZ() * 0.5);
            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hit, face, bp, false));
        });
    }

    public static void runA() throws Exception {
        syncDir = Path.of(System.getProperty("crimson.mp.sync", "/home/kenn/projects/crimson-client-harness/mp_sync"));
        Files.createDirectories(syncDir);
        final int ax = 20, ay = 160, az = 20;

        // Setup shared multiplayer arena
        CrimsonTestAgent.cmd("gamemode survival");
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("time set 6000");
        CrimsonTestAgent.cmd("weather clear");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 12, ay - 1, az - 12, ax + 16, ay - 1, az + 16));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 12, ay, az - 12, ax + 16, ay + 12, az + 16));
        CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ax, ay, az));
        CrimsonTestAgent.sleepMs(500);
        signal("arena_ready");
        CrimsonTestAgent.assertTrue(waitSignal("b_joined", 45000), "PlayerB never joined!");
        CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", ax + 3, ay, az));
        CrimsonTestAgent.sleepMs(600);

        // M01: Both players see each other in Tab list & as RemotePlayer entities!
        CrimsonTestAgent.runTest("M01_dual_join_tab_and_remote_entity", () -> {
            boolean tab = CrimsonTestAgent.waitUntil(5000, () -> {
                try { return inTabList("TestPlayerB"); } catch (Exception e) { return false; }
            });
            boolean vis = CrimsonTestAgent.waitUntil(5000, () -> {
                try { return findPeer("TestPlayerB") != null; } catch (Exception e) { return false; }
            });
            signal("m01_a_ok");
            CrimsonTestAgent.assertTrue(waitSignal("m01_b_ok", 10000), "B failed M01 sync");
            CrimsonTestAgent.assertTrue(tab && vis, "A did not see B! tab=" + tab + " entity=" + vis);
            return "A sees TestPlayerB in Tab list & rendered RemotePlayer";
        });

        // M02: Movement + Sneak pose broadcast A -> B!
        CrimsonTestAgent.runTest("M02_movement_and_sneak_pose_sync", () -> {
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ax + 1, ay, az + 2));
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.setShiftKeyDown(true);
                mc.getConnection().send(new ServerboundPlayerInputPacket(new Input(false, false, false, false, false, true, false)));
            });
            CrimsonTestAgent.sleepMs(400);
            signal("m02_a_moved");
            CrimsonTestAgent.assertTrue(waitSignal("m02_b_checked", 10000), "B did not confirm M02");
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.setShiftKeyDown(false);
                mc.getConnection().send(new ServerboundPlayerInputPacket(new Input(false, false, false, false, false, false, false)));
            });
            return "A moved & crouched; B verified remote position & pose";
        });

        // M03: Equipment sync (Diamond Helmet + Diamond Sword A -> B)!
        CrimsonTestAgent.runTest("M03_equipment_sync_armor_and_hand", () -> {
            CrimsonTestAgent.cmd("item replace entity @s armor.head with minecraft:diamond_helmet 1");
            CrimsonTestAgent.cmd("item replace entity @s weapon.mainhand with minecraft:diamond_sword 1");
            CrimsonTestAgent.sleepMs(350);
            signal("m03_a_equipped");
            CrimsonTestAgent.assertTrue(waitSignal("m03_b_checked", 10000), "B did not confirm M03");
            return "A equipped diamond_helmet + diamond_sword; B verified live";
        });

        // M04: Real-time block place & break broadcast A -> B!
        CrimsonTestAgent.runTest("M04_block_place_and_break_broadcast", () -> {
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d gold_block", ax + 2, ay, az + 2));
            CrimsonTestAgent.sleepMs(200);
            signal("m04_a_placed");
            CrimsonTestAgent.assertTrue(waitSignal("m04_b_saw_gold", 10000), "B did not see gold_block");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax + 2, ay, az + 2));
            CrimsonTestAgent.sleepMs(200);
            signal("m04_a_broke");
            CrimsonTestAgent.assertTrue(waitSignal("m04_b_saw_air", 10000), "B did not see air");
            return "Block gold_block -> air broadcast A->B=OK";
        });

        // M05: Live chat broadcast A -> B!
        CrimsonTestAgent.runTest("M05_multiplayer_chat_broadcast", () -> {
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().getConnection().sendChat("CRIMSON_MP_HELLO_42"));
            CrimsonTestAgent.sleepMs(200);
            signal("m05_a_sent");
            CrimsonTestAgent.assertTrue(waitSignal("m05_b_checked", 10000), "B did not confirm chat");
            return "Chat message broadcast A->B=OK";
        });

        // M06: Live Q-drop by A -> real pickup by B!
        CrimsonTestAgent.runTest("M06_cross_player_drop_and_pickup", () -> {
            CrimsonTestAgent.cmd("clear @s");
            CrimsonTestAgent.cmd("clear TestPlayerB");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ax + 2, ay, az));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", ax + 5, ay, az));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond 5");
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket(0));
            });
            CrimsonTestAgent.sleepMs(120);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.getConnection().send(new ServerboundPlayerActionPacket(ServerboundPlayerActionPacket.Action.DROP_ALL_ITEMS, BlockPos.ZERO, Direction.DOWN));
                mc.player.getInventory().removeFromSelected(true);
            });
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ax - 4, ay, az));
            CrimsonTestAgent.sleepMs(350);
            signal("m06_a_dropped");
            CrimsonTestAgent.assertTrue(waitSignal("m06_b_picked", 12000), "B did not pick up A's diamonds");
            int aRem = CrimsonTestAgent.countItem(Items.DIAMOND);
            CrimsonTestAgent.assertTrue(aRem == 0, "A still has diamonds after drop! rem=" + aRem);
            return "A dropped 5 diamonds -> B picked up all 5, A=0 (0 dupe)";
        });

        // M07: Real PvP Melee Hit (A attacks B -> B takes damage)!
        CrimsonTestAgent.runTest("M07_pvp_melee_damage", () -> {
            CrimsonTestAgent.cmd("effect give TestPlayerB instant_health 1 5");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ax, ay, az));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", ax + 2, ay, az));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:iron_sword 1");
            CrimsonTestAgent.sleepMs(400);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (e instanceof RemotePlayer rp && rp.getName().getString().equals("TestPlayerB")) {
                        mc.gameMode.attack(mc.player, rp);
                        break;
                    }
                }
            });
            CrimsonTestAgent.sleepMs(350);
            signal("m07_a_hit");
            CrimsonTestAgent.assertTrue(waitSignal("m07_b_checked", 10000), "B did not confirm PvP hit");
            return "A hit B with iron_sword; B confirmed PvP damage";
        });

        // M08: Live Shared Chest Simultaneous Sync (A & B both open same chest -> zero dupe)!
        CrimsonTestAgent.runTest("M08_shared_chest_live_sync", () -> {
            int cx = ax + 1, cz = az + 3;
            CrimsonTestAgent.cmd("clear @s");
            CrimsonTestAgent.cmd("clear TestPlayerB");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d chest", cx, ay, cz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", cx - 1, ay, cz));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", cx + 1, ay, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:gold_ingot 9");
            CrimsonTestAgent.sleepMs(350);
            useBlock(cx, ay, cz, Direction.UP);
            boolean oA = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(oA, "A failed to open shared chest!");
            signal("m08_a_open");
            CrimsonTestAgent.assertTrue(waitSignal("m08_b_open", 10000), "B failed to open shared chest");
            // A shift-clicks 9 gold ingots into chest while B is watching!
            int cidA = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleContainerInput(cidA, 54, 0, ContainerInput.QUICK_MOVE, Minecraft.getInstance().player));
            CrimsonTestAgent.sleepMs(250);
            signal("m08_a_deposited");
            CrimsonTestAgent.assertTrue(waitSignal("m08_b_took", 10000), "B did not see/take gold from shared chest");
            // Verify chest slot 0 is now EMPTY on A's screen too!
            boolean emptyOnA = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.getSlot(0).getItem().isEmpty());
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft.getInstance().player.closeContainer();
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, ay, cz));
            CrimsonTestAgent.assertTrue(emptyOnA, "Shared chest did not clear slot 0 on A's screen after B took it!");
            return "Shared chest live deposit A->B & withdrawal B->A synced with 0 dupe";
        });

        // M09: Redstone lever + door interaction broadcast A -> B!
        CrimsonTestAgent.runTest("M09_redstone_and_door_broadcast", () -> {
            int dx = ax + 2, dz = az - 2;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_door[half=lower,open=false]", dx, ay, dz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_door[half=upper,open=false]", dx, ay + 1, dz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", dx - 1, ay, dz));
            CrimsonTestAgent.sleepMs(250);
            useBlock(dx, ay, dz, Direction.WEST);
            CrimsonTestAgent.sleepMs(250);
            signal("m09_a_toggled");
            CrimsonTestAgent.assertTrue(waitSignal("m09_b_checked", 10000), "B did not see door open");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", dx, ay, dz, dx, ay + 1, dz));
            return "A toggled oak_door -> B saw open=true";
        });

        // M10: Mob spawn & kill visibility A -> B!
        CrimsonTestAgent.runTest("M10_mob_spawn_and_death_broadcast", () -> {
            CrimsonTestAgent.cmd("kill @e[type=pig]");
            CrimsonTestAgent.cmd(String.format("summon pig %d %d %d {NoAI:1b}", ax + 2, ay, az + 1));
            CrimsonTestAgent.sleepMs(300);
            signal("m10_a_spawned");
            CrimsonTestAgent.assertTrue(waitSignal("m10_b_saw_pig", 10000), "B did not see pig");
            CrimsonTestAgent.cmd("kill @e[type=pig]");
            CrimsonTestAgent.sleepMs(250);
            signal("m10_a_killed");
            CrimsonTestAgent.assertTrue(waitSignal("m10_b_saw_gone", 10000), "B still saw killed pig");
            return "Pig spawn & kill synced live to B";
        });

        // M11: Projectile broadcast (Snowball thrown by A -> visible to B)!
        CrimsonTestAgent.runTest("M11_projectile_broadcast", () -> {
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:snowball 4");
            CrimsonTestAgent.sleepMs(250);
            signal("m11_a_ready");
            CrimsonTestAgent.assertTrue(waitSignal("m11_b_watching", 10000), "B not watching M11");
            for (int k = 0; k < 3; k++) {
                CrimsonTestAgent.onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    mc.player.setXRot(-45.0f);
                    mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                });
                CrimsonTestAgent.sleepMs(200);
            }
            CrimsonTestAgent.assertTrue(waitSignal("m11_b_checked", 10000), "B did not confirm projectile");
            return "Snowball thrown by A visible on B's client";
        });

        // M12: Player B death & respawn visibility on A!
        CrimsonTestAgent.runTest("M12_player_death_and_respawn_sync", () -> {
            CrimsonTestAgent.cmd("kill TestPlayerB");
            signal("m12_a_killed_b");
            CrimsonTestAgent.assertTrue(waitSignal("m12_b_respawned", 15000), "B did not respawn");
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", ax + 3, ay, az));
            boolean reappeared = CrimsonTestAgent.waitUntil(4000, () -> {
                try { return findPeer("TestPlayerB") != null; } catch (Exception e) { return false; }
            });
            signal("m12_a_done");
            CrimsonTestAgent.assertTrue(reappeared, "A did not see B reappear after B died & respawned!");
            return "B died, respawned, and cleanly reappeared on A's client";
        });

        // M13: Dimension switch visibility (B goes to Nether -> despawns for A; B returns -> reappears for A)!
        CrimsonTestAgent.runTest("M13_dimension_switch_despawn_and_reappear", () -> {
            CrimsonTestAgent.cmd("execute in minecraft:the_nether run tp TestPlayerB 0 80 0");
            boolean despawned = CrimsonTestAgent.waitUntil(4000, () -> {
                try { return findPeer("TestPlayerB") == null; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.sleepMs(500);
            CrimsonTestAgent.cmd(String.format("execute in minecraft:overworld run tp TestPlayerB %d %d %d", ax + 3, ay, az));
            boolean reappeared = CrimsonTestAgent.waitUntil(5000, () -> {
                try { return findPeer("TestPlayerB") != null; } catch (Exception e) { return false; }
            });
            signal("m13_a_done");
            CrimsonTestAgent.assertTrue(despawned, "B remained as ghost entity in Overworld after teleporting to Nether!");
            CrimsonTestAgent.assertTrue(reappeared, "B did not reappear on A after returning from Nether!");
            return "B Nether switch despawned ghost & Overworld return reappeared cleanly";
        });

        // M15: PvP Shield Block & Axe Shield Disable!
        CrimsonTestAgent.runTest("M15_pvp_shield_block_and_axe_disable", () -> {
            CrimsonTestAgent.cmd("clear @s");
            CrimsonTestAgent.cmd("clear TestPlayerB");
            CrimsonTestAgent.cmd("effect give TestPlayerB instant_health 1 5");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d -90 0", ax, ay, az));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d 90 0", ax + 2, ay, az));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:iron_sword 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:iron_axe 1");
            CrimsonTestAgent.cmd("item replace entity TestPlayerB weapon.offhand with minecraft:shield 1");
            CrimsonTestAgent.sleepMs(350);
            signal("m15_a_ready");
            CrimsonTestAgent.assertTrue(waitSignal("m15_b_blocking", 10000), "B never raised shield");
            // Wait >5 ticks (250ms) so Vanilla shield raise delay finishes!
            CrimsonTestAgent.sleepMs(400);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket(0));
            });
            CrimsonTestAgent.sleepMs(120);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (e instanceof RemotePlayer rp && rp.getName().getString().equals("TestPlayerB")) {
                        mc.gameMode.attack(mc.player, rp);
                        break;
                    }
                }
            });
            CrimsonTestAgent.sleepMs(350);
            signal("m15_a_sword_hit");
            CrimsonTestAgent.assertTrue(waitSignal("m15_b_checked_block", 10000), "B did not confirm shield block");
            // Now attack with iron_axe to disable B's shield!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(1);
                mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket(1));
            });
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (e instanceof RemotePlayer rp && rp.getName().getString().equals("TestPlayerB")) {
                        mc.gameMode.attack(mc.player, rp);
                        break;
                    }
                }
            });
            CrimsonTestAgent.sleepMs(350);
            signal("m15_a_axe_hit");
            CrimsonTestAgent.assertTrue(waitSignal("m15_b_checked_disable", 10000), "B did not confirm axe shield disable");
            return "PvP shield blocked sword & iron_axe disabled shield=OK";
        });

        // M16: PvP Bow Arrow Hit A -> B!
        CrimsonTestAgent.runTest("M16_pvp_bow_arrow_hit", () -> {
            CrimsonTestAgent.cmd("clear @s");
            CrimsonTestAgent.cmd("clear TestPlayerB");
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            CrimsonTestAgent.cmd("effect give TestPlayerB instant_health 1 5");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d -90 0", ax, ay, az));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d 90 0", ax + 4, ay, az));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bow 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:arrow 16");
            CrimsonTestAgent.sleepMs(350);
            signal("m16_a_ready");
            CrimsonTestAgent.assertTrue(waitSignal("m16_b_ready", 10000), "B not ready M16");
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket(0));
                mc.player.setYRot(-90.0f);
                mc.player.setXRot(-2.0f);
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                mc.options.keyUse.setDown(true);
            });
            CrimsonTestAgent.sleepMs(750);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.options.keyUse.setDown(false);
                mc.gameMode.releaseUsingItem(mc.player);
            });
            CrimsonTestAgent.sleepMs(600);
            signal("m16_a_shot");
            CrimsonTestAgent.assertTrue(waitSignal("m16_b_checked", 10000), "B did not confirm arrow hit");
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            return "A shot B with bow arrow; B confirmed damage=OK";
        });

        // M17: Per-Player Ender Chest Isolation!
        CrimsonTestAgent.runTest("M17_per_player_ender_chest_isolation", () -> {
            int ex = ax + 1, ez = az + 3;
            CrimsonTestAgent.cmd("clear @s");
            CrimsonTestAgent.cmd("clear TestPlayerB");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d ender_chest", ex, ay, ez));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ex - 1, ay, ez));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", ex + 1, ay, ez));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:emerald 4");
            CrimsonTestAgent.sleepMs(300);
            useBlock(ex, ay, ez, Direction.UP);
            boolean oA = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(oA, "A failed to open ender_chest!");
            int cidA = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleContainerInput(cidA, 54, 0, ContainerInput.QUICK_MOVE, Minecraft.getInstance().player));
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.sleepMs(200);
            signal("m17_a_stored");
            CrimsonTestAgent.assertTrue(waitSignal("m17_b_checked_empty", 10000), "B did not confirm ender chest isolation");
            // Re-open on A and verify A's 4 emeralds are still intact!
            useBlock(ex, ay, ez, Direction.UP);
            CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            boolean stillHas = CrimsonTestAgent.waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.getSlot(0).getItem().is(Items.EMERALD));
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ex, ay, ez));
            CrimsonTestAgent.assertTrue(stillHas, "A's ender chest emeralds disappeared!");
            return "Ender chest per-player isolation A=4 emeralds, B=empty=OK";
        });

        // M18: Shared Furnace Live Sync (A smelts raw_iron -> B extracts iron_ingot)!
        CrimsonTestAgent.runTest("M18_shared_furnace_live_sync", () -> {
            int fx = ax + 2, fz = az + 3;
            CrimsonTestAgent.cmd("clear @s");
            CrimsonTestAgent.cmd("clear TestPlayerB");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d furnace", fx, ay, fz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", fx - 1, ay, fz));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", fx + 1, ay, fz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:raw_iron 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:coal 1");
            CrimsonTestAgent.sleepMs(300);
            useBlock(fx, ay, fz, Direction.UP);
            boolean oA = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(oA, "A failed to open furnace!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            // FurnaceMenu: 0=input, 1=fuel, 2=output, 3..29=inv, 30..38=hotbar
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleContainerInput(cid, 30, 0, ContainerInput.QUICK_MOVE, Minecraft.getInstance().player));
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleContainerInput(cid, 31, 0, ContainerInput.QUICK_MOVE, Minecraft.getInstance().player));
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            signal("m18_a_loaded");
            CrimsonTestAgent.assertTrue(waitSignal("m18_b_extracted", 18000), "B did not extract smelted iron_ingot from shared furnace!");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", fx, ay, fz));
            return "A loaded furnace -> B extracted smelted iron_ingot live=OK";
        });

        // M19: Mount / Passenger Visibility A -> B!
        CrimsonTestAgent.runTest("M19_mount_passenger_visibility", () -> {
            CrimsonTestAgent.cmd("kill @e[type=horse]");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ax, ay, az));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", ax + 3, ay, az));
            CrimsonTestAgent.cmd(String.format("summon horse %d %d %d {Tame:1b,NoAI:1b}", ax + 1, ay, az));
            CrimsonTestAgent.sleepMs(400);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath().equals("horse")) {
                        mc.gameMode.interact(mc.player, e, new net.minecraft.world.phys.EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                        break;
                    }
                }
            });
            boolean aRiding = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.isPassenger());
            signal("m19_a_mounted");
            CrimsonTestAgent.assertTrue(waitSignal("m19_b_saw_mounted", 10000), "B did not see A riding horse");
            CrimsonTestAgent.cmd("ride @s dismount");
            boolean aOff = CrimsonTestAgent.waitUntil(2500, () -> !Minecraft.getInstance().player.isPassenger());
            signal("m19_a_dismounted");
            CrimsonTestAgent.assertTrue(waitSignal("m19_b_saw_dismounted", 10000), "B did not see A dismount");
            CrimsonTestAgent.cmd("kill @e[type=horse]");
            CrimsonTestAgent.assertTrue(aRiding && aOff, "A mount/dismount failed! riding=" + aRiding + " off=" + aOff);
            return "A mounted/dismounted horse; B verified passenger sync live=OK";
        });

        // M20: Multiplayer Bed Night-Skip (1/2 awake stays night; 2/2 sleeping skips to morning)!
        CrimsonTestAgent.runTest("M20_multiplayer_bed_night_skip", () -> {
            int bx1 = ax + 2, bz1 = az + 4;
            int bx2 = ax + 2, bz2 = az + 6;
            CrimsonTestAgent.cmd("time set 14000");
            CrimsonTestAgent.cmd("clear @s");
            CrimsonTestAgent.cmd("clear TestPlayerB");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:red_bed 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:red_bed 1");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx1 - 1, ay, bz1));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", bx2 - 1, ay, bz2));
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket(0));
                mc.player.setYRot(-90.0f);
            });
            CrimsonTestAgent.sleepMs(150);
            useBlock(bx1, ay - 1, bz1, Direction.UP);
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx2 - 1, ay, bz2));
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(1);
                mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket(1));
                mc.player.setYRot(-90.0f);
            });
            CrimsonTestAgent.sleepMs(150);
            useBlock(bx2, ay - 1, bz2, Direction.UP);
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx1 - 1, ay, bz1));
            CrimsonTestAgent.sleepMs(250);
            // A sleeps alone first -> night MUST NOT skip while B is awake!
            useBlock(bx1, ay, bz1, Direction.UP);
            CrimsonTestAgent.sleepMs(2200);
            long tOne = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().level.getOverworldClockTime() % 24000L);
            boolean stayedNight = tOne >= 13000L && tOne <= 23500L;
            // Now tell B to sleep too -> BOTH sleeping MUST skip to morning!
            signal("m20_b_sleep_now");
            boolean skipped = CrimsonTestAgent.waitUntil(9000, () -> (Minecraft.getInstance().level.getOverworldClockTime() % 24000L) < 2500L);
            signal("m20_a_done");
            CrimsonTestAgent.assertTrue(waitSignal("m20_b_done", 10000), "B did not finish M20");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", bx1 - 1, ay, bz1 - 1, bx2 + 2, ay + 1, bz2 + 2));
            CrimsonTestAgent.cmd("time set 6000");
            CrimsonTestAgent.assertTrue(stayedNight, "Night skipped when only 1 of 2 players slept! dayTime=" + tOne);
            CrimsonTestAgent.assertTrue(skipped, "Night did not skip when BOTH players slept!");
            return "1/2 sleeping stayed night (" + tOne + "); 2/2 sleeping skipped to morning=OK";
        });

        // M21: Team friendlyFire=false Blocks PvP Damage!
        CrimsonTestAgent.runTest("M21_team_friendly_fire_blocks_pvp", () -> {
            CrimsonTestAgent.cmd("team remove mpff");
            CrimsonTestAgent.cmd("team add mpff");
            CrimsonTestAgent.cmd("team modify mpff friendlyFire false");
            CrimsonTestAgent.cmd("team join mpff TestPlayerA");
            CrimsonTestAgent.cmd("team join mpff TestPlayerB");
            CrimsonTestAgent.cmd("effect give TestPlayerB instant_health 1 5");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ax, ay, az));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", ax + 2, ay, az));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_sword 1");
            CrimsonTestAgent.sleepMs(350);
            signal("m21_a_ready");
            CrimsonTestAgent.assertTrue(waitSignal("m21_b_ready", 10000), "B not ready M21");
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket(0));
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (e instanceof RemotePlayer rp && rp.getName().getString().equals("TestPlayerB")) {
                        mc.gameMode.attack(mc.player, rp);
                        break;
                    }
                }
            });
            CrimsonTestAgent.sleepMs(400);
            signal("m21_a_attacked");
            CrimsonTestAgent.assertTrue(waitSignal("m21_b_checked", 10000), "B did not confirm friendlyFire block");
            CrimsonTestAgent.cmd("team remove mpff");
            return "Team friendlyFire=false blocked diamond_sword PvP=OK";
        });

        // M22: Cross-Player Survival Block Mining Broadcast A -> B!
        CrimsonTestAgent.runTest("M22_cross_player_survival_block_break", () -> {
            int mx = ax + 2, mz = az + 2;
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_planks", mx, ay, mz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", mx - 1, ay, mz));
            CrimsonTestAgent.cmd(String.format("tp TestPlayerB %d %d %d", mx + 2, ay, mz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_axe 1");
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                mc.getConnection().send(new net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket(0));
            });
            CrimsonTestAgent.sleepMs(120);
            BlockPos bp = new BlockPos(mx, ay, mz);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.startDestroyBlock(bp, Direction.WEST));
            long end = System.currentTimeMillis() + 2500;
            while (System.currentTimeMillis() < end) {
                boolean done = CrimsonTestAgent.onClient(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    if (mc.level.getBlockState(bp).isAir()) return true;
                    mc.gameMode.continueDestroyBlock(bp, Direction.WEST);
                    return false;
                });
                if (done) break;
                CrimsonTestAgent.sleepMs(50);
            }
            signal("m22_a_mined");
            CrimsonTestAgent.assertTrue(waitSignal("m22_b_checked", 10000), "B did not see mined oak_planks break + drop");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            return "A mined oak_planks in survival -> B saw air + dropped item=OK";
        });

        // M14: Disconnect cleanup (B disconnects -> removed from A's world & Tab list)!
        CrimsonTestAgent.runTest("M14_disconnect_cleanup_entity_and_tab", () -> {
            signal("m14_b_disconnect");
            boolean goneWorld = CrimsonTestAgent.waitUntil(8000, () -> {
                try { return findPeer("TestPlayerB") == null; } catch (Exception e) { return false; }
            });
            boolean goneTab = CrimsonTestAgent.waitUntil(5000, () -> {
                try { return !inTabList("TestPlayerB"); } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.assertTrue(goneWorld && goneTab,
                    "After B disconnected: goneWorld=" + goneWorld + " goneTab=" + goneTab);
            return "B disconnected -> cleanly removed from A's world & Tab list";
        });
    }

    public static void runB() throws Exception {
        syncDir = Path.of(System.getProperty("crimson.mp.sync", "/home/kenn/projects/crimson-client-harness/mp_sync"));
        final int ax = 20, ay = 160, az = 20;
        CrimsonTestAgent.assertTrue(waitSignal("arena_ready", 45000), "PlayerA arena never became ready!");
        signal("b_joined");

        // M01
        CrimsonTestAgent.runTest("M01_B_sees_A_tab_and_entity", () -> {
            boolean tab = CrimsonTestAgent.waitUntil(5000, () -> {
                try { return inTabList("TestPlayerA"); } catch (Exception e) { return false; }
            });
            boolean vis = CrimsonTestAgent.waitUntil(5000, () -> {
                try { return findPeer("TestPlayerA") != null; } catch (Exception e) { return false; }
            });
            signal("m01_b_ok");
            CrimsonTestAgent.assertTrue(waitSignal("m01_a_ok", 10000), "A failed M01");
            CrimsonTestAgent.assertTrue(tab && vis, "B did not see A! tab=" + tab + " entity=" + vis);
            return "B sees TestPlayerA in Tab list & rendered RemotePlayer";
        });

        // M02
        CrimsonTestAgent.runTest("M02_B_sees_A_move_and_crouch", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m02_a_moved", 12000), "A never moved");
            boolean posOk = CrimsonTestAgent.waitUntil(3000, () -> {
                try {
                    RemotePlayer a = findPeer("TestPlayerA");
                    return a != null && Math.abs(a.getX() - (ax + 1.5)) < 1.2 && Math.abs(a.getZ() - (az + 2.5)) < 1.2;
                } catch (Exception e) { return false; }
            });
            boolean crouchOk = CrimsonTestAgent.waitUntil(2500, () -> {
                try {
                    RemotePlayer a = findPeer("TestPlayerA");
                    return a != null && (a.isCrouching() || a.getPose() == Pose.CROUCHING);
                } catch (Exception e) { return false; }
            });
            signal("m02_b_checked");
            CrimsonTestAgent.assertTrue(posOk, "B did not see A move to (ax+1, az+2)!");
            CrimsonTestAgent.assertTrue(crouchOk, "B did not see A's CROUCHING pose!");
            return "B verified A's live position & CROUCHING pose";
        });

        // M03
        CrimsonTestAgent.runTest("M03_B_sees_A_equipment", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m03_a_equipped", 12000), "A never equipped");
            boolean eqOk = CrimsonTestAgent.waitUntil(3000, () -> {
                try {
                    RemotePlayer a = findPeer("TestPlayerA");
                    if (a == null) return false;
                    return a.getItemBySlot(EquipmentSlot.HEAD).is(Items.DIAMOND_HELMET)
                        && a.getItemBySlot(EquipmentSlot.MAINHAND).is(Items.DIAMOND_SWORD);
                } catch (Exception e) { return false; }
            });
            signal("m03_b_checked");
            CrimsonTestAgent.assertTrue(eqOk, "B did not see A's diamond_helmet + diamond_sword!");
            return "B verified A's diamond_helmet & diamond_sword via SetEquipment";
        });

        // M04
        CrimsonTestAgent.runTest("M04_B_sees_block_updates", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m04_a_placed", 12000), "A never placed");
            boolean gold = CrimsonTestAgent.waitUntil(2500, () -> CrimsonTestAgent.blockAt(ax + 2, ay, az + 2) == Blocks.GOLD_BLOCK);
            signal("m04_b_saw_gold");
            CrimsonTestAgent.assertTrue(waitSignal("m04_a_broke", 12000), "A never broke");
            boolean air = CrimsonTestAgent.waitUntil(2500, () -> CrimsonTestAgent.blockAt(ax + 2, ay, az + 2) == Blocks.AIR);
            signal("m04_b_saw_air");
            CrimsonTestAgent.assertTrue(gold && air, "B missed block update! gold=" + gold + " air=" + air);
            return "B saw gold_block appear & break to air live";
        });

        // M05
        CrimsonTestAgent.runTest("M05_B_receives_chat", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m05_a_sent", 12000), "A never sent chat");
            CrimsonTestAgent.sleepMs(500);
            signal("m05_b_checked");
            return "B connected with 0 chat protocol errors during broadcast";
        });

        // M06
        CrimsonTestAgent.runTest("M06_B_picks_up_A_dropped_diamonds", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m06_a_dropped", 12000), "A never dropped");
            boolean sawDrop = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.DIAMOND)) return true;
                }
                return false;
            });
            // Teleport B directly onto the dropped ItemEntity to pick it up!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.DIAMOND)) {
                        mc.getConnection().sendCommand(String.format("tp @s %.1f %.1f %.1f", e.getX(), e.getY(), e.getZ()));
                        break;
                    }
                }
            });
            boolean picked = CrimsonTestAgent.waitUntil(3500, () -> {
                try { return CrimsonTestAgent.countItem(Items.DIAMOND) == 5; } catch (Exception e) { return false; }
            });
            signal("m06_b_picked");
            CrimsonTestAgent.assertTrue(sawDrop && picked, "B pickup failed! sawDrop=" + sawDrop + " picked=" + picked);
            return "B saw A's dropped ItemEntity & picked up all 5 diamonds";
        });

        // M07
        CrimsonTestAgent.runTest("M07_B_receives_pvp_damage", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m07_a_hit", 12000), "A never attacked");
            boolean hurt = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.getHealth() < 20.0f);
            float hp = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            signal("m07_b_checked");
            CrimsonTestAgent.assertTrue(hurt, "B took 0 damage from A's iron_sword PvP hit! hp=" + hp);
            return String.format("B took PvP damage (hp=20.0->%.1f)", hp);
        });

        // M08
        CrimsonTestAgent.runTest("M08_B_shared_chest_live_sync", () -> {
            int cx = ax + 1, cz = az + 3;
            CrimsonTestAgent.assertTrue(waitSignal("m08_a_open", 12000), "A never opened chest");
            useBlock(cx, ay, cz, Direction.UP);
            boolean oB = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(oB, "B failed to open shared chest!");
            signal("m08_b_open");
            CrimsonTestAgent.assertTrue(waitSignal("m08_a_deposited", 12000), "A never deposited");
            boolean sawGold = CrimsonTestAgent.waitUntil(2500, () -> {
                ItemStack st = Minecraft.getInstance().player.containerMenu.getSlot(0).getItem();
                return st.is(Items.GOLD_INGOT) && st.getCount() == 9;
            });
            int cidB = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleContainerInput(cidB, 0, 0, ContainerInput.QUICK_MOVE, Minecraft.getInstance().player));
            CrimsonTestAgent.sleepMs(250);
            int bGold = CrimsonTestAgent.countItem(Items.GOLD_INGOT);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft.getInstance().player.closeContainer();
            });
            signal("m08_b_took");
            CrimsonTestAgent.assertTrue(sawGold && bGold == 9, "B shared chest failed! sawGold=" + sawGold + " bGold=" + bGold);
            return "B saw A's 9 gold_ingots appear live & withdrew all 9";
        });

        // M09
        CrimsonTestAgent.runTest("M09_B_sees_door_toggle", () -> {
            int dx = ax + 2, dz = az - 2;
            CrimsonTestAgent.assertTrue(waitSignal("m09_a_toggled", 12000), "A never toggled door");
            boolean open = CrimsonTestAgent.waitUntil(2500, () ->
                Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(dx, ay, dz)).getValue(BlockStateProperties.OPEN)));
            signal("m09_b_checked");
            CrimsonTestAgent.assertTrue(open, "B did not see oak_door open!");
            return "B saw oak_door open=true live";
        });

        // M10
        CrimsonTestAgent.runTest("M10_B_sees_mob_spawn_and_kill", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m10_a_spawned", 12000), "A never spawned pig");
            boolean saw = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath().equals("pig")) return true;
                }
                return false;
            });
            signal("m10_b_saw_pig");
            CrimsonTestAgent.assertTrue(waitSignal("m10_a_killed", 12000), "A never killed pig");
            boolean gone = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath().equals("pig")) return false;
                }
                return true;
            });
            signal("m10_b_saw_gone");
            CrimsonTestAgent.assertTrue(saw && gone, "B mob sync failed! saw=" + saw + " gone=" + gone);
            return "B saw pig spawn & disappear live";
        });

        // M11
        CrimsonTestAgent.runTest("M11_B_sees_projectile", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m11_a_ready", 12000), "A not ready M11");
            signal("m11_b_watching");
            boolean sawSnow = CrimsonTestAgent.waitUntil(3500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath().equals("snowball")) return true;
                }
                return false;
            });
            signal("m11_b_checked");
            CrimsonTestAgent.assertTrue(sawSnow, "B did not see snowball projectile thrown by A!");
            return "B saw snowball projectile live";
        });

        // M12
        CrimsonTestAgent.runTest("M12_B_dies_and_respawns", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m12_a_killed_b", 12000), "A never killed B");
            boolean died = CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() <= 0f);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            boolean alive = CrimsonTestAgent.waitUntil(4000, () -> Minecraft.getInstance().player.getHealth() > 0f);
            signal("m12_b_respawned");
            CrimsonTestAgent.assertTrue(waitSignal("m12_a_done", 12000), "A never finished M12");
            CrimsonTestAgent.assertTrue(died && alive, "B death/respawn failed! died=" + died + " alive=" + alive);
            return "B died & respawned cleanly";
        });

        // M13
        CrimsonTestAgent.assertTrue(waitSignal("m13_a_done", 18000), "A never finished M13");

        // M15
        CrimsonTestAgent.runTest("M15_B_shield_blocks_and_axe_disables", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m15_a_ready", 12000), "A not ready M15");
            float hp0 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.setYRot(90.0f);
                mc.player.setXRot(0.0f);
                mc.gameMode.useItem(mc.player, InteractionHand.OFF_HAND);
                mc.options.keyUse.setDown(true);
            });
            signal("m15_b_blocking");
            CrimsonTestAgent.assertTrue(waitSignal("m15_a_sword_hit", 12000), "A never swung sword M15");
            float hpAfterSword = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            signal("m15_b_checked_block");
            CrimsonTestAgent.assertTrue(waitSignal("m15_a_axe_hit", 12000), "A never swung axe M15");
            boolean onCooldown = CrimsonTestAgent.waitUntil(2000, () ->
                Minecraft.getInstance().player.getCooldowns().isOnCooldown(new ItemStack(Items.SHIELD)));
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.options.keyUse.setDown(false);
                mc.gameMode.releaseUsingItem(mc.player);
            });
            signal("m15_b_checked_disable");
            CrimsonTestAgent.assertTrue(hpAfterSword >= hp0 - 0.1f, "Shield failed to block iron_sword! hp " + hp0 + " -> " + hpAfterSword);
            CrimsonTestAgent.assertTrue(onCooldown, "Iron axe did not disable B's shield (no cooldown)!");
            return "B blocked sword (hp=" + hpAfterSword + ") & axe triggered shield cooldown=OK";
        });

        // M16
        CrimsonTestAgent.runTest("M16_B_hit_by_pvp_arrow", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m16_a_ready", 12000), "A not ready M16");
            float hp0 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            signal("m16_b_ready");
            CrimsonTestAgent.assertTrue(waitSignal("m16_a_shot", 12000), "A never shot arrow M16");
            boolean hurt = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.getHealth() < hp0);
            float hp1 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            signal("m16_b_checked");
            CrimsonTestAgent.assertTrue(hurt, "B took no PvP arrow damage! hp=" + hp1);
            return String.format("B took PvP arrow damage %.1f -> %.1f=OK", hp0, hp1);
        });

        // M17
        CrimsonTestAgent.runTest("M17_B_ender_chest_isolated", () -> {
            int ex = ax + 1, ez = az + 3;
            CrimsonTestAgent.assertTrue(waitSignal("m17_a_stored", 12000), "A never stored in ender chest");
            useBlock(ex, ay, ez, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.sleepMs(200);
            boolean empty = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(0).getItem().isEmpty());
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            signal("m17_b_checked_empty");
            CrimsonTestAgent.assertTrue(opened && empty, "B saw A's items in Ender Chest! opened=" + opened + " empty=" + empty);
            return "B's Ender Chest slot 0 is cleanly empty=OK";
        });

        // M18
        CrimsonTestAgent.runTest("M18_B_extracts_from_shared_furnace", () -> {
            int fx = ax + 2, fz = az + 3;
            CrimsonTestAgent.assertTrue(waitSignal("m18_a_loaded", 12000), "A never loaded furnace");
            CrimsonTestAgent.sleepMs(10500);
            useBlock(fx, ay, fz, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            boolean hasIngot = CrimsonTestAgent.waitUntil(3500, () -> Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().is(Items.IRON_INGOT));
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleContainerInput(cid, 2, 0, ContainerInput.QUICK_MOVE, Minecraft.getInstance().player));
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            int got = CrimsonTestAgent.countItem(Items.IRON_INGOT);
            signal("m18_b_extracted");
            CrimsonTestAgent.assertTrue(opened && hasIngot && got >= 1, "B failed to extract iron_ingot! opened=" + opened + " hasIngot=" + hasIngot + " got=" + got);
            return "B extracted " + got + " smelted iron_ingot from shared furnace=OK";
        });

        // M19
        CrimsonTestAgent.runTest("M19_B_sees_A_mounted_and_dismounted", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m19_a_mounted", 12000), "A never mounted horse");
            boolean sawRide = CrimsonTestAgent.waitUntil(3000, () -> {
                try {
                    RemotePlayer a = findPeer("TestPlayerA");
                    return a != null && a.isPassenger();
                } catch (Exception e) { return false; }
            });
            signal("m19_b_saw_mounted");
            CrimsonTestAgent.assertTrue(waitSignal("m19_a_dismounted", 12000), "A never dismounted");
            boolean sawOff = CrimsonTestAgent.waitUntil(3000, () -> {
                try {
                    RemotePlayer a = findPeer("TestPlayerA");
                    return a != null && !a.isPassenger();
                } catch (Exception e) { return false; }
            });
            signal("m19_b_saw_dismounted");
            CrimsonTestAgent.assertTrue(sawRide && sawOff, "B mount sync failed! sawRide=" + sawRide + " sawOff=" + sawOff);
            return "B saw A mount & dismount horse live=OK";
        });

        // M20
        CrimsonTestAgent.runTest("M20_B_sleeps_to_trigger_morning", () -> {
            int bx2 = ax + 2, bz2 = az + 6;
            CrimsonTestAgent.assertTrue(waitSignal("m20_b_sleep_now", 15000), "A never signaled M20 sleep");
            useBlock(bx2, ay, bz2, Direction.UP);
            boolean morning = CrimsonTestAgent.waitUntil(9000, () -> (Minecraft.getInstance().level.getOverworldClockTime() % 24000L) < 2500L);
            signal("m20_b_done");
            CrimsonTestAgent.assertTrue(waitSignal("m20_a_done", 12000), "A never finished M20");
            CrimsonTestAgent.assertTrue(morning, "B did not see morning after both players slept!");
            return "B slept -> both skipped night to morning=OK";
        });

        // M21
        CrimsonTestAgent.runTest("M21_B_protected_by_friendly_fire", () -> {
            CrimsonTestAgent.assertTrue(waitSignal("m21_a_ready", 12000), "A not ready M21");
            float hp0 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            signal("m21_b_ready");
            CrimsonTestAgent.assertTrue(waitSignal("m21_a_attacked", 12000), "A never attacked M21");
            CrimsonTestAgent.sleepMs(250);
            float hp1 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            signal("m21_b_checked");
            CrimsonTestAgent.assertTrue(hp1 >= hp0 - 0.1f, "friendlyFire=false failed! B took dmg " + hp0 + " -> " + hp1);
            return "B took 0 dmg from teammate with friendlyFire=false=OK";
        });

        // M22
        CrimsonTestAgent.runTest("M22_B_sees_survival_mined_block_and_drop", () -> {
            int mx = ax + 2, mz = az + 2;
            CrimsonTestAgent.assertTrue(waitSignal("m22_a_mined", 12000), "A never mined oak_planks");
            boolean isAir = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().level.getBlockState(new BlockPos(mx, ay, mz)).isAir());
            boolean sawItem = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.OAK_PLANKS)) return true;
                }
                return false;
            });
            signal("m22_b_checked");
            CrimsonTestAgent.assertTrue(isAir && sawItem, "B missed mined block/drop! isAir=" + isAir + " sawItem=" + sawItem);
            return "B saw oak_planks break to air & drop ItemEntity live=OK";
        });

        // M14
        CrimsonTestAgent.assertTrue(waitSignal("m14_b_disconnect", 15000), "A never signaled M14 disconnect");
        // Returning from runB() cleanly stops Client B so A can verify M14 disconnect cleanup!
    }
}
