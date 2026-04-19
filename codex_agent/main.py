#!/usr/bin/env python3
"""
main.py — Codex Migration Agent Orchestrator
=============================================
Entry point. Wires all 4 agents together and runs the full pipeline.

Usage:
  python3 main.py [--dry-run] [--phase 0] [--package kr_mav_msgs] [--max-iter 5]

Environment variables:
  OPENAI_API_KEY        required
  CODEX_MODEL           default: gpt-4o
  WORKSPACE             default: /workspace/ros2_ws
  REPOS_BASE            default: /repos
  ANNOTATIONS_PATH      default: /app/reports/annotations.json
  REPORTS_DIR           default: /app/reports
  ROS_DISTRO            default: humble
  MAX_ITERATIONS        default: 5
  ERROR_REDUCTION_THRESHOLD  default: 0.3  (30% improvement required to continue)
"""
import os, sys, argparse, logging
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# Add codex_agent dir to path
sys.path.insert(0, str(Path(__file__).parent))


def main():
    parser = argparse.ArgumentParser(description="Codex Migration Agent")
    parser.add_argument("--dry-run",   action="store_true",
                        help="Show what would be patched without writing files")
    parser.add_argument("--phase",     type=int, default=None,
                        help="Run only a specific phase (0=msgs, 1=drivers, etc)")
    parser.add_argument("--package",   type=str, default=None,
                        help="Run for a single package only")
    parser.add_argument("--max-iter",  type=int, default=None,
                        help="Override MAX_ITERATIONS")
    parser.add_argument("--list",      action="store_true",
                        help="List all packages and their phases, then exit")
    args = parser.parse_args()

    if args.max_iter:
        os.environ["MAX_ITERATIONS"] = str(args.max_iter)

    # Config from environment
    workspace        = os.getenv("WORKSPACE",        "/workspace/ros2_ws")
    repos_base       = os.getenv("REPOS_BASE",       "/repos")
    annotations_path = os.getenv("ANNOTATIONS_PATH", "/app/reports/annotations.json")
    reports_dir      = os.getenv("REPORTS_DIR",      "/app/reports")
    ros_distro       = os.getenv("ROS_DISTRO",        "humble")
    dry_run          = args.dry_run or os.getenv("DRY_RUN", "").lower() in ("1","true","yes")

    # Validate
    if not Path(annotations_path).exists():
        logger.error(f"annotations.json not found at {annotations_path}")
        logger.error("Complete human review in the UI first, then run this agent.")
        sys.exit(1)

    if not os.getenv("OPENAI_API_KEY"):
        logger.error("OPENAI_API_KEY not set")
        sys.exit(1)

    from build_sequencer import get_build_order, get_phases, BUILD_SEQUENCE

    if args.list:
        print("\nPackage build sequence:")
        for pkg in get_build_order():
            print(f"  Phase {pkg.phase}  {pkg.name:40s}  [{pkg.repo}]")
        return

    # Print config
    logger.info(f"Workspace:         {workspace}")
    logger.info(f"Repos base:        {repos_base}")
    logger.info(f"Annotations:       {annotations_path}")
    logger.info(f"Reports dir:       {reports_dir}")
    logger.info(f"ROS distro:        {ros_distro}")
    logger.info(f"Dry run:           {dry_run}")
    logger.info(f"Max iterations:    {os.getenv('MAX_ITERATIONS', '5')}")
    logger.info(f"Codex model:       {os.getenv('CODEX_MODEL', 'gpt-4o')}")

    from eval_correct_loop import EvalCorrectLoop
    loop = EvalCorrectLoop(
        workspace=workspace,
        repos_base=repos_base,
        annotations_path=annotations_path,
        reports_dir=reports_dir,
        ros_distro=ros_distro,
        dry_run=dry_run,
    )

    # Package filter
    if args.package:
        pkg_specs = [p for p in BUILD_SEQUENCE if p.name == args.package]
        if not pkg_specs:
            logger.error(f"Package '{args.package}' not found in build sequence")
            sys.exit(1)
        reports = [loop._process_package(pkg_specs[0])]
    elif args.phase is not None:
        phases = get_phases()
        pkg_specs = phases.get(args.phase, [])
        if not pkg_specs:
            logger.error(f"Phase {args.phase} not found")
            sys.exit(1)
        reports = [loop._process_package(p) for p in pkg_specs]
    else:
        reports = loop.run()

    loop._write_reports(reports)

    # Print final summary
    clean   = sum(1 for r in reports if r.final_errors == 0)
    partial = sum(1 for r in reports if 0 < r.final_errors < r.initial_errors)
    failed  = sum(1 for r in reports if r.final_errors >= r.initial_errors and r.initial_errors > 0)
    print(f"\n{'='*50}")
    print(f"  COMPLETE")
    print(f"  ✅ Clean:   {clean}")
    print(f"  ⚠️  Partial: {partial}")
    print(f"  ❌ Failed:  {failed}")
    print(f"  Report:    {reports_dir}/codex_migration_report.md")
    print(f"{'='*50}\n")


if __name__ == "__main__":
    main()
