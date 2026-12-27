import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.TamableAnimal;
import net.minecraft.world.entity.animal.allay.Allay;
import net.minecraft.world.entity.animal.armadillo.Armadillo;
import net.minecraft.world.entity.animal.axolotl.Axolotl;
import net.minecraft.world.entity.animal.camel.Camel;
import net.minecraft.world.entity.animal.cow.Cow;
import net.minecraft.world.entity.animal.cow.MushroomCow;
import net.minecraft.world.entity.animal.frog.Frog;
import net.minecraft.world.entity.animal.goat.Goat;
import net.minecraft.world.entity.animal.golem.SnowGolem;
import net.minecraft.world.entity.animal.parrot.Parrot;
import net.minecraft.world.entity.animal.sheep.Sheep;
import net.minecraft.world.entity.animal.turtle.Turtle;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.monster.Creeper;
import net.minecraft.world.item.DyeColor;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.EntityHitResult;

/**
 * Suite 17 (R291-R305): Bucket B — Niche Mob Micro-Behaviors Diff Sweep!
 * Mooshroom bowl/shear, Snow Golem shear, Creeper flint&steel ignite, Sheep dye+shear,
 * Cow & Goat milking, Armadillo brush->scute, Axolotl water-bucket capture, Parrot taming,
 * Frog eating tiny Magma Cube->Froglight & tiny Slime->Slimeball, Allay item handoff,
 * Turtle seagrass breeding, Camel saddle+mount.
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1!
 */
public class CrimsonSuite17 {

