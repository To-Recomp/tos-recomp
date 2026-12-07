# Runs the game once on Windows with the performance counters on and keeps every log (the Windows counterpart of
# packaging/perf-test/run-test.sh). Folder layout (made by scripts/deploy-windows-game.sh):
#   bin\tos_game.exe  game\ (the disc files)  recomplauncher.json  settings.toml  work\card-a.raw (made by the game)
#
#   powershell -ExecutionPolicy Bypass -File run-test.ps1 [-Label NAME] [-FreshCard] [-Options 'NAME=VALUE;NAME=VALUE'] [-Vsync on|off|keep] [-InputScript FILE]
#
#   -Label NAME   a word in the log folder's name (the machine, the mode)
#   -FreshCard    start again from a blank memory card (the working card in work\ keeps your progress otherwise)
#   -Options      environment variables for the game, to compare modes (the ones packaging/perf-test/run-test.sh sets):
#                 GCRECOMP_GP_THREADS=0|1|2, GCRECOMP_GL_PERSISTENT=0, GCRECOMP_GPU_XFORM=0 GCRECOMP_GPU_LIGHT=0 (the processor lights and
#                 transforms), GCRECOMP_GL_EAGER_FLUSH=1, GCRECOMP_HW_FMA=0, GCRECOMP_GP_SIMD_LIGHT=0
#   -Vsync        on or off: rewrites settings.toml with that v-sync value (keep: leave it as it is)
#   -Minutes N    close the game by itself after N minutes, the way the close button does (0: no limit). close.txt says how it went;
#                 when the game has not closed 20 s later it is dumped (ProcDump) and ended
#   -NoSample     do not sample the graphics card (nvidia-smi every second) and the threads (every two seconds): a run without gpu.csv and
#                 threads.csv, to tell whether the sampling itself disturbs the game
#   -InputScript FILE  a scripted-input file in this folder (docs/INPUT_SCRIPT.md of gcrecomp): the game plays it (TOS_SCRIPT=@FILE) and nobody has to touch the keyboard
#
# The logs go to logs\<time>-<label>\: game.log (everything the game printed, with the per-second [bench] lines),
# machine.txt (Windows, CPU, memory, GPU and driver), exit-code.txt, and hang.txt + hang-<pid>.dmp when the window stops responding. Nothing is installed and nothing leaves this folder.
param([string]$Label = 'test', [switch]$FreshCard, [string]$Options = '', [string]$Vsync = 'keep', [double]$Minutes = 0, [switch]$NoSample, [string]$InputScript = '')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path bin\tos_game.exe) -or -not (Test-Path game\files)) { throw 'bin\tos_game.exe or game\files is missing' }

