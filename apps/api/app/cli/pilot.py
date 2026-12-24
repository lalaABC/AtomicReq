# ruff: noqa: E501  （内嵌标注页 HTML/CSS 保持单行紧凑）

"""Agent assembly pilot: run / workbook / score（Phase 6 验收闭环）."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from sqlmodel import Session, select

from app.core.db import engine
from app.models import Tenant
from app.services import pilot_service

# 真实 brief 抽取时要求命中的动作信号（与 13 个能力模板对齐）。
ACTION_SIGNALS = [
    "导出",
    "导入",
    "删除",
    "新增",
    "添加",
    "审批",
    "审核",
    "通知",
    "同步",
    "支付",
    "付款",
    "退款",
    "详情",
    "列表",
    "修改",
    "编辑",
    "上下架",
    "状态变更",
]


def _tenant(session: Session, code: str) -> Tenant:
    tenant = session.exec(select(Tenant).where(Tenant.code == code)).first()
    if tenant is None:
        raise SystemExit(f"Tenant not found: {code}")
    return tenant


def run_command(args) -> None:
    briefs = None
    if args.briefs:
        raw = [
            json.loads(line)
            for line in Path(args.briefs).expanduser().read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        briefs = [
            {
                "brief_id": item.get("brief_id"),
                "project": item.get("project"),
                "text": item["text"],
            }
            for item in raw
        ]
    with Session(engine) as session:
        tenant = _tenant(session, args.tenant_code)
        report = pilot_service.run_pilot(session, tenant.id, briefs)
    output = Path(args.out).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        key: report[key]
        for key in (
            "total",
            "recognized",
            "recognition_rate",
            "template_matched",
            "template_accuracy",
            "atom_matched",
            "atom_coverage",
            "review_required",
            "avg_rule_count",
            "avg_process_count",
            "requires_annotation",
        )
        if key in report
    }
    print(json.dumps({**summary, "out": str(output)}, ensure_ascii=False, indent=2))


def workbook_command(args) -> None:
    report = json.loads(Path(args.report).expanduser().read_text(encoding="utf-8"))
    rows = pilot_service.build_workbook(report)
    output = Path(args.out).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=pilot_service.WORKBOOK_HEADERS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print(
        json.dumps(
            {
                "rows": len(rows),
                "out": str(output),
                "hint": "填「人工决策」与「是否准确」两列后运行 pilot score",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def score_command(args) -> None:
    report = json.loads(Path(args.report).expanduser().read_text(encoding="utf-8"))
    with Path(args.annotations).expanduser().open(encoding="utf-8-sig") as handle:
        annotations = list(csv.DictReader(handle))
    metrics = pilot_service.score_annotations(report, annotations)
    merged_out = Path(args.report).expanduser().with_name("report_annotated.json")
    merged_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    output = Path(args.out).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {**metrics, "out": str(output), "annotated_report": str(merged_out)},
            ensure_ascii=False,
            indent=2,
        )
    )


def gen_briefs_command(args) -> None:
    """从真实报价存档语料生成项目 brief：一个真实项目 1–3 条含动作信号的需求行。"""
    from app.cli.pilot_helpers import load_projects, make_briefs

    projects = load_projects(Path(args.context).expanduser(), ACTION_SIGNALS)
    briefs = make_briefs(projects, args.seed, args.max_lines, args.count)
    output = Path(args.out).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        for item in briefs:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(
        json.dumps(
            {
                "projects_scanned": len(projects),
                "briefs": len(briefs),
                "out": str(output),
                "note": "brief 文本来自真实报价存档（context.jsonl 需求行），仅拼接、未改写。",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


ANNOTATE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Agent 装配候选人工标注</title>
<style>
:root{--bg:#f5f7fa;--card:#fff;--border:#e2e8ee;--text:#323251;--muted:#6e6e86;--ok:#00c48c;--no:#ef4444;--edit:#f59e0b;--pri:#377dff}
*{box-sizing:border-box}body{margin:0;font-family:"Noto Sans SC","PingFang SC",sans-serif;background:var(--bg);color:var(--text)}
header{position:sticky;top:0;z-index:9;background:#fff;border-bottom:1px solid var(--border);padding:10px 20px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
h1{font-size:15px;margin:0}
.prog{font-size:13px;color:var(--muted)}
.prog b{color:var(--pri)}
button{border:1px solid var(--border);background:#fff;border-radius:8px;padding:6px 12px;font-size:13px;cursor:pointer}
button:hover{background:#f2f5fa}
main{max-width:960px;margin:0 auto;padding:16px}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:14px 16px;margin-bottom:12px}
.card .meta{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0;align-items:center}
.id{font-family:monospace;font-size:12px;color:var(--muted)}
.proj{font-size:12px;color:var(--muted)}
.text{font-size:14px;line-height:1.6}
.chip{font-size:12px;border:1px solid var(--border);border-radius:999px;padding:2px 10px;color:var(--muted);white-space:nowrap}
.chip.t{color:var(--pri);border-color:var(--pri)}
.chip.a{color:var(--ok);border-color:var(--ok)}
.chip.miss{color:var(--no);border-color:var(--no)}
.sugg{font-size:12px;color:var(--muted)}
.dec{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;align-items:center}
.dec button{padding:7px 16px;border-radius:999px}
.dec button.on-ok{background:var(--ok);border-color:var(--ok);color:#fff}
.dec button.on-no{background:var(--no);border-color:var(--no);color:#fff}
.dec button.on-edit{background:var(--edit);border-color:var(--edit);color:#fff}
.acc{display:flex;gap:8px}
.acc button.on{background:var(--pri);border-color:var(--pri);color:#fff}
.note{flex:1;min-width:220px;border:1px solid var(--border);border-radius:8px;padding:7px 10px;font-size:13px}
.footer{position:sticky;bottom:0;background:#fff;border-top:1px solid var(--border);padding:10px 20px;display:flex;gap:10px;justify-content:flex-end}
.footer button.primary{background:var(--pri);border-color:var(--pri);color:#fff;padding:9px 22px;font-size:14px}
.hint{font-size:12px;color:var(--muted);line-height:1.8}
</style>
</head>
<body>
<header>
  <h1>Agent 装配候选 · 人工标注</h1>
  <span class="prog">已标注 <b id="done">0</b> / <b id="total">0</b></span>
  <button id="imp">导入 CSV 续标</button>
  <input type="file" id="file" accept=".csv" style="display:none">
</header>
<main id="list"></main>
<div class="footer">
  <span class="hint">通过/拒绝/修改 + 是否准确，点「导出 CSV」覆盖 <b>annotations_real.csv</b>，再运行 <b>pilot score</b></span>
  <button id="exp" class="primary">导出 CSV</button>
</div>
<script>
const DATA = __DATA__;
const state = {};
function el(tag, cls, text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
function render(){
  const list = document.getElementById('list'); list.innerHTML='';
  let done=0;
  for(const d of DATA){
    const s = state[d.brief_id] = state[d.brief_id]||{dec:'',acc:null,note:''};
    if(s.dec)done++;
    const card = el('div','card');
    card.append(el('div','meta'));
    const meta = card.querySelector('.meta');
    meta.append(el('span','id','#'+d.brief_id));
    if(d.project)meta.append(el('span','proj',d.project));
    card.append(el('div','text',d.text));
    const chips = el('div','meta'); card.append(chips);
    if(d.action)chips.append(el('span','chip','动作 '+d.action));
    if(d.object)chips.append(el('span','chip','对象 '+d.object));
    if(d.template)chips.append(el('span','chip t','模板 '+d.template));
    else chips.append(el('span','chip miss','无模板命中'));
    if(d.atom)chips.append(el('span','chip a','原子 '+d.atom));
    if(d.missing)chips.append(el('span','chip miss','待补 '+d.missing));
    card.append(el('div','sugg','建议：'+d.suggest));
    const dec = el('div','dec'); card.append(dec);
    [['通过','ok'],['拒绝','no'],['修改','edit']].forEach(([label,tone])=>{
      const b = el('button', s.dec===label?'on-'+tone:'', label);
      b.onclick=()=>{s.dec = s.dec===label?'':label; s.acc = (label==='通过')?1:(label==='拒绝'?0:s.acc); render()};
      dec.append(b);
    });
    const acc = el('div','acc');
    [['准确',1],['不准确',0]].forEach(([label,v])=>{
      const b = el('button', s.acc===v?'on':'', label);
      b.onclick=()=>{s.acc = s.acc===v?null:v; render()};
      acc.append(b);
    });
    dec.append(acc);
    const note = el('input','note'); note.placeholder='修改说明（修改时填）'; note.value=s.note;
    note.oninput=()=>{s.note=note.value};
    dec.append(note);
    list.append(card);
  }
  document.getElementById('done').textContent=done;
  document.getElementById('total').textContent=DATA.length;
}
function exportCsv(){
  const head=['brief_id','项目','简报文本','识别动作','识别对象','匹配模板','匹配原子','待补项','建议决策','人工决策','人工修改说明','是否准确'];
  const lines=[head.join(',')];
  for(const d of DATA){
    const s=state[d.brief_id]||{dec:'',acc:null,note:''};
    const row=[d.brief_id,d.project,d.text,d.action,d.object,d.template,d.atom,d.missing,d.suggest,s.dec,s.note,s.acc===null?'':String(s.acc)];
    lines.push(row.map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(','));
  }
  const blob=new Blob(['\ufeff'+lines.join('\\n')],{type:'text/csv;charset=utf-8'});
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='annotations_real.csv';a.click();
}
function importCsv(file){
  const reader=new FileReader();
  reader.onload=()=>{
    const lines=reader.result.split(/\\r?\\n/).slice(1);
    for(const line of lines){
      if(!line.trim())continue;
      const m=line.match(/^"([^"]*)","([^"]*)","([^"]*)","([^"]*)","([^"]*)","([^"]*)","([^"]*)","([^"]*)","([^"]*)","([^"]*)","([^"]*)","(\\d?)"$/);
      if(!m)continue;
      state[m[1]]={dec:m[10],note:m[11],acc:m[12]===''?null:Number(m[12])};
    }
    render();
  };
  reader.readAsText(file,'utf-8');
}
document.getElementById('exp').onclick=exportCsv;
document.getElementById('imp').onclick=()=>document.getElementById('file').click();
document.getElementById('file').onchange=e=>{if(e.target.files[0])importCsv(e.target.files[0])};
render();
</script>
</body>
</html>
"""


