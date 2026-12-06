# PDF Accessibility Checker (agent skill)

Checks a PDF against WCAG 2.2 AA and PDF/UA-1, simulates a screen reader, and reports each issue with its
location, the standards it breaks and how to fix it. Works as an agent skill and as a plain Python CLI.

- Skill folder: `.claude/skills/pdf-accessibility-checker/` (SKILL.md + scripts + references)
- Single-file variant for agents that accept only one `SKILL.md`: `.claude/skills/pdf-accessibility-checker/dist/SKILL.md`
- Agent hints: `AGENTS.md`

```
python3 .claude/skills/pdf-accessibility-checker/scripts/check_pdf.py file.pdf --format md
python3 .claude/skills/pdf-accessibility-checker/scripts/check_pdf.py file.pdf --json --report report.html
```

Outputs: Markdown (`--format md`), JSON (`--json`), HTML report with screenshots (`--report`), PNG files (`--shots-dir`).
Needs Python 3.8+ and `pypdf` (screenshots and contrast also need `pypdfium2` and `pillow`; installed automatically
unless `PDF_A11Y_NO_INSTALL=1`).

## Privacy and safety
Redaction is on by default (`--privacy redact`; `strict` removes document text and screenshots). URLs must be https
and public (no SSRF), passwords go through `PDF_PASSWORD`, outputs are written owner-only and never overwrite
foreign files, and PDF-derived text is treated as untrusted. Screenshots are not redacted. Never commit generated
reports (`.gitignore` excludes them).

## Limits
Automated checks cannot judge alt-text quality, true reading order, or contrast over images. Verify with PAC,
Acrobat's checker or a real screen reader (NVDA, JAWS, VoiceOver).

## Tests
`python tests/test_guardrails.py`  (needs `pypdf`, `reportlab`)

After changing the skill, regenerate the single file: `python .claude/skills/pdf-accessibility-checker/build_single_file.py`
