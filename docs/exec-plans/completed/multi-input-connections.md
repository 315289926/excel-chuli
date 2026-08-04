# ExecPlan: 多输入连线与输入源一致性（已完成）

## 交付结果

- 输出端口点击后显示跟随鼠标的临时虚线，完成、取消或非法连接时清理状态。
- 左连接支持 `left` / `right` 双输入端口，执行器按目标端口传递左右上游 `TableData`。
- 普通算子继续使用统一 `in` 输入；字段下拉、输入预览和表头均来自上游输入节点，`header_row` 在输入节点解析时保持一致。
- `schema_version: 1`、既有节点类型和离线边界保持不变；旧左连接的 `right_path/right_sheet` 配置保留兼容回退。
- 增加核心、执行器、运行时和 GUI 针对性测试，并更新用户指南、架构说明和交接文档。

## 验证

- `uv run pytest -q`：100 项通过。
- `uv run python -m compileall -q main.py src tests`：通过。
- `powershell -ExecutionPolicy Bypass -File packaging/build.ps1`：通过。
- `powershell -ExecutionPolicy Bypass -File packaging/smoke.ps1`：`PACKAGED_SMOKE_OK`。
