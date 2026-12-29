// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/random.h>
#include <ucontext.h>

#include "../plugins/crimson_plugin.h"

/* Binary action opcodes written into actions_out buffer (byte 0 = flags: bit0=cancelled) */
#define ACT_LOG              1
#define ACT_BROADCAST        2
#define ACT_SEND_MESSAGE     3
#define ACT_SET_TEXT         4
#define ACT_TELEPORT         5
#define ACT_GIVE_ITEM        6
#define ACT_SET_BLOCK        7
#define ACT_REGISTER_COMMAND 8

typedef const char* (*fn_str_t)(void);
typedef int32_t (*fn_on_event_t)(const CrimsonEvent*, CrimsonHostCtx*);
typedef int32_t (*fn_abi_t)(void);
typedef int32_t (*fn_main_t)(const CrimsonHostApi*);

typedef struct {
    uint8_t* buf;
    size_t len;
    size_t cap;
} ActionBuf;

/* A v2 plugin runs on its own stack. A host call parks the plugin here, the server thread answers
 * it with full access to the world, and the plugin continues where it stopped. */
typedef struct {
    int32_t op;
    int32_t a[4];
    const void* in;
    size_t in_len; /* bytes or u16 units, depending on op */
    void* out;
    size_t out_cap; /* bytes or u16 units, depending on op */
    int32_t rc;
} HostRequest;

#define CO_STACK_BYTES (8u << 20)
#define CO_GUARD_BYTES 65536u
#define CO_ACTION_CAP  16384u
#define CO_MAX_CRASHES 20

enum { CO_IDLE = 0, CO_WAIT_EVENT, CO_REQUEST, CO_RUNNING, CO_DEAD };

typedef struct {
    ucontext_t plugin;
    ucontext_t host;
    uint8_t* stack;
    int state;
    int stopping;
    int deliver; /* `ev` has not reached the plugin yet */
    int crashes;
    HostRequest req;
    CrimsonEvent ev;
    char name[256];
    char text[4096];
    uint8_t actions[CO_ACTION_CAP];
    ActionBuf ab;
} PluginCoroutine;

typedef struct {
    int in_use;
    void* dl_handle;
    fn_str_t fn_id;
    fn_str_t fn_ver;
    fn_on_event_t fn_event;
    fn_main_t fn_main;
    PluginCoroutine* co; /* NULL for v1 plugins */
} NativePluginSlot;

#define MAX_NATIVE_PLUGINS 128
static NativePluginSlot g_slots[MAX_NATIVE_PLUGINS];

/* The slot whose code is running on this thread. NULL everywhere else, so a host call from a
 * plugin's own thread fails instead of corrupting the server. */
static __thread NativePluginSlot* g_current;

static void ab_u8(ActionBuf* a, uint8_t v) {
    if (a->len + 1 <= a->cap) a->buf[a->len++] = v;
}
static void ab_u16(ActionBuf* a, uint16_t v) {
    if (a->len + 2 <= a->cap) {
        a->buf[a->len++] = (uint8_t)(v & 0xFF);
        a->buf[a->len++] = (uint8_t)((v >> 8) & 0xFF);
    }
}
static void ab_i32(ActionBuf* a, int32_t v) {
    uint32_t u = (uint32_t)v;
    if (a->len + 4 <= a->cap) {
        a->buf[a->len++] = (uint8_t)(u & 0xFF);
        a->buf[a->len++] = (uint8_t)((u >> 8) & 0xFF);
        a->buf[a->len++] = (uint8_t)((u >> 16) & 0xFF);
        a->buf[a->len++] = (uint8_t)((u >> 24) & 0xFF);
    }
}
static void ab_f64(ActionBuf* a, double v) {
    uint64_t u = 0;
    memcpy(&u, &v, 8);
    if (a->len + 8 <= a->cap) {
        for (int i = 0; i < 8; i++) a->buf[a->len++] = (uint8_t)((u >> (i * 8)) & 0xFF);
    }
}
static void ab_str(ActionBuf* a, const char* s, size_t n) {
    if (!s) n = 0;
    if (n > 4096) n = 4096;
    if (a->len + 2 + n <= a->cap) {
        ab_u16(a, (uint16_t)n);
        if (n > 0) memcpy(a->buf + a->len, s, n);
        a->len += n;
    }
}

