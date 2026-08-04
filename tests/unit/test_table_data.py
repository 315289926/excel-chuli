import pandas as pd
import pytest

from wanxiang_table.data.table_data import TableData


def test_table_data_summary_and_preview_are_stable() -> None:
    data = TableData(pd.DataFrame({"状态": ["完成", "待办"], "金额": [10, 20]}))

    assert data.row_count() == 2
    assert data.columns() == ["状态", "金额"]
    assert data.preview(1).to_dict("records") == [{"状态": "完成", "金额": 10}]


def test_preview_rejects_negative_limit() -> None:
    with pytest.raises(ValueError, match="不能为负数"):
        TableData(pd.DataFrame()).preview(-1)


def test_preview_pages_and_masks_sensitive_fields() -> None:
    data = TableData(pd.DataFrame({"手机号": ["13800000000", "13900000000"], "姓名": ["张三", "李四"]}))

    page = data.preview_page(page=2, page_size=1)

    assert page.iloc[0]["手机号"] == "139****0000"
    assert page.iloc[0]["姓名"] == "李四"
