// Turns the Snake board into the network's inputs.
#define NN_INPUTS 176
#define NN_REACH 6

static void nn_features(const unsigned char *age, int head, int direction, int food, int length, signed char *out) {
    static const signed char ahead_x[4] = {0, 1, 0, -1}, ahead_y[4] = {-1, 0, 1, 0};
    int fx = ahead_x[direction], fy = ahead_y[direction], rx = -fy, ry = fx;
    int hx = head % 18, hy = head / 18;
    for (int f = NN_REACH; f >= -NN_REACH; f--)
        for (int r = -NN_REACH; r <= NN_REACH; r++) {
            int x = hx + f * fx + r * rx, y = hy + f * fy + r * ry, value = 127;
            if (x >= 0 && x < 18 && y >= 0 && y < 12) {
                value = age[y * 18 + x];
                if (value) value = value > 95 ? 127 : 32 + value;
            }
            *out++ = (signed char)value;
        }
    int dx = food % 18 - hx, dy = food / 18 - hy, f = dx * fx + dy * fy, r = dx * rx + dy * ry;
    *out++ = (signed char)(f * 7);
    *out++ = (signed char)(r * 7);
    *out++ = f > 0 ? 127 : 0;
    *out++ = f < 0 ? 127 : 0;
    *out++ = r > 0 ? 127 : 0;
    *out++ = r < 0 ? 127 : 0;
    *out++ = (signed char)(length / 2);
}
