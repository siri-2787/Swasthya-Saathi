"""Whole-register visit list generator and dev-truth comparison helper."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pandas as pd

from config import DATA_DIR, REFERENCE_DATE
from .register_loader import RegisterData, load_register_data
from .visit_rules import VisitItem, evaluate_member_visits


def generate_visit_list(
    reg_data: RegisterData | None = None,
    today: date = REFERENCE_DATE,
) -> pd.DataFrame:
    """Generate the full-register prioritized visit list sorted by priority, due_date, member_id."""
    data = reg_data or load_register_data()
    items: list[dict] = []
    for row in data.register.to_dict(orient="records"):
        for vi in evaluate_member_visits(row, today=today):
            items.append(vi.to_dict())

    if not items:
        return pd.DataFrame(columns=list(VisitItem.__dataclass_fields__.keys()))

    df = pd.DataFrame(items).drop_duplicates(subset=["member_id", "due_item"])
    df = df.sort_values(by=["priority", "due_date", "member_id", "due_item"], ascending=[True, True, True, True]).reset_index(drop=True)
    return df


def _item_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def compare_with_dev_truth(
    pred_df: pd.DataFrame,
    data_dir: Path | None = None,
) -> dict:
    """Compare visit predictions against data/dev_truth_visit_list.csv within dev_truth_visit_scope.csv."""
    ddir = data_dir or DATA_DIR
    vt = pd.read_csv(ddir / "dev_truth_visit_list.csv", dtype={"member_id": str, "due_item": str})
    scope = set(pd.read_csv(ddir / "dev_truth_visit_scope.csv", dtype=str)["member_id"])

    vt["key"] = vt["member_id"].astype(str).str.strip() + "|" + vt["due_item"].map(_item_key)
    truth_pairs = dict(zip(vt["key"], vt["priority"].astype(int)))

    pv = pred_df[pred_df["member_id"].astype(str).str.strip().isin(scope)].copy()
    pv["key"] = pv["member_id"].astype(str).str.strip() + "|" + pv["due_item"].map(_item_key)
    pred_pairs = dict(zip(pv["key"], pv["priority"].astype(int)))

    tp_keys = set(truth_pairs) & set(pred_pairs)
    fp_keys = sorted(set(pred_pairs) - set(truth_pairs))
    fn_keys = sorted(set(truth_pairs) - set(pred_pairs))

    prec = len(tp_keys) / len(pred_pairs) if pred_pairs else (1.0 if not truth_pairs else 0.0)
    rec = len(tp_keys) / len(truth_pairs) if truth_pairs else 1.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    denom = max(len(truth_pairs), len(pred_pairs))
    prio_acc = (sum(1 for k, p in truth_pairs.items() if pred_pairs.get(k) == p) / denom) if denom else 1.0
    vis_score = 0.6 * f1 + 0.4 * prio_acc

    return {
        "truth_rows": len(truth_pairs),
        "pred_rows_in_scope": len(pred_pairs),
        "true_positives": len(tp_keys),
        "false_positives": len(fp_keys),
        "missing_visits": len(fn_keys),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "priority_accuracy": round(prio_acc, 4),
        "visit_list_score": round(vis_score, 4),
        "fp_examples": fp_keys[:10],
        "fn_examples": fn_keys[:10],
    }
