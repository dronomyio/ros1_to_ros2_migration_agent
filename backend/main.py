"""
backend/main.py — ROS1→ROS2 Migration UI API  v2
=================================================
Serves all reports automatically. No manual file copying needed.
Drop zips in zips/ → docker compose up → open http://localhost:3000
"""
from __future__ import annotations
import json, os, subprocess
from pathlib import Path
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
import httpx

# ── Config ────────────────────────────────────────────────────────────────────
REPORTS_DIR   = Path(os.getenv("REPORTS_DIR",  "/app/reports"))
REPOS_DIR     = Path(os.getenv("REPOS_DIR",    "/repos"))
AGENT_SCRIPT  = Path(os.getenv("AGENT_SCRIPT", "/app/agent/ros1_analyzer.py"))
MOD_SCRIPT    = Path(os.getenv("MOD_SCRIPT",   "/app/agent/modern_evaluator.py"))
ANNOTATIONS_F = REPORTS_DIR / "annotations.json"
ANTHROPIC_KEY = os.getenv("ANTHROPIC_API_KEY", "")

REPO_NAMES = [
    "kr_autonomous_flight-master-2",
    "kr_mav_control-master",
    "msckf_vio-master",
    "ublox-master",
]

# Maps report type → filename pattern
REPORT_TYPES = {
    "evaluation":   "{repo}_evaluation.md",       # new full evaluation
    "migration":    "{repo}_ros2_migration.md",   # legacy ROS1→ROS2 scan
    "master_eval":  "MASTER_EVALUATION.md",
    "master_feas":  "MASTER_FEASIBILITY_REPORT.md",
}

