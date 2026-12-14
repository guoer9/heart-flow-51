#ifndef HEART_FLOW_EFFECTS_H
#define HEART_FLOW_EFFECTS_H

#include <stdint.h>

#define EFFECT_COUNT 6

struct Effect {
    const uint16_t __code *frames;
    const uint8_t __code *next_frames;
    uint8_t count;
};

extern const struct Effect __code effects[EFFECT_COUNT];

#endif
