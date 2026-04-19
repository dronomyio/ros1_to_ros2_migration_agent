# Codex Migration Agent

Reads `annotations.json` (approved human review), applies Codex patches to all 4 repos
in correct build sequence, runs `colcon build`, and loops to fix errors automatically.

## Architecture

```
annotations.json (status: done)
        ↓
4 Migration Agents (one per repo, run in parallel within each phase)
        ↓
colcon build per package
        ↓
Error parser → structured BuildError list
        ↓
Codex fix loop (up to MAX_ITERATIONS per package)
        ↓
codex_migration_report.md  ← human evaluation
```

## Build phases (dependency order)

| Phase | Packages | Why first |
|-------|----------|-----------|
| 0 | ublox_msgs, kr_mav_msgs, kr_tracker_msgs | Message packages — everything depends on these |
| 1 | ublox_gps, msckf_vio | Drivers and estimation |
| 2 | kr_serial_interface, kr_mavros_interface | Hardware bridges |
| 3 | kr_mav_controllers, kr_trackers | Control stack |
| 4 | kr_mav_manager | Manager layer |
| 5 | action_planner, action_trackers, fla_ukf | Application layer |
| 6 | state_machine | BLOCKED — SMACH→BT decision required |

## Usage

### Run the full migration pipeline

```bash
cd ros1_to_ros2_agent

# Prerequisites:
# 1. Complete human review in UI at http://localhost:3009
# 2. reports/annotations.json exists with approved findings
# 3. Source repos extracted in Docker repos_vol

OPENAI_API_KEY=sk-... docker compose --profile codex up codex_agent
```

### Dry run (see what would change, no files written)

```bash
DRY_RUN=true OPENAI_API_KEY=sk-... docker compose --profile codex up codex_agent
```

### Single package

```bash
docker compose --profile codex run codex_agent \
  python3 main.py --package kr_mav_msgs
```

### Single phase

```bash
docker compose --profile codex run codex_agent \
  python3 main.py --phase 0
```

### List all packages

```bash
docker compose --profile codex run codex_agent python3 main.py --list
```

## Output

After running, check `reports/`:

```
reports/
├── codex_migration_report.md    ← human evaluation document
├── codex_run_20260416_103000.json  ← machine-readable results
└── annotations.json             ← updated with "applied" status
```

## Stopping conditions per package

The loop stops when ANY of these are true:
1. **Clean** — `colcon build` passes with 0 errors
2. **No improvement** — error reduction < 30% in last iteration
3. **Max iterations** — default 5 iterations

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | required | OpenAI API key |
| `CODEX_MODEL` | `gpt-4o` | Model to use (`o4-mini` is faster/cheaper) |
| `MAX_ITERATIONS` | `5` | Max fix iterations per package |
| `ERROR_REDUCTION_THRESHOLD` | `0.3` | Minimum 30% error reduction to continue |
| `DRY_RUN` | `false` | If true, show patches without writing |
| `ROS_DISTRO` | `humble` | ROS2 distribution |
