import pytest

from wanxiang_table.app.controller import ApplicationController
from wanxiang_table.core.context import ExecutionContext
from wanxiang_table.core.events import RunStatus
from wanxiang_table.core.executor import ExecutionReport
from wanxiang_table.core.exceptions import WorkflowValidationError
from wanxiang_table.core.models import EdgeSpec, NodeSpec
from wanxiang_table.core.workflow import Workflow


def test_loading_unknown_node_type_does_not_replace_current_workflow() -> None:
    controller = ApplicationController()
    original = controller.workflow

    with pytest.raises(WorkflowValidationError, match="未知节点类型"):
        controller.replace_workflow(Workflow([NodeSpec("unknown", "plugin.future")]))

    assert controller.workflow is original


def test_loading_invalid_port_direction_does_not_replace_workflow() -> None:
    controller = ApplicationController()
    original = controller.workflow
    invalid = Workflow(
        [NodeSpec("input", "input.xlsx"), NodeSpec("filter", "filter.equals")],
        [EdgeSpec("edge", "input", "filter", source_port="in", target_port="out")],
    )

    with pytest.raises(WorkflowValidationError, match="out → in"):
        controller.replace_workflow(invalid)

    assert controller.workflow is original


def test_loading_export_to_input_is_rejected_before_replace() -> None:
    controller = ApplicationController()
    original = controller.workflow
    invalid = Workflow(
        [NodeSpec("input", "input.xlsx"), NodeSpec("export", "export.xlsx")],
        [EdgeSpec("edge", "export", "input")],
    )

    with pytest.raises(WorkflowValidationError, match="输入节点不能有上游"):
        controller.replace_workflow(invalid)

    assert controller.workflow is original


def test_loading_malformed_header_row_is_rejected() -> None:
    controller = ApplicationController()

    with pytest.raises(WorkflowValidationError, match="header_row"):
        controller.replace_workflow(Workflow([NodeSpec("input", "input.xlsx", config={"header_row": "x"})]))


def test_invalidating_a_node_clears_it_and_its_descendants_only() -> None:
    controller = ApplicationController()
    controller.workflow = Workflow(
        [NodeSpec("input", "input.xlsx"), NodeSpec("clean", "filter.equals"), NodeSpec("output", "export.xlsx")],
        [EdgeSpec("e1", "input", "clean"), EdgeSpec("e2", "clean", "output")],
    )
    context = ExecutionContext()
    context.status = {node.id: RunStatus.SUCCESS for node in controller.workflow.nodes}
    context.results = {node.id: object() for node in controller.workflow.nodes}  # type: ignore[assignment]
    controller.last_report = ExecutionReport(RunStatus.SUCCESS, context, 0)

    affected = controller.invalidate_results("clean")

    assert affected == {"clean", "output"}
    assert set(context.results) == {"input"}
    assert set(context.status) == {"input"}
