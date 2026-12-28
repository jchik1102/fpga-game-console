// Minesweeper.
#include "../common/game.h"

#define MAX_W 18
#define MAX_H 13
#define TOP 12
#define REPEAT_FIRST 8
#define REPEAT_NEXT 3

enum { TITLE, READY, PLAYING, LOST, WON };
static const struct { unsigned char w, h, mines; const char *name; } levels[3] = {
    {9, 9, 10, "EASY"}, {14, 12, 25, "MEDIUM"}, {18, 13, 40, "HARD"}};
static const struct api *os;
static int mode, level, w, h, mines, flags, opened, cursor, frames, held_for;
static unsigned char mine[MAX_W * MAX_H], open[MAX_W * MAX_H], flag[MAX_W * MAX_H];

static int cell_x(int cell) { return (SCREEN_W - 8 * w) / 2 + cell % w * 8; }
static int cell_y(int cell) { return TOP + (SCREEN_H - TOP - 8 * h) / 2 + cell / w * 8; }

static int around(int cell, int *out) {
    int n = 0, x = cell % w, y = cell / w;
    for (int dy = -1; dy <= 1; dy++)
        for (int dx = -1; dx <= 1; dx++)
            if ((dx || dy) && x + dx >= 0 && x + dx < w && y + dy >= 0 && y + dy < h) out[n++] = (y + dy) * w + x + dx;
    return n;
}

static int count(const unsigned char *what, int cell) {
    int near[8], total = 0;
    for (int i = around(cell, near) - 1; i >= 0; i--) total += what[near[i]];
    return total;
}

static void draw_cell(int cell) {
    static const unsigned char colours[9] = {BLACK, BLUE, LIME, RED, PINK, ORANGE, YELLOW, WHITE, SILVER};
    int x = cell_x(cell), y = cell_y(cell), over = mode == LOST || mode == WON;
    if (open[cell]) {
        int n = count(mine, cell);
        os->rect(x, y, 8, 8, mine[cell] ? RED : BLACK);
        if (n && !mine[cell]) {
            char digit[2] = {(char)('0' + n), 0};
            os->text(x, y, digit, colours[n], BLACK);
        }
    } else {
        os->rect(x, y, 8, 8, GREY);
        os->rect(x, y, 7, 7, LILAC);
    }
    if (mine[cell] && over && !flag[cell]) {
        os->rect(x + 2, y + 1, 3, 5, BLACK);
        os->rect(x + 1, y + 2, 5, 3, BLACK);
    }
    if (flag[cell]) {
        os->rect(x + 2, y + 1, 1, 5, WHITE);
        os->rect(x + 3, y + 1, 3, 3, over && !mine[cell] ? BLACK : RED);
    }
    if (cell == cursor && !over) {
        os->rect(x, y, 8, 1, YELLOW);
        os->rect(x, y + 7, 8, 1, YELLOW);
        os->rect(x, y, 1, 8, YELLOW);
        os->rect(x + 7, y, 1, 8, YELLOW);
    }
}

static void draw_all(void) { for (int i = 0; i < w * h; i++) draw_cell(i); }

static void draw_counts(void) {
    int left = mines - flags;
    os->text(4, 0, "MINES", WHITE, NAVY);
    os->number(48, 0, (unsigned)(left < 0 ? 0 : left), 2, YELLOW, NAVY);
    os->text(92, 0, "TIME", WHITE, NAVY);
    os->number(128, 0, (unsigned)(frames / 30), 3, YELLOW, NAVY);
}

static void draw_title(void) {
    os->clear(NAVY);
    os->text(36, 12, "MINESWEEPER", YELLOW, NAVY);
    for (int i = 0; i < 3; i++) {
        if (i == level) os->rect(40, 33 + 12 * i, 80, 10, WHITE);
        os->text(56, 34 + 12 * i, levels[i].name, i == level ? NAVY : WHITE, i == level ? WHITE : NAVY);
    }
    os->text(28, 84, "ENTER = OPEN", SILVER, NAVY);
    os->text(28, 96, "SPACE = FLAG", SILVER, NAVY);
}

