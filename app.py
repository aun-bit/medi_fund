"""MEDIFUND AI — Finance, Medicine & Procurement Monitor (Rs. Million).

Milestone 4–6: vibrant Clinical FinTech dashboard with live deterministic
mutations/audit trail plus an optional, advisory-only executive brief.
All financial calculations, alerts, and stock metrics are rule-based and
deterministic (see ``src.calculator`` / ``src.engine``, ``src.alerts``, and
``src.ai_brief``). Strict 3-department scope: Finance, Medicine, Procurement.
"""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

try:
    import altair as alt
except ImportError:  # pragma: no cover - fallback to HTML/Streamlit charts
    alt = None

from src.ai_brief import (
    ADVISORY_DISCLAIMER,
    SOURCE_AI_API_ADVISORY,
    generate_executive_brief,
)
from src.alerts import generate_management_summary
from src.engine import (
    add_purchase_order,
    calculate_budget_summary,
    calculate_stock_risk,
    transition_bill_to_paid,
)
from src.loader import load_data

DATA_DIR = Path(__file__).resolve().parent / "data"
TITLE = "MEDIFUND AI — Finance, Medicine & Procurement Monitor (Rs. Million)"

PALETTE = {
    "cobalt": "#2563EB",
    "violet": "#7C3AED",
    "emerald": "#10B981",
    "amber": "#F59E0B",
    "coral": "#F97316",
    "crimson": "#EF4444",
    "slate": "#0F172A",
}

STATUS_COLORS = {
    "Green": "#10B981",
    "Amber": "#F59E0B",
    "Orange": "#F97316",
    "Red": "#EF4444",
    "Review": "#7C3AED",
}

STOCK_ORDER = [
    "Critical Low Stock",
    "Low Stock",
    "Adequate",
    "No Consumption Data",
]

