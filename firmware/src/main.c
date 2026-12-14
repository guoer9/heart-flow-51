#include <stdint.h>

#include "board.h"
#include "effects.h"
#include "lcd.h"

/* The ISR can call its helpers while the LCD driver is using overlay RAM. */
#pragma nooverlay

#define TIMER2_RELOAD (65536UL - 1000UL)
#define DEBOUNCE_MS 20
#define WELCOME_MS 1500

#define BEEP_MS 60
#define BEEP_GAP_MS 10

struct Key {
    uint8_t released;
    uint8_t opposite_samples;
};

enum BuzzerPhase {
    BUZZER_IDLE,
    BUZZER_TONE,
    BUZZER_GAP
};

static const uint16_t __code frame_ms[] = {280, 220, 160, 110, 70};

static struct Key mode_key = {1, 0};
static struct Key speed_up_key = {1, 0};
static struct Key speed_down_key = {1, 0};

static uint8_t mode;
static uint8_t speed = 2;
static uint8_t frame;
static uint16_t welcome_left = WELCOME_MS;
static uint16_t frame_elapsed;
static uint8_t buzzer_phase;
static uint8_t buzzer_left;
static uint8_t buzzer_gap;
static uint8_t pending_beeps;

/* Zero means welcome. The ISR publishes both 1-based LCD fields in one write. */
static volatile uint8_t lcd_state;

static void led_write(uint16_t bits)
{
    uint8_t count;

    for (count = 0; count < 16; ++count) {
        LED_SHIFT_DATA = (bits & 0x8000u) != 0;
        LED_SHIFT_CLOCK = 1;
        LED_SHIFT_CLOCK = 0;
        bits <<= 1;
    }
    LED_LATCH_CLOCK = 1;
    LED_LATCH_CLOCK = 0;
}

static uint8_t key_press(struct Key __data *key, uint8_t released)
{
    if (released == key->released) {
        key->opposite_samples = 0;
        return 0;
    }
    /* The first opposite sample starts the interval at t = 0. */
    if (++key->opposite_samples <= DEBOUNCE_MS) {
        return 0;
    }

    key->released = released;
    key->opposite_samples = 0;
    return !released;
}

static void buzzer_tick(uint8_t presses)
{
    if (presses > 255u - pending_beeps) {
        pending_beeps = 255u;
    } else {
        pending_beeps += presses;
    }

    if (buzzer_left && --buzzer_left == 0) {
        if (buzzer_phase == BUZZER_TONE) {
            BUZZER_ENABLE_N = 1;
            buzzer_phase = BUZZER_GAP;
            buzzer_left = buzzer_gap;
        } else {
            buzzer_phase = BUZZER_IDLE;
        }
    }

    if (buzzer_phase == BUZZER_IDLE && pending_beeps) {
        /* Every accepted event gets the same tone, including queued events. */
        buzzer_left = BEEP_MS;
        buzzer_gap = BEEP_GAP_MS;
        --pending_beeps;
        buzzer_phase = BUZZER_TONE;
        BUZZER_ENABLE_N = 0;
    }
}

void timer2_isr(void) __interrupt (5)
{
    uint8_t mode_pressed;
    uint8_t up_pressed;
    uint8_t down_pressed;
    uint8_t presses;

    TF2 = 0;

    mode_pressed = key_press(&mode_key, KEY_MODE);
    up_pressed = key_press(&speed_up_key, KEY_SPEED_UP);
    down_pressed = key_press(&speed_down_key, KEY_SPEED_DOWN);
    presses = mode_pressed + up_pressed + down_pressed;
    buzzer_tick(presses);

    if (up_pressed != down_pressed) {
        if (up_pressed && speed < sizeof(frame_ms) / sizeof(frame_ms[0]) - 1) {
            ++speed;
        }
        if (down_pressed && speed > 0) {
            --speed;
        }
    }

    if (mode_pressed) {
        frame = effects[mode].next_frames[frame];
        if (++mode == EFFECT_COUNT) {
            mode = 0;
        }
        led_write(effects[mode].frames[frame]);
        frame_elapsed = 0;
    }

    if (welcome_left) {
        if (!presses && --welcome_left) {
            return;
        }
        welcome_left = 0;
    } else if (!mode_pressed && ++frame_elapsed >= frame_ms[speed]) {
        frame_elapsed = 0;
        if (++frame == effects[mode].count) {
            frame = 0;
        }
        led_write(effects[mode].frames[frame]);
    }

    lcd_state = ((mode + 1u) << 4) | (speed + 1u);
}

void main(void)
{
    uint8_t shown = 0;

    EA = 0;
    LED_OE_N = 1;
    BUZZER_ENABLE_N = 1;
    LED_SHIFT_CLOCK = 0;
    LED_LATCH_CLOCK = 0;
    KEY_MODE = 1;
    KEY_SPEED_UP = 1;
    KEY_SPEED_DOWN = 1;

    led_write(0);
    LED_OE_N = 0;
    led_write(effects[0].frames[0]);
    lcd_init();

    T2CON = 0;
    RCAP2H = TH2 = (uint8_t)(TIMER2_RELOAD >> 8);
    RCAP2L = TL2 = (uint8_t)TIMER2_RELOAD;
    ET2 = 1;
    EA = 1;
    TR2 = 1;

    for (;;) {
        uint8_t state = lcd_state;

        if (state != shown) {
            lcd_status(state >> 4, state & 0x0Fu);
            shown = state;
        }
    }
}
