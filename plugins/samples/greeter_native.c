// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn
#include "../crimson_plugin.h"
#include <stdio.h>
#include <string.h>

const char* crimson_plugin_id(void) { return "greeter_native"; }
const char* crimson_plugin_version(void) { return "1.0.0"; }

int32_t crimson_on_event(const CrimsonEvent* ev, CrimsonHostCtx* ctx) {
    if (ev->type == CRIMSON_EVT_SERVER_START) {
        crimson_register_command(ctx, "hello");
        crimson_log(ctx, "greeter_native enabled! Registered /hello.");
        return 0;
    }
    if (ev->type == CRIMSON_EVT_PLAYER_JOIN) {
        char buf[256];
        snprintf(buf, sizeof(buf), "[Plugin] Welcome to Crimson, %s!", ev->player_name);
        crimson_send_message(ctx, ev->player_fd, buf);
        return 0;
    }
    if (ev->type == CRIMSON_EVT_PLAYER_CHAT) {
        if (strstr(ev->text, "forbidden") != NULL) {
            crimson_send_message(ctx, ev->player_fd, "[Plugin] Blocked forbidden word!");
            crimson_cancel(ctx);
            return 1;
        }
        if (strcmp(ev->text, "ping") == 0) {
            crimson_set_text(ctx, "pong (rewritten by greeter_native)");
        }
        return 0;
    }
    if (ev->type == CRIMSON_EVT_COMMAND) {
        if (strncmp(ev->text, "hello", 5) == 0 && (ev->text[5] == '\0' || ev->text[5] == ' ')) {
            char buf[256];
            snprintf(buf, sizeof(buf), "[Plugin] Hello %s from native .so plugin!", ev->player_name);
            crimson_send_message(ctx, ev->player_fd, buf);
            crimson_give_item(ctx, ev->player_fd, 868, 1); /* diamond */
            return 1;
        }
    }
    return 0;
}
