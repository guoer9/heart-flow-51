#!/usr/bin/env python3
"""Capture and verify KS0108 writes made by the checked-in Intel HEX in s51."""

from __future__ import annotations

import csv
import gzip
import hashlib
import html
import importlib.metadata
import json
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


EXPECTED_HEX_SHA256 = "a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f"
HEX_RELATIVE_PATH = Path("firmware/build/heart_flow.ihx")
SOURCE_PATHS = (
    Path("firmware/src/main.c"),
    Path("firmware/src/lcd.c"),
    Path("firmware/include/board.h"),
    Path("firmware/include/glyphs.h"),
)
VCD_SIGNALS = ((0x90, "P1"), (0xA0, "P2"), (0xB0, "P3"), (0xC8, "T2CON"))
SIMULATION_PLAN = (
    "step 1650 ms",
    "state",
    "info hardware port[3]",
    "set hardware port[3] 0xfb",
    "info hardware port[3]",
    "step 25 ms",
    "state",
    "info hardware port[3]",
    "set hardware port[3] 0xff",
    "info hardware port[3]",
    "step 100 ms",
    "state",
)


@dataclass(frozen=True)
class SignalChange:
    time_ps: int
    name: str
    value: int


@dataclass(frozen=True)
class BusWrite:
    time_ps: int
    kind: str
    chip: int
    p1: int
    p2: int
    rs: int
    page: int | None
    column: int | None
    global_column: int | None
    command: str

    @property
    def time_ms(self) -> float:
        return self.time_ps / 1_000_000_000


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fresh_run_directory(parent: Path, timestamp: str) -> Path:
    base = f"run-{timestamp}"
    candidate = parent / base
    suffix = 1
    while candidate.exists():
        candidate = parent / f"{base}-{suffix:02d}"
        suffix += 1
    candidate.mkdir(parents=True)
    return candidate


def read_glyphs(path: Path) -> tuple[list[str], list[list[int]]]:
    source = path.read_text(encoding="utf-8")
    names: list[str] = []
    glyphs: list[list[int]] = []
    pattern = re.compile(r"\{\s*/\*\s*(.*?)\s*\*/(.*?)\}", re.S)
    for name, body in pattern.findall(source):
        values = [int(value, 16) for value in re.findall(r"0x([0-9a-fA-F]{2})", body)]
        if not values:
            continue
        if len(values) != 32:
            raise ValueError(f"glyph {name!r} has {len(values)} bytes, expected 32")
        names.append(name.strip())
        glyphs.append(values)
    if len(glyphs) != 16:
        raise ValueError(f"parsed {len(glyphs)} glyphs, expected 16")
    return names, glyphs


def blank_ram() -> list[list[list[int]]]:
    return [[[0 for _ in range(64)] for _ in range(8)] for _ in range(2)]


def draw_glyph(
    ram: list[list[list[int]]], glyphs: list[list[int]], x: int, page: int, glyph: int
) -> None:
    for row in range(2):
        for offset in range(16):
            column = x + offset
            chip = column // 64
            local_column = column % 64
            ram[chip][page + row][local_column] = glyphs[glyph][row * 16 + offset]


def expected_welcome(glyphs: list[list[int]]) -> list[list[list[int]]]:
    ram = blank_ram()
    draw_glyph(ram, glyphs, 0, 3, 9)
    for index in range(5):
        draw_glyph(ram, glyphs, 24 + 16 * index, 3, index)
    draw_glyph(ram, glyphs, 112, 3, 9)
    return ram


def expected_status(glyphs: list[list[int]], mode: int, speed: int) -> list[list[list[int]]]:
    ram = blank_ram()
    draw_glyph(ram, glyphs, 32, 1, 5)
    draw_glyph(ram, glyphs, 48, 1, 6)
    draw_glyph(ram, glyphs, 32, 5, 7)
    draw_glyph(ram, glyphs, 48, 5, 8)
    draw_glyph(ram, glyphs, 80, 1, 9 + mode)
    draw_glyph(ram, glyphs, 80, 5, 9 + speed)
    return ram


def parse_vcd(path: Path) -> tuple[list[SignalChange], str]:
    changes: list[SignalChange] = []
    identifiers: dict[str, str] = {}
    values: dict[str, int] = {}
    time_ps = 0
    timescale = ""

    for line in path.read_text(encoding="ascii").splitlines():
        if line.startswith("$timescale"):
            parts = line.split()
            if len(parts) >= 2:
                timescale = parts[1]
        elif line.startswith("$var"):
            match = re.match(r"\$var\s+\w+\s+\d+\s+(\S+)\s+(.*?)\s+\$end", line)
            if match:
                identifiers[match.group(1)] = match.group(2)
        elif line.startswith("#"):
            time_ps = int(line[1:])
        elif line.startswith("b"):
            binary_value, identifier = line[1:].split()
            value = int(binary_value, 2)
            values[identifier] = value
            name = identifiers.get(identifier)
            if name in {"P1", "P2", "P3", "T2CON"}:
                changes.append(SignalChange(time_ps, name, value))
        elif line[:1] in "01xz" and len(line) > 1:
            values[line[1:]] = int(line[0] == "1")

    if timescale != "1ps":
        raise ValueError(f"unexpected s51 VCD timescale {timescale!r}, expected '1ps'")
    if not {"P1", "P2", "P3", "T2CON"}.issubset(identifiers.values()):
        raise ValueError(f"VCD is missing required SFR signals: {identifiers}")
    return changes, timescale


