"""程序入口。运行：python main.py"""

import sys

from PySide6.QtWidgets import QApplication

from phonetool.ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("手机号数据去重过滤工具")
    app.setOrganizationName("PhoneTool")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
