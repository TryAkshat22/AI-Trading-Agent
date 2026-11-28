$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$folder=Join-Path $env:LOCALAPPDATA 'PaperTradingAgent\shadow_research'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$log=Join-Path $folder 'scheduled-shadow.log'
# Only research; no execution or trading commands.
$ErrorActionPreference='Continue'
& "$PSScriptRoot\.venv\Scripts\python.exe" -u -m model2_shadow_scan --scheduled 2>&1 | Out-File -FilePath $log -Append -Encoding utf8
exit $LASTEXITCODE
