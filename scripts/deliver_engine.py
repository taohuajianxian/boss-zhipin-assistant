#!/usr/bin/env python3




























import json
import time
import random
import re
import sys
import os

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SKILL_DIR)

try:
    from scripts.atomic_io import atomic_load_json
except ImportError:
    from atomic_io import atomic_load_json

from scripts.profile_loader import WORK_DIR, DAILY_TARGET

from scripts.webbridge_client import (
    SESSION, evaluate, navigate, handle_popup, popup_residue,
    ensure_active_tab, ensure_active_tab_ex, get_target_tab, current_url,
    health_check,
    chat_block_state, dismiss_chat_block,
    ProgressManager, register_signal_guard, SafeInterrupt,
)
from scripts.jd_reader import click_card_inplace

from scripts.stop_codes import (
    RISK_STRONG_PATTERNS,
    RISK_WEAK_PATTERNS,
    RISK_WEAK_STREAK_LIMIT,
    risk_scan,
)












COMM_LIMIT_PATTERNS = [
    "您今天已与",
]

FATAL_PATTERNS = [
    "今日沟通次数已达上限",
    "今日沟通已达上限",
    "今日已达上限",
    "沟通次数已达上限",
    "今日投递已达上限",
    "每天最多沟通",
    "今日沟通额度已用完",
    "达到沟通上限",
    "沟通上限",
    "休息一下，明天再来",
    "已达今日沟通上限",
]

LOGIN_PATTERNS = [
    "请先登录",
    "登录已过期",
    "扫码登录",
    "BOSS直聘登录",
    "安全验证",
]

SKIP_PATTERNS = [
    "已经沟通过",
    "已沟通过该职位",
    "职位已关闭",
    "职位不存在",
    "职位已下线",
    "该职位已失效",
]

MAX_CONSECUTIVE_UNKNOWN = 3

MAX_CONSECUTIVE_COMM = 3

MAX_CONSECUTIVE_SELECTOR = 3










PROFILE_MISMATCH_PATTERNS = [
    "工作经历不匹配",
    "工作经历与该岗位要求不匹配",
    "与该岗位要求不匹配",
    "得到回复的概率较低",
    "建议您选择其他职位沟通",
]

PROFILE_MISMATCH_HINT = 5








_RISK_WEAK_STREAK = 0


def check_risk_control(page_text):








    global _RISK_WEAK_STREAK
    level, pattern = risk_scan(page_text)
    if level == 'strong':
        _RISK_WEAK_STREAK = 0
        return True, 'strong', f"风控字样命中: {pattern}"
    if level == 'weak':
        _RISK_WEAK_STREAK += 1
        if _RISK_WEAK_STREAK >= RISK_WEAK_STREAK_LIMIT:
            streak = _RISK_WEAK_STREAK
            _RISK_WEAK_STREAK = 0
            return True, 'weak', f"风控弱字样连续{streak}次命中: {pattern}"
        return False, 'weak', f"风控弱字样命中1次: {pattern}(未定级停机)"
    _RISK_WEAK_STREAK = 0
    return False, '', ''






def check_delivery_target(progress_file=None, quiet=False):










    try:
        from scripts.profile_loader import effective_daily_target as _eff_tgt


        tgt = _eff_tgt(globals().get("DAILY_TARGET"))
    except Exception:
        tgt = globals().get("DAILY_TARGET", 20)
    today_count = None
    cumulative = None
    try:
        from scripts import stats_core
        _st = stats_core.compute()
        _tj = _st.get("today") or {}


        today_count = int(_tj.get("success") or 0)
        cumulative = int((_st.get("cumulative") or {}).get("success") or 0)
    except Exception:
        today_count = None
    if today_count is None:

        try:
            pm = ProgressManager(progress_file) if progress_file else ProgressManager()
            pm.load()
            today_count = getattr(pm, "delivered_count", 0) or 0
        except Exception:
            today_count = 0
        cumulative = today_count
    target_met = today_count >= tgt
    remaining = max(0, tgt - today_count)

    result = {
        "target_met": target_met,
        "delivered_count": today_count,
        "today_count": today_count,
        "cumulative": cumulative,
        "target": tgt,
        "remaining": remaining,
    }

    if not quiet:
        print(f"[目标] 今日已投递 {today_count}/{tgt}（累计 {cumulative}）" +
              (" ★ 今日已达标！" if target_met else f" (今日还差 {remaining})"))

    return result










