from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Callable

import pandas as pd

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from wanxiang_table.core.models import NodeSpec
from wanxiang_table.core.operator_models import OperatorResult
from wanxiang_table.data.excel import list_xlsx_sheets
from wanxiang_table.data.table_data import TableData
from wanxiang_table.operators.registry import NodeRegistry, default_registry
from wanxiang_table.ui.preview import PreviewWidget


class NodeConfigDialog(QDialog):
    def __init__(
        self,
        node: NodeSpec,
        parent=None,  # type: ignore[no-untyped-def]
        registry: NodeRegistry | None = None,
        result: OperatorResult | None = None,
        input_data: TableData | dict[str, TableData] | None = None,
        connected_input_ports: set[str] | None = None,
        run_callback: Callable[[], OperatorResult | None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.node = node
        self.registry = registry or default_registry()
        self.definition = self.registry.definition(node.type)
        self.working_config = deepcopy(node.config)
        self.result = result
        self.input_data = input_data
        self.connected_input_ports = connected_input_ports or set()
        self.run_callback = run_callback
        self.fields: dict[str, object] = {}
        self.visual_fields: dict[str, object] = {}
        self.visual_rows: dict[str, QTableWidget] = {}
        self.visual_collectors: dict[str, object] = {}
        self.visual_factories: dict[str, object] = {}
        self.config_tabs: QTabWidget | None = None
        self.editor: QPlainTextEdit | None = None
        self._sheet_source_path = ""
        self._right_sheet_source_path = ""
        self.setWindowTitle(f"配置 · {self.definition.name}")
        self.resize(920, 700)

        title = QLabel(self.definition.name)
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        description = QLabel(self.definition.description)
        description.setWordWrap(True)
        description.setStyleSheet("color: #475569;")
        self.enabled = QCheckBox("启用算子（关闭后输入数据直接传递）")
        self.enabled.setChecked(bool(self.working_config.get("_enabled", True)))
        self.enabled.setEnabled(node.type != "input.xlsx")

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_config_tab(), "参数配置")
        self.input_preview = PreviewWidget()
        preview_input = input_data
        if isinstance(input_data, dict):
            preview_input = input_data.get("left") or input_data.get("in") or next(iter(input_data.values()), None)
        self.input_preview.set_data(preview_input)
        self.tabs.addTab(self.input_preview, "输入数据")
        self.output_preview = PreviewWidget()
        self.output_preview.set_data(result.data if result else None)
        self.tabs.addTab(self.output_preview, "输出数据")
        self.rejected_preview = PreviewWidget()
        self.rejected_preview.set_data(result.rejected if result else None)
        self.tabs.addTab(self.rejected_preview, "错误/拒绝数据")
        self.stats_text = QPlainTextEdit()
        self.stats_text.setReadOnly(True)
        self.tabs.addTab(self.stats_text, "执行统计")
        help_text = QPlainTextEdit(self._help_text())
        help_text.setReadOnly(True)
        self.tabs.addTab(help_text, "使用说明")
        self._refresh_result(result)

        restore = QPushButton("恢复默认值")
        restore.clicked.connect(self.restore_defaults)
        apply_button = QPushButton("应用")
        apply_button.clicked.connect(self.apply_config)
        run_button = QPushButton("运行当前算子")
        run_button.setEnabled(run_callback is not None)
        run_button.clicked.connect(self.run_current)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存配置")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        actions = QHBoxLayout()
        actions.addWidget(restore)
        actions.addWidget(apply_button)
        actions.addWidget(run_button)
        actions.addStretch(1)
        actions.addWidget(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(self.enabled)
        layout.addWidget(self.tabs)
        layout.addLayout(actions)

    def _build_config_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        if self.node.type in {"input.xlsx", "export.xlsx"}:
            form = QFormLayout()
            self._path_field(form, "path", "Excel 文件" if self.node.type == "input.xlsx" else "导出文件", self.node.type == "export.xlsx")
            if self.node.type == "input.xlsx":
                sheet = QComboBox()
                sheet.setEditable(False)
                sheet.setPlaceholderText("选择 Excel 文件后加载工作表")
                self.fields["sheet"] = sheet
                self.sheet_status = QLabel("请选择 Excel 文件后自动读取工作表")
                self.sheet_status.setWordWrap(True)
                form.addRow("工作表 *", sheet)
                form.addRow("", self.sheet_status)
                path_field = self.fields["path"]
                if isinstance(path_field, QLineEdit):
                    path_field.editingFinished.connect(lambda: self._load_sheet_names(path_field.text()))
                self._load_sheet_names(str(self.working_config.get("path", "")))
                spin = QSpinBox()
                spin.setMinimum(1)
                try: spin.setValue(max(1, int(self.working_config.get("header_row", 1))))
                except (TypeError, ValueError): spin.setValue(1)
                self.fields["header_row"] = spin
                form.addRow("表头行 *", spin)
            else:
                self._line_field(form, "sheet", "工作表")
            layout.addLayout(form)
        else:
            self.config_tabs = QTabWidget()
            self.config_tabs.addTab(self._build_visual_form(), "图形化配置")
            advanced = QWidget()
            advanced_layout = QVBoxLayout(advanced)
            label = QLabel("高级配置（JSON）— 仅用于复杂规则或迁移旧工作流；普通操作请使用图形化配置。")
            label.setWordWrap(True)
            advanced_layout.addWidget(label)
            public_config = {key: value for key, value in self.working_config.items() if key != "_enabled"}
            self.editor = QPlainTextEdit(json.dumps(public_config, ensure_ascii=False, indent=2))
            self._initial_editor_text = self.editor.toPlainText()
            self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            self.editor.textChanged.connect(self._update_validation_hint)
            advanced_layout.addWidget(self.editor)
            self.config_tabs.addTab(advanced, "高级 JSON")
            self._last_config_tab = 0
            self.config_tabs.currentChanged.connect(self._on_config_tab_changed)
            self._advanced_locked = self._requires_advanced_config()
            if self._advanced_locked:
                self._last_config_tab = 1
                self.config_tabs.setCurrentIndex(1)
            layout.addWidget(self.config_tabs)
            self.validation_hint = QLabel()
            layout.addWidget(self.validation_hint)
            self._update_validation_hint()
        return widget

    def _build_visual_form(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        type_name = self.node.type
        if type_name == "sort":
            self._add_rule_table(form, "sorts", "排序规则", ("字段", "方向"), self._new_sort_row, self._sort_rows)
        elif type_name == "aggregate":
            groups = QLineEdit(self._join_values(self.working_config.get("group", [])))
            groups.setPlaceholderText("按逗号分隔，例如：销售人员,月份")
            self.visual_fields["group"] = groups
            form.addRow("分组字段 *", groups)
            self._add_rule_table(form, "aggregate", "统计规则", ("字段", "统计方式"), self._new_aggregate_row, self._aggregate_rows)
        elif type_name == "compute":
            self._visual_line(form, "name", "新字段名称", "例如：销售额")
            self._visual_line(form, "formula", "计算公式", "例如：数量 * 单价（仅基础运算）")
            note = QLabel("可使用已有字段名和 +、-、*、/、%、** 运算，不需要编程。")
            note.setWordWrap(True)
            form.addRow("", note)
        elif type_name == "join.left":
            if self._has_join_connections():
                note = QLabel("左右表和表头行均由对应的上游输入节点提供；请分别选择关联字段。")
                note.setWordWrap(True)
                form.addRow("输入来源", note)
                self._visual_field_combo(form, "left_key", "左表关联字段", self._columns_for_port("left"))
                self._visual_field_combo(form, "right_key", "右表关联字段", self._columns_for_port("right"))
            else:
                self._path_field(form, "right_path", "右侧 Excel 文件", False)
                sheet = QComboBox(); sheet.setEditable(False); sheet.setPlaceholderText("选择右侧工作表")
                self.visual_fields["right_sheet"] = sheet
                status = QLabel("选择文件后自动读取工作表")
                self.visual_fields["right_sheet_status"] = status
                form.addRow("右侧工作表 *", sheet); form.addRow("", status)
                path = self.fields["right_path"]
                if isinstance(path, QLineEdit):
                    path.editingFinished.connect(lambda: self._load_right_sheets(path.text()))
                    sheet.currentTextChanged.connect(lambda name: self._load_right_columns(path.text(), name))
                self._visual_field_combo(form, "left_key", "左表关联字段")
                self._visual_field_combo(form, "right_key", "右表关联字段", options=[])
                self._load_right_sheets(str(self.working_config.get("right_path", "")))
        elif type_name in {"clean.select_columns", "clean.deduplicate", "clean.missing_values"}:
            self._visual_line(form, "fields", "字段列表", "多个字段用逗号分隔")
            if type_name == "clean.select_columns":
                self._visual_combo(form, "mode", "处理方式", {"keep": "保留所选字段", "exclude": "排除所选字段"})
                self._visual_combo(form, "missing", "字段不存在时", {"error": "提示错误", "ignore": "忽略", "empty": "补为空列"})
            elif type_name == "clean.deduplicate":
                self._visual_combo(form, "keep", "重复记录保留", {"first": "第一条", "last": "最后一条"})
                self._visual_check(form, "ignore_case", "忽略大小写")
                self._visual_check(form, "trim", "比较前去空格")
                self._visual_check(form, "mark_only", "只标记不删除")
            else:
                self._visual_combo(form, "method", "空值处理方式", {"drop": "删除记录", "fill_fixed": "固定值填充", "mean": "平均值", "median": "中位数", "mode": "众数", "ffill": "向前填充", "bfill": "向后填充", "mark": "标记为空"})
                self._visual_line(form, "value", "固定填充值", "可选")
        elif type_name == "clean.filter":
            self._visual_combo(form, "mode", "处理方式", {"keep": "保留符合条件", "exclude": "排除符合条件"})
            self._add_rule_table(form, "conditions", "筛选条件", ("字段", "条件", "值"), self._new_filter_row, self._filter_rows)
        elif type_name == "clean.modify_columns":
            self._visual_line(form, "rename", "重命名", "格式：旧名称=新名称，多个用逗号分隔")
            self._visual_line(form, "delete", "删除字段", "多个字段用逗号分隔")
            self._visual_line(form, "prefix", "统一前缀", "可选")
            self._visual_line(form, "suffix", "统一后缀", "可选")
        elif type_name == "clean.string":
            self._visual_field_combo(form, "field", "处理字段")
            self._visual_line(form, "output_field", "输出字段", "留空则覆盖原字段")
            self._add_rule_table(form, "rules", "文本规则", ("操作", "参数"), self._new_string_row, self._string_rows)
        elif type_name == "clean.cast":
            self._visual_combo(form, "error_strategy", "转换失败", {"record": "记录错误", "coerce": "置为空", "stop": "立即停止"})
            self._add_rule_table(form, "conversions", "类型转换", ("字段", "目标类型"), self._new_cast_row, self._cast_rows)
        elif type_name in {"clean.datetime", "clean.regex", "clean.map_values", "clean.outliers", "clean.standardize", "clean.split_column", "clean.merge_columns", "clean.replace", "clean.validate"}:
            self._build_common_visual(form, type_name)
        else:
            self._build_generic_visual(form)
        layout.addLayout(form)
        layout.addStretch(1)
        return widget

    def _requires_advanced_config(self) -> bool:
        """Avoid silently rewriting nested/extended legacy rules in the visual editor."""
        config = self.working_config
        if self.node.type == "clean.filter":
            group = config.get("group", {})
            return bool(isinstance(group, dict) and (str(group.get("logic", "AND")).upper() != "AND" or any(isinstance(item, dict) and "conditions" in item for item in group.get("conditions", []))))
        if self.node.type == "clean.cast":
            return any(isinstance(item, dict) and set(item) - {"field", "type"} for item in config.get("conversions", []))
        if self.node.type == "clean.string":
            return any(isinstance(item, dict) and (set(item) - {"operation", "value"} or item.get("operation") in {"replace", "slice", "split_pick", "left", "right", "drop_left", "drop_right"}) for item in config.get("rules", []))
        if self.node.type == "clean.replace":
            return any(isinstance(item, dict) and set(item) - {"match", "replacement", "mode"} for item in config.get("rules", []))
        if self.node.type == "clean.validate":
            return any(isinstance(item, dict) and set(item) - {"id", "field", "type", "value"} for item in config.get("rules", []))
        return False

    def _on_config_tab_changed(self, index: int) -> None:
        if self.config_tabs is None or self.editor is None:
            return
        previous = getattr(self, "_last_config_tab", 0)
        if index == 1 and previous == 0:
            try:
                visual = self._collect_visual_config()
            except Exception:
                return
            public = {key: value for key, value in visual.items() if key != "_enabled"}
            self.editor.blockSignals(True)
            self.editor.setPlainText(json.dumps(public, ensure_ascii=False, indent=2))
            self.editor.blockSignals(False)
            self._initial_editor_text = self.editor.toPlainText()
        elif index == 0 and previous == 1:
            try:
                value = json.loads(self.editor.toPlainText())
                if isinstance(value, dict):
                    self.working_config = {**self.working_config, **value}
                    self._restore_visual_fields()
                    self._initial_editor_text = self.editor.toPlainText()
            except (TypeError, ValueError, json.JSONDecodeError):
                pass
        self._last_config_tab = index

    def _build_common_visual(self, form: QFormLayout, type_name: str) -> None:
        if "field" in self.working_config:
            self._visual_field_combo(form, "field", "处理字段")
        if "fields" in self.working_config:
            self._visual_line(form, "fields", "字段列表", "多个字段用逗号分隔")
        if "mapping" in self.working_config:
            self._visual_line(form, "mapping", "映射关系", "格式：原值=标准值，多个用逗号分隔")
        if "output_fields" in self.working_config:
            self._visual_line(form, "output_fields", "拆分后字段", "多个字段用逗号分隔")
        if "output_field" in self.working_config:
            self._visual_line(form, "output_field", "输出字段", "可选")
        enum_maps = {
            "operation": {"parse": "解析", "format": "格式化", "extract_year": "提取年份", "extract_month": "提取月份", "extract_day": "提取日期", "trim": "去空格", "upper": "转大写", "lower": "转小写"},
            "mode": {"match": "匹配", "replace": "替换", "extract": "提取", "delete": "删除", "split": "拆分"},
            "method": {"range": "范围", "iqr": "IQR", "zscore": "Z-Score", "delimiter": "分隔符", "position": "位置", "regex": "正则"},
            "action": {"mark": "标记", "delete": "删除", "null": "置为空", "clip": "截断"},
            "kind": {"phone": "手机号", "id_card": "身份证", "name": "姓名", "gender": "性别", "date": "日期", "code": "编码", "address": "地址"},
            "unmatched": {"keep": "保留原值", "null": "置为空", "default": "使用默认值", "stop": "遇到未匹配即停止"},
            "output": {"all": "保留全部", "passed": "仅保留通过", "failed": "仅保留不通过"},
        }
        for key, labels in enum_maps.items():
            if key in self.working_config:
                self._visual_combo(form, key, self._label_for_key(key), labels)
        simple_labels = {"delimiter": "分隔符", "separator": "连接符", "format": "日期格式", "pattern": "正则表达式", "replacement": "替换为", "default": "默认值", "threshold": "阈值", "min": "最小值", "max": "最大值", "template": "字段模板"}
        for key, label in simple_labels.items():
            if key in self.working_config and key not in self.visual_fields:
                self._visual_line(form, key, label, "可选")
        for key in ("keep_original", "to_rows", "ignore_null", "drop_sources", "ignore_case", "trim", "stop_after_match"):
            if key in self.working_config and key not in self.visual_fields:
                self._visual_check(form, key, self._label_for_key(key))
        if type_name == "clean.replace":
            self._add_rule_table(form, "rules", "替换规则", ("匹配文本", "替换为", "匹配方式"), self._new_replace_row, self._replace_rows)
        elif type_name == "clean.validate":
            self._add_rule_table(form, "rules", "校验规则", ("规则编号", "字段", "规则类型", "规则值"), self._new_validate_row, self._validate_rows)

    def _build_generic_visual(self, form: QFormLayout) -> None:
        for key, value in self.working_config.items():
            if key == "_enabled":
                continue
            if isinstance(value, bool): self._visual_check(form, key, self._label_for_key(key))
            elif isinstance(value, (str, int, float)): self._visual_line(form, key, self._label_for_key(key), "可选")
            elif isinstance(value, list): self._visual_line(form, key, self._label_for_key(key), "多个值用逗号分隔")

    def _label_for_key(self, key: str) -> str:
        return {"field": "字段", "fields": "字段列表", "column": "字段", "output_field": "输出字段", "formula": "计算公式", "name": "名称", "value": "值", "operation": "操作", "error_strategy": "错误处理", "right_path": "右侧文件", "right_sheet": "右侧工作表"}.get(key, key)

    def _visual_line(self, form: QFormLayout, key: str, label: str, placeholder: str = "") -> QLineEdit:
        value = self.working_config.get(key, "")
        if isinstance(value, list):
            text = self._join_values(value)
        elif isinstance(value, dict):
            text = ", ".join(f"{k}={v}" for k, v in value.items())
        else:
            text = "" if value is None else str(value)
        field = QLineEdit(text)
        field.setPlaceholderText(placeholder)
        self.visual_fields[key] = field
        form.addRow(f"{label} *" if key in {"name", "formula", "field", "fields"} else label, field)
        return field

    def _visual_combo(self, form: QFormLayout, key: str, label: str, values: dict[str, str]) -> QComboBox:
        combo = QComboBox()
        for internal, display in values.items():
            combo.addItem(display, internal)
        current = str(self.working_config.get(key, next(iter(values), "")))
        index = combo.findData(current)
        combo.setCurrentIndex(index if index >= 0 else 0)
        self.visual_fields[key] = combo
        form.addRow(label, combo)
        return combo

    def _visual_field_combo(self, form: QFormLayout, key: str, label: str, options: list[str] | None = None) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        values = options if options is not None else self._available_columns()
        for value in values:
            combo.addItem(value)
        current = str(self.working_config.get(key, ""))
        if current and combo.findText(current) < 0:
            combo.addItem(current)
        combo.setCurrentText(current)
        self.visual_fields[key] = combo
        form.addRow(f"{label} *", combo)
        return combo

    def _visual_check(self, form: QFormLayout, key: str, label: str) -> QCheckBox:
        check = QCheckBox(label)
        check.setChecked(bool(self.working_config.get(key, False)))
        self.visual_fields[key] = check
        form.addRow("", check)
        return check

    def _available_columns(self) -> list[str]:
        if isinstance(self.input_data, dict):
            data = self.input_data.get("in") or self.input_data.get("left") or next(iter(self.input_data.values()), None)
            return data.columns() if data is not None else []
        if self.input_data is not None:
            return self.input_data.columns()
        if self.result is not None and self.result.data is not None:
            return self.result.data.columns()
        return []

    def _connected_input_tables(self) -> dict[str, TableData] | None:
        return self.input_data if isinstance(self.input_data, dict) else None

    def _has_join_connections(self) -> bool:
        tables = self._connected_input_tables() or {}
        return {"left", "right"}.issubset(self.connected_input_ports | set(tables))

    def _columns_for_port(self, port: str) -> list[str]:
        tables = self._connected_input_tables() or {}
        data = tables.get(port)
        return data.columns() if data is not None else []

    @staticmethod
    def _join_values(value: object) -> str:
        if isinstance(value, list):
            return ", ".join(str(item) for item in value)
        return str(value or "")

    def _add_rule_table(self, form: QFormLayout, key: str, label: str, headers: tuple[str, ...], row_factory, collector) -> None:  # type: ignore[no-untyped-def]
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(list(headers))
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setMinimumHeight(110)
        self.visual_rows[key] = table
        self.visual_collectors[key] = collector
        self.visual_factories[key] = row_factory
        value = self.working_config.get(key, [])
        if key == "conditions" and isinstance(self.working_config.get("group"), dict):
            value = self.working_config["group"].get("conditions", [])
        if isinstance(value, dict):
            value = [{"field": field, "operation": operation} for field, operation in value.items()]
        items = value if isinstance(value, list) else []
        if items:
            for item in items:
                row_factory(table, item)
        else:
            row_factory(table, None)
        add = QPushButton("添加规则")
        add.clicked.connect(lambda: row_factory(table, None))
        remove = QPushButton("删除选中")
        remove.clicked.connect(lambda: table.removeRow(table.currentRow()) if table.currentRow() >= 0 else None)
        buttons = QHBoxLayout(); buttons.addWidget(add); buttons.addWidget(remove); buttons.addStretch(1)
        wrapper = QWidget(); wrapper_layout = QVBoxLayout(wrapper); wrapper_layout.setContentsMargins(0, 0, 0, 0); wrapper_layout.addWidget(table); wrapper_layout.addLayout(buttons)
        wrapper.setProperty("collector", collector)
        form.addRow(label, wrapper)

    def _new_sort_row(self, table: QTableWidget, item: dict[str, object] | None) -> None:
        row = table.rowCount(); table.insertRow(row)
        field = QComboBox(); field.setEditable(True)
        field.addItems(self._available_columns())
        current = str((item or {}).get("column", "")); field.setCurrentText(current)
        order = QComboBox(); order.addItem("升序", "asc"); order.addItem("降序", "desc")
        order.setCurrentIndex(1 if str((item or {}).get("order", "asc")) == "desc" else 0)
        table.setCellWidget(row, 0, field); table.setCellWidget(row, 1, order)

    def _sort_rows(self, table: QTableWidget) -> list[dict[str, str]]:
        return [{"column": table.cellWidget(row, 0).currentText().strip(), "order": table.cellWidget(row, 1).currentData()} for row in range(table.rowCount())]

    def _new_aggregate_row(self, table: QTableWidget, item: dict[str, object] | None) -> None:
        row = table.rowCount(); table.insertRow(row)
        field = QComboBox(); field.setEditable(True); field.addItems(self._available_columns())
        operation = QComboBox(); operations = {"sum": "求和", "avg": "平均值", "count": "计数", "max": "最大值", "min": "最小值"}
        for internal, display in operations.items(): operation.addItem(display, internal)
        if item:
            field.setCurrentText(str(item.get("field", ""))); index = operation.findData(str(item.get("operation", "sum"))); operation.setCurrentIndex(max(0, index))
        table.setCellWidget(row, 0, field); table.setCellWidget(row, 1, operation)

    def _aggregate_rows(self, table: QTableWidget) -> dict[str, str]:
        return {table.cellWidget(row, 0).currentText().strip(): table.cellWidget(row, 1).currentData() for row in range(table.rowCount()) if table.cellWidget(row, 0).currentText().strip()}

    def _new_filter_row(self, table: QTableWidget, item: dict[str, object] | None) -> None:
        row = table.rowCount(); table.insertRow(row)
        field = QComboBox(); field.setEditable(True); field.addItems(self._available_columns()); field.setCurrentText(str((item or {}).get("field", "")))
        operator = QComboBox(); operators = {"=": "等于", "!=": "不等于", "contains": "包含", ">": "大于", "<": "小于", "null": "为空"}
        for internal, display in operators.items(): operator.addItem(display, internal)
        index = operator.findData(str((item or {}).get("operator", "="))); operator.setCurrentIndex(max(0, index))
        value = QLineEdit(str((item or {}).get("value", ""))); value.setPlaceholderText("比较值")
        table.setCellWidget(row, 0, field); table.setCellWidget(row, 1, operator); table.setCellWidget(row, 2, value)

    def _filter_rows(self, table: QTableWidget) -> list[dict[str, object]]:
        rows = []
        for row in range(table.rowCount()):
            field = table.cellWidget(row, 0).currentText().strip()
            if field:
                rows.append({"field": field, "operator": table.cellWidget(row, 1).currentData(), "value": table.cellWidget(row, 2).text()})
        return rows

    def _new_string_row(self, table: QTableWidget, item: dict[str, object] | None) -> None:
        row = table.rowCount(); table.insertRow(row)
        operation = QComboBox(); values = {"trim": "去首尾空格", "upper": "转大写", "lower": "转小写", "replace": "替换文本", "slice": "截取文本"}
        for internal, display in values.items(): operation.addItem(display, internal)
        operation.setCurrentIndex(max(0, operation.findData(str((item or {}).get("operation", "trim")))))
        value = QLineEdit(str((item or {}).get("value", (item or {}).get("old", ""))))
        table.setCellWidget(row, 0, operation); table.setCellWidget(row, 1, value)

    def _string_rows(self, table: QTableWidget) -> list[dict[str, str]]:
        return [{"operation": table.cellWidget(row, 0).currentData(), "value": table.cellWidget(row, 1).text()} for row in range(table.rowCount())]

    def _new_cast_row(self, table: QTableWidget, item: dict[str, object] | None) -> None:
        row = table.rowCount(); table.insertRow(row)
        field = QComboBox(); field.setEditable(True); field.addItems(self._available_columns()); field.setCurrentText(str((item or {}).get("field", "")))
        target = QComboBox(); types = {"string": "文本", "integer": "整数", "number": "小数", "boolean": "布尔", "datetime": "日期时间"}
        for internal, display in types.items(): target.addItem(display, internal)
        target.setCurrentIndex(max(0, target.findData(str((item or {}).get("type", "string")))))
        table.setCellWidget(row, 0, field); table.setCellWidget(row, 1, target)

    def _cast_rows(self, table: QTableWidget) -> list[dict[str, str]]:
        return [{"field": table.cellWidget(row, 0).currentText().strip(), "type": table.cellWidget(row, 1).currentData()} for row in range(table.rowCount()) if table.cellWidget(row, 0).currentText().strip()]

    def _new_generic_rule_row(self, table: QTableWidget, item: dict[str, object] | None) -> None:
        row = table.rowCount(); table.insertRow(row)
        for column, key in enumerate(("field", "type", "value")):
            cell = QLineEdit(str((item or {}).get(key, "")))
            table.setCellWidget(row, column, cell)

    def _generic_rule_rows(self, table: QTableWidget) -> list[dict[str, str]]:
        return [{"field": table.cellWidget(row, 0).text(), "type": table.cellWidget(row, 1).text(), "value": table.cellWidget(row, 2).text()} for row in range(table.rowCount())]

    def _new_replace_row(self, table: QTableWidget, item: dict[str, object] | None) -> None:
        row = table.rowCount(); table.insertRow(row)
        match = QLineEdit(str((item or {}).get("match", "")))
        replacement = QLineEdit(str((item or {}).get("replacement", "")))
        mode = QComboBox(); modes = {"exact": "完全相等", "contains": "包含", "starts": "开头", "ends": "结尾", "regex": "正则"}
        for internal, display in modes.items(): mode.addItem(display, internal)
        mode.setCurrentIndex(max(0, mode.findData(str((item or {}).get("mode", "exact")))))
        table.setCellWidget(row, 0, match); table.setCellWidget(row, 1, replacement); table.setCellWidget(row, 2, mode)

    def _replace_rows(self, table: QTableWidget) -> list[dict[str, str]]:
        return [{"match": table.cellWidget(row, 0).text(), "replacement": table.cellWidget(row, 1).text(), "mode": table.cellWidget(row, 2).currentData()} for row in range(table.rowCount()) if table.cellWidget(row, 0).text()]

    def _new_validate_row(self, table: QTableWidget, item: dict[str, object] | None) -> None:
        row = table.rowCount(); table.insertRow(row)
        values = [str((item or {}).get("id", f"r{row + 1}")), str((item or {}).get("field", "")), str((item or {}).get("type", "required")), str((item or {}).get("value", ""))]
        for column, value in enumerate(values):
            cell = QLineEdit(value)
            if column == 2:
                cell.setPlaceholderText("required / min / max / regex")
            table.setCellWidget(row, column, cell)

    def _validate_rows(self, table: QTableWidget) -> list[dict[str, str]]:
        rows = []
        for row in range(table.rowCount()):
            field = table.cellWidget(row, 1).text().strip()
            if field:
                rows.append({"id": table.cellWidget(row, 0).text().strip() or f"r{row + 1}", "field": field, "type": table.cellWidget(row, 2).text().strip() or "required", "value": table.cellWidget(row, 3).text()})
        return rows

    def _load_right_sheets(self, path: str) -> None:
        sheet = self.visual_fields.get("right_sheet")
        status = self.visual_fields.get("right_sheet_status")
        if not isinstance(sheet, QComboBox) or not isinstance(status, QLabel):
            return
        self._right_sheet_source_path = path
        sheet.clear(); sheet.setEnabled(False)
        if not path.strip():
            status.setText("选择文件后自动读取工作表"); return
        try:
            names = list_xlsx_sheets(path)
        except Exception as exc:
            status.setText(f"读取工作表失败：{exc}"); status.setStyleSheet("color: #b91c1c;"); return
        sheet.addItems(names); previous = str(self.working_config.get("right_sheet", "")); index = sheet.findText(previous, Qt.MatchFlag.MatchExactly); sheet.setCurrentIndex(index if index >= 0 else 0); sheet.setEnabled(bool(names)); status.setText(f"已读取 {len(names)} 个工作表"); status.setStyleSheet("color: #15803d;")
        if names:
            self._load_right_columns(path, sheet.currentText())

    def _load_right_columns(self, path: str, sheet_name: str) -> None:
        combo = self.visual_fields.get("right_key")
        if not isinstance(combo, QComboBox):
            return
        try:
            columns = [str(column) for column in pd.read_excel(path, sheet_name=sheet_name, nrows=0, engine="openpyxl").columns]
        except Exception:
            return
        current = combo.currentText()
        combo.clear(); combo.addItems(columns)
        if current and combo.findText(current) < 0:
            combo.addItem(current)
        combo.setCurrentText(current if current else (columns[0] if columns else ""))

    def _line_field(self, form: QFormLayout, key: str, label: str) -> None:
        field = QLineEdit(str(self.working_config.get(key, "")))
        self.fields[key] = field
        form.addRow(f"{label} *", field)

    def _path_field(self, form: QFormLayout, key: str, label: str, save: bool) -> None:
        field = QLineEdit(str(self.working_config.get(key, "")))
        button = QPushButton("浏览…")

        def browse() -> None:
            if save: path, _ = QFileDialog.getSaveFileName(self, label, field.text(), "Excel (*.xlsx)")
            else: path, _ = QFileDialog.getOpenFileName(self, label, field.text(), "Excel (*.xlsx)")
            if path:
                field.setText(str(Path(path)))
                if self.node.type == "input.xlsx" and key == "path":
                    self._load_sheet_names(field.text())
                if self.node.type == "join.left" and key == "right_path":
                    self._load_right_sheets(field.text())

        button.clicked.connect(browse)
        row = QHBoxLayout(); row.addWidget(field); row.addWidget(button)
        self.fields[key] = field
        form.addRow(f"{label} *", row)

    def _load_sheet_names(self, path: str) -> None:
        sheet = self.fields.get("sheet")
        if not isinstance(sheet, QComboBox):
            return
        self._sheet_source_path = path
        sheet.clear()
        sheet.setEnabled(False)
        if not path.strip():
            self.sheet_status.setText("请选择 Excel 文件后自动读取工作表")
            self.sheet_status.setStyleSheet("color: #64748b;")
            return
        try:
            names = list_xlsx_sheets(path)
        except Exception as exc:
            self.sheet_status.setText(f"读取工作表失败：{exc}")
            self.sheet_status.setStyleSheet("color: #b91c1c;")
            return
        if not names:
            self.sheet_status.setText("文件中没有可用工作表")
            self.sheet_status.setStyleSheet("color: #b91c1c;")
            return
        sheet.addItems(names)
        previous = str(self.working_config.get("sheet", ""))
        index = sheet.findText(previous, Qt.MatchFlag.MatchExactly)
        sheet.setCurrentIndex(index if index >= 0 else 0)
        sheet.setEnabled(True)
        self.sheet_status.setText(f"已读取 {len(names)} 个工作表")
        self.sheet_status.setStyleSheet("color: #15803d;")

    def _collect_config(self) -> dict:  # type: ignore[no-untyped-def]
        if self.node.type == "input.xlsx":
            path_field = self.fields.get("path")
            if isinstance(path_field, QLineEdit) and path_field.text() != self._sheet_source_path:
                self._load_sheet_names(path_field.text())
        if self.node.type == "join.left":
            path_field = self.fields.get("right_path")
            if isinstance(path_field, QLineEdit) and path_field.text() != self._right_sheet_source_path:
                self._load_right_sheets(path_field.text())
        advanced_changed = self.editor is not None and self.editor.toPlainText() != getattr(self, "_initial_editor_text", "")
        if self.editor is not None and self.config_tabs is not None and (self.config_tabs.currentIndex() == 1 or advanced_changed):
            value = json.loads(self.editor.toPlainText())
            if not isinstance(value, dict):
                raise ValueError("参数配置根节点必须是 JSON 对象")
            config = value
        elif self.editor is not None:
            config = self._collect_visual_config()
        else:
            config = deepcopy(self.working_config)
            for key, field in self.fields.items():
                if isinstance(field, QLineEdit): config[key] = field.text()
                elif isinstance(field, QComboBox): config[key] = field.currentText()
                elif isinstance(field, QSpinBox): config[key] = field.value()
        config["_enabled"] = self.enabled.isChecked()
        return config

    def _collect_visual_config(self) -> dict:
        config = deepcopy(self.working_config)
        for key, field in self.fields.items():
            if isinstance(field, QLineEdit):
                config[key] = field.text().strip()
            elif isinstance(field, QComboBox):
                config[key] = field.currentText()
        for key, field in self.visual_fields.items():
            if key.endswith("_status"):
                continue
            if isinstance(field, QLineEdit):
                value = field.text().strip()
                if key in {"fields", "group", "delete", "output_fields"}:
                    config[key] = [item.strip() for item in value.split(",") if item.strip()]
                elif key in {"rename", "mapping"}:
                    config[key] = {part.split("=", 1)[0].strip(): part.split("=", 1)[1].strip() for part in value.split(",") if "=" in part and part.split("=", 1)[0].strip()}
                else:
                    config[key] = value
            elif isinstance(field, QComboBox):
                config[key] = field.currentData() if field.currentData() is not None else field.currentText()
            elif isinstance(field, QCheckBox):
                config[key] = field.isChecked()
        for key, collector in self.visual_collectors.items():
            table = self.visual_rows.get(key)
            if table is not None:
                config[key] = collector(table)  # type: ignore[operator]
        if "conditions" in config:
            config["group"] = {"logic": "AND", "conditions": config.pop("conditions")}
        return config

    def _validate(self, config: dict) -> None:  # type: ignore[no-untyped-def]
        self.registry.validate_config_shape(self.node.type, config)
        if self.node.type == "input.xlsx" and not str(config.get("sheet", "")).strip():
            raise ValueError("请选择工作表")
        if config.get("_enabled", True) is False:
            return
        self.registry.create(self.node.type, self.node.id, config).validate()

    def _update_validation_hint(self) -> None:
        try:
            config = self._collect_config()
            self._validate(config)
        except Exception as exc:
            self.validation_hint.setText(f"配置待完善：{exc}")
            self.validation_hint.setStyleSheet("color: #b45309;")
        else:
            self.validation_hint.setText("配置格式有效")
            self.validation_hint.setStyleSheet("color: #15803d;")

    def apply_config(self, show_message: bool = True) -> bool:
        try:
            config = self._collect_config()
            self._validate(config)
        except Exception as exc:
            if show_message: QMessageBox.warning(self, "配置无效", str(exc))
            return False
        self.working_config = deepcopy(config)
        self.node.config = deepcopy(config)
        if show_message: QMessageBox.information(self, "配置", "配置已应用")
        return True

    def run_current(self) -> None:
        if not self.apply_config(show_message=False) or self.run_callback is None:
            QMessageBox.warning(self, "无法运行", "请先修正配置")
            return
        result = self.run_callback()
        if result is None:
            QMessageBox.warning(self, "运行失败", "当前算子或上游执行失败，请查看主窗口日志")
            return
        self._refresh_result(result)
        self.tabs.setCurrentWidget(self.output_preview)

    def restore_defaults(self) -> None:
        self.working_config = self.registry.default_config(self.node.type)
        self.enabled.setChecked(bool(self.working_config.get("_enabled", True)))
        if self.editor is not None:
            public = {key: value for key, value in self.working_config.items() if key != "_enabled"}
            self.editor.setPlainText(json.dumps(public, ensure_ascii=False, indent=2))
            self._initial_editor_text = self.editor.toPlainText()
        else:
            for key, field in self.fields.items():
                value = self.working_config.get(key, "")
                if isinstance(field, QLineEdit): field.setText(str(value))
                elif isinstance(field, QSpinBox): field.setValue(int(value or 1))
        if self.editor is not None and self.config_tabs is not None:
            self._restore_visual_fields()
        if self.node.type == "input.xlsx":
            path_field = self.fields.get("path")
            if isinstance(path_field, QLineEdit):
                self._load_sheet_names(path_field.text())
        if self.node.type == "join.left":
            path_field = self.fields.get("right_path")
            if isinstance(path_field, QLineEdit):
                self._load_right_sheets(path_field.text())

    def _restore_visual_fields(self) -> None:
        for key, field in self.visual_fields.items():
            value = self.working_config.get(key, "")
            if isinstance(field, QLineEdit):
                if isinstance(value, list): field.setText(self._join_values(value))
                elif isinstance(value, dict): field.setText(", ".join(f"{k}={v}" for k, v in value.items()))
                else: field.setText("" if value is None else str(value))
            elif isinstance(field, QComboBox):
                index = field.findData(value); field.setCurrentIndex(index if index >= 0 else 0)
            elif isinstance(field, QCheckBox): field.setChecked(bool(value))
        for key, table in self.visual_rows.items():
            factory = self.visual_factories[key]
            while table.rowCount():
                table.removeRow(0)
            value = self.working_config.get(key, [])
            if key == "conditions" and isinstance(self.working_config.get("group"), dict):
                value = self.working_config["group"].get("conditions", [])
            if isinstance(value, dict):
                value = [{"field": field, "operation": operation} for field, operation in value.items()]
            items = value if isinstance(value, list) else []
            if items:
                for item in items:
                    factory(table, item)  # type: ignore[operator]
            else:
                factory(table, None)  # type: ignore[operator]

    def _refresh_result(self, result: OperatorResult | None) -> None:
        self.result = result
        self.output_preview.set_data(result.data if result else None)
        self.rejected_preview.set_data(result.rejected if result else None)
        if result is None:
            self.stats_text.setPlainText("尚未执行当前算子。")
            return
        stats = result.statistics
        errors = "\n".join(
            f"[{error.code}] 行 {error.row_index if error.row_index is not None else '-'} · {error.field or '-'} · {error.message}"
            for error in result.errors
        )
        self.stats_text.setPlainText(
            f"成功：{result.success}\n输入行数：{stats.input_row_count}\n输出行数：{stats.output_row_count}\n"
            f"影响行数：{stats.affected_row_count}\n删除行数：{stats.removed_row_count}\n错误行数：{stats.error_row_count}\n"
            f"耗时：{stats.execution_duration_ms:.2f} ms\n警告：{'；'.join(result.warnings) or '无'}\n\n错误详情：\n{errors or '无'}"
        )

    def _help_text(self) -> str:
        help_info = self.definition.help
        sections = [help_info.summary]
        if help_info.use_cases: sections.append("\n使用场景\n- " + "\n- ".join(help_info.use_cases))
        if help_info.configuration_guide: sections.append("\n配置步骤\n- " + "\n- ".join(help_info.configuration_guide))
        if help_info.examples: sections.append("\n示例\n" + "\n".join(help_info.examples))
        if help_info.precautions: sections.append("\n注意事项\n- " + "\n- ".join(help_info.precautions))
        return "\n".join(sections)

    def accept(self) -> None:
        if self.apply_config(show_message=False):
            super().accept()
