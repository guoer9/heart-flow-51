#include "board.h"
#include "lcd.h"
#include "glyphs.h"

enum {
    LOVE, HEART, FLOW, WATER, LIGHT, MODE_A, MODE_B, SPEED_A, SPEED_B, ICON, ONE
};

static unsigned char shown_mode;
static unsigned char shown_speed;

static void write_byte(unsigned char data)
{
    LCD_DATA = data;
    LCD_ENABLE = 1;
    __asm
        nop
    __endasm;
    LCD_ENABLE = 0;
}

static void select_half(unsigned char column)
{
    LCD_CS1_N = column >= 64;
    LCD_CS2_N = column < 64;
}

static void position(unsigned char column, unsigned char page)
{
    select_half(column);
    LCD_RS = 0;
    write_byte(0xb8 | page);
    write_byte(0x40 | (column & 63));
    LCD_RS = 1;
}

static void draw(unsigned char x, unsigned char page, unsigned char glyph)
{
    const __code unsigned char *pixels = glyphs[glyph];
    unsigned char row, i;
    for (row = 0; row < 2; ++row) {
        position(x, page + row);
        for (i = 0; i < 16; ++i) {
            if (i && x + i == 64)
                position(64, page + row);
            write_byte(*pixels++);
        }
    }
}

static void clear_pages(unsigned char start, unsigned char end)
{
    unsigned char page, column, i;
    for (page = start; page < end; ++page) {
        for (column = 0; column < 128; column += 64) {
            position(column, page);
            for (i = 0; i < 64; ++i)
                write_byte(0);
        }
    }
}

void lcd_init(void)
{
    unsigned char i;
    volatile unsigned int wait;
    LCD_RESET_N = 0;
    LCD_ENABLE = 0;
    LCD_RS = 0;
    select_half(0);
    for (wait = 0; wait < 1200; ++wait) {}
    LCD_RESET_N = 1;
    for (wait = 0; wait < 250; ++wait) {}
    write_byte(0xc0);
    select_half(64);
    write_byte(0xc0);
    clear_pages(0, 8);
    draw(0, 3, ICON);
    for (i = 0; i < 5; ++i)
        draw(24 + 16 * i, 3, LOVE + i);
    draw(112, 3, ICON);
    LCD_RS = 0;
    select_half(0);
    write_byte(0x3f);
    select_half(64);
    write_byte(0x3f);
    shown_mode = shown_speed = 0;
}

void lcd_status(unsigned char mode, unsigned char speed)
{
    if (!shown_mode) {
        clear_pages(3, 5);
        draw(32, 1, MODE_A);
        draw(48, 1, MODE_B);
        draw(32, 5, SPEED_A);
        draw(48, 5, SPEED_B);
    }
    if (shown_mode != mode) {
        draw(80, 1, ONE + mode - 1);
        shown_mode = mode;
    }
    if (shown_speed != speed) {
        draw(80, 5, ONE + speed - 1);
        shown_speed = speed;
    }
}