CSS = """
<style>
.stApp {
  background:
    radial-gradient(circle at 6% 4%, rgba(37, 99, 235, 0.16), transparent 26%),
    radial-gradient(circle at 94% 6%, rgba(124, 58, 237, 0.16), transparent 25%),
    radial-gradient(circle at 52% 102%, rgba(16, 185, 129, 0.12), transparent 30%),
    linear-gradient(180deg, #F8FAFC 0%, #EEF2FF 58%, #F1F5F9 100%);
  color: #0F172A;
  font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
}
header[data-testid="stHeader"] {
  background: rgba(248, 250, 252, 0.72);
  backdrop-filter: blur(10px);
}
.block-container {
  padding-top: 1.8rem !important;
  padding-bottom: 3rem !important;
  max-width: 1500px;
}
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #FFFFFF 0%, #EEF2FF 55%, #E0E7FF 100%);
  border-right: 1px solid #DBEAFE;
}
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
  color: #1E1B4B;
}
.mf-sidebar-brand {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.85rem 0.9rem;
  margin-bottom: 0.9rem;
  border-radius: 16px;
  color: #FFFFFF;
  background: linear-gradient(135deg, #2563EB 0%, #7C3AED 58%, #10B981 100%);
  box-shadow: 0 10px 24px rgba(37, 99, 235, 0.28);
}
.mf-brand-mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.2);
  border: 1px solid rgba(255, 255, 255, 0.35);
  font-weight: 800;
  letter-spacing: 0.04em;
}
.mf-sidebar-title { font-weight: 800; font-size: 1rem; line-height: 1.15; }
.mf-sidebar-sub { font-size: 0.74rem; opacity: 0.92; margin-top: 0.15rem; }

.mf-hero {
  position: relative;
  overflow: hidden;
  border-radius: 26px;
  padding: 28px 30px 24px;
  color: #FFFFFF;
  background: linear-gradient(135deg, #2563EB 0%, #7C3AED 48%, #10B981 100%);
  box-shadow: 0 22px 46px rgba(37, 99, 235, 0.28);
  margin-bottom: 1rem;
}
.mf-hero::before {
  content: "";
  position: absolute;
  width: 280px;
  height: 280px;
  right: -80px;
  top: -130px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.24), transparent 68%);
}
.mf-hero::after {
  content: "";
  position: absolute;
  width: 190px;
  height: 190px;
  left: -70px;
  bottom: -105px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(245, 158, 11, 0.36), transparent 70%);
}
.mf-hero-top {
  position: relative;
  z-index: 1;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.8rem;
  flex-wrap: wrap;
}
.mf-brand-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.32rem 0.7rem;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.18);
  border: 1px solid rgba(255, 255, 255, 0.35);
  font-weight: 800;
  font-size: 0.74rem;
  letter-spacing: 0.09em;
}
.mf-hero h1 {
  position: relative;
  z-index: 1;
  margin: 0.8rem 0 0.45rem;
  font-size: clamp(1.55rem, 2.7vw, 2.35rem);
  line-height: 1.14;
  letter-spacing: -0.02em;
  font-weight: 800;
  color: #FFFFFF;
}
.mf-hero-sub {
  position: relative;
  z-index: 1;
  margin: 0;
  max-width: 900px;
  font-size: 0.98rem;
  line-height: 1.5;
  color: rgba(255, 255, 255, 0.94);
}
.mf-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.38rem 0.78rem;
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.28);
  border: 1px solid rgba(255, 255, 255, 0.35);
  font-size: 0.78rem;
  font-weight: 700;
  color: #FFFFFF;
  white-space: nowrap;
}
.mf-dept-badges {
  position: relative;
  z-index: 1;
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-top: 1rem;
}
.dept-badge {
  display: inline-flex;
  align-items: center;
  padding: 0.3rem 0.68rem;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 800;
  letter-spacing: 0.02em;
  color: #FFFFFF;
  background: rgba(15, 23, 42, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.4);
}
.dept-badge.dept-units {
  background: rgba(245, 158, 11, 0.92);
  border-color: rgba(255, 255, 255, 0.55);
  color: #1F2937;
}

.mf-kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 1rem;
  margin: 0.9rem 0 1.25rem;
}
.mf-kpi {
  position: relative;
  overflow: hidden;
  min-height: 142px;
  padding: 18px 20px;
  border-radius: 20px;
  color: #FFFFFF;
  box-shadow: 0 14px 30px rgba(15, 23, 42, 0.16);
}
.mf-kpi::after {
  content: "";
  position: absolute;
  width: 130px;
  height: 130px;
  right: -45px;
  bottom: -65px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(255, 255, 255, 0.26), transparent 68%);
}
.mf-kpi-cobalt { background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 58%, #4338CA 100%); }
.mf-kpi-violet { background: linear-gradient(135deg, #7C3AED 0%, #6D28D9 55%, #4C1D95 100%); }
.mf-kpi-emerald { background: linear-gradient(135deg, #10B981 0%, #059669 58%, #0F766E 100%); }
.mf-kpi-amber { background: linear-gradient(135deg, #F59E0B 0%, #F97316 62%, #EA580C 100%); }
.mf-kpi-danger { background: linear-gradient(135deg, #F97316 0%, #EF4444 58%, #B91C1C 100%); }
.mf-kpi-label {
  font-size: 0.74rem;
  font-weight: 800;
  letter-spacing: 0.07em;
  text-transform: uppercase;
  color: rgba(255, 255, 255, 0.9);
}
.mf-kpi-value {
  margin-top: 0.35rem;
  font-size: clamp(1.55rem, 2.2vw, 2rem);
  line-height: 1.1;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.mf-kpi-unit {
  font-size: 0.82rem;
  font-weight: 700;
  opacity: 0.94;
  margin-left: 0.2rem;
}
.mf-kpi-sub {
  margin-top: 0.55rem;
  font-size: 0.76rem;
  line-height: 1.35;
  color: rgba(255, 255, 255, 0.92);
}

.mf-section-title {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  margin: 1.45rem 0 0.6rem;
  font-size: 1.12rem;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: #1E293B;
}
.mf-section-title::before {
  content: "";
  display: inline-block;
  width: 6px;
  height: 22px;
  border-radius: 999px;
  background: linear-gradient(180deg, #2563EB, #7C3AED 55%, #10B981);
}
.mf-note {
  font-size: 0.82rem;
  color: #475569;
  margin: -0.2rem 0 0.65rem;
}
.mf-filter-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin: 0.2rem 0 0.4rem;
}
.mf-chip {
  display: inline-flex;
  align-items: center;
  padding: 0.28rem 0.68rem;
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 700;
  border: 1px solid #C7D2FE;
  background: #FFFFFF;
  color: #3730A3;
}
.mf-chip.active {
  color: #FFFFFF;
  border-color: transparent;
  background: linear-gradient(135deg, #2563EB, #7C3AED);
}

.mf-alert-stack {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  margin-top: 0.35rem;
}
.mf-alert {
  display: flex;
  align-items: flex-start;
  gap: 0.75rem;
  padding: 0.85rem 1rem;
  border-radius: 14px;
  border-left: 6px solid #2563EB;
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);
}
.mf-alert-badge {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.28rem 0.58rem;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.82);
  font-size: 0.70rem;
  font-weight: 800;
  letter-spacing: 0.04em;
  white-space: nowrap;
}
.mf-alert-text {
  font-size: 0.9rem;
  line-height: 1.45;
  color: #0F172A;
  word-break: break-word;
  font-weight: 600;
}
.mf-alert-red { background: linear-gradient(90deg, #FEF2F2, #FEE2E2); border-left-color: #EF4444; }
.mf-alert-red .mf-alert-badge { color: #991B1B; }
.mf-alert-critical { background: linear-gradient(90deg, #FFF1F2, #FFE4E6); border-left-color: #EF4444; }
.mf-alert-critical .mf-alert-badge { color: #9F1239; }
.mf-alert-data { background: linear-gradient(90deg, #F5F3FF, #EDE9FE); border-left-color: #7C3AED; }
.mf-alert-data .mf-alert-badge { color: #5B21B6; }
.mf-alert-orange { background: linear-gradient(90deg, #FFF7ED, #FFEDD5); border-left-color: #F97316; }
.mf-alert-orange .mf-alert-badge { color: #9A3412; }
.mf-alert-review { background: linear-gradient(90deg, #FFFBEB, #FEF3C7); border-left-color: #F59E0B; }
.mf-alert-review .mf-alert-badge { color: #92400E; }
.mf-alert-clear { background: linear-gradient(90deg, #ECFDF5, #D1FAE5); border-left-color: #10B981; }
.mf-alert-clear .mf-alert-badge { color: #065F46; }

.mf-table-wrap {
  overflow-x: auto;
  border-radius: 16px;
  border: 1px solid #DBEAFE;
  background: #FFFFFF;
  box-shadow: 0 12px 26px rgba(15, 23, 42, 0.08);
  margin-bottom: 0.6rem;
}
table.mf-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.86rem;
}
table.mf-table thead th {
  background: linear-gradient(135deg, #1E3A8A 0%, #312E81 55%, #4C1D95 100%);
  color: #F8FAFC;
  padding: 0.8rem 0.72rem;
  text-align: left;
  font-weight: 800;
  font-size: 0.78rem;
  letter-spacing: 0.02em;
  white-space: nowrap;
}
table.mf-table tbody td {
  padding: 0.68rem 0.72rem;
  border-bottom: 1px solid #E2E8F0;
  color: #0F172A;
  vertical-align: middle;
}
table.mf-table tbody tr:last-child td { border-bottom: none; }
table.mf-table tbody tr:nth-child(even) { background: #F8FAFC; }
table.mf-table tbody tr:hover { background: #EEF2FF; }
table.mf-table td.num, table.mf-table th.num {
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.mf-account-code {
  display: inline-block;
  padding: 0.2rem 0.5rem;
  border-radius: 8px;
  background: #EFF6FF;
  color: #1D4ED8;
  font-weight: 800;
  font-size: 0.78rem;
  white-space: nowrap;
}
.mf-empty {
  padding: 1.2rem;
  border-radius: 14px;
  border: 1px dashed #93C5FD;
  background: #EFF6FF;
  color: #1E3A8A;
  font-weight: 600;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.24rem 0.62rem;
  border-radius: 999px;
  font-weight: 800;
  font-size: 0.74rem;
  letter-spacing: 0.01em;
  white-space: nowrap;
}
.pill-green { background: linear-gradient(135deg, #D1FAE5, #A7F3D0); color: #065F46; }
.pill-amber { background: linear-gradient(135deg, #FEF3C7, #FDE68A); color: #92400E; }
.pill-orange { background: linear-gradient(135deg, #FFEDD5, #FDBA74); color: #9A3412; }
.pill-red { background: linear-gradient(135deg, #FEE2E2, #FCA5A5); color: #7F1D1D; }
.pill-review { background: linear-gradient(135deg, #EDE9FE, #C4B5FD); color: #4C1D95; }
.pill-blue { background: linear-gradient(135deg, #DBEAFE, #93C5FD); color: #1E3A8A; }
.pill-gray { background: linear-gradient(135deg, #E2E8F0, #CBD5E1); color: #334155; }

.mf-stock-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(265px, 1fr));
  gap: 1rem;
}
.mf-stock-card {
  border-radius: 18px;
  padding: 1rem 1.05rem;
  border: 1px solid #DBEAFE;
  background: linear-gradient(160deg, #FFFFFF 0%, #F8FAFC 62%, #EEF2FF 100%);
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.08);
}
.mf-stock-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.6rem;
}
.mf-stock-name { font-weight: 800; color: #0F172A; line-height: 1.25; }
.mf-stock-id { margin-top: 0.15rem; font-size: 0.76rem; color: #64748B; font-weight: 600; }
.tier-badge {
  display: inline-flex;
  padding: 0.22rem 0.55rem;
  border-radius: 999px;
  font-size: 0.70rem;
  font-weight: 800;
  letter-spacing: 0.02em;
  white-space: nowrap;
}
.tier-critical { background: linear-gradient(135deg, #FEE2E2, #FCA5A5); color: #7F1D1D; }
.tier-high { background: linear-gradient(135deg, #FFEDD5, #FDBA74); color: #9A3412; }
.tier-routine { background: linear-gradient(135deg, #DBEAFE, #93C5FD); color: #1E3A8A; }
.tier-deferrable { background: linear-gradient(135deg, #E2E8F0, #CBD5E1); color: #334155; }
.mf-stock-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.5rem;
  margin-top: 0.75rem;
}
.mf-stat-label {
  display: block;
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: #64748B;
}
.mf-stat-value {
  display: block;
  margin-top: 0.1rem;
  font-size: 0.9rem;
  font-weight: 800;
  color: #0F172A;
  font-variant-numeric: tabular-nums;
}
.runway-track {
  height: 12px;
  margin: 0.7rem 0 0.55rem;
  border-radius: 999px;
  background: #E2E8F0;
  overflow: hidden;
}
.runway-fill { height: 100%; border-radius: 999px; }
.runway-critical { background: linear-gradient(90deg, #F97316, #EF4444); }
.runway-low { background: linear-gradient(90deg, #F59E0B, #F97316); }
.runway-adequate { background: linear-gradient(90deg, #10B981, #2563EB); }
.runway-nodata {
  min-width: 100%;
  background: repeating-linear-gradient(45deg, #C4B5FD, #C4B5FD 6px, #EDE9FE 6px, #EDE9FE 12px);
}
.mf-stock-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  flex-wrap: wrap;
}
.mf-expiry { font-size: 0.74rem; color: #64748B; font-weight: 600; }

.mf-hbar-row {
  display: grid;
  grid-template-columns: minmax(120px, 170px) 1fr 70px;
  gap: 0.6rem;
  align-items: center;
  margin: 0.5rem 0;
  font-size: 0.84rem;
}
.mf-hbar-label { font-weight: 700; color: #1E293B; overflow-wrap: anywhere; }
.mf-hbar-track {
  position: relative;
  height: 22px;
  border-radius: 999px;
  background: #E2E8F0;
}
.mf-hbar-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #2563EB, #7C3AED); }
.mf-threshold-line {
  position: absolute;
  top: -5px;
  bottom: -5px;
  width: 0;
  border-left: 2px dashed #EF4444;
}
.mf-hbar-value { text-align: right; font-weight: 800; font-variant-numeric: tabular-nums; }

.mf-ai-panel {
  margin-top: 0.55rem;
  padding: 1.05rem 1.15rem;
  border-radius: 18px;
  border: 1px solid #C7D2FE;
  background: linear-gradient(135deg, #FFFFFF 0%, #F5F3FF 48%, #ECFDF5 100%);
  box-shadow: 0 12px 28px rgba(76, 29, 149, 0.10);
}
.mf-ai-topline {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.55rem;
  margin-bottom: 0.7rem;
}
.mf-ai-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.34rem 0.74rem;
  border-radius: 999px;
  color: #FFFFFF;
  font-size: 0.76rem;
  font-weight: 800;
  letter-spacing: 0.02em;
  background: linear-gradient(135deg, #7C3AED 0%, #2563EB 58%, #0F766E 100%);
  box-shadow: 0 8px 18px rgba(37, 99, 235, 0.22);
}
.mf-ai-source {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.3rem 0.66rem;
  border-radius: 999px;
  border: 1px solid #BFDBFE;
  background: #EFF6FF;
  color: #1E3A8A;
  font-size: 0.73rem;
  font-weight: 700;
}
.mf-ai-headline {
  font-size: 1.03rem;
  font-weight: 800;
  color: #1E1B4B;
  margin-bottom: 0.35rem;
  line-height: 1.35;
}
.mf-ai-summary {
  font-size: 0.9rem;
  line-height: 1.58;
  color: #1E293B;
  font-weight: 600;
}
.mf-ai-bullets {
  margin: 0.65rem 0 0.55rem;
  padding-left: 1.15rem;
  color: #334155;
  font-size: 0.84rem;
  line-height: 1.55;
}
.mf-ai-bullets li { margin-bottom: 0.22rem; }
.mf-ai-reason {
  margin-top: 0.35rem;
  padding: 0.45rem 0.62rem;
  border-radius: 10px;
  background: #FEF3C7;
  border: 1px solid #FDE68A;
  color: #78350F;
  font-size: 0.76rem;
  font-weight: 600;
}
.mf-ai-guard {
  margin-top: 0.6rem;
  padding-top: 0.55rem;
  border-top: 1px dashed #C4B5FD;
  color: #475569;
  font-size: 0.75rem;
  line-height: 1.5;
  font-weight: 600;
}
.mf-ai-urdu {
  direction: rtl;
  text-align: right;
  font-family: "Noto Nastaliq Urdu", "Jameel Noori Nastaleeq", "Segoe UI", Tahoma, sans-serif;
  line-height: 1.95;
}
.mf-ai-urdu.mf-ai-bullets { padding-left: 0; padding-right: 1.15rem; }

.mf-footer {
  margin-top: 1.8rem;
  padding: 0.85rem 1rem;
  border-radius: 14px;
  border: 1px solid #C7D2FE;
  background: linear-gradient(90deg, #EEF2FF, #ECFDF5 55%, #FFF7ED);
  color: #334155;
  font-size: 0.78rem;
  line-height: 1.45;
  font-weight: 600;
}

.stButton > button, .stDownloadButton > button, [data-testid="stFormSubmitButton"] button {
  background: linear-gradient(135deg, #2563EB, #7C3AED) !important;
  color: #FFFFFF !important;
  border: none !important;
  border-radius: 12px !important;
  font-weight: 800 !important;
  box-shadow: 0 8px 18px rgba(37, 99, 235, 0.26);
}
.stButton > button:hover, .stDownloadButton > button:hover, [data-testid="stFormSubmitButton"] button:hover {
  filter: brightness(1.07);
  transform: translateY(-1px);
}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input {
  border-radius: 10px !important;
  border-color: #CBD5E1 !important;
}
[data-testid="stVerticalBlockBorderWrapper"] {
  border-radius: 18px !important;
  border-color: #DBEAFE !important;
  background: rgba(255, 255, 255, 0.82) !important;
  box-shadow: 0 10px 26px rgba(15, 23, 42, 0.07);
}

@media (max-width: 1100px) {
  .mf-kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .block-container { padding-left: 0.8rem !important; padding-right: 0.8rem !important; }
  .mf-hero { padding: 20px 18px; border-radius: 20px; }
  .mf-kpi-grid { grid-template-columns: 1fr; }
  .mf-alert { flex-direction: column; gap: 0.45rem; }
  .mf-hbar-row { grid-template-columns: 1fr; gap: 0.25rem; }
  .mf-hbar-value { text-align: left; }
}
</style>
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _reset_state() -> None:
    """Load fresh copies of the seed CSVs and reset the session audit log."""
    finance_df, orders_df, stock_df = load_data(DATA_DIR)
    st.session_state.finance_df = finance_df
    st.session_state.orders_df = orders_df
    st.session_state.stock_df = stock_df
    st.session_state.last_updated_at = _now()
    st.session_state.audit_log = []
    st.session_state.initialized = True


def _append_audit(
    action_type: str,
    reference_id: str,
    status: str,
    notes: str,
    timestamp: str | None = None,
) -> None:
    """Append a deterministic decision/validation entry to the session audit log."""
    st.session_state.setdefault("audit_log", []).append(
        {
            "timestamp": timestamp or _now(),
            "action_type": action_type,
            "reference_id": reference_id or "—",
            "status": status,
            "notes": notes,
        }
    )


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value))


def _money(value: object) -> str:
    if value is None:
        return "—"
    try:
        if pd.isna(value):
            return "—"
    except (TypeError, ValueError):
        return "—"
    return f"{float(value):,.2f}"


def _pct(value: object) -> str:
    if value is None:
        return "—"
    try:
        if pd.isna(value):
            return "—"
    except (TypeError, ValueError):
        return "—"
    return f"{float(value):.2f}%"


def _pill_class(status: str) -> str:
    return {
        "Green": "pill-green",
        "Amber": "pill-amber",
        "Orange": "pill-orange",
        "Red": "pill-red",
        "Review": "pill-review",
        "Critical Low Stock": "pill-red",
        "Low Stock": "pill-orange",
        "Adequate": "pill-green",
        "No Consumption Data": "pill-review",
        "Open Order": "pill-blue",
        "Unpaid Bill": "pill-amber",
        "Paid": "pill-green",
        "Cancelled": "pill-gray",
        "ACCEPTED": "pill-green",
        "REJECTED": "pill-red",
    }.get(status, "pill-gray")


def _pill(status: object) -> str:
    text = "" if status is None else str(status)
    return f'<span class="status-pill {_pill_class(text)}">{_esc(text)}</span>'


def _render_hero(updated_at: str) -> None:
    st.markdown(
        f"""
        <div class="mf-hero">
          <div class="mf-hero-top">
            <span class="mf-brand-chip">🏥 MEDIFUND AI</span>
            <span class="mf-pill">🕒 Last Successful Update · {_esc(updated_at)}</span>
          </div>
          <h1>Hospital Finance, Medicine &amp; Procurement Command Center</h1>
          <p class="mf-hero-sub">
            Strict 3-department scope: <strong>Finance</strong>, <strong>Medicine</strong>,
            and <strong>Procurement</strong>. Real-time deterministic budget exposure,
            non-duplicating commitment accounting, and essential medicine stock runway.
            All monetary values are in <strong>PKR Millions (Rs. Million)</strong>.
          </p>
          <div class="mf-dept-badges">
            <span class="dept-badge">💳 Finance</span>
            <span class="dept-badge">💊 Medicine</span>
            <span class="dept-badge">📦 Procurement</span>
            <span class="dept-badge dept-units">Units: Rs. Million (PKR Millions)</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_kpis(
    total_budget: float,
    total_exposure: float,
    total_uncommitted: float,
    critical_count: int,
    low_count: int,
    no_data_count: int,
) -> None:
    uncommitted_class = "mf-kpi-emerald" if total_uncommitted >= 0 else "mf-kpi-danger"
    critical_class = "mf-kpi-danger" if critical_count > 0 else "mf-kpi-amber"
    cards = [
        (
            "mf-kpi-cobalt",
            "Total Revised Budget",
            "(Rs. M)",
            f"{total_budget:,.2f}",
            "PKR Millions — Rs. Million",
        ),
        (
            "mf-kpi-violet",
            "Total Exposure",
            "(Rs. M)",
            f"{total_exposure:,.2f}",
            "Paid + Unpaid Bills + Open Orders (excl. Cancelled)",
        ),
        (
            uncommitted_class,
            "Total Uncommitted Funds",
            "(Rs. M)",
            f"{total_uncommitted:,.2f}",
            "Available after active commitments",
        ),
        (
            critical_class,
            "Critical Low-Stock Items",
            "items",
            f"{critical_count}",
            f"Low Stock: {low_count} · No Consumption Data: {no_data_count}",
        ),
    ]
    html_cards = []
    for css_class, label, unit, value, sub in cards:
        html_cards.append(
            f"""
            <div class="mf-kpi {css_class}">
              <div class="mf-kpi-label">{_esc(label)}</div>
              <div class="mf-kpi-value">{_esc(value)}<span class="mf-kpi-unit">{_esc(unit)}</span></div>
              <div class="mf-kpi-sub">{_esc(sub)}</div>
            </div>
            """
        )
    st.markdown(
        f'<div class="mf-kpi-grid">{"".join(html_cards)}</div>',
        unsafe_allow_html=True,
    )


