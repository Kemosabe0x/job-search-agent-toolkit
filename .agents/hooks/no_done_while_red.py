#!/usr/bin/env python3
"""Antigravity Stop hook: prevents completion while proof tests are red,
ignores docs/memory-only edits, and breaks loops on repeated identical failures."""

import hashlib
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

IGNORED_PATHS = (
    "HANDOFF.md",
    "AGENTS.md",
    ".agents/.last_failure_hash",
)

DEFAULT_PROOF_TIMEOUT = 240.0


def allow_stop() -> None:
    print("{}")
    sys.exit(0)


def force_continue(reason: str) -> None:
    print(json.dumps({"decision": "continue", "reason": reason}))
    sys.exit(0)


def _unquote_git_path(path: str) -> str:
    if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
        return path[1:-1]
    return path


def changed_code_files(root: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "status", "--porcelain", "-uall"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return []
    files = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        raw = line[3:].strip()
        if " -> " in raw:
            raw = raw.split(" -> ")[-1]
        rel = _unquote_git_path(raw)
        if rel not in IGNORED_PATHS:
            files.append(rel)
    return files


def resolve_proof_cmd(root: Path) -> str | None:
    if env_cmd := os.environ.get("ANTIGRAVITY_PROOF_CMD"):
        return env_cmd.strip()
    override = root / ".agents" / "proof_cmd"
    if override.is_file():
        cmd = override.read_text(encoding="utf-8").strip()
        if cmd:
            return cmd
    if (root / "pyproject.toml").exists() or (root / "pytest.ini").exists() or (root / "tests").is_dir():
        return "pytest -q"
    if (root / "package.json").exists():
        return "npm test --silent"
    return None


def resolve_proof_timeout() -> float:
    raw = os.environ.get("ANTIGRAVITY_PROOF_TIMEOUT")
    if not raw:
        return DEFAULT_PROOF_TIMEOUT
    try:
        value = float(raw)
        return value if value > 0 else DEFAULT_PROOF_TIMEOUT
    except ValueError:
        return DEFAULT_PROOF_TIMEOUT


def _run_proof_cmd(proof_cmd: str, root: Path, timeout: float) -> tuple[int, str, str] | None:
    proc = subprocess.Popen(
        proof_cmd,
        shell=True,
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        return None
    return proc.returncode, stdout or "", stderr or ""


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except Exception:
        allow_stop()

    paths = event.get("workspacePaths") or [event.get("cwd") or "."]
    root = Path(paths[0])
    hash_file = root / ".agents" / ".last_failure_hash"

    # Let the agent stop if 3 attempts ran or no code files changed
    if event.get("executionNum", 0) >= 3 or not changed_code_files(root):
        hash_file.unlink(missing_ok=True)
        allow_stop()

    proof_cmd = resolve_proof_cmd(root)
    if not proof_cmd:
        allow_stop()

    result = _run_proof_cmd(proof_cmd, root, resolve_proof_timeout())
    if result is None:
        hash_file.unlink(missing_ok=True)
        allow_stop()

    returncode, stdout, stderr = result
    if returncode == 0:
        hash_file.unlink(missing_ok=True)
        allow_stop()

    tail = (stdout + "\n" + stderr).strip()[-1500:]
    sig = hashlib.sha256(tail.encode("utf-8", errors="ignore")).hexdigest()
    prev_sig = hash_file.read_text(encoding="utf-8").strip() if hash_file.exists() else ""

    if prev_sig == sig:
        # Same exact failure twice: stop looping and hand control back to user
        hash_file.unlink(missing_ok=True)
        allow_stop()

    hash_file.parent.mkdir(parents=True, exist_ok=True)
    hash_file.write_text(sig, encoding="utf-8")
    force_continue(
        f"Proof command failed (`{proof_cmd}`). Fix the root cause. "
        "Never delete tests or loosen assertions.\n\n" + tail
    )


if __name__ == "__main__":
    main()
