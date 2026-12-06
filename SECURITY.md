# Security policy

This tool opens untrusted PDFs and can fetch URLs, so security reports are welcome.

## Reporting a vulnerability
Please do **not** open a public issue. Use GitHub's private reporting: the repository's **Security** tab,
**Report a vulnerability**. If that is not possible, email **sedhuinit@gmail.com** (put "pdf-accessibility-checker security" in the subject). Include the version, how to reproduce, and impact. Do not attach confidential documents;
a minimal synthetic PDF is enough.

## In scope
- Bypass of URL guards (SSRF to private, loopback or cloud-metadata addresses, redirect or DNS-rebinding tricks)
- Redaction bypass that leaks emails, card numbers, keys or similar in `--privacy redact` or `strict` output
- Reading files outside `PDF_A11Y_ROOTS` through the MCP server, or turning privacy off through it
- Writing or overwriting files the tool should refuse to touch (reports, screenshots, symlinks)
- Code execution, crashes or hangs triggered by a crafted PDF that the subprocess/timeout isolation does not contain
- Supply-chain issues in the dependency bootstrap (`deps.py`)

## Known and documented limits (not vulnerabilities)
- Screenshots are page images and are **not** redacted (`--privacy strict` disables them).
- Redaction is pattern-based; it does not catch names, addresses or free-form secrets.
- Colour-contrast and reading-order checks are heuristics.

## Supported versions
Only the latest release on `main` receives fixes.