_GREET_PROOF_KEYWORDS = (
    '已向BOSS发送消息',
    '已向Boss发送消息',
    '已向boss发送消息',
    '如需修改打招呼内容',
)

_GREET_WEAK_KEYWORDS = ('自我介绍一下', '打招呼内容', '发送招呼')


def _text_snippet(text, keyword, span=120):





    if not text or not keyword:
        return ''
    idx = text.find(keyword)
    if idx < 0:
        return ''
    start = max(0, idx - 20)
    end = min(len(text), idx + len(keyword) + span)
    return text[start:end].replace('\n', ' ').strip()


_EVIDENCE_PROBE_JS = """
(function(){
    var sels = '.dialog-wrap, .greet-pop, .dialog-container, .layer-dialog, ' +
               '.ant-modal-wrap, .dialog-body, .dialog-content, .pop-content, ' +
               '.tips-content, .toast, .message, .ant-message, .greet-msg';
    var nodes = document.querySelectorAll(sels);
    var dialogTexts = [];
    for (var i = 0; i < nodes.length; i++) {
        var d = nodes[i];
        var rect = d.getBoundingClientRect();
        var style = window.getComputedStyle(d);
        if (rect.width > 0 && rect.height > 0 && style.display !== 'none'
            && style.visibility !== 'hidden') {
            dialogTexts.push(d.innerText || '');
        }
    }
    var pageText = document.body ? (document.body.innerText || '') : '';
    return JSON.stringify({
        dialog: dialogTexts.join('\n').substring(0, 2000),
        page: pageText.substring(0, 4000)
    });
})()
"""


def _split_evidence_scopes(raw):






    if isinstance(raw, dict):
        return (str(raw.get('dialog') or ''), str(raw.get('page') or ''), True)
    text = str(raw or '')
    if not text:
        return ('', '', False)
    obj = None
    if text.lstrip().startswith('{'):
        try:
            obj = json.loads(text)
        except Exception:
            obj = None
    if isinstance(obj, dict) and ('dialog' in obj or 'page' in obj):
        return (str(obj.get('dialog') or ''), str(obj.get('page') or ''), True)
    return (text, '', False)


def grab_greet_evidence():








    dialog_raw, page_raw, scoped = _split_evidence_scopes(evaluate(_EVIDENCE_PROBE_JS) or "")

    dialog = dialog_raw.replace('\r', ' ').replace('\n', ' ').strip()
    page = page_raw.replace('\r', ' ').replace('\n', ' ').strip()
    flat = (dialog + ' ' + page).strip() if scoped else dialog

    _blocked_pat = detect_profile_mismatch(flat)
    if _blocked_pat:
        return {'matched': False, 'kind': '', 'scope': '', 'snippet': '',
                'blocked': True, 'block_pattern': _blocked_pat}

    for kw in _GREET_PROOF_KEYWORDS:
        if kw in dialog:
            return {'matched': True, 'kind': kw, 'scope': 'dialog',
                    'snippet': _text_snippet(dialog, kw)}

    if scoped:
        for kw in _GREET_PROOF_KEYWORDS:
            if kw in page:
                return {'matched': False, 'kind': 'page:' + kw, 'scope': 'page',
                        'snippet': _text_snippet(page, kw)}

    for kw in _GREET_WEAK_KEYWORDS:
        if kw in dialog:
            return {'matched': False, 'kind': 'weak:' + kw, 'scope': 'dialog',
                    'snippet': _text_snippet(dialog, kw)}
        if scoped and kw in page:
            return {'matched': False, 'kind': 'weak:' + kw, 'scope': 'page',
                    'snippet': _text_snippet(page, kw)}

    return {'matched': False, 'kind': '', 'scope': '', 'snippet': ''}


