# Server Starting Script
# This script starts all development servers in the correct sequence

Write-Host "Starting development servers..." -ForegroundColor Green
Write-Host ""

# Get the script directory (parent of this script)
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$AgentStarterPythonDir = Join-Path $ScriptDir "agent-starter-python"
$AgentsPlaygroundDir = Join-Path $ScriptDir "agents-playground"
$SupervisorUiDir = Join-Path $ScriptDir "supervisor-ui"

# Step 1: Download files from agent-starter-python
Write-Host "[1/5] Downloading files..." -ForegroundColor Yellow
Set-Location $AgentStarterPythonDir
$downloadResult = & uv run python src/agent.py download-files
if ($LASTEXITCODE -ne 0) {
    Write-Host "Error: Download files failed with exit code $LASTEXITCODE" -ForegroundColor Red
    exit 1
}
Write-Host "Download files completed successfully!" -ForegroundColor Green
Write-Host ""

# Step 2: Start agent dev server (in a new window)
Write-Host "[2/5] Starting agent dev server..." -ForegroundColor Yellow
$agentCommand = "cd `"$AgentStarterPythonDir`"; Write-Host 'Agent Dev Server' -ForegroundColor Cyan; uv run python src/agent.py dev"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $agentCommand

# Step 3: Start FastAPI server (in a new window)
Write-Host "[3/5] Starting FastAPI server..." -ForegroundColor Yellow
$fastapiCommand = "cd `"$AgentStarterPythonDir`"; Write-Host 'FastAPI Server' -ForegroundColor Cyan; uv run python src/api.py"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $fastapiCommand

# Step 4: Start agents-playground dev server (in a new window)
Write-Host "[4/5] Starting agents-playground dev server..." -ForegroundColor Yellow
$playgroundCommand = "cd `"$AgentsPlaygroundDir`"; Write-Host 'Agents Playground Dev Server' -ForegroundColor Cyan; npm run dev"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $playgroundCommand

# Step 5: Start supervisor-ui dev server (in a new window)
Write-Host "[5/5] Starting supervisor-ui dev server..." -ForegroundColor Yellow
$supervisorCommand = "cd `"$SupervisorUiDir`"; Write-Host 'Supervisor UI Dev Server' -ForegroundColor Cyan; npm run dev"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $supervisorCommand

Write-Host ""
Write-Host "All servers starting in separate windows!" -ForegroundColor Green
Write-Host "Check the PowerShell windows that opened to see the server outputs." -ForegroundColor Cyan
Write-Host ""
Write-Host "Press any key to exit this script (servers will continue running)..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")

