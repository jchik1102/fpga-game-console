// Reference side of the GPU comparison: C model, maze view and kernel packing.
unsigned char game_memory[0x100000 + 64];
#define GAME_MEMORY game_memory
#define LINK_CAPTURE capture_bytes
#include "../sw/kernel/codec.c"
#include "../sw/kernel/gfx.c"
#include "../sw/kernel/load.c"
#include "../sw/kernel/link.c"
volatile u64 *gpu;
#define GPU_HOST
static void gpu_send(volatile unsigned long *g, unsigned long word);
static void gpu_send_texture(volatile unsigned long *g, int number, const unsigned char *texels);
static void gpu_finish(volatile unsigned long *g);
#define start maze_entry
#include "../sw/games/maze/maze.c"
#undef start

void host_word(unsigned long word);
static void gpu_send(volatile unsigned long *g, unsigned long word) { (void)g; host_word(word); }
static void gpu_send_texture(volatile unsigned long *g, int n, const unsigned char *t) { (void)g; (void)n; (void)t; }
static void gpu_finish(volatile unsigned long *g) { (void)g; }

static unsigned char bytes[20000];
static int byte_count;
void capture_bytes(const u8 *data, u32 n) { for (u32 i = 0; i < n; i++) bytes[byte_count++] = data[i]; }

static unsigned rnd = 1;
static unsigned ref_random(void) { rnd ^= rnd << 13; rnd ^= rnd >> 17; rnd ^= rnd << 5; return rnd; }
static volatile unsigned long some_gpu;
static struct api api;

unsigned char *ref_picture(void) { return framebuffer; }
unsigned short *ref_depth(void) { return gpu_depth; }
unsigned char *ref_textures(void) { return &gpu_texture[0][0]; }
unsigned char *ref_bytes(void) { return bytes; }
void ref_start(unsigned seed) {
    rnd = seed;
    gpu_screen = framebuffer;
    link_up = 1;
    api = (struct api){GAME_ABI, clear, rect, text, number, sprite, ref_random, 0, 0, framebuffer, 0, 0, 0};
    os = &api;
    make_textures();
    build((int)(seed % 3));
}
void ref_clear(unsigned top, unsigned bottom) { gpu_clear(top, bottom); gpu_send_clear(0, top, bottom); }
int ref_triangle(const int *n, unsigned style) {
    struct vertex v[3];
    for (int i = 0; i < 3; i++) v[i] = (struct vertex){n[5 * i], n[5 * i + 1], (unsigned)n[5 * i + 2], (unsigned)n[5 * i + 3], (unsigned)n[5 * i + 4]};
    gpu_send_triangle(0, v, style);
    return gpu_triangle(v, style);
}
int ref_maze_view(int new_maze) {
    if (new_maze) build((int)(ref_random() % 3));
    int at;
    do at = (int)(ref_random() % (unsigned)(size * size)); while (wall[at]);
    do {
        px = at % size * ONE + (int)(ref_random() % ONE);
        py = at / size * ONE + (int)(ref_random() % ONE);
    } while (!free_at(px, py));
    angle = (int)(ref_random() & 1023);
    spin = (int)(ref_random() & 1023);
    has_key = 0;
    api.gpu = 0; draw_view();
    api.gpu = &some_gpu; draw_view();
    return triangles;
}
int ref_present(int whole, unsigned first, int *tiles, int *count) {
    sequence = (u8)first;
    byte_count = 0;
    *tiles = present(0, 0, 0, whole);
    int end = byte_count;
    *count = 0;
    if (*tiles || whole) for (end--; end && bytes[end - 1]; end--) ;
    for (int i = 0; i < end; i++) *count += !bytes[i];
    return end;
}
