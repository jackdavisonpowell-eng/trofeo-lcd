# Sample a process's CPU in short windows. Averages hide stutter; this shows the bursts.
#   .\tools\cpuburst.ps1 -Id 1234            (or -Name TRCC)
param(
    [int]$Id,
    [string]$Name,
    [int]$WindowMs = 50,
    [int]$Windows = 200
)
$proc = if ($Id) { Get-Process -Id $Id } else { Get-Process $Name | Select-Object -First 1 }
$prev = $proc.TotalProcessorTime.TotalMilliseconds
$clock = [Diagnostics.Stopwatch]::StartNew()
$last = 0.0
$samples = for ($i = 0; $i -lt $Windows; $i++) {
    Start-Sleep -Milliseconds $WindowMs
    $proc.Refresh()
    $now = $clock.Elapsed.TotalMilliseconds
    $cpu = $proc.TotalProcessorTime.TotalMilliseconds
    [math]::Round(100 * ($cpu - $prev) / ($now - $last))
    $prev = $cpu; $last = $now
}
$sorted = $samples | Sort-Object
'{0} (pid {1}): mean {2:N1}% of one core  p50 {3}%  p95 {4}%  max {5}%  windows >=50%: {6} of {7}' -f `
    $proc.Name, $proc.Id, ($samples | Measure-Object -Average).Average, $sorted[[int]($sorted.Count * 0.5)],
    $sorted[[int]($sorted.Count * 0.95)], $sorted[-1], @($samples | Where-Object { $_ -ge 50 }).Count, $samples.Count
