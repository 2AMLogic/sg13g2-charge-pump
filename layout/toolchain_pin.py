"""Shared klt capability check for every layout/ runner (see toolchain.json)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

PIN_FILE = Path(__file__).resolve().parent / "toolchain.json"


class ToolchainError(RuntimeError):
    pass


def load_pin() -> dict:
    return json.loads(PIN_FILE.read_text())


def check(klt: list[str]) -> str:
    """Fail loudly if ``klt`` lacks a required command; return its version line."""
    pin = load_pin()
    help_text = subprocess.run([*klt, "--help"], capture_output=True, text=True, check=True).stdout
    commands = set(re.findall(r"^    ([a-z][a-z0-9-]*)", help_text, re.MULTILINE))
    missing = [c for c in pin["klt_required_commands"] if c not in commands]
    if missing:
        raise ToolchainError(
            f"klt is missing command(s) {', '.join(missing)}; "
            f"use: uvx --from '{pin['klt_install']}' klt"
        )
    return subprocess.run([*klt, "--version"], capture_output=True, text=True, check=True).stdout.strip()
