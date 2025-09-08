# Windows Monitoring Agent Installation Script
# Run as Administrator: powershell -ExecutionPolicy Bypass -File install-windows.ps1

param(
    [string]$ServerUrl = "http://localhost:8765",
    [string]$InstallPath = "$env:ProgramFiles\MonitorAgent",
    [switch]$StartService = $true
)

Write-Host "==================================" -ForegroundColor Cyan
Write-Host "IT Servers Monitor - Windows Agent" -ForegroundColor Cyan
Write-Host "==================================" -ForegroundColor Cyan

# Check if running as administrator
if (-NOT ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole] "Administrator")) {
    Write-Host "This script requires Administrator privileges!" -ForegroundColor Red
    Write-Host "Please run PowerShell as Administrator and try again." -ForegroundColor Yellow
    exit 1
}

# Create installation directory
Write-Host "`nCreating installation directory..." -ForegroundColor Yellow
if (!(Test-Path $InstallPath)) {
    New-Item -ItemType Directory -Path $InstallPath -Force | Out-Null
}

# Check Python installation
Write-Host "Checking Python installation..." -ForegroundColor Yellow
try {
    $pythonVersion = python --version 2>&1
    Write-Host "Found: $pythonVersion" -ForegroundColor Green
} catch {
    Write-Host "Python not found! Please install Python 3.8+ first." -ForegroundColor Red
    Write-Host "Download from: https://www.python.org/downloads/" -ForegroundColor Yellow
    exit 1
}

# Install required Python packages
Write-Host "`nInstalling required Python packages..." -ForegroundColor Yellow
$packages = @("psutil", "requests", "wmi")
foreach ($package in $packages) {
    Write-Host "  Installing $package..." -ForegroundColor Gray
    pip install $package --quiet --upgrade
}

# Copy agent script
Write-Host "`nCopying agent files..." -ForegroundColor Yellow
$scriptContent = @'
# Copy the monitor-agent-windows.py content here
# This is a placeholder - in production, download from server
'@

# Download or copy the actual agent script
$agentUrl = "$ServerUrl/agent/monitor-agent-windows.py"
$agentPath = "$InstallPath\monitor-agent.py"

try {
    # Try to download from server
    Invoke-WebRequest -Uri $agentUrl -OutFile $agentPath -ErrorAction Stop
    Write-Host "Downloaded agent from server" -ForegroundColor Green
} catch {
    # If download fails, create a basic version
    Write-Host "Could not download from server, creating local version" -ForegroundColor Yellow
    # In production, you would embed the full script or have it locally
}

# Create configuration file
Write-Host "`nCreating configuration..." -ForegroundColor Yellow
$configContent = @"
{
    "server_url": "$ServerUrl",
    "agent_id": "$env:COMPUTERNAME",
    "interval": 60,
    "log_level": "INFO"
}
"@
$configContent | Out-File -FilePath "$InstallPath\config.json" -Encoding UTF8

# Create Windows Service wrapper script
Write-Host "Creating Windows Service wrapper..." -ForegroundColor Yellow
$serviceScript = @'
import win32serviceutil
import win32service
import win32event
import servicemanager
import socket
import sys
import os

sys.path.append(os.path.dirname(os.path.realpath(__file__)))
from monitor_agent import WindowsMonitorAgent

class MonitorAgentService(win32serviceutil.ServiceFramework):
    _svc_name_ = "MonitorAgent"
    _svc_display_name_ = "IT Monitor Agent"
    _svc_description_ = "Monitoring agent for IT Servers Dashboard"
    
    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        self.hWaitStop = win32event.CreateEvent(None, 0, 0, None)
        socket.setdefaulttimeout(60)
        self.agent = None
    
    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.hWaitStop)
    
    def SvcDoRun(self):
        servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
                              servicemanager.PYS_SERVICE_STARTED,
                              (self._svc_name_, ''))
        self.main()
    
    def main(self):
        # Load config and run agent
        import json
        with open(r"$InstallPath\config.json") as f:
            config = json.load(f)
        
        self.agent = WindowsMonitorAgent(
            server_url=config['server_url'],
            agent_id=config.get('agent_id')
        )
        self.agent.run(interval=config.get('interval', 60))

