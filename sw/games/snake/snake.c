// Snake.
#include "../common/game.h"

#define W 18
#define H 12
#define LEFT 8
#define TOP 16
#define CELLS (W * H)
#define SLOWEST 8
#define FASTEST 3
#define FOOD_PER_LEVEL 4

enum { TITLE, PLAYING, OVER, WON };
static const struct api *os;
static unsigned char body[CELLS];
static unsigned char used[CELLS];
static int tail, length, food, score, mode, wait, since;
static int direction, turns[2], turn_count;

static const unsigned char apple[64] = {
    0, 0, 0, 0, GREEN, 0, 0, 0,
    0, 0, 0, GREEN, 0, 0, 0, 0,
    0, RED, RED, 0, RED, RED, 0, 0,
    RED, WHITE, RED, RED, RED, RED, RED, 0,
    RED, RED, RED, RED, RED, RED, RED, 0,
    RED, RED, RED, RED, RED, RED, RED, 0,
    0, RED, RED, RED, RED, RED, 0, 0,
    0, 0, RED, 0, RED, 0, 0, 0};

static int cell_x(int cell) { return LEFT + cell % W * 8; }
static int cell_y(int cell) { return TOP + cell / W * 8; }
static int head(void) { return body[(tail + length - 1) % CELLS]; }

static void draw_blank(int cell) { os->rect(cell_x(cell), cell_y(cell), 8, 8, BLACK); }
static void draw_body(int cell, unsigned colour) {
    draw_blank(cell);
    os->rect(cell_x(cell) + 1, cell_y(cell) + 1, 6, 6, colour);
}
static void draw_head(int cell) {
    static const signed char eyes[4][4] = {{2, 2, 5, 2}, {5, 2, 5, 5}, {2, 5, 5, 5}, {2, 2, 2, 5}};
    const signed char *e = eyes[direction];
    os->rect(cell_x(cell), cell_y(cell), 8, 8, YELLOW);
    os->rect(cell_x(cell) + e[0], cell_y(cell) + e[1], 1, 1, BLACK);
    os->rect(cell_x(cell) + e[2], cell_y(cell) + e[3], 1, 1, BLACK);
}
static void draw_score(void) { os->number(56, 0, (unsigned)score, 3, YELLOW, BLACK); }

static void place_food(void) {
    int free = (int)(os->random() % (unsigned)(CELLS - length));
    food = 0;
    while (used[food] || free--) food++;
    draw_blank(food);
    os->sprite(cell_x(food), cell_y(food), 8, 8, apple, 0);
}

static void draw_field(void) {
    os->clear(BLACK);
    os->text(4, 0, "SCORE", WHITE, BLACK);
    os->rect(0, 8, SCREEN_W, SCREEN_H - 8, GREY);
    os->rect(LEFT, TOP, W * 8, H * 8, BLACK);
}

static void new_game(void) {
    draw_field();
    for (int i = 0; i < CELLS; i++) used[i] = 0;
    tail = 0; length = 3; score = 0; direction = 1; turn_count = 0; wait = SLOWEST; since = 0;
    for (int i = 0; i < 3; i++) {
        body[i] = (unsigned char)(H / 2 * W + 3 + i);
        used[body[i]] = 1;
        if (i < 2) draw_body(body[i], GREEN);
    }
    draw_head(head());
    draw_score();
    place_food();
    mode = PLAYING;
}

static void finish(int how) {
    mode = how;
    os->rect(24, 44, 112, 32, NAVY);
    os->text(how == WON ? 52 : 44, 48, how == WON ? "YOU WIN" : "GAME OVER", how == WON ? LIME : RED, NAVY);
    os->text(28, 64, "ENTER = AGAIN", WHITE, NAVY);
}

static void step(void) {
    int from = head(), x = from % W, y = from / W, eats, to;
    if (turn_count) { direction = turns[0]; turns[0] = turns[1]; turn_count--; }
    x += direction == 1 ? 1 : direction == 3 ? -1 : 0;
    y += direction == 2 ? 1 : direction == 0 ? -1 : 0;
    if (x < 0 || x >= W || y < 0 || y >= H) { finish(OVER); return; }
    to = y * W + x;
    eats = to == food;
    if (!eats) {
        int end = body[tail];
        tail = (tail + 1) % CELLS;
        length--;
        used[end] = 0;
        draw_blank(end);
    }
    if (used[to]) { finish(OVER); return; }
    draw_body(from, GREEN);
    body[(tail + length) % CELLS] = (unsigned char)to;
    length++;
    used[to] = 1;
    draw_head(to);
    if (!eats) return;
    score++;
    draw_score();
    if (length == CELLS) finish(WON);
    else place_food();
}

static void init(void) {
    draw_field();
    mode = TITLE;
    os->text(60, 32, "SNAKE", LIME, BLACK);
    os->text(28, 56, "ARROWS = TURN", WHITE, BLACK);
    os->text(28, 72, "ENTER = START", WHITE, BLACK);
}

static void update(unsigned keys, unsigned pressed) {
    static const unsigned char key[4] = {KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT};
    (void)keys;
    if (mode != PLAYING) {
        if (pressed & (KEY_ENTER | KEY_SPACE)) new_game();
        return;
    }
    for (int d = 0; d < 4; d++) {
        int last = turn_count ? turns[turn_count - 1] : direction;
        if (pressed & key[d] && turn_count < 2 && d != last && d != (last ^ 2)) turns[turn_count++] = d;
    }
    since++;
    if (--wait > 0 && !(turn_count && since >= FASTEST)) return;
    step();
    since = 0;
    wait = SLOWEST - score / FOOD_PER_LEVEL;
    if (wait < FASTEST) wait = FASTEST;
}

const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
