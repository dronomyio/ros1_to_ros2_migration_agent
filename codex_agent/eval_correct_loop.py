"""
eval_correct_loop.py
====================
The core eval-correct loop.

For each package:
  1. Build → parse errors
  2. If errors: send errors + file content to Codex → get fix → apply
  3. Rebuild → check if errors reduced
  4. Repeat up to MAX_ITERATIONS
  5. Stop when: errors==0, or no improvement, or max iterations hit
  6. Write human evaluation report
"""
from __future__ import annotations
import os, json, time, logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional
from datetime import datetime

from error_parser import BuildResult, BuildError, ErrorType
from build_agent import BuildAgent
from migration_agent import MigrationAgent

logger = logging.getLogger(__name__)

MAX_ITERATIONS            = int(os.getenv("MAX_ITERATIONS", "5"))
ERROR_REDUCTION_THRESHOLD = float(os.getenv("ERROR_REDUCTION_THRESHOLD", "0.3"))
OPENAI_API_KEY            = os.getenv("OPENAI_API_KEY", "")
CODEX_MODEL               = os.getenv("CODEX_MODEL", "gpt-4o")


@dataclass
class IterationResult:
    iteration: int
    package: str
    errors_before: int
    errors_after: int
    files_patched: int
    duration_seconds: float
    stopped_reason: str = ""

    @property
    def error_reduction_pct(self) -> float:
        if self.errors_before == 0: return 100.0
        return (self.errors_before - self.errors_after) / self.errors_before * 100

    @property
    def improved(self) -> bool:
        return self.errors_after < self.errors_before


@dataclass
class PackageReport:
    package: str
    repo: str
    phase: int
    initial_errors: int
    final_errors: int
    iterations: List[IterationResult] = field(default_factory=list)
    final_errors_detail: List[str] = field(default_factory=list)
    ready_for_review: bool = False

    @property
    def status(self) -> str:
        if self.final_errors == 0:
            return "CLEAN"
        if self.initial_errors > 0 and self.final_errors < self.initial_errors:
            pct = (self.initial_errors - self.final_errors) / self.initial_errors * 100
            return f"PARTIAL ({pct:.0f}% reduction, {self.final_errors} remaining)"
        return "UNCHANGED"


