# Controls evidence run

- timestamp_utc: `2026-12-14T15:34:16Z`
- overall: **BLOCKED**
- simulator scope: `s51`, C52, 12 MHz, instruction-level only
- current HEX is measured directly from `firmware/build/heart_flow.ihx` and the run does not rebuild it

## Cases

| Case | Status | Samples | Summary |
| --- | --- | ---: | --- |

## Rerun

```sh
python3 tools/verify_controls.py
```

The script creates a new timestamped directory under `evidence/controls/` and keeps prior runs intact.
Raw simulator stdin is in each case's `commands.txt`. Raw simulator output is in each case's `raw.log`.
