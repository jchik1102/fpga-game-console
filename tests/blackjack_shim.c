// Builds Blackjack as a PC library for its tests.
#define GAME blackjack
#define start blackjack_entry
#include "../sw/games/blackjack/blackjack.c"
#include "game_shim.h"
int blackjack_state(int *out) {
    int n = 7;
    out[0] = mode; out[1] = chips; out[2] = bet; out[3] = choice; out[4] = result; out[5] = counts[0]; out[6] = counts[1];
    for (int who = 0; who < 2; who++) for (int i = 0; i < counts[who]; i++) out[n++] = hands[who][i];
    return n;
}
void blackjack_chips(int value) { chips = value; }