def decode_bus(changes: list[SignalChange]) -> tuple[list[BusWrite], int, int, list[SignalChange]]:
    latest: dict[str, int] = {}
    writes: list[BusWrite] = []
    falling_edges = 0
    unselected_edges = 0
    illegal_select_edges = 0
    cursors: list[dict[str, int | None]] = [
        {"page": None, "column": None},
        {"page": None, "column": None},
    ]
    timer_changes: list[SignalChange] = []

    for change in changes:
        previous = latest.get(change.name)
        latest[change.name] = change.value
        if change.name == "T2CON":
            timer_changes.append(change)
        if change.name != "P1":
            continue
        if previous is None:
            continue
        falling = bool(previous & 0x20) and not bool(change.value & 0x20)
        if not falling:
            continue
        falling_edges += 1
        p1 = change.value
        p2 = latest.get("P2", 0xFF)
        rs = int(bool(p1 & 0x10))
        selected = []
        if not p1 & 0x40:
            selected.append(0)
        if not p1 & 0x80:
            selected.append(1)
        if not selected:
            unselected_edges += 1
            continue
        if len(selected) != 1:
            illegal_select_edges += 1
            continue

        chip = selected[0]
        cursor = cursors[chip]
        if not rs:
            if 0xB8 <= p2 <= 0xBF:
                cursor["page"] = p2 & 0x07
                kind = "command"
                description = f"set-page-{p2 & 0x07}"
            elif 0x40 <= p2 <= 0x7F:
                cursor["column"] = p2 & 0x3F
                kind = "command"
                description = f"set-column-{p2 & 0x3F}"
            elif 0xC0 <= p2 <= 0xC7:
                kind = "command"
                description = f"start-line-{p2 & 0x3F}"
            elif p2 in (0x3E, 0x3F):
                kind = "command"
                description = "display-off" if p2 == 0x3E else "display-on"
            else:
                kind = "command"
                description = f"command-0x{p2:02x}"
            writes.append(
                BusWrite(
                    change.time_ps,
                    kind,
                    chip,
                    p1,
                    p2,
                    rs,
                    cursor["page"],
                    cursor["column"],
                    None,
                    description,
                )
            )
            continue

        page = cursor["page"]
        column = cursor["column"]
        if page is None or column is None:
            raise ValueError(f"data write without page/column address at {change.time_ps} ps")
        writes.append(
            BusWrite(
                change.time_ps,
                "data",
                chip,
                p1,
                p2,
                rs,
                page,
                column,
                column + chip * 64,
                "ram-data",
            )
        )
        cursor["column"] = (column + 1) & 0x3F

    if illegal_select_edges:
        raise ValueError(f"{illegal_select_edges} E-falling edges selected both KS0108 halves")
    if not writes:
        raise ValueError("VCD contains no selected KS0108 bus writes")
    return writes, falling_edges, unselected_edges, timer_changes


def replay_ram(
    writes: list[BusWrite], targets: dict[str, list[list[list[int]]]]
) -> tuple[list[dict[str, float | int]], list[tuple[BusWrite, list[list[list[int]]]]]]:
    ram = blank_ram()
    matches: dict[str, list[float]] = {name: [] for name in targets}
    checkpoints: list[tuple[BusWrite, list[list[list[int]]]]] = []
    for write in writes:
        if write.kind != "data":
            continue
        assert write.page is not None and write.column is not None
        ram[write.chip][write.page][write.column] = write.p2
        for name, expected in targets.items():
            if ram == expected:
                matches[name].append(write.time_ms)
        checkpoints.append((write, [[list(page) for page in chip] for chip in ram]))
    return matches, checkpoints


def load_simulator_version(s51: str) -> str:
    result = subprocess.run([s51, "-v"], text=True, capture_output=True, check=True)
    return (result.stdout or result.stderr).strip()


def simulator_commands(vcd_path: Path) -> str:
    setup = [
        "set hardware vcd[0] new 0",
        *(f"set hardware vcd[0] add sfr 0x{address:02x}" for address, _ in VCD_SIGNALS),
        f'set hardware vcd[0] output "{vcd_path}"',
        "set hardware vcd[0] start",
        *SIMULATION_PLAN,
        "set hardware vcd[0] stop",
        "quit",
    ]
    return "\n".join(setup) + "\n"


def run_simulation(root: Path, run_dir: Path, hex_path: Path, s51: str) -> tuple[Path, str]:
    raw_vcd = run_dir / "lcd-bus.vcd"
    commands = simulator_commands(raw_vcd)
    command_file = run_dir / "s51.commands.txt"
    command_file.write_text(commands, encoding="utf-8")
    command = [s51, "-q", "-t", "C52", "-X", "12M", str(hex_path)]
    result = subprocess.run(
        command,
        cwd=root,
        input=commands,
        text=True,
        capture_output=True,
        timeout=90,
    )
    (run_dir / "simulator.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    (run_dir / "simulator-command.txt").write_text(
        " ".join(command) + f" < {command_file.relative_to(root)}\n", encoding="utf-8"
    )
    if result.returncode != 0:
        raise RuntimeError(f"s51 exited with status {result.returncode}")
    if not raw_vcd.is_file() or raw_vcd.stat().st_size == 0:
        raise RuntimeError("s51 did not produce the configured VCD trace")
    return raw_vcd, commands


