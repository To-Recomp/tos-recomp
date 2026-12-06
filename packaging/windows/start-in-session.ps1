# Starts run-test.ps1 once, now, in the logged-in user's desktop session (an SSH session has no desktop: a game started from
# it would have no window). Used by scripts/deploy-windows-game.sh.
#
#   powershell -ExecutionPolicy Bypass -File start-in-session.ps1 [-Label NAME] [-Script run-test.ps1] [-Options 'A=1;B=2'] [-Vsync on|off|keep]
#
# Registers a one-shot scheduled task, TosTest, that runs as the current user while that user is logged on, and starts it.
param([string]$Label = 'windows', [string]$Script = 'run-test.ps1', [string]$Options = '', [string]$Vsync = 'keep')
$ErrorActionPreference = 'Stop'
$file = Join-Path $PSScriptRoot $Script
if (-not (Test-Path $file)) { throw "$file is missing" }
$arg = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Label {1} -Options "{2}" -Vsync {3}' -f $file, $Label, $Options, $Vsync
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory $PSScriptRoot
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive
# Priority 4 is Normal (the default, 7, is below normal: a game would run slower than the same program started by hand); no time limit.
$settings = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName TosTest -Action $action -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName TosTest
Start-Sleep -Seconds 3
(Get-ScheduledTask -TaskName TosTest).State
