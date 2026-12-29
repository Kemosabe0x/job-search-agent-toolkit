#!/usr/bin/env python3
"""Deterministic voice-audit gate for outreach emails and LinkedIn notes."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("em-dash", re.compile("\u2014")),
    ("en-dash-break", re.compile(r"\s\u2013\s")),
    ("en-dash", re.compile(r"(?<!\s)\u2013|\u2013(?!\s)")),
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


def audit_text(label: str, text: str, max_words: int | None, max_chars: int | None) -> int:
    violations = 0
    for lineno, line in enumerate(text.splitlines(), start=1):
        for rule_name, pattern in RULES:
            for match in pattern.finditer(line):
                print(f"{label}:{lineno}: [{rule_name}] {match.group(0)!r}")
                violations += 1

    words = len(text.split())
    chars = len(text.strip())

    if max_words is not None and words > max_words:
        print(f"{label}:0: [max-words] {words} words > limit {max_words}")
        violations += 1

    if max_chars is not None and chars > max_chars:
        print(f"{label}:0: [max-chars] {chars} chars > limit {max_chars}")
        violations += 1

    if violations == 0:
        print(f"PASS: {label} ({words} words, {chars} chars, 0 violations)")
    return violations


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Audit outreach copy against voice_profile.md hard-fail rules."
    )
    parser.add_argument("--max-words", type=int, default=None, help="Fail if word count exceeds N")
    parser.add_argument("--max-chars", type=int, default=None, help="Fail if char count exceeds N")
    parser.add_argument("files", nargs="+", help="File path(s) to audit, or '-' for stdin")
    args = parser.parse_args(argv)

    total_violations = 0
    for target in args.files:
        if target == "-":
            content = sys.stdin.read()
            total_violations += audit_text("stdin", content, args.max_words, args.max_chars)
        else:
            path = Path(target)
            if not path.is_file():
                print(f"ERROR: file not found: {path}", file=sys.stderr)
                return 2
            content = path.read_text(encoding="utf-8")
            total_violations += audit_text(str(path), content, args.max_words, args.max_chars)

    return 1 if total_violations > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
