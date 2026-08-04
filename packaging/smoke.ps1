$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DistRoot = Join-Path $ProjectRoot "dist\WanXiangTable"
$ExePath = Join-Path $DistRoot "WanXiangTable.exe"
$FontPath = Join-Path $DistRoot "_internal\resources\fonts\NotoSansCJKsc-Regular.otf"

if (-not (Test-Path -LiteralPath $ExePath)) {
    throw "Missing packaged executable: $ExePath"
}
if (-not (Test-Path -LiteralPath $FontPath)) {
    throw "Missing packaged CJK font: $FontPath"
}

$Process = Start-Process -FilePath $ExePath -PassThru -WindowStyle Hidden
try {
    Start-Sleep -Seconds 5
    $Process.Refresh()
    if ($Process.HasExited) {
        throw "Packaged application exited early with code $($Process.ExitCode)"
    }
    Write-Output "PACKAGED_SMOKE_OK"
} finally {
    if (-not $Process.HasExited) {
        Stop-Process -Id $Process.Id
        $Process.WaitForExit()
    }
}

