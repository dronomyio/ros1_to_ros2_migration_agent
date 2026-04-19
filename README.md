# ROS1 → ROS2 Migration Analysis Agent

<img width="714" height="681" alt="Screenshot 2026-04-19 at 10 57 53 AM" src="https://github.com/user-attachments/assets/ceefeb73-38e5-4a60-8c53-1c5818f513d4" />

The dashed red loop shows the eval-correct cycle — when colcon reports errors, the agent reads them, calls o4-mini again, and retries up to 3 times before moving on.

> **AI-Native Development Lifecycle** — Feasibility Analysis Phase  
> Agent: `ros1_analyzer.py` | Stack: dronomy.io / Vectorblock / AdaBoost AI

---

## Overview

This agent walks through 4 KumarRobotics MAV repositories, performs a deep static analysis of all ROS1 usage patterns, and generates:

- **Individual markdown report** per repository
- **Master feasibility report** with cross-cutting pain points and migration roadmap
- **JSON data** per repo for downstream processing

The lifecycle follows the **AI-Native Development Lifecycle** diagram:

```
Ideation (you spec the work)
    ↓
Code Generation (agent writes all analysis code)
    ↓
Code Review (agent + human review findings)
    ↓
Validation (agent tests end-to-end)
    ↓
Build/Test failures → Incident Response → back to Ideation
    ↑_______________ Agent Orchestrator _______________↑
```

---

## Repositories Analyzed

| Repo | Role |
|------|------|
| `kr_autonomous_flight-master-2` | Full autonomy stack — state machine, planning, estimation, sim |
| `kr_mav_control-master` | MAV control: SO3 controller, trackers, interfaces, simulator |
| `msckf_vio-master` | Visual-inertial odometry (MSCKF filter) |
| `ublox-master` | u-blox GPS driver, messages, serialization |

---

## Quick Start

### Option 1: Run locally (Python 3.8+)

```bash
# Unzip repos into ./repos/
unzip kr_autonomous_flight-master-2.zip -d repos/
unzip kr_mav_control-master_2.zip       -d repos/
unzip msckf_vio-master_2.zip            -d repos/
unzip ublox-master.zip                   -d repos/

# Run agent
pip install rich jinja2 click

python3 agent/ros1_analyzer.py \
    repos/kr_autonomous_flight-master-2 \
    repos/kr_mav_control-master \
    repos/msckf_vio-master \
    repos/ublox-master \
    --output-dir reports/
```

### Option 2: Docker (fully reproducible)

```bash
# Put .zip files into ./zips/
mkdir -p zips reports
cp *.zip zips/

# Build and run
docker compose up --build

# Reports appear in ./reports/
ls -lh reports/
```

### Option 3: Docker standalone (repos already extracted)

```bash
docker build -t ros1-migration-agent .

docker run --rm \
  -v $(pwd)/repos:/repos:ro \
  -v $(pwd)/reports:/app/reports \
  ros1-migration-agent \
  /repos/kr_autonomous_flight-master-2 \
  /repos/kr_mav_control-master \
  /repos/msckf_vio-master \
  /repos/ublox-master \
  --output-dir /app/reports
```

---

## Output Files

```
reports/
├── MASTER_FEASIBILITY_REPORT.md          ← Start here
├── kr_autonomous_flight-master-2_ros2_migration.md
├── kr_mav_control-master_ros2_migration.md
├── msckf_vio-master_ros2_migration.md
├── ublox-master_ros2_migration.md
├── kr_autonomous_flight-master-2_data.json
├── kr_mav_control-master_data.json
├── msckf_vio-master_data.json
└── ublox-master_data.json
```

---

## What the Agent Detects

### Source Files (`.cpp`, `.h`, `.hpp`, `.py`)
| Category | Pattern | ROS2 Equivalent |
|----------|---------|-----------------|
| Core Header | `#include <ros/ros.h>` | `#include <rclcpp/rclcpp.hpp>` |
| Node | `ros::NodeHandle` | `rclcpp::Node` |
| Publisher | `ros::Publisher` | `rclcpp::Publisher<T>::SharedPtr` |
| Subscriber | `ros::Subscriber` | `rclcpp::Subscription<T>::SharedPtr` |
| Logging | `ROS_INFO/WARN/ERROR` | `RCLCPP_INFO/WARN/ERROR(logger,...)` |
| Nodelet | `nodelet::Nodelet` | `rclcpp::Node` + component |
| TF1 | `#include <tf/...>` | `#include <tf2_ros/...>` |
| Actionlib | `actionlib::` | `rclcpp_action::` |
| Dynamic Reconf | `dynamic_reconfigure` | `rcl_interfaces` params |
| SMACH | `smach_ros` | nav2_behavior_tree / FlexBE |
| rospy | `import rospy` | `import rclpy` |

### CMakeLists.txt
| Pattern | ROS2 Equivalent |
|---------|-----------------|
| `find_package(catkin REQUIRED)` | `find_package(ament_cmake REQUIRED)` |
| `catkin_package(...)` | `ament_package()` + `ament_target_dependencies()` |
| `add_message_files()` | `rosidl_generate_interfaces()` |
| `generate_messages()` | (absorbed into `rosidl_generate_interfaces`) |
| `catkin_add_gtest()` | `ament_add_gtest()` |

### Launch Files (`.launch` XML → `.launch.py`)
| Pattern | ROS2 Equivalent |
|---------|-----------------|
| `<launch>` | Python launch file |
| `<node ...>` | `Node(package=, executable=, ...)` |
| `<rosparam>` | YAML params + `parameters=` in Node() |
| `<include>` | `IncludeLaunchDescription(...)` |
| `<arg>` | `DeclareLaunchArgument(...)` |

---

## Migration Priority Order

```
P0 (first)  → ublox_msgs, kr_mav_msgs, kr_tracker_msgs   (message packages)
P1          → ublox_gps, kr_serial/mavros/crazyflie_interface
P2          → kr_mav_controllers, kr_trackers, kr_mav_manager
P3          → msckf_vio, fla_ukf, fake_lidar
P4 (last)   → mapper, action_planner, state_machine (SMACH redesign)
```

---

## Deviations from Original Plan

**None.** The agent faithfully executed the specification:
- ✅ Walked all 4 repositories
- ✅ Analyzed all ROS1 patterns (source, CMake, launch, package.xml)
- ✅ Generated separate reports per repo
- ✅ Listed all files requiring changes with line numbers
- ✅ Identified pain points per repo
- ✅ Produced master feasibility report
- ✅ Dockerized for full reproducibility
- ✅ Written `.md` files for all output

---

## Project Structure

```
ros1_to_ros2_agent/
├── README.md                    ← This file
├── Dockerfile                   ← Container build
├── docker-compose.yml           ← Orchestrated multi-repo run
├── agent/
│   └── ros1_analyzer.py         ← Main analysis agent
├── scripts/
│   ├── entrypoint.sh            ← Container entrypoint
│   └── run_analysis.sh          ← Local convenience script
└── reports/                     ← Generated (gitignored)
    ├── MASTER_FEASIBILITY_REPORT.md
    ├── *_ros2_migration.md
    └── *_data.json
```

---

*dronomy.io | Vectorblock | AdaBoost AI — AI-Native Development Lifecycle*
