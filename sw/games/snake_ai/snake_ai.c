// Snake played by a small neural network.
#include "../common/game.h"
#define init person_init
#define update person_update
#define start person_start
#include "../snake/snake.c"
#undef init
#undef update
#undef start
#include "../common/tensor.h"
#include "features.h"
#include "model.h"

#define STARVE (2 * CELLS)
static int outputs_at, idle, steps, pause, pace, mismatches;

static unsigned cycles(void) {
#ifdef __riscv
    unsigned long v;
    __asm__ volatile("csrr %0, mcycle" : "=r"(v));
    return (unsigned)v;
#else
    return 0;
#endif
}
static char *put(char *to, const char *s) { while (*s) *to++ = *s++; return to; }
static char *put_number(char *to, long v) {
    char digits[20];
    int n = 0;
    if (v < 0) { *to++ = '-'; v = -v; }
    do digits[n++] = (char)('0' + v % 10); while (v /= 10);
    while (n) *to++ = digits[--n];
    return to;
}

static void begin_game(void) {
    char line[60], *to = put(line, "AI seed ");
    unsigned seed = os->random();
    to = put_number(to, (long)seed);
    to = put(to, outputs_at >= 0 ? " accelerator" : " cpu");
    *to = 0;
    os->log(line);
    idle = steps = 0;
    new_game();
    os->text(96, 0, outputs_at >= 0 ? "AI:FPGA" : "AI:CPU", LIME, BLACK);
    wait = 2;
}

static void think(void) {
    static unsigned char age[CELLS];
    static signed char in[NN_INPUTS], out[3], check[3];
    unsigned t0, t1, t2, t3;
    for (int i = 0; i < CELLS; i++) age[i] = 0;
    for (int i = 0; i < length; i++) age[body[(tail + i) % CELLS]] = (unsigned char)(i + 1);
    t0 = cycles();
    nn_features(age, head(), direction, food, length, in);
    t1 = cycles();
    tensor_on_cpu(nn_layers, NN_LAYERS, in, check);
    t2 = t3 = cycles();
    if (outputs_at >= 0) {
        int bad = tensor_run(os, in, NN_INPUTS, outputs_at, out, 3);
        t3 = cycles();
        if (bad || out[0] != check[0] || out[1] != check[1] || out[2] != check[2]) mismatches++;
    } else for (int i = 0; i < 3; i++) out[i] = check[i];
    int turn = out[1] > out[0] ? 1 : 0;
    if (out[2] > out[turn]) turn = 2;
    direction = (direction + turn + 3) & 3;

    char line[100], *to = put(line, "AI step ");
    const long values[9] = {steps++, score, out[0], out[1], out[2], (long)(t1 - t0), (long)(t2 - t1), (long)(t3 - t2), mismatches};
    for (int i = 0; i < 9; i++) { to = put_number(to, values[i]); *to++ = ' '; }
    *to = 0;
    os->log(line);
}

static void init(void) {
    outputs_at = tensor_load(os, nn_layers, NN_LAYERS);
    pace = 2;
    mismatches = 0;
    draw_field();
    os->text(36, 32, "NEURAL NET", LIME, BLACK);
    os->text(36, 44, "PLAYS SNAKE", LIME, BLACK);
    os->text(24, 68, outputs_at >= 0 ? "ON THE FPGA'S" : "ON THE CPU", WHITE, BLACK);
    if (outputs_at >= 0) os->text(24, 80, "ACCELERATOR", WHITE, BLACK);
    os->text(16, 100, "UP/DOWN = SPEED", SILVER, BLACK);
    mode = TITLE;
    pause = 75;
}

static void update(unsigned keys, unsigned pressed) {
    (void)keys;
    if (pressed & KEY_UP && pace > 1) pace--;
    if (pressed & KEY_DOWN && pace < 10) pace++;
    if (mode != PLAYING) {
        if (--pause <= 0 || pressed & KEY_ENTER) begin_game();
        return;
    }
    if (--wait > 0) return;
    int before = score;
    think();
    step();
    idle = score > before ? 0 : idle + 1;
    if (mode == PLAYING && idle >= STARVE) finish(OVER);
    if (mode != PLAYING) pause = 75;
    wait = pace;
}

const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
