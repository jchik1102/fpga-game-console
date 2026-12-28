// Draws rectangles, text and sprites into the picture.
#include "kernel.h"
#include "font.h"

__attribute__((aligned(8))) u8 framebuffer[SCREEN_BYTES];
u8 *screen = framebuffer;

static inline void pixel(int x, int y, u32 colour) {
    u8 *p = &screen[y * ROW_BYTES + (x >> 1)];
    *p = (x & 1) ? (u8)((*p & 0x0f) | colour << 4) : (u8)((*p & 0xf0) | colour);
}

void clear(u32 colour) {
    u64 fill = colour * 0x1111111111111111UL, *p = (u64 *)screen;
    for (u32 i = 0; i < SCREEN_BYTES / 8; i++) p[i] = fill;
}

void rect(int x, int y, int w, int h, u32 colour) {
    int right = x + w, bottom = y + h;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (right > SCREEN_W) right = SCREEN_W;
    if (bottom > SCREEN_H) bottom = SCREEN_H;
    if (x >= right) return;
    for (; y < bottom; y++) {
        int a = x, b = right;
        if (a & 1) pixel(a++, y, colour);
        if (b > a && (b & 1)) pixel(--b, y, colour);
        u8 *p = &screen[y * ROW_BYTES];
        for (int i = a >> 1; i < b >> 1; i++) p[i] = (u8)(colour * 0x11);
    }
}

void text(int x, int y, const char *s, u32 fore, u32 back) {
    for (; *s; s++, x += 8) {
        u32 c = (u8)*s - 32u;
        if (c >= 95) c = '?' - 32;
        for (int row = 0; row < 8; row++) {
            if (y + row < 0 || y + row >= SCREEN_H) continue;
            u32 bits = font[c][row];
            for (int column = 0; column < 8; column++, bits >>= 1)
                if (x + column >= 0 && x + column < SCREEN_W) pixel(x + column, y + row, bits & 1 ? fore : back);
        }
    }
}

void number(int x, int y, u32 value, int width, u32 fore, u32 back) {
    char digits[12];
    if (width > 11) width = 11;
    if (width < 1) return;
    digits[width] = 0;
    for (int i = width - 1; i >= 0; i--) {
        digits[i] = (value || i == width - 1) ? (char)('0' + value % 10) : ' ';
        value /= 10;
    }
    text(x, y, digits, fore, back);
}

void sprite(int x, int y, int w, int h, const u8 *pixels, u32 through) {
    for (int row = 0; row < h; row++)
        for (int column = 0; column < w; column++) {
            u32 colour = *pixels++;
            int px = x + column, py = y + row;
            if (colour != through && px >= 0 && px < SCREEN_W && py >= 0 && py < SCREEN_H) pixel(px, py, colour & 15);
        }
}
