#!/usr/bin/env python3
"""Build the offline LED reference page from firmware tables and s51 captures."""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import html
import json
import re
from pathlib import Path


OUTPUT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = OUTPUT_DIR.parents[1]
EFFECTS_PATH = PROJECT_ROOT / "firmware/src/effects.c"
HEX_PATH = PROJECT_ROOT / "firmware/build/heart_flow.ihx"
RUN_DIR = PROJECT_ROOT / "evidence/shift/runs/20261214T152726.615198Z"
FRAMES_PATH = RUN_DIR / "frames.csv"
RUN_JSON_PATH = RUN_DIR / "run.json"
HTML_PATH = OUTPUT_DIR / "index.html"
CHROME_PATH = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

MODE_LABELS = {
    "clockwise": "单灯绕心",
    "opposite_points": "双点并行",
    "rising_mirrors": "镜像汇聚",
    "alternating_lobes": "两侧跳跃",
    "pulse": "心形扩展",
    "falling_wave": "轮廓波动",
}

HEART_POINTS = [
    (160, 66), (192, 39), (226, 34), (253, 48),
    (267, 75), (257, 105), (235, 132), (199, 160),
    (160, 188), (121, 160), (85, 132), (63, 105),
    (53, 75), (67, 48), (94, 34), (128, 39),
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_integer_expression(expression: str, macros: dict[str, str]) -> int:
    expanded = expression.strip()
    for _ in range(len(macros) + 1):
        updated = re.sub(
            r"\b[A-Z][A-Z0-9_]*\b",
            lambda match: f"({macros[match.group(0)]})" if match.group(0) in macros else match.group(0),
            expanded,
        )
        if updated == expanded:
            break
        expanded = updated

    expanded = re.sub(r"LED\((\d+)\)", lambda match: str(1 << int(match.group(1))), expanded)
    expanded = re.sub(
        r"PAIR\((\d+)\)",
        lambda match: str((1 << int(match.group(1))) | (1 << (16 - int(match.group(1))))),
        expanded,
    )
    tree = ast.parse(expanded, mode="eval")

    def evaluate(node: ast.AST) -> int:
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return evaluate(node.left) | evaluate(node.right)
        raise ValueError(f"Unsupported firmware frame expression: {expression}")

    value = evaluate(tree)
    if not 0 <= value <= 0xFFFF:
        raise ValueError(f"Firmware frame is outside 16 bits: {expression}")
    return value


def read_firmware_effects() -> dict[str, list[int]]:
    source = EFFECTS_PATH.read_text(encoding="utf-8")
    macros = {
        name: value.strip()
        for name, value in re.findall(r"^#define\s+(\w+)\s+(.+?)\s*$", source, re.MULTILINE)
        if name.startswith("PULSE_")
    }
    arrays = {
        name: body
        for name, body in re.findall(
            r"static\s+const\s+uint16_t\s+__code\s+(\w+)\[\]\s*=\s*\{(.*?)\};",
            source,
            re.DOTALL,
        )
    }
    effect_names = re.findall(r"EFFECT\((\w+)\)", source.split("const struct Effect __code effects", 1)[1])
    effects: dict[str, list[int]] = {}
    for name in effect_names:
        if name not in arrays:
            raise ValueError(f"Firmware effect table is missing: {name}")
        expressions = [part.strip() for part in arrays[name].split(",") if part.strip()]
        effects[name] = [safe_integer_expression(expression, macros) for expression in expressions]
    if list(effects) != list(MODE_LABELS):
        raise ValueError("Firmware mode order differs from the documented six-mode order")
    return effects


def read_measured_frames() -> dict[int, list[int]]:
    grouped: dict[int, list[int]] = {mode: [] for mode in range(1, 7)}
    with FRAMES_PATH.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            mode = int(row["mode"])
            if mode:
                grouped[mode].append(int(row["mask_hex"], 16))
    return grouped


def measured_cycle(table: list[int], captured: list[int], mode: int) -> list[int]:
    for start in range(len(captured)):
        for table_start in range(len(table)):
            expected = [table[(table_start + offset) % len(table)] for offset in range(len(table))]
            if captured[start : start + len(table)] == expected:
                return expected
    raise ValueError(f"Mode {mode} has no complete s51 cycle matching firmware/src/effects.c")


def make_payload() -> tuple[list[dict[str, object]], dict[str, str]]:
    effects = read_firmware_effects()
    measured = read_measured_frames()
    run = json.loads(RUN_JSON_PATH.read_text(encoding="utf-8"))
    expected_hex_sha = run["hex_sha256_before_and_after"]
    actual_hex_sha = sha256(HEX_PATH)
    if actual_hex_sha != expected_hex_sha:
        raise ValueError("The current firmware HEX does not match the HEX used for the s51 capture")

    modes = []
    for mode_number, (name, table) in enumerate(effects.items(), start=1):
        frames = measured_cycle(table, measured[mode_number], mode_number)
        modes.append({"number": mode_number, "name": name, "label": MODE_LABELS[name], "frames": frames})

    input_hashes = {
        "firmware/src/effects.c": sha256(EFFECTS_PATH),
        "firmware/build/heart_flow.ihx": actual_hex_sha,
        "evidence/shift/runs/20261214T152726.615198Z/frames.csv": sha256(FRAMES_PATH),
        "evidence/shift/runs/20261214T152726.615198Z/run.json": sha256(RUN_JSON_PATH),
    }
    provenance = {
        "captureUtc": run["started_utc"],
        "s51Version": run["s51_version"],
        "hexSha256": actual_hex_sha,
        "framesSha256": input_hashes["evidence/shift/runs/20261214T152726.615198Z/frames.csv"],
    }
    return modes, {**input_hashes, "__provenance__": json.dumps(provenance, ensure_ascii=False)}


def build_html(modes: list[dict[str, object]], input_hashes: dict[str, str]) -> str:
    provenance = json.loads(input_hashes["__provenance__"])
    serializable_hashes = {key: value for key, value in input_hashes.items() if not key.startswith("__")}
    mode_data = json.dumps(modes, ensure_ascii=False, separators=(",", ":"))
    point_data = json.dumps(HEART_POINTS, separators=(",", ":"))
    hashes_data = json.dumps(serializable_hashes, ensure_ascii=False, separators=(",", ":"))
    labels = "".join(
        f'<button class="mode-button" type="button" data-mode="{mode["number"] - 1}">'
        f'<span class="mode-number">0{mode["number"]}</span><span>{html.escape(str(mode["label"]))}</span></button>'
        for mode in modes
    )
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>16颗心形 LED · 六种灯效参考</title>
  <style>
    :root {{ color-scheme: dark; font-family: Inter, "PingFang SC", "Microsoft YaHei", sans-serif; background: #11151b; color: #f2eee8; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: radial-gradient(ellipse at 46% -20%, #3d1b26 0, #17191f 36rem, #11151b 72rem); }}
    main {{ width: min(1120px, calc(100% - 40px)); margin: auto; padding: 34px 0 52px; }}
    .topline {{ display: flex; justify-content: space-between; gap: 20px; align-items: center; color: #c98d94; font: 700 11px/1.4 "IBM Plex Mono", monospace; letter-spacing: .16em; text-transform: uppercase; }}
    h1 {{ margin: 18px 0 8px; font-size: clamp(28px, 4vw, 42px); line-height: 1.12; letter-spacing: -.04em; }}
    .intro {{ max-width: 680px; margin: 0; color: #a9a6a2; font-size: 14px; line-height: 1.7; }}
    .notice {{ display: flex; gap: 10px; margin-top: 21px; padding: 12px 14px; border: 1px solid #6d483e; border-radius: 9px; background: #281e1d; color: #ead3bf; font-size: 12px; line-height: 1.6; }}
    .notice strong {{ color: #ffb69d; white-space: nowrap; }}
    .stage {{ display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(300px, .75fr); gap: 15px; margin-top: 20px; }}
    .panel {{ border: 1px solid #30333a; border-radius: 13px; background: rgba(25, 28, 34, .94); box-shadow: 0 18px 42px #0003; }}
    .visual {{ min-height: 452px; padding: 20px; display: grid; place-items: center; }}
    svg {{ width: min(100%, 435px); overflow: visible; }}
    .heart-outline {{ fill: #26181c; stroke: #65434a; stroke-width: 2; }}
    .heart-glow {{ fill: none; stroke: #60303c; stroke-width: 21; opacity: .18; }}
    .led {{ fill: #352c30; stroke: #79666a; stroke-width: 2; transition: fill .12s ease, filter .12s ease, stroke .12s ease; }}
    .led.on {{ fill: #ff6477; stroke: #ffd2d2; filter: drop-shadow(0 0 5px #ff304f) drop-shadow(0 0 13px #df173a); }}
    .led-index {{ fill: #b7a8a9; font: 10px "IBM Plex Mono", monospace; text-anchor: middle; dominant-baseline: central; pointer-events: none; }}
    .led-index.on {{ fill: #fff7f4; font-weight: 700; }}
    .side {{ padding: 18px; display: flex; flex-direction: column; gap: 17px; }}
    .eyebrow {{ margin: 0 0 7px; color: #85838a; font: 600 10px/1.4 "IBM Plex Mono", monospace; letter-spacing: .12em; text-transform: uppercase; }}
    .current-title {{ display: flex; align-items: baseline; gap: 10px; }}
    .current-title h2 {{ margin: 0; font-size: 22px; }}
    .current-title span {{ color: #b37881; font: 12px "IBM Plex Mono", monospace; }}
    .readout {{ display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }}
    .readout > div {{ min-width: 0; padding: 12px; border-radius: 9px; background: #13161b; border: 1px solid #2d3037; }}
    .readout strong {{ display: block; color: #817f86; font: 10px "IBM Plex Mono", monospace; letter-spacing: .08em; }}
    .readout output {{ display: block; margin-top: 7px; color: #f7eee9; font: 600 18px "IBM Plex Mono", monospace; overflow-wrap: anywhere; }}
    .lit-list {{ min-height: 17px; margin-top: 6px; color: #e8a1a6; font: 12px "IBM Plex Mono", monospace; }}
    .controls {{ display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 8px; }}
    button, select {{ color: #eee8e3; border: 1px solid #41434a; border-radius: 8px; background: #25282f; font: 600 12px inherit; }}
    button {{ min-height: 38px; padding: 8px 10px; cursor: pointer; transition: background .15s ease, border-color .15s ease, transform .12s ease; }}
    button:hover {{ border-color: #c56a7b; background: #35252c; }}
    button:active {{ transform: translateY(1px); }}
    button:focus-visible, select:focus-visible {{ outline: 2px solid #ff8c9b; outline-offset: 2px; }}
    select {{ width: 100%; height: 38px; padding: 0 10px; }}
    .speed-row {{ display: grid; grid-template-columns: auto 1fr; gap: 12px; align-items: center; color: #98969c; font-size: 12px; }}
    .mode-list {{ display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }}
    .mode-button {{ display: flex; align-items: center; gap: 9px; text-align: left; color: #c8c4c1; background: #1a1d23; border-color: #30333a; }}
    .mode-button.active {{ color: #fff0ed; background: #38252b; border-color: #bd6372; }}
    .mode-number {{ color: #a67980; font: 11px "IBM Plex Mono", monospace; }}
    .frame-meta {{ display: flex; justify-content: space-between; color: #85838a; font: 11px "IBM Plex Mono", monospace; }}
    .source {{ margin-top: 15px; padding: 16px 18px; color: #99979c; font-size: 11px; line-height: 1.65; }}
    .source summary {{ cursor: pointer; color: #d0b9b7; }}
    .hashes {{ margin: 12px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; font: 10px/1.6 "IBM Plex Mono", monospace; }}
    .layout-note {{ color: #78767d; }}
    @media (max-width: 760px) {{
      main {{ width: min(100% - 24px, 560px); padding-top: 23px; }}
      .topline {{ align-items: flex-start; }}
      .stage {{ grid-template-columns: 1fr; }}
      .visual {{ min-height: 340px; padding: 14px; }}
      .side {{ gap: 14px; }}
      .notice {{ align-items: flex-start; }}
    }}
  </style>
</head>
<body>
  <main>
    <div class="topline"><span>机房灯效参考 · 16 × RED LED</span><span>s51 frame capture</span></div>
    <h1>六种心形流水灯</h1>
    <p class="intro">按模式查看实测帧序。点选灯位可对照 L0–L15 编号、16 位 HEX 状态和当前点亮集合。</p>
    <div class="notice"><strong>视觉参考</strong><span>帧序来自 s51 引脚采集并与固件帧表核对。动画间隔仅供课堂观看，不代表固件计时或实物记录；此页面也不是 Proteus 仿真或硬件实测。</span></div>
    <section class="stage" aria-label="灯效演示区">
      <div class="panel visual">
        <svg id="heart" viewBox="0 0 320 220" role="img" aria-label="16颗红色LED按心形轮廓排列">
          <path class="heart-glow" d="M160 188 C133 165 53 113 53 74 C53 39 78 22 105 22 C130 22 149 39 160 59 C171 39 190 22 215 22 C242 22 267 39 267 74 C267 113 187 165 160 188 Z" />
          <path class="heart-outline" d="M160 188 C133 165 53 113 53 74 C53 39 78 22 105 22 C130 22 149 39 160 59 C171 39 190 22 215 22 C242 22 267 39 267 74 C267 113 187 165 160 188 Z" />
          <g id="leds"></g>
        </svg>
      </div>
      <div class="panel side">
        <div><p class="eyebrow">正在查看</p><div class="current-title"><h2 id="mode-title">单灯绕心</h2><span id="mode-count">模式 01 / 06</span></div></div>
        <div class="readout">
          <div><strong>HEX · L15…L0</strong><output id="hex-value">0001</output></div>
          <div><strong>当前帧</strong><output id="frame-value">01 / 16</output></div>
        </div>
        <div><p class="eyebrow">点亮灯号</p><div id="lit-list" class="lit-list">L0</div></div>
        <div class="controls">
          <button id="previous" type="button" aria-label="上一帧">← 上一帧</button>
          <button id="toggle" type="button" aria-pressed="false">暂停</button>
          <button id="next" type="button" aria-label="下一帧">下一帧 →</button>
        </div>
        <div class="speed-row"><label for="speed">视觉间隔</label><select id="speed"><option value="1000">慢 · 1.0 秒</option><option value="650" selected>中 · 0.65 秒</option><option value="350">快 · 0.35 秒</option></select></div>
        <div id="mode-list" class="mode-list">{labels}</div>
        <div class="frame-meta"><span id="play-state">自动播放</span><span id="source-frame">s51 · 采集帧 01</span></div>
      </div>
    </section>
    <details class="panel source">
      <summary>采集来源、文件哈希与灯位说明</summary>
      <p>采集时间 {html.escape(provenance["captureUtc"])} · {html.escape(provenance["s51Version"])} · 12 MHz C52 指令级仿真。灯号按环形顺序编号，L0 位于心形上方凹口，L1 在右侧，L8 在下尖，L9–L15 沿左侧回到 L0。实体安装方向与灯间距请以课堂样件为准。</p>
      <pre id="hashes" class="hashes"></pre>
    </details>
  </main>
  <script>
    const modes = {mode_data};
    const points = {point_data};
    const inputHashes = {hashes_data};
    const leds = document.querySelector("#leds");
    const speed = document.querySelector("#speed");
    const modeButtons = [...document.querySelectorAll("[data-mode]")];
    const circles = [];
    let modeIndex = 0;
    let frameIndex = 0;
    let paused = false;
    let timer = null;

    points.forEach(([x, y], index) => {{
      const group = document.createElementNS("http://www.w3.org/2000/svg", "g");
      group.setAttribute("data-led", String(index));
      const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      circle.setAttribute("cx", x);
      circle.setAttribute("cy", y);
      circle.setAttribute("r", "11");
      circle.setAttribute("class", "led");
      const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      label.setAttribute("x", x);
      label.setAttribute("y", y + 22);
      label.setAttribute("class", "led-index");
      label.textContent = `L${{index}}`;
      group.append(circle, label);
      leds.append(group);
      circles.push({{ circle, label }});
    }});

    function render() {{
      const mode = modes[modeIndex];
      const mask = mode.frames[frameIndex];
      const lit = [];
      circles.forEach((entry, index) => {{
        const isOn = (mask & (1 << index)) !== 0;
        entry.circle.classList.toggle("on", isOn);
        entry.label.classList.toggle("on", isOn);
        if (isOn) lit.push(`L${{index}}`);
      }});
      document.querySelector("#mode-title").textContent = mode.label;
      document.querySelector("#mode-count").textContent = `模式 ${{String(modeIndex + 1).padStart(2, "0")}} / 06`;
      document.querySelector("#hex-value").textContent = mask.toString(16).toUpperCase().padStart(4, "0");
      document.querySelector("#frame-value").textContent = `${{String(frameIndex + 1).padStart(2, "0")}} / ${{String(mode.frames.length).padStart(2, "0")}}`;
      document.querySelector("#lit-list").textContent = lit.length ? lit.join("  ") : "无灯点亮";
      document.querySelector("#source-frame").textContent = `s51 · 本模式 ${{String(frameIndex + 1).padStart(2, "0")}}`;
      modeButtons.forEach((button, index) => button.classList.toggle("active", index === modeIndex));
      document.querySelector("#heart").setAttribute("data-mask", mask.toString(16).toUpperCase().padStart(4, "0"));
    }}

    function setMode(index) {{ modeIndex = index; frameIndex = 0; render(); }}
    function step(amount) {{ frameIndex = (frameIndex + amount + modes[modeIndex].frames.length) % modes[modeIndex].frames.length; render(); }}
    function restartTimer() {{
      if (timer !== null) window.clearInterval(timer);
      timer = window.setInterval(() => {{ if (!paused) step(1); }}, Number(speed.value));
    }}

    modeButtons.forEach(button => button.addEventListener("click", () => setMode(Number(button.dataset.mode))));
    document.querySelector("#previous").addEventListener("click", () => step(-1));
    document.querySelector("#next").addEventListener("click", () => step(1));
    document.querySelector("#toggle").addEventListener("click", event => {{
      paused = !paused;
      event.currentTarget.textContent = paused ? "继续" : "暂停";
      event.currentTarget.setAttribute("aria-pressed", String(paused));
      document.querySelector("#play-state").textContent = paused ? "已暂停" : "自动播放";
    }});
    speed.addEventListener("change", restartTimer);
    document.querySelector("#hashes").textContent = Object.entries(inputHashes).map(([path, digest]) => `${{digest}}  ${{path}}`).join("\\n");
    render();
    restartTimer();
  </script>
</body>
</html>
'''


def verify_page() -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=str(CHROME_PATH))
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        page_errors: list[str] = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.add_init_script("""
          window.__intervalDelays = [];
          const originalSetInterval = window.setInterval.bind(window);
          window.setInterval = (callback, delay, ...args) => {
            window.__intervalDelays.push(Number(delay));
            return originalSetInterval(callback, delay, ...args);
          };
        """)
        page.goto(HTML_PATH.as_uri(), wait_until="load")
        assert page.locator("#leds [data-led]").count() == 16
        assert page.locator("#hex-value").inner_text() == "0001"
        assert page.locator("#lit-list").inner_text() == "L0"
        for index, mask in enumerate(("0001", "0404", "0820", "0038", "0001", "C007")):
            page.locator(f'[data-mode="{index}"]').click()
            assert page.locator("#heart").get_attribute("data-mask") == mask
        page.locator('[data-mode="5"]').click()
        page.locator("#toggle").click()
        page.locator("#next").click()
        assert page.locator("#heart").get_attribute("data-mask") == "701C"
        page.locator("#previous").click()
        assert page.locator("#heart").get_attribute("data-mask") == "C007"
        page.locator("#speed").select_option("350")
        assert page.evaluate("window.__intervalDelays")[-1] == 350
        paused_mask = page.locator("#heart").get_attribute("data-mask")
        page.wait_for_timeout(500)
        assert page.locator("#heart").get_attribute("data-mask") == paused_mask
        page.locator("#toggle").click()
        page.wait_for_function("document.querySelector('#heart').dataset.mask !== 'C007'", timeout=1500)
        page.locator('[data-mode="0"]').click()
        page.locator("#speed").select_option("650")
        assert page.evaluate("window.__intervalDelays")[-1] == 650
        page.locator("#toggle").click()
        assert page.locator("#toggle").inner_text() == "继续"
        page.mouse.move(10, 10)
        layout = page.evaluate("({width: document.documentElement.scrollWidth, client: document.documentElement.clientWidth, bodyHeight: document.body.scrollHeight, contentBottom: document.querySelector('main').getBoundingClientRect().bottom + window.scrollY, ledCount: document.querySelectorAll('#leds [data-led]').length})")
        assert layout["width"] == layout["client"], f"Horizontal overflow: {layout}"
        assert layout["bodyHeight"] + 1 >= layout["contentBottom"], f"Page clips content: {layout}"
        assert "100vh" not in page.locator("style").inner_text() and "height: 100%" not in page.locator("style").inner_text()
        assert page.locator("#speed option").count() == 3
        assert not page_errors, f"Browser errors: {page_errors}"
        page.set_viewport_size({"width": 390, "height": 844})
        mobile_layout = page.evaluate("({width: document.documentElement.scrollWidth, client: document.documentElement.clientWidth, bodyHeight: document.body.scrollHeight, contentBottom: document.querySelector('main').getBoundingClientRect().bottom + window.scrollY})")
        assert mobile_layout["width"] == mobile_layout["client"], f"Mobile horizontal overflow: {mobile_layout}"
        assert mobile_layout["bodyHeight"] + 1 >= mobile_layout["contentBottom"], f"Mobile page clips content: {mobile_layout}"
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.wait_for_timeout(200)
        page.screenshot(path=str(OUTPUT_DIR / "preview.png"), full_page=True)
        browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="exercise the local file in headless Chrome and save preview.png")
    args = parser.parse_args()
    modes, input_hashes = make_payload()
    HTML_PATH.write_text(build_html(modes, input_hashes), encoding="utf-8")
    serializable_hashes = {key: value for key, value in input_hashes.items() if not key.startswith("__")}
    (OUTPUT_DIR / "input-sha256.txt").write_text(
        "\n".join(f"{digest}  {path}" for path, digest in serializable_hashes.items()) + "\n",
        encoding="utf-8",
    )
    if args.verify:
        if not CHROME_PATH.is_file():
            raise SystemExit(f"Chrome executable not found: {CHROME_PATH}")
        verify_page()
        print("PASS: file:// page, six modes, frame stepping, pause/resume, speed, 16 LEDs, no overflow, no browser errors")
        print(f"Screenshot: {OUTPUT_DIR / 'preview.png'}")
    else:
        print(f"Generated {HTML_PATH}")


if __name__ == "__main__":
    main()
