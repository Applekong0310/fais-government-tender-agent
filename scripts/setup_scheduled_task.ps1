<#
.SYNOPSIS
    Registers (or removes) a Windows Task Scheduler task that runs the FAIS
    daily pipeline automatically every day, using this project's own
    virtual environment.

.DESCRIPTION
    Creates a scheduled task that runs:
        venv\Scripts\python.exe run_daily.py
    once a day at the given time (default 09:00), from this project's
    folder. run_daily.py runs the full pipeline (monitor, download, match,
    score, report, Telegram notify) and logs every run to
    logs\daily_run.log.

    Safe to re-run any time (e.g. after moving the project folder) - it
    just re-registers the task with the current paths.

.PARAMETER Time
    Time of day to run, 24-hour "HH:mm" format. Default "09:00".

.PARAMETER Uninstall
    Removes the scheduled task instead of creating it.

.EXAMPLE
    .\scripts\setup_scheduled_task.ps1
    Registers the task to run daily at 9:00 AM.

.EXAMPLE
    .\scripts\setup_scheduled_task.ps1 -Time "08:30"
    Registers the task to run daily at 8:30 AM instead.

.EXAMPLE
    .\scripts\setup_scheduled_task.ps1 -Uninstall
    Removes the scheduled task.
#>

param(
    [string]$TaskName = "FAIS Daily Tender Report",
    [string]$Time = "09:00",
    [switch]$Uninstall
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $ProjectRoot "venv\Scripts\python.exe"
$ScriptPath = Join-Path $ProjectRoot "run_daily.py"

if ($Uninstall) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task '$TaskName' (if it existed)."
    exit 0
}

if (-not (Test-Path $PythonExe)) {
    Write-Error "Python virtual environment not found at $PythonExe. Create it first (see README.md 'Setup')."
    exit 1
}

if (-not (Test-Path $ScriptPath)) {
    Write-Error "run_daily.py not found at $ScriptPath."
    exit 1
}

$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`"" -WorkingDirectory $ProjectRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $Time
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd -WakeToRun

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Runs the FAIS Government Intelligence Platform daily pipeline (monitor, download, match, score, report, Telegram) once a day." `
    -Force | Out-Null

Write-Host "Scheduled task '$TaskName' registered to run daily at $Time using:"
Write-Host "  $PythonExe $ScriptPath"
Write-Host ""
Write-Host "Useful commands:"
Write-Host "  Get-ScheduledTask -TaskName '$TaskName'        # check it exists"
Write-Host "  Start-ScheduledTask -TaskName '$TaskName'      # run it right now, as a test"
Write-Host "  Get-ScheduledTaskInfo -TaskName '$TaskName'    # see last/next run time and last result"
Write-Host "  .\scripts\setup_scheduled_task.ps1 -Uninstall  # remove it"
