from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pandas as pd

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.core.operator_models import FieldLineage
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.base import NodeRuntime


class ModelRuntime(NodeRuntime):
    def require_data(self, data: TableData | None) -> TableData:
        if data is None:
            raise NodeExecutionError(self.node_id, "算子缺少输入数据")
        return data

    def require_columns(self, frame: pd.DataFrame, fields: list[str]) -> None:
        missing = [field for field in fields if field not in frame.columns]
        if missing:
            raise NodeExecutionError(self.node_id, f"字段不存在：{', '.join(missing)}")

    def output(self, source: TableData, frame: pd.DataFrame, affected: int, transformation: str, source_fields: list[str] | None = None) -> TableData:
        self.affected_row_count = max(0, int(affected))
        fields = source_fields or [str(column) for column in source.df.columns]
        self.lineage = [
            FieldLineage(str(column), tuple(field for field in fields if field in source.df.columns), self.node_id, transformation)
            for column in frame.columns
        ]
        return TableData(frame, {**source.metadata, "last_operator": self.node_id})


class SortRuntime(ModelRuntime):
    def validate(self) -> None:
        sorts = self.config.get("sorts")
        if not sorts:
            column = str(self.config.get("column", "")).strip()
            sorts = [{"column": column, "order": self.config.get("order", "asc")}]
        if not isinstance(sorts, list) or not sorts:
            raise NodeExecutionError(self.node_id, "排序字段不能为空")
        for item in sorts:
            if not isinstance(item, dict) or not str(item.get("column", "")).strip():
                raise NodeExecutionError(self.node_id, "排序规则必须选择字段")
            if str(item.get("order", "asc")).lower() not in {"asc", "desc"}:
                raise NodeExecutionError(self.node_id, "排序方向只能是升序或降序")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        self.validate()
        sorts = self.config.get("sorts") or [{"column": self.config.get("column"), "order": self.config.get("order", "asc")}]
        columns = [str(item["column"]) for item in sorts]
        self.require_columns(source.df, columns)
        ascending = [str(item.get("order", "asc")).lower() == "asc" for item in sorts]
        frame = source.df.sort_values(columns, ascending=ascending, kind="stable", na_position="last").reset_index(drop=True)
        return self.output(source, frame, len(frame), "sort")


class ComputeRuntime(ModelRuntime):
    def validate(self) -> None:
        if not str(self.config.get("name", "")).strip():
            raise NodeExecutionError(self.node_id, "计算字段名称不能为空")
        if not str(self.config.get("formula", "")).strip():
            raise NodeExecutionError(self.node_id, "计算公式不能为空")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        self.validate()
        frame = source.df.copy()
        try:
            frame[str(self.config["name"])] = _evaluate_formula(str(self.config["formula"]), frame)
        except (ValueError, KeyError, TypeError, SyntaxError) as exc:
            raise NodeExecutionError(self.node_id, f"计算公式无法执行：{exc}") from exc
        referenced = [name for name in frame.columns if name in str(self.config["formula"])]
        return self.output(source, frame, len(frame), "compute", referenced)


class AggregateRuntime(ModelRuntime):
    def validate(self) -> None:
        groups = self.config.get("group", self.config.get("groups", []))
        aggregations = self.config.get("aggregate", self.config.get("aggregations", {}))
        if not isinstance(groups, list) or not groups:
            raise NodeExecutionError(self.node_id, "至少选择一个分组字段")
        if not isinstance(aggregations, dict) or not aggregations:
            raise NodeExecutionError(self.node_id, "至少选择一个统计字段")
        allowed = {"sum", "avg", "mean", "count", "max", "min"}
        for field, operation in aggregations.items():
            if not str(field).strip() or str(operation).lower() not in allowed:
                raise NodeExecutionError(self.node_id, "统计规则包含无效字段或函数")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        self.validate()
        groups = [str(item) for item in self.config.get("group", self.config.get("groups", []))]
        aggregations = {str(k): str(v).lower() for k, v in self.config.get("aggregate", self.config.get("aggregations", {})).items()}
        overlap = sorted(set(groups) & set(aggregations))
        if overlap:
            raise NodeExecutionError(self.node_id, f"分组字段不能同时作为统计字段：{', '.join(overlap)}")
        self.require_columns(source.df, groups + list(aggregations))
        normalized = {field: ("mean" if operation == "avg" else operation) for field, operation in aggregations.items()}
        frame = source.df.groupby(groups, dropna=False, sort=False).agg(normalized).reset_index()
        frame.columns = ["_".join(str(part) for part in column if str(part) != "") if isinstance(column, tuple) else str(column) for column in frame.columns]
        return self.output(source, frame, len(frame), "aggregate", groups + list(aggregations))


