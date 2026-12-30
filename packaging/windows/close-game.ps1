# Asks the running game to close, the way the close button does, and says how it went. It must run in the logged-in user's
# desktop session (packaging/windows/start-in-session.ps1 -Script close-game.ps1): a process started from an SSH session sits on
# another desktop and sees no window of the game, so it cannot ask a window to close and its "not responding" test means nothing.
#
#   start-in-session.ps1 -Script close-game.ps1      (used by scripts/stop-windows-game.sh)
#
# Writes close.txt in the newest run's folder (logs\<run>\): graceful or not, how many seconds the game took, and whether
# Windows reported the window as hung. Nothing is killed here: the caller decides what to do when the game is still running.
param([string]$Label = '', [string]$Options = '', [string]$Vsync = '', [double]$Minutes = 0, [int]$Wait = 20)
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$run = Get-ChildItem (Join-Path $root 'logs') -Directory -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
$out = if ($run) { Join-Path $run.FullName 'close.txt' } else { Join-Path $root 'close.txt' }
function Say($t) { "$(Get-Date -Format o) $t" | Add-Content -Encoding ascii $out }

$p = Get-Process tos_game -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $p) { Say 'no game running'; exit 0 }
$id = $p.Id
Add-Type -Namespace W -Name C -MemberDefinition '[DllImport("user32.dll")] public static extern bool IsHungAppWindow(System.IntPtr h);'
$p.Refresh()
$h = $p.MainWindowHandle
if ($h -eq [IntPtr]::Zero) { Say "pid $id has no main window in this session"; exit 0 }
$hung = [W.C]::IsHungAppWindow($h)
$t0 = Get-Date
$sent = $p.CloseMainWindow()
for ($i = 0; $i -lt $Wait * 4; $i++) {
  Start-Sleep -Milliseconds 250
  if (-not (Get-Process -Id $id -ErrorAction SilentlyContinue)) {
    Say ("graceful: pid $id closed {0:N1} s after the close request (window hung before: $hung)" -f ((Get-Date) - $t0).TotalSeconds)
    exit 0
  }
}
Say "NOT closed: pid $id still running $Wait s after the close request (CloseMainWindow=$sent, window hung before: $hung, hung now: $([W.C]::IsHungAppWindow($h)))"
