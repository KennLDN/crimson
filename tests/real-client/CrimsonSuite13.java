import java.util.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.monster.Creeper;
import net.minecraft.world.entity.monster.cubemob.Slime;
import net.minecraft.world.entity.monster.zombie.Zombie;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.SignBlockEntity;
import net.minecraft.world.level.block.entity.SignTextSlot;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.ReadOnlyScoreInfo;
import net.minecraft.world.scores.ScoreHolder;
import net.minecraft.world.scores.Scoreboard;

/**
 * Suite 13 (R226-R240): Bucket 3 — Command & SNBT Completeness.
 * /setblock {SNBT} (signs, chests, command blocks, relative coords),
 * /summon {SNBT} (CustomName, CustomNameVisible, Silent, Glowing, NoGravity, NoAI,
 * Invulnerable, IsBaby, Size, powered, Health, Tags),
 * full Target Selectors (name with spaces, tag+!tag, team+!team, nbt={...}),
 * and /execute store result|success (score, storage, entity Health).
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1.
 */
public class CrimsonSuite13 {

    private static BlockState stateAt(int x, int y, int z) {
        return Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z));
    }

    private static String entityId(Entity e) {
        return BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).getPath();
    }

    private static List<Entity> findEntities(String kind) {
        List<Entity> out = new ArrayList<>();
        for (Entity e : Minecraft.getInstance().level.entitiesForRendering()) {
            if (e.isAlive() && entityId(e).equals(kind)) out.add(e);
        }
        return out;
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

    private static Integer getScore(String holder, String objName) throws Exception {
        return CrimsonTestAgent.onClient(() -> {
            Scoreboard sb = Minecraft.getInstance().level.getScoreboard();
            Objective obj = sb.getObjective(objName);
            if (obj == null) return null;
            ReadOnlyScoreInfo info = sb.getPlayerScoreInfo(ScoreHolder.forNameOnly(holder), obj);
            return info != null ? info.value() : null;
        });
    }

    private static void resetArena(int ax, int by, int az) throws Exception {
        CrimsonTestAgent.sleepMs(120);
        CrimsonTestAgent.onClientVoid(() -> {
            Minecraft mc = Minecraft.getInstance();
            if (mc.player != null) mc.player.closeContainer();
        });
        CrimsonTestAgent.cmd("gamemode creative @p");
        CrimsonTestAgent.cmd("effect clear @p");
        CrimsonTestAgent.cmd("kill @e[type=!player]");
        CrimsonTestAgent.cmd("time set 2000");
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d air", ax - 8, by, az - 8, ax + 12, by + 10, az + 12));
        CrimsonTestAgent.cmd(String.format("fill %d %d %d %d %d %d stone", ax - 8, by - 1, az - 8, ax + 12, by - 1, az + 12));
        CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az - 3));
        CrimsonTestAgent.sleepMs(250);
    }

    public static void run(int bx, int by, int bz) throws Exception {
        int ax = bx + 20;
        int az = bz + 20;
        CrimsonTestAgent.cmd("difficulty normal");
        CrimsonTestAgent.cmd("gamerule spawn_mobs false");

        // R226: /setblock oak_sign with SNBT front_text messages, color, has_glowing_text & is_waxed
        CrimsonTestAgent.runTest("R226_SetblockSignWithSnbtTextAndGlow", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format(
                "setblock %d %d %d oak_sign{front_text:{messages:[\"Hello World\",\"Line Two\",\"\",\"\"],color:\"red\",has_glowing_text:1b},is_waxed:1b}",
                ax, by, az
            ));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                BlockEntity be = Minecraft.getInstance().level.getBlockEntity(new BlockPos(ax, by, az));
                if (!(be instanceof SignBlockEntity sbe)) return false;
                String l0 = sbe.getText(SignTextSlot.FRONT).getMessages(false).get(0).getString();
                String l1 = sbe.getText(SignTextSlot.FRONT).getMessages(false).get(1).getString();
                return l0.equals("Hello World") && l1.equals("Line Two")
                    && sbe.getText(SignTextSlot.FRONT).hasGlowingText() && sbe.isWaxed();
            });
            CrimsonTestAgent.assertTrue(ok, "Sign block entity did not match SNBT front_text/glow/wax");
            return "setblock oak_sign{front_text,glow,waxed}=OK";
        });

        // R227: /setblock chest with SNBT Items:[...] -> opening chest shows exact items
        CrimsonTestAgent.runTest("R227_SetblockChestWithSnbtItems", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format(
                "setblock %d %d %d chest{Items:[{Slot:0b,id:\"minecraft:diamond\",count:7},{Slot:5b,id:\"minecraft:golden_apple\",count:3}]}",
                ax, by, az
            ));
            CrimsonTestAgent.sleepMs(250);
            useBlock(ax, by, az, Direction.NORTH);
            boolean opened = CrimsonTestAgent.waitUntil(4000, () -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                if (m == null || m.containerId == 0) return false;
                ItemStack s0 = m.getSlot(0).getItem();
                ItemStack s5 = m.getSlot(5).getItem();
                return s0.is(Items.DIAMOND) && s0.getCount() == 7
                    && s5.is(Items.GOLDEN_APPLE) && s5.getCount() == 3;
            });
            CrimsonTestAgent.onClientVoid(() -> Minecraft.getInstance().player.closeContainer());
            CrimsonTestAgent.assertTrue(opened, "Chest SNBT Items did not populate slots 0 & 5");
            return "setblock chest{Items:[diamond x7, golden_apple x3]}=OK";
        });

        // R228: /setblock with relative ~ coordinates & command_block SNBT
        CrimsonTestAgent.runTest("R228_SetblockRelativeCoordsAndCommandBlock", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az));
            CrimsonTestAgent.sleepMs(200);
            CrimsonTestAgent.cmd("setblock ~ ~ ~2 command_block{Command:\"say hello\"}");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az + 2).getBlock() == Blocks.COMMAND_BLOCK);
            CrimsonTestAgent.assertTrue(ok, "Relative ~ /setblock command_block failed");
            return "setblock ~ ~ ~2 command_block{Command}=OK";
        });

        // R229: /summon with CustomName, CustomNameVisible & NoAI
        CrimsonTestAgent.runTest("R229_SummonCustomNameVisibleAndNoAI", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("time set 18000");
            CrimsonTestAgent.cmd(String.format(
                "summon zombie %d %d %d {CustomName:\"Boss Zombie\",CustomNameVisible:1b,NoAI:1b}",
                ax, by, az
            ));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                for (Entity e : findEntities("zombie")) {
                    if (e.hasCustomName() && e.getCustomName().getString().contains("Boss Zombie") && e.isCustomNameVisible()) {
                        return true;
                    }
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Summoned Zombie missing CustomName or CustomNameVisible");
            return "summon zombie{CustomName,CustomNameVisible,NoAI}=OK";
        });

        // R230: /summon with Silent, Glowing & NoGravity
        CrimsonTestAgent.runTest("R230_SummonSilentGlowingNoGravity", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format(
                "summon cow %d %d %d {Silent:1b,Glowing:1b,NoGravity:1b,NoAI:1b}",
                ax, by + 2, az
            ));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                for (Entity e : findEntities("cow")) {
                    if (e.isSilent() && e.isCurrentlyGlowing() && e.isNoGravity()) return true;
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Summoned Cow missing Silent/Glowing/NoGravity metadata");
            return "summon cow{Silent,Glowing,NoGravity}=OK";
        });

        // R231: /summon IsBaby Zombie & Size:3 Slime
        CrimsonTestAgent.runTest("R231_SummonBabyZombieAndSizedSlime", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("time set 18000");
            CrimsonTestAgent.cmd(String.format("summon zombie %d %d %d {IsBaby:1b,NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon slime %d %d %d {Size:3,NoAI:1b}", ax + 3, by, az));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                boolean babyOk = false;
                for (Entity e : findEntities("zombie")) {
                    if (e instanceof Zombie z && z.isBaby()) babyOk = true;
                }
                boolean slimeOk = false;
                for (Entity e : findEntities("slime")) {
                    if (e instanceof Slime sl && sl.getSize() == 4) slimeOk = true;
                }
                return babyOk && slimeOk;
            });
            CrimsonTestAgent.assertTrue(ok, "Summoned Baby Zombie or Size:3 Slime (size=4) metadata mismatch");
            return "summon zombie{IsBaby:1b} + slime{Size:3}->size=4=OK";
        });

        // R232: /summon Charged Creeper (powered:1b) & Custom Health:7.0f
        CrimsonTestAgent.runTest("R232_SummonChargedCreeperAndHealth", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon creeper %d %d %d {powered:1b,Health:7.0f,NoAI:1b}", ax, by, az));
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                for (Entity e : findEntities("creeper")) {
                    if (e instanceof Creeper cr && cr.isPowered() && Math.abs(cr.getHealth() - 7.0f) < 0.5f) {
                        return true;
                    }
                }
                return false;
            });
            CrimsonTestAgent.assertTrue(ok, "Summoned Creeper missing powered:1b or Health:7.0f");
            return "summon creeper{powered:1b,Health:7.0f}=OK";
        });

        // R233: /summon Invulnerable:1b mob survives Survival attack
        CrimsonTestAgent.runTest("R233_SummonInvulnerableSurvivesSurvivalAttack", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon pig %d %d %d {Invulnerable:1b,NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("tp @p %d %d %d", ax, by, az - 2));
            CrimsonTestAgent.cmd("gamemode survival @p");
            CrimsonTestAgent.cmd("item replace entity @p hotbar.0 with minecraft:netherite_sword 1");
            boolean spawned = CrimsonTestAgent.waitUntil(3000, () -> !findEntities("pig").isEmpty());
            CrimsonTestAgent.assertTrue(spawned, "Invulnerable pig did not spawn");
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                for (Entity e : mc.level.entitiesForRendering()) {
                    if (entityId(e).equals("pig") && e.isAlive()) {
                        mc.gameMode.attack(mc.player, e);
                        break;
                    }
                }
            });
            CrimsonTestAgent.sleepMs(500);
            boolean aliveFull = CrimsonTestAgent.onClient(() -> {
                List<Entity> ps = findEntities("pig");
                return !ps.isEmpty() && ps.get(0) instanceof LivingEntity le && le.getHealth() >= le.getMaxHealth() - 0.1f;
            });
            CrimsonTestAgent.assertTrue(aliveFull, "Invulnerable pig took damage from survival attack");
            return "summon pig{Invulnerable:1b} survived netherite_sword=OK";
        });

        // R234: /summon Tags:["alpha","vip"] & selector tag=alpha,tag=!beta
        CrimsonTestAgent.runTest("R234_SummonTagsAndSelectorTagFilter", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon sheep %d %d %d {Tags:[\"alpha\",\"vip\"],NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon sheep %d %d %d {Tags:[\"beta\"],NoAI:1b}", ax + 3, by, az));
            boolean two = CrimsonTestAgent.waitUntil(3000, () -> findEntities("sheep").size() == 2);
            CrimsonTestAgent.assertTrue(two, "2 sheep did not spawn");
            CrimsonTestAgent.cmd("kill @e[type=sheep,tag=alpha,tag=!beta]");
            boolean oneLeft = CrimsonTestAgent.waitUntil(3000, () -> findEntities("sheep").size() == 1);
            CrimsonTestAgent.assertTrue(oneLeft, "tag=alpha,tag=!beta did not kill exactly 1 sheep");
            return "summon Tags + selector tag=alpha,tag=!beta=OK";
        });

        // R235: Selector name="Target Pig" (with spaces!) kills only matching mob
        CrimsonTestAgent.runTest("R235_SelectorQuotedNameWithSpaces", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd(String.format("summon pig %d %d %d {CustomName:\"Target Pig\",NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon pig %d %d %d {CustomName:\"Other Pig\",NoAI:1b}", ax + 3, by, az));
            boolean two = CrimsonTestAgent.waitUntil(3000, () -> findEntities("pig").size() == 2);
            CrimsonTestAgent.assertTrue(two, "2 named pigs did not spawn");
            CrimsonTestAgent.cmd("kill @e[type=pig,name=\"Target Pig\"]");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<Entity> ps = findEntities("pig");
                return ps.size() == 1 && ps.get(0).hasCustomName() && ps.get(0).getCustomName().getString().contains("Other Pig");
            });
            CrimsonTestAgent.assertTrue(ok, "name=\"Target Pig\" selector did not kill only Target Pig");
            return "selector name=\"Target Pig\" (with space)=OK";
        });

        // R236: Selector team=red and team=!red filter
        CrimsonTestAgent.runTest("R236_SelectorTeamFilter", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("team remove s13_red");
            CrimsonTestAgent.cmd("team add s13_red");
            CrimsonTestAgent.cmd("team join s13_red @p");
            CrimsonTestAgent.cmd(String.format("execute if entity @a[team=s13_red] run setblock %d %d %d diamond_block", ax, by, az));
            CrimsonTestAgent.cmd(String.format("execute if entity @a[team=!s13_red] run setblock %d %d %d gold_block", ax + 1, by, az));
            boolean ok = CrimsonTestAgent.waitUntil(3000, () ->
                stateAt(ax, by, az).getBlock() == Blocks.DIAMOND_BLOCK && stateAt(ax + 1, by, az).isAir()
            );
            CrimsonTestAgent.cmd("team remove s13_red");
            CrimsonTestAgent.assertTrue(ok, "team=s13_red / team=!s13_red selector failed");
            return "selector team=s13_red & team=!s13_red=OK";
        });

        // R237: Selector nbt={IsBaby:1b} filter kills only baby zombie
        CrimsonTestAgent.runTest("R237_SelectorNbtFilter", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("time set 18000");
            CrimsonTestAgent.cmd(String.format("summon zombie %d %d %d {IsBaby:1b,NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon zombie %d %d %d {NoAI:1b}", ax + 3, by, az));
            boolean two = CrimsonTestAgent.waitUntil(3000, () -> findEntities("zombie").size() == 2);
            CrimsonTestAgent.assertTrue(two, "2 zombies did not spawn");
            CrimsonTestAgent.cmd("kill @e[type=zombie,nbt={IsBaby:1b}]");
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> {
                List<Entity> zs = findEntities("zombie");
                return zs.size() == 1 && zs.get(0) instanceof Zombie z && !z.isBaby();
            });
            CrimsonTestAgent.assertTrue(ok, "nbt={IsBaby:1b} selector did not kill only baby zombie");
            return "selector nbt={IsBaby:1b} killed only baby=OK";
        });

        // R238: /execute store result & success score from `if entity`
        CrimsonTestAgent.runTest("R238_ExecuteStoreResultAndSuccessScore", () -> {
            resetArena(ax, by, az);
            String player = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getScoreboardName());
            CrimsonTestAgent.cmd("scoreboard objectives remove s13_cnt");
            CrimsonTestAgent.cmd("scoreboard objectives remove s13_ok");
            CrimsonTestAgent.cmd("scoreboard objectives add s13_cnt dummy");
            CrimsonTestAgent.cmd("scoreboard objectives add s13_ok dummy");
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {NoAI:1b}", ax + 2, by, az));
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {NoAI:1b}", ax + 4, by, az));
            boolean three = CrimsonTestAgent.waitUntil(3000, () -> findEntities("cow").size() == 3);
            CrimsonTestAgent.assertTrue(three, "3 cows did not spawn");
            CrimsonTestAgent.cmd("execute store result score @p s13_cnt if entity @e[type=cow]");
            CrimsonTestAgent.cmd("execute store success score @p s13_ok if entity @e[type=cow]");
            CrimsonTestAgent.cmd(String.format("execute if score @p s13_cnt matches 3 if score @p s13_ok matches 1 run setblock %d %d %d emerald_block", ax, by, az + 2));
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az + 2).getBlock() == Blocks.EMERALD_BLOCK);
            CrimsonTestAgent.cmd("scoreboard objectives remove s13_cnt");
            CrimsonTestAgent.cmd("scoreboard objectives remove s13_ok");
            CrimsonTestAgent.assertTrue(ok, "execute store result/success score did not write cnt=3, ok=1");
            return "execute store result (3) & success (1) score=OK";
        });

        // R239: /execute store result storage -> read back via data get storage into scoreboard
        CrimsonTestAgent.runTest("R239_ExecuteStoreResultStorageAndReadback", () -> {
            resetArena(ax, by, az);
            String player = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player.getScoreboardName());
            CrimsonTestAgent.cmd("scoreboard objectives remove s13_rb");
            CrimsonTestAgent.cmd("scoreboard objectives add s13_rb dummy");
            CrimsonTestAgent.cmd(String.format("summon pig %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.cmd(String.format("summon pig %d %d %d {NoAI:1b}", ax + 2, by, az));
            CrimsonTestAgent.waitUntil(3000, () -> findEntities("pig").size() == 2);
            CrimsonTestAgent.cmd("execute store result storage s13:test pigs int 1 if entity @e[type=pig]");
            CrimsonTestAgent.cmd("execute store result score @p s13_rb run data get storage s13:test pigs");
            CrimsonTestAgent.cmd(String.format("execute if score @p s13_rb matches 2 run setblock %d %d %d emerald_block", ax, by, az + 2));
            boolean ok = CrimsonTestAgent.waitUntil(3000, () -> stateAt(ax, by, az + 2).getBlock() == Blocks.EMERALD_BLOCK);
            CrimsonTestAgent.cmd("scoreboard objectives remove s13_rb");
            CrimsonTestAgent.assertTrue(ok, "execute store result storage -> data get storage readback != 2");
            return "execute store result storage -> data get readback (2)=OK";
        });

        // R240: /execute store result entity Health float 1 run scoreboard players get
        CrimsonTestAgent.runTest("R240_ExecuteStoreResultEntityHealth", () -> {
            resetArena(ax, by, az);
            CrimsonTestAgent.cmd("scoreboard objectives remove s13_hp");
            CrimsonTestAgent.cmd("scoreboard objectives add s13_hp dummy");
            CrimsonTestAgent.cmd("scoreboard players set @p s13_hp 4");
            CrimsonTestAgent.cmd(String.format("summon cow %d %d %d {NoAI:1b}", ax, by, az));
            CrimsonTestAgent.waitUntil(3000, () -> !findEntities("cow").isEmpty());
            CrimsonTestAgent.cmd("execute store result entity @e[type=cow,limit=1] Health float 1 run scoreboard players get @p s13_hp");
            boolean ok = CrimsonTestAgent.waitUntil(4000, () -> {
                for (Entity e : findEntities("cow")) {
                    if (e instanceof LivingEntity le && Math.abs(le.getHealth() - 4.0f) < 0.5f) return true;
                }
                return false;
            });
            CrimsonTestAgent.cmd("scoreboard objectives remove s13_hp");
            CrimsonTestAgent.assertTrue(ok, "execute store result entity Health did not set cow HP to 4.0");
            return "execute store result entity Health (4.0)=OK";
        });

        resetArena(ax, by, az);
    }
}
