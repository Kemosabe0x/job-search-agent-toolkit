#!/usr/bin/env python3
"""
Non-destructive workspace scaffolder for Job Search OS.

Creates the standard directory structure, copies generic starter voice templates,
and writes job_os.config.json (never overwriting existing files unless --force).
Stdlib only.
"""

import argparse
import json
import os
import re
import shutil
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(SCRIPT_DIR)
TEMPLATES_DIR = os.path.join(PLUGIN_DIR, "templates")

WORKSPACE_DIRS = [
    "01_Resumes/Inbox",
    "01_Resumes/Master",
    "01_Resumes/profiles",
    "01_Resumes/Cover_Letters",
    "01_Resumes/Assessments",
    "02_Company_Research",
    "03_Offers_Comp_Models",
]


def slugify_id(text):
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip()).strip("_")
    return slug.lower() or "primary"


def prefixify_name(full_name):
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", full_name.strip()).strip("_")
    return cleaned or "Candidate"


def build_default_config(args, ws_root):
    if args.config_json:
        with open(args.config_json, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        cfg.setdefault("workspace_root", ws_root)
        return cfg

    full_name = args.name or "Your Name"
    file_prefix = prefixify_name(full_name)
    lane_label = args.lane or "Primary Target Role"
    lane_id = slugify_id(lane_label)
    track = re.sub(r"[^a-zA-Z0-9]+", "_", lane_label.strip()).strip("_") or "Primary"

    return {
        "version": "0.1.0",
        "workspace_root": ws_root,
        "candidate": {
            "full_name": full_name,
            "file_prefix": file_prefix,
            "location": args.location or "",
            "email": args.email or "",
            "phone": args.phone or "",
            "target_metros": [m.strip() for m in (args.metros or "").split(",") if m.strip()],
            "work_modes": ["Remote", "Hybrid"],
        },
        "lanes": [
            {
                "id": lane_id,
                "label": lane_label,
                "resume_track": track,
                "profile_path": f"01_Resumes/profiles/{lane_id}.json",
                "master_pdf_name": f"{file_prefix}_{track}_Master.pdf",
                "comp_floor_base": args.comp_floor_base,
                "comp_floor_ote": args.comp_floor_ote,
                "keywords": [],
            }
        ],
        "exclusions": {
            "companies": [],
            "industries": [],
            "title_keywords": [],
            "comp_rules": ["No 100% commission / 1099-only roles"],
        },
        "paths": {
            "resumes_dir": "01_Resumes",
            "research_dir": "02_Company_Research",
            "offers_dir": "03_Offers_Comp_Models",
            "voice_profile": "01_Resumes/voice_profile.md",
            "voice_rules": "01_Resumes/voice_rules.json",
            "workplace_profile": "01_Resumes/workplace_profile.md",
            "local_pipeline_xlsx": "00_Master_Job_Pipeline.xlsx",
            "local_fallback_profiles_dir": None,
        },
        "cloud": {
            "storage": {
                "provider": args.storage_provider,
                "account_label": None,
                "root_folder_id": None,
                "folders": {
                    "resumes": None,
                    "company_research": None,
                    "offers": None,
                },
            },
            "pipeline": {
                "mode": args.pipeline_mode,
                "gsheets_account_label": None,
                "spreadsheet_id": None,
                "local_xlsx_path": "00_Master_Job_Pipeline.xlsx",
            },
        },
        "mailbox": {
            "provider": args.mailbox_provider,
            "account_label": None,
            "sender_email": args.email or None,
            "draft_mode": "draft_only",
        },
        "rendering": {
            "layout": "single",
            "accent_color": "#0F4C5C",
            "font": "Arial",
            "chrome_bin_override": None,
        },
        "cadence": {
            "daily_sniper_target": 5,
            "daily_blast_target": 3,
            "followup_cadence_days": [5, 10, 14],
        },
    }


def parse_args():
    parser = argparse.ArgumentParser(description="Scaffold a new Job Search OS workspace.")
    parser.add_argument("--workspace", required=True, help="Target workspace directory")
    parser.add_argument("--config-json", default=None, help="Optional prebuilt config JSON to write")
    parser.add_argument("--name", default=None, help="Candidate full name")
    parser.add_argument("--email", default=None, help="Candidate email")
    parser.add_argument("--phone", default=None, help="Candidate phone")
    parser.add_argument("--location", default=None, help="Candidate city/state")
    parser.add_argument("--metros", default=None, help="Comma-separated target metros")
    parser.add_argument("--lane", default=None, help="Initial target role/lane label")
    parser.add_argument("--comp-floor-base", type=int, default=None, help="Minimum base salary")
    parser.add_argument("--comp-floor-ote", type=int, default=None, help="Minimum OTE")
    parser.add_argument("--storage-provider", choices=["gdrive", "local_only"], default="local_only")
    parser.add_argument("--pipeline-mode", choices=["dual_sync", "gsheets_only", "local_xlsx_only"], default="local_xlsx_only")
    parser.add_argument("--mailbox-provider", choices=["gmail", "outlook", "imap_smtp", "draft_files_only"], default="draft_files_only")
    parser.add_argument("--force", action="store_true", help="Overwrite existing config and starter templates")
    return parser.parse_args()


def main():
    args = parse_args()
    ws_root = os.path.abspath(args.workspace)
    created = []
    skipped = []

    for rel in WORKSPACE_DIRS:
        full = os.path.join(ws_root, rel)
        if not os.path.isdir(full):
            os.makedirs(full, exist_ok=True)
            created.append(rel + "/")
        else:
            skipped.append(rel + "/")

    template_copies = [
        ("voice_profile.template.md", "01_Resumes/voice_profile.md"),
        ("voice_rules.default.json", "01_Resumes/voice_rules.json"),
    ]
    for src_name, dst_rel in template_copies:
        src = os.path.join(TEMPLATES_DIR, src_name)
        dst = os.path.join(ws_root, dst_rel)
        if args.force or not os.path.exists(dst):
            shutil.copy2(src, dst)
            created.append(dst_rel)
        else:
            skipped.append(dst_rel)

    cfg_path = os.path.join(ws_root, "job_os.config.json")
    if args.force or not os.path.exists(cfg_path):
        cfg = build_default_config(args, ws_root)
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
            f.write("\n")
        created.append("job_os.config.json")
    else:
        skipped.append("job_os.config.json")

    print(json.dumps({"workspace": ws_root, "created": created, "skipped": skipped}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
