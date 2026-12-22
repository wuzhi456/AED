#!/usr/bin/env python
"""可运行演示：零模型检测结果的可视化查看器。

纯 Python 标准库（http.server），离线、断网可跑。启动后浏览器打开 http://127.0.0.1:8000
左侧选轨迹，右侧展示"问题 + 代码步骤 + 检测 findings + 证据 + 弃权"。

用法: python demo/app.py [端口，默认 8000]
"""
import json, os, http.server, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "benchmark", "trajectories")
RESULTS = os.path.join(ROOT, "detector", "results")

def traj_ids():
    return sorted(f[:-5] for f in os.listdir(BENCH) if f.endswith(".json"))

def compact_traj(tid):
    t = json.load(open(os.path.join(BENCH, tid + ".json"), encoding="utf-8"))
    steps = []
    for s in t.get("steps", []):
        if s.get("code"):
            steps.append({"step_id": s["step_id"], "kind": "code",
                          "code": s["code"]["source"],
                          "stdout": (s.get("observation") or {}).get("stdout")})
        elif s.get("type") == "answer":
            steps.append({"step_id": s["step_id"], "kind": "answer", "content": s.get("content")})
    return {
        "trajectory_id": tid,
        "question": (t.get("task") or {}).get("question", ""),
        "answer": (t.get("answer") or {}).get("text"),
        "steps": steps,
    }

def get_findings(tid):
    p = os.path.join(RESULTS, tid + ".json")
    if not os.path.exists(p):
        return {"findings": [], "abstentions": [], "coverage": {}}
    return json.load(open(p, encoding="utf-8"))

def api_list():
    out = []
    for tid in traj_ids():
        d = get_findings(tid)
        n = sum(1 for f in d["findings"] if f.get("status") == "primary")
        out.append({"id": tid, "primary": n, "clean": n == 0})
    return out

def api_detail(tid):
    t = compact_traj(tid)
    t["findings"] = get_findings(tid)
    return t

