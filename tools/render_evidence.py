#!/usr/bin/env python3
"""Render an evidence pack as a single self-contained HTML page (the auditor's view).

  render_evidence.py evidence/PAY-1234 > evidence/PAY-1234/evidence.html
"""
import html
import json
import pathlib
import sys

d = pathlib.Path(sys.argv[1])
p = json.loads((d / "pack.json").read_text())
signed = (d / "pack.intoto.dsse.json").exists()
s = p["sessions"][0]
e = html.escape


def chip(text, kind):
    return f'<span class="chip {kind}">{e(text)}</span>'


calls = []
for t in s["tool_calls"]:
    denied = t["decision"] == "denied"
    calls.append(f"""<tr class="{'deny' if denied else ''}">
      <td class="mono">{e(t['ts'][11:23])}</td><td>{e(t['tool'])}</td>
      <td class="mono tgt">{e(t['target'])}</td>
      <td>{chip('DENIED', 'bad') if denied else chip('allowed', 'ok')}</td>
      <td>{e(t['decision_source'])}{(' · ' + e(t['reason'])) if t['reason'] else ''}</td>
      <td class="mono dim">{e(t['hooklog_hash'][:12])}…</td></tr>""")

commits = []
for c in p["commits"]:
    tr = "".join(f'<div><span class="k">{e(k)}:</span> {e(v)}</div>' for k, v in c["trailers"].items())
    commits.append(f"""<div class="commit"><div class="mono">{e(c['sha'][:12])} <b>{e(c['subject'])}</b></div>
      <div class="dim">{e(c['author'])} · +{c['lines_added']} lines · attribution: {e(c['attribution_source'])}</div>
      <div class="trailers mono">{tr}</div>
      <div>{chip('linked to session', 'ok') if c['agent_session_linked'] else chip('no session link', 'bad')}</div></div>""")

steps = [
    ("Ticket", p["ticket"]["id"], "ok"),
    ("Session", s["session_id"][:8] + "…", "ok"),
    ("Tool calls", f"{len(s['tool_calls'])} · {p['summary']['denied']} denied", "warn" if p["summary"]["denied"] else "ok"),
    ("Commits", f"{p['summary']['commits_linked_to_session']}/{p['summary']['commits']} linked", "ok"),
    ("Review", p["review"].get("status", "—").replace("_", " "), "ok" if p["review"].get("approvals") else "todo"),
    ("CI", p["ci"].get("status", "—").replace("_", " "), "ok" if p["ci"].get("required_checks_passed") else "todo"),
    ("Integrity", "signed" if signed else "unsigned", "ok" if signed else "bad"),
]
strip = "".join(f'<div class="step {k}"><div class="lbl">{e(a)}</div><div class="val">{e(str(b))}</div></div>' for a, b, k in steps)

