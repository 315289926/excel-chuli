from __future__ import annotations

from dataclasses import dataclass, field
from copy import deepcopy
from typing import Any

import pandas as pd
from pandas.api.types import is_scalar


@dataclass(slots=True)
class TableData:
    df: pd.DataFrame
    metadata: dict[str, Any] = field(default_factory=dict)

    def row_count(self) -> int:
        return len(self.df.index)

    def columns(self) -> list[str]:
        return [str(column) for column in self.df.columns]

    def preview(self, limit: int = 100) -> pd.DataFrame:
        if limit < 0:
            raise ValueError("预览行数不能为负数")
        return self.df.head(limit).copy()

    def copy(self, deep: bool = True) -> "TableData":
        return TableData(self.df.copy(deep=deep), deepcopy(self.metadata))

    def preview_page(self, page: int = 1, page_size: int = 100, mask_sensitive: bool = True) -> pd.DataFrame:
        if page < 1 or page_size < 1 or page_size > 1000:
            raise ValueError("页码必须大于等于 1，且每页行数必须在 1 到 1000 之间")
        start = (page - 1) * page_size
        frame = self.df.iloc[start : start + page_size].copy()
        return self._mask_sensitive(frame) if mask_sensitive else frame

    def infer_schema(self, sample_size: int = 5):  # type: ignore[no-untyped-def]
        from pandas.api.types import (
            is_bool_dtype,
            is_datetime64_any_dtype,
            is_float_dtype,
            is_integer_dtype,
            is_numeric_dtype,
            is_string_dtype,
        )

        from wanxiang_table.core.operator_models import FieldSchema

        schemas: list[FieldSchema] = []
        for column in self.df.columns:
            series = self.df[column]
            if is_bool_dtype(series.dtype):
                field_type = "boolean"
            elif is_integer_dtype(series.dtype):
                field_type = "integer"
            elif is_float_dtype(series.dtype) or is_numeric_dtype(series.dtype):
                field_type = "number"
            elif is_datetime64_any_dtype(series.dtype):
                field_type = "datetime"
            elif is_string_dtype(series.dtype) or series.dtype == object:
                field_type = "string"
            else:
                field_type = "unknown"
            samples = tuple(series.dropna().head(sample_size).tolist())
            schemas.append(FieldSchema(str(column), field_type, bool(series.isna().any()), sample_values=samples))
        return schemas

    @staticmethod
    def _mask_sensitive(frame: pd.DataFrame) -> pd.DataFrame:
        sensitive_tokens = ("手机", "手机号", "phone", "mobile", "身份证", "idcard", "id_number")
        for column in frame.columns:
            normalized = str(column).lower().replace("_", "")
            if any(token.replace("_", "") in normalized for token in sensitive_tokens):
                frame[column] = frame[column].map(TableData._mask_value)
        return frame

    @staticmethod
    def _mask_value(value: Any) -> Any:
        if is_scalar(value) and pd.isna(value):
            return value
        text = str(value)
        if len(text) <= 4:
            return "*" * len(text)
        if len(text) == 11:
            return f"{text[:3]}****{text[-4:]}"
        return f"{text[:3]}{'*' * min(10, len(text) - 5)}{text[-2:]}"
