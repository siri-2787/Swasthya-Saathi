"""Local protocol section store supporting official + Admin-approved custom protocols."""

from __future__ import annotations

import json
from pathlib import Path

from config import PROTOCOLS_DIR
from .protocol_parser import ProtocolSection, parse_all_protocols, validate_parsed_sections


class ProtocolStore:
    """In-memory store of the 107 official leaf sections plus Admin-approved custom protocols."""

    def __init__(self, protocols_dir: Path | None = None):
        self.protocols_dir = protocols_dir or PROTOCOLS_DIR
        self.base_sections: list[ProtocolSection] = parse_all_protocols(self.protocols_dir)
        self.custom_sections: list[ProtocolSection] = []
        self.custom_metadata: dict[str, dict] = {}
        self.sections: list[ProtocolSection] = list(self.base_sections)
        self.by_id: dict[str, ProtocolSection] = {s.section_id: s for s in self.sections}
        self.validation: dict = validate_parsed_sections(self.base_sections)

    def sync_approved_protocols(self, approved_rows: list[dict]) -> None:
        """Replace custom sections with active Admin-approved protocols (never pending/rejected)."""
        custom: list[ProtocolSection] = []
        meta: dict[str, dict] = {}
        seen_ids = {s.section_id for s in self.base_sections}
        for row in approved_rows:
            if not row.get("is_active", 1):
                continue
            pid = str(row["protocol_id"]).strip()
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)
            ver = int(row.get("current_version", 1))
            src_ref = str(row.get("source_reference", "")).strip()
            needs_ver = bool(row.get("needs_clinical_verification", 1))
            sec = ProtocolSection(
                section_id=pid,
                title=f"{row['title']} (v{ver})",
                group_id="EXT-1",
                group_title=f"Approved Community Extension — {row['category']}",
                doc_code="EXT",
                doc_title=f"Approved Extension ({row['category']})",
                source_doc=f"Approved Extension v{ver} | Source: {src_ref}",
                content=f"### {pid} {row['title']}\n{row['content']}\n\nSource: {src_ref}",
                disclaimer=(
                    "Admin-approved demo protocol extension. Requires formal medical verification before clinical use."
                    if needs_ver
                    else "Verified protocol extension."
                ),
                sources_text=src_ref,
            )
            custom.append(sec)
            meta[pid] = dict(row)

        self.custom_sections = custom
        self.custom_metadata = meta
        self.sections = list(self.base_sections) + self.custom_sections
        self.by_id = {s.section_id: s for s in self.sections}

    def get(self, section_id: str) -> ProtocolSection | None:
        return self.by_id.get(section_id)

    def get_custom_meta(self, section_id: str) -> dict | None:
        return self.custom_metadata.get(section_id)

    def all_ids(self) -> set[str]:
        return set(self.by_id.keys())

    def save_index_json(self, out_path: Path) -> None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "validation": self.validation,
            "official_count": len(self.base_sections),
            "approved_custom_count": len(self.custom_sections),
            "sections": [s.to_dict() for s in self.sections],
        }
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
