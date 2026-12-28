// Compares the GPU with the C reference pixel by pixel and packet by packet.
#include "Vtensor_port.h"
#include "Vtensor_port___024root.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
extern "C" {
unsigned char *ref_picture(void); unsigned short *ref_depth(void); unsigned char *ref_textures(void); unsigned char *ref_bytes(void);
void ref_start(unsigned seed); void ref_clear(unsigned top, unsigned bottom); int ref_triangle(const int *n, unsigned style);
int ref_maze_view(int new_maze); int ref_present(int whole, unsigned first, int *tiles, int *count);
void host_word(unsigned long word);
}
static Vtensor_port *dut;
static std::mt19937 rng;
static unsigned long cycles;
static const unsigned long BASE = 0x10100000;
static bool hurry;
static unsigned rnd(unsigned n) { return rng() % n; }
[[noreturn]] static void fail(const char *what, long a = 0, long b = 0, long c = 0) { printf("GPU_SIM_FAIL: %s (%ld, %ld, %ld) at cycle %lu\n", what, a, b, c, cycles); exit(1); }
static void tick() { dut->clk = 0; dut->eval(); dut->clk = 1; dut->eval(); cycles++; }

struct answer { unsigned long data; bool error; };
static answer bus(bool write, unsigned long at, unsigned long data = 0, unsigned mask = 0xff) {
    while (!hurry && rnd(4) == 0) tick();
    unsigned long address = BASE + at;
    dut->req[0] = (unsigned)data; dut->req[1] = (unsigned)(data >> 32);
    dut->req[2] = mask | (unsigned)write << 8 | (unsigned)(address << 9);
    dut->req[3] = (unsigned)(address >> 23); dut->req[4] = (unsigned)(address >> 55);
    dut->req_valid = 1;
    dut->clk = 0; dut->eval();
    for (int i = 0; !dut->req_ready; i++) { if (i > 5) fail("the port holds a request"); tick(); dut->clk = 0; dut->eval(); }
    tick();
    dut->req_valid = 0;
    int late = rnd(3);
    for (int i = 0; !dut->rsp_valid; i++) { if (i > 3) fail("no answer"); tick(); }
    while (late--) { tick(); if (!dut->rsp_valid) fail("the answer was not held"); }
    answer a = {(unsigned long)dut->rsp[0] >> 1 | (unsigned long)dut->rsp[1] << 31 | (unsigned long)dut->rsp[2] << 63, (bool)(dut->rsp[0] & 1)};
    dut->rsp_ready = 1; tick(); dut->rsp_ready = 0;
    return a;
}
static unsigned long load(unsigned long at) { answer a = bus(false, at); if (a.error) fail("error reading", (long)at); return a.data; }
static void store(unsigned long at, unsigned long data, unsigned mask = 0xff) { if (bus(true, at, data, mask).error) fail("error writing", (long)at); }

static unsigned long waits, words, seen_full;
void host_word(unsigned long word) {
    while (!(load(8) >> 8 & 511)) {
        if (!seen_full++) if (!bus(true, 0x10, word).error) fail("a word was accepted into a full queue");
        waits++;
    }
    store(0x10, word);
    words++;
}
static void finish() { for (int i = 0; load(8) & 1; i++) if (i > 400000) fail("drawing does not end"); }

static void compare(const char *what, long scene) {
    finish();
    if (getenv("SHOW")) { int bad = 0, zbad = 0; for (int i = 0; i < 1200; i++) { unsigned long w; memcpy(&w, ref_picture() + 8 * i, 8); unsigned long g = load(0x10000 + 8 * i); for (int x = 0; x < 16; x++) if ((g ^ w) >> 4 * x & 15 && bad++ < 25) printf("%d,%d got %lx want %lx depth %d want %d\n", i % 10 * 16 + x, i / 10, g >> 4 * x & 15, w >> 4 * x & 15, dut->rootp->tensor_port__DOT__core__DOT__raster__DOT__depth__DOT__data[16 * i + x], ref_depth()[16 * i + x]); }
        for (int i = 0; i < 19200; i++) zbad += dut->rootp->tensor_port__DOT__core__DOT__raster__DOT__depth__DOT__data[i] != ref_depth()[i]; printf("scene %ld: %d pixels, %d depths differ\n", scene, bad, zbad); }
    const unsigned char *want = ref_picture();
    for (int i = 0; i < 1200; i++) {
        unsigned long w;
        memcpy(&w, want + 8 * i, 8);
        unsigned long got = load(0x10000 + 8 * i);
        if (got != w) for (int x = 0; x < 16; x++) if ((got ^ w) >> 4 * x & 15) {
            printf("%s: got %lx, expected %lx\n", what, got >> 4 * x & 15, w >> 4 * x & 15);
            fail("pixel differs", scene, i % 10 * 16 + x, i / 10);
        }
    }
    for (int i = 0; i < 19200; i++)
        if (dut->rootp->tensor_port__DOT__core__DOT__raster__DOT__depth__DOT__data[i] != ref_depth()[i]) fail("depth differs", scene, i % 160, i / 160);
}

