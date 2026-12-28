#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Builds every complete example in docs/PLUGINS.md, loads them all into one server and uses them."""
import asyncio, os, re, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_plugin_abi_v2 as live
from test_plugin_abi_v2 import REPO, ask, connect

WORK = os.path.join(REPO, "plugin_docs_e2e_world")
live.WORK, live.PORT = WORK, int(os.environ.get("CRIMSON_TEST_PORT", "25624"))
SAMPLE = os.path.join(REPO, "plugins/samples/hello_blood")


def build():
    doc = open(os.path.join(REPO, "docs/PLUGINS.md")).read()
    files = dict(re.findall(r"<!-- file: (\S+) -->\n```\w+\n(.*?)```", doc, re.S))
    assert set(files) == {"hello_blood/src/main.blood", "hello_c.c", "hello_rust/src/lib.rs", "hello_rust/Cargo.toml", "hello_wasm.c"}, set(files)
    src, out = os.path.join(WORK, "src"), os.path.join(WORK, "plugins")
    shutil.copytree(SAMPLE, os.path.join(src, "hello_blood"), ignore=shutil.ignore_patterns("build", ".blood"))
    sample = open(os.path.join(SAMPLE, "src/main.blood")).read()
    assert sample.endswith(files["hello_blood/src/main.blood"]), "plugins/samples/hello_blood differs from docs/PLUGINS.md"
    headers = [open(os.path.join(REPO, "plugins/crimson_plugin.h")).read(), open(os.path.join(SAMPLE, "csrc/crimson_plugin.h")).read()]
    assert headers[0] == headers[1], "plugins/samples/hello_blood/csrc/crimson_plugin.h is out of date"
    for name, body in files.items():
        os.makedirs(os.path.dirname(os.path.join(src, name)), exist_ok=True)
        open(os.path.join(src, name), "w").write(body)
    include = "-I" + os.path.join(REPO, "plugins")
    blood = shutil.which("blood") or os.path.expanduser("~/.blood/bin/blood")
    jobs = [
        (["cc", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", include, "-o", f"{out}/hello_c.so", "hello_c.c"], src),
        (["clang", "--target=wasm32", "-O2", "-Wall", "-Wextra", "-Werror", "-nostdlib", include, "-Wl,--no-entry", "-Wl,--export-all",
          "-Wl,--allow-undefined", "-o", f"{out}/hello_wasm.wasm", "hello_wasm.c"], src),
        (["cargo", "build", "--release", "--offline", "-q"], f"{src}/hello_rust"),
        ([blood, "build", ".", "--release", "--emit", "cdylib", "--rt-prefix", "hello_blood", "--emit-header", "hello.h", "-o", f"{out}/hello_blood.so"], f"{src}/hello_blood"),
    ]
    for p in [(subprocess.Popen(cmd, cwd=cwd), cmd) for cmd, cwd in jobs]:
        assert p[0].wait() == 0, f"failed: {' '.join(p[1])}"
    shutil.copy2(f"{src}/hello_rust/target/release/libhello_rust.so", f"{out}/hello_rust.so")


async def run():
    bot = await connect()
    names = await ask(bot, "crimson plugins list", "Plugins (4)")
    assert all(f"hello_{k}@1.0.0" in names for k in ("blood", "c", "rust", "wasm")), names
    await ask(bot, "hello", "Hello from Blood! You broke 0 blocks")
    await ask(bot, "whereami", "Turn on player_read")
    with open(f"{WORK}/plugins/hello_c.permissions.toml", "w") as f:
        f.write("[hello_c]\nplayer_read = true\n")
    await ask(bot, "crimson plugins reload", "Reloaded 4 plugin(s)")
    await ask(bot, "whereami", "You are at")
    await ask(bot, "roll", "Roll 1: 2")
    await ask(bot, "roll", "Roll 2: 3")
    await ask(bot, "sandbox", "Hello from the sandbox!")
    await ask(bot, "hello", "Hello from Blood!")
    names = await ask(bot, "crimson plugins list", "Plugins (4)")
    assert names.count("traps=0") == 4, names
    await bot.close()
    print("[PASS] the Blood, C, Rust and WASM examples in docs/PLUGINS.md build and work")


if __name__ == "__main__":
    live.prepare = build
    live.run = run
    asyncio.run(live.main())
