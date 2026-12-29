// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn
#ifndef CRIMSON_PLUGIN_H
#define CRIMSON_PLUGIN_H

#include <stdint.h>
#include <stddef.h>

/* Crimson Plugin ABI.
 *
 *   v1: events + actions. Works for native (.so) and sandboxed WASM (.wasm) plugins.
 *   v2: v1 plus CrimsonHostApi (world, bulk edits, player state, registries). Native only.
 *
 * v2 is purely additive: a v1 plugin keeps working without a rebuild.
 * Full guide: docs/PLUGINS.md
 */

#define CRIMSON_ABI_VERSION 2

/* Event types */
#define CRIMSON_EVT_SERVER_START 1
#define CRIMSON_EVT_SERVER_STOP  2
#define CRIMSON_EVT_TICK         3
#define CRIMSON_EVT_PLAYER_JOIN  4
#define CRIMSON_EVT_PLAYER_QUIT  5
#define CRIMSON_EVT_PLAYER_CHAT  6  /* cancellable, text-mutable */
#define CRIMSON_EVT_BLOCK_BREAK  7  /* cancellable */
#define CRIMSON_EVT_BLOCK_PLACE  8  /* cancellable */
#define CRIMSON_EVT_COMMAND      9  /* cancellable (return 1 when handled); "//foo" arrives as "/foo" */
#define CRIMSON_EVT_PLAYER_INTERACT 10 /* cancellable; arg = held item id, text = action name */

/* CRIMSON_EVT_PLAYER_INTERACT actions: CrimsonEvent.action (native) and event text (native + WASM) */
#define CRIMSON_INTERACT_LEFT_BLOCK  1 /* "left_block"  */
#define CRIMSON_INTERACT_RIGHT_BLOCK 2 /* "right_block" */
#define CRIMSON_INTERACT_RIGHT_AIR   3 /* "right_air"   */

#ifdef __wasm__

/* Sandboxed WASM host imports ("env" module) */
__attribute__((import_module("env"), import_name("crimson_log")))
extern void crimson_wasm_log(const char* ptr, int32_t len);

__attribute__((import_module("env"), import_name("crimson_broadcast")))
extern void crimson_wasm_broadcast(const char* ptr, int32_t len);

__attribute__((import_module("env"), import_name("crimson_send_message")))
extern void crimson_wasm_send_message(int32_t player_fd, const char* ptr, int32_t len);

__attribute__((import_module("env"), import_name("crimson_set_text")))
extern void crimson_wasm_set_text(const char* ptr, int32_t len);

__attribute__((import_module("env"), import_name("crimson_cancel")))
extern void crimson_wasm_cancel(void);

__attribute__((import_module("env"), import_name("crimson_teleport")))
extern void crimson_wasm_teleport(int32_t player_fd, double x, double y, double z);

__attribute__((import_module("env"), import_name("crimson_give_item")))
extern void crimson_wasm_give_item(int32_t player_fd, int32_t item_id, int32_t count);

__attribute__((import_module("env"), import_name("crimson_set_block")))
extern void crimson_wasm_set_block(int32_t dim, int32_t x, int32_t y, int32_t z, int32_t state);

__attribute__((import_module("env"), import_name("crimson_register_command")))
extern void crimson_wasm_register_command(const char* ptr, int32_t len);

__attribute__((import_module("env"), import_name("crimson_event_player_name")))
extern int32_t crimson_wasm_event_player_name(char* dst, int32_t cap);

__attribute__((import_module("env"), import_name("crimson_event_text")))
extern int32_t crimson_wasm_event_text(char* dst, int32_t cap);

#else /* Native (.so) ABI */

typedef struct CrimsonEvent {
    int32_t type;
    int32_t player_fd;
    int32_t dim;
    int32_t x;
    int32_t y;
    int32_t z;
    int32_t arg; /* block_state for break/place, tick_low for tick */
    const char* player_name;
    size_t player_name_len;
    const char* text;
    size_t text_len;
    /* --- appended in v2 --- */
    int32_t action; /* CRIMSON_INTERACT_* for PLAYER_INTERACT, else 0 */
    int32_t face;   /* clicked face 0..5 (down, up, north, south, west, east), or -1 */
} CrimsonEvent;

/* Dimension ids, as used in events and in every world call */
#define CRIMSON_DIM_OVERWORLD 0
#define CRIMSON_DIM_END       2
#define CRIMSON_DIM_NETHER    3

/* Status codes returned by CrimsonHostApi calls. Anything >= 0 is success. */
#define CRIMSON_ERR_NOT_LOADED -1 /* chunk is not loaded: call request_chunk() and retry on a later tick */
#define CRIMSON_ERR_BUSY       -2 /* chunk is on a worker thread: retry on a later tick */
#define CRIMSON_ERR_ARG        -3 /* bad dimension, coordinate, id, name or buffer */
#define CRIMSON_ERR_DENIED     -4 /* capability is false in plugins/<id>.permissions.toml */
#define CRIMSON_ERR_PROPERTY   -5 /* block exists, but not with that property or value */

