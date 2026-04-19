#!/usr/bin/env bash
###############################################################################
# run_analysis.sh — Run the analysis against locally cloned repos
#
# Usage:
#   ./scripts/run_analysis.sh /path/to/repos/root
#
# Or with defaults (expects repos next to this project):
#   ./scripts/run_analysis.sh
###############################################################################
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
REPOS_ROOT="${1:-$PROJECT_DIR/../}"
OUTPUT_DIR="${PROJECT_DIR}/reports"

mkdir -p "$OUTPUT_DIR"

REPOS=(
  "$REPOS_ROOT/kr_autonomous_flight-master-2"
  "$REPOS_ROOT/kr_mav_control-master"
  "$REPOS_ROOT/msckf_vio-master"
  "$REPOS_ROOT/ublox-master"
)

echo "Running ROS1 → ROS2 Migration Analysis..."
echo "Repos root : $REPOS_ROOT"
echo "Output dir : $OUTPUT_DIR"
echo ""

python3 "$PROJECT_DIR/agent/ros1_analyzer.py" "${REPOS[@]}" --output-dir "$OUTPUT_DIR"

echo ""
echo "Reports generated in: $OUTPUT_DIR"
ls -lh "$OUTPUT_DIR"
