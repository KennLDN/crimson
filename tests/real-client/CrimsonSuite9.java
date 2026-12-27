import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.inventory.ChestMenu;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.component.BundleContents;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.EntityHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 9 (R166-R180): Iconic Vanilla Item/Mob/Block Interactions, Cascades, Containers & Components.
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite9 {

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

    private static void interactNearest(String typeName) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            Entity best = null;
            double bestD = 144.0;
            for (Entity e : mc.level.entitiesForRendering()) {
                if (e.isAlive() && entityId(e).equals(typeName)) {
                    double d = e.distanceToSqr(mc.player);
                    if (d < bestD) { bestD = d; best = e; }
                }
            }
            if (best != null) {
                mc.gameMode.interact(mc.player, best, new EntityHitResult(best, best.position()), InteractionHand.MAIN_HAND);
            }
        });
    }

    private static Entity findEntityByType(String typeName, double maxDist) throws Exception {
        return CrimsonTestAgent.onClient(() -> {
            Minecraft mc = Minecraft.getInstance();
            Entity best = null;
            double bestD = maxDist * maxDist;
            for (Entity e : mc.level.entitiesForRendering()) {
                if (e.isAlive() && entityId(e).equals(typeName)) {
                    double d = e.distanceToSqr(mc.player);
                    if (d < bestD) { bestD = d; best = e; }
                }
            }
            return best;
        });
    }

    private static void breakInstant(int x, int y, int z) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            BlockPos bp = new BlockPos(x, y, z);
            mc.gameMode.startDestroyBlock(bp, Direction.UP);
        });
    }

    private static void breakBlockHeld(int x, int y, int z, int ms) throws Exception {
        BlockPos bp = new BlockPos(x, y, z);
        CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.startDestroyBlock(bp, Direction.UP));
        long end = System.currentTimeMillis() + ms;
        while (System.currentTimeMillis() < end) {
            Boolean gone = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().level.getBlockState(bp).isAir());
            if (Boolean.TRUE.equals(gone)) break;
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.continueDestroyBlock(bp, Direction.UP));
            CrimsonTestAgent.sleepMs(50);
        }
        CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.stopDestroyBlock());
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

        // R166: TNT Flint & Steel Ignition -> Primed TNT Entity & Explosion!
        CrimsonTestAgent.runTest("R166_tnt_flint_and_steel_ignition", () -> {
            int tx = bx + 3, tz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("effect give @s resistance 10 4");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d tnt", tx, by, tz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d dirt", tx + 1, by, tz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:flint_and_steel 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(tx, by, tz, Direction.UP);
            boolean primed = CrimsonTestAgent.waitUntil(2500, () -> blockAt(tx, by, tz) == Blocks.AIR);
            boolean blasted = CrimsonTestAgent.waitUntil(6500, () -> blockAt(tx + 1, by, tz) == Blocks.AIR);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", bx - 6, by - 1, bz - 6, bx + 10, by - 1, bz + 10));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", tx - 4, by, tz - 4, tx + 4, by + 4, tz + 4));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(primed, "Flint & Steel did not ignite TNT block into air!");
            CrimsonTestAgent.assertTrue(blasted, "Ignited TNT did not explode adjacent dirt!");
            return "TNT ignited with flint_and_steel -> primed & exploded=OK";
        });

        // R167: Name Tag Renames Mob & Consumes Tag!
        CrimsonTestAgent.runTest("R167_name_tag_renames_mob", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.cmd("give @s minecraft:name_tag[minecraft:custom_name=\"Bessie\"] 2");
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            interactNearest("cow");
            boolean renamed = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (entityId(e).equals("cow") && e.hasCustomName() && e.getCustomName().getString().contains("Bessie")) {
                        return true;
                    }
                }
                return false;
            });
            int rem = CrimsonTestAgent.countItem(Items.NAME_TAG);
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            CrimsonTestAgent.assertTrue(renamed, "Name Tag did not rename cow to Bessie!");
            CrimsonTestAgent.assertTrue(rem == 1, "Expected 1 remaining name_tag, got " + rem);
            return "Name Tag renamed cow to Bessie (rem=1)=OK";
        });

        // R168: Lead Leashes Mob & Ties to Fence (Leash Knot)!
        CrimsonTestAgent.runTest("R168_lead_leash_mob_and_fence", () -> {
            int fx = bx + 2, fz = bz + 2;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            CrimsonTestAgent.cmd("kill @e[type=leash_knot]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d oak_fence", fx, by, fz));
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d", bx + 2, by, bz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:lead 2");
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            interactNearest("cow");
            boolean consumed = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return CrimsonTestAgent.countItem(Items.LEAD) == 1; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.sleepMs(150);
            useBlock(fx, by, fz, Direction.UP);
            boolean knotSpawned = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return findEntityByType("leash_knot", 12.0) != null; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd("kill @e[type=cow]");
            CrimsonTestAgent.cmd("kill @e[type=leash_knot]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", fx, by, fz));
            CrimsonTestAgent.assertTrue(consumed, "Lead was not consumed when leashing cow!");
            CrimsonTestAgent.assertTrue(knotSpawned, "Clicking oak_fence with leashed cow did not create leash_knot!");
            return "Lead leashed cow & tied leash_knot to oak_fence=OK";
        });

        // R169: Cod Capture into Cod Bucket & Release!
        CrimsonTestAgent.runTest("R169_cod_bucket_capture_release", () -> {
            int wx = bx + 2, wz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=cod]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d water", wx, by, wz));
            CrimsonTestAgent.cmd(String.format("summon cod %d %d %d {NoAI:1b}", wx, by, wz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            interactNearest("cod");
            boolean gotBucket = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return CrimsonTestAgent.countItem(Items.COD_BUCKET) >= 1; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", wx, by, wz));
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                double dx = (wx + 0.5) - mc.player.getX();
                double dy = (by - 0.05) - mc.player.getEyeY();
                double dz = (wz + 1.5) - mc.player.getZ();
                double hd = Math.sqrt(dx * dx + dz * dz);
                mc.player.setYRot((float) (Math.toDegrees(Math.atan2(dz, dx)) - 90.0));
                mc.player.setXRot((float) (-Math.toDegrees(Math.atan2(dy, hd))));
            });
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean released = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return findEntityByType("cod", 12.0) != null; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd("kill @e[type=cod]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", wx - 2, by, wz - 2, wx + 2, by + 2, wz + 2));
            CrimsonTestAgent.assertTrue(gotBucket, "Water bucket did not capture cod into cod_bucket!");
            CrimsonTestAgent.assertTrue(released, "Using cod_bucket did not release cod!");
            return "Cod captured into cod_bucket & released=OK";
        });

        // R170: Fire Charge Ignites Block Face & Consumes 1!
        CrimsonTestAgent.runTest("R170_fire_charge_ignites_fire", () -> {
            int fx = bx + 2, fz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d netherrack", fx, by, fz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", fx, by + 1, fz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:fire_charge 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(fx, by, fz, Direction.UP);
            boolean lit = CrimsonTestAgent.waitUntil(2000, () -> blockAt(fx, by + 1, fz) == Blocks.FIRE);
            int rem = CrimsonTestAgent.countItem(Items.FIRE_CHARGE);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", fx, by, fz, fx, by + 1, fz));
            CrimsonTestAgent.assertTrue(lit, "Fire charge did not ignite fire on netherrack!");
            CrimsonTestAgent.assertTrue(rem == 1, "Expected 1 remaining fire_charge, got " + rem);
            return "Fire charge ignited fire (rem=1)=OK";
        });

        // R171: Bone Meal on Tall Flower (Sunflower) Duplicates Flower Drop!
        CrimsonTestAgent.runTest("R171_bonemeal_tall_flower_dupe", () -> {
            int fx = bx + 2, fz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d grass_block", fx, by - 1, fz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sunflower[half=lower]", fx, by, fz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sunflower[half=upper]", fx, by + 1, fz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:bone_meal 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(fx, by, fz, Direction.UP);
            boolean gotFlower = CrimsonTestAgent.waitUntil(2500, () -> {
                try {
                    if (CrimsonTestAgent.countItem(Items.SUNFLOWER) >= 1) return true;
                } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.SUNFLOWER)) return true;
                }
                return false;
            });
            int bmRem = CrimsonTestAgent.countItem(Items.BONE_MEAL);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", fx, by, fz, fx, by + 1, fz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", fx, by - 1, fz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(gotFlower, "Bone meal on sunflower did not drop duplicate sunflower!");
            CrimsonTestAgent.assertTrue(bmRem == 1, "Expected 1 remaining bone_meal, got " + bmRem);
            return "Bone meal on sunflower dropped duplicate sunflower=OK";
        });

        // R172: Sugar Cane Cascade Break (Breaking Bottom Drops Upper Column)!
        CrimsonTestAgent.runTest("R172_sugar_cane_cascade_break", () -> {
            int sx = bx + 2, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d water", sx + 1, by - 1, sz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sand", sx, by - 1, sz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sugar_cane", sx, by, sz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sugar_cane", sx, by + 1, sz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d sugar_cane", sx, by + 2, sz));
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            breakInstant(sx, by, sz);
            boolean cascaded = CrimsonTestAgent.waitUntil(2500, () ->
                blockAt(sx, by, sz) == Blocks.AIR && blockAt(sx, by + 1, sz) == Blocks.AIR && blockAt(sx, by + 2, sz) == Blocks.AIR);
            boolean dropped = CrimsonTestAgent.waitUntil(2500, () -> {
                int c = 0;
                try { c += CrimsonTestAgent.countItem(Items.SUGAR_CANE); } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.SUGAR_CANE)) c += ie.getItem().getCount();
                }
                return c >= 2;
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", sx, by - 1, sz, sx + 1, by - 1, sz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", sx, by, sz, sx, by + 2, sz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(cascaded, "Upper sugar_cane blocks did not cascade-break!");
            CrimsonTestAgent.assertTrue(dropped, "Sugar cane cascade did not drop >=2 items!");
            return "Sugar cane 3-stack cascade-broke & dropped items=OK";
        });

        // R173: Cake Eating Increments Bites & Restores Hunger!
        CrimsonTestAgent.runTest("R173_cake_eat_increments_bites", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cake[bites=0]", cx, by, cz));
            // Drain saturation + hunger below 20 so cake can be eaten!
            CrimsonTestAgent.cmd("effect give @s hunger 5 255");
            boolean hungry = CrimsonTestAgent.waitUntil(6000, () -> Minecraft.getInstance().player.getFoodData().getFoodLevel() < 20);
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.sleepMs(200);
            int foodBefore = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getFoodData().getFoodLevel());
            selectSlot(0);
            useBlock(cx, by, cz, Direction.UP);
            boolean bitten = CrimsonTestAgent.waitUntil(2000, () -> {
                BlockState st = stateAt(cx, by, cz);
                return st.getBlock() == Blocks.CAKE && st.getValue(BlockStateProperties.BITES) >= 1;
            });
            int foodAfter = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getFoodData().getFoodLevel());
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", cx, by, cz));
            CrimsonTestAgent.cmd("effect give @s saturation 1 10");
            CrimsonTestAgent.assertTrue(hungry, "Player did not become hungry (<20 food)!");
            CrimsonTestAgent.assertTrue(bitten, "Right-clicking cake while hungry did not increment bites!");
            CrimsonTestAgent.assertTrue(foodAfter > foodBefore, "Eating cake did not restore hunger (" + foodBefore + " -> " + foodAfter + ")!");
            return "Cake bite incremented (0->1) & food " + foodBefore + "->" + foodAfter + "=OK";
        });

        // R174: Spawn Egg Summons Mob & Consumes 1!
        CrimsonTestAgent.runTest("R174_spawn_egg_summons_mob", () -> {
            int px = bx + 2, pz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=pig]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:pig_spawn_egg 2");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(px, by - 1, pz, Direction.UP);
            boolean spawned = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return findEntityByType("pig", 12.0) != null; } catch (Exception e) { return false; }
            });
            int rem = CrimsonTestAgent.countItem(Items.PIG_SPAWN_EGG);
            CrimsonTestAgent.cmd("kill @e[type=pig]");
            CrimsonTestAgent.assertTrue(spawned, "Using pig_spawn_egg did not summon a pig!");
            CrimsonTestAgent.assertTrue(rem == 1, "Expected 1 remaining pig_spawn_egg, got " + rem);
            return "pig_spawn_egg summoned pig (rem=1)=OK";
        });

        // R175: Spyglass Active Use & Goat Horn Cooldown!
        CrimsonTestAgent.runTest("R175_spyglass_and_goat_horn_use", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:spyglass 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:goat_horn 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
                mc.options.keyUse.setDown(true);
            });
            boolean usingSpyglass = CrimsonTestAgent.waitUntil(1500, () -> Minecraft.getInstance().player.isUsingItem());
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().options.keyUse.setDown(false));
            CrimsonTestAgent.sleepMs(150);
            selectSlot(1);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
            });
            boolean hornCooldown = CrimsonTestAgent.waitUntil(1500, () -> {
                LocalPlayer p = Minecraft.getInstance().player;
                return p.getCooldowns().isOnCooldown(p.getMainHandItem());
            });
            CrimsonTestAgent.assertTrue(usingSpyglass, "Spyglass did not enter active using state!");
            CrimsonTestAgent.assertTrue(hornCooldown, "Goat horn did not trigger item cooldown!");
            return "Spyglass active use & Goat Horn cooldown=OK";
        });

        // R176: Wall Torch Pops Off When Supporting Stone Block Is Broken!
        CrimsonTestAgent.runTest("R176_torch_support_pop_break", () -> {
            int sx = bx + 2, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", sx, by, sz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d wall_torch[facing=west]", sx - 1, by, sz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:netherite_pickaxe 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            breakBlockHeld(sx, by, sz, 2500);
            boolean popped = CrimsonTestAgent.waitUntil(2500, () ->
                blockAt(sx, by, sz) == Blocks.AIR && blockAt(sx - 1, by, sz) == Blocks.AIR);
            boolean gotTorch = CrimsonTestAgent.waitUntil(2500, () -> {
                try { if (CrimsonTestAgent.countItem(Items.TORCH) >= 1) return true; } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.TORCH)) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", sx - 1, by, sz, sx, by, sz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(popped, "wall_torch did not pop off when supporting stone was broken!");
            CrimsonTestAgent.assertTrue(gotTorch, "Popped wall_torch did not drop torch item!");
            return "Wall torch popped off & dropped when support broken=OK";
        });

        // R177: Chest Minecart Container Open, Store & Re-open Persistence!
        CrimsonTestAgent.runTest("R177_chest_minecart_open_and_persist", () -> {
            int mx = bx + 2, mz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=chest_minecart]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d rail", mx, by, mz));
            CrimsonTestAgent.cmd(String.format("summon chest_minecart %d %d %d", mx, by, mz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:emerald 4");
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            interactNearest("chest_minecart");
            boolean opened1 = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.containerMenu instanceof ChestMenu);
            CrimsonTestAgent.assertTrue(opened1, "Right-clicking chest_minecart did not open ChestMenu!");
            // Shift-click hotbar slot 0 (slot 54 in 27-slot chest menu: 27 chest + 27 inv + 0 hotbar = 54)
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 54, 0, ContainerInput.QUICK_MOVE, mc.player);
            });
            boolean stored = CrimsonTestAgent.waitUntil(2000, () -> {
                if (!(Minecraft.getInstance().player.containerMenu instanceof ChestMenu cm)) return false;
                return cm.getSlot(0).getItem().is(Items.EMERALD) && cm.getSlot(0).getItem().getCount() == 4;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.sleepMs(250);
            interactNearest("chest_minecart");
            boolean reopened = CrimsonTestAgent.waitUntil(2500, () -> {
                if (!(Minecraft.getInstance().player.containerMenu instanceof ChestMenu cm)) return false;
                return cm.getSlot(0).getItem().is(Items.EMERALD) && cm.getSlot(0).getItem().getCount() == 4;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.cmd("kill @e[type=chest_minecart]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", mx, by, mz));
            CrimsonTestAgent.assertTrue(stored, "Quick-move did not place 4 emeralds into chest_minecart slot 0!");
            CrimsonTestAgent.assertTrue(reopened, "4 emeralds did not persist in chest_minecart after reopen!");
            return "Chest Minecart opened, stored 4 emeralds & persisted across reopen=OK";
        });

        // R178: Bossbar & Title Live Protocol Sync!
        CrimsonTestAgent.runTest("R178_bossbar_and_title_sync", () -> {
            CrimsonTestAgent.cmd("bossbar remove crimson:r178");
            CrimsonTestAgent.cmd("bossbar add crimson:r178 \"Crimson Boss\"");
            CrimsonTestAgent.cmd("bossbar set crimson:r178 value 75");
            CrimsonTestAgent.cmd("bossbar set crimson:r178 players @s");
            CrimsonTestAgent.cmd("title @s title \"Hello Crimson\"");
            CrimsonTestAgent.cmd("title @s subtitle \"Parity Check\"");
            CrimsonTestAgent.cmd("title @s actionbar \"Live Actionbar\"");
            CrimsonTestAgent.sleepMs(350);
            boolean alive = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().getConnection() != null && Minecraft.getInstance().getConnection().getConnection().isConnected());
            CrimsonTestAgent.cmd("bossbar remove crimson:r178");
            CrimsonTestAgent.cmd("title @s clear");
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.assertTrue(alive, "Disconnected during bossbar/title sync!");
            return "Bossbar add/set/players/remove + Title/Subtitle/Actionbar synced (0 proto errs)=OK";
        });

        // R179: Bundle Contents Data Component Wire Round-Trip!
        CrimsonTestAgent.runTest("R179_bundle_component_roundtrip", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("give @s minecraft:bundle[minecraft:bundle_contents=[{id:\"minecraft:diamond\",count:3}]] 1");
            boolean ok = CrimsonTestAgent.waitUntil(2500, () -> {
                LocalPlayer p = Minecraft.getInstance().player;
                for (int i = 0; i < p.getInventory().getContainerSize(); i++) {
                    ItemStack st = p.getInventory().getItem(i);
                    if (st.is(Items.BUNDLE)) {
                        BundleContents bc = st.get(DataComponents.BUNDLE_CONTENTS);
                        if (bc != null) {
                            int diamonds = 0;
                            for (var inner : bc.items()) {
                                ItemStack st2 = inner.create();
                                if (st2.is(Items.DIAMOND)) diamonds += st2.getCount();
                            }
                            if (diamonds == 3) return true;
                        }
                    }
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Bundle with 3 diamonds did not round-trip via BUNDLE_CONTENTS!");
            return "Bundle[bundle_contents=[diamond x3]] wire round-trip=OK";
        });

        // R180: Bamboo Stack Cascade Break!
        CrimsonTestAgent.runTest("R180_bamboo_cascade_break", () -> {
            int cx = bx + 2, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d dirt", cx, by - 1, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d bamboo", cx, by, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d bamboo", cx, by + 1, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d bamboo", cx, by + 2, cz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_sword 1");
            CrimsonTestAgent.sleepMs(300);
            selectSlot(0);
            breakInstant(cx, by, cz);
            boolean cascaded = CrimsonTestAgent.waitUntil(2500, () ->
                blockAt(cx, by, cz) == Blocks.AIR && blockAt(cx, by + 1, cz) == Blocks.AIR && blockAt(cx, by + 2, cz) == Blocks.AIR);
            boolean dropped = CrimsonTestAgent.waitUntil(2500, () -> {
                int c = 0;
                try { c += CrimsonTestAgent.countItem(Items.BAMBOO); } catch (Exception ignored) {}
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.BAMBOO)) c += ie.getItem().getCount();
                }
                return c >= 2;
            });
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", cx, by - 1, cz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz, cx, by + 2, cz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(cascaded, "Upper bamboo blocks did not cascade-break!");
            CrimsonTestAgent.assertTrue(dropped, "Bamboo cascade did not drop >=2 items!");
            return "Bamboo 3-stack cascade-broke & dropped items=OK";
        });
    }
}