#define CRIMSON_CHUNK_READY 1

#define CRIMSON_SECTION_VOLUME 4096   /* index = (y & 15) << 8 | (z & 15) << 4 | (x & 15) */
#define CRIMSON_KEEP           0xFFFF /* leave this block or biome unchanged in a section write */

/* Bits of get_state_flags() */
#define CRIMSON_STATE_AIR   1
#define CRIMSON_STATE_FLUID 2
#define CRIMSON_STATE_SOLID 4
#define CRIMSON_STATE_BLOCK_ENTITY 8 /* chest, sign, ... may hold data: see get_block_entities() */
#define CRIMSON_STATE_DEFAULT 128 /* the block's default state */

typedef struct CrimsonBlockChange {
    int32_t x;
    int32_t y;
    int32_t z;
    int32_t state;
} CrimsonBlockChange;

typedef struct CrimsonPlayerInfo {
    double x;
    double y; /* feet; eyes are at y + 1.62 */
    double z;
    double yaw;
    double pitch;
    int32_t dim; /* CRIMSON_DIM_* */
    int32_t gamemode;
    int32_t held_item; /* item id, 0 when empty */
    int32_t held_slot; /* 0..8 */
    int32_t op_level;  /* 0 or 4 */
    int32_t sneaking;
} CrimsonPlayerInfo;

/* v2 host functions. Call them only from the plugin's own event handler or crimson_plugin_main,
 * never from another thread. Every call completes before it returns.
 * Section y (sy) is block y >> 4: -4..19 in the overworld, 0..15 in the nether and the end. */
typedef struct CrimsonHostApi {
    uint32_t abi_version;
    uint32_t struct_size; /* check before using a field added after v2 */

    /* crimson_plugin_main only: waits for the next event. The pointers in `out` stay valid
     * until the next call. Returns 0, or -1 when the plugin must return. */
    int32_t (*next_event)(CrimsonEvent* out);

    /* The v1 actions, without a ctx. */
    void (*log)(const char* msg, size_t len);
    void (*broadcast)(const char* msg, size_t len);
    void (*send_message)(int32_t player_fd, const char* msg, size_t len);
    void (*set_text)(const char* txt, size_t len);
    void (*cancel)(void);
    void (*teleport)(int32_t player_fd, double x, double y, double z);
    void (*give_item)(int32_t player_fd, int32_t item_id, int32_t count);
    void (*register_command)(const char* name, size_t len);

    /* World. Capabilities: world_read, world_write. */
    int32_t (*chunk_status)(int32_t dim, int32_t cx, int32_t cz);
    int32_t (*request_chunk)(int32_t dim, int32_t cx, int32_t cz);
    int32_t (*get_block)(int32_t dim, int32_t x, int32_t y, int32_t z);
    int32_t (*get_section)(int32_t dim, int32_t cx, int32_t sy, int32_t cz, uint16_t* out, size_t count);
    int32_t (*set_section)(int32_t dim, int32_t cx, int32_t sy, int32_t cz, const uint16_t* states, size_t count);
    /* All or nothing: when any touched chunk is not loaded or busy, nothing is written. */
    int32_t (*set_blocks_batch)(int32_t dim, const CrimsonBlockChange* changes, size_t count);
    int32_t (*get_section_biomes)(int32_t dim, int32_t cx, int32_t sy, int32_t cz, uint16_t* out, size_t count);
    int32_t (*set_section_biomes)(int32_t dim, int32_t cx, int32_t sy, int32_t cz, const uint16_t* biomes, size_t count);

    /* Players. Capability: player_read. */
    int32_t (*get_player)(int32_t player_fd, CrimsonPlayerInfo* out);

    /* Registries. No capability needed. Names may omit "minecraft:". */
    int32_t (*block_state)(const char* name, size_t len); /* "oak_stairs[facing=north,half=top]" */
    int32_t (*state_name)(int32_t state, char* out, size_t cap); /* returns the length */
    int32_t (*get_state_flags)(uint8_t* out, size_t cap); /* one byte per state; returns the state count */
    /* Every name from state `first` on, each ending in '\n', until `out` is full. Returns the bytes
     * written, 0 past the last state. */
    int32_t (*get_state_names)(int32_t first, char* out, size_t cap);
    int32_t (*biome_id)(const char* name, size_t len);
    int32_t (*biome_name)(int32_t id, char* out, size_t cap);
    int32_t (*item_id)(const char* name, size_t len);
    int32_t (*item_name)(int32_t id, char* out, size_t cap);

    /* --- Appended later. Check struct_size before the first use. ---
     *
     * NBT is one uncompressed root compound (0A 00 00 ... 00) with the keys of vanilla world files.
     * What this server does not store is left out when reading and ignored when writing. */

    /* The stored data of every block entity in a section, as records without padding:
     *   uint16 index in the section, uint32 NBT length (both little endian), NBT.
     * Returns the bytes needed. When that is more than `cap`, `out` is incomplete: call again.
     * Blocks without stored data are left out. An unopened generated chest has a LootTable. */
    int32_t (*get_block_entities)(int32_t dim, int32_t cx, int32_t sy, int32_t cz, void* out, size_t cap);
    /* Replaces the data of the block entity at a position. The block must be there already.
     * len 0 empties it. */
    int32_t (*set_block_entity)(int32_t dim, int32_t x, int32_t y, int32_t z, const void* nbt, size_t len);

    /* Mobs, items, vehicles, frames and armor stands in a box of blocks {x0,y0,z0,x1,y1,z1}, both
     * corners included; never players. Records: int32 entity id, uint32 NBT length, NBT.
     * Returns the bytes needed, like get_block_entities(). */
    int32_t (*get_entities)(int32_t dim, const int32_t box[6], void* out, size_t cap);
    /* Creates an entity from its "id" and other tags. x, y, z win over "Pos"; it gets a new UUID.
     * Returns the entity id, or CRIMSON_ERR_BUSY when the server holds too many entities. */
    int32_t (*spawn_entity)(int32_t dim, double x, double y, double z, const void* nbt, size_t len);
    /* Removes an entity without drops. */
    int32_t (*remove_entity)(int32_t id);
} CrimsonHostApi;

