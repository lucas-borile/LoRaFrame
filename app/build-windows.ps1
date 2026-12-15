$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Invoke-Python {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Python terminou com código $LASTEXITCODE" }
}

Invoke-Python "python" @("-m", "venv", ".venv")
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
Invoke-Python $python @("-m", "pip", "install", ".", "pyinstaller")
Invoke-Python $python @("-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--name", "LoRaImageSender", "launcher.py")
Write-Host "Executável: $PSScriptRoot\dist\LoRaImageSender.exe"
