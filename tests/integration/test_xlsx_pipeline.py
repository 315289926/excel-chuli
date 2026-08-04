from pathlib import Path

import pandas as pd

from wanxiang_table.core.events import RunStatus
from wanxiang_table.core.executor import Executor
from wanxiang_table.core.models import NodeSpec
from wanxiang_table.core.workflow import Workflow


def test_unicode_10000_row_xlsx_pipeline(tmp_path: Path) -> None:
    folder = tmp_path / "中文目录"
    folder.mkdir()
    source_path = folder / "订单.xlsx"
    output_path = folder / "已完成订单.xlsx"
    frame = pd.DataFrame({"订单号": range(10_000), "状态": ["完成" if i % 4 == 0 else "待办" for i in range(10_000)]})
    frame.to_excel(source_path, sheet_name="订单数据", index=False, engine="openpyxl")
    workflow = Workflow(
        [
            NodeSpec("input", "input.xlsx", config={"path": str(source_path), "sheet": "订单数据", "header_row": 1}),
            NodeSpec("filter", "filter.equals", config={"column": "状态", "value": "完成"}),
            NodeSpec("export", "export.xlsx", config={"path": str(output_path), "sheet": "结果"}),
        ]
    )
    workflow.add_edge("input", "filter")
    workflow.add_edge("filter", "export")

    report = Executor().run(workflow)
    exported = pd.read_excel(output_path, sheet_name="结果", engine="openpyxl")

    assert report.status == RunStatus.SUCCESS
    assert len(exported) == 2500
    assert exported.columns.tolist() == ["订单号", "状态"]
    assert set(exported["状态"]) == {"完成"}
    assert "Unnamed: 0" not in exported.columns


def test_empty_result_still_exports_headers(tmp_path: Path) -> None:
    source_path = tmp_path / "订单.xlsx"
    output_path = tmp_path / "空结果.xlsx"
    pd.DataFrame({"状态": ["待办"], "金额": [1]}).to_excel(source_path, index=False)
    workflow = Workflow(
        [
            NodeSpec("input", "input.xlsx", config={"path": str(source_path), "sheet": "Sheet1", "header_row": 1}),
            NodeSpec("filter", "filter.equals", config={"column": "状态", "value": "完成"}),
            NodeSpec("export", "export.xlsx", config={"path": str(output_path), "sheet": "结果"}),
        ]
    )
    workflow.add_edge("input", "filter")
    workflow.add_edge("filter", "export")

    report = Executor().run(workflow)
    exported = pd.read_excel(output_path, engine="openpyxl")

    assert report.status == RunStatus.SUCCESS
    assert exported.empty
    assert exported.columns.tolist() == ["状态", "金额"]

