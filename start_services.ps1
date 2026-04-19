# start_services.ps1
$projectPath = "C:\Users\Syed Izhar\AgentDevTeam"
$venvActivate = ".\\.venv\\Scripts\\Activate.ps1"

$services = @(
    @{Name="Planning"; Port=8000; Script="services\\planning_service.py"},
    @{Name="PSE"; Port=8005; Script="services\\pse_service.py"},
    @{Name="UI/UX"; Port=8006; Script="services\\uiux_service.py"},
    @{Name="QA"; Port=8007; Script="services\\qa_service.py"}
)

foreach ($service in $services) {
    $cmd = "cd '$projectPath'; $venvActivate; python $($service.Script)"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $cmd
    Write-Host "Started $($service.Name) on port $($service.Port)"
}

Write-Host "`nAll services started. Close each PowerShell window to stop."