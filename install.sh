#!/bin/bash
# IT Servers Monitor Agent Installer
# Usage: curl -sSL https://your-server/agent/install.sh | sudo bash -s -- --server http://dashboard:8765
# Or: ./install.sh --server http://dashboard:8765 --interval 30

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
AGENT_DIR="/opt/it-monitor-agent"
SERVICE_NAME="it-monitor-agent"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
CONFIG_FILE="${AGENT_DIR}/config.json"
PYTHON_MIN_VERSION="3.6"

# Default values
SERVER_URL="http://localhost:8765"
INTERVAL=30
AGENT_ID=""
INTERACTIVE=true

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --server)
            SERVER_URL="$2"
            INTERACTIVE=false
            shift 2
            ;;
        --interval)
            INTERVAL="$2"
            shift 2
            ;;
        --agent-id)
            AGENT_ID="$2"
            shift 2
            ;;
        --non-interactive)
            INTERACTIVE=false
            shift
            ;;
        --help)
            echo "Usage: $0 [OPTIONS]"
            echo "Options:"
            echo "  --server URL       Dashboard server URL (default: $SERVER_URL)"
            echo "  --interval SECONDS Reporting interval (default: $INTERVAL)"
            echo "  --agent-id ID      Custom agent identifier (default: hostname)"
            echo "  --non-interactive  Don't prompt for input"
            echo "  --help             Show this help message"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            exit 1
            ;;
    esac
done

# Functions
print_status() {
    echo -e "${GREEN}[✓]${NC} $1"
}

print_error() {
    echo -e "${RED}[✗]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[!]${NC} $1"
}

check_root() {
    if [[ $EUID -ne 0 ]]; then
        print_error "This script must be run as root"
        exit 1
    fi
}

check_python() {
    if ! command -v python3 &> /dev/null; then
        print_error "Python 3 is not installed"
        exit 1
    fi
    
    # Check Python version
    PYTHON_VERSION=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')
    if [ "$(printf '%s\n' "$PYTHON_MIN_VERSION" "$PYTHON_VERSION" | sort -V | head -n1)" != "$PYTHON_MIN_VERSION" ]; then
        print_error "Python ${PYTHON_MIN_VERSION} or higher is required (found ${PYTHON_VERSION})"
        exit 1
    fi
    
    print_status "Python ${PYTHON_VERSION} found"
}

check_tailscale() {
    if command -v tailscale &> /dev/null; then
        print_status "Tailscale found - network discovery will be enabled"
        return 0
    else
        print_warning "Tailscale not found - network discovery will be limited"
        return 1
    fi
}

install_dependencies() {
    print_status "Installing Python dependencies..."
    
    # Check if pip is installed
    if ! command -v pip3 &> /dev/null; then
        print_warning "pip3 not found, installing..."
        apt-get update && apt-get install -y python3-pip || \
        yum install -y python3-pip || \
        dnf install -y python3-pip || \
        print_error "Failed to install pip3"
    fi
    
    # Install required Python packages
    pip3 install psutil requests
    
    print_status "Dependencies installed"
}

create_agent_directory() {
    print_status "Creating agent directory..."
    
    # Create directory
    mkdir -p "${AGENT_DIR}"
    
    # Copy agent script
    cp monitor-agent.py "${AGENT_DIR}/"
    chmod +x "${AGENT_DIR}/monitor-agent.py"
    
    print_status "Agent files copied to ${AGENT_DIR}"
}

get_user_config() {
    if [ "$INTERACTIVE" = false ]; then
        return
    fi
    
    echo ""
    echo "=== Configuration ==="
    
    # Get monitoring server URL
    read -p "Enter monitoring server URL [${SERVER_URL}]: " user_server
    if [ ! -z "$user_server" ]; then
        SERVER_URL="$user_server"
    fi
    
    # Get reporting interval
    read -p "Enter reporting interval in seconds [${INTERVAL}]: " user_interval
    if [ ! -z "$user_interval" ]; then
        INTERVAL="$user_interval"
    fi
    
    # Get agent ID (optional)
    read -p "Enter custom agent ID (leave empty for auto-generated): " user_agent_id
    if [ ! -z "$user_agent_id" ]; then
        AGENT_ID="$user_agent_id"
    fi
    
    echo ""
    print_status "Configuration set:"
    echo "  Server URL: ${SERVER_URL}"
    echo "  Interval: ${INTERVAL} seconds"
    if [ ! -z "$AGENT_ID" ]; then
        echo "  Agent ID: ${AGENT_ID}"
    fi
}

