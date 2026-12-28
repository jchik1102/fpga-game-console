// Builds the kernel's drawing, packet and loading code as a PC library.
#include "../sw/kernel/protocol.h"
unsigned char game_memory[GAME_MAX_BYTES + 64];
#define GAME_MEMORY game_memory
#include "../sw/kernel/codec.c"
#include "../sw/kernel/gfx.c"
#include "../sw/kernel/load.c"

unsigned load_field(int which) {
    const unsigned fields[] = {load.id, load.begun, load.received, load.error, load.answer, load.size};
    return fields[which];
}
void load_answered(void) { load.answer = 0; }
