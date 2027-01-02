---
name: job-os-intake
description: Interactive 5-phase onboarding and recalibration wizard for Job Search OS. Interviews the user on goals, lanes, and guardrails; ingests existing resumes/CVs into grounded 1-page master profiles; calibrates voice and workplace profiles; connects cloud storage, Google Sheets/Excel dual-sync, and mailbox of choice; and runs a smoke test. Use when setting up a new job search workspace, adding a resume track, recalibrating voice, or reconnecting accounts.
---

# Job Search OS Intake & Onboarding

Onboard a new user into a fully configured, grounded, ready-to-run Job Search OS workspace (or re-run any single phase later to add a resume track, recalibrate voice, or reconnect accounts).

`<PLUGIN_DIR>` refers to the directory containing this plugin's `plugin.json` (two levels above this `SKILL.md`).

## When Jumping to a Single Phase
If the user asks for just one update (e.g., *"add a new resume track"*, *"recalibrate my voice profile"*, *"switch my mailbox provider"*), run only that phase, update `<workspace>/job_os.config.json`, and run the relevant check from Phase 5.

---

## Phase 1: Goals, Lanes & Guardrails
Interview the user concisely (use `ask_question` where multiple choice fits) to capture:
1. **Candidate basics:** Full name, city/state, email, phone, and filename prefix (e.g., `Alex_Rivera`).
2. **Target lanes (1–3 tracks):** Exact job titles/families (e.g., `Product Manager`, `Solutions Engineer`, `Commercial AE`), seniority level, and target keywords.
3. **Location & work modes:** `Remote`, `Hybrid`, `On-site`, and target metro areas/commute rules.
4. **Compensation floors:** Minimum base salary and minimum OTE/total comp per lane.
5. **Hard exclusions:** Current/past employers to skip, excluded industries, title keywords, and comp rules (e.g., no 100% commission or 1099-only roles).
6. **Daily cadence:** Target Sniper (deep-tailored) roles per day, Blast (fast-apply) roles per day, and follow-up cadence in days (default: `[5, 10, 14]`).

Scaffold the workspace first if `job_os.config.json` does not exist yet:
```bash
python3 <PLUGIN_DIR>/scripts/init_workspace.py --workspace "<workspace>" \
  --name "<full_name>" --email "<email>" --location "<location>" --lane "<primary_lane>"
```
Then write the full captured settings into `<workspace>/job_os.config.json`.

---

## Phase 2: Resume/CV Ingestion & Master Profile Builder
1. Ask the user to drop existing resumes, CVs, LinkedIn PDF exports, or work summaries into `01_Resumes/Inbox/` (or share Google Drive links).
2. Read every provided file and extract verified facts: employers, dates, titles, tools, skills, certifications, education, and accomplishments.
3. **Ground & strengthen without fabricating:** For any vague or unquantified bullet, ask the user targeted follow-up questions (e.g., team size, volume, revenue/cost impact, latency/accuracy gains, tools used). Never invent numbers, employers, or skills.
4. Save one canonical JSON profile per lane at `01_Resumes/profiles/<lane_id>.json` matching `<PLUGIN_DIR>/templates/profile.schema.json`.
5. Build each 1-page Master PDF + DOCX:
   ```bash
   python3 <PLUGIN_DIR>/scripts/build_resume.py \
     --config "<workspace>/job_os.config.json" \
     --profile "01_Resumes/profiles/<lane_id>.json" \
     --out-prefix "01_Resumes/Master/<file_prefix>_<resume_track>_Master"
   ```
6. Review the generated master resume summary with the user before proceeding.

---

## Phase 3: Voice & Optional Workplace Profile Calibration
1. Ask for 1–2 raw writing samples the user actually wrote (an email, Slack message, or project recap) plus 3–6 domain terms they naturally use and any extra banned clichés/phrases.
2. Update `01_Resumes/voice_profile.md` with their tone, natural terminology, and writing samples.
3. Update `01_Resumes/voice_rules.json` (starting from `<PLUGIN_DIR>/templates/voice_rules.default.json`) with any custom banned terms or contrast patterns.
4. Optionally ask if they have a workplace/personality assessment PDF (e.g., Criteria, CliftonStrengths, DISC, Enneagram) to drop into `01_Resumes/Assessments/`. If provided, distill strengths, stressors, interview probes, and role-fit green/red flags into `01_Resumes/workplace_profile.md`.

---

## Phase 4: Connected Accounts & Cloud Provisioning
1. Run `list_plugin_accounts` to inspect connected plugins (`gdrive`, `gsheets`, `gmail`, etc.).
2. **Storage & Pipeline Tracker:**
   - Ask the user to pick a mode: `dual_sync` (Google Sheets + local `.xlsx` kept in sync — recommended), `gsheets_only`, or `local_xlsx_only`.
   - If using Google Drive / Google Sheets and the accounts are not connected, guide the user to sign in (or use `search_marketplace` to surface the plugin card) and pause until connected.
   - If connecting Google Drive, either link an existing root folder or create `<Year> Job Search/` with `01_Resumes`, `02_Company_Research`, and `03_Offers_Comp_Models` subfolders via `gdrive mutate mkdir`. Save IDs in `cloud.storage`.
   - If connecting Google Sheets, either link an existing spreadsheet matching `<PLUGIN_DIR>/templates/pipeline_schema.json` or create one via `gsheets mutate create` with tabs `Pipeline`, `Dashboard`, `Exclusions_Config`, and `Kanban_Board`, seeding `Exclusions_Config` with their Phase 1 rules. Save `spreadsheet_id` and `gsheets_account_label` in `cloud.pipeline`.
3. **Mailbox of Choice:**
   - Ask the user which mailbox provider they want for outreach drafts and reply tracking:
     - **`gmail`:** Verify connected `gmail` plugin account (save `AGY_ACCOUNT` value in `mailbox.account_label`). Default `draft_mode: "draft_only"`.
     - **`outlook`:** Check if an Outlook / Microsoft 365 plugin or MCP server is installed (or check `search_marketplace`). If unavailable, configure fallback `.eml` draft generation and note the upgrade path.
     - **`imap_smtp`:** Works with Fastmail, Proton Bridge, iCloud, or custom mail servers. Save non-secret `imap_host`, `imap_port`, `smtp_host`, `smtp_port`, `username`, and `password_env_var` in `mailbox.imap_smtp`. **Never** write plaintext passwords into `job_os.config.json`.
     - **`draft_files_only`:** Zero-auth local mode writing ready-to-send `.md` and `.eml` files inside `02_Company_Research/<Company>/outreach_drafts/`.

---

## Phase 5: Smoke Test & Optional Automations
1. Verify `job_os.config.json` parses cleanly and all lane profiles render 1-page Master PDFs with `Voice Audit: PASS`.
2. If `dual_sync` is enabled, run:
   ```bash
   python3 <PLUGIN_DIR>/scripts/sync_pipeline.py --config "<workspace>/job_os.config.json" --direction status
   ```
   and confirm local `.xlsx` and Google Sheets communicate cleanly (run `--direction pull` once to seed the local workbook if missing).
3. Offer optional recurring `/schedule` automations (user sets them up via `/schedule` or the Automation skill):
   - Daily Sniper Scan (`pipeline-sprint`)
   - Daily Kit Builder (`job-application-kit`)
   - Weekly Follow-up Sweep (`outreach-followup`)
4. Return a crisp setup summary showing configured lanes, cloud/sheet links, mailbox mode, and the next recommended command.
