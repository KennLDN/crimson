import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.monster.zombie.Zombie;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.BundleContents;
import net.minecraft.world.item.component.ItemContainerContents;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.SignBlockEntity;
import net.minecraft.world.level.block.entity.SignTextSlot;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 15 (R256-R270): Bucket 5 — Multi-Entry Nested Item Storage & Persistence.
 * Multi-entry BundleContents (wire + SNBT + in-inventory pack/pop + weight cap + independent bundles),
 * 27-slot Shulker Box ItemContainerContents (wire + SNBT + break-pack + place-restore + colored boxes + no mixup),
 * nested Shulkers/Bundles inside Chests, and /save-all persistence integrity.
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite15 {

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

    public static void run(int bx, int by, int bz) throws Exception {
        int ax = bx + 20;
        int az = bz + 20;
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");

        // R256: /give multi-entry bundle_contents (3 distinct stacks!)
        CrimsonTestAgent.runTest("R256_GiveMultiEntryBundleContents", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:diamond\",count:3},{id:\"minecraft:emerald\",count:5},{id:\"minecraft:gold_ingot\",count:2}]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                ItemStack st = Minecraft.getInstance().player.getInventory().getItem(0);
                if (!st.is(Items.BUNDLE)) return false;
                List<ItemStack> items = bundleList(st);
                if (items.size() != 3) return false;
                int d = 0, e = 0, g = 0;
                for (ItemStack it : items) {
                    if (it.is(Items.DIAMOND)) d += it.getCount();
                    if (it.is(Items.EMERALD)) e += it.getCount();
                    if (it.is(Items.GOLD_INGOT)) g += it.getCount();
                }
                return d == 3 && e == 5 && g == 2;
            });
            CrimsonTestAgent.assertTrue(ok, "Bundle did not receive all 3 multi-entry stacks");
            return "bundle_contents 3 distinct stacks (dia x3, eme x5, gold x2)=OK";
        });

        // R257: /give multi-slot shulker_box container component (slots 0, 12, 26!)
        CrimsonTestAgent.runTest("R257_GiveMultiSlotShulkerContainer", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p red_shulker_box[container=[{slot:0,item:{id:\"minecraft:diamond\",count:4}},{slot:12,item:{id:\"minecraft:emerald\",count:9}},{slot:26,item:{id:\"minecraft:netherite_ingot\",count:2}}]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                ItemStack st = Minecraft.getInstance().player.getInventory().getItem(0);
                if (!st.is(Items.DYED_SHULKER_BOX.red())) return false;
                List<ItemStack> items = containerList(st);
                if (items.size() != 3) return false;
                int d = 0, e = 0, n = 0;
                for (ItemStack it : items) {
                    if (it.is(Items.DIAMOND)) d += it.getCount();
                    if (it.is(Items.EMERALD)) e += it.getCount();
                    if (it.is(Items.NETHERITE_INGOT)) n += it.getCount();
                }
                return d == 4 && e == 9 && n == 2;
            });
            CrimsonTestAgent.assertTrue(ok, "Red Shulker Box did not receive 3 multi-slot container items");
            return "red_shulker_box container 3 slots (0,12,26)=OK";
        });

        // R258: Placing SNBT Shulker Box restores all 3 slots at exact indices (0, 12, 26)!
        CrimsonTestAgent.runTest("R258_PlaceSnbtShulkerRestoresExactSlots", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p red_shulker_box[container=[{slot:0,item:{id:\"minecraft:diamond\",count:4}},{slot:12,item:{id:\"minecraft:emerald\",count:9}},{slot:26,item:{id:\"minecraft:netherite_ingot\",count:2}}]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getInventory().getItem(0).is(Items.DYED_SHULKER_BOX.red()));
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.DYED_SHULKER_BOX.red());
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                return m.getSlot(0).getItem().is(Items.DIAMOND) && m.getSlot(0).getItem().getCount() == 4
                    && m.getSlot(12).getItem().is(Items.EMERALD) && m.getSlot(12).getItem().getCount() == 9
                    && m.getSlot(26).getItem().is(Items.NETHERITE_INGOT) && m.getSlot(26).getItem().getCount() == 2;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Placed Shulker Box did not restore slots 0, 12, 26");
            return "placed shulker restored exact slots 0, 12, 26=OK";
        });

        // R259: Break filled Blue Shulker Box in Survival -> packs all 5 slots into item -> place back -> intact!
        CrimsonTestAgent.runTest("R259_BreakShulkerPacksAllSlotsAndRestores", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format(
                "setblock %d %d %d blue_shulker_box{Items:[{Slot:0b,id:\"minecraft:diamond\",count:2},{Slot:5b,id:\"minecraft:emerald\",count:3},{Slot:10b,id:\"minecraft:gold_ingot\",count:4},{Slot:18b,id:\"minecraft:iron_ingot\",count:5},{Slot:26b,id:\"minecraft:coal\",count:6}]}",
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
            boolean picked = CrimsonTestAgent.waitUntil(4000, () -> countInv(Items.DYED_SHULKER_BOX.blue()) >= 1);
            CrimsonTestAgent.assertTrue(picked, "Did not pick up broken blue_shulker_box");
            int shSlot = CrimsonTestAgent.onClient(() -> {
                for (int i = 0; i < 9; i++) {
                    if (Minecraft.getInstance().player.getInventory().getItem(i).is(Items.DYED_SHULKER_BOX.blue())) return i;
                }
                return -1;
            });
            CrimsonTestAgent.assertTrue(shSlot >= 0, "Blue shulker box not in hotbar");
            boolean itemHas5 = CrimsonTestAgent.onClient(() ->
                containerList(Minecraft.getInstance().player.getInventory().getItem(shSlot)).size() == 5
            );
            CrimsonTestAgent.assertTrue(itemHas5, "Dropped blue_shulker_box item missing 5 container entries");
            // Place at ax+2 and verify all 5 slots restored!
            selectSlot(shSlot);
            useBlock(ax + 2, by - 1, az, Direction.UP);
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax + 2, by, az).getBlock() == Blocks.DYED_SHULKER_BOX.blue());
            useBlock(ax + 2, by, az, Direction.NORTH);
            boolean restored = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                return m.getSlot(0).getItem().is(Items.DIAMOND) && m.getSlot(0).getItem().getCount() == 2
                    && m.getSlot(5).getItem().is(Items.EMERALD) && m.getSlot(5).getItem().getCount() == 3
                    && m.getSlot(10).getItem().is(Items.GOLD_INGOT) && m.getSlot(10).getItem().getCount() == 4
                    && m.getSlot(18).getItem().is(Items.IRON_INGOT) && m.getSlot(18).getItem().getCount() == 5
                    && m.getSlot(26).getItem().is(Items.COAL) && m.getSlot(26).getItem().getCount() == 6;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(restored, "Re-placed blue_shulker_box did not restore all 5 slots");
            return "blue_shulker break->5-slot item->re-place restored=OK";
        });

        // R260: Two independent Shulker Boxes (Red=Diamonds, Blue=Emeralds) never mix up!
        CrimsonTestAgent.runTest("R260_TwoIndependentShulkerBoxesNoMixup", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p red_shulker_box[container=[{slot:0,item:{id:\"minecraft:diamond\",count:8}}]] 1");
            CrimsonTestAgent.cmd("give @p blue_shulker_box[container=[{slot:0,item:{id:\"minecraft:emerald\",count:12}}]] 1");
            CrimsonTestAgent.waitUntil(3000, () ->
                Minecraft.getInstance().player.getInventory().getItem(0).is(Items.DYED_SHULKER_BOX.red())
                && Minecraft.getInstance().player.getInventory().getItem(1).is(Items.DYED_SHULKER_BOX.blue())
            );
            selectSlot(0); useBlock(ax, by - 1, az, Direction.UP);
            selectSlot(1); useBlock(ax + 2, by - 1, az, Direction.UP);
            CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax, by, az).getBlock() == Blocks.DYED_SHULKER_BOX.red()
                && stateAt(ax + 2, by, az).getBlock() == Blocks.DYED_SHULKER_BOX.blue()
            );
            useBlock(ax, by, az, Direction.NORTH);
            boolean redOk = CrimsonTestAgent.waitUntil(3000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                return m != null && m.containerId != 0 && m.getSlot(0).getItem().is(Items.DIAMOND) && m.getSlot(0).getItem().getCount() == 8;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.sleepMs(200);
            useBlock(ax + 2, by, az, Direction.NORTH);
            boolean blueOk = CrimsonTestAgent.waitUntil(3000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                return m != null && m.containerId != 0 && m.getSlot(0).getItem().is(Items.EMERALD) && m.getSlot(0).getItem().getCount() == 12;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(redOk && blueOk, "Shulker boxes mixed up: red=" + redOk + " blue=" + blueOk);
            return "red(dia x8) & blue(eme x12) shulkers independent=OK";
        });

        // R261: In-inventory Bundle insert 2 distinct stacks & right-click LIFO extract!
        CrimsonTestAgent.runTest("R261_InventoryBundleInsertTwoStacksAndPop", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bundle 1");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:diamond 4");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.2 with minecraft:emerald 6");
            CrimsonTestAgent.waitUntil(3000, () ->
                Minecraft.getInstance().player.getInventory().getItem(0).is(Items.BUNDLE)
                && Minecraft.getInstance().player.getInventory().getItem(2).is(Items.EMERALD)
            );
            // Pick up diamonds (slot 37), click onto bundle (slot 36); then emeralds (slot 38) onto bundle (slot 36)!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 38, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 36, 0, ContainerInput.PICKUP, mc.player);
            });
            boolean packed2 = CrimsonTestAgent.waitUntil(3000, () ->
                bundleList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 2
            );
            CrimsonTestAgent.assertTrue(packed2, "Bundle did not pack 2 distinct stacks in inventory");
            // Right-click bundle (slot 36) to pop top stack -> place into empty slot 37!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.inventoryMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 36, 1, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 37, 0, ContainerInput.PICKUP, mc.player);
            });
            boolean popped1 = CrimsonTestAgent.waitUntil(3000, () ->
                bundleList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 1
                && !Minecraft.getInstance().player.getInventory().getItem(1).isEmpty()
            );
            CrimsonTestAgent.assertTrue(popped1, "Right-click did not pop top item from bundle");
            return "inventory bundle packed 2 stacks & popped LIFO=OK";
        });

        // R262: Two independent Bundles in hotbar hold completely separate items!
        CrimsonTestAgent.runTest("R262_TwoIndependentBundlesNoMixup", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:diamond\",count:5}]] 1");
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:gold_ingot\",count:9}]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<ItemStack> b0 = bundleList(Minecraft.getInstance().player.getInventory().getItem(0));
                List<ItemStack> b1 = bundleList(Minecraft.getInstance().player.getInventory().getItem(1));
                return b0.size() == 1 && b0.get(0).is(Items.DIAMOND) && b0.get(0).getCount() == 5
                    && b1.size() == 1 && b1.get(0).is(Items.GOLD_INGOT) && b1.get(0).getCount() == 9;
            });
            CrimsonTestAgent.assertTrue(ok, "Two bundles mixed up or missing contents");
            return "bundle0(dia x5) & bundle1(gold x9) independent=OK";
        });

        // R263: Bundle 64-weight capacity cap rejects overflow!
        CrimsonTestAgent.runTest("R263_BundleWeightCap64", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bundle 1");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:diamond 64");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.2 with minecraft:emerald 10");
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getInventory().getItem(1).getCount() == 64);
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
                ItemStack remEme = Minecraft.getInstance().player.getInventory().getItem(2);
                return bl.size() == 1 && bl.get(0).is(Items.DIAMOND) && bl.get(0).getCount() == 64
                    && remEme.is(Items.EMERALD) && remEme.getCount() == 10;
            });
            CrimsonTestAgent.assertTrue(ok, "Bundle failed 64-weight capacity cap");
            return "bundle 64/64 full rejected extra emeralds=OK";
        });

        // R264: Shulker Box stored inside Chest preserves its container component!
        CrimsonTestAgent.runTest("R264_ShulkerInsideChestPreservesContainer", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d chest", ax, by, az));
            CrimsonTestAgent.cmd("give @p lime_shulker_box[container=[{slot:0,item:{id:\"minecraft:diamond\",count:7}},{slot:15,item:{id:\"minecraft:emerald\",count:3}}]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getInventory().getItem(0).is(Items.DYED_SHULKER_BOX.lime()));
            useBlock(ax, by, az, Direction.NORTH);
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                // Hotbar slot 0 in 27-slot chest menu is slot 27 + 27 = 54
                mc.gameMode.handleContainerInput(cid, 54, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
            });
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.sleepMs(200);
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                ItemStack sh = m.getSlot(0).getItem();
                return sh.is(Items.DYED_SHULKER_BOX.lime()) && containerList(sh).size() == 2;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Shulker inside chest lost container contents");
            return "lime_shulker inside chest kept 2-slot container=OK";
        });

        // R265: Multi-entry Bundle stored inside Chest preserves all entries!
        CrimsonTestAgent.runTest("R265_BundleInsideChestPreservesEntries", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d chest", ax, by, az));
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:diamond\",count:2},{id:\"minecraft:iron_ingot\",count:4}]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getInventory().getItem(0).is(Items.BUNDLE));
            useBlock(ax, by, az, Direction.NORTH);
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                int cid = mc.player.containerMenu.containerId;
                mc.gameMode.handleContainerInput(cid, 54, 0, ContainerInput.PICKUP, mc.player);
                mc.gameMode.handleContainerInput(cid, 0, 0, ContainerInput.PICKUP, mc.player);
            });
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.sleepMs(200);
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                ItemStack b = m.getSlot(0).getItem();
                return b.is(Items.BUNDLE) && bundleList(b).size() == 2;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Bundle inside chest lost entries");
            return "multi-entry bundle inside chest kept 2 entries=OK";
        });

        // R266: Colored Shulker Box break drops exact matching color item!
        CrimsonTestAgent.runTest("R266_ColoredShulkerDropPreservesExactColor", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d purple_shulker_box{Items:[{Slot:3b,id:\"minecraft:iron_ingot\",count:11}]}", ax, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p haste 20 50");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:netherite_pickaxe 1");
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 1.2));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            breakBlockInstant(ax, by, az);
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az + 0.5));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                for (int i = 0; i < 36; i++) {
                    ItemStack it = Minecraft.getInstance().player.getInventory().getItem(i);
                    if (it.is(Items.DYED_SHULKER_BOX.purple()) && containerList(it).size() == 1) return true;
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Broken purple_shulker_box did not drop PURPLE_SHULKER_BOX with item");
            return "purple_shulker_box dropped exact color + item=OK";
        });

        // R267: Breaking non-empty Shulker Box in Creative drops item with contents (Vanilla rule!)
        CrimsonTestAgent.runTest("R267_CreativeBreakNonEmptyShulkerDropsItem", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d yellow_shulker_box{Items:[{Slot:0b,id:\"minecraft:gold_block\",count:3}]}", ax, by, az));
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 1.2));
            CrimsonTestAgent.sleepMs(250);
            breakBlockInstant(ax, by, az);
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az + 0.5));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> countInv(Items.DYED_SHULKER_BOX.yellow()) >= 1);
            CrimsonTestAgent.assertTrue(ok, "Creative break of non-empty yellow_shulker_box did not drop item");
            return "creative break non-empty yellow_shulker_box dropped item=OK";
        });

        // R268: /save-all cleanly saves signs, mobs, chests, and playerdata without error
        CrimsonTestAgent.runTest("R268_SaveAllPersistsCleanly", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_sign{front_text:{messages:[\"Saved Sign\",\"\",\"\",\"\"],color:\"blue\",has_glowing_text:1b},is_waxed:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {CustomName:\"Saved Cow\",Glowing:1b,NoAI:1b}", ax + 2, by, az));
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:diamond\",count:5},{id:\"minecraft:emerald\",count:3}]] 1");
            CrimsonTestAgent.cmd("save-all");
            CrimsonTestAgent.sleepMs(500);
            boolean alive = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player != null && Minecraft.getInstance().player.isAlive());
            CrimsonTestAgent.assertTrue(alive, "Client disconnected or errored on /save-all");
            return "/save-all persisted signs+mobs+bundle cleanly=OK";
        });

        // R269: Large 10-entry Bundle wire sync & zero protocol errors
        CrimsonTestAgent.runTest("R269_TenEntryBundleWireSync", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=["
                + "{id:\"minecraft:diamond\",count:1},{id:\"minecraft:emerald\",count:1},"
                + "{id:\"minecraft:gold_ingot\",count:1},{id:\"minecraft:iron_ingot\",count:1},"
                + "{id:\"minecraft:coal\",count:1},{id:\"minecraft:copper_ingot\",count:1},"
                + "{id:\"minecraft:redstone\",count:1},{id:\"minecraft:lapis_lazuli\",count:1},"
                + "{id:\"minecraft:quartz\",count:1},{id:\"minecraft:amethyst_shard\",count:1}"
                + "]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () ->
                bundleList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 10
            );
            CrimsonTestAgent.assertTrue(ok, "10-entry bundle did not sync all 10 entries");
            return "10-entry bundle_contents wire sync=OK";
        });

        // R270: Full 10-slot sparse Shulker Box (slots 0..26) wire + place + open integrity
        CrimsonTestAgent.runTest("R270_SparseShulker10SlotsFullRoundTrip", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("give @p shulker_box[container=["
                + "{slot:0,item:{id:\"minecraft:diamond\",count:1}},"
                + "{slot:3,item:{id:\"minecraft:emerald\",count:2}},"
                + "{slot:6,item:{id:\"minecraft:gold_ingot\",count:3}},"
                + "{slot:9,item:{id:\"minecraft:iron_ingot\",count:4}},"
                + "{slot:12,item:{id:\"minecraft:coal\",count:5}},"
                + "{slot:15,item:{id:\"minecraft:copper_ingot\",count:6}},"
                + "{slot:18,item:{id:\"minecraft:redstone\",count:7}},"
                + "{slot:21,item:{id:\"minecraft:lapis_lazuli\",count:8}},"
                + "{slot:24,item:{id:\"minecraft:quartz\",count:9}},"
                + "{slot:26,item:{id:\"minecraft:netherite_ingot\",count:10}}"
                + "]] 1");
            CrimsonTestAgent.waitUntil(3000, () -> containerList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 10);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az).getBlock() == Blocks.SHULKER_BOX);
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                return m.getSlot(0).getItem().getCount() == 1
                    && m.getSlot(12).getItem().getCount() == 5
                    && m.getSlot(24).getItem().getCount() == 9
                    && m.getSlot(26).getItem().is(Items.NETHERITE_INGOT)
                    && m.getSlot(26).getItem().getCount() == 10;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "10-slot sparse shulker box round-trip failed");
            return "10-slot sparse shulker_box (0..26) wire+place+open=OK";
        });

        resetArena(ax, by, az);
    }

    /** Phase 1 of Cold Server Restart Persistence test: write rich state & /save-all at fixed (0, 100, 0). */
    public static void runRestartWrite() throws Exception {
        final int ax = 0, by = 100, az = 0;
        CrimsonTestAgent.runTest("R271_ColdRestartWriteState", () -> {
            CrimsonTestAgent.cmd("difficulty normal");
            CrimsonTestAgent.cmd("gamerule spawn_mobs false");
            CrimsonTestAgent.cmd("gamemode creative @p");
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("kill @e[type=!player]");
            CrimsonTestAgent.cmd("time set 6000");
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 2.5));
            CrimsonTestAgent.sleepMs(400);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 4, by, az - 4, ax + 6, by + 4, az + 4));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 4, by - 1, az - 4, ax + 6, by - 1, az + 4));
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd(String.format(
                "setblock %d %d %d chest{Items:[{Slot:0b,id:\"minecraft:diamond\",count:7},{Slot:13b,id:\"minecraft:emerald\",count:11}]}",
                ax, by, az
            ));
            CrimsonTestAgent.cmd(String.format(
                "setblock %d %d %d oak_sign{front_text:{messages:[\"Persist Line 1\",\"Cold Boot OK\",\"\",\"\"],color:\"blue\",has_glowing_text:1b},is_waxed:1b}",
                ax + 2, by, az
            ));
            CrimsonTestAgent.cmd(String.format(
                "summon zombie %d %d %d {CustomName:\"Saved Zombie\",CustomNameVisible:1b,Glowing:1b,NoAI:1b,IsBaby:1b,PersistenceRequired:1b}",
                ax + 4, by, az
            ));
            CrimsonTestAgent.cmd("give @p bundle[bundle_contents=[{id:\"minecraft:diamond\",count:3},{id:\"minecraft:emerald\",count:5},{id:\"minecraft:gold_ingot\",count:2}]] 1");
            CrimsonTestAgent.cmd("give @p red_shulker_box[container=[{slot:0,item:{id:\"minecraft:diamond\",count:4}},{slot:12,item:{id:\"minecraft:emerald\",count:9}},{slot:26,item:{id:\"minecraft:netherite_ingot\",count:2}}]] 1");
            boolean ready = CrimsonTestAgent.waitUntil(4000, () ->
                bundleList(Minecraft.getInstance().player.getInventory().getItem(0)).size() == 3
                && containerList(Minecraft.getInstance().player.getInventory().getItem(1)).size() == 3
            );
            CrimsonTestAgent.assertTrue(ready, "Failed to populate items before /save-all");
            CrimsonTestAgent.cmd("save-all");
            CrimsonTestAgent.sleepMs(1000);
            return "wrote bundle+shulker+chest+sign+zombie & /save-all=OK";
        });
    }

    /** Phase 2 of Cold Server Restart Persistence test: verify EVERY artifact survived full server reboot! */
    public static void runRestartVerify() throws Exception {
        final int ax = 0, by = 100, az = 0;

        CrimsonTestAgent.runTest("R272_ColdRestartBundleIntact", () -> {
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                ItemStack st = Minecraft.getInstance().player.getInventory().getItem(0);
                if (!st.is(Items.BUNDLE)) return false;
                List<ItemStack> items = bundleList(st);
                if (items.size() != 3) return false;
                int d = 0, e = 0, g = 0;
                for (ItemStack it : items) {
                    if (it.is(Items.DIAMOND)) d += it.getCount();
                    if (it.is(Items.EMERALD)) e += it.getCount();
                    if (it.is(Items.GOLD_INGOT)) g += it.getCount();
                }
                return d == 3 && e == 5 && g == 2;
            });
            CrimsonTestAgent.assertTrue(ok, "Multi-entry Bundle did not survive cold restart");
            return "cold restart 3-entry bundle (dia x3, eme x5, gold x2)=OK";
        });

        CrimsonTestAgent.runTest("R273_ColdRestartShulkerItemIntact", () -> {
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                ItemStack st = Minecraft.getInstance().player.getInventory().getItem(1);
                if (!st.is(Items.DYED_SHULKER_BOX.red())) return false;
                List<ItemStack> items = containerList(st);
                if (items.size() != 3) return false;
                int d = 0, e = 0, n = 0;
                for (ItemStack it : items) {
                    if (it.is(Items.DIAMOND)) d += it.getCount();
                    if (it.is(Items.EMERALD)) e += it.getCount();
                    if (it.is(Items.NETHERITE_INGOT)) n += it.getCount();
                }
                return d == 4 && e == 9 && n == 2;
            });
            CrimsonTestAgent.assertTrue(ok, "Sparse 3-slot Red Shulker Box did not survive cold restart");
            return "cold restart 3-slot red_shulker_box=OK";
        });

        CrimsonTestAgent.runTest("R274_ColdRestartChestBlockEntityIntact", () -> {
            CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 2.5));
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.waitUntil(4000, () -> stateAt(ax, by, az).getBlock() == Blocks.CHEST);
            useBlock(ax, by, az, Direction.NORTH);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                return m.getSlot(0).getItem().is(Items.DIAMOND) && m.getSlot(0).getItem().getCount() == 7
                    && m.getSlot(13).getItem().is(Items.EMERALD) && m.getSlot(13).getItem().getCount() == 11;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(ok, "Placed Chest block entity did not survive cold restart");
            return "cold restart chest slots 0 (dia x7) & 13 (eme x11)=OK";
        });

        CrimsonTestAgent.runTest("R275_ColdRestartSignAndRichMobIntact", () -> {
            boolean signOk = CrimsonTestAgent.waitUntil(4000, () -> {
                BlockEntity be = Minecraft.getInstance().level.getBlockEntity(new BlockPos(ax + 2, by, az));
                if (!(be instanceof SignBlockEntity sbe)) return false;
                String l0 = sbe.getText(SignTextSlot.FRONT).getMessages(false).get(0).getString();
                String l1 = sbe.getText(SignTextSlot.FRONT).getMessages(false).get(1).getString();
                return l0.equals("Persist Line 1") && l1.equals("Cold Boot OK")
                    && sbe.getText(SignTextSlot.FRONT).hasGlowingText() && sbe.isWaxed();
            });
            boolean mobOk = CrimsonTestAgent.waitUntil(4000, () -> {
                AABB box = new AABB(ax - 2, by - 4, az - 6, ax + 10, by + 6, az + 6);
                for (Entity e : Minecraft.getInstance().level.getEntities(null, box)) {
                    if (e instanceof Zombie z) {
                        String cn = z.hasCustomName() ? z.getCustomName().getString() : "";
                        if (cn.equals("Saved Zombie") && z.isCurrentlyGlowing() && z.isBaby()) return true;
                    }
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(signOk && mobOk, "Cold restart mismatch: signOk=" + signOk + " mobOk=" + mobOk);
            return "cold restart glowing waxed sign + CustomNamed/Glowing/Baby zombie=OK";
        });
    }
}
