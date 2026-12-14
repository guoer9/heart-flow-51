# mode-wrap

- status: **PASS**
- timestamp_utc: `2026-12-14T15:41:17Z`
- HEX SHA-256: `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- sample_count: `6`
- method: Inject six 30 ms active-low P3.2 presses with 30 ms releases, reading linked IRAM after each accepted press and watching P1.2 latch events.
- conditions: C52 model at 12 MHz, six press/release cycles, current mode starts at 0.
- criterion: Accepted mode sequence is exactly 1, 2, 3, 4, 5, 0 and the latch breakpoint fires six times.
- summary: Six accepted Mode presses reached modes 1, 2, 3, 4, 5, then wrapped to 0, with one P1.2 latch event per press.

## Measurements

```json
{
  "initial_mode": 0,
  "press_modes": [
    1,
    2,
    3,
    4,
    5,
    0
  ],
  "expected_press_modes": [
    1,
    2,
    3,
    4,
    5,
    0
  ],
  "latch_times_ms": [
    121.373,
    172.415,
    223.466,
    274.517,
    325.567,
    376.621
  ],
  "returncode": 0
}
```

Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).
