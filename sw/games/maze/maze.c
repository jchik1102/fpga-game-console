// A first-person 3D maze with three levels.
#include "../common/game.h"
#include "../../gpu/model.h"
#include "../../gpu/driver.h"
#include "sine.h"

#define LARGEST 17
#define ONE 4096
#define RADIUS 1024
#define TURN 14
#define SPEED 256
#define KEY_COLOUR YELLOW

enum { TITLE, PLAYING, WON };
static const struct api *os;
static const int sizes[3] = {9, 13, 17};
static unsigned char wall[LARGEST * LARGEST];
static int size, level, mode, px, py, angle, key, door, has_key;
static const int step_x[4] = {1, 0, -1, 0}, step_y[4] = {0, 1, 0, -1};

static int wave(int a) {
    a &= 1023;
    int half = a & 511, v = sine[half > 256 ? 512 - half : half];
    return a & 512 ? -v : v;
}

static int farthest(int from) {
    static short queue[LARGEST * LARGEST];
    static unsigned char seen[LARGEST * LARGEST];
    int head = 0, tail = 0;
    for (int i = 0; i < size * size; i++) seen[i] = wall[i];
    queue[tail++] = (short)from;
    seen[from] = 1;
    while (head < tail) {
        from = queue[head++];
        for (int d = 0; d < 4; d++) {
            int to = from + step_x[d] + step_y[d] * size;
            if (!seen[to]) { seen[to] = 1; queue[tail++] = (short)to; }
        }
    }
    return from;
}

static void build(int new_level) {
    static short path[LARGEST * LARGEST / 4 + 1];
    int depth = 1, at;
    level = new_level;
    size = sizes[level];
    for (int i = 0; i < size * size; i++) wall[i] = 1;
    path[0] = (short)(size + 1);
    wall[size + 1] = 0;
    while (depth) {
        int ways[4], n = 0;
        at = path[depth - 1];
        for (int d = 0; d < 4; d++) {
            int x = at % size + 2 * step_x[d], y = at / size + 2 * step_y[d];
            if (x > 0 && y > 0 && x < size && y < size && wall[y * size + x]) ways[n++] = d;
        }
        if (!n) { depth--; continue; }
        int d = ways[os->random() % (unsigned)n], one = step_x[d] + step_y[d] * size;
        wall[at + one] = wall[at + 2 * one] = 0;
        path[depth++] = (short)(at + 2 * one);
    }
    key = farthest(size + 1);
    door = 0;
    int from = farthest(key);
    for (int d = 0; d < 4 && !door; d++) {
        int x = from % size + step_x[d], y = from / size + step_y[d];
        if (x == 0 || y == 0 || x == size - 1 || y == size - 1) door = y * size + x;
    }
    if (!door) door = size;
    px = py = ONE + ONE / 2;
    angle = wall[size + 2] ? 256 : 0;
    has_key = 0;
}

static int solid(int x, int y) {
    int block = (y >> 12) * size + (x >> 12);
    return wall[block] && !(has_key && block == door);
}
static int free_at(int x, int y) {
    return !solid(x - RADIUS, y - RADIUS) && !solid(x + RADIUS, y - RADIUS) && !solid(x - RADIUS, y + RADIUS) && !solid(x + RADIUS, y + RADIUS);
}

static void move(unsigned keys) {
    int turn = !!(keys & KEY_RIGHT) - !!(keys & KEY_LEFT), walk = !!(keys & KEY_UP) - !!(keys & KEY_DOWN);
    angle = (angle + TURN * turn) & 1023;
    int x = px + walk * SPEED * wave(angle + 256) / 16384, y = py + walk * SPEED * wave(angle) / 16384;
    if (free_at(x, py)) px = x;
    if (free_at(px, y)) py = y;
    int block = (py >> 12) * size + (px >> 12), in_door = block == door;
    if (block == key) has_key = 1;
    for (int d = 0; d < 4 && has_key; d++)
        if (((py + step_y[d] * (RADIUS + SPEED)) >> 12) * size + ((px + step_x[d] * (RADIUS + SPEED)) >> 12) == door) in_door = 1;
    if (!has_key || !in_door) return;
    if (level == 2) mode = WON;
    else build(level + 1);
}

#define NEAR 512
#define FOCAL 1280
enum { STONE_LIGHT, STONE_DARK, DOOR };
static unsigned char known[LARGEST * LARGEST];
static int map_on, spin, triangles, pixels;

