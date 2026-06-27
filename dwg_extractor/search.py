"""Wrapper around LibreDWG CLI tools for searching DWG files."""

import re
import subprocess
from pathlib import Path


def search_text(dwg_path: str | Path, keyword: str) -> list[dict]:
    """Run dwggrep -t -i keyword dwg_path, return parsed results.

    Each result dict: {"type": "ATTRIB"|"TEXT"|"MTEXT", "value": str}
    """
    result = subprocess.run(
        ["dwggrep", "-t", "-i", keyword, str(dwg_path)],
        capture_output=True, text=True,
    )
    items: list[dict] = []
    for line in result.stdout.strip().split("\n"):
        if not line.strip():
            continue
        match = re.match(
            r".*?\.dwg\s+(ATTRIB|TEXT|MTEXT)\s+\d+:\s+(.+)", line
        )
        if match:
            entity_type = match.group(1)
            text = match.group(2).strip()
            text = _clean_mtext(text)
            items.append({"type": entity_type, "value": text})
    return items


def search_exact(dwg_path: str | Path, pattern: str) -> list[str]:
    """Run dwggrep pattern dwg_path for exact model number matching.

    Returns list of raw matching TEXT lines (deduplicated).
    """
    result = subprocess.run(
        ["dwggrep", pattern, str(dwg_path)],
        capture_output=True, text=True,
    )
    lines: list[str] = []
    seen: set[str] = set()
    for line in result.stdout.strip().split("\n"):
        if line.strip() and "TEXT" in line:
            match = re.match(r".*?\.dwg\s+\w+\s+\d+:\s+(.+)", line)
            if match:
                text = _clean_mtext(match.group(1).strip())
                if text not in seen:
                    seen.add(text)
                    lines.append(text)
    return lines


def get_layers(dwg_path: str | Path) -> list[str]:
    """Run dwglayers dwg_path, return layer name list."""
    result = subprocess.run(
        ["dwglayers", str(dwg_path)],
        capture_output=True, text=True,
    )
    return [
        line.strip()
        for line in result.stdout.strip().split("\n")
        if line.strip()
    ]


def verify_dwg(dwg_path: str | Path) -> bool:
    """Check that the file is a valid AutoCAD DWG."""
    result = subprocess.run(
        ["file", str(dwg_path)],
        capture_output=True, text=True,
    )
    return "DWG" in result.stdout and "AutoCAD" in result.stdout


def _clean_mtext(text: str) -> str:
    """Remove AutoCAD MTEXT formatting codes."""
    text = re.sub(r"\\[fF][^;]*;", "", text)
    text = re.sub(r"\\P", " ", text)
    text = re.sub(r"\{|\}", "", text)
    text = re.sub(r"\\[a-zA-Z]+", "", text)
    return text.strip()
