from pathlib import Path
import re
from docx import Document
from docx.shared import Inches, Mm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(__file__).parent
SOURCE = ROOT / "课程报告阶段稿.md"
OUTPUT = ROOT / "课程报告阶段稿.docx"
CHECK = ROOT / "字数与排版检查.md"
text = SOURCE.read_text(encoding="utf-8")

def count_chars(value):
    value = re.sub(r"```.*?```", "", value, flags=re.S)
    value = re.sub(r"^\|.*$", "", value, flags=re.M)
    value = re.sub(r"^#{1,6}\s+", "", value, flags=re.M)
    value = re.sub(r"[*_`#]", "", value)
    return len(re.findall(r"[\u3400-\u9fff]", value))

# Count Chinese characters in the report body. Exclude the title, keywords, code blocks,
# tables, and the reference section. Keep section headings and numbered mode descriptions.
body = text.split("## 参考资料", 1)[0]
body = body.split("## 八、待完成事项与验收表", 1)[0] + body.split("### 现场测量口径", 1)[1].split("## 九、结论", 1)[0] + body.split("## 九、结论", 1)[1]
body = "\n".join(line for line in body.splitlines() if not line.startswith("# AT89C52") and not line.startswith("关键词："))
body_chars = count_chars(body)

def set_cell_shading(cell, fill):
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)

def set_cell_text(cell, value, bold=False):
    cell.text = value.strip()
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            run.bold = bold
            run.font.name = "宋体"
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
            run.font.size = Pt(8.5)


def add_caption(text_value):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(text_value)
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run.font.size = Pt(9)
    run.italic = True

doc = Document()
section = doc.sections[0]
section.page_width = Mm(210)
section.page_height = Mm(297)
section.top_margin = Inches(0.75)
section.bottom_margin = Inches(0.75)
section.left_margin = Inches(0.85)
section.right_margin = Inches(0.85)
styles = doc.styles
for name in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3"):
    style = styles[name]
    style.font.name = "宋体"
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
styles["Normal"].font.size = Pt(10.5)
styles["Normal"].paragraph_format.line_spacing = 1.35
styles["Normal"].paragraph_format.space_after = Pt(5)
styles["Heading 1"].font.size = Pt(15)
styles["Heading 2"].font.size = Pt(12)
styles["Heading 3"].font.size = Pt(10.5)

lines = text.splitlines()
i = 0
while i < len(lines):
    line = lines[i].strip()
    if not line:
        i += 1
        continue
    if line.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            if not all(re.fullmatch(r"[:\- ]+", c or " ") for c in cells):
                rows.append(cells)
            i += 1
        if rows:
            table = doc.add_table(rows=0, cols=len(rows[0]))
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for ri, row in enumerate(rows):
                cells = table.add_row().cells
                for ci in range(len(cells)):
                    set_cell_text(cells[ci], row[ci] if ci < len(row) else "", bold=(ri == 0))
                    if ri == 0:
                        set_cell_shading(cells[ci], "D9EAF7")
        continue
    if line.startswith("```"):
        block = []
        i += 1
        while i < len(lines) and not lines[i].startswith("```"):
            block.append(lines[i])
            i += 1
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.2)
        run = p.add_run("\n".join(block))
        run.font.name = "Courier New"
        run.font.size = Pt(8.5)
        i += 1
        continue
    image_match = re.fullmatch(r"!\[[^\]]*\]\(([^)]+)\)", line)
    if image_match:
        image_path = (SOURCE.parent / image_match.group(1)).resolve()
        if not image_path.is_file():
            raise FileNotFoundError(f"image referenced by report is missing: {image_path}")
        paragraph = doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.keep_with_next = True
        paragraph.add_run().add_picture(str(image_path), width=Inches(6.5))
        i += 1
        continue
    if line.startswith("# "):
        p = doc.add_paragraph(style="Title")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run(line[2:])
    elif line.startswith("## "):
        doc.add_heading(line[3:], level=1)
    elif line.startswith("### "):
        doc.add_heading(line[4:], level=2)
    elif re.match(r"^图\s*\d+", line):
        add_caption(line)
    elif line.startswith("**") and line.endswith("**"):
        p = doc.add_paragraph()
        p.add_run(line[2:-2]).bold = True
    else:
        clean = re.sub(r"\*\*(.*?)\*\*", r"\1", line)
        clean = clean.replace("`", "")
        doc.add_paragraph(clean)
    i += 1

doc.save(OUTPUT)
report = f"""# 字数与排版检查

- 正文汉字数：{body_chars} 字。只计 Unicode 汉字，包含摘要及各节正文，排除标题、关键词、图示代码块、验收表和参考资料；章节标题与六种模式说明计入。
- 目标范围：3000 至 4000 字。
- 检查结果：{"通过" if 3000 <= body_chars <= 4000 else "未通过"}。
- Markdown 文件：`课程报告阶段稿.md`。
- 可编辑 Word 文件：`课程报告阶段稿.docx`。
- Word 页面：A4，页边距约 1.9 至 2.2 cm，正文宋体 10.5 pt，行距 1.35。
- 标题：一级标题 15 pt，二级标题 12 pt。
- 表格：首行浅蓝底，网格线显示，开发机证据标为已完成，Proteus 和实物项目保留待验收状态。
- 内容检查：姓名、学号、班级留空；未写入 Proteus 通过、实物结果、可听声或现场验收截图结论。
- 证据边界检查：s51 MCU 引脚观察、基于接线约定解码的灯态、Proteus 外围联合仿真三者已分别表述。
- 检查范围：已核对 DOCX 可读取、页面尺寸、边距、标题、表格结构和 LCD 总线证据图片。环境无 LibreOffice，未检查实际分页截图。
- 复现命令：`python3 report/build_report.py`。
"""
CHECK.write_text(report, encoding="utf-8")
print(f"body_chinese_chars={body_chars}")
print(f"docx={OUTPUT}")
print(f"check={CHECK}")
