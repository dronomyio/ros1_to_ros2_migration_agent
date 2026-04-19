"""
build_agent.py
==============
Runs colcon build for a set of packages, parses errors,
and feeds structured error reports back to the migration agent
for the eval-correct loop.
"""
from __future__ import annotations
import os, subprocess, time, logging
from pathlib import Path
from typing import List, Optional
from error_parser import BuildResult, BuildError, ErrorType, parse_colcon_output

logger = logging.getLogger(__name__)


class BuildAgent:
    """
    Runs colcon builds and parses results.
    Communicates with MigrationAgent to close the eval-correct loop.
    """

    def __init__(self, workspace: str, ros_distro: str = "humble"):
        self.workspace  = Path(workspace)
        self.ros_distro = ros_distro
        self.src_dir    = self.workspace / "src"
        self.build_dir  = self.workspace / "build"
        self.install_dir= self.workspace / "install"
        self.src_dir.mkdir(parents=True, exist_ok=True)

    def build_packages(self, packages: List[str],
                        timeout: int = 600) -> List[BuildResult]:
        """
        Build a list of packages with colcon.
        Returns one BuildResult per package.
        """
        results = []
        for pkg in packages:
            result = self._build_one(pkg, timeout)
            results.append(result)
            if not result.success:
                logger.warning(f"[BUILD] {pkg} FAILED — {result.error_count} errors")
            else:
                logger.info(f"[BUILD] {pkg} ✅ passed")
        return results

    def build_phase(self, packages: List[str],
                     timeout: int = 600) -> List[BuildResult]:
        """Build all packages in a phase together (faster than one-by-one)."""
        pkg_args = " ".join(packages)
        cmd = self._colcon_cmd(packages)
        logger.info(f"[BUILD PHASE] Building: {pkg_args}")
        start = time.time()

        try:
            proc = subprocess.run(
                cmd, shell=True, capture_output=True, text=True,
                timeout=timeout, cwd=self.workspace,
            )
            output = proc.stdout + proc.stderr
            elapsed = time.time() - start
        except subprocess.TimeoutExpired:
            return [BuildResult(p, False, raw_output="TIMEOUT",
                                errors=[BuildError(p, None, None, None,
                                        ErrorType.UNKNOWN, "Build timeout")])
                    for p in packages]
        except Exception as e:
            return [BuildResult(p, False, errors=[BuildError(p, None, None, None,
                                ErrorType.UNKNOWN, str(e))]) for p in packages]

        # Parse per-package from combined output
        results = []
        for pkg in packages:
            # Extract section for this package
            pkg_output = self._extract_pkg_output(output, pkg)
            r = parse_colcon_output(pkg, pkg_output or output)
            r.duration_seconds = elapsed / len(packages)
            results.append(r)

        return results

    def _build_one(self, package: str, timeout: int) -> BuildResult:
        cmd = self._colcon_cmd([package])
        start = time.time()
        try:
            proc = subprocess.run(
                cmd, shell=True, capture_output=True, text=True,
                timeout=timeout, cwd=self.workspace,
            )
            output = proc.stdout + proc.stderr
            r = parse_colcon_output(package, output)
            r.duration_seconds = time.time() - start
            return r
        except subprocess.TimeoutExpired:
            return BuildResult(package, False, raw_output="TIMEOUT",
                               errors=[BuildError(package, None, None, None,
                                       ErrorType.UNKNOWN, "Build timeout")])
        except Exception as e:
            return BuildResult(package, False,
                               errors=[BuildError(package, None, None, None,
                                       ErrorType.UNKNOWN, str(e))])

    def _colcon_cmd(self, packages: List[str]) -> str:
        source = f"source /opt/ros/{self.ros_distro}/setup.bash"
        pkg_select = " ".join(f"--packages-select {p}" for p in packages)
        return (
            f"{source} && "
            f"colcon build {pkg_select} "
            f"--cmake-args -DCMAKE_BUILD_TYPE=RelWithDebInfo "
            f"2>&1"
        )

    def _extract_pkg_output(self, output: str, package: str) -> Optional[str]:
        """Extract the build output section for a specific package."""
        lines = output.splitlines()
        in_pkg = False
        pkg_lines = []
        for line in lines:
            if f"--- stderr: {package}" in line or f"Starting >>> {package}" in line:
                in_pkg = True
            if in_pkg:
                pkg_lines.append(line)
            if in_pkg and (f"Finished <<< {package}" in line or
                           f"Failed <<< {package}" in line):
                break
        return "\n".join(pkg_lines) if pkg_lines else None


def is_ros1_package(workspace: str, package: str) -> bool:
    """Check if package still uses catkin (ROS1) build system."""
    from pathlib import Path
    for pkg_xml in Path(workspace).rglob("package.xml"):
        if package in str(pkg_xml.parent):
            content = pkg_xml.read_text()
            return "catkin" in content
    return False

def check_package_built(workspace: str, package: str) -> bool:
    """Check if colcon actually built the package by checking for artifacts."""
    from pathlib import Path
    install = Path(workspace) / "install" / package
    build_dir = Path(workspace) / "build" / package
    return install.exists() or build_dir.exists()
