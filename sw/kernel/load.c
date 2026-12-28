// Receives a game from the PC, checks it and stores it in SDRAM.
#include "kernel.h"

struct load load;

u32 crc32(u32 crc, const u8 *data, u32 n) {
    static const u32 table[16] = {
        0x00000000, 0x1db71064, 0x3b6e20c8, 0x26d930ac, 0x76dc4190, 0x6b6b51f4, 0x4db26158, 0x5005713c,
        0xedb88320, 0xf00f9344, 0xd6d6a3e8, 0xcb61b38c, 0x9b64c2b0, 0x86d3d2d4, 0xa00ae278, 0xbdbdf21c};
    crc = ~crc;
    while (n--) {
        crc ^= *data++;
        crc = crc >> 4 ^ table[crc & 15];
        crc = crc >> 4 ^ table[crc & 15];
    }
    return ~crc;
}

static u32 word(const u8 *p) { return p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }

void load_start(u32 id) {
    load.id = 0;
    load.begun = load.received = load.error = load.answer = 0;
    load.id = id;
}

void load_begin(const u8 *payload, u32 n) {
    if (n < 1 || load.id == 0 || payload[0] != load.id || load.error) return;
    load.answer = 1;
    if (load.begun) return;
    const u8 *h = payload + 1;
    u32 error = 0;
    if (n != 1 + GAME_HEADER || word(h) != GAME_MAGIC) error = LOAD_ERROR_FORMAT;
    else if (word(h + 4) != GAME_ABI) error = LOAD_ERROR_VERSION;
    else {
        u32 size = word(h + 12), bss = word(h + 16), entry = word(h + 20);
        if (word(h + 8) != GAME_BASE || size == 0 || size > GAME_MAX_BYTES || bss > GAME_MAX_BYTES - size ||
            entry < GAME_BASE || entry - GAME_BASE >= size || entry & 3) error = LOAD_ERROR_BOUNDS;
        load.size = size; load.bss = bss; load.entry = entry; load.crc = word(h + 24);
    }
    if (error) load.error = error;
    else load.begun = 1;
}

void load_data(const u8 *payload, u32 n) {
    if (n < 4 || load.id == 0 || payload[0] != load.id || !load.begun || load.error) return;
    u32 at = (payload[1] | (u32)payload[2] << 8) * GAME_CHUNK, count = n - 3, left = load.size - load.received;
    load.answer = 1;
    if (at != load.received || left == 0 || count != (left < GAME_CHUNK ? left : GAME_CHUNK)) return;
    u8 *to = GAME_MEMORY + at;
    for (u32 i = 0; i < count; i++) to[i] = payload[3 + i];
    load.received = at + count;
}

int load_finish(void) {
    if (crc32(0, GAME_MEMORY, load.size) != load.crc) { load.error = LOAD_ERROR_CRC; load.answer = 1; return -1; }
    u8 *bss = GAME_MEMORY + load.size;
    for (u32 i = 0; i < load.bss; i++) bss[i] = 0;
#ifdef __riscv
    __asm__ volatile("fence.i" ::: "memory");
#endif
    return 0;
}
