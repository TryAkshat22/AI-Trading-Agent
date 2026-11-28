param([switch]$Apply)
$ErrorActionPreference='Stop'
if ((Get-TimeZone).Id -ne 'Eastern Standard Time') { throw 'Eastern Windows timezone required.' }
$name='Paper Trading - Model 2 Shadow Research'
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Shadow task already exists. No changes made.' }
if (!(Test-Path "$PSScriptRoot\.venv\Scripts\python.exe")) { throw 'Python missing.' }
Write-Host 'New research-only task: weekdays 21:10 ET; current user logged in; no existing tasks modified.'
if (!$Apply) { return }
$a=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -ExecutionPolicy Bypass -File "'+(Join-Path $PSScriptRoot 'run_model2_shadow.ps1')+'"') -WorkingDirectory $PSScriptRoot
$t=New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At ([datetime]::Today.AddHours(21).AddMinutes(10))
$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
$p=New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $a -Trigger $t -Settings $s -Principal $p | Out-Null
Write-Host 'Registered research task. No task explicitly started.'
