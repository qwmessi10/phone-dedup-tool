"""全局样式表（QSS）：现代简洁的浅色主题，深色侧边栏 + 圆角卡片 + 主题色按钮。"""

ACCENT = "#3b6ef6"
ACCENT_HOVER = "#2f5de0"
ACCENT_PRESSED = "#2851c9"

QSS = """
* {
    font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", "Helvetica Neue", sans-serif;
    font-size: 13px;
    color: #26303e;
}

QMainWindow, QWidget#content { background: #f3f5f9; }

/* ---------- 侧边栏 ---------- */
QWidget#sidebar { background: #20293a; }
QWidget#sidebar QLabel#appTitle {
    color: #ffffff;
    font-size: 17px;
    font-weight: 700;
    padding: 18px 20px 6px 20px;
}
QWidget#sidebar QLabel#appSub {
    color: #8b94a8;
    font-size: 11px;
    padding: 0 20px 14px 20px;
}
QPushButton#navBtn {
    text-align: left;
    padding: 11px 20px;
    border: none;
    border-radius: 8px;
    margin: 2px 12px;
    color: #b7c0d2;
    font-size: 14px;
    background: transparent;
}
QPushButton#navBtn:hover { background: #2c3648; color: #ffffff; }
QPushButton#navBtn:checked {
    background: #3b6ef6;
    color: #ffffff;
    font-weight: 600;
}
QWidget#sidebar QLabel#sideFooter {
    color: #6b7488;
    font-size: 11px;
    padding: 6px 20px 14px 20px;
}

/* ---------- 标题 ---------- */
QLabel#pageTitle { font-size: 20px; font-weight: 700; color: #1a2333; }
QLabel#pageDesc { color: #6b7488; font-size: 12px; }

/* ---------- 卡片 ---------- */
QFrame#card {
    background: #ffffff;
    border: 1px solid #e7ebf3;
    border-radius: 10px;
}
QLabel#cardTitle { font-size: 14px; font-weight: 600; color: #1a2333; }
QLabel#hint { color: #8a93a6; font-size: 12px; }

/* ---------- 输入控件 ---------- */
QLineEdit, QComboBox {
    background: #ffffff;
    border: 1px solid #d7dde8;
    border-radius: 6px;
    padding: 7px 10px;
    min-height: 18px;
    selection-background-color: #3b6ef6;
}
QLineEdit:focus, QComboBox:focus { border: 1px solid #3b6ef6; }
QLineEdit:disabled, QComboBox:disabled {
    background: #f0f2f6;
    color: #a0a8b8;
}
QLineEdit#dropEdit {
    border: 1px dashed #b9c2d4;
    background: #fafbfd;
    color: #8a93a6;
    padding: 9px 10px;
}

QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: #ffffff;
    border: 1px solid #d7dde8;
    selection-background-color: #eef2ff;
    selection-color: #26303e;
}

/* ---------- 列表 ---------- */
QListWidget {
    background: #ffffff;
    border: 1px solid #d7dde8;
    border-radius: 8px;
    padding: 4px;
    outline: none;
}
QListWidget::item {
    padding: 7px 8px;
    border-radius: 5px;
}
QListWidget::item:selected { background: #eef2ff; color: #26303e; }
QListWidget::item:hover { background: #f4f6fb; }

/* ---------- 按钮 ---------- */
QPushButton {
    background: #ffffff;
    border: 1px solid #d7dde8;
    border-radius: 7px;
    padding: 8px 16px;
    color: #33405a;
}
QPushButton:hover { background: #f4f6fb; border-color: #c4cddd; }
QPushButton:pressed { background: #e9edf5; }
QPushButton:disabled {
    background: #f0f2f6;
    color: #b3bac8;
    border-color: #e4e8f0;
}

QPushButton#primary {
    background: #3b6ef6;
    border: none;
    color: #ffffff;
    font-weight: 600;
    padding: 10px 22px;
}
QPushButton#primary:hover { background: #2f5de0; }
QPushButton#primary:pressed { background: #2851c9; }
QPushButton#primary:disabled { background: #b7c6f4; color: #f0f3ff; }

QPushButton#danger { color: #d93025; border-color: #f2c6c2; }
QPushButton#danger:hover { background: #fdf0ef; border-color: #eaa8a2; }

QPushButton#ghost {
    background: transparent;
    border: 1px solid #d7dde8;
    color: #55617a;
    padding: 8px 14px;
}

/* ---------- 复选框 / 单选框 ---------- */
QCheckBox { spacing: 8px; color: #33405a; }
QCheckBox::indicator {
    width: 17px; height: 17px;
    border: 1px solid #c4cddd; border-radius: 4px; background: #ffffff;
}
QCheckBox::indicator:hover { border-color: #3b6ef6; }
QCheckBox::indicator:checked { background: #3b6ef6; border-color: #3b6ef6; }
QRadioButton { spacing: 8px; color: #33405a; }
QRadioButton::indicator { width: 16px; height: 16px; }
QRadioButton::indicator:unchecked { border: 1px solid #c4cddd; border-radius: 9px; background: #ffffff; }
QRadioButton::indicator:checked { border: 5px solid #3b6ef6; border-radius: 9px; background: #ffffff; }

/* ---------- 进度条 ---------- */
QProgressBar {
    background: #e9edf5;
    border: none;
    border-radius: 6px;
    height: 8px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk { background: #3b6ef6; border-radius: 6px; }

/* ---------- 状态 ---------- */
QLabel#status { color: #6b7488; }
QLabel#statusSuccess { color: #1a9e5c; font-weight: 600; }
QLabel#statusError { color: #d93025; }

/* ---------- 滚动条 ---------- */
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #cdd5e2; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #b7c1d2; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #cdd5e2; border-radius: 5px; min-width: 30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
"""
