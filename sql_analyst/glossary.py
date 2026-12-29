import os
from pathlib import Path
from typing import Any

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


DEFAULT_GLOSSARY_PATH = Path(__file__).with_name("glossary.example.yaml")


def load_glossary(path: str | None = None) -> list[dict[str, Any]]:
    """Load business glossary entries from YAML."""
    target = Path(path or os.environ.get("SQL_ANALYST_GLOSSARY", DEFAULT_GLOSSARY_PATH))
    if not target.is_file():
        return []
    text = target.read_text(encoding="utf-8")
    if not HAS_YAML:
        raise ImportError("PyYAML is required to load the business glossary. Install with: pip install pyyaml")
    data = yaml.safe_load(text) or {}
    return data.get("terms") or []


def search_glossary(term: str = "", path: str | None = None) -> list[dict[str, Any]]:
    """Return glossary terms matching the given query (case-insensitive)."""
    entries = load_glossary(path)
    if not term.strip():
        return entries
    q = term.strip().lower()
    return [
        e
        for e in entries
        if q in str(e.get("name", "")).lower()
        or q in str(e.get("definition", "")).lower()
        or any(q in str(s).lower() for s in (e.get("synonyms") or []))
    ]
