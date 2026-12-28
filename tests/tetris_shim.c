// Builds Tetris as a PC library for its tests.
#define GAME tetris
#define start tetris_entry
#include "../sw/games/tetris/tetris.c"
#include "game_shim.h"
int tetris_state(int *out) {
    const int values[8] = {mode, piece, turn, px, py, next, score, lines};
    for (int i = 0; i < 8; i++) out[i] = values[i];
    for (int i = 0; i < W * H; i++) out[8 + i] = board[i];
    return 8 + W * H;
}
void tetris_lines(int value) { lines = value; }
void tetris_board(const int *cells) { for (int i = 0; i < W * H; i++) board[i] = (unsigned char)cells[i]; }
