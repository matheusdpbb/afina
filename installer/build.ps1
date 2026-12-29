# Gera o instalador. Uso: powershell -File installer\build.ps1 [-Output pasta]
param([string]$Output = "$env:USERPROFILE\Downloads")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$work = Join-Path $env:TEMP "afina-build"
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { $python = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" }
$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"

New-Item -ItemType Directory -Force $work | Out-Null
Push-Location $root
try {
    & $python -c "import sys; from pathlib import Path; from afina import logo; logo.save_icon(Path(sys.argv[1]))" "$work\afina.ico"
    $ErrorActionPreference = "Continue"  # o PyInstaller escreve o progresso na saída de erro
    & $python -m PyInstaller --noconfirm --clean --noconsole --name Afina --log-level WARN `
        --icon "$work\afina.ico" --collect-all sv_ttk --add-data "$root\afina\data;afina\data" --collect-submodules pycaw `
        --hidden-import pystray._win32 --distpath "$work\dist" --workpath "$work\build" `
        --specpath $work afina.pyw
    if ($LASTEXITCODE) { throw "O PyInstaller falhou" }
    & $iscc "/Qp" "/DSourceDir=$work\dist\Afina" "/O$Output" installer\afina.iss
    if ($LASTEXITCODE) { throw "O Inno Setup falhou" }
} finally {
    Pop-Location
}
