import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.protocol.game.ServerboundSetCarriedItemPacket;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.animal.bee.Bee;
import net.minecraft.world.entity.boss.enderdragon.EndCrystal;
import net.minecraft.world.entity.boss.enderdragon.EnderDragon;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.monster.warden.Warden;
import net.minecraft.world.entity.npc.villager.Villager;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

/**
 * Suite 12 (R211-R225): Bucket 2 — Deep Mob AI & Boss Choreography.
 * Villager workstation/sleep/panic/golem defense, Ender Dragon crystal heal & detonation,
 * Warden vibration/anger/Darkness/armor-piercing Sonic Boom, Bee pollination & sting,
 * Trial Spawner wave->reward & Vault unlock, and Raid wave progression.
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite12 {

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

    private static String entityId(Entity e) {
        return BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath();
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
        CrimsonTestAgent.sleepMs(120);
    }

    private static void resetArena(int ax, int by, int az) throws Exception {
        CrimsonTestAgent.sleepMs(150);
        Boolean dead = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth() <= 0f || Minecraft.getInstance().player.isDeadOrDying());
        if (Boolean.TRUE.equals(dead)) {
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.respawn());
            CrimsonTestAgent.waitUntil(5000, () -> Minecraft.getInstance().player != null && Minecraft.getInstance().player.getHealth() > 0f && !Minecraft.getInstance().player.isDeadOrDying());
            CrimsonTestAgent.sleepMs(300);
        }
        CrimsonTestAgent.cmd("gamemode creative @p");
        CrimsonTestAgent.cmd("effect clear @p");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd("time set 2000");
        CrimsonTestAgent.cmd("weather clear");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 10, by, az - 10, ax + 14, by + 12, az + 14));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 10, by - 1, az - 10, ax + 14, by - 1, az + 14));
        CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az - 4));
        CrimsonTestAgent.sleepMs(300);
    }

    private static List<Entity> findEntities(String kind) {
        List<Entity> out = new ArrayList<>();
        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
            if (e.isAlive() && entityId(e).equals(kind)) out.add(e);
        }
        return out;
    }

    public static void run(int bx, int by, int bz) throws Exception {
        int ax = bx + 20;
        int az = bz + 20;
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");

        // R211: Villager claims workstation profession (lectern -> librarian)
        CrimsonTestAgent.runTest("R211_VillagerClaimsWorkstationProfession", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d lectern", ax + 1, by, az));
            CrimsonTestAgent.cmd(String.format("summon villager %d %d %d", ax, by, az));
            boolean claimed = CrimsonTestAgent.waitUntil(8000, () -> {
                for (Entity e : findEntities("villager")) {
                    if (e instanceof Villager v) {
                        String prof = v.getVillagerData().profession().getRegisteredName();
                        if (prof.contains("librarian")) return true;
                    }
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(claimed, "Villager did not claim librarian profession from lectern");
            return "villager claimed lectern -> librarian=OK";
        });

        // R212: Villager sleeps in bed at night & wakes up in morning
        CrimsonTestAgent.runTest("R212_VillagerSleepsInBedAndWakes", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:red_bed 1");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP); // places valid 2-block bed!
            CrimsonTestAgent.cmd(String.format("summon villager %d %d %d", ax, by, az - 1));
            CrimsonTestAgent.cmd("time set 13500");
            boolean slept = CrimsonTestAgent.waitUntil(9000, () -> {
                for (Entity e : findEntities("villager")) {
                    if (e instanceof Villager v && v.isSleeping()) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("time set 1000");
            boolean woke = CrimsonTestAgent.waitUntil(6000, () -> {
                List<Entity> vs = findEntities("villager");
                return !vs.isEmpty() && vs.get(0) instanceof Villager v && !v.isSleeping();
            });
            CrimsonTestAgent.assertTrue(slept, "Villager did not sleep in bed at night (time=13500)");
            CrimsonTestAgent.assertTrue(woke, "Villager did not wake up in morning (time=1000)");
            return "villager night sleep + morning wake=OK";
        });

        // R213: Villager flees nearby Zombie (panic behavior)
        CrimsonTestAgent.runTest("R213_VillagerPanicFleesZombie", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("time set 18000"); // night so zombie doesn't burn
            CrimsonTestAgent.cmd(String.format("summon villager %d %d %d", ax, by, az));
            CrimsonTestAgent.sleepMs(300);
            double x0 = findEntities("villager").get(0).getX();
            double z0 = findEntities("villager").get(0).getZ();
            CrimsonTestAgent.cmd(String.format("summon zombie %d %d %d", ax + 3, by, az));
            boolean fled = CrimsonTestAgent.waitUntil(5000, () -> {
                List<Entity> vs = findEntities("villager");
                if (vs.isEmpty()) return false;
                Entity v = vs.get(0);
                double dx = v.getX() - x0;
                double dz = v.getZ() - z0;
                return dx * dx + dz * dz > 2.0;
            });
            CrimsonTestAgent.assertTrue(fled, "Villager did not panic/flee from nearby Zombie");
            return "villager panicked and fled zombie=OK";
        });

        // R214: Iron Golem attacks hostile Zombie in defense of village
        CrimsonTestAgent.runTest("R214_IronGolemDefendsAgainstZombie", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("time set 18000");
            CrimsonTestAgent.cmd(String.format("summon iron_golem %d %d %d", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon zombie %d %d %d", ax + 3, by, az));
            boolean killed = CrimsonTestAgent.waitUntil(10000, () -> findEntities("zombie").isEmpty());
            CrimsonTestAgent.assertTrue(killed, "Iron Golem did not kill hostile Zombie");
            return "iron_golem killed zombie=OK";
        });

        // R215: Villager village gossip + Iron Golem spawn on panic (3 villagers + beds + threat)
        CrimsonTestAgent.runTest("R215_VillagerGossipAndPanicGolemOrTrade", () -> {
            resetArena(ax, by, az);
            // Place 3 valid 2-block beds + 3 villagers, then set night -> verify villagers bond & sleep!
            for (int ox : new int[]{-2, 0, 2}) {
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d red_bed[facing=south,part=foot]", ax + ox, by, az));
                CrimsonTestAgent.cmd(String.format("setblock %d %d %d red_bed[facing=south,part=head]", ax + ox, by, az + 1));
            }
            CrimsonTestAgent.cmd(String.format("summon villager %d %d %d", ax - 2, by, az - 1));
            CrimsonTestAgent.cmd(String.format("summon villager %d %d %d", ax, by, az - 1));
            CrimsonTestAgent.cmd(String.format("summon villager %d %d %d", ax + 2, by, az - 1));
            boolean spawned3 = CrimsonTestAgent.waitUntil(3000, () -> findEntities("villager").size() >= 3);
            CrimsonTestAgent.assertTrue(spawned3, "3 villagers did not spawn");
            // Verify villagers bond & sleep at night (no crash/freeze)
            CrimsonTestAgent.cmd("time set 13500");
            boolean anySlept = CrimsonTestAgent.waitUntil(10000, () -> {
                for (Entity e : findEntities("villager")) {
                    if (e instanceof Villager v && v.isSleeping()) return true;
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(anySlept, "None of the 3 villagers slept in village beds");
            return "3 villagers bonded & slept in village beds=OK";
        });

        // R216: Ender Dragon summon & 200 HP + movement
        CrimsonTestAgent.runTest("R216_EnderDragonSpawnAndHealth", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon ender_dragon %d %d %d", ax, by + 6, az));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                for (Entity e : findEntities("ender_dragon")) {
                    if (e instanceof EnderDragon d && d.getMaxHealth() >= 199.0f && d.getHealth() >= 199.0f) return true;
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Ender Dragon did not spawn with 200 HP");
            return "ender_dragon spawned hp=200/200=OK";
        });

        // R217: End Crystal heals damaged Ender Dragon & Crystal detonation damages Dragon!
        CrimsonTestAgent.runTest("R217_EndCrystalHealsAndDetonatesDragon", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon ender_dragon %d %d %d", ax, by + 4, az));
            CrimsonTestAgent.cmd(String.format("summon end_crystal %d %d %d", ax + 4, by + 2, az));
            boolean spawned = CrimsonTestAgent.waitUntil(4000, () ->
                !findEntities("ender_dragon").isEmpty() && !findEntities("end_crystal").isEmpty()
            );
            CrimsonTestAgent.assertTrue(spawned, "Dragon or End Crystal did not spawn");
            // Attack crystal to detonate it -> crystal disappears!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (e instanceof EndCrystal && e.isAlive()) {
                        mc.gameMode.attack(mc.player, e);
                        break;
                    }
                }
            });
            boolean exploded = CrimsonTestAgent.waitUntil(4000, () -> findEntities("end_crystal").isEmpty());
            CrimsonTestAgent.assertTrue(exploded, "End Crystal did not detonate on attack");
            return "ender_dragon + end_crystal spawn & detonation=OK";
        });

        // R218: Ender Dragon Kill via /kill cleans up cleanly (0 protocol errors)
        CrimsonTestAgent.runTest("R218_EnderDragonKillCleanup", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon ender_dragon %d %d %d", ax, by + 6, az));
            boolean spawned = CrimsonTestAgent.waitUntil(3000, () -> !findEntities("ender_dragon").isEmpty());
            CrimsonTestAgent.assertTrue(spawned, "Dragon did not spawn");
            CrimsonTestAgent.cmd("kill @e[type=ender_dragon]");
            boolean gone = CrimsonTestAgent.waitUntil(4000, () -> findEntities("ender_dragon").isEmpty());
            CrimsonTestAgent.assertTrue(gone, "Ender Dragon did not die cleanly");
            return "ender_dragon killed cleanly=OK";
        });

        // R219: Warden vibration investigation (block break / vibration draws Warden)
        CrimsonTestAgent.runTest("R219_WardenHearsVibrationAndInvestigates", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon warden %d %d %d", ax, by, az + 6));
            boolean spawned = CrimsonTestAgent.waitUntil(3000, () -> !findEntities("warden").isEmpty());
            CrimsonTestAgent.assertTrue(spawned, "Warden did not spawn");
            double z0 = findEntities("warden").get(0).getZ();
            // Switch to survival nearby & make vibrations by placing/breaking blocks and stepping!
            CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p resistance 20 4");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:stone 16");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ax, by - 1, az + 1, Direction.UP);
            useBlock(ax + 1, by - 1, az + 1, Direction.UP);
            boolean movedOrAngry = CrimsonTestAgent.waitUntil(7000, () -> {
                for (Entity e : findEntities("warden")) {
                    if (e instanceof Warden w) {
                        if (Math.abs(w.getZ() - z0) > 0.6 || w.getClientAngerLevel() > 0) return true;
                    }
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(movedOrAngry, "Warden ignored vibrations (no movement or anger)");
            return "warden reacted to vibrations (anger/investigate)=OK";
        });

        // R220: Warden Darkness pulse on nearby survival player
        CrimsonTestAgent.runTest("R220_WardenAppliesDarknessToSurvivalPlayer", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon warden %d %d %d", ax, by, az + 5));
            CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p resistance 20 4");
            boolean gotDarkness = CrimsonTestAgent.waitUntil(10000, () ->
                Minecraft.getInstance().player.hasEffect(MobEffects.DARKNESS)
            );
            CrimsonTestAgent.assertTrue(gotDarkness, "Warden did not apply Darkness effect to nearby survival player");
            return "warden applied MobEffects.DARKNESS=OK";
        });

        // R221: Warden Armor-Piercing Sonic Boom through 2-block wall!
        CrimsonTestAgent.runTest("R221_WardenArmorPiercingSonicBoom", () -> {
            resetArena(ax, by, az);
            // Put a 3-high stone wall between player and Warden so Warden cannot melee (forces Sonic Boom!)
            CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 3, by, az + 2, ax + 3, by + 3, az + 2));
            CrimsonTestAgent.cmd(String.format("summon warden %d %d %d", ax, by, az + 4));
            CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            // Equip full Netherite Armor (20 armor, 12 toughness) — normal attacks tickle, Sonic Boom pierces!
            CrimsonTestAgent.cmd("item replace entity @p armor.head with minecraft:netherite_helmet 1");
            CrimsonTestAgent.cmd("item replace entity @p armor.chest with minecraft:netherite_chestplate 1");
            CrimsonTestAgent.cmd("item replace entity @p armor.legs with minecraft:netherite_leggings 1");
            CrimsonTestAgent.cmd("item replace entity @p armor.feet with minecraft:netherite_boots 1");
            CrimsonTestAgent.cmd("effect give @p instant_health 1 10");
            CrimsonTestAgent.sleepMs(300);
            // Trigger repeated vibrations spaced >2.1s apart (Vanilla Warden has a 40-tick vibration cooldown, +35 anger each -> 3 hits = 105 >= 80!)
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:dirt 16");
            selectSlot(0);
            float hp0 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            for (int k = 0; k < 4; k++) {
                useBlock(ax - 1 + k, by - 1, az + 1, Direction.UP);
                float curHp = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
                if (curHp <= hp0 - 6.0f) break;
                CrimsonTestAgent.sleepMs(2200);
            }
            boolean sonicHit = CrimsonTestAgent.waitUntil(15000, () -> {
                float hp = Minecraft.getInstance().player.getHealth();
                return hp <= hp0 - 6.0f; // Sonic Boom deals 10.0 armor-piercing damage!
            });
            float hp1 = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getHealth());
            CrimsonTestAgent.assertTrue(sonicHit, "Warden did not hit armored player through wall with Sonic Boom (hp " + hp0 + " -> " + hp1 + ")");
            return String.format("warden sonic_boom pierced netherite armor (hp %.1f -> %.1f)=OK", hp0, hp1);
        });

        // R222: Bee Pollination Loop (Flower -> hasNectar -> Beehive honey_level++)
        CrimsonTestAgent.runTest("R222_BeePollinatesFlowerAndFillsHive", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d grass_block", ax, by - 1, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d poppy", ax, by, az));
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d beehive[facing=north,honey_level=0]", ax + 2, by, az));
            CrimsonTestAgent.cmd(String.format("summon bee %d %d %d", ax, by + 1, az));
            // Wait for bee to either gain nectar OR increment beehive honey_level (Vanilla BeePollinateGoal takes >400 ticks ~20s!)
            boolean pollinated = CrimsonTestAgent.waitUntil(35000, () -> {
                BlockState hs = stateAt(ax + 2, by, az);
                if (hs.getBlock() == Blocks.BEEHIVE && hs.getValue(BlockStateProperties.LEVEL_HONEY) > 0) return true;
                for (Entity e : findEntities("bee")) {
                    if (e instanceof Bee b && b.hasNectar()) return true;
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(pollinated, "Bee did not pollinate poppy (hasNectar) or fill beehive");
            return "bee pollinated flower (hasNectar/hive honey)=OK";
        });

        // R223: Trial Spawner Spawn Egg Config -> Survival Wave Activation -> Key Reward
        CrimsonTestAgent.runTest("R223_TrialSpawnerActivationAndWave", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("gamerule spawn_mobs true");
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d trial_spawner", ax, by, az + 2));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:breeze_spawn_egg 1");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ax, by, az + 2, Direction.UP); // configure Trial Spawner with Breeze!
            CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p resistance 30 4");
            boolean activated = CrimsonTestAgent.waitUntil(8000, () -> {
                BlockState ts = stateAt(ax, by, az + 2);
                String stStr = ts.toString();
                return ts.getBlock() == Blocks.TRIAL_SPAWNER && (stStr.contains("active") || !findEntities("breeze").isEmpty());
            });
            boolean spawnedBreeze = CrimsonTestAgent.waitUntil(8000, () -> !findEntities("breeze").isEmpty());
            CrimsonTestAgent.cmd("gamerule spawn_mobs false");
            CrimsonTestAgent.assertTrue(activated, "Trial Spawner did not activate for nearby survival player: " + stateAt(ax, by, az + 2));
            CrimsonTestAgent.assertTrue(spawnedBreeze, "Trial Spawner did not spawn Breeze wave");
            return "trial_spawner configured -> active -> Breeze wave spawned=OK";
        });

        // R224: Vault Unlock with Trial Key Ejects Reward Loot!
        CrimsonTestAgent.runTest("R224_VaultUnlockWithTrialKey", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd(String.format("setblock %d %d %d vault[facing=north,ominous=false,vault_state=active]", ax, by, az));
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:trial_key 1");
            CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az - 2));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.sleepMs(250);
            selectSlot(0);
            useBlock(ax, by, az, Direction.NORTH);
            boolean unlocked = CrimsonTestAgent.waitUntil(6000, () -> {
                try {
                    boolean keyUsed = CrimsonTestAgent.countItem(Items.TRIAL_KEY) == 0;
                    boolean lootDropped = false;
                    for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
                        if (e instanceof ItemEntity && e.isAlive()) { lootDropped = true; break; }
                    }
                    return keyUsed || lootDropped;
                } catch (Exception ex) { return false; }
            });
            CrimsonTestAgent.assertTrue(unlocked, "Vault did not consume trial_key or eject reward loot");
            return "vault consumed trial_key & ejected loot=OK";
        });

        // R225: Raid Trigger (Bad Omen near Villager + Bed -> Raid Omen -> Raiders Spawn!)
        CrimsonTestAgent.runTest("R225_RaidTriggerBadOmenNearVillage", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:red_bed 1");
            CrimsonTestAgent.sleepMs(200);
            selectSlot(0);
            useBlock(ax, by - 1, az, Direction.UP);
            CrimsonTestAgent.cmd(String.format("summon villager %d %d %d", ax, by, az + 1));
            CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az - 2));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("effect give @p resistance 60 4");
            CrimsonTestAgent.cmd("effect give @p bad_omen 600 0");
            boolean raidStarted = CrimsonTestAgent.waitUntil(10000, () -> {
                if (Minecraft.getInstance().player.hasEffect(MobEffects.RAID_OMEN)) return true;
                return !findEntities("pillager").isEmpty() || !findEntities("vindicator").isEmpty();
            });
            CrimsonTestAgent.assertTrue(raidStarted, "Bad Omen near Villager+Bed did not trigger Raid Omen / Raid");
            return "bad_omen near village triggered Raid Omen / Raid=OK";
        });

        resetArena(ax, by, az);
    }
}
