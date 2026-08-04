# 万象式表格处理平台 v6.0 alpha2

一款完全离线的 Windows 桌面 Excel 工作流工具。alpha2 提供可视化节点画布、万象模型风格的处理算子、分页预览、处理统计和工作流 JSON 保存/恢复。

## 系统要求

- 开发：Windows 10/11 x64、`uv`、Python 3.11–3.13（锁定环境使用 3.12）
- 发布：Windows 10/11 x64；目标电脑无需 Python，也无需联网
- 当前版本仅支持 `.xlsx`；不保留源文件样式、宏、图表或密码保护

## 开发命令

```powershell
uv sync
uv run python main.py
uv run pytest
```

## 构建 EXE

```powershell
powershell -ExecutionPolicy Bypass -File packaging/build.ps1
powershell -ExecutionPolicy Bypass -File packaging/smoke.ps1
```

产物位于 `dist/WanXiangTable/`。必须分发整个目录；双击 `WanXiangTable.exe` 启动。
跨机发布前按 `docs/release-checklist.md` 在无 Python、断网的干净 Windows 10/11 x64 环境复验。

## alpha2 范围

内置数据输入、排序、计算字段、字段选择、条件筛选、字段调整、去重、空值处理、类型转换、字段转换、日期时间、正则、字典映射、异常值、标准化、字段拆分、字段合并、替换、数据校验、左连接、数据聚合和数据输出。输入节点和左连接的 Excel 工作表会在选择文件后自动读取并提供下拉选择。常用字段、枚举和规则均可在图形化配置中选择或添加，复杂场景仍可切换到高级 JSON。支持节点复制/删除/禁用、撤销/恢复、运行到当前节点、输入/输出/错误数据预览、处理统计、帮助和节点间安全停止。

左连接当前从配置中选择右侧本地 `.xlsx` 文件，工作流仍保持单输入 DAG；多输入端口、CSV、真正的分批流式处理、算子执行中的强制中断、安装器、AI 和云端能力不在本版本范围内。

详见 [用户指南](docs/user-guide.md)、[架构说明](docs/architecture.md) 与 [项目交接](docs/handoff.md)。

第三方组件及字体许可见 `THIRD_PARTY_NOTICES.md`；内置 Noto Sans CJK SC 字体按 `resources/fonts/OFL-1.1.txt` 分发。
