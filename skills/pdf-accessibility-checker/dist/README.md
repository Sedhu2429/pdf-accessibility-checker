# Install forms

| Agent supports | Use |
|---|---|
| A skill folder (SKILL.md + scripts/ + references/) | `.claude/skills/pdf-accessibility-checker/` as is |
| Only a single SKILL.md | `dist/SKILL.md` (self-contained) |

`dist/SKILL.md` is generated. Do not edit it; change the folder skill, then run:

    python build_single_file.py

It embeds the whole checker as a gzip+base64 block (about 29 KB of text, roughly 15-20k tokens when the
file is loaded) and verifies its SHA-256 before unpacking. Output options for agents without a browser:
`--format md` (Markdown to stdout) and `--shots-dir DIR` (PNG screenshots).
