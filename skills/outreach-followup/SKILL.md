---
name: outreach-followup
description: Draft voice-compliant Gmail drafts (never send) and LinkedIn notes for post-application cold hiring-manager outreach, post-interview thank-you notes, and targeted follow-up bumps using dossier intel, live Gmail threads, and an automated voice-audit gate. Use when drafting cold outreach, thank-you notes, follow-up bumps, or a batch of outreach drafts for Sniper kits.
---

# Outreach & Follow-Up

Draft crisp, plainspoken sales outreach as **Gmail drafts only** (never send) for one or more target companies, verified by an automated voice-audit gate before saving any draft.

## Key Paths & Constants
- Workspace: `<WORKSPACE_DIR>`
- Canonical candidate profile: `<CANDIDATE_PROFILE_JSON>` (see `examples/candidate_profile.example.json`)
- Voice profile: `<VOICE_PROFILE_MD>` (see `examples/voice_profile.example.md`)
- Gmail account: `<YOUR_EMAIL>` (default connected account via bare `gmail` CLI)
- Google Sheet pipeline tracker: `<GOOGLE_SHEET_ID>` (`Pipeline!A1:Q500`, `Next_Action_Date` in column `Q`)
- Google Drive company research folder: `<DRIVE_COMPANY_RESEARCH_FOLDER_ID>`
- Voice-audit script: `scripts/audit_outreach.py`

## Hydration-Safe Context Load
1. Always read `<CANDIDATE_PROFILE_JSON>` and `<VOICE_PROFILE_MD>` from a local (always-hydrated) path.
2. Before reading any `02_Company_Research/<Company>/*_Dossier.md`, run `ls -lO "02_Company_Research/<Company>/"`.
3. **Never** open `compressed,dataless` cloud stubs. If a required dossier is `dataless`, warn the user and fall back to Google Drive download into `/tmp/`:
   ```bash
   gdrive readonly ls <DRIVE_COMPANY_RESEARCH_FOLDER_ID>
   gdrive readonly ls <COMPANY_FOLDER_ID>
   gdrive readonly download <FILE_ID> --out /tmp/<filename>
   ```
4. Never copy banned phrases or em/en-dashes verbatim from older dossiers.

## Supported Modes (Single Company or Batch)

### Mode 1: Cold Hiring-Manager Outreach (Post-Application)
- Pull the named contact, LinkedIn URL, email status (`[Verified]` vs `[Inferred Pattern]`), and role angle from `02_Company_Research/<Company>/*_Dossier.md`.
- Draft:
  - **Cold email (`<100` words):** Direct, plainspoken rep cadence grounded in verified metrics from `<CANDIDATE_PROFILE_JSON>`.
  - **1-line LinkedIn connection note (`<280` chars):** Concise hook + role title/ID + core metric.
- Clearly flag `[Inferred Pattern]` emails in the final summary table so the candidate verifies the address before sending.

### Mode 2: Post-Interview Thank-You Note
- Pull the user's bullet notes from the call plus the company dossier.
- Draft a tight **`<110`-word** thank-you email referencing one concrete discussion point and the agreed next step.

### Mode 3: Targeted Follow-Up Bump
- Check the latest thread in `<YOUR_EMAIL>` using Gmail search operators (`--max N` only; **never** `--limit` and **never** pipe `gmail` output to `grep`/`awk`):
  ```bash
  gmail readonly search "<Company or contact>" --max 5
  gmail readonly read "<Company or contact>" --max 3
  gmail readonly get-thread <THREAD_ID>
  ```
- Draft a **2-3 sentence bump** with zero guilt-tripping or fluff.

## Mandatory Automated Voice-Audit Gate (Before Creating Any Draft)
Write each email body to a temp file (e.g., `/tmp/outreach_<company>.txt`) and run `scripts/audit_outreach.py`:

```bash
# Cold outreach (<100 words)
python3 scripts/audit_outreach.py --max-words 100 /tmp/outreach_<company>.txt

# Post-interview thank-you (<110 words)
python3 scripts/audit_outreach.py --max-words 110 /tmp/thankyou_<company>.txt

# LinkedIn note (<280 chars)
python3 scripts/audit_outreach.py --max-chars 280 /tmp/linkedin_<company>.txt
```

The script hard-fails on:
- Any em-dash (`—`) or en-dash (`–`, including sentence breaks ` – `)
- AI contrast templates (`it wasn't just`, `rather than`, `instead of`, `more than just`)
- Banned buzzwords (`resonates most`, `high-stakes`, `seamlessly`, `landscape`, `delve`, `elevate`, `spearheaded`, `synergy`, `synergies`, `guarded inquiry`, `smoothest closes`, `thrive in fast-paced environments`, `leveraging`, `results-driven`, `dynamic`)
- Word or character count exceeding the mode limit

Fix all violations until exit code `0`, and manually verify zero tidy wrap-up/moral-of-the-story closing sentences.

## Create Gmail Draft (DRAFT ONLY — NEVER SEND)
Only after `scripts/audit_outreach.py` exits `0`, save the draft using `gmail mutate create-draft`:

```bash
# New cold outreach or standalone thank-you
gmail mutate create-draft \
  --to "<email>" \
  --subject "<subject>" \
  --body-file /tmp/outreach_<company>.txt

# Threaded reply bump or threaded thank-you
gmail mutate create-draft \
  --message <MESSAGE_ID> \
  --body-file /tmp/outreach_<company>.txt

# Update an existing draft (prefer over delete-draft)
gmail mutate update-draft <DRAFT_ID> --body-file /tmp/outreach_<company>.txt
```

Delete temporary `/tmp/outreach_*` files after draft creation completes.

## Optional Sheet Sync (After User Confirms Send Only)
- **Never** pre-mark a draft as sent.
- Only **after** the user explicitly confirms an email was sent, update `Next_Action_Date` (`Pipeline!Q<row>`) with a narrow-cell `gsheets mutate batch` call:
  ```bash
  gsheets mutate batch <GOOGLE_SHEET_ID> -f /tmp/sheet_ops.json
  ```
  Example `/tmp/sheet_ops.json`:
  ```json
  [{"op":"write","range":"Pipeline!Q<row>","data":[["YYYY-MM-DD"]]}]
  ```

## Hard Guardrails
- **DRAFT ONLY:** Never run `gmail mutate send`, `gmail mutate reply`, `gmail mutate forward`, `gmail mutate send-draft`, or `gmail mutate send-with-attachment`.
- **Gmail CLI rules:** Always use `--max N` (never `--limit`, `--max_results`, or `-n`). Never pipe `gmail` output to `grep` or `awk`.
- **Grounding:** Use only verified facts from `<CANDIDATE_PROFILE_JSON>`, the company dossier, and the user's notes.
- **Offline pin:** Keep your local skills directory pinned offline if using a cloud-synced drive so FileProvider never evicts `scripts/audit_outreach.py`.
