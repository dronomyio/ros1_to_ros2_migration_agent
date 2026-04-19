"""
error_parser.py
===============
Parses colcon build output into structured errors that the
migration agent can act on.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum

class ErrorType(Enum):
    COMPILE_ERROR    = "compile_error"
    LINKER_ERROR     = "linker_error"
    CMAKE_ERROR      = "cmake_error"
    MISSING_INCLUDE  = "missing_include"
    MISSING_SYMBOL   = "missing_symbol"
    TYPE_ERROR       = "type_error"
    API_MISMATCH     = "api_mismatch"
    UNKNOWN          = "unknown"

@dataclass
class BuildError:
    package: str
    file: Optional[str]
    line: Optional[int]
    column: Optional[int]
    error_type: ErrorType
    message: str
    context_lines: List[str] = field(default_factory=list)
    suggested_fix: Optional[str] = None

    def to_prompt_block(self) -> str:
        loc = f"{self.file}:{self.line}" if self.file else self.package
        ctx = "\n".join(self.context_lines) if self.context_lines else ""
        return f"""ERROR in {loc}
Type: {self.error_type.value}
Message: {self.message}
{f'Context:{chr(10)}{ctx}' if ctx else ''}"""

@dataclass
class BuildResult:
    package: str
    success: bool
    errors: List[BuildError] = field(default_factory=list)
    warnings: int = 0
    raw_output: str = ""
    duration_seconds: float = 0.0

    @property
    def error_count(self) -> int:
        return len(self.errors)

    @property
    def is_clean(self) -> bool:
        return self.success and self.error_count == 0

# ── Patterns ──────────────────────────────────────────────────────────────────

# GCC/Clang: file.cpp:10:5: error: message
CPP_ERROR_RE = re.compile(
    r'([^\s:]+\.(?:cpp|cc|h|hpp|cxx)):(\d+):(\d+):\s*(error|fatal error):\s*(.+)'
)
# CMake error
CMAKE_ERROR_RE = re.compile(
    r'CMake Error(?:\s+at\s+([^\s:]+):(\d+))?\s*[:\(]\s*(.+)'
)
# Missing include
MISSING_INCLUDE_RE = re.compile(
    r"fatal error:\s+'?([^']+)'?\s+file not found|"
    r"cannot open source file\s+\"([^\"]+)\""
)
# Undefined symbol/reference
UNDEFINED_RE = re.compile(
    r"undefined reference to\s+`([^']+)'|"
    r"error: use of undeclared identifier '([^']+)'"
)
# ROS1 remnant patterns (common migration errors)
ROS1_REMNANTS = [
    (re.compile(r'ros::NodeHandle'),        "NodeHandle not migrated — replace with rclcpp::Node"),
    (re.compile(r'#include\s*<ros/ros\.h>'), "ros/ros.h not migrated — replace with rclcpp/rclcpp.hpp"),
    (re.compile(r'ROS_INFO\b'),              "ROS_INFO macro not migrated — replace with RCLCPP_INFO(get_logger(), ...)"),
    (re.compile(r'ros::Publisher\b'),        "ros::Publisher not migrated — use rclcpp::Publisher<T>::SharedPtr"),
    (re.compile(r'catkin'),                  "catkin remnant in build system — check CMakeLists.txt"),
    (re.compile(r'ros::Time\b'),             "ros::Time not migrated — use rclcpp::Time or node->now()"),
    (re.compile(r'nodelet::Nodelet'),        "Nodelet class not migrated — use rclcpp::Node"),
]

def parse_colcon_output(package: str, output: str) -> BuildResult:
    """Parse raw colcon build output into structured BuildResult."""
    result = BuildResult(package=package, raw_output=output,
                         success="colcon build successful" in output.lower()
                                  or "finished" in output.lower()
                                  and "error" not in output.lower())

    lines = output.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]

        # C++ compiler error
        m = CPP_ERROR_RE.search(line)
        if m:
            filepath, lineno, col, _, msg = m.groups()
            ctx = lines[max(0,i-1):i+3]
            etype = _classify_error(msg, filepath)
            fix = _suggest_fix(msg, filepath)
            result.errors.append(BuildError(
                package=package, file=filepath,
                line=int(lineno), column=int(col),
                error_type=etype, message=msg.strip(),
                context_lines=ctx, suggested_fix=fix,
            ))
            i += 1
            continue

        # CMake error
        m = CMAKE_ERROR_RE.search(line)
        if m:
            cmake_file, cmake_line, msg = m.groups()
            result.errors.append(BuildError(
                package=package, file=cmake_file,
                line=int(cmake_line) if cmake_line else None, column=None,
                error_type=ErrorType.CMAKE_ERROR, message=msg.strip(),
                suggested_fix=_suggest_fix(msg, cmake_file or "CMakeLists.txt"),
            ))
            i += 1
            continue

        # Count warnings
        if "warning:" in line.lower():
            result.warnings += 1

        i += 1

    # If no structured errors found but output has errors, add a raw error
    if not result.errors and not result.success:
        # Look for any line with "error:"
        for line in lines:
            if "error:" in line.lower() and len(line.strip()) > 10:
                result.errors.append(BuildError(
                    package=package, file=None, line=None, column=None,
                    error_type=ErrorType.UNKNOWN, message=line.strip(),
                ))
                if len(result.errors) >= 20:  # cap
                    break

    result.success = len(result.errors) == 0
    return result


def _classify_error(msg: str, filepath: str = "") -> ErrorType:
    msg_lower = msg.lower()
    if "no such file" in msg_lower or "file not found" in msg_lower or "cannot open" in msg_lower:
        return ErrorType.MISSING_INCLUDE
    if "undefined reference" in msg_lower or "undefined identifier" in msg_lower:
        return ErrorType.MISSING_SYMBOL
    if "no member named" in msg_lower or "no type named" in msg_lower:
        return ErrorType.TYPE_ERROR
    if "cannot convert" in msg_lower or "no matching function" in msg_lower:
        return ErrorType.API_MISMATCH
    if filepath and "CMakeLists" in filepath:
        return ErrorType.CMAKE_ERROR
    return ErrorType.COMPILE_ERROR


def _suggest_fix(msg: str, filepath: str = "") -> Optional[str]:
    """Quick heuristic fix suggestions for common ROS2 migration errors."""
    msg_lower = msg.lower()

    if "rclcpp/rclcpp.hpp" in msg and "no such file" in msg_lower:
        return "Install rclcpp: add rclcpp to find_package in CMakeLists.txt"
    if "ros/ros.h" in msg:
        return "#include <ros/ros.h> → #include <rclcpp/rclcpp.hpp>"
    if "nodelet/nodelet.h" in msg:
        return "#include <nodelet/nodelet.h> → #include <rclcpp/rclcpp.hpp>"
    if "tf/" in msg:
        return "#include <tf/...> → #include <tf2_ros/...> or #include <tf2/LinearMath/...>"
    if "catkin" in msg_lower:
        return "catkin remnant — check CMakeLists.txt and package.xml"
    if "ros::nodehandle" in msg_lower:
        return "ros::NodeHandle → use node (this) directly — rclcpp::Node methods"
    if "ros::publisher" in msg_lower:
        return "ros::Publisher → rclcpp::Publisher<T>::SharedPtr via create_publisher<T>()"
    if "actionlib" in msg_lower:
        return "actionlib → rclcpp_action — update include and server/client types"
    if "dynamic_reconfigure" in msg_lower:
        return "dynamic_reconfigure → rclcpp parameters — declare_parameter<T>()"
    if "ament_cmake" in msg_lower and "not found" in msg_lower:
        return "ament_cmake not found — add to CMakeLists.txt: find_package(ament_cmake REQUIRED)"

    return None


def summarize_results(results: List[BuildResult]) -> str:
    """Human-readable summary of build results across all packages."""
    total = len(results)
    passed = sum(1 for r in results if r.success)
    failed = total - passed
    total_errors = sum(r.error_count for r in results)

    lines = [
        f"Build summary: {passed}/{total} packages passed, {failed} failed, {total_errors} errors",
        "",
    ]

    for r in results:
        status = "✅ PASS" if r.success else f"❌ FAIL ({r.error_count} errors)"
        lines.append(f"  {r.package:40s} {status}")
        if not r.success:
            for e in r.errors[:3]:
                loc = f"{e.file}:{e.line}" if e.file else "?"
                lines.append(f"      {loc}: {e.message[:80]}")
            if r.error_count > 3:
                lines.append(f"      ... and {r.error_count - 3} more errors")

    return "\n".join(lines)