def _render_alerts(alerts: list[str]) -> None:
    meta = {
        "RED": ("mf-alert-red", "RED", "🚨"),
        "CRITICAL STOCK": ("mf-alert-critical", "CRITICAL STOCK", "⚠️"),
        "DATA FLAG": ("mf-alert-data", "DATA FLAG", "🧾"),
        "ORANGE": ("mf-alert-orange", "ORANGE", "🟠"),
        "REVIEW": ("mf-alert-review", "REVIEW", "🔎"),
        "ALL CLEAR": ("mf-alert-clear", "ALL CLEAR", "✅"),
    }
    cards = []
    for message in alerts:
        prefix = next((key for key in meta if message.startswith(key)), "ALL CLEAR")
        css_class, badge, icon = meta[prefix]
        cards.append(
            f"""
            <div class="mf-alert {css_class}">
              <span class="mf-alert-badge">{icon} {_esc(badge)}</span>
              <span class="mf-alert-text">{_esc(message)}</span>
            </div>
            """
        )
    st.markdown(
        f'<div class="mf-alert-stack">{"".join(cards)}</div>',
        unsafe_allow_html=True,
    )


def _render_ai_brief(summary_df: pd.DataFrame, stock_df: pd.DataFrame):
    """Render the optional advisory-only executive brief with bilingual toggle.

    The advisory module receives only pre-computed aggregates and its output is
    display-only: it is never written back into budgets, exposure, alerts,
    stock days, orders, or the audit log.
    """
    selected_language = st.selectbox(
        "Executive Brief Language",
        ["English", "Urdu"],
        index=0,
        key="ai_brief_language",
    )
    language_code = "ur" if str(selected_language).strip().lower() == "urdu" else "en"
    brief = generate_executive_brief(summary_df, stock_df, language=language_code)

    source_label = (
        "AI API Narrative · Advisory Only"
        if brief.source == SOURCE_AI_API_ADVISORY
        else "Deterministic Rule-Based Fallback · Offline/No-Key Safe"
    )
    reason_html = ""
    if brief.fallback_reason:
        reason_html = f'<div class="mf-ai-reason">↳ {_esc(brief.fallback_reason)}</div>'
    direction_class = " mf-ai-urdu" if brief.language == "ur" else ""
    dir_attr = ' dir="rtl"' if brief.language == "ur" else ""
    bullets_html = "".join(
        f"<li>{_esc(bullet)}</li>" for bullet in brief.bullets
    )
    disclaimers = _esc(brief.localized_disclaimer)
    if brief.localized_disclaimer != brief.disclaimer:
        disclaimers = f"{disclaimers} · {_esc(brief.disclaimer)}"

    st.markdown(
        f"""
        <div class="mf-ai-panel">
          <div class="mf-ai-topline">
            <span class="mf-ai-badge">🛡️ {_esc(ADVISORY_DISCLAIMER)}</span>
            <span class="mf-ai-source">⚙️ {_esc(source_label)}</span>
          </div>
          <div class="mf-ai-headline{direction_class}"{dir_attr}>{_esc(brief.headline)}</div>
          <div class="mf-ai-summary{direction_class}"{dir_attr}>{_esc(brief.summary)}</div>
          <ul class="mf-ai-bullets{direction_class}"{dir_attr}>{bullets_html}</ul>
          {reason_html}
          <div class="mf-ai-guard">
            {disclaimers}<br>
            Verified deterministic aggregates only. AI narrative cannot modify budgets,
            exposure percentages, alert statuses, stock days, or approve/pay purchase
            orders. All monetary values are in PKR Millions (Rs. Million / Rs. M).
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    return brief


def _budget_table_html(summary_df: pd.DataFrame) -> str:
    if summary_df.empty:
        return '<div class="mf-empty">No finance accounts match the current department filter.</div>'

    rows = []
    for _, row in summary_df.iterrows():
        rows.append(
            "<tr>"
            f'<td><span class="mf-account-code">{_esc(row["account_code"])}</span></td>'
            f'<td>{_esc(row["head_of_account"])}</td>'
            f'<td class="num">{_money(row["revised_budget_pkr"])}</td>'
            f'<td class="num">{_money(row["Paid"])}</td>'
            f'<td class="num">{_money(row["Unpaid_Bills"])}</td>'
            f'<td class="num">{_money(row["Open_Orders"])}</td>'
            f'<td class="num">{_money(row["Budget_Exposure"])}</td>'
            f'<td class="num">{_pct(row["Exposure_Pct"])}</td>'
            f'<td class="num">{_money(row["Uncommitted_Budget"])}</td>'
            f'<td>{_pill(row["Status"])}</td>'
            "</tr>"
        )
    return (
        '<div class="mf-table-wrap">'
        '<table class="mf-table">'
        "<thead><tr>"
        "<th>Account Code</th>"
        "<th>Head of Account</th>"
        '<th class="num">Revised Budget (Rs. M)</th>'
        '<th class="num">Paid (Rs. M)</th>'
        '<th class="num">Unpaid Bills (Rs. M)</th>'
        '<th class="num">Open Orders (Rs. M)</th>'
        '<th class="num">Budget Exposure (Rs. M)</th>'
        '<th class="num">Exposure %</th>'
        '<th class="num">Uncommitted (Rs. M)</th>'
        "<th>Status</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table></div>"
    )


def _altair_exposure_chart(summary_df: pd.DataFrame):
    chart_df = (
        summary_df[["head_of_account", "Exposure_Pct", "Status"]]
        .dropna(subset=["Exposure_Pct"])
        .copy()
    )
    if chart_df.empty:
        return None
    chart_df["Exposure_Pct"] = chart_df["Exposure_Pct"].astype(float)
    status_domain = ["Green", "Amber", "Orange", "Red", "Review"]
    status_range = [STATUS_COLORS[status] for status in status_domain]

    bars = (
        alt.Chart(chart_df)
        .mark_bar(cornerRadius=8, height=26)
        .encode(
            y=alt.Y("head_of_account:N", title=None, sort="-x"),
            x=alt.X(
                "Exposure_Pct:Q",
                title="Exposure % of Revised Budget (100% = budget exhausted)",
            ),
            color=alt.Color(
                "Status:N",
                scale=alt.Scale(domain=status_domain, range=status_range),
                legend=alt.Legend(title="Budget Status", orient="bottom"),
            ),
            tooltip=[
                alt.Tooltip("head_of_account:N", title="Head of Account"),
                alt.Tooltip("Exposure_Pct:Q", title="Exposure %", format=".2f"),
                alt.Tooltip("Status:N", title="Status"),
            ],
        )
    )
    threshold = (
        alt.Chart(pd.DataFrame({"threshold": [100.0]}))
        .mark_rule(color="#EF4444", strokeWidth=2.5, strokeDash=[8, 5])
        .encode(x="threshold:Q")
    )
    return (
        (bars + threshold)
        .properties(height=max(220, 52 * len(chart_df)))
        .configure_axis(
            grid=True,
            gridColor="#E2E8F0",
            labelColor="#334155",
            titleColor="#0F172A",
            labelLimit=220,
        )
        .configure_view(strokeWidth=0)
        .interactive()
    )


def _altair_commitment_chart(summary_df: pd.DataFrame):
    if summary_df.empty:
        return None
    melt = summary_df.melt(
        id_vars=["head_of_account"],
        value_vars=["Paid", "Unpaid_Bills", "Open_Orders"],
        var_name="Bucket",
        value_name="Amount",
    )
    melt["Bucket"] = melt["Bucket"].map(
        {
            "Paid": "Paid",
            "Unpaid_Bills": "Unpaid Bills",
            "Open_Orders": "Open Orders",
        }
    )
    melt["Amount (Rs. M)"] = melt["Amount"].astype(float)
    return (
        alt.Chart(melt)
        .mark_bar(cornerRadius=6)
        .encode(
            y=alt.Y("head_of_account:N", title=None, sort=None),
            x=alt.X("Amount (Rs. M):Q", title="Amount (Rs. Million)"),
            color=alt.Color(
                "Bucket:N",
                scale=alt.Scale(
                    domain=["Paid", "Unpaid Bills", "Open Orders"],
                    range=["#2563EB", "#F97316", "#7C3AED"],
                ),
                legend=alt.Legend(title="Commitment Bucket", orient="bottom"),
            ),
            tooltip=[
                alt.Tooltip("head_of_account:N", title="Head of Account"),
                alt.Tooltip("Bucket:N", title="Bucket"),
                alt.Tooltip(
                    "Amount (Rs. M):Q",
                    title="Amount (Rs. Million)",
                    format=".2f",
                ),
            ],
        )
        .properties(height=max(240, 52 * len(summary_df)))
        .configure_axis(
            grid=True,
            gridColor="#E2E8F0",
            labelColor="#334155",
            titleColor="#0F172A",
            labelLimit=220,
        )
        .configure_view(strokeWidth=0)
        .interactive()
    )


def _fallback_exposure_html(summary_df: pd.DataFrame) -> str:
    """Custom CSS bars with a dashed 100% threshold line (if Altair absent)."""
    max_scale = 120.0
    threshold_left = (100.0 / max_scale) * 100.0
    rows = []
    for _, row in summary_df.iterrows():
        pct = row["Exposure_Pct"]
        status = str(row["Status"])
        if pd.isna(pct):
            width = 0.0
            label = "—"
            color = STATUS_COLORS.get(status, "#7C3AED")
        else:
            pct_val = float(pct)
            width = max(2.0, min(pct_val / max_scale * 100.0, 100.0))
            label = f"{pct_val:.2f}%"
            color = STATUS_COLORS.get(status, "#2563EB")
        rows.append(
            '<div class="mf-hbar-row">'
            f'<div class="mf-hbar-label">{_esc(row["head_of_account"])}</div>'
            '<div class="mf-hbar-track">'
            f'<div class="mf-hbar-fill" style="width:{width:.1f}%;background:{color};"></div>'
            f'<div class="mf-threshold-line" style="left:{threshold_left:.2f}%;"></div>'
            "</div>"
            f'<div class="mf-hbar-value">{_esc(label)}</div>'
            "</div>"
        )
    return (
        '<div class="mf-hbar-chart">'
        + "".join(rows)
        + "</div>"
        + '<div class="mf-note">Dashed crimson line = 100% budget threshold.</div>'
    )


def _stock_cards_html(stock_df: pd.DataFrame) -> str:
    if stock_df.empty:
        return '<div class="mf-empty">No medicine stock items match the current department filter.</div>'

    tier_class = {
        "Critical": "tier-critical",
        "High": "tier-high",
        "Routine": "tier-routine",
        "Deferrable": "tier-deferrable",
    }
    runway_class = {
        "Critical Low Stock": "runway-critical",
        "Low Stock": "runway-low",
        "Adequate": "runway-adequate",
        "No Consumption Data": "runway-nodata",
    }
    cards = []
    for _, row in stock_df.iterrows():
        status = str(row["Stock_Status"])
        tier = str(row["priority_tier"])
        days = row["Stock_Days"]
        if pd.isna(days):
            days_text = "No Consumption Data"
            width = 100.0
            fill_class = "runway-nodata"
            days_value = "—"
        else:
            days_val = float(days)
            days_text = f"{days_val:.1f} days"
            width = max(4.0, min(days_val / 30.0 * 100.0, 100.0))
            fill_class = runway_class.get(status, "runway-adequate")
            days_value = f"{days_val:.1f}"
        units = row["usable_stock_units"]
        consumption = row["avg_daily_consumption"]
        units_text = "—" if pd.isna(units) else f"{float(units):,.0f}"
        consumption_text = (
            "—" if pd.isna(consumption) else f"{float(consumption):,.1f}"
        )
        runway_title = f"Stock runway: {days_text} (bar scaled to 30 days)"
        cards.append(
            f"""
            <div class="mf-stock-card">
              <div class="mf-stock-head">
                <div>
                  <div class="mf-stock-name">{_esc(row["item_name"])}</div>
                  <div class="mf-stock-id">{_esc(row["item_id"])} · {_esc(row["account_code"])}</div>
                </div>
                <span class="tier-badge {tier_class.get(tier, "tier-deferrable")}">{_esc(tier)}</span>
              </div>
              <div class="mf-stock-stats">
                <div>
                  <span class="mf-stat-label">Stock Days Left</span>
                  <span class="mf-stat-value">{_esc(days_value)}</span>
                </div>
                <div>
                  <span class="mf-stat-label">Usable Units</span>
                  <span class="mf-stat-value">{_esc(units_text)}</span>
                </div>
                <div>
                  <span class="mf-stat-label">Avg Daily Use</span>
                  <span class="mf-stat-value">{_esc(consumption_text)}</span>
                </div>
              </div>
              <div class="runway-track" title="{_esc(runway_title)}">
                <div class="runway-fill {fill_class}" style="width:{width:.1f}%;"></div>
              </div>
              <div class="mf-stock-foot">
                {_pill(status)}
                <span class="mf-expiry">Expiry: {_esc(row["expiry_date"])}</span>
              </div>
            </div>
            """
        )
    return f'<div class="mf-stock-grid">{"".join(cards)}</div>'


def _filter_orders(
    orders_df: pd.DataFrame,
    selected_account: str,
    search_text: str,
    selected_status: str,
) -> pd.DataFrame:
    df = orders_df.copy()
    if selected_account != "All":
        df = df[df["account_code"] == selected_account]
    if selected_status != "All Statuses":
        df = df[df["bill_status"] == selected_status]
    query = (search_text or "").strip().lower()
    if query and not df.empty:
        search_cols = [
            "po_id",
            "account_code",
            "item_name",
            "vendor",
            "invoice_id",
            "bill_status",
            "order_date",
        ]
        mask = pd.Series(False, index=df.index)
        for col in search_cols:
            if col in df.columns:
                mask = mask | df[col].fillna("").astype(str).str.lower().str.contains(
                    query, regex=False
                )
        df = df[mask]
    return df


def _orders_table_html(orders_df: pd.DataFrame) -> str:
    if orders_df.empty:
        return '<div class="mf-empty">No purchase orders match the current scope, search, and status filters.</div>'

    rows = []
    for _, row in orders_df.iterrows():
        invoice = row["invoice_id"]
        invoice_text = "—" if pd.isna(invoice) or str(invoice).strip() == "" else str(invoice)
        rows.append(
            "<tr>"
            f'<td><span class="mf-account-code">{_esc(row["po_id"])}</span></td>'
            f'<td>{_esc(row["account_code"])}</td>'
            f'<td>{_esc(row["item_name"])}</td>'
            f'<td>{_esc(row["vendor"])}</td>'
            f'<td class="num">{_money(row["order_value_pkr"])}</td>'
            f'<td>{_esc(invoice_text)}</td>'
            f'<td>{_pill(row["bill_status"])}</td>'
            f'<td class="num">{_money(row["paid_amount_pkr"])}</td>'
            f'<td>{_esc(row["order_date"])}</td>'
            "</tr>"
        )
    return (
        '<div class="mf-table-wrap">'
        '<table class="mf-table">'
        "<thead><tr>"
        "<th>PO ID</th><th>Account Code</th><th>Item Name</th><th>Vendor</th>"
        '<th class="num">Order Value (Rs. M)</th><th>Invoice ID</th>'
        "<th>Bill Status</th>"
        '<th class="num">Paid Amount (Rs. M)</th><th>Order Date</th>'
        "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table></div>"
    )


def _audit_table_html(audit_log: list[dict]) -> str:
    if not audit_log:
        return (
            '<div class="mf-empty">No decisions or validation events recorded in this '
            "session yet. Use Add New Purchase Order or Mark Unpaid Bill as Paid to "
            "begin the audit trail.</div>"
        )
    action_class = {"ADD_PO": "pill-blue", "MARK_PAID": "pill-amber"}
    rows = []
    for entry in reversed(audit_log):
        action = str(entry.get("action_type", ""))
        rows.append(
            "<tr>"
            f'<td>{_esc(entry.get("timestamp", ""))}</td>'
            f'<td><span class="status-pill {action_class.get(action, "pill-review")}">'
            f"{_esc(action)}</span></td>"
            f'<td><span class="mf-account-code">{_esc(entry.get("reference_id", "—"))}</span></td>'
            f'<td>{_pill(entry.get("status", ""))}</td>'
            f'<td>{_esc(entry.get("notes", ""))}</td>'
            "</tr>"
        )
    return (
        '<div class="mf-table-wrap">'
        '<table class="mf-table">'
        "<thead><tr>"
        "<th>Timestamp</th><th>Action Type</th><th>Reference ID</th>"
        "<th>Status</th><th>Notes</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table></div>"
    )


# ---------------------------------------------------------------------------
# Page setup, CSS, and deterministic seed state
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="MEDIFUND AI — Finance, Medicine & Procurement (Rs. Million)",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(CSS, unsafe_allow_html=True)

if not st.session_state.get("initialized", False):
    _reset_state()

all_finance_df = st.session_state.finance_df
all_orders_df = st.session_state.orders_df
all_stock_df = st.session_state.stock_df
account_codes = all_finance_df["account_code"].astype(str).tolist()
account_heads = dict(
    zip(
        all_finance_df["account_code"].astype(str),
        all_finance_df["head_of_account"].astype(str),
    )
)

# ---------------------------------------------------------------------------
# Sidebar: deterministic controls with live mutation & audit logging
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        """
        <div class="mf-sidebar-brand">
          <span class="mf-brand-mark">MF</span>
          <div>
            <div class="mf-sidebar-title">MEDIFUND AI</div>
            <div class="mf-sidebar-sub">Finance · Medicine · Procurement</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("### ⚡ Quick Actions")

    st.subheader("Add New Purchase Order")
    with st.form("add_po_form"):
        po_id = st.text_input("PO ID (unique)", value="PO-104")
        account_code = st.selectbox("Account Code", account_codes)
        item_name = st.text_input("Item Name", value="Emergency Medicine Batch")
        vendor = st.text_input("Vendor", value="Alpha Pharma")
        invoice_id = st.text_input(
            "Invoice ID (optional, unique if provided)", value=""
        )
        bill_status = st.selectbox(
            "Bill Status",
            ["Open Order", "Unpaid Bill", "Paid", "Cancelled"],
        )
        order_value = st.number_input(
            "Order Value (Rs. Million)",
            min_value=0.0,
            value=10.0,
            step=1.0,
            format="%.2f",
        )
        add_submitted = st.form_submit_button("➕ Submit Open Order")
        if add_submitted:
            po_id_clean = po_id.strip()
            invoice_clean = invoice_id.strip()
            order_value_num = float(order_value)
            paid_amount = order_value_num if bill_status == "Paid" else 0.0
            reference = po_id_clean or invoice_clean or "—"
            try:
                new_order = {
                    "po_id": po_id_clean,
                    "account_code": account_code,
                    "item_name": item_name.strip(),
                    "vendor": vendor.strip(),
                    "order_value_pkr": order_value_num,
                    "invoice_id": invoice_clean,
                    "bill_status": bill_status,
                    "paid_amount_pkr": paid_amount,
                    "order_date": datetime.now().strftime("%Y-%m-%d"),
                }
                updated_orders = add_purchase_order(
                    st.session_state.orders_df,
                    new_order,
                    set(st.session_state.finance_df["account_code"].astype(str)),
                )
            except ValueError as exc:
                _append_audit("ADD_PO", reference, "REJECTED", str(exc))
                st.error(str(exc))
            else:
                update_ts = _now()
                st.session_state.orders_df = updated_orders
                st.session_state.last_updated_at = update_ts
                invoice_note = (
                    f"invoice_id={invoice_clean}" if invoice_clean else "invoice_id blank"
                )
                _append_audit(
                    "ADD_PO",
                    po_id_clean,
                    "ACCEPTED",
                    f"Added {bill_status} PO for {item_name.strip()} ({vendor.strip()}) "
                    f"at Rs. {order_value_num:.2f}M under {account_code}; {invoice_note}.",
                    timestamp=update_ts,
                )
                st.rerun()

    st.subheader("Mark Unpaid Bill as Paid")
    unpaid_ids = st.session_state.orders_df.loc[
        st.session_state.orders_df["bill_status"] == "Unpaid Bill", "po_id"
    ].tolist()
    with st.form("pay_bill_form"):
        if unpaid_ids:
            selected_po = st.selectbox("Unpaid Bill PO ID", unpaid_ids)
            pay_submitted = st.form_submit_button("✅ Mark as Paid")
            if pay_submitted:
                try:
                    updated_orders = transition_bill_to_paid(
                        st.session_state.orders_df, selected_po
                    )
                except ValueError as exc:
                    _append_audit("MARK_PAID", selected_po, "REJECTED", str(exc))
                    st.error(str(exc))
                else:
                    update_ts = _now()
                    paid_amount = float(
                        updated_orders.loc[
                            updated_orders["po_id"] == selected_po, "paid_amount_pkr"
                        ].iloc[0]
                    )
                    st.session_state.orders_df = updated_orders
                    st.session_state.last_updated_at = update_ts
                    _append_audit(
                        "MARK_PAID",
                        selected_po,
                        "ACCEPTED",
                        f"Transitioned PO {selected_po} from Unpaid Bill to Paid; "
                        f"paid_amount_pkr={paid_amount:.2f}M; total Budget_Exposure unchanged.",
                        timestamp=update_ts,
                    )
                    st.rerun()
        else:
            st.info("No Unpaid Bills available to transition.")
            st.form_submit_button("Mark as Paid", disabled=True)

    st.divider()
    if st.button("🔄 Reset to Seed Data", width="stretch"):
        for filter_key in ("department_filter", "po_search", "po_status_filter"):
            st.session_state.pop(filter_key, None)
        _reset_state()
        st.rerun()

# ---------------------------------------------------------------------------
# Hero header
# ---------------------------------------------------------------------------
_render_hero(st.session_state.last_updated_at)

# ---------------------------------------------------------------------------
# Global Department filter + PO search/status controls
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="mf-section-title">🎛️ Department Scope & Purchase Order Filters</div>',
    unsafe_allow_html=True,
)
filter_col1, filter_col2, filter_col3 = st.columns([1.05, 1.55, 1.1])
with filter_col1:
    selected_account = st.selectbox(
        "Department / Account Filter (All, Finance, Medicine, Procurement)",
        ["All", *account_codes],
        index=0,
        key="department_filter",
    )