class LeftJoinRuntime(ModelRuntime):
    def validate(self) -> None:
        path = str(self.config.get("right_path", "")).strip()
        if path and (Path(path).suffix.lower() != ".xlsx" or not Path(path).is_file()):
            raise NodeExecutionError(self.node_id, f"右侧 Excel 文件不存在或格式不支持：{path}")
        if not str(self.config.get("left_key", "")).strip() or not str(self.config.get("right_key", "")).strip():
            raise NodeExecutionError(self.node_id, "请选择左右关联字段")

    def execute(self, data: TableData | None) -> TableData:
        source = self.require_data(data)
        self.validate()
        if not str(self.config.get("right_path", "")).strip():
            raise NodeExecutionError(self.node_id, "左连接需要左、右两条输入连线")
        left_key = str(self.config["left_key"])
        right_key = str(self.config["right_key"])
        self.require_columns(source.df, [left_key])
        try:
            right = pd.read_excel(self.config["right_path"], sheet_name=self.config.get("right_sheet") or 0, engine="openpyxl")
        except Exception as exc:
            raise NodeExecutionError(self.node_id, f"读取右侧 Excel 失败：{exc}") from exc
        return self._merge(source, TableData(right, {"source": str(self.config["right_path"]), "sheet": str(self.config.get("right_sheet") or 0)}), left_key, right_key)

    def execute_inputs(self, inputs: dict[str, TableData]) -> TableData:
        left = inputs.get("left")
        right = inputs.get("right")
        if left is None or right is None:
            raise NodeExecutionError(self.node_id, "左连接需要左、右两条输入连线")
        self.validate()
        return self._merge(left, right, str(self.config["left_key"]), str(self.config["right_key"]))

    def _merge(self, source: TableData, right_data: TableData, left_key: str, right_key: str) -> TableData:
        self.require_columns(source.df, [left_key])
        right = right_data.df
        if right_key not in right.columns:
            raise NodeExecutionError(self.node_id, f"右表字段不存在：{right_key}")
        duplicate_count = int(right[right_key].duplicated(keep=False).sum())
        if duplicate_count:
            self.warnings.append(f"右表关联字段存在 {duplicate_count} 个重复值，左连接可能产生多行匹配")
        estimated_rows = len(source.df) * max(1, int(right[right_key].value_counts(dropna=False).max() if len(right) else 1))
        if estimated_rows > 5_000_000:
            raise NodeExecutionError(self.node_id, "左连接预计输出超过 500 万行，请先处理右表重复键")
        frame = source.df.merge(right, how="left", left_on=left_key, right_on=right_key, suffixes=("", "_右表"))
        return self.output(source, frame, len(frame), "left_join", [left_key, right_key])


def _evaluate_formula(formula: str, frame: pd.DataFrame) -> Any:
    if len(formula) > 256:
        raise ValueError("计算公式不能超过 256 个字符")
    tree = ast.parse(formula, mode="eval")

    def evaluate(node: ast.AST, depth: int = 0) -> Any:
        if depth > 20:
            raise ValueError("计算公式嵌套层级过深")
        if isinstance(node, ast.Expression):
            return evaluate(node.body, depth + 1)
        if isinstance(node, ast.Name):
            if node.id not in frame.columns:
                raise KeyError(node.id)
            return frame[node.id]
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, bool)):
            if abs(float(node.value)) > 1_000_000_000:
                raise ValueError("数字常量过大")
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand, depth + 1)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)):
            left, right = evaluate(node.left, depth + 1), evaluate(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and isinstance(right, (int, float, bool)) and abs(float(right)) > 12:
                raise ValueError("幂运算指数不能超过 12")
            if isinstance(node.op, ast.Mult) and ((isinstance(left, pd.Series) and left.dtype == object and isinstance(right, (int, float)) and abs(float(right)) > 100) or (isinstance(right, pd.Series) and right.dtype == object and isinstance(left, (int, float)) and abs(float(left)) > 100)):
                raise ValueError("文本重复倍数不能超过 100")
            operations = {ast.Add: lambda: left + right, ast.Sub: lambda: left - right, ast.Mult: lambda: left * right, ast.Div: lambda: left / right, ast.Mod: lambda: left % right, ast.Pow: lambda: left**right}
            return operations[type(node.op)]()
        raise ValueError("仅支持字段、数字和 + - * / % ** 运算")

    return evaluate(tree)
