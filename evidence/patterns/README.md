# 六种心形 LED 灯效参考

打开 [index.html](index.html) 可离线查看六种灯效。页面内含样式、脚本和帧数据，不读取网络资源。

心形图按 16 颗红色 LED 绘制。L0 位于上方凹口，L1 位于右侧，L8 位于下尖。此为方便学生识别的参考排布，实际板上方向和间距以课堂样件为准。

## 操作

- 选择右侧模式名切换灯效。
- 使用上一帧、下一帧或暂停按钮检查单帧。
- 视觉间隔可调为 0.35、0.65 或 1.0 秒。
- HEX 按 `L15…L0` 显示。点亮灯号按 `L0–L15` 列出。

动画间隔只服务于观看。帧序来自 s51 的 MCU 引脚采集，并用固件帧表核对。页面不是 Proteus 仿真或实物记录。s51 的范围是 12 MHz C52 指令级仿真。LED 的心形位置按编号绘制，实体接线、方向、亮度和安装间距需要以实际样件确认。

## 重新提取与浏览器复验

在仓库根目录运行：

```sh
python3 evidence/patterns/extract_patterns.py
python3 evidence/patterns/extract_patterns.py --verify
```

脚本读取 `firmware/src/effects.c`、`firmware/build/heart_flow.ihx`、s51 运行记录和 `frames.csv`。它将 C 帧表解析为 16 位掩码，在每个模式的 s51 实测行中查找完整循环，并只把与固件表相符的实测循环嵌入页面。脚本同时验证当前 HEX 与采集记录的 SHA-256 一致。输入文件哈希写入 [input-sha256.txt](input-sha256.txt)。

`--verify` 使用本机 Google Chrome 和 Python Playwright 以 `file://` 打开 `index.html`，操作六个模式、逐帧前进和后退、速度选择、暂停与继续，检查 16 个灯位、桌面与手机内容高度、横向溢出和浏览器错误，并生成 [preview.png](preview.png)。要求安装 Python Playwright，且 Chrome 位于 `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`。

## 灯效帧表

| 模式 | 固件帧数 | s51 帧序起点 |
| --- | ---: | --- |
| 单灯绕心 | 16 | `0001` |
| 双点并行 | 8 | `0404` |
| 镜像汇聚 | 9 | `0820` |
| 两侧跳跃 | 6 | `0038` |
| 心形扩展 | 8 | `0001` |
| 轮廓波动 | 7 | `C007` |

帧序起点保留自采集片段中该模式出现的首个完整循环。HEX 状态中 bit 0 对应 L0，bit 15 对应 L15。页面把 HEX 从高位到低位显示，并按灯号升序列出当前亮灯。
