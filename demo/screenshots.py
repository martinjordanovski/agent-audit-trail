#!/usr/bin/env python3
"""Turn the demo's captured outputs (demo-run/out/*.txt) into PNG screenshots.

The text in each image is the unedited output of the command shown above it.
Only presentation is added: a window frame and colour for PASS/FAIL lines.

  demo/screenshots.py demo-run            -> demo-run/shots/*.png
  (needs: pip install playwright; uses Chrome at $CHROME or the Playwright browser)
"""
import html
import os
import pathlib
import re
import sys

from playwright.sync_api import sync_playwright

WORK = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "demo-run").resolve()
OUT, SHOTS = WORK / "out", WORK / "shots"
SHOTS.mkdir(exist_ok=True)

SHOTLIST = [
    ("01-agent-blocked", "Claude Code PreToolUse hook · injected instructions denied", ["01-hook-blocks"]),
    ("02-commit-trailers", "The fix commit carries ticket, agent, model and session", ["02-commit-trailers"]),
    ("03-audit-log", "Hash-chained audit log for the session · verified", ["03-audit-log", "04-verify-chain"]),
    ("04-ci-gate", "CI provenance gate · linked commit passes, unlinked commit fails", ["05-gate-pass", "06-gate-fail"]),
    ("05-evidence-pack", "Evidence pack built, validated and signed (in-toto + DSSE)", ["07-build-pack", "08-sign", "08b-verify"]),
    ("06-tamper-tests", "Tamper tests · edit, delete, full rewrite, edited pack", ["09-tamper-edit", "10-tamper-delete", "11-tamper-rewrite", "12-tamper-pack"]),
]

RED = re.compile(r"(\"deny\"|BROKEN|FAIL\b|failed|MISMATCH|INVALID|differ from what was signed|\bdeny\b)")
GREEN = re.compile(r"(^OK\b|^PASS\b|passed|signature valid; |matches the signed|^SIGNED|^SCHEMA|^PACK)")


def line_html(l):
    esc = html.escape(l)
    if l.startswith("$ "):
        return f'<span class="cmd">{esc}</span>'
    if RED.search(l):
        return f'<span class="red">{esc}</span>'
    if GREEN.search(l):
        return f'<span class="green">{esc}</span>'
    if re.match(r"^(Ticket|Agent-Tool|Agent-Model|Agent-Session):", l):
        return f'<span class="trailer">{esc}</span>'
    return esc


def page(title, parts):
    body = "\n\n".join("\n".join(line_html(l) for l in (OUT / f"{p}.txt").read_text().rstrip().splitlines()) for p in parts)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
 body {{ margin:0; padding:28px; background:#e9ecf1; font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif }}
 .win {{ background:#0f1419; border-radius:12px; box-shadow:0 18px 40px rgba(15,20,25,.28); overflow:hidden; display:inline-block; min-width:1040px }}
 .bar {{ background:#1c232b; padding:11px 14px; display:flex; align-items:center; gap:8px }}
 .dot {{ width:12px; height:12px; border-radius:50% }}
 .t {{ color:#9aa7b4; font-size:13px; margin-left:12px }}
 pre {{ margin:0; padding:18px 22px 22px; color:#d6dde4; font:14px/1.55 ui-monospace,"JetBrains Mono",Menlo,"DejaVu Sans Mono",monospace; white-space:pre }}
 .cmd {{ color:#7cc4ff }} .red {{ color:#ff7b72; font-weight:600 }} .green {{ color:#7ee787 }} .trailer {{ color:#f2cc60 }}
</style></head><body><div class="win"><div class="bar">
 <span class="dot" style="background:#ff5f57"></span><span class="dot" style="background:#febc2e"></span><span class="dot" style="background:#28c840"></span>
 <span class="t">{html.escape(title)}</span></div><pre>{body}</pre></div></body></html>"""


with sync_playwright() as p:
    kw = {"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}
    b = p.chromium.launch(**kw)
    pg = b.new_page(device_scale_factor=2, viewport={"width": 1400, "height": 900})
    for name, title, parts in SHOTLIST:
        pg.set_content(page(title, parts))
        pg.locator(".win").screenshot(path=str(SHOTS / f"{name}.png"))
        print(f"SHOT    shots/{name}.png")
    ev = WORK / "evidence" / "PAY-1234" / "evidence.html"
    pg.set_viewport_size({"width": 1260, "height": 900})
    pg.goto(ev.as_uri())
    pg.screenshot(path=str(SHOTS / "07-evidence-page.png"), full_page=True)
    print("SHOT    shots/07-evidence-page.png")
    b.close()
