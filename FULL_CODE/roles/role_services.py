"""Role-scoped backend data access and patient-friendly simplification."""

from __future__ import annotations

import re

import pandas as pd

from auth.permissions import AccessDeniedError, Role, UserContext
from backend.api import SwasthyaSaathiAPI


def _asha_assigned_villages(api: SwasthyaSaathiAPI, asha_id: str) -> set[str]:
    vils = api.storage.get_villages_for_asha(asha_id)
    if vils:
        return vils
    ashas = api.reg_data.ashas
    match = ashas[ashas["asha_id"] == asha_id]
    if len(match):
        return {v.strip() for v in str(match.iloc[0]["villages"]).split(";") if v.strip()}
    return set()


def get_permitted_households(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    requested_household_id: str | None = None,
) -> pd.DataFrame:
    """Return only households the UserContext is authorized to view."""
    hh = api.reg_data.households
    if ctx.role == Role.PATIENT:
        if not ctx.household_id:
            raise AccessDeniedError("Patient context has no assigned household_id.")
        if requested_household_id and requested_household_id != ctx.household_id:
            raise AccessDeniedError(
                f"Patient {ctx.account_id} is not permitted to access household {requested_household_id}."
            )
        return hh[hh["household_id"] == ctx.household_id].copy()

    if ctx.role == Role.ASHA:
        if not ctx.asha_id:
            raise AccessDeniedError("ASHA context has no assigned asha_id.")
        assigned_vils = _asha_assigned_villages(api, ctx.asha_id)
        scoped = hh[hh["village"].isin(assigned_vils)].copy()
        if requested_household_id:
            if requested_household_id not in set(scoped["household_id"]):
                raise AccessDeniedError(
                    f"ASHA {ctx.asha_id} is not permitted to access unassigned household {requested_household_id}."
                )
            scoped = scoped[scoped["household_id"] == requested_household_id]
        return scoped

    raise AccessDeniedError("Admin role uses aggregate operational views, not individual household records.")


def get_permitted_members(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    requested_household_id: str | None = None,
) -> pd.DataFrame:
    """Return only member rows the UserContext is authorized to view."""
    reg = api.reg_data.register
    if ctx.role == Role.PATIENT:
        if not ctx.household_id:
            raise AccessDeniedError("Patient context has no assigned household_id.")
        if requested_household_id and requested_household_id != ctx.household_id:
            raise AccessDeniedError(
                f"Patient {ctx.account_id} cannot view members of household {requested_household_id}."
            )
        return reg[reg["household_id"] == ctx.household_id].copy()

    if ctx.role == Role.ASHA:
        if not ctx.asha_id:
            raise AccessDeniedError("ASHA context has no assigned asha_id.")
        assigned_vils = _asha_assigned_villages(api, ctx.asha_id)
        scoped = reg[reg["village"].isin(assigned_vils)].copy()
        if requested_household_id:
            if requested_household_id not in set(scoped["household_id"]):
                raise AccessDeniedError(
                    f"ASHA {ctx.asha_id} cannot view members of unassigned household {requested_household_id}."
                )
            scoped = scoped[scoped["household_id"] == requested_household_id]
        return scoped

    raise AccessDeniedError("Admin role uses aggregate statistics rather than individual patient records.")


def get_permitted_visits(api: SwasthyaSaathiAPI, ctx: UserContext) -> pd.DataFrame:
    """Return only visit rows permitted for the role (including ASHA-scheduled custom visits)."""
    if ctx.role == Role.ASHA:
        if not ctx.asha_id:
            raise AccessDeniedError("ASHA context has no assigned asha_id.")
        assigned_vils = _asha_assigned_villages(api, ctx.asha_id)
        base_df = api.visit_df[api.visit_df["village"].isin(assigned_vils)].copy()
        custom = api.storage.get_custom_scheduled_visits(villages=assigned_vils)
        if custom:
            cdf = pd.DataFrame(custom)
            cdf["high_risk"] = cdf["priority"] == 1
            cdf = cdf[list(base_df.columns)]
            base_df = pd.concat([base_df, cdf], ignore_index=True).drop_duplicates(subset=["member_id", "due_item"])
            base_df = base_df.sort_values(by=["priority", "due_date", "member_id"]).reset_index(drop=True)
        return base_df

    if ctx.role == Role.ADMIN:
        # Admin receives de-identified visit rows (no member_name) for aggregate reporting
        return api.visit_df.drop(columns=["member_name"], errors="ignore").copy()

    raise AccessDeniedError("Patient role is not permitted to access the ASHA daily visit planner.")


