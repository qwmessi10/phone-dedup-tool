"""主窗口与四个功能页：合并 / 清洗整理 / 提取首列 / 差集去重。"""

from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QFileDialog,
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow,
    QMessageBox, QProgressBar, QPushButton, QRadioButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from phonetool import core
from phonetool.ui.styles import QSS
from phonetool.ui.workers import Worker

ENCODINGS = [("自动检测", "auto"), ("UTF-8", "utf-8"),
             ("GBK / GB18030", "gb18030"), ("UTF-16", "utf-16")]

TXT_FILTER = "文本文件 (*.txt);;所有文件 (*.*)"
XLSX_FILTER = "表格文件 (*.xlsx *.xlsm *.xls *.csv);;所有文件 (*.*)"


# --------------------------------------------------------------------------- #
# 复用控件
# --------------------------------------------------------------------------- #
class DropList(QListWidget):
    """支持拖拽导入多个文件的列表。"""
    filesDropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            self.filesDropped.emit(files)


class DropLineEdit(QLineEdit):
    """支持拖拽导入单个文件的输入框。"""
    fileDropped = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setObjectName("dropEdit")
        self.setPlaceholderText("拖入文件，或点击右侧「浏览」选择")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            self.fileDropped.emit(files[0])


class RunControls:
    """每个功能页共用的运行区：按钮 + 进度条 + 状态文案。"""

    def __init__(self, run_text: str, output_edit: QLineEdit):
        self.output_edit = output_edit
        self.worker: Worker | None = None

        self.run_btn = QPushButton(run_text)
        self.run_btn.setObjectName("primary")
        self.run_btn.setMinimumHeight(40)

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("danger")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setMinimumHeight(40)
        self.cancel_btn.clicked.connect(self._on_cancel)

        self.open_btn = QPushButton("打开输出目录")
        self.open_btn.setObjectName("ghost")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self._open_output)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # 忙碌态
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)

        self.status = QLabel("就绪")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addWidget(self.run_btn)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.open_btn)

        self.widget = QWidget()
        lay = QVBoxLayout(self.widget)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addLayout(btn_row)
        lay.addWidget(self.progress)
        lay.addWidget(self.status)

    def start(self, target, *args, **kwargs):
        self.run_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.open_btn.setEnabled(False)
        self.progress.setRange(0, 0)
        self.progress.setVisible(True)
        self._set_status("处理中，请稍候…", "status")

        self.worker = Worker(target, *args, **kwargs)
        self.worker.progress.connect(self._on_progress)
        self.worker.phase.connect(self._on_phase)
        self.worker.done.connect(self._on_done)
        self.worker.error.connect(self._on_error)
        self.worker.cancelled.connect(self._on_cancelled)
        self.worker.start()

    def _on_progress(self, processed: int, output: int):
        self._set_status(f"已处理 {processed:,} 行 · 已输出 {output:,} 行", "status")

    def _on_phase(self, text: str):
        self._set_status(text, "status")

    def _on_done(self, result):
        self._finish()
        summary = self._format_summary(result)
        self._set_status(summary, "statusSuccess")
        QMessageBox.information(self.widget, "完成", summary)
        self.open_btn.setEnabled(True)

    def _on_error(self, tb: str):
        self._finish()
        self._set_status("处理失败，详情见弹窗", "statusError")
        QMessageBox.critical(self.widget, "处理失败", tb)

    def _on_cancelled(self):
        self._finish()
        self._set_status("已取消", "status")

    def _on_cancel(self):
        if self.worker:
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self._set_status("正在取消…", "status")

    def _finish(self):
        self.run_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress.setVisible(False)

    def _open_output(self):
        path = self.output_edit.text().strip()
        if not path:
            return
        directory = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
        _open_in_os(directory)

    def _set_status(self, text: str, obj: str):
        self.status.setObjectName(obj)
        self.status.setText(text)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    @staticmethod
    def _format_summary(r: dict) -> str:
        out = r.get("output", "")
        lines = ["处理完成！", ""]
        if "processed" in r:
            lines.append(f"读取行数：{r['processed']:,}")
            lines.append(f"输出行数：{r['written']:,}")
            lines.append(f"去除重复：{r.get('duplicates_removed', 0):,}")
        elif "a_processed" in r:
            lines.append(f"待去重文件(A)行数：{r['a_processed']:,}")
            lines.append(f"总库文件(B)行数：{r['b_loaded']:,}")
            lines.append(f"去重后输出：{r['kept']:,}")
        elif "rows" in r:
            lines.append(f"读取行数：{r['rows']:,}")
            lines.append(f"导出行数：{r['kept']:,}")
        elif "total_rows" in r:
            lines.append(f"数据行数：{r['total_rows']:,}")
            lines.append(f"头像链接数：{r['with_avatar']:,}")
            lines.append(f"成功下载：{r['downloaded']:,}")
            lines.append(f"下载失败：{r['failed']:,}")
        elif "matched" in r:
            lines.append(f"读取号码：{r['total']:,}")
            lines.append(f"已识别：{r['matched']:,}")
            lines.append(f"未匹配：{r['unmatched']:,}")
            lines.append(f"涉及国家/地区：{r['countries']} 个")
            files = sorted(r.get("files", []), key=lambda x: -x[2])
            top = [f for f in files if f[0] != "未匹配"][:8]
            if top:
                lines.append("")
                lines.append("前几个国家：")
                for _c, _f, n in top:
                    lines.append(f"  {_f}  {n:,} 条")
        else:
            lines.append(f"读取行数：{r.get('processed', 0):,}")
            lines.append(f"输出行数：{r.get('kept', 0):,}")
        lines.append("")
        label = "输出文件夹" if os.path.isdir(out) else "输出文件"
        lines.append(f"{label}：\n{out}")
        return "\n".join(lines)


