#!/usr/bin/env python3
"""Capture s51 pins and check the latched LED states of the supplied HEX."""
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import os
import shlex
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
HEX = HERE.parents[1] / "firmware/build/heart_flow.ihx"
EXPECTED_SHA = "a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f"
# Expected lit positions L0–L15, transcribed from the project design/source.
# Keep these explicit so the check does not read executable data as its oracle.
LED_RINGS = (
    tuple((i,) for i in range(16)),
    tuple((i, i + 8) for i in range(8)),
    ((8,), (7, 9), (6, 10), (5, 11), (4, 12), (3, 13), (2, 14), (1, 15), (0,)),
    ((1, 2, 3), (3, 4, 5), (5, 6, 7), (13, 14, 15), (11, 12, 13), (9, 10, 11)),
    ((0,), (0, 1, 15), (0, 1, 2, 3, 13, 14, 15),
     (*range(6), *range(11, 16)), (*range(8), *range(9, 16)),
     (*range(6), *range(11, 16)), (0, 1, 2, 3, 13, 14, 15), (0, 1, 15)),
    ((0, 1, 2, 14, 15), (2, 3, 4, 12, 13, 14), (3, 4, 5, 11, 12, 13),
     (4, 5, 6, 10, 11, 12), (5, 6, 7, 9, 10, 11), (6, 7, 8, 9, 10), (7, 8, 9)),
)
MASKS = tuple(tuple(sum(1 << led for led in frame) for frame in ring) for ring in LED_RINGS)


@dataclass(frozen=True)
class Latch:
    time_ps: int
    oe_n: int
    ser_bits: str
    near: int
    far: int

    @property
    def mask(self):
        return (self.far << 8) | self.near


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def commands():
    lines = [
        'set hw vcd add port_1_cfg 2 3 0',
        'set hw vcd add port_3_cfg 2 2',
        'set hw vcd output "pins.vcd"',
        'set hw vcd start',
        'info hw vcd',
        'step 4500 ms',
    ]
    for ring in (*MASKS[1:], MASKS[0]):
        lines.extend((
            'set hw port[3] 0xfb',
            'step 55 ms',
            'set hw port[3] 0xff',
            f'step {len(ring) * 160 + 220} ms',
        ))
    lines.extend(('set hw vcd stop', 'quit'))
    return '\n'.join(lines) + '\n'


def read_vcd(path):
    symbols = {}
    scale = None
    time_ps = 0
    for line in path.read_text().splitlines():
        if line.startswith('$timescale '):
            scale = line.split()[1]
        elif line.startswith('$var '):
            _, _, width, symbol, name, _ = line.split()
            symbols[symbol] = (name, int(width))
        elif line.startswith('$enddefinitions'):
            require(scale == '1ps', f'Unexpected VCD timescale: {scale}')
            require(set(symbols.values()) == {('port1_value[3:0]', 4), ('port3_value.2', 1)},
                    f'Unexpected VCD channels: {symbols}')
        elif line.startswith('#'):
            next_time = int(line[1:])
            require(next_time >= time_ps, 'VCD timestamps went backwards')
            time_ps = next_time
        elif line.startswith('b'):
            bits, symbol = line[1:].split()
            yield time_ps, symbols[symbol][0], int(bits, 2)
        elif line[:1] in ('0', '1'):
            yield time_ps, symbols[line[1:]][0], int(line[0])


def decode(path):
    port = key = None
    near = far = 0  # First 16 shifts overwrite the unknown power-up shift registers.
    serial = []
    latches = []
    oe_edges = []
    key_edges = []
    for time_ps, signal, value in read_vcd(path):
        if signal == 'port3_value.2':
            if value != key:
                key_edges.append((time_ps, value))
                key = value
            continue
        if port is None:
            require(time_ps == 0 and value == 0xF, 'Missing reset pin levels of P1[3:0]')
            port = value
            continue

        rising = value & ~port
        if (port ^ value) & 0b1000:
            oe_edges.append((time_ps, value >> 3))
        if rising & 0b0010:
            require(not (port ^ value) & 0b0001, f'SER changed on SHCP edge at {time_ps} ps')
            require(not rising & 0b0100, f'SHCP and STCP rose together at {time_ps} ps')
            ser = value & 1
            far = ((far << 1) | (near >> 7)) & 0xFF
            near = ((near << 1) | ser) & 0xFF
            serial.append(str(ser))
        if rising & 0b0100:
            require(len(serial) == 16, f'STCP at {time_ps} ps after {len(serial)} SHCP rises')
            latches.append(Latch(time_ps, value >> 3, ''.join(serial), near, far))
            serial.clear()
        port = value

    require(not serial, 'Trace ended with shifts pending')
    require(len(latches) >= 2 and len(oe_edges) == 1, 'Missing startup latches or unexpected OE edges')
    blank, default = latches[:2]
    enable_time, enable_level = oe_edges[0]
    require(blank.mask == 0 and blank.oe_n == 1, 'First latch must be blank with outputs disabled')
    require(blank.time_ps < enable_time < default.time_ps and enable_level == 0,
            'Expected OE falling after blank and before default latch')
    require(default.mask == 1 and all(row.oe_n == 0 for row in latches[1:]),
            'Expected enabled default at L0 and all later latches enabled')
    require(key_edges and key_edges[0] == (0, 1), 'Mode key must start released')
    require([value for _, value in key_edges[1:]] == [0, 1] * 6, 'Expected six mode presses')
    return latches, enable_time, key_edges


