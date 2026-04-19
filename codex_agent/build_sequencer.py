"""
build_sequencer.py
==================
Determines the correct colcon build order across all 4 repos.
Message packages first, then hardware interfaces, then controllers,
then application layer.

Build phases:
  Phase 0 — message packages (everything depends on these)
  Phase 1 — driver/sensor packages (ublox, msckf_vio)
  Phase 2 — hardware interfaces (kr_serial, kr_mavros)
  Phase 3 — controllers and trackers (kr_mav_controllers, kr_trackers)
  Phase 4 — managers and planners
  Phase 5 — application layer (kr_autonomous_flight)
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Dict

@dataclass
class PackageSpec:
    name: str
    repo: str           # which repo it lives in
    phase: int          # build phase (lower = earlier)
    depends_on: List[str] = field(default_factory=list)

# Complete build sequence across all 4 repos
# Lower phase = must build first
BUILD_SEQUENCE: List[PackageSpec] = [

    # ── Phase 0: Message packages ─────────────────────────────────────────
    PackageSpec("ublox_msgs",         "ublox-master",         0),
    PackageSpec("ublox_serialization","ublox-master",         0),
    PackageSpec("kr_mav_msgs",        "kr_mav_control-master",0),
    PackageSpec("kr_tracker_msgs",    "kr_mav_control-master",0),

    # ── Phase 1: Standalone drivers / estimation ──────────────────────────
    PackageSpec("ublox_msg_filters",  "ublox-master",         1, ["ublox_msgs"]),
    PackageSpec("ublox_gps",          "ublox-master",         1, ["ublox_msgs","ublox_serialization"]),
    PackageSpec("ublox",              "ublox-master",         1, ["ublox_gps"]),
    PackageSpec("msckf_vio",          "msckf_vio-master",     1),

    # ── Phase 2: Hardware interfaces ─────────────────────────────────────
    PackageSpec("kr_serial_interface",  "kr_mav_control-master", 2, ["kr_mav_msgs"]),
    PackageSpec("kr_mavros_interface",  "kr_mav_control-master", 2, ["kr_mav_msgs"]),
    PackageSpec("kr_rosflight_interface","kr_mav_control-master",2, ["kr_mav_msgs"]),
    PackageSpec("kr_crazyflie_interface","kr_mav_control-master",2, ["kr_mav_msgs"]),
    PackageSpec("kr_qualcomm_interface","kr_mav_control-master", 2, ["kr_mav_msgs"]),

    # ── Phase 3: Controllers ──────────────────────────────────────────────
    PackageSpec("kr_mav_controllers", "kr_mav_control-master", 3, ["kr_mav_msgs","kr_tracker_msgs"]),
    PackageSpec("kr_trackers",        "kr_mav_control-master", 3, ["kr_mav_msgs","kr_tracker_msgs"]),
    PackageSpec("kr_trackers_manager","kr_mav_control-master", 3, ["kr_trackers","kr_tracker_msgs"]),
    PackageSpec("kr_quadrotor_simulator","kr_mav_control-master",3,["kr_mav_msgs"]),

    # ── Phase 4: Managers ─────────────────────────────────────────────────
    PackageSpec("kr_mav_manager",     "kr_mav_control-master", 4, ["kr_mav_msgs","kr_trackers_manager"]),
    PackageSpec("kr_python_interface","kr_mav_control-master", 4, ["kr_mav_manager"]),
    PackageSpec("kr_mesh_visualization","kr_mav_control-master",4,[]),

    # ── Phase 5: Autonomous flight application layer ──────────────────────
    PackageSpec("fla_ukf",            "kr_autonomous_flight-master-2", 5, ["kr_mav_msgs"]),
    PackageSpec("mapper",             "kr_autonomous_flight-master-2", 5, []),
    PackageSpec("jps3d",              "kr_autonomous_flight-master-2", 5, []),
    PackageSpec("motion_primitive_library","kr_autonomous_flight-master-2",5,[]),
    PackageSpec("traj_opt_ros",       "kr_autonomous_flight-master-2", 5, []),
    PackageSpec("coverage_utils",     "kr_autonomous_flight-master-2", 5, []),
    PackageSpec("action_planner",     "kr_autonomous_flight-master-2", 5,
                ["mapper","jps3d","motion_primitive_library"]),
    PackageSpec("action_trackers",    "kr_autonomous_flight-master-2", 5,
                ["kr_tracker_msgs","traj_opt_ros"]),
    PackageSpec("state_machine",      "kr_autonomous_flight-master-2", 6,
                ["action_trackers","action_planner"]),   # Phase 6 — blocked on BT decision
]

# Repo → agent assignment (4 agents, one per repo)
REPO_AGENTS = {
    "ublox-master":                  "agent_0_ublox",
    "msckf_vio-master":              "agent_1_msckf",
    "kr_mav_control-master":         "agent_2_mav_control",
    "kr_autonomous_flight-master-2": "agent_3_autonomy",
}

def get_phases() -> Dict[int, List[PackageSpec]]:
    phases: Dict[int, List[PackageSpec]] = {}
    for pkg in BUILD_SEQUENCE:
        phases.setdefault(pkg.phase, []).append(pkg)
    return phases

def get_packages_for_repo(repo: str) -> List[PackageSpec]:
    return [p for p in BUILD_SEQUENCE if p.repo == repo]

def get_build_order() -> List[PackageSpec]:
    return sorted(BUILD_SEQUENCE, key=lambda p: p.phase)
