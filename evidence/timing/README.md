# Timer2 ISR timing evidence

目标是检查 12 MHz C52 仿真下，1 ms Timer2 ISR 执行 16 位 LED 移位时是否仍能在下一次入口前返回。

## Verdict

**PASS** applies to the 20 observed simulator samples.

- 普通 tick 5 次，`255 us`
- 动画帧移位 5 次，`803 us`
- 稳定模式键事件 5 次，`825 us`
- 三键同按事件 5 次，`859 us`
- 最大观测值为 `859 us`，相对 1 ms 预算剩余 `141 us`
- 所有动画帧和按键事件都观察到 16 个 P1.1 移位时钟上升沿
- 目标 ISR 相邻入口间隔观测范围为 `1000–1002 us`

这些是观测值，不能作为硬件最坏上界。

## Inputs

- 固件 `firmware/build/heart_flow.ihx`
- 固件 SHA-256 `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`
- SDCC listing `firmware/build/main.rst`
- `main.rst` SHA-256 `f1ab088f6455ccf995672a88fc2966810d0ef6ff716a85cb9e00cc4659aa026c`
- Simulator `/opt/homebrew/bin/s51` version `0.9.9`
- CPU model `C52`
- Crystal frequency `12 MHz`
- 构建命令未执行，现有 HEX 和共享构建目录保持只读

## Measurement boundaries

`firmware/build/main.rst` identifies these instruction addresses.

- ISR start uses fetch of `0x0196`, the first `PUSH bits` in `timer2_isr`
- ISR end uses fetch of `0x0357`, the `RETI` instruction before its execution
- LED shift clock uses the `bits[0x91]` write event for P1.1
- A shift high event is reported at PC `0x0108`, immediately after `SETB P1.1`
- LED latch uses the `bits[0x92]` write event for P1.2
- A latch high event is reported at PC `0x0118`, immediately after `SETB P1.2`
- Low-going events at PC `0x010a` and `0x011a` are retained in the trace and excluded from rising-edge counts

`s51` reports simulated oscillator clocks. At 12 MHz, one clock is `0.083333 us`. The duration in `samples.tsv` is `(RETI fetch clocks - ISR entry clocks) / 12`.

The complete `RETI` instruction is not included in that interval. Its listing cost is 24 clocks, so adding its execution gives an inferred `+2 us`. The maximum remains below 1 ms at `861 us` under that inference.

## Scenarios

Each sample is an independent `s51` process. The script waits past the 1500 ms welcome period before measuring ordinary runtime behavior.

| Scenario | Input sequence | Sample selection |
| --- | --- | --- |
| ordinary | no key input, 8 ms capture window | complete ISR without latch |
| animation | no key input, capture around the first post-welcome frame | complete ISR containing a latch high event |
| mode_key | P3 outside value `0xfb`, hold 30 ms, release with `0xff` | complete ISR containing the mode-event latch |
| three_keys | P3 outside value `0xe3`, hold 30 ms, release with `0xff` | complete ISR containing the simultaneous-event latch |

The low input window exceeds the firmware debounce interval of 20 ms. The recorded key-event latch occurs before the first possible animation frame in these runs, so it is attributed to the requested key path.

## Results

| Scenario | N | Duration range | Entry to latch | Latch to RETI fetch | Shift highs |
| --- | ---: | ---: | ---: | ---: | ---: |
| ordinary | 5 | 255–255 us | n/a | n/a | 0 |
| animation | 5 | 803–803 us | 763 us | 40 us | 16 each |
| mode_key | 5 | 825–825 us | 771 us | 54 us | 16 each |
| three_keys | 5 | 859–859 us | 805 us | 54 us | 16 each |

The raw samples and clock counts are in `samples.tsv`. The event-level trace is in `trace.tsv`.

## Reproduction

Run from the project root.

```sh
python3 evidence/timing/measure_timing.py
```

The script verifies the supplied HEX SHA before running. It invokes only `s51 -q -t C52 -X 12M`, records one command file and one raw log per sample, parses the ISR and port events, and compares input hashes before and after the run.

## Artifacts

- `measure_timing.py` is the rerunnable measurement tool
- `summary.txt` is the machine-readable verdict
- `metadata.txt` records simulator, frequency, input SHA, and host context
- `samples.tsv` contains the 20 selected samples and adjacent entry intervals
- `trace.tsv` contains parsed entry, RETI, shift-clock, and latch events
- `commands/` contains the exact s51 command input for every run
- `raw/` contains the readable s51 output for every run
- `input-hashes-before.txt` and `input-hashes-after.txt` verify the firmware source files and every file in the shared `firmware/build/` directory were unchanged

## Limitations

`s51` is instruction-level simulation. The result does not model hardware oscillator tolerance, interrupt latency from external circuitry, SN74HC595 propagation, LED load, electrical noise, or the physical key signal. The high host load recorded in `metadata.txt` does not enter the simulated clock result. No source, HEX, or build artifact was changed, and no commit was made.
