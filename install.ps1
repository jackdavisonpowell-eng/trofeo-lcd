#Requires -RunAsAdministrator
# Replace TRCC with trofeo-lcd. TRCC stays installed; uninstall.ps1 puts it back.
# If the panel check fails, TRCC is restarted and nothing is changed.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$local = Join-Path $root 'local'
New-Item -ItemType Directory -Force $local | Out-Null
Start-Transcript -Path (Join-Path $local 'install.log') -Force | Out-Null

try {
    $python = (Get-Command python.exe).Source
    $pythonw = Join-Path (Split-Path $python) 'pythonw.exe'

    # PawnIO's MSR module ships inside LibreHardwareMonitorLib (FanControl bundles a copy).
    $msr = Join-Path $local 'IntelMSR.bin'
    if (-not (Test-Path $msr)) {
        $lhm = @(
            "${env:ProgramFiles(x86)}\FanControl\LibreHardwareMonitorLib.dll",
            "$env:ProgramFiles\FanControl\LibreHardwareMonitorLib.dll",
            "$env:ProgramFiles\LibreHardwareMonitor\LibreHardwareMonitorLib.dll"
        ) | Where-Object { Test-Path $_ } | Select-Object -First 1
        if (-not $lhm) { throw 'LibreHardwareMonitorLib.dll not found; CPU temp needs its IntelMSR PawnIO module' }
        $asm = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes($lhm))
        $stream = $asm.GetManifestResourceStream('LibreHardwareMonitor.Resources.PawnIo.IntelMSR.bin')
        $file = [IO.File]::Create($msr); $stream.CopyTo($file); $file.Close()
        Write-Output "extracted IntelMSR.bin from $lhm"
    }

    # Stop TRCC and everything it launched from its own folder (USBLCD, USBLCDNEW, bundled HWiNFO).
    $trccTask = Get-ScheduledTask | Where-Object { $_.Actions.Execute -match 'TRCC\.exe' } | Select-Object -First 1
    $trccDir = if ($trccTask) { Split-Path $trccTask.Actions[0].Execute.Trim('"') } else { $null }
    if ($trccDir) {
        Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($trccDir, 'OrdinalIgnoreCase') } | Stop-Process -Force
        Start-Sleep -Seconds 2
    }

    $check = Start-Process $python -ArgumentList '-m', 'trofeo_lcd', 'check', '--hold', '3' -WorkingDirectory $root `
        -NoNewWindow -Wait -PassThru -RedirectStandardOutput "$local\check.out" -RedirectStandardError "$local\check.err"
    Get-Content "$local\check.out", "$local\check.err"
    if ($check.ExitCode -ne 0) {
        if ($trccTask) { Start-ScheduledTask -InputObject $trccTask }
        throw "panel check failed (exit $($check.ExitCode)); TRCC restarted, nothing installed"
    }

    if ($trccTask) { Disable-ScheduledTask -InputObject $trccTask | Out-Null; Write-Output "disabled TRCC startup task '$($trccTask.TaskName)'" }

    $user = "$env:USERDOMAIN\$env:USERNAME"
    $action = New-ScheduledTaskAction -Execute $pythonw -Argument '-m trofeo_lcd run' -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName 'trofeo-lcd' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
    Start-ScheduledTask -TaskName 'trofeo-lcd'
    Start-Sleep -Seconds 5
    Write-Output 'trofeo-lcd task started; log:'
    Get-Content (Join-Path $local 'trofeo.log') -Tail 5 -ErrorAction SilentlyContinue
}
finally {
    Stop-Transcript | Out-Null
}
