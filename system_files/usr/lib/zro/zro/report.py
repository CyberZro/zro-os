"""Client reports: one JSON file of findings, three designs, one PDF."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from . import cases, core, evidence

STYLES = {
    "signal": "Dark cover, light pages. The full report for a security test.",
    "ledger": "Light and dense, evidence tables first. For technical teams and auditors.",
    "brief": "Two pages for the person who signs off. No technical detail.",
}
LEVELS = ("Critical", "High", "Medium", "Low", "Info")
TEMPLATE = {
    "title": "", "client": "", "case": "", "date": "", "division": "RED", "prepared_by": "CyberZro", "version": "0.1 draft",
    "summary": "", "scope": [], "method": "", "limits": "", "evidence_head": "",
    "findings": [{"id": "F-01", "title": "", "severity": "Medium", "asset": "", "what": "", "impact": "", "evidence": [],
                  "steps": [], "fix": "", "owner": "", "status": "Open", "reference": ""}],
    "next_steps": [],
}


def e(value) -> str:
    return html.escape(str(value or ""))


def paragraphs(text: str) -> str:
    return "".join(f"<p>{e(p.strip())}</p>" for p in re.split(r"\n\s*\n", text or "") if p.strip())


def check(data: dict) -> list[str]:
    """A client report with gaps should not leave this PC looking finished."""
    problems = [f"{k} is empty" for k in ("title", "client", "date", "summary", "method", "limits") if not data.get(k)]
    if not data.get("scope"):
        problems.append("scope is empty")
    for f in data.get("findings", []):
        name = f.get("id") or "a finding"
        problems += [f"{name}: {k} is empty" for k in ("title", "asset", "what", "impact", "fix") if not f.get(k)]
        if f.get("severity") not in LEVELS:
            problems.append(f"{name}: severity must be one of {', '.join(LEVELS)}")
        if not f.get("evidence"):
            problems.append(f"{name}: no evidence is listed")
    return problems


def _rank(findings: list[dict]) -> list[dict]:
    return sorted(findings, key=lambda f: LEVELS.index(f["severity"]) if f.get("severity") in LEVELS else 9)


def _level(name: str) -> str:
    return f'<span class="level l-{e(name).lower()}">{e(name)}</span>'


def _counts(findings: list[dict]) -> str:
    return '<table class="counts"><tr>' + "".join(
        f'<td class="l-{l.lower()}"><b>{sum(f["severity"] == l for f in findings)}</b><span>{l}</span></td>' for l in LEVELS
    ) + "</tr></table>"


def _facts(rows: list[tuple[str, str]]) -> str:
    return '<table class="facts">' + "".join(f"<tr><th>{e(k)}</th><td>{v}</td></tr>" for k, v in rows if v) + "</table>"


def _finding(f: dict) -> str:
    proof = "".join(f"<tr><td>{e(x.get('ref'))}</td><td>{e(x.get('note'))}</td><td class='hash'>{e(x.get('sha256'))}</td></tr>"
                    for x in f.get("evidence", []))
    steps = "".join(f"<li>{e(s)}</li>" for s in f.get("steps", []))
    return f"""<section class="finding">
<header><span class="fid">{e(f['id'])}</span>{_level(f['severity'])}<h3>{e(f['title'])}</h3></header>
{_facts([('Affected', e(f.get('asset'))), ('Status', e(f.get('status'))), ('Owner', e(f.get('owner'))),
         ('Reference', e(f.get('reference')))])}
<h4>What we found</h4>{paragraphs(f.get('what'))}
<h4>Why it matters</h4>{paragraphs(f.get('impact'))}
{f'<h4>How to repeat it</h4><ol>{steps}</ol>' if steps else ''}
<h4>Evidence</h4><table class="proof"><thead><tr><th>Item</th><th>What it shows</th><th>SHA-256</th></tr></thead>
<tbody>{proof}</tbody></table>
<h4>How to fix it</h4>{paragraphs(f.get('fix'))}</section>"""


def _index(findings: list[dict]) -> str:
    return """<table class="index"><thead><tr><th>ID</th><th>Severity</th><th>Finding</th><th>Affected</th><th>Status</th></tr>
</thead><tbody>""" + "".join(
        f"<tr><td class='fid'>{e(f['id'])}</td><td>{_level(f['severity'])}</td><td>{e(f['title'])}</td>"
        f"<td>{e(f['asset'])}</td><td>{e(f['status'])}</td></tr>" for f in findings) + "</tbody></table>"


def _list(items: list) -> str:
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def render(data: dict, style: str) -> str:
    if style not in STYLES:
        raise core.ZroError(f"Styles: {', '.join(STYLES)}.")
    findings = _rank(data["findings"])
    folder = core.SHARE / "reports"
    banner = f'<p class="sample">{e(data["sample"])}</p>' if data.get("sample") else ""
    division = e(data.get("division", "")).upper()
    facts = _facts([("Client", e(data["client"])), ("Case", e(data.get("case"))), ("Date", e(data["date"])),
                    ("Version", e(data.get("version"))), ("Prepared by", e(data.get("prepared_by")))])
    mark = (folder / "mark.png").as_uri()
    lockup = (folder / "lockup.png").as_uri()
    head = f'<p class="division d-{division.lower()}"><i></i>{division}</p>'
    if style == "signal":
        body = f"""<section class="cover"><img class="lockup" src="{lockup}" alt="CyberZro">
