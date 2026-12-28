"""Run the real Windows Tk UI with synthetic Office files and controlled dialogs.

Usage: python tests/gui_smoke.py [optional-output-directory]
Pillow is optional for screenshot capture; the importer itself needs no packages.
Does not read or overwrite a user's existing clipboard: tests the native clipboard
only when it was initially empty, otherwise verifies the copy callback's JSON.
"""
import ctypes
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fixtures import HEAD, rows_example, docx, xlsx
from timetable_gui import TimetableApp, tk


def screenshot(root, dest):
    try:
        from PIL import ImageGrab
    except ImportError:
        print("截图跳过：测试环境没有 Pillow（不影响工具）")
        return
    if os.name != "nt":
        print("截图仅在 Windows 桌面进行")
        return
    root.update_idletasks()
    root.lift()
    root.update()
    time.sleep(.2)
    x,y=root.winfo_rootx(),root.winfo_rooty()
    w,h=root.winfo_width(),root.winfo_height()
    assert x>=0 and y>=0 and w>700 and h>500
    img=ImageGrab.grab(bbox=(x,y,x+w,y+h))
    img.save(dest)


def run(dest):
    dest.mkdir(parents=True,exist_ok=True)
    if os.name=="nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root=tk.Tk()
    width=min(1160,root.winfo_screenwidth()-40)
    height=min(790,root.winfo_screenheight()-90)
    root.geometry(f"{width}x{height}+20+25")
    root.attributes("-topmost",True)
    captured=[]
    native_empty=(os.name=="nt" and ctypes.windll.user32.CountClipboardFormats()==0)
    app=TimetableApp(root,clipboard_writer=None if native_empty else captured.append)
    root.geometry(f"{width}x{height}+20+25")
    root.update()
    with tempfile.TemporaryDirectory(prefix="timetable-ui-") as folder:
        f=Path(folder)
        word=f/"合成教务课表.docx"
        excel=f/"合成教务课表.xlsx"
        malformed=f/"带异常的合成课表.xlsx"
        word.write_bytes(docx(rows_example()))
        excel.write_bytes(xlsx(rows_example()))
        bad=[list(r) for r in rows_example()]
        bad[1][1]="高等数学\n1-40周 周老师 第1节-第2节 教二203"
        bad[2][3]="未识别课程名称\n缺少节次信息"
        malformed.write_bytes(xlsx(bad))
        for path in (word,excel):
            with patch("timetable_gui.filedialog.askopenfilename",return_value=str(path)):
                app.choose_file()
                root.update()
                assert app.report.exportable and len(app.course_tree.get_children())==9,app.report.issues
                assert app.copy_button.instate(["!disabled"]) and app.export_button.instate(["!disabled"])
                print("PASS 真实 Tk 选择/解析/七日预览",path.suffix)
        screenshot(root,dest/"01-week.png")
        long = next(c for c in app.report.courses if c["name"]=="电子信息工程专业导论")
        app._focus_course(long)
        root.update()
        assert "2、4、6、8、10、12、14、16周" in app.course_detail.get("1.0","end")
        screenshot(root,dest/"02-courses.png")
        app.week.set("第 1 周")
        app.week_combo.event_generate("<<ComboboxSelected>>")
        root.update()
        visible=[app.course_tree.item(i,"values")[2] for i in app.course_tree.get_children()]
        assert "电子信息工程专业导论" not in visible and "大学英语" in visible
        app.week.set("第 2 周")
        app.week_combo.event_generate("<<ComboboxSelected>>")
        root.update()
        visible=[app.course_tree.item(i,"values")[2] for i in app.course_tree.get_children()]
        assert "电子信息工程专业导论" in visible and "大学英语" not in visible
        print("PASS 真实 Tk 单双周筛选")
        app.week.set("全部周次")
        app.render()
        with patch("timetable_gui.messagebox.askokcancel",return_value=False):
            app.copy_button.invoke()
            assert not captured
        try:
            with patch("timetable_gui.messagebox.askokcancel",return_value=True):
                app.copy_button.invoke()
                root.update()
            text=root.clipboard_get() if native_empty else captured[-1]
            assert json.loads(text)==json.loads(app.report.json_text())
            print("PASS 真实 Tk 复制："+("Windows 空剪贴板原生读回" if native_empty else "复制按钮回调与真实JSON一致（保留用户已有剪贴板）"))
        finally:
            if native_empty:
                # Only clear the synthetic content if nobody has since changed it.
                try:
                    if root.clipboard_get()==text:
                        root.clipboard_clear()
                except Exception:
                    pass
        out=f/"timetable.json"
        with patch("timetable_gui.filedialog.asksaveasfilename",return_value=str(out)):
            with patch("timetable_gui.messagebox.askokcancel",return_value=False):
                app.export_button.invoke()
                assert not out.exists()
            with patch("timetable_gui.messagebox.askokcancel",return_value=True):
                app.export_button.invoke()
                assert json.loads(out.read_text(encoding="utf-8"))==json.loads(text)
                out.write_text("KEEP ORIGINAL",encoding="utf-8")
                with patch("timetable_gui.messagebox.askyesno",return_value=False):
                    app.export_button.invoke()
                    assert out.read_text(encoding="utf-8")=="KEEP ORIGINAL"
                with patch("timetable_gui.messagebox.askyesno",return_value=True):
                    app.export_button.invoke()
                    assert json.loads(out.read_text(encoding="utf-8"))==json.loads(text)
        (dest/"synthetic-timetable.json").write_bytes(out.read_bytes())
        print("PASS 真实 Tk 导出 / 取消覆盖 / 确认覆盖")
        app.total.set("19")
        root.update()
        assert app.copy_button.instate(["disabled"]) and app.export_button.instate(["disabled"])
        app.total.set("20")
        with patch("timetable_gui.filedialog.askopenfilename",return_value=str(malformed)):
            app.choose_file()
            root.update()
        assert not app.report.exportable and app.report.errors
        assert app.copy_button.instate(["disabled"]) and app.export_button.instate(["disabled"])
        app.issue_tree.selection_set(app.issue_tree.get_children()[0])
        root.update()
        screenshot(root,dest/"03-blocked.png")
        print("PASS 真实 Tk 总周数变更使旧结果失效 / 明确显示异常并阻止导出")
    root.destroy()


if __name__=="__main__":
    target=Path(sys.argv[1]) if len(sys.argv)>1 else Path(tempfile.mkdtemp(prefix="timetable-proof-"))
    run(target)
    print("证据目录：",target)
