from __future__ import annotations

import json
import math
import re
import unicodedata
from copy import deepcopy
from datetime import date
from typing import Any

import pandas as pd
import regex as timeout_regex
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.core.operator_models import FieldLineage, OperatorError
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.base import NodeRuntime


MAX_ERROR_DETAILS = 100
MAX_REGEX_PATTERN = 256
MAX_REGEX_CELL = 10_000
REGEX_TIMEOUT_SECONDS = 0.05


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _safe_error_value(field: str, value: Any) -> Any:
    lowered = field.lower().replace("_", "")
    if any(token in lowered for token in ("手机", "phone", "mobile", "身份证", "idcard", "idnumber")):
        return "***"
    text = str(value)
    return text[:80] + ("…" if len(text) > 80 else "")


def _guard_regex(pattern: str) -> timeout_regex.Pattern[str]:
    if not pattern or len(pattern) > MAX_REGEX_PATTERN:
        raise ValueError(f"正则表达式长度必须在 1 到 {MAX_REGEX_PATTERN} 之间")
    if (
        re.search(r"\([^)]*(?:[+*?]|\{)[^)]*\)\s*(?:[+*?]|\{)", pattern)
        or re.search(r"\([^)]*\|[^)]*\)\s*(?:[+*?]|\{)", pattern)
        or re.search(r"(?:\.\*){2,}|(?:\.\+){2,}", pattern)
        or re.search(r"\\[1-9]", pattern)
        or "(?" in pattern
    ):
        raise ValueError("正则表达式包含高风险结构")
    return timeout_regex.compile(pattern)


def _coerce_for_series(series: pd.Series, value: Any) -> Any:
    if value is None or not isinstance(value, str):
        return value
    if is_bool_dtype(series.dtype):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "是", "真", "y", "yes"}:
            return True
        if normalized in {"false", "0", "否", "假", "n", "no"}:
            return False
    if is_numeric_dtype(series.dtype):
        return pd.to_numeric(value)
    if is_datetime64_any_dtype(series.dtype):
        return pd.to_datetime(value)
    return value


class CleaningRuntime(NodeRuntime):
    def require_data(self, data: TableData | None) -> TableData:
        if data is None:
            raise NodeExecutionError(self.node_id, "清洗算子缺少输入数据")
        return data

    def require_columns(self, frame: pd.DataFrame, fields: list[str]) -> None:
        missing = [field for field in fields if field not in frame.columns]
        if missing:
            raise NodeExecutionError(self.node_id, f"字段不存在：{', '.join(missing)}")

    def output(
        self,
        source: TableData,
        frame: pd.DataFrame,
        affected: int,
        transformation: str,
        source_fields: list[str] | None = None,
    ) -> TableData:
        self.affected_row_count = max(0, int(affected))
        fields = source_fields or [str(column) for column in frame.columns]
        self.lineage = [
            FieldLineage(str(column), tuple(field for field in fields if field in source.df.columns), self.node_id, transformation)
            for column in frame.columns
        ]
        return TableData(frame, {**source.metadata, "last_operator": self.node_id})

    def add_row_errors(self, mask: pd.Series, field: str, code: str, message: str, series: pd.Series) -> None:
        self.error_rows.update(series.index[mask].tolist())
        remaining = max(0, MAX_ERROR_DETAILS - len(self.errors))
        for index in series.index[mask][:remaining]:
            self.errors.append(
                OperatorError(code, message, int(index) if isinstance(index, int) else None, field, _safe_error_value(field, series.loc[index]))
            )
        if int(mask.sum()) > remaining and f"错误详情仅保留前 {MAX_ERROR_DETAILS} 条" not in self.warnings:
            self.warnings.append(f"错误详情仅保留前 {MAX_ERROR_DETAILS} 条")


class SelectColumnsRuntime(CleaningRuntime):
    def validate(self) -> None:
        if self.config.get("mode", "keep") not in {"keep", "exclude"}:
            raise NodeExecutionError(self.node_id, "字段选择 mode 必须是 keep 或 exclude")
        if not isinstance(self.config.get("fields", []), list):
            raise NodeExecutionError(self.node_id, "fields 必须是字段列表")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        frame = source.df
        fields = [str(field) for field in self.config.get("fields", [])]
        missing = [field for field in fields if field not in frame.columns]
        strategy = self.config.get("missing", "error")
        if missing and strategy == "error":
            raise NodeExecutionError(self.node_id, f"字段不存在：{', '.join(missing)}")
        result = frame.copy()
        if missing and strategy == "empty":
            for field in missing:
                result[field] = pd.NA
        elif missing:
            self.warnings.append(f"已忽略失效字段：{', '.join(missing)}")
        existing = [field for field in fields if field in result.columns]
        if self.config.get("mode", "keep") == "keep":
            selected = existing + ([field for field in missing] if strategy == "empty" else [])
            if self.config.get("keep_unknown", False):
                selected += [str(column) for column in result.columns if str(column) not in fields]
        else:
            selected = [str(column) for column in result.columns if str(column) not in existing]
        result = result.loc[:, selected].copy()
        return self.output(source, result, len(frame), "select_columns", fields)


