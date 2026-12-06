"""HTML report with page screenshots that highlight each issue (used by check_pdf.py --report)."""
from __future__ import annotations

import base64
import datetime
import html
import io
import re
from pathlib import Path

SCALE = 1.6
ORDER = {"fail": 0, "warn": 1, "manual": 2, "info": 3, "pass": 4}
BADGE = {"fail": "FAIL", "warn": "WARN", "pass": "PASS", "info": "INFO", "manual": "MANUAL"}


def _need(mod, pkg):
    import deps
    m = deps.ensure(mod, pkg)
    if m is None:
        raise RuntimeError(deps.missing_message(pkg))
    return m


def load_fixes(skill_dir: Path) -> dict:
    fixes, cur = {}, None
    p = skill_dir / "references" / "checks.md"
    if not p.exists():
        return fixes
    for line in p.read_text(encoding="utf-8").splitlines():
        m = re.match(r"##\s+(\w+)", line)
        if m:
            cur = m.group(1)
        elif cur and line.startswith("Fix:"):
            fixes[cur] = line[4:].strip()
    return fixes


class Renderer:
    def __init__(self, pdf_path):
        pdfium = _need("pypdfium2", "pypdfium2")
        _need("PIL", "pillow")
        self.pdf = pdfium.PdfDocument(str(pdf_path))
        self.cache = {}

    def page_image(self, i):
        if i not in self.cache:
            if len(self.cache) > 6:
                self.cache.clear()
            page = self.pdf[i]
            img = page.render(scale=SCALE).to_pil().convert("RGB")
            self.cache[i] = (img, page.get_cropbox(), page.get_rotation())
        return self.cache[i]

    def shot(self, page1, bbox, others):
        """PNG (base64) of a band around bbox with bbox in red and `others` in orange."""
        from PIL import ImageDraw
        i = page1 - 1
        if i >= len(self.pdf):
            return None
        img, (l, b, r, t), rot = self.page_image(i)
        img = img.copy()
        W, H = img.size
        if not bbox or rot:
            return self._png(img.resize((int(W * 0.7), int(H * 0.7))))
        d = ImageDraw.Draw(img)

        def px(bx):
            return [(bx[0] - l) * SCALE, (t - bx[3]) * SCALE, (bx[2] - l) * SCALE, (t - bx[1]) * SCALE]

        for o in others:
            if o is not bbox and o:
                x0, y0, x1, y1 = px(o)
                d.rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], outline=(255, 140, 0), width=2)
        x0, y0, x1, y1 = px(bbox)
        d.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], outline=(220, 0, 0), width=4)
        pad = 60 * SCALE
        top = max(0, y0 - pad)
        bot = min(H, max(y1 + pad, top + 220 * SCALE))
        top = max(0, min(top, bot - 220 * SCALE))
        return self._png(img.crop((0, int(top), W, int(bot))))

    @staticmethod
    def _png(img):
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode()


CSS = """
body{font:16px/1.5 system-ui,Segoe UI,Arial,sans-serif;max-width:1000px;margin:0 auto;padding:24px;color:#1a1a1a;background:#fff}
h1{font-size:1.7rem;margin:0 0 4px}h2{font-size:1.3rem;margin-top:2rem;border-bottom:2px solid #ddd;padding-bottom:4px}
h3{font-size:1.1rem;margin:0}
.meta{color:#555;margin-bottom:16px;word-break:break-all}
.sum{display:flex;gap:12px;flex-wrap:wrap;margin:12px 0}
.sum div{border:1px solid #ccc;border-radius:8px;padding:8px 16px;text-align:center}
.sum b{display:block;font-size:1.6rem}
.badge{display:inline-block;font:700 .75rem/1 monospace;padding:4px 7px;border-radius:4px;color:#fff;margin-right:8px;vertical-align:middle}
.fail{background:#b00020}.warn{background:#8a5300}.pass{background:#1b6e2d}.info{background:#44546a}.manual{background:#5b3a8a}
.check{border:1px solid #ccc;border-left-width:6px;border-radius:6px;padding:12px 16px;margin:14px 0}
.check.fail{border-left-color:#b00020;background:#fff}.check.warn{border-left-color:#8a5300;background:#fff}
.check.pass,.check.info,.check.manual{border-left-color:#999;background:#fff}
.refs{color:#555;font-size:.9rem}.fix{background:#eef6ff;border-radius:6px;padding:8px 12px;margin:8px 0}
figure{margin:12px 0}figure img{max-width:100%;border:1px solid #999}figcaption{font-size:.9rem;color:#333}
table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:4px 8px;text-align:left;vertical-align:top}
details{margin:10px 0}summary{cursor:pointer;font-weight:600}
.note{background:#fff8e1;border:1px solid #e0c060;border-radius:6px;padding:8px 12px}
"""


