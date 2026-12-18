"""Optional AI Executive Brief with deterministic fallback and safety guardrails.

Milestone 6: this module provides an *advisory-only* plain-language narrative
over pre-computed MEDIFUND AI aggregates (``summary_df`` and ``stock_df``).
It never receives raw purchase-order mutation authority and never returns data
that can overwrite budgets, exposure percentages, alert statuses, or stock
days. Every number shown to users remains owned by the deterministic engine in
``src.calculator`` and ``src.alerts``.

Design:
  * Optional API-backed narrative requires BOTH a truthy feature flag
    (``MEDIFUND_AI_ENABLED``) and an API key (``MEDIFUND_AI_API_KEY``,
    ``OPENAI_API_KEY``, or ``GEMINI_API_KEY``).
  * Any missing configuration, offline failure, timeout, or malformed provider
    response instantly falls back to a deterministic bilingual template.
  * Only PKR Millions (``Rs. Million`` / ``Rs. M``) and the strict
    Finance/Medicine/Procurement scope are used.
  * No third-party AI SDK is required: the optional provider call uses the
    Python standard library against an OpenAI-compatible chat completions URL.
"""

from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Mapping

import pandas as pd

ADVISORY_DISCLAIMER = "AI Advisory Only — Human Approval Required"
URDU_DISCLAIMER = "AI مشاورتی معلومات — انسانی منظوری لازمی ہے"
SCOPE_DEPARTMENTS = ("Finance", "Medicine", "Procurement")
UNITS_LABEL = "PKR Millions (Rs. Million)"

SOURCE_DETERMINISTIC_FALLBACK = "deterministic_fallback"
SOURCE_AI_API_ADVISORY = "ai_api_advisory"

ENV_AI_ENABLED = "MEDIFUND_AI_ENABLED"
ENV_AI_API_KEY = "MEDIFUND_AI_API_KEY"
ENV_AI_API_URL = "MEDIFUND_AI_API_URL"
ENV_AI_MODEL = "MEDIFUND_AI_MODEL"
ENV_AI_TIMEOUT = "MEDIFUND_AI_TIMEOUT"
DEFAULT_AI_API_URL = "https://api.openai.com/v1/chat/completions"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_GEMINI_MODEL = "gemini-2.0-flash"
DEFAULT_AI_TIMEOUT_SECONDS = 3.0
MAX_NARRATIVE_CHARS = 4000

TRUTHY_FLAG_VALUES = {"1", "true", "yes", "on"}

BUDGET_STATUS_ORDER = ("Green", "Amber", "Orange", "Red", "Review")
STOCK_STATUS_ORDER = (
    "Critical Low Stock",
    "Low Stock",
    "Adequate",
    "No Consumption Data",
)

SUMMARY_REQUIRED_COLUMNS = (
    "account_code",
    "head_of_account",
    "revised_budget_pkr",
    "Paid",
    "Unpaid_Bills",
    "Open_Orders",
    "Budget_Exposure",
    "Uncommitted_Budget",
    "Exposure_Pct",
    "Status",
)
STOCK_REQUIRED_COLUMNS = (
    "item_id",
    "item_name",
    "account_code",
    "priority_tier",
    "Stock_Days",
    "Stock_Status",
)

SYSTEM_GUARDRAIL_PROMPT = (
    "You are the optional advisory narrator for MEDIFUND AI. Your scope is "
    "strictly Finance, Medicine, and Procurement. Explain ONLY the verified "
    "aggregate figures supplied by the user message. Never invent numbers, "
    "never alter budgets, exposure percentages, alert statuses, or stock days, "
    "and never approve, reject, or pay purchase orders. Always use PKR "
    "Millions and label monetary values with 'Rs. Million' or 'Rs. M'. Treat "
    "all output as advisory only; human approval is required for every action."
)

LanguageCode = str
TextGenerator = Callable[[str, "AIConfig"], str]


@dataclass(frozen=True)
class AIConfig:
    """Resolved optional-provider configuration (never used for mutations)."""

    enabled: bool
    api_key: str | None
    api_url: str
    model: str
    timeout_seconds: float

    @property
    def configured(self) -> bool:
        """True only when the feature flag AND an API key are both present."""
        return bool(self.enabled and self.api_key)


