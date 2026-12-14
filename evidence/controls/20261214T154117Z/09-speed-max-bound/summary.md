# 09-speed-max-bound

- status: **PASS**
- timestamp_utc: `2026-12-14T15:41:17Z`
- HEX SHA-256: `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- sample_count: `4`
- method: Set the speed with active-low P3.3/P3.4 presses, wait past the welcome interval, and measure P1.2 latch rising-edge intervals at a fetch breakpoint.
- conditions: C52 model at 12 MHz, requested speed 4, frame interval table {0: 280.0, 1: 220.0, 2: 160.0, 3: 110.0, 4: 70.0}, five latch edges and four intervals. The third Speed-Up press is the upper-bound attempt and must leave speed at 4.
- criterion: All measured speeds remain 4, at least two consecutive intervals are within ±0.5 ms of 70 ms, and the setup state sequence matches [2, 3, 4, 4].
- summary: Speed 4 measured 4 intervals at [70.07, 70.069, 70.071, 70.072] ms against 70 ms, with 4 consecutive intervals within ±0.5 ms.

## Measurements

```json
{
  "setup_speed_samples": [
    2,
    3,
    4,
    4
  ],
  "expected_setup_speed_samples": [
    2,
    3,
    4,
    4
  ],
  "measurement_speed_samples": [
    4,
    4,
    4,
    4,
    4
  ],
  "latch_times_ms": [
    2083.325,
    2153.395,
    2223.464,
    2293.535,
    2363.607
  ],
  "intervals_ms": [
    70.07,
    70.069,
    70.071,
    70.072
  ],
  "expected_interval_ms": 70.0,
  "interval_errors_ms": [
    0.07,
    0.069,
    0.071,
    0.072
  ],
  "tolerance_ms": 0.5,
  "stable_run_intervals": 4,
  "returncode": 0
}
```

Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).