static long packed_at_once, packets_seen, tiles_seen, quiet;
static void present(long scene) {
    static unsigned sequence;
    bool whole = rnd(6) == 0;
    int tiles, count, size = ref_present(whole, sequence, &tiles, &count), at = 0;
    const unsigned char *want = ref_bytes();
    hurry = !dut->rootp->tensor_port__DOT__drawing;
    store(8, 2 | (whole ? 4 : 0) | (sequence & 255) << 8);
    hurry = false;
    if (rnd(4) == 0 && (load(8) & 2)) if (!bus(true, 8, 2).error) fail("packing twice at once");
    unsigned long status;
    for (int turn = 0;; turn++) {
        if (turn > 100000) fail("packing does not end");
        status = load(8);
        int length = status >> 24 & 255;
        if (length) {
            for (int i = rnd(3) ? 0 : 3000; i > 0; i--) tick();
            for (int i = 0; i < length; i += 8) {
                unsigned long w = load(0x14000 + i);
                for (int b = 0; b < 8 && i + b < length; b++, at++)
                    if (at >= size || (unsigned char)(w >> 8 * b) != want[at]) fail("packet byte differs", scene, at, size);
            }
            store(8, 8);
        } else if (!(status & 2)) break;
    }
    if (at != size) fail("packets too short", scene, at, size);
    if ((long)(status >> 32 & 511) != tiles || (long)(status >> 48 & 255) != count) fail("tile or packet count", scene, tiles, count);
    sequence += count;
    packets_seen += count; tiles_seen += tiles; quiet += tiles == 0;
}

