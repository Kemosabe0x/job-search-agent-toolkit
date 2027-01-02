import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "install_plugin.py"


def _run_installer(*args):
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_dry_run_does_not_touch_target(tmp_path):
    target = tmp_path / "plugin_out"
    summary = _run_installer("--source", str(REPO_ROOT), "--target", str(target), "--dry-run")
    assert summary["dry_run"] is True
    assert not target.exists()

    added = set(summary["added"])
    expected_present = {
        "plugin.json",
        "assets/logo.svg",
        "rules/AGENTS.md",
        "templates/job_os.config.schema.json",
        "templates/pipeline_schema.json",
        "templates/profile.schema.json",
        "templates/voice_profile.template.md",
        "templates/voice_rules.default.json",
        "skills/job-os-intake/SKILL.md",
        "skills/job-application-kit/SKILL.md",
        "skills/pipeline-sprint/SKILL.md",
        "skills/interview-prep/SKILL.md",
        "skills/outreach-followup/SKILL.md",
        "skills/offer-comp-model/SKILL.md",
        "scripts/init_workspace.py",
        "scripts/sync_pipeline.py",
        "scripts/build_cover_letter.py",
        "scripts/build_resume.py",
        "scripts/voice_audit.py",
        "scripts/score_pipeline.py",
        "scripts/compare_offers.py",
        "scripts/install_plugin.py",
    }
    assert expected_present.issubset(added)

    for rel in added:
        assert not rel.startswith((".git/", ".agents/", "tests/"))
        assert rel != "PLAN.md"
        assert "__pycache__" not in rel
        assert not rel.endswith((".pyc", ".pyo", ".DS_Store"))


def test_synthetic_install_filters_forbidden_and_cleans_stale(tmp_path):
    src = tmp_path / "src_plugin"
    dst = tmp_path / "dst_plugin"
    (src / "scripts" / "__pycache__").mkdir(parents=True)
    (src / ".git").mkdir(parents=True)
    (src / ".agents").mkdir(parents=True)
    (src / "tests").mkdir(parents=True)
    (src / "assets").mkdir(parents=True)

    (src / "plugin.json").write_text('{"name":"demo","version":"1.0.0"}\n', encoding="utf-8")
    (src / "PLAN.md").write_text("do not copy\n", encoding="utf-8")
    (src / ".DS_Store").write_text("junk\n", encoding="utf-8")
    (src / ".git" / "config").write_text("secret\n", encoding="utf-8")
    (src / ".agents" / "proof_cmd").write_text("pytest\n", encoding="utf-8")
    (src / "tests" / "test_x.py").write_text("pass\n", encoding="utf-8")
    (src / "assets" / "logo.svg").write_text("<svg/>\n", encoding="utf-8")
    (src / "scripts" / "tool.py").write_text("print('hi')\n", encoding="utf-8")
    (src / "scripts" / ".DS_Store").write_text("junk\n", encoding="utf-8")
    (src / "scripts" / "__pycache__" / "tool.cpython-312.pyc").write_bytes(b"\x00\x01")

    # Seed stale files and __pycache__ in destination
    (dst / "scripts" / "__pycache__").mkdir(parents=True)
    (dst / "scripts" / "stale.py").write_text("old\n", encoding="utf-8")
    (dst / "scripts" / "__pycache__" / "stale.cpython-312.pyc").write_bytes(b"\x00\x02")

    first = _run_installer("--source", str(src), "--target", str(dst))
    assert first["dry_run"] is False
    assert set(first["added"]) == {"plugin.json", "assets/logo.svg", "scripts/tool.py"}
    assert "scripts/stale.py" in first["removed"]
    assert "scripts/__pycache__/stale.cpython-312.pyc" in first["removed"]

    assert (dst / "plugin.json").is_file()
    assert (dst / "assets" / "logo.svg").is_file()
    assert (dst / "scripts" / "tool.py").is_file()
    for forbidden in (".git", ".agents", "tests", "PLAN.md", ".DS_Store", "scripts/stale.py", "scripts/__pycache__"):
        assert not (dst / forbidden).exists(), f"Should not exist in target: {forbidden}"

    # Re-run should report everything unchanged
    second = _run_installer("--source", str(src), "--target", str(dst))
    assert second["added"] == []
    assert second["updated"] == []
    assert second["removed"] == []
    assert len(second["unchanged"]) == 3
