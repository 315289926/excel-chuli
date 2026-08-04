from __future__ import annotations

from pathlib import Path

import pandas as pd


def list_xlsx_sheets(path: str | Path) -> list[str]:
    """Return worksheet names without loading any worksheet rows."""
    source = Path(path)
    if source.suffix.lower() != ".xlsx":
        raise ValueError("当前版本仅支持 .xlsx 文件")
    if not source.is_file():
        raise FileNotFoundError(f"文件不存在：{source}")
    with pd.ExcelFile(source, engine="openpyxl") as workbook:
        return [str(name) for name in workbook.sheet_names]
