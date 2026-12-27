// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn
#include "../crimson_plugin.h"

/* Compile with:
 *   clang --target=wasm32 -O2 -nostdlib -Wl,--no-entry -Wl,--export-all -Wl,--allow-undefined -o guard_wasm.wasm guard_wasm.c
 */

static void copy_str(char* dst, int32_t cap, const char* src, int32_t* out_len) {
    int32_t i = 0;
    while (src[i] && i < cap) {
        dst[i] = src[i];
        i++;
    }
    *out_len = i;
}

int32_t crimson_plugin_id(char* dst, int32_t cap) {
    int32_t n = 0;
    copy_str(dst, cap, "spawn_guard_wasm", &n);
    return n;
}

int32_t crimson_plugin_version(char* dst, int32_t cap) {
    int32_t n = 0;
    copy_str(dst, cap, "1.0.0", &n);
    return n;
}

int32_t crimson_on_event(int32_t evt_type, int32_t player_fd, int32_t dim, int32_t x, int32_t y, int32_t z, int32_t arg) {
    (void)dim; (void)y; (void)arg;
    if (evt_type == CRIMSON_EVT_SERVER_START) {
        const char* cmd = "wasmtest";
        crimson_wasm_register_command(cmd, 8);
        const char* msg = "spawn_guard_wasm enabled! Protecting 4x4 spawn box.";
        crimson_wasm_log(msg, 51);
        return 0;
    }
    if (evt_type == CRIMSON_EVT_BLOCK_BREAK) {
        /* Protect blocks inside [-2..2, -2..2] */
        if (x >= -2 && x <= 2 && z >= -2 && z <= 2) {
            const char* deny = "[WASM Guard] Spawn area is protected!";
            crimson_wasm_send_message(player_fd, deny, 37);
            crimson_wasm_cancel();
            return 1;
        }
    }
    if (evt_type == CRIMSON_EVT_COMMAND) {
        char cmd[64];
        int32_t n = crimson_wasm_event_text(cmd, 64);
        if (n >= 8 && cmd[0]=='w' && cmd[1]=='a' && cmd[2]=='s' && cmd[3]=='m' &&
            cmd[4]=='t' && cmd[5]=='e' && cmd[6]=='s' && cmd[7]=='t') {
            const char* ok = "[WASM Guard] Sandboxed WebAssembly plugin responding!";
            crimson_wasm_send_message(player_fd, ok, 53);
            return 1;
        }
    }
    return 0;
}
