# animation-response

- status: **PASS**
- timestamp_utc: `2026-12-14T15:41:17Z`
- HEX SHA-256: `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- sample_count: `2`
- method: Let the animation run, inject Mode and Speed-Up while P1.2 frame-latch breakpoints are active, and read state at each response point.
- conditions: C52 model at 12 MHz, animation running at initial speed 2, mode input on P3.2, speed-up input on P3.3.
- criterion: Both inputs change live state within 30 ms, the mode latch occurs during animation, and the next stable interval is 110 ms at speed 3.
- summary: During animation, Mode caused a P1.2 latch after 21.030 ms and Speed changed to 3 with the next measured interval 110.076 ms.

## Measurements

```json
{
  "state_samples": [
    {
      "mode": 0,
      "speed": 2,
      "frame": 2,
      "welcome_left_lo": 0,
      "welcome_left_hi": 0,
      "frame_elapsed_lo": 0,
      "frame_elapsed_hi": 0,
      "lcd_state": -1
    },
    {
      "mode": 1,
      "speed": 2,
      "frame": 2,
      "welcome_left_lo": 0,
      "welcome_left_hi": 0,
      "frame_elapsed_lo": 20,
      "frame_elapsed_hi": 0,
      "lcd_state": -1
    },
    {
      "mode": 1,
      "speed": 2,
      "frame": 2,
      "welcome_left_lo": 0,
      "welcome_left_hi": 0,
      "frame_elapsed_lo": 100,
      "frame_elapsed_hi": 0,
      "lcd_state": -1
    },
    {
      "mode": 1,
      "speed": 3,
      "frame": 3,
      "welcome_left_lo": 0,
      "welcome_left_hi": 0,
      "frame_elapsed_lo": 0,
      "frame_elapsed_hi": 0,
      "lcd_state": -1
    },
    {
      "mode": 1,
      "speed": 3,
      "frame": 4,
      "welcome_left_lo": 0,
      "welcome_left_hi": 0,
      "frame_elapsed_lo": 0,
      "frame_elapsed_hi": 0,
      "lcd_state": -1
    }
  ],
  "state_times_ms": [
    1892.133,
    1913.163,
    2013.163,
    2034.309,
    2144.385
  ],
  "latch_times_ms": [
    1892.133,
    1913.163,
    2034.309,
    2144.385
  ],
  "mode_response_latency_ms": 21.03,
  "speed_response_latency_ms": 21.146,
  "post_speed_interval_ms": 110.076,
  "returncode": 0
}
```

Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).
