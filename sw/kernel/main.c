// The console's menu, main loop, watchdog and trap handling.
#include "kernel.h"

#define SDRAM_TEST ((volatile u64 *)(PLATFORM_SDRAM_BASE + 0x100000UL))
#define SDRAM_WORDS 1024
__attribute__((section(".status"))) volatile u64 console_status;

extern char restart_console[];
static volatile u32 ticks;
static volatile u32 state, in_game, update_since, escape, leave;
enum { LEAVE_ESC = 1, LEAVE_CRASH, LEAVE_HANG, LEAVE_FAILED };
static volatile u64 fault_cause, fault_pc, fault_address;
static u32 sdram_ok, frame, seen, keys, pressed, whole, greeted, request, selected, random_state;
static u64 frame_start, worst_draw, worst_present, whole_present;
static volatile u32 probing;
static char game_log[100];
static volatile u32 game_logged;

static char *hex(char *out, u64 v, int digits) {
    while (digits--) *out++ = "0123456789abcdef"[v >> (4 * digits) & 15];
    return out;
}
static char *copy(char *out, const char *s) { while (*s) *out++ = *s++; return out; }
static u64 mcycle(void) { u64 v; __asm__ volatile("csrr %0, mcycle" : "=r"(v)); return v; }

static void log_fault(const char *who) {
    char line[90], *p = copy(line, who);
    p = copy(p, " trap, cause "); p = hex(p, fault_cause, 2); p = copy(p, " pc "); p = hex(p, fault_pc, 8);
    p = copy(p, " addr "); p = hex(p, fault_address, 16);
    *p = 0;
    link_log(line);
}

static u64 stop_game(u32 why) {
    leave = why;
    in_game = 0;
    return (u64)restart_console;
}

u64 trap_handler(u64 cause, u64 pc, u64 address) {
    if (cause == (1UL << 63 | 7)) {
        ticks++;
        TIMER[1] += TICK_CYCLES;
        if (in_game && ticks - update_since > WATCHDOG_TICKS) { fault_pc = pc; return stop_game(LEAVE_HANG); }
    } else if (cause == (1UL << 63 | 11)) {
        link_receive();
        if (link_pressed & KEY_ESC && state != STATE_MENU) {
            link_pressed &= ~(u32)KEY_ESC;
            escape = 1;
            if (in_game) return stop_game(LEAVE_ESC);
        }
    } else if (probing && cause == 5) {
        probing = 0;
        return pc + 4;
    } else {
        fault_cause = cause; fault_pc = pc; fault_address = address;
        if (in_game) return stop_game(LEAVE_CRASH);
        log_fault("KERNEL");
        console_status |= 4;
        for (;;) ;
    }
    return pc;
}

static u32 check_sdram(void) {
    u64 x = 0x243f6a8885a308d3UL, y = x;
    u32 bad = 0;
    for (int i = 0; i < SDRAM_WORDS; i++) { x = x * 6364136223846793005UL + 1; SDRAM_TEST[i] = x; }
    for (int i = 0; i < SDRAM_WORDS; i++) { y = y * 6364136223846793005UL + 1; bad += SDRAM_TEST[i] != y; }
    return bad == 0;
}

volatile u64 *gpu;
static u32 find_hardware(void) {
    u32 id = 0;
    probing = 1;
    __asm__ volatile("lwu %0, 0(%1)" : "+r"(id) : "r"(PLATFORM_TENSOR_BASE) : "memory");
    if (!probing) id = 0;
    probing = 0;
    return id;
}

static u32 game_random(void);
static void game_log_line(const char *s);
static u32 game_ticks(void);
static struct api api;

void boot(void) {
    sdram_ok = check_sdram();
    u32 id = find_hardware();
    if (id == 0x47505531) { gpu = (volatile u64 *)PLATFORM_TENSOR_BASE; screen = (u8 *)PLATFORM_TENSOR_BASE + 0x10000; }
    api = (struct api){GAME_ABI, clear, rect, text, number, sprite, game_random, game_log_line, 
                       id == 0x54413031 ? (volatile u32 *)PLATFORM_TENSOR_BASE : 0, screen, game_ticks, mcycle, gpu};
    UART[3] = 1;
    TIMER[1] = TIMER[2] + TICK_CYCLES;
    __asm__ volatile("csrw mie, %0" :: "r"(0x880UL));
    __asm__ volatile("csrsi mstatus, 8");
}

static void begin_frame(void) {
    while (seen == ticks) ;
    seen = ticks;
    frame++;
    if (link_hello) { link_hello = 0; link_refresh = 0; link_open(sdram_ok); whole = greeted = 1; }
    if (link_refresh) { link_refresh = 0; whole = 1; }
    __asm__ volatile("csrci mstatus, 8");
    keys = link_keys;
    pressed = link_pressed;
    link_pressed = 0;
    __asm__ volatile("csrsi mstatus, 8");
    frame_start = mcycle();
}

static void end_frame(void) {
    u64 t1 = mcycle();
    present(frame, keys, state, (int)whole);
    u64 t2 = mcycle();
    if (t1 - frame_start > worst_draw) worst_draw = t1 - frame_start;
    if (whole) whole_present = t2 - t1;
    else if (t2 - t1 > worst_present) worst_present = t2 - t1;
    whole = 0;
    if (game_logged) { link_log(game_log); game_logged = 0; }
    if (link_check) {
        char line[120], *p = copy(line, "cycles (hex): draw ");
        link_check = 0;
        link_screen_crc();
        p = hex(p, worst_draw, 8); p = copy(p, " present "); p = hex(p, worst_present, 8);
        p = copy(p, " whole "); p = hex(p, whole_present, 8);
        p = copy(p, " bad packets "); p = hex(p, link_bad_packets, 4);
        p = copy(p, " link losses "); p = hex(p, link_losses, 4); *p = 0;
        link_log(line);
        worst_draw = worst_present = 0;
    }
    console_status = link_up | sdram_ok << 1 | (u64)(frame & 0xffff) << 16;
}

