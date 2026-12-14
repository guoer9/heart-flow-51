# LCD 指令级验证证据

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

- `run-20261214T153304.215417Z/`，BLOCKED，ValueError: simulator log is missing timed key-input checkpoints
- `run-20261214T153518.617780Z/`，BLOCKED，ValueError: simulator log is missing timed key-input checkpoints
- `run-20261214T153640.359421Z/`，BLOCKED，AttributeError: module 'playwright' has no attribute '__version__'
- `run-20261214T153718.150557Z/`，PASS，1832 个选中总线周期，1728 个 RAM 数据写入，1500 个 Timer 2 写入至状态页。
- `run-20261214T153942.113813Z/`，PASS，1832 个选中总线周期，1728 个 RAM 数据写入，1500 个 Timer 2 写入至状态页。
- `run-20261214T154235.890893Z/`，PASS，1832 个选中总线周期，1728 个 RAM 数据写入，1500 个 Timer 2 写入至状态页。
- `run-20261214T154419.188184Z/`，PASS，1832 个选中总线周期，1728 个 RAM 数据写入，1500 个 Timer 2 写入至状态页。
