from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSplitter,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

STYLE = """
QMainWindow, QDialog { background: #EFF3F7; color: #1E293B; }
QWidget#workspace { background: #EFF3F7; }
QFrame#toolbar { background: #1B2A38; border-bottom: 1px solid #0F1923; }
QFrame#toolbar QLabel { color: #CBD5E1; }
QFrame#pane { background: #FFFFFF; border: 1px solid #D5DDE6; border-radius: 6px; }
QLabel { color: #1E293B; }
QLabel#section { font-size: 13px; font-weight: 600; color: #0F172A; }
QLabel#muted { color: #64748B; }
QLabel#notice { background: #FEF3C7; color: #92400E; border: 1px solid #F59E0B; border-radius: 4px; padding: 6px 10px; }
QLabel#pathBox { background: #F4F7FA; color: #334155; border: 1px solid #E2E8F0; border-radius: 4px; padding: 5px 8px; }
QPushButton, QToolButton { background: #FFFFFF; color: #1E293B; border: 1px solid #CBD5E1; border-radius: 4px; padding: 4px 10px; }
QToolButton[popupMode="1"] { padding-right: 18px; }
QPushButton:hover, QToolButton:hover { background: #F1F5F9; border-color: #94A3B8; }
QPushButton:pressed, QToolButton:pressed { background: #E2E8F0; }
QPushButton:focus, QToolButton:focus, QCheckBox:focus { border-color: #0D9488; outline: none; }
QPushButton:disabled, QToolButton:disabled { background: #F1F5F9; color: #94A3B8; border-color: #E2E8F0; }
QFrame#toolbar QPushButton { background: #26394B; color: #F1F5F9; border-color: #385168; }
QFrame#toolbar QPushButton:hover { background: #31495F; border-color: #4A6A87; }
QFrame#toolbar QPushButton:pressed { background: #1D2D3C; }
QFrame#toolbar QPushButton:disabled { background: #20303F; color: #64748B; border-color: #2B4053; }
QPushButton#primary, QFrame#toolbar QPushButton#primary { background: #0D9488; color: #FFFFFF; border: 1px solid #0F766E; font-weight: 600; }
QPushButton#primary:hover, QFrame#toolbar QPushButton#primary:hover { background: #0F766E; }
QPushButton#primary:pressed, QFrame#toolbar QPushButton#primary:pressed { background: #115E59; }
QPushButton#primary:disabled, QFrame#toolbar QPushButton#primary:disabled { background: #1F4E4B; color: #94A3B8; border-color: #1F4E4B; }
QLineEdit, QComboBox, QTextEdit, QPlainTextEdit { background: #FFFFFF; color: #1E293B; border: 1px solid #CBD5E1; border-radius: 4px; padding: 4px 8px; selection-background-color: #0D9488; selection-color: #FFFFFF; }
QLineEdit:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus { border: 1px solid #0D9488; }
QLineEdit:disabled, QComboBox:disabled, QTextEdit:disabled, QPlainTextEdit:disabled { background: #F1F5F9; color: #94A3B8; border-color: #E2E8F0; }
QLineEdit:read-only { background: #F8FAFC; color: #475569; }
QFrame#toolbar QLineEdit, QFrame#toolbar QComboBox { background: #121E29; color: #F1F5F9; border-color: #334A5E; }
QFrame#toolbar QLineEdit:focus, QFrame#toolbar QComboBox:focus { border-color: #14B8A6; }
QComboBox { padding-right: 24px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: top right; width: 22px; border: none; }
QComboBox#volumeSelector QAbstractItemView { background: #FFFFFF; color: #000000; border: 1px solid #CBD5E1; selection-background-color: #CCFBF1; selection-color: #000000; outline: none; }
QComboBox#volumeSelector QAbstractItemView::item { padding: 3px 6px; }
QCheckBox { color: #334155; spacing: 6px; }
QCheckBox:disabled { color: #94A3B8; }
QTableView, QTableWidget { background: #FFFFFF; alternate-background-color: #F3F6F8; color: #1E293B; border: 1px solid #DCE3EB; border-radius: 4px; gridline-color: #EEF2F6; selection-background-color: #0D9488; selection-color: #FFFFFF; outline: none; }
QTableView:disabled, QTableWidget:disabled { background: #F8FAFC; color: #94A3B8; }
QTableView::item:selected:!active, QTableWidget::item:selected:!active { background: #CCFBF1; color: #134E4A; }
QTableView::item:selected:active, QTableWidget::item:selected:active { background: #0D9488; color: #FFFFFF; }
QHeaderView::section { background: #F4F7FA; color: #475569; border: none; border-right: 1px solid #E2E8F0; border-bottom: 1px solid #D5DDE6; padding: 4px 8px; font-weight: 600; }
QTabWidget::pane { border: 1px solid #D5DDE6; background: #FFFFFF; border-radius: 0 4px 4px 4px; top: -1px; }
QTabBar::tab { background: #E9EEF3; color: #475569; border: 1px solid #D5DDE6; padding: 5px 12px; margin-right: 2px; border-top-left-radius: 4px; border-top-right-radius: 4px; }
QTabBar::tab:selected { background: #FFFFFF; color: #0F766E; border-bottom-color: #FFFFFF; font-weight: 600; }
QTabBar::tab:hover:!selected { background: #F4F7FA; color: #1E293B; }
QSplitter::handle { background: transparent; }
QSplitter::handle:horizontal { width: 6px; }
QSplitter::handle:vertical { height: 6px; }
QSplitter::handle:hover { background: #CBD5E1; border-radius: 2px; }
QScrollBar:vertical { background: #F1F5F9; width: 11px; margin: 0; }
QScrollBar::handle:vertical { background: #CBD5E1; min-height: 28px; border-radius: 4px; margin: 2px; }
QScrollBar::handle:vertical:hover { background: #94A3B8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: #F1F5F9; height: 11px; margin: 0; }
QScrollBar::handle:horizontal { background: #CBD5E1; min-width: 28px; border-radius: 4px; margin: 2px; }
QScrollBar::handle:horizontal:hover { background: #94A3B8; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QStatusBar { background: #E5EBF1; color: #334155; border-top: 1px solid #CBD5E1; min-height: 24px; }
QStatusBar::item { border: none; }
QProgressBar { background: #DCE3EB; border: 1px solid #CBD5E1; border-radius: 3px; text-align: center; color: #1E293B; max-height: 14px; min-width: 130px; }
QProgressBar::chunk { background: #0D9488; border-radius: 2px; }
"""


