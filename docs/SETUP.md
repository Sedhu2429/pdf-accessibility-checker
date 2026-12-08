# Using the checker with any agent

One engine, four ways in. Pick what your agent supports.

| Your agent has | Use | Section |
|---|---|---|
| a shell (terminal tool) | the `pdf-a11y` command, or `python3 skills/.../scripts/check_pdf.py` | [CLI](#1-cli-any-agent-with-a-shell) |
| MCP support (Claude, Cursor, VS Code/Copilot, Codex, Gemini CLI, Cline, ...) | the MCP server `pdf-a11y-mcp` | [MCP](#2-mcp-server) |
| skills (`SKILL.md` folder, an open format, see [agentskills.io](https://agentskills.io/)) | the folder `skills/pdf-accessibility-checker/` | [Skill](#3-skill-folder-or-single-file) |
| only a rules/instructions file | the generated instruction files | [Instructions](#4-instruction-files) |
| you are building the agent | `tool_schema.json` + `pdf_a11y.api` | [Tool calling](#5-your-own-agent-function-calling) |

Honest status: tested here with Claude Code, the CLI, the MCP server (through the official MCP Python client) and
Docker/Linux. Config paths for other clients below follow their public docs and have **not** been run in those clients.

## 1. CLI (any agent with a shell)
```
pip install "pdf-accessibility-checker[all] @ git+https://github.com/Sedhu2429/pdf-accessibility-checker-.git"
pdf-a11y report.pdf --format md                 # Markdown to stdout
pdf-a11y report.pdf --json --report out.html    # JSON + HTML report with screenshots
pdf-a11y report.pdf --format md --shots-dir shots   # PNG screenshots of issues
```
No install: `python3 skills/pdf-accessibility-checker/scripts/check_pdf.py report.pdf --format md`
(installs `pypdf` by itself unless `PDF_A11Y_NO_INSTALL=1`). Docker: `docker build -t pdf-a11y .` then
`docker run --rm -v "$PWD:/work:ro" pdf-a11y report.pdf --format md`.

## 2. MCP server
Install with the `mcp` extra (Python 3.10+), then register `pdf-a11y-mcp` as a stdio server:

- Claude Code `.mcp.json` and Cursor `.cursor/mcp.json`:
  ```json
  {"mcpServers": {"pdf-accessibility-checker": {"command": "pdf-a11y-mcp", "env": {"PDF_A11Y_ROOTS": "/path/to/your/pdfs"}}}}
  ```
- VS Code `.vscode/mcp.json` (note the `servers` key):
  ```json
  {"servers": {"pdf-accessibility-checker": {"type": "stdio", "command": "pdf-a11y-mcp", "env": {"PDF_A11Y_ROOTS": "/path/to/your/pdfs"}}}}
  ```
- Codex `~/.codex/config.toml`:
  ```toml
  [mcp_servers.pdf-accessibility-checker]
  command = "pdf-a11y-mcp"
  env = { PDF_A11Y_ROOTS = "/path/to/your/pdfs" }
  ```
- Gemini CLI `~/.gemini/settings.json`: same `mcpServers` shape as Cursor.

Server guardrails the model cannot change: local files only from `PDF_A11Y_ROOTS` (default: the server's working
folder); privacy is `redact` or `strict` (`off` needs `PDF_A11Y_ALLOW_OFF=1` in the server's environment); the
password comes from `PDF_PASSWORD` in the server's environment, never from a tool argument. The tool returns Markdown
and, if asked, up to 5 screenshots as images.

## 3. Skill folder or single file
Copy `skills/pdf-accessibility-checker/` into your agent's skills folder (Claude Code: `.claude/skills/` or
`~/.claude/skills/`; for other agents see their docs). If your agent accepts only one `SKILL.md`, use
`skills/pdf-accessibility-checker/dist/SKILL.md` (self-contained, about 15-20k tokens when loaded; follow its Setup section).

If the agent limits the file size (for example to 30,000 characters) and can reach github.com, use
`skills/pdf-accessibility-checker/dist/SKILL-lite.md` instead (under 10,000 characters; it downloads the checker
at a pinned commit and verifies its SHA-256).

## 4. Instruction files
Generated from one template by `python tools/build_adapters.py`: `AGENTS.md` (Codex, Cursor, Copilot, Zed, Jules and others
that read it), `GEMINI.md`, `.github/copilot-instructions.md`, `.cursor/rules/pdf-accessibility.mdc`,
`.clinerules/pdf-accessibility.md`, `CONVENTIONS.md` (Aider: `--read CONVENTIONS.md`). Copy the one for your tool into your project.

## 5. Your own agent (function calling)
`tool_schema.json` holds the same tool in OpenAI, Anthropic, Gemini and MCP shapes. Implement it with:
```python
from pdf_a11y import api
code, markdown = api.check_markdown("report.pdf", privacy="redact")   # or api.check(...) for JSON
```
It runs the CLI in a subprocess, so a hostile PDF cannot crash or hang your agent.

## Troubleshooting
- `Required package ... could not be installed`: pre-install (`pip install pypdf`) or set `PDF_A11Y_NO_INSTALL=1` and vendor packages in `scripts/vendor/`.
- `Refused: that path is outside ...` (MCP): set `PDF_A11Y_ROOTS` to the folder holding the PDF.
- No screenshots/contrast: install the `render` extra (`pypdfium2`, `pillow`).
