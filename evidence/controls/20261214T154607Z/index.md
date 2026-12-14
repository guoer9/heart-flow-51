# Controls evidence run

- timestamp_utc: `2026-12-14T15:46:07Z`
- overall: **PASS**
- simulator scope: `s51`, C52, 12 MHz, instruction-level only
- current HEX is measured directly from `firmware/build/heart_flow.ihx` and the run does not rebuild it

## Cases

| Case | Status | Samples | Summary |
| --- | --- | ---: | --- |
| [debounce-short](./01-debounce-short/summary.md) | PASS | 3 | Three low pulses of 1 ms, 5 ms, and 20 ms produced no mode event and no P1.2 latch event. |
| [debounce-long-hold](./02-debounce-long-hold/summary.md) | PASS | 1 | A 100 ms held Mode key accepted once, changed mode 0→1, and produced one low P3.7 buzzer pulse. |
| [release-then-press](./03-release-then-press/summary.md) | PASS | 2 | Two separated presses were accepted as two events, giving mode 0→1→2 and two buzzer pulses. |
| [mode-wrap](./04-mode-wrap/summary.md) | PASS | 6 | Six accepted Mode presses reached modes 1, 2, 3, 4, 5, then wrapped to 0, with one P1.2 latch event per press. |
| [05-speed-0](./05-speed-0/summary.md) | PASS | 4 | Speed 0 measured 4 intervals at [280.281, 280.279, 280.281, 280.279] ms against 280 ms, with 4 consecutive intervals within ±0.5 ms. |
| [05-speed-1](./05-speed-1/summary.md) | PASS | 4 | Speed 1 measured 4 intervals at [220.22, 220.22, 220.22, 220.22] ms against 220 ms, with 4 consecutive intervals within ±0.5 ms. |
| [05-speed-2](./05-speed-2/summary.md) | PASS | 4 | Speed 2 measured 4 intervals at [160.16, 160.16, 160.16, 160.16] ms against 160 ms, with 4 consecutive intervals within ±0.5 ms. |
| [05-speed-3](./05-speed-3/summary.md) | PASS | 4 | Speed 3 measured 4 intervals at [110.111, 110.11, 110.109, 110.111] ms against 110 ms, with 4 consecutive intervals within ±0.5 ms. |
| [05-speed-4](./05-speed-4/summary.md) | PASS | 4 | Speed 4 measured 4 intervals at [70.07, 70.069, 70.071, 70.072] ms against 70 ms, with 4 consecutive intervals within ±0.5 ms. |
| [09-speed-max-bound](./09-speed-max-bound/summary.md) | PASS | 4 | Speed 4 measured 4 intervals at [70.07, 70.069, 70.071, 70.072] ms against 70 ms, with 4 consecutive intervals within ±0.5 ms. |
| [09-speed-min-bound](./09-speed-min-bound/summary.md) | PASS | 4 | Speed 0 measured 4 intervals at [280.279, 280.281, 280.279, 280.281] ms against 280 ms, with 4 consecutive intervals within ±0.5 ms. |
| [animation-response](./10-animation-response/summary.md) | PASS | 2 | During animation, Mode caused a P1.2 latch after 21.030 ms and Speed changed to 3 with the next measured interval 110.076 ms. |

## Rerun

```sh
python3 tools/verify_controls.py
```

The script creates a new timestamped directory under `evidence/controls/` and keeps prior runs intact.
Raw simulator stdin is in each case's `commands.txt`. Raw simulator output is in each case's `raw.log`.