$run = Join-Path logs ("{0}-{1}" -f (Get-Date -Format 'yyyyMMdd-HHmmss'), $Label)
New-Item -ItemType Directory -Force -Path $run, "$run\diag", work | Out-Null
if ($FreshCard) { Remove-Item -Force -ErrorAction SilentlyContinue work\card-a.raw }
if (-not (Test-Path settings.toml)) { "[video]`nfullscreen = false`nstats = `"fps`"`n" | Set-Content -Encoding ascii settings.toml }

if ($Vsync -ne 'keep') { "[video]`nfullscreen = false`nstats = `"fps`"`nvsync = $(if ($Vsync -eq 'off') { 'false' } else { 'true' })`n" | Set-Content -Encoding ascii settings.toml }
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
@(
  "date: $(Get-Date -Format o)", "label: $Label", "options: $Options", "vsync: $Vsync",
  "os: $($os.Caption) $($os.Version) build $($os.BuildNumber)",
  "cpu: $($cpu.Name) ($($cpu.NumberOfLogicalProcessors) threads)",
  "memory_gb: $([math]::Round($os.TotalVisibleMemorySize / 1MB, 1))",
  (Get-CimInstance Win32_VideoController | ForEach-Object { "gpu: $($_.Name) driver $($_.DriverVersion)" }),
  "power_scheme: $(((powercfg /getactivescheme) -join ' ').Trim())",
  "gpu_limits: $(if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) { (nvidia-smi --query-gpu=clocks.max.gr,clocks.max.mem,power.limit,pcie.link.gen.current,pcie.link.width.current --format=csv,noheader) } else { 'no nvidia-smi' })",
  "sha256 tos_game.exe: $((Get-FileHash bin\tos_game.exe -Algorithm SHA256).Hash.ToLower())"
) | Set-Content -Encoding utf8 "$run\machine.txt"

$env:GCRECOMP_CARD_IMAGE = Join-Path $PSScriptRoot 'work\card-a.raw'
$env:GCRECOMP_DIAG_DIR = Join-Path $PSScriptRoot "$run\diag"
$env:GCRECOMP_BENCH = '1'
$env:TOREC_MANIFEST = Join-Path $PSScriptRoot 'recomplauncher.json'
$env:RECOMPLAUNCHER_DATA = $PSScriptRoot
foreach ($o in ($Options -split ';' | Where-Object { $_ -match '^\s*\w+=' })) { $k, $v = $o.Split('=', 2); [Environment]::SetEnvironmentVariable($k.Trim(), $v.Trim(), 'Process') }
if ($InputScript -ne '') { $env:TOS_SCRIPT = '@' + (Join-Path $PSScriptRoot $InputScript) }

$p = Start-Process -FilePath (Join-Path $PSScriptRoot 'bin\tos_game.exe') -ArgumentList 'game/sys/main.dol', 'game/files' `
  -WorkingDirectory $PSScriptRoot -RedirectStandardOutput "$run\game.log" -RedirectStandardError "$run\game.err.log" -PassThru
$null = $p.Handle   # keeps the handle open: without it ExitCode is empty once the process is gone
try { $p.PriorityClass = 'Normal' } catch { }
Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool IsHungAppWindow(System.IntPtr h); [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(System.IntPtr h, out uint pid);'

# Hang guard: when Windows reports the window as not responding for 10 s in a row, write a full memory dump of the game (at most 3 per run, none in the first minute)
# (logs\<run>\hang-<pid>.dmp, a few hundred MB, made by ProcDump, holds the game's memory: never share it) so the stuck threads can be read
# afterwards (scripts/minidump-threads.py). The game is left running.
# ProcDump (Microsoft, Sysinternals) writes the dump; comsvcs.dll's MiniDump gives an empty one on this Windows. Downloaded once to
# tools\ and its Microsoft signature checked.
$procdump = Join-Path $PSScriptRoot 'tools\procdump64.exe'
if (-not (Test-Path $procdump)) {
  try {
    New-Item -ItemType Directory -Force -Path tools | Out-Null
    Invoke-WebRequest https://live.sysinternals.com/procdump64.exe -OutFile $procdump -UseBasicParsing
    $sig = Get-AuthenticodeSignature $procdump
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') { Remove-Item $procdump; throw 'bad signature' }
  } catch { $procdump = $null; "no ProcDump, no hang dump: $_" | Add-Content -Encoding ascii "$run\hang.txt" }
}
# What the graphics card does (gpu.csv, one line per second: power state, clocks, use) and the processor (threads.csv): perf-sample.ps1.
. (Join-Path $PSScriptRoot 'perf-sample.ps1')
$gpuLog = $null
if (-not $NoSample) { try { $gpuLog = Start-GpuLog "$run\gpu.csv" } catch { } }
$threadState = New-ThreadState $p
$stuck = 0; $dumps = 0; $started = Get-Date
$closing = $false
while (-not $p.WaitForExit(2000)) {
  $p.Refresh()
  # What the processor does: percent of one core per thread, every two seconds (threads.csv: time;sum;thread:percent,...). A failed sample is skipped.
  if (-not $NoSample) {
    try {
      $load = Get-ThreadLoad $threadState
      if ($load) { "$(Get-Date -Format o);$($load.Total);$(($load.Top | ForEach-Object { "$($_.Id):$($_.Pct)" }) -join ',')" | Add-Content -Encoding ascii "$run\threads.csv" }
    } catch { }
  }
  if ($Minutes -gt 0 -and -not $closing -and ((Get-Date) - $started).TotalMinutes -ge $Minutes) {
    $closing = $true
    $t0 = Get-Date
    $sent = $p.CloseMainWindow()
    if ($p.WaitForExit(20000)) {
      "$(Get-Date -Format o) graceful: closed $([math]::Round(((Get-Date) - $t0).TotalSeconds, 1)) s after the close request at $Minutes min" | Add-Content -Encoding ascii "$run\close.txt"
    } else {
      $p.Refresh(); $h = $p.MainWindowHandle; $wpid = [uint32]0
      $wtid = if ($h -ne [IntPtr]::Zero) { [W.U]::GetWindowThreadProcessId($h, [ref]$wpid) } else { 0 }
      $hung = if ($h -ne [IntPtr]::Zero) { [W.U]::IsHungAppWindow($h) } else { 'no window' }
      "$(Get-Date -Format o) NOT closed 20 s after the close request at $Minutes min (CloseMainWindow=$sent; window $h owned by thread $wtid, IsHungAppWindow=$hung): dump, then ended" | Add-Content -Encoding ascii "$run\close.txt"
      if ($procdump) { & $procdump -accepteula -ma $p.Id "$PSScriptRoot\$run\close-$($p.Id).dmp" *> "$run\procdump-close.log" }
      Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
      $p.WaitForExit(5000) | Out-Null
    }
    break
  }
  if ($p.Responding) { $stuck = 0; continue }
  $stuck += 2
  # the first minute is the game loading (Windows may flag the window for a few seconds then): no dump; at most 3 dumps per run
  if ($stuck -ge 10 -and $dumps -lt 3 -and ((Get-Date) - $started).TotalSeconds -gt 60) {
    $dumps++; $stuck = -60   # next dump only after a minute more of not responding
    $p.Refresh(); $h = $p.MainWindowHandle; $wpid = [uint32]0
    $wtid = if ($h -ne [IntPtr]::Zero) { [W.U]::GetWindowThreadProcessId($h, [ref]$wpid) } else { 0 }
    "not responding since $(Get-Date -Format o): dump $dumps; window $h owned by thread $wtid, IsHungAppWindow=$(if ($h -ne [IntPtr]::Zero) { [W.U]::IsHungAppWindow($h) } else { 'no window' })" | Add-Content -Encoding ascii "$run\hang.txt"
    if ($procdump) { & $procdump -accepteula -ma $p.Id "$PSScriptRoot\$run\hang-$($p.Id)-$dumps.dmp" *> "$run\procdump-$dumps.log" }
  }
}
if ($gpuLog) { Stop-Process -Id $gpuLog.Id -Force -ErrorAction SilentlyContinue }
"$($p.ExitCode)" | Set-Content -Encoding ascii "$run\exit-code.txt"
Write-Host "finished, exit code $($p.ExitCode), logs in $run"
