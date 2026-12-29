#!/usr/bin/env python3
"""Check generated interview prep copy against voice_profile.md hard-fail rules."""

from __future__ import annotations

import re
import sys
from pathlib import Path

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("em-dash", re.compile("\u2014")),
    ("en-dash", re.compile("\u2013")),
    (
        "ai-contrast",
        re.compile(
            r"\b(?:it wasn'?t just|rather than|instead of|more than just)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "banned-buzzword",
        re.compile(
            r"\b(?:"
            r"resonates most|"
            r"high-stakes|"
            r"seamlessly|"
            r"landscape|"
            r"delve|"
            r"elevate|"
            r"spearheaded|"
            r"synergies|"
            r"synergy|"
            r"guarded inquiry|"
            r"smoothest closes|"
            r"thrive in fast-paced environments|"
            r"leveraging|"
            r"results-driven|"
            r"dynamic"
            r")\b",
            re.IGNORECASE,
        ),
    ),
]


def check_file(path: Path) -> int:
    text = path.read_text(encoding="utf-8")
    violations = 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        for rule_name, pattern in RULES:
            for match in pattern.finditer(line):
                print(f"{path}:{lineno}: [{rule_name}] {match.group(0)!r}")
                violations += 1
    if violations == 0:
        print(f"PASS: {path} (0 voice-ban violations)")
    return violations


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: check_voice.py <file> [<file> ...]", file=sys.stderr)
        return 2

    total_violations = 0
    for raw_path in argv[1:]:
        path = Path(raw_path)
        if not path.is_file():
            print(f"ERROR: file not found: {path}", file=sys.stderr)
            return 2
        total_violations += check_file(path)

    return 1 if total_violations > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