@dataclass(frozen=True)
class ExecutiveBrief:
    """Advisory-only executive brief returned to the dashboard.

    ``verified_facts`` is a frozen snapshot of deterministic aggregates. The
    optional AI pathway only replaces the narrative ``summary`` text; facts,
    bullets, and every dashboard calculation remain deterministic and
    unchanged. This object exposes no mutation methods.
    """

    language: LanguageCode
    headline: str
    summary: str
    bullets: tuple[str, ...]
    verified_facts: Mapping[str, Any]
    source: str
    fallback_reason: str | None = None
    disclaimer: str = ADVISORY_DISCLAIMER
    advisory_only: bool = True

    @property
    def can_mutate(self) -> bool:
        """AI advisory briefs never have mutation authority."""
        return False

    @property
    def localized_disclaimer(self) -> str:
        return URDU_DISCLAIMER if self.language == "ur" else ADVISORY_DISCLAIMER

    def to_text(self) -> str:
        """Render the advisory brief as plain text with units and disclaimer."""
        lines = [self.headline, "", self.summary, ""]
        lines.extend(f"- {bullet}" for bullet in self.bullets)
        lines.extend(["", self.localized_disclaimer])
        if self.localized_disclaimer != self.disclaimer:
            lines.append(self.disclaimer)
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly copy; useful for exports and guardrail tests."""
        return {
            "language": self.language,
            "headline": self.headline,
            "summary": self.summary,
            "bullets": list(self.bullets),
            "verified_facts": _thaw(self.verified_facts),
            "source": self.source,
            "fallback_reason": self.fallback_reason,
            "disclaimer": self.disclaimer,
            "localized_disclaimer": self.localized_disclaimer,
            "advisory_only": self.advisory_only,
            "can_mutate": self.can_mutate,
        }


def _freeze(value: Any) -> Any:
    """Recursively convert containers into read-only structures."""
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    """Convert frozen structures back to JSON-serializable builtins."""
    if isinstance(value, Mapping):
        return {str(k): _thaw(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw(item) for item in value]
    return value


def _normalize_language(language: str) -> LanguageCode:
    normalized = str(language).strip().lower()
    if normalized in {"en", "english"}:
        return "en"
    if normalized in {"ur", "urdu", "اردو"}:
        return "ur"
    raise ValueError(
        f"Unsupported brief language: {language!r}. Use 'en' (English) or 'ur' (Urdu)."
    )


def resolve_ai_config(environ: Mapping[str, str] | None = None) -> AIConfig:
    """Resolve optional AI provider settings from environment/feature flags."""
    env = os.environ if environ is None else environ

    flag_raw = str(env.get(ENV_AI_ENABLED, "")).strip().lower()
    enabled = flag_raw in TRUTHY_FLAG_VALUES

    api_key = ""
    for key_name in (ENV_AI_API_KEY, "OPENAI_API_KEY", "GEMINI_API_KEY"):
        candidate = str(env.get(key_name, "") or "").strip()
        if candidate:
            api_key = candidate
            break

    api_url = (
        str(env.get(ENV_AI_API_URL, "") or "").strip() or DEFAULT_AI_API_URL
    )
    default_model = (
        DEFAULT_GEMINI_MODEL
        if "generativelanguage.googleapis.com" in api_url
        else DEFAULT_OPENAI_MODEL
    )
    model = str(env.get(ENV_AI_MODEL, "") or "").strip() or default_model

    timeout_raw = str(env.get(ENV_AI_TIMEOUT, "") or "").strip()
    try:
        timeout = float(timeout_raw) if timeout_raw else DEFAULT_AI_TIMEOUT_SECONDS
    except ValueError:
        timeout = DEFAULT_AI_TIMEOUT_SECONDS
    timeout = max(0.5, min(timeout, 30.0))

    return AIConfig(
        enabled=enabled,
        api_key=api_key or None,
        api_url=api_url,
        model=model,
        timeout_seconds=timeout,
    )


def is_ai_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Return whether the optional AI feature flag is truthy."""
    return resolve_ai_config(environ).enabled


def is_ai_configured(environ: Mapping[str, str] | None = None) -> bool:
    """Return whether optional API-backed narrative generation is available."""
    return resolve_ai_config(environ).configured


def _require_columns(df: pd.DataFrame, columns: tuple[str, ...], name: str) -> None:
    if not isinstance(df, pd.DataFrame):
        raise ValueError(f"{name} must be a pandas DataFrame of pre-computed aggregates")
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"{name} is missing required columns: {missing}")


