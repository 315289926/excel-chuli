# v6.0 alpha1 ExecPlan（已完成）

## 模式与风险

- 模式：NEW
- 风险：R2（桌面应用、工作流协议、发布构建）
- 数据安全：只读输入文件；导出与工作流均先写临时文件再原子替换。
- 回滚：源码由 Git 管理；构建产物可删除后重建；无数据库、云资源或远程状态。

## 已交付范围

已实现 PySide6 节点画布、Input/等值 Filter/Export 三节点、DAG 执行、Workflow JSON 保存加载、中文 Excel 路径与 10,000 行集成测试、Windows 10/11 x64 onedir EXE。高级算子、缓存、预览、安装器和在线功能后置。

## 已完成步骤

1. 建立 Python 3.11+ 工程、依赖锁和纯核心模型。
2. 实现 Excel I/O、三节点运行时、DAG 校验和同步执行器。
3. 实现最小画布、合法连线、配置对话框、日志和状态。
4. 增加单元、集成与 GUI 冒烟测试。
5. 生成 PyInstaller onedir 发布目录，并执行本机构建产物启动检查。
6. 完成独立复核并修复类型筛选、加载校验、损坏配置和覆盖确认问题。

## 验证结果

- `uv run pytest`：25 passed。
- `uv run python -m compileall -q main.py src tests`：通过。
- `packaging/build.ps1`：通过，生成 `dist/WanXiangTable/WanXiangTable.exe`。
- `packaging/smoke.ps1`：`PACKAGED_SMOKE_OK`。
- 视觉检查：内置 Noto Sans CJK SC 后中文界面显示正常。
- 静态扫描：应用源码及打包脚本无网络/API 引用。

## 设计合同

- `schema_version: 1` 是 alpha1 持久化合同。
- 核心层不依赖 Qt；UI 经控制器调用。
- 首版同步执行；10,000 行不设未定义的秒数指标。
- 发布整个 onedir 目录，不承诺 Win7、32 位、ARM、单文件或 Excel 样式保真。

## 剩余发布检查

本机构建和启动已验证；无 Python、断网的干净 Windows 10/11 x64 虚拟机复验尚未执行，详见 `docs/release-checklist.md`。

