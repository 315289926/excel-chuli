from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from wanxiang_table.ui.main_window import MainWindow


def load_application_font(app: QApplication) -> str | None:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
    font_path = bundle_root / "resources" / "fonts" / "NotoSansCJKsc-Regular.otf"
    font_id = QFontDatabase.addApplicationFont(str(font_path))
    if font_id < 0:
        return None
    families = QFontDatabase.applicationFontFamilies(font_id)
    if not families:
        return None
    app.setFont(QFont(families[0], 10))
    return families[0]


def run() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("万象式表格处理平台")
    app.setOrganizationName("WanXiangTable")
    load_application_font(app)
    window = MainWindow()
    window.show()
    return app.exec()