app = FastAPI(title="ROS1→ROS2 Migration API", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

# ── Helpers ───────────────────────────────────────────────────────────────────

def load_annotations() -> dict:
    return json.loads(ANNOTATIONS_F.read_text()) if ANNOTATIONS_F.exists() else {}

def save_annotations(data: dict):
    ANNOTATIONS_F.write_text(json.dumps(data, indent=2))

def load_json(repo: str) -> dict:
    p = REPORTS_DIR / f"{repo}_data.json"
    if not p.exists():
        raise HTTPException(404, f"No data for {repo}. Run analysis first.")
    return json.loads(p.read_text())

def repo_status(repo: str, data: dict, annotations: dict) -> dict:
    findings = data.get("source_findings", [])
    high     = sum(1 for f in findings if f["severity"] == "HIGH")
    medium   = sum(1 for f in findings if f["severity"] == "MEDIUM")
    ann      = annotations.get(repo, {})
    done     = sum(1 for v in ann.values() if v.get("status") == "done")
    skip     = sum(1 for v in ann.values() if v.get("status") == "skip")

    # Detect which reports exist
    reports_available = {}
    for rtype, pattern in REPORT_TYPES.items():
        if "{repo}" in pattern:
            reports_available[rtype] = (REPORTS_DIR / pattern.format(repo=repo)).exists()
        else:
            reports_available[rtype] = (REPORTS_DIR / pattern).exists()

    return {
        "repo":              repo,
        "packages":          len(data.get("packages", [])),
        "high":              high,
        "medium":            medium,
        "total":             high + medium,
        "launch_files":      len(data.get("launch_files", [])),
        "cmake_files":       len(data.get("cmake_files", [])),
        "effort":            data.get("effort_estimate", ""),
        "priority":          data.get("migration_priority", ""),
        "scan_time":         data.get("scan_time", ""),
        "annotated_done":    done,
        "annotated_skip":    skip,
        "report_ready":      True,
        "reports_available": reports_available,
    }

# ── Core routes ───────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {"service": "ROS1→ROS2 Migration API", "version": "2.0.0"}

@app.get("/api/summary")
def get_summary():
    annotations = load_annotations()
    repos = []
    for repo in REPO_NAMES:
        try:
            data = load_json(repo)
            repos.append(repo_status(repo, data, annotations))
        except HTTPException:
            # Report not yet generated
            repos.append({
                "repo": repo, "report_ready": False,
                "reports_available": {k: False for k in REPORT_TYPES},
            })
    return {"repos": repos, "generated_at": datetime.now().isoformat()}

# ── Report serving — markdown files served directly ───────────────────────────

@app.get("/api/reports/{repo}/markdown/{report_type}")
def get_markdown(repo: str, report_type: str):
    """Serve a markdown report file for display in the UI."""
    if repo not in REPO_NAMES:
        raise HTTPException(400, f"Unknown repo: {repo}")
    pattern = REPORT_TYPES.get(report_type)
    if not pattern:
        raise HTTPException(400, f"Unknown report type: {report_type}")
    path = REPORTS_DIR / pattern.format(repo=repo)
    if not path.exists():
        raise HTTPException(404, f"{report_type} report not found for {repo}. Run analysis first.")
    return {"content": path.read_text(), "path": str(path), "report_type": report_type}

@app.get("/api/master/{report_type}")
def get_master_markdown(report_type: str):
    """Serve a master report."""
    if report_type == "evaluation":
        path = REPORTS_DIR / "MASTER_EVALUATION.md"
    elif report_type == "feasibility":
        path = REPORTS_DIR / "MASTER_FEASIBILITY_REPORT.md"
    else:
        raise HTTPException(400, f"Unknown master report type: {report_type}")
    if not path.exists():
        raise HTTPException(404, "Master report not found. Run analysis first.")
    return {"content": path.read_text()}

# ── Structured data routes ────────────────────────────────────────────────────

@app.get("/api/reports/{repo}")
def get_report(repo: str):
    if repo not in REPO_NAMES:
        raise HTTPException(400, f"Unknown repo: {repo}")
    data = load_json(repo)
    annotations = load_annotations()
    repo_ann = annotations.get(repo, {})
    for f in data.get("source_findings", []):
        key = f"{f['file']}:{f['line']}:{f['category']}"
        f["annotation"] = repo_ann.get(key, {})
    return data

@app.get("/api/reports/{repo}/findings")
def get_findings(
    repo: str,
    severity: Optional[str] = None,
    file: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
):
    data = load_json(repo)
    annotations = load_annotations()
    repo_ann = annotations.get(repo, {})
    findings = data.get("source_findings", [])

    if severity:  findings = [f for f in findings if f["severity"] == severity.upper()]
    if file:      findings = [f for f in findings if file.lower() in f["file"].lower()]
    if category:  findings = [f for f in findings if category.lower() in f["category"].lower()]

    for f in findings:
        key = f"{f['file']}:{f['line']}:{f['category']}"
        f["annotation"] = repo_ann.get(key, {})

    if status:
        findings = [f for f in findings
                    if f["annotation"].get("status", "pending") == status]

    total = len(findings)
    start = (page - 1) * page_size
    return {"total": total, "page": page,
            "pages": (total + page_size - 1) // page_size,
            "findings": findings[start: start + page_size]}

@app.get("/api/reports/{repo}/files")
def get_files(repo: str):
    data = load_json(repo)
    file_map: dict = {}
    for f in data.get("source_findings", []):
        fn = f["file"]
        if fn not in file_map:
            file_map[fn] = {"file": fn, "high": 0, "medium": 0, "low": 0, "total": 0}
        sev = f["severity"].lower()
        file_map[fn][sev] = file_map[fn].get(sev, 0) + 1
        file_map[fn]["total"] += 1
    return sorted(file_map.values(), key=lambda x: -x["total"])

@app.get("/api/reports/{repo}/packages")
def get_packages(repo: str):
    data = load_json(repo)
    return data.get("packages", [])

# ── Annotations ───────────────────────────────────────────────────────────────

class AnnotationBody(BaseModel):
    repo: str
    file: str
    line: int
    category: str
    status: str
    note: Optional[str] = ""
    instruction: Optional[str] = ""
    context: Optional[str] = ""      # saves the "Context for Claude" input

@app.post("/api/annotations")
def save_annotation(body: AnnotationBody):
    annotations = load_annotations()
    key = f"{body.file}:{body.line}:{body.category}"
    annotations.setdefault(body.repo, {})[key] = {
        "status":      body.status,
        "note":        body.note,
        "instruction": body.instruction,
        "context":     body.context,
        "updated_at":  datetime.now().isoformat(),
    }
    save_annotations(annotations)
    return {"ok": True, "key": key}

@app.get("/api/annotations/{repo}")
def get_annotations(repo: str):
    return load_annotations().get(repo, {})

@app.get("/api/progress")
def get_progress():
    annotations = load_annotations()
    result = {}
    for repo in REPO_NAMES:
        try:
            data = load_json(repo)
            total    = len(data.get("source_findings", []))
            repo_ann = annotations.get(repo, {})
            done     = sum(1 for v in repo_ann.values() if v.get("status") == "done")
            skip     = sum(1 for v in repo_ann.values() if v.get("status") == "skip")
            result[repo] = {"total": total, "done": done, "skip": skip,
                            "remaining": total - done - skip}
        except Exception:
            result[repo] = {"total": 0, "done": 0, "skip": 0, "remaining": 0}
    return result


# ── Bulk annotations ─────────────────────────────────────────────────────────

class BulkAnnotationBody(BaseModel):
    repo: str
    status: str
    instruction: Optional[str] = ""
    note: Optional[str] = ""
    context: Optional[str] = ""
    # Filters — apply to all matching findings
    severity: Optional[str] = None
    category: Optional[str] = None
    file_filter: Optional[str] = None

@app.post("/api/annotations/bulk")
def bulk_annotate(body: BulkAnnotationBody):
    """Mark all findings matching the filters with the given status."""
    data = load_json(body.repo)
    annotations = load_annotations()
    findings = data.get("source_findings", [])

    # Apply same filters as get_findings
    if body.severity:
        findings = [f for f in findings if f["severity"] == body.severity.upper()]
    if body.category:
        findings = [f for f in findings if body.category.lower() in f["category"].lower()]
    if body.file_filter:
        findings = [f for f in findings if body.file_filter.lower() in f["file"].lower()]

    repo_ann = annotations.setdefault(body.repo, {})
    count = 0
    for f in findings:
        key = f"{f['file']}:{f['line']}:{f['category']}"
        repo_ann[key] = {
            "status":      body.status,
            "instruction": body.instruction,
            "note":        body.note,
            "context":     body.context,
            "updated_at":  datetime.now().isoformat(),
            "bulk":        True,
        }
        count += 1

    save_annotations(annotations)
    return {"ok": True, "updated": count, "status": body.status}

# ── Analysis trigger ──────────────────────────────────────────────────────────

analysis_status = {"running": False, "last_run": None, "error": None, "step": ""}

def run_full_analysis():
    """Runs ros1_analyzer.py then modern_evaluator augmentation."""
    analysis_status.update({"running": True, "error": None, "step": "ROS1 scan"})
    try:
        repos = [str(REPOS_DIR / r) for r in REPO_NAMES if (REPOS_DIR / r).exists()]
        if not repos:
            analysis_status["error"] = "No repos found in REPOS_DIR"
            return

        # Step 1 — ROS1 scan (existing agent)
        r1 = subprocess.run(
            ["python3", str(AGENT_SCRIPT), *repos,
             "--output-dir", str(REPORTS_DIR)],
            capture_output=True, text=True, timeout=300,
        )
        if r1.returncode != 0:
            analysis_status["error"] = r1.stderr[:500]
            return

        # Step 2 — Modern evaluator (new module)
        analysis_status["step"] = "Modern evaluation"
        mod_runner = f"""
import sys; sys.path.insert(0,'{AGENT_SCRIPT.parent}')
import ros1_analyzer as v1, modern_evaluator as me
from pathlib import Path
OUT = Path('{REPORTS_DIR}')
repos = {repr(repos)}
for rp in repos:
    repo = Path(rp)
    report = v1.analyze_repo(rp)
    pkg_findings = {{p.name: [] for p in report.packages}}
    for f in report.source_findings:
        for pkg in report.packages:
            if pkg.name in f.file:
                pkg_findings.setdefault(pkg.name,[]).append(f); break
        else:
            pkg_findings.setdefault('_unassigned',[]).append(f)
    lines = [
        f'# Technical Evaluation Report: `{{repo.name}}`','',
        f'> **Generated:** {{report.scan_time}}  ',
        f'> **Priority:** {{report.migration_priority}}  ',
        f'> **Effort:** {{report.effort_estimate}}  ','','---','',
        '## ROS1 Inventory','',
        '| Metric | Count |','|--------|-------|',
        f'| Packages | {{len(report.packages)}} |',
        f'| HIGH findings | {{len([f for f in report.source_findings if f.severity==\"HIGH\"])}} |',
        f'| MEDIUM findings | {{len([f for f in report.source_findings if f.severity==\"MEDIUM\"])}} |',
        f'| Launch files to rewrite | {{len(report.launch_files)}} |','',
        '## Pain Points','',
    ]
    for i,p in enumerate(report.pain_points,1):
        t,_,b = p.partition(':')
        lines += [f'**{{i}}. {{t.strip()}}:** {{b.strip()}}','']
    lines += ['---','','# Per-Package Evaluation','']
    for i,pkg in enumerate(report.packages):
        fl = pkg_findings.get(pkg.name,[])
        if i==0: fl += pkg_findings.get('_unassigned',[])
        pev = me.evaluate_package(pkg.name,me.ROLES.get(pkg.name,''),fl,pkg.ros1_deps)
        lines.append(me.render_package_section(pev))
        lines += ['---','']
    (OUT/f'{{repo.name}}_evaluation.md').write_text('\\n'.join(lines))
    print(f'[OK] {{repo.name}}_evaluation.md')
"""
        r2 = subprocess.run(
            ["python3", "-c", mod_runner],
            capture_output=True, text=True, timeout=300,
        )
        if r2.returncode != 0:
            analysis_status["error"] = f"Modern eval failed: {r2.stderr[:300]}"
            return

        analysis_status["last_run"] = datetime.now().isoformat()
        analysis_status["step"] = "complete"
    except Exception as e:
        analysis_status["error"] = str(e)
    finally:
        analysis_status["running"] = False

@app.post("/api/analyze")
def trigger_analysis(background_tasks: BackgroundTasks):
    if analysis_status["running"]:
        return {"ok": False, "message": "Analysis already running"}
    background_tasks.add_task(run_full_analysis)
    return {"ok": True, "message": "Full analysis started (ROS1 scan + modern evaluation)"}

@app.get("/api/analyze/status")
def get_analysis_status():
    return analysis_status

# ── Claude AI instruction proxy ───────────────────────────────────────────────

class InstructRequest(BaseModel):
    file: str
    line: int
    category: str
    pattern: str
    ros2_equivalent: str
    severity: str
    repo: str
    context_note: Optional[str] = ""

@app.post("/api/ai/instruct")
async def generate_instruction(body: InstructRequest):
    if not ANTHROPIC_KEY:
        raise HTTPException(503, "ANTHROPIC_API_KEY not configured")

    system = (
        "You are a ROS1→ROS2 migration expert reviewing a specific code finding. "
        "Write a concise, actionable migration instruction: "
        "1) what exactly to change, 2) before/after code snippet, 3) any caveats. "
        "Be specific to this file and line. Max 300 words."
    )
    user = (
        f"Repository: {body.repo}\n"
        f"File: {body.file} (line {body.line})\n"
        f"Category: {body.category} | Severity: {body.severity}\n"
        f"ROS1 pattern: `{body.pattern}`\n"
        f"ROS2 equivalent: `{body.ros2_equivalent}`\n"
        f"Context: {body.context_note or 'none'}\n\n"
        "Write the specific migration instruction for this finding."
    )

    async def stream():
        async with httpx.AsyncClient(timeout=60) as client:
            async with client.stream(
                "POST", "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": ANTHROPIC_KEY,
                         "anthropic-version": "2023-06-01",
                         "content-type": "application/json"},
                json={"model": "claude-sonnet-4-6", "max_tokens": 600,
                      "stream": True, "system": system,
                      "messages": [{"role": "user", "content": user}]},
            ) as resp:
                async for line in resp.aiter_lines():
                    if line.startswith("data:"):
                        payload = line[5:].strip()
                        if payload == "[DONE]": break
                        try:
                            evt = __import__('json').loads(payload)
                            if evt.get("type") == "content_block_delta":
                                text = evt["delta"].get("text", "")
                                if text:
                                    yield f"data: {__import__('json').dumps({'text': text})}\n\n"
                        except Exception:
                            pass
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


