#!/usr/bin/env python3
"""Measure Timer2 ISR paths in the supplied HEX with s51 only."""

from __future__ import annotations

import gzip
import hashlib
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
HEX = ROOT / "firmware" / "build" / "heart_flow.ihx"
RST = ROOT / "firmware" / "build" / "main.rst"
EXPECTED_HEX_SHA256 = "a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f"
FREQUENCY_HZ = 12_000_000
CLOCKS_PER_MICROSECOND = FREQUENCY_HZ / 1_000_000
ISR_ENTRY = 0x0196
RETI_FETCH = 0x0357
LATCH_HIGH_AFTER_SETB = 0x0118
LATCH_LOW_AFTER_CLR = 0x011A
SHIFT_HIGH_AFTER_SETB = 0x0108
SHIFT_LOW_AFTER_CLR = 0x010A

STATE_RE = re.compile(
    r"CPU state=\s*OK PC=\s*0x([0-9a-fA-F]+) frequency=\s*([0-9]+) HZ"
)
TIME_RE = re.compile(
    r"Total time since last reset=\s*([0-9.eE+-]+) sec \(([0-9]+) clks\)"
)


@dataclass(frozen=True)
class Event:
    run_id: str
    kind: str
    pc: int
    clks: int
    label: str

    @property
    def time_us(self) -> float:
        return self.clks / CLOCKS_PER_MICROSECOND


@dataclass
class ISRRecord:
    entry: Event
    reti: Event | None
    latches: list[Event]
    shifts: list[Event]

    @property
    def complete(self) -> bool:
        return self.reti is not None

    @property
    def duration_us(self) -> float:
        assert self.reti is not None
        return (self.reti.clks - self.entry.clks) / CLOCKS_PER_MICROSECOND


@dataclass(frozen=True)
class Sample:
    scenario: str
    sample_number: int
    run_id: str
    entry_clks: int
    latch_clks: int | None
    reti_clks: int
    duration_us: float
    entry_to_latch_us: float | None
    latch_to_reti_us: float | None
    previous_entry_interval_us: float | None
    next_entry_interval_us: float | None
    shift_high_count: int


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def input_files() -> list[Path]:
    build_files = [
        path
        for path in sorted((ROOT / "firmware" / "build").iterdir())
        if path.is_file()
    ]
    return [
        ROOT / "firmware" / "Makefile",
        *sorted((ROOT / "firmware" / "src").glob("*.c")),
        *sorted((ROOT / "firmware" / "include").glob("*.h")),
        *build_files,
    ]


def hash_inputs() -> dict[str, str]:
    return {str(path.relative_to(ROOT)): sha256(path) for path in input_files()}


def write_hashes(name: str, hashes: dict[str, str]) -> None:
    path = OUT / name
    path.write_text(
        "".join(f"{digest}  {relative}\n" for relative, digest in hashes.items()),
        encoding="utf-8",
    )


