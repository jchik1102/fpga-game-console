// Blackjack against the dealer.
#include "../common/game.h"

#define CARD_W 18
#define CARD_H 24
#define DEALER_Y 20
#define PLAYER_Y 60
#define START_CHIPS 100
#define DEALER_PAUSE 15

enum { BET, PLAY, DEALER, RESULT, BROKE };
enum { LOSE, PUSH, WIN, NATURAL };
enum { HIT, STAND, DOUBLE };
static const struct api *os;
static int mode, chips, bet, choice, result, wait, next_card;
static unsigned char deck[52], hands[2][12];
static int counts[2];

static const unsigned char suits[4][7] = {
    {0x08, 0x1c, 0x3e, 0x7f, 0x7f, 0x2a, 0x1c}, {0x36, 0x7f, 0x7f, 0x7f, 0x3e, 0x1c, 0x08},
    {0x1c, 0x1c, 0x7f, 0x7f, 0x6b, 0x08, 0x1c}, {0x08, 0x1c, 0x3e, 0x7f, 0x3e, 0x1c, 0x08}};

static int total(int who) {
    int sum = 0, aces = 0;
    for (int i = 0; i < counts[who]; i++) {
        int rank = hands[who][i] % 13;
        sum += rank > 9 ? 10 : rank + 1;
        aces += rank == 0;
    }
    return aces && sum <= 11 ? sum + 10 : sum;
}

static void draw_card(int x, int y, int card, int hidden) {
    static const char *const ranks[13] = {"A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"};
    os->rect(x, y, CARD_W, CARD_H, BLACK);
    os->rect(x, y, CARD_W - 1, CARD_H - 1, hidden ? BLUE : WHITE);
    if (hidden) { os->rect(x + 3, y + 3, CARD_W - 7, CARD_H - 7, NAVY); return; }
    int suit = card / 13;
    unsigned colour = suit & 1 ? RED : BLACK;
    os->text(x + (card % 13 == 9 ? 0 : 1), y + 1, ranks[card % 13], colour, WHITE);
    for (int row = 0; row < 7; row++)
        for (int column = 0; column < 7; column++)
            if (suits[suit][row] >> column & 1) os->rect(x + 5 + column, y + 13 + row, 1, 1, colour);
}

static void draw_hand(int who) {
    int y = who ? PLAYER_Y : DEALER_Y, n = counts[who], step = 20;
    if (n > 1 && step * (n - 1) + CARD_W > 126) step = (126 - CARD_W) / (n - 1);
    os->rect(0, y, SCREEN_W, CARD_H, GREEN);
    for (int i = 0; i < n; i++) draw_card(4 + i * step, y, hands[who][i], !who && i == 1 && mode == PLAY);
    if (who || mode != PLAY) os->number(134, y + 8, (unsigned)total(who), 2, YELLOW, GREEN);
}

static void draw_table(void) {
    os->rect(0, 0, SCREEN_W, 10, BLACK);
    os->text(4, 1, "CHIPS", WHITE, BLACK);
    os->number(44, 1, (unsigned)chips, 5, YELLOW, BLACK);
    os->text(100, 1, "BET", WHITE, BLACK);
    os->number(124, 1, (unsigned)bet, 4, YELLOW, BLACK);
    os->rect(0, 90, SCREEN_W, 30, GREEN);
    if (mode == PLAY) {
        static const char *const names[3] = {"HIT", "STAND", "DOUBLE"};
        static const unsigned char at[3] = {6, 44, 98}, wide[3] = {28, 44, 52};
        for (int i = 0; i < 3; i++) {
            if (i == DOUBLE && (counts[1] != 2 || chips < bet)) continue;
            os->rect(at[i] - 2, 98, wide[i], 12, i == choice ? YELLOW : GREEN);
            os->text(at[i], 100, names[i], i == choice ? BLACK : WHITE, i == choice ? YELLOW : GREEN);
        }
    } else if (mode == BET) {
        os->text(8, 94, "UP/DOWN = BET", WHITE, GREEN);
        os->text(8, 106, "ENTER = DEAL", WHITE, GREEN);
    } else if (mode == RESULT || mode == BROKE) {
        static const char *const texts[4] = {"DEALER WINS", "PUSH", "YOU WIN", "BLACKJACK!"};
        os->text(8, 94, texts[result], result > PUSH ? YELLOW : WHITE, GREEN);
        os->text(8, 106, mode == BROKE ? "OUT OF CHIPS: ENTER" : "ENTER = NEXT", WHITE, GREEN);
    }
}

