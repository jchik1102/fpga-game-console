// Tetris.
#include "../common/game.h"

#define W 10
#define H 20
#define CELL 6
#define LEFT 50
#define NONE 7
#define GHOST 8
#define REPEAT_FIRST 5
#define LOCK_FRAMES 15
#define LOCK_MOVES 10

enum { TITLE, PLAYING, PAUSED, OVER };
static const struct api *os;
static int mode, piece, turn, px, py, next, score, lines, fall, lock, moves, held_for;
static unsigned char board[W * H], shown[W * H], bag[7];
static int bag_left;

static const unsigned short shapes[7][4] = {
    {0x00f0, 0x4444, 0x0f00, 0x2222},
    {0x0071, 0x0226, 0x0470, 0x0322},
    {0x0074, 0x0622, 0x0170, 0x0223},
    {0x0066, 0x0066, 0x0066, 0x0066},
    {0x0036, 0x0462, 0x0360, 0x0231},
    {0x0072, 0x0262, 0x0270, 0x0232},
    {0x0063, 0x0264, 0x0630, 0x0132}};
static const unsigned char colours[9] = {BLUE, LILAC, ORANGE, YELLOW, LIME, PINK, RED, BLACK, GREY};

static int fits(int t, int x, int y) {
    for (int i = 0; i < 16; i++) {
        if (!(shapes[piece][t] >> i & 1)) continue;
        int cx = x + i % 4, cy = y + i / 4;
        if (cx < 0 || cx >= W || cy < 0 || cy >= H || board[cy * W + cx] != NONE) return 0;
    }
    return 1;
}

static void draw_cell(int x, int y, unsigned kind) {
    if (kind == GHOST) {
        os->rect(x, y, CELL, CELL, BLACK);
        os->rect(x + 2, y + 2, 2, 2, GREY);
    } else {
        os->rect(x, y, CELL, CELL, BLACK);
        os->rect(x, y, CELL - 1, CELL - 1, colours[kind]);
    }
}

static void draw_board(void) {
    static unsigned char want[W * H];
    for (int i = 0; i < W * H; i++) want[i] = board[i];
    if (mode != OVER) {
        int ghost = py;
        while (fits(turn, px, ghost + 1)) ghost++;
        for (int pass = 0; pass < 2; pass++)
            for (int i = 0; i < 16; i++) {
                int x = px + i % 4, y = (pass ? py : ghost) + i / 4;
                if (shapes[piece][turn] >> i & 1) want[y * W + x] = (unsigned char)(pass ? piece : GHOST);
            }
    }
    for (int i = 0; i < W * H; i++)
        if (want[i] != shown[i]) {
            shown[i] = want[i];
            draw_cell(LEFT + i % W * CELL, i / W * CELL, want[i]);
        }
}

static void draw_side(void) {
    os->number(0, 16, (unsigned)score, 6, YELLOW, NAVY);
    os->number(0, 48, (unsigned)lines, 6, YELLOW, NAVY);
    os->number(0, 80, (unsigned)(lines / 10 + 1), 6, YELLOW, NAVY);
    os->rect(120, 16, 28, 16, BLACK);
    for (int i = 0; i < 16; i++)
        if (shapes[next][0] >> i & 1) draw_cell(122 + i % 4 * CELL, 18 + i / 4 * CELL, (unsigned)next);
}

static int draw_from_bag(void) {
    if (bag_left == 0) while (bag_left < 7) { bag[bag_left] = (unsigned char)bag_left; bag_left++; }
    int i = (int)(os->random() % (unsigned)bag_left), kind = bag[i];
    bag[i] = bag[--bag_left];
    return kind;
}

static int pace(void) {
    static const unsigned char frames[12] = {24, 20, 16, 13, 10, 8, 6, 5, 4, 3, 2, 1};
    int level = lines / 10;
    return frames[level > 11 ? 11 : level];
}

static void new_piece(void) {
    piece = next;
    next = draw_from_bag();
    turn = 0; px = 3; py = 0;
    fall = pace();
    lock = moves = 0;
    if (fits(turn, px, py)) return;
    mode = OVER;
    draw_board();
    os->rect(LEFT, 42, W * CELL, 36, NAVY);
    os->text(LEFT + 14, 46, "GAME", RED, NAVY);
    os->text(LEFT + 14, 56, "OVER", RED, NAVY);
    os->text(LEFT + 10, 68, "ENTER", WHITE, NAVY);
}

