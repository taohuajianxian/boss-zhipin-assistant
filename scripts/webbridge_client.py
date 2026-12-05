#!/usr/bin/env python3





















import json
try:
    from scripts.atomic_io import atomic_dump_json, atomic_load_json
except ImportError:
    from atomic_io import atomic_dump_json, atomic_load_json

import http.client
import time
import re
import random
import os
import signal
import difflib
import glob
import sys
from datetime import datetime





SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if SKILL_DIR not in sys.path:
    sys.path.insert(0, SKILL_DIR)

from scripts.profile_loader import SESSION_NAME, USER_NAME





DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 10086



SESSION = SESSION_NAME

DEFAULT_TIMEOUT = 60
MAX_RETRIES = 3
RETRY_DELAY = 3





def decrypt_salary(text):

    if not text:
        return ""
    result = []
    for ch in text:
        cp = ord(ch)
        if 0xE031 <= cp <= 0xE03A:
            result.append(str(cp - 0xE031))
        else:
            result.append(ch)
    return ''.join(result)


def parse_salary_max(s):




    if not s:
        return 0
    s = re.sub(r'·\d+薪', '', s)
    m = re.search(r'(\d+)-(\d+)K', s)
    if m:
        return int(m.group(2))
    m = re.search(r'(\d+)-(\d+)元/月', s)
    if m:
        return int(m.group(2)) / 1000
    return 0


def parse_salary_min(s):






    if not s:
        return 0
    s = re.sub(r'·\d+薪', '', s)
    m = re.search(r'(\d+)-(\d+)K', s)
    if m:
        return int(m.group(1))
    m = re.search(r'(\d+)-(\d+)元/月', s)
    if m:
        return int(m.group(1)) / 1000
    m = re.search(r'(\d+)-(\d+)万/月', s)
    if m:
        return int(m.group(1)) * 10
    m = re.search(r'(\d+)\s*K', s)
    if m:
        return int(m.group(1))
    m = re.search(r'(\d+)\s*元/月', s)
    if m:
        return int(m.group(1)) / 1000
    return 0






def _is_port_in_use_error(exc):

    try:
        import errno as _errno
        if isinstance(exc, OSError) and getattr(exc, "winerror", None) == 10048:
            return True
        return isinstance(exc, OSError) and exc.errno == _errno.EADDRINUSE
    except Exception:
        return False


def api(action, args=None, session=SESSION, host=DEFAULT_HOST, port=DEFAULT_PORT, timeout=DEFAULT_TIMEOUT):






    if args is None:
        args = {}
    last_error = None
    for attempt in range(MAX_RETRIES):
        conn = None
        try:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)
            body = json.dumps({"action": action, "args": args, "session": session}).encode("utf-8")
            headers = {"Content-Type": "application/json", "Connection": "close"}
            conn.request("POST", "/command", body=body, headers=headers)
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            return data
        except Exception as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                if _is_port_in_use_error(e):

                    backoff = RETRY_DELAY * (2 ** attempt)
                    print("[webbridge] 端口占用(10048), {0}s 后退避重试({1}/{2})".format(backoff, attempt+1, MAX_RETRIES))
                    time.sleep(backoff)
                else:
                    time.sleep(RETRY_DELAY)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    raise last_error


def evaluate(code, session=SESSION):

    r = api("evaluate", {"code": code}, session=session)
    return r.get("data", {}).get("value", "")


def navigate(url, wait_range=(4, 6), session=SESSION, new_tab=False, group_title=None):





    args = {"url": url}
    if new_tab:
        args["newTab"] = True
    if group_title:
        args["group_title"] = group_title
    r = api("navigate", args, session=session)
    time.sleep(random.uniform(*wait_range))
    return r


def click(selector, session=SESSION):

    return api("click", {"selector": selector}, session=session).get("data", {}).get("success", False)


def scroll_page(session=SESSION):

    evaluate("(function(){window.scrollTo(0, document.body.scrollHeight);return document.body.scrollHeight;})()", session=session)






