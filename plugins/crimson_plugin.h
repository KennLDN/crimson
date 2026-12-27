// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn
#ifndef CRIMSON_PLUGIN_H
#define CRIMSON_PLUGIN_H

#include <stdint.h>
#include <stddef.h>

/* Crimson Plugin ABI v1 — works for BOTH Native (.so) and Sandboxed WASM (.wasm) plugins! */

#define CRIMSON_ABI_VERSION 1

/* Event types */
#define CRIMSON_EVT_SERVER_START 1
#define CRIMSON_EVT_SERVER_STOP  2
#define CRIMSON_EVT_TICK         3
#define CRIMSON_EVT_PLAYER_JOIN  4
#define CRIMSON_EVT_PLAYER_QUIT  5
#define CRIMSON_EVT_PLAYER_CHAT  6  /* cancellable, text-mutable */
#define CRIMSON_EVT_BLOCK_BREAK  7  /* cancellable */
#define CRIMSON_EVT_BLOCK_PLACE  8  /* cancellable */
#define CRIMSON_EVT_COMMAND      9  /* cancellable (return 1 when handled) */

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
} CrimsonEvent;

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

/* Required exports for every Native (.so) plugin:
 *   const char* crimson_plugin_id(void);
 *   const char* crimson_plugin_version(void);
 *   int32_t crimson_on_event(const CrimsonEvent* ev, CrimsonHostCtx* ctx);
 */

#endif /* __wasm__ */
#endif /* CRIMSON_PLUGIN_H */