def s51_version(s51: str) -> str:
    result = subprocess.run(
        [s51, "-v"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    return (result.stdout + result.stderr).strip()


def scenario_commands(scenario: str) -> str:
    lines = ["step 1600 ms"]
    if scenario == "animation":
        lines = ["step 1700 ms"]
    lines.extend(
        [
            f"break 0x{ISR_ENTRY:04x}",
            "commands 1 echo ENTRY;state;run",
            f"break 0x{RETI_FETCH:04x}",
            "commands 2 echo RETI;state;run",
            "break bits w 0x92",
            "commands 3 echo LATCH;state;run",
            "break bits w 0x91",
            "commands 4 echo SHIFT;state;run",
        ]
    )
    if scenario == "ordinary":
        lines.append("step 8 ms")
    elif scenario == "animation":
        lines.append("step 40 ms")
    elif scenario == "mode_key":
        lines.extend(
            [
                "set hardware port[3] 0xfb",
                "step 30 ms",
                "set hardware port[3] 0xff",
                "step 5 ms",
            ]
        )
    elif scenario == "three_keys":
        lines.extend(
            [
                "set hardware port[3] 0xe3",
                "step 30 ms",
                "set hardware port[3] 0xff",
                "step 5 ms",
            ]
        )
    else:
        raise ValueError(f"unknown scenario {scenario}")
    lines.append("quit")
    return "\n".join(lines) + "\n"


def event_kind(pc: int) -> str | None:
    if pc == ISR_ENTRY:
        return "entry"
    if pc == RETI_FETCH:
        return "reti"
    if pc == LATCH_HIGH_AFTER_SETB:
        return "latch_high"
    if pc == LATCH_LOW_AFTER_CLR:
        return "latch_low"
    if pc == SHIFT_HIGH_AFTER_SETB:
        return "shift_high"
    if pc == SHIFT_LOW_AFTER_CLR:
        return "shift_low"
    return None


def parse_events(run_id: str, output: str) -> list[Event]:
    events: list[Event] = []
    pending_pc: int | None = None
    pending_frequency: int | None = None
    pending_label = ""
    for line in output.splitlines():
        if line in {"ENTRY", "RETI", "LATCH", "SHIFT"}:
            pending_label = line
            continue
        state_match = STATE_RE.search(line)
        if state_match:
            pending_pc = int(state_match.group(1), 16)
            pending_frequency = int(state_match.group(2))
            continue
        time_match = TIME_RE.search(line)
        if time_match and pending_pc is not None and pending_frequency == FREQUENCY_HZ:
            kind = event_kind(pending_pc)
            if kind is not None:
                events.append(
                    Event(
                        run_id=run_id,
                        kind=kind,
                        pc=pending_pc,
                        clks=int(time_match.group(2)),
                        label=pending_label,
                    )
                )
            pending_pc = None
            pending_frequency = None
            pending_label = ""
    return events


def pair_isrs(events: list[Event]) -> list[ISRRecord]:
    records: list[ISRRecord] = []
    active: ISRRecord | None = None
    for event in events:
        if event.kind == "entry":
            active = ISRRecord(entry=event, reti=None, latches=[], shifts=[])
            records.append(active)
        elif event.kind == "latch_high" and active is not None and not active.complete:
            active.latches.append(event)
        elif event.kind == "shift_high" and active is not None and not active.complete:
            active.shifts.append(event)
        elif event.kind == "reti" and active is not None and not active.complete:
            active.reti = event
            active = None
    return records


def choose_record(scenario: str, records: list[ISRRecord]) -> ISRRecord:
    complete = [record for record in records if record.complete]
    if scenario == "ordinary":
        candidates = [record for record in complete if not record.latches]
        if len(candidates) < 5:
            raise RuntimeError(f"{scenario}: expected 5 ordinary ISR samples, got {len(candidates)}")
        return candidates[len(candidates) // 2]
    candidates = [record for record in complete if record.latches]
    if not candidates:
        raise RuntimeError(f"{scenario}: no ISR with a LED latch event")
    return candidates[0]


def sample_from_record(
    scenario: str,
    sample_number: int,
    record: ISRRecord,
    records: list[ISRRecord],
) -> Sample:
    assert record.reti is not None
    complete = [item for item in records if item.complete]
    index = complete.index(record)
    previous = complete[index - 1] if index else None
    following = complete[index + 1] if index + 1 < len(complete) else None
    latch = record.latches[0] if record.latches else None
    return Sample(
        scenario=scenario,
        sample_number=sample_number,
        run_id=record.entry.run_id,
        entry_clks=record.entry.clks,
        latch_clks=latch.clks if latch else None,
        reti_clks=record.reti.clks,
        duration_us=record.duration_us,
        entry_to_latch_us=(latch.clks - record.entry.clks) / CLOCKS_PER_MICROSECOND
        if latch
        else None,
        latch_to_reti_us=(record.reti.clks - latch.clks) / CLOCKS_PER_MICROSECOND
        if latch
        else None,
        previous_entry_interval_us=(record.entry.clks - previous.entry.clks) / CLOCKS_PER_MICROSECOND
        if previous
        else None,
        next_entry_interval_us=(following.entry.clks - record.entry.clks) / CLOCKS_PER_MICROSECOND
        if following
        else None,
        shift_high_count=len(record.shifts),
    )


def write_raw(run_id: str, output: str) -> str:
    raw_dir = OUT / "raw"
    raw_dir.mkdir(exist_ok=True)
    data = output.encode("utf-8")
    if len(data) > 1_000_000:
        path = raw_dir / f"{run_id}.s51.log.gz"
        with gzip.open(path, "wb", compresslevel=9) as handle:
            handle.write(data)
    else:
        path = raw_dir / f"{run_id}.s51.log"
        path.write_bytes(data)
    return str(path.relative_to(OUT))


def run_one(s51: str, run_id: str, scenario: str) -> tuple[list[Event], str]:
    commands = scenario_commands(scenario)
    command_path = OUT / "commands" / f"{run_id}.txt"
    command_path.parent.mkdir(exist_ok=True)
    command_path.write_text(commands, encoding="utf-8")
    result = subprocess.run(
        [s51, "-q", "-t", "C52", "-X", "12M", str(HEX)],
        cwd=ROOT,
        input=commands,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    output = result.stdout + result.stderr
    raw_path = write_raw(run_id, output)
    if result.returncode != 0:
        raise RuntimeError(f"{run_id}: s51 exited {result.returncode}, raw={raw_path}")
    events = parse_events(run_id, output)
    return events, raw_path


def format_optional(value: float | None) -> str:
    return "" if value is None else f"{value:.6f}"


def write_trace(rows: list[Event]) -> None:
    path = OUT / "trace.tsv"
    with path.open("w", encoding="utf-8") as handle:
        handle.write("run_id\tkind\tpc\tclock_us\tclks\tlabel\n")
        for event in rows:
            handle.write(
                f"{event.run_id}\t{event.kind}\t0x{event.pc:04x}\t"
                f"{event.time_us:.6f}\t{event.clks}\t{event.label}\n"
            )


def write_samples(samples: list[Sample]) -> None:
    path = OUT / "samples.tsv"
    with path.open("w", encoding="utf-8") as handle:
        handle.write(
            "scenario\tsample\trun_id\tentry_clks\tlatch_clks\treti_clks\t"
            "duration_us\tentry_to_latch_us\tlatch_to_reti_us\t"
            "previous_entry_interval_us\tnext_entry_interval_us\tshift_high_count\n"
        )
        for sample in samples:
            handle.write(
                f"{sample.scenario}\t{sample.sample_number}\t{sample.run_id}\t"
                f"{sample.entry_clks}\t{sample.latch_clks or ''}\t{sample.reti_clks}\t"
                f"{sample.duration_us:.6f}\t{format_optional(sample.entry_to_latch_us)}\t"
                f"{format_optional(sample.latch_to_reti_us)}\t"
                f"{format_optional(sample.previous_entry_interval_us)}\t"
                f"{format_optional(sample.next_entry_interval_us)}\t"
                f"{sample.shift_high_count}\n"
            )


def write_metadata(before: dict[str, str], after: dict[str, str], s51: str) -> None:
    lines = [
        f"hex_sha256={sha256(HEX)}",
        f"expected_hex_sha256={EXPECTED_HEX_SHA256}",
        f"main_rst_sha256={sha256(RST)}",
        f"s51={s51}",
        f"s51_version={s51_version(s51)}",
        f"s51_command={s51} -q -t C52 -X 12M {HEX}",
        f"frequency_hz={FREQUENCY_HZ}",
        f"cwd={ROOT}",
        "build_invoked=no",
        "timing_source=simulated clocks from s51 state output",
        "host_uptime="
        + subprocess.run(["uptime"], capture_output=True, text=True, check=False).stdout.strip(),
    ]
    try:
        logical_cpu = subprocess.run(
            ["sysctl", "-n", "hw.ncpu", "hw.logicalcpu"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip().replace("\n", ",")
        lines.append(f"host_logical_cpu={logical_cpu}")
    except OSError:
        pass
    (OUT / "metadata.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_hashes("input-hashes-before.txt", before)
    write_hashes("input-hashes-after.txt", after)


def write_summary(samples: list[Sample], raw_paths: list[str]) -> None:
    required = {"ordinary", "animation", "mode_key", "three_keys"}
    counts = {scenario: sum(sample.scenario == scenario for sample in samples) for scenario in required}
    failures: list[str] = []
    for scenario, count in counts.items():
        if count < 5:
            failures.append(f"{scenario}_samples={count}<5")
    over_budget = [sample for sample in samples if sample.duration_us >= 1000.0]
    if over_budget:
        failures.append(
            "over_1ms="
            + ",".join(f"{sample.scenario}-{sample.sample_number}" for sample in over_budget)
        )
    wrong_shift_count = [
        sample for sample in samples if sample.scenario != "ordinary" and sample.shift_high_count != 16
    ]
    if wrong_shift_count:
        failures.append(
            "shift_high_count_not_16="
            + ",".join(f"{sample.scenario}-{sample.sample_number}" for sample in wrong_shift_count)
        )
    verdict = "PASS" if not failures else "ISSUES"
    max_sample = max(samples, key=lambda sample: sample.duration_us)
    lines = [
        verdict,
        "scope=observed simulator samples, not a worst-case hardware upper bound",
        f"sample_count={len(samples)}",
        f"max_observed_duration_us={max_sample.duration_us:.6f}",
        f"max_observed_case={max_sample.scenario}-{max_sample.sample_number}",
        f"budget_us=1000.000000",
        "counts=" + ",".join(f"{key}:{counts[key]}" for key in sorted(counts)),
        "raw_logs=" + ",".join(raw_paths),
    ]
    if failures:
        lines.append("issues=" + ";".join(failures))
    (OUT / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    if not HEX.is_file() or not RST.is_file():
        print(f"BLOCKED missing input {HEX} or {RST}", file=sys.stderr)
        return 2
    actual_hex_sha = sha256(HEX)
    if actual_hex_sha != EXPECTED_HEX_SHA256:
        print(
            f"BLOCKED HEX SHA mismatch expected={EXPECTED_HEX_SHA256} actual={actual_hex_sha}",
            file=sys.stderr,
        )
        return 2
    s51 = shutil.which("s51")
    if s51 is None:
        print("BLOCKED s51 not found", file=sys.stderr)
        return 2

    before = hash_inputs()
    for directory in [OUT / "commands", OUT / "raw"]:
        directory.mkdir(exist_ok=True)

    scenarios = ["ordinary", "animation", "mode_key", "three_keys"]
    all_events: list[Event] = []
    all_samples: list[Sample] = []
    raw_paths: list[str] = []
    run_number = 0
    try:
        for scenario in scenarios:
            for sample_number in range(1, 6):
                run_number += 1
                run_id = f"{scenario}-{sample_number:02d}"
                events, raw_path = run_one(s51, run_id, scenario)
                raw_paths.append(raw_path)
                all_events.extend(events)
                records = pair_isrs(events)
                record = choose_record(scenario, records)
                all_samples.append(sample_from_record(scenario, sample_number, record, records))
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        (OUT / "summary.txt").write_text(f"BLOCKED\nruns_completed={run_number}\nerror={error}\n", encoding="utf-8")
        print(f"BLOCKED {error}", file=sys.stderr)
        return 2

    after = hash_inputs()
    write_trace(all_events)
    write_samples(all_samples)
    write_metadata(before, after, s51)
    if before != after:
        (OUT / "summary.txt").write_text("ISSUES\ninput_hashes_changed=yes\n", encoding="utf-8")
        print("ISSUES input hashes changed", file=sys.stderr)
        return 1
    write_summary(all_samples, raw_paths)
    print((OUT / "summary.txt").read_text(encoding="utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
