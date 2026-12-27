// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn
/* ABI v2 sample: bulk block writes, chunk loading, player state and click events.
 *
 *   cc -O2 -shared -fPIC -o builder_native.so builder_native.c
 *
 *   /platform <block> <radius>   builds a platform under you, chunk by chunk
 *   /selftest                    checks every host call (used by tests/e2e/test_plugin_abi_v2.py)
 *   /crashtest                   returns from crimson_plugin_main, to show the host restarting it
 *   left-click with a stick      prints the clicked block instead of breaking it
 */
#include "../crimson_plugin.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

const char* crimson_plugin_id(void) { return "builder_native"; }
const char* crimson_plugin_version(void) { return "1.0.0"; }

typedef struct {
    int selftest_fd; /* waiting for the chunk under this player */
    int active, fd, dim, y, state;
    int cx, cz, cx0, cx1, cz0, cz1;
} Job;

static void say(const CrimsonHostApi* api, int fd, const char* s) {
    api->send_message(fd, s, strlen(s));
}

/* Fills one layer of one chunk per call. Returns 0 when the chunk has to load first. */
static int fill_layer(const CrimsonHostApi* api, const Job* j) {
    static uint16_t cells[CRIMSON_SECTION_VOLUME];
    memset(cells, 0xFF, sizeof(cells)); /* CRIMSON_KEEP everywhere */
    for (int i = 0; i < 256; i++) cells[((j->y & 15) << 8) | i] = (uint16_t)j->state;
    int rc = api->set_section(j->dim, j->cx, j->y >> 4, j->cz, cells, CRIMSON_SECTION_VOLUME);
    if (rc == CRIMSON_ERR_NOT_LOADED) api->request_chunk(j->dim, j->cx, j->cz);
    return rc != CRIMSON_ERR_NOT_LOADED && rc != CRIMSON_ERR_BUSY;
}

static void tick_job(const CrimsonHostApi* api, Job* j) {
    for (int n = 0; j->active && n < 16; n++) {
        if (!fill_layer(api, j)) return; /* try again next tick */
        if (++j->cx > j->cx1) { j->cx = j->cx0; j->cz++; }
        if (j->cz > j->cz1) { j->active = 0; say(api, j->fd, "Platform finished."); }
    }
}