def _nullable_float(value: Any) -> float | None:
    try:
        if value is None or pd.isna(value):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _sum_numeric(series: pd.Series) -> float:
    numeric = pd.to_numeric(series, errors="coerce").fillna(0.0)
    return float(numeric.sum())


def _count_statuses(series: pd.Series, order: tuple[str, ...]) -> dict[str, int]:
    raw_counts = series.astype(str).value_counts().to_dict()
    counts = {status: int(raw_counts.get(status, 0)) for status in order}
    for extra_status, count in raw_counts.items():
        if extra_status not in counts:
            counts[str(extra_status)] = int(count)
    return counts


def build_verified_facts(
    summary_df: pd.DataFrame,
    stock_df: pd.DataFrame,
) -> Mapping[str, Any]:
    """Build an immutable, read-only snapshot of deterministic aggregates.

    Only pre-computed ``summary_df`` and ``stock_df`` are accepted. Inputs are
    copied and never modified. The returned mapping is deeply frozen so the
    advisory layer cannot alter authoritative budget, exposure, status, or
    stock-day facts.
    """
    _require_columns(summary_df, SUMMARY_REQUIRED_COLUMNS, "summary_df")
    _require_columns(stock_df, STOCK_REQUIRED_COLUMNS, "stock_df")

    summary = summary_df.copy(deep=True)
    stock = stock_df.copy(deep=True)

    account_facts: list[dict[str, Any]] = []
    for _, row in summary.iterrows():
        account_facts.append(
            {
                "account_code": str(row["account_code"]),
                "head_of_account": str(row["head_of_account"]),
                "revised_budget_pkr": _nullable_float(row["revised_budget_pkr"]),
                "paid_pkr": _nullable_float(row["Paid"]),
                "unpaid_bills_pkr": _nullable_float(row["Unpaid_Bills"]),
                "open_orders_pkr": _nullable_float(row["Open_Orders"]),
                "budget_exposure_pkr": _nullable_float(row["Budget_Exposure"]),
                "uncommitted_budget_pkr": _nullable_float(row["Uncommitted_Budget"]),
                "exposure_pct": _nullable_float(row["Exposure_Pct"]),
                "status": str(row["Status"]),
            }
        )

    stock_facts: list[dict[str, Any]] = []
    for _, row in stock.iterrows():
        stock_facts.append(
            {
                "item_id": str(row["item_id"]),
                "item_name": str(row["item_name"]),
                "account_code": str(row["account_code"]),
                "priority_tier": str(row["priority_tier"]),
                "stock_days": _nullable_float(row["Stock_Days"]),
                "stock_status": str(row["Stock_Status"]),
            }
        )

    budget_status_counts = _count_statuses(summary["Status"], BUDGET_STATUS_ORDER)
    stock_status_counts = _count_statuses(
        stock["Stock_Status"], STOCK_STATUS_ORDER
    )

    exposures = [fact for fact in account_facts if fact["exposure_pct"] is not None]
    highest_exposure = (
        max(exposures, key=lambda fact: float(fact["exposure_pct"]))
        if exposures
        else None
    )

    critical_low_stock_items = [
        fact for fact in stock_facts if fact["stock_status"] == "Critical Low Stock"
    ]
    low_stock_items = [
        fact for fact in stock_facts if fact["stock_status"] == "Low Stock"
    ]
    no_consumption_data_items = [
        fact
        for fact in stock_facts
        if fact["stock_status"] == "No Consumption Data"
    ]

    facts = {
        "scope_departments": SCOPE_DEPARTMENTS,
        "units": UNITS_LABEL,
        "account_count": int(len(summary)),
        "stock_item_count": int(len(stock)),
        "total_revised_budget_pkr": _sum_numeric(summary["revised_budget_pkr"]),
        "total_exposure_pkr": _sum_numeric(summary["Budget_Exposure"]),
        "total_uncommitted_funds_pkr": _sum_numeric(summary["Uncommitted_Budget"]),
        "budget_status_counts": budget_status_counts,
        "stock_status_counts": stock_status_counts,
        "highest_exposure": highest_exposure,
        "critical_low_stock_items": critical_low_stock_items,
        "low_stock_items": low_stock_items,
        "no_consumption_data_items": no_consumption_data_items,
        "accounts": account_facts,
        "stock_items": stock_facts,
    }
    return _freeze(facts)


def _money_text(value: float | None) -> str:
    number = 0.0 if value is None else float(value)
    return f"Rs. {number:,.2f}M"