_EXTRACT_JOBS_JS = r"""
(function(){
    var cards = document.querySelectorAll('.job-card-wrap');
    var jobs = [];
    var seen = new Set();
    for (var i = 0; i < cards.length; i++) {
        try {
            var d = cards[i].__vue__.$props.data;
            if (!d || !d.encryptJobId) continue;
            var jid = d.encryptJobId;
            if (seen.has(jid)) continue;
            seen.add(jid);
            jobs.push({
                title: d.jobName || "",
                salary: d.salaryDesc || "",
                city: d.cityName || "",
                company: d.brandName || "",
                industry: d.brandIndustry || "",
                scale: d.brandScaleName || "",
                stage: d.brandStageName || "",
                online: !!d.bossOnline,
                welfare: (d.welfareList || []).join("|"),
                degree: d.jobDegree || "",
                experience: d.jobExperience || "",
                jobId: jid,
            });
        } catch(e) {}
    }
    return JSON.stringify({total: jobs.length, list: jobs});
})()
"""


def extract_jobs(session=SESSION):

    raw = evaluate(_EXTRACT_JOBS_JS, session=session)
    try:
        data = json.loads(raw) if raw else {}
        jobs = data.get("list", [])
        for j in jobs:
            j['salary'] = decrypt_salary(j.get('salary', ''))
        return jobs
    except (json.JSONDecodeError, TypeError):
        return []


_POPUP_SELECTORS = [

    '.dialog-wrap.greet-pop .btn-sure',
    '.greet-pop .btn',
    '.dialog-container .btn',
    '.dialog-container .btn-sure',
    '.dialog-wrap .btn-sure',
    '.tips-pop .btn',
    '.boss-tip .btn',
    '.btn-sure',
    '.dialog-confirm', '.layer-btn-confirm', '.btn-confirm',
    '.dialog-ok', '.modal-confirm', '.layui-layer-btn0',

    '.dialog-wrap', '.dialog-container', '.greet-pop',
    '.tips-pop', '.boss-tip', '.boss-popup',
    '.modal-wrap', '.layer-layer',
]


_POPUP_TEXTS = ['好', '确定', '我知道了', '知道了', '继续沟通', '关闭', '明白了', '下次再说']
_POPUP_MAX_ROUNDS = 4


_RESIDUE_JS = """
(function(){
    var sels = %s;
    var n = 0;
    for (var i = 0; i < sels.length; i++) {
        var nodes = document.querySelectorAll(sels[i]);
        for (var j = 0; j < nodes.length; j++) {
            var r = nodes[j].getBoundingClientRect();
            var s = window.getComputedStyle(nodes[j]);
            if (r.width > 0 && r.height > 0 && s.display !== 'none' && s.visibility !== 'hidden') n++;
        }
    }
    return String(n);
})()
""" % json.dumps(_POPUP_SELECTORS)















CHAT_BLOCK_SELECTOR = '.chat-block-dialog'


CHAT_BLOCK_PATTERNS = [
    '工作经历不匹配',
    '工作经历与该岗位要求不匹配',
    '与该岗位要求不匹配',
    '得到回复的概率较低',
    '建议您选择其他职位沟通',
]


_CHAT_BLOCK_CLOSE_TEXTS = ['知道了', '我知道了', '明白了', '关闭', '返回']

_CHAT_BLOCK_PROBE_JS = """
(function(){
    var d = document.querySelector('%s');
    if (!d) return 'none';
    var r = d.getBoundingClientRect();
    var s = window.getComputedStyle(d);
    if (r.width <= 0 || r.height <= 0 || s.display === 'none' || s.visibility === 'hidden') return 'none';
    return (d.innerText || '').replace(/\\s+/g, ' ').substring(0, 200);
})()
""" % CHAT_BLOCK_SELECTOR

