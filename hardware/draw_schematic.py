#!/usr/bin/env python3
"""Generate the two-sheet, print-ready AT89C52 heart-flow schematic PDF."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle


OUT = Path(__file__).with_name("schematic.pdf")
SHEET = (16.54, 11.69)  # A3 landscape, inches
FONT_FAMILIES = {entry.name for entry in font_manager.fontManager.ttflist}
for candidate in (
    Path("/System/Library/Fonts/PingFang.ttc"),
    Path("/System/Library/Fonts/STHeiti Medium.ttc"),
    Path("/System/Library/Fonts/Supplemental/Songti.ttc"),
    Path.home() / "Library/Fonts/STHeiti Medium.ttc",
):
    if candidate.exists():
        font_manager.fontManager.addfont(candidate)
        FONT_FAMILIES.add(font_manager.FontProperties(fname=candidate).get_name())
FONT_FAMILY = next(
    (name for name in ("PingFang SC", "Heiti SC", "Heiti TC", "STHeiti", "Microsoft YaHei", "Noto Sans CJK SC", "Songti SC")
     if name in FONT_FAMILIES),
    None,
)
if FONT_FAMILY is None:
    raise RuntimeError("Install a Chinese sans-serif font such as PingFang SC or Microsoft YaHei.")
plt.rcParams["font.family"] = FONT_FAMILY
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["axes.unicode_minus"] = False

INK = "#17212b"
MID = "#526170"
LIGHT = "#d8dee5"
ACCENT = "#be3346"
PAPER = "#ffffff"


def start_sheet(title, subtitle, number):
    fig, ax = plt.subplots(figsize=SHEET)
    fig.patch.set_facecolor(PAPER)
    ax.set_facecolor(PAPER)
    ax.set_xlim(0, SHEET[0])
    ax.set_ylim(0, SHEET[1])
    ax.set_aspect("auto")
    ax.axis("off")
    ax.add_patch(Rectangle((0.18, 0.18), 16.18, 11.30, fill=False, lw=0.8, ec=INK))
    ax.text(0.42, 11.17, title, fontsize=18, weight="bold", color=INK, va="top")
    ax.text(0.43, 10.78, subtitle, fontsize=8.2, color=MID, va="top")
    ax.plot([0.42, 16.10], [10.52, 10.52], color=INK, lw=0.8)
    ax.text(15.98, 0.30, f"AT89C52 · {number}/2", fontsize=7, color=MID, ha="right")
    return fig, ax


def box(ax, x, y, w, h, title, subtitle=None, lw=0.9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.06",
                                fill=False, ec=INK, lw=lw))
    ax.text(x + 0.12, y + h - 0.15, title, fontsize=10, weight="bold", va="top", color=INK)
    if subtitle:
        ax.text(x + 0.12, y + h - 0.42, subtitle, fontsize=7, va="top", color=MID)


def label(ax, x, y, text, size=7, color=INK, **kwargs):
    ax.text(x, y, text, fontsize=size, color=color, **kwargs)


def pin_list(ax, x, y, rows, step=0.215, size=6.2, color=INK):
    for index, row in enumerate(rows):
        ax.text(x, y - index * step, row, fontsize=size, color=color, va="top")


def wire(ax, points, color=INK, lw=0.8, style="-"):
    xs, ys = zip(*points)
    ax.plot(xs, ys, color=color, lw=lw, ls=style, solid_capstyle="round")


def dot(ax, x, y, color=INK):
    ax.add_patch(Circle((x, y), 0.035, color=color, zorder=4))


def net_tag(ax, x, y, text, direction="right", size=6.2):
    width = max(0.62, 0.085 * len(text) + 0.22)
    height = 0.24
    if direction == "left":
        x -= width
    ax.add_patch(FancyBboxPatch((x, y - height / 2), width, height,
                                boxstyle="round,pad=0.02,rounding_size=0.035",
                                fc="#f3f6f8", ec=LIGHT, lw=0.65))
    ax.text(x + width / 2, y, text, fontsize=size, ha="center", va="center",
            color=INK, family="monospace")


def ground(ax, x, y, scale=1.0):
    ax.plot([x, x], [y, y - 0.13 * scale], color=INK, lw=0.8)
    for width, offset in [(0.30, 0.13), (0.20, 0.20), (0.10, 0.27)]:
        ax.plot([x - width * scale / 2, x + width * scale / 2],
                [y - offset * scale, y - offset * scale], color=INK, lw=0.8)


def heart_outline(ax, cx, cy, sx, sy):
    coords = [
        (0, .43), (-.16, .56), (-.37, .53), (-.51, .37), (-.52, .15),
        (-.40, -.04), (-.23, -.24), (0, -.52), (.22, -.25),
        (.40, -.05), (.52, .17), (.51, .38), (.36, .54), (.15, .56), (0, .43)
    ]
    ax.plot([cx + px * sx for px, _ in coords], [cy + py * sy for _, py in coords],
            color=ACCENT, lw=1.5, zorder=1)
    point_map = {
        0: (0, .43), 1: (.18, .50), 2: (.36, .48), 3: (.48, .30),
        4: (.51, .08), 5: (.43, -.12), 6: (.28, -.30), 7: (.12, -.46),
        8: (0, -.56), 9: (-.12, -.46), 10: (-.28, -.30), 11: (-.43, -.12),
        12: (-.51, .08), 13: (-.48, .30), 14: (-.36, .48), 15: (-.18, .50),
    }
    for index in range(16):
        px, py = point_map[index]
        x, y = cx + px * sx, cy + py * sy
        ax.add_patch(Circle((x, y), 0.105, fc=PAPER, ec=ACCENT, lw=1.1, zorder=3))
        ax.text(x, y, f"{index}", fontsize=5.7, color=ACCENT, ha="center", va="center",
                weight="bold", zorder=4)


def sheet_one():
    fig, ax = start_sheet("爱心流水灯控制器原理图", "供电基准 + MCU 最小系统 + 两片移位寄存器 + 16 路 LED", "1")

    # Main MCU pin map. The DIP package pin numbers are shown on every used connection.
    box(ax, .48, 4.12, 4.12, 6.05, "U1 · AT89C52", "DIP-40 · 时钟 12 MHz · 逻辑电源 +5 V")
    left_rows = [
        "1   P1.0  ← MCU_LED_SER", "2   P1.1  ← MCU_LED_SHCP", "3   P1.2  ← MCU_LED_STCP",
        "4   P1.3  ← LED_OE_N", "5   P1.4  → LCD_RS", "6   P1.5  → LCD_E",
        "7   P1.6  → LCD_CS1_N", "8   P1.7  → LCD_CS2_N", "9   RST   ← RESET",
        "10  P3.0/RXD      NC", "11  P3.1/TXD      NC", "12  P3.2  ← KEY_MODE_N",
        "13  P3.3  ← KEY_UP_N", "14  P3.4  ← KEY_DOWN_N", "15  P3.5  → LCD_RESET_N",
        "16  P3.6/WR       NC", "17  P3.7  → BUZZER_CTL", "18  XTAL2 ← 12 MHz X1",
        "19  XTAL1 ← 12 MHz X1", "20  GND   → GND",
    ]
    right_rows = [
        "40  VCC   → +5V", "39  P0.0/AD0      NC", "38  P0.1/AD1      NC",
        "37  P0.2/AD2      NC", "36  P0.3/AD3      NC", "35  P0.4/AD4      NC",
        "34  P0.5/AD5      NC", "33  P0.6/AD6      NC", "32  P0.7/AD7      NC",
        "31  EA/VPP → +5V", "30  ALE/PROG      NC", "29  PSEN          NC",
        "28  P2.7  ↔ LCD_DB7", "27  P2.6  ↔ LCD_DB6", "26  P2.5  ↔ LCD_DB5",
        "25  P2.4  ↔ LCD_DB4", "24  P2.3  ↔ LCD_DB3", "23  P2.2  ↔ LCD_DB2",
        "22  P2.1  ↔ LCD_DB1", "21  P2.0  ↔ LCD_DB0",
    ]
    pin_list(ax, .68, 9.43, left_rows, step=.238, size=6.0)
    pin_list(ax, 2.68, 9.43, right_rows, step=.238, size=6.0)

    box(ax, 4.86, 7.02, 2.55, 3.15, "Y1 · 晶振", "12 MHz")
    label(ax, 5.05, 9.30, "U1 pin 18 XTAL2 ──┐", size=7)
    label(ax, 5.05, 8.95, "                         ├── Y1 ──┤", size=7)
    label(ax, 5.05, 8.60, "U1 pin 19 XTAL1 ──┘", size=7)
    label(ax, 5.05, 8.12, "C1 30 pF: XTAL1 → GND", size=6.8)
    label(ax, 5.05, 7.82, "C2 30 pF: XTAL2 → GND", size=6.8)
    label(ax, 5.05, 7.42, "以晶振负载参数复核", size=6.5, color=MID)

    box(ax, 4.86, 4.12, 2.55, 2.60, "RESET · 高有效", "RST pin 9")
    label(ax, 5.06, 6.02, "+5V ── C3 10 µF (+)", size=7)
    label(ax, 5.06, 5.67, "                    (−) ──┬── RST", size=7)
    label(ax, 5.06, 5.32, "                            ├── R1 10 kΩ ── GND", size=6.3)
    label(ax, 5.06, 4.97, "+5V ── SW_RESET ── R2 1 kΩ ─┘", size=6.1)
    label(ax, 5.06, 4.52, "复位电容正极接 +5V", size=6.5, color=MID)

    box(ax, 7.68, 7.02, 3.50, 3.15, "U2 · 74HC595", "近片 · DIP-16 · QA–QH → L0–L7")
    u2rows = ["14 SER ← MCU_LED_SER (U1 pin 1)", "11 SHCP ← MCU_LED_SHCP (U1 pin 2)",
              "12 STCP ← MCU_LED_STCP (U1 pin 3)", "13 /OE ← LED_OE_N (U1 pin 4)",
              "10 /SRCLR → +5V (direct)", "16 VCC → +5V   8 GND → GND",
              "9 QH′ → U3 pin 14 SER", "15 QA→L0  1 QB→L1  2 QC→L2  3 QD→L3",
              "4 QE→L4  5 QF→L5  6 QG→L6  7 QH→L7"]
    pin_list(ax, 7.92, 9.30, u2rows, step=.27, size=6.2)

    box(ax, 7.68, 4.12, 3.50, 2.60, "U3 · 74HC595", "远片 · DIP-16 · QA–QH → L8–L15")
    u3rows = ["14 SER ← U2 pin 9 QH′", "11 SHCP ← MCU_LED_SHCP", "12 STCP ← MCU_LED_STCP",
              "13 /OE ← LED_OE_N (shared with U2)", "10 /SRCLR → +5V (direct)",
              "16 VCC → +5V   8 GND → GND", "15 QA→L8  1 QB→L9  2 QC→L10  3 QD→L11",
              "4 QE→L12  5 QF→L13  6 QG→L14  7 QH→L15"]
    pin_list(ax, 7.92, 6.06, u3rows, step=.245, size=6.0)

    # Shared reset, output-enable, and supply behavior.
    wire(ax, [(7.12, 3.68), (7.12, 3.48), (8.20, 3.48)])
    net_tag(ax, 7.12, 3.48, "LED_OE_N", "left", 6.0)
    wire(ax, [(8.2, 3.48), (8.2, 3.20), (8.35, 3.20)])
    wire(ax, [(8.2, 3.48), (10.8, 3.48), (10.8, 3.20)])
    label(ax, 8.34, 3.13, "R3 10 kΩ 上拉至 +5V；U2/U3 /OE 共网", size=6.2)
    label(ax, .56, 3.66, "+5V 电源母线：U1 pin 40、U2/U3 pin 16、两片 /SRCLR、LCD 逻辑电源", size=6.8)
    label(ax, .56, 3.35, "GND 母线：U1 pin 20、U2/U3 pin 8、每颗 LED 阴极、按键公共端、蜂鸣器回路", size=6.8)
    label(ax, .56, 3.02, "C4/C5/C6 各 100 nF：分别跨 U1-40/20、U2-16/8、U3-16/8；C7 100 µF 跨电源入口 +5V/GND。", size=6.5)

    box(ax, 11.48, 7.02, 4.55, 3.15, "D1–D16 · 红色 LED 心形排布", "每路独立 820 Ω；高电平点亮")
    heart_outline(ax, 13.67, 8.55, 3.8, 1.70)
    label(ax, 11.74, 7.30, "输出脚 L0–L15 各自接限流电阻 → LED 阳极；LED 阴极各自接 GND。", size=6.4)

    box(ax, 11.48, 4.12, 4.55, 2.60, "接口与电气基准", "便于在 Proteus 按功能网名逐段绘制")
    notes = [
        "5V 稳压直流电源；电源入口标注 +5V / GND。",
        "U1 EA/VPP pin 31 固定接 +5V；P0、ALE、PSEN 未用并标 NC。",
        "LED_OE_N 上拉使复位期间显示关闭，MCU 拉低后使能。",
        "L0 在顶部凹口；L1 从右侧沿轮廓顺时针；L8 在下尖端。",
        "820 Ω 时估算电流约 3.3 mA/路。",
        "按目标型号核对 595 输出电流与 LED 正向压降。",
    ]
    pin_list(ax, 11.72, 5.98, notes, step=.33, size=6.4)

    box(ax, .48, .75, 15.55, 1.94, "LED 输出逐路连接表", "每路 595 输出 → 820 Ω 电阻 → 红色 LED 阳极；LED 阴极单独接 GND")
    for column in range(4):
        start = column * 4
        x = .78 + column * 3.82
        for row in range(4):
            index = start + row
            chip = "U2" if index < 8 else "U3"
            output_pin = [15, 1, 2, 3, 4, 5, 6, 7][index % 8]
            output_name = ["QA", "QB", "QC", "QD", "QE", "QF", "QG", "QH"][index % 8]
            y = 2.04 - row * .27
            label(ax, x, y,
                  f"L{index}: {chip}-{output_pin} {output_name} → R{index + 4} → D{index + 1} → GND",
                  size=5.8, family="monospace")
    label(ax, .50, .45, "元件基准：AT89C52 DIP-40 · SN74HC595 DIP-16 ×2 · 12 MHz · 5 V · 16 × 红色 LED。", size=6.5, weight="bold")
    label(ax, .50, .27, "数据手册：Microchip AT89C52 DS0313；TI SN74HC595 SCLS041。晶振负载与各器件电流参数按采购型号复核。", size=5.9, color=MID)
    return fig


def sheet_two():
    fig, ax = start_sheet("LCD、按键与提示音接口", "LCD 使用模块功能信号名，不填写未知模组的物理端子编号", "2")

    box(ax, .52, 6.28, 8.20, 3.93, "LCD1 · KS0108 兼容 128×64 图形 LCD", "双低有效片选 · 8 位并行写入 · 模组端子顺序以实际型号手册为准")
    # LCD block and abstract logical interface. No physical module pin number is implied.
    ax.add_patch(Rectangle((3.15, 7.37), 3.16, 1.75, fill=False, ec=INK, lw=1.0))
    ax.text(4.73, 8.78, "LCD1", ha="center", va="center", fontsize=12, weight="bold")
    ax.text(4.73, 8.42, "128 × 64 · KS0108 compatible", ha="center", fontsize=7.1, color=MID)
    ax.text(4.73, 8.02, "欢迎字样：爱心流水灯", ha="center", fontsize=8, color=ACCENT)
    ax.text(4.73, 7.66, "逻辑功能端子名，不代表端子序号", ha="center", fontsize=6.3, color=MID)
    lcd_left = [("DB0–DB7", "P2.0–P2.7"), ("RS", "P1.4"), ("E", "P1.5"),
                ("CS1_N · 左半屏", "P1.6"), ("CS2_N · 右半屏", "P1.7"), ("RESET_N", "P3.5")]
    for idx, (sig, mcu) in enumerate(lcd_left):
        y = 8.98 - idx * .27
        label(ax, .78, y, sig, 6.9, weight="bold")
        label(ax, 2.08, y, "← " + mcu, 6.6, family="monospace")
        wire(ax, [(2.85, y - .03), (3.15, y - .03)], lw=.65)
    lcd_right = [("R/W", "GND，固定写模式"), ("CS3", "+5V，按 KS0108 逻辑要求"),
                 ("VDD / VSS", "+5V / GND，依模组额定值"),
                 ("V0 / VOUT / VEE", "偏压网络按模组手册"),
                 ("LED A / K", "背光限流按模组额定值")]
    for idx, (sig, value) in enumerate(lcd_right):
        y = 8.85 - idx * .35
        label(ax, 6.55, y, sig, 6.4, weight="bold")
        label(ax, 7.42, y, value, 6.0)
        wire(ax, [(6.31, y - .03), (6.48, y - .03)], lw=.65)

    box(ax, 9.02, 6.28, 7.00, 3.93, "SW1–SW3 · 按键输入", "按下为低有效 · 三路上拉独立")
    rows = [
        ("SW1 MODE", "U1 pin 12 P3.2"),
        ("SW2 SPEED+", "U1 pin 13 P3.3"),
        ("SW3 SPEED−", "U1 pin 14 P3.4"),
    ]
    for idx, (name, mcu) in enumerate(rows):
        y = 8.97 - idx * .82
        ax.add_patch(Circle((9.72, y), .045, color=INK))
        wire(ax, [(9.72, y), (10.18, y)], lw=.8)
        label(ax, 10.28, y + .03, name, 7.2, weight="bold", va="center")
        wire(ax, [(12.12, y), (12.72, y)], lw=.8)
        label(ax, 12.80, y + .03, mcu, 6.3, family="monospace", va="center")
        wire(ax, [(12.72, y), (12.72, y + .24)], lw=.65)
        wire(ax, [(12.52, y + .24), (12.92, y + .24)], lw=.65)
        label(ax, 13.05, y + .22, f"R{22 + idx} 10 kΩ → +5V", 6.1, va="center")
        wire(ax, [(9.72, y), (9.72, y - .20)], lw=.7)
        # Open switch contact to ground, button bridges the gap when pressed.
        wire(ax, [(9.72, y - .20), (9.88, y - .31)], lw=.9)
        wire(ax, [(10.07, y - .34), (10.28, y - .34)], lw=.8)
        ground(ax, 10.28, y - .34, .72)
        label(ax, 10.48, y - .33, "SW 按下接 GND", 5.8, va="center", color=MID)
    label(ax, 9.50, 6.58, "三键公共地回到 GND；按键端口配置为输入并由外接 10 kΩ 上拉。", size=6.5)

    box(ax, .52, 3.19, 7.40, 2.54, "BZ1 · 5 V 有源蜂鸣器", "额定工作电流 ≤ 8 mA · PNP 高边开关")
    label(ax, .82, 5.02, "Q1 BC557 PNP · E → +5V · C → BZ1 (+)", size=7)
    label(ax, .82, 4.62, "Q1 B ← R20 4.7 kΩ ← U1 pin 17 P3.7", size=7)
    label(ax, .82, 4.22, "R21 47 kΩ 连接 Q1 B 与 E；BZ1 (−) → GND", size=7)
    label(ax, .82, 3.82, "P3.7 拉低时 Q1 导通；BZ1 为 5 V 有源蜂鸣器，额定电流 ≤ 8 mA。", size=6.5)

    box(ax, 8.24, 3.19, 7.78, 2.54, "画图和仿真核验清单", "明确固定的逻辑连接与待型号确认项")
    verify = [
        "LCD 功能网：P2.0–P2.7→DB0–DB7；P1.4→RS；P1.5→E；P1.6/P1.7→CS1_N/CS2_N。",
        "LCD R/W 接地；CS3 固定高。CS3 是控制器逻辑功能，不声称模组外接端子存在 CS3。",
        "模组未选型：用功能名称连接 Proteus 模型；按实际型号资料确定偏压、电源、背光与端子顺序。",
        "确认模型 CS1_N/CS2_N 极性、RESET_N 时序、读写建立时间、上电偏压与背光电流限制。",
        "给 U1/U2/U3 放置 100 nF 去耦；电源入口 100 µF；全部逻辑地共地。",
        "Proteus 中检查 AT89C52 12 MHz、两个 74HC595 级联、LED 高电平点亮及按键低有效。",
    ]
    pin_list(ax, 8.48, 5.01, verify, step=.31, size=6.0)

    box(ax, .52, .73, 15.50, 1.95, "全局网名与连接摘要", "在 Proteus 用相同网名放置终端，便于按纸面手工接线")
    summary = [
        "+5V: U1-40, EA-31, U2/U3-16, U2/U3-/SRCLR, /OE 上拉, 按键上拉, LCD 逻辑电源, Q1-E。",
        "GND: U1-20, U2/U3-8, LED 阴极, 按键公共端, LCD VSS/RW, 蜂鸣器负端；去耦电容回路。",
        "MCU_LED_SER=P1.0/U1-1 → U2-14 SER；U2-9 QH′ → U3-14 SER；MCU_LED_SHCP=P1.1/U1-2 共接 U2/U3-11。",
        "MCU_LED_STCP=P1.2/U1-3 共接 U2/U3-12；LED_OE_N=P1.3/U1-4 共接 U2/U3-13，R3 10 kΩ 上拉 +5V。",
        "LCD 控制 P1.4/P1.5/P1.6/P1.7/P3.5；数据 P2.0–P2.7；按键 P3.2/P3.3/P3.4；蜂鸣器 P3.7。",
        "C4/C5/C6 各 100 nF 跨 U1-40/20、U2-16/8、U3-16/8；C7 100 µF 正极接 +5V，跨电源入口。",
    ]
    pin_list(ax, .78, 2.04, summary, step=.25, size=6.0)
    label(ax, .52, .43, "设计资料；未做 Proteus 仿真。器件依据：Microchip AT89C52 DS0313、TI SN74HC595 SCLS041；其余模块按实物型号手册复核。", size=6.2, color=MID)
    return fig


def main():
    with plt.rc_context({"font.size": 7}):
        first = sheet_one()
        second = sheet_two()
        with PdfPages(OUT, metadata={"Title": "AT89C52 爱心流水灯原理图", "Author": "Hardware design"}) as pdf:
            pdf.savefig(first, bbox_inches=None)
            pdf.savefig(second, bbox_inches=None)
        plt.close(first)
        plt.close(second)


if __name__ == "__main__":
    main()
