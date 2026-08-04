import json

import pytest

from wanxiang_table.core.exceptions import WorkflowValidationError
from wanxiang_table.core.models import NodeSpec, Position
from wanxiang_table.core.workflow import Workflow


def make_workflow() -> Workflow:
    workflow = Workflow()
    workflow.add_node(NodeSpec("输入", "input.xlsx", Position(10, 20), {"path": "中文.xlsx"}))
    workflow.add_node(NodeSpec("筛选", "filter.equals", Position(200, 20), {"column": "状态", "value": "完成"}))
    workflow.add_node(NodeSpec("导出", "export.xlsx", Position(400, 20), {"path": "结果.xlsx"}))
    workflow.add_edge("输入", "筛选", "e1")
    workflow.add_edge("筛选", "导出", "e2")
    return workflow


def test_json_round_trip_preserves_unicode_and_positions(tmp_path) -> None:
    path = tmp_path / "流程.json"
    make_workflow().save(path)
    text = path.read_text(encoding="utf-8")
    loaded = Workflow.load(path)

    assert "中文.xlsx" in text
    assert loaded.to_dict() == json.loads(text)


@pytest.mark.parametrize(
    "source,target,message",
    [("输入", "输入", "自身"), ("导出", "输入", "环路")],
)
def test_illegal_edges_are_rejected(source, target, message) -> None:
    workflow = make_workflow()
    with pytest.raises(WorkflowValidationError, match=message):
        workflow.add_edge(source, target)


def test_second_incoming_edge_is_rejected() -> None:
    workflow = make_workflow()
    workflow.add_node(NodeSpec("输入2", "input.xlsx"))
    with pytest.raises(WorkflowValidationError, match="只能连接一次"):
        workflow.add_edge("输入2", "筛选")


def test_multi_input_edges_are_unique_per_target_port() -> None:
    workflow = Workflow(
        [
            NodeSpec("左", "input.xlsx"),
            NodeSpec("左2", "input.xlsx"),
            NodeSpec("右", "input.xlsx"),
            NodeSpec("连接", "join.left"),
        ]
    )
    workflow.add_edge("左", "连接", target_port="left")
    workflow.add_edge("右", "连接", target_port="right")

    assert [(edge.target_port, edge.source) for edge in workflow.incoming_edges("连接")] == [("left", "左"), ("right", "右")]
    with pytest.raises(WorkflowValidationError, match="只能连接一次"):
        workflow.add_edge("左2", "连接", target_port="left")


def test_corrupt_schema_is_rejected() -> None:
    with pytest.raises(WorkflowValidationError, match="版本"):
        Workflow.from_dict({"schema_version": 99, "nodes": [], "edges": []})