def handle_greet_popup():








    popup_result = evaluate("""
    (function(){
        var dialogSelectors = '.dialog-wrap, .greet-pop, .dialog-container, .layer-dialog, .modal, .ant-modal-wrap, .layer-ext';
        var dialogs = document.querySelectorAll(dialogSelectors);
        for (var i = 0; i < dialogs.length; i++) {
            var d = dialogs[i];
            var rect = d.getBoundingClientRect();
            var style = window.getComputedStyle(d);
            if (rect.width > 0 && rect.height > 0 && style.display !== 'none') {
                var btns = d.querySelectorAll('a, button, .btn, .dialog-btn, span.btn');
                for (var j = 0; j < btns.length; j++) {
                    var text = btns[j].textContent.trim();
                    if (text === '发送' || text === '确定' || text === '发送招呼' || text === '好' || text === '发送消息') {
                        btns[j].click();
                        return 'sent:' + text;
                    }
                }
            }
        }

        var allBtns = document.querySelectorAll('a, button, .btn, .dialog-btn, .btn-sure, .layer-btn-confirm');
        for (var k = 0; k < allBtns.length; k++) {
            var el = allBtns[k];
            var text = el.textContent.trim();
            if (text === '发送' || text === '发送招呼' || text === '发送消息') {
                var rect = el.getBoundingClientRect();
                var style = window.getComputedStyle(el);
                if (rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden') {
                    el.click();
                    return 'sent:fallback_' + text;
                }
            }
        }

        var sureBtn = document.querySelector('.btn-sure');
        if (sureBtn) {
            var rect = sureBtn.getBoundingClientRect();
            if (rect.width > 0 && rect.height > 0) {
                sureBtn.click();
                return 'sent:btn-sure';
            }
        }

        return 'no_popup';
    })()
    """)
    return popup_result if popup_result else 'no_popup'


def click_stay_on_page():








    result = evaluate("""
    (function(){
        var btns = document.querySelectorAll('button, a');
        for (var i = 0; i < btns.length; i++) {
            var el = btns[i];
            var text = (el.textContent || '').trim();
            if (text === '留在此页') {
                var rect = el.getBoundingClientRect();
                var style = window.getComputedStyle(el);
                if (rect.width > 0 && rect.height > 0 && style.display !== 'none') {
                    el.click();
                    return 'clicked:留在此页';
                }
            }
        }
        return 'not_found';
    })()
    """)
    return result or 'not_found'






def detect_profile_mismatch(page_text):







    if not page_text:
        return ''
    for pattern in PROFILE_MISMATCH_PATTERNS:
        if pattern in page_text:
            return pattern
    return ''


def _close_profile_block():

    try:
        present, _text = chat_block_state()
        if not present:
            return 'absent'
        return dismiss_chat_block()
    except Exception as e:
        return f'dismiss_error:{type(e).__name__}'


def _wait_profile_block(timeout=4.0, interval=0.4):








    deadline = time.time() + max(0.0, timeout)
    while True:
        present, text = chat_block_state()
        if present:
            return True, text
        if time.time() >= deadline:
            return False, ""
        time.sleep(interval)


def finalize_delivery_status(status, detail, block_present, block_text, close_how='absent'):






    if not block_present:
        return status, detail
    if status == 'profile_mismatch':
        tag = f"[已关闭弹窗: {close_how}]"
        return status, detail if tag in detail else f"{detail} {tag}"
    return 'profile_mismatch', (
        f"平台判定画像不适配(收尾复检命中): {(block_text or '')[:60]} [已关闭弹窗: {close_how}]"
    )












_FATAL_PAGE_TEXT_LIMIT = 3000
_FATAL_DIALOG_TEXT_LIMIT = 1500
_FATAL_DIALOG_TEXT_MAX_LEN = 600






_FATAL_RETRY_WAIT = 1.5
_FATAL_RETRY_MAX = 2
_FATAL_RETRY_BUDGET = 3.0

_FATAL_SUSPECT_KEYWORDS = (
    '已达上限', '上限', '明天再来', '休息一下', '操作频繁', '频繁操作',
    '安全验证', '人机验证', '请重新登录', '登录已失效',
)


def _fatal_retry_sleep(seconds):

    time.sleep(seconds)


def _probe_has_dialog(raw):

    text = (raw or '').lstrip()
    if not text.startswith('{'):
        return False
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return False
    if not isinstance(obj, dict):
        return False
    return any(str(x or '').strip() for x in (obj.get('dialogs') or []))


def _fatal_suspect_reasons(page_text, signals, hint=None):

    reasons = [str(h) for h in (hint or ()) if h]
    if signals.get('dialog'):
        reasons.append('dialog')
    if signals.get('chat_block'):
        reasons.append('chat_block')
    _text = page_text or ''
    if any(k in _text for k in _FATAL_SUSPECT_KEYWORDS):
        reasons.append('keyword')
    return reasons


def _fatal_probe():

    raw = evaluate(_FATAL_TEXT_PROBE_JS) or ''
    return _compose_fatal_text(raw), (evaluate('window.location.href') or ''), raw


