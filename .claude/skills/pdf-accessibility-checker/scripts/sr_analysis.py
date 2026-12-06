"""Screen-reader simulation for check_pdf.py.

Walks the tag tree in logical (reading) order, joins it with the text and
images found in the page content streams, and produces:
  * a transcript approximating what a screen reader would announce,
  * screen-reader specific check results (each with page + bbox issue locations).

This is a static simulation. It does not replace a real screen reader (NVDA,
JAWS, VoiceOver) - see the 'manual' check.
"""
from __future__ import annotations

import math
import re

MAX_NODES = 300_000
MAX_DEPTH = 200

HEADINGS = {"/H"} | {f"/H{i}" for i in range(1, 7)}
BLOCK = HEADINGS | {
    "/P", "/LI", "/LBody", "/Lbl", "/TD", "/TH", "/Caption", "/BlockQuote", "/Code",
    "/Figure", "/Formula", "/TOCI", "/Title", "/Quote", "/Note", "/Reference", "/Sect",
}
BLOCK.discard("/Sect")  # containers, not leaf text blocks
LABELS = {
    "/H": "Heading", "/H1": "Heading 1", "/H2": "Heading 2", "/H3": "Heading 3",
    "/H4": "Heading 4", "/H5": "Heading 5", "/H6": "Heading 6", "/P": "Paragraph",
    "/LI": "List item", "/LBody": "List item", "/Lbl": "List marker", "/TD": "Table cell",
    "/TH": "Table header", "/Caption": "Caption", "/BlockQuote": "Quote", "/Code": "Code",
    "/Figure": "Graphic", "/Formula": "Formula", "/TOCI": "TOC item", "/Title": "Title",
}
GENERIC_LINK = re.compile(
    r"^(click here|here|read more|more|link|this link|learn more|see more|details|"
    r"click|tap here|https?://\S+|www\.\S+)$", re.I)
BAD_ALT = re.compile(
    r"^(image|picture|photo|graphic|figure|img[\w-]*|untitled|chart|diagram|"
    r"\S+\.(png|jpe?g|gif|svg|bmp|tiff?))$", re.I)
GARBLED = re.compile(r"[�-\x00-\x08]")


def _res(o):
    try:
        return o.get_object() if hasattr(o, "get_object") else o
    except Exception:
        return None


def _union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _issue(page0, bbox, label):
    return {"page": page0 + 1, "bbox": bbox, "label": label}


# --------------------------------------------------------------------------
# page content scan
# --------------------------------------------------------------------------
def scan_page(page, pno):
    chunks, images, stack = [], [], []
    resources = _res(page.get("/Resources")) or {}
    props = _res(resources.get("/Properties")) if hasattr(resources, "get") else None
    xobjs = _res(resources.get("/XObject")) if hasattr(resources, "get") else None

    def current():
        mcid, art = None, False
        for is_art, m in stack:
            art = art or is_art
            if m is not None:
                mcid = m
        return mcid, art

    def before(op, args, cm, tm):
        try:
            if op in (b"BDC", b"BMC"):
                mcid = None
                if op == b"BDC" and len(args) > 1:
                    p = args[1]
                    if not hasattr(p, "get") and props is not None:
                        p = props.get(p)
                    p = _res(p)
                    if hasattr(p, "get") and p.get("/MCID") is not None:
                        mcid = int(p.get("/MCID"))
                stack.append((str(args[0]) == "/Artifact" if args else False, mcid))
            elif op == b"EMC":
                if stack:
                    stack.pop()
            elif op == b"Do" and xobjs is not None and args:
                obj = _res(xobjs.get(args[0]))
                if hasattr(obj, "get") and str(obj.get("/Subtype")) == "/Image":
                    a, b, c, d, e, f = [float(x) for x in cm]
                    xs = [e, a + e, c + e, a + c + e]
                    ys = [f, b + f, d + f, b + d + f]
                    mcid, art = current()
                    images.append({"page": pno, "mcid": mcid, "art": art,
                                   "bbox": [min(xs), min(ys), max(xs), max(ys)]})
        except Exception:
            pass

    def on_text(text, cm, tm, font, fs):
        try:
            if not text or not text.strip():
                return
            cm = [float(x) for x in cm]
            tm = [float(x) for x in tm]
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            size = abs(float(fs or 10) * math.hypot(tm[0], tm[1]) * math.hypot(cm[0], cm[1])) or 10.0
            w = len(text.strip()) * size * 0.5
            mcid, art = current()
            bad_font = False
            if font is not None and hasattr(font, "get"):
                bad_font = str(font.get("/Subtype")) == "/Type0" and font.get("/ToUnicode") is None
            chunks.append({
                "page": pno, "text": text, "mcid": mcid, "art": art,
                "bbox": [x, y - size * 0.25, x + w, y + size * 0.85],
                "bad_font": bad_font or bool(GARBLED.search(text)),
            })
        except Exception:
            pass

    try:
        page.extract_text(visitor_operand_before=before, visitor_text=on_text)
    except Exception:
        pass
    return chunks, images


