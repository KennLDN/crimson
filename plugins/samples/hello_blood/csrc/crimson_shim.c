// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Kenn
/* Lets a Blood plugin call the Crimson host.
 *
 * Crimson hands a plugin a table of C function pointers. Blood calls foreign functions by symbol
 * name, so each entry gets a named wrapper here. A Blood slice arrives as (pointer, length). */
#include "crimson_plugin.h"
#include <string.h>

static const CrimsonHostApi* A;
static CrimsonEvent ev;

int32_t cp_bind(const CrimsonHostApi* api) {
    A = api;
    return api->abi_version >= 2 && api->struct_size >= sizeof(CrimsonHostApi) ? 0 : -1;
}

/* out: type, fd, dim, x, y, z, arg, action, face */
int32_t cp_next_event(int32_t* out, size_t n) {
    if (n < 9 || A->next_event(&ev) != 0) return -1;
    int32_t v[9] = { ev.type, ev.player_fd, ev.dim, ev.x, ev.y, ev.z, ev.arg, ev.action, ev.face };
    memcpy(out, v, sizeof v);
    return 0;
}

static int32_t copy_out(const char* src, size_t len, uint8_t* out, size_t cap) {
    if (!src) return 0;
    if (len > cap) len = cap;
    memcpy(out, src, len);
    return (int32_t)len;
}
int32_t cp_event_text(uint8_t* out, size_t cap) { return copy_out(ev.text, ev.text_len, out, cap); }
int32_t cp_event_player(uint8_t* out, size_t cap) { return copy_out(ev.player_name, ev.player_name_len, out, cap); }

void cp_log(const uint8_t* s, size_t n) { A->log((const char*)s, n); }
void cp_broadcast(const uint8_t* s, size_t n) { A->broadcast((const char*)s, n); }
void cp_send_message(int32_t fd, const uint8_t* s, size_t n) { A->send_message(fd, (const char*)s, n); }
void cp_set_text(const uint8_t* s, size_t n) { A->set_text((const char*)s, n); }
void cp_cancel(void) { A->cancel(); }
void cp_teleport(int32_t fd, double x, double y, double z) { A->teleport(fd, x, y, z); }
void cp_give_item(int32_t fd, int32_t item, int32_t count) { A->give_item(fd, item, count); }
void cp_register_command(const uint8_t* s, size_t n) { A->register_command((const char*)s, n); }

int32_t cp_chunk_status(int32_t dim, int32_t cx, int32_t cz) { return A->chunk_status(dim, cx, cz); }
int32_t cp_request_chunk(int32_t dim, int32_t cx, int32_t cz) { return A->request_chunk(dim, cx, cz); }
int32_t cp_get_block(int32_t dim, int32_t x, int32_t y, int32_t z) { return A->get_block(dim, x, y, z); }
int32_t cp_get_section(int32_t dim, int32_t cx, int32_t sy, int32_t cz, uint16_t* out, size_t n) {
    return A->get_section(dim, cx, sy, cz, out, n);
}
int32_t cp_set_section(int32_t dim, int32_t cx, int32_t sy, int32_t cz, const uint16_t* in, size_t n) {
    return A->set_section(dim, cx, sy, cz, in, n);
}
/* changes: x, y, z, state for each block */
int32_t cp_set_blocks(int32_t dim, const int32_t* changes, size_t n) {
    return A->set_blocks_batch(dim, (const CrimsonBlockChange*)changes, n / 4);
}
int32_t cp_get_biomes(int32_t dim, int32_t cx, int32_t sy, int32_t cz, uint16_t* out, size_t n) {
    return A->get_section_biomes(dim, cx, sy, cz, out, n);
}
int32_t cp_set_biomes(int32_t dim, int32_t cx, int32_t sy, int32_t cz, const uint16_t* in, size_t n) {
    return A->set_section_biomes(dim, cx, sy, cz, in, n);
}

/* pos: x, y, z, yaw, pitch. info: dim, gamemode, held item, held slot, op level, sneaking */
int32_t cp_get_player(int32_t fd, double* pos, size_t np, int32_t* info, size_t ni) {
    CrimsonPlayerInfo p;
    if (np < 5 || ni < 6) return CRIMSON_ERR_ARG;
    int32_t rc = A->get_player(fd, &p);
    if (rc < 0) return rc;
    memcpy(pos, &p.x, 5 * sizeof(double));
    memcpy(info, &p.dim, 6 * sizeof(int32_t));
    return rc;
}

int32_t cp_block_state(const uint8_t* s, size_t n) { return A->block_state((const char*)s, n); }
int32_t cp_state_name(int32_t st, uint8_t* out, size_t cap) { return A->state_name(st, (char*)out, cap); }
int32_t cp_state_flags(uint8_t* out, size_t cap) { return A->get_state_flags(out, cap); }
int32_t cp_state_names(int32_t first, uint8_t* out, size_t cap) { return A->get_state_names(first, (char*)out, cap); }
int32_t cp_biome_id(const uint8_t* s, size_t n) { return A->biome_id((const char*)s, n); }
int32_t cp_biome_name(int32_t id, uint8_t* out, size_t cap) { return A->biome_name(id, (char*)out, cap); }
int32_t cp_item_id(const uint8_t* s, size_t n) { return A->item_id((const char*)s, n); }
int32_t cp_item_name(int32_t id, uint8_t* out, size_t cap) { return A->item_name(id, (char*)out, cap); }
