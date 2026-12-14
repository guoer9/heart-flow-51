#!/usr/bin/env python3

from __future__ import annotations

import html
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright


RELEASE_DIR = Path(__file__).resolve().parent
HTML_PATH = RELEASE_DIR / "evidence.html"
RENDER_LOG = RELEASE_DIR / "render-log.txt"
CHROME_PATH = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def read_text(name: str) -> str:
    return (RELEASE_DIR / name).read_text(encoding="utf-8")


def escape(value: str) -> str:
    return html.escape(value, quote=False)


def code_block(name: str, title: str) -> str:
    return (
        f'<div class="source-label">数据源文件 · {escape(name)}</div>'
        f'<h3>{escape(title)}</h3>'
        f'<pre>{escape(read_text(name))}</pre>'
    )


def build_page() -> None:
    summary = read_text("rebuild-summary.txt")
    generated = next(
        (line.split("=", 1)[1] for line in summary.splitlines() if line.startswith("generated_utc=")),
        "unknown",
    )
    archive_sha = next(
        (line.split("=", 1)[1] for line in summary.splitlines() if line.startswith("archive_sha256=")),
        "unknown",
    )
    hex_sha = read_text("hex-sha256.txt").split()[0]

    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AT89C52 爱心流水灯 · 发布复验证据</title>
  <style>
    :root {{
      color-scheme: light;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
        "Hiragino Sans GB", sans-serif;
      color: #1f2937;
      background: #eef2f6;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: #eef2f6; }}
    main {{ width: min(1180px, calc(100% - 48px)); margin: 0 auto; padding: 40px 0 64px; }}
    header, section {{
      background: #ffffff;
      border: 1px solid #d8dee8;
      border-radius: 14px;
      box-shadow: 0 5px 20px rgba(28, 39, 56, 0.06);
    }}
    header {{ padding: 32px 36px; margin-bottom: 20px; }}
    section {{ padding: 28px 32px; margin: 20px 0; }}
    h1 {{ margin: 8px 0 12px; font-size: 30px; letter-spacing: -0.02em; }}
    h2 {{ margin: 0 0 18px; font-size: 22px; }}
    h3 {{ margin: 8px 0 10px; font-size: 15px; color: #374151; }}
    p {{ line-height: 1.7; margin: 8px 0; }}
    .eyebrow {{ margin: 0; color: #2563eb; font-size: 13px; font-weight: 700; letter-spacing: 0.08em; }}
    .meta {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 24px; }}
    .meta div {{ padding: 14px 16px; background: #f7f9fc; border-radius: 10px; }}
    .meta strong {{ display: block; font-size: 12px; color: #64748b; margin-bottom: 5px; }}
    .meta span {{ display: block; overflow-wrap: anywhere; font-size: 14px; }}
    .source-label {{ margin-top: 18px; color: #64748b; font-size: 12px; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
    pre {{
      margin: 0;
      padding: 16px;
      overflow: auto;
      white-space: pre-wrap;
      word-break: break-word;
      color: #172033;
      background: #f6f8fb;
      border: 1px solid #e1e7ef;
      border-radius: 9px;
      font: 12px/1.55 ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    }}
    details {{ margin-top: 18px; }}
    summary {{ cursor: pointer; color: #2563eb; font-weight: 600; }}
    .scope {{ color: #4b5563; }}
    @media (max-width: 760px) {{
      main {{ width: min(100% - 24px, 1180px); padding-top: 18px; }}
      header, section {{ padding: 22px 18px; }}
      .meta {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <main>
    <header id="overview">
      <p class="eyebrow">RELEASE EVIDENCE · PASS</p>
      <h1>AT89C52 爱心流水灯发布复验</h1>
      <p>本页由本地原始日志生成，保留命令、工具版本、构建输出、测试输出和 s51 采样结果。</p>
      <div class="meta">
        <div><strong>生成时间 UTC</strong><span>{escape(generated)}</span></div>
        <div><strong>快照包 SHA-256</strong><span>{escape(archive_sha)}</span></div>
        <div><strong>可加载 HEX SHA-256</strong><span>{escape(hex_sha)}</span></div>
      </div>
      <p class="scope">证据来源是 evidence/release/ 下的重建日志和命令文件。s51 结果的范围是 12 MHz C52 指令级仿真。硬件实测与 Proteus 不在本次证据范围内。</p>
    </header>

    <section id="build-and-version">
      <h2>构建与工具版本</h2>
      <p>以下区块直接读取隔离解包目录中的构建命令输出和本机工具版本记录。</p>
      {code_block("rebuild-tool-versions.txt", "工具版本原始输出")}
      {code_block("rebuild-build.log", "SDCC 构建原始输出")}
    </section>

    <section id="effects-test">
      <h2>灯效帧表测试</h2>
      <p>以下区块直接读取当前快照执行 tools/test_effects.sh 的输出。</p>
      {code_block("rebuild-effects.log", "灯效测试原始输出")}
    </section>

    <section id="p37-sampling">
      <h2>P3.7 蜂鸣器采样</h2>
      <p>以下命令驱动 s51 输入，采样结果由实际 s51 输出按既有校验规则提取。结果保留 60 ms 鸣响和 10 ms 间隔的测量值。</p>
      {code_block("s51-commands.txt", "s51 指令输入")}
      {code_block("rebuild-s51-pulses.txt", "P3.7 采样结果")}
      <details>
        <summary>查看完整 s51 原始输出</summary>
        {code_block("rebuild-s51.log", "s51 原始输出")}
      </details>
    </section>

    <section id="artifact-check">
      <h2>产物复验</h2>
      <p>源码快照内容哈希、HEX SHA-256 和逐字节比较均来自实际命令输出。</p>
      {code_block("rebuild-source-check.log", "快照源码哈希输出")}
      {code_block("rebuild-hex-sha256.txt", "隔离重建 HEX 哈希输出")}
      {code_block("rebuild-hex-compare.txt", "HEX 逐字节比较输出")}
    </section>
  </main>
</body>
</html>
"""
    HTML_PATH.write_text(page, encoding="utf-8")


def chrome_version() -> str:
    result = subprocess.run(
        [str(CHROME_PATH), "--version"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def render() -> None:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            executable_path=str(CHROME_PATH),
        )
        page = browser.new_page(
            viewport={"width": 1440, "height": 1000},
            device_scale_factor=1,
        )
        page.goto(HTML_PATH.as_uri(), wait_until="load")
        page.locator("#build-and-version").screenshot(
            path=str(RELEASE_DIR / "build-and-version.png"),
        )
        page.locator("#effects-test").screenshot(
            path=str(RELEASE_DIR / "effects-test.png"),
        )
        page.locator("#p37-sampling").screenshot(
            path=str(RELEASE_DIR / "p3-7-sampling.png"),
        )
        browser.close()

    import playwright

    RENDER_LOG.write_text(
        "\n".join(
            [
                "status=PASS",
                f"generated_utc={generated}",
                f"python={sys.executable}",
                f"playwright_package={playwright.__file__}",
                f"chrome={chrome_version()}",
                "html=evidence.html",
                "screenshots=build-and-version.png,effects-test.png,p3-7-sampling.png",
                "source_files=rebuild-tool-versions.txt,rebuild-build.log,rebuild-effects.log,s51-commands.txt,rebuild-s51-pulses.txt,rebuild-s51.log",
                "scope=s51 instruction-level simulation only",
                f"command={sys.executable} render_evidence.py",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    summary = read_text("rebuild-summary.txt")
    if not summary.startswith("status=PASS\n"):
        raise SystemExit("rebuild-summary.txt is not PASS")
    if not CHROME_PATH.is_file():
        raise SystemExit(f"Chrome executable not found: {CHROME_PATH}")
    build_page()
    render()
