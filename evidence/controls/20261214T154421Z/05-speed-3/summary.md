# 05-speed-3

- status: **PASS**
- timestamp_utc: `2026-12-14T15:44:21Z`
- HEX SHA-256: `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- sample_count: `4`
- method: Set the speed with active-low P3.3/P3.4 presses, wait past the welcome interval, and measure P1.2 latch rising-edge intervals at a fetch breakpoint.
- conditions: C52 model at 12 MHz, requested speed 3, frame interval table {0: 280.0, 1: 220.0, 2: 160.0, 3: 110.0, 4: 70.0}, five latch edges and four intervals. Target speed case.
- criterion: All measured speeds remain 3, at least two consecutive intervals are within ±0.5 ms of 110 ms, and the setup state sequence matches [2, 3].
- summary: Speed 3 measured 4 intervals at [110.111, 110.11, 110.109, 110.111] ms against 110 ms, with 4 consecutive intervals within ±0.5 ms.

## Measurements

```json
{
  "setup_speed_samples": [
    2,
    3
  ],
  "expected_setup_speed_samples": [
    2,
    3
  ],
  "measurement_speed_samples": [
    3,
    3,
    3,
    3,
    3
  ],
  "latch_times_ms": [
    1993.234,
    2103.345,
    2213.455,
    2323.564,
    2433.675
  ],
  "intervals_ms": [
    110.111,
    110.11,
    110.109,
    110.111
  ],
  "expected_interval_ms": 110.0,
  "interval_errors_ms": [
    0.111,
    0.11,
    0.109,
    0.111
  ],
  "tolerance_ms": 0.5,
  "stable_run_intervals": 4,
  "returncode": 0
}
```

Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).
