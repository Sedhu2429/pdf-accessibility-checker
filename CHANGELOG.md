# Changelog

## 0.2.0
- Installable `pdf_a11y` package with CLI `pdf-a11y`, MCP server `pdf-a11y-mcp`, subprocess-isolated Python API, tool schema.
- Works with any agent: skill folder, single-file `SKILL.md`, generated instruction files, Dockerfile, setup docs.
- Privacy and safety: `--privacy redact|strict|off`, SSRF-safe https downloads, owner-only outputs, MCP path allow-list,
  password via environment, prompt-injection hygiene, hardened dependency bootstrap.
- Screen-reader simulation, colour-contrast sampling, untagged-content and reading-order checks, HTML/Markdown/PNG reports.

## 0.1.0
- Initial structural checks (tagging, language, title, alt text, headings, tables, bookmarks, links, forms, tab order).