static void deal(int who) { hands[who][counts[who]++] = deck[next_card++]; }

static void finish(int how) {
    result = how;
    chips += how == PUSH ? bet : how == WIN ? 2 * bet : how == NATURAL ? 2 * bet + bet / 2 : 0;
    if (chips > 99999) chips = 99999;
    mode = chips < 10 ? BROKE : RESULT;
    draw_hand(0);
    draw_hand(1);
    draw_table();
}

static void open_bets(void) {
    mode = BET;
    if (bet > chips) bet = chips / 10 * 10;
    counts[0] = counts[1] = 0;
    os->clear(GREEN);
    draw_table();
}

static void deal_hand(void) {
    for (int i = 0; i < 52; i++) deck[i] = (unsigned char)i;
    for (int i = 51; i > 0; i--) {
        int j = (int)(os->random() % (unsigned)(i + 1));
        unsigned char card = deck[i];
        deck[i] = deck[j];
        deck[j] = card;
    }
    next_card = 0;
    chips -= bet;
    choice = HIT;
    mode = PLAY;
    for (int i = 0; i < 4; i++) deal(i & 1 ? 0 : 1);
    if (total(1) == 21) { finish(total(0) == 21 ? PUSH : NATURAL); return; }
    if (total(0) == 21) { finish(LOSE); return; }
    draw_hand(0);
    draw_hand(1);
    draw_table();
}

static void stand(void) {
    mode = DEALER;
    wait = DEALER_PAUSE;
    draw_hand(0);
    draw_hand(1);
    draw_table();
}

static void act(void) {
    if (choice == STAND) { stand(); return; }
    if (choice == DOUBLE) { chips -= bet; bet *= 2; }
    deal(1);
    if (total(1) > 21) finish(LOSE);
    else if (choice == DOUBLE || total(1) == 21) stand();
    else { draw_hand(1); draw_table(); }
}

static void init(void) {
    chips = START_CHIPS;
    bet = 10;
    open_bets();
}

static void update(unsigned keys, unsigned pressed) {
    static int doubled;
    int go = (pressed & (KEY_ENTER | KEY_SPACE)) != 0;
    (void)keys;
    if (mode == BET) {
        if (pressed & KEY_UP && bet + 10 <= chips && bet < 9990) bet += 10;
        if (pressed & KEY_DOWN && bet > 10) bet -= 10;
        if (go) { doubled = 0; deal_hand(); }
        else if (pressed) draw_table();
    } else if (mode == PLAY) {
        int last = counts[1] == 2 && chips >= bet ? DOUBLE : STAND;
        if (pressed & KEY_LEFT && choice > 0) choice--;
        if (pressed & KEY_RIGHT && choice < last) choice++;
        if (go) { doubled = choice == DOUBLE; act(); }
        else if (pressed) draw_table();
    } else if (mode == DEALER) {
        if (--wait > 0) return;
        wait = DEALER_PAUSE;
        if (total(0) < 17) { deal(0); draw_hand(0); return; }
        finish(total(0) > 21 || total(1) > total(0) ? WIN : total(1) == total(0) ? PUSH : LOSE);
    } else if (go) {
        if (doubled) bet /= 2;
        doubled = 0;
        if (mode == BROKE) { chips = START_CHIPS; bet = 10; }
        open_bets();
    }
}

const struct game *start(const struct api *api) {
    static const struct game game = {init, update};
    os = api;
    return &game;
}
