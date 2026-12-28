// Interface of the packet and tile encoding.
#ifndef CODEC_H
#define CODEC_H
#include "protocol.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;

#define MAX_PACKET (MAX_PAYLOAD + 4)
#define ROW_BYTES (SCREEN_W / 2)
#define TILES_X (SCREEN_W / TILE_SIZE)
#define TILES_Y (SCREEN_H / TILE_SIZE)
#define TILE_COUNT (TILES_X * TILES_Y)
#define MAX_TILE_BYTES 34

u16 crc16(u16 crc, const u8 *data, u32 n);
u32 cobs_encode(const u8 *in, u32 n, u8 *out);
int cobs_decode(u8 *data, u32 n);
u32 packet_encode(u8 *raw, u8 type, u8 seq, u32 payload, u8 *out);
int packet_decode(u8 *data, u32 n);
u32 tile_encode(const u8 *fb, u32 tile, u8 *out);
#endif
