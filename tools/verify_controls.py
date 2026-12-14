#!/usr/bin/env python3
"""Run repeatable s51 control-behaviour measurements against the current HEX."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


EXPECTED_HEX_SHA256 = "a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f"
FRAME_MS = {0: 280.0, 1: 220.0, 2: 160.0, 3: 110.0, 4: 70.0}
MEASUREMENT_TOLERANCE_MS = 0.5
SHORT_BOUNCE_WIDTHS_MS = (1, 5, 20)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def create_unique_run_dir(root: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for suffix in range(1000):
        name = stamp if suffix == 0 else f"{stamp}-{suffix:02d}"
        candidate = root / name
        try:
            candidate.mkdir(parents=True, exist_ok=False)
            return candidate
        except FileExistsError:
            continue
    raise RuntimeError(f"could not allocate an evidence directory below {root}")


def parse_layout(rst_path: Path) -> dict[str, int]:
    text = rst_path.read_text(encoding="utf-8")
    values: dict[str, int] = {}
    for symbol in ("_mode", "_speed", "_frame", "_welcome_left", "_frame_elapsed", "_lcd_state"):
        match = re.search(
            rf"^\s*([0-9A-Fa-f]+)\s+(?:\d+\s+)?{re.escape(symbol)}:\s*$",
            text,
            re.MULTILINE,
        )
        if not match:
            raise RuntimeError(f"{symbol} was not found in {rst_path}")
        values[symbol[1:]] = int(match.group(1), 16)

    latch = re.search(r"^\s*([0-9A-Fa-f]+)\s+.*\bsetb\s+_P1_2\b", text, re.MULTILINE)
    if not latch:
        raise RuntimeError(f"P1.2 latch SETB was not found in {rst_path}")
    values["latch_break"] = int(latch.group(1), 16) + 2
    values["latch_setb"] = int(latch.group(1), 16)
    return values


def parse_dump_records(raw: str, start: int, stop: int) -> list[dict[int, int]]:
    records: list[dict[int, int]] = []
    # s51 can interleave command echo with simulator output at a fetch
    # breakpoint. Match the dump address itself instead of requiring it at
    # column zero, while rejecting command arguments such as ``0x0e 0x19``.
    line_pattern = re.compile(r"0x([0-9A-Fa-f]{2})\s+((?:[0-9A-Fa-f]{2}\s+)+)", re.IGNORECASE)
    current: dict[int, int] | None = None
    for match in line_pattern.finditer(raw):
        address = int(match.group(1), 16)
        values: list[int] = []
        for token in match.group(2).split():
            if not re.fullmatch(r"[0-9A-Fa-f]{2}", token):
                break
            values.append(int(token, 16))
        if address == start:
            if current is not None:
                records.append(current)
            current = {}
        if current is not None and start <= address <= stop and values:
            current.update({address + offset: value for offset, value in enumerate(values)})
    if current is not None:
        records.append(current)
    return records


def parse_state_times(raw: str) -> list[float]:
    return [float(value) for value in re.findall(r"Total time since last reset=\s+([0-9.]+) sec", raw)]


def parse_latch_times(raw: str, address: int) -> list[float]:
    pattern = re.compile(
        rf"Stop at 0x{address:06x}:.*?Total time since last reset=\s+([0-9.]+) sec",
        re.IGNORECASE | re.DOTALL,
    )
    return [float(value) for value in pattern.findall(raw)]


def parse_p3_events(raw: str) -> list[dict[str, float | int]]:
    events: list[dict[str, float | int]] = []
    chunks = re.split(r"(?=Event `write' at sfr\[0xb0\])", raw)
    for chunk in chunks:
        if not chunk.startswith("Event `write' at sfr[0xb0]"):
            continue
        time_match = re.search(r"Total time since last reset=\s+([0-9.]+) sec", chunk)
        p3_match = re.search(r"^P3\s+([01]{8})\s+0x([0-9A-Fa-f]{2})", chunk, re.MULTILINE)
        if not time_match or not p3_match:
            continue
        events.append(
            {
                "time_ms": float(time_match.group(1)) * 1000.0,
                "p3": int(p3_match.group(2), 16),
                "p3_7": int(p3_match.group(1)[0]),
            }
        )
    return events


def run_s51(
    case_dir: Path,
    commands: list[str],
    s51: str,
    hex_path: Path,
) -> tuple[str, int]:
    command_text = "\n".join(commands) + "\n"
    write_text(case_dir / "commands.txt", command_text)
    invocation = f"$ {s51} -q -t C52 -X 12M {hex_path} < {case_dir / 'commands.txt'}\n"
    write_text(case_dir / "invocation.txt", invocation)

    try:
        completed = subprocess.run(
            [s51, "-q", "-t", "C52", "-X", "12M", str(hex_path)],
            cwd=hex_path.parents[2],
            input=command_text,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=60,
            check=False,
        )
        raw = completed.stdout
        return_code = completed.returncode
    except subprocess.TimeoutExpired as error:
        output = error.stdout or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        raw = output
        return_code = 124

    write_text(case_dir / "raw.log", raw)
    write_text(case_dir / "runner-status.txt", f"returncode={return_code}\n")
    return raw, return_code


def dump_command(layout: dict[str, int]) -> str:
    start = layout["mode"]
    stop = layout["lcd_state"]
    return f"dump iram 0x{start:02x} 0x{stop:02x}"


def state_from_record(record: dict[int, int], layout: dict[str, int]) -> dict[str, int]:
    return {
        "mode": record.get(layout["mode"], -1),
        "speed": record.get(layout["speed"], -1),
        "frame": record.get(layout["frame"], -1),
        "welcome_left_lo": record.get(layout["welcome_left"], -1),
        "welcome_left_hi": record.get(layout["welcome_left"] + 1, -1),
        "frame_elapsed_lo": record.get(layout["frame_elapsed"], -1),
        "frame_elapsed_hi": record.get(layout["frame_elapsed"] + 1, -1),
        "lcd_state": record.get(layout["lcd_state"], -1),
    }


def state_records(raw: str, layout: dict[str, int]) -> list[dict[str, int]]:
    return [
        state_from_record(record, layout)
        for record in parse_dump_records(raw, layout["mode"], layout["lcd_state"])
    ]


def intervals_ms(times: list[float]) -> list[float]:
    return [round(later - earlier, 6) for earlier, later in zip(times, times[1:])]


def longest_stable_run(values: list[float], expected: float, tolerance: float) -> int:
    best = current = 0
    for value in values:
        if abs(value - expected) <= tolerance:
            current += 1
            best = max(best, current)
        else:
            current = 0
    return best


def case_document(
    case_dir: Path,
    case_name: str,
    timestamp: str,
    hex_sha256: str,
    method: str,
    conditions: str,
    sample_count: int,
    criterion: str,
    status: str,
    summary: str,
    measurements: dict,
) -> dict:
    result = {
        "case": case_name,
        "directory": case_dir.name,
        "timestamp_utc": timestamp,
        "hex_sha256": hex_sha256,
        "method": method,
        "conditions": conditions,
        "sample_count": sample_count,
        "criterion": criterion,
        "status": status,
        "summary": summary,
        "measurements": measurements,
        "raw_commands": "commands.txt",
        "raw_log": "raw.log",
        "runner_status": "runner-status.txt",
    }
    write_text(case_dir / "result.json", json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    write_text(
        case_dir / "summary.md",
        "\n".join(
            [
                f"# {case_name}",
                "",
                f"- status: **{status}**",
                f"- timestamp_utc: `{timestamp}`",
                f"- HEX SHA-256: `{hex_sha256}`",
                f"- sample_count: `{sample_count}`",
                f"- method: {method}",
                f"- conditions: {conditions}",
                f"- criterion: {criterion}",
                f"- summary: {summary}",
                "",
                "## Measurements",
                "",
                "```json",
                json.dumps(measurements, ensure_ascii=False, indent=2),
                "```",
                "",
                "Raw inputs and outputs are in [commands.txt](commands.txt), [invocation.txt](invocation.txt), and [raw.log](raw.log).",
                "",
            ]
        ),
    )
    return result


def check_short_bounce(
    run_dir: Path,
    layout: dict[str, int],
    timestamp: str,
    hex_sha256: str,
    s51: str,
    hex_path: Path,
) -> dict:
    case_dir = run_dir / "01-debounce-short"
    case_dir.mkdir()
    dump = dump_command(layout)
    commands = ["step 100 ms", f"break 0x{layout['latch_break']:06x}", dump]
    for width in SHORT_BOUNCE_WIDTHS_MS:
        commands.extend(
            [
                "set hardware port[3] 0xfb",
                f"step {width} ms",
                "set hardware port[3] 0xff",
                "step 40 ms",
                "state",
                dump,
            ]
        )
    commands.append("quit")
    raw, return_code = run_s51(case_dir, commands, s51, hex_path)
    states = state_records(raw, layout)
    latch_times = parse_latch_times(raw, layout["latch_break"])
    modes = [state["mode"] for state in states]
    status = "PASS" if return_code == 0 and modes == [0, 0, 0, 0] and not latch_times else "ISSUES"
    summary = (
        "Three low pulses of 1 ms, 5 ms, and 20 ms produced no mode event and no P1.2 latch event."
        if status == "PASS"
        else "At least one short pulse changed mode or reached the P1.2 latch breakpoint."
    )
    return case_document(
        case_dir,
        "debounce-short",
        timestamp,
        hex_sha256,
        "Inject active-low P3.2 pulses during the welcome interval, then read linked IRAM state and watch the P1.2 latch fetch breakpoint.",
        "C52 model at 12 MHz, current HEX, pulse widths 1/5/20 ms, 40 ms release observation after each pulse.",
        len(SHORT_BOUNCE_WIDTHS_MS),
        "Mode remains 0 for the initial state and all three post-pulse samples, with zero P1.2 latch events.",
        status,
        summary,
        {
            "pulse_widths_ms": list(SHORT_BOUNCE_WIDTHS_MS),
            "mode_samples": modes,
            "latch_times_ms": [round(value * 1000.0, 3) for value in latch_times],
            "returncode": return_code,
        },
    )


def check_long_hold(
    run_dir: Path,
    layout: dict[str, int],
    timestamp: str,
    hex_sha256: str,
    s51: str,
    hex_path: Path,
) -> dict:
    case_dir = run_dir / "02-debounce-long-hold"
    case_dir.mkdir()
    dump = dump_command(layout)
    commands = [
        "step 100 ms",
        "break sfr w 0xb0",
        dump,
        "set hardware port[3] 0xfb",
        "step 100 ms",
        "state",
        "info hardware port[3]",
        dump,
        "step 100 ms",
        "state",
        "info hardware port[3]",
        dump,
        "set hardware port[3] 0xff",
        "step 100 ms",
        "state",
        "info hardware port[3]",
        dump,
        "quit",
    ]
    raw, return_code = run_s51(case_dir, commands, s51, hex_path)
    states = state_records(raw, layout)
    events = parse_p3_events(raw)
    low_events = [event for event in events if event["p3_7"] == 0]
    modes = [state["mode"] for state in states]
    mode_changes = sum(previous != current for previous, current in zip(modes, modes[1:]))
    status = "PASS" if return_code == 0 and modes and modes[0] == 0 and modes[-1] == 1 and mode_changes == 1 and len(low_events) == 1 else "ISSUES"
    summary = (
        "A 100 ms held Mode key accepted once, changed mode 0→1, and produced one low P3.7 buzzer pulse."
        if status == "PASS"
        else "The held key did not match the expected single accepted event and single buzzer pulse."
    )
    return case_document(
        case_dir,
        "debounce-long-hold",
        timestamp,
        hex_sha256,
        "Inject active-low P3.2, keep it low across multiple 1 ms ISR samples, release it, and observe P3.7 write events plus linked IRAM state.",
        "C52 model at 12 MHz, 100 ms held input, release followed by 100 ms observation, P3.7 write breakpoint.",
        1,
        "Starting at mode 0, exactly one mode change reaches final mode 1 and P3.7 has exactly one low transition.",
        status,
        summary,
        {
            "mode_samples": modes,
            "mode_change_count": mode_changes,
            "final_mode": modes[-1] if modes else None,
            "p3_events": events,
            "low_p3_7_event_count": len(low_events),
            "returncode": return_code,
        },
    )


def check_release_then_press(
    run_dir: Path,
    layout: dict[str, int],
    timestamp: str,
    hex_sha256: str,
    s51: str,
    hex_path: Path,
) -> dict:
    case_dir = run_dir / "03-release-then-press"
    case_dir.mkdir()
    dump = dump_command(layout)
    commands = [
        "step 100 ms",
        "break sfr w 0xb0",
        dump,
        "set hardware port[3] 0xfb",
        "step 100 ms",
        "state",
        "info hardware port[3]",
        dump,
        "set hardware port[3] 0xff",
        "step 100 ms",
        "state",
        "info hardware port[3]",
        dump,
        "set hardware port[3] 0xfb",
        "step 100 ms",
        "state",
        "info hardware port[3]",
        dump,
        "set hardware port[3] 0xff",
        "step 100 ms",
        "state",
        "info hardware port[3]",
        dump,
        "quit",
    ]
    raw, return_code = run_s51(case_dir, commands, s51, hex_path)
    states = state_records(raw, layout)
    events = parse_p3_events(raw)
    low_events = [event for event in events if event["p3_7"] == 0]
    modes = [state["mode"] for state in states]
    mode_changes = sum(previous != current for previous, current in zip(modes, modes[1:]))
    status = "PASS" if return_code == 0 and modes and modes[0] == 0 and modes[-1] == 2 and mode_changes == 2 and len(low_events) == 2 else "ISSUES"
    summary = (
        "Two separated presses were accepted as two events, giving mode 0→1→2 and two buzzer pulses."
        if status == "PASS"
        else "The release boundary did not separate the two presses as expected."
    )
    return case_document(
        case_dir,
        "release-then-press",
        timestamp,
        hex_sha256,
        "Inject two active-low P3.2 holds with a full release between them, observing P3.7 and linked IRAM after each transition.",
        "C52 model at 12 MHz, each press held for the 100 ms observation window, release before the second press.",
        2,
        "Starting at mode 0, exactly two mode changes reach final mode 2 and P3.7 has exactly two low transitions.",
        status,
        summary,
        {
            "mode_samples": modes,
            "mode_change_count": mode_changes,
            "final_mode": modes[-1] if modes else None,
            "p3_events": events,
            "low_p3_7_event_count": len(low_events),
            "returncode": return_code,
        },
    )


def check_mode_wrap(
    run_dir: Path,
    layout: dict[str, int],
    timestamp: str,
    hex_sha256: str,
    s51: str,
    hex_path: Path,
) -> dict:
    case_dir = run_dir / "04-mode-wrap"
    case_dir.mkdir()
    dump = dump_command(layout)
    commands = ["step 100 ms", f"break 0x{layout['latch_break']:06x}", dump]
    for _ in range(6):
        commands.extend(
            [
                "set hardware port[3] 0xfb",
                "step 30 ms",
                "state",
                dump,
                "set hardware port[3] 0xff",
                "step 30 ms",
            ]
        )
    commands.append("quit")
    raw, return_code = run_s51(case_dir, commands, s51, hex_path)
    states = state_records(raw, layout)
    latch_times = parse_latch_times(raw, layout["latch_break"])
    press_modes = [state["mode"] for state in states[1:]]
    expected = [1, 2, 3, 4, 5, 0]
    status = "PASS" if return_code == 0 and states and states[0]["mode"] == 0 and press_modes == expected and len(latch_times) == 6 else "ISSUES"
    summary = (
        "Six accepted Mode presses reached modes 1, 2, 3, 4, 5, then wrapped to 0, with one P1.2 latch event per press."
        if status == "PASS"
        else "The six-press sequence or its P1.2 latch-event count did not match the expected wraparound."
    )
    return case_document(
        case_dir,
        "mode-wrap",
        timestamp,
        hex_sha256,
        "Inject six 30 ms active-low P3.2 presses with 30 ms releases, reading linked IRAM after each accepted press and watching P1.2 latch events.",
        "C52 model at 12 MHz, six press/release cycles, current mode starts at 0.",
        6,
        "Accepted mode sequence is exactly 1, 2, 3, 4, 5, 0 and the latch breakpoint fires six times.",
        status,
        summary,
        {
            "initial_mode": states[0]["mode"] if states else None,
            "press_modes": press_modes,
            "expected_press_modes": expected,
            "latch_times_ms": [round(value * 1000.0, 3) for value in latch_times],
            "returncode": return_code,
        },
    )


def speed_actions(target: int) -> tuple[list[str], list[int]]:
    if target < 0 or target > 4:
        raise ValueError(f"speed target out of range: {target}")
    if target >= 2:
        return ["0xf7"] * (target - 2), list(range(3, target + 1))
    return ["0xef"] * (2 - target), list(range(1, target - 1, -1))


def check_speed_case(
    run_dir: Path,
    case_name: str,
    target: int,
    actions: list[str],
    expected_setup: list[int],
    layout: dict[str, int],
    timestamp: str,
    hex_sha256: str,
    s51: str,
    hex_path: Path,
    criterion_suffix: str,
) -> dict:
    case_dir = run_dir / case_name
    case_dir.mkdir()
    dump = dump_command(layout)
    commands = ["step 100 ms", dump]
    for port_value in actions:
        commands.extend(
            [
                f"set hardware port[3] {port_value}",
                "step 30 ms",
                dump,
                "set hardware port[3] 0xff",
                "step 30 ms",
            ]
        )
    commands.extend(["step 1800 ms", f"break 0x{layout['latch_break']:06x}"])
    for _ in range(5):
        commands.extend(["step 500 ms", "state", dump])
    commands.append("quit")
    raw, return_code = run_s51(case_dir, commands, s51, hex_path)
    states = state_records(raw, layout)
    latch_times = parse_latch_times(raw, layout["latch_break"])
    observed_intervals = intervals_ms([value * 1000.0 for value in latch_times])
    setup_count = 1 + len(actions)
    setup_speeds = [state["speed"] for state in states[:setup_count]]
    measured_speeds = [state["speed"] for state in states[-5:]]
    expected_interval = FRAME_MS[target]
    errors = [round(value - expected_interval, 6) for value in observed_intervals]
    stable_run = longest_stable_run(observed_intervals, expected_interval, MEASUREMENT_TOLERANCE_MS)
    status = (
        "PASS"
        if return_code == 0
        and setup_speeds == expected_setup
        and len(latch_times) == 5
        and measured_speeds == [target] * 5
        and stable_run >= 2
        and all(abs(error) <= MEASUREMENT_TOLERANCE_MS for error in errors)
        else "ISSUES"
    )
    summary = (
        f"Speed {target} measured {len(observed_intervals)} intervals at {observed_intervals} ms against {expected_interval:.0f} ms, with {stable_run} consecutive intervals within ±{MEASUREMENT_TOLERANCE_MS:.1f} ms."
        if status == "PASS"
        else f"Speed {target} did not meet the state, edge-count, or interval criterion."
    )
    return case_document(
        case_dir,
        case_name,
        timestamp,
        hex_sha256,
        "Set the speed with active-low P3.3/P3.4 presses, wait past the welcome interval, and measure P1.2 latch rising-edge intervals at a fetch breakpoint.",
        f"C52 model at 12 MHz, requested speed {target}, frame interval table {FRAME_MS}, five latch edges and four intervals. {criterion_suffix}",
        4,
        f"All measured speeds remain {target}, at least two consecutive intervals are within ±{MEASUREMENT_TOLERANCE_MS:.1f} ms of {expected_interval:.0f} ms, and the setup state sequence matches {expected_setup}.",
        status,
        summary,
        {
            "setup_speed_samples": setup_speeds,
            "expected_setup_speed_samples": expected_setup,
            "measurement_speed_samples": measured_speeds,
            "latch_times_ms": [round(value * 1000.0, 3) for value in latch_times],
            "intervals_ms": observed_intervals,
            "expected_interval_ms": expected_interval,
            "interval_errors_ms": errors,
            "tolerance_ms": MEASUREMENT_TOLERANCE_MS,
            "stable_run_intervals": stable_run,
            "returncode": return_code,
        },
    )


def check_animation_response(
    run_dir: Path,
    layout: dict[str, int],
    timestamp: str,
    hex_sha256: str,
    s51: str,
    hex_path: Path,
) -> dict:
    case_dir = run_dir / "10-animation-response"
    case_dir.mkdir()
    dump = dump_command(layout)
    commands = [
        "step 1800 ms",
        f"break 0x{layout['latch_break']:06x}",
        "step 300 ms",
        "state",
        dump,
        "set hardware port[3] 0xfb",
        "step 30 ms",
        "state",
        dump,
        "set hardware port[3] 0xff",
        "step 100 ms",
        "state",
        dump,
        "set hardware port[3] 0xf7",
        "step 30 ms",
        "state",
        dump,
        "set hardware port[3] 0xff",
        "step 300 ms",
        "state",
        dump,
        "quit",
    ]
    raw, return_code = run_s51(case_dir, commands, s51, hex_path)
    states = state_records(raw, layout)
    state_times = parse_state_times(raw)
    latch_times = parse_latch_times(raw, layout["latch_break"])
    mode_latency = (latch_times[1] - latch_times[0]) * 1000.0 if len(latch_times) >= 2 else None
    speed_latency = (latch_times[2] - state_times[2]) * 1000.0 if len(latch_times) >= 3 and len(state_times) >= 3 else None
    post_speed_interval = (latch_times[3] - latch_times[2]) * 1000.0 if len(latch_times) >= 4 else None
    status = (
        "PASS"
        if return_code == 0
        and len(states) == 5
        and len(state_times) == 5
        and len(latch_times) == 4
        and states[0]["mode"] == 0
        and states[1]["mode"] == 1
        and states[3]["speed"] == 3
        and mode_latency is not None
        and speed_latency is not None
        and post_speed_interval is not None
        and mode_latency <= 30.0
        and speed_latency <= 30.0
        and abs(post_speed_interval - FRAME_MS[3]) <= MEASUREMENT_TOLERANCE_MS
        else "ISSUES"
    )
    summary = (
        f"During animation, Mode caused a P1.2 latch after {mode_latency:.3f} ms and Speed changed to 3 with the next measured interval {post_speed_interval:.3f} ms."
        if status == "PASS"
        else "The in-animation mode or speed response did not meet the timing and state criteria."
    )
    return case_document(
        case_dir,
        "animation-response",
        timestamp,
        hex_sha256,
        "Let the animation run, inject Mode and Speed-Up while P1.2 frame-latch breakpoints are active, and read state at each response point.",
        "C52 model at 12 MHz, animation running at initial speed 2, mode input on P3.2, speed-up input on P3.3.",
        2,
        "Both inputs change live state within 30 ms, the mode latch occurs during animation, and the next stable interval is 110 ms at speed 3.",
        status,
        summary,
        {
            "state_samples": states,
            "state_times_ms": [round(value * 1000.0, 3) for value in state_times],
            "latch_times_ms": [round(value * 1000.0, 3) for value in latch_times],
            "mode_response_latency_ms": round(mode_latency, 6) if mode_latency is not None else None,
            "speed_response_latency_ms": round(speed_latency, 6) if speed_latency is not None else None,
            "post_speed_interval_ms": round(post_speed_interval, 6) if post_speed_interval is not None else None,
            "returncode": return_code,
        },
    )


def write_manifest(
    run_dir: Path,
    timestamp: str,
    hex_path: Path,
    hex_sha256: str,
    layout: dict[str, int],
    s51: str,
) -> None:
    files = [
        hex_path,
        hex_path.parents[1] / "src/main.c",
        hex_path.parents[1] / "include/board.h",
        hex_path.parents[1] / "src/effects.c",
        hex_path.parents[1] / "include/effects.h",
        hex_path.parent / "main.rst",
        hex_path.parent / "heart_flow.map",
        hex_path.parent / "main.lst",
        hex_path.parents[2] / "evidence/runs/20261214T144047Z/summary.txt",
        hex_path.parents[2] / "evidence/runs/20261214T144047Z/s51-pulses.txt",
    ]
    hashes: dict[str, str] = {}
    for path in files:
        if path.exists():
            hashes[str(path)] = sha256_file(path)
    write_text(run_dir / "timestamp.txt", timestamp + "\n")
    write_text(run_dir / "hex-sha256.txt", f"{hex_sha256}  {hex_path}\n")
    write_text(
        run_dir / "input-artifacts-sha256.txt",
        "\n".join(f"{digest}  {path}" for path, digest in hashes.items()) + "\n",
    )
    write_text(
        run_dir / "layout.txt",
        "\n".join(
            [
                "Parsed from firmware/build/main.rst without rebuilding.",
                f"latch_setb=0x{layout['latch_setb']:04x}",
                f"latch_break=0x{layout['latch_break']:04x}",
                f"mode=0x{layout['mode']:02x}",
                f"speed=0x{layout['speed']:02x}",
                f"frame=0x{layout['frame']:02x}",
                f"welcome_left=0x{layout['welcome_left']:02x}",
                f"frame_elapsed=0x{layout['frame_elapsed']:02x}",
                f"lcd_state=0x{layout['lcd_state']:02x}",
            ]
        )
        + "\n",
    )
    tool_lines = [
        f"s51_path={s51}",
        "s51_version:",
    ]
    version = subprocess.run([s51, "-v"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    tool_lines.extend(version.stdout.rstrip().splitlines())
    python_version = subprocess.run([sys.executable, "--version"], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    tool_lines.append(python_version.stdout.strip())
    write_text(run_dir / "tool-versions.txt", "\n".join(tool_lines) + "\n")
    write_text(
        run_dir / "manifest.json",
        json.dumps(
            {
                "timestamp_utc": timestamp,
                "hex_path": str(hex_path),
                "hex_sha256": hex_sha256,
                "expected_hex_sha256": EXPECTED_HEX_SHA256,
                "build_performed": False,
                "simulator": "s51",
                "cpu": "C52",
                "frequency": "12 MHz",
                "layout": layout,
                "input_hashes": hashes,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
    )


def write_index(run_dir: Path, timestamp: str, results: list[dict], overall: str) -> None:
    lines = [
        "# Controls evidence run",
        "",
        f"- timestamp_utc: `{timestamp}`",
        f"- overall: **{overall}**",
        "- simulator scope: `s51`, C52, 12 MHz, instruction-level only",
        "- current HEX is measured directly from `firmware/build/heart_flow.ihx` and the run does not rebuild it",
        "",
        "## Cases",
        "",
        "| Case | Status | Samples | Summary |",
        "| --- | --- | ---: | --- |",
    ]
    for result in results:
        case = result["case"]
        directory = result["directory"]
        lines.append(f"| [{case}](./{directory}/summary.md) | {result['status']} | {result['sample_count']} | {result['summary']} |")
    lines.extend(
        [
            "",
            "## Rerun",
            "",
            "```sh",
            "python3 tools/verify_controls.py",
            "```",
            "",
            "The script creates a new timestamped directory under `evidence/controls/` and keeps prior runs intact.",
            "Raw simulator stdin is in each case's `commands.txt`. Raw simulator output is in each case's `raw.log`.",
            "",
        ]
    )
    write_text(run_dir / "index.md", "\n".join(lines))


def write_top_level_readme(path: Path) -> None:
    if path.exists():
        return
    write_text(
        path,
        "# Controls evidence\n\n"
        "`verify_controls.py` runs the current `firmware/build/heart_flow.ihx` in `s51` with the C52 model at 12 MHz. It injects active-low keys through P3 and measures live state, P3.7 buzzer transitions, and P1.2 latch-edge timing.\n\n"
        "The script verifies the expected HEX SHA-256 before running and never invokes `make` or changes `firmware/build/`. Every execution creates a new timestamped directory. The run index, methods, criteria, commands, raw logs, hashes, and summaries are stored in that directory.\n\n"
        "Run from the repository root with\n\n"
        "```sh\n"
        "python3 tools/verify_controls.py\n"
        "```\n\n"
        "The evidence is limited to instruction-level `s51` simulation. It does not establish Proteus or physical-hardware behavior.\n",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--hex",
        dest="hex_path",
        type=Path,
        default=Path("firmware/build/heart_flow.ihx"),
        help="current Intel HEX path, relative to the repository root",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    hex_path = (repo_root / args.hex_path).resolve() if not args.hex_path.is_absolute() else args.hex_path.resolve()
    controls_root = repo_root / "evidence" / "controls"
    controls_root.mkdir(parents=True, exist_ok=True)
    write_top_level_readme(controls_root / "README.md")

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    run_dir = create_unique_run_dir(controls_root)
    s51 = shutil.which("s51")
    results: list[dict] = []

    if not hex_path.is_file():
        write_text(run_dir / "blocked.txt", f"Missing HEX: {hex_path}\n")
        write_index(run_dir, timestamp, [], "BLOCKED")
        print(f"BLOCKED hex_missing path={hex_path} evidence={run_dir}")
        return 2

    hex_sha256 = sha256_file(hex_path)
    if hex_sha256 != EXPECTED_HEX_SHA256:
        write_text(
            run_dir / "blocked.txt",
            f"HEX SHA-256 mismatch\nexpected={EXPECTED_HEX_SHA256}\nactual={hex_sha256}\npath={hex_path}\n",
        )
        write_text(run_dir / "hex-sha256.txt", f"{hex_sha256}  {hex_path}\n")
        write_index(run_dir, timestamp, [], "BLOCKED")
        print(f"BLOCKED hex_sha256={hex_sha256} expected={EXPECTED_HEX_SHA256} evidence={run_dir}")
        return 2

    if not s51:
        write_text(run_dir / "blocked.txt", "s51 was not found on PATH\n")
        write_text(run_dir / "hex-sha256.txt", f"{hex_sha256}  {hex_path}\n")
        write_index(run_dir, timestamp, [], "BLOCKED")
        print(f"BLOCKED s51_missing hex_sha256={hex_sha256} evidence={run_dir}")
        return 2

    rst_path = hex_path.parent / "main.rst"
    try:
        layout = parse_layout(rst_path)
    except Exception as error:
        write_text(run_dir / "blocked.txt", f"Could not parse {rst_path}: {error}\n")
        write_text(run_dir / "hex-sha256.txt", f"{hex_sha256}  {hex_path}\n")
        write_index(run_dir, timestamp, [], "BLOCKED")
        print(f"BLOCKED layout_parse error={error} evidence={run_dir}")
        return 2

    write_manifest(run_dir, timestamp, hex_path, hex_sha256, layout, s51)

    results.append(check_short_bounce(run_dir, layout, timestamp, hex_sha256, s51, hex_path))
    results.append(check_long_hold(run_dir, layout, timestamp, hex_sha256, s51, hex_path))
    results.append(check_release_then_press(run_dir, layout, timestamp, hex_sha256, s51, hex_path))
    results.append(check_mode_wrap(run_dir, layout, timestamp, hex_sha256, s51, hex_path))

    for target in range(5):
        actions, setup_tail = speed_actions(target)
        expected_setup = [2] + setup_tail
        results.append(
            check_speed_case(
                run_dir,
                f"05-speed-{target}",
                target,
                actions,
                expected_setup,
                layout,
                timestamp,
                hex_sha256,
                s51,
                hex_path,
                "Target speed case.",
            )
        )

    results.append(
        check_speed_case(
            run_dir,
            "09-speed-max-bound",
            4,
            ["0xf7"] * 3,
            [2, 3, 4, 4],
            layout,
            timestamp,
            hex_sha256,
            s51,
            hex_path,
            "The third Speed-Up press is the upper-bound attempt and must leave speed at 4.",
        )
    )
    results.append(
        check_speed_case(
            run_dir,
            "09-speed-min-bound",
            0,
            ["0xef"] * 3,
            [2, 1, 0, 0],
            layout,
            timestamp,
            hex_sha256,
            s51,
            hex_path,
            "The third Speed-Down press is the lower-bound attempt and must leave speed at 0.",
        )
    )
    results.append(check_animation_response(run_dir, layout, timestamp, hex_sha256, s51, hex_path))

    overall = "PASS" if all(result["status"] == "PASS" for result in results) else "ISSUES"
    write_index(run_dir, timestamp, results, overall)
    write_text(
        run_dir / "summary.txt",
        "\n".join(
            [
                f"overall={overall}",
                f"hex_sha256={hex_sha256}",
                f"case_count={len(results)}",
                f"pass_count={sum(result['status'] == 'PASS' for result in results)}",
                f"issues_count={sum(result['status'] == 'ISSUES' for result in results)}",
                f"evidence_dir={run_dir}",
                "simulator_scope=s51 C52 12 MHz instruction-level simulation only",
            ]
        )
        + "\n",
    )
    print(f"{overall} hex_sha256={hex_sha256} evidence={run_dir}")
    for result in results:
        print(f"{result['status']} {result['case']}: {result['summary']}")
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