def annotate_command(args) -> None:
    report = json.loads(Path(args.report).expanduser().read_text(encoding="utf-8"))
    rows = pilot_service.build_workbook(report)
    data = [
        {
            "brief_id": row["brief_id"],
            "project": row["项目"],
            "text": row["简报文本"],
            "action": row["识别动作"],
            "object": row["识别对象"],
            "template": row["匹配模板"],
            "atom": row["匹配原子"],
            "missing": row["待补项"],
            "suggest": row["建议决策"],
        }
        for row in rows
    ]
    output = Path(args.out).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        ANNOTATE_HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False)),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "rows": len(data),
                "out": str(output),
                "hint": "浏览器打开后逐条点选，最后「导出 CSV」覆盖 annotations_real.csv",
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent assembly pilot（Phase 6 验收）")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="跑批：内置 20 条规则基线，或 --briefs 指定真实 brief")
    run.add_argument("--tenant-code", default="default")
    run.add_argument("--briefs", default=None, help="JSONL：{brief_id?, project?, text}")
    run.add_argument("--out", default="var/agent_pilot/report.json")
    run.set_defaults(func=run_command)

    gen = sub.add_parser("gen-briefs", help="从 context.jsonl 抽取真实项目 brief")
    gen.add_argument("--context", default="../../var/extract/full/context.jsonl")
    gen.add_argument("--count", type=int, default=30)
    gen.add_argument("--max-lines", type=int, default=3)
    gen.add_argument("--seed", type=int, default=20261119)
    gen.add_argument("--out", default="var/agent_pilot/real_briefs.jsonl")
    gen.set_defaults(func=gen_briefs_command)

    wb = sub.add_parser("workbook", help="由 report 生成人工标注 CSV")
    wb.add_argument("--report", default="var/agent_pilot/report.json")
    wb.add_argument("--out", default="var/agent_pilot/annotations.csv")
    wb.set_defaults(func=workbook_command)

    score = sub.add_parser("score", help="合并人工标注，统计 Phase 6 验收指标")
    score.add_argument("--report", default="var/agent_pilot/report.json")
    score.add_argument("--annotations", default="var/agent_pilot/annotations.csv")
    score.add_argument("--out", default="var/agent_pilot/metrics.json")
    score.set_defaults(func=score_command)

    annotate = sub.add_parser("annotate", help="生成浏览器点选标注页（替代手填 CSV）")
    annotate.add_argument("--report", default="var/agent_pilot/report_real.json")
    annotate.add_argument("--out", default="var/agent_pilot/annotate.html")
    annotate.set_defaults(func=annotate_command)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