static void host_log(void* priv, const char* msg, size_t len) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->len + 3 + len > a->cap) return;
    ab_u8(a, ACT_LOG); ab_str(a, msg, len);
}
static void host_broadcast(void* priv, const char* msg, size_t len) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->len + 3 + len > a->cap) return;
    ab_u8(a, ACT_BROADCAST); ab_str(a, msg, len);
}
static void host_send_message(void* priv, int32_t fd, const char* msg, size_t len) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->len + 7 + len > a->cap) return;
    ab_u8(a, ACT_SEND_MESSAGE); ab_i32(a, fd); ab_str(a, msg, len);
}
static void host_set_text(void* priv, const char* txt, size_t len) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->len + 3 + len > a->cap) return;
    ab_u8(a, ACT_SET_TEXT); ab_str(a, txt, len);
}
static void host_cancel(void* priv) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->cap >= 1) a->buf[0] |= 1u;
}
static void host_teleport(void* priv, int32_t fd, double x, double y, double z) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->len + 29 > a->cap) return;
    ab_u8(a, ACT_TELEPORT); ab_i32(a, fd); ab_f64(a, x); ab_f64(a, y); ab_f64(a, z);
}
static void host_give_item(void* priv, int32_t fd, int32_t item_id, int32_t count) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->len + 13 > a->cap) return;
    ab_u8(a, ACT_GIVE_ITEM); ab_i32(a, fd); ab_i32(a, item_id); ab_i32(a, count);
}
static void host_set_block(void* priv, int32_t dim, int32_t x, int32_t y, int32_t z, int32_t st) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->len + 21 > a->cap) return;
    ab_u8(a, ACT_SET_BLOCK); ab_i32(a, dim); ab_i32(a, x); ab_i32(a, y); ab_i32(a, z); ab_i32(a, st);
}
static void host_register_command(void* priv, const char* name, size_t len) {
    ActionBuf* a = (ActionBuf*)priv;
    if (a->len + 3 + len > a->cap) return;
    ab_u8(a, ACT_REGISTER_COMMAND); ab_str(a, name, len);
}

/* ---- ABI v2: plugin coroutine and CrimsonHostApi ---- */

/* Must match PL_OP_* in src/server/plugin_host.blood */
enum {
    OP_CHUNK_STATUS = 1, OP_REQUEST_CHUNK, OP_GET_BLOCK, OP_GET_SECTION, OP_SET_SECTION,
    OP_GET_BIOMES, OP_SET_BIOMES, OP_GET_PLAYER, OP_BLOCK_STATE, OP_STATE_NAME, OP_STATE_FLAGS,
    OP_BIOME_ID, OP_BIOME_NAME, OP_ITEM_ID, OP_ITEM_NAME, OP_STATE_NAMES,
    OP_GET_BLOCK_ENTITIES, OP_SET_BLOCK_ENTITY, OP_GET_ENTITIES, OP_SPAWN_ENTITY, OP_REMOVE_ENTITY
};

static PluginCoroutine* current_co(void) {
    return g_current ? g_current->co : NULL;
}

static void co_leave(PluginCoroutine* co, int state) {
    co->state = state;
    swapcontext(&co->plugin, &co->host);
}

static int32_t host_request(int32_t op, int32_t a0, int32_t a1, int32_t a2, int32_t a3,
                            const void* in, size_t in_len, void* out, size_t out_cap) {
    PluginCoroutine* co = current_co();
    if (!co || co->stopping) return CRIMSON_ERR_ARG;
    co->req = (HostRequest){ op, { a0, a1, a2, a3 }, in, in_len, out, out_cap, CRIMSON_ERR_ARG };
    co_leave(co, CO_REQUEST);
    return co->req.rc;
}

static int32_t api_next_event(CrimsonEvent* out) {
    PluginCoroutine* co = current_co();
    if (!co) return -1;
    co_leave(co, CO_WAIT_EVENT);
    if (co->stopping) return -1;
    if (out) *out = co->ev;
    return 0;
}

