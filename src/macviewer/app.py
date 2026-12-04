from __future__ import annotations

import html
import json
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import (QAbstractTableModel, QModelIndex, QObject, QRunnable, QSettings,
                            QSortFilterProxyModel, QStandardPaths, Qt, QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSplitter,
    QStyle, QTabWidget, QTableView, QTableWidget, QTableWidgetItem, QTextBrowser,
    QToolButton, QVBoxLayout, QWidget)

from .tsk_backend import (TOOLS, Cancelled, Job, Reader, ViewerError, atomic_file, console_text,
                          discover, guard_destination, report, tool_directory)


APP_DIR = Path(__file__).resolve().parent
TSK_DOWNLOAD = "https://www.sleuthkit.org/sleuthkit/download.php"
STYLE = """
QWidget {color:#1e3640; font-family:'Microsoft YaHei UI','Segoe UI'; font-size:10pt;}
QMainWindow, QDialog, QWidget#canvas {background:#eff3f4;}
QFrame#toolbar {background:#16353c; border:0;}
QLabel#brand {color:white; font-size:20pt; font-weight:700; letter-spacing:1px;}
QLabel#brandSub {color:#b9d6d7;}
QPushButton, QToolButton, QComboBox, QLineEdit {border:1px solid #bdcdd0; border-radius:5px; background:white; padding:5px 9px; min-height:18px;}
QPushButton:hover, QToolButton:hover {background:#eaf5f3; border-color:#689c97;}
QPushButton:disabled, QToolButton:disabled, QLineEdit:disabled, QComboBox:disabled {color:#93a4a8; background:#f1f4f4;}
QPushButton#primary {background:#00766c; color:white; border-color:#00766c; font-weight:600;}
QPushButton#primary:hover {background:#006357;}
QLineEdit:focus, QComboBox:focus {border-color:#00766c;}
QFrame#panel {background:white; border:1px solid #cfdadb; border-radius:8px;}
QLabel#section {font-size:14pt; font-weight:650;}
QLabel#muted {color:#536c73;}
QTableView, QTableWidget {border:0; background:white; alternate-background-color:#f7f9fa; selection-background-color:#d4eee8; selection-color:#123c36; gridline-color:#e6eded;}
QHeaderView::section {background:#f0f5f5; border:0; border-bottom:1px solid #d3dede; padding:6px; color:#4e666b; text-align:left;}
QTabWidget::pane {border:1px solid #d4dfdf; background:white;}
QTabBar::tab {padding:6px 12px; color:#536c73; background:#eff4f4; margin-right:3px;}
QTabBar::tab:selected {color:#006a60; background:white; border-bottom:2px solid #008578;}
QPlainTextEdit, QTextBrowser {border:0; background:white; selection-background-color:#b4ded5;}
QSplitter::handle {background:transparent;}
QProgressBar {border:0; background:#d9e4e2; max-height:4px;}
QProgressBar::chunk {background:#008679;}
"""


def label(text="", style=""):
    obj = QLabel()
    obj.setTextFormat(Qt.TextFormat.PlainText)
    obj.setText(text)
    obj.setObjectName(style)
    return obj


def button(text, fn, primary=False):
    obj = QPushButton(text)
    obj.clicked.connect(fn)
    if primary:
        obj.setObjectName("primary")
    return obj


def row(*items):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for obj in items:
        if obj is None:
            layout.addStretch()
        elif isinstance(obj, tuple):
            layout.addWidget(obj[0], obj[1])
        else:
            layout.addWidget(obj)
    return layout


def panel():
    widget = QFrame()
    widget.setObjectName("panel")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(9)
    return widget, layout


def fixed_text():
    box = QPlainTextEdit()
    box.setReadOnly(True)
    box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    box.setStyleSheet("font-family:Consolas,'Microsoft YaHei UI'; font-size:10pt;")
    return box


def table_style(table):
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(29)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)