def get_admin_summary(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    village_filter: str | None = None,
    asha_filter: str | None = None,
) -> dict:
    """Compute aggregated community-level statistics for ADMIN role only."""
    if ctx.role != Role.ADMIN:
        raise AccessDeniedError("Only ADMIN role can access block-level administrative summaries.")

    reg = api.reg_data.register.copy()
    hh = api.reg_data.households.copy()
    ashas = api.reg_data.ashas.copy()
    vdf = api.visit_df.copy()

    if village_filter and village_filter != "All Villages":
        reg = reg[reg["village"] == village_filter]
        hh = hh[hh["village"] == village_filter]
        vdf = vdf[vdf["village"] == village_filter]
    if asha_filter and asha_filter != "All ASHAs":
        live_vils = _asha_assigned_villages(api, asha_filter)
        reg = reg[reg["village"].isin(live_vils)]
        hh = hh[hh["village"].isin(live_vils)]
        vdf = vdf[vdf["village"].isin(live_vils)]

    completed_keys = api.storage.get_completed_keys()
    vdf["completed"] = [(r["member_id"], r["due_item"]) in completed_keys for _, r in vdf.iterrows()]
    total_visits = len(vdf)
    completed_visits = int(vdf["completed"].sum()) if total_visits else 0
    pending_visits = total_visits - completed_visits

    # Village-wise breakdown
    village_rows = []
    for vil in sorted(hh["village"].unique().tolist()):
        v_hh = hh[hh["village"] == vil]
        v_reg = reg[reg["village"] == vil]
        v_vis = vdf[vdf["village"] == vil]
        v_done = int(v_vis["completed"].sum()) if len(v_vis) else 0
        village_rows.append(
            {
                "Village": vil,
                "Households": int(len(v_hh)),
                "Members": int(len(v_reg)),
                "Total Visits Due": int(len(v_vis)),
                "P1 High Priority": int((v_vis["priority"] == 1).sum()) if len(v_vis) else 0,
                "Completed": v_done,
                "Pending": int(len(v_vis)) - v_done,
            }
        )

    # ASHA-wise breakdown (reflecting live SQLite village assignments)
    asha_rows = []
    for _, a in ashas.iterrows():
        aid = a["asha_id"]
        if asha_filter and asha_filter != "All ASHAs" and aid != asha_filter:
            continue
        assigned_vils = sorted(_asha_assigned_villages(api, aid))
        if village_filter and village_filter != "All Villages":
            effective_vils = [v for v in assigned_vils if v == village_filter]
        else:
            effective_vils = assigned_vils
        a_hh = hh[hh["village"].isin(effective_vils)]
        a_reg = reg[reg["village"].isin(effective_vils)]
        a_vis = vdf[vdf["village"].isin(effective_vils)]
        a_done = int(a_vis["completed"].sum()) if len(a_vis) else 0
        asha_rows.append(
            {
                "ASHA ID": aid,
                "ASHA Name": a["asha_name"],
                "Villages": ", ".join(assigned_vils) if assigned_vils else "Unassigned",
                "Households": int(len(a_hh)),
                "Members": int(len(a_reg)),
                "Visits Due": int(len(a_vis)),
                "P1": int((a_vis["priority"] == 1).sum()) if len(a_vis) else 0,
                "Completed": a_done,
                "Pending": int(len(a_vis)) - a_done,
            }
        )

    # Incomplete / missing data indicators (aggregate counts only)
    htn_missing_bp_dt = int(((reg["ncd_condition"].str.contains("HTN", na=False)) & (reg["last_bp_check_date"] == "")).sum())
    zero_bp_readings = int((reg["last_bp_reading"] == "0/0").sum())
    preg_missing_hb = int(((reg["pregnant"] == "Y") & (reg["last_hb_gdl"] == "")).sum())
    preg_missing_bp = int(((reg["pregnant"] == "Y") & (reg["last_anc_bp"] == "")).sum())

    # Query / escalation activity summary from SQLite
    recent_q = api.storage.get_recent_queries(limit=200)
    total_q = len(recent_q)
    esc_q = sum(1 for q in recent_q if q["escalate"])
    ref_q = sum(1 for q in recent_q if q["refused"])

    return {
        "total_households": int(len(hh)),
        "total_members": int(len(reg)),
        "total_ashas": int(len(ashas)),
        "total_visits": total_visits,
        "completed_visits": completed_visits,
        "pending_visits": pending_visits,
        "p1_count": int((vdf["priority"] == 1).sum()) if total_visits else 0,
        "p2_count": int((vdf["priority"] == 2).sum()) if total_visits else 0,
        "p3_count": int((vdf["priority"] == 3).sum()) if total_visits else 0,
        "village_summary": pd.DataFrame(village_rows),
        "asha_summary": pd.DataFrame(asha_rows),
        "data_quality": {
            "htn_missing_bp_check_date": htn_missing_bp_dt,
            "zero_bp_placeholder_readings": zero_bp_readings,
            "pregnant_missing_hb": preg_missing_hb,
            "pregnant_missing_anc_bp": preg_missing_bp,
        },
        "query_activity": {
            "total_queries": total_q,
            "emergency_escalations": esc_q,
            "out_of_scope_refusals": ref_q,
            "answered_queries": total_q - esc_q - ref_q,
        },
    }


