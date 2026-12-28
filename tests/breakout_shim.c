// Builds Breakout as a PC library for its tests.
#define GAME breakout
#define start breakout_entry
#include "../sw/games/breakout/breakout.c"
#include "game_shim.h"
int breakout_state(int *out) {
    const int values[11] = {mode, bat, x, y, dx, dy, speed, score, lives, level, left};
    for (int i = 0; i < 11; i++) out[i] = values[i];
    for (int i = 0; i < ROWS * COLUMNS; i++) out[11 + i] = bricks[i];
    return 11 + ROWS * COLUMNS;
}
