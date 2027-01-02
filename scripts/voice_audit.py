#!/usr/bin/env python3
"""
Unified voice & anti-AI linter for Job Search OS.

Importable module AND standalone CLI. Reads rules from a workspace voice_rules.json
(via --rules or --config) or falls back to templates/voice_rules.default.json.
Supports --text, --file (including "-" for stdin), positional file/"-",
--max-words, and --max-chars. Stdlib only.
"""

import argparse
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(SCRIPT_DIR)
DEFAULT_RULES_PATH = os.path.join(PLUGIN_DIR, "templates", "voice_rules.default.json")


def _load_config_json(config_path):
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve_rules_path(rules_path=None, config_path=None, workspace=None):
    if rules_path:
        return rules_path
    if config_path and os.path.isfile(config_path):
        try:
            cfg = _load_config_json(config_path)
            ws_root = cfg.get("workspace_root") or os.path.dirname(os.path.abspath(config_path))
            rel = (cfg.get("paths") or {}).get("voice_rules")
            if rel:
                cand = rel if os.path.isabs(rel) else os.path.join(ws_root, rel)
                if os.path.isfile(cand):
                    return cand
        except (OSError, json.JSONDecodeError):
            pass
    if workspace:
        cand = os.path.join(workspace, "01_Resumes", "voice_rules.json")
        if os.path.isfile(cand):
            return cand
    cwd_cand = os.path.join(os.getcwd(), "01_Resumes", "voice_rules.json")
    if os.path.isfile(cwd_cand):
        return cwd_cand
    return DEFAULT_RULES_PATH


def load_rules(rules_path=None, config_path=None, workspace=None):
    path = resolve_rules_path(rules_path=rules_path, config_path=config_path, workspace=workspace)
    with open(path, "r", encoding="utf-8") as f:
        rules = json.load(f)
    rules.setdefault("disallow_em_dash", True)
    rules.setdefault("disallow_en_dash_break", True)
    rules.setdefault("banned_terms", [])
    rules.setdefault("contrast_patterns", [])
    rules.setdefault("skip_keys", ["url", "link_url", "apply_url"])
    return rules