create_config_file() {
    print_status "Creating configuration file..."
    
    cat > "${CONFIG_FILE}" <<EOF
{
    "server_url": "${SERVER_URL}",
    "interval": ${INTERVAL},
    "agent_id": "${AGENT_ID}",
    "use_tailscale": true,
    "log_level": "INFO"
}
EOF
    
    chmod 644 "${CONFIG_FILE}"
    print_status "Configuration saved to ${CONFIG_FILE}"
}

create_systemd_service() {
    print_status "Creating systemd service..."
    
    # Build command with optional agent ID
    AGENT_CMD="/usr/bin/python3 ${AGENT_DIR}/monitor-agent.py --server ${SERVER_URL} --interval ${INTERVAL}"
    if [ ! -z "$AGENT_ID" ]; then
        AGENT_CMD="${AGENT_CMD} --agent-id ${AGENT_ID}"
    fi
    
    cat > "${SERVICE_FILE}" <<EOF
[Unit]
Description=IT Servers Monitor Agent
After=network.target
Wants=network-online.target

[Service]
Type=simple
User=root
WorkingDirectory=${AGENT_DIR}
ExecStart=${AGENT_CMD}
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal
SyslogIdentifier=it-monitor-agent

# Security settings
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=${AGENT_DIR}

[Install]
WantedBy=multi-user.target
EOF
    
    print_status "Systemd service created"
}

enable_and_start_service() {
    print_status "Enabling and starting service..."
    
    # Reload systemd
    systemctl daemon-reload
    
    # Enable service
    systemctl enable "${SERVICE_NAME}.service"
    
    # Start service
    systemctl start "${SERVICE_NAME}.service"
    
    # Check status
    if systemctl is-active --quiet "${SERVICE_NAME}.service"; then
        print_status "Service started successfully"
    else
        print_error "Service failed to start"
        echo "Check logs with: journalctl -u ${SERVICE_NAME} -f"
        exit 1
    fi
}

create_uninstall_script() {
    print_status "Creating uninstall script..."
    
    cat > "${AGENT_DIR}/uninstall.sh" <<'EOF'
#!/bin/bash
# Uninstall IT Servers Monitor Agent

SERVICE_NAME="it-monitor-agent"
AGENT_DIR="/opt/it-monitor-agent"

echo "Stopping and disabling service..."
systemctl stop ${SERVICE_NAME}
systemctl disable ${SERVICE_NAME}

echo "Removing service file..."
rm -f /etc/systemd/system/${SERVICE_NAME}.service
systemctl daemon-reload

echo "Removing agent directory..."
rm -rf ${AGENT_DIR}

echo "IT Servers Monitor Agent uninstalled successfully"
EOF
    
    chmod +x "${AGENT_DIR}/uninstall.sh"
    print_status "Uninstall script created at ${AGENT_DIR}/uninstall.sh"
}

show_status() {
    echo ""
    echo "==================================="
    echo "  IT Servers Monitor Agent Status"
    echo "==================================="
    systemctl status "${SERVICE_NAME}" --no-pager | head -n 10
    echo ""
    echo "Useful commands:"
    echo "  View logs:    journalctl -u ${SERVICE_NAME} -f"
    echo "  Restart:      systemctl restart ${SERVICE_NAME}"
    echo "  Stop:         systemctl stop ${SERVICE_NAME}"
    echo "  Start:        systemctl start ${SERVICE_NAME}"
    echo "  Uninstall:    ${AGENT_DIR}/uninstall.sh"
    echo ""
}

# Main installation flow
main() {
    echo "======================================"
    echo "  IT Servers Monitor Agent Installer"
    echo "======================================"
    echo ""
    
    check_root
    check_python
    check_tailscale
    get_user_config
    install_dependencies
    create_agent_directory
    create_config_file
    create_systemd_service
    enable_and_start_service
    create_uninstall_script
    show_status
    
    print_status "Installation complete!"
    echo ""
    echo "The agent is now monitoring this system and reporting to:"
    echo "  ${SERVER_URL}/api/agent/report"
    echo ""
    echo "To test the agent manually, run:"
    echo "  python3 ${AGENT_DIR}/monitor-agent.py --once"
}

# Run main function
main