from __future__ import annotations

from time import perf_counter

import pandas as pd
import pytest

from wanxiang_table.core.exceptions import NodeExecutionError
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.registry import default_registry


def run_operator(type_name: str, frame: pd.DataFrame, config: dict):  # type: ignore[no-untyped-def]
    registry = default_registry()
    merged = registry.default_config(type_name)
    merged.update(config)
    return registry.create(type_name, "node", merged).run(TableData(frame))


def test_select_columns_keeps_order_and_input_is_immutable() -> None:
    original = pd.DataFrame({"姓名": ["张三"], "手机号": ["13800000000"], "备注": ["x"]})
    before = original.copy(deep=True)

    result = run_operator("clean.select_columns", original, {"fields": ["手机号", "姓名"]})

    assert result.data.columns() == ["手机号", "姓名"]
    pd.testing.assert_frame_equal(original, before)
    assert result.statistics.input_row_count == result.statistics.output_row_count == 1


def test_filter_supports_nested_and_or() -> None:
    frame = pd.DataFrame({"金额": [50, 150, 200], "状态": ["完成", "待办", "完成"]})
    group = {
        "logic": "AND",
        "conditions": [
            {"field": "金额", "operator": ">=", "value": 100},
            {"logic": "OR", "conditions": [{"field": "状态", "operator": "=", "value": "完成"}]},
        ],
    }

    result = run_operator("clean.filter", frame, {"group": group})

    assert result.data.df["金额"].tolist() == [200]
    assert result.statistics.removed_row_count == 2
    assert result.rejected is not None


def test_modify_columns_renames_copies_and_deletes() -> None:
    result = run_operator(
        "clean.modify_columns",
        pd.DataFrame({"xm": ["张三"], "sjh": ["138"], "备注": ["x"]}),
        {"rename": {"xm": "姓名"}, "copies": {"sjh": "联系电话"}, "delete": ["备注"]},
    )

    assert result.data.columns() == ["姓名", "sjh", "联系电话"]


def test_deduplicate_can_mark_or_remove() -> None:
    frame = pd.DataFrame({"编号": [1, 1, 2], "值": ["a", "b", "c"]})
    removed = run_operator("clean.deduplicate", frame, {"fields": ["编号"], "keep": "last"})
    marked = run_operator("clean.deduplicate", frame, {"fields": ["编号"], "mark_only": True})

    assert removed.data.df["值"].tolist() == ["b", "c"]
    assert marked.data.df["is_duplicate"].tolist() == [True, True, False]


@pytest.mark.parametrize(("keep", "expected"), [("max", 20), ("latest", 20), ("min", 10), ("earliest", 10)])
def test_deduplicate_extreme_strategies_keep_the_correct_row(keep: str, expected: int) -> None:
    result = run_operator(
        "clean.deduplicate",
        pd.DataFrame({"key": [1, 1], "order": [10, 20]}),
        {"fields": ["key"], "keep": keep, "sort_field": "order"},
    )

    assert result.data.df["order"].tolist() == [expected]


def test_missing_values_supports_invalid_tokens_and_median() -> None:
    frame = pd.DataFrame({"年龄": [10, None, 30], "备注": ["x", "NULL", "y"]})
    numeric = run_operator("clean.missing_values", frame, {"fields": ["年龄"], "method": "median"})
    text = run_operator("clean.missing_values", frame, {"fields": ["备注"], "method": "fill_fixed", "value": "无"})

    assert numeric.data.df["年龄"].tolist() == [10, 20, 30]
    assert text.data.df["备注"].tolist() == ["x", "无", "y"]


def test_cast_records_errors_without_silent_loss() -> None:
    frame = pd.DataFrame({"数量": ["10", "错误", "20"]})
    result = run_operator("clean.cast", frame, {"conversions": [{"field": "数量", "type": "integer"}], "error_strategy": "record"})

    assert result.data.df["数量"].tolist()[0] == 10
    assert pd.isna(result.data.df["数量"].tolist()[1])
    assert result.statistics.error_row_count == 1
    assert result.errors[0].code == "TYPE_CONVERSION_FAILED"


def test_structured_errors_mask_sensitive_values() -> None:
    result = run_operator(
        "clean.cast",
        pd.DataFrame({"手机号": ["13800000000"]}),
        {"conversions": [{"field": "手机号", "type": "integer", "format": "invalid"}]},
    )

    # A deliberately non-numeric phone-like value must never be copied into error details.
    invalid = run_operator(
        "clean.cast",
        pd.DataFrame({"手机号": ["not-a-phone"]}),
        {"conversions": [{"field": "手机号", "type": "integer"}]},
    )
    assert result.errors == []
    assert invalid.errors[0].value == "***"


