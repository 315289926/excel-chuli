from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsItem


class PortItem(QGraphicsEllipseItem):
    def __init__(self, node_item: QGraphicsItem, port_type: str, port_name: str = "in") -> None:
        super().__init__(-7, -7, 14, 14, node_item)
        self.node_item = node_item
        self.port_type = port_type
        self.port_name = port_name
        self.setBrush(QBrush(Qt.GlobalColor.white))
        self.setPen(QPen(QColor("#2563EB"), 2))
        labels = {"left": "左表输入端口", "right": "右表输入端口", "in": "输入端口", "out": "输出端口"}
        self.setToolTip(labels.get(port_name, "输入端口" if port_type == "input" else "输出端口"))
        self.setZValue(3)

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        canvas = self.scene()
        if canvas is not None and hasattr(canvas, "port_clicked"):
            canvas.port_clicked(self)
            event.accept()
            return
        super().mousePressEvent(event)