class Files(QAbstractTableModel):
    def __init__(self, style):
        super().__init__()
        self.entries = []
        self.icons = {True: style.standardIcon(QStyle.StandardPixmap.SP_DirIcon),
                      False: style.standardIcon(QStyle.StandardPixmap.SP_FileIcon)}

    def replace(self, entries):
        self.beginResetModel()
        self.entries = entries
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.entries)

    def columnCount(self, parent=QModelIndex()):
        return 2

    def data(self, index, role):
        if not index.isValid():
            return None
        e = self.entries[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return (e.name + ("  [已删除]" if e.deleted else "")) if index.column() == 0 else e.inode
        if role == Qt.ItemDataRole.DecorationRole and index.column() == 0:
            return self.icons[e.directory]
        if role == Qt.ItemDataRole.ToolTipRole:
            return e.name

    def headerData(self, section, orientation, role):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return ("名称", "inode")[section]


class Signals(QObject):
    finished = Signal(int, object, object)
    logged = Signal(object)


class Worker(QRunnable):
    def __init__(self, number, job, fn, signals):
        super().__init__()
        self.number, self.job, self.fn, self.signals = number, job, fn, signals

    def run(self):
        value, error = None, None
        try:
            value = self.fn(self.job)
        except Exception as exc:
            error = exc
        self.signals.finished.emit(self.number, value, error)


def pretty(value):
    return json.dumps(value, ensure_ascii=False, indent=2)


def escaped(value):
    return html.escape(str(value))


def interpretation(value):
    if value.raw is None:
        return f"<p>{escaped(value.note)}</p>"
    d = value.decoded
    if value.format == "quarantine":
        title = escaped(d.get("agent") or "未记录应用名")
        pairs = [("标志位（十六进制）", d["flags_hex"]),
                 ("时间（UTC+08:00）", d.get("time_utc8", "未记录")),
                 ("时间（UTC）", d.get("time_utc", "未记录")),
                 ("时间原值（十六进制）", d["timestamp_hex"]),
                 ("事件 UUID", d.get("event_uuid") or "未记录")]
        if "extra_fields" in d:
            pairs.append(("其他字段", pretty(d["extra_fields"])))
        rows = "".join(f"<tr><td style='color:#526b70'>{k}&nbsp;&nbsp;</td><td>{escaped(v)}</td></tr>"
                       for k, v in pairs)
        raw = escaped(value.raw[:8192].decode("utf-8", "replace"))
        return (f"<p style='color:#526b70'>设置隔离属性的应用（agent）</p>"
                f"<h2 style='color:#006d62'>{title}</h2><table cellspacing='4'>{rows}</table>"
                f"<p style='color:#526b70'>属性原文</p><p style='font-family:Consolas'>{raw}</p>")
    if value.format == "plist":
        if value.attr.name.endswith(":kMDItemWhereFroms") and isinstance(d, list):
            return "<h3>来源地址</h3>" + "".join(f"<p>{escaped(u)}</p>" for u in d)
        if value.attr.name.endswith(":kMDItemDownloadedDate") and isinstance(d, list):
            return "<h3>下载时间（UTC）</h3>" + "".join(f"<p>{escaped(t)}</p>" for t in d)
        return "<h3>Property List</h3><pre>" + escaped(pretty(d)[:16384]) + "</pre>"
    if value.format == "text":
        return "<h3>UTF-8 文本</h3><pre>" + escaped(d[:16384]) + "</pre>"
    return f"<p>{escaped(value.note or '二进制属性。可在「原始字节」中查看，或导出完整字节。')}</p>"


def hexdump(data):
    lines = []
    for pos in range(0, min(len(data), 8192), 16):
        chunk = data[pos:pos + 16]
        visible = "".join(chr(n) if 32 <= n < 127 else "." for n in chunk)
        lines.append(f"{pos:08x}  {chunk.hex(' '):47s}  {visible}")
    if len(data) > 8192:
        lines.append(f"仅预览前 8192 字节，共 {len(data)} 字节。")
    return "\n".join(lines)


def user_settings():
    data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    return QSettings(str(Path(data) / "MacViewer" / "settings.ini"), QSettings.Format.IniFormat)


class ToolSettings(QDialog):
    def __init__(self, parent, current):
        super().__init__(parent)
        self.setWindowTitle("配置 The Sleuth Kit")
        self.setMinimumWidth(510)
        layout = QVBoxLayout(self)
        layout.addWidget(label("选择已解压的 TSK 文件夹或其中的 bin 目录。"))
        self.location = QLineEdit(current)
        self.location.setPlaceholderText("本机 TSK 目录")
        layout.addLayout(row((self.location, 1), button("浏览…", self.browse)))
        self.feedback = label("", "muted")
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("验证并保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addLayout(row(button("TSK 官方下载页 ↗", self.download), None, buttons))

    def browse(self):
        path = QFileDialog.getExistingDirectory(self, "选择 TSK 文件夹", self.location.text())
        if path:
            self.location.setText(path)

    def download(self):
        if not QDesktopServices.openUrl(QUrl(TSK_DOWNLOAD)):
            self.feedback.setText(TSK_DOWNLOAD)

    def accept(self):
        try:
            self.folder = tool_directory(self.location.text().strip().strip('"'))
        except ViewerError as exc:
            self.feedback.setText(str(exc))
            return
        super().accept()


class Window(QMainWindow):
    def __init__(self, settings=None, autostart=True):
        super().__init__()
        self.settings = settings if settings is not None else user_settings()
        saved_tools = self.settings.value("source/tools", "", str)
        try:
            self.tools = str(tool_directory(saved_tools))
        except ViewerError:
            self.tools = ""
        self.image = ""
        self.reader = self.finding = self.job = None
        self.dir_path, self.dir_inode = "/", None
        self.dir_rows, self.volumes = [], []
        self.searching = False
        self.request_id = 0
        self.inspecting = False
        self.on_done = self.on_error = None
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.signals = Signals()
        self.signals.finished.connect(self.finished)
        self.signals.logged.connect(self.log)
        self.setWindowTitle("MacViewer · APFS 扩展属性查看器")
        self.resize(1200, 800)
        self.setMinimumSize(850, 580)
        self.build()
        self.clear_finding()
        self.enable_browsing(False)
        if not self.tools:
            self.message("请选择「配置 TSK」设置本地工具目录，然后打开证据镜像。")
        last_image = self.settings.value("source/image", "", str)
        if autostart and self.tools and Path(last_image).is_file():
            QTimer.singleShot(0, lambda: self.open_image(last_image))

    def build(self):
        canvas = QWidget()
        canvas.setObjectName("canvas")
        self.setCentralWidget(canvas)
        base = QVBoxLayout(canvas)
        base.setContentsMargins(0, 0, 0, 8)
        base.setSpacing(0)
        bar = QFrame()
        bar.setObjectName("toolbar")
        head = row(label("MacViewer", "brand"), label("APFS 扩展属性查看器", "brandSub"), None,
                   button("配置 TSK…", self.choose_tools), button("打开镜像…", self.choose_image, True))
        head.setContentsMargins(18, 10, 18, 10)
        bar.setLayout(head)
        base.addWidget(bar)
        body = QVBoxLayout()
        body.setContentsMargins(14, 11, 14, 0)
        body.setSpacing(9)
        base.addLayout(body, 1)
        self.source = QLineEdit()
        self.source.setReadOnly(True)
        self.source.setPlaceholderText("选择 E01 或包含 APFS 容器的磁盘镜像")
        self.volbox = QComboBox()
        self.volbox.setMinimumWidth(175)
        self.volbox.currentIndexChanged.connect(self.select_volume)
        body.addLayout(row(label("镜像"), (self.source, 5), label("APFS 卷"), (self.volbox, 2)))
        self.notice = label("", "muted")
        self.notice.setWordWrap(True)
        self.notice.hide()
        body.addWidget(self.notice)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setHandleWidth(8)
        split.setChildrenCollapsible(False)
        body.addWidget(split, 1)
        self.left, left = panel()
        self.right, right = panel()
        split.addWidget(self.left)
        split.addWidget(self.right)
        split.setSizes([525, 625])
        self.count = label("", "muted")
        left.addLayout(row(label("文件目录", "section"), None, self.count))
        self.up = button("上一级", self.up_level)
        self.address = QLineEdit("/")
        self.address.setPlaceholderText("输入镜像内的完整路径")
        self.address.returnPressed.connect(self.go_address)
        self.go = button("前往", self.go_address)
        left.addLayout(row(self.up, (self.address, 1), self.go))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("按文件名筛选")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.filter_changed)
        self.recursive = button("搜索子目录", self.start_search)
        self.recursive.setToolTip("在当前目录和全部子目录中按文件名查找；从 / 开始可搜索整个卷。")
        self.back = button("返回目录", self.exit_search)
        self.back.hide()
        left.addLayout(row((self.filter, 1), self.recursive, self.back))
        self.files = QTableView()
        table_style(self.files)
        self.model = Files(self.style())
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(0)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.files.setModel(self.proxy)
        self.files.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.files.setColumnWidth(1, 83)
        self.files.selectionModel().currentRowChanged.connect(self.select_entry)
        self.files.doubleClicked.connect(self.open_entry)
        left.addWidget(self.files, 1)

        self.export = QToolButton()
        self.export.setText("导出")
        self.export.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.export)
        for kind, title in (("json", "此文件的属性报告（JSON）…"), ("csv", "此文件的属性表（CSV）…"),
                            ("raw", "所选属性的原始字节…")):
            action = menu.addAction(title)
            action.triggered.connect(lambda checked=False, k=kind: self.save(k))
            if kind == "raw":
                self.raw_action = action
        self.export.setMenu(menu)
        self.detail_title = label("扩展属性", "section")
        right.addLayout(row((self.detail_title, 1), self.export))
        self.file_path = label("", "muted")
        self.file_path.setWordWrap(True)
        self.file_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        right.addWidget(self.file_path)
        self.attrs = QTableWidget(0, 2)
        table_style(self.attrs)
        self.attrs.setHorizontalHeaderLabels(["属性名", "字节"])
        self.attrs.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.attrs.setColumnWidth(1, 76)
        self.attrs.currentCellChanged.connect(self.select_attr)
        self.tabs = QTabWidget()
        self.decoded = QTextBrowser()
        self.decoded.setOpenLinks(False)
        self.decoded.document().setDocumentMargin(12)
        self.raw = fixed_text()
        self.istat = fixed_text()
        self.tabs.addTab(self.decoded, "字段解读")
        self.tabs.addTab(self.raw, "原始字节")
        self.tabs.addTab(self.istat, "istat 原文")
        detail_split = QSplitter(Qt.Orientation.Vertical)
        detail_split.setChildrenCollapsible(False)
        detail_split.setHandleWidth(7)
        detail_split.addWidget(self.attrs)
        detail_split.addWidget(self.tabs)
        detail_split.setSizes([160, 380])
        right.addWidget(detail_split, 1)
        self.status = label("打开镜像后可浏览 APFS 卷。", "muted")
        self.status.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(65)
        self.progress.hide()
        self.cancel_button = button("取消", self.cancel_clicked)
        self.cancel_button.hide()
        body.addLayout(row((self.status, 1), self.progress, self.cancel_button,
                           button("命令记录", self.show_log)))
        self.log_dialog = QDialog(self)
        self.log_dialog.setWindowTitle("TSK 命令记录")
        self.log_dialog.resize(900, 510)
        self.log_text = fixed_text()
        self.log_text.document().setMaximumBlockCount(1700)
        log_layout = QVBoxLayout(self.log_dialog)
        log_layout.addWidget(self.log_text)
        key = QAction(self)
        key.setShortcut(QKeySequence.StandardKey.Open)
        key.triggered.connect(self.choose_image)
        self.addAction(key)

    def enable_browsing(self, enabled):
        self.left.setEnabled(enabled)
        self.volbox.setEnabled(bool(self.volumes))

    def message(self, text):
        self.status.setText(text)
        self.status.setToolTip(text)

    def log(self, item):
        line = subprocess.list2cmdline(item["argv"])
        suffix = " · 已取消" if item["cancelled"] else (" · 达到结果上限" if item["result_limit"] else "")
        self.log_text.appendPlainText(f"{item['time_utc']}  [退出码 {item['exit_code']}{suffix}]\n"
                                      + line + ("\n" + item["stderr"] if item["stderr"] else "") + "\n")

    def show_log(self):
        self.log_dialog.show()
        self.log_dialog.raise_()

    def choose_tools(self):
        self.configure_tools(self.image)

    def configure_tools(self, pending_image):
        dialog = ToolSettings(self, self.settings.value("source/tools", "", str))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        folder = str(dialog.folder)

        def verify(job):
            for name in TOOLS:
                version = console_text(job.run(name, ["-V"])[0]).strip()
                if "sleuth kit" not in version.casefold():
                    raise ViewerError(f"{name} 未返回可识别的 TSK 版本。")
            return version

        def apply(version):
            self.tools = folder
            self.settings.setValue("source/tools", folder)
            self.settings.sync()
            if pending_image:
                self.open_image(pending_image)
            else:
                self.message(f"{version} 已就绪，可打开镜像。")

        def failed(exc):
            text = f"无法使用此目录的 TSK。请确认已完整解压官方 Windows 包。\n{exc}"
            self.message(text)
            QMessageBox.warning(self, "TSK 验证失败", text)

        self.start("正在验证五个 TSK 工具…", verify, apply, failed, folder=folder)

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开磁盘镜像", self.image,
                            "磁盘镜像 (*.E01 *.Ex01 *.e01 *.ex01 *.dd *.img *.raw *.dmg);;所有文件 (*)")
        if path:
            self.open_image(path)

    def stop(self):
        self.request_id += 1
        if self.job:
            self.job.cancel()
        self.job = self.on_done = self.on_error = None
        self.inspecting = False
        self.cancel_button.hide()
        self.progress.hide()

    def cancel_clicked(self):
        self.stop()
        if not self.finding and self.files.currentIndex().isValid():
            self.files.setCurrentIndex(QModelIndex())
        self.address.setText(self.dir_path)
        self.message("操作已取消。")

    def start(self, title, fn, done, failed=None, *, folder=None):
        self.stop()
        self.message(title)
        self.progress.show()
        self.cancel_button.show()
        self.job = Job(folder if folder is not None else self.tools, self.signals.logged.emit)
        self.on_done, self.on_error = done, failed
        self.pool.start(Worker(self.request_id, self.job, fn, self.signals))

    def finished(self, number, value, error):
        if number != self.request_id:
            return
        done, failed = self.on_done, self.on_error
        self.inspecting = False
        self.job = self.on_done = self.on_error = None
        self.progress.hide()
        self.cancel_button.hide()
        if isinstance(error, Cancelled):
            self.message("操作已取消。")
        elif error:
            if failed:
                failed(error)
            else:
                self.message(str(error))
        else:
            done(value)

    def open_image(self, path):
        try:
            self.tools = str(tool_directory(self.tools))
        except ViewerError:
            self.configure_tools(path)
            return
        self.stop()
        self.image = str(Path(path).resolve())
        self.source.setText(self.image)
        self.source.setToolTip(self.image)
        self.volumes = []
        self.volbox.clear()
        self.notice.hide()
        self.reset_directory()
        self.reader = None
        self.enable_browsing(False)
        image = self.image
        self.start("正在识别分区和 APFS 卷…", lambda job: discover(job, image), self.discovered)

    def discovered(self, result):
        self.volumes, warnings, self.version = result
        self.volbox.blockSignals(True)
        preferred = 0
        remembered = self.settings.value("last/uuid", "", str)
        same = self.same_image()
        for i, v in enumerate(self.volumes):
            self.volbox.addItem(v.name + ("（已加密）" if v.encrypted else ""))
            self.volbox.setItemData(i, f"{v.uuid}  ·  分区起始扇区 {v.offset}  ·  APSB {v.block}",
                                    Qt.ItemDataRole.ToolTipRole)
            if v.role.casefold() == "data" or v.name.casefold().endswith(" - data"):
                preferred = i
        if same:
            preferred = next((i for i, v in enumerate(self.volumes) if v.uuid == remembered), preferred)
        self.volbox.setCurrentIndex(preferred)
        self.volbox.blockSignals(False)
        if warnings:
            self.notice.setText("TSK 提示卷列表可能不完整，已列出可识别的卷。")
            self.notice.setToolTip("\n".join(warnings))
            self.notice.show()
        self.settings.setValue("source/image", self.image)
        self.select_volume(preferred)

    def same_image(self):
        return os.path.normcase(self.settings.value("last/image", "", str)) == os.path.normcase(self.image)

    def select_volume(self, index):
        if not 0 <= index < len(self.volumes):
            return
        self.stop()
        self.reset_directory()
        volume = self.volumes[index]
        self.reader = Reader(self.image, volume, self.version)
        self.enable_browsing(True)
        self.volbox.setToolTip(self.volbox.itemData(index, Qt.ItemDataRole.ToolTipRole))
        path = "/"
        if self.same_image() and self.settings.value("last/uuid", "", str) == volume.uuid:
            path = self.settings.value("last/path", "/", str)
        self.navigate(path, fallback=(path != "/"))

    def remember(self, path):
        self.settings.setValue("last/image", self.image)
        self.settings.setValue("last/uuid", self.reader.volume.uuid)
        self.settings.setValue("last/path", path)

    def reset_directory(self):
        self.dir_path, self.dir_inode, self.dir_rows = "/", None, []
        self.searching = False
        self.back.hide()
        self.filter.clear()
        self.address.setText("/")
        self.model.replace([])
        self.clear_finding()
        self.count.clear()

    def go_address(self):
        path = self.address.text()
        if path:
            self.navigate(posixpath.normpath(posixpath.join(self.dir_path, path)))

    def navigate(self, path, fallback=False):
        if not self.reader:
            return
        reader = self.reader

        def failed(exc):
            if fallback:
                self.navigate("/")
            else:
                self.address.setText(self.dir_path)
                self.message(str(exc))
        self.start("正在定位路径…", lambda job: reader.locate(job, path), self.directory_loaded, failed)

    def directory_loaded(self, result):
        self.dir_path, self.dir_inode, self.dir_rows, selected = result
        self.exit_search()
        self.address.setText(self.dir_path)
        self.remember(self.dir_path)
        self.up.setEnabled(self.dir_path != "/")
        if selected:
            source_index = self.model.index(self.dir_rows.index(selected), 0)
            self.files.setCurrentIndex(self.proxy.mapFromSource(source_index))

    def up_level(self):
        self.navigate(posixpath.dirname(self.dir_path) or "/")

    def filter_changed(self, text):
        self.proxy.setFilterFixedString(text if not self.searching else "")
        self.count.setText(f"{self.proxy.rowCount()} 项")
        if self.finding and not self.files.currentIndex().isValid():
            self.clear_finding()

    def start_search(self):
        query = self.filter.text().strip()
        if not query:
            self.filter.setFocus()
            self.message("先在筛选框输入要查找的文件名。")
            return
        reader, inode = self.reader, self.dir_inode

        def show(result):
            rows, warning = result
            self.searching = True
            self.back.show()
            self.clear_finding()
            self.proxy.setFilterFixedString("")
            self.model.replace(rows)
            self.count.setText(f"{len(rows)} 项")
            self.message(warning or f"在 {self.dir_path} 及其子目录中找到 {len(rows)} 个匹配项。")
        self.start(f"正在 {self.dir_path} 及其子目录中搜索「{query}」…",
                   lambda job: reader.search(job, inode, query), show)

    def exit_search(self):
        self.stop()
        self.searching = False
        self.back.hide()
        self.model.replace(self.dir_rows)
        self.filter.clear()
        self.filter_changed("")
        self.clear_finding()
        self.message("单击查看扩展属性，双击目录进入。")

    def entry_at(self, index):
        if index.isValid():
            source = self.proxy.mapToSource(index)
            if source.isValid():
                return self.model.entries[source.row()]

    def open_entry(self, index):
        entry = self.entry_at(index)
        if entry and entry.directory:
            path, inode, reader = posixpath.join(self.dir_path, entry.name), entry.inode, self.reader
            self.start("正在读取目录…", lambda job: (path, inode, reader.entries(job, inode), None),
                       self.directory_loaded)

    def select_entry(self, index, previous=None):
        entry = self.entry_at(index)
        if self.inspecting:
            self.stop()
        self.clear_finding()
        if not entry or not self.reader:
            return
        path, reader = posixpath.join(self.dir_path, entry.name), self.reader
        self.file_path.setText(f"{path}  ·  inode {entry.inode}")
        self.start("正在读取文件元数据和扩展属性…", lambda job: reader.inspect(job, path, entry.inode),
                   self.inspected)
        self.inspecting = True

    def clear_finding(self):
        self.finding = None
        self.export.setEnabled(False)
        self.file_path.setText("选择文件或目录以查看扩展属性。")
        self.attrs.setRowCount(0)
        self.istat.clear()
        self.raw.clear()
        self.decoded.clear()
        self.tabs.setCurrentIndex(0)

    def inspected(self, finding):
        self.finding = finding
        self.remember(finding.path)
        self.istat.setPlainText(finding.istat)
        self.attrs.setRowCount(len(finding.values))
        for i, value in enumerate(finding.values):
            item = QTableWidgetItem(value.attr.name)
            item.setToolTip(f"{finding.inode}-{value.attr.address}  ·  {value.attr.storage}")
            self.attrs.setItem(i, 0, item)
            self.attrs.setItem(i, 1, QTableWidgetItem(str(value.attr.size)))
        self.export.setEnabled(True)
        self.raw_action.setEnabled(bool(finding.values))
        if finding.values:
            self.attrs.setCurrentCell(0, 0)
            count = sum(v.raw is not None for v in finding.values)
            self.message(f"已读取 {count} / {len(finding.values)} 个扩展属性。")
        else:
            self.decoded.setPlainText("istat 未列出此项目的扩展属性。")
            self.message("已读取文件元数据。")

    def select_attr(self, index, *args):
        if not self.finding or not 0 <= index < len(self.finding.values):
            return
        value = self.finding.values[index]
        self.decoded.setHtml(interpretation(value))
        self.raw.setPlainText(hexdump(value.raw) if value.raw is not None else value.note)

    def save(self, kind):
        finding, reader = self.finding, self.reader
        if not finding:
            return
        name = posixpath.basename(finding.path) or finding.inode
        value = None
        if kind == "raw":
            index = self.attrs.currentRow()
            if not 0 <= index < len(finding.values):
                return
            value = finding.values[index]
            name += "." + value.attr.name
        safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:130]
        suffix = "bin" if kind == "raw" else kind
        docs = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        destination, _ = QFileDialog.getSaveFileName(self, "导出文件",
                str(Path(docs) / f"{safe_name}.{suffix}"), f"{suffix.upper()} 文件 (*.{suffix})")
        if not destination:
            return

        def write(job):
            guard_destination(reader.image, destination)
            if kind == "raw":
                reader.export_raw(job, finding, value, destination)
            else:
                with atomic_file(destination) as out:
                    out.write(report(reader, finding, kind))
                    job.check()
            return destination
        self.start("正在导出…", write, lambda path: self.message(f"已导出至 {path}"))

    def closeEvent(self, event):
        self.stop()
        self.settings.sync()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("MacViewer")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(APP_DIR / "macviewer.ico")))
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    app.exec()
    window.pool.waitForDone()


if __name__ == "__main__":
    main()
