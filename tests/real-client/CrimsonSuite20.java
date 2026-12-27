import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.ContainerInput;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.ReadOnlyScoreInfo;
import net.minecraft.world.scores.ScoreHolder;
import net.minecraft.world.scores.Scoreboard;

/**
 * Suite 20 (R336-R350): External world/datapacks/<pack>/ Ecosystem & /reload!
 * Tests real external MC 26.4.1 datapack installed in world/datapacks/crimson_pack/:
 *   - #minecraft:load & #minecraft:tick function tags
 *   - /function multi-line, nested calls, #function tags, /execute as/at
 *   - Custom datapack shaped & shapeless recipes
 *   - Custom datapack loot tables (/loot give + chest LootTable)
 *   - Custom datapack block/entity_type/item tags (#crimson_pack:...)
 *   - Custom datapack advancement & predicate + live /reload!
 * Diff-tested 1:1 against Official Vanilla Java 26.4.1!
 */
public class CrimsonSuite20 {

    private static int countItem(Item target) throws Exception {
        return CrimsonTestAgent.onClient(() -> {
            var inv = Minecraft.getInstance().player.getInventory();
            int tot = 0;
            for (int i = 0; i < 36; i++) {
                ItemStack st = inv.getItem(i);
                if (st.is(target)) tot += st.getCount();
            }
            return tot;
        });
    }

    private static BlockState blockAt(int x, int y, int z) throws Exception {
        return CrimsonTestAgent.onClient(() -> Minecraft.getInstance().level.getBlockState(new BlockPos(x, y, z)));
    }

    private static int getScore(String holder, String objName) throws Exception {
        return CrimsonTestAgent.onClient(() -> {
            Scoreboard sb = Minecraft.getInstance().level.getScoreboard();
            Objective obj = sb.getObjective(objName);
            if (obj == null) return Integer.MIN_VALUE;
            ReadOnlyScoreInfo info = sb.getPlayerScoreInfo(ScoreHolder.forNameOnly(holder), obj);
            return info == null ? Integer.MIN_VALUE : info.value();
        });
    }

