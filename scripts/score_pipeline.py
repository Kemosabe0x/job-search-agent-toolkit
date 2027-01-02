#!/usr/bin/env python3
"""
Full-pipeline ROI scorer and daily sprint board generator for Job Search OS.

Reads the tab-separated export of Pipeline!A1:Q500 (from `gsheets readonly read`),
scans the configured research directory (default 02_Company_Research/) using
directory metadata only (never opening cloud-synced compressed,dataless files),
scores every Status='New' row on a deterministic 0-100 ROI scale, outputs
Sections A-D in full (zero truncation on backlog), and optionally writes
02_Company_Research/_daily_sniper_queue.json for the Sniper Kit Builder.
Stdlib only.
"""

import argparse
import datetime
import json
import os
import re

DEFAULT_WORKSPACE = os.environ.get("JOB_TOOLKIT_WORKSPACE", os.getcwd())
ACTIVE_STATUSES = {"Recruiter Screen", "Hiring Mgr", "Final", "Offer"}
HOOK_KEYWORDS = (
    "ai",
    "llm",
    "agent",
    "mcp",
    "fintech",
    "credit",
    "debt",
    "api",
    "builder",
    "python",
    "sql",
    "automation",
    "lending",
    "payments",
    "onboarding",
    "implementation",
    "troubleshooting",
    "support engineer",
    "customer success",
    "revops",
    "sales ops",
)
GATE_KEYWORDS = ("loom", "video", "assignment", "take-home", "case study")