static u32 game_random(void) {
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    return random_state;
}
static u32 game_ticks(void) { return ticks; }
static void game_log_line(const char *s) {
    if (game_logged) return;
    u32 n = 0;
    while (s[n] && n < sizeof game_log - 1) { game_log[n] = s[n]; n++; }
    game_log[n] = 0;
    game_logged = 1;
}

static void draw_menu(const char *message) {
    clear(NAVY);
    text(12, 4, "FPGA GAME CONSOLE", YELLOW, NAVY);
    if (list_count == 0) text(20, 48, "NO GAMES FOUND", SILVER, NAVY);
    u32 first = selected > 7 ? selected - 7 : 0;
    for (u32 i = first; i < list_count && i < first + 8; i++) {
        int y = 20 + (int)(i - first) * 10, on = i == selected;
        if (on) rect(8, y - 1, 144, 10, WHITE);
        text(16, y, list_names[i], on ? NAVY : WHITE, on ? WHITE : NAVY);
    }
    if (message) text(4, 104, message, RED, NAVY);
    else if (!sdram_ok) text(4, 104, "SDRAM BAD", RED, NAVY);
    else text(4, 104, list_count ? "ARROWS AND ENTER" : "", SILVER, NAVY);
}

static u32 menu(const char *message) {
    state = STATE_MENU;
    link_pressed = 0;
    draw_menu(message);
    for (;;) {
        begin_frame();
        u32 before = selected;
        if (pressed & KEY_UP && selected) selected--;
        if (pressed & KEY_DOWN && selected + 1 < list_count) selected++;
        if (pressed) message = 0;
        if (list_changed || selected != before || pressed) {
            list_changed = 0;
            if (selected >= list_count) selected = list_count ? list_count - 1 : 0;
            draw_menu(message);
        }
        end_frame();
        if (pressed & (KEY_ENTER | KEY_SPACE) && list_count && sdram_ok) return selected;
    }
}

static const char *load_game(u32 index) {
    static const char *const errors[] = {"LOAD FAILED", "NOT A GAME FILE", "GAME NEEDS UPDATE", "GAME TOO BIG", "GAME FILE DAMAGED"};
    const char *result = "LOAD STOPPED";
    if (++request > 255) request = 1;
    escape = greeted = 0;
    load_start(request);
    state = STATE_LOADING;
    clear(NAVY);
    text(12, 40, "LOADING", WHITE, NAVY);
    text(12, 52, list_names[index], YELLOW, NAVY);
    u32 progress = ticks, asked = ticks - 15, had = 0;
    while (!escape) {
        if (load.error) { link_load_answer(); result = errors[load.error]; break; }
        if (load.begun && load.received == load.size) {
            if (load_finish() == 0) { link_load_answer(); return 0; }
            continue;
        }
        if (load.received != had) { had = load.received; progress = ticks; }
        if (ticks - progress > 90) { result = errors[0]; break; }
        if (!load.begun && !link_hello && ticks - asked >= 15) { asked = ticks; link_load_request(request, index); }
        if (load.answer) link_load_answer();
        if (seen != ticks) {
            begin_frame();
            if (greeted) {
                greeted = 0;
                if (++request > 255) request = 1;
                load_start(request);
                progress = ticks; asked = ticks - 15; had = 0;
            }
            rect(12, 70, 136, 8, GREY);
            if (load.begun) rect(12, 70, (int)((u64)load.received * 136 / load.size), 8, LIME);
            end_frame();
        }
    }
    load.id = 0;
    return result;
}

static void run_game(void) {
    const struct game *(*start)(const struct api *) = (const struct game *(*)(const struct api *))(u64)load.entry;
    load.id = 0;
    random_state = (u32)TIMER[2] | 1;
    clear(BLACK);
    state = STATE_GAME;
    begin_frame();
    update_since = ticks;
    in_game = 1;
    const struct game *game = start(&api);
    game->init();
    in_game = 0;
    end_frame();
    for (;;) {
        begin_frame();
        if (escape) { leave = LEAVE_ESC; return; }
        update_since = ticks;
        in_game = 1;
        game->update(keys & ~(u32)KEY_ESC, pressed & ~(u32)KEY_ESC);
        in_game = 0;
        end_frame();
    }
}

void console(void) {
    for (;;) {
        const char *message = 0;
        if (gpu) gpu[1] = 1;
        if (leave == LEAVE_CRASH) { message = "THE GAME CRASHED"; log_fault("GAME"); }
        if (leave == LEAVE_HANG) {
            char line[40], *p = copy(line, "GAME hung, pc ");
            p = hex(p, fault_pc, 8); *p = 0;
            link_log(line);
            message = "THE GAME HUNG";
        }
        leave = 0;
        while ((message = load_game(menu(message))) != 0) ;
        run_game();
    }
}

void *memcpy(void *to, const void *from, u64 n) {
    u8 *t = to; const u8 *f = from;
    while (n--) *t++ = *f++;
    return to;
}
void *memset(void *to, int value, u64 n) {
    u8 *t = to;
    while (n--) *t++ = (u8)value;
    return to;
}