def simplify_answer_for_patient(answer_text: str, escalate: bool, refused: bool) -> str:
    """Format grounded protocol output in simpler, family-friendly language without altering numbers/citations."""
    if escalate:
        return (
            f"{answer_text}\n\n"
            "Please contact your ASHA worker, ANM, or go to the nearest government hospital immediately (call 108 or 102)."
        )
    if refused:
        return (
            "This question needs advice from a qualified doctor or ANM. "
            "Please visit your nearest PHC / Ayushman Arogya Mandir or speak with your ASHA worker (SCP-1.2)."
        )
    # Strip markdown table pipes into cleaner readable phrasing for patients
    cleaned = re.sub(r"\s*\|\s*", ", ", answer_text)
    return (
        f"{cleaned}\n\n"
        "For personal check-ups or if symptoms worsen, please contact your ASHA worker, ANM, or PHC doctor."
    )


def get_village_workforce_analysis(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    max_pending_per_asha: int = 45,
    max_weighted_load_per_asha: float = 60.0,
    max_households_per_asha: int = 100,
    village_filter: str | None = None,
    asha_filter: str | None = None,
    priority_filter: int | None = None,
) -> pd.DataFrame:
    """Compute transparent village-wise workload and ASHA allocation recommendations (ADMIN only)."""
    if ctx.role != Role.ADMIN:
        raise AccessDeniedError("Only ADMIN role can access village workforce planning.")

    import math

    reg = api.reg_data.register
    hh = api.reg_data.households
    vdf = api.visit_df.copy()
    completed_keys = api.storage.get_completed_keys()
    vdf["completed"] = [(r["member_id"], r["due_item"]) in completed_keys for _, r in vdf.iterrows()]

    if priority_filter in (1, 2, 3):
        vdf = vdf[vdf["priority"] == priority_filter]

    assignments = api.storage.get_village_assignments()
    vil_to_ashas: dict[str, list[str]] = {}
    for row in assignments:
        vil_to_ashas.setdefault(row["village"], []).append(row["asha_id"])

    all_villages = sorted(hh["village"].unique().tolist())
    if village_filter and village_filter != "All Villages":
        all_villages = [v for v in all_villages if v == village_filter]

    out_rows = []
    for vil in all_villages:
        assigned = sorted(vil_to_ashas.get(vil, []))
        if asha_filter and asha_filter != "All ASHAs" and asha_filter not in assigned:
            continue

        v_hh = hh[hh["village"] == vil]
        v_reg = reg[reg["village"] == vil]
        v_vis = vdf[vdf["village"] == vil]
        v_pend = v_vis[~v_vis["completed"]]

        n_hh = int(len(v_hh))
        n_mem = int(len(v_reg))
        n_ashas = len(assigned)
        n_done = int(v_vis["completed"].sum()) if len(v_vis) else 0
        n_pend = int(len(v_pend))
        p1_pend = int((v_pend["priority"] == 1).sum()) if n_pend else 0
        p2_pend = int((v_pend["priority"] == 2).sum()) if n_pend else 0
        p3_pend = int((v_pend["priority"] == 3).sum()) if n_pend else 0

        # Transparent weighted workload: P1=2.0, P2=1.0, P3=0.5
        weighted_load = round(2.0 * p1_pend + 1.0 * p2_pend + 0.5 * p3_pend, 1)
        workload_per_asha = round(n_pend / n_ashas, 1) if n_ashas > 0 else float(n_pend)

        # Required ASHAs = max across pending visits, weighted load, and household capacity
        req_by_pend = math.ceil(n_pend / max(1, max_pending_per_asha))
        req_by_weight = math.ceil(weighted_load / max(1.0, max_weighted_load_per_asha))
        req_by_hh = math.ceil(n_hh / max(1, max_households_per_asha))
        req_total = max(1 if (n_hh > 0 or n_pend > 0) else 0, req_by_pend, req_by_weight, req_by_hh)
        rec_add = max(0, req_total - n_ashas)

        reasons = []
        if n_ashas == 0 and (n_hh > 0 or n_pend > 0):
            reasons.append("No ASHA worker currently assigned")
        if n_pend > n_ashas * max_pending_per_asha:
            reasons.append(f"Pending visits ({n_pend}) exceed capacity ({n_ashas} × {max_pending_per_asha})")
        if weighted_load > n_ashas * max_weighted_load_per_asha:
            reasons.append(f"Weighted priority load ({weighted_load}) exceeds capacity ({n_ashas} × {max_weighted_load_per_asha})")
        if n_hh > n_ashas * max_households_per_asha:
            reasons.append(f"Households ({n_hh}) exceed coverage norm ({n_ashas} × {max_households_per_asha})")

        if rec_add > 0:
            status = "Understaffed"
            recommendation = f"Consider assigning {rec_add} additional worker(s)"
            reason_str = "; ".join(reasons) if reasons else "Workload exceeds configured worker capacity."
        else:
            status = "Balanced"
            recommendation = "Adequate capacity"
            reason_str = "Pending workload and households are within configured per-ASHA capacity."

        out_rows.append(
            {
                "Village": vil,
                "Households": n_hh,
                "Members": n_mem,
                "Assigned ASHAs": n_ashas,
                "ASHA IDs": ", ".join(assigned) if assigned else "None",
                "Pending Visits": n_pend,
                "Completed Visits": n_done,
                "P1 Pending": p1_pend,
                "P2 Pending": p2_pend,
                "P3 Pending": p3_pend,
                "Weighted Load": weighted_load,
                "Workload / ASHA": workload_per_asha,
                "Status": status,
                "Recommended Additional Workers": rec_add,
                "Recommendation": recommendation,
                "Reason": reason_str,
            }
        )

    return pd.DataFrame(out_rows)


