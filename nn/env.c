// Plays many games of Snake at once for training and scoring.
#include <stdlib.h>
#include <string.h>
#include "../sw/games/snake_ai/features.h"
#define W 18
#define H 12
#define CELLS (W * H)
#define STARVE (2 * CELLS)

struct snake { unsigned seed; int length, direction, food, score, idle, over; unsigned char body[CELLS + 1]; };
struct env { int count; struct snake games[]; };

static unsigned draw(struct snake *s) { s->seed ^= s->seed << 13; s->seed ^= s->seed >> 17; s->seed ^= s->seed << 5; return s->seed; }
static void ages(const struct snake *s, unsigned char *age) {
    memset(age, 0, CELLS);
    for (int i = 0; i < s->length; i++) age[s->body[i]] = (unsigned char)(i + 1);
}
static void place(struct snake *s) {
    unsigned char age[CELLS];
    ages(s, age);
    int free = (int)(draw(s) % (unsigned)(CELLS - s->length)), food = 0;
    while (age[food] || free--) food++;
    s->food = food;
}
static void begin(struct snake *s, unsigned seed) {
    memset(s, 0, sizeof *s);
    s->seed = seed; s->length = 3; s->direction = 1;
    for (int i = 0; i < 3; i++) s->body[i] = (unsigned char)(H / 2 * W + 3 + i);
    place(s);
}
static int neighbour(int cell, int d) {
    int x = cell % W + (d == 1) - (d == 3), y = cell / W + (d == 2) - (d == 0);
    return x < 0 || x >= W || y < 0 || y >= H ? -1 : y * W + x;
}
static void move(struct snake *s, int d, int food_too) {
    int to = neighbour(s->body[s->length - 1], d), eats = to == s->food;
    s->direction = d;
    if (to < 0) { s->over = 1; return; }
    if (!eats) { memmove(s->body, s->body + 1, (size_t)--s->length); }
    if (memchr(s->body, to, (size_t)s->length)) { s->over = 1; return; }
    s->body[s->length++] = (unsigned char)to;
    s->idle++;
    if (eats) {
        s->score++; s->idle = 0;
        if (s->length == CELLS) s->over = 3;
        else if (food_too) place(s);
    } else if (s->idle >= STARVE) s->over = 2;
}

static int way(const struct snake *s, int target, unsigned char *first) {
    unsigned char age[CELLS], queue[CELLS]; short far[CELLS]; unsigned char from[CELLS];
    int in = 0, out = 0, head = s->body[s->length - 1];
    ages(s, age);
    memset(far, -1, sizeof far);
    far[head] = 0; queue[in++] = (unsigned char)head;
    while (out < in) {
        int at = queue[out++];
        for (int i = 0; i < 4; i++) {
            int d = (s->direction + i) & 3, to = neighbour(at, d);
            if (to < 0 || far[to] >= 0 || far[at] + 1 < age[to]) continue;
            far[to] = far[at] + 1;
            from[to] = (unsigned char)(at == head ? d : from[at]);
            if (to == target) { if (first) *first = from[to]; return far[to]; }
            queue[in++] = (unsigned char)to;
        }
    }
    return -1;
}
static int room(const struct snake *s) {
    int n = 0;
    unsigned char age[CELLS], queue[CELLS], seen[CELLS] = {0};
    int in = 0, out = 0;
    ages(s, age);
    queue[in++] = s->body[s->length - 1];
    while (out < in) {
        int at = queue[out++];
        for (int d = 0; d < 4; d++) {
            int to = neighbour(at, d);
            if (to >= 0 && !seen[to] && !age[to]) { seen[to] = 1; queue[in++] = (unsigned char)to; n++; }
        }
    }
    return n;
}
static int teacher(const struct snake *s) {
    unsigned char d;
    struct snake v = *s;
    int steps = way(s, s->food, &d), first = d;
    if (steps > 0) {
        while (!v.over && v.score == s->score && way(&v, s->food, &d) > 0) move(&v, d, 0);
        if (v.over == 3 || (!v.over && v.score > s->score && way(&v, v.body[0], 0) > 0)) return first;
    }
    int best = -1, choice = s->direction;
    for (int i = 0; i < 4; i++) {
        if (i == (s->direction ^ 2)) continue;
        v = *s;
        move(&v, i, 0);
        if (v.over == 1) continue;
        int tail = way(&v, v.body[0], 0), value = tail > 0 ? 1000 + tail * 4 + (i == s->direction) : room(&v);
        if (value > best) { best = value; choice = i; }
    }
    return choice;
}
static int simple(const struct snake *s) {
    int best = 9999, choice = s->direction;
    for (int i = 0; i < 4; i++) {
        if (i == (s->direction ^ 2)) continue;
        struct snake v = *s;
        move(&v, i, 0);
        if (v.over == 1) continue;
        int to = v.body[v.length - 1], far = abs(to % W - s->food % W) + abs(to / W - s->food / W);
        if (far < best) { best = far; choice = i; }
    }
    return choice;
}

struct env *env_new(int n, const unsigned *seeds) {
    struct env *e = malloc(sizeof *e + sizeof e->games[0] * (size_t)n);
    e->count = n;
    for (int i = 0; i < n; i++) begin(&e->games[i], seeds[i]);
    return e;
}
void env_free(struct env *e) { free(e); }
void env_look(struct env *e, signed char *inputs, unsigned char *turns) {
    #pragma omp parallel for schedule(dynamic, 16) if (e->count > 64)
    for (int i = 0; i < e->count; i++) {
        unsigned char age[CELLS];
        struct snake *s = &e->games[i];
        if (s->over) { memset(inputs + i * NN_INPUTS, 0, NN_INPUTS); if (turns) turns[i] = 1; continue; }
        ages(s, age);
        nn_features(age, s->body[s->length - 1], s->direction, s->food, s->length, inputs + i * NN_INPUTS);
        if (turns) turns[i] = (unsigned char)((teacher(s) - s->direction + 5) & 3);
    }
}
void env_step(struct env *e, const unsigned char *turns, int again, int *over, int *score) {
    for (int i = 0; i < e->count; i++) {
        struct snake *s = &e->games[i];
        if (!s->over) move(s, (s->direction + turns[i] + 3) & 3, 1);
        over[i] = s->over; score[i] = s->score;
        if (s->over && again) begin(s, draw(s) * 2654435769u | 1);
    }
}
void env_play(int player, int n, const unsigned *seeds, int *over, int *score) {
    #pragma omp parallel for schedule(dynamic, 1)
    for (int i = 0; i < n; i++) {
        struct snake s;
        begin(&s, seeds[i]);
        while (!s.over) move(&s, player == 1 ? simple(&s) : teacher(&s), 1);
        over[i] = s.over; score[i] = s.score;
    }
}
