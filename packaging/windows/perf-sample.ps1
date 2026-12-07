# Hardware samplers for run-test.ps1 (dot-sourced): what the graphics card and the processor do while the game runs, to tell a game that
# is held back by the machine from one that waits for itself.
#
#   Start-GpuLog <csv>     starts nvidia-smi writing one line per second (time, power state, graphics and memory clock, GPU and memory
#                          use, power, temperature) to <csv>; returns the process to stop, or $null without an NVIDIA driver
#   New-ThreadState <proc> state for Get-ThreadLoad
#   Get-ThreadLoad <state> percent of one core each thread of the process used since the previous call (the first call returns $null):
#                          @{ Total = sum; Top = the six busiest { Id; Pct } }. A thread at 90 to 100 is a core the game is waiting for.
#
# Both are only for reading: they change nothing in the game.

function Start-GpuLog([string]$Path) {
  $nv = Get-Command nvidia-smi -ErrorAction SilentlyContinue
  if (-not $nv) { return $null }
  Start-Process -FilePath $nv.Source -WindowStyle Hidden -PassThru -RedirectStandardOutput $Path `
    -ArgumentList '--query-gpu=timestamp,pstate,clocks.gr,clocks.mem,utilization.gpu,utilization.memory,power.draw,temperature.gpu', '--format=csv', '-l', '1'
}

function New-ThreadState($Process) { @{ Process = $Process; Prev = @{}; At = $null } }

function Get-ThreadLoad($State) {
  $p = $State.Process
  $p.Refresh()
  $now = Get-Date
  $cur = @{}
  foreach ($t in $p.Threads) { try { $cur[$t.Id] = $t.TotalProcessorTime.TotalMilliseconds } catch { } }
  $result = $null
  if ($State.At) {
    $dt = ($now - $State.At).TotalMilliseconds
    if ($dt -gt 0) {
      $loads = @($cur.Keys | ForEach-Object {
          $before = if ($State.Prev.ContainsKey($_)) { $State.Prev[$_] } else { 0 }
          [pscustomobject]@{ Id = $_; Pct = [math]::Round(100 * ($cur[$_] - $before) / $dt) }
        } | Sort-Object Pct -Descending)
      $result = [pscustomobject]@{ Total = ($loads | Measure-Object Pct -Sum).Sum; Top = @($loads | Select-Object -First 6) }
    }
  }
  $State.Prev = $cur
  $State.At = $now
  $result
}
