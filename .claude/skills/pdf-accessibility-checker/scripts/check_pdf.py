#!/usr/bin/env python3
"""PDF accessibility checker (WCAG 2.2 AA + PDF/UA-1 structural checks).

Non-interactive, cross-platform, single dependency (pypdf, pure Python).

Usage:
    python check_pdf.py <path-or-https-url> [--json] [--max-pages N]

Exit codes: 0 = no failures/warnings, 1 = warnings only, 2 = failures,
            3 = file could not be read / dependency missing, 4 = timed out.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import threading
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))  # needed under python -I

MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_STRUCT_NODES = 200_000

import deps  # noqa: E402
import guard  # noqa: E402

_pypdf = deps.ensure("pypdf")
if _pypdf is None:
    _msg = deps.missing_message("pypdf")
    if "--json" in sys.argv:
        print(json.dumps({"source": None, "error": _msg}))
    else:
        print("ERROR: " + _msg, file=sys.stderr)
    sys.exit(3)
PdfReader = _pypdf.PdfReader

LANG_RE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def resolve(obj):
    try:
        return obj.get_object() if hasattr(obj, "get_object") else obj
    except Exception:
        return None


def fetch(source: str, args) -> tuple[Path, bool]:
    """Return (local_path, is_temp). URLs: https + public hosts only, validated per hop, size-capped."""
    import guard
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", source):
        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)  # created 0600
        try:
            with tmp:
                guard.download(source, tmp, MAX_FILE_BYTES, args.allow_private_urls, args.allow_http)
            guard.check_local(tmp.name, MAX_FILE_BYTES)
        except BaseException:
            Path(tmp.name).unlink(missing_ok=True)
            raise
        return Path(tmp.name), True
    guard.check_local(source, MAX_FILE_BYTES)
    return Path(source), False


def result(cid, name, status, message, wcag="", pdfua="", details=None, issues=None):
    return {
        "id": cid,
        "name": name,
        "status": status,  # pass | warn | fail | info | manual
        "message": message,
        "wcag": wcag,
        "pdfua": pdfua,
        "details": details or [],
        "issues": issues or [],
    }


def xmp_text(root) -> str:
    meta = resolve(root.get("/Metadata")) if root is not None else None
    if meta is None:
        return ""
    try:
        return meta.get_data().decode("utf-8", errors="replace")
    except Exception:
        return ""


def walk_struct(root):
    """Yield (role, node) for each structure element, honouring RoleMap."""
    st = resolve(root.get("/StructTreeRoot"))
    if not isinstance(st, dict):
        return
    rolemap = resolve(st.get("/RoleMap")) or {}
    seen: set[int] = set()
    stack = [st.get("/K")]
    count = 0
    while stack and count < MAX_STRUCT_NODES:
        item = stack.pop()
        item = resolve(item)
        if item is None:
            continue
        if isinstance(item, list):
            stack.extend(reversed(item))  # keep document order (LIFO stack)
            continue
        if not isinstance(item, dict):
            continue  # MCID integers
        key = id(item)
        if key in seen:
            continue
        seen.add(key)
        count += 1
        s = item.get("/S")
        if s is not None:
            role = str(s)
            mapped = resolve(rolemap.get(role)) if hasattr(rolemap, "get") else None
            seen_roles = 0
            while mapped is not None and seen_roles < 10:  # follow custom role chains
                role = str(mapped)
                mapped = resolve(rolemap.get(role)) if hasattr(rolemap, "get") else None
                seen_roles += 1
            yield role, item
        if "/K" in item:
            stack.append(item["/K"])


# --------------------------------------------------------------------------
# checks
# --------------------------------------------------------------------------
def run_checks(reader: PdfReader, max_pages: int) -> list[dict]:
    out: list[dict] = []
    root = resolve(reader.trailer["/Root"])
    pages = list(reader.pages)
    npages = len(pages)

    # 1 tagged
    markinfo = resolve(root.get("/MarkInfo")) or {}
    marked = bool(resolve(markinfo.get("/Marked"))) if hasattr(markinfo, "get") else False
    has_tree = "/StructTreeRoot" in root
    if marked and has_tree:
        out.append(result("tagged", "Tagged PDF", "pass", "Document is tagged with a structure tree.",
                          "1.3.1", "7.1"))
    else:
        missing = []
        if not marked:
            missing.append("/MarkInfo /Marked is not true")
        if not has_tree:
            missing.append("no /StructTreeRoot")
        out.append(result("tagged", "Tagged PDF", "fail",
                          "Document is not tagged; screen readers cannot determine structure or reading order.",
                          "1.3.1", "7.1", missing))

    # 2 language
    lang = resolve(root.get("/Lang"))
    if lang and LANG_RE.match(str(lang)):
        out.append(result("language", "Document language", "pass", f"Language set to '{lang}'.",
                          "3.1.1", "7.2"))
    elif lang:
        out.append(result("language", "Document language", "warn",
                          f"Language '{lang}' does not look like a valid BCP 47 tag.", "3.1.1", "7.2"))
    else:
        out.append(result("language", "Document language", "fail", "No /Lang entry on the document.",
                          "3.1.1", "7.2"))

    # 3 title
    info_title = ""
    try:
        info_title = (reader.metadata.title or "") if reader.metadata else ""
    except Exception:
        pass
    xmp = xmp_text(root)
    xmp_title = bool(re.search(r"<dc:title>.*?<rdf:li[^>]*>\s*\S", xmp, re.S))
    vp = resolve(root.get("/ViewerPreferences")) or {}
    display = bool(resolve(vp.get("/DisplayDocTitle"))) if hasattr(vp, "get") else False
    problems = []
    if not (info_title.strip() or xmp_title):
        problems.append("no document title in Info dictionary or XMP")
    if not display:
        problems.append("/ViewerPreferences /DisplayDocTitle is not true")
    if not problems:
        out.append(result("title", "Document title", "pass", f"Title: {info_title.strip() or '(XMP)'}",
                          "2.4.2", "7.1"))
    else:
        out.append(result("title", "Document title", "fail", "Title missing or not displayed in title bar.",
                          "2.4.2", "7.1", problems))

    # structure-tree driven checks
    roles = list(walk_struct(root)) if has_tree else []
    counts: dict[str, int] = {}
    for role, _ in roles:
        counts[role] = counts.get(role, 0) + 1

    # 4 figures
    figs = [n for r, n in roles if r == "/Figure"]
    if not has_tree:
        out.append(result("figures", "Figure alt text", "info", "Skipped: document has no structure tree.", "1.1.1", "7.3"))
    elif not figs:
        out.append(result("figures", "Figure alt text", "info", "No /Figure elements found.", "1.1.1", "7.3"))
    else:
        bad = sum(1 for n in figs if not (resolve(n.get("/Alt")) or resolve(n.get("/ActualText"))))
        if bad:
            out.append(result("figures", "Figure alt text", "fail",
                              f"{bad} of {len(figs)} figures have no /Alt or /ActualText.", "1.1.1", "7.3"))
        else:
            out.append(result("figures", "Figure alt text", "pass",
                              f"All {len(figs)} figures have alternate text (quality needs manual review).",
                              "1.1.1", "7.3"))

    # 5 headings
    heads = []
    for r, _ in roles:
        m = re.fullmatch(r"/H([1-6])", r)
        if m:
            heads.append(int(m.group(1)))
    if not has_tree:
        out.append(result("headings", "Heading structure", "info", "Skipped: document has no structure tree.", "1.3.1 / 2.4.6", "7.4"))
    elif not heads and "/H" not in counts:
        out.append(result("headings", "Heading structure", "warn" if npages > 2 else "info",
                          "No heading tags (H1-H6) found.", "1.3.1 / 2.4.6", "7.4"))
    else:
        skips = [f"H{a} followed by H{b}" for a, b in zip(heads, heads[1:]) if b > a + 1]
        if heads and heads[0] != 1:
            skips.insert(0, f"first heading is H{heads[0]}, not H1")
        if skips:
            out.append(result("headings", "Heading structure", "warn", "Heading levels are skipped.",
                              "1.3.1 / 2.4.6", "7.4", skips[:20]))
        else:
            out.append(result("headings", "Heading structure", "pass",
                              f"{len(heads)} headings with no skipped levels.", "1.3.1 / 2.4.6", "7.4"))

    # 6 tables
    tables = [n for r, n in roles if r == "/Table"]
    if tables:
        if counts.get("/TH", 0) == 0:
            out.append(result("tables", "Table headers", "fail",
                              f"{len(tables)} tables but no /TH header cells.", "1.3.1", "7.5"))
        else:
            out.append(result("tables", "Table headers", "pass",
                              f"{len(tables)} tables, {counts['/TH']} header cells.", "1.3.1", "7.5"))
    else:
        out.append(result("tables", "Table headers", "info", "No tables found.", "1.3.1", "7.5"))

    # 7 bookmarks
    try:
        outline = reader.outline
    except Exception:
        outline = []
    if npages > 20 and not outline:
        out.append(result("bookmarks", "Bookmarks", "warn",
                          f"{npages} pages but no bookmarks.", "2.4.5", "7.2"))
    else:
        out.append(result("bookmarks", "Bookmarks", "pass" if outline else "info",
                          "Bookmarks present." if outline else f"{npages} pages; bookmarks not required.",
                          "2.4.5", "7.2"))

    # page-level scan (annotations, tab order, scanned pages)
    link_no_desc = widget_no_tu = pages_no_tabs = 0
    link_issues, widget_issues, scan_issues = [], [], []

    def rect(a):
        try:
            r = [float(x) for x in resolve(a.get('/Rect'))]
            return [min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3])]
        except Exception:
            return None
    scanned: list[int] = []
    annot_pages = 0
    for i, page in enumerate(pages[:max_pages], 1):
        annots = resolve(page.get("/Annots")) or []
        has_annot = False
        for a in annots:
            a = resolve(a)
            if not isinstance(a, dict):
                continue
            sub = str(a.get("/Subtype", ""))
            if sub == "/Link":
                has_annot = True
                if not (resolve(a.get("/Contents")) or "/StructParent" in a):
                    link_no_desc += 1
                    link_issues.append({'page': i, 'bbox': rect(a), 'label': 'Link without /Contents or tag'})
            elif sub == "/Widget":
                has_annot = True
                parent = resolve(a.get("/Parent")) if a.get("/Parent") else None
                if not (resolve(a.get("/TU")) or (isinstance(parent, dict) and resolve(parent.get("/TU")))):
                    widget_no_tu += 1
                    widget_issues.append({'page': i, 'bbox': rect(a), 'label': 'Form field without tooltip (/TU)'})
        if has_annot:
            annot_pages += 1
            if str(resolve(page.get("/Tabs", ""))) != "/S":
                pages_no_tabs += 1
        try:
            text = (page.extract_text() or "").strip()
        except Exception:
            text = "x"  # cannot tell; do not flag
        res = resolve(page.get("/Resources")) or {}
        xobj = resolve(res.get("/XObject")) if hasattr(res, "get") else None
        has_img = bool(xobj) and any(
            str(resolve(v).get("/Subtype", "")) == "/Image" for v in xobj.values() if isinstance(resolve(v), dict)
        )
        if has_img and not text:
            scanned.append(i)
            scan_issues.append({'page': i, 'bbox': None, 'label': 'Image-only page (no text layer)'})

    scope = f" (first {max_pages} pages)" if npages > max_pages else ""
    # 8 links
    out.append(result("links", "Link descriptions", "warn" if link_no_desc else "pass",
                      f"{link_no_desc} link annotations lack /Contents or tagging{scope}." if link_no_desc
                      else "Links are described or tagged.", "2.4.4", "7.18.5", issues=link_issues[:60]))
    # 9 forms
    out.append(result("forms", "Form field labels", "fail" if widget_no_tu else "pass",
                      f"{widget_no_tu} form fields lack a /TU tooltip{scope}." if widget_no_tu
                      else "Form fields have tooltips (or no forms).", "3.3.2 / 4.1.2", "7.18.8", issues=widget_issues[:60]))
    # 13 tab order
    out.append(result("taborder", "Tab order", "warn" if pages_no_tabs else "pass",
                      f"{pages_no_tabs} of {annot_pages} pages with annotations lack /Tabs /S{scope}." if pages_no_tabs
                      else "Tab order follows structure (or no annotations).", "2.4.3", "7.18.3"))

    # 10 encryption
    if reader.is_encrypted:
        out.append(result("security", "Security / encryption", "warn",
                          "Document is encrypted; verify it allows content extraction for assistive technology.",
                          "4.1.2", "7.16"))
    else:
        out.append(result("security", "Security / encryption", "pass", "Not encrypted.", "4.1.2", "7.16"))

    # 11 scanned
    if scanned:
        out.append(result("scanned", "Image-only pages", "fail",
                          f"{len(scanned)} pages contain images but no text (likely scanned; needs OCR).",
                          "1.4.5 / 1.1.1", "7.1", [f"page {p}" for p in scanned[:30]], issues=scan_issues[:60]))
    else:
        out.append(result("scanned", "Image-only pages", "pass", f"No image-only pages detected{scope}.",
                          "1.4.5 / 1.1.1", "7.1"))

    # 12 PDF/UA identifier
    m = re.search(r"pdfuaid:part[>=\"' ]+(\d)", xmp)
    out.append(result("pdfua_id", "PDF/UA identifier", "pass" if m else "info",
                      f"Declares PDF/UA-{m.group(1)}." if m else "No pdfuaid:part in XMP (document does not claim PDF/UA).",
                      "", "5"))

    # manual
    out.append(result("manual", "Needs human review", "manual",
                      "Alt-text quality, reading order, colour contrast, and meaningful link text cannot be "
                      "verified automatically. Verify with PAC, Acrobat Accessibility Checker, or NVDA/VoiceOver.",
                      "1.4.3 / 1.3.2 / 2.4.4"))
    return out


def summarize(results: list[dict]) -> dict:
    s = {k: 0 for k in ("pass", "warn", "fail", "info", "manual")}
    for r in results:
        s[r["status"]] += 1
    return s


def render_text(source: str, npages: int, results: list[dict]) -> str:
    icon = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "info": "INFO", "manual": "TODO"}
    lines = [f"PDF accessibility report: {source}", f"Pages: {npages}", ""]
    for r in results:
        refs = " | ".join(x for x in (f"WCAG {r['wcag']}" if r["wcag"] else "",
                                       f"PDF/UA {r['pdfua']}" if r["pdfua"] else "") if x)
        lines.append(f"[{icon[r['status']]}] {r['name']}: {r['message']}" + (f"  ({refs})" if refs else ""))
        for d in r["details"][:10]:
            lines.append(f"       - {d}")
    s = summarize(results)
    lines += ["", f"Summary: {s['fail']} fail, {s['warn']} warn, {s['pass']} pass, {s['info']} info"]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Check a PDF for accessibility.")
    ap.add_argument("source", help="local path or http(s) URL")
    ap.add_argument("--json", action="store_true", help="emit JSON")
    ap.add_argument("--max-pages", type=int, default=500, help="page-scan cap (default 500)")
    ap.add_argument("--password", default="", help="(discouraged: visible in process lists) use env PDF_PASSWORD or --password-file")
    ap.add_argument("--password-file", metavar="FILE", help="read the PDF password from FILE")
    ap.add_argument("--privacy", choices=guard.MODES, default="redact",
                    help="redact (default): mask emails/phones/cards/keys in output; strict: no document text and no "
                         "screenshots; off: raw output")
    ap.add_argument("--allow-private-urls", action="store_true", help="UNSAFE: allow URLs resolving to private/loopback addresses")
    ap.add_argument("--allow-http", action="store_true", help="UNSAFE: allow plain http URLs")
    ap.add_argument("--report", metavar="HTML", help="write an HTML report with screenshots of issues")
    ap.add_argument("--max-shots", type=int, default=30, help="max screenshots in the report (default 30)")
    ap.add_argument("--format", choices=["text", "md"], default="text",
                    help="stdout format when not using --json: text (default) or md (Markdown with locations and fixes)")
    ap.add_argument("--shots-dir", metavar="DIR", help="write PNG screenshots of issues to DIR (no browser needed)")
    ap.add_argument("--timeout", type=int, default=300, help="hard time limit in seconds (default 300, 0 = none)")
    args = ap.parse_args()
    state = {"tmp": None}
    mode = args.privacy
    shown = guard.safe_source(args.source, mode)
    password = args.password or os.environ.get("PDF_PASSWORD", "")
    if args.password_file:
        try:
            password = Path(args.password_file).read_text(encoding="utf-8").strip()
        except OSError:
            print("WARNING: could not read --password-file", file=sys.stderr)
    if args.password:
        print("WARNING: --password is visible in process lists and shell history; prefer PDF_PASSWORD or --password-file.",
              file=sys.stderr)

    def on_timeout():  # hung or pathological PDF: fail loudly instead of hanging the agent
        msg = f"Timed out after {args.timeout}s (very large or malformed PDF). Try --max-pages."
        print(json.dumps({"source": shown, "error": msg}) if args.json else msg, file=sys.stdout if args.json else sys.stderr)
        sys.stdout.flush()
        if state["tmp"]:
            try:
                Path(state["tmp"]).unlink()
            except OSError:
                pass
        os._exit(4)

    if args.timeout > 0:
        timer = threading.Timer(args.timeout, on_timeout)
        timer.daemon = True
        timer.start()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    tmp_path = None
    try:
        path, is_tmp = fetch(args.source, args)
        tmp_path = path if is_tmp else None
        state["tmp"] = tmp_path
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            try:
                reader.decrypt(password)
            except Exception:
                pass
        results = run_checks(reader, args.max_pages)
        npages = len(reader.pages)
        manual = [r for r in results if r["id"] == "manual"]
        results = [r for r in results if r["id"] != "manual"]
        transcript = []
        try:
            import sr_analysis
            sr = sr_analysis.analyze(reader, resolve(reader.trailer["/Root"]), args.max_pages)
            transcript = sr["transcript"]
            for r in results:
                if r["id"] == "figures" and r["status"] == "fail":
                    r["issues"] = sr["figure_issues"]
            results += sr["results"]
            try:
                import contrast
                results += contrast.analyze(path, sr["chunks"])
            except Exception as exc:
                results.append(result("sr_contrast", "Colour contrast (heuristic)", "info",
                                      f"Skipped: {type(exc).__name__}: {exc}", "1.4.3"))
        except Exception as exc:  # SR simulation must never break the base report
            results.append(result("sr_error", "Screen reader simulation", "info",
                                  f"Skipped: {type(exc).__name__}: {exc}"))
        results += manual
        transcript = guard.scrub_results(results, transcript, mode)  # privacy mode + prompt-injection hygiene
        page_boxes, shots, shots_note, md_text = {}, [], "", None
        try:
            page_boxes = {i + 1: [float(x) for x in p.mediabox] for i, p in enumerate(reader.pages)}
        except Exception:
            pass
        if args.shots_dir:
            import report_md
            if mode == "strict":
                shots_note = "Screenshots disabled by --privacy strict."
            else:
                shots, shots_note = report_md.write_shots(path, results, args.shots_dir, max_shots=args.max_shots)
            if shots_note:
                print(f"WARNING: {shots_note}", file=sys.stderr)
        if args.format == "md" and not args.json:
            import report_md
            md_text = report_md.build_markdown(shown, npages, results, transcript, SKILL_DIR,
                                               page_boxes, shots=shots, shots_note=shots_note, privacy=mode)
        report_error = None
        if args.report:
            try:
                import report
                args.report = report.build_report(path, shown, npages, results, transcript,
                                                  args.report, SKILL_DIR, max_shots=args.max_shots,
                                                  screenshots=(mode != "strict"), privacy=mode)
                print(f"Report written: {args.report}", file=sys.stderr)
            except Exception as exc:  # the checks succeeded; never lose them because the report failed
                report_error = guard.scrub_error(f"{type(exc).__name__}: {exc}", args.source, mode)
                args.report = None
                print(f"WARNING: report not written ({report_error})", file=sys.stderr)
    except Exception as exc:  # corrupt, unreachable, encrypted without password...
        if isinstance(exc, guard.GuardError):
            msg = f"Refused: {exc}"
        elif type(exc).__name__ == "FileNotDecryptedError":
            msg = "Could not analyse PDF: Encrypted: password-protected; set env PDF_PASSWORD (or --password-file) and rerun"
        else:
            msg = guard.scrub_error(f"Could not analyse PDF: {type(exc).__name__}: {exc}", args.source, mode)
        if args.json:
            print(json.dumps({"source": shown, "error": msg}))
        else:
            print(msg, file=sys.stderr)
        return 3
    finally:
        if tmp_path:
            tmp_path.unlink(missing_ok=True)

    s = summarize(results)
    if args.json:
        print(json.dumps({"source": shown, "privacy": mode, "notice": guard.NOTICE, "pages": npages, "summary": s, "report": args.report, "report_error": report_error, "shots": shots,
                          "transcript_items": len(transcript), "results": results}, indent=2))
    else:
        print(md_text if md_text is not None else render_text(shown, npages, results))
    return 2 if s["fail"] else 1 if s["warn"] else 0


if __name__ == "__main__":
    sys.exit(main())
