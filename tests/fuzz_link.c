// Feeds random packets to the kernel's receiving code under sanitizers.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned char arena[1048576 + 64];
#define GAME_MEMORY arena
#include "../sw/kernel/kernel.h"
static u8 *stream;
static u32 stream_at, stream_length;
static u64 device[8];
static volatile u64 *uart(void) {
    device[1] = stream_at < stream_length ? 0x100u | stream[stream_at++] : 0;
    return device;
}
#undef UART
#define UART (uart())
#undef TIMER
#define TIMER device
volatile u64 *gpu;
#include "../sw/kernel/codec.c"
#include "../sw/kernel/gfx.c"
#include "../sw/kernel/load.c"
#include "../sw/kernel/link.c"

#define NEED(ok) do { if (!(ok)) { printf("FUZZ_FAIL line %d packet %u\n", __LINE__, packet_number); exit(1); } } while (0)
static u32 packet_number;
static unsigned long state;
static u32 rnd(u32 n) { state = state * 6364136223846793005UL + 1442695040888963407UL; return (u32)(state >> 33) % n; }

static void feed(const u8 *data, u32 n) {
    stream = malloc(n + 1);
    memcpy(stream, data, n);
    for (stream_at = 0, stream_length = 0; stream_length < n;) {
        stream_length += 1 + rnd(n - stream_length);
        link_receive();
    }
    free(stream);
}
static void check_state(void) {
    NEED(list_count <= GAME_MAX_LISTED);
    for (u32 i = 0; i < GAME_MAX_LISTED; i++) NEED(list_names[i][GAME_NAME - 1] == 0);
    if (load.begun) NEED(load.size <= GAME_MAX_BYTES && load.received <= load.size && (u64)load.size + load.bss <= GAME_MAX_BYTES
                         && load.entry >= GAME_BASE && load.entry < GAME_BASE + load.size);
    for (int i = 0; i < 64; i++) NEED(arena[1048576 + i] == 0xa5);
}

int main(int argc, char **argv) {
    static const u8 types[] = {P2B_HELLO, P2B_KEYS, P2B_REFRESH, P2B_CHECK, P2B_GAME_LIST, P2B_LOAD_BEGIN, P2B_LOAD_BEGIN, P2B_LOAD_DATA, P2B_LOAD_DATA};
    u32 count = argc > 2 ? (u32)atoi(argv[2]) : 1000, damaged = 0, begun = 0, finished = 0;
    state = argc > 1 ? (unsigned long)atol(argv[1]) : 1;
    memset(arena + 1048576, 0xa5, 64);
    load_start(1);
    for (packet_number = 0; packet_number < count; packet_number++) {
        u8 body[MAX_PACKET], wire[MAX_PACKET + 2];
        u32 type = rnd(20) ? types[rnd(sizeof types)] : rnd(256), n = rnd(MAX_PAYLOAD + 1);
        for (u32 i = 0; i < n; i++) body[2 + i] = (u8)(rnd(4) ? rnd(256) : 0);
        if (type == P2B_LOAD_BEGIN && rnd(4)) {
            u32 size = rnd(3) ? rnd(3000) : rnd(2) ? GAME_MAX_BYTES - rnd(3) + 1 : (u32)state;
            u32 words[8] = {GAME_MAGIC, GAME_ABI, GAME_BASE, size, rnd(2) ? rnd(5000) : (u32)state, GAME_BASE + (rnd(4) ? 0 : (u32)state), rnd(1000), 0};
            n = 1 + GAME_HEADER;
            body[2] = (u8)load.id;
            memcpy(body + 3, words, sizeof words);
        }
        if (type == P2B_LOAD_DATA && rnd(4)) {
            u32 chunk = load.received / GAME_CHUNK + (rnd(5) ? 0 : rnd(3)), left = load.size - load.received;
            n = 3 + (left < GAME_CHUNK && rnd(8) ? left : GAME_CHUNK);
            body[2] = (u8)load.id; body[3] = (u8)chunk; body[4] = (u8)(chunk >> 8);
        }
        u32 length = packet_encode(body, (u8)type, (u8)packet_number, n, wire), had = load.begun;
        if (!rnd(6)) { wire[rnd(length)] ^= (u8)(1u << rnd(8)); damaged++; }
        if (!rnd(12)) { u8 noise[700]; u32 k = rnd(sizeof noise); for (u32 i = 0; i < k; i++) noise[i] = (u8)rnd(256); feed(noise, k); }
        feed(wire, length);
        check_state();
        begun += load.begun && !had;
        if (load.begun && load.received == load.size) {
            if (rnd(2)) load.crc = crc32(0, arena, load.size);
            load_finish(); finished++; load_start(1 + rnd(255)); }
        else if (load.error || !rnd(60)) load_start(1 + rnd(255));
        link_up = rnd(2);
        if (packet_number % 50 == 0) {
            const u8 end = 0;
            u8 key[6];
            body[2] = (u8)rnd(128);
            key[0] = body[2];
            feed(&end, 1);
            length = packet_encode(body, P2B_KEYS, 0, 1, wire);
            feed(wire, length);
            NEED(link_keys == key[0]);
        }
    }
    NEED(link_bad_packets > damaged / 2 && begun > count / 100 && finished > count / 400);
    printf("FUZZ_PASS seed %s: %u packets, %u damaged on purpose, %u refused, %u loads begun, %u completed\n", argc > 1 ? argv[1] : "1", count, damaged, link_bad_packets, begun, finished);
    return 0;
}
