# Starts run-test.ps1 once, now, in the logged-in user's desktop session (an SSH session has no desktop: a game started from
# it would have no window). Used by scripts/deploy-windows-game.sh.
#
#   powershell -ExecutionPolicy Bypass -File start-in-session.ps1 [-Label NAME] [-Script run-test.ps1]
#
# Registers a one-shot scheduled task, TosTest, that runs as the current user while that user is logged on, and starts it.
param([string]$Label = 'windows', [string]$Script = 'run-test.ps1')
$ErrorActionPreference = 'Stop'
$file = Join-Path $PSScriptRoot $Script
if (-not (Test-Path $file)) { throw "$file is missing" }
$arg = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Label {1}' -f $file, $Label
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $PSScriptRoot
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive
Register-ScheduledTask -TaskName TosTest -Action $action -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName TosTest
Start-Sleep -Seconds 3
(Get-ScheduledTask -TaskName TosTest).State
