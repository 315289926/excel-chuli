from __future__ import annotations

from PySide6.QtCore import QByteArray, QMimeData, Qt
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QLabel, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from wanxiang_table.operators.registry import default_registry


NODE_MIME_TYPE = "application/x-wanxiang-node"
class NodeList(QListWidget):
    def startDrag(self, supported_actions) -> None:  # type: ignore[no-untyped-def]
        item = self.currentItem()
        if item is None or not item.data(Qt.ItemDataRole.UserRole):
            return
        mime = QMimeData()
        mime.setData(NODE_MIME_TYPE, QByteArray(item.data(Qt.ItemDataRole.UserRole).encode("utf-8")))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


class Toolbox(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        title = QLabel("节点库")
        title.setProperty("role", "sectionTitle")
        layout.addWidget(title)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索算子…")
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.list = NodeList()
        self.list.setObjectName("nodeList")
        self.list.setDragEnabled(True)
        registry = default_registry()
        categories = [
            ("input", "数据源"),
            ("data-preparation", "数据准备"),
            ("data-cleaning", "数据清洗"),
            ("data-join", "数据关联"),
            ("data-aggregate", "数据聚合"),
            ("output", "数据输出"),
        ]
        for category, category_label in categories:
            header = QListWidgetItem(category_label)
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            header.setData(Qt.ItemDataRole.UserRole + 1, "header")
            self.list.addItem(header)
            for definition in registry.definitions():
                if definition.category != category:
                    continue
                item = QListWidgetItem(definition.name)
                item.setToolTip(definition.description)
                item.setData(Qt.ItemDataRole.UserRole, definition.type)
                item.setData(Qt.ItemDataRole.UserRole + 1, f"{definition.name} {definition.description}".lower())
                self.list.addItem(item)
        layout.addWidget(self.list)
        hint = QLabel("拖到画布；点击端口连线\n双击节点配置")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #64748b;")
        layout.addWidget(hint)

    def _filter(self, text: str) -> None:
        query = text.strip().lower()
        for index in range(self.list.count()):
            item = self.list.item(index)
            marker = item.data(Qt.ItemDataRole.UserRole + 1) or ""
            if marker == "header":
                item.setHidden(bool(query))
            else:
                item.setHidden(bool(query) and query not in marker)
