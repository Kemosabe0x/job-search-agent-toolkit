---
name: interview-prep
description: Generate grounded, voice-compliant interview prep docs for a target company and stage (Recruiter Screen, Hiring Manager, Mock Discovery / Demo, or Final) using the candidate profile, voice profile, hydrated company dossier/candidate pack, live Google Sheet row, and targeted web research. Use when preparing for an upcoming interview, screen, mock call, or final round.
---

# Interview Prep

Build a stage-specific interview prep doc saved to `02_Company_Research/<Company>/Interview_Prep_<Stage>.md`, strictly grounded in verified candidate facts and compliant with your voice profile.

## Key Paths & Constants
- Workspace: `<WORKSPACE_DIR>`
- Canonical candidate profile: `<CANDIDATE_PROFILE_JSON>` (see `examples/candidate_profile.example.json`)
- Voice profile: `<VOICE_PROFILE_MD>` (see `examples/voice_profile.example.md`)
- Google Sheet pipeline tracker: `<GOOGLE_SHEET_ID>` (`Pipeline!A1:Q500`)
- Google Drive company research folder: `<DRIVE_COMPANY_RESEARCH_FOLDER_ID>`
- Voice-ban checker: `scripts/check_voice.py`

## Supported Stages & Output Filenames
- `Recruiter Screen` -> `Interview_Prep_Recruiter_Screen.md`
- `Hiring Manager` -> `Interview_Prep_Hiring_Manager.md`
- `Mock Discovery / Demo` -> `Interview_Prep_Mock_Discovery_Demo.md`
- `Final` -> `Interview_Prep_Final.md`

## Workflow

### 1. Hydration-Safe Context Load
- Always read `<CANDIDATE_PROFILE_JSON>` and `<VOICE_PROFILE_MD>` from a local (always-hydrated) path.
- Run `ls -lO "02_Company_Research/<Company>/"` before opening any workspace file in that folder.
- **Never** open files flagged `compressed,dataless` (cloud FileProvider stubs can hang). If a needed file is `dataless`:
  1. Warn the user that the local copy is evicted (`dataless`).
  2. Fall back to Google Drive download into `/tmp/`:
     ```bash
     gdrive readonly ls <DRIVE_COMPANY_RESEARCH_FOLDER_ID>
     gdrive readonly ls <COMPANY_FOLDER_ID>
     gdrive readonly download <FILE_ID> --out /tmp/<filename>
     ```
  3. Read the downloaded copy from `/tmp/`.

### 2. Pull Live Company & Stage Intel
- Read the company's hydrated `*_Dossier.md` and any candidate pack PDFs (`ContentLayers: ["page_text"]`).
- Query the matching row in `<GOOGLE_SHEET_ID>` (`Pipeline!A1:Q500`).
- Run up to 3 targeted `search_web` queries for recent product/funding/GTM news and interviewer background (when an interviewer name is provided).

### 3. Generate `02_Company_Research/<Company>/Interview_Prep_<Stage>.md`
Write all 6 sections cleanly, using ASCII hyphens (`-`) for ranges and zero banned patterns:
1. **30-Second Intro Pitch:** Plainspoken sales rep cadence grounded in verified metrics from `<CANDIDATE_PROFILE_JSON>`.
2. **3 Grounded STAR / Deal Stories:** Mapped directly to the JD's top 3 screening priorities using only verified roles and projects from `<CANDIDATE_PROFILE_JSON>`.
3. **Gap Pivots & Tough Questions:** Honest, non-defensive talk tracks for the 3 likeliest objections (for example: domain switch, ramp speed, multi-threading, or missing point-tool experience).
4. **Role-Specific Discovery / Demo Prep:** Stage-appropriate AOQ (Acknowledge, Observe, Question), NEPQ probing questions, and benefit-sandwich framing (positive, honest trade-off, positive) for any mock call or role-play.
5. **5 Sharp Reverse-Interview Questions:** Tailored to the company's actual GTM motion, quota attainment, ramp, and AI tooling.
6. **Rapid-Fire Q&A Drill Prompt:** Short closing prompt offering an optional 5-question interactive drill in chat after saving.

### 4. Hard Gates & Verification
- Run the voice-ban check and fix every flagged line until exit code is `0`:
  ```bash
  python3 scripts/check_voice.py \
    "02_Company_Research/<Company>/Interview_Prep_<Stage>.md"
  ```
- Confirm 100% factual grounding in `<CANDIDATE_PROFILE_JSON>`: never fabricate metrics, employers, deals, or interviewer names.
- Confirm strict compliance with `<VOICE_PROFILE_MD>`: zero em-dashes, zero en-dashes, zero AI contrast templates, zero banned buzzwords, and zero tidy wrap-up/moral-of-the-story closing sentences.
- Do not copy phrasing verbatim from older dossiers if those dossiers contain banned words or em/en-dashes.

### 5. Optional Google Drive Mirror
- Only when explicitly requested by the user, upload or update `Interview_Prep_<Stage>.md` inside the company's subfolder under `<DRIVE_COMPANY_RESEARCH_FOLDER_ID>`:
  ```bash
  gdrive readonly ls <DRIVE_COMPANY_RESEARCH_FOLDER_ID>
  gdrive readonly ls <COMPANY_FOLDER_ID>
  gdrive mutate upload "02_Company_Research/<Company>/Interview_Prep_<Stage>.md" --parent <COMPANY_FOLDER_ID>
  # Or if updating an existing file:
  gdrive mutate update <FILE_ID> "02_Company_Research/<Company>/Interview_Prep_<Stage>.md"
  ```

## Guardrails
- Pin your local skills directory offline if using a cloud-synced drive so FileProvider never evicts helper scripts.
- Never submit applications, send emails, or mutate Drive unless explicitly requested.
