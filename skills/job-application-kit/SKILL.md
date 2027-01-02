---
name: job-application-kit
description: Research a target company and live job posting, decode real role expectations, find hiring-manager contact info, tailor a grounded 1-page ATS resume and optional cover letter in the candidate's voice, and draft direct outreach synced with the workspace config. Use when preparing a job application, researching a company or ATS link, or tailoring resume bullets.
---

# Job Application Kit

Turn a target company and live ATS URL into a verified application dossier, named hiring-manager contact details, grounded natural-voice resume edits, optional 1-page PDF/DOCX resume and cover letter builds, and draft outreach saved inside the workspace configured by `job_os.config.json`.

`<PLUGIN_DIR>` refers to the directory containing this plugin's `plugin.json`.

## Hard Gates (Never Skip)
1. **Live Verification Required:** Fetch or read the exact ATS URL (Ashby, Greenhouse, Lever, Workday, or company career page) before writing any analysis. Extract verbatim role requirements, compensation, location/hybrid rules, and tool stack. If a fetch fails, stop and ask the user to paste the job description before guessing.
2. **Named Contact & Reachout Channels (Max 4 Searches):** Run up to 4 targeted web searches to find the Hiring Manager, Department Head, or Recruiting Lead (defaulting to Founder/CEO or Chief of Staff for early-stage startups under 50 people). Return:
   - Full name and title (never use "Hi Hiring Manager" when a real name can be found).
   - Public LinkedIn profile URL (if found).
   - Direct work email marked `[Verified]` if publicly listed, or the company's verified email pattern clearly marked `[Inferred Pattern - verify before sending]`.
3. **100% Grounded Claims:** Read `<workspace>/job_os.config.json` and the matching lane profile JSON (`01_Resumes/profiles/<track>.json`, or `paths.local_fallback_profiles_dir`) before suggesting edits. Never invent metrics, employers, dates, certifications, or tool experience. Flag real gaps honestly with a concise interview pivot.
4. **Natural Human Voice:** Read `paths.voice_profile` and run `<PLUGIN_DIR>/scripts/voice_audit.py` on all generated dossiers, outreach emails, LinkedIn notes, ATS answers, resumes, and cover letters.
5. **Research and Draft Only:** Never create accounts or submit applications.

## Workflow

### 1. Load Workspace Config & Match Lane
- Read `<workspace>/job_os.config.json`. If missing, prompt the user to run `job-os-intake`.
- Select the closest lane from `config.lanes` (matching target role keywords and seniority) and check `config.exclusions` for hard red flags before investing time.

### 2. Audit Live Posting & Company Context
- Fetch the live ATS URL and run targeted web searches on the company (stage/funding, product, ICP, recent news, and hiring leader contact info).
- Check `paths.workplace_profile` (if present) for role-fit green lights and red flags.

### 3. Save Application Dossier
Create `02_Company_Research/<Company_Name>/<Role_Title>_Dossier.md` with four sections:
1. **Company & Role Snapshot:** Stage/funding, product, ICP, verified comp range/split, location/hybrid rules vs. `candidate.target_metros` / `candidate.work_modes`, and red flags.
2. **Plain-English JD Decoder:** Actual day-to-day scope, required stack, success metrics, and top 3 real screening priorities quoted from the live JD.
3. **Tailored Resume Plan:** Base profile selected, tightened summary swap, 3–5 grounded bullet swaps, ATS keywords to keep or cut, and honest gap pivots.
4. **Direct Outreach Pack:** Target contact name, title, LinkedIn URL, `[Verified]` or `[Inferred Pattern]` email, crisp subject line, concise email draft (under 100 words), and a 1-line LinkedIn connection note.

### 4. On-Demand Tailored Resume & Cover Letter
Run when the user asks for tailored PDF/DOCX artifacts or inside a Sniper Kit Builder automation:
- Write a compact `02_Company_Research/<Company_Name>/resume_override.json` containing only changed keys (`headline`, `contact_items`, `summary`, `skills`, `projects`, `certifications`, `education`, and `experience` patches keyed by role `id` or 0-based index, with `null` to omit).
- Build the resume:
  ```bash
  python3 <PLUGIN_DIR>/scripts/build_resume.py \
    --config "<workspace>/job_os.config.json" \
    --profile "<lane.profile_path>" \
    --override "02_Company_Research/<Company_Name>/resume_override.json" \
    --out-prefix "02_Company_Research/<Company_Name>/<candidate.file_prefix>_<Company_Name>_Resume"
  ```
- Optional cover letter: write `cover_letter.json` and run `<PLUGIN_DIR>/scripts/build_cover_letter.py` with the same `--config`, `--profile`, and `--out-prefix`.
- Both scripts enforce `voice_audit.py`, Headless Chrome 1-page PDF auto-fit, and `pypdf` text verification automatically.

### 5. Cloud & Pipeline Sync (If Configured)
- If `cloud.storage.provider == "gdrive"` and the user wants deliverables mirrored, upload the dossier/PDF/DOCX to `cloud.storage.folders.company_research` via `gdrive mutate upload`.
- If `cloud.pipeline.mode` is `dual_sync` or `gsheets_only`, sync any status/notes updates via:
  ```bash
  python3 <PLUGIN_DIR>/scripts/sync_pipeline.py --config "<workspace>/job_os.config.json" --direction sync
  ```

### 6. Fast Chat Brief
Return a tight summary: dealbreakers/green lights, top 3 resume edits, contact details + copy-paste email/LinkedIn notes, and exact saved file path(s).
