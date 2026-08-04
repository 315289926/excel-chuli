from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter

from wanxiang_table.core.context import ExecutionContext
from wanxiang_table.core.events import EventType, ExecutionEvent, RunStatus
from wanxiang_table.core.exceptions import NodeExecutionError, WorkflowValidationError
from wanxiang_table.core.workflow import Workflow
from wanxiang_table.operators.registry import NodeRegistry, default_registry


EventSink = Callable[[ExecutionEvent], None]
CancelRequested = Callable[[], bool]


@dataclass(slots=True)
class ExecutionReport:
    status: RunStatus
    context: ExecutionContext
    elapsed_seconds: float
    error: NodeExecutionError | None = None


class Executor:
    def __init__(self, registry: NodeRegistry | None = None) -> None:
        self.registry = registry or default_registry()

    def validate(self, workflow: Workflow) -> None:
        if not workflow.nodes:
            raise WorkflowValidationError("工作流为空")
        workflow.validate_edges()
        by_id = {node.id: node for node in workflow.nodes}
        for node in workflow.nodes:
            if not self.registry.supports(node.type):
                raise WorkflowValidationError(f"未知节点类型：{node.type}")
            predecessors = workflow.predecessors(node.id)
            if node.type == "input.xlsx" and predecessors:
                raise WorkflowValidationError("输入节点不能有上游连接")
            if node.type == "input.xlsx" and node.config.get("_enabled", True) is False:
                raise WorkflowValidationError("输入节点不能被禁用")
            incoming = workflow.incoming_edges(node.id)
            expected_ports = self.registry.input_ports(node.type)
            if node.type != "input.xlsx":
                incoming_ports = {edge.target_port for edge in incoming}
                if node.type == "join.left" and "right_path" in node.config:
                    if len(incoming) not in {0, 1} or (incoming and incoming[0].target_port not in {"in", "left"}):
                        raise WorkflowValidationError(f"节点 {node.id} 的左连接输入端口无效")
                elif incoming_ports != set(expected_ports):
                    required = "、".join(expected_ports)
                    raise WorkflowValidationError(f"节点 {node.id} 必须连接输入端口：{required}")
            if node.type == "export.xlsx" and any(edge.source == node.id for edge in workflow.edges):
                raise WorkflowValidationError("导出节点不能有下游连接")
        if not any(node.type == "input.xlsx" for node in by_id.values()):
            raise WorkflowValidationError("工作流缺少输入节点")

    def run(
        self,
        workflow: Workflow,
        event_sink: EventSink | None = None,
        cancel_requested: CancelRequested | None = None,
    ) -> ExecutionReport:
        sink = event_sink or (lambda _event: None)
        should_cancel = cancel_requested or (lambda: False)
        context = ExecutionContext()
        started = perf_counter()
        current_node_id = "workflow"
        try:
            self.validate(workflow)
            ordered_nodes = workflow.topological_order()
            node_count = len(ordered_nodes)
            for index, node_id in enumerate(ordered_nodes):
                if should_cancel():
                    context.status[node_id] = RunStatus.STOPPED
                    context.logs.append(f"{node_id} 执行前已停止")
                    sink(ExecutionEvent(EventType.RUN_STOPPED, node_id, "用户已停止工作流", round(index / node_count * 100)))
                    return ExecutionReport(RunStatus.STOPPED, context, perf_counter() - started)
                current_node_id = node_id
                node = workflow.node(node_id)
                context.status[node_id] = RunStatus.RUNNING
                sink(ExecutionEvent(EventType.NODE_STARTED, node_id, f"开始执行 {node.type}", round(index / node_count * 100)))
                incoming = workflow.incoming_edges(node_id)
                if node.type == "join.left" and {edge.target_port for edge in incoming} == {"left", "right"}:
                    input_data = {edge.target_port: context.results[edge.source] for edge in incoming}
                else:
                    input_data = context.results[incoming[0].source] if incoming else None
                runtime = self.registry.create(node.type, node.id, node.config)
                operator_result = runtime.run(input_data, enabled=bool(node.config.get("_enabled", True)))
                context.operator_results[node_id] = operator_result
                result = operator_result.data
                context.results[node_id] = result
                disabled = node.config.get("_enabled", True) is False
                context.status[node_id] = RunStatus.DISABLED if disabled else RunStatus.SUCCESS
                stats = operator_result.statistics
                message = (
                    "已禁用：数据透传"
                    if disabled
                    else f"完成：{stats.input_row_count} → {stats.output_row_count} 行，影响 {stats.affected_row_count} 行"
                )
                context.logs.append(f"{node_id} {message}")
                sink(ExecutionEvent(EventType.NODE_FINISHED, node_id, message, round((index + 1) / node_count * 100)))
            return ExecutionReport(RunStatus.SUCCESS, context, perf_counter() - started)
        except NodeExecutionError as exc:
            context.status[exc.node_id] = RunStatus.FAILED
            context.logs.append(f"{exc.node_id} 失败：{exc.message}")
            sink(ExecutionEvent(EventType.NODE_ERROR, exc.node_id, exc.message))
            return ExecutionReport(RunStatus.FAILED, context, perf_counter() - started, exc)
        except WorkflowValidationError as exc:
            error = NodeExecutionError("workflow", str(exc))
            context.status["workflow"] = RunStatus.FAILED
            context.logs.append(f"workflow 失败：{exc}")
            sink(ExecutionEvent(EventType.NODE_ERROR, "workflow", str(exc)))
            return ExecutionReport(RunStatus.FAILED, context, perf_counter() - started, error)
        except Exception as exc:
            error = NodeExecutionError(current_node_id, f"意外执行错误：{exc}")
            context.status[current_node_id] = RunStatus.FAILED
            context.logs.append(f"{current_node_id} 失败：{error.message}")
            sink(ExecutionEvent(EventType.NODE_ERROR, current_node_id, error.message))
            return ExecutionReport(RunStatus.FAILED, context, perf_counter() - started, error)
