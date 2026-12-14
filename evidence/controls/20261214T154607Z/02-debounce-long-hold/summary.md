# debounce-long-hold

- status: **PASS**
- timestamp_utc: `2026-12-14T15:46:07Z`
- HEX SHA-256: `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- sample_count: `1`
- method: Inject active-low P3.2, keep it low across multiple 1 ms ISR samples, release it, and observe P3.7 write events plus linked IRAM state.
- conditions: C52 model at 12 MHz, 100 ms held input, release followed by 100 ms observation, P3.7 write breakpoint.
- criterion: Starting at mode 0, exactly one mode change reaches final mode 1 and P3.7 has exactly one low transition.
- summary: A 100 ms held Mode key accepted once, changed mode 0→1, and produced one low P3.7 buzzer pulse.

## Measurements

```json
{
  "mode_samples": [
    0,
    0,
    1,
    1
  ],
  "mode_change_count": 1,
  "final_mode": 1,
  "p3_events": [
    {
      "time_ms": 120.7870000001,
      "p3": 127,
      "p3_7": 0
    },
    {
      "time_ms": 180.82100000015998,
      "p3": 255,
      "p3_7": 1
    }
  ],
  "low_p3_7_event_count": 1,
  "returncode": 0
}
```

Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).
