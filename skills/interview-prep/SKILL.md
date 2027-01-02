---
name: interview-prep
description: Build grounded, company-specific interview prep packs including role decoder, likely questions, STAR/story banks mapped to the candidate's master profile and optional workplace assessment, sharp questions to ask, and voice-audited talk tracks. Use when preparing for a recruiter screen, hiring manager call, technical/case round, or final interview.
---

# Interview Prep

Create a practical, grounded interview prep pack tailored to a specific company, role, and interview stage.

`<PLUGIN_DIR>` refers to the directory containing this plugin's `plugin.json`.

## Workflow

### 1. Gather Context
- Read `<workspace>/job_os.config.json`.
- Read the company dossier in `02_Company_Research/<Company>/` (or fetch the live posting URL if no dossier exists yet).
- Read the matching master resume profile JSON (`01_Resumes/profiles/<track>.json`), `paths.voice_profile`, and `paths.workplace_profile` (if present).

### 2. Build the Prep Pack
Save `02_Company_Research/<Company>/<Role_Title>_Interview_Prep.md` containing:
1. **Stage & Format Snapshot:** Who you're speaking with, round focus, company context, and any red flags to verify.
2. **60-Second Intro / "Tell Me About Yourself":** Concise, conversational, grounded in actual numbers and scope.
3. **Top 5–7 Expected Questions & Grounded Talk Tracks:**
   - Map each question to a verified role/project from the master profile JSON (never fabricate outcomes).
   - If `workplace_profile.md` exists, include honest pivots for likely assessment/trade-off probes (e.g., working style, ambiguity, prioritization, closing/decision-making).
4. **Honest Gap Pivots:** Concise ways to address missing tools or direct experience without bluffing.
5. **5 Sharp Questions to Ask Them:** Specific to the company's product, stage, metrics, and team motion.

### 3. Voice Audit Mandatory
Run `<PLUGIN_DIR>/scripts/voice_audit.py` on the saved prep pack:
```bash
python3 <PLUGIN_DIR>/scripts/voice_audit.py \
  --config "<workspace>/job_os.config.json" \
  --file "02_Company_Research/<Company>/<Role_Title>_Interview_Prep.md"
```
Fix any banned buzzwords, contrast templates, or em-dashes before delivering.

### 4. Offer Optional Mock Practice
Offer to run a quick interactive mock round (asking 1 question at a time and giving blunt, concise feedback).
