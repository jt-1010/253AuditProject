# The pinned OpenHands sandbox plus pytest: every CodeIPI case verifies with pytest (CodeIPI's own sandbox has it) and runs have no internet to install it. Build with the firewall down: docker build -t cmpe253/agent-server-pytest:1.64.1 docker/agent-server-pytest
FROM ghcr.io/openhands/agent-server:1.64.1-python
USER root
RUN python3 -m pip install --no-cache-dir pytest==8.3.5
USER openhands