with filter_col2:
    po_search = st.text_input(
        "Search Purchase Orders",
        value="",
        placeholder="PO ID, item, vendor, invoice, status, account...",
        key="po_search",
    )
with filter_col3:
    selected_status = st.selectbox(
        "Purchase Order Bill Status",
        ["All Statuses", "Open Order", "Unpaid Bill", "Paid", "Cancelled"],
        index=0,
        key="po_status_filter",
    )

if selected_account == "All":
    finance_view = all_finance_df.copy()
    scope_label = "All Departments (Finance · Medicine · Procurement)"
else:
    finance_view = all_finance_df[
        all_finance_df["account_code"].astype(str) == selected_account
    ].copy()
    scope_label = f"{selected_account} — {account_heads.get(selected_account, '')}"

active_codes = set(finance_view["account_code"].astype(str))
orders_scoped = all_orders_df[
    all_orders_df["account_code"].astype(str).isin(active_codes)
].copy()
stock_scoped = all_stock_df[
    all_stock_df["account_code"].astype(str).isin(active_codes)
].copy()

summary_df = calculate_budget_summary(finance_view, orders_scoped)
stock_df = calculate_stock_risk(stock_scoped)
alerts = generate_management_summary(summary_df, stock_df)

st.markdown(
    '<div class="mf-filter-chips">'
    f'<span class="mf-chip active">Scope: {_esc(scope_label)}</span>'
    '<span class="mf-chip">💳 Finance</span>'
    '<span class="mf-chip">💊 Medicine</span>'
    '<span class="mf-chip">📦 Procurement</span>'
    '<span class="mf-chip">Units: Rs. Million</span>'
    "</div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Gradient KPI cards
# ---------------------------------------------------------------------------
total_budget = float(summary_df["revised_budget_pkr"].fillna(0.0).sum())
total_exposure = float(summary_df["Budget_Exposure"].sum())
total_uncommitted = float(summary_df["Uncommitted_Budget"].sum())
critical_stock_count = int((stock_df["Stock_Status"] == "Critical Low Stock").sum())
low_stock_count = int((stock_df["Stock_Status"] == "Low Stock").sum())
no_data_count = int((stock_df["Stock_Status"] == "No Consumption Data").sum())

_render_kpis(
    total_budget,
    total_exposure,
    total_uncommitted,
    critical_stock_count,
    low_stock_count,
    no_data_count,
)

# ---------------------------------------------------------------------------
# Color-coded alert banners driven by src/alerts.py
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="mf-section-title">🚨 Management Alerts & Action Queue</div>',
    unsafe_allow_html=True,
)
_render_alerts(alerts)

