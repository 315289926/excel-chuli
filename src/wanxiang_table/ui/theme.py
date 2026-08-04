from __future__ import annotations

from PySide6.QtWidgets import QApplication


# Neutral blue is the product color: calm enough for long data-cleaning sessions,
# with amber/red reserved for active and destructive states.
APP_STYLESHEET = """
QWidget {
    color: #0F172A;
    font-family: "Noto Sans CJK SC", "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 10pt;
}
QMainWindow, QDialog { background: #F8FAFC; }
QMenuBar#mainMenuBar {
    background: #FFFFFF;
    color: #0F172A;
    border-bottom: 1px solid #DBEAFE;
    padding: 3px 8px;
}
QMenuBar#mainMenuBar::item { padding: 7px 12px; border-radius: 5px; }
QMenuBar#mainMenuBar::item:selected { background: #EFF6FF; color: #1E40AF; }
QMenu { background: #FFFFFF; border: 1px solid #DBEAFE; padding: 6px; }
QMenu::item { padding: 8px 28px 8px 12px; border-radius: 4px; }
QMenu::item:selected { background: #EFF6FF; color: #1E40AF; }
QToolBar#mainToolbar {
    background: #FFFFFF;
    border: 0;
    border-bottom: 1px solid #DBEAFE;
    spacing: 6px;
    padding: 8px 12px;
}
QToolBar#mainToolbar QToolButton {
    background: transparent;
    color: #334155;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 26px;
}
QToolBar#mainToolbar QToolButton:hover { background: #EFF6FF; color: #1E40AF; border-color: #BFDBFE; }
QToolBar#mainToolbar QToolButton:pressed { background: #DBEAFE; }
QPushButton {
    background: #FFFFFF;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 7px 14px;
    min-height: 20px;
}
QPushButton:hover { background: #EFF6FF; border-color: #93C5FD; color: #1E40AF; }
QPushButton:pressed { background: #DBEAFE; }
QPushButton:disabled { background: #F1F5F9; color: #94A3B8; border-color: #E2E8F0; }
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {
    background: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 9px;
    selection-background-color: #BFDBFE;
    selection-color: #0F172A;
}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QPlainTextEdit:hover { border-color: #93C5FD; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus { border: 2px solid #2563EB; padding: 5px 8px; }
QComboBox::drop-down { width: 28px; border: 0; border-left: 1px solid #E2E8F0; }
QComboBox QAbstractItemView { background: #FFFFFF; border: 1px solid #BFDBFE; selection-background-color: #DBEAFE; }
QCheckBox { spacing: 8px; padding: 5px 0; }
QCheckBox::indicator { width: 17px; height: 17px; }
QCheckBox::indicator:unchecked { border: 1px solid #94A3B8; border-radius: 4px; background: #FFFFFF; }
QCheckBox::indicator:checked { border: 1px solid #1E40AF; border-radius: 4px; background: #1E40AF; }
QTabWidget::pane { background: #FFFFFF; border: 1px solid #DBEAFE; border-radius: 6px; top: -1px; }
QTabBar::tab { background: transparent; color: #64748B; padding: 9px 14px; border-bottom: 2px solid transparent; }
QTabBar::tab:hover { color: #1E40AF; background: #F8FAFC; }
QTabBar::tab:selected { color: #1E40AF; font-weight: 600; border-bottom-color: #2563EB; }
QListWidget#nodeList {
    background: #FFFFFF;
    border: 1px solid #DBEAFE;
    border-radius: 8px;
    padding: 6px;
    outline: 0;
}
QListWidget#nodeList::item { padding: 8px 10px; margin: 2px 0; border-radius: 6px; }
QListWidget#nodeList::item:hover { background: #EFF6FF; color: #1E40AF; }
QListWidget#nodeList::item:selected { background: #DBEAFE; color: #1E3A8A; }
QTableView {
    background: #FFFFFF;
    alternate-background-color: #F8FAFC;
    border: 1px solid #DBEAFE;
    border-radius: 6px;
    gridline-color: #E2E8F0;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}
QHeaderView::section { background: #F1F5F9; color: #334155; border: 0; border-bottom: 1px solid #CBD5E1; padding: 8px; font-weight: 600; }
QSplitter::handle { background: #E2E8F0; }
QSplitter::handle:hover { background: #93C5FD; }
QStatusBar { background: #FFFFFF; color: #475569; border-top: 1px solid #DBEAFE; padding: 4px 10px; }
QPlainTextEdit#logPanel { background: #0F172A; color: #E2E8F0; border: 0; border-top: 1px solid #1E3A5F; border-radius: 0; font-family: "Cascadia Mono", "Consolas", monospace; font-size: 9pt; }
QScrollBar:vertical { background: #F1F5F9; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: #CBD5E1; min-height: 28px; border-radius: 6px; }
QScrollBar::handle:vertical:hover { background: #94A3B8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QLabel[role="sectionTitle"] { color: #1E3A8A; font-size: 14pt; font-weight: 700; }
QLabel[role="muted"] { color: #64748B; }
QLabel[role="success"] { color: #15803D; }
QLabel[role="error"] { color: #B91C1C; }
"""


def apply_theme(app: QApplication | None) -> None:
    if app is not None:
        app.setStyleSheet(APP_STYLESHEET)
