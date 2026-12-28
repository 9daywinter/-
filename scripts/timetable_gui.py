# -*- coding: utf-8 -*-
"""Windows/local Tkinter timetable importer. No network, no AI, no phone access."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import zipfile
from xml.etree.ElementTree import ParseError

from timetable_preview import DAYS, inspect_file, weeks_text, save_json
from import_timetable import SLOT_COUNT

PAPER = "#F6F5F1"
WHITE = "#FFFFFF"
INK = "#1F2926"
MUTED = "#53645F"
TEAL = "#225B57"
LINE = "#DCE5DD"
WARN = "#875026"
ERROR = "#932F2F"
PALETTE = ["#E3E9F1", "#DCEBE3", "#F1E4D4", "#F0E3E8", "#DDECEB", "#E6EADB"]


class TimetableApp:
    def __init__(self, root, clipboard_writer=None):
        self.root = root
        self.clipboard_writer = clipboard_writer or self._clipboard_write
        self.report = None
        self.snapshot = None
        self.course_by_item = {}
        root.title("九日冬のschedule · 课表导入助手")
        root.geometry("1160x790")
        root.minsize(800, 620)
        root.configure(bg=PAPER)
        self.path = tk.StringVar()
        self.path_display = tk.StringVar()
        self.total = tk.StringVar(value="20")
        self.week = tk.StringVar(value="全部周次")
        self.status = tk.StringVar(value="请先选择教务系统导出的 .docx / .xlsx 课表。")
        self.count = tk.StringVar(value="尚未解析")
        self._configure_style()
        self._build()
        self.path.trace_add("write", self._invalidate)
        self.total.trace_add("write", self._invalidate)
        self._empty_preview()
        self.path_display.set("尚未选择文件")

    def _configure_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.font = ("Microsoft YaHei UI", 10)
        self.root.option_add("*Font", self.font)
        style.configure(".", background=PAPER, foreground=INK, font=self.font)
        style.configure("TFrame", background=PAPER)
        style.configure("Surface.TFrame", background=WHITE)
        style.configure("TLabel", background=PAPER, foreground=INK)
        style.configure("Muted.TLabel", background=PAPER, foreground=MUTED)
        style.configure("Title.TLabel", background=PAPER, foreground=INK, font=("Microsoft YaHei UI", 19, "bold"))
        style.configure("Primary.TButton", background=TEAL, foreground=WHITE, padding=(16, 10), borderwidth=0)
        style.map("Primary.TButton", background=[("active", "#194744"), ("disabled", "#B4C2B9")],
                  foreground=[("disabled", "#F6F5F1")])
        style.configure("TButton", background=WHITE, foreground=TEAL, padding=(13, 8), bordercolor=LINE)
        style.map("TButton", background=[("active", "#E8F0EA")], foreground=[("disabled", "#829188")])
        style.configure("TEntry", fieldbackground=WHITE, bordercolor=LINE, padding=7)
        style.configure("TSpinbox", fieldbackground=WHITE, bordercolor=LINE, padding=6)
        style.configure("TCombobox", fieldbackground=WHITE, bordercolor=LINE, padding=5)
        style.configure("TNotebook", background=PAPER, borderwidth=0)
        style.configure("TNotebook.Tab", background="#E8F0EA", foreground=MUTED, padding=(16, 8))
        style.map("TNotebook.Tab", background=[("selected", WHITE)], foreground=[("selected", TEAL)])
        style.configure("Treeview", background=WHITE, fieldbackground=WHITE, rowheight=31, bordercolor=LINE)
        style.configure("Treeview.Heading", background="#E8F0EA", foreground=TEAL, font=("Microsoft YaHei UI", 10, "bold"))
        style.map("Treeview", background=[("selected", "#DCEBE3")], foreground=[("selected", INK)])

    def _build(self):
        outer = ttk.Frame(self.root, padding=(18, 13))
        outer.pack(fill="both", expand=True)
        title = ttk.Frame(outer)
        title.grid(row=0, column=0, sticky="ew")
        ttk.Label(title, text="课表导入助手", style="Title.TLabel", font=("Microsoft YaHei UI", 17, "bold")).pack(side="left")
        ttk.Label(title, text="本地解析  /  不联网  /  原 App 兼容", style="Muted.TLabel").pack(side="right", pady=8)
        ttk.Label(outer, text="1  选择文件和总周数     2  核对七日课表及异常     3  保存或复制 JSON",
                  style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(1, 8))
        controls = ttk.Frame(outer)
        controls.grid(row=2, column=0, sticky="ew")
        ttk.Button(controls, text="选择课表…", command=self.choose_file).grid(row=0, column=0, padx=(0, 8))
        ttk.Entry(controls, textvariable=self.path_display, state="readonly").grid(row=0, column=1, sticky="ew", padx=(0, 14))
        ttk.Label(controls, text="总周数").grid(row=0, column=2, padx=(0, 5))
        ttk.Spinbox(controls, textvariable=self.total, from_=1, to=30, width=5).grid(row=0, column=3, padx=(0, 10))
        self.preview_button = ttk.Button(controls, text="解析并预览", style="Primary.TButton", command=self.preview)
        self.preview_button.grid(row=0, column=4)
        controls.columnconfigure(1, weight=1)
        hint = ttk.Frame(outer)
        hint.grid(row=3, column=0, sticky="ew", pady=(8, 6))
        ttk.Label(hint, textvariable=self.count, font=("Microsoft YaHei UI", 11, "bold")).pack(side="left")
        self.week_combo = ttk.Combobox(hint, textvariable=self.week, values=["全部周次"], state="readonly", width=12)
        self.week_combo.pack(side="right")
        ttk.Label(hint, text="显示：", style="Muted.TLabel").pack(side="right", padx=(10, 5))
        self.week_combo.bind("<<ComboboxSelected>>", self.render)
        # Tabs: visual week grid, exact course list, diagnostics.
        self.tabs = ttk.Notebook(outer)
        self.tabs.grid(row=4, column=0, sticky="nsew")
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(4, weight=1)
        grid_tab = ttk.Frame(self.tabs, style="Surface.TFrame")
        list_tab = ttk.Frame(self.tabs, style="Surface.TFrame")
        issue_tab = ttk.Frame(self.tabs, style="Surface.TFrame")
        self.tabs.add(grid_tab, text="七日课表")
        self.tabs.add(list_tab, text="课程明细")
        self.tabs.add(issue_tab, text="异常与提醒")
        self.canvas = tk.Canvas(grid_tab, bg=WHITE, highlightthickness=0)
        yscroll = ttk.Scrollbar(grid_tab, orient="vertical", command=self.canvas.yview)
        xscroll = ttk.Scrollbar(grid_tab, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        grid_tab.rowconfigure(0, weight=1)
        grid_tab.columnconfigure(0, weight=1)
        self.grid_frame = tk.Frame(self.canvas, bg=LINE)
        self.grid_window = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda _e: self.canvas.itemconfigure(self.grid_window, width=max(self.canvas.winfo_width(), 1030)))
        self.root.bind("<MouseWheel>", self._scroll_week)
        self.course_tree = self._tree(list_tab,
            (("day","星期",64),("slot","节次",85),("name","课程",230),("weeks","周次",220),("place","地点",180),("teacher","教师",150)))
        self.course_detail = tk.Text(list_tab, height=3, wrap="word", bg=PAPER, fg=INK,
                                     relief="flat", padx=12, pady=8, font=self.font)
        self.course_detail.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.course_detail.configure(state="disabled")
        self.course_tree.bind("<<TreeviewSelect>>", self._show_course)
        self.issue_tree = self._tree(issue_tab,
            (("level","级别",70),("source","位置",200),("detail","问题与处理",750)))
        self.issue_tree.tag_configure("错误", foreground=ERROR)
        self.issue_tree.tag_configure("提醒", foreground=WARN)
        self.issue_detail = tk.Text(issue_tab, height=4, wrap="word", bg="#F6F5F1", fg=INK,
                                    relief="flat", padx=12, pady=8, font=self.font)
        self.issue_detail.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        self.issue_detail.configure(state="disabled")
        self.issue_tree.bind("<<TreeviewSelect>>", self._show_issue)
        bottom = ttk.Frame(outer)
        bottom.grid(row=5, column=0, sticky="ew", pady=(9, 0))
        self.status_label = ttk.Label(bottom, textvariable=self.status, style="Muted.TLabel", wraplength=650)
        self.status_label.pack(side="left", fill="x", expand=True)
        self.copy_button = ttk.Button(bottom, text="复制 JSON", command=self.copy_json, state="disabled")
        self.copy_button.pack(side="right", padx=(8, 0))
        self.export_button = ttk.Button(bottom, text="保存 timetable.json", style="Primary.TButton", command=self.export_json, state="disabled")
        self.export_button.pack(side="right")
        ttk.Label(outer, text="手机使用：主页 → 课表管理 → 从文件导入课表 → 粘贴全文。导入仅替换课程；总周数务必与手机一致。",
                  style="Muted.TLabel", wraplength=1080).grid(row=6, column=0, sticky="w", pady=(7, 0))

    def _tree(self, tab, columns):
        ids = [x[0] for x in columns]
        tree = ttk.Treeview(tab, columns=ids, show="headings", selectmode="browse")
        for key, label, width in columns:
            tree.heading(key, text=label)
            tree.column(key, anchor="w", width=width, minwidth=55, stretch=True)
        vertical = ttk.Scrollbar(tab, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(tab, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        tab.rowconfigure(0, weight=1)
        tab.columnconfigure(0, weight=1)
        return tree

    def _scroll_week(self, event):
        if self.tabs.index("current") == 0:
            self.canvas.yview_scroll(-int(event.delta / 120), "units")
            return "break"

    def _show_course(self, _event=None):
        selection = self.course_tree.selection()
        text = ""
        if selection:
            row = self.course_tree.item(selection[0], "values")
            course = self.course_by_item.get(selection[0])
            full_weeks = weeks_text(course["weeks"]) if course else row[3]
            text = f"{row[2]} · {row[0]} {row[1]}\n周次：{full_weeks}    地点：{row[4]}    教师：{row[5]}"
        self.course_detail.configure(state="normal")
        self.course_detail.delete("1.0", "end")
        self.course_detail.insert("end", text)
        self.course_detail.configure(state="disabled")

    def _show_issue(self, _event=None):
        selection = self.issue_tree.selection()
        text = ""
        if selection:
            values = self.issue_tree.item(selection[0], "values")
            text = f"{values[0]} · {values[1]}\n{values[2]}"
        self.issue_detail.configure(state="normal")
        self.issue_detail.delete("1.0", "end")
        self.issue_detail.insert("end", text)
        self.issue_detail.configure(state="disabled")

    def choose_file(self):
        value = filedialog.askopenfilename(parent=self.root, title="选择原始课表",
            filetypes=[("教务课表", "*.docx *.xlsx"), ("Word", "*.docx"), ("Excel", "*.xlsx")])
        if value:
            self.path.set(value)
            self.preview()

    def _invalidate(self, *_args):
        self.report = None
        self.snapshot = None
        self.path_display.set(Path(self.path.get()).name if self.path.get() else "尚未选择文件")
        self.count.set("尚未解析")
        self.status.set("文件或总周数已改变，请重新解析。")
        self.export_button.configure(state="disabled")
        self.copy_button.configure(state="disabled")
        self._empty_preview()

    def _empty_preview(self):
        for item in self.grid_frame.winfo_children():
            item.destroy()
        for tree in (self.course_tree, self.issue_tree):
            tree.delete(*tree.get_children())
        self._show_issue()
        self._show_course()
        self.tabs.tab(1, text="课程明细")
        self.tabs.tab(2, text="异常与提醒")
        self.week_combo.configure(values=["全部周次"])
        self.week.set("全部周次")
        tk.Label(self.grid_frame, text="选择文件后，点击「解析并预览」即可看到课表。\n\n这里不会修改原文件或手机数据。",
                 bg=WHITE, fg=MUTED, font=("Microsoft YaHei UI", 13), padx=40, pady=60, justify="center").pack(fill="both", expand=True)

    def preview(self):
        self._invalidate()
        try:
            path = Path(self.path.get())
            if not self.path.get() or not path.is_file():
                raise ValueError("请选择存在的 .docx / .xlsx 文件")
            if not self.total.get().strip().isdigit():
                raise ValueError("总周数必须为 1–30 的整数")
            total = int(self.total.get())
            before = path.stat()
            self.report = inspect_file(path, total)
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                self.report = None
                raise ValueError("解析期间文件被修改，请保存原文件后重试")
            self.snapshot = (after.st_size, after.st_mtime_ns)
        except (ValueError, OSError, KeyError, zipfile.BadZipFile, ParseError, OverflowError) as exc:
            self.status.set(f"解析失败：{exc}")
            self.count.set("解析失败")
            messagebox.showerror("无法解析文件", str(exc), parent=self.root)
            return
        report = self.report
        self.count.set(f"{report.source}  ·  {len(report.courses)} 条课程记录  ·  {len(report.errors)} 错误  /  {len(report.warnings)} 提醒")
        self.week_combo.configure(values=["全部周次"] + [f"第 {w} 周" for w in range(1, total + 1)])
        self.week.set("全部周次")
        for i in report.issues:
            self.issue_tree.insert("", "end", values=(i.level, i.where, i.detail), tags=(i.level,))
        self.tabs.tab(1, text=f"课程明细（{len(report.courses)}）")
        self.tabs.tab(2, text=f"异常与提醒（{len(report.issues)}）")
        self.render()
        if report.exportable:
            self.export_button.configure(state="normal")
            self.copy_button.configure(state="normal")
            self.status.set("请核对课程和提醒。确认后才会保存或复制 JSON。" if report.warnings else "解析成功，核对课表后即可保存或复制。")
            self.tabs.select(0)
        else:
            self.status.set("存在未识别或越界数据，已禁止导出。修正原文件后重新解析。")
            self.tabs.select(2)

    def _filtered(self):
        if not self.report:
            return []
        text = self.week.get()
        if text == "全部周次":
            return self.report.courses
        week = int(text.split()[1])
        return [c for c in self.report.courses if week in c["weeks"]]

    def render(self, _event=None):
        if not self.report:
            return
        for item in self.grid_frame.winfo_children():
            item.destroy()
        self.course_tree.delete(*self.course_tree.get_children())
        courses = self._filtered()
        self._show_course()
        self.course_by_item = {}
        for c in courses:
            item = self.course_tree.insert("", "end", values=(
                "周" + DAYS[c["day_of_week"]-1], self._slots(c), c["name"], self._grid_weeks(c["weeks"]),
                c["location"] or "未提供", c["teacher"] or "未提供"))
            self.course_by_item[item] = c
        if self.course_tree.get_children():
            self.course_tree.selection_set(self.course_tree.get_children()[0])
            self._show_course()
        for col, name in enumerate(["节次"] + ["周" + d for d in DAYS]):
            tk.Label(self.grid_frame, text=name, bg=TEAL, fg=WHITE, font=("Microsoft YaHei UI", 11, "bold"),
                     padx=4, pady=9).grid(row=0, column=col, sticky="nsew", padx=(0, 1), pady=(0, 1))
            self.grid_frame.columnconfigure(col, weight=0 if col == 0 else 1, minsize=64 if col == 0 else 138)
        for slot in range(1, SLOT_COUNT + 1):
            tk.Label(self.grid_frame, text=f"第 {slot} 节", bg="#EEF1EC", fg=MUTED, pady=9).grid(
                row=slot, column=0, sticky="nsew", padx=(0, 1), pady=(0, 1))
            for day in range(1, 8):
                active = [c for c in courses if c["day_of_week"] == day and c["start_slot"] <= slot <= c["end_slot"]]
                cell = tk.Frame(self.grid_frame, bg=WHITE if day < 6 else "#F9F9F6", padx=3, pady=3)
                cell.grid(row=slot, column=day, sticky="nsew", padx=(0, 1), pady=(0, 1))
                if not active:
                    tk.Label(cell, text=" ", bg=cell["bg"], fg=MUTED).pack(fill="both", expand=True)
                for c in active:
                    color = PALETTE[sum(ord(ch) for ch in c["name"]) % len(PALETTE)]
                    box = tk.Frame(cell, bg=color, padx=5, pady=2, cursor="hand2")
                    box.pack(fill="x", pady=(0, 2))
                    is_start = slot == c["start_slot"]
                    name = c["name"] if is_start else "↓ " + (c["name"][:7] + "…" if len(c["name"]) > 7 else c["name"])
                    label = tk.Label(box, text=name, bg=color, fg=INK, justify="left", cursor="hand2",
                                     anchor="w", wraplength=132, font=("Microsoft YaHei UI", 9, "bold" if is_start else "normal"))
                    label.pack(fill="x")
                    for widget in (box, label):
                        widget.bind("<Button-1>", lambda _e, course=c: self._focus_course(course))
                    if is_start:
                        extra = self._slots(c) + " · " + self._grid_weeks(c["weeks"])
                        detail = tk.Label(box, text=extra, bg=color, fg=MUTED, justify="left", anchor="w", wraplength=132,
                                          font=("Microsoft YaHei UI", 8), cursor="hand2")
                        detail.pack(fill="x")
                        detail.bind("<Button-1>", lambda _e, course=c: self._focus_course(course))
        self.canvas.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.canvas.yview_moveto(0)
        self.canvas.xview_moveto(0)

    def _focus_course(self, course):
        for item, record in self.course_by_item.items():
            if record is course:
                self.tabs.select(1)
                self.course_tree.selection_set(item)
                self.course_tree.see(item)
                self._show_course()
                return

    def _grid_weeks(self, weeks):
        # The full, exact list is always available in the details tab.
        values = sorted(set(weeks))
        if len(values) > 2 and all(b-a == 2 for a,b in zip(values, values[1:])):
            return f"{values[0]}-{values[-1]}{'单' if values[0]%2 else '双'}周"
        exact = weeks_text(values)
        return exact if len(exact) < 19 else f"{len(values)} 个教学周（见明细）"

    def _slots(self, c):
        return f"{c['start_slot']} 节" if c["start_slot"] == c["end_slot"] else f"{c['start_slot']}–{c['end_slot']} 节"

    def _confirmed_payload(self):
        if not self.report or not self.report.exportable:
            return None
        try:
            st = Path(self.path.get()).stat()
            if self.snapshot != (st.st_size, st.st_mtime_ns):
                self._invalidate()
                messagebox.showwarning("源文件已修改", "请重新解析并核对。", parent=self.root)
                return None
        except OSError as exc:
            self._invalidate()
            messagebox.showerror("源文件不可读", str(exc), parent=self.root)
            return None
        report = self.report
        detail = f"将生成 {len(report.courses)} 条课程记录（{report.total} 周）。\n\n手机导入会替换已有课程；请先备份并核对总周数。预览筛选不影响导出，全学期记录都将保留。"
        if report.warnings:
            detail += f"\n\n仍有 {len(report.warnings)} 条提醒；确认已逐项核对后继续。"
        if messagebox.askokcancel("确认课表", detail, parent=self.root):
            return report.json_text()
        return None

    def _clipboard_write(self, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update()

    def copy_json(self):
        text = self._confirmed_payload()
        if text is None:
            return
        try:
            self.clipboard_writer(text)
            self.status.set("JSON 已复制到剪贴板；发到手机后按底部说明粘贴。")
        except tk.TclError as exc:
            messagebox.showerror("复制失败", str(exc), parent=self.root)

    def export_json(self):
        text = self._confirmed_payload()
        if text is None:
            return
        selected = filedialog.asksaveasfilename(parent=self.root, title="保存课表 JSON",
            initialdir=str(Path(self.path.get()).parent), initialfile="timetable.json",
            defaultextension=".json", filetypes=[("课表 JSON", "*.json")])
        if not selected:
            return
        target = Path(selected)
        if target.suffix.lower() != ".json":
            messagebox.showerror("文件名错误", "请选择 .json 文件，不要覆盖原始课表。", parent=self.root)
            return
        overwrite = target.exists()
        if overwrite and not messagebox.askyesno("文件已存在", f"确认覆盖？\n{target}", parent=self.root):
            self.status.set("已取消覆盖，原 JSON 文件未修改。")
            return
        try:
            save_json(target, text, overwrite=overwrite)
        except (ValueError, OSError) as exc:
            messagebox.showerror("保存失败", str(exc), parent=self.root)
            return
        self.status.set("已保存：" + str(target))


def main():
    root = tk.Tk()
    TimetableApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