static void selftest(const CrimsonHostApi* api, const CrimsonPlayerInfo* me, int fd) {
    int bad = 0, line = 0;
    char buf[256];
#define CHECK(c) do { line = __LINE__; if (!(c)) { bad++; snprintf(buf, sizeof buf, "selftest failed at line %d: %s", line, #c); say(api, fd, buf); } } while (0)
    static uint16_t in[CRIMSON_SECTION_VOLUME], out[CRIMSON_SECTION_VOLUME];
    static uint8_t flags[65536];
    int d = me->dim, cx = (int)me->x >> 4, cz = (int)me->z >> 4, bx = cx * 16, bz = cz * 16;

    CHECK(api->abi_version == 2 && api->struct_size == sizeof(*api));
    int stone = api->block_state("stone", 5), air = 0;
    int stairs = api->block_state("minecraft:oak_stairs[half=top,facing=west]", 42);
    CHECK(stone == 1);
    CHECK(stairs > 0);
    int n = api->state_name(stairs, buf, sizeof buf);
    CHECK(n > 0 && n < (int)sizeof buf);
    buf[n > 0 ? n : 0] = 0;
    CHECK(strstr(buf, "minecraft:oak_stairs[facing=west,half=top"));
    CHECK(api->block_state(buf, (size_t)n) == stairs);
    CHECK(api->block_state("not_a_block", 11) == CRIMSON_ERR_ARG);
    CHECK(api->block_state("oak_stairs[facing=up]", 21) == CRIMSON_ERR_PROPERTY);
    CHECK(api->block_state("stone[lit=true]", 15) == CRIMSON_ERR_PROPERTY);
    CHECK(api->state_name(-1, buf, 8) == CRIMSON_ERR_ARG && api->state_name(1 << 20, buf, 8) == CRIMSON_ERR_ARG);
    int states = api->get_state_flags(flags, sizeof flags);
    CHECK(states > 30000 && (flags[0] & CRIMSON_STATE_AIR) && (flags[stone] & CRIMSON_STATE_SOLID));
    CHECK((flags[stone] & CRIMSON_STATE_DEFAULT) && !(flags[stairs] & CRIMSON_STATE_DEFAULT));
    static char names[4096];
    int got = api->get_state_names(0, names, sizeof names);
    CHECK(got > 100 && got <= (int)sizeof names && strncmp(names, "minecraft:air\nminecraft:stone\n", 30) == 0);
    CHECK(api->get_state_names(states, names, sizeof names) == 0);
    CHECK(api->item_id("wooden_axe", 10) > 0 && api->item_id("nope", 4) == CRIMSON_ERR_ARG);
    CHECK(api->biome_id("desert", 6) >= 0 && api->biome_id("nope", 4) == CRIMSON_ERR_ARG);

    CHECK(api->chunk_status(d, cx, cz) == CRIMSON_CHUNK_READY);
    CHECK(api->chunk_status(d, cx + 5000, cz) == CRIMSON_ERR_NOT_LOADED);
    CHECK(api->chunk_status(7, cx, cz) == CRIMSON_ERR_ARG);
    CHECK(api->get_block(d, bx, 5000, bz) == CRIMSON_ERR_ARG);
    CHECK(api->get_section(d, cx, 99, cz, out, CRIMSON_SECTION_VOLUME) == CRIMSON_ERR_ARG);
    CHECK(api->get_section(d, cx, 18, cz, out, 10) == CRIMSON_ERR_ARG);

    for (int i = 0; i < CRIMSON_SECTION_VOLUME; i++) in[i] = (uint16_t)(i % 7 ? stone : stairs);
    CHECK(api->set_section(d, cx, 18, cz, in, CRIMSON_SECTION_VOLUME) == CRIMSON_SECTION_VOLUME);
    CHECK(api->set_section(d, cx, 18, cz, in, CRIMSON_SECTION_VOLUME) == 0);
    CHECK(api->get_section(d, cx, 18, cz, out, CRIMSON_SECTION_VOLUME) == 0 && memcmp(in, out, sizeof in) == 0);
    CHECK(api->get_block(d, bx + 3, 18 * 16 + 2, bz + 5) == in[2 << 8 | 5 << 4 | 3]);
    memset(in, 0xFF, sizeof in);
    in[42] = (uint16_t)air;
    CHECK(api->set_section(d, cx, 18, cz, in, CRIMSON_SECTION_VOLUME) == 1);
    in[42] = 65000;
    CHECK(api->set_section(d, cx, 18, cz, in, CRIMSON_SECTION_VOLUME) == CRIMSON_ERR_ARG);
    for (int i = 0; i < CRIMSON_SECTION_VOLUME; i++) in[i] = (uint16_t)air;
    CHECK(api->set_section(d, cx, 18, cz, in, CRIMSON_SECTION_VOLUME) == CRIMSON_SECTION_VOLUME - 1);

    CrimsonBlockChange ch[600];
    for (int i = 0; i < 600; i++) ch[i] = (CrimsonBlockChange){ bx + i % 16, 280 + i / 256, bz + i / 16 % 16, stone };
    CHECK(api->set_blocks_batch(d, ch, 600) == 600);
    CHECK(api->get_block(d, bx + 1, 281, bz) == stone);
    ch[599].y = 999;
    for (int i = 0; i < 599; i++) ch[i].state = air;
    CHECK(api->set_blocks_batch(d, ch, 600) == CRIMSON_ERR_ARG);
    ch[599] = (CrimsonBlockChange){ bx + 80000, 280, bz, air };
    CHECK(api->set_blocks_batch(d, ch, 600) == CRIMSON_ERR_NOT_LOADED);
    CHECK(api->get_block(d, bx, 280, bz) == stone); /* nothing was written */
    CHECK(api->set_blocks_batch(d, ch, 599) == 599);

    int desert = api->biome_id("minecraft:desert", 16);
    CHECK(api->get_section_biomes(d, cx, 17, cz, out, CRIMSON_SECTION_VOLUME) == 0);
    for (int i = 0; i < CRIMSON_SECTION_VOLUME; i++) in[i] = (uint16_t)desert;
    CHECK(api->set_section_biomes(d, cx, 17, cz, in, CRIMSON_SECTION_VOLUME) >= 0);
    CHECK(api->get_section_biomes(d, cx, 17, cz, in, CRIMSON_SECTION_VOLUME) == 0 && in[0] == desert && in[4095] == desert);
    CHECK(api->set_section_biomes(d, cx, 17, cz, out, CRIMSON_SECTION_VOLUME) >= 0);

    CrimsonPlayerInfo other;
    CHECK(api->get_player(-1, &other) == CRIMSON_ERR_ARG && api->get_player(1 << 20, &other) == CRIMSON_ERR_ARG);
    if (!bad) say(api, fd, "selftest: all checks passed");
#undef CHECK
}