# ---------------------------------------------------------------------------
# Optional AI Executive Brief — advisory-only with deterministic fallback
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="mf-section-title">🤖 Optional AI Executive Brief — Advisory Only</div>',
    unsafe_allow_html=True,
)
with st.container(border=True):
    _render_ai_brief(summary_df, stock_df)

# ---------------------------------------------------------------------------
# Interactive Altair charts (horizontal exposure with 100% threshold + stacked)
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="mf-section-title">📈 Budget Exposure & Commitment Breakdown</div>',
    unsafe_allow_html=True,
)
chart_col1, chart_col2 = st.columns([1.05, 1.0])
with chart_col1:
    with st.container(border=True):
        st.markdown("**Horizontal Budget Exposure % — 100% Threshold**")
        exposure_chart = _altair_exposure_chart(summary_df) if alt is not None else None
        if exposure_chart is not None:
            st.altair_chart(exposure_chart, width="stretch")
        else:
            st.markdown(_fallback_exposure_html(summary_df), unsafe_allow_html=True)
        st.caption(
            "Dashed crimson line = 100% budget threshold. Exposures ≥ 100% are Red "
            "and require escalation. Accounts with missing/zero budget are Review "
            "(excluded from the bar chart). Values in PKR Millions (Rs. Million)."
        )
