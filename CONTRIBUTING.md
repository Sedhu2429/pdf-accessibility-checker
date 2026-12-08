# Contributing

Thanks for helping. This project checks PDFs for accessibility and must stay safe to run on untrusted, possibly
confidential documents.

## Setup
```
git clone <your fork>
pip install -e ".[all]" reportlab        # MCP extra needs Python 3.10+
python tests/test_guardrails.py          # privacy, SSRF, file-safety, CLI behaviour
python tests/test_mcp.py                 # MCP server end to end
python tools/check_generated.py          # generated files are in sync
```

Eval cases for the skill live in `evals/` (prompt, synthetic input PDF, LLM graders). Rebuild the PDF with `python tools/make_eval_pdf.py`.

## Generated files
- `AGENTS.md`, `GEMINI.md`, `CONVENTIONS.md`, `.github/copilot-instructions.md`, `.cursor/rules/`, `.clinerules/`:
  edit `tools/build_adapters.py`, then `python tools/build_adapters.py`.
- `skills/pdf-accessibility-checker/dist/SKILL.md`: edit the skill, then
  `python skills/pdf-accessibility-checker/build_single_file.py`.
- `skills/pdf-accessibility-checker/dist/SKILL-lite.md`: commit and push the script change first, then
  `python skills/pdf-accessibility-checker/build_lite.py` and commit the result.

## Guardrails are part of the API
Please do not weaken defaults: privacy `redact`, https-only public URLs, owner-only outputs, no overwrite of foreign
files, MCP path allow-list, passwords not on the command line. Changes there need a test in `tests/test_guardrails.py`.

## Adding or changing a check
1. Add the check in `sr_analysis.py` / `cli.py` / `contrast.py` with `issues` (`page`, `bbox`, `label`) so reports can show it.
2. Add a `## <id>` section with a `Fix:` line to `scripts/pdf_a11y/data/checks.md` and map it to a WCAG criterion and PDF/UA clause.
3. Add a test PDF case. Avoid false positives: prefer a `warn` over a `fail` when a check is a heuristic.

## Issues
Never attach confidential PDFs. Use a synthetic file, or paste the output of `pdf-a11y file.pdf --format md --privacy strict`.
