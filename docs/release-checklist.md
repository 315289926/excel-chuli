# alpha2 发布检查表

## 已在构建机验证

- `uv run pytest`：单元、集成和 GUI 测试通过。
- `packaging/build.ps1`：Windows 11 x64 onedir 构建通过。
- `packaging/smoke.ps1`：打包 EXE 启动 5 秒未提前退出，内置 CJK 字体存在。
- 10,000 行、中文目录/文件名/Sheet/列名的 Input → Filter → Export 集成流程通过。
- 源码和打包脚本无网络/API 引用。

## 正式发布前仍需执行

- 在未安装 Python 的干净 Windows 10 x64 虚拟机断网运行全流程。
- 在未安装 Python 的干净 Windows 11 x64 虚拟机断网运行全流程。
- 核对 SmartScreen/杀毒软件提示；正式发布建议加入代码签名。
- 以压缩包分发整个 `dist/WanXiangTable/`，确认解压后的字体和 Qt 插件未被遗漏。