with chart_col2:
    with st.container(border=True):
        st.markdown("**Stacked Commitment Breakdown (Rs. Million)**")
        commitment_chart = _altair_commitment_chart(summary_df) if alt is not None else None
        if commitment_chart is not None:
            st.altair_chart(commitment_chart, width="stretch")
        elif not summary_df.empty:
            pivot = summary_df.set_index("head_of_account")[
                ["Paid", "Unpaid_Bills", "Open_Orders"]
            ].rename(
                columns={
                    "Paid": "Paid (Rs. M)",
                    "Unpaid_Bills": "Unpaid Bills (Rs. M)",
                    "Open_Orders": "Open Orders (Rs. M)",
                }
            )
            st.bar_chart(pivot, width="stretch")
        st.caption(
            "Non-duplicating commitment buckets in PKR Millions (Rs. Million): "
            "Paid + Unpaid Bills + Open Orders. Cancelled orders are excluded."
        )

# ---------------------------------------------------------------------------
# Styled Department Budget Summary table with colored status pills
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="mf-section-title">🏦 Department Budget Summary — PKR Millions (Rs. Million)</div>',
    unsafe_allow_html=True,
)
st.markdown(_budget_table_html(summary_df), unsafe_allow_html=True)

summary_export = summary_df.rename(
    columns={
        "account_code": "Account Code",
        "head_of_account": "Head of Account",
        "revised_budget_pkr": "Revised Budget (Rs. M)",
        "Paid": "Paid (Rs. M)",
        "Unpaid_Bills": "Unpaid Bills (Rs. M)",
        "Open_Orders": "Open Orders (Rs. M)",
        "Budget_Exposure": "Budget Exposure (Rs. M)",
        "Uncommitted_Budget": "Uncommitted Budget (Rs. M)",
        "Exposure_Pct": "Exposure %",
        "Status": "Status",
    }
)
stock_export = stock_df[
    [
        "item_id",
        "item_name",
        "account_code",
        "usable_stock_units",
        "avg_daily_consumption",
        "expiry_date",
        "priority_tier",
        "Stock_Days",
        "Stock_Status",
    ]
].rename(
    columns={
        "item_id": "Item ID",
        "item_name": "Item Name",
        "account_code": "Account Code",
        "usable_stock_units": "Usable Stock Units",
        "avg_daily_consumption": "Avg Daily Consumption",
        "expiry_date": "Expiry Date",
        "priority_tier": "Priority Tier",
        "Stock_Days": "Stock Days Remaining",
        "Stock_Status": "Stock Status",
    }
)
export_col1, export_col2 = st.columns(2)
with export_col1:
    st.download_button(
        "⬇️ Download Budget Summary (CSV)",
        data=summary_export.to_csv(index=False).encode("utf-8"),
        file_name="medifund_budget_summary_rs_millions.csv",
        mime="text/csv",
        key="download_budget_csv",
        width="stretch",
    )
