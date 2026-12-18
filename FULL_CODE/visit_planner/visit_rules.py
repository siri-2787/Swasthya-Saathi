"""VIS protocol rules for Daily Visit List generation (09_VIS_daily_visit_list_rules.md)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Mapping

from config import REFERENCE_DATE
from .register_loader import (
    parse_bp,
    parse_date,
    parse_date_list,
    parse_dated_codes,
    parse_float,
    parse_int_set,
)

# VIS-1.3 Counting conventions [block rule]
UPCOMING_HORIZON_DAYS = 6
GRACE_DAYS = 28
FOLLOWUP_INTERVAL_DAYS = 30
TD2_GAP_DAYS = 28
VACCINE_LIST_AGE_TO_DAYS = 2554
HBNC_AGE_TO_DAYS = 42
MUAC_AGE_FROM_DAYS = 184
MUAC_AGE_TO_DAYS = 1824

# VIS-5.1 High-risk thresholds
PREGNANCY_HB_BELOW_GDL = 7.0
SYSTOLIC_AT_OR_ABOVE = 140
DIASTOLIC_AT_OR_ABOVE = 90
MUAC_BELOW_CM = 11.5

# VIS-2.1 ANC windows (days since LMP)
ANC_WINDOWS: dict[int, tuple[int, int]] = {
    1: (0, 84),
    2: (98, 182),
    3: (196, 238),
    4: (252, 280),
}

# VIS-3.1 Vaccine due rules: (code, due_from_days, not_after_days_or_None, prev_dose_or_None, min_gap_days_or_None)
VACCINE_RULES: tuple[tuple[str, int, int | None, str | None, int | None], ...] = (
    ("BCG", 0, 365, None, None),
    ("HepB-0", 0, 0, None, None),
    ("OPV-0", 0, 15, None, None),
    ("OPV-1", 42, 1825, None, None),
    ("OPV-2", 70, 1825, "OPV-1", 28),
    ("OPV-3", 98, 1825, "OPV-2", 28),
    ("Penta-1", 42, 365, None, None),
    ("Penta-2", 70, 365, "Penta-1", 28),
    ("Penta-3", 98, 365, "Penta-2", 28),
    ("RVV-1", 42, 365, None, None),
    ("RVV-2", 70, 365, "RVV-1", 28),
    ("RVV-3", 98, 365, "RVV-2", 28),
    ("fIPV-1", 42, 365, None, None),
    ("fIPV-2", 98, 365, "fIPV-1", 56),
    ("fIPV-3", 276, 729, "fIPV-2", 56),
    ("PCV-1", 42, 365, None, None),
    ("PCV-2", 98, 729, "PCV-1", 60),
    ("PCV-B", 276, 729, "PCV-2", 60),
    ("MR-1", 276, 1825, None, None),
    ("MR-2", 490, 1825, "MR-1", 28),
    ("OPV-B", 490, 1825, "OPV-3", 180),
    ("DPT-B1", 490, 2554, "Penta-3", 180),
    ("DPT-B2", 1827, 2554, "DPT-B1", None),
)

HBNC_DAYS_INSTITUTION = (3, 7, 14, 21, 28, 42)
HBNC_DAYS_HOME = (1, 3, 7, 14, 21, 28, 42)


@dataclass(frozen=True)
class VisitItem:
    member_id: str
    household_id: str
    member_name: str
    village: str
    asha_id: str
    due_item: str
    priority: int
    status: str
    due_date: str
    high_risk: bool
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def is_member_high_risk(row: Mapping[str, str], today: date = REFERENCE_DATE) -> tuple[bool, str]:
    """Check VIS-5.1 high-risk criteria for a member."""
    dob = parse_date(row.get("dob"))
    age_days = (today - dob).days if dob is not None else None
    reasons: list[str] = []

    if row.get("pregnant") == "Y":
        hb = parse_float(row.get("last_hb_gdl"))
        if hb is not None and hb < PREGNANCY_HB_BELOW_GDL:
            reasons.append(f"Severe anaemia in pregnancy (Hb {hb} < 7 g/dL)")
        anc_bp = parse_bp(row.get("last_anc_bp"))
        if anc_bp is not None and (anc_bp[0] >= SYSTOLIC_AT_OR_ABOVE or anc_bp[1] >= DIASTOLIC_AT_OR_ABOVE):
            reasons.append(f"High pregnancy BP ({anc_bp[0]}/{anc_bp[1]})")

    if age_days is not None and 0 <= age_days <= HBNC_AGE_TO_DAYS:
        reasons.append(f"Newborn <= 42 days (age {age_days}d)")

    if age_days is not None and MUAC_AGE_FROM_DAYS <= age_days <= MUAC_AGE_TO_DAYS:
        muac = parse_float(row.get("last_muac_cm"))
        if muac is not None and muac < MUAC_BELOW_CM:
            reasons.append(f"SAM MUAC {muac} cm < 11.5 cm")
        if row.get("bilateral_pitting_oedema") == "Y":
            reasons.append("Bilateral pitting oedema")

    ncd = (row.get("ncd_condition") or "").strip()
    if ncd in {"HTN", "DM", "HTN+DM"}:
        bp = parse_bp(row.get("last_bp_reading"))
        if bp is not None and (bp[0] >= SYSTOLIC_AT_OR_ABOVE or bp[1] >= DIASTOLIC_AT_OR_ABOVE):
            reasons.append(f"Uncontrolled NCD BP ({bp[0]}/{bp[1]})")

    return bool(reasons), "; ".join(reasons)


def _priority_from_status(status: str, high_risk: bool) -> int:
    if status == "due_this_week":
        return 3
    return 1 if high_risk else 2


def evaluate_member_visits(row: Mapping[str, str], today: date = REFERENCE_DATE) -> list[VisitItem]:
    """Evaluate all VIS-2..6 rules for a single household_register row."""
    member_id = (row.get("member_id") or "").strip()
    household_id = (row.get("household_id") or "").strip()
    name = (row.get("name") or "").strip()
    village = (row.get("village") or "").strip()
    asha_id = (row.get("asha_id") or "").strip()
    dob = parse_date(row.get("dob"))
    age_days = (today - dob).days if dob is not None else None

    high_risk, hr_reason = is_member_high_risk(row, today=today)
    horizon_end = today + timedelta(days=UPCOMING_HORIZON_DAYS)
    items: list[VisitItem] = []

    def add_item(due_item: str, status: str, due_dt: date, reason: str, force_hr: bool = False) -> None:
        is_hr = high_risk or force_hr
        prio = _priority_from_status(status, is_hr)
        full_reason = f"{reason} [High-risk: {hr_reason}]" if (is_hr and hr_reason and "High-risk" not in reason) else reason
        items.append(
            VisitItem(
                member_id=member_id,
                household_id=household_id,
                member_name=name,
                village=village,
                asha_id=asha_id,
                due_item=due_item,
                priority=prio,
                status=status,
                due_date=due_dt.isoformat(),
                high_risk=is_hr,
                reason=full_reason,
            )
        )

    # ---- VIS-2 Pregnant women ------------------------------------------------
    if row.get("pregnant") == "Y":
        lmp = parse_date(row.get("lmp_date"))
        anc_dates = parse_date_list(row.get("anc_visit_dates"))
        if lmp is not None:
            edd = parse_date(row.get("edd")) or (lmp + timedelta(days=280))
            next_anc = len(anc_dates) + 1
            if next_anc in ANC_WINDOWS:
                open_d, close_d = ANC_WINDOWS[next_anc]
                due_dt = lmp + timedelta(days=open_d)
                close_dt = lmp + timedelta(days=close_d)
                if today > close_dt or today > edd:
                    add_item(f"ANC-{next_anc}", "overdue", due_dt, f"ANC-{next_anc} window closed on {close_dt.isoformat()} (VIS-2.1)")
                elif due_dt <= today <= close_dt:
                    add_item(f"ANC-{next_anc}", "due_today", due_dt, f"ANC-{next_anc} open window ({due_dt.isoformat()} to {close_dt.isoformat()}) (VIS-2.1)")
                elif today < due_dt <= horizon_end:
                    add_item(f"ANC-{next_anc}", "due_this_week", due_dt, f"ANC-{next_anc} window opens {due_dt.isoformat()} (VIS-2.1)")

        # VIS-2.2 Td in pregnancy (only listed once 1st ANC is recorded)
        if anc_dates:
            first_anc = anc_dates[0]
            td_done = parse_dated_codes(row.get("td_doses"), normalize_vax=False)
            booster_elig = (row.get("td_booster_eligible") or "").strip().upper() == "Y"
            if booster_elig:
                if "Td-BST" not in td_done:
                    due_dt = first_anc
                    overdue_after = due_dt + timedelta(days=GRACE_DAYS)
                    if today > overdue_after:
                        add_item("Td-BST", "overdue", due_dt, f"Td-BST overdue (>28d since 1st ANC {first_anc.isoformat()}) (VIS-2.2)")
                    elif due_dt <= today:
                        add_item("Td-BST", "due_today", due_dt, f"Td-BST due since 1st ANC {first_anc.isoformat()} (VIS-2.2)")
                    elif due_dt <= horizon_end:
                        add_item("Td-BST", "due_this_week", due_dt, f"Td-BST upcoming {due_dt.isoformat()} (VIS-2.2)")
            else:
                if "Td-1" not in td_done:
                    due_dt = first_anc
                    overdue_after = due_dt + timedelta(days=GRACE_DAYS)
                    if today > overdue_after:
                        add_item("Td-1", "overdue", due_dt, f"Td-1 overdue (>28d since 1st ANC {first_anc.isoformat()}) (VIS-2.2)")
                    elif due_dt <= today:
                        add_item("Td-1", "due_today", due_dt, f"Td-1 due since 1st ANC {first_anc.isoformat()} (VIS-2.2)")
                    elif due_dt <= horizon_end:
                        add_item("Td-1", "due_this_week", due_dt, f"Td-1 upcoming {due_dt.isoformat()} (VIS-2.2)")
                elif "Td-2" not in td_done:
                    td1_dt = td_done["Td-1"]
                    due_dt = td1_dt + timedelta(days=TD2_GAP_DAYS)
                    overdue_after = due_dt + timedelta(days=GRACE_DAYS)
                    if today > overdue_after:
                        add_item("Td-2", "overdue", due_dt, f"Td-2 overdue (>28d after due date {due_dt.isoformat()}) (VIS-2.2)")
                    elif due_dt <= today:
                        add_item("Td-2", "due_today", due_dt, f"Td-2 due 28d after Td-1 ({td1_dt.isoformat()}) (VIS-2.2)")
                    elif due_dt <= horizon_end:
                        add_item("Td-2", "due_this_week", due_dt, f"Td-2 due this week on {due_dt.isoformat()} (VIS-2.2)")

        # VIS-2.3 High-risk pregnancy follow-up
        hb = parse_float(row.get("last_hb_gdl"))
        anc_bp = parse_bp(row.get("last_anc_bp"))
        if (hb is not None and hb < PREGNANCY_HB_BELOW_GDL) or (
            anc_bp is not None and (anc_bp[0] >= SYSTOLIC_AT_OR_ABOVE or anc_bp[1] >= DIASTOLIC_AT_OR_ABOVE)
        ):
            add_item("HRP-followup", "due_today", today, f"High-risk pregnancy follow-up: {hr_reason} (VIS-2.3)", force_hr=True)

    # ---- VIS-3 Children: vaccines (age 0..2554 days) -------------------------
    if dob is not None and age_days is not None and 0 <= age_days <= VACCINE_LIST_AGE_TO_DAYS:
        got_vax = parse_dated_codes(row.get("child_vaccines"), normalize_vax=True)
        for code, due_from, not_after, prev_dose, min_gap in VACCINE_RULES:
            if code in got_vax:
                continue
            if prev_dose is not None and prev_dose not in got_vax:
                continue
            if not_after is not None and age_days > not_after:
                continue
            due_dt = dob + timedelta(days=due_from)
            if prev_dose is not None and min_gap is not None:
                gap_dt = got_vax[prev_dose] + timedelta(days=min_gap)
                if gap_dt > due_dt:
                    due_dt = gap_dt
            if not_after is not None and due_dt > dob + timedelta(days=not_after):
                continue
            if due_dt > horizon_end:
                continue

            grace_limit = due_dt + timedelta(days=GRACE_DAYS)
            if not_after is not None:
                not_after_dt = dob + timedelta(days=not_after)
                overdue_on = min(grace_limit, not_after_dt)
                # VIS-3.1: becomes overdue 28 days after due date, OR on the day child reaches not-after age
                is_overdue = (today > grace_limit) or (today >= not_after_dt)
            else:
                overdue_on = grace_limit
                is_overdue = today > grace_limit

            if is_overdue:
                add_item(code, "overdue", due_dt, f"{code} overdue (due {due_dt.isoformat()}, limit {overdue_on.isoformat()}) (VIS-3.1)")
            elif due_dt <= today:
                add_item(code, "due_today", due_dt, f"{code} due (due date {due_dt.isoformat()}) (VIS-3.1)")
            else:
                add_item(code, "due_this_week", due_dt, f"{code} due this week on {due_dt.isoformat()} (VIS-3.1)")

    # ---- VIS-4 Newborns: HBNC visits (age <= 42 days) ------------------------
    if dob is not None and age_days is not None and 0 <= age_days <= HBNC_AGE_TO_DAYS:
        place = (row.get("place_of_delivery") or "").strip().lower()
        schedule = HBNC_DAYS_HOME if place == "home" else HBNC_DAYS_INSTITUTION
        done_days = parse_int_set(row.get("hbnc_visits_done"))
        dated_visits = [(d_num, dob + timedelta(days=d_num - 1)) for d_num in schedule]
        on_or_before = [(d_num, dt) for d_num, dt in dated_visits if dt <= today]
        listed_hbnc = False
        if on_or_before:
            latest_day, latest_dt = on_or_before[-1]
            if latest_day not in done_days:
                st = "due_today" if latest_dt == today else "overdue"
                add_item(f"HBNC-D{latest_day}", st, latest_dt, f"HBNC Day {latest_day} ({place or 'institution'} delivery) (VIS-4.1)", force_hr=True)
                listed_hbnc = True
        if not listed_hbnc:
            after = [(d_num, dt) for d_num, dt in dated_visits if today < dt <= horizon_end]
            if after:
                nxt_day, nxt_dt = after[0]
                if nxt_day not in done_days:
                    add_item(f"HBNC-D{nxt_day}", "due_this_week", nxt_dt, f"Upcoming HBNC Day {nxt_day} on {nxt_dt.isoformat()} (VIS-4.1)", force_hr=True)

    # ---- VIS-5.2 MUAC check (children 178..1824 days) ------------------------
    if dob is not None and age_days is not None and (MUAC_AGE_FROM_DAYS - UPCOMING_HORIZON_DAYS) <= age_days <= MUAC_AGE_TO_DAYS:
        last_muac_dt = parse_date(row.get("last_muac_date"))
        if last_muac_dt is not None:
            due_dt = last_muac_dt + timedelta(days=FOLLOWUP_INTERVAL_DAYS)
            basis = f"30d after last MUAC ({last_muac_dt.isoformat()})"
        else:
            due_dt = dob + timedelta(days=MUAC_AGE_FROM_DAYS)
            basis = "Never measured; due at 6 months (184d)"
        if due_dt <= horizon_end:
            if today > due_dt + timedelta(days=GRACE_DAYS):
                add_item("MUAC-check", "overdue", due_dt, f"MUAC-check overdue ({basis}) (VIS-5.2)")
            elif due_dt <= today:
                add_item("MUAC-check", "due_today", due_dt, f"MUAC-check due ({basis}) (VIS-5.2)")
            else:
                add_item("MUAC-check", "due_this_week", due_dt, f"MUAC-check due this week on {due_dt.isoformat()} (VIS-5.2)")

    # ---- VIS-5.3 NCD follow-up -----------------------------------------------
    ncd = (row.get("ncd_condition") or "").strip()
    if "HTN" in ncd:
        last_bp_dt = parse_date(row.get("last_bp_check_date"))
        if last_bp_dt is None:
            add_item("BP-followup", "overdue", today, "HTN patient with no BP check date recorded (VIS-5.3)")
        else:
            due_dt = last_bp_dt + timedelta(days=FOLLOWUP_INTERVAL_DAYS)
            if due_dt <= horizon_end:
                if today > due_dt + timedelta(days=GRACE_DAYS):
                    add_item("BP-followup", "overdue", due_dt, f"BP follow-up overdue (last check {last_bp_dt.isoformat()}) (VIS-5.3)")
                elif due_dt <= today:
                    add_item("BP-followup", "due_today", due_dt, f"BP follow-up due 30d after {last_bp_dt.isoformat()} (VIS-5.3)")
                else:
                    add_item("BP-followup", "due_this_week", due_dt, f"BP follow-up due this week on {due_dt.isoformat()} (VIS-5.3)")

    if "DM" in ncd:
        last_sug_dt = parse_date(row.get("last_sugar_check_date"))
        if last_sug_dt is None:
            add_item("Sugar-followup", "overdue", today, "DM patient with no blood sugar check date recorded (VIS-5.3)")
        else:
            due_dt = last_sug_dt + timedelta(days=FOLLOWUP_INTERVAL_DAYS)
            if due_dt <= horizon_end:
                if today > due_dt + timedelta(days=GRACE_DAYS):
                    add_item("Sugar-followup", "overdue", due_dt, f"Sugar follow-up overdue (last check {last_sug_dt.isoformat()}) (VIS-5.3)")
                elif due_dt <= today:
                    add_item("Sugar-followup", "due_today", due_dt, f"Sugar follow-up due 30d after {last_sug_dt.isoformat()} (VIS-5.3)")
                else:
                    add_item("Sugar-followup", "due_this_week", due_dt, f"Sugar follow-up due this week on {due_dt.isoformat()} (VIS-5.3)")

    return items