class FilterRowsRuntime(CleaningRuntime):
    def validate(self) -> None:
        group = self.config.get("group")
        if not isinstance(group, dict):
            raise NodeExecutionError(self.node_id, "group 必须是条件组对象")
        if self.config.get("mode", "keep") not in {"keep", "exclude"}:
            raise NodeExecutionError(self.node_id, "过滤 mode 必须是 keep 或 exclude")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        mask = self._group_mask(source.df, self.config.get("group", {}))
        if self.config.get("mode", "keep") == "exclude":
            mask = ~mask
        result = source.df.loc[mask].copy()
        self.rejected = TableData(source.df.loc[~mask].copy(), source.metadata.copy())
        return self.output(source, result, int((~mask).sum()), "filter_rows")

    def _group_mask(self, frame: pd.DataFrame, group: dict[str, Any]) -> pd.Series:
        logic = str(group.get("logic", "AND")).upper()
        conditions = group.get("conditions", [])
        if not isinstance(conditions, list):
            raise NodeExecutionError(self.node_id, "conditions 必须是数组")
        masks: list[pd.Series] = []
        for condition in conditions:
            if not isinstance(condition, dict):
                raise NodeExecutionError(self.node_id, "过滤条件必须是对象")
            masks.append(self._group_mask(frame, condition) if "conditions" in condition else self._condition_mask(frame, condition))
        if not masks:
            return pd.Series(True, index=frame.index, dtype=bool)
        if logic == "NOT":
            return ~masks[0]
        if logic == "OR":
            result = masks[0]
            for mask in masks[1:]:
                result = result | mask
            return result.fillna(False)
        if logic != "AND":
            raise NodeExecutionError(self.node_id, f"未知条件逻辑：{logic}")
        result = masks[0]
        for mask in masks[1:]:
            result = result & mask
        return result.fillna(False)

    def _condition_mask(self, frame: pd.DataFrame, condition: dict[str, Any]) -> pd.Series:
        field = str(condition.get("field", ""))
        if field not in frame.columns:
            raise NodeExecutionError(self.node_id, f"字段不存在：{field}")
        series = frame[field]
        operator = str(condition.get("operator", "=")).lower()
        value = condition.get("value")
        second = condition.get("secondValue", condition.get("second_value"))
        aliases = {
            "等于": "=", "eq": "=", "完全匹配": "=", "不等于": "!=", "ne": "!=",
            "大于": ">", "gt": ">", "大于等于": ">=", "gte": ">=", "小于": "<", "lt": "<",
            "小于等于": "<=", "lte": "<=", "为空": "null", "不为空": "not_null", "属于": "in",
            "不属于": "not_in", "包含": "contains", "不包含": "not_contains", "开头是": "starts_with",
            "结尾是": "ends_with", "正则匹配": "regex", "早于": "before", "晚于": "after", "介于": "between",
        }
        operator = aliases.get(operator, operator)
        try:
            converted = _coerce_for_series(series, value)
            converted_second = _coerce_for_series(series, second)
            if operator == "=": return series == converted
            if operator == "!=": return series != converted
            if operator == ">": return series > converted
            if operator == ">=": return series >= converted
            if operator == "<": return series < converted
            if operator == "<=": return series <= converted
            if operator == "null": return series.isna() | series.astype("string").str.strip().eq("").fillna(False)
            if operator == "not_null": return ~(series.isna() | series.astype("string").str.strip().eq("").fillna(False))
            if operator in {"in", "not_in"}:
                values = value if isinstance(value, list) else [part.strip() for part in str(value).split(",")]
                mask = series.isin([_coerce_for_series(series, item) for item in values])
                return ~mask if operator == "not_in" else mask
            text = series.astype("string")
            if operator == "contains": return text.str.contains(str(value), regex=False, na=False)
            if operator == "not_contains": return ~text.str.contains(str(value), regex=False, na=False)
            if operator == "starts_with": return text.str.startswith(str(value), na=False)
            if operator == "ends_with": return text.str.endswith(str(value), na=False)
            if operator == "regex":
                pattern = _guard_regex(str(value))
                return text.str.slice(0, MAX_REGEX_CELL).map(
                    lambda item: bool(pattern.search(item, timeout=REGEX_TIMEOUT_SECONDS)) if not _is_missing(item) else False
                )
            lengths = text.str.len()
            if operator == "length_eq": return lengths == int(value)
            if operator == "length_gt": return lengths > int(value)
            if operator == "length_lt": return lengths < int(value)
            dates = pd.to_datetime(series, errors="coerce")
            if operator in {"before", "after", "between", "recent_days", "today", "this_week", "this_month", "this_year"}:
                now = pd.Timestamp.now().normalize()
                if operator == "before": return dates < pd.to_datetime(value)
                if operator == "after": return dates > pd.to_datetime(value)
                if operator == "between": return dates.between(pd.to_datetime(value), pd.to_datetime(second))
                if operator == "recent_days": return dates.between(now - pd.Timedelta(days=int(value)), now + pd.Timedelta(days=1))
                if operator == "today": return dates.dt.normalize() == now
                if operator == "this_week": return (dates.dt.isocalendar().week == now.isocalendar().week) & (dates.dt.year == now.year)
                if operator == "this_month": return (dates.dt.month == now.month) & (dates.dt.year == now.year)
                return dates.dt.year == now.year
        except (TypeError, ValueError, re.error, timeout_regex.error, TimeoutError) as exc:
            raise NodeExecutionError(self.node_id, f"过滤条件无效：{exc}") from exc
        raise NodeExecutionError(self.node_id, f"未知过滤运算符：{operator}")