def admin_assign_worker(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    asha_id: str,
    target_village: str,
    reassign_from_existing: bool = False,
    notes: str = "",
) -> tuple[bool, str]:
    """Assign or reassign an ASHA worker to a village (ADMIN only, persisted in SQLite)."""
    if ctx.role != Role.ADMIN:
        raise AccessDeniedError("Only ADMIN role can modify village ASHA worker assignments.")
    valid_ashas = set(api.reg_data.ashas["asha_id"].tolist())
    valid_villages = set(api.reg_data.households["village"].unique().tolist())
    if asha_id not in valid_ashas:
        return False, f"Invalid ASHA ID: {asha_id}"
    if target_village not in valid_villages:
        return False, f"Invalid village name: {target_village}"
    return api.storage.assign_asha_to_village(
        asha_id=asha_id,
        target_village=target_village,
        reassign_from_existing=reassign_from_existing,
        notes=notes,
    )


# ---- Patient Issue Reporting & ASHA/Admin Issue Management ------------------

ISSUE_CATEGORIES: tuple[str, ...] = (
    "Request an ASHA Worker Visit",
    "Incorrect or Incomplete Healthcare Information",
    "Unable to Understand the Assistant Response",
    "Household or Personal Information Correction",
    "Emergency or Urgent Assistance",
    "Other Concern",
)