<div class="covertext">{head}<h1>{e(data['title'])}</h1>{facts}</div>{banner}</section>
<section><h2>Summary</h2>{paragraphs(data['summary'])}{_counts(findings)}{_index(findings)}</section>
<section><h2>Scope and method</h2>{_list(data['scope'])}{paragraphs(data['method'])}
<h4>Limits</h4>{paragraphs(data['limits'])}</section>
<section class="break"><h2>Findings</h2>{''.join(map(_finding, findings))}</section>
<section class="next"><h2>Next steps</h2>{_list(data['next_steps'])}</section>"""
    elif style == "ledger":
        body = f"""<header class="top"><img class="mark" src="{mark}" alt="CyberZro"><div>{head}<h1>{e(data['title'])}</h1></div>
{facts}</header>{banner}
<section><h2>Finding register</h2>{_counts(findings)}{_index(findings)}</section>
<section><h2>Summary</h2>{paragraphs(data['summary'])}</section>
<section class="two"><div><h2>Scope</h2>{_list(data['scope'])}</div>
<div><h2>Method and limits</h2>{paragraphs(data['method'])}{paragraphs(data['limits'])}</div></section>
<section class="break"><h2>Detail</h2>{''.join(map(_finding, findings))}</section>
<section class="next"><h2>Next steps</h2>{_list(data['next_steps'])}</section>"""
    else:
        top = "".join(f"""<tr><td>{_level(f['severity'])}<br><span class="fid">{e(f['id'])}</span></td><td><b>{e(f['title'])}</b>{paragraphs(f['impact'])}</td>
<td>{paragraphs(f['fix'])}</td><td>{e(f.get('owner'))}</td></tr>""" for f in findings if f["severity"] != "Info")
        body = f"""<header class="top"><img class="mark" src="{mark}" alt="CyberZro"><div>{head}<h1>{e(data['title'])}</h1></div>
</header>{banner}<section class="lead">{paragraphs(data['summary'])}</section>{_counts(findings)}
<section><h2>What needs a decision</h2><table class="decide"><thead><tr><th>Severity</th><th>Risk</th><th>Fix</th><th>Owner</th>
</tr></thead><tbody>{top}</tbody></table></section>
<section class="next"><h2>Next steps</h2>{_list(data['next_steps'])}</section>
<section><h2>What this does and does not cover</h2>{paragraphs(data['limits'])}{facts}</section>"""
    seal = f'<p class="seal">Evidence ledger head: <span>{e(data["evidence_head"])}</span></p>' if data.get("evidence_head") else ""
    css = (folder / "base.css").read_text() + (folder / f"{style}.css").read_text()
    foot = json.dumps(f"{data['client']}  |  {data.get('sample') or 'Confidential'}", ensure_ascii=False)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(data["title"])}</title>'
            f'<meta name="author" content="CyberZro"><style>{css}\n@page {{ @bottom-left {{ content: {foot}; }} }}</style></head>'
            f'<body class="{style}">{body}{seal}</body></html>')


def start(case_id: str) -> Path:
    record = cases.load(case_id)
    if not cases.is_open(case_id):
        raise core.ZroError(f"{case_id} is locked. Open it first: zro case open {case_id}")
    path = cases.mount_point(case_id) / "reports/report.json"
    if path.exists():
        raise core.ZroError(f"{path} already exists.")
    data = {**TEMPLATE, "client": record["client"], "case": case_id, "scope": record["scope"],
            "date": core.now().astimezone().strftime("%B %-d, %Y")}
    core.write_private(path, json.dumps(data, indent=2))
    return path


def build_file(source: Path, target: Path, style: str) -> Path:
    page = target.with_suffix(".html")
    data = json.loads(source.read_text(encoding="utf-8"))
    core.write_private(page, render(data, style))
    try:
        core.run(["weasyprint", str(page), str(target)], timeout=300)
    finally:
        page.unlink(missing_ok=True)
    return target


def build(case_id: str, style: str) -> Path:
    if not cases.is_open(case_id):
        raise core.ZroError(f"{case_id} is locked. Open it first: zro case open {case_id}")
    folder = cases.mount_point(case_id) / "reports"
    source = folder / "report.json"
    if not source.exists():
        raise core.ZroError(f"Start the report first: zro report new {case_id}")
    data = json.loads(source.read_text(encoding="utf-8"))
    ledger = evidence.verify(case_id)
    problems = check(data) + ledger["problems"]
    known = {x["file"]: x["sha256"] for x in evidence.entries(case_id)}
    for finding in data.get("findings", []):
        for item in finding.get("evidence", []):
            if item.get("ref") not in known:
                problems.append(f"{finding.get('id')}: {item.get('ref')} is not in the evidence ledger")
            else:
                item["sha256"] = known[item["ref"]]
    if problems:
        raise core.ZroError("The report is not ready:\n  " + "\n  ".join(problems))
    data["evidence_head"] = ledger["head"]
    core.write_private(source, json.dumps(data, indent=2, ensure_ascii=False))
    return build_file(source, folder / f"{case_id}-{style}.pdf", style)
