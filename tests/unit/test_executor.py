import pandas as pd

from wanxiang_table.core.events import EventType, RunStatus
from wanxiang_table.core.executor import Executor
from wanxiang_table.core.models import NodeSpec
from wanxiang_table.core.workflow import Workflow
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.base import NodeRuntime
from wanxiang_table.operators.registry import NodeRegistry


class Source(NodeRuntime):
    def validate(self) -> None:
        pass

    def execute(self, data):  # type: ignore[no-untyped-def]
        return TableData(pd.DataFrame({"值": [1]}))


class PassThrough(NodeRuntime):
    def validate(self) -> None:
        pass

    def execute(self, data):  # type: ignore[no-untyped-def]
        return data


def test_executor_runs_in_topological_order() -> None:
    registry = NodeRegistry()
    registry.register("input.xlsx", Source)
    registry.register("filter.equals", PassThrough)
    registry.register("export.xlsx", PassThrough)
    workflow = Workflow([NodeSpec("out", "export.xlsx"), NodeSpec("in", "input.xlsx"), NodeSpec("filter", "filter.equals")])
    workflow.add_edge("in", "filter")
    workflow.add_edge("filter", "out")
    events = []

    report = Executor(registry).run(workflow, events.append)

    assert report.status == RunStatus.SUCCESS
    assert [event.node_id for event in events if event.type == EventType.NODE_STARTED] == ["in", "filter", "out"]


def test_executor_returns_failed_report_for_incomplete_workflow() -> None:
    report = Executor().run(Workflow([NodeSpec("filter", "filter.equals", config={"column": "状态", "value": "完成"})]))

    assert report.status == RunStatus.FAILED
    assert report.error is not None
    assert report.error.node_id == "workflow"


def test_executor_reports_progress_and_stops_between_nodes() -> None:
    registry = NodeRegistry()
    registry.register("input.xlsx", Source)
    registry.register("filter.equals", PassThrough)
    workflow = Workflow([NodeSpec("in", "input.xlsx"), NodeSpec("filter", "filter.equals")])
    workflow.add_edge("in", "filter")
    events = []

    report = Executor(registry).run(
        workflow,
        events.append,
        cancel_requested=lambda: any(event.type == EventType.NODE_FINISHED for event in events),
    )

    assert report.status == RunStatus.STOPPED
    assert report.context.status["in"] == RunStatus.SUCCESS
    assert report.context.status["filter"] == RunStatus.STOPPED
    assert [event.progress_percent for event in events] == [0, 50, 50]
    assert events[-1].type == EventType.RUN_STOPPED


def test_executor_routes_inputs_by_target_port(tmp_path) -> None:  # type: ignore[no-untyped-def]
    left_path = tmp_path / "left.xlsx"
    right_path = tmp_path / "right.xlsx"
    pd.DataFrame({"客户ID": [2, 3], "金额": [10, 20]}).to_excel(left_path, index=False)
    pd.DataFrame({"客户ID": [1, 2], "等级": ["金", "银"]}).to_excel(right_path, index=False)
    workflow = Workflow(
        [
            NodeSpec("左", "input.xlsx", config={"path": str(left_path), "sheet": "Sheet1", "header_row": 1}),
            NodeSpec("右", "input.xlsx", config={"path": str(right_path), "sheet": "Sheet1", "header_row": 1}),
            NodeSpec("连接", "join.left", config={"left_key": "客户ID", "right_key": "客户ID"}),
        ]
    )
    workflow.add_edge("左", "连接", target_port="left")
    workflow.add_edge("右", "连接", target_port="right")

    report = Executor().run(workflow)

    assert report.status == RunStatus.SUCCESS
    values = report.context.results["连接"].df["等级"].tolist()
    assert values[0] == "银"
    assert pd.isna(values[1])