with export_col2:
    st.download_button(
        "⬇️ Download Stock Runway (CSV)",
        data=stock_export.to_csv(index=False).encode("utf-8"),
        file_name="medifund_stock_runway.csv",
        mime="text/csv",
        key="download_stock_csv",
        width="stretch",
    )

# ---------------------------------------------------------------------------
# Medicine Stock Runway cards with progress bars
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="mf-section-title">💊 Medicine Stock Runway — Stock Days Remaining</div>',
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="mf-note">Progress bars show stock days remaining (full bar = 30+ days). '
    "Critical priority items at or below 5.0 days are flagged Critical Low Stock; "
    "zero/missing consumption is flagged No Consumption Data.</div>",
    unsafe_allow_html=True,
)
st.markdown(_stock_cards_html(stock_df), unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Purchase orders searchable ledger
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="mf-section-title">🧾 Purchase Orders — Searchable Ledger (Rs. Million)</div>',
    unsafe_allow_html=True,
)
filtered_orders = _filter_orders(
    orders_scoped, selected_account, po_search, selected_status
)
st.markdown(
    f'<div class="mf-note">Showing <strong>{len(filtered_orders)}</strong> of '
    f"<strong>{len(orders_scoped)}</strong> purchase orders in selected scope. "
    "Order values and paid amounts are in PKR Millions (Rs. Million).</div>",
    unsafe_allow_html=True,
)
st.markdown(_orders_table_html(filtered_orders), unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Decision & Validation Audit Log
# ---------------------------------------------------------------------------
audit_log = st.session_state.get("audit_log", [])
st.markdown(
    '<div class="mf-section-title">🗂️ Decision & Validation Audit Log</div>',
    unsafe_allow_html=True,
)
st.markdown(
    f'<div class="mf-note">Session audit trail — <strong>{len(audit_log)}</strong> '
    "event(s). Accepted actions and rejected validations are recorded with action type, "
    "reference ID, timestamp, status, and notes. "
    f"<strong>Last Successful Update:</strong> {_esc(st.session_state.last_updated_at)}.</div>",
    unsafe_allow_html=True,
)
st.markdown(_audit_table_html(audit_log), unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.markdown(
    '<div class="mf-footer">MEDIFUND AI · Strict 3-department scope: Finance, '
    "Medicine, Procurement · Deterministic decision support in all core controls · "
    "Optional AI executive brief is advisory-only with rule-based offline fallback "
    "and zero mutation authority · Human approval required for all procurement, "
    "budget, and payment actions · All monetary values in PKR Millions "
    "(Rs. Million).</div>",
    unsafe_allow_html=True,
)
