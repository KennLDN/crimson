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
#include <sys/random.h>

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

typedef struct {
    int in_use;
    void* dl_handle;
    fn_str_t fn_id;
    fn_str_t fn_ver;
    fn_on_event_t fn_event;
} NativePluginSlot;

#define MAX_NATIVE_PLUGINS 128
static NativePluginSlot g_slots[MAX_NATIVE_PLUGINS];

typedef struct {
    uint8_t* buf;
    size_t len;
    size_t cap;
} ActionBuf;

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
    if (!ev) {
        fprintf(stderr, "[crimson/plugin] %s missing crimson_on_event\n", cpath);
        dlclose(h);
        return -4;
    }
    fn_str_t fid = (fn_str_t)dlsym(h, "crimson_plugin_id");
    fn_str_t fver = (fn_str_t)dlsym(h, "crimson_plugin_version");

    g_slots[slot].in_use = 1;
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
    const uint8_t* name,
    size_t name_len,
    const uint8_t* text,
    size_t text_len,
    uint8_t* actions_out,
    size_t actions_cap
) {
    if (handle <= 0 || handle > MAX_NATIVE_PLUGINS || !actions_out || actions_cap < 1) return -1;
    int slot = (int)(handle - 1);
    if (!g_slots[slot].in_use || !g_slots[slot].fn_event) return -1;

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

    actions_out[0] = 0;
    ActionBuf ab = { actions_out, 1, actions_cap };

    CrimsonHostCtx ctx;
    ctx.priv = &ab;
    ctx.log = host_log;
    ctx.broadcast = host_broadcast;
    ctx.send_message = host_send_message;
    ctx.set_text = host_set_text;
    ctx.cancel = host_cancel;
    ctx.teleport = host_teleport;
    ctx.give_item = host_give_item;
    ctx.set_block = host_set_block;
    ctx.register_command = host_register_command;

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
