# Writing plugins for Crimson

A plugin adds commands, reacts to events and edits the world without changing the server. There are two kinds:

| | Native (`.so`) | Sandboxed (`.wasm`) |
|---|---|---|
| Runs | In the server process, at full speed | In Crimson's WASM interpreter, without access to files, network or memory |
| Languages | Blood, C, Rust, anything that builds a C shared library | Anything that builds `wasm32` without a runtime |
| Events and basic actions | Yes | Yes |
| World reads, bulk edits, chunk loading, player state, block names | Yes (ABI v2) | No |
| A bug can | Crash the server or read its memory | Only stop the plugin |

**Use Blood** unless you have a reason not to: it is the language Crimson is written in, a trap in your code is contained instead of taking the server down, and it is as fast as C. Use WASM for plugins you do not trust. A native plugin can do anything the server can, so only install ones you trust.

The whole interface is one header: [`plugins/crimson_plugin.h`](../plugins/crimson_plugin.h).

- [Your first plugin in Blood](#your-first-plugin-in-blood)
- [Install, reload and remove](#install-reload-and-remove)
- [Events](#events)
- [Capabilities](#capabilities)
- [Reading and changing the world](#reading-and-changing-the-world)
- [C](#c), [Rust](#rust), [WASM](#wasm)
- [Testing](#testing)
- [Reference](#reference)

## Your first plugin in Blood

Copy [`plugins/samples/hello_blood`](../plugins/samples/hello_blood) and change the names. It has:

| File | |
|---|---|
| `package.blood` | The package. Lists the C shim |
| `src/main.blood` | Your code |
| `src/crimson_plugin.blood` | The host calls and events for Blood. Leave it as it is |
| `csrc/crimson_shim.c`, `csrc/crimson_plugin.h` | Connects those calls to the server. Leave it as it is |

The shim exists because Crimson hands a plugin a table of function pointers, while Blood calls C functions by name.

`src/main.blood`:

<!-- file: hello_blood/src/main.blood -->
```blood
namespace hello

struct State { ticks: u64, broken: Map<str, u64> }

/// Everything the plugin remembers lives in local variables here.
fn serve() needs { crimson_plugin.Host } {
    let st = State { ticks: 0, broken: Map.new() }
    while crimson_plugin.next_event() is .Some(ev) {
        match ev.kind {
            crimson_plugin.EVT_SERVER_START => crimson_plugin.Host.register_command(std.bytes.of_str("hello"))
            crimson_plugin.EVT_TICK => st.ticks += 1
            crimson_plugin.EVT_PLAYER_JOIN => crimson_plugin.send(ev.fd, "Welcome, ${ev.player}! Try /hello.")
            crimson_plugin.EVT_BLOCK_BREAK => {
                let n = st.broken.get_cloned(ev.player) ?? 0
                st.broken.insert(ev.player.clone(), n + 1)
            }
            crimson_plugin.EVT_COMMAND => {
                if ev.text == "hello" {
                    crimson_plugin.Host.cancel()
                    let n = st.broken.get_cloned(ev.player) ?? 0
                    crimson_plugin.send(ev.fd, "Hello from Blood! You broke $n blocks in ${st.ticks / 20} seconds.")
                }
            }
            _ => {}
        }
    }
}

@export("crimson_plugin_id")
pub fn plugin_id() -> std.ffi.CStr { c"hello_blood" }

@export("crimson_plugin_version")
pub fn plugin_version() -> std.ffi.CStr { c"1.0.0" }

@export("crimson_plugin_main")
pub fn plugin_main(table: std.ffi.Ptr<u8>) -> i32 {
    provide { std.sys.Host, crimson_plugin.Host } {
        if crimson_plugin.Host.bind(table) < 0 { return 1 }
        serve()
        0
    }
}
```

Three functions are exported: the plugin's id, its version and `crimson_plugin_main`. The last one runs for as long as the plugin is loaded. It waits in `next_event()`, and everything it remembers sits in ordinary local variables. While it waits, the server runs. While it works, the server waits, so **do long work in small pieces, one per tick**.

Build it with a C compiler and Blood 0.0.20 or newer:

```sh
cd plugins/samples/hello_blood
mkdir -p build
blood build . --release --emit cdylib --rt-prefix hello_blood --emit-header build/hello.h -o build/hello_blood.so
```

Each plugin needs its own `--rt-prefix`. It keeps the plugin's copy of the Blood runtime apart from the server's and from other plugins'.

Things to know about Blood in a plugin:

- An exported function can't declare `needs`. It opens `provide { std.sys.Host, crimson_plugin.Host }` and calls a function that does.
- There are no global variables. Keep a struct in your main loop and pass it as `mut`.
- When the code traps (an index out of range, an overflow), `crimson_plugin_main` ends, and the server starts it again with fresh state. After 20 crashes it stays off until the next reload.
- Unit tests work as usual: put logic in functions that do not call the host, and run `blood test`.

A full-size example is [crimson-worldedit](https://git.kenn.to/kenn/crimson-worldedit).

## Install, reload and remove

Put the `.so` or `.wasm` in the server's `plugins/` folder. It loads on the next start, or right away:

| Command | |
|---|---|
| `/crimson plugins list` | Shows each plugin with its version, kind, event count and crashes |
| `/crimson plugins load plugins/hello_blood.so` | Loads one file |
| `/crimson plugins reload` | Unloads everything and loads the folder again, with new builds |
| `/crimson plugins unload hello_blood` | Unloads by id, not by file name |

Players stay connected. Everyone may run `list`. The others need operator rights.

Crimson loads a copy of a `.so`, so you can overwrite the file while the server runs. Unloading sends `SERVER_STOP` first. State in memory is gone after a reload: write what must survive to a file in `plugins/<id>/`.

## Events

| Event | Cancel | Fields besides player and dimension |
|---|---|---|
| `SERVER_START` | | Sent once after loading. Register commands here |
| `SERVER_STOP` | | Sent before unloading |
| `TICK` | | 20 times per second. `arg`: tick counter, `x`: players online, `y`: most players allowed |
| `PLAYER_JOIN`, `PLAYER_QUIT` | | |
| `PLAYER_CHAT` | Yes | `text`: the message. `set_text` replaces it |
| `BLOCK_BREAK`, `BLOCK_PLACE` | Yes | `x`, `y`, `z`, `arg`: block state |
| `COMMAND` | Yes | `text`: the command without its slash, `x`, `y`, `z`: where the player stands |
| `PLAYER_INTERACT` | Yes | `x`, `y`, `z`, `face`, `arg`: held item id, `action` |

`player_fd` names the player in calls such as `send_message`. It is valid until that player's `PLAYER_QUIT`, and can be reused after that. Store player names, not numbers.

**Cancelling** stops what was about to happen. Call `cancel()`, or return 1 from `crimson_on_event`. A cancelled `COMMAND` means "handled": the server does not look for the command any more. A cancelled click or block change is undone on the player's screen. Every plugin gets every event, even one that another plugin has cancelled.

**Commands** reach every plugin before the server's own, for all players. Check `op_level` from `get_player` yourself where it matters. Registering a command adds no handler, it only tells the server that the command exists. A command typed with two slashes, `//set`, arrives as `/set`.

**`PLAYER_INTERACT`** has three actions, also sent as text: `left_block`, `right_block` and `right_air`. For `right_air` the position is where the player stands and `face` is -1. A right-click on a block can be followed by a `right_air` in the same tick, because that is what the game sends.

## Capabilities

The world and player calls of ABI v2 need permission from the server's owner. The first time a plugin uses one, Crimson denies it and adds it to `plugins/<id>.permissions.toml`:

```toml
[hello_blood]
world_read = false
```

Set it to `true` and run `/crimson plugins reload`.

| Capability | Calls |
|---|---|
| `world_read` | `chunk_status`, `request_chunk`, `get_block`, `get_section`, `get_section_biomes` |
| `world_write` | `set_section`, `set_blocks_batch`, `set_section_biomes` |
| `player_read` | `get_player` |

A denied call returns `CRIMSON_ERR_DENIED`. Tell the user what to turn on. The basic actions (messages, `cancel`, `teleport`, `give_item`, `set_block`) and the registry calls need no capability, in WASM plugins either.

Capabilities keep a well-meant plugin inside its limits and show the owner what it uses. They are no protection against a hostile native plugin, which can bypass them.

## Reading and changing the world

These calls are in the `CrimsonHostApi` table, or `crimson_plugin.Host` in Blood. Each one is finished when it returns. Call them only while handling an event, never from another thread.

**Chunks come and go.** Every call can answer:

| Result | Meaning | Do this |
|---|---|---|
| `>= 0` | Done | |
| `CRIMSON_ERR_NOT_LOADED` (-1) | The chunk is not in memory | `request_chunk`, then try again on a later tick |
| `CRIMSON_ERR_BUSY` (-2) | A worker is lighting or saving it, usually for a few ticks after an edit | Try again on a later tick |
| `CRIMSON_ERR_ARG` (-3) | Wrong dimension, height, id or buffer size | Fix the call |
| `CRIMSON_ERR_DENIED` (-4) | Capability is off | See [Capabilities](#capabilities) |

`request_chunk` returns `CRIMSON_CHUNK_READY` (1) when the chunk can be used now, and 0 while it loads or generates in the background. Ask again each tick. Up to 256 chunks can be waiting. In the Nether and the End it loads the chunk before it returns, up to 4 per tick for all plugins together, and returns 0 after that.

**Whole sections are the fast way.** `get_section` and `set_section` move a 16x16x16 box in one call. The index is `(y & 15) << 8 | (z & 15) << 4 | (x & 15)`. Cells set to `CRIMSON_KEEP` are left alone. `set_section` returns how many blocks changed.

```blood
/// Turns the stone in one section into glass. False when the chunk isn't ready yet.
fn glaze(dim: i32, cx: i32, sy: i32, cz: i32, stone: u16, glass: u16) -> bool needs { crimson_plugin.Host } {
    if crimson_plugin.Host.request_chunk(dim, cx, cz) != crimson_plugin.CHUNK_READY { return false }
    let cells: Vec<u16> = Vec.filled(crimson_plugin.SECTION, 0u16)
    if crimson_plugin.Host.get_section(dim, cx, sy, cz, mut cells) < 0 { return false }
    for i in 0u64..cells.len() {
        cells[i] = if cells[i] == stone { glass } else { crimson_plugin.KEEP }
    }
    crimson_plugin.Host.set_section(dim, cx, sy, cz, cells) >= 0
}
```

`set_blocks_batch` (`set_blocks` in Blood) takes a list of single blocks anywhere in one dimension. It is all or nothing: if one chunk is not ready, nothing is written.

At the end of the tick Crimson updates the light, the height maps and the players' view once per changed chunk, however many calls changed it. Bulk edits place blocks without side effects: they drop no items and trigger no neighbour updates. The contents of a container that is overwritten are lost, so read them first with `get_block_entities` if you need them back.

### Chest contents, signs and entities

These calls came after the first v2 release. Check `api->struct_size` before you use them if your plugin has to run on older servers.

- `get_block_entities(dim, cx, sy, cz, out, cap)`: the data of every chest, sign, furnace and so on in one section. Only states with `CRIMSON_STATE_BLOCK_ENTITY` can have any, so test the section's blocks first.
- `set_block_entity(dim, x, y, z, nbt, len)`: replaces the data of a block that is already there. A length of 0 empties it.
- `get_entities(dim, box, out, cap)`: mobs, dropped items, boats, minecarts, item frames and armor stands in a box of blocks. Never players.
- `spawn_entity(dim, x, y, z, nbt, len)` returns the new entity's id, and `remove_entity(id)` takes one away without drops.

Both `get_` calls return the number of bytes they need. When that is more than `cap`, call again with a larger buffer. The output is a run of records without padding, numbers little endian:

| Call | Record |
|---|---|
| `get_block_entities` | `uint16` index in the section, `uint32` length, NBT |
| `get_entities` | `int32` entity id, `uint32` length, NBT |

The NBT is one uncompressed, nameless root compound with the keys of vanilla world files, such as `Items`, `front_text` or `CustomName`. Crimson leaves out what it does not store and ignores what it does not know. To copy a chest, pass what you read to `set_block_entity` unchanged.

A generated chest that nobody has opened yet has a `LootTable` and no `Items`. A chest that a plugin places is empty.

A tamed pet has an `Owner`. It is all zeros while the owner is offline, and `spawn_entity` can only set an owner who is online.

**Names and numbers.** Block states, biomes and items are numbers that can change with the game version. Look them up at start:

- `block_state("oak_stairs[facing=north,half=top]")`: `minecraft:` can be left out, and so can properties that keep their default. An unknown block gives `CRIMSON_ERR_ARG`, a wrong property `CRIMSON_ERR_PROPERTY`.
- `state_name(id)`: the full name with all properties.
- `get_state_flags`: one byte for each state, to tell air, fluids, solid blocks and default states apart without looking at names.
- `get_state_names`: all names at once. Faster than 37,000 calls.
- `biome_id`, `biome_name`, `item_id`, `item_name`.

**Players.** `get_player` gives position, view, dimension, game mode, held item and slot, sneaking, and `op_level` (0 or 4).

## C

A plugin that reacts to events exports `crimson_on_event`. To use the v2 calls as well, export `crimson_plugin_abi`, and `ctx->api` is set.

<!-- file: hello_c.c -->
```c
#include "crimson_plugin.h"
#include <stdio.h>
#include <string.h>

const char* crimson_plugin_id(void) { return "hello_c"; }
const char* crimson_plugin_version(void) { return "1.0.0"; }
int32_t crimson_plugin_abi(void) { return CRIMSON_ABI_VERSION; }

int32_t crimson_on_event(const CrimsonEvent* ev, CrimsonHostCtx* ctx) {
    if (ev->type == CRIMSON_EVT_SERVER_START) crimson_register_command(ctx, "whereami");
    if (ev->type != CRIMSON_EVT_COMMAND || strcmp(ev->text, "whereami") != 0) return 0;

    CrimsonPlayerInfo me;
    char msg[128];
    int32_t rc = ctx->api->get_player(ev->player_fd, &me);
    if (rc == CRIMSON_ERR_DENIED) snprintf(msg, sizeof msg, "Turn on player_read in plugins/hello_c.permissions.toml.");
    else snprintf(msg, sizeof msg, "You are at %.1f, %.1f, %.1f.", me.x, me.y, me.z);
    crimson_send_message(ctx, ev->player_fd, msg);
    return 1; /* handled */
}
```

```sh
cc -O2 -shared -fPIC -Iplugins -o plugins/hello_c.so hello_c.c
```

`crimson_plugin_main` works in C too. [`builder_native.c`](../plugins/samples/builder_native.c) uses it to load chunks and build over many ticks. [`greeter_native.c`](../plugins/samples/greeter_native.c) uses only v1.

## Rust

Declare the structs you need with `#[repr(C)]`, in the order of the header. You can stop after the last field you use.

<!-- file: hello_rust/src/lib.rs -->
```rust
use std::ffi::{c_char, CStr};

#[repr(C)]
struct Event {
    kind: i32, fd: i32, dim: i32, x: i32, y: i32, z: i32, arg: i32,
    player: *const c_char, player_len: usize,
    text: *const c_char, text_len: usize,
    action: i32, face: i32,
}

/// The start of CrimsonHostApi, up to register_command.
#[repr(C)]
pub struct HostApi {
    abi_version: u32, struct_size: u32,
    next_event: extern "C" fn(*mut Event) -> i32,
    log: extern "C" fn(*const u8, usize),
    broadcast: extern "C" fn(*const u8, usize),
    send_message: extern "C" fn(i32, *const u8, usize),
    set_text: extern "C" fn(*const u8, usize),
    cancel: extern "C" fn(),
    teleport: extern "C" fn(i32, f64, f64, f64),
    give_item: extern "C" fn(i32, i32, i32),
    register_command: extern "C" fn(*const u8, usize),
}

const ID: &CStr = c"hello_rust";
const VERSION: &CStr = c"1.0.0";

#[no_mangle]
pub extern "C" fn crimson_plugin_id() -> *const c_char { ID.as_ptr() }
#[no_mangle]
pub extern "C" fn crimson_plugin_version() -> *const c_char { VERSION.as_ptr() }

/// # Safety
/// Crimson passes a table that outlives the plugin.
#[no_mangle]
pub unsafe extern "C" fn crimson_plugin_main(api: *const HostApi) -> i32 {
    let api = &*api;
    let mut rolls = 0u32;
    let mut ev = std::mem::zeroed::<Event>();
    while (api.next_event)(&mut ev) == 0 {
        match ev.kind {
            1 => (api.register_command)(b"roll".as_ptr(), 4),
            9 => {
                let text = std::slice::from_raw_parts(ev.text.cast::<u8>(), ev.text_len);
                if text == b"roll" {
                    (api.cancel)();
                    rolls += 1;
                    let msg = format!("Roll {rolls}: {}", rolls * 7 % 6 + 1);
                    (api.send_message)(ev.fd, msg.as_ptr(), msg.len());
                }
            }
            _ => {}
        }
    }
    0
}
```

<!-- file: hello_rust/Cargo.toml -->
```toml
[package]
name = "hello_rust"
version = "1.0.0"
edition = "2021"

[lib]
crate-type = ["cdylib"]

[profile.release]
panic = "abort"
```

`cargo build --release` writes `target/release/libhello_rust.so`. A panic aborts the server, because it must not unwind into it. Wrap risky code in `std::panic::catch_unwind` and leave out `panic = "abort"` if you want to survive one.

## WASM

A WASM plugin exports the same three functions, but gets the event's fields as numbers and asks for text separately. The host functions are imported from the module `env`; the header declares them when you compile for `wasm32`.

<!-- file: hello_wasm.c -->
```c
#include "crimson_plugin.h"

static int32_t copy(char* dst, int32_t cap, const char* src) {
    int32_t n = 0;
    for (; src[n] && n < cap; n++) dst[n] = src[n];
    return n;
}
int32_t crimson_plugin_id(char* dst, int32_t cap) { return copy(dst, cap, "hello_wasm"); }
int32_t crimson_plugin_version(char* dst, int32_t cap) { return copy(dst, cap, "1.0.0"); }

int32_t crimson_on_event(int32_t type, int32_t player_fd, int32_t dim, int32_t x, int32_t y, int32_t z, int32_t arg) {
    (void)dim; (void)x; (void)y; (void)z; (void)arg;
    char text[64];
    if (type == CRIMSON_EVT_SERVER_START) crimson_wasm_register_command("sandbox", 7);
    if (type != CRIMSON_EVT_COMMAND) return 0;
    int32_t n = crimson_wasm_event_text(text, sizeof text);
    if (n != 7 || text[0] != 's' || text[1] != 'a' || text[2] != 'n' || text[3] != 'd') return 0;
    crimson_wasm_send_message(player_fd, "Hello from the sandbox!", 23);
    return 1; /* handled */
}
```

```sh
clang --target=wasm32 -O2 -nostdlib -Iplugins -Wl,--no-entry -Wl,--export-all -Wl,--allow-undefined \
    -o plugins/hello_wasm.wasm hello_wasm.c
```

There is no C library in the sandbox. Global variables keep their values between events. [`guard_wasm.c`](../plugins/samples/guard_wasm.c) protects an area this way.

## Testing

Test logic without the server first: `blood test`, `cargo test`, or a small C program.

Then test against a real one. [`tests/e2e/test_plugins.py`](../tests/e2e/test_plugins.py) has a small client that logs in, sends commands and clicks, and reads the replies. [`tests/e2e/test_plugin_abi_v2.py`](../tests/e2e/test_plugin_abi_v2.py) shows how to boot a server in its own folder with your plugin, set its capabilities, and wait for chunks. The examples on this page are built and run by [`tests/e2e/test_plugin_docs.py`](../tests/e2e/test_plugin_docs.py).

Worth checking in every plugin: the command from a player who is not an operator, missing capabilities, a player who leaves halfway, a chunk that is not loaded, and `/crimson plugins reload`.

## Reference

### Exports

| Function | |
|---|---|
| `const char* crimson_plugin_id(void)` | Required. Letters, digits, `-` and `_` |
| `const char* crimson_plugin_version(void)` | Required |
| `int32_t crimson_plugin_main(const CrimsonHostApi*)` | One of these two is required. This one always gets v2 |
| `int32_t crimson_on_event(const CrimsonEvent*, CrimsonHostCtx*)` | Called once for each event |
| `int32_t crimson_plugin_abi(void)` | Return `CRIMSON_ABI_VERSION` to get `ctx->api` in `crimson_on_event` |

### Host calls

| Call | Native v1 (`ctx->`) | Native v2 (`api->`) | WASM (`crimson_wasm_*`) |
|---|---|---|---|
| `log`, `broadcast`, `send_message`, `set_text`, `cancel`, `teleport`, `give_item`, `register_command` | Yes | Yes | Yes |
| `set_block` | Yes | `set_blocks_batch` | Yes |
| `next_event` | | In `crimson_plugin_main` | |
| `chunk_status`, `request_chunk`, `get_block`, `get_section`, `set_section`, `set_blocks_batch`, `get_section_biomes`, `set_section_biomes` | | Yes | |
| `get_player` | | Yes | |
| `get_block_entities`, `set_block_entity`, `get_entities`, `spawn_entity`, `remove_entity` | | Yes | |
| `block_state`, `state_name`, `get_state_flags`, `get_state_names`, `biome_id`, `biome_name`, `item_id`, `item_name` | | Yes | |

Dimensions are 0 for the Overworld, 2 for the End and 3 for the Nether. Section height `sy` is block height divided by 16, rounded down: -4 to 19 in the Overworld, 0 to 15 elsewhere.

### Compatibility

The ABI only grows. A plugin built for v1 keeps working without a rebuild. New fields are added at the end of a struct: compare `api->struct_size` before you use one that came after v2.