# --------------------------------------------------------------------------
# structure tree
# --------------------------------------------------------------------------
def build_blocks(reader, root, page_ids):
    st = _res(root.get("/StructTreeRoot"))
    rolemap = _res(st.get("/RoleMap")) or {}
    blocks, links, referenced, count = [], [], set(), [0]

    def role_of(node):
        r = str(node.get("/S", "/Unknown"))
        for _ in range(10):
            m = _res(rolemap.get(r)) if hasattr(rolemap, "get") else None
            if m is None:
                break
            r = str(m)
        return r

    def page_of(node, default):
        if "/Pg" in node:
            ref = node.raw_get("/Pg")
            return page_ids.get(getattr(ref, "idnum", None), default)
        return default

    def visit(node, pg, blk, lnk, depth):
        node = _res(node)
        if node is None or count[0] > MAX_NODES or depth > MAX_DEPTH:
            return
        if isinstance(node, list):
            for k in node:
                visit(k, pg, blk, lnk, depth + 1)
            return
        if not hasattr(node, "get") or "/S" not in node:
            if hasattr(node, "get") and "/K" in node:  # StructTreeRoot-like container
                visit(node["/K"], pg, blk, lnk, depth + 1)
            return
        count[0] += 1
        r = role_of(node)
        npg = page_of(node, pg)
        alt = _res(node.get("/Alt")) or _res(node.get("/ActualText"))
        if r in BLOCK:
            blk = {"role": r, "page": npg, "mcids": [], "alt": str(alt) if alt else "", "elem": node}
            blocks.append(blk)
        if r == "/Link":
            lnk = {"page": npg, "mcids": [], "alt": str(alt) if alt else ""}
            links.append(lnk)
        kids = _res(node.get("/K"))
        if kids is None:
            return
        for k in (kids if isinstance(kids, list) else [kids]):
            k = _res(k)
            mcid_pg = None
            if isinstance(k, int):
                mcid_pg = (npg, k)
            elif hasattr(k, "get"):
                kt = k.get("/Type")
                if kt == "/MCR" and k.get("/MCID") is not None:
                    mcid_pg = (page_of(k, npg), int(k["/MCID"]))
                elif kt == "/OBJR":
                    continue
                else:
                    visit(k, npg, blk, lnk, depth + 1)
                    continue
            if mcid_pg is not None and mcid_pg[0] is not None:
                if blk is None:  # text directly under a container: make an orphan block
                    blk = {"role": r, "page": npg, "mcids": [], "alt": str(alt) if alt else "", "elem": node}
                    blocks.append(blk)
                blk["mcids"].append(mcid_pg)
                referenced.add(mcid_pg)
                if lnk is not None:
                    lnk["mcids"].append(mcid_pg)

    visit(st.get("/K"), 0, None, None, 0)
    return blocks, links, referenced


# --------------------------------------------------------------------------
# main entry
# --------------------------------------------------------------------------
def _result(cid, name, status, message, wcag, pdfua, issues=None):
    return {"id": cid, "name": name, "status": status, "message": message,
            "wcag": wcag, "pdfua": pdfua, "details": [], "issues": issues or []}


