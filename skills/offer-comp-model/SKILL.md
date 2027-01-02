---
name: offer-comp-model
description: Model and compare job offers side-by-side (base, OTE/bonus realism, equity scenarios, benefits, commute/work-mode cost, and workplace-profile role fit) and draft grounded, voice-audited negotiation scripts. Use when evaluating an offer, comparing multiple offers, or preparing a counter-offer.
---

# Offer & Compensation Model

Evaluate one or more job offers with plainspoken math, realistic downside/upside modeling, and grounded negotiation scripts saved in `03_Offers_Comp_Models/`.

`<PLUGIN_DIR>` refers to the directory containing this plugin's `plugin.json`.

## Workflow

### 1. Gather Offer Details & Config
- Read `<workspace>/job_os.config.json` (lane comp floors, `target_metros`, `work_modes`, `candidate.location`) and `paths.workplace_profile` (if present).
- Capture exact terms for each offer (ask clearly for anything missing rather than assuming):
  - Base salary, variable/bonus/commission target (OTE), realistic attainment/ramp guarantee, sign-on bonus.
  - Equity: grant value/shares, vesting schedule, cliff, valuation/preferred price, liquidity realism (public vs. private).
  - Benefits: 401(k) match, health/dental premiums, PTO, stipends.
  - Work mode & commute: transit preset (`remote`, `nyc_subway`, `nj_transit_bus`, `commuter_rail`, `drive_short`, `drive_long`, or `custom`) and/or explicit monthly cost, round-trip minutes, and office days/week.

### 2. Run Deterministic Offer Calculator & Save Model
1. Write structured offer inputs to `03_Offers_Comp_Models/offers_<YYYY-MM-DD>.json` (array of offer objects or `{"offers": [...]}`).
2. Run `<PLUGIN_DIR>/scripts/compare_offers.py` to generate deterministic Cash, Commute/Net Year-1, and Equity tables:
   ```bash
   python3 <PLUGIN_DIR>/scripts/compare_offers.py \
     --config "<workspace>/job_os.config.json" \
     --offers "03_Offers_Comp_Models/offers_<YYYY-MM-DD>.json" \
     --out "03_Offers_Comp_Models/Offer_Comparison_<YYYY-MM-DD>.md"
   ```
   Pass `--home-base "<city/state>"` to override `candidate.location`, or `--json` for structured output.
3. Append two qualitative sections to `03_Offers_Comp_Models/Offer_Comparison_<YYYY-MM-DD>.md`:
   - **Role-Fit & Stress-Test Score:** Map each offer against `workplace_profile.md` green lights/red flags (growth path, autonomy, clarity of targets, manager quality) and the candidate's long-term lane goals.
   - **Clear Recommendation & Key Risks to Clarify:** Exact questions to ask before signing (quota attainment %, ramp draw, equity strike/409A, severance/acceleration).

### 3. Draft Negotiation Script (Voice-Audited)
- Provide a short, calm, grounded counter-offer email and phone talk track (anchoring on market data, competing leverage if real, and specific ask: base, sign-on, equity, or ramp guarantee).
- Audit the script with `<PLUGIN_DIR>/scripts/voice_audit.py`:
  ```bash
  python3 <PLUGIN_DIR>/scripts/voice_audit.py \
    --config "<workspace>/job_os.config.json" \
    --file "03_Offers_Comp_Models/<script_file>.md"
  ```
- Save as a draft only (never send automatically).
