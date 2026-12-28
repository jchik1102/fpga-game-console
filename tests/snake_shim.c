// Builds Snake as a PC library for its tests.
#define GAME snake
#define start snake_entry
#include "../sw/games/snake/snake.c"
#include "game_shim.h"
int snake_state(int *out) {
    out[0] = mode; out[1] = direction; out[2] = food; out[3] = score; out[4] = length;
    for (int i = 0; i < length; i++) out[5 + i] = body[(tail + i) % CELLS];
    return 5 + length;
}