#define WITH_ACTIONS(call) do { PluginCoroutine* co = current_co(); if (co) { ActionBuf* ab = &co->ab; call; } } while (0)
static void api_log(const char* m, size_t n) { WITH_ACTIONS(host_log(ab, m, n)); }
static void api_broadcast(const char* m, size_t n) { WITH_ACTIONS(host_broadcast(ab, m, n)); }
static void api_send_message(int32_t fd, const char* m, size_t n) { WITH_ACTIONS(host_send_message(ab, fd, m, n)); }
static void api_set_text(const char* m, size_t n) { WITH_ACTIONS(host_set_text(ab, m, n)); }
static void api_cancel(void) { WITH_ACTIONS(host_cancel(ab)); }
static void api_teleport(int32_t fd, double x, double y, double z) { WITH_ACTIONS(host_teleport(ab, fd, x, y, z)); }
static void api_give_item(int32_t fd, int32_t id, int32_t n) { WITH_ACTIONS(host_give_item(ab, fd, id, n)); }
static void api_register_command(const char* m, size_t n) { WITH_ACTIONS(host_register_command(ab, m, n)); }

static int32_t api_chunk_status(int32_t dim, int32_t cx, int32_t cz) {
    return host_request(OP_CHUNK_STATUS, dim, cx, 0, cz, NULL, 0, NULL, 0);
}
static int32_t api_request_chunk(int32_t dim, int32_t cx, int32_t cz) {
    return host_request(OP_REQUEST_CHUNK, dim, cx, 0, cz, NULL, 0, NULL, 0);
}
static int32_t api_get_block(int32_t dim, int32_t x, int32_t y, int32_t z) {
    return host_request(OP_GET_BLOCK, dim, x, y, z, NULL, 0, NULL, 0);
}
static int32_t api_get_section(int32_t dim, int32_t cx, int32_t sy, int32_t cz, uint16_t* out, size_t n) {
    if (!out || n < CRIMSON_SECTION_VOLUME) return CRIMSON_ERR_ARG;
    return host_request(OP_GET_SECTION, dim, cx, sy, cz, NULL, 0, out, CRIMSON_SECTION_VOLUME);
}
static int32_t api_set_section(int32_t dim, int32_t cx, int32_t sy, int32_t cz, const uint16_t* in, size_t n) {
    if (!in || n < CRIMSON_SECTION_VOLUME) return CRIMSON_ERR_ARG;
    return host_request(OP_SET_SECTION, dim, cx, sy, cz, in, CRIMSON_SECTION_VOLUME, NULL, 0);
}
static int32_t api_get_section_biomes(int32_t dim, int32_t cx, int32_t sy, int32_t cz, uint16_t* out, size_t n) {
    if (!out || n < CRIMSON_SECTION_VOLUME) return CRIMSON_ERR_ARG;
    return host_request(OP_GET_BIOMES, dim, cx, sy, cz, NULL, 0, out, CRIMSON_SECTION_VOLUME);
}
static int32_t api_set_section_biomes(int32_t dim, int32_t cx, int32_t sy, int32_t cz, const uint16_t* in, size_t n) {
    if (!in || n < CRIMSON_SECTION_VOLUME) return CRIMSON_ERR_ARG;
    return host_request(OP_SET_BIOMES, dim, cx, sy, cz, in, CRIMSON_SECTION_VOLUME, NULL, 0);
}
static int32_t api_get_player(int32_t fd, CrimsonPlayerInfo* out) {
    if (!out) return CRIMSON_ERR_ARG;
    return host_request(OP_GET_PLAYER, fd, 0, 0, 0, NULL, 0, out, sizeof(*out));
}
static int32_t by_name(int32_t op, const char* s, size_t n) {
    if (!s || n == 0 || n > 1024) return CRIMSON_ERR_ARG;
    return host_request(op, 0, 0, 0, 0, s, n, NULL, 0);
}
static int32_t api_block_state(const char* s, size_t n) { return by_name(OP_BLOCK_STATE, s, n); }
static int32_t api_biome_id(const char* s, size_t n) { return by_name(OP_BIOME_ID, s, n); }
static int32_t api_item_id(const char* s, size_t n) { return by_name(OP_ITEM_ID, s, n); }
static int32_t by_id(int32_t op, int32_t id, void* out, size_t cap) {
    if (!out || cap == 0) return CRIMSON_ERR_ARG;
    return host_request(op, id, 0, 0, 0, NULL, 0, out, cap);
}
static int32_t api_state_name(int32_t id, char* out, size_t cap) { return by_id(OP_STATE_NAME, id, out, cap); }
static int32_t api_biome_name(int32_t id, char* out, size_t cap) { return by_id(OP_BIOME_NAME, id, out, cap); }
static int32_t api_item_name(int32_t id, char* out, size_t cap) { return by_id(OP_ITEM_NAME, id, out, cap); }
static int32_t api_get_state_flags(uint8_t* out, size_t cap) { return by_id(OP_STATE_FLAGS, 0, out, cap); }

