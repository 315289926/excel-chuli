# 万象式表格处理平台 v6.0 项目交接

## 新对话快速交接（2026-08-04）

项目当前可继续开发，最近已完成“多输入连线与输入源一致性”功能：输出端口点击后有跟随鼠标的临时线；左连接使用 `left` / `right` 两个输入端口；普通算子从 `in` 连线获取数据；表头行只在 `input.xlsx` 输入节点选择，并沿上游数据保持一致。

主要代码位置：`src/wanxiang_table/canvas/`（画布和连线）、`core/executor.py`（按端口执行）、`operators/model_operators.py`（左连接）、`ui/dialogs.py`（字段配置）、`app/controller.py`（输入预览）。

验证已完成：`uv run pytest -q` 为 100 项通过，编译检查通过，EXE 构建和冒烟测试通过（`PACKAGED_SMOKE_OK`）。

继续开发前请保持：`schema_version: 1`、既有节点类型、离线运行边界不变。先查看本摘要、下方详细交接、`docs/architecture.md` 和已完成计划 `docs/exec-plans/completed/multi-input-connections.md`，再检查 Git 状态和测试基线。

## 当前状态

项目是 Windows 离线 Excel 工作流桌面程序，技术栈为 Python 3.12、PySide6、pandas、openpyxl，使用 PyInstaller 打包 EXE。

已完成：

- 节点画布、工作流 JSON 保存/加载、DAG 执行、日志、预览和统计。
- 16 类数据清洗算子。
- 输入 Excel 选择后自动读取工作表，并提供下拉选择。
- 统一蓝色 UI 主题和中文字体资源。
- 万象模型风格算子：排序、计算字段、字段调整、条件筛选、左连接、数据聚合、数据输出。
- 常用参数改为可视化配置：字段下拉、中文枚举、复选框、规则添加/删除。
- 复杂旧配置自动切换到高级 JSON，避免保存时丢失嵌套规则。
- 连线交互支持点击输出后显示跟随鼠标的临时线；左连接使用 `left` / `right` 双输入端口，左右数据表由连线提供。
- `input.xlsx` 的表头行随输入节点解析并写入数据元信息；普通算子和左连接配置均使用对应上游输入的表头与字段。

## 重要兼容约束

- 保持 `schema_version: 1`。
- 不要改名或删除既有节点类型，例如 `input.xlsx`、`filter.equals`、`export.xlsx` 和 `clean.*`。
- 保持离线边界，不引入网络服务、账号或云端依赖。
- 普通算子仍是单输入 DAG；左连接已支持双输入端口。旧 `join.left` 配置中的 `right_path/right_sheet` 仍有兼容回退，但新配置优先使用连线输入。

## 常用命令

```powershell
uv sync
uv run python main.py
uv run pytest -q
uv run python -m compileall -q main.py src tests
powershell -ExecutionPolicy Bypass -File packaging/build.ps1
powershell -ExecutionPolicy Bypass -File packaging/smoke.ps1
```

最近一次验证：95 项测试通过，编译通过，打包启动冒烟输出 `PACKAGED_SMOKE_OK`。

## 主要入口

- `src/wanxiang_table/core/`：工作流、执行器、数据模型。
- `src/wanxiang_table/operators/definitions.py`：算子名称、分类、默认配置和帮助。
- `src/wanxiang_table/operators/registry.py`：算子注册。
- `src/wanxiang_table/operators/cleaning.py`：清洗算子实现。
- `src/wanxiang_table/operators/model_operators.py`：排序、计算字段、左连接、数据聚合。
- `src/wanxiang_table/ui/dialogs.py`：节点参数配置界面。
- `src/wanxiang_table/ui/toolbox.py`：左侧算子工具箱。
- `docs/exec-plans/completed/operator-taxonomy-visual-config.md`：最近一次功能计划和验收记录。

## 下一步建议

1. 为可视化配置补充更多专用规则编辑器，减少高级 JSON 使用场景。
2. 在干净的 Windows 10/11、无 Python、断网环境验证 EXE。
3. 再考虑 CSV、超大文件分批处理和后台执行。

## 新对话启动提示词

> 请先阅读 `AGENTS.md`、`README.md`、`docs/handoff.md`、`docs/architecture.md` 和最近的 completed ExecPlan。保持 `schema_version: 1`、旧节点类型和离线边界不变。先检查 Git 状态和测试基线，再实现新的需求；完成后运行针对性测试、全量测试、编译检查和必要的 EXE 冒烟验证。
