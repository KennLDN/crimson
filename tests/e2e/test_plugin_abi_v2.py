#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Kenn
"""Live test of plugin ABI v2, driven through plugins/samples/builder_native.c."""
import asyncio, os, shutil, signal, struct, subprocess, sys, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_plugins import Bot, mc_str, pack_pkt, pack_pos, varint

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.path.join(REPO, "plugin_abi_v2_e2e_world")
PORT = int(os.environ.get("CRIMSON_TEST_PORT", "25622"))
NAME = "AbiTester"
PERMS = os.path.join(WORK, "plugins/builder_native.permissions.toml")


async def ask(bot, cmd, want, timeout=20.0):
    """Sends a command and reads until a chat line contains `want`."""
    bot.chats.clear()
    bot.w.write(pack_pkt(7, mc_str(cmd), bot.comp_thr))
    return await until(bot, lambda: next((m for m in bot.chats if want in m), None), f"{want!r} after /{cmd}", timeout)


async def until(bot, cond, what, timeout=20.0):
    end = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < end:
        got = cond()
        if got:
            return got
        await bot.pump(0.1)
    raise AssertionError(f"timed out waiting for {what}; chat: {bot.chats[-8:]}")


async def click(bot, pid, payload, want, block):
    """Repeats a click until the plugin can name the block: a chunk is unreadable while it is relit."""
    for _ in range(40):
        bot.chats.clear()
        bot.w.write(pack_pkt(pid, payload, bot.comp_thr))
        await until(bot, lambda: any(want in m for m in bot.chats), want)
        if any(block in m for m in bot.chats):
            return
    raise AssertionError(f"{want}: the chunk never became readable")


async def connect(name=NAME):
    for _ in range(150):
        try:
            bot = Bot(name)
            await bot.connect(PORT)
            return bot
        except (ConnectionError, asyncio.IncompleteReadError):
            await asyncio.sleep(0.1)
    raise RuntimeError("server never accepted a login")


async def run():
    bot = await connect()
    await ask(bot, "gamemode creative", "creative")

    await ask(bot, "selftest", "get_player denied")
    text = open(PERMS).read()
    assert "[builder_native]" in text and "player_read = false" in text, text
    print("[PASS] 1. v2 calls are denied by default and recorded in the permissions file")

    with open(PERMS, "w") as f:
        f.write("[builder_native]\nplayer_read = true\nworld_read = true\nworld_write = true\n")
    await ask(bot, "crimson plugins reload", "Reloaded 1 plugin(s)")
    await ask(bot, "tp @s 200 150 200", "Teleported")
    await ask(bot, "setblock 200 140 200 stone", "to stone")
    reply = await ask(bot, "selftest", "selftest", 30)
    assert "all checks passed" in reply, [m for m in bot.chats if "selftest" in m]
    print("[PASS] 2. selftest: registries, sections, batches, biomes and error codes")

    await ask(bot, "/ping", "double-slash works")
    print("[PASS] 3. //command reaches plugins")

    await ask(bot, "platform gold_block 3", "Platform finished", 40)
    print("[PASS] 4. 49-chunk platform built through asynchronous chunk loading")

    # Clicks with a stick are claimed by the plugin: the block must survive
    await ask(bot, "clear @s", "")
    await ask(bot, "give @s stick 1", "")
    bot.block_updates.clear(); bot.chats.clear()
    dig = varint(0) + struct.pack(">Q", pack_pos(200, 149, 200)) + bytes([1]) + varint(7)
    use = varint(0) + struct.pack(">Q", pack_pos(200, 149, 200)) + varint(1) + struct.pack(">fff", .5, 1, .5) + b"\0\0" + varint(8)
    await click(bot, 41, dig, "left_block face=1", "minecraft:gold_block")
    await until(bot, lambda: bot.block_updates.get((200, 149, 200), 0) != 0, "the block to be restored")
    await click(bot, 66, use, "right_block face=1", "minecraft:gold_block")
    bot.w.write(pack_pkt(67, varint(0) + varint(9) + struct.pack(">ff", 0, 0), bot.comp_thr))
    await until(bot, lambda: any("right_air face=-1" in m for m in bot.chats), "right_air")
    print("[PASS] 5. left_block, right_block and right_air fire and cancel")

    bot.w.write(pack_pkt(7, mc_str("crashtest"), bot.comp_thr))
    await ask(bot, "crimson plugins list", "traps=1")
    await ask(bot, "/ping", "double-slash works")
    print("[PASS] 6. a plugin that stops early is restarted, and the server stays up")

    for _ in range(3):
        await ask(bot, "crimson plugins reload", "Reloaded 1 plugin(s)")
    guest = await connect("Guest")
    for sub in ["unload builder_native", "reload", "load plugins/builder_native.so"]:
        await ask(guest, f"crimson plugins {sub}", "You do not have permission")
    await ask(guest, "crimson plugins list", "Plugins (1)")
    await guest.close()
    print("[PASS] 7. only operators can load, reload and unload plugins")

    await ask(bot, "crimson plugins unload builder_native", "Unloaded plugin")
    await bot.close()
    print("[PASS] 8. reload and unload")
    print("\nALL 8/8 PLUGIN ABI V2 CHECKS PASSED")


def prepare():
    subprocess.run(["cc", "-O2", "-Wall", "-shared", "-fPIC", "-o", os.path.join(WORK, "plugins/builder_native.so"),
                    os.path.join(REPO, "plugins/samples/builder_native.c")], check=True)


async def main():
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(os.path.join(WORK, "plugins"))
    os.symlink(os.path.join(REPO, "data"), os.path.join(WORK, "data"))
    prepare()
    props = os.path.join(WORK, "server.properties")
    with open(props, "w") as f:
        f.write(f"server-port={PORT}\nview-distance=4\nonline-mode=false\nlevel-name={WORK}/world\nlevel-seed=12345\n")
    with open(os.path.join(WORK, "ops.json"), "w") as f:
        f.write(f'[{{"uuid":"{uuid.uuid5(uuid.NAMESPACE_DNS, "OfflinePlayer:" + NAME)}","name":"{NAME}","level":4}}]\n')
    log = open(os.path.join(WORK, "server.log"), "w")
    proc = subprocess.Popen([os.path.join(REPO, "crimson")], cwd=WORK, stdout=log, stderr=subprocess.STDOUT,
                            env={**os.environ, "CRIMSON_PROPS": props, "CRIMSON_WORLD_DIR": f"{WORK}/world", "CRIMSON_PORT": str(PORT)})
    try:
        await run()
    except BaseException:
        print(f"server exit code: {proc.poll()}\n" + "".join(open(log.name).readlines()[-25:]))
        raise
    finally:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(WORK, ignore_errors=True)  # its data symlink would block `blood build`


if __name__ == "__main__":
    asyncio.run(main())