static int32_t api_get_state_names(int32_t first, char* out, size_t cap) {
    if (!out || cap < 1024 || cap > 0x7FFFFFFFu) return CRIMSON_ERR_ARG;
    return host_request(OP_STATE_NAMES, first, (int32_t)cap, 0, 0, NULL, 0, out, cap);
}

typedef struct { int32_t cx, sy, cz, used; uint16_t* states; } BatchSection;

static uint32_t batch_hash(int32_t cx, int32_t sy, int32_t cz) {
    uint32_t h = (uint32_t)cx * 73856093u ^ (uint32_t)cz * 19349663u ^ (uint32_t)sy * 83492791u;
    return h ^ (h >> 15);
}

/* Groups loose block changes by section, so each section costs one write. */
static int32_t api_set_blocks_batch(int32_t dim, const CrimsonBlockChange* ch, size_t count) {
    PluginCoroutine* co = current_co();
    if (!co || co->stopping || (!ch && count > 0) || count > 0x7FFFFFFFu) return CRIMSON_ERR_ARG;
    if (count == 0) return 0;
    int32_t lo = dim == CRIMSON_DIM_OVERWORLD ? -64 : 0, hi = dim == CRIMSON_DIM_OVERWORLD ? 319 : 255;
    for (size_t i = 0; i < count; i++) {
        if (ch[i].y < lo || ch[i].y > hi || ch[i].state < 0 || ch[i].state >= CRIMSON_KEEP) return CRIMSON_ERR_ARG;
    }
    size_t cap = 64, used = 0;
    BatchSection* tab = calloc(cap, sizeof(*tab));
    int32_t rc = tab ? 0 : CRIMSON_ERR_ARG;
    BatchSection* last = NULL;
    for (size_t i = 0; i < count && rc == 0; i++) {
        int32_t cx = ch[i].x >> 4, sy = ch[i].y >> 4, cz = ch[i].z >> 4;
        if (!last || last->cx != cx || last->sy != sy || last->cz != cz) {
            if ((used + 1) * 2 > cap) {
                size_t ncap = cap * 2;
                BatchSection* nt = calloc(ncap, sizeof(*nt));
                if (!nt) { rc = CRIMSON_ERR_ARG; break; }
                for (size_t k = 0; k < cap; k++) {
                    if (!tab[k].used) continue;
                    size_t h = batch_hash(tab[k].cx, tab[k].sy, tab[k].cz) & (ncap - 1);
                    while (nt[h].used) h = (h + 1) & (ncap - 1);
                    nt[h] = tab[k];
                }
                free(tab);
                tab = nt;
                cap = ncap;
            }
            size_t h = batch_hash(cx, sy, cz) & (cap - 1);
            while (tab[h].used && (tab[h].cx != cx || tab[h].sy != sy || tab[h].cz != cz)) h = (h + 1) & (cap - 1);
            last = &tab[h];
            if (!last->used) {
                uint16_t* st = malloc(CRIMSON_SECTION_VOLUME * sizeof(uint16_t));
                if (!st) { rc = CRIMSON_ERR_ARG; break; }
                memset(st, 0xFF, CRIMSON_SECTION_VOLUME * sizeof(uint16_t));
                *last = (BatchSection){ cx, sy, cz, 1, st };
                used++;
            }
        }
        last->states[((ch[i].y & 15) << 8) | ((ch[i].z & 15) << 4) | (ch[i].x & 15)] = (uint16_t)ch[i].state;
    }
    for (size_t k = 0; k < cap && rc == 0; k++) {
        if (!tab[k].used) continue;
        int32_t st = api_chunk_status(dim, tab[k].cx, tab[k].cz);
        if (st < 0) rc = st;
    }
    for (size_t k = 0; tab && k < cap; k++) {
        if (!tab[k].used) continue;
        if (rc >= 0) {
            int32_t n = api_set_section(dim, tab[k].cx, tab[k].sy, tab[k].cz, tab[k].states, CRIMSON_SECTION_VOLUME);
            rc = n < 0 ? n : rc + n;
        }
        free(tab[k].states);
    }
    free(tab);
    return rc;
}

#define MAX_NBT (2u << 20)

