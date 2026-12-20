param([string]$Name = 'NxtGol-Contexto-Prepartido')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = (Resolve-Path (Join-Path $root '.venv\Scripts\pythonw.exe')).Path
$database = Join-Path $PSScriptRoot 'data\prospective_adaptive.db'
if (!(Test-Path -LiteralPath $database -PathType Leaf)) {
    throw 'Inicializa la reserva antes de configurar el contexto.'
}
if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) {
    throw "Ya existe la tarea $Name"
}
$action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root -Argument '-m training.prospective --late-context --limit 24'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 20) -RepetitionDuration (New-TimeSpan -Days 90)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 18)
$task = New-ScheduledTask -Action $action -Trigger $trigger -Settings $settings -Description 'NxtGol. Guarda contexto agregado solo para previas próximas, sin cambiar pronósticos.'
Register-ScheduledTask -TaskName $Name -InputObject $task
