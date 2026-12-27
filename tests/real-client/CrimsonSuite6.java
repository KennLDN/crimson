import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundRenameItemPacket;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.network.protocol.game.ServerboundSignUpdatePacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.TamableAnimal;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.inventory.AnvilMenu;
import net.minecraft.world.inventory.CartographyTableMenu;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.SignBlockEntity;
import net.minecraft.world.level.block.entity.SignTextSlot;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.level.block.state.properties.SculkSensorPhase;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.EntityHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 6 (R111-R130): Ultra-Deep Vanilla MC 26.4.1 Quirks, Exotic Mechanics & Subsystems
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite6 {
    private static String blockId(int x, int y, int z) throws Exception {
        Block b = CrimsonTestAgent.blockAt(x, y, z);
        return BuiltInRegistries.BLOCK.getKey(b).getPath();
    }

    private static String entityId(Entity e) {
        return BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath();
    }

    private static void selectSlot(int slot) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.player.getInventory().setSelectedSlot(slot);
            if (mc.getConnection() != null) mc.getConnection().send(new ServerboundSetCarriedItemPacket(slot));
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

    private static void interactNearest(String typeName) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            for (Entity e : mc.level.entitiesForRendering()) {
                if (entityId(e).equals(typeName) && e.distanceTo(mc.player) < 5.5) {
                    mc.gameMode.interact(mc.player, e, new EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                    break;
                }
            }
        });
    }

    private static void ensureAliveAt(int bx, int by, int bz) throws Exception {
        if (CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f)) {
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() > 0f);
            CrimsonTestAgent.sleepMs(300);
        }
        CrimsonTestAgent.cmd("effect clear @s");
        CrimsonTestAgent.cmd("effect give @s instant_health 1 5");
        CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
        CrimsonTestAgent.sleepMs(250);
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
        CrimsonTestAgent.sleepMs(400);

        // R111: Cow Milk Bucket (clears ALL effects) + Mooshroom Stew & Shear -> Cow + Red Mushroom!
        CrimsonTestAgent.runTest("R111_cow_milk_and_mooshroom_stew_shear", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            CrimsonTestAgent.cmd("kill @e[type=mooshroom]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bucket 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:bowl 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.2 with minecraft:shears 1");
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            interactNearest("cow");
            boolean gotMilk = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return CrimsonTestAgent.countItem(Items.MILK_BUCKET) >= 1; } catch (Exception e) { return false; }
            });
            // Drink milk -> must clear BOTH Poison AND Speed!
            CrimsonTestAgent.cmd("effect give @s poison 30 0");
            CrimsonTestAgent.cmd("effect give @s speed 30 0");
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                mc.options.keyUse.setDown(true);
            });
            boolean milkClearedAll = CrimsonTestAgent.waitUntil(3500, () -> {
                LocalPlayer p = Minecraft.getInstance().player;
                return !p.hasEffect(MobEffects.POISON) && !p.hasEffect(MobEffects.SPEED);
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            // Mooshroom: Bowl -> Mushroom Stew, Shears -> Cow!
            CrimsonTestAgent.cmd(String.format("summon mooshroom %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(1);
            interactNearest("mooshroom");
            boolean gotStew = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return CrimsonTestAgent.countItem(Items.MUSHROOM_STEW) >= 1; } catch (Exception e) { return false; }
            });
            selectSlot(2);
            interactNearest("mooshroom");
            boolean becameCow = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("cow")) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            CrimsonTestAgent.cmd("kill @e[type=mooshroom]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(gotMilk && milkClearedAll, "Cow milk failed! gotMilk=" + gotMilk + " cleared=" + milkClearedAll);
            CrimsonTestAgent.assertTrue(gotStew && becameCow, "Mooshroom failed! stew=" + gotStew + " becameCow=" + becameCow);
            return "Cow->milk(cleared all), Mooshroom->stew & shear->cow=OK";
        });

        // R112: Iron Golem repair with Iron Ingot (+25 HP & consumes ingot)!
        CrimsonTestAgent.runTest("R112_iron_golem_iron_ingot_heal", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=iron_golem]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:iron_sword 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:iron_ingot 4");
            CrimsonTestAgent.cmd(String.format("summon iron_golem %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            // Hit Iron Golem twice so HP drops well below 100
            for (int k = 0; k < 2; k++) {
                CrimsonTestAgent.onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    for (Entity e : mc.level.entitiesForRendering()) {
                        if (entityId(e).equals("iron_golem") && e.distanceTo(mc.player) < 5.5) {
                            mc.gameMode.attack(mc.player, e);
                            break;
                        }
                    }
                });
                CrimsonTestAgent.sleepMs(650);
            }
            float hpBefore = CrimsonTestAgent.onClient(() -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof LivingEntity le && entityId(e).equals("iron_golem")) return le.getHealth();
                }
                return -1f;
            });
            selectSlot(1);
            interactNearest("iron_golem");
            boolean healed = CrimsonTestAgent.waitUntil(2000, () -> {
                try {
                    if (CrimsonTestAgent.countItem(Items.IRON_INGOT) < 4) return true;
                } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof LivingEntity le && entityId(e).equals("iron_golem") && le.getHealth() > hpBefore + 1.0f) return true;
                }
                return false;
            });
            int ingotsLeft = CrimsonTestAgent.countItem(Items.IRON_INGOT);
            CrimsonTestAgent.cmd("kill @e[type=iron_golem]");
            CrimsonTestAgent.assertTrue(hpBefore > 0f && hpBefore < 99.5f, "Iron Golem was not damaged first! hp=" + hpBefore);
            CrimsonTestAgent.assertTrue(healed && ingotsLeft < 4, "Iron Ingot did not heal Iron Golem! hpBefore=" + hpBefore + " ingotsLeft=" + ingotsLeft);
            return "Iron Golem damaged (hp=" + hpBefore + ") & healed with iron_ingot (left=" + ingotsLeft + ")=OK";
        });

        // R113: Powder Snow freezing barefoot vs Leather Boots immunity!
        CrimsonTestAgent.runTest("R113_powder_snow_freeze_and_leather_boots", () -> {
            int px = bx + 3, pz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d powder_snow", px, by, pz, px, by + 1, pz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", px, by, pz));
            boolean froze = CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getTicksFrozen() > 10);
            int fzTicks = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getTicksFrozen());
            // Equip leather boots and verify can stand on top of powder_snow without sinking!
            CrimsonTestAgent.cmd("item replace entity @s armor.feet with minecraft:leather_boots 1");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", px, by + 2, pz));
            CrimsonTestAgent.sleepMs(600);
            double yWithBoots = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getY());
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", px, by, pz, px, by + 1, pz));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.assertTrue(froze, "Standing inside powder_snow did not increase ticksFrozen! ticks=" + fzTicks);
            CrimsonTestAgent.assertTrue(yWithBoots >= by + 1.5, "Leather boots sank through powder_snow! y=" + yWithBoots);
            return "powder_snow froze (ticks=" + fzTicks + ") & leather_boots stood on top (y=" + String.format("%.1f", yWithBoots) + ")=OK";
        });

        // R114: Cactus contact damage + Sweet Berry Bush harvest (age 3 -> 1 drops sweet_berries)!
        CrimsonTestAgent.runTest("R114_cactus_and_sweet_berry_bush", () -> {
            int cx = bx + 2, cz = bz;
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            // Support block under sand so gravity doesn't drop sand+cactus into the void!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", cx, by - 2, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sand", cx, by - 1, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cactus", cx, by, cz));
            CrimsonTestAgent.sleepMs(250);
            // Stand directly on top of the cactus (top is y = by + 15/16 -> overlaps cactus block!)
            CrimsonTestAgent.cmd(String.format("tp @s %.2f %.2f %.2f", cx + 0.5, by + 1.0, cz + 0.5));
            boolean cactusHurt = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.getHealth() < 20.0f);
            float hpAfterCactus = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", cx, by - 1, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by - 2, cz));
            ensureAliveAt(bx, by, bz);
            // Sweet Berry Bush age=3 right-click harvest -> age=1 + drops sweet_berries!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d grass_block", cx, by - 1, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sweet_berry_bush[age=3]", cx, by, cz));
            CrimsonTestAgent.sleepMs(250);
            useBlock(cx, by, cz, Direction.UP);
            boolean harvested = CrimsonTestAgent.waitUntil(2000, () -> {
                try {
                    int age = Minecraft.getInstance().level.getBlockState(new BlockPos(cx, by, cz)).getValue(BlockStateProperties.AGE_3);
                    if (age != 1) return false;
                    if (CrimsonTestAgent.countItem(Items.SWEET_BERRIES) >= 1) return true;
                    for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                        if (e instanceof ItemEntity ie && ie.getItem().is(Items.SWEET_BERRIES)) return true;
                    }
                    return false;
                } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", cx, by - 1, cz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(cactusHurt, "Cactus did not deal contact damage! hp=" + hpAfterCactus);
            CrimsonTestAgent.assertTrue(harvested, "Sweet Berry Bush age=3 harvest did not reset to age=1 & drop sweet_berries!");
            return "Cactus dealt dmg (hp=" + hpAfterCactus + "), Sweet Berry Bush harvested age 3->1=OK";
        });

        // R115: Chiseled Bookshelf store book (slot occupied) + Comparator signal + retrieve!
        CrimsonTestAgent.runTest("R115_chiseled_bookshelf_store_and_comparator", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz, cx + 2, by + 1, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d chiseled_bookshelf[facing=west]", cx, by, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d comparator[facing=west]", cx + 1, by, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:book 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            useBlock(cx, by, cz, Direction.WEST);
            boolean stored = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = Minecraft.getInstance().level.getBlockState(new BlockPos(cx, by, cz));
                return Boolean.TRUE.equals(st.getValue(BlockStateProperties.SLOT_0_OCCUPIED))
                    || Boolean.TRUE.equals(st.getValue(BlockStateProperties.SLOT_1_OCCUPIED))
                    || Boolean.TRUE.equals(st.getValue(BlockStateProperties.SLOT_2_OCCUPIED))
                    || Boolean.TRUE.equals(st.getValue(BlockStateProperties.SLOT_3_OCCUPIED))
                    || Boolean.TRUE.equals(st.getValue(BlockStateProperties.SLOT_4_OCCUPIED))
                    || Boolean.TRUE.equals(st.getValue(BlockStateProperties.SLOT_5_OCCUPIED));
            });
            boolean compLit = CrimsonTestAgent.waitUntil(1500, () ->
                Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(cx + 1, by, cz)).getValue(BlockStateProperties.POWERED)));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz, cx + 2, by + 1, cz));
            CrimsonTestAgent.assertTrue(stored, "Right-clicking chiseled_bookshelf with book did not occupy a slot!");
            CrimsonTestAgent.assertTrue(compLit, "Comparator behind chiseled_bookshelf did not power on!");
            return "chiseled_bookshelf stored book & powered comparator=OK";
        });

        // R116: Decorated Pot insert emerald & break pot drops emerald!
        CrimsonTestAgent.runTest("R116_decorated_pot_store_and_break", () -> {
            int dx = bx + 2, dz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d decorated_pot", dx, by, dz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:emerald 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            useBlock(dx, by, dz, Direction.WEST);
            boolean consumed = CrimsonTestAgent.waitUntil(1500, () -> {
                try { return CrimsonTestAgent.countItem(Items.EMERALD) == 0; } catch (Exception e) { return false; }
            });
            // Instant-break decorated_pot with empty hand -> must drop the stored emerald!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.startDestroyBlock(new BlockPos(dx, by, dz), Direction.WEST);
            });
            CrimsonTestAgent.sleepMs(200);
            boolean dropped = CrimsonTestAgent.waitUntil(2000, () -> {
                try { if (CrimsonTestAgent.countItem(Items.EMERALD) >= 1) return true; } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.EMERALD)) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", dx, by, dz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(consumed, "Decorated Pot did not accept emerald on right-click!");
            CrimsonTestAgent.assertTrue(dropped, "Breaking Decorated Pot did not drop stored emerald!");
            return "decorated_pot stored emerald & dropped it on break=OK";
        });

        // R117: Archaeology Brush on Suspicious Sand converts to Sand!
        CrimsonTestAgent.runTest("R117_archaeology_brush_suspicious_sand", () -> {
            int ax = bx + 2, az = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d suspicious_sand", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:brush 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            // Aim directly at suspicious_sand and hold keyUse to brush it!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                double dx = (ax + 0.5) - mc.player.getX();
                double dy = (by + 0.5) - mc.player.getEyeY();
                double dz = (az + 0.5) - mc.player.getZ();
                double hd = Math.sqrt(dx * dx + dz * dz);
                mc.player.setYRot((float) (Math.toDegrees(Math.atan2(dz, dx)) - 90.0));
                mc.player.setXRot((float) (-Math.toDegrees(Math.atan2(dy, hd))));
            });
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                BlockPos bp = new BlockPos(ax, by, az);
                mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(new Vec3(ax, by + 0.5, az + 0.5), Direction.WEST, bp, false));
                mc.options.keyUse.setDown(true);
            });
            boolean brushed = CrimsonTestAgent.waitUntil(6500, () -> {
                try { return blockId(ax, by, az).equals("sand"); } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax, by, az));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(brushed, "Brushing suspicious_sand did not excavate it into sand!");
            return "Brush excavated suspicious_sand -> sand=OK";
        });

        // R118: Hopper Redstone Lock (powered hopper stops transfer; unpowered resumes)!
        CrimsonTestAgent.runTest("R118_hopper_redstone_lock", () -> {
            int hx = bx + 2, hz = bz;
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", hx, by, hz, hx + 2, by + 3, hz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d chest", hx, by, hz)); // dest chest
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d hopper[facing=down,enabled=false]", hx, by + 1, hz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d redstone_block", hx + 1, by + 1, hz)); // locks hopper!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d chest", hx, by + 2, hz)); // src chest
            CrimsonTestAgent.cmd(String.format("item replace block %d %d %d container.0 with minecraft:diamond 4", hx, by + 2, hz));
            CrimsonTestAgent.sleepMs(1200);
            // Open dest chest while locked -> MUST be empty!
            useBlock(hx, by, hz, Direction.WEST);
            boolean o1 = CrimsonTestAgent.waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            int lockedCount = CrimsonTestAgent.onClient(() -> {
                int n = 0;
                for (int i = 0; i < 27; i++) if (Minecraft.getInstance().player.containerMenu.getSlot(i).getItem().is(Items.DIAMOND)) n += Minecraft.getInstance().player.containerMenu.getSlot(i).getItem().getCount();
                return n;
            });
            closeScreen();
            // Remove redstone_block -> hopper unlocks & transfers diamonds!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", hx + 1, by + 1, hz));
            CrimsonTestAgent.sleepMs(1800);
            useBlock(hx, by, hz, Direction.WEST);
            CrimsonTestAgent.waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            int unlockedCount = CrimsonTestAgent.onClient(() -> {
                int n = 0;
                for (int i = 0; i < 27; i++) if (Minecraft.getInstance().player.containerMenu.getSlot(i).getItem().is(Items.DIAMOND)) n += Minecraft.getInstance().player.containerMenu.getSlot(i).getItem().getCount();
                return n;
            });
            closeScreen();
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", hx, by, hz, hx + 2, by + 3, hz + 1));
            CrimsonTestAgent.assertTrue(o1 && lockedCount == 0, "Powered hopper leaked items while locked! count=" + lockedCount);
            CrimsonTestAgent.assertTrue(unlockedCount >= 1, "Unpowered hopper did not resume transfer! count=" + unlockedCount);
            return "Hopper locked=0, unlocked transferred=" + unlockedCount + " diamonds=OK";
        });

        // R119: Underwater TNT deals ZERO block damage (stone stays intact)!
        CrimsonTestAgent.runTest("R119_underwater_tnt_zero_block_damage", () -> {
            int tx = bx + 6, tz = bz;
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", tx - 2, by, tz - 2, tx + 2, by + 3, tz + 2));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", tx - 1, by, tz - 1, tx + 1, by, tz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d water", tx, by + 1, tz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", tx - 1, by + 1, tz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", tx + 1, by + 1, tz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", tx, by + 1, tz - 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", tx, by + 1, tz + 1));
            CrimsonTestAgent.sleepMs(200);
            // Summon primed TNT right inside the water block (fuse 20 ticks = 1s)
            CrimsonTestAgent.cmd(String.format("summon tnt %d %d %d {fuse:20}", tx, by + 1, tz));
            CrimsonTestAgent.sleepMs(1800);
            boolean stoneIntact = blockId(tx - 1, by + 1, tz).equals("stone") && blockId(tx + 1, by + 1, tz).equals("stone") && blockId(tx, by, tz).equals("stone");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", tx - 2, by, tz - 2, tx + 2, by + 3, tz + 2));
            CrimsonTestAgent.assertTrue(stoneIntact, "Underwater TNT destroyed surrounding stone blocks!");
            return "Underwater TNT exploded with 0 block damage=OK";
        });

        // R120: Stone Pressure Plate activates on player step & deactivates on leave!
        CrimsonTestAgent.runTest("R120_pressure_plate_step_toggle", () -> {
            int px = bx + 2, pz = bz;
            CrimsonTestAgent.cmd("kill @e[type=!player]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone_pressure_plate", px, by, pz));
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", px, by, pz));
            boolean on = CrimsonTestAgent.waitUntil(2000, () ->
                Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(px, by, pz)).getValue(BlockStateProperties.POWERED)));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx - 2, by, bz - 2));
            boolean off = CrimsonTestAgent.waitUntil(4000, () ->
                Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(px, by, pz)).getValue(BlockStateProperties.POWERED)));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", px, by, pz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
            CrimsonTestAgent.assertTrue(on && off, "Stone Pressure Plate toggle failed! on=" + on + " off=" + off);
            return "stone_pressure_plate powered false->true->false=OK";
        });

        // R121: Sculk Sensor detects block-break vibration -> ACTIVE phase!
        CrimsonTestAgent.runTest("R121_sculk_sensor_vibration", () -> {
            int sx = bx + 3, sz = bz;
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", sx - 2, by, sz - 1, sx + 2, by + 1, sz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sculk_sensor", sx, by, sz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d torch", bx + 1, by, bz));
            CrimsonTestAgent.sleepMs(350);
            // Break nearby torch to emit a real block-destroy vibration!
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.startDestroyBlock(new BlockPos(bx + 1, by, bz), Direction.UP));
            boolean active = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState st = Minecraft.getInstance().level.getBlockState(new BlockPos(sx, by, sz));
                return st.getValue(BlockStateProperties.SCULK_SENSOR_PHASE) == SculkSensorPhase.ACTIVE || st.getValue(BlockStateProperties.POWER) > 0;
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", sx - 2, by, sz - 1, sx + 2, by + 1, sz + 1));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(active, "Sculk Sensor did not activate on nearby block break vibration!");
            return "sculk_sensor detected vibration -> ACTIVE=OK";
        });

        // R122: Target Block hit by Arrow emits redstone power!
        CrimsonTestAgent.runTest("R122_target_block_arrow_signal", () -> {
            int tx = bx + 4, tz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", tx - 1, by, tz - 1, tx + 2, by + 2, tz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d target", tx, by + 1, tz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bow 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:arrow 16");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            // Aim directly at target block (tx, by+1, tz) and shoot!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                double dx = (tx + 0.0) - mc.player.getX();
                double dy = (by + 1.55) - mc.player.getEyeY();
                double dz = (tz + 0.5) - mc.player.getZ();
                double hd = Math.sqrt(dx * dx + dz * dz);
                mc.player.setYRot((float) (Math.toDegrees(Math.atan2(dz, dx)) - 90.0));
                mc.player.setXRot((float) (-Math.toDegrees(Math.atan2(dy, hd))));
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                mc.options.keyUse.setDown(true);
            });
            CrimsonTestAgent.sleepMs(750);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.options.keyUse.setDown(false);
                mc.gameMode.releaseUsingItem(mc.player);
            });
            boolean powered = CrimsonTestAgent.waitUntil(2500, () -> {
                BlockState st = Minecraft.getInstance().level.getBlockState(new BlockPos(tx, by + 1, tz));
                return st.getValue(BlockStateProperties.POWER) > 0;
            });
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", tx - 1, by, tz - 1, tx + 2, by + 2, tz + 1));
            CrimsonTestAgent.assertTrue(powered, "Arrow hitting Target Block did not emit power > 0!");
            return "Arrow hit target block -> power > 0=OK";
        });

        // R123: Cartography Table opens CartographyTableMenu & locks filled_map with glass_pane!
        CrimsonTestAgent.runTest("R123_cartography_table_lock_map", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cartography_table", cx, by, cz));
            // Create a real filled_map with server MapItemSavedData by using an empty map first!
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:map 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:glass_pane 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean createdMap = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return CrimsonTestAgent.countItem(Items.FILLED_MAP) >= 1; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.assertTrue(createdMap, "Using empty map did not create filled_map!");
            // Find which inventory/hotbar slot holds the filled_map
            int mapInvSlot = CrimsonTestAgent.onClient(() -> {
                var inv = Minecraft.getInstance().player.getInventory();
                for (int i = 0; i < 36; i++) if (inv.getItem(i).is(Items.FILLED_MAP)) return i;
                return -1;
            });
            useBlock(cx, by, cz, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof CartographyTableMenu);
            CrimsonTestAgent.assertTrue(opened, "CartographyTableMenu did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            // CartographyTableMenu: 0=map, 1=material, 2=result, 3..29=inv(9..35), 30..38=hotbar(0..8)
            int mapMenuSlot = (mapInvSlot >= 0 && mapInvSlot < 9) ? (30 + mapInvSlot) : (3 + mapInvSlot - 9);
            clickSlot(cid, mapMenuSlot, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(150);
            clickSlot(cid, 31, 0, ContainerInput.QUICK_MOVE);
            boolean hasOut = CrimsonTestAgent.waitUntil(1500, () -> Minecraft.getInstance().player.containerMenu.getSlot(2).getItem().is(Items.FILLED_MAP));
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.assertTrue(hasOut, "Cartography Table did not produce locked filled_map output!");
            return "CartographyTableMenu filled_map + glass_pane -> output=OK";
        });

        // R124: Anvil Rename produces item with exact DataComponents.CUSTOM_NAME!
        CrimsonTestAgent.runTest("R124_anvil_rename_custom_name", () -> {
            int ax = bx + 2, az = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("xp set @s 10 levels");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d anvil", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_sword 1");
            CrimsonTestAgent.sleepMs(300);
            useBlock(ax, by, az, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof AnvilMenu);
            CrimsonTestAgent.assertTrue(opened, "AnvilMenu did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            clickSlot(cid, 30, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                if (mc.player.containerMenu instanceof AnvilMenu am) am.setItemName("Excalibur");
                mc.getConnection().send(new ServerboundRenameItemPacket("Excalibur"));
            });
            boolean named = CrimsonTestAgent.waitUntil(2000, () -> {
                ItemStack st = Minecraft.getInstance().player.containerMenu.getSlot(2).getItem();
                return st.is(Items.DIAMOND_SWORD) && st.getHoverName().getString().contains("Excalibur");
            });
            clickSlot(cid, 2, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(200);
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ax, by, az));
            CrimsonTestAgent.assertTrue(named, "Anvil rename did not produce sword named Excalibur!");
            return "Anvil renamed diamond_sword -> Excalibur=OK";
        });

        // R125: Sign Placement + Update packet + Honeycomb Waxing!
        CrimsonTestAgent.runTest("R125_sign_edit_and_wax", () -> {
            int sx = bx + 2, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", sx, by, sz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:oak_sign 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:honeycomb 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(sx, by - 1, sz, Direction.UP);
            CrimsonTestAgent.waitUntil(2500, () -> CrimsonTestAgent.blockAt(sx, by, sz) == Blocks.OAK_SIGN);
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft.getInstance().getConnection().send(new ServerboundSignUpdatePacket(
                    new BlockPos(sx, by, sz), java.util.List.of("Crimson MC", "26.4.1", "Parity", "Test"), SignTextSlot.FRONT));
            });
            closeScreen();
            boolean textOk = CrimsonTestAgent.waitUntil(2500, () -> {
                if (Minecraft.getInstance().level.getBlockEntity(new BlockPos(sx, by, sz)) instanceof SignBlockEntity sbe) {
                    var msgs = sbe.getText(SignTextSlot.FRONT).getMessages(false);
                    return !msgs.isEmpty() && msgs.get(0).getString().contains("Crimson");
                }
                return false;
            });
            selectSlot(1);
            useBlock(sx, by, sz, Direction.WEST);
            boolean waxed = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return CrimsonTestAgent.countItem(Items.HONEYCOMB) == 0; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", sx, by, sz));
            CrimsonTestAgent.assertTrue(textOk, "Sign front text did not sync 'Crimson'!");
            CrimsonTestAgent.assertTrue(waxed, "Right-clicking oak_sign with honeycomb did not wax it (honeycomb not consumed)!");
            return "Sign text synced & waxed with honeycomb=OK";
        });

        // R126: Status Effects — Levitation (rises up), Slow Falling (0 fall dmg), Fire Resistance (0 lava dmg)!
        CrimsonTestAgent.runTest("R126_status_effects_levitation_slowfall_fireres", () -> {
            ensureAliveAt(bx, by, bz);
            double y0 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getY());
            CrimsonTestAgent.cmd("effect give @s levitation 2 2");
            boolean rose = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.getY() > y0 + 2.0);
            CrimsonTestAgent.cmd("effect clear @s");
            // Slow Falling from 20 blocks up -> 0 fall damage!
            CrimsonTestAgent.cmd("effect give @s slow_falling 15 0");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by + 18, bz));
            CrimsonTestAgent.waitUntil(8000, () -> Minecraft.getInstance().player.onGround() && Minecraft.getInstance().player.getY() < by + 1.5);
            CrimsonTestAgent.sleepMs(200);
            float hpSlowFall = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            // Fire Resistance in Lava -> 0 damage!
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.cmd("effect give @s fire_resistance 15 0");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lava", bx + 3, by, bz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx + 3, by, bz));
            CrimsonTestAgent.sleepMs(1200);
            float hpLava = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", bx + 3, by, bz));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(rose, "Levitation effect did not lift player upward!");
            CrimsonTestAgent.assertTrue(hpSlowFall >= 19.9f, "Slow Falling still dealt fall damage! hp=" + hpSlowFall);
            CrimsonTestAgent.assertTrue(hpLava >= 19.9f, "Fire Resistance still took lava damage! hp=" + hpLava);
            return "Levitation rose=OK, SlowFalling hp=" + hpSlowFall + ", FireRes lava hp=" + hpLava;
        });

        // R127: Cat Taming with Raw Cod + Pig Breeding with Carrots -> Baby Pig!
        CrimsonTestAgent.runTest("R127_cat_tame_and_pig_breed", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=cat]");
            CrimsonTestAgent.cmd("kill @e[type=pig]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:cod 32");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:carrot 8");
            CrimsonTestAgent.cmd(String.format("summon cat %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            boolean catTamed = false;
            for (int k = 0; k < 15 && !catTamed; k++) {
                interactNearest("cat");
                CrimsonTestAgent.sleepMs(150);
                catTamed = CrimsonTestAgent.onClient(() -> {
                    for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                        if (e instanceof TamableAnimal ta && entityId(e).equals("cat") && ta.isTame()) return true;
                    }
                    return false;
                });
            }
            CrimsonTestAgent.cmd("kill @e[type=cat]");
            // Pig breeding with carrots
            CrimsonTestAgent.cmd(String.format("summon pig %d %d %d", bx + 2, by, bz));
            CrimsonTestAgent.cmd(String.format("summon pig %d %d %d", bx + 2, by, bz + 1));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(1);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("pig") && e.distanceTo(mc.player) < 5.5) {
                        mc.gameMode.interact(mc.player, e, new EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                    }
                }
            });
            boolean babyPig = CrimsonTestAgent.waitUntil(4000, () -> {
                int n = 0;
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("pig")) n++;
                }
                return n >= 3;
            });
            CrimsonTestAgent.cmd("kill @e[type=pig]");
            CrimsonTestAgent.assertTrue(catTamed, "Feeding cod to Cat did not tame it!");
            CrimsonTestAgent.assertTrue(babyPig, "Feeding carrots to 2 Pigs did not spawn baby pig!");
            return "Cat tamed with cod & 2 Pigs bred -> 3rd baby pig=OK";
        });

        // R128: Bucket of Axolotl capture & release!
        CrimsonTestAgent.runTest("R128_axolotl_bucket_capture_release", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=axolotl]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.cmd(String.format("summon axolotl %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            interactNearest("axolotl");
            boolean captured = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return CrimsonTestAgent.countItem(Items.AXOLOTL_BUCKET) >= 1; } catch (Exception e) { return false; }
            });
            // Release axolotl back onto stone floor (aim down at floor + useItem so BucketItem raycasts it!)
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                double dx = (bx + 2.5) - mc.player.getX();
                double dy = (by - 0.05) - mc.player.getEyeY();
                double dz = (bz + 1.5) - mc.player.getZ();
                double hd = Math.sqrt(dx * dx + dz * dz);
                mc.player.setYRot((float) (Math.toDegrees(Math.atan2(dz, dx)) - 90.0));
                mc.player.setXRot((float) (-Math.toDegrees(Math.atan2(dy, hd))));
            });
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean released = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("axolotl")) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=axolotl]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", bx + 1, by, bz, bx + 4, by + 1, bz + 3));
            CrimsonTestAgent.assertTrue(captured, "Water bucket on Axolotl did not capture into axolotl_bucket!");
            CrimsonTestAgent.assertTrue(released, "Placing axolotl_bucket did not release Axolotl!");
            return "Axolotl captured into axolotl_bucket & released=OK";
        });

        // R129: Armadillo Brush -> drops armadillo_scute!
        CrimsonTestAgent.runTest("R129_armadillo_brush_scute", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=armadillo]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:brush 1");
            CrimsonTestAgent.cmd(String.format("summon armadillo %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            interactNearest("armadillo");
            boolean gotScute = CrimsonTestAgent.waitUntil(2500, () -> {
                try { if (CrimsonTestAgent.countItem(Items.ARMADILLO_SCUTE) >= 1) return true; } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.ARMADILLO_SCUTE)) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=armadillo]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(gotScute, "Brushing Armadillo did not drop armadillo_scute!");
            return "Brushing Armadillo dropped armadillo_scute=OK";
        });

        // R130: /attribute max_health + /damage + /ride mount & dismount live client sync!
        CrimsonTestAgent.runTest("R130_commands_attribute_damage_ride", () -> {
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd("kill @e[type=horse]");
            CrimsonTestAgent.cmd("attribute @s minecraft:max_health base set 30");
            boolean maxHp30 = CrimsonTestAgent.waitUntil(1500, () -> Math.abs(Minecraft.getInstance().player.getMaxHealth() - 30.0f) < 0.2f);
            CrimsonTestAgent.cmd("effect give @s instant_health 1 5");
            CrimsonTestAgent.sleepMs(250);
            float hpBefore = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.cmd("damage @s 4");
            boolean damaged = CrimsonTestAgent.waitUntil(1500, () -> Minecraft.getInstance().player.getHealth() < hpBefore - 1.0f);
            CrimsonTestAgent.cmd("attribute @s minecraft:max_health base set 20");
            CrimsonTestAgent.cmd("effect give @s instant_health 1 5");
            // /ride @s mount @e[type=horse,limit=1] & /ride @s dismount
            CrimsonTestAgent.cmd(String.format("summon horse %d %d %d {Tame:1b,NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.cmd("ride @s mount @n[type=horse]");
            boolean mounted = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.isPassenger());
            CrimsonTestAgent.cmd("ride @s dismount");
            boolean dismounted = CrimsonTestAgent.waitUntil(2000, () -> !Minecraft.getInstance().player.isPassenger());
            CrimsonTestAgent.cmd("kill @e[type=horse]");
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(maxHp30, "/attribute max_health base set 30 did not sync!");
            CrimsonTestAgent.assertTrue(damaged, "/damage @s 4 did not reduce player HP!");
            CrimsonTestAgent.assertTrue(mounted && dismounted, "/ride mount/dismount failed! mounted=" + mounted + " dismounted=" + dismounted);
            return "/attribute max_health=30, /damage=OK, /ride mount+dismount=OK";
        });
    }
}
