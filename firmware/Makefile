SDCC ?= sdcc
BUILD_DIR := build
TARGET := $(BUILD_DIR)/heart_flow
SOURCES := src/main.c src/effects.c src/lcd.c
HEADERS := include/board.h include/effects.h include/glyphs.h include/lcd.h
OBJECTS := $(patsubst src/%.c,$(BUILD_DIR)/%.rel,$(SOURCES))
CFLAGS := -mmcs51 --model-small --std-c11 -Iinclude

.PHONY: all clean

all: $(TARGET).ihx

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

$(TARGET).ihx: $(OBJECTS)
	$(SDCC) $(CFLAGS) -o $@ $(OBJECTS)

$(BUILD_DIR)/%.rel: src/%.c $(HEADERS) | $(BUILD_DIR)
	$(SDCC) $(CFLAGS) -c $< -o $@

clean:
	rm -rf $(BUILD_DIR)
