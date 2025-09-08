# IT Monitor Agent Docker Image
# Multi-stage build for minimal final image

# Build stage
FROM python:3.9-slim as builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
RUN pip install --user --no-cache-dir psutil requests

# Runtime stage
FROM python:3.9-slim

# Labels
LABEL maintainer="IT Monitor Team"
LABEL description="Lightweight monitoring agent for IT Servers Monitor"
LABEL version="1.0.0"

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    net-tools \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Copy Python dependencies from builder
COPY --from=builder /root/.local /root/.local

# Create agent directory
WORKDIR /opt/it-monitor-agent

# Copy agent files
COPY monitor-agent.py ./
COPY requirements.txt ./
COPY config.example.json ./config.json 2>/dev/null || :

# Make Python packages available
ENV PATH=/root/.local/bin:$PATH

# Environment variables with defaults
ENV IT_MONITOR_SERVER="http://dashboard:8765" \
    IT_MONITOR_INTERVAL="30" \
    IT_MONITOR_USE_TAILSCALE="false" \
    IT_MONITOR_DEBUG="false"

# Health check
HEALTHCHECK --interval=60s --timeout=10s --start-period=30s --retries=3 \
    CMD python3 monitor-agent.py --server ${IT_MONITOR_SERVER} --once || exit 1

# Run the agent
CMD ["sh", "-c", "python3 monitor-agent.py --server ${IT_MONITOR_SERVER} --interval ${IT_MONITOR_INTERVAL}"]