def verify_modes(latches, key_edges):
    presses = [time_ps for time_ps, level in key_edges if level == 0]
    boundaries = [0, *presses, latches[-1].time_ps + 1]
    sequences = []
    previous = None
    for number, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
        mode = number % len(MASKS)
        ring = MASKS[mode]
        observed = [row for row in latches[1:] if start <= row.time_ps < end]
        require(len(observed) > len(ring), f'Mode {mode + 1}: no complete cycle and repeat')
        if number == 0:
            phase = 0
        else:
            release = key_edges[number * 2][0]
            require(start < observed[0].time_ps < release,
                    f'Mode {mode + 1}: first latch must fall inside button press')
            phase = min(range(len(ring)), key=lambda i: (previous ^ ring[i]).bit_count())
        for step, row in enumerate(observed):
            expected = ring[(phase + step) % len(ring)]
            require(row.mask == expected,
                    f'Mode {mode + 1}, step {step + 1}, time {row.time_ps} ps: '
                    f'got {row.mask:04X}, expected {expected:04X}')
        sequences.append((mode + 1, phase + 1, len(ring), observed))
        previous = observed[-1].mask
    return sequences


def write_frames(path, blank, sequences):
    records = [(0, blank)]
    for mode, _, _, frames in sequences:
        records.extend((mode, row) for row in frames)
    with path.open('w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(('latch_time_ps', 'mode', 'oe_n', 'shcp_rises', 'ser_msb_first',
                         'near_qa_to_qh', 'far_qa_to_qh', 'mask_hex', 'lit_leds'))
        for mode, row in records:
            near_pins = f'{row.near:08b}'[::-1]
            far_pins = f'{row.far:08b}'[::-1]
            lit = ' '.join(f'L{i}' for i in range(16) if not row.oe_n and (row.mask >> i) & 1)
            writer.writerow((row.time_ps, mode, row.oe_n, len(row.ser_bits), row.ser_bits,
                             near_pins, far_pins, f'{row.mask:04X}', lit))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    hex_sha = digest(HEX)
    require(hex_sha == EXPECTED_SHA, f'Unexpected input HEX SHA256: {hex_sha}')
    simulator = shutil.which('s51')
    require(simulator is not None, 's51 is required on PATH')
    started = datetime.now(timezone.utc)
    output = HERE / 'runs' / started.strftime('%Y%m%dT%H%M%S.%fZ')
    output.mkdir(parents=True)
    args = [simulator, '-b', '-R', '1', '-t', 'C52', '-X', '12M', '-c', '-',
            os.path.relpath(HEX, output)]
    command_file = output / 'commands.s51'
    command_file.write_text(commands())
    with command_file.open('rb') as inputs, (output / 's51.log').open('wb') as log:
        subprocess.run(args, cwd=output, stdin=inputs, stdout=log,
                       stderr=subprocess.STDOUT, timeout=60, check=True)
    require(digest(HEX) == hex_sha, 'Shared input HEX changed during capture')

    latches, enable_time, key_edges = decode(output / 'pins.vcd')
    sequences = verify_modes(latches, key_edges)
    write_frames(output / 'frames.csv', latches[0], sequences)
    lines = [
        f'PASS: {len(latches)} STCP rising edges, each preceded by 16 SHCP rising edges.',
        f'Boot: /OE=1 from reset, latch 0000 at {latches[0].time_ps} ps, '
        f'/OE=0 at {enable_time} ps, latch 0001 at {latches[1].time_ps} ps.',
        'Mode 0 in frames.csv denotes the boot blank, not a selectable mode.',
        'The six P3.2 low/high pairs advanced modes 1 to 6 and returned to 1.',
        '',
    ]
    for mode, phase, count, rows in sequences:
        cycle_and_repeat = ' '.join(f'{row.mask:04X}' for row in rows[:count + 1])
        lines.append(f'Mode {mode}: {len(rows)} observed latches, entered at ring frame {phase}. '
                     f'First cycle and repeat: {cycle_and_repeat}')
    lines.extend(('', 'P3.2 press/release in ps:'))
    lines.extend(f'{press[0]} {release[0]}' for press, release in zip(key_edges[1::2], key_edges[2::2]))
    lines.extend(('', 'Measured in s51 at MCU pins. LED positions are decoded using the specified '
                     'two-chip wiring and active-high LEDs.'))
    (output / 'summary.txt').write_text('\n'.join(lines) + '\n')
    metadata = {
        'started_utc': started.isoformat(),
        'finished_utc': datetime.now(timezone.utc).isoformat(),
        'cwd': str(output),
        'command': shlex.join(args) + ' < commands.s51 > s51.log 2>&1',
        's51_version': subprocess.check_output([simulator, '-v'], text=True).strip(),
        'hex_path': str(HEX),
        'hex_sha256_before_and_after': hex_sha,
        'capture_script_sha256': digest(Path(__file__)),
        'artifact_sha256': {path.name: digest(path) for path in sorted(output.iterdir())},
    }
    (output / 'run.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n')
    print(output)
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
