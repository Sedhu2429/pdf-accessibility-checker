"""End-to-end MCP test: starts the stdio server and talks to it with the official MCP client.
Run: python tests/test_mcp.py [SKILL_DIR]     Needs: mcp (Python 3.10+), reportlab, pypdf, pypdfium2, pillow."""
import asyncio
import os
import sys
import tempfile

SKILL = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    os.path.dirname(__file__), "..", "skills", "pdf-accessibility-checker"))
SCRIPTS = os.path.join(SKILL, "scripts")

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

FAILS, PASSES = [], 0


def check(name, cond, detail=""):
    global PASSES
    if cond:
        PASSES += 1
    else:
        FAILS.append(name)
        print("FAIL:", name, str(detail)[:300])


def g(obj, *names):
    """Attribute access that tolerates MCP SDK 1.x (camelCase) and 2.x (snake_case) client models."""
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    raise AttributeError(names)


root = tempfile.mkdtemp(prefix="pdfa11y-mcp-")
outside = tempfile.mkdtemp(prefix="pdfa11y-outside-")
pdf = os.path.join(root, "sample.pdf")
c = canvas.Canvas(pdf)
c.setFillGray(0.7); c.setFont("Helvetica", 14)
c.drawString(72, 700, "Pale grey text that fails contrast; contact jane.doe@example.com")
c.save()
other = os.path.join(outside, "elsewhere.pdf")
c = canvas.Canvas(other); c.drawString(72, 700, "x"); c.save()


async def main():
    env = dict(os.environ, PYTHONPATH=SCRIPTS, PDF_A11Y_ROOTS=root)
    env.pop("PDF_A11Y_ALLOW_OFF", None)
    params = StdioServerParameters(command=sys.executable, args=["-m", "pdf_a11y.mcp_server"], env=env)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            check("tool listed", [t.name for t in tools] == ["check_pdf_accessibility"], [t.name for t in tools])
            props = g(tools[0], "inputSchema", "input_schema").get("properties", {})
            check("schema has source/privacy", "source" in props and "privacy" in props, props.keys())
            check("no password argument exposed", "password" not in props)

            res = await s.call_tool("check_pdf_accessibility", {"source": pdf})
            text = res.content[0].text
            check("markdown report returned", "# PDF accessibility report" in text and "## Failures" in text, text[:200])
            check("PII redacted in output", "jane.doe@example.com" not in text)
            check("contrast flagged", "Colour contrast" in text and "Low contrast" in text, text[:400])
            check("untrusted-data notice present", "untrusted" in text.lower())

            res = await s.call_tool("check_pdf_accessibility", {"source": pdf, "include_screenshots": True})
            imgs = [x for x in res.content if getattr(x, "type", "") == "image"]
            check("screenshots returned as images", len(imgs) >= 1 and g(imgs[0], "mimeType", "mime_type") == "image/png", [x.type for x in res.content])
            check("temp screenshot path not leaked", "pdf-a11y-shots" not in res.content[0].text)

            res = await s.call_tool("check_pdf_accessibility", {"source": pdf, "privacy": "strict", "include_screenshots": True})
            check("strict returns no images", not [x for x in res.content if getattr(x, "type", "") == "image"])

            res = await s.call_tool("check_pdf_accessibility", {"source": other})
            check("outside-root path refused", "Refused" in res.content[0].text and "outside" in res.content[0].text, res.content[0].text)
            res = await s.call_tool("check_pdf_accessibility", {"source": os.path.join(root, "..", os.path.basename(outside), "elsewhere.pdf")})
            check("path traversal refused", "Refused" in res.content[0].text, res.content[0].text)
            res = await s.call_tool("check_pdf_accessibility", {"source": pdf, "privacy": "off"})
            check("privacy=off refused", "Refused" in res.content[0].text, res.content[0].text)
            res = await s.call_tool("check_pdf_accessibility", {"source": "https://169.254.169.254/latest/meta-data/"})
            check("metadata URL refused", "non-public" in res.content[0].text or "Refused" in res.content[0].text, res.content[0].text)
            res = await s.call_tool("check_pdf_accessibility", {"source": pdf, "max_pages": 0})
            check("bad max_pages refused", "Refused" in res.content[0].text)


asyncio.run(main())
print(f"\n{PASSES} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
