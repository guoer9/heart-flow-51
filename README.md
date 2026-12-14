# AT89C52 爱心流水灯

项目概览、目录说明、构建方式与验证边界见[项目介绍](docs/PROJECT_OVERVIEW.md)。

## 到机房先做什么

1. 解压 `HeartFlow51.zip`，在浏览器中打开解压根目录的 `START.html`。从源码目录查看时，打开[机房验收入口](lab/START.html)。
2. 在解压根目录打开 Windows PowerShell，核对随包提供的已编译固件。命令为 `Get-FileHash .\heart_flow.hex -Algorithm SHA256`，预期值为 `a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f`。源码目录内可查看同一份[验收固件 HEX](evidence/release/heart_flow.hex)。
3. 在学校的 Proteus 中新建工程，按图放置器件并接线。双击 AT89C52，在芯片属性中加载解压根目录的 `heart_flow.hex`，将时钟频率设为 **12 MHz**，保存工程后运行。参见[原理图 PDF](hardware/schematic.pdf)和[接线说明](hardware/README.md)。
4. 用浏览器打开[灯效离线回放](evidence/patterns/index.html)，对照心形布灯、六种灯效及切换方向。按 `START.html` 逐项检查 Proteus 中的欢迎页、默认模式 **1** 和速度 **3**、速度边界、按键响应和蜂鸣，保存工程与原始截图。**现场 Proteus 验收通过后再领取散件。**

机房使用浏览器、Windows PowerShell 和学校已有的 Proteus。交付物为离线建工程资料，Proteus 工程和实物记录留待现场补齐，[课程报告](report/)为阶段稿。

## 电路核对

- 16 颗红色 LED 排成可辨认的心形，每路独立限流。L0 在顶部凹口，L1 在右侧，L8 在下尖。两片级联 SN74HC595 驱动六种灯效和五档速度，两片的 `/SRCLR` 接高电平，`/OE` 均接 P1.3。
- 独立的 128×64 KS0108 兼容图形 LCD 显示欢迎文字“爱心流水灯”，随后显示模式和速度。模块对外提供左右两根低有效片选，左半屏接 P1.6，右半屏接 P1.7。CS3 属于控制器内部信号。模块的 R/W 接地。
- 三个按键依次用于切换模式、加速和减速。验收时观察每次有效按键的短鸣反馈，以及动画运行期间的按键响应。参见[系统设计](docs/SYSTEM_DESIGN.md)及[器件与工具调研](docs/RESEARCH.md)。

## 从源码复验与打包

在开发机上安装 SDCC 和 make。macOS 可用 `brew install sdcc` 安装 SDCC，用 `xcode-select --install` 安装 make 和本机 C 编译器。帧表测试使用本机 C 编译器，指令级复验另需 PATH 中有 SDCC 的 `s51`，离线包制作使用 Python 3。机房按预编译 HEX 验收即可。

在源码根目录运行所需命令。环境检查和记录脚本会执行清理后重建，因此会清空 `firmware/build/`。需要保留的旧产物请先移出该目录。

| 操作 | 命令 |
| --- | --- |
| 检查工具并清理重建 | `./tools/check_environment.sh` |
| 单独清理重建固件 | `make -C firmware clean all` |
| 运行本机灯效帧表测试 | `./tools/test_effects.sh` |
| 重建并留存构建、帧表和指令级复验记录 | `./tools/record_validation.sh` |
| 生成机房离线包 | `python3 tools/pack_lab.py` |

构建输出为 Intel HEX 文件 `firmware/build/heart_flow.ihx`。在 macOS 可用 `shasum -a 256 firmware/build/heart_flow.ihx` 与机房 HEX 核对字节一致性。打包入口见[打包脚本](tools/pack_lab.py)，包生成在源码目录的 `dist/HeartFlow51.zip`。

已归档的 SDCC 构建、帧表测试及 `s51` 指令级验证见[本次验证记录](evidence/runs/20261214T144047Z/)与[证据索引](evidence/INDEX.md)。现场建工程、领件和报告定稿的安排见[项目计划](docs/PROJECT_PLAN.md)。
