from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from wanxiang_table.core.exceptions import WorkflowValidationError
from wanxiang_table.core.operator_models import OperatorDefinition, OperatorHelp
from wanxiang_table.operators.base import NodeRuntime
from wanxiang_table.operators.cleaning import (
    CastRuntime,
    DateTimeRuntime,
    DeduplicateRuntime,
    FilterRowsRuntime,
    MapValuesRuntime,
    MergeColumnsRuntime,
    MissingValuesRuntime,
    ModifyColumnsRuntime,
    OutlierRuntime,
    RegexRuntime,
    ReplaceRuntime,
    SelectColumnsRuntime,
    SplitColumnRuntime,
    StandardizeRuntime,
    StringCleanRuntime,
    ValidateRuntime,
)
from wanxiang_table.operators.definitions import DEFINITIONS
from wanxiang_table.operators.export_xlsx import ExportXlsxRuntime
from wanxiang_table.operators.filter_equals import FilterEqualsRuntime
from wanxiang_table.operators.input_xlsx import InputXlsxRuntime
from wanxiang_table.operators.model_operators import AggregateRuntime, ComputeRuntime, LeftJoinRuntime, SortRuntime


RuntimeFactory = Callable[[str, dict[str, Any]], NodeRuntime]


@dataclass(frozen=True, slots=True)
class Registration:
    factory: RuntimeFactory
    definition: OperatorDefinition


class NodeRegistry:
    def __init__(self) -> None:
        self._registrations: dict[str, Registration] = {}

    def register(self, type_name: str, factory: RuntimeFactory, definition: OperatorDefinition | None = None) -> None:
        fallback = OperatorDefinition(
            type_name,
            type_name,
            "internal",
            "测试或内部节点",
            {},
            OperatorHelp(type_name, "测试或内部节点"),
        )
        self._registrations[type_name] = Registration(factory, definition or DEFINITIONS.get(type_name, fallback))

    def create(self, type_name: str, node_id: str, config: dict[str, Any]) -> NodeRuntime:
        try:
            return self._registrations[type_name].factory(node_id, config)
        except KeyError as exc:
            raise WorkflowValidationError(f"未知节点类型：{type_name}") from exc

    def supports(self, type_name: str) -> bool:
        return type_name in self._registrations

    def definition(self, type_name: str) -> OperatorDefinition:
        try:
            return self._registrations[type_name].definition
        except KeyError as exc:
            raise WorkflowValidationError(f"未知节点类型：{type_name}") from exc

    def definitions(self) -> list[OperatorDefinition]:
        return [registration.definition for registration in self._registrations.values()]

    def default_config(self, type_name: str) -> dict[str, Any]:
        return deepcopy(self.definition(type_name).default_config)

    def input_ports(self, type_name: str) -> tuple[str, ...]:
        return self.definition(type_name).input_ports

    def validate_config_shape(self, type_name: str, config: dict[str, Any]) -> None:
        if not isinstance(config, dict):
            raise WorkflowValidationError("节点 config 必须是对象")
        if "_enabled" in config and not isinstance(config["_enabled"], bool):
            raise WorkflowValidationError("节点配置 _enabled 必须是布尔值")
        if type_name == "input.xlsx" and "header_row" in config:
            try:
                header_row = int(config["header_row"])
            except (TypeError, ValueError) as exc:
                raise WorkflowValidationError("节点配置 header_row 必须是整数") from exc
            if header_row < 1:
                raise WorkflowValidationError("节点配置 header_row 必须大于等于 1")


def default_registry() -> NodeRegistry:
    registry = NodeRegistry()
    factories: dict[str, RuntimeFactory] = {
        "input.xlsx": InputXlsxRuntime,
        "filter.equals": FilterEqualsRuntime,
        "sort": SortRuntime,
        "compute": ComputeRuntime,
        "join.left": LeftJoinRuntime,
        "aggregate": AggregateRuntime,
        "export.xlsx": ExportXlsxRuntime,
        "clean.select_columns": SelectColumnsRuntime,
        "clean.filter": FilterRowsRuntime,
        "clean.modify_columns": ModifyColumnsRuntime,
        "clean.deduplicate": DeduplicateRuntime,
        "clean.missing_values": MissingValuesRuntime,
        "clean.cast": CastRuntime,
        "clean.string": StringCleanRuntime,
        "clean.datetime": DateTimeRuntime,
        "clean.regex": RegexRuntime,
        "clean.map_values": MapValuesRuntime,
        "clean.outliers": OutlierRuntime,
        "clean.standardize": StandardizeRuntime,
        "clean.split_column": SplitColumnRuntime,
        "clean.merge_columns": MergeColumnsRuntime,
        "clean.replace": ReplaceRuntime,
        "clean.validate": ValidateRuntime,
    }
    for type_name, factory in factories.items():
        registry.register(type_name, factory, DEFINITIONS[type_name])
    return registry
