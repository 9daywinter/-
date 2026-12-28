"""Synthetic Office files, no personal data and no third-party packages."""
import io
import zipfile
from xml.sax.saxutils import escape

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
HEAD = ["节次"] + ["星期" + d for d in "一二三四五六日"]


def rows_example():
    return [
        HEAD,
        ["第1节", "高等数学\n1-16周 周老师 第1节-第2节 教二203",
         "电子信息工程专业导论\n2-16周(双周) 李老师 第1-2节 电子楼402",
         "", "程序设计基础实验\n1-16周 陈老师 第1节-第3节 计算中心405", "", "", ""],
        ["第2节", "", "", "", "", "大学英语\n1-15周(单周) 刘老师 第2节-第3节 教三101", "", ""],
        ["第3节", "", "中国近现代史纲要\n1-16周 张老师 第3节-第4节 教一205", "", "", "", "工程制图\n1-16周 许老师 第3节 工训楼", ""],
        ["第4节", "", "", "大学物理\n1-16周 李老师 第4节-第5节 实验楼105", "", "", "", ""],
        ["第5节", "", "", "", "线性代数\n1-16周 王老师 第5节 教三202", "", "", ""],
        ["第7节", "", "", "", "", "大学体育\n1-16周 吴老师 第7节-第8节 体育馆", "", ""],
    ]


def docx(rows, merge=None, second=None):
    def table(grid, merged):
        out = []
        for ri, row in enumerate(grid):
            cells = []
            for ci, value in enumerate(row):
                if merged and ri == merged[0] and merged[1] < ci <= merged[2]:
                    continue
                span = f'<w:tcPr><w:gridSpan w:val="{merged[2]-merged[1]+1}"/></w:tcPr>' if merged and (ri,ci)==merged[:2] else ""
                text = "<w:br/>".join(f'<w:t xml:space="preserve">{escape(str(line))}</w:t>' for line in str(value).splitlines())
                cells.append(f'<w:tc>{span}<w:p><w:r>{text}</w:r></w:p></w:tc>')
            out.append("<w:tr>" + "".join(cells) + "</w:tr>")
        return "<w:tbl><w:tblGrid>" + "<w:gridCol w:w=\"1440\"/>"*8 + "</w:tblGrid>" + "".join(out) + "</w:tbl>"
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{R}/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{table(rows, merge)}{table(second, None) if second else ""}<w:sectPr/></w:body></w:document>')
    return b.getvalue()


def xlsx(rows, other=None, merge=None, shared=True, uncached=False):
    sheets = [other, rows] if other is not None else [rows]
    shared_values=[]
    def sheet_xml(grid, use_merge, use_formula):
        out=[]
        for ri, row in enumerate(grid, 1):
            cells=[]
            for ci, value in enumerate(row):
                if not value:
                    continue
                ref=chr(ord("A")+ci)+str(ri)
                if use_formula and ref=="B2":
                    cells.append(f'<c r="{ref}"><f>1+1</f></c>')
                elif shared:
                    idx=len(shared_values)
                    shared_values.append(str(value))
                    cells.append(f'<c r="{ref}" t="s"><v>{idx}</v></c>')
                else:
                    cells.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>')
            out.append(f'<row r="{ri}">' + "".join(cells) + "</row>")
        merge_xml=f'<mergeCells count="1"><mergeCell ref="{use_merge}"/></mergeCells>' if use_merge else ""
        return f'<worksheet xmlns="{X}"><sheetData>{"".join(out)}</sheetData>{merge_xml}</worksheet>'
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
        types='<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        types+="".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,len(sheets)+1))
        if shared: types+='<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
        z.writestr("[Content_Types].xml", f'<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>{types}</Types>')
        z.writestr("_rels/.rels",f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{R}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        names="".join(f'<sheet name="{"说明" if len(sheets)>1 and i==1 else "学期课表"}" sheetId="{i}" r:id="rId{i}"/>' for i in range(1,len(sheets)+1))
        z.writestr("xl/workbook.xml",f'<workbook xmlns="{X}" xmlns:r="{R}"><bookViews><workbookView activeTab="{len(sheets)-1}"/></bookViews><sheets>{names}</sheets></workbook>')
        rels="".join(f'<Relationship Id="rId{i}" Type="{R}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,len(sheets)+1))
        if shared: rels+=f'<Relationship Id="rId{len(sheets)+1}" Type="{R}/sharedStrings" Target="sharedStrings.xml"/>'
        z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{REL}">{rels}</Relationships>')
        for i, grid in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml(grid, merge if i==len(sheets) else None, uncached if i==len(sheets) else False))
        if shared: z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{X}">' + "".join(f'<si><t xml:space="preserve">{escape(v)}</t></si>' for v in shared_values) + "</sst>")
    return b.getvalue()
