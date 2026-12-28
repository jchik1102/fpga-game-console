// C reference of the GPU's arithmetic, also used as the software renderer.
#ifndef GPU_MODEL_H
#define GPU_MODEL_H
#include "../kernel/protocol.h"
#include "recip.h"

struct vertex { int x, y; unsigned q, s, t; };
#define GPU_FLAT 16
#define GPU_TEXTURES 16

static unsigned short gpu_depth[SCREEN_W * SCREEN_H];
static unsigned char gpu_texture[GPU_TEXTURES][256];
static unsigned char *gpu_screen;

struct gpu_plane { long value, gx, gy; };

static void gpu_clear(unsigned top, unsigned bottom) {
    unsigned long *p = (unsigned long *)(void *)gpu_screen, *z = (unsigned long *)(void *)gpu_depth;
    for (int half = 0; half < 2; half++) {
        unsigned long fill = (half ? bottom : top) * 0x1111111111111111UL;
        for (int i = 0; i < SCREEN_W * SCREEN_H / 32; i++) *p++ = fill;
    }
    for (int i = 0; i < SCREEN_W * SCREEN_H / 4; i++) z[i] = 0;
}

static inline long gpu_wrap(long v) { return (long)((unsigned long)v << 30) >> 30; }
static inline unsigned gpu_limit(long v, unsigned max) { v = gpu_wrap(v) >> 12; return v < 0 ? 0 : v > (long)max ? max : (unsigned)v; }

static struct gpu_plane gpu_setup(const struct vertex *v, unsigned a, unsigned b, unsigned c, long area, int px, int py) {
    long d1 = (long)b - (long)a, d2 = (long)c - (long)a;
    long dx1 = v[1].x - v[0].x, dy1 = v[1].y - v[0].y, dx2 = v[2].x - v[0].x, dy2 = v[2].y - v[0].y;
    struct gpu_plane p;
    p.gx = gpu_wrap((d1 * dy2 - d2 * dy1) * 65536 / area);
    p.gy = gpu_wrap((d2 * dx1 - d1 * dx2) * 65536 / area);
    p.value = gpu_wrap((long)a * 4096 + ((p.gx * (16 * px + 8 - v[0].x) + p.gy * (16 * py + 8 - v[0].y)) >> 4));
    return p;
}

static int gpu_triangle(const struct vertex *v, unsigned style) {
    int dx[3], dy[3], row[3], drawn = 0;
    int left = v[0].x, right = left, top = v[0].y, bottom = top;
    for (int i = 0; i < 3; i++) {
        const struct vertex *n = &v[i == 2 ? 0 : i + 1];
        dx[i] = n->x - v[i].x;
        dy[i] = n->y - v[i].y;
        if (v[i].x < left) left = v[i].x;
        if (v[i].x > right) right = v[i].x;
        if (v[i].y < top) top = v[i].y;
        if (v[i].y > bottom) bottom = v[i].y;
    }
    int area = dx[0] * (v[2].y - v[0].y) - dy[0] * (v[2].x - v[0].x);
    left = (left + 7) >> 4; right = (right - 8) >> 4; top = (top + 7) >> 4; bottom = (bottom - 8) >> 4;
    if (left < 0) left = 0;
    if (top < 0) top = 0;
    if (right > SCREEN_W - 1) right = SCREEN_W - 1;
    if (bottom > SCREEN_H - 1) bottom = SCREEN_H - 1;
    if (area <= 0 || left > right || top > bottom) return 0;
    for (int i = 0; i < 3; i++)
        row[i] = dx[i] * (16 * top + 8 - v[i].y) - dy[i] * (16 * left + 8 - v[i].x) - !(dy[i] < 0 || (dy[i] == 0 && dx[i] > 0));
    struct gpu_plane q = gpu_setup(v, v[0].q, v[1].q, v[2].q, area, left, top), s = {0, 0, 0}, t = s;
    if (style < GPU_FLAT) {
        s = gpu_setup(v, v[0].s, v[1].s, v[2].s, area, left, top);
        t = gpu_setup(v, v[0].t, v[1].t, v[2].t, area, left, top);
    }
    for (int y = top; y <= bottom; y++) {
        int e0 = row[0], e1 = row[1], e2 = row[2], inside = 0;
        long qv = q.value, sv = s.value, tv = t.value;
        unsigned short *depth = &gpu_depth[y * SCREEN_W];
        unsigned char *line = &gpu_screen[y * (SCREEN_W / 2)];
        for (int x = left; x <= right; x++) {
            if ((e0 | e1 | e2) >= 0) {
                inside = 1;
                unsigned near = gpu_limit(qv, 65535);
                if (near > depth[x]) {
                    unsigned colour = style & 15;
                    depth[x] = (unsigned short)near;
                    if (style < GPU_FLAT) {
                        unsigned m = near, n = 0;
                        if (!(m & 0xff00)) { m <<= 8; n = 8; }
                        if (!(m & 0xf000)) { m <<= 4; n += 4; }
                        if (!(m & 0xc000)) { m <<= 2; n += 2; }
                        if (!(m & 0x8000)) { m <<= 1; n += 1; }
                        unsigned long r = recip[m >> 6 & 511];
                        unsigned u = (unsigned)(gpu_limit(sv, 0x3ffff) * r >> (27 - n)) & 15;
                        unsigned w = (unsigned)(gpu_limit(tv, 0x3ffff) * r >> (27 - n)) & 15;
                        colour = gpu_texture[style][w << 4 | u];
                    }
                    unsigned char *p = &line[x >> 1];
                    *p = (unsigned char)(x & 1 ? (*p & 0x0f) | colour << 4 : (*p & 0xf0) | colour);
                    drawn++;
                }
            } else if (inside) break;
            e0 -= 16 * dy[0]; e1 -= 16 * dy[1]; e2 -= 16 * dy[2];
            qv += q.gx; sv += s.gx; tv += t.gx;
        }
        row[0] += 16 * dx[0]; row[1] += 16 * dx[1]; row[2] += 16 * dx[2];
        q.value += q.gy; s.value += s.gy; t.value += t.gy;
    }
    return drawn;
}
#endif
