// Breakout.
#include "../common/game.h"

#define COLUMNS 10
#define ROWS 6
#define BRICK_W 16
#define BRICK_H 8
#define WALL_Y 24
#define FIELD_Y 8
#define BAT_W 24
#define BAT_H 4
#define BAT_Y 112
#define BAT_SPEED 4
#define BALL 4
#define ONE 64
#define START_SPEED 128
#define TOP_SPEED 288

enum { TITLE, SERVE, PLAYING, OVER };
static const struct api *os;
static int mode, bat, x, y, dx, dy, speed, score, lives, level, left, hits;
static unsigned char bricks[ROWS * COLUMNS];
static const unsigned char colours[ROWS] = {RED, ORANGE, YELLOW, LIME, BLUE, PINK};

static void draw_ball(unsigned colour) { os->rect(x / ONE, y / ONE, BALL, BALL, colour); }
static void draw_bat(unsigned colour) { os->rect(bat, BAT_Y, BAT_W, BAT_H, colour); }
static void draw_brick(int i, int on) {
    int bx = i % COLUMNS * BRICK_W, by = WALL_Y + i / COLUMNS * BRICK_H;
    os->rect(bx, by, BRICK_W, BRICK_H, BLACK);
    if (on) os->rect(bx, by, BRICK_W - 1, BRICK_H - 1, colours[i / COLUMNS]);
}

static void draw_counts(void) {
    os->rect(0, 0, SCREEN_W, FIELD_Y, NAVY);
    os->number(0, 0, (unsigned)score, 5, YELLOW, NAVY);
    os->text(56, 0, "LEVEL", WHITE, NAVY);
    os->number(96, 0, (unsigned)level, 2, YELLOW, NAVY);
    for (int i = 0; i < lives; i++) os->rect(128 + 10 * i, 2, 6, 4, WHITE);
}

static void aim(int zone) {
    static const signed char across[8] = {-56, -48, -34, -14, 14, 34, 48, 56}, up[8] = {31, 42, 54, 62, 62, 54, 42, 31};
    dx = across[zone];
    dy = -up[zone];
}

static void serve(void) {
    mode = SERVE;
    hits = 0;
    speed = START_SPEED + 16 * (level - 1);
    if (speed > TOP_SPEED) speed = TOP_SPEED;
    x = (bat + (BAT_W - BALL) / 2) * ONE;
    y = (BAT_Y - BALL) * ONE;
    draw_ball(WHITE);
}

static void new_wall(void) {
    level++;
    left = ROWS * COLUMNS;
    os->rect(0, FIELD_Y, SCREEN_W, SCREEN_H - FIELD_Y, BLACK);
    for (int i = 0; i < ROWS * COLUMNS; i++) { bricks[i] = 1; draw_brick(i, 1); }
    draw_bat(SILVER);
    draw_counts();
    serve();
}

static void new_game(void) {
    score = level = 0;
    lives = 3;
    bat = (SCREEN_W - BAT_W) / 2;
    new_wall();
}

static int hit_bricks(void) {
    int hit = 0;
    int left_x = x / ONE, right_x = (x + BALL * ONE - 1) / ONE, top_y = y / ONE, low_y = (y + BALL * ONE - 1) / ONE;
    for (int row = 0; row < ROWS; row++)
        for (int column = 0; column < COLUMNS; column++) {
            int i = row * COLUMNS + column, bx = column * BRICK_W, by = WALL_Y + row * BRICK_H;
            if (!bricks[i] || right_x < bx || left_x >= bx + BRICK_W || low_y < by || top_y >= by + BRICK_H) continue;
            bricks[i] = 0;
            draw_brick(i, 0);
            left--;
            score += 10 * (ROWS - row);
            hit++;
        }
    if (score > 99999) score = 99999;
    return hit;
}

static void lose_ball(void) {
    lives--;
    draw_counts();
    if (lives) { draw_bat(SILVER); serve(); return; }
    mode = OVER;
    os->rect(32, 76, 96, 28, NAVY);
    os->text(44, 80, "GAME OVER", RED, NAVY);
    os->text(36, 92, "ENTER=AGAIN", WHITE, NAVY);
}

static void move_ball(void) {
    int steps = speed / ONE + 1, broke = 0;
    draw_ball(BLACK);
    for (int i = 0; i < steps; i++) {
        int old_x = x, old_y = y, mx = dx * speed / ONE / steps, my = dy * speed / ONE / steps;
        x += mx;
        if (x < 0 || x > (SCREEN_W - BALL) * ONE) { x = old_x; dx = -dx; }
        else if (hit_bricks()) { x = old_x; dx = -dx; broke = 1; }
        y += my;
        if (y < FIELD_Y * ONE) { y = old_y; dy = -dy; }
        else if (hit_bricks()) { y = old_y; dy = -dy; broke = 1; }
        else if (dy > 0 && old_y <= (BAT_Y - BALL) * ONE && y > (BAT_Y - BALL) * ONE) {
            int at = x / ONE + BALL - 1 - bat;
            if (at >= 0 && at < BAT_W + BALL - 1) {
                y = (BAT_Y - BALL) * ONE;
                aim(at * 8 / (BAT_W + BALL - 1));
                if (++hits % 8 == 0 && speed < TOP_SPEED) speed += 16;
            }
        } else if (y >= (SCREEN_H - BALL) * ONE) { lose_ball(); return; }
        if (left == 0) { new_wall(); return; }
    }
    if (broke) draw_counts();
    draw_bat(SILVER);
    draw_ball(WHITE);
}

static void init(void) {
    mode = TITLE;
    os->clear(BLACK);
    for (int row = 0; row < ROWS; row++) os->rect(0, 8 + 4 * row, SCREEN_W, 3, colours[row]);
    os->text(48, 44, "BREAKOUT", YELLOW, BLACK);
    os->text(24, 64, "ARROWS = MOVE", WHITE, BLACK);
    os->text(24, 76, "SPACE  = SERVE", WHITE, BLACK);
    os->text(24, 96, "ENTER  = START", LIME, BLACK);
}

static void update(unsigned keys, unsigned pressed) {
    if (mode == TITLE || mode == OVER) {
        if (pressed & KEY_ENTER) new_game();
        return;
    }
    int to = bat + (keys & KEY_RIGHT ? BAT_SPEED : 0) - (keys & KEY_LEFT ? BAT_SPEED : 0);
    if (to < 0) to = 0;
    if (to > SCREEN_W - BAT_W) to = SCREEN_W - BAT_W;
    if (to != bat) {
        draw_bat(BLACK);
        bat = to;
        draw_bat(SILVER);
    }
    if (mode == PLAYING) { move_ball(); return; }
    draw_ball(BLACK);
    x = (bat + (BAT_W - BALL) / 2) * ONE;
    draw_ball(WHITE);
    if (pressed & (KEY_SPACE | KEY_ENTER)) {
        aim(2 + (int)(os->random() % 4));
        mode = PLAYING;
    }
}

const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
