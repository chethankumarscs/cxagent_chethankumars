"""YAML loading with environment variable interpolation and a safe fallback.

`${VAR}` in any string value is replaced from the environment at load time, so
configuration files can reference secrets by name without ever containing them.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

_ENV_PAT = re.compile(r"\$\{([A-Z0-9_]+)\}")


def _interpolate(value: Any) -> Any:
    if isinstance(value, str):
        return _ENV_PAT.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: _interpolate(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_interpolate(v) for v in value]
    return value


def load(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"config file not found: {p}")
    text = p.read_text(encoding="utf-8")
    if p.suffix == ".json":
        data = json.loads(_strip_json_comments(text))
    else:
        try:
            import yaml  # type: ignore
        except ImportError as e:  # pragma: no cover
            raise RuntimeError(
                "PyYAML is required to read .yaml config. Install it, or convert the file to JSON."
            ) from e
        data = yaml.safe_load(text) or {}
    return _interpolate(data)


def _strip_json_comments(text: str) -> str:
    """Allow `$comment` keys; this just guards against accidental // lines."""
    return "\n".join(line for line in text.splitlines() if not line.strip().startswith("//"))
