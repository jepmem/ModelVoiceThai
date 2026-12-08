param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
    Write-Error 'Run setup.ps1 first.'
}
$voiceLauncherArgs = @()
if ($NoBrowser) { $voiceLauncherArgs += '--no-browser' }
& ./.venv/Scripts/python.exe ./run_server.py @voiceLauncherArgs
exit $LASTEXITCODE