_FATAL_DIALOG_SELECTORS = (
    '.dialog-wrap, .dialog-container, .greet-pop, .layer-dialog, '
    '.modal, .toast, .message, .ant-message, .ant-modal, '
    '.dialog-body, .dialog-content, .pop-content, .tips-content, '
    '.zp-start-chat-block-dialog, [class*="chat-block-dialog"]'
)

_FATAL_TEXT_PROBE_JS = """
(function(){
    var sels = '%s';
    var out = {dialogs: [], body: ''};
    var nodes = document.querySelectorAll(sels);
    for (var i = 0; i < nodes.length; i++) {
        var d = nodes[i];
        var rect = d.getBoundingClientRect();
        var style = window.getComputedStyle(d);
        if (rect.width > 0 && rect.height > 0 && style.display !== 'none') {
            var t = (d.innerText || '').trim();
            if (t) out.dialogs.push(t.substring(0, %d));
        }
    }
    out.body = (document.body.innerText || '').substring(0, %d);
    return JSON.stringify(out);
})()
""" % (_FATAL_DIALOG_SELECTORS, _FATAL_DIALOG_TEXT_MAX_LEN, _FATAL_PAGE_TEXT_LIMIT)


_DAILY_LIMIT_DIALOG_HINTS = tuple(FATAL_PATTERNS) + tuple(COMM_LIMIT_PATTERNS)


def _is_daily_limit_text(text):

    t = text or ""
    if re.search(r'您今天已与\s*\d+\s*(?:/\s*\d+\s*)?位', t):
        return True
    return any(k and k in t for k in _DAILY_LIMIT_DIALOG_HINTS)


def _compose_fatal_text(raw):





    text = raw or ""
    parsed = None
    if text.lstrip().startswith("{"):
        try:
            _obj = json.loads(text)
        except (ValueError, TypeError):
            _obj = None
        if isinstance(_obj, dict) and ("dialogs" in _obj or "body" in _obj):
            parsed = _obj
    if parsed is None:
        return text[: _FATAL_PAGE_TEXT_LIMIT]

    _seen = set()
    _parts = []
    for _item in (parsed.get("dialogs") or []):
        _s = str(_item or "").strip()
        if not _s or _s in _seen:
            continue
        _seen.add(_s)
        _parts.append(_s)
    dialog_text = "\n".join(_parts)[: _FATAL_DIALOG_TEXT_LIMIT]
    body_text = str(parsed.get("body") or "").strip()

    _sep = 1 if dialog_text and body_text else 0
    body_budget = max(0, _FATAL_PAGE_TEXT_LIMIT - len(dialog_text) - _sep)
    body_text = body_text[:body_budget] if body_budget > 0 else ""
    return "\n".join(x for x in (dialog_text, body_text) if x)


def _fatal_scan(page_text, current_url, signals=None):





    _url_low = (current_url or "").lower()

    if any(k in _url_low for k in ('captcha', 'verify', 'safe-check', 'security-check')):
        return 'risk_control', f"风控拦截(URL跳转验证页): {current_url[:80]}"
    if "login" in current_url or "passport" in current_url:
        return 'login_expired', f"页面跳转登录: {current_url[:80]}"




    risk_hit, risk_level, risk_detail = check_risk_control(page_text)
    if risk_hit:
        return 'risk_control', f"{risk_detail}[{risk_level}]"





    _block_present, _block_text = chat_block_state()
    if signals is not None:
        signals['chat_block'] = bool(_block_present)
    if _block_present and not _is_daily_limit_text(_block_text):
        return 'profile_mismatch', f"平台判定画像不适配(chat-block-dialog): {_block_text[:60]}"
    _mismatch = detect_profile_mismatch(page_text)
    if _mismatch:
        return 'profile_mismatch', f"平台判定画像不适配: {_mismatch}"








    m120 = re.search(r'您今天已与\s*(\d+)\s*/\s*(\d+)\s*位', page_text)
    if m120:
        return 'comm_limit', f"触发沟通上限提示({m120.group(1)}/{m120.group(2)}位): 仍可继续投递"


    m150 = re.search(r'您今天已与\s*(\d+)\s*位', page_text)
    if m150:
        num = int(m150.group(1))
        if num >= 150:
            return 'fatal_limit', f"触发每日硬顶({num}位): 停止投递"
        return 'comm_limit', f"触发沟通上限提示({num}位): 仍可继续投递"


    for pattern in FATAL_PATTERNS:
        if pattern in page_text:
            return 'fatal_limit', f"触发每日上限: {pattern}"

    for pattern in COMM_LIMIT_PATTERNS:
        if pattern in page_text:
            return 'comm_limit', f"触发沟通上限(120次): {pattern}"

    for pattern in LOGIN_PATTERNS:
        if pattern in page_text:
            return 'login_expired', f"登录过期: {pattern}"

    for pattern in SKIP_PATTERNS:
        if pattern in page_text:
            return 'skip', f"跳过: {pattern}"

    return None, ''


