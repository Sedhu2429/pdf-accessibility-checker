"""Text-first outputs for agents without a browser: a Markdown report and optional PNG screenshot files.

Only the standard library is needed for the Markdown report. PNG export needs pypdfium2 + pillow
and is skipped (with a note) when they are unavailable.
"""
from __future__ import annotations

import base64
import datetime
from pathlib import Path

ORDER = {"fail": 0, "warn": 1, "manual": 2, "info": 3, "pass": 4}
ICON = {"fail": "FAIL", "warn": "WARN", "pass": "PASS", "info": "INFO", "manual": "MANUAL"}


def position(bbox, page_box):
    """Plain-language location of bbox within the page, e.g. 'bottom centre'."""
    if not bbox:
        return "whole page"
    if not page_box:
        return "location in JSON output"
    l, b, r, t = page_box
    w, h = (r - l) or 1, (t - b) or 1
    cx = ((bbox[0] + bbox[2]) / 2 - l) / w
    cy = ((bbox[1] + bbox[3]) / 2 - b) / h
    v = "top" if cy > 0.66 else "bottom" if cy < 0.33 else "middle"
    hz = "left" if cx < 0.33 else "right" if cx > 0.66 else "centre"
    return "centre of the page" if (v, hz) == ("middle", "centre") else f"{v} {hz}"


def write_shots(pdf_path, results, shots_dir, per_check=5, max_shots=30):
    import guard
    """Write PNG screenshots of issues. Returns (files, note); files = [{id,page,label,path}]."""
    try:
        import report
        rend = report.Renderer(pdf_path)
    except Exception as exc:
        return [], f"Screenshots unavailable ({type(exc).__name__}: {exc})."
    out_dir = Path(shots_dir)
    guard.private_dir(out_dir)
    files, n = [], 0
    for r in sorted(results, key=lambda r: ORDER[r["status"]]):
        if r["status"] not in ("fail", "warn"):
            continue
        issues = r.get("issues") or []
        by_page = {}
        for it in issues:
            by_page.setdefault(it["page"], []).append(it["bbox"])
        for idx, it in enumerate(issues[:per_check]):
            if n >= max_shots:
                return files, ""
            try:
                b64 = rend.shot(it["page"], it["bbox"], by_page[it["page"]])
            except Exception:
                b64 = None
            if not b64:
                continue
            n += 1
            p = out_dir / f"issue-{n:02d}-{r['id']}-p{it['page']}.png"
            try:
                guard.write_private(p, base64.b64decode(b64), marker=b"PNG")
            except guard.GuardError:
                n -= 1
                continue
            files.append({"id": r["id"], "index": idx, "page": it["page"], "label": it["label"], "path": str(p)})
    return files, ""


def build_markdown(source, npages, results, transcript, skill_dir, page_boxes=None,
                   per_check=5, shots=None, shots_note="", privacy="redact"):
    from report import load_fixes  # stdlib-only import at module level
    from guard import md_escape as esc, NOTICE
    fixes = load_fixes(Path(skill_dir))
    page_boxes = page_boxes or {}
    shots = shots or []
    shot_by_idx = {(s["id"], s["index"]): s["path"] for s in shots}
    counts = {k: 0 for k in ICON}
    for r in results:
        counts[r["status"]] += 1
    verdict = ("Automated checks found blocking problems." if counts["fail"] else
               "No failures, but warnings need review." if counts["warn"] else
               "Passed the automated checks (this is not proof of full accessibility).")
    L = ["# PDF accessibility report", "",
         f"> Confidential: contains text from the analysed document (privacy mode: {privacy}). {NOTICE}", "",
         f"- Source: {esc(source)}", f"- Pages: {npages}", f"- Date: {datetime.date.today().isoformat()}",
         f"- Standards: WCAG 2.2 AA, PDF/UA-1, screen-reader simulation",
         f"- Result: **{verdict}** ({counts['fail']} fail, {counts['warn']} warn, {counts['pass']} pass, {counts['info']} info)", ""]
    ordered = sorted(results, key=lambda r: ORDER[r["status"]])
    for status, title in (("fail", "Failures"), ("warn", "Warnings")):
        items = [r for r in ordered if r["status"] == status]
        if not items:
            continue
        L += [f"## {title}", ""]
        for r in items:
            refs = ", ".join(x for x in (f"WCAG {r['wcag']}" if r["wcag"] else "", f"PDF/UA {r['pdfua']}" if r["pdfua"] else "") if x)
            L += [f"### {r['name']}", esc(r["message"]), ""]
            if refs:
                L.append(f"- Standards: {refs}")
            if r["id"] in fixes:
                L.append(f"- Fix: {fixes[r['id']]}")
            for d in r["details"][:6]:
                L.append(f"- Detail: {esc(d)}")
            issues = r.get("issues") or []
            if issues:
                L.append("- Where:")
                for idx, it in enumerate(issues[:per_check]):
                    loc = f"page {it['page']}, {position(it['bbox'], page_boxes.get(it['page']))}"
                    img = shot_by_idx.get((r["id"], idx))
                    L.append(f"  - {loc}: {esc(it['label'])}" + (f" ([screenshot]({img}))" if img else ""))
                if len(issues) > per_check:
                    L.append(f"  - ...and {len(issues) - per_check} more (run with --json for all locations)")
            else:
                L.append("- Where: document-level (applies to the whole file)")
            L.append("")
    if shots_note:
        L += [f"_{shots_note}_", ""]
    passed = [r for r in ordered if r["status"] == "pass"]
    if passed:
        L += ["## Passed", ""] + [f"- {r['name']}: {esc(r['message'])}" for r in passed] + [""]
    info = [r for r in ordered if r["status"] == "info"]
    if info:
        L += ["## Informational", ""] + [f"- {r['name']}: {esc(r['message'])}" for r in info] + [""]
    if transcript:
        L += ["## Screen reader preview (first 20 items, tag order)", ""]
        L += [f"- p{t['page']} [{esc(t['role'])}] {esc(t['text'])}" for t in transcript[:20]] + [""]
    for r in ordered:
        if r["status"] == "manual":
            L += ["## Needs human review", r["message"], ""]
    return "\n".join(L)
