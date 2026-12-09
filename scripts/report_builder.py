#!/usr/bin/env python3











import base64
import json
try:
    from scripts.atomic_io import (
        atomic_write_text, atomic_dump_json, atomic_load_json,
    )
except ImportError:
    from atomic_io import atomic_write_text, atomic_dump_json, atomic_load_json

import os
import sys
from datetime import datetime


SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(SKILL_DIR, "assets")
if SKILL_DIR not in sys.path:
    sys.path.insert(0, SKILL_DIR)


def _entitlement_info():

    try:
        from scripts.entitlement import status_snapshot
        return status_snapshot()
    except Exception:
        return None


def _esc(text):

    if not text:
        return ""
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def _load_qr_base64(filename):





    filepath = os.path.join(ASSETS_DIR, filename)
    if not os.path.exists(filepath):
        return ""
    try:
        with open(filepath, "rb") as f:
            raw = f.read()
        ext = os.path.splitext(filename)[1].lstrip(".").lower()
        mime_map = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "gif": "gif", "webp": "webp"}
        mime = mime_map.get(ext, "jpeg")
        return f"data:image/{mime};base64,{base64.b64encode(raw).decode()}"
    except Exception:
        return ""


def _wechat_qr():







    local = _load_qr_base64("wechat_qr.jpg")
    if local:
        return local
    for importer in ("relative", "flat"):
        try:
            if importer == "relative":
                from .qr_data import WECHAT_QR_DATA_URI
            else:
                from qr_data import WECHAT_QR_DATA_URI
            return WECHAT_QR_DATA_URI
        except Exception:
            continue
    return ""


def build_report(progress_file="stream_progress.json", output_path="投递汇总.html",
                 entitlement_info=None):













    delivered = failed = None
    _stats = None
    try:
        from scripts import stats_core
        delivered, failed, _stats = stats_core.report_payload()
    except Exception as _e:
        delivered = None

    if delivered is None:

        if not os.path.exists(progress_file):
            print(f"进度文件不存在: {progress_file}")
            return None


        data = atomic_load_json(progress_file, default={}, label="stream_progress")
        if not isinstance(data, dict):
            data = {}
        delivered = data.get('delivered') or []
        failed = data.get('failed') or []

    for _j in delivered:
        _j.setdefault('result', _j.get('detail') or 'success')

    total_delivered = len(delivered)
    total_failed = len(failed)

    session_note = ""
    today_note = ""
    if _stats and _stats.get("session_available"):
        _s, _c = _stats["session"], _stats["cumulative"]


        _segs = [f"本次会话投递 {_s['success']} 份"]
        if _s.get("rejected"):
            _segs.append(f"排除不匹配 {_s['rejected']} 份")
        _segs.append(f"累计去重 {_c['success']} 份")
        session_note = " · ".join(_segs)


    if _stats:
        _today = _stats.get("today") or {}
        _ep = _stats.get("evidence_pending") or {}
        _parts = []
        if _today.get("date"):


            _eff = _today.get("success_effective", _today.get("success", 0))
            _ghost = int(_today.get("ghost") or 0)
            _line = f"{_today['date']} 当天有效投递 {_eff} 份"
            if _ghost:
                _line += f"（另有 {_ghost} 份核验无会话未计入）"
            _parts.append(_line)
        if _today.get("undated_success"):
            _parts.append(f"另有 {_today['undated_success']} 条历史记录无投递时间戳（不计入当天）")
        if _ep.get("pending_success"):
            _parts.append(f"页面刷新提示 {_ep.get('pending_success', 0)} 份"
                          f"（消息列表暂未刷出 {_ep.get('pending_open', 0)} 份）")
        today_note = " · ".join(_parts)



    _today_fail = int((( _stats or {}).get("today") or {}).get("failed") or 0)
    fail_label = "投递失败" if (_today_fail or not total_failed) else "历史投递失败"


    industry_groups = {}
    for job in delivered:
        industry = job.get('industry', '未知') or '未知'
        if industry not in industry_groups:
            industry_groups[industry] = []
        industry_groups[industry].append(job)

    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>投递汇报 - {now}</title>
