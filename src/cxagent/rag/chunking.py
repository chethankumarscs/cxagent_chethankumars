"""Structure aware chunking.

Naive fixed size chunking destroys exactly the structure that matters in CX
documents: a contract clause, an SLA table row, a runbook step, a meeting decision.
This chunker splits on document structure first and only falls back to size based
splitting inside an oversized section, and it carries the heading path forward so a
retrieved chunk still knows it came from "MSA > Service Levels > Response Times".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..util.ids import stable_hash

DEFAULT_TARGET_CHARS = 1400
DEFAULT_OVERLAP_CHARS = 180
MIN_CHUNK_CHARS = 120


@dataclass
class Chunk:
    id: str
    document_id: str
    text: str
    ordinal: int
    heading_path: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def contextual_text(self) -> str:
        """Text as embedded: heading path prefixed so isolated chunks keep context."""
        if not self.heading_path:
            return self.text
        return " > ".join(self.heading_path) + "\n" + self.text


_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def chunk_document(
    text: str,
    document_id: str,
    *,
    metadata: dict[str, Any] | None = None,
    target_chars: int = DEFAULT_TARGET_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> list[Chunk]:
    meta = dict(metadata or {})
    sections = _split_sections(text)

    chunks: list[Chunk] = []
    ordinal = 0
    for heading_path, body in sections:
        body = body.strip()
        if len(body) < MIN_CHUNK_CHARS and chunks and not heading_path:
            continue
        for piece in _split_by_size(body, target_chars, overlap_chars):
            if not piece.strip():
                continue
            chunks.append(
                Chunk(
                    id=stable_hash(document_id, ordinal, piece[:200], length=20),
                    document_id=document_id,
                    text=piece.strip(),
                    ordinal=ordinal,
                    heading_path=list(heading_path),
                    metadata=meta,
                )
            )
            ordinal += 1
    if not chunks and text.strip():
        chunks.append(Chunk(stable_hash(document_id, 0, length=20), document_id, text.strip(), 0, [], meta))
    return chunks


def _split_sections(text: str) -> list[tuple[list[str], str]]:
    lines = text.splitlines()
    sections: list[tuple[list[str], str]] = []
    path: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer and "".join(buffer).strip():
            sections.append((list(path), "\n".join(buffer)))
        buffer.clear()

    for line in lines:
        m = _HEADING.match(line)
        if m:
            flush()
            depth = len(m.group(1))
            path = path[: depth - 1]
            while len(path) < depth - 1:
                path.append("")
            path.append(m.group(2).strip())
        else:
            buffer.append(line)
    flush()
    return sections or [([], text)]


def _split_by_size(body: str, target: int, overlap: int) -> list[str]:
    if len(body) <= target:
        return [body]
    paragraphs = re.split(r"\n\s*\n", body)
    out: list[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 2 <= target:
            current = f"{current}\n\n{para}" if current else para
        else:
            if current:
                out.append(current)
                tail = current[-overlap:] if overlap else ""
                current = (tail + "\n\n" + para) if tail else para
            else:
                for i in range(0, len(para), target - overlap):
                    out.append(para[i : i + target])
                current = ""
    if current:
        out.append(current)
    return out
