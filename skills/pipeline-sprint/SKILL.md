---
name: pipeline-sprint
description: Run a lane-filtered job discovery and scoring sprint, apply workspace exclusions and comp floors, score roles deterministically on a 0-100 ROI scale, update the Google Sheets / Excel pipeline via dual sync, and generate the daily Sniper vs. Blast queue. Use when scanning for new jobs, triaging leads, or refreshing the daily application queue.
---

# Pipeline Sprint

Discover, filter, score, and queue job leads strictly from the user's configured lanes, compensation floors, location rules, and exclusions.

`<PLUGIN_DIR>` refers to the directory containing this plugin's `plugin.json`.

## Workflow

### 1. Load Config & Exclusions
- Read `<workspace>/job_os.config.json` for:
  - `lanes` (target titles, `resume_track`, `profile_path`, `master_pdf_name`, `comp_floor_base`, `comp_floor_ote`, `keywords`)
  - `candidate.target_metros` and `candidate.work_modes`
  - `exclusions` (`companies`, `industries`, `title_keywords`, `comp_rules`)
  - `cadence.daily_sniper_target` and `cadence.daily_blast_target`
- Read `paths.workplace_profile` (if present) for qualitative role-fit green lights and red flags.
- If `cloud.pipeline.mode` is `dual_sync` or `gsheets_only`, run `sync_pipeline.py --direction status` first and inspect existing `Job_Key`s plus the live `Exclusions_Config` tab so you never duplicate or re-add excluded roles.

### 2. Source & Verify Live Postings
- Search ATS boards and career pages (Ashby, Greenhouse, Lever, company career pages, job aggregators) matching each configured lane's keywords and target metros/work modes.
- Verify every shortlisted URL is live before adding it to the pipeline. Record `Date_Posted` (or `Unknown`), `Work_Mode`, `Location_Verified` (compatible with `NJ_NY_Verified` in legacy sheets), `Base_Min`, `OTE_Min`, `OTE_Max`, and `Apply_URL`.
- Format `Job_Key` deterministically as `<Company>|<Role_Title>|<Posting_ID_or_Short_Hash>`.

### 3. Filter & Score (1–5 Fit + Deterministic 0–100 ROI)
- Mark roles failing any hard rule in `Exclusions_Config` or `config.exclusions` as `Filtered Out` with the exact reason in `Fit_Notes_Red_Flags`.
- Assign `Fit_Score` (1–5) against:
  - **Lane & Scope Fit:** Direct overlap with the lane's target role, seniority, and required skills.
  - **Comp Fit:** Verified base/OTE vs. `comp_floor_base` / `comp_floor_ote`.
  - **Location Fit:** Matches `target_metros` / `work_modes`.
  - **Workplace Profile Fit:** Green lights vs. red flags from `workplace_profile.md` (if present).
- Assign the best `Resume_Track` from `config.lanes`.

### 4. Score Full Pipeline & Generate Daily Queue (`02_Company_Research/_daily_sniper_queue.json`)
Export the `Pipeline!A1:Q500` tab to `/tmp/pipeline_sprint.tsv` and run the deterministic 0–100 ROI scorer:
```bash
python3 <PLUGIN_DIR>/scripts/score_pipeline.py \
  --config "<workspace>/job_os.config.json" \
  --tsv /tmp/pipeline_sprint.tsv \
  --write-handoff
```
This outputs the full Sections A–D Sprint Board (zero truncation on backlog):
- **A. Active Interviews & Finish-Line Blockers**
- **B. Ready-to-Submit Sniper Kits**
- **C. Next Recommended Targets** (Blast Lane up to `daily_blast_target` + Sniper Lane up to `daily_sniper_target`)
- **D. Full Unapplied Backlog** ranked Highest ROI to Lowest ROI
- Pass `--include-followups` only when you want overdue `Applied` follow-up dates listed as Section E.
- Writes `<research_dir>/_daily_sniper_queue.json` containing `date`, `sniper_picks[]`, `blast_companies[]`, and `blast_picks[]` (each mapped to `resume_track`, `profile_path`, and `master_pdf` from `config.lanes`, with CX/Debt/Commercial fallbacks).

### 5. Dual-Sync Pipeline
- Update the pipeline using the configured mode:
  - `dual_sync`: Update Google Sheets via `gsheets mutate append` / narrow `write` (or local `.xlsx` + `sync_pipeline.py --direction push`), then run:
    ```bash
    python3 <PLUGIN_DIR>/scripts/sync_pipeline.py --config "<workspace>/job_os.config.json" --direction pull
    ```
    so the local `00_Master_Job_Pipeline.xlsx` mirrors recalculated `Dashboard` and `Kanban_Board` formulas.
  - `gsheets_only`: Append/update directly via `gsheets mutate`.
  - `local_xlsx_only`: Update the local tracker and remind the user if `openpyxl` is needed for direct writes.
- Present the full Sections A–D Sprint Board and concise change summary (new roles added, filtered out count, top Sniper picks, and Blast picks).
