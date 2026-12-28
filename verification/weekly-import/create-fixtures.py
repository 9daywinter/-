"""Generate artificial test files; no real timetable or personal data is used."""
from pathlib import Path
from sys import argv
import json
from docx import Document
from openpyxl import Workbook
out = Path(argv[1])
out.mkdir(parents=True, exist_ok=True)
heading = ("节次", "星期一")
data = ("第1节", "试验课\n1,3,5周 示例教师 第1节-第2节 A101")
doc = Document()
t = doc.add_table(rows=2, cols=2)
for i, row in enumerate((heading, data)):
    for j, value in enumerate(row):
        t.cell(i, j).text = value
doc.save(out/"synthetic.docx")
wb = Workbook()
s = wb.active
s.append(heading); s.append(data); wb.save(out/"synthetic.xlsx")
(out/"synthetic.json").write_text(json.dumps({
    "app":"pintime","kind":"timetable","total_weeks":20,
    "courses":[{"name":"试验课","teacher":"示例教师","location":"A101","weeks":[1,3,5],"day_of_week":1,"start_slot":1,"end_slot":2}]
}, ensure_ascii=False),encoding="utf-8-sig")
# 比较 Excel 两种常见字符串存储方式，以及“能解压但不是课表”的情况。
import xlsxwriter
with xlsxwriter.Workbook(out/"shared-strings.xlsx") as xw:
    sheet = xw.add_worksheet()
    sheet.write_row(0,0,heading); sheet.write_row(1,0,data)
blank = Workbook(); blank.active.append(("说明", "不是课程表")); blank.save(out/"not-timetable.xlsx")