def _status_breakdown(counts: Mapping[str, int], separator: str) -> str:
    return separator.join(f"{status} {int(counts.get(status, 0))}" for status in counts)


def _highest_exposure_text(facts: Mapping[str, Any], language: LanguageCode) -> str:
    highest = facts.get("highest_exposure")
    if highest is None:
        return (
            "کوئی اکاؤنٹ مثبت نظرثانی شدہ بجٹ کے ساتھ دستیاب نہیں"
            if language == "ur"
            else "none (no account has a positive revised budget)"
        )
    pct = highest.get("exposure_pct")
    pct_text = f"{float(pct):.2f}%" if pct is not None else "—"
    if language == "ur":
        return (
            f"{highest.get('head_of_account')} ({highest.get('account_code')}) "
            f"{pct_text} ({highest.get('status')}) پر"
        )
    return (
        f"{highest.get('head_of_account')} ({highest.get('account_code')}) "
        f"at {pct_text} ({highest.get('status')})"
    )


def _critical_items_text(
    facts: Mapping[str, Any], language: LanguageCode
) -> str:
    items = list(facts.get("critical_low_stock_items", ()))
    if not items:
        return "کوئی نہیں" if language == "ur" else "None"
    parts = []
    for item in items:
        days = item.get("stock_days")
        days_text = f"{float(days):.1f}" if days is not None else "—"
        if language == "ur":
            parts.append(
                f"{item.get('item_name')} ({item.get('item_id')}): "
                f"{days_text} دن باقی"
            )
        else:
            parts.append(
                f"{item.get('item_name')} ({item.get('item_id')}): "
                f"{days_text} days remaining"
            )
    separator = "؛ " if language == "ur" else "; "
    return separator.join(parts)


def _headline(language: LanguageCode) -> str:
    if language == "ur":
        return "ایگزیکٹو بریف — فنانس، میڈیسن اور پروکیورمنٹ (Rs. Million)"
    return "Executive Brief — Finance, Medicine & Procurement (Rs. Million)"


def _deterministic_summary(
    facts: Mapping[str, Any], language: LanguageCode
) -> str:
    account_count = int(facts["account_count"])
    budget = float(facts["total_revised_budget_pkr"])
    exposure = float(facts["total_exposure_pkr"])
    uncommitted = float(facts["total_uncommitted_funds_pkr"])
    budget_counts = facts["budget_status_counts"]
    stock_counts = facts["stock_status_counts"]
    no_data_count = int(stock_counts.get("No Consumption Data", 0))
    highest_text = _highest_exposure_text(facts, language)
    critical_text = _critical_items_text(facts, language)

    if language == "ur":
        budget_breakdown = _status_breakdown(budget_counts, "، ")
        stock_breakdown = _status_breakdown(stock_counts, "، ")
        return (
            "دائرہ کار: صرف فنانس، میڈیسن اور پروکیورمنٹ۔ تمام مالیاتی "
            "اقدار PKR ملین (Rs. Million) میں ہیں۔ "
            f"موجودہ دائرہ کار میں {account_count} اکاؤنٹس ہیں: کل نظرثانی شدہ "
            f"بجٹ (Total Revised Budget) {_money_text(budget)} (Rs. Million)، "
            f"کل بجٹ ایکسپوژر (Total Exposure) {_money_text(exposure)} (Rs. M)، "
            f"اور کل غیر مختص فنڈز (Total Uncommitted Funds) "
            f"{_money_text(uncommitted)} (Rs. M) ہیں۔ "
            f"بجٹ اسٹیٹس: {budget_breakdown}۔ "
            f"سب سے زیادہ ایکسپوژر: {highest_text}۔ "
            f"میڈیسن اسٹاک اسٹیٹس: {stock_breakdown}۔ "
            f"تنقیدی کم اسٹاک اشیاء (Critical Low Stock): {critical_text}۔ "
            f"بغیر استعمال کے ڈیٹا والی اشیاء (No Consumption Data): {no_data_count}۔"
        )

    budget_breakdown = _status_breakdown(budget_counts, ", ")
    stock_breakdown = _status_breakdown(stock_counts, ", ")
    return (
        "Scope: Finance, Medicine, and Procurement only. All monetary values are "
        "in PKR Millions (Rs. Million). "
        f"Across {account_count} account(s), Total Revised Budget is "
        f"{_money_text(budget)} (Rs. Million), Total Exposure is "
        f"{_money_text(exposure)} (Rs. M), and Total Uncommitted Funds are "
        f"{_money_text(uncommitted)} (Rs. M). "
        f"Budget statuses: {budget_breakdown}. "
        f"Highest exposure: {highest_text}. "
        f"Medicine stock statuses: {stock_breakdown}. "
        f"Critical Low Stock items: {critical_text}. "
        f"No Consumption Data items: {no_data_count}."
    )


