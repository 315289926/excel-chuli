from __future__ import annotations

import os
import tempfile
from pathlib import Path

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.base import NodeRuntime


class ExportXlsxRuntime(NodeRuntime):
    def validate(self) -> None:
        path = self.config.get("path")
        if not path:
            raise NodeExecutionError(self.node_id, "请选择导出路径")
        if Path(path).suffix.lower() != ".xlsx":
            raise NodeExecutionError(self.node_id, "导出文件必须是 .xlsx")

    def execute(self, data: TableData | None) -> TableData:
        self.validate()
        if data is None:
            raise NodeExecutionError(self.node_id, "导出节点缺少输入数据")
        destination = Path(self.config["path"])
        temporary: str | None = None
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                suffix=".xlsx", dir=destination.parent, delete=False
            ) as stream:
                temporary = stream.name
            data.df.to_excel(temporary, sheet_name=self.config.get("sheet") or "结果", index=False, engine="openpyxl")
            os.replace(temporary, destination)
        except Exception as exc:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
            raise NodeExecutionError(self.node_id, f"导出 Excel 失败：{exc}") from exc
        return TableData(data.df.copy(), {**data.metadata, "export": str(destination)})
