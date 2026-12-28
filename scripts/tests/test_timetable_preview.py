import json
import tempfile
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SCRIPTS))
from fixtures import HEAD, rows_example, docx, xlsx
from timetable_preview import inspect_bytes, inspect_file, weeks_text, save_json
from import_timetable import parse_timetable_file, clean_course, _xlsx_grid


class PreviewTests(unittest.TestCase):
    def test_word_and_excel_shared_inline_parity_same_contract(self):
        results=[inspect_bytes(v,20) for v in (docx(rows_example()),xlsx(rows_example()),xlsx(rows_example(),shared=False))]
        for r in results:
            self.assertTrue(r.exportable, r.issues)
            self.assertEqual(len(r.courses),9)
            raw=json.loads(r.json_text())
            self.assertEqual((raw["app"],raw["kind"],raw["total_weeks"]),("pintime","timetable",20))
            math=next(c for c in raw["courses"] if c["name"]=="高等数学")
            self.assertEqual(math["teacher"],"周老师")
            electronics=next(c for c in raw["courses"] if c["name"]=="电子信息工程专业导论")
            self.assertEqual(electronics["weeks"],list(range(2,17,2)))
            self.assertEqual((electronics["start_slot"],electronics["end_slot"]),(1,2))
        self.assertEqual(results[0].courses,results[1].courses)
        self.assertEqual(results[0].courses,results[2].courses)

    def test_active_sheet_and_warning(self):
        r=inspect_bytes(xlsx(rows_example(),other=[["说明，不是课表"]]),20)
        self.assertTrue(r.exportable)
        self.assertIn("学期课表",r.source)
        self.assertTrue(any("活动" in i.detail for i in r.warnings))

    def test_unknown_detail_and_bounds_block_full_export(self):
        for broken in ("1-31周 李老师 第1节 教室","1-16周 李老师 第1节-第15节 教室","1-16周 李老师 第2节 教室","无详情","1-16周（每周） 李老师 第1节 教室","1-16周 李老师 第1节-2 教室"):
            with self.subTest(broken=broken):
                r=inspect_bytes(docx([HEAD,["第1节","测试课\n"+broken,"正常课\n1-3周 王老师 第1节 地点","","","","",""]]),20)
                self.assertFalse(r.exportable,r.issues)
                self.assertEqual(len(r.courses),1)
                self.assertRaises(ValueError,r.json_text)

    def test_unknown_or_unmapped_sections_warn_not_guess(self):
        r=inspect_bytes(docx([HEAD,["第1节","正常课\n1-3周 老师 第1节 地点","","","","","",""],["未排具体节次","待确认讲座","","","","","",""]]),20)
        self.assertTrue(r.exportable)
        self.assertEqual(len(r.courses),1)
        self.assertTrue(any("未导入" in i.detail and "待确认讲座" in i.detail for i in r.warnings))

    def test_missing_teacher_and_missing_day_warn(self):
        r=inspect_bytes(docx([["节次","星期一","星期二"],["第1节","测试课\n1-3周 第1节",""]]),20)
        self.assertTrue(r.exportable,r.issues)
        self.assertEqual(r.courses[0]["teacher"],"")
        self.assertTrue(any("星期表头"==i.where for i in r.warnings))
        self.assertTrue(any("缺少教师" in i.detail for i in r.warnings))

    def test_merge_and_multiple_tables_are_blocked(self):
        rows=[HEAD,["第1节","课程\n1周 王老师 第1节 地点","","","","","",""]]
        for v in (docx(rows,merge=(1,1,2)),xlsx(rows,merge="B2:C2"),docx(rows,second=rows)):
            r=inspect_bytes(v,20)
            self.assertFalse(r.exportable,r.issues)
            self.assertTrue(r.errors)

    def test_uncached_formula_is_blocked(self):
        r=inspect_bytes(xlsx(rows_example(),uncached=True),20)
        self.assertFalse(r.exportable)
        self.assertTrue(any("缓存" in i.detail for i in r.errors))

    def test_duplicate_and_conflict_are_visible(self):
        rows=[HEAD,["第1节","甲\n1-5周 王老师 第1节-第2节 A\n甲\n1-5周 王老师 第1节-第2节 A\n乙\n3-6周 刘老师 第1节 B","","","","","",""]]
        r=inspect_bytes(docx(rows),20)
        self.assertTrue(r.exportable,r.issues)
        self.assertEqual(len(r.courses),2)
        self.assertTrue(any("重复" in i.detail for i in r.warnings))
        self.assertTrue(any("重叠" in i.detail for i in r.warnings))

    def test_no_silent_name_truncation(self):
        r=inspect_bytes(docx([HEAD,["第1节","课"*61+"\n1周 老师 第1节 地点","","","","","",""]]),20)
        self.assertFalse(r.exportable)
        self.assertTrue(any("不会截断" in i.detail for i in r.errors))

    def test_exact_weeks_and_file_limit(self):
        self.assertEqual(weeks_text([1,3,4,5,8,10]),"1、3-5、8、10周")
        for invalid in (0,31,False,"20"):
            self.assertRaises(ValueError,inspect_bytes,docx(rows_example()),invalid)
        self.assertRaises(ValueError,inspect_bytes,b"not office",20)

    def test_cli_compatibility_and_safe_export(self):
        rows=[HEAD,["第1节","合成课程\n1-5周 李老师 第1节-第2节 地点","","","","","",""]]
        for maker,ext in [(docx,".docx"),(xlsx,".xlsx")]:
            with self.subTest(ext=ext),tempfile.TemporaryDirectory() as temp:
                source=Path(temp)/("课程"+ext)
                source.write_bytes(maker(rows))
                preview=inspect_file(source,20)
                self.assertTrue(preview.exportable)
                out=Path(temp)/"timetable.json"
                save_json(out,preview.json_text())
                before=out.read_bytes()
                self.assertRaises(FileExistsError,save_json,out,"新内容")
                self.assertEqual(out.read_bytes(),before)
                save_json(out,preview.json_text(),overwrite=True)
                self.assertEqual(out.read_bytes(),before)
                completed=subprocess.run([sys.executable,str(SCRIPTS/"import_timetable.py"),str(source),"20"],capture_output=True,timeout=15,encoding="utf-8")
                self.assertEqual(completed.returncode,0,completed.stderr)
                self.assertEqual(json.loads(out.read_text(encoding="utf-8")),json.loads(preview.json_text()))

if __name__=="__main__":
    unittest.main()