# ── Codex Agent API ──────────────────────────────────────────────────────────
import subprocess, threading, glob as _glob
from datetime import datetime

# Shared state for the Codex agent run
codex_status = {
    "running": False,
    "phase": None,
    "current_package": None,
    "current_iteration": 0,
    "events": [],          # list of {ts, type, pkg, msg, data}
    "last_run": None,
    "error": None,
}
codex_events_lock = threading.Lock()

def push_event(type: str, pkg: str = "", msg: str = "", data: dict = None):
    with codex_events_lock:
        codex_status["events"].append({
            "ts":   datetime.now().isoformat(),
            "type": type,       # phase_start|pkg_start|iteration|pkg_done|phase_done|complete|error
            "pkg":  pkg,
            "msg":  msg,
            "data": data or {},
        })

def run_codex_agent(dry_run: bool = False):
    import sys, os
    sys.path.insert(0, "/app/codex_agent")
    os.environ.setdefault("REPORTS_DIR", str(REPORTS_DIR))
    os.environ.setdefault("ANNOTATIONS_PATH", str(ANNOTATIONS_F))
    os.environ.setdefault("REPOS_DIR", str(REPOS_DIR))

    codex_status.update({"running": True, "error": None, "events": [], "phase": None})
    push_event("start", msg="Codex migration agent starting")

    try:
        from build_sequencer import get_phases, REPO_AGENTS
        from eval_correct_loop import EvalCorrectLoop, PackageReport

        class InstrumentedLoop(EvalCorrectLoop):
            def _process_package(self, pkg_spec) -> PackageReport:
                codex_status["current_package"] = pkg_spec.name
                codex_status["phase"] = pkg_spec.phase
                push_event("pkg_start", pkg=pkg_spec.name,
                           msg=f"Starting {pkg_spec.name} (phase {pkg_spec.phase})")

                report = super()._process_package(pkg_spec)

                push_event("pkg_done", pkg=pkg_spec.name,
                           msg=f"{pkg_spec.name} — {report.status}",
                           data={
                               "initial_errors": report.initial_errors,
                               "final_errors":   report.final_errors,
                               "iterations":     len(report.iterations),
                               "status":         report.status,
                               "ready":          report.ready_for_review,
                               "remaining_errors": report.final_errors_detail[:10],
                           })
                return report

        loop = InstrumentedLoop(
            workspace=os.getenv("WORKSPACE", "/workspace/ros2_ws"),
            repos_base=str(REPOS_DIR),
            annotations_path=str(ANNOTATIONS_F),
            reports_dir=str(REPORTS_DIR),
            ros_distro=os.getenv("ROS_DISTRO", "humble"),
            dry_run=dry_run,
        )

        phases = get_phases()
        for phase_num in sorted(phases.keys()):
            if phase_num >= 6:
                continue
            pkgs = phases[phase_num]
            push_event("phase_start", msg=f"Phase {phase_num}: {[p.name for p in pkgs]}")

        reports = loop.run()
        push_event("complete", msg=f"Complete — {sum(1 for r in reports if r.final_errors==0)}/{len(reports)} packages clean")
        codex_status["last_run"] = datetime.now().isoformat()

    except Exception as e:
        codex_status["error"] = str(e)
        push_event("error", msg=str(e))
    finally:
        codex_status["running"] = False
        codex_status["current_package"] = None