    private static void selectSlot(int slot) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.player.getInventory().setSelectedSlot(slot);
            mc.getConnection().send(new ServerboundSetCarriedItemPacket(slot));
        });
        CrimsonTestAgent.sleepMs(100);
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

    private static void interactEntity(Entity target) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.gameMode.interact(mc.player, target, new EntityHitResult(target), InteractionHand.MAIN_HAND);
        });
        CrimsonTestAgent.sleepMs(150);
    }

    private static <T extends Entity> T findNear(Class<T> cls, int ax, int by, int az, double r) {
        AABB box = new AABB(ax - r, by - 3, az - r, ax + r, by + 5, az + r);
        for (Entity e : Minecraft.getInstance().level.getEntities(null, box)) {
            if (cls.isInstance(e) && e.isAlive()) return cls.cast(e);
        }
        return null;
    }

    private static boolean hasDroppedOrInv(Item target, int ax, int by, int az) {
        if (countInv(target) > 0) return true;
        AABB box = new AABB(ax - 8, by - 3, az - 8, ax + 8, by + 5, az + 8);
        for (Entity e : Minecraft.getInstance().level.getEntities(null, box)) {
            if (e instanceof ItemEntity ie && ie.getItem().is(target)) return true;
        }
        return false;
    }

    private static void resetArena(int ax, int by, int az) throws Exception {
        CrimsonTestAgent.sleepMs(100);
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            if (mc.player != null) {
                mc.player.closeContainer();
                mc.player.stopRiding();
            }
        });
        CrimsonTestAgent.cmd("gamemode survival @p");
        CrimsonTestAgent.cmd("effect clear @p");
        CrimsonTestAgent.cmd("clear @p");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd("time set 6000");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 6, by, az - 6, ax + 8, by + 6, az + 8));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 6, by - 1, az - 6, ax + 8, by - 1, az + 8));
        CrimsonTestAgent.cmd(String.format(Locale.ROOT, "tp @p %.2f %d %.2f", ax + 0.5, by, az - 2.0));
        CrimsonTestAgent.sleepMs(250);
    }

    public static void run(int bx, int by, int bz) throws Exception {
        int ax = bx + 20;
        int az = bz + 20;
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");

        // R291: Mooshroom + Bowl -> Mushroom Stew
        CrimsonTestAgent.runTest("R291_MooshroomBowlGivesMushroomStew", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon mooshroom %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bowl 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(MushroomCow.class, ax, by, az, 6) != null);
            MushroomCow m = findNear(MushroomCow.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(m);
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> countInv(Items.MUSHROOM_STEW) >= 1);
            CrimsonTestAgent.assertTrue(ok, "Bowl on Mooshroom did not produce Mushroom Stew");
            return "mooshroom + bowl -> mushroom_stew=OK";
        });

        // R292: Mooshroom + Shears -> Cow + Red Mushrooms
        CrimsonTestAgent.runTest("R292_MooshroomShearTurnsIntoCowAndMushrooms", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon mooshroom %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:shears 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(MushroomCow.class, ax, by, az, 6) != null);
            MushroomCow m = findNear(MushroomCow.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(m);
            boolean ok = CrimsonTestAgent.waitUntil(4000, () ->
                hasDroppedOrInv(Items.RED_MUSHROOM, ax, by, az)
                && findNear(Cow.class, ax, by, az, 6) != null
            );
            CrimsonTestAgent.assertTrue(ok, "Shearing Mooshroom did not spawn Cow + drop Red Mushrooms");
            return "mooshroom + shears -> cow + red_mushroom=OK";
        });

        // R293: Snow Golem + Shears -> drops Carved Pumpkin & removes pumpkin head
        CrimsonTestAgent.runTest("R293_SnowGolemShearDropsPumpkin", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon snow_golem %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:shears 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(SnowGolem.class, ax, by, az, 6) != null);
            SnowGolem sg = findNear(SnowGolem.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(sg);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () ->
                !sg.hasPumpkin() && hasDroppedOrInv(Items.CARVED_PUMPKIN, ax, by, az)
            );
            CrimsonTestAgent.assertTrue(ok, "Shearing Snow Golem did not remove pumpkin & drop carved_pumpkin");
            return "snow_golem + shears -> hasPumpkin=false + carved_pumpkin=OK";
        });

        // R294: Creeper + Flint and Steel -> ignites & explodes!
        CrimsonTestAgent.runTest("R294_CreeperFlintAndSteelIgniteExplodes", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamemode creative @p");
            CrimsonTestAgent.cmd(String.format("summon creeper %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:flint_and_steel 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Creeper.class, ax, by, az, 6) != null);
            Creeper cr = findNear(Creeper.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(cr);
            boolean ok = CrimsonTestAgent.waitUntil(4500, () -> !cr.isAlive() || cr.isRemoved());
            CrimsonTestAgent.assertTrue(ok, "Flint & Steel on Creeper did not ignite & explode it");
            return "creeper + flint_and_steel -> ignited & exploded=OK";
        });

        // R295: Sheep + Red Dye -> red wool, then + Shears -> drops Red Wool!
        CrimsonTestAgent.runTest("R295_SheepDyeRedAndShearDropsRedWool", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon sheep %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:red_dye 1");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.1 with minecraft:shears 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Sheep.class, ax, by, az, 6) != null);
            Sheep sh = findNear(Sheep.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(sh);
            boolean dyed = CrimsonTestAgent.waitUntil(3000, () -> sh.getColor() == DyeColor.RED);
            CrimsonTestAgent.assertTrue(dyed, "Red dye did not dye Sheep RED (got " + sh.getColor() + ")");
            selectSlot(1);
            interactEntity(sh);
            boolean sheared = CrimsonTestAgent.waitUntil(3500, () ->
                sh.isSheared() && hasDroppedOrInv(Items.WOOL.red(), ax, by, az)
            );
            CrimsonTestAgent.assertTrue(sheared, "Shearing Red Sheep did not set sheared & drop RED_WOOL");
            return "sheep dyed RED & sheared -> red_wool=OK";
        });

        // R296: Cow + Bucket -> Milk Bucket
        CrimsonTestAgent.runTest("R296_CowMilkBucket", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Cow.class, ax, by, az, 6) != null);
            Cow cw = findNear(Cow.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(cw);
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> countInv(Items.MILK_BUCKET) >= 1);
            CrimsonTestAgent.assertTrue(ok, "Bucket on Cow did not give Milk Bucket");
            return "cow + bucket -> milk_bucket=OK";
        });

        // R297: Goat + Bucket -> Milk Bucket
        CrimsonTestAgent.runTest("R297_GoatMilkBucket", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon goat %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Goat.class, ax, by, az, 6) != null);
            Goat gt = findNear(Goat.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(gt);
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> countInv(Items.MILK_BUCKET) >= 1);
            CrimsonTestAgent.assertTrue(ok, "Bucket on Goat did not give Milk Bucket");
            return "goat + bucket -> milk_bucket=OK";
        });

        // R298: Armadillo + Brush -> drops Armadillo Scute!
        CrimsonTestAgent.runTest("R298_ArmadilloBrushDropsScute", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon armadillo %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:brush 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Armadillo.class, ax, by, az, 6) != null);
            Armadillo ar = findNear(Armadillo.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(ar);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> hasDroppedOrInv(Items.ARMADILLO_SCUTE, ax, by, az));
            CrimsonTestAgent.assertTrue(ok, "Brushing Armadillo did not drop armadillo_scute");
            return "armadillo + brush -> armadillo_scute=OK";
        });

        // R299: Axolotl + Water Bucket -> Axolotl Bucket!
        CrimsonTestAgent.runTest("R299_AxolotlWaterBucketCapture", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon axolotl %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:water_bucket 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Axolotl.class, ax, by, az, 6) != null);
            Axolotl axo = findNear(Axolotl.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(axo);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> countInv(Items.AXOLOTL_BUCKET) >= 1);
            CrimsonTestAgent.assertTrue(ok, "Water bucket on Axolotl did not capture AXOLOTL_BUCKET");
            return "axolotl + water_bucket -> axolotl_bucket=OK";
        });

        // R300: Parrot + Wheat Seeds -> tames Parrot!
        CrimsonTestAgent.runTest("R300_ParrotTameWithSeeds", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon parrot %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:wheat_seeds 32");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Parrot.class, ax, by, az, 6) != null);
            Parrot pr = findNear(Parrot.class, ax, by, az, 6);
            selectSlot(0);
            for (int i = 0; i < 16; i++) {
                if (pr.isTame()) break;
                interactEntity(pr);
            }
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> pr.isTame());
            CrimsonTestAgent.assertTrue(ok, "Feeding wheat_seeds did not tame Parrot");
            return "parrot + wheat_seeds -> isTame=true=OK";
        });

        // R301: Frog + tiny Magma Cube -> eats & drops Froglight!
        CrimsonTestAgent.runTest("R301_FrogEatsMagmaCubeDropsFroglight", () -> {
            resetArena(ax, by, az);
            // Pen them in a 3x3 box so Frog immediately reaches the tiny Magma Cube!
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d glass", ax - 2, by, az - 2, ax + 2, by + 2, az + 2));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 1, by, az - 1, ax + 1, by + 2, az + 1));
            CrimsonTestAgent.cmd(String.format("summon frog %d %d %d", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon magma_cube %d %d %d {Size:0}", ax + 1, by, az));
            boolean ok = CrimsonTestAgent.waitUntil(8000, () ->
                hasDroppedOrInv(Items.OCHRE_FROGLIGHT, ax, by, az)
                || hasDroppedOrInv(Items.VERDANT_FROGLIGHT, ax, by, az)
                || hasDroppedOrInv(Items.PEARLESCENT_FROGLIGHT, ax, by, az)
            );
            CrimsonTestAgent.assertTrue(ok, "Frog did not eat tiny Magma Cube and drop a Froglight");
            return "frog ate tiny magma_cube -> froglight=OK";
        });

        // R302: Frog + tiny Slime -> eats & drops Slimeball!
        CrimsonTestAgent.runTest("R302_FrogEatsTinySlimeDropsSlimeball", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d glass", ax - 2, by, az - 2, ax + 2, by + 2, az + 2));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 1, by, az - 1, ax + 1, by + 2, az + 1));
            CrimsonTestAgent.cmd(String.format("summon frog %d %d %d", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon slime %d %d %d {Size:0}", ax + 1, by, az));
            boolean ok = CrimsonTestAgent.waitUntil(8000, () -> hasDroppedOrInv(Items.SLIME_BALL, ax, by, az));
            CrimsonTestAgent.assertTrue(ok, "Frog did not eat tiny Slime and drop a Slimeball");
            return "frog ate tiny slime -> slime_ball=OK";
        });

        // R303: Allay + Diamond -> Allay holds Diamond in main hand!
        CrimsonTestAgent.runTest("R303_AllayReceivesHeldItem", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon allay %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:diamond 1");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Allay.class, ax, by, az, 6) != null);
            Allay al = findNear(Allay.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(al);
            boolean ok = CrimsonTestAgent.waitUntil(3500, () -> al.getMainHandItem().is(Items.DIAMOND));
            CrimsonTestAgent.assertTrue(ok, "Allay did not hold given Diamond in main hand");
            return "allay + diamond -> holding diamond in hand=OK";
        });

        // R304: Turtle + Seagrass x2 -> consumes seagrass (breeding interaction!)
        CrimsonTestAgent.runTest("R304_TurtleBreedingSeagrassConsumed", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon turtle %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon turtle %d %d %d {NoAI:1b}", ax + 2, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:seagrass 4");
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Turtle.class, ax, by, az, 6) != null);
            List<Turtle> turtles = CrimsonTestAgent.onClient(() -> {
                List<Turtle> ls = new ArrayList<>();
                AABB box = new AABB(ax - 4, by - 2, az - 4, ax + 6, by + 4, az + 4);
                for (Entity e : Minecraft.getInstance().level.getEntities(null, box)) {
                    if (e instanceof Turtle t) ls.add(t);
                }
                return ls;
            });
            selectSlot(0);
            for (Turtle t : turtles) interactEntity(t);
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> countInv(Items.SEAGRASS) <= 2);
            CrimsonTestAgent.assertTrue(ok, "Feeding seagrass to Turtles did not consume 2 seagrass");
            return "2 turtles fed seagrass (4->2)=OK";
        });

        // R305: Camel + empty hand -> player mounts & rides Camel!
        CrimsonTestAgent.runTest("R305_CamelMountAndRide", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon camel %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.waitUntil(3000, () -> findNear(Camel.class, ax, by, az, 6) != null);
            Camel cm = findNear(Camel.class, ax, by, az, 6);
            selectSlot(0);
            interactEntity(cm);
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getVehicle() instanceof Camel);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.stopRiding());
            CrimsonTestAgent.assertTrue(ok, "Right-clicking Camel did not mount player onto Camel");
            return "camel mount & ride=OK";
        });

        resetArena(ax, by, az);
    }
}
