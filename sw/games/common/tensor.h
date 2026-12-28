// Runs a small INT8 network on the tensor accelerator or on the CPU.
#ifndef TENSOR_H
#define TENSOR_H
#include "game.h"

struct layer {
    unsigned inputs, outputs, relu;
    const signed char *weights;
    const int *bias;
    const unsigned *multiplier;
    const unsigned char *shift;
};
enum { TA_STATUS = 4, TA_COMMAND = 8, TA_LAYERS = 12, TA_CYCLES = 20, TA_DESCRIPTORS = 0x100,
       TA_CHANNELS = 0x1000, TA_ACTIVATIONS = 0x10000, TA_WEIGHTS = 0x20000 };

static void tensor_put(const struct api *os, unsigned at, unsigned value) { os->tensor[at / 4] = value; }
static unsigned tensor_get(const struct api *os, unsigned at) { return os->tensor[at / 4]; }

static int tensor_load(const struct api *os, const struct layer *layers, int count) {
    unsigned from = 0, weight = 0, channel = 0;
    if (!os->tensor) return -1;
    tensor_put(os, TA_COMMAND, 4);
    for (int i = 0; i < count; i++) {
        const struct layer *l = &layers[i];
        const unsigned words[8] = {1, l->inputs, l->outputs, from, from + l->inputs, weight, channel, l->relu};
        for (int j = 0; j < 8; j++) tensor_put(os, TA_DESCRIPTORS + (unsigned)(32 * i + 4 * j), words[j]);
        for (unsigned j = 0; j < l->inputs * l->outputs; j++) tensor_put(os, TA_WEIGHTS + 4 * weight++, (unsigned)l->weights[j]);
        for (unsigned j = 0; j < l->outputs; j++, channel++) {
            tensor_put(os, TA_CHANNELS + 12 * channel, (unsigned)l->bias[j]);
            tensor_put(os, TA_CHANNELS + 12 * channel + 4, l->multiplier[j]);
            tensor_put(os, TA_CHANNELS + 12 * channel + 8, l->shift[j]);
        }
        from += l->inputs;
    }
    tensor_put(os, TA_LAYERS, (unsigned)count);
    return (int)from;
}

static int tensor_run(const struct api *os, const signed char *in, unsigned inputs, int at, signed char *out, unsigned outputs) {
    tensor_put(os, TA_COMMAND, 2);
    for (unsigned i = 0; i < inputs; i++) tensor_put(os, TA_ACTIVATIONS + 4 * i, (unsigned)in[i]);
    tensor_put(os, TA_COMMAND, 1);
    while (tensor_get(os, TA_STATUS) & 1) ;
    for (unsigned i = 0; i < outputs; i++) out[i] = (signed char)tensor_get(os, TA_ACTIVATIONS + 4 * ((unsigned)at + i));
    return tensor_get(os, TA_STATUS) != 2;
}

static signed char tensor_requantize(int value, unsigned multiplier, unsigned shift, unsigned relu) {
    if (relu && value < 0) value = 0;
    long product = (long)value * (long)multiplier;
    unsigned long magnitude = product < 0 ? (unsigned long)-product : (unsigned long)product;
    unsigned long quotient = magnitude >> shift, rest = magnitude & ((1UL << shift) - 1), half = shift ? 1UL << (shift - 1) : 0;
    if (shift && (rest > half || (rest == half && quotient & 1))) quotient++;
    if (product < 0) return quotient > 128 ? -128 : (signed char)-(long)quotient;
    return quotient > 127 ? 127 : (signed char)quotient;
}

static void tensor_on_cpu(const struct layer *layers, int count, const signed char *in, signed char *out) {
    static signed char values[2][256];
    for (int i = 0; i < count; i++) {
        const struct layer *l = &layers[i];
        const signed char *from = i ? values[i & 1] : in, *weight = l->weights;
        signed char *to = i == count - 1 ? out : values[~i & 1];
        for (unsigned j = 0; j < l->outputs; j++) {
            int sum = l->bias[j];
            for (unsigned k = 0; k < l->inputs; k++) sum += from[k] * *weight++;
            to[j] = tensor_requantize(sum, l->multiplier[j], l->shift[j], l->relu);
        }
    }
}
#endif
