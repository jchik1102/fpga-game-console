// Builds the maze as a PC library for its tests.
#define GAME maze
#define start maze_entry
#include "../sw/games/maze/maze.c"
#include "game_shim.h"
int maze_state(int *out) {
    const int head[9] = {mode, level, size, px, py, angle, key, door, has_key};
    for (int i = 0; i < 9; i++) out[i] = head[i];
    for (int i = 0; i < size * size; i++) out[9 + i] = wall[i];
    return 9 + size * size;
}
int maze_view(int x, int y, int a) { px = x; py = y; angle = a & 1023; draw_view(); return triangles; }
int maze_pixels(void) { return pixels; }
void maze_spin(int a) { spin = a; }
void maze_skip(unsigned n) { test_tick += n; }
