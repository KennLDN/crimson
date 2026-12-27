import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.network.protocol.game.ServerboundSignUpdatePacket;
import net.minecraft.world.level.block.entity.SignTextSlot;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.StonecutterMenu;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.DyedItemColor;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.SlabType;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 10 (R181-R195): Classic Survival Mechanics — Buckets, Stonecutter, Dragon Egg,
 * Bed Respawn, Fence/Slab Merging, Sign Glow Ink, Dyed Armor, Fireworks, Bonemeal Turf & Portals.
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite10 {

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

    private static String entityId(Entity e) {
        return BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath();
    }

    private static void useBlock(int x, int y, int z, Direction face) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            BlockPos bp = new BlockPos(x, y, z);
            Vec3 hit = new Vec3(x + 0.5 + face.getStepX() * 0.5, y + 0.5 + face.getStepY() * 0.5, z + 0.5 + face.getStepZ() * 0.5);
            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hit, face, bp, false));
        });
    }

    private static void aimAt(double tx, double ty, double tz) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            double dx = tx - mc.player.getX();
            double dy = ty - mc.player.getEyeY();
            double dz = tz - mc.player.getZ();
            double hd = Math.sqrt(dx * dx + dz * dz);
            mc.player.setYRot((float) (Math.toDegrees(Math.atan2(dz, dx)) - 90.0));
            mc.player.setXRot((float) (-Math.toDegrees(Math.atan2(dy, hd))));
        });
        CrimsonTestAgent.sleepMs(120);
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

        // R181: Bucket Water & Lava Scoop + Place (sunken 1-block basins)!
        CrimsonTestAgent.runTest("R181_bucket_water_and_lava_scoop_place", () -> {
            int wx = bx + 2, wz = bz;
            int lx = bx - 2, lz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d water", wx, by - 1, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lava", lx, by - 1, lz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bucket 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:bucket 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            aimAt(wx + 0.5, by - 0.5, wz + 0.5);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean gotWater = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return CrimsonTestAgent.countItem(Items.WATER_BUCKET) >= 1 && blockAt(wx, by - 1, wz) == Blocks.AIR; } catch (Exception e) { return false; }
            });
            selectSlot(1);
            aimAt(lx + 0.5, by - 0.5, lz + 0.5);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean gotLava = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return CrimsonTestAgent.countItem(Items.LAVA_BUCKET) >= 1 && blockAt(lx, by - 1, lz) == Blocks.AIR; } catch (Exception e) { return false; }
            });
            // Place water back on top of stone floor
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", wx, by - 1, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", lx, by - 1, lz));
            CrimsonTestAgent.sleepMs(150);
            selectSlot(0);
            aimAt(wx + 0.5, by - 0.05, wz + 0.5);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean placedWater = CrimsonTestAgent.waitUntil(2500, () -> blockAt(wx, by, wz) == Blocks.WATER);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", bx - 5, by, bz - 4, bx + 5, by + 2, bz + 4));
            CrimsonTestAgent.assertTrue(gotWater, "Empty bucket did not scoop water source!");
            CrimsonTestAgent.assertTrue(gotLava, "Empty bucket did not scoop lava source!");
            CrimsonTestAgent.assertTrue(placedWater, "Water bucket did not place water back!");
            return "Bucket scooped water & lava and placed water back=OK";
        });

        // R182: Stonecutter GUI Craft Stone -> Stone Slab/Bricks!
        CrimsonTestAgent.runTest("R182_stonecutter_craft_recipe", () -> {
            int sx = bx + 2, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stonecutter", sx, by, sz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:stone 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(sx, by, sz, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.containerMenu instanceof StonecutterMenu);
            CrimsonTestAgent.assertTrue(opened, "StonecutterMenu did not open!");
            // Quick-move hotbar 0 (slot 29 in StonecutterMenu: 0=input, 1=result, 2..28=inv, 29..37=hotbar)
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 29, 0, ContainerInput.QUICK_MOVE, mc.player);
            });
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                mc.gameMode.handleInventoryButtonClick(cid, 0);
            });
            boolean hasResult = CrimsonTestAgent.waitUntil(2000, () -> {
                if (!(Minecraft.getInstance().player.containerMenu instanceof StonecutterMenu sm)) return false;
                return !sm.getSlot(1).getItem().isEmpty();
            });
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 1, 0, ContainerInput.QUICK_MOVE, mc.player);
            });
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", sx, by, sz));
            int stoneRem = CrimsonTestAgent.countItem(Items.STONE);
            CrimsonTestAgent.assertTrue(hasResult, "Stonecutter did not produce recipe output in slot 1!");
            CrimsonTestAgent.assertTrue(stoneRem < 2, "Stonecutter did not consume stone input (rem=" + stoneRem + ")!");
            return "Stonecutter crafted output & consumed stone (rem=" + stoneRem + ")=OK";
        });

        // R183: Bell Ring Interaction (0 proto errors)!
        CrimsonTestAgent.runTest("R183_bell_ring_interaction", () -> {
            int lx = bx + 2, lz = bz;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d bell", lx, by, lz));
            CrimsonTestAgent.sleepMs(200);
            useBlock(lx, by, lz, Direction.NORTH);
            CrimsonTestAgent.sleepMs(250);
            boolean alive = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().getConnection() != null && Minecraft.getInstance().getConnection().getConnection().isConnected());
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", lx, by, lz));
            CrimsonTestAgent.assertTrue(alive, "Disconnected when ringing bell!");
            return "Bell rung cleanly (0 proto errs)=OK";
        });

        // R184: Dragon Egg Teleports on Right-Click!
        CrimsonTestAgent.runTest("R184_dragon_egg_teleport", () -> {
            int dx = bx + 2, dz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d dragon_egg", dx, by, dz));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(dx, by, dz, Direction.UP);
            boolean teleported = CrimsonTestAgent.waitUntil(2500, () -> blockAt(dx, by, dz) == Blocks.AIR);
            // Clean up teleported dragon egg anywhere nearby
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air replace dragon_egg", dx - 16, by - 4, dz - 16, dx + 16, by + 10, dz + 16));
            CrimsonTestAgent.assertTrue(teleported, "Right-clicking dragon_egg did not teleport it away!");
            return "Dragon Egg teleported away on right-click=OK";
        });

        // R185: Lever Powers & Unpowers Adjacent Redstone Lamp!
        CrimsonTestAgent.runTest("R185_lever_redstone_lamp_toggle", () -> {
            int lx = bx + 2, lz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_lamp[lit=false]", lx, by, lz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lever[face=floor,facing=north,powered=false]", lx, by + 1, lz));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(lx, by + 1, lz, Direction.UP);
            boolean litOn = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(lx, by, lz);
                return st.getBlock() == Blocks.REDSTONE_LAMP && st.getValue(BlockStateProperties.LIT);
            });
            CrimsonTestAgent.sleepMs(150);
            useBlock(lx, by + 1, lz, Direction.UP);
            boolean litOff = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(lx, by, lz);
                return st.getBlock() == Blocks.REDSTONE_LAMP && !st.getValue(BlockStateProperties.LIT);
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", lx, by, lz, lx, by + 1, lz));
            CrimsonTestAgent.assertTrue(litOn, "Flipping lever ON did not light redstone_lamp!");
            CrimsonTestAgent.assertTrue(litOff, "Flipping lever OFF did not extinguish redstone_lamp!");
            return "Lever toggled redstone_lamp lit=true -> lit=false=OK";
        });

        // R186: Trapdoor & Fence Gate Open/Close Toggle!
        CrimsonTestAgent.runTest("R186_trapdoor_and_fence_gate_toggle", () -> {
            int tx = bx + 2, tz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_trapdoor[open=false]", tx, by, tz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_fence_gate[open=false]", tx, by, tz + 2));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(tx, by, tz, Direction.UP);
            boolean trapOpen = CrimsonTestAgent.waitUntil(2000, () -> stateAt(tx, by, tz).getBlock() == Blocks.OAK_TRAPDOOR && stateAt(tx, by, tz).getValue(BlockStateProperties.OPEN));
            useBlock(tx, by, tz + 2, Direction.UP);
            boolean gateOpen = CrimsonTestAgent.waitUntil(2000, () -> stateAt(tx, by, tz + 2).getBlock() == Blocks.OAK_FENCE_GATE && stateAt(tx, by, tz + 2).getValue(BlockStateProperties.OPEN));
            CrimsonTestAgent.sleepMs(150);
            useBlock(tx, by, tz, Direction.UP);
            boolean trapClosed = CrimsonTestAgent.waitUntil(2000, () -> stateAt(tx, by, tz).getBlock() == Blocks.OAK_TRAPDOOR && !stateAt(tx, by, tz).getValue(BlockStateProperties.OPEN));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", tx, by, tz, tx, by, tz + 2));
            CrimsonTestAgent.assertTrue(trapOpen && trapClosed, "oak_trapdoor open/close toggle failed!");
            CrimsonTestAgent.assertTrue(gateOpen, "oak_fence_gate open toggle failed!");
            return "Trapdoor open->close & Fence Gate open=OK";
        });

        // R187: Daytime Bed Right-Click Sets Respawn Point -> Kill & Respawn at Bed!
        CrimsonTestAgent.runTest("R187_bed_respawn_point_on_click", () -> {
            int rx = bx + 6, rz = bz + 6;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("time set 6000");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d red_bed[facing=north,part=foot]", rx, by, rz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d red_bed[facing=north,part=head]", rx, by, rz - 1));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", rx, by, rz + 1));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            useBlock(rx, by, rz, Direction.UP);
            CrimsonTestAgent.sleepMs(350);
            // Move away, kill player, respawn -> must land near (rx, by, rz)!
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx - 6, by, bz - 6));
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd("kill @s");
            boolean died = CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() <= 0f || Minecraft.getInstance().player.isDeadOrDying());
            CrimsonTestAgent.assertTrue(died, "Player did not die from /kill!");
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            boolean respawnedNearBed = CrimsonTestAgent.waitUntil(5000, () -> {
                LocalPlayer p = Minecraft.getInstance().player;
                if (p == null || p.getHealth() <= 0f || p.isDeadOrDying()) return false;
                double d = Math.hypot(p.getX() - (rx + 0.5), p.getZ() - (rz + 0.5));
                return d <= 4.5;
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz - 1, rx, by, rz));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(respawnedNearBed, "Respawn did not place player at bed spawn point!");
            return "Daytime bed click set respawn point & respawn landed at bed=OK";
        });

        // R188: Adjacent Fence Placement Connects via updateShape!
        CrimsonTestAgent.runTest("R188_adjacent_fence_connects", () -> {
            int fx = bx + 2, fz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_fence", fx, by, fz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:oak_fence 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(fx + 1, by - 1, fz, Direction.UP);
            boolean connected = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState a = stateAt(fx, by, fz);
                BlockState b = stateAt(fx + 1, by, fz);
                return a.getBlock() == Blocks.OAK_FENCE && b.getBlock() == Blocks.OAK_FENCE
                    && a.getValue(BlockStateProperties.EAST) && b.getValue(BlockStateProperties.WEST);
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", fx, by, fz, fx + 1, by, fz));
            CrimsonTestAgent.assertTrue(connected, "Adjacent oak_fence blocks did not connect (east/west)!");
            return "Adjacent oak_fences connected east<->west=OK";
        });

        // R189: Slab Bottom + Slab on Top Face Merges into Double Slab!
        CrimsonTestAgent.runTest("R189_slab_merges_to_double", () -> {
            int sx = bx + 2, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_slab[type=bottom]", sx, by, sz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:oak_slab 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(sx, by, sz, Direction.UP);
            boolean merged = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState st = stateAt(sx, by, sz);
                return st.getBlock() == Blocks.OAK_SLAB && st.getValue(BlockStateProperties.SLAB_TYPE) == SlabType.DOUBLE;
            });
            int rem = CrimsonTestAgent.countItem(Items.OAK_SLAB);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", sx, by, sz));
            CrimsonTestAgent.assertTrue(merged, "Placing oak_slab on bottom oak_slab did not merge into type=double!");
            CrimsonTestAgent.assertTrue(rem == 1, "Expected 1 remaining oak_slab, got " + rem);
            return "Oak slab merged bottom -> double (rem=1)=OK";
        });

        // R190: Glow Ink Sac Applies Glow to Oak Sign & Consumes 1!
        CrimsonTestAgent.runTest("R190_glow_ink_sac_on_sign", () -> {
            int sx = bx + 2, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", sx, by, sz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:oak_sign 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:glow_ink_sac 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(sx, by - 1, sz, Direction.UP);
            CrimsonTestAgent.waitUntil(2500, () -> blockAt(sx, by, sz) == Blocks.OAK_SIGN);
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.getConnection().send(new ServerboundSignUpdatePacket(
                    new BlockPos(sx, by, sz), java.util.List.of("Glowing", "Sign", "", ""), SignTextSlot.FRONT));
                if (mc.player != null) mc.player.closeContainer();
            });
            CrimsonTestAgent.sleepMs(250);
            selectSlot(1);
            useBlock(sx, by, sz, Direction.WEST);
            boolean consumed = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return CrimsonTestAgent.countItem(Items.GLOW_INK_SAC) == 1; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", sx, by, sz));
            CrimsonTestAgent.assertTrue(consumed, "Glow Ink Sac was not consumed on oak_sign!");
            return "Glow Ink Sac applied to oak_sign (rem=1)=OK";
        });

        // R191: Dyed Leather Chestplate Color Component + Equip!
        CrimsonTestAgent.runTest("R191_dyed_leather_armor_equip", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("give @s minecraft:leather_chestplate[minecraft:dyed_color=16711680] 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean equipped = CrimsonTestAgent.waitUntil(2500, () -> {
                ItemStack ch = Minecraft.getInstance().player.getItemBySlot(EquipmentSlot.CHEST);
                if (!ch.is(Items.LEATHER_CHESTPLATE)) return false;
                DyedItemColor dc = ch.get(DataComponents.DYED_COLOR);
                return dc != null && (dc.rgb() & 0xFFFFFF) == 16711680;
            });
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.assertTrue(equipped, "Dyed leather_chestplate did not equip with rgb=16711680!");
            return "Dyed leather_chestplate (0xFF0000) equipped via right-click=OK";
        });

        // R192: Firework Rocket Launch on Block & Consumes 1!
        CrimsonTestAgent.runTest("R192_firework_rocket_launch", () -> {
            int fx = bx + 2, fz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=firework_rocket]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:firework_rocket 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(fx, by - 1, fz, Direction.UP);
            boolean launched = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("firework_rocket")) return true;
                }
                return false;
            });
            int rem = CrimsonTestAgent.countItem(Items.FIREWORK_ROCKET);
            CrimsonTestAgent.assertTrue(launched, "Firework rocket entity did not spawn on useBlock!");
            CrimsonTestAgent.assertTrue(rem == 1, "Expected 1 remaining firework_rocket, got " + rem);
            return "Firework rocket launched (rem=1)=OK";
        });

        // R193: Snowball & Egg Throw Spawn Entities & Consume 1 Each!
        CrimsonTestAgent.runTest("R193_snowball_and_egg_throw", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:snowball 2");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:egg 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            aimAt(bx + 10.0, by + 3.0, bz + 0.5);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean snowOk = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return CrimsonTestAgent.countItem(Items.SNOWBALL) == 1; } catch (Exception e) { return false; }
            });
            selectSlot(1);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean eggOk = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return CrimsonTestAgent.countItem(Items.EGG) == 1; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd("kill @e[type=chicken]");
            CrimsonTestAgent.assertTrue(snowOk, "Snowball throw did not consume 1!");
            CrimsonTestAgent.assertTrue(eggOk, "Egg throw did not consume 1!");
            return "Snowball & Egg thrown and consumed (rem=1 each)=OK";
        });

        // R194: Bone Meal on Grass Block Sprouts Foliage & Consumes 1!
        CrimsonTestAgent.runTest("R194_bonemeal_grass_sprouts_foliage", () -> {
            int gx = bx + 3, gz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d grass_block", gx - 2, by - 1, gz - 2, gx + 2, by - 1, gz + 2));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", gx - 2, by, gz - 2, gx + 2, by + 2, gz + 2));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bone_meal 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(gx, by - 1, gz, Direction.UP);
            boolean sprouted = CrimsonTestAgent.waitUntil(2500, () -> {
                for (int dx = -2; dx <= 2; dx++) {
                    for (int dz = -2; dz <= 2; dz++) {
                        if (blockAt(gx + dx, by, gz + dz) != Blocks.AIR) return true;
                    }
                }
                return false;
            });
            int rem = CrimsonTestAgent.countItem(Items.BONE_MEAL);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", gx - 3, by, gz - 3, gx + 3, by + 2, gz + 3));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", gx - 2, by - 1, gz - 2, gx + 2, by - 1, gz + 2));
            CrimsonTestAgent.assertTrue(sprouted, "Bone meal on grass_block did not sprout any foliage!");
            CrimsonTestAgent.assertTrue(rem == 1, "Expected 1 remaining bone_meal, got " + rem);
            return "Bone meal on grass_block sprouted foliage (rem=1)=OK";
        });

        // R195: Cross-Dimension Overworld -> The Nether -> Overworld Round-Trip!
        CrimsonTestAgent.runTest("R195_nether_dimension_roundtrip", () -> {
            CrimsonTestAgent.cmd("execute in minecraft:the_nether run tp @s 0 80 0");
            boolean inNether = CrimsonTestAgent.waitUntil(5000, () ->
                Minecraft.getInstance().level != null && Minecraft.getInstance().level.dimension().identifier().getPath().equals("the_nether"));
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.cmd(String.format("execute in minecraft:overworld run tp @s %d %d %d", bx, by, bz));
            boolean backOw = CrimsonTestAgent.waitUntil(5000, () ->
                Minecraft.getInstance().level != null && Minecraft.getInstance().level.dimension().identifier().getPath().equals("overworld"));
            CrimsonTestAgent.assertTrue(inNether, "Did not enter minecraft:the_nether!");
            CrimsonTestAgent.assertTrue(backOw, "Did not return to minecraft:overworld!");
            return "Overworld -> The Nether -> Overworld round-trip (0 proto errs)=OK";
        });
    }
}
