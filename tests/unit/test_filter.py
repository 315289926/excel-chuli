import pandas as pd
import pytest

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.filter_equals import FilterEqualsRuntime


def test_filter_keeps_matching_rows_and_columns() -> None:
    source = TableData(pd.DataFrame({"状态": ["完成", "待办", "完成"], "金额": [1, 2, 3]}))
    result = FilterEqualsRuntime("filter-1", {"column": "状态", "value": "完成"}).execute(source)

    assert result.df.to_dict("records") == [{"状态": "完成", "金额": 1}, {"状态": "完成", "金额": 3}]
    assert result.columns() == ["状态", "金额"]


def test_filter_can_return_empty_table_with_headers() -> None:
    source = TableData(pd.DataFrame({"状态": ["待办"], "金额": [2]}))
    result = FilterEqualsRuntime("filter-1", {"column": "状态", "value": "完成"}).execute(source)

    assert result.row_count() == 0
    assert result.columns() == ["状态", "金额"]


def test_filter_reports_missing_column() -> None:
    with pytest.raises(NodeExecutionError, match="字段不存在"):
        FilterEqualsRuntime("filter-1", {"column": "未知", "value": "完成"}).execute(
            TableData(pd.DataFrame({"状态": ["完成"]}))
        )


def test_filter_coerces_numeric_text_to_column_type() -> None:
    source = TableData(pd.DataFrame({"数量": [1, 2, 3]}))

    result = FilterEqualsRuntime("filter-1", {"column": "数量", "value": "2"}).execute(source)

    assert result.df["数量"].tolist() == [2]


def test_filter_coerces_date_text_to_column_type() -> None:
    source = TableData(pd.DataFrame({"日期": pd.to_datetime(["2026-08-01", "2026-08-02"])}))

    result = FilterEqualsRuntime("filter-1", {"column": "日期", "value": "2026-08-02"}).execute(source)

    assert result.row_count() == 1
    assert result.df.iloc[0]["日期"] == pd.Timestamp("2026-08-02")


def test_filter_rejects_invalid_numeric_value() -> None:
    source = TableData(pd.DataFrame({"数量": [1, 2]}))

    with pytest.raises(NodeExecutionError, match="类型不匹配"):
        FilterEqualsRuntime("filter-1", {"column": "数量", "value": "不是数字"}).execute(source)
