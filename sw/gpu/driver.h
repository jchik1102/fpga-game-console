// Sends clears, triangles and textures to the GPU.
#ifndef GPU_DRIVER_H
#define GPU_DRIVER_H
#include "model.h"

static unsigned gpu_room;

#ifndef GPU_HOST
static void gpu_send(volatile unsigned long *gpu, unsigned long word) {
    while (!gpu_room) gpu_room = gpu[1] >> 8 & 511;
    gpu_room--;
    gpu[2] = word;
}
static void gpu_send_texture(volatile unsigned long *gpu, int number, const unsigned char *texels) {
    for (int i = 0; i < 256; i++) gpu[0x18000 / 8 + number * 256 + i] = texels[i];
}
static void gpu_finish(volatile unsigned long *gpu) { while (gpu[1] & 1) ; }
#endif

static void gpu_send_clear(volatile unsigned long *gpu, unsigned top, unsigned bottom) {
    gpu_send(gpu, 1UL << 60 | bottom << 4 | top);
}
static void gpu_send_triangle(volatile unsigned long *gpu, const struct vertex *v, unsigned style) {
    unsigned long first = 2UL << 60 | (unsigned long)style << 48;
    for (int i = 0; i < 3; i++, first = 0) {
        gpu_send(gpu, first | (unsigned long)v[i].q << 32 | (unsigned long)((unsigned)v[i].y & 0x3fff) << 16 | ((unsigned)v[i].x & 0x3fff));
        gpu_send(gpu, (unsigned long)v[i].t << 32 | v[i].s);
    }
}
#endif
