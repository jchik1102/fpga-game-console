// The interface between a game and the kernel.
#ifndef GAME_H
#define GAME_H
#include "../../kernel/protocol.h"

struct api {
    unsigned version;
    void (*clear)(unsigned colour);
    void (*rect)(int x, int y, int w, int h, unsigned colour);
    void (*text)(int x, int y, const char *s, unsigned fore, unsigned back);
    void (*number)(int x, int y, unsigned value, int width, unsigned fore, unsigned back);
    void (*sprite)(int x, int y, int w, int h, const unsigned char *pixels, unsigned through);
    unsigned (*random)(void);
    void (*log)(const char *s);
    volatile unsigned *tensor;
    unsigned char *screen;
    unsigned (*ticks)(void);
    unsigned long (*cycles)(void);
    volatile unsigned long *gpu;
};

struct game {
    void (*init)(void);
    void (*update)(unsigned keys, unsigned pressed);
};
#endif
