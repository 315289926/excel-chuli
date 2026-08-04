from __future__ import annotations

from copy import deepcopy
from typing import Any

from wanxiang_table.core.operator_models import OperatorDefinition, OperatorHelp


def _help(title: str, summary: str, example: str, *precautions: str) -> OperatorHelp:
    return OperatorHelp(
        title=title,
        summary=summary,
        use_cases=(summary,),
        configuration_guide=("双击节点，在参数配置中填写字段名和规则。", "保存后运行工作流并查看预览与统计。"),
        examples=(example,),
        precautions=tuple(precautions),
    )


DEFINITIONS: dict[str, OperatorDefinition] = {
    "input.xlsx": OperatorDefinition(
        "input.xlsx", "数据输入", "input", "从本地 .xlsx 工作表读取数据。",
        {"path": "", "sheet": "Sheet1", "header_row": 1, "_enabled": True},
        _help("Excel 输入", "读取本地 Excel 数据。", '{"path":"订单.xlsx","sheet":"Sheet1"}', "仅支持 .xlsx。"),
    ),
    "filter.equals": OperatorDefinition(
        "filter.equals", "条件筛选（兼容）", "data-cleaning", "按一个字段进行精确等值筛选。",
        {"column": "", "value": "", "_enabled": True},
        _help("等值筛选", "保留与指定值相等的记录。", '{"column":"状态","value":"完成"}'),
    ),
    "sort": OperatorDefinition(
        "sort", "排序", "data-preparation", "按一个或多个字段对数据进行升序或降序排序。",
        {"sorts": [{"column": "", "order": "asc"}], "_enabled": True},
        _help("排序", "让数据按业务关注的字段顺序排列。", '{"sorts":[{"column":"金额","order":"desc"}]}'),
    ),
    "compute": OperatorDefinition(
        "compute", "计算字段", "data-preparation", "使用安全的基础运算新增一个字段。",
        {"name": "", "formula": "", "_enabled": True},
        _help("计算字段", "例如用数量 × 单价计算销售额。", '{"name":"销售额","formula":"数量*单价"}'),
    ),
    "join.left": OperatorDefinition(
        "join.left", "左连接", "data-join", "以左侧输入为主表，与右侧输入按字段保留匹配结果。",
        {"left_key": "", "right_key": "", "_enabled": True},
        _help("左连接", "把右侧上游表中的补充信息带入左侧数据。", '{"left_key":"客户ID","right_key":"客户ID","type":"left"}', "左右数据表由两条输入连线提供。"),
        input_ports=("left", "right"),
    ),
    "aggregate": OperatorDefinition(
        "aggregate", "数据聚合", "data-aggregate", "按分组字段统计求和、平均值、计数、最大值或最小值。",
        {"group": [], "aggregate": {}, "_enabled": True},
        _help("数据聚合", "例如按销售人员统计销售额。", '{"group":["销售人员"],"aggregate":{"金额":"sum"}}'),
    ),
    "export.xlsx": OperatorDefinition(
        "export.xlsx", "数据输出", "output", "将上游数据原子写入本地 .xlsx。",
        {"path": "", "sheet": "结果", "_enabled": True},
        _help("Excel 导出", "把处理结果保存为 Excel。", '{"path":"结果.xlsx","sheet":"结果"}', "已有文件将在确认后覆盖。"),
    ),
    "clean.select_columns": OperatorDefinition(
        "clean.select_columns", "字段选择", "data-cleaning", "保留、排除并重排字段。",
        {"fields": [], "mode": "keep", "keep_unknown": False, "missing": "error", "_enabled": True},
        _help("字段选择", "控制进入下游的字段与顺序。", '{"fields":["姓名","手机号"],"mode":"keep"}'),
    ),
    "clean.filter": OperatorDefinition(
        "clean.filter", "数据过滤", "data-cleaning", "使用 AND/OR/NOT 嵌套条件保留或排除记录。",
        {"group": {"logic": "AND", "conditions": []}, "mode": "keep", "_enabled": True},
        _help("数据过滤", "组合数值、文本、空值和日期条件。", '{"group":{"logic":"AND","conditions":[{"field":"金额","operator":">","value":100}]}}', "正则条件启用复杂度保护。"),
    ),
    "clean.modify_columns": OperatorDefinition(
        "clean.modify_columns", "字段调整", "data-cleaning", "重命名、复制、删除并重排字段。",
        {"rename": {}, "copies": {}, "delete": [], "order": [], "prefix": "", "suffix": "", "duplicate_strategy": "error", "_enabled": True},
        _help("字段修改", "统一业务字段名称和结构。", '{"rename":{"xm":"姓名"},"delete":["备注"]}'),
    ),
    "clean.deduplicate": OperatorDefinition(
        "clean.deduplicate", "数据去重", "data-cleaning", "按一个或多个字段识别并处理重复记录。",
        {"fields": [], "keep": "first", "ignore_case": False, "trim": False, "mark_only": False, "_enabled": True},
        _help("数据去重", "保留首条/末条或标记重复。", '{"fields":["身份证号"],"keep":"last"}'),
    ),
    "clean.missing_values": OperatorDefinition(
        "clean.missing_values", "空值处理", "data-cleaning", "识别空值和自定义无效值并删除、填充或标记。",
        {"fields": [], "invalid_values": ["", "NULL", "N/A", "NA", "未知", "-"], "method": "fill_fixed", "value": "", "_enabled": True},
        _help("空值处理", "删除、固定值/统计值/前后值填充或标记空值。", '{"fields":["年龄"],"method":"median"}'),
    ),
    "clean.cast": OperatorDefinition(
        "clean.cast", "类型转换", "data-cleaning", "安全转换字符串、数值、布尔、日期、对象和数组。",
        {"conversions": [], "error_strategy": "record", "_enabled": True},
        _help("类型转换", "批量转换字段类型并显式处理失败值。", '{"conversions":[{"field":"数量","type":"integer"}],"error_strategy":"record"}', "不使用 eval。"),
    ),
    "clean.string": OperatorDefinition(
        "clean.string", "字段转换", "data-cleaning", "按顺序执行空格、大小写、替换、截取等文本规则。",
        {"field": "", "output_field": "", "rules": [{"operation": "trim"}], "_enabled": True},
        _help("字符串清洗", "对文本字段执行有序清洗规则。", '{"field":"编码","rules":[{"operation":"trim"},{"operation":"upper"}]}'),
    ),
    "clean.datetime": OperatorDefinition(
        "clean.datetime", "日期时间处理", "data-cleaning", "解析、格式化、提取和计算日期时间。",
        {"field": "", "operation": "parse", "output_field": "", "format": "", "errors": "record", "_enabled": True},
        _help("日期时间处理", "统一日期并提取年月日等信息。", '{"field":"日期","operation":"extract_month","output_field":"月份"}', "无法解析时不会替换为当前时间。"),
    ),
    "clean.regex": OperatorDefinition(
        "clean.regex", "正则处理", "data-cleaning", "校验、提取、替换、删除或拆分文本。",
        {"field": "", "mode": "match", "pattern": "", "output_field": "matched", "replacement": "", "flags": "", "_enabled": True},
        _help("正则处理", "使用受限正则规则处理文本。", '{"field":"邮箱","mode":"match","pattern":"^[^@]+@[^@]+$"}', "限制表达式和单元格长度并拒绝危险嵌套量词。"),
    ),
    "clean.map_values": OperatorDefinition(
        "clean.map_values", "字典映射", "data-cleaning", "按手工字典把原始值映射为标准值。",
        {"field": "", "mapping": {}, "unmatched": "keep", "default": None, "ignore_case": False, "trim": False, "_enabled": True},
        _help("字典映射", "统一代码、名称和枚举值。", '{"field":"性别","mapping":{"1":"男","2":"女"}}'),
    ),
    "clean.outliers": OperatorDefinition(
        "clean.outliers", "异常值处理", "data-cleaning", "使用范围、IQR 或 Z-Score 识别并处理异常数值。",
        {"field": "", "method": "range", "min": None, "max": None, "action": "mark", "threshold": 3.0, "_enabled": True},
        _help("异常值处理", "标记、删除、置空或截断异常记录。", '{"field":"金额","method":"iqr","action":"mark"}'),
    ),
    "clean.standardize": OperatorDefinition(
        "clean.standardize", "数据标准化", "data-cleaning", "标准化手机号、身份证、姓名、性别、日期、编码和地址。",
        {"field": "", "kind": "phone", "output_field": "", "invalid": "mark", "options": {}, "_enabled": True},
        _help("数据标准化", "把同义或不同格式的值统一。", '{"field":"手机号","kind":"phone"}', "敏感字段预览默认脱敏。"),
    ),
    "clean.split_column": OperatorDefinition(
        "clean.split_column", "字段拆分", "data-cleaning", "按分隔符、位置、固定长度或正则拆成多列/多行。",
        {"field": "", "method": "delimiter", "delimiter": ",", "output_fields": ["part_1", "part_2"], "keep_original": True, "to_rows": False, "max_split": -1, "_enabled": True},
        _help("字段拆分", "将复合字段拆分为结构化字段。", '{"field":"地址","delimiter":"/","output_fields":["省","市"]}'),
    ),
    "clean.merge_columns": OperatorDefinition(
        "clean.merge_columns", "字段合并", "data-cleaning", "使用连接符或模板把多个字段合成新字段。",
        {"fields": [], "output_field": "merged", "separator": "", "template": "", "ignore_null": True, "default": "", "drop_sources": False, "_enabled": True},
        _help("字段合并", "生成姓名、地址或业务编码。", '{"fields":["省","市"],"output_field":"地区","separator":"-"}'),
    ),
    "clean.replace": OperatorDefinition(
        "clean.replace", "数据替换", "data-cleaning", "按有序规则进行精确、包含、首尾或正则替换。",
        {"field": "", "rules": [], "stop_after_match": True, "_enabled": True},
        _help("数据替换", "批量纠正或统一字段值。", '{"field":"状态","rules":[{"match":"完成","replacement":"已完成","mode":"exact"}]}'),
    ),
    "clean.validate": OperatorDefinition(
        "clean.validate", "数据校验", "data-cleaning", "按必填、类型、范围、长度、正则、枚举和唯一性规则校验数据。",
        {"rules": [], "output": "all", "_enabled": True},
        _help("数据校验", "标记或筛选不符合业务规则的数据。", '{"rules":[{"id":"r1","field":"手机号","type":"required"}],"output":"all"}'),
    ),
}


def definition_for(type_name: str) -> OperatorDefinition:
    return DEFINITIONS[type_name]


def default_config_for(type_name: str) -> dict[str, Any]:
    return deepcopy(definition_for(type_name).default_config)


def definitions_by_category() -> list[OperatorDefinition]:
    return list(DEFINITIONS.values())


def config_summary(type_name: str, config: dict[str, Any]) -> str:
    if config.get("_enabled", True) is False:
        return "已禁用 · 数据透传"
    definition = DEFINITIONS.get(type_name)
    if definition is None:
        return type_name
    for key in ("field", "column", "fields", "path", "sheet", "operation", "method", "kind"):
        value = config.get(key)
        if value not in (None, "", [], {}):
            text = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
            return text[:34]
    return "双击配置"