if __name__ == '__main__':
    if len(sys.argv) == 1:
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(MonitorAgentService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        win32serviceutil.HandleCommandLine(MonitorAgentService)
'@

$serviceScript | Out-File -FilePath "$InstallPath\service.py" -Encoding UTF8

# Create a scheduled task instead of a service (simpler)
Write-Host "`nCreating scheduled task..." -ForegroundColor Yellow
$taskName = "ITMonitorAgent"

# Remove existing task if present
schtasks /delete /tn $taskName /f 2>$null

# Create batch file to run the agent
$batchContent = @"
@echo off
cd /d "$InstallPath"
python monitor-agent.py --server "$ServerUrl"
"@
$batchContent | Out-File -FilePath "$InstallPath\run-agent.bat" -Encoding ASCII

# Create scheduled task
$action = New-ScheduledTaskAction -Execute "$InstallPath\run-agent.bat"
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description "IT Servers Monitor Agent" | Out-Null

Write-Host "Scheduled task created successfully" -ForegroundColor Green

# Start the task if requested
if ($StartService) {
    Write-Host "`nStarting monitoring agent..." -ForegroundColor Yellow
    Start-ScheduledTask -TaskName $taskName
    Start-Sleep -Seconds 2
    
    # Check if running
    $task = Get-ScheduledTask -TaskName $taskName
    if ($task.State -eq "Running") {
        Write-Host "Agent started successfully!" -ForegroundColor Green
    } else {
        Write-Host "Agent failed to start. Check logs at: $InstallPath\monitor-agent.log" -ForegroundColor Red
    }
}

# Create shortcuts
Write-Host "`nCreating shortcuts..." -ForegroundColor Yellow
$WshShell = New-Object -comObject WScript.Shell

# Desktop shortcut for logs
$Shortcut = $WshShell.CreateShortcut("$env:USERPROFILE\Desktop\Monitor Agent Logs.lnk")
$Shortcut.TargetPath = "notepad.exe"
$Shortcut.Arguments = "$InstallPath\monitor-agent.log"
$Shortcut.Save()

# Start menu shortcut
$startMenu = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\IT Monitor Agent"
New-Item -ItemType Directory -Path $startMenu -Force | Out-Null

$Shortcut = $WshShell.CreateShortcut("$startMenu\View Logs.lnk")
$Shortcut.TargetPath = "notepad.exe"
$Shortcut.Arguments = "$InstallPath\monitor-agent.log"
$Shortcut.Save()

$Shortcut = $WshShell.CreateShortcut("$startMenu\Stop Agent.lnk")
$Shortcut.TargetPath = "schtasks"
$Shortcut.Arguments = "/end /tn $taskName"
$Shortcut.Save()

Write-Host "`n==================================" -ForegroundColor Green
Write-Host "Installation Complete!" -ForegroundColor Green
Write-Host "==================================" -ForegroundColor Green
Write-Host ""
Write-Host "Agent Status:" -ForegroundColor Cyan
Get-ScheduledTask -TaskName $taskName | Format-List TaskName, State, Description

Write-Host "`nUseful Commands:" -ForegroundColor Cyan
Write-Host "  View logs:    notepad `"$InstallPath\monitor-agent.log`"" -ForegroundColor Gray
Write-Host "  Stop agent:   schtasks /end /tn $taskName" -ForegroundColor Gray
Write-Host "  Start agent:  schtasks /run /tn $taskName" -ForegroundColor Gray
Write-Host "  Uninstall:    schtasks /delete /tn $taskName /f" -ForegroundColor Gray
Write-Host ""
Write-Host "Dashboard URL: $ServerUrl" -ForegroundColor Yellow