typedef struct CrimsonHostCtx {
    void* priv;
    void (*log)(void* priv, const char* msg, size_t len);
    void (*broadcast)(void* priv, const char* msg, size_t len);
    void (*send_message)(void* priv, int32_t player_fd, const char* msg, size_t len);
    void (*set_text)(void* priv, const char* txt, size_t len);
    void (*cancel)(void* priv);
    void (*teleport)(void* priv, int32_t player_fd, double x, double y, double z);
    void (*give_item)(void* priv, int32_t player_fd, int32_t item_id, int32_t count);
    void (*set_block)(void* priv, int32_t dim, int32_t x, int32_t y, int32_t z, int32_t state);
    void (*register_command)(void* priv, const char* name, size_t len);
    /* --- appended in v2 --- */
    const CrimsonHostApi* api; /* NULL unless crimson_plugin_abi() returns 2 or more */
} CrimsonHostCtx;

static inline size_t crimson_strlen(const char* s) {
    size_t n = 0;
    while (s && s[n]) n++;
    return n;
}

static inline void crimson_log(CrimsonHostCtx* ctx, const char* s) {
    ctx->log(ctx->priv, s, crimson_strlen(s));
}
static inline void crimson_broadcast(CrimsonHostCtx* ctx, const char* s) {
    ctx->broadcast(ctx->priv, s, crimson_strlen(s));
}
static inline void crimson_send_message(CrimsonHostCtx* ctx, int32_t fd, const char* s) {
    ctx->send_message(ctx->priv, fd, s, crimson_strlen(s));
}
static inline void crimson_set_text(CrimsonHostCtx* ctx, const char* s) {
    ctx->set_text(ctx->priv, s, crimson_strlen(s));
}
static inline void crimson_cancel(CrimsonHostCtx* ctx) {
    ctx->cancel(ctx->priv);
}
static inline void crimson_teleport(CrimsonHostCtx* ctx, int32_t fd, double x, double y, double z) {
    ctx->teleport(ctx->priv, fd, x, y, z);
}
static inline void crimson_give_item(CrimsonHostCtx* ctx, int32_t fd, int32_t item_id, int32_t count) {
    ctx->give_item(ctx->priv, fd, item_id, count);
}
static inline void crimson_set_block(CrimsonHostCtx* ctx, int32_t dim, int32_t x, int32_t y, int32_t z, int32_t state) {
    ctx->set_block(ctx->priv, dim, x, y, z, state);
}
static inline void crimson_register_command(CrimsonHostCtx* ctx, const char* name) {
    ctx->register_command(ctx->priv, name, crimson_strlen(name));
}

/* Exports of a native (.so) plugin:
 *   const char* crimson_plugin_id(void);
 *   const char* crimson_plugin_version(void);
 *
 * plus ONE of these entry points:
 *
 *   int32_t crimson_on_event(const CrimsonEvent* ev, CrimsonHostCtx* ctx);
 *       Called once per event. Also export `int32_t crimson_plugin_abi(void)` returning
 *       CRIMSON_ABI_VERSION to receive ctx->api.
 *
 *   int32_t crimson_plugin_main(const CrimsonHostApi* api);
 *       Called once. Loops on api->next_event() and keeps its state in local variables.
 *       Always v2. Returning before SERVER_STOP counts as a crash: the host restarts the plugin.
 */

#endif /* __wasm__ */
#endif /* CRIMSON_PLUGIN_H */
