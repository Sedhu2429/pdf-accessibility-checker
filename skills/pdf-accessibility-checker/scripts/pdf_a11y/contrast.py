"""Colour-contrast check (WCAG 1.4.3) by sampling rendered pixels behind each text run.

Heuristic: renders each page, and for every text run's bounding box takes the most
common colour as background and the colour furthest from it as text colour.
Runs over photos/gradients (many colours) are skipped, not judged.
"""
from __future__ import annotations

import time

SCALE = 2.5
MAX_RUNS = 4000
LARGE_PT = 18.0


def _lum(c):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def ratio(a, b):
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _hex(c):
    return "#%02X%02X%02X" % tuple(c)


def _merge_lines(items):
    """Merge nearby runs on one page into line-level boxes: items = [(bbox, ratio, fg, bg)]."""
    items = sorted(items, key=lambda t: -t[0][3])
    merged = []
    for bb, r, fg, bg in items:
        if merged and abs(merged[-1]["bbox"][3] - bb[3]) < 6 and bb[0] - merged[-1]["bbox"][2] < 40 \
                and merged[-1]["fg"] == fg and merged[-1]["bg"] == bg:
            m = merged[-1]
            m["bbox"] = [min(m["bbox"][0], bb[0]), min(m["bbox"][1], bb[1]), max(m["bbox"][2], bb[2]), max(m["bbox"][3], bb[3])]
            m["ratio"] = min(m["ratio"], r)
        else:
            merged.append({"bbox": list(bb), "ratio": r, "fg": fg, "bg": bg})
    return merged


def analyze(pdf_path, chunks, issue_cap=60, budget_s=90):
    from . import deps
    pdfium = deps.ensure("pypdfium2")
    if pdfium is None or deps.ensure("PIL", "pillow") is None:
        raise RuntimeError(deps.missing_message("pypdfium2 / pillow"))
    deadline = time.monotonic() + budget_s

    pdf = pdfium.PdfDocument(str(pdf_path))
    by_page = {}
    for c in chunks:
        if not c["art"] or True:  # artifacts are visible text too; judge them
            by_page.setdefault(c["page"], []).append(c)

    found, checked, skipped, runs = {}, 0, 0, 0
    worst = None
    for pno, cs in by_page.items():
        if pno >= len(pdf) or runs >= MAX_RUNS or time.monotonic() > deadline:
            break
        page = pdf[pno]
        if page.get_rotation():
            continue
        l, b, r, t = page.get_cropbox()
        img = page.render(scale=SCALE).to_pil().convert("RGB")
        W, H = img.size
        for c in cs:
            if runs >= MAX_RUNS:
                break
            runs += 1
            bx = c["bbox"]
            if len(c["text"].strip()) < 2 or (bx[2] - bx[0]) < 8:
                continue  # too small to sample reliably (clipped glyph edges give false lows)
            bx = [bx[0] - 1.5, bx[1] - 1, bx[2] + 1.5, bx[3] + 1]
            x0, x1 = int((bx[0] - l) * SCALE), int((bx[2] - l) * SCALE)
            y0, y1 = int((t - bx[3]) * SCALE), int((t - bx[1]) * SCALE)
            x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
            if x1 - x0 < 3 or y1 - y0 < 3:
                continue
            cols = img.crop((x0, y0, x1, y1)).getcolors(maxcolors=512)
            if not cols:
                skipped += 1  # photo / gradient background
                continue
            bg = max(cols, key=lambda t: t[0])[1]
            fg = max((c2 for c2 in cols if c2[0] >= 2), key=lambda t: ratio(t[1], bg), default=(0, bg))[1]
            rt = ratio(fg, bg)
            checked += 1
            size = (bx[3] - bx[1]) / 1.1
            need = 3.0 if size >= LARGE_PT else 4.5
            if rt < need - 0.05 and rt > 1.05:  # ~1.0 means no visible text drawn there
                found.setdefault(pno, []).append((bx, rt, fg, bg))
                if worst is None or rt < worst[0]:
                    worst = (rt, fg, bg, pno + 1)

    issues = []
    for pno in sorted(found):
        for m in _merge_lines(found[pno]):
            issues.append({"page": pno + 1, "bbox": m["bbox"],
                           "label": f"Low contrast {m['ratio']:.1f}:1 ({_hex(m['fg'])} on {_hex(m['bg'])})"})
    n_runs = sum(len(v) for v in found.values())
    base = dict(id="sr_contrast", name="Colour contrast (heuristic)", wcag="1.4.3", pdfua="", details=[])
    if issues:
        return [{**base, "status": "fail", "issues": issues[:issue_cap],
                 "message": f"{n_runs} text runs on {len(found)} page(s) are below the WCAG minimum "
                            f"(4.5:1, or 3:1 for large text). Lowest: {worst[0]:.1f}:1, "
                            f"{_hex(worst[1])} on {_hex(worst[2])} (page {worst[3]})."}]
    note = f" {skipped} runs over images/gradients were not judged." if skipped else ""
    if runs >= MAX_RUNS or time.monotonic() > deadline:
        note += " Sampling stopped early (run/time limit); later pages were not checked."
    return [{**base, "status": "pass" if checked else "info", "issues": [],
             "message": (f"{checked} text runs sampled; none below the minimum ratio." if checked
                         else "No text runs could be sampled.") + note}]
