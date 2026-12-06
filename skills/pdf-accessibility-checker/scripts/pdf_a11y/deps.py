"""Dependency bootstrap that survives locked-down sandboxes without weakening them.

ensure("pypdf") returns the imported module, or None if it cannot be imported or installed.

Guardrails
  * PDF_A11Y_NO_INSTALL=1 disables all automatic installs (use pre-installed or vendored packages).
  * Versions are constrained to ranges this skill was tested with (see SPECS).
  * Install strategies, tried in order, each with timeout, never interactive:
      1. pip install                      2. pip install --user
      3. pip install --target <per-user cache>
      4. pip install --break-system-packages   ONLY if PDF_A11Y_ALLOW_SYSTEM_INSTALL=1 (it modifies system Python)
  * The per-user cache (default ~/.cache/pdf-a11y-skill/deps, override PDF_A11Y_DEPS) is only put on sys.path
    if it is owned by the current user and not group/world-writable, so another local user cannot plant code.
Offline sandboxes: pre-install the packages or place them in scripts/vendor/.
"""
from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path

from . import guard

HERE = Path(__file__).resolve().parent
VENDOR = HERE.parent / "vendor"  # scripts/vendor when run from the skill folder
CACHE = Path(os.environ.get("PDF_A11Y_DEPS") or Path.home() / ".cache" / "pdf-a11y-skill" / "deps")
SPECS = {"pypdf": "pypdf>=4,<8", "pypdfium2": "pypdfium2>=4,<6", "pillow": "pillow>=10"}
LAST_ERROR = {}


def _trusted_dir(p: Path) -> bool:
    return p.is_dir() and guard.owned_and_private(p)


def _add_paths():
    for p in (VENDOR, CACHE):
        if str(p) not in sys.path and _trusted_dir(p):
            sys.path.append(str(p))


_add_paths()


def _pip(args):
    env = dict(os.environ, PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_NO_INPUT="1")
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--retries", "1", "--timeout", "15", *args],
                           capture_output=True, text=True, timeout=180, env=env)
        return r.returncode == 0, (r.stderr or r.stdout or "").strip()[-300:]
    except Exception as exc:  # pip missing, timeout, no permission
        return False, f"{type(exc).__name__}: {exc}"


def ensure(module: str, package: str | None = None):
    package = package or module
    try:
        return importlib.import_module(module)
    except ImportError:
        pass
    if os.environ.get("PDF_A11Y_NO_INSTALL") == "1":
        LAST_ERROR[package] = "automatic installs disabled (PDF_A11Y_NO_INSTALL=1)"
        return None
    spec = SPECS.get(package, package)
    attempts = [[], ["--user"], ["--target", str(CACHE)]]
    if os.environ.get("PDF_A11Y_ALLOW_SYSTEM_INSTALL") == "1":
        attempts.append(["--break-system-packages"])
    for extra in attempts:
        if extra[:1] == ["--target"]:
            try:
                guard.private_dir(CACHE)
            except OSError:
                continue
        ok, err = _pip([*extra, spec])
        if not ok:
            LAST_ERROR[package] = err
            continue
        _add_paths()
        importlib.invalidate_caches()
        try:
            return importlib.import_module(module)
        except ImportError:
            continue
    return None


def missing_message(package: str) -> str:
    detail = LAST_ERROR.get(package, "")
    return (f"Required package '{package}' is not installed and could not be installed automatically"
            + (f" ({detail.splitlines()[-1] if detail else 'no details'})" if detail else "")
            + f". Install it (pip install {package}) or place it in {VENDOR}.")
