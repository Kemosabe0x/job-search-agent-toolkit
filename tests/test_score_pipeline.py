import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "score_pipeline.py"
SAMPLE_TSV = REPO_ROOT / "examples" / "pipeline_sample.tsv"


def _load_module():
    spec = importlib.util.spec_from_file_location("score_pipeline", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_sample_tsv_board_and_handoff(tmp_path):
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(SCRIPT),
            "--tsv",
            str(SAMPLE_TSV),
            "--workspace",
            str(tmp_path),
            "--today",
            "2026-12-29",
            "--write-handoff",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    out = proc.stdout
    assert "## Pipeline Sprint Board (2026-12-29)" in out
    assert "### A. Active Interviews & Finish-Line Blockers" in out
    assert "### B. Ready-to-Submit Sniper Kits (Already Built)" in out
    assert "### C. Next Recommended Targets (No Kit Yet)" in out
    assert "### D. Full Unapplied Backlog" in out
    assert "your-email@example.com" in out

    handoff_path = tmp_path / "02_Company_Research" / "_daily_sniper_queue.json"
    assert handoff_path.is_file()
    handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
    assert handoff["date"] == "2026-12-29"
    assert isinstance(handoff["sniper_picks"], list) and handoff["sniper_picks"]
    assert isinstance(handoff["blast_companies"], list)
    assert isinstance(handoff["blast_picks"], list)
    assert len(handoff["blast_companies"]) == len(handoff["blast_picks"])

    for pick in handoff["sniper_picks"]:
        for key in ("company", "role_title", "apply_url", "fit_score", "work_mode", "resume_track", "profile_path", "master_pdf", "tuning_angle"):
            assert key in pick


def test_cx_lane_no_ote_inflation_and_tagging():
    mod = _load_module()
    cx_row = {
        "Lane": "Customer Success",
        "Resume_Track": "",
        "Role_Title": "Technical Support Engineer",
        "Base_Min": "$110,000",
        "OTE_Min": "",
        "OTE_Max": "",
        "Fit_Score": "4",
        "Date_Found": "2026-12-28",
        "Work_Mode": "Remote (US)",
        "Fit_Notes_Red_Flags": "Python, SQL, and API troubleshooting.",
    }
    assert mod.is_cx_role(cx_row) is True
    assert mod.estimate_effective_ote(cx_row) == 110_000
    assert mod.resume_track_for(cx_row) == "CX_TechSupport"
    assert mod.profile_for(cx_row) == "01_Resumes/profiles/cx_technical_support.json"
    assert mod.master_pdf_for(cx_row) == "Candidate_CX_Technical_Support_Master.pdf"

    today = mod.parse_date("2026-12-29")
    meta = mod.score_row(cx_row, today)
    assert meta["eff_ote"] == 110_000
    assert mod.backlog_action_tag(cx_row, meta) == "Sniper Next (CX)"

    # Non-CX sales role with only Base_Min still multiplies by 1.8x
    ae_row = {
        "Lane": "Commercial SaaS",
        "Role_Title": "Account Executive",
        "Base_Min": "$100,000",
        "OTE_Min": "",
        "OTE_Max": "",
    }
    assert mod.is_cx_role(ae_row) is False
    assert mod.estimate_effective_ote(ae_row) == 180_000


def test_config_driven_lanes_prefix_sender_and_cadence(tmp_path):
    cfg = {
        "version": "2.0.0",
        "workspace_root": str(tmp_path),
        "candidate": {
            "full_name": "Jordan Lee",
            "file_prefix": "Jordan_Lee",
            "location": "Austin, TX",
            "email": "jordan@example.com",
        },
        "mailbox": {
            "provider": "draft_files_only",
            "sender_email": "tracker@example.org",
        },
        "paths": {
            "research_dir": "research_custom",
        },
        "cadence": {
            "daily_sniper_target": 2,
            "daily_blast_target": 1,
        },
        "lanes": [
            {
                "id": "ai_saas",
                "label": "AI SaaS",
                "resume_track": "AI_Builder_AE",
                "profile_path": "01_Resumes/profiles/ai_builder.json",
                "master_pdf_name": "Jordan_Lee_AI_Builder_Master.pdf",
                "keywords": ["agent", "workflow"],
            }
        ],
    }
    cfg_path = tmp_path / "job_os.config.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(SCRIPT),
            "--config",
            str(cfg_path),
            "--tsv",
            str(SAMPLE_TSV),
            "--today",
            "2026-12-29",
            "--write-handoff",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    out = proc.stdout
    assert "tracker@example.org" in out
    assert "Blast Lane (Top 1" in out
    assert "Sniper Lane (Top 2" in out
    assert "Jordan_Lee_Debt_Settlement_Master.pdf" in out or "Jordan_Lee_Commercial_AI_AE_Master.pdf" in out

    handoff_path = tmp_path / "research_custom" / "_daily_sniper_queue.json"
    assert handoff_path.is_file()
    handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
    assert len(handoff["blast_picks"]) <= 1
    assert len(handoff["sniper_picks"]) <= 2
    acme_picks = [p for p in handoff["sniper_picks"] if p["company"] == "AcmeAI"]
    assert acme_picks, "Expected AcmeAI to match configured AI SaaS lane in sniper_picks"
    assert acme_picks[0]["resume_track"] == "AI_Builder_AE"
    assert acme_picks[0]["profile_path"] == "01_Resumes/profiles/ai_builder.json"
    assert acme_picks[0]["master_pdf"] == "Jordan_Lee_AI_Builder_Master.pdf"