def submit_patient_issue(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    category: str,
    description: str,
    contact_preference: str = "",
) -> dict:
    """Create a patient issue and route it to the assigned village ASHA or Admin fallback."""
    if ctx.role != Role.PATIENT:
        raise AccessDeniedError("Only PATIENT role can submit patient issues via this endpoint.")
    if not ctx.household_id:
        raise AccessDeniedError("Patient context has no assigned household_id.")
    if category not in ISSUE_CATEGORIES:
        raise ValueError(f"Invalid issue category: {category}")
    if not description or not description.strip():
        raise ValueError("Issue description cannot be empty.")

    hh = get_permitted_households(api, ctx)
    if len(hh) == 0:
        raise AccessDeniedError(f"Authorized household {ctx.household_id} not found.")
    village = str(hh.iloc[0]["village"]).strip()

    assigned_ashas = api.storage.get_ashas_for_village(village)
    assigned_asha_id = assigned_ashas[0] if assigned_ashas else None
    is_urgent = category == "Emergency or Urgent Assistance"

    return api.storage.create_patient_issue(
        patient_account_id=ctx.account_id,
        household_id=ctx.household_id,
        village=village,
        category=category,
        description=description,
        contact_preference=contact_preference,
        is_urgent=is_urgent,
        assigned_asha_id=assigned_asha_id,
    )


def get_patient_issues(api: SwasthyaSaathiAPI, ctx: UserContext) -> list[dict]:
    """Return ONLY issues belonging to the authenticated patient's household."""
    if ctx.role != Role.PATIENT or not ctx.household_id:
        raise AccessDeniedError("Only an authorized PATIENT can view their own household issues.")
    return api.storage.get_issues_for_household(ctx.household_id)


def get_asha_issues(api: SwasthyaSaathiAPI, ctx: UserContext) -> list[dict]:
    """Return ONLY issues routed to the ASHA's assigned villages or worker ID."""
    if ctx.role != Role.ASHA or not ctx.asha_id:
        raise AccessDeniedError("Only an authorized ASHA worker can view assigned patient issues.")
    assigned_vils = _asha_assigned_villages(api, ctx.asha_id)
    return api.storage.get_issues_for_villages(assigned_vils, asha_id=ctx.asha_id)


def _assert_asha_owns_issue(api: SwasthyaSaathiAPI, ctx: UserContext, issue_id: str) -> dict:
    if ctx.role != Role.ASHA or not ctx.asha_id:
        raise AccessDeniedError("Only ASHA role can perform this issue action.")
    iss = api.storage.get_issue_by_id(issue_id)
    if not iss:
        raise ValueError(f"Issue {issue_id} not found.")
    assigned_vils = _asha_assigned_villages(api, ctx.asha_id)
    if iss["village"] not in assigned_vils and iss["assigned_asha_id"] != ctx.asha_id:
        raise AccessDeniedError(
            f"ASHA {ctx.asha_id} is not authorized to manage issue {issue_id} in village {iss['village']}."
        )
    return iss


def asha_update_issue(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    issue_id: str,
    new_status: str | None = None,
    note_text: str = "",
    note_type: str = "action_note",
    forward_to_admin: bool = False,
    rejection_reason: str = "",
) -> tuple[bool, str]:
    """Acknowledge, update status, add action note/correction, or forward an assigned issue."""
    iss = _assert_asha_owns_issue(api, ctx, issue_id)
    if note_text.strip():
        api.storage.add_issue_note(
            issue_id=issue_id,
            author_id=ctx.asha_id or ctx.account_id,
            author_role=ctx.role.value,
            note_type=note_type,
            note_text=note_text,
        )
    target_status = new_status or iss["status"]
    return api.storage.update_issue_status(
        issue_id=issue_id,
        new_status=target_status,
        changed_by=ctx.asha_id or ctx.account_id,
        note=note_text or ("Forwarded to Admin" if forward_to_admin else f"Status changed to {target_status}"),
        rejection_reason=rejection_reason,
        forward_to_admin=forward_to_admin,
    )