static void new_game(void) {
    w = levels[level].w; h = levels[level].h; mines = levels[level].mines;
    flags = opened = frames = held_for = 0;
    for (int i = 0; i < MAX_W * MAX_H; i++) mine[i] = open[i] = flag[i] = 0;
    cursor = h / 2 * w + w / 2;
    mode = READY;
    os->clear(NAVY);
    draw_counts();
    draw_all();
}

static void place_mines(int first) {
    for (int left = mines; left;) {
        int cell = (int)(os->random() % (unsigned)(w * h)), dx = cell % w - first % w, dy = cell / w - first / w;
        if (mine[cell] || (dx >= -1 && dx <= 1 && dy >= -1 && dy <= 1)) continue;
        mine[cell] = 1;
        left--;
    }
}

static void finish(int how) {
    mode = how;
    draw_all();
    os->rect(0, 0, SCREEN_W, 8, NAVY);
    os->text(0, 0, how == WON ? "CLEARED IN" : "BOOM! ENTER = AGAIN", how == WON ? LIME : RED, NAVY);
    if (how == WON) os->number(88, 0, (unsigned)(frames / 30), 3, LIME, NAVY);
    if (how == WON) os->text(120, 0, "SEC", LIME, NAVY);
}

static void open_cell(int cell) {
    static unsigned char todo[MAX_W * MAX_H];
    int n = 0, near[8];
    if (open[cell] || flag[cell]) return;
    open[cell] = 1;
    if (mine[cell]) { finish(LOST); return; }
    todo[n++] = (unsigned char)cell;
    while (n) {
        int at = todo[--n];
        opened++;
        draw_cell(at);
        if (count(mine, at)) continue;
        for (int i = around(at, near) - 1; i >= 0; i--)
            if (!open[near[i]] && !flag[near[i]]) { open[near[i]] = 1; todo[n++] = (unsigned char)near[i]; }
    }
    if (opened == w * h - mines) finish(WON);
}

static void open_around(int cell) {
    int near[8];
    if (count(mine, cell) == 0 || count(flag, cell) != count(mine, cell)) return;
    for (int i = around(cell, near) - 1; i >= 0 && mode == PLAYING; i--) open_cell(near[i]);
}

static void move(unsigned keys) {
    int x = cursor % w, y = cursor / w, before = cursor;
    if (keys & KEY_LEFT && x > 0) x--;
    if (keys & KEY_RIGHT && x < w - 1) x++;
    if (keys & KEY_UP && y > 0) y--;
    if (keys & KEY_DOWN && y < h - 1) y++;
    cursor = y * w + x;
    draw_cell(before);
    draw_cell(cursor);
}

static void init(void) {
    mode = TITLE;
    level = 0;
    draw_title();
}

static void update(unsigned keys, unsigned pressed) {
    const unsigned arrows = KEY_LEFT | KEY_RIGHT | KEY_UP | KEY_DOWN;
    if (mode == TITLE) {
        if (pressed & KEY_UP && level > 0) level--;
        if (pressed & KEY_DOWN && level < 2) level++;
        if (pressed & (KEY_UP | KEY_DOWN)) draw_title();
        if (pressed & (KEY_ENTER | KEY_SPACE)) new_game();
        return;
    }
    if (mode == LOST || mode == WON) {
        if (pressed & KEY_ENTER) new_game();
        else if (pressed & KEY_SPACE) { mode = TITLE; draw_title(); }
        return;
    }
    if (mode == PLAYING && frames < 999 * 30 && ++frames % 30 == 0) draw_counts();
    if (pressed & arrows) {
        held_for = 0;
        move(pressed);
    } else if (keys & arrows) {
        if (++held_for >= REPEAT_FIRST && (held_for - REPEAT_FIRST) % REPEAT_NEXT == 0) move(keys);
    }
    if (pressed & KEY_SPACE && !open[cursor]) {
        flag[cursor] ^= 1;
        flags += flag[cursor] ? 1 : -1;
        draw_cell(cursor);
        draw_counts();
    } else if (pressed & KEY_ENTER) {
        if (mode == READY && !flag[cursor]) { place_mines(cursor); mode = PLAYING; }
        if (open[cursor]) open_around(cursor);
        else open_cell(cursor);
    }
}

const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