def analyze(reader, root, max_pages=500, issue_cap=60):
    pages = list(reader.pages)[:max_pages]
    page_ids = {}
    for i, p in enumerate(reader.pages):
        ref = getattr(p, "indirect_reference", None)
        if ref is not None:
            page_ids[ref.idnum] = i

    by_mcid, all_chunks, all_images = {}, [], []
    for i, p in enumerate(pages):
        ch, im = scan_page(p, i)
        all_chunks += ch
        all_images += im
        for c in ch:
            if c["mcid"] is not None:
                by_mcid.setdefault((i, c["mcid"]), {"c": [], "i": []})["c"].append(c)
        for m in im:
            if m["mcid"] is not None:
                by_mcid.setdefault((i, m["mcid"]), {"c": [], "i": []})["i"].append(m)

    out = {"results": [], "transcript": [], "figure_issues": [], "stats": {}, "chunks": all_chunks, "images": all_images}
    has_tree = "/StructTreeRoot" in root
    if not has_tree:
        out["stats"] = {"tagged": False}
        out["results"].append(_result(
            "sr_fallback", "Screen reader reading", "fail",
            "No tag tree: a screen reader must guess the reading order from raw content-stream order "
            "and cannot announce headings, lists, tables or alt text.", "1.3.1 / 1.3.2", "7.1"))
        pics = [m for m in all_images if (m["bbox"][2] - m["bbox"][0]) > 12 and (m["bbox"][3] - m["bbox"][1]) > 12]
        if pics:
            out["results"].append(_result(
                "sr_images_untagged", "Images without alt text", "fail",
                f"{len(pics)} images in an untagged PDF; none can carry alt text, so screen readers "
                "skip them or announce nothing.", "1.1.1", "7.3",
                [_issue(m["page"], m["bbox"], "Image with no alt text (untagged PDF)") for m in pics[:issue_cap]]))
        return out

    blocks, links, referenced = build_blocks(reader, root, page_ids)

    # resolve block text + bbox
    for b in blocks:
        parts, boxes, imgs = [], [], []
        for key in b["mcids"]:
            data = by_mcid.get(key)
            if data:
                parts += [c["text"] for c in data["c"]]
                boxes += [c["bbox"] for c in data["c"]] + [m["bbox"] for m in data["i"]]
                imgs += data["i"]
        b["text"] = re.sub(r"\s+", " ", "".join(parts)).strip()
        b["bbox"] = _union(boxes)
        b["has_image"] = bool(imgs)
    for l in links:
        parts, boxes = [], []
        for key in l["mcids"]:
            data = by_mcid.get(key)
            if data:
                parts += [c["text"] for c in data["c"]]
                boxes += [c["bbox"] for c in data["c"]]
        l["text"] = re.sub(r"\s+", " ", "".join(parts)).strip()
        l["bbox"] = _union(boxes)

    # ---- transcript
    for b in blocks:
        if b["role"] == "/Figure":
            line = f"[no alt text]" if not b["alt"] else b["alt"]
        else:
            line = b["text"]
        if line:
            out["transcript"].append({"page": b["page"] + 1, "role": LABELS.get(b["role"], b["role"].lstrip("/")),
                                      "text": line[:300]})
    out["stats"] = {"tagged": True, "blocks": len(blocks), "links": len(links),
                    "images": len(all_images), "text_runs": len(all_chunks)}

    R = out["results"]

    # ---- untagged content
    bad = [c for c in all_chunks if not c["art"] and (c["mcid"] is None or (c["page"], c["mcid"]) not in referenced)]
    bad_img = [m for m in all_images if not m["art"] and (m["mcid"] is None or (m["page"], m["mcid"]) not in referenced)]
    if bad or bad_img:
        pgs = sorted({c["page"] + 1 for c in bad} | {m["page"] + 1 for m in bad_img})
        issues = [_issue(c["page"], c["bbox"], "Text not in tag tree: " + c["text"].strip()[:50]) for c in bad[:issue_cap]]
        issues += [_issue(m["page"], m["bbox"], "Image not in tag tree and not an artifact") for m in bad_img[:issue_cap]]
        R.append(_result("sr_untagged", "Untagged content", "fail",
                         f"{len(bad)} text runs and {len(bad_img)} images are neither tagged nor marked as artifacts "
                         f"(pages {', '.join(map(str, pgs[:15]))}{'...' if len(pgs) > 15 else ''}). "
                         "Screen readers skip or misplace this content.", "1.3.1 / 1.1.1", "7.1", issues))
    else:
        R.append(_result("sr_untagged", "Untagged content", "pass",
                         "All text and images are tagged or marked as artifacts.", "1.3.1 / 1.1.1", "7.1"))

    # ---- reading order
    ro = []
    prev = None
    for b in blocks:
        if not b["bbox"] or len(b["text"]) < 3 or b["role"] in ("/Lbl",):
            continue
        if prev and prev["page"] == b["page"]:
            pb, cb = prev["bbox"], b["bbox"]
            if cb[3] > pb[3] + 120 and cb[0] <= pb[0] + 20:  # next block is far above and not in a column to the right
                ro.append((prev, b))
        prev = b
    if ro:
        issues = []
        for p, c in ro[:issue_cap]:
            issues.append(_issue(c["page"], _union([p["bbox"], c["bbox"]]),
                                 f"Read after \"{p['text'][:30]}\" but sits above it: \"{c['text'][:30]}\""))
        R.append(_result("sr_reading_order", "Reading order vs. visual order", "warn",
                         f"{len(ro)} places where the next block in reading order is far above the previous one "
                         "(possible out-of-order tagging; confirm with a screen reader).", "1.3.2", "7.1", issues))
    else:
        R.append(_result("sr_reading_order", "Reading order vs. visual order", "pass",
                         "Tag order follows top-to-bottom flow on every page (columns not verified).", "1.3.2", "7.1"))

    # ---- fonts / extractable text
    fb = [c for c in all_chunks if c["bad_font"] and not c["art"]]
    if fb:
        issues = [_issue(c["page"], c["bbox"], "Unreliable text: " + c["text"].strip()[:40]) for c in fb[:issue_cap]]
        R.append(_result("sr_text_extract", "Text readable by assistive tech", "fail",
                         f"{len(fb)} text runs use fonts without a Unicode mapping or produce garbled characters; "
                         "a screen reader may read them as gibberish.", "1.3.1 / 4.1.2", "7.21", issues))
    else:
        R.append(_result("sr_text_extract", "Text readable by assistive tech", "pass",
                         "Text maps to Unicode.", "1.3.1 / 4.1.2", "7.21"))

    # ---- headings
    hb = [b for b in blocks if b["role"] in HEADINGS]
    empty = [b for b in hb if not b["text"]]
    if empty:
        R.append(_result("sr_empty_headings", "Empty headings", "fail",
                         f"{len(empty)} headings contain no text; a screen reader announces an empty heading.",
                         "2.4.6", "7.4",
                         [_issue(b["page"], b["bbox"], "Empty heading") for b in empty[:issue_cap]]))
    else:
        R.append(_result("sr_empty_headings", "Empty headings", "pass", "No empty headings.", "2.4.6", "7.4"))
    h1 = [b for b in hb if b["role"] == "/H1"]
    if len(h1) > 10 and len(h1) / len(hb) > 0.5:
        ex = [b for b in h1[1:] if b["bbox"]][:8]
        R.append(_result("sr_heading_balance", "Heading hierarchy usefulness", "warn",
                         f"{len(h1)} of {len(hb)} headings are H1. Screen-reader users navigating by heading level "
                         "get a flat outline; sub-sections probably should be H2/H3.", "1.3.1 / 2.4.6", "7.4",
                         [_issue(b["page"], b["bbox"], "H1: " + b["text"][:50]) for b in ex]))
    else:
        R.append(_result("sr_heading_balance", "Heading hierarchy usefulness", "pass",
                         "Heading levels form a usable outline.", "1.3.1 / 2.4.6", "7.4"))

    # ---- link text
    lb = [l for l in links if (not l["text"] and not l["alt"]) or GENERIC_LINK.match(l["text"] or "")]
    lb = [l for l in lb if not l["alt"]]
    if lb:
        R.append(_result("sr_link_text", "Link text out of context", "warn",
                         f"{len(lb)} links have empty or non-descriptive text (e.g. 'click here', bare URLs).",
                         "2.4.4", "7.18.5",
                         [_issue(l["page"], l["bbox"], "Link text: \"" + (l["text"][:50] or "(empty)") + "\"") for l in lb[:issue_cap]]))
    else:
        R.append(_result("sr_link_text", "Link text out of context", "pass",
                         (f"{len(links)} links have descriptive text." if links else "No tagged links found."), "2.4.4", "7.18.5"))

    # ---- figures
    figs = [b for b in blocks if b["role"] == "/Figure"]
    no_alt = [b for b in figs if not b["alt"].strip()]
    for b in no_alt[:issue_cap]:
        boxes = [m["bbox"] for k in b["mcids"] for m in by_mcid.get(k, {"i": []})["i"]] or [b["bbox"]]
        out["figure_issues"].append(_issue(b["page"], _union(boxes), "Figure without alt text"))
    poor = [b for b in figs if b["alt"].strip() and (BAD_ALT.match(b["alt"].strip()) or len(b["alt"]) > 250)]
    if poor:
        R.append(_result("sr_alt_quality", "Alt text quality (heuristic)", "warn",
                         f"{len(poor)} figures have alt text that is a filename, generic word, or very long.",
                         "1.1.1", "7.3",
                         [_issue(b["page"], b["bbox"], "Alt: \"" + b["alt"][:60] + "\"") for b in poor[:issue_cap]]))
    elif figs:
        R.append(_result("sr_alt_quality", "Alt text quality (heuristic)", "pass",
                         "Alt text is not obviously generic (meaning still needs a human check).", "1.1.1", "7.3"))
    return out
