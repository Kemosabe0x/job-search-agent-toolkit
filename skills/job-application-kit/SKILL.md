---
name: job-application-kit
description: Research a target company and live job posting, decode real role expectations, find hiring-manager contact info, tailor a local resume in the candidate's natural voice, render a 1-page ATS PDF, and draft direct outreach. Use when preparing a job application, researching a company or ATS link, or tailoring resume bullets.
---

# Job Application Kit

Turn a target company and live ATS URL into a verified application dossier, hiring-manager contact details, natural-voice resume edits, 1-page PDF/DOCX build, and direct outreach saved inside the local workspace.

## Hard Gates (Never Skip)

1. **Live Verification Required:** Fetch the exact ATS URL (Ashby, Greenhouse, Lever, or company career page) before writing any analysis. Extract verbatim role requirements, compensation, location/hybrid rules, and CRM stack.
2. **Named Contact Required (Max 4 Searches):** Run up to 4 targeted web searches to find the Head of Sales, VP of Sales, Hiring Manager, or Founder. Return full name, title, LinkedIn URL (if found), and email marked `[Verified]` or `[Inferred Pattern - verify before sending]`.
3. **100% Grounded Claims:** Read the canonical profile (`profiles/candidate_profile.json`) before suggesting edits. Never invent metrics, employers, certifications, or tool experience. Flag real skill gaps honestly with a concise interview pivot.
4. **Natural Human Voice:** Enforce `voice_profile.md` across all generated copy (outreach emails, LinkedIn notes, screening answers, and resume summaries/bullets).
5. **Research and Draft Only:** Never create accounts, submit applications, or send emails.

## Workflow

1. **Audit Live Posting:** Verify the ATS URL and gather company stage, product, ICP, and sales leadership contact details.
2. **Save Local Dossier (`02_Company_Research/<Company>/<Role>_Dossier.md`):**
   - Company and Role Snapshot
   - Plain-English JD Decoder
   - Tailored Resume Plan (base profile, summary swap, grounded bullet swaps, gap pivots)
   - Direct Outreach Pack (contact, subject line, <100-word email draft, 1-line LinkedIn note)
3. **Build Tailored 1-Page Resume (`scripts/build_resume.py`):**
   Write a compact `resume_override.json` containing only changed keys (e.g., `headline`, `summary`, targeted role patches under `experience` keyed by role `id`), then run:
   ```bash
   python3 scripts/build_resume.py \
     --profile <BASE_PROFILE_JSON> \
     --override 02_Company_Research/<Company>/resume_override.json \
     --out-prefix 02_Company_Research/<Company>/Candidate_<Company>_Resume
   ```
   Automated gates enforced on every run:
   - Strict Voice Audit (`audit_voice`)
   - Single-column linear `.docx` with **zero `<w:tbl>` layout tables**
   - Headless Chrome PDF render with compact CSS retry + `pypdf` check (`pages == 1`, `>= 500` chars)
4. **Fast Chat Brief:** Return dealbreakers/green lights, top 3 resume edits, contact details + copy-paste outreach, and saved file paths.
