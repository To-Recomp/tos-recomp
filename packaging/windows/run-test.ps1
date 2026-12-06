# Runs the game once on Windows with the performance counters on and keeps every log (the Windows counterpart of
# packaging/perf-test/run-test.sh). Folder layout (made by scripts/deploy-windows-game.sh):
#   bin\tos_game.exe  game\ (the disc files)  recomplauncher.json  settings.toml  work\card-a.raw (made by the game)
#
#   powershell -ExecutionPolicy Bypass -File run-test.ps1 [-Label NAME] [-FreshCard]
#
#   -Label NAME   a word in the log folder's name (the machine, the mode)
#   -FreshCard    start again from a blank memory card (the working card in work\ keeps your progress otherwise)
#
# The logs go to logs\<time>-<label>\: game.log (everything the game printed, with the per-second [bench] lines),
# machine.txt (Windows, CPU, memory, GPU and driver), exit-code.txt. Nothing is installed and nothing leaves this folder.
param([string]$Label = 'test', [switch]$FreshCard)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path bin\tos_game.exe) -or -not (Test-Path game\files)) { throw 'bin\tos_game.exe or game\files is missing' }

$run = Join-Path logs ("{0}-{1}" -f (Get-Date -Format 'yyyyMMdd-HHmmss'), $Label)
New-Item -ItemType Directory -Force -Path $run, "$run\diag", work | Out-Null
if ($FreshCard) { Remove-Item -Force -ErrorAction SilentlyContinue work\card-a.raw }
if (-not (Test-Path settings.toml)) { "[video]`nfullscreen = false`nstats = `"fps`"`n" | Set-Content -Encoding ascii settings.toml }

$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
@(
  "date: $(Get-Date -Format o)", "label: $Label",
  "os: $($os.Caption) $($os.Version) build $($os.BuildNumber)",
  "cpu: $($cpu.Name) ($($cpu.NumberOfLogicalProcessors) threads)",
  "memory_gb: $([math]::Round($os.TotalVisibleMemorySize / 1MB, 1))",
  (Get-CimInstance Win32_VideoController | ForEach-Object { "gpu: $($_.Name) driver $($_.DriverVersion)" }),
  "sha256 tos_game.exe: $((Get-FileHash bin\tos_game.exe -Algorithm SHA256).Hash.ToLower())"
) | Set-Content -Encoding utf8 "$run\machine.txt"

$env:GCRECOMP_CARD_IMAGE = Join-Path $PSScriptRoot 'work\card-a.raw'
$env:GCRECOMP_DIAG_DIR = Join-Path $PSScriptRoot "$run\diag"
$env:GCRECOMP_BENCH = '1'
$env:TOREC_MANIFEST = Join-Path $PSScriptRoot 'recomplauncher.json'
$env:RECOMPLAUNCHER_DATA = $PSScriptRoot

$p = Start-Process -FilePath (Join-Path $PSScriptRoot 'bin\tos_game.exe') -ArgumentList 'game/sys/main.dol', 'game/files' `
  -WorkingDirectory $PSScriptRoot -RedirectStandardOutput "$run\game.log" -RedirectStandardError "$run\game.err.log" -PassThru -Wait
"$($p.ExitCode)" | Set-Content -Encoding ascii "$run\exit-code.txt"
Write-Host "finished, exit code $($p.ExitCode), logs in $run"
