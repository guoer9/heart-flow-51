# release-then-press

- status: **PASS**
- timestamp_utc: `2026-12-14T15:44:21Z`
- HEX SHA-256: `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- sample_count: `2`
- method: Inject two active-low P3.2 holds with a full release between them, observing P3.7 and linked IRAM after each transition.
- conditions: C52 model at 12 MHz, each press held for the 100 ms observation window, release before the second press.
- criterion: Starting at mode 0, exactly two mode changes reach final mode 2 and P3.7 has exactly two low transitions.
- summary: Two separated presses were accepted as two events, giving mode 0→1→2 and two buzzer pulses.

## Measurements

```json
{
  "mode_samples": [
    0,
    0,
    1,
    1,
    2
  ],
  "mode_change_count": 2,
  "final_mode": 2,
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
    },
    {
      "time_ms": 201.868000000181,
      "p3": 127,
      "p3_7": 0
    },
    {
      "time_ms": 261.90199999991097,
      "p3": 255,
      "p3_7": 1
    }
  ],
  "low_p3_7_event_count": 2,
  "returncode": 0
}
```

Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).
