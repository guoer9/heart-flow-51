#ifndef HEART_FLOW_BOARD_H
#define HEART_FLOW_BOARD_H

#include <8052.h>

#define LED_SHIFT_DATA  P1_0
#define LED_SHIFT_CLOCK P1_1
#define LED_LATCH_CLOCK P1_2
#define LED_OE_N        P1_3

#define LCD_RS          P1_4
#define LCD_ENABLE      P1_5
#define LCD_CS1_N       P1_6
#define LCD_CS2_N       P1_7
#define LCD_DATA        P2
#define LCD_RESET_N     P3_5

#define KEY_MODE        P3_2
#define KEY_SPEED_UP    P3_3
#define KEY_SPEED_DOWN  P3_4
#define BUZZER_ENABLE_N P3_7

#endif