def _deterministic_bullets(
    facts: Mapping[str, Any], language: LanguageCode
) -> tuple[str, ...]:
    budget = float(facts["total_revised_budget_pkr"])
    exposure = float(facts["total_exposure_pkr"])
    uncommitted = float(facts["total_uncommitted_funds_pkr"])
    budget_counts = facts["budget_status_counts"]
    stock_counts = facts["stock_status_counts"]
    highest = facts.get("highest_exposure")
    highest_pct = (
        f"{float(highest['exposure_pct']):.2f}%"
        if highest is not None and highest.get("exposure_pct") is not None
        else "—"
    )
    critical_text = _critical_items_text(facts, language)
    no_data_count = int(stock_counts.get("No Consumption Data", 0))

    if language == "ur":
        budget_breakdown = _status_breakdown(budget_counts, "، ")
        stock_breakdown = _status_breakdown(stock_counts, "، ")
        highest_line = (
            f"سب سے زیادہ ایکسپوژر: {highest.get('head_of_account')} "
            f"({highest.get('account_code')}) {highest_pct} "
            f"({highest.get('status')})۔"
            if highest is not None
            else "سب سے زیادہ ایکسپوژر: کوئی نہیں۔"
        )
        return (
            f"کل نظرثانی شدہ بجٹ: {_money_text(budget)} (Rs. Million)؛ "
            f"کل بجٹ ایکسپوژر: {_money_text(exposure)} (Rs. M)؛ "
            f"کل غیر مختص فنڈز: {_money_text(uncommitted)} (Rs. M)۔",
            f"بجٹ اسٹیٹس: {budget_breakdown}۔",
            highest_line,
            f"میڈیسن اسٹاک اسٹیٹس: {stock_breakdown}۔",
            f"تنقیدی کم اسٹاک اشیاء: {critical_text}۔",
            f"بغیر استعمال کے ڈیٹا والی اشیاء: {no_data_count}۔",
            "مشاورتی نوٹ: یہ بریف صرف مشاورت کے لیے ہے؛ بجٹ، ایکسپوژر فیصد، "
            "اسٹیٹس، اسٹاک دن یا خریداری کی منظوری/ادائیگی میں تبدیلی نہیں کر "
            "سکتا۔ انسانی منظوری لازمی ہے۔",
        )

    budget_breakdown = _status_breakdown(budget_counts, ", ")
    stock_breakdown = _status_breakdown(stock_counts, ", ")
    highest_line = (
        f"Highest exposure: {highest.get('head_of_account')} "
        f"({highest.get('account_code')}) at {highest_pct} "
        f"({highest.get('status')})."
        if highest is not None
        else "Highest exposure: none."
    )
    return (
        f"Total Revised Budget: {_money_text(budget)} (Rs. Million); "
        f"Total Exposure: {_money_text(exposure)} (Rs. M); "
        f"Total Uncommitted Funds: {_money_text(uncommitted)} (Rs. M).",
        f"Budget statuses: {budget_breakdown}.",
        highest_line,
        f"Medicine stock statuses: {stock_breakdown}.",
        f"Critical Low Stock items: {critical_text}.",
        f"No Consumption Data items: {no_data_count}.",
        "Advisory only: deterministic calculations and human approval remain "
        "authoritative; AI cannot change budgets, exposure percentages, alert "
        "statuses, stock days, or approve/pay purchase orders.",
    )


def _build_ai_prompt(facts: Mapping[str, Any], language: LanguageCode) -> str:
    language_name = "Urdu (اردو)" if language == "ur" else "English"
    facts_json = json.dumps(_thaw(facts), ensure_ascii=False, indent=2)
    return (
        f"Write a concise executive brief in {language_name} for hospital "
        "leadership using ONLY these pre-computed deterministic aggregates. "
        "All monetary values are in PKR Millions (Rs. Million / Rs. M). "
        "Do not recalculate, do not alter statuses, exposure percentages, "
        "budgets, or stock days, and do not approve or pay any purchase order. "
        "Clearly frame suggestions as advisory requiring human approval.\n\n"
        f"VERIFIED_AGGREGATES:\n{facts_json}"
    )


