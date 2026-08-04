from pathlib import Path

import pandas as pd
import pytest

from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.model_operators import AggregateRuntime, ComputeRuntime, LeftJoinRuntime, SortRuntime


def test_sort_runtime_supports_multiple_business_rules() -> None:
    data = TableData(pd.DataFrame({"区域": ["华东", "华东", "华南"], "金额": [2, 5, 1]}))
    result = SortRuntime("sort", {"sorts": [{"column": "区域", "order": "asc"}, {"column": "金额", "order": "desc"}]}).run(data)
    assert result.data.df["金额"].tolist() == [5, 2, 1]


def test_compute_runtime_uses_safe_formula_without_eval() -> None:
    data = TableData(pd.DataFrame({"数量": [2, 3], "单价": [4, 5]}))
    result = ComputeRuntime("compute", {"name": "销售额", "formula": "数量*单价"}).run(data)
    assert result.data.df["销售额"].tolist() == [8, 15]
    with pytest.raises(Exception):
        ComputeRuntime("compute", {"name": "x", "formula": "__import__('os')"}).run(data)
    with pytest.raises(Exception):
        ComputeRuntime("compute", {"name": "x", "formula": "2**1000000000"}).run(data)


def test_aggregate_runtime_supports_model_functions() -> None:
    data = TableData(pd.DataFrame({"人员": ["A", "A", "B"], "金额": [2, 4, 5]}))
    result = AggregateRuntime("aggregate", {"group": ["人员"], "aggregate": {"金额": "sum"}}).run(data)
    assert result.data.df.to_dict("records") == [{"人员": "A", "金额": 6}, {"人员": "B", "金额": 5}]
    assert result.lineage


def test_aggregate_runtime_rejects_group_stat_overlap() -> None:
    data = TableData(pd.DataFrame({"人员": ["A"], "金额": [2]}))
    with pytest.raises(Exception, match="分组字段不能同时"):
        AggregateRuntime("aggregate", {"group": ["人员"], "aggregate": {"人员": "count"}}).run(data)


def test_left_join_runtime_reads_right_workbook(tmp_path: Path) -> None:
    right_path = tmp_path / "right.xlsx"
    with pd.ExcelWriter(right_path, engine="openpyxl") as writer:
        pd.DataFrame({"客户ID": [1, 2], "等级": ["金", "银"]}).to_excel(writer, sheet_name="客户", index=False)
    data = TableData(pd.DataFrame({"客户ID": [2, 3], "金额": [10, 20]}))
    config = {"right_path": str(right_path), "right_sheet": "客户", "left_key": "客户ID", "right_key": "客户ID"}
    result = LeftJoinRuntime("join", config).run(data)
    assert result.data.df["等级"].iloc[0] == "银"
    assert pd.isna(result.data.df["等级"].iloc[1])


def test_left_join_runtime_uses_two_connected_tables() -> None:
    left = TableData(pd.DataFrame({"客户ID": [2, 3], "金额": [10, 20]}), {"header_row": 2})
    right = TableData(pd.DataFrame({"客户ID": [1, 2], "等级": ["金", "银"]}), {"header_row": 4})

    result = LeftJoinRuntime("join", {"left_key": "客户ID", "right_key": "客户ID"}).run({"left": left, "right": right})

    values = result.data.df["等级"].tolist()
    assert values[0] == "银"
    assert pd.isna(values[1])
    assert result.data.metadata["header_row"] == 2
