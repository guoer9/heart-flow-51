# 验证证据索引

时间统一为 UTC。固件标识为 Intel HEX 文件的 SHA-256，源码标识见对应文件的 SHA-256 清单。图像和日志的日期取自原始记录。只留存了文件修改时间的项目在表内注明。

## 基线、选型与决策

| 路径 | 来源和时间 | 对应固件或源码 SHA-256 | 能证明的内容 | 覆盖范围之外 |
| --- | --- | --- | --- | --- |
| [00-idle/baseline.log](00-idle/baseline.log) | 环境检查脚本、SDCC 4.6.0、`s51`，2026-12-14 13:29:12 | [空闲 HEX](00-idle/idle.hex) 的哈希见下表 | C52 模型在 12 MHz 下运行约 100 ms 后停在空闲循环，并记录端口状态 | 当前固件功能、Proteus 外设模型、实物 |
| [00-idle/idle.hex](00-idle/idle.hex) | SDCC 4.6.0，2026-12-14 13:29:12 | `d5c8c9fb10b1d0d80fad340c1e370dbb77bd8352225e5b83bb9d4262bbc83466` | 可识别及复跑的空闲基线产物 | 新版固件、接线或外围器件表现 |
| [00-idle/main.c.txt](00-idle/main.c.txt) | 留存的 C 源码副本，2026-12-14 13:29:12（文件修改时间） | `d4b05ac79f1eb411e62f10e6c3b9795a2a8ead097e31a6193743fffeb70016a7` | 当时的空闲程序 | 当前程序或运行结果 |
| [00-idle/board.h.txt](00-idle/board.h.txt) | 留存的 C 头文件副本，2026-12-14 13:29:12（文件修改时间） | `5cb03b04856ba82bb5c3f4c81d714c51bab63e9ee9a08ed050fc3cf1c0cc71de` | 空闲基线的引脚定义 | 现行图形 LCD 接口和实物接线 |
| [00-idle/Makefile.txt](00-idle/Makefile.txt) | 留存的 Makefile 副本，2026-12-14 13:29:12（文件修改时间） | `6d14dabdbfa958398e3f4c928241f12e42840a6eecd92fde480ecf46a23cd92e` | 原始固件的构建规则 | 当前多源文件构建和构建是否成功 |
| [00-idle/check_environment.sh.txt](00-idle/check_environment.sh.txt) | 留存的 shell 源码副本，2026-12-14 13:29:12（文件修改时间） | `3a9ffa6687a4fb71bb4b33057e15b9bd8e1732666c5c0dc4f27991a6e2a2887a` | 原始环境检查步骤 | 命令实际结果，见基线日志 |
| [01-display/trial-5.png](01-display/trial-5.png) | 静态字模试排，生成工具未记录，2026-12-14 13:29:48（文件修改时间） | 无对应固件或源码哈希 | 五列窄字模的排版及笔画粘连 | 上屏显示、通信时序、Proteus 或实物 |
| [01-display/trial-16.png](01-display/trial-16.png) | 静态字模试排，生成工具未记录，2026-12-14 13:29:48（文件修改时间） | 无对应固件或源码哈希 | 16×16 字模的静态选型排版 | 上屏显示、通信时序、Proteus 或实物 |
| [decisions.tsv](decisions.tsv) | 人工决策记录，时间见各行第一列 | 对应证据及哈希见本表和下面的运行记录 | 记录基线保留、字模选型和验证决策 | 独立测量结果 |

## 本机验证记录

| 运行 | 生成时间 | 固件和源码标识 | 结果及范围 |
| --- | --- | --- | --- |
| [首次记录](runs/20261214T143643Z/summary.txt) | 2026-12-14 14:36:43 | [HEX SHA-256](runs/20261214T143643Z/hex-sha256.txt) · [C/H SHA-256](runs/20261214T143643Z/source-sha256.txt) | 构建、灯效测试与 `s51` 100 ms 无按键运行通过。该次运行未注入按键。 |
| [含按键测量的记录](runs/20261214T144047Z/summary.txt) | 2026-12-14 14:40:47 | [HEX SHA-256](runs/20261214T144047Z/hex-sha256.txt) · [源码 SHA-256](runs/20261214T144047Z/source-sha256.txt) | 使用相同 HEX 重建并通过灯效测试和 P3.7 脉冲检查，覆盖单键长按及三键同按两个场景。 |

