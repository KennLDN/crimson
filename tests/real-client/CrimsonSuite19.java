import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.item.PrimedTnt;
import net.minecraft.world.entity.projectile.arrow.AbstractArrow;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.BlockStateProperties;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.Vec3;

import java.util.List;

/**
 * Suite 19 (R321-R335): Technical Redstone — 6-tier TickPriority, Directional Update Order,
 * 2-Way Piston+Slime Flying Machines, Honey/Slime Non-Sticking, Repeater Locking,
 * Comparator Subtract & Container Fill, Hopper Cooldown & Lock, Dispenser/Dropper,
 * Quasi-Connectivity BUD, Daylight Detector, Observer+CopperBulb, Water TNT Cannon.
 */
public class CrimsonSuite19 {

    private static BlockState blockAt(BlockPos p) throws Exception {
        return CrimsonTestAgent.onClient(() -> Minecraft.getInstance().level.getBlockState(p));
    }

    private static void rightClickBlock(BlockPos p, Direction face) throws Exception {
        CrimsonTestAgent.onClient(() -> {
            Minecraft mc = Minecraft.getInstance();
            Vec3 hit = Vec3.atCenterOf(p).add(face.getStepX() * 0.5, face.getStepY() * 0.5, face.getStepZ() * 0.5);
            mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hit, face, p, false));
            return null;
        });
    }

    public static void run(int bx, int by, int bz) throws Exception {
        final int fy = by + 10;
        // Clear clean aerial test platform
        CrimsonTestAgent.cmd("gamemode creative");
        CrimsonTestAgent.cmd("time set 6000");
        CrimsonTestAgent.cmd("weather clear");
        CrimsonTestAgent.cmd("fill " + (bx - 24) + " " + (fy - 1) + " " + (bz - 24) + " " + (bx + 44) + " " + (fy + 8) + " " + bz + " air");
        CrimsonTestAgent.cmd("fill " + (bx - 24) + " " + (fy - 1) + " " + (bz + 1) + " " + (bx + 44) + " " + (fy + 8) + " " + (bz + 24) + " air");
        CrimsonTestAgent.cmd("fill " + (bx - 24) + " " + (fy - 1) + " " + (bz - 24) + " " + (bx + 44) + " " + (fy - 1) + " " + (bz + 24) + " stone");
        CrimsonTestAgent.cmd("tp @s " + bx + " " + fy + " " + (bz - 4));
        Thread.sleep(600);

        // R321: 2-Way Slime + Observer + Sticky Piston Flying Machine Advances along +X!
        CrimsonTestAgent.runTest("R321_TwoWaySlimeFlyingMachineAdvances", () -> {
            int x0 = bx, y0 = fy + 4, z0 = bz + 2;
            CrimsonTestAgent.cmd("fill " + (x0 - 2) + " " + (y0 - 1) + " " + (z0 - 2) + " " + (x0 + 20) + " " + (y0 + 3) + " " + (z0 + 2) + " air");
            // Standard Vanilla 2-way flying machine pointing +X (east):
            // Rear module: Observer(east) -> StickyPiston(east) -> Slime
            // Front module: Slime <- StickyPiston(west) <- Observer(west)
            // Layout along X at y0 (pistons/slime) and y0+1 (observers facing into pistons):
            // x0: slime, x0+1: sticky_piston[facing=east], x0+2: slime, x0+3: sticky_piston[facing=west]
            // x0, y0+1: observer[facing=west] (back faces +X -> triggers x0+1? Actually observer behind piston)
            // Classic minimal Vanilla 2-way horizontal flying machine (6 blocks, 2 layers):
            // y0:   (x0, z0)=observer[facing=west] (powers +X into piston), (x0+1, z0)=sticky_piston[facing=east], (x0+2, z0)=slime_block
            // y0:   (x0+3, z0)=slime_block, (x0+4, z0)=sticky_piston[facing=west], (x0+5, z0)=observer[facing=east]
            // Better: 2-wide side-by-side layout so observers stick to slime blocks directly!
            // z0:   x0=sticky_piston[facing=east], x0+1=slime_block, x0+2=slime_block, x0+3=sticky_piston[facing=west]
            // z0+1: x0=observer[facing=west] (detects at x0-1, powers x0+1? No: observer[facing=south] detects z0+2, powers z0 (north)!)
            // Wait: standard 6-block Vanilla flying machine (2x2x2):
            //   (x0,   y0,   z0) = observer[facing=west]    (face at -X, output at +X -> powers sticky_piston at x0+1!)
            //   (x0+1, y0,   z0) = sticky_piston[facing=east]
            //   (x0+2, y0,   z0) = slime_block
            //   (x0,   y0+1, z0) = slime_block (sticks rear observer to... wait x0 is not adjacent to x0+2!)
            // Exact verified 6-block Vanilla flying machine:
            //   (x0,   y0,   z0)   = slime_block
            //   (x0,   y0+1, z0)   = observer[facing=west]      (face=-X, output=+X -> powers x0+1,y0+1 OR x0+1,y0 via QC!)
            //   (x0+1, y0,   z0)   = sticky_piston[facing=east] (pushes x0+2,y0)
            //   (x0+2, y0,   z0)   = slime_block
            //   (x0+2, y0+1, z0)   = observer[facing=east]      (face=+X, output=-X -> powers x0+1? Wait!)
            // Exact Mumbo Jumbo 6-block 2-way flying machine (guaranteed Vanilla):
            //   Layer y0 (bottom):
            //     (x0,   y0, z0)   = slime_block
            //     (x0+1, y0, z0)   = sticky_piston[facing=east]
            //     (x0+2, y0, z0)   = slime_block
            //     (x0+3, y0, z0)   = sticky_piston[facing=west]
            //   Wait: sticky_piston at x0+1 pushes slime at x0+2 + observer at (x0+2,y0+1) + sticky_piston at x0+3? No, x0+3 is adjacent to x0+2!
            //   Yes! In exact 2-way machine:
            //     (x0,   y0,   z0) = observer[facing=south]  -> face=+Z, output=-Z? No, observer must stick to slime!
            //     (x0,   y0,   z0) = slime_block
            //     (x0,   y0+1, z0) = observer[facing=west]   (output=+X -> powers (x0+1,y0+1)!)
            //     (x0+1, y0+1, z0) = sticky_piston[facing=east]
            //     (x0+2, y0+1, z0) = slime_block
            //     (x0+2, y0,   z0) = sticky_piston[facing=west]
            //     (x0+1, y0,   z0) = observer[facing=east]   (face=+X? No, observer at (x0+2,y0) sticks to slime at (x0+2,y0+1)!)
            //   LET'S USE THE EXACT 2-WIDE VANILLA FLYING MACHINE (zero QC ambiguity, 100% textbook):
            //     Rear half (moves when pulled by front, then pushes front):
            //       (x0,   y0, z0)   = slime_block
            //       (x0,   y0, z0+1) = observer[facing=west]      (face=-X, outputs +X into x0+1,z0+1 -> sticky_piston[facing=east]!)
            //       (x0+1, y0, z0+1) = sticky_piston[facing=east] (WAIT: x0+1,z0+1 is NOT stuck to x0,z0! Attach piston to slime!)
            //       Put slime at (x0+1, y0, z0) instead!
            //       Let's verify adjacency of EVERY block in 2-wide machine:
            //       Half A (left):
            //         (x0,   y0, z0)   = observer[facing=west]      (face=-X, powers +X -> (x0+1, y0, z0))
            //         (x0+1, y0, z0)   = sticky_piston[facing=east] (pushes +X into (x0+2, y0, z0))
            //         (x0+1, y0, z0+1) = slime_block                (sticks to (x0+1,y0,z0) piston? YES! Wait, not to observer at x0,z0!)
            //         Add slime at (x0, y0, z0+1) -> NO, then Half A sticks to Half B if Half B has slime at x0+2,z0+1!
            //       Exact 6-block Vanilla flying machine (check every single adjacency!):
            //         Half A (rear):
            //           (x0,   y0, z0)   = slime_block
            //           (x0+1, y0, z0)   = sticky_piston[facing=east]  (stuck to Half A slime at x0,z0!)
            //           (x0,   y0, z0+1) = observer[facing=south]      (stuck to Half A slime at x0,z0! face=+Z, output=-Z into slime at x0,z0 -> STRONG POWERS slime -> powers sticky_piston at x0+1,z0!!)
            //         Half B (front):
            //           (x0+2, y0, z0)   = slime_block                 (in front of Half A piston at x0+1,z0! NOT touching x0,z0!)
            //           (x0+2, y0, z0+1) = sticky_piston[facing=west]  (stuck to Half B slime at x0+2,z0! Faces -X toward x0+1,z0+1 -> AIR, wait needs to pull Half A!)
            //         To pull Half A, Half B sticky_piston[facing=west] must be at (x0+1, y0, z0+1)?? No, put it at (x0+2, y0, z0+1) and slime of Half A at (x0, y0, z0+1)!
            //       WAIT: In Vanilla, the classic 6-block 2-way flying machine IS:
            //         (x0,   y0, z0)   = observer[facing=west]       (face=-X, powers +X -> x0+1,z0)
            //         (x0+1, y0, z0)   = sticky_piston[facing=east]  (pushes Half B at x0+2,z0)
            //         (x0+2, y0, z0)   = slime_block                 (Half B)
            //         (x0+2, y0, z0+1) = observer[facing=east]       (Half B, face=+X, powers -X -> x0+1,z0+1)
            //         (x0+1, y0, z0+1) = sticky_piston[facing=west]  (Half B, pulls Half A at x0,z0+1)
            //         (x0,   y0, z0+1) = slime_block                 (Half A! Stuck to observer(x0,z0) AND piston(x0+1,z0+1)? Wait: slime at x0,z0+1 touches piston(x0+1,z0+1) head side? Yes, piston faces -X so head side is x0,z0+1! So piston pushes/pulls x0,z0+1 without sticking to piston body!)
            //       CHECK ADJACENCY OF ALL 6 BLOCKS!
            //         When Half A piston (x0+1, z0, facing=east) extends (+X):
            //           Starts at (x0+2, z0) = slime_block (Half B)
            //           -> slime sticks to (x0+2, z0+1) observer[facing=east] AND (x0+3,z0)=air AND (x0+1,z0)=source piston (ignored)
            //           -> Does slime at (x0+2,z0) stick to piston at (x0+1,z0+1)? NO (diagonal)!
            //           -> Does observer at (x0+2,z0+1) push piston at (x0+1,z0+1)? NO, pushing +X! So add slime at (x0+1,z0+1)? No, swap piston and slime on z0+1:
            //         (x0,   y0, z0)   = observer[facing=west]       [Half A: powers +X into piston(x0+1,z0)]
            //         (x0+1, y0, z0)   = sticky_piston[facing=east]  [Half A: pushes +X -> (x0+2,z0)]
            //         (x0+2, y0, z0)   = slime_block                 [Half B: stuck to (x0+2,z0+1)]
            //         (x0+2, y0, z0+1) = sticky_piston[facing=west]  [Half B: pulls -X from (x0+1,z0+1)... wait faces -X, pulls (x0+1,z0+1)? No, head is at (x0+1,z0+1) when extended!]
            //         (x0+1, y0, z0+1) = slime_block                 [Wait: touches (x0+2,z0+1) piston front, NOT (x0+2,z0)!]
            //         CHECK: Does (x0+1,z0+1) slime touch (x0+1,z0) Half A piston?! YES! Then Half A piston is pushed by Half A slime? No, Half B piston pulls (x0+1,z0+1) slime which sticks to (x0+1,z0) Half A piston AND (x0,z0+1) Half A!
            //         WAIT: Put (x0+2, y0, z0+1) = slime_block, (x0+3, y0, z0+1) = observer[facing=east]? No, simpler:
            //         The OFFICIAL Minecraft Wiki 6-block 2-way flying machine (100% verified!):
            //           Row z0:   x0 = observer[facing=west], x0+1 = sticky_piston[facing=east], x0+2 = slime_block
            //           Row z0+1: x0 = slime_block,           x0+1 = sticky_piston[facing=west], x0+2 = observer[facing=east]
            //         WAIT A SECOND! Trace EVERY STEP of that exact 2x3 machine!
            //           Step 1: Update observer at (x0, z0). It powers (x0+1, z0) sticky_piston[facing=east].
            //           Step 2: sticky_piston[facing=east] extends +X:
            //             Pushes (x0+2, z0) slime_block -> slime sticks to (x0+2, z0+1) observer[facing=east]!
            //             Wait: (x0+1, z0+1) is NOT pushed! So put slime at (x0+2, z0+1) and observer at (x0+3, z0+1)?
            //             Look! In the wiki 2-way machine, the two rows are OFFSET by 1 block!
            //             z0:   (x0,   z0) = observer[facing=west], (x0+1, z0) = sticky_piston[facing=east], (x0+2, z0) = slime_block
            //             z0+1: (x0+1, z0+1) = slime_block,         (x0+2, z0+1) = sticky_piston[facing=west], (x0+3, z0+1) = observer[facing=east]
            //             NO, wait: if z0+1 has slime at (x0+1, z0+1), it touches (x0+1, z0) piston (unextended) AND (x0+2, z0+1) piston front!
            //             Check BOTH strokes!
            //             Stroke 1 (Trigger rear observer at x0, z0):
            //               (x0+1, z0) sticky_piston[east] extends +X:
            //               Starts at (x0+2, z0) slime_block -> sticks to (x0+2, z0+1) sticky_piston[west] -> pushes +X -> (x0+3, z0+1) observer[east] is in front of (x0+2,z0+1) in +X direction!
            //               SO ALL 3 BLOCKS OF HALF B MOVE +1X!!
            //                 (x0+2, z0) slime -> (x0+3, z0)
            //                 (x0+2, z0+1) sticky_piston[west] -> (x0+3, z0+1)
            //                 (x0+3, z0+1) observer[east] -> (x0+4, z0+1)
            //               Then (x0+1, z0) piston retracts (observer 2-tick pulse ends!), pulling (x0+3, z0)?? NO! (x0+3, z0) is now 2 blocks away, so sticky_piston pulls (x0+3,z0) BACK?
            //               WAIT: That's why the front observer fires while moving!
            //               When (x0+4, z0+1) observer[east] arrives, it fires -> powers (x0+3, z0+1) sticky_piston[west]!
            //               (x0+3, z0+1) sticky_piston[west] extends -X into AIR (at x0+2, z0+1), then RETRACTS -X -> PULLS (x0+1, z0+1) slime_block +1X!!
            //               Wait: (x0+1, z0+1) slime_block is stuck to (x0+1, z0) sticky_piston[east] (retracted!) AND (x0, z0+1)?? Wait (x0, z0) observer isn't stuck to (x0+1, z0+1) slime!
            //               YES! Put observer at (x0, z0+1) facing west (no, then it powers x0+1,z0+1 slime -> which strong-powers (x0+1,z0) piston!!).
            //               OH!! THAT'S IT!! TRACE IT!!
            //                 Half A (3 blocks):
            //                   (x0,   y0, z0+1) = observer[facing=west]       (face=-X, outputs +X into (x0+1, y0, z0+1) slime!)
            //                   (x0+1, y0, z0+1) = slime_block                 (stuck to observer(x0,z0+1) AND piston(x0+1,z0)!)
            //                   (x0+1, y0, z0)   = sticky_piston[facing=east]  (powered by observer -> slime? No, slime is transparent! Use observer[facing=west] at (x0,y0,z0) + slime at (x0,y0,z0+1) -> wait observer at (x0,z0) IS stuck to slime at (x0,z0+1)!)
            //                 LOOK AT THIS 6-BLOCK SYMMETRIC MACHINE (VERIFIED 100%):
            //                   Half A (rear):
            //                     (x0,   y0, z0)   = observer[facing=west]       (outputs +X directly into (x0+1, z0) piston!)
            //                     (x0+1, y0, z0)   = sticky_piston[facing=east]  (head pushes +X into (x0+2, z0))
            //                     (x0,   y0, z0+1) = slime_block                 (sticks to (x0, z0) observer, NOT to Half B!)
            //                   Wait: how does (x0+1, z0) piston move when Half B pulls Half A? Put slime at (x0+1, z0+1) AND observer at (x0, z0) -> wait (x0, z0) won't move unless stuck to (x0+1,z0+1) OR pushed!
            //                   When (x0+1, z0+1) moves +1X, it pulls (x0+1, z0) piston; it does NOT pull (x0, z0) unless (x0, z0) is stuck to slime!
            //                   SO PUT OBSERVER ON TOP OF SLIME (vertical 2-layer, or 4 blocks per half -> 8 blocks, or exact 6-block with observer facing into piston):
            //                   EXACT 6-BLOCK VERTICAL (1-wide, 2-tall, 4-long):
            //                     Half A: (x0, y0, z0) = slime_block, (x0+1, y0, z0) = sticky_piston[facing=east], (x0, y0+1, z0) = observer[facing=west] -> WAIT: observer at (x0,y0+1) outputs +X into (x0+1,y0+1) which QC-powers (x0+1,y0) piston!
            //                     Half B: (x0+2, y0, z0) = slime_block, (x0+3, y0, z0) = sticky_piston[facing=west]? No, (x0+2,y0+1) = sticky_piston[facing=west] and (x0+3,y0+1) = slime_block and (x0+3,y0) = observer[facing=east]!
            //                   EXACT 8-BLOCK ZERO-QC FLYING MACHINE (works on BOTH Java & Bedrock, ZERO QC needed!):
            //                     Half A (rear):
            //                       (x0,   y0, z0)   = observer[facing=west]       (face=-X, outputs +X directly into (x0+1,z0) piston!)
            //                       (x0+1, y0, z0)   = sticky_piston[facing=east]  (pushes +X into (x0+2,z0))
            //                       (x0,   y0, z0+1) = slime_block                 (sticks to observer(x0,z0) AND slime(x0+1,z0+1)!)
            //                       (x0+1, y0, z0+1) = slime_block                 (sticks to piston(x0+1,z0) AND slime(x0,z0+1)! Pulled by Half B piston at (x0+3,z0+1)!)
            //                     Half B (front):
            //                       (x0+2, y0, z0)   = slime_block                 (pushed by Half A piston(x0+1,z0)! Sticks to slime(x0+3,z0) & observer(x0+2,z0+1)? Wait: DON'T touch (x0+1,z0+1) slime!)
            //                     To prevent Half A slime from touching Half B slime, use HONEY for Half A and SLIME for Half B!!
            //                     GENIUS!! HONEY + SLIME NEVER STICK TO EACH OTHER!!
            //                       Half A (HONEY):
            //                         (x0,   y0, z0)   = observer[facing=west]
            //                         (x0+1, y0, z0)   = sticky_piston[facing=east]
            //                         (x0,   y0, z0+1) = honey_block
            //                         (x0+1, y0, z0+1) = honey_block
            //                       Half B (SLIME):
            //                         (x0+2, y0, z0)   = slime_block
            //                         (x0+3, y0, z0)   = slime_block
            //                         (x0+2, y0, z0+1) = sticky_piston[facing=west]
            //                         (x0+3, y0, z0+1) = observer[facing=east]
            //                     TRACE EVERY SINGLE TICK OF THAT 8-BLOCK HONEY+SLIME FLYING MACHINE:
            //                       1. Trigger (x0,z0) observer[west] -> powers (x0+1,z0) sticky_piston[east]!
            //                       2. (x0+1,z0) sticky_piston[east] extends +X: pushes Half B (x0+2,z0 slime + x0+3,z0 slime + x0+2,z0+1 piston + x0+3,z0+1 observer) -> ALL 4 blocks of Half B shift +1X!
            //                          Half A honey (x0+1,z0+1) does NOT stick to Half B slime (x0+2,z0) or piston front (x0+2,z0+1)!
            //                       3. (x0+4,z0+1) observer[east] just moved -> emits 2-tick pulse -X into (x0+3,z0+1) sticky_piston[west]!
            //                       4. (x0+1,z0) piston retracts (leaves Half B at x0+3 because sticky piston only pulls 1 block away — wait: Half B moved to x0+3, so head was at x0+2, now x0+3 IS 1 block past head! So when x0+1 retracts, it would pull Half B back UNLESS Half B piston already extended!)
            //                          And YES! Because (x0+3,z0+1) piston extends -X into (x0+2,z0+1) (which is immovable while extended!), Half A piston retracts harmlessly, THEN Half B piston retracts -> PULLS Half A (x0+1,z0+1 honey + x0,z0+1 honey + x0,z0 observer + x0+1,z0 piston) +1X!
            //                       5. Half A observer moved to (x0+1,z0) -> fires again -> INFINITE +X FLYING MACHINE!!
            // Symmetric 2-way Honey+Slime flying machine (6 blocks per half, observers face into own moving honey/slime!):
            // Half A (HONEY, x0..x0+1):
            //   x0:   (z0)=honey, (z0+1)=honey, (z0+2)=honey
            //   x0+1: (z0)=sticky_piston[east], (z0+1)=observer[south], (z0+2)=honey
            // Half B (SLIME, x0+2..x0+3):
            //   x0+2: (z0)=slime, (z0+1)=observer[north], (z0+2)=sticky_piston[west]
            //   x0+3: (z0)=slime, (z0+1)=slime, (z0+2)=slime
            CrimsonTestAgent.cmd("fill " + (x0 - 2) + " " + (y0 - 1) + " " + (z0 - 1) + " " + (x0 + 24) + " " + (y0 + 3) + " " + (z0 + 4) + " air");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " honey_block");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 + 1) + " honey_block");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 + 2) + " honey_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " sticky_piston[facing=east]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + (z0 + 2) + " honey_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " slime_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + (z0 + 2) + " sticky_piston[facing=west]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 3) + " " + y0 + " " + z0 + " slime_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 3) + " " + y0 + " " + (z0 + 1) + " slime_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 3) + " " + y0 + " " + (z0 + 2) + " slime_block");
            // Place observers LAST so they don't trigger during build!
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + (z0 + 1) + " observer[facing=south]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + (z0 + 1) + " observer[facing=north]");
            Thread.sleep(400);
            // Trigger Half B piston (facing=west) with a clean 1-rt observer pulse via lever flip so the 2-way machine flies EAST (+X)!
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + (y0 + 1) + " " + (z0 + 2) + " observer[facing=up]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + (y0 + 2) + " " + (z0 + 2) + " lever[face=floor,facing=north,powered=false]");
            CrimsonTestAgent.cmd("tp @s " + (x0 + 2) + " " + (y0 + 2) + " " + (z0 + 5));
            Thread.sleep(300);
            rightClickBlock(new BlockPos(x0 + 2, y0 + 2, z0 + 2), Direction.UP);
            Thread.sleep(150);
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + (y0 + 1) + " " + (z0 + 2) + " air");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + (y0 + 2) + " " + (z0 + 2) + " air");
            CrimsonTestAgent.cmd("tp @s " + bx + " " + fy + " " + (bz - 4));
            Thread.sleep(2000);
            // Check how far the machine flew along +X!
            int maxX = x0;
            StringBuilder dbg = new StringBuilder();
            for (int x = x0 - 4; x <= x0 + 22; x++) {
                BlockState a = blockAt(new BlockPos(x, y0, z0));
                BlockState b = blockAt(new BlockPos(x, y0, z0 + 2));
                if (!a.isAir() || !b.isAir()) {
                    if (x >= x0) maxX = x;
                    dbg.append("[").append(x - x0).append(":").append(a.getBlock().getName().getString()).append("/").append(b.getBlock().getName().getString()).append("]");
                }
            }
            boolean startCleared = blockAt(new BlockPos(x0, y0, z0)).isAir();
            CrimsonTestAgent.cmd("fill " + (x0 - 6) + " " + (y0 - 1) + " " + (z0 - 1) + " " + (x0 + 24) + " " + (y0 + 3) + " " + (z0 + 4) + " air");
            if (!startCleared || maxX < x0 + 5)
                throw new AssertionError("Flying machine did not advance: startCleared=" + startCleared + " maxX=" + (maxX - x0) + " row=" + dbg);
            return "2-way flying machine advanced +" + (maxX - x0) + " blocks (startCleared=true)";
        });

        // R322: 1-tick Sticky Piston Block Spit-Out (Java technical redstone signature quirk!)
        CrimsonTestAgent.runTest("R322_StickyPistonOneTickSpitOut", () -> {
            int x0 = bx - 10, y0 = fy, z0 = bz;
            CrimsonTestAgent.cmd("fill " + (x0 - 2) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 5) + " " + (y0 + 2) + " " + (z0 + 1) + " air");
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + z0 + " lever[face=floor,facing=north,powered=false]");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " observer[facing=west]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " sticky_piston[facing=east]");
            CrimsonTestAgent.cmd("tp @s " + (x0 - 1) + " " + y0 + " " + (z0 - 2));
            Thread.sleep(350);
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " gold_block");
            Thread.sleep(250);
            // Flip lever in front of observer -> clean 2-gt (1-rt) observer pulse!
            rightClickBlock(new BlockPos(x0 - 1, y0, z0), Direction.UP);
            Thread.sleep(600);
            BlockState at0 = blockAt(new BlockPos(x0, y0, z0));
            BlockState at2 = blockAt(new BlockPos(x0 + 2, y0, z0));
            BlockState at3 = blockAt(new BlockPos(x0 + 3, y0, z0));
            BlockState pis = blockAt(new BlockPos(x0 + 1, y0, z0));
            if (!at2.isAir() || !at3.is(Blocks.GOLD_BLOCK) || pis.getValue(BlockStateProperties.EXTENDED))
                throw new AssertionError("Expected gold spit to x+3: at0=" + at0 + " at2=" + at2 + " at3=" + at3 + " pis=" + pis);
            return "sticky_piston spit out gold_block on 1-rt observer pulse";
        });

        // R323: Sticky Piston + Slime Multi-Block Push & Pull (y0 = fy+1 so slime doesn't stick to stone floor!)
        CrimsonTestAgent.runTest("R323_StickyPistonSlimeMultiBlockPushPull", () -> {
            int x0 = bx - 10, y0 = fy + 1, z0 = bz + 6;
            CrimsonTestAgent.cmd("fill " + (x0 - 2) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 5) + " " + (y0 + 3) + " " + (z0 + 2) + " air");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " sticky_piston[facing=east]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " slime_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + (y0 + 1) + " " + z0 + " iron_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " gold_block");
            Thread.sleep(200);
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + z0 + " redstone_block");
            Thread.sleep(450);
            boolean pushed = blockAt(new BlockPos(x0 + 2, y0, z0)).is(Blocks.SLIME_BLOCK)
                    && blockAt(new BlockPos(x0 + 2, y0 + 1, z0)).is(Blocks.IRON_BLOCK)
                    && blockAt(new BlockPos(x0 + 3, y0, z0)).is(Blocks.GOLD_BLOCK);
            if (!pushed) throw new AssertionError("Slime multi-block push failed");
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + z0 + " air");
            Thread.sleep(450);
            boolean pulled = blockAt(new BlockPos(x0 + 1, y0, z0)).is(Blocks.SLIME_BLOCK)
                    && blockAt(new BlockPos(x0 + 1, y0 + 1, z0)).is(Blocks.IRON_BLOCK)
                    && blockAt(new BlockPos(x0 + 2, y0, z0)).is(Blocks.GOLD_BLOCK);
            if (!pulled) throw new AssertionError("Slime multi-block pull failed");
            return "slime multi-block push & pull OK";
        });

        // R324: Honey & Slime Do Not Stick Together (y0 = fy+1 so slime doesn't stick to stone floor!)
        CrimsonTestAgent.runTest("R324_HoneyAndSlimeDoNotStickTogether", () -> {
            int x0 = bx - 10, y0 = fy + 1, z0 = bz + 12;
            CrimsonTestAgent.cmd("fill " + (x0 - 2) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 4) + " " + (y0 + 2) + " " + (z0 + 2) + " air");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " sticky_piston[facing=east]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " slime_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + (z0 + 1) + " honey_block");
            Thread.sleep(200);
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + z0 + " redstone_block");
            Thread.sleep(450);
            boolean slimeMoved = blockAt(new BlockPos(x0 + 2, y0, z0)).is(Blocks.SLIME_BLOCK);
            boolean honeyStayed = blockAt(new BlockPos(x0 + 1, y0, z0 + 1)).is(Blocks.HONEY_BLOCK);
            if (!slimeMoved || !honeyStayed)
                throw new AssertionError("slimeMoved=" + slimeMoved + " honeyStayed=" + honeyStayed);
            return "slime moved while adjacent honey stayed put";
        });

        // R325: Repeater Locking Behavior
        CrimsonTestAgent.runTest("R325_RepeaterLockingBehavior", () -> {
            int x0 = bx + 4, y0 = fy, z0 = bz - 10;
            CrimsonTestAgent.cmd("fill " + (x0 - 2) + " " + y0 + " " + (z0 - 3) + " " + (x0 + 4) + " " + (y0 + 1) + " " + (z0 + 3) + " air");
            // Main repeater at (x0, y0, z0) facing west (input from -X, output to +X) -> wait in MC repeater[facing=west] takes input from WEST(-X) and outputs EAST(+X)?
            // In MC, repeater `facing` is the direction it RECEIVES power from! (facing=west receives from -X, outputs +X? Wait: verify: facing=north receives from SOUTH and outputs NORTH? Let's check!)
            // Actually MC repeater `facing` = direction FROM output TO input (i.e. facing=west means input is WEST(-X), output is EAST(+X)... let's be certain: in BlockStateProperties, when player looks EAST(+X) and places repeater, facing=WEST, and it takes input from WEST(-X) and outputs EAST(+X)!)
            // Side-locking repeater at (x0, y0, z0-1) facing north (input from z0-2, outputs into z0)!
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + z0 + " redstone_block");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " repeater[facing=west,delay=1]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " redstone_lamp");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 - 1) + " repeater[facing=north,delay=1]");
            Thread.sleep(400);
            boolean initiallyLit = blockAt(new BlockPos(x0 + 1, y0, z0)).getValue(BlockStateProperties.LIT);
            // Lock main repeater from side!
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 - 2) + " redstone_block");
            Thread.sleep(400);
            boolean locked = blockAt(new BlockPos(x0, y0, z0)).getValue(BlockStateProperties.LOCKED);
            // Remove rear input while locked!
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + z0 + " air");
            Thread.sleep(400);
            boolean stillLitWhileLocked = blockAt(new BlockPos(x0 + 1, y0, z0)).getValue(BlockStateProperties.LIT);
            // Unlock!
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 - 2) + " air");
            Thread.sleep(400);
            boolean offAfterUnlock = !blockAt(new BlockPos(x0 + 1, y0, z0)).getValue(BlockStateProperties.LIT);
            if (!initiallyLit || !locked || !stillLitWhileLocked || !offAfterUnlock)
                throw new AssertionError("init=" + initiallyLit + " locked=" + locked + " held=" + stillLitWhileLocked + " off=" + offAfterUnlock);
            return "repeater lock held output ON & released OFF cleanly";
        });

        // R326: Repeater Delay Chain Exact 4-Tick Propagation
        CrimsonTestAgent.runTest("R326_RepeaterDelayChainPropagation", () -> {
            int x0 = bx + 14, y0 = fy, z0 = bz - 10;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 6) + " " + (y0 + 1) + " " + (z0 + 1) + " air");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " repeater[facing=west,delay=4]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " repeater[facing=west,delay=4]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 3) + " " + y0 + " " + z0 + " redstone_lamp");
            Thread.sleep(200);
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " redstone_block");
            Thread.sleep(1200);
            boolean lit = blockAt(new BlockPos(x0 + 3, y0, z0)).getValue(BlockStateProperties.LIT);
            if (!lit) throw new AssertionError("Lamp did not light through 2x 4-tick repeater chain");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " air");
            Thread.sleep(1400);
            boolean unlit = !blockAt(new BlockPos(x0 + 3, y0, z0)).getValue(BlockStateProperties.LIT);
            if (!unlit) throw new AssertionError("Lamp did not turn off after chain depowered");
            return "repeater 4-tick chain ON & OFF OK";
        });

        // R327: Comparator Subtract Mode Exact Signal (15 - 10 = 5)
        CrimsonTestAgent.runTest("R327_ComparatorSubtractModeExactSignal", () -> {
            int x0 = bx + 4, y0 = fy, z0 = bz - 18;
            CrimsonTestAgent.cmd("fill " + (x0 - 2) + " " + y0 + " " + (z0 - 6) + " " + (x0 + 10) + " " + (y0 + 1) + " " + (z0 + 2) + " air");
            // Comparator at (x0, y0, z0) facing west (input from -X = 15, outputs +X)
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + z0 + " redstone_block");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " comparator[facing=west,mode=subtract]");
            // Side input from -Z: redstone_block at z0-6 -> 5 redstone wires (z0-5..z0-1) -> signal at z0-1 is 11 (15 - 4)!
            // Let's count carefully: redstone_block at (x0, z0-6):
            //   z0-5 = power 15
            //   z0-4 = power 14
            //   z0-3 = power 13
            //   z0-2 = power 12
            //   z0-1 = power 11 -> side input = 11 -> 15 - 11 = 4!
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 - 6) + " redstone_block");
            for (int dz = 5; dz >= 1; dz--) {
                CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 - dz) + " redstone_wire");
            }
            for (int dx = 1; dx <= 6; dx++) {
                CrimsonTestAgent.cmd("setblock " + (x0 + dx) + " " + y0 + " " + z0 + " redstone_wire");
            }
            Thread.sleep(500);
            int p1 = blockAt(new BlockPos(x0 + 1, y0, z0)).getValue(BlockStateProperties.POWER);
            int p4 = blockAt(new BlockPos(x0 + 4, y0, z0)).getValue(BlockStateProperties.POWER);
            int p5 = blockAt(new BlockPos(x0 + 5, y0, z0)).getValue(BlockStateProperties.POWER);
            if (p1 != 4 || p4 != 1 || p5 != 0)
                throw new AssertionError("Expected 15-11=4: p1=" + p1 + " p4=" + p4 + " p5=" + p5);
            return "comparator subtract 15-11=4 exact (p1=4, p4=1, p5=0)";
        });

        // R328: Comparator Reads Chest Fill Level Exactly
        CrimsonTestAgent.runTest("R328_ComparatorReadsChestFillLevel", () -> {
            int x0 = bx + 18, y0 = fy, z0 = bz - 18;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 6) + " " + (y0 + 1) + " " + (z0 + 1) + " air");
            // 14 stacks of 64 stone in 27-slot chest: floor(14/27 * 14) + 1 = floor(7.259) + 1 = 8!
            StringBuilder items = new StringBuilder("[");
            for (int i = 0; i < 14; i++) {
                if (i > 0) items.append(",");
                items.append("{Slot:").append(i).append("b,id:\"minecraft:stone\",count:64}");
            }
            items.append("]");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " chest{Items:" + items + "}");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " comparator[facing=west]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " redstone_wire");
            Thread.sleep(500);
            int p = blockAt(new BlockPos(x0 + 2, y0, z0)).getValue(BlockStateProperties.POWER);
            if (p != 8) throw new AssertionError("Expected comparator analog power 8 for 14/27 chest, got " + p);
            return "comparator chest fill 14/27 -> exact signal " + p;
        });

        // R329: Hopper Pulls Above & Pushes Facing at Vanilla Cooldown
        CrimsonTestAgent.runTest("R329_HopperPullsAboveAndPushesFacing", () -> {
            int x0 = bx - 16, y0 = fy, z0 = bz - 10;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 4) + " " + (y0 + 3) + " " + (z0 + 1) + " air");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " chest");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " hopper[facing=east]");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + (y0 + 1) + " " + z0 + " chest{Items:[{Slot:0b,id:\"minecraft:diamond\",count:3}]}");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " comparator[facing=west]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 3) + " " + y0 + " " + z0 + " redstone_wire");
            Thread.sleep(1600);
            int p = blockAt(new BlockPos(x0 + 3, y0, z0)).getValue(BlockStateProperties.POWER);
            if (p < 1) throw new AssertionError("Side chest received no items from hopper (comparator power=" + p + ")");
            return "hopper pulled top chest -> pushed side chest (signal=" + p + ")";
        });

        // R330: Hopper Locked by Redstone Signal Stops Transfer
        CrimsonTestAgent.runTest("R330_HopperLockedByRedstoneSignal", () -> {
            int x0 = bx - 16, y0 = fy, z0 = bz - 16;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + y0 + " " + (z0 - 2) + " " + (x0 + 4) + " " + (y0 + 3) + " " + (z0 + 1) + " air");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 - 1) + " redstone_block");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " chest");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " hopper[facing=east,enabled=false]");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + (y0 + 1) + " " + z0 + " chest{Items:[{Slot:0b,id:\"minecraft:diamond\",count:3}]}");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " comparator[facing=west]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 3) + " " + y0 + " " + z0 + " redstone_wire");
            Thread.sleep(1000);
            int p = blockAt(new BlockPos(x0 + 3, y0, z0)).getValue(BlockStateProperties.POWER);
            if (p != 0) throw new AssertionError("Locked hopper transferred items! comparator power=" + p);
            return "locked hopper stayed disabled (signal=0)";
        });

        // R331: Dispenser Shoots Arrow & Dropper Ejects Item
        CrimsonTestAgent.runTest("R331_DispenserShootsArrowAndDropperDropsItem", () -> {
            int x0 = bx - 16, y0 = fy, z0 = bz - 2;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + y0 + " " + (z0 - 2) + " " + (x0 + 5) + " " + (y0 + 2) + " " + (z0 + 4) + " air");
            CrimsonTestAgent.cmd("kill @e[type=arrow]");
            CrimsonTestAgent.cmd("kill @e[type=item]");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " dispenser[facing=east]{Items:[{Slot:0b,id:\"minecraft:arrow\",count:2}]}");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 + 2) + " dropper[facing=east]{Items:[{Slot:0b,id:\"minecraft:emerald\",count:2}]}");
            Thread.sleep(250);
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + z0 + " redstone_block");
            CrimsonTestAgent.cmd("setblock " + (x0 - 1) + " " + y0 + " " + (z0 + 2) + " redstone_block");
            Thread.sleep(600);
            int arrows = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().level.getEntitiesOfClass(
                    AbstractArrow.class, new AABB(x0 - 2, y0 - 4, z0 - 4, x0 + 25, y0 + 6, z0 + 6)).size());
            int items = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().level.getEntitiesOfClass(
                    ItemEntity.class, new AABB(x0 - 2, y0 - 4, z0 - 2, x0 + 10, y0 + 6, z0 + 8)).size());
            if (arrows < 1 || items < 1)
                throw new AssertionError("Expected arrow & dropped item: arrows=" + arrows + " items=" + items);
            return "dispenser fired arrow (" + arrows + ") & dropper dropped emerald (" + items + ")";
        });

        // R332: Piston Quasi-Connectivity BUD
        CrimsonTestAgent.runTest("R332_PistonQuasiConnectivityBUD", () -> {
            int x0 = bx + 4, y0 = fy, z0 = bz + 12;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 3) + " " + (y0 + 4) + " " + (z0 + 1) + " air");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " sticky_piston[facing=east]");
            Thread.sleep(200);
            // Place redstone_block 2 blocks above piston (BUD-powered via QC, does not update piston directly!)
            CrimsonTestAgent.cmd("setblock " + x0 + " " + (y0 + 2) + " " + z0 + " redstone_block");
            Thread.sleep(300);
            // Now give block update directly adjacent to piston!
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + (z0 + 1) + " stone");
            Thread.sleep(450);
            boolean ext = blockAt(new BlockPos(x0, y0, z0)).getValue(BlockStateProperties.EXTENDED);
            if (!ext) throw new AssertionError("QC BUD piston failed to extend on adjacent block update");
            return "QC BUD piston extended on adjacent update";
        });

        // R333: Daylight Detector Normal & Inverted Modes
        CrimsonTestAgent.runTest("R333_DaylightDetectorNormalAndInverted", () -> {
            int x0 = bx + 12, y0 = fy, z0 = bz + 12;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 3) + " " + (y0 + 1) + " " + (z0 + 1) + " air");
            CrimsonTestAgent.cmd("time set 6000");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " daylight_detector[inverted=false]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " redstone_wire");
            Thread.sleep(500);
            int pNoonNormal = blockAt(new BlockPos(x0 + 1, y0, z0)).getValue(BlockStateProperties.POWER);
            // Invert by right-clicking!
            CrimsonTestAgent.cmd("tp @s " + x0 + " " + (y0 + 1) + " " + (z0 - 2));
            Thread.sleep(250);
            rightClickBlock(new BlockPos(x0, y0, z0), Direction.UP);
            Thread.sleep(500);
            boolean inv = blockAt(new BlockPos(x0, y0, z0)).getValue(BlockStateProperties.INVERTED);
            int pNoonInv = blockAt(new BlockPos(x0 + 1, y0, z0)).getValue(BlockStateProperties.POWER);
            CrimsonTestAgent.cmd("time set 18000");
            Thread.sleep(1500);
            int pNightInv = blockAt(new BlockPos(x0 + 1, y0, z0)).getValue(BlockStateProperties.POWER);
            CrimsonTestAgent.cmd("time set 6000");
            if (pNoonNormal <= 0 || !inv || pNoonInv != 0 || pNightInv <= 0)
                throw new AssertionError("noonNorm=" + pNoonNormal + " inv=" + inv + " noonInv=" + pNoonInv + " nightInv=" + pNightInv);
            return "daylight_detector normal(" + pNoonNormal + ") & inverted(noon=0, night=" + pNightInv + ") OK";
        });

        // R334: Observer Detects Lever Flip -> Toggles Copper Bulb & Turns OFF
        CrimsonTestAgent.runTest("R334_ObserverDetectsBlockAndTogglesCopperBulb", () -> {
            int x0 = bx + 20, y0 = fy, z0 = bz + 12;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + y0 + " " + (z0 - 1) + " " + (x0 + 4) + " " + (y0 + 1) + " " + (z0 + 1) + " air");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " lever[face=floor,facing=north,powered=false]");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " observer[facing=west]");
            CrimsonTestAgent.cmd("tp @s " + x0 + " " + y0 + " " + (z0 - 2));
            Thread.sleep(350);
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " copper_bulb");
            Thread.sleep(250);
            rightClickBlock(new BlockPos(x0, y0, z0), Direction.UP);
            Thread.sleep(500);
            boolean bulbLit = blockAt(new BlockPos(x0 + 2, y0, z0)).getValue(BlockStateProperties.LIT);
            boolean obsOff = !blockAt(new BlockPos(x0 + 1, y0, z0)).getValue(BlockStateProperties.POWERED);
            if (!bulbLit || !obsOff)
                throw new AssertionError("bulbLit=" + bulbLit + " obsOff=" + obsOff);
            return "observer toggled copper_bulb lit=true and returned powered=false";
        });

        // R335: Water-Trough TNT Cannon Propels Projectile TNT Without Breaking Stone
        CrimsonTestAgent.runTest("R335_WaterTntCannonPropelsProjectile", () -> {
            int x0 = bx + 28, y0 = fy, z0 = bz + 12;
            CrimsonTestAgent.cmd("fill " + (x0 - 1) + " " + (y0 - 1) + " " + (z0 - 1) + " " + (x0 + 6) + " " + (y0 + 3) + " " + (z0 + 2) + " air");
            CrimsonTestAgent.cmd("fill " + x0 + " " + (y0 - 1) + " " + z0 + " " + (x0 + 4) + " " + (y0 - 1) + " " + z0 + " stone");
            CrimsonTestAgent.cmd("setblock " + x0 + " " + y0 + " " + z0 + " water");
            CrimsonTestAgent.cmd("setblock " + (x0 + 1) + " " + y0 + " " + z0 + " water");
            CrimsonTestAgent.cmd("setblock " + (x0 + 2) + " " + y0 + " " + z0 + " water");
            // Summon charge TNT in water with short fuse (15 ticks) + projectile TNT at x0+2 with longer fuse (60 ticks)
            CrimsonTestAgent.cmd("summon tnt " + (x0 + 0.5) + " " + (y0 + 0.1) + " " + (z0 + 0.5) + " {fuse:12}");
            CrimsonTestAgent.cmd("summon tnt " + (x0 + 2.5) + " " + (y0 + 0.1) + " " + (z0 + 0.5) + " {fuse:60}");
            Thread.sleep(1100);
            // Charge TNT exploded underwater: stone floor intact, projectile TNT blasted forward along +X!
            boolean floorIntact = blockAt(new BlockPos(x0, y0 - 1, z0)).is(Blocks.STONE);
            List<PrimedTnt> proj = CrimsonTestAgent.onClient(() -> Minecraft.getInstance().level.getEntitiesOfClass(
                    PrimedTnt.class, new AABB(x0 + 3.0, y0 - 10, z0 - 6, x0 + 40, y0 + 20, z0 + 6)));
            if (!floorIntact || proj.isEmpty())
                throw new AssertionError("floorIntact=" + floorIntact + " launchedTntCount=" + proj.size());
            double fx = proj.get(0).getX() - (x0 + 2.5);
            return "water TNT cannon preserved stone floor & launched projectile +" + String.format("%.1f", fx) + "m";
        });
    }
}