static void make_textures(void) {
    for (int y = 0; y < 16; y++)
        for (int x = 0; x < 16; x++) {
            int joint = (y & 7) == 7 || (x == (y & 8 ? 3 : 11));
            gpu_texture[STONE_LIGHT][y * 16 + x] = joint ? GREY : SILVER;
            gpu_texture[STONE_DARK][y * 16 + x] = joint ? NAVY : LILAC;
            gpu_texture[DOOR][y * 16 + x] = x == 0 || x == 15 || y == 0 ? BROWN : x == 12 && (y == 8 || y == 9) ? YELLOW : (x & 3) == 3 ? BROWN : ORANGE;
        }
}

static void draw_triangle(const struct vertex *a, const struct vertex *b, const struct vertex *c, unsigned style) {
    struct vertex v[3] = {*a, *b, *c};
    triangles++;
    if (os->gpu) gpu_send_triangle(os->gpu, v, style);
    else pixels += gpu_triangle(v, style);
}

struct view { int across, away, u; };
static struct view see(int x, int y, int u) {
    int c = wave(angle + 256), s = wave(angle);
    x -= px; y -= py;
    return (struct view){(y * c - x * s) >> 14, (x * c + y * s) >> 14, u};
}
static struct view between(struct view a, struct view b, long part, long all) {
    return (struct view){a.across + (int)((b.across - a.across) * part / all), a.away + (int)((b.away - a.away) * part / all),
                         a.u + (int)((b.u - a.u) * part / all)};
}

static void draw_wall(struct view a, struct view b, unsigned style) {
    if (a.away < NEAR && b.away < NEAR) return;
    if (a.away < NEAR) { a = between(a, b, NEAR - a.away, b.away - a.away); a.away = NEAR; }
    if (b.away < NEAR) { b = between(b, a, NEAR - b.away, a.away - b.away); b.away = NEAR; }
    int la = a.across + a.away, lb = b.across + b.away, ra = a.away - a.across, rb = b.away - b.across;
    if ((la < 0 && lb < 0) || (ra < 0 && rb < 0)) return;
    if (la < 0) a = between(a, b, -la, lb - la);
    if (rb < 0) b = between(b, a, -rb, ra - rb);
    if (a.away < NEAR || b.away < NEAR) return;
    struct vertex v[4];
    for (int i = 0; i < 2; i++) {
        struct view p = i ? b : a;
        int half = FOCAL * (ONE / 2) / p.away;
        unsigned q = 65535u * NEAR / (unsigned)p.away;
        v[i] = (struct vertex){1280 + FOCAL * p.across / p.away, 960 - half, q, (unsigned)((unsigned long)q * (unsigned)p.u >> 12), 0};
        v[3 - i] = v[i];
        v[3 - i].y = 960 + half;
        v[3 - i].t = q - q / 256;
    }
    if (v[0].x >= v[1].x) return;
    draw_triangle(&v[0], &v[1], &v[2], style);
    draw_triangle(&v[0], &v[2], &v[3], style);
}

static void draw_key(void) {
    struct vertex v[6];
    int x = key % size * ONE + ONE / 2, y = key / size * ONE + ONE / 2;
    for (int i = 0; i < 6; i++) {
        int a = spin + 256 * i, ring = i < 4;
        struct view p = see(x + (ring ? wave(a + 256) >> 5 : 0), y + (ring ? wave(a) >> 5 : 0), 0);
        if (p.away < NEAR || p.across > 2 * p.away || -p.across > 2 * p.away) return;
        v[i] = (struct vertex){1280 + FOCAL * p.across / p.away, 960 + (i == 4 ? -700 : i == 5 ? 700 : 0) * FOCAL / p.away,
                               65535u * NEAR / (unsigned)p.away, 0, 0};
    }
    for (int i = 0; i < 4; i++) {
        draw_triangle(&v[i], &v[4], &v[(i + 1) & 3], GPU_FLAT + (i & 1 ? KEY_COLOUR : ORANGE));
        draw_triangle(&v[i], &v[(i + 1) & 3], &v[5], GPU_FLAT + (i & 1 ? ORANGE : WHITE));
    }
}