def _open_in_os(path: str):
    """在系统文件管理器/默认程序中打开。"""
    try:
        if sys.platform == "win32":
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------------- #
# 主窗口
# --------------------------------------------------------------------------- #
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("手机号数据去重过滤工具")
        self.resize(1000, 720)
        self.setMinimumSize(880, 620)

        self._build_ui()
        self.setStyleSheet(QSS)

    # -- 布局骨架 --------------------------------------------------------- #
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)

        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 侧边栏
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(0)

        title = QLabel("号码处理工具")
        title.setObjectName("appTitle")
        sub = QLabel("数据去重 · 清洗 · 提取")
        sub.setObjectName("appSub")
        side.addWidget(title)
        side.addWidget(sub)
        side.addSpacing(8)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self._nav_btns = []
        nav_items = [("合并文件", "合并多个 txt"), ("清洗整理", "正则 / 排序 / 乱序"),
                     ("提取首列", "xlsx / csv 第一列"), ("差集去重", "A − B 去重"),
                     ("头像嵌入", "下载头像到最后一列"), ("国家拆分", "按区号分国家")]
        for text, _desc in nav_items:
            btn = QPushButton(text)
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            self.nav_group.addButton(btn)
            side.addWidget(btn)
            self._nav_btns.append(btn)

        side.addStretch(1)
        footer = QLabel("v1.0 · 支持百万级数据")
        footer.setObjectName("sideFooter")
        side.addWidget(footer)

        # 内容区（可滚动）
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("content")
        self.content_lay = QVBoxLayout(content)
        self.content_lay.setContentsMargins(28, 24, 28, 24)
        self.content_lay.setSpacing(14)

        self.pages = {
            "merge": self._build_merge_page(),
            "clean": self._build_clean_page(),
            "extract": self._build_extract_page(),
            "diff": self._build_diff_page(),
            "avatar": self._build_avatar_page(),
            "country": self._build_country_page(),
        }
        for page in self.pages.values():
            self.content_lay.addWidget(page)

        scroll.setWidget(content)

        outer.addWidget(sidebar)
        outer.addWidget(scroll, 1)

        # 导航切换
        for i, btn in enumerate(self._nav_btns):
            btn.clicked.connect(lambda _=False, idx=i: self._switch(idx))
        self._nav_btns[0].setChecked(True)
        self._switch(0)

    def _switch(self, idx: int):
        key = ["merge", "clean", "extract", "diff", "avatar", "country"][idx]
        for k, page in self.pages.items():
            page.setVisible(k == key)

    # -- 通用构建助手 ----------------------------------------------------- #
    def _card(self, title: str):
        frame = QFrame()
        frame.setObjectName("card")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(18, 15, 18, 16)
        lay.setSpacing(10)
        if title:
            t = QLabel(title)
            t.setObjectName("cardTitle")
            lay.addWidget(t)
        return frame, lay

    def _page_header(self, title: str, desc: str, parent_lay: QVBoxLayout):
        t = QLabel(title)
        t.setObjectName("pageTitle")
        d = QLabel(desc)
        d.setObjectName("pageDesc")
        d.setWordWrap(True)
        parent_lay.addWidget(t)
        parent_lay.addWidget(d)
        parent_lay.addSpacing(4)

    def _output_row(self, default_suffix: str, filt: str = "文本文件 (*.txt)"):
        """输出路径行：可编辑输入框 + 浏览按钮。"""
        edit = QLineEdit()
        edit.setPlaceholderText("留空则自动生成到首个输入文件同目录")
        browse = QPushButton("浏览…")
        browse.setObjectName("ghost")
        browse.clicked.connect(lambda: self._pick_output(edit, default_suffix, filt))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        return edit, row

    def _pick_output(self, edit: QLineEdit, suffix: str, filt: str):
        default = edit.text().strip() or f"输出{suffix}"
        path, _ = QFileDialog.getSaveFileName(self, "选择输出文件", default, filt)
        if path:
            edit.setText(path)

    @staticmethod
    def _encoding_combo() -> QComboBox:
        combo = QComboBox()
        for label, val in ENCODINGS:
            combo.addItem(label, val)
        return combo

    # ------------------------------------------------------------------ #
    # 页 1：合并
    # ------------------------------------------------------------------ #
    def _build_merge_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self._page_header("合并文件", "导入多个 txt 文件，合并为一个；可勾选是否需要去重。", lay)

        card, cl = self._card("文件列表（可多选 / 拖拽导入）")
        self.merge_list = DropList()
        self.merge_list.filesDropped.connect(self._add_merge_files)
        self.merge_list.setMinimumHeight(150)
        cl.addWidget(self.merge_list)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        add = QPushButton("添加文件")
        add.clicked.connect(self._browse_merge_files)
        rm = QPushButton("移除选中")
        rm.clicked.connect(self._remove_merge_selected)
        clear = QPushButton("清空")
        clear.setObjectName("ghost")
        clear.clicked.connect(self.merge_list.clear)
        btns.addWidget(add)
        btns.addWidget(rm)
        btns.addWidget(clear)
        btns.addStretch(1)
        cl.addLayout(btns)
        lay.addWidget(card)

        card2, cl2 = self._card("合并选项")
        self.merge_dedup = QCheckBox("合并后去重（移除重复行，保留首次出现的顺序）")
        self.merge_dedup.setChecked(True)
        cl2.addWidget(self.merge_dedup)
        self.merge_normalize = QCheckBox(
            "忽略号码里的非数字字符（+ 号、空格、横杠等只按数字比对）")
        self.merge_normalize.setChecked(True)
        cl2.addWidget(self.merge_normalize)
        enc_row = QHBoxLayout()
        enc_row.addWidget(QLabel("输入编码"))
        self.merge_enc = self._encoding_combo()
        enc_row.addWidget(self.merge_enc)
        enc_row.addStretch(1)
        cl2.addLayout(enc_row)
        lay.addWidget(card2)

        card3, cl3 = self._card("输出文件")
        self.merge_out, out_row = self._output_row("_merged.txt")
        cl3.addLayout(out_row)
        lay.addWidget(card3)

        self.merge_run = RunControls("开始合并", self.merge_out)
        self.merge_run.run_btn.clicked.connect(self._run_merge)
        lay.addWidget(self.merge_run.widget)
        lay.addStretch(1)
        return page

    def _add_merge_files(self, files):
        for f in files:
            if f.lower().endswith(".txt") and f not in self._merge_paths():
                self.merge_list.addItem(f)

    def _merge_paths(self):
        return [self.merge_list.item(i).text() for i in range(self.merge_list.count())]

    def _browse_merge_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择 txt 文件", "", TXT_FILTER)
        self._add_merge_files(files)

    def _remove_merge_selected(self):
        for item in self.merge_list.selectedItems():
            self.merge_list.takeItem(self.merge_list.row(item))

    def _run_merge(self):
        paths = self._merge_paths()
        if not paths:
            QMessageBox.warning(self, "提示", "请先添加至少一个 txt 文件。")
            return
        out = self.merge_out.text().strip() or self._auto_output(paths[0], "_merged.txt")
        self.merge_out.setText(out)
        self.merge_run.start(core.merge_files, paths, out,
                             dedup=self.merge_dedup.isChecked(),
                             normalize=self.merge_normalize.isChecked(),
                             encoding=self.merge_enc.currentData())

    # ------------------------------------------------------------------ #
    # 页 2：清洗整理
    # ------------------------------------------------------------------ #
    def _build_clean_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self._page_header("清洗整理", "对单个文件做正则清洗、排序/乱序、清除非手机号。", lay)

        card, cl = self._card("输入文件")
        self.clean_in = DropLineEdit()
        self.clean_in.fileDropped.connect(self.clean_in.setText)
        self._with_browse(self.clean_in, cl, TXT_FILTER)
        lay.addWidget(card)

        card2, cl2 = self._card("处理选项")
        # 正则
        self.clean_regex_chk = QCheckBox("启用正则处理")
        self.clean_regex_chk.setChecked(False)
        cl2.addWidget(self.clean_regex_chk)

        re_row = QHBoxLayout()
        re_row.setSpacing(8)
        self.clean_regex = QLineEdit()
        self.clean_regex.setPlaceholderText("输入正则，如 \\D 表示非数字")
        self.clean_mode = QComboBox()
        self.clean_mode.addItem("移除匹配内容", "remove")
        self.clean_mode.addItem("只保留匹配内容", "keep")
        re_row.addWidget(self.clean_regex, 1)
        re_row.addWidget(self.clean_mode)
        cl2.addLayout(re_row)

        preset = QHBoxLayout()
        preset.setSpacing(8)
        p1 = QPushButton("去除非数字（保留 0-9）")
        p1.setObjectName("ghost")
        p1.clicked.connect(lambda: self._set_regex_preset(r"\D", "remove"))
        p2 = QPushButton("去除数字（0-9）")
        p2.setObjectName("ghost")
        p2.clicked.connect(lambda: self._set_regex_preset(r"[0-9]", "remove"))
        hint = QLabel("快捷预设")
        hint.setObjectName("hint")
        preset.addWidget(hint)
        preset.addWidget(p1)
        preset.addWidget(p2)
        preset.addStretch(1)
        cl2.addLayout(preset)

        # 清除非手机号
        self.clean_nondigit = QCheckBox("清除非手机号（删除含非数字字符的行）")
        cl2.addWidget(self.clean_nondigit)

        # 排序方式
        sort_row = QHBoxLayout()
        sort_row.setSpacing(16)
        sort_row.addWidget(QLabel("排序方式"))
        self.clean_sort_group = QButtonGroup(self)
        sort_opts = [("保持原顺序", "none"), ("升序", "asc"),
                     ("降序", "desc"), ("随机乱序", "shuffle")]
        for label, val in sort_opts:
            rb = QRadioButton(label)
            rb.setProperty("sort_val", val)
            if val == "none":
                rb.setChecked(True)
            self.clean_sort_group.addButton(rb)
            sort_row.addWidget(rb)
        sort_row.addStretch(1)
        cl2.addLayout(sort_row)
        lay.addWidget(card2)

        card3, cl3 = self._card("输出文件")
        self.clean_out, out_row = self._output_row("_cleaned.txt")
        cl3.addLayout(out_row)
        lay.addWidget(card3)

        self.clean_run = RunControls("开始处理", self.clean_out)
        self.clean_run.run_btn.clicked.connect(self._run_clean)
        lay.addWidget(self.clean_run.widget)
        lay.addStretch(1)
        return page

    def _set_regex_preset(self, pattern: str, mode: str):
        self.clean_regex_chk.setChecked(True)
        self.clean_regex.setText(pattern)
        idx = self.clean_mode.findData(mode)
        self.clean_mode.setCurrentIndex(idx if idx >= 0 else 0)

    def _with_browse(self, edit: QLineEdit, layout: QVBoxLayout, filt: str):
        browse = QPushButton("浏览…")
        browse.setObjectName("ghost")
        browse.clicked.connect(lambda: self._pick_input(edit, filt))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        layout.addLayout(row)

    def _pick_input(self, edit: QLineEdit, filt: str):
        path, _ = QFileDialog.getOpenFileName(self, "选择文件", "", filt)
        if path:
            edit.setText(path)

    def _run_clean(self):
        src = self.clean_in.text().strip()
        if not src:
            QMessageBox.warning(self, "提示", "请先选择输入文件。")
            return
        if self.clean_regex_chk.isChecked() and not self.clean_regex.text().strip():
            QMessageBox.warning(self, "提示", "已勾选正则处理，但正则表达式为空。")
            return
        sort_val = "none"
        for b in self.clean_sort_group.buttons():
            if b.isChecked():
                sort_val = b.property("sort_val")
        out = self.clean_out.text().strip() or self._auto_output(src, "_cleaned.txt")
        self.clean_out.setText(out)
        self.clean_run.start(
            core.clean_file, src, out,
            regex_pattern=(self.clean_regex.text().strip()
                           if self.clean_regex_chk.isChecked() else None),
            regex_mode=self.clean_mode.currentData(),
            remove_non_digit=self.clean_nondigit.isChecked(),
            sort_mode=sort_val)

    # ------------------------------------------------------------------ #
    # 页 3：提取首列
    # ------------------------------------------------------------------ #
    def _build_extract_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self._page_header("提取首列", "导入 xlsx / csv / xls 文件，导出第一列并生成 txt。", lay)

        card, cl = self._card("输入文件")
        self.ext_in = DropLineEdit()
        self.ext_in.fileDropped.connect(self.ext_in.setText)
        self._with_browse(self.ext_in, cl, XLSX_FILTER)
        lay.addWidget(card)

        card2, cl2 = self._card("选项")
        self.ext_skip = QCheckBox("跳过首行（第一行为表头时不导出）")
        cl2.addWidget(self.ext_skip)
        hint = QLabel("提示：若手机号在 Excel 中被存成「数字」格式，可能丢失前导 0 或变成科学计数法，"
                      "建议将该列设为文本格式后再导出。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        cl2.addWidget(hint)
        lay.addWidget(card2)

        card3, cl3 = self._card("输出文件")
        self.ext_out, out_row = self._output_row("_extracted.txt")
        cl3.addLayout(out_row)
        lay.addWidget(card3)

        self.ext_run = RunControls("开始导出", self.ext_out)
        self.ext_run.run_btn.clicked.connect(self._run_extract)
        lay.addWidget(self.ext_run.widget)
        lay.addStretch(1)
        return page

    def _run_extract(self):
        src = self.ext_in.text().strip()
        if not src:
            QMessageBox.warning(self, "提示", "请先选择输入文件。")
            return
        out = self.ext_out.text().strip() or self._auto_output(src, "_extracted.txt")
        self.ext_out.setText(out)
        self.ext_run.start(core.extract_first_column, src, out,
                           skip_header=self.ext_skip.isChecked())

    # ------------------------------------------------------------------ #
    # 页 4：差集去重
    # ------------------------------------------------------------------ #
    def _build_diff_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self._page_header("差集去重", "A 为待去重文件，B 为总库文件；输出 A 中剔除 B 已存在数据后的结果。", lay)

        card, cl = self._card("待去重文件（文件 A）")
        self.diff_a = DropLineEdit()
        self.diff_a.fileDropped.connect(self.diff_a.setText)
        self._with_browse(self.diff_a, cl, TXT_FILTER)
        lay.addWidget(card)

        card2, cl2 = self._card("总库文件（文件 B）")
        self.diff_b = DropLineEdit()
        self.diff_b.fileDropped.connect(self.diff_b.setText)
        self._with_browse(self.diff_b, cl2, TXT_FILTER)
        lay.addWidget(card2)

        card3, cl3 = self._card("选项")
        self.diff_dedup_a = QCheckBox("A 文件内部也去重（保证结果每行唯一）")
        self.diff_dedup_a.setChecked(True)
        cl3.addWidget(self.diff_dedup_a)
        self.diff_normalize = QCheckBox(
            "忽略号码里的非数字字符（+ 号、空格、横杠等只按数字比对）")
        self.diff_normalize.setChecked(True)
        cl3.addWidget(self.diff_normalize)
        hint = QLabel("结果 = A − B：保留 A 中存在、但 B 中不存在的行。")
        hint.setObjectName("hint")
        cl3.addWidget(hint)
        lay.addWidget(card3)

        card4, cl4 = self._card("输出文件")
        self.diff_out, out_row = self._output_row("_deduped.txt")
        cl4.addLayout(out_row)
        lay.addWidget(card4)

        self.diff_run = RunControls("开始去重", self.diff_out)
        self.diff_run.run_btn.clicked.connect(self._run_diff)
        lay.addWidget(self.diff_run.widget)
        lay.addStretch(1)
        return page

    def _run_diff(self):
        a = self.diff_a.text().strip()
        b = self.diff_b.text().strip()
        if not a or not b:
            QMessageBox.warning(self, "提示", "请分别选择 A、B 两个文件。")
            return
        out = self.diff_out.text().strip() or self._auto_output(a, "_deduped.txt")
        self.diff_out.setText(out)
        self.diff_run.start(core.diff_files, a, b, out,
                            dedup_within_a=self.diff_dedup_a.isChecked(),
                            normalize=self.diff_normalize.isChecked())

    # ------------------------------------------------------------------ #
    # 页 5：头像嵌入
    # ------------------------------------------------------------------ #
    def _build_avatar_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self._page_header("头像嵌入", "下载表格中「头像」列的图片，嵌入到最后一列，并删除原链接列。", lay)

        card, cl = self._card("输入文件")
        self.avatar_in = DropLineEdit()
        self.avatar_in.fileDropped.connect(self.avatar_in.setText)
        self._with_browse(self.avatar_in, cl, XLSX_FILTER)
        lay.addWidget(card)

        card2, cl2 = self._card("选项")
        size_row = QHBoxLayout()
        size_row.setSpacing(8)
        size_row.addWidget(QLabel("头像显示尺寸"))
        self.avatar_size = QComboBox()
        for label, val in [("40 × 40", 40), ("50 × 50（推荐）", 50),
                           ("80 × 80", 80), ("100 × 100", 100)]:
            self.avatar_size.addItem(label, val)
        self.avatar_size.setCurrentIndex(1)
        size_row.addWidget(self.avatar_size)
        size_row.addStretch(1)
        cl2.addLayout(size_row)

        speed_row = QHBoxLayout()
        speed_row.setSpacing(8)
        speed_row.addWidget(QLabel("下载并发"))
        self.avatar_workers = QComboBox()
        for label, val in [("温和（20 线程）", 20), ("快速（40 线程，推荐）", 40),
                           ("极速（64 线程）", 64)]:
            self.avatar_workers.addItem(label, val)
        self.avatar_workers.setCurrentIndex(1)
        speed_row.addWidget(self.avatar_workers)
        speed_row.addStretch(1)
        cl2.addLayout(speed_row)

        hint = QLabel("说明：自动识别表头含「头像」的列（值为 http 链接），并发下载所有头像、"
                      "统一缩放后嵌入到最后一列，并彻底删除原链接列。输出为 .xlsx 文件。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        cl2.addWidget(hint)
        lay.addWidget(card2)

        card3, cl3 = self._card("输出文件")
        self.avatar_out, out_row = self._output_row("_带头像.xlsx", "Excel 文件 (*.xlsx)")
        cl3.addLayout(out_row)
        lay.addWidget(card3)

        self.avatar_run = RunControls("开始处理", self.avatar_out)
        self.avatar_run.run_btn.clicked.connect(self._run_avatar)
        lay.addWidget(self.avatar_run.widget)
        lay.addStretch(1)
        return page

    def _run_avatar(self):
        src = self.avatar_in.text().strip()
        if not src:
            QMessageBox.warning(self, "提示", "请先选择输入文件。")
            return
        out = self.avatar_out.text().strip() or self._auto_output(src, "_带头像.xlsx")
        self.avatar_out.setText(out)
        size = int(self.avatar_size.currentData())
        workers = int(self.avatar_workers.currentData())
        self.avatar_run.start(core.embed_avatars, src, out,
                              avatar_size=size, max_workers=workers)

    # ------------------------------------------------------------------ #
    # 页 6：按国家拆分
    # ------------------------------------------------------------------ #
    def _build_country_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self._page_header("国家拆分", "上传一个 txt（每行一个手机号），按区号规则拆分成多个国家文件。", lay)

        card, cl = self._card("输入文件（txt，每行一个手机号）")
        self.country_in = DropLineEdit()
        self.country_in.fileDropped.connect(self.country_in.setText)
        self._with_browse(self.country_in, cl, TXT_FILTER)
        lay.addWidget(card)

        card2, cl2 = self._card("输出文件夹")
        self.country_out = QLineEdit()
        self.country_out.setPlaceholderText("留空则自动生成到输入文件同目录的「按国家拆分」文件夹")
        browse = QPushButton("浏览…")
        browse.setObjectName("ghost")
        browse.clicked.connect(self._pick_output_dir)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.country_out, 1)
        row.addWidget(browse)
        cl2.addLayout(row)
        hint = QLabel("说明：号码需带国家区号（如 8613800138000 或 +8613800138000）。"
                      "每个国家生成一个 <国家名>.txt（纯数字，已去掉 + 号和空格），"
                      "匹配不上的号码放到 未匹配.txt。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        cl2.addWidget(hint)
        lay.addWidget(card2)

        self.country_run = RunControls("开始拆分", self.country_out)
        self.country_run.run_btn.clicked.connect(self._run_country)
        lay.addWidget(self.country_run.widget)
        lay.addStretch(1)
        return page

    def _pick_output_dir(self):
        d = QFileDialog.getExistingDirectory(
            self, "选择输出文件夹", self.country_out.text().strip() or "")
        if d:
            self.country_out.setText(d)

    def _run_country(self):
        src = self.country_in.text().strip()
        if not src:
            QMessageBox.warning(self, "提示", "请先选择输入文件。")
            return
        out = self.country_out.text().strip() or self._auto_output(src, "_按国家拆分")
        self.country_out.setText(out)
        self.country_run.start(core.split_by_country, src, out)

    # -- 通用 ------------------------------------------------------------------ #
    @staticmethod
    def _auto_output(src: str, suffix: str) -> str:
        directory = os.path.dirname(os.path.abspath(src))
        base = os.path.splitext(os.path.basename(src))[0]
        return os.path.join(directory, base + suffix)
