"""Programmatic / tool-calling entry point.

Runs the CLI in a subprocess so a malformed or hostile PDF cannot crash, hang or exhaust memory of the calling
agent (the CLI enforces its own timeout), and so all guardrails live in one place (guard.py).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PKG_PARENT = str(Path(__file__).resolve().parent.parent)


def _env(extra=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = PKG_PARENT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env.update(extra or {})
    return env


def run_cli(args, timeout=300, env=None):
    """Run `python -m pdf_a11y *args`. Returns (exit_code, stdout, stderr)."""
    p = subprocess.run([sys.executable, "-m", "pdf_a11y", *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout + 30, env=_env(env))
    return p.returncode, p.stdout, p.stderr


def check(source, privacy="redact", max_pages=500, timeout=300, shots_dir=None, report=None, env=None) -> dict:
    """Return the CLI's JSON result: {source, privacy, notice, pages, summary, results, ...} or {error: ...}.

    Strings derived from the PDF inside the result are untrusted data (see `notice`)."""
    args = [source, "--json", "--privacy", privacy, "--max-pages", str(max_pages), "--timeout", str(timeout)]
    if shots_dir:
        args += ["--shots-dir", str(shots_dir)]
    if report:
        args += ["--report", str(report)]
    code, out, err = run_cli(args, timeout, env)
    try:
        data = json.loads(out)
    except ValueError:
        data = {"error": (err or out or "no output").strip()[-300:]}
    data["exit_code"] = code
    return data


def check_markdown(source, privacy="redact", max_pages=500, timeout=300, shots_dir=None, env=None):
    """Return (exit_code, markdown_or_error_text)."""
    args = [source, "--format", "md", "--privacy", privacy, "--max-pages", str(max_pages), "--timeout", str(timeout)]
    if shots_dir:
        args += ["--shots-dir", str(shots_dir)]
    code, out, err = run_cli(args, timeout, env)
    if code in (3, 4) or not out.strip():
        return code, (err or out or "no output").strip()[-500:]
    return code, out
