"""Protocol Markdown parser for the 9 Chandrapuri healthcare protocol documents.

Extracts all numbered leaf sections (### XXX-N.M) while preserving:
- Exact section_id, title, group_id, group_title, source_doc, doc_title
- Original Markdown text including tables, thresholds, bullet points, units
- Document-level disclaimer and Sources section
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

from config import PROTOCOLS_DIR

_DOC_TITLE_RE = re.compile(r"^#\s+(.+)$")
_GROUP_RE = re.compile(r"^##\s+([A-Z]{2,4}-\d+)\s+(.+)$")
_LEAF_RE = re.compile(r"^###\s+([A-Z]{2,4}-\d+\.\d+)\s+(.+)$")
_SOURCES_RE = re.compile(r"^##\s+Sources\s*$")


@dataclass(frozen=True)
class ProtocolSection:
    section_id: str
    title: str
    group_id: str
    group_title: str
    doc_code: str
    doc_title: str
    source_doc: str
    content: str
    disclaimer: str
    sources_text: str

    def to_dict(self) -> dict:
        return asdict(self)


def parse_protocol_file(path: Path) -> list[ProtocolSection]:
    """Parse a single protocol Markdown file into its numbered leaf sections."""
    lines = path.read_text(encoding="utf-8").splitlines()
    parts = path.stem.split("_")
    doc_code = parts[1].upper() if len(parts) > 1 and parts[0].isdigit() else parts[0].upper()
    doc_title = ""
    disclaimer_lines: list[str] = []
    sources_lines: list[str] = []

    current_group_id = ""
    current_group_title = ""
    in_sources = False
    before_first_group = True

    raw_leaves: list[dict] = []
    current_leaf: dict | None = None

    for line in lines:
        if not doc_title:
            m_doc = _DOC_TITLE_RE.match(line)
            if m_doc:
                doc_title = m_doc.group(1).strip()
                continue

        if _SOURCES_RE.match(line):
            in_sources = True
            current_leaf = None
            continue

        if in_sources:
            sources_lines.append(line)
            continue

        m_grp = _GROUP_RE.match(line)
        if m_grp:
            before_first_group = False
            current_leaf = None
            current_group_id = m_grp.group(1).strip()
            current_group_title = m_grp.group(2).strip()
            continue

        m_leaf = _LEAF_RE.match(line)
        if m_leaf:
            before_first_group = False
            current_leaf = {
                "section_id": m_leaf.group(1).strip(),
                "title": m_leaf.group(2).strip(),
                "group_id": current_group_id,
                "group_title": current_group_title,
                "lines": [line],
            }
            raw_leaves.append(current_leaf)
            continue

        if before_first_group and line.strip().startswith(">"):
            disclaimer_lines.append(line.strip())
        elif current_leaf is not None:
            current_leaf["lines"].append(line)

    disclaimer = "\n".join(disclaimer_lines).strip()
    sources_text = "\n".join(sources_lines).strip()

    sections: list[ProtocolSection] = []
    for item in raw_leaves:
        body = "\n".join(item["lines"]).strip()
        sections.append(
            ProtocolSection(
                section_id=item["section_id"],
                title=item["title"],
                group_id=item["group_id"],
                group_title=item["group_title"],
                doc_code=doc_code,
                doc_title=doc_title,
                source_doc=path.name,
                content=body,
                disclaimer=disclaimer,
                sources_text=sources_text,
            )
        )
    return sections


def parse_all_protocols(protocols_dir: Path | None = None) -> list[ProtocolSection]:
    """Parse all protocol Markdown files sorted by filename."""
    pdir = protocols_dir or PROTOCOLS_DIR
    all_sections: list[ProtocolSection] = []
    for path in sorted(pdir.glob("*.md")):
        all_sections.extend(parse_protocol_file(path))
    return all_sections


def validate_parsed_sections(sections: list[ProtocolSection]) -> dict:
    """Return a validation summary checking count (107) and uniqueness of leaf IDs."""
    ids = [s.section_id for s in sections]
    seen: set[str] = set()
    duplicates: list[str] = []
    for sid in ids:
        if sid in seen:
            duplicates.append(sid)
        seen.add(sid)
    by_doc: dict[str, int] = {}
    for s in sections:
        by_doc[s.source_doc] = by_doc.get(s.source_doc, 0) + 1
    return {
        "total_documents": len(by_doc),
        "total_leaf_sections": len(sections),
        "unique_ids": len(seen),
        "duplicate_ids": duplicates,
        "by_document": by_doc,
        "valid": len(sections) == 107 and len(duplicates) == 0 and len(by_doc) == 9,
    }
