from pathlib import Path

import pandas as pd

from wanxiang_table.app.controller import ApplicationController
from wanxiang_table.core.events import RunStatus
from wanxiang_table.core.executor import Executor
from wanxiang_table.core.models import NodeSpec
from wanxiang_table.core.workflow import Workflow


def test_saved_cleaning_pipeline_runs_end_to_end(tmp_path: Path) -> None:
    source_path = tmp_path / "清洗测试数据.xlsx"
    output_path = tmp_path / "清洗结果.xlsx"
    workflow_path = tmp_path / "清洗流程.json"
    pd.DataFrame(
        {
            "编号": [1, 1, 2, 3],
            "手机号": ["+86 138-0000-0000", "138 0000 0000", "错误号码", "139-0000-0000"],
            "性别": ["1", "1", "9", "2"],
            "金额": ["10", "12", "", "20"],
            "备注": ["首条", "重复", "空金额", "正常"],
        }
    ).to_excel(source_path, sheet_name="原始数据", index=False)

    nodes = [
        NodeSpec("input", "input.xlsx", config={"path": str(source_path), "sheet": "原始数据", "header_row": 1}),
        NodeSpec("select", "clean.select_columns", config={"fields": ["编号", "手机号", "性别", "金额"], "mode": "keep"}),
        NodeSpec("missing", "clean.missing_values", config={"fields": ["金额"], "method": "fill_fixed", "value": "0"}),
        NodeSpec("cast", "clean.cast", config={"conversions": [{"field": "金额", "type": "number"}], "error_strategy": "record"}),
        NodeSpec("filter", "clean.filter", config={"group": {"logic": "AND", "conditions": [{"field": "金额", "operator": ">=", "value": 10}]}, "mode": "keep"}),
        NodeSpec("dedup", "clean.deduplicate", config={"fields": ["编号"], "keep": "last"}),
        NodeSpec("map", "clean.map_values", config={"field": "性别", "mapping": {"1": "男", "2": "女"}, "unmatched": "keep"}),
        NodeSpec("standardize", "clean.standardize", config={"field": "手机号", "kind": "phone", "invalid": "mark", "options": {"length": 11}}),
        NodeSpec("validate", "clean.validate", config={"rules": [{"id": "phone", "field": "手机号", "type": "regex", "value": r"^1\d{10}$"}], "output": "all"}),
        NodeSpec("export", "export.xlsx", config={"path": str(output_path), "sheet": "结果"}),
    ]
    workflow = Workflow(nodes)
    for source, target in zip(nodes, nodes[1:]):
        workflow.add_edge(source.id, target.id)
    workflow.save(workflow_path)

    controller = ApplicationController()
    loaded = controller.load(workflow_path)
    report = Executor().run(loaded)
    exported = pd.read_excel(output_path, sheet_name="结果")

    assert report.status == RunStatus.SUCCESS
    assert exported["编号"].tolist() == [1, 3]
    assert exported["手机号"].tolist() == [13800000000, 13900000000]
    assert exported["性别"].tolist() == ["男", "女"]
    assert exported["validation_passed"].tolist() == [True, True]
    assert set(report.context.operator_results) == {node.id for node in nodes}
    assert report.context.operator_results["filter"].statistics.removed_row_count == 1
    assert loaded.to_dict()["schema_version"] == 1

