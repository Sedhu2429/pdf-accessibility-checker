#!/usr/bin/env python3
"""Build dist/SKILL-lite.md: a small SKILL.md for agents with a size limit and internet access.

No code is embedded. The generated file downloads the checker from GitHub at a pinned commit and
verifies a SHA-256 of the code before running it.

    python build_lite.py [commit]    # default: the latest commit that changed scripts/

Run it after committing script changes, and only publish the result once that commit is pushed.
Never edit dist/SKILL-lite.md by hand.
"""
import hashlib, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = "Sedhu2429/pdf-accessibility-checker-"
PREFIX = "skills/pdf-accessibility-checker/"
LIMIT = 30000


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


commit = sys.argv[1] if len(sys.argv) > 1 else git("log", "-1", "--format=%H", "--", "scripts").decode().strip()
commit = git("rev-parse", commit + "^{commit}").decode().strip()

names = git("ls-tree", "-r", "--name-only", "--full-tree", commit, "--", PREFIX + "scripts").decode().split("\n")
digest = hashlib.sha256()
for name in sorted(n for n in names if n.endswith((".py", ".md"))):
    data = git("cat-file", "blob", f"{commit}:{name}")
    digest.update(f"{name[len(PREFIX):]}\0{len(data)}\0".encode() + data)
sha = digest.hexdigest()

src = (ROOT / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
front, body = re.match(r"(---\n.*?\n---\n)(.*)", src, re.S).groups()
body = body.replace("python3 scripts/check_pdf.py", "python3 <DIR>/scripts/check_pdf.py")
body = body.replace("`scripts/pdf_a11y/data/checks.md`", "`<DIR>/scripts/pdf_a11y/data/checks.md`")
body = body.replace("(scripts/pdf_a11y/data/checks.md)", "(<DIR>/scripts/pdf_a11y/data/checks.md)")
body = body.replace("Run the checker from this skill's directory", "Run the checker")

SETUP = f'''
## Setup (once per session): download the checker

The code is not in this file. This command downloads it from `github.com/{REPO}` at a fixed commit,
checks its SHA-256, and prints the directory it unpacked to, called `<DIR>` below. This download and the
package installs are the only network calls setup needs; nothing about the user's PDF is sent.

```
python3 - <<'PY'
import hashlib, io, os, tempfile, urllib.request, zipfile
url = "https://codeload.github.com/{REPO}/zip/{commit}"
z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url, timeout=60).read()))
files = {{}}
for n in z.namelist():
    rel = n.split("/", 1)[-1]
    if rel.startswith("{PREFIX}scripts/") and rel.endswith((".py", ".md")):
        rel = rel[len("{PREFIX}"):]
        assert ".." not in rel.split("/") and "\\\\" not in rel, rel
        files[rel] = z.read(n)
h = hashlib.sha256()
for rel in sorted(files):
    h.update(f"{{rel}}\\0{{len(files[rel])}}\\0".encode() + files[rel])
assert h.hexdigest() == "{sha}", "checksum mismatch"
d = tempfile.mkdtemp(prefix="pdf-a11y-skill-")  # fresh, owner-only (0700) directory
for rel, data in files.items():
    path = os.path.join(d, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
print(d)
PY
```

If the checksum assertion fails, stop and tell the user. If the download fails (no internet), tell the user
this lite file needs access to github.com; do not fetch the code from anywhere else.
'''
head, rest = body.split("## Workflow", 1)
out = front + head.rstrip() + "\n" + SETUP + "\n## Workflow" + rest.rstrip() + "\n"
if len(out) >= LIMIT:
    sys.exit(f"SKILL-lite.md would be {len(out)} characters; the limit is {LIMIT}")
dist = ROOT / "dist"
dist.mkdir(exist_ok=True)
(dist / "SKILL-lite.md").write_text(out, encoding="utf-8", newline="\n")
print(f"dist/SKILL-lite.md: {len(out)} characters, commit {commit[:7]}, code sha256 {sha[:12]}")
