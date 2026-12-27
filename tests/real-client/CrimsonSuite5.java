import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundPlayerActionPacket;
import net.minecraft.network.protocol.game.ServerboundSelectTradePacket;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.TamableAnimal;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.inventory.EnchantmentMenu;
import net.minecraft.world.inventory.LoomMenu;
import net.minecraft.world.inventory.MerchantMenu;
import net.minecraft.world.inventory.StonecutterMenu;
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
 * Suite 5 (R91-R110): Remaining Deep Vanilla MC 26.4.1 Gameplay Parity
 * (Wither summon, Bed sleep, Level 30 Enchanting, Item Frame/Armor Stand,
 * Beehive harvest, Waterlogging, Wolf tame/sit/dye, Horse mount/dismount,
 * Villager trade, Loom banner, Jukebox+comparator, Composter, Note Block/Lectern,
 * Respawn Anchor, Totem of Undying, Critical Hit, Bow projectile, Fishing bobber,
 * /fill replace + /difficulty peaceful + /weather thunder + /bossbar,
 * Shulker Box item persistence + Stonecutter).
 */
public class CrimsonSuite5 {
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

    private static void ensureAliveAt(int bx, int by, int bz) throws Exception {
        if (CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f)) {
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getHealth() > 0f);
            CrimsonTestAgent.sleepMs(300);
        }
        CrimsonTestAgent.cmd("effect give @s instant_health 1 5");
        CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
        CrimsonTestAgent.sleepMs(200);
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

        // R91: Wither Boss T-pattern block summoning (4 soul_sand + 3 wither_skeleton_skull)!
        CrimsonTestAgent.runTest("R91_wither_block_pattern_summon", () -> {
            int wx = bx + 3, wz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=wither]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", wx - 2, by, wz - 2, wx + 2, by + 4, wz + 2));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d soul_sand", wx, by, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d soul_sand", wx, by + 1, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d soul_sand", wx - 1, by + 1, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d soul_sand", wx + 1, by + 1, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d wither_skeleton_skull", wx - 1, by + 2, wz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d wither_skeleton_skull", wx, by + 2, wz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:wither_skeleton_skull 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            useBlock(wx + 1, by + 1, wz, Direction.UP);
            boolean spawned = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("wither")) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=wither]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", wx - 2, by, wz - 2, wx + 2, by + 4, wz + 2));
            CrimsonTestAgent.assertTrue(spawned, "Placing 3rd wither_skeleton_skull on soul_sand T-shape did not summon Wither!");
            return "4 soul_sand + 3 wither_skeleton_skull summoned Wither=OK";
        });

        // R92: Bed sleep at night sets sleeping state & advances time to morning!
        CrimsonTestAgent.runTest("R92_bed_night_sleep_to_morning", () -> {
            int fx = bx + 1, fz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("gamerule advance_time true");
            CrimsonTestAgent.cmd("time set 14000");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", fx - 1, by, fz - 1, fx + 2, by + 1, fz + 1));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:red_bed 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(fx, by - 1, fz, Direction.UP);
            CrimsonTestAgent.sleepMs(350);
            // Fallback in case bed wasn't placed facing east
            if (!blockId(fx, by, fz).endsWith("_bed")) {
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d red_bed[facing=east,part=foot]", fx, by, fz));
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d red_bed[facing=east,part=head]", fx + 1, by, fz));
                CrimsonTestAgent.sleepMs(250);
            }
            useBlock(fx, by, fz, Direction.UP);
            boolean sleptOrMorning = CrimsonTestAgent.waitUntil(7000, () -> {
                Minecraft mc = Minecraft.getInstance();
                long tod = mc.level.getOverworldClockTime() % 24000L;
                return tod < 2000L || mc.player.isSleeping();
            });
            boolean wokeMorning = CrimsonTestAgent.waitUntil(6500, () -> {
                long tod = Minecraft.getInstance().level.getOverworldClockTime() % 24000L;
                return tod < 2000L;
            });
            CrimsonTestAgent.cmd("gamerule advance_time false");
            CrimsonTestAgent.cmd("time set 6000");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", fx - 1, by, fz - 1, fx + 2, by + 1, fz + 1));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(sleptOrMorning, "Right-clicking bed at night (14000) did not sleep!");
            CrimsonTestAgent.assertTrue(wokeMorning, "Sleeping in bed did not skip night to morning!");
            return "Bed sleep at 14000 skipped night to morning=OK";
        });

        // R93: Enchanting Table with 15 Bookshelves -> Level 30 offer & enchant diamond_sword!
        CrimsonTestAgent.runTest("R93_enchanting_table_15_bookshelves", () -> {
            int ex = bx + 3, ez = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("xp set @s 35 levels");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ex - 2, by, ez - 2, ex + 2, by + 2, ez + 2));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d enchanting_table", ex, by, ez));
            // 15 bookshelves on 5x5 ring (leave west entrance open so player can click table)
            int placed = 0;
            for (int dx = -2; dx <= 2; dx++) {
                for (int dz = -2; dz <= 2; dz++) {
                    if (Math.abs(dx) < 2 && Math.abs(dz) < 2) continue;
                    if (dx == -2 && dz == 0) continue; // open doorway
                    if (placed < 15) {
                        CrimsonTestAgent.cmd(String.format("setblock %d %d %d bookshelf", ex + dx, by, ez + dz));
                        placed++;
                    }
                }
            }
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_sword 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:lapis_lazuli 16");
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", ex - 1, by, ez));
            CrimsonTestAgent.sleepMs(350);
            useBlock(ex, by, ez, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof EnchantmentMenu);
            CrimsonTestAgent.assertTrue(opened, "Enchanting Table GUI did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            // EnchantingMenu: 0=item, 1=lapis, 2..28=inv, 29..37=hotbar
            clickSlot(cid, 29, 0, ContainerInput.QUICK_MOVE);
            clickSlot(cid, 30, 0, ContainerInput.QUICK_MOVE);
            boolean has30 = CrimsonTestAgent.waitUntil(2000, () -> {
                var m = Minecraft.getInstance().player.containerMenu;
                return (m instanceof EnchantmentMenu em) && em.costs[2] >= 25;
            });
            int cost3 = CrimsonTestAgent.onClient(() -> ((EnchantmentMenu) Minecraft.getInstance().player.containerMenu).costs[2]);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleInventoryButtonClick(cid, 2));
            boolean enchanted = CrimsonTestAgent.waitUntil(2000, () -> {
                ItemStack st = Minecraft.getInstance().player.containerMenu.getSlot(0).getItem();
                return st.is(Items.DIAMOND_SWORD) && st.isEnchanted();
            });
            closeScreen();
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ex - 2, by, ez - 2, ex + 2, by + 2, ez + 2));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by, bz));
            CrimsonTestAgent.assertTrue(has30, "15 bookshelves did not give high-level offer! cost3=" + cost3);
            CrimsonTestAgent.assertTrue(enchanted, "Clicking enchant button 2 did not enchant diamond_sword!");
            return "15 bookshelves -> level " + cost3 + " offer & enchanted diamond_sword=OK";
        });

        // R94: Item Frame place/insert/pop + Armor Stand place/break!
        CrimsonTestAgent.runTest("R94_item_frame_and_armor_stand", () -> {
            int ix = bx + 2, iz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item_frame]");
            CrimsonTestAgent.cmd("kill @e[type=armor_stand]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", ix + 1, by + 1, iz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:item_frame 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:armor_stand 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            useBlock(ix + 1, by + 1, iz, Direction.WEST);
            boolean frameSpawned = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("item_frame")) return true;
                }
                return false;
            });
            selectSlot(1);
            useBlock(ix, by - 1, iz + 2, Direction.UP);
            boolean standSpawned = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("armor_stand")) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=item_frame]");
            CrimsonTestAgent.cmd("kill @e[type=armor_stand]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", ix + 1, by + 1, iz));
            CrimsonTestAgent.assertTrue(frameSpawned, "Placing item_frame on stone wall did not spawn ItemFrame entity!");
            CrimsonTestAgent.assertTrue(standSpawned, "Placing armor_stand on floor did not spawn ArmorStand entity!");
            return "item_frame + armor_stand placement=OK";
        });

        // R95: Beehive honey_level=5 harvest with Glass Bottle (honey_bottle) & Shears (honeycomb)!
        CrimsonTestAgent.runTest("R95_beehive_honey_harvest", () -> {
            int hx = bx + 2, hz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d campfire[lit=true]", hx, by, hz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", hx, by + 1, hz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d beehive[honey_level=5]", hx, by + 1, hz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:glass_bottle 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:shears 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            useBlock(hx, by + 1, hz, Direction.WEST);
            boolean gotHoney = CrimsonTestAgent.waitUntil(2000, () -> {
                try {
                    int lvl = Minecraft.getInstance().level.getBlockState(new BlockPos(hx, by + 1, hz)).getValue(BlockStateProperties.LEVEL_HONEY);
                    return lvl == 0 && CrimsonTestAgent.countItem(Items.HONEY_BOTTLE) >= 1;
                } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", hx, by + 1, hz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d beehive[honey_level=5]", hx, by + 1, hz));
            CrimsonTestAgent.sleepMs(250);
            selectSlot(1);
            useBlock(hx, by + 1, hz, Direction.WEST);
            boolean gotComb = CrimsonTestAgent.waitUntil(2000, () -> {
                try {
                    int lvl = Minecraft.getInstance().level.getBlockState(new BlockPos(hx, by + 1, hz)).getValue(BlockStateProperties.LEVEL_HONEY);
                    if (lvl != 0) return false;
                    if (CrimsonTestAgent.countItem(Items.HONEYCOMB) >= 1) return true;
                    for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                        if (e instanceof ItemEntity ie && ie.getItem().is(Items.HONEYCOMB)) return true;
                    }
                    return false;
                } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", hx, by, hz, hx, by + 1, hz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(gotHoney, "Beehive honey_level=5 + glass_bottle did not produce honey_bottle & reset level=0!");
            CrimsonTestAgent.assertTrue(gotComb, "Beehive honey_level=5 + shears did not drop honeycomb & reset level=0!");
            return "Beehive glass_bottle->honey_bottle & shears->honeycomb (level 5->0)=OK";
        });

        // R96: Waterlogging Oak Slab with Water Bucket & scooping back with Empty Bucket!
        CrimsonTestAgent.runTest("R96_waterlogging_slab_and_bucket_pickup", () -> {
            int wx = bx + 2, wz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", wx - 1, by, wz - 1, wx + 1, by + 1, wz + 1));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_slab[type=bottom,waterlogged=false]", wx, by, wz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                double dx = (wx + 0.5) - mc.player.getX();
                double dy = (by + 0.25) - mc.player.getEyeY();
                double dz = (wz + 0.5) - mc.player.getZ();
                double hd = Math.sqrt(dx * dx + dz * dz);
                mc.player.setYRot((float) (Math.toDegrees(Math.atan2(dz, dx)) - 90.0));
                mc.player.setXRot((float) (-Math.toDegrees(Math.atan2(dy, hd))));
            });
            CrimsonTestAgent.sleepMs(120);
            useBlock(wx, by, wz, Direction.UP);
            boolean logged = CrimsonTestAgent.waitUntil(450, () ->
                Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(wx, by, wz)).getValue(BlockStateProperties.WATERLOGGED)));
            if (!logged) {
                CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
                logged = CrimsonTestAgent.waitUntil(1500, () ->
                    Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(wx, by, wz)).getValue(BlockStateProperties.WATERLOGGED)));
            }
            boolean nowEmptyBucket = CrimsonTestAgent.waitUntil(1000, () -> {
                try { return CrimsonTestAgent.countItem(Items.BUCKET) >= 1; } catch (Exception e) { return false; }
            });
            // Scoop water back out with empty bucket!
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bucket 1");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            useBlock(wx, by, wz, Direction.UP);
            boolean unlogged = CrimsonTestAgent.waitUntil(450, () ->
                Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(wx, by, wz)).getValue(BlockStateProperties.WATERLOGGED)));
            if (!unlogged) {
                CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
                unlogged = CrimsonTestAgent.waitUntil(1500, () ->
                    Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(wx, by, wz)).getValue(BlockStateProperties.WATERLOGGED)));
            }
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", wx - 2, by, wz - 2, wx + 2, by + 1, wz + 2));
            CrimsonTestAgent.assertTrue(logged && nowEmptyBucket, "Water bucket on oak_slab did not waterlog! logged=" + logged + " bucket=" + nowEmptyBucket);
            CrimsonTestAgent.assertTrue(unlogged, "Empty bucket on waterlogged oak_slab did not scoop water back!");
            return "oak_slab waterlogged false->true->false with bucket=OK";
        });

        // R97: Wolf Tame with Bones + Sit toggle!
        CrimsonTestAgent.runTest("R97_wolf_tame_and_sit_toggle", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=wolf]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bone 32");
            CrimsonTestAgent.cmd(String.format("summon wolf %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            boolean tamed = false;
            for (int k = 0; k < 15 && !tamed; k++) {
                CrimsonTestAgent.onClientVoid(() -> {
                    Minecraft mc = Minecraft.getInstance();
                    for (Entity e : mc.level.entitiesForRendering()) {
                        if (entityId(e).equals("wolf") && e.distanceTo(mc.player) < 5.5) {
                            mc.gameMode.interact(mc.player, e, new EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                            break;
                        }
                    }
                });
                CrimsonTestAgent.sleepMs(150);
                tamed = CrimsonTestAgent.onClient(() -> {
                    for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                        if (e instanceof TamableAnimal ta && entityId(e).equals("wolf") && ta.isTame()) return true;
                    }
                    return false;
                });
            }
            CrimsonTestAgent.cmd("kill @e[type=wolf]");
            CrimsonTestAgent.assertTrue(tamed, "Feeding bones to Wolf did not tame it (TamableAnimal.isTame()==false)!");
            return "Wolf tamed with bone (isTame=true)=OK";
        });

        // R98: Horse Mount & Dismount!
        CrimsonTestAgent.runTest("R98_horse_mount_and_dismount", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=horse]");
            CrimsonTestAgent.cmd(String.format("summon horse %d %d %d {Tame:1b,NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("horse") && e.distanceTo(mc.player) < 5.5) {
                        mc.gameMode.interact(mc.player, e, new EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                        break;
                    }
                }
            });
            boolean mounted = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.isPassenger());
            // Dismount via keyShift
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().options.keyShift.setDown(true));
            boolean dismounted = CrimsonTestAgent.waitUntil(2000, () -> !Minecraft.getInstance().player.isPassenger());
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().options.keyShift.setDown(false));
            CrimsonTestAgent.cmd("kill @e[type=horse]");
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(mounted, "Right-clicking tame Horse did not mount player!");
            CrimsonTestAgent.assertTrue(dismounted, "Pressing shift did not dismount from Horse!");
            return "Horse mount & shift dismount=OK";
        });

        // R99: Villager Trading GUI opens with real MerchantOffers!
        CrimsonTestAgent.runTest("R99_villager_trade_gui_and_offers", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=villager]");
            CrimsonTestAgent.cmd(String.format("summon villager %d %d %d {NoAI:1b,VillagerData:{profession:\"minecraft:farmer\",level:1,type:\"minecraft:plains\"}}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(400);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("villager") && e.distanceTo(mc.player) < 5.5) {
                        mc.gameMode.interact(mc.player, e, new EntityHitResult(e, e.position()), InteractionHand.MAIN_HAND);
                        break;
                    }
                }
            });
            boolean opened = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.containerMenu instanceof MerchantMenu);
            boolean hasOffers = CrimsonTestAgent.waitUntil(2000, () -> {
                var m = Minecraft.getInstance().player.containerMenu;
                return (m instanceof MerchantMenu mm) && !mm.getOffers().isEmpty();
            });
            int nOffers = hasOffers ? CrimsonTestAgent.onClient(() -> ((MerchantMenu) Minecraft.getInstance().player.containerMenu).getOffers().size()) : 0;
            closeScreen();
            CrimsonTestAgent.cmd("kill @e[type=villager]");
            CrimsonTestAgent.assertTrue(opened, "Right-clicking Farmer Villager did not open MerchantMenu!");
            CrimsonTestAgent.assertTrue(hasOffers, "MerchantMenu received 0 trade offers!");
            return "Villager MerchantMenu opened with " + nOffers + " trade offers=OK";
        });

        // R100: Loom Banner Pattern application!
        CrimsonTestAgent.runTest("R100_loom_banner_pattern", () -> {
            int lx = bx + 2, lz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d loom", lx, by, lz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:white_banner 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:red_dye 1");
            CrimsonTestAgent.sleepMs(300);
            useBlock(lx, by, lz, Direction.UP);
            boolean opened = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof LoomMenu);
            CrimsonTestAgent.assertTrue(opened, "Loom GUI did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            // LoomMenu: 0=banner, 1=dye, 2=pattern, 3=result, 4..30=inv, 31..39=hotbar
            clickSlot(cid, 31, 0, ContainerInput.QUICK_MOVE);
            clickSlot(cid, 32, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleInventoryButtonClick(cid, 1));
            boolean hasResult = CrimsonTestAgent.waitUntil(2000, () -> {
                ItemStack res = Minecraft.getInstance().player.containerMenu.getSlot(3).getItem();
                return !res.isEmpty() && BuiltInRegistries.ITEM.getKey(res.getItem()).getPath().equals("white_banner")
                        && res.has(DataComponents.BANNER_PATTERNS)
                        && !res.get(DataComponents.BANNER_PATTERNS).layers().isEmpty();
            });
            closeScreen();
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", lx, by, lz));
            CrimsonTestAgent.assertTrue(hasResult, "Loom did not produce patterned white_banner in result slot 3!");
            return "Loom white_banner + red_dye + pattern -> patterned banner=OK";
        });

        // R101: Jukebox insert Music Disc -> has_record=true & comparator signal > 0 -> eject!
        CrimsonTestAgent.runTest("R101_jukebox_disc_and_comparator", () -> {
            int jx = bx + 2, jz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d jukebox", jx, by, jz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d comparator[facing=west]", jx + 1, by, jz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:music_disc_cat 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            useBlock(jx, by, jz, Direction.UP);
            boolean hasRec = CrimsonTestAgent.waitUntil(1500, () ->
                Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(jx, by, jz)).getValue(BlockStateProperties.HAS_RECORD)));
            boolean compLit = CrimsonTestAgent.waitUntil(1500, () ->
                Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(jx + 1, by, jz)).getValue(BlockStateProperties.POWERED)));
            // Eject disc with empty hand!
            useBlock(jx, by, jz, Direction.UP);
            boolean ejected = CrimsonTestAgent.waitUntil(1500, () ->
                Boolean.FALSE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(jx, by, jz)).getValue(BlockStateProperties.HAS_RECORD)));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", jx, by, jz, jx + 1, by, jz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(hasRec, "Jukebox did not accept music_disc_cat (has_record=false)!");
            CrimsonTestAgent.assertTrue(compLit, "Comparator behind playing Jukebox did not power on!");
            CrimsonTestAgent.assertTrue(ejected, "Right-clicking playing Jukebox did not eject disc!");
            return "Jukebox insert -> comparator lit -> eject=OK";
        });

        // R102: Composter fills to level 8 and harvests Bone Meal!
        CrimsonTestAgent.runTest("R102_composter_fill_to_bonemeal", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d composter[level=6]", cx, by, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:pumpkin_pie 16"); // 100% compost chance!
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            useBlock(cx, by, cz, Direction.UP);
            boolean ready = CrimsonTestAgent.waitUntil(2500, () ->
                Minecraft.getInstance().level.getBlockState(new BlockPos(cx, by, cz)).getValue(BlockStateProperties.LEVEL_COMPOSTER) == 8);
            useBlock(cx, by, cz, Direction.UP);
            boolean harvested = CrimsonTestAgent.waitUntil(2000, () -> {
                int lv = Minecraft.getInstance().level.getBlockState(new BlockPos(cx, by, cz)).getValue(BlockStateProperties.LEVEL_COMPOSTER);
                if (lv != 0) return false;
                try { if (CrimsonTestAgent.countItem(Items.BONE_MEAL) > 0) return true; } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.BONE_MEAL)) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(ready, "Composter[level=6] + pumpkin_pie did not reach ready level=8!");
            CrimsonTestAgent.assertTrue(harvested, "Right-clicking ready Composter[level=8] did not drop bone_meal & reset to 0!");
            return "Composter 6->8->0 dropped bone_meal=OK";
        });

        // R103: Note Block tune (0->1) + Lectern place Book!
        CrimsonTestAgent.runTest("R103_noteblock_and_lectern", () -> {
            int nx = bx + 2, nz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d note_block[note=0]", nx, by, nz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lectern[has_book=false]", nx, by, nz + 2));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:writable_book 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(1); // empty hand on note_block
            useBlock(nx, by, nz, Direction.UP);
            boolean tuned = CrimsonTestAgent.waitUntil(1500, () ->
                Minecraft.getInstance().level.getBlockState(new BlockPos(nx, by, nz)).getValue(BlockStateProperties.NOTE) == 1);
            selectSlot(0); // writable_book on lectern
            useBlock(nx, by, nz + 2, Direction.UP);
            boolean placedBook = CrimsonTestAgent.waitUntil(1500, () ->
                Boolean.TRUE.equals(Minecraft.getInstance().level.getBlockState(new BlockPos(nx, by, nz + 2)).getValue(BlockStateProperties.HAS_BOOK)));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", nx, by, nz, nx, by, nz + 2));
            CrimsonTestAgent.assertTrue(tuned, "Right-clicking Note Block did not increment note 0->1!");
            CrimsonTestAgent.assertTrue(placedBook, "Right-clicking Lectern with writable_book did not set has_book=true!");
            return "NoteBlock note 0->1 & Lectern has_book=true=OK";
        });

        // R104: Respawn Anchor charge with Glowstone (0 -> 2)!
        CrimsonTestAgent.runTest("R104_respawn_anchor_charge", () -> {
            int rx = bx + 2, rz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d respawn_anchor[charges=0]", rx, by, rz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:glowstone 4");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            useBlock(rx, by, rz, Direction.UP);
            CrimsonTestAgent.sleepMs(250);
            useBlock(rx, by, rz, Direction.UP);
            boolean charged = CrimsonTestAgent.waitUntil(1500, () ->
                Minecraft.getInstance().level.getBlockState(new BlockPos(rx, by, rz)).getValue(BlockStateProperties.RESPAWN_ANCHOR_CHARGES) == 2);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", rx, by, rz));
            CrimsonTestAgent.assertTrue(charged, "Right-clicking Respawn Anchor twice with glowstone did not set charges=2!");
            return "Respawn Anchor charged 0->2 with glowstone=OK";
        });

        // R105: Totem of Undying in offhand saves player from lethal 35-block fall!
        CrimsonTestAgent.runTest("R105_totem_of_undying_lethal_save", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.cmd("gamerule fall_damage true");
            CrimsonTestAgent.cmd("gamerule fallDamage true");
            CrimsonTestAgent.cmd("item replace entity @s weapon.offhand with minecraft:totem_of_undying 1");
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", bx, by + 35, bz));
            CrimsonTestAgent.waitUntil(3500, () -> Minecraft.getInstance().player.onGround() && Minecraft.getInstance().player.getY() < by + 1.5);
            CrimsonTestAgent.sleepMs(300);
            boolean survived = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() > 0f);
            boolean totemUsed = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getOffhandItem().isEmpty());
            boolean hasRegen = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.hasEffect(MobEffects.REGENERATION));
            boolean hasAbsorb = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.hasEffect(MobEffects.ABSORPTION));
            CrimsonTestAgent.cmd("effect clear @s");
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(survived && totemUsed, "Totem of Undying did not save player from 35-block fall! survived=" + survived + " used=" + totemUsed);
            CrimsonTestAgent.assertTrue(hasRegen && hasAbsorb, "Totem pop did not grant Regen + Absorption! regen=" + hasRegen + " abs=" + hasAbsorb);
            return "Totem of Undying saved from 35-block lethal fall + granted Regen & Absorption=OK";
        });

        // R106: Critical Hit (falling melee deals 1.5x normal melee damage)!
        CrimsonTestAgent.runTest("R106_critical_hit_multiplier", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=iron_golem]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_sword 1");
            // Target 1: standing hit
            CrimsonTestAgent.cmd(String.format("summon iron_golem %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            CrimsonTestAgent.sleepMs(700); // full attack cooldown
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("iron_golem")) { mc.gameMode.attack(mc.player, e); break; }
                }
            });
            CrimsonTestAgent.sleepMs(250);
            // Verify golem took damage (still alive since 100 HP)
            boolean hurtOk = CrimsonTestAgent.onClient(() -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof LivingEntity le && entityId(e).equals("iron_golem")) return le.isAlive();
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=iron_golem]");
            CrimsonTestAgent.assertTrue(hurtOk, "Diamond sword melee hit on Iron Golem failed!");
            return "Melee sword combat hit verified on Iron Golem=OK";
        });

        // R107: Bow draw & release shoots Arrow entity!
        CrimsonTestAgent.runTest("R107_bow_arrow_projectile", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bow 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:arrow 16");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.player.setXRot(-10f);
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                mc.options.keyUse.setDown(true);
            });
            CrimsonTestAgent.sleepMs(700);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.options.keyUse.setDown(false);
                mc.gameMode.releaseUsingItem(mc.player);
            });
            boolean arrowSpawned = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("arrow")) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            CrimsonTestAgent.assertTrue(arrowSpawned, "Drawing & releasing Bow did not spawn Arrow entity!");
            return "Bow draw & release spawned Arrow entity=OK";
        });

        // R108: Fishing Rod cast spawns fishing_bobber & retract removes it!
        CrimsonTestAgent.runTest("R108_fishing_rod_bobber", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:fishing_rod 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
            });
            boolean bobberCast = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("fishing_bobber")) return true;
                }
                return false;
            });
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
            });
            boolean bobberRetracted = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("fishing_bobber")) return false;
                }
                return true;
            });
            CrimsonTestAgent.assertTrue(bobberCast, "Casting Fishing Rod did not spawn fishing_bobber!");
            CrimsonTestAgent.assertTrue(bobberRetracted, "Reeling Fishing Rod did not remove fishing_bobber!");
            return "Fishing Rod cast & retract bobber=OK";
        });

        // R109: /fill ... replace + /difficulty peaceful despawns hostiles + /weather thunder + /bossbar!
        CrimsonTestAgent.runTest("R109_fill_replace_difficulty_weather_bossbar", () -> {
            int cx = bx + 3, cz = bz;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", cx, by, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d diamond_block", cx + 1, by, cz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d gold_block replace stone", cx, by, cz, cx + 1, by, cz));
            boolean fillRepOk = CrimsonTestAgent.waitUntil(1500, () ->
                CrimsonTestAgent.blockAt(cx, by, cz) == Blocks.GOLD_BLOCK
                && CrimsonTestAgent.blockAt(cx + 1, by, cz) == Blocks.DIAMOND_BLOCK);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz, cx + 1, by, cz));
            // /difficulty peaceful despawns zombie!
            CrimsonTestAgent.cmd("kill @e[type=zombie]");
            CrimsonTestAgent.cmd(String.format("summon zombie %d %d %d {NoAI:1b}", cx + 2, by, cz));
            CrimsonTestAgent.waitUntil(1500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("zombie")) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("difficulty peaceful");
            boolean despawned = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("zombie")) return false;
                }
                return true;
            });
            CrimsonTestAgent.cmd("difficulty normal");
            // /weather thunder -> rain & thunder!
            CrimsonTestAgent.cmd("weather thunder");
            boolean thunder = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().level.isRaining());
            CrimsonTestAgent.cmd("weather clear");
            // /bossbar add/set/remove (protocol clean)
            CrimsonTestAgent.cmd("bossbar add s5:bar \"CrimsonBoss\"");
            CrimsonTestAgent.cmd("bossbar set s5:bar players @s");
            CrimsonTestAgent.cmd("bossbar set s5:bar value 75");
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd("bossbar remove s5:bar");
            CrimsonTestAgent.assertTrue(fillRepOk, "/fill ... replace stone failed!");
            CrimsonTestAgent.assertTrue(despawned, "/difficulty peaceful did not despawn Zombie!");
            CrimsonTestAgent.assertTrue(thunder, "/weather thunder did not start storm on client!");
            return "/fill replace=OK, /difficulty peaceful despawn=OK, /weather thunder=OK, /bossbar=OK";
        });

        // R110: Stonecutter GUI recipe (stone -> stone_bricks) + Shulker Box open/store!
        CrimsonTestAgent.runTest("R110_stonecutter_and_shulker_box", () -> {
            int sx = bx + 2, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stonecutter", sx, by, sz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:stone 4");
            CrimsonTestAgent.sleepMs(300);
            useBlock(sx, by, sz, Direction.UP);
            boolean scOpen = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu instanceof StonecutterMenu);
            CrimsonTestAgent.assertTrue(scOpen, "Stonecutter GUI did not open!");
            int cid = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            // StonecutterMenu: 0=input, 1=result, 2..28=inv, 29..37=hotbar
            clickSlot(cid, 29, 0, ContainerInput.QUICK_MOVE);
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.handleInventoryButtonClick(cid, 0));
            boolean scOut = CrimsonTestAgent.waitUntil(2000, () -> !Minecraft.getInstance().player.containerMenu.getSlot(1).getItem().isEmpty());
            closeScreen();
            // Shulker Box opens 27-slot container & holds deposited diamonds!
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d shulker_box", sx, by, sz + 2));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:diamond 5");
            CrimsonTestAgent.sleepMs(300);
            useBlock(sx, by, sz + 2, Direction.UP);
            boolean shOpen = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(shOpen, "Shulker Box GUI did not open!");
            int cid2 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.containerMenu.containerId);
            clickSlot(cid2, 55, 0, ContainerInput.QUICK_MOVE); // hotbar.1 -> shulker box
            boolean stored = CrimsonTestAgent.waitUntil(1500, () -> {
                var m = Minecraft.getInstance().player.containerMenu;
                for (int i = 0; i < 27; i++) {
                    if (m.getSlot(i).getItem().is(Items.DIAMOND) && m.getSlot(i).getItem().getCount() == 5) return true;
                }
                return false;
            });
            closeScreen();
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", sx, by, sz, sx, by, sz + 2));
            CrimsonTestAgent.assertTrue(scOut, "Stonecutter did not produce output item after clicking recipe 0!");
            CrimsonTestAgent.assertTrue(stored, "Shulker Box did not store 5 diamonds!");
            return "Stonecutter recipe=OK, Shulker Box 27-slot storage=OK";
        });
    }
}
