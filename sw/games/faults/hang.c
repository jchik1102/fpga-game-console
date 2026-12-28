// Test game that hangs on Enter.
#include "../common/game.h"
static const struct api *os;
static void init(void) { os->clear(NAVY); os->text(8, 8, "ENTER HANGS", WHITE, NAVY); }
static void update(unsigned keys, unsigned pressed) {
    (void)keys;
    if (pressed & KEY_ENTER) __asm__ volatile("li sp, 0\n1: j 1b");
}
const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
