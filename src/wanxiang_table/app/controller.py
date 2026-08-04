from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

from wanxiang_table.core.events import ExecutionEvent
from wanxiang_table.core.exceptions import WorkflowValidationError
from wanxiang_table.core.executor import ExecutionReport, Executor
from wanxiang_table.core.operator_models import OperatorResult
from wanxiang_table.core.workflow import Workflow
from wanxiang_table.data.table_data import TableData


class ApplicationController:
    def __init__(self) -> None:
        self.workflow = Workflow()
        self.executor = Executor()
        self.last_report: ExecutionReport | None = None

    def new_workflow(self) -> Workflow:
        self.workflow = Workflow()
        self.last_report = None
        return self.workflow

    def replace_workflow(self, workflow: Workflow) -> None:
        workflow.validate_edges()
        for node in workflow.nodes:
            if not self.executor.registry.supports(node.type):
                raise WorkflowValidationError(f"未知节点类型：{node.type}")
            predecessors = workflow.predecessors(node.id)
            if node.type == "input.xlsx" and predecessors:
                raise WorkflowValidationError("输入节点不能有上游连接")
            if node.type == "export.xlsx" and any(edge.source == node.id for edge in workflow.edges):
                raise WorkflowValidationError("导出节点不能有下游连接")
            self.executor.registry.validate_config_shape(node.type, node.config)
        self.workflow = workflow
        self.last_report = None

    def save(self, path: str | Path) -> None:
        self.workflow.save(path)

    def load(self, path: str | Path) -> Workflow:
        loaded = Workflow.load(path)
        self.replace_workflow(loaded)
        return loaded

    def run(
        self,
        event_sink: Callable[[ExecutionEvent], None] | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> ExecutionReport:
        self.last_report = self.executor.run(self.workflow, event_sink, cancel_requested)
        return self.last_report

    def run_until(self, node_id: str, event_sink: Callable[[ExecutionEvent], None] | None = None) -> OperatorResult | None:
        self.workflow.node(node_id)
        required: set[str] = set()

        def include(current: str) -> None:
            if current in required:
                return
            required.add(current)
            for predecessor in self.workflow.predecessors(current):
                include(predecessor)

        include(node_id)
        nodes = [deepcopy(node) for node in self.workflow.nodes if node.id in required]
        edges = [deepcopy(edge) for edge in self.workflow.edges if edge.source in required and edge.target in required]
        report = self.executor.run(Workflow(nodes, edges), event_sink)
        if report.error:
            return None
        if self.last_report is None:
            self.last_report = report
        else:
            self.last_report.context.results.update(report.context.results)
            self.last_report.context.operator_results.update(report.context.operator_results)
            self.last_report.context.status.update(report.context.status)
        return report.context.operator_results.get(node_id)

    def operator_result(self, node_id: str) -> OperatorResult | None:
        if self.last_report is None:
            return None
        return self.last_report.context.operator_results.get(node_id)

    def invalidate_results(self, node_id: str | None = None) -> set[str]:
        if self.last_report is None:
            return set()
        affected = {node.id for node in self.workflow.nodes} if node_id is None else {node_id}
        if node_id is not None:
            changed = True
            while changed:
                changed = False
                for edge in self.workflow.edges:
                    if edge.source in affected and edge.target not in affected:
                        affected.add(edge.target)
                        changed = True
        for current in affected:
            self.last_report.context.results.pop(current, None)
            self.last_report.context.operator_results.pop(current, None)
            self.last_report.context.status.pop(current, None)
        return affected

    def preview_data(self, node_id: str, kind: str = "output") -> TableData | None:
        if self.last_report is None:
            return None
        if kind == "input":
            predecessors = self.workflow.predecessors(node_id)
            return self.last_report.context.results.get(predecessors[0]) if predecessors else None
        result = self.last_report.context.operator_results.get(node_id)
        if result is None:
            return None
        return result.rejected if kind == "rejected" else result.data

    def preview_inputs(self, node_id: str) -> dict[str, TableData] | None:
        if self.last_report is None:
            return None
        return {
            edge.target_port: self.last_report.context.results[edge.source]
            for edge in self.workflow.incoming_edges(node_id)
            if edge.source in self.last_report.context.results
        }