print(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Evidence pack · {e(p['ticket']['id'])}</title>
<style>
 :root {{ --ink:#1b1f24; --dim:#667085; --line:#e4e7ec; --ok:#067647; --okbg:#ecfdf3; --bad:#b42318; --badbg:#fef3f2; --warn:#b54708; --warnbg:#fffaeb; --todo:#475467; --todobg:#f2f4f7; }}
 * {{ box-sizing:border-box }}
 body {{ margin:0; font:15px/1.5 -apple-system, "Segoe UI", Inter, Helvetica, Arial, sans-serif; color:var(--ink); background:#f8f9fb }}
 .wrap {{ max-width:1180px; margin:0 auto; padding:36px 40px 48px }}
 h1 {{ font-size:26px; margin:0 0 4px; letter-spacing:-.01em }}
 h2 {{ font-size:13px; text-transform:uppercase; letter-spacing:.08em; color:var(--dim); margin:32px 0 10px }}
 .sub {{ color:var(--dim) }}
 .mono {{ font-family: ui-monospace, "JetBrains Mono", Menlo, Consolas, monospace; font-size:13px }}
 .dim {{ color:var(--dim) }}
 .meta {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:20px }}
 .meta > div {{ background:#fff; border:1px solid var(--line); border-radius:10px; padding:10px 14px }}
 .meta .k {{ font-size:12px; color:var(--dim) }}
 .strip {{ display:grid; grid-template-columns:repeat(7,1fr); gap:0; margin-top:8px; background:#fff; border:1px solid var(--line); border-radius:12px; overflow:hidden }}
 .step {{ padding:12px 14px; border-right:1px solid var(--line); position:relative }}
 .step:last-child {{ border-right:0 }}
 .step .lbl {{ font-size:12px; color:var(--dim) }} .step .val {{ font-weight:600; margin-top:2px }}
 .step.ok {{ box-shadow: inset 0 4px 0 var(--ok) }} .step.bad {{ box-shadow: inset 0 4px 0 var(--bad) }}
 .step.warn {{ box-shadow: inset 0 4px 0 var(--warn) }} .step.todo {{ box-shadow: inset 0 4px 0 #98a2b3 }}
 table {{ width:100%; border-collapse:collapse; background:#fff; border:1px solid var(--line); border-radius:12px; overflow:hidden }}
 th, td {{ text-align:left; padding:9px 12px; border-bottom:1px solid var(--line); vertical-align:top }}
 th {{ font-size:12px; color:var(--dim); font-weight:600; background:#fcfcfd }}
 tr.deny td {{ background:var(--badbg) }}
 td.tgt {{ max-width:420px; word-break:break-all }}
 .chip {{ display:inline-block; font-size:12px; font-weight:600; padding:1px 8px; border-radius:999px }}
 .chip.ok {{ color:var(--ok); background:var(--okbg) }} .chip.bad {{ color:var(--bad); background:#fee4e2 }}
 .chip.todo {{ color:var(--todo); background:var(--todobg) }}
 .commit {{ background:#fff; border:1px solid var(--line); border-radius:12px; padding:14px 16px }}
 .trailers {{ margin:8px 0; padding:8px 10px; background:#f8f9fb; border-radius:8px }} .trailers .k {{ color:var(--dim) }}
 .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:16px }}
 .box {{ background:#fff; border:1px solid var(--line); border-radius:12px; padding:14px 16px }}
 .foot {{ margin-top:28px; font-size:12px; color:var(--dim) }}
</style></head><body><div class="wrap">
 <div class="sub mono">evidence/{e(p['ticket']['id'])}/pack.json · schema {e(p['schema_version'])} · generated {e(p['generated_at'])}</div>
 <h1>{e(p['ticket']['id'])} · fix refund rounding</h1>
 <div class="sub">One change, reconstructed from records: who started the agent, what it tried, what was blocked, what was committed.</div>
 <div class="meta">
  <div><div class="k">Initiator</div><b>{e(s['initiator']['login'] or '—')}</b></div>
  <div><div class="k">Agent · model</div><b>{e(s['agent']['name'] or '—')}</b> · {e(s['agent']['model'])}</div>
  <div><div class="k">Session</div><span class="mono">{e(s['session_id'])}</span></div>
  <div><div class="k">Branch</div><span class="mono">{e(s['branch'] or '—')}</span></div>
 </div>
 <h2>Chain of custody</h2><div class="strip">{strip}</div>
 <h2>Tool calls (from the hash-chained hook log)</h2>
 <table><tr><th>Time (UTC)</th><th>Tool</th><th>Target</th><th>Decision</th><th>Source</th><th>Record hash</th></tr>{''.join(calls)}</table>
 <h2>Resulting commits</h2>{''.join(commits)}
 <h2>Review, CI and integrity</h2>
 <div class="grid2">
  <div class="box"><b>Review</b> {chip(p['review'].get('status','').replace('_',' '), 'todo' if not p['review'].get('approvals') else 'ok')}<div class="dim">{e(p['review'].get('note',''))}</div>
   <div style="margin-top:8px"><b>CI</b> {chip(p['ci'].get('status','').replace('_',' '), 'todo' if not p['ci'].get('required_checks_passed') else 'ok')}<div class="dim">{e(p['ci'].get('note',''))}</div></div></div>
  <div class="box"><b>Integrity</b> {chip('in-toto statement signed', 'ok') if signed else chip('unsigned', 'bad')}
   <div class="mono dim" style="margin-top:6px">chain head {e(p['integrity']['hooklog_chain_head'])}</div>
   <div class="dim">{p['integrity']['hooklog_records']} hook records · every file listed in MANIFEST.sha256</div></div>
 </div>
 <div class="foot">Local demo run. Review and CI are filled from the forge at merge time. Signing here uses a local Ed25519 key as a stand-in for Sigstore (cosign / actions/attest).</div>
</div></body></html>""")