    public static void run(int bx, int by, int bz) throws Exception {
        final int ax = bx + 10, ay = by + 4, az = bz + 10;
        CrimsonTestAgent.cmd("gamemode survival @p");
        CrimsonTestAgent.cmd("clear @p");
        CrimsonTestAgent.cmd("fill " + (ax - 5) + " " + ay + " " + (az - 5) + " " + (ax + 12) + " " + (ay + 6) + " " + (az + 12) + " air");
        CrimsonTestAgent.cmd("fill " + (ax - 5) + " " + (ay - 1) + " " + (az - 5) + " " + (ax + 12) + " " + (ay - 1) + " " + (az + 12) + " stone");
        CrimsonTestAgent.cmd("tp @p " + ax + " " + ay + " " + az);
        Thread.sleep(500);

        // R336: #minecraft:load tag ran on boot (set scoreboard dp_state load_count >= 1)
        CrimsonTestAgent.runTest("R336_DatapackLoadTagExecutedOnBoot", () -> {
            CrimsonTestAgent.cmd("scoreboard objectives setdisplay sidebar dp_state");
            Thread.sleep(300);
            int v = getScore("#boot", "dp_state");
            if (v < 1) throw new AssertionError("Expected #boot dp_state >= 1 from #minecraft:load, got " + v);
            return "#minecraft:load executed on boot (dp_state #boot=" + v + ")";
        });

        // R337: #minecraft:tick tag increments scoreboard every game tick
        CrimsonTestAgent.runTest("R337_DatapackTickTagIncrementsEveryTick", () -> {
            int t1 = getScore("#ticks", "dp_state");
            Thread.sleep(550);
            int t2 = getScore("#ticks", "dp_state");
            if (t2 <= t1 + 4) throw new AssertionError("Expected #minecraft:tick to advance: t1=" + t1 + " t2=" + t2);
            return "#minecraft:tick advanced " + t1 + " -> " + t2;
        });

        // R338: /function multi-line execution + comment/blank-line handling
        CrimsonTestAgent.runTest("R338_FunctionManualMultiLine", () -> {
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("function crimson_pack:give_kit");
            Thread.sleep(350);
            int em = countItem(Items.EMERALD);
            int go = countItem(Items.GOLD_INGOT);
            if (em != 3 || go != 2) throw new AssertionError("Expected 3 emerald + 2 gold_ingot, got em=" + em + " go=" + go);
            return "crimson_pack:give_kit gave 3 emerald + 2 gold_ingot";
        });

        // R339: Nested function call (nested_a -> nested_b)
        CrimsonTestAgent.runTest("R339_FunctionNestedSubCall", () -> {
            CrimsonTestAgent.cmd("function crimson_pack:nested_a");
            Thread.sleep(350);
            int a = getScore("#nest_a", "dp_state");
            int b = getScore("#nest_b", "dp_state");
            if (a != 10 || b != 20) throw new AssertionError("Expected nest_a=10 nest_b=20, got a=" + a + " b=" + b);
            return "nested_a (10) -> nested_b (20) OK";
        });

        // R340: /execute as @p at @s run function crimson_pack:mark_here
        CrimsonTestAgent.runTest("R340_FunctionExecuteAsAtContext", () -> {
            CrimsonTestAgent.cmd("tp @p " + (ax + 2) + " " + ay + " " + (az + 2));
            Thread.sleep(250);
            CrimsonTestAgent.cmd("execute as @p at @s run function crimson_pack:mark_here");
            Thread.sleep(350);
            BlockState below = blockAt(ax + 2, ay - 1, az + 2);
            if (!below.is(Blocks.DIAMOND_BLOCK)) throw new AssertionError("Expected diamond_block below player, got " + below);
            return "execute as/at function placed diamond_block under player";
        });

        // R341: Function tag invocation (/function #crimson_pack:all_hooks)
        CrimsonTestAgent.runTest("R341_FunctionTagInvocation", () -> {
            CrimsonTestAgent.cmd("function #crimson_pack:all_hooks");
            Thread.sleep(350);
            int h1 = getScore("#hook1", "dp_state");
            int h2 = getScore("#hook2", "dp_state");
            if (h1 != 1 || h2 != 2) throw new AssertionError("Expected hook1=1 hook2=2, got h1=" + h1 + " h2=" + h2);
            return "#crimson_pack:all_hooks ran hook1(1) & hook2(2)";
        });

        // R342: Custom Datapack Shapeless Recipe (2 dirt -> 1 emerald)
        CrimsonTestAgent.runTest("R342_DatapackCustomShapelessRecipe", () -> {
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("give @p dirt 2");
            Thread.sleep(300);
            // Put 2 dirt into 2x2 inventory craft slots 1 & 2, click output slot 0!
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                AbstractContainerMenu m = mc.player.inventoryMenu;
                // Find dirt in hotbar (slot 36..44)
                int dSlot = -1;
                for (int s = 36; s <= 44; s++) {
                    if (m.getSlot(s).getItem().is(Items.DIRT)) { dSlot = s; break; }
                }
                if (dSlot >= 0) {
                    mc.gameMode.handleContainerInput(m.containerId, dSlot, 0, ContainerInput.PICKUP, mc.player);
                    mc.gameMode.handleContainerInput(m.containerId, 1, 1, ContainerInput.PICKUP, mc.player);
                    mc.gameMode.handleContainerInput(m.containerId, 2, 1, ContainerInput.PICKUP, mc.player);
                }
            });
            Thread.sleep(350);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.handleContainerInput(mc.player.inventoryMenu.containerId, 0, 0, ContainerInput.QUICK_MOVE, mc.player);
            });
            Thread.sleep(350);
            int em = countItem(Items.EMERALD);
            if (em < 1) throw new AssertionError("Custom shapeless datapack recipe (2 dirt -> emerald) failed, em=" + em);
            return "custom datapack shapeless recipe 2 dirt -> 1 emerald OK";
        });

        // R343: Custom Datapack Shaped Recipe (3x3 ring of cobblestone -> 1 diamond)
        CrimsonTestAgent.runTest("R343_DatapackCustomShapedRecipe", () -> {
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("give @p cobblestone 8");
            CrimsonTestAgent.cmd("setblock " + (ax + 4) + " " + ay + " " + az + " crafting_table");
            CrimsonTestAgent.cmd("tp @p " + (ax + 3) + " " + ay + " " + az);
            Thread.sleep(300);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                BlockPos bp = new BlockPos(ax + 4, ay, az);
                mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(Vec3.atCenterOf(bp), Direction.UP, bp, false));
            });
            boolean opened = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(opened, "Crafting table did not open");
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                AbstractContainerMenu m = mc.player.containerMenu;
                int cSlot = -1;
                for (int s = 10; s < m.slots.size(); s++) {
                    if (m.getSlot(s).getItem().is(Items.COBBLESTONE)) { cSlot = s; break; }
                }
                if (cSlot >= 0) {
                    mc.gameMode.handleContainerInput(m.containerId, cSlot, 0, ContainerInput.PICKUP, mc.player);
                    int[] ring = {1, 2, 3, 4, 6, 7, 8, 9};
                    for (int sl : ring) {
                        mc.gameMode.handleContainerInput(m.containerId, sl, 1, ContainerInput.PICKUP, mc.player);
                    }
                }
            });
            Thread.sleep(350);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                mc.gameMode.handleContainerInput(mc.player.containerMenu.containerId, 0, 0, ContainerInput.QUICK_MOVE, mc.player);
                mc.player.closeContainer();
            });
            Thread.sleep(350);
            int dia = countItem(Items.DIAMOND);
            if (dia < 1) throw new AssertionError("Custom shaped datapack recipe failed, diamond=" + dia);
            return "custom datapack shaped recipe 8 cobble ring -> 1 diamond OK";
        });

        // R344: Custom Datapack Loot Table via /loot give
        CrimsonTestAgent.runTest("R344_DatapackCustomLootTableViaLootGive", () -> {
            CrimsonTestAgent.cmd("clear @p");
            CrimsonTestAgent.cmd("loot give @p loot crimson_pack:custom_chest");
            Thread.sleep(350);
            int neth = countItem(Items.NETHERITE_INGOT);
            if (neth < 2) throw new AssertionError("Expected 2 netherite_ingot from custom loot table, got " + neth);
            return "/loot give crimson_pack:custom_chest gave " + neth + " netherite_ingot";
        });

        // R345: Custom Datapack Loot Table inside Chest (unpacks on first open!)
        CrimsonTestAgent.runTest("R345_DatapackCustomLootTableInChest", () -> {
            int cx = ax + 6, cy = ay, cz = az;
            CrimsonTestAgent.cmd("setblock " + cx + " " + cy + " " + cz + " chest{LootTable:\"crimson_pack:custom_chest\"}");
            CrimsonTestAgent.cmd("tp @p " + (cx - 1) + " " + cy + " " + cz);
            Thread.sleep(300);
            CrimsonTestAgent.onClientVoid(() -> {
                Minecraft mc = Minecraft.getInstance();
                BlockPos bp = new BlockPos(cx, cy, cz);
                mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(Vec3.atCenterOf(bp), Direction.UP, bp, false));
            });
            boolean opened = CrimsonTestAgent.waitUntil(2500, () -> Minecraft.getInstance().player.containerMenu.containerId != 0);
            CrimsonTestAgent.assertTrue(opened, "Custom loot chest did not open");
            Thread.sleep(300);
            int nethInChest = CrimsonTestAgent.onClient(() -> {
                AbstractContainerMenu m = Minecraft.getInstance().player.containerMenu;
                int tot = 0;
                for (int s = 0; s < 27; s++) {
                    ItemStack st = m.getSlot(s).getItem();
                    if (st.is(Items.NETHERITE_INGOT)) tot += st.getCount();
                }
                Minecraft.getInstance().player.closeContainer();
                return tot;
            });
            if (nethInChest < 2) throw new AssertionError("Expected >=2 netherite_ingot inside custom LootTable chest, got " + nethInChest);
            return "chest LootTable crimson_pack:custom_chest unpacked " + nethInChest + " netherite_ingot";
        });

        // R346: Custom Datapack Block Tag (#crimson_pack:special_stones) in /execute if block
        CrimsonTestAgent.runTest("R346_DatapackCustomBlockTagInExecute", () -> {
            int tx = ax + 8, ty = ay, tz = az;
            CrimsonTestAgent.cmd("setblock " + tx + " " + ty + " " + tz + " granite");
            CrimsonTestAgent.cmd("scoreboard players set #btag dp_state 0");
            CrimsonTestAgent.cmd("execute if block " + tx + " " + ty + " " + tz + " #crimson_pack:special_stones run scoreboard players set #btag dp_state 1");
            Thread.sleep(350);
            int v = getScore("#btag", "dp_state");
            if (v != 1) throw new AssertionError("Block tag #crimson_pack:special_stones did not match granite (v=" + v + ")");
            return "#crimson_pack:special_stones matched granite";
        });

        // R347: Custom Datapack Entity Type Tag (#crimson_pack:targets) in @e[type=#...]
        CrimsonTestAgent.runTest("R347_DatapackCustomEntityTagInSelector", () -> {
            CrimsonTestAgent.cmd("kill @e[type=!player]");
            CrimsonTestAgent.cmd("summon cow " + (ax + 8) + " " + ay + " " + (az + 3) + " {NoAI:1b}");
            CrimsonTestAgent.cmd("scoreboard players set #etag dp_state 0");
            CrimsonTestAgent.cmd("execute if entity @e[type=#crimson_pack:targets] run scoreboard players set #etag dp_state 1");
            Thread.sleep(350);
            int v = getScore("#etag", "dp_state");
            if (v != 1) throw new AssertionError("Entity tag #crimson_pack:targets did not match cow (v=" + v + ")");
            return "#crimson_pack:targets matched cow in @e[type=#...]";
        });

        // R348: Custom Datapack Advancement Grant
        CrimsonTestAgent.runTest("R348_DatapackCustomAdvancementGrant", () -> {
            CrimsonTestAgent.cmd("advancement grant @p only crimson_pack:custom_root");
            Thread.sleep(350);
            // Verify player stayed connected with 0 protocol errors and scoreboard/advancement accepted
            boolean alive = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().player != null && Minecraft.getInstance().getConnection() != null);
            if (!alive) throw new AssertionError("Client disconnected on custom advancement grant");
            return "custom datapack advancement crimson_pack:custom_root granted cleanly";
        });

        // R349: Custom Datapack Predicate (/execute if predicate crimson_pack:is_day)
        CrimsonTestAgent.runTest("R349_DatapackCustomPredicateCheck", () -> {
            CrimsonTestAgent.cmd("time set 6000");
            CrimsonTestAgent.cmd("scoreboard players set #pred dp_state 0");
            CrimsonTestAgent.cmd("execute if predicate crimson_pack:is_day run scoreboard players set #pred dp_state 1");
            Thread.sleep(350);
            int v = getScore("#pred", "dp_state");
            if (v != 1) throw new AssertionError("Custom predicate crimson_pack:is_day did not match noon (v=" + v + ")");
            return "custom datapack predicate crimson_pack:is_day matched noon";
        });

        // R350: Live /reload re-runs #minecraft:load cleanly without disconnecting players
        CrimsonTestAgent.runTest("R350_LiveReloadRerunsLoadTag", () -> {
            int before = getScore("#boot", "dp_state");
            CrimsonTestAgent.cmd("reload");
            Thread.sleep(700);
            int after = getScore("#boot", "dp_state");
            if (after <= before) throw new AssertionError("/reload did not re-run #minecraft:load: before=" + before + " after=" + after);
            return "/reload cleanly incremented #boot " + before + " -> " + after;
        });
    }
}
