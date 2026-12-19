param(
    [ValidateNotNullOrEmpty()]
    [string]$Name = 'NxtGol-Ensemble',
    [ValidateSet('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')]
    [string]$Day = 'Monday',
    [datetime]$At = '03:00',
    [switch]$Promote
)

$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
$uv = Get-Command uv -CommandType Application -ErrorAction Stop
$arguments = 'run --no-project --python 3.12 --with catboost --with scikit-learn python -m training.train_ensemble'
if ($Promote) {
    $arguments += ' --promote'
}

$action = New-ScheduledTaskAction -Execute $uv.Source -Argument $arguments -WorkingDirectory $repository
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $Day -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
$task = New-ScheduledTask -Action $action -Trigger $trigger -Settings $settings -Description 'Validación semanal del motor 1X2 experimental de NxtGol'
Register-ScheduledTask -TaskName $Name -InputObject $task