@app.post("/api/codex/run")
def start_codex_run(background_tasks: BackgroundTasks,
                     dry_run: bool = False):
    if codex_status["running"]:
        return {"ok": False, "message": "Already running"}
    background_tasks.add_task(run_codex_agent, dry_run)
    return {"ok": True, "message": "Codex agent started"}


@app.get("/api/codex/status")
def get_codex_status():
    return {**codex_status, "events": codex_status["events"][-100:]}


@app.get("/api/codex/stream")
async def stream_codex_events():
    """SSE stream of codex agent events."""
    import asyncio
    last_sent = 0

    async def generate():
        nonlocal last_sent
        while True:
            with codex_events_lock:
                events = codex_status["events"]
                new_events = events[last_sent:]
                last_sent = len(events)

            for evt in new_events:
                import json as _j
                yield f"data: {_j.dumps(evt)}\n\n"

            if not codex_status["running"] and last_sent >= len(codex_status["events"]):
                yield f"data: {__import__('json').dumps({'type':'stream_end'})}\n\n"
                break

            await asyncio.sleep(0.5)

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/api/codex/reports")
def list_codex_reports():
    """List all codex run JSON reports."""
    reports = []
    for f in sorted(REPORTS_DIR.glob("codex_run_*.json"), reverse=True):
        try:
            data = __import__('json').loads(f.read_text())
            reports.append({"file": f.name, "generated_at": data.get("generated_at"),
                             "packages": data.get("packages", [])})
        except Exception:
            pass
    return {"reports": reports}


