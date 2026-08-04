from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QToolBar,
    QWidget,
    QVBoxLayout,
)

from wanxiang_table.app.controller import ApplicationController
from wanxiang_table.canvas.scene import CanvasScene
from wanxiang_table.canvas.view import CanvasView
from wanxiang_table.core.events import EventType, ExecutionEvent, RunStatus
from wanxiang_table.core.exceptions import WorkflowError
from wanxiang_table.core.models import NodeSpec, Position
from wanxiang_table.core.workflow import Workflow
from wanxiang_table.ui.dialogs import NodeConfigDialog
from wanxiang_table.ui.log_panel import LogPanel
from wanxiang_table.ui.toolbox import Toolbox
from wanxiang_table.ui.theme import apply_theme


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        apply_theme(QApplication.instance())
        self.setObjectName("mainWindow")
        self.controller = ApplicationController()
        self.current_path: Path | None = None
        self._undo_states: list[dict] = []
        self._redo_states: list[dict] = []
        self._restoring = False
        self._cancel_requested = False
        self.setWindowTitle("万象式表格处理平台 v6.0 · 数据清洗")
        self.resize(1280, 800)
        self.scene = CanvasScene(self.controller.workflow, self.controller.executor.registry)
        self.scene.message_handler = self._show_warning
        self.scene.edit_handler = self._edit_node
        self.scene.before_change_handler = self._record_snapshot
        self.scene.workflow_changed_handler = self._invalidate_all_results
        self.canvas = CanvasView(self.scene)
        self.toolbox = Toolbox()
        self.log_panel = LogPanel()
        self._build_layout()
        self._build_actions()
        self.statusBar().showMessage("READY")

    def _build_layout(self) -> None:
        horizontal = QSplitter(Qt.Orientation.Horizontal)
        horizontal.addWidget(self.toolbox)
        horizontal.addWidget(self.canvas)
        horizontal.setStretchFactor(1, 1)
        horizontal.setSizes([220, 1000])
        vertical = QSplitter(Qt.Orientation.Vertical)
        vertical.addWidget(horizontal)
        vertical.addWidget(self.log_panel)
        vertical.setSizes([650, 150])
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(vertical)
        self.setCentralWidget(container)

    def _build_actions(self) -> None:
        actions = {
            "new": QAction("新建", self, shortcut="Ctrl+N", triggered=self.new_workflow),
            "open": QAction("打开", self, shortcut="Ctrl+O", triggered=self.open_workflow),
            "save": QAction("保存", self, shortcut="Ctrl+S", triggered=self.save_workflow),
            "run": QAction("运行", self, shortcut="F5", triggered=self.run_workflow),
            "stop": QAction("停止", self, shortcut="Shift+F5", triggered=self.stop_workflow),
            "undo": QAction("撤销", self, shortcut="Ctrl+Z", triggered=self.undo),
            "redo": QAction("恢复", self, shortcut="Ctrl+Y", triggered=self.redo),
            "copy": QAction("复制节点", self, shortcut="Ctrl+D", triggered=self.copy_selected),
            "delete": QAction("删除节点", self, shortcut="Delete", triggered=self.delete_selected),
            "disable": QAction("启用/禁用", self, shortcut="Ctrl+E", triggered=self.toggle_selected),
        }
        self.menuBar().setObjectName("mainMenuBar")
        file_menu = self.menuBar().addMenu("文件")
        file_menu.addActions([actions["new"], actions["open"], actions["save"]])
        file_menu.addSeparator()
        file_menu.addAction("退出", self.close)
        edit_menu = self.menuBar().addMenu("编辑")
        edit_menu.addActions([actions["undo"], actions["redo"], actions["copy"], actions["delete"], actions["disable"]])
        run_menu = self.menuBar().addMenu("运行")
        run_menu.addActions([actions["run"], actions["stop"]])
        toolbar = QToolBar("主工具栏")
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.addActions([actions["new"], actions["open"], actions["save"], actions["run"], actions["stop"]])
        toolbar.addSeparator()
        toolbar.addActions([actions["undo"], actions["redo"], actions["copy"], actions["delete"], actions["disable"]])
        self.addToolBar(toolbar)

    def new_workflow(self) -> None:
        self._record_snapshot()
        workflow = self.controller.new_workflow()
        self.scene.load_workflow(workflow)
        self.current_path = None
        self.log_panel.clear()
        self.statusBar().showMessage("READY")

    def open_workflow(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "打开工作流", "", "工作流 (*.json)")
        if not path:
            return
        try:
            self._record_snapshot()
            workflow = self.controller.load(path)
        except WorkflowError as exc:
            self._show_error(str(exc))
            return
        self.scene.load_workflow(workflow)
        self.current_path = Path(path)
        self.statusBar().showMessage("已加载工作流")

    def save_workflow(self) -> None:
        path = str(self.current_path or "")
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "保存工作流", "workflow.json", "工作流 (*.json)")
        if not path:
            return
        try:
            self.controller.save(path)
        except WorkflowError as exc:
            self._show_error(str(exc))
            return
        self.current_path = Path(path)
        self.statusBar().showMessage("工作流已保存")

    def run_workflow(self) -> None:
        existing_outputs = [
            Path(node.config["path"])
            for node in self.controller.workflow.nodes
            if node.type == "export.xlsx" and node.config.get("_enabled", True) and node.config.get("path") and Path(node.config["path"]).exists()
        ]
        if existing_outputs:
            targets = "\n".join(str(path) for path in existing_outputs)
            answer = QMessageBox.question(self, "确认覆盖", f"以下输出文件已存在：\n{targets}\n\n是否全部覆盖？")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.log_panel.write("开始执行工作流")
        self.statusBar().showMessage("RUNNING")
        self.scene.clear_execution_state()
        self._cancel_requested = False
        report = self.controller.run(self._handle_event, lambda: self._cancel_requested)
        for node_id, result in report.context.operator_results.items():
            self.scene.set_operator_result(node_id, result)
            self.scene.set_node_status(node_id, report.context.status[node_id])
        self.statusBar().showMessage(f"{report.status.value} · {report.elapsed_seconds:.2f}s")
        if report.error:
            self._show_error(f"[{report.error.node_id}] {report.error.message}\n时间：{report.error.occurred_at}")

    def _handle_event(self, event: ExecutionEvent) -> None:
        status = {
            EventType.NODE_STARTED: RunStatus.RUNNING,
            EventType.NODE_FINISHED: RunStatus.SUCCESS,
            EventType.NODE_ERROR: RunStatus.FAILED,
            EventType.RUN_STOPPED: RunStatus.STOPPED,
        }[event.type]
        self.scene.set_node_status(event.node_id, status)
        self.statusBar().showMessage(f"{status.value} · {event.progress_percent}%")
        self.log_panel.write(f"{event.node_id} · {event.message} · {event.progress_percent}%")
        QCoreApplication.processEvents()

    def stop_workflow(self) -> None:
        self._cancel_requested = True
        self.statusBar().showMessage("正在安全停止…")

    def _edit_node(self, node_id: str) -> None:
        self._record_snapshot()
        node = self.controller.workflow.node(node_id)
        previous_config = deepcopy(node.config)
        dialog = NodeConfigDialog(
            node,
            self,
            registry=self.controller.executor.registry,
            result=self.controller.operator_result(node_id),
            input_data=self.controller.preview_inputs(node_id) or self.controller.preview_data(node_id, "input"),
            connected_input_ports={edge.target_port for edge in self.controller.workflow.incoming_edges(node_id)},
            run_callback=lambda: self._run_current(node_id),
        )
        accepted = bool(dialog.exec())
        if node.config != previous_config:
            affected = self.controller.invalidate_results(node_id)
            self.scene.clear_execution_state(affected)
        if accepted:
            self.scene.refresh_node(node_id)

    def _run_current(self, node_id: str):  # type: ignore[no-untyped-def]
        node = self.controller.workflow.node(node_id)
        if node.type == "export.xlsx" and node.config.get("path") and Path(node.config["path"]).exists():
            answer = QMessageBox.question(self, "确认覆盖", f"输出文件已存在：\n{node.config['path']}\n\n是否覆盖？")
            if answer != QMessageBox.StandardButton.Yes:
                return None
        affected = self.controller.invalidate_results(node_id)
        self.scene.clear_execution_state(affected)
        result = self.controller.run_until(node_id, self._handle_event)
        if result is not None:
            self.scene.set_operator_result(node_id, result)
            status = self.controller.last_report.context.status.get(node_id, RunStatus.SUCCESS) if self.controller.last_report else RunStatus.SUCCESS
            self.scene.set_node_status(node_id, status)
        return result

    def delete_selected(self) -> None:
        self.scene.remove_nodes(self.scene.selected_node_ids())

    def copy_selected(self) -> None:
        selected = self.scene.selected_node_ids()
        if not selected:
            return
        self._record_snapshot()
        for node_id in selected:
            source = self.controller.workflow.node(node_id)
            duplicate = NodeSpec(
                f"node-{uuid4().hex[:8]}",
                source.type,
                Position(source.position.x + 40, source.position.y + 40),
                deepcopy(source.config),
            )
            self.controller.workflow.add_node(duplicate)
        self.scene.load_workflow(self.controller.workflow)
        self._invalidate_all_results()

    def toggle_selected(self) -> None:
        selected = self.scene.selected_node_ids()
        if not selected:
            return
        if any(self.controller.workflow.node(node_id).type == "input.xlsx" for node_id in selected):
            self._show_warning("Excel 输入节点不能被禁用")
            return
        self._record_snapshot()
        self._invalidate_all_results()
        for node_id in selected:
            node = self.controller.workflow.node(node_id)
            node.config["_enabled"] = not bool(node.config.get("_enabled", True))
            self.scene.set_node_status(node_id, RunStatus.READY if node.config["_enabled"] else RunStatus.DISABLED)
            self.scene.refresh_node(node_id)

    def _invalidate_all_results(self) -> None:
        affected = self.controller.invalidate_results()
        self.scene.clear_execution_state(affected)

    def _record_snapshot(self) -> None:
        if self._restoring:
            return
        self._undo_states.append(deepcopy(self.controller.workflow.to_dict()))
        if len(self._undo_states) > 100:
            self._undo_states.pop(0)
        self._redo_states.clear()

    def undo(self) -> None:
        if not self._undo_states:
            return
        self._redo_states.append(deepcopy(self.controller.workflow.to_dict()))
        self._restore_snapshot(self._undo_states.pop())

    def redo(self) -> None:
        if not self._redo_states:
            return
        self._undo_states.append(deepcopy(self.controller.workflow.to_dict()))
        self._restore_snapshot(self._redo_states.pop())

    def _restore_snapshot(self, value: dict) -> None:  # type: ignore[no-untyped-def]
        self._restoring = True
        try:
            workflow = Workflow.from_dict(value)
            self.controller.replace_workflow(workflow)
            self.scene.load_workflow(workflow)
            self.statusBar().showMessage("已恢复画布状态")
        finally:
            self._restoring = False

    def _show_warning(self, message: str) -> None:
        QMessageBox.warning(self, "无法连接", message)

    def _show_error(self, message: str) -> None:
        QMessageBox.critical(self, "操作失败", message)
