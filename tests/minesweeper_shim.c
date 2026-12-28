// Builds Minesweeper as a PC library for its tests.
#define GAME minesweeper
#define start minesweeper_entry
#define open open_cells
#include "../sw/games/minesweeper/minesweeper.c"
#include "game_shim.h"
int minesweeper_state(int *out) {
    out[0] = mode; out[1] = level; out[2] = cursor; out[3] = frames; out[4] = flags;
    for (int i = 0; i < w * h; i++) out[5 + i] = mine[i] | open[i] << 1 | flag[i] << 2;
    return 5 + w * h;
}
