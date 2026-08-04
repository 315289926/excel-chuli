# 数据清洗算子 ExecPlan（已完成）

## 模式与风险

- 模式：FEATURE
- 风险：R2（扩展持久化配置、执行器结果合同、画布和配置 UI）
- 兼容合同：保持 `schema_version: 1`、现有 NodeSpec/EdgeSpec JSON 形状和旧三节点类型。
- 数据安全：所有清洗运行时接收输入副本，不原位修改上游；日志不记录单元格值；预览默认脱敏。
- 回滚：新算子均经 Registry 注册；可逐层移除注册项并恢复 Executor 调用 `execute()`，无数据库或外部状态迁移。

## 本轮验收范围

1. 统一 FieldSchema、OperatorStatistics、OperatorError、OperatorResult、FieldLineage、OperatorHelp。
2. Registry 提供 16 类清洗算子的定义、默认配置、帮助和运行时工厂。
3. 实现字段选择、过滤、字段修改、去重、空值、类型转换、字符串、日期时间、正则、字典映射、异常值、标准化、拆分、合并、替换和校验核心逻辑。
4. 算子支持禁用透传、统计、错误/警告、字段 schema、有限预览和配置保存恢复。
5. 工具箱、节点卡片和配置对话框由算子定义驱动；支持复制、删除、禁用、撤销/恢复。
6. 增加参数化单测、完整清洗链集成测试、GUI 冒烟、旧 schema 回归和打包验证。

## 明确后置

- 真正的超大 Excel 流式/分批全链处理、后台线程与算子内取消。
- 字典文件导入、项目字典、第二输入表、多输出端口和独立错误数据端口。
- 所有高级子选项的专用表单；本轮复杂规则使用带校验的 JSON 配置编辑器。

## 实施与验证

1. 统一模型、Runtime.run 与 Registry 元数据。
2. 实现 9 个基础和 7 个增强算子。
3. 接入配置/预览/统计和画布编辑能力。
4. 执行：`uv run python -m compileall -q main.py src tests`、targeted pytest、`uv run pytest`。
5. 执行：`packaging/build.ps1`、`packaging/smoke.ps1`，独立 reviewer 复核后归档本计划。

## 实施结果

- 已完成 16 类算子、统一结果/统计/错误/血缘/帮助合同、定义驱动工具箱和 JSON 配置面板。
- 已完成分页脱敏预览、输入/输出/错误数据查看、运行当前、复制/删除/禁用、撤销/恢复、进度和算子边界安全停止。
- 独立审查发现的高级去重方向、正则超时与长文本尾部、导出覆盖确认、对象/数组坏行、复杂值预览、数值校验、错误行统计、旧结果失效和 null 映射问题均已修正并补回归测试。
- `schema_version: 1` 与原三类节点保持兼容；版本更新为 `6.0.0a2`。
- `uv run pytest`：82 项通过；100,000 行常见三算子链本机构建环境约 0.156 秒；PyInstaller onedir 构建及打包程序 5 秒启动冒烟通过。
- 正式发布前仍需按 `docs/release-checklist.md` 在无 Python、断网的干净 Windows 10/11 x64 环境复验。
