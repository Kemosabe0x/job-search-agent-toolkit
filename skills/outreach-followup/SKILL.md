---
name: outreach-followup
description: Draft voice-audited cold outreach emails, LinkedIn notes, and timed follow-ups for active job applications, routing drafts to the user's configured mailbox provider (Gmail, Outlook, IMAP/SMTP, or local draft files). Use when writing recruiter/hiring-manager outreach, checking follow-up dates, or sweeping replies.
---

# Outreach & Follow-Up

Generate crisp, plainspoken, voice-audited outreach and follow-up drafts tied to the pipeline tracker and routed through the user's configured mailbox provider.

`<PLUGIN_DIR>` refers to the directory containing this plugin's `plugin.json`.

## Hard Rules
1. **Draft-only by default:** Never send an email without explicit per-message user approval.
2. **Voice audit mandatory:** Run `<PLUGIN_DIR>/scripts/voice_audit.py` on every drafted email, follow-up, and LinkedIn note before creating a mailbox draft or saving it.
3. **Never use placeholder names:** Pull the named contact from the company dossier (or flag if contact lookup is still needed via `job-application-kit`).
4. **Short and concrete:** Cold emails under 100 words; follow-ups under 75 words; LinkedIn connection notes 1 line (under 250 characters).

## Workflow

### 1. Load Config & Identify Due Follow-Ups
- Read `<workspace>/job_os.config.json` for `mailbox`, `cadence.followup_cadence_days` (default `[5, 10, 14]`), `paths.voice_profile`, and `paths.voice_rules`.
- Read active pipeline rows (`Applied`, `Recruiter Screen`, `Hiring Mgr`, `Final`) where `Next_Action_Date <= today` or outreach has not been sent yet.
- If `mailbox.provider == "gmail"`, optionally scan for replies first:
  ```bash
  AGY_ACCOUNT=<mailbox.account_label> gmail readonly search "newer_than:14d" --max 20
  ```

### 2. Draft Copy & Run Voice Audit (with Length Gates)
- Write drafts grounded in the company dossier and candidate's master profile JSON (zero invented metrics).
- Audit every draft against `voice_rules.json` and the strict length caps before saving or creating a mailbox draft:
  - **Cold email (max 100 words):**
    ```bash
    python3 <PLUGIN_DIR>/scripts/voice_audit.py \
      --config "<workspace>/job_os.config.json" \
      --file "<draft_body.md>" \
      --max-words 100
    ```
  - **Follow-up bump (max 75 words):**
    ```bash
    python3 <PLUGIN_DIR>/scripts/voice_audit.py \
      --config "<workspace>/job_os.config.json" \
      --file "<followup_body.md>" \
      --max-words 75
    ```
  - **LinkedIn connection note (max 250 characters):**
    ```bash
    printf '%s' "<linkedin_note>" | python3 <PLUGIN_DIR>/scripts/voice_audit.py \
      --config "<workspace>/job_os.config.json" \
      --file - \
      --max-chars 250
    ```
- Rewrite any flagged sentence or length violation until `Voice Audit: PASS` (exit 0).

### 3. Route Draft to Configured Mailbox Provider
Check `config.mailbox.provider`:
- **`gmail`:** Create a ready-to-review Gmail draft (never send):
  ```bash
  AGY_ACCOUNT=<mailbox.account_label> gmail mutate create-draft \
    --to "<email>" --subject "<subject>" --md --body-file "<draft_body.md>"
  ```
- **`outlook`:** If an Outlook / Microsoft 365 plugin or MCP server is connected in this session, create a Draft message there. Otherwise write an RFC-2822 `.eml` draft (`X-Unsent: 1`) into `02_Company_Research/<Company>/outreach_drafts/` and explain how to open it directly in Outlook.
- **`imap_smtp`:** Check whether the environment variable named in `mailbox.imap_smtp.password_env_var` is set. If available, append the drafted RFC-2822 message to the IMAP `Drafts` folder (never send via SMTP without explicit user approval). Otherwise save the `.eml` file locally in `02_Company_Research/<Company>/outreach_drafts/`.
- **`draft_files_only`:** Save both `<contact>_<date>.md` and `<contact>_<date>.eml` (`X-Unsent: 1`) inside `02_Company_Research/<Company>/outreach_drafts/`.

### 4. Update Pipeline Follow-Up Dates
- Suggest or apply updated `Next_Action_Date` values (following `cadence.followup_cadence_days`) and sync via `sync_pipeline.py` when `cloud.pipeline.mode` is `dual_sync` or `gsheets_only`.
- Summarize created drafts, due follow-ups, and any `[Inferred Pattern]` emails that the user should verify before sending.
