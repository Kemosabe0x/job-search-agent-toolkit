---
name: offer-comp-model
description: Model and compare 1 or more sales job offers or late-stage compensation bands across Conservative/Target/Upside Year-1 cash, commute cost and hours from a configurable home base, equity realism, and red-flag clauses, then draft voice-compliant counter-offer scripts. Use when evaluating an offer, comparing multiple offers, checking comp bands, or preparing a salary/ramp negotiation.
---

# Offer & Comp Model

Produce an apples-to-apples cash and risk model for 1 or more offers (saved to `03_Offers_Comp_Models/`), plus a plainspoken negotiation script that passes your voice profile.

## Key Paths & Constants
- Workspace: `<WORKSPACE_DIR>`
- Calculator script: `scripts/compare_offers.py`
- Voice-audit script: `scripts/audit_outreach.py`
- Voice profile: `<VOICE_PROFILE_MD>` (see `examples/voice_profile.example.md`)
- Local output folder: `03_Offers_Comp_Models/`
- Google Drive output folder: `<DRIVE_OFFERS_FOLDER_ID>`
- Candidate home base: `<HOME_BASE>`

## Default Commute Presets (48 Working Weeks/Yr)
- `bus`: `$12.00`/day, `1.25` hrs/day round-trip
- `ferry`: `$22.00`/day, `0.90` hrs/day round-trip
- `rail`: `$11.50`/day, `1.35` hrs/day round-trip
- `Remote`: `$0`/day, `0` hrs/day
- Override per offer with `daily_commute_cost`, `daily_commute_hours`, or `working_weeks_per_year` when exact numbers are known.

## Workflow

### 1. Gather Inputs into JSON
Write `/tmp/offers_input.json` as a JSON array of offer objects (see `examples/offers_sample.json` for schema): `base`, `ote`, `ramp_months`, `draw_type` (`non-recoverable`|`recoverable`|`none`), `draw_pct`, `signing_bonus`, `accelerator_rate`, `commission_capped`, `clawback_days`, `work_mode`, `office_days_per_week`, `commute_mode`, `equity` (`{type, nominal_total, vest_years, cliff_months, strike_tax_notes}`), `benefits_notes`, `avg_rep_attainment_pct`, `inbound_pct`.

### 2. Run `scripts/compare_offers.py`
```bash
python3 scripts/compare_offers.py \
  --input /tmp/offers_input.json \
  --out-md "03_Offers_Comp_Models/<Company_or_Comparison>_Model.md" \
  --out-csv "03_Offers_Comp_Models/<Company_or_Comparison>_Model.csv" \
  --home-base "<HOME_BASE>" \
  --title "<Company or Comparison> Comp Model"
```
(Omit `--out-csv` when only Markdown is needed.)

### 3. Draft Negotiation / Counter-Offer Script
Provide a concise, plainspoken counter-offer email and a short live-call script anchored on the highest-leverage lever:
- Base salary bump (best guaranteed floor)
- Non-recoverable ramp guarantee (de-risks months 1-3 while building territory)
- Signing bonus (one-time bridge if base band is locked)

### 4. Voice-Audit Gate
Run the voice checker on the generated model and drafted counter-offer copy, fixing any violation until exit code `0`:
```bash
python3 scripts/audit_outreach.py \
  "03_Offers_Comp_Models/<Company_or_Comparison>_Model.md"
```
Zero em-dashes, zero en-dashes, zero AI contrast templates, zero banned buzzwords, and zero tidy wrap-up sentences.

### 5. Optional Google Drive Mirror
Only when explicitly requested by the user, mirror the finalized model file(s) to `<DRIVE_OFFERS_FOLDER_ID>`:
```bash
gdrive mutate upload "03_Offers_Comp_Models/<Company_or_Comparison>_Model.md" --parent <DRIVE_OFFERS_FOLDER_ID>
```

## Hard Guardrails
- **Draft and model only:** Never send negotiation emails or accept/decline offers.
- **Cash vs. equity separation:** Keep unvested/illiquid paper equity separate from guaranteed Year-1 cash and OTE totals.
- **Offline pin:** Keep your local skills directory pinned offline if using a cloud-synced drive so FileProvider never evicts `scripts/compare_offers.py`.