下表按文件列出每次运行的来源及范围。生成时间和对应哈希见上表中同一运行的记录。新增运行的同名文件按相同规则读取。

| 记录文件 | 来源工具 | 能证明的内容 | 覆盖范围之外 |
| --- | --- | --- | --- |
| [首次](runs/20261214T143643Z/timestamp.txt) · [复跑](runs/20261214T144047Z/timestamp.txt) | `date -u` | 记录开始时的本机 UTC 时间 | 时钟校准或各命令的精确结束时间 |
| [首次](runs/20261214T143643Z/git-status.txt) · [复跑](runs/20261214T144047Z/git-status.txt) | `git status --short --branch` | 当前分支与暂存、工作区及未跟踪状态 | 文件内容与版本哈希 |
| [首次](runs/20261214T143643Z/git-diff-stat.txt) · [复跑](runs/20261214T144047Z/git-diff-stat.txt) | `git diff --stat` | 可比较的文件差异统计。记录时仓库尚无首次提交，未跟踪项见状态记录 | 未跟踪文件的差异或源码内容 |
| [首次](runs/20261214T143643Z/tool-versions.txt) · [复跑](runs/20261214T144047Z/tool-versions.txt) | Git、SDCC、`s51`、make、C 编译器、shasum 的版本输出 | 执行环境，首次记录的 `s51` 栏仅保留启动标识 | Proteus 环境与硬件型号 |
| [首次](runs/20261214T143643Z/build.log) · [复跑](runs/20261214T144047Z/build.log) | make、SDCC | 清理后从源文件编译及链接的完整输出 | 烧录后的功能或外设时序 |
| [首次](runs/20261214T143643Z/effects.log) · [复跑](runs/20261214T144047Z/effects.log) | 宿主 C 编译器、`test_effects` | 六种帧序列互异，且帧有效、跨模式衔接选择最小汉明距离 | LED 实际布局、波形、亮度或视觉效果 |
| [首次](runs/20261214T143643Z/s51.log) · [复跑](runs/20261214T144047Z/s51.log) · [复跑输入](runs/20261214T144047Z/s51-commands.txt) | `s51` C52 模型，12 MHz | 指令级运行原始输出和按键输入、端口及时间数据 | Proteus 整机仿真、实际器件时序和接线 |
| [复跑 pulse 结果](runs/20261214T144047Z/s51-pulses.txt) | awk 从 `s51` 日志提取端口与时间 | 单键长按产生一个约 60 ms 的低脉冲。三键同按产生三个约 60 ms 的低脉冲，间隔约 10 ms | 队列饱和、其他按键边界、蜂鸣器音量或实际声音 |
| [首次](runs/20261214T143643Z/hex-sha256.txt) · [复跑](runs/20261214T144047Z/hex-sha256.txt) | shasum | 构建产物身份，可与重建 HEX 比较 | 记录目录没有归档 HEX 副本，哈希无法恢复文件 |
| [首次](runs/20261214T143643Z/source-sha256.txt) · [复跑](runs/20261214T144047Z/source-sha256.txt) · [复跑校验](runs/20261214T144047Z/source-check.log) | shasum | 参与编译及复跑的源文件和脚本身份，含按键的运行复核了这些文件在验证前后的一致性 | 文件内容的备份、未列入清单的文档 |
| [首次](runs/20261214T143643Z/summary.txt) · [复跑](runs/20261214T144047Z/summary.txt) | `record_validation.sh` | 汇总当前脚本检查项和退出状态 | 运行范围外的验收项 |

