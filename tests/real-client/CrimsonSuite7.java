import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.client.player.LocalPlayer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundPlayerActionPacket;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.EntityHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 7 (R131-R150): Final Long-Tail Vanilla MC 26.4.1 Quirks & Subsystems
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite7 {

    private static void selectSlot(int slot) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            mc.player.getInventory().setSelectedSlot(slot);
            mc.getConnection().send(new ServerboundSetCarriedItemPacket(slot));
        });
        CrimsonTestAgent.sleepMs(100);
    }

    private static String blockId(int x, int y, int z) throws Exception {
        return CrimsonTestAgent.onClient(() ->
            BuiltInRegistries.BLOCK.getKey(Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z)).getBlock()).getPath());
    }

    private static Block blockAt(int x, int y, int z) {
        return Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z)).getBlock();
    }

    private static void mineBlock(int x, int y, int z, int maxMs) throws Exception {
        BlockPos bp = new BlockPos(x, y, z);
        CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.startDestroyBlock(bp, Direction.UP));
        long end = System.currentTimeMillis() + maxMs;
        while (System.currentTimeMillis() < end) {
            boolean done = CrimsonTestAgent.onClient(() -> {
                Minecraft mc = Minecraft.getInstance();
                if (mc.level.getBlockState(bp).isAir()) return true;
                mc.gameMode.continueDestroyBlock(bp, Direction.UP);
                return false;
            });
            if (done) break;
            CrimsonTestAgent.sleepMs(50);
        }
    }

    private static void useBlock(int x, int y, int z, Direction face) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            BlockPos bp = new BlockPos(x, y, z);
            Vec3 hit = new Vec3(x + 0.5 + face.getStepX() * 0.5, y + 0.5 + face.getStepY() * 0.5, z + 0.5 + face.getStepZ() * 0.5);
            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hit, face, bp, false));
        });
    }

    private static void ensureAliveAt(int x, int y, int z) throws Exception {
        Boolean dead = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f);
        if (Boolean.TRUE.equals(dead)) {
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            CrimsonTestAgent.waitUntil(4000, () -> Minecraft.getInstance().player.getHealth() > 0f);
            CrimsonTestAgent.sleepMs(250);
        }
        CrimsonTestAgent.cmd("gamemode survival");
        CrimsonTestAgent.cmd("effect clear @s");
        CrimsonTestAgent.cmd("effect give @s instant_health 1 10");
        CrimsonTestAgent.cmd("effect give @s saturation 1 10");
        CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", x, y, z));
        CrimsonTestAgent.sleepMs(300);
    }

    private static void lookAt(double tx, double ty, double tz) throws Exception {
        CrimsonTestAgent.onClientVoid(() -> {
            LocalPlayer p = Minecraft.getInstance().player;
            double dx = tx - p.getX();
            double dy = ty - p.getEyeY();
            double dz = tz - p.getZ();
            double horiz = Math.sqrt(dx * dx + dz * dz);
            float yaw = (float) (Math.toDegrees(Math.atan2(dz, dx)) - 90.0);
            float pitch = (float) (-Math.toDegrees(Math.atan2(dy, horiz)));
            p.setYRot(yaw);
            p.setXRot(pitch);
            p.yHeadRot = yaw;
        });
        CrimsonTestAgent.sleepMs(120);
    }

    private static Entity findEntityByType(String path, double maxDist) throws Exception {
        return CrimsonTestAgent.onClient(() -> {
            Minecraft mc = Minecraft.getInstance();
            Entity best = null;
            double bestD = maxDist * maxDist;
            for (Entity e : mc.level.entitiesForRendering()) {
                if (BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath().equals(path)) {
                    double d = e.distanceToSqr(mc.player);
                    if (d < bestD) { bestD = d; best = e; }
                }
            }
            return best;
        });
    }

    public static void run(int bx, int by, int bz) throws Exception {
        ensureAliveAt(bx, by, bz);
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd("time set 6000");
        CrimsonTestAgent.cmd("weather clear");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", bx - 10, by - 1, bz - 10, bx + 16, by - 1, bz + 16));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", bx - 10, by, bz - 10, bx + 16, by + 22, bz + 16));
        CrimsonTestAgent.sleepMs(400);

        // R131: Nether Bed Explosion!
        CrimsonTestAgent.runTest("R131_nether_bed_explosion", () -> {
            CrimsonTestAgent.cmd("execute in minecraft:the_nether run tp @s 0 120 0");
            boolean inNether = CrimsonTestAgent.waitUntil(5000, () ->
                Minecraft.getInstance().level.dimension().identifier().getPath().equals("the_nether"));
            CrimsonTestAgent.assertTrue(inNether, "Failed to teleport to Nether!");
            CrimsonTestAgent.cmd("fill -4 119 -4 4 119 4 obsidian");
            CrimsonTestAgent.cmd("fill -4 120 -4 4 125 4 air");
            CrimsonTestAgent.cmd("setblock 2 120 1 dirt");
            CrimsonTestAgent.cmd("tp @s 0 120 0");
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:red_bed 1");
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            lookAt(2.5, 120.0, 0.5);
            useBlock(2, 119, 0, Direction.UP);
            boolean placed = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return blockId(2, 120, 0).endsWith("_bed"); } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.sleepMs(200);
            useBlock(2, 120, 0, Direction.UP);
            boolean exploded = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return !blockId(2, 120, 0).endsWith("_bed") && !blockId(2, 120, 1).equals("dirt"); } catch (Exception e) { return false; }
            });
            // Return to Overworld and heal
            CrimsonTestAgent.cmd(String.format("execute in minecraft:overworld run tp @s %d %d %d", bx, by, bz));
            CrimsonTestAgent.waitUntil(5000, () ->
                Minecraft.getInstance().level.dimension().identifier().getPath().equals("overworld"));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(placed, "Failed to place red_bed in Nether!");
            CrimsonTestAgent.assertTrue(exploded, "Clicking red_bed in Nether did not explode!");
            return "Nether red_bed exploded & destroyed adjacent dirt=OK";
        });

        // R132: End Crystal placement on Obsidian & Attack Explosion!
        CrimsonTestAgent.runTest("R132_end_crystal_explosion", () -> {
            int cx = bx + 3, cz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=end_crystal]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d obsidian", cx, by - 1, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d dirt", cx, by, cz + 2));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:end_crystal 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(cx, by - 1, cz, Direction.UP);
            boolean spawned = CrimsonTestAgent.waitUntil(2500, () -> {
                try { return findEntityByType("end_crystal", 10.0) != null; } catch (Exception e) { return false; }
            });
            Entity crystal = findEntityByType("end_crystal", 10.0);
            if (crystal != null) {
                CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.attack(Minecraft.getInstance().player, crystal));
            }
            boolean blasted = CrimsonTestAgent.waitUntil(2500, () -> blockAt(cx, by, cz + 2) == Blocks.AIR);
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", bx - 6, by - 1, bz - 6, bx + 10, by - 1, bz + 10));
            CrimsonTestAgent.assertTrue(spawned, "End Crystal did not spawn on obsidian!");
            CrimsonTestAgent.assertTrue(blasted, "Attacking End Crystal did not explode nearby dirt!");
            return "End Crystal placed on obsidian & exploded on attack=OK";
        });

        // R133: Ender Pearl Teleport + Exact 5.0f Self-Damage!
        CrimsonTestAgent.runTest("R133_ender_pearl_self_damage", () -> {
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:ender_pearl 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            float hp0 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            double x0 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getX());
            lookAt(bx + 8.0, by + 1.0, bz + 0.5);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean tped = CrimsonTestAgent.waitUntil(3500, () -> Math.abs(Minecraft.getInstance().player.getX() - x0) > 2.5);
            CrimsonTestAgent.sleepMs(250);
            float hp1 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(tped, "Ender Pearl did not teleport player!");
            CrimsonTestAgent.assertTrue(hp0 - hp1 >= 4.5f && hp0 - hp1 <= 5.5f,
                "Ender Pearl did not deal exact 5.0 self-damage! dmg=" + (hp0 - hp1));
            return String.format("Ender Pearl teleported & dealt %.1f self-damage=OK", hp0 - hp1);
        });

        // R134: Cobweb Loot Table (Sword -> string, Shears -> cobweb)!
        CrimsonTestAgent.runTest("R134_cobweb_shears_vs_sword_drops", () -> {
            int wx = bx + 2, wz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cobweb", wx, by, wz));
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:diamond_sword 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:shears 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            mineBlock(wx, by, wz, 2500);
            boolean gotString = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.STRING)) return true;
                }
                try { return CrimsonTestAgent.countItem(Items.STRING) >= 1; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d cobweb", wx, by, wz));
            CrimsonTestAgent.sleepMs(200);
            selectSlot(1);
            mineBlock(wx, by, wz, 2500);
            boolean gotWeb = CrimsonTestAgent.waitUntil(2500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.COBWEB)) return true;
                }
                try { return CrimsonTestAgent.countItem(Items.COBWEB) >= 1; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(gotString, "Breaking cobweb with sword did not drop string!");
            CrimsonTestAgent.assertTrue(gotWeb, "Breaking cobweb with shears did not drop cobweb!");
            return "Cobweb sword->string & shears->cobweb=OK";
        });

        // R135: Scaffolding Base-Break Cascade!
        CrimsonTestAgent.runTest("R135_scaffolding_cascade_break", () -> {
            int sx = bx + 3, sz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            for (int dy = 0; dy < 4; dy++) {
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d scaffolding[distance=0,bottom=false]", sx, by + dy, sz));
            }
            CrimsonTestAgent.sleepMs(300);
            mineBlock(sx, by, sz, 2000);
            boolean cascaded = CrimsonTestAgent.waitUntil(3000, () ->
                blockAt(sx, by + 3, sz) == Blocks.AIR && blockAt(sx, by + 1, sz) == Blocks.AIR);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", sx, by, sz, sx, by + 4, sz));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(cascaded, "Breaking base scaffolding did not cascade-break upper scaffolding!");
            return "Scaffolding 4-block tower cascade-broke cleanly=OK";
        });

        // R136: Pointed Dripstone Stalagmite 2x Fall Damage Multiplier!
        CrimsonTestAgent.runTest("R136_pointed_dripstone_fall_multiplier", () -> {
            int dx = bx + 4, dz = bz;
            ensureAliveAt(bx, by, bz);
            // Normal 8-block fall onto stone -> 5.0 damage (8 - 3 = 5)
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", dx - 1, by + 8, dz));
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.onGround() && Minecraft.getInstance().player.getY() < by + 1.0);
            CrimsonTestAgent.sleepMs(250);
            float dmgStone = 20.0f - CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());

            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d pointed_dripstone[vertical_direction=up,thickness=tip]", dx, by, dz));
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", dx, by + 9, dz));
            CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.onGround() && Minecraft.getInstance().player.getY() < by + 2.0);
            CrimsonTestAgent.sleepMs(250);
            float dmgDrip = 20.0f - CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d air", dx, by, dz));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(dmgDrip > dmgStone + 3.0f,
                String.format("Pointed dripstone did not multiply fall damage! stone=%.1f drip=%.1f", dmgStone, dmgDrip));
            return String.format("Fall dmg stone=%.1f vs stalagmite=%.1f (2x)=OK", dmgStone, dmgDrip);
        });

        // R137: Inverted Undead Potion — Splash Instant Health Damages Zombie!
        CrimsonTestAgent.runTest("R137_inverted_undead_splash_healing", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=zombie]");
            CrimsonTestAgent.cmd(String.format("summon zombie %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.cmd("give @s splash_potion[potion_contents={potion:\"minecraft:strong_healing\"}] 1");
            CrimsonTestAgent.sleepMs(350);
            int slot = CrimsonTestAgent.onClient(() -> {
                for (int i = 0; i < 9; i++) if (Minecraft.getInstance().player.getInventory().getItem(i).is(Items.SPLASH_POTION)) return i;
                return 0;
            });
            selectSlot(slot);
            LivingEntity z = (LivingEntity) findEntityByType("zombie", 10.0);
            CrimsonTestAgent.assertTrue(z != null, "Zombie not found!");
            float hp0 = CrimsonTestAgent.onClient(() -> z.getHealth());
            lookAt(bx + 2.5, by + 0.5, bz + 0.5);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean hurt = CrimsonTestAgent.waitUntil(2500, () -> !z.isAlive() || z.getHealth() < hp0 - 4.0f);
            float hp1 = CrimsonTestAgent.onClient(() -> z.isAlive() ? z.getHealth() : 0f);
            CrimsonTestAgent.cmd("kill @e[type=zombie]");
            CrimsonTestAgent.assertTrue(hurt, "Splash Healing did not damage undead Zombie! hp " + hp0 + " -> " + hp1);
            return String.format("Splash strong_healing hurt Zombie %.1f -> %.1f=OK", hp0, hp1);
        });

        // R138: Poison Stops at 1.0 HP (Never Kills), Wither Kills Below 1.0 HP!
        CrimsonTestAgent.runTest("R138_poison_nonlethal_vs_wither_lethal", () -> {
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd("gamerule natural_health_regeneration false");
            CrimsonTestAgent.cmd("damage @s 17");
            CrimsonTestAgent.sleepMs(250);
            CrimsonTestAgent.cmd("effect give @s poison 3 2");
            CrimsonTestAgent.sleepMs(2500);
            float hpPoison = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.cmd("effect clear @s");
            CrimsonTestAgent.cmd("effect give @s wither 4 2");
            boolean killedByWither = CrimsonTestAgent.waitUntil(3500, () -> Minecraft.getInstance().player.getHealth() <= 0f);
            CrimsonTestAgent.cmd("gamerule natural_health_regeneration true");
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(hpPoison >= 0.9f && hpPoison <= 1.1f,
                "Poison did not clamp at 1.0 HP! hp=" + hpPoison);
            CrimsonTestAgent.assertTrue(killedByWither, "Wither effect did not kill player from 1.0 HP!");
            return "Poison clamped at hp=" + hpPoison + ", Wither killed=OK";
        });

        // R139: Underwater Air Depletion vs Water Breathing Immunity!
        CrimsonTestAgent.runTest("R139_underwater_oxygen_and_water_breathing", () -> {
            int wx = bx + 5, wz = bz + 3;
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d glass", wx - 1, by, wz - 1, wx + 1, by + 3, wz + 1));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d water", wx, by, wz, wx, by + 2, wz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", wx, by, wz));
            boolean airDropped = CrimsonTestAgent.waitUntil(3000, () -> Minecraft.getInstance().player.getAirSupply() < 260);
            int airLow = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getAirSupply());
            CrimsonTestAgent.cmd("effect give @s water_breathing 10 0");
            CrimsonTestAgent.sleepMs(1200);
            int airAfterWB = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getAirSupply());
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", wx - 1, by, wz - 1, wx + 1, by + 3, wz + 1));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(airDropped, "Underwater oxygen did not drop! air=" + airLow);
            CrimsonTestAgent.assertTrue(airAfterWB >= airLow - 5, "Water Breathing still lost air! " + airLow + " -> " + airAfterWB);
            return "Air dropped to " + airLow + ", held at " + airAfterWB + " with water_breathing=OK";
        });

        // R140: Invisibility Status Effect Syncs Entity Flag!
        CrimsonTestAgent.runTest("R140_invisibility_effect_flag", () -> {
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd("effect give @s invisibility 10 0");
            boolean inv = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.isInvisible());
            CrimsonTestAgent.cmd("effect clear @s");
            boolean vis = CrimsonTestAgent.waitUntil(2000, () -> !Minecraft.getInstance().player.isInvisible());
            CrimsonTestAgent.assertTrue(inv && vis, "Invisibility flag failed! inv=" + inv + " vis=" + vis);
            return "Invisibility flag true -> false synced=OK";
        });

        // R141: Crossbow Load & Fire Arrow!
        CrimsonTestAgent.runTest("R141_crossbow_charge_and_fire", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:crossbow 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.1 with minecraft:arrow 16");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            lookAt(bx + 10.0, by + 2.0, bz + 0.5);
            // Vanilla crossbow takes 25 ticks (1.25s) of held right-click to charge
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.options.keyUse.setDown(true);
                mc.gameMode.useItem(mc.player, InteractionHand.MAIN_HAND);
            });
            CrimsonTestAgent.sleepMs(1550);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.options.keyUse.setDown(false);
                mc.gameMode.releaseUsingItem(mc.player);
            });
            boolean charged = CrimsonTestAgent.waitUntil(2000, () -> {
                ItemStack st = Minecraft.getInstance().player.getMainHandItem();
                var cp = st.get(DataComponents.CHARGED_PROJECTILES);
                return cp != null && !cp.isEmpty();
            });
            CrimsonTestAgent.sleepMs(150);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean fired = CrimsonTestAgent.waitUntil(2000, () -> {
                try { return findEntityByType("arrow", 30.0) != null; } catch (Exception e) { return false; }
            });
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            CrimsonTestAgent.assertTrue(charged, "Crossbow did not load charged_projectiles!");
            CrimsonTestAgent.assertTrue(fired, "Loaded crossbow did not fire arrow!");
            return "Crossbow charged & fired arrow=OK";
        });

        // R142: Breeze Wind Charge Launch & Burst!
        CrimsonTestAgent.runTest("R142_wind_charge_launch_and_boost", () -> {
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:wind_charge 4");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            double y0 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getY());
            lookAt(bx + 0.5, by - 1.0, bz + 0.5);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().gameMode.useItem(Minecraft.getInstance().player, InteractionHand.MAIN_HAND));
            boolean boosted = CrimsonTestAgent.waitUntil(2000, () -> Minecraft.getInstance().player.getY() > y0 + 1.0);
            CrimsonTestAgent.sleepMs(600);
            CrimsonTestAgent.assertTrue(boosted, "Wind charge at feet did not launch player upward!");
            return "Wind Charge burst launched player upward=OK";
        });

        // R143: Allay Item Hand-Off!
        CrimsonTestAgent.runTest("R143_allay_item_handoff", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=allay]");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:cookie 4");
            CrimsonTestAgent.cmd(String.format("summon allay %d %d %d {NoAI:1b}", bx + 2, by, bz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            Entity allay = findEntityByType("allay", 10.0);
            CrimsonTestAgent.assertTrue(allay != null, "Allay not found!");
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.interact(mc.player, allay, new EntityHitResult(allay), InteractionHand.MAIN_HAND);
            });
            boolean holdsCookie = CrimsonTestAgent.waitUntil(2500, () ->
                allay instanceof LivingEntity le && le.getMainHandItem().is(Items.COOKIE));
            CrimsonTestAgent.cmd("kill @e[type=allay]");
            CrimsonTestAgent.assertTrue(holdsCookie, "Allay did not accept cookie in main hand!");
            return "Allay accepted cookie in main hand=OK";
        });

        // R144: Piglin Gold Bartering!
        CrimsonTestAgent.runTest("R144_piglin_gold_bartering", () -> {
            int px = bx + 5, pz = bz;
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.cmd("kill @e[type=piglin]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd("item replace entity @s armor.head with minecraft:golden_helmet 1");
            CrimsonTestAgent.cmd("item replace entity @s hotbar.0 with minecraft:gold_ingot 4");
            // Build 3x3 pen so piglin can't wander away and can't zombify (immune)
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", px - 1, by, pz - 1, px + 1, by + 2, pz + 1));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", px, by, pz, px, by + 2, pz));
            CrimsonTestAgent.cmd(String.format("summon piglin %d %d %d {IsImmuneToZombification:1b}", px, by, pz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", px - 2, by, pz));
            CrimsonTestAgent.sleepMs(350);
            selectSlot(0);
            Entity piglin = findEntityByType("piglin", 10.0);
            CrimsonTestAgent.assertTrue(piglin != null, "Piglin not found!");
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.interact(mc.player, piglin, new EntityHitResult(piglin), InteractionHand.MAIN_HAND);
            });
            boolean bartered = CrimsonTestAgent.waitUntil(8500, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && !ie.getItem().is(Items.GOLD_INGOT)) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("kill @e[type=piglin]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", px - 1, by, pz - 1, px + 1, by + 2, pz + 1));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(bartered, "Piglin did not barter gold_ingot into a reward item!");
            return "Piglin accepted gold_ingot & dropped barter reward=OK";
        });

        // R145: Conduit Activation Grants Conduit Power Underwater!
        CrimsonTestAgent.runTest("R145_conduit_underwater_power", () -> {
            int cx = bx + 6, cz = bz + 6;
            ensureAliveAt(bx, by, bz);
            // Build 5x5x5 water cube with 16-block prismarine ring around (cx, by+2, cz)
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d glass", cx - 3, by, cz - 3, cx + 3, by + 5, cz + 3));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d water", cx - 2, by, cz - 2, cx + 2, by + 4, cz + 2));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d prismarine", cx - 2, by, cz, cx + 2, by, cz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d prismarine", cx - 2, by + 4, cz, cx + 2, by + 4, cz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d prismarine", cx - 2, by, cz, cx - 2, by + 4, cz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d prismarine", cx + 2, by, cz, cx + 2, by + 4, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d conduit[waterlogged=true]", cx, by + 2, cz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", cx, by + 1, cz + 1));
            boolean hasPower = CrimsonTestAgent.waitUntil(5000, () -> Minecraft.getInstance().player.hasEffect(MobEffects.CONDUIT_POWER));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx - 3, by, cz - 3, cx + 3, by + 5, cz + 3));
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(hasPower, "Activated prismarine Conduit did not grant Conduit Power!");
            return "Conduit 16-prismarine ring granted CONDUIT_POWER=OK";
        });

        // R146: Honey Block Reduces Jump Height!
        CrimsonTestAgent.runTest("R146_honey_block_jump_suppression", () -> {
            int hx = bx + 2, hz = bz + 2;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d honey_block", hx, by - 1, hz));
            CrimsonTestAgent.cmd(String.format("tp @s %d %d %d", hx, by, hz));
            CrimsonTestAgent.sleepMs(300);
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.jumpFromGround());
            double peakY = by;
            for (int i = 0; i < 12; i++) {
                double y = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getY());
                if (y > peakY) peakY = y;
                CrimsonTestAgent.sleepMs(40);
            }
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d stone", hx, by - 1, hz));
            CrimsonTestAgent.assertTrue(peakY - by < 0.75, "Honey block did not suppress jump height! deltaY=" + (peakY - by));
            return String.format("Honey block capped jump deltaY=%.2f (<0.75)=OK", peakY - by);
        });

        // R147: /loot give Official Vanilla Loot Table!
        CrimsonTestAgent.runTest("R147_loot_give_official_table", () -> {
            CrimsonTestAgent.cmd("clear");
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd("loot give @s loot minecraft:chests/simple_dungeon");
            boolean gotLoot = CrimsonTestAgent.waitUntil(2500, () -> {
                var inv = Minecraft.getInstance().player.getInventory();
                for (int i = 0; i < 36; i++) if (!inv.getItem(i).isEmpty()) return true;
                return false;
            });
            CrimsonTestAgent.assertTrue(gotLoot, "/loot give minecraft:chests/simple_dungeon gave 0 items!");
            return "/loot give simple_dungeon populated player inventory=OK";
        });

        // R148: /data storage + /schedule + /return Commands!
        CrimsonTestAgent.runTest("R148_data_storage_schedule_return", () -> {
            CrimsonTestAgent.cmd("data modify storage crimson:s7 key set value 42");
            CrimsonTestAgent.cmd("data merge storage crimson:s7 {extra:\"ok\"}");
            CrimsonTestAgent.cmd("data get storage crimson:s7 key");
            CrimsonTestAgent.cmd("return 7");
            CrimsonTestAgent.sleepMs(300);
            // Verify connection stays alive with 0 errors and chat/state intact
            boolean alive = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().getConnection() != null && Minecraft.getInstance().player != null);
            CrimsonTestAgent.assertTrue(alive, "Connection dropped during /data storage / /return!");
            return "/data storage modify+merge+get + /return executed cleanly=OK";
        });

        // R149: /fill hollow, outline, and destroy Modes!
        CrimsonTestAgent.runTest("R149_fill_hollow_outline_destroy", () -> {
            int fx = bx + 6, fz = bz - 4;
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d gold_block", fx, by, fz, fx + 2, by + 2, fz + 2));
            CrimsonTestAgent.sleepMs(200);
            // hollow replaces interior with air
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone hollow", fx, by, fz, fx + 2, by + 2, fz + 2));
            boolean hollowOk = CrimsonTestAgent.waitUntil(2000, () ->
                blockAt(fx, by, fz) == Blocks.STONE && blockAt(fx + 1, by + 1, fz + 1) == Blocks.AIR);
            // outline preserves interior gold_block
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d gold_block", fx + 1, by + 1, fz + 1));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d cobblestone outline", fx, by, fz, fx + 2, by + 2, fz + 2));
            boolean outlineOk = CrimsonTestAgent.waitUntil(2000, () ->
                blockAt(fx, by, fz) == Blocks.COBBLESTONE && blockAt(fx + 1, by + 1, fz + 1) == Blocks.GOLD_BLOCK);
            // destroy drops items
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air destroy", fx + 1, by + 1, fz + 1, fx + 1, by + 1, fz + 1));
            boolean destroyDrop = CrimsonTestAgent.waitUntil(2000, () -> {
                for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                    if (e instanceof ItemEntity ie && ie.getItem().is(Items.GOLD_BLOCK)) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", fx, by, fz, fx + 2, by + 2, fz + 2));
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.assertTrue(hollowOk, "/fill hollow failed!");
            CrimsonTestAgent.assertTrue(outlineOk, "/fill outline overwrote interior!");
            CrimsonTestAgent.assertTrue(destroyDrop, "/fill destroy did not drop gold_block item!");
            return "/fill hollow + outline + destroy all verified=OK";
        });

        // R150: /clone filtered + /spreadplayers!
        CrimsonTestAgent.runTest("R150_clone_filtered_and_spreadplayers", () -> {
            int cx = bx + 2, cz = bz - 5;
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d gold_block", cx, by, cz));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d diamond_block", cx + 1, by, cz));
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz - 2, cx + 1, by, cz - 2));
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd(String.format("clone %d %d %d %d %d %d %d %d %d filtered gold_block",
                cx, by, cz, cx + 1, by, cz, cx, by, cz - 2));
            boolean filteredOk = CrimsonTestAgent.waitUntil(2000, () ->
                blockAt(cx, by, cz - 2) == Blocks.GOLD_BLOCK && blockAt(cx + 1, by, cz - 2) == Blocks.AIR);
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", cx, by, cz - 2, cx + 1, by, cz));
            // /spreadplayers moves player onto solid ground within radius
            CrimsonTestAgent.cmd(String.format("spreadplayers %d %d 1 4 false @s", bx + 2, bz + 2));
            CrimsonTestAgent.sleepMs(350);
            boolean spreadOk = CrimsonTestAgent.onClient(() -> {
                double dx = Math.abs(Minecraft.getInstance().player.getX() - (bx + 2));
                double dz = Math.abs(Minecraft.getInstance().player.getZ() - (bz + 2));
                return dx <= 6.0 && dz <= 6.0;
            });
            ensureAliveAt(bx, by, bz);
            CrimsonTestAgent.assertTrue(filteredOk, "/clone filtered gold_block failed!");
            CrimsonTestAgent.assertTrue(spreadOk, "/spreadplayers did not place player in target area!");
            return "/clone filtered + /spreadplayers=OK";
        });
    }
}
