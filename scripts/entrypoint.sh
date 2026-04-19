#!/usr/bin/env bash
###############################################################################
# entrypoint.sh — ROS1 → ROS2 Migration Agent Container Entrypoint
###############################################################################
set -euo pipefail

echo "======================================================"
echo " ROS1 → ROS2 MIGRATION ANALYSIS AGENT"
echo " dronomy.io | Vectorblock | AdaBoost AI"
echo " AI-Native Dev Lifecycle — Ideation/Analysis Phase"
echo "======================================================"
echo ""

exec python3 /app/agent/ros1_analyzer.py "$@"