static long at_limits, drawn_kinds[9], empty_kinds[9], drawn_pixels;
static void random_triangle() {
    static int last[15];
    int n[15], kind = rnd(9), edge = 0;
    for (int i = 0; i < 3; i++) {
        int x, y;
        switch (kind) {
        case 0: x = rnd(2560); y = rnd(1920); break;
        case 1: x = rnd(16384) - 8192; y = rnd(16384) - 8192; break;
        case 2: x = i ? n[0] + (int)rnd(48) - 24 : rnd(2560); y = i ? n[1] + (int)rnd(48) - 24 : rnd(1920); break;
        case 3: x = rnd(2560); y = i ? n[1] + (int)rnd(24) - 12 : rnd(1920); break;
        case 4: x = i < 2 ? last[5 * (i * 2)] : rnd(2560); y = i < 2 ? last[5 * (i * 2) + 1] : rnd(1920); edge = i < 2; break;
        case 5: x = 16 * rnd(161); y = 16 * rnd(121); break;
        case 6: x = 16 * rnd(161) + 8; y = i == 1 ? n[1] : 16 * rnd(121) + 8; break;
        case 7: x = i == 2 ? n[0] : rnd(2560); y = i == 2 ? n[1] : rnd(1920); break;
        default: x = rnd(4000) - 800; y = rnd(4000) - 1000;
        }
        n[5 * i] = x < -8192 ? -8192 : x > 8191 ? 8191 : x;
        n[5 * i + 1] = y < -8192 ? -8192 : y > 8191 ? 8191 : y;
        if (edge) memcpy(&n[5 * i + 2], &last[5 * (i * 2) + 2], 12);
        else {
            n[5 * i + 2] = rnd(8) ? 1 + rnd(65535) : rnd(2) ? 65535 : rnd(300);
            n[5 * i + 3] = rnd(4) ? rnd(1 << 18) : rnd(2) ? 0x3ffff : 0;
            n[5 * i + 4] = rnd(1 << 18);
        }
    }
    if (!edge && rnd(6) == 0) {
        bool high = rnd(2);
        for (int i = 0; i < 3; i++) for (int k = 2; k < 5; k++) { int top = k == 2 ? 65535 : 0x3ffff; n[5 * i + k] = high ? top - rnd(30) : (k == 2) + rnd(30); }
        at_limits++;
    }
    int clockwise = (n[5] - n[0]) * (n[11] - n[1]) - (n[6] - n[1]) * (n[10] - n[0]) > 0;
    if (!clockwise && rnd(8)) for (int i = 0; i < 5; i++) { int t = n[i]; n[i] = n[5 + i]; n[5 + i] = t; }
    int pixels = ref_triangle(n, rnd(3) ? rnd(16) : 16 + rnd(16));
    memcpy(last, n, sizeof last);
    (pixels ? drawn_kinds : empty_kinds)[kind]++;
    drawn_pixels += pixels;
}

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    unsigned seed = argc > 1 ? atoi(argv[1]) : 1;
    int scenes = argc > 2 ? atoi(argv[2]) : 100;
    rng.seed(seed);
    dut = new Vtensor_port;
    dut->rst = 1; dut->req_valid = 0; dut->rsp_ready = 0;
    for (int i = 0; i < 4; i++) tick();
    dut->rst = 0; tick();
    if ((unsigned)load(0) != 0x47505531) fail("identity");
    ref_start(seed);
    for (unsigned long at : {0x18ul, 0x40ul, 0x8000ul, 0x12580ul, 0x14100ul, 0x16000ul, 0x20000ul, 0x7fff8ul}) { if (!bus(false, at).error || !bus(true, at).error) fail("wrong address accepted", (long)at); }
    if (!bus(true, 0).error || !bus(false, 0x10).error || !bus(true, 0x10, 0, 0x0f).error || !bus(false, 0x18000).error || !bus(true, 0x14000).error) fail("wrong access accepted");
    long triangles = 0, views = 0;
    for (int scene = 0; scene < scenes; scene++) {
        if (scene % 50 == 0) {
            unsigned char *t = ref_textures();
            for (int i = 0; i < 4096; i++) { if (i >= 768 || scene % 100 == 0) t[i] = rnd(16); store(0x18000 + 8 * i, t[i]); }
        }
        if (scene % 7 == 3) {
            finish();
            for (int k = 0; k < 200; k++) {
                unsigned long data = (unsigned long)rng() << 32 | rng();
                unsigned word = rnd(1200), mask = rnd(2) ? 1 << rnd(8) : rnd(256);
                store(0x10000 + 8 * word, data, mask);
                for (int b = 0; b < 8; b++) if (mask >> b & 1) ref_picture()[8 * word + b] = (unsigned char)(data >> 8 * b);
                if (rnd(4) == 0) {
                    unsigned long w, keep = 0;
                    memcpy(&w, ref_picture() + 8 * word, 8);
                    for (int b = 0; b < 8; b++) if (mask >> b & 1) keep |= 255ul << 8 * b;
                    if (bus(false, 0x10000 + 8 * word, 0, mask).data != (w & keep)) fail("read with a mask");
                }
            }
        }
        if (scene % 11 == 5) {
            int n[15] = {0, 0, 9000, 0, 0, 2559, 0, 9000, 0, 0, 0, 1919, 9000, 0, 0};
            finish();
            for (int k = 0; k < 9; k++) store(0x10, k % 2 ? 0 : k == 0 ? 2ul << 60 | 9000ul << 32 : (unsigned long)n[5 * (k / 2 % 3) + 1] << 16 | n[5 * (k / 2 % 3)] | 9000ul << 32);
            for (int k = rnd(3000); k > 0; k--) tick();
            store(8, 1);
            unsigned long status = load(8);
            if ((status & 3) || (status >> 8 & 511) != 256) fail("not stopped", scene, (long)status);
            ref_clear(rnd(16), rnd(16));
        }
        if (scene % 2) {
            if (rnd(4) || scene % 11 == 5) ref_clear(rnd(16), rnd(16));
            for (int k = 1 + rnd(60); k > 0; k--, triangles++) random_triangle();
        } else { triangles += ref_maze_view(scene % 40 == 0); views++; }
        if (rnd(2)) {
            for (int i = 0; dut->rootp->tensor_port__DOT__drawing; i++) { if (i > 4000000) fail("drawing does not end"); tick(); }
            packed_at_once++;
            present(scene);
        }
        compare(scene % 2 ? "random triangles" : "maze view", scene);
        present(scene);
        if (rnd(4) == 0) present(scene);
    }
    for (int k = 0; k < 9; k++) if (scenes >= 100 && (k != 7) && !drawn_kinds[k]) fail("a kind of triangle was never drawn", k);
    printf("seed %u: %d scenes (%ld maze views), %ld triangles, %ld pixels drawn by random ones; every pixel and depth equal\n", seed, scenes, views, triangles, drawn_pixels);
    printf("  drawn/empty by kind:");
    for (int k = 0; k < 9; k++) printf(" %ld/%ld", drawn_kinds[k], empty_kinds[k]);
    printf(", %ld at a limit\n  %ld packets with %ld tiles equal to the kernel's, %ld times nothing to send; full queue met %lu times; packed at once %ld times; %lu cycles\nGPU_SIM_PASS\n", at_limits, packets_seen, tiles_seen, quiet, seen_full, packed_at_once, cycles);
    return 0;
}
