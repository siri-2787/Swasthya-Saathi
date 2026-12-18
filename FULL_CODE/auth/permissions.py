"""Role definitions, demo accounts, and backend permission enforcement.

Note: This is a hackathon demo role-selection mechanism with synthetic accounts,
not production-grade authentication. However, all data-access boundaries are
enforced strictly in the backend so UI or URL manipulation cannot bypass them.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Role(str, Enum):
    PATIENT = "PATIENT"
    ASHA = "ASHA"
    ADMIN = "ADMIN"


class AccessDeniedError(PermissionError):
    """Raised when a role attempts an unauthorized backend operation."""


@dataclass(frozen=True)
class DemoAccount:
    account_id: str
    role: Role
    display_name: str
    subtitle: str
    household_id: str | None = None
    asha_id: str | None = None


@dataclass(frozen=True)
class UserContext:
    role: Role
    account_id: str
    display_name: str
    household_id: str | None = None
    asha_id: str | None = None

    def to_dict(self) -> dict:
        return {
            "role": self.role.value,
            "account_id": self.account_id,
            "display_name": self.display_name,
            "household_id": self.household_id,
            "asha_id": self.asha_id,
        }


DEMO_ACCOUNTS: tuple[DemoAccount, ...] = (
    # Patient demo accounts
    DemoAccount(
        account_id="patient_hh02",
        role=Role.PATIENT,
        display_name="Puja Devi (Patient / Family)",
        subtitle="Household HH-02GGF7 · Belwadi Tola",
        household_id="HH-02GGF7",
    ),
    DemoAccount(
        account_id="patient_hh01",
        role=Role.PATIENT,
        display_name="Rajesh Manjhi (Patient / Family)",
        subtitle="Household HH-014Q8O · Belwadi Tola",
        household_id="HH-014Q8O",
    ),
    # ASHA demo accounts (all 5 ASHAs from data/ashas.csv)
    DemoAccount(
        account_id="asha_rrr5",
        role=Role.ASHA,
        display_name="Kalavati Kumari (ASHA-RRR5)",
        subtitle="Assigned Village: Belwadi Tola",
        asha_id="ASHA-RRR5",
    ),
    DemoAccount(
        account_id="asha_096p",
        role=Role.ASHA,
        display_name="Sunaina Devi (ASHA-096P)",
        subtitle="Assigned Village: Amrapur",
        asha_id="ASHA-096P",
    ),
    DemoAccount(
        account_id="asha_yfk5",
        role=Role.ASHA,
        display_name="Rinku Devi (ASHA-YFK5)",
        subtitle="Assigned Village: Kesarganj",
        asha_id="ASHA-YFK5",
    ),
    DemoAccount(
        account_id="asha_l9r8",
        role=Role.ASHA,
        display_name="Shabnam Khatoon (ASHA-L9R8)",
        subtitle="Assigned Village: Dhanpura",
        asha_id="ASHA-L9R8",
    ),
    DemoAccount(
        account_id="asha_kqxr",
        role=Role.ASHA,
        display_name="Malti Devi (ASHA-KQXR)",
        subtitle="Assigned Villages: Navagaon Khurd, Sitapahari",
        asha_id="ASHA-KQXR",
    ),
    # Admin demo account
    DemoAccount(
        account_id="admin_block",
        role=Role.ADMIN,
        display_name="Block Health Officer (Admin)",
        subtitle="Chandrapuri Block · Aggregate Operations",
    ),
)

_ACCOUNTS_BY_ID: dict[str, DemoAccount] = {acc.account_id: acc for acc in DEMO_ACCOUNTS}


def get_account_by_id(account_id: str) -> DemoAccount:
    if account_id not in _ACCOUNTS_BY_ID:
        raise ValueError(f"Unknown demo account_id: {account_id}")
    return _ACCOUNTS_BY_ID[account_id]


def context_from_account(account_id: str) -> UserContext:
    acc = get_account_by_id(account_id)
    return UserContext(
        role=acc.role,
        account_id=acc.account_id,
        display_name=acc.display_name,
        household_id=acc.household_id,
        asha_id=acc.asha_id,
    )