def test_string_rules_execute_in_order_with_chinese() -> None:
    result = run_operator(
        "clean.string",
        pd.DataFrame({"编码": ["  ａｂ-12\n"]}),
        {"field": "编码", "rules": [{"operation": "trim"}, {"operation": "full_to_half"}, {"operation": "remove_newlines"}, {"operation": "upper"}]},
    )

    assert result.data.df.loc[0, "编码"] == "AB-12"


def test_datetime_extracts_month_and_reports_invalid() -> None:
    frame = pd.DataFrame({"日期": ["2024-02-29", "坏日期"]})
    result = run_operator("clean.datetime", frame, {"field": "日期", "operation": "extract_month", "output_field": "月份"})

    assert result.data.df.loc[0, "月份"] == 2
    assert result.statistics.error_row_count == 1


def test_regex_extracts_and_rejects_dangerous_pattern() -> None:
    extracted = run_operator("clean.regex", pd.DataFrame({"文本": ["订单A-123"]}), {"field": "文本", "mode": "extract", "pattern": r"\d+", "output_field": "编号"})
    assert extracted.data.df.loc[0, "编号"] == "123"

    with pytest.raises(NodeExecutionError, match="高风险"):
        run_operator("clean.regex", pd.DataFrame({"文本": ["aaaa"]}), {"field": "文本", "pattern": "(a+)+$"})

    with pytest.raises(NodeExecutionError, match="高风险"):
        run_operator("clean.regex", pd.DataFrame({"文本": ["aaaa"]}), {"field": "文本", "pattern": "^(a|aa)+$"})


@pytest.mark.parametrize("mode", ["replace", "delete", "split"])
def test_regex_transforms_preserve_the_unprocessed_long_tail(mode: str) -> None:
    value = "A" * 10_000 + "TAIL"
    result = run_operator(
        "clean.regex",
        pd.DataFrame({"text": [value]}),
        {"field": "text", "mode": mode, "pattern": "A", "replacement": "B", "output_field": "result"},
    )

    output = result.data.df.loc[0, "result"]
    if isinstance(output, list):
        assert output[-1].endswith("TAIL")
    else:
        assert output.endswith("TAIL")


def test_regex_runtime_enforces_a_real_timeout() -> None:
    started = perf_counter()
    with pytest.raises(NodeExecutionError, match="50ms"):
        run_operator(
            "clean.regex",
            pd.DataFrame({"text": ["a" * 9_999 + "b"]}),
            {"field": "text", "mode": "match", "pattern": r"a{1,10000}a{1,10000}$"},
        )

    assert perf_counter() - started < 1.0


def test_mapping_counts_unmatched_and_keeps_value() -> None:
    result = run_operator("clean.map_values", pd.DataFrame({"性别": ["1", "2", "9"]}), {"field": "性别", "mapping": {"1": "男", "2": "女"}})

    assert result.data.df["性别"].tolist() == ["男", "女", "9"]
    assert "未匹配 1 条" in result.warnings[0]


def test_mapping_can_map_a_known_key_to_null() -> None:
    result = run_operator("clean.map_values", pd.DataFrame({"code": ["x"]}), {"field": "code", "mapping": {"x": None}})

    assert pd.isna(result.data.df.loc[0, "code"])
    assert "未匹配 0 条" in result.warnings[0]


def test_outlier_iqr_marks_extreme_value() -> None:
    result = run_operator("clean.outliers", pd.DataFrame({"金额": [10, 11, 12, 1000]}), {"field": "金额", "method": "iqr", "action": "mark"})

    assert result.data.df["is_abnormal"].tolist() == [False, False, False, True]


def test_standardize_phone_and_gender() -> None:
    phone = run_operator("clean.standardize", pd.DataFrame({"手机号": ["+86 138-0000-0000"]}), {"field": "手机号", "kind": "phone"})
    gender = run_operator("clean.standardize", pd.DataFrame({"性别": ["MALE", "女性", "?"]}), {"field": "性别", "kind": "gender"})

    assert phone.data.df.loc[0, "手机号"] == "13800000000"
    assert gender.data.df["性别"].tolist() == ["男", "女", "未知"]


def test_split_and_merge_columns() -> None:
    split = run_operator("clean.split_column", pd.DataFrame({"地区": ["广东/深圳"]}), {"field": "地区", "delimiter": "/", "output_fields": ["省", "市"]})
    merged = run_operator("clean.merge_columns", split.data.df, {"fields": ["省", "市"], "output_field": "地址", "separator": "-"})

    assert split.data.df.loc[0, "省"] == "广东"
    assert merged.data.df.loc[0, "地址"] == "广东-深圳"


