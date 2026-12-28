// Test picture that shows text, colours, movement and keys.
#include "../common/game.h"

#define FIELD_Y 52
#define FIELD_H 36
static const struct api *os;
static int ball_x, ball_y, step_x, step_y, box_x, box_y;

static void init(void) {
    os->clear(NAVY);
    os->text(12, 4, "TEST CARD", YELLOW, NAVY);
    os->text(12, 16, "DRAWN BY THE FPGA", WHITE, NAVY);
    for (int c = 0; c < 16; c++) os->rect(c * 10, 32, 10, 12, (unsigned)c);
    os->text(8, 108, "ESC FOR MENU", SILVER, NAVY);
    ball_x = 20; ball_y = FIELD_Y + 5; step_x = 2; step_y = 1;
    box_x = 76; box_y = FIELD_Y + 14;
}

static void update(unsigned keys, unsigned pressed) {
    static const struct { unsigned char key, column; const char *name; } labels[6] = {
        {KEY_UP, 0, "U"}, {KEY_DOWN, 2, "D"}, {KEY_LEFT, 4, "L"}, {KEY_RIGHT, 6, "R"},
        {KEY_ENTER, 8, "ENT"}, {KEY_SPACE, 12, "SPC"}};
    (void)pressed;
    ball_x += step_x; ball_y += step_y;
    if (ball_x <= 0 || ball_x >= SCREEN_W - 6) step_x = -step_x;
    if (ball_y <= FIELD_Y || ball_y >= FIELD_Y + FIELD_H - 6) step_y = -step_y;
    if (keys & KEY_LEFT && box_x > 1) box_x -= 2;
    if (keys & KEY_RIGHT && box_x < SCREEN_W - 9) box_x += 2;
    if (keys & KEY_UP && box_y > FIELD_Y + 1) box_y -= 2;
    if (keys & KEY_DOWN && box_y < FIELD_Y + FIELD_H - 9) box_y += 2;
    os->rect(0, FIELD_Y, SCREEN_W, FIELD_H, BLACK);
    os->rect(box_x, box_y, 8, 8, BLUE);
    os->rect(ball_x, ball_y, 6, 6, ORANGE);
    for (int i = 0; i < 6; i++) {
        int held = (keys & labels[i].key) != 0;
        os->text(4 + labels[i].column * 8, 94, labels[i].name, held ? BLACK : SILVER, held ? LIME : NAVY);
    }
}

const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
