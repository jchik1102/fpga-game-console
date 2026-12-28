// Receives keys and packets from the PC and sends changed tiles.
#include "kernel.h"

volatile u32 link_up, link_keys, link_pressed, link_hello, link_refresh, link_check, link_bad_packets;
u32 link_losses;
volatile u32 list_count, list_changed;
char list_names[GAME_MAX_LISTED][GAME_NAME];

static u8 sequence;
static u8 raw[MAX_PACKET], encoded[MAX_PACKET + 2];
__attribute__((aligned(8))) static u8 sent[SCREEN_BYTES];

static void set_keys(u32 keys) {
    link_pressed |= keys & ~link_keys;
    link_keys = keys;
}

static void set_list(const u8 *payload, u32 n) {
    u32 count = n / GAME_NAME, changed = count != list_count;
    if (count > GAME_MAX_LISTED || n % GAME_NAME) return;
    for (u32 i = 0; i < n; i++) {
        char *to = &list_names[0][0] + i, c = i % GAME_NAME == GAME_NAME - 1 ? 0 : (char)payload[i];
        changed |= *to != c;
        *to = c;
    }
    list_count = count;
    if (changed) list_changed = 1;
}

void link_receive(void) {
    static u8 packet[MAX_PACKET + 2];
    static u32 length;
    u64 v;
    while ((v = UART[1]) & 0x100) {
        u8 byte = (u8)v;
        if (byte) {
            if (length < sizeof packet) packet[length] = byte;
            length++;
            continue;
        }
        u32 n = length;
        length = 0;
        if (n == 0) continue;
        int size = n <= sizeof packet ? packet_decode(packet, n) : -1;
        if (size < 0) { link_bad_packets++; continue; }
        if (!link_up) link_hello = 1;
        switch (packet[0]) {
        case P2B_HELLO: set_keys(0); link_hello = 1; break;
        case P2B_KEYS: if (size == 1) set_keys(packet[2]); break;
        case P2B_REFRESH: link_refresh = 1; break;
        case P2B_CHECK: link_check = 1; break;
        case P2B_GAME_LIST: set_list(packet + 2, (u32)size); break;
        case P2B_LOAD_BEGIN: load_begin(packet + 2, (u32)size); break;
        case P2B_LOAD_DATA: load_data(packet + 2, (u32)size); break;
        default: link_bad_packets++;
        }
    }
}

#ifdef LINK_CAPTURE
void LINK_CAPTURE(const u8 *data, u32 n);
#define put LINK_CAPTURE
#else
static void put(const u8 *data, u32 n) {
    for (u32 i = 0; i < n && link_up; i++) {
        if (UART[2] & 1) {
            u64 start = TIMER[2];
            while (UART[2] & 1)
                if (TIMER[2] - start > LINK_TIMEOUT_CYCLES) { link_up = 0; link_losses++; return; }
        }
        UART[0] = data[i];
    }
}
#endif

static void send(u8 type, u32 payload) {
    put(encoded, packet_encode(raw, type, sequence++, payload, encoded));
}

void link_open(u32 sdram_ok) {
    static const u8 end = 0;
    link_up = 1;
    put(&end, 1);
    sequence = 0;
    raw[2] = PROTOCOL_VERSION; raw[3] = SCREEN_W; raw[4] = SCREEN_H; raw[5] = (u8)sdram_ok;
    send(B2P_HELLO, 4);
}

void link_log(const char *s) {
    u32 n = 0;
    while (s[n] && n < MAX_PAYLOAD) { raw[2 + n] = (u8)s[n]; n++; }
    send(B2P_LOG, n);
}

void link_screen_crc(void) {
    u16 crc = crc16(0xffff, screen, SCREEN_BYTES);
    raw[2] = (u8)crc; raw[3] = (u8)(crc >> 8);
    send(B2P_SCREEN_CRC, 2);
}

void link_load_request(u32 id, u32 index) {
    raw[2] = (u8)id; raw[3] = (u8)index;
    send(B2P_LOAD_REQUEST, 2);
}

void link_load_answer(void) {
    load.answer = 0;
    u32 have = load.received, error = load.error;
    raw[2] = (u8)load.id;
    if (error) { raw[3] = (u8)error; send(B2P_NAK, 2); return; }
    raw[3] = (u8)have; raw[4] = (u8)(have >> 8); raw[5] = (u8)(have >> 16); raw[6] = (u8)(have >> 24);
    send(B2P_ACK, 5);
}

static int present_gpu(int whole) {
    u64 start = TIMER[2], status;
    while (gpu[1] & 1)
        if (TIMER[2] - start > CLOCK_HZ / 10) { gpu[1] = 1; break; }
    gpu[1] = 2 | (u64)(whole != 0) << 2 | (u64)sequence << 8;
    for (;;) {
        status = gpu[1];
        u32 length = status >> 24 & 255;
        if (length) {
            u64 word = 0;
            for (u32 i = 0; i < length; i++, word >>= 8) {
                if (!(i & 7)) word = gpu[0x14000 / 8 + i / 8];
                encoded[i] = (u8)word;
            }
            gpu[1] = 8;
            put(encoded, length);
        } else if (!(status & 2)) break;
    }
    sequence += (u8)(status >> 48);
    return status >> 32 & 511;
}

int present(u32 frame, u32 keys, u32 state, int whole) {
    static u32 last_keys, last_state;
    u32 used = 0;
    int tiles = 0;
    if (gpu && link_up) tiles = present_gpu(whole);
    for (u32 pair = 0; pair < TILE_COUNT / 2 && link_up && !gpu; pair++) {
        u32 at = (pair / (TILES_X / 2)) * TILE_SIZE * ROW_BYTES + (pair % (TILES_X / 2)) * 8;
        const u64 *now = (const u64 *)(screen + at);
        u64 *old = (u64 *)(sent + at);
        u64 differs = 0;
#define ROW(y) differs |= now[(y) * (ROW_BYTES / 8)] ^ old[(y) * (ROW_BYTES / 8)];
        ROW(0) ROW(1) ROW(2) ROW(3) ROW(4) ROW(5) ROW(6) ROW(7)
        if (!differs && !whole) continue;
        for (u32 y = 0; y < TILE_SIZE; y++) old[y * (ROW_BYTES / 8)] = now[y * (ROW_BYTES / 8)];
        for (u32 side = 0; side < 2; side++) {
            if (!whole && !(u32)(differs >> (32 * side))) continue;
            if (used + MAX_TILE_BYTES > MAX_PAYLOAD) { send(B2P_TILES, used); used = 0; }
            used += tile_encode(screen, 2 * pair + side, raw + 2 + used);
            tiles++;
        }
    }
    if (used) send(B2P_TILES, used);
    if (tiles || whole || keys != last_keys || state != last_state) {
        raw[2] = (u8)frame; raw[3] = (u8)(frame >> 8); raw[4] = (u8)keys; raw[5] = (u8)state;
        send(B2P_FRAME_END, 4);
        last_keys = keys;
        last_state = state;
    }
    return tiles;
}
