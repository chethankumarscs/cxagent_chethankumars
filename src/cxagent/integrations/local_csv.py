"""Offline connector over local JSON and CSV files.

This is not a toy. It is the path that makes the framework usable on day one: export
your accounts from any system, drop the files in a directory, and the agent works.
It is also what the test suite and the demo run against, so the whole pipeline is
exercised without a single credential.
"""
from __future__ import annotations

import csv
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .base import Connector, ConnectorCapabilities


class LocalCSVConnector(Connector):
    kind = "file"
    name = "csv_local"

    def __init__(self, config: dict[str, Any], secrets=None):
        super().__init__(config, secrets)
        self.path = Path(config.get("path", "./data/samples"))

    def test_connection(self) -> tuple[bool, str]:
        if not self.path.exists():
            return False, f"path '{self.path}' does not exist"
        files = list(self.path.glob("*.json")) + list(self.path.glob("*.csv"))
        return True, f"{len(files)} data file(s) found in {self.path}"

    def capabilities(self) -> ConnectorCapabilities:
        return ConnectorCapabilities(read=["accounts", "documents"], supports_incremental_sync=False)

    def fetch_accounts(self) -> Iterator[dict[str, Any]]:
        accounts_json = self.path / "accounts.json"
        if accounts_json.exists():
            data = json.loads(accounts_json.read_text(encoding="utf-8"))
            for row in data if isinstance(data, list) else data.get("accounts", []):
                yield row
            return
        for csv_file in sorted(self.path.glob("accounts*.csv")):
            with csv_file.open(encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    yield {k: _coerce(v) for k, v in row.items()}

    def fetch_documents(self) -> Iterator[dict[str, Any]]:
        for p in sorted(self.path.rglob("*")):
            if p.is_file() and p.suffix.lower() in {".md", ".txt", ".html"}:
                yield {
                    "source": p.name,
                    "text": p.read_text(encoding="utf-8", errors="replace"),
                    "account_id": _account_from_name(p.name),
                    "path": str(p),
                }


def _coerce(value: str) -> Any:
    if value in ("", None):
        return None
    low = value.strip().lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value


def _account_from_name(filename: str) -> str | None:
    """Convention: files named ACC-XXXX__something.md belong to that account."""
    if "__" in filename and filename.upper().startswith("ACC"):
        return filename.split("__", 1)[0]
    return None