static void draw_view(void) {
    static short queue[LARGEST * LARGEST];
    static unsigned char seen[LARGEST * LARGEST];
    int head = 0, tail = 0, bx = px >> 12, by = py >> 12, key_seen = 0;
    triangles = pixels = 0;
    if (os->gpu) gpu_send_clear(os->gpu, NAVY, BROWN);
    else gpu_clear(NAVY, BROWN);
    for (int i = 0; i < size * size; i++) seen[i] = 0;
    queue[tail++] = (short)(by * size + bx);
    seen[queue[0]] = 1;
    while (head < tail) {
        int at = queue[head++], x = at % size, y = at / size;
        known[at] = 1;
        key_seen |= at == key;
        for (int d = 0; d < 4; d++) {
            if ((d == 0 && x < bx) || (d == 1 && y < by) || (d == 2 && x > bx) || (d == 3 && y > by)) continue;
            int to = at + step_x[d] + step_y[d] * size;
            if (wall[to]) {
                int ax = x + (d == 0 || d == 1), ay = y + (d == 1 || d == 2), cx = x + (d == 0 || d == 3), cy = y + (d == 0 || d == 1);
                known[to] = 1;
                draw_wall(see(ax * ONE, ay * ONE, 0), see(cx * ONE, cy * ONE, 4080), to == door ? DOOR : d & 1 ? STONE_LIGHT : STONE_DARK);
            } else if (!seen[to]) {
                struct view p = see((to % size) * ONE + ONE / 2, (to / size) * ONE + ONE / 2, 0);
                int side = p.across < 0 ? -p.across : p.across;
                seen[to] = 1;
                if (p.away > -ONE && side < p.away + 6000) queue[tail++] = (short)to;
            }
        }
    }
    if (key_seen && !has_key) draw_key();
}

static void draw_map(void) {
    int left = SCREEN_W - 4 - 3 * size, top = 4;
    os->rect(left - 1, top - 1, 3 * size + 2, 3 * size + 2, BLACK);
    for (int i = 0; i < size * size; i++)
        if (known[i]) os->rect(left + i % size * 3, top + i / size * 3, 3, 3, i == door ? ORANGE : wall[i] ? GREY : i == key && !has_key ? YELLOW : NAVY);
    os->rect(left + (px >> 12) * 3, top + (py >> 12) * 3, 3, 3, RED);
}

static void forget(void) { for (int i = 0; i < LARGEST * LARGEST; i++) known[i] = 0; }

static void draw(void) {
    draw_view();
    if (os->gpu) gpu_finish(os->gpu);
    if (map_on) draw_map();
    os->text(4, 108, has_key ? "FIND THE DOOR" : "FIND THE KEY", WHITE, BLACK);
}

static unsigned last_tick;

static void draw_title(void) {
    os->clear(NAVY);
    os->text(52, 20, "3D MAZE", YELLOW, NAVY);
    os->text(4, 44, "FIND THE KEY,", WHITE, NAVY);
    os->text(4, 54, "THEN THE DOOR", WHITE, NAVY);
    os->text(4, 74, "ARROWS = WALK", SILVER, NAVY);
    os->text(4, 84, "SPACE  = MAP", SILVER, NAVY);
    os->text(4, 94, "ENTER  = START", SILVER, NAVY);
}

static void init(void) {
    gpu_screen = os->screen;
    make_textures();
    if (os->gpu) for (int i = 0; i < 3; i++) gpu_send_texture(os->gpu, i, gpu_texture[i]);
    mode = TITLE;
    map_on = 0;
    draw_title();
}

static void update(unsigned keys, unsigned pressed) {
    unsigned now = os->ticks(), passed = now - last_tick;
    last_tick = now;
    if (mode != PLAYING) {
        if (!(pressed & KEY_ENTER)) return;
        forget();
        build(0);
        mode = PLAYING;
        draw();
        return;
    }
    if (pressed & KEY_SPACE) map_on = !map_on;
    if (passed > 8) passed = 8;
    int old = level;
    for (unsigned i = 0; i < passed && mode == PLAYING; i++) { move(keys | pressed); spin = (spin + 12) & 1023; pressed = 0; }
    if (mode == WON) {
        os->rect(24, 44, 112, 32, NAVY);
        os->text(28, 48, "YOU ESCAPED!", LIME, NAVY);
        os->text(28, 64, "ENTER = AGAIN", WHITE, NAVY);
        return;
    }
    if (level != old) forget();
    draw();
}

#ifndef MAZE_BENCH
__attribute__((section(".text.start"))) const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
#else
static void (*const unused[])(void) __attribute__((unused)) = {init, (void (*)(void))update};
#endif
