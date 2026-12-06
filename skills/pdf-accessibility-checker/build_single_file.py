#!/usr/bin/env python3
"""Build dist/SKILL.md: one self-contained file for agents that accept only a single SKILL.md.

The whole skill (scripts/*.py + references/checks.md) is embedded as a gzip+base64 tarball.
The generated file explains how to unpack it with a stdlib-only command and then run the same code.
Never edit dist/SKILL.md by hand; edit the folder skill and re-run this script.
"""
import base64, gzip, hashlib, io, re, tarfile, textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = sorted(p for p in (ROOT / "scripts").rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md"))
BEGIN, END = "-----BEGIN PDFA11Y PAYLOAD-----", "-----END PDFA11Y PAYLOAD-----"

buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tar:
    for p in FILES:
        data = p.read_bytes().replace(b"\r\n", b"\n")
        ti = tarfile.TarInfo(str(p.relative_to(ROOT)).replace("\\", "/"))
        ti.size, ti.mtime, ti.mode, ti.uid, ti.gid, ti.uname, ti.gname = len(data), 0, 0o644, 0, 0, "", ""
        tar.addfile(ti, io.BytesIO(data))
payload = gzip.compress(buf.getvalue(), 9, mtime=0)
sha = hashlib.sha256(payload).hexdigest()
b64 = "\n".join(textwrap.wrap(base64.b64encode(payload).decode(), 100))

src = (ROOT / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
front, body = re.match(r"(---\n.*?\n---\n)(.*)", src, re.S).groups()
body = body.replace("python3 scripts/check_pdf.py", "python3 <DIR>/scripts/check_pdf.py")
body = body.replace("`scripts/pdf_a11y/data/checks.md`", "`<DIR>/scripts/pdf_a11y/data/checks.md`").replace("(scripts/pdf_a11y/data/checks.md)", "(<DIR>/scripts/pdf_a11y/data/checks.md)")
body = body.replace("Run the checker from this skill's directory", "Run the checker")

SETUP = f'''
## Setup (once per machine): unpack the embedded skill

This is a single-file skill. The checker code is embedded at the bottom of this file between
`{BEGIN}` and `{END}` markers. **Do not read, print or retype that block**; unpack it with this command,
replacing `PATH_TO_THIS_FILE` with the path of this SKILL.md. It prints the unpack directory, called `<DIR>` below.

```
python3 - PATH_TO_THIS_FILE <<'PY'
import base64, gzip, hashlib, io, os, sys, tarfile, tempfile
t = open(sys.argv[1], encoding="utf-8").read()
b = t.split("{BEGIN}")[-1].split("{END}")[0]
raw = base64.b64decode("".join(b.split()))
assert hashlib.sha256(raw).hexdigest() == "{sha}", "payload checksum mismatch"
d = tempfile.mkdtemp(prefix="pdf-a11y-skill-")  # fresh, owner-only (0700) directory
with tarfile.open(fileobj=io.BytesIO(gzip.decompress(raw))) as tar:
    for m in tar.getmembers():
        assert m.isfile() and not m.name.startswith(("/", "..")) and ".." not in m.name.split("/"), m.name
    tar.extractall(d, **({{"filter": "data"}} if hasattr(tarfile, "data_filter") else {{}}))
print(d)
PY
```

The directory is new and private on every run, so there is nothing stale to trust. If you cannot locate this file's path, ask the user for it. If the checksum assertion fails, stop and tell the user the file is corrupt.
'''
head, rest = body.split("## Workflow", 1)
out = front + head.rstrip() + "\n" + SETUP + "\n## Workflow" + rest.rstrip() + f"\n\n{BEGIN}\n{b64}\n{END}\n"
dist = ROOT / "dist"
dist.mkdir(exist_ok=True)
(dist / "SKILL.md").write_text(out, encoding="utf-8", newline="\n")
print(f"dist/SKILL.md: {len(out)//1024} KB, payload sha256 {sha[:12]}, files: {[str(f.relative_to(ROOT)) for f in FILES]}")
