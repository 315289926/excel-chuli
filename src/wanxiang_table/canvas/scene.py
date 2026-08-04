from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGraphicsScene

from wanxiang_table.canvas.edge_item import EdgeItem, PreviewEdgeItem
from wanxiang_table.canvas.node_item import NodeItem
from wanxiang_table.canvas.port_item import PortItem
from wanxiang_table.core.events import RunStatus
from wanxiang_table.core.exceptions import WorkflowValidationError
from wanxiang_table.core.models import NodeSpec, Position
from wanxiang_table.core.operator_models import OperatorResult
from wanxiang_table.core.workflow import Workflow
from wanxiang_table.operators.registry import NodeRegistry, default_registry


class CanvasScene(QGraphicsScene):
    def __init__(self, workflow: Workflow | None = None, registry: NodeRegistry | None = None) -> None:
        super().__init__(QRectF(-4000, -3000, 8000, 6000))
        self.workflow = workflow or Workflow()
        self.registry = registry or default_registry()
        self.node_items: dict[str, NodeItem] = {}
        self.edge_items: dict[str, EdgeItem] = {}
        self.pending_port: PortItem | None = None
        self.preview_edge: PreviewEdgeItem | None = None
        self.message_handler: Callable[[str], None] = lambda _message: None
        self.edit_handler: Callable[[str], None] = lambda _node_id: None
        self.before_change_handler: Callable[[], None] = lambda: None
        self.workflow_changed_handler: Callable[[], None] = lambda: None
        self.load_workflow(self.workflow)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor("#F1F5F9"))
        grid = 24
        left = int(rect.left()) - int(rect.left()) % grid
        top = int(rect.top()) - int(rect.top()) % grid
        painter.setPen(QPen(QColor("#E2E8F0"), 1))
        x = left
        while x < rect.right():
            painter.drawLine(x, rect.top(), x, rect.bottom())
            x += grid
        y = top
        while y < rect.bottom():
            painter.drawLine(rect.left(), y, rect.right(), y)
            y += grid

    def load_workflow(self, workflow: Workflow) -> None:
        self.clear()
        self.workflow = workflow
        self.node_items.clear()
        self.edge_items.clear()
        self.pending_port = None
        self.preview_edge = None
        for node in workflow.nodes:
            self._add_node_item(node)
        for edge in workflow.edges:
            self._add_edge_item(edge)

    def add_node(self, type_name: str, position: QPointF) -> NodeSpec:
        self.before_change()
        node = NodeSpec(
            id=f"node-{uuid4().hex[:8]}",
            type=type_name,
            position=Position(position.x(), position.y()),
            config=self.registry.default_config(type_name),
        )
        self.workflow.add_node(node)
        self._add_node_item(node)
        self.workflow_changed_handler()
        return node

    def _add_node_item(self, node: NodeSpec) -> NodeItem:
        item = NodeItem(node, self.registry.input_ports(node.type))
        self.addItem(item)
        self.node_items[node.id] = item
        return item

    def _add_edge_item(self, edge) -> EdgeItem:  # type: ignore[no-untyped-def]
        source = self.node_items[edge.source].output_ports[edge.source_port]
        target = self.node_items[edge.target].input_ports.get(edge.target_port)
        if target is None and edge.target_port == "in" and "left" in self.node_items[edge.target].input_ports:
            target = self.node_items[edge.target].input_ports["left"]
        if target is None:
            raise WorkflowValidationError(f"节点 {edge.target} 没有输入端口：{edge.target_port}")
        item = EdgeItem(edge, source, target)
        self.addItem(item)
        self.edge_items[edge.id] = item
        return item

    def port_clicked(self, port: PortItem) -> None:
        if self.pending_port is None:
            if port.port_type != "output":
                self.message_handler("请先选择输出端口，再选择输入端口")
                return
            self.pending_port = port
            port.setBrush(Qt.GlobalColor.yellow)
            self.preview_edge = PreviewEdgeItem(port, port.mapToScene(QPointF(0, 0)))
            self.addItem(self.preview_edge)
            return
        source = self.pending_port
        source.setBrush(Qt.GlobalColor.white)
        self.pending_port = None
        if self.preview_edge is not None:
            self.removeItem(self.preview_edge)
            self.preview_edge = None
        if port.port_type != "input":
            self.message_handler("连线必须从输出端口指向输入端口")
            return
        try:
            self.before_change()
            edge = self.workflow.add_edge(
                source.node_item.spec.id,
                port.node_item.spec.id,
                source_port=source.port_name,
                target_port=port.port_name,
            )
        except WorkflowValidationError as exc:
            self.message_handler(str(exc))
            return
        self._add_edge_item(edge)
        self.workflow_changed_handler()

    def port_mouse_moved(self, position: QPointF) -> None:
        if self.preview_edge is not None:
            self.preview_edge.set_target(position)

    def cancel_pending_connection(self) -> None:
        if self.pending_port is not None:
            self.pending_port.setBrush(Qt.GlobalColor.white)
        self.pending_port = None
        if self.preview_edge is not None:
            self.removeItem(self.preview_edge)
            self.preview_edge = None

    def node_moved(self, _node: NodeItem) -> None:
        for edge in self.edge_items.values():
            edge.update_path()

    def edit_node(self, node_id: str) -> None:
        self.edit_handler(node_id)

    def before_change(self) -> None:
        self.before_change_handler()

    def selected_node_ids(self) -> list[str]:
        return [item.spec.id for item in self.selectedItems() if isinstance(item, NodeItem)]

    def remove_nodes(self, node_ids: list[str]) -> None:
        if not node_ids:
            return
        self.before_change()
        for node_id in node_ids:
            self.workflow.remove_node(node_id)
        self.load_workflow(self.workflow)
        self.workflow_changed_handler()

    def refresh_node(self, node_id: str) -> None:
        if node_id in self.node_items:
            self.node_items[node_id].update()

    def set_node_status(self, node_id: str, status: RunStatus) -> None:
        if node_id in self.node_items:
            self.node_items[node_id].set_status(status)

    def set_operator_result(self, node_id: str, result: OperatorResult | None) -> None:
        if node_id in self.node_items:
            self.node_items[node_id].set_operator_result(result)

    def clear_execution_state(self, node_ids: set[str] | None = None) -> None:
        targets = node_ids or set(self.node_items)
        for node_id in targets:
            if node_id in self.node_items:
                self.node_items[node_id].set_operator_result(None)
                self.node_items[node_id].set_status(RunStatus.READY)
