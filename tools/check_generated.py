#!/usr/bin/env python3
"""Fail if generated files are stale: instruction files vs tools/build_adapters.py, and dist/SKILL.md vs the sources.
Compares decoded contents (not compressed bytes, which differ between zlib builds)."""
import base64, gzip, hashlib, io, re, sys, tarfile, importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "pdf-accessibility-checker"
bad = []

spec = importlib.util.spec_from_file_location("ba", ROOT / "tools" / "build_adapters.py")
src = (ROOT / "tools" / "build_adapters.py").read_text(encoding="utf-8")
ns = {"__file__": str(ROOT / "tools" / "build_adapters.py")}
exec(compile(src.split("for rel, text in FILES.items():")[0], "build_adapters", "exec"), ns)
for rel, text in ns["FILES"].items():
    p = ROOT / rel
    if not p.exists() or p.read_text(encoding="utf-8").replace("\r\n", "\n") != text:
        bad.append(f"{rel} is stale: run python tools/build_adapters.py")

dist = (SKILL / "dist" / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
m = re.search(r"-----BEGIN PDFA11Y PAYLOAD-----\n(.*?)\n-----END PDFA11Y PAYLOAD-----", dist, re.S)
raw = base64.b64decode("".join(m.group(1).split()))
sha = hashlib.sha256(raw).hexdigest()
if sha not in dist:
    bad.append("dist/SKILL.md: embedded checksum does not match payload")
with tarfile.open(fileobj=io.BytesIO(gzip.decompress(raw))) as tar:
    packed = {mem.name: tar.extractfile(mem).read() for mem in tar.getmembers()}
want = {str(p.relative_to(SKILL)).replace("\\", "/"): p.read_bytes().replace(b"\r\n", b"\n")
        for p in (SKILL / "scripts").rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md")}
if packed != want:
    diff = sorted(set(packed) ^ set(want)) or [k for k in want if packed.get(k) != want[k]]
    bad.append("dist/SKILL.md payload is stale (" + ", ".join(diff[:5]) + "): run build_single_file.py")
print("generated files are in sync" if not bad else "\n".join(bad))
sys.exit(1 if bad else 0)