def _check_fatal_patterns(retry_hint=None, probe=None, sleeper=None, max_retries=None):

















    _probe = probe or _fatal_probe
    _sleep = sleeper or _fatal_retry_sleep
    _limit = _FATAL_RETRY_MAX if max_retries is None else max(0, int(max_retries))

    page_text, current_url, raw = _probe()
    signals = {'dialog': _probe_has_dialog(raw)}
    status, detail = _fatal_scan(page_text, current_url, signals)
    if status:
        return status, detail
    if not _fatal_suspect_reasons(page_text, signals, retry_hint):
        return None, ''

    waited = 0.0
    for _round in range(1, _limit + 1):
        _wait = min(_FATAL_RETRY_WAIT, _FATAL_RETRY_BUDGET - waited)
        if _wait <= 0:
            break
        _sleep(_wait)
        waited += _wait
        page_text, current_url, raw = _probe()
        signals = {'dialog': _probe_has_dialog(raw)}
        status, detail = _fatal_scan(page_text, current_url, signals)
        if status:
            return status, f"{detail}（第{_round}次重探命中）"
        if not _fatal_suspect_reasons(page_text, signals, retry_hint):
            break
    return None, ''


def _get_chat_button_text():

    return evaluate("""
    (function(){
        var btn = document.querySelector('.op-btn-chat, .btn-startchat, .job-chat-btn');
        return btn ? btn.textContent.trim() : '';
    })()
    """) or ""








_DEFAULT_EVIDENCE_POLL = {"enabled": True, "rounds": 6, "interval": 0.8}


def _evidence_poll_config():

    cfg = dict(_DEFAULT_EVIDENCE_POLL)
    try:
        from scripts.profile_loader import get_profile
        prof = get_profile() or {}
        sect = prof.get('evidence_poll') if isinstance(prof, dict) else None
        if isinstance(sect, dict):
            for k in _DEFAULT_EVIDENCE_POLL:
                if sect.get(k) is not None:
                    cfg[k] = sect[k]
    except Exception:
        pass
    try:
        cfg['enabled'] = bool(cfg['enabled'])
        cfg['rounds'] = max(0, min(10, int(cfg['rounds'])))
        cfg['interval'] = max(0.0, min(5.0, float(cfg['interval'])))
    except Exception:
        cfg = dict(_DEFAULT_EVIDENCE_POLL)
    return cfg


def _poll_chat_button_evidence(btn_text):







    cfg = _evidence_poll_config()
    if not cfg.get('enabled') or int(cfg.get('rounds', 0)) <= 0:
        return btn_text, ''
    for _ in range(int(cfg['rounds'])):
        try:
            time.sleep(float(cfg['interval']))
        except Exception:
            return btn_text, ''
        try:
            _pb, _pb_txt = chat_block_state()
        except Exception:
            _pb, _pb_txt = False, ''
        if _pb:
            return btn_text, (_pb_txt or '')
        try:
            _t = _get_chat_button_text()
        except Exception:
            _t = ''
        if '继续沟通' in _t:
            return _t, ''
    return btn_text, ''