def test_replace_applies_ordered_rules() -> None:
    result = run_operator("clean.replace", pd.DataFrame({"状态": [" done "]}), {"field": "状态", "rules": [{"mode": "exact", "match": "done", "replacement": "完成", "trim": True}]})

    assert result.data.df.loc[0, "状态"] == "完成"


def test_validate_adds_stable_error_fields() -> None:
    rules = [{"id": "phone_required", "field": "手机号", "type": "required"}, {"id": "phone_format", "field": "手机号", "type": "regex", "value": r"^1\d{10}$"}]
    result = run_operator("clean.validate", pd.DataFrame({"手机号": ["13800000000", "", "123"]}), {"rules": rules, "output": "all"})

    assert result.data.df["validation_passed"].tolist() == [True, False, False]
    assert result.statistics.error_row_count >= 2


def test_numeric_validation_rejects_non_numeric_text() -> None:
    result = run_operator(
        "clean.validate",
        pd.DataFrame({"amount": ["abc", "2"]}),
        {"rules": [{"id": "min", "field": "amount", "type": "min", "value": 1}]},
    )

    assert result.data.df["validation_passed"].tolist() == [False, True]


def test_error_row_count_is_unique_and_not_limited_by_error_details() -> None:
    values = [""] * 101
    result = run_operator(
        "clean.validate",
        pd.DataFrame({"value": values}),
        {"rules": [{"id": "r1", "field": "value", "type": "required"}, {"id": "r2", "field": "value", "type": "required"}]},
    )

    assert result.statistics.error_row_count == 101
    assert len(result.errors) == 100


@pytest.mark.parametrize(
    ("strategy", "expected_rows", "expected_value"),
    [("record", 2, None), ("keep", 2, "not-json"), ("default", 2, []), ("drop", 1, None)],
)
def test_array_cast_applies_row_level_error_strategy(strategy: str, expected_rows: int, expected_value) -> None:  # type: ignore[no-untyped-def]
    result = run_operator(
        "clean.cast",
        pd.DataFrame({"payload": ["[1, 2]", "not-json"]}),
        {"conversions": [{"field": "payload", "type": "array", "error_strategy": strategy, "default": []}]},
    )

    assert result.statistics.output_row_count == expected_rows
    assert result.statistics.error_row_count == 1
    if strategy in {"record", "keep", "default"}:
        actual = result.data.df.iloc[1]["payload"]
        assert pd.isna(actual) if expected_value is None else actual == expected_value


def test_disabled_operator_passes_through_with_zero_affected_rows() -> None:
    registry = default_registry(); config = registry.default_config("clean.select_columns"); config.update({"fields": ["a"], "_enabled": False})
    result = registry.create("clean.select_columns", "node", config).run(TableData(pd.DataFrame({"a": [1], "b": [2]})), enabled=False)

    assert result.data.columns() == ["a", "b"]
    assert result.statistics.affected_row_count == 0
    assert "已禁用" in result.warnings[0]


@pytest.mark.parametrize(
    ("type_name", "config"),
    [
        ("clean.select_columns", {"fields": ["a"]}),
        ("clean.filter", {"group": {"logic": "AND", "conditions": [{"field": "a", "operator": "=", "value": "x"}]}}),
        ("clean.modify_columns", {"rename": {"a": "b"}}),
        ("clean.deduplicate", {"fields": ["a"]}),
        ("clean.missing_values", {"fields": ["a"], "method": "fill_fixed", "value": "x"}),
        ("clean.cast", {"conversions": [{"field": "a", "type": "string"}]}),
        ("clean.string", {"field": "a", "rules": [{"operation": "trim"}]}),
        ("clean.datetime", {"field": "a", "operation": "parse"}),
        ("clean.regex", {"field": "a", "pattern": "x", "mode": "match"}),
        ("clean.map_values", {"field": "a", "mapping": {"x": "y"}}),
        ("clean.outliers", {"field": "a", "method": "range", "min": 0, "max": 1}),
        ("clean.standardize", {"field": "a", "kind": "phone"}),
        ("clean.split_column", {"field": "a", "delimiter": ",", "output_fields": ["x"]}),
        ("clean.merge_columns", {"fields": ["a"], "output_field": "x"}),
        ("clean.replace", {"field": "a", "rules": [{"mode": "exact", "match": "x", "replacement": "y"}]}),
        ("clean.validate", {"rules": [{"field": "a", "type": "required"}]}),
    ],
)
def test_all_cleaning_operators_preserve_empty_input(type_name: str, config: dict) -> None:
    result = run_operator(type_name, pd.DataFrame(columns=["a"]), config)

    assert result.statistics.input_row_count == 0
    assert result.statistics.output_row_count == 0
