// Memory functions that GCC may call in freestanding code.
typedef unsigned long size;
void *memcpy(void *to, const void *from, size n) {
    unsigned char *t = to; const unsigned char *f = from;
    while (n--) *t++ = *f++;
    return to;
}
void *memset(void *to, int value, size n) {
    unsigned char *t = to;
    while (n--) *t++ = (unsigned char)value;
    return to;
}