def deliver_inplace(job_id, job_info=None):





    try:
        from scripts.serial_loop import ensure_target_tab_or_halt as _ensure_tab_or_halt
        _tab_ok, _tab_reason = _ensure_tab_or_halt()
        if not _tab_ok:
            return 'fail', f'tab 一致性校验失败(原因码:{_tab_reason}), 停止投递'
    except Exception as e:
        print(f"[投递] ⚠ tab 一致性前置校验异常({e}), 继续执行")

    title = (job_info or {}).get('title', '')[:25] if job_info else job_id




    _tab_ok, _tab_id, _tab_loc, _tab_err = ensure_active_tab_ex(
        expect_url=get_target_tab(SESSION) or None, cleanup=True)
    if not _tab_ok:
        return 'fail', f'标签页校验失败，停止投递: {_tab_err}'







    _pb_present, _pb_text = chat_block_state()
    if _pb_present:
        _pb_how = dismiss_chat_block()
        print(f"[投递] preflight 清理画像不适配弹窗残留: {_pb_how} ({_pb_text[:40]})")



        _pb_still, _pb_still_txt = chat_block_state()
        if _pb_still:

            time.sleep(1.5)
            _pb_still, _pb_still_txt = chat_block_state()
        if _pb_still:
            return 'fail', (
                f'画像弹窗无法关闭({_pb_how})，遮罩会挡住卡片点击，跳过本条'
                f'[{(_pb_still_txt or "")[:40]}]'
            )

    _residue = popup_residue()
    if _residue > 0:
        _cleared = handle_popup()
        _left = popup_residue()
        if _left > 0:
            time.sleep(1.2)
            _left = popup_residue()
        if _left > 0:
            return 'fail', f'遮罩残留 {_left} 个未清除({_cleared})，跳过防假失败'


    click_result = click_card_inplace(job_id, verify=True, max_wait=5)
    if not click_result["ok"]:
        return 'selector_broken', f"卡片定位失败: {click_result['detail']}"

    time.sleep(1)


    scroll_result = evaluate("""
    (function(){
        var btn = document.querySelector('.op-btn-chat');
        if (!btn) btn = document.querySelector('.btn-startchat, .job-chat-btn');
        if (!btn) return 'not_found';
        var text = btn.textContent.trim();
        if (text.indexOf('继续沟通') >= 0) return 'already:' + text;
        btn.scrollIntoView({block: 'center'});
        return 'scrolled:' + text;
    })()
    """)

    if scroll_result.startswith('already:'):
        return 'skip', f'已沟通过: {scroll_result}'

    if scroll_result == 'not_found':
        body_text = evaluate("document.body.innerText") or ""

        risk_hit, risk_level, risk_detail = check_risk_control(body_text)
        if risk_hit:
            return 'risk_control', f"{risk_detail}[{risk_level}]"
        if any(p in body_text for p in ['职位已关闭', '职位不存在', '已下线']):
            return 'skip', '职位已关闭/下线'
        return 'selector_broken', '沟通按钮未找到'

    time.sleep(0.5)

    click_result = evaluate("""
    (function(){
        var btn = document.querySelector('.op-btn-chat');
        if (!btn) btn = document.querySelector('.btn-startchat, .job-chat-btn');
        if (!btn) return 'not_found';
        btn.click();
        return 'clicked';
    })()
    """)

    if click_result == 'not_found':
        return 'selector_broken', '点击时按钮消失'





    time.sleep(1)
    _pb_hit, _pb_txt = _wait_profile_block()
    if _pb_hit:
        _how0 = _close_profile_block()
        return 'profile_mismatch', (
            f"平台判定画像不适配(chat-block-dialog): {_pb_txt[:60]} [已关闭弹窗: {_how0}]"
        )
    time.sleep(1)
    fatal_status, fatal_detail = _check_fatal_patterns()
    if fatal_status:


        if fatal_status == 'profile_mismatch':
            _how = _close_profile_block()
            return 'profile_mismatch', f"{fatal_detail} [已关闭弹窗: {_how}]"
        return fatal_status, fatal_detail


    pre_ev = grab_greet_evidence()
    popup = handle_greet_popup()
    sent_greeting = (popup != 'no_popup')


    post_ev = grab_greet_evidence()
    if sent_greeting:
        time.sleep(1.5)
        if not post_ev.get('matched'):
            post_ev2 = grab_greet_evidence()
            if post_ev2.get('matched') or not post_ev.get('kind'):
                post_ev = post_ev2


    greet_ev = {'matched': False, 'kind': '', 'snippet': ''}
    for cand in (post_ev, pre_ev):
        if cand and cand.get('matched'):
            greet_ev = cand
            break
    else:
        if post_ev and post_ev.get('kind'):
            greet_ev = post_ev

    greet_verified = bool(greet_ev.get('matched'))
    _ev_scope = str(greet_ev.get('scope') or '')
    _scope_txt = '弹窗' if _ev_scope == 'dialog' else ('全页' if _ev_scope == 'page' else '')


    greet_tag = f"证据:{greet_ev['kind']}" if greet_verified else (
        f"弱证据:{greet_ev['kind']}" if greet_ev.get('kind') else '未抓到回执文本')
    if greet_ev.get('kind') and _scope_txt:
        greet_tag += f"({_scope_txt})"
    if greet_ev.get('snippet'):
        greet_tag += f"|{greet_ev['snippet'][:80]}"



    stay_result = click_stay_on_page()
    stayed_on_page = (stay_result == 'clicked:留在此页')

    if stayed_on_page:
        time.sleep(1)
    elif not sent_greeting:
        handle_popup()
        time.sleep(1)




    _retry_hint = None if (sent_greeting or stayed_on_page) else ('state_uncertain',)
    fatal_status, fatal_detail = _check_fatal_patterns(retry_hint=_retry_hint)
    if fatal_status:
        if fatal_status == 'profile_mismatch':
            _how = _close_profile_block()
            return 'profile_mismatch', f"{fatal_detail} [已关闭弹窗: {_how}]"
        return fatal_status, fatal_detail




    _fin_hit, _fin_txt = _wait_profile_block(timeout=1.2, interval=0.4)
    if _fin_hit:
        _how_f = _close_profile_block()
        return 'profile_mismatch', (
            f"平台判定画像不适配(终检命中): {_fin_txt[:60]} [已关闭弹窗: {_how_f}]"
        )

    btn_text = _get_chat_button_text()





    if not greet_verified and '继续沟通' not in btn_text:
        btn_text, _pb_recheck_txt = _poll_chat_button_evidence(btn_text)
        if _pb_recheck_txt:
            _how_r = _close_profile_block()
            return 'profile_mismatch', (
                f"平台判定画像不适配(复采命中): {_pb_recheck_txt[:60]} [已关闭弹窗: {_how_r}]"
            )


        _post_status, _post_detail = _check_fatal_patterns(retry_hint=('evidence_missing',))
        if _post_status in ('risk_control', 'login_expired'):
            return _post_status, f"{_post_detail} [复采期间命中]"
        if _post_status == 'profile_mismatch':
            _how_p = _close_profile_block()
            return 'profile_mismatch', f"{_post_detail} [已关闭弹窗: {_how_p}]"




    if greet_verified:
        return 'success', f'投递成功(已发送招呼|{greet_tag})'

    if '继续沟通' in btn_text:
        return 'success', f'投递成功(按钮已变为继续沟通|{greet_tag})'

    if sent_greeting and stayed_on_page:
        return 'success', f'投递成功(发送招呼+留在此页|{greet_tag})'

    if sent_greeting:
        return 'success', f'投递成功(已点击发送招呼|{greet_tag})'




    if stayed_on_page:
        _stay_tail = '' if greet_tag == '未抓到回执文本' else f'|{greet_tag}'
        return 'success', f'投递成功(留在此页已点击，确认弹窗已出现，未抓到发送回执文本{_stay_tail})'

    return 'unknown', f'未确认成功: popup={popup}, stay={stay_result}, btn={btn_text[:20]}, greet={greet_tag}'






