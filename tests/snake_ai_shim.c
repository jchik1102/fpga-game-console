// Builds the self-playing Snake as a PC library for its tests.
#define GAME snake_ai
#include "../sw/games/snake_ai/snake_ai.c"
#define snake_ai_entry start
#include "game_shim.h"
int snake_ai_state(int *out) {
    out[0] = mode; out[1] = direction; out[2] = food; out[3] = score; out[4] = length;
    for (int i = 0; i < length; i++) out[5 + i] = body[(tail + i) % CELLS];
    return 5 + length;
}
int ai_requantize(int value, unsigned multiplier, unsigned shift, unsigned relu) { return tensor_requantize(value, multiplier, shift, relu); }
void ai_network(const signed char *in, signed char *out) { tensor_on_cpu(nn_layers, NN_LAYERS, in, out); }