def _request_ai_narrative(prompt: str, config: AIConfig) -> str:
    """Call an optional OpenAI-compatible chat completions endpoint.

    Only used when both the feature flag and API key are configured. Any
    exception is caught by :func:`generate_executive_brief` to trigger the
    deterministic fallback. The API key is never included in error messages.
    """
    if not config.api_key:
        raise ValueError("No API key configured")
    payload = {
        "model": config.model,
        "temperature": 0.0,
        "messages": [
            {"role": "system", "content": SYSTEM_GUARDRAIL_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }
    request = urllib.request.Request(
        config.api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=config.timeout_seconds) as response:
        raw_body = response.read().decode("utf-8")
    body = json.loads(raw_body)
    choices = body.get("choices") or []
    if not choices:
        raise ValueError("AI provider returned no choices")
    content = choices[0].get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("AI provider returned an empty narrative")
    return content.strip()[:MAX_NARRATIVE_CHARS]


def generate_executive_brief(
    summary_df: pd.DataFrame,
    stock_df: pd.DataFrame,
    language: str = "en",
    *,
    environ: Mapping[str, str] | None = None,
    generator: TextGenerator | None = None,
) -> ExecutiveBrief:
    """Generate an advisory-only executive brief from verified aggregates.

    Parameters
    ----------
    summary_df, stock_df:
        Pre-computed outputs of the deterministic budget/stock calculators.
        Only aggregate columns are read; inputs are never modified.
    language:
        ``"en"`` (English) or ``"ur"`` (Urdu); bilingual display option.
    environ:
        Optional environment mapping for deterministic tests; defaults to
        ``os.environ``.
    generator:
        Optional injectable text generator ``(prompt, config) -> str`` for
        tests or custom provider adapters. Any exception falls back safely.

    The returned :class:`ExecutiveBrief` is always advisory-only; the AI path
    can replace the narrative ``summary`` string but never the frozen
    ``verified_facts`` or any dashboard metric.
    """
    lang = _normalize_language(language)
    facts = build_verified_facts(summary_df, stock_df)
    headline = _headline(lang)
    deterministic_summary = _deterministic_summary(facts, lang)
    bullets = _deterministic_bullets(facts, lang)

    config = resolve_ai_config(environ)
    fallback_reason: str | None = None

    if not config.enabled:
        fallback_reason = (
            f"Feature flag {ENV_AI_ENABLED} is not enabled; "
            "deterministic rule-based fallback used."
        )
    elif not config.api_key:
        fallback_reason = (
            "No API key configured; deterministic rule-based fallback used."
        )
    else:
        prompt = _build_ai_prompt(facts, lang)
        try:
            if generator is not None:
                narrative = generator(prompt, config)
            else:
                narrative = _request_ai_narrative(prompt, config)
            if not isinstance(narrative, str) or not narrative.strip():
                raise ValueError("AI narrative was empty")
        except Exception as exc:  # offline/timeout/provider errors all fallback
            fallback_reason = (
                f"AI API unavailable ({type(exc).__name__}); "
                "deterministic rule-based fallback used."
            )
        else:
            return ExecutiveBrief(
                language=lang,
                headline=headline,
                summary=narrative.strip()[:MAX_NARRATIVE_CHARS],
                bullets=bullets,
                verified_facts=facts,
                source=SOURCE_AI_API_ADVISORY,
                fallback_reason=None,
            )

    return ExecutiveBrief(
        language=lang,
        headline=headline,
        summary=deterministic_summary,
        bullets=bullets,
        verified_facts=facts,
        source=SOURCE_DETERMINISTIC_FALLBACK,
        fallback_reason=fallback_reason,
    )


# Friendly aliases for callers that prefer an "AI summary" name.
generate_ai_summary = generate_executive_brief
generate_advisory_brief = generate_executive_brief

__all__ = [
    "ADVISORY_DISCLAIMER",
    "URDU_DISCLAIMER",
    "AIConfig",
    "ExecutiveBrief",
    "SOURCE_AI_API_ADVISORY",
    "SOURCE_DETERMINISTIC_FALLBACK",
    "build_verified_facts",
    "generate_advisory_brief",
    "generate_ai_summary",
    "generate_executive_brief",
    "is_ai_configured",
    "is_ai_enabled",
    "resolve_ai_config",
]