def _name(widget, obj_name):
    if not widget.objectName():
        widget.setObjectName(obj_name)


def _lbl(text, obj_name=""):
    label = QLabel(text)
    if obj_name:
        label.setObjectName(obj_name)
    return label


def _row(items, margins=(0, 0, 0, 0), spacing=6):
    layout = QHBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    for item in items:
        if item is None:
            layout.addStretch(1)
        elif isinstance(item, tuple):
            layout.addWidget(item[0], item[1])
        else:
            layout.addWidget(item)
    return layout


def _wrap(label, obj_name):
    label.setObjectName(obj_name)
    label.setWordWrap(True)
    label.setMinimumWidth(80)
    label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)


def install_workspace(w, configure, open_image, log):
    app = QApplication.instance()
    if app is not None and STYLE not in app.styleSheet():
        app.setStyleSheet(STYLE)

    w.setMinimumSize(850, 580)
    w.resize(1200, 800)

    _name(open_image, "primary")
    _name(w.detail_title, "section")
    _name(w.count, "muted")
    _wrap(w.notice, "notice")
    _wrap(w.file_path, "pathBox")

    w.source.setMinimumWidth(140)
    w.volbox.setObjectName("volumeSelector")
    # The default menu delegate takes text colors from the dark toolbar combo.
    w.volbox.setItemDelegate(QStyledItemDelegate(w.volbox))
    w.volbox.setMinimumWidth(140)
    w.volbox.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.volbox.setMinimumContentsLength(14)
    w.address.setMinimumWidth(120)
    w.filter.setMinimumWidth(100)
    if not w.up.toolTip():
        w.up.setToolTip("返回上级目录")
    if not w.volbox.toolTip():
        w.volbox.setToolTip("选择 APFS 卷")
    if not w.export.toolTip():
        w.export.setToolTip("导出当前条目或属性")

    toolbar = QFrame()
    toolbar.setObjectName("toolbar")
    toolbar.setLayout(_row([open_image, configure, log, _lbl("镜像"), (w.source, 1), _lbl("卷"), w.volbox], (12, 8, 12, 8), 8))

    w.left = QFrame()
    w.left.setObjectName("pane")
    w.left.setMinimumWidth(340)
    w.files.setMinimumHeight(140)
    left_box = QVBoxLayout(w.left)
    left_box.setContentsMargins(10, 10, 10, 10)
    left_box.setSpacing(8)
    left_box.addWidget(_lbl("文件目录", "section"))
    left_box.addLayout(_row([w.up, _lbl("路径", "muted"), (w.address, 1), w.go]))
    left_box.addLayout(_row([w.back, (w.filter, 1), w.recursive, w.count]))
    left_box.addWidget(w.files, 1)

    w.right = QFrame()
    w.right.setObjectName("pane")
    w.right.setMinimumWidth(300)
    w.attrs.setMinimumHeight(90)
    w.tabs.setMinimumHeight(120)
    vsplit = QSplitter(Qt.Vertical)
    vsplit.setChildrenCollapsible(False)
    vsplit.addWidget(w.attrs)
    vsplit.addWidget(w.tabs)
    vsplit.setStretchFactor(0, 1)
    vsplit.setStretchFactor(1, 1)
    vsplit.setSizes([280, 280])

    right_box = QVBoxLayout(w.right)
    right_box.setContentsMargins(10, 10, 10, 10)
    right_box.setSpacing(8)
    right_box.addLayout(_row([w.detail_title, None, w.export]))
    right_box.addWidget(w.file_path)
    right_box.addWidget(vsplit, 1)

    hsplit = QSplitter(Qt.Horizontal)
    hsplit.setChildrenCollapsible(False)
    hsplit.addWidget(w.left)
    hsplit.addWidget(w.right)
    hsplit.setStretchFactor(0, 1)
    hsplit.setStretchFactor(1, 1)
    hsplit.setSizes([580, 580])

    body = QWidget()
    body.setObjectName("workspace")
    body_box = QVBoxLayout(body)
    body_box.setContentsMargins(10, 10, 10, 10)
    body_box.setSpacing(8)
    body_box.addWidget(w.notice)
    body_box.addWidget(hsplit, 1)

    central = QWidget()
    root = QVBoxLayout(central)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(0)
    root.addWidget(toolbar)
    root.addWidget(body, 1)
    w.setCentralWidget(central)

    sb = w.statusBar()
    sb.addWidget(w.status, 1)
    sb.addPermanentWidget(w.progress)
    sb.addPermanentWidget(w.cancel_button)
