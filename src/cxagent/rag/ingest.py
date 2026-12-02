"""Document ingestion pipeline.

Stages: load -> parse -> classify -> PII policy -> injection scan -> chunk -> embed
-> store -> audit. Every stage is observable and every document lands with
provenance: where it came from, when, who authorised it, how authoritative it is.

Supported inputs out of the box: markdown, plain text, JSON, CSV, HTML, and any
source a connector normalises into those. PDF and DOCX are handled when the optional
extras are installed, and degrade with a clear message when they are not.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..governance.audit import AuditLog
from ..governance.injection import InjectionScanner
from ..governance.pii import PIIScanner
from ..util.clock import iso
from ..util.ids import stable_hash
from ..util.log import get_logger
from .chunking import chunk_document
from .store import VectorStore

log = get_logger("rag.ingest")

DOC_TYPE_HINTS = {
    "contract": 5, "msa": 5, "sow": 5, "order_form": 5, "policy": 4, "runbook": 4,
    "product_doc": 4, "qbr": 4, "success_plan": 4, "meeting_notes": 3, "email": 3,
    "ticket": 3, "crm_note": 3, "transcript": 3, "chat": 2, "unknown": 3,
}


@dataclass
class IngestReport:
    document_id: str
    source: str
    chunks: int = 0
    doc_type: str = "unknown"
    authority: int = 3
    pii_found: list[str] = field(default_factory=list)
    injection_flags: list[str] = field(default_factory=list)
    skipped: bool = False
    reason: str = ""


class Ingestor:
    def __init__(
        self,
        store: VectorStore,
        embedder,
        *,
        tenant_id: str,
        audit: AuditLog | None = None,
        pii_mode: str = "detect",
    ):
        self.store = store
        self.embedder = embedder
        self.tenant_id = tenant_id
        self.audit = audit
        self.pii = PIIScanner(pii_mode)
        self.injection = InjectionScanner()

    # ------------------------------------------------------------------ public
    def ingest_file(self, path: str | Path, *, account_id: str | None = None, **meta: Any) -> IngestReport:
        p = Path(path)
        text = self._parse(p)
        return self.ingest_text(
            text,
            source=str(p.name),
            document_id=meta.pop("document_id", stable_hash(str(p.resolve()), length=20)),
            account_id=account_id,
            **meta,
        )

    def ingest_directory(self, directory: str | Path, *, account_id: str | None = None, **meta: Any) -> list[IngestReport]:
        reports = []
        for p in sorted(Path(directory).rglob("*")):
            if p.is_file() and p.suffix.lower() in {".md", ".txt", ".json", ".csv", ".html", ".htm", ".pdf", ".docx"}:
                try:
                    reports.append(self.ingest_file(p, account_id=account_id, **meta))
                except Exception as e:  # noqa: BLE001
                    log.error("failed to ingest %s: %s", p.name, str(e)[:160])
                    reports.append(IngestReport(stable_hash(str(p), length=20), p.name, skipped=True, reason=str(e)[:160]))
        return reports

    def ingest_text(
        self,
        text: str,
        *,
        source: str,
        document_id: str | None = None,
        account_id: str | None = None,
        doc_type: str | None = None,
        authority: int | None = None,
        effective_date: str | None = None,
        **extra: Any,
    ) -> IngestReport:
        doc_id = document_id or stable_hash(source, text[:500], length=20)
        dtype = doc_type or _classify(source, text)
        auth = authority if authority is not None else DOC_TYPE_HINTS.get(dtype, 3)

        report = IngestReport(doc_id, source, doc_type=dtype, authority=auth)

        if not text or not text.strip():
            report.skipped, report.reason = True, "empty document"
            return report

        flagged, findings = self.injection.assess(text, source)
        if flagged:
            report.injection_flags = sorted({f.category for f in findings})

        clean, pii_matches = self.pii.apply_policy(text)
        report.pii_found = sorted({m.kind for m in pii_matches})

        metadata = {
            "source": source,
            "account_id": account_id,
            "doc_type": dtype,
            "authority": auth,
            "effective_date": effective_date,
            "ingested_at": iso(),
            "injection_flags": report.injection_flags,
            **extra,
        }

        chunks = chunk_document(clean, doc_id, metadata=metadata)
        vectors = self.embedder.embed([c.contextual_text for c in chunks])
        self.store.upsert(chunks, vectors, tenant_id=self.tenant_id)
        report.chunks = len(chunks)

        if self.audit:
            self.audit.record(
                tenant_id=self.tenant_id, actor="ingestor", event_type="knowledge_ingest",
                outcome="success", account_id=account_id,
                detail={"document_id": doc_id, "source": source, "chunks": len(chunks),
                        "doc_type": dtype, "pii": report.pii_found, "injection": report.injection_flags},
            )
        log.info("ingested %s as %s: %d chunks", source, dtype, len(chunks))
        return report

    # ------------------------------------------------------------------ parsing
    def _parse(self, path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix in {".md", ".txt"}:
            return path.read_text(encoding="utf-8", errors="replace")
        if suffix == ".json":
            return _json_to_text(json.loads(path.read_text(encoding="utf-8")))
        if suffix == ".csv":
            return _csv_to_text(path.read_text(encoding="utf-8", errors="replace"))
        if suffix in {".html", ".htm"}:
            return _html_to_text(path.read_text(encoding="utf-8", errors="replace"))
        if suffix == ".pdf":
            return _pdf_to_text(path)
        if suffix == ".docx":
            return _docx_to_text(path)
        raise ValueError(f"unsupported file type '{suffix}'. Convert to markdown, text, CSV or JSON first.")


def _classify(source: str, text: str) -> str:
    s = source.lower()
    head = text[:1500].lower()
    rules = [
        ("contract", ("msa", "master service", "agreement", "order form", "terms and conditions")),
        ("sow", ("statement of work", "sow")),
        ("qbr", ("quarterly business review", "qbr", "ebr", "executive business review")),
        ("success_plan", ("success plan", "mutual action plan", "map ")),
        ("runbook", ("runbook", "sop", "standard operating")),
        ("ticket", ("ticket", "incident", "case #", "severity")),
        ("transcript", ("transcript", "speaker 1", "[00:")),
        ("meeting_notes", ("meeting notes", "minutes", "attendees")),
        ("email", ("subject:", "from:", "to:")),
        ("product_doc", ("release notes", "api reference", "user guide", "documentation")),
    ]
    for dtype, needles in rules:
        if any(n in s or n in head for n in needles):
            return dtype
    return "unknown"


def _json_to_text(data: Any, prefix: str = "") -> str:
    lines: list[str] = []
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                lines.append(f"\n## {prefix}{k}")
                lines.append(_json_to_text(v, prefix=f"{prefix}{k}."))
            else:
                lines.append(f"{k}: {v}")
    elif isinstance(data, list):
        for i, item in enumerate(data):
            lines.append(_json_to_text(item, prefix=f"{prefix}[{i}]."))
    else:
        lines.append(str(data))
    return "\n".join(lines)


def _csv_to_text(raw: str) -> str:
    reader = csv.DictReader(io.StringIO(raw))
    lines = []
    for i, row in enumerate(reader):
        pairs = ", ".join(f"{k}: {v}" for k, v in row.items() if v not in (None, ""))
        lines.append(f"Row {i + 1}. {pairs}")
    return "\n".join(lines)


def _html_to_text(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", text)
    text = re.sub(r"(?i)<h([1-6])[^>]*>", lambda m: "\n" + "#" * int(m.group(1)) + " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;?", " ", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def _pdf_to_text(path: Path) -> str:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as e:
        raise RuntimeError(
            "PDF ingestion needs the 'documents' extra: pip install 'cx-agent-os[documents]'"
        ) from e
    reader = PdfReader(str(path))
    return "\n\n".join(f"## Page {i+1}\n{(p.extract_text() or '').strip()}" for i, p in enumerate(reader.pages))


def _docx_to_text(path: Path) -> str:
    try:
        import docx  # type: ignore
    except ImportError as e:
        raise RuntimeError(
            "DOCX ingestion needs the 'documents' extra: pip install 'cx-agent-os[documents]'"
        ) from e
    d = docx.Document(str(path))
    parts = []
    for para in d.paragraphs:
        if not para.text.strip():
            continue
        style = (para.style.name or "").lower()
        if style.startswith("heading"):
            level = "".join(ch for ch in style if ch.isdigit()) or "2"
            parts.append(f"{'#' * int(level)} {para.text.strip()}")
        else:
            parts.append(para.text.strip())
    for table in d.tables:
        for row in table.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)