/* A chunk can be busy on a worker thread, so the test waits for it like any plugin should. */
static void tick_selftest(const CrimsonHostApi* api, Job* j) {
    CrimsonPlayerInfo me;
    if (j->selftest_fd < 0) return;
    if (api->get_player(j->selftest_fd, &me) != 0) { j->selftest_fd = -1; return; }
    if (api->request_chunk(me.dim, (int)me.x >> 4, (int)me.z >> 4) != CRIMSON_CHUNK_READY) return;
    selftest(api, &me, j->selftest_fd);
    j->selftest_fd = -1;
}

static void on_command(const CrimsonHostApi* api, const CrimsonEvent* ev, Job* job, int* quit) {
    char block[128] = "";
    int radius = 0;
    CrimsonPlayerInfo me;
    if (strcmp(ev->text, "crashtest") == 0) {
        api->cancel();
        *quit = 1;
    } else if (strcmp(ev->text, "selftest") == 0) {
        api->cancel();
        if (api->get_player(ev->player_fd, &me) != 0) { say(api, ev->player_fd, "get_player denied"); return; }
        job->selftest_fd = ev->player_fd;
    } else if (strcmp(ev->text, "/ping") == 0) {
        api->cancel();
        say(api, ev->player_fd, "double-slash works");
    } else if (sscanf(ev->text, "platform %127s %d", block, &radius) == 2) {
        api->cancel();
        int state = api->block_state(block, strlen(block));
        if (state < 0) { say(api, ev->player_fd, "Unknown block."); return; }
        if (radius < 0 || radius > 32) { say(api, ev->player_fd, "Radius must be 0 to 32 chunks."); return; }
        if (api->get_player(ev->player_fd, &me) != 0 || me.op_level < 2) { say(api, ev->player_fd, "Not allowed."); return; }
        int cx = (int)me.x >> 4, cz = (int)me.z >> 4;
        *job = (Job){ -1, 1, ev->player_fd, me.dim, (int)me.y - 1, state,
                      cx - radius, cz - radius, cx - radius, cx + radius, cz - radius, cz + radius };
    }
}

int32_t crimson_plugin_main(const CrimsonHostApi* api) {
    Job job = { .selftest_fd = -1 };
    int stick = api->item_id("stick", 5);
    int quit = 0;
    CrimsonEvent ev;
    while (!quit && api->next_event(&ev) == 0) {
        switch (ev.type) {
        case CRIMSON_EVT_SERVER_START:
            api->register_command("platform", 8);
            api->register_command("selftest", 8);
            break;
        case CRIMSON_EVT_TICK:
            tick_job(api, &job);
            tick_selftest(api, &job);
            break;
        case CRIMSON_EVT_PLAYER_QUIT:
            if (ev.player_fd == job.fd) job.active = 0;
            break;
        case CRIMSON_EVT_COMMAND:
            on_command(api, &ev, &job, &quit);
            break;
        case CRIMSON_EVT_PLAYER_INTERACT:
            if (ev.arg == stick) {
                char name[200], msg[300];
                int st = ev.action == CRIMSON_INTERACT_RIGHT_AIR ? -1 : api->get_block(ev.dim, ev.x, ev.y, ev.z);
                int n = st < 0 ? 0 : api->state_name(st, name, sizeof name - 1);
                name[n > 0 ? n : 0] = 0;
                snprintf(msg, sizeof msg, "%.*s face=%d %s", (int)ev.text_len, ev.text, ev.face, name);
                say(api, ev.player_fd, msg);
                api->cancel();
            }
            break;
        default:
            break;
        }
    }
    return 0;
}
