from __future__ import annotations

import pandas as pd
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.base import NodeRuntime


class FilterEqualsRuntime(NodeRuntime):
    def validate(self) -> None:
        if not self.config.get("column"):
            raise NodeExecutionError(self.node_id, "请选择筛选字段")
        if "value" not in self.config:
            raise NodeExecutionError(self.node_id, "请输入筛选值")

    def execute(self, data: TableData | None) -> TableData:
        self.validate()
        if data is None:
            raise NodeExecutionError(self.node_id, "筛选节点缺少输入数据")
        column = self.config["column"]
        if column not in data.df.columns:
            raise NodeExecutionError(self.node_id, f"字段不存在：{column}")
        value = self._coerce_value(data.df[column], self.config["value"])
        result = data.df.loc[data.df[column] == value].copy()
        return TableData(result, {**data.metadata, "filter": {"column": column, "value": value}})

    def _coerce_value(self, series: pd.Series, value: object) -> object:
        if not isinstance(value, str):
            return value
        try:
            if is_bool_dtype(series.dtype):
                normalized = value.strip().lower()
                if normalized in {"true", "1", "是", "真"}:
                    return True
                if normalized in {"false", "0", "否", "假"}:
                    return False
                raise ValueError("布尔值应为 true/false、是/否或 1/0")
            if is_numeric_dtype(series.dtype):
                return pd.to_numeric(value)
            if is_datetime64_any_dtype(series.dtype):
                return pd.to_datetime(value)
        except (TypeError, ValueError) as exc:
            raise NodeExecutionError(self.node_id, f"筛选值与字段类型不匹配：{exc}") from exc
        return value
