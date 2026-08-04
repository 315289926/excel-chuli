from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsPathItem

from wanxiang_table.canvas.port_item import PortItem
from wanxiang_table.core.models import EdgeSpec


class EdgeItem(QGraphicsPathItem):
    def __init__(self, spec: EdgeSpec, source_port: PortItem, target_port: PortItem) -> None:
        super().__init__()
        self.spec = spec
        self.source_port = source_port
        self.target_port = target_port
        self.setPen(QPen(QColor("#94A3B8"), 3))
        self.setZValue(1)
        self.update_path()

    def update_path(self) -> None:
        source = self.source_port.mapToScene(QPointF(0, 0))
        target = self.target_port.mapToScene(QPointF(0, 0))
        self.setPath(connection_path(source, target))


class PreviewEdgeItem(QGraphicsPathItem):
    """Temporary connection shown while the user is choosing an input port."""

    def __init__(self, source_port: PortItem, target: QPointF) -> None:
        super().__init__()
        self.source_port = source_port
        self.target = target
        self.setPen(QPen(QColor("#2563EB"), 3, Qt.PenStyle.DashLine))
        self.setZValue(4)
        self.update_path()

    def set_target(self, target: QPointF) -> None:
        self.target = target
        self.update_path()

    def update_path(self) -> None:
        source = self.source_port.mapToScene(QPointF(0, 0))
        self.setPath(connection_path(source, self.target))


def connection_path(source: QPointF, target: QPointF) -> QPainterPath:
    distance = max(60.0, abs(target.x() - source.x()) * 0.5)
    path = QPainterPath(source)
    path.cubicTo(source.x() + distance, source.y(), target.x() - distance, target.y(), target.x(), target.y())
    return path