def asha_schedule_visit_from_issue(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    issue_id: str,
    member_id: str,
    due_item: str,
    priority: int,
    due_date: str,
    reason: str,
) -> tuple[bool, str]:
    """Schedule a visit in the ASHA's Daily Visit Planner directly from a patient visit request."""
    iss = _assert_asha_owns_issue(api, ctx, issue_id)
    from datetime import date as _date

    clean_due = str(due_date or "").strip()
    try:
        _date.fromisoformat(clean_due)
    except ValueError:
        return False, "Please enter a valid Due Date in YYYY-MM-DD format."
    if not str(due_item or "").strip() or not str(reason or "").strip():
        return False, "Visit Item and Reason cannot be empty."

    members = get_permitted_members(api, ctx, requested_household_id=iss["household_id"])
    m_match = members[members["member_id"] == member_id]
    if len(m_match) == 0:
        raise AccessDeniedError(f"Member {member_id} not found in authorized household {iss['household_id']}.")
    m_row = m_match.iloc[0]
    ok, msg = api.storage.schedule_custom_visit(
        member_id=member_id,
        household_id=iss["household_id"],
        member_name=str(m_row["name"]),
        village=str(m_row["village"]),
        asha_id=ctx.asha_id or "",
        due_item=due_item.strip(),
        priority=int(priority),
        due_date=clean_due,
        reason=reason.strip(),
        source_issue_id=issue_id,
    )
    if ok:
        api.storage.add_issue_note(
            issue_id=issue_id,
            author_id=ctx.asha_id or ctx.account_id,
            author_role=ctx.role.value,
            note_type="visit_scheduled",
            note_text=f"Scheduled {due_item} for {m_row['name']} ({member_id}) on {due_date} (Priority P{priority}).",
        )
        api.storage.update_issue_status(
            issue_id=issue_id,
            new_status="In Progress",
            changed_by=ctx.asha_id or ctx.account_id,
            note=f"Visit scheduled: {due_item} on {due_date}",
        )
    return ok, msg


def get_admin_issues(api: SwasthyaSaathiAPI, ctx: UserContext) -> list[dict]:
    if ctx.role != Role.ADMIN:
        raise AccessDeniedError("Only ADMIN role can view all block issues.")
    return api.storage.get_all_issues_admin()


# ---- ASHA Protocol Submission & Admin Protocol Approval Workflow ------------

PROTOCOL_CATEGORIES: tuple[str, ...] = (
    "ANC", "IMM", "HBNC", "NUT", "NCD", "CHD", "Community Guidance", "Other"
)


def asha_submit_protocol(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    title: str,
    category: str,
    content: str,
    source_reference: str,
    submission_reason: str,
    village_context: str = "",
    target_protocol_id: str = "",
    attachment_name: str = "",
    attachment_text: str = "",
) -> dict:
    """Submit a new protocol or update for Admin review (NEVER publishes directly)."""
    if ctx.role != Role.ASHA or not ctx.asha_id:
        raise AccessDeniedError("Only ASHA workers can submit protocol proposals.")
    for label, val in (
        ("title", title),
        ("category", category),
        ("content", content),
        ("source_reference", source_reference),
        ("submission_reason", submission_reason),
    ):
        if not str(val or "").strip():
            raise ValueError(f"Protocol submission field '{label}' is required.")

    return api.storage.create_protocol_submission(
        title=title,
        category=category,
        content=content,
        source_reference=source_reference,
        submission_reason=submission_reason,
        submitted_by=ctx.asha_id,
        village_context=village_context,
        target_protocol_id=target_protocol_id,
        attachment_name=attachment_name,
        attachment_text=attachment_text,
        needs_clinical_verification=True,
    )


def admin_review_protocol(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    submission_id: str,
    decision: str,
    comments: str = "",
) -> tuple[bool, str, str | None]:
    """Admin reviews a protocol submission; Approved entries immediately update the live RAG index."""
    if ctx.role != Role.ADMIN:
        raise AccessDeniedError("Only ADMIN role can approve, reject, or request revisions for protocols.")
    ok, msg, pid = api.storage.review_protocol_submission(
        submission_id=submission_id,
        decision=decision,
        reviewer_id=ctx.account_id,
        comments=comments,
    )
    if ok and decision == "Approved":
        api.refresh_protocol_index()
    return ok, msg, pid


def admin_rollback_protocol(
    api: SwasthyaSaathiAPI,
    ctx: UserContext,
    protocol_id: str,
    target_version: int,
    reason: str = "",
) -> tuple[bool, str]:
    """Roll back an active custom protocol to a prior approved version and rebuild index."""
    if ctx.role != Role.ADMIN:
        raise AccessDeniedError("Only ADMIN role can roll back approved protocols.")
    ok, msg = api.storage.rollback_approved_protocol(
        protocol_id=protocol_id,
        target_version=target_version,
        reviewer_id=ctx.account_id,
        reason=reason,
    )
    if ok:
        api.refresh_protocol_index()
    return ok, msg

