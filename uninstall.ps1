#Requires -RunAsAdministrator
# Remove the trofeo-lcd startup task and hand the panel back to TRCC.
$ErrorActionPreference = 'Stop'

if (Get-ScheduledTask -TaskName 'trofeo-lcd' -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName 'trofeo-lcd'
    Unregister-ScheduledTask -TaskName 'trofeo-lcd' -Confirm:$false
    Write-Output 'removed trofeo-lcd task'
}
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
    Where-Object { $_.CommandLine -match 'trofeo_lcd' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

$trccTask = Get-ScheduledTask | Where-Object { $_.Actions.Execute -match 'TRCC\.exe' } | Select-Object -First 1
if ($trccTask) {
    Enable-ScheduledTask -InputObject $trccTask | Out-Null
    Start-ScheduledTask -InputObject $trccTask
    Write-Output "re-enabled and started TRCC task '$($trccTask.TaskName)'"
}
