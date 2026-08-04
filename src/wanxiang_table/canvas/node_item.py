from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsObject

from wanxiang_table.canvas.port_item import PortItem
from wanxiang_table.core.events import RunStatus
from wanxiang_table.core.models import NodeSpec
from wanxiang_table.core.operator_models import OperatorResult
from wanxiang_table.operators.definitions import config_summary, definition_for


class NodeItem(QGraphicsObject):
    WIDTH = 180.0
    HEIGHT = 96.0

    def __init__(self, spec: NodeSpec, input_ports: tuple[str, ...] = ("in",)) -> None:
        super().__init__()
        self.spec = spec
        self.input_port_names = input_ports
        self.height = 120.0 if len(input_ports) > 1 else self.HEIGHT
        self.status = RunStatus.READY
        self.operator_result: OperatorResult | None = None
        self.input_ports = {name: PortItem(self, "input", name) for name in input_ports}
        self.input_port = self.input_ports.get("in") or next(iter(self.input_ports.values()))
        self.output_ports = {"out": PortItem(self, "output", "out")}
        self.output_port = self.output_ports["out"]
        if len(input_ports) == 1:
            self.input_port.setPos(0, self.height / 2)
        else:
            for index, name in enumerate(input_ports):
                self.input_ports[name].setPos(0, 42 + index * 38)
        self.output_port.setPos(self.WIDTH, self.height / 2)
        for port in self.input_ports.values():
            port.setVisible(spec.type != "input.xlsx")
        self.output_port.setVisible(spec.type != "export.xlsx")
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setPos(spec.position.x, spec.position.y)
        self.setZValue(2)

    def boundingRect(self) -> QRectF:
        return QRectF(-8, -8, self.WIDTH + 16, self.height + 16)

    def paint(self, painter: QPainter, option, widget=None) -> None:  # type: ignore[no-untyped-def]
        colors = {
            RunStatus.READY: "#64748B",
            RunStatus.RUNNING: "#D97706",
            RunStatus.SUCCESS: "#15803D",
            RunStatus.FAILED: "#DC2626",
            RunStatus.DISABLED: "#94A3B8",
            RunStatus.STOPPED: "#475569",
        }
        border = QColor("#2563EB") if self.isSelected() else QColor(colors[self.status])
        painter.setPen(QPen(border, 3 if self.isSelected() else 2))
        painter.setBrush(QBrush(QColor("#FFFFFF")))
        painter.drawRoundedRect(QRectF(0, 0, self.WIDTH, self.height), 10, 10)
        painter.setPen(Qt.GlobalColor.white)
        painter.setBrush(QBrush(QColor("#1E40AF")))
        painter.drawRoundedRect(QRectF(1, 1, self.WIDTH - 2, 30), 8, 8)
        painter.setPen(QPen(Qt.GlobalColor.white))
        painter.setFont(QFont(painter.font().family(), 10, QFont.Weight.Bold))
        painter.drawText(QRectF(12, 3, self.WIDTH - 24, 25), Qt.AlignmentFlag.AlignVCenter, definition_for(self.spec.type).name)
        painter.setPen(QPen(QColor("#475569")))
        painter.setFont(QFont(painter.font().family(), 8))
        summary = self._summary()
        painter.drawText(QRectF(12, 35, self.WIDTH - 24, 25), Qt.AlignmentFlag.AlignVCenter, summary)
        if len(self.input_port_names) > 1:
            painter.setPen(QPen(QColor("#64748B")))
            for name, port in self.input_ports.items():
                label = {"left": "左表", "right": "右表"}.get(name, name)
                painter.drawText(QRectF(10, port.y() - 10, 34, 20), Qt.AlignmentFlag.AlignVCenter, label)
        if self.operator_result is not None:
            stats = self.operator_result.statistics
            detail = f"{stats.input_row_count}→{stats.output_row_count} · {stats.execution_duration_ms:.0f}ms · 错{len(self.operator_result.errors)}"
            painter.setPen(QPen(QColor("#64748B")))
            painter.drawText(QRectF(12, self.height - 35, self.WIDTH - 24, 22), Qt.AlignmentFlag.AlignVCenter, detail)

    def _summary(self) -> str:
        return config_summary(self.spec.type, self.spec.config)

    def set_status(self, status: RunStatus) -> None:
        self.status = status
        self.update()

    def set_operator_result(self, result: OperatorResult | None) -> None:
        self.operator_result = result
        self.update()

    def mousePressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        canvas = self.scene()
        if event.button() == Qt.MouseButton.LeftButton and canvas is not None and hasattr(canvas, "before_change"):
            canvas.before_change()
        super().mousePressEvent(event)

    def itemChange(self, change, value):  # type: ignore[no-untyped-def]
        result = super().itemChange(change, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged and self.scene() is not None:
            position = self.pos()
            self.spec.position.x = position.x()
            self.spec.position.y = position.y()
            if hasattr(self.scene(), "node_moved"):
                self.scene().node_moved(self)
        return result

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        canvas = self.scene()
        if canvas is not None and hasattr(canvas, "edit_node"):
            canvas.edit_node(self.spec.id)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)
