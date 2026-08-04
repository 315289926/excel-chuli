from __future__ import annotations

from pathlib import Path

import pandas as pd

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.base import NodeRuntime


class InputXlsxRuntime(NodeRuntime):
    def validate(self) -> None:
        path = self.config.get("path")
        if not path:
            raise NodeExecutionError(self.node_id, "请选择 Excel 文件")
        if Path(path).suffix.lower() != ".xlsx":
            raise NodeExecutionError(self.node_id, "当前版本仅支持 .xlsx 文件")
        if not Path(path).is_file():
            raise NodeExecutionError(self.node_id, f"文件不存在：{path}")

    def execute(self, data: TableData | None) -> TableData:
        self.validate()
        path = Path(self.config["path"])
        sheet = self.config.get("sheet") or 0
        try:
            header_row = int(self.config.get("header_row", 1))
        except (TypeError, ValueError) as exc:
            raise NodeExecutionError(self.node_id, "表头行必须是整数") from exc
        if header_row < 1:
            raise NodeExecutionError(self.node_id, "表头行必须大于等于 1")
        try:
            frame = pd.read_excel(path, sheet_name=sheet, header=header_row - 1, engine="openpyxl")
        except Exception as exc:
            raise NodeExecutionError(self.node_id, f"读取 Excel 失败：{exc}") from exc
        return TableData(frame, {"source": str(path), "sheet": str(sheet), "header_row": header_row})
