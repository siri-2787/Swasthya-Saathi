"""Shared SaaS healthcare CSS theme, offline typography, badges, and layout tokens."""

from __future__ import annotations

import streamlit as st


def inject_theme() -> None:
    st.markdown(
        """
        <style>
        html, body, [class*="css"] {
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, 'Noto Sans Devanagari', 'Noto Sans Telugu', sans-serif;
        }
        .stApp {
            background-color: #F4FAF8;
            color: #0F172A;
        }
        .block-container {
            padding-top: 1.25rem;
            padding-bottom: 2.5rem;
            max-width: 1280px;
        }
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid #D8EAE4;
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 1.1rem;
        }
        section[data-testid="stSidebar"] button[kind="primary"] {
            background-color: #0F766E !important;
            border-color: #0F766E !important;
            color: #FFFFFF !important;
            box-shadow: 0 2px 6px rgba(15, 118, 110, 0.18);
        }
        section[data-testid="stSidebar"] button[kind="secondary"] {
            background-color: #F8FCFA !important;
            border-color: #DDECE6 !important;
            color: #1E293B !important;
            text-align: left !important;
        }
        section[data-testid="stSidebar"] button[kind="secondary"]:hover {
            border-color: #0F766E !important;
            color: #0F766E !important;
            background-color: #EDF8F5 !important;
        }
        h1, h2, h3, h4 {
            color: #0F172A;
            letter-spacing: -0.015em;
        }
        .ss-brand-box {
            display: flex;
            align-items: center;
            gap: 0.7rem;
            padding: 0.2rem 0 0.55rem 0;
        }
        .ss-brand-icon {
            width: 38px;
            height: 38px;
            border-radius: 10px;
            background: #0F766E;
            color: #FFFFFF;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            box-shadow: 0 2px 4px rgba(15, 118, 110, 0.22);
        }
        .ss-brand-title {
            font-size: 1.1rem;
            font-weight: 700;
            color: #0F172A;
            line-height: 1.18;
        }
        .ss-brand-sub {
            font-size: 0.75rem;
            color: #475569;
            line-height: 1.25;
        }
        .ss-offline-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.42rem;
            background: #ECFDF5;
            color: #15803D;
            border: 1px solid #BBF7D0;
            border-radius: 999px;
            padding: 0.26rem 0.7rem;
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.02em;
            margin-bottom: 0.7rem;
        }
        .ss-dot-green {
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: #16A34A;
            display: inline-block;
        }
        .ss-topbar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.5rem;
            background: #FFFFFF;
            border: 1px solid #D8EAE4;
            border-radius: 10px;
            padding: 0.48rem 1rem;
            margin-bottom: 0.75rem;
            font-size: 0.8rem;
            color: #334155;
        }
        .ss-page-header {
            background: #FFFFFF;
            border: 1px solid #D8EAE4;
            border-left: 5px solid #0F766E;
            border-radius: 12px;
            padding: 1.05rem 1.3rem;
            margin-bottom: 0.95rem;
            box-shadow: 0 1px 3px rgba(15, 118, 110, 0.04);
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.75rem;
        }
        .ss-page-title {
            font-size: 1.32rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0;
        }
        .ss-page-sub {
            font-size: 0.87rem;
            color: #475569;
            margin: 0.2rem 0 0 0;
        }
        .ss-kpi-card {
            background: #FFFFFF;
            border: 1px solid #D8EAE4;
            border-radius: 12px;
            padding: 0.9rem 1.05rem;
            box-shadow: 0 1px 2px rgba(15, 118, 110, 0.04);
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
            margin-bottom: 0.75rem;
        }
        .ss-kpi-card:hover {
            border-color: #0F766E;
            box-shadow: 0 3px 8px rgba(15, 118, 110, 0.08);
        }
        .ss-kpi-label {
            font-size: 0.73rem;
            font-weight: 700;
            color: #64748B;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }
        .ss-kpi-value {
            font-size: 1.5rem;
            font-weight: 700;
            color: #0F766E;
            margin-top: 0.2rem;
            line-height: 1.15;
        }
        .ss-kpi-foot {
            font-size: 0.75rem;
            color: #64748B;
            margin-top: 0.25rem;
        }
        .ss-card {
            background: #FFFFFF;
            border: 1px solid #D8EAE4;
            border-radius: 12px;
            padding: 1rem 1.18rem;
            margin-bottom: 0.85rem;
            box-shadow: 0 1px 2px rgba(15, 118, 110, 0.04);
        }
        .ss-card-title {
            font-size: 0.98rem;
            font-weight: 700;
            color: #0F172A;
            margin: 0 0 0.4rem 0;
        }
        .ss-safety-banner {
            background: #FEF2F2;
            border: 1px solid #FECACA;
            border-left: 5px solid #DC2626;
            border-radius: 12px;
            padding: 1rem 1.2rem;
            margin-bottom: 0.85rem;
        }
        .ss-emergency-panel {
            background: #FEF2F2;
            border: 2px solid #DC2626;
            border-left: 8px solid #B91C1C;
            border-radius: 12px;
            padding: 1.1rem 1.25rem;
            color: #7F1D1D;
            margin: 0.6rem 0;
            box-shadow: 0 2px 6px rgba(220, 38, 38, 0.08);
        }
        .ss-emergency-title {
            font-size: 1.12rem;
            font-weight: 800;
            color: #B91C1C;
            letter-spacing: 0.02em;
            margin-bottom: 0.45rem;
        }
        .ss-refusal-panel {
            background: #FFFBEB;
            border: 1px solid #FDE68A;
            border-left: 5px solid #D97706;
            border-radius: 12px;
            padding: 1rem 1.2rem;
            color: #78350F;
            margin: 0.6rem 0;
        }
        .ss-answer-panel {
            background: #FFFFFF;
            border: 1px solid #D8EAE4;
            border-left: 5px solid #0F766E;
            border-radius: 12px;
            padding: 1rem 1.2rem;
            color: #0F172A;
            margin: 0.5rem 0;
            box-shadow: 0 1px 2px rgba(15, 118, 110, 0.04);
        }
        .ss-user-bubble {
            background: #E6F4F1;
            border: 1px solid #BAE0D8;
            border-radius: 12px 12px 4px 12px;
            padding: 0.78rem 1.05rem;
            color: #0F172A;
            margin: 0.45rem 0;
        }
        .ss-meta-line {
            font-size: 0.78rem;
            color: #64748B;
            margin-top: 0.4rem;
        }
        .ss-badge {
            display: inline-block;
            padding: 0.18rem 0.55rem;
            border-radius: 999px;
            font-size: 0.71rem;
            font-weight: 700;
            letter-spacing: 0.02em;
            margin-right: 0.35rem;
        }
        .ss-badge-p1 { background: #FEE2E2; color: #B91C1C; border: 1px solid #FCA5A5; }
        .ss-badge-p2 { background: #FEF3C7; color: #B45309; border: 1px solid #FCD34D; }
        .ss-badge-p3 { background: #E0F2FE; color: #0369A1; border: 1px solid #BAE6FD; }
        .ss-badge-done { background: #DCFCE7; color: #15803D; border: 1px solid #BBF7D0; }
        .ss-badge-teal { background: #CCFBF1; color: #0F766E; border: 1px solid #99F6E4; }
        .ss-badge-muted { background: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; }
        .ss-notice {
            background: #ECFDF5;
            border: 1px solid #BBF7D0;
            border-radius: 10px;
            padding: 0.65rem 0.95rem;
            font-size: 0.82rem;
            color: #14532D;
            margin-bottom: 0.85rem;
        }
        .ss-missing {
            color: #94A3B8;
            font-style: italic;
            font-size: 0.86rem;
        }
        div.stButton > button {
            border-radius: 9px;
            min-height: 2.5rem;
            font-weight: 600;
            font-size: 0.85rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def priority_badge_html(priority: int) -> str:
    if priority == 1:
        return '<span class="ss-badge ss-badge-p1">HIGH PRIORITY · P1</span>'
    if priority == 2:
        return '<span class="ss-badge ss-badge-p2">DUE / OVERDUE · P2</span>'
    return '<span class="ss-badge ss-badge-p3">UPCOMING · P3</span>'


def status_badge_html(status: str) -> str:
    s = str(status).lower()
    if s == "overdue":
        return '<span class="ss-badge ss-badge-p1">OVERDUE</span>'
    if s == "due_today":
        return '<span class="ss-badge ss-badge-p2">DUE TODAY</span>'
    return '<span class="ss-badge ss-badge-p3">DUE THIS WEEK</span>'