static int32_t api_get_block_entities(int32_t dim, int32_t cx, int32_t sy, int32_t cz, void* out, size_t cap) {
    if (!out && cap > 0) return CRIMSON_ERR_ARG;
    return host_request(OP_GET_BLOCK_ENTITIES, dim, cx, sy, cz, NULL, 0, out, cap);
}
static int32_t api_set_block_entity(int32_t dim, int32_t x, int32_t y, int32_t z, const void* nbt, size_t n) {
    if ((!nbt && n > 0) || n > MAX_NBT) return CRIMSON_ERR_ARG;
    return host_request(OP_SET_BLOCK_ENTITY, dim, x, y, z, nbt, n, NULL, 0);
}
static void put_be(uint8_t* p, uint64_t v, int bytes) {
    for (int i = 0; i < bytes; i++) p[i] = (uint8_t)(v >> (8 * (bytes - 1 - i)));
}
static int32_t api_get_entities(int32_t dim, const int32_t box[6], void* out, size_t cap) {
    if (!box || (!out && cap > 0)) return CRIMSON_ERR_ARG;
    uint8_t in[24];
    for (int i = 0; i < 6; i++) put_be(in + i * 4, (uint32_t)box[i], 4);
    return host_request(OP_GET_ENTITIES, dim, 0, 0, 0, in, sizeof(in), out, cap);
}
static int32_t api_spawn_entity(int32_t dim, double x, double y, double z, const void* nbt, size_t n) {
    if (!nbt || n > MAX_NBT - 24) return CRIMSON_ERR_ARG;
    uint8_t* in = malloc(n + 24);
    if (!in) return CRIMSON_ERR_ARG;
    double at[3] = { x, y, z };
    for (int i = 0; i < 3; i++) {
        uint64_t bits;
        memcpy(&bits, &at[i], sizeof(bits));
        put_be(in + i * 8, bits, 8);
    }
    memcpy(in + 24, nbt, n);
    int32_t rc = host_request(OP_SPAWN_ENTITY, dim, 0, 0, 0, in, n + 24, NULL, 0);
    free(in);
    return rc;
}
static int32_t api_remove_entity(int32_t id) {
    return host_request(OP_REMOVE_ENTITY, id, 0, 0, 0, NULL, 0, NULL, 0);
}

static const CrimsonHostApi g_host_api = {
    .abi_version = CRIMSON_ABI_VERSION,
    .struct_size = sizeof(CrimsonHostApi),
    .next_event = api_next_event,
    .log = api_log,
    .broadcast = api_broadcast,
    .send_message = api_send_message,
    .set_text = api_set_text,
    .cancel = api_cancel,
    .teleport = api_teleport,
    .give_item = api_give_item,
    .register_command = api_register_command,
    .chunk_status = api_chunk_status,
    .request_chunk = api_request_chunk,
    .get_block = api_get_block,
    .get_section = api_get_section,
    .set_section = api_set_section,
    .set_blocks_batch = api_set_blocks_batch,
    .get_section_biomes = api_get_section_biomes,
    .set_section_biomes = api_set_section_biomes,
    .get_player = api_get_player,
    .block_state = api_block_state,
    .state_name = api_state_name,
    .get_state_flags = api_get_state_flags,
    .get_state_names = api_get_state_names,
    .biome_id = api_biome_id,
    .biome_name = api_biome_name,
    .item_id = api_item_id,
    .item_name = api_item_name,
    .get_block_entities = api_get_block_entities,
    .set_block_entity = api_set_block_entity,
    .get_entities = api_get_entities,
    .spawn_entity = api_spawn_entity,
    .remove_entity = api_remove_entity,
};

static void fill_ctx(CrimsonHostCtx* ctx, ActionBuf* ab, const CrimsonHostApi* api) {
    ctx->priv = ab;
    ctx->log = host_log;
    ctx->broadcast = host_broadcast;
    ctx->send_message = host_send_message;
    ctx->set_text = host_set_text;
    ctx->cancel = host_cancel;
    ctx->teleport = host_teleport;
    ctx->give_item = host_give_item;
    ctx->set_block = host_set_block;
    ctx->register_command = host_register_command;
    ctx->api = api;
}

