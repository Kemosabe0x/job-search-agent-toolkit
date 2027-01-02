import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "voice_audit.py"


def _run_cli(*args, stdin_text=None):
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
    )


def test_text_pass_fail_and_allow_warnings():
    ok = _run_cli("--text", "Closed $4.2M ARR across 95 accounts.")
    assert ok.returncode == 0
    assert "Voice Audit: PASS" in ok.stdout

    bad = _run_cli("--text", "We spearheaded a dynamic rollout.")
    assert bad.returncode == 1
    assert "spearheaded" in bad.stderr
    assert "dynamic" in bad.stderr

    warn = _run_cli("--text", "We spearheaded a dynamic rollout.", "--allow-warnings")
    assert warn.returncode == 0
    assert "continuing due to --allow-warnings" in warn.stderr


def test_markdown_checks_dashes_contrast_and_line_numbers(tmp_path):
    clean = tmp_path / "clean.md"
    clean.write_text("Hi Jordan,\n\nI closed $2M across 40 SMB accounts last year.\n", encoding="utf-8")
    assert _run_cli("--file", str(clean)).returncode == 0

    bad = tmp_path / "bad.md"
    bad.write_text(
        "Line one is fine.\n"
        "Line two has an em-dash \u2014 right here.\n"
        "Line three has an en-dash \u2013 break.\n"
        "Line four uses instead of for contrast.\n",
        encoding="utf-8",
    )
    res = _run_cli("--file", str(bad))
    assert res.returncode == 1
    assert "bad.md:L2" in res.stderr
    assert "bad.md:L3" in res.stderr
    assert "bad.md:L4" in res.stderr


def test_json_audit_skips_url_keys(tmp_path):
    payload = {
        "headline": "Account Executive | Commercial SaaS",
        "url": "https://example.com/dynamic-landscape",
        "link_url": "https://example.com/elevate",
        "apply_url": "https://example.com/spearheaded",
    }
    p_clean = tmp_path / "ok.json"
    p_clean.write_text(json.dumps(payload), encoding="utf-8")
    assert _run_cli("--file", str(p_clean)).returncode == 0

    payload["summary"] = "Rather than guessing, we built a workflow."
    p_bad = tmp_path / "bad.json"
    p_bad.write_text(json.dumps(payload), encoding="utf-8")
    res = _run_cli("--file", str(p_bad))
    assert res.returncode == 1
    assert "$.summary" in res.stderr


def test_stdin_file_flag_and_positional():
    r1 = _run_cli("--file", "-", stdin_text="Short direct outreach note.")
    assert r1.returncode == 0

    r2 = _run_cli("-", stdin_text="This is a high-stakes pitch.")
    assert r2.returncode == 1
    assert "stdin:L1" in r2.stderr

    r3 = _run_cli("-", stdin_text="This is seamlessly written.")
    assert r3.returncode == 1
    assert "seamlessly" in r3.stderr


def test_max_words_and_max_chars_boundaries(tmp_path):
    four_words = "one two three four"
    assert _run_cli("--text", four_words, "--max-words", "4").returncode == 0
    over_words = _run_cli("--text", four_words + " five", "--max-words", "4")
    assert over_words.returncode == 1
    assert "exceeds --max-words 4" in over_words.stderr

    note = "x" * 250
    assert _run_cli("--file", "-", "--max-chars", "250", stdin_text=note).returncode == 0
    over_chars = _run_cli("--file", "-", "--max-chars", "250", stdin_text=note + "x")
    assert over_chars.returncode == 1
    assert "exceeds --max-chars 250" in over_chars.stderr

    draft = tmp_path / "draft.md"
    draft.write_text("One two\nthree four\n", encoding="utf-8")
    assert _run_cli("--file", str(draft), "--max-words", "4").returncode == 0
    assert _run_cli("--file", str(draft), "--max-words", "3").returncode == 1


def test_missing_file_and_bad_args_exit_2(tmp_path):
    missing = _run_cli("--file", str(tmp_path / "nope.md"))
    assert missing.returncode == 2
    both = _run_cli("--text", "hello", "--file", "-")
    assert both.returncode == 2
    neither = _run_cli()
    assert neither.returncode == 2
