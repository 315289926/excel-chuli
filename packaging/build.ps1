$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $ProjectRoot
try {
    uv sync --frozen
    uv run pyinstaller --clean --noconfirm packaging/wanxiang_table.spec
} finally {
    Pop-Location
}