static void settle(void) {
    static const unsigned short points[5] = {0, 100, 300, 500, 800};
    int to = H - 1, cleared = 0;
    for (int i = 0; i < 16; i++)
        if (shapes[piece][turn] >> i & 1) board[(py + i / 4) * W + px + i % 4] = (unsigned char)piece;
    for (int from = H - 1; from >= 0; from--) {
        int full = 1;
        for (int x = 0; x < W; x++) full &= board[from * W + x] != NONE;
        if (full) { cleared++; continue; }
        for (int x = 0; x < W; x++) board[to * W + x] = board[from * W + x];
        to--;
    }
    while (to >= 0) { for (int x = 0; x < W; x++) board[to * W + x] = NONE; to--; }
    score += points[cleared] * (lines / 10 + 1);
    if (score > 999999) score = 999999;
    lines += cleared;
    new_piece();
    draw_side();
}

static void new_game(void) {
    os->clear(NAVY);
    os->text(4, 6, "SCORE", WHITE, NAVY);
    os->text(4, 38, "LINES", WHITE, NAVY);
    os->text(4, 70, "LEVEL", WHITE, NAVY);
    os->text(118, 6, "NEXT", WHITE, NAVY);
    os->rect(LEFT - 1, 0, W * CELL + 2, SCREEN_H, GREY);
    os->rect(LEFT, 0, W * CELL, SCREEN_H, BLACK);
    for (int i = 0; i < W * H; i++) board[i] = shown[i] = NONE;
    score = lines = bag_left = held_for = 0;
    next = draw_from_bag();
    mode = PLAYING;
    new_piece();
    draw_side();
}

static int try(int t, int x, int y) {
    if (!fits(t, x, y)) return 0;
    turn = t; px = x; py = y;
    if (lock && moves < LOCK_MOVES) { lock = 0; moves++; }
    return 1;
}

static void init(void) {
    mode = TITLE;
    os->clear(NAVY);
    os->text(56, 16, "TETRIS", YELLOW, NAVY);
    os->text(20, 40, "UP     TURN", WHITE, NAVY);
    os->text(20, 52, "SPACE  DROP", WHITE, NAVY);
    os->text(20, 64, "ENTER  PAUSE", WHITE, NAVY);
    os->text(20, 92, "ENTER = START", LIME, NAVY);
}

static void update(unsigned keys, unsigned pressed) {
    if (mode == TITLE || mode == OVER) {
        if (pressed & KEY_ENTER) new_game();
        return;
    }
    if (pressed & KEY_ENTER) {
        mode = mode == PAUSED ? PLAYING : PAUSED;
        os->text(116, 104, mode == PAUSED ? "PAUSE" : "     ", LIME, NAVY);
    }
    if (mode == PAUSED) return;

    unsigned sideways = keys & (KEY_LEFT | KEY_RIGHT);
    int step = keys & KEY_LEFT ? -1 : 1;
    if (pressed & (KEY_LEFT | KEY_RIGHT)) {
        held_for = 0;
        try(turn, px + (pressed & KEY_LEFT ? -1 : 1), py);
    } else if (sideways == KEY_LEFT || sideways == KEY_RIGHT) {
        if (++held_for >= REPEAT_FIRST) try(turn, px + step, py);
    }
    if (pressed & KEY_UP) {
        static const signed char shift[6][2] = {{0, 0}, {-1, 0}, {1, 0}, {0, -1}, {-2, 0}, {2, 0}};
        for (int i = 0; i < 6; i++) if (try((turn + 1) & 3, px + shift[i][0], py + shift[i][1])) break;
    }
    if (pressed & KEY_SPACE) {
        while (fits(turn, px, py + 1)) py++;
        settle();
    } else if (!fits(turn, px, py + 1)) {
        if (++lock >= LOCK_FRAMES) settle();
    } else if (--fall <= 0 || keys & KEY_DOWN) {
        py++;
        fall = pace();
        lock = 0;
    }
    if (mode == PLAYING) draw_board();
}

const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