class ModifyColumnsRuntime(CleaningRuntime):
    def validate(self) -> None:
        for key in ("rename", "copies"):
            if not isinstance(self.config.get(key, {}), dict):
                raise NodeExecutionError(self.node_id, f"{key} 必须是对象")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        frame = source.df.copy()
        rename = {str(key): str(value) for key, value in self.config.get("rename", {}).items()}
        self.require_columns(frame, list(rename))
        targets = list(rename.values())
        if len(set(targets)) != len(targets):
            raise NodeExecutionError(self.node_id, "重命名后的字段不能重复")
        strategy = self.config.get("duplicate_strategy", "error")
        for old, new in list(rename.items()):
            if new in frame.columns and new != old:
                if strategy == "error":
                    raise NodeExecutionError(self.node_id, f"字段重名：{new}")
                if strategy == "suffix":
                    index = 2
                    candidate = f"{new}_{index}"
                    while candidate in frame.columns:
                        index += 1
                        candidate = f"{new}_{index}"
                    rename[old] = candidate
                elif strategy == "overwrite":
                    frame = frame.drop(columns=[new])
        frame = frame.rename(columns=rename)
        for source_field, target in self.config.get("copies", {}).items():
            if source_field not in frame.columns:
                raise NodeExecutionError(self.node_id, f"字段不存在：{source_field}")
            if target in frame.columns:
                raise NodeExecutionError(self.node_id, f"复制目标字段已存在：{target}")
            frame[str(target)] = frame[source_field]
        delete = [str(field) for field in self.config.get("delete", [])]
        self.require_columns(frame, delete)
        if delete:
            frame = frame.drop(columns=delete)
        prefix = str(self.config.get("prefix", ""))
        suffix = str(self.config.get("suffix", ""))
        if prefix or suffix:
            frame = frame.rename(columns={column: f"{prefix}{column}{suffix}" for column in frame.columns})
        order = [str(field) for field in self.config.get("order", [])]
        if order:
            self.require_columns(frame, order)
            frame = frame.loc[:, order + [column for column in frame.columns if column not in order]]
        return self.output(source, frame, len(frame), "modify_columns", list(source.df.columns))


class DeduplicateRuntime(CleaningRuntime):
    def validate(self) -> None:
        if self.config.get("keep", "first") not in {"first", "last", "max", "min", "latest", "earliest"}:
            raise NodeExecutionError(self.node_id, "不支持的去重保留策略")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        fields = [str(field) for field in self.config.get("fields", [])] or [str(column) for column in source.df.columns]
        self.require_columns(source.df, fields)
        keys = source.df[fields].copy()
        for field in fields:
            if self.config.get("trim", False) or self.config.get("ignore_case", False):
                values = keys[field].astype("string")
                if self.config.get("trim", False): values = values.str.strip()
                if self.config.get("ignore_case", False): values = values.str.casefold()
                keys[field] = values
        marker = pd.util.hash_pandas_object(keys, index=False)
        duplicate_all = keys.duplicated(keep=False)
        keep = self.config.get("keep", "first")
        working = source.df.copy()
        if keep in {"max", "min", "latest", "earliest"}:
            sort_field = str(self.config.get("sort_field", ""))
            self.require_columns(working, [sort_field])
            ascending = keep in {"min", "earliest"}
            working = working.assign(__dedup_key=marker).sort_values(sort_field, ascending=ascending, na_position="last")
            duplicate_mask = working["__dedup_key"].duplicated(keep="first")
            working = working.drop(columns="__dedup_key")
        else:
            duplicate_mask = keys.duplicated(keep=keep)
        duplicate_count = int(duplicate_mask.sum())
        if self.config.get("mark_only", False):
            result = source.df.copy()
            result[str(self.config.get("mark_field", "is_duplicate"))] = duplicate_all.to_numpy()
        else:
            result = working.loc[~duplicate_mask].copy()
            self.rejected = TableData(working.loc[duplicate_mask].copy(), source.metadata.copy())
        self.warnings.append(f"重复组数量：{int(marker[duplicate_all].nunique())}")
        return self.output(source, result, duplicate_count, "deduplicate", fields)


class MissingValuesRuntime(CleaningRuntime):
    def validate(self) -> None:
        allowed = {"drop", "fill_fixed", "default", "mean", "median", "max", "min", "ffill", "bfill", "from_field", "mark"}
        if self.config.get("method", "fill_fixed") not in allowed:
            raise NodeExecutionError(self.node_id, "不支持的空值处理方式")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        frame = source.df.copy()
        fields = [str(field) for field in self.config.get("fields", [])] or [str(column) for column in frame.columns]
        self.require_columns(frame, fields)
        invalid_values = {str(value).strip().casefold() for value in self.config.get("invalid_values", [])}
        masks: dict[str, pd.Series] = {}
        for field in fields:
            series = frame[field]
            text_invalid = series.astype("string").str.strip().str.casefold().isin(invalid_values)
            masks[field] = series.isna() | text_invalid.fillna(False)
            frame.loc[masks[field], field] = pd.NA
        combined = pd.concat(masks.values(), axis=1).any(axis=1) if masks else pd.Series(False, index=frame.index)
        method = self.config.get("method", "fill_fixed")
        if method == "drop":
            self.rejected = TableData(frame.loc[combined].copy(), source.metadata.copy())
            result = frame.loc[~combined].copy()
        elif method == "mark":
            result = frame
            result[str(self.config.get("mark_field", "has_missing"))] = combined
        else:
            result = frame
            for field in fields:
                if method in {"mean", "median", "max", "min"}:
                    if not is_numeric_dtype(result[field].dtype):
                        raise NodeExecutionError(self.node_id, f"{method} 仅适用于数值字段：{field}")
                    fill = getattr(result[field], method)()
                elif method == "ffill":
                    result[field] = result[field].ffill(); continue
                elif method == "bfill":
                    result[field] = result[field].bfill(); continue
                elif method == "from_field":
                    other = str(self.config.get("source_field", "")); self.require_columns(result, [other]); fill = result[other]
                elif method == "default":
                    defaults = self.config.get("defaults", {}); fill = defaults.get(field) if isinstance(defaults, dict) else None
                else:
                    fill = self.config.get("value")
                result[field] = result[field].fillna(fill)
        return self.output(source, result, int(combined.sum()), "missing_values", fields)


class CastRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not isinstance(self.config.get("conversions", []), list):
            raise NodeExecutionError(self.node_id, "conversions 必须是数组")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        frame = source.df.copy()
        drop_mask = pd.Series(False, index=frame.index)
        for conversion in self.config.get("conversions", []):
            if not isinstance(conversion, dict):
                raise NodeExecutionError(self.node_id, "转换规则必须是对象")
            field = str(conversion.get("field", "")); target = str(conversion.get("type", "string"))
            self.require_columns(frame, [field])
            original = frame[field]
            try:
                converted = self._convert(original, target, conversion)
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise NodeExecutionError(self.node_id, f"字段 {field} 转换配置错误：{exc}") from exc
            failed = original.notna() & converted.isna()
            strategy = str(conversion.get("error_strategy", self.config.get("error_strategy", "record")))
            if failed.any():
                self.add_row_errors(failed, field, "TYPE_CONVERSION_FAILED", f"无法转换为 {target}", original)
                if strategy == "stop": raise NodeExecutionError(self.node_id, f"字段 {field} 存在 {int(failed.sum())} 个转换失败值")
                if strategy == "keep": converted = converted.astype(object).where(~failed, original)
                elif strategy == "default":
                    converted = converted.astype(object).copy()
                    default = conversion.get("default")
                    for position in range(len(converted)):
                        if bool(failed.iloc[position]):
                            converted.iloc[position] = deepcopy(default)
                elif strategy == "drop": drop_mask |= failed
            frame[field] = converted
            self.affected_row_count += int((original.astype("string") != frame[field].astype("string")).fillna(False).sum())
        if drop_mask.any():
            self.rejected = TableData(frame.loc[drop_mask].copy(), source.metadata.copy())
            frame = frame.loc[~drop_mask].copy()
        return self.output(source, frame, self.affected_row_count, "cast", [str(rule.get("field", "")) for rule in self.config.get("conversions", [])])

    def _convert(self, series: pd.Series, target: str, rule: dict[str, Any]) -> pd.Series:
        if target == "string": return series.astype("string")
        if target == "integer": return pd.to_numeric(series.astype("string").str.replace(",", "", regex=False), errors="coerce").round().astype("Int64")
        if target in {"number", "decimal"}:
            result = pd.to_numeric(series.astype("string").str.replace(",", "", regex=False), errors="coerce")
            decimals = rule.get("decimals"); return result.round(int(decimals)) if decimals is not None else result
        if target == "boolean":
            mapping = {"1": True, "是": True, "真": True, "true": True, "y": True, "yes": True, "0": False, "否": False, "假": False, "false": False, "n": False, "no": False}
            return series.astype("string").str.strip().str.casefold().map(mapping).astype("boolean")
        if target in {"date", "datetime"}:
            result = pd.to_datetime(series, errors="coerce", format=rule.get("format") or "mixed")
            return result.dt.date if target == "date" else result
        if target in {"object", "array"}:
            def parse(value: Any) -> Any:
                if _is_missing(value): return None
                try:
                    parsed = json.loads(str(value))
                except (TypeError, json.JSONDecodeError):
                    return None
                expected = dict if target == "object" else list
                return parsed if isinstance(parsed, expected) else None
            return series.map(parse)
        raise ValueError(f"未知目标类型：{target}")


class StringCleanRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("field"):
            raise NodeExecutionError(self.node_id, "请选择字符串字段")
        if not isinstance(self.config.get("rules", []), list):
            raise NodeExecutionError(self.node_id, "rules 必须是数组")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); field = str(self.config["field"]); self.require_columns(source.df, [field])
        frame = source.df.copy(); output_field = str(self.config.get("output_field") or field)
        values = frame[field].astype("string"); original = values.copy()
        for rule in self.config.get("rules", []):
            if not isinstance(rule, dict): raise NodeExecutionError(self.node_id, "字符串规则必须是对象")
            operation = str(rule.get("operation", "trim"))
            try: values = self._apply(values, operation, rule)
            except (ValueError, re.error) as exc: raise NodeExecutionError(self.node_id, f"字符串规则 {operation} 无效：{exc}") from exc
        frame[output_field] = values
        affected = int((original != values.astype("string")).fillna(False).sum())
        return self.output(source, frame, affected, "string_clean", [field])

    def _apply(self, values: pd.Series, operation: str, rule: dict[str, Any]) -> pd.Series:
        if operation == "trim": return values.str.strip()
        if operation == "remove_spaces": return values.str.replace(r"\s+", "", regex=True)
        if operation == "collapse_spaces": return values.str.replace(r"\s+", " ", regex=True).str.strip()
        if operation == "remove_newlines": return values.str.replace(r"[\r\n]+", "", regex=True)
        if operation == "remove_tabs": return values.str.replace("\t", "", regex=False)
        if operation == "upper": return values.str.upper()
        if operation == "lower": return values.str.lower()
        if operation == "capitalize": return values.str.capitalize()
        if operation == "full_to_half": return values.map(lambda value: unicodedata.normalize("NFKC", value) if not _is_missing(value) else value)
        if operation == "half_to_full": return values.map(lambda value: "".join(chr(ord(ch) + 65248) if 33 <= ord(ch) <= 126 else "　" if ch == " " else ch for ch in value) if not _is_missing(value) else value)
        if operation == "replace": return values.str.replace(str(rule.get("old", "")), str(rule.get("new", "")), regex=False)
        if operation == "slice": return values.str.slice(int(rule.get("start", 0)), rule.get("end"))
        if operation == "split_pick": return values.str.split(str(rule.get("delimiter", ","))).str[int(rule.get("index", 0))]
        if operation == "left": return values.str.slice(0, int(rule.get("count", 1)))
        if operation == "right": return values.str.slice(-int(rule.get("count", 1)))
        if operation == "drop_left": return values.str.slice(int(rule.get("count", 1)))
        if operation == "drop_right": return values.str.slice(0, -int(rule.get("count", 1)))
        if operation == "prefix": return str(rule.get("value", "")) + values
        if operation == "suffix": return values + str(rule.get("value", ""))
        if operation == "length": return values.str.len()
        if operation == "remove_special": return values.str.replace(r"[^\w\u4e00-\u9fff]", "", regex=True)
        if operation == "digits_only": return values.str.replace(r"\D", "", regex=True)
        if operation == "letters_only": return values.str.replace(r"[^A-Za-z]", "", regex=True)
        if operation == "chinese_only": return values.str.replace(r"[^\u4e00-\u9fff]", "", regex=True)
        if operation == "remove_html": return values.str.replace(r"<[^>]{0,1000}>", "", regex=True)
        raise ValueError(f"未知字符串操作：{operation}")


class DateTimeRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("field"): raise NodeExecutionError(self.node_id, "请选择日期字段")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); field = str(self.config["field"]); self.require_columns(source.df, [field])
        frame = source.df.copy(); original = frame[field]; operation = str(self.config.get("operation", "parse")); output = str(self.config.get("output_field") or field)
        unit = self.config.get("unit") if operation == "from_timestamp" else None
        parsed = pd.to_datetime(original, errors="coerce", format=self.config.get("format") or "mixed", unit=unit)
        failed = original.notna() & parsed.isna()
        if failed.any(): self.add_row_errors(failed, field, "DATE_PARSE_FAILED", "日期无法解析", original)
        try:
            if operation == "parse": result = parsed
            elif operation == "format": result = parsed.dt.strftime(str(self.config.get("output_format", "%Y-%m-%d")))
            elif operation == "to_timestamp": result = parsed.map(lambda value: int(value.timestamp() * (1000 if self.config.get("unit") == "ms" else 1)) if not _is_missing(value) else pd.NA)
            elif operation == "from_timestamp": result = parsed
            elif operation.startswith("extract_"):
                part = operation.removeprefix("extract_")
                accessors = {"year": parsed.dt.year, "quarter": parsed.dt.quarter, "month": parsed.dt.month, "day": parsed.dt.day, "weekday": parsed.dt.dayofweek + 1, "hour": parsed.dt.hour, "minute": parsed.dt.minute, "second": parsed.dt.second}
                if part not in accessors: raise ValueError(f"未知日期部分：{part}")
                result = accessors[part]
            elif operation == "add": result = parsed + pd.to_timedelta(float(self.config.get("amount", 0)), unit=str(self.config.get("unit", "D")))
            elif operation == "difference":
                other = str(self.config.get("other_field", "")); self.require_columns(frame, [other]); other_dates = pd.to_datetime(frame[other], errors="coerce", format="mixed")
                delta = parsed - other_dates; divisor = {"seconds": 1, "minutes": 60, "hours": 3600, "days": 86400, "weeks": 604800}.get(str(self.config.get("difference_unit", "days")), 86400); result = delta.dt.total_seconds() / divisor
            elif operation == "age":
                today = pd.Timestamp.now(); result = ((today - parsed).dt.days / 365.2425).apply(lambda value: math.floor(value) if not pd.isna(value) else pd.NA)
            elif operation == "days_from_today": result = (parsed.dt.normalize() - pd.Timestamp.now().normalize()).dt.days
            elif operation == "is_weekend": result = parsed.dt.dayofweek >= 5
            elif operation == "start_of_day": result = parsed.dt.normalize()
            elif operation == "end_of_day": result = parsed.dt.normalize() + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1)
            else: raise ValueError(f"未知日期操作：{operation}")
        except (TypeError, ValueError) as exc: raise NodeExecutionError(self.node_id, f"日期配置无效：{exc}") from exc
        frame[output] = result
        return self.output(source, frame, int((original.astype("string") != frame[output].astype("string")).fillna(False).sum()), "datetime", [field])


class RegexRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("field"): raise NodeExecutionError(self.node_id, "请选择正则目标字段")
        try: _guard_regex(str(self.config.get("pattern", "")))
        except (ValueError, re.error, timeout_regex.error) as exc: raise NodeExecutionError(self.node_id, f"正则表达式无效：{exc}") from exc

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); field = str(self.config["field"]); self.require_columns(source.df, [field]); frame = source.df.copy()
        flags = 0; flag_text = str(self.config.get("flags", "")).lower()
        if "i" in flag_text: flags |= timeout_regex.IGNORECASE
        if "m" in flag_text: flags |= timeout_regex.MULTILINE
        pattern_text = str(self.config["pattern"])
        try: pattern = timeout_regex.compile(pattern_text, flags)
        except timeout_regex.error as exc: raise NodeExecutionError(self.node_id, f"正则表达式无效：{exc}") from exc
        values = frame[field].astype("string"); too_long = values.str.len().fillna(0) > MAX_REGEX_CELL
        if too_long.any(): self.warnings.append(f"{int(too_long.sum())} 个超长单元格仅处理前 {MAX_REGEX_CELL} 字符")
        safe = values.str.slice(0, MAX_REGEX_CELL); suffix = values.str.slice(MAX_REGEX_CELL); mode = str(self.config.get("mode", "match")); output = str(self.config.get("output_field") or f"{field}_{mode}")
        try:
            if mode in {"match", "validate"}: result = safe.map(lambda value: bool(pattern.search(value, timeout=REGEX_TIMEOUT_SECONDS)) if not _is_missing(value) else False)
            elif mode == "extract":
                group = self.config.get("group", 0)
                def extract(value: Any) -> Any:
                    if _is_missing(value): return pd.NA
                    match = pattern.search(value, timeout=REGEX_TIMEOUT_SECONDS)
                    return match.group(group) if match else pd.NA
                result = safe.map(extract)
            elif mode == "extract_all": result = safe.map(lambda value: pattern.findall(value, timeout=REGEX_TIMEOUT_SECONDS) if not _is_missing(value) else [])
            elif mode == "replace": result = safe.map(lambda value: pattern.sub(str(self.config.get("replacement", "")), value, timeout=REGEX_TIMEOUT_SECONDS) if not _is_missing(value) else value) + suffix
            elif mode == "delete": result = safe.map(lambda value: pattern.sub("", value, timeout=REGEX_TIMEOUT_SECONDS) if not _is_missing(value) else value) + suffix
            elif mode == "split":
                def split_preserving_suffix(value: Any, tail: Any) -> list[str]:
                    if _is_missing(value): return []
                    parts = pattern.split(value, timeout=REGEX_TIMEOUT_SECONDS)
                    if not _is_missing(tail) and tail:
                        if parts: parts[-1] += tail
                        else: parts = [tail]
                    return parts
                result = pd.Series(
                    (split_preserving_suffix(value, tail) for value, tail in zip(safe.tolist(), suffix.tolist(), strict=True)),
                    index=safe.index,
                )
            else: raise NodeExecutionError(self.node_id, f"未知正则模式：{mode}")
        except TimeoutError as exc:
            raise NodeExecutionError(self.node_id, "正则执行超过单值 50ms 安全时限") from exc
        frame[output] = result
        affected = int(result.notna().sum()) if mode.startswith("extract") else int((values.astype("string") != result.astype("string")).fillna(False).sum())
        return self.output(source, frame, affected, "regex", [field])


class MapValuesRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("field"): raise NodeExecutionError(self.node_id, "请选择映射字段")
        if not isinstance(self.config.get("mapping", {}), dict): raise NodeExecutionError(self.node_id, "mapping 必须是对象")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); field = str(self.config["field"]); self.require_columns(source.df, [field]); frame = source.df.copy(); original = frame[field]
        def normalize(value: Any) -> Any:
            if _is_missing(value): return value
            text = str(value)
            if self.config.get("trim", False): text = text.strip()
            if self.config.get("ignore_case", False): text = text.casefold()
            return text
        mapping = {normalize(key): value for key, value in self.config.get("mapping", {}).items()}; keys = original.map(normalize); mapped = keys.map(mapping); unmatched = original.notna() & ~keys.isin(mapping)
        policy = str(self.config.get("unmatched", "keep"))
        if policy == "keep": mapped = mapped.where(~unmatched, original)
        elif policy == "null": pass
        elif policy == "default": mapped = mapped.fillna(self.config.get("default"))
        elif policy == "delete":
            self.rejected = TableData(frame.loc[unmatched].copy(), source.metadata.copy()); frame = frame.loc[~unmatched].copy(); mapped = mapped.loc[~unmatched]
        elif policy == "stop" and unmatched.any(): raise NodeExecutionError(self.node_id, f"存在 {int(unmatched.sum())} 个未匹配值")
        elif policy == "mark": frame[str(self.config.get("mark_field", "mapping_unmatched"))] = unmatched
        output = str(self.config.get("output_field") or field); frame[output] = mapped
        self.warnings.append(f"匹配 {int((~unmatched & original.notna()).sum())} 条，未匹配 {int(unmatched.sum())} 条")
        return self.output(source, frame, int((~unmatched & original.notna()).sum()), "map_values", [field])


class OutlierRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("field"): raise NodeExecutionError(self.node_id, "请选择异常值字段")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); field = str(self.config["field"]); self.require_columns(source.df, [field]); frame = source.df.copy(); values = pd.to_numeric(frame[field], errors="coerce")
        method = str(self.config.get("method", "range"))
        if method == "range":
            minimum, maximum = self.config.get("min"), self.config.get("max"); mask = pd.Series(False, index=frame.index)
            if minimum is not None: mask |= values < float(minimum)
            if maximum is not None: mask |= values > float(maximum)
            lower, upper = minimum, maximum
        elif method == "iqr":
            q1, q3 = values.quantile(0.25), values.quantile(0.75); factor = float(self.config.get("factor", 1.5)); lower, upper = q1 - factor * (q3 - q1), q3 + factor * (q3 - q1); mask = (values < lower) | (values > upper)
        elif method == "zscore":
            std = values.std(ddof=0); threshold = float(self.config.get("threshold", 3.0)); mask = pd.Series(False, index=frame.index) if not std or pd.isna(std) else ((values - values.mean()).abs() / std) > threshold; lower = upper = None
        else: raise NodeExecutionError(self.node_id, f"未知异常值方法：{method}")
        mask = mask.fillna(False); action = str(self.config.get("action", "mark")); count = int(mask.sum())
        if action == "delete": self.rejected = TableData(frame.loc[mask].copy(), source.metadata.copy()); frame = frame.loc[~mask].copy()
        elif action == "null": frame.loc[mask, field] = pd.NA
        elif action == "clip": frame[field] = values.clip(lower=lower, upper=upper)
        elif action == "mean": frame.loc[mask, field] = values.loc[~mask].mean()
        elif action == "median": frame.loc[mask, field] = values.loc[~mask].median()
        elif action == "fixed": frame.loc[mask, field] = self.config.get("value")
        elif action == "mark": frame[str(self.config.get("mark_field", "is_abnormal"))] = mask
        else: raise NodeExecutionError(self.node_id, f"未知异常值处理方式：{action}")
        return self.output(source, frame, count, "outliers", [field])


class StandardizeRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("field"): raise NodeExecutionError(self.node_id, "请选择标准化字段")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); field = str(self.config["field"]); self.require_columns(source.df, [field]); frame = source.df.copy(); original = frame[field]; kind = str(self.config.get("kind", "phone")); options = self.config.get("options", {})
        text = original.astype("string")
        if kind == "phone":
            result = text.str.replace(r"\D", "", regex=True).str.replace(r"^(?:0086|86)", "", regex=True); valid = result.str.len() == int(options.get("length", 11)); result = result.where(valid)
        elif kind == "id_card":
            result = text.str.replace(r"\s+", "", regex=True).str.upper(); valid = result.str.match(r"^(?:\d{15}|\d{17}[0-9X])$", na=False); result = result.where(valid)
        elif kind == "name": result = text.str.replace(r"[^\u4e00-\u9fffA-Za-z·]", "", regex=True)
        elif kind == "gender":
            mapping = {"男":"男","男性":"男","m":"男","male":"男","1":"男","女":"女","女性":"女","f":"女","female":"女","2":"女"}; result = text.str.strip().str.casefold().map(mapping).fillna(options.get("unknown", "未知"))
        elif kind == "date": result = pd.to_datetime(original, errors="coerce", format="mixed").dt.strftime(str(options.get("format", "%Y-%m-%d")))
        elif kind in {"region", "code"}: result = text.str.strip().str.upper().str.zfill(int(options.get("width", 0))) if options.get("width") else text.str.strip().str.upper()
        elif kind == "unit": result = pd.to_numeric(original, errors="coerce") * float(options.get("factor", 1))
        elif kind == "case": result = text.str.upper() if options.get("mode", "upper") == "upper" else text.str.lower()
        elif kind == "address": result = text.str.replace(r"\s+", "", regex=True).map(lambda value: unicodedata.normalize("NFKC", value) if not _is_missing(value) else value)
        else: raise NodeExecutionError(self.node_id, f"未知标准化类型：{kind}")
        output = str(self.config.get("output_field") or field); frame[output] = result; invalid = original.notna() & frame[output].isna()
        if invalid.any(): self.add_row_errors(invalid, field, "STANDARDIZE_INVALID", f"{kind} 标准化失败", original)
        if self.config.get("invalid") == "mark": frame[f"{output}_valid"] = ~invalid
        return self.output(source, frame, int((original.astype("string") != frame[output].astype("string")).fillna(False).sum()), "standardize", [field])


class SplitColumnRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("field"): raise NodeExecutionError(self.node_id, "请选择拆分字段")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); field = str(self.config["field"]); self.require_columns(source.df, [field]); frame = source.df.copy(); method = str(self.config.get("method", "delimiter")); values = frame[field].astype("string")
        try:
            if method == "delimiter": parts = values.str.split(str(self.config.get("delimiter", ",")), n=int(self.config.get("max_split", -1)))
            elif method == "regex": pattern = _guard_regex(str(self.config.get("pattern", ""))); parts = values.map(lambda value: pattern.split(value, timeout=REGEX_TIMEOUT_SECONDS) if not _is_missing(value) else [])
            elif method == "fixed":
                length = int(self.config.get("length", 1)); parts = values.map(lambda value: [value[index:index+length] for index in range(0, len(value), length)] if not _is_missing(value) else [])
            elif method == "position":
                positions = sorted(int(value) for value in self.config.get("positions", [])); parts = values.map(lambda value: [value[a:b] for a, b in zip([0, *positions], [*positions, None])] if not _is_missing(value) else [])
            elif method == "json_path":
                path = str(self.config.get("path", "")).split(".")
                def extract(value: Any) -> list[Any]:
                    current = json.loads(value)
                    for key in path: current = current[key]
                    return current if isinstance(current, list) else [current]
                parts = values.map(extract)
            else: raise ValueError(f"未知拆分方式：{method}")
        except (TypeError, ValueError, KeyError, json.JSONDecodeError, re.error, timeout_regex.error, TimeoutError) as exc: raise NodeExecutionError(self.node_id, f"字段拆分配置无效：{exc}") from exc
        if self.config.get("to_rows", False):
            frame[field] = parts; result = frame.explode(field, ignore_index=True)
        else:
            output_fields = [str(name) for name in self.config.get("output_fields", [])]
            width = max((len(value) if isinstance(value, list) else 0 for value in parts), default=0)
            if not output_fields: output_fields = [f"{field}_{index+1}" for index in range(width)]
            for index, name in enumerate(output_fields):
                if name in frame.columns and name != field: raise NodeExecutionError(self.node_id, f"拆分目标字段已存在：{name}")
                frame[name] = parts.map(lambda value: value[index] if isinstance(value, list) and index < len(value) else pd.NA)
            result = frame if self.config.get("keep_original", True) else frame.drop(columns=[field])
        return self.output(source, result, len(source.df), "split_column", [field])


class MergeColumnsRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("fields"): raise NodeExecutionError(self.node_id, "请选择要合并的字段")
        if not self.config.get("output_field"): raise NodeExecutionError(self.node_id, "请输入输出字段名")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); fields = [str(field) for field in self.config["fields"]]; self.require_columns(source.df, fields); frame = source.df.copy(); output = str(self.config["output_field"])
        template = str(self.config.get("template", "")); separator = str(self.config.get("separator", "")); default = str(self.config.get("default", "")); ignore_null = bool(self.config.get("ignore_null", True))
        def merge(row: pd.Series) -> str:
            values = {field: default if _is_missing(row[field]) else str(row[field]) for field in fields}
            if template:
                try: return template.format_map(values)
                except KeyError as exc: raise NodeExecutionError(self.node_id, f"模板引用未知字段：{exc}") from exc
            selected = [values[field] for field in fields if not (ignore_null and _is_missing(row[field]))]
            return separator.join(selected)
        frame[output] = frame.apply(merge, axis=1)
        if self.config.get("drop_sources", False): frame = frame.drop(columns=[field for field in fields if field != output])
        return self.output(source, frame, len(frame), "merge_columns", fields)


class ReplaceRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not self.config.get("field"): raise NodeExecutionError(self.node_id, "请选择替换字段")
        if not isinstance(self.config.get("rules", []), list): raise NodeExecutionError(self.node_id, "rules 必须是数组")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); field = str(self.config["field"]); self.require_columns(source.df, [field]); frame = source.df.copy(); original = frame[field]; values = original.astype("string")
        matched_any = pd.Series(False, index=frame.index)
        for rule in self.config.get("rules", []):
            mode = str(rule.get("mode", "exact")); match_text = str(rule.get("match", "")); replacement = rule.get("replacement", pd.NA); ignore_case = bool(rule.get("ignore_case", False)); trim = bool(rule.get("trim", False)); compare = values.str.strip() if trim else values
            if mode == "exact": mask = compare.str.casefold().eq(match_text.casefold()) if ignore_case else compare.eq(match_text)
            elif mode == "contains": mask = compare.str.contains(re.escape(match_text), case=not ignore_case, regex=True, na=False)
            elif mode == "starts": mask = compare.str.casefold().str.startswith(match_text.casefold(), na=False) if ignore_case else compare.str.startswith(match_text, na=False)
            elif mode == "ends": mask = compare.str.casefold().str.endswith(match_text.casefold(), na=False) if ignore_case else compare.str.endswith(match_text, na=False)
            elif mode == "regex":
                try: pattern = _guard_regex(match_text)
                except (ValueError, re.error, timeout_regex.error) as exc: raise NodeExecutionError(self.node_id, f"替换正则无效：{exc}") from exc
                try:
                    mask = compare.str.slice(0, MAX_REGEX_CELL).map(lambda value: bool(pattern.search(value, timeout=REGEX_TIMEOUT_SECONDS)) if not _is_missing(value) else False)
                except TimeoutError as exc:
                    raise NodeExecutionError(self.node_id, "替换正则执行超过单值 50ms 安全时限") from exc
            else: raise NodeExecutionError(self.node_id, f"未知替换模式：{mode}")
            if self.config.get("stop_after_match", True): mask &= ~matched_any
            if mode == "regex":
                try:
                    values.loc[mask] = values.loc[mask].map(lambda value: pattern.sub(str(replacement), value, timeout=REGEX_TIMEOUT_SECONDS))
                except TimeoutError as exc:
                    raise NodeExecutionError(self.node_id, "替换正则执行超过单值 50ms 安全时限") from exc
            elif mode == "contains": values.loc[mask] = values.loc[mask].str.replace(match_text, str(replacement), case=not ignore_case, regex=False)
            else: values.loc[mask] = replacement
            matched_any |= mask
        frame[field] = values
        return self.output(source, frame, int(matched_any.sum()), "replace", [field])


class ValidateRuntime(CleaningRuntime):
    def validate(self) -> None:
        if not isinstance(self.config.get("rules", []), list): raise NodeExecutionError(self.node_id, "rules 必须是数组")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data); frame = source.df.copy(); failures: list[list[str]] = [[] for _ in range(len(frame))]
        for index, rule in enumerate(self.config.get("rules", [])):
            if not isinstance(rule, dict): raise NodeExecutionError(self.node_id, "校验规则必须是对象")
            field = str(rule.get("field", "")); self.require_columns(frame, [field]); series = frame[field]; rule_type = str(rule.get("type", "required")); rule_id = str(rule.get("id", f"rule_{index+1}"))
            try: mask = self._failure_mask(frame, series, rule_type, rule)
            except (TypeError, ValueError, re.error, timeout_regex.error, TimeoutError) as exc: raise NodeExecutionError(self.node_id, f"校验规则 {rule_id} 无效：{exc}") from exc
            for position in range(len(frame)):
                if bool(mask.iloc[position]): failures[position].append(rule_id)
            self.add_row_errors(mask, field, "VALIDATION_FAILED", f"未通过规则 {rule_id}", series)
        error_counts = pd.Series([len(items) for items in failures], index=frame.index); passed = error_counts.eq(0)
        frame["validation_passed"] = passed; frame["validation_errors"] = [",".join(items) for items in failures]; frame["validation_error_count"] = error_counts
        self.rejected = TableData(frame.loc[~passed].copy(), source.metadata.copy())
        output = str(self.config.get("output", "all")); result = frame.loc[passed].copy() if output == "passed" else frame.loc[~passed].copy() if output == "failed" else frame
        return self.output(source, result, int((~passed).sum()), "validate")

    def _failure_mask(self, frame: pd.DataFrame, series: pd.Series, rule_type: str, rule: dict[str, Any]) -> pd.Series:
        if rule_type == "required": return series.isna() | series.astype("string").str.strip().eq("").fillna(False)
        if rule_type == "type":
            target = str(rule.get("value"))
            converted = CastRuntime(self.node_id, {})._convert(series, target, rule)
            return series.notna() & converted.isna()
        if rule_type == "min":
            numeric = pd.to_numeric(series, errors="coerce")
            return series.notna() & (numeric.isna() | (numeric < float(rule["value"])))
        if rule_type == "max":
            numeric = pd.to_numeric(series, errors="coerce")
            return series.notna() & (numeric.isna() | (numeric > float(rule["value"])))
        if rule_type == "min_length": return series.astype("string").str.len() < int(rule["value"])
        if rule_type == "max_length": return series.astype("string").str.len() > int(rule["value"])
        if rule_type == "regex": pattern = _guard_regex(str(rule["value"])); return ~series.astype("string").str.slice(0, MAX_REGEX_CELL).map(lambda value: bool(pattern.search(value, timeout=REGEX_TIMEOUT_SECONDS)) if not _is_missing(value) else False)
        if rule_type == "enum": return ~series.isin(rule.get("values", []))
        if rule_type == "unique": return series.duplicated(keep=False)
        if rule_type == "field_compare":
            other = str(rule.get("other_field", "")); self.require_columns(frame, [other]); operator = str(rule.get("operator", "=")); return {"=": series != frame[other], "!=": series == frame[other], ">": ~(series > frame[other]), "<": ~(series < frame[other])}[operator]
        if rule_type == "date_range":
            dates = pd.to_datetime(series, errors="coerce", format="mixed"); return ~dates.between(pd.to_datetime(rule.get("min")), pd.to_datetime(rule.get("max")))
        raise ValueError(f"未知校验类型：{rule_type}")