## 当前专项证据索引（2026-12-14）

以下运行均对应目标 HEX `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`。每项列出本次可复查的结果与证据边界。

| 项目 | 当前记录 | 结果与覆盖范围 | 证据边界 |
| --- | --- | --- | --- |
| 按键与控制 | [controls 运行索引](controls/20261214T154607Z/index.md) · [摘要](controls/20261214T154607Z/summary.txt) | s51、C52、12 MHz 指令级运行，12 项通过，覆盖消抖、长按、释放重按、模式回绕、五档速度边界和动画期间响应。 | MCU 模型引脚与仿真时钟测量；不证明 Proteus 整机或实物按键、电气波形。 |
| LCD 总线与状态页 | [LCD 摘要](lcd/run-20261214T154419.188184Z/summary.txt) · [断言](lcd/run-20261214T154419.188184Z/checks.txt) · [解码总线](lcd/run-20261214T154419.188184Z/decoded-bus.csv) · [采集截图](lcd/run-20261214T154419.188184Z/lcd-bus-evidence.png) | 1,832 个选中写周期、1,728 个 RAM 数据写入，欢迎页、默认状态页和模式键更新与字模预期一致，并记录 1,500 次 Timer 2 写入。 | VCD 的 P1/P2 是 s51 模拟 SFR；截图来自本地离线页面，不是 Proteus 或实体 LCD 观察。 |
| 16 路移位输出与灯效帧 | [shift 摘要](shift/runs/20261214T152726.615198Z/summary.txt) · [逐帧 CSV](shift/runs/20261214T152726.615198Z/frames.csv) · [引脚 VCD](shift/runs/20261214T152726.615198Z/pins.vcd) · [运行元数据](shift/runs/20261214T152726.615198Z/run.json) | 记录 86 次 STCP 上升沿，前置各有 16 次 SHCP 上升沿；六种模式及回绕按指定两片 74HC595 连接关系解码。 | 采集截止于 MCU 模型引脚；595 输出脚、接线、LED 位置、极性和亮度尚未在 Proteus 或实物确认。 |
| Timer 2 时序 | [时序摘要](timing/summary.txt) · [样本表](timing/samples.tsv) · [事件轨迹](timing/trace.tsv) · [方法与边界](timing/README.md) | s51 观察 20 个样本，最大 859 µs；计入 RETI 推定执行时间为 861 µs，目标周期为 1 ms。 | 是有限样本的指令级仿真观察，不构成最坏执行时间上界或硬件时序结论。 |
| 发布与重建 | [发布报告](release/REPORT.md) · [隔离重建摘要](release/rebuild-summary.txt) · [HEX 校验](release/hex-sha256.txt) · [发布目录清单](release/artifact-sha256.txt) | 源码快照隔离重建、灯效测试、HEX 哈希和逐字节比较通过；s51 脉冲检查也通过。 | s51 结果只说明 C52 指令级软件运行；不作为 Proteus 验收。离线 ZIP 的生成和校验结果见本次收尾记录。 |
| 六种模式离线回放 | [回放入口](patterns/index.html) · [页面预览](patterns/preview.png) · [输入哈希](patterns/input-sha256.txt) · [使用说明](patterns/README.md) | 页面汇集与固件帧表和 shift 采集相符的六种 16 灯帧序，可离线查看。 | 页面及预览是软件资料，不证明实体灯位、方向、间距、亮度或 Proteus 运行。 |

## 机房待验收状态

[机房入口](../lab/START.html)列出离线操作步骤、目标 HEX 和现场检查项；[留证说明](../lab/留证目录说明.txt)规定保留工程、原始截图和仪器导出文件；[验收 CSV 模板](../lab/验收记录模板.csv)中的现场型号、实测值、结论和证据路径仍待填写。当前未发现可重开的 Proteus 工程或现场采集文件。Proteus 整机仿真、实物接线与调试尚未完成，LCD 实际显示、74HC595 驱动电流和蜂鸣器声学表现仍待现场验证。