_CHAT_BLOCK_DISMISS_JS = """
(function(){
    var d = document.querySelector('%s');
    if (!d) return 'not_found';
    var closeTexts = %s;
    function visible(el){
        if (!el) return false;
        var r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) return false;
        var s = window.getComputedStyle(el);
        return s.display !== 'none' && s.visibility !== 'hidden';
    }
    // ① 优先点关闭图标
    var icons = d.querySelectorAll('.dialog-close, .icon-close, .close, [class*=close-btn], [class*=icon-close]');
    for (var i = 0; i < icons.length; i++) {
        if (visible(icons[i])) { icons[i].click(); return 'clicked:close-icon'; }
    }
    // ② 再点关闭语义按钮（不含「继续沟通 / 仍要沟通」）
    var els = d.querySelectorAll('a, button, .btn, span, div');
    for (var j = 0; j < els.length; j++) {
        var el = els[j];
        if (el.children.length > 0) continue;
        var t = (el.textContent || '').trim();
        if (closeTexts.indexOf(t) >= 0 && visible(el)) {
            el.click();
            return 'clicked:text:' + t;
        }
    }
    // ③ 兜底：直接摘除该节点（纯前端清理，不向平台提交任何动作）
    if (d.parentNode) { d.parentNode.removeChild(d); return 'removed:dom'; }
    return 'not_found';
})()
""" % (CHAT_BLOCK_SELECTOR, json.dumps(_CHAT_BLOCK_CLOSE_TEXTS, ensure_ascii=False))





_CHAT_BLOCK_FORCE_JS = """
(function(){
    var d = document.querySelector('%s');
    if (!d) return 'not_found';
    var parent = d.parentNode;
    var removed = false;
    try { if (parent) { parent.removeChild(d); removed = true; } } catch(e) {}
    try {
        if (parent && parent !== document.body) {
            var cls = (parent.className || '').toString();
            var txt = (parent.innerText || '').trim();
            if (/dialog|mask|layer|popup|modal/i.test(cls) && txt === '' && parent.parentNode) {
                parent.parentNode.removeChild(parent);
            }
        }
    } catch(e) {}
    try {
        var masks = document.querySelectorAll('.dialog-layer, .boss-dialog-mask, .mask-layer, [class*=dialog-mask], [class*=overlay-mask]');
        for (var i = 0; i < masks.length; i++) {
            var el = masks[i];
            var r = el.getBoundingClientRect();
            var s = window.getComputedStyle(el);
            if (r.width > 300 && r.height > 300 && s.display !== 'none'
                && s.pointerEvents !== 'none' && !(el.innerText || '').trim()) {
                if (el.parentNode) el.parentNode.removeChild(el);
            }
        }
    } catch(e) {}
    return removed ? 'removed:dom' : 'not_found';
})()
""" % CHAT_BLOCK_SELECTOR


def chat_block_state(session=SESSION):





    try:
        raw = evaluate(_CHAT_BLOCK_PROBE_JS, session=session)
    except TypeError:
        raw = evaluate(_CHAT_BLOCK_PROBE_JS)
    except Exception:
        return False, ""
    if not raw or raw == 'none':
        return False, ""
    hit = any(p in raw for p in CHAT_BLOCK_PATTERNS)
    return hit, raw


def _eval_safe(js, session=SESSION):

    try:
        return evaluate(js, session=session)
    except TypeError:
        try:
            return evaluate(js)
        except Exception:
            return ''
    except Exception:
        return ''


def _block_gone_stable(session=SESSION, hold=2, interval=0.2):






    for _ in range(max(1, hold)):
        time.sleep(interval)
        present, _ = chat_block_state(session=session)
        if present:
            return False
    return True


def dismiss_chat_block(session=SESSION, attempts=3, poll_rounds=4, poll_interval=0.15,
                       hold=2, hold_interval=0.2):












    present, _ = chat_block_state(session=session)
    if not present:
        return 'not_found'
    last = ''
    for i in range(max(1, attempts)):
        js = _CHAT_BLOCK_FORCE_JS if i > 0 else _CHAT_BLOCK_DISMISS_JS
        act = _eval_safe(js, session=session) or 'not_found'
        last = act
        gone = True
        for _ in range(max(1, poll_rounds)):
            time.sleep(poll_interval)
            present, _ = chat_block_state(session=session)
            if not present:
                break
            gone = False
        if gone and _block_gone_stable(session=session, hold=hold, interval=hold_interval):
            return '%s|verified' % act
    return '%s|still_present' % (last or 'unknown')


