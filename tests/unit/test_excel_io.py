from pathlib import Path

import pandas as pd
import pytest

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.data.excel import list_xlsx_sheets
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.export_xlsx import ExportXlsxRuntime
from wanxiang_table.operators.input_xlsx import InputXlsxRuntime


def test_invalid_header_row_is_reported_as_node_error(tmp_path: Path) -> None:
    source = tmp_path / "source.xlsx"
    pd.DataFrame({"值": [1]}).to_excel(source, index=False)

    with pytest.raises(NodeExecutionError, match="必须是整数"):
        InputXlsxRuntime("input", {"path": str(source), "sheet": "Sheet1", "header_row": "x"}).execute(None)


def test_list_xlsx_sheets_reads_names_without_guessing_sheet1(tmp_path: Path) -> None:
    source = tmp_path / "source.xlsx"
    with pd.ExcelWriter(source, engine="openpyxl") as writer:
        pd.DataFrame({"值": [1]}).to_excel(writer, sheet_name="数据", index=False)
        pd.DataFrame({"值": [2]}).to_excel(writer, sheet_name="明细", index=False)

    assert list_xlsx_sheets(source) == ["数据", "明细"]


def test_failed_export_preserves_existing_file(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    destination = tmp_path / "result.xlsx"
    destination.write_bytes(b"existing-result")

    def fail_export(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise PermissionError("simulated")

    monkeypatch.setattr(pd.DataFrame, "to_excel", fail_export)
    runtime = ExportXlsxRuntime("export", {"path": str(destination), "sheet": "结果"})

    with pytest.raises(NodeExecutionError, match="导出 Excel 失败"):
        runtime.execute(TableData(pd.DataFrame({"值": [1]})))

    assert destination.read_bytes() == b"existing-result"
