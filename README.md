# IT Servers Monitor - Lightweight Agent

A lightweight Python agent that monitors system metrics and reports to the IT Servers Monitor dashboard.

## Features

- **Real-time System Monitoring**
  - CPU usage and load averages
  - Memory and swap usage
  - Disk usage per partition
  - Network I/O statistics
  - System uptime and process count
  - Temperature sensors (if available)

- **Tailscale Integration**
  - Automatic discovery of Tailscale peers
  - Network topology visualization
  - Peer online/offline status tracking

- **Lightweight & Efficient**
  - Minimal resource usage (~10-20MB RAM)
  - Python 3.6+ compatible
  - No heavy dependencies

## Quick Start

### Manual Installation

1. **Install dependencies:**
```bash
pip3 install psutil requests
```

2. **Run the agent:**
```bash
# Run once to test
python3 monitor-agent.py --server http://your-dashboard:8765 --once

# Run continuously (reports every 30 seconds)
python3 monitor-agent.py --server http://your-dashboard:8765
```

### Automatic Installation (Linux with systemd)

1. **Run the installer as root:**
```bash
sudo ./install.sh
```

2. **Follow the prompts:**
   - Enter your dashboard server URL
   - Set the reporting interval
   - Optionally set a custom agent ID

The installer will:
- Install Python dependencies
- Create a systemd service
- Start monitoring automatically
- Enable auto-start on boot

## Command Line Options

```bash
python3 monitor-agent.py [OPTIONS]

Options:
  --server URL       Monitoring server URL (default: http://localhost:8765)
  --interval SECONDS Reporting interval in seconds (default: 30)
  --agent-id ID      Custom agent ID (auto-generated if not provided)
  --no-tailscale     Disable Tailscale integration
  --once             Run once and exit
  --debug            Enable debug logging
```

## Agent ID

The agent automatically generates a unique ID based on:
- Hostname
- MAC address of the primary network interface

You can override this with a custom ID using `--agent-id`.

## Tailscale Integration

If Tailscale is installed, the agent will:
1. Discover all Tailscale peers on the network
2. Report their online/offline status
3. Include network topology information
4. Tag devices with "tailscale" for easy filtering

To disable Tailscale integration, use `--no-tailscale`.

## Data Collected

The agent collects and reports:

```json
{
  "id": "hostname-abc12345",
  "name": "web-server-01",
  "env": "prod",
  "status": "healthy|warning|critical",
  "cpu": 45,
  "mem": 62,
  "disk": 71,
  "lastCheck": "2025-01-06T10:00:00Z",
  "tags": ["linux", "x86_64", "tailscale"],
  "raw_metrics": {
    "cpu": { "percent": 45, "load_average": {...} },
    "memory": { "total": ..., "percent": 62 },
    "disk": [ ... ],
    "network": { "bytes_sent": ..., "connections": ... },
    "system": { "uptime_seconds": ..., "process_count": ... },
    "tailscale": { "peers": [...] }
  }
}
```

## Status Determination

The agent automatically determines system status:
- **healthy**: CPU < 75%, Memory < 80%, Disk < 85%
- **warning**: CPU 75-90%, Memory 80-95%, Disk 85-95%
- **critical**: CPU > 90%, Memory > 95%, Disk > 95%

## System Service Management

After installation as a service:

```bash
# View logs
journalctl -u it-monitor-agent -f

# Restart the agent
sudo systemctl restart it-monitor-agent

# Stop the agent
sudo systemctl stop it-monitor-agent

# Start the agent
sudo systemctl start it-monitor-agent

# Check status
sudo systemctl status it-monitor-agent

# Uninstall
sudo /opt/it-monitor-agent/uninstall.sh
```

## Environment Detection

The agent tries to detect the environment based on hostname:
- Contains "dev" → Development
- Contains "staging" or "stg" → Staging
- Default → Production

## Manual Testing

Test the agent without installation:

```bash
# Test data collection
python3 monitor-agent.py --server http://localhost:8765 --once --debug

# Test Tailscale discovery
python3 monitor-agent.py --server http://localhost:8765 --once --debug | grep tailscale
```

## Troubleshooting

### Agent not reporting
1. Check network connectivity to the dashboard server
2. Verify the server URL is correct
3. Check agent logs: `journalctl -u it-monitor-agent -f`

### High resource usage
- Increase the reporting interval (e.g., `--interval 60`)
- Check for disk I/O issues that might slow down metric collection

### Tailscale peers not showing
1. Ensure Tailscale is installed and running
2. Check Tailscale status: `tailscale status`
3. Verify the agent has permission to run Tailscale commands

### Permission errors
- The agent needs to run as root or with sudo for full system metrics
- For non-root operation, some metrics may be unavailable

## Security Considerations

- The agent only sends data, it doesn't accept commands
- Communication is over HTTP by default (use HTTPS in production)
- No authentication is required by default (add nginx/auth proxy in production)
- The agent doesn't store any data locally

## Docker Support

Run the agent in a Docker container:

```dockerfile
FROM python:3.9-slim
RUN pip install psutil requests
COPY monitor-agent.py /app/
WORKDIR /app
CMD ["python", "monitor-agent.py", "--server", "http://dashboard:8765"]
```

## Contributing

The agent is designed to be simple and extensible. To add new metrics:

1. Add collection logic to `get_system_metrics()`
2. Update `format_for_dashboard()` if needed
3. Adjust status determination in `determine_status()`

## License

MIT License - See parent project for details