class EvalCorrectLoop:
    def __init__(self, workspace: str, repos_base: str,
                 annotations_path: str, reports_dir: str,
                 ros_distro: str = "humble", dry_run: bool = False):
        self.workspace        = Path(workspace)
        self.repos_base       = Path(repos_base)
        self.annotations_path = Path(annotations_path)
        self.reports_dir      = Path(reports_dir)
        self.ros_distro       = ros_distro
        self.dry_run          = dry_run
        self.build_agent      = BuildAgent(str(workspace), ros_distro)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    def run(self) -> List[PackageReport]:
        from build_sequencer import get_phases, REPO_AGENTS

        logger.info("=" * 60)
        logger.info("  CODEX MIGRATION AGENT — Eval-Correct Loop")
        logger.info(f"  Workspace: {self.workspace}")
        logger.info(f"  Max iterations per package: {MAX_ITERATIONS}")
        logger.info("=" * 60)

        all_reports: List[PackageReport] = []
        phases = get_phases()

        for phase_num in sorted(phases.keys()):
            if phase_num >= 6:  # SMACH blocked — skip
                logger.info(f"Phase {phase_num} skipped — SMACH requires architecture decision")
                continue

            pkgs = phases[phase_num]
            logger.info(f"\nPHASE {phase_num}: {[p.name for p in pkgs]}")

            phase_failed = False
            for pkg_spec in pkgs:
                if phase_num == 0 and phase_failed:
                    logger.error("Message package failed — skipping rest of phase 0")
                    break
                report = self._process_package(pkg_spec)
                all_reports.append(report)
                if phase_num == 0 and not report.ready_for_review:
                    phase_failed = True

        self._write_reports(all_reports)
        return all_reports

    def _process_package(self, pkg_spec) -> PackageReport:
        from build_sequencer import REPO_AGENTS
        pkg_name = pkg_spec.name
        repo     = pkg_spec.repo
        agent_id = REPO_AGENTS.get(repo, "agent_unknown")

        logger.info(f"\n[{agent_id}] {pkg_name}")

        report = PackageReport(package=pkg_name, repo=repo,
                               phase=pkg_spec.phase,
                               initial_errors=0, final_errors=0)

        # Check if still ROS1 (catkin) — apply migrations first
        from pathlib import Path
        is_ros1 = False
        for pkg_xml in Path(str(self.repos_base)).rglob("package.xml"):
            if pkg_name in str(pkg_xml.parent):
                if "catkin" in pkg_xml.read_text():
                    is_ros1 = True
                break

        if not is_ros1:
            # Already migrated — check if it builds
            results = self.build_agent.build_packages([pkg_name])
            build   = results[0] if results else None
            if build and build.success:
                logger.info(f"  Already clean ✅")
                report.ready_for_review = True
                return report
        else:
            logger.info(f"  ROS1 package detected — applying annotations patches first")
            build = None

        initial_errors = build.error_count if build else 99
        report.initial_errors = initial_errors
        logger.info(f"  Initial errors: {initial_errors}")

        migration_agent = MigrationAgent(
            agent_id=agent_id, repo_name=repo,
            repo_path=str(self.workspace / "src"),
            annotations_path=str(self.annotations_path),
            workspace_path=str(self.workspace / "src"),
            # workspace src is flattened — packages are directly under src/
            dry_run=self.dry_run,
        )

        current_errors = initial_errors
        current_build  = build

        # Apply annotation patches before first build
        if is_ros1:
            ar = migration_agent.apply_patches(packages=[pkg_name])
            logger.info(f"  Applied patches to {ar.files_changed} files")

        for iteration in range(1, MAX_ITERATIONS + 1):
            logger.info(f"  Iteration {iteration}/{MAX_ITERATIONS}, errors: {current_errors}")
            iter_start = time.time()

            files_patched = self._fix_errors(agent_id, pkg_name, current_build, migration_agent)

            results    = self.build_agent.build_packages([pkg_name])
            new_build  = results[0] if results else None
            new_errors = new_build.error_count if new_build else current_errors

            stopped = ""
            if new_errors == 0:
                stopped = "clean"
                report.ready_for_review = True
                logger.info(f"  ✅ CLEAN after {iteration} iterations")
            elif current_errors > 0:
                improvement = (current_errors - new_errors) / current_errors
                if improvement < ERROR_REDUCTION_THRESHOLD:
                    stopped = "no_improvement"
                    logger.warning(f"  Stopping — improvement {improvement:.1%} below threshold")
            if iteration == MAX_ITERATIONS and not stopped:
                stopped = "max_iterations"

            report.iterations.append(IterationResult(
                iteration=iteration,
                package=pkg_name,
                errors_before=current_errors,
                errors_after=new_errors,
                files_patched=files_patched,
                duration_seconds=time.time() - iter_start,
                stopped_reason=stopped,
            ))

            current_errors = new_errors
            current_build  = new_build
            if stopped: break

        report.final_errors = current_errors
        if current_build and current_build.errors:
            report.final_errors_detail = [
                f"{e.file}:{e.line}: {e.message}"
                for e in current_build.errors[:20]
            ]
        if not report.ready_for_review:
            report.ready_for_review = current_errors < initial_errors

        return report

    def _fix_errors(self, agent_id: str, package: str,
                    build: Optional[BuildResult],
                    agent: MigrationAgent) -> int:
        if not build or not build.errors:
            return 0

        by_file: Dict[str, List[BuildError]] = {}
        for e in build.errors:
            by_file.setdefault(e.file or f"__cmake_{package}", []).append(e)

        patched = 0
        for filepath, errors in by_file.items():
            if filepath.startswith("__cmake_"):
                if self._fix_cmake(agent_id, package, errors, agent):
                    patched += 1
                continue

            full_path = self._resolve(filepath, agent)
            if not full_path:
                continue

            fixed = self._codex_fix(full_path, errors)
            if fixed:
                if not self.dry_run:
                    agent._write_patch(full_path, fixed)
                patched += 1
                logger.info(f"  Fixed: {filepath}")

        return patched

    def _codex_fix(self, path: Path, errors: List[BuildError]) -> Optional[str]:
        if not OPENAI_API_KEY:
            return None
        try:
            content = path.read_text(errors="replace")
        except Exception:
            return None

        error_text = "\n".join([
            f"Line {e.line or '?'}: {e.message}"
            + (f"\n  Fix: {e.suggested_fix}" if e.suggested_fix else "")
            for e in errors
        ])

        prompt = f"""Fix the following ROS1→ROS2 migration compiler errors in this file.

File: {path.name}
Errors:
{error_text}

File content:
```
{content[:10000]}
```

Return ONLY the corrected file. No markdown, no explanation. Fix ONLY the listed errors."""

        try:
            import urllib.request, json as _j
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=_j.dumps({
                    "model": CODEX_MODEL, "max_completion_tokens": 16000,
                    "messages": [{"role": "user", "content": prompt}],
                }).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": f"Bearer {OPENAI_API_KEY}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = _j.loads(resp.read())
                text = data["choices"][0]["message"]["content"]
                lines = text.splitlines()
                if lines and lines[0].startswith("```"):  lines = lines[1:]
                if lines and lines[-1].startswith("```"): lines = lines[:-1]
                return "\n".join(lines)
        except Exception as e:
            logger.error(f"Codex fix error: {e}")
            return None

    def _fix_cmake(self, agent_id: str, package: str,
                   errors: List[BuildError], agent: MigrationAgent) -> bool:
        for root in [agent.repo_path, agent.workspace_path / agent.repo_name]:
            for cmake in Path(root).rglob("CMakeLists.txt"):
                if package in str(cmake.parent):
                    fixed = self._codex_fix(cmake, errors)
                    if fixed and not self.dry_run:
                        agent._write_patch(cmake, fixed)
                        return True
        return False

    def _resolve(self, filepath: str, agent: MigrationAgent) -> Optional[Path]:
        for base in [agent.repo_path, agent.workspace_path / agent.repo_name]:
            p = Path(base) / filepath
            if p.exists(): return p
        if Path(filepath).exists(): return Path(filepath)
        return None

    def _write_reports(self, reports: List[PackageReport]):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")

        md = self._render_md(reports)
        (self.reports_dir / "codex_migration_report.md").write_text(md)

        json_data = {"generated_at": datetime.now().isoformat(), "packages": [
            {"package": r.package, "repo": r.repo, "phase": r.phase,
             "status": r.status, "initial_errors": r.initial_errors,
             "final_errors": r.final_errors, "ready_for_review": r.ready_for_review,
             "iterations": len(r.iterations),
             "remaining_errors": r.final_errors_detail}
            for r in reports
        ]}
        (self.reports_dir / f"codex_run_{ts}.json").write_text(
            json.dumps(json_data, indent=2))

        logger.info(f"\nReports written to {self.reports_dir}/")

    def _render_md(self, reports: List[PackageReport]) -> str:
        clean   = [r for r in reports if r.final_errors == 0]
        partial = [r for r in reports if 0 < r.final_errors < r.initial_errors]
        failed  = [r for r in reports if r.final_errors >= r.initial_errors and r.initial_errors > 0]

        lines = [
            "# Codex Migration Agent — Human Evaluation Report",
            "",
            f"> **Generated:** {datetime.now().isoformat()}",
            f"> **Purpose:** Human review of AI-generated ROS2 migrations.",
            f"> **Review:** diffs for clean packages, remaining errors for partial packages.",
            "",
            "## Summary",
            "",
            "| Status | Packages |",
            "|--------|---------|",
            f"| ✅ Clean (0 errors) | {len(clean)} |",
            f"| ⚠️  Partial improvement | {len(partial)} |",
            f"| ❌ No improvement | {len(failed)} |",
            f"| **Total** | **{len(reports)}** |",
            "",
        ]

        for phase in sorted(set(r.phase for r in reports)):
            lines.append(f"## Phase {phase}")
            lines.append("")
            for r in [x for x in reports if x.phase == phase]:
                icon = "✅" if r.final_errors == 0 else "⚠️" if r.ready_for_review else "❌"
                lines += [
                    f"### {icon} `{r.package}`",
                    f"**Status:** {r.status}  ",
                    f"**Errors:** {r.initial_errors} → {r.final_errors}  ",
                    f"**Iterations:** {len(r.iterations)}  ",
                    "",
                ]
                if r.iterations:
                    lines += ["| Iter | Before | After | Reduction | Patched | Stop |",
                              "|------|--------|-------|-----------|---------|------|"]
                    for it in r.iterations:
                        lines.append(f"| {it.iteration} | {it.errors_before} | {it.errors_after} "
                                     f"| {it.error_reduction_pct:.0f}% | {it.files_patched} | {it.stopped_reason} |")
                    lines.append("")

                if r.final_errors_detail:
                    lines.append("**Remaining errors:**")
                    for e in r.final_errors_detail[:8]:
                        lines.append(f"- `{e}`")
                    lines.append("")

        lines += ["---",
                  "## Human review checklist",
                  "",
                  "- [ ] Review diffs for all ✅ clean packages",
                  "- [ ] Run unit tests: `colcon test --packages-select <pkg>`",
                  "- [ ] Check ⚠️ partial packages — manually fix remaining errors",
                  "- [ ] ❌ failed packages — review error list, check architecture decisions",
                  "- [ ] Commit approved packages to `ros2-migration` branch",
                  "",
                  "*Generated by codex_migration_agent — dronomy.io / Vectorblock*"]
        return "\n".join(lines)
