// Test game that crashes on Enter.
#include "../common/game.h"
static const struct api *os;
static void init(void) { os->clear(BROWN); os->text(8, 8, "ENTER CRASHES", WHITE, BROWN); }
static void update(unsigned keys, unsigned pressed) {
    static unsigned *volatile nowhere = (unsigned *)8;
    (void)keys;
    if (pressed & KEY_ENTER) *nowhere = 1;
}
const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
