from __future__ import annotations

from typing import Any

import pandas as pd
from pandas.api.types import is_scalar
from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QTableView, QVBoxLayout, QWidget

from wanxiang_table.data.table_data import TableData


class DataFrameTableModel(QAbstractTableModel):
    def __init__(self) -> None:
        super().__init__()
        self.frame = pd.DataFrame()

    def set_frame(self, frame: pd.DataFrame) -> None:
        self.beginResetModel()
        self.frame = frame
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:  # type: ignore[no-untyped-def]
        return 0 if parent.isValid() else len(self.frame.index)

    def columnCount(self, parent=QModelIndex()) -> int:  # type: ignore[no-untyped-def]
        return 0 if parent.isValid() else len(self.frame.columns)

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole) -> Any:  # type: ignore[no-untyped-def]
        if not index.isValid():
            return None
        value = self.frame.iat[index.row(), index.column()]
        missing = bool(pd.isna(value)) if is_scalar(value) else False
        if role == Qt.ItemDataRole.DisplayRole:
            if missing:
                return "∅"
            text = str(value)
            return text[:500] + ("…" if len(text) > 500 else "")
        if role == Qt.ItemDataRole.BackgroundRole and missing:
            return QColor("#fff7ed")
        if role == Qt.ItemDataRole.ToolTipRole:
            return str(value)
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role=Qt.ItemDataRole.DisplayRole) -> Any:  # type: ignore[no-untyped-def]
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        return str(self.frame.columns[section]) if orientation == Qt.Orientation.Horizontal else str(section + 1)


class PreviewWidget(QWidget):
    def __init__(self, page_size: int = 100) -> None:
        super().__init__()
        self.table_data: TableData | None = None
        self.page = 1
        self.page_size = page_size
        self.model = DataFrameTableModel()
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(False)
        self.summary = QLabel("暂无数据")
        self.previous = QPushButton("上一页")
        self.next = QPushButton("下一页")
        self.previous.clicked.connect(self.previous_page)
        self.next.clicked.connect(self.next_page)
        controls = QHBoxLayout()
        controls.addWidget(self.summary)
        controls.addStretch(1)
        controls.addWidget(self.previous)
        controls.addWidget(self.next)
        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.table)
        self._refresh()

    def set_data(self, data: TableData | None) -> None:
        self.table_data = data
        self.page = 1
        self._refresh()

    def previous_page(self) -> None:
        if self.page > 1:
            self.page -= 1
            self._refresh()

    def next_page(self) -> None:
        if self.table_data and self.page * self.page_size < self.table_data.row_count():
            self.page += 1
            self._refresh()

    def _refresh(self) -> None:
        if self.table_data is None:
            self.model.set_frame(pd.DataFrame())
            self.summary.setText("暂无数据")
            self.previous.setEnabled(False)
            self.next.setEnabled(False)
            return
        frame = self.table_data.preview_page(self.page, self.page_size, mask_sensitive=True)
        self.model.set_frame(frame)
        total = self.table_data.row_count()
        self.summary.setText(f"总计 {total} 行 · 第 {self.page} 页 · 当前 {len(frame)} 行 · 敏感字段已脱敏")
        self.previous.setEnabled(self.page > 1)
        self.next.setEnabled(self.page * self.page_size < total)
