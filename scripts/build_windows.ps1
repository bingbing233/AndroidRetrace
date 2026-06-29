$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
$AppName = "AndroidRetrace"

Set-Location $RootDir

python -m PyInstaller --clean --noconfirm "$AppName.spec"

$ZipPath = "dist\$AppName-windows.zip"
if (Test-Path $ZipPath) {
    Remove-Item $ZipPath -Force
}

Compress-Archive -Path "dist\$AppName\*" -DestinationPath $ZipPath

Write-Host "Windows app: dist\$AppName\$AppName.exe"
Write-Host "Windows zip: $ZipPath"
