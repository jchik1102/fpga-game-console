// Benchmark of the maze's drawing in software and on the GPU.
#define MAZE_BENCH
#include "maze.c"

#ifndef VIEWS
#define VIEWS 200
#define WALK 300
#endif
static unsigned long buffer[SCREEN_W * SCREEN_H / 16], soft_sum, soft_most, hard_sum, hard_most, sum_triangles, sum_pixels, check;
static unsigned view, equal, seed, walk, first_tick, turning;
static unsigned long walk_sum, walk_most;
static struct api without;
static const struct api *with;

static unsigned bench_random(void) { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return seed; }

static char *decimal(char *out, const char *name, unsigned long v) {
    char digits[20];
    int n = 0;
    while (*name) *out++ = *name++;
    do digits[n++] = (char)('0' + v % 10); while (v /= 10);
    while (n) *out++ = digits[--n];
    return out;
}

static void bench_init(void) {
    with = os;
    without = *os;
    without.gpu = 0;
    without.random = bench_random;
    seed = 20261227;
    view = equal = walk = turning = 0;
    walk_sum = walk_most = 0;
    soft_sum = soft_most = hard_sum = hard_most = sum_triangles = sum_pixels = check = 0;
    gpu_screen = with->gpu ? (unsigned char *)buffer : with->screen;
    make_textures();
    if (with->gpu) for (int i = 0; i < 3; i++) gpu_send_texture(with->gpu, i, gpu_texture[i]);
}

static void bench_walk(void) {
    unsigned long start = with->cycles();
    if (walk == 0) {
        os = &without;
        seed = 7;
        build(2);
        os = with;
        gpu_screen = with->screen;
        first_tick = with->ticks();
    }
    int x = px, y = py;
    if (!turning) { move(KEY_UP); move(KEY_UP); if (px == x && py == y) turning = 9; }
    else { move(KEY_RIGHT); move(KEY_RIGHT); turning--; }
    has_key = 0;
    draw_view();
    if (with->gpu) gpu_finish(with->gpu);
    unsigned long took = with->cycles() - start;
    walk_sum += took;
    if (took > walk_most) walk_most = took;
    if (++walk == WALK) {
        char line[100], *p = decimal(line, "WALK ", WALK);
        p = decimal(p, " ticks ", with->ticks() - first_tick);
        p = decimal(p, " draw ", walk_sum / WALK); p = decimal(p, " most ", walk_most);
        *p = 0;
        with->log(line);
    }
}

static void bench_update(unsigned keys, unsigned pressed) {
    (void)keys; (void)pressed;
    if (view == VIEWS) { if (walk < WALK) bench_walk(); return; }
    os = &without;
    if (view % 20 == 0) build((int)(view / 20 % 3));
    int at;
    do at = (int)(bench_random() % (unsigned)(size * size)); while (wall[at]);
    px = at % size * ONE + RADIUS + (int)(bench_random() % (ONE - 2 * RADIUS));
    py = at / size * ONE + RADIUS + (int)(bench_random() % (ONE - 2 * RADIUS));
    angle = (int)(bench_random() & 1023);
    spin = (int)(bench_random() & 1023);
    unsigned long start = with->cycles();
    draw_view();
    unsigned long took = with->cycles() - start;
    soft_sum += took;
    if (took > soft_most) soft_most = took;
    sum_triangles += (unsigned long)triangles;
    sum_pixels += (unsigned long)pixels;
    const unsigned long *a = (const unsigned long *)(const void *)gpu_screen;
    for (int i = 0; i < SCREEN_W * SCREEN_H / 16; i++) check = (check ^ a[i]) * 0x100000001b3UL;
    if (with->gpu) {
        os = with;
        start = with->cycles();
        draw_view();
        gpu_finish(with->gpu);
        took = with->cycles() - start;
        hard_sum += took;
        if (took > hard_most) hard_most = took;
        const volatile unsigned long *b = (const volatile unsigned long *)(const void *)with->screen;
        int same = 1;
        for (int i = 0; i < SCREEN_W * SCREEN_H / 16; i++) same &= a[i] == b[i];
        equal += (unsigned)same;
    }
    view++;
    if (view == VIEWS) {
        char line[128], *p = decimal(line, "BENCH ", view);
        p = decimal(p, " soft ", soft_sum / view); p = decimal(p, " most ", soft_most);
        p = decimal(p, " gpu ", hard_sum / view); p = decimal(p, " most ", hard_most);
        p = decimal(p, " equal ", equal); p = decimal(p, " tri ", sum_triangles); p = decimal(p, " check ", check & 0xffffffff);
        *p = 0;
        with->log(line);
    }
}

__attribute__((section(".text.start"))) const struct game *start(const struct api *api) {
    static const struct game game = {bench_init, bench_update};
    os = api;
    return &game;
}
