"""Reusable filename, date regex, scan-skip, and folder lookup helpers (Python 3.9+ stdlib only)."""
from __future__ import annotations

import re
import unicodedata

# Common internal, backup, VCS, and dependency directory names to prune during os.walk
SKIP_SCAN_DIRS = frozenset({
    "backups", ".backups", ".azu-backups", ".git", "__pycache__", "node_modules",
})

# Standard ISO / slash-delimited date patterns
RE_DATE_ISO = re.compile(r"^\d{4}[-/]\d{2}[-/]\d{2}$")
RE_DATE_YMD = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")

# Protected original-image stem marker (_ori, _ori2, _ori-v2; avoids matching origin/original)
RE_ORI_STEM = re.compile(r"_ori(?:$|[^a-z])")

# Numeric folder sort prefix (e.g. 01_demo -> (1, 'demo'), -2_pin -> (-2, 'pin'))
RE_FOLDER_META = re.compile(r"^(-?\d+)_+(.*)$")

# Bracket prefix code (e.g. [01_demo] Title)
RE_BRACKET_PREFIX = re.compile(r"^\[([^\]]+)\]\s*(.*)$")


def is_ori_stem(stem: str) -> bool:
    """Return True if a filename stem (without extension) carries a protected _ori marker."""
    return bool(RE_ORI_STEM.search(str(stem or "").lower()))


def parse_folder_meta(folder_name: str) -> tuple[int, str]:
    """Parse numeric folder sort prefix into (order, clean_id); defaults order to 999."""
    match = RE_FOLDER_META.match(folder_name)
    return (int(match.group(1)), match.group(2)) if match else (999, folder_name)


def parse_folder_id(folder_name: str) -> str:
    """Strip leading numeric sort prefix from a folder name."""
    return parse_folder_meta(folder_name)[1]


def normalize_lookup_text(value: object) -> str:
    """NFKC-normalize, strip whitespace, and casefold text for fuzzy folder/keyword matching."""
    return unicodedata.normalize("NFKC", str(value)).strip().casefold()


def folder_lookup_terms(name: str) -> set[str]:
    """Expand normalized alias tokens from a folder name (bracket code + numeric prefix)."""
    text = normalize_lookup_text(name)
    terms = {text}
    bracket = RE_BRACKET_PREFIX.match(text)
    code = bracket[1] if bracket else text
    terms.add(code)
    if bracket and bracket[2]:
        terms.add(bracket[2])
    numbered = RE_FOLDER_META.match(code)
    if numbered:
        terms.update((numbered[1], str(int(numbered[1])), numbered[2]))
    return terms - {""}
