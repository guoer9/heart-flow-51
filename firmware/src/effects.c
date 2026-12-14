#include "effects.h"

#define LED(n) ((uint16_t)(1u << (n)))
#define PAIR(n) (LED(n) | LED(16 - (n)))
#define EFFECT(frames) { (frames), frames##_next, sizeof(frames) / sizeof((frames)[0]) }

static const uint16_t __code clockwise[] = {
    LED(0), LED(1), LED(2), LED(3), LED(4), LED(5), LED(6), LED(7),
    LED(8), LED(9), LED(10), LED(11), LED(12), LED(13), LED(14), LED(15)
};

static const uint16_t __code opposite_points[] = {
    LED(0) | LED(8),  LED(1) | LED(9),  LED(2) | LED(10), LED(3) | LED(11),
    LED(4) | LED(12), LED(5) | LED(13), LED(6) | LED(14), LED(7) | LED(15)
};

static const uint16_t __code rising_mirrors[] = {
    LED(8), PAIR(7), PAIR(6), PAIR(5), PAIR(4), PAIR(3), PAIR(2), PAIR(1), LED(0)
};

static const uint16_t __code alternating_lobes[] = {
    LED(1) | LED(2) | LED(3),
    LED(3) | LED(4) | LED(5),
    LED(5) | LED(6) | LED(7),
    LED(15) | LED(14) | LED(13),
    LED(13) | LED(12) | LED(11),
    LED(11) | LED(10) | LED(9)
};

#define PULSE_CENTER LED(0)
#define PULSE_SMALL  (PULSE_CENTER | PAIR(1))
#define PULSE_MEDIUM (PULSE_SMALL | PAIR(2) | PAIR(3))
#define PULSE_LARGE  (PULSE_MEDIUM | PAIR(4) | PAIR(5))
#define PULSE_WIDE   (PULSE_LARGE | PAIR(6) | PAIR(7))

static const uint16_t __code pulse[] = {
    PULSE_CENTER, PULSE_SMALL, PULSE_MEDIUM, PULSE_LARGE,
    PULSE_WIDE, PULSE_LARGE, PULSE_MEDIUM, PULSE_SMALL
};

static const uint16_t __code falling_wave[] = {
    LED(0) | PAIR(1) | PAIR(2),
    PAIR(2) | PAIR(3) | PAIR(4),
    PAIR(3) | PAIR(4) | PAIR(5),
    PAIR(4) | PAIR(5) | PAIR(6),
    PAIR(5) | PAIR(6) | PAIR(7),
    PAIR(6) | PAIR(7) | LED(8),
    PAIR(7) | LED(8)
};

/* For each source frame, the first minimum-popcount XOR in the next effect. */
static const uint8_t __code clockwise_next[] = {
    0, 1, 2, 3, 4, 5, 6, 7, 0, 1, 2, 3, 4, 5, 6, 7
};
static const uint8_t __code opposite_points_next[] = {0, 1, 2, 3, 4, 3, 2, 1};
static const uint8_t __code rising_mirrors_next[] = {0, 2, 2, 1, 1, 0, 0, 0, 0};
static const uint8_t __code alternating_lobes_next[] = {0, 0, 0, 0, 0, 0};
static const uint8_t __code pulse_next[] = {0, 0, 0, 1, 1, 1, 0, 0};
static const uint8_t __code falling_wave_next[] = {0, 2, 3, 4, 5, 6, 7};

const struct Effect __code effects[EFFECT_COUNT] = {
    EFFECT(clockwise),
    EFFECT(opposite_points),
    EFFECT(rising_mirrors),
    EFFECT(alternating_lobes),
    EFFECT(pulse),
    EFFECT(falling_wave)
};
