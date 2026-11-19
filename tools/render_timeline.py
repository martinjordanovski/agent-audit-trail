#!/usr/bin/env python3
"""Render a two-lane session timeline (agent telemetry vs audit hook) as HTML.

  render_timeline.py session.json > timeline.html
session.json: {session_id, ticket, repo, branch, user, claude_code, source,
               events:[{t, lane: cc|hook, name, detail, kind: info|warn|bad, join?, hash?}]}
"""
import html
import json
import sys

d = json.load(open(sys.argv[1]))
e = html.escape
joins = {}
for ev in d["events"]:
    if ev.get("join"):
        joins.setdefault(ev["join"], len(joins))

rows = []
for ev in d["events"]:
    j = ev.get("join")
    tag = f'<span class="join">tool_use_id {e(j[:14])}…</span>' if j else ""
    h = f'<span class="hash">#{e(ev["hash"])}</span>' if ev.get("hash") else ""
    card = f'''<div class="card {ev["kind"]}"><div class="nm">{e(ev["name"])}</div>
      <div class="dt">{e(ev["detail"])}</div><div class="tags">{tag}{h}</div></div>'''
    left = card if ev["lane"] == "cc" else ""
    right = card if ev["lane"] == "hook" else ""
    rows.append(f'<div class="row"><div class="lane">{left}</div><div class="time mono">{e(ev["t"])}</div><div class="lane">{right}</div></div>')

print(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
 * {{ box-sizing:border-box }}
 body {{ margin:0; background:#f6f7f9; font:15px/1.45 -apple-system,"Segoe UI",Inter,Helvetica,Arial,sans-serif; color:#18202a }}
 .wrap {{ width:1240px; padding:34px 40px 30px }}
 .mono {{ font-family:ui-monospace,"JetBrains Mono",Menlo,"DejaVu Sans Mono",monospace }}
 h1 {{ font-size:25px; margin:0 0 4px; letter-spacing:-.01em }}
 .sub {{ color:#5d6b7a; font-size:14px }}
 .meta {{ margin:14px 0 22px; display:flex; gap:8px; flex-wrap:wrap }}
 .pill {{ background:#fff; border:1px solid #e3e7ec; border-radius:999px; padding:3px 11px; font-size:13px }}
 .pill b {{ font-weight:600 }}
 .heads, .row {{ display:grid; grid-template-columns:1fr 128px 1fr; gap:14px; align-items:center }}
 .heads div {{ font-size:12px; letter-spacing:.08em; text-transform:uppercase; color:#5d6b7a; font-weight:600; padding-bottom:6px }}
 .heads div:nth-child(2) {{ text-align:center }}
 .row {{ position:relative; min-height:62px }}
 .time {{ text-align:center; font-size:13px; color:#5d6b7a; background:#f6f7f9; position:relative; z-index:1 }}
 .rows {{ position:relative }} .rail {{ position:absolute; left:50%; top:0; bottom:0; width:2px; margin-left:-1px; background:#dde2e8 }}
 .card {{ background:#fff; border:1px solid #e3e7ec; border-left:4px solid #8a99aa; border-radius:10px; padding:9px 13px; margin:5px 0 }}
 .card.warn {{ border-left-color:#d68b00 }} .card.bad {{ border-left-color:#c4321f; background:#fff5f4 }}
 .nm {{ font-weight:650; font-family:ui-monospace,Menlo,"DejaVu Sans Mono",monospace; font-size:14px }}
 .card.bad .nm {{ color:#b42318 }}
 .dt {{ color:#46525f; font-size:13.5px; margin-top:1px }}
 .tags {{ margin-top:4px; display:flex; gap:8px }}
 .join {{ font:12px ui-monospace,Menlo,monospace; background:#eaf2ff; color:#1f5bb5; border-radius:6px; padding:1px 7px }}
 .hash {{ font:12px ui-monospace,Menlo,monospace; background:#f0f2f4; color:#56616d; border-radius:6px; padding:1px 7px }}
 .foot {{ margin-top:18px; font-size:12.5px; color:#5d6b7a }}
</style></head><body><div class="wrap" style="position:relative">
 <h1>One live session, two independent records</h1>
 <div class="sub">Claude Code's own telemetry (left) and the hash-chained audit hook (right), joined on <span class="mono">tool_use_id</span>.</div>
 <div class="meta">
  <span class="pill">ticket <b>{e(d['ticket'])}</b></span><span class="pill">repo <b>{e(d['repo'])}</b></span>
  <span class="pill">user <b>{e(d['user'])}</b></span><span class="pill">Claude Code <b>{e(d['claude_code'])}</b></span>
  <span class="pill mono">session {e(d['session_id'][:13])}…</span></div>
 <div class="heads"><div>Claude Code telemetry (OTel)</div><div>UTC</div><div>Audit hook (hash chain)</div></div>
 <div class="rows"><div class="rail"></div>{''.join(rows)}</div>
 <div class="foot">Source: {e(d['source'])}. Plugin, MCP, API-request and test-run events omitted for space.</div>
</div></body></html>""")