static void co_entry(void) {
    NativePluginSlot* s = g_current;
    if (s->fn_main) {
        s->fn_main(&g_host_api);
    } else {
        CrimsonHostCtx ctx;
        CrimsonEvent ev;
        fill_ctx(&ctx, &s->co->ab, &g_host_api);
        while (api_next_event(&ev) == 0) {
            if (s->fn_event(&ev, &ctx) != 0) host_cancel(&s->co->ab);
        }
    }
    co_leave(s->co, CO_IDLE); /* never resumed: the next event starts a fresh stack frame */
}

static void co_enter(NativePluginSlot* s) {
    PluginCoroutine* co = s->co;
    NativePluginSlot* prev = g_current;
    g_current = s;
    co->state = CO_RUNNING;
    swapcontext(&co->host, &co->plugin);
    g_current = prev;
}

static void co_start(NativePluginSlot* s) {
    PluginCoroutine* co = s->co;
    getcontext(&co->plugin);
    co->plugin.uc_stack.ss_sp = co->stack + CO_GUARD_BYTES;
    co->plugin.uc_stack.ss_size = CO_STACK_BYTES - CO_GUARD_BYTES;
    co->plugin.uc_link = NULL;
    makecontext(&co->plugin, co_entry, 0);
    co_enter(s);
}

/* The plugin may make host calls before its first next_event(), so delivery waits for that. */
static void co_deliver(NativePluginSlot* s) {
    if (s->co->state == CO_WAIT_EVENT && s->co->deliver) {
        s->co->deliver = 0;
        co_enter(s);
    }
}

static PluginCoroutine* co_new(void) {
    PluginCoroutine* co = calloc(1, sizeof(*co));
    if (!co) return NULL;
    void* st = mmap(NULL, CO_STACK_BYTES, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE | MAP_STACK, -1, 0);
    if (st == MAP_FAILED) { free(co); return NULL; }
    mprotect(st, CO_GUARD_BYTES, PROT_NONE);
    co->stack = st;
    return co;
}

/* Results of crimson_pl_dispatch / crimson_pl_resume below zero */
#define PL_PENDING -100 /* the plugin asked for something: see crimson_pl_req */
#define PL_CRASHED -101 /* the plugin returned or trapped: it starts again on the next event */
#define PL_DEAD    -102 /* crashed too often: stays off until it is reloaded */

static int32_t co_result(NativePluginSlot* s, uint8_t* out, size_t cap) {
    PluginCoroutine* co = s->co;
    if (co->state == CO_REQUEST) return PL_PENDING;
    if (co->state == CO_WAIT_EVENT) {
        size_t n = co->ab.len < cap ? co->ab.len : cap;
        memcpy(out, co->actions, n);
        return (int32_t)n;
    }
    co->crashes++;
    co->state = co->crashes >= CO_MAX_CRASHES ? CO_DEAD : CO_IDLE;
    return co->state == CO_DEAD ? PL_DEAD : PL_CRASHED;
}

int32_t crimson_pl_req(int64_t handle, int32_t* args, size_t n) {
    if (handle <= 0 || handle > MAX_NATIVE_PLUGINS || !args || n < 4) return 0;
    PluginCoroutine* co = g_slots[handle - 1].co;
    if (!co || co->state != CO_REQUEST) return 0;
    memcpy(args, co->req.a, sizeof(co->req.a));
    if (n > 4) args[4] = (int32_t)co->req.in_len;
    return co->req.op;
}

int32_t crimson_pl_req_text(int64_t handle, uint8_t* out, size_t cap) {
    PluginCoroutine* co = g_slots[handle - 1].co;
    size_t n = co->req.in_len < cap ? co->req.in_len : cap;
    if (n) memcpy(out, co->req.in, n);
    return (int32_t)n;
}

int32_t crimson_pl_req_states(int64_t handle, uint16_t* out, size_t cap) {
    PluginCoroutine* co = g_slots[handle - 1].co;
    size_t n = co->req.in_len < cap ? co->req.in_len : cap;
    if (n) memcpy(out, co->req.in, n * sizeof(uint16_t));
    return (int32_t)n;
}

void crimson_pl_reply_bytes(int64_t handle, const uint8_t* in, size_t len) {
    PluginCoroutine* co = g_slots[handle - 1].co;
    size_t n = len < co->req.out_cap ? len : co->req.out_cap;
    if (n) memcpy(co->req.out, in, n);
}

