param([string]$Name = 'NxtGol-Prospectiva-Adaptativa')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = (Resolve-Path (Join-Path $root '.venv\Scripts\pythonw.exe')).Path
$database = Join-Path $PSScriptRoot 'data\prospective_adaptive.db'
if (!(Test-Path -LiteralPath $database -PathType Leaf)) {
    throw 'Inicializa primero la reserva con python -m training.prospective --model RUTA'
}
if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) {
    throw "Ya existe la tarea $Name"
}
$action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root -Argument '-m training.prospective --capture --limit 24'
$triggers = foreach ($hour in @(2, 8, 14, 20)) {
    $trigger = New-ScheduledTaskTrigger -Daily -At (Get-Date -Hour $hour -Minute 15 -Second 0)
    $trigger.EndBoundary = (Get-Date).AddDays(90).ToString('s')
    $trigger
}
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 45)
$task = New-ScheduledTask -Action $action -Trigger $triggers -Settings $settings -Description 'NxtGol. Registra previas y verifica resultados durante 90 días, sin publicar ni cambiar modelos.'
Register-ScheduledTask -TaskName $Name -InputObject $task
