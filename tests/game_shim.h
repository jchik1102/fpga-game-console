// Shared code for building a game as a PC library.
#define JOIN2(a, b) a##b
#define JOIN(a, b) JOIN2(a, b)
void clear(unsigned colour);
void rect(int x, int y, int w, int h, unsigned colour);
void text(int x, int y, const char *s, unsigned fore, unsigned back);
void number(int x, int y, unsigned value, int width, unsigned fore, unsigned back);
void sprite(int x, int y, int w, int h, const unsigned char *pixels, unsigned through);

static char test_log[128];
static void keep_log(const char *s) {
    int i = 0;
    for (; s[i] && i < 127; i++) test_log[i] = s[i];
    test_log[i] = 0;
}
char *JOIN(GAME, _log)(void) { return test_log; }
static unsigned test_seed;
static unsigned test_random(void) {
    test_seed ^= test_seed << 13;
    test_seed ^= test_seed >> 17;
    test_seed ^= test_seed << 5;
    return test_seed;
}
extern unsigned char framebuffer[];
static unsigned test_tick;
static unsigned test_ticks(void) { return test_tick; }
static unsigned long test_cycles(void) { return test_tick * 1666666UL; }
static const struct api test_api = {GAME_ABI, clear, rect, text, number, sprite, test_random, keep_log, 0,
                                    framebuffer, test_ticks, test_cycles, 0};
static const struct game *running;

void JOIN(GAME, _start)(unsigned seed) {
    test_seed = seed;
    running = JOIN(GAME, _entry)(&test_api);
    running->init();
}
void JOIN(GAME, _update)(unsigned keys, unsigned pressed) { test_tick++; running->update(keys, pressed); }
