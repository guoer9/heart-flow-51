# 发布证据包

这份目录提供当前源码快照、可直接加载的 Intel HEX、副本校验和、隔离重建输出和真实工具输出截图。

## 交付物

| 路径 | 内容 |
| --- | --- |
| source-snapshot.tar.gz | 12 个源码、构建文件和复验脚本，加上归档内源码哈希清单 |
| heart_flow.hex | 与隔离重建得到的 firmware/build/heart_flow.ihx 逐字节相同的 HEX 副本 |
| source-sha256.txt | 当前工作区源码清单和逐文件 SHA-256 |
| hex-sha256.txt | heart_flow.hex 的 SHA-256 |
| rebuild_snapshot.sh | 从快照包临时解包、校验、构建、测试、s51 复验和逐字节比较的脚本 |
| render_evidence.py | 从真实日志生成本地查看页并调用 headless Chrome 截图 |
| evidence.html | 原始命令输出查看页来源 |
| build-and-version.png | 构建与工具版本截图 |
| effects-test.png | 灯效帧表测试截图 |
| p3-7-sampling.png | P3.7 采样结果截图 |

源码路径以 source-sha256.txt 为准。Python tarfile.getnames() 已确认归档包含 13 个条目，未包含 ._*、重复条目、绝对路径或父目录穿越路径。精确目录和哈希复查见 rebuild-archive-check.log。

## 复查入口

在项目根目录执行源码清单校验。

    shasum -a 256 -c evidence/release/source-sha256.txt

在本目录执行 HEX 副本校验和与完整隔离重建。

    cd evidence/release
    shasum -a 256 -c hex-sha256.txt
    ./rebuild_snapshot.sh

脚本把快照解包到临时目录，使用 make -C firmware all、./tools/test_effects.sh 和 s51 -q -t C52 -X 12M。构建与仿真日志写入本目录。已有 firmware/build 不参与这次隔离构建。

重建成功后生成查看页和截图。当前机器使用 /Volumes/2tb/opt/anaconda3/bin/python3，因为该解释器已安装 Playwright。

    /Volumes/2tb/opt/anaconda3/bin/python3 render_evidence.py

页面来源、截图工具和生成命令记录在 render-log.txt。P3.7 的证据范围是 12 MHz C52 指令级仿真。硬件实测与 Proteus 复验需要单独的设备或工程证据。

## 已记录的产物 SHA-256

| 路径 | SHA-256 |
| --- | --- |
| source-snapshot.tar.gz | af0caa5f78a8430957d8b09ac24217ed4a7f98325f2093b50f7eede83da3fbc7 |
| heart_flow.hex | a19f4afada46a3e3ca3100270a14c772466fe1da099c31dcc8dd5ae4f4460a8f |

artifact-sha256.txt 为当前发布目录文件校验清单，覆盖本目录内其余交付文件。
