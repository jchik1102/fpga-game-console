// Shared definitions of the kernel.
#ifndef KERNEL_H
#define KERNEL_H
#include "../games/common/game.h"
#include "codec.h"
#include "platform.h"
#define UART ((volatile u64 *)PLATFORM_UART_BASE)
#define TIMER ((volatile u64 *)PLATFORM_TIMER_BASE)
#define CLOCK_HZ 50000000UL
#ifndef TICK_CYCLES
#define TICK_CYCLES (CLOCK_HZ / 30)
#endif
#ifndef LINK_TIMEOUT_CYCLES
#define LINK_TIMEOUT_CYCLES (CLOCK_HZ / 4)
#endif
#ifndef WATCHDOG_TICKS
#define WATCHDOG_TICKS 60
#endif
#ifndef GAME_MEMORY
#define GAME_MEMORY ((u8 *)GAME_BASE)
#endif

#define SCREEN_BYTES (SCREEN_H * ROW_BYTES)
extern u8 framebuffer[SCREEN_BYTES];
extern u8 *screen;
void clear(u32 colour);
void rect(int x, int y, int w, int h, u32 colour);
void text(int x, int y, const char *s, u32 fore, u32 back);
void number(int x, int y, u32 value, int width, u32 fore, u32 back);
void sprite(int x, int y, int w, int h, const u8 *pixels, u32 through);

struct load {
    volatile u32 id;
    volatile u32 begun, received, error, answer;
    volatile u32 size, bss, entry, crc;
};
extern struct load load;
void load_start(u32 id);
void load_begin(const u8 *payload, u32 n);
void load_data(const u8 *payload, u32 n);
int load_finish(void);
u32 crc32(u32 crc, const u8 *data, u32 n);

extern volatile u64 *gpu;

extern volatile u32 link_up, link_keys, link_pressed, link_hello, link_refresh, link_check, link_bad_packets;
extern u32 link_losses;
extern volatile u32 list_count, list_changed;
extern char list_names[GAME_MAX_LISTED][GAME_NAME];
void link_receive(void);
void link_open(u32 sdram_ok);
void link_log(const char *s);
void link_screen_crc(void);
void link_load_request(u32 id, u32 index);
void link_load_answer(void);
int present(u32 frame, u32 keys, u32 state, int whole);
#endif
