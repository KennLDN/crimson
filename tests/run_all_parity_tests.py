#!/usr/bin/env python3
"""
Crimson Master Verification & Parity Test Runner.

Runs the full Crimson MC 26.4.1 (Protocol 779 / DataVersion 5141) verification matrix:
  1. Native Blood release unit tests (`blood test --release`, 80/80)
  2. Adversarial Security & Anti-Cheat Suites (S01-S15, S16-S30, S31-S35 = 35/35)
  3. Exhaustive Differential Sweep (89 living mobs + 26 block loot tables)
  4. Live Protocol 779 E2E Suites (Phase 7 T68-T76, Phase 8 T77-T82, Phase 9 T83-T91)
  5. Real Official MC 26.4.1 Client Suites 1-15 (R01-R270) + Cold Restart (R271-R275) + Dual-Client MP (M01-M22)
     inside nested Hyprland (optional --skip-real-client for headless CI).
"""
import argparse
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOOD = os.environ.get("BLOOD_BIN", "/home/kenn/.blood/toolchains/v0.0.20/blood")
HARNESS = os.environ.get(
    "CRIMSON_CLIENT_HARNESS",
    os.path.join(REPO, "tests", "real-client", "run_real_client_harness.py"),
)


def run_step(label: str, cmd: list[str], cwd: str = REPO) -> tuple[str, bool, float]:
    print(f"\n==================== {label} ====================", flush=True)
    t0 = time.monotonic()
    res = subprocess.run(cmd, cwd=cwd)
    dt = time.monotonic() - t0
    ok = res.returncode == 0
    print(f"--> [{ 'PASS' if ok else 'FAIL' }] {label} ({dt:.1f}s)", flush=True)
    return (label, ok, dt)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-real-client", action="store_true")
    ap.add_argument("--real-client-only", action="store_true")
    ap.add_argument("--harness", default="/home/kenn/projects/crimson-client-harness/run_real_client_harness.py")
    args = ap.parse_args()

    harness = args.harness if os.path.exists(args.harness) else HARNESS
    results = []

    if not args.real_client_only:
        results.append(run_step("Blood Release Unit Tests (80 tests)", [BLOOD, "test", "--release"]))
        results.append(run_step("Security Audit S01-S15", [sys.executable, os.path.join(REPO, "tests/security/e2e_security_audit.py")]))
        results.append(run_step("Security Dupes & Mechanics S16-S30", [sys.executable, os.path.join(REPO, "tests/security/e2e_security_dupes.py")]))
        results.append(run_step("Security Extended Fuzz & Races S31-S35", [sys.executable, os.path.join(REPO, "tests/security/e2e_security_extended.py")]))
        results.append(run_step("Exhaustive 89-Mob & 26-Block-Loot Sweep", [sys.executable, os.path.join(REPO, "tests/protocol/e2e_exhaustive_diff.py")]))
        results.append(run_step("Protocol 779 Phase 7 (T68-T76)", [sys.executable, os.path.join(REPO, "tests/protocol/e2e_phase7_full_parity.py")]))
        results.append(run_step("Protocol 779 Phase 8 (T77-T82: 91/91 Mobs)", [sys.executable, os.path.join(REPO, "tests/protocol/e2e_phase8_91_mobs.py")]))
        results.append(run_step("Protocol 779 Phase 9 (T83-T91: 123/123 Comps & Commands)", [sys.executable, os.path.join(REPO, "tests/protocol/e2e_phase9_perfect_parity.py")]))

    if not args.skip_real_client:
        for suite in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "mp", "restart_write", "restart_verify"):
            results.append(run_step(
                f"Real Official MC 26.4.1 Client Suite {suite}",
                [sys.executable, harness, "--target", "crimson", "--suite", suite],
            ))

    print("\n================ MASTER PARITY SUMMARY ================")
    n_pass = 0
    for label, ok, dt in results:
        if ok:
            n_pass += 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {label} ({dt:.1f}s)")
    print(f"TOTAL: {n_pass}/{len(results)} suites passed")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