PAGE = r"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8"><title>轨迹错误检测演示</title>
<style>
:root{--bg:#0f1115;--panel:#171a21;--border:#2a2f3a;--fg:#e6e8ee;--dim:#8a93a5;
--red:#ff6b6b;--amber:#ffb84d;--green:#4ddb8a;--blue:#6bb0ff;--code:#10131a}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
background:var(--bg);color:var(--fg);display:flex;height:100vh;overflow:hidden}
aside{width:300px;border-right:1px solid var(--border);background:var(--panel);display:flex;flex-direction:column}
aside h1{font-size:15px;padding:16px;margin:0;border-bottom:1px solid var(--border);color:#fff}
#list{overflow:auto;flex:1;padding:8px}
.item{padding:10px 12px;margin:2px 0;border-radius:6px;cursor:pointer;font-size:13px;
display:flex;justify-content:space-between;align-items:center}
.item:hover{background:#1f2430}
.item.sel{background:#24304a}
.badge{font-size:11px;padding:2px 8px;border-radius:10px}
.badge.ok{background:#173320;color:var(--green)}
.badge.err{background:#3a1d1d;color:var(--red)}
main{flex:1;overflow:auto;padding:24px 32px}
h2{font-size:18px;margin:0 0 4px}
.meta{color:var(--dim);font-size:13px;margin-bottom:20px}
.q{background:var(--panel);border:1px solid var(--border);border-radius:8px;padding:14px 16px;margin-bottom:20px}
.q .label{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.5px}
.step{background:var(--panel);border:1px solid var(--border);border-radius:8px;margin:12px 0;overflow:hidden}
.step .head{padding:8px 14px;background:#1b1f29;font-size:12px;color:var(--dim);border-bottom:1px solid var(--border)}
pre{background:var(--code);padding:12px 14px;margin:0;overflow:auto;font-size:13px;line-height:1.5}
.finding{border-left:3px solid var(--red);background:var(--panel);border:1px solid var(--border);
border-radius:8px;margin:12px 0;padding:12px 14px}
.finding.secondary{border-left-color:var(--amber)}
.finding .tag{font-size:12px;font-weight:600}
.finding .sev{font-size:11px;padding:1px 7px;border-radius:4px;margin-left:8px;background:#3a1d1d;color:var(--red)}
.finding .sev.major{background:#3a2f1a;color:var(--amber)}
.finding .sev.critical{background:#3a1d1d;color:var(--red)}
.finding .msg{font-size:13px;margin:6px 0}
.finding .ev{font-size:12px;color:var(--dim)}
.empty{padding:20px;text-align:center;color:var(--green);font-size:14px}
.section-title{font-size:13px;color:var(--dim);text-transform:uppercase;letter-spacing:.5px;margin:24px 0 8px}
</style></head><body>
<aside><h1>轨迹错误检测 · 零模型</h1><div id="list"></div></aside>
<main id="main"><div class="empty">← 选择一条轨迹查看检测结果</div></main>
<script>
let current=null;
async function loadList(){
  const r=await fetch('/api/list'); const items=await r.json();
  const el=document.getElementById('list'); el.innerHTML='';
  for(const it of items){
    const d=document.createElement('div'); d.className='item'+(it.id===current?' sel':'');
    d.innerHTML=`<span>${it.id}</span><span class="badge ${it.clean?'ok':'err'}">${it.clean?'无错误':'报 '+it.primary}</span>`;
    d.onclick=()=>{current=it.id;loadList();loadDetail(it.id);};
    el.appendChild(d);
  }
}
async function loadDetail(id){
  const r=await fetch('/api/detail?id='+id); const t=await r.json();
  const m=document.getElementById('main');
  let h=`<h2>${t.trajectory_id}</h2><div class="meta">${t.question||''}</div>`;
  h+=`<div class="q"><div class="label">任务问题</div><div>${t.question||''}</div></div>`;
  h+=`<div class="section-title">解题步骤</div>`;
  for(const s of t.steps){
    if(s.kind==='answer'){h+=`<div class="step"><div class="head">${s.step_id} · 答案</div><pre>${esc(s.content||'')}</pre></div>`;}
    else{h+=`<div class="step"><div class="head">${s.step_id} · 代码</div><pre>${esc(s.code||'')}</pre>`+
      (s.stdout!=null?`<div class="head">stdout</div><pre>${esc(String(s.stdout))}</pre>`:'');h+=`</div>`;}
  }
  const fs=t.findings.findings||[];
  h+=`<div class="section-title">检测结果（findings）</div>`;
  if(fs.length===0){h+=`<div class="empty">✓ 未发现错误（clean 轨迹）</div>`;}
  for(const f of fs){
    h+=`<div class="finding ${f.status==='secondary'?'secondary':''}">
      <span class="tag">${f.error_type}</span><span class="sev ${f.severity}">${f.severity}</span>
      <span style="margin-left:8px;color:var(--dim);font-size:12px">${f.rule_id} · ${f.status} · 置信 ${f.confidence}</span>
      <div class="msg">${esc(f.message||'')}</div>
      ${f.evidence?`<div class="ev">证据：${esc(f.evidence.signal||'')}</div>`:''}
      ${f.evidence&&f.evidence.snippet?`<pre>${esc(f.evidence.snippet)}</pre>`:''}
    </div>`;
  }
  const ab=t.findings.abstentions||[];
  if(ab.length){h+=`<div class="section-title">弃权（abstentions）</div>`;
    for(const a of ab){h+=`<div class="ev">· ${a.rule_id}：${esc(a.reason||'')}</div>`;}}
  m.innerHTML=h;
}
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
loadList();
</script></body></html>"""

class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if u.path == "/api/list":
            return self._send(200, json.dumps(api_list(), ensure_ascii=False))
        if u.path == "/api/detail":
            q = urllib.parse.parse_qs(u.query)
            tid = q.get("id", [""])[0]
            if tid not in traj_ids():
                return self._send(404, json.dumps({"error": "not found"}))
            return self._send(200, json.dumps(api_detail(tid), ensure_ascii=False))
        return self._send(404, json.dumps({"error": "not found"}))

    def log_message(self, *a):
        pass

if __name__ == "__main__":
    import sys
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f"轨迹错误检测演示已启动：http://127.0.0.1:{port}  （Ctrl+C 退出）")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