void crimson_pl_reply_states(int64_t handle, const uint16_t* in, size_t len) {
    PluginCoroutine* co = g_slots[handle - 1].co;
    size_t n = len < co->req.out_cap ? len : co->req.out_cap;
    if (n) memcpy(co->req.out, in, n * sizeof(uint16_t));
}

int32_t crimson_pl_resume(int64_t handle, int32_t rc, uint8_t* actions_out, size_t actions_cap) {
    if (handle <= 0 || handle > MAX_NATIVE_PLUGINS) return PL_DEAD;
    NativePluginSlot* s = &g_slots[handle - 1];
    if (!s->co || s->co->state != CO_REQUEST) return PL_DEAD;
    s->co->req.rc = rc;
    co_enter(s);
    co_deliver(s);
    return co_result(s, actions_out, actions_cap);
}

static void co_free(NativePluginSlot* s) {
    PluginCoroutine* co = s->co;
    if (!co) return;
    if (co->state == CO_WAIT_EVENT) {
        /* Let the plugin return from next_event() so it can release what it owns. */
        co->stopping = 1;
        co_enter(s);
    }
    munmap(co->stack, CO_STACK_BYTES);
    free(co);
    s->co = NULL;
}

int64_t crimson_pl_open(const uint8_t* path, size_t path_len) {
    if (!path || path_len == 0 || path_len >= 4096) return -1;
    char cpath[4096];
    memcpy(cpath, path, path_len);
    cpath[path_len] = '\0';

    int slot = -1;
    for (int i = 0; i < MAX_NATIVE_PLUGINS; i++) {
        if (!g_slots[i].in_use) { slot = i; break; }
    }
    if (slot < 0) return -2;

    dlerror();
    void* h = dlopen(cpath, RTLD_NOW | RTLD_LOCAL);
    if (!h) {
        fprintf(stderr, "[crimson/plugin] dlopen(%s) failed: %s\n", cpath, dlerror());
        return -3;
    }
    fn_on_event_t ev = (fn_on_event_t)dlsym(h, "crimson_on_event");
    fn_main_t fmain = (fn_main_t)dlsym(h, "crimson_plugin_main");
    if (!ev && !fmain) {
        fprintf(stderr, "[crimson/plugin] %s missing crimson_on_event or crimson_plugin_main\n", cpath);
        dlclose(h);
        return -4;
    }
    fn_str_t fid = (fn_str_t)dlsym(h, "crimson_plugin_id");
    fn_str_t fver = (fn_str_t)dlsym(h, "crimson_plugin_version");

    fn_abi_t fabi = (fn_abi_t)dlsym(h, "crimson_plugin_abi");
    PluginCoroutine* co = NULL;
    if (fmain || (fabi && fabi() >= 2)) {
        co = co_new();
        if (!co) { dlclose(h); return -5; }
    }

    g_slots[slot].in_use = 1;
    g_slots[slot].fn_main = fmain;
    g_slots[slot].co = co;
    g_slots[slot].dl_handle = h;
    g_slots[slot].fn_id = fid;
    g_slots[slot].fn_ver = fver;
    g_slots[slot].fn_event = ev;
    return (int64_t)(slot + 1);
}

int32_t crimson_pl_close(int64_t handle) {
    if (handle <= 0 || handle > MAX_NATIVE_PLUGINS) return -1;
    int slot = (int)(handle - 1);
    if (!g_slots[slot].in_use) return -1;
    co_free(&g_slots[slot]);
    if (g_slots[slot].dl_handle) dlclose(g_slots[slot].dl_handle);
    memset(&g_slots[slot], 0, sizeof(NativePluginSlot));
    return 0;
}

int32_t crimson_pl_meta(int64_t handle, uint8_t* out, size_t out_cap) {
    if (handle <= 0 || handle > MAX_NATIVE_PLUGINS || !out || out_cap < 4) return -1;
    int slot = (int)(handle - 1);
    if (!g_slots[slot].in_use) return -1;
    const char* id = g_slots[slot].fn_id ? g_slots[slot].fn_id() : "";
    const char* ver = g_slots[slot].fn_ver ? g_slots[slot].fn_ver() : "1.0.0";
    ActionBuf ab = { out, 0, out_cap };
    ab_str(&ab, id ? id : "", id ? strlen(id) : 0);
    ab_str(&ab, ver ? ver : "1.0.0", ver ? strlen(ver) : 5);
    return (int32_t)ab.len;
}

