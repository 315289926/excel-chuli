from __future__ import annotations

from abc import ABC, abstractmethod
from time import perf_counter
from typing import Any

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.core.operator_models import FieldLineage, OperatorError, OperatorResult, OperatorStatistics
from wanxiang_table.data.table_data import TableData


InputPayload = TableData | dict[str, TableData] | None


class NodeRuntime(ABC):
    def __init__(self, node_id: str, config: dict[str, Any]) -> None:
        self.node_id = node_id
        self.config = config
        self.affected_row_count = 0
        self.warnings: list[str] = []
        self.errors: list[OperatorError] = []
        self.error_rows: set[object] = set()
        self.lineage: list[FieldLineage] = []
        self.rejected: TableData | None = None

    @abstractmethod
    def validate(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def execute(self, data: TableData | None) -> TableData:
        raise NotImplementedError

    def execute_inputs(self, inputs: dict[str, TableData]) -> TableData:
        """Run a normal one-input operator with its first connected input."""
        return self.execute(next(iter(inputs.values()), None))

    @staticmethod
    def _primary_input(data: InputPayload) -> TableData | None:
        if isinstance(data, dict):
            return data.get("left") or data.get("in") or next(iter(data.values()), None)
        return data

    def run(self, data: InputPayload, enabled: bool = True) -> OperatorResult:
        self.affected_row_count = 0
        self.warnings = []
        self.errors = []
        self.error_rows = set()
        self.lineage = []
        self.rejected = None
        started = perf_counter()
        primary_input = self._primary_input(data)
        input_rows = primary_input.row_count() if primary_input is not None else 0
        if isinstance(data, dict):
            safe_input: InputPayload = {port: value.copy(deep=True) for port, value in data.items()}
        else:
            safe_input = data.copy(deep=True) if data is not None else None
        if not enabled:
            if primary_input is None:
                raise NodeExecutionError(self.node_id, "无输入节点不能被禁用")
            output = self._primary_input(safe_input)
            assert output is not None
            self.warnings.append("算子已禁用，输入数据已直接传递")
        else:
            self.validate()
            output = self.execute_inputs(safe_input) if isinstance(safe_input, dict) else self.execute(safe_input)
        if not isinstance(output, TableData):
            raise NodeExecutionError(self.node_id, "算子未返回 TableData")
        output_rows = output.row_count()
        statistics = OperatorStatistics(
            input_row_count=input_rows,
            output_row_count=output_rows,
            affected_row_count=max(0, int(self.affected_row_count)),
            removed_row_count=max(0, input_rows - output_rows),
            error_row_count=len(self.error_rows),
            execution_duration_ms=(perf_counter() - started) * 1000,
        )
        return OperatorResult(
            success=True,
            data=output,
            schema=output.infer_schema(),
            statistics=statistics,
            warnings=list(self.warnings),
            errors=list(self.errors),
            lineage=list(self.lineage),
            rejected=self.rejected,
        )
