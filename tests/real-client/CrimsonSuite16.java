import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.alchemy.PotionContents;
import net.minecraft.world.item.alchemy.Potions;
import net.minecraft.world.item.component.BundleContents;
import net.minecraft.world.item.component.DyedItemColor;
import net.minecraft.world.item.component.ItemContainerContents;
import net.minecraft.world.item.enchantment.Enchantments;
import net.minecraft.world.item.enchantment.ItemEnchantments;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 16 (R276-R290): Bucket A — Full Recursive Nested Item Components inside Shulker Boxes & Bundles!
 * Enchantments, custom names, damage/durability, unbreakable, potions, dyed leather armor, lore,
 * AND nested Bundles inside Shulker Boxes — across wire, break-pack, place-restore, chest transfer,
 * in-inventory bundle pack/pop, and weight caps!
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite16 {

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
        CrimsonTestAgent.sleepMs(150);
    }

    private static void breakBlockInstant(int x, int y, int z) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            BlockPos bp = new BlockPos(x, y, z);
            mc.gameMode.startDestroyBlock(bp, Direction.UP);
        });
        CrimsonTestAgent.sleepMs(180);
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

    private static List<ItemStack> bundleList(ItemStack st) {
        List<ItemStack> out = new ArrayList<>();
        BundleContents bc = st.get(DataComponents.BUNDLE_CONTENTS);
        if (bc == null) return out;
        bc.itemCopies().forEach(out::add);
        return out;
    }

    private static List<ItemStack> containerList(ItemStack st) {
        List<ItemStack> out = new ArrayList<>();
        ItemContainerContents cc = st.get(DataComponents.CONTAINER);
        if (cc == null) return out;
        cc.nonEmptyItemCopyStream().forEach(out::add);
        return out;
    }

    private static int enchLevel(ItemStack st, net.minecraft.resources.ResourceKey<net.minecraft.world.item.enchantment.Enchantment> key) {
        ItemEnchantments ie = st.get(DataComponents.ENCHANTMENTS);
        if (ie == null) return 0;
        for (var e : ie.entrySet()) {
            if (e.getKey().is(key)) return e.getIntValue();
        }
        return 0;
    }

    private static boolean hasCustomName(ItemStack st, String expected) {
        var cn = st.get(DataComponents.CUSTOM_NAME);
        return cn != null && cn.getString().equals(expected);
    }

    private static void resetArena(int ax, int by, int az) throws Exception {
        CrimsonTestAgent.sleepMs(120);
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            if (mc.player != null) mc.player.closeContainer();
        });
        CrimsonTestAgent.cmd("gamemode creative @p");
        CrimsonTestAgent.cmd("effect clear @p");
        CrimsonTestAgent.cmd("clear @p");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd("time set 2000");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 6, by, az - 6, ax + 10, by + 8, az + 10));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 6, by - 1, az - 6, ax + 10, by - 1, az + 10));
        CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 2.5));
        CrimsonTestAgent.sleepMs(250);
    }

    public static void run(int bx, int by, int bz) throws Exception {
        int ax = bx + 20;
        int az = bz + 20;
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");

        // R276: /give Shulker Box containing enchanted + custom-named Netherite Sword -> wire sync preserves BOTH!
        CrimsonTestAgent.runTest("R276_GiveShulkerEnchantedNamedSwordWire", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p red_shulker_box[container=[{slot:0,item:{id:\"minecraft:netherite_sword\",count:1,components:{\"minecraft:custom_name\":\"Excalibur\",\"minecraft:enchantments\":{\"minecraft:sharpness\":5,\"minecraft:unbreaking\":3}}}}]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                ItemStack sh = Minecraft.getInstance().player.getInventory().getItem(0);
                List<ItemStack> items = containerList(sh);
                if (items.size() != 1) return false;
                ItemStack sw = items.get(0);
                return sw.is(Items.NETHERITE_SWORD)
                    && hasCustomName(sw, "Excalibur")
                    && enchLevel(sw, Enchantments.SHARPNESS) == 5
                    && enchLevel(sw, Enchantments.UNBREAKING) == 3;
            });
            CrimsonTestAgent.assertTrue(ok, "Shulker item did not preserve nested sword name + Sharpness V + Unbreaking III");
            return "shulker wire preserved Excalibur + Sharpness V + Unbreaking III=OK";
        });

        // R277: Place Shulker from /give -> open -> nested enchanted+named sword intact inside opened Shulker menu!
        CrimsonTestAgent.runTest("R277_PlaceRichShulkerOpensWithEnchants", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p blue_shulker_box[container=[{slot:4,item:{id:\"minecraft:diamond_pickaxe\",count:1,components:{\"minecraft:custom_name\":\"WorldEater\",\"minecraft:enchantments\":{\"minecraft:efficiency\":5,\"minecraft:fortune\":3},\"minecraft:damage\":42}}}]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> containerList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 1);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.DYED_SHULKER_BOX.blue());
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                ItemStack pk = m.getSlot(4).getItem();
                return pk.is(Items.DIAMOND_PICKAXE)
                    && hasCustomName(pk, "WorldEater")
                    && enchLevel(pk, Enchantments.EFFICIENCY) == 5
                    && enchLevel(pk, Enchantments.FORTUNE) == 3
                    && pk.getDamageValue() == 42;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Placed Shulker lost nested pickaxe enchants/name/damage");
            return "placed shulker restored WorldEater Eff5/Fort3/dmg=42=OK";
        });

        // R278: Break Shulker containing enchanted+named items -> pick up -> re-place -> ALL components survive full cycle!
        CrimsonTestAgent.runTest("R278_BreakPickupReplaceRichShulkerRoundTrip", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format(
                "setblock %d %d %d lime_shulker_box{Items:[{Slot:2b,id:\"minecraft:netherite_sword\",count:1,components:{\"minecraft:custom_name\":\"Nightblade\",\"minecraft:enchantments\":{\"minecraft:sharpness\":5},\"minecraft:unbreakable\":{}}},{Slot:14b,id:\"minecraft:leather_chestplate\",count:1,components:{\"minecraft:dyed_color\":16711680}}]}",
                ax, by, az
            ));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p haste 20 50");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:netherite_pickaxe 1");
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 1.2));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            breakBlockInstant(ax, by, az);
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az + 0.5));
            boolean picked = CrimsonTestAgent.waitUntil(4000, () -> countInv(Items.DYED_SHULKER_BOX.lime()) >= 1);
            CrimsonTestAgent.assertTrue(picked, "Did not pick up broken lime_shulker_box");
            int shSlot = CrimsonTestAgent.onClient(() -> {
                for (int i = 0; i < 9; i++) {
                    if (Minecraft.getInstance().player.getInventory().getItem(i).is(Items.DYED_SHULKER_BOX.lime())) return i;
                }
                return -1;
            });
            CrimsonTestAgent.assertTrue(shSlot >= 0, "Shulker not in hotbar");
            selectSlot(shSlot);
            useBlock(ax + 2, by - 1, az, Direction.UP);
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax + 2, by, az).getBlock() == Blocks.DYED_SHULKER_BOX.lime());
            useBlock(ax + 2, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                ItemStack sw = m.getSlot(2).getItem();
                ItemStack ch = m.getSlot(14).getItem();
                DyedItemColor dc = ch.get(DataComponents.DYED_COLOR);
                return sw.is(Items.NETHERITE_SWORD)
                    && hasCustomName(sw, "Nightblade")
                    && enchLevel(sw, Enchantments.SHARPNESS) == 5
                    && sw.has(DataComponents.UNBREAKABLE)
                    && ch.is(Items.LEATHER_CHESTPLATE)
                    && dc != null && dc.rgb() == 16711680;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Re-placed Shulker lost Nightblade enchants/unbreakable or dyed leather color");
            return "shulker break->pickup->replace preserved Nightblade + dyed leather=OK";
        });

        // R279: Shulker Box containing Potion of Strength preserves PotionContents!
        CrimsonTestAgent.runTest("R279_ShulkerPreservesPotionContents", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p yellow_shulker_box[container=[{slot:0,item:{id:\"minecraft:potion\",count:1,components:{\"minecraft:potion_contents\":{\"potion\":\"minecraft:strength\"}}}}]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<ItemStack> items = containerList(Minecraft.getInstance().player.getInventory().getItem(0));
                if (items.size() != 1) return false;
                PotionContents pc = items.get(0).get(DataComponents.POTION_CONTENTS);
                return pc != null && pc.is(Potions.STRENGTH);
            });
            CrimsonTestAgent.assertTrue(ok, "Shulker lost nested PotionContents (strength)");
            return "shulker preserved nested Potion of Strength=OK";
        });

        // R280: /give Bundle containing custom-named diamonds & enchanted item -> wire sync preserves components!
        CrimsonTestAgent.runTest("R280_GiveBundleWithNamedAndEnchantedItems", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:diamond\",count:3,components:{\"minecraft:custom_name\":\"StarGem\"}},{id:\"minecraft:emerald\",count:2,components:{\"minecraft:custom_name\":\"Jade\"}}]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<ItemStack> items = bundleList(Minecraft.getInstance().player.getInventory().getItem(0));
                if (items.size() != 2) return false;
                return items.get(0).is(Items.DIAMOND) && hasCustomName(items.get(0), "StarGem")
                    && items.get(1).is(Items.EMERALD) && hasCustomName(items.get(1), "Jade");
            });
            CrimsonTestAgent.assertTrue(ok, "Bundle did not preserve custom names on inner items");
            return "bundle wire preserved StarGem & Jade custom names=OK";
        });

        // R281: In-inventory pack Enchanted+Renamed Sword into Bundle -> pop it back out -> 100% intact!
        CrimsonTestAgent.runTest("R281_BundlePackAndPopEnchantedNamedSword", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bundle 1");
            CrimsonTestAgent.cmd("give @p diamond_sword[custom_name=\"Frostbite\",enchantments={sharpness:4,fire_aspect:2},damage=15] 1");
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getInventory().getItem(1).is(Items.DIAMOND_SWORD));
            // Pack sword (slot 37) into bundle (slot 36)
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
            });
            boolean insideOk = CrimsonTestAgent.waitUntil(3000, () -> {
                List<ItemStack> bl = bundleList(Minecraft.getInstance().player.getInventory().getItem(0));
                if (bl.size() != 1) return false;
                ItemStack sw = bl.get(0);
                return sw.is(Items.DIAMOND_SWORD) && hasCustomName(sw, "Frostbite")
                    && enchLevel(sw, Enchantments.SHARPNESS) == 4 && enchLevel(sw, Enchantments.FIRE_ASPECT) == 2
                    && sw.getDamageValue() == 15;
            });
            CrimsonTestAgent.assertTrue(insideOk, "Sword lost components when packed into Bundle");
            // Right-click bundle (slot 36) to pop sword -> place into slot 37!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 36, 1, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
            });
            boolean poppedOk = CrimsonTestAgent.waitUntil(3000, () -> {
                ItemStack sw = Minecraft.getInstance().player.getInventory().getItem(1);
                return sw.is(Items.DIAMOND_SWORD) && hasCustomName(sw, "Frostbite")
                    && enchLevel(sw, Enchantments.SHARPNESS) == 4 && enchLevel(sw, Enchantments.FIRE_ASPECT) == 2
                    && sw.getDamageValue() == 15;
            });
            CrimsonTestAgent.assertTrue(poppedOk, "Sword lost components after popping back out of Bundle");
            return "bundle pack->pop preserved Frostbite Sharp4/FA2/dmg=15=OK";
        });

        // R282: Unstackable item (Sword) occupies full 64/64 Bundle weight -> rejects extra items!
        CrimsonTestAgent.runTest("R282_BundleUnstackableItemFills64Weight", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bundle 1");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:iron_sword 1");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.2 with minecraft:diamond 5");
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getInventory().getItem(2).is(Items.DIAMOND));
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 38, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 38, 0, ContainerInput.PICKUP, mc.player);
            });
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<ItemStack> bl = bundleList(Minecraft.getInstance().player.getInventory().getItem(0));
                ItemStack rem = Minecraft.getInstance().player.getInventory().getItem(2);
                return bl.size() == 1 && bl.get(0).is(Items.IRON_SWORD) && rem.is(Items.DIAMOND) && rem.getCount() == 5;
            });
            CrimsonTestAgent.assertTrue(ok, "Bundle allowed adding diamonds after unstackable sword filled 64/64 weight");
            return "iron_sword filled 64/64 bundle weight & rejected diamonds=OK";
        });

        // R283: 16-stackable item (Ender Pearl) has weight 4 each -> 16 pearls fill 64/64 Bundle!
        CrimsonTestAgent.runTest("R283_BundleSixteenStackItemWeight4", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bundle 1");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:ender_pearl 16");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.2 with minecraft:diamond 4");
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getInventory().getItem(1).getCount() == 16);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 38, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 38, 0, ContainerInput.PICKUP, mc.player);
            });
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<ItemStack> bl = bundleList(Minecraft.getInstance().player.getInventory().getItem(0));
                ItemStack rem = Minecraft.getInstance().player.getInventory().getItem(2);
                return bl.size() == 1 && bl.get(0).is(Items.ENDER_PEARL) && bl.get(0).getCount() == 16
                    && rem.is(Items.DIAMOND) && rem.getCount() == 4;
            });
            CrimsonTestAgent.assertTrue(ok, "16 ender pearls did not fill 64/64 bundle weight");
            return "16 ender_pearls (weight 4x16=64) filled bundle & rejected diamonds=OK";
        });

        // R284: Right-click Bundle in air drops top enchanted item into world (Vanilla drop-in-front!) with all enchants intact!
        CrimsonTestAgent.runTest("R284_BundleUseInAirDropsRichItem", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:golden_pickaxe\",count:1,components:{\"minecraft:custom_name\":\"Goldie\",\"minecraft:enchantments\":{\"minecraft:efficiency\":3}}}]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> bundleList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 1);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                mc.options.keyUse.setDown(true);
            });
            CrimsonTestAgent.sleepMs(650);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                if (bundleList(Minecraft.getInstance().player.getInventory().getItem(0)).size() != 0) return false;
                var p = Minecraft.getInstance().player;
                AABB box = new AABB(p.getX() - 6, p.getY() - 3, p.getZ() - 6, p.getX() + 6, p.getY() + 4, p.getZ() + 6);
                for (Entity e : Minecraft.getInstance().level.getEntities(null, box)) {
                    if (e instanceof ItemEntity ie) {
                        ItemStack it = ie.getItem();
                        if (it.is(Items.GOLDEN_PICKAXE) && hasCustomName(it, "Goldie") && enchLevel(it, Enchantments.EFFICIENCY) == 3) return true;
                    }
                }
                for (int i = 1; i < 36; i++) {
                    ItemStack it = p.getInventory().getItem(i);
                    if (it.is(Items.GOLDEN_PICKAXE) && hasCustomName(it, "Goldie") && enchLevel(it, Enchantments.EFFICIENCY) == 3) return true;
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Right-clicking Bundle in air did not drop Goldie with Efficiency III");
            return "right-click bundle dropped Goldie Eff3 intact=OK";
        });

        // R285: Recursive! Bundle containing Named Diamonds stored INSIDE a Shulker Box -> break -> place -> intact!
        CrimsonTestAgent.runTest("R285_RecursiveBundleInsideShulkerBox", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p haste 20 50");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d shulker_box", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:netherite_pickaxe 1");
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:diamond\",count:4,components:{\"minecraft:custom_name\":\"DeepGem\"}}]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> bundleList(Minecraft.getInstance().player.getInventory().getItem(1)).size() == 1);
            // Open shulker, move bundle from hotbar slot 1 (slot 55) into shulker slot 0
            useBlock(ax, by, az, Direction.NORTH);
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 55, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
            });
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.sleepMs(200);
            // Break shulker -> pick up -> verify nested bundle inside shulker item!
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 1.2));
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            breakBlockInstant(ax, by, az);
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az + 0.5));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                for (int i = 0; i < 36; i++) {
                    ItemStack sh = Minecraft.getInstance().player.getInventory().getItem(i);
                    if (sh.is(Items.SHULKER_BOX)) {
                        List<ItemStack> shItems = containerList(sh);
                        if (shItems.size() == 1 && shItems.get(0).is(Items.BUNDLE)) {
                            List<ItemStack> bItems = bundleList(shItems.get(0));
                            if (bItems.size() == 1 && bItems.get(0).is(Items.DIAMOND) && hasCustomName(bItems.get(0), "DeepGem")) {
                                return true;
                            }
                        }
                    }
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Recursive Bundle(DeepGem) inside broken Shulker Box did not survive!");
            return "recursive Shulker->Bundle->DeepGem(dia x4) wire+break=OK";
        });

        // R286: Rich Shulker Box stored inside Chest keeps nested enchantments & names!
        CrimsonTestAgent.runTest("R286_RichShulkerInsideChestPreservesInnerEnchants", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d chest", ax, by, az));
            CrimsonTestAgent.cmd("give @p purple_shulker_box[container=[{slot:0,item:{id:\"minecraft:bow\",count:1,components:{\"minecraft:custom_name\":\"SkyPiercer\",\"minecraft:enchantments\":{\"minecraft:power\":5,\"minecraft:infinity\":1}}}}]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> containerList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 1);
            useBlock(ax, by, az, Direction.NORTH);
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 54, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
            });
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.sleepMs(200);
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                List<ItemStack> items = containerList(m.getSlot(0).getItem());
                if (items.size() != 1) return false;
                ItemStack bow = items.get(0);
                return bow.is(Items.BOW) && hasCustomName(bow, "SkyPiercer")
                    && enchLevel(bow, Enchantments.POWER) == 5 && enchLevel(bow, Enchantments.INFINITY) == 1;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Rich Shulker inside chest lost nested SkyPiercer Power V / Infinity");
            return "chest->purple_shulker->SkyPiercer Power5/Inf1=OK";
        });

        // R287: Two Shulker Boxes with DIFFERENT enchanted swords never collide in nested pool!
        CrimsonTestAgent.runTest("R287_TwoRichShulkersIndependentNestedPools", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p red_shulker_box[container=[{slot:0,item:{id:\"minecraft:diamond_sword\",count:1,components:{\"minecraft:custom_name\":\"Alpha\",\"minecraft:enchantments\":{\"minecraft:sharpness\":5}}}}]] 1");
            CrimsonTestAgent.cmd("give @p blue_shulker_box[container=[{slot:0,item:{id:\"minecraft:diamond_sword\",count:1,components:{\"minecraft:custom_name\":\"Omega\",\"minecraft:enchantments\":{\"minecraft:smite\":5}}}}]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<ItemStack> r = containerList(Minecraft.getInstance().player.getInventory().getItem(0));
                List<ItemStack> b = containerList(Minecraft.getInstance().player.getInventory().getItem(1));
                if (r.size() != 1 || b.size() != 1) return false;
                return hasCustomName(r.get(0), "Alpha") && enchLevel(r.get(0), Enchantments.SHARPNESS) == 5
                    && hasCustomName(b.get(0), "Omega") && enchLevel(b.get(0), Enchantments.SMITE) == 5;
            });
            CrimsonTestAgent.assertTrue(ok, "Two rich shulkers collided or lost components");
            return "red(Alpha Sharp5) & blue(Omega Smite5) shulkers independent=OK";
        });

        // R288: Two named stacks in same Bundle never merge when names differ!
        CrimsonTestAgent.runTest("R288_BundleDistinctNamedStacksStaySeparate", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bundle 1");
            CrimsonTestAgent.cmd("give @p diamond[custom_name=\"Ruby\"] 2");
            CrimsonTestAgent.cmd("give @p diamond[custom_name=\"Sapphire\"] 3");
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getInventory().getItem(2).is(Items.DIAMOND));
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 38, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
            });
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<ItemStack> bl = bundleList(Minecraft.getInstance().player.getInventory().getItem(0));
                if (bl.size() != 2) return false;
                boolean hasR = false, hasS = false;
                for (ItemStack it : bl) {
                    if (hasCustomName(it, "Ruby") && it.getCount() == 2) hasR = true;
                    if (hasCustomName(it, "Sapphire") && it.getCount() == 3) hasS = true;
                }
                return hasR && hasS;
            });
            CrimsonTestAgent.assertTrue(ok, "Bundle merged differently named diamonds or lost names");
            return "bundle kept Ruby(x2) & Sapphire(x3) separate=OK";
        });

        // R289: /setblock chest with enchanted+named item inside Items -> open chest verifies components!
        CrimsonTestAgent.runTest("R289_SetblockChestWithRichEnchantedItem", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format(
                "setblock %d %d %d chest{Items:[{Slot:13b,id:\"minecraft:trident\",count:1,components:{\"minecraft:custom_name\":\"Poseidon\",\"minecraft:enchantments\":{\"minecraft:loyalty\":3,\"minecraft:impaling\":5}}}]}",
                ax, by, az
            ));
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.CHEST);
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                ItemStack tr = m.getSlot(13).getItem();
                return tr.is(Items.TRIDENT) && hasCustomName(tr, "Poseidon")
                    && enchLevel(tr, Enchantments.LOYALTY) == 3 && enchLevel(tr, Enchantments.IMPALING) == 5;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Setblock chest did not preserve nested Trident enchants/name");
            return "setblock chest restored Poseidon Loyalty3/Impaling5=OK";
        });

        // R290: Shulker Box with 4 distinct rich items across slots 0, 8, 17, 26 -> place & verify all 4!
        CrimsonTestAgent.runTest("R290_ShulkerFourRichItemsAcrossSlots", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p shulker_box[container=["
                + "{slot:0,item:{id:\"minecraft:diamond_helmet\",count:1,components:{\"minecraft:enchantments\":{\"minecraft:protection\":4}}}},"
                + "{slot:8,item:{id:\"minecraft:diamond_chestplate\",count:1,components:{\"minecraft:enchantments\":{\"minecraft:thorns\":3}}}},"
                + "{slot:17,item:{id:\"minecraft:diamond_leggings\",count:1,components:{\"minecraft:enchantments\":{\"minecraft:swift_sneak\":3}}}},"
                + "{slot:26,item:{id:\"minecraft:diamond_boots\",count:1,components:{\"minecraft:enchantments\":{\"minecraft:feather_falling\":4}}}}"
                + "]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> containerList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 4);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.SHULKER_BOX);
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                return enchLevel(m.getSlot(0).getItem(), Enchantments.PROTECTION) == 4
                    && enchLevel(m.getSlot(8).getItem(), Enchantments.THORNS) == 3
                    && enchLevel(m.getSlot(17).getItem(), Enchantments.SWIFT_SNEAK) == 3
                    && enchLevel(m.getSlot(26).getItem(), Enchantments.FEATHER_FALLING) == 4;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Shulker did not preserve all 4 enchanted armor pieces across slots 0,8,17,26");
            return "shulker preserved full enchanted diamond armor kit (Prot4/Thorns3/Swift3/FF4)=OK";
        });

        resetArena(ax, by, az);
    }
}