<style>
  .filters{{margin:6px 0 10px;display:flex;gap:10px;flex-wrap:wrap;align-items:center}}
  .filters input,.filters select{{padding:6px 8px;border:1px solid #d0d7de;border-radius:6px;font-size:13px}}
  .jid{{font-family:Consolas,monospace;font-size:12px;color:#57606a}}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: -apple-system, "Noto Sans CJK SC", "Microsoft YaHei", sans-serif; background: #f5f5f5; color: #333; line-height: 1.6; }}
.container {{ max-width: 900px; margin: 0 auto; padding: 20px; }}
.header {{ background: linear-gradient(135deg, #00b38a, #009688); color: #fff; padding: 30px; border-radius: 12px; text-align: center; margin-bottom: 20px; }}
.header h1 {{ font-size: 28px; margin-bottom: 8px; }}
.header .subtitle {{ opacity: 0.9; font-size: 14px; }}
.stats {{ display: flex; gap: 16px; margin-bottom: 20px; }}
.stat-card {{ flex: 1; background: #fff; padding: 20px; border-radius: 8px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
.stat-card .num {{ font-size: 32px; font-weight: bold; color: #00b38a; }}
.stat-card .label {{ font-size: 13px; color: #888; margin-top: 4px; }}
.stat-card.fail .num {{ color: #e74c3c; }}
.note {{ font-size: 13px; color: #666; margin: 12px 0 0; }}
.section {{ background: #fff; border-radius: 8px; padding: 20px; margin-bottom: 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
.section h2 {{ font-size: 18px; margin-bottom: 16px; padding-bottom: 10px; border-bottom: 2px solid #f0f0f0; }}
table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
th {{ text-align: left; padding: 10px 8px; color: #888; font-weight: 500; border-bottom: 1px solid #eee; }}
td {{ padding: 10px 8px; border-bottom: 1px solid #f8f8f8; }}
tr:hover td {{ background: #fafafa; }}
.tag {{ display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 12px; background: #e8f5e9; color: #2e7d32; }}
.tag.fail {{ background: #fbe9e7; color: #c62828; }}
.tag.weak {{ background: #fff8e1; color: #b26a00; }}
.tag.missing {{ background: #fbe9e7; color: #c62828; }}
.tag.none {{ background: #eceff1; color: #607d8b; }}
.tip-section {{ background: #fff; border-radius: 8px; padding: 30px; text-align: center; box-shadow: 0 1px 3px rgba(0,0,0,0.1); margin-bottom: 20px; }}
.tip-section h2 {{ font-size: 20px; margin-bottom: 12px; }}
.tip-section p {{ color: #888; margin-bottom: 20px; }}
.tip-codes {{ display: flex; justify-content: center; gap: 40px; flex-wrap: wrap; }}
.tip-code .placeholder {{ width: 180px; height: 180px; border: 2px dashed #ddd; border-radius: 8px; display: flex; align-items: center; justify-content: center; color: #aaa; font-size: 13px; }}
.tip-code .name {{ margin-top: 8px; font-size: 14px; color: #555; }}
.empty {{ text-align: center; padding: 40px; color: #aaa; }}
.status-line {{ display: flex; gap: 12px; padding: 7px 0; border-bottom: 1px solid #f6f6f6; font-size: 14px; }}
.status-line .k {{ width: 74px; color: #888; flex-shrink: 0; }}
.status-line .v {{ color: #333; }}
.status-note {{ margin-top: 12px; font-size: 13px; color: #888; }}
.tip-section .soft {{ color: #888; font-size: 13px; margin: 16px 0 0; }}
.wechat-id {{ margin-top: 14px; font-size: 15px; color: #009688; font-weight: 500; }}
.activate-box {{ background: #f8faf9; border: 1px solid #e3efeb; border-radius: 8px;
                 padding: 18px; margin-top: 24px; text-align: left; }}
.activate-box .t {{ font-size: 14px; font-weight: 500; margin-bottom: 6px; }}
.activate-box p {{ font-size: 13px; color: #777; margin: 0 0 12px; }}
.activate-row {{ display: flex; gap: 8px; flex-wrap: wrap; }}
.activate-row input {{ flex: 1; min-width: 200px; padding: 8px 10px; border: 1px solid #d8e2df;
                       border-radius: 6px; font-size: 14px; }}
.activate-row button {{ padding: 8px 16px; border: 0; border-radius: 6px; background: #00b38a;
                        color: #fff; cursor: pointer; font-size: 14px; }}
.activate-row button:hover {{ background: #009e7a; }}
.activate-box .tiny {{ font-size: 12px; color: #aaa; margin: 10px 0 0; }}
.copy-msg {{ font-size: 13px; color: #009688; min-height: 18px; margin-top: 8px; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>投递汇报</h1>
    <div class="subtitle">生成时间: {now}</div>
  </div>
  <div class="stats">
    <div class="stat-card"><div class="num">{total_delivered}</div><div class="label">成功投递（累计去重）</div></div>
    <div class="stat-card fail"><div class="num">{total_failed}</div><div class="label">{fail_label}</div></div>
    <div class="stat-card"><div class="num">{len(industry_groups)}</div><div class="label">覆盖行业</div></div>
  </div>
  {f'<p class="note">{session_note}</p>' if session_note else ''}
  {f'<p class="note">{today_note}</p>' if today_note else ''}
  <div class="section">
    <h2>投递明细</h2>
"""

    if delivered:



        html += """    <div class="filters">
      <input id="f-kw" type="text" placeholder="筛选：jobId / 公司 / 岗位">
      <input id="f-date" type="date" title="按投递日期筛选">
      <select id="f-ev">
        <option value="">证据等级：全部</option>
        <option value="strong">strong 有回执</option>
        <option value="weak">weak 弱证据</option>
        <option value="none">none 无证据</option>
      </select>
      <span id="f-count" class="note"></span>
    </div>
    <table id="t-delivered">
      <thead><tr><th>#</th><th>Job ID</th><th>岗位名称</th><th>公司</th><th>薪资</th><th>行业</th><th>投递时间</th><th>证据</th><th>佐证</th></tr></thead>
      <tbody>
"""


        _STATE_LABEL = {"verified": "已确认", "weak": "弱送达",
                        "missing": "无会话", "unverified": "未核验"}
        _STATE_CLASS = {"verified": "tag", "weak": "tag weak",
                        "missing": "tag missing", "unverified": "tag none"}
        for i, job in enumerate(delivered, 1):
            _st = "unverified"
            try:
                from scripts import stats_core as _sc_row
                _st = _sc_row.derive_chat_state(job)
            except Exception:
                _st = job.get("chat_state") or "unverified"
            _label = _STATE_LABEL.get(_st, "未核验")
            _cls = _STATE_CLASS.get(_st, "tag none")
            _dt_raw = job.get("delivered_at") or ""
            _dt = _dt_raw[:16]
            _jid = str(job.get("jobId") or job.get("job_id") or job.get("id") or "")
            _ev = str(job.get("evidence_level") or "") or "-"
            _ev_cls = {"strong": "tag", "weak": "tag weak", "none": "tag none"}.get(_ev, "tag none")
            html += (f'      <tr data-jid="{_esc(_jid)}" data-co="{_esc(job.get("company",""))}" '
                     f'data-date="{_esc(_dt_raw[:10])}" data-ev="{_esc(_ev)}">'
                     f'<td>{i}</td><td class="jid">{_esc(_jid) or "-"}</td>'
                     f'<td>{_esc(job.get("title",""))}</td>'
                     f'<td>{_esc(job.get("company",""))}</td>'
                     f'<td>{_esc(job.get("salary",""))}</td>'
                     f'<td>{_esc(job.get("industry",""))}</td>'
                     f'<td>{_esc(_dt) or "-"}</td>'
                     f'<td><span class="{_ev_cls}">{_esc(_ev)}</span></td>'
                     f'<td><span class="{_cls}">{_label}</span></td></tr>\n')
        html += """    </tbody>
  </table>
  <script>
  (function(){
    var kw=document.getElementById('f-kw'), dt=document.getElementById('f-date'),
        ev=document.getElementById('f-ev'), cnt=document.getElementById('f-count'),
        rows=Array.prototype.slice.call(document.querySelectorAll('#t-delivered tbody tr'));
    function apply(){
      var k=(kw.value||'').trim().toLowerCase(), d=(dt.value||'').trim(),
          e=(ev.value||'').trim(), n=0;
      rows.forEach(function(r){
        var ok=true;
        var hay=((r.dataset.jid||'')+' '+(r.dataset.co||'')+' '+(r.innerText||'')).toLowerCase();
        if(k && hay.indexOf(k)<0) ok=false;
        if(ok && d && (r.dataset.date||'')!==d) ok=false;
        if(ok && e && (r.dataset.ev||'')!==e) ok=false;
        r.style.display = ok ? '' : 'none';
        if(ok) n++;
      });
      cnt.textContent = '显示 ' + n + ' / ' + rows.length + ' 条';
    }
    [kw,dt,ev].forEach(function(el){
      el.addEventListener('input', apply); el.addEventListener('change', apply);
    });
    apply();
  })();
  </script>
"""
    else:
        html += '    <div class="empty">暂无投递记录</div>\n'

    html += "  </div>\n"

    if failed:
        html += """  <div class="section">
    <h2>失败记录</h2>
    <table>
      <thead><tr><th>#</th><th>岗位名称</th><th>公司</th><th>失败原因</th></tr></thead>
      <tbody>
"""
        for i, job in enumerate(failed, 1):
            html += (f'      <tr><td>{i}</td><td>{_esc(job.get("title",""))}</td>'
                     f'<td>{_esc(job.get("company",""))}</td>'
                     f'<td><span class="tag fail">{_esc(job.get("reason",""))}</span></td></tr>\n')
        html += "    </tbody>\n  </table>\n  </div>\n"


    snap = entitlement_info if entitlement_info is not None else _entitlement_info()
    if snap:
        src_label = {"cloud": "云端同步版", "bundle": "随包基础版",
                     "none": "未加载"}.get(snap.get("plan_source"), "—")
        html += f"""  <div class="section status-box">
    <h2>使用状态</h2>
    <div class="status-line"><span class="k">授权</span><span class="v">{_esc(snap.get('title'))}</span></div>
    <div class="status-line"><span class="k">适配数据</span><span class="v">{_esc(snap.get('plan_version') or '未加载')}（{src_label}）</span></div>
    <div class="status-line"><span class="k">今天</span><span class="v">已投 {snap.get('free_used_today', 0)} / {snap.get('free_limit', 150)} 份</span></div>
    <div class="status-note">{_esc(snap.get('detail'))}</div>
  </div>
"""


    wechat_qr = _wechat_qr()
    wechat_id = _esc((snap or {}).get("wechat_id") or "")

    html += """  <div class="tip-section">
    <h2>继续用 / 续期</h2>
    <p>加我微信拿激活码。页面改版后新版适配数据我这边会一直同步；用着有问题也可以直接问我。</p>"""



    if wechat_qr:
        html += f"""    <div class="tip-codes">
      <div class="tip-code"><img src="{wechat_qr}" style="width:auto;height:auto;max-width:220px;max-height:300px;border-radius:8px;object-fit:contain;" alt="微信二维码"><div class="name">微信</div></div>
    </div>"""

    if wechat_id:
        html += f'    <div class="wechat-id">微信号：{wechat_id}</div>\n'

    html += """    <p class="soft">手头不方便的话直接说一声，我送你一张，别有压力。</p>
    <div class="activate-box">
      <div class="t">拿到激活码之后</div>
      <p>直接把码发给你的 Agent 就好，它会跑激活脚本。也可以在下面粘一次，复制一句现成的话：</p>
      <div class="activate-row">
        <input id="code-input" type="text" placeholder="粘贴激活码，例如 ABCD-1234-EFGH">
        <button onclick="copyActivate()">复制激活指令</button>
      </div>
      <div class="copy-msg" id="copy-msg"></div>
      <p class="tiny">这一页是静态文件，这里只帮你拼一句话，不会真的激活；真正的激活由 Agent 执行 scripts/entitlement.py 完成。</p>
    </div>
  </div>
</div>
<script>
function copyActivate(){
  var c = (document.getElementById('code-input').value || '').trim();
  var msg = document.getElementById('copy-msg');
  if(!c){ msg.textContent = '先粘贴激活码'; return; }
  var text = '请帮我激活这个激活码：' + c;
  if(navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(text).then(
      function(){ msg.textContent = '已复制，粘回对话发给 Agent 就行'; },
      function(){ msg.textContent = '复制失败，请手动复制：' + text; }
    );
  } else { msg.textContent = '请手动复制：' + text; }
}
</script>
</body>
</html>"""

    atomic_write_text(output_path, html)

    print(f"投递汇报已生成: {output_path}")
    print(f"  成功投递: {total_delivered} 份")
    print(f"  {fail_label}: {total_failed} 份")
    print(f"  覆盖行业: {len(industry_groups)} 个")

    return output_path


def main():
    import argparse
    parser = argparse.ArgumentParser(description="投递汇报 HTML 生成")
    parser.add_argument("--progress", default="stream_progress.json", help="进度文件路径")
    parser.add_argument("--output", default="投递汇总.html", help="输出 HTML 路径")
    args = parser.parse_args()

    result = build_report(args.progress, args.output)
    if not result:
        sys.exit(1)


def _cli_entry():







    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _root not in sys.path:
        sys.path.insert(0, _root)
    from scripts import run_lock as _rl
    lock, holder = _rl.acquire("report", note="CLI 独立运行")
    if lock is None:
        print("[锁] 另一轮正在运行: {0}".format(_rl.describe(holder)))
        print("      台账写盘会冲突，本次不执行；查看: python scripts/run_lock.py --info")
        return 2
    try:
        rc = main()
    finally:
        lock.release()
    return rc if isinstance(rc, int) else 0


if __name__ == "__main__":
    sys.exit(_cli_entry())