from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from wanxiang_table.data.table_data import TableData


@dataclass(frozen=True, slots=True)
class FieldSchema:
    name: str
    type: str
    nullable: bool
    display_name: str | None = None
    original_name: str | None = None
    sample_values: tuple[Any, ...] = ()


@dataclass(slots=True)
class OperatorStatistics:
    input_row_count: int = 0
    output_row_count: int = 0
    affected_row_count: int = 0
    removed_row_count: int = 0
    error_row_count: int = 0
    execution_duration_ms: float = 0.0


@dataclass(frozen=True, slots=True)
class OperatorError:
    code: str
    message: str
    row_index: int | None = None
    field: str | None = None
    value: Any = None


@dataclass(frozen=True, slots=True)
class FieldLineage:
    output_field: str
    source_fields: tuple[str, ...]
    operator_id: str
    transformation: str


@dataclass(frozen=True, slots=True)
class OperatorHelp:
    title: str
    summary: str
    use_cases: tuple[str, ...] = ()
    configuration_guide: tuple[str, ...] = ()
    examples: tuple[str, ...] = ()
    precautions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OperatorDefinition:
    type: str
    name: str
    category: str
    description: str
    default_config: dict[str, Any]
    help: OperatorHelp
    input_ports: tuple[str, ...] = ("in",)


@dataclass(slots=True)
class OperatorResult:
    success: bool
    data: "TableData"
    schema: list[FieldSchema]
    statistics: OperatorStatistics
    warnings: list[str] = field(default_factory=list)
    errors: list[OperatorError] = field(default_factory=list)
    lineage: list[FieldLineage] = field(default_factory=list)
    rejected: "TableData | None" = None