@app.get("/api/codex/report/latest")
def get_latest_codex_report():
    """Get the most recent codex run report."""
    files = sorted(REPORTS_DIR.glob("codex_run_*.json"), reverse=True)
    if not files:
        raise HTTPException(404, "No codex reports yet. Run the agent first.")
    data = __import__('json').loads(files[0].read_text())
    # Also attach the markdown report if it exists
    md_path = REPORTS_DIR / "codex_migration_report.md"
    data["markdown"] = md_path.read_text() if md_path.exists() else None
    return data


@app.get("/api/codex/report/markdown")
def get_codex_markdown():
    path = REPORTS_DIR / "codex_migration_report.md"
    if not path.exists():
        raise HTTPException(404, "No codex report yet.")
    return {"content": path.read_text()}


class CodexManualFix(BaseModel):
    package: str
    file: str
    line: Optional[int] = None
    fix_description: str
    status: str = "human_fixed"

@app.post("/api/codex/manual_fix")
def save_manual_fix(body: CodexManualFix):
    """Record a human manual fix for a remaining error."""
    fix_file = REPORTS_DIR / "codex_manual_fixes.json"
    fixes = __import__('json').loads(fix_file.read_text()) if fix_file.exists() else []
    fixes.append({
        "package": body.package, "file": body.file,
        "line": body.line, "fix_description": body.fix_description,
        "status": body.status, "fixed_at": datetime.now().isoformat(),
    })
    fix_file.write_text(__import__('json').dumps(fixes, indent=2))
    return {"ok": True, "total_fixes": len(fixes)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