def popup_residue(session=SESSION):





    try:
        raw = evaluate(_RESIDUE_JS, session=session)
    except Exception:
        return 0
    try:
        return int(raw or 0)
    except (TypeError, ValueError):
        return 0


def handle_popup(session=SESSION, max_rounds=_POPUP_MAX_ROUNDS, skip_if_clean=False):








    if skip_if_clean and popup_residue(session=session) == 0:
        return 'no_popup'

    time.sleep(1.5)

    js = """
    (function(){
        var selectors = %s;
        var texts = %s;
        var hits = [];
        var guard = 0;

        function visible(el) {
            if (!el) return false;
            var r = el.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) return false;
            var s = window.getComputedStyle(el);
            return s.display !== 'none' && s.visibility !== 'hidden' && s.opacity !== '0';
        }
        function isBtn(el) {
            if (!el) return false;
            var tag = el.tagName;
            if (tag === 'BUTTON' || tag === 'A') return true;
            return /(^|\\s)(btn|sure|confirm|ok)[\\w-]*/i.test(el.className || '');
        }
        function buttonIn(root) {
            if (isBtn(root)) return root;
            var kids = root.querySelectorAll('button, a, .btn, .btn-sure, [class*="btn"], [class*="sure"], [class*="confirm"]');
            for (var i = 0; i < kids.length; i++) {
                if (visible(kids[i])) return kids[i];
            }
            return null;
        }
        function fire(el) {
            var r = el.getBoundingClientRect();
            var x = r.left + r.width / 2;
            var y = r.top + r.height / 2;
            ['mousedown', 'mouseup', 'click'].forEach(function (type) {
                el.dispatchEvent(new MouseEvent(type, {
                    bubbles: true, cancelable: true, view: window, clientX: x, clientY: y
                }));
            });
        }

        while (guard++ < 8) {
            var target = null;
            var hit = '';

            for (var p = 0; p < selectors.length && !target; p++) {
                var nodes = document.querySelectorAll(selectors[p]);
                for (var n = 0; n < nodes.length; n++) {
                    if (!visible(nodes[n])) continue;
                    var cand = buttonIn(nodes[n]);
                    if (cand) { target = cand; hit = selectors[p]; break; }
                }
            }

            if (!target) {
                // 文本兜底第一趟：只认叶子节点，避免点在容器上（容器 textContent 也可能是"好"）
                var pool = document.querySelectorAll('button, a, span, i, div');
                for (var k = 0; k < pool.length; k++) {
                    var leaf = pool[k];
                    if (leaf.children.length > 0) continue;
                    var text = (leaf.textContent || '').trim();
                    if (!text || text.length > 8) continue;
                    if (texts.indexOf(text) >= 0 && visible(leaf)) {
                        target = leaf; hit = 'text:' + text; break;
                    }
                }
                // 第二趟：整块文案命中时，下沉取容器内部按钮
                if (!target) {
                    for (var m = 0; m < pool.length; m++) {
                        var box = pool[m];
                        if (box.children.length === 0) continue;
                        var boxText = (box.textContent || '').trim();
                        if (!boxText || boxText.length > 8) continue;
                        if (texts.indexOf(boxText) < 0 || !visible(box)) continue;
                        var inner = buttonIn(box);
                        if (inner) { target = inner; hit = 'text-in:' + boxText; break; }
                    }
                }
            }

            if (!target) break;
            try { fire(target); } catch (e) { break; }
            hits.push(hit);
        }

        return JSON.stringify({clicked: hits.length, hits: hits});
    })()
    """ % (json.dumps(_POPUP_SELECTORS), json.dumps(_POPUP_TEXTS, ensure_ascii=False))

    total, hits, rounds = 0, [], 0
    for _ in range(max_rounds):
        raw = evaluate(js, session=session)
        payload = {}
        if raw:
            try:
                payload = json.loads(raw) if isinstance(raw, str) else raw
            except (TypeError, ValueError):
                payload = {}
        clicked = 0
        try:
            clicked = int(payload.get("clicked") or 0)
        except (TypeError, ValueError, AttributeError):
            clicked = 0
        if not clicked:
            break
        total += clicked
        hits.extend(payload.get("hits") or [])
        rounds += 1
        time.sleep(0.6)

    if not total:
        return 'no_popup'


    residue = popup_residue(session=session)

    summary = 'clicked: %d (%d轮) [%s]' % (total, rounds, '|'.join(hits))
    if residue > 0:
        summary += ' + residue:%d' % residue
    return summary













