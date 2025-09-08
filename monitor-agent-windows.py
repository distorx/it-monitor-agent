#!/usr/bin/env python3
"""
Windows Monitoring Agent for IT Servers Monitor
Designed for Windows 10/11 systems
"""

import json
import time
import platform
import socket
import argparse
import logging
from datetime import datetime
from typing import Dict, Any
import sys
import os

# Windows-specific imports
try:
    import psutil
    import requests
    import wmi
    import pythoncom
except ImportError as e:
    print(f"Missing required module: {e}")
    print("Please install: pip install psutil requests wmi")
    sys.exit(1)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('monitor-agent.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class WindowsMonitorAgent:
    """Windows-specific monitoring agent"""
    
    def __init__(self, server_url: str, agent_id: str = None):
        self.server_url = server_url
        self.hostname = socket.gethostname()
        self.agent_id = agent_id or f"win-{self.hostname}"
        
        # Initialize WMI for Windows-specific metrics
        pythoncom.CoInitialize()
        self.wmi = wmi.WMI()
        
        logger.info(f"Windows Monitor Agent initialized for {self.hostname}")
        logger.info(f"Agent ID: {self.agent_id}")
        logger.info(f"Reporting to: {self.server_url}")
    
    def get_windows_info(self) -> Dict[str, Any]:
        """Get Windows-specific system information"""
        try:
            # Get OS information
            for os_info in self.wmi.Win32_OperatingSystem():
                windows_info = {
                    'os_name': os_info.Caption,
                    'os_version': os_info.Version,
                    'os_build': os_info.BuildNumber,
                    'os_architecture': os_info.OSArchitecture,
                    'registered_user': os_info.RegisteredUser,
                    'install_date': os_info.InstallDate,
                    'last_boot': os_info.LastBootUpTime,
                    'total_visible_memory': int(os_info.TotalVisibleMemorySize) * 1024,  # Convert to bytes
                    'free_physical_memory': int(os_info.FreePhysicalMemory) * 1024,
                }
                break
            
            # Get computer system info
            for cs_info in self.wmi.Win32_ComputerSystem():
                windows_info.update({
                    'manufacturer': cs_info.Manufacturer,
                    'model': cs_info.Model,
                    'system_type': cs_info.SystemType,
                    'domain': cs_info.Domain,
                    'workgroup': cs_info.Workgroup,
                })
                break
            
            # Get processor info
            cpu_info = []
            for proc in self.wmi.Win32_Processor():
                cpu_info.append({
                    'name': proc.Name,
                    'cores': proc.NumberOfCores,
                    'logical_processors': proc.NumberOfLogicalProcessors,
                    'max_clock_speed': proc.MaxClockSpeed,
                })
            windows_info['processors'] = cpu_info
            
            return windows_info
            
        except Exception as e:
            logger.error(f"Error getting Windows info: {e}")
            return {}
    
    def get_windows_services(self) -> list:
        """Get status of important Windows services"""
        important_services = [
            'Windows Update',
            'Windows Defender',
            'Windows Firewall',
            'Remote Desktop Services',
            'Print Spooler',
            'DNS Client',
            'DHCP Client',
        ]
        
        services = []
        try:
            for service in self.wmi.Win32_Service():
                if any(svc in service.DisplayName for svc in important_services if service.DisplayName):
                    services.append({
                        'name': service.Name,
                        'display_name': service.DisplayName,
                        'status': service.State,
                        'start_mode': service.StartMode,
                    })
        except Exception as e:
            logger.error(f"Error getting Windows services: {e}")
        
        return services
    
    def get_system_metrics(self) -> Dict[str, Any]:
        """Collect current system metrics with Windows-specific data"""
        # Standard metrics using psutil
        cpu_percent = psutil.cpu_percent(interval=1)
        cpu_count = psutil.cpu_count()
        cpu_freq = psutil.cpu_freq()
        
        memory = psutil.virtual_memory()
        swap = psutil.swap_memory()
        
        # Disk metrics
        disk_partitions = []
        for partition in psutil.disk_partitions():
            try:
                usage = psutil.disk_usage(partition.mountpoint)
                disk_partitions.append({
                    'device': partition.device,
                    'mountpoint': partition.mountpoint,
                    'fstype': partition.fstype,
                    'total': usage.total,
                    'used': usage.used,
                    'free': usage.free,
                    'percent': usage.percent
                })
            except PermissionError:
                continue
        
        # Network metrics
        net_io = psutil.net_io_counters()
        
        # Process metrics
        process_count = len(psutil.pids())
        
        # Get top processes by CPU and memory
        processes = []
        for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent']):
            try:
                pinfo = proc.info
                processes.append(pinfo)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        
        # Sort and get top 5 by CPU and memory
        top_cpu = sorted(processes, key=lambda x: x.get('cpu_percent', 0), reverse=True)[:5]
        top_mem = sorted(processes, key=lambda x: x.get('memory_percent', 0), reverse=True)[:5]
        
        # Windows-specific info
        windows_info = self.get_windows_info()
        windows_services = self.get_windows_services()
        
        return {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'hostname': self.hostname,
            'platform': {
                'system': 'Windows',
                'release': platform.release(),
                'version': platform.version(),
                'machine': platform.machine(),
                'processor': platform.processor(),
            },
            'windows': windows_info,
            'services': windows_services,
            'cpu': {
                'percent': cpu_percent,
                'count': cpu_count,
                'frequency': cpu_freq.current if cpu_freq else 0,
            },
            'memory': {
                'total': memory.total,
                'available': memory.available,
                'used': memory.used,
                'percent': memory.percent,
                'swap_total': swap.total,
                'swap_used': swap.used,
                'swap_percent': swap.percent,
            },
            'disk': disk_partitions,
            'network': {
                'bytes_sent': net_io.bytes_sent,
                'bytes_recv': net_io.bytes_recv,
                'packets_sent': net_io.packets_sent,
                'packets_recv': net_io.packets_recv,
            },
            'process': {
                'count': process_count,
                'top_cpu': top_cpu,
                'top_memory': top_mem,
            }
        }
    
    def determine_status(self, metrics: Dict[str, Any]) -> str:
        """Determine server health status based on metrics"""
        cpu = metrics['cpu']['percent']
        mem = metrics['memory']['percent']
        
        # Check disk usage (use C: drive for Windows)
        disk_critical = False
        for disk in metrics['disk']:
            if disk['device'] == 'C:\\' and disk['percent'] > 90:
                disk_critical = True
                break
        
        # Determine status
        if cpu > 90 or mem > 90 or disk_critical:
            return 'critical'
        elif cpu > 75 or mem > 75:
            return 'warning'
        else:
            return 'healthy'
    
    def format_for_dashboard(self, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Format metrics for the IT Servers Monitor dashboard"""
        # Calculate disk usage for C: drive
        disk_percent = 0
        for disk in metrics['disk']:
            if disk['device'] == 'C:\\':
                disk_percent = disk['percent']
                break
        
        # Determine environment
        env = 'prod'  # Windows desktops are typically production
        
        # Build tags
        tags = [
            'windows',
            metrics['platform']['release'],  # Windows version (10, 11)
            metrics['platform']['machine'],
        ]
        
        # Add Windows edition to tags
        if metrics.get('windows', {}).get('os_name'):
            if 'Pro' in metrics['windows']['os_name']:
                tags.append('pro')
            elif 'Home' in metrics['windows']['os_name']:
                tags.append('home')
            elif 'Enterprise' in metrics['windows']['os_name']:
                tags.append('enterprise')
        
        # Calculate memory in GB
        mem_used_gb = metrics['memory']['used'] / (1024 * 1024 * 1024)
        mem_total_gb = metrics['memory']['total'] / (1024 * 1024 * 1024)
        
        return {
            'id': self.agent_id,
            'name': self.hostname,
            'env': env,
            'status': self.determine_status(metrics),
            'cpu': round(metrics['cpu']['percent']),
            'mem': round(metrics['memory']['percent']),
            'memUsed': round(mem_used_gb, 2),
            'memTotal': round(mem_total_gb, 0),
            'disk': round(disk_percent),
            'lastCheck': metrics['timestamp'],
            'cpuTrend': [],  # Will be populated by dashboard
            'tags': tags,
            'raw_metrics': metrics,
        }
    
    def send_metrics(self, metrics: Dict[str, Any]) -> bool:
        """Send metrics to the monitoring server"""
        try:
            formatted_data = self.format_for_dashboard(metrics)
            
            response = requests.post(
                f"{self.server_url}/api/agent/report",
                json=formatted_data,
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            
            if response.status_code == 200:
                logger.info(f"Successfully sent metrics for {self.hostname}")
                return True
            else:
                logger.error(f"Failed to send metrics: {response.status_code} - {response.text}")
                return False
                
        except requests.exceptions.RequestException as e:
            logger.error(f"Error sending metrics: {e}")
            return False
    
    def run(self, interval: int = 60):
        """Run the monitoring agent"""
        logger.info(f"Starting Windows monitoring agent with {interval}s interval")
        
        while True:
            try:
                # Collect metrics
                metrics = self.get_system_metrics()
                
                # Send to server
                self.send_metrics(metrics)
                
                # Wait for next interval
                time.sleep(interval)
                
            except KeyboardInterrupt:
                logger.info("Monitoring agent stopped by user")
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
                time.sleep(interval)

def main():
    parser = argparse.ArgumentParser(description='Windows Monitoring Agent')
    parser.add_argument('--server', 
                        default=os.environ.get('MONITOR_SERVER_URL', 'http://localhost:8765'),
                        help='Monitoring server URL')
    parser.add_argument('--interval', 
                        type=int, 
                        default=int(os.environ.get('AGENT_POLL_INTERVAL', 60)),
                        help='Polling interval in seconds')
    parser.add_argument('--agent-id',
                        default=None,
                        help='Custom agent ID')
    
    args = parser.parse_args()
    
    # Create and run agent
    agent = WindowsMonitorAgent(
        server_url=args.server,
        agent_id=args.agent_id
    )
    
    try:
        agent.run(interval=args.interval)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()