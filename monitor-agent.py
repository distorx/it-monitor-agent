#!/usr/bin/env python3
"""
Lightweight monitoring agent for IT Servers Monitor
Collects system metrics and reports to central dashboard
"""

import json
import time
import psutil
import platform
import socket
import subprocess
import requests
import argparse
import logging
import os
import sys
from datetime import datetime
from typing import Dict, List, Optional, Any

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class MonitorAgent:
    """Lightweight monitoring agent for system metrics collection"""
    
    def __init__(self, server_url: str, agent_id: Optional[str] = None, 
                 interval: int = 30, use_tailscale: bool = True):
        """
        Initialize the monitoring agent
        
        Args:
            server_url: URL of the monitoring server API
            agent_id: Unique identifier for this agent (auto-generated if not provided)
            interval: Reporting interval in seconds
            use_tailscale: Whether to gather Tailscale network info
        """
        # If localhost is specified and Tailscale is available, use Tailscale IP
        if 'localhost' in server_url or '127.0.0.1' in server_url:
            tailscale_ip = self._get_local_tailscale_ip()
            if tailscale_ip:
                # Replace localhost with Tailscale IP
                server_url = server_url.replace('localhost', tailscale_ip)
                server_url = server_url.replace('127.0.0.1', tailscale_ip)
                logger.info(f"Using Tailscale IP for API connection: {server_url}")
        
        self.server_url = server_url.rstrip('/')
        self.agent_id = agent_id or self._generate_agent_id()
        self.interval = interval
        self.use_tailscale = use_tailscale
        self.hostname = socket.gethostname()
        self.platform_info = self._get_platform_info()
        self.tailscale_info = {}
        
    def _get_local_tailscale_ip(self) -> Optional[str]:
        """Get the local machine's Tailscale IP address"""
        try:
            result = subprocess.run(
                ['tailscale', 'ip', '-4'],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                ip = result.stdout.strip()
                if ip:
                    return ip
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        return None
    
    def _generate_agent_id(self) -> str:
        """Generate a unique agent ID based on hostname and MAC address"""
        hostname = socket.gethostname()
        # Get MAC address of first network interface
        for interface in psutil.net_if_addrs():
            for addr in psutil.net_if_addrs()[interface]:
                if addr.family == psutil.AF_LINK:
                    mac = addr.address.replace(':', '').lower()
                    return f"{hostname}-{mac[:8]}"
        return f"{hostname}-{os.getpid()}"
    
    def _get_platform_info(self) -> Dict[str, str]:
        """Gather platform information"""
        return {
            'system': platform.system(),
            'node': platform.node(),
            'release': platform.release(),
            'version': platform.version(),
            'machine': platform.machine(),
            'processor': platform.processor(),
            'python_version': platform.python_version(),
        }
    
    def get_tailscale_status(self) -> Dict[str, Any]:
        """Get Tailscale network status and peer information"""
        if not self.use_tailscale:
            return {}
        
        try:
            # Get Tailscale status
            result = subprocess.run(
                ['tailscale', 'status', '--json'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0:
                status = json.loads(result.stdout)
                
                # Extract relevant information
                self.tailscale_info = {
                    'self': {
                        'id': status.get('Self', {}).get('ID'),
                        'name': status.get('Self', {}).get('DNSName', '').split('.')[0],
                        'ip': status.get('Self', {}).get('TailscaleIPs', [None])[0],
                        'online': status.get('Self', {}).get('Online', False),
                    },
                    'peers': []
                }
                
                # Get peer information
                for peer_id, peer_info in status.get('Peer', {}).items():
                    peer_data = {
                        'id': peer_id,
                        'name': peer_info.get('DNSName', '').split('.')[0],
                        'ip': peer_info.get('TailscaleIPs', [None])[0],
                        'online': peer_info.get('Online', False),
                        'last_seen': peer_info.get('LastSeen'),
                        'os': peer_info.get('OS', 'unknown'),
                    }
                    self.tailscale_info['peers'].append(peer_data)
                
                logger.info(f"Found {len(self.tailscale_info['peers'])} Tailscale peers")
                return self.tailscale_info
                
        except FileNotFoundError:
            logger.warning("Tailscale not found on this system")
        except subprocess.TimeoutExpired:
            logger.warning("Tailscale status command timed out")
        except Exception as e:
            logger.error(f"Error getting Tailscale status: {e}")
        
        return {}
    
    def get_system_metrics(self) -> Dict[str, Any]:
        """Collect current system metrics"""
        # CPU metrics
        cpu_percent = psutil.cpu_percent(interval=1)
        cpu_count = psutil.cpu_count()
        cpu_freq = psutil.cpu_freq()
        
        # Memory metrics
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
        net_connections = len(psutil.net_connections())
        
        # Process metrics
        process_count = len(psutil.pids())
        
        # System uptime
        boot_time = datetime.fromtimestamp(psutil.boot_time())
        uptime_seconds = (datetime.now() - boot_time).total_seconds()
        
        # Load average (Unix-like systems only)
        load_avg = getattr(os, 'getloadavg', lambda: [0, 0, 0])()
        
        # Temperature sensors (if available)
        temps = {}
        try:
            if hasattr(psutil, 'sensors_temperatures'):
                sensors = psutil.sensors_temperatures()
                for name, entries in sensors.items():
                    temps[name] = [{'label': e.label, 'current': e.current} for e in entries]
        except Exception:
            pass
        
        return {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'agent_id': self.agent_id,
            'hostname': self.hostname,
            'platform': self.platform_info,
            'cpu': {
                'percent': cpu_percent,
                'count': cpu_count,
                'frequency': {
                    'current': cpu_freq.current if cpu_freq else 0,
                    'min': cpu_freq.min if cpu_freq else 0,
                    'max': cpu_freq.max if cpu_freq else 0,
                },
                'load_average': {
                    '1min': load_avg[0],
                    '5min': load_avg[1],
                    '15min': load_avg[2],
                }
            },
            'memory': {
                'total': memory.total,
                'available': memory.available,
                'percent': memory.percent,
                'used': memory.used,
                'free': memory.free,
                'swap': {
                    'total': swap.total,
                    'used': swap.used,
                    'free': swap.free,
                    'percent': swap.percent,
                }
            },
            'disk': disk_partitions,
            'network': {
                'bytes_sent': net_io.bytes_sent,
                'bytes_recv': net_io.bytes_recv,
                'packets_sent': net_io.packets_sent,
                'packets_recv': net_io.packets_recv,
                'connections': net_connections,
            },
            'system': {
                'boot_time': boot_time.isoformat(),
                'uptime_seconds': uptime_seconds,
                'process_count': process_count,
            },
            'temperatures': temps,
            'tailscale': self.tailscale_info,
        }
    
    def determine_status(self, metrics: Dict[str, Any]) -> str:
        """Determine overall system status based on metrics"""
        cpu_percent = metrics['cpu']['percent']
        mem_percent = metrics['memory']['percent']
        
        # Check disk usage - ignore snap mounts and other special filesystems
        max_disk_percent = 0
        for disk in metrics.get('disk', []):
            # Skip snap mounts and other special filesystems
            if '/snap/' in disk.get('mountpoint', '') or disk.get('mountpoint', '').startswith('/var/snap/'):
                continue
            # Only consider real partitions
            if disk.get('mountpoint', '') in ['/', '/home', '/var', '/opt', '/usr', '/tmp'] or \
               disk.get('mountpoint', '').startswith('/mnt/') or \
               disk.get('mountpoint', '').startswith('/media/'):
                if disk['percent'] > max_disk_percent:
                    max_disk_percent = disk['percent']
        
        # If no real partitions found, use root
        if max_disk_percent == 0:
            root_disk = next((d for d in metrics.get('disk', []) if d.get('mountpoint') == '/'), None)
            if root_disk:
                max_disk_percent = root_disk['percent']
        
        # Determine status based on thresholds
        if cpu_percent > 90 or mem_percent > 95 or max_disk_percent > 95:
            return 'critical'
        elif cpu_percent > 75 or mem_percent > 80 or max_disk_percent > 85:
            return 'warning'
        else:
            return 'healthy'
    
    def format_for_dashboard(self, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Format metrics for the IT Servers Monitor dashboard"""
        # Calculate disk usage - use max of all partitions or root partition
        disk_percent = 0
        if metrics['disk']:
            # Try to find root partition first
            root_disk = next((d for d in metrics['disk'] if d['mountpoint'] == '/'), None)
            if root_disk:
                disk_percent = root_disk['percent']
            else:
                # If no root, use the maximum disk usage
                disk_percent = max(d['percent'] for d in metrics['disk'])
        
        # Determine environment based on hostname or config
        env = 'prod'  # Default, could be configured
        if 'dev' in self.hostname.lower():
            env = 'dev'
        elif 'staging' in self.hostname.lower() or 'stg' in self.hostname.lower():
            env = 'staging'
        
        # Build tags
        tags = [
            metrics['platform']['system'].lower(),
            metrics['platform']['machine'],
        ]
        
        if self.tailscale_info.get('self', {}).get('online'):
            tags.append('tailscale')
        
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
            'cpuTrend': [],  # Will be populated by dashboard history
            'tags': tags,
            'raw_metrics': metrics,  # Include full metrics for detailed view
        }
    
    def send_metrics(self, metrics: Dict[str, Any]) -> bool:
        """Send metrics to the monitoring server"""
        try:
            formatted_data = self.format_for_dashboard(metrics)
            
            # Send to API endpoint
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
    
    def discover_tailscale_peers(self) -> List[Dict[str, Any]]:
        """Discover and format Tailscale peers for monitoring"""
        peers = []
        
        if not self.tailscale_info.get('peers'):
            self.get_tailscale_status()
        
        for peer in self.tailscale_info.get('peers', []):
            if peer['online']:
                # Format peer as a monitored device
                peer_data = {
                    'id': f"ts-{peer['name']}",
                    'name': peer['name'],
                    'env': 'prod',  # Default, could be inferred
                    'status': 'healthy' if peer['online'] else 'unknown',
                    'cpu': 0,  # Unknown without agent
                    'mem': 0,  # Unknown without agent
                    'disk': 0,  # Unknown without agent
                    'lastCheck': datetime.utcnow().isoformat() + 'Z',
                    'cpuTrend': [],
                    'tags': ['tailscale', peer['os'], 'peer'],
                    'tailscale_ip': peer['ip'],
                }
                peers.append(peer_data)
        
        return peers
    
    def run_once(self) -> bool:
        """Run a single collection and reporting cycle"""
        try:
            # Collect metrics
            metrics = self.get_system_metrics()
            
            # Get Tailscale status if enabled
            if self.use_tailscale:
                self.get_tailscale_status()
            
            # Send metrics
            success = self.send_metrics(metrics)
            
            # Also send discovered Tailscale peers
            if self.use_tailscale and self.tailscale_info.get('peers'):
                peers = self.discover_tailscale_peers()
                for peer in peers:
                    try:
                        requests.post(
                            f"{self.server_url}/api/agent/report",
                            json=peer,
                            headers={'Content-Type': 'application/json'},
                            timeout=10
                        )
                    except Exception as e:
                        logger.error(f"Failed to report peer {peer['name']}: {e}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error in monitoring cycle: {e}")
            return False
    
    def run(self):
        """Run the monitoring agent continuously"""
        logger.info(f"Starting monitoring agent for {self.hostname}")
        logger.info(f"Reporting to: {self.server_url}")
        logger.info(f"Agent ID: {self.agent_id}")
        logger.info(f"Interval: {self.interval} seconds")
        
        while True:
            try:
                self.run_once()
                time.sleep(self.interval)
                
            except KeyboardInterrupt:
                logger.info("Monitoring agent stopped by user")
                break
            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                time.sleep(self.interval)


def main():
    """Main entry point for the monitoring agent"""
    parser = argparse.ArgumentParser(description='IT Servers Monitor Agent')
    parser.add_argument(
        '--server',
        default='http://localhost:8765',
        help='Monitoring server URL (default: http://localhost:8765)'
    )
    parser.add_argument(
        '--interval',
        type=int,
        default=30,
        help='Reporting interval in seconds (default: 30)'
    )
    parser.add_argument(
        '--agent-id',
        help='Unique agent ID (auto-generated if not provided)'
    )
    parser.add_argument(
        '--no-tailscale',
        action='store_true',
        help='Disable Tailscale integration'
    )
    parser.add_argument(
        '--once',
        action='store_true',
        help='Run once and exit'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug logging'
    )
    
    args = parser.parse_args()
    
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Create and run agent
    agent = MonitorAgent(
        server_url=args.server,
        agent_id=args.agent_id,
        interval=args.interval,
        use_tailscale=not args.no_tailscale
    )
    
    if args.once:
        success = agent.run_once()
        sys.exit(0 if success else 1)
    else:
        agent.run()


if __name__ == '__main__':
    main()