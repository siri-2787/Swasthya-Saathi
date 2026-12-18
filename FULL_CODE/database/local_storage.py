"""SQLite local storage with safe schema migrations for Swasthya Saathi.

Preserves existing records while supporting:
- Visit completions & custom ASHA-scheduled visits
- Q&A query audit logs
- Village ASHA workforce assignments & allocation history
- Patient issue reporting, routing, status history & action notes
- ASHA protocol submissions, Admin approval, versioning & review history
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from config import DB_PATH, REFERENCE_DATE


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalStorage:
    """Zero-server SQLite storage for offline Swasthya Saathi workflows."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS visit_completions (
                    visit_date TEXT NOT NULL,
                    member_id TEXT NOT NULL,
                    due_item TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 1,
                    completed_at TEXT NOT NULL,
                    asha_id TEXT,
                    PRIMARY KEY (visit_date, member_id, due_item)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS query_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    question_text TEXT NOT NULL,
                    escalate INTEGER NOT NULL,
                    refused INTEGER NOT NULL,
                    cited_sections TEXT NOT NULL,
                    latency_ms REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS village_asha_assignments (
                    village TEXT NOT NULL,
                    asha_id TEXT NOT NULL,
                    assigned_at TEXT NOT NULL,
                    PRIMARY KEY (village, asha_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS allocation_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    changed_at TEXT NOT NULL,
                    asha_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    previous_villages TEXT NOT NULL,
                    new_villages TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS custom_scheduled_visits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    member_id TEXT NOT NULL,
                    household_id TEXT NOT NULL,
                    member_name TEXT NOT NULL,
                    village TEXT NOT NULL,
                    asha_id TEXT NOT NULL,
                    due_item TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 2,
                    status TEXT NOT NULL DEFAULT 'due_today',
                    due_date TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    source_issue_id TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE (member_id, due_item, due_date)
                )
                """
            )
            # ---- Patient Issues & Routing ----
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS patient_issues (
                    issue_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    patient_account_id TEXT NOT NULL,
                    household_id TEXT NOT NULL,
                    village TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL,
                    contact_preference TEXT NOT NULL DEFAULT '',
                    is_urgent INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    rejection_reason TEXT NOT NULL DEFAULT '',
                    assigned_asha_id TEXT,
                    routed_to_admin INTEGER NOT NULL DEFAULT 0,
                    linked_visit_member_id TEXT NOT NULL DEFAULT '',
                    linked_visit_item TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS issue_assignments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    issue_id TEXT NOT NULL,
                    assigned_to_role TEXT NOT NULL,
                    assigned_to_id TEXT NOT NULL,
                    assigned_at TEXT NOT NULL,
                    assigned_by TEXT NOT NULL,
                    FOREIGN KEY (issue_id) REFERENCES patient_issues(issue_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS issue_status_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    issue_id TEXT NOT NULL,
                    old_status TEXT NOT NULL,
                    new_status TEXT NOT NULL,
                    changed_by TEXT NOT NULL,
                    changed_at TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY (issue_id) REFERENCES patient_issues(issue_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS issue_action_notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    issue_id TEXT NOT NULL,
                    author_id TEXT NOT NULL,
                    author_role TEXT NOT NULL,
                    note_type TEXT NOT NULL,
                    note_text TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (issue_id) REFERENCES patient_issues(issue_id) ON DELETE CASCADE
                )
                """
            )
            # ---- Protocol Submissions, Versioning & Approvals ----
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS protocol_submissions (
                    submission_id TEXT PRIMARY KEY,
                    target_protocol_id TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_reference TEXT NOT NULL,
                    village_context TEXT NOT NULL DEFAULT '',
                    submission_reason TEXT NOT NULL,
                    attachment_name TEXT NOT NULL DEFAULT '',
                    attachment_text TEXT NOT NULL DEFAULT '',
                    submitted_by TEXT NOT NULL,
                    submitted_at TEXT NOT NULL,
                    version_number INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL,
                    admin_comments TEXT NOT NULL DEFAULT '',
                    needs_clinical_verification INTEGER NOT NULL DEFAULT 1
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS approved_protocols (
                    protocol_id TEXT PRIMARY KEY,
                    doc_code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    current_version INTEGER NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    needs_clinical_verification INTEGER NOT NULL DEFAULT 1,
                    approved_by TEXT NOT NULL,
                    approved_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS protocol_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    protocol_id TEXT NOT NULL,
                    version_number INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_reference TEXT NOT NULL,
                    author_id TEXT NOT NULL,
                    submission_id TEXT NOT NULL,
                    approved_by TEXT NOT NULL,
                    approved_at TEXT NOT NULL,
                    UNIQUE (protocol_id, version_number),
                    FOREIGN KEY (protocol_id) REFERENCES approved_protocols(protocol_id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS protocol_review_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    submission_id TEXT NOT NULL,
                    protocol_id TEXT NOT NULL DEFAULT '',
                    action TEXT NOT NULL,
                    reviewer_id TEXT NOT NULL,
                    comments TEXT NOT NULL DEFAULT '',
                    reviewed_at TEXT NOT NULL,
                    FOREIGN KEY (submission_id) REFERENCES protocol_submissions(submission_id) ON DELETE CASCADE
                )
                """
            )

    # ---- Visit Completions & Query Logs -------------------------------------

    def set_visit_completed(
        self,
        member_id: str,
        due_item: str,
        completed: bool,
        asha_id: str = "",
        visit_date: str | None = None,
    ) -> None:
        vdate = visit_date or REFERENCE_DATE.isoformat()
        now = _utc_now()
        with self._connect() as conn:
            if completed:
                conn.execute(
                    """
                    INSERT INTO visit_completions (visit_date, member_id, due_item, completed, completed_at, asha_id)
                    VALUES (?, ?, ?, 1, ?, ?)
                    ON CONFLICT(visit_date, member_id, due_item)
                    DO UPDATE SET completed=1, completed_at=excluded.completed_at, asha_id=excluded.asha_id
                    """,
                    (vdate, member_id, due_item, now, asha_id),
                )
            else:
                conn.execute(
                    "DELETE FROM visit_completions WHERE visit_date=? AND member_id=? AND due_item=?",
                    (vdate, member_id, due_item),
                )

    def get_completed_keys(self, visit_date: str | None = None) -> set[tuple[str, str]]:
        vdate = visit_date or REFERENCE_DATE.isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT member_id, due_item FROM visit_completions WHERE visit_date=? AND completed=1",
                (vdate,),
            ).fetchall()
        return {(r["member_id"], r["due_item"]) for r in rows}

    def schedule_custom_visit(
        self,
        member_id: str,
        household_id: str,
        member_name: str,
        village: str,
        asha_id: str,
        due_item: str,
        priority: int,
        due_date: str,
        reason: str,
        source_issue_id: str = "",
    ) -> tuple[bool, str]:
        now = _utc_now()
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO custom_scheduled_visits (
                        member_id, household_id, member_name, village, asha_id,
                        due_item, priority, status, due_date, reason, source_issue_id, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'due_today', ?, ?, ?, ?)
                    """,
                    (member_id, household_id, member_name, village, asha_id, due_item, int(priority), due_date, reason, source_issue_id, now),
                )
            return True, f"Scheduled {due_item} for {member_name} ({member_id})."
        except sqlite3.IntegrityError:
            return False, f"Visit {due_item} for {member_id} on {due_date} is already scheduled."

    def get_custom_scheduled_visits(self, villages: set[str] | None = None) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM custom_scheduled_visits ORDER BY priority, due_date").fetchall()
        out = [dict(r) for r in rows]
        if villages is not None:
            out = [r for r in out if r["village"] in villages]
        return out

    def log_query(
        self,
        question_text: str,
        escalate: bool,
        refused: bool,
        cited_sections: list[str],
        latency_ms: float,
    ) -> None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO query_logs (created_at, question_text, escalate, refused, cited_sections, latency_ms)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now, question_text, int(escalate), int(refused), ",".join(cited_sections), float(latency_ms)),
            )

    def stats(self) -> dict[str, int]:
        with self._connect() as conn:
            vc = conn.execute("SELECT COUNT(*) FROM visit_completions WHERE completed=1").fetchone()[0]
            ql = conn.execute("SELECT COUNT(*) FROM query_logs").fetchone()[0]
            iss = conn.execute("SELECT COUNT(*) FROM patient_issues").fetchone()[0]
            psub = conn.execute("SELECT COUNT(*) FROM protocol_submissions").fetchone()[0]
            papp = conn.execute("SELECT COUNT(*) FROM approved_protocols WHERE is_active=1").fetchone()[0]
        return {
            "completed_visits": int(vc),
            "logged_queries": int(ql),
            "patient_issues": int(iss),
            "protocol_submissions": int(psub),
            "approved_protocols": int(papp),
        }

    def get_recent_queries(self, limit: int = 5) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, question_text, escalate, refused, cited_sections, latency_ms
                FROM query_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- Village ASHA Workforce Allocation -----------------------------------

    def seed_village_assignments_if_empty(self, ashas_df) -> None:
        with self._connect() as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM village_asha_assignments").fetchone()[0]
            if cnt > 0:
                return
            now = _utc_now()
            for _, row in ashas_df.iterrows():
                aid = str(row["asha_id"]).strip()
                for vil in str(row["villages"]).split(";"):
                    v = vil.strip()
                    if v:
                        conn.execute(
                            "INSERT OR IGNORE INTO village_asha_assignments (village, asha_id, assigned_at) VALUES (?, ?, ?)",
                            (v, aid, now),
                        )

    def get_village_assignments(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT village, asha_id, assigned_at FROM village_asha_assignments ORDER BY village, asha_id"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_villages_for_asha(self, asha_id: str) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT village FROM village_asha_assignments WHERE asha_id=?",
                (asha_id,),
            ).fetchall()
        return {r["village"] for r in rows}

    def get_ashas_for_village(self, village: str) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT asha_id FROM village_asha_assignments WHERE village=? ORDER BY asha_id",
                (village,),
            ).fetchall()
        return [r["asha_id"] for r in rows]

    def assign_asha_to_village(
        self,
        asha_id: str,
        target_village: str,
        reassign_from_existing: bool = False,
        notes: str = "",
    ) -> tuple[bool, str]:
        aid = (asha_id or "").strip()
        vil = (target_village or "").strip()
        if not aid or not vil:
            return False, "Both ASHA worker and village must be selected."

        now = _utc_now()
        with self._connect() as conn:
            prev_rows = conn.execute(
                "SELECT village FROM village_asha_assignments WHERE asha_id=? ORDER BY village",
                (aid,),
            ).fetchall()
            prev_villages = [r["village"] for r in prev_rows]

            if vil in prev_villages:
                return False, f"{aid} is already assigned to {vil}. Duplicate assignment blocked."

            if reassign_from_existing:
                conn.execute("DELETE FROM village_asha_assignments WHERE asha_id=?", (aid,))

            conn.execute(
                "INSERT INTO village_asha_assignments (village, asha_id, assigned_at) VALUES (?, ?, ?)",
                (vil, aid, now),
            )

            new_rows = conn.execute(
                "SELECT village FROM village_asha_assignments WHERE asha_id=? ORDER BY village",
                (aid,),
            ).fetchall()
            new_villages = [r["village"] for r in new_rows]

            action = "REASSIGN" if reassign_from_existing else "ASSIGN"
            conn.execute(
                """
                INSERT INTO allocation_history (changed_at, asha_id, action, previous_villages, new_villages, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    aid,
                    action,
                    "; ".join(prev_villages) if prev_villages else "None",
                    "; ".join(new_villages),
                    notes.strip(),
                ),
            )
        return True, f"{action}: {aid} -> {', '.join(new_villages)}"

    def get_allocation_history(self, limit: int = 30) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, changed_at, asha_id, action, previous_villages, new_villages, notes
                FROM allocation_history
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- Patient Issue Reporting & Routing ----------------------------------

    def create_patient_issue(
        self,
        patient_account_id: str,
        household_id: str,
        village: str,
        category: str,
        description: str,
        contact_preference: str = "",
        is_urgent: bool = False,
        assigned_asha_id: str | None = None,
    ) -> dict:
        issue_id = f"ISS-{uuid.uuid4().hex[:8].upper()}"
        now = _utc_now()
        routed_to_admin = 0 if assigned_asha_id else 1
        initial_status = "Assigned" if assigned_asha_id else "Submitted"

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO patient_issues (
                    issue_id, created_at, updated_at, patient_account_id, household_id, village,
                    category, description, contact_preference, is_urgent, status,
                    assigned_asha_id, routed_to_admin
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    issue_id, now, now, patient_account_id, household_id, village,
                    category, description.strip(), contact_preference.strip(),
                    int(is_urgent), initial_status, assigned_asha_id, routed_to_admin,
                ),
            )
            conn.execute(
                """
                INSERT INTO issue_assignments (issue_id, assigned_to_role, assigned_to_id, assigned_at, assigned_by)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    issue_id,
                    "ASHA" if assigned_asha_id else "ADMIN",
                    assigned_asha_id or "admin_block",
                    now,
                    "SYSTEM_ROUTER",
                ),
            )
            conn.execute(
                """
                INSERT INTO issue_status_history (issue_id, old_status, new_status, changed_by, changed_at, note)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    issue_id,
                    "New",
                    initial_status,
                    patient_account_id,
                    now,
                    f"Routed to {'ASHA ' + assigned_asha_id if assigned_asha_id else 'Admin queue (no ASHA assigned to village)'}.",
                ),
            )
        return self.get_issue_by_id(issue_id)  # type: ignore[return-value]

    def get_issue_by_id(self, issue_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM patient_issues WHERE issue_id=?", (issue_id,)).fetchone()
        return dict(row) if row else None

    def get_issues_for_household(self, household_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM patient_issues WHERE household_id=? ORDER BY created_at DESC",
                (household_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_issues_for_villages(self, villages: set[str], asha_id: str | None = None) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM patient_issues ORDER BY is_urgent DESC, created_at DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if d["village"] in villages or (asha_id and d["assigned_asha_id"] == asha_id):
                out.append(d)
        return out

    def get_all_issues_admin(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM patient_issues ORDER BY is_urgent DESC, created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def update_issue_status(
        self,
        issue_id: str,
        new_status: str,
        changed_by: str,
        note: str = "",
        rejection_reason: str = "",
        forward_to_admin: bool = False,
    ) -> tuple[bool, str]:
        valid_statuses = {"Submitted", "Assigned", "Acknowledged", "In Progress", "Resolved", "Rejected"}
        if new_status not in valid_statuses:
            return False, f"Invalid issue status: {new_status}"
        cur = self.get_issue_by_id(issue_id)
        if not cur:
            return False, f"Issue {issue_id} not found."
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE patient_issues
                SET status=?, updated_at=?, rejection_reason=CASE WHEN ?!='' THEN ? ELSE rejection_reason END,
                    routed_to_admin=CASE WHEN ? THEN 1 ELSE routed_to_admin END
                WHERE issue_id=?
                """,
                (new_status, now, rejection_reason, rejection_reason, int(forward_to_admin), issue_id),
            )
            conn.execute(
                """
                INSERT INTO issue_status_history (issue_id, old_status, new_status, changed_by, changed_at, note)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (issue_id, cur["status"], new_status, changed_by, now, note.strip()),
            )
            if forward_to_admin:
                conn.execute(
                    """
                    INSERT INTO issue_assignments (issue_id, assigned_to_role, assigned_to_id, assigned_at, assigned_by)
                    VALUES (?, 'ADMIN', 'admin_block', ?, ?)
                    """,
                    (issue_id, now, changed_by),
                )
        return True, f"Issue {issue_id} updated to {new_status}."

    def add_issue_note(
        self,
        issue_id: str,
        author_id: str,
        author_role: str,
        note_type: str,
        note_text: str,
    ) -> None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO issue_action_notes (issue_id, author_id, author_role, note_type, note_text, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (issue_id, author_id, author_role, note_type, note_text.strip(), now),
            )
            conn.execute("UPDATE patient_issues SET updated_at=? WHERE issue_id=?", (now, issue_id))

    def get_issue_history(self, issue_id: str) -> dict[str, list[dict]]:
        with self._connect() as conn:
            st_rows = conn.execute(
                "SELECT * FROM issue_status_history WHERE issue_id=? ORDER BY id ASC",
                (issue_id,),
            ).fetchall()
            note_rows = conn.execute(
                "SELECT * FROM issue_action_notes WHERE issue_id=? ORDER BY id ASC",
                (issue_id,),
            ).fetchall()
            asg_rows = conn.execute(
                "SELECT * FROM issue_assignments WHERE issue_id=? ORDER BY id ASC",
                (issue_id,),
            ).fetchall()
        return {
            "status_history": [dict(r) for r in st_rows],
            "action_notes": [dict(r) for r in note_rows],
            "assignments": [dict(r) for r in asg_rows],
        }

    # ---- Protocol Submissions & Admin Approval Workflow ---------------------

    def create_protocol_submission(
        self,
        title: str,
        category: str,
        content: str,
        source_reference: str,
        submission_reason: str,
        submitted_by: str,
        village_context: str = "",
        target_protocol_id: str = "",
        attachment_name: str = "",
        attachment_text: str = "",
        needs_clinical_verification: bool = True,
    ) -> dict:
        sub_id = f"PSUB-{uuid.uuid4().hex[:8].upper()}"
        now = _utc_now()
        with self._connect() as conn:
            next_ver = 1
            if target_protocol_id.strip():
                cur = conn.execute(
                    "SELECT current_version FROM approved_protocols WHERE protocol_id=?",
                    (target_protocol_id.strip(),),
                ).fetchone()
                if cur:
                    next_ver = int(cur["current_version"]) + 1
            conn.execute(
                """
                INSERT INTO protocol_submissions (
                    submission_id, target_protocol_id, title, category, content, source_reference,
                    village_context, submission_reason, attachment_name, attachment_text,
                    submitted_by, submitted_at, version_number, status, needs_clinical_verification
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending Review', ?)
                """,
                (
                    sub_id, target_protocol_id.strip(), title.strip(), category.strip(),
                    content.strip(), source_reference.strip(), village_context.strip(),
                    submission_reason.strip(), attachment_name.strip(), attachment_text.strip(),
                    submitted_by, now, next_ver, int(needs_clinical_verification),
                ),
            )
            conn.execute(
                """
                INSERT INTO protocol_review_history (submission_id, protocol_id, action, reviewer_id, comments, reviewed_at)
                VALUES (?, ?, 'SUBMIT', ?, ?, ?)
                """,
                (sub_id, target_protocol_id.strip(), submitted_by, submission_reason.strip(), now),
            )
        return self.get_protocol_submission(sub_id)  # type: ignore[return-value]

    def get_protocol_submission(self, submission_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM protocol_submissions WHERE submission_id=?", (submission_id,)).fetchone()
        return dict(row) if row else None

    def list_protocol_submissions(
        self,
        submitted_by: str | None = None,
        status: str | None = None,
    ) -> list[dict]:
        query = "SELECT * FROM protocol_submissions WHERE 1=1"
        params: list = []
        if submitted_by:
            query += " AND submitted_by=?"
            params.append(submitted_by)
        if status:
            query += " AND status=?"
            params.append(status)
        query += " ORDER BY submitted_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def review_protocol_submission(
        self,
        submission_id: str,
        decision: str,  # "Approved" | "Rejected" | "Revision Required"
        reviewer_id: str,
        comments: str = "",
    ) -> tuple[bool, str, str | None]:
        sub = self.get_protocol_submission(submission_id)
        if not sub:
            return False, f"Submission {submission_id} not found.", None
        if decision not in {"Approved", "Rejected", "Revision Required"}:
            return False, f"Unsupported review decision: {decision}", None
        if decision in {"Rejected", "Revision Required"} and not comments.strip():
            return False, "Please provide review comments explaining the rejection or revision request.", None

        if decision == "Approved":
            for fld in ("title", "category", "content", "source_reference"):
                if not str(sub.get(fld) or "").strip():
                    return False, f"Cannot approve: required field '{fld}' is empty.", None

        now = _utc_now()
        assigned_pid: str | None = sub["target_protocol_id"] or None

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE protocol_submissions
                SET status=?, admin_comments=?
                WHERE submission_id=?
                """,
                (decision, comments.strip(), submission_id),
            )

            if decision == "Approved":
                if not assigned_pid:
                    cnt = conn.execute("SELECT COUNT(*) FROM approved_protocols").fetchone()[0]
                    cat_prefix = "".join(ch for ch in sub["category"].upper() if ch.isalpha())[:3] or "EXT"
                    assigned_pid = f"EXT-{cat_prefix}.{int(cnt) + 1}"
                    ver = 1
                else:
                    existing = conn.execute(
                        "SELECT current_version FROM approved_protocols WHERE protocol_id=?",
                        (assigned_pid,),
                    ).fetchone()
                    ver = (int(existing["current_version"]) + 1) if existing else int(sub["version_number"])

                conn.execute(
                    """
                    INSERT INTO approved_protocols (
                        protocol_id, doc_code, title, category, current_version, is_active,
                        needs_clinical_verification, approved_by, approved_at
                    )
                    VALUES (?, 'EXT', ?, ?, ?, 1, ?, ?, ?)
                    ON CONFLICT(protocol_id) DO UPDATE SET
                        title=excluded.title,
                        category=excluded.category,
                        current_version=excluded.current_version,
                        is_active=1,
                        needs_clinical_verification=excluded.needs_clinical_verification,
                        approved_by=excluded.approved_by,
                        approved_at=excluded.approved_at
                    """,
                    (
                        assigned_pid,
                        sub["title"],
                        sub["category"],
                        ver,
                        int(sub["needs_clinical_verification"]),
                        reviewer_id,
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO protocol_versions (
                        protocol_id, version_number, title, category, content, source_reference,
                        author_id, submission_id, approved_by, approved_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        assigned_pid,
                        ver,
                        sub["title"],
                        sub["category"],
                        sub["content"],
                        sub["source_reference"],
                        sub["submitted_by"],
                        submission_id,
                        reviewer_id,
                        now,
                    ),
                )
                conn.execute(
                    "UPDATE protocol_submissions SET target_protocol_id=?, version_number=? WHERE submission_id=?",
                    (assigned_pid, ver, submission_id),
                )

            action_code = {
                "Approved": "APPROVE",
                "Rejected": "REJECT",
                "Revision Required": "REVISION_REQUIRED",
            }[decision]
            conn.execute(
                """
                INSERT INTO protocol_review_history (submission_id, protocol_id, action, reviewer_id, comments, reviewed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (submission_id, assigned_pid or "", action_code, reviewer_id, comments.strip(), now),
            )

        return True, f"Submission {submission_id} marked '{decision}'.", assigned_pid

    def rollback_approved_protocol(
        self,
        protocol_id: str,
        target_version: int,
        reviewer_id: str,
        reason: str = "",
    ) -> tuple[bool, str]:
        now = _utc_now()
        with self._connect() as conn:
            ver_row = conn.execute(
                "SELECT * FROM protocol_versions WHERE protocol_id=? AND version_number=?",
                (protocol_id, int(target_version)),
            ).fetchone()
            if not ver_row:
                return False, f"Version {target_version} of {protocol_id} not found."
            conn.execute(
                """
                UPDATE approved_protocols
                SET title=?, category=?, current_version=?, approved_by=?, approved_at=?
                WHERE protocol_id=?
                """,
                (ver_row["title"], ver_row["category"], int(target_version), reviewer_id, now, protocol_id),
            )
            conn.execute(
                """
                INSERT INTO protocol_review_history (submission_id, protocol_id, action, reviewer_id, comments, reviewed_at)
                VALUES (?, ?, 'ROLLBACK', ?, ?, ?)
                """,
                (ver_row["submission_id"], protocol_id, reviewer_id, reason or f"Rolled back to v{target_version}", now),
            )
        return True, f"{protocol_id} rolled back to version {target_version}."

    def list_active_approved_protocols(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT ap.*, pv.content, pv.source_reference, pv.author_id, pv.submission_id
                FROM approved_protocols ap
                JOIN protocol_versions pv
                  ON ap.protocol_id = pv.protocol_id AND ap.current_version = pv.version_number
                WHERE ap.is_active = 1
                ORDER BY ap.protocol_id
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def get_protocol_versions(self, protocol_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM protocol_versions WHERE protocol_id=? ORDER BY version_number DESC",
                (protocol_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_protocol_review_history(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM protocol_review_history ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]