def run_batch(jobs_file, progress_file="stream_progress.json", max_count=0):

    register_signal_guard()

    if not health_check():
        print("WebBridge 不可达，请先运行 env_check.py")
        return None

    _tab_ok, _tid, _tloc, _terr = ensure_active_tab_ex(
        expect_url=get_target_tab(SESSION) or None, cleanup=True)
    if not _tab_ok:
        print(f"无法建立/校验标签页: {_terr}")
        return None



    jobs = atomic_load_json(jobs_file, default=None, label="jobs_to_deliver")
    if not isinstance(jobs, list):
        print(f"岗位台账不可用或已损坏，拒绝投递: {jobs_file}")
        return None

    unapproved = [j for j in jobs if j.get('decision') != 'APPROVE']
    if unapproved:
        print(f"AI 审核守卫: 发现 {len(unapproved)} 条未通过 AI 审核的岗位，拒绝投递")
        return None

    pm = ProgressManager(progress_file)
    pm.load()

    to_deliver = [j for j in jobs if not pm.is_done(j.get('jobId', ''))]
    max_to_deliver = max_count if max_count > 0 else len(to_deliver)
    actual_to_deliver = min(len(to_deliver), max_to_deliver)

    print(f"SESSION: {SESSION}")
    print(f"本批 {len(jobs)} 条，本次会话已投 {pm.delivered_count} 条，待投 {len(to_deliver)} 条，本批上限 {max_to_deliver}")
    print("=" * 60)

    stats = {
        "success": 0, "skip": 0, "fail": 0, "fatal_limit": 0,
        "comm_limit": 0, "login_expired": 0, "unknown": 0, "total": 0,
    }
    consecutive_unknown = 0
    consecutive_comm = 0

    for idx, job in enumerate(to_deliver[:actual_to_deliver]):
        job_id = job.get("jobId", "")
        job_title = job.get("title", "?")[:25]

        if not job_id:
            continue

        print(f"[{idx+1}/{actual_to_deliver}] 投递 {job_title} ({job_id}) ...", end=" ")

        status, detail = deliver_inplace(job_id, job_info=job)



        if status == 'comm_limit':
            _cleared = handle_popup()
            _left = popup_residue()
            if _left == 0:
                print(f"\n  [comm_limit] 已清障({_cleared})，复投一次 ...", end=" ")
                time.sleep(1)
                retry_status, retry_detail = deliver_inplace(job_id, job_info=job)
                if retry_status == 'comm_limit':
                    detail = f"{detail} [清障后复投仍 comm_limit]"
                    print("仍 comm_limit")
                else:
                    status, detail = retry_status, f"{retry_detail} [清障后复投]"
                    print(f"{status.upper()}")
            else:
                print(f"\n  [comm_limit] 清障未净，残留 {_left} 个遮罩，按原结果记失败")

        if status == 'success':
            pm.add_delivered(job_id, job)
        else:
            pm.add_failed(job_id, job, detail)
        pm.save()

        stats["total"] += 1
        stats[status] = stats.get(status, 0) + 1

        print(f"{status.upper()}: {detail[:60]}")

        if status == 'unknown':
            consecutive_unknown += 1
            if consecutive_unknown >= MAX_CONSECUTIVE_UNKNOWN:
                print(f"\n连续 {MAX_CONSECUTIVE_UNKNOWN} 次未知状态，熔断暂停")
                break
        else:
            consecutive_unknown = 0

        if status in ('fatal_limit', 'login_expired'):
            print(f"\n致命错误，整批停止")
            break



        if status == 'comm_limit':
            consecutive_comm += 1
            if consecutive_comm >= MAX_CONSECUTIVE_COMM:
                print(f"\n连续 {MAX_CONSECUTIVE_COMM} 条 comm_limit（关弹窗+复投均无效）— "
                      f"判定页面被遮挡或已达平台上限，停止本批；请人工确认页面状态后再续投")
                break
            print(f"沟通上限提示 — 清障复投仍失败(连续 {consecutive_comm} 次)，继续下一条")
        else:
            consecutive_comm = 0


        target_check = check_delivery_target(progress_file)
        if target_check["target_met"]:

            print(f"\n★ 今日投递目标 {target_check['target']} 份已达成（当天口径）！停止投递")
            break

        time.sleep(random.uniform(2, 3.5))

    print("\n" + "=" * 60)
    print(f"投递完成: 成功 {stats['success']} / 跳过 {stats['skip']} / 失败 {stats['fail']}")
    print(f"         上限 {stats['fatal_limit']} / 登录过期 {stats['login_expired']} / 未知 {stats['unknown']}")
    print("=" * 60)

    stats["delivered_total"] = pm.delivered_count
    return stats


def _cli_entry():







    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if _root not in sys.path:
        sys.path.insert(0, _root)
    import argparse
    from scripts import run_lock as _rl
    parser = argparse.ArgumentParser(description="投递执行引擎")
    parser.add_argument("jobs_file", help="待投递岗位 JSON 文件")
    parser.add_argument("--progress", default="stream_progress.json", help="进度文件")
    parser.add_argument("--max", type=int, default=0, help="本批最多投递数量")
    args = parser.parse_args()
    lock, holder = _rl.acquire("deliver", note="CLI 独立运行")
    if lock is None:
        print("[锁] 另一轮正在运行: {0}".format(_rl.describe(holder)))
        print("      台账写盘会冲突，本次不执行；查看: python scripts/run_lock.py --info")
        return 2
    try:
        rc = run_batch(args.jobs_file, args.progress, args.max)
    finally:
        lock.release()
    return rc if isinstance(rc, int) else 0


if __name__ == "__main__":
    sys.exit(_cli_entry())