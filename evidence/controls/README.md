# Controls evidence

`tools/verify_controls.py` runs the current `firmware/build/heart_flow.ihx` in `s51` with the C52 model at 12 MHz. It injects active-low keys through P3 and measures live state, P3.7 buzzer transitions, and P1.2 latch-edge timing.

The script verifies the expected HEX SHA-256 before running and never invokes `make` or changes `firmware/build/`. Every execution creates a new timestamped directory. The run index, methods, criteria, commands, raw logs, hashes, and summaries are stored in that directory.

Run from the repository root with

```sh
python3 tools/verify_controls.py
```

The evidence is limited to instruction-level `s51` simulation. It does not establish Proteus or physical-hardware behavior.
