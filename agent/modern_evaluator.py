"""
modern_evaluator.py
Evaluates each package against modern robotics architecture patterns.
Pure evaluation — no code changes. Produces structured findings per package.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import List, Dict
import json, re
from pathlib import Path

@dataclass
class ModernFinding:
    area: str
    technology: str
    rationale: str
    files_affected: List[str]
    effort: str       # LOW / MEDIUM / HIGH
    priority: str     # P0–P3
    category: str     # ROS2_ARCH / MIDDLEWARE / NAVIGATION / AI_ML / HARDWARE / OBSERVABILITY / REALTIME / DEVOPS
    change_type: str  # DECISION / MIGRATION / MODERNISATION / ADDITION

@dataclass
class SequencedStep:
    phase: int
    step: int
    title: str
    description: str
    files: List[str]
    depends_on: List[str]
    effort_days: str
    change_type: str

@dataclass
class PackageModernEval:
    package_name: str
    role: str
    ros1_pattern_count: int
    modern_findings: List[ModernFinding] = field(default_factory=list)
    sequenced_steps: List[SequencedStep] = field(default_factory=list)
    decision_gates: List[str] = field(default_factory=list)

# ─── Package role catalogue ───────────────────────────────────────────────────
ROLES = {
    "kr_mav_controllers":    "SO3 + TRPY attitude controller (500Hz control loop)",
    "kr_trackers_manager":   "Nodelet-based tracker plugin manager",
    "kr_trackers":           "MAV trajectory tracker implementations (line, circle, lissajous, velocity)",
    "kr_mav_manager":        "High-level MAV state, arm/disarm, mode switching",
    "kr_mav_msgs":           "Core MAV message definitions (SO3Command, PositionCommand, TRPYCommand)",
    "kr_tracker_msgs":       "Tracker action/service/message definitions",
    "kr_quadrotor_simulator":"Quadrotor physics simulator for testing without hardware",
    "kr_serial_interface":   "Custom serial protocol bridge to flight controller",
    "kr_mavros_interface":   "MAVROS bridge — SO3Command to MAVLink",
    "kr_rosflight_interface":"ROSflight protocol bridge",
    "kr_crazyflie_interface":"Crazyflie protocol bridge",
    "kr_qualcomm_interface": "Qualcomm Snapdragon navigation interface",
    "kr_python_interface":   "Python client API for kr_mav_manager",
    "kr_mesh_visualization": "Mesh marker visualisation for RViz",
    "msckf_vio":             "Multi-State Constraint Kalman Filter visual-inertial odometry",
    "ublox_gps":             "u-blox GPS receiver ROS driver node",
    "ublox_msgs":            "u-blox UBX protocol message definitions",
    "ublox_serialization":   "u-blox binary serialisation header-only library",
    "ublox_msg_filters":     "Time-synchronisation filters for u-blox messages",
    "ublox":                 "u-blox GPS metapackage",
    "state_machine":         "Mission-level SMACH state machine orchestrator",
    "action_trackers":       "Action server wrappers around trajectory trackers",
    "action_planner":        "3D JPS + trajectory optimisation path planner",
    "mapper":                "Voxel occupancy map builder from pointclouds",
    "traj_opt_ros":          "Trajectory optimisation ROS interface",
    "jps3d":                 "3D Jump Point Search path planning library",
    "motion_primitive_library": "Motion primitive search-based planning library",
    "coverage_utils":        "Coverage planning utilities",
    "fla_ukf":               "Fast Lightweight Autonomy UKF state estimator",
    "gazebo_utils":          "Gazebo simulation launch and world utilities",
    "fake_lidar":            "Depth image to pointcloud sim node",
    "dcist_utils":           "DCIST-specific launch/calibration utilities",
    "fake_sloam":            "Fake semantic lidar output for simulation",
    "real_experiment_launch":"Real hardware experiment launch orchestration",
    "mavros_interface":      "MAVROS/PX4 interface (kr_autonomous_flight copy)",
    "state_machine_launch":  "State machine launch configuration package",
    "estimation_launch":     "Estimation stack launch configuration package",
    "control_launch":        "Control stack launch configuration package",
    "client_launch":         "Client/GUI launch configuration package",
    "map_plan_launch":       "Mapping and planning launch configuration package",
    "px4_interface_launch":  "PX4 interface launch configuration package",
    "rqt_quadrotor_safety":  "RQT GUI plugin for safety monitoring",
    "rqt_mav_manager":       "RQT GUI plugin for MAV Manager control",
    "kr_mav_launch":         "Main MAV stack launch metapackage",
}

# ─── Modern opportunity catalogue (per package name pattern) ──────────────────
# Format: (name_fragments, ModernFinding)
OPPORTUNITIES: List[tuple] = [

    # ROS2 ARCHITECTURE ────────────────────────────────────────────────────────
    (["kr_mav_controllers", "so3_control"], ModernFinding(
        area="Executor: StaticSingleThreadedExecutor for 500Hz control loop",
        technology="rclcpp::StaticSingleThreadedExecutor or EventsExecutor",
        rationale="Default SingleThreadedExecutor allocates callback handles dynamically on each spin. StaticSingleThreadedExecutor pre-allocates at startup, giving 30-40% lower jitter critical for a 2ms period control loop. On a PREEMPT_RT kernel with EventsExecutor, worst-case latency drops to under 100μs.",
        files_affected=["src/so3_control_nodelet.cpp (main() executor selection)", "launch/control_mp.launch → launch.py (executor config)"],
        effort="LOW", priority="P0", category="ROS2_ARCH", change_type="MODERNISATION",
    )),
    (["msckf_vio", "image_processor"], ModernFinding(
        area="Executor: MultiThreadedExecutor for parallel sensor callbacks",
        technology="rclcpp::MultiThreadedExecutor + ReentrantCallbackGroup per sensor",
        rationale="IMU arrives at 200Hz, stereo images at 30Hz. With SingleThreadedExecutor, image processing blocks IMU ingestion. Two ReentrantCallbackGroups (one per sensor type) on a MultiThreadedExecutor lets them execute concurrently, removing one image frame of filter latency.",
        files_affected=["src/image_processor_nodelet.cpp", "src/msckf_vio_nodelet.cpp"],
        effort="LOW", priority="P0", category="ROS2_ARCH", change_type="MODERNISATION",
    )),
    (["kr_mav_controllers", "kr_trackers_manager", "msckf_vio", "mapper", "action_planner"], ModernFinding(
        area="Intra-process zero-copy communication between composed components",
        technology="rclcpp intra-process comms — std::shared_ptr passed directly between nodes in same container",
        rationale="When two components in the same container publish/subscribe with intra-process enabled, no DDS serialisation occurs — the shared_ptr is moved directly. For the SO3Command path (controller→mavros interface) at 500Hz, this eliminates 1000 serialise/deserialise cycles per second. For the image pipeline (camera→VIO) at 30fps stereo this saves ~180MB/s of memory bandwidth.",
        files_affected=["launch/*.launch.py — ComposableNodeContainer definitions", "Component NodeOptions (use_intra_process_comms=True)"],
        effort="MEDIUM", priority="P1", category="ROS2_ARCH", change_type="MODERNISATION",
    )),
    (["msckf_vio", "mapper", "kr_mav_manager", "ublox_gps", "action_planner", "fla_ukf"], ModernFinding(
        area="Lifecycle node pattern for managed initialisation",
        technology="rclcpp_lifecycle::LifecycleNode — unconfigured→inactive→active→finalized state machine",
        rationale="Packages with expensive one-time initialisation (calibration loading, map allocation, filter state, device open) should separate configure() from activate(). This enables sequenced bringup via lifecycle_manager: all nodes configure (load params, allocate) then all activate (start publishing) in dependency order. Eliminates race conditions where a planner activates before the map is ready.",
        files_affected=["src/*_nodelet.cpp → src/*_component.cpp (base class change)", "launch/*.launch.py (lifecycle manager config)"],
        effort="MEDIUM", priority="P1", category="ROS2_ARCH", change_type="MODERNISATION",
    )),
    (["kr_mav_controllers", "kr_mav_manager", "msckf_vio", "mapper", "ublox_gps", "kr_trackers"], ModernFinding(
        area="QoS profile definition per topic class",
        technology="rclcpp::QoS profiles: BEST_EFFORT, RELIABLE, SENSOR_DATA, TRANSIENT_LOCAL",
        rationale="QoS determines reliability semantics and queue behaviour — not achievable in ROS1. Required profiles for this stack: (1) IMU/SO3Command: BEST_EFFORT depth=1 — stale commands are dangerous, never queue. (2) Pose/odometry: RELIABLE TRANSIENT_LOCAL — late-joining planner gets last known state. (3) Camera images: SENSOR_DATA — bounded best-effort. (4) Map: RELIABLE depth=1. A QoS mismatch between publisher and subscriber silently drops all messages — must be defined before any node is ported.",
        files_affected=["All publisher/subscriber declarations across all source files", "docs/qos_profiles.md (new — define before porting)"],
        effort="LOW", priority="P0", category="ROS2_ARCH", change_type="DECISION",
    )),
    (["kr_mav_controllers"], ModernFinding(
        area="Parameter live-tuning: dynamic_reconfigure → rclcpp parameters",
        technology="rclcpp::ParameterEventHandler + ros2 param set + rqt_reconfigure (ROS2)",
        rationale="The SO3.cfg file defines 14 tunable gains (kp, kd, ki, kib per axis, rotation, angular, corrections, limits). In ROS2 these are declared as node parameters at startup and can be updated live with 'ros2 param set /so3_control gains.pos.x 8.0'. No .cfg file or parameter server needed. rqt_reconfigure has a ROS2 port providing the same GUI slider interface.",
        files_affected=["cfg/SO3.cfg (evaluate for removal)", "src/so3_control_nodelet.cpp (parameter declarations replace dynamic_reconfigure server)"],
        effort="LOW", priority="P1", category="ROS2_ARCH", change_type="MIGRATION",
    )),

    # NAVIGATION & PLANNING ────────────────────────────────────────────────────
    (["state_machine", "smach", "action_trackers"], ModernFinding(
        area="State machine: SMACH → Nav2 BehaviorTree",
        technology="nav2_behavior_tree + BehaviorTree.CPP v4 + Groot2 visual editor",
        rationale="smach_ros has no maintained ROS2 port. Nav2 BehaviorTree is the canonical replacement: XML-defined trees loaded at runtime, Groot2 for live visual monitoring, async ActionNodes wrapping rclcpp_action clients, Blackboard for shared state between nodes. Mapping: SMACH SimpleActionState → BT ActionNode, ConditionState → ConditionNode, StateMachine nesting → SubTree, Concurrence → Parallel control node.",
        files_affected=["autonomy_core/state_machine/state_machine_core/src/*", "autonomy_core/state_machine/state_machine_launch/launch/*", "New: behavior_tree/*.xml"],
        effort="HIGH", priority="P2", category="NAVIGATION", change_type="ADDITION",
    )),
    (["action_planner", "mapper", "jps3d", "motion_primitive_library"], ModernFinding(
        area="Planning stack: custom JPS3D + mapper → Nav2 evaluation",
        technology="nav2_smac_planner (SE3 lattice) + nav2_costmap_2d + nav2_controller",
        rationale="nav2_smac_planner supports 3D SE3 planning (covers JPS3D use case). nav2_costmap_2d handles voxel occupancy for local planning (covers the custom mapper's local map). Evaluate whether: (a) the custom coverage_utils planner behaviour can be a Nav2 planner plugin, (b) MPL primitives can be a nav2_smac_planner extension, (c) the traj_opt_ros trajectory optimiser maps to a nav2_smoother plugin. If yes, the entire map_plan subsystem is replaced with plugins.",
        files_affected=["autonomy_core/map_plan/action_planner/*", "autonomy_core/map_plan/mapper/*", "autonomy_core/map_plan/jps3d/*", "autonomy_core/map_plan/mpl/*"],
        effort="HIGH", priority="P3", category="NAVIGATION", change_type="ADDITION",
    )),
    (["kr_trackers", "kr_trackers_manager", "action_trackers"], ModernFinding(
        area="Controller interface: trackers → nav2_controller plugin evaluation",
        technology="nav2_controller framework + custom ControllerPlugin",
        rationale="nav2_controller provides a standard ControllerServer action interface for trajectory following. The existing SO3+tracker architecture could be exposed as a nav2_controller plugin, giving it: standard NavigateToPose/FollowPath action server interfaces, costmap access for obstacle avoidance, and nav2 recovery behaviour integration. Evaluate effort of wrapping vs replacing.",
        files_affected=["trackers/kr_trackers/src/*", "trackers/kr_trackers_manager/src/*"],
        effort="HIGH", priority="P3", category="NAVIGATION", change_type="ADDITION",
    )),

    # HARDWARE INTERFACE ───────────────────────────────────────────────────────
    (["kr_mavros_interface", "kr_serial_interface", "kr_rosflight_interface", "mavros_interface"], ModernFinding(
        area="Flight controller interface: eliminate bridge via PX4 uXRCE-DDS",
        technology="PX4 uXRCE-DDS (micro-ROS on FMU) — native ROS2 topic publication from flight controller",
        rationale="PX4 v1.14+ publishes vehicle_attitude, vehicle_local_position, and actuator_motors directly onto the ROS2 DDS bus via uXRCE-DDS micro-ROS agent. No MAVROS bridge, no serial protocol translation, no message conversion. kr_serial_interface and kr_mavros_interface become unnecessary. For non-PX4 FMUs: micro-ROS agent over UART/UDP achieves the same elimination. For older PX4: mavros2 (ros2 branch) is the incremental migration path.",
        files_affected=["interfaces/kr_mavros_interface/* (evaluate for elimination)", "interfaces/kr_serial_interface/* (evaluate for elimination)", "interfaces/kr_rosflight_interface/* (evaluate for port)"],
        effort="MEDIUM", priority="P1", category="HARDWARE", change_type="DECISION",
    )),
    (["ublox_gps", "ublox"], ModernFinding(
        area="GPS driver: evaluate community ROS2 port vs full port",
        technology="ublox_driver (community ROS2 port at github.com/aussierobots/ublox_dgnss) + robot_localization",
        rationale="A community ROS2 port of the ublox driver exists. Evaluate it against the custom port effort (node.cpp is the most complex file with 104 findings). Additionally evaluate robot_localization (ROS2 native) for GPS+IMU fusion via navsat_transform_node — this provides EKF-fused odometry from GPS, IMU, and wheel encoders, replacing custom fla_ukf for outdoor navigation use cases.",
        files_affected=["ublox_gps/src/node.cpp (104 findings — most complex file)", "ublox_gps/include/ublox_gps/node.h"],
        effort="LOW", priority="P0", category="HARDWARE", change_type="DECISION",
    )),

    # AI / ML / PERCEPTION ─────────────────────────────────────────────────────
    (["msckf_vio", "image_processor"], ModernFinding(
        area="VIO: evaluate GPU-accelerated modern replacement",
        technology="Isaac ROS Visual SLAM (Jetson) or OpenVINS (any hardware, ROS2 native, 2022)",
        rationale="MSCKF_VIO is a 2017 CPU-only EKF. On aggressive quadrotor manoeuvres it accumulates drift faster than modern methods. Two drop-in replacements exist: (1) Isaac ROS Visual SLAM — CUDA-accelerated feature tracking on Jetson, publishes nav_msgs/Odometry on same topic, available as isaac_ros_visual_slam package. (2) OpenVINS — open-source, ROS2-native, SLAM-capable, better accuracy on fast motion. Both output nav_msgs/Odometry and can replace msckf_vio with only launch file changes.",
        files_affected=["msckf_vio/* (evaluate for replacement vs port — not both)", "launch/msckf_vio_*.launch → *.launch.py"],
        effort="MEDIUM", priority="P2", category="AI_ML", change_type="DECISION",
    )),
    (["mapper", "fake_lidar"], ModernFinding(
        area="Mapping: evaluate GPU voxel mapping",
        technology="Isaac ROS Nvblox (GPU TSDF/ESDF) or Open3D-ROS2",
        rationale="The custom voxel mapper is CPU-bound and single-threaded. Nvblox (NVIDIA Isaac ROS) does GPU-accelerated TSDF reconstruction and ESDF computation for collision avoidance on Jetson. Publishes nav_msgs/OccupancyGrid and custom ESDF topics compatible with nav2_costmap_2d. Open3D-ROS2 is the alternative on non-Nvidia hardware. Both replace the custom mapper with a maintained package.",
        files_affected=["autonomy_core/map_plan/mapper/* (evaluate for replacement vs port)"],
        effort="MEDIUM", priority="P2", category="AI_ML", change_type="DECISION",
    )),

    # OBSERVABILITY ────────────────────────────────────────────────────────────
    (["kr_autonomous_flight", "kr_mav_control", "msckf_vio", "ublox",
      "state_machine", "action_planner", "mapper"], ModernFinding(
        area="Visualisation: Foxglove Studio replaces RViz for remote monitoring",
        technology="Foxglove Studio + foxglove_bridge ROS2 node",
        rationale="RViz2 requires a display server. Foxglove Studio is web-based, works over WebSocket from any GCS machine, supports MCAP playback, custom panels, 3D scene with transforms, and time-series plots. foxglove_bridge is a single ROS2 node exposing all topics over WebSocket. For drone operations where the operator is remote, this is a significant operational improvement over RViz.",
        files_affected=["rviz/*.rviz (evaluate for migration to Foxglove layout JSON)", "launch files (add foxglove_bridge node)", "docs/foxglove_layouts/ (new)"],
        effort="LOW", priority="P2", category="OBSERVABILITY", change_type="ADDITION",
    )),
    (["real_experiment_launch", "dcist_utils", "kr_autonomous_flight"], ModernFinding(
        area="Bag format: MCAP replaces ROS1 .bag",
        technology="rosbag2 with MCAP storage plugin — random-access, Foxglove Studio compatible",
        rationale="ROS1 .bag files are sequential and require full scan for random access. MCAP (rosbag2 default in Humble) supports chunk-level random access by timestamp, chunk-level LZ4/ZSTD compression, and direct Foxglove Studio playback. All record_bag launch entries and rosbag play commands must be updated. Existing .bag files need mcap convert for replay.",
        files_affected=["real_experiment_launch/launch/record_bag.launch", "autonomy_sim/unity_sim/dcist_utils/launch/sim/record/*.launch"],
        effort="LOW", priority="P1", category="OBSERVABILITY", change_type="ADDITION",
    )),
    (["kr_mav_controllers", "msckf_vio", "kr_autonomous_flight"], ModernFinding(
        area="Runtime profiling: ros2_tracing + LTTng",
        technology="ros2_tracing + LTTng kernel tracing + tracetools_analysis",
        rationale="ros2_tracing instruments all executor callbacks, publications, and subscriptions with LTTng at nanosecond resolution — zero overhead when disabled. For a 500Hz control loop (2ms period) and VIO pipeline running at 30fps, this is the only way to measure actual callback latency and jitter under load. tracetools_analysis provides pandas-based offline analysis. Essential before declaring the ROS2 port meets real-time requirements.",
        files_affected=["docker/Dockerfile (add LTTng kernel module)", "launch files (add ros2_tracing context manager)", "scripts/analyse_trace.py (new)"],
        effort="LOW", priority="P2", category="OBSERVABILITY", change_type="ADDITION",
    )),

    # REAL-TIME ────────────────────────────────────────────────────────────────
    (["kr_mav_controllers", "kr_mav_control"], ModernFinding(
        area="Real-time kernel: PREEMPT_RT for control loop determinism",
        technology="PREEMPT_RT patch (Ubuntu 22.04 low-latency kernel) + isolcpus + thread priorities",
        rationale="SO3 control runs at 500Hz with a 2ms deadline. On a standard kernel, OS scheduler jitter can cause missed deadlines during disk I/O or network bursts. PREEMPT_RT converts most kernel code paths to preemptible, giving sub-100μs worst-case scheduling latency. Pair with: isolcpus=2,3 in GRUB to dedicate cores, SCHED_FIFO thread priority for the executor, and rttest library for measuring deadline misses. This is standard practice for Linux-based flight controllers.",
        files_affected=["docker/Dockerfile (kernel package selection)", "deployment/rt_config.sh (new — CPU affinity, thread priority)", "launch/control_mp.launch.py (executor thread priority)"],
        effort="MEDIUM", priority="P1", category="REALTIME", change_type="ADDITION",
    )),

    # MIDDLEWARE ───────────────────────────────────────────────────────────────
    (["kr_autonomous_flight", "kr_mav_control", "msckf_vio", "ublox"], ModernFinding(
        area="DDS middleware selection: CycloneDDS vs FastDDS vs Zenoh",
        technology="Eclipse CycloneDDS (recommended for real-time) or Zenoh (for GCS comms)",
        rationale="ROS2 Humble defaults to FastDDS. For a MAV control stack: CycloneDDS has consistently lower and more predictable latency for small messages (IMU commands, pose) in benchmarks. For Ground Control Station communication over WiFi: zenoh-plugin-ros2dds bridges ROS2 DDS topics over the Zenoh protocol, which handles packet loss and reconnection better than DDS over unreliable links. This decision affects the entire stack and must be made before any integration testing.",
        files_affected=["docker-compose.yml (RMW_IMPLEMENTATION env var)", "dds_config.xml (new — CycloneDDS XML config)", "colcon.meta (new)"],
        effort="LOW", priority="P1", category="MIDDLEWARE", change_type="DECISION",
    )),

    # DEVOPS ───────────────────────────────────────────────────────────────────
    (["kr_autonomous_flight", "kr_mav_control", "msckf_vio", "ublox"], ModernFinding(
        area="CI/CD: GitHub Actions with ros-tooling",
        technology="ros-tooling/setup-ros + colcon-cache + ament_lint",
        rationale="The .github directories across all repos are empty or contain only lint config — no automated build or test runs. ros-tooling/setup-ros installs ROS2 Humble on Ubuntu 22.04 runners in under 60 seconds. colcon-cache makes incremental builds fast (only rebuilds changed packages). ament_cpplint and ament_cppcheck catch style and static analysis issues automatically. Without this, every merge risks silent regressions.",
        files_affected=[".github/workflows/ci.yml (new)", "colcon.meta (new)", ".lcov.cfg (new — code coverage)"],
        effort="LOW", priority="P1", category="DEVOPS", change_type="ADDITION",
    )),
    (["gazebo_utils", "autonomy_sim", "fake_lidar", "dcist_utils", "unity_sim"], ModernFinding(
        area="Simulation: Gazebo Classic → Gazebo Harmonic",
        technology="Gazebo Harmonic (gz-sim) + ros_gz_bridge + ros_gz_sim",
        rationale="Gazebo Classic (gazebo11) reaches end-of-life in January 2025. Gazebo Harmonic is the supported successor with a fully rewritten physics engine (Bullet, DART, TPE), improved sensor simulation, and native ROS2 support via ros_gz_bridge. The existing .world files and SDF models are largely compatible. The launch API changes from roslaunch gazebo_ros to ros_gz_sim. Unity sim packages need separate evaluation for ROS2 bridge compatibility.",
        files_affected=["autonomy_sim/gazebo_sim/gazebo_utils/launch/*.launch", "autonomy_sim/gazebo_sim/gazebo_utils/CMakeLists.txt", "autonomy_sim/Dockerfile"],
        effort="HIGH", priority="P2", category="DEVOPS", change_type="ADDITION",
    )),
    (["kr_mav_control", "kr_autonomous_flight"], ModernFinding(
        area="Hardware abstraction: ros2_control evaluation",
        technology="ros2_control (hardware_interface::SystemInterface or ActuatorInterface)",
        rationale="ros2_control provides a standardised ROS2 hardware interface with real-time capable resource manager, controller manager, and standard state/command interfaces. The existing serial and mavros interfaces bypass this abstraction. Evaluating ros2_control as the hardware layer gives: real-time command loop (1kHz), standardised controller interfaces (joint positions, velocities, efforts), controller hot-swapping, and HIL testing without physical hardware.",
        files_affected=["interfaces/kr_serial_interface/* (evaluate for ros2_control SystemInterface)", "interfaces/kr_mavros_interface/* (evaluate for ros2_control ActuatorInterface)"],
        effort="HIGH", priority="P3", category="DEVOPS", change_type="ADDITION",
    )),
]

# ─── Sequenced plan builder ────────────────────────────────────────────────────

PHASE_SEQUENCE = [
    (1, "DECISION",      "Resolve all architecture decisions before code changes begin"),
    (2, "MIGRATION",     "Message packages — migrate first (everything depends on these)"),
    (3, "MIGRATION",     "Build system — package.xml and CMakeLists.txt"),
    (4, "MIGRATION",     "C++ source migration — nodelets, NodeHandle, actionlib, TF1, logging"),
    (5, "MIGRATION",     "Python node migration — rospy → rclpy"),
    (6, "MIGRATION",     "Launch file rewrite — XML → Python"),
    (7, "MODERNISATION", "Modern ROS2 architecture — executors, lifecycle, intra-process, QoS"),
    (8, "ADDITION",      "New technology evaluation and integration"),
    (9, "ADDITION",      "Simulation and CI/CD modernisation"),
]

def build_steps_for_package(pkg_name: str, pkg_role: str,
                              ros1_count_high: int, has_nodelet: bool,
                              has_actionlib: bool, has_tf1: bool,
                              has_smach: bool, has_mavros: bool,
                              launch_file_count: int) -> List[SequencedStep]:
    steps = []
    step = 0

    def add(phase, title, description, files, depends_on, effort_days, change_type):
        nonlocal step
        step += 1
        steps.append(SequencedStep(phase, step, title, description, files, depends_on, effort_days, change_type))

    # Phase 1 — decisions specific to this package
    if has_smach:
        add(1, "Decision: SMACH replacement strategy",
            "smach_ros has no ROS2 port. Options: (A) Nav2 BehaviorTree — XML trees, Groot2 editor, active maintenance. (B) FlexBE ROS2 — closer SMACH semantics. (C) custom rclcpp state machine. Decision blocks all state_machine porting work.",
            ["package source directory"], [], "1 day", "DECISION")
    if has_mavros:
        add(1, "Decision: flight controller interface strategy",
            "Options: (A) PX4 uXRCE-DDS — eliminates this package entirely on PX4 v1.14+. (B) mavros2 ros2 branch — port this package. (C) micro-ROS agent — for non-PX4. If option A: this package is deleted, not ported.",
            ["package source directory"], [], "0.5 days", "DECISION")
    add(1, "Decision: QoS profiles for this package's topics",
        f"Define publisher and subscriber QoS for all topics in {pkg_name}. Reference the stack-level QoS profile document. Mismatched QoS silently drops all messages.",
        ["src/*.cpp — all pub/sub declarations", "docs/qos_profiles.md (stack-level)"], ["Stack QoS profile document"], "0.5 days", "DECISION")

    # Phase 2 — message packages
    if "msgs" in pkg_name:
        add(2, f"Migrate {pkg_name} — message package",
            "package.xml: format 2→3, catkin→ament_cmake, message_generation→rosidl_default_generators, message_runtime→rosidl_default_runtime. CMakeLists: add_message_files()+generate_messages() → rosidl_generate_interfaces(). .msg/.srv/.action file content is unchanged.",
            ["package.xml", "CMakeLists.txt"], ["Confirm ROS2 target version"], "2 days", "MIGRATION")
        return steps  # message packages done at phase 2

    # Phase 3 — build system
    add(3, f"Migrate {pkg_name} build system",
        "package.xml: format 2→3, catkin→ament_cmake, update all dep tags using PACKAGE_DEP_MAP. CMakeLists: find_package(catkin)→ament_cmake deps, catkin_package()→ament_package()+ament_target_dependencies(), install() destination paths, catkin_add_gtest()→ament_add_gtest(). Remove generate_dynamic_reconfigure_options() if present.",
        ["package.xml", "CMakeLists.txt"],
        ["Migrate message packages"], "1–2 days", "MIGRATION")

    # Phase 4 — source migration
    if ros1_count_high > 0:
        add(4, f"Port {pkg_name} — includes and headers",
            "Mechanical changes: ros/ros.h→rclcpp/rclcpp.hpp, tf/→tf2_ros/, nodelet/→rclcpp_components/, boost::shared_ptr→std::shared_ptr, boost::make_shared→std::make_shared, boost::bind→std::bind.",
            [f"src/*.cpp", f"include/{pkg_name}/*.h", f"include/{pkg_name}/*.hpp"],
            [f"Migrate {pkg_name} build system"], "1–2 days", "MIGRATION")

    if has_nodelet:
        add(4, f"Port {pkg_name} — nodelet → rclcpp component",
            "Base class: nodelet::Nodelet → rclcpp::Node. onInit() → constructor(const rclcpp::NodeOptions&). getPrivateNodeHandle() → this. PLUGINLIB_EXPORT_CLASS → RCLCPP_COMPONENTS_REGISTER_NODE. nodelet_plugin.xml → CMake rclcpp_components_register_nodes(). All NODELET_* macros → RCLCPP_* with get_logger().",
            [f"src/*_nodelet.cpp", "nodelet_plugin.xml", "CMakeLists.txt"],
            [f"Port {pkg_name} — includes and headers"], "2–3 days", "MIGRATION")

    if has_actionlib:
        add(4, f"Port {pkg_name} — actionlib → rclcpp_action",
            "Server: actionlib::SimpleActionServer<T> → rclcpp_action::Server<T>. Client: SimpleActionClient → rclcpp_action::Client<T>. Callbacks change from direct to goal-handle pattern. .action file format unchanged. CMake: actionlib_msgs → action_msgs.",
            [f"src/*.cpp (actionlib usage)"],
            [f"Port {pkg_name} — nodelet → rclcpp component" if has_nodelet else f"Port {pkg_name} — includes and headers"],
            "2 days", "MIGRATION")

    if has_tf1:
        add(4, f"Port {pkg_name} — TF1 → TF2",
            "tf/transform_listener.h → tf2_ros/transform_listener.h. tf/transform_broadcaster.h → tf2_ros/transform_broadcaster.h. tf::StampedTransform → geometry_msgs::msg::TransformStamped. tf::Transform → tf2::Transform. tf_conversions → tf2_geometry_msgs. eigen_conversions → tf2_eigen.",
            [f"src/*.cpp (tf usage)", f"include/{pkg_name}/*.h"],
            [f"Port {pkg_name} — includes and headers"], "1–2 days", "MIGRATION")

    add(4, f"Port {pkg_name} — logging macros",
        "ROS_INFO/WARN/ERROR/DEBUG(msg) → RCLCPP_INFO/WARN/ERROR/DEBUG(get_logger(), msg). ROS_INFO_ONCE → RCLCPP_INFO_ONCE. NODELET_* → RCLCPP_* with get_logger(). High volume but mechanical — candidate for sed replacement script.",
        [f"src/*.cpp"], [f"Port {pkg_name} — includes and headers"], "0.5 days", "MIGRATION")

    add(4, f"Port {pkg_name} — NodeHandle → rclcpp::Node API",
        "nh.param<T>(k,v,d) → declare_parameter<T>(k,d) + get_parameter(k,v). nh.advertise<T>(topic,q) → create_publisher<T>(topic, qos). nh.subscribe(topic,q,cb,this) → create_subscription<T>(topic, qos, cb). nh.createTimer → create_wall_timer. nh.createServiceServer → create_service. ros::spin() → rclcpp::spin(shared_from_this()).",
        [f"src/*.cpp"],
        [f"Port {pkg_name} — logging macros"], "2–3 days", "MIGRATION")

    if launch_file_count > 0:
        add(6, f"Rewrite {pkg_name} launch files",
            f"All {launch_file_count} .launch XML files → .launch.py Python files. <node> → Node(package=,executable=,parameters=). <rosparam> → YAML dict in parameters=. <include> → IncludeLaunchDescription(PythonLaunchDescriptionSource(...)). <arg> → DeclareLaunchArgument. nodelet manager → ComposableNodeContainer. <group ns=X> → PushROSNamespace(X).",
            [f"launch/*.launch → launch/*.launch.py"],
            [f"Port {pkg_name} — NodeHandle → rclcpp::Node API"], f"{max(1, launch_file_count // 5)} days", "MIGRATION")

    # Phase 7 — modern ROS2
    add(7, f"Apply executor and QoS strategy to {pkg_name}",
        "Implement executor decision from Phase 1. Apply QoS profiles from stack document to all publishers and subscribers. Enable intra-process if this node is in a shared component container.",
        [f"src/*.cpp (all pub/sub)", f"launch/*.launch.py (container config)"],
        [f"Rewrite {pkg_name} launch files" if launch_file_count > 0 else f"Port {pkg_name} — NodeHandle → rclcpp::Node API"],
        "0.5 days", "MODERNISATION")

    if "msckf" in pkg_name or "mapper" in pkg_name or "planner" in pkg_name or "ukf" in pkg_name or "ublox_gps" in pkg_name:
        add(7, f"Add lifecycle node pattern to {pkg_name}",
            "Convert from rclcpp::Node to rclcpp_lifecycle::LifecycleNode. Move expensive init (calibration/map allocation/device open) to on_configure(). Move pub/sub/timer creation to on_activate(). Add on_deactivate() to stop publishing. Register with lifecycle manager in launch file.",
            [f"src/*_nodelet.cpp → src/*_lifecycle_component.cpp", f"launch/*.launch.py (lifecycle manager)"],
            [f"Apply executor and QoS strategy to {pkg_name}"], "1 day", "MODERNISATION")

    return steps


def evaluate_package(pkg_name: str, pkg_role: str, ros1_findings: list,
                      package_deps: list) -> PackageModernEval:
    """Evaluate a single package for modern architecture opportunities."""
    has_nodelet   = any(getattr(f,'category','') == "Nodelet Class" for f in ros1_findings)
    has_actionlib = any(getattr(f,'category','') == "Actionlib" for f in ros1_findings)
    has_tf1       = any("TF1" in getattr(f,'category','') for f in ros1_findings)
    has_smach     = any("smach" in str(d).lower() for d in package_deps)
    has_mavros    = "mavros" in pkg_name.lower() or "serial" in pkg_name.lower()
    has_launch    = sum(1 for f in ros1_findings if getattr(f,'file','').endswith('.launch'))
    high_count    = sum(1 for f in ros1_findings if getattr(f,'severity','') == "HIGH")

    # Match modern opportunities
    modern = []
    pkg_lower = pkg_name.lower()
    for frags, opp in OPPORTUNITIES:
        if any(frag.lower() in pkg_lower for frag in frags):
            if opp not in modern:
                modern.append(opp)

    # Build sequenced steps
    steps = build_steps_for_package(
        pkg_name, pkg_role, high_count,
        has_nodelet, has_actionlib, has_tf1,
        has_smach, has_mavros, has_launch,
    )

    # Decision gates
    gates = []
    if has_smach:
        gates.append("SMACH replacement strategy must be decided before porting state_machine packages")
    if has_mavros:
        gates.append("Flight controller interface strategy (uXRCE-DDS vs mavros2) must be decided before porting interface packages")
    gates.append("QoS profile document must exist before any pub/sub declaration is written")
    if "msgs" not in pkg_name:
        gates.append(f"Message packages (kr_mav_msgs, kr_tracker_msgs) must be migrated before {pkg_name}")

    return PackageModernEval(
        package_name=pkg_name,
        role=pkg_role,
        ros1_pattern_count=len(ros1_findings),
        modern_findings=modern,
        sequenced_steps=steps,
        decision_gates=gates,
    )


def render_package_section(ev: PackageModernEval) -> str:
    """Render the modern evaluation section for one package."""
    lines = [
        f"## Package: `{ev.package_name}`",
        f"**Role:** {ev.role}  ",
        f"**ROS1 findings in this package:** {ev.ros1_pattern_count}  ",
        f"",
    ]

    if ev.decision_gates:
        lines += ["### Prerequisites (must resolve before this package is touched)", ""]
        for g in ev.decision_gates:
            lines.append(f"- {g}")
        lines.append("")

    if ev.modern_findings:
        lines += ["### Modern architecture opportunities", ""]
        by_cat: Dict[str, List[ModernFinding]] = {}
        for f in ev.modern_findings:
            by_cat.setdefault(f.category, []).append(f)
        cat_labels = {
            "ROS2_ARCH":"ROS2 Architecture", "MIDDLEWARE":"Middleware",
            "NAVIGATION":"Navigation & Planning", "AI_ML":"AI / ML / Perception",
            "HARDWARE":"Hardware Interface", "OBSERVABILITY":"Observability",
            "REALTIME":"Real-time", "DEVOPS":"DevOps & CI/CD",
        }
        for cat, findings in by_cat.items():
            lines.append(f"#### {cat_labels.get(cat, cat)}")
            for f in findings:
                effort_icon = "🔴" if f.effort=="HIGH" else "🟡" if f.effort=="MEDIUM" else "🟢"
                type_icon = {"DECISION":"🔷","MIGRATION":"🔄","MODERNISATION":"🔧","ADDITION":"✦"}.get(f.change_type,"•")
                lines += [
                    f"",
                    f"**{type_icon} {f.area}**  ",
                    f"Technology: `{f.technology}`  ",
                    f"Effort: {effort_icon} {f.effort} · Priority: {f.priority}  ",
                    f"",
                    f"{f.rationale}",
                    f"",
                    f"Files affected: " + " · ".join(f"`{fi}`" for fi in f.files_affected[:3]),
                    f"",
                ]

    if ev.sequenced_steps:
        lines += ["### Sequenced change plan for this package", "",
                  "| Phase | Step | Title | Type | Effort | Depends on |",
                  "|-------|------|-------|------|--------|------------|"]
        for s in ev.sequenced_steps:
            type_icon = {"DECISION":"🔷","MIGRATION":"🔄","MODERNISATION":"🔧","ADDITION":"✦"}.get(s.change_type,"•")
            deps = ", ".join(s.depends_on[:2]) if s.depends_on else "—"
            lines.append(f"| {s.phase} | {s.step} | {s.title} | {type_icon} {s.change_type} | {s.effort_days} | {deps} |")
        lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    print("modern_evaluator.py — import and use evaluate_package()")