def write_trace_gzip(raw_vcd: Path, output: Path) -> tuple[str, int]:
    raw_size = raw_vcd.stat().st_size
    with raw_vcd.open("rb") as source, output.open("wb") as target:
        with gzip.GzipFile(filename="", mode="wb", fileobj=target, mtime=0) as compressed:
            shutil.copyfileobj(source, compressed)
    raw_vcd.unlink()
    with gzip.open(output, "rb") as compressed:
        digest = hashlib.sha256()
        for chunk in iter(lambda: compressed.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest(), raw_size


def simulator_times(log: str) -> tuple[float, float, float]:
    times = [
        float(value)
        for value in re.findall(r"Total time since last reset=\s*([0-9.]+) sec", log)
    ]
    pin_values = [
        int(value, 16)
        for value in re.findall(r"Pin3\s+\S+\s+(0x[0-9a-fA-F]+)", log)
    ]
    if len(times) != 3:
        raise ValueError("simulator log is missing timed key-input checkpoints")
    if pin_values != [0xFF, 0xFB, 0xFB, 0xFF]:
        raise ValueError("simulator log does not confirm P3.2 low and release pin values")
    press_start_ms = times[0] * 1000
    key_held_ms = (times[1] - times[0]) * 1000
    end_ms = times[-1] * 1000
    return press_start_ms, key_held_ms, end_ms


def find_bus_sample(
    writes: list[BusWrite], *, kind: str, command: int | None = None,
    page: int | None = None, global_column: int | None = None,
    after_ms: float = 0, before_ms: float = float("inf"), p2: int | None = None,
) -> BusWrite:
    for write in writes:
        if not (after_ms <= write.time_ms < before_ms) or write.kind != kind:
            continue
        if command is not None and write.p2 != command:
            continue
        if page is not None and write.page != page:
            continue
        if global_column is not None and write.global_column != global_column:
            continue
        if p2 is not None and write.p2 != p2:
            continue
        return write
    raise ValueError(
        f"missing bus sample kind={kind} command={command} page={page} "
        f"column={global_column} p2={p2}"
    )


def write_decoded_csv(path: Path, writes: list[BusWrite]) -> None:
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(
            [
                "time_ms", "kind", "chip", "p1_hex", "p2_hex", "e_level",
                "rs", "cs1_n", "cs2_n", "page", "local_column", "global_column",
                "decoded",
            ]
        )
        for write in writes:
            writer.writerow(
                [
                    f"{write.time_ms:.6f}",
                    write.kind,
                    "CS1" if write.chip == 0 else "CS2",
                    f"0x{write.p1:02X}",
                    f"0x{write.p2:02X}",
                    (write.p1 >> 5) & 1,
                    write.rs,
                    (write.p1 >> 6) & 1,
                    (write.p1 >> 7) & 1,
                    "" if write.page is None else write.page,
                    "" if write.column is None else write.column,
                    "" if write.global_column is None else write.global_column,
                    write.command,
                ]
            )


def ram_pixels(ram: list[list[list[int]]]) -> list[list[int]]:
    pixels = [[0 for _ in range(128)] for _ in range(64)]
    for chip in range(2):
        for page in range(8):
            for local_column in range(64):
                value = ram[chip][page][local_column]
                global_column = chip * 64 + local_column
                for bit in range(8):
                    pixels[page * 8 + bit][global_column] = (value >> bit) & 1
    return pixels


def make_html(
    run_id: str,
    hex_digest: str,
    frames: list[tuple[str, str, float, list[list[list[int]]]]],
    metrics: dict[str, object],
    samples: list[tuple[str, BusWrite]],
) -> str:
    frame_data = [
        {"id": frame_id, "pixels": ram_pixels(ram)}
        for frame_id, _, _, ram in frames
    ]
    panels = []
    for frame_id, title, time_ms, ram in frames:
        set_bits = sum(value.bit_count() for chip in ram for page in chip for value in page)
        nonzero_bytes = sum(value != 0 for chip in ram for page in chip for value in page)
        panels.append(
            f'<section class="panel" id="panel-{html.escape(frame_id)}">'
            f'<h2>{html.escape(title)}</h2>'
            f'<p class="stamp">RAM snapshot at simulated {time_ms:.3f} ms</p>'
            f'<canvas id="canvas-{html.escape(frame_id)}" width="128" height="64"></canvas>'
            f'<p class="facts">128 × 64 pixels · {nonzero_bytes} nonzero bytes · {set_bits} lit pixels</p>'
            "</section>"
        )

    rows = []
    for label, write in samples:
        chip_name = "CS1 左屏" if write.chip == 0 else "CS2 右屏"
        coordinate = (
            f"page {write.page}, col {write.global_column}"
            if write.kind == "data"
            else write.command
        )
        rows.append(
            "<tr>"
            f"<td>{html.escape(label)}</td>"
            f"<td>{write.time_ms:.3f}</td>"
            f"<td><code>0x{write.p1:02X}</code></td>"
            f"<td><code>0x{write.p2:02X}</code></td>"
            f"<td>{chip_name}</td><td>RS={write.rs}</td>"
            f"<td>{html.escape(coordinate)}</td>"
            "</tr>"
        )

    tick_start = float(metrics["timer2_start_ms"])
    timer_count = int(metrics["ticks_to_status_start"])
    status_start = float(metrics["status_redraw_start_ms"])
    default_done = float(metrics["default_frame_ms"])
    input_start = float(metrics["mode_key_input_start_ms"])
    accepted = float(metrics["mode_key_accepted_ms"])
    key_done = float(metrics["mode2_frame_ms"])
    total_edges = int(metrics["selected_bus_writes"])
    data_writes = int(metrics["data_writes"])
    run_label = html.escape(run_id)
    sha_label = html.escape(hex_digest)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LCD 指令级总线取证</title>
<style>
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #e9edf1; color: #17212b; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
main {{ width: 1780px; margin: 18px auto; padding: 24px; background: #fff; border: 1px solid #d7dde3; }}
header {{ border-bottom: 2px solid #17212b; padding-bottom: 14px; }}
h1 {{ margin: 0 0 7px; font-size: 27px; letter-spacing: .02em; }}
.subtitle {{ margin: 0; color: #465463; font-size: 15px; }}
.identity {{ margin-top: 11px; font: 12px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; overflow-wrap: anywhere; }}
.tag {{ display: inline-block; margin-top: 10px; padding: 5px 9px; background: #f2e8d6; color: #704a0b; font-size: 12px; font-weight: 700; }}
.panels {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-top: 18px; }}
.panel {{ padding: 15px; border: 1px solid #aab4be; background: #fafbfc; }}
h2 {{ margin: 0; font-size: 18px; }}
.stamp {{ margin: 6px 0 11px; font: 12px ui-monospace, SFMono-Regular, Menlo, monospace; color: #526170; }}
canvas {{ display: block; width: 100%; height: auto; aspect-ratio: 2 / 1; border: 1px solid #687582; background: white; image-rendering: pixelated; }}
.facts {{ margin: 9px 0 0; font-size: 12px; color: #475569; }}
.metrics {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 15px 0; }}
.metric {{ border-left: 3px solid #167a72; padding: 7px 10px; background: #f3f7f7; }}
.metric b {{ display: block; font-size: 15px; }}
.metric span {{ display: block; margin-top: 4px; font-size: 11px; color: #465463; }}
h3 {{ margin: 17px 0 8px; font-size: 16px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
th, td {{ border: 1px solid #c6cdd4; padding: 6px 8px; text-align: left; white-space: nowrap; }}
th {{ background: #edf1f4; }}
code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
footer {{ margin-top: 14px; border-top: 1px solid #c6cdd4; padding-top: 9px; font-size: 11px; color: #526170; line-height: 1.45; }}
</style>
</head>
<body>
<main>
  <header>
    <h1>LCD 写总线复核</h1>
    <p class="subtitle">KS0108 页列与图形 RAM 由 HEX 实际指令执行产生的 P1/P2 SFR VCD 解码。</p>
    <p class="identity">运行 {run_label} · s51/uCsim · HEX SHA-256 {sha_label}</p>
    <span class="tag">软件指令级证据 · 非 Proteus · 非实物拍摄</span>
  </header>
  <div class="panels">{''.join(panels)}</div>
  <div class="metrics">
    <div class="metric"><b>{timer_count} 次 Timer 2 ISR 写入</b><span>状态页清屏起点 {status_start:.3f} ms，Timer 2 启动 {tick_start:.3f} ms</span></div>
    <div class="metric"><b>CS 低有效 · E↓ 锁存</b><span>P1.6=CS1_N · P1.7=CS2_N · P1.5=E · P1.4=RS</span></div>
    <div class="metric"><b>{total_edges} 个选中总线周期</b><span>其中 {data_writes} 个 RAM 数据写入，均采自 E 下降沿</span></div>
    <div class="metric"><b>模式键一次更新</b><span>P3.2 输入低 · 接受事件 {accepted:.3f} ms · 屏幕完成 {key_done:.3f} ms</span></div>
  </div>
  <h3>VCD 下降沿原始采样（P1、P2）</h3>
  <table>
    <thead><tr><th>样本</th><th>仿真 ms</th><th>P1 at E↓</th><th>P2 data</th><th>片选</th><th>RS</th><th>KS0108 解码</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <footer>
    捕获范围为 uCsim/s51 的 8052 指令级软件模拟。P1/P2 SFR 值在 E 下降沿采样，双片页/列游标和 RAM 写入由脚本解码。像素顺序按固件字模的 bit0 为页内顶部。状态页首个重绘开始于 {timer_count} 次 Timer 2 中断写入之后，最终默认屏与固件字模逐字节一致，完成时间 {default_done:.3f} ms。模式键输入于 {input_start:.3f} ms 拉低，P3.7 蜂鸣输出低沿作为固件接受按键的同步证据。此截图由本机 Chrome/Playwright 离线打开本地 HTML 文件生成。
  </footer>
</main>
<script>
const frameData = {json.dumps(frame_data, ensure_ascii=False)};
for (const frame of frameData) {{
  const canvas = document.getElementById(`canvas-${{frame.id}}`);
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff";
  context.fillRect(0, 0, 128, 64);
  context.fillStyle = "#111820";
  for (let y = 0; y < 64; y += 1) {{
    for (let x = 0; x < 128; x += 1) {{
      if (frame.pixels[y][x]) context.fillRect(x, y, 1, 1);
    }}
  }}
}}
</script>
</body>
</html>
"""


def capture_png(html_path: Path, png_path: Path, chrome_path: str) -> tuple[int, int, str]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=chrome_path,
            headless=True,
            args=["--allow-file-access-from-files"],
        )
        page = browser.new_page(viewport={"width": 1840, "height": 1200}, device_scale_factor=1)
        page.goto(html_path.resolve().as_uri(), wait_until="load")
        page.screenshot(path=str(png_path), full_page=True)
        browser_version = browser.version
        browser.close()

    from PIL import Image

    with Image.open(png_path) as image:
        image.verify()
    with Image.open(png_path) as image:
        width, height = image.size
        if width < 1500 or height < 700:
            raise ValueError(f"browser screenshot is unexpectedly small: {width}x{height}")
        colors = image.convert("RGB").getcolors(maxcolors=100_000)
        if not colors or len(colors) < 8:
            raise ValueError("browser screenshot appears blank or lacks rendered detail")
    return width, height, browser_version


def ensure_readme(root: Path) -> None:
    evidence_dir = root / "evidence/lcd"
    readme = evidence_dir / "README.md"
    if not readme.exists():
        readme.write_text(
            """# LCD 指令级验证证据

## 复跑

在项目根目录执行：

```sh
python3 tools/verify_lcd.py
```

脚本只读取 `firmware/build/heart_flow.ihx` 和 `firmware/src/`、`firmware/include/` 的固件源文件。它不会调用 `make`，也不会修改 `firmware/build/`。每次运行在 `evidence/lcd/` 下创建独立目录，不覆盖旧记录。

## 测量方法与范围

脚本让 `s51 -t C52 -X 12M` 执行现有 Intel HEX，并由 uCsim VCD 捕获 SFR `P1`、`P2`、`P3` 和 `T2CON`。每次 `P1.5` 从高到低时，按同一时刻的 P1/P2 解码写周期。P1.6/P1.7 为低有效片选，P1.4 为 RS，P2 为 8 位总线。页命令 `0xB8..0xBF`、列命令 `0x40..0x7F` 建立两个 KS0108 控制器各自的光标。RS=1 的数据写入对应页列 RAM，列地址按控制器规则递增。

清屏字节、欢迎页、默认状态页和一次模式键更新都与 `firmware/include/glyphs.h` 解析出的 16 个 16×16 字模逐字节比较。默认状态计数通过 Timer 2 启动后的 `T2CON` 中断服务写入数与状态页清屏起点的 VCD 时间计算。

这是 s51/uCsim 的指令级软件验证。VCD 的 P1/P2 值是模拟器的 SFR 记录，不是引脚电压或示波器时序。截图由本机 Chrome/Playwright 打开本地 HTML 离线生成。它们不代表 Proteus 联合仿真或实体 LCD 的观察结果。

## 文件索引

成功的 `run-<UTC 时间>/` 目录包含：

- `summary.txt` 与 `run-summary.json`，结果、哈希、样本数及关键仿真时刻。
- `lcd-bus.vcd.gz`，uCsim 原始 SFR VCD 追踪。
- `s51.commands.txt`、`simulator-command.txt`、`simulator.log`，仿真配置、执行命令和原始控制台记录。
- `decoded-bus.csv`，每个选中 E 下降沿的原始 P1/P2、RS、片选、页列和解码结果。
- `lcd-capture.html` 与 `lcd-bus-evidence.png`，离线浏览器页面及其真实截图。
- `source-sha256.txt`、`artifact-sha256.txt` 与 `checks.txt`，输入和输出文件完整性及断言明细。

BLOCKED 运行目录保留阻塞前已产生的控制台日志和追踪，并在 `summary.txt` 记录原因。样本数与结论以各运行目录中的 `summary.txt`、`run-summary.json` 为准。所有运行目录均直接位于 `evidence/lcd/` 下。

## 运行索引

""",
            encoding="utf-8",
        )
    content = readme.read_text(encoding="utf-8")
    entries = []
    for run_path in sorted(evidence_dir.glob("run-*")):
        summary_path = run_path / "summary.txt"
        if not summary_path.is_file():
            continue
        summary = {}
        for line in summary_path.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                summary[key] = value
        status = summary.get("overall", "UNKNOWN")
        if status == "PASS":
            detail = (
                f"{summary.get('selected_bus_writes', 'n/a')} 个选中总线周期，"
                f"{summary.get('data_writes', 'n/a')} 个 RAM 数据写入，"
                f"{summary.get('timer2_writes_to_default_status', 'n/a')} 个 Timer 2 写入至状态页。"
            )
        else:
            detail = summary.get("reason", "partial run")
        entries.append(f"- `{run_path.name}/`，{status}，{detail}\n")
    with readme.open("a", encoding="utf-8") as output:
        for entry in entries:
            run_marker = entry.split("，", 1)[0]
            if run_marker not in content:
                output.write(entry)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    evidence_dir = root / "evidence/lcd"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    run_dir = fresh_run_directory(evidence_dir, now.strftime("%Y%m%dT%H%M%S.%fZ"))
    run_id = run_dir.name
    hex_path = root / HEX_RELATIVE_PATH
    checks: list[str] = []
    result_status = "BLOCKED"

    try:
        if not hex_path.is_file():
            raise FileNotFoundError(f"HEX not found at {HEX_RELATIVE_PATH}")
        hex_digest = sha256(hex_path)
        (run_dir / "timestamp-utc.txt").write_text(now.isoformat() + "\n", encoding="utf-8")
        (run_dir / "hex-sha256.txt").write_text(
            f"{hex_digest}  {HEX_RELATIVE_PATH.as_posix()}\n", encoding="utf-8"
        )
        checks.append(f"HEX SHA-256 {hex_digest}")
        if hex_digest != EXPECTED_HEX_SHA256:
            raise ValueError(
                f"HEX SHA-256 mismatch, expected {EXPECTED_HEX_SHA256}, got {hex_digest}"
            )
        checks.append("PASS HEX identity matches requested artifact")

        s51 = shutil.which("s51")
        if not s51:
            raise FileNotFoundError("s51 is not available on PATH")
        s51_version = load_simulator_version(s51)
        (run_dir / "tool-versions.txt").write_text(
            f"Python {platform.python_version()}\n{s51_version}\n"
            f"Platform {platform.platform()}\nArchitecture {platform.machine()}\n",
            encoding="utf-8",
        )

        raw_vcd, _ = run_simulation(root, run_dir, hex_path, s51)
        log = (run_dir / "simulator.log").read_text(encoding="utf-8")
        changes, timescale = parse_vcd(raw_vcd)
        writes, falling_edges, unselected_edges, timer_changes = decode_bus(changes)
        compressed_vcd = run_dir / "lcd-bus.vcd.gz"
        vcd_digest, vcd_raw_size = write_trace_gzip(raw_vcd, compressed_vcd)
        checks.append(f"PASS captured SFR VCD at {timescale} resolution")

        glyph_names, glyphs = read_glyphs(root / "firmware/include/glyphs.h")
        welcome = expected_welcome(glyphs)
        default = expected_status(glyphs, mode=1, speed=3)
        mode2 = expected_status(glyphs, mode=2, speed=3)
        matches, checkpoints = replay_ram(
            writes, {"welcome": welcome, "default": default, "mode2": mode2}
        )

        timer_start = next(
            (
                change
                for index, change in enumerate(timer_changes)
                if change.time_ps > 0
                and change.value & 0x04
                and index > 0
                and not timer_changes[index - 1].value & 0x04
            ),
            None,
        )
        if timer_start is None:
            raise ValueError("VCD has no Timer 2 start transition in T2CON")
        timer_start_ms = timer_start.time_ps / 1_000_000_000
        status_start = next(
            (
                write
                for write in writes
                if write.kind == "command"
                and write.p2 == 0xBB
                and write.time_ms >= timer_start_ms + 1000
            ),
            None,
        )
        if status_start is None:
            raise ValueError("VCD has no post-welcome KS0108 page-3 status clear")
        ticks_to_status = sum(
            change.time_ps > timer_start.time_ps
            and change.time_ps <= status_start.time_ps
            and change.value == 0x04
            for change in timer_changes
        )
        if ticks_to_status != 1500:
            raise ValueError(f"status clear begins after {ticks_to_status} Timer 2 writes, expected 1500")
        status_tick_events = [
            change
            for change in timer_changes
            if timer_start.time_ps < change.time_ps <= status_start.time_ps
            and change.value == 0x04
        ]
        tick_intervals_ms = [
            (right.time_ps - left.time_ps) / 1_000_000_000
            for left, right in zip(status_tick_events, status_tick_events[1:])
        ]
        if len(tick_intervals_ms) != 1499 or any(
            not 0.99 <= interval <= 1.01 for interval in tick_intervals_ms
        ):
            raise ValueError("Timer 2 writes do not form 1500 regularly spaced 1 ms ticks")
        tick_interval_min_ms = min(tick_intervals_ms)
        tick_interval_max_ms = max(tick_intervals_ms)
        checks.append("PASS default status redraw starts after exactly 1500 Timer 2 ISR writes")
        checks.append(
            "PASS Timer 2 write intervals are "
            f"{tick_interval_min_ms:.3f}..{tick_interval_max_ms:.3f} ms"
        )

        press_start_ms, held_ms, end_ms = simulator_times(log)
        p3_changes: list[tuple[int, int, int | None]] = []
        previous_p3: int | None = None
        for change in changes:
            if change.name != "P3":
                continue
            p3_changes.append((change.time_ps, change.value, previous_p3))
            previous_p3 = change.value
        buzzer_falls = [
            time_ps
            for time_ps, value, previous in p3_changes
            if previous is not None
            and previous & 0x80
            and not value & 0x80
            and time_ps / 1_000_000_000 >= press_start_ms
        ]
        buzzer_rises = [
            time_ps
            for time_ps, value, previous in p3_changes
            if previous is not None
            and previous & 0x80 == 0
            and value & 0x80
            and buzzer_falls
            and time_ps > buzzer_falls[0]
        ]
        if len(buzzer_falls) != 1 or not buzzer_rises:
            raise ValueError(
                f"expected one accepted mode-key event and buzzer pulse, got {len(buzzer_falls)} falling edges"
            )
        accepted_ps = buzzer_falls[0]
        accepted_ms = accepted_ps / 1_000_000_000
        buzzer_duration_ms = (buzzer_rises[0] - accepted_ps) / 1_000_000_000
        if not 19 <= accepted_ms - press_start_ms <= 22:
            raise ValueError(
                f"mode-key acceptance latency was {accepted_ms - press_start_ms:.3f} ms"
            )
        if not 59 <= buzzer_duration_ms <= 61:
            raise ValueError(f"simulated buzzer pulse was {buzzer_duration_ms:.3f} ms")
        if not 24 <= held_ms <= 26:
            raise ValueError(f"scripted P3 input was held for {held_ms:.3f} ms")
        checks.append("PASS P3.2 external input is low for one press and released")
        checks.append("PASS one accepted key event produces one 60 ms active-low buzzer pulse")

        welcome_ms_values = [
            value for value in matches["welcome"] if value < timer_start_ms
        ]
        if not welcome_ms_values:
            raise ValueError("welcome RAM did not match the firmware glyph layout before Timer 2 start")
        welcome_ms = max(welcome_ms_values)
        default_ms_values = [
            value
            for value in matches["default"]
            if status_start.time_ms <= value < accepted_ms
        ]
        if not default_ms_values:
            raise ValueError("default mode-1/speed-3 display did not match firmware glyph RAM")
        default_ms = min(default_ms_values)
        mode2_ms_values = [value for value in matches["mode2"] if value > accepted_ms]
        if not mode2_ms_values:
            raise ValueError("mode-2/speed-3 display did not match firmware glyph RAM after key press")
        mode2_ms = max(mode2_ms_values)
        if default_ms >= accepted_ms or mode2_ms <= accepted_ms or end_ms < mode2_ms:
            raise ValueError("welcome/default/key screenshot snapshots are not in the expected order")
        checks.append("PASS welcome, default status, and post-key RAM equal firmware glyph expectations")

        data_writes = [write for write in writes if write.kind == "data"]
        if len(data_writes) < 1024:
            raise ValueError(f"only {len(data_writes)} RAM writes were captured")
        expected_clear_addresses = [(page, column) for page in range(8) for column in range(128)]
        clear_writes = data_writes[:1024]
        actual_clear_addresses = [(write.page, write.global_column) for write in clear_writes]
        if actual_clear_addresses != expected_clear_addresses or any(write.p2 != 0 for write in clear_writes):
            raise ValueError("first 1024 RAM data writes do not clear pages 0-7, columns 0-127 in order")
        welcome_writes = data_writes[1024:1248]
        if len(welcome_writes) != 224:
            raise ValueError(f"welcome screen used {len(welcome_writes)} RAM data writes, expected 224")
        status_writes = [
            write for write in data_writes if status_start.time_ms <= write.time_ms < accepted_ms
        ]
        if len(status_writes) != 448:
            raise ValueError(f"default status redraw used {len(status_writes)} RAM data writes, expected 448")
        key_writes = [write for write in data_writes if write.time_ms > accepted_ms]
        if len(key_writes) != 32:
            raise ValueError(f"one mode-key update used {len(key_writes)} RAM data writes, expected 32")
        checks.append("PASS 1024 clear, 224 welcome, 448 status, and 32 key-update data samples")

        selected_edges = len(writes)
        if falling_edges != selected_edges + unselected_edges:
            raise ValueError("E-falling-edge accounting does not reconcile with decoded bus transactions")
        if unselected_edges != 1:
            raise ValueError(f"expected one unselected reset/setup E edge, got {unselected_edges}")
        if any((write.p1 & 0x20) != 0 for write in writes):
            raise ValueError("a decoded transaction was not sampled while E was low")
        checks.append("PASS active-low chip select and E falling-edge transaction accounting")

        welcome_sample = find_bus_sample(
            writes,
            kind="data",
            page=3,
            global_column=0,
            before_ms=timer_start_ms,
            p2=glyphs[9][0],
        )
        default_digit_sample = find_bus_sample(
            writes,
            kind="data",
            page=1,
            global_column=84,
            after_ms=status_start.time_ms,
            before_ms=accepted_ms,
            p2=glyphs[10][4],
        )
        key_digit_sample = find_bus_sample(
            writes,
            kind="data",
            page=1,
            global_column=84,
            after_ms=accepted_ms,
            p2=glyphs[11][4],
        )
        start_line_sample = find_bus_sample(writes, kind="command", command=0xC0)
        clear_sample = find_bus_sample(writes, kind="data", page=0, global_column=0, p2=0)
        status_page_sample = next(
            write
            for write in writes
            if write.kind == "command"
            and write.p2 == 0xBB
            and write.time_ms >= timer_start_ms + 1000
        )
        if welcome_sample.p2 != 0xF0 or key_digit_sample.p2 == default_digit_sample.p2:
            raise ValueError("raw P1/P2 example samples do not show the expected glyph-byte update")
        checks.append("PASS raw samples show welcome icon byte and mode digit 1-to-2 byte change at page 1, column 84")

        snapshots = {
            "welcome": next(
                ram for write, ram in checkpoints if abs(write.time_ms - welcome_ms) < 0.000001
            ),
            "default": next(
                ram for write, ram in checkpoints if abs(write.time_ms - default_ms) < 0.000001
            ),
            "mode2": next(
                ram for write, ram in reversed(checkpoints) if abs(write.time_ms - mode2_ms) < 0.000001
            ),
        }
        frames = [
            ("welcome", "上电欢迎页", welcome_ms, snapshots["welcome"]),
            ("default", "1500 节拍后的默认状态", default_ms, snapshots["default"]),
            ("mode2", "一次模式键更新后", mode2_ms, snapshots["mode2"]),
        ]
        metrics: dict[str, object] = {
            "hex_sha256": hex_digest,
            "s51_version": s51_version,
            "vcd_timescale": timescale,
            "vcd_sha256_uncompressed": vcd_digest,
            "vcd_uncompressed_bytes": vcd_raw_size,
            "vcd_compressed_bytes": compressed_vcd.stat().st_size,
            "falling_edges_total": falling_edges,
            "unselected_setup_edges": unselected_edges,
            "selected_bus_writes": selected_edges,
            "data_writes": len(data_writes),
            "timer2_start_ms": round(timer_start_ms, 6),
            "timer2_isr_writes_observed": sum(change.time_ps > timer_start.time_ps for change in timer_changes),
            "status_redraw_start_ms": round(status_start.time_ms, 6),
            "ticks_to_status_start": ticks_to_status,
            "timer_tick_interval_ms_min": round(tick_interval_min_ms, 6),
            "timer_tick_interval_ms_max": round(tick_interval_max_ms, 6),
            "welcome_frame_ms": round(welcome_ms, 6),
            "default_frame_ms": round(default_ms, 6),
            "mode_key_input_start_ms": round(press_start_ms, 6),
            "mode_key_held_ms": round(held_ms, 6),
            "mode_key_accepted_ms": round(accepted_ms, 6),
            "buzzer_pulse_ms": round(buzzer_duration_ms, 6),
            "mode2_frame_ms": round(mode2_ms, 6),
            "simulation_end_ms": round(end_ms, 6),
            "glyph_names": glyph_names,
            "glyph_count": len(glyphs),
            "page_column_decode": "two 64-column chips, 8 pages each, byte bit 0 at page top",
            "scope": "s51/uCsim 8052 instruction-level software simulation, not Proteus or physical hardware",
            "sample_counts": {
                "initial_clear_data_writes": len(clear_writes),
                "welcome_glyph_data_writes": len(welcome_writes),
                "default_status_data_writes": len(status_writes),
                "mode_key_update_data_writes": len(key_writes),
            },
        }

        write_decoded_csv(run_dir / "decoded-bus.csv", writes)
        (run_dir / "checks.txt").write_text("\n".join(checks) + "\n", encoding="utf-8")
        html_content = make_html(
            run_id,
            hex_digest,
            frames,
            metrics,
            [
                ("Display start line", start_line_sample),
                ("Clear RAM begins", clear_sample),
                ("Welcome icon, byte 0", welcome_sample),
                ("1500-tick status redraw", status_page_sample),
                ("Default mode digit 1", default_digit_sample),
                ("After key, mode digit 2", key_digit_sample),
            ],
        )
        html_path = run_dir / "lcd-capture.html"
        html_path.write_text(html_content, encoding="utf-8")
        chrome_path = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if not Path(chrome_path).is_file():
            discovered = shutil.which("google-chrome") or shutil.which("chromium")
            if not discovered:
                raise FileNotFoundError("Google Chrome or Chromium is not available for the PNG capture")
            chrome_path = discovered
        screenshot_path = run_dir / "lcd-bus-evidence.png"
        screenshot_width, screenshot_height, browser_version = capture_png(
            html_path, screenshot_path, chrome_path
        )
        checks.append(
            f"PASS Playwright/Chrome offline file screenshot {screenshot_width}x{screenshot_height}"
        )
        checks.append("PASS PNG decoded, has visible detail, and exceeds readability dimensions")
        (run_dir / "checks.txt").write_text("\n".join(checks) + "\n", encoding="utf-8")

        source_hashes = [
            f"{sha256(root / path)}  {path.as_posix()}" for path in (HEX_RELATIVE_PATH, *SOURCE_PATHS)
        ]
        (run_dir / "source-sha256.txt").write_text("\n".join(source_hashes) + "\n", encoding="utf-8")
        metrics["browser"] = (
            f"Chrome {browser_version} via Playwright {importlib.metadata.version('playwright')}"
        )
        metrics["run_id"] = run_id
        metrics["timestamp_utc"] = now.isoformat()
        metrics["screenshot"] = screenshot_path.name
        metrics["screenshot_dimensions"] = [screenshot_width, screenshot_height]
        metrics["checks"] = checks
        metrics["script_sha256"] = sha256(Path(__file__).resolve())
        (run_dir / "run-summary.json").write_text(
            json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        result_status = "PASS"
        summary_lines = [
            f"overall={result_status}",
            f"hex_sha256={hex_digest}",
            f"run_id={run_id}",
            f"s51_version={s51_version}",
            f"browser=Chrome {browser_version}",
            f"vcd_sha256_uncompressed={vcd_digest}",
            f"vcd_bytes_uncompressed={vcd_raw_size}",
            f"vcd_bytes_gzip={compressed_vcd.stat().st_size}",
            f"e_falling_edges_total={falling_edges}",
            f"unselected_setup_edges={unselected_edges}",
            f"selected_bus_writes={selected_edges}",
            f"data_writes={len(data_writes)}",
            f"clear_data_writes={len(clear_writes)}",
            f"welcome_data_writes={len(welcome_writes)}",
            f"default_status_data_writes={len(status_writes)}",
            f"mode_key_update_data_writes={len(key_writes)}",
            f"timer2_start_ms={timer_start_ms:.6f}",
            f"status_redraw_start_ms={status_start.time_ms:.6f}",
            f"timer2_writes_to_default_status={ticks_to_status}",
            f"timer2_tick_interval_ms={tick_interval_min_ms:.6f}..{tick_interval_max_ms:.6f}",
            f"welcome_ram_match_ms={welcome_ms:.6f}",
            f"default_mode1_speed3_ram_match_ms={default_ms:.6f}",
            f"mode_key_input_start_ms={press_start_ms:.6f}",
            f"mode_key_accepted_ms={accepted_ms:.6f}",
            f"buzzer_low_pulse_ms={buzzer_duration_ms:.6f}",
            f"mode2_speed3_ram_match_ms={mode2_ms:.6f}",
            f"screenshot={screenshot_path.relative_to(root).as_posix()}",
            f"screenshot_dimensions={screenshot_width}x{screenshot_height}",
            "scope=s51/uCsim 8052 instruction-level software simulation only; not Proteus or physical hardware",
        ]
        (run_dir / "summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

        artifact_paths = sorted(
            path for path in run_dir.iterdir() if path.is_file() and path.name != "artifact-sha256.txt"
        )
        (run_dir / "artifact-sha256.txt").write_text(
            "".join(f"{sha256(path)}  {path.name}\n" for path in artifact_paths), encoding="utf-8"
        )
        ensure_readme(root)
        print(f"{result_status}: LCD HEX/VCD verification complete")
        print(f"HEX SHA-256 {hex_digest}")
        print(f"Evidence {run_dir.relative_to(root)}")
        print(f"Screenshot {screenshot_path.relative_to(root)} ({screenshot_width}x{screenshot_height})")
        return 0

    except Exception as error:
        (run_dir / "failure.txt").write_text(f"{type(error).__name__}: {error}\n", encoding="utf-8")
        (run_dir / "checks.txt").write_text("\n".join(checks + [f"FAIL {error}"]) + "\n", encoding="utf-8")
        (run_dir / "summary.txt").write_text(
            f"overall={result_status}\nreason={type(error).__name__}: {error}\n"
            f"run_id={run_id}\nevidence={run_dir.relative_to(root)}\n",
            encoding="utf-8",
        )
        print(f"{result_status}: {error}", file=sys.stderr)
        print(f"Evidence {run_dir.relative_to(root)}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
