import importlib.util
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "compare_offers.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("compare_offers", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_deterministic_comp_equity_and_commute_math():
    mod = _load_module()
    private_offer = {
        "company": "AcmeAI",
        "role_title": "Commercial AE",
        "work_mode": "Hybrid",
        "transit_preset": "nyc_subway",
        "base_salary": 100_000,
        "ote": 200_000,
        "sign_on_bonus": 10_000,
        "ramp_guarantee": 20_000,
        "benefits_annual_value": 5_000,
        "equity_total_value": 80_000,
        "vesting_years": 4,
        "is_public": False,
        "red_flags": ["Verify quota attainment distribution"],
    }
    r = mod.evaluate_offer(private_offer, home_base="Brooklyn, NY")
    assert r["variable_target"] == 100_000
    assert r["target_ote"] == 200_000
    assert r["year1_guaranteed_cash"] == 130_000
    assert r["year1_conservative_cash"] == 180_000
    assert r["year1_target_cash"] == 210_000
    assert r["year1_upside_cash"] == 235_000
    assert r["annual_equity_conservative"] == 0.0
    assert r["annual_equity_base"] == 20_000.0
    assert r["annual_equity_upside"] == 40_000.0
    assert r["annual_commute_cost"] == 1_584.0
    assert r["annual_commute_hours"] == 120.0
    assert r["net_year1_conservative_cash"] == 183_416.0
    assert r["net_year1_target_cash"] == 213_416.0
    assert r["net_year1_upside_cash"] == 238_416.0
    assert r["effective_hourly_target"] == round(213_416.0 / 2120.0, 2)

    public_offer = {
        "company": "BigCloud",
        "role_title": "Enterprise AE",
        "work_mode": "Remote",
        "base_salary": 120_000,
        "variable_target": 120_000,
        "ramp_guarantee": 90_000,
        "equity_total_value": 100_000,
        "vesting_years": 4,
        "is_public": True,
    }
    rp = mod.evaluate_offer(public_offer)
    # Conservative attainment 70% = 84k < ramp_guarantee 90k -> ramp guarantee wins.
    assert rp["year1_conservative_cash"] == 210_000
    assert rp["annual_equity_conservative"] == 25_000.0
    assert rp["transit_preset"] == "remote"
    assert rp["annual_commute_cost"] == 0.0
    assert rp["annual_commute_hours"] == 0.0


def test_transit_presets_and_explicit_overrides():
    mod = _load_module()
    for preset in ("remote", "nyc_subway", "nj_transit_bus", "commuter_rail", "drive_short", "drive_long", "custom"):
        assert preset in mod.TRANSIT_PRESETS

    res = mod.evaluate_offer(
        {
            "company": "RailCo",
            "role_title": "Solutions Engineer",
            "work_mode": "Hybrid",
            "transit_preset": "commuter_rail",
            "base_salary": 150_000,
            "commute_monthly_cost": 400,
            "office_days_per_week": 2,
        }
    )
    assert res["annual_commute_cost"] == 4_800.0
    assert res["annual_commute_hours"] == round((100 / 60.0) * 2 * 48, 1)


def test_cli_config_home_base_override_out_and_json(tmp_path):
    cfg_path = tmp_path / "job_os.config.json"
    cfg_path.write_text(json.dumps({"candidate": {"location": "Hoboken, NJ"}}), encoding="utf-8")

    offers_path = tmp_path / "offers.json"
    offers_path.write_text(
        json.dumps(
            {
                "offers": [
                    {
                        "company": "BetaCo",
                        "role_title": "AE",
                        "work_mode": "Hybrid",
                        "transit_preset": "nj_transit_bus",
                        "base_salary": 90_000,
                        "ote": 180_000,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    out_md = tmp_path / "comparison.md"
    proc_cfg = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--config", str(cfg_path), "--offers", str(offers_path), "--out", str(out_md), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc_cfg.stdout)
    assert data["home_base"] == "Hoboken, NJ"
    assert out_md.is_file()
    md_text = out_md.read_text(encoding="utf-8")
    assert "**Home Base:** Hoboken, NJ" in md_text
    assert "## 1. Cash Scenarios (Year 1)" in md_text

    proc_override = subprocess.run(
        [
            sys.executable,
            "-B",
            str(SCRIPT),
            "--config",
            str(cfg_path),
            "--home-base",
            "Chicago, IL",
            "--offers",
            str(offers_path),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc_override.stdout)["home_base"] == "Chicago, IL"
