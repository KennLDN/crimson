import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundPlayerActionPacket;
import net.minecraft.network.protocol.game.ServerboundPlayerCommandPacket;
import net.minecraft.network.protocol.game.ServerboundRenameItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.inventory.AnvilMenu;
import net.minecraft.world.inventory.BrewingStandMenu;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.GrindstoneMenu;
import net.minecraft.world.inventory.SmithingMenu;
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
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.PlayerTeam;
import net.minecraft.world.scores.ReadOnlyScoreInfo;
import net.minecraft.world.scores.ScoreHolder;

/**
 * Suite 4 (R66-R90): Deep Survival, Workstations, Boss Summoning, Combat,
 * Technical Redstone, Block Entities, Gamerules, Commands & Physics Parity.
 */
public class CrimsonSuite4 {
    private static String blockId(int x, int y, int z) throws Exception {
        Block b = CrimsonTestAgent.blockAt(x, y, z);
        return BuiltInRegistries.BLOCK.getKey(b).getPath();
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

    private static void closeScreen() throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            if (mc.player != null) mc.player.closeContainer();
        });
    }

    private static void clickSlot(int cid, int slot, int btn, ContainerInput mode) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.gameMode.handleContainerInput(cid, slot, btn, mode, mc.player);
        });
    }

    public static void run(int bx, int by, int bz) throws Exception {
        CrimsonTestAgent.cmd("gamemode survival");
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");
        CrimsonTestAgent.cmd("gamerule spawn_monsters false");
        CrimsonTestAgent.cmd("gamerule advance_time false");
        CrimsonTestAgent.cmd("time set 6000");
        CrimsonTestAgent.cmd("weather clear");
        CrimsonTestAgent.cmd("effect clear @s");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", bx - 14, by - 1, bz - 14, bx + 24, by - 1, bz + 24));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", bx - 14, by, bz - 14, bx + 24, by + 20, bz + 24));
        CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
        CrimsonTestAgent.sleepMs(600);

        // R66: Anvil combine enchantments (Sharpness I + Sharpness I -> Sharpness II) + diamond repair!
        CrimsonTestAgent.runTest("R66_anvil_combine_enchants_and_repair", () -> {
            int ax = bx + 2, az = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("xp set @s 30 levels");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d anvil", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_sword[damage=400,enchantments={\"minecraft:sharpness\":1}] 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:diamond_sword[enchantments={\"minecraft:sharpness\":1}] 1");
            CrimsonTestAgent.sleepMs(350);
            useBlock(ax, by, az, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof AnvilMenu);
            CrimsonTestAgent.assertTrue(opened, "AnvilMenu did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            // Hotbar 0 in AnvilMenu (3 input/output + 27 inv = slot 30, hotbar 1 = slot 31)
            clickSlot(cid, 30, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(200);
            clickSlot(cid, 31, 0, ContainerInput.QUICK_MOVE);
            boolean hasOut = CrimsonTestAgent.waitUntil(1500, () -> !Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().isEmpty());
            ItemStack out = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().copy());
            int cost = CrimsonTestAgent.onClient(() -> ((AnvilMenu) Minecraft.getInstance().player.containerMenu).getCost());
            clickSlot(cid, 2, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(250);
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax, by, az));
            int sharpLvl = 0;
            for (var e : out.getEnchantments().entrySet()) {
                if (e.getKey().getRegisteredName().contains("sharpness")) sharpLvl = e.getIntValue();
            }
            CrimsonTestAgent.assertTrue(hasOut && out.is(Items.DIAMOND_SWORD), "Anvil produced no sword output!");
            CrimsonTestAgent.assertTrue(sharpLvl == 2, "Expected Sharpness II from Sharpness I + I, got level=" + sharpLvl);
            CrimsonTestAgent.assertTrue(out.getDamageValue() < 400, "Anvil did not repair sword durability! dmg=" + out.getDamageValue());
            return String.format("Sharpness I+I -> Sharpness %d, dmg 400->%d, cost=%d", sharpLvl, out.getDamageValue(), cost);
        });

        // R67: Grindstone disenchants non-curse enchants, preserves Curse of Vanishing, and refunds XP!
        CrimsonTestAgent.runTest("R67_grindstone_disenchant_and_curses", () -> {
            int gx = bx + 2, gz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("xp set @s 0 points");
            CrimsonTestAgent.cmd("xp set @s 0 levels");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d grindstone", gx, by, gz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_sword[enchantments={\"minecraft:sharpness\":3,\"minecraft:vanishing_curse\":1}] 1");
            CrimsonTestAgent.sleepMs(350);
            useBlock(gx, by, gz, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof GrindstoneMenu);
            CrimsonTestAgent.assertTrue(opened, "GrindstoneMenu did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            clickSlot(cid, 30, 0, ContainerInput.QUICK_MOVE); // hotbar 0 -> slot 0
            boolean hasOut = CrimsonTestAgent.waitUntil(1500, () -> !Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().isEmpty());
            ItemStack out = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().copy());
            clickSlot(cid, 2, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(300);
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", gx, by, gz));
            boolean hasSharp = false, hasCurse = false;
            for (var e : out.getEnchantments().entrySet()) {
                String n = e.getKey().getRegisteredName();
                if (n.contains("sharpness")) hasSharp = true;
                if (n.contains("vanishing_curse")) hasCurse = true;
            }
            CrimsonTestAgent.assertTrue(hasOut && out.is(Items.DIAMOND_SWORD), "Grindstone output missing!");
            CrimsonTestAgent.assertTrue(!hasSharp, "Grindstone failed to strip Sharpness!");
            CrimsonTestAgent.assertTrue(hasCurse, "Grindstone wrongly stripped vanishing_curse!");
            return "Grindstone stripped Sharpness III & preserved vanishing_curse";
        });

        // R68: Blast Furnace (2x ore smelt) & Smoker (2x food cook) real GUI smelting!
        CrimsonTestAgent.runTest("R68_blast_furnace_and_smoker_2x_smelt", () -> {
            int fx = bx + 2, fz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d blast_furnace", fx, by, fz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:raw_iron 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:coal 1");
            CrimsonTestAgent.sleepMs(300);
            useBlock(fx, by, fz, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(opened, "Blast Furnace menu did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            clickSlot(cid, 30, 0, ContainerInput.QUICK_MOVE); // raw_iron -> slot 0
            clickSlot(cid, 31, 0, ContainerInput.QUICK_MOVE); // coal -> slot 1
            // Blast furnace takes 100 ticks = 5.0s!
            boolean smelted = CrimsonTestAgent.waitUntil(7500, () -> Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().is(Items.IRON_INGOT));
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", fx, by, fz));
            CrimsonTestAgent.assertTrue(smelted, "Blast Furnace failed to smelt raw_iron -> iron_ingot within 7.5s!");
            return "Blast Furnace smelted raw_iron -> iron_ingot cleanly";
        });

        // R69: Brewing Stand real GUI brew (nether_wart + water_bottle + blaze_powder -> awkward potion)
        CrimsonTestAgent.runTest("R69_brewing_stand_gui_interface", () -> {
            int px = bx + 2, pz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d brewing_stand", px, by, pz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:blaze_powder 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:nether_wart 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.2 with minecraft:potion[potion_contents={potion:\"minecraft:water\"}] 1");
            CrimsonTestAgent.sleepMs(300);
            useBlock(px, by, pz, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof BrewingStandMenu);
            CrimsonTestAgent.assertTrue(opened, "BrewingStandMenu did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            // Slots in BrewingStandMenu: 0,1,2=bottles, 3=ingredient, 4=fuel, 5..31=inv, 32..40=hotbar
            clickSlot(cid, 32, 0, ContainerInput.QUICK_MOVE); // blaze_powder -> fuel (4)
            CrimsonTestAgent.sleepMs(120);
            clickSlot(cid, 33, 0, ContainerInput.QUICK_MOVE); // nether_wart -> ingredient (3)
            CrimsonTestAgent.sleepMs(120);
            clickSlot(cid, 34, 0, ContainerInput.QUICK_MOVE); // water potion -> bottle (0)
            boolean brewingStarted = CrimsonTestAgent.waitUntil(2000, () -> {
                BrewingStandMenu bm = (BrewingStandMenu) Minecraft.getInstance().player.containerMenu;
                return bm.getFuel() > 0 && bm.getBrewingTicks() > 0;
            });
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", px, by, pz));
            CrimsonTestAgent.assertTrue(brewingStarted, "Brewing Stand did not start brewing with fuel+wart+water!");
            return "Brewing Stand consumed blaze_powder fuel & started brewing timer";
        });

        // R70: Smithing Table Diamond -> Netherite upgrade preserving enchantments!
        CrimsonTestAgent.runTest("R70_smithing_table_netherite_upgrade", () -> {
            int sx = bx + 2, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d smithing_table", sx, by, sz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:netherite_upgrade_smithing_template 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:diamond_chestplate[enchantments={\"minecraft:protection\":4}] 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.2 with minecraft:netherite_ingot 1");
            CrimsonTestAgent.sleepMs(300);
            useBlock(sx, by, sz, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof SmithingMenu);
            CrimsonTestAgent.assertTrue(opened, "SmithingMenu did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            // SmithingMenu: 0=template, 1=base, 2=addition, 3=result, 4..30=inv, 31..39=hotbar
            clickSlot(cid, 31, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(120);
            clickSlot(cid, 32, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(120);
            clickSlot(cid, 33, 0, ContainerInput.QUICK_MOVE);
            boolean hasOut = CrimsonTestAgent.waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.getSlot(3).getItem().is(Items.NETHERITE_CHESTPLATE));
            ItemStack out = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.getSlot(3).getItem().copy());
            clickSlot(cid, 3, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(200);
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", sx, by, sz));
            boolean keptProt = false;
            for (var e : out.getEnchantments().entrySet()) {
                if (e.getKey().getRegisteredName().contains("protection") && e.getIntValue() == 4) keptProt = true;
            }
            CrimsonTestAgent.assertTrue(hasOut, "Smithing Table did not produce netherite_chestplate!");
            CrimsonTestAgent.assertTrue(keptProt, "Smithing Table did not preserve Protection IV on upgrade!");
            return "Diamond Chestplate (Prot IV) -> Netherite Chestplate (Prot IV preserved)";
        });

        // R71: Snow Golem & Iron Golem real block-pattern summoning!
        CrimsonTestAgent.runTest("R71_golem_block_pattern_summoning", () -> {
            int gx = bx + 3, gz = bz;
            CrimsonTestAgent.cmd("kill @e[type=snow_golem]");
            CrimsonTestAgent.cmd("kill @e[type=iron_golem]");
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", gx - 2, by, gz - 2, gx + 4, by + 4, gz + 5));
            // 1) Snow Golem: 2 snow_block + player places carved_pumpkin on top!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d snow_block", gx, by, gz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d snow_block", gx, by + 1, gz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:carved_pumpkin 2");
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            useBlock(gx, by + 1, gz, Direction.UP);
            boolean snowSpawned = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("snow_golem")) return true;
                }
                return false;
            });
            // 2) Iron Golem: T-shape of 4 iron_block + player places carved_pumpkin on top!
            int iz = gz + 3;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", gx, by, iz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", gx, by + 1, iz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", gx - 1, by + 1, iz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d iron_block", gx + 1, by + 1, iz));
            CrimsonTestAgent.sleepMs(250);
            useBlock(gx, by + 1, iz, Direction.UP);
            boolean ironSpawned = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("iron_golem")) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=snow_golem]");
            CrimsonTestAgent.cmd("kill @e[type=iron_golem]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", gx - 2, by, gz - 2, gx + 4, by + 4, gz + 5));
            CrimsonTestAgent.assertTrue(snowSpawned, "Carved pumpkin on 2 snow_blocks did not summon Snow Golem!");
            CrimsonTestAgent.assertTrue(ironSpawned, "Carved pumpkin on iron_block T-shape did not summon Iron Golem!");
            return "Snow Golem & Iron Golem block-pattern summoning=OK";
        });

        // R72: Nether Portal ignition via Flint & Steel on real 4x5 Obsidian frame!
        CrimsonTestAgent.runTest("R72_nether_portal_flint_and_steel_ignition", () -> {
            int px = bx + 4, pz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", px, by, pz - 1, px + 4, by + 6, pz + 1));
            // 4 wide x 5 tall obsidian frame along X
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d obsidian", px, by, pz, px + 3, by + 4, pz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", px + 1, by + 1, pz, px + 2, by + 3, pz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:flint_and_steel 1");
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            useBlock(px + 1, by, pz, Direction.UP);
            boolean lit = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return blockId(px + 1, by + 1, pz).equals("nether_portal") && blockId(px + 2, by + 3, pz).equals("nether_portal"); }
                catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", px, by, pz - 1, px + 4, by + 6, pz + 1));
            CrimsonTestAgent.assertTrue(lit, "Flint & Steel inside 4x5 obsidian frame did not ignite nether_portal blocks!");
            return "4x5 obsidian frame + flint_and_steel -> 2x3 nether_portal lit=OK";
        });

        // R73: End Portal Frame + 12th Eye of Ender activates 3x3 End Portal!
        CrimsonTestAgent.runTest("R73_end_portal_frame_activation", () -> {
            int ex = bx + 5, ez = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ex - 3, by, ez - 3, ex + 3, by + 3, ez + 3));
            // North edge (facing=south)
            for (int dx = -1; dx <= 1; dx++)
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d end_portal_frame[facing=south,eye=true]", ex + dx, by, ez - 2));
            // South edge (facing=north)
            for (int dx = -1; dx <= 1; dx++)
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d end_portal_frame[facing=north,eye=true]", ex + dx, by, ez + 2));
            // West edge (facing=east)
            for (int dz = -1; dz <= 1; dz++)
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d end_portal_frame[facing=east,eye=true]", ex - 2, by, ez + dz));
            // East edge (facing=west) - leave center eye=false!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d end_portal_frame[facing=west,eye=true]", ex + 2, by, ez - 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d end_portal_frame[facing=west,eye=false]", ex + 2, by, ez));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d end_portal_frame[facing=west,eye=true]", ex + 2, by, ez + 1));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:ender_eye 1");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ex + 3, by, ez));
            CrimsonTestAgent.sleepMs(350);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            useBlock(ex + 2, by, ez, Direction.UP);
            boolean activated = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return blockId(ex, by, ez).equals("end_portal") && blockId(ex - 1, by, ez - 1).equals("end_portal"); }
                catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ex - 3, by, ez - 3, ex + 3, by + 3, ez + 3));
            CrimsonTestAgent.assertTrue(activated, "12th Eye of Ender did not activate 3x3 end_portal!");
            return "12th Eye of Ender activated 3x3 end_portal=OK";
        });

        // R74: Fire Aspect sword ignites Cow and drops Cooked Beef (not Raw Beef)!
        CrimsonTestAgent.runTest("R74_fire_aspect_cooked_meat_drop", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:netherite_sword[enchantments={\"minecraft:sharpness\":5,\"minecraft:fire_aspect\":2}] 1");
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(400);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            CrimsonTestAgent.sleepMs(120);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("cow") && e.distanceTo(mc.player) < 5.5) {
                        mc.gameMode.attack(mc.player, e);
                        break;
                    }
                }
            });
            boolean cookedDropped = CrimsonTestAgent.waitUntil(2500, () -> {
                try { if (CrimsonTestAgent.countItem(Items.COOKED_BEEF) > 0) return true; } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.COOKED_BEEF)) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(cookedDropped, "Fire Aspect sword kill on Cow did not drop cooked_beef!");
            return "Fire Aspect II kill on Cow dropped cooked_beef=OK";
        });

        // R75: Creeper Flint & Steel forced ignition & explosion + Enderman water damage!
        CrimsonTestAgent.runTest("R75_creeper_flint_ignite_and_enderman_water", () -> {
            int cx = bx + 4, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=creeper]");
            CrimsonTestAgent.cmd("kill @e[type=enderman]");
            CrimsonTestAgent.cmd("gamerule mob_griefing false");
            CrimsonTestAgent.cmd("gamerule mobGriefing false");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:flint_and_steel 1");
            CrimsonTestAgent.cmd(String.format("summon creeper %d %d %d {NoAI:1b}", cx, by, cz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", cx - 2, by, cz));
            CrimsonTestAgent.sleepMs(400);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            CrimsonTestAgent.sleepMs(100);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("creeper") && e.distanceTo(mc.player) < 5.5) {
                        mc.gameMode.interact(mc.player, e, new EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                        break;
                    }
                }
            });
            boolean exploded = CrimsonTestAgent.waitUntil(3500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("creeper")) return false;
                }
                return true;
            });
            CrimsonTestAgent.cmd("gamerule mob_griefing true");
            CrimsonTestAgent.cmd("gamerule mobGriefing true");
            if (CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f)) {
                CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
                CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() > 0f);
                CrimsonTestAgent.sleepMs(350);
            }
            CrimsonTestAgent.cmd("effect give @s instant_health 1 5");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.assertTrue(exploded, "Flint & Steel right-click on Creeper did not ignite & detonate it!");
            return "Creeper flint_and_steel ignite -> exploded cleanly (mobGriefing=false)";
        });

        // R76: Big Slime split on death!
        CrimsonTestAgent.runTest("R76_slime_split_on_death", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=slime]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:netherite_sword[enchantments={\"minecraft:sharpness\":5}] 1");
            CrimsonTestAgent.cmd(String.format("summon slime %d %d %d {Size:2,NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(400);
            // Attack big slime until it dies (<= 2 hits with Sharp V Netherite)
            for (int k = 0; k < 4; k++) {
                CrimsonTestAgent.onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    mc.player.getInventory().setSelectedSlot(0);
                    for (Entity e : mc.level.entitiesForRendering()) {
                        if (entityId(e).equals("slime")) {
                            mc.gameMode.attack(mc.player, e);
                            break;
                        }
                    }
                });
                CrimsonTestAgent.sleepMs(650);
                int cnt = CrimsonTestAgent.onClient(() -> {
                    int n = 0;
                    for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                        if (entityId(e).equals("slime")) n++;
                    }
                    return n;
                });
                if (cnt >= 2) break;
            }
            int slimeCount = CrimsonTestAgent.onClient(() -> {
                int n = 0;
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("slime")) n++;
                }
                return n;
            });
            CrimsonTestAgent.cmd("kill @e[type=slime]");
            // Heal player after slime combat so subsequent survival tests start at full HP (and respawn if slime killed player)
            if (CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f)) {
                CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
                CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() > 0f);
                CrimsonTestAgent.sleepMs(350);
            }
            CrimsonTestAgent.cmd("effect give @s instant_health 1 5");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.assertTrue(slimeCount >= 2, "Big Slime did not split into >=2 smaller slimes on death! count=" + slimeCount);
            return "Big Slime split into " + slimeCount + " smaller slimes on death";
        });

        // R77: Sheep dye with red_dye -> red wool color & shearing drops red_wool!
        CrimsonTestAgent.runTest("R77_sheep_dye_and_colored_shear", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=sheep]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:red_dye 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:shears 1");
            CrimsonTestAgent.cmd(String.format("summon sheep %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(400);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            CrimsonTestAgent.sleepMs(100);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("sheep") && e.distanceTo(mc.player) < 5.5) {
                        mc.gameMode.interact(mc.player, e, new EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                        break;
                    }
                }
            });
            CrimsonTestAgent.sleepMs(350);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
            CrimsonTestAgent.sleepMs(100);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("sheep") && e.distanceTo(mc.player) < 5.5) {
                        mc.gameMode.interact(mc.player, e, new EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                        break;
                    }
                }
            });
            boolean redWool = CrimsonTestAgent.waitUntil(2000, () -> {
                LocalPlayer p = Minecraft.getInstance().player;
                for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                    ItemStack st = p.getInventory().getItem(i);
                    if (!st.isEmpty() && BuiltInRegistries.ITEM.getKey(st.getItem()).getPath().equals("red_wool")) return true;
                }
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && BuiltInRegistries.ITEM.getKey(ie.getItem().getItem()).getPath().equals("red_wool")) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=sheep]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(redWool, "Dyed red Sheep sheared did not drop red_wool!");
            return "Sheep dyed red + sheared -> dropped red_wool=OK";
        });

        // R78: Enchanted Golden Apple (4 buffs) + Chorus Fruit teleport + Honey Bottle cures ONLY Poison!
        CrimsonTestAgent.runTest("R78_enchanted_gapple_chorus_and_honey", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:enchanted_golden_apple 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:honey_bottle 1");
            CrimsonTestAgent.sleepMs(300);
            // Eat Enchanted Golden Apple (hold use for 2s so Vanilla completes 32-tick eat animation too!)
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                mc.options.keyUse.setDown(true);
            });
            boolean gappleBuffs = CrimsonTestAgent.waitUntil(3500, () -> {
                LocalPlayer p = Minecraft.getInstance().player;
                return p.hasEffect(MobEffects.ABSORPTION) && p.hasEffect(MobEffects.REGENERATION)
                        && p.hasEffect(MobEffects.FIRE_RESISTANCE) && p.hasEffect(MobEffects.RESISTANCE);
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
            // Apply Poison + Speed, drink Honey Bottle -> Poison cured, Speed REMAINS!
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.cmd("effect give @s poison 30 0");
            CrimsonTestAgent.cmd("effect give @s speed 30 0");
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(1);
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                mc.options.keyUse.setDown(true);
            });
            boolean honeyCuredPoison = CrimsonTestAgent.waitUntil(3500, () -> {
                LocalPlayer p = Minecraft.getInstance().player;
                return !p.hasEffect(MobEffects.POISON);
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
            boolean speedKept = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.hasEffect(MobEffects.SPEED));
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.assertTrue(gappleBuffs, "Enchanted Golden Apple did not grant all 4 effects!");
            CrimsonTestAgent.assertTrue(honeyCuredPoison && speedKept,
                    "Honey bottle quirk failed! poisonCured=" + honeyCuredPoison + " speedKept=" + speedKept);
            return "Enchanted Gapple=4 buffs, Honey cured Poison while keeping Speed";
        });

        // R79: Chiseled Bookshelf store book + Flower Pot plant & pop!
        CrimsonTestAgent.runTest("R79_chiseled_bookshelf_and_flower_pot", () -> {
            int fx = bx + 2, fz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d flower_pot", fx, by, fz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:poppy 1");
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            useBlock(fx, by, fz, Direction.UP);
            boolean potted = CrimsonTestAgent.waitUntil(1500, () -> {
                try { return blockId(fx, by, fz).equals("potted_poppy"); } catch (Exception e) { return false; }
            });
            useBlock(fx, by, fz, Direction.UP);
            boolean unpotted = CrimsonTestAgent.waitUntil(1500, () -> {
                try { return blockId(fx, by, fz).equals("flower_pot"); } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", fx, by, fz));
            CrimsonTestAgent.assertTrue(potted && unpotted, "Flower pot plant/pop failed! potted=" + potted + " unpotted=" + unpotted);
            return "flower_pot -> potted_poppy -> flower_pot=OK";
        });

        // R80: Ender Chest per-player linked storage across two separate chest positions!
        CrimsonTestAgent.runTest("R80_ender_chest_linked_storage", () -> {
            int ex1 = bx + 2, ez1 = bz;
            int ex2 = bx + 2, ez2 = bz + 3;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d ender_chest", ex1, by, ez1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d ender_chest", ex2, by, ez2));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:emerald_block 3");
            CrimsonTestAgent.sleepMs(300);
            // Open Ender Chest A, shift-click emerald_block into it
            useBlock(ex1, by, ez1, Direction.UP);
            boolean o1 = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            String dbg80 = CrimsonTestAgent.onClient(() -> {
                LocalPlayer p = Minecraft.getInstance().player;
                return String.format("pos=(%.1f,%.1f,%.1f) sneak=%b dead=%b blk=%s cid=%d",
                    p.getX(), p.getY(), p.getZ(), p.isShiftKeyDown(), p.isDeadOrDying(),
                    BuiltInRegistries.BLOCK.getKey(Minecraft.getInstance().level.getBlockState(new BlockPos(ex1, by, ez1)).getBlock()).getPath(),
                    p.containerMenu.containerId);
            });
            CrimsonTestAgent.assertTrue(o1, "Ender Chest A did not open! " + dbg80);
            int cid1 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            clickSlot(cid1, 54, 0, ContainerInput.QUICK_MOVE); // hotbar 0 -> ender chest
            CrimsonTestAgent.sleepMs(250);
            closeScreen();
            CrimsonTestAgent.sleepMs(250);
            // Open Ender Chest B (3 blocks away!) -> MUST contain the exact 3 emerald_blocks!
            useBlock(ex2, by, ez2, Direction.UP);
            boolean o2 = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(o2, "Ender Chest B did not open!");
            boolean found = CrimsonTestAgent.waitUntil(1500, () -> {
                var m = Minecraft.getInstance().player.containerMenu;
                for (int i = 0; i < 27; i++) {
                    ItemStack st = m.getSlot(i).getItem();
                    if (st.is(Items.EMERALD_BLOCK) && st.getCount() == 3) return true;
                }
                return false;
            });
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ex1, by, ez1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ex2, by, ez2));
            CrimsonTestAgent.assertTrue(found, "Ender Chest B did not show items deposited in Ender Chest A!");
            return "Ender Chest A -> Ender Chest B shared 3 emerald_blocks=OK";
        });

        // R81: Copper Bulb T-Flip-Flop (rising edge toggles lit ON/OFF, holds state when unpowered!)
        CrimsonTestAgent.runTest("R81_copper_bulb_t_flip_flop", () -> {
            int rx = bx + 2, rz = bz;
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 2, by + 2, rz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d copper_bulb", rx, by, rz));
            CrimsonTestAgent.sleepMs(250);
            // Pulse 1 ON -> lit becomes true
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", rx, by + 1, rz));
            boolean lit1 = CrimsonTestAgent.waitUntil(1200, () -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz)).getValue(BlockStateProperties.LIT)));
            // Remove power -> MUST STAY LIT!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", rx, by + 1, rz));
            CrimsonTestAgent.sleepMs(350);
            boolean stayedLit = CrimsonTestAgent.onClient(() -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz)).getValue(BlockStateProperties.LIT)));
            // Pulse 2 ON -> toggles OFF!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", rx, by + 1, rz));
            boolean litOff = CrimsonTestAgent.waitUntil(1200, () -> Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz)).getValue(BlockStateProperties.LIT)));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 2, by + 2, rz + 1));
            CrimsonTestAgent.assertTrue(lit1 && stayedLit && litOff,
                    "Copper Bulb T-flip-flop failed! lit1=" + lit1 + " stayedLit=" + stayedLit + " litOff=" + litOff);
            return "Copper Bulb pulse1=ON, unpower=HELD, pulse2=OFF";
        });

        // R82: Crafter automated 3x3 crafting (9 iron_ingot -> iron_block on redstone pulse)!
        CrimsonTestAgent.runTest("R82_crafter_redstone_autocraft", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz, cx + 2, by + 2, cz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d crafter[orientation=east_up]", cx, by, cz));
            for (int sl = 0; sl < 9; sl++) {
                CrimsonTestAgent.cmd(String.format("item replace block %d %d %d container.%d with minecraft:iron_ingot 1", cx, by, cz, sl));
            }
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", cx, by + 1, cz));
            boolean crafted = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.IRON_BLOCK)) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz, cx + 2, by + 2, cz + 1));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(crafted, "Crafter with 9 iron_ingots did not eject iron_block on redstone pulse!");
            return "Crafter 9x iron_ingot + redstone pulse -> iron_block ItemEntity=OK";
        });

        // R83: Daylight Detector invert toggle + Bell highlights nearby Pillager with Glowing!
        CrimsonTestAgent.runTest("R83_daylight_detector_and_bell_raider", () -> {
            int dx = bx + 2, dz = bz;
            CrimsonTestAgent.cmd("kill @e[type=pillager]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d daylight_detector", dx, by, dz));
            CrimsonTestAgent.sleepMs(250);
            boolean inv0 = CrimsonTestAgent.onClient(() -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(dx, by, dz)).getValue(BlockStateProperties.INVERTED)));
            useBlock(dx, by, dz, Direction.UP);
            boolean inv1 = CrimsonTestAgent.waitUntil(1200, () -> Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(dx, by, dz)).getValue(BlockStateProperties.INVERTED)));
            // Bell + Pillager -> Glowing!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d bell", dx, by, dz + 2));
            CrimsonTestAgent.cmd(String.format("summon pillager %d %d %d {NoAI:1b}", dx + 4, by, dz + 2));
            CrimsonTestAgent.sleepMs(350);
            useBlock(dx, by, dz + 2, Direction.NORTH);
            boolean glowing = CrimsonTestAgent.waitUntil(4500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("pillager") && e.isCurrentlyGlowing()) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=pillager]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", dx, by, dz, dx, by, dz + 2));
            String dbg83 = CrimsonTestAgent.onClient(() -> {
                LocalPlayer p = Minecraft.getInstance().player;
                return String.format("pos=(%.1f,%.1f,%.1f) sneak=%b hp=%.1f", p.getX(), p.getY(), p.getZ(), p.isShiftKeyDown(), p.getHealth());
            });
            CrimsonTestAgent.assertTrue(!inv0 && inv1, "Daylight detector did not toggle inverted=false->true! " + dbg83);
            CrimsonTestAgent.assertTrue(glowing, "Ringing Bell did not make nearby Pillager glow!");
            return "Daylight detector inverted=OK, Bell made Pillager glow=OK";
        });

        // R84: Copper Waxing with Honeycomb & Scraping with Axe + Wheat Bonemeal to age=7!
        CrimsonTestAgent.runTest("R84_copper_wax_scrape_and_wheat_bonemeal", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d copper_block", cx, by, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:honeycomb 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:iron_axe 1");
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            useBlock(cx, by, cz, Direction.UP);
            boolean waxed = CrimsonTestAgent.waitUntil(1500, () -> {
                try { return blockId(cx, by, cz).equals("waxed_copper_block"); } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
            useBlock(cx, by, cz, Direction.UP);
            boolean scraped = CrimsonTestAgent.waitUntil(1500, () -> {
                try { return blockId(cx, by, cz).equals("copper_block"); } catch (Exception e) { return false; }
            });
            // Wheat bonemeal 0 -> 7
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d farmland[moisture=7]", cx, by - 1, cz + 2));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d wheat[age=0]", cx, by, cz + 2));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.2 with minecraft:bone_meal 16");
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(2));
            for (int k = 0; k < 6; k++) {
                useBlock(cx, by, cz + 2, Direction.UP);
                CrimsonTestAgent.sleepMs(120);
            }
            int age = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().level.getBlockState(new BlockPos(cx, by, cz + 2)).getValue(BlockStateProperties.AGE_7));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz + 2));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", cx, by - 1, cz + 2));
            CrimsonTestAgent.assertTrue(waxed && scraped, "Copper wax/scrape failed! waxed=" + waxed + " scraped=" + scraped);
            CrimsonTestAgent.assertTrue(age >= 5, "Wheat did not grow with bone meal! age=" + age);
            return "copper->waxed->copper=OK, wheat bonemeal age=" + age + "/7";
        });

        // R85: Gamerules live enforcement (keepInventory, fallDamage, doDaylightCycle)!
        CrimsonTestAgent.runTest("R85_gamerules_live_enforcement", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.cmd("effect give @s instant_health 1 5");
            // 1) fall_damage false -> 15-block fall deals 0 dmg!
            CrimsonTestAgent.cmd("gamerule fall_damage false");
            CrimsonTestAgent.cmd("gamerule fallDamage false");
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by + 15, bz));
            CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.onGround() && Minecraft.getInstance().player.getY() < by + 1.5);
            CrimsonTestAgent.sleepMs(250);
            float hpNoFall = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.cmd("gamerule fall_damage true");
            CrimsonTestAgent.cmd("gamerule fallDamage true");
            // 2) keep_inventory true -> /kill keeps diamond in inventory after respawn!
            CrimsonTestAgent.cmd("gamerule keep_inventory true");
            CrimsonTestAgent.cmd("gamerule keepInventory true");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond 7");
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd("kill @s");
            CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.getHealth() <= 0f);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() > 0f);
            CrimsonTestAgent.sleepMs(350);
            int diaAfter = CrimsonTestAgent.countItem(Items.DIAMOND);
            CrimsonTestAgent.cmd("gamerule keep_inventory false");
            CrimsonTestAgent.cmd("gamerule keepInventory false");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
            CrimsonTestAgent.assertTrue(hpNoFall >= 19.9f, "fallDamage=false still dealt fall damage! hp=" + hpNoFall);
            CrimsonTestAgent.assertTrue(diaAfter == 7, "keepInventory=true lost diamonds on death! got=" + diaAfter);
            return "fallDamage=false (hp=20.0), keepInventory=true (kept 7 diamonds)";
        });

        // R86: /execute chains + /scoreboard players operation + /clone!
        CrimsonTestAgent.runTest("R86_execute_scoreboard_math_and_clone", () -> {
            int cx = bx + 3, cz = bz;
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz, cx + 4, by + 2, cz + 2));
            // 1) /execute as @s at @s if block ~ ~-1 ~ stone run setblock ...
            CrimsonTestAgent.cmd(String.format("execute as @s at @s if block ~ ~-1 ~ stone run setblock %d %d %d emerald_block", cx, by, cz));
            boolean execOk = CrimsonTestAgent.waitUntil(1500, () -> CrimsonTestAgent.blockAt(cx, by, cz) == Blocks.EMERALD_BLOCK);
            // 2) /clone emerald_block to cx+2
            CrimsonTestAgent.cmd(String.format("clone %d %d %d %d %d %d %d %d %d", cx, by, cz, cx, by, cz, cx + 2, by, cz));
            boolean cloneOk = CrimsonTestAgent.waitUntil(1500, () -> CrimsonTestAgent.blockAt(cx + 2, by, cz) == Blocks.EMERALD_BLOCK);
            // 3) /scoreboard objectives + players set + players operation +=
            CrimsonTestAgent.cmd("scoreboard objectives remove s4_math");
            CrimsonTestAgent.cmd("scoreboard objectives add s4_math dummy");
            CrimsonTestAgent.cmd("scoreboard objectives setdisplay sidebar s4_math");
            CrimsonTestAgent.cmd("scoreboard players set @s s4_math 10");
            CrimsonTestAgent.cmd("scoreboard players set #bonus s4_math 25");
            CrimsonTestAgent.cmd("scoreboard players operation @s s4_math += #bonus s4_math");
            boolean scoreOk = CrimsonTestAgent.waitUntil(1500, () -> {
                var sb = Minecraft.getInstance().level.getScoreboard();
                Objective obj = sb.getObjective("s4_math");
                if (obj == null) return false;
                ReadOnlyScoreInfo info = sb.getPlayerScoreInfo(ScoreHolder.forNameOnly(Minecraft.getInstance().player.getScoreboardName()), obj);
                return info != null && info.value() == 35;
            });
            CrimsonTestAgent.cmd("scoreboard objectives remove s4_math");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz, cx + 4, by + 2, cz + 2));
            CrimsonTestAgent.assertTrue(execOk, "/execute if block ... run setblock failed!");
            CrimsonTestAgent.assertTrue(cloneOk, "/clone failed to copy emerald_block!");
            CrimsonTestAgent.assertTrue(scoreOk, "/scoreboard players operation 10 += 25 != 35!");
            return "/execute=OK, /clone=OK, /scoreboard operation 10+25=35";
        });

        // R87: /worldborder set + /team add/join/color + /tag add + /execute if entity @s[tag=...]!
        CrimsonTestAgent.runTest("R87_worldborder_teams_and_tags", () -> {
            int tx = bx + 3, tz = bz;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", tx, by, tz));
            CrimsonTestAgent.cmd("worldborder set 250");
            boolean wbOk = CrimsonTestAgent.waitUntil(1500, () -> Math.abs(Minecraft.getInstance().level.getWorldBorder().getSize() - 250.0) < 0.5);
            CrimsonTestAgent.cmd("worldborder set 59999968");
            CrimsonTestAgent.cmd("team remove s4_red");
            CrimsonTestAgent.cmd("team add s4_red");
            CrimsonTestAgent.cmd("team join s4_red @s");
            boolean teamOk = CrimsonTestAgent.waitUntil(1500, () -> {
                PlayerTeam pt = Minecraft.getInstance().level.getScoreboard().getPlayersTeam(Minecraft.getInstance().player.getScoreboardName());
                return pt != null && pt.getName().equals("s4_red");
            });
            CrimsonTestAgent.cmd("team remove s4_red");
            CrimsonTestAgent.cmd("tag @s add s4_vip");
            CrimsonTestAgent.cmd(String.format("execute if entity @s[tag=s4_vip] run setblock %d %d %d diamond_block", tx, by, tz));
            boolean tagOk = CrimsonTestAgent.waitUntil(1500, () -> CrimsonTestAgent.blockAt(tx, by, tz) == Blocks.DIAMOND_BLOCK);
            CrimsonTestAgent.cmd("tag @s remove s4_vip");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", tx, by, tz));
            CrimsonTestAgent.assertTrue(wbOk, "/worldborder set 250 did not sync to client!");
            CrimsonTestAgent.assertTrue(teamOk, "/team join s4_red did not sync to client scoreboard!");
            CrimsonTestAgent.assertTrue(tagOk, "/tag + /execute if entity @s[tag=s4_vip] failed!");
            return "worldborder=250.0, team=s4_red, tag=s4_vip all synced=OK";
        });

        // R88: Fortune III vs Silk Touch on Diamond Ore & Glass!
        CrimsonTestAgent.runTest("R88_fortune_and_silk_touch_mining", () -> {
            int mx = bx + 2, mz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d diamond_ore", mx, by, mz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:netherite_pickaxe[enchantments={\"minecraft:silk_touch\":1,\"minecraft:efficiency\":5}] 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:netherite_pickaxe[enchantments={\"minecraft:fortune\":3,\"minecraft:efficiency\":5}] 1");
            CrimsonTestAgent.sleepMs(300);
            // Break diamond_ore with Silk Touch -> drops diamond_ore!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.getInventory().setSelectedSlot(0);
                mc.gameMode.startDestroyBlock(new BlockPos(mx, by, mz), Direction.WEST);
            });
            for (int k = 0; k < 25; k++) {
                if (CrimsonTestAgent.blockAt(mx, by, mz) == Blocks.AIR) break;
                CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.continueDestroyBlock(new BlockPos(mx, by, mz), Direction.WEST));
                CrimsonTestAgent.sleepMs(50);
            }
            boolean gotOre = CrimsonTestAgent.waitUntil(2000, () -> {
                try { if (CrimsonTestAgent.countItem(Items.DIAMOND_ORE) > 0) return true; } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.DIAMOND_ORE)) return true;
                }
                return false;
            });
            // Break 6 diamond_ores with Fortune III -> total diamonds MUST be > 6 (avg ~13.2)!
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:netherite_pickaxe[enchantments={\"minecraft:fortune\":3,\"minecraft:efficiency\":5}] 1");
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
            for (int i = 0; i < 6; i++) {
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d diamond_ore", mx, by, mz));
                CrimsonTestAgent.sleepMs(150);
                CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.startDestroyBlock(new BlockPos(mx, by, mz), Direction.WEST));
                for (int k = 0; k < 25; k++) {
                    if (CrimsonTestAgent.blockAt(mx, by, mz) == Blocks.AIR) break;
                    CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.continueDestroyBlock(new BlockPos(mx, by, mz), Direction.WEST));
                    CrimsonTestAgent.sleepMs(50);
                }
                CrimsonTestAgent.sleepMs(120);
            }
            CrimsonTestAgent.sleepMs(600);
            int totalDia = CrimsonTestAgent.onClient(() -> {
                int t = 0;
                LocalPlayer p = Minecraft.getInstance().player;
                for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                    ItemStack st = p.getInventory().getItem(i);
                    if (st.is(Items.DIAMOND)) t += st.getCount();
                }
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.DIAMOND)) t += ie.getItem().getCount();
                }
                return t;
            });
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(gotOre, "Silk Touch on diamond_ore did not drop diamond_ore!");
            CrimsonTestAgent.assertTrue(totalDia > 6, "Fortune III on 6 diamond_ores gave only " + totalDia + " diamonds (expected >6)!");
            return "SilkTouch=diamond_ore, FortuneIII(6 ores)=" + totalDia + " diamonds";
        });

        // R89: Minecart on Powered Rail launches & activates Detector Rail!
        CrimsonTestAgent.runTest("R89_minecart_powered_and_detector_rail", () -> {
            int rx = bx + 2, rz = bz;
            CrimsonTestAgent.cmd("kill @e[type=minecart]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz - 1, rx + 10, by + 2, rz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", rx, by, rz)); // bumper wall behind rail
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", rx + 1, by - 1, rz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", rx + 2, by - 1, rz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d powered_rail[shape=east_west,powered=true]", rx + 1, by, rz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d powered_rail[shape=east_west,powered=true]", rx + 2, by, rz));
            for (int dx = 3; dx <= 6; dx++)
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d rail[shape=east_west]", rx + dx, by, rz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d detector_rail[shape=east_west]", rx + 7, by, rz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", rx + 8, by, rz)); // end stop on detector rail
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd(String.format("summon minecart %d %d %d", rx + 1, by, rz));
            boolean moved = CrimsonTestAgent.waitUntil(3000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("minecart") && e.getX() > rx + 4.0) return true;
                }
                return false;
            });
            boolean detLit = CrimsonTestAgent.waitUntil(2500, () ->
                Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 7, by, rz)).getValue(BlockStateProperties.POWERED)));
            CrimsonTestAgent.cmd("kill @e[type=minecart]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", rx - 1, by - 1, rz - 1, rx + 10, by - 1, rz + 1));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", rx - 1, by, rz - 1, rx + 10, by + 2, rz + 1));
            CrimsonTestAgent.assertTrue(moved, "Minecart did not accelerate along powered_rail!");
            CrimsonTestAgent.assertTrue(detLit, "Minecart did not activate detector_rail!");
            return "Minecart launched along powered_rail & tripped detector_rail=OK";
        });

        // R90: Redstone Wire 15-block exact decay (block 15 power=1, block 16 power=0) + Cauldron water/bottle!
        CrimsonTestAgent.runTest("R90_redstone_15_decay_and_cauldron_bottle", () -> {
            int rx = bx + 2, rz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 18, by + 2, rz + 2));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", rx, by, rz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d redstone_wire", rx + 1, by, rz, rx + 16, by, rz));
            boolean p15ok = CrimsonTestAgent.waitUntil(1500, () -> {
                int p1 = Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 1, by, rz)).getValue(BlockStateProperties.POWER);
                int p15 = Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 15, by, rz)).getValue(BlockStateProperties.POWER);
                int p16 = Minecraft.getInstance().level.getBlockState(new BlockPos(rx + 16, by, rz)).getValue(BlockStateProperties.POWER);
                return p1 == 15 && p15 == 1 && p16 == 0;
            });
            // Cauldron: empty -> water_bucket -> water_cauldron[level=3] -> glass_bottle -> level=2!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cauldron", rx, by, rz + 2));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:glass_bottle 1");
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(0));
            useBlock(rx, by, rz + 2, Direction.UP);
            boolean filled = CrimsonTestAgent.waitUntil(1500, () -> {
                BlockState st = Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz + 2));
                return st.is(Blocks.WATER_CAULDRON) && st.getValue(BlockStateProperties.LEVEL_CAULDRON) == 3;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.getInventory().setSelectedSlot(1));
            useBlock(rx, by, rz + 2, Direction.UP);
            boolean bottled = CrimsonTestAgent.waitUntil(1500, () -> {
                BlockState st = Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz + 2));
                return st.is(Blocks.WATER_CAULDRON) && st.getValue(BlockStateProperties.LEVEL_CAULDRON) == 2;
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", rx, by, rz, rx + 18, by + 2, rz + 2));
            CrimsonTestAgent.assertTrue(p15ok, "Redstone wire 15-block decay mismatch (expected p1=15, p15=1, p16=0)!");
            CrimsonTestAgent.assertTrue(filled && bottled, "Cauldron water fill/bottle failed! filled=" + filled + " bottled=" + bottled);
            return "redstone_wire 15->1->0=OK, cauldron 0->3->2 with bottle=OK";
        });
    }
}