TERMINAL_FAIL_PATTERNS = ("重复投递", "已投递", "已经投递", "已达上线", "达到上限",
                          "沟通上限", "今日上限", "不感兴趣",
                          "职位已关闭", "岗位已关闭", "职位已下线", "岗位已下线",
                          "停止招聘")

TRANSIENT_FAIL_HINTS = ("标签页", "tab", "webbridge", "落点", "选择器", "超时", "网络")


def is_terminal_fail_text(text):

    text = str(text or "").strip()
    if not text:
        return False
    low = text.lower()
    if any(h in low for h in TRANSIENT_FAIL_HINTS):
        return False
    return any(p in text for p in TERMINAL_FAIL_PATTERNS)


class ProgressManager:











    def __init__(self, filepath="stream_progress.json"):
        self.filepath = filepath
        self.data = {"delivered": [], "failed": []}

    def load(self):







        _data = atomic_load_json(self.filepath, default=None, label="stream_progress")
        if isinstance(_data, dict):
            self.data = _data
        return self

    def save(self):
        atomic_dump_json(self.filepath, self.data, indent=2)

    @property
    def delivered_ids(self):
        return set(j['jobId'] for j in self.data.get('delivered', []))

    @property
    def failed_ids(self):
        return set(j['jobId'] for j in self.data.get('failed', []))



    TERMINAL_FAIL_PATTERNS = TERMINAL_FAIL_PATTERNS

    @property
    def terminal_failed_ids(self):

        ids = set()
        for j in (self.data.get('failed', []) or []):
            text = " ".join(str(j.get(k) or "") for k in ("reason", "detail", "deliver_detail"))
            if is_terminal_fail_text(text):
                jid = j.get('jobId') or j.get('job_id')
                if jid:
                    ids.add(jid)
        return ids

    @property
    def retryable_failed_ids(self):

        return self.failed_ids - self.terminal_failed_ids

    @property
    def all_done_ids(self):

        return self.delivered_ids | self.failed_ids

    def is_done(self, job_id, include_retryable_failed=False):





        if job_id in self.delivered_ids:
            return True
        if job_id in self.terminal_failed_ids:
            return True
        if include_retryable_failed and job_id in self.failed_ids:
            return True
        return False

    def add_delivered(self, job_id, job):
        self.data['delivered'].append({
            'jobId': job_id,
            'title': job.get('title', ''),
            'company': job.get('company', ''),
            'salary': job.get('salary', ''),
            'industry': job.get('industry', ''),
            'result': 'success',

            'delivered_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        })

    def add_failed(self, job_id, job, reason):
        self.data['failed'].append({
            'jobId': job_id,
            'title': job.get('title', ''),
            'company': job.get('company', ''),
            'result': 'fail',
            'reason': reason,
            'attempt_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        })

    @property
    def delivered_count(self):
        return len(self.data.get('delivered', []))

    @property
    def failed_count(self):
        return len(self.data.get('failed', []))






def health_check(host=DEFAULT_HOST, port=DEFAULT_PORT):

    try:
        conn = http.client.HTTPConnection(host, port, timeout=5)
        conn.request("GET", "/")
        status = conn.getresponse().status
        conn.close()
        return status == 200 or status == 404
    except Exception:
        return False















_TAB_STATE_DIR = os.path.join(os.path.expanduser("~"), ".boss_zhipin_deliver")
_TAB_STATE_FILE = os.path.join(_TAB_STATE_DIR, "tab_target.json")
_JOB_CARD_SELECTOR = ".job-card-wrap, .job-card-box, .job-card-wrapper"

_IGNORED_QUERY_KEYS = {"_security_check", "seoRefer", "ka", "src", "from", "lid",
                       "sessionid", "securityId", "randomKey"}


def _norm_url(url):

    if not url:
        return ""
    u = str(url).strip().split("#")[0]
    u = re.sub(r"^https?://", "", u, flags=re.I)
    u = re.sub(r"^www\.", "", u, flags=re.I)
    if "?" in u:
        path, qs = u.split("?", 1)
        keep = []
        for kv in qs.split("&"):
            if not kv:
                continue
            if kv.split("=", 1)[0] in _IGNORED_QUERY_KEYS:
                continue
            keep.append(kv)
        u = path + ("?" + "&".join(sorted(keep)) if keep else "")
    return u.rstrip("/")


def same_page(url_a, url_b):

    a, b = _norm_url(url_a), _norm_url(url_b)
    return bool(a and b and a == b)


def _tabs_raw(session=SESSION, timeout=5):

    try:
        r = api("list_tabs", {}, session=session, timeout=timeout)
    except Exception:
        return []
    if not isinstance(r, dict) or not r.get("ok"):
        return []
    data = r.get("data", {})
    if isinstance(data, dict):
        tabs = data.get("tabs") or data.get("data") or []
    elif isinstance(data, list):
        tabs = data
    else:
        tabs = []
    return [t for t in tabs if isinstance(t, dict)]


def _tab_id(tab):

    for key in ("tabId", "tab_id", "tabid", "id"):
        v = tab.get(key)
        if v not in (None, ""):
            return str(v)
    return ""


def _tab_url(tab):
    return str(tab.get("url") or "").strip()


def current_url(session=SESSION):

    try:
        return str(evaluate("location.href", session=session) or "").strip()
    except Exception:
        return ""


def job_card_count(session=SESSION):

    try:
        js = ('(function(){try{return document.querySelectorAll(%s).length}'
              'catch(e){return 0}})()') % json.dumps(_JOB_CARD_SELECTOR)
        return int(str(evaluate(js, session=session)).strip() or 0)
    except Exception:
        return 0


def list_zhipin_tabs(session=SESSION):

    return [t for t in _tabs_raw(session) if "zhipin.com" in _tab_url(t)]


def _tab_state_run_id():

    return "%s_%s" % (SESSION, time.strftime("%Y%m%d%H%M%S"))


def _tab_state_ttl():

    return 43200


def _target_tab_expired(rec):

    try:
        updated = rec.get("updated", "") or ""
        if not updated:
            return False

        for fmt in ("%Y-%m-%d %H:%M:%S",):
            try:
                dt = datetime.strptime(updated, fmt)
                ttl = int(rec.get("ttl") or _tab_state_ttl())
                return (datetime.now() - dt).total_seconds() > ttl
            except Exception:
                continue
        return True
    except Exception:
        return True


def set_target_tab(url, session=None, record_target=True):







    if not record_target:
        return True
    try:
        os.makedirs(_TAB_STATE_DIR, exist_ok=True)
        atomic_dump_json(_TAB_STATE_FILE, {
            "url": str(url or ""),
            "session": session or SESSION,
            "updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "run_id": _tab_state_run_id(),
            "ttl": _tab_state_ttl(),
        })
        return True
    except Exception as e:
        print("[tab] 目标页台账写入失败: {0}".format(e))
        return False


def get_target_tab(session=None):









    try:
        with open(_TAB_STATE_FILE, "r", encoding="utf-8-sig") as f:
            rec = json.load(f) or {}
    except Exception:
        return ""
    rec_session = rec.get("session")
    if session and rec_session and str(rec_session) != str(session):
        return ""
    if _target_tab_expired(rec):
        print("[tab] 目标页台账已过期(run_id=%s)，自动失效" % rec.get("run_id"))
        clear_target_tab(session=session)
        return ""
    return str(rec.get("url") or "")


def clear_target_tab(session=None):
    set_target_tab("", session=session, record_target=True)


def close_extra_zhipin_tabs(keep_tab_id="", session=SESSION, keep_url=""):






    closed, failed = [], []
    if not keep_tab_id and not keep_url:
        return closed, failed, len(list_zhipin_tabs(session))
    for attempt in range(3):
        tabs = list_zhipin_tabs(session)
        victims = []
        for t in tabs:
            tid, url = _tab_id(t), _tab_url(t)
            if keep_tab_id and tid == keep_tab_id:
                continue
            if keep_url and same_page(url, keep_url):
                continue
            if tid:
                victims.append(tid)
        if not victims:
            return closed, failed, len(tabs)
        for tid in victims:
            r = api("close_tab", {"tabId": tid}, session=session, timeout=5)
            if isinstance(r, dict) and r.get("ok"):
                closed.append(tid)
            else:
                failed.append(tid)
            time.sleep(0.3)
        if attempt < 2:
            time.sleep(0.5)
    return closed, failed, len(list_zhipin_tabs(session))


def ensure_active_tab_ex(session=SESSION, timeout_wait=10, expect_url=None,
                         require_cards=False, cleanup=True, min_cards=1, record_target=True):










    try:
        if not health_check():
            return False, "", "", "daemon_unreachable: WebBridge 未运行"
    except Exception:
        return False, "", "", "daemon_unreachable: 健康检查异常"

    try:
        expect = expect_url if expect_url is not None else get_target_tab(session)
        tabs = list_zhipin_tabs(session)


        if not tabs:
            nav_url = expect or "https://www.zhipin.com/web/geek/job"
            nav_r = navigate(nav_url, wait_range=(timeout_wait, timeout_wait + 2),
                             session=session, new_tab=True, group_title="BOSS直聘投递")
            if not isinstance(nav_r, dict) or not nav_r.get("ok"):
                return False, "", "", "navigate_failed: 新建标签页失败"
            time.sleep(1.0)
            tabs = list_zhipin_tabs(session)
            if not tabs:
                return False, "", "", "no_boss_tab: 新建后仍无 BOSS 标签页"


        expect_found = False
        target = None
        if expect:
            for t in tabs:
                if same_page(_tab_url(t), expect):
                    target = t
                    expect_found = True
                    break
        if target is None:
            for t in tabs:
                if "/web/geek/job" in _tab_url(t):
                    target = t
                    break
        if target is None:
            target = tabs[0]
        target_id, target_url = _tab_id(target), _tab_url(target)


        if cleanup and len(tabs) > 1:
            close_extra_zhipin_tabs(target_id, session, target_url)
            time.sleep(0.5)


        try:
            api("find_tab", {"url": target_url}, session=session, timeout=5)
        except Exception:
            pass
        time.sleep(0.8)
        loc = current_url(session)
        if "zhipin.com" not in loc:
            time.sleep(1.0)
            loc = current_url(session)
        if "zhipin.com" not in loc:
            return False, target_id, loc, "wrong_landing: 活动页不是 BOSS 页面({0})".format(loc or "unknown")


        if expect and not same_page(loc, expect):
            try:
                api("find_tab", {"url": expect}, session=session, timeout=5)
            except Exception:
                pass
            time.sleep(1.0)
            loc2 = current_url(session)
            if same_page(loc2, expect):
                loc = loc2
            elif expect_found:

                return (False, target_id, loc,
                        "wrong_landing: 期望 {0} 实际 {1}".format(expect, loc))
            else:


                print("[tab] 目标页已失效，重绑当前页: {0}".format(loc))
                set_target_tab(loc, session=session, record_target=record_target)


        if require_cards:
            n = 0
            for _ in range(3):
                n = job_card_count(session)
                if n >= min_cards:
                    break
                time.sleep(2.0)
            if n < min_cards:
                return False, target_id, loc, "empty_list: 未渲染岗位卡片(卡片数={0})".format(n)


        if not expect and record_target:
            set_target_tab(loc, session=session, record_target=True)
        elif not expect:
            print("[tab] 无预期页且 record_target=False，跳过反写台账")
        return True, target_id, loc, ""
    except Exception as e:
        return False, "", "", "ensure_error: {0}".format(e)


def ensure_active_tab(session=SESSION, timeout_wait=10, **kwargs):

    ok, _tid, _url, detail = ensure_active_tab_ex(session=session,
                                                 timeout_wait=timeout_wait,
                                                 **kwargs)
    if not ok and detail:
        print("[tab] 标签页校验失败: {0}".format(detail))
    return ok


def clean_pid_files():

    pid_patterns = [
        os.path.expanduser("~/.kimi-webbridge/daemon.pid"),
        os.path.expanduser("~/.kimi-webbridge*.pid"),

    ]
    cleaned = []
    for pattern in pid_patterns:
        for f in glob.glob(pattern):
            if os.path.exists(f):
                try:
                    os.remove(f)
                    cleaned.append(f)
                except Exception:
                    pass
    return cleaned






class SafeInterrupt(BaseException):
    pass


def _signal_handler(signum, frame):
    raise SafeInterrupt(f"Received signal {signum}")


def register_signal_guard():
    signal.signal(signal.SIGTERM, _signal_handler)






class WebBridge:








    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, session=SESSION, timeout=DEFAULT_TIMEOUT):
        self.host = host
        self.port = port
        self.session = session
        self.timeout = timeout

    def api(self, action, args=None, timeout=None):
        return api(action, args, self.session, self.host, self.port, timeout or self.timeout)

    def evaluate(self, code):
        return evaluate(code, self.session)

    def navigate(self, url, wait_range=(4, 6)):
        return navigate(url, wait_range, self.session)

    def click(self, selector):
        return click(selector, self.session)

    def scroll_page(self):
        return scroll_page(self.session)

    def snapshot(self):
        return self.api("snapshot", {})

    def screenshot(self, path):
        return self.api("screenshot", {"path": path})

    def list_tabs(self):
        r = self.api("list_tabs", {})
        data = r.get("data", r)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("tabs", data.get("data", []))
        return []

    def close_tab(self, tab_id):
        return self.api("close_tab", {"tabId": tab_id})

    def extract_jobs(self):
        return extract_jobs(self.session)

    def handle_popup(self):
        return handle_popup(self.session)

    def ensure_active_tab(self, timeout_wait=10, **kwargs):
        return ensure_active_tab(self.session, timeout_wait, **kwargs)

    def ensure_active_tab_ex(self, timeout_wait=10, **kwargs):

        return ensure_active_tab_ex(session=self.session, timeout_wait=timeout_wait, **kwargs)

    def current_url(self):
        return current_url(self.session)

    def list_zhipin_tabs(self):
        return list_zhipin_tabs(self.session)

    def close_extra_zhipin_tabs(self, keep_tab_id="", keep_url=""):
        return close_extra_zhipin_tabs(keep_tab_id, self.session, keep_url)

    def set_target_tab(self, url):
        return set_target_tab(url, self.session)

    def verify_login(self, username=None):
        if username is None:
            username = USER_NAME
        body = self.evaluate("document.body.innerText") or "" 
        if username in body:
            return True
        time.sleep(5)
        body = self.evaluate("document.body.innerText") or ""
        return username in body

    def body_with_retry(self):
        body = self.evaluate("document.body.innerText") or ""
        if len(body) < 200:
            time.sleep(5)
            body = self.evaluate("document.body.innerText") or ""
        return body

    def find_chat_button_ref(self):
        snap = self.snapshot()
        tree_str = json.dumps(snap, ensure_ascii=False)
        for p in [
            r"'name':\s*'立即沟通'.*?'ref':\s*'(@e\d+)'",
            r"'ref':\s*'(@e\d+)'.*?'name':\s*'立即沟通'",
            r'"name":\s*"立即沟通".*?"ref":\s*"(@e\d+)"',
            r'"ref":\s*"(@e\d+)".*?"name":\s*"立即沟通"',
        ]:
            m = re.search(p, tree_str)
            if m:
                return m.group(1)
        return None






__version__ = "3.0.0"
__updated__ = "2026-07-26"
__changes__ = """
v3.0.0 (2026-07-26):
  - 全局唯一 SESSION="boss-main"，禁止各脚本自定义 session 名
  - 新增 extract_jobs(): Vue $props.data 统一提取
  - 新增 handle_popup(): 弹窗处理（含第120份投递"好"弹窗）
  - 新增 scroll_page(): 滚动加载
  - 新增 parse_salary_max(): 薪资解析
  - 新增 ProgressManager: 断点续传进度管理类
  - 新增 clean_pid_files(): PID 残留清理
  - api() 自带 3 次重试
  - 所有函数默认使用全局 SESSION
"""