from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from wanxiang_table.core.events import RunStatus

if TYPE_CHECKING:
    from wanxiang_table.core.operator_models import OperatorResult
    from wanxiang_table.data.table_data import TableData


@dataclass(slots=True)
class ExecutionContext:
    results: dict[str, "TableData"] = field(default_factory=dict)
    logs: list[str] = field(default_factory=list)
    status: dict[str, RunStatus] = field(default_factory=dict)
    operator_results: dict[str, "OperatorResult"] = field(default_factory=dict)
