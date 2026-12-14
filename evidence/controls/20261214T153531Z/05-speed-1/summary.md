# 05-speed-1

- status: **PASS**
- timestamp_utc: `2026-12-14T15:35:31Z`
- HEX SHA-256: `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- sample_count: `4`
- method: Set the speed with active-low P3.3/P3.4 presses, wait past the welcome interval, and measure P1.2 latch rising-edge intervals at a fetch breakpoint.
- conditions: C52 model at 12 MHz, requested speed 1, frame interval table {0: 280.0, 1: 220.0, 2: 160.0, 3: 110.0, 4: 70.0}, five latch edges and four intervals. Target speed case.
- criterion: All measured speeds remain 1, at least two consecutive intervals are within ±0.5 ms of 220 ms, and the setup state sequence matches [2, 1].
- summary: Speed 1 measured 4 intervals at [220.22, 220.22, 220.22, 220.22] ms against 220 ms, with 4 consecutive intervals within ±0.5 ms.

## Measurements

```json
{
  "setup_speed_samples": [
    2,
    1
  ],
  "expected_setup_speed_samples": [
    2,
    1
  ],
  "measurement_speed_samples": [
    1,
    1,
    1,
    1,
    1
  ],
  "latch_times_ms": [
    2103.344,
    2323.564,
    2543.784,
    2764.004,
    2984.224
  ],
  "intervals_ms": [
    220.22,
    220.22,
    220.22,
    220.22
  ],
  "expected_interval_ms": 220.0,
  "interval_errors_ms": [
    0.22,
    0.22,
    0.22,
    0.22
  ],
  "tolerance_ms": 0.5,
  "stable_run_intervals": 4,
  "returncode": 0
}
```

Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).
