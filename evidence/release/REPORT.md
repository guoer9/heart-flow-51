# 发布复验报告

## PASS

- 当前工作区源码通过 source-sha256.txt 的逐文件 SHA-256 校验。
- source-snapshot.tar.gz 通过 Python tarfile 条目、相对路径、重复条目、AppleDouble 条目和归档内源码清单校验。
- 隔离临时解包目录中的 SDCC 构建通过。
- 灯效帧表测试通过。
- 隔离重建 HEX 的 SHA-256 为 a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f。
- 隔离重建 HEX 与 heart_flow.hex 通过 cmp -s 逐字节比较。
- s51 指令级仿真和 P3.7 脉冲校验通过。
- headless Chrome 158.0.8127.108 通过 Playwright 生成了三张日志截图。

## ISSUES

- P3.7 结果属于 12 MHz C52 指令级仿真。
- 硬件实测和 Proteus 复验没有纳入本次发布证据。

## BLOCKED

- 无。

## 路径和 SHA-256

| 产物 | 路径 | SHA-256 |
| --- | --- | --- |
| 源码清单 | evidence/release/source-sha256.txt | 12 个源码文件的逐文件值见清单 |
| 源码快照包 | evidence/release/source-snapshot.tar.gz | af0caa5f78a8430957d8b09ac24217ed4a7f98325f2093b50f7eede83da3fbc7 |
| HEX 副本 | evidence/release/heart_flow.hex | a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f |

重建状态和命令级证据见 rebuild-summary.txt、rebuild-commands.txt 及对应的 rebuild-*.log 文件。截图的页面来源是 evidence.html。
