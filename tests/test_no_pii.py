import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

EXCLUDED_FROM_SCAN = {
    "tests/test_no_pii.py",
}

ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.net")

LEAK_PATTERNS = [
    ("macos_home_path", re.compile(r"/Users/[A-Za-z0-9._-]+")),
    ("linux_home_path", re.compile(r"/home/[A-Za-z0-9._-]+")),
    ("windows_home_path", re.compile(r"C:\\Users\\[A-Za-z0-9._-]+", re.IGNORECASE)),
    ("nextcloud", re.compile(r"Nextcloud", re.IGNORECASE)),
    ("tailscale_domain", re.compile(r"\.ts\.net\b", re.IGNORECASE)),
    ("private_workspace", re.compile(r"Jobs Q4 2026", re.IGNORECASE)),
    ("homebrew_python", re.compile(r"/opt/homebrew/bin/python")),
]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?\(?(\d{3})\)?[-.\s](\d{3})[-.\s](\d{4})(?!\d)")


def scan_text_for_leaks(text, label="<text>"):
    """Return a list of violation descriptions found in text."""
    findings = []
    for name, pattern in LEAK_PATTERNS:
        match = pattern.search(text)
        if match:
            findings.append(f"{label}: {name} matched {match.group(0)!r}")

    for match in EMAIL_RE.finditer(text):
        domain = match.group(1).lower()
        if domain not in ALLOWED_EMAIL_DOMAINS:
            findings.append(f"{label}: non-example email {match.group(0)!r}")

    for match in PHONE_RE.finditer(text):
        area, exchange, line = match.group(1), match.group(2), match.group(3)
        is_fictitious = (area == "555" and exchange == "010") or (
            exchange == "555" and line.startswith("01")
        )
        if not is_fictitious:
            findings.append(f"{label}: non-fictitious phone {match.group(0)!r}")

    return findings


def _git_lines(*args):
    proc = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def test_repo_has_no_pii_or_machine_paths():
    tracked = _git_lines("ls-files")
    untracked = _git_lines("ls-files", "--others", "--exclude-standard")
    all_files = sorted(set(tracked) | set(untracked))
    assert all_files, "Expected repository files from git ls-files"

    violations = []
    for rel in all_files:
        if rel in EXCLUDED_FROM_SCAN:
            continue
        path = REPO_ROOT / rel
        if not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        violations.extend(scan_text_for_leaks(content, label=rel))

    assert not violations, "PII/path leaks detected:\n" + "\n".join(violations)


def test_git_ls_files_excludes_cache_and_os_artifacts():
    tracked = _git_lines("ls-files")
    bad = [
        rel
        for rel in tracked
        if rel.endswith(".pyc")
        or rel.endswith(".DS_Store")
        or "/__pycache__/" in f"/{rel}/"
        or rel == ".agents/.last_failure_hash"
    ]
    assert not bad, f"Forbidden tracked artifacts found: {bad}"


def test_detectors_catch_synthetic_leaks():
    # Built via concatenation so this test file itself stays clean.
    mac_path = "/" + "Users" + "/" + "alice" + "/docs"
    lin_path = "/" + "home" + "/" + "bob" + "/docs"
    win_path = "C:\\" + "Users" + "\\" + "carol" + "\\docs"
    cloud_str = "Next" + "cloud" + "-sync"
    ts_str = "box.tail123" + ".ts" + ".net"
    ws_str = "Jobs " + "Q4 " + "2026"
    brew_str = "/opt/home" + "brew/bin/python" + "3.14"
    email_str = "person" + "@" + "realcorp.io"
    phone_str = "(212) " + "867-" + "5309"
    phone_010_str = "(212) " + "010-" + "9999"

    for sample in (
        mac_path,
        lin_path,
        win_path,
        cloud_str,
        ts_str,
        ws_str,
        brew_str,
        email_str,
        phone_str,
        phone_010_str,
    ):
        assert scan_text_for_leaks(sample, label="synthetic"), f"Detector missed: {sample!r}"

    # Verify allowed placeholders pass cleanly.
    assert not scan_text_for_leaks(
        "alex" + "@" + "example.com (555) 010-0199 (212) 555-0199", label="safe"
    )