int32_t crimson_pl_dispatch(
    int64_t handle,
    int32_t evt_type,
    int32_t player_fd,
    int32_t dim,
    int32_t x,
    int32_t y,
    int32_t z,
    int32_t arg,
    int32_t action,
    int32_t face,
    const uint8_t* name,
    size_t name_len,
    const uint8_t* text,
    size_t text_len,
    uint8_t* actions_out,
    size_t actions_cap
) {
    if (handle <= 0 || handle > MAX_NATIVE_PLUGINS || !actions_out || actions_cap < 1) return -1;
    int slot = (int)(handle - 1);
    if (!g_slots[slot].in_use) return -1;
    PluginCoroutine* co = g_slots[slot].co;
    if (co && co->state == CO_DEAD) return 0;
    if (co && co->state != CO_IDLE && co->state != CO_WAIT_EVENT) return -1;

    char name_c[256];
    size_t nl = name_len < 255 ? name_len : 255;
    if (name && nl > 0) memcpy(name_c, name, nl);
    name_c[nl] = '\0';

    char text_c[4096];
    size_t tl = text_len < 4095 ? text_len : 4095;
    if (text && tl > 0) memcpy(text_c, text, tl);
    text_c[tl] = '\0';

    CrimsonEvent ev;
    ev.type = evt_type;
    ev.player_fd = player_fd;
    ev.dim = dim;
    ev.x = x; ev.y = y; ev.z = z;
    ev.arg = arg;
    ev.player_name = name_c;
    ev.player_name_len = nl;
    ev.text = text_c;
    ev.text_len = tl;
    ev.action = action;
    ev.face = face;

    if (co) {
        co->actions[0] = 0;
        co->ab = (ActionBuf){ co->actions, 1, CO_ACTION_CAP };
        memcpy(co->name, name_c, nl + 1);
        memcpy(co->text, text_c, tl + 1);
        ev.player_name = co->name;
        ev.text = co->text;
        co->ev = ev;
        co->deliver = 1;
        if (co->state == CO_IDLE) co_start(&g_slots[slot]);
        co_deliver(&g_slots[slot]);
        return co_result(&g_slots[slot], actions_out, actions_cap);
    }

    actions_out[0] = 0;
    ActionBuf ab = { actions_out, 1, actions_cap };

    CrimsonHostCtx ctx;
    fill_ctx(&ctx, &ab, NULL);

    int32_t rc = g_slots[slot].fn_event(&ev, &ctx);
    if (rc != 0) actions_out[0] |= 1u;
    return (int32_t)ab.len;
}

/* ---- Gate supervisor child process helpers (POSIX fork/execv/waitpid/kill) ---- */

int32_t crimson_gate_spawn(const uint8_t* argv_buf, size_t argv_len) {
    if (!argv_buf || argv_len == 0 || argv_len >= 8192) return -1;
    char copy[8192];
    memcpy(copy, argv_buf, argv_len);
    copy[argv_len] = '\0';

    char* argv[64];
    int argc = 0;
    size_t pos = 0;
    while (pos < argv_len && argc < 63) {
        if (copy[pos] == '\0') break;
        argv[argc++] = copy + pos;
        while (pos < argv_len && copy[pos] != '\0') pos++;
        pos++;
    }
    argv[argc] = NULL;
    if (argc == 0) return -1;

    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        execv(argv[0], argv);
        execvp(argv[0], argv);
        _exit(127);
    }
    return (int32_t)pid;
}

int32_t crimson_gate_poll(int32_t pid) {
    if (pid <= 0) return -1;
    int status = 0;
    pid_t r = waitpid((pid_t)pid, &status, WNOHANG);
    if (r == 0) return 0; /* still running */
    if (r < 0) return -1;
    if (WIFEXITED(status)) return 1000 + WEXITSTATUS(status);
    if (WIFSIGNALED(status)) return 2000 + WTERMSIG(status);
    return 1000;
}

int32_t crimson_gate_kill(int32_t pid, int32_t sig) {
    if (pid <= 0) return -1;
    return kill((pid_t)pid, sig) == 0 ? 0 : -1;
}

int32_t crimson_random_bytes(uint8_t* out, size_t len) {
    if (!out || len == 0) return -1;
    size_t got = 0;
    while (got < len) {
        ssize_t n = getrandom(out + got, len - got, 0);
        if (n < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        got += (size_t)n;
    }
    return (int32_t)got;
}