def _iter_strings(obj, skip_keys, path="$"):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in skip_keys:
                continue
            yield from _iter_strings(v, skip_keys, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            yield from _iter_strings(item, skip_keys, f"{path}[{idx}]")


def _check_length_limits(text, label, max_words=None, max_chars=None):
    violations = []
    if max_words is not None:
        word_count = len(text.split())
        if word_count > max_words:
            violations.append(
                (label, f"word count {word_count} exceeds --max-words {max_words}", f"{word_count} words")
            )
    if max_chars is not None:
        char_count = len(text.strip())
        if char_count > max_chars:
            violations.append(
                (label, f"character count {char_count} exceeds --max-chars {max_chars}", f"{char_count} chars")
            )
    return violations


def find_violations_in_text(text, rules=None, label="$", max_words=None, max_chars=None):
    if rules is None:
        rules = load_rules()
    violations = []
    if rules.get("disallow_em_dash", True) and ("\u2014" in text or "&mdash;" in text):
        violations.append((label, "em-dash prohibited", text[:120]))
    if rules.get("disallow_en_dash_break", True) and (" \u2013 " in text or "&ndash;" in text):
        violations.append((label, "en-dash sentence break prohibited", text[:120]))
    low = text.lower()
    for term in rules.get("banned_terms", []):
        if term and re.search(r"\b" + re.escape(term.lower()) + r"\b", low):
            violations.append((label, f"banned term '{term}'", text[:120]))
    for entry in rules.get("contrast_patterns", []):
        if isinstance(entry, dict):
            pat = entry.get("pattern", "")
            desc = entry.get("description", f"contrast pattern: {pat}")
        elif isinstance(entry, (list, tuple)) and len(entry) == 2:
            pat, desc = entry
        else:
            continue
        if pat and re.search(pat, low):
            violations.append((label, desc, text[:120]))
    violations.extend(_check_length_limits(text, label, max_words=max_words, max_chars=max_chars))
    return violations


def find_violations_in_data(data, rules=None):
    if rules is None:
        rules = load_rules()
    skip_keys = set(rules.get("skip_keys") or ["url", "link_url", "apply_url"])
    violations = []
    for path, text in _iter_strings(data, skip_keys):
        violations.extend(find_violations_in_text(text, rules=rules, label=path))
    return violations


def _report_and_gate(violations, allow_warnings=False):
    if not violations:
        print("Voice Audit: PASS")
        return True

    print(f"Voice Audit: FAIL ({len(violations)} violation(s)):", file=sys.stderr)
    for label, rule, snippet in violations:
        print(f"  - {label}: {rule} | {snippet!r}", file=sys.stderr)

    if allow_warnings:
        print("Voice Audit: continuing due to --allow-warnings", file=sys.stderr)
        return True

    return False


def audit_data(data, rules=None, allow_warnings=False):
    violations = find_violations_in_data(data, rules=rules)
    ok = _report_and_gate(violations, allow_warnings=allow_warnings)
    if not ok:
        raise ValueError(f"Voice Audit failed with {len(violations)} violation(s).")
    return violations


def audit_text(text, rules=None, allow_warnings=False, label="$", max_words=None, max_chars=None):
    violations = find_violations_in_text(
        text, rules=rules, label=label, max_words=max_words, max_chars=max_chars
    )
    ok = _report_and_gate(violations, allow_warnings=allow_warnings)
    if not ok:
        raise ValueError(f"Voice Audit failed with {len(violations)} violation(s).")
    return violations


def _audit_multiline_text(full_text, source_label, rules, max_words=None, max_chars=None):
    violations = []
    for line_no, line in enumerate(full_text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        violations.extend(
            find_violations_in_text(stripped, rules=rules, label=f"{source_label}:L{line_no}")
        )
    violations.extend(
        _check_length_limits(full_text, source_label, max_words=max_words, max_chars=max_chars)
    )
    return violations


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Audit text, markdown, JSON, or stdin copy against voice rules.")
    parser.add_argument("--rules", default=None, help="Path to voice_rules.json")
    parser.add_argument("--config", default=None, help="Path to job_os.config.json")
    parser.add_argument("--workspace", default=None, help="Workspace directory")
    parser.add_argument("--text", default=None, help="Inline text string to audit")
    parser.add_argument("--file", default=None, help="Path to .txt, .md, or .json file (or '-' for stdin)")
    parser.add_argument("input_file", nargs="?", default=None, help="Optional positional file path or '-' for stdin")
    parser.add_argument("--max-words", type=int, default=None, help="Maximum allowed word count across the input")
    parser.add_argument("--max-chars", type=int, default=None, help="Maximum allowed character count (trimmed)")
    parser.add_argument("--allow-warnings", action="store_true", help="Exit 0 even if violations are found")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    has_text = args.text is not None
    has_file_flag = args.file is not None
    has_positional = args.input_file is not None

    if has_text and (has_file_flag or has_positional):
        print("Error: specify either --text or a file/stdin input, not both.", file=sys.stderr)
        return 2
    if has_file_flag and has_positional:
        print("Error: specify either --file or a positional file/stdin input, not both.", file=sys.stderr)
        return 2
    if not has_text and not has_file_flag and not has_positional:
        print("Error: one of --text, --file, or a positional file/'-' is required.", file=sys.stderr)
        return 2

    rules = load_rules(rules_path=args.rules, config_path=args.config, workspace=args.workspace)

    if has_text:
        violations = find_violations_in_text(
            args.text,
            rules=rules,
            label="--text",
            max_words=args.max_words,
            max_chars=args.max_chars,
        )
    else:
        target = args.file if has_file_flag else args.input_file
        if target == "-":
            full_text = sys.stdin.read()
            violations = _audit_multiline_text(
                full_text,
                "stdin",
                rules=rules,
                max_words=args.max_words,
                max_chars=args.max_chars,
            )
        else:
            if not os.path.isfile(target):
                print(f"Error: file not found: {target}", file=sys.stderr)
                return 2
            if target.lower().endswith(".json"):
                with open(target, "r", encoding="utf-8") as f:
                    data = json.load(f)
                violations = find_violations_in_data(data, rules=rules)
                if args.max_words is not None or args.max_chars is not None:
                    skip_keys = set(rules.get("skip_keys") or ["url", "link_url", "apply_url"])
                    joined = " ".join(t for _, t in _iter_strings(data, skip_keys))
                    violations.extend(
                        _check_length_limits(
                            joined,
                            os.path.basename(target),
                            max_words=args.max_words,
                            max_chars=args.max_chars,
                        )
                    )
            else:
                with open(target, "r", encoding="utf-8") as f:
                    full_text = f.read()
                violations = _audit_multiline_text(
                    full_text,
                    os.path.basename(target),
                    rules=rules,
                    max_words=args.max_words,
                    max_chars=args.max_chars,
                )

    ok = _report_and_gate(violations, allow_warnings=args.allow_warnings)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
