# Check reference

Each section: what is tested, standards, how to fix. PDF/UA numbers are ISO 14289-1 clauses (Matterhorn Protocol groupings are approximate).

## tagged
Tests `/MarkInfo /Marked true` and a `/StructTreeRoot`. WCAG 1.3.1 · PDF/UA 7.1.
Fix: export from the source with tags (Word: Save as PDF > Options > "Document structure tags for accessibility"; InDesign: Export Adobe PDF > Create Tagged PDF). For an existing PDF: Acrobat > Accessibility > Autotag Document, then fix the tag tree by hand.

## language
Tests `/Lang` on the catalog is a valid BCP 47 tag. WCAG 3.1.1 · PDF/UA 7.2.
Fix: Acrobat > File > Properties > Advanced > Language; or set the document language in the source app before export.

## title
Tests a title in Info/XMP and `DisplayDocTitle true`. WCAG 2.4.2 · PDF/UA 7.1.
Fix: Properties > Description > Title; Properties > Initial View > Show: Document Title.

## figures
Tests each `/Figure` has `/Alt` or `/ActualText`. WCAG 1.1.1 · PDF/UA 7.3.
Fix: add concise alt text in the source; mark purely decorative images as artifacts. Quality of the text is a manual check.

## headings
Tests H1-H6 exist, start at H1, and do not skip levels. WCAG 1.3.1, 2.4.6 · PDF/UA 7.4.
Fix: apply real heading styles in the source document, not bold text.

## tables
Tests tables contain `/TH` header cells. WCAG 1.3.1 · PDF/UA 7.5.
Fix: mark a header row/column in the source (Word: Table Design > Header Row); in Acrobat use the Table Editor and set cell type to Header.

## bookmarks
Tests an outline exists for documents over 20 pages. WCAG 2.4.5 · PDF/UA 7.2.
Fix: use heading styles and enable "Create bookmarks" on export.

## links
Tests `/Link` annotations have `/Contents` or are tagged. WCAG 2.4.4 · PDF/UA 7.18.5.
Fix: use descriptive link text (not "click here") and let the exporter tag links.

## forms
Tests widget fields have a `/TU` tooltip. WCAG 3.3.2, 4.1.2 · PDF/UA 7.18.8.
Fix: Acrobat > Prepare Form > field Properties > Tooltip; make sure fields are in the tag tree.

## taborder
Tests pages with annotations set `/Tabs /S` (follow structure). WCAG 2.4.3 · PDF/UA 7.18.3.
Fix: Acrobat > Page Thumbnails > Page Properties > Tab Order > Use Document Structure.

## security
Warns when the file is encrypted. WCAG 4.1.2 · PDF/UA 7.16.
Fix: ensure "Enable text access for screen reader devices" is allowed, or remove the restriction.

## scanned
Fails on pages with images and no extractable text. WCAG 1.4.5, 1.1.1 · PDF/UA 7.1.
Fix: run OCR (Acrobat > Scan & OCR > Recognize Text), then tag the result.

## pdfua_id
Informational: XMP `pdfuaid:part`. PDF/UA clause 5. Declaring it without passing a full validator (PAC, veraPDF) is misleading.

## sr_fallback
Untagged PDF: a screen reader guesses reading order from content-stream order and cannot announce structure. WCAG 1.3.1, 1.3.2 · PDF/UA 7.1.
Fix: tag the document (see `tagged`).

## sr_untagged
Text or images that are not inside the tag tree and not marked as artifacts are skipped or misplaced by screen readers. Typical culprits: page numbers, headers/footers, watermarks. WCAG 1.3.1, 1.1.1 · PDF/UA 7.1.
Fix: mark repeating page furniture (page numbers, running headers/footers) as Artifacts in the source (InDesign: Page Items > Artifact; Word usually does this itself; Acrobat: Reading Order tool > Background/Artifact), or tag real content.

## sr_reading_order
Compares tag order with visual position; flags a block that is read after, but sits far above, the previous block. WCAG 1.3.2 · PDF/UA 7.1. Heuristic: multi-column layouts are not verified.
Fix: Acrobat > Reading Order tool, or the Tags panel: drag elements into visual order; in the source, fix object stacking/anchoring order.

## sr_text_extract
Fonts without a Unicode mapping (/ToUnicode) or text with replacement/private-use characters can be read as gibberish. WCAG 1.3.1, 4.1.2 · PDF/UA 7.21.
Fix: re-export embedding standard fonts with Unicode mapping, avoid "outline text" and symbol fonts for real text, or re-run OCR.

## sr_empty_headings
Heading elements with no text are announced as an empty heading. WCAG 2.4.6 · PDF/UA 7.4.
Fix: remove the empty heading or give it text; avoid heading styles on blank paragraphs.

## sr_heading_balance
More than 10 H1s making up over half of all headings gives screen-reader users a flat outline. WCAG 1.3.1, 2.4.6 · PDF/UA 7.4.
Fix: one H1 for the document title, H2 for main sections, H3 for sub-sections, using real heading styles in the source.

## sr_link_text
Links whose text is empty or generic ("click here", bare URLs) are unclear when read out of context in a links list. WCAG 2.4.4 · PDF/UA 7.18.5.
Fix: rewrite the link text to describe the destination.

## sr_alt_quality
Alt text that is a filename, a generic word ("image"), or very long. WCAG 1.1.1 · PDF/UA 7.3.
Fix: write concise alt text that conveys the purpose of the image; leave decorative images as artifacts.

## sr_images_untagged
Images in an untagged PDF cannot carry alt text. WCAG 1.1.1 · PDF/UA 7.3.
Fix: tag the document, then give each meaningful image alt text and mark decorative ones as artifacts.

## sr_contrast
Samples rendered pixels behind each text run and compares text vs background colour: minimum 4.5:1, or 3:1 for text of 18pt or larger. WCAG 1.4.3 · heuristic (skips tiny runs and text over photos/gradients, so it can miss or misjudge).
Fix: darken the text or lighten the background in the source so it meets the ratio; check with a contrast tool (e.g. WebAIM, Colour Contrast Analyser).

## manual
Always reported. Human review of: alt-text meaning, logical reading order (Acrobat > Reading Order tool), colour contrast (WCAG 1.4.3 and 1.4.11), meaningful link text, and use of colour alone to convey information (1.4.1).
