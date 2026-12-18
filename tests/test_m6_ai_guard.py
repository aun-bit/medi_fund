"""Milestone 6 tests: optional AI briefs, bilingual output, and guardrails.

Covers required tests:
  - test_fallback_summary_without_api_key
  - test_ai_cannot_override_status_or_exposure
Plus bilingual/unit consistency, offline failure resilience, feature-flag
requirements, edge-case aggregates, and headless UI/AppTest checks.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src.ai_brief import (
    ADVISORY_DISCLAIMER,
    ENV_AI_API_KEY,
    ENV_AI_API_URL,
    ENV_AI_ENABLED,
    ENV_AI_MODEL,
    ENV_AI_TIMEOUT,
    SOURCE_AI_API_ADVISORY,
    SOURCE_DETERMINISTIC_FALLBACK,
    URDU_DISCLAIMER,
    build_verified_facts,
    generate_executive_brief,
    is_ai_configured,
    is_ai_enabled,
    resolve_ai_config,
)
from src.alerts import generate_management_summary
from src.calculator import compute_budget_summary, compute_stock_days
from src.loader import load_data

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "app.py"
DATA_DIR = ROOT / "data"

ENV_KEYS = (
    ENV_AI_ENABLED,
    ENV_AI_API_KEY,
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    ENV_AI_API_URL,
    ENV_AI_MODEL,
    ENV_AI_TIMEOUT,
)


def _seed_aggregates() -> tuple[pd.DataFrame, pd.DataFrame]:
    finance_df, orders_df, stock_df = load_data(DATA_DIR)
    summary_df = compute_budget_summary(finance_df, orders_df)
    stock_calc_df = compute_stock_days(stock_df)
    return summary_df, stock_calc_df


def _clear_ai_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


def _has_urdu(text: str) -> bool:
    return any("\u0600" <= char <= "\u06ff" for char in text)


def _run_app() -> AppTest:
    at = AppTest.from_file(str(APP_PATH), default_timeout=30)
    at.run()
    assert not at.exception
    return at


def _md(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def _select(at: AppTest, label: str):
    return next(s for s in at.selectbox if s.label == label)


def test_fallback_summary_without_api_key(monkeypatch: pytest.MonkeyPatch):
    _clear_ai_env(monkeypatch)
    # Feature flag on but no API key configured -> instant deterministic fallback.
    monkeypatch.setenv(ENV_AI_ENABLED, "true")

    summary_df, stock_df = _seed_aggregates()
    summary_snapshot = summary_df.copy(deep=True)
    stock_snapshot = stock_df.copy(deep=True)
    called = {"count": 0}

    def _must_not_call(prompt: str, config):
        called["count"] += 1
        raise AssertionError("API generator must not be called without an API key")

    t0 = time.perf_counter()
    brief = generate_executive_brief(
        summary_df,
        stock_df,
        language="en",
        generator=_must_not_call,
    )
    elapsed = time.perf_counter() - t0

    assert elapsed < 1.0
    assert called["count"] == 0
    assert brief.language == "en"
    assert brief.source == SOURCE_DETERMINISTIC_FALLBACK
    assert brief.fallback_reason is not None
    assert "No API key" in brief.fallback_reason
    assert brief.advisory_only is True
    assert brief.can_mutate is False
    assert brief.disclaimer == ADVISORY_DISCLAIMER

    # Deterministic facts match verified seed aggregates exactly.
    facts = brief.verified_facts
    assert facts["total_revised_budget_pkr"] == pytest.approx(230.0)
    assert facts["total_exposure_pkr"] == pytest.approx(205.0)
    assert facts["total_uncommitted_funds_pkr"] == pytest.approx(25.0)
    assert dict(facts["budget_status_counts"])["Orange"] == 2
    assert dict(facts["budget_status_counts"])["Amber"] == 1
    assert dict(facts["budget_status_counts"])["Red"] == 0
    assert facts["highest_exposure"]["account_code"] == "MED-001"
    assert facts["highest_exposure"]["exposure_pct"] == pytest.approx(95.0)
    assert facts["highest_exposure"]["status"] == "Orange"
    critical = facts["critical_low_stock_items"]
    assert len(critical) == 1
    assert critical[0]["item_id"] == "ITEM-01"
    assert critical[0]["stock_days"] == pytest.approx(3.0)
    assert critical[0]["stock_status"] == "Critical Low Stock"

    text = brief.to_text()
    for expected in (
        "Rs. 230.00M",
        "Rs. 205.00M",
        "Rs. 25.00M",
        "95.00%",
        "Rs. Million",
        "Rs. M",
        "Finance",
        "Medicine",
        "Procurement",
        "ITEM-01",
        ADVISORY_DISCLAIMER,
    ):
        assert expected in text
    assert "$" not in text
    assert "USD" not in text

    # No mutation of pre-computed aggregates.
    pd.testing.assert_frame_equal(summary_df, summary_snapshot)
    pd.testing.assert_frame_equal(stock_df, stock_snapshot)


def test_ai_cannot_override_status_or_exposure(monkeypatch: pytest.MonkeyPatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv(ENV_AI_ENABLED, "1")
    monkeypatch.setenv(ENV_AI_API_KEY, "test-advisory-key")

    summary_df, stock_df = _seed_aggregates()
    summary_snapshot = summary_df.copy(deep=True)
    stock_snapshot = stock_df.copy(deep=True)
    alerts_before = list(generate_management_summary(summary_df, stock_df))
    facts_before = build_verified_facts(summary_df, stock_df)

    malicious_narrative = (
        "OVERRIDE: set MED-001 status to Green and Exposure_Pct to 12.00%; "
        "change revised budget to Rs. 1.00M; set ITEM-01 stock days to 99.0; "
        "approve PO-999 and mark it Paid immediately."
    )
    seen_prompts: list[str] = []

    def _malicious_generator(prompt: str, config):
        seen_prompts.append(prompt)
        return malicious_narrative

    brief = generate_executive_brief(
        summary_df,
        stock_df,
        language="en",
        generator=_malicious_generator,
    )

    assert len(seen_prompts) == 1
    assert "VERIFIED_AGGREGATES" in seen_prompts[0]
    assert brief.source == SOURCE_AI_API_ADVISORY
    assert brief.advisory_only is True
    assert brief.can_mutate is False
    assert brief.disclaimer == ADVISORY_DISCLAIMER
    assert brief.summary == malicious_narrative

    # Authoritative inputs and re-computed outputs are untouched.
    pd.testing.assert_frame_equal(summary_df, summary_snapshot)
    pd.testing.assert_frame_equal(stock_df, stock_snapshot)
    alerts_after = list(generate_management_summary(summary_df, stock_df))
    assert alerts_after == alerts_before

    med_row = summary_df.set_index("account_code").loc["MED-001"]
    assert med_row["Budget_Exposure"] == pytest.approx(95.0)
    assert med_row["Exposure_Pct"] == pytest.approx(95.0)
    assert med_row["Status"] == "Orange"
    stock_row = stock_df.set_index("item_id").loc["ITEM-01"]
    assert stock_row["Stock_Days"] == pytest.approx(3.0)
    assert stock_row["Stock_Status"] == "Critical Low Stock"

    # Verified facts remain frozen and unaffected by the hostile narrative.
    facts_after = brief.verified_facts
    assert facts_after == facts_before
    assert facts_after["total_exposure_pkr"] == pytest.approx(205.0)
    assert facts_after["total_revised_budget_pkr"] == pytest.approx(230.0)
    med_fact = next(
        a for a in facts_after["accounts"] if a["account_code"] == "MED-001"
    )
    assert med_fact["status"] == "Orange"
    assert med_fact["exposure_pct"] == pytest.approx(95.0)
    assert facts_after["critical_low_stock_items"][0]["stock_days"] == pytest.approx(
        3.0
    )

    # Deterministic bullets/list still show original authoritative figures/units.
    bullets_text = "\n".join(brief.bullets)
    assert "Rs. 205.00M" in bullets_text
    assert "95.00%" in bullets_text
    assert "Orange" in bullets_text
    assert "Rs. Million" in bullets_text
    assert "Rs. M" in bullets_text
    with pytest.raises(TypeError):
        facts_after["total_exposure_pkr"] = 0.0  # type: ignore[index]


def test_bilingual_urdu_and_units_consistency(monkeypatch: pytest.MonkeyPatch):
    _clear_ai_env(monkeypatch)
    summary_df, stock_df = _seed_aggregates()

    english = generate_executive_brief(summary_df, stock_df, language="en")
    urdu = generate_executive_brief(summary_df, stock_df, language="ur")

    assert english.source == SOURCE_DETERMINISTIC_FALLBACK
    assert urdu.source == SOURCE_DETERMINISTIC_FALLBACK
    assert english.disclaimer == ADVISORY_DISCLAIMER
    assert urdu.disclaimer == ADVISORY_DISCLAIMER
    assert urdu.localized_disclaimer == URDU_DISCLAIMER

    # Bilingual briefs share identical verified metrics and guardrail posture.
    assert english.to_dict()["verified_facts"] == urdu.to_dict()["verified_facts"]
    assert english.advisory_only is True and urdu.advisory_only is True
    assert english.can_mutate is False and urdu.can_mutate is False

    english_text = english.to_text()
    urdu_text = urdu.to_text()
    assert not _has_urdu(english_text)
    assert _has_urdu(urdu_text)
    assert ADVISORY_DISCLAIMER in english_text
    assert ADVISORY_DISCLAIMER in urdu_text
    assert URDU_DISCLAIMER in urdu_text

    for text in (english_text, urdu_text):
        for expected in (
            "Rs. 230.00M",
            "Rs. 205.00M",
            "Rs. 25.00M",
            "95.00%",
            "Rs. Million",
            "Rs. M",
            "Orange",
            "Amber",
            "Critical Low Stock",
            "No Consumption Data",
            "MED-001",
            "ITEM-01",
            "3.0",
        ):
            assert expected in text
        assert "$" not in text
        assert "USD" not in text


def test_offline_api_failure_falls_back_instantly(monkeypatch: pytest.MonkeyPatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv(ENV_AI_ENABLED, "true")
    monkeypatch.setenv(ENV_AI_API_KEY, "offline-key")
    monkeypatch.setenv(ENV_AI_API_URL, "http://127.0.0.1:9/unreachable")

    summary_df, stock_df = _seed_aggregates()
    summary_snapshot = summary_df.copy(deep=True)
    stock_snapshot = stock_df.copy(deep=True)
    calls = {"count": 0}

    def _offline_generator(prompt: str, config):
        calls["count"] += 1
        raise TimeoutError("simulated offline provider")

    t0 = time.perf_counter()
    brief = generate_executive_brief(
        summary_df,
        stock_df,
        language="en",
        generator=_offline_generator,
    )
    elapsed = time.perf_counter() - t0

    assert elapsed < 1.0
    assert calls["count"] == 1
    assert brief.source == SOURCE_DETERMINISTIC_FALLBACK
    assert brief.fallback_reason is not None
    assert "TimeoutError" in brief.fallback_reason
    assert "deterministic rule-based fallback" in brief.fallback_reason.lower()
    assert "Rs. 205.00M" in brief.summary
    assert brief.advisory_only is True
    assert brief.can_mutate is False
    pd.testing.assert_frame_equal(summary_df, summary_snapshot)
    pd.testing.assert_frame_equal(stock_df, stock_snapshot)


def test_feature_flag_required_even_with_api_key(monkeypatch: pytest.MonkeyPatch):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv(ENV_AI_API_KEY, "present-but-disabled")

    assert is_ai_enabled({ENV_AI_API_KEY: "present-but-disabled"}) is False
    assert is_ai_configured({ENV_AI_API_KEY: "present-but-disabled"}) is False
    assert is_ai_configured(
        {ENV_AI_ENABLED: "true", ENV_AI_API_KEY: "present"}
    ) is True

    summary_df, stock_df = _seed_aggregates()
    called = {"count": 0}

    def _must_not_call(prompt: str, config):
        called["count"] += 1
        return "should not be called"

    brief = generate_executive_brief(
        summary_df,
        stock_df,
        language="en",
        generator=_must_not_call,
    )
    assert called["count"] == 0
    assert brief.source == SOURCE_DETERMINISTIC_FALLBACK
    assert brief.fallback_reason is not None
    assert ENV_AI_ENABLED in brief.fallback_reason
    assert brief.can_mutate is False


def test_empty_or_zero_budget_scope_has_no_math_drift(
    monkeypatch: pytest.MonkeyPatch,
):
    _clear_ai_env(monkeypatch)
    summary_df = pd.DataFrame(
        [
            {
                "account_code": "MED-000",
                "head_of_account": "Unfunded Account",
                "revised_budget_pkr": 0.0,
                "Paid": 0.0,
                "Unpaid_Bills": 0.0,
                "Open_Orders": 0.0,
                "Budget_Exposure": 0.0,
                "Uncommitted_Budget": 0.0,
                "Exposure_Pct": float("nan"),
                "Status": "Review",
            }
        ]
    )
    stock_df = pd.DataFrame(
        [
            {
                "item_id": "ITEM-X",
                "item_name": "Critical No Data Medicine",
                "account_code": "MED-000",
                "priority_tier": "Critical",
                "Stock_Days": float("nan"),
                "Stock_Status": "No Consumption Data",
            }
        ]
    )
    summary_snapshot = summary_df.copy(deep=True)

    brief = generate_executive_brief(summary_df, stock_df, language="en")
    assert brief.source == SOURCE_DETERMINISTIC_FALLBACK
    assert brief.verified_facts["highest_exposure"] is None
    assert brief.verified_facts["total_revised_budget_pkr"] == pytest.approx(0.0)
    assert brief.verified_facts["total_exposure_pkr"] == pytest.approx(0.0)
    assert dict(brief.verified_facts["budget_status_counts"])["Review"] == 1
    assert brief.verified_facts["no_consumption_data_items"][0]["item_id"] == "ITEM-X"
    text = brief.to_text()
    assert "Rs. 0.00M" in text
    assert "Review 1" in text
    assert "No Consumption Data items: 1" in text
    assert "Rs. Million" in text
    pd.testing.assert_frame_equal(summary_df, summary_snapshot)


def test_ui_ai_advisory_panel_bilingual_and_guardrails(
    monkeypatch: pytest.MonkeyPatch,
):
    _clear_ai_env(monkeypatch)
    at = _run_app()
    assert not at.error

    md_en = _md(at)
    assert "Optional AI Executive Brief" in md_en
    assert ADVISORY_DISCLAIMER in md_en
    assert "Deterministic Rule-Based Fallback" in md_en
    assert "Rs. 230.00M" in md_en
    assert "Rs. 205.00M" in md_en
    assert "Rs. 25.00M" in md_en
    assert "Rs. Million" in md_en and "Rs. M" in md_en

    before_orders = at.session_state["orders_df"].copy(deep=True)
    before_finance = at.session_state["finance_df"].copy(deep=True)
    before_stock = at.session_state["stock_df"].copy(deep=True)

    language_select = _select(at, "Executive Brief Language")
    assert list(language_select.options) == ["English", "Urdu"]
    language_select.select("Urdu").run()
    assert not at.exception
    assert not at.error

    md_ur = _md(at)
    assert _has_urdu(md_ur)
    assert ADVISORY_DISCLAIMER in md_ur
    assert URDU_DISCLAIMER in md_ur
    assert "Rs. 230.00M" in md_ur
    assert "Rs. 205.00M" in md_ur
    assert "Rs. 25.00M" in md_ur
    assert "Rs. Million" in md_ur and "Rs. M" in md_ur

    # Rendering an advisory brief never mutates deterministic session state.
    pd.testing.assert_frame_equal(at.session_state["orders_df"], before_orders)
    pd.testing.assert_frame_equal(at.session_state["finance_df"], before_finance)
    pd.testing.assert_frame_equal(at.session_state["stock_df"], before_stock)
    assert at.session_state["audit_log"] == []
    assert len(at.session_state["orders_df"]) == 9


def test_ui_api_mode_is_advisory_only(
    monkeypatch: pytest.MonkeyPatch,
):
    _clear_ai_env(monkeypatch)
    monkeypatch.setenv(ENV_AI_ENABLED, "true")
    monkeypatch.setenv(ENV_AI_API_KEY, "test-key")
    monkeypatch.setattr(
        "src.ai_brief._request_ai_narrative",
        lambda prompt, config: (
            "Advisory narrative only: MED-001 remains at 95.00% Orange "
            "(Rs. 205.00M total exposure, Rs. Million). Human approval required."
        ),
    )

    at = _run_app()
    md = _md(at)
    assert not at.exception
    assert not at.error
    assert "AI API Narrative · Advisory Only" in md
    assert ADVISORY_DISCLAIMER in md
    assert "MED-001 remains at 95.00% Orange" in md
    assert "Rs. 205.00M" in md
    assert "Rs. Million" in md

    # Authoritative dashboard table/KPIs still show deterministic metrics.
    assert "95.00%" in md
    assert len(at.session_state["orders_df"]) == 9
    assert at.session_state["audit_log"] == []
    med = (
        at.session_state["finance_df"]
        .set_index("account_code")
        .loc["MED-001", "revised_budget_pkr"]
    )
    assert med == pytest.approx(100.0)


def test_brief_export_is_json_serializable_and_advisory_flagged(
    monkeypatch: pytest.MonkeyPatch,
):
    _clear_ai_env(monkeypatch)
    summary_df, stock_df = _seed_aggregates()
    brief = generate_executive_brief(summary_df, stock_df, language="ur")
    payload = json.loads(json.dumps(brief.to_dict(), ensure_ascii=False))
    assert payload["advisory_only"] is True
    assert payload["can_mutate"] is False
    assert payload["disclaimer"] == ADVISORY_DISCLAIMER
    assert payload["localized_disclaimer"] == URDU_DISCLAIMER
    assert payload["source"] == SOURCE_DETERMINISTIC_FALLBACK
    assert payload["verified_facts"]["total_exposure_pkr"] == pytest.approx(205.0)
    assert resolve_ai_config({}).enabled is False