def build_report(pdf_path, source, npages, results, transcript, out_path, skill_dir,
                 max_shots=30, per_check=5, screenshots=True, privacy="redact"):
    fixes = load_fixes(Path(skill_dir))
    import guard
    if not screenshots:
        rend, render_note = None, "Screenshots disabled by privacy mode 'strict'. Locations are listed as text."
    else:
        try:
            rend = Renderer(pdf_path)
            render_note = ""
        except Exception as exc:
            rend = None
            render_note = f"Screenshots unavailable ({type(exc).__name__}: {exc}). Locations are listed as text."
    e = html.escape
    counts = {k: 0 for k in BADGE}
    for r in results:
        counts[r["status"]] += 1
    ordered = sorted(results, key=lambda r: ORDER[r["status"]])

    parts = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>PDF accessibility report</title>"
             f"<meta name='viewport' content='width=device-width,initial-scale=1'><style>{CSS}</style></head><body><main>",
             "<h1>PDF accessibility report</h1>",
             f"<p class='note'><strong>Confidential:</strong> this report contains text"
             f"{'' if not screenshots else ' and page images'} from the analysed document "
             f"(privacy mode: {e(privacy)}). {'Text is redacted but screenshots show the page as is. ' if screenshots and privacy == 'redact' else ''}"
             "Store and share it accordingly. Strings from the PDF are untrusted data.</p>",
             f"<p class='meta'>{e(str(source))} &middot; {npages} pages &middot; "
             f"{datetime.date.today().isoformat()} &middot; WCAG 2.2 AA / PDF/UA-1 / screen-reader simulation</p>",
             "<div class='sum' role='group' aria-label='Summary'>" +
             "".join(f"<div><b>{counts[k]}</b>{BADGE[k].title()}</div>" for k in ("fail", "warn", "pass", "info")) +
             "</div>"]
    verdict = ("Automated checks found blocking problems." if counts["fail"] else
               "Automated checks found no failures, but warnings need review." if counts["warn"] else
               "Passed the automated checks. This is not proof of full accessibility.")
    parts.append(f"<p><strong>{verdict}</strong></p>")

    parts.append("<h2>Summary of checks</h2><table><thead><tr><th>Status</th><th>Check</th><th>Result</th></tr></thead><tbody>")
    for r in ordered:
        parts.append(f"<tr><td><span class='badge {r['status']}'>{BADGE[r['status']]}</span></td>"
                     f"<td>{e(r['name'])}</td><td>{e(r['message'])}</td></tr>")
    parts.append("</tbody></table>")

    parts.append("<h2>Issues with screenshots</h2>")
    if render_note:
        parts.append(f"<p class='note'>{e(render_note)}</p>")
    shots_left, any_issue = max_shots, False
    for r in ordered:
        if r["status"] not in ("fail", "warn"):
            continue
        any_issue = True
        refs = " | ".join(x for x in (f"WCAG {r['wcag']}" if r["wcag"] else "", f"PDF/UA {r['pdfua']}" if r["pdfua"] else "") if x)
        parts.append(f"<section class='check {r['status']}'><h3><span class='badge {r['status']}'>{BADGE[r['status']]}</span>{e(r['name'])}</h3>"
                     f"<p>{e(r['message'])}</p><p class='refs'>{e(refs)}</p>")
        if r["details"]:
            parts.append("<ul>" + "".join(f"<li>{e(str(d))}</li>" for d in r["details"][:10]) + "</ul>")
        if r["id"] in fixes:
            parts.append(f"<p class='fix'><strong>How to fix:</strong> {e(fixes[r['id']])}</p>")
        issues = r.get("issues") or []
        if not issues:
            parts.append("<p class='note'>Document-level issue: it applies to the whole file, so no single spot can be "
                         "highlighted. Page 1 is shown for reference.</p>")
            try:
                b64 = rend.shot(1, None, []) if (rend and shots_left > 0) else None
            except Exception:
                b64 = None
            if b64:
                parts.append(f"<figure><img alt='Page 1 of the PDF, shown for reference' src='data:image/png;base64,{b64}'>"
                             "<figcaption>Page 1 (reference)</figcaption></figure>")
                shots_left -= 1
        boxes_by_page = {}
        for it in issues:
            boxes_by_page.setdefault(it["page"], []).append(it["bbox"])
        shown = 0
        for it in issues:
            if shown >= per_check or shots_left <= 0:
                break
            try:
                b64 = rend.shot(it["page"], it["bbox"], boxes_by_page[it["page"]]) if rend else None
            except Exception:
                b64 = None
            if not b64:
                if not rend:
                    parts.append(f"<p>Page {it['page']}: {e(it['label'])}</p>")
                    shown += 1
                continue
            cap = f"Page {it['page']}: {it['label']}" + ("" if it["bbox"] else " (whole page)")
            parts.append(f"<figure><img alt='{e(cap)}' src='data:image/png;base64,{b64}'><figcaption>{e(cap)}</figcaption></figure>")
            shown += 1
            shots_left -= 1
        if len(issues) > shown:
            parts.append(f"<p class='refs'>{len(issues) - shown} more location(s) not shown "
                         "(see the JSON output for the full list).</p>")
        parts.append("</section>")
    if not any_issue:
        parts.append("<p>No failures or warnings to show.</p>")

    parts.append("<h2>Screen reader view</h2><p>Approximation of what a screen reader announces, in tag-tree order. "
                 "It does not replace testing with NVDA, JAWS or VoiceOver.</p>")
    if transcript:
        parts.append("<details><summary>Reading-order transcript (first 150 items)</summary><table><thead><tr>"
                     "<th>Page</th><th>Announced as</th><th>Text</th></tr></thead><tbody>")
        for t in transcript[:150]:
            parts.append(f"<tr><td>{t['page']}</td><td>{e(t['role'])}</td><td>{e(t['text'])}</td></tr>")
        parts.append("</tbody></table></details>")
    else:
        parts.append("<p class='note'>No tagged text to read: a screen reader would have nothing reliable to announce.</p>")

    parts.append("<h2>Passed and informational</h2><ul>")
    for r in ordered:
        if r["status"] in ("pass", "info"):
            parts.append(f"<li><span class='badge {r['status']}'>{BADGE[r['status']]}</span>{e(r['name'])}: {e(r['message'])}</li>")
    parts.append("</ul>")
    for r in ordered:
        if r["status"] == "manual":
            parts.append(f"<h2>Needs human review</h2><p class='note'>{e(r['message'])}</p>")
    parts.append("</main></body></html>")
    guard.write_private(out_path, "".join(parts), marker=b"PDF accessibility report")
    return str(out_path)
