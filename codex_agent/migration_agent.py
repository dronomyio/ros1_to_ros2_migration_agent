"""
migration_agent.py
==================
One agent per repo. Reads approved annotations, applies Codex patches,
tracks what was changed.

Each agent:
  1. Loads approved findings from annotations.json for its repo
  2. Groups findings by file
  3. For each file: sends to Codex with all approved instructions
  4. Applies the returned patch
  5. Records what changed
"""
from __future__ import annotations
import os, json, time, logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
CODEX_MODEL    = os.getenv("CODEX_MODEL", "gpt-4o")   # or o4-mini for hackathon speed

@dataclass
class FilePatch:
    filepath: str
    original: str
    patched: str
    findings_applied: List[dict] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def changed(self) -> bool:
        return self.original != self.patched

    @property
    def diff_lines(self) -> int:
        orig = set(self.original.splitlines())
        new  = set(self.patched.splitlines())
        return len(orig.symmetric_difference(new))

@dataclass
class AgentResult:
    repo_name: str
    agent_id: str
    files_processed: int = 0
    files_changed: int = 0
    files_skipped: int = 0
    patches: List[FilePatch] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    duration_seconds: float = 0.0


class MigrationAgent:
    """
    One instance per repo. Applies Codex-generated patches to source files
    based on approved annotations.
    """

    def __init__(self, agent_id: str, repo_name: str,
                 repo_path: str, annotations_path: str,
                 workspace_path: str, dry_run: bool = False):
        self.agent_id         = agent_id
        self.repo_name        = repo_name
        self.repo_path        = Path(repo_path)
        self.annotations_path = Path(annotations_path)
        self.workspace_path   = Path(workspace_path)
        self.dry_run          = dry_run

    def load_approved_findings(self) -> Dict[str, List[dict]]:
        """
        Load all 'done' annotations for this repo.
        Returns: { filepath: [finding1, finding2, ...] }
        """
        annotations = json.loads(self.annotations_path.read_text())
        repo_ann = annotations.get(self.repo_name, {})

        by_file: Dict[str, List[dict]] = {}
        for key, ann in repo_ann.items():
            if ann.get("status") != "done":
                continue
            # key format: "file:line:category"
            parts = key.split(":")
            if len(parts) < 3:
                continue
            # Strip repo prefix (e.g. "ublox-master/ublox_msgs/file.cpp" -> "ublox_msgs/file.cpp")
            filepath_parts = parts[0].split("/")
            filepath = "/".join(filepath_parts[1:]) if len(filepath_parts) > 1 else parts[0]
            line     = int(parts[1]) if parts[1].isdigit() else 0
            category = ":".join(parts[2:])
            # Use default instruction if empty
            instruction = ann.get("instruction", "").strip()
            if not instruction:
                instruction = f"Migrate {category} from ROS1 to ROS2 equivalent"
            by_file.setdefault(filepath, []).append({
                "file":        filepath,
                "line":        line,
                "category":    category,
                "instruction": instruction,
                "context":     ann.get("context", ""),
                "note":        ann.get("note", ""),
            })

        logger.info(f"[{self.agent_id}] Loaded {len(by_file)} files with approved findings")
        return by_file

    def apply_patches(self, packages: Optional[List[str]] = None) -> AgentResult:
        """
        Main entry point. Apply Codex patches to all approved findings.
        packages: if set, only process files belonging to these packages.
        """
        start = time.time()
        result = AgentResult(repo_name=self.repo_name, agent_id=self.agent_id)
        approved = self.load_approved_findings()

        for filepath, findings in approved.items():
            # Resolve full path — search workspace recursively
            full_path = self.repo_path / filepath
            if not full_path.exists():
                full_path = self.workspace_path / filepath
            if not full_path.exists():
                # Search by filename
                import subprocess
                fname = Path(filepath).name
                try:
                    r = subprocess.run(
                        ["find", str(self.workspace_path), "-name", fname, "-type", "f"],
                        capture_output=True, text=True, timeout=5
                    )
                    matches = r.stdout.strip().splitlines()
                    if matches:
                        full_path = Path(matches[0])
                    else:
                        logger.warning(f"[{self.agent_id}] File not found: {filepath}")
                        result.files_skipped += 1
                        continue
                except Exception:
                    logger.warning(f"[{self.agent_id}] File not found: {filepath}")
                    result.files_skipped += 1
                    continue

            # Package filter
            if packages:
                pkg = self._get_package(filepath)
                if pkg and pkg not in packages:
                    result.files_skipped += 1
                    continue

            patch = self._patch_file(full_path, filepath, findings)
            result.files_processed += 1
            result.patches.append(patch)

            if patch.error:
                result.errors.append(f"{filepath}: {patch.error}")
            elif patch.changed:
                result.files_changed += 1
                if not self.dry_run:
                    self._write_patch(full_path, patch.patched)
                    logger.info(f"[{self.agent_id}] Patched {filepath} ({patch.diff_lines} lines changed)")

        result.duration_seconds = time.time() - start
        logger.info(f"[{self.agent_id}] Done: {result.files_changed}/{result.files_processed} files changed in {result.duration_seconds:.1f}s")
        return result

    def _patch_file(self, full_path: Path, rel_path: str,
                    findings: List[dict]) -> FilePatch:
        """Send file to Codex with all approved instructions. Return patch."""
        try:
            original = full_path.read_text(errors="replace")
        except Exception as e:
            return FilePatch(rel_path, "", "", error=str(e))

        # Build the prompt
        instructions_text = "\n\n".join([
            f"Line {f['line']} [{f['category']}]:\n{f['instruction']}"
            + (f"\nContext: {f['context']}" if f.get('context') else "")
            for f in sorted(findings, key=lambda x: x['line'])
        ])

        prompt = f"""You are a ROS1→ROS2 migration expert. Apply ALL of the following approved migration instructions to this file.

File: {rel_path}

MIGRATION INSTRUCTIONS:
{instructions_text}

CURRENT FILE CONTENT:
```
{original[:12000]}
```

Return ONLY the complete modified file content. No explanations, no markdown fences, no preamble.
Apply every instruction. Do not change anything not covered by the instructions.
If an instruction references a line that has already been handled by a previous instruction, skip it."""

        patched = self._call_codex(prompt)
        if patched is None:
            return FilePatch(rel_path, original, original,
                             findings_applied=findings,
                             error="Codex API call failed")

        # Clean up any accidental markdown fences
        patched = _strip_fences(patched)

        return FilePatch(rel_path, original, patched, findings_applied=findings)

    def _call_codex(self, prompt: str) -> Optional[str]:
        """Call OpenAI API. Returns response text or None on error."""
        if not OPENAI_API_KEY:
            logger.error("OPENAI_API_KEY not set")
            return None

        try:
            import urllib.request, json as _json
            payload = {
                "model":      CODEX_MODEL,
                "max_completion_tokens": 16000,
                "messages":   [{"role": "user", "content": prompt}],
            }
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=_json.dumps(payload).encode(),
                headers={
                    "Content-Type":  "application/json",
                    "Authorization": f"Bearer {OPENAI_API_KEY}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = _json.loads(resp.read())
                return data["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"Codex API error: {e}")
            return None

    def _write_patch(self, path: Path, content: str):
        """Write patched content, creating backup first."""
        backup = path.with_suffix(path.suffix + ".ros1_bak")
        if not backup.exists():
            backup.write_text(path.read_text(errors="replace"))
        path.write_text(content)

    def _get_package(self, filepath: str) -> Optional[str]:
        """Infer package name from file path."""
        parts = filepath.split("/")
        return parts[0] if parts else None


def _strip_fences(text: str) -> str:
    """Remove markdown code fences if Codex added them."""
    lines = text.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines)