def norm_key(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def parse_money(val):
    digits = re.sub(r"[^0-9]", "", val or "")
    return int(digits) if digits else 0


def parse_date(val):
    text = (val or "").strip()
    if not text or text.lower() == "unknown":
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def load_config(config_path=None, workspace=None):
    """Load job_os.config.json if specified or present in workspace."""
    resolved_ws = os.path.abspath(workspace) if workspace else os.path.abspath(DEFAULT_WORKSPACE)
    cfg_path = None
    if config_path:
        cfg_path = os.path.abspath(config_path)
    else:
        cand = os.path.join(resolved_ws, "job_os.config.json")
        if os.path.isfile(cand):
            cfg_path = cand

    if cfg_path and os.path.isfile(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        if not workspace:
            ws_from_cfg = cfg.get("workspace_root") or os.path.dirname(cfg_path)
            resolved_ws = os.path.abspath(ws_from_cfg)
        return cfg, resolved_ws

    return {}, resolved_ws


def scan_existing_kits(research_dir):
    """Return dict mapping normalized company name -> (folder_name, has_kit_files)."""
    kits = {}
    if not os.path.isdir(research_dir):
        return kits
    for entry in sorted(os.listdir(research_dir)):
        if entry.startswith(".") or entry.startswith("_"):
            continue
        full = os.path.join(research_dir, entry)
        if not os.path.isdir(full):
            continue
        try:
            files = os.listdir(full)
        except OSError:
            files = []
        has_kit = any(f.endswith("_Resume.pdf") or f.endswith("_Dossier.md") for f in files)
        kits[norm_key(entry)] = (entry, has_kit)
    return kits


def load_tsv_rows(tsv_path):
    with open(tsv_path, "r", encoding="utf-8", errors="replace") as f:
        lines = [line.rstrip("\r\n") for line in f if "\t" in line]
    if not lines:
        return []
    header = lines[0].split("\t")
    rows = []
    for row_num, line in enumerate(lines[1:], start=2):
        parts = line.split("\t")
        if len(parts) < len(header):
            parts.extend([""] * (len(header) - len(parts)))
        item = dict(zip(header, parts))
        item["_row"] = row_num
        rows.append(item)
    return rows


def is_debt_role(row):
    lane = (row.get("Lane") or "").lower()
    track = (row.get("Resume_Track") or "").lower()
    blob = f"{row.get('Role_Title', '')} {row.get('Fit_Notes_Red_Flags', '')}".lower()
    if "debt" in lane or "tax" in lane or "financial_closing" in track:
        return True
    return any(
        term in blob
        for term in (
            "debt relief",
            "debt settlement",
            "debt consolidation",
            "debt resolution",
            "certified debt",
        )
    )


def is_cx_role(row):
    lane = (row.get("Lane") or "").lower()
    track = (row.get("Resume_Track") or "").lower()
    title = (row.get("Role_Title") or "").lower()
    if any(
        k in track
        for k in (
            "cx",
            "customer_experience",
            "tech_support",
            "technical_support",
            "csm",
            "implementation",
        )
    ):
        return True
    if any(
        k in lane
        for k in (
            "cx",
            "customer experience",
            "customer success",
            "technical support",
            "implementation",
            "revops",
        )
    ):
        return True
    return any(
        term in title
        for term in (
            "technical support engineer",
            "customer support engineer",
            "customer success manager",
            "customer experience",
            "implementation manager",
            "implementation specialist",
            "onboarding specialist",
            "onboarding manager",
            "forward-deployed support",
            "forward deployed support",
            "solutions support",
            "revenue operations",
            "revops",
            "sales operations",
            "sales ops",
        )
    )


def match_config_lane(row, config=None):
    """Match a pipeline row to a configured lane in job_os.config.json, if any."""
    lanes = (config or {}).get("lanes") or []
    if not lanes:
        return None

    row_track = (row.get("Resume_Track") or "").strip().lower()
    if row_track:
        for lane in lanes:
            if (lane.get("resume_track") or "").strip().lower() == row_track:
                return lane

    row_lane = (row.get("Lane") or "").strip().lower()
    if row_lane:
        for lane in lanes:
            lid = (lane.get("id") or "").strip().lower()
            label = (lane.get("label") or "").strip().lower()
            if row_lane in (lid, label):
                return lane

    blob = f"{row.get('Lane', '')} {row.get('Role_Title', '')} {row.get('Fit_Notes_Red_Flags', '')}".lower()
    best_lane = None
    best_hits = 0
    for lane in lanes:
        keywords = lane.get("keywords") or []
        hits = sum(1 for kw in keywords if kw and kw.lower() in blob)
        if hits > best_hits:
            best_hits = hits
            best_lane = lane
    return best_lane


def resume_track_for(row, config=None):
    lane = match_config_lane(row, config=config)
    if lane and lane.get("resume_track"):
        return lane["resume_track"]
    if is_debt_role(row):
        return "Financial_Closing"
    if is_cx_role(row):
        return "CX_TechSupport"
    return "Commercial_AI"


def profile_for(row, config=None):
    lane = match_config_lane(row, config=config)
    if lane and lane.get("profile_path"):
        return lane["profile_path"]
    if is_debt_role(row):
        return "01_Resumes/profiles/debt_settlement.json"
    if is_cx_role(row):
        return "01_Resumes/profiles/cx_technical_support.json"
    return "01_Resumes/profiles/commercial_ai_ae.json"


def master_pdf_for(row, config=None, file_prefix=None):
    lane = match_config_lane(row, config=config)
    if lane and lane.get("master_pdf_name"):
        return lane["master_pdf_name"]
    prefix = file_prefix or ((config or {}).get("candidate") or {}).get("file_prefix") or "Candidate"
    if is_debt_role(row):
        return f"{prefix}_Debt_Settlement_Master.pdf"
    if is_cx_role(row):
        return f"{prefix}_CX_Technical_Support_Master.pdf"
    return f"{prefix}_Commercial_AI_AE_Master.pdf"


def estimate_effective_ote(row):
    ote_max = parse_money(row.get("OTE_Max"))
    if ote_max > 0:
        return ote_max
    ote_min = parse_money(row.get("OTE_Min"))
    if ote_min > 0:
        return ote_min
    base_min = parse_money(row.get("Base_Min"))
    if base_min > 0:
        if is_cx_role(row):
            # CX / Technical Support / Implementation roles are mostly base pay (avoid 1.8x sales OTE inflation)
            return base_min
        return int(round(base_min * 1.8))
    return 0


def format_comp(row):
    base = (row.get("Base_Min") or "").strip()
    omin = (row.get("OTE_Min") or "").strip()
    omax = (row.get("OTE_Max") or "").strip()
    if omin and omax and omin != omax:
        return f"{omin}-{omax} OTE"
    if omax:
        return f"{omax} OTE"
    if omin:
        return f"{omin} OTE"
    if base:
        return f"{base}+ base"
    return "Undisclosed"


def score_row(row, today):
    try:
        fit = int((row.get("Fit_Score") or "0").strip())
    except ValueError:
        fit = 0

    # 1. Fit Score (0-40)
    fit_pts = {5: 40, 4: 28, 3: 10}.get(fit, 0)

    # 2. Comp Upside (0-25)
    eff_ote = estimate_effective_ote(row)
    if eff_ote >= 200_000:
        comp_pts = 25
    elif eff_ote >= 160_000:
        comp_pts = 20
    elif eff_ote >= 130_000:
        comp_pts = 15
    elif eff_ote >= 100_000:
        comp_pts = 10
    elif eff_ote > 0:
        comp_pts = 8
    else:
        comp_pts = 8

    # 3. Freshness (0-20)
    d_found = parse_date(row.get("Date_Found"))
    if d_found is not None:
        age_days = max(0, (today - d_found).days)
    else:
        age_days = 99
    if age_days <= 2:
        fresh_pts = 20
    elif age_days <= 5:
        fresh_pts = 16
    elif age_days <= 10:
        fresh_pts = 11
    elif age_days <= 18:
        fresh_pts = 6
    else:
        fresh_pts = 2

    # 4. Work Mode Fit (0-10)
    mode = (row.get("Work_Mode") or "").strip().lower()
    if "remote" in mode:
        mode_pts = 10
    elif "hybrid" in mode:
        mode_pts = 8
    elif "on-site" in mode or "onsite" in mode:
        mode_pts = 6
    else:
        mode_pts = 5

    # 5. Domain / Hook Bonus (0-5)
    blob = f"{row.get('Lane', '')} {row.get('Fit_Notes_Red_Flags', '')}".lower()
    hook_pts = 5 if any(k in blob for k in HOOK_KEYWORDS) else 3

    total = fit_pts + comp_pts + fresh_pts + mode_pts + hook_pts
    return {
        "roi": total,
        "fit": fit,
        "eff_ote": eff_ote,
        "age_days": age_days,
        "comp_label": format_comp(row),
    }


def extract_tuning_angle(row):
    notes = (row.get("Fit_Notes_Red_Flags") or "").strip()
    if not notes:
        return f"Align headline & summary to {row.get('Lane', 'Commercial SaaS')} buyer motion."
    short = notes.split(".")[0].strip()
    if len(short) > 125:
        short = short[:122].rstrip() + "..."
    return short


def is_sniper_candidate(row, meta):
    if is_debt_role(row):
        return False
    if meta["age_days"] > 14:
        return False
    mode = (row.get("Work_Mode") or "").lower()
    notes = (row.get("Fit_Notes_Red_Flags") or "").lower()
    if is_cx_role(row):
        if meta["eff_ote"] >= 90_000:
            return True
        if "hybrid" in mode or "on-site" in mode or "onsite" in mode:
            return True
        return any(
            k in notes
            for k in (
                "api",
                "sql",
                "python",
                "mcp",
                "llm",
                "ai",
                "salesforce",
                "hubspot",
                "implementation",
                "onboarding",
                "troubleshooting",
            )
        )
    if meta["eff_ote"] >= 160_000:
        return True
    if "hybrid" in mode or "on-site" in mode or "onsite" in mode:
        return True
    if any(
        k in notes
        for k in ("agent", "mcp", "claude", "llm", "ai-builder", "build", "founding", "api")
    ):
        return True
    return False


def is_blast_candidate(row):
    mode = (row.get("Work_Mode") or "").lower()
    return "remote" in mode or is_debt_role(row)


def backlog_action_tag(row, meta):
    if meta["fit"] <= 3:
        return "Skip / Archive (Fit 3)"
    if is_debt_role(row):
        return "Verify Live -> Blast (Debt PDF)" if meta["age_days"] > 14 else "Blast (Debt PDF)"
    if is_cx_role(row):
        if meta["age_days"] > 14:
            return "Verify Live -> Blast (CX PDF)"
        return "Sniper Next (CX)" if is_sniper_candidate(row, meta) else "Blast (CX PDF)"
    mode = (row.get("Work_Mode") or "").lower()
    if meta["age_days"] > 14:
        if meta["eff_ote"] >= 220_000 and ("hybrid" in mode or "on-site" in mode or "onsite" in mode):
            return "Verify Live -> Sniper?"
        return "Verify Live -> Blast"
    if is_sniper_candidate(row, meta):
        return "Sniper Next"
    return "Blast (Commercial PDF)"


def md_escape(text):
    return (text or "").replace("|", "/").replace("\n", " ").strip()


def main():
    parser = argparse.ArgumentParser(description="Score full job pipeline and output daily sprint board.")
    parser.add_argument("--tsv", required=True, help="Path to TSV exported from Pipeline!A1:Q500")
    parser.add_argument("--config", default=None, help="Path to job_os.config.json")
    parser.add_argument("--workspace", default=None, help="Workspace root directory")
    parser.add_argument("--file-prefix", default=None, help="Override candidate filename prefix for master PDFs")
    parser.add_argument("--sender-email", default=None, help="Override inbox-monitoring email label in footer")
    parser.add_argument("--today", default=None, help="Override today's date (YYYY-MM-DD)")
    parser.add_argument("--write-handoff", action="store_true", help="Write <research_dir>/_daily_sniper_queue.json")
    parser.add_argument("--include-followups", action="store_true", help="Print overdue Applied follow-ups section")
    args = parser.parse_args()

    config, workspace_root = load_config(config_path=args.config, workspace=args.workspace)
    paths_cfg = config.get("paths") or {}
    cadence_cfg = config.get("cadence") or {}
    candidate_cfg = config.get("candidate") or {}
    mailbox_cfg = config.get("mailbox") or {}

    research_rel = paths_cfg.get("research_dir") or "02_Company_Research"
    research_dir = research_rel if os.path.isabs(research_rel) else os.path.join(workspace_root, research_rel)
    file_prefix = args.file_prefix or candidate_cfg.get("file_prefix") or "Candidate"
    sender_email = (
        args.sender_email
        or mailbox_cfg.get("sender_email")
        or candidate_cfg.get("email")
        or "your-email@example.com"
    )
    daily_sniper_target = int(cadence_cfg.get("daily_sniper_target") or 5)
    daily_blast_target = int(cadence_cfg.get("daily_blast_target") or 3)

    today = parse_date(args.today) if args.today else datetime.date.today()
    kits = scan_existing_kits(research_dir)
    rows = load_tsv_rows(args.tsv)

    applied_rows = [r for r in rows if (r.get("Status") or "").strip() == "Applied"]
    active_rows = [r for r in rows if (r.get("Status") or "").strip() in ACTIVE_STATUSES]
    new_rows = [r for r in rows if (r.get("Status") or "").strip() == "New"]

    scored_new = []
    for r in new_rows:
        meta = score_row(r, today)
        comp_n = norm_key(r.get("Company"))
        folder_name, has_kit = kits.get(comp_n, (None, False))
        meta["folder_name"] = folder_name
        meta["has_kit"] = has_kit
        scored_new.append((meta, r))

    scored_new.sort(
        key=lambda x: (-x[0]["roi"], -x[0]["fit"], x[0]["age_days"], -x[0]["eff_ote"], x[1].get("Company", ""))
    )

    # A. Active interviews + New rows with existing kit & explicit custom gate (e.g. Loom/video)
    finish_line = []
    finish_keys = set()
    for meta, r in scored_new:
        blob = (r.get("Fit_Notes_Red_Flags") or "").lower()
        if meta["has_kit"] and any(g in blob for g in GATE_KEYWORDS):
            finish_line.append((meta, r))
            finish_keys.add(r.get("Job_Key") or (r.get("Company"), r.get("Role_Title")))

    # B. Ready-to-submit Sniper Kits (Status='New' with existing kit, excluding finish_line)
    ready_kits = [
        (meta, r)
        for meta, r in scored_new
        if meta["has_kit"] and (r.get("Job_Key") or (r.get("Company"), r.get("Role_Title"))) not in finish_keys
    ]

    # C. Next recommended targets without a kit yet (Fit >= 4)
    no_kit_fit4 = [(meta, r) for meta, r in scored_new if not meta["has_kit"] and meta["fit"] >= 4]
    blast_picks = []
    sniper_picks = []
    chosen_keys = set()

    # Reserve up to daily_blast_target Blast Lane roles (remote/debt roles without custom dossier)
    for meta, r in no_kit_fit4:
        if len(blast_picks) >= daily_blast_target:
            break
        key = r.get("Job_Key") or (r.get("Company"), r.get("Role_Title"))
        if is_blast_candidate(r) and not is_sniper_candidate(r, meta):
            blast_picks.append((meta, r))
            chosen_keys.add(key)

    # If fewer than daily_blast_target pure Blast picks, fill from remaining remote/debt Fit >= 4 roles
    if len(blast_picks) < daily_blast_target:
        for meta, r in no_kit_fit4:
            if len(blast_picks) >= daily_blast_target:
                break
            key = r.get("Job_Key") or (r.get("Company"), r.get("Role_Title"))
            if key in chosen_keys:
                continue
            if is_blast_candidate(r):
                blast_picks.append((meta, r))
                chosen_keys.add(key)

    # Pick up to daily_sniper_target Sniper Lane roles (fresh <= 14d, non-debt, high-signal, no kit yet)
    for meta, r in no_kit_fit4:
        if len(sniper_picks) >= daily_sniper_target:
            break
        key = r.get("Job_Key") or (r.get("Company"), r.get("Role_Title"))
        if key in chosen_keys:
            continue
        if is_sniper_candidate(r, meta):
            sniper_picks.append((meta, r))
            chosen_keys.add(key)

    # D. Full Unapplied Backlog (all remaining Status='New' rows, ZERO truncation)
    already_listed = set(finish_keys)
    already_listed.update(r.get("Job_Key") or (r.get("Company"), r.get("Role_Title")) for _, r in ready_kits)
    already_listed.update(chosen_keys)
    backlog = [
        (meta, r)
        for meta, r in scored_new
        if (r.get("Job_Key") or (r.get("Company"), r.get("Role_Title"))) not in already_listed
    ]

    # Optional handoff JSON
    if args.write_handoff:
        handoff_path = os.path.join(research_dir, "_daily_sniper_queue.json")
        payload = {
            "date": today.isoformat(),
            "sniper_picks": [
                {
                    "company": r.get("Company", ""),
                    "role_title": r.get("Role_Title", ""),
                    "apply_url": r.get("Apply_URL", ""),
                    "fit_score": meta["fit"],
                    "work_mode": r.get("Work_Mode", ""),
                    "resume_track": resume_track_for(r, config=config),
                    "profile_path": profile_for(r, config=config),
                    "master_pdf": master_pdf_for(r, config=config, file_prefix=file_prefix),
                    "tuning_angle": extract_tuning_angle(r),
                }
                for meta, r in sniper_picks
            ],
            "blast_companies": [r.get("Company", "") for _, r in blast_picks],
            "blast_picks": [
                {
                    "company": r.get("Company", ""),
                    "role_title": r.get("Role_Title", ""),
                    "apply_url": r.get("Apply_URL", ""),
                    "fit_score": meta["fit"],
                    "work_mode": r.get("Work_Mode", ""),
                    "resume_track": resume_track_for(r, config=config),
                    "profile_path": profile_for(r, config=config),
                    "master_pdf": master_pdf_for(r, config=config, file_prefix=file_prefix),
                }
                for meta, r in blast_picks
            ],
        }
        os.makedirs(research_dir, exist_ok=True)
        with open(handoff_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")

    # Output Markdown
    print(f"## Pipeline Sprint Board ({today.isoformat()})")
    print(
        f"**Snapshot:** {len(applied_rows)} Applied (inbox-monitored) | "
        f"{len(active_rows)} Active Interviews | "
        f"{len(ready_kits) + len(finish_line)} Ready Kits (`New` w/ folder) | "
        f"{len(new_rows)} Total Unapplied (`Status='New'`)"
    )
    print()

    print("### A. Active Interviews & Finish-Line Blockers")
    if not active_rows and not finish_line:
        print("None.")
    else:
        print("| Company | Role | Status | Action / Blocker | Link |")
        print("| :--- | :--- | :--- | :--- | :--- |")
        for r in active_rows:
            print(
                f"| {md_escape(r.get('Company'))} | {md_escape(r.get('Role_Title'))} | "
                f"`{md_escape(r.get('Status'))}` | Next action: `{md_escape(r.get('Next_Action_Date') or 'TBD')}` | "
                f"[Link]({r.get('Apply_URL', '')}) |"
            )
        for meta, r in finish_line:
            print(
                f"| {md_escape(r.get('Company'))} | {md_escape(r.get('Role_Title'))} | "
                f"`New (Finish Kit)` | Custom gate (e.g. Loom/video) · Folder: `{research_rel}/{meta['folder_name']}/` | "
                f"[Link]({r.get('Apply_URL', '')}) |"
            )
    print()

    print("### B. Ready-to-Submit Sniper Kits (Already Built)")
    if not ready_kits:
        print("None.")
    else:
        print("| ROI | Fit | Company | Role | Work Mode | Comp | Local Folder | Link |")
        print("| :---: | :---: | :--- | :--- | :--- | :--- | :--- | :--- |")
        for meta, r in ready_kits:
            print(
                f"| {meta['roi']} | {meta['fit']} | {md_escape(r.get('Company'))} | "
                f"{md_escape(r.get('Role_Title'))} | {md_escape(r.get('Work_Mode'))} | "
                f"{md_escape(meta['comp_label'])} | `{research_rel}/{meta['folder_name']}/` | "
                f"[Apply]({r.get('Apply_URL', '')}) |"
            )
    print()

    print("### C. Next Recommended Targets (No Kit Yet)")
    print(f"**Blast Lane (Top {daily_blast_target} — Submit with Master PDF, No Dossier)**")
    if not blast_picks:
        print("None.")
    else:
        print("| ROI | Fit | Company | Role | Work Mode | Comp | Master PDF | Link |")
        print("| :---: | :---: | :--- | :--- | :--- | :--- | :--- | :--- |")
        for meta, r in blast_picks:
            mpdf = master_pdf_for(r, config=config, file_prefix=file_prefix)
            print(
                f"| {meta['roi']} | {meta['fit']} | {md_escape(r.get('Company'))} | "
                f"{md_escape(r.get('Role_Title'))} | {md_escape(r.get('Work_Mode'))} | "
                f"{md_escape(meta['comp_label'])} | `{mpdf}` | "
                f"[Apply]({r.get('Apply_URL', '')}) |"
            )
    print()

    print(f"**Sniper Lane (Top {daily_sniper_target} — Custom Kit Queue)**")
    if not sniper_picks:
        print("None.")
    else:
        print("| ROI | Fit | Company | Role | Work Mode | Comp | Tuning Angle | Link |")
        print("| :---: | :---: | :--- | :--- | :--- | :--- | :--- | :--- |")
        for meta, r in sniper_picks:
            print(
                f"| {meta['roi']} | {meta['fit']} | {md_escape(r.get('Company'))} | "
                f"{md_escape(r.get('Role_Title'))} | {md_escape(r.get('Work_Mode'))} | "
                f"{md_escape(meta['comp_label'])} | {md_escape(extract_tuning_angle(r))} | "
                f"[Apply]({r.get('Apply_URL', '')}) |"
            )
    print()

    print(f"### D. Full Unapplied Backlog — Ranked Highest ROI to Lowest ({len(backlog)} Remaining)")
    if not backlog:
        print("Backlog is clear.")
    else:
        print("| # | ROI | Fit | Age | Company | Role | Work Mode | Comp | Action Tag | Link |")
        print("| :---: | :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- | :--- |")
        for idx, (meta, r) in enumerate(backlog, start=1):
            tag = backlog_action_tag(r, meta)
            age_str = f"{meta['age_days']}d" if meta["age_days"] < 99 else "?"
            print(
                f"| {idx} | {meta['roi']} | {meta['fit']} | {age_str} | "
                f"{md_escape(r.get('Company'))} | {md_escape(r.get('Role_Title'))} | "
                f"{md_escape(r.get('Work_Mode'))} | {md_escape(meta['comp_label'])} | "
                f"{tag} | [Apply]({r.get('Apply_URL', '')}) |"
            )
    print()

    if args.include_followups:
        overdue = [
            r for r in applied_rows
            if (r.get("Next_Action_Date") or "").strip() and r["Next_Action_Date"].strip() <= today.isoformat()
        ]
        print(f"### E. Overdue Applied Follow-Ups ({len(overdue)})")
        if not overdue:
            print("None.")
        else:
            for r in overdue:
                print(
                    f"- Row {r['_row']}: **{r.get('Company')}** — {r.get('Role_Title')} "
                    f"(Next Action: `{r.get('Next_Action_Date')}`)"
                )
    else:
        print(
            f"_Inbox Monitoring: {len(applied_rows)} Applied leads are passively monitored "
            f"via `{sender_email}` (pass `--include-followups` to list overdue dates)._"
        )

    if args.write_handoff:
        print(
            f"\n_Handoff written: `{research_rel}/_daily_sniper_queue.json` "
            f"({len(sniper_picks)} sniper picks, {len(blast_picks)} blast companies)._"
        )


if __name__ == "__main__":
    main()
