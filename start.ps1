$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Invoke-Checked {
    $command = $args[0]
    $commandArguments = @($args | Select-Object -Skip 1)
    & $command @commandArguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed: $($args[0])" }
}
if (!(Test-Path '.venv/Scripts/python.exe')) {
    Invoke-Checked python -m venv .venv
}
$python = './.venv/Scripts/python.exe'
$stamp = '.venv/studio-requirements.sha256'
$hash = (Get-FileHash requirements.txt).Hash
if (!(Test-Path $stamp) -or (Get-Content $stamp) -ne $hash) {
    Invoke-Checked $python -m pip install -r requirements.txt
    Set-Content -LiteralPath $stamp -Value $hash
}
if (!(Get-Command ffprobe -ErrorAction SilentlyContinue) -and !(Test-Path 'node_modules/@ffprobe-installer/win32-x64/ffprobe.exe')) {
    Invoke-Checked npm.cmd ci --ignore-scripts
}
Invoke-Checked $python -m studio.bootstrap
Invoke-Checked $python -m uvicorn studio.app:app --host 127.0.0.1 --port 8765
