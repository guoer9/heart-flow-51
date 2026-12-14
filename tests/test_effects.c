#include <assert.h>
#include <stdint.h>
#include <stdio.h>

#include "effects.h"

static unsigned char popcount16(uint16_t value)
{
    unsigned char count = 0;

    while (value != 0) {
        count += value & 1u;
        value >>= 1;
    }
    return count;
}

static int same_effect(const struct Effect *left, const struct Effect *right)
{
    unsigned char frame;

    if (left->count != right->count) {
        return 0;
    }
    for (frame = 0; frame < left->count; ++frame) {
        if (left->frames[frame] != right->frames[frame]) {
            return 0;
        }
    }
    return 1;
}

int main(void)
{
    unsigned char mode;
    unsigned char distinct = 0;

    assert(EFFECT_COUNT >= 4);
    for (mode = 0; mode < EFFECT_COUNT; ++mode) {
        const struct Effect *effect = &effects[mode];
        unsigned char frame;
        unsigned char differs_from_previous = 0;
        unsigned char unique_from_previous = 1;
        const struct Effect *next = &effects[(mode + 1u) % EFFECT_COUNT];

        assert(effect->count > 1);
        for (frame = 0; frame < effect->count; ++frame) {
            uint16_t leds = effect->frames[frame];
            unsigned char candidate;
            unsigned char selected;
            unsigned char selected_distance;
            unsigned char minimum_distance = 17;

            assert(leds != 0x0000u);
            assert(leds != 0xFFFFu);
            if (leds != effect->frames[0]) {
                differs_from_previous = 1;
            }

            selected = effect->next_frames[frame];
            assert(selected < next->count);
            selected_distance = popcount16(leds ^ next->frames[selected]);
            for (candidate = 0; candidate < next->count; ++candidate) {
                unsigned char distance = popcount16(leds ^ next->frames[candidate]);
                if (distance < minimum_distance) {
                    minimum_distance = distance;
                }
            }
            assert(selected_distance == minimum_distance);
        }
        assert(differs_from_previous);

        if (mode == 0) {
            for (frame = 0; frame < 16; ++frame) {
                assert(effect->count == 16);
                assert(effect->frames[frame] == ((uint16_t)1u << frame));
            }
        }

        for (frame = 0; frame < mode; ++frame) {
            if (same_effect(effect, &effects[frame])) {
                unique_from_previous = 0;
                break;
            }
        }
        if (unique_from_previous) {
            ++distinct;
        }
    }

    assert(distinct == EFFECT_COUNT);
    puts("PASS effects: six distinct patterns, valid frames, minimum-distance transitions");
    return 0;
}
