# debounce-short

- status: **PASS**
- timestamp_utc: `2026-12-14T15:41:17Z`
- HEX SHA-256: `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- sample_count: `3`
- method: Inject active-low P3.2 pulses during the welcome interval, then read linked IRAM state and watch the P1.2 latch fetch breakpoint.
- conditions: C52 model at 12 MHz, current HEX, pulse widths 1/5/20 ms, 40 ms release observation after each pulse.
- criterion: Mode remains 0 for the initial state and all three post-pulse samples, with zero P1.2 latch events.
- summary: Three low pulses of 1 ms, 5 ms, and 20 ms produced no mode event and no P1.2 latch event.

## Measurements

```json
{
  "pulse_widths_ms": [
    1,
    5,
    20
  ],
  "mode_samples": [
    0,
    0,
    0,
    0
  ],
  "latch_times_ms": [],
  "returncode": 0
}
```

Